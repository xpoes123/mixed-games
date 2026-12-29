"""Everything on at once, on the real page: a merge can break two features only where they meet, and their own checks do not see that.
  ~/code/games/games/venv/bin/python tools/check_together.py [--out DIR] [--size NAME] [--only all flip back]
all: rake, squid, bounty card, hot streak and bombs: the line on the felt on arrival and after each change, menu, settings, rules, hands, ledger, settle up.
flip: a flip for a stack, with rake and everybody's "always twice".   back: coming back with chips where there is a credit line, seen by both sides.
The hand history of such a table: tools/check_history.py --all-on. Get 0 problems, then LOOK at the pictures. A new feature that a table can have goes in ON and LINE."""
import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import MEASURE, SAME, Browser, SeatRequest, Sim, digest, parse  # noqa: E402  also puts Playwright and the server's packages in reach
from check_auction import CHECK as LOTS  # noqa: E402  what must be true while bids and picks are open
from playwright.sync_api import sync_playwright  # noqa: E402

ON = {"rake": 5, "rake_cap": 30, "bounty_card": 25, "hot_streak": 10, "side": "squid", "side_amount": 20, "squids": 8, "choice": "hand", "bomb": 3, "credit": 5000, "run_twice": "ask"}
OFF = {"rake": 0, "bounty_card": 0, "hot_streak": 0, "side": "off"}
LINE = {"rake": "Rake", "bounty_card": "Bounty card", "hot_streak": "Hot streak", "side": "Squid"}
GAMES = ["nlhe", "plo", "drawmabacc", "pass49", "auctionplo", "crayfish"]


def line(on):
    """What stands under the name of the game, worked out a second time."""
    L = [LINE[k] for k in ("side", "bounty_card", "hot_streak", "bounty", "rake") if k in on]
    return ", ".join([x if not i else x[0].lower() + x[1:] for i, x in enumerate(L[:2])]) + (f" +{len(L) - 2}" if len(L) > 2 else "")


def table(**kw):
    """Everything set by the host between two hands, then the next hand."""
    s = Sim(6, **kw)
    while s.t.hand: s.act("fold")
    s.t.command(s.t.host, {"type": "settings", **ON, "games": GAMES}, s.now); s.all_in()
    return s


def deal(s, game="nlhe", bomb=False, last=True):
    for on in (False, True) if last else (): s.t.command(s.t.host, {"type": "last_round", "on": on}, s.now)  # it runs all along, and starts over so that it does not end the check
    for _ in range(60):
        if s.t.hand: return
        if s.t.choosing: s.t.command(s.t.choosing["person"], {"type": "choose_game", "game": game, "bomb": bomb}, s.now)
        s.now = max(s.now + 1, s.t.next_at or 0); s.t.tick(s.now)
    raise SystemExit("no next hand: " + s.t.status)


def check(size, out, part):
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, size); g, ev = p.g, p.g.evaluate
        g.set_default_timeout(8000)
        shot = lambda what: g.screenshot(path=f"{out}/{size}-{part}-{what}.png")
        words = lambda q: re.sub(r"[\s\xa0]+", " ", ev("q=>document.querySelector(q)?.innerText||''", q).replace("\u2060", "")).strip()
        def settled(when, s):
            v = s.view(); bad.extend(f"{when}: {x}" for x in {re.sub(r" by \d+x\d+$", "", x) for x in ev(SAME, v) + ev(MEASURE, v) if not (s.t.choosing and "active plate" in x)})  # whoever is choosing is lit too
        def fits(when):
            wide = ev("()=>[...document.querySelectorAll('dialog[open],#panel .view:not([hidden]),#panel td,#panel th,dialog[open] li,dialog[open] summary')].filter(e=>e.getClientRects().length&&e.scrollWidth>e.clientWidth+1).map(e=>e.textContent.slice(0,40))")
            need(not wide, f"{when}: wider than its place: {wide}")
        host = lambda s, **m: (s.t.command(s.t.host, m, s.now), m["type"] == "settings" and s.all_in())
        def shut():
            for _ in range(2): g.keyboard.press("Escape"); g.wait_for_timeout(200)
        try:
            {"all": everything, "flip": flip, "back": back}[part](p, g, ev, need, shot, words, settled, fits, host, shut)
        except Exception as e:  # noqa: BLE001
            shot("STOPPED"); bad.append(f"stopped: {type(e).__name__} {str(e)[:300]}")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return bad


def everything(p, g, ev, need, shot, words, settled, fits, host, shut):
    s = p.sim = table(); s.t.tick(s.now); narrow = p.w < p.h  # the upright table
    deal(s, last=False); s.version = 100; p.still(s.view()); g.wait_for_timeout(300)  # the last round takes the place of this line
    need(line(ON) in words("#game small"), f"on arrival: {words('#game small')!r}, not {line(ON)!r}"); shot("arrival")
    # Each of them goes, and comes back: the line names what is left.
    left = dict(ON)
    for k in list(LINE) + ["bounty_card", "rake", "side"]:
        left.pop(k) if k in left else left.update({k: ON[k]})
        while s.t.hand: s.act("fold")  # what the host changes in a hand counts from the next one, and is said there
        host(s, type="settings", **{**OFF, **{x: left[x] for x in left if x in OFF}}); deal(s, last=False); p.push(); g.wait_for_timeout(2000)
        want = line(left)
        for _ in range(60):  # first it says which game was chosen
            if want in words("#game small"): break
            g.wait_for_timeout(100)
        need(want in words("#game small"), f"with {[x for x in LINE if x in left]}: {words('#game small')!r}, not {want!r}"); shot("without-" + "-".join(x for x in LINE if x not in left))
    while s.t.hand: s.act("fold")
    host(s, type="settings", **{k: ON[k] for k in (*OFF, "side_amount", "squids", "rake_cap")}); deal(s); p.still(s.view()); g.wait_for_timeout(300); need("more hands" in words("#game small"), "the last round is not named")
    # The rules behind the name of the game, and the host's form.
    g.locator("#game").click(); g.wait_for_timeout(400); fits("menu"); shot("menu"); shut()
    g.keyboard.press("w"); g.wait_for_timeout(400); said = words("dialog[open]")
    for x in ("Rake, 5%, up to 30", "Bounty card, 25", "Hot streak, 10", "Squid, 20", "Bomb pot"): need(x in said, f"the rules do not name {x!r}")
    for x in ("Rake", "Bounty card", "Hot streak", "Squid"): g.locator("dialog[open] summary", has_text=x).click(); g.wait_for_timeout(120); fits("rules of " + x); shot("rules-" + x.replace(" ", "-").lower())
    shut(); p.setting(); g.wait_for_timeout(200); fits("settings"); shot("settings")
    shown = ev("Object.fromEntries([...document.querySelectorAll('#set-host button.set')].filter(e=>e.checkVisibility()).map(e=>[e.querySelector('b').firstChild.textContent,e.lastChild.textContent]))"); need({"Extras": "Squid, bounty card +2", "Rake": "5%, up to 30"}.items() <= shown.items(), f"the host's lines show {shown}"); shut()
    lots = lambda when: need(not (bad := ev(LOTS)["errors"]), f"{when}: {bad}")
    # Hands played through: plain, a bomb pot, and three parts. The seats, the chips and the ledger agree at each end.
    for n, (game, bomb) in enumerate((("nlhe", False), ("nlhe", True), ("plo", True), ("drawmabacc", False), ("pass49", False), ("auctionplo", False), ("auctionplo", True), ("crayfish", False), ("crayfish", True), ("nlhe", False))):
        while s.t.hand: s.passive()
        deal(s, game, bomb); p.still(s.view()); g.wait_for_timeout(2700); lots("bids") if game == "auctionplo" else settled(f"{game} dealt", s); shot(f"hand-{n}-dealt"); before = None
        if game == "pass49":  # everybody picks at once, then the cards travel
            while not s.t.hand.to_pass: s.passive()
            p.still(s.view()); g.wait_for_timeout(500); settled("a pass", s); shot("pass"); s.passive(); p.push(); g.wait_for_timeout(900); settled("one is ready", s); shot("pass-ready")
            while s.t.hand.to_pass: s.passive()
            p.push(); g.wait_for_timeout(4600); settled("passed", s); shot("passed")
        if game == "auctionplo":  # everybody bids at once, then they pick in turn, and all of it is over before the betting
            t = s.t; need(t.hand.waiting == "bids", "no auction"); bids = iter((40, 0, 25, 60, 0, 10))
            for seat in list(t.hand.unsaid()): t.command(t.dealt[seat], {"type": "bid", "hand": t.hand_id, "amount": next(bids)}, s.now)
            p.push(); g.wait_for_timeout(1800); lots("bids open"); shot(f"hand-{n}-bids")
            while t.hand.waiting != "look": s.now = max(s.now, t.next_event(s.now)); t.tick(s.now); p.push(); g.wait_for_timeout(700)
            g.wait_for_timeout(300); lots("picks open"); shot(f"hand-{n}-picks"); s.now = t.deadline; t.tick(s.now); p.push(); g.wait_for_timeout(3000); settled("after the auction", s); shot(f"hand-{n}-play")
        while s.t.hand: before = s.view(); s.passive()
        p.still(before); g.wait_for_timeout(200); p.push(); at = time.time(); g.wait_for_timeout(1000)
        still_out = lambda: [x for x in ev(SAME, s.view()) if "stack" in x]
        for _ in range(300):  # the pot, then what the side games pay
            if words(".pot").startswith("Rake") and not ev("!!document.querySelector('.telling')") and not still_out(): break
            g.wait_for_timeout(100)
        need(time.time() - at < s.t.next_at - s.now + 1.5, f"{game}: the end takes {time.time() - at:.1f} s, the next hand comes after {s.t.next_at - s.now:.1f} s")
        g.wait_for_timeout(1500); shot(f"hand-{n}-end"); v = s.view(); settled(f"{game} end", s)
        need(v["hand"]["rake"] > 0 and words(".pot") == f"Rake {v['hand']['rake']}", f"{game}: the place of the pot says {words('.pot')!r}, the rake is {v['hand']['rake']}")
        need(sum(r["net"] for r in v["ledger"]) == 0, f"{game}: the ledger adds up to {sum(r['net'] for r in v['ledger'])}")
    p.still(s.view()); g.keyboard.press("l"); g.wait_for_timeout(450); fits("ledger"); rows = [r.split("\n") for r in g.locator("#panel tbody tr").all_inner_texts()]; shot("ledger")
    need(rows[-1][0].startswith("Rake"), f"the last line of the ledger: {rows[-1]}")
    g.locator("button:has-text('Settle up')").first.click(); g.wait_for_timeout(400); fits("settle up"); said = words("dialog[open]"); shot("settle")
    v = s.view(); lose, get = -sum(r["net"] for r in v["ledger"] if r["net"] < 0), sum(r["net"] for r in v["ledger"] if r["net"] > 0)
    need("the rake" in said and lose == get, f"settle up: {said[:200]}, {lose} and {get}"); shut()


def flip(p, g, ev, need, shot, words, settled, fits, host, shut):
    s = p.sim = table(stacks=[2000, 1240, 800, 3150, 450, 1000]); t = s.t; deal(s); s.version = 100
    for i in s.ids: t.command(i, {"type": "runs", "always": "twice"}, s.now)
    p.still(s.view()); g.wait_for_timeout(4800)
    of, whole = s.ids[1], lambda: sum(r["net"] for r in s.view()["ledger"])
    g.keyboard.press("Shift+F"); g.wait_for_timeout(400); fits("dialog"); g.locator("dialog[open] .stacks label").nth(1).click(); shot("dialog"); g.keyboard.press("Enter"); g.wait_for_timeout(350); settled("asked for in a hand", s); shot("later")
    while t.hand: s.act("fold") if t._actor().id != of or not t.hand.legal()["check"] else s.passive()
    t.tick(s.now); p.push(); g.wait_for_timeout(3600)
    for _ in range(20):
        if t.flip and t.flip["deadline"]: break
        s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
    p.push(); g.wait_for_timeout(500); settled("the question", s); need("stack" in words(".msg") and g.is_visible(".join"), "the question: " + words(".msg")); shot("question")
    for i in s.ids:
        if t.flip and i not in t.flip["answers"]: t.command(i, {"type": "flip_join", "yes": True}, s.now)
    for _ in range(20):
        if (s.view()["hand"] or {}).get("kind") == "flip": break
        s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
    p.push(); h = s.view()["hand"]; need(h["kind"] == "flip", "no flip was dealt"); g.wait_for_timeout(3000); shot("cards"); g.wait_for_timeout(20000); settled("the flip's end", s); shot("end")
    need(not h.get("rake") and not words(".pot").startswith("Rake"), f"a rake of {h.get('rake')} from a flip, {words('.pot')!r}"); need(whole() == 0, f"the ledger adds up to {whole()}")
    need(not len(h.get("boards") or []) == 2, "a flip was run twice")
    # The next hand is all in before the flop: nobody is asked, it runs twice, and the rake comes from it.
    for i in s.ids:
        if t.people[i].stack < 900: t.command(t.host, {"type": "set_stack", "person": i, "stack": 1500}, s.now)
    deal(s); p.push(); g.wait_for_timeout(1500)
    for _ in range(12):
        if not t.hand or t.hand.waiting: break
        q = t.hand.legal(); s.act(q["raise"]["kind"], amount=q["raise"]["max"]) if q["raise"] else s.passive()
    for _ in range(20):
        if not t.hand: break
        need(not t.asked or None not in t.asked.values(), "somebody is still asked about twice"); s.now = max(s.now + 1, t.next_event(s.now) or 0); t.tick(s.now)
    p.push(); g.wait_for_timeout(800); shot("twice"); at = time.time(); h = s.view()["hand"]; need(len(h.get("boards") or []) == 2 and h["rake"] == 30, f"all in: rake {h.get('rake')}, twice {[e['type'] for e in h['log']][-4:]}")
    while time.time() - at < 45 and (not words(".pot").startswith("Rake") or ev("!!document.querySelector('.telling')")): g.wait_for_timeout(200)
    g.wait_for_timeout(1800); settled("twice, the end", s); need(words(".pot") == "Rake 30", f"after two runs the pot's place says {words('.pot')!r}"); shot("twice-end"); need(whole() == 0, f"the ledger adds up to {whole()}")


def back(p, g, ev, need, shot, words, settled, fits, host, shut):
    s = p.sim = table(stacks=[2000, 1240, 2000, 2000, 2000, 2000]); t, who = s.t, s.ids[1]; deal(s); s.version = 100
    while t.hand: s.act("fold")
    name = t.people[who].name; t.command(who, {"type": "leave"}, s.now); p.still(s.view())
    has = next(x["stack"] for x in t.gone if x["person"] == who) - t.aside.get(who, 0)  # their part in the squid round stays in it
    need(has < 1240, "nothing was set aside for the squid round")
    # Their own page. It has no seat, so the answer of the server is put there.
    q = g.context.browser.new_context(viewport=g.viewport_size, device_scale_factor=1).new_page()
    # The browser's files come from the first page's routes.
    q.route("**/*", p._file); q.route("**/api/**", lambda r: r.fulfill(json=t.status_for(digest("1"), s.now))); q.goto("http://table.test/t/" + "x" * 16); q.wait_for_timeout(700)
    if q.locator("#gate button:visible", has_text="Take a seat").count(): q.locator("#gate button:visible", has_text="Take a seat").first.click(); q.wait_for_timeout(200)
    q.evaluate("document.getElementById('ask-more').open=true"); text = q.locator("#gate").inner_text(); need(f"You come back with {has:,}" in text, "their page does not name the chips"); need(not q.locator("#ask [name=stack]").is_visible(), "their page asks for a buy-in"); need(q.locator("#ask [name=limit]").is_visible(), "their page has no limit"); q.screenshot(path=f"{OUT}/{SIZE}-back-their-page.png"); q.close()
    t.request(digest("1"), parse(SeatRequest, {"name": name, "limit": 4000}), None, s.now); p.push(); g.wait_for_timeout(500)
    need(f"{name} is back with {has:,}, what they left with" in words("#notices"), "the host reads " + words("#notices")); shot("notice")
    g.keyboard.press("p"); g.wait_for_timeout(450); fits("request"); card = g.locator(".request"); need(f"Comes back with the {has:,}" in card.inner_text() and card.get_by_label("Chips").is_disabled() and card.get_by_label("Chips").input_value() == f"{has:,}", "the request: " + card.inner_text()); shot("request")
    card.get_by_role("button", name="Approve").click(); g.wait_for_timeout(300); shut()
    me = next(i for i in t.people if t.people[i].name == name)  # what the squid round holds of them is theirs in the ledger, not in front of them
    v = s.view(); mine = next(x for x in v["ledger"] if x["name"] == name); need((mine["bought_in"], mine["stack"], mine["left"]) == (1240, has + t.aside.get(me, 0), False), f"their line: {mine}"); need(sum(r["net"] for r in v["ledger"]) == 0, "the ledger does not add up"); deal(s); p.still(s.view()); g.wait_for_timeout(2700); settled("seated again", s)
    # Broke, they buy in again by themselves up to the line, past it somebody is asked.
    
    while t.hand: s.act("fold")
    host(s, type="set_stack", person=me, stack=1)
    t.command(me, {"type": "rebuy", "amount": 2000}, s.now); p.push(); g.wait_for_timeout(300); need("more chips" not in words("#notices"), "asked for a rebuy within the credit line: " + words("#notices")); shot("within")
    g.keyboard.press("l"); g.wait_for_timeout(400); fits("ledger"); shot("ledger"); shut(); need(sum(r["net"] for r in s.view()["ledger"]) == 0, "the ledger does not add up after the rebuy")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/together")); a.add_argument("--size", nargs="*", default=["low-phone", "iphone", "sideways", "portrait", "wide"]); a.add_argument("--only", nargs="*", default=["all", "flip", "back"])
    a = a.parse_args(); OUT = a.out; Path(OUT).mkdir(parents=True, exist_ok=True); total = 0
    for SIZE in a.size:
        for part in a.only:
            found = check(SIZE, OUT, part); total += len(found); print("FAIL" if found else "ok  ", SIZE, part, *["\n      " + x for x in found], flush=True)
    print(f"{total} problems, pictures in {OUT}"); sys.exit(bool(total))
