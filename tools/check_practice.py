"""Play with bots, on a real server: from the start page to finished hands with two taps, on two phones and a desktop. Nothing off the screen, no errors,
nothing that is only for friends, and the way back to a new table. Then open-face against one and two bots: whole hands, leaving a match, other terms, the end by the stop loss.
  ~/code/games/games/venv/bin/python tools/check_practice.py [--hands 1] [--only poker|openface] [--size 360] [--out DIR]"""
import argparse, json, os, random, re, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from ports import free_port

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), *map(str, ROOT.glob(".venv/lib/python3*/site-packages"))]
from poker import bots  # noqa: E402
ROWS = re.search(r'CHECK = """(.*?)"""', (ROOT / "tools/check_ofc.py").read_text(), re.S)[1]
AROUND = re.search(r'AROUND = """(.*?)"""', (ROOT / "tools/check_openface.py").read_text(), re.S)[1]
SIZES = {"360": (360, 560), "390": (390, 664), "laptop": (1366, 768)}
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
    g.locator("#bots").click()
    d = g.locator("dialog[open]")
    need(d.get_by_role("radio", name="3").is_checked() and d.get_by_role("radio", name="Poker").is_checked(), "not three bots and poker at first")
    g.wait_for_timeout(400)
    shot("0-choice")
    r = d.bounding_box()
    need(r["y"] >= 0 and r["y"] + r["height"] <= h + 1 and d.evaluate("d=>d.scrollHeight<=d.clientHeight+1"), f"the choice does not fit: {r}")
    d.get_by_text("Open-face").click()
    need(d.locator(".seg label:visible").count() == 4 and d.get_by_role("radio", name="1").is_checked(), "open-face is for one or two bots")
    shot("0-choice-openface")
    d.get_by_text("Poker", exact=True).click()
    many = {"360": 5, "390": 1, "laptop": 3}[name]
    d.get_by_text(str(many), exact=True).click()
    start = time.time()
    d.get_by_role("button", name="Play").click()
    g.wait_for_selector(".card.mine, .question:not([hidden])", timeout=20000)  # the first button may be yours, and then you pick the game
    dealt = time.time() - start
    need(dealt < 12, f"{dealt:.1f} s from the tap to the game")
    g.wait_for_timeout(1500)
    shot("1-table")
    need(g.locator("#game small").inner_text() == "Practice" or "next hand" in g.locator("#game small").inner_text(), "Practice does not stand at the top")
    need(not g.locator("#nav-link").is_visible(), "Copy link at a practice table")
    need(g.locator(".ptable .seat:not(.empty) .plate").count() == many + 1, f"not {many + 1} at the table")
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
    g.keyboard.press("s"); g.get_by_role("tab", name="Host").click(); g.wait_for_timeout(300)
    need(not g.get_by_label("Lock the table").is_visible(), "Lock at a practice table")
    g.keyboard.press("p")
    before = list(errs)  # after this the page may still ask about the table it has just closed, and hear 404
    g.get_by_role("button", name="New table with friends").click()
    try: g.wait_for_url(base + "/", timeout=12000)
    except Exception: need(False, "New table with friends does not lead to the start page")
    need(g.locator("#create").is_visible(), "no form for a new table")
    ctx.close()
    return bad + ["page error: " + e for e in before], dealt, done, seen


def openface(browser, base, name, out, hands, many):
    """hands whole ones, then the match is left and played again with jokers and a stop loss of 10 points."""
    w, h = SIZES[name]
    phone, bad, errs, now = w < 900, [], [], {}
    need = lambda ok, what: ok or what in bad or bad.append(what)
    ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=phone, has_touch=phone, device_scale_factor=2 if phone else 1)
    g = ctx.new_page()
    g.on("pageerror", lambda e: errs.append(str(e)[:200]))
    g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))

    def hear(text):
        if type(text) is str and (m := json.loads(text)).get("type") == "state": now["s"] = m
    g.on("websocket", lambda ws: ws.on("framereceived", hear))
    shot = lambda n: g.screenshot(path=f"{out}/{name}-of{many}-{n}.png")
    last = lambda: now["s"]["openface"]["matches"][-1]

    def check(when):
        rows = g.evaluate(ROWS) if g.locator("#openface .ofc:visible").count() else []
        if g.locator("#openface .after:visible").count(): rows = [x for x in rows if not re.fullmatch("your cards are 3[0-5] wide", x)]
        for x in [*rows, *g.evaluate(AROUND)]: need(False, f"{when}: {x}")

    def until(ok, what, seconds=30):
        end = time.time() + seconds
        while not ok():
            if time.time() > end: raise RuntimeError(what)
            g.wait_for_timeout(50)

    def play(stop, pictures=""):
        """Sets cards by tap until stop() is true. pictures: a name for those of the first hand."""
        seen, end = set(), time.time() + 400
        while not stop():
            if time.time() > end: raise RuntimeError("the hand does not end")
            m = last()
            mine = m["running"] and m["hand"].get("mine")
            if not mine or not mine["now"]:
                if pictures and m["running"] and "wait" not in seen and mine: seen.add("wait"); g.wait_for_timeout(500); shot(f"{pictures}-waiting"); check("waiting")
                g.wait_for_timeout(50)
                continue
            want, cards, at = bots.openface_set(now["s"], random.Random(), 3), mine["cards"], mine["round"]
            try:
                g.wait_for_function("n=>document.querySelectorAll('.hand3 .card').length===n", arg=len(cards), timeout=10000)
            except Exception:
                need(False, "your cards do not lie there"); shot("no-cards"); raise
            g.wait_for_timeout(600)
            if pictures and at not in seen: seen.add(at); shot(f"{pictures}-round{at}"); check(f"round {at}")
            for row, key in enumerate(("front", "middle", "back")):
                for k in want[key]:
                    there = g.locator(".hand3 .card").evaluate_all("L=>L.map(e=>e.code)")
                    g.locator(".hand3 .card").nth(there.index(cards[k]["card"])).click(position={"x": 10, "y": 18})
                    g.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
                    g.wait_for_timeout(220)
            if pictures and f"set{at}" not in seen: seen.add(f"set{at}"); shot(f"{pictures}-round{at}-set"); check(f"round {at}, set")
            g.locator(".set3").click()
            until(lambda: not last()["running"] or not (x := last()["hand"].get("mine")) or x["round"] != at or not x["now"], "the cards do not count", 8)

    g.goto(base + "/")
    g.locator("#bots").click()
    d = g.locator("dialog[open]")
    d.get_by_text("Open-face").click()
    d.get_by_text(str(many), exact=True).click()
    start = time.time()
    d.get_by_role("button", name="Play").click()
    g.wait_for_url("**/openface")
    until(lambda: "s" in now and now["s"]["openface"], "no match")
    g.wait_for_selector(".ofc")
    took = time.time() - start
    need(took < 5, f"{took:.1f} s from the tap to the game")
    try:
        for n in range(1, hands + 1):
            play(lambda: last()["number"] > n or not last()["running"] and last()["number"] == n, "1-first" if n == 1 else "")
            if n == 1:
                for i in range(4): g.wait_for_timeout(1500); shot(f"2-end{i}")
                check("the end")
            until(lambda: last()["number"] > n or last()["over"], "no next hand", 20)
            if last()["over"]: break
        if not last()["over"]:
            play(lambda: not last()["running"])
            leave = g.get_by_role("button", name="Leave the match")
            leave.wait_for(timeout=10000)
            leave.click()
            until(lambda: last()["over"], "the match goes on without you", 10)
        g.wait_for_timeout(800); shot("3-over"); check("over")
        need(g.get_by_role("button", name="Play again").is_enabled(), "no Play again against bots")
        before = last()["match"]
        g.get_by_role("button", name="Other terms").click()
        d = g.locator("dialog[open]")
        d.get_by_label("Stop loss in points").fill("10"); d.get_by_label("Two jokers").check()
        g.wait_for_timeout(300); shot("4-terms")
        d.get_by_role("button", name="Challenge").click()
        g.wait_for_timeout(300); shot("4-asked")
        until(lambda: last()["match"] != before, "the bots do not answer", 15)
        need(last()["jokers"] and last()["stop"] == 10, "not the terms that were asked for")
        while not last()["over"]:
            play(lambda: not last()["running"] and (last()["over"] or last()["next"]))
            if not last()["over"]:
                until(lambda: last()["running"] or last()["over"], "no next hand", 20)
        need(last()["over"]["why"] == "stop", f"over: {last()['over']['why']}")
        g.wait_for_timeout(6500); shot("5-stop"); check("the stop loss")
        g.get_by_role("button", name="Close").click(); g.wait_for_timeout(300); shot("6-door"); check("the door")
        need("link" not in g.locator("#openface").inner_text().lower() and not g.get_by_role("button", name="End the game").count(), "something for friends at a table with bots")
        before = list(errs)
        g.locator("#openface header").get_by_role("link", name="Leave").click()
        g.wait_for_url(base + "/", timeout=12000)
        g.locator("#bots").click()
        need(g.get_by_role("radio", name="Open-face").is_checked() and g.locator("dialog[open]").get_by_role("radio", name=str(many)).is_checked(), "what was played last is not chosen")
        errs[:] = before
    except Exception as e:
        shot("broken"); need(False, f"{type(e).__name__}: {str(e)[:200]}")
    ctx.close()
    return bad + ["page error: " + e for e in errs], took


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["poker", "openface"]); ap.add_argument("--size", choices=SIZES)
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
                for name, many in [(n, k) for n in SIZES for k in (1, 2) if o.only != "poker" and o.size in (None, n)]:
                    bad, took = openface(b, base, name, o.out, o.hands, many)
                    total += len(bad); print(("FAIL " if bad else "ok   ") + f"{name}: open-face with {many}, in the game after {took:.1f} s", flush=True)
                    for x in bad[:12]: print("       " + x)
                for name in SIZES if o.only != "openface" else ():
                    if o.size not in (None, name): continue
                    bad, dealt, done, seen = visit(b, base, name, o.out, o.hands)
                    total += len(bad); print(("FAIL " if bad else "ok   ") + f"{name}: in the game after {dealt:.1f} s, {done} hands, pressed {sorted(seen)}", flush=True)
                    for x in bad[:12]: print("       " + x)
                b.close()
        finally:
            server.send_signal(signal.SIGTERM); server.wait(10)
    print(f"{total} problems, pictures in {o.out}"); sys.exit(bool(total))
