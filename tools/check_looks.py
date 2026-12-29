"""How the table looks: every design, every set, and the page Appearance, in the real page.
  ~/code/games/games/venv/bin/python tools/check_looks.py [--out DIR] [--size NAME]
A back must look the same turned round, if it is no picture. Words must stay readable on every cloth and plate. A set is one press, Undo brings back what was there,
nothing is sent, and a design that is gone gives way to one that is there. Then look at the pictures."""
import argparse
import json
import sys
from pathlib import Path

from check_table import CONTRAST, Browser, Sim, sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/looks")); SIZES = ["low-phone", "iphone", "sideways", "portrait", "wide"]
ap.add_argument("--size", choices=SIZES); args = ap.parse_args(); out = Path(args.out); out.mkdir(parents=True, exist_ok=True); SIZES = [args.size] if args.size else SIZES
GONE = {"weave": "scroll", "rays": "classic", "pinline": "dot", "cat": "cat", "nonsense": "classic", "classic": "classic"}
ORIGINAL = {"cloth": "classic", "rail": "black", "pat": "classic", "chips": "lodge"}
ONE_WAY = ("cat", "wave", "seventies", "sun", "pixel")  # pictures with a top
FAMILIES = {"Classic": 5, "Fun": 12}  # and how many sets each has

# every back in every colour, large and small; on an empty page (the site allows no pictures from outside) each is drawn on a canvas and compared with itself turned by half a turn
DRAWN = """skip=>import('/static/looks.js').then(L=>L.CHOICES.pat.filter(([id])=>!skip.includes(id)).flatMap(([id])=>L.CHOICES.back.flatMap(([ink])=>[false,true].map(small=>[id+' in '+ink+(small?', small':''),L.backOf(id,small,ink)]))))"""
TURNED = """async all=>{const bad=[],W=100,H=140,c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d',{willReadFrequently:true});
  for(const[name,s]of all){if(/NaN|undefined/.test(s)){bad.push(name+' is not drawn');continue}
    const d=new DOMParser().parseFromString(s,'image/svg+xml').documentElement;d.setAttribute('width',W);d.setAttribute('height',H);const i=new Image();i.src='data:image/svg+xml,'+encodeURIComponent(new XMLSerializer().serializeToString(d));try{await i.decode()}catch{bad.push(name+' cannot be read');continue}
    x.clearRect(0,0,W,H);x.drawImage(i,0,0,W,H);const p=x.getImageData(0,0,W,H).data;let n=0;for(let a=0;a<W*H/2;a++){const b=(W*H-1-a)*4;if([0,1,2].some(k=>Math.abs(p[a*4+k]-p[b+k])>90))n++}
    if(n/(W*H/2)>.02)bad.push(`${name}: ${(200*n/W/H).toFixed(1)}% differs when turned round`)}return bad}"""
PLAIN = """async()=>{const L=await import('/static/looks.js'),lum=h=>{const f=i=>{const v=parseInt(h.slice(i,i+2),16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(1)+.7152*f(3)+.0722*f(5)};
  return['plate','room'].flatMap(k=>L.CHOICES[k].map(([v,n])=>[k+' '+n,(lum('#a4a9b2')+.05)/(lum(L.swatch(k,v))+.05)]))}"""
LOOK = "async i=>{const m=await import('/static/looks.js');m.setLooks(m.SETS.find(s=>s.id===i).look)}"
MOVES = "[...document.querySelectorAll('.life>div,.cloth>div')].filter(e=>e.getAnimations().length).length"
CFG = "JSON.parse(localStorage.getItem('poker-table'))"
bad = []


def need(ok, what): ok or bad.append(what)


with sync_playwright() as pw:
    for size in SIZES:
        p = Browser(pw, size, mobile=size in ("low-phone", "iphone", "sideways")); g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(); p.still(s.view()); g.keyboard.press("v"); g.wait_for_timeout(600)
        need(g.locator(".looks").is_visible(), f"{size}: V does not open Appearance")
        family = lambda name: g.locator(".family button", has_text=name).click()
        marked = lambda: ev("[...document.querySelectorAll('.sets button')].filter(b=>b.checkVisibility()).map(b=>b.getAttribute('aria-pressed')).join()")
        undo = g.get_by_role("button", name="Undo"); need(not undo.is_visible(), f"{size}: Undo with nothing to undo"); sent = len(p.sent)
        for fam, n in FAMILIES.items():
            family(fam); sets = g.locator(".sets button:visible"); only = lambda i: ",".join("true" if k == i else "false" for k in range(n))
            need(marked() == only(0 if fam == "Classic" else -1), f"{size}: {fam}: at the start the sets are marked {marked()}"); g.wait_for_timeout(150); g.screenshot(path=out / f"{size}-{fam.lower()}-sets.png")
            kept = ev("import('/static/looks.js').then(m=>({...m.cfg}))")  # with what nobody has saved yet
            for i in range(n): sets.nth(i).click(); need(marked() == only(i), f"{size}: {fam}: after set {i} the sets are marked {marked()}")
            now = ev(CFG); need(all(now[k] == kept[k] for k in ("deck", "unit", "vol")), f"{size}: a set changes more than the look")
            undo.click(); need(marked() == only(n - 2) and not undo.is_visible(), f"{size}: Undo does not bring back the set before")
            was = ev(CFG); g.get_by_role("button", name="Surprise me").click(); need(ev(CFG) != was and ev(CFG)["face"] == was["face"], f"{size}: Surprise me does nothing, or changes the faces")
            undo.click(); need(ev(CFG) == was, f"{size}: Undo after a surprise")
            for name in ("Table", "Cards", "Chips and seats"):
                g.locator(".lookheads:not(.family) button", has_text=name).click(); ev("document.querySelector('.lookgroup:not([hidden])').scrollIntoView({block:'end'})"); g.wait_for_timeout(150)
                g.screenshot(path=out / f"{size}-{fam.lower()}-{name.split()[0].lower()}.png")
                for v in ev("[...document.querySelectorAll('.lookgroup:not([hidden]) fieldset')].flatMap(f=>[...f.querySelectorAll('button')].map(b=>[f.className,b.value]))"):
                    b = g.locator(f".lookgroup:not([hidden]) fieldset.{v[0].split()[-1]} button[value='{v[1]}']")
                    if b.count(): b.click(); need(b.get_attribute("aria-pressed") == "true", f"{size}: {v} is not marked after a press")
                need(ev("[...document.querySelectorAll('.lookgroup:not([hidden]) fieldset')].every(f=>f.querySelectorAll('[aria-pressed=true]').length===1)"), f"{size}: {name}: a row has not exactly one choice")
                bad += [f"{size}: {name}: small or cut: {x}" for x in ev("[...document.querySelectorAll('.looks button')].filter(e=>e.checkVisibility()&&(e.offsetHeight<30||e.offsetWidth<30||e.scrollWidth>e.clientWidth+1)).map(e=>(e.title||e.textContent)+' '+e.offsetWidth+'x'+e.offsetHeight)")]
                need(ev("(e=>e.scrollWidth<=e.clientWidth+1)(document.querySelector('.looks').parentNode)"), f"{size}: {name}: the page runs off sideways")
        if size == "iphone":  # what lives at the edge stirs with a deal, only for those who turned it on, and never for those who want no motion
            def after_deal(version):
                clock[0] += 1000; s = p.sim = Sim(game="nlhe", now=clock[0]); s.version = version; p.give(s.view()); g.wait_for_timeout(1200); return ev(MOVES)
            clock, asked = [p.sim.now], []; g.on("request", lambda r: asked.append(r.url) if "moves.js" in r.url else None)
            layer = lambda: ev("document.querySelectorAll('.life').length"); switch = g.locator(".motion input"); family("Fun"); ev(LOOK, "train")
            need(not switch.is_checked(), "Moving tables is on from the start")
            need(after_deal(5000) == 0 and not layer() and not asked and ev("document.querySelectorAll('.rest g').length") >= 4, f"with the switch off something moves, or is loaded, or the train is not there: {asked}")
            switch.click(); g.wait_for_selector(".life", state="attached"); need(layer() == 1 and not ev("document.querySelectorAll('.rest').length") and ev(MOVES) == 4 and "moves now" in g.locator(".motion").inner_text(), "the switch: no layer, or the train does not go at once")
            got = after_deal(9000); need(got == 4, f"switched on, {got} things move after a deal, not 4"); ev(LOOK, "house"); need(ev(MOVES) == 0 and "stands still" in g.locator(".motion").inner_text(), "a table without life moves, or does not say that it stands still"); ev(LOOK, "train"); g.wait_for_selector(".life", state="attached"); need(ev(MOVES) == 4, "a table that can move does not when it is chosen")
            g.emulate_media(reduced_motion="reduce"); g.wait_for_selector(".life", state="detached"); need(not layer() and after_deal(13000) == 0, "it moves for somebody who wants no motion"); family("Fun"); need("this device" in g.locator(".motion").inner_text(), "the switch does not say why nothing moves"); g.locator(".motion").scroll_into_view_if_needed(); g.screenshot(path=out / "iphone-calm.png")
            g.emulate_media(reduced_motion="no-preference"); g.wait_for_selector(".life", state="attached"); need(layer() == 1, "with motion allowed again the table stays still"); switch.click(); need(not layer() and ev(CFG)["moving"] is False, "the switch does not turn it off")
        family("Fun"); ev(LOOK, "doodle")  # from any table one press leads back to the original of each part, and it is the first in its row
        for name in ("Table", "Cards", "Chips and seats"):
            g.locator(".lookheads:not(.family) button", has_text=name).click()
            for part in ev("[...document.querySelectorAll('.lookgroup:not([hidden]) fieldset')].filter(f=>f.checkVisibility()).map(f=>f.className.split(' ')[1])"):
                first = ORIGINAL.get(part); need(not first or ev(f"document.querySelector('fieldset.{part} button[value]').value") == first, f"{size}: {part}: the original is not the first")
                back = g.locator(f"fieldset.{part} legend .link"); back.is_visible() and back.click(); need(not back.is_visible(), f"{size}: {part}: no way back to the original")
        need(ev("import('/static/looks.js').then(m=>Object.keys(m.ORIGINAL).every(k=>m.cfg[k]===m.ORIGINAL[k]))"), f"{size}: not all parts are the original again")
        need(len(p.sent) == sent, f"{size}: a look was sent to the server: {[m['type'] for m in p.sent[sent:]]}")
        if size == "wide":
            drawn = ev(DRAWN, ONE_WAY); need(len(drawn) > 100, f"only {len(drawn)} backs were compared"); blank = p.b.new_page(); bad += blank.evaluate(TURNED, drawn); blank.close()
            bad += [f"{a} in {b}: the game's name has a contrast of {r:.1f}" for a, b, r in ev(CONTRAST) if r < 3]; bad += [f"{n}: contrast {r:.1f}" for n, r in ev(PLAIN) if r < 4.5]
        for old, new in GONE.items() if size == "iphone" else ():  # what an older version saved: gone designs give way, the rest stays
            tab = g.context.new_page(); tab.add_init_script("localStorage.setItem('poker-table'," + json.dumps(json.dumps({"cloth": "suited", "pat": old, "back": "moss", "face": "big", "vol": .3})) + ")"); tab.goto(g.url)
            c = tab.evaluate("import('/static/looks.js').then(m=>({...m.cfg}))"); need((c["pat"], c["cloth"], c["back"], c["face"], c["vol"], c["rail"]) == (new, "classic", "moss", "big", .3, "black"), f"saved {old}: {c}"); tab.close()
        bad += [f"{size}: page error: {e}" for e in p.errs]; p.b.close(); print("done", size, flush=True)
for x in dict.fromkeys(bad): print("FAIL", x)
print(f"{len(bad)} problems, pictures in {out}"); sys.exit(bool(bad))
