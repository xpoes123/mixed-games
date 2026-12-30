"""A flip for somebody's whole stack, on the real page: the dialog, the way in from a seat, the question with its number, and side pots. And one on two boards: check_flipdouble.py.
  ~/code/games/games/venv/bin/python tools/check_flipstack.py [--out DIR] [--size 360x560]
Ends with 0 problems. Then look at the pictures."""
import argparse
import re
import sys
from pathlib import Path

import check_flipdouble
import check_table
import check_watch
from check_table import FLIPS, MEASURE, READY, SAME, SIZES, Browser, Sim, sync_playwright
from poker.games import FAMILY

FIVE = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)}
SIZES.update(FIVE)
check_table.PHONES |= {"360x560", "390x664", "740x360"}
LONG = ["Wilhelmina Overstreet", "Maximiliana Fairweather", "Bartholomew Longname", "Christopherson Abernathy", "Konstantin Wolfeschlegel", "Alexandrina Featherstone"]
LONG = [n[:20].strip() for n in LONG]
FITS = """()=>{const d=document.querySelector('dialog[open]'),r=d.getBoundingClientRect(),E=[];if(d.scrollHeight>d.clientHeight+1)E.push('scrolls by '+(d.scrollHeight-d.clientHeight));if(d.scrollWidth>d.clientWidth)E.push('too wide');
  if(r.top<0||r.bottom>innerHeight+1)E.push('off the screen');for(const e of d.querySelectorAll('.flips span,.stacks span,.btn,button.tile,.mix-rows button')){const b=e.getBoundingClientRect();if(b.height&&b.height<40)E.push('small: '+e.textContent)}
  for(const e of d.querySelectorAll('.stacks small,.flips span,.tile b,.game b'))if(e.scrollWidth>e.clientWidth+1)E.push('cut: '+e.textContent);return E}"""
CELLS = "[...document.querySelectorAll('dialog[open] .stacks label')].map(e=>[e.querySelector('b').textContent,e.querySelector('small').textContent,e.querySelector('input').checked,e.querySelector('input').disabled])"


def check(pw, name, out, mode):
    """mode: "vote" for somebody who is not the host, "host", "cents", "bb"."""
    bad, was = [], check_table.NAMES
    need = lambda ok, why: ok or bad.append(why)
    check_table.NAMES = LONG if mode in ("vote", "cents") else was
    try:
        cents, k = mode == "cents", 100 if mode == "cents" else 1
        p = Browser(pw, name, unit="bb" if mode == "bb" else "chips")
        g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(6, stacks=[2000 * k + 25 * cents, 1240 * k + 50 * cents, 800 * k, 3150 * k, 450 * k, 1000 * k], cents=cents, blinds=(10 * k, 20 * k))
    finally:
        check_table.NAMES = was
    many, game = mode in ("vote", "cents"), {"vote": "tictacbacc", "cents": "random"}.get(mode)  # these tables have every game, and one is picked
    if many: s.t.games = list(READY)
    first = lambda n: n.split()[0] if len(n) > 12 else n
    names = [s.t.people[i].name for i in s.ids]
    shot = lambda n: g.screenshot(path=f"{out}/{name}-{mode}-{n}.png")
    msg = lambda: ev("document.querySelector('.msg.on')?.textContent||''").replace("\xa0", " ")
    names_of = lambda found: {re.sub(r" by \d+x\d+$", "", x) for x in found}
    def settled(when, known=()):  # known: what the word about a plain flip lies on as well, on phones
        v = s.view(); bad.extend(f"{when}: {x}" for x in names_of(ev(SAME, v) + ev(MEASURE, v)) - set(known))
    def fits(when): bad.extend(f"{when}: {x}" for x in ev(FITS))
    does = lambda i, type, **m: (p.catch_up(), s.t.command(s.ids[i], {"type": type, **m}, s.now), s.t.tick(s.now), p.push(), g.wait_for_timeout(250))
    vote = mode in ("vote", "cents")
    if vote: s.t.command(s.ids[0], {"type": "transfer", "person": s.ids[1]}, s.now)
    s.act("fold"); p.still(s.view())

    # The game: what comes without a choice first, Omaha opens into its numbers of cards, and it goes back by itself.
    if many:
        on, grid = "document.querySelector('dialog[open] .game b').textContent", "[...document.querySelectorAll('dialog[open] .tile b')].map(e=>e.textContent)"
        g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(ev(on) == "Hold'em", "the game at first: " + ev(on)); g.click("dialog[open] .game"); g.wait_for_timeout(100); fits("games"); shot("g-games"); g.click("dialog[open] .allgames"); fits("all-games")
        L = ev(grid); need(L[0] == "Hold'em" and len(L) == len({FAMILY.get(x, x) for x in READY}) and ev("document.querySelector('dialog[open] .tile[aria-pressed=true]').querySelector('b').textContent") == "Hold'em", f"the games: {L}")
        g.locator("dialog[open] .tile[data-id=plo5],dialog[open] .tile[data-id=plo6],dialog[open] .tile[data-id=plo]").first.click(); g.click("dialog[open] .game"); g.click("dialog[open] [data-t=plo6]"); g.wait_for_timeout(100); fits("cards"); shot("g-cards"); g.get_by_role("button", name="Take this game").click(); g.wait_for_timeout(100)
        need(ev(on) == "PLO6" and g.is_visible("dialog[open] .flips"), "after a number of cards: " + ev(on)); g.keyboard.press("Escape"); g.wait_for_timeout(200)
    else: g.keyboard.press("Shift+F"); g.wait_for_timeout(300); need(not ev("!!document.querySelector('dialog[open] .game')"), "a choice of one game"); g.keyboard.press("Escape"); g.wait_for_timeout(200)

    # The dialog: the amounts as before, the stacks below them, and none of those chosen by itself.
    g.keyboard.press("Shift+F"); g.wait_for_timeout(400); fits("dialog"); shot("0-dialog")
    cells = ev(CELLS); need(len(cells) == 6 and cells[0][0] == "My stack" and not any(c[2] for c in cells) and not any(c[3] for c in cells[1:]), f"the stacks: {cells}")
    need([c[0] for c in cells[1:]] == names[1:], f"the names: {cells}"); need(ev(FLIPS)[4], "no amount is chosen"); need(not g.is_visible("dialog[open] .again"), "a flip again before the first")
    g.locator("dialog[open] .flips label", has_text="Other").click(); fits("dialog with an own amount"); shot("1-other")
    g.locator("dialog[open] .stacks label").nth(1).click(); need(ev(CELLS)[1][2] and ev(FLIPS)[4:] in ([None], []), f"one tap: {ev(CELLS)} {ev(FLIPS)}"); fits("a stack chosen"); shot("2-stack")
    has = next(x["stack"] for x in s.view()["people"] if x["id"] == s.ids[1]); need(cells[1][1].replace(",", "").replace(".", "") == str(has) or cents, f"another number: {cells[1]} {has}")
    # The number moves on with the hand while the dialog is open.
    while s.t._actor().id != s.ids[1] and s.t.hand: s.passive()
    if s.t.hand and s.t._actor().id == s.ids[1]: s.act("raise", amount=200 * k); p.push(); g.wait_for_timeout(1200); need(ev(CELLS)[1][1] != cells[1][1], "the number stands still")
    g.keyboard.press("Escape"); g.wait_for_timeout(200); need(not p.sent, f"looking at it sends {p.sent}")

    # From a seat: a button away from the things, which only opens the dialog.
    if s.t._actor() and s.t._actor().id == s.ids[0]: s.act("fold"); p.push(); g.wait_for_timeout(600)
    spot = g.locator(".seat .spot").nth(3); spot.click(); g.wait_for_timeout(150); shot("3-seat")
    r = ev("(()=>{const a=document.querySelector('.aim').getBoundingClientRect(),b=document.querySelector('.aim .stack').getBoundingClientRect(),t=document.querySelector('.bar').getBoundingClientRect();return{in:a.left>=0&&a.right<=innerWidth&&a.top>=0&&a.bottom<=t.top+1,h:b.height}})()")
    need(r["in"] and r["h"] >= 40, f"the choice at a seat: {r}")
    g.click(".aim .stack"); g.wait_for_timeout(400); need(ev(CELLS)[3][2] and not p.sent, f"from a seat: {ev(CELLS)} {p.sent}"); need(ev("document.activeElement.checked") is True, "the keys are not on the chosen stack"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
    spot.click(); g.wait_for_timeout(100); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(ev(CELLS)[3][2] and not g.is_visible(".aim"), "Shift F at a seat does not choose it")
    g.keyboard.press("Escape"); g.wait_for_timeout(200)

    # Started in a hand: who, and what they have now. Then the question, with the number of after the hand.
    s.t.command(s.ids[2], {"type": "flip_start", "amount": 500 * k}, s.now); p.push(); g.wait_for_timeout(350); v = s.view(); plain = names_of(ev(SAME, v) + ev(MEASURE, v))
    s.t.command(s.t.host, {"type": "flip_cancel"}, s.now); s.t.flip_hands = 0; p.push(); g.wait_for_timeout(2600)
    g.keyboard.press("Shift+F"); g.wait_for_timeout(300); g.locator("dialog[open] .stacks label").nth(1).click()
    if many: g.click("dialog[open] .game"); g.click("dialog[open] .games button%s" % (":has-text('Random')" if game == "random" else f"[data-id={game}]")); g.wait_for_timeout(100); need(ev(CELLS)[1][2], "picking a game forgets the stack"); shot("g-picked")
    g.keyboard.press("Enter"); g.wait_for_timeout(350); word = msg(); settled("who, later", plain); g.wait_for_timeout(2100)
    m = p.sent[-1] if p.sent else {}; need(m.get("type") == "flip_start" and m.get("of") == s.ids[1] and m.get("game") == game, f"sends {m}")
    called = {"tictacbacc": "Tic Tac Draw Bacc", "random": "a random game"}.get(game, ""); f = called and called + " "
    tell = ev("document.querySelector('#toast').textContent"); need(tell == f"Flip for {names[1]}'s stack{' proposed' * bool(vote)}. Asked after this hand." and (not f or word == f"For {first(names[1])}'s stack, {called}"), f"the word about it: {tell} {word}"); settled("later", plain); shot("4-later")
    p.sent.clear()
    while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[1] or not s.t.hand.legal()["check"] else s.passive()
    s.t.tick(s.now); p.push(); g.wait_for_timeout(3600); s.now += 3; p.push(); g.wait_for_timeout(400)
    v = s.view()["flip"]; need(v and v["amount"] == s.t.people[s.ids[1]].stack and v["in"] == [], f"the question: {v}")
    need(g.is_visible(".join") and g.is_visible(".pass") and not g.is_visible(".unflip"), "I am not asked"); say = msg()
    need(re.match((r"Your flip" + "," * bool(f) if vote else "Flip") + rf" {f}for {re.escape(first(names[1]))}'s stack, [\d,.]+( BB)? each\?", say), "the question says: " + say); settled("asked"); shot("5-ask")
    g.keyboard.press("1"); g.wait_for_timeout(300); need(p.sent and p.sent[-1].get("yes") is True and p.sent[-1].get("amount") == v["share"], f"yes sends {p.sent}")
    need(g.is_visible(".unflip") is vote, "taking it back"); settled("in"); shot("6-in")
    for i in (2, 3, 4): does(i, "flip_join", yes=True)
    for i in (5, 1):
        if s.t.flip: does(i, "flip_join", yes=False)
    for _ in range(20):
        if (s.view()["hand"] or {}).get("kind") == "flip": break
        p.catch_up(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
    p.push(); hand = s.view()["hand"]; need(hand["game"] == game or game == "random" or not many and hand["game"] == "nlhe", "dealt in " + hand["game"]); need(len({e["amount"] for e in hand["log"] if e["type"] == "ante"}) == 3, "no side pots")
    top = max(e["amount"] for e in hand["log"] if e["type"] == "ante"); g.wait_for_timeout(1500)
    title = ev("document.querySelector('#game').textContent"); need(title.replace(",", "").startswith(f"Flip for {top // 100 if cents else top}"), "the title: " + title); g.wait_for_timeout(1800); shot("7-cards")
    g.wait_for_timeout(22000 if many else 16000); settled("won"); shot("8-won")

    # Once more the same: a button after it, together with Sit out, and the first line of the dialog.
    if not s.t.people[s.ids[0]].stack: s.t.command(s.t.host, {"type": "set_stack", "person": s.ids[0], "stack": 400 * k}, s.now); p.push(); g.wait_for_timeout(300)
    want = {"amount": top, "game": hand["game"]}; need(g.is_visible(".again") and g.is_visible(".sit"), "the button for the same again"); p.sent.clear(); shot("b-again")
    if vote:  # not the host: another flip than the same again waits for an orbit
        toast = lambda: ev("document.querySelector('#toast').textContent"); n = s.t.flip_hands; words = f"Flip in {n} hands"
        g.keyboard.press("Shift+F"); g.wait_for_timeout(300); need(n >= 3 and not ev("!!document.querySelector('dialog[open]')") and toast().startswith(words + ". After a flip"), f"Shift F says: {toast()}"); shot("w-key"); g.wait_for_timeout(3500)
        g.keyboard.press("p"); g.wait_for_timeout(500); QUICK = "[...document.querySelectorAll('.quickrow .btn')].filter(e=>e.offsetWidth).map(e=>{const r=e.getBoundingClientRect();return[r.x,r.y,r.width,r.height]})"
        b = g.locator(".quickrow .btn.waits"); need(b.inner_text() == words, "the button says " + b.inner_text()); at = ev(QUICK); shot("w-panel")
        need(ev("(()=>{const e=document.querySelector('.quickrow .waits'),r=document.createRange();r.selectNodeContents(e);const t=r.getBoundingClientRect(),b=e.getBoundingClientRect();return t.left>=b.left&&t.right<=b.right&&t.top>=b.top&&t.bottom<=b.bottom})()"), "the words do not fit the button")
        b.click(); g.wait_for_timeout(300); need(toast().startswith(words + ". After a flip") and not p.sent, f"a tap says: {toast()} {p.sent}"); shot("w-tap")
        s.t.flip_hands = 1; p.push(); g.wait_for_timeout(200); need(b.inner_text() == "Flip in 1 hand", "one hand: " + b.inner_text())
        s.t.flip_hands = 0; p.push(); g.wait_for_timeout(200); need(ev(QUICK) == at and b.count() == 0, f"the row moves: {at} {ev(QUICK)}"); g.keyboard.press("p"); g.wait_for_timeout(3500)
    g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(g.is_visible("dialog[open] .again"), "flip again in the dialog"); fits("dialog with a flip again"); shot("c-again")
    if vote: need(not any(c[2] for c in ev(CELLS)) and ev(FLIPS)[4], "a stack is chosen first")
    g.locator("dialog[open] .flips label", has_text="Other").click(); fits("the same with an own amount"); g.keyboard.press("Escape"); g.wait_for_timeout(200); need(not p.sent, f"looking at it sends {p.sent}")
    if not vote: g.click(".again"); g.wait_for_timeout(300); m = p.sent[-1] if p.sent else {}; need(m.get("type") == "flip_start" and {x: m.get(x) for x in want} == want and s.t.flip and not g.is_visible(".again"), f"again sends {m}, not {want}"); s.t.command(s.t.host, {"type": "flip_cancel"}, s.now)
    s.t.flip_hands = 0; p.push(); g.wait_for_timeout(2600)  # what is said about it goes away

    # Somebody else's, for their own stack: what it takes from me is on the button. Then they have nothing left.
    s.t.flip_hands = 0; p.sent.clear()
    s.t.command(s.t.host, {"type": "set_stack", "person": s.ids[0], "stack": 137 * k}, s.now); s.t.command(s.t.host, {"type": "set_stack", "person": s.ids[5], "stack": 2600 * k}, s.now)
    does(5, "flip_start", of=s.ids[5], amount=2600 * k, **({"game": game} if many else {})); s.now += 5; p.push(); g.wait_for_timeout(400)
    want = first(names[5]) + f": flip {f}for their stack"; need(msg().startswith(want), "their own stack: " + msg()); need("137" in g.inner_text(".join") or mode == "bb", "the button: " + g.inner_text(".join")); settled("short"); need("all I have" in g.inner_text(".join"), "the button does not say it is everything"); shot("9-short")
    if not vote: # the host may let it go on without a majority
        need("or you" in msg(), "the host is not told their yes is enough: " + msg()); g.keyboard.press("Shift+F"); g.wait_for_timeout(300); shot("d-approve"); fits("approve"); g.locator("dialog[open] .btn.white").click(); g.wait_for_timeout(300)
        need(p.sent[-1]["type"] == "flip_ok" and s.t.flip["ok"] and "needs" not in msg(), f"approving it: {p.sent[-1]} {msg()}")
    does(s.ids.index(s.t.host), "flip_cancel"); g.wait_for_timeout(2500); s.t.flip_hands = 0
    p.catch_up()
    for _ in range(20):
        if s.t.hand: break
        s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
    need(s.t.hand.game == "nlhe", "the next hand is " + s.t.hand.game)
    p.push(); g.wait_for_timeout(2500); i = next(i for i in range(1, 6) if s.t._in_hand(s.t.people[s.ids[i]])); does(0, "flip_start", of=s.ids[i], amount=5); g.wait_for_timeout(3200)
    s.t.command(s.ids[i], {"type": "leave"}, s.now)
    while s.t.hand: s.passive() if s.t.hand.legal()["check"] else s.act("fold")
    s.t.tick(s.now); p.push(); [msg().startswith("No flip") or g.wait_for_timeout(100) for _ in range(60)]
    need(msg() == f"No flip: {names[i]} has left", "why there is none: " + msg()); shot("a-none")
    bad += ["page error: " + e for e in p.errs]; p.b.close()
    return bad


def let(pw, name, out):
    """Somebody proposes one, and the host lets them flip without being in it: from their seat, with fewer chips than it takes, with none, as the co-host, and as a host who only watches."""
    bad, was = [], check_table.NAMES
    for who in ("host", "short", "broke", "cohost", "watching"):
        check_table.NAMES = LONG
        try: s = Sim(6, stacks=[2000, 1240, 800, 3150, 450, 2000], blinds=(10, 20))
        finally: check_table.NAMES = was
        t, me = s.t, s.ids[0]
        p = Browser(pw, name, status="watching" if who == "watching" else "member"); g, ev = p.g, p.g.evaluate; p.sim = s
        need = lambda ok, why: ok or bad.append(f"let {who}: {why}")  # noqa: B023
        does = lambda i, type, **m: (p.catch_up(), t.command(s.ids[i], {"type": type, **m}, s.now), t.tick(s.now), p.push(), g.wait_for_timeout(250))  # noqa: B023
        while t.hand: s.act("fold")
        if who in ("short", "broke"): t.command(me, {"type": "set_stack", "person": me, "stack": 137 if who == "short" else 0}, s.now)
        if who == "cohost": t.command(me, {"type": "cohost", "person": s.ids[1]}, s.now); t.command(me, {"type": "transfer", "person": s.ids[1]}, s.now); t.command(s.ids[1], {"type": "cohost", "person": me}, s.now)
        if who == "watching":
            t.command(me, {"type": "watch"}, s.now); s.ids[0] = s.seen_by = t.host; t.set_online(t.host, True, s.now); s.view = lambda: check_watch.view(s)  # noqa: B023
            does_it = t.command; t.command = lambda i, m, now: (t.watch_command if i in t.watchers else does_it)(i, m, now)  # noqa: B023
        shown = lambda: [x.replace("\n", "") for x in g.locator(".pills button:visible").evaluate_all("L=>L.map(e=>[...e.childNodes].filter(x=>x.nodeName!='KBD').map(x=>x.textContent).join(''))")]  # noqa: B023
        msg = lambda: ev("document.querySelector('.msg.on')?.textContent||''").replace("\xa0", " ")  # noqa: B023
        def ok(when, want):
            v = s.view(); need(shown() == want, f"{when}: the buttons are {shown()}")  # noqa: B023
            for x in ev(MEASURE, v) + ev(SAME, v): bad.append(f"let {who} {when}: {x}")  # noqa: B023
            for x in ev("""()=>{const E=[],B=[...document.querySelectorAll('.pills button')].filter(e=>e.offsetWidth),m=document.querySelector('.msg.on span')?.getBoundingClientRect();for(const e of B){const r=e.getBoundingClientRect();
              if(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)E.push('cut: '+e.textContent);if(r.left<0||r.right>innerWidth||r.bottom>innerHeight)E.push('off the screen: '+e.textContent);if(r.height<40)E.push('low: '+e.textContent);
              for(const q of [...document.querySelectorAll('.seat:not(.empty) .plate,.stage>.card')].map(x=>x.getBoundingClientRect()).concat(m||[]))if(q.width&&Math.min(q.right,r.right)-Math.max(q.left,r.left)>2&&Math.min(q.bottom,r.bottom)-Math.max(q.top,r.top)>2)E.push(e.textContent+' covers something')}return E}"""): bad.append(f"let {who} {when}: {x}")  # noqa: B023
            g.screenshot(path=f"{out}/{name}-let-{who}-{when}.png")  # noqa: B023
        p.still(s.view()); g.wait_for_timeout(300)
        def ask():
            t.flip_hands = 0; does(5, "flip_start", amount=1000); s.now += 3; t.tick(s.now); p.push(); g.wait_for_timeout(500)  # noqa: B023
        ask()
        if who in ("host", "short", "cohost"): want = ["Flip for 137, all I have" if who == "short" else "Flip for 1,000", "Not this one", "Let them flip"]
        else: want = ["Call it off", "Let them flip"]
        need("or you" in msg(), "the question: " + msg()); ok("asked", want)
        p.sent.clear()
        if who == "short": b = g.locator(".letflip").bounding_box(); g.mouse.dblclick(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)  # what comes in its place is not pressed too
        else: g.keyboard.press("3")
        g.keyboard.press("3"); g.wait_for_timeout(300)  # and a second press
        need([m["type"] for m in p.sent] == ["flip_ok"] and p.sent[0].get("out") is True and t.flip and t.flip["ok"] and s.ids[0] not in t._flip_in(), f"sent {p.sent}")
        need(not {"Let them flip", "Not this one", "Call it off"} & set(shown()) and "one more" in msg() and (who == "watching" or not t.people[me].sitting_out), f"after it: {shown()} {msg()}"); g.screenshot(path=f"{out}/{name}-let-{who}-done.png")
        for i in (1, 2): does(i, "flip_join", yes=True)
        t.command(t.host, {"type": "flip_cancel"}, s.now); p.push(); g.wait_for_timeout(2600)
        # Theirs, taken back as the button is pressed: a word on the table and no error.
        ask(); need(shown() == want, f"a second one: {shown()}"); p.catch_up(); t.command(s.ids[5], {"type": "flip_cancel"}, s.now); p.sent.clear(); g.keyboard.press("3"); g.wait_for_timeout(400)
        need(p.sent and p.sent[-1]["type"] == "flip_ok", "nothing sent"); p.push(); g.wait_for_timeout(400)
        need("took the flip back" in msg() and "did not go through" not in msg() and "Let them flip" not in shown(), f"taken back: {msg()} {shown()}"); g.screenshot(path=f"{out}/{name}-let-{who}-back.png")
        if want[0] == "Call it off":
            g.wait_for_timeout(2600); ask(); g.keyboard.press("2"); g.wait_for_timeout(300); need(not t.flip and "The flip is off" in msg(), "key 2: " + msg())
        bad += [f"let {who}: page error: {e}" for e in p.errs if "no_flip" not in e]; p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/flipstack")); ap.add_argument("--size", choices=FIVE); ap.add_argument("--mode", choices=("vote", "host", "cents", "bb", "let", "double"))
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); total = 0
    with sync_playwright() as pw:
        for name in [o.size] if o.size else FIVE:
            for mode in [o.mode] if o.mode else ("vote", "host", "let", *(["double"] if name in check_flipdouble.FOUR else [])) if name != "390x664" else ("vote", "host", "cents", "bb", "let", "double"):
                bad = let(pw, name, o.out) if mode == "let" else check_flipdouble.double(pw, name, o.out) if mode == "double" else check(pw, name, o.out, mode); total += len(bad)
                print(("FAIL " if bad else "ok   ") + f"{name} {mode}", *bad, sep="\n       " if bad else "", flush=True)
    print(f"{total} problems, pictures in {o.out}"); sys.exit(bool(total))
