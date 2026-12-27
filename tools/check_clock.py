"""The clock: seconds to act, then the time bank, then check or fold; the bank refills by hand; settings sections; every colour of every felt and back.   tools/check_clock.py [url]"""
import pathlib, sys
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = sys.argv[1] if len(sys.argv) > 1 else (ROOT / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"; OUT.mkdir(parents=True, exist_ok=True)


def one(job):
    what, w, h = job
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, bypass_csp=True).new_page(); errs = []; g.set_default_timeout(25000)
        g.on("pageerror", lambda e: errs.append(str(e)[:200])); ev = g.evaluate; wait = lambda x: g.wait_for_function("!!(" + x + ")"); shot = lambda n: g.screenshot(path=OUT / f"clock-{what}-{w}-{n}.png")
        if what == "settings": g.add_init_script("window.still=true")
        g.goto(URL); g.wait_for_timeout(500)
        if what == "bank":
            ev("cfg.time='15';cfg.bank='30';cfg.refill='10';P.forEach(p=>p.bank=30);cfg.speed=3;bot=()=>['call'];0"); wait("turn"); ev("turn(['call'])"); wait("turn&&!P[0].el.classList.contains('bank')")
            # from here time runs 10 times as fast
            ev("window.clockRate=10;turn(['call']);0"); wait("turn"); left = lambda: ev("P[0].nm.textContent"); first = left(); assert first.startswith("You 1"), first
            wait("P[0].el.classList.contains('bank')"); g.wait_for_timeout(500); shot("0bank"); t = left(); assert t.startswith("Bank "), t; n = int(t.split()[1]); assert 15 <= n <= 28, t
            ev("turn(['call'])"); g.wait_for_timeout(60); used = ev("30-P[0].bank"); assert 3 <= used <= 15, used; kept = ev("P[0].bank"); assert not ev("P[0].el.classList.contains('bank')") and "Bank" not in left()
            wait("G.over&&G.paid||turn")
            while ev("!!turn"): ev("turn(['call'])"); g.wait_for_timeout(200); wait("G.over&&G.paid||turn")
            before = ev("P[0].bank"); ev("window.clockRate=1;0"); g.keyboard.press("n"); wait("G.pre===1&&!G.over"); after = ev("P[0].bank"); assert abs(after - min(30, before + 3)) < .01, (before, after)
            said = f"{first}, then {t}; {used:.1f} s used, a new hand gave {after - before:.1f} s"
        elif what == "out":
            ev("cfg.time='15';cfg.bank='0';cfg.speed=3;bot=p=>G.cur?['call']:['raise',40];0"); ev("window.clockRate=8;0"); wait("P.some(p=>p.live)&&turn&&call()>0"); wait("!P[0].live"); assert ev("P[0].bank") == 0 or ev("cfg.bank") == "0"
            ev("window.clockRate=1;cfg.time='0';0"); g.keyboard.press("n"); wait("turn"); assert ev("P[0].nm.textContent") == "You"; g.wait_for_timeout(1500); assert ev("!!turn"); said = "no bank: folded at zero; no limit: no clock"
        else:
            sizes = []
            for i, (t, k) in enumerate((("table", "game"), ("pace", "time"), ("look", "cloth"))):
                if not i: g.keyboard.press("s"); g.wait_for_timeout(450)
                g.click(f".tabs [data-t={t}]"); g.wait_for_timeout(120); shot(t); assert g.locator(f".sw[data-k={k}]").is_visible(); sizes.append(ev("$('#dlg').offsetHeight"))
                assert ev("document.querySelectorAll('[data-pane]:not([inert])').length") == 1
            assert len(set(sizes)) == 1, sizes; seen = set()
            for k, name in (("cloth", "felt"), ("pat", "back")):
                for v in ev(f"[...document.querySelectorAll('.sw[data-k={k}] button')].map(b=>b.dataset.v)"):
                    g.click(f".sw[data-k={k}] [data-v={v}]")
                    for c in ev(f"[...document.querySelectorAll('.sw[data-k={name}] button')].filter(b=>!b.hidden).map(b=>b.dataset.v)"):
                        g.click(f".sw[data-k={name}] [data-v={c}]"); x = ev("$('#cloth').innerHTML+getComputedStyle(document.documentElement).getPropertyValue('--felt')") if k == "cloth" else ev("backOf(cfg.pat).replace(/b[kgl]\\d+/g,'')")
                        assert ev(f"document.querySelectorAll('.sw[data-k={name}] [aria-pressed=true]').length") == 1, (v, c); assert "NaN" not in x and "undefined" not in x, (v, c); seen.add((k, x.replace("ct", "") if k != "cloth" else __import__("re").sub(r"ct\d+", "", x)))
                        if k == "cloth":  # white text must stay readable on it
                            lum = ev("(()=>{const h=getComputedStyle(document.documentElement).getPropertyValue('--felt-hi').trim(),f=i=>{const v=parseInt(h.slice(i,i+2),16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(1)+.7152*f(3)+.0722*f(5)})()"); assert 1.05 / (lum + .05) > 4.5, (v, c, 1.05 / (lum + .05))
            said = f"{len(seen)} different looks"; assert len(seen) == 2 * 5 + 6 * 6 + 2 * 6 + 6 * 7, len(seen)
        assert not errs, errs; b.close(); return f"ok {what} {w}: {said}"


if __name__ == "__main__":
    bad = 0
    with ProcessPoolExecutor(4) as ex:
        for j, f in [(j, ex.submit(one, j)) for j in (("bank", 390, 664), ("out", 1280, 720), ("settings", 390, 664), ("settings", 1280, 720))]:
            try: print(f.result(), flush=True)
            except Exception as e: bad += 1; print("FAIL", j, type(e).__name__, str(e)[:300], [x.strip()[-50:] for x in str(e.__cause__).splitlines() if "check_clock.py" in x][-1:], flush=True)
    sys.exit(bool(bad))
