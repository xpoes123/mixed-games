"""Roll for it, flips and sitting out, played for real in the prototype on a phone and a desktop.   tools/check_extras.py [url]"""
import pathlib, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = sys.argv[1] if len(sys.argv) > 1 else (ROOT / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"; OUT.mkdir(parents=True, exist_ok=True)
MINE = "!!turn"


def one(job):
    game, w, h, what = job; refuse = what == "refuse"; what = "mix" if refuse else what; tag = f"{what}-{game}-{w}"
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, bypass_csp=True).new_page(); errs = []
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.goto(f"{URL}?game={game}"); g.wait_for_timeout(700); assert not errs, errs; ev = g.evaluate; shot = lambda n: g.screenshot(path=OUT / f"{tag}-{n}.png")
        ev("cfg.speed=3;window.agree=1;window.rolls=0;0"); wait = lambda js, t=20000: g.wait_for_function(js, timeout=t)
        if what == "mix":
            g.set_default_timeout(20000)
            ev("window.rolls=0;bot=p=>board.length==5?G.cur?['fold']:p.i==1?['raise',100]:['call']:['call'];0")
            for _ in range(8):  # call down to the river
                wait(MINE); g.wait_for_timeout(400)
                if ev("board.length==5&&call()>0"): break
                assert ev("board.length==5") or not g.locator("#mixb").is_visible(), "mix offered before the river"; g.keyboard.press("c"); wait("!turn")
            assert g.locator("#mixb").is_visible(), "no roll offered"; shot("0ask"); g.click("#mixb"); g.wait_for_timeout(250); o = g.locator("#odds").bounding_box()
            y = o["y"] + 30; g.mouse.move(o["x"] + o["width"] * .5, y); g.mouse.down(); g.mouse.move(o["x"] + o["width"] * .6, y, steps=4); g.mouse.up(); assert ev("mx.call") == 60, ev("mx")
            g.keyboard.press("Shift+ArrowRight"); assert ev("mx.call") == 61; shot("1set")
            if refuse: ev("window.agree=0;Math.random=()=>.99;0")
            assert not ev("P.some(p=>p.i&&p.ce.some(c=>c.open))"); g.keyboard.press("q"); g.wait_for_timeout(200)
            if refuse:
                wait("!!turn"); assert not ev("P.some(p=>p.i&&p.ce.some(c=>c.open))"), "hands shown after a no"; assert not g.locator("#mixb").is_visible(), "asked twice"; assert not errs, errs; b.close(); return f"ok {tag}: declined, nothing shown"
            assert not ev("P.some(p=>p.i&&p.ce.some(c=>c.open))"), "hands open before everybody agreed"
            wait("$('#dice').classList.contains('on')"); assert ev("inn().filter(p=>p.i).every(p=>p.ce.every(c=>c.open))"); g.wait_for_timeout(1000); shot("2good"); assert ev("!G.roll"); g.wait_for_timeout(5200); shot("3crawl"); wait("G.roll"); g.wait_for_timeout(500); shot("4land"); m = ev("G.roll")
            assert m["pick"] == ("call" if m["roll"] <= 61 else "fold"); wait("G.over"); assert ev("!!P[0].live") == (m["pick"] == "call"), "the pick was not played"; said = str(m)
        elif what == "flip":
            wait(MINE); g.keyboard.press("Shift+F"); ev("bot=()=>['fold'];0"); g.wait_for_timeout(300); g.keyboard.press("f") if ev("call()>0") else g.keyboard.press("c")
            wait("G.flip&&!$('#in').hidden"); g.wait_for_timeout(500); shot("0ask"); g.keyboard.press("1"); n = {"nlh": 2, "plo6": 6}.get(game, 5); wait(f"G.flip&&P[0].cards.length=={n}"); before = ev("P.map(p=>p.stack+p.bet).reduce((a,b)=>a+b,0)")
            assert ev("nc") == n and ev("$('#game').textContent.includes('flip for')"); wait("inn().every(p=>p.eq)"); g.wait_for_timeout(300); shot("1cards"); wait("G.paid"); g.wait_for_timeout(700); shot("2won")
            assert ev("P.reduce((a,p)=>a+p.stack,0)") == before, "chips changed"; said = g.locator("#msg").text_content(); wait("!G.flip&&!G.over&&P[0].cards.length"); assert ev("[nc,game()]") == [n, game], "another game after the flip"
            # nobody but us: called off, nobody pays
            ev("window.agree=0;Math.random=()=>.9;bot=()=>['fold'];startFlip(500)"); g.wait_for_timeout(200)
            for _ in range(200):
                if ev("G.flip&&!$('#in').hidden"): break
                if ev(MINE): ev("turn([call()?'fold':'call'])")
                g.wait_for_timeout(150)
            g.keyboard.press("1"); wait("$('#msg').textContent.includes('Not enough')"); wait("!G.flip&&P[0].cards.length")
        elif what == "choice":
            wait(MINE); g.keyboard.press("s"); g.click(".sw[data-k=choice] [data-v=on]"); g.click(".sw[data-k=modes] [data-v=nlh]"); g.wait_for_timeout(400); shot("0host"); assert ev("cfg.modes.join()") == "plo6,drawmaha,omahabac,omahajack"; assert not g.locator(".sw[data-k=game]").is_visible(); g.click("#done")
            ev("btn=5;window.log=[];0"); ev("bot=p=>{log.push([p.i,board.length]);return['call']};turn(['fold'])"); g.wait_for_timeout(300); g.keyboard.press("n"); wait("!$('#choose').hidden"); g.wait_for_timeout(500); assert ev("[...document.querySelectorAll('#choose [data-g]')].map(b=>b.dataset.g)") == ["plo6", "drawmaha", "omahabac", "omahajack"]
            q = ev("(()=>{const r=$('#choose').getBoundingClientRect();return[r.left,r.right,r.bottom,Math.max(...[...$('#choose').querySelectorAll('button')].map(b=>b.getBoundingClientRect().right))]})()"); assert q[0] >= 0 and q[1] <= w and q[2] <= h + 1 and q[3] <= q[1] - 6, q
            g.keyboard.press("3"); g.keyboard.press("b"); shot("1pick"); ev("log.length=0"); g.keyboard.press("Enter"); wait("half&&half.name=='Omahabac'&&P[0].cards.length==5"); assert ev("btn") == 0 and ev("G.bomb") == 100
            wait("board.length==3"); shot("2flop"); assert ev("P.every(p=>p.put==100)") and ev("pot") == 600, ev("P.map(p=>p.put)"); wait("log.length"); assert ev("log[0]") == [1, 3], "the first to act is not left of the button, on the flop"
            for _ in range(5):
                wait("G.over&&G.paid||!!turn")
                if ev("!!G.over"): break
                ev("turn(['call'])"); g.wait_for_timeout(150)
            wait("G.over&&G.paid"); assert ev("P.reduce((s,p)=>s+p.stack,0)") == 12000, "chips"
            wait("btn==1&&G.many&&$('#msg').textContent.includes('picks the game')"); wait("btn==1&&!G.many&&P[0].cards.length==nc"); assert ev("picked") != "nlh"; said = "bomb pot of 600 in Omahabac, then " + ev("$('#game').textContent")
        else:
            wait(MINE); g.keyboard.press("Shift+O"); assert ev("!!P[0].live&&!!turn"), "sitting out folded a live hand"; g.wait_for_timeout(300); ev("turn(['fold'])"); n = ev("window.hands||0"); g.wait_for_timeout(500); g.keyboard.press("n")
            wait(f"(window.hands||0)>{n}&&G.on"); g.wait_for_timeout(300); shot("0away"); assert ev("P[0].cards.length==0&&!P[0].put"), "dealt in while away"; g.keyboard.press("n")
            wait(f"(window.hands||0)>{n + 1}&&G.on", 30000); assert ev("P[0].cards.length==0&&!P[0].put"), "paid a blind while away"
            g.click("#sit"); g.keyboard.press("n"); wait("P[0].live", 30000); said = "two hands away, then back"
        assert not errs, errs[:3]; b.close(); return f"ok {tag}: {said}"


if __name__ == "__main__":
    bad = 0; jobs = [("nlh", 390, 664, "mix"), ("plo6", 390, 664, "mix"), ("omahajack", 1280, 720, "mix"), ("nlh", 1280, 720, "refuse"), ("nlh", 390, 664, "flip"), ("drawmaha", 390, 664, "flip"), ("omahajack", 1280, 720, "flip"), ("plo6", 1280, 720, "flip"), ("nlh", 390, 664, "away"), ("nlh", 390, 664, "choice"), ("nlh", 1280, 720, "choice")]
    with ProcessPoolExecutor(9) as ex:
        todo = {ex.submit(one, j): j for j in jobs}
        for f in as_completed(todo):
            try: print(f.result(), flush=True)
            except Exception as e:
                import traceback; bad += 1; print("FAIL", todo[f], str(e)[:250], [x.strip()[:90] for x in str(e.__cause__).splitlines() if "check_extras.py" in x][-1:], flush=True)
    sys.exit(bool(bad))
