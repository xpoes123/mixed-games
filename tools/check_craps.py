"""The craps page, with a real table behind it: a bank and two players, each with a page of their own.
  ~/code/games/games/venv/bin/python tools/check_craps.py [--out DIR] [--size NAME]
Run after every change to craps.js, craps.css or poker/craps.py, get 0 problems, then LOOK at the pictures."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import CSP, NAMES, OFF, PRESETS, ROOT, Clock, NewTable, Refused, SeatRequest, Table, digest, mimetypes, parse, sync_playwright  # noqa: E402

from poker import craps  # noqa: E402

SIZES = {"small": (360, 560), "phone": (390, 664), "sideways": (740, 360), "tablet": (820, 1100), "laptop": (1366, 768)}

# Nothing lies on anything else, is cut off, too small to hit, or outside the page.
LAYOUT = r"""()=>{const E=[],W=innerWidth,H=innerHeight,vis=e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e);return r.width>0&&r.height>0&&c.visibility!='hidden'&&!e.closest('[hidden]')};
const name=e=>(e.className||e.tagName)+' "'+(e.textContent||'').trim().slice(0,30)+'"',box=e=>e.getBoundingClientRect(),hit=(a,b,t=1)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>t&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>t;
if(document.documentElement.scrollWidth>W+1)E.push('wider than the page');
const scope=document.querySelector('dialog[open]')||document.querySelector('#craps');
for(const e of scope.querySelectorAll('button,a,input')){if(!vis(e))continue;const r=box(e);if(r.height<43.5||r.width<43.5)if(!e.matches('header a.turn'))E.push('small to hit: '+name(e)+' '+Math.round(r.width)+'x'+Math.round(r.height));
 if(!e.closest('dialog,.door')&&(r.top<-1||r.left<-1||r.right>W+1||r.bottom>H+1))E.push('outside: '+name(e))}
const L=[...scope.querySelectorAll('header a,header h1,header button,.bank,.said,.spot,.help,.purse,.rail button,.go button,.go p')].filter(e=>vis(e)&&e.textContent.trim());
for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++)if(!L[i].contains(L[j])&&!L[j].contains(L[i])&&hit(box(L[i]),box(L[j])))E.push('on each other: '+name(L[i])+' and '+name(L[j]));
for(const e of scope.querySelectorAll('.spot b,.spot small,.has,.btn,.rail button,.bank,.help,.said')){if(!vis(e)||!e.textContent)continue;if(e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline')E.push('cut off: '+name(e));const f=parseFloat(getComputedStyle(e).fontSize);if(f<11.5)E.push('small words: '+name(e)+' '+f)}
for(const x of scope.querySelectorAll('.spot')){const r=box(x);for(const c of x.children){if(c.className=='puck'||!c.textContent||!vis(c))continue;const q=box(c);if(q.left<r.left-1||q.right>r.right+1||q.top<r.top-1||q.bottom>r.bottom+1)E.push('out of its box: '+name(c))}
 const kids=[...x.children].filter(c=>c.textContent&&vis(c));for(let i=0;i<kids.length;i++)for(let j=i+1;j<kids.length;j++)if(hit(box(kids[i]),box(kids[j])))E.push('in one box on each other: '+name(kids[i])+' and '+name(kids[j]))}
for(const d of document.querySelectorAll('.die')){for(const e of scope.querySelectorAll('.bank,.said,.spot'))if(e.textContent&&hit(box(d),(()=>{const g=document.createRange();g.selectNodeContents(e);return g.getBoundingClientRect()})(),1))E.push('a die lies on '+name(e))}
return E}"""


DICE = """()=>{const T=['X(0deg) rotateY(0deg)','X(0deg) rotateY(-90deg)','X(-90deg) rotateY(0deg)','X(90deg) rotateY(0deg)','X(0deg) rotateY(90deg)','X(0deg) rotateY(180deg)'];
  return document.querySelector('.cr')&&[...document.querySelectorAll('.cr .stage .die>div')].map(e=>T.findIndex(t=>e.style.transform=='rotate'+t)+1)}"""  # what lies on top, as in die.js; null: no craps table on the page


class Desk:
    def __init__(self, pw, size, cents=False):
        self.begin, self.zero = time.time(), 1_000_000.0
        first = parse(NewTable, {"title": "Friday", "name": NAMES[0], "stack": 1000, "pin": "135790", "stakes": {"small_blind": 5, "big_blind": 10}, "games": ["nlhe"], "cents": cents, "craps": True})
        self.t = t = Table.create(first, ["00", "x"], digest("0"), Clock(), self.now)
        for i in (1, 2, 3):
            t.request(digest(str(i)), parse(SeatRequest, {"name": NAMES[i], "stack": 1000, "cents": cents, "sides": []}), None, self.now)
            t.command(t.host, {"type": "approve", "request": list(t.requests)[-1], "seat": i}, self.now)
        self.ids = [t.person(digest(str(i))).id for i in range(4)]
        for p in self.ids: t.set_online(p, True, self.now)
        self.version, self.dice, self.bad, self.pages, self.where = 0, [], [], [], "start"
        real = craps.secrets.randbelow
        self.randbelow = lambda n: self.dice.pop(0) - 1 if n == 6 and self.dice else real(n)
        self.w, self.h = SIZES[size]
        self.size, self.b = size, pw.chromium.launch()

    @property
    def now(self): return self.zero + time.time() - self.begin

    def page(self, i, path="/craps"):
        ctx = self.b.new_context(viewport={"width": self.w, "height": self.h}, device_scale_factor=2 if self.w < 900 else 1, has_touch=self.w < 900, reduced_motion="reduce" if i == 2 else "no-preference")  # the second player wants no movement
        ctx.add_init_script("document.addEventListener('securitypolicyviolation',e=>console.error('CSP '+e.violatedDirective))")
        g = ctx.new_page()
        g.me, g.sock, g.sent, g.touch = i, None, [], self.w < 900
        g.on("pageerror", lambda e: self.bad.append(f"{self.where}: {str(e)[:300]}"))
        g.on("console", lambda m: m.type == "error" and self.bad.append(f"{self.where}: {m.text[:300]}"))
        ctx.route("**/*", self.file)

        def socket(ws):
            g.sock = ws
            ws.on_message(lambda data: self.message(g, json.loads(data)))
            self.give(g)
        g.route_web_socket(re.compile("/ws$"), socket)
        self.pages.append(g)
        g.goto("http://table.test/t/" + "x" * 16 + path)
        g.wait_for_timeout(500)
        return g

    def file(self, route):
        path = route.request.url.split("table.test", 1)[-1].split("?")[0]
        if path == "/api/presets": return route.fulfill(json={"presets": PRESETS, "off": OFF})
        if path.startswith("/api/"): return route.fulfill(json={"status": "member", "title": "Friday", "host": NAMES[0], "watch": True})
        f = ROOT / "poker/static" / (path.removeprefix("/static/") if path.startswith("/static/") else "craps.html" if path.endswith("/craps") else "index.html")
        if not f.is_file(): return route.fulfill(status=204)
        route.fulfill(body=f.read_bytes(), headers={"content-type": mimetypes.guess_type(f.name)[0] or "font/woff2", "content-security-policy": CSP})

    def give(self, g):
        g.sock.send(json.dumps({**self.t.view_for(self.ids[g.me], self.now), "version": self.version, "now": int(self.now * 1000), "boot": "b", "release": "r"}))

    def push(self):
        self.version += 1
        for g in self.pages:
            if g.sock: self.give(g)

    def message(self, g, m):
        if m["type"] == "ping": return g.sock.send(json.dumps({"type": "pong", "t": m["t"], "now": int(self.now * 1000)}))
        if m["type"] == "screen": return
        g.sent.append(m)
        try:
            self.call(self.ids[g.me], {k: v for k, v in m.items() if k not in ("id", "key")})
            g.sock.send(json.dumps({"re": m["id"], "type": "ok"}))
        except Refused as e:
            g.sock.send(json.dumps({"re": m["id"], "error": str(e)}))
        self.push()

    def call(self, who, raw):
        was, craps.secrets.randbelow = craps.secrets.randbelow, self.randbelow
        try: self.t.command(who, raw, self.now)
        finally: craps.secrets.randbelow = was

    def need(self, ok, what):
        if not ok: self.bad.append(f"{self.where}: {what}")

    def look(self, out, name, pages=None):
        """Everything still, checked and in a picture."""
        self.where = name
        for g in pages or self.pages:
            g.wait_for_timeout(120)
            last, lie = (self.t.craps_now or {}).get("last"), g.evaluate(DICE)
            if lie is not None and "/craps" in g.url: self.need(lie == (last["dice"] if last else []), f"page {g.me}: the dice show {lie}, thrown were {last and last['dice']}")
            for e in g.evaluate(LAYOUT): self.bad.append(f"{name}, page {g.me}: {e}")
            g.screenshot(path=str(out / f"{self.size}-{name}-{g.me}.png"))

    def close(self): self.b.close()


def tap(g, where, **k):
    e = g.locator(where, **k).first
    e.tap(force=True) if g.touch else e.click(force=True)
    g.wait_for_timeout(120)


def number(n): return f'.spot[aria-label^="Number {n},"], .spot[aria-label="Number {n}"]'


def play(pw, size, out):
    d = Desk(pw, size)
    t = d.t
    t.people[d.ids[2]].limit = 1100
    bank, a, b = d.page(0), d.page(1), d.page(2)
    d.look(out, "1-door")
    tap(bank, ".sizes .btn", has_text="20")
    d.need("1,000 of your bankroll" in bank.locator(".door").inner_text(), "what the bank can lose is not said")
    tap(bank, ".door .btn.white")
    g = t.craps_now
    d.need(g and g["max_bet"] == 20, "the bank did not open")
    d.look(out, "2-open")
    tap(a, '.rail [data-n="5"]')
    for _ in range(3): tap(a, '.spot[aria-label^="Pass"]')
    d.need(t.craps_game["bets"][d.ids[1]] == {"pass": 15}, "three taps of 5 are not 15")
    tap(a, number(2)); tap(b, '.rail [data-n="1"]'); tap(b, number(6)); tap(b, '.rail [data-n="5"]'); tap(b, number(6)); tap(b, '.spot[aria-label^="Pass"]')
    d.need(t.craps_game["bets"][d.ids[2]] == {"place": {"6": 6}, "pass": 5}, "the bets of the second player are not what was pressed")
    tap(a, '.spot[aria-label^="Odds"]')
    d.need("once there is a point" in a.locator(".help").inner_text(), "nothing says why odds cannot be bet yet")
    d.look(out, "3-bets")
    d.need(a.locator(".go .btn").count() == 1 and not b.locator(".go .btn").count() and "Leo" in b.locator(".go").inner_text(), "it is not clear who rolls")
    d.need(re.search(r"Roll, 2[0-5] s", a.locator(".go").inner_text()), "the button does not say how long")

    keys = size == "laptop"

    def roll(*dice):
        g = t.craps_now
        shooter = next(p for p in d.pages if d.ids[p.me] == g["shooter"])
        shooter.wait_for_timeout(max(0, (g["from"] - d.now) * 1000) + 400)
        d.dice[:] = dice
        n = g["roll"]
        shooter.keyboard.press("r") if keys else tap(shooter, ".go .btn")
        shooter.wait_for_timeout(150)
        d.need(t.craps_game["roll"] == n + 1, "the button did not roll")
        d.need(not t.off_balance(), "the ledger is off")
    roll(1, 3)
    a.wait_for_timeout(300)
    d.need(not a.locator(".said").inner_text(), "the page tells the roll before the dice have stopped")
    d.need("4 is the point" in b.locator(".said").inner_text() and not b.evaluate("document.getAnimations().length"), "without movement the roll is not there at once")
    a.wait_for_timeout(1300)
    d.need("4 is the point" in a.locator(".said").inner_text() and a.locator(".puck").count() == 1, "the point is not shown")
    d.need("a second bet on the 4, pays 2 to 1" in a.locator(".help").inner_text(), "the help line is still about the moment before the roll")
    d.need("In bets: 20" == a.locator(".purse").inner_text() and "You have 89 left to bet, 11 in bets" == b.locator(".purse").inner_text() and not bank.locator(".purse").is_visible(), "what is left to bet with is wrong")
    d.look(out, "4-point")
    for _ in range(9): tap(a, '.spot[aria-label^="Odds"]')
    d.need(t.craps_game["bets"][d.ids[1]]["odds"] == 45, "odds do not stop at three times the line")
    tap(a, '.rail [data-n="0"]'); tap(a, number(2))
    d.need("place" not in t.craps_game["bets"][d.ids[1]], "Take back did not take the number back")
    tap(a, '.spot[aria-label^="Pass"]')
    d.need("stays until 4 or 7" in a.locator(".help").inner_text(), "nothing says why the line bet stays")
    roll(2, 4); a.wait_for_timeout(1500)
    d.need("+7" in b.locator(".said").inner_text() and "\u22127" in bank.locator(".said").inner_text(), "what the 6 paid is not said")
    d.look(out, "5-paid")
    t.command(d.ids[3], {"type": "craps_bet", "game": t.craps_game["id"], "roll": t.craps_game["roll"], "bet": "place", "number": 12, "amount": 20}, d.now); d.push()
    roll(3, 4); a.wait_for_timeout(1500)
    d.look(out, "6-seven")
    d.need(not t.craps_game["bets"], "bets are left after a seven-out")
    # a turn at the poker table is said here too
    t.command(t.host, {"type": "start"}, d.now); d.push()
    for _ in range(3):
        if t.hand and t._actor().id not in (d.ids[1], d.ids[2]): t.command(t._actor().id, {"type": "act", "action": "fold", "hand": t.hand_id, "turn": t.hand.turn}, d.now); d.push()
    who = next((g for g in d.pages if t.hand and d.ids[g.me] == t._actor().id), None)
    if who:
        who.wait_for_timeout(200); d.need("Your turn" in who.locator("header").inner_text(), "a turn at the poker table is not said")
        d.look(out, "7-turn", [who])
    tap(a, "header button"); d.look(out, "8-rules", [a]); d.need("5.38" in a.locator("dialog").inner_text(), "the rules do not say what a bet costs"); a.keyboard.press("Escape")
    # everything open, and the bank closes
    for n in (2, 3, 4, 5, 6, 8, 9, 10, 11, 12):
        try: d.call(d.ids[1], {"type": "craps_bet", "game": t.craps_game["id"], "roll": t.craps_game["roll"], "bet": "place", "number": n, "amount": 20})
        except Refused: pass
    d.push(); d.look(out, "9-full")
    tap(bank, ".go .btn", has_text="Close now")
    d.need(not t.craps_now, "the bank could not close")
    d.look(out, "10-closed")
    # the poker page: its line under Games, the note in the ledger
    p = d.page(3, "")
    p.wait_for_timeout(500)
    d.call(d.ids[0], {"type": "craps_open", "max_bet": 10}); d.push(); p.wait_for_timeout(400)
    d.need("opened a craps table" in p.locator("body").inner_text(), "no notice at the poker table")
    p.screenshot(path=str(out / f"{size}-11-notice.png"))
    p.keyboard.press("Escape"); p.evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('Games')&&b.closest('nav,header,.top,#panel'))?.click()"); p.wait_for_timeout(500)
    row = p.locator("a[href$='/craps']")
    d.need(row.count() == 1 and "max bet 10" in row.inner_text(), "Games does not show the craps table")
    if row.count(): row.scroll_into_view_if_needed(); d.need(row.bounding_box()["height"] >= 43.5, "the line under Games is small to hit")
    p.screenshot(path=str(out / f"{size}-14-games.png"))
    p.evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('Ledger')&&b.closest('nav,header,.top,#panel'))?.click()"); p.wait_for_timeout(500)
    d.need("at craps" in p.locator("#panel").inner_text(), "the ledger does not say what craps did")
    p.screenshot(path=str(out / f"{size}-15-ledger.png"))
    d.close(); first = d.bad
    # hundredths, amounts as long as they get, and somebody who watches the dice go by themselves
    d = Desk(pw, size, cents=True)
    d.call(d.ids[0], {"type": "craps_open", "max_bet": 199999})
    a, w = d.page(1), d.page(0)
    for bet, n in (("pass", None), ("place", 6), ("place", 12), ("place", 2)):
        d.call(d.ids[1], {"type": "craps_bet", "game": d.t.craps_game["id"], "roll": 0, "bet": bet, "number": n, "amount": 199999})
    d.push(); d.look(out, "12-cents")
    d.t.command(d.t.host, {"type": "settings", "craps": False}, d.now); d.push()
    d.need("switched craps off" in a.locator("#craps").inner_text(), "the page does not say that craps is off")
    d.look(out, "13-off")
    d.close(); bad = d.bad
    d = Desk(pw, size)
    d.call(d.ids[0], {"type": "craps_open", "max_bet": 100000})
    a = d.page(1)
    for bet, n in (("pass", None), ("place", 6), ("place", 12)): d.call(d.ids[1], {"type": "craps_bet", "game": d.t.craps_game["id"], "roll": 0, "bet": bet, "number": n, "amount": 100000})
    d.push(); d.look(out, "16-large"); d.close()
    return first + bad + d.bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, default=Path.home() / "data/mixed-games/shots/craps")
    a.add_argument("--size", choices=SIZES)
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else SIZES:
            bad += [f"{size} {x}" for x in play(pw, size, a.out)]
            print(size, "done", flush=True)
    print("\n".join(dict.fromkeys(bad)))
    print(len(set(bad)), "problems")
    sys.exit(bool(bad))
