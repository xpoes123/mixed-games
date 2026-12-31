"""The start page by itself, with made-up answers in place of a server: no table, one, three and eight, long names, cents, the first visit, last time's settings, and all in the form.
Ending and leaving from it with a real server: tools/check_done.py --only list.
  ~/code/games/games/venv/bin/python tools/check_home.py [--size WxH] [--out DIR]   Pictures in ~/data/mixed-games/shots/home. Get 0 problems, then LOOK at them."""
import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path += [str(p) for p in ROOT.glob(".venv/lib/python3*/site-packages")]  # the server's packages, next to this venv's Playwright
from poker.presets import LIST, PRESETS  # noqa: E402

STATIC, OUT = ROOT / "poker/static", Path.home() / "data/mixed-games/shots/home"
SIZES = ["360x560", "390x664", "740x360", "820x1100", "1366x768", "1920x1080", "2560x1440"]
DAY, NOW = 86_400_000, time.time() * 1000
TYPES = {"js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "woff2": "font/woff2", "png": "image/png", "jpg": "image/jpeg", "mp4": "video/mp4"}


def table(title, names=(), here=0, begun=True, game="plo", ago=0, hosting=True, status="member", blinds=(5, 10), cents=False, **more):
    return {"status": status, "title": title, "host": "Maya", "watch": True, **({"hosting": True} if hosting else {}),
            "felt": {"names": list(names), "here": here, "begun": begun, "game": game, "blinds": list(blinds), "cents": cents, "used": NOW - ago, **more}}


def over(title, net, ago, cents=False):
    return {"status": "none", "title": title, "host": "Maya", "watch": True, "done": {"at": NOW - ago, "ledger": [{"person": "a", "net": net}], "you": ["a"], "cents": cents, "payments": []}}


MONDAYS = table("Mixed Mondays", ["Leo", "Priya", "Noor", "Sam"], 2)
LONG = "Bartholomew the 2nd!"
WORLDS = {
    "none": [],
    "one": [MONDAYS],
    "three": [table("Game night", ["Leo"], ago=DAY), MONDAYS, over("Sunday night", 1240, 2 * DAY)],
    "eight": [table("The Thursday game with everybody at Sam's", [LONG, "Wilhelmina of Orange", "Leo", LONG, "Jo"], 5, game="dealer", hosting=False), table("ofc test", begun=False), table("Alone", ["Leo", "Sam"], begun=False, here=0, ago=DAY),
              table("Cents", ["Leo"], 1, blinds=(10, 20), cents=True, ago=5000), table("A table with a very long name, 40 letters", ["Leo", "Sam"], hosting=False, ago=DAY), over("Saturday", -123450, 3 * DAY, True), over("Friday", 0, 4 * DAY), over("Sunday night in the garden house", 9999999, 5 * DAY)],
    "watch": [table("Mixed Mondays", ["Leo", "Priya"], 2, status="watching", hosting=False, blinds=(25, 50), cents=True, game="random")],
    "idle": [over("Sunday night", 1240, 2 * DAY), over("Game night", -310, 9 * DAY)],
}
LAST = {"title": "Tuesday night", **PRESETS["mixed_normal"]["settings"], "stakes": {"small_blind": 25, "big_blind": 50}, "cents": True, "stack": 7500, "act_seconds": 45, "side_amount": 250, "games": ["plo", "nlhe", "r-own"], "names": {"r-own": "Our game"}, "watch": False, "buy_min": 1000, "buy_max": 0}

LOOK = """(form)=>{const E=[],box=e=>e.getBoundingClientRect(),root=document.querySelector(form?'#lay':'#s-create'),seen=e=>e.checkVisibility({visibilityProperty:true})&&box(e).width>0;
 const name=e=>(e.getAttribute('aria-label')||e.innerText||e.name||e.className).slice(0,40);
 for(const e of [...root.querySelectorAll('button,a,input,select,summary')].filter(seen)){const r=box(e);if(e.matches('[type=radio],[type=checkbox]'))continue;
  if(r.width<43.5||r.height<(e.closest('.sits')?35:43.5))E.push(`small, ${r.width|0}x${r.height|0}: ${name(e)}`);if(r.left<-1||r.right>innerWidth+1)E.push('off the side: '+name(e));
  if(!form&&!(e.getAttribute('aria-label')||e.innerText.trim()))E.push('no name: '+e.outerHTML.slice(0,80))}
 for(const e of [...root.querySelectorAll('h1,b,small,span,button,p,legend')].filter(seen)){if(e.closest('svg')||e.matches('.felt,.in'))continue;const r=box(e);if(r.width<3)continue;
  if(getComputedStyle(e).display!=='inline'&&e.scrollWidth>e.clientWidth+1&&!e.matches('.pl'))E.push('cut off: '+name(e));if(r.left<-1||r.right>innerWidth+1)E.push('off the side: '+name(e))}
 if(document.documentElement.scrollWidth>innerWidth||(e=>e.scrollWidth>e.clientWidth+1)(form?root:document.querySelector('#gate')))E.push('scrolls sideways');
 if(!form){const cross=(a,b)=>{const p=box(a),q=box(b);return Math.min(p.right,q.right)-Math.max(p.left,q.left)>3&&Math.min(p.bottom,q.bottom)-Math.max(p.top,q.top)>4},text=e=>{const r=document.createRange();r.selectNodeContents(e);return {getBoundingClientRect:()=>r.getBoundingClientRect()}};
  const L=[...root.querySelectorAll('.pl,.in :is(.t,.s),.new h1,.terms,.chip,.yourname,.row,.pair2 .btn,.about')].filter(seen).map(e=>[name(e),e.matches('.t,.s,h1')?text(e):e]);const end=root.querySelector('.tbl .end');if(end&&seen(end))L.push(['End of the table',text(end)]);
  for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++)if(cross(L[i][1],L[j][1]))E.push(`${L[i][0]} lies over ${L[j][0]}`)}
 return E}"""


def one(pw, size, out):
    bad = []
    w, h = map(int, size.split("x"))
    browser = pw.chromium.launch()

    def need(ok, what):
        ok or bad.append(what)

    def page(world, last=None, answer=None, closed=False):
        tables = WORLDS[world]
        c = browser.new_context(viewport={"width": w, "height": h}, has_touch=w < 1000, is_mobile=w < 1000, device_scale_factor=2 if w < 900 else 1, reduced_motion="reduce")
        kept = [{"code": f"t{i}", "title": t["title"], "name": "Maya"} for i, t in enumerate(tables)] or ([] if world == "none" and not last else [{"code": "gone", "title": "x", "name": "Maya", "shut": 1}])
        c.add_init_script(f"if(!sessionStorage.once){{sessionStorage.once=1;localStorage.setItem('poker.tables',{json.dumps(json.dumps(kept))});" + (f"localStorage.setItem('poker.new',{json.dumps(json.dumps(last))});" if last else "") + "}")
        g, posted = c.new_page(), []
        g.on("pageerror", lambda e: need(False, f"page error: {str(e)[:200]}"))
        g.on("console", lambda m: m.type == "error" and "Failed to load" not in m.text and need(False, f"console: {m.text[:200]}"))

        def serve(route):
            path = route.request.url.split("table.test", 1)[1].split("?")[0]
            if path.startswith("/static/"):
                return route.fulfill(body=(STATIC / path[8:]).read_bytes(), content_type=TYPES[path.rsplit(".", 1)[1]])
            if path == "/api/presets": return route.fulfill(json=LIST)
            if path == "/api/tables":
                posted.append(route.request.post_data_json)
                return route.fulfill(**(answer(posted) if answer else {"json": {"code": "new"}}))
            if path.startswith("/api/t/t"): return route.fulfill(json=tables[int(path[8:])])
            if path.startswith("/api/"): return route.fulfill(status=404, json={"error": "not_found"})
            route.fulfill(body=(STATIC / "index.html").read_text() if path == "/" else (STATIC / "about.html").read_text() if path == "/about" else "<p>table</p>", content_type="text/html")
        c.route("**/*", serve)
        g.goto("http://table.test/")
        g.wait_for_function("()=>!document.querySelector('#s-create').matches('.wait,[hidden]')&&/ [\\d.]+\\//.test(document.querySelector('#open').textContent)")
        g.evaluate("document.fonts.ready")
        g.wait_for_timeout(250)
        return g, posted

    def look(g, name, form=False):
        for wrong in g.evaluate(LOOK, form): need(False, f"{name}: {wrong}")
        g.screenshot(path=out / f"{size}-{name}.png")

    def sight(g, sel, name):
        r = g.locator(sel).bounding_box()
        need(r and r["y"] >= 0 and r["y"] + r["height"] <= h, f"{name}: {sel} is not in sight without scrolling")

    try:
        for world in WORLDS:
            g, posted = page(world)
            look(g, world)
            if world in ("one", "three", "eight", "watch"): sight(g, "#run .me", world)
            sight(g, "#start", world) if world in ("none", "idle") else None
            if world == "three":
                need(g.locator("#mine .row").count() == 2 and "+1,240" in g.inner_text("#mine"), "three: not two lines, or no result")
                need(g.locator("#run a").get_attribute("aria-label") == "Back to your seat at Mixed Mondays. PLO 5/10. With Leo, Priya, Noor, Sam", f"the felt reads {g.locator('#run a').get_attribute('aria-label')}")
            if world == "eight":
                g.evaluate("document.querySelector('#gate').scrollTop=1e6")
                g.wait_for_timeout(100)
                look(g, "eight-end")
                words = [b.get_attribute("aria-label").split()[0] for b in g.locator("#mine .end").all()]
                need(sorted(words) == ["Close", "Close", "End", "Leave", "Take", "Take", "Take"], f"the buttons say {words}")
            if world == "one":
                g.locator("#run a").click()
                g.wait_for_url("**/t/t0")
            if world == "watch": need("Watch" == g.inner_text("#run .me") and "Random games 0.25/0.50" in g.inner_text("#run"), "watching reads otherwise")
            g.context.close()

        # the first visit: a name and the chip
        g, posted = page("none")
        need(g.locator("#s-create input:visible").count() == 1 and not g.locator("#mine").is_visible(), "more than a name on the first visit")
        g.locator("#start").click()
        g.wait_for_timeout(200)
        need(not posted, "started without a name")
        g.locator("#tonight [name=name]").fill("Maya")
        g.keyboard.press("Enter")
        g.wait_for_url("**/t/new")
        body = posted[0]
        need(len(posted) == 1 and body["name"] == "Maya" and "pin" not in body and body["games"] == PRESETS["mixed_home"]["settings"]["games"] and body["stack"] == 1000 and body["stakes"] == {"small_blind": 5, "big_blind": 10} and "cents" not in body, f"the first table is {body}")
        g.goto("http://table.test/")
        kept = g.evaluate("localStorage.getItem('poker.new')")
        need(kept and "pin" not in json.loads(kept) and "name" not in json.loads(kept), "a PIN or a name in what is kept")
        g.context.close()

        # last time's settings in one press, unchanged
        g, posted = page("idle", LAST)
        look(g, "last")
        need("0.25/0.50" in g.inner_text("#open"), f"last time reads {g.inner_text('#open')}")
        g.locator("#start").click()
        g.wait_for_url("**/t/new")
        want = {k: v for k, v in LAST.items() if k != "title"}
        off = {k: (v, posted[0].get(k)) for k, v in want.items() if posted[0].get(k) != v}
        need(not off, f"not as last time: {off}")
        g.context.close()

        # settings the server does not know any more
        g, posted = page("idle", {**LAST, "squids": "many"}, lambda p: {"status": 400, "json": {"error": "invalid"}} if len(p) == 1 else {"json": {"code": "new"}})
        g.locator("#start").click()
        g.get_by_text("Something from last time").wait_for()
        g.locator("#create .btn.red").click()
        g.wait_for_url("**/t/new")
        need(posted[-1]["choice"] == "hand", "the usual settings are not back")
        g.context.close()

        g, posted = page("idle", {**LAST, "bomb_dice": "gone"})  # nor this page
        g.locator("#start").click()
        g.wait_for_url("**/t/new")
        need(posted[0]["choice"] == "hand" and posted[0]["bomb_dice"] == "both", "an unknown value is not replaced by the usual ones")
        g.context.close()

        # the form
        g, posted = page("three")
        g.locator("#open").focus()
        g.keyboard.press("Enter")
        g.locator("#lay[open]").wait_for()
        look(g, "form", True)
        sight(g, "#create .btn.red", "form")
        g.locator("#lay .blinds").get_by_role("button", name="Other").click()
        look(g, "form-other", True)
        for k, v in (("title", "Our very long Wednesday night table, 40!"), ("small", "0.10"), ("big", "0.20"), ("pin", "135790")): g.fill(f"#create [name={k}]", v)
        need(g.input_value("#create [name=stack]") == "20", "0.10/0.20 does not start with 20")
        g.locator("#lay .advanced > summary").click()
        g.wait_for_timeout(200)
        look(g, "form-advanced", True)
        g.locator("#lay .advanced input[type=text]").last.scroll_into_view_if_needed()
        look(g, "form-limits", True)
        g.keyboard.press("Escape")
        g.wait_for_timeout(300)
        look(g, "long-title")
        need("0.10/0.20" in g.inner_text("#open"), "the felt does not say what the form says")
        g.locator("#open").click()
        g.fill("#create [name=big]", "0.05")
        g.locator("#create .btn.red").click()
        g.wait_for_timeout(200)
        need("cannot be bigger" in g.inner_text("#create .error") and not posted, "wrong blinds are not told")
        look(g, "form-wrong", True)
        g.fill("#create [name=big]", "0.20")
        g.locator("#create .btn.red").click()
        g.wait_for_url("**/t/new")
        need(posted[0]["pin"] == "135790" and posted[0]["cents"] is True and posted[0]["stakes"] == {"small_blind": 10, "big_blind": 20} and posted[0]["stack"] == 2000, f"the form sends {posted}")
        g.goto("http://table.test/")
        need("135790" not in g.evaluate("JSON.stringify(localStorage)"), "the PIN is kept in the browser")
        g.context.close()

        for button, name in (("#bots", "bots"), ("#ofc", "ofc")):
            g, posted = page("three")
            g.locator(button).click()
            g.wait_for_timeout(300)
            g.screenshot(path=out / f"{size}-{name}.png")
            need(g.locator("dialog[open]").count() == 1, f"{name}: no question")
            g.context.close()

        # About: from the first visit's page and from one with eight tables, a page of words that fits, and the way back
        for world in ("none", "eight"):
            g, posted = page(world)
            g.locator("#s-create .about").click()
            g.wait_for_url("**/about")
            g.evaluate("document.fonts.ready")
            need(g.locator("figure").count() >= 10 and "David" in g.inner_text("footer"), "about: the words are not there")
            need(all((STATIC.parent / u.lstrip("/")).is_file() for u in g.eval_on_selector_all("video,img", "L => L.flatMap(e => [e.getAttribute('src'), e.getAttribute('poster')]).filter(Boolean)")), "about: a clip or a picture is missing")  # this Chromium plays no h264, so the files are looked for
            for wrong in g.evaluate("""()=>{const E=[];if(document.documentElement.scrollWidth>innerWidth)E.push('scrolls sideways');
              for(const e of document.querySelectorAll('a')){const r=e.getBoundingClientRect();if(e.matches('nav a')&&(r.height<43.5||r.width<43.5))E.push('small: '+e.innerText);if(r.left<0||r.right>innerWidth)E.push('off the side: '+e.innerText)}
              for(const e of document.querySelectorAll('h1,h2,figcaption,p')){const r=e.getBoundingClientRect();if(r.left<0||r.right>innerWidth+1||e.scrollWidth>e.clientWidth+1)E.push('cut off: '+e.innerText.slice(0,40))}return E}"""): need(False, f"about: {wrong}")
            if world == "none":
                g.screenshot(path=out / f"{size}-about.png")
                g.screenshot(path=out / f"{size}-about-all.png", full_page=True)
            g.locator("footer nav a").click()
            g.wait_for_url("http://table.test/")
            g.context.close()
    except Exception as e:  # noqa: BLE001
        bad.append(f"{type(e).__name__} {str(e)[:400]}")
        try: g.screenshot(path=out / f"{size}-FAIL.png")
        except Exception: pass  # noqa: BLE001
    browser.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--size")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    n = 0
    with sync_playwright() as pw:
        for size in [a.size] if a.size else SIZES:
            bad = one(pw, size, a.out)
            n += len(bad)
            print(f"{size}: {len(bad) or 'ok'}", *bad, sep="\n  ", flush=True)
    print(f"{n} problems. Pictures: {a.out}")
    sys.exit(bool(n))
