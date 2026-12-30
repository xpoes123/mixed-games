"""The craps page, with a real table behind it: a bank and two players, each with a page of their own.
  ~/code/games/games/venv/bin/python tools/check_craps.py [--out DIR] [--size NAME]
Run after every change to craps.js, craps.css or poker/craps.py, get 0 problems, then LOOK at the pictures."""
import argparse
import json
import re
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import CSP, LIST, NAMES, ROOT, Clock, NewTable, Refused, SeatRequest, Table, digest, mimetypes, parse, sync_playwright  # noqa: E402

from poker import craps  # noqa: E402

SIZES = {"small": (360, 560), "phone": (390, 664), "sideways": (740, 360), "tablet": (820, 1100), "laptop": (1366, 768), "large": (1920, 1080)}

# Nothing lies on anything else, is cut off, too small to hit, or outside the page.
LAYOUT = r"""()=>{const E=[],W=innerWidth,H=innerHeight,vis=e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e);return r.width>0&&r.height>0&&c.visibility!='hidden'&&!e.closest('[hidden]')};
const name=e=>(e.className||e.tagName)+' "'+(e.textContent||'').trim().slice(0,30)+'"',box=e=>e.getBoundingClientRect(),hit=(a,b,t=1)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>t&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>t;
if(document.documentElement.scrollWidth>W+1)E.push('wider than the page');
const scope=document.querySelector('dialog[open]')||document.querySelector('#craps');
for(const e of scope.querySelectorAll('button,a,input')){if(!vis(e))continue;const r=box(e);if(r.height<43.5||r.width<43.5)if(!e.matches('header a.turn'))E.push('small to hit: '+name(e)+' '+Math.round(r.width)+'x'+Math.round(r.height));
 if(!e.closest('dialog,.door')&&(r.top<-1||r.left<-1||r.right>W+1||r.bottom>H+1))E.push('outside: '+name(e))}
const ink=c=>{const r=box(c);if(!c.matches('b,.goal,.band span,.onoff span'))return r;const d=parseFloat(getComputedStyle(c).fontSize)*.16;return{left:r.left,right:r.right,top:r.top+d,bottom:r.bottom-d}};
const L=[...scope.querySelectorAll('header a,header h1,header button,.said,.goal,.onoff span,.rolls,.spot,.band,.purse,.crowd,.stakes button,.stakes input,.quick button,.bankside p,.close button,.go button,.go p')].filter(e=>vis(e)&&e.textContent.trim());
for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++)if(!L[i].contains(L[j])&&!L[j].contains(L[i])&&hit(box(L[i]),box(L[j])))E.push('on each other: '+name(L[i])+' and '+name(L[j]));
for(const e of scope.querySelectorAll('.spot b,.spot small,.has,.who i,.btn,.stakes button,.stakes input,.band,.band span,.band b,.goal,.purse span,.crowd,.bankside p,.rolls i,.said')){if(!vis(e)||!e.textContent)continue;if(e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline')E.push('cut off: '+name(e));const f=parseFloat(getComputedStyle(e).fontSize);if(f<11.5)E.push('small words: '+name(e)+' '+f)}
for(const x of scope.querySelectorAll('.spot')){const r=box(x);for(const c of x.children){if(c.matches('.puck')||!c.textContent||!vis(c))continue;const q=box(c);if(q.left<r.left-1||q.right>r.right+1||q.top<r.top-1||q.bottom>r.bottom+1)E.push('out of its box: '+name(c))}
 const kids=[...x.children].filter(c=>c.textContent&&vis(c));for(let i=0;i<kids.length;i++)for(let j=i+1;j<kids.length;j++)if(hit(ink(kids[i]),ink(kids[j]),kids[j].matches('.puck')||kids[i].matches('.puck')?3:1))E.push('in one box on each other: '+name(kids[i])+' and '+name(kids[j]))}
for(const d of document.querySelectorAll('.die')){for(const e of scope.querySelectorAll('.puck,.rolls,.said,.spot'))if(e.textContent&&hit(box(d),(()=>{const g=document.createRange();g.selectNodeContents(e);return g.getBoundingClientRect()})(),1))E.push('a die lies on '+name(e))}
for(const p of scope.querySelectorAll('.num .puck'))for(const e of scope.querySelectorAll('.band b,.band span,.goal,.onoff span'))if(vis(e)&&hit(box(p),ink(e)))E.push('the puck lies on '+name(e));
const w=new Set([...scope.querySelectorAll('.cloth .spot,.band')].map(e=>getComputedStyle(e).borderTopWidth+getComputedStyle(e).borderLeftWidth));if(w.size>1)E.push('lines of different width: '+[...w]);
return E}"""

# Where everything lies that has to stay where it is, whatever the state.
PLACES = """()=>document.querySelector('.cr')&&Object.fromEntries([...document.querySelectorAll('.cr .stage,.cr .say,.cr .nums .spot,.cr .band,.cr .low .spot,.cr .stakes,.cr .quick,.cr .go')].filter(e=>e.offsetParent&&getComputedStyle(e).visibility!='hidden'&&!e.closest('.open')).map((e,i)=>{const r=e.getBoundingClientRect(),n=e.querySelector('b')&&e.matches('.spot,.band')?e.querySelector('b').textContent:e.className.split(' ')[0];return [n,[r.x,r.y,r.width,r.height].map(x=>Math.round(x*2)/2)]}))"""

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
        self.places = {}
        Desk.now_at = self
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
        g.set_default_timeout(4000)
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
        if path == "/api/presets": return route.fulfill(json=LIST)
        if path.startswith("/api/"): return route.fulfill(json={"status": "member", "title": "Friday", "host": NAMES[0], "watch": True})
        f = ROOT / "poker/static" / (path.removeprefix("/static/") if path.startswith("/static/") else "craps.html" if path.endswith("/craps") else "index.html")
        if not f.is_file(): return route.fulfill(status=204)
        route.fulfill(body=f.read_bytes(), headers={"content-type": mimetypes.guess_type(f.name)[0] or "font/woff2", "content-security-policy": CSP})

    def give(self, g):
        g.sock.send(json.dumps({**self.t.state_for(self.ids[g.me], self.now), "version": self.version, "now": int(self.now * 1000), "boot": "b", "release": "r"}))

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
            if lie is not None and "/craps" in g.url: self.need(lie == (last["dice"] if last else [5, 3]), f"page {g.me}: the dice show {lie}, thrown were {last and last['dice']}")
            for e in g.evaluate(LAYOUT): self.bad.append(f"{name}, page {g.me}: {e}")
            for k, r in (g.evaluate(PLACES) or {}).items(): self.need(self.places.setdefault((g.me, k), r) == r, f"page {g.me}: {k} moved from {self.places[g.me, k]} to {r}")
            g.screenshot(path=str(out / f"{self.size}-{name}-{g.me}.png"))

    def close(self): self.b.close()


def tap(g, where, **k):
    e = g.locator(where, **k).first
    e.tap(force=True) if g.touch else (e.click(force=True), g.mouse.move(2, 2))
    g.wait_for_timeout(120)


def spot(name): return ', '.join(f'.spot[aria-label{x}"]' for x in (f'^="{name},', f'^="{name}.', f'="{name}'))


def many(d, i, bets):
    d.call(d.ids[i], {"type": "craps_bets", "game": d.t.craps_game["id"], "roll": d.t.craps_game["roll"], "bets": [{"bet": b, "amount": n, **({"number": k} if k else {})} for b, k, n in bets]})


def play(pw, size, out):
    d = Desk(pw, size)
    t = d.t
    t.people[d.ids[2]].limit = 1100
    bank, a, b = d.page(0), d.page(1), d.page(2)
    me = d.ids[1]
    bets = lambda i=1: t.craps_game["bets"].get(d.ids[i], {})  # noqa: E731
    said = lambda g: g.locator(".said").inner_text()  # noqa: E731
    d.look(out, "01-door")
    tap(bank, ".sizes .btn", has_text="20")
    d.need("2,400 of your bankroll" in bank.locator(".door").inner_text() and "edge" in bank.locator(".door").inner_text(), "what the bank can lose, or that it has an edge, is not said")
    tap(bank, ".door .btn.white")
    d.need(t.craps_now and t.craps_now["max_bet"] == 20, "the bank did not open")
    d.look(out, "02-open")

    # bets go down, come off, and Undo
    keys = size in ("laptop", "large")
    press = lambda g, key, where, **k: g.keyboard.press(key) or g.wait_for_timeout(120) if keys else tap(g, where, **k)  # noqa: E731
    press(a, "m", ".stakes button", has_text="Max")
    press(a, "p", spot("Pass Line"))
    d.need(bets() == {"pass": 20}, f"Max and the line: {bets()}")
    press(a, "a", ".quick .btn", has_text="All numbers")
    d.need(len(bets().get("place", {})) == 10, "All numbers did not bet all numbers")
    press(a, "u", ".stakes .back")
    d.need(bets() == {"pass": 20}, "Undo did not take them back")
    tap(a, spot("Odds"))
    d.need("once there is a point" in said(a), "nothing says why odds cannot be bet yet")
    for n in (4, 5, 6, 9, 10): tap(a, spot(f"Number {n}"))
    tap(a, spot("Number 9"))
    d.need("9" not in bets()["place"], "a second tap does not take a bet down")
    tap(a, ".stakes .back")
    d.need(bets()["place"] == dict.fromkeys(("4", "5", "6", "9", "10"), 20), "Undo did not put it back")
    own = b.locator(".stakes input"); own.fill("7"); own.blur()
    tap(b, spot("Number 6")); tap(b, spot("Pass Line"))
    d.need(bets(2) == {"place": {"6": 7}, "pass": 7}, f"an amount of one's own: {bets(2)}")
    d.need(re.search(r"Roll\s+2[0-5] s", a.locator(".go").inner_text()) and "Leo rolls" in b.locator(".go").inner_text(), "it is not clear who rolls, or how long")
    d.need("are off" in a.locator(".onoff").inner_text() and a.locator(".num em").count() == 5, "numbers that are off do not say so")
    a.wait_for_timeout(3600)
    d.look(out, "03-off")
    press(a, "x", ".onoff")
    d.need(me in t.craps_game["on"] and "are on" in a.locator(".onoff").inner_text() and not a.locator(".num em").count(), "the numbers were not switched on")
    d.look(out, "04-on", [a])
    press(a, "x", ".onoff")

    def roll(*dice, look=None):
        t.craps_game = {**t.craps_game, "from": d.now - 1}
        d.push()
        shooter = next(p for p in d.pages if d.ids[p.me] == t.craps_now["shooter"])
        shooter.wait_for_timeout(350)
        d.dice[:] = dice
        n = t.craps_game["roll"]
        press(shooter, "r", ".go .btn")
        d.need(t.craps_game["roll"] == n + 1, "the button did not roll")
        d.need(not t.off_balance(), "the ledger is off")
        if look: a.wait_for_timeout(look[1]); a.screenshot(path=str(out / f"{size}-{look[0]}-1.png"))
        a.wait_for_timeout(2900 - (look[1] if look else 0))
    # what is pressed while the dice fly
    t.craps_game = {**t.craps_game, "from": d.now - 1}; d.push(); a.wait_for_timeout(350); d.dice[:] = (5, 3)
    press(a, "r", ".go .btn"); before = json.dumps(bets())
    d.need(not said(a), "the page tells the roll before the dice have stopped")
    tap(a, spot("Number 12"))
    d.need("in the air" in said(a) and json.dumps(bets()) == before, "a press while the dice fly is lost without a word")
    d.need("8 is the point" in said(b) and not b.evaluate("document.getAnimations().length"), "without movement the roll is not there at once")
    a.wait_for_timeout(4600)
    d.need("The point is 8" in said(a) and a.locator(".num .puck").inner_text() == "ON", "the point is not shown")
    press(a, "o", spot("Odds on 8"))
    d.need(bets()["odds"] == 60 and "+92" in a.locator(spot("Number 8")).inner_text() and "loses all 180" in a.locator(".goal").inner_text(), "one press is not full odds, or what the 8 brings is not said")
    tap(a, spot("Pass Line"))
    d.need("stays until 8 or 7" in said(a), "nothing says why the line bet stays")
    a.wait_for_timeout(3600)
    d.look(out, "05-point")
    # more bets
    press(a, "b", ".more"); a.wait_for_timeout(400)
    for x in ("Come", "Field", "Any Seven", "Hard 6"): tap(a, spot(x))
    d.need({k: bets().get(k) for k in ("come", "field", "seven", "hard")} == {"come": 20, "field": 20, "seven": 20, "hard": {"6": 20}}, f"more bets: {bets()}")
    tap(a, spot("All Small"))
    d.need("after the next 7" in said(a), "nothing says why the bonus bets are closed")
    a.wait_for_timeout(3600)
    d.look(out, "06-more", [a])
    roll(4, 2, look=("07-paying", 1650))
    d.need("6. Won 23, lost 60" in said(a) and bets().get("comes") == {"6": {"bet": 20}} and "hard" not in bets(), f"the 6: {said(a)}, {bets()}")
    d.need("6. You win 8" in said(b) and "Won 60, lost 31" in said(bank), f"the others at the 6: {said(b)}, {said(bank)}")
    press(a, "b", ".more"); a.wait_for_timeout(400)
    press(a, "o", spot("Odds on 8"))
    d.need(bets()["comes"]["6"].get("odds") == 60, "no odds behind the come bet")
    d.look(out, "08-travelled")
    # a bet held down
    n6 = a.locator(spot("Number 6")).first.bounding_box()
    a.mouse.move(n6["x"] + 20, n6["y"] + 30); a.mouse.down(); a.wait_for_timeout(700); a.mouse.up(); a.wait_for_timeout(150)
    d.need(a.locator(".tune").count() == 1 and bets()["place"]["6"] == 20, "holding a bet does not open it, or changes it")
    d.look(out, "09-held", [a])
    a.locator('.tune [data-do="n6-"]').first.click(); a.wait_for_timeout(150)
    d.need("6" not in bets()["place"], "less on a held bet did nothing")
    a.mouse.click(5, 300) if size != "sideways" else a.keyboard.press("Escape"); a.mouse.move(2, 2); a.wait_for_timeout(100)
    d.need(not a.locator(".tune").count(), "the held bet stays open")
    roll(3, 3)
    d.need("Hard 6. You win 92" in said(a) and "comes" not in bets(), f"the come bet with odds: {said(a)}")
    d.look(out, "10-hard")
    roll(2, 6)
    d.need("8, the point. You win 92" in said(a) and "pass" not in bets() and a.locator(".stage .puck").count() == 1, f"the point made: {said(a)}")
    d.look(out, "11-made")
    press(a, "s", ".quick .btn", has_text="Same bets")
    d.need(bets().get("pass") == 20 and len(bets()["place"]) == 5, f"Same bets: {bets()}")
    tap(b, spot("Pass Line"))
    roll(1, 3)
    # somebody gets up and watches
    t.command(d.ids[3], {"type": "watch"}, d.now)
    d.ids[3] = next(iter(t.watchers))
    w = d.page(3)
    d.need(w.locator(".stakes").is_hidden() and not w.locator(".go .btn").count(), "somebody who watches is offered bets")
    tap(w, spot("Number 5"))
    d.need("take a seat" in said(w), "a press of somebody who watches says nothing")
    w.wait_for_timeout(3600)
    d.look(out, "12-watch", [w])
    press(a, "d", ".quick .quiet")
    a.wait_for_timeout(150)
    d.need(bets() == {"pass": 20}, f"Take all down left {bets()}")
    press(a, "u", ".stakes .back")
    d.need(len(bets().get("place", {})) == 5, "Undo after Take all down")
    roll(3, 4, look=("13-losing", 1300))
    d.need("Seven out. You lose 140" in said(a) and not bets(), f"the seven-out: {said(a)}")
    d.look(out, "14-seven")
    # only bets that are off: nobody can roll, and the page says what to do
    for n in (5, 9): tap(a, spot(f"Number {n}"))
    a.wait_for_timeout(3600)
    d.need("Bet the Pass Line to roll" in a.locator(".goal").inner_text() and "Pass Line" in a.locator(".go").inner_text(), "with bets that are off nothing says how to go on")
    d.look(out, "15-all-off")
    # a turn at the poker table is said here too
    t.command(t.host, {"type": "start"}, d.now); d.push()
    for _ in range(3):
        if t.hand and t._actor().id not in (d.ids[1], d.ids[2]): t.command(t._actor().id, {"type": "act", "action": "fold", "hand": t.hand_id, "turn": t.hand.turn}, d.now); d.push()
    who = next((g for g in d.pages[:3] if t.hand and d.ids[g.me] == t._actor().id), None)
    if who:
        who.wait_for_timeout(200); d.need("Your turn" in who.locator("header").inner_text(), "a turn at the poker table is not said")
        d.look(out, "16-turn", [who])
    tap(a, "header button"); d.look(out, "17-rules", [a])
    d.need(all(x in a.locator("dialog").inner_text() for x in ("5.38", "16.67", "11 to 2", "175 to 1")), "the rules do not say what a bet pays and costs"); a.keyboard.press("Escape")
    # everything open, and the bank closes
    everything = [("pass", None, 20), *(("place", n, 20) for n in (2, 3, 4, 5, 6, 8, 9, 10, 11, 12)), *(("hard", n, 20) for n in (4, 6, 8, 10)), ("field", None, 20), ("seven", None, 20), ("small", None, 2), ("tall", None, 2), ("all", None, 2)]
    many(d, 1, everything); many(d, 2, [("place", n, 2) for n in (4, 5, 8, 10, 12)])
    d.push(); a.wait_for_timeout(200); d.look(out, "18-full")
    press(a, "b", ".more"); a.wait_for_timeout(400); d.look(out, "19-full-more", [a]); press(a, "b", ".more")
    tap(bank, ".close .btn", has_text="Close now")
    d.need(not t.craps_now, "the bank could not close")
    d.look(out, "20-closed")
    # the poker page: its line under Games, the note in the ledger
    p = d.page(2, "")
    p.wait_for_timeout(500)
    d.call(d.ids[0], {"type": "craps_open", "max_bet": 10}); d.push(); p.wait_for_timeout(400)
    d.need("opened a craps table" in p.locator("body").inner_text(), "no notice at the poker table")
    p.screenshot(path=str(out / f"{size}-21-notice.png"))
    p.keyboard.press("Escape"); p.evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('Games')&&b.closest('nav,header,.top,#panel'))?.click()"); p.wait_for_timeout(500)
    row = p.locator("a[href$='/craps']")
    d.need(row.count() == 1 and "max bet 10" in row.inner_text(), "Games does not show the craps table")
    if row.count(): row.scroll_into_view_if_needed(); d.need(row.bounding_box()["height"] >= 43.5, "the line under Games is small to hit")
    p.screenshot(path=str(out / f"{size}-22-games.png"))
    p.evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent.trim().startsWith('Ledger')&&b.closest('nav,header,.top,#panel'))?.click()"); p.wait_for_timeout(500)
    d.need("at craps" in p.locator("#panel").inner_text(), "the ledger does not say what craps did")
    p.screenshot(path=str(out / f"{size}-23-ledger.png"))
    d.close(); first = d.bad
    # hundredths, amounts as long as they get, and craps switched off
    bad = []
    for cents in (True, False):
        d = Desk(pw, size, cents=cents)
        d.call(d.ids[0], {"type": "craps_open", "max_bet": 83333})
        a, w = d.page(1), d.page(0)
        many(d, 1, [("pass", None, 83333), *(("place", n, 83333) for n in (2, 6, 8, 10, 12)), ("small", None, 8333)])
        a.evaluate("localStorage.crapsStake = 83333"); d.push(); d.look(out, "24-cents" if cents else "26-large")
        d.dice[:] = (4, 6); d.t.craps_game = {**d.t.craps_game, "from": d.now - 1}
        d.call(d.ids[1], {"type": "craps_roll", "game": d.t.craps_game["id"], "roll": 0}); many(d, 1, [("odds", None, 249999), ("come", None, 83333), ("field", None, 83333)]); d.push(); a.wait_for_timeout(3000)
        d.look(out, "25-cents-point" if cents else "27-large-point")
        tap(a, ".more"); a.wait_for_timeout(400); d.look(out, "28-large-more" if not cents else "28-cents-more", [a])
        if cents:
            d.t.command(d.t.host, {"type": "settings", "craps": False}, d.now); d.push()
            d.need("switched craps off" in a.locator("#craps").inner_text(), "the page does not say that craps is off")
            d.look(out, "29-off")
        d.close(); bad += d.bad
    return first + bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, default=Path.home() / "data/mixed-games/shots/craps")
    a.add_argument("--size", choices=SIZES)
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else SIZES:
            try: bad += [f"{size} {x}" for x in play(pw, size, a.out)]
            except Exception as e: bad += [f"{size} {x}" for x in [*Desk.now_at.bad, f"{Desk.now_at.where}: stopped: {str(e)[:400]}"]]; traceback.print_exc()  # noqa: E701
            print(size, "done", flush=True)
    print("\n".join(dict.fromkeys(bad)))
    print(len(set(bad)), "problems")
    sys.exit(bool(bad))
