"""Dealer's choice as a host really plays it: open a table, pick the modes, approve two bots, choose the game on the button, play hands of each.
   tools/check_host.py [url]   without a url it starts its own server. Pictures in ~/data/mixed-games/host"""
import os, pathlib, re, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools")); from e2e import project_python; from ports import free_port  # noqa: E402
OUT = pathlib.Path.home() / "data/mixed-games/host"; PY = project_python(); GAMES = os.environ.get("GAMES", "drawmaha omahabac omahajack").split(); HANDS = 6


def one(job):
    base, w, h = job; n = 0; bad = []; bots = None; seen = []; said = set(); mine = 0
    with sync_playwright() as p, tempfile.TemporaryFile("w+") as log:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, has_touch=w < 500).new_page(); g.set_default_timeout(15000)
        g.on("pageerror", lambda e: bad.append(str(e)[:200])); g.on("console", lambda m: m.type in ("error", "warning") and bad.append(m.text[:200]))
        def snap(name):
            nonlocal n; n += 1; g.screenshot(path=OUT / f"{w}-{n:02}-{name}.png")
        try:
            g.goto(base + "/"); g.locator("#open").click(); f = g.locator("#create"); f.get_by_label("Your name", exact=True).fill("Host"); f.get_by_label("Table name").fill("Test"); f.locator("[name=pin]").fill("135790")
            for box in f.locator("input[name=games]").all():
                if box.is_checked() != (box.get_attribute("value") in GAMES): box.evaluate("e=>e.click()")
            [f.locator(f"input[value={x}][type=radio]").evaluate("e=>e.click()") for x in ("dealer", "hand")]; snap("form"); wide = g.evaluate("document.documentElement.scrollWidth-innerWidth"); assert wide <= 0, f"scrolls sideways by {wide}"
            f.locator("button.red").click(); g.wait_for_url("**/t/*")
            bots = subprocess.Popen([PY, "tools/bots.py", g.url, "-n", "2", "--pace", "0.3", "0.9", "--timeouts", "0"], cwd=ROOT, stdout=log, stderr=log)
            def host():
                """Press what a host presses: approve seats and rebuys, start. A new notice ignores taps for 0.4 s."""
                for name in ("Approve", "Start", "Resume"):
                    x = g.locator(".notice").get_by_role("button", name=name, exact=True)
                    if x.count() and (name != "Start" or g.locator(".notice").count() == 1 and "3 players" in g.locator(".notice").inner_text()):
                        g.wait_for_timeout(450)
                        try: x.first.click(timeout=800)
                        except Exception: pass
            draws = 0; end = time.time() + 98; q = g.locator("section.question:visible"); shown = set(); hand = None
            go = g.locator("section.bar[aria-label='Your action']:not(.wait) .go").get_by_role("button", name=re.compile("^(Check|Call|All in)"))
            while time.time() < end and (len(seen) < HANDS or mine < 1 or any(x.startswith('drawma') for x in GAMES) and not draws):
                host()
                if q.count():
                    want = GAMES[mine % len(GAMES)]; g.wait_for_timeout(250); names = q.locator(".tile:not([data-id=blackjack]):not([data-id=baccarat])").count(); assert names == len(GAMES), names
                    q.locator(f".tile[data-id={want}]").click(); mine == 0 and snap("question"); q.get_by_role("button", name=re.compile("^Deal")).click(); mine += 1; q.wait_for(state="hidden")
                t = g.locator("header, .top").first.inner_text().split("\n")[0]
                for m in g.locator(".msg:visible").all_inner_texts():
                    if m and m not in said:
                        said.add(m)
                        if re.match("(Omaha|Bacc|Blackjack|Draw|.* scoops?)", m) and re.search("win|split|bust|scoop", m, re.I): seen.append(m.replace("\n", " ")); len(seen) < 3 and snap("result")
                dr = g.locator(".pills .dr:visible"); keep = g.locator(".pills").get_by_role("button", name=re.compile("^(Keep|Stand pat)"))
                try:
                    if dr.count() and dr.first.is_enabled():
                        c = g.locator(".card.mine"); a = c.nth(draws % 5).bounding_box(); g.mouse.click(a["x"] + 9, a["y"] + 12); g.wait_for_timeout(250); draws == 0 and snap("draw"); dr.first.click(timeout=700); draws += 1; g.wait_for_timeout(300)
                    if keep.count() and keep.first.is_visible(): snap("keep"); keep.first.click(timeout=700)
                except Exception: pass
                try:
                    if go.count() and go.first.is_visible():
                        if (g.locator(".card.up:not(.mine)").count() >= 3 or 1) and "flop" not in shown and g.locator(".card.up:not(.mine)").count() >= 3: shown.add("flop"); snap("flop")
                        go.first.click(timeout=700)
                except Exception: pass
                g.wait_for_timeout(100)
            snap("end"); log.seek(0); tail = re.sub(r"/t/\S+", "/t/…", log.read())[-300:]
            assert len(seen) >= HANDS and mine >= 1, (len(seen), mine, draws, tail); assert not bad, bad[:4]
            return f"ok {w}x{h}: chose {mine} times, drew {draws} times; {len(seen)} results, such as: " + " | ".join(seen[:4])
        except Exception as e:
            snap("FAIL"); return f"FAIL {w}x{h}: {type(e).__name__} {str(e)[:400]} errors {bad[:3]}"
        finally:
            if bots and bots.poll() is None: bots.terminate(); bots.wait(10)
            b.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True); server = None
    with tempfile.TemporaryDirectory() as d:
        base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else f"http://127.0.0.1:{free_port()}"
        if len(sys.argv) < 2: server = subprocess.Popen([PY, "-m", "poker.server"], cwd=ROOT, env={**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": base.rsplit(":", 1)[1], "POKER_DB": d + "/p.db"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
        try:
            with ProcessPoolExecutor(2) as ex: out = list(ex.map(one, [(base, 390, 664), (base, 1280, 720)]))
        finally:
            if server: server.terminate(); server.wait(10)
    print(*out, sep="\n"); sys.exit(any(o.startswith("FAIL") for o in out))
