"""Phones, the real pages: two fingers do not zoom the table in, a page that got zoomed anyway always comes back, the other screens zoom as usual,
and no field has text under 16 px, or iPhones zoom in by themselves.
  ~/code/games/games/venv/bin/python tools/check_touch.py"""
import sys

from check_table import Browser, Sim, sync_playwright

SCREENS = {"create": "/", "ask for a seat": "none", "PIN": "none", "table": "member"}
FIELDS = """()=>[...document.querySelectorAll('input:not([type=checkbox],[type=radio],[type=range]),select,textarea')]
  .map(e=>[e.id||e.name||e.className||e.tagName,parseFloat(getComputedStyle(e).fontSize)*(e.currentCSSZoom||1)]).filter(x=>x[1]<15.99)"""


def pinch(cdp, g, x, y, a, z):
    """Two real fingers, half their distance going from a to z. Chromium's own pinch gesture does nothing headless."""
    at = lambda r: [{"x": x - r, "y": y, "id": 0}, {"x": x + r, "y": y, "id": 1}]
    send = lambda t, L: cdp.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": L})
    send("touchStart", at(a))
    for i in range(1, 13): send("touchMove", at(a + (z - a) * i / 12)); g.wait_for_timeout(16)
    send("touchEnd", []); g.wait_for_timeout(250)


def main():
    bad = 0
    with sync_playwright() as pw:
        for size in ("iphone", "small-phone", "phone-sideways", "iphone-se"):
            for screen, how in SCREENS.items():
                p = Browser(pw, size, mobile=True, status=how, seated=how == "member")
                g = p.g
                if how == "member": p.sim = Sim(); p.push(); g.wait_for_timeout(2500)
                if screen == "create": g.goto("http://table.test/"); g.wait_for_timeout(400)
                if screen == "PIN": g.evaluate("()=>{for(const s of document.querySelectorAll('#gate > section'))s.hidden=s.id!='s-pin'}")
                cdp = g.context.new_cdp_session(g)
                scale, zoom = lambda: g.evaluate("visualViewport.scale"), lambda: g.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--zoom')")
                before, (W, Hh) = zoom(), (g.viewport_size["width"], g.viewport_size["height"])
                pinch(cdp, g, W / 2, Hh * .5, 6, min(W / 2, 170) - 4); crept = scale()
                cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 2}); g.wait_for_timeout(300); start = scale()
                for _ in range(4):
                    v = g.evaluate("({w:visualViewport.width,h:visualViewport.height})"); pinch(cdp, g, v["w"] / 2, v["h"] * .5, min(80, v["w"] * .45), 8)
                small, end = g.evaluate(FIELDS), scale()
                ok = (crept < 1.02 if how == "member" else crept > 1.5) and start > 1.9 and end < 1.02 and zoom() == before and not small and not p.errs
                bad += not ok
                print("ok  " if ok else "FAIL", f"{size}, {screen}: pinching in gives {crept:.2f}, zoomed to {start:.2f} it comes back to {end:.2f}, layout {before} -> {zoom()}", *(f"text under 16 px: {small}",) * bool(small), *p.errs[:2])
                p.b.close()
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
