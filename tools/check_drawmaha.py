"""Drawmaha in the prototype: every way to draw, who sees what, all in before the draw, and the split worked out a second time here.   tools/check_drawmaha.py [url]"""
import pathlib, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = sys.argv[1] if len(sys.argv) > 1 else (ROOT / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"; OUT.mkdir(parents=True, exist_ok=True)


def split(s):
    """Expected chips won by each player: layer by layer, Omaha half (odd chip here) over one or two boards, draw half."""
    won, prev, live = [0] * 6, 0, [i for i in range(6) if s["live"][i]]
    for lv in sorted({s["put"][i] for i in live}):
        whole = sum(max(0, min(x, lv) - prev) for x in s["put"]); prev, el = lv, [i for i in live if s["put"][i] >= lv]
        draw = whole // 2; om = whole - draw; runs = [om] if len(s["omaha"]) == 1 else [om - om // 2, om // 2]
        for amount, k in [*zip(runs, s["omaha"]), (draw, s["draw"])]:
            w = [i for i in el if k[i] == max(k[j] for j in el)]
            for n, i in enumerate(w): won[i] += amount // len(w) + (n < amount % len(w))
    return won


def one(job):
    w, h, what = job; tag = f"dm-{what}-{w}"
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, bypass_csp=True).new_page(); errs = []
        g.set_default_timeout(30000); g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.goto(f"{URL}?game=drawmaha" + ("&auto=1" if what == "auto" else "")); g.wait_for_timeout(600); assert not errs, errs
        ev = g.evaluate; wait = lambda js: g.wait_for_function(js); shot = lambda n: g.screenshot(path=OUT / f"{tag}-{n}.png")
        if what == "auto":
            g.wait_for_function("window.hands>=8", timeout=60000); assert not errs, errs[:3]; b.close(); return f"ok {tag}: 8 hands by bots"
        ev("cfg.speed=3;window.agree=1;bot=()=>['call'];botDraw=p=>({out:p.i==2?[0]:p.i==3?[]:[1,3],open:p.i==2});0"); allin = what == "allin"
        if allin: ev("bot=p=>G.pre&&p.stack?['raise',most(p)]:['call'];P.forEach((p,i)=>p.stack=[1500,700,2001,1500,933,2000][i]);0")
        for _ in range(12):
            wait("!!turn||!!G.draw")
            if ev("!!G.draw"): break
            g.wait_for_timeout(400); ev("turn&&turn(['call'])" if not allin else "turn&&turn(P[0].stack>call()?['raise',most(P[0])]:['call'])")
        assert ev("board.length==3&&!P.some(p=>p.i&&p.ce.some(c=>c.open))"), "hands open before the draw"
        before = ev("P[0].cards"); g.wait_for_timeout(500); shot("0pick")
        if what == "keep":
            box = g.locator(".card.mine").nth(4).bounding_box(); g.mouse.click(box["x"] + box["width"] * .7, box["y"] + box["height"] * .6); g.wait_for_timeout(400)
            assert ev("P[0].ce.map(c=>!!c.sel)") == [False] * 4 + [True], "a tap did not pick the last card"; shot("1picked"); g.keyboard.press("c"); wait("!$('#keep').hidden"); g.wait_for_timeout(400); shot("2open")
            c = ev("P[0].cards[4]"); g.click("#keep"); wait("P[0].drew&&!G.ask"); g.wait_for_timeout(700); assert ev("P[0].cards") == before[:4] + [c] and ev("P[0].ce[4].pub")
        elif what == "swap":
            g.keyboard.press("2"); g.keyboard.press("c"); wait("!$('#keep').hidden"); c = ev("P[0].cards[4]"); g.keyboard.press("2"); g.wait_for_timeout(1200); now = ev("P[0].cards")
            assert len(now) == 5 and c not in now and before[1] not in now and not ev("P[0].ce[4].pub"), now
        elif what == "down":
            g.keyboard.press("1"); g.keyboard.press("d"); g.wait_for_timeout(1200); assert ev("P[0].cards.length==5&&!P[0].ce[4].pub&&!G.ask") and ev("P[0].cards")[:4] == before[1:]
        else:
            g.keyboard.press("1"); g.keyboard.press("3"); g.wait_for_timeout(250); assert g.locator("#dr span").text_content() == "Draw 2"; g.keyboard.press("c"); g.wait_for_timeout(1400); assert len(ev("P[0].cards")) == 5
        wait("G.drawn"); g.wait_for_timeout(500); shot("3after"); assert ev("P.every(p=>p.cards.length==5&&p.ce.length==5)")
        cards = ev("P.flatMap(p=>p.cards).concat(board)"); assert len(set(cards)) == len(cards), "a card twice"
        if not allin: assert ev("P[2].ce.every((c,i)=>c.pub?1:c.c==null)"), "a hidden card has a face"
        for _ in range(12):
            wait("!!(turn||G.over||G.ask)")
            if ev("!!G.over"): break
            if ev("!!G.ask"): g.wait_for_timeout(300); shot("4twice"); g.keyboard.press("2"); wait("!G.ask")
            else: g.wait_for_timeout(300); ev("turn&&turn(['call'])")
        wait("G.over&&$('#msg').classList.contains('on')&&/:/.test($('#msg').textContent)")
        s = ev("({live:P.map(p=>!!p.live),put:P.map(p=>p.put),stack:P.map(p=>p.stack),draw:P.map(p=>v5(p.cards).k),omaha:(G.two?G.boards:[board]).map(b=>P.map(p=>best(p.cards,b).k))})")
        shot("5omaha"); wait("$('#msg').textContent.startsWith('Draw:')"); g.wait_for_timeout(300); shot("6draw"); said = g.locator("#msg").text_content(); wait("G.paid"); got = [x - y for x, y in zip(ev("P.map(p=>p.stack)"), s["stack"])]
        assert got == split(s), (got, split(s)); assert not allin or len(s["omaha"]) == 2; assert not errs, errs[:3]; b.close(); return f"ok {tag}: {said}, chips {got}"


if __name__ == "__main__":
    bad = 0; jobs = [(390, 664, "keep"), (1280, 720, "keep"), (1280, 720, "swap"), (390, 664, "down"), (390, 664, "allin"), (1280, 720, "allin"), (1280, 720, "auto")]
    with ProcessPoolExecutor(7) as ex:
        todo = {ex.submit(one, j): j for j in jobs}
        for f in as_completed(todo):
            try: print(f.result(), flush=True)
            except Exception as e: bad += 1; print("FAIL", todo[f], type(e).__name__, str(e)[:250], [x.strip()[-60:] for x in str(e.__cause__).splitlines() if "check_drawmaha.py" in x][-1:], flush=True)
    sys.exit(bool(bad))
