"""Buying chips from the table, the host's limits and extras, what players see of them, and the players' own settings, on the real page.
  ~/code/games/games/venv/bin/python tools/check_prefs.py [--out DIR] [--only add|host|tonight|mine] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_picks import FIVE, Page  # noqa: E402
from check_settings import CUT, ONLY  # noqa: E402
from check_table import Sim  # noqa: E402
from poker.games import READY  # noqa: E402
from poker.presets import PRESETS  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

EVERY = {"side": "squid", "side_amount": 50, "bounty_card": 40, "hot_streak": 40, "rake": 5}
# What lies under a button that is pressed at the table: nothing else may.
OVER = """(sel)=>{const e=document.querySelector(sel),r=e.getBoundingClientRect(),out=[];for(const [x,y] of [[r.x+3,r.y+3],[r.right-3,r.y+3],[r.x+r.width/2,r.y+r.height/2],[r.x+3,r.bottom-3],[r.right-3,r.bottom-3]])
 {const t=document.elementFromPoint(x,y);if(t&&!e.contains(t))out.push(t.className||t.tagName)}return out}"""


def page(pw, size, out, sim):
    p = Page(pw, size, out, int(size.split("x")[0]) < 1000)
    p.sim = sim
    p.still(sim.view())
    p.g.wait_for_timeout(500)
    return p


def add(pw, size, out):
    bad = []
    for name, over in {"simple": {}, "everything": {"games": list(READY), "choice": "hand", "house": True, "bomb": 5, "double": True, "straddle": True, "flips": True, **EVERY}}.items():
        for game in ("nlhe", "plo6"):
            s = Sim(5, game, stacks=[2000, 3450, 1200, 2600, 900], sides={**PRESETS["mixed_normal"]["settings"], "run_twice": "off", **over, "games": [game], "choice": "off"})
            p = page(pw, size, out, s)
            g, t = p.g, s.t
            while t.hand and s.who() != s.ids[0]: s.passive()
            p.still(s.view()); g.wait_for_timeout(500)
            btn = g.locator(".later .add")
            p.need(btn.is_visible(), f"{name} {game}: no button for chips")
            if btn.is_visible(): p.need(not (x := g.evaluate(OVER, ".later .add")), f"{name} {game}: over the button lies {x}")
            top = g.locator("#game").inner_text()
            p.need(("Squid, bounty card +2" in top) == (name == "everything"), f"{name}: the top says {top!r}")
            p.need(g.evaluate("getComputedStyle(document.querySelector('.bar .go'),'::after').content") in ("none", "normal"), "a mark of the settings lies under the buttons")
            p.shot(f"hand-{name}-{game}")
            bad += p.end()
    s = Sim(5, stacks=[2000, 3450, 1200, 2600, 900])
    s.t.command(s.ids[0], {"type": "settings", "credit": 100_000}, s.now)
    s.t.command(s.ids[0], {"type": "transfer", "person": s.ids[2]}, s.now)
    p = page(pw, size, out, s); g, t, me = p.g, s.t, s.ids[0]
    t.command(s.ids[2], {"type": "settings", "buy_min": 400, "buy_max": 3000}, s.now); t.hand and [s.act("fold") for _ in range(4)]
    t.tick(t.next_at); s.now = t.now if hasattr(t, "now") else s.now
    p.still(s.view()); g.wait_for_timeout(400)
    g.click(".later .add"); g.wait_for_timeout(350)
    d = g.locator("dialog[open]"); words = d.inner_text(); big = max(t._has(q) for q in t.people.values() if q.id != me); gap = big - t._has(t.people[me])
    p.need(f"Match " in words and f"+{gap:,}" in words and "400 to 3,000 here." in words, f"the sheet: {words!r} for {gap}")
    p.fits("dialog[open]", 3, "sheet")
    g.fill("dialog[open] input", "9000"); p.need("the host is asked" in d.inner_text(), "outside the limits, and no word"); p.shot("sheet-outside")
    g.click("dialog[open] .buys >> nth=0"); g.wait_for_timeout(400)
    p.need(ONLY(p.sent[-1]) == {"amount": gap, "match": True} and not d.is_visible(), f"Match sends {p.sent[-1]}")
    p.need(" next" in g.locator(".later .mine").inner_text() and not g.locator(".later .add").is_visible(), "no word of the chips on their way"); p.shot("on-their-way")
    bad += p.end()
    return bad


def host(pw, size, out):
    s = Sim(4, sides={"games": list(READY), "choice": "hand", "house": True, "bomb": 5, "double": True, "straddle": True})
    p = page(pw, size, out, s); g, t = p.g, s.t
    p.setting(); g.wait_for_timeout(400); p.shot("host")
    line = lambda name: g.locator("#set-host button.go", has=g.locator("b", has_text=name)).first
    p.need(line("Extras").inner_text().split("\n")[-1] == "Flips", f"Extras says {line('Extras').inner_text()!r}")
    if g.locator("#set-host .advanced").get_attribute("open") is None: g.locator("#set-host .advanced summary").click()
    g.wait_for_timeout(200)
    counts = g.locator("#set-host .advanced .block").evaluate_all("L=>L.map(b=>[...b.children].filter(x=>x.checkVisibility()).length)")
    p.need(max(counts) <= 7, f"a group is too long: {counts}")
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"host: cut off: {cut}")
    for i in range(3):
        g.locator("#view-settings").evaluate("(e,i)=>{e.scrollTop=i*(e.clientHeight-40)}", i + (p.w < 900 and p.h < 500)); p.shot(f"host-advanced{i}")
    line("Extras").click(); g.wait_for_timeout(200); p.shot("extras")
    g.get_by_text("Squid", exact=True).click(); p.need(g.locator("#set-form .extra .field input").first.input_value() == "40", "no amount to start with")
    first = g.locator("#set-form .extra .field input").first; first.fill(""); p.need(first.input_value() == "", "the amount cannot be cleared"); first.fill("40")
    g.locator("#set-form .extra", has_text="Bounty card").locator(".switch").click(); g.wait_for_timeout(100)
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"extras: cut off: {cut}"); p.shot("extras-on")
    g.locator("#set-form .extra", has_text="Hot streak").scroll_into_view_if_needed(); p.shot("extras-on2")
    g.locator("#set-form .saves button").click(); g.wait_for_timeout(400)
    p.need(ONLY(p.sent[-1]) == {"side": "squid", "side_amount": 40, "bounty_card": 40}, f"Extras sends {p.sent[-1]}")
    p.need("Squid, bounty card +1" in line("Extras").inner_text(), f"then it says {line('Extras').inner_text()!r}")
    # Where somebody may look first, there is a way to where it is.
    for at, words, want in (("Extras", "Bomb pots, double boards and the bank", None), ("Credit line", "Only for one player: under Players", None)):
        line(at).click(); g.wait_for_timeout(150); g.locator("#set-form .links button:visible", has_text=words).click(); g.wait_for_timeout(300)
        if want: p.need(g.locator(".pagehead h2").inner_text() == want, f"{at}: the link opens {g.locator('.pagehead h2').inner_text()!r}"); g.locator("#view-settings .goback").click()
        elif at == "Extras": p.need(line("Bomb pots").is_visible(), "no bomb pots behind the link")
        else: p.need(g.locator("#view-players").is_visible(), "no players behind the link"); p.setting(); g.locator("#view-settings .goback").click() if g.locator("#view-settings .goback:visible").count() else None
        g.wait_for_timeout(200)
    line("Buy-in").click(); g.wait_for_timeout(200)
    g.locator("#set-form").get_by_role("textbox", name="Minimum").fill("4000"); g.locator("#set-form").get_by_role("textbox", name="Maximum").fill("2000"); g.locator("#set-form .saves button").click()
    p.need("cannot be above" in g.locator("#set-form .error").inner_text(), "the least above the most goes through")
    g.locator("#set-form").get_by_role("textbox", name="Minimum").fill("400"); g.wait_for_timeout(100); p.need("20 big blinds" in g.locator("#set-form").inner_text(), "no big blinds beside it"); p.shot("buyin")
    g.locator("#set-form .saves button").click(); g.wait_for_timeout(400)
    p.need(ONLY(p.sent[-1]) == {"buy_min": 400, "buy_max": 2000} and "400 to 2,000" in line("Buy-in").inner_text(), f"Buy-in sends {p.sent[-1]}")
    return p.end()


def tonight(pw, size, out):
    s = Sim(4, sides={"games": ["nlhe", "plo", "sohe"], "choice": "hand", "house": True, "bomb": 5, **{k: v for k, v in EVERY.items() if k != "rake"}})
    boss = s.ids[1]
    s.t.command(s.ids[0], {"type": "transfer", "person": boss}, s.now)
    while not s.t.hand:  # the side games are on from the first deal
        s.t.command(s.t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now); s.now = max(s.now, s.t._deal_at()); s.t.tick(s.now)
    p = page(pw, size, out, s); g, t = p.g, s.t
    g.click("#game"); g.wait_for_timeout(500)
    words = g.locator("#view-games").inner_text()
    p.need(all(x in words for x in ("Squid", "50 each", "lose up to", "Not in", "Bounty card", "Hot streak", "Bomb pots", "Ask the host")) and "Straddles" not in words, f"On tonight says {words!r}")
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"tonight: cut off: {cut}"); p.shot("tonight")
    g.keyboard.press("Escape"); g.wait_for_timeout(400)
    for f in ({"hot_streak": 0}, {"straddle": True}):
        t.command(boss, {"type": "settings", **f}, s.now); p.push(); g.wait_for_timeout(100)
    for _ in range(40):  # a busy machine is slow to say it
        if "changed" in g.locator("#toast").text_content(): break
        g.wait_for_timeout(200)
    toast = g.locator("#toast").text_content()
    p.need("changed the table. On: straddles 40. Off: hot streak. From the next hand." in toast or "On: straddles." in toast, f"the notice says {toast!r}"); p.shot("news")
    return p.end()


def mine(pw, size, out):
    s = Sim(3, stacks=[2000, 3000, 2500])
    boss = s.ids[1]
    s.t.command(s.ids[0], {"type": "settings", "credit": 100_000}, s.now); s.t.command(s.ids[0], {"type": "transfer", "person": boss}, s.now)
    while s.who() != s.ids[0]: s.passive()
    p = page(pw, size, out, s); g, t = p.g, s.t
    line = lambda name: g.locator("#set-you .set", has=g.locator("b", has_text=name)).first
    sizes = lambda: [x.split("\n")[0] for x in g.locator(".bar .pre .p").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")]
    usual = sizes()
    p.setting(part="You"); g.wait_for_timeout(200); p.shot("you")
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"you: cut off: {cut}")
    g.locator("#view-settings").evaluate("e=>{e.scrollTop=e.clientHeight-40}"); p.shot("you2")
    p.need(line("Bet buttons").inner_text().split("\n")[-1] == "Usual" and line("Buttons for the left hand").is_visible() == (p.w < 900), "the lines are wrong")
    line("Bet buttons").click(); g.wait_for_timeout(150)
    menus = g.locator(".bets select")
    menus.nth(0).select_option(label="2.2 big blinds"); menus.nth(3).select_option(label="5 big blinds"); g.wait_for_timeout(150)
    p.need(not (cut := g.evaluate(CUT, "#panel")), f"bets: cut off: {cut}"); p.shot("bets")
    p.need(sizes() == ["2.2x", "2.5x", "3x", "5x", "All in"] and len(sizes()) <= max(5, len(usual)), f"the buttons are {sizes()}, were {usual}")
    g.get_by_role("button", name="Usual sizes").click(); g.wait_for_timeout(100); p.need(sizes() == usual, f"no way back: {sizes()}")
    g.locator("#view-settings .goback").click(); g.wait_for_timeout(150)
    line("Top up by itself").click(); g.wait_for_timeout(150); g.locator(".page").get_by_text("To an amount", exact=True).click(); g.wait_for_timeout(100); p.shot("topup")
    g.locator(".page").get_by_role("button", name="Save").click(); g.wait_for_timeout(400)
    p.need(ONLY(p.sent[-1]) == {"to": 2000} and "To 2,000" in line("Top up by itself").inner_text(), f"top up sends {p.sent[-1]}, then {line('Top up by itself').inner_text()!r}")
    if p.w < 900:
        line("Buttons for the left hand").click(); g.keyboard.press("Escape"); g.wait_for_timeout(500)
        x = lambda sel: g.locator(sel).bounding_box()["x"]
        p.need(x(".go .fold") > x(".go .call") > x(".go .raise") and x(".later .add") < x(".later button >> nth=0"), "not mirrored"); p.shot("left")
    elif g.locator("#panel.open").count(): g.keyboard.press("Escape"); g.wait_for_timeout(400)
    # Less than that before a hand: bought by itself, and said.
    while t.hand: s.act("fold")
    t.people[s.ids[0]].stack -= 500; t.people[boss].stack += 500; t._between(s.now); p.still(s.view()); g.wait_for_timeout(500)
    p.need("Topped up by" in g.locator("#toast").inner_text() and t.people[s.ids[0]].stack == 2000, f"topping up says {g.locator('#toast').inner_text()!r}"); p.shot("topped-up")
    # Everything of this browser goes along with a move, and nothing else.
    if not g.locator("#panel.open").count(): p.setting(part="You")
    line("Move to another device").click(); g.wait_for_timeout(300)
    got = p.sent[-1].get("prefs") or ""
    p.need(p.sent[-1]["type"] == "move" and '"left"' in got and "poker.tables" not in got and "notify" not in got and len(got) < 3000, f"what goes along: {got!r}")
    return p.end()


PARTS = {"add": add, "host": host, "tonight": tonight, "mine": mine}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/prefs"))
    a.add_argument("--only", choices=PARTS)
    a.add_argument("--size")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else [f"{w}x{h}" for w, h in FIVE]:
            for name, f in PARTS.items():
                if a.only in (None, name):
                    try: bad += f(pw, size, a.out)
                    except Exception as e: bad.append(f"{size} {name}: {type(e).__name__} {str(e)[:400]}")
    print("\n".join(bad))
    print(len(bad), "problems")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
