"""Hands read again by who is not at the table any more, on a real server: a host's page, a guest's page and bots. The guest plays, leaves in the middle of a hand, reads, filters, replays
and exports the hands without a connection, opens the link again, is signed out by another device, that one is removed, and the table closes. Also: nobody without hands sees a button.

  ~/code/games/games/venv/bin/python tools/check_myhands.py [--size 360x560] [--out DIR] [--port N]     Get 0 problems, then LOOK at the pictures.
"""
import argparse, json, os, pathlib, re, subprocess, socket, sys, tempfile, time
from playwright.sync_api import sync_playwright
from ports import free_port

ROOT = pathlib.Path(__file__).resolve().parents[1]
a = argparse.ArgumentParser(); a.add_argument("--size", action="append"); a.add_argument("--port", type=int, default=free_port())
a.add_argument("--out", default=str(pathlib.Path.home() / "data/mixed-games/shots/myhands")); a = a.parse_args()
sys.path.insert(0, str(ROOT / "tools")); from e2e import project_python  # noqa: E402
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True); base = f"http://127.0.0.1:{a.port}"; bad = []
CARD = re.compile(r'"([2-9TJQKA][cdhs])"')
FITS = """()=>{const bad=[],open=!document.querySelector('#hands').hidden,box=[...document.querySelectorAll('dialog[open]')].pop()||document.querySelector(open?'#hands':'#gate main'),felt=document.querySelector('#show').getBoundingClientRect();
 for(const e of box.querySelectorAll('button')){const r=e.getBoundingClientRect(),n=(e.ariaLabel||e.textContent).slice(0,24);if(!r.width)continue;if(r.height<43.5&&!e.closest('.rv-detail'))bad.push(`${n} is ${Math.round(r.height)} high`);
  if(e.scrollWidth>e.clientWidth+1&&!e.closest('.rv-rows'))bad.push(n+' is cut');if(r.left<0||r.right>innerWidth+.5)bad.push(n+' is outside');if(!open&&innerWidth<900&&felt.height&&r.bottom>felt.top+1)bad.push(n+' is under the felt')}
 if(open){const r=document.querySelector('#hands').getBoundingClientRect();if(r.left||r.top||Math.abs(r.width-innerWidth)>1||Math.abs(r.height-innerHeight)>1)bad.push('the hands do not fill the page')}
 if(document.documentElement.scrollWidth>innerWidth)bad.push('scrolls sideways');return bad}"""
KEPT = "()=>Object.fromEntries(Object.keys(localStorage).filter(k=>k.startsWith('poker.review.')&&!k.endsWith('.skip')).map(k=>[k.split('.').pop(),localStorage[k]]))"


def walk(p, size, d):
    w, h = map(int, size.split("x")); touch = w < 900; n = 0
    env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(a.port), "POKER_DB": f"{d}/poker.db"}
    log = open(f"{d}/log", "w+"); server = subprocess.Popen([project_python(), "-m", "poker.server"], cwd=ROOT, env=env, stdout=log, stderr=log); bots = None; b = p.chromium.launch()

    def need(ok, what):
        if not ok: bad.append(f"{size}: {what}"); print("BAD", bad[-1], flush=True)

    def person(init=None):
        person.n += 1
        c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if touch else 1, has_touch=touch, is_mobile=touch, reduced_motion="reduce", accept_downloads=True, extra_http_headers={"x-forwarded-for": f"10.0.1.{person.n}"})
        if init: c.add_init_script(init)
        g = c.new_page(); g.on("pageerror", lambda e: need(False, "page error " + str(e)[:160])); g.set_default_timeout(9000)
        g.sent, g.socks, g.asks = {}, 0, 0
        def heard(text):  # every card this page was ever sent, by hand
            m = json.loads(text)
            if m.get("type") != "state": return
            for x in [m.get("hand"), *m.get("history", [])]:
                if x: g.sent.setdefault(x["hand"], set()).update(CARD.findall(json.dumps(x)))
        def sock(ws): g.socks += 1; ws.on("framereceived", lambda f: heard(f))
        g.on("websocket", sock); g.on("request", lambda r: setattr(g, "asks", g.asks + ("/api/" in r.url)))
        return g
    person.n = 0

    def snap(g, name):
        nonlocal n
        n += 1; g.wait_for_timeout(300); g.screenshot(path=out / f"{size}-{n:02}-{name}.png")
        for x in g.evaluate(FITS): need(False, f"{name}: {x}")

    says = lambda g, title: g.get_by_role("heading", name=title, exact=True).wait_for(timeout=20000)
    press = lambda g, name: g.locator("#gate, dialog[open]").get_by_role("button", name=re.compile("^" + name)).last.click()
    seated = lambda g: g.locator("#room:not([hidden]) .ptable").wait_for()
    kept = lambda g: g.locator("#gate .kept")
    def yes(name):
        x = host.locator(".notice", has_text=f"{name} wants a seat"); x.wait_for(timeout=20000); host.wait_for_timeout(450); x.get_by_role("button", name="Approve", exact=True).click()
    def offered(g, where):
        """The button is there, with as many hands as the list has. Returns how many."""
        kept(g).wait_for(); words = kept(g).inner_text(); m = re.fullmatch(r"Your (?:([\d,]+) hands|hand)", words)
        need(m, f"{where}: the button says {words!r}"); many = int((m and m[1] or "1").replace(",", "")); need(many == len(g.evaluate(KEPT)), f"{where}: {many} hands on the button, {len(g.evaluate(KEPT))} saved"); return many
    def none(g, where): g.wait_for_timeout(700); need(not g.locator(".kept").count(), f"{where}: a button without hands")
    def fair(g, where):
        """No saved hand holds a card that this page was not sent for that hand."""
        for id, text in g.evaluate(KEPT).items(): need(set(CARD.findall(text)) <= g.sent.get(id, set()), f"{where}: a saved hand holds a card this page was never sent")
    def leave(g, how):
        g.keyboard.press("Escape"); g.keyboard.press("Shift+X"); g.locator("dialog[open]").get_by_role("button", name=re.compile(how)).first.click()
    def play(g, done, seconds=150):
        end = time.time() + seconds
        while time.time() < end:
            if done(): return
            for x in (g, host):
                go = x.locator("section.bar[aria-label='Your action']:not(.wait) .go").get_by_role("button", name=re.compile("^(Check|Call|All in)"))
                try:
                    if go.count() and go.first.is_visible(): go.first.click(timeout=700)
                except Exception: pass
            g.wait_for_timeout(150)
        raise TimeoutError("the hands took too long")

    try:
        for _ in range(100):  # a busy computer takes a while to start it
            with socket.socket() as x:
                if not x.connect_ex(("127.0.0.1", a.port)): break
            time.sleep(.2)
        host = person(); host.goto(base + "/"); none(host, "the start page of somebody new")
        host.locator("#open").click(); f = host.locator("#create"); f.locator("[name=name]").fill("Maya"); f.locator("[name=title]").fill("Friday night"); f.locator("[name=pin]").fill("135790"); f.get_by_text("Normal", exact=True).click(); f.locator("[name=stack]").fill("50,000"); f.locator("button.red").click()
        host.wait_for_url("**/t/*"); url = host.url; seated(host)
        g = person(); g.goto(url); says(g, "Friday night"); none(g, "the first visit")
        no = person("Object.defineProperty(window,'localStorage',{get(){throw new DOMException('no','SecurityError')}})"); no.goto(url); says(no, "Friday night"); none(no, "a browser without storage"); no.close()
        press(g, "Take a seat"); g.fill("#ask [name=name]", "Leo"); g.locator("#ask-more summary").click(); g.fill("#ask [name=pin]", "864209"); press(g, "Ask for a seat"); says(g, "Asking Maya"); none(g, "asking"); yes("Leo"); seated(g)
        bots = subprocess.Popen([project_python(), "tools/bots.py", url, "-n", "2", "--pace", "0.2", "0.5", "--timeouts", "0"], cwd=ROOT, stdout=log, stderr=log)
        for _ in range(2):
            x = host.locator(".notice").get_by_role("button", name="Approve", exact=True); x.first.wait_for(timeout=20000); host.wait_for_timeout(600); x.first.click(); host.wait_for_timeout(600)
        host.locator(".notice").get_by_role("button", name="Start").click()
        # in the middle of a hand with a board, after some whole ones
        running = lambda: g.locator(".card.up:not(.mine)").count() >= 3 and g.locator("section.bar[aria-label='Your action']:not(.wait) .go").is_visible()  # their turn, so the hand waits for them
        play(g, lambda: sum("\"hand\":" in t[:8] for t in g.evaluate(KEPT).values()) >= 4 and running())
        leave(g, "^Leave now and fold"); says(g, "You left the table"); left = offered(g, "left"); need(left >= 4, "hands are missing"); fair(g, "left"); before = g.evaluate(KEPT); snap(g, "left")
        # read without a connection
        socks, asks = g.socks, g.asks; g.wait_for_timeout(500); g.context.set_offline(True); kept(g).click(); g.locator("#hands .rv-row").first.wait_for(); need(g.locator("#hands .rv-row").count() == left, "the list has another number of hands"); snap(g, "list")
        need("Imported" in g.inner_text("#hands .rv-tabs") and not g.locator("#hands").get_by_text("Your turn").is_visible(), "the head of the list")
        g.locator("#hands .rv-toggle").click(); snap(g, "filters"); g.locator("#hands .rv-opt:enabled").first.click(); g.keyboard.press("Escape"); g.locator("#hands .rv-rows").wait_for(); g.locator("#hands [aria-label='Clear filters']").click()
        g.locator("#hands .rv-row").nth(1).click(); g.get_by_label("Next step").click(); g.get_by_label("Next step").click(); snap(g, "replay"); g.locator("#hands").get_by_role("button", name="End", exact=True).click()
        if g.locator("#hands .rv-back").is_visible(): g.locator("#hands .rv-back").click()
        g.locator("#hands .rv-foot").get_by_role("button", name=re.compile("^Export")).click(); g.locator("dialog[open]").wait_for(); snap(g, "export")
        with g.expect_download() as got: press(g, "Save file")
        g.wait_for_timeout(200); text = pathlib.Path(got.value.path()).read_text(); file = json.loads(text); file = file if isinstance(file, list) else file.get("hands", [file]); need(len(file) >= 4, f"{len(file)} hands in the file"); every = set().union(*g.sent.values()); need(set(CARD.findall(text)) <= every, "the file has a card that was never sent")
        g.locator("#hands .rv-tabs").get_by_text("Stats").click(); snap(g, "stats"); need(g.socks == socks and g.asks == asks, "reading the hands asked the server")
        g.keyboard.press("Escape"); need(not g.locator("#hands").is_visible(), "Escape does not lead back"); kept(g).wait_for(); g.wait_for_timeout(300); need(g.evaluate("document.activeElement.className") == "kept", "the focus is lost after closing"); g.context.set_offline(False)
        # that hand is over by now: nothing new came
        g.wait_for_timeout(4000); need(g.evaluate(KEPT) == before, "the saved hands changed after leaving"); g.reload(); says(g, "Welcome back, Leo"); need(offered(g, "welcome back") == left and g.evaluate(KEPT) == before, "other hands after a reload"); snap(g, "welcome-back")
        kept(g).click(); g.locator("#hands .rv-row").first.wait_for(); need(g.locator("#hands .rv-row").count() == left, "other hands in the list after a reload"); g.locator("#hands [aria-label=Close]").click()
        # the start page, then the seat again; another device signs this one out, and is removed itself
        press(g, "Take your seat again"); seated(g); have = len(g.evaluate(KEPT)); play(g, lambda: len(g.evaluate(KEPT)) >= have + 2)
        new = person(); new.goto(url); press(new, "I already have a seat"); new.fill("#pin [name=name]", "Leo"); new.fill("#pin [name=pin]", "864209"); press(new, "Get my seat back"); seated(new); says(g, "Signed out here"); offered(g, "signed out"); fair(g, "signed out"); snap(g, "signed-out")
        play(new, lambda: len(new.evaluate(KEPT)) >= 2); host.keyboard.press("Escape"); host.locator("#nav-players:visible, #nav-table:visible").first.click(); r = host.locator("#panel .person").filter(has=host.get_by_role("button", name="Manage Leo", exact=True)); r.locator("button.small").click(); r.get_by_role("button", name=re.compile("^Remove")).click(); press(host, "Remove")
        says(new, "You were removed"); offered(new, "removed"); fair(new, "removed"); snap(new, "removed")
        g.goto(url); g.locator(".kept").wait_for(); snap(g, "link-later"); all_ = offered(g, "the link later")
        # the game was ended while they were gone: as the server says it (tools/check_done.py plays it)
        row = lambda name, net: {"person": name, "name": name, "bought_in": 1000, "stack": 1000 + net, "net": net}
        g.route("**/api/t/*", lambda r: r.fulfill(json={"status": "none", "title": "Friday night", "host": "Maya", "watch": False, "done": {"over": True, "at": 1798400000000, "cents": False, "ledger": [row("Maya", 60), row("Leo", -60)], "payments": [], "you": ["Leo"]}}))
        g.reload(); says(g, "Game over"); offered(g, "game over"); g.locator(".kept").scroll_into_view_if_needed(); snap(g, "game-over"); g.unroute("**/api/t/*")
        # everybody goes: the table closes
        bots.terminate(); bots.wait(15); bots = None; host.keyboard.press("Escape"); host.wait_for_timeout(1500); leave(host, "^Leave( now and fold)?$"); host.locator("#s-say").wait_for(); offered(host, "the host, left"); snap(host, "host-left")
        host.wait_for_timeout(1500); g.reload(); says(g, "The table is closed"); need(offered(g, "closed") == all_, "hands are gone with the table"); snap(g, "closed")
        g.goto(base + "/"); row = g.locator("#mine .go", has_text="Closed,"); row.wait_for(); need(row.count() == 1 and "Friday night" in row.inner_text() and f"{all_} hands" in row.inner_text(), "the line on the start page"); g.locator("#mine").scroll_into_view_if_needed(); snap(g, "start-page")
        row.click(); g.locator("#hands .rv-row").first.wait_for(); need(g.locator("#hands .rv-row").count() == all_, "other hands from the start page")
        g.locator("#hands").get_by_role("button", name="Delete all").click(); g.locator("#hands").get_by_role("button", name=re.compile("^Delete .* hands?$")).click(); snap(g, "deleted"); need(not g.evaluate(KEPT) and not g.locator("#hands .rv-row").count(), "hands are left after deleting")
        g.keyboard.press("Escape"); g.wait_for_timeout(500); need(not g.locator("#mine .go").count(), "a line without hands"); g.goto(url); says(g, "This link does not work"); none(g, "after deleting")
        log.seek(0); words = log.read(); need("Traceback" not in words, "the server had an error")
    except Exception as e:
        for i, x in enumerate(x for c in b.contexts for x in c.pages): x.screenshot(path=out / f"{size}-BAD-{i}.png")
        need(False, f"stopped after picture {n}: " + re.sub(r"/t/[\w-]+", "/t/...", str(e))[:500])
    finally:
        b.close()
        for x in (bots, server):
            if x: x.terminate(); x.wait()


with sync_playwright() as p:
    for size in a.size or ["360x560", "390x664", "740x360", "1366x768"]:
        with tempfile.TemporaryDirectory(dir=out) as d: walk(p, size, d)
        print(size, "walked", flush=True)
print(f"{len(bad)} problems", *bad, sep="\n  "); sys.exit(bool(bad))
