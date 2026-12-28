"""Play with bots, on a real server: from the start page to finished hands with one tap, on two phones and a desktop. Nothing off the screen, no errors,
nothing that is only for friends, and the way back to a new table.
  ~/code/games/games/venv/bin/python tools/check_practice.py [--hands 1] [--out DIR]"""
import argparse, os, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from ports import free_port

ROOT = Path(__file__).resolve().parent.parent
SIZES = {"360": (360, 640), "390": (390, 664), "desktop": (1280, 720)}
OFF = """()=>{const E=[];if(document.documentElement.scrollWidth>innerWidth)E.push('the page scrolls sideways');
  for(const e of document.querySelectorAll('#top button,.ptable .bar button,.ptable .pills button,.question button,.ptable .seat:not(.empty) .plate,.ptable .card')){
    const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(!r.width||s.visibility=='hidden'||e.getAnimations({subtree:true}).length)continue;
    if(r.left<-3||r.right>innerWidth+3||r.top<-6||r.bottom>innerHeight+3)E.push('off the screen: '+(e.className||e.textContent)+' '+[r.left,r.top,r.right,r.bottom].map(Math.round))}
  return E}"""
# What a player would press next, or null: the question, a draw, a choice between two, else check or call.
NEXT = """()=>{const seen=e=>e&&e.getClientRects().length&&!e.closest('[inert]')&&getComputedStyle(e).visibility!='hidden';
  for(const q of ['.question .deal','.pills .dr','.pills .keep','.pills .once','.pills .join','.bar:not(.wait) .a.call'])
    {const e=[...document.querySelectorAll('#room '+q)].find(seen);if(e)return q}return null}"""


def visit(browser, base, name, out, hands):
    w, h = SIZES[name]
    phone, bad, errs = w < 900, [], []
    need = lambda ok, what: ok or what in bad or bad.append(what)
    ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=phone, has_touch=phone, device_scale_factor=2 if phone else 1)
    g = ctx.new_page()
    g.on("pageerror", lambda e: errs.append(str(e)[:200]))
    g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
    shot = lambda n: g.screenshot(path=f"{out}/{name}-{n}.png")
    g.goto(base + "/")
    r = g.locator("#bots").bounding_box()
    need(r and r["y"] >= 0 and r["y"] + r["height"] <= h and r["x"] + r["width"] <= w, f"Play with bots is not in sight: {r}")
    shot("0-start")
    start = time.time()
    g.locator("#bots").click()
    g.wait_for_selector(".card.mine, .question:not([hidden])", timeout=20000)  # the first button may be yours, and then you pick the game
    dealt = time.time() - start
    need(dealt < 12, f"{dealt:.1f} s from the tap to the game")
    g.wait_for_timeout(1500)
    shot("1-table")
    need(g.locator("#game small").inner_text() == "Practice" or "next hand" in g.locator("#game small").inner_text(), "Practice does not stand at the top")
    need(not g.locator("#nav-link").is_visible(), "Copy link at a practice table")
    done, seen, end = 0, set(), time.time() + 100 * hands
    told = ""
    while done < hands and time.time() < end:
        for x in g.evaluate(OFF): need(False, x)
        need(not g.locator(".notice", has_text="seat").count(), "a seat request")
        what = g.evaluate(NEXT)
        if what:
            if what not in seen: seen.add(what); g.wait_for_timeout(450); shot("2-" + what.split(".")[-1])
            try: g.locator("#room " + what).first.click(timeout=1500)
            except Exception: pass
        now = g.evaluate("document.querySelector('.msg.on')?.textContent||''")
        if any(x in now for x in (" win", "Split", "split")) and now != told: told = now; done += 1; shot(f"3-result{done}")
        g.wait_for_timeout(250)
    need(done >= hands, f"only {done} of {hands} hands finished")
    g.keyboard.press("Escape"); g.keyboard.press("p"); g.wait_for_timeout(500); shot("4-players")
    need(g.locator("#view-players .who small", has_text="Bot").count() >= 1, "the bots are not marked in Players")
    need(not g.locator("#panel").get_by_role("button", name="Copy link").is_visible(), "Copy link in Players")
    g.locator("#tab-settings").click(); g.get_by_role("tab", name="Host").click(); g.wait_for_timeout(300)
    need(not g.get_by_role("button", name="Lock the table").is_visible(), "Lock at a practice table")
    g.locator("#tab-players").click()
    before = list(errs)  # after this the page may still ask about the table it has just closed, and hear 404
    g.get_by_role("button", name="New table with friends").click()
    try: g.wait_for_url(base + "/", timeout=12000)
    except Exception: need(False, "New table with friends does not lead to the start page")
    need(g.locator("#create").is_visible(), "no form for a new table")
    ctx.close()
    return bad + ["page error: " + e for e in before], dealt, done, seen


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hands", type=int, default=1); ap.add_argument("--port", type=int, default=free_port())
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/check-practice"))
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True)
    base, total = f"http://127.0.0.1:{o.port}", 0
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_PORT": str(o.port), "POKER_ORIGIN": base, "POKER_DB": f"{d}/p.db"}
        server = subprocess.Popen([str(ROOT / ".venv/bin/python"), "-m", "poker.server"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try: urllib.request.urlopen(base + "/"); break
                except OSError: time.sleep(.2)
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                for name in SIZES:
                    bad, dealt, done, seen = visit(b, base, name, o.out, o.hands)
                    total += len(bad); print(("FAIL " if bad else "ok   ") + f"{name}: in the game after {dealt:.1f} s, {done} hands, pressed {sorted(seen)}", flush=True)
                    for x in bad[:12]: print("       " + x)
                b.close()
        finally:
            server.send_signal(signal.SIGTERM); server.wait(10)
    print(f"{total} problems, pictures in {o.out}"); sys.exit(bool(total))
