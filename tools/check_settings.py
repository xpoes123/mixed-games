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
from playwright.sync_api import sync_playwright  # noqa: E402

FORM = "#panel form:has(.games)"
CUT = """(root)=>[...document.querySelectorAll(root+' :is(.seg span,.sections button,legend,.btn)')].filter(e=>e.checkVisibility()&&(e.scrollWidth>e.clientWidth+1||e.closest('.view')?.scrollWidth>e.closest('.view')?.clientWidth+1)).map(e=>e.textContent)"""


def gameshort(t):
    """The name of the game as the felt has it, as far as it is the same on every screen."""
    return {"nlhe": "HOLD'EM", "sohe": "SOHE", "sobacc": "SOHE OMAHABAC", "sojack": "SOHE OMAHAJACK", "sodraw": "SOHE DRAWMAHA", "sodrawbacc": "SOHE DRAWMABACC", "tictac": "TIC TAC", "pass49": "PASS 49", "auctionplo": "AUCTION PLO", "tictacbacc": "TIC TAC BACC", "plo": "PLO", "plo5": "PLO", "plo6": "PLO", "drawmaha49": "49", "pass49": "49", "auctionplo": "AUCTION"}.get(g := t.games[t.game_index], g.upper())


def random_games(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(3, sides={"games": list(READY), "choice": "hand", "bomb": 5, "double": True, "rotate_every": 4})
    t, me = s.t, s.ids[0]
    p.still(s.view())
    top, how = (lambda: g.locator("#game").inner_text()), (lambda name: g.locator(FORM).get_by_text(name, exact=True))
    g.wait_for_timeout(500)
    p.need(g.locator(".question").is_visible(), "dealer's choice does not ask")
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    g.get_by_role("tab", name="Host").click()
    form = g.locator(FORM)
    every, bomb = g.get_by_label("Hands before the game changes"), form.get_by_label("Bomb pots")
    how("Random").scroll_into_view_if_needed()
    p.shot("dealer")
    p.need(how("Once around").is_visible() and not every.is_visible(), "dealer's choice shows other fields")
    how("Random").click()
    drawn = form.get_by_label("What is drawn")
    p.need(every.input_value() == "1" and drawn.input_value() == "game" and not bomb.is_visible() and every.is_visible() and not how("Once around").is_visible(), "random does not start with one hand and only the game")
    p.need("Nobody picks. For every hand" in form.inner_text(), "no word about random")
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
    on = form.locator("[name=games]:checked").evaluate_all("L=>L.map(b=>b.value)")
    tick = lambda ids, to: form.locator("[name=games]").evaluate_all("(L,[ids,to])=>L.forEach(b=>{if(ids.includes(b.value)&&b.checked!==to)b.click()})", [ids, to])
    tick([x for x in on if x not in ("tesseract", "sodraw", "sodrawbacc")], False)
    p.sent.clear()
    p.need(form.get_by_text("None of these games can have two boards").count() == 1, "two boards without a game for them: not said at the setting")
    form.locator(".btn.white").click()
    g.wait_for_timeout(300)
    p.need("None of these games can have two boards" in g.locator("body").inner_text() and not any(m["type"] == "settings" for m in p.sent), "two boards without a game for them: not said, or sent")
    p.shot("random-no-double")
    tick(on, True)
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"cut off: {cut}")
    p.sent.clear()
    form.locator(".btn.white").click()
    g.wait_for_timeout(300)
    want = {"choice": "random", "draw": "double_bombs", "rotate_every": 1, "bomb": 5}
    p.need({k: p.sent[-1].get(k) for k in want} == want and t.choice == "random" and not t.choosing, f"saving sends {p.sent[-1:]}")
    p.need(how("Random").locator("xpath=../input").is_checked(), "the form does not show it after saving")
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
    p.status = "none"
    ctx.route("**/*", p._file)
    ctx.route("**/api/tables", lambda r: (posted.append(r.request.post_data_json), r.fulfill(json={"code": "x" * 16})))
    g.goto("http://table.test/")
    g.wait_for_selector("#create .games")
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
    want = {"choice": "random", "draw": "game", "rotate_every": 1, "bomb": 0, "house": False}
    p.need(posted and {k: posted[0].get(k) for k in want} == want and len(posted[0]["games"]) > 1, f"the new table is {posted}")
    p.errs = [e for e in p.errs if "WebSocket" not in e]
    return p.end()


def roles(pw, size, out):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    g = p.g
    s = p.sim = Sim(4, sides={"games": list(READY), "choice": "random", "rotate_every": 1, "straddle": True})
    t, me, other = s.t, s.ids[0], s.ids[1]
    p.still(s.view())
    tabs = lambda: [x for x in g.locator("#panel .sections button:visible").all_inner_texts()]
    seen = lambda name: g.locator("#panel").get_by_role("button", name=name, exact=True).is_visible()
    text = lambda: g.locator("#view-settings").inner_text()
    tab = lambda name: (g.get_by_role("tab", name=name).click(), g.wait_for_timeout(150))
    blank = lambda: not g.locator("#view-settings section:visible").count() or len(g.locator("#view-settings section:visible").inner_text()) < 40

    def view(name):
        p.need(not blank(), f"{name}: a blank panel")
        p.need(not (cut := g.evaluate(CUT, "#panel")), f"{name}: cut off: {cut}")
        g.locator("#view-settings").evaluate("e=>{e.scrollTop=0}")
        p.shot(name)

    def role(host, cohost=None):
        t.host, t.cohost = host, cohost
        p.push()
        g.wait_for_timeout(200)
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    p.need(tabs() == ["Yours", "Appearance", "Host"], f"the host has {tabs()}")
    p.need(seen("Sit out next hand") and seen("Leave table") and not any(map(seen, ("Pause after this hand", "Lock the table", "Start a flip", "Save"))), "Yours of the host is wrong")
    view("host-yours")
    tab("Host")
    p.need(all(map(seen, ("Pause after this hand", "Lock the table", "Start a flip", "Save"))) and not seen("Leave table"), "the host's part is wrong")
    view("host")
    form = g.locator(FORM)
    for i, name in enumerate(("Time", "At the table", "Extras")):
        form.locator("h3", has_text=name).evaluate("e=>e.scrollIntoView({block:'center'})")
        p.shot(f"host-{i + 1}")
    # Typed and not saved: an update leaves it alone. Then the time goes with the rest, in one message.
    form.get_by_label("Table name").fill("Saturday")
    form.get_by_label("Time to act").select_option(label="1 min")
    t.command(me, {"type": "settings", "title": "Sunday"}, s.now)
    p.push()
    g.wait_for_timeout(200)
    p.need(form.get_by_label("Table name").input_value() == "Saturday", "an update takes away what was typed")
    form.locator(".btn.white").click()
    g.wait_for_timeout(300)
    p.need((p.sent[-1].get("title"), p.sent[-1].get("act_seconds"), p.sent[-1].get("bank_seconds"), p.sent[-1].get("bank_hands")) == ("Saturday", 60, 60, 20), f"saving sends {p.sent[-1:]}")
    # Co-host: only what the server lets them do.
    role(other, me)
    p.need(tabs() == ["Yours", "Appearance", "Host"] and seen("Start a flip") and not any(map(seen, ("Pause after this hand", "Lock the table", "Save"))) and "The host sets" in text(), "the co-host's part is wrong")
    view("cohost")
    tab("Yours")
    view("cohost-yours")
    tab("Host")
    # A player: the part goes while it is open.
    role(other)
    p.need(tabs() == ["Yours", "Appearance"] and g.get_by_role("tab", name="Yours").get_attribute("aria-selected") == "true", f"a player has {tabs()}")
    p.need(seen("Propose a flip") and seen("Leave table") and not any(map(seen, ("Pause after this hand", "Lock the table", "Save"))), "a player's part is wrong")
    p.need(not g.locator(FORM).is_visible() and "The host sets" not in text(), "a player sees something of the host's")
    view("player")
    # Longest at the table while the host is away: may pause, and is no host.
    t.host_away_since = s.now - 1000
    t.online.discard(other)
    p.push()
    g.wait_for_timeout(200)
    p.need(tabs() == ["Yours", "Appearance"] and seen("Pause after this hand"), "who stands in cannot pause")
    t.online.add(other)
    t.host_away_since = None
    # Appearance is still one key away, for a player and for the host, and the host's part comes back by itself.
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    g.keyboard.press("v")
    g.wait_for_timeout(400)
    p.need(g.locator("#set-look").is_visible(), "V does not open Appearance")
    role(me)
    p.need(tabs() == ["Yours", "Appearance", "Host"] and g.locator("#set-look").is_visible(), "the host's part does not come back, or takes the place of another")
    g.get_by_role("tab", name="Host").focus()
    g.keyboard.press("Enter")
    g.wait_for_timeout(200)
    p.need(seen("Pause after this hand") and seen("Start a flip"), "the host's part is not whole again")
    return p.end()


REUSED = "Discards may be shuffled back in"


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
    menu, note = g.locator(".question"), g.locator(".question p small")
    marked = lambda: menu.locator("button.small").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")

    def pick(name):
        menu.get_by_role("button", name=name).first.click()
        g.wait_for_timeout(120)
    p.still(s.view())
    g.wait_for_timeout(3200)
    pick("Tesseract")
    p.need(not note.is_visible() and not marked(), "a note without a phone")
    pick("Tic Tac Bacc")
    p.need(note.inner_text() == REUSED and not marked(), f"six players, a draw: it says {note.inner_text()}")
    for who, small_ones, words in (("host", s.ids[2:4], "Small on 2 phones"), ("other", s.ids[2:3], "Small on phones")):
        t.small = set(small_ones)
        t.host = me if who == "host" else s.ids[1]
        p.push()
        g.wait_for_timeout(200)
        pick("Hold'em")
        p.need(marked() == ["Tesseract", "Tic Tac Bacc", "Double board"], f"{who}: marked are {marked()}")
        p.need(not note.is_visible(), f"{who}: a note at Hold'em")
        before = menu.bounding_box()
        for game, says in (("Tesseract", words), ("Tic Tac Bacc", REUSED)):  # the small sign stays on its button
            pick(game)
            p.need(note.inner_text() == says and menu.bounding_box() == before, f"{who}: at {game} it says {note.inner_text()}, and moves {before} {menu.bounding_box()}")
            p.fits(".choose", 4, f"phones-menu-{who}-{game[:4]}")
        pick("Hold'em")
        pick("Double board")
        p.need(note.inner_text() == words, f"{who}: at a double board it says {note.inner_text()}")
        p.shot(f"phones-menu-{who}-double")
        pick("Double board")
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
    g.keyboard.press("s")
    g.get_by_role("tab", name="Host").click()
    g.wait_for_timeout(300)
    line = g.locator(FORM).get_by_text("Small on 2 phones")
    p.need(line.is_visible() and line.inner_text() == "Small on 2 phones: Tesseract, Tic Tac Bacc, double boards", "nothing at the host's list")
    line.scroll_into_view_if_needed()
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
