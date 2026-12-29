"""What is new, on the real page at five sizes: the list while the table waits, the line at a pause of a running game, that one's turn comes first,
that it is told once, and the way back to it in Settings.
  ~/code/games/games/venv/bin/python tools/check_news.py [--only size] [--out DIR]   Pictures in ~/data/mixed-games/shots/news"""
import re
import argparse
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/news"
FIVE = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)}
SIZES.update(FIVE)
INSIDE = """()=>{const d=document.querySelector('dialog.news'),r=d.getBoundingClientRect(),b=d.querySelector('form .btn').getBoundingClientRect(),all=d.querySelector('.all'),out=[];
if(r.top<0||r.left<0||r.right>innerWidth+1||r.bottom>innerHeight+1)out.push('the list runs off the screen');if(b.bottom>innerHeight||b.top<r.top)out.push('Got it is out of reach');
const u=[...d.querySelectorAll("ul")].map(x=>[...x.children].map(e=>e.getBoundingClientRect()));for(const x of u)if(x.some((r,i)=>i&&Math.abs(r.top-x[i-1].bottom)>1))out.push("gaps differ");if(all.scrollWidth>all.clientWidth)out.push('scrolls sideways');for(const li of d.querySelectorAll('li')){if(li.scrollWidth>li.clientWidth+1)out.push('cut: '+li.textContent)}return out}"""
OVER = """()=>{const out=[],n=document.querySelector('#n-news');for(const x of n.children){const a=x.getBoundingClientRect();
for(const e of document.querySelectorAll('.seat:not(.empty) .plate,.card,.bar button,.later button,#top button,.pot span,.msg.on span')){const b=e.getBoundingClientRect();
if(e.checkVisibility({opacityProperty:true})&&b.width&&a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1)out.push('the line lies on '+e.className+' '+e.textContent.slice(0,12))}}return out}"""


FILE = (Path(__file__).resolve().parent.parent / "poker/static/news.js").read_text()
LAST = re.findall(r'id: "([^"]+)"', FILE)[1]
# An update with everything one can have, before the real ones, which leave the list as new ones come.
TOLD = FILE.replace("NEWS = [", """NEWS = [{ id: "9999-12-31", date: "December 31", short: "New games.", parts: [
  { title: "New games", rows: [["Crayfish", "Omaha, but dice take board cards away", { rules: ["crayfish"] }]] },
  { title: "Ask the host for", for: PLAYERS, rows: [["Hot streak", "win three in a row and get paid", { ask: "Can we play with hot streaks?", on: (t) => t.hot_streak > 0 }]] },
  { title: "For your table", for: HOST, rows: [["Credit line", "friends buy in again without asking you"]], note: "All in Settings, Host." }] },""", 1)


def check(pw, size):
    bad = []
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
    g = p.g
    g.set_default_timeout(15000)
    g.route(re.compile(r"/news\.js"), lambda r: r.fulfill(body=TOLD, content_type="text/javascript"))
    news, line = g.locator("dialog.news"), g.locator("#n-news")

    def need(ok, what):
        ok or bad.append(what)

    def shot(name):
        g.wait_for_timeout(450)
        g.screenshot(path=OUT / f"{size}-{name}.png")

    def fresh(who=0, waiting=False, seen="", **sim):
        """The page as it comes for the first time, at another table. Seat `who` looks at it."""
        if seen is not None: g.evaluate("x=>localStorage.setItem('poker.news',x)", seen)
        now = p.sim.now + 60 if p.sim else 1_000_000.0
        p.sim, old = None, p.ws  # or the page is sent the table before when it connects again
        g.reload()
        g.wait_for_function("()=>!document.querySelector('#room').hidden")
        while p.ws is old: g.wait_for_timeout(30)
        g.wait_for_timeout(200)
        p.sim = Sim(4, now=now, run_twice="ask", **sim)
        p.sim.version = 1000 if waiting else 0
        p.sim.ids.insert(0, p.sim.ids.pop(who))
        if waiting:
            p.sim.t.command(p.sim.t.host, {"type": "pause"}, p.sim.now)
            while p.sim.t.hand: p.sim.act("fold")
            p.sim.now += 30
            p.sim.t.tick(p.sim.now)
        p.push()
        g.wait_for_timeout(900)

    try:
        for who, name in ((1, "player"), (0, "host")):
            fresh(who, waiting=True, seen=LAST if name == "host" else "")  # the host has seen what was told by the update before
            need(news.count() == 1, f"{name}: the list does not come while the table waits")
            g.wait_for_timeout(400)  # it comes up from below
            need(not (x := g.evaluate(INSIDE)), f"{name}: {x}")
            shot(f"list-{name}")
            g.evaluate("document.querySelector('.news .all').scrollTo(0,9999)")
            shot(f"list-{name}-end")
            words = news.inner_text()
            need(("Ask the host for" in words) == (name == "player") and ("Credit line" in words) == (name == "host"), f"{name}: not their part")
            if name == "player":
                news.get_by_role("button", name="Ask for it in the chat: Hot streak").first.click()
                g.wait_for_timeout(300)
                need(news.get_by_role("button", name="Ask for it in the chat: Hot streak").first.is_disabled() and "Asked" in news.inner_text(), "Ask can be pressed again")
                need(p.sim.t.chat[-1]["text"] == "Can we play with hot streaks?", "Ask says nothing in the chat")
                news.get_by_role("button", name="Crayfish").first.click()
                need("dice" in (x := g.locator("dialog:has(> .rules)").inner_text().lower()), f"the name does not open the rules: {x[:200]!r}")
                g.keyboard.press("Escape")
            news.get_by_role("button", name="Got it").click()
            p.push()
            g.wait_for_timeout(600)
            need(news.count() == 0 and line.count() == 0, f"{name}: told again")
            if name == "host":
                need(g.evaluate("localStorage.getItem('poker.news')") > LAST, "it does not remember this one")
                fresh(who, waiting=True, seen=None)  # comes again another day
                need(news.count() == 0 and line.count() == 0, "a browser that has seen it is told again")
            g.locator("#nav-settings:visible, #nav-table:visible").first.click()
            if g.locator("#tab-settings").is_visible(): g.locator("#tab-settings").click()
            if name == "host": g.locator("#panel .sections").get_by_role("tab", name="You").click()
            g.locator("#panel").get_by_role("button", name=re.compile("What.s new")).click()
            need(news.count() == 1, "not in Settings")
            g.keyboard.press("Escape")
            g.wait_for_timeout(300)  # the page notes a little later that it was seen
        fresh()
        need(news.count() == 0 and line.count() == 0, "told in the middle of a hand")
        while p.sim.t.hand: p.sim.act("fold")
        p.push()
        g.wait_for_timeout(2500)
        need(line.count() == 1 and news.count() == 0, f"no line at the pause: {line.count()} {news.count()} {p.sim.view()['table']['status']} {g.locator('#notices').inner_html()[:200]}")
        if line.count(): need(not (x := g.evaluate(OVER)), str(x))
        shot("line")
        line.get_by_role("button", name=re.compile("What.s new")).click()
        need(news.count() == 1, "the line does not open the list")
        for _ in range(40):  # until it is my turn
            if p.sim.t.hand and p.sim.t.hand.to_act is not None and p.sim.view()["legal"]: break
            if p.sim.t.hand: p.sim.act("fold")
            else: p.sim.now += 5; p.sim.t.tick(p.sim.now)
        p.push()
        g.wait_for_timeout(2500)
        need(p.sim.view()["legal"] and news.count() == 0 and line.count() == 0, "it stays in my turn")
        while p.sim.t.hand: p.sim.act("fold")
        p.push()
        g.wait_for_timeout(2500)
        need(line.count() == 1, "it does not come again after my turn")
        if line.count(): line.get_by_role("button", name="Got it").click()
        g.wait_for_timeout(200)
        need(line.count() == 0, "Got it does nothing")
        bad.extend(p.errs)
    except Exception as e:
        bad.append(f"{type(e).__name__}: {str(e)[:300]}")
        g.screenshot(path=OUT / f"{size}-stopped.png")
    p.b.close()
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--only", default="")
    a.add_argument("--out", type=Path, default=OUT)
    a = a.parse_args()
    OUT = a.out
    OUT.mkdir(parents=True, exist_ok=True)
    bad = 0
    with sync_playwright() as pw:
        for size in FIVE:
            if a.only in size:
                for x in (found := check(pw, size)): print(size, x)
                bad += len(found)
    print(f"{bad} problems")
    sys.exit(bool(bad))
