"""Run it twice in the prototype: real all-ins, both answers. Checks the deck order, the split and that chips add up."""
import pathlib, sys
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else (pathlib.Path(__file__).parents[1] / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"


def known(_):
    """Win chances that are known from the books."""
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(bypass_csp=True).new_page(); g.add_init_script("window.still=true"); g.goto(URL); g.wait_for_timeout(300)
        for hands, board, want, slack in ((["As Ah", "Kd Kc"], "", 82, 2.5), (["As Ks", "Qd Qc"], "", 46, 2.5), (["Ah Kh", "Qs Qd"], "2h 7h 9c", 54, 1.5), (["As Ad", "Kd Kc"], "2h 7h 9c 3s", 95.5, .6), (["As Ks", "Ad Kd"], "Qc Jc Th", 50, .1)):
            got = g.evaluate("""async([hs,bd])=>{const c=s=>s?s.split(' ').map(x=>'23456789TJQKA'.indexOf(x[0])*4+'shdc'.indexOf(x[1])):[];G={};P.forEach((p,i)=>{p.live=i<hs.length?1:0;p.cards=c(hs[i])});await odds(c(bd));return parseFloat(P[0].eq)}""", [hands, board])
            assert abs(got - want) <= slack, (hands, board, got, want)
        b.close(); return "ok known win chances"


def one(job):
    game, w, h, key = job; errs = []
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, bypass_csp=True).new_page()
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        g.goto(f"{URL}?game={game}"); g.evaluate("cfg.speed=3;bot=()=>['call'];0"); g.wait_for_function("!!turn", timeout=30000)
        # keep going all in (pot by pot in Omaha) until the question comes; every bot agrees
        g.evaluate("window.agree=1;0")
        for _ in range(12):
            g.wait_for_function("!!turn||!!G.ask", timeout=20000)
            if g.evaluate("!!G.ask"): break
            g.evaluate("cfg.speed=3;canRaise()?(KEYS.a(),act('raise')):act('call');0"); g.wait_for_timeout(120)
        assert g.evaluate("!!G.ask"), "never asked"; g.wait_for_function("inn().every(p=>p.eq)", timeout=6000); eq = g.evaluate("inn().map(p=>parseFloat(p.eq.replace(/[<>]/,'')))"); assert 96 <= sum(eq) <= 104, eq
        g.screenshot(path=OUT / f"ask-{game}-{w}.png")
        n, deck = g.evaluate("board.length"), g.evaluate("deck.slice().reverse()"); sum0 = g.evaluate("P.reduce((s,p)=>s+p.stack+p.bet,0)+pot")
        if key == "2": g.evaluate("cfg.speed=1.7")
        g.keyboard.press(key)
        if key == "2":
            g.wait_for_function("G.boards?.length==2&&G.boards[1].length==5&&/^First/.test($('#msg').textContent)", timeout=25000); g.wait_for_timeout(500); won = g.evaluate("inn().filter(p=>p.eq!='0%').map(p=>[p.n=='You'?'You':p.n,p.eq])"); said = g.evaluate("$('#msg').textContent"); assert "split" in said or [won[0][0], won[0][1], len(won)] == [said.split()[1], "100%", 1], (won, said); g.screenshot(path=OUT / f"twice-{game}-{w}.png")
            a, c = g.evaluate("G.boards"); k = 5 - n
            assert a[n:] == deck[:k] and c[n:] == deck[k:2 * k] and a[:n] == c[:n], "wrong deck order"
        else: assert not g.evaluate("!!G.two")
        g.wait_for_function("G.over===1&&pot===0", timeout=25000); assert g.evaluate("P.reduce((s,p)=>s+p.stack,0)") == sum0, "chips do not add up"
        text = g.evaluate("$('#msg').textContent"); assert g.evaluate("P.every(p=>!p.eq&&!/%/.test(p.st.textContent))"), "percent left on a plate"; assert text.startswith("Second") == (key == "2"), text
        g.wait_for_function("G.pre===1", timeout=15000); g.wait_for_timeout(700); assert not g.evaluate("!!G.two||bEl.length"), "left over"
        b.close()
    assert not errs, errs[:3]; return f"ok {game} {w} {'twice' if key == '2' else 'once'}: {text}"


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        first = ex.submit(known, 0)
        for r in ex.map(one, [("nlh", 1280, 720, "2"), ("plo6", 390, 664, "2"), ("plo6", 1280, 720, "2"), ("nlh", 390, 664, "1")]): print(r)
        print(first.result())
