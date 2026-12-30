"""What a host does in the middle of a game, by finger from the table: how many taps it takes, and that nothing moves under the finger.
  ~/code/games/games/venv/bin/python tools/check_host_taps.py [--out DIR] [--size WxH]
Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_picks import FIVE, Page  # noqa: E402
from check_table import Sim  # noqa: E402
from poker.presets import PRESETS  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ONLY = lambda m: {k: v for k, v in m.items() if k not in ("id", "key")}  # noqa: E731
SEEN = """(e)=>{const v=e.closest('.view').getBoundingClientRect(),r=e.getBoundingClientRect();return r.top>=v.top-1&&r.bottom<=v.bottom+1}"""


class Host(Page):
    taps = 0

    def fresh(self, n=4, me=0, **sides):
        """A hand under way, and the panel shut."""
        s = self.sim = Sim(n, stacks=[1000] * n, blinds=(5, 10), sides={"games": ["nlhe", "plo", "tictac"], "choice": "hand", **sides})
        while not s.t.hand:
            s.t.command(s.t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
            s.now = max(s.now, s.t._deal_at() or 0)
            s.t.tick(s.now)
        self.version = s.version = getattr(self, "version", 0) + 1000
        for _ in range(3):
            if self.g.evaluate("!!document.querySelector('dialog[open], #panel.open, .aim:not([hidden])')"):
                self.g.keyboard.press("Escape")
                self.g.wait_for_timeout(120)
        self.still(s.view(me))
        self.g.wait_for_timeout(300)
        self.sent.clear()
        self.taps = 0
        return s

    def tap(self, where, **more):
        at = self.g.locator(where, **more).first if isinstance(where, str) else where.first
        at.click()
        self.taps += 1
        self.g.wait_for_timeout(420)
        return at

    def panel(self, tab):
        """From the table: on a phone behind one button, on a wide screen in the bar."""
        if self.w < 900:
            self.tap("#nav-table")
            if tab != "players":
                self.tap(f"#tab-{tab}")
        else:
            self.tap(f"#nav-{tab}")

    def toast(self):
        return self.g.locator("#toast").inner_text()

    def line(self, name):
        return self.g.locator("#set-host .set", has=self.g.locator("b", has_text=name))


def chips(p):
    g, s = p.g, p.fresh()
    t, cleo = s.t, s.ids[1]
    name = t.people[cleo].name
    p.tap(".seat .spot >> nth=1")
    p.need(g.locator(".aim .manage").inner_text().startswith(f"Manage {name}"), "a player's box has no Manage")
    p.fits(".aim", 3, "seat")
    for i in (2, 3, 1):  # wherever they sit, the box leaves your cards and the buttons free
        g.locator(".seat .spot").nth(i).click()
        g.wait_for_timeout(60)
        p.need(g.evaluate("()=>{const b=document.querySelector('.aim').getBoundingClientRect(),a=document.querySelector('.bar').getBoundingClientRect();return b.bottom<=a.top+1&&![...document.querySelectorAll('.card.mine')].map(e=>e.getBoundingClientRect()).some(r=>r.left<b.right&&r.right>b.left&&r.top+r.height/2<b.bottom&&r.bottom>b.top)}"), f"the box of seat {i} lies on your cards or the buttons")
    p.tap(".aim .manage")
    row = g.locator(".person", has_text=name)
    p.need(row.locator(".tools").is_visible() and row.locator(".tools").evaluate(SEEN), "Manage does not show the tools of that player")
    p.need(g.locator(".tools:visible").count() == 1, "more than one player is open")
    p.fits("#panel", 4, "manage")
    p.tap(row.get_by_role("button", name="Chips", exact=True))
    p.fits("dialog[open]", 3, "add")
    p.need(g.locator("dialog[open] input:focus").get_attribute("aria-label") == "Chips" and g.evaluate("getSelection().toString()||document.activeElement.selectionEnd-document.activeElement.selectionStart") in (5, "1,000"), "the amount is not ready to be typed over")
    p.tap("dialog[open] .btn.white")
    p.need(p.taps <= 4, f"adding chips takes {p.taps} taps")
    p.need([ONLY(m) for m in p.sent if m["type"] == "add_stack"] == [{"type": "add_stack", "person": cleo, "amount": 1000}], f"Add sends {p.sent}")
    p.need(p.toast() == f"{name} gets 1,000 after this hand.", f"after Add it says {p.toast()!r}")
    p.need("+1,000 next hand" in row.locator(".who").inner_text(), f"the row says {row.inner_text()!r}")
    p.fits("#panel", 4, "added")
    p.told["add chips"] = p.taps
    p.tap(row.get_by_role("button", name="Chips", exact=True))
    p.need("+1,000 next hand" in g.locator("dialog[open]").inner_text(), "what waits is not in the box")
    p.fits("dialog[open]", 3, "waits")
    p.tap("dialog[open] .link")
    p.need(not t.adding and "next hand" not in row.locator(".who").inner_text(), "taken back, and it still waits")
    # A total: second, starts from what is there, and says so.
    p.tap(row.get_by_role("button", name="Chips", exact=True))
    p.tap("dialog[open] label", has_text="Set to")
    had = g.locator("dialog[open] input[type=text]").input_value()
    p.need(had == f"{next(x for x in s.view()['people'] if x['id'] == cleo)['stack']:,}".replace(",", "") or had.replace(",", "") == str(next(x for x in s.view()["people"] if x["id"] == cleo)["stack"]), f"Set to starts at {had}")
    g.fill("dialog[open] input[type=text]", "700")
    p.shot("set-to")
    p.tap("dialog[open] .btn.white")
    p.need(p.toast() == f"{name} has 700 after this hand." and "700 next hand" in row.locator(".who").inner_text(), f"after Set: {p.toast()!r}, {row.inner_text()!r}")
    # The line opens and closes at the name and at the chips, the eye does not.
    other = g.locator(".person", has_text=t.people[s.ids[2]].name)
    for where in (".who b", ".num"):
        p.tap(other.locator(where))
        p.need(other.locator(".tools").is_visible(), f"{where} does not open the line")
        p.tap(other.locator(where))
        p.need(not other.locator(".tools").is_visible(), f"{where} does not close the line")
    p.tap(other.locator(".mutes"))
    p.need(not other.locator(".tools").is_visible(), "the eye opens the line")
    # Past a limit of their own: said, not done.
    t.command(cleo, {"type": "bankroll", "limit": 1500}, s.now)
    p.push()
    p.tap(row.get_by_role("button", name="Chips", exact=True))
    p.tap("dialog[open] .btn.white")
    p.need(f"past the limit {name} set" in g.locator("dialog[open] .error").inner_text(), "past their limit: " + g.locator("dialog[open] .error").inner_text())
    # No throwing, emotes or flips: the seat still leads there, at once. A player gets nothing.
    s = p.fresh(throws=False, flips=False, openface=False)
    p.tap(".seat .spot >> nth=1")
    p.need(g.locator(".person .tools:visible").count() == 1, "with nothing else to do there a seat does not lead to Players")
    s = p.fresh()
    s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now)
    p.push()
    g.wait_for_timeout(200)
    p.tap(".seat .spot >> nth=2")
    p.need(not g.locator(".aim .manage").is_visible(), "a player is offered Manage")


def settings(p):
    g = p.g
    for id, kind in PRESETS.items():  # the blinds and the time, in three taps at every kind of table, and nothing to scroll for on a phone that stands
        for line in ("Blinds", "Time to act"):
            s = p.fresh(**kind["settings"])
            p.panel("settings")
            seen = p.line(line).first.evaluate(SEEN)
            p.need(seen or p.h < 600, f"{id}: {line} is below the fold")
            p.tap(p.line(line))
            p.need(p.taps <= 3 and g.locator("#set-form").is_visible(), f"{id}: {line} takes {p.taps} taps")
        p.told[f"{id}, blinds or time"] = p.taps
    s = p.fresh()
    t = s.t
    # Time to act and the blinds: without Advanced, and without scrolling on a phone that stands.
    p.panel("settings")
    p.need(g.locator("#set-host .block").first.locator(".set:visible > b").evaluate_all("L=>L.map(b=>b.firstChild.textContent)")[:3] == ["Blinds", "Buy-in", "Time to act"], "the first lines of the host are others")
    p.shot("host")
    p.tap(p.line("Time to act"))
    p.fits("#panel", 4, "time")
    p.told["time to act, page"] = p.taps
    g.locator("#set-form").get_by_label("Time to act").select_option(label="1 min")
    p.save()
    p.need(t.new_settings.get("act_seconds") == 60 and "1 min" in p.line("Time to act").inner_text(), f"1 min: {t.new_settings}")
    # Advanced comes into view when it opens.
    p.tap("#set-host summary")
    g.wait_for_timeout(700)
    top = g.evaluate("(()=>{const v=document.querySelector('#view-settings').getBoundingClientRect(),r=document.querySelector('#set-host summary').getBoundingClientRect();return [r.top-v.top,v.height]})()")
    p.need(0 <= top[0] < top[1] * .4, f"Advanced opens {top[0]:.0f} px down of {top[1]:.0f}")
    p.shot("advanced")
    p.need("Rebuys without asking you" in p.line("Credit line").inner_text(), "the credit line says " + p.line("Credit line").inner_text())
    # What random games and games in order leave no room for: grey, and why.
    for choice, draw, grey in (("random", "game", ["Bomb pots", "Dice bombs", "Double board", "Blackjack and baccarat"]), ("random", "all", ["Double board", "Blackjack and baccarat"]), ("off", "game", ["Bomb pots", "Dice bombs", "Blackjack and baccarat"]), ("hand", "game", [])):
        t.command(t.host, {"type": "settings", "choice": choice, "draw": draw, "bomb": 5, "double": True, "house": True}, s.now)
        p.push()
        g.wait_for_timeout(200)
        got = g.locator("#set-host .set.barred:visible > b").evaluate_all("L=>L.map(b=>[b.firstChild.textContent,b.lastChild.textContent])")
        p.need([x for x, _ in got] == grey and all("dealer" in why for _, why in got), f"{choice}, {draw}: grey are {got}")
        p.need(all(p.line(x).first.is_visible() for x in ("Bomb pots", "Dice bombs", "Double board", "Blackjack and baccarat")), f"{choice}, {draw}: something is gone")
        g.locator("#set-host h3", has_text="The deal").evaluate("e=>e.scrollIntoView({block:'start'})")
        p.shot(f"grey-{choice}-{draw}")
        p.need(all(g.evaluate("(n)=>{const r=[...document.querySelectorAll('#set-host .set.barred')].find(e=>e.querySelector('b').firstChild.textContent===n);return (r.matches('button')?r:r.querySelector('input,select')).disabled}", x) for x in grey), f"{choice}: a grey line still works")
    # The list of games itself.
    p.fresh(side="stand", side_amount=50, hot_streak=10)
    p.panel("settings")
    p.tap(p.line("Games tonight"))
    first = g.locator("#view-games .gl")
    p.need(first.evaluate("(e)=>{const v=e.closest('.view').getBoundingClientRect(),r=e.getBoundingClientRect();return r.top<v.bottom-60&&r.top>=v.top}"), "Games tonight does not show the list")
    p.shot("games-list")
    p.told["games tonight"] = p.taps
    # From the name of the game to the blinds.
    s = p.fresh()
    p.tap("#game")
    p.fits("dialog[open]", 3, "next-game")
    p.tap("dialog[open] .link", has_text="blinds")
    p.need(not g.locator("dialog[open]").count() and g.locator("#set-form .blinds").is_visible(), "no way from the name of the game to the blinds")
    p.tap("#set-form .blinds button", has_text="1/2")
    p.need(s.t.new_settings.get("stakes", {}).get("big_blind") == 2, f"1/2 sets {s.t.new_settings}")
    p.told["blinds"] = p.taps


def extras(p):
    """What is on, from Games: each line opens its own setting, and Back is where one was."""
    g, s = p.g, p.fresh(side="stand", side_amount=50, bounty_card=20, bomb=5, bomb_dice="both", double=True, house=True, straddle=True, red_black=True, rake=5, ofc="on")
    p.panel("games")
    rows = g.locator("#view-games button.set.go.about:visible")
    names = rows.evaluate_all("L=>L.map(b=>b.querySelector('b').firstChild.textContent)")
    p.need(len(names) >= 10, f"only {names} lead somewhere")
    p.shot("on-tonight")
    for name in names:
        row = g.locator("#view-games button.set.go.about", has=g.locator("b", has_text=name)).first
        row.scroll_into_view_if_needed()
        was = g.locator("#view-games").evaluate("e=>e.scrollTop")
        p.tap(row)
        p.need(g.locator("#view-settings .page").is_visible(), f"{name}: opens nothing")
        words = g.locator("#view-settings .page").inner_text()
        p.need({"Stand-up": "Squid or stand-up", "Rake": "Rake", "Bomb pots": "Bomb pots", "Open-face Chinese": "What a point is worth"}.get(name, name) in words, f"{name}: opens {words[:80]!r}")
        if name in ("Stand-up", "Red or black", "Double board", "Blackjack and baccarat"):
            p.fits("#panel", 4, "visit-" + name.split()[0].lower())
        p.tap("#view-settings .goback")
        now = g.locator("#view-games").evaluate("e=>e.scrollTop")
        p.need(g.locator("#view-games").is_visible() and abs(now - was) < 2, f"{name}: Back leads elsewhere, {was} {now}")
    # A switch there counts, and is back in its place in the list afterwards.
    p.tap(g.locator("#view-games button.set.go.about", has_text="Straddles"))
    g.locator("#view-settings .page").get_by_role("switch").click()
    g.wait_for_timeout(250)
    p.need(s.t.new_settings.get("straddle") is False, f"the switch there sets {s.t.new_settings}")
    p.tap("#view-settings .goback")
    p.tap("#nav-settings" if p.w >= 900 else "#tab-settings")
    p.need(not g.locator("#view-settings .page").is_visible() and g.locator("#set-host .set", has_text="Straddles").count() == 1, "the line is not back in the list")


def waits(p):
    """Stand-up on and off: what Save says, and the notice about who it waits for."""
    g, s = p.g, p.fresh()
    p.panel("settings")
    p.tap(p.line("Extras"))
    p.tap("#set-form .seg label", has_text="Stand-up")
    p.save()
    p.taps += 1
    p.told["stand-up on"] = p.taps
    p.need(p.toast() == "Saved. Starts when everybody says yes.", f"after Save: {p.toast()!r}")
    g.keyboard.press("Escape")
    g.wait_for_timeout(300)
    while s.t.hand:
        s.act("fold")
    p.still(s.view())
    g.wait_for_timeout(300)
    note = g.locator("#notices .notice >> visible=true").first
    p.need("Stand-up waits for 3" in note.inner_text(), "the notice says " + note.inner_text())
    fits = "e=>[e,...e.querySelectorAll('*')].every(x=>x.scrollWidth<=x.clientWidth+1&&x.scrollHeight<=x.clientHeight+1)"
    p.need(note.evaluate(fits), "the notice is cut")
    p.shot("waits-for")
    g.wait_for_timeout(450)
    p.tap(note.get_by_role("button", name="Stand-up waits for 3"))
    p.need(all(s.t.people[i].name in g.locator("dialog[open]").inner_text() for i in s.ids[1:]), "a tap does not say who")
    p.fits("dialog[open]", 3, "waits-who")
    g.keyboard.press("Escape")
    for i in s.ids[1:3]:
        s.t.command(i, {"type": "side_answer", "terms": s.t._my_sides(s.t.people[i])[0]["terms"], "ok": False}, s.now)
    p.push()
    g.wait_for_timeout(600)
    p.need("Stand-up does not start: 2 not in" in note.inner_text() and note.evaluate(fits), "with two not in: " + note.inner_text())
    p.shot("not-in")
    p.taps = 0
    p.panel("settings")
    p.tap(p.line("Extras"))
    p.tap("#set-form .seg label", has_text="Off")
    p.save()
    p.taps += 1
    p.told["stand-up off"] = p.taps
    p.need("everybody" not in p.toast() and s.t.side == "off", f"off says {p.toast()!r}, {s.t.side}")


def turn(p):
    """Your turn comes while the panel is open: nothing in it moves, and the way back is in reach."""
    g = p.g
    if p.w >= 900:
        return
    for tab in ("players", "settings", "games"):
        s = p.fresh()
        while s.who() == s.ids[0]:
            s.passive()
        p.still(s.view())
        p.panel(tab)
        where = "[...document.querySelectorAll('#panel :is(.view:not([hidden]) *,.tabs *)')].filter(e=>e.checkVisibility()).filter(e=>!e.matches('.num,.who,.who *')).map(e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round).join()}).join(' ')"  # a stack that a bet comes off is narrower
        was = g.evaluate(where)
        while s.who() != s.ids[0]:
            s.passive()
        p.push()
        g.wait_for_timeout(1500)
        p.need(g.locator("#panel .turn").is_visible(), f"{tab}: no way back when it is your turn")
        p.need(g.evaluate(where) == was, f"{tab}: things move when your turn comes")
        r = g.locator("#panel .turn").bounding_box()
        p.need(r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["width"] <= p.w and r["y"] + r["height"] <= p.h and r["height"] >= 43, f"{tab}: the way back is at {r}")
        p.need(g.evaluate("([x,y])=>document.elementFromPoint(x,y).matches('.turn')", [r["x"] + r["width"] / 2, r["y"] + r["height"] / 2]), f"{tab}: something lies over the way back")
        p.shot(f"turn-{tab}")
        p.tap("#panel .turn")
        p.need(not g.locator("#panel.open").count(), f"{tab}: it does not lead back")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="out/host")
    a.add_argument("--size")
    a.add_argument("--only", choices=["chips", "settings", "extras", "waits", "turn"])
    a.add_argument("--workers", help="one page at a time anyway")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else [f"{w}x{h}" for w, h in FIVE]:
            told = {}
            for part in [globals()[a.only]] if a.only else [chips, settings, extras, waits, turn]:
                p = Host(pw, size, a.out, int(size.split("x")[0]) < 1000)
                p.told = told
                p.g.set_default_timeout(8000)
                try:
                    part(p)
                except Exception as e:  # noqa: BLE001  the other parts still tell something
                    p.shot(f"stopped-{part.__name__}")
                    p.bad.append(f"{size} {part.__name__} stopped: {str(e)[:500]}")
                bad += p.end()
            print(size, "taps from the table:", told, flush=True)
    print(*bad, sep="\n")
    print(f"{len(bad)} problems, pictures in {a.out}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
