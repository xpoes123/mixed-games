"""Phone: pinching never zooms the table in, and a page that got zoomed anyway can always be pinched back out.   tools/check_zoom.py [url]
Real two-finger touches: Chromium's own synthesizePinchGesture does nothing in the headless browser, not even on an empty page."""
import pathlib, sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else (pathlib.Path(__file__).resolve().parents[1] / "design/feel.html").as_uri()
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((390, 664), (360, 640), (740, 360)):
        c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True, bypass_csp=True); g = c.new_page()
        g.add_init_script("window.still=true"); g.goto(URL); g.wait_for_timeout(700); cdp = c.new_cdp_session(g); send = lambda t, L: cdp.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": L})
        scale = lambda: g.evaluate("visualViewport.scale"); size = lambda: g.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--zoom')")

        def pinch(x, y, a, z):  # half the distance between the fingers, from a to z; positions as seen on the page
            f = lambda r: [{"x": x - r, "y": y, "id": 0}, {"x": x + r, "y": y, "id": 1}]
            send("touchStart", f(a))
            for i in range(1, 13): send("touchMove", f(a + (z - a) * i / 12)); g.wait_for_timeout(16)
            send("touchEnd", []); g.wait_for_timeout(250)
        before = size(); g.evaluate("$('#dlg').showModal()"); g.wait_for_timeout(500); q = g.evaluate("(()=>{const r=$('#dlg').getBoundingClientRect();return[r.x+r.width/2,(Math.max(0,r.y)+Math.min(innerHeight,r.bottom))/2]})()")
        pinch(*q, 30, 110); g.evaluate("$('#dlg').close()"); g.wait_for_timeout(300); pinch(w / 2, h * .35, 30, 110); crept = scale()
        cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 2}); g.wait_for_timeout(300); start = scale()
        for _ in range(4):
            v = g.evaluate("({w:visualViewport.width,h:visualViewport.height})"); pinch(v["w"] / 2, v["h"] * .5, min(80, v["w"] * .45), 8)
        end = scale(); g.wait_for_timeout(200); pinch(w / 2, h * .35, 30, 110); again = scale(); g.evaluate("$('#type').showModal()"); px = g.evaluate("parseFloat(getComputedStyle($('#exact')).fontSize)*(CSS.supports('zoom','1')?+getComputedStyle(document.documentElement).getPropertyValue('--zoom'):1)")
        ok = crept < 1.02 and start > 1.9 and end < 1.02 and again < 1.02 and size() == before and px >= 16; bad += not ok
        print("ok  " if ok else "FAIL", f"{w}x{h}: pinching in gives {crept:.2f}, zoomed to {start:.2f} it comes back to {end:.2f}, layout {before} -> {size()}, amount field {px:.0f} px"); c.close()
    b.close()
sys.exit(bool(bad))
