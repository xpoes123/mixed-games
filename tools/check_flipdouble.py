"""A flip on two boards, on the real page: the switch in the dialog, the question that everybody reads, both boards running out, who won which, and the same again.
  ~/code/games/games/venv/bin/python tools/check_flipdouble.py [--out DIR] [--size 360x560]
Ends with 0 problems. Then look at the pictures. tools/check_flipstack.py runs it too."""
import argparse
import sys
from pathlib import Path

import check_table
from check_table import MEASURE, READY, SAME, SIZES, Browser, Sim, sync_playwright

FOUR = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "1366x768": (1366, 768)}
SIZES.update(FOUR)
check_table.PHONES |= {"360x560", "390x664", "740x360"}
FITS = """()=>{const d=document.querySelector('dialog[open]'),r=d.getBoundingClientRect(),E=[],b=d.querySelector('.boards'),q=b.getBoundingClientRect();if(d.scrollHeight>d.clientHeight+1)E.push('scrolls by '+(d.scrollHeight-d.clientHeight));if(d.scrollWidth>d.clientWidth)E.push('too wide');if(r.top<0||r.bottom>innerHeight+1)E.push('off the screen');
  if(b.offsetWidth){if(q.height<34)E.push('the switch is '+q.height+' high');for(const e of [...d.querySelectorAll('h2,.flips span,.stacks p,.stacks label,.again,.game,form>p,.field')]){if(!e.offsetWidth)continue;let t=e.getBoundingClientRect();if(e.matches('p,h2')){const n=document.createRange();n.selectNodeContents(e);t=n.getBoundingClientRect()}if(Math.min(t.right,q.right)-Math.max(t.left,q.left)>1&&Math.min(t.bottom,q.bottom)-Math.max(t.top,q.top)>4)E.push('the switch lies on '+e.textContent)}}
  const g=d.querySelector('.game');if(g&&g.scrollWidth>g.clientWidth+1)E.push('cut: '+g.textContent);return E}"""
HEIGHT = "document.querySelector('dialog[open]').getBoundingClientRect().height"


def play(pw, name, out, game, vote=False, of=False, cents=False, scoop=False):
    """One flip from the dialog to the button for the same again. `vote`: it is not the host who asks. `of`: for a stack, with side pots."""
    k, bad = 100 if cents else 1, []
    p = Browser(pw, name); g, ev = p.g, p.g.evaluate
    stacks = [2000 * k, 1240 * k, 800 * k, 3150 * k, 450 * k, 1000 * k]
    s = p.sim = Sim(6, stacks=stacks, cents=cents, blinds=(10 * k, 20 * k))
    s.t.games = [x for x in READY if x != "teamplo"] if game != "nlhe" else ["nlhe"]
    tag = f"{name}-2b-{game}{'-vote' * vote}{'-stack' * of}{'-cents' * cents}{'-scoop' * scoop}"
    need = lambda ok, why: ok or bad.append(f"{game}{' vote' * vote}{' stack' * of}: {why}")
    shot = lambda n: g.screenshot(path=f"{out}/{tag}-{n}.png")
    msg = lambda: ev("document.querySelector('.msg.on')?.textContent||''").replace("\xa0", " ")
    def settled(when):
        v = s.view(); [need(False, f"{when}: {x}") for x in ev(SAME, v) + ev(MEASURE, v)]
    if vote: s.t.command(s.ids[0], {"type": "transfer", "person": s.ids[1]}, s.now)
    s.t.double = False  # the host has two boards off for hands: a flip does not ask for that
    while s.t.hand: s.act("fold")
    s.now = s.t.own_until + .1; p.still(s.view())

    g.keyboard.press("Shift+F"); g.wait_for_timeout(400)
    on = "document.querySelector('dialog[open] .switch')"
    need(ev(f"!!{on}.offsetWidth&&!{on}.checked"), "the switch is not there, or on at first"); [need(False, "dialog: " + x) for x in ev(FITS)]
    if game != "nlhe":  # one that cannot have two boards has no switch, and what was chosen stays for the next
        g.click("dialog[open] .switch"); pick(g, "tesseract"); need(not ev(f"!!{on}.offsetWidth") and "×2" not in g.inner_text("dialog[open] .game"), "a switch for a game that cannot")
        pick(g, game); need(ev(f"!!{on}.offsetWidth&&{on}.checked"), "the switch forgets"); g.click("dialog[open] .switch")
    if of: g.locator("dialog[open] .stacks label").nth(1).click()
    was = ev(HEIGHT); shot("0-off"); g.click("dialog[open] .switch"); g.wait_for_timeout(200)
    need(ev(HEIGHT) <= was + 1, f"the dialog grows from {was} to {ev(HEIGHT)}"); [need(False, "dialog, on: " + x) for x in ev(FITS)]
    need("each board wins half" in g.inner_text("dialog[open] form > p"), "the dialog does not say what it means"); shot("1-on")
    if not of:
        g.locator("dialog[open] .flips label", has_text="Other").click(); g.wait_for_timeout(100); [need(False, "dialog, own amount: " + x) for x in ev(FITS)]; shot("2-other")
        g.locator("dialog[open] .flips label").nth(1).click()
    p.sent.clear(); g.locator("dialog[open] form .btn.white").click(); g.wait_for_timeout(400)
    m = p.sent[-1] if p.sent else {}; need(m.get("type") == "flip_start" and m.get("double") is True and m.get("game") == (None if game == "nlhe" else game), f"sends {m}")
    if s.t.flip["deadline"] is None: s.t.tick(s.now); p.push()
    toast = ev("document.querySelector('#toast').textContent"); need(not vote or "double board" in toast, "the word about it: " + toast)
    g.wait_for_timeout(600); s.now += 4; p.push(); g.wait_for_timeout(500); say = msg()
    need("double board" in say and "flip" in say.lower(), "the question: " + say); need(game == "random" and "a random game, double board" in say or game != "random" and ", double board" in say, "the question has no game: " + say); settled("asked"); shot("3-asked")
    if g.is_visible(".join"): g.keyboard.press("1"); g.wait_for_timeout(200)
    # Somebody else's, as it reads for who is asked.
    amount, words = s.t.flip["amount"], {"type": "flip_start", "amount": s.t.flip["amount"], "double": True, **({"game": game} if game != "nlhe" else {})}
    s.t.command(s.t.host, {"type": "flip_cancel"}, s.now); s.t.flip_hands = 0; p.push(); g.wait_for_timeout(2500)
    s.t.command(s.ids[5], {**words, **({"of": s.ids[1]} if of else {})}, s.now); s.t.tick(s.now); s.now += 1; p.push(); g.wait_for_timeout(600); say = msg()
    need(", double board?" in say and g.is_visible(".join") and g.is_visible(".pass"), "their question: " + say); settled("theirs"); shot("4-theirs"); need(ev("document.querySelector('.live,[aria-live]')&&1") == 1, "nothing is read out")
    for i in range(6):
        if s.t.flip and s.t.flip["answers"].get(s.ids[i]) is None and i != 4: s.t.command(s.ids[i], {"type": "flip_join", "yes": True, "amount": amount}, s.now)
    if s.t.flip: s.t.command(s.ids[4], {"type": "flip_join", "yes": False}, s.now)
    for _ in range(20):
        if (s.view()["hand"] or {}).get("kind") == "flip": break
        p.catch_up(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
    p.push(); h = s.view()["hand"]; need(h.get("double") is True and h["name"].endswith(", double board"), "it has one board")
    held, words = [], []  # what is said at the end
    for i in range(320):
        t = msg(); t in words or words.append(t)
        if i in (12, 24, 34, 44, 54): shot(f"5-run{i}")
        if any(x in t.lower() for x in ("top", "left", "bottom", "right")) and t not in held: held.append(t); g.wait_for_timeout(300); shot(f"6-part{len(held)}")
        if g.is_visible(".seat.win") and i > 60 and not s.t.hand: break
        g.wait_for_timeout(100)
        while s.t.hand and s.t.hand.waiting == "throw" and i > 60: s.now = s.t.next_event(s.now); s.t.tick(s.now); p.push()
    g.wait_for_timeout(400); settled("won"); shot("7-won"); sides = ("left", "right") if any("left: " in t.lower() for t in held) else ("top", "bottom")  # Random may draw a game with a left and a right board
    for x in sides: need(any(x in t.lower() for t in held), f"nobody is said to win the {x} board: {held}")
    wins = {w["seat"] for w in s.view()["hand"]["wins"]}; last = msg(); need(("scoop" in last) == (len(wins) == 1), f"at the end it says {last}, winners {len(wins)}"); print(f"     {name} {game}: {held} / {last}", flush=True)
    if game in ("nlhe", "omahabac"):  # in Hands it is a flip on two boards, and both lie there
        g.keyboard.press("h"); [g.wait_for_timeout(200) for _ in range(20) if "flip" not in (text := g.inner_text("#review").lower())]; need("flip, double board" in text, "Hands does not say it"); shot("9-hands")
        g.keyboard.press("h"); g.wait_for_timeout(400)
    want = {"amount": s.t.history[-1]["each"], "game": s.t.history[-1]["game"], "double": True}
    if s.t.people[s.ids[0]].stack:
        need(g.is_visible(".again"), "no button for the same again"); p.sent.clear(); g.keyboard.press("Shift+F"); g.wait_for_timeout(400)
        if not vote:  # who may only propose has the button, and Shift F says how long to wait
            again = g.locator("dialog[open] .again"); need(again.count() and ("×2" in again.inner_text() or "double board" in again.inner_text()), "again does not say two boards"); [need(False, "dialog with again: " + x) for x in ev(FITS)]; shot("8-again"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
        if g.is_visible(".again"): g.click(".again"); g.wait_for_timeout(300); m = p.sent[-1] if p.sent else {}; need({x: m.get(x) for x in want} == want and s.t.flip and s.t.flip["double"], f"again sends {m}, not {want}")
    bad += ["page error: " + e for e in p.errs]; p.b.close()
    return [f"double: {x}" for x in bad]


def pick(g, game):
    g.click("dialog[open] .game"); g.wait_for_timeout(100)
    if game == "random": g.locator("dialog[open] .games button", has_text="Random").first.click()
    else:
        if not g.locator(f"dialog[open] .tile[data-id={game}]").count(): g.click("dialog[open] .allgames"); g.wait_for_timeout(100)
        g.locator(f"dialog[open] .tile[data-id={game}]").first.click()
    g.wait_for_timeout(150)
    if g.get_by_role("button", name="Take this game").is_visible(): g.get_by_role("button", name="Take this game").click(); g.wait_for_timeout(100)


JOBS = [("nlhe", {}), ("plo", {"of": True}), ("random", {"vote": True}), ("tictac", {"vote": True, "of": True}), ("omahabac", {}), ("plo8", {"cents": True}), ("crayfish", {})]


def double(pw, name, out, jobs=JOBS):
    return [x for game, m in jobs for x in play(pw, name, out, game, **m)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/flip2")); ap.add_argument("--size", choices=FOUR); ap.add_argument("--games")
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); total = 0
    with sync_playwright() as pw:
        for name in [o.size] if o.size else FOUR:
            for game, m in JOBS:
                if o.games and game not in o.games.split(","): continue
                bad = play(pw, name, o.out, game, **m); total += len(bad)
                print(("FAIL " if bad else "ok   ") + f"{name} {game}", *bad, sep="\n       " if bad else "", flush=True)
    print(f"{total} problems, pictures in {o.out}"); sys.exit(bool(total))
