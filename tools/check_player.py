"""What a player meets, on the real page: chips on their way, a seat with side games, their own limit, a flip, the way back to a seat, hiding somebody's emotes.
  ~/code/games/games/venv/bin/python tools/check_player.py [--out DIR] [--only chips|limit|flip|seat|small] [--size WxH]
It is good when: chips on their way take one line and lie on nothing, at any size, with the longest line about the game; a limit sends nothing but the limit and says so;
two quick taps on Flip propose the smallest amount, and the table is in sight afterwards with a word about it; whoever asks for a seat reads the most each side game costs;
and every name in the directions back to a seat is on the screen where they say. Get 0 problems, then LOOK at the pictures."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_picks import FIVE, Page  # noqa: E402
from check_table import MEASURE, OUTSIDE, Browser, Sim  # noqa: E402
from poker.games import READY  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SIDES = {"side": "squid", "side_amount": 50, "squids": 8, "bounty_card": 40, "hot_streak": 20}
LINE = """()=>{const e=document.querySelector('.later .mine'),s=e.firstChild.getClientRects(),u=e.lastChild.getBoundingClientRect(),r=e.getBoundingClientRect();
  return !e.checkVisibility()?'not there':s.length!=1||Math.abs(s[0].top-u.top)>3?'more than one line':r.right>innerWidth+.5||r.left<0?'off the screen':''}"""
PANEL = "document.querySelector('#panel').classList.contains('open')"


class Seat(Page):
    """A page whose table can be replaced by another one."""
    turn = 0

    def table(self, me=0, **over):
        self.turn += 1
        s = self.sim = Sim(now=1_000_000.0 + 5000 * self.turn, **{"n": 4, **over})
        s.version = 1000 * self.turn
        if me == 0:
            s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now)
        self.sent.clear()
        return s

    def words(self, where):
        return " ".join(self.g.locator(where).inner_text().split())

    def toast(self):
        return self.words("#toast")


def chips(p):
    g, unit = p.g, 1
    for game in READY:
        n = 2 if game == "ofc" else 4
        for amount, yes, cents in ((1000, True, False),) + (((1000, False, False), (1_000_000, True, False), (1_000_000, False, False), (100_050, True, True)) if game in ("plo", "tictac", "sohe", "drawmabacc") else ()):
            unit = 100 if cents else 1
            s = p.table(n=n, game=game, stacks=[1000 * unit] * 6, blinds=(5 * unit, 10 * unit), cents=cents)
            for _ in range(8):
                if s.who() == s.ids[0]: break
                s.passive()
            s.t.command(s.ids[0], {"type": "rebuy", "amount": amount}, s.now)
            if yes: s.t.command(s.ids[1], {"type": "rebuy_answer", "person": s.ids[0], "ok": True}, s.now)
            v = s.view(); p.still(v); g.wait_for_timeout(250)
            what = f"{game} {amount}{'' if yes else ' asked'}{' cents' * cents}"
            words, line = p.words(".later .mine"), g.evaluate(LINE)
            p.need(re.fullmatch(r"(\+[\d,.]+ next|Asked (for )?[\d,.]+) · Undo".replace(" · ", " ?(· )?"), words), f"{what}: it says {words!r}")
            found = [x for x in g.evaluate(MEASURE, v) if re.search("your rebuy", x)]
            line and p.bad.append(f"{p.size} {what}: {line}")
            p.bad += [f"{p.size} {what}: {x}" for x in found]
            if line or found or game in ("tictac", "sohe", "drawmabacc", "nlhe"): p.shot(f"chips-{game}-{amount}{'-asked' * (not yes)}{'-BAD' * bool(line or found)}")
    g.click(".later .mine"); g.wait_for_timeout(200)
    p.need(p.sent[-1]["type"] == "rebuy_cancel", f"Undo sends {p.sent[-1:]}")


def limit(p):
    g = p.g
    s = p.table(stacks=[1000] * 4); t, me = s.t, s.ids[0]
    p.still(s.view()); g.keyboard.press("l"); g.wait_for_timeout(300)
    mine = lambda: p.words("#view-ledger tr.mine")
    p.need(mine() == "Your limit: none Change", f"the ledger says {mine()!r}")
    g.locator("tr.mine button").click(); g.wait_for_timeout(250)
    box = g.locator("dialog[open] .asktoo input")
    p.need(p.words("dialog[open] .asktoo") == "Ask Leo to let me rebuy up to this without asking" and not box.is_checked() and box.is_disabled(), "the question beside it: " + p.words("dialog[open] .asktoo"))
    g.fill("dialog[open] input", "2000"); p.fits("dialog[open]", 3, "limit")
    g.click("dialog[open] .btn.white"); g.wait_for_timeout(300)
    sent = {k: v for k, v in p.sent[-1].items() if k not in ("id", "key")}
    p.need(sent == {"type": "bankroll", "limit": 2000} and not t.raises and not t.credits and t.people[me].limit == 2000, f"a limit sends {sent} and asks {t.raises}")
    p.need(p.toast() == "Saved. You can't bring in more than 2,000.", "then it says " + p.toast())
    p.need(mine() == "Your limit: 2,000, 1,000 left Change" and "bankroll" not in p.words("#view-ledger").lower() and "credit" not in p.words("#view-ledger").lower(), "the ledger: " + p.words("#view-ledger"))
    p.fits("#panel", 4, "limit-ledger")
    # The question is their own to ask, waits with their limit, and goes with Undo.
    g.locator("tr.mine button").click(); g.wait_for_timeout(250); g.locator("dialog[open] .asktoo").click(); p.shot("limit-ask"); g.click("dialog[open] .btn.white"); g.wait_for_timeout(300)
    p.need(p.sent[-1].get("ask") is True and t.raises[me]["limit"] == 2000 and "Leo is asked about rebuys." in p.toast(), f"asking sends {p.sent[-1]}: {p.toast()}")
    p.need("You asked Leo to let you rebuy without asking, up to 2,000 in all." in p.words("#view-ledger"), p.words("#view-ledger")); p.fits("#panel", 4, "limit-asked")
    g.get_by_role("button", name="Take it back").click(); g.wait_for_timeout(250)
    p.need(not t.raises and t.people[me].limit == 2000, "the question cannot be taken back")
    # From Add chips, and back to it.
    t.command(s.ids[1], {"type": "credit", "person": me, "limit": 1500}, s.now); p.push(); g.keyboard.press("Escape"); g.wait_for_timeout(300)
    if g.evaluate(PANEL): g.click("#panel .tabrow button[aria-label='Close panel']")
    g.keyboard.press("Shift+B"); g.wait_for_timeout(400)
    p.need(p.words("dialog[open] .yourlimit") == "Your limit: 2,000, 1,000 left. Change", "Add chips says " + p.words("dialog[open]")); p.fits("dialog[open]", 3, "add")
    g.click("dialog[open] .yourlimit button"); g.wait_for_timeout(400)
    p.need("Up to 1,500 you rebuy without asking." in p.words("dialog[open]"), p.words("dialog[open]")); p.fits("dialog[open]", 3, "limit-granted")
    g.fill("dialog[open] input", "3000"); g.click("dialog[open] .btn.white"); g.wait_for_timeout(500)
    p.need(p.words("dialog[open] h2") == "Add chips" and "Your limit: 3,000, 2,000 left." in p.words("dialog[open]") and t.credits == {me: 1500}, "after it: " + p.words("dialog[open]"))
    g.keyboard.press("Escape")


def flip(p):
    g = p.g
    for host in (False, True):
        s = p.table(me=1 if host else 0, stacks=[1000] * 4, blinds=(5, 10), sides={"games": ["nlhe", "omahabac"], "flips": True})
        p.still(s.view()); g.keyboard.press("p"); g.wait_for_timeout(400)
        g.locator(".quickrow button", has_text="Flip").click(); g.wait_for_timeout(300)
        chosen = g.locator("dialog[open] input:checked").locator("xpath=..").inner_text()
        if host: g.locator("dialog[open] .flips label").first.click()
        else: p.need(chosen == "50", f"it starts on {chosen!r}")
        p.need(g.locator("dialog[open] .stacks label", has_text="My stack").is_visible(), "my stack is not in sight"); p.shot(f"flip-{'host' if host else 'player'}")
        g.click("dialog[open] form .btn.white"); g.wait_for_timeout(300)
        p.need(p.sent[-1].get("amount") == 50 and "of" not in p.sent[-1], f"two taps send {p.sent[-1]}")
        want = "Flip for 50. Asked after this hand." if host else "Flip for 50 proposed. Asked after this hand."
        p.need(p.toast() == want, f"after it: {p.toast()!r}"); p.need(p.w >= 900 or not g.evaluate(PANEL), "the panel still covers the table"); p.shot(f"flip-{'host' if host else 'player'}-after")
        # In a game that was picked: the words on the felt.
        s.t.command(s.t.host, {"type": "flip_cancel"}, s.now); s.t.flip_hands = 0; p.push(); g.wait_for_timeout(2500)
        g.evaluate("document.querySelector('#panel button[aria-label=\"Close panel\"]').click()"); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); g.locator("dialog[open] .flips label").first.click()
        g.click("dialog[open] .game"); g.locator("dialog[open] .tile[data-id=omahabac]").click(); g.wait_for_timeout(150)
        if g.get_by_role("button", name="Take this game").is_visible(): g.get_by_role("button", name="Take this game").click()
        g.click("dialog[open] form .btn.white"); g.wait_for_timeout(400)
        said = p.words(".msg"); p.need(said.replace("\u00a0", " ") == "Flip for 50, Omahabac", f"on the felt: {said!r}"); p.shot(f"flip-game-{'host' if host else 'player'}")
    # On tonight has a way to start one.
    s = p.table(sides={"flips": True}); p.still(s.view()); g.keyboard.press("a"); g.wait_for_timeout(400)
    row = g.locator("#view-games .set.about", has_text="Flips"); row.scroll_into_view_if_needed(); p.fits("#panel", 4, "flips-row")
    row.get_by_role("button", name="Propose one").click(); g.wait_for_timeout(300); p.need(p.words("dialog[open] h2") == "Propose a flip", "Flips leads nowhere"); g.keyboard.press("Escape")


def seat(p):
    s = p.table(sides=SIDES); games = s.t.status_for("x", s.now)["sides"]
    for status in ("none", "free"):
        q = Browser(p.pw, p.size, mobile=p.w < 1000, status="none", seated=False, more={"sides": games, "seat": "free"} if status == "free" else {"sides": games}); g = q.g
        if status == "none": g.click("#to-ask")
        g.wait_for_timeout(400)
        costs = dict(x.split("\n") for x in g.locator(".sidelines summary:visible").evaluate_all("L=>L.map(e=>[...e.querySelectorAll('span')].map(x=>x.textContent).join('\\n'))"))
        p.need(costs == {"Squid": "50 a squid, up to 400 a round", "Bounty card": "Up to 40 a hand", "Hot streak": "20 from each, no limit"}, f"{status}: the costs: {costs}")
        p.need(g.locator(".sidelines .chev:visible").count() == 3, "nothing shows that the rows open")
        g.screenshot(path=f"{p.out}/{p.size}-seat-{status}.png"); g.locator(".sidelines summary:visible").last.click(); g.wait_for_timeout(150); p.need("no limit to what you can lose" in g.locator(".sidelines:visible").inner_text(), "it does not open")
        if status == "none":
            g.evaluate("document.getElementById('ask-more').open=true"); too = g.locator("#ask .asktoo input"); p.need(not too.is_checked() and too.is_disabled(), "the question for rebuys is on"); g.fill("#ask [name=name]", "Zoe"); g.fill("#ask [name=limit]", "2000"); p.need(too.is_enabled() and "Ask Maya to let me rebuy" in g.locator("#ask .asktoo").inner_text(), "no question beside the limit"); g.locator("#ask .asktoo").scroll_into_view_if_needed(); g.screenshot(path=f"{p.out}/{p.size}-seat-more.png")
            p.bad += [f"{p.size} seat form: {x}" for x in g.evaluate(OUTSIDE, ["#s-ask", 3])]
            g.locator("#s-ask .back").click(); g.click("#to-pin"); g.wait_for_timeout(200); way = g.locator("#s-pin .note b").all_inner_texts(); g.screenshot(path=f"{p.out}/{p.size}-back.png")
        p.bad += [f"{p.size} page error: {e}" for e in q.errs]; q.b.close()
    # The way back names what is really there, for a player and for the host.
    g = p.g; g.keyboard.press("Escape")
    for host in (False, True):
        s = p.table(me=1 if host else 0); p.still(s.view())
        shown = lambda x: g.get_by_text(x, exact=True).locator("visible=true").count() > 0
        p.need(way == ["Settings", "Table", "Settings", "Move to another device", "Your seat", "You"], f"the way back names {way}")
        if g.evaluate(PANEL): g.click("#panel button[aria-label='Close panel']")
        if p.w < 900: p.need(shown("Table"), "no Table to press"); g.click("#nav-table"); g.wait_for_timeout(350); g.click("#tab-settings")
        else: p.need(shown("Settings"), "no Settings to press"); g.click("#nav-settings")
        g.wait_for_timeout(300)
        if host: p.need(shown("You"), "the host has no You"); g.locator("#panel .sections").get_by_role("tab", name="You", exact=True).click(); g.wait_for_timeout(150)
        for x in ("Your seat", "Move to another device"): p.need(shown(x), f"{'host' if host else 'player'}: no {x!r} in the settings")
        g.click("#panel button[aria-label='Close panel']")


def small(p):
    g = p.g
    s = p.table(n=6); p.still(s.view()); g.keyboard.press("p"); g.wait_for_timeout(400)
    row = g.locator(".person", has_text="Priya"); btn = row.locator(".mutes"); p.need(btn.inner_text() == "Hide emotes", f"it says {btn.inner_text()!r}"); p.fits("#panel", 4, "players")
    btn.click(); g.wait_for_timeout(200); p.need(btn.inner_text() == "Show emotes" and "emotes, throws and picture are hidden for you" in p.toast(), "hidden: " + p.toast()); p.shot("players-hidden"); btn.click()
    s.t.command(s.ids[0], {"type": "sit_out"}, s.now); p.push(); g.wait_for_timeout(200)
    p.need(g.locator(".quickrow button", has_text="I'm back").is_visible() and not g.get_by_text("Deal me in").count(), "two names for coming back"); p.shot("back-in")
    g.click("#panel button[aria-label='Close panel']")
    # The names in the menu keep clear of the edges of their buttons.
    p.table(sides={"games": list(READY), "choice": "hand"}); p.still(p.sim.view()); g.wait_for_timeout(400)
    for x in g.locator(".allgames:visible").all()[:1]: x.click(); g.wait_for_timeout(300)
    tiles = g.evaluate("()=>[...document.querySelectorAll('.tile')].filter(e=>e.checkVisibility()&&e.querySelector('b')).map(e=>{const d=document.createRange();d.selectNodeContents(e.querySelector('b'));const t=d.getBoundingClientRect(),r=e.getBoundingClientRect();return[e.textContent,Math.round(10*Math.min(t.left-r.left,r.right-t.right))/10]})")
    p.need(len(tiles) > 15 and not [x for x in tiles if x[1] < 4], f"names at the edge, of {len(tiles)}: {[x for x in tiles if x[1] < 4]}"); p.shot("menu")


PARTS = {"chips": chips, "limit": limit, "flip": flip, "seat": seat, "small": small}

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="shots"); a.add_argument("--size", action="append"); a.add_argument("--only", action="append", choices=PARTS); a.add_argument("--workers"); a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True); n = 0
    with sync_playwright() as pw:
        for size in a.size or [f"{w}x{h}" for w, h in FIVE]:
            for part in a.only or PARTS:
                p = Seat(pw, size, a.out, int(size.split("x")[0]) < 1000); p.pw = pw
                try: PARTS[part](p)
                except Exception as e: p.need(False, f"{part} stopped: {str(e)[:500]}"); p.shot(f"{part}-STOPPED")
                found = p.end(); n += len(found); print(size, part, *(found or ["ok"]), sep="\n  ", flush=True)
    raise SystemExit(f"{n} problems" if n else 0)
