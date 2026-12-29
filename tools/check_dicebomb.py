"""Dice bombs on the real page: everybody's die, the chips, the cards by number, and the hand after it. Pictures and measurements.
  ~/code/games/games/venv/bin/python tools/check_dicebomb.py [--out DIR] [--size NAME] [--kind pay|cards|both] [--players 6 2]
Get 0 problems, then LOOK at the pictures."""
import argparse
import os
import time

from check_settings import CUT, FORM, Page
from check_table import MEASURE, SAME, Browser, Sim, Two, sync_playwright

from poker import engine

SIZES = ("low-phone", "iphone", "sideways", "portrait", "wide")
MORE = 2.0  # seconds that the dice may take on top of an ordinary bomb
# A slow machine takes a picture for longer than the dice lie there. So the page stops itself, timers and animations, at the frame that is wanted, and goes on after the picture.
STOPS = r"""()=>{const T=document.querySelector('#table'),real=window.setTimeout.bind(window);let held=null,paused=[],lost=0,since=0;
const later=(go,ms,was)=>real(()=>{if(held)return held.push([go,was]);const more=lost-was;more>1?later(go,more,lost):go()},ms); // a stop lasts as long for the timers as for the animations
window.setTimeout=(f,ms,...x)=>later(()=>f(...x),ms,lost);
const dice=()=>[...T.querySelectorAll('.die')],still=()=>dice().length&&dice().every(e=>e.getAnimations({subtree:true}).every(a=>a.playState!='running'));let first=0,gone=0,n=0;
const at={rolling:()=>dice().length&&performance.now()-first>330,dice:()=>still()&&T.querySelector('.msg.on'),chips:()=>gone&&performance.now()-gone>130,cards:()=>T.querySelectorAll('.stage>.card').length>=6};
window.__want=null;const look=()=>{const D=dice();if(D.length){first=first||performance.now();n=Math.max(n,D.length)}else if(first&&!gone)gone=performance.now();
 if(!held&&window.__want&&at[window.__want]()){window.__at=window.__want;window.__want=null;held=[];since=performance.now();paused=document.getAnimations().filter(a=>a.playState=='running');paused.forEach(a=>a.pause())}requestAnimationFrame(look)};look();
window.__dice=()=>n;window.__go=want=>{window.__want=want;window.__at=null;if(!held)return;const L=held;held=null;lost+=performance.now()-since;paused.forEach(a=>a.play());L.forEach(([go,was])=>later(go,lost-was,lost))}}"""
# Every die at rest lies clear of the plates, the button, the words and the others.
DICE = r"""()=>{const T=document.querySelector('#table'),R=e=>e.getBoundingClientRect(),hit=(a,b,m=2)=>a.left<b.right-m&&b.left<a.right-m&&a.top<b.bottom-m&&b.top<a.bottom-m,E=new Set(),D=[...T.querySelectorAll('.die')].map(R);
const rest=[['a plate','.seat:not(.empty) .plate'],['the words','.msg.on span'],['the dealer button','.dealer'],['the name on the felt','.mark:not([hidden]) span']].flatMap(([n,q])=>[...T.querySelectorAll(q)].map(e=>[n,R(e)]));
D.forEach((d,i)=>{if(d.left<0||d.right>innerWidth||d.top<0)E.add('a die leaves the screen');for(const [n,x] of rest)if(hit(d,x))E.add('a die lies on '+n+' by '+Math.round(Math.min(d.right,x.right)-Math.max(d.left,x.left))+' x '+Math.round(Math.min(d.bottom,x.bottom)-Math.max(d.top,x.top)));D.forEach((x,j)=>j>i&&hit(d,x)&&E.add('a die lies on another'))});
return{bad:[...E],n:D.length,words:T.querySelector('.msg').textContent}}"""
WATCH = "()=>{window.__t=performance.now();window.__end=0;const f=()=>{if(performance.now()-window.__t>900&&document.querySelectorAll('#table .stage>.card.up').length>=%d&&!document.querySelector('#table .bar').classList.contains('wait'))window.__end=performance.now();else requestAnimationFrame(f)};f()}"


def begin(kind, n, numbers, two=False, game="nlhe", stacks=None, **page):
    """(sim, the table before the deal as each of them sees it, deal(page)). `numbers`: the dice in the order of play."""
    s = Sim(n, Two(game) if two else game, stacks=stacks, sides={"bomb": 5, "bomb_dice": kind, "choice": "random", "draw": "double_bombs" if two else "bombs"}, **page)
    s.t.bombing = "dice" if kind != "off" else True
    s.t._drawn_bomb = lambda: "dice" if kind != "off" else True
    while s.t.hand:
        s.act("fold")
    before = [s.view(i) for i in range(n)]

    def deal(p):  # not before the page's own clock: it draws an old state at once
        real = engine._new_dice
        engine._new_dice = lambda count: [{**d, "n": x} for d, x in zip(real(count), numbers)] if count == len(numbers) else real(count)
        s.now = max(s.t.next_at, (p.last[1] + (time.time() - p.last[0]) * 1000) / 1000)
        s.t.tick(s.now)
        engine._new_dice = real

    return s, before, deal


def run(pw, size, kind, n, out, label="", numbers=None, two=False, calm=False, **sim):
    bad, tag = [], f"{size}-{kind}-{n}{label and '-' + label}"
    s, before, deal = begin(kind, n, numbers or [6, 1, 3, 5, 2, 4][:n], two, **sim)
    p = Browser(pw, size, mobile=size in ("low-phone", "iphone", "sideways"))
    g = p.g
    if calm:
        g.emulate_media(reduced_motion="reduce")

    def shot(name):
        g.screenshot(path=f"{out}/{tag}-{name}.png")

    p.still(before[0], 300)
    g.evaluate(STOPS)
    g.evaluate("__go('rolling')" if not calm else "__go('dice')")
    deal(p)
    p.give(s.view())
    if kind != "off":
        for i, name in enumerate(("rolling", "dice", "chips", "cards"), 1):
            if calm and i == 1:
                continue
            g.wait_for_function(f"()=>window.__at=='{name}'", timeout=60_000)
            shot(f"{i}-{name}")
            if name == "dice":
                r = g.evaluate(DICE)
                bad += [f"{tag}: {e}" for e in r["bad"]]
                if r["n"] != n:
                    bad.append(f"{tag}: {r['n']} dice for {n} players")
                print(tag, "|", r["words"], flush=True)
            g.evaluate("x=>__go(x)", {"rolling": "dice", "dice": "chips", "chips": "cards"}.get(name))
    g.wait_for_timeout(5000)
    if g.locator(".die").count():
        bad.append(f"{tag}: dice are left on the table")
    shot("5-flop")
    k = 0
    while True:
        v = s.view()
        p.still(v, 150)
        bad += [f"{tag} step {k}: {e}" for e in g.evaluate(MEASURE, v) + g.evaluate(SAME, v)]
        if not s.t.hand:
            break
        if s.t.hand.to_act is None:
            s.now = s.t.next_event(s.now)
            s.t.tick(s.now)
        else:
            q = s.t.hand.legal()
            s.act(q["raise"]["kind"], amount=q["raise"]["min"]) if k == 1 and q["raise"] else s.passive()
        k += 1
    shot("6-showdown")
    bad += [f"{tag}: {e}" for e in p.errs]
    p.b.close()
    return bad


def menus(pw, size, out):
    """The host's setting, the question whether it is a bomb, the choice ahead of time and the rules."""
    p = Page(pw, size, out, size in ("low-phone", "iphone", "sideways"))
    g = p.g
    s = p.sim = Sim(3, sides={"games": ["nlhe", "plo"], "choice": "hand", "bomb": 5})
    p.still(s.view(), 400)
    p.need("ice bomb" not in g.locator("body").inner_text(), "dice bombs are named while they are off")
    g.keyboard.press("s")
    g.wait_for_timeout(400)
    g.get_by_role("tab", name="Host").click()
    form = g.locator("#set-host")
    form.locator("details.advanced > summary").click()
    dice = form.get_by_label("Dice bombs")
    dice.scroll_into_view_if_needed()
    p.shot("menu-setting")
    p.sent.clear()
    dice.select_option(label="Chips and cards")
    g.wait_for_timeout(300)
    p.need(p.sent and p.sent[-1].get("bomb_dice") == "both" and s.t.bomb_dice == "both", f"the setting sends {p.sent[-1:]}")
    p.need(dice.evaluate("e=>e.selectedOptions[0].text") == "Chips and cards", "the setting does not show it after it was sent")
    g.keyboard.press("s")
    g.wait_for_timeout(300)
    ask = g.locator(".question")
    ask.locator(".tile").first.click()
    ask.get_by_role("button", name="Bomb").click()
    p.need("Press again for a dice bomb" in ask.inner_text(), "nothing says that there are dice bombs")
    ask.get_by_role("button", name="Bomb").click()
    p.need(ask.get_by_role("button", name="Dice bomb").is_visible(), "a second press is no dice bomb")
    p.shot("menu-question")
    p.need("Dice bomb: Hold'em, the dice give the cards" in ask.inner_text(), "the question does not say that it is hold'em")
    g.keyboard.press("n")
    g.wait_for_timeout(300)
    p.shot("menu-ahead")
    g.keyboard.press("Escape")
    g.evaluate("async()=>{document.querySelector('dialog[open]')?.close();const m=await import('/static/rules.js');m.showRules({games:['nlhe','plo'],bomb:true,table:{bomb_dice:'both',all:false,sides:[]}})}")
    g.wait_for_timeout(300)
    words = g.locator("dialog[open]").inner_text()
    p.need("Dice bomb" in words and "Bomb pot" in words, "the rules do not tell of both kinds of bombs")
    g.locator("dialog[open]").get_by_text("Dice bomb", exact=True).click()
    p.shot("menu-rules")
    return p.end()


def pace(pw, out):
    """How long until the first decision, with and without dice, and what the server gives for it. By the steps of the page itself, which a busy machine does not stretch."""
    bad, took = [], {}
    for kind, numbers in [("off", [1] * 6), *((k, n) for k in ("pay", "cards", "both") for n in ([6, 1, 3, 5, 2, 4], [6] * 6))]:
        s, before, deal = begin(kind, 6, numbers)
        p = Browser(pw, "wide")
        i = (s.t.button + 2) % 6  # whoever decides first in the next hand
        p.still(before[i], 300)
        p.g.evaluate("()=>{window.__sum=0;const real=window.setTimeout.bind(window);window.setTimeout=(f,ms,...x)=>{if(f.name=='next')window.__sum+=ms;return real(f,ms,...x)}}")
        deal(p)
        if s.who() != s.ids[i]:
            raise SystemExit("not the page of whoever decides first")
        view = s.view(i)
        p.give(view)
        p.g.evaluate(WATCH % (3 + len(next(x for x in view["hand"]["players"] if x["seat"] == view["you"]["seat"])["cards"])))
        p.g.wait_for_function("()=>window.__end", timeout=60_000)
        name = f"{kind} {''.join(map(str, numbers))}" if kind != "off" else kind
        took[name] = p.g.evaluate("window.__sum/1000")
        print(f"pace {name}: {took[name]:.1f} s by its steps, {p.g.evaluate('(window.__end-window.__t)/1000'):.1f} s on this machine, the server gives {s.t.deadline - s.now - s.t.act_seconds:.1f} s more", flush=True)
        p.b.close()
    bad += [f"{k} takes {x - took['off']:.1f} s more than an ordinary bomb" for k, x in took.items() if x - took["off"] > MORE]
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="out")
    a.add_argument("--size")
    a.add_argument("--kind", choices=["pay", "cards", "both"])
    a.add_argument("--players", type=int, nargs="*", default=[6, 2])
    a.add_argument("--only", choices=["pace", "main", "more", "menus"])
    o = a.parse_args()
    os.makedirs(o.out, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        if o.only in (None, "main"):
            for size in [o.size] if o.size else SIZES:
                for kind in [o.kind] if o.kind else ["both", "pay", "cards"]:
                    for n in o.players if kind == "both" else o.players[:1]:
                        bad += run(pw, size, kind, n, o.out)
                if o.kind in (None, "both"):
                    bad += run(pw, size, "both", 6, o.out, "sixes", [6] * 6)
                    bad += run(pw, size, "both", 6, o.out, "sixes-two", [6] * 6, two=True)
        if o.only in (None, "menus"):
            for size in [o.size] if o.size else SIZES:
                bad += menus(pw, size, o.out)
        if o.only in (None, "more"):
            bad += run(pw, "iphone", "both", 4, o.out, "short", [6, 5, 1, 1], stacks=[30, 45, 2000, 1000])
            bad += run(pw, "wide", "both", 6, o.out, "calm", calm=True)
            bad += run(pw, "iphone", "both", 3, o.out, "ones", [1, 1, 2])
            bad += run(pw, "iphone", "pay", 6, o.out, "crayfish", game="crayfish")
            bad += run(pw, "iphone", "pay", 5, o.out, "cents", game="plo", cents=True, blinds=(25, 50), stacks=[12345] * 5)
        if o.only in (None, "pace"):
            bad += pace(pw, o.out)
    print("\n".join(bad))
    print(len(bad), "problems")
    raise SystemExit(bool(bad))
