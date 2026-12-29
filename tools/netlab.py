"""Bad-network lab: does everybody see the right table, and does it feel quick? Starts its own server, see docs/NETLAB.md.

  ~/code/games/games/venv/bin/python tools/netlab.py            protocol players, then browsers: two to three minutes
  tools/netlab.py --only protocol | browser    --profiles wifi,lte,train,one-bad    --long    --seed 7
  tools/netlab.py --selftest                   plants bugs in the server and expects each to be caught

Cards, cookies and table codes are never printed. Traces of failures go to ~/data/mixed-games/sync/netlab.
"""
import argparse
import asyncio
import json
import os
import random
import re
import signal
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidHandshake, WebSocketException

from netproxy import PROFILES, Link, Profile, calm
from ports import free_port

ROOT = Path(__file__).resolve().parent.parent
OUT = Path.home() / "data/mixed-games/sync/netlab"
NAMES = ["Ada", "Bruno", "Cleo", "Dmitri", "Esme", "Felix"]
ALL_GAMES = ("nlhe", "pineapple", "plo", "plo6", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "tesseract", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc")  # not pass49: everybody acts on the same turn there, and the judge counts one action a turn
BETS = ("fold", "check", "call", "bet", "raise", "complete", "draw", "draw_keep", "discard", "split")
STACK = 1000
SECRET = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")  # salts are 32 hex digits, ids 16, seals 64
WS_ERRORS = (WebSocketException, InvalidHandshake, OSError, TimeoutError, EOFError)


def project_python() -> str:
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True)
    for root in (ROOT, Path(common.stdout.strip()).parent):
        if (root / ".venv/bin/python").exists():
            return str(root / ".venv/bin/python")
    sys.exit("No .venv with the server's packages. See CLAUDE.md.")


# --- the server ------------------------------------------------------------------------------------

class Server:
    def __init__(self, port: int, name: str, clock: dict, limits: int = 1, plant: str | None = None, fast_disk: bool = False):
        self.port, self.base, self.folder = port, f"http://127.0.0.1:{port}", OUT / f"run-{name}"
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.iterdir():
            old.unlink()
        self.config = {"port": port, "db": str(self.folder / "poker.db"), "journal": str(self.folder / "journal"),
                       "clock": clock, "limits": limits, "plant": plant, "fast_disk": fast_disk}
        self.process = None

    async def start(self) -> "Server":
        with open(self.folder / "server.log", "a") as log:
            self.process = subprocess.Popen([project_python(), str(ROOT / "tools/netserver.py"), json.dumps(self.config)],
                                            cwd=ROOT, stdout=log, stderr=log)
        for _ in range(200):
            if self.process.poll() is not None:
                break
            try:
                _, w = await asyncio.open_connection("127.0.0.1", self.port)
                w.close()
                return self
            except OSError:
                await asyncio.sleep(.05)
        sys.exit(f"The server did not start, see {self.folder}/server.log")

    async def stop(self, how=signal.SIGTERM) -> None:
        if self.process and self.process.poll() is None:
            self.process.send_signal(how)
            try:
                await asyncio.to_thread(self.process.wait, 12)
            except subprocess.TimeoutExpired:
                self.process.kill()
                await asyncio.to_thread(self.process.wait)

    def journal(self) -> list[dict]:
        boot, out = 0, []
        for line in Path(self.config["journal"]).read_text().splitlines():
            m = json.loads(line)
            boot += "boot" in m
            if "boot" not in m:
                out.append({**m, "boot": boot})
        return out

    def log(self) -> str:
        return (self.folder / "server.log").read_text()


class Direct:
    """The same person on a good line straight to the server: the reference for what they should see."""

    def __init__(self, server: Server, code: str, cookie: str, address: str):
        self.url = f"ws://127.0.0.1:{server.port}/api/t/{code}/ws"
        self.args = dict(origin=server.base, additional_headers={"Cookie": cookie, "X-Forwarded-For": address},
                         max_size=2**22, proxy=None, ping_interval=None, close_timeout=.5)
        self.ws, self.state, self.states, self.job, self.n, self.answers, self.pongs = None, None, [], None, 0, {}, 0

    async def __aenter__(self) -> "Direct":
        self.ws = await connect(self.url, **self.args)
        self.job = asyncio.create_task(self._read())
        await self.until(lambda s: True)
        return self

    async def __aexit__(self, *_) -> None:
        await self.ws.close()
        self.job.cancel()
        await asyncio.gather(self.job, return_exceptions=True)

    async def _read(self) -> None:
        try:
            async for text in self.ws:
                m = json.loads(text)
                if m.get("type") == "state":
                    self.state = m
                    self.states.append((time.time(), m))
                elif m.get("type") == "pong":
                    self.pongs += 1
                elif (f := self.answers.get(m.get("re"))) and not f.done():
                    f.set_result(m)
        except WS_ERRORS:
            pass

    async def until(self, test, seconds: float = 8):
        end = time.monotonic() + seconds
        while not (self.state and test(self.state)):
            if time.monotonic() > end:
                raise TimeoutError("the server's own state never came to that")
            await asyncio.sleep(.01)
        return self.state

    async def send(self, type: str, **fields) -> dict:
        self.n += 1
        self.answers[self.n] = future = asyncio.get_running_loop().create_future()
        await self.ws.send(json.dumps({"id": self.n, "type": type, **fields}))
        return await asyncio.wait_for(future, 8)


async def capabilities(server: Server) -> dict:
    """Which of the shared rules this server knows."""
    a, b = [Seat(server, n, f"10.9.0.{i + 1}") for i, n in enumerate(NAMES[:2])]
    code = await a.create()
    await b.ask(code)
    async with a.direct() as host, b.direct_when_in(host) as _:
        await host.send("start")
        state = await host.until(lambda s: s["hand"] and s["timer"])
        await host.ws.send(json.dumps({"type": "ping", "t": 5}))
        chat = [await host.send("chat", text="probe", key="probe-key-1") for _ in range(2)]
        pong = await host.send("pause")
        await asyncio.sleep(.05)
        said = sum(c["text"] == "probe" for c in host.state["chat"])
        caps = {"turn_id": "turn_id" in state, "boot": "boot" in state, "key": all("error" not in c for c in chat) and said == 1,
                "applied version": "version" in pong, "ping": host.pongs > 0}
    await a.http.aclose()
    await b.http.aclose()
    return caps


class Seat:
    """How somebody gets to a table: over HTTP, straight to the server."""

    def __init__(self, server: Server, name: str, address: str):
        self.server, self.name, self.address, self.code = server, name, address, ""
        self.http = httpx.AsyncClient(base_url=server.base, headers={"Origin": server.base, "X-Forwarded-For": address}, timeout=15)

    async def post(self, path: str, body: dict) -> dict:
        answer = (await self.http.post(path, json=body)).json()
        if "error" in answer:
            raise RuntimeError(f"{self.name}: {path.rsplit('/', 1)[1]} said {answer['error']}")
        return answer

    async def create(self, games=("nlhe",), stack=STACK, **settings) -> str:
        self.code = (await self.post("/api/tables", {"title": "Lab", "name": self.name, "stack": stack, "pin": "135790",
                                                     "games": list(games), "stakes": {"small_blind": 5, "big_blind": 10}, **settings}))["code"]
        return self.code

    async def ask(self, code: str, stack=STACK) -> None:
        self.code = code
        await self.post(f"/api/t/{code}/request", {"name": self.name, "stack": stack})

    @property
    def cookie(self) -> str:
        return "; ".join(f"{c.name}={c.value}" for c in self.http.cookies.jar)

    def direct(self) -> "Direct":
        return Direct(self.server, self.code, self.cookie, self.address)

    def direct_when_in(self, host: "Direct") -> "Admitted":
        return Admitted(self, host)


class Admitted:
    def __init__(self, seat: Seat, host: Direct):
        self.seat, self.host = seat, host

    async def __aenter__(self) -> Direct:
        await admit(self.host, 1)
        self.watcher = self.seat.direct()
        return await self.watcher.__aenter__()

    async def __aexit__(self, *_) -> None:
        await self.watcher.__aexit__()


async def admit(host: Direct, count: int) -> None:
    await host.until(lambda s: len(s["requests"]) == count)
    for r in host.state["requests"]:
        answer = await host.send("approve", request=r["id"])
        assert "ok" in answer, answer


# --- checks on every message ------------------------------------------------------------------------

def leaks(m: dict, text: str, logs: dict) -> list[str]:
    """Anything in this message that its reader may not see: a face on a hidden card, or a salt outside the public ones.
    `logs`: the public logs of past hands, which say what was turned up in them."""
    me, public, out = m["you"]["id"], set(), []
    hands = [(h, h.get("shown") or {}, h.get("rabbit"), True) for h in m["history"]]
    if m["hand"]:
        hands.append((m["hand"], m["shown"], m["rabbit"], False))
    for h, shown, rabbit, past in hands:
        public |= {c["salt"] for c in (*h["board"], *(c for b in h.get("boards") or [] for c in b), *(rabbit or {"cards": []})["cards"], *(c for cs in shown.values() for c in cs))}
        log = h.get("log") or logs.get(h["hand"], [])
        opened = [(e["seat"], e["card"]) for e in log if e["type"] == "draw_open"]
        public |= {c["salt"] for _, c in opened}
        gone = {e["seat"] for e in [e for e in log if e["type"] in BETS][:-1] if e["type"] == "fold"}  # not the fold a roll decided
        for p in h["players"]:
            mine = p["person"] == me and not past
            taken = {c["card"] for seat, c in opened if seat == p["seat"] and not p["folded"]}  # the card drawn face up
            up = [c for c in p["cards"] if c.get("card") in taken]
            if mine or p["shown"] and not p["folded"] or h.get("roll") and p["seat"] not in gone:
                public |= {c["salt"] for c in p["cards"] if "salt" in c}
                if p["shown"] and not past and not any(e["type"] == "show" and e["seat"] == p["seat"] for e in h["log"]):
                    out.append("cards marked as shown without a showdown")
            elif public.update(c["salt"] for c in up) or any(c != {"down": True} and c not in up for c in p["cards"]):
                out.append("a face on somebody else's hidden card")
    if set(SECRET.findall(text)) - public:
        out.append("a salt that is not for this reader")
    return out


def chips_wrong(m: dict) -> str | None:
    h, ledger = m["hand"], m["ledger"]
    on_table = sum(p["stack"] for p in m["people"]) + (h["pot"] if h and not h["done"] else 0)
    owned = sum(r["stack"] for r in ledger if r["person"] in {p["id"] for p in m["people"]})
    if sum(r["net"] for r in ledger):
        return "the ledger does not add up to 0"
    if on_table != owned or sum(r["stack"] for r in ledger) != sum(r["bought_in"] for r in ledger):
        return f"{on_table} chips on the table, {owned} owned"
    return None


def view(m: dict) -> dict:
    return {k: v for k, v in m.items() if k not in ("version", "now")}


def differences(a, b, path="") -> list[str]:
    """Where two states differ. Paths only, never values: they may be cards."""
    if type(a) is type(b) is dict:
        return [d for k in sorted(a.keys() | b.keys()) for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
    if type(a) is type(b) is list and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [path or "all"]


# --- protocol players ---------------------------------------------------------------------------------

@dataclass(eq=False)
class Intent:
    """One thing a player wanted, however often it was sent."""
    kind: str
    fields: dict
    key: str
    at: float
    boot: object
    trick: str = ""  # what was wrong with it on purpose
    sends: int = 0
    answers: list = field(default_factory=list)
    unknown: bool = False  # the connection went and this kind is not sent again
    restarted: bool = False  # the server restarted while it was open

    @property
    def turn(self) -> tuple:
        return self.fields.get("hand"), self.fields.get("turn")


class Player:
    """A browser without a screen that follows the shared rules, played by somebody impatient."""

    def __init__(self, table: "LabTable", seat: Seat, link: Link, seed: str):
        self.table, self.seat, self.link, self.rng, self.speed = table, seat, link, random.Random(seed), link.speed
        self.ws, self.state, self.version, self.heard = None, None, 0, 0.0
        self.n, self.ids, self.open, self.intents = 0, {}, [], []
        self.jobs: set[asyncio.Task] = set()
        self.trace: deque = deque(maxlen=400)
        self.boot = self.seen_turn = self.old_turn = self.busy = self.asked = None
        self.connects, self.first, self.over, self.offsets = 0, True, False, []

    def bad(self, what: str, detail: str = "") -> None:
        self.table.bad(what, f"{self.seat.name}: {detail}" if detail else self.seat.name)

    def note(self, *event) -> None:
        self.trace.append([round(time.time(), 4), *event])

    # --- the line ---

    async def life(self) -> None:
        url = f"{self.link.base.replace('http', 'ws')}/api/t/{self.seat.code}/ws"
        while not self.over:
            try:
                ws = await connect(url, origin=self.link.base, additional_headers={"Cookie": self.seat.cookie}, max_size=2**22,
                                   proxy=None, ping_interval=None, open_timeout=8 / self.speed + .5, close_timeout=.2, compression=None)
            except WS_ERRORS as e:
                self.note("no connection", type(e).__name__)
                await asyncio.sleep(self.rng.uniform(.5, 1.5) / self.speed)
                continue
            self.ws, self.first, self.heard = ws, True, time.monotonic()
            self.connects += 1
            self.table.stirred = time.monotonic()
            self.note("connected")
            dog = asyncio.create_task(self._watchdog(ws))
            try:
                async for text in ws:
                    self.heard = time.monotonic()
                    self._message(text)
            except WS_ERRORS:
                pass
            finally:
                dog.cancel()
                if ws.close_code != 1006 or not self.over:
                    ws.transport.abort()
            self.note("closed", ws.close_code)
            if ws.close_code in (4001, 1003, 1008, 1009):
                self.bad("signed out", f"code {ws.close_code}")
                return
            if ws.close_code == 4002:
                self.bad("signed out", "the live tab was closed as the oldest one")
            self.ws, self.table.stirred = None, time.monotonic()
            await asyncio.sleep(self.rng.uniform(.2, 1) / self.speed)

    async def _watchdog(self, ws) -> None:
        """A dead socket is noticed because an answer is missing, about 5 s after the last sign of life."""
        beat = 2.5 / self.speed
        while True:
            await asyncio.sleep(beat)
            quiet = time.monotonic() - self.heard
            if quiet > 2 * beat + .15:
                self.note("line is dead")
                return ws.transport.abort()
            try:
                await ws.send(json.dumps({"type": "ping", "t": time.time() * 1000} if self.table.caps["ping"] else {"id": "alive", "type": "alive"}))
            except WS_ERRORS:
                return

    # --- what comes in ---

    def _message(self, text: str) -> None:
        m = json.loads(text)
        if m.get("type") == "state":
            return self._state(m, text)
        if m.get("type") == "pong":
            now = time.time() * 1000
            self.offsets.append((now - m["t"], m["now"] - (now + m["t"]) / 2))
            return
        if "re" not in m:
            return self.bad("unknown message", str(m.get("type")))
        if m["re"] == "alive":
            return
        it = self.ids.get(m["re"])
        if not it:
            return self.bad("answer nobody asked for", str(m.get("error")))
        answer = {k: v for k, v in m.items() if k != "re"}
        self.note("answer", m["re"], answer)
        if it.answers and self.table.caps["key"] and not it.restarted and {**answer, "version": 0} != {**it.answers[0], "version": 0}:
            self.bad("resend answered differently", f"{it.kind}: {it.answers[0]} then {answer}")
        it.answers.append(answer)
        if it in self.open:
            self.open.remove(it)
        if "version" in answer and answer["version"] > self.version:
            self.bad("answer before its state", it.kind)

    def _state(self, m: dict, text: str) -> None:
        t, hand = self.table, m["hand"]
        self.note("state", m["version"], hand and hand["hand"], hand and hand["turn"])
        t.states += 1
        t.bytes += len(text)
        if m["version"] <= self.version and (self.boot is None or m.get("boot") == self.boot):
            self.bad("version did not rise")
        now = view(m)
        # Somebody's line that drops and returns at once may leave an equal pair, with the change in between skipped. That
        # hides nothing, so only tables with good lines count, and only calm moments.
        if not self.first and self.state and now == view(self.state) and t.steady and time.monotonic() - t.stirred > 1:
            self.bad("unchanged view sent")
        for problem in leaks(m, text, t.logs):
            self.bad("leak", problem)
        if problem := chips_wrong(m):
            self.bad("chips", problem)
        said = Counter(c["text"] for c in m["chat"])
        if any(n > 1 for n in said.values()):
            self.bad("done twice", "chat")
        if hand:
            t.public(self, hand)
            if (hand["to_act"] is None) == bool(m["timer"]) or hand["done"] and m["timer"] or m["timer"] and m["timer"]["seat"] != hand["to_act"]:
                self.bad("state contradicts itself", "timer and turn")
        self.state, self.version = m, m["version"]
        restarted = m.get("boot") != self.boot and self.boot is not None
        self.boot = m.get("boot")
        if self.first:
            self.first = False
            self.busy = None
            for it in list(self.open):
                it.restarted |= restarted
                if it.kind == "act" or self.table.caps["key"] and not restarted:
                    self._spawn(self._send(it))
                else:
                    it.unknown = True
                    self.open.remove(it)
        if not t.frozen:
            self._play(m)

    # --- the person ---

    def _spawn(self, coro) -> None:
        async def quiet():
            try:
                await coro
            except WS_ERRORS:
                pass  # it stays open and is sent again after the reconnect
        self.jobs.add(task := asyncio.create_task(quiet()))
        task.add_done_callback(self.jobs.discard)

    async def _send(self, it: Intent) -> None:
        self.n += 1
        it.sends += 1
        self.ids[self.n] = it
        extra = {"key": it.key} if self.table.caps["key"] else {}
        self.note("send", self.n, it.kind, it.trick, {k: v for k, v in it.fields.items() if k != "text"})
        fields = dict(it.fields)
        if it.kind == "act" and "turn_id" in fields and not it.trick and int(it.key[-1], 16) % 2:
            del fields["hand"], fields["turn"]  # the turn id alone must do
        if self.ws:
            await self.ws.send(json.dumps({"id": self.n, "type": it.kind, **fields, **extra}))

    async def want(self, kind: str, trick: str = "", wait: float = 0, times: int = 1, **fields) -> Intent:
        if wait:
            await asyncio.sleep(wait)
        it = Intent(kind, fields, f"k{self.rng.getrandbits(64):016x}", time.time(), self.boot, trick)
        self.intents.append(it)
        self.open.append(it)
        for _ in range(times):
            await self._send(it)
        return it

    def _play(self, m: dict) -> None:
        rng, hand, pause = self.rng, m["hand"], lambda a, b: self.rng.uniform(a, b) / self.speed
        me = next(p for p in m["people"] if p["id"] == m["you"]["id"])
        turn = m["turn_id"] or hand and (hand["hand"], hand["turn"])
        if m.get("legal") and turn != self.seen_turn:
            self.seen_turn = turn
            self._spawn(self._act(m))
        elif (ask := m.get("run_twice")) and ask.get("yours", 0) is None and self.asked != m["turn_id"]:
            self.asked = m["turn_id"]
            self._spawn(self.want("run_twice", wait=pause(.1, 2), turn_id=m["turn_id"], yes=rng.random() < .8))
        elif (flip := m.get("flip")) and flip["yours"] is None and m["you"]["id"] in flip["eligible"] and not self.waiting("flip_join"):
            self._spawn(self.want("flip_join", wait=pause(.1, 1), yes=rng.random() < .8))
        elif "flip_start" in m["you"]["can"] and hand and not m["flip"] and not m["flip_next"] and not m["you"]["flip_wait"] and rng.random() < .01:
            self._spawn(self.want("flip_start", amount=50))
        elif (choice := m["choosing"]) and choice["yours"] and not self.waiting("choose_game") and rng.random() < .9:
            self._spawn(self.want("choose_game", wait=pause(.1, 2), times=rng.choice((1, 2)), game=rng.choice(choice["games"]),
                                  bomb=bool(choice["bomb"]) and rng.random() < .3))  # two boards come by the fixed rotation: see `double`
        elif hand and not hand["done"] and not m.get("legal") and rng.random() < .02:
            self._spawn(self.want("act", "not my turn", **self._token(m), action="fold"))
        if rng.random() < .02:
            self._spawn(self.want("chat", times=rng.choice((1, 1, 2)) if self.table.caps["key"] else 1, text=f"c{rng.getrandbits(48):x}"))
        if hand and hand["done"] and rng.random() < .03:
            self._spawn(self.want("rabbit", hand=hand["hand"]))
        for r in m["rebuys"]:
            if not r["approved"] and "rebuy_answer" in m["you"]["can"] and not self.waiting("rebuy_answer"):
                self._spawn(self.want("rebuy_answer", person=r["person"], ok=True))
        if me["stack"] == 0 and (not hand or hand["done"]) and not m["rebuys"] and not self.waiting("rebuy"):
            self._spawn(self.want("rebuy", times=rng.choice((1, 2)) if self.table.caps["key"] else 1, amount=STACK))
        elif me["sitting_out"] and me["stack"] and not self.waiting("sit_in"):
            self._spawn(self.want("sit_in", wait=pause(.2, 2)))

    def waiting(self, kind: str) -> bool:
        """Asked already: still open, or so short ago that the state may not show it yet."""
        last = next((i for i in reversed(self.intents) if i.kind == kind), None)
        return bool(last and (last in self.open or time.time() - last.at < 3 / self.speed))

    def _token(self, m: dict) -> dict:
        t = {"hand": m["hand"]["hand"], "turn": m["hand"]["turn"]}
        return t | ({"turn_id": m["turn_id"]} if self.table.caps["turn_id"] else {})

    def _choose(self, m: dict) -> dict:
        legal, rng = m["legal"], self.rng
        if legal["draw"]:
            cards = rng.sample(range(first := legal["draw"].get("from", 0), first + 5), min(rng.choice((0, 1, 1, 2, 3, 5)), legal["draw"]["max"]))
            return {"action": "draw", "cards": cards} | ({"open": True} if legal["draw"]["open"] and len(cards) == 1 and rng.random() < .6 else {})
        if legal["draw_keep"]:
            return {"action": "draw_keep", "keep": rng.random() < .5}
        if pick := legal.get("pick"):
            return {"action": pick["do"], "cards": rng.sample(range(3 if pick["do"] == "discard" else 6), pick["count"])}
        raise_, dice = legal["raise"], rng.random()
        if raise_ and dice < .2:
            amount = rng.choice((raise_["min"], raise_["min"], raise_["max"], rng.randint(raise_["min"], raise_["max"])))
            return {"action": raise_["kind"], "amount": amount}
        if legal["check"]:
            return {"action": "check"}
        return {"action": "call" if legal["call"] is not None and dice < .8 else "fold"}

    async def _act(self, m: dict) -> None:
        rng, token = self.rng, self._token(m)
        old, self.old_turn = self.old_turn, token
        if old == token:
            old = None  # the same turn again, after a rest or a reconnect
        if old and rng.random() < .1:
            self._spawn(self.want("act", "old turn", **old, action=rng.choice(("fold", "check", "call"))))
        if old and self.table.caps["turn_id"] and rng.random() < .05:
            self._spawn(self.want("act", "old turn_id", **{**token, "turn_id": old["turn_id"]}, action="fold"))
        dice = rng.random()
        if dice < .01:
            return  # let the clock run out
        if dice < .05:  # as close to the end of the clock as it gets
            ends = m["timer"]["bank_deadline"] / 1000 - time.time() - self.link.profile.rtt / 2 / self.speed
            await asyncio.sleep(max(0, ends + rng.uniform(-.02, .02)))
        else:
            await asyncio.sleep(rng.uniform(.05, .4) / self.speed)
        if self.table.frozen:
            self.seen_turn = None
            return
        legal = m["legal"]
        if legal["roll"] and rng.random() < .5:
            await self.want("roll_offer", times=rng.choice((1, 2)), turn_id=m["turn_id"], call=rng.randint(5, 95))
            return
        move = self._choose(m)
        it = await self.want("act", times=rng.choice((1, 1, 1, 2, 3)), **token, **move)
        if rng.random() < .05:  # another tab, another choice
            await self.want("act", "second choice", **token, action="fold")
        if rng.random() < .05:
            await asyncio.sleep(rng.uniform(.1, 2) / self.speed)
            await self._send(it)  # long after it was answered


class LabTable:
    """One table, its players, and the judge of what happened there."""

    def __init__(self, server: Server, name: str, profiles: list[Profile], seed: int, speed: float, caps: dict):
        self.server, self.name, self.profiles, self.seed, self.speed, self.caps = server, name, profiles, seed, speed, caps
        self.players: list[Player] = []
        self.problems: dict[str, list[str]] = defaultdict(list)
        self.logs: dict[str, list] = {}  # hand -> the longest public log anybody saw
        self.games: dict[str, str] = {}  # hand -> what was played
        self.states = self.bytes = self.rests = 0
        self.steady = not any(p.fault_every for p in profiles)
        self.stirred = 0.0  # when somebody last came or went
        self.frozen = False
        self.lives: list[asyncio.Task] = []

    def bad(self, what: str, detail: str = "") -> None:
        self.problems[what].append(detail)

    def public(self, player: Player, hand: dict) -> None:
        """Everybody must be told the same story, and it is never rewritten."""
        old, new = self.logs.get(hand["hand"], []), hand["log"]
        self.games[hand["hand"]] = f"{hand['game']}{' flip' if hand.get('kind') else ''}{' bomb' if hand['bomb'] else ''}{' double' if hand.get('double') else ''}{' rolled' if hand.get('roll') else ''}"
        n = min(len(old), len(new))
        if old[:n] != new[:n]:
            player.bad("history was rewritten")
        if len(new) > len(old):
            self.logs[hand["hand"]] = new

    async def open(self, number: int) -> "LabTable":
        seats = [Seat(self.server, NAMES[i], f"10.{number // 200}.{number % 200}.{i + 1}") for i in range(len(self.profiles))]
        code = await seats[0].create(ALL_GAMES, rotate_every=2, bomb=2, double=True, choice=("off", "hand", "orbit")[number % 3])
        for s in seats[1:]:
            await s.ask(code)
        async with seats[0].direct() as host:
            await admit(host, len(seats) - 1)
            await host.send("start")
        for i, (seat, profile) in enumerate(zip(seats, self.profiles)):
            link = await Link(self.server.port, profile, f"{self.seed}/{i}", seat.address, self.speed).open()
            self.players.append(Player(self, seat, link, f"{self.seed}/{i}/player"))
        self.lives = [asyncio.create_task(p.life()) for p in self.players]
        return self

    async def rest(self, final: bool = False) -> None:
        """Everybody stops, the line heals: now each player must have exactly what the server would tell them."""
        self.frozen = True
        for p in self.players:
            p.link.quiet = True
        self.stirred = time.monotonic()
        if final:
            async with self.players[0].seat.direct() as host:
                await host.send("pause")
        await asyncio.gather(*(self._settles(p, final) for p in self.players))
        self.rests += 1
        if final:
            return
        self.frozen = False
        for p in self.players:
            p.link.quiet = False
            p.seen_turn = None
            if p.state:
                p._play(p.state)

    async def _settles(self, p: Player, final: bool) -> None:
        """Compared with a second tab on a good line, for most of a second: the clock still moves the table now and then, and
        every change must arrive within the time this line needs, not only the last one."""
        line = p.link.profile
        allowed = .35 + (2 * line.rtt + line.stall_s[1] * bool(line.stall)) / self.speed
        start = time.monotonic()
        # At the very end the clock plays the hand out, and one with a draw has up to 30 turns.
        end, diff, right, tabs = start + (20 if final else 6) + 10 / self.speed, ["the server did not answer"], 0.0, 0
        seen = None
        while time.monotonic() < end:
            self.stirred = time.monotonic()  # a new tab is told the state, and so are the person's other tabs
            try:
                async with p.seat.direct() as fresh:
                    while (now := time.monotonic()) < end and fresh.ws.close_code is None:
                        self.stirred = now
                        if seen != (seen := (p.state and p.state["version"], id(fresh.state))):
                            diff = differences(view(p.state), view(fresh.state)) if p.state else ["no state at all"]
                        if not p.ws or p.link.lost(p.ws.local_address[1]) or tabs != p.connects:
                            right, tabs = 0.0, p.connects  # not back yet
                        elif not diff:
                            right = now
                        elif right and now - right > allowed:
                            return p.bad("wrong table at rest", f"behind for {now - right:.1f} s: {', '.join(diff[:6])}")
                        done = not p.open and not (fresh.state["hand"] and not fresh.state["hand"]["done"]) if final else now - start > .9
                        if right == now and done:
                            return
                        await asyncio.sleep(.03)
            except WS_ERRORS:
                await asyncio.sleep(.1)
        if diff:
            p.bad("wrong table at rest", ", ".join(diff[:6]))

    async def close(self) -> None:
        for p in self.players:
            p.over = True
        tasks = [*self.lives, *(j for p in self.players for j in p.jobs)]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for p in self.players:
            await p.link.close()
            await p.seat.http.aclose()

    # --- the verdict ---

    def judge(self, journal: list[dict]) -> None:
        bets = {h: [e for e in log if e["type"] in BETS] for h, log in self.logs.items()}
        mine = {p.state["you"]["id"]: p for p in self.players if p.state}
        done = Counter()
        applied = defaultdict(list)
        for j in journal:
            if j["person"] not in mine:
                continue
            p = mine[j["person"]]
            done[j["boot"], j["hand"], j["turn"]] += 1
            move = (j["hand"], j["turn"], j["action"], j["amount"])
            applied[j["person"], *move].append(j)
            meant = [i for i in p.intents if i.kind == "act" and (*i.turn, i.fields["action"], i.fields.get("amount")) == move]
            if not meant:
                p.bad("applied to another turn than intended", f"turn {j['turn']}: {j['action']}")
            elif all(i.trick in ("old turn_id", "not my turn") for i in meant):
                p.bad("applied to another turn than intended", f"turn {j['turn']}: {meant[0].trick}")
        if any(n > 1 for n in done.values()):
            self.bad("done twice", "one turn acted twice")
        for pid, p in mine.items():
            for i in p.intents:
                if not i.answers:
                    if not i.unknown:
                        p.bad("no answer", f"{i.kind} {i.trick}, sent {i.sends} times")
                    continue
                if i.kind != "act":
                    continue
                first, (hand, turn) = i.answers[0], i.turn
                move = i.fields["action"], i.fields.get("amount")
                log = bets.get(hand, [])
                entry = log[turn] if turn < len(log) else None
                if "ok" in first:
                    same = entry and entry["seat"] == p.state["you"]["seat"] and entry["type"] == move[0] \
                        and entry.get("count") == (len(i.fields["cards"]) if move[0] == "draw" else None) and entry.get("keep") == i.fields.get("keep")
                    if entry is None and hand == p.state["hand"]["hand"] or entry and not same or same and move[1] and entry["amount"] != move[1]:
                        p.bad("said yes, did not do it", f"turn {turn}: {move[0]}")
                    if i.trick in ("old turn", "old turn_id", "not my turn"):
                        p.bad("accepted a wrong action", i.trick)
                elif first["error"] == "stale":
                    twins = [x for x in p.intents if x is not i and x.kind == "act" and x.turn == i.turn and (x.fields["action"], x.fields.get("amount")) == move]
                    if applied[pid, hand, turn, *move] and not twins and not i.restarted:
                        p.bad("did it, but the resend said stale", f"turn {turn}")
                    if i.sends > 1 and applied[pid, hand, turn, *move] and i.restarted:
                        pass  # the memory of keys does not survive a restart: allowed
                elif first["error"] != "not_your_turn" or i.trick == "":
                    p.bad("refused a good action", f"{move[0]}: {first['error']}")
            line = next(r for r in p.state["ledger"] if r["person"] == pid)
            rebuys = [i for i in p.intents if i.kind == "rebuy"]
            sure = sum("ok" in i.answers[0] for i in rebuys if i.answers)
            maybe = sum(not i.answers or i.restarted for i in rebuys)
            waiting = len([r for r in p.state["rebuys"] if r["person"] == pid])
            got = (line["bought_in"] - STACK) / STACK
            if not sure - waiting <= got <= sure + maybe:
                p.bad("chips", f"{got:g} rebuys landed, {sure} confirmed")

    @property
    def hands(self) -> int:
        return len(self.logs)

    def save(self) -> Path:
        path = OUT / f"fail-{self.name}-seed{self.seed}.json"
        path.write_text(json.dumps({"seed": self.seed, "profiles": [p.name for p in self.profiles], "problems": self.problems,
                                    "players": {p.seat.name: {"faults": p.link.faults, "trace": list(p.trace)} for p in self.players}}, indent=1))
        path.chmod(0o600)
        return path


CHECKS = [  # name in the table, problems it covers, rule it needs
    ("chips conserved", ["chips"], None),
    ("no action applied twice", ["done twice"], None),
    ("no action on another turn", ["applied to another turn than intended", "accepted a wrong action"], None),
    ("yes means it was done", ["said yes, did not do it"], None),
    ("good actions are not refused", ["refused a good action"], None),
    ("every command answered", ["no answer", "answer nobody asked for"], None),
    ("a resend gets the first answer", ["did it, but the resend said stale", "resend answered differently"], "key"),
    ("answer not before its state", ["answer before its state"], "applied version"),
    ("versions only rise", ["version did not rise"], None),
    ("unchanged views are not sent", ["unchanged view sent"], None),
    ("one story for everybody", ["history was rewritten", "state contradicts itself"], None),
    ("right table at rest", ["wrong table at rest"], None),
    ("no hidden cards in the traffic", ["leak", "unknown message"], None),
    ("nobody thrown out", ["signed out"], None),
    ("server log is empty", ["server log"], None),
]


class Lag:
    """How late this process and the server were by themselves. A lab that cannot keep up measures the machine, not the game."""

    def __init__(self, server: Server):
        self.server, self.own, self.theirs = server, [], []
        self.tasks = [asyncio.create_task(self._watch()), asyncio.create_task(self._ask())]

    async def _watch(self) -> None:
        while True:
            at = time.monotonic()
            await asyncio.sleep(.01)
            self.own.append((time.monotonic() - at - .01) * 1000)

    async def _ask(self) -> None:
        """An empty page, straight from the server."""
        while True:
            at = time.monotonic()
            try:
                r, w = await asyncio.open_connection("127.0.0.1", self.server.port)
                w.write(b"GET /static/none HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
                if await r.read(1):
                    self.theirs.append((time.monotonic() - at) * 1000)
                w.close()
            except OSError:
                pass  # restarting
            await asyncio.sleep(.1)

    def stop(self) -> str:
        for t in self.tasks:
            t.cancel()
        self.p95 = [sorted(x)[int(.95 * len(x))] if x else 0 for x in (self.own, self.theirs)]
        self.busy = max(self.p95) > 150
        return (f"Late by itself (p95): the lab {self.p95[0]:.0f} ms, the server {self.p95[1]:.0f} ms"
                + (". TOO BUSY: use fewer --tables or a quieter machine, failures may be the machine's" if self.busy else ""))


async def protocol(a, report: "Report", port: int, plant: str | None = None, seconds: float = 0, restarts: bool = True) -> dict[str, list[str]]:
    speed, seconds = a.speed, seconds or (240 if a.long else 25)
    server = await Server(port, f"protocol{'-' + plant if plant else ''}", limits=1000,
                          clock={"turn": .5, "bank": .2, "bank_refill": .1, "between_hands": .06, "ask": .4, "runout": .06, "flip": .5, "roll": .1, "choose": .6}, plant=plant, fast_disk=True).start()
    tables: list[LabTable] = []
    try:
        caps = await capabilities(server)
        if not plant:
            report.caps = caps
        w, l, t = PROFILES["wifi"], PROFILES["lte"], PROFILES["train"]
        kinds = {"wifi": [w, w, w], "lte": [l, l, l, l], "train": [t, t, t], "one-bad": [w, w, t], "train6": [t] * 6}
        names = [k for k in kinds if a.profiles is None or k.removesuffix("6") in a.profiles]
        for i in range(a.tables):
            kind = names[i % len(names)]
            tables.append(LabTable(server, kind, kinds[kind], a.seed + i, speed, caps))
        for i in range(0, len(tables), 5):
            await asyncio.gather(*(t.open(i + k + 1) for k, t in enumerate(tables[i:i + 5])))
        start, plan, resting = time.monotonic(), [], 0.0
        lag = Lag(server)
        if restarts:
            plan = [(seconds * f, how) for f, how in ((.35, signal.SIGTERM), (.7, signal.SIGKILL))]
        rests = [seconds * f for f in ([.2, .55, .85] if not a.long else [i / 20 for i in range(1, 20) if i not in (7, 14)])]
        while (at := time.monotonic() - start) < seconds:
            if plan and at > plan[0][0]:
                await server.stop(plan.pop(0)[1])
                await server.start()
            if rests and at > rests[0]:
                rests.pop(0)
                before = time.monotonic()
                await asyncio.gather(*(t.rest() for t in tables))
                resting += time.monotonic() - before
            await asyncio.sleep(.05)
        took, late = time.monotonic() - start, lag.stop()
        await asyncio.gather(*(t.rest(final=True) for t in tables))
        await asyncio.sleep(.1)
    finally:
        await asyncio.gather(*(t.close() for t in tables))
        await server.stop()
    journal = server.journal()
    for t in tables:
        t.judge(journal)
    if log := server.log():
        tables[0].bad("server log", f"{len(log.splitlines())} lines")
    found: dict[str, list[str]] = defaultdict(list)
    for t in tables:
        for what, details in t.problems.items():
            found[what].append(f"{len(details)}x {t.name} seed {t.seed}: {details[0]}")
    if plant:
        return found
    acts = [i for t in tables for p in t.players for i in p.intents if i.kind == "act"]
    report.say(f"Protocol: {sum(t.hands for t in tables)} hands at {len(tables)} tables in {took:.0f} s (network and clocks {speed:g} times faster), "
               f"{len(acts)} actions sent {sum(i.sends for i in acts)} times, {sum(bool(i.trick) for i in acts)} wrong on purpose, "
               f"{len(journal)} applied, {sum(t.states for t in tables)} states of {sum(t.bytes for t in tables) / max(1, sum(t.states for t in tables)) / 1024:.1f} KB, "
               f"{sum(len(p.link.faults) for t in tables for p in t.players)} faults, {sum(p.connects for t in tables for p in t.players)} connections, "
               f"{2 if restarts else 0} server restarts, {sum(t.rests for t in tables)} rests in {resting:.0f} s. Hands per table: "
               + ", ".join(f"{t.name} {t.hands}" for t in tables[:len(names)]) + f". {late}")
    report.say("Games: " + ", ".join(f"{n} {k}" for k, n in Counter(g for t in tables for g in t.games.values()).most_common()) + "; "
               + ", ".join(f"{n} {k}" for k, n in Counter(e["type"] for t in tables for log in t.logs.values() for e in log if e["type"].startswith("draw") or e["type"] == "reshuffle").items()))
    kinds = Counter(i.kind for t in tables for p in t.players for i in p.intents if i.answers and "ok" in i.answers[0])
    report.say("Commands that counted: " + ", ".join(f"{n} {k}" for k, n in kinds.most_common()))
    for name, covers, needs in CHECKS:
        hits = [h for c in covers for h in found.get(c, [])]
        n = sum(int(h.split("x", 1)[0]) for h in hits)
        ready = needs is None or caps[needs]
        report.row("protocol", name, n=n, verdict=("not there yet" if not ready else "FAIL" if hits else "pass"), hits=hits)
    for t in tables:
        if t.problems:
            t.save()
    return found


# --- browsers -------------------------------------------------------------------------------------------

IN_PAGE = """
(() => {
  const now = () => performance.timeOrigin + performance.now();
  const lab = window.__lab = {net: [], press: [], snaps: [], gaps: [], rings: [], last: null, frames: 0};
  const WS = window.WebSocket;
  window.WebSocket = class extends WS {
    constructor(...a) {
      super(...a); lab.net.push([now(), 'new']);
      this.addEventListener('message', e => { const m = JSON.parse(e.data); if (m.type == 'state') { lab.last = m; lab.size = e.data.length; lab.net.push([now(), 'state', m.version, m.hand && m.hand.hand, m.hand && m.hand.turn]); } });
      this.addEventListener('close', e => lab.net.push([now(), 'close', e.code]));
    }
  };
  addEventListener('click', e => { const b = e.target.closest?.('.bar .go button'); if (!b) return;
    const p = [performance.timeOrigin + e.timeStamp, b.innerText, false]; lab.press.push(p);
    setTimeout(() => { p[2] = !document.querySelector('.bar:not(.wait) .go'); }); // on a phone the first Raise only opens the sizes
  }, true);
  const text = e => e ? e.textContent : '';
  const look = () => {
    const seats = [...document.querySelectorAll('.ptable .seat')];
    if (!seats.length) return null;
    const pot = document.querySelector('.ptable .pot'), bar = document.querySelector('.ptable .bar');
    return {
      seats: seats.map(s => s.classList.contains('empty') ? null : [text(s.querySelector('.st')), s.classList.contains('act'), text(s.querySelector('.n'))]),
      bets: [...document.querySelectorAll('.ptable .chips:not(.ghost) .amt')].map(text).sort(),
      pot: pot.classList.contains('off') ? [] : [...pot.querySelectorAll('span')].map(text),
      cards: [...document.querySelectorAll('.ptable .card')].map(c => c.code).filter(Boolean).sort(),
      bar: bar.classList.contains('before') ? 'before' : bar.classList.contains('wait') ? 'wait' : 'act'};
  };
  let was = '', before = 0, ringed = 0;
  const frame = () => {
    const t = now(); lab.frames++;
    if (before && t - before > 20) lab.gaps.push([before, t - before]);
    before = t;
    const s = look(), j = JSON.stringify(s);
    if (j != was) { was = j; lab.snaps.push([t, s]); }
    if (t - ringed > 200) {
      ringed = t;
      const r = document.querySelector('.ptable .seat.act .ring'), an = r && r.getAnimations()[0], d = lab.last?.timer?.deadline;
      if (an && d && !r.closest('.bank')) { const w = now(); lab.rings.push([d, w + an.effect.getComputedTiming().endTime - an.currentTime]); }
    }
    requestAnimationFrame(frame);
  };
  addEventListener('DOMContentLoaded', frame);
})();
"""
WRONG_CLOCK = "(() => { const real = Date.now; Date.now = () => real.call(Date) + 95000; })();"  # a laptop whose clock is off
LIE = """setInterval(() => { const e = document.querySelector('.ptable .seat:not(.empty) .st'); if (e && !e.textContent.endsWith('1')) e.textContent += '1'; }, 5);"""
DESKTOP, PHONE = {"width": 1280, "height": 800}, {"width": 390, "height": 844}


def shown_as(n: float) -> str:
    return f"{n:,}"


def screen_wrong(snap: dict | None, s: dict) -> list[str]:
    """What this screen shows, against what the server says this person should see."""
    if not snap:
        return ["no table on screen"]
    out, h, me = [], s["hand"], s["you"]["id"]
    people = {p["seat"]: p for p in s["people"]}
    playing = {p["seat"]: p for p in h["players"] if p["seat"] in people and people[p["seat"]]["id"] == p["person"]} if h else {}
    for i, shown in enumerate(snap["seats"]):
        p = people.get(i)
        if bool(p) != bool(shown):
            out.append("who sits where")
        elif p:
            if shown[0] != shown_as(p["stack"]):
                out.append("stacks")
            if shown[1] != bool(s["timer"] and s["timer"]["seat"] == i):
                out.append("whose turn")
    live = h and not h["done"]
    if snap["bets"] != sorted(shown_as(p["bet"]) for p in playing.values() if p["bet"] and live):
        out.append("bets")
    if live and sum(int(re.sub(r"\D", "", x) or 0) for x in snap["pot"]) != sum(x["amount"] for x in h["pots"]):
        out.append("pot")
    cards = [c["card"] for c in h["board"]] if h else []
    if h and h.get("boards"):  # run twice: the shared cards are on screen once
        shared = sum({"flop": 3, "turn": 1, "river": 1}.get(e.get("name"), 0) for e in h["log"] if e["type"] == "street" and not e.get("run"))
        cards = [c["card"] for i, b in enumerate(h["boards"]) for c in (b if not i else b[shared:])]
    for seat, p in playing.items():
        open_ = s["shown"].get(str(seat)) if h["done"] and p["person"] != me else None
        cards += [c["card"] for c in open_ or p["cards"] if "card" in c]
    if h and h["done"] and s["rabbit"]:
        cards += [c["card"] for c in s["rabbit"]["cards"]]
    if snap["cards"] != sorted(cards):
        out.append("cards")
    if (snap["bar"] == "act") != bool(s.get("legal")):
        out.append("buttons")
    return sorted(set(out))


class Page:
    def __init__(self, table: "Screens", i: int, seat: Seat, link: Link):
        self.table, self.i, self.seat, self.link = table, i, seat, link
        self.rng = random.Random(f"{table.seed}/{i}/page")
        self.errors: list[str] = []
        self.data: dict = {}

    async def open(self, browser) -> None:
        ctx = await browser.new_context(viewport=PHONE if self.i else DESKTOP, has_touch=bool(self.i), base_url=self.link.base)
        self.ctx = ctx
        ctx.set_default_timeout(15_000)
        cookies = [{"name": c.name, "value": c.value, "url": self.link.base, "httpOnly": True} for c in self.seat.http.cookies.jar]
        await ctx.add_cookies(cookies)
        await ctx.add_init_script(IN_PAGE + (WRONG_CLOCK if self.i == 1 else "") + (LIE if self.table.lie and self.i == 2 else ""))
        self.page = await ctx.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(re.sub(r"/t/[\w-]+", "/t/...", str(e))[:200]))
        await self.page.goto(f"/t/{self.seat.code}")
        await self.until("!!window.__lab.last && window.__lab.snaps.at(-1)?.[1]", 15)

    async def until(self, js: str, seconds: float = 1e9) -> None:
        """wait_for_function would need eval, which the page's own CSP forbids."""
        end = time.monotonic() + seconds
        while not await self.page.evaluate(js):
            if time.monotonic() > end:
                raise TimeoutError(f"never became true: {js}")
            await asyncio.sleep(.03)

    async def snap(self) -> dict | None:
        return await self.page.evaluate("window.__lab.snaps.at(-1)?.[1]")

    async def press_loop(self) -> None:
        """Somebody who presses as soon as a person could."""
        while True:
            try:
                await self.until("!!document.querySelector('.bar:not(.wait) .go')")
                await asyncio.sleep(self.rng.uniform(.42, .6))  # earlier presses are taken as the old buttons, by design
                await self.press()
                await self.until("!document.querySelector('.bar:not(.wait) .go')", 3)
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(.05)  # the turn went by while the mouse was on its way

    async def press(self) -> None:
        go, dice = self.page.locator(".bar:not(.wait) .go"), self.rng.random()
        raise_ = go.locator(".a.raise")
        if dice < .15 and await raise_.is_visible():
            await raise_.click(timeout=800)
            if await raise_.is_visible() and not await self.page.evaluate("!document.querySelector('.bar:not(.wait) .go')"):
                await raise_.click(timeout=800)  # on a phone the first press opens the sizes
            return
        if dice > .9 and self.table.folds and await go.locator(".a.call span").inner_text() != "Check":
            return await go.locator(".a.fold").click(timeout=800)
        await go.locator(".a.call").click(timeout=800)

    async def collect(self) -> None:
        self.data = await self.page.evaluate("(() => { const {net, press, snaps, gaps, rings, frames, size} = window.__lab; return {net, press, snaps, gaps, rings, frames, size}; })()")


class Screens:
    """Three people with real browsers at one table."""

    def __init__(self, server: Server, name: str, profiles: list[Profile], seed: int, report: "Report", number: int):
        self.server, self.name, self.profiles, self.seed, self.report, self.number = server, name, profiles, seed, report, number
        self.pages: list[Page] = []
        self.folds, self.lie = True, False
        self.marks: list[tuple] = []

    async def open(self, browser) -> None:
        seats = [Seat(self.server, NAMES[i], f"10.8.{self.number}.{i + 1}") for i in range(len(self.profiles))]
        code = await seats[0].create(stack=5000)
        for s in seats[1:]:
            await s.ask(code, stack=5000)
        async with seats[0].direct() as host:
            await admit(host, len(seats) - 1)
            for i, (seat, profile) in enumerate(zip(seats, self.profiles)):
                self.pages.append(Page(self, i, seat, await Link(self.server.port, profile, f"{self.seed}/{i}", seat.address).open()))
            for p in self.pages:
                p.link.quiet = True  # a page that never finishes loading is not what is measured here
            await asyncio.gather(*(p.open(browser) for p in self.pages))
            await host.send("start")
        await asyncio.gather(*(p.until("!!window.__lab.last?.hand", 15) for p in self.pages))
        for p in self.pages:
            p.link.quiet = False

    async def play(self, seconds: float, pages: list[Page] | None = None) -> None:
        jobs = [asyncio.create_task(p.press_loop()) for p in pages or self.pages]
        await asyncio.sleep(seconds)
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)

    async def play_until(self, test, pages: list[Page], seconds: float = 25) -> bool:
        jobs, end = [asyncio.create_task(p.press_loop()) for p in pages], time.monotonic() + seconds
        while not (good := await test()) and time.monotonic() < end:
            await asyncio.sleep(.02)
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        return good

    async def at_rest(self, seconds: float = 8) -> None:
        """Nobody presses and the lines hold. Each screen must come to show what the server says. Compared again if the table moves meanwhile."""
        for p in self.pages:
            p.link.quiet = True
        for p in self.pages:
            async with p.seat.direct() as ref:
                end, wrong = time.monotonic() + seconds, ["never looked"]
                while wrong and time.monotonic() < end:
                    await asyncio.sleep(.1)
                    wrong = screen_wrong(await p.snap(), ref.state)
            self.report.rest(self.name, self.seed, p.seat.name, wrong)

    async def lose_line(self, page: Page, how: str, away: float = 2) -> bool:
        """The line goes, the others play on, the line comes back: how long until this screen is right again?"""
        kind, says, limit = LOST[how]
        async with page.seat.direct() as ref:
            seat = ref.state["you"]["seat"]
            others = [p for p in self.pages if p is not page]
            async def theirs() -> bool:  # begin when somebody else has to act, or nothing would happen meanwhile
                return bool(ref.state["timer"] and ref.state["timer"]["seat"] != seat)
            if not await self.play_until(theirs, self.pages):
                return False
            page.link.quiet = True
            page.link.down(kind)
            down = time.time()
            self.folds = False
            await self.play(away, others)
            self.folds = True
            changed = any(t > down for t, _ in ref.states)
            back = page.link.restore()
            if how == "announced":
                await page.page.evaluate("dispatchEvent(new Event('online'))")  # as a phone does when it finds a network again
            good = None
            while good is None and time.time() < back + 10:
                await asyncio.sleep(.1)
                snaps = await page.page.evaluate("window.__lab.snaps.slice(-60)")
                for t, snap in snaps + [[time.time() * 1000, snaps[-1][1]]]:
                    t = max(t / 1000, back)
                    then = [m for at, m in ref.states if at <= t][-1]
                    if not screen_wrong(snap, then) and (snap is snaps[-1][1] or t > back):
                        good = t
                        break
            states = await page.page.evaluate("window.__lab.net.filter(x => x[1] == 'state')")
            came = next((x[0] / 1000 for x in states if x[0] / 1000 >= back and x[2] >= ref.states[-1][1]["version"]), None)
            page.link.quiet = False
            if good is None:
                await self.heal(page)
        if changed:
            p, rng = page.link.profile, random.Random(1)  # what the handshakes, the upgrade and the state cost on this line, p95
            floor = sorted(p.handshake * p.rtt + p.trip(rng) + p.trip(rng, 20_000) for _ in range(4000))[3800] * 1000
            limit = max(limit, floor + 100)
            self.report.sample(self.name, f"line {says}: right table", (good - back) * 1000 if good else None, limit, self.seed, cap=10_000,
                               note=f"{(came - back) * 1000:.0f} ms of it until the newest state arrived" if came else "")
        return changed  # if nothing happened meanwhile there was nothing to catch up with

    async def heal(self, page: Page) -> None:
        """This page never noticed. Close its dead connection for it, so that the next test starts clean."""
        page.link.fault("cut")
        await asyncio.sleep(4)

    async def press_into_nothing(self, page: Page, way: str) -> None:
        """The line is dead in one direction and nobody knows yet: mute loses the press, deaf only its answer. The press must
        count once, by itself, and this screen must come to show it."""
        async with page.seat.direct() as ref:
            seat = ref.state["you"]["seat"]
            others = [p for p in self.pages if p is not page]
            async def ours() -> bool:
                return bool(ref.state.get("legal") and (await page.snap())["bar"] == "act")
            if not await self.play_until(ours, others):
                return
            await asyncio.sleep(.5)
            turn = ref.state["hand"]["hand"], ref.state["hand"]["turn"]
            page.link.quiet = True
            page.link.fault(way)
            at, took = time.time(), None
            await page.page.locator(".bar:not(.wait) .go .a.call").click(timeout=2000)
            while time.time() < at + 12 and took is None:
                await asyncio.sleep(.02)
                h, last = ref.state["hand"], await page.page.evaluate("[window.__lab.last.hand.hand, window.__lab.last.hand.turn]")
                if (h["hand"], h["turn"]) != turn and tuple(last) != turn and not screen_wrong(await page.snap(), ref.state):
                    took = time.time() - at
                    entry = [e for e in h["log"] if e["type"] in BETS][turn[1]:turn[1] + 1]
                    if h["hand"] == turn[0] and (not entry or entry[0]["seat"] != seat or entry[0]["type"] not in ("check", "call")):
                        took = None
                        break
            if took is None:
                await self.heal(page)
            page.link.quiet = False
        what = {"mute": "press lost on a dead line: counts", "deaf": "answer lost on a dead line: shown"}[way]
        self.report.sample(self.name, what, took and took * 1000, 7000, self.seed, cap=12_000)

    async def restart(self) -> None:
        await self.server.stop()
        await self.server.start()
        back = time.time()
        for p in self.pages:
            good = None
            async with p.seat.direct() as ref:
                while good is None and time.time() < back + 10:
                    net = await p.page.evaluate("window.__lab.net.filter(x => x[1] == 'state').at(-1)")
                    if net[0] / 1000 > back - .5 and not screen_wrong(await p.snap(), ref.state):
                        good = max(net[0] / 1000, back)
                    await asyncio.sleep(.05)
            self.report.sample(self.name, "server restarted: right table", (good - back) * 1000 if good else None, 2000, self.seed, cap=10_000)

    async def close(self) -> None:
        for p in self.pages:
            if hasattr(p, "ctx"):
                await p.ctx.close()
            await p.link.close()
            await p.seat.http.aclose()

    # --- from the time stamps ---

    async def measure(self) -> None:
        for p in self.pages:
            await p.collect()
            for e in dict.fromkeys(p.errors):
                self.report.rest(self.name, self.seed, p.seat.name, [f"page error: {e}"])
        rep, size = self.report, max(p.data["size"] for p in self.pages)
        rng = random.Random(1)
        def floor(a: Page, b: Page) -> float:  # what the network alone costs, p95
            both = sorted(a.link.profile.trip(rng) + b.link.profile.trip(rng, size) for _ in range(4000))
            return both[3800] * 1000
        good = [p for p in self.pages if p.link.profile.name == self.pages[0].link.profile.name]  # with one bad line: only the others
        floors = {(p, q): floor(p, q) for p in good for q in good if p is not q}
        for p in good:
            seat = p.i
            for at, label, counts in p.data["press"]:
                word = re.match(r"\s*(Fold|Check|Call|Bet|Raise|All in|Complete)", label)
                if not word or not counts or any(a <= at / 1000 <= b for a, b in self.marks):
                    continue
                own = self._said(p, seat, at, word[1])
                rep.sample(self.name, "press to own table", own and own - at, 50, self.seed, cap=5000)
                for q in good:
                    if q is not p:
                        seen = self._said(q, seat, at, word[1])
                        came = self._arrived(q, at)
                        rep.sample(self.name, "press to the others", seen and seen - at, floors[p, q] + 50, self.seed, cap=5000,
                                   note=f"{came - at:.0f} ms of it until the state arrived" if came else "")
                for q in good:
                    window = [g for t, g in q.data["gaps"] if at < t < at + 1500]
                    rep.sample(self.name, "longest frame gap", max(window, default=17), 50, self.seed)
        ends = defaultdict(dict)
        for p in good:
            for deadline, end in p.data["rings"]:
                ends[deadline].setdefault(p.i, []).append(end)
        for per_page in ends.values():
            last = [v[-1] for v in per_page.values()]
            if len(last) > 1:
                rep.sample(self.name, "countdown, two screens", max(last) - min(last), 150, self.seed)

    @staticmethod
    def _arrived(p: Page, at: float) -> float | None:
        """When the state with the next turn reached this page."""
        states = [x for x in p.data["net"] if x[1] == "state"]
        before = next((x[3:] for x in reversed(states) if x[0] <= at), None)
        return next((x[0] for x in states if x[0] > at and x[3:] != before), None)

    @staticmethod
    def _said(p: Page, seat: int, at: float, word: str) -> float | None:
        """When this screen first showed the action on that person's plate. 'All in' may be said for a call or a raise."""
        before = None
        for t, snap in p.data["snaps"]:
            now = snap and snap["seats"][seat]
            if t > at and now and before != now[2] and re.match(f"{word}|All in" + ("|Raise|Bet" if word in ("Raise", "Bet") else ""), now[2]):
                return t if t - at < 5000 else None
            before = now and now[2]
        # Skipped on purpose when several states came at once: then the moment the turn is seen to have moved on.
        return next((t for t, snap in p.data["snaps"] if at < t < at + 5000 and snap and snap["seats"][seat] and not snap["seats"][seat][1]), None)


LOST = {  # what happens to the line, its name in the table, and the time allowed after the network is back
    "cut": ("cut", "cut 2 s, back", 1000),
    "announced": ("dead", "silent 2 s, phone says online", 1000),
    "silent": ("dead", "silent 2 s, nobody says", 5000),  # noticed within 6 s of the loss, 1 s to come back
    "frozen": ("freeze", "frozen 2 s, back", 1000),
}


async def browsers(a, report: "Report", port: int, plant: str | None = None) -> None:
    from playwright.async_api import async_playwright

    w, l, t = PROFILES["wifi"], PROFILES["lte"], PROFILES["train"]
    worse = Profile("terrible", rtt=.3, jitter=.06, stall=.1, stall_s=(.2, 1.2), rate=2e5, fault_every=3)
    kinds = {"wifi": [w, w, w], "lte": [l, l, l], "train": [calm(t)] * 3, "one-bad": [w, w, worse]}
    server = await Server(port, "browser", clock={"turn": 30, "between_hands": 3}, plant="slow" if plant == "slow" else None, fast_disk=a.fast_disk).start()
    try:
        async with async_playwright() as pw:
            browser = await getattr(pw, a.engine).launch()
            report.say(f"Browsers: {a.engine} {browser.version}, one desktop and two phone pages, real time")
            try:
                for n, (name, profiles) in enumerate(kinds.items()):
                    if a.profiles and name not in a.profiles:
                        continue
                    for r in range(4 if a.long else 1):
                        s = Screens(server, name, profiles, a.seed + 10 * r + n, report, 10 * r + n)
                        s.lie = plant == "screen"
                        try:
                            await s.open(browser)
                            await s.play(20 if a.long or name == "one-bad" else 12)
                            await s.at_rest()
                            start = time.time()
                            if name != "one-bad":
                                for how in LOST if a.long else ("cut", "announced", "silent"):
                                    for _ in range(3):
                                        if await s.lose_line(s.pages[-1], how):
                                            break
                                if name == "wifi" or a.long:
                                    for way in ("mute", "deaf"):
                                        await s.press_into_nothing(s.pages[-1], way)
                                if name == "wifi":
                                    await s.restart()
                                s.marks.append((start, time.time()))
                                await s.at_rest()
                            await s.measure()
                        except Exception as e:
                            report.rest(name, s.seed, "the lab", [f"{type(e).__name__}: {re.sub(r'/t/[^ ]+', '/t/...', str(e))[:200]}"])
                        finally:
                            await s.close()
            finally:
                await browser.close()
    finally:
        await server.stop()
    if server.log():
        report.row("browser", "server log is empty", verdict="FAIL", hits=[f"see {server.folder}/server.log"])


# --- the table ---------------------------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.samples: dict[tuple, list] = defaultdict(list)  # (profile, measure) -> [(value, target, seed, cap)]
        self.rests: dict[str, list] = defaultdict(list)
        self.rows: list[dict] = []
        self.lines: list[str] = []
        self.caps: dict = {}

    def say(self, line: str) -> None:
        self.lines.append(line)
        print(line, flush=True)

    def sample(self, profile: str, measure: str, value, target: float, seed: int, cap: float = 0, note: str = "") -> None:
        self.samples[profile, measure].append((value if value is not None else cap, target, seed, value is None, note))

    def rest(self, profile: str, seed: int, who: str, wrong: list[str]) -> None:
        self.rests[profile].append((seed, who, wrong))

    def row(self, profile: str, measure: str, n="", median="", p95="", worst="", target="", verdict="", hits=()) -> None:
        self.rows.append(dict(profile=profile, measure=measure, n=n, median=median, p95=p95, worst=worst, target=target, verdict=verdict, hits=list(hits)))

    def finish(self) -> int:
        for (profile, measure), got in self.samples.items():
            values, target = sorted(x[0] for x in got), statistics.median(x[1] for x in got)
            p95 = values[min(len(values) - 1, int(.95 * len(values)))]
            capped = any(x[3] for x in got)
            bad = p95 > target
            hits = sorted({f"seed {s}: {'never within ' if c else ''}{v:.0f} ms{', ' + n if n else ''}" for v, t, s, c, n in got if v > target}, key=lambda x: -float(re.findall(r"([\d.]+) ms", x)[0]))[:3]
            self.row(profile, measure, len(values), f"{statistics.median(values):.0f} ms", f"{p95:.0f} ms", f"{'never ' if capped else ''}{values[-1]:.0f} ms",
                     f"{target:.0f} ms", "FAIL" if bad else "pass", hits if bad else ())
        for profile, got in self.rests.items():
            wrong = [f"seed {s}, {who}: {', '.join(w)}" for s, who, w in got if w]
            self.row(profile, "screen equals the server at rest", n=len(got), worst=f"{len(wrong)} wrong", target="0 wrong", verdict="FAIL" if wrong else "pass", hits=wrong)
        order = ["protocol", "wifi", "lte", "train", "one-bad", "browser"]
        self.rows.sort(key=lambda r: order.index(r["profile"]))
        self.say("")
        head = ["profile", "measure", "n", "median", "p95", "worst", "target", "verdict"]
        width = {h: max(len(h), *(len(str(r[h])) for r in self.rows)) for h in head}
        self.say("  ".join(h.ljust(width[h]) for h in head))
        for r in self.rows:
            self.say("  ".join(str(r[h]).ljust(width[h]) for h in head))
        if self.caps:
            self.say("\nShared rules: " + ", ".join(f"{k} {'there' if v else 'NOT THERE YET'}" for k, v in self.caps.items()))
        if any(r["hits"] for r in self.rows):
            self.say("\nFailures and their seeds (run again with --seed N; traces in the data folder):")
            for r in self.rows:
                for h in r["hits"][:6]:
                    self.say(f"  {r['profile']}, {r['measure']}: {h}")
        failed = sum(r["verdict"] == "FAIL" for r in self.rows)
        self.say(f"\n{failed} of {len(self.rows)} rows failed")
        return failed


PLANTS = {  # bug -> problems that would show it
    "wrong_turn": ["applied to another turn than intended", "accepted a wrong action"],
    "leak": ["leak"], "chips": ["chips"], "lost_state": ["wrong table at rest", "answer before its state"],
    "lost_answer": ["no answer"], "false_answer": ["said yes, did not do it"], "version": ["version did not rise"], "echo": ["unchanged view sent"],
}


async def selftest(a, port: int) -> int:
    missed, a.tables, a.profiles = 0, 6, None
    for name, expected in {None: [], **PLANTS}.items():
        found = await protocol(a, Report(), port, plant=name or "none", seconds=5, restarts=False)
        hit = [w for w in expected if w in found]
        good = bool(hit) if name else not set(found) - {"did it, but the resend said stale"}
        missed += not good
        print(f"{'ok  ' if good else 'FAIL'} {name or 'nothing planted':15} found: {', '.join(f'{k} ({v[0]})' for k, v in found.items()) or 'nothing'}", flush=True)
    a.profiles = ["one-bad"]  # the shortest one with two good lines
    for name, row in {"slow": "press to the others", "screen": "screen equals the server at rest"}.items():
        report = Report()
        report.say = lambda line: None
        await browsers(a, report, port + 1, plant=name)
        report.finish()
        failed = [r["measure"] for r in report.rows if r["verdict"] == "FAIL"]
        missed += row not in failed
        print(f"{'ok  ' if row in failed else 'FAIL'} {name:15} found in the browsers: {', '.join(failed) or 'nothing'}", flush=True)
    return missed


async def main(a) -> int:
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)  # stop server and browser too
    OUT.mkdir(parents=True, exist_ok=True)
    if a.selftest:
        return bool(await selftest(a, a.port))
    report, start = Report(), time.monotonic()
    commit = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    report.say(f"Code: {commit}. Machine: load {os.getloadavg()[0]:.0f} on {os.cpu_count()} cores at the start")
    if a.only != "browser":
        await protocol(a, report, a.port)
    if a.only != "protocol":
        await browsers(a, report, a.port + 1)
    failed = report.finish()
    if os.getloadavg()[0] > os.cpu_count():
        report.say("The machine was busy with other things: times and frame gaps are worse than they should be")
    report.say(f"Seed {a.seed}, {time.monotonic() - start:.0f} s, load {os.getloadavg()[0]:.0f} at the end")
    if a.save:
        Path(a.save).expanduser().write_text("\n".join(report.lines) + "\n")
    return bool(failed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", choices=["protocol", "browser"])
    p.add_argument("--profiles", type=lambda s: s.split(","), help="any of wifi,lte,train,one-bad")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--tables", type=int, default=20, help="protocol tables at the same time")
    p.add_argument("--speed", type=float, default=10, help="how much faster than life the protocol part runs")
    p.add_argument("--long", action="store_true", help="about fifteen minutes")
    p.add_argument("--engine", default="chromium", choices=["chromium", "firefox", "webkit"])
    p.add_argument("--port", type=int, default=free_port(2))
    p.add_argument("--fast-disk", action="store_true", help="browser part without database flushes, to see what the disk costs")
    p.add_argument("--save", help="also write the table to this file")
    p.add_argument("--selftest", action="store_true", help="about four minutes")
    sys.exit(asyncio.run(main(p.parse_args())))
