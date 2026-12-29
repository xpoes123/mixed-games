"""The settings: how the next game is picked (in order, random, dealer's choice) and random games at the table, what the host, a co-host and a player find there, and who hears of phones at the table.
  ~/code/games/games/venv/bin/python tools/check_settings.py [--out DIR] [--only random|new|roles|phones] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_picks import FIVE, Page  # noqa: E402
from check_table import Sim  # noqa: E402
from poker.games import READY  # noqa: E402
from poker.presets import PRESETS  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FORM = "#set-form"
ONLY = lambda m: {k: v for k, v in m.items() if k not in ("id", "key", "type")}  # what a page sent
CUT = """(root)=>[...document.querySelectorAll(root+' :is(.seg span,.sections button,.preset,legend,.btn,.set b,.set>span,.pagehead *,.goback)')].filter(e=>e.checkVisibility()&&(e.scrollWidth>e.clientWidth+1||e.closest('.view')?.scrollWidth>e.closest('.view')?.clientWidth+1)).map(e=>e.textContent)"""


def gameshort(t):
    """The name of the game as the felt has it, as far as it is the same on every screen."""
    return {"nlhe": "HOLD'EM", "sohe": "SOHE", "sobacc": "SOHE OMAHABAC", "sojack": "SOHE OMAHAJACK", "sodraw": "SOHE DRAWMAHA", "sodrawbacc": "SOHE DRAWMABACC", "tictac": "TIC TAC", "pass49": "PASS 49", "auctionplo": "AUCTION PLO", "tictacbacc": "TIC TAC BACC", "plo": "PLO", "plo5": "PLO", "plo6": "PLO", "drawmaha49": "49", "pass49": "49", "auctionplo": "AUCTION", "auctionbacc": "AUCTION"}.get(g := t.games[t.game_index], g.upper())


def random_games(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(3, sides={"games": list(READY), "choice": "hand", "bomb": 5, "double": True, "rotate_every": 4})
    t, me = s.t, s.ids[0]
    p.still(s.view())
    top, how = (lambda: g.locator("#game").inner_text()), (lambda name: g.locator(FORM).get_by_text(name, exact=True))
    g.wait_for_timeout(500)
    p.need(g.locator(".question").is_visible(), "dealer's choice does not ask")
    p.setting("Who picks")
    form = g.locator(FORM)
    every, bomb = g.get_by_label("Hands before the game changes"), form.get_by_label("Bomb pots")
    how("Random").scroll_into_view_if_needed()
    p.shot("dealer")
    p.need(how("Once around").is_visible() and not every.is_visible(), "dealer's choice shows other fields")
    how("Random").click()
    drawn = form.get_by_label("What is drawn")
    p.need(every.input_value() == "1" and drawn.input_value() == "game" and not bomb.is_visible() and every.is_visible() and not how("Once around").is_visible(), "random does not start with one hand and only the game")
    p.need("Nobody picks. For every hand" in form.inner_text(), "no word about random")
    likes, alike = "Mostly what you play, now and then something else.", form.get_by_label("All games equally often")
    p.need(likes in form.inner_text() and not alike.is_checked(), "random does not say what comes most")
    alike.check()
    p.need(likes not in form.inner_text(), "all equally often, and it still says mostly what you play")
    how("Random").scroll_into_view_if_needed()
    p.shot("random")
    for kind, words in (("bombs", "Always as a bomb pot."), ("double_bombs", "with two boards, so only"), ("all", "1 time in 5")):
        drawn.select_option(kind)
        p.need(words in form.inner_text() and bomb.is_visible() and bomb.input_value() == "5", f"{kind}: no words, or no size for the bombs")
        p.need(not (cut := g.evaluate(CUT, "#panel")), f"{kind}: cut off: {cut}")
    how("Random").scroll_into_view_if_needed()
    p.shot("random-full")
    how("Dealer's choice").click()
    p.need(bomb.input_value() == "5" and how("Once around").is_visible(), "the bombs do not come back")
    how("In order").click()
    p.need(every.input_value() == "4" and not bomb.is_visible(), "in order does not have its own number")
    how("Random").click()
    # Two boards with no game that can have them: said here, and nothing is sent.
    drawn.select_option("double_bombs")
    p.save()
    p.need({"house": False, **ONLY(p.sent[-1])} == {"choice": "random", "draw": "double_bombs", "even": True, "rotate_every": 1, "house": False}, f"saving sends {p.sent[-1:]}")
    p.need(t.choice == "random" and not t.choosing and t.bomb == 5, "random does not start")
    p.need("Random, every hand" in g.locator("#set-host").inner_text(), "the line does not show it after saving")
    # Without a game for two boards the setting says so, and nothing is sent.
    on = list(t.games)
    def host(**f): t.command(t.host, {"type": "settings", **f}, s.now); p.push(); g.wait_for_timeout(150)
    host(choice="off", games=["sodraw", "sodrawbacc"])
    p.setting("Who picks")
    how("Random").click()
    drawn.select_option("double_bombs")
    p.sent.clear()
    form.locator(".btn.white").click()
    g.wait_for_timeout(300)
    p.need("None of these games can have two boards" in form.inner_text() and not p.sent, "two boards without a game for them: not said, or sent")
    p.shot("random-no-double")
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"cut off: {cut}")
    host(choice="random", draw="double_bombs", rotate_every=1, bomb=5, games=on)
    g.keyboard.press("s")
    g.wait_for_timeout(300)
    # At the table.
    p.need(not g.locator(".question").is_visible(), "somebody is still asked")
    p.need(top().split("\n")[0].startswith("Random"), "before the first draw the top says " + top())
    g.keyboard.press("n")
    g.wait_for_timeout(200)
    p.need("Your game" not in g.locator("dialog[open]").inner_text(), "a game can still be picked")  # the rules, as wherever nobody picks
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    for i in range(3):
        while t.hand: s.act("fold") if t.hand.legal()["fold"] else s.passive()
        p.push()
        g.wait_for_timeout(2500)  # the end of the hand is shown first, as the server leaves time for
        if i: p.need("Random next hand" in top(), f"after a hand the top says {top()}")
        if i == 1: p.shot("table-over")
        s.now = max(s.now, t._draw_at())  # after a hand with a short wait that is the deal itself
        t.tick(s.now)
        p.push()
        said = next(x["text"] for x in reversed(t.log) if x["text"].startswith("Random game: "))
        g.wait_for_timeout(300)
        if i == 1: p.shot("table-runs")
        g.wait_for_timeout(750)
        if i:
            p.need(said.endswith(", double board, bomb pot"), f"drawn was {said}")
            p.need(gameshort(t) in g.locator("body").inner_text().upper(), f"the felt does not say {said}")
            if i == 1: p.shot("table-drawn")
            p.need("two boards, bomb" in g.locator("body").inner_text().lower(), f"the felt does not say two boards, bomb after {said}")
        if not t.hand:  # the very first one is due at once
            s.now = max(s.now, t._deal_at())
            t.tick(s.now)
        p.push()
        g.wait_for_timeout(1800)
        p.need(not top().startswith("Random"), f"in the hand the top says {top()}")
    p.shot("table-hand")
    p.need("Pick your game" not in g.locator("body").inner_text(), "somewhere it says Pick your game")
    p.need(all(m["type"] in ("settings", "ping") for m in p.sent), f"sent {p.sent}")
    return p.end()


def new_table(pw, size, out):
    p = Page.__new__(Page)
    p.size, p.out, p.bad = size, out, []
    w, h = map(int, size.split("x"))
    p.b = pw.chromium.launch()
    p.errs, posted = [], []
    ctx = p.b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, is_mobile=w < 1000, has_touch=w < 1000)
    g = p.g = ctx.new_page()
    g.on("pageerror", lambda e: p.errs.append(str(e)))
    p.status, p.more = "none", {}
    ctx.route("**/*", p._file)
    ctx.route("**/api/tables", lambda r: (posted.append(r.request.post_data_json), r.fulfill(json={"code": "x" * 16})))
    g.goto("http://table.test/")
    g.wait_for_selector("#create [name=kind]:checked", state="attached")
    p.need(g.locator("#create [name=kind]:checked").input_value() == "home" and not g.locator("#create .games").is_visible(), "a new table does not start as Home game")
    p.shot("new-kinds")
    for v in ("simple", "all"):
        g.locator(f"#create label:has([name=kind][value={v}])").click()
        p.need(PRESETS[v]["says"] in g.locator("#create .kinds").inner_text(), f"{v}: no line that says what it is")
    g.locator("#create .advanced > summary").click()
    name = lambda x: g.locator("#create").get_by_text(x, exact=True)
    p.need(not g.get_by_label("Hands before the game changes").count(), "a field too many")
    for x in ("PLO", "Omaha", "SOHE"):
        if name(x).count(): name(x).first.click()
    name("Random").click()
    name("Random").scroll_into_view_if_needed()
    p.need("Nobody picks. For every hand" in g.locator("#create").inner_text(), "no word about random")
    p.need(not (cut := g.evaluate(CUT, "#create")), f"cut off: {cut}")
    p.shot("new")
    for k, v in (("title", "Friday"), ("name", "Maya"), ("pin", "135790")):
        g.locator(f"#create [name={k}]").fill(v)
    g.locator("#create button:not([type=button])").last.click()
    g.wait_for_timeout(400)
    want = {"choice": "random", "draw": "game", "even": False, "rotate_every": 1, "house": False, "straddle": True, "flips": True}
    p.need(posted and {k: posted[0].get(k) for k in want} == want and len(posted[0]["games"]) > 1, f"the new table is {posted}")
    late = []  # the list of presets comes late: what was set by hand by then stays
    ctx.route("**/api/presets", lambda r: late.append(r))
    g.goto("http://table.test/")
    name("Omaha").first.click()
    name("Random").click()
    for _ in range(50):
        if late: break
        g.wait_for_timeout(50)
    p._file(late[0])
    g.wait_for_selector("#create [name=kind]", state="attached")
    p.need(name("Random").locator("xpath=ancestor::label").locator("input").is_checked() and not g.locator("#create [name=kind]:checked").count(), "a late list of presets throws away what was set")
    p.errs = [e for e in p.errs if "WebSocket" not in e]
    return p.end()


def kinds(p, view):
    """Simple, Home game, Everything: the first thing the host sees, done in two presses, and it says what it changes."""
    g, t = p.g, p.sim.t
    row, on = g.locator("#set-host .preset"), lambda: g.locator("#set-host .preset[aria-checked=true]").all_inner_texts()
    head = lambda: g.locator("#set-host h3").first.inner_text()
    p.need(row.count() == 3 and not on() and "Custom" in head() and not g.locator("#set-host .advanced").evaluate("e=>e.open"), f"at first {row.count()} kinds, {on()}, {head()!r}")
    was = t._settings()
    view("kinds-custom")
    for name, id in (("Home game", "home"), ("Everything", "all"), ("Simple", "simple")):
        before, n = t._settings(), len(p.sent)
        row.filter(has_text=PRESETS[id]["name"]).click()
        d = g.locator("dialog[open]")
        p.need(len(p.sent) == n and d.locator(".changes div").count() > 0, f"{name}: no word about what changes")
        p.need(not (cut := g.evaluate(CUT, "dialog[open]")), f"{name}: cut off: {cut}")
        p.shot(f"kinds-ask-{id}")
        d.get_by_role("button", name=f"Use {name}").click()
        g.wait_for_timeout(300)
        now, want = {**t._settings(), **t.new_settings}, PRESETS[id]["settings"]
        p.need(len(p.sent) == n + 1 and set(ONLY(p.sent[-1])) <= set(want) and on() == [name] and "Custom" not in head(), f"{name}: sends {p.sent[n:]}, then {on()}, {head()!r}")
        p.need(all(now[k] == want[k] or k == "bomb" for k in want) and all(now[k] == before[k] for k in before if k not in want), f"{name}: the table has {now}")
    view("kinds-simple")
    t.command(t.host, {"type": "settings", "games": ["plo", "plo5"]}, p.sim.now)  # another list of games with the same extras
    p.push()
    g.wait_for_timeout(200)
    p.need(on() == ["Simple"] and "Custom" not in head(), f"two other games, and it reads {on()} {head()!r}")
    row.filter(has_text=PRESETS["simple"]["name"]).click()
    p.need(g.locator("dialog[open] dt").all_inner_texts() == ["Games tonight"], "no way back to its own games")
    g.locator("dialog[open]").get_by_role("button", name="Use Simple").click()
    g.wait_for_timeout(300)
    n = len(p.sent)
    row.filter(has_text=PRESETS["simple"]["name"]).click()
    p.need(len(p.sent) == n and not g.locator("dialog[open]").count(), "the one it is asks or sends again")
    p.setting()
    p.switch("Straddles").click()
    g.wait_for_timeout(200)
    p.need(not on() and "Custom" in head(), "one switch, and it is still called Simple")
    row.first.click()
    p.need(g.locator("dialog[open] .changes div").all_inner_texts() == ["Straddles\nOn Off"], f"the way back: {g.locator('dialog[open] .changes div').all_inner_texts()}")
    g.keyboard.press("Escape")
    t.command(t.host, {"type": "settings", "games": list(READY), "choice": "hand", "house": True, "bomb": 5, "double": True, "straddle": True, "flips": True, "run_twice": was["run_twice"], "roll": was["roll"]}, p.sim.now)
    p.push()
    g.wait_for_timeout(200)


def roles(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(4, sides={"games": list(READY), "choice": "hand", "house": True, "bomb": 5, "double": True, "rotate_every": 1, "straddle": True})
    t, me, other = s.t, s.ids[0], s.ids[1]
    p.still(s.view())
    tabs = lambda: [x for x in g.locator("#panel .sections button:visible").all_inner_texts()]
    seen = lambda name: g.locator("#view-settings").get_by_role("button", name=name, exact=True).is_visible()
    text = lambda: g.locator("#view-settings").inner_text()
    tab = lambda name: (g.locator("#panel .sections").get_by_role("tab", name=name).click(), g.wait_for_timeout(150))
    lines = lambda: g.locator("#view-settings .set:not(.preset):visible > b").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
    value = lambda name: g.locator("#set-host button.go", has_text=name).first.inner_text().split("\n")

    def view(name):
        p.need(len(text()) > 40, f"{name}: a blank panel")
        p.need(not (cut := g.evaluate(CUT, "#panel")), f"{name}: cut off: {cut}")
        low = g.evaluate("[...document.querySelectorAll('#view-settings :is(button,.set)')].filter(e=>e.checkVisibility()&&e.getBoundingClientRect().height<38).map(e=>e.textContent)")
        p.need(not low, f"{name}: too small to hit: {low}")
        g.locator("#view-settings").evaluate("e=>{e.scrollTop=0}")
        p.shot(name)

    def role(host, cohost=None):
        t.host, t.cohost = host, cohost
        p.push()
        g.wait_for_timeout(200)
    tells = ["Notice when it is your turn"] if g.evaluate("typeof Notification==='function'&&!/Android/.test(navigator.userAgent)&&Notification.permission!=='denied'") else []
    MINE = ["Your next game", "Straddle when I can", "Top up by itself", "Sit out from the next hand", "Appearance", "Amounts in big blinds", "Bet buttons", "When all in, show", *(["Buttons for the left hand"] if p.w < 900 else []), "Messages and emotes at the seats", "Things people throw",
            *(["Keys"] if p.w >= 900 else []), "Sound", "Volume", "Emote sounds", "Your picture", *tells, "Move to another device", "Change your PIN", "What\u2019s new", "Leave table", "Share how I use the page"]
    HOST = ["Games tonight", "Blinds", "Extras", "Buy-in", "Credit line", "Rake", "Build a game", "Who picks", "Bomb pots", "Dice bombs", "Double board", "Straddles", "Blackjack and baccarat", "Bank again for the same player", "The bank may allow side bets", "Open-face Chinese", "Challenges to open-face beside the game", "Craps beside the game", "Run it twice", "Peel cards", "Roll for the last call",
            "Show cards to who has folded", "Pay to see cards", "Table name", "Timers", "Lock the table", "Let people watch", "Emotes, pictures, throwing things"]
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    kinds(p, view)
    p.setting()
    p.need(tabs() == ["You", "Host"] and lines() == HOST and seen("Pause after this hand") and seen("Last round"), f"the host has {tabs()} {lines()}")
    view("host")
    for i, name in enumerate(("Buy-in and chips", "The deal", "Table and people")):
        g.locator("#set-host h3").get_by_text(name, exact=True).evaluate("e=>e.scrollIntoView({block:'start'})")
        p.shot(f"host-{i + 1}")
    tab("You")  # I am being asked for the game right now, so there is no next one to pick
    p.need(lines() == MINE[1:] and not seen("Pause after this hand"), f"You of the host is {lines()}")
    view("host-you")
    # Each page: opens at its line, sends only what was changed on it, and what another page of the host's set meanwhile stays.
    while not t.hand:  # dealt, so that a change has to wait
        t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
        s.now = max(s.now, t._deal_at())
        t.tick(s.now)
    p.push()
    def timers(f):
        """Any number of seconds, in the row of the menu. One that is too big says so and sends nothing."""
        f.get_by_label("Time to act").select_option(label="Other\u2026")
        p.need(f.get_by_label("Seconds to act").evaluate("e=>e===document.activeElement") and not f.get_by_label("Seconds to pick the game").is_visible(), "Other opens no field, or all of them")
        f.get_by_label("Time to pick the game").select_option(label="Other\u2026")
        f.get_by_label("Seconds to pick the game").fill("301")
        f.get_by_label("Seconds to act").fill("45")
        f.get_by_label("Time bank").select_option(label="Other\u2026")
        f.get_by_label("Seconds in the bank").fill("90")
        n = len(p.sent)
        p.save()
        p.need(len(p.sent) == n and "Seconds to pick the game: 10 to 300." in f.inner_text(), "a time that is too long is sent, or nothing is said")
        view("page-timers-other")
        f.get_by_label("Seconds to pick the game").fill("90")
        f.get_by_label("Time bank").select_option(label="None")

    for line, do, want, says in (
            ("Table name", lambda f: f.get_by_label("Table name").fill("Saturday"), {"title": "Saturday"}, "Saturday"),
            ("Timers", timers, {"act_seconds": 45, "pick_seconds": 90, "bank_seconds": 0}, "45 s, no bank, pick 90 s"),
            ("Credit line", lambda f: f.get_by_label("Credit line").fill("5000"), {"credit": 5000}, "5,000"),
            ("Extras", lambda f: (f.locator(".extra", has_text="Bounty card").locator(".switch").click(), f.locator(".extra", has_text="Bounty card").locator(".field input").fill("50")), {"bounty_card": 50}, None),
            ("Bomb pots", lambda f: f.get_by_label("Bomb pots").first.select_option(label="200 each"), {"bomb": 10}, "200 each"),
            ("Blinds", lambda f: (f.get_by_label("Small blind").fill("25"), f.get_by_label("Big blind").fill("50")), {"stakes": {**t.stakes, "small_blind": 25, "big_blind": 50}}, "25/50"),
            ("Rake", lambda f: f.locator("select:visible").first.select_option(label="5%"), {"rake": 5}, "5%")):
        p.setting(line)
        form = g.locator(FORM)
        p.need(form.locator(".btn.white").is_disabled(), f"{line}: Save without a change")
        do(form)
        t.command(me, {"type": "settings", "hot_streak": 10 + len(p.sent)}, s.now)  # another page of the host's, in the middle of it
        p.push()
        g.wait_for_timeout(150)
        view("page-" + line.split()[0].lower())
        p.save()
        p.need(ONLY(p.sent[-1]) == want, f"{line}: saving sends {ONLY(p.sent[-1])}")
        got = value(line)
        p.need((says is None or got[-1] == says) and "Starts with the next hand" in got, f"{line}: afterwards it says {got}")
    p.need(t.hand and t.title == "Friday" and {"title", "act_seconds", "pick_seconds", "bank_seconds", "credit", "bounty_card", "bomb", "stakes", "rake", "hot_streak"} == set(t.new_settings), f"waiting: {t.new_settings}")
    p.need("Starts with the next hand" not in value("Who picks"), "a bomb that waits marks Who picks too")
    view("host-waiting")
    # A switch counts at once, and can be taken back before the hand is over.
    for want in (False, True):
        p.switch("Straddles").click()
        g.wait_for_timeout(200)
        p.need(ONLY(p.sent[-1]) == {"straddle": want} and p.switch("Straddles").locator("input").is_checked() == want, f"the switch sends {p.sent[-1:]}")
    # Typed and not saved: closing the panel keeps it, Cancel does not.
    p.setting("Table name")
    form.get_by_label("Table name").fill("Sunday")
    g.keyboard.press("Escape")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    p.need(form.get_by_label("Table name").input_value() == "Sunday", "what was typed is gone")
    n = len(p.sent)
    g.locator("#view-settings .goback").click()
    p.need(value("Table name")[-1] == "Saturday" and len(p.sent) == n, "Cancel keeps or sends it")
    # The usual blinds go without Save.
    p.setting("Blinds")
    form.get_by_role("button", name="5/10").click()
    g.wait_for_timeout(250)
    p.need(ONLY(p.sent[-1])["stakes"]["big_blind"] == 10 and value("Blinds")[-1] == "5/10", f"5/10 sends {p.sent[-1:]}")
    # Nobody is sent away without a question.
    p.switch("Lock the table").click()
    g.wait_for_timeout(200)
    p.need(p.sent[-1]["type"] == "lock" and t.locked, "the lock does not lock")
    p.switch("Lock the table").click()
    g.wait_for_timeout(200)
    # Co-host: only what the server lets them do.
    role(other, me)
    p.need(tabs() == ["You", "Host"] and seen("Start a flip") and lines() == ["Asking for a seat", "Asking for chips"] and not seen("Pause after this hand") and "The host sets" in text(), f"the co-host's part is {lines()}")
    view("cohost")
    tab("You")
    p.need(lines() == MINE, f"You of the co-host is {lines()}")
    tab("Host")
    # A player: the part goes while it is open.
    role(other)
    p.need(not tabs() and lines() == MINE and not any(map(seen, ("Pause after this hand", "Start a flip"))), f"a player has {tabs()} {lines()}")
    p.need("The host sets" not in text(), "a player sees something of the host's")
    view("player")
    # Longest at the table while the host is away: may pause, and is no host.
    t.host_away_since = s.now - 1000
    t.online.discard(other)
    p.push()
    g.wait_for_timeout(200)
    p.need(not tabs() and seen("Pause after this hand"), "who stands in cannot pause")
    t.online.add(other)
    t.host_away_since = None
    # A page of the host's goes with the role.
    role(me)
    p.setting("Rake")
    role(other)
    p.need(not g.locator(FORM).is_visible() and lines() == MINE, "a page of the host's stays")
    # The look is still one key away, for a player and for the host, and the host's part comes back by itself.
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    g.keyboard.press("v")
    g.wait_for_timeout(400)
    p.need(g.locator("#set-look").is_visible(), "V does not open Appearance")
    view("look")
    role(me)
    p.need(g.locator("#set-look").is_visible(), "the host's part takes the place of another")
    g.keyboard.press("v")
    g.wait_for_timeout(300)
    p.need(not g.locator("#panel.open").count(), "V does not close it again")
    g.keyboard.press("s")
    g.wait_for_timeout(300)
    p.need(tabs() == ["You", "Host"], "the host's part does not come back")
    g.locator("#panel .sections").get_by_role("tab", name="Host").focus()
    g.keyboard.press("Enter")
    g.wait_for_timeout(200)
    p.need(lines() == HOST and seen("Pause after this hand"), "the host's part is not whole again")
    return p.end()




def phones(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g, small = p.g, min(p.w, p.h) < 500
    s = p.sim = Sim(6, sides={"games": list(READY), "choice": "hand", "bomb": 5, "double": True, "house": True})
    p.still(s.view())  # without a state the page tries another connection after 5 seconds, and says it again there
    p.need(p.screens == [small], f"the page says {p.screens}")
    g.set_viewport_size({"width": p.h, "height": p.w})  # turned: the same phone
    g.wait_for_timeout(2300)
    p.need(p.screens == [small], f"turned, it says {p.screens}")
    if not small and p.w > 900:
        for w in (420, 1366, 400): g.set_viewport_size({"width": w, "height": 700}); g.wait_for_timeout(150)
        g.wait_for_timeout(2300)
        p.need(p.screens == [False, True], f"a small window says {p.screens}")
    g.set_viewport_size({"width": p.w, "height": p.h})
    g.wait_for_timeout(2300)
    t, me = s.t, s.ids[0]
    # Whoever picks the game: me, once as the host and once not.
    while t.choosing["person"] != me:
        t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
        s.now = max(s.now, t._deal_at())
        t.tick(s.now)
        while t.hand: s.act("fold")
        s.now += 8
        t.tick(s.now)
    menu, note = g.locator(".question"), g.locator(".question p small[role=status]")

    def pick(name):
        if name == "Two boards" and not menu.locator("[data-t=two]").count(): name = "Double board"  # who may not put games together has it as a button
        if name == "Two boards" and menu.locator("[data-t=tab-Board]").is_visible(): menu.locator("[data-t=tab-Board]").click()
        menu.get_by_role("button", name=name).first.click()
        g.wait_for_timeout(120)
    p.still(s.view())
    g.wait_for_timeout(3200)
    pick("Tesseract")
    p.need(not note.is_visible(), "a note without a phone")
    pick("Tic Tac Drawmabacc")
    p.need("Discards can come back" in menu.locator(".told").inner_text() and not note.is_visible(), "six players, a draw: it does not say that cards come back")
    for who, small_ones, words in (("host", s.ids[2:4], "Small on 2 phones"), ("other", s.ids[2:3], "Small on phones")):
        t.small = set(small_ones)
        t.host = me if who == "host" else s.ids[1]
        p.push()
        g.wait_for_timeout(200)
        pick("Hold'em")
        p.need(not note.is_visible(), f"{who}: a note at Hold'em")
        before = menu.bounding_box()
        for game, says in (("Tesseract", words), ("Tic Tac Drawmabacc", words)):
            pick(game)
            p.need(note.inner_text() == says and menu.bounding_box() == before, f"{who}: at {game} it says {note.inner_text()}, and moves {before} {menu.bounding_box()}")
            p.fits(".choose", 4, f"phones-menu-{who}-{game[:4]}")
        pick("Hold'em")
        pick("Two boards")
        p.need(note.inner_text() == words, f"{who}: at a double board it says {note.inner_text()}")
        p.shot(f"phones-menu-{who}-double")
        pick("Two boards")
    # Players: once as the host, once as anybody else.
    for who in ("host", "other"):
        t.host = me if who == "host" else s.ids[1]
        t.small = set(s.ids[2:4])
        p.push()
        g.keyboard.press("p")
        g.wait_for_timeout(400)
        seen = g.locator("#view-players .phone:visible")
        p.need(seen.count() == (2 if who == "host" else 0), f"{who} sees {seen.count()} phones")
        if who == "host": p.need(g.get_by_role("img", name="On a phone").count() == 2, "no words for the icon")
        p.shot(f"phones-players-{who}")
        g.keyboard.press("Escape")
        g.wait_for_timeout(300)
    t.host = me
    p.push()
    p.setting("Games tonight")
    lines = g.locator("#view-games").get_by_text("Small on 2 phones", exact=True)
    p.need(lines.count() == 2, f"the host's list says it at {lines.count()} games, not at Tesseract and Tic Tac Draw Bacc")
    lines.first.scroll_into_view_if_needed()
    p.shot("phones-host-list")
    return p.end()


PARTS = {"random": random_games, "new": new_table, "roles": roles, "phones": phones}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/always-random"))
    a.add_argument("--only", choices=PARTS)
    a.add_argument("--size")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else [f"{w}x{h}" for w, h in FIVE]:
            for name in [a.only] if a.only else PARTS:
                got = PARTS[name](pw, size, a.out)
                bad += got
                print(name, size, got or "ok", flush=True)
    print(f"{len(bad)} problems")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
