"""The end of a game, with a server and real pages: the host ends it, what host, guest, who left, who watches and a stranger see, ticks, open again, the new table, and the list on the home page.
`--only list`: ending, closing, leaving and taking off the list from the home page, and closing a table that never started in its settings.
  ~/code/games/games/venv/bin/python tools/check_done.py [--size WxH] [--port N]   Pictures in ~/data/mixed-games/shots/done. Get 0 problems, then LOOK at them."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from ports import free_port

ROOT, OUT = Path(__file__).resolve().parent.parent, Path.home() / "data/mixed-games/shots/done"
SIZES = ["360x560", "390x664", "740x360", "820x1100", "1366x768"]
POST = "async([path,body])=>{const r=await fetch(path,{method:'POST',body:JSON.stringify(body)});return [r.status,await r.json()]}"
CUT = """()=>[...document.querySelectorAll('.over:not([hidden]) :is(.btn,b,small,h1,label),.notice .btn,dialog[open] .btn')].filter(e=>e.checkVisibility()&&((e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1&&e.matches('.btn'))&&getComputedStyle(e).display!=='inline'||e.getBoundingClientRect().right>innerWidth+1)).map(e=>e.textContent)"""


def settings(g):
    """Your seat, wherever this screen has it: a phone has one button for the table, and tabs in there."""
    g.locator("#nav-settings:visible, #nav-table:visible").first.click()
    if g.locator("#tab-settings").is_visible(): g.locator("#tab-settings").click()


def check(pw, size, base):
    bad, errs = [], []
    w, h = map(int, size.split("x"))
    browser = pw.chromium.launch()

    def need(ok, what):
        ok or bad.append(what)

    def person():
        c = browser.new_context(viewport={"width": w, "height": h}, has_touch=w < 900, is_mobile=w < 900, device_scale_factor=2 if w < 900 else 1, reduced_motion="reduce")
        g = c.new_page()
        g.set_default_timeout(45000)
        g.on("pageerror", lambda e: errs.append(str(e)[:200]))
        g.goto(base)
        g.wait_for_selector("#create")
        return g

    def shot(g, name):
        g.wait_for_timeout(400)
        need(not (cut := g.evaluate(CUT)), f"{name}: cut off {cut}")
        g.screenshot(path=OUT / f"{size}-{name}.png")

    def said(g, words):
        g.wait_for_function("w=>document.body.innerText.includes(w)", arg=words)

    def approve(g):
        g.locator(".notice [data-role=yes]").first.click(delay=30)

    host, guest, left, eyes, stranger = (person() for _ in range(5))
    try:
        code = host.evaluate(POST, ["/api/tables", {"title": "Friday night", "name": "Maya", "stack": 1000, "pin": "135790", "games": ["nlhe"], "stakes": {"small_blind": 5, "big_blind": 10}}])[1]["code"]
        at = f"{base}/t/{code}"
        host.goto(at)
        for g, body in ((guest, {"name": "Leo"}), (left, {"name": "Bartholomew"}), (eyes, {"name": "Noor", "watch": True})):
            g.evaluate(POST, [f"/api/t/{code}/request", body])
            said(host, body["name"])
            host.wait_for_timeout(600)
            approve(host)
            g.goto(at)
            g.wait_for_selector("#room:not([hidden])")
        host.locator(".notice").get_by_role("button", name="Start").click(delay=30)

        def fold(two=False):
            """Whoever's turn it is folds, until the hand is over."""
            for _ in range(200):
                if two and host.locator(".notice", has_text="The last round is over").count(): return
                for g in (host, guest) if two else (host, guest, left):
                    b = g.locator("section.bar[aria-label='Your action']:not(.wait) .a.fold")
                    if b.count() and b.first.is_enabled():
                        b.first.click()
                        host.wait_for_timeout(900)
                        return
                host.wait_for_timeout(100)
            raise AssertionError("nobody can fold")
        fold(); fold()
        host.wait_for_timeout(5000)
        settings(left)
        left.get_by_role("button", name="Leave table").click()
        left.locator("dialog[open]").get_by_role("button", name=re.compile("^Leave( now.*)?$")).last.click()  # in a hand: now, not after it
        said(left, "You left the table")
        settings(host)
        host.get_by_role("tab", name="Host").click()
        shot(host, "settings")
        need(guest.locator("#set-host").is_hidden() and not guest.get_by_role("button", name="End the game").count(), "a guest finds End the game")
        host.get_by_role("button", name="End the game").click()
        shot(host, "question")
        host.locator("dialog[open]").get_by_role("button", name="End the game").click()
        host.wait_for_timeout(500)
        if not host.locator("#over").is_visible():
            need(host.get_by_role("button", name="Let the game go on").is_visible(), "cannot be taken back in the last hand")
            host.locator("#panel").get_by_role("button", name="Close panel").click()
            need("Last hand" in host.locator("#game").inner_text(), "the bar does not say Last hand")
            shot(host, "last-hand")
            fold()
        for g, name in ((host, "host"), (guest, "guest"), (eyes, "watcher")):
            g.locator("#over").wait_for(timeout=20000)
            shot(g, name)
        need(host.evaluate("()=>new Set([...document.querySelectorAll('#over > ul')].map(e=>Math.round(e.getBoundingClientRect().left))).size===1"), "the lists do not stand in one column")
        need("Leo" in host.locator("#over .nets").inner_text() and "Bartholomew" in host.locator("#over .nets").inner_text(), "somebody is missing in the results")
        need(not eyes.locator("#over .nets").count(), "a watcher sees the ledger")
        need(not guest.locator("#over").get_by_role("button", name="Play again").count() and not guest.locator("#over").get_by_role("button", name="Open").count(), "a guest has the host's buttons")
        boxes = [g.locator("#over input").first for g in (host, guest) if g.locator("#over input").count()]
        need(boxes, "nobody can tick a payment")
        boxes[0].check()
        for g in (host, guest):
            g.wait_for_function("()=>document.querySelector('#over .settle .paid')")
        shot(guest, "paid")
        settings(guest)
        shot(guest, "guest-settings")
        need(not guest.get_by_role("button", name="Leave table").is_visible(), "Leave is there when it is over")
        guest.locator("#panel").get_by_role("button", name="Close panel").click()
        guest.locator("#nav-hands").click()
        shot(guest, "hands")
        need(guest.locator("#review").is_visible(), "no hand history")
        guest.locator("#nav-hands").click()
        guest.reload()
        guest.locator("#over .nets").wait_for()
        for g, name in ((left, "left"), (stranger, "stranger")):
            g.goto(at)
            said(g, "Game over" if g is left else "The game is over")
            shot(g, name)
        need(left.locator("#s-over .own").count() == 1, "who left does not find their line")

        host.locator("#over").get_by_role("button", name="Open this game again").click()
        host.locator("#over").wait_for(state="hidden")
        need("The game is paused" in host.locator("#notices").inner_text(), "open again: no pause")
        shot(host, "open-again")
        settings(host)
        host.get_by_role("tab", name="Host").click()
        host.locator("#set-host").get_by_role("button", name="Resume").click()
        host.get_by_role("button", name="Last round", exact=True).click()
        host.locator("#panel").get_by_role("button", name="Close panel").click()
        for _ in range(4):
            if not host.locator(".notice", has_text="The last round is over").count(): fold(two=True)
            host.wait_for_timeout(5000)
        host.locator("dialog[open]", has_text="Settle up").wait_for()
        host.keyboard.press("Escape")
        host.wait_for_timeout(500)
        if host.locator("#panel.open").count(): host.locator("#panel").get_by_role("button", name="Close panel").click()
        shot(host, "last-round-over")
        host.locator(".notice").get_by_role("button", name="End the game").click()
        host.locator("dialog[open]").get_by_role("button", name="End the game").click()
        host.locator("#over").wait_for()
        host.locator("#over").get_by_role("button", name="Play again").click()
        host.wait_for_url(lambda u: "/t/" in u and code not in u)
        host.wait_for_selector("#room:not([hidden])")
        need(host.locator("#over").is_hidden(), "the new table is over")
        shot(host, "new-table")
        go = guest.locator("#over").get_by_role("button", name="Go to the new table")
        go.wait_for()
        shot(guest, "next")
        go.click()
        guest.wait_for_url(lambda u: "/t/" in u and code not in u)
        guest.locator("#to-ask").click()
        need(guest.input_value("#ask [name=name]") == "Leo" or guest.input_value("#ask [name=name]") == "", "another name in the form")
        shot(guest, "asks")
        for g, name in ((host, "home-host"), (left, "home-left")):
            g.goto(base)
            g.locator("#mine .done").wait_for()
            shot(g, name)
            need("Done" in g.locator("#mine .done").inner_text(), "the home page does not say Done")
        need(host.locator("#mine .entry").count() == 2 and "Back to" in host.locator("#mine .door").first.inner_text(), "the open table is not first")
        host.locator("#mine .done .door").click()
        host.locator("#over .nets").wait_for()
    except Exception as e:  # noqa: BLE001
        for g, n in ((host, "host"), (guest, "guest"), (left, "left")):
            g.screenshot(path=OUT / f"{size}-FAIL-{n}.png")
        bad.append(f"{type(e).__name__} {str(e)[:500]}")
    browser.close()
    return bad + errs


ROWS = """()=>{const E=[],box=e=>e.getBoundingClientRect(),all=[...document.querySelectorAll('#mine .entry')];
 for(const x of all){const d=box(x.querySelector('.door')),e=box(x.querySelector('.end')),n=x.innerText;
  if(e.width<44||e.height<44)E.push('small button: '+n);if(e.left<d.right-1)E.push('they overlap: '+n);if(e.right>innerWidth)E.push('off the screen: '+n);
  if(d.height>100)E.push('a tall row: '+n);if(!x.querySelector('.end').getAttribute('aria-label'))E.push('no name: '+n);
  for(const t of x.querySelectorAll('b,small'))if(t.scrollWidth>t.clientWidth+1)E.push('cut off: '+n)}
 if(document.documentElement.scrollWidth>innerWidth)E.push('scrolls sideways');return E}"""


def check_list(pw, size, base):
    bad, errs = [], []
    w, h = map(int, size.split("x"))
    browser = pw.chromium.launch()

    def need(ok, what):
        ok or bad.append(what)

    def person():
        g = browser.new_context(viewport={"width": w, "height": h}, has_touch=w < 900, is_mobile=w < 900, device_scale_factor=2 if w < 900 else 1, reduced_motion="reduce",
                                extra_http_headers={"X-Forwarded-For": f"10.0.{w % 250}.{h % 250}"}).new_page()  # new tables are counted per address
        g.set_default_timeout(20000)
        g.on("pageerror", lambda e: errs.append(str(e)[:200]))
        g.goto(base)
        g.wait_for_selector("#create")
        return g

    def shot(g, name):
        g.wait_for_timeout(400)
        for wrong in g.evaluate(ROWS) if g.locator("#mine").is_visible() else []: need(False, f"{name}: {wrong}")
        need(not (cut := g.evaluate(CUT)), f"{name}: cut off {cut}")
        g.screenshot(path=OUT / f"{size}-list-{name}.png")

    def new(g, title, name="Maya"):
        code = g.evaluate(POST, ["/api/tables", {"title": title, "name": name, "stack": 1000, "act_seconds": 15, "bank_seconds": 0, "pin": "135790", "games": ["nlhe"], "stakes": {"small_blind": 5, "big_blind": 10}}])[1]["code"]
        g.goto(f"{base}/t/{code}")
        g.wait_for_selector("#room:not([hidden])")
        return code

    def ask(g, code, name, yes=None):
        g.evaluate(POST, [f"/api/t/{code}/request", {"name": name}])
        if yes:
            yes.wait_for_function("w=>document.body.innerText.includes(w)", arg=name)
            yes.wait_for_timeout(600)
            yes.locator(".notice [data-role=yes]").first.click(delay=30)
            g.goto(f"{base}/t/{code}")
            g.wait_for_selector("#room:not([hidden])")

    def row(title): return me.locator("#mine .entry", has_text=title)

    def press(title, button, name):
        row(title).locator(".end").click()
        me.locator("dialog[open]").wait_for()
        shot(me, name)
        words = me.locator("dialog[open]").inner_text()
        me.locator("dialog[open]").get_by_role("button", name=button, exact=True).click()
        me.locator("dialog[open]").wait_for(state="detached")
        return words

    me, leo = person(), person()
    try:
        ended, played = new(me, "Friday night"), None
        for title in ("Friday night", "Mixed Mondays"):
            if title != "Friday night": played = new(me, title)
            ask(leo, played or ended, "Leo", me)
            me.wait_for_timeout(1000)  # a press right after the notice has changed was meant for what stood there before
            me.locator(".notice").get_by_role("button", name="Start").click(delay=30)
            if not played:
                for _ in range(100):
                    f = next((b for g in (me, leo) if (b := g.locator("section.bar[aria-label='Your action']:not(.wait) .a.fold")).count() and b.first.is_enabled()), None)
                    if f: break
                    me.wait_for_timeout(100)
                f.first.click()
                me.wait_for_timeout(1500)
                me.evaluate(POST, [f"/api/t/{ended}/end", {"do": "finish"}])
                me.locator("#over").wait_for(timeout=20000)
        theirs = new(leo, "Table of a friend with a long name", "Leo")
        ask(me, theirs, "Maya", leo)
        never = new(me, "ofc test")
        ask(leo, never, "Leo")
        me.goto(base)
        me.wait_for_function("()=>document.querySelectorAll('#mine .entry').length===4")
        need("You are hosting" in row("ofc test").inner_text() and "Leo is hosting" in row("a friend").inner_text(), "who hosts is not said")
        shot(me, "rows")
        row("Mixed Mondays").locator(".end").focus()
        me.keyboard.press("Enter")
        me.locator("dialog[open]").wait_for()
        me.keyboard.press("Escape")
        need(me.locator("#mine .entry").count() == 4, "Escape ended something")
        words = press("ofc test", "Close the table", "close")
        need("1 person wants to come in" in words, "nobody is told that somebody waits")
        need(row("ofc test").count() == 0, "the closed table is still in the list")
        leo.goto(f"{base}/t/{never}")
        leo.wait_for_function("()=>/closed|does not work/.test(document.body.innerText)")
        words = press("Mixed Mondays", "End the game", "end")
        need("30 days" in words and "played first" in words, "the question is not the one of the table")
        need("It ends when this hand is over" in row("Mixed Mondays").inner_text(), "the row says nothing of the last hand")
        shot(me, "ending")
        me.wait_for_function("()=>[...document.querySelectorAll('#mine .entry.done')].some(e=>e.innerText.includes('Mixed Mondays'))", timeout=120000)
        need("You:" in row("Mixed Mondays").inner_text(), "no result in the row")
        words = press("a friend", "Leave", "leave")
        need("1,000" in words and row("a friend").count() == 0, "left, and still in the list, or the chips are not said")
        words = press("Friday night", "Take it off", "off")
        need("Nothing is deleted" in words and "hand" in words and "results" in words, "what stays is not said")
        me.reload()
        me.wait_for_function("()=>document.querySelectorAll('#mine .entry').length===1")
        need(row("Friday night").count() == 0, "back after a reload")
        shot(me, "after")
        me.goto(f"{base}/t/{ended}")
        me.locator("#over .nets").wait_for()
        me.locator("#nav-hands").click()
        need(me.locator("#review").is_visible(), "the hands are gone")
        new(me, "Alone")
        settings(me)
        me.get_by_role("tab", name="Host").click()
        shut = me.locator("#set-host").get_by_role("button", name="Close the table")
        shut.scroll_into_view_if_needed()
        shot(me, "settings")
        shut.click()
        shot(me, "settings-question")
        me.locator("dialog[open]").get_by_role("button", name="Close the table").click()
        me.wait_for_url(base + "/")
        me.wait_for_function("()=>document.querySelectorAll('#mine .entry').length===1")
        need(row("Alone").count() == 0, "closed in the settings, and still in the list")
    except Exception as e:  # noqa: BLE001
        for g, n in ((me, "me"), (leo, "leo")): g.screenshot(path=OUT / f"{size}-list-FAIL-{n}.png")
        bad.append(f"{type(e).__name__} {str(e)[:500]}")
    browser.close()
    return bad + errs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--size")
    ap.add_argument("--only", choices=("end", "list"))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--port", type=int, default=free_port())
    a = ap.parse_args()
    OUT = a.out or OUT
    OUT.mkdir(parents=True, exist_ok=True)
    base, wrong = f"http://localhost:{a.port}", 0
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "POKER_DB": f"{d}/p.db", "POKER_ORIGIN": base, "POKER_INSECURE_COOKIES": "1", "POKER_PORT": str(a.port), "PYTHONPATH": str(ROOT)}
        server = subprocess.Popen([ROOT / ".venv/bin/python", "-m", "poker.server"], env=env, cwd=ROOT)
        try:
            for _ in range(200):
                try:
                    urllib.request.urlopen(base, timeout=1)
                    break
                except OSError:
                    time.sleep(.1)
            with sync_playwright() as pw:
                for size in [a.size] if a.size else SIZES:
                    bad = [x for name, do in (("end", check), ("list", check_list)) if a.only in (None, name) for x in do(pw, size, base)]
                    wrong += len(bad)
                    print(size, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
        finally:
            server.terminate()
            server.wait(10)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
