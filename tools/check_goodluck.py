"""Good luck for an all-in, on the real page: first in the choice while a card is to come, a tap on the seat, the clover that drifts there, and what it must not cover.
  ~/code/games/games/venv/bin/python tools/check_goodluck.py [--only SIZE] [--out DIR]   Pictures in ~/data/mixed-games/shots/goodluck"""
import argparse
import sys
from pathlib import Path

from check_table import MORE, SIZES, Browser, Sim, sync_playwright

FIVE = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)}
SIZES.update(FIVE)
ORDER = "[...document.querySelectorAll('.talkbar .moods button')].map(e=>e.ariaLabel)"
# The clover: is it whole, and does its middle lie on anything that has to be read?
CLOVER = """()=>{const R=e=>e.getBoundingClientRect(),e=document.querySelector('.wished');if(!e)return null;const r=R(e),k=r.width*.08,out=[];
  for(const x of document.querySelectorAll('.stage .card.up,.stage .card.mine,.pot:not(.off) span,.chips:not(.ghost) svg,.amt,.seat:not(.empty) .plate,.msg.on span,.bar,.pills')){const t=R(x);if(t.width&&Math.min(r.right-k,t.right)-Math.max(r.left+k,t.left)>1.5&&Math.min(r.bottom-k,t.bottom)-Math.max(r.top+k,t.top)>1.5)out.push(x.className.baseVal??x.className)}
  return{size:r.width,hit:out,off:r.left<0||r.right>innerWidth||r.top<0||r.bottom>innerHeight}}"""


def shove(game="nlhe", n=4):
    """One is all in; the others have not said anything."""
    s = Sim(n, game, stacks=[2000] * n)
    while s.t.hand.legal().get("raise") is None or s.who() == s.ids[0]: s.passive()
    who = s.ids.index(s.who()); before = s.view(); q = s.t.hand.legal()["raise"]; s.act(q["kind"], amount=q["max"])
    return s, who, before


def check(pw, size, out):
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900); g, ev, bad = p.g, p.g.evaluate, []
    need = lambda ok, what: ok or bad.append(f"{size}: {what}")
    shot = lambda x: g.screenshot(path=f"{out}/{size}-{x}.png")
    emotes = lambda: [{k: m[k] for k in ("emote", "person") if k in m} for m in p.sent if m["type"] == "emote"]
    spot = lambda i: ev("i=>document.querySelectorAll('.seat .spot')[i].click()", i)

    # nobody all in: the last, and no line at a seat
    s = p.sim = Sim(4); p.still(s.view()); g.keyboard.press("q"); g.wait_for_timeout(200); usual = ev(ORDER)
    need(len(usual) == 15 and usual[-1] == "Good luck", f"the usual order is {usual}"); shot("usual")
    # it opened before the all-in: nothing moves under a finger. Closed and opened again it is first, and the others follow as they were
    s, who, before = shove(); s.version = 1000; before["version"] = 900; p.sim = s; p.still(before); g.wait_for_timeout(100); p.push(); g.wait_for_timeout(2200)
    need(ev(ORDER) == usual, "the order changes while the choice is open")
    g.keyboard.press("Escape"); g.keyboard.press("q"); g.wait_for_timeout(200); need(ev(ORDER) == ["Good luck", *usual[:-1]], f"all in, and the order is {ev(ORDER)}"); shot("first")
    g.keyboard.press("1"); g.wait_for_timeout(500); need(emotes() == [{"emote": "luck"}], f"Q then 1 sends {emotes()}"); need(not ev(CLOVER), "a clover without somebody to get it"); shot("own")
    need(ev("document.querySelector('.mood span')?.textContent") == "Maya: Good luck", "it does not come up at your seat"); g.wait_for_timeout(1800)

    # the tap at the one who is all in, the button on top, and the clover
    p.sent.clear(); spot(who); g.wait_for_timeout(150); name = s.t.people[s.ids[who]].name; luck = g.locator(".wish button")
    need(luck.is_visible() and name in luck.inner_text(), "no good luck at the seat"); shot("tap")
    top = ev("(()=>{const r=e=>document.querySelector(e).getBoundingClientRect(),a=r('.wish button'),b=r('.things'),c=r('.aim');return[a.top-b.top,a.left-b.left,a.height,c.left,innerWidth-c.right,c.top,innerHeight-c.bottom]})()")
    need((top[0] < 0 or top[1] < 0) and top[2] >= 40 and min(top[3:]) >= 0, f"it is not the first there, too small or off the screen: {top}")
    g.keyboard.press("Enter"); g.wait_for_timeout(900); shot("drift"); g.wait_for_timeout(700); c = ev(CLOVER); shot("there")
    need(emotes() == [{"emote": "luck", "person": s.ids[who]}] and not g.is_visible(".aim"), f"Enter sends {emotes()}")
    need(c and not c["hit"] and not c["off"] and c["size"] >= 28, f"the clover: {c}"); need(ev("document.querySelector('.mood span')?.textContent") in (None, f"Maya: Good luck, {name}"), "whom it is for is not said")
    g.wait_for_timeout(1500); need(not ev("document.querySelectorAll('.mood').length"), "it stays")
    # others to each other, and to you
    p.emote(2 if who != 2 else 3, "luck", s.ids[0]); g.wait_for_timeout(1500); c = ev(CLOVER); need(c is None or not c["hit"], f"to you: {c}"); shot("to-you"); g.wait_for_timeout(1400)
    # somebody who is not all in: only what was there before
    spot(next(i for i in range(1, 4) if i != who)); g.wait_for_timeout(100); need(g.is_visible(".things") and not luck.is_visible(), "good luck for somebody who is not all in"); g.keyboard.press("Escape")
    # the wait
    p.waits = {"emote": {"ms": 4000, "of": 5000}}; p.emote(1, "wow"); g.keyboard.press("q"); g.keyboard.press("1"); g.wait_for_timeout(200); p.sent.clear(); spot(who); g.wait_for_timeout(200); shot("wait")
    need(ev("document.querySelectorAll('.wish.cooling').length") == 1, "the wait is not shown at the seat"); g.keyboard.press("Enter"); g.wait_for_timeout(100); need(not emotes(), "sent although it has to wait")
    g.keyboard.press("Escape"); p.waits = {}; g.wait_for_timeout(4200)

    # things thrown switched off: beside the flip it is still first there. Where no flip can be asked for the tap has no other meaning, and sends it
    ev("import('/static/looks.js').then(m=>m.setLook('throws',false))"); g.wait_for_timeout(100); spot(who); g.wait_for_timeout(100); need(luck.is_visible() and not g.is_visible(".things"), "no good luck beside the flip"); shot("flip"); g.keyboard.press("Escape")
    v = s.view(); v["you"]["can"].remove("flip_start"); p.still(v); g.wait_for_timeout(100); p.sent.clear(); spot(who); g.wait_for_timeout(200)
    need(emotes() == [{"emote": "luck", "person": s.ids[who]}] and not g.is_visible(".aim"), f"the tap alone sends {emotes()}"); ev("import('/static/looks.js').then(m=>m.setLook('throws',true))"); p.push(); g.wait_for_timeout(2600)

    # the last call and the run-out: the server has finished the hand, the page has not. First until the river is up, then last again
    while s.t.hand and s.t.hand.to_act is not None: s.passive(); p.push(); g.wait_for_timeout(300)
    while s.t.hand and not s.t.hand.done: s.now = max(s.now, s.t.deadline or 0); s.t.tick(s.now); p.push()
    seen = []
    for _ in range(60):
        g.wait_for_timeout(200); g.keyboard.press("q"); seen.append((ev(ORDER)[0] == "Good luck", ev("document.querySelectorAll('.seat.win').length") > 0)); g.keyboard.press("Escape")
        if len(seen) == 12: spot(who); g.wait_for_timeout(100); shot("runout"); p.sent.clear(); g.keyboard.press("Enter"); need(not seen[-1][0] or len(emotes()) == 1, "nothing is sent in the run-out")
        if len(seen) == 19: shot("runout-there")
        if seen[-1][1]: break
    need(seen[2][0] and not seen[-1][0], f"in the run-out it was first {[a for a, _ in seen]}")
    g.wait_for_timeout(2500)

    # hidden, switched off and reduced motion
    s, who, _ = shove(); s.version = 5000; p.sim = s; p.still(s.view()); s.t.throws = False; p.push(); g.wait_for_timeout(200); spot(who); g.wait_for_timeout(100); need(not luck.is_visible(), "off for the table, and still there"); g.keyboard.press("Escape"); s.t.throws = True; p.push()
    p.emote(who, "luck", s.ids[0]); g.wait_for_timeout(200); need(ev("document.querySelectorAll('.mood').length") == 2, "it does not come"); ev("import('/static/looks.js').then(m=>m.setLook('talk',false))"); g.wait_for_timeout(200); need(not ev("document.querySelectorAll('.mood').length"), "switched off, and still there")
    ev("import('/static/looks.js').then(m=>m.setLook('talk',true))"); g.emulate_media(reduced_motion="reduce"); g.wait_for_timeout(100); p.emote(0, "luck", s.ids[who]); g.wait_for_timeout(500)
    need(ev("document.querySelector('.wished svg')?.getAnimations()[0]?.effect.getKeyframes().every(k=>!k.transform)"), "reduced motion moves the clover"); c = ev(CLOVER); need(c and not c["hit"], f"reduced motion: {c}"); shot("calm"); g.emulate_media(reduced_motion="no-preference"); g.wait_for_timeout(2600)

    # a flip: everybody is all in there, and nothing is said about it
    s = p.sim = Sim(4); s.version = 9000; v = s.view(); v["hand"]["kind"] = "flip"; [x.update(all_in=True, stack=0) for x in v["hand"]["players"]]; p.still(v); g.keyboard.press("q"); g.wait_for_timeout(150); need(ev(ORDER)[-1] == "Good luck", "first in a flip")
    bad += p.errs; p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--only"); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/goodluck")); a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True); all_bad = []
    with sync_playwright() as pw:
        for size in FIVE:
            if a.only in (None, size):
                bad = check(pw, size, a.out); all_bad += bad; print(size, f"{len(bad)} problems", *bad, sep="\n  ", flush=True)
    sys.exit(bool(all_bad))
