"""Front-end checks for the table. Run after every visual or input change, then LOOK at the pictures it makes.
  ~/code/games/games/venv/bin/python tools/check_ui.py [url] [--out DIR] [--only layout|play]
Fails (exit 1) on any problem. What is checked, and why, is listed in docs/UI_CHECKLIST.md."""
import argparse, pathlib, sys, time
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).parents[1]
SIZES = {"tiny": (320, 568), "iphone": (390, 664), "small-phone": (360, 640), "iphone-se": (375, 553), "big-phone": (430, 760), "phone-app": (390, 844), "phone-sideways": (844, 390),
         "tablet": (768, 1024), "laptop": (1280, 720), "macbook": (1440, 900), "desktop": (1920, 1080), "tall-window": (1100, 1300), "4k": (2560, 1440)}
PHONES = {"tiny", "iphone", "small-phone", "iphone-se", "big-phone", "phone-app"}

SETUP = """([unit,style,game])=>{cfg.game=game;setGame();cfg.unit=unit;cfg.face=style;applyCfg();refaces();layout();
  P.forEach(p=>{p.live=1;p.stack=p.i%2?12650:1975;p.ce.forEach(c=>c.remove());p.ce=[...Array(nc).keys()].map(i=>{const c=mkCard(p.i?g.sw:g.hw,p.i?'':'mine');if(!p.i){face(c,nc>2?[50,47,33,32,21,2][i]:i?33:50);c.classList.add('up','flat')}return c})});
  bEl.forEach(c=>c.remove());bEl=[12,34,20,46,8].map(cd=>{const c=mkCard(g.bw);face(c,cd);c.classList.add('up','flat');return c});board=[12,34,20,46,8];pot=14320;$('#made').textContent='Queens full of tens';layout();units();setPot();
  document.getAnimations().forEach(a=>a.finish())}"""
MEASURE = """([bets,open,b])=>{btn=b;
  P.forEach((p,i)=>{p.chips?.remove();p.chips=null;if(bets[i]){const c=p.chips=mkChips(bets[i],...g.bets[i]);lean(c,i)}
    p.ce.forEach((c,k)=>{if(p.i){c.open=open;face(c,(20+k*9+i)%52);c.classList.toggle('up',!!open);put(c,...oppCard(p,k,open))}})});dealer(0);document.getAnimations().forEach(a=>a.finish());
  const box=(n,o,e)=>{const r=e.getBoundingClientRect();return{n,o,x:r.left,y:r.top,X:r.right,Y:r.bottom}},text=(n,o,e)=>{const q=document.createRange();q.selectNodeContents(e);return box(n,o,q)},B=[];
  P.forEach((p,i)=>{B.push(box(p.n+' plate','p'+i,p.el.querySelector('.plate')));p.ce.forEach(c=>B.push(box(p.n+' cards','p'+i,c)));
    if(p.chips){const s=p.chips.querySelector('svg').getBoundingClientRect(),m=3*Z;B.push({n:p.n+' chips',o:'c'+i,x:s.left+m,y:s.top+m,X:s.right-m,Y:s.bottom-m*2});B.push(text(p.n+' amount','c'+i,p.chips.a))}});
  bEl.forEach(c=>B.push(box('board','b',c)));if(!open||G.two)B.push(text('pot','pot',$('#pot')));if(G.two){$('#msg').firstChild.textContent='Second: Priya wins 12,390, queens full of tens';B.push(text('result','msg',$('#msg').firstChild))}B.push(text('hand name','p0',$('#made')));B.push(box('button','btn',$('#btn')));
  document.querySelectorAll('header b,header span,header .icon').forEach(e=>e.offsetWidth&&B.push(e.className=='icon'?box('top icons','h',e.querySelector('svg')):text('title','h',e)));
  const bad=new Set(),T=2.5;for(let i=0;i<B.length;i++)for(let j=i+1;j<B.length;j++){const a=B[i],c=B[j];if(a.o==c.o)continue;const w=Math.min(a.X,c.X)-Math.max(a.x,c.x),h=Math.min(a.Y,c.Y)-Math.max(a.y,c.y);if(w>T&&h>T)bad.add(a.n+' over '+c.n+' by '+Math.round(w)+'x'+Math.round(h))}
  const bar=$('#bar').getBoundingClientRect().top;for(const a of B){if(a.x<3||a.X>innerWidth-3||a.y<0)bad.add(a.n+' runs off the screen');if(a.Y>bar+1&&a.o!='h')bad.add(a.n+' runs into the buttons')}
  return[...bad]}"""
STATIC = """phone=>{const bad=[],f=$('#felt').getBoundingClientRect(),q=f.width/f.height;
  if(document.documentElement.classList.contains('wide')?q<1.6||q>2.6:q<.48||q>.85)bad.push('table shape is '+q.toFixed(2));
  if(document.elementFromPoint(innerWidth/2,innerHeight-20)==document.documentElement)bad.push('nothing under the mouse at the bottom: the page is not full height');
  if(f.left<innerWidth*.05)bad.push('table touches the sides');if(document.documentElement.scrollWidth>innerWidth)bad.push('page scrolls sideways');
  if(!document.fonts.check('700 20px Overpass'))bad.push('font did not load');
  bar.className='';for(const m of['','adv','sizing']){bar.className=m;document.querySelectorAll('#bar button,.icon').forEach(e=>{const r=e.getBoundingClientRect();if(!r.width)return;if(phone&&(r.width<37||r.height<37))bad.push('small target: '+(e.textContent||e.id));if(r.bottom>innerHeight||r.right>innerWidth)bad.push('button off screen: '+e.textContent);if(e.scrollWidth>e.clientWidth+1)bad.push('text cut off: '+e.textContent)})}
  P.forEach(p=>{for(const t of['Raise 1,250','All in','Check'])if((p.nm.textContent=t,p.nm.scrollWidth>p.el.offsetWidth-6))bad.push('plate too narrow for '+t);p.nm.textContent=p.n});return bad}"""


def layout(a):
    name, url, out = a
    w, h = SIZES[name]
    bad, errs = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, bypass_csp=True).new_page()
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.add_init_script("window.still=true"); g.goto(url); g.wait_for_timeout(500); g.evaluate("document.fonts.ready")
        for unit, game in (("chips", "nlh"), ("bb", "nlh"), ("chips", "plo6"), ("chips", "drawmaha")):
            g.evaluate(SETUP, [unit, "jumbo", game]); six = game != "nlh"
            for label, bets in {"huge bets": [1888, 1975, 12390, 1640, 2390, 1888], "usual bets": [60, 0, 180, 60, 0, 10], "blinds": [0, 10, 20, 20, 60, 120]}.items():
                for btn in range(6):
                    bad += [f"{game}, {label}, {unit}: {x}" for x in g.evaluate(MEASURE, [bets, 0, btn])]
                if unit == "chips" and label != "blinds": g.screenshot(path=f"{out}/{name}-{(game + '-') * six}{label.split()[0]}.png")
            for btn in range(6): bad += [f"{game}, showdown, {unit}: {x}" for x in g.evaluate(MEASURE, [[0] * 6, 1, btn])]
            g.evaluate("""()=>{G.two=1;bEl.forEach(c=>c.remove());bEl=[1,2].flatMap(run=>[12,34,20,46,8].map((cd,k)=>{const c=mkCard(g.bw);c.k=k;c.run=run;face(c,(cd+run)%52);c.classList.add('up','flat');return c}));layout()}""")
            for btn in range(6): bad += [f"{game}, two runs, {unit}: {x}" for x in g.evaluate(MEASURE, [[0] * 6, 1, btn])]
            if unit == "chips": g.evaluate("$('#msg').classList.add('on');document.getAnimations().forEach(a=>a.finish())"); g.screenshot(path=f"{out}/{name}-{(game + '-') * six}twice.png")
            g.evaluate("G.two=0;$('#msg').classList.remove('on');bEl.forEach(c=>c.remove());bEl=[];0"); g.evaluate(SETUP, [unit, "jumbo", game]); g.evaluate(MEASURE, [[0] * 6, 1, 0])
            if unit == "bb" or six: g.screenshot(path=f"{out}/{name}-{(game + '-') * six}showdown.png")
        bad += g.evaluate(STATIC, name in PHONES)
        b.close()
    return "layout " + name, sorted(set(bad)), errs


def play(a):
    """Plays the real page: every control is used and its effect is checked."""
    name, url, out = a
    w, h = SIZES[name]
    bad, errs = [], []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as p:
        b = p.chromium.launch()
        g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, has_touch=name in PHONES, bypass_csp=True).new_page()
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.goto(url)
        ev = g.evaluate
        box = lambda s: ev("s=>{const r=document.querySelector(s).getBoundingClientRect();return[r.x+r.width/2,r.y+r.height/2,r.width,r.height]}", s)
        def turn():
            ev("cfg.speed=6"); g.wait_for_function("!!turn", timeout=25000); ev("cfg.speed=1"); g.wait_for_timeout(420)
        def fresh():  # a new hand where the player owes chips
            for _ in range(12):
                turn()
                if ev("G.pre&&call()>0"): return
                ev("turn(['call'])")
            bad.append("never owed chips")
        ev("{const o=bot;bot=p=>window.foldAll?(G.cur-p.bet>0?['fold']:['call']):o(p);0}")
        fresh(); g.screenshot(path=f"{out}/{name}-my-turn.png")
        if name in PHONES: g.click("#raise"); g.wait_for_timeout(120); need(ev("turn&&bar.classList.contains('sizing')"), "Raise does not open the sizes")
        t = box("#track"); k = box("#knob"); x = t[0] + t[2] * .15
        g.mouse.move(k[0], k[1]); g.mouse.down(); g.mouse.move(x, t[1], steps=4); g.wait_for_timeout(80)
        need(abs(box("#knob")[0] - x) < 14, f"slider does not follow the finger: knob {k} mouse {x:.0f} now {box('#knob')[0]:.0f} open dialog " + str(ev("document.querySelector('dialog[open]')?.id")) + " on top: " + ev("([x,y])=>{const e=document.elementFromPoint(x,y);return e.id+e.className}", k[:2])); g.mouse.up()
        need(ev("$('#raise span').textContent.includes(fmt(val))"), "raise button shows another amount than the slider")
        if name in PHONES: g.screenshot(path=f"{out}/{name}-sizing.png"); g.click("#back"); g.wait_for_timeout(120); need(ev("turn&&!ghost&&$('#raise span').textContent=='Raise'"), "Back does not put the sizes away")
        c = box(".card.mine"); g.mouse.move(c[0], c[1]); g.mouse.down(); g.mouse.move(c[0] + 40, c[1] - 30, steps=4); d = box(".card.mine")
        need(abs(d[0] - c[0] - 40) < 8 and abs(d[1] - c[1] + 30) < 8, "card does not follow the finger")
        g.mouse.move(c[0] + 40, c[1] - ev("g.h*Z*.55"), steps=3); g.mouse.up(); g.wait_for_timeout(450)
        need(ev("!P[0].live"), "flicking the cards up does not fold"); g.mouse.move(3, h / 2); g.wait_for_timeout(300)
        st = "P[0].ce.map(c=>[c.classList.contains('up'),+getComputedStyle(c).opacity,Math.abs(c.y-g.hero)<2])"
        need(all(u and o < .5 and y for u, o, y in ev(st)) and len(ev(st)) == 2, "folded cards are not in place, face up and faded"); need(ev("$('#made').textContent.length>0||P[0].cards[0]>>2!=P[0].cards[1]>>2&&board.length<3"), "hand reading is gone after folding"); g.screenshot(path=f"{out}/{name}-folded.png")
        q = box(".card.laid"); g.mouse.move(q[0], q[1]); g.wait_for_timeout(330); need(all(o < .5 for _, o, _ in ev(st)), "hovering changes the folded cards"); g.mouse.move(3, h / 2)
        # a total counting up must never run backwards: a frame can be stamped earlier than the moment the count began
        low = g.evaluate("""()=>{const real=requestAnimationFrame,e=document.createElement('b');let f;window.requestAnimationFrame=c=>{f=c;return 0};e.v=1000;roll(e,2000);f(performance.now()-40);window.requestAnimationFrame=real;return e.textContent}""")
        need(low == "1,000", f"a total ran backwards: {low}")
        g.click("#skip"); g.wait_for_function("G.pre===1&&P[0].live", timeout=30000)
        need(ev("document.querySelectorAll('.card:not(.at)').length==0&&P.flatMap(p=>p.ce).length+bEl.length+[...document.querySelectorAll('.card')].filter(c=>c.gone).length>=document.querySelectorAll('.card').length"), "cards left over from the last hand")
        fresh(); need(ev("getComputedStyle($('#adv')).display=='none'||!$('#adv').offsetHeight"), "early buttons show during my turn")
        ev("window.foldAll=1;0"); name in PHONES and g.click("#raise"); g.click(".p:last-child"); g.wait_for_timeout(80); lab = ev("$('#raise span').textContent"); need(lab.startswith("All in "), "no all in label: " + lab)
        g.click("#raise"); g.wait_for_timeout(500); need(ev("P[0].stack==0||!!G.over"), "one press does not go all in")
        ev("cfg.speed=3"); g.wait_for_function("inn().length<2||!!G.over", timeout=20000); ev("cfg.speed=1"); g.wait_for_function("!$('#rabbit').hidden", timeout=20000); g.screenshot(path=f"{out}/{name}-everyone-folded.png")
        n = ev("board.length"); want = ev("deck.slice(-(5-board.length)).reverse()"); g.click("#rabbit"); g.wait_for_timeout(900)
        need(ev("bEl.map(c=>c.c)")[n:] == want, "rabbit cards are not the next cards of the deck"); made = ev("$('#made').textContent"); need(made.startswith("You would have had"), f"rabbit hunt does not say what you would have had: {made!r} " + str(ev("[G.rab,G.over,board.length,bEl.length]"))); g.screenshot(path=f"{out}/{name}-rabbit.png")
        try: g.wait_for_function("G.pre===1", timeout=4000)
        except Exception: bad.append("rabbit hunt makes the pause between hands longer")
        for key, sel in (("s", "#dlg"), ("?", "#keys")):
            g.keyboard.press(key); g.wait_for_timeout(350); q = box(sel)
            need(ev("s=>document.querySelector(s).open", sel) and q[1] - q[3] / 2 >= -1 and q[1] + q[3] / 2 <= h + 1 and q[2] <= w + 1, sel + " does not fit the window"); need(not ev("s=>{const d=document.querySelector(s),R=d.getBoundingClientRect();return[...d.querySelectorAll('button,input,dd')].filter(e=>e.offsetWidth&&(e.getBoundingClientRect().right>R.right-6||e.getBoundingClientRect().left<R.left+6)).map(e=>e.title||e.textContent)+''}", sel), sel + " has something cut off at the side"); g.screenshot(path=f"{out}/{name}-{sel[1:]}.png"); g.keyboard.press("Escape"); g.wait_for_timeout(250)
        b.close()
    return "play " + name, bad, errs


def run(job):
    f, a = job
    for attempt in (0, 1):
        try: return f(a)
        except Exception as e: err = f"{type(e).__name__}: {str(e)[:260]}"
        if "Timeout" not in err and "Protocol" not in err: break
    return f"{f.__name__} {a[0]}", ["check stopped: " + err], []


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("url", nargs="?", default=(ROOT / "design/feel.html").as_uri()); ap.add_argument("--out", default=str(pathlib.Path.home() / "data/mixed-games/shots/check")); ap.add_argument("--only"); ap.add_argument("--workers", type=int, default=6)
    o = ap.parse_args(); pathlib.Path(o.out).mkdir(parents=True, exist_ok=True); t = time.time()
    jobs = [(play, (n, o.url, o.out)) for n in ("iphone", "laptop", "desktop")] * (o.only != "layout") + [(layout, (n, o.url, o.out)) for n in SIZES] * (o.only != "play")
    fails = 0
    with ProcessPoolExecutor(o.workers) as ex:
        for name, bad, errs in ex.map(run, jobs):
            bad = bad + ["page error: " + e for e in errs]; fails += len(bad)
            print(("FAIL " if bad else "ok   ") + name); [print("       " + x) for x in bad[:9]]; len(bad) > 9 and print(f"       and {len(bad) - 9} more")
    print(f"{fails} problems, {time.time() - t:.0f} s, pictures in {o.out}"); sys.exit(bool(fails))
