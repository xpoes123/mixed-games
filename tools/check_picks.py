"""Your limit and the credit line, and the number of cards where a game is picked, on the real page. And a random game: the choice, and the names that run by.
  ~/code/games/games/venv/bin/python tools/check_picks.py [--out DIR] [--only bankroll|cards|chance|ahead] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_table  # noqa: E402
from check_table import OUTSIDE, Browser, Sim  # noqa: E402
from poker.games import DOUBLE, FAMILY, GAMES, READY  # noqa: E402
from poker.games import game as game_of  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FIVE = [(360, 560), (390, 664), (740, 360), (820, 1100), (1366, 768)]
check_table.SIZES.update({f"{w}x{h}": (w, h) for w, h in FIVE})


class Page(Browser):
    def __init__(self, pw, size, out, mobile):
        super().__init__(pw, size, mobile=mobile)
        self.size, self.out, self.bad = size, out, []

    def need(self, ok, what):
        ok or self.bad.append(f"{self.size} {what}")

    def shot(self, name):
        self.g.wait_for_timeout(350)
        self.g.screenshot(path=f"{self.out}/{self.size}-{name}.png")

    def fits(self, where, least, name):
        self.g.wait_for_timeout(350)
        self.g.wait_for_function("[...document.querySelectorAll('dialog[open]')].every(d=>d.getAnimations().every(a=>a.playState!='running'))")  # it slides in, late on a busy machine
        self.bad += [f"{self.size} {name}: {x}" for x in self.g.evaluate(OUTSIDE, [where, least])]
        self.shot(name)

    def end(self):
        self.bad += [f"{self.size} page error: {e}" for e in self.errs]
        self.b.close()
        return self.bad


def bankroll(pw, size, out):
    bad = []
    for cents in (False, True):
        unit = 100 if cents else 1
        # A player.
        p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
        g, k = p.g, "-cents" * cents
        s = p.sim = Sim(3, stacks=[1000 * unit] * 3, blinds=(5 * unit, 10 * unit), cents=cents)
        t, me, boss = s.t, s.ids[0], s.ids[1]
        t.command(me, {"type": "transfer", "person": boss}, s.now)
        mine = lambda: g.locator("#view-ledger tr.mine")
        p.still(s.view())
        g.keyboard.press("l")
        p.need("Your limit: none" in mine().inner_text(), "the line says " + mine().inner_text())
        p.fits("#panel", 4, "ledger-none" + k)
        edit = lambda v, asks=False: (mine().get_by_role("button").click(), g.fill("dialog[open] input", v), asks and g.locator("dialog[open] .asktoo input").check(), g.click("dialog[open] .btn.white"), g.wait_for_timeout(250))
        edit("999")
        p.need("already bought in 1,000" in g.locator("dialog[open] .error").inner_text() and not p.sent, "less than was bought in is not refused")
        g.fill("dialog[open] input", "3000.50" if cents else "3000")
        g.locator("dialog[open] .asktoo").click()
        p.fits("dialog[open]", 3, "edit" + k)
        g.click("dialog[open] .btn.white")
        g.wait_for_timeout(300)
        want = 300050 if cents else 3000
        p.need(p.sent[-1].get("limit") == want and t.raises[me]["limit"] == want and t.people[me].limit == want, f"asking sends {p.sent[-1:]}")
        p.need("is asked about rebuys" in g.locator("#toast").inner_text(), "after asking it says " + g.locator("#toast").inner_text())
        p.fits("#panel", 4, "asked" + k)
        t.command(boss, {"type": "bankroll_answer", "person": me, "ok": True, "limit": want}, s.now)
        p.push()
        g.wait_for_timeout(200)
        p.need(("2,000" + ".50" * cents + " left") in mine().inner_text() and "without asking" in mine().inner_text(), "after the yes: " + mine().inner_text())
        p.shot("ledger-set" + k)
        edit("2000")
        p.need(t.people[me].limit == 2000 * unit and "1,000 left" in mine().inner_text(), "less does not count at once")
        edit("9000", asks=True)
        g.get_by_role("button", name="Take it back").click()
        g.wait_for_timeout(250)
        p.need(not t.raises and t.people[me].limit == 9000 * unit, "it cannot be taken back")
        edit("")
        p.need(t.people[me].limit is None and "Your limit: none" in mine().inner_text(), "it cannot be taken away")
        bad += p.end()
        # The host.
        p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
        g = p.g
        s = p.sim = Sim(3, stacks=[1000 * unit] * 3, blinds=(5 * unit, 10 * unit), cents=cents)
        t, leo = s.t, s.ids[1]
        p.still(s.view())
        g.evaluate("window.__heard=0;const o=AudioBufferSourceNode.prototype.start;AudioBufferSourceNode.prototype.start=function(...a){window.__heard++;return o.apply(this,a)};0")
        g.mouse.click(5, p.h // 2)  # sound needs a touch first
        g.wait_for_timeout(600)
        was = g.evaluate("window.__heard")
        t.command(leo, {"type": "bankroll", "limit": 5000 * unit, "ask": True}, s.now)
        p.push()
        g.wait_for_timeout(500)
        p.need(g.evaluate("window.__heard") > was, "the host hears nothing")
        words = g.locator("#notices").inner_text()
        p.need("asks for a credit line of 5,000" in words, "the notice says " + words)
        p.fits("#notices", 2, "host-notice" + k)
        g.keyboard.press("l")
        g.wait_for_timeout(400)
        p.need("Your limit: none" in g.locator("tr.mine").inner_text(), "the host cannot set a limit")
        p.fits("#panel", 4, "host-ledger" + k)
        g.locator("#view-ledger .card").get_by_role("button", name="Approve").click()
        g.wait_for_timeout(300)
        p.need(t.people[leo].limit == 5000 * unit and not t.raises and t.people[leo].stack <= 1000 * unit, "the yes does not count")
        t.command(leo, {"type": "bankroll", "limit": 6000 * unit, "ask": True}, s.now)
        p.push()
        g.keyboard.press("Escape")
        g.wait_for_timeout(700)
        g.keyboard.press("Shift+D")
        g.wait_for_timeout(300)
        p.need(not t.raises and t.credits[leo] == 5000 * unit, "the key for no does nothing")
        bad += p.end()
    return bad


GROUPS = {"Cards": ["k-holdem", "holdem", "pineapple", "irish", "k-both", "sohe4", "sohe5", "k-omaha", "omaha4", "omaha6", "omaha5"], "Pot": ["five", "bacc", "jack", "most", "fewest", "low"], "Board": ["row", "nine", "two", "sixteen", "dice", "row"], "Extra": ["pass", "auction", "draw", "no", "pass", "draw", "team"]}


def whole(p, where=".question"):
    """The games that are not played much here too."""
    b = p.g.locator(f"{where} .allgames")
    if b.is_visible(): b.click()


def toggle(p, t, where=".question"):
    """Press a toggle, on a phone in its tab."""
    more = p.g.locator(f"{where} .own")
    if more.is_visible(): more.click()
    tab = p.g.locator(f"{where} [data-t=tab-{next(k for k, L in GROUPS.items() if t in L)}]")
    if tab.is_visible(): tab.click()
    p.g.click(f"{where} .mix-rows [data-t={t}]")


def make(p, id, where=".question"):
    """A game put together from Hold'em, press by press."""
    r = p.g.evaluate("id=>import('/static/recipes.js').then(m=>m.recipeOf(id))", id)
    back = p.g.locator(f"{where} .told").get_by_role("button", name="All games")
    if back.is_visible(): back.click()
    whole(p, where)
    p.g.locator(f"{where} .tile[data-id=nlhe]").click()
    own = p.g.locator(f"{where} .own")
    if own.is_visible(): own.click()  # before that the toggles are still those of the last game
    for t in [f"k-{'omaha' if r['cards'].startswith('omaha') else 'both' if r['cards'].startswith('sohe') else 'holdem'}", r["cards"], r["board"], *(x for x in r["parts"] if x not in ("omaha", "holdem")), *r["steps"]]:
        b = p.g.locator(f"{where} .mix-rows [data-t={t}]")
        if not b.count() or b.get_attribute("aria-pressed") != "true": toggle(p, t, where)
        p.g.wait_for_timeout(30 if where != ".question" else 0)


def cards(pw, size, out):
    bad, mobile = [], int(size.split("x")[0]) < 1000
    for label, games in (("all", list(READY)), ("few", ["nlhe", "plo", "plo5"]), ("one", ["nlhe", "plo6"]), ("only", ["plo", "plo5", "plo6"])):
        p = Page(pw, size, out, mobile)
        g = p.g
        def ask(n=3):
            s = p.sim = Sim(n, now=p.last[1] / 1000 + 100 if p.last[1] else 1_000_000.0, sides={"games": games, "choice": "hand", "bomb": 10, "double": label == "all"})
            p.version = getattr(p, "version", 0) + 1000
            s.version = p.version
            p.still(s.view())
            g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
            whole(p)
            return s
        named = lambda: g.locator(".question .tile[data-id] b").evaluate_all("L=>L.map(b=>b.textContent)")
        name, two = lambda: g.locator(".question .tile[aria-pressed=true] b").text_content(), lambda: g.locator(".question [data-t=two], .question .bombs button:has-text('Double board')").first.get_attribute("aria-pressed") == "true"  # one of the toggles, and before they are there a button
        deal = lambda: (g.click(".question .deal"), g.wait_for_timeout(200), p.sent[-1].get("game"))[-1]
        s = ask()
        want = {"all": ["Hold'em", "Crazy Pineapple", "PLO"], "few": ["Hold'em", "PLO"], "one": ["Hold'em", "PLO6"], "only": ["PLO"]}[label]
        p.need(named()[:len(want)] == want and len(named()) == len({FAMILY.get(x, x) for x in games if game_of(x).takes(3)}), f"{label}: the games are {named()}")
        p.fits(".choose", 3, f"cards-{label}-start")
        if label != "only": g.locator(".question .tile", has_text=want[-1]).click()
        p.need(name() == want[-1], f"{label}: {name()}")
        if label == "one":
            toggle(p, "omaha4")
            p.need(g.locator(".question .deal").is_disabled() and "Not on tonight" in g.locator(".question .deal").inner_text(), "a game that is off can be dealt")
            p.need(g.locator(".question .told .link").first.inner_text() == "Put it on", "the host cannot put it on")
            p.shot("cards-off")
            toggle(p, "omaha6")
            p.need(deal() == "plo6", "PLO6 alone")
            bad += p.end()
            continue
        toggle(p, "omaha5")
        p.fits(".choose", 4, f"cards-{label}-omaha")
        p.need(name() == "PLO5" and deal() == "plo5", f"{label}: five cards are not five")
        s = ask()  # the last number is remembered: its tile is that game
        key = str(named().index("PLO5") + 1)
        p.need(label != "only" or name() == "PLO5", f"{label}: it does not open on the one dealt last but on {name()}")
        if name() != "PLO5": g.keyboard.press(key)
        p.need(name() == "PLO5", f"{label}: key {key}: {name()}")
        sizes = ["PLO", "PLO5"] + ["PLO6"] * ("plo6" in games)  # only what is on tonight
        g.keyboard.press(key)
        p.need(name() == sizes[2 % len(sizes)], f"{label}: key {key} again: {name()}")
        g.keyboard.press("ArrowRight")
        p.need(name() == sizes[3 % len(sizes)], f"{label}: arrow key: {name()}")
        while name() != "PLO": g.keyboard.press("ArrowLeft")
        for _ in sizes[1:]: g.keyboard.press("ArrowLeft")
        p.need(name() == "PLO5", f"{label}: arrow keys back: {name()}")
        g.wait_for_timeout(500)
        p.need(p.sent and p.sent[-1]["type"] == "mark_game" and p.sent[-1]["game"] == "plo5" or label == "only", f"{label}: the server does not know what is pressed")
        g.keyboard.press("Enter")
        g.wait_for_timeout(200)
        p.need(p.sent[-1]["type"] == "choose_game" and p.sent[-1]["game"] == "plo5", f"{label}: Enter sends {p.sent[-1]}")
        if label == "all":  # every game from its toggles, with two boards for those that can and with a bomb
            for id in READY:
                ask(3 if game_of(id).takes(3) else 4)
                make(p, id)
                if id not in DOUBLE:
                    p.need(deal() == id, f"{id} sends {p.sent[-1]}")
                    continue
                toggle(p, "two")
                g.locator(".question").get_by_role("button", name="Bomb 200").click()
                if id in ("plo6", "drawmaha49"): p.fits(".choose", 4, f"cards-double-{id}")
                p.need(deal() == id and p.sent[-1].get("double") is True and p.sent[-1].get("bomb") is True, f"{id} with two boards sends {p.sent[-1]}")
                p.need(s.t.people and p.sim.t.hand and p.sim.t.hand.double and p.sim.t.hand.game == id or p.sim.t.doubling, f"{id}: the server deals no double board")
            s = ask()
            g.locator(".question .tile").first.click()
            bomb = lambda: g.locator(".question").get_by_role("button", name="Bomb 200").get_attribute("aria-pressed") == "true"
            g.keyboard.press("d"); g.keyboard.press("b")
            p.need(two() and bomb(), "keys D and B")
            g.keyboard.press("d"); g.keyboard.press("b")
            p.need(not two() and not bomb(), "keys D and B again")
            s = p.sim
        # Ahead of time. Every press counts at once.
        while s.t.hand: s.act("fold")
        s.t.command(s.ids[0], {"type": "pick_game"}, s.now)
        s.t.choosing = None
        p.version += 1000
        s.version = p.version
        p.still({**s.view(), "choosing": None})
        g.keyboard.press("n")
        g.wait_for_selector("dialog[open] .ahead")
        g.locator("dialog[open] .tile", has_text="PLO").first.click()
        g.wait_for_timeout(250)
        p.fits("dialog[open]", 4, f"ahead-{label}")
        toggle(p, "omaha4", "dialog[open]")
        g.wait_for_timeout(600)
        picked = lambda: s.t.people[s.ids[0]].pick
        p.need(picked()["game"] == "plo", f"{label}: picked ahead {picked()}")
        if label == "all":
            for id in ("plo", "drawmaha49", "drawmabacc", "sobacc", "auctionplo", "tesseract"):
                make(p, id, "dialog[open]")
                if id in DOUBLE: toggle(p, "two", "dialog[open]")
                g.wait_for_timeout(600)
                p.need(picked()["game"] == id and picked()["double"] == (id in DOUBLE), f"ahead {id}: {picked()}")
            p.fits("dialog[open]", 4, "ahead-double")
        bad += p.end()
    # The host's list: a line in the settings opens it, and every switch counts at once.
    p = Page(pw, size, out, mobile)
    g = p.g
    s = p.sim = Sim(3)
    p.still(s.view())
    p.setting("Games tonight")
    g.wait_for_timeout(300)
    row, omaha = g.locator("#view-games [aria-label='Cards in Omaha']"), g.locator("#view-games [data-k=s-plo]")
    six, press = row.get_by_role("button", name="6"), lambda x: (x.click(), g.wait_for_timeout(250))
    on = lambda: s.t.docket_view()
    p.need(not row.count(), "numbers without Omaha")
    press(omaha)
    p.need(row.count() and on() == ["nlhe", "plo"], f"Omaha does not start with one number: {on()}")
    press(six)
    omaha.scroll_into_view_if_needed()
    p.shot("host-games")
    press(omaha)
    p.need(not row.count() and on() == ["nlhe"], f"Omaha off keeps the numbers: {on()}")
    press(omaha)
    p.need(on() == ["nlhe", "plo", "plo6"], f"a second press brings back {on()}")
    press(row.get_by_role("button", name="4"))
    press(six)
    p.need(on() == ["nlhe"] and omaha.get_attribute("aria-checked") == "false", "without a number Omaha stays on")
    press(g.locator("#view-games [data-k=s-nlhe]"))
    p.need("One game has to stay on." in g.locator("body").inner_text() and g.locator("#view-games [data-k=s-nlhe]").get_attribute("aria-checked") == "true", "the last game can be switched off")
    bad += p.end()
    return bad


def chance(pw, size, out):
    """A random game: with everything on offer the question still fits, and the names stop at the game that is dealt."""
    bad, mobile = [], int(size.split("x")[0]) < 1000
    for calm in (False, True):
        for late in (False, True):  # late: drawn with the deal, so the names run while the cards come
            p = Page(pw, size, out, mobile)
            g = p.g
            if calm: g.emulate_media(reduced_motion="reduce"); g.reload(); g.wait_for_function("()=>!document.querySelector('#room').hidden"); g.wait_for_timeout(300)
            label = f"{'calm' if calm else 'runs'}-{'with-the-deal' if late else 'before-the-deal'}"
            s = p.sim = Sim(3, sides={"games": list(READY), "choice": "hand", "bomb": 10, "double": True, "house": True})
            t = s.t
            while not t.history or t.choosing["person"] != s.ids[0]:  # until it is your button, just after a hand
                t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
                s.now = max(s.now, t._deal_at())
                t.tick(s.now)
                while t.hand: s.act("fold")
            if late: s.now += 7
            p.still(s.view())
            g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
            button, names = g.locator(".question .random"), g.evaluate("ids=>import('/static/families.js').then(m=>m.entries(ids).map(e=>e.name))", list(READY))  # what runs by
            g.keyboard.press("r") if calm else button.click()
            p.need(g.locator(".question [aria-pressed=true]:not(.mix-tabs *)").evaluate_all("L=>L.map(b=>b.firstChild.textContent)") == ["Random"], f"{label}: not only Random is on")
            p.need(g.locator(".question").get_by_role("button", name="Double board").is_enabled(), f"{label}: no two boards")
            if not calm and not late:
                p.fits(".choose", 4, "random-question")
                height = g.evaluate("document.querySelector('.question').offsetHeight")
                g.evaluate("document.querySelector('.question .random').hidden=true")
                p.need(g.evaluate("document.querySelector('.question').offsetHeight") >= height - 4, f"{label}: the question is higher for it")
                g.evaluate("document.querySelector('.question .random').hidden=false")
                g.keyboard.press("j"); p.fits(".choose", 4, "random-off-for-the-bank"); g.keyboard.press("r")
            g.evaluate("""()=>{window.said=[];const m=document.querySelector('.msg span'),f=()=>{const x=[performance.now(),m.textContent,document.querySelector('#game').textContent,getComputedStyle(document.querySelector('.mark')).opacity,m.getBoundingClientRect().height];if(m.textContent!==said.at(-1)?.[1])said.push(x)};new MutationObserver(f).observe(m,{childList:true,characterData:true,subtree:true})}""")
            g.locator(".question .deal").click()
            g.wait_for_timeout(200)
            p.need(p.sent[-1]["type"] == "choose_game" and p.sent[-1]["game"] == "random" and (late or t.people[s.ids[0]].pick["game"] == "random"), f"{label}: Deal sends {p.sent[-1]}")
            p.need("Next: Random" in g.locator("#game").inner_text(), f"{label}: the top says {g.locator('#game').inner_text()}")
            def step(at):
                p.catch_up(); s.now = max(s.now, at); t.tick(s.now); p.push()
            now = late or t._draw_at() == t._deal_at()  # after a small pot the wait is short, and the draw is the deal itself
            step(t._draw_at())
            p.need(bool(t.hand) == now, f"{label}: dealt {bool(t.hand)}")
            for i in range(4):
                g.wait_for_timeout(180)
                g.screenshot(path=f"{out}/{size}-{label}-{i}.png")
            if not now: g.wait_for_timeout(300); step(t._deal_at())
            g.wait_for_timeout(700)
            g.screenshot(path=f"{out}/{size}-{label}-dealt.png")
            words, game = g.evaluate("said"), t.hand.game
            runs = [w for w in words if w[1] in (*names, "Omaha") or w[1].startswith("Random game: ")]
            p.need(runs and runs[-1][1] == f"Random game: {GAMES[game]['name']}" or runs and len(GAMES[game]["name"]) > 20 and runs[-1][1].startswith("Random game: "), f"{label}: it stops at {runs[-1:]}, dealt is {game}")
            p.need(len(runs) == 1 if calm else len(runs) == 10, f"{label}: {len(runs)} names")
            if not calm: p.need(.7 < (runs[-1][0] - runs[0][0]) / 1000 < 1.4, f"{label}: it took {(runs[-1][0] - runs[0][0]) / 1000:.2f} s")
            if not calm: p.need(all("Random" in w[2] for w in runs[1:-1]), f"{label}: the top names it early: {runs[1][2]}")
            if late and not calm: p.need(all(w[3] == "0" for w in runs[1:-1]), f"{label}: the felt names it early")
            if not calm and not late:  # ahead of time
                while t.hand: s.act("fold")
                p.version = s.version = s.version + 1000
                p.still(s.view())
                g.keyboard.press("n")
                g.wait_for_selector("dialog[open] .ahead")
                p.need(g.locator("dialog[open] .ahead button").evaluate_all("L=>L.slice(0,2).map(b=>b.textContent)") == ["Ask me", "Random"], "Random does not come right after Ask me")
                g.locator("dialog[open]").get_by_role("button", name="Random", exact=True).click()
                g.locator("dialog[open]").get_by_role("button", name="Double board", exact=True).click()
                g.locator("dialog[open] .check").click()
                g.wait_for_timeout(300)
                p.need(t.people[s.ids[0]].pick == {"game": "random", "bomb": False, "double": True, "always": True}, f"ahead: {t.people[s.ids[0]].pick}")
                p.g.locator("dialog[open] .check input").last.click(); p.g.wait_for_timeout(400)
                p.need(t.people[s.ids[0]].pick is None, f"off is not off: {t.people[s.ids[0]].pick}"); p.g.locator("dialog[open]").get_by_role("button", name="Random", exact=True).first.click(); p.g.wait_for_timeout(300); p.g.locator("dialog[open] .check input").last.click(); p.g.wait_for_timeout(300)
                p.fits("dialog[open]", 4, "random-ahead")
                g.locator("dialog[open]").get_by_role("button", name="Ask me").click()
                g.wait_for_timeout(300)
                p.need(t.people[s.ids[0]].pick is None and g.locator("dialog[open] [aria-pressed=true]:not(.mix-tabs *):visible").all_inner_texts() == ["Ask me"], "Ask me does not take it back")
                p.fits("dialog[open]", 4, "random-ahead-ask")
            bad += p.end()
    return bad


def ahead(pw, size, out):
    """Your pick ahead is the next deal: only you are told, Change opens the menu on what you had, and without a press it is dealt."""
    bad, mobile = [], int(size.split("x")[0]) < 1000
    for press in (True, False):
        p = Page(pw, size, out, mobile)
        g = p.g
        s = p.sim = Sim(3, sides={"games": list(READY), "choice": "hand", "bomb": 10, "bomb_dice": "both", "double": True})
        t, me = s.t, s.ids[0]
        while t._next_button(t._ready()).id != me or t.choosing:  # until yours is the next button, in the middle of a hand
            t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
            s.now = max(s.now, t._deal_at()); t.tick(s.now)
            if t._next_button(t._ready()).id == me: break
            while t.hand: s.act("fold")
        t.command(me, {"type": "pick_game", "game": "crayfish", "always": True}, s.now)
        p.still(s.view())
        p.need(not g.locator("#n-pick").count(), "it is told in the middle of a hand")
        while t.hand: s.act("fold")
        p.still(s.view())
        g.wait_for_selector("#n-pick", timeout=8000)
        words = g.locator("#n-pick").inner_text().split("\n")
        p.need(words[0] == "Crayfish is next, your pick." and words[-1] == "Change", f"the words are {words}")
        p.need(not g.locator(".question:visible").count(), "the menu is open without a press")
        p.fits("#n-pick", 3, "ahead-told")
        if press:
            g.wait_for_timeout(200)
            g.locator("#n-pick button").click()
            g.wait_for_selector(".question:not([hidden]) .deal", timeout=1500)
            p.need(p.sent[-1]["type"] == "pick_game" and not p.sent[-1].get("game") and t.choosing and t.choosing["person"] == me, f"Change sends {p.sent[-1]}")
            p.need(g.locator(".question .tile[aria-pressed=true] b").all_inner_texts() == ["Crayfish"] and g.locator(".question .check input").first.is_checked(), "the menu does not start from what was picked")
            p.fits(".choose", 3, "ahead-menu")
            bomb = g.locator(".question .bombs button").first
            bomb.click(); bomb.click()
            p.need("Dice bomb: Hold'em, the dice give the cards" in g.locator(".question").inner_text(), "it does not say that a dice bomb is Hold'em")
            p.fits(".choose", 3, "ahead-dice")
            g.locator(".question .deal").click()
            g.wait_for_timeout(300)
            p.need(t.bombing == "dice" and not g.locator("#n-pick").count(), "it is not dealt as picked")
        else:
            s.now = max(s.now, t._deal_at()); t.tick(s.now)
            p.still(s.view())
            p.need(t.hand and t.hand.game == "crayfish" and not g.locator("#n-pick").count(), "without a press it is not dealt")
        bad += p.end()
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="/tmp")
    a.add_argument("--only")
    a.add_argument("--size")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    wrong = []
    with sync_playwright() as pw:
        for check in (bankroll, cards, chance, ahead):
            for w, h in FIVE:
                if a.only in (None, check.__name__) and a.size in (None, f"{w}x{h}"):
                    found = check(pw, f"{w}x{h}", a.out)
                    wrong += found
                    print("FAIL" if found else "ok  ", check.__name__, f"{w}x{h}", *found, sep="\n       " if found else " ", flush=True)
    print(len(wrong), "problems")
    sys.exit(bool(wrong))
