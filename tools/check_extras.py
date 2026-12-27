"""River mix, flips and sitting out, played for real in the prototype on a phone and a desktop.   tools/check_extras.py [url]"""
import pathlib, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = sys.argv[1] if len(sys.argv) > 1 else (ROOT / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"; OUT.mkdir(parents=True, exist_ok=True)
MINE = "!!turn"


def one(job):
    game, w, h, what = job; tag = f"{what}-{game}-{w}"
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, bypass_csp=True).new_page(); errs = []
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.goto(f"{URL}?game={game}"); g.wait_for_timeout(700); assert not errs, errs; ev = g.evaluate; shot = lambda n: g.screenshot(path=OUT / f"{tag}-{n}.png")
        ev("cfg.speed=3;window.agree=1;0"); wait = lambda js, t=20000: g.wait_for_function(js, timeout=t)
        if what == "mix":
            g.set_default_timeout(20000)
            ev("bot=p=>board.length==5&&!G.cur&&p.i==1?['raise',100]:['call'];0")
            for _ in range(8):  # call down to the river
                wait(MINE); g.wait_for_timeout(400)
                if ev("board.length==5&&call()>0"): break
                assert ev("board.length==5") or not g.locator("#mixb").is_visible(), "mix offered before the river"; g.keyboard.press("c"); wait("!turn")
            assert g.locator("#mixb").is_visible(), "no mix on the river"; shot("0ask"); g.click("#mixb"); g.wait_for_timeout(250)
            assert ev("pcts().reduce((a,x)=>a+x[1],0)") == 100; o = g.locator("#odds").bounding_box()
            y = o["y"] + 30; c = ev("mx.cut[0]"); g.mouse.move(o["x"] + o["width"] * c / 100, y); g.mouse.down(); g.mouse.move(o["x"] + o["width"] * .6, y, steps=4); g.mouse.up()
            assert ev("mx.cut[0]") == 60, ev("mx.cut"); g.keyboard.press("Shift+ArrowRight"); assert ev("mx.cut[0]") == 61
            assert ev("pcts().reduce((a,x)=>a+x[1],0)") == 100; shot("1set"); g.keyboard.press("q"); wait("!turn&&P[0].mix")
            m = ev("P[0].mix"); g.wait_for_timeout(900); shot("2roll"); wait("G.over&&!$('#showmix').hidden"); g.wait_for_timeout(500)
            want = "fold" if m["roll"] <= 61 else None; assert (m["pick"] == "fold") == (want == "fold"), m
            assert (m["pick"] == "fold") == (not ev("!!P[0].live")), "the pick was not what was played"; g.keyboard.press("q"); g.wait_for_timeout(400); shot("3show")
            f = ev("(()=>{G.cur=0;let n=0;for(let i=0;i<4e4;i++)n+=dice([['fold',30],['call',70]],1).pick=='fold';return n/4e4})()"); assert .29 < f < .31, f
            said = f"rolled {m['roll']}, {m['pick']}"
        elif what == "flip":
            wait(MINE); g.keyboard.press("Shift+F"); ev("bot=()=>['fold'];0"); g.wait_for_timeout(300); g.keyboard.press("f") if ev("call()>0") else g.keyboard.press("c")
            wait("G.flip&&!$('#in').hidden"); g.wait_for_timeout(500); shot("0ask"); g.keyboard.press("1"); wait("G.flip&&P[0].cards.length==2"); before = ev("P.map(p=>p.stack+p.bet).reduce((a,b)=>a+b,0)")
            assert ev("nc") == 2; wait("inn().every(p=>p.eq)"); g.wait_for_timeout(300); shot("1cards"); wait("G.paid"); g.wait_for_timeout(700); shot("2won")
            assert ev("P.reduce((a,p)=>a+p.stack,0)") == before, "chips changed"; said = g.locator("#msg").text_content(); wait("!G.flip"); assert ev("nc") == (6 if game == "plo6" else 2)
            # nobody but us: called off, nobody pays
            ev("window.agree=0;Math.random=()=>.9;bot=()=>['fold'];startFlip(500)"); g.wait_for_timeout(200)
            for _ in range(200):
                if ev("G.flip&&!$('#in').hidden"): break
                if ev(MINE): ev("turn([call()?'fold':'call'])")
                g.wait_for_timeout(150)
            g.keyboard.press("1"); wait("$('#msg').textContent.includes('Not enough')"); wait("!G.flip&&P[0].cards.length")
        else:
            wait(MINE); g.keyboard.press("Shift+O"); assert ev("!!P[0].live&&!!turn"), "sitting out folded a live hand"; g.wait_for_timeout(300); ev("turn(['fold'])"); n = ev("window.hands||0"); g.wait_for_timeout(500); g.keyboard.press("n")
            wait(f"(window.hands||0)>{n}&&G.on"); g.wait_for_timeout(300); shot("0away"); assert ev("P[0].cards.length==0&&!P[0].put"), "dealt in while away"; g.keyboard.press("n")
            wait(f"(window.hands||0)>{n + 1}&&G.on", 30000); assert ev("P[0].cards.length==0&&!P[0].put"), "paid a blind while away"
            g.click("#sit"); g.keyboard.press("n"); wait("P[0].live", 30000); said = "two hands away, then back"
        assert not errs, errs[:3]; b.close(); return f"ok {tag}: {said}"


if __name__ == "__main__":
    bad = 0; jobs = [("nlh", 390, 664, "mix"), ("plo6", 390, 664, "mix"), ("nlh", 1280, 720, "mix"), ("nlh", 390, 664, "flip"), ("plo6", 1280, 720, "flip"), ("nlh", 390, 664, "away")]
    with ProcessPoolExecutor(6) as ex:
        todo = {ex.submit(one, j): j for j in jobs}
        for f in as_completed(todo):
            try: print(f.result(), flush=True)
            except Exception as e:
                import traceback; bad += 1; print("FAIL", todo[f], str(e)[:250], [x.strip()[:90] for x in str(e.__cause__).splitlines() if "check_extras.py" in x][-1:], flush=True)
    sys.exit(bool(bad))
