"""Another game than the hand before, on the real page: who picked what stands large while the cards are dealt, before the first decision, and the i that opens the rules.
  ~/code/games/games/venv/bin/python tools/check_call.py [--size WxH] [--calm] [--bots] [--late] [--out DIR]   Get 0 problems, then LOOK at the pictures."""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from check_table import MORE, ROOT, SIZES, Browser, Sim
from playwright.sync_api import sync_playwright

ALL = {**SIZES, **MORE}
WANT = ["360x560", "390x664", "740x360", "820x1100", "1366x768"]
GAMES = ["nlhe", "drawmabacc", "drawmajack", "tictac", "plo", "pineapple", "tesseract", "sobacc"]
# game, two boards, bomb, what stands under the name
ROUND = [("drawmabacc", 0, 0, "baccarat"), ("drawmajack", 0, 0, "Now blackjack, not baccarat"), ("drawmajack", 0, 0, None), ("tictac", 1, 0, "Two boards"), ("nlhe", 0, 1, "Bomb pot"), ("nlhe", 0, 0, None), ("plo", 0, 0, "exactly two"),
         ("drawmabacc", 1, 0, "Two boards"), ("tesseract", 0, 0, "side by side"), ("sobacc", 0, 0, "equal parts"), ("random", 0, 0, "")]
CALL = "()=>{const e=document.querySelector('.gamecall');return e&&!e.hidden?e.innerText:''}"
# when the call came and went, when the first decision or board card came
WATCH = """()=>{const T=window.__w={t:performance.now()},q=s=>document.querySelector(s);const f=()=>{const n=performance.now()-T.t,c=q('.gamecall');if(c&&!c.hidden){T.from??=n;T.till=n;T.said=c.innerText}if(q('.card:not(.mine).up')&&q('.gamecall:not([hidden])'))T.board=n;
  if(q('.seat.act')||q('.bar.act'))T.act??=n;if(n<20000)requestAnimationFrame(f)};f()}"""
TOUCH = """()=>{const i=document.querySelector('.info i'),b=document.querySelector('#game-i'),vis=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility=='visible',bad=[],R=e=>e.getBoundingClientRect(),on=vis(i),top=vis(b);
  if(on==top)bad.push(on?'two of the i':'no i');const e=on?i:b.firstChild,r=R(e);
  if(on)for(const s of ['.card','.chips','.plate','.pot span','.pot small','.wanted','.side','.dealer','.mark:not([hidden]) span','.msg.on span','.tag'])for(const o of document.querySelectorAll('.ptable '+s)){const x=R(o);if(x.width&&getComputedStyle(o).opacity!='0'&&Math.min(x.right,r.right)-Math.max(x.left,r.left)>1&&Math.min(x.bottom,r.bottom)-Math.max(x.top,r.top)>1)bad.push('the i touches '+s)}
  const p=R(on?i.parentNode:b);if(p.width<34||p.height<34)bad.push('the i is small to press: '+p.width+'x'+p.height);
  for(const o of document.querySelectorAll('#top nav button')){const x=R(o);if(x.width&&!on&&Math.min(x.right,r.right)-Math.max(x.left,r.left)>1)bad.push('the i lies on the icons')}
  const g=R(document.querySelector('#game'));if(!on&&g.right-r.left>1)bad.push('the i lies on the name at the top');if(document.documentElement.scrollWidth>innerWidth)bad.push('the page scrolls sideways');return [bad,on?'felt':'top']}"""
# The buttons to act with: in one row, of one height, their words plain, and exactly the same without any rule for what is new here (its classes are read from the page).
BUTTONS = r"""()=>{const bad=[],q=s=>[...document.querySelectorAll(s)],seen=e=>e.getClientRects().length&&getComputedStyle(e).visibility=='visible',L=()=>q('.go .a,.adv button,.size button,.rollit').filter(seen);
  const look=()=>L().map(e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e),t=e.querySelector('span')||e,s=getComputedStyle(t);return [e.className,...[r.x,r.y,r.width,r.height].map(Math.round),c.fontSize,c.fontWeight,c.lineHeight,c.color,c.backgroundColor,c.position,c.translate,c.zoom,c.zIndex,c.webkitTextStrokeWidth,s.fontSize,s.webkitTextStrokeWidth,s.textShadow].join(' ')});
  for(const row of [q('.go .a').filter(seen),q('.adv button').filter(seen)]){const R=row.map(e=>e.getBoundingClientRect());for(let i=1;i<R.length;i++){if(Math.abs(R[i].top-R[0].top)>1||Math.abs(R[i].height-R[0].height)>1)bad.push('the buttons are not in one row');if(R[i].left<R[i-1].right-1)bad.push('one button lies over another')}
    for(const e of row)for(const x of [e,...e.querySelectorAll('*')])if(parseFloat(getComputedStyle(x).webkitTextStrokeWidth))bad.push('a button has an outline round its word')}
  if(!L().length)bad.push('no buttons');
  const names=[...document.querySelector('.stage>[class*=call].at').classList].filter(x=>x!='at').concat(['calling','newgame','info','noinfo']),mine=new RegExp('\\.('+names.join('|')+')(?![\\w-])'),out=[],was=look();
  const walk=p=>{for(let i=p.cssRules.length-1;i>=0;i--){const r=p.cssRules[i];if(r.selectorText&&mine.test(r.selectorText)){out.push([p,i,r.cssText]);p.deleteRule(i)}else if(r.cssRules)walk(r)}};
  for(const s of document.styleSheets)walk(s);if(!out.length)bad.push('no rules found to leave out');const plain=look();for(const [p,i,t] of out.reverse())p.insertRule(t,i);
  was.forEach((x,i)=>{if(x!==plain[i])bad.push('a button is not the same without the call: '+x+' / '+plain[i])});return [...new Set(bad)]}"""
CUT = "()=>{const f=document.querySelector('.gamecall').getBoundingClientRect();return f.left<4||f.right>innerWidth-4||[...document.querySelectorAll('.gamecall>*')].some(e=>e.scrollWidth>e.clientWidth+1)}"


def check(pw, size, out, calm, first=99):
    w, h = map(int, size.split("x"))
    name = next((n for n, x in ALL.items() if tuple(x) == (w, h)), None)
    if not name: ALL[size] = MORE[size] = (w, h); name = size
    s = Sim(6, "nlhe")
    t = s.t
    t.command(t.host, {"type": "settings", "games": GAMES, "choice": "hand", "bomb": 5, "double": True, "bounty_card": 10}, s.now)
    p = Browser(pw, name)
    p.sim, g, bad = s, p.g, []
    if calm: g.emulate_media(reduced_motion="reduce")
    p.still(s.view())
    need = lambda ok, what: ok or bad.append(what)
    for n, (game, double, bomb, about) in enumerate(ROUND[:first]):
        label = f"{n}-{game}{'-double' if double else ''}{'-bomb' if bomb else ''}"
        while t.hand: s.act("fold") if t.hand.legal().get("fold") else s.passive()
        p.push()
        g.wait_for_timeout(3600)
        need(t.choosing, f"{label}: nobody is asked")
        t.command(t.choosing["person"], {"type": "choose_game", "game": game, "bomb": bool(bomb), "double": bool(double)}, s.now)
        p.push()
        g.wait_for_timeout(500)
        bad += [f"{label}, before: {x}" for x in g.evaluate(BUTTONS)] if t.hand else []
        while not t.hand: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
        left = (t.deadline or s.now) - s.now
        if game == "random" and t.hand.game == t.history[-1]["game"]: about = None  # chance may bring the same again
        g.evaluate(WATCH)
        g.evaluate("window.played=[]")
        p.push()
        if about is not None: g.wait_for_function("()=>window.__w.from!=null", timeout=15000); g.wait_for_timeout(250)
        else: g.wait_for_function("()=>window.__w.act!=null", timeout=15000)
        said = g.evaluate(CALL)
        if about is None: need(not said, f"{label}: the same game is called: {said!r}")
        else:
            said = said or g.evaluate("window.__w.said||''")
            need("picked" in said and about.lower() in said.lower(), f"{label}: the call says {said!r}")
            need(not said or not g.evaluate(CUT), f"{label}: the call is cut off")
            g.screenshot(path=out / f"{size}-{label}-call.png")
            need(not g.evaluate("[...document.querySelectorAll('.stage .msg,.stage .pot,.stage .wanted')].some(e=>e.checkVisibility({visibilityProperty:true,opacityProperty:true})&&e.textContent.trim())"), f"{label}: other words stand under the call")
            bad += [f"{label}, during: {x}" for x in g.evaluate(BUTTONS)]
            need(g.evaluate(CALL), f"{label}: the call had gone before the buttons were looked at")
        g.wait_for_function("()=>window.__w.act!=null", timeout=15000)
        g.wait_for_timeout(900)
        T = g.evaluate("window.__w")
        print(size, label, {k: round(v) for k, v in T.items() if k not in ("t", "said")}, "clock", round(left, 1), repr(said), flush=True)
        need("act" in T, f"{label}: nobody is to act")
        if about is not None:
            need(T.get("act", 0) >= T.get("till", 9e9) - 30, f"{label}: the decision came during the call")
            need(left == 30 + (3 if bomb else 0) + (0 if n == 0 and not t.history else 2), f"{label}: the first decision has {left} s")
            need(g.evaluate("window.played.filter(x=>x=='turnnote').length") >= 1 or said.startswith("You "), f"{label}: no sound")
        need(g.evaluate("document.querySelector('.ptable').classList.contains('newgame')") == (about is not None), f"{label}: the name is bright or not")
        bad += [f"{label}, after: {x}" for x in g.evaluate(BUTTONS)]
        wrong, where = g.evaluate(TOUCH)
        bad += [f"{label}: {x}" for x in wrong]
        g.screenshot(path=out / f"{size}-{label}-{where}.png")
        g.locator(".info i" if where == "felt" else "#game-i").click(timeout=30000)
        g.wait_for_timeout(200)
        opened = g.evaluate("document.querySelector('dialog[open] details[open] summary')?.textContent")
        need(opened, f"{label}: the i opens no rules")
        if n == 1: g.screenshot(path=out / f"{size}-rules.png")
        if n % 2:  # closed with a tap beside it, and no frame stays round the i
            g.mouse.click(w / 2, 3)
            g.wait_for_timeout(200)
            need(not g.locator("dialog[open]").count(), f"{label}: the rules do not close")
        else: g.keyboard.press("Escape"); g.wait_for_timeout(150)
        need(g.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "none" or g.evaluate("document.activeElement===document.body"), f"{label}: a frame stays round the i")
        g.wait_for_timeout(150)
    p.b.close()
    return bad + p.errs


def late(pw, size, out):
    """The newest state is drawn at once 300 ms into the deal of another game, as after a bad line: the call never begins, and the table goes on."""
    w, h = map(int, size.split("x"))
    ALL[size] = MORE[size] = (w, h)
    s = Sim(6, "nlhe")
    t = s.t
    t.command(t.host, {"type": "settings", "games": GAMES, "choice": "hand"}, s.now)
    p = Browser(pw, size)
    p.sim, g, bad = s, p.g, []
    p.still(s.view())
    while t.hand: s.act("fold") if t.hand.legal().get("fold") else s.passive()
    p.push()
    g.wait_for_timeout(3600)
    t.command(t.choosing["person"], {"type": "choose_game", "game": "plo", "bomb": False, "double": False}, s.now)
    while not t.hand: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
    p.push()
    g.wait_for_timeout(300)
    if g.evaluate(CALL): bad.append("late: the call had already begun")
    g.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # in front again: what comes now is drawn as it is
    for n, wait in ((1, 0), (2, 900), (3, 0)):
        g.wait_for_timeout(wait)
        s.act("fold")
        p.push()
        t0 = time.time()
        try: g.wait_for_function("n=>document.querySelectorAll('.seat.out').length>=n", arg=n, timeout=6000); print(size, "late: fold", n, "on the page after", round(time.time() - t0, 2), "s", flush=True)
        except Exception: bad.append(f"late: fold {n} is not on the page after 6 s")
        if time.time() - t0 > 2: bad.append(f"late: fold {n} took {time.time() - t0:.1f} s")
    p.b.close()
    return bad + p.errs


def bots(pw, size, out, port, seconds=110):
    """Dealer's choice with the bots of a practice table, on a real server: every call, and whether anybody decided while it stood."""
    w, h = map(int, size.split("x"))
    base = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "POKER_DB": f"{d}/p.db", "POKER_ORIGIN": base, "POKER_INSECURE_COOKIES": "1", "POKER_PORT": str(port), "PYTHONPATH": str(ROOT)}
        server = subprocess.Popen([os.environ.get("POKER_PYTHON", ROOT / ".venv/bin/python"), "-m", "poker.server"], env=env, cwd=ROOT)
        try:
            for _ in range(200):
                try: urllib.request.urlopen(base, timeout=1); break
                except OSError: time.sleep(.1)
            b = pw.chromium.launch()
            g = b.new_context(viewport={"width": w, "height": h}).new_page()
            errs = []
            g.on("pageerror", lambda e: errs.append(str(e)))
            g.goto(base)
            code = g.evaluate("async()=>(await (await fetch('/api/practice',{method:'POST',body:JSON.stringify({name:'Maya'})})).json()).code")
            g.goto(f"{base}/t/{code}")
            g.wait_for_selector("#room:not([hidden])")
            g.evaluate("""()=>{const L=window.__calls=[],q=s=>document.querySelector(s);let on=null,hand=0;setInterval(()=>{const c=q('.gamecall'),vis=!c.hidden;if(vis&&!on){on={at:Math.round(performance.now()),said:c.innerText.replaceAll('\\n',' | '),early:0};L.push(on)}
              if(on&&vis){on.ms=Math.round(performance.now()-on.at);const e=[...document.querySelectorAll('.n.say')].map(e=>e.textContent+(e.closest('[data-slot]')?.dataset.slot==='0'?' (you)':'')).find(t=>/^(Call|Raise|Fold|Bet|Check)/.test(t));if(e){on.early++;on.first??=[on.ms,e]}}if(!vis)on=null},25)}""")
            end, shot = time.time() + seconds, 0
            g.wait_for_timeout(8000)
            g.keyboard.press("Shift+O")  # the bots go on among themselves
            while time.time() < end:
                g.wait_for_timeout(400)
                if g.locator(".question:not([hidden])").count():
                    g.locator(".question .random").click()
                    g.keyboard.press("Enter")
                elif g.locator(".gamecall:not([hidden])").count() and shot < 4: g.screenshot(path=out / f"{size}-bots-{shot}.png"); shot += 1
                elif g.locator(".bar:not(.wait) .a.fold").count():
                    g.keyboard.press("f")
            calls = g.evaluate("window.__calls")
            b.close()
        finally:
            server.terminate()
            server.wait(10)
    for c in calls: print(size, "bots", c, flush=True)
    return [f"somebody decided during the call: {c}" for c in calls if c["early"] > 2] + ([] if len(calls) > 2 else [f"{len(calls)} calls in {seconds} s"]) + errs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", nargs="*", default=WANT)
    ap.add_argument("--bots", action="store_true", help="a practice table instead")
    ap.add_argument("--late", action="store_true", help="a state that is drawn at once, before the call begins")
    ap.add_argument("--port", type=int, default=7883)
    ap.add_argument("--first", type=int, default=99, help="only so many hands")
    ap.add_argument("--calm", action="store_true")
    ap.add_argument("--out", type=Path, default=Path.home() / "data/mixed-games/shots/gamecall")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in a.size:
            t0 = time.time()
            bad = late(pw, size, a.out) if a.late else bots(pw, size, a.out, a.port) if a.bots else check(pw, size, a.out, a.calm, a.first)
            wrong += len(bad)
            print(size, "ok" if not bad else "\n  ".join(["", *bad]), round(time.time() - t0), "s", flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
