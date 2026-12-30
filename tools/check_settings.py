"""The settings: how the next game is picked (in order, random, dealer's choice) and random games at the table, what the host, a co-host and a player find there, and who hears of phones at the table.
  ~/code/games/games/venv/bin/python tools/check_settings.py [--out DIR] [--only random|new|kinds|roles|phones] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_picks import FIVE, Page  # noqa: E402
from check_table import Sim  # noqa: E402
from poker.games import READY  # noqa: E402
from poker.presets import GAMES, PRESETS, TABLES  # noqa: E402
from poker.table import Settings  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FORM = "#set-form"
ONLY = lambda m: {k: v for k, v in m.items() if k not in ("id", "key", "type")}  # what a page sent
CUT = """(root)=>[...document.querySelectorAll(root+' :is(.seg span,.sections button,.kinds2 button,.kinds2 span,legend,.btn,.set b,.set>span,.pagehead *,.goback)')].filter(e=>e.checkVisibility()&&(e.scrollWidth>e.clientWidth+1||e.closest('.view')?.scrollWidth>e.closest('.view')?.clientWidth+1)).map(e=>e.textContent)"""


def gameshort(t):
    """The name of the game as the felt has it, as far as it is the same on every screen."""
    return {"nlhe": "HOLD'EM", "sohe": "SOHE", "sobacc": "SOHE OMAHABAC", "sojack": "SOHE OMAHAJACK", "sodraw": "SOHE DRAWMAHA", "sodrawbacc": "SOHE DRAWMABACC", "tictac": "TIC TAC", "pass49": "PASS 49", "auctionplo": "AUCTION PLO", "tictacbacc": "TIC TAC BACC", "plo": "PLO", "plo5": "PLO", "plo6": "PLO", "drawmaha49": "49", "pass49": "49", "auctionplo": "AUCTION", "auctionbacc": "AUCTION", "bigo": "BIG O", "plo8": "HI-LO", "teamplo": "TEAM"}.get(g := t.games[t.game_index], g.upper())


def random_games(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(3, sides={"games": list(READY), "choice": "hand", "bomb": 5, "double": True, "rotate_every": 4})
    t, me = s.t, s.ids[0]
    p.still(s.view())
    top, how = (lambda: g.locator("#game").inner_text()), (lambda name: g.locator(FORM).get_by_text(name, exact=True))
    g.wait_for_timeout(500)
    p.need(g.locator(".question").is_visible(), "dealer's choice does not ask")
    p.setting("Next game")
    form = g.locator(FORM)
    every, bomb = g.get_by_label("Hands before the game changes"), form.get_by_label("Bomb pots")
    how("Random").scroll_into_view_if_needed()
    p.shot("dealer")
    p.need(how("Once around").is_visible() and not every.is_visible(), "dealer's choice shows other fields")
    how("Random").click()
    drawn = form.get_by_label("What is drawn")
    p.need(every.input_value() == "1" and drawn.input_value() == "game" and not bomb.is_visible() and every.is_visible() and not how("Once around").is_visible(), "random does not start with one hand and only the game")
    p.need("A random game every hand" in form.inner_text(), "no word about random")
    likes, alike = "Those you play most come most.", form.get_by_label("All games equally often")
    p.need(likes in form.inner_text() and not alike.is_checked(), "random does not say what comes most")
    alike.check()
    p.need(likes not in form.inner_text(), "all equally often, and it still says mostly what you play")
    how("Random").scroll_into_view_if_needed()
    p.shot("random")
    for kind, words in (("bombs", "Always a bomb pot."), ("double_bombs", "with two boards, so only"), ("all", "1 in 5 is a bomb pot")):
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
    p.setting("Next game")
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
    g.locator("#open").click(); g.wait_for_selector("#create .kinds2 :checked", state="attached")
    chosen = lambda: g.locator("#create .kinds2 :checked").evaluate_all("L=>L.map(e=>e.value)")
    rows = lambda: g.locator("#create .kinds > .block .set:visible > b").all_inner_texts()
    choose = lambda v: g.locator(f"#create .kinds2 label:has([value={v}])").click()
    p.need(chosen() == ["mixed", "home"] and not g.locator("#create .games").is_visible(), f"a new table starts as {chosen()}")
    p.need(not (low := g.locator("#create .kinds2 span:visible").evaluate_all("L=>L.filter(e=>e.getBoundingClientRect().height<43.5).length")), f"{low} choices are too small to hit")
    for games in GAMES:
        for table in TABLES:
            choose(games), choose(table)
            p.need(chosen() == [games, table] and rows() == ["Games"] * (games == "mixed") + ["Also on"] * (table == "home"), f"{games} {table}: {chosen()}, {rows()}")
            p.need(not (cut := g.evaluate(CUT, "#create")), f"{games} {table}: cut off: {cut}")
            p.shot(f"new-{games}-{table}")
    fill = lambda: [g.locator(f"#create [name={k}]").fill(v) for k, v in (("title", "Friday"), ("name", "Maya"), ("pin", "135790"))]
    # Just Hold'em, and nobody has seen Advanced. The next table starts as this one.
    choose("holdem"), choose("normal"), fill()
    g.locator("#create button:not([type=button])").last.click()
    g.wait_for_timeout(400)
    want = PRESETS["holdem_normal"]["settings"]
    p.need(posted and {k: posted[0].get(k) for k in want} == want and posted[0]["act_seconds"] == 30, f"the new table is {posted}")
    g.goto("http://table.test/")
    g.locator("#open").click(); g.wait_for_selector("#create .kinds2 :checked", state="attached")
    p.need(chosen() == ["holdem", "normal"], f"the next one starts as {chosen()}")
    # A home game with something of one's own: Custom, still seen with Advanced shut, and one press goes back.
    choose("mixed"), choose("home")
    g.locator("#create .kinds > .block .set", has_text="Also on").click()
    g.locator("#create .set", has_text="Straddles").click()
    g.locator("#create .advanced > summary").click()
    p.need(chosen() == ["mixed", ""] and "Custom" in g.locator("#create .kinds2").inner_text(), f"with straddles it is {chosen()}")
    p.shot("new-custom")
    choose("normal")
    p.need(chosen() == ["mixed", "normal"] and rows() == ["Games"], f"back to Normal: {chosen()}, {rows()}")
    choose("home")
    posted.clear()
    g.locator("#create .advanced > summary").click()
    name = lambda x: g.locator("#create .advanced").get_by_text(x, exact=True)
    p.need(not g.get_by_label("Hands before the game changes").count(), "a field too many")
    name("All games").click()
    name("Random").click()
    name("Random").scroll_into_view_if_needed()
    p.need("A random game every hand" in g.locator("#create").inner_text(), "no word about random")
    p.need(not (cut := g.evaluate(CUT, "#create")), f"cut off: {cut}")
    p.shot("new")
    fill()
    g.locator("#create button:not([type=button])").last.click()
    g.wait_for_timeout(400)
    want = {"choice": "random", "draw": "game", "even": False, "rotate_every": 1, "house": False, "straddle": False, "flips": True}
    p.need(posted and {k: posted[0].get(k) for k in want} == want and len(posted[0]["games"]) == len(READY), f"the new table is {posted}")
    late = []  # the list of presets comes late: what was set by hand by then stays
    ctx.route("**/api/presets", lambda r: late.append(r))
    g.goto("http://table.test/")
    g.locator("#open").click()
    name("Omaha").first.click()
    name("Random").click()
    for _ in range(50):
        if late: break
        g.wait_for_timeout(50)
    p._file(late[0])
    g.wait_for_selector("#create .kinds2 input", state="attached")
    p.need(name("Random").locator("xpath=ancestor::label").locator("input").is_checked() and chosen()[0] == "mixed", "a late list of presets throws away what was set")
    # What the start page uses to begin with the settings of the last table: they come back as they were, own games and all, and a press leaves them.
    got = g.evaluate("""async ([mine]) => {
      const { presetPick } = await import("/static/presets.js"), { gamesForm } = await import("/static/panel.js"), { el } = await import("/static/panel.js");
      const kind = presetPick(gamesForm("x-", el("input", { value: "10" })), () => kind.tidy()); kind.load(mine); await kind.ready; kind.tidy();
      const out = { same: kind.settings, id: kind.id, called: kind.called ?? null, lines: kind.lines.innerText || kind.lines.textContent, wrong: kind.wrong };
      kind.set("plo_normal"); return { ...out, plo: kind.settings, name: kind.called, home: (kind.set("mixed_home"), kind.called), none: kind.lines.hidden };
    }""", [mine := {**PRESETS["mixed_home"]["settings"], "games": ["plo", "h2-9", "nlhe"], "straddle": True, "bounty_card": 20, "act_seconds": 45, "rotate_every": 3, "run_twice": "off", "choice": "orbit", "bomb": 7.5}])
    p.need(got["same"] == mine and not got["id"] and got["called"] is None and not got["wrong"], f"last time's settings come back as {got}")
    p.need({k: got["plo"][k] for k in PRESETS["plo_normal"]["settings"]} == PRESETS["plo_normal"]["settings"] and got["name"] == "PLO" and got["home"] == "Mixed games, home game", f"after a press: {got}")
    p.errs = [e for e in p.errs if "WebSocket" not in e]
    return p.end()


# Every setting: the line it has, what is on its page (for a switch or a menu the line is all), and what must be on for it to mean anything.
AT = {"title": ("Table name", "Table name"), "stakes": ("Blinds", "Big blind"), "games": ("Games tonight", None), "names": ("Games tonight", None), "build": ("Build a game", ""), "rotate_every": ("Next game", "Hands before the game changes", {"games": ["nlhe", "plo"], "choice": "random"}), "run_twice": ("Run it twice", ""), "roll": ("Roll for the last call", ""), "peel": ("Peel cards", ""),
      "choice": ("Next game", "Random"), "draw": ("Next game", "What is drawn", {"choice": "random"}), "even": ("Next game", "All games equally often", {"choice": "random"}), "act_seconds": ("Time to act", "Time to act"), "pick_seconds": ("Time to act", "Time to pick the game", {"games": ["nlhe", "plo"], "choice": "hand"}), "bank_seconds": ("Time to act", "Time bank"), "bank_hands": ("Time to act", "Full again after"),
      "bomb": ("Bomb pots", "Bomb pots", {"games": ["nlhe", "plo"], "choice": "hand"}), "bomb_dice": ("Dice bombs", "", {"games": ["nlhe", "plo"], "choice": "hand", "bomb": 5}), "double": ("Double board", ""), "straddle": ("Straddles", ""), "house": ("Blackjack and baccarat", "", {"games": ["nlhe", "plo"], "choice": "hand"}),
      "house_wait": ("Bank again for the same player", "", {"games": ["nlhe", "plo"], "choice": "hand", "house": True}), "side_bets": ("The bank may allow side bets", "", {"games": ["nlhe", "plo"], "choice": "hand", "house": True}), "ofc": ("Open-face Chinese", ""), "ofc_point": ("What a point is worth", "A point is worth", {"ofc": "only"}), "ofc_jokers": ("Two jokers in open-face", "", {"ofc": "only"}),
      "bounty_card": ("Extras", "Bounty card"), "hot_streak": ("Extras", "Hot streak"), "red_black": ("Extras", "Red or black"), "red_black_amount": ("Extras", "For a pick", {"red_black": True}), "side": ("Extras", "Squid"), "side_amount": ("Extras", "Per squid", {"side": "squid", "side_amount": 20}), "squids": ("Extras", "Squids in a round", {"side": "squid", "side_amount": 20}), "flips": ("Extras", "Flips"),
      "throws": ("Emotes, pictures, throwing things", ""), "watch": ("Let people watch", ""), "openface": ("Challenges to open-face beside the game", ""), "craps": ("Craps beside the game", ""), "rake": ("Rake", "Rake"), "rake_cap": ("Rake", "Most for one hand", {"rake": 5}), "sweat": ("Show cards to who has folded", ""), "pay_to_see": ("Pay to see cards", ""), "credit": ("Credit line", "Credit line"),
      "buy_min": ("Buy-in", "Minimum"), "buy_max": ("Buy-in", "Maximum"), "match": ("Buy-in", "Match"), "cents": ("Blinds", "Small blind")}
BASIC = ["Blinds", "Buy-in", "Time to act"]
SHOWN = {"holdem_normal": [], "mixed_normal": ["Games tonight", "Next game"], "holdem_home": ["Extras", "Challenges to open-face beside the game", "Peel cards", "Roll for the last call", "Pay to see cards"],
         "mixed_home": ["Games tonight", "Next game", "Extras", "Bomb pots", "Dice bombs", "Double board", "Blackjack and baccarat", "Challenges to open-face beside the game", "Build a game", "Peel cards", "Roll for the last call", "Pay to see cards"]}
SHOWN |= {"plo_normal": SHOWN["holdem_normal"], "plo_home": SHOWN["holdem_home"]}


def kinds(pw, size, out):
    """Hold'em, PLO, Mixed games; Normal, Home game: what a press says it changes and sends, which lines are there then, Custom and the way back, and that every setting can be reached at every kind."""
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(4, sides={**PRESETS["holdem_normal"]["settings"], "rotate_every": 1})
    t = s.t
    p.still(s.view())
    on = lambda: g.locator("#set-host .kinds2 [aria-checked=true]").all_inner_texts()
    lines = lambda: g.locator("#set-host .set:visible > b").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
    choice = lambda words: g.locator("#set-host .kinds2").get_by_text(words, exact=True)
    set_ = lambda name: g.locator("#set-host .set:visible", has=g.locator("b", has_text=name)).first
    asked, now = g.locator("dialog[open]"), lambda: {**t._settings(), **t.new_settings}
    named = lambda id: [GAMES[id.split("_")[0]][0], TABLES[id.split("_")[1]]]
    advanced = lambda yes: g.locator("#set-host .advanced").evaluate("(e,on)=>{if(e.open!==on)e.querySelector('summary').click()}", yes)

    def host(**f):
        t.command(t.host, {"type": "settings", **f}, s.now); p.push(); g.wait_for_timeout(120)

    def again():
        g.keyboard.press("Escape"); g.wait_for_timeout(300); g.keyboard.press("s"); g.wait_for_timeout(400)

    g.keyboard.press("s")
    g.wait_for_timeout(400)
    for id in ("holdem_home", "mixed_home", "plo_home", "plo_normal", "mixed_normal", "holdem_normal"):
        before = now()
        for words in named(id):
            n, was, had = len(p.sent), now(), on()
            choice(words).click()
            g.wait_for_timeout(150)
            if words in had:
                p.need(len(p.sent) == n and not asked.count(), f"{id}: {words}, which it is, asks or sends again")
                continue
            p.need(len(p.sent) == n and asked.locator(".changes div").count() > 0, f"{id}: no word about what {words} changes")
            p.need(not (cut := g.evaluate(CUT, "dialog[open]")), f"{id}: cut off: {cut}")
            if id == "mixed_home" and words == "Mixed games": p.fits("dialog[open]", 3, "kinds-ask")
            asked.get_by_role("button", name=f"Use {words}").click()
            g.wait_for_timeout(300)
            p.need(len(p.sent) == n + 1 and all(was[k] != v for k, v in ONLY(p.sent[-1]).items()), f"{id}: {words} sends {p.sent[n:]}")
        want = PRESETS[id]["settings"]
        p.need(all(now()[k] == want[k] for k in want) and all(now()[k] == before[k] for k in before if k not in want), f"{id}: the table has {now()}")
        p.need(on() == named(id) and lines() == BASIC + SHOWN[id], f"{id}: it reads {on()} and shows {lines()}")
        p.need(not (cut := g.evaluate(CUT, "#panel")), f"{id}: cut off: {cut}")
        g.locator("#view-settings").evaluate("e=>{e.scrollTop=0}")
        p.shot(f"kinds-{id}")
        advanced(True)
        g.wait_for_timeout(150)
        p.need(lines()[:3] == BASIC and len(set(lines())) == len(lines()) and set(SHOWN[id]) < set(lines()), f"{id}: with Advanced open {lines()}")
        advanced(False)
        g.wait_for_timeout(100)
        p.need(lines() == BASIC + SHOWN[id], f"{id}: Advanced shut again, and {lines()}")
    p.told = {id: 3 + len(x) for id, x in SHOWN.items()}
    # By hand: it says Custom, the line is there without Advanced, stays while one looks at it, and one press goes back.
    advanced(True)
    p.switch("Straddles").click()
    g.wait_for_timeout(200)
    advanced(False)
    g.wait_for_timeout(100)
    p.need(on() == ["Hold'em", "Custom"] and lines() == [*BASIC, "Straddles"], f"straddles by hand: {on()} {lines()}")
    p.shot("kinds-custom")
    choice("PLO").click()
    p.need(asked.locator("dt").all_inner_texts() == ["Games tonight"], "another game would change more than the game")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    choice("Normal").click()
    p.need(asked.locator(".changes div").all_inner_texts() == ["Straddles\nOn Off"], f"the way back: {asked.locator('.changes div').all_inner_texts()}")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    p.switch("Straddles").click()
    g.wait_for_timeout(200)
    p.need(on() == ["Hold'em", "Normal"] and lines() == [*BASIC, "Straddles"], f"switched off again: {on()} {lines()}")
    again()
    p.need(lines() == BASIC, f"opened again: {lines()}")
    choice("Hold'em").click()
    host(rake=5, credit=1000, games=["sohe"])
    p.need(on() == ["Mixed games", "Normal"] and lines() == [*BASIC, "Games tonight", "Credit line", "Rake"], f"set elsewhere: {on()} {lines()}")
    # Its own list of games stays with the other table, and "Mixed games" brings back the usual ones.
    choice("Home game").click()
    p.need("Games tonight" not in asked.locator("dt").all_inner_texts(), "a list of the host's own is taken away")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    choice("Mixed games").click()
    p.need(asked.locator("dt").all_inner_texts() == ["Games tonight"], "no way back to the usual games")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    # Custom leads to what it is made of.
    host(rake=0, credit=0, craps=True)
    choice("Custom").click()
    g.wait_for_timeout(200)
    p.need(g.locator("#set-host .advanced").evaluate("e=>e.open"), "Custom does not open Advanced")
    # Every setting, at every kind.
    p.need(set(AT) == {k for k, f in Settings.model_fields.items() if not f.exclude}, f"settings without a place: {set(AT) ^ {k for k, f in Settings.model_fields.items() if not f.exclude}}")
    plain = {**PRESETS["holdem_normal"]["settings"], "rotate_every": 1, "draw": "game", "rake": 0}
    for id in PRESETS:
        last = None
        for key, (line, field, *needs) in sorted(AT.items(), key=lambda x: str(x[1][2:])):
            if needs != last:
                host(**{**plain, **PRESETS[id]["settings"], **(needs[0] if needs else {})})
                last = needs
            row = set_(line)
            p.need(row.count() and not row.evaluate("e=>e.matches('.barred')"), f"{id}: {key} cannot be reached: {lines()}")
            if field and row.count():
                row.click()
                g.wait_for_timeout(60)
                p.need(field in g.locator(FORM).inner_text() or g.locator(FORM).get_by_label(field).first.is_visible(), f"{id}: {line} has no {field} for {key}")
                g.locator("#view-settings .goback").click()
                g.wait_for_timeout(40)
    print(size, "lines at each kind:", p.told, flush=True)
    return p.end()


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
    lines = lambda: g.locator("#view-settings .set:visible > b").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")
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
    HOST = ["Blinds", "Buy-in", "Time to act", "Games tonight", "Extras", "Credit line", "Rake", "Build a game", "Next game", "Bomb pots", "Dice bombs", "Double board", "Straddles", "Blackjack and baccarat", "Bank again for the same player", "The bank may allow side bets", "Open-face Chinese", "Challenges to open-face beside the game", "Craps beside the game", "Run it twice", "Peel cards", "Roll for the last call",
            "Show cards to who has folded", "Pay to see cards", "Table name", "Lock the table", "Let people watch", "Emotes, pictures, throwing things"]
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    p.setting()
    p.need(tabs() == ["You", "Host"] and lines() == HOST and seen("Pause after this hand") and seen("Last round"), f"the host has {tabs()} {lines()}")
    view("host")
    for i, name in enumerate(("Chips", "The deal", "Table and people")):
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
            ("Time to act", timers, {"act_seconds": 45, "pick_seconds": 90, "bank_seconds": 0}, "45 s, no bank, pick 90 s"),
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
    p.need("Starts with the next hand" not in value("Next game"), "a bomb that waits marks Next game too")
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
    p.need(tabs() == ["You", "Host"] and seen("Start a flip") and lines() == ["Asking for a seat", "Asking for chips"] and not seen("Pause after this hand") and "You can let people in" in text(), f"the co-host's part is {lines()}")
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


PARTS = {"random": random_games, "new": new_table, "kinds": kinds, "roles": roles, "phones": phones}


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
