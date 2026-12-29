"""The wait list on real pages, against a real server in this process: asking at a full table, the line, the host's side, "Your seat is ready" with watching on and off, by press and by key.
  python tools/check_wait.py [--out DIR] [--size NAME,..]     Then LOOK at the pictures."""
import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT), str(ROOT / "tests"), *map(str, ROOT.glob(".venv/lib/python3*/site-packages"))]
from check_table import sync_playwright  # noqa: E402
import test_server_helpers as helpers  # noqa: E402
from poker.table import Clock  # noqa: E402

SIZES = {"low-phone": (360, 560), "iphone": (390, 664), "sideways": (740, 360), "upright-tablet": (820, 1100), "plain-laptop": (1366, 768)}
FITS = """()=>{const bad=[],top=[...document.querySelectorAll('dialog[open]')].pop(),shown=e=>e.getBoundingClientRect().width&&getComputedStyle(e).visibility!='hidden';
 const L=top?[...top.querySelectorAll('button')]:document.querySelector('#gate').hidden?[...document.querySelectorAll('#table .pills button, #notices .notice:first-child button, #panel button')]:[...document.querySelectorAll('#gate button')];
 for(const e of L.filter(shown)){const r=e.getBoundingClientRect(),n=e.textContent.slice(0,30);
  if(e.scrollWidth>e.clientWidth+1)bad.push(n+' is cut');if(r.left<-.5||r.right>innerWidth+.5)bad.push(n+' is outside');if(!e.closest('#panel,#notices')&&r.height<(innerHeight<500&&e.closest('.pills')?35:e.closest('.pills')?40:43))bad.push(`${n} is ${Math.round(r.height)} high`);
  if(e.closest('#panel')&&r.height<30)bad.push(`${n} is ${Math.round(r.height)} high`)}
 const P=[...document.querySelectorAll('#table .pills button')].filter(shown).map(e=>[e.textContent,e.getBoundingClientRect()]);
 for(const e of document.querySelectorAll('#table .plate'))for(const [n,a] of top?[]:P){const b=e.getBoundingClientRect(),w=Math.min(a.right,b.right)-Math.max(a.left,b.left),h=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);if(w>3&&h>3)bad.push(n+' lies on a seat')}
 if(document.documentElement.scrollWidth>innerWidth)bad.push('scrolls sideways');return bad}"""


def go(pw, size, out):
    bad, (w, h) = [], SIZES[size]
    b = pw.chromium.launch()

    def page(s, p, path=True):
        c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, has_touch=w < 1000, is_mobile=w < 500, reduced_motion="reduce")
        c.add_init_script("window.played=[]")
        if p:
            c.add_cookies([{"name": "id", "value": p.cookie, "url": s.url}])
        g = c.new_page()
        g.set_default_timeout(9000)
        g.on("pageerror", lambda e: bad.append(f"page error: {str(e)[:200]}"))
        return g

    def shot(g, what):
        g.wait_for_timeout(500)
        g.screenshot(path=out / f"{size}-{what}.png")
        bad.extend(f"{what}: {x}" for x in g.evaluate(FITS))

    def need(ok, what):
        if not ok:
            bad.append(what)

    def pills(g):
        return [x.strip() for x in g.locator(".pills button:visible").all_inner_texts()]

    def players(g):
        g.keyboard.press("p")
        g.locator("#panel h3", has_text="Waiting:").scroll_into_view_if_needed()

    for watch in (True, False):
        with tempfile.TemporaryDirectory() as tmp, helpers.site(Path(tmp) / "p.db", clock=Clock(seat=12), limits=helpers.FREE) as s:
            ps = helpers.table(s, 6, watch=watch)
            t = s.room(ps[0].code).table
            object.__setattr__(s.server.config, "origin", s.url)
            s.server.cookie = "id"
            url, tag = f"{s.url}/t/{ps[0].code}", "" if watch else "-no-watching"

            def let_in(name):
                helpers.Player(s, name).http("POST", f"/api/t/{ps[0].code}/request", {"name": name}, origin=s.url)
                st = ps[0].wait(lambda st: any(r["name"] == name for r in st["requests"]))
                ps[0].do("approve", request=next(r["id"] for r in st["requests"] if r["name"] == name))

            host = page(s, ps[0])
            host.goto(url)
            host.wait_for_selector("#table .plate")
            g = page(s, None)
            g.goto(url)
            g.click("#to-ask")
            g.fill("#ask [name=name]", "Bartholomew")
            g.click("#ask-go")
            host.locator(".notice", has_text="wants to wait").wait_for()
            shot(host, f"host-asked{tag}")
            host.locator(".notice button", has_text="Approve").click() if w < 900 else host.keyboard.press("Shift+A")
            ps[0].wait(lambda st: st["waitlist"])
            let_in("Zoe")
            if watch:
                g.locator(".seatme", has_text="1st in line").wait_for()
                shot(g, "in-line")
                need(pills(g) == ["1st in line", "Stop watching"], f"buttons {pills(g)}")
                g.click(".seatme")
                shot(g, "in-line-menu")
                need(g.evaluate("document.activeElement.textContent") == "Stay in line", "Enter would take them off the list")
                g.keyboard.press("Escape")
                players(g)
                shot(g, "line-seen")
                need(not g.locator("#panel button:visible", has_text="To the front").count(), "tools for somebody who waits")
                g.keyboard.press("p")
                players(host)
                shot(host, "host-line")
                host.get_by_role("button", name="Move Zoe to the front of the wait list").click()
                g.locator(".seatme", has_text="2nd in line").wait_for()
                host.get_by_role("button", name="Move Bartholomew to the front of the wait list").click()
                g.locator(".seatme", has_text="1st in line").wait_for()
                host.get_by_role("button", name="Take Zoe off the wait list").click()
                shot(host, "host-remove")
                host.locator("dialog[open] button", has_text="Remove").click()
                helpers.wait_for(lambda: len(t.waitlist) == 1)
                host.wait_for_selector("dialog[open]", state="detached")
                host.keyboard.press("p")
            else:
                g.get_by_role("heading", name="1st in line").wait_for()
                shot(g, f"in-line{tag}")
            ps[3].post("leave")
            if watch:
                g.locator(".seatme.ready").wait_for()
                shot(g, "ready")
                need("turnnote" in g.evaluate("window.played"), f"no sound: {g.evaluate('window.played')}")
                need(g.title().startswith("Your seat: "), "nothing in the title")
                need([x.split("\n")[0].split(",")[0].rstrip("2") for x in pills(g)] == ["Your seat is ready", "Pass"], f"buttons {pills(g)}")
                g.click(".unwatch") if w < 900 else g.keyboard.press("2")
                g.locator(".seatme", has_text="1st in line").wait_for()
                shot(g, "passed")
                let_in("Kit")  # gets the seat that nobody in line wanted
                ps[0].do("kick", person=next(p["id"] for p in ps[0].wait(lambda st: len(st["people"]) == 6)["people"] if p["name"] == "Kit"))
                g.locator(".seatme.ready").wait_for()
                g.wait_for_timeout(500)
                g.click(".seatme") if w < 900 else g.keyboard.press("1")
            else:
                g.get_by_role("heading", name="Your seat is ready").wait_for(timeout=12000)
                shot(g, f"ready{tag}")
                need("turnnote" in g.evaluate("window.played"), f"no sound: {g.evaluate('window.played')}")
                g.locator("#say-do button", has_text="Sit down").click()
            helpers.wait_for(lambda: any(p.name == "Bartholomew" for p in t.people.values()))
            g.locator("#room:not([hidden]) .plate", has_text="You").first.wait_for()
            shot(g, f"seated{tag}")
            if watch:
                last = page(s, None)  # somebody who watches at a full table
                last.goto(url)
                last.click("#to-watch")
                last.fill("#ask [name=name]", "Ines")
                last.click("#ask-go")
                host.locator(".notice", has_text="wants to watch").wait_for()
                host.wait_for_timeout(500)  # a press at once was meant for what stood there before
                host.locator(".notice button", has_text="Approve").click()
                last.locator(".seatme", has_text="Join the wait list").wait_for()
                shot(last, "full")
                last.click(".seatme")
                shot(last, "join")
                last.locator("dialog[open] button", has_text="Join").click()
                last.locator(".seatme", has_text="Asked for a seat").wait_for()
                players_row = host.locator(".notice", has_text="who is watching")
                players_row.wait_for()
                # who had a seat tonight and comes back when it is taken: into the line with one press
                back = page(s, ps[4])
                back.goto(url)
                back.wait_for_selector("#table .plate")
                ps[4].post("leave")
                helpers.wait_for(lambda: len(t.people) == 5)
                let_in("Max")
                back.goto(url)
                back.get_by_role("button", name="Join the wait list").wait_for()
                shot(back, "again-full")
                back.get_by_role("button", name="Join the wait list").click()
                back.locator(".seatme", has_text="1st in line").wait_for()
                need(not any(r["name"] == ps[4].name for r in ps[0].state["requests"]), "the host was asked about somebody who had a seat")
                # a day without the host
                heir = page(s, ps[1])
                heir.goto(url)
                heir.wait_for_selector("#table .plate")
                need("take_host" not in t.view_for(ps[1].state["you"]["id"], time.time())["you"]["can"], "taking over while the host is here")
                host.context.close()
                ps[0].ws.close()
                helpers.wait_for(lambda: t.host not in t.online)
                t.host_seen -= 25 * 3600
                ps[2].do("chat", text="Where is Maya?")
                heir.wait_for_timeout(500)
                heir.locator("#nav-settings:visible, #nav-table:visible").first.click()
                if heir.locator("#tab-settings").is_visible():
                    heir.locator("#tab-settings").click()
                heir.get_by_role("button", name="Take over as host").wait_for()
                shot(heir, "a-day-without-host")
                heir.get_by_role("button", name="Take over as host").click()
                shot(heir, "take-over")
                heir.locator("dialog[open]").get_by_role("button", name="Take over", exact=True).click()
                helpers.wait_for(lambda: t.host in t.people and t.people[t.host].name == ps[1].name)
            for x in b.contexts:
                x.close()
    b.close()
    return [f"{size} {x}" for x in bad]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/waitlist"))
    ap.add_argument("--size", default=",".join(SIZES))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    found = []
    with sync_playwright() as pw:
        for size in a.size.split(","):
            try:
                found += go(pw, size, out)
            except Exception as e:
                found.append(f"{size} stopped: {type(e).__name__} {str(e)[:500]}")
    print("\n".join(found), f"\n{len(found)} problems, pictures in {out}")
    sys.exit(bool(found))
