"""The usage log with real pages and the real server: six people, three on phones, who play, look around and press what does nothing. Then the file is read.

  ~/code/games/games/venv/bin/python tools/check_uxlog.py [--out DIR] [--seconds 60]
  ... --cost on|off|TREE     no checks, only numbers: with the log, with it switched off by everybody, or for another version's folder

Get 0 problems, then LOOK at the pictures. DIR/ux.db and DIR/report.html are what the robots left; nothing in them is about people.
"""
import argparse
import json
import os
import random
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Error, sync_playwright
from ports import free_port

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
from e2e import project_python  # noqa: E402

NAMES = ["Zebulon", "Ottoline", "Thaddeus", "Isolde", "Barnaby", "Philippa"]
WORDS = "the sauce is burning"
WATCH = """window.__f=[];window.__gap=0;let l=0;const t=n=>{if(l)window.__gap=Math.max(window.__gap,n-l);l=n;requestAnimationFrame(t)};requestAnimationFrame(t);
new PerformanceObserver(x=>window.__f.push(...x.getEntries().map(e=>e.duration))).observe({type:'long-animation-frame'});"""


class Person:
    def __init__(self, browser, i, off):
        self.name, self.phone, self.rng, self.sent, self.bad = NAMES[i], i % 2 == 1, random.Random(i), [], []
        self.ctx = browser.new_context(viewport={"width": 390, "height": 664} if self.phone else {"width": 1366, "height": 768}, has_touch=self.phone, is_mobile=self.phone)
        self.ctx.add_init_script(WATCH + (f"localStorage.getItem('poker-table')||localStorage.setItem('poker-table','{json.dumps({'cloth': 'classic', 'usage': False})}')" if off else ""))
        self.g = self.ctx.new_page()
        self.g.set_default_timeout(1500)
        self.g.on("pageerror", lambda e: self.bad.append(str(e)[:200]))
        self.g.on("websocket", lambda ws: ws.on("framesent", lambda t: self.sent.append(t) if '"ux"' in t else None))
        self.cdp = self.ctx.new_cdp_session(self.g)
        self.cdp.send("Performance.enable")

    def busy(self):
        """Milliseconds of work on the page's main thread so far."""
        return next(m["value"] for m in self.cdp.send("Performance.getMetrics")["metrics"] if m["name"] == "TaskDuration") * 1000

    def ux(self):
        return [e for t in self.sent for e in json.loads(t)["events"]]

    def step(self):
        """One thing a person might do now."""
        g, r = self.g, self.rng
        act = g.locator(".bar:not(.wait) .go button:visible")
        if act.count():
            word = r.choices(["call", "fold", "raise"], [8, 2, 1])[0]
            b = g.locator(f".bar:not(.wait) .go .a.{word}")
            (b if b.is_visible() else act.first).click()
        elif (n := r.random()) < .25:
            g.locator("#nav-table" if self.phone else r.choice(["#nav-players", "#nav-ledger", "#nav-games"])).click()
            g.wait_for_timeout(250)
            if self.phone:
                g.locator(r.choice(["#tab-ledger", "#tab-games", "#tab-players"])).click()
        elif n < .4:
            g.keyboard.press("Escape")
        elif n < .5:
            g.locator("#table .seat .plate").first.click()
        elif n < .6 and not self.phone:
            g.keyboard.press(r.choice(["l", "h", "w"]))
        elif n < .65:
            g.locator("#nav-chat").click()
            g.locator("#room textarea:visible, #room input[type=text]:visible").first.fill(WORDS)
            g.keyboard.press("Enter")
            g.keyboard.press("Escape")

    def tidy(self):
        for _ in range(3):
            self.g.keyboard.press("Escape")


def play(people, seconds):
    end = time.time() + seconds
    while time.time() < end:
        for p in people:
            try:
                p.step()
            except Error:  # what it meant to press has gone, or something lies over it: as in life
                p.tidy()
        people[0].g.wait_for_timeout(60)


def cpu(pid):
    f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")


def rows(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute("SELECT who, kind, what, how, n FROM events").fetchall()
    finally:
        db.close()


def check(people, out, need):
    """Things done on purpose, each with what has to come of it. The table goes on under it."""
    host, phone = people[0], people[1]
    for p, tag in ((host, "laptop"), (phone, "phone")):
        g = p.g
        p.tidy()
        p.sent.clear()
        g.keyboard.press("s")
        g.wait_for_timeout(500)
        if (you := g.locator("#panel .sections").get_by_role("tab", name="You")).is_visible():
            you.click()
        g.get_by_text("Appearance", exact=True).click()
        g.locator("#view-settings .goback").click()
        line = g.locator("#panel label.set", has_text="Share how I use the page")
        line.scroll_into_view_if_needed()
        g.wait_for_timeout(300)
        g.screenshot(path=out / f"setting-{tag}.png")
        need(line.locator("input").is_checked(), f"{tag}: not on at first")
        g.wait_for_timeout(11_000)
        got = {tuple(e[:2]) for e in p.ux()}
        need({("open", "settings"), ("open", "look"), ("press", "in-settings"), ("press", "back")} <= got and got & {("left", "look"), ("shut", "look")}, f"{tag}: of the settings only {sorted(got)}")
        line.locator("input").click()
        p.sent.clear()
        g.keyboard.press("Escape")
        g.locator("#nav-chat").click()
        g.wait_for_timeout(300)
        p.tidy()
        g.wait_for_timeout(12_000)
        need(not p.sent, f"{tag}: switched off, and it sends {p.sent[:2]}")
        g.evaluate("import('/static/looks.js').then(m => m.setLook('usage', true))")
    g = host.g
    host.sent.clear()
    g.evaluate("""() => { const b = document.querySelector('.pills .rabbit'), c = b.cloneNode(true); c.hidden = false; c.disabled = true; c.id = 'vain'; c.style.cssText = 'position:fixed;left:200px;top:300px;z-index:9999'; b.parentNode.append(c); }""")
    g.locator("#vain").click(force=True)
    g.evaluate("document.querySelector('#vain').remove()")
    g.evaluate("dispatchEvent(new ErrorEvent('error', { message: 'x', filename: location.origin + '/static/app.js', lineno: 7, error: Object.assign(new TypeError('null is not a function: Zebulon'), { stack: '' }) }));0")
    g.wait_for_timeout(11_000)
    got = host.ux()
    need(["dead", "rabbit", "off", 1] in got, f"a press on a switched off button: {got}")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--out", type=Path, default=Path("out"))
    a.add_argument("--seconds", type=int, default=60)
    a.add_argument("--cost", default="")
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    tree = HERE if a.cost in ("", "on", "off") else Path(a.cost).resolve()
    port, bad = free_port(), []
    base = f"http://127.0.0.1:{port}"

    def need(ok, what):
        ok or bad.append(what)

    with tempfile.TemporaryDirectory(dir=a.out) as d:
        env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(port), "POKER_DB": f"{Path(d).resolve()}/poker.db"}
        with open(f"{d}/log", "w") as log:
            server = subprocess.Popen([project_python(), "-m", "poker.server"], cwd=tree, env=env, stdout=log, stderr=log)
        try:
            time.sleep(3)
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                people = [Person(browser, i, a.cost == "off") for i in range(6)]
                g = people[0].g
                g.goto(base + "/")
                g.locator("#open").click()
                f = g.locator("#create")
                f.get_by_label("Your name", exact=True).fill(NAMES[0])
                f.get_by_label("Table name").fill("Velvet Room")
                f.locator("[name=pin]").fill("135790")
                f.locator("button.red").click()
                g.wait_for_url("**/t/*")
                for p in people[1:]:
                    p.g.goto(g.url)
                    p.g.locator("#to-ask").click(timeout=8000)
                    p.g.locator("#ask input[name=name]").fill(p.name)
                    p.g.locator("#ask-go").click()
                    ok = g.locator(".notice").get_by_role("button", name="Approve").first
                    ok.wait_for(timeout=9000)
                    g.wait_for_timeout(500)
                    ok.click()
                    p.g.wait_for_function("()=>!document.querySelector('#room').hidden", timeout=9000)
                g.locator(".notice").get_by_role("button", name="Start").click()
                play(people, 5)
                for p in people:
                    p.sent.clear()
                    p.g.evaluate("window.__f=[];window.__gap=0;0")
                    p.was = p.busy()
                was, at = cpu(server.pid), time.time()
                play(people, a.seconds)
                took = time.time() - at
                frames = [p.g.evaluate("[window.__f, window.__gap]") for p in people]
                long = sorted(x for f, _ in frames for x in f)
                print(json.dumps({"mode": a.cost or "check", "seconds": round(took), "server_cpu_percent": round(100 * (cpu(server.pid) - was) / took, 2),
                                  "page_ms_of_work_a_second": round(statistics.mean((p.busy() - p.was) / took for p in people), 1), "slow_frames_a_minute_each": round(len(long) / 6 / took * 60, 1),
                                  "slow_frames_median_ms": round(statistics.median(long)) if long else 0, "longest_frame_each_ms": [round(max(f, default=0)) for f, _ in frames], "longest_gap_each_ms": [round(x) for _, x in frames],
                                  "ux_bytes_a_minute_each": round(sum(len(t) for p in people for t in p.sent) / 6 / took * 60), "ux_batches_a_minute_each": round(sum(len(p.sent) for p in people) / 6 / took * 60, 1)}), flush=True)
                if not a.cost:
                    check(people, a.out, need)
                bad += [f"{p.name}: page error: {x}" for p in people for x in p.bad]
                code = g.url.rsplit("/", 1)[1]
                browser.close()
        finally:
            server.terminate()
            server.wait(20)
        need(not (said := Path(d, "log").read_text()), f"the server says {said[-300:]}")
        if tree == HERE:
            shutil.copy(f"{d}/ux.db", a.out / "ux.db") if Path(d, "ux.db").exists() else need(a.cost == "off", "no file")
    if not a.cost:
        text = (a.out / "ux.db").read_bytes()
        need(not [x for x in (*NAMES, WORDS, "sauce", "Velvet", code) if x.encode() in text], "something private is in the file")
        got = rows(a.out / "ux.db")
        need(len({r[0] for r in got}) == 6, f"{len({r[0] for r in got})} people in the file")
        need({"page", "press", "open", "left", "shut", "turn", "did", "speed", "set", "error", "slow"} <= {r[1] for r in got}, f"kinds: {sorted({r[1] for r in got})}")
        need(any(r[1:3] == ("press", "act") for r in got) and {r[2] for r in got if r[1] == "page"} == {"phone", "laptop"}, "no turns, or no phones")
        other, every = (sum(r[4] for r in got if r[1] == "press" and (r[2] == "other" or not o)) for o in (1, 0))
        need(other < every / 10, f"{other} of {every} presses have no name")
        subprocess.run([project_python(), "tools/ux_report.py", a.out.resolve() / "ux.db", "--html", a.out.resolve() / "report.html"], cwd=HERE, check=True, stdout=open(a.out / "report.json", "w"))
    print(f"{len(bad)} problems", *bad, sep="\n")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
