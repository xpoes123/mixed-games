"""Emotes at the seats: from every seat at once, in the most crowded moments, at five sizes. Each has to be there, whole and large enough, and on nothing that has to be read.
  ~/code/games/games/venv/bin/python tools/check_emotes.py [--only SIZE] [--out DIR] [--quick]   Pictures in ~/data/mixed-games/shots/emotes/v2"""
import argparse
import itertools
import json
import random
import sys
from pathlib import Path

from check_table import MORE, SIZES, Browser, Sim, Two, sync_playwright
from poker.table import Mood
from typing import get_args

MOODS = list(get_args(Mood))
FIVE = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)}
SIZES.update(FIVE)
# What is painted over an emote or under it: anything to be read that its middle (84 percent of its box) touches.
SEEN = """()=>{const st=document.querySelector('.stage'),R=e=>e.getBoundingClientRect(),out=[],text=e=>{const d=document.createRange();d.selectNodeContents(e);const t=d.getBoundingClientRect(),b=R(e),left=Math.max(t.left,b.left),right=Math.min(t.right,b.right);return{left,right,width:Math.max(0,right-left),top:t.top,bottom:t.bottom}};
  const T=[...st.querySelectorAll('.card.up,.card.mine,.chips:not(.ghost) svg,.dealer:not(.off),.side')].map(e=>[e.className.baseVal??e.className,R(e)]).concat([...st.querySelectorAll('.pot:not(.off) span,.amt,.seat:not(.empty) .n,.seat:not(.empty) .st,.tag,.drew,.msg.on span'),...document.querySelectorAll('.made,.bar button,.pills button')].filter(e=>e.textContent&&e.getClientRects().length).map(e=>[(e.className||e.tagName)+' '+e.textContent,text(e)]));
  for(const m of document.querySelectorAll('.mood')){const r=R(m),k=r.width*.08,a={l:r.left+k,r:r.right-k,t:r.top+k,b:r.bottom-k},who=m.querySelector('span').textContent;
    const hit=T.filter(([,t])=>t.width&&Math.min(a.r,t.right)-Math.max(a.l,t.left)>1.5&&Math.min(a.b,t.bottom)-Math.max(a.t,t.top)>1.5).map(x=>x[0]);out.push({who,size:Math.round(r.width),hit,off:r.left<0||r.right>innerWidth||r.top<0||r.bottom>innerHeight})}
  return out}"""


def moments(game):
    """Each later than the one before, as at one table: the page only draws what is newer."""
    for what, s in _moments(game):
        s.version = moments.version = moments.version + 100
        yield what, s


moments.version = 0


def _moments(game):
    s = Sim(6, game=game); yield "first", s
    s = Sim(6, game=game, stacks=[88000] * 6, blinds=(500, 1000))
    for _ in range(9 if game in ("nlhe", "plo") else 14): s.passive() if s.t.hand and not s.t.hand.done else None
    k = s.t.hand and not s.t.hand.done and s.t.hand.legal().get("raise")
    if k: s.act(k["kind"], amount=k["min"]); s.passive(); s.passive()
    yield "bets", s
    s = Sim(6, game=game)
    for _ in range(400):
        if not s.t.hand or s.t.hand.done: break
        s.passive()
    yield "end", s


def check(pw, size, out, games):
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900); g, ev, bad, sizes = p.g, p.g.evaluate, set(), []
    n = itertools.count()
    for game in games:
        for what, s in moments(game):
            p.sim = s; p.still(s.view()); g.wait_for_timeout(250)
            for i in range(6): p.emote(i, MOODS[next(n) % len(MOODS)])
            g.wait_for_timeout(420)
            L = ev(SEEN); tag = f"{size} {game} {what}"
            if len(L) != 6: bad.add(f"{tag}: {len(L)} of 6 emotes")
            for x in L:
                sizes.append((x["size"], what))
                if x["hit"]: bad.add(f"{tag}: {x['who']} over {x['hit']}")
                if x["off"]: bad.add(f"{tag}: {x['who']} is off the screen")
            g.screenshot(path=f"{out}/{size}-{str.__str__(game)}{'-double' if isinstance(game, Two) else ''}-{what}.png")
            g.wait_for_timeout(2000)
            if ev("document.querySelectorAll('.mood').length"): bad.add(f"{tag}: an emote stays")
    for w in ("first", "bets", "end"):
        z = sorted(a for a, b in sizes if b == w); print(f"{size} {w}: {z[0]} to {z[-1]} px, middle {z[len(z) // 2]}") if z else None

    # the choice: two presses, or q and a digit
    s = p.sim = Sim(6, game="nlhe"); s.version = 100_000; p.still(s.view()); g.wait_for_timeout(200); p.sent.clear()
    g.locator("#nav-chat").click() if p.w < 900 else g.keyboard.press("q")
    g.wait_for_timeout(250); g.screenshot(path=f"{out}/{size}-choice.png")
    r = ev("(()=>{const r=document.querySelector('.talkbar').getBoundingClientRect(),b=[...document.querySelectorAll('.talkbar .moods button')].map(e=>e.getBoundingClientRect());return[r.left,r.right,r.bottom,b.length,Math.min(...b.map(x=>x.width)),Math.min(...b.map(x=>x.height))]})()")
    if r[0] < 0 or r[1] > p.w or r[2] > p.h or r[3] != 14 or r[4] < 40 or r[5] < 40: bad.add(f"{size} choice: {r}")
    g.locator(".talkbar .moods button[aria-label=Cooler]").click(); g.wait_for_timeout(250)
    if [m["emote"] for m in p.sent if m["type"] == "emote"] != ["cooler"] or g.is_visible(".talkbar"): bad.add(f"{size}: a press sends {p.sent}")
    if ev("document.querySelectorAll('.mood').length") != 1: bad.add(f"{size}: your own emote is not there")
    g.keyboard.press("q"); g.wait_for_timeout(100)
    if ev("document.querySelector('.talkbar .moods button').ariaLabel") != "Cooler": bad.add(f"{size}: the last one used is not first")
    g.keyboard.press("4"); g.wait_for_timeout(200)
    if p.sent[-1].get("emote") != "tilt": bad.add(f"{size}: key 4 sends {p.sent[-1]}")

    # the wait until the next one: pale, a ring, and a press does nothing
    p.waits = {"emote": {"ms": 8000, "of": 16000}, "throw": {"ms": 8000, "of": 16000}}; ring = "+getComputedStyle(document.querySelector('.cooling')||document.body).getPropertyValue('--full')"
    g.keyboard.press("q"); g.keyboard.press("2"); g.wait_for_timeout(100); g.keyboard.press("q"); g.wait_for_timeout(250); n = len(p.sent); at = ev(ring);
    g.keyboard.press("3"); g.wait_for_timeout(150)
    sent = p.sent[n:]; g.screenshot(path=f"{out}/{size}-wait.png")  # takes seconds on a busy machine
    if sent or not .5 < at < 1 or ev("document.querySelector('#toast')?.checkVisibility()&&document.querySelector('#toast').textContent"): bad.add(f"{size}: the wait, ring at {at}, {sent}")
    g.wait_for_timeout(8000)
    if ev("document.querySelectorAll('.talkbar .cooling,.talkbar [aria-disabled]').length"): bad.add(f"{size}: the wait does not end")
    g.keyboard.press("Escape"); g.locator(".spot:visible").nth(1).click(); g.locator(".things button").first.click(); g.wait_for_timeout(100); g.locator(".spot:visible").nth(1).click(); g.wait_for_timeout(150); g.screenshot(path=f"{out}/{size}-wait-throw.png")
    if not ev("document.querySelectorAll('.things.cooling').length"): bad.add(f"{size}: the wait for throws is not shown")
    g.keyboard.press("Escape"); p.waits = {}; g.wait_for_timeout(8000)

    # sounds: one at a time, quieter in a row, gone when it is your turn, none for who is switched off
    g.wait_for_timeout(20_500); ev("window.played=[]"); heard = lambda: [x.split()[1:] for x in ev("window.played") if x.startswith("mood")]
    p.emote(1, "sus"); p.emote(2, "wow"); g.wait_for_timeout(1300); p.emote(3, "wow"); g.wait_for_timeout(1300); h = heard()
    if [x[0] for x in h] != ["sus", "wow"] or not float(h[1][1]) < float(h[0][1]) <= 1: bad.add(f"{size}: sounds {h}")
    ev("import('/static/sound.js').then(m=>{m.snd.turn();m.mood('wow',.5,performance.now()+100)})"); g.wait_for_timeout(1200)
    if heard() != h: bad.add(f"{size}: a sound together with your turn")
    # a phone six times slower: the sound still keeps time with the movement. What it had to leave out at its start, in ms, is told
    if int(size.split("x")[0]) < 900:
        slow = g.context.new_cdp_session(g); slow.send("Emulation.setCPUThrottlingRate", {"rate": 6})
        p.emote(5, "cry"); g.wait_for_timeout(2600); slow.send("Emulation.setCPUThrottlingRate", {"rate": 1}); slow.detach()
        if [x[0] for x in heard()][len(h):] != ["cry"]: bad.add(f"{size}: no sound on a slow phone")
    print(size, "heard, and left out at the start of each sound:", [f"{x[0]} {x[2]} ms" for x in heard()]); h = heard()
    ev("import('/static/looks.js').then(m=>m.setLook('moods',false))"); g.wait_for_timeout(100); p.emote(4, "wow"); g.wait_for_timeout(900)
    if heard() != h: bad.add(f"{size}: a sound though they are off")
    ev("import('/static/looks.js').then(m=>m.setLook('moods',true))"); g.wait_for_timeout(1500)

    # one person hidden, then the switches
    g.keyboard.press("p"); g.wait_for_timeout(400); g.get_by_label("Hide Leo's emotes, throws and picture").click(); g.wait_for_timeout(200); g.screenshot(path=f"{out}/{size}-hide.png"); g.keyboard.press("Escape"); g.wait_for_timeout(2300)
    p.emote(1, "clown"); p.throw(1, 0, "egg"); p.emote(2, "wow"); g.wait_for_timeout(300)
    if ev("[...document.querySelectorAll('.mood span')].map(e=>e.textContent)") != ["Priya: Wow"] or ev("document.querySelectorAll('.thing,.landed').length"): bad.add(f"{size}: hiding one person")
    s.t.throws = False; p.push(); g.keyboard.press("q"); g.wait_for_timeout(200)
    if g.locator(".talkbar .moods").is_visible(): bad.add(f"{size}: off for the table, and still there")
    g.keyboard.press("Escape"); s.t.throws = True; p.push(); g.emulate_media(reduced_motion="reduce"); g.wait_for_timeout(2200); p.emote(3, "tilt"); g.wait_for_timeout(500)
    if ev("document.querySelector('.mood')?.getAnimations({subtree:true}).length") != 1: bad.add(f"{size}: reduced motion moves")
    bad.update(p.errs); p.b.close()
    return sorted(bad)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--only"); ap.add_argument("--quick", action="store_true"); ap.add_argument("--workers"); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/emotes/v2")); a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True); random.seed(3); all_bad = []
    with sync_playwright() as pw:
        for size in FIVE:
            if a.only in (None, size):
                bad = check(pw, size, a.out, ["nlhe", "tictac"] if a.quick else ["nlhe", "plo6", "tictac", "tictacbacc", "tesseract", Two("drawmaha"), "auction"]); all_bad += bad
                print(size, f"{len(bad)} problems", *bad, sep="\n  ", flush=True)
    sys.exit(bool(all_bad))
