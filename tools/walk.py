"""Walk the real thing as a host would: first page, new table, bots ask for seats, approve them, start, play. One picture per step.

  ~/code/games/games/venv/bin/python tools/walk.py [--phone] [--bots 4] [--out DIR] [--port N]
"""
import argparse, os, pathlib, re, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright
from ports import free_port

ROOT = pathlib.Path(__file__).resolve().parents[1]
a = argparse.ArgumentParser(); a.add_argument("--phone", action="store_true"); a.add_argument("--bots", type=int, default=4); a.add_argument("--port", type=int, default=free_port())
a.add_argument("--out", default=str(pathlib.Path.home() / "data/mixed-games/walk")); a = a.parse_args()
sys.path.insert(0, str(ROOT / "tools")); from e2e import project_python  # noqa: E402
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True); tag = "phone" if a.phone else "desk"; n = 0
base = f"http://127.0.0.1:{a.port}"; py = project_python(); bad = []


def snap(name):
    global n; n += 1; page.screenshot(path=out / f"{tag}-{n:02}-{name}.png"); print(f"{time.time() - t0:5.1f}s {name}", flush=True)


def play(until, seconds):
    """Check or call whenever it is our turn, until something is true."""
    end = time.time() + seconds
    while time.time() < end:
        if until(): return True
        b = page.locator("section.bar[aria-label='Your action']:not(.wait) .go").get_by_role("button", name=re.compile("^(Check|Call|All in)"))
        try:
            if b.count() and b.first.is_visible(): page.wait_for_timeout(500); b.first.click(timeout=800)
        except Exception: pass
        page.wait_for_timeout(120)
    return False


with tempfile.TemporaryDirectory(dir=out) as d:
    env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(a.port), "POKER_DB": f"{d}/poker.db"}
    log = open(f"{d}/log", "w"); server = subprocess.Popen([py, "-m", "poker.server"], cwd=ROOT, env=env, stdout=log, stderr=log); bots = None
    try:
        time.sleep(1.5); t0 = time.time()
        with sync_playwright() as p:
            b = p.chromium.launch(); page = b.new_context(viewport={"width": 390, "height": 664} if a.phone else {"width": 1280, "height": 720}, device_scale_factor=2 if a.phone else 1, has_touch=a.phone, is_mobile=a.phone).new_page()
            page.on("pageerror", lambda e: bad.append(str(e)[:200])); page.on("console", lambda m: m.type == "error" and bad.append(m.text[:200]))
            page.goto(base + "/"); page.wait_for_timeout(400); snap("start"); page.locator("#open").click(); f = page.locator("#create")
            f.get_by_label("Your name", exact=True).fill("David"); f.get_by_label("Table name").fill("Friday night"); f.locator("[name=pin]").fill("135790"); f.get_by_text("Normal", exact=True).click(); snap("filled")
            f.locator("button.red").click(); page.wait_for_url("**/t/*"); page.wait_for_timeout(900); snap("empty-table")
            bots = subprocess.Popen([py, "tools/bots.py", page.url, "-n", str(a.bots), "--pace", "0.6", "1.6", "--timeouts", "0"], cwd=ROOT, stdout=log, stderr=log)
            ok = page.locator(".notice").get_by_role("button", name="Approve"); ok.first.wait_for(timeout=9000); page.wait_for_timeout(1200); snap("requests")
            for i in range(a.bots):
                ok.first.wait_for(timeout=9000); page.wait_for_timeout(500); ok.first.click(); page.wait_for_timeout(500)
                if not i: snap("first-approved")
            page.wait_for_timeout(700); snap("everyone-seated")
            page.locator(".notice").get_by_role("button", name="Start").click(); page.wait_for_timeout(900); snap("dealing")
            mine = page.locator("section.bar[aria-label='Your action']:not(.wait)")
            try: mine.wait_for(timeout=25000)
            except Exception: snap("STUCK"); print(page.evaluate("[document.querySelector('.bar').className, document.querySelector('.made').textContent, [...document.querySelectorAll('.seat')].map(e=>e.innerText.replace(/\\n/g,' ')).join(' | ')]")); raise
            page.wait_for_timeout(500); snap("my-turn")
            up = lambda: page.locator(".card.up:not(.mine)").count()
            play(lambda: up() >= 3, 25); page.wait_for_timeout(500); snap("flop"); play(lambda: up() >= 6, 25); page.wait_for_timeout(300); snap("showdown")
            for key, name in (("l", "ledger"), ("h", "history"), ("t", "chat")):
                page.keyboard.press(key); page.wait_for_timeout(600); snap(name); page.keyboard.press("Escape"); page.wait_for_timeout(300)
            b.close()
    finally:
        for x in (bots, server):
            if x and x.poll() is None: x.terminate(); x.wait(10)
        log.close(); text = pathlib.Path(d, "log").read_text()
        if text: print("log:", re.sub(r"/t/\S+", "/t/…", text)[-600:])
print("errors:", bad[:5] or "none")
