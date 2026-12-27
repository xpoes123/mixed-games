"""Bots that play at a table through the public API, as separate people with their own cookies.

  tools/bots.py --create -n 4                        a bot hosts, lets everybody in, and prints the link for you
  tools/bots.py http://127.0.0.1:7795/t/CODE -n 3    ask for seats at your table; you approve them as host
  tools/bots.py --create --url https://...           a server other than http://127.0.0.1:7795

Run with the project's Python (.venv/bin/python). Ctrl-C makes them leave the table.
Nothing about cards or codes is printed, except the link from --create.
"""
import argparse
import asyncio
import json
import random
import re
import signal
import sys
import time

import httpx
from pokerkit import OmahaHoldemHand, StandardHighHand
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

NAMES = ["Ada", "Bruno", "Cleo", "Dmitri", "Esme", "Felix"]
RANKS = "23456789TJQKA"
MADE = {"High card": .12, "One pair": .42, "Two pair": .68, "Three of a kind": .8, "Straight": .88, "Flush": .92,
        "Full house": .97, "Four of a kind": 1, "Straight flush": 1}


def strength(game: str, hole: list[str], board: list[str]) -> float:
    """0 to 1, roughly how good the hand is. Plausible, not good poker."""
    ranks = sorted((RANKS.index(c[0]) for c in hole), reverse=True)
    suits = [c[1] for c in hole]
    if len(board) < 3:
        score = sum(ranks[:2]) / 24 * .55
        if len(set(ranks)) < len(ranks):
            score += .3
        if max(map(suits.count, suits)) >= 2:
            score += .06
        return min(1, score + (.05 if ranks[0] - ranks[1] <= 2 else 0))
    omaha = game != "nlhe"
    kind = OmahaHoldemHand if omaha else StandardHighHand
    label = kind.from_game("".join(hole), "".join(board)).entry.label.value
    score = MADE[label]
    if label == "One pair" and ranks[0] < max(RANKS.index(c[0]) for c in board):
        score -= .1
    counts = [board.count(c) for c in board]
    if not omaha and len(board) == 5 and counts:
        if StandardHighHand.from_game("", "".join(board)).entry.label.value == label:
            score *= .45  # everybody has it
    if len(board) < 5 and any(sum(c[1] == s for c in board) == 2 and suits.count(s) >= 2 for s in "cdhs"):
        score += .15
    if game.startswith("drawma") and len(hole) == 5:  # half the pot is for the five cards themselves
        score = (score + MADE[StandardHighHand("".join(hole)).entry.label.value]) / 2
    return min(1, score)


def draw(cards: list[str], rng: random.Random) -> dict:
    """Keep four of a suit, else pairs and aces; a single new card is mostly taken open."""
    label = StandardHighHand("".join(cards)).entry.label.value
    suits, ranks = [c[1] for c in cards], [c[0] for c in cards]
    if label in ("Straight", "Flush", "Full house", "Straight flush"):
        away = []
    elif four := next((s for s in suits if suits.count(s) == 4), None):
        away = [i for i, s in enumerate(suits) if s != four]
    else:
        away = [i for i, r in enumerate(ranks) if ranks.count(r) == 1 and (r != "A" or label != "High card")]
    return {"action": "draw", "cards": away} | ({"open": True} if len(away) == 1 and rng.random() < .8 else {})


def decide(state: dict, rng: random.Random) -> dict:
    """The fields of an `act` message, taken from what `legal` allows."""
    hand, legal, seat = state["hand"], state["legal"], state["you"]["seat"]
    me = next(p for p in hand["players"] if p["seat"] == seat)
    if legal["draw"]:
        return draw([c["card"] for c in me["cards"]], rng)
    if legal["draw_keep"]:  # the open card is the last one
        return {"action": "draw_keep", "keep": me["cards"][-1]["card"][0] in [c["card"][0] for c in me["cards"][:-1]] or rng.random() < .4}
    s = strength(hand["game"], [c["card"] for c in me["cards"]], [c["card"] for c in hand["board"]])
    s += rng.gauss(0, .09)
    call, raise_, pot = legal["call"], legal["raise"], max(1, hand["pot"])
    if raise_ and (s > .72 or rng.random() < .07):
        lo, hi = raise_["min"], raise_["max"]
        if s > .9 and rng.random() < .3 or rng.random() < .02:
            amount = hi  # all in, or the pot in PLO
        else:
            amount = me["bet"] + (call or 0) + int((pot + (call or 0)) * rng.choice([.5, .66, 1]))
        return {"action": raise_["kind"], "amount": min(hi, max(lo, amount))}
    if legal["check"]:
        return {"action": "check"}
    if call is not None and s > .22 + .75 * call / (pot + call) * (1.25 if call > pot / 2 else 1):
        return {"action": "call"}
    return {"action": "fold"}


class Bot:
    """One person: a cookie jar, a socket, and (unless `play` is False) somebody pressing the buttons."""

    def __init__(self, base: str, name: str, *, pace=(2.0, 6.0), stack=1000, timeouts=0.0, host=False, headers=None,
                 seed=None, rejoin=True, origin=None):
        self.base, self.name, self.pace, self.stack, self.timeouts = base, name, pace, stack, timeouts
        self.origin = origin or base
        self.host, self.headers, self.rejoin = host, headers or {}, rejoin
        self.rng = random.Random(seed)
        self.http = httpx.AsyncClient(base_url=base, headers={"Origin": self.origin, **self.headers}, timeout=15)
        self.code, self.ws, self.state = "", None, None
        self.ids, self.waiting = 0, {}
        self.jobs: set[asyncio.Task] = set()
        self.seen_turn = self.last_shown = None
        self.asked_rebuy = 0.0
        self.answered: dict[str, str] = {}
        self.friends: set[str] = set()  # names of the other bots, so the host can tell them from people
        self.acts: list[float] = []  # seconds from sending an act to the state it caused
        self.pending_act = None
        self.hands: set[str] = set()
        self.kinds: dict[str, int] = {}
        self.errors: list[str] = []
        self.bytes = 0
        self.on_state = None  # called with every state, for tests

    # --- getting in ---

    async def call(self, method: str, path: str, body: dict | None = None) -> dict:
        for wait in (2, 5, 15, 30, 30, 60):
            r = await self.http.request(method, path, json=body, headers=self._cookie())
            if r.status_code != 429:
                break
            await asyncio.sleep(wait + self.rng.random())
        answer = r.json()
        if "error" in answer:
            raise RuntimeError(f"{self.name}: {answer['error']}")
        return answer

    def _cookie(self) -> dict:
        """By hand, because the jar would not send a Secure cookie to a server asked directly over http."""
        return {"Cookie": "; ".join(f"{c.name}={c.value}" for c in self.http.cookies.jar)} if len(self.http.cookies) else {}

    async def create(self, title="Bot table", games=("nlhe",), stakes=None) -> str:
        pin = f"{self.rng.randrange(10**6):06}"
        self.code = (await self.call("POST", "/api/tables", {
            "title": title, "name": self.name, "stack": self.stack, "pin": pin, "games": list(games),
            "stakes": stakes or {"small_blind": 5, "big_blind": 10}}))["code"]
        return self.code

    async def ask(self, code: str) -> None:
        """Ask for a seat and wait for the host."""
        self.code = code
        status = (await self.call("POST", f"/api/t/{code}/request",
                                  {"name": self.name, "stack": self.stack, "note": "a bot"}))["status"]
        while status == "pending":
            await asyncio.sleep(2 + self.rng.random())
            status = (await self.call("GET", f"/api/t/{code}"))["status"]
        if status != "member":
            raise RuntimeError(f"{self.name}: not let in ({status})")

    # --- the socket ---

    async def run(self) -> str:
        """Stay connected until signed out. Returns why it ended."""
        url = re.sub("^http", "ws", self.base) + f"/api/t/{self.code}/ws"
        while True:
            try:
                async with connect(url, origin=self.origin, additional_headers={**self._cookie(), **self.headers},
                                   max_size=2**20, proxy=None) as self.ws:
                    async for text in self.ws:
                        self.bytes += len(text)
                        self._message(json.loads(text))
            except ConnectionClosed:
                pass
            except InvalidStatus as e:
                if e.response.status_code == 404:
                    return "signed out"
            except (OSError, WebSocketException):  # the server is restarting
                pass
            for f in self.waiting.values():
                f.cancel()
            self.waiting.clear()
            self._stop_jobs()
            self.seen_turn = None
            if not self.rejoin or (self.ws and self.ws.close_code in (4001, 4002)):
                return "signed out"
            await asyncio.sleep(1 + self.rng.random() * 2)

    async def send(self, type: str, **fields) -> dict:
        self.ids += 1
        self.waiting[self.ids] = future = asyncio.get_running_loop().create_future()
        await self.ws.send(json.dumps({"id": self.ids, "type": type, **fields}))
        return await asyncio.wait_for(future, 15)

    def _message(self, m: dict) -> None:
        if m.get("type") != "state":
            if (f := self.waiting.pop(m.get("re"), None)) and not f.done():
                f.set_result(m)
            return
        self.state = m
        hand = m["hand"]
        if self.pending_act and hand and (hand["hand"], hand["turn"]) != self.pending_act[0]:
            self.acts.append(time.perf_counter() - self.pending_act[1])
            self.pending_act = None
        if hand and hand["done"]:
            self.hands.add(hand["hand"])
        if self.on_state:
            self.on_state(m)
        self._play(m)

    # --- the person ---

    def _spawn(self, coro) -> None:
        async def quiet():
            try:
                await coro
            except (asyncio.CancelledError, ConnectionClosed, TimeoutError):
                pass
        task = asyncio.create_task(quiet())
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    def _stop_jobs(self) -> None:
        for job in list(self.jobs):
            job.cancel()

    def _play(self, m: dict) -> None:
        hand, me = m["hand"], next((p for p in m["people"] if p["id"] == m["you"]["id"]), None)
        if self.host:
            self._spawn(self._run_table(m))
        if hand and m.get("legal") and (hand["hand"], hand["turn"]) != self.seen_turn:
            self.seen_turn = hand["hand"], hand["turn"]
            self._spawn(self._act(m))
        if (q := m.get("run_twice")) and m["you"]["seat"] in q["seats"] and q.get("yours") is None:
            self._once("run_twice", m["turn_id"] or hand["hand"], "run_twice", yes=self.rng.random() < .6)
        if (q := m.get("flip")) and m["you"]["id"] in q.get("eligible", []):
            self._once("flip", json.dumps(q["eligible"]), "flip_join", yes=self.rng.random() < .8)
        if (q := m.get("choosing")) and q.get("yours"):
            self._once("choose", str(q["deadline"]), "choose_game", game=self.rng.choice(q["games"]))
        if hand and hand["done"] and self.last_shown != hand["hand"]:
            self.last_shown = hand["hand"]
            mine = next((p for p in hand["players"] if p["seat"] == m["you"]["seat"]), None)
            if mine and mine["cards"] and not mine["shown"] and self.rng.random() < .1:
                self._spawn(self.send("show", cards=[0, 1]))
        if me and me["stack"] == 0 and (not hand or hand["done"]) and "rebuy" in m["you"]["can"] \
                and time.monotonic() - self.asked_rebuy > 10:
            self.asked_rebuy = time.monotonic()
            self._spawn(self._after(self.rng.uniform(*self.pace) / 2, "rebuy", amount=self.stack))
        elif me and me["sitting_out"] and me["stack"] and not m.get("legal") and "sit_in" not in self.kinds:
            self.kinds["sit_in"] = 1
            self._spawn(self._sit_in())

    def _once(self, what: str, key: str, type: str, **fields) -> None:
        """Answer a question once, after a moment."""
        if self.answered.get(what) != key:
            self.answered[what] = key
            self._spawn(self._after(min(4, self.rng.uniform(*self.pace)), type, **fields))

    async def _after(self, wait: float, type: str, **fields) -> None:
        await asyncio.sleep(wait)
        await self.send(type, **fields)

    async def _sit_in(self) -> None:
        try:
            await self._after(self.rng.uniform(*self.pace), "sit_in")
        finally:
            self.kinds.pop("sit_in", None)

    async def _act(self, m: dict) -> None:
        hand = m["hand"]
        if self.rng.random() < self.timeouts:
            self.kinds["timeout"] = self.kinds.get("timeout", 0) + 1
            return  # wandered off: the clock runs out and the table sits us out
        low, high = self.pace
        await asyncio.sleep(self.rng.triangular(low, high, low + (high - low) / 4))
        move = decide(m, self.rng)
        self.pending_act = (hand["hand"], hand["turn"]), time.perf_counter()
        answer = await self.send("act", hand=hand["hand"], turn=hand["turn"], **move)
        while answer.get("error") in ("server", "slow_down"):  # nothing was done: press again, as a person would
            self.kinds["try again"] = self.kinds.get("try again", 0) + 1
            await asyncio.sleep(1)
            answer = await self.send("act", hand=hand["hand"], turn=hand["turn"], **move)
        if "error" in answer and answer["error"] != "stale":
            self.errors.append(f"{move['action']}: {answer['error']}")
        self.kinds[move["action"]] = self.kinds.get(move["action"], 0) + 1

    async def _run_table(self, m: dict) -> None:
        """What a friendly host does: let everybody in, hand out chips, deal."""
        key = json.dumps([m["requests"], m.get("rebuys"), m["table"]["status"], [p["stack"] for p in m["people"]]])
        if key == getattr(self, "_host_seen", None):
            return
        self._host_seen = key
        for r in m["requests"]:
            same = next((p for p in m["people"] if p["id"] == r["same_name_as"]), None)
            if r["replaces"] or r["refused"]:
                continue
            if same and same["name"] not in self.friends | {self.name}:
                await self.send("approve", request=r["id"], replaces=same["id"])
            elif same:
                await self.send("approve", request=r["id"], name=f"{r['name'][:16]} {self.rng.randrange(10, 99)}")
            else:
                await self.send("approve", request=r["id"])
        for r in m.get("rebuys") or []:
            if not r["approved"]:
                await self.send("rebuy_answer", person=r["person"], ok=True)
        if "rebuy" not in m["you"]["can"]:
            for p in m["people"]:
                if p["stack"] == 0 and not p["left"] and (not m["hand"] or m["hand"]["done"]):
                    await self.send("set_stack", person=p["id"], stack=self.stack)
        if m["table"]["status"] == "waiting" and sum(p["stack"] > 0 for p in m["people"]) >= 2:
            await self.send("start")

    async def leave(self) -> None:
        self.rejoin = False
        self._stop_jobs()
        try:
            if self.ws:
                await self.ws.send('{"id": 0, "type": "leave"}')
                await asyncio.wait_for(self.ws.wait_closed(), 5)
        except (ConnectionClosed, TimeoutError):
            pass

    async def close(self) -> None:
        self.rejoin = False
        self._stop_jobs()
        if self.ws:
            await self.ws.close()
        await self.http.aclose()


async def main(a) -> int:
    pace = (.05, .2) if a.fast else tuple(a.pace)
    if a.create:
        base, code = a.url.rstrip("/"), None
    else:
        found = re.fullmatch(r"(https?://[^/]+)/t/([\w-]+)/?", a.link)
        if not found:
            sys.exit("That does not look like a table link: http(s)://host/t/CODE")
        base, code = found.groups()
    names = random.sample(NAMES, a.n)
    bots = [Bot(base, name, origin=a.origin, pace=pace, stack=a.stack, timeouts=a.timeouts, host=a.create and i == 0)
            for i, name in enumerate(names)]
    for b in bots:
        b.friends = set(names)
    if a.create:
        code = await bots[0].create(games=a.games.split(","))
        if not a.quiet:
            print(f"Open this link and ask for a seat: {base}/t/{code}", flush=True)
    else:
        print("Asking for seats. Approve them in your table.", flush=True)

    async def life(b: Bot) -> None:
        try:
            if not b.host:
                await asyncio.sleep(b.rng.random() * (0.2 if a.fast else 4))
                await b.ask(code)
            print(f"{b.name} is seated", flush=True)
            print(f"{b.name}: {await b.run()}", flush=True)
        except (RuntimeError, httpx.HTTPError) as e:
            print(f"{b.name} gave up: {e if isinstance(e, RuntimeError) else type(e).__name__}", flush=True)

    stop = asyncio.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(s, stop.set)

    async def until_hands() -> None:
        while not a.hands or max(len(b.hands) for b in bots) < a.hands:
            await asyncio.sleep(.2)

    lives = asyncio.gather(*(life(b) for b in bots))
    ends = [asyncio.create_task(stop.wait()), asyncio.create_task(until_hands()), lives]
    await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
    for b in reversed(bots):  # the host last, so the table is not passed around
        await b.leave()
    for t in ends:
        t.cancel()
    await asyncio.gather(*ends, return_exceptions=True)
    for b in bots:
        await b.close()
    kinds: dict[str, int] = {}
    for b in bots:
        for k, v in b.kinds.items():
            kinds[k] = kinds.get(k, 0) + v
    errors = [e for b in bots for e in b.errors]
    print(f"{max(len(b.hands) for b in bots)} hands. " + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))
    if errors:
        print("Refused by the server:", ", ".join(errors))
    short = a.hands and not stop.is_set() and max(len(b.hands) for b in bots) < a.hands
    if short:
        print("Stopped early")
    return bool(errors or short)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("link", nargs="?", help="join this table")
    p.add_argument("--create", action="store_true", help="a bot creates the table and hosts it")
    p.add_argument("--url", default="http://127.0.0.1:7795", help="server for --create")
    p.add_argument("--origin", help="the site's public address, when --url asks its server directly on the same machine")
    p.add_argument("--quiet", action="store_true", help="for --create: do not print the link")
    p.add_argument("-n", type=int, default=3, choices=range(1, 7), help="how many bots (default 3)")
    p.add_argument("--games", default="nlhe", help="for --create: keys from poker/games.py READY, with commas (default nlhe)")
    p.add_argument("--stack", type=int, default=1000)
    p.add_argument("--pace", type=float, nargs=2, default=(2, 6), metavar=("MIN", "MAX"), help="seconds to think")
    p.add_argument("--fast", action="store_true", help="for tests: hardly think at all")
    p.add_argument("--timeouts", type=float, default=.01, help="chance of letting the clock run out (default 0.01)")
    p.add_argument("--hands", type=int, default=0, help="leave after this many hands")
    args = p.parse_args()
    if bool(args.link) == args.create:
        p.error("give either a table link or --create")
    sys.exit(asyncio.run(main(args)))
