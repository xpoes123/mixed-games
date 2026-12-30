"""Every way back to one's seat, on a real server with a real page: tab closed, new device with and without a PIN, a name nobody has, the old device says no,
left, removed, PIN set and changed from the seat. After each step the page must fit, and its buttons be big enough. Look at the pictures too.

  ~/code/games/games/venv/bin/python tools/check_back.py [--size 360x560] [--out DIR] [--port N]
"""
import argparse, os, pathlib, re, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright
from ports import free_port

ROOT = pathlib.Path(__file__).resolve().parents[1]
a = argparse.ArgumentParser(); a.add_argument("--size", action="append"); a.add_argument("--port", type=int, default=free_port())
a.add_argument("--out", default=str(pathlib.Path.home() / "data/mixed-games/shots/wayback")); a = a.parse_args()
sys.path.insert(0, str(ROOT / "tools")); from e2e import project_python  # noqa: E402
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True); base = f"http://127.0.0.1:{a.port}"; bad = []
FITS = """()=>{const bad=[],box=[...document.querySelectorAll('dialog[open]')].pop()||(document.querySelector('#gate').hidden?document.querySelector('#notices'):document.querySelector('#gate main'));
 for(const e of box.querySelectorAll('button,input:not([type=radio],[type=checkbox])')){const r=e.getBoundingClientRect();if(!r.width)continue;const n=(e.textContent||e.name).slice(0,24),felt=document.querySelector('#show').getBoundingClientRect();
  if(e.closest('#gate')&&innerWidth<900&&felt.height&&r.bottom>felt.top)bad.push(n+' is under the felt');
  if(e.closest('#gate,dialog')&&r.height<43.5)bad.push(`${n} is ${Math.round(r.height)} high`);if(e.scrollWidth>e.clientWidth+1&&e.tagName!='INPUT')bad.push(n+' is cut');if(r.left<0||r.right>innerWidth+.5)bad.push(n+' is outside')}
 for(const e of box.querySelectorAll('h1,h2,p,small,b')){const r=e.getBoundingClientRect();if(r.width&&(r.right>innerWidth+.5||e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline'))bad.push('text outside: '+e.textContent.slice(0,24))}
 if(document.documentElement.scrollWidth>innerWidth)bad.push('scrolls sideways');return bad}"""


def walk(p, size, d):
    w, h = map(int, size.split("x")); touch = w < 900; n = 0
    env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(a.port), "POKER_DB": f"{d}/poker.db"}
    log = open(f"{d}/log", "w+"); server = subprocess.Popen([project_python(), "-m", "poker.server"], cwd=ROOT, env=env, stdout=log, stderr=log)
    for _ in range(300):  # a slow machine needs seconds until the server answers
        with socket.socket() as x:
            if server.poll() is not None or not x.connect_ex(("127.0.0.1", a.port)): break
        time.sleep(.1)
    b = p.chromium.launch()

    def need(ok, what):
        if not ok: bad.append(f"{size}: {what}"); print("BAD", bad[-1], flush=True)

    def person(old=None):
        """A browser of its own, from an address of its own. `old`: the same cookies and storage, as after closing the tab."""
        person.n += 1
        g = (old.context if old else b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if touch else 1, has_touch=touch, is_mobile=touch, reduced_motion="reduce",
                                                   extra_http_headers={"x-forwarded-for": f"10.0.0.{person.n}"})).new_page()
        g.on("pageerror", lambda e: need(False, "page error " + str(e)[:160])); g.set_default_timeout(8000)
        return g
    person.n = 0

    def snap(g, name):
        nonlocal n
        n += 1; g.wait_for_timeout(250); g.screenshot(path=out / f"{size}-{n:02}-{name}.png")
        for x in g.evaluate(FITS): need(False, f"{name}: {x}")

    says = lambda g, title: g.get_by_role("heading", name=title, exact=True).wait_for()
    press = lambda g, name: g.locator("#gate, dialog[open]").get_by_role("button", name=re.compile("^" + name)).last.click()
    def notice(g, words, name=None):
        x = g.locator(".notice", has_text=words); x.wait_for(); g.wait_for_timeout(450)
        if name: x.get_by_role("button", name=name, exact=True).click()
    seated = lambda g: g.locator("#room:not([hidden]) .ptable").wait_for()
    def sit(name, pin=None):
        g = person(); g.goto(url); press(g, "Take a seat"); g.fill("#ask [name=name]", name)
        if pin: g.locator("#ask-more summary").click(); g.fill("#ask [name=pin]", pin)
        press(g, "Ask for a seat"); says(g, "Asking Maya"); notice(host, f"{name} wants a seat", "Approve"); seated(g); return g
    def pin_dialog(g, name, **fields):
        g.keyboard.press("Escape"); g.locator("#nav-settings:visible, #nav-table:visible").first.click(); g.locator("#tab-settings").is_visible() and g.locator("#tab-settings").click(); g.locator("#panel").get_by_role("button", name=name, exact=True).click()
        for label, value in fields.items(): g.locator("dialog[open]").get_by_label({"old": "The PIN you have now", "new": re.compile("^(New|6-digit) PIN")}[label]).fill(value)

    try:
        time.sleep(1.5)
        host = person(); host.goto(base + "/"); need(not host.locator("#mine").is_visible(), "a way back for somebody who never played")
        host.locator("#open").click(); f = host.locator("#create"); f.locator("[name=name]").fill("Maya"); f.locator("[name=title]").fill("Friday night"); f.locator("[name=pin]").fill("135790"); f.get_by_text("Normal", exact=True).click(); f.locator("button.red").click()
        host.wait_for_url("**/t/*"); url = host.url; seated(host)
        g = person(); g.goto(url); says(g, "Friday night"); snap(g, "link"); press(g, "Take a seat"); snap(g, "take-a-seat"); press(g, "Back"); press(g, "Watch"); snap(g, "watch")
        g.evaluate("document.getElementById('ask-more').open=true"); need(not g.locator("#ask [name=stack]").is_visible(), "a buy-in for somebody who watches"); press(g, "Back"); says(g, "Friday night"); g.close()
        leo = sit("Leo"); ines = sit("Bartholomew the 2nd!")
        # the tab was closed
        leo.close(); leo = person(leo); leo.goto(base + "/"); leo.locator("#run .me").wait_for(); snap(leo, "start-page"); need("Friday night" in leo.inner_text("#run") and leo.inner_text("#run .me") == "Back to your seat", "no way back on the start page")
        leo.locator("#run a").click(); seated(leo)
        # another phone, no PIN, the old one says no; then it is off, and the host gives the seat back
        new = person(); new.goto(url); press(new, "I already have a seat"); snap(new, "seat-back"); new.fill("#pin [name=name]", "Leo"); press(new, "Get my seat back"); says(new, "Asking Maya"); snap(new, "asking")
        need("wants their seat back" in new.inner_text("#say-text"), "the waiting page does not say what was asked"); mine = new.inner_text("#s-say")
        notice(host, "Leo wants their seat back"); snap(host, "host-is-asked"); notice(host, "Leo wants their seat back", "Give it back"); snap(host, "host-is-sure"); press(host, "Give the seat")
        notice(leo, "Is this you on a new device?"); snap(leo, "old-device-is-asked"); notice(leo, "Is this you", "No, stop it"); notice(host, "said it is not them"); need(new.inner_text("#s-say") == mine, "the new device is told that the old one said no")
        notice(host, "said it is not them", "Decline"); says(new, "The host said no"); snap(new, "said-no"); need(new.locator("#say-do .btn").first.is_disabled(), "asking again is not counted down")
        other = person(); other.goto(url); press(other, "I already have a seat"); other.fill("#pin [name=name]", "Leo"); leo.close(); host.wait_for_timeout(6500); press(other, "Get my seat back"); says(other, "Asking Maya")
        other.reload(); says(other, "Asking Maya"); need("wants their seat back" in other.inner_text("#say-text"), "after a reload the page forgot what was asked")
        notice(host, "Leo wants their seat back", "Give it back"); press(host, "Give the seat"); seated(other); leo = other
        # a name nobody has: the same page
        no = person(); no.goto(url); press(no, "I already have a seat"); no.fill("#pin [name=name]", "Leopold"); press(no, "Get my seat back"); says(no, "Asking Maya"); need(no.inner_text("#s-say") == mine.replace("Leo ", "Leopold "), "an unknown name looks different")
        notice(host, "wants a seat back but has none"); snap(host, "host-unknown-name"); notice(host, "wants a seat back but has none", "Decline"); no.close()
        no = person(); no.goto(url); press(no, "I already have a seat"); no.fill("#pin [name=name]", "maya"); press(no, "Get my seat back"); no.get_by_text("only with the PIN").wait_for(); snap(no, "host-without-pin"); no.close()
        # a PIN from the seat, and with it onto the next phone; the old page is signed out
        pin_dialog(leo, "Set a PIN", new="864209"); snap(leo, "set-pin"); press(leo, "Save"); leo.get_by_text("PIN saved.").wait_for()
        pin_dialog(leo, "Change your PIN", old="111111", new="222222"); press(leo, "Save"); leo.get_by_text("That is not the PIN you have now").wait_for(); snap(leo, "change-pin-wrong"); leo.keyboard.press("Escape")
        new = person(); new.goto(url); press(new, "I already have a seat"); new.fill("#pin [name=name]", "Leo"); new.fill("#pin [name=pin]", "000000"); press(new, "Get my seat back"); new.get_by_text("That did not match.").wait_for(); snap(new, "wrong-pin")
        need(new.locator("#no-pin").is_visible(), "no way on without a PIN"); new.fill("#pin [name=pin]", "864209"); press(new, "Get my seat back"); seated(new); says(leo, "Signed out here"); snap(leo, "signed-out"); leo = new
        # left, and back
        leo.keyboard.press("Escape"); leo.keyboard.press("Shift+X"); press(leo, "Leave"); says(leo, "You left the table"); snap(leo, "left"); leo.reload(); says(leo, "Welcome back, Leo"); snap(leo, "left-reloaded")
        need("1,000" in leo.inner_text("#say-text") and leo.get_by_role("button", name="Take your seat again").is_visible() and not leo.get_by_role("button", name="Ask").locator("visible=true").count(), "the chips are not named, or somebody would be asked"); press(leo, "Watch"); says(leo, "Watch")
        leo.evaluate("document.getElementById('ask-more').open=true"); need(not leo.locator("#ask [name=stack], #ask-back").locator("visible=true").count(), "chips for somebody who watches"); press(leo, "Back"); leo.reload(); says(leo, "Welcome back, Leo")
        press(leo, "Take your seat again"); seated(leo); need(not host.locator(".notice", has_text="is back with").count(), "the host was asked about a seat that needs no yes")
        # up to watch, and back from there: nobody is asked either
        leo.keyboard.press("Escape"); leo.keyboard.press("Shift+X"); press(leo, "Leave the seat and watch"); again = leo.locator(".seatme", has_text="Take your seat again"); again.wait_for(); snap(leo, "from-watching")
        again.click(); leo.locator(".seatme").wait_for(state="hidden"); seated(leo); need(not host.locator(".notice", has_text="is back with").count(), "the host was asked about somebody who watched")
        # removed
        host.keyboard.press("Escape"); host.locator("#nav-players:visible, #nav-table:visible").first.click(); r = host.locator("#panel .person", has_text="Leo"); r.locator("button.small").click(); r.get_by_role("button", name=re.compile("^Remove")).click(); press(host, "Remove")
        says(leo, "You were removed"); snap(leo, "removed"); need("You can ask again in" in leo.inner_text("#say-text") and leo.get_by_role("button", name="Ask again").is_disabled(), "no countdown"); leo.goto(base + "/"); leo.wait_for_timeout(500); need(not leo.locator("#mine, #run").filter(visible=True).count(), "a way back to a seat that is gone")
        leo.evaluate("localStorage.clear()"); leo.goto(url); says(leo, "You were removed"); need("You can ask again in" in leo.inner_text("#say-text") and leo.get_by_role("button", name="Ask again").is_disabled(), "they could ask at once"); snap(leo, "too-early")
        kept = host.evaluate("JSON.stringify(localStorage)"); need("135790" not in kept, "a PIN is kept in the browser")
        log.seek(0); words = log.read(); need(not words.strip(), "the server logged: " + re.sub(r"/t/\S+", "/t/...", words)[-300:])
    except Exception as e:
        for i, x in enumerate(x for c in b.contexts for x in c.pages): x.screenshot(path=out / f"{size}-BAD-{i}.png")
        need(False, f"stopped after picture {n}: " + re.sub(r"/t/[\w-]+", "/t/...", str(e))[:400])
    finally:
        b.close(); server.terminate(); server.wait()


with sync_playwright() as p:
    for size in a.size or ["360x560", "390x664", "740x360", "820x1100", "1366x768"]:
        with tempfile.TemporaryDirectory(dir=out) as d: walk(p, size, d)
        print(size, "walked", flush=True)
print(f"{len(bad)} problems", *bad, sep="\n  "); sys.exit(bool(bad))
