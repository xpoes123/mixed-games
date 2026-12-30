"""End-to-end check in real browsers against a server it starts itself.

  ~/code/games/games/venv/bin/python tools/e2e.py            all steps, four at a time, about four minutes
  ~/code/games/games/venv/bin/python tools/e2e.py join pin   only these
  options: --headed, --port N (else a free one), --keep (leave the server running until Enter)

Steps are independent: `join` goes through every screen, the others get a table through the API first and then use the page.
Fails on: any console error, CSP violation or page error; action and pre-action buttons on screen together; another player's
hidden card, or anything belonging to it, in any message a browser received. Screenshots of failures: ~/data/mixed-games/e2e.
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from playwright.async_api import async_playwright, expect

from ports import free_port

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path.home() / "data/mixed-games/e2e"
DESKTOP, PHONE = {"width": 1280, "height": 800}, {"width": 390, "height": 844}
BAR = "section.bar[aria-label='Your action']"
WATCH = """
window.__bad = [];
document.addEventListener('securitypolicyviolation', e => console.error('CSP: ' + e.violatedDirective + ' ' + (e.sourceFile || '').split('/').pop() + ':' + e.lineNumber));
(() => {
  const seen = b => {
    const r = b.getBoundingClientRect(); if (!r.width || !r.height) return null;
    let o = 1; for (let e = b; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.display == 'none') return null; o *= +s.opacity; }
    return getComputedStyle(b).visibility == 'visible' && o > .05 ? r : null;
  };
  const look = () => {
    const all = q => [...document.querySelectorAll(q)].map(seen).filter(Boolean), bar = "section.bar[aria-label='Your action'] ";
    const act = all(bar + '.go button'), size = all(bar + '.size button'), pre = all("[aria-label='Decide in advance'] button");
    window.__looks = (window.__looks || 0) + 1;
    // Fold, Call and Raise may never be there together with the others. The bet sizes above them may fade out, but not under a button.
    const hit = [...act, ...size].some(a => pre.some(p => a.left < p.right - 1 && p.left < a.right - 1 && a.top < p.bottom - 1 && p.top < a.bottom - 1));
    if (hit || act.length && pre.length) if (!window.__bad.length)
      window.__bad.push(`${hit ? 'overlap' : 'both on screen'}, bar "${document.querySelector(bar).className}", ${Math.round(performance.now())} ms after loading`);
    requestAnimationFrame(look);
  };
  addEventListener('DOMContentLoaded', look);
})();
"""


def clean(text: str) -> str:
    """No table codes or move secrets in the output, even from a test."""
    return re.sub(r"move=[\w-]+", "move=...", re.sub(r"/t/[\w-]{16}", "/t/...", str(text)))


# --- what the browsers received ------------------------------------------------------------------

class Leaks:
    """Every message every browser at one table received. Each browser's own view tells us what the others must not see."""

    def __init__(self):
        self.messages: list[tuple[str, dict]] = []

    def problems(self) -> list[str]:
        owner = {}  # salt -> (hand, seat): the hole cards we know because their owner was sent them
        for _, m in self.messages:
            if h := m.get("hand"):
                for p in h["players"]:
                    if p["person"] == m["you"]["id"]:
                        owner.update({c["salt"]: (h["hand"], p["seat"]) for c in p["cards"] if "salt" in c})
        out, away = [], {}  # away: salt -> who threw it away in open-face, which nobody else may ever learn
        for _, m in self.messages:
            away.update({c["salt"]: m["you"]["id"] for c in ((m.get("ofc") or {}).get("mine") or {}).get("dead", []) if "salt" in c})
            for x in (m.get("openface") or {"matches": []})["matches"]:
                away.update({c["salt"]: m["you"]["id"] for c in ((x["hand"] or {}).get("mine") or {}).get("dead", []) if "salt" in c})
        for who, m in self.messages:
            me, public, seen = m["you"]["id"], set(), []
            for o in (m.get("ofc"), *m.get("ofc_past", []), *(x["hand"] for x in (m.get("openface") or {"matches": []})["matches"])):  # the rows lie open, and your own cards are yours
                for x in (*(o["players"] if o else ()), (o or {}).get("mine") or {}):
                    self._walk(x, own := [])
                    public |= set(own)
            for x in (m, *m["history"]):  # board cards that never came, shown on request
                public |= {c["salt"] for c in (x.get("rabbit") or {"cards": []})["cards"]}
            hands = [(h, h.get("shown") or {}, True) for h in m["history"]] + ([(m["hand"], m["shown"], False)] if m["hand"] else [])
            for h, shown, past in hands:
                public |= {c["salt"] for board in (h["board"], *(h.get("boards") or [])) for c in board}
                opened = [e["card"] for e in h.get("log", []) if e["type"] == "draw_open"]  # Drawmaha: everybody sees it, kept or not
                public |= {c["salt"] for c in opened}
                for cards in shown.values():
                    public |= {c["salt"] for c in cards}
                rolled = h.get("roll") and {p["seat"] for p in h["players"]} - {e["seat"] for e in h.get("log", []) if e["type"] == "fold" and e["seat"] != h["roll"]["seat"]}
                for p in h["players"]:
                    mine = p["person"] == me and not past
                    if rolled and (p["seat"] in rolled and not past or str(p["seat"]) in shown):  # the roll opened the hands of everybody still in
                        public |= {c["salt"] for c in p["cards"] if "salt" in c}
                    elif mine or p["shown"] and not p["folded"]:
                        public |= {c["salt"] for c in p["cards"] if "salt" in c}
                        if p["shown"] and not past and not any(e["type"] == "show" and e["seat"] == p["seat"] for e in h["log"]):
                            out.append(f"{who} was sent seat {p['seat']}'s cards without a showdown")
                    elif any(c != {"down": True} and c not in opened for c in p["cards"]):
                        out.append(f"{who} was sent a face for seat {p['seat']}'s hidden cards")
            self._walk(m, seen)
            if any(away.get(salt, me) != me for salt in seen):
                out.append(f"{who} was sent a card that somebody threw away in open-face")
            for salt in seen:
                if salt not in public:
                    whose = owner.get(salt)
                    out.append(f"{who} was sent a sealed card outside the table view" + (f" (seat {whose[1]})" if whose else ""))
            # The same secret anywhere else, say in a log line or a chat message.
            text = json.dumps({**m, "hand": None, "shown": None, "history": None})
            out += [f"{who} was sent a hidden card's salt in another field" for salt in owner if salt in text]
        return sorted(set(out))

    def _walk(self, x, seen: list) -> None:
        if isinstance(x, dict):
            if "salt" in x:
                seen.append(x["salt"])
            for v in x.values():
                self._walk(v, seen)
        elif isinstance(x, list):
            for v in x:
                self._walk(v, seen)

    def secrets(self) -> int:
        return len({c["salt"] for _, m in self.messages if m["hand"] for p in m["hand"]["players"]
                    if p["person"] == m["you"]["id"] for c in p["cards"] if "salt" in c})


def test_the_leak_check() -> None:
    """A check that never fires proves nothing: plant three leaks and expect each to be found."""
    def message(cards, shown=False, log=(), chat=(), roll=None):
        def p(seat, cs, s=False):
            return {"seat": seat, "person": f"p{seat}", "folded": False, "shown": s, "cards": cs}
        return {"you": {"id": "p0"}, "history": [], "shown": {}, "chat": list(chat), "hand": {
            "hand": "h", "board": [], "log": list(log), **({"roll": roll} if roll else {}), "players": [p(0, [{"card": "2h", "salt": "aa"}]), p(1, cards, shown)]}}
    down, face = [{"down": True}], [{"card": "9c", "salt": "bb"}]
    theirs = {**message(down), "you": {"id": "p1"}}
    theirs["hand"] = {**theirs["hand"], "players": [{**theirs["hand"]["players"][0], "cards": down},
                                                    {**theirs["hand"]["players"][1], "cards": face}]}
    fold, rolled = [{"type": "fold", "seat": 1}], {"seat": 0}
    for bad, expected in ((message(face, log=fold, roll=rolled), 1), (message(face, roll=rolled), 0), (message(face, log=fold, roll={"seat": 1}), 0), (message(down), 0), (message(face), 1), (message(face, True), 1),
                          (message(face, True, [{"type": "show", "seat": 1}]), 0), (message(down, chat=[{"text": "bb"}]), 1)):
        leaks = Leaks()
        leaks.messages = [("a", bad), ("b", theirs)]
        assert bool(leaks.problems()) == bool(expected), f"the leak check itself is broken: {leaks.problems()}"
    def rows(me, mine, there):  # open-face: p1 threw "bb" away
        return {"you": {"id": me}, "history": [], "shown": {}, "hand": None, "ofc": {"players": [{"rows": [there]}], "mine": mine}}
    for there, expected in (([{"card": "2h", "salt": "aa"}], 0), (face, 1)):
        leaks = Leaks()
        leaks.messages = [("a", rows("p0", None, there)), ("b", rows("p1", {"dead": face}, []))]
        assert bool(leaks.problems()) == bool(expected), f"the leak check of open-face is broken: {leaks.problems()}"


# --- people ---------------------------------------------------------------------------------------

class Player:
    """A browser context: its own cookies, one page, and everything it was sent."""

    def __init__(self, world: "World", name: str, view: dict):
        self.world, self.name, self.view = world, name, view
        self.state: dict | None = None
        self.problems: list[str] = []
        self.states = 0

    async def open(self) -> "Player":
        w = self.world
        w.count += 1
        # Its own address, as Caddy would pass it on, so parallel steps do not share one person's rate limit.
        self.ctx = await w.browser.new_context(viewport=self.view, has_touch=self.view is PHONE, base_url=w.base,
                                               extra_http_headers={"X-Forwarded-For": f"10.1.{w.count // 200}.{w.count % 200 + 1}"},
                                               permissions=["clipboard-read", "clipboard-write"])
        self.ctx.set_default_timeout(12_000)
        await self.ctx.add_init_script(WATCH)
        self.page = await self.ctx.new_page()
        self.page.on("console", lambda m: m.type == "error" and self._console(m))
        self.page.on("pageerror", lambda e: self.problems.append(f"page error: {clean(e)}"))
        self.page.on("websocket", lambda ws: ws.on("framereceived", self._frame))
        self.page.on("response", self._answer)
        w.players.append(self)
        return self

    async def _answer(self, r) -> None:
        """Plain HTTP may say who hosts the table and what it is called, and to who left with chips how many, nothing else."""
        if "/api/" not in r.url:
            return
        try:
            got = await r.json()
            if r.url.endswith("/api/presets"): got = {}  # the same for everybody, says nothing of a table
            if "/move" in r.url: got.pop("prefs", None)  # their own settings, to who has the link
            extra = set(got) - {"status", "title", "host", "watch", "code", "error", "back", "seat", "sides", "only", "done"} | set(got.get("back") or {}) - {"stack", "cents"}
            if got.get("status") == "declined":  # why, and for how long: only to who was declined or removed
                extra = extra - {"refused"} | set(got.get("refused") or {}) - {"why", "left"}
            if got.get("status") in ("member", "watching"):  # only with a place at the table: what is seen from there anyway
                extra = extra - {"hosting", "felt"} | set(got.get("felt") or {}) - {"names", "here", "begun", "game", "called", "blinds", "cents", "used"}
        except Exception:
            return  # the page moved on before the body was read
        if extra:
            self.problems.append(f"HTTP answer with extra fields: {sorted(extra)}")

    def _console(self, m) -> None:
        # The browser itself logs every 4xx answer; a wrong PIN or a closed table is meant to get one.
        if not (m.text.startswith("Failed to load resource") and "/api/" in m.location.get("url", "")):
            self.problems.append(f"console: {clean(m.text).replace(self.world.base, '')[:200]}")

    def _frame(self, data) -> None:
        m = json.loads(data)
        if m.get("type") == "state":
            self.state = m
            self.states += 1
            self.world.leaks.messages.append((self.name, m))

    async def api(self, path: str, body: dict) -> dict:
        r = await self.ctx.request.post(f"{self.world.base}/api{path}", data=body, headers={"Origin": self.world.base})
        answer = await r.json()
        assert r.ok, f"API said {answer}"
        return answer

    async def until(self, what: str, test, seconds: float = 15):
        """Wait for something in the newest state."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.state and (found := test(self.state)):
                return found
            await asyncio.sleep(.05)
        raise AssertionError(f"{self.name}: waited {seconds:.0f} s for {what}")

    def button(self, name, **kw):
        return self.page.get_by_role("button", name=name, **kw)

    def cards(self) -> list[str]:
        p = next((p for p in self.state["hand"]["players"] if p["person"] == self.state["you"]["id"]), None)
        return [c["card"] for c in p["cards"] if "card" in c] if p else []

    def me(self) -> dict:
        return next(p for p in self.state["people"] if p["id"] == self.state["you"]["id"])

    async def act(self, choice: str = "call") -> str | None:
        """If it is our turn and the buttons are up, press one. choice: call, fold, raise or allin."""
        s = self.state
        if not s or not s.get("legal"):
            return None
        key = s["hand"]["hand"], s["hand"]["turn"]
        if s["legal"].get("draw") or s["legal"].get("draw_keep") or s["legal"].get("pick"):
            return await self.draw(key)
        bar = self.page.locator(f"{BAR}:not(.wait)")
        end = time.monotonic() + 10
        while not await bar.is_visible():
            if self._turn() != key:
                return None  # a choice made in advance was played for us
            assert time.monotonic() < end, f"{self.name}: no buttons 10 s into their turn"
            await asyncio.sleep(.05)
        await asyncio.sleep(.45)  # a press right after the buttons change is taken as the old button, by design
        if self._turn() != key:
            return None
        legal = s["legal"]
        raise_, phone = bar.locator(".a.raise"), self.view is PHONE
        if choice in ("allin", "raise") and legal["raise"]:
            if phone and legal["raise"]["min"] < legal["raise"]["max"]:
                await raise_.click()  # on a phone the first press opens the sizes
            sizes = bar.locator(".pre button")
            await self.page.wait_for_timeout(250)
            off = await self.page.evaluate("""() => { const go = document.querySelector('.bar .go').getBoundingClientRect();
                return [...document.querySelectorAll('.bar .pre button, .bar .track, .bar .size input')].map(e => [e.textContent || e.className || e.tagName, e.getBoundingClientRect()])
                    .filter(([, r]) => r.width && (r.left < 0 || r.right > innerWidth || r.top < go.top - 140 || r.bottom > go.top + 1)).map(([n, r]) => `${n} at ${Math.round(r.left)},${Math.round(r.top)}`); }""")
            assert not off, f"{self.name}: raise sizes not right above the buttons: {off}"
            await (sizes.last if choice == "allin" else sizes.nth(1)).click()
            if choice == "allin" and legal["raise"]["max"] >= self.me()["stack"]:
                await expect(raise_).to_contain_text("All in")
            await raise_.click()
        elif choice == "fold" and legal["fold"] and not legal["check"]:
            await bar.locator(".go").get_by_role("button", name="Fold").click()
        else:
            choice = "call"
            await bar.locator(".go").get_by_role("button", name=re.compile("^(Check|Call|All in)")).click()
        await self.until("the action to count", lambda s: self._turn() != key, 5)
        return choice

    async def draw(self, key) -> str:
        """Drawmaha: one card face up and swapped on a computer, two cards on a phone."""
        if self.state["legal"].get("draw") or self.state["legal"].get("pick"):
            await expect(self.page.locator(".pills .dr")).to_be_visible(timeout=10_000)
            await asyncio.sleep(.6)
            pick = self.state["legal"].get("pick")
            n = pick["count"] if pick else 2 if self.view is PHONE else 1
            first = 0 if pick else self.state["legal"]["draw"].get("from", 0)
            for i in range(first, first + n):
                box = sorted([await c.bounding_box() for c in await self.page.locator(".card.mine").all()], key=lambda b: b["x"])[i]
                x, y = box["x"] + box["width"] * .3, box["y"] + box["height"] * .45
                await (self.page.touchscreen.tap(x, y) if self.view is PHONE else self.page.mouse.click(x, y))
                await asyncio.sleep(.35)
            await expect(self.page.locator(".pills .dr span")).to_have_text({"discard": "Throw it away", "split": "Split them", "pass": re.compile(rf"^Pass {n} to \S")}[pick["do"]] if pick else "Draw 2" if n == 2 else "Draw 1 face up")
            await self.page.locator(".pills .dr").click()
        else:
            await self.page.locator(".pills .swap").click()
        await self.until("the draw to count", lambda s: self._turn() != key, 5)
        return "draw"

    def _turn(self) -> tuple | None:
        s = self.state
        return (s["hand"]["hand"], s["hand"]["turn"]) if s.get("legal") else None


class World:
    """One step's table and people."""

    def __init__(self, browser, base: str, step: str, serial: int):
        self.browser, self.base, self.step = browser, base, step
        self.count = serial * 20
        self.players: list[Player] = []
        self.leaks = Leaks()
        self.code = ""

    async def person(self, name: str, view: dict = DESKTOP) -> Player:
        return await Player(self, name, view).open()

    async def table(self, *names: str, stack: int = 1000, start: bool = True, views=(DESKTOP, PHONE, PHONE), games=("nlhe",), **more) -> list[Player]:
        """Seat people quickly: requests through the API, then everybody opens the page. The first one hosts."""
        people = [await self.person(n, v) for n, v in zip(names, views)]
        host, *others = people
        self.code = (await host.api("/tables", {"title": "Test", "name": host.name, "stack": stack, "pin": "135790", "games": list(games), **more,
                                                "stakes": {"small_blind": 5, "big_blind": 10}}))["code"]
        await host.page.goto(f"/t/{self.code}")
        await host.until("the first state", lambda s: True)
        for p in others:
            await p.api(f"/t/{self.code}/request", {"name": p.name, "stack": stack, "pin": "246802"})
        for p in others:
            await host.until("the request", lambda s: any(r["name"] == p.name for r in s["requests"]))
            await self.approve(host, p.name)
        await asyncio.gather(*(p.page.goto(f"/t/{self.code}") for p in others))
        for p in others:
            await p.until("the first state", lambda s: True)
        if start:
            await self.notice(host, "players are ready", "Start")
            await asyncio.gather(*(p.until("cards", lambda s: s["hand"]) for p in people))
        return people

    async def approve(self, host: Player, name: str) -> None:
        await self.notice(host, f"{name} wants a seat", "Approve")
        await host.until(f"{name} to be seated", lambda s: any(p["name"] == name for p in s["people"]))

    async def notice(self, p: Player, text: str, button) -> None:
        row = p.page.locator(".notice", has_text=text)
        await expect(row).to_be_visible(timeout=10_000)
        await asyncio.sleep(.45)  # a notice ignores presses for its first 0.4 s
        await row.get_by_role("button", name=button).click()

    async def play(self, people: list[Player], hands: int, choose=lambda p, hand: "call", seconds: float = 75) -> int:
        """Everybody presses buttons until this many hands are over. choose(player, hands finished) says which."""
        finished: set[str] = set()
        end = time.monotonic() + seconds
        async def one(p: Player) -> None:
            while len(finished) < hands:
                assert time.monotonic() < end, f"{p.name}: only {len(finished)} of {hands} hands in {seconds:.0f} s"
                h = p.state["hand"]
                if h and h["done"]:
                    finished.add(h["hand"])
                await p.act(choose(p, len(finished)))
                await asyncio.sleep(.05)
        await asyncio.gather(*(one(p) for p in people))
        return len(finished)

    async def check(self) -> list[str]:
        out = [f"{p.name}: {x}" for p in self.players for x in dict.fromkeys(p.problems)]
        for p in self.players:
            try:
                bad, looks = await p.page.evaluate("[window.__bad, window.__looks]")
                out += [f"{p.name}: action and pre-action buttons {b}" for b in dict.fromkeys(bad or [])]
                if not looks:
                    out.append(f"{p.name}: the button watcher did not run")
            except Exception as e:
                out.append(f"{p.name}: page is gone ({type(e).__name__})")
        return out + self.leaks.problems()


# --- steps ----------------------------------------------------------------------------------------

async def join(w: World) -> str:
    """Create, ask, wait, approve, start: every screen, by hand."""
    host, guest = await asyncio.gather(w.person("Maya"), w.person("Leo", PHONE))
    p = host.page
    await p.goto("/")
    await p.locator("#open").click()
    await p.locator("#create").get_by_label("Your name", exact=True).fill("Maya")
    await p.locator("#create").get_by_label("Table name").fill("Friday")
    await p.locator("#create [name=pin]").fill("135790")
    await p.locator("#create").get_by_text("Normal", exact=True).click()
    await p.locator("#create button.red").click()
    await p.wait_for_url("**/t/*")
    w.code = p.url.rsplit("/", 1)[1]
    await host.until("the first state", lambda s: s["table"]["title"] == "Friday")
    g = guest.page
    await g.goto(f"/t/{w.code}")
    await expect(g.get_by_role("heading", name="Friday")).to_be_visible()
    await expect(g.get_by_text("Maya is hosting and lets you in.")).to_be_visible()
    await g.get_by_role("button", name="Take a seat").click()
    await g.locator("#ask").get_by_label("Your name", exact=True).fill("Leo")
    await g.locator("#ask-more summary").click()
    await g.get_by_label("Note to the host").fill("Sam's brother")
    await g.get_by_role("button", name="Ask for a seat").click()
    await expect(g.get_by_role("heading", name="Asking Maya")).to_be_visible()
    assert guest.state is None, "a waiting person received a state"
    await w.approve(host, "Leo")
    await guest.until("a seat", lambda s: s["you"]["seat"] == 1)
    await w.notice(host, "players are ready", "Start")
    for x in (host, guest):
        await x.until("two cards", lambda s: s["hand"] and len(x.cards()) == 2)
    await w.play([host, guest], 1)
    stranger = await w.person("Stranger")
    await stranger.page.goto("/t/AAAAAAAAAAAAAAAA")
    await expect(stranger.page.get_by_role("heading", name="This link does not work")).to_be_visible()
    return "created, asked, approved, one hand played; wrong link refused"


async def play(w: World) -> str:
    """Three players, five hands, with raises and folds, and one choice made in advance."""
    people = await w.table("Maya", "Leo", "Priya")
    queued = asyncio.create_task(advance(people))
    def choose(p: Player, hand: int) -> str:  # a whole hand takes 15 s, so only the second one goes to a showdown
        if hand != 1:
            return "fold"
        first = not any(e["type"] in ("raise", "bet") for e in p.state["hand"]["log"])
        return "raise" if first and p.state["hand"]["street"] == "turn" else "call"
    try:
        n = await w.play(people, 5, choose, 95)  # 60 s on a quiet machine
        used = await asyncio.wait_for(queued, 1)
    finally:
        queued.cancel()
    return f"{n} hands, {used}"


async def advance(people: list[Player]) -> str:
    """Press Check in advance on the first chance; the page must then act by itself."""
    while True:
        for p in people:
            b = p.page.get_by_role("group", name="Decide in advance").get_by_role("button", name="Check / fold")
            if p.state["hand"] and not p.state.get("legal") and await b.is_visible():
                try:
                    await b.click(timeout=800)
                    if await b.get_attribute("aria-pressed", timeout=500) == "true":
                        return "one choice in advance"
                except Exception:
                    pass  # the turn came first
        await asyncio.sleep(.1)


async def reload(w: World) -> str:
    """Reload in the middle of a hand: same hand, same cards, and the buttons work."""
    a, b = await w.table("Maya", "Leo")
    for p in (a, b):
        hand, cards, n = p.state["hand"]["hand"], p.cards(), p.states
        assert len(cards) == 2
        await p.page.reload()
        await p.until("a state after the reload", lambda s: p.states > n)
        assert p.state["hand"]["hand"] == hand and p.cards() == cards, f"{p.name}: another hand or other cards after a reload"
    await w.play([a, b], 1)
    return "both reloaded mid hand and played on"


async def pin(w: World) -> str:
    """A lost phone: name and PIN on a new one, mid hand. A wrong PIN first."""
    a, b = await w.table("Maya", "Leo")
    hand, cards = b.state["hand"]["hand"], b.cards()
    new = await w.person("Leo's new phone", PHONE)
    await new.page.goto(f"/t/{w.code}")
    await new.button("I already have a seat").click()
    await new.page.get_by_label("Your name at the table").fill("Leo")
    await new.page.locator("#pin").get_by_label("6-digit PIN").fill("000000")
    await new.button("Get my seat back").click()
    await expect(new.page.get_by_text("That did not match.")).to_be_visible()
    await new.page.locator("#pin").get_by_label("6-digit PIN").fill("246802")
    await new.button("Get my seat back").click()
    await took_over(new, b, hand, cards)
    await w.play([a, new], 1)
    return "wrong PIN refused, right one took the seat mid hand, old page signed out"


async def move(w: World) -> str:
    """Move to another device by link, as the host, mid hand."""
    a, b = await w.table("Maya", "Leo")
    hand, cards = a.state["hand"]["hand"], a.cards()
    await open_panel(a, "Settings")
    await a.button("Move to another device").click()
    box = a.page.get_by_role("dialog", name="Move to another device")
    await box.get_by_role("button", name="Copy link").click()
    link = await a.page.evaluate("navigator.clipboard.readText()")
    assert f"/t/{w.code}#move=" in link, "the copied link is not a move link"
    new = await w.person("Maya's laptop")
    await new.page.goto(link)
    await took_over(new, a, hand, cards)
    assert "#" not in new.page.url, "the secret is still in the address bar"
    assert "kick" in new.state["you"]["can"], "the host role did not move"
    second = await w.person("Somebody else")
    await second.page.goto(link)
    await expect(second.page.get_by_role("heading", name="This move link did not work")).to_be_visible()
    await w.play([new, b], 1)
    return "link moved the host mid hand, and works only once"


async def took_over(new: Player, old: Player, hand: str, cards: list[str]) -> None:
    await new.until("the seat", lambda s: s["hand"])
    assert new.state["hand"]["hand"] == hand and new.cards() == cards, "not the same hand and cards on the new device"
    await expect(old.page.get_by_role("heading", name="Signed out here")).to_be_visible()


async def rebuy(w: World) -> str:
    """All in until somebody is broke, then ask for chips, approve, and check the ledger."""
    a, b = await w.table("Maya", "Leo", stack=300)
    for _ in range(4):
        await w.play([a, b], 1, lambda p, hand: "allin", 40)  # one: after a split pot the next one may be the last there is
        for p in (a, b):  # whoever does not see the end yet is all in, and that is 0 as well
            await p.until("the end of the hand", lambda s: s["hand"]["done"], 20)
        if broke := next((p for p in (a, b) if p.me()["stack"] == 0), None):
            break
        done = a.state["hand"]["hand"]
        for p in (a, b):  # both: for whoever still sees the last one, a hand is over at once
            await p.until("the next hand", lambda s: s["hand"]["hand"] != done, 20)
    else:
        raise AssertionError("four all-ins and nobody is broke")
    # Below the table while the next hand waits, as a notice after that.
    below, notice = broke.page.locator(".pills .buy"), broke.page.locator(".notice").filter(has_text="You are out of chips.")
    await expect(below.or_(notice).first).to_be_visible(timeout=20000)
    if await below.is_visible():
        await broke.page.wait_for_timeout(500)
        assert not await notice.count(), "the rebuy is offered twice"
        await below.click()
    else:
        await w.notice(broke, "You are out of chips.", "Rebuy 1,000")
    if broke is b:
        await w.notice(a, "Leo asks for 1,000", "Approve")
    await broke.until("the chips", lambda s: next(r for r in s["ledger"] if r["person"] == s["you"]["id"])["bought_in"] == 1300)
    for p in (a, b):
        assert sum(r["net"] for r in p.state["ledger"]) == 0, "the ledger does not add up to 0"
    await open_panel(a, "Ledger")
    await expect(a.page.get_by_role("row", name=re.compile(f"{broke.name}.*1,300"))).to_be_visible()
    old = a.state["hand"]["hand"]
    await a.until("a hand after the rebuy", lambda s: s["hand"]["hand"] != old and len(s["hand"]["players"]) == 2, 20)
    return f"{broke.name} went broke and bought in again; ledger adds up"


async def leave(w: World) -> str:
    """Leave during a hand; the others stay. Back with the same chips."""
    a, b, c = await w.table("Maya", "Leo", "Priya")
    await open_panel(b, "Settings")
    await b.button("Leave table").click()
    box = b.page.get_by_role("dialog", name="Leave the table?")
    await expect(box.get_by_role("button", name="Leave after this hand")).to_be_visible()
    await box.get_by_role("button", name="Leave now and fold").click()
    await expect(b.page.get_by_role("heading", name="You left the table")).to_be_visible()
    await w.play([a, c], 1)
    await a.until("Leo to be gone", lambda s: all(p["name"] != "Leo" or p["left"] for p in s["people"]))
    line = next(r for r in a.state["ledger"] if r["name"] == "Leo" and r["left"])
    chips = f"{line['stack']:,}"
    await b.page.reload()  # the page as it is on coming back later
    await expect(b.page.locator("#say-text")).to_contain_text(chips)
    await b.page.screenshot(path=SHOTS / "back-ask.png")
    await b.button("Take your seat again").click()  # who left by themselves asks nobody
    await a.until("Leo with the same chips", lambda s: any(r["name"] == "Leo" and not r["left"] and r["bought_in"] == line["bought_in"] for r in s["ledger"]))
    return "left mid hand, the others played on, and came back with the same chips"


async def headsup(w: World) -> str:
    """Two people, a computer and a phone: who posts and who acts first, then all in, run it twice, and a reload while it is asked."""
    a, b = people = await w.table("Maya", "Leo")
    seen = []
    for _ in range(2):
        await w.play(people, 1)
        h = a.state["hand"]
        button, other = h["button"], next(p["seat"] for p in h["players"] if p["seat"] != h["button"])
        blinds = [(e["seat"], e["amount"]) for e in h["log"] if e["type"] == "blind"]
        assert sorted(blinds, key=lambda x: x[1]) == [(button, 5), (other, 10)], f"blinds {blinds}, button {button}"
        moves, street = [], None
        for e in h["log"]:
            if e["type"] == "street":
                street, first = e["name"], True
            elif e["type"] in ("call", "check", "bet", "raise") and first:
                moves.append((street, e["seat"]))
                first = False
        assert [s for _, s in moves] == [button, other, other, other], f"first to act on each street: {moves}, button {button}"
        for p in people:  # the button on the screen is at the seat with the button
            slot = (button - p.state["you"]["seat"]) % 6
            near = await p.page.evaluate("""() => { const c = e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }, d = c(document.querySelector('.dealer'));
                return [...document.querySelectorAll('.seat:not(.empty)')].map(e => [Math.hypot(c(e.querySelector('.plate'))[0] - d[0], c(e.querySelector('.plate'))[1] - d[1]), +e.dataset.slot]).sort((x, y) => x[0] - y[0])[0][1]; }""")
            assert near == slot, f"{p.name}: the dealer button is beside slot {near}, not {slot}"
        seen.append(button)
        await asyncio.gather(*(p.until("the next hand", lambda s: s["hand"] and s["hand"]["hand"] != h["hand"], 20) for p in people))
    assert seen[0] != seen[1], "the button did not move"
    play = asyncio.gather(allin(a, "call"), allin(b))  # the phone raises, so its sizes are looked at
    await asyncio.gather(*(p.until("the question", lambda s: s["run_twice"], 40) for p in people))
    await play
    await b.page.reload()
    for p in people:
        await p.button(re.compile("^Run it twice")).click()
    await asyncio.gather(*(p.until("two boards", lambda s: s["hand"]["done"] and s["hand"].get("boards"), 40) for p in people))
    for p in people:
        await expect(p.page.locator(".msg.on")).to_contain_text("Second: ", timeout=20_000)
        assert await p.page.locator(".stage > .card.up:not(.mine)").count() >= 5 + 2, f"{p.name}: cards are missing on the table"
    assert sum(p["stack"] for p in a.state["people"]) == 2000, "chips got lost"
    return "blinds, order and button right in 2 hands, all in run twice after a reload"


SPLIT = (("pineapple", None), ("sohe", "Hold'em"), ("sobacc", "Bacc"), ("sojack", "Blackjack"), ("sodraw", "Draw"), ("sodrawbacc", "Bacc"), ("drawmaha", "Draw"), ("drawmaha49", "Points"), ("omahabac", "Bacc"), ("omahajack", "Blackjack"), ("drawmabacc", "Bacc"), ("drawmajack", "Blackjack"), ("tictacbacc", "Bacc"), ("pass49", "Low"))
SPLITS = 5


async def hears(p: Player, words: str, seconds: float = 90) -> None:
    """The table says this. A part of a pot is on screen for about a second, and expect() looks only once a second."""
    said, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        for text in await p.page.locator(".msg.on").all_inner_texts():
            if re.search(words, text):
                return
            if text not in said:
                said.append(text)
        await asyncio.sleep(.1)
    raise AssertionError(f"{p.name} never saw {words!r}, only {said}")


async def split(w: World) -> str:
    """Two people play a hand of Crazy Pineapple and of each split pot game to the end, a computer and a phone. Both see each half said.
    split0 to split4 are a few of the games each, at tables of their own: a hand takes about 25 s, nearly all of it waiting."""
    games = SPLIT[int(w.step.removeprefix("split"))::SPLITS]
    people = await w.table("Maya", "Leo", games=[g for g, _ in games], rotate_every=1)
    said = []
    for i, (game, pre) in enumerate(games):
        await asyncio.gather(*(w.play(people, 1), *(hears(p, f"{pre}: |both halves: |all three: " if pre else "wins? |[Ss]plit") for p in people)))
        h = people[0].state["hand"]
        assert {x["half"] for x in h["wins"]} - {None, "omaha", "draw", "bacc", "blackjack", "holdem", "points", "few"} == set(), h["wins"]
        for p in people:
            await p.page.screenshot(path=SHOTS / f"split-{game}-{p.name}.png")
        said.append(h["game"])
        assert h["game"] == game, h["game"]
        if i < len(games) - 1:
            await asyncio.gather(*(p.until("the next hand", lambda s: s["hand"]["hand"] != h["hand"] and not s["hand"]["done"], 20) for p in people))
    for game in {g for g, _ in games if g.startswith(("sodraw", "drawma", "tictacbacc"))}:
        draws = {e["count"] for _, m in w.leaks.messages if m["hand"] and m["hand"]["game"] == game for e in m["hand"]["log"] if e["type"] == "draw"}
        assert draws == {1, 2}, f"the draws of {game} did not happen: {draws}"
    return "one hand each of " + ", ".join(said)


async def allin(p: Player, choice: str = "allin") -> None:
    while p.state["hand"]["to_act"] is not None and not p.state["run_twice"]:
        await p.act(choice)
        await asyncio.sleep(.05)


async def last_call(people: list[Player]) -> Player:
    """Play to a bet on the river that only one player still has to answer. They may roll."""
    end = time.monotonic() + 60
    while time.monotonic() < end:
        for p in people:
            if legal := p.state.get("legal"):
                if legal.get("roll"):
                    return p
                await p.act("raise" if p.state["hand"]["street"] == "river" and legal["check"] else "call")
        await asyncio.sleep(.05)
    raise AssertionError("nobody could roll")


async def roll(w: World) -> str:
    """Three people, one of them rolls. Nobody is asked, no hand is open before it, and what the pages show is the server's."""
    people = await w.table("Maya", "Leo", "Priya", roll="ask")
    said = []
    p = await last_call(people)
    await expect(p.page.locator(".rollit")).to_be_visible(timeout=10_000)
    await asyncio.sleep(.5)
    await p.page.locator(".rollit").click()
    for x in people:
        assert not any(c.get("card") for q in x.state["hand"]["players"] if q["person"] != x.state["you"]["id"] for c in q["cards"]), "a hand is open before the roll"
    await p.page.locator(".throw").click()

    async def watch(x: Player) -> None:
        s = await x.until("the roll", lambda s: s["hand"]["done"] and s["hand"].get("roll") and s)
        h, r = s["hand"], s["hand"]["roll"]
        name = "You" if r["seat"] == s["you"]["seat"] else p.name
        await hears(x, r"^Calling (costs|loses)")
        assert await x.page.locator(".dice.on").count() == 1, f"{x.name}: no bar"
        await hears(x, f"^{r['roll']}: {name} {r['picked']}s?$")
        at = await x.page.evaluate("document.querySelector('.dice').lastElementChild.style.translate")
        assert at.split("%")[0] == f"{r['roll'] - .5:g}", f"{x.name}: the marker stands at {at}, the roll was {r['roll']}"
        await x.page.wait_for_function("() => document.querySelector('.seat.win')", timeout=20_000)
        left = s["next_hand_at"] / 1000 - time.time()
        assert left > 1.4, f"{x.name}: only {left:.1f} s to look at the end"
        slots = await x.page.evaluate("[...document.querySelectorAll('.seat.win')].map(e => +e.dataset.slot).sort()")
        assert slots == sorted({(v["seat"] - s["you"]["seat"]) % 6 for v in h["wins"]}), f"{x.name}: the pot went to {slots}"
        await asyncio.sleep(.7)
        shown = await x.page.evaluate("Object.fromEntries([...document.querySelectorAll('.seat:not(.empty)')].map(e => [e.dataset.slot, e.querySelector('.st').textContent]))")
        assert shown == {str((v["seat"] - s["you"]["seat"]) % 6): f"{v['stack']:,}" for v in s["people"]}, f"{x.name}: stacks {shown}"
        said.append((r["roll"], r["picked"], sum(v["stack"] for v in s["people"])))
    await asyncio.gather(*(watch(x) for x in people))
    assert len(set(said)) == 1 and said[0][2] == 3000 and said[0][1] == ("call" if said[0][0] <= 50 else "fold"), said
    return f"one roll: {said[0][0]}, {said[0][1]}, the same on three screens"


async def alone(w: World) -> str:
    """Heads up one leaves in the middle of a hand, asks for a seat again, and the game goes on."""
    a, b = await w.table("Maya", "Leo")
    hand = a.state["hand"]["hand"]
    await open_panel(b, "Settings")
    await b.button("Leave table").click()
    box = b.page.get_by_role("dialog", name="Leave the table?")
    await expect(box.get_by_role("button", name="Leave after this hand")).to_be_visible()
    await box.get_by_role("button", name="Leave now and fold").click()
    await expect(b.page.get_by_role("heading", name="You left the table")).to_be_visible()
    end = time.monotonic() + 20
    while (h := a.state["hand"]) and not h["done"]:
        assert time.monotonic() < end, "the hand does not end after one of two left"
        await a.act()
        await asyncio.sleep(.05)
    assert a.me()["stack"] in (1005, 1010), "whoever stays does not have the blinds"
    await expect(a.page.locator(".ptable")).to_contain_text("Waiting for players", timeout=15_000)
    c = await w.person("Leo", PHONE)
    await c.api(f"/t/{w.code}/request", {"name": "Leo", "stack": 1000, "pin": "246802"})
    await a.until("the request", lambda s: s["requests"])
    await w.approve(a, "Leo")
    await c.page.goto(f"/t/{w.code}")
    await c.until("the first state", lambda s: True)
    if a.state["table"]["status"] != "playing":
        await w.notice(a, "", re.compile("Start|Resume"))
    await a.until("the next hand", lambda s: s["hand"] and s["hand"]["hand"] != hand and not s["hand"]["done"], 20)
    await w.play([a, c], 1)
    return "one left mid hand, the other won the pot, a new player sat down and they played"


async def watching(w: World) -> str:
    """Ask to watch, watch a hand, look at it again, reload, chat, take a seat, get up again in the middle of a hand, be removed."""
    a, b = await w.table("Maya", "Leo")
    c = await w.person("Ines", PHONE)
    shot = lambda p, what: p.page.screenshot(path=SHOTS / f"watching-{what}.png")
    await c.page.goto(f"/t/{w.code}")
    await c.page.locator("#to-watch").click()
    await c.page.evaluate("document.getElementById('ask-more').open=true")
    await expect(c.page.locator("#ask [name=stack]")).to_be_hidden()
    await c.page.locator("#ask").get_by_label("Your name", exact=True).fill("Ines")
    await shot(c, "1-ask")
    await c.button("Ask to watch").click()
    await expect(c.page.get_by_role("heading", name="Asking Maya")).to_be_visible()
    assert c.state is None, "a waiting person received a state"
    await expect(a.page.locator(".notice", has_text="Ines wants to watch")).to_be_visible()
    await shot(a, "2-host-is-asked")
    await w.notice(a, "Ines wants to watch", "Approve")
    await c.until("the table", lambda s: s["you"].get("watching"))

    async def outside() -> None:
        assert not c.cards() and all("side" not in r for r in c.state["ledger"]) and await c.page.locator(".card.mine").count() == 0, "a watcher has something of their own"
        await expect(c.button("Stop watching")).to_be_visible()
        await expect(c.page.locator(BAR)).to_be_hidden()

    await outside()
    await w.play([a, b], 1)
    await outside()
    await shot(c, "3-table")
    n = c.states
    await c.page.reload()
    await c.until("a state after the reload", lambda s: c.states > n)
    await expect(c.button("Stop watching")).to_be_visible()
    await c.button("Hands", exact=True).click()
    await expect(c.page.locator("#review")).to_be_visible()
    await asyncio.sleep(.6)
    await shot(c, "4-hands")
    await c.page.keyboard.press("Escape")
    await c.page.keyboard.press("t")
    await c.page.locator("#panel").get_by_label("Message", exact=True).fill("Good evening")
    await c.page.keyboard.press("Enter")
    await a.until("the message", lambda s: s["chat"] and s["chat"][-1].get("watching"))
    await c.page.keyboard.press("Escape")
    await c.page.keyboard.press("Escape")
    await open_panel(a, "Chat")
    await expect(a.page.get_by_text("Ines (watching)").first).to_be_visible()
    await open_panel(a, "Players")
    await expect(a.page.get_by_role("heading", name="1 watching")).to_be_visible()
    await shot(a, "5-players")
    await a.page.keyboard.press("Escape")

    await c.button("Ask for a seat").click()
    await asyncio.sleep(.4)
    await shot(c, "6-ask-for-a-seat")
    await c.page.get_by_role("dialog").get_by_role("button", name="Ask", exact=True).click()
    await expect(c.button("Asked for a seat")).to_be_disabled()
    await shot(c, "7-asked")
    await w.notice(a, "Ines, who is watching, wants a seat", "Approve")
    await c.until("a seat", lambda s: s["you"].get("seat") == 2)
    playing = asyncio.create_task(w.play([a, b], 2))  # Ines says as soon as there are cards that she gives the seat up
    try:
        await c.until("cards", lambda s: s["hand"] and len(c.cards()) == 2, 40)
        await shot(c, "8-seated")
        await expect(c.button("Stop watching")).to_be_hidden()
        await open_panel(c, "Settings")
        await c.button("Leave table").click()
        await asyncio.sleep(.4)
        await shot(c, "9-leave-or-watch")
        await c.button("Leave the seat and watch").last.click()
        await c.until("to be on the way out when the hand is over", lambda s: s["you"].get("going") == "watch" or s["you"].get("watching"))
        await c.page.keyboard.press("Escape")
        await c.page.keyboard.press("Escape")
        end = time.monotonic() + 60
        while not c.state["you"].get("watching"):  # she plays this hand to its end
            assert time.monotonic() < end, "she does not get up when the hand is over"
            await c.act()
            await asyncio.sleep(.05)
        await outside()
        await playing
    finally:
        playing.cancel()
    await outside()
    assert any(r["name"] == "Ines" for r in a.state["ledger"]), "the ledger line is gone"
    await open_panel(a, "Players")
    await a.button("Remove Ines").click()
    await a.page.get_by_role("dialog").get_by_role("button", name="Remove", exact=True).click()
    await expect(c.page.get_by_role("heading", name="You were removed")).to_be_visible()
    await a.until("nobody to watch", lambda s: not s["watchers"])
    return "asked, watched, reloaded, chatted, sat down, got up mid hand, was removed"


async def open_panel(p: Player, tab: str) -> None:
    word, page = p.page.locator(f"#nav-{tab.lower()}"), p.page
    if await word.is_visible():  # a wide screen: the words at the top are the tabs
        if await word.get_attribute("aria-expanded") != "true":
            await word.click()
    elif tab == "Chat":  # on a phone the button opens the small bar
        await page.keyboard.press("t")
    else:
        if not await page.locator("#tab-players").is_visible():
            await page.locator("#nav-table").click()
        await page.locator(f"#tab-{tab.lower()}").click()
    if tab == "Settings" and await (you := page.locator("#panel .sections").get_by_role("tab", name="You")).is_visible():
        await you.click()


async def openface(w: World) -> str:
    """A hand of open-face for three with few chips and dear points: set card by card, one page is loaded anew in the middle, and who cannot cover it pays from the bankroll."""
    import random
    sys.path[:0] = [str(ROOT)]
    sys.path += [str(p) for p in ROOT.glob(".venv/lib/python3*/site-packages")]  # the bots choose the rows, and need the server's packages
    from poker import bots
    people = await w.table("Ann", "Ben", "Cleo", stack=100, ofc="only", ofc_point=50, start=False)
    await w.notice(people[0], "players are ready", "Start")
    await asyncio.gather(*(p.until("open-face", lambda s: s["ofc"]) for p in people))
    first, sets, reloaded, end = people[0].state["ofc"]["hand"], 0, False, time.monotonic() + 80
    while people[0].state["ofc"]["phase"] == "play":
        assert time.monotonic() < end, "the hand does not end"
        p = next((p for p in people if (p.state["ofc"].get("mine") or {}).get("now")), None)
        if not p:
            await asyncio.sleep(.05)
            continue
        mine = p.state["ofc"]["mine"]
        if mine["round"] == 3 and not reloaded:
            reloaded, before = True, (mine, p.state["ofc"]["players"])
            p.state = None
            await p.page.reload()
            await p.until("the hand after loading anew", lambda s: s["ofc"])
            assert (p.state["ofc"]["mine"], p.state["ofc"]["players"]) == before, "after loading anew it is not the same hand"
        await expect(p.page.locator(".hand3 .card")).to_have_count(len(mine["cards"]), timeout=10_000)
        await asyncio.sleep(.6)
        want = bots.ofc_set(p.state, random.Random(), 3)
        for row, name in enumerate(("front", "middle", "back")):
            for k in want[name]:
                there = await p.page.locator(".hand3 .card").evaluate_all("L => L.map(e => e.code)")
                await p.page.locator(".hand3 .card").nth(there.index(mine["cards"][k]["card"])).click(position={"x": 10, "y": 18})
                await p.page.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
                await asyncio.sleep(.25)
        await p.page.locator(".set3").click()
        await p.until("the cards to count", lambda s: not ((s["ofc"] or {}).get("mine") or {}).get("now") or s["ofc"]["mine"]["round"] != mine["round"], 5)
        sets += 1
    await asyncio.gather(*(p.until("the end", lambda s: s["ofc"] and s["ofc"]["phase"] == "done") for p in people))
    over, lines = people[0].state["ofc"], people[0].state["ledger"]
    assert over["hand"] == first and sets == 15 and reloaded, f"{sets} times set"
    assert sum(x["net"] for x in lines) == 0 == sum(p["result"]["net"] for p in over["players"]), "the ledger does not add up"
    assert not any(p["result"]["missing"] for p in over["players"]) and all(p["stack"] >= 0 for p in over["players"]), "somebody without a limit did not pay in full"
    debts = [p["result"]["bankroll"] for p in over["players"] if p["result"]["bankroll"]]
    for p in people:
        mine = next(x for x in over["players"] if x["person"] == p.state["you"]["id"])
        if mine["result"]["bankroll"]:
            await expect(p.page.locator(".ofc .sums3")).to_contain_text("from your bankroll", timeout=10_000)
        if not mine["stack"]:  # also who lost exactly what they had
            below, notice = p.page.locator(".pills .buy"), p.page.locator(".notice").filter(has_text="You are out of chips.")
            await expect(below.or_(notice).first).to_be_visible(timeout=10_000)
            await p.page.wait_for_timeout(500)
            await (below if await below.is_visible() else notice.get_by_role("button", name=re.compile("^Rebuy"))).click()
            if p is not people[0]:
                await w.notice(people[0], f"{p.name} asks for", "Approve")
    for p in people:
        await p.until("a hand of all three after that", lambda s: s["ofc"] and s["ofc"]["hand"] != first and len(s["ofc"]["players"]) == 3, 80)
        assert sum(x["net"] for x in p.state["ledger"]) == 0, "the ledger does not add up after the rebuy"
    return f"a hand set by three, one loaded anew, {len(debts)} paid from the bankroll and bought in again"


STEPS = {f.__name__: f for f in (join, play, reload, pin, move, rebuy, leave, headsup, roll, alone, watching, openface)} | {f"split{i}": split for i in range(SPLITS)}


# --- running --------------------------------------------------------------------------------------

def project_python() -> str:
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True)
    for root in (ROOT, Path(common.stdout.strip()).parent):
        if (root / ".venv/bin/python").exists():
            return str(root / ".venv/bin/python")
    sys.exit("No .venv with the server's packages. See CLAUDE.md.")


async def run_step(browser, base: str, name: str, serial: int, report: str | None = None) -> bool:
    w, start, note = World(browser, base, name, serial), time.monotonic(), ""
    try:
        note = await asyncio.wait_for(STEPS[name](w), 160 if name.startswith(("split", "openface")) else 110)
        failed = []
    except Exception as e:
        where = next((f"line {f.lineno}" for f in reversed(traceback.extract_tb(e.__traceback__)) if f.filename == __file__), "")
        failed = [f"{where}: {type(e).__name__}: {clean(e).strip()[:600]}"]
    failed += await w.check()
    if failed:
        for p in w.players:
            try:
                await p.page.screenshot(path=SHOTS / f"{name}-{re.sub('[^A-Za-z]+', '-', p.name)}.png")
            except Exception:
                pass
    states, secrets = len(w.leaks.messages), w.leaks.secrets()
    for p in w.players:
        await p.ctx.close()
    print(f"{'FAIL' if failed else 'ok  '} {name:7} {time.monotonic() - start:5.1f} s  {note} [{states} states, {secrets} private cards]", flush=True)
    for f in failed:
        print(f"       {f}", flush=True)
    if report:
        with open(report, "a") as out:
            out.write(json.dumps({"step": name, "seconds": round(time.monotonic() - start, 1), "why": failed}) + "\n")
    return not failed


async def main(a) -> int:
    test_the_leak_check()
    SHOTS.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{a.port}"
    with tempfile.TemporaryDirectory(dir=SHOTS) as folder:
        env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(a.port),
               "POKER_DB": f"{folder}/poker.db"}
        with open(f"{folder}/log", "w") as log:
            server = subprocess.Popen([project_python(), "-m", "poker.server"], cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            await asyncio.sleep(2)
            if server.poll() is not None:
                sys.exit(f"The server did not start:\n{Path(folder, 'log').read_text()[-1500:]}")
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=not a.headed)
                try:
                    steps, room, long = a.steps or list(STEPS), asyncio.Semaphore(a.rooms), ("split", "headsup", "play", "rebuy")

                    async def step(i: int, name: str) -> bool:  # all at once is too much for a busy machine
                        async with room:
                            return await run_step(browser, base, name, i, a.report)
                    # the long ones first, so nobody waits for them at the end
                    good = await asyncio.gather(*(step(steps.index(s), s) for s in sorted(steps, key=lambda s: not s.startswith(long))))
                finally:
                    await browser.close()
            if a.keep:
                await asyncio.to_thread(input, f"Server still at {base}. Enter to stop. ")
        finally:
            server.terminate()
            server.wait(10)
        if log := Path(folder, "log").read_text():
            print("FAIL server log is not empty:\n" + clean(log)[-1500:])
            if a.report:
                with open(a.report, "a") as out:
                    out.write(json.dumps({"step": "server log", "seconds": 0, "why": ["the server's log is not empty"]}) + "\n")
            good.append(False)
    print(f"{sum(good)} of {len(good)} steps passed" + ("" if all(good) else f". Screenshots: {SHOTS}"))
    return not all(good)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("steps", nargs="*", help="which of: " + " ".join(STEPS) + ". split: all of split0, split1, ...")
    p.add_argument("--port", type=int, default=free_port())
    p.add_argument("--rooms", type=int, default=4, help="how many steps at the same time")
    p.add_argument("--report", help="a file that gets a line for each step, for tools/suite.py")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--keep", action="store_true")
    args = p.parse_args()
    chosen = {name: [s for s in STEPS if s == name or name == "split" and s.startswith(name)] for name in args.steps}
    if wrong := [name for name, found in chosen.items() if not found]:
        p.error(f"no step {wrong[0]}. There are: " + " ".join(STEPS))
    args.steps = [s for found in chosen.values() for s in found]
    sys.exit(asyncio.run(main(args)))
