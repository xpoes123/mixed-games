"""Your limit and the credit line, and the number of cards where a game is picked, on the real page. And a random game: the choice, and the names that run by.
  ~/code/games/games/venv/bin/python tools/check_picks.py [--out DIR] [--only bankroll|cards|chance] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_table  # noqa: E402
from check_table import OUTSIDE, Browser, Sim  # noqa: E402
from poker.games import DOUBLE, FAMILY, GAMES, READY  # noqa: E402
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
        p.need("You set no limit" in mine().inner_text(), "the line says " + mine().inner_text())
        p.fits("#panel", 4, "ledger-none" + k)
        edit = lambda v: (mine().get_by_role("button").click(), g.fill("dialog[open] input", v), g.click("dialog[open] .btn.white"), g.wait_for_timeout(250))
        edit("999")
        p.need("already bought in 1,000" in g.locator("dialog[open] .error").inner_text() and not p.sent, "less than was bought in is not refused")
        g.fill("dialog[open] input", "3000.50" if cents else "3000")
        p.fits("dialog[open]", 3, "edit" + k)
        g.click("dialog[open] .btn.white")
        g.wait_for_timeout(300)
        want = 300050 if cents else 3000
        p.need(p.sent[-1].get("limit") == want and t.raises[me]["limit"] == want and t.people[me].limit == want, f"asking sends {p.sent[-1:]}")
        p.need("The host is asked" in g.locator("#toast").inner_text(), "after asking it says " + g.locator("#toast").inner_text())
        p.fits("#panel", 4, "asked" + k)
        t.command(boss, {"type": "bankroll_answer", "person": me, "ok": True, "limit": want}, s.now)
        p.push()
        g.wait_for_timeout(200)
        p.need(mine().inner_text().startswith("Your limit 3,000" + ".50" * cents) and "without asking" in mine().inner_text(), "after the yes: " + mine().inner_text())
        p.shot("ledger-set" + k)
        edit("2000")
        p.need(t.people[me].limit == 2000 * unit and "2,000" in mine().inner_text(), "less does not count at once")
        edit("9000")
        g.get_by_role("button", name="Take it back").click()
        g.wait_for_timeout(250)
        p.need(not t.raises and t.people[me].limit == 9000 * unit, "it cannot be taken back")
        edit("")
        p.need(t.people[me].limit is None and "no limit" in mine().inner_text(), "it cannot be taken away")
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
        t.command(leo, {"type": "bankroll", "limit": 5000 * unit}, s.now)
        p.push()
        g.wait_for_timeout(500)
        p.need(g.evaluate("window.__heard") > was, "the host hears nothing")
        words = g.locator("#notices").inner_text()
        p.need("asks for a credit line of 5,000" in words, "the notice says " + words)
        p.fits("#notices", 2, "host-notice" + k)
        g.keyboard.press("l")
        g.wait_for_timeout(400)
        p.need("You set no limit" in g.locator("tr.mine").inner_text(), "the host cannot set a limit")
        p.fits("#panel", 4, "host-ledger" + k)
        g.locator("#view-ledger .card").get_by_role("button", name="Approve").click()
        g.wait_for_timeout(300)
        p.need(t.people[leo].limit == 5000 * unit and not t.raises and t.people[leo].stack <= 1000 * unit, "the yes does not count")
        t.command(leo, {"type": "bankroll", "limit": 6000 * unit}, s.now)
        p.push()
        g.keyboard.press("Escape")
        g.wait_for_timeout(700)
        g.keyboard.press("Shift+D")
        g.wait_for_timeout(300)
        p.need(not t.raises and t.credits[leo] == 5000 * unit, "the key for no does nothing")
        bad += p.end()
    return bad


SOHE = {"sohe": "Omaha", "sobacc": "Omahabac", "sojack": "Omahajack", "sodraw": "Drawmaha", "sodrawbacc": "Drawmabacc"}  # one entry, and then these words
AUCTION = {"auction": "Hold'em", "auctionplo": "Omaha"}  # and here


def cards(pw, size, out):
    bad, mobile = [], int(size.split("x")[0]) < 1000
    for label, games in (("all", list(READY)), ("few", ["nlhe", "plo", "plo5"]), ("one", ["nlhe", "plo6"]), ("only", ["plo", "plo5", "plo6"])):
        p = Page(pw, size, out, mobile)
        g = p.g
        def ask():
            s = p.sim = Sim(3, now=p.last[1] / 1000 + 100 if p.last[1] else 1_000_000.0, sides={"games": games, "choice": "hand", "bomb": 10, "double": label == "all"})
            p.version = getattr(p, "version", 0) + 1000
            s.version = p.version
            p.still(s.view())
            g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
            return s
        named = lambda: g.locator(".question [aria-label=Mode] button").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
        numbers = lambda: g.locator(".question .cards:not([hidden]) button").evaluate_all("L=>L.map(b=>b.textContent)")
        on = lambda: g.locator(".question [aria-pressed=true]").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
        mode = lambda title: g.locator(f".question [aria-label=Mode] button[title='{title}']")
        deal = lambda: (g.click(".question .deal"), g.wait_for_timeout(200), p.sent[-1]["game"])[-1]
        s = ask()
        want = {"all": ["Hold'em", "Pineapple", "Omaha"], "few": ["Hold'em", "Omaha"], "one": ["Hold'em", "PLO6"], "only": ["Omaha"]}[label]
        p.need(named()[:len(want)] == want and len(named()) == len({FAMILY.get(x, x) for x in games}), f"{label}: the modes are {named()}")
        p.fits(".choose", 3, f"cards-{label}-start")
        if label == "one":
            p.need(not numbers(), "a menu with one number")
            mode("6-Card Pot Limit Omaha").click()
            p.need(deal() == "plo6" and not numbers(), "PLO6 alone")
            bad += p.end()
            continue
        if label != "only": mode("Pot Limit Omaha").click()
        p.need(numbers() == ["4", "5", "6"][:sum(x.startswith("plo") for x in games)] and on()[:2] == ["Omaha", "4"], f"{label}: numbers {numbers()}, on {on()}")
        p.fits(".choose", 4, f"cards-{label}-omaha")
        g.locator(".question .cards").get_by_role("button", name="5").click()
        p.need(on()[:2] == ["Omaha", "5"] and deal() == "plo5", f"{label}: five cards are not five")
        s = ask()  # the last number is remembered: one press as before there was a menu
        if label != "only":
            mode("Pot Limit Omaha").click()
            p.need(on()[:2] == ["Omaha", "5"], f"{label}: the number is forgotten: {on()}")
            s = ask()
            key = str(want.index("Omaha") + 1)
            g.keyboard.press(key)
            p.need(on()[:2] == ["Omaha", "5"], f"{label}: key {key}: {on()}")
            g.keyboard.press(key)
            p.need(on()[1] == ("6" if label == "all" else "4"), f"{label}: key {key} again: {on()}")
        else:
            g.keyboard.press("ArrowRight")
        g.keyboard.press("ArrowRight")
        now = on()[1]
        g.keyboard.press("ArrowLeft")
        p.need(on()[1] != now, f"{label}: arrow keys")
        g.keyboard.press("Enter")
        g.wait_for_timeout(200)
        p.need(p.sent[-1]["type"] == "choose_game" and p.sent[-1]["game"].startswith("plo"), f"{label}: Enter sends {p.sent[-1]}")
        if label == "all":  # two boards, for every game that can and with a bomb: by tap and by key
            for id in READY:
                ask()
                e = next(x for x in g.locator(".question [aria-label=Mode] button").all() if x.get_attribute("title") == ("Pot Limit Omaha" if id.startswith("plo") else "Two hands at once: you split your cards" if id in SOHE else "Bid to pick your cards first" if id in AUCTION else GAMES[id]["name"]))
                e.click()
                if id.startswith("plo"): g.locator(".question .cards").get_by_role("button", name=id[3:] or "4").click()
                if id in AUCTION: g.locator(".question .cards").get_by_role("button", name=AUCTION[id], exact=True).click()
                if id in SOHE:
                    g.locator(".question .cards").get_by_role("button", name=SOHE[id], exact=True).click()
                    p.need(numbers() == list(SOHE.values()) and on()[:2] == ["SOHE", SOHE[id]], f"{id}: {numbers()}, on {on()}")
                    p.need(g.locator(".question .cards [aria-pressed=true]").get_attribute("title") == GAMES[id]["name"], f"{id}: another name on the button")
                    p.fits(".choose", 4, f"cards-with-{id}")
                two, bomb = g.locator(".question").get_by_role("button", name="Double board"), g.locator(".question").get_by_role("button", name="Bomb 200")
                p.need(two.is_enabled() == (id in DOUBLE), f"{id}: Double board is {'on' if two.is_enabled() else 'off'} offer")
                if id not in DOUBLE:
                    p.need(float(two.evaluate("b => getComputedStyle(b).opacity")) < .6, f"{id}: Double board looks as if it could be pressed")
                    p.need(deal() == id, f"{id} sends {p.sent[-1]}")
                    continue
                two.click()
                bomb.click()
                if id in ("plo6", "drawmaha49"): p.fits(".choose", 4, f"cards-double-{id}")
                p.need(deal() == id and p.sent[-1].get("double") is True and p.sent[-1].get("bomb") is True, f"{id} with two boards sends {p.sent[-1]}")
                p.need(s.t.people and p.sim.t.hand and p.sim.t.hand.double and p.sim.t.hand.game == id or p.sim.t.doubling, f"{id}: the server deals no double board")
            s = ask()
            g.keyboard.press("d"); g.keyboard.press("b")
            p.need({"Double board", "Bomb 200"} <= set(on()), f"keys D and B: {on()}")
            g.keyboard.press("d"); g.keyboard.press("b")
            p.need(not {"Double board", "Bomb 200"} & set(on()), f"keys D and B again: {on()}")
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
        g.locator("dialog[open]").get_by_role("button", name="Omaha", exact=True).click()
        g.wait_for_timeout(250)
        p.fits("dialog[open]", 4, f"ahead-{label}")
        g.locator("dialog[open] [aria-label='Number of cards']").get_by_role("button", name="4").click()
        g.wait_for_timeout(250)
        p.need(s.t.people[s.ids[0]].pick["game"] == "plo", f"{label}: picked ahead {s.t.people[s.ids[0]].pick}")
        if label == "all":
            for name, id in (("Omaha", "plo"), ("Drawmaha 49", "drawmaha49"), ("Drawmabacc", "drawmabacc")):
                g.locator("dialog[open]").get_by_role("button", name=name, exact=True).click()
                g.locator("dialog[open]").get_by_role("button", name="Double board").click()
                g.wait_for_timeout(250)
                pick = s.t.people[s.ids[0]].pick
                p.need(pick["game"] == id and pick["double"], f"ahead {id}: {pick}")
            p.fits("dialog[open]", 4, "ahead-double")
            g.locator("dialog[open]").get_by_role("button", name="SOHE", exact=True).click()
            for id, word in SOHE.items():
                g.locator("dialog[open] [aria-label=With]").get_by_role("button", name=word, exact=True).click()
                g.wait_for_timeout(250)
                p.need(s.t.people[s.ids[0]].pick["game"] == id, f"ahead {id}: {s.t.people[s.ids[0]].pick}")
            p.fits("dialog[open]", 4, "ahead-with")
            g.locator("dialog[open]").get_by_role("button", name="Tesseract", exact=True).click()
            g.wait_for_timeout(250)
            p.need(not s.t.people[s.ids[0]].pick["double"] and not g.locator("dialog[open]").get_by_role("button", name="Double board").is_visible(), "Tesseract with two boards")
        bad += p.end()
    # The host's list, in the settings.
    p = Page(pw, size, out, mobile)
    g = p.g
    s = p.sim = Sim(3)
    p.still(s.view())
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    g.get_by_role("tab", name="Host").click()
    box, row = g.locator("#set-host .picks").first.locator("label"), g.locator("#set-host .sizes[aria-label='Cards in Omaha']")
    omaha = box.filter(has=g.get_by_text("Omaha", exact=True))
    four, five, six = (row.locator("label").filter(has_text=n) for n in "456")
    p.need(not row.is_visible(), "numbers without Omaha")
    omaha.click()
    p.need(row.is_visible() and [x.locator("input").is_checked() for x in (four, five, six)] == [True, False, False], "Omaha does not start with one number")
    six.click()
    omaha.scroll_into_view_if_needed()
    p.shot("host-games")
    omaha.click()
    p.need(not row.is_visible(), "Omaha off keeps the numbers")
    omaha.click()
    four.click()
    g.locator("#set-host .btn.white").click()
    g.wait_for_timeout(300)
    p.need(p.sent[-1].get("games") == ["nlhe", "plo6"], f"saving sends {p.sent[-1].get('games')}")
    six.click()
    p.need(not row.is_visible() and not omaha.locator("input").is_checked(), "without a number Omaha stays on")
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
            button, names = g.locator(".question .random"), g.locator(".question [aria-label=Mode] button").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
            g.keyboard.press("r") if calm else button.click()
            p.need(g.locator(".question [aria-pressed=true]").evaluate_all("L=>L.map(b=>b.firstChild.textContent)") == ["Random", "No bomb"], f"{label}: not only Random is on")
            p.need(g.locator(".question").get_by_role("button", name="Double board").is_enabled() and not g.locator(".question .cards").is_visible(), f"{label}: two boards or numbers")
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
            runs = [w for w in words if w[1] in names or w[1].startswith("Random game: ")]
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
                p.fits("dialog[open]", 4, "random-ahead")
                g.locator("dialog[open] .bank").click()
                g.wait_for_timeout(300)
                p.need(t.people[s.ids[0]].pick is None and g.locator("dialog[open] [aria-pressed=true]:visible").all_inner_texts() == ["Ask me"], "the line about the bank games does not pick Ask me")
                p.fits("dialog[open]", 4, "random-ahead-ask")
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
        for check in (bankroll, cards, chance):
            for w, h in FIVE:
                if a.only in (None, check.__name__) and a.size in (None, f"{w}x{h}"):
                    found = check(pw, f"{w}x{h}", a.out)
                    wrong += found
                    print("FAIL" if found else "ok  ", check.__name__, f"{w}x{h}", *found, sep="\n       " if found else " ", flush=True)
    print(len(wrong), "problems")
    sys.exit(bool(wrong))
