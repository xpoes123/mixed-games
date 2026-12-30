"""Front-end checks for the real table: the page itself, header and panel included, with a table running in this process behind its socket.
  ~/code/games/games/venv/bin/python tools/check_table.py [--out DIR] [--only layout|play|live|runs|extras|split|draw|picks|boards|felt|fits|rolls|fronts|square|cents|straddles|sides|bounties|throws|notices|ends|sweats] [--size NAME] [--workers N]
Run after every change to how the table looks or responds, get 0 problems, then LOOK at the pictures. Same sizes and rules as
tools/check_ui.py, which checks the prototype; docs/UI_CHECKLIST.md says what and why."""
import argparse
import base64
import itertools
import json
import mimetypes
import os
import random
import re
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = Path(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True).stdout.strip()).parent
sys.path[:0] = [str(ROOT)]
sys.path += [str(p) for r in (ROOT, MAIN) for p in r.glob(".venv/lib/python3*/site-packages")]  # the server's packages, next to this venv's Playwright

from playwright.sync_api import sync_playwright  # noqa: E402

from poker.engine import Hand  # noqa: E402
from poker.games import BOARD, DOUBLE, GAMES, ONCE, READY, SPLITS, game as game_of  # noqa: E402
from poker.hands import BaccHand, BlackjackHand, FewPointsHand, HoldemTwoHand, Line4Hand, LineBaccHand, LineHand, OwnHighHand, PointsHand, halves, hand_type  # noqa: E402
from poker.presets import LIST  # noqa: E402
from poker.table import Clock, NewTable, Refused, SeatRequest, Table, digest, parse  # noqa: E402

sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from check_ui import PHONES, SIZES  # noqa: E402
from poker import games as games_mod  # noqa: E402
from sow import sow  # noqa: E402

CSP = "default-src 'self'; base-uri 'none'; object-src 'none'; form-action 'self'; frame-ancestors 'none'"
MORE = {"low-phone": (360, 560), "sideways": (740, 360), "portrait": (820, 1100), "wide": (1366, 768)}  # only for the checks that name them
NAMES = ["Maya", "Leo", "Priya", "Sam", "Noor", "Bartholomew Longname"]


# Games as people put them together, as different from each other and as full as they get. `--own` looks at these and at three with a name.
OWN = {"h2-9": "Lines for Two", "s5-draw-bid-five-bacc-jack": "Everything", "s5-16-five-bacc-most": "Big Square", "s5-2x-five-bacc-jack": "Twice the Trouble", "o6-9x2-most-few": "High and Low Tide", "o5-2x-draw-bacc-jack": "Casino",
       "o5-dice-pass-few": "Hot Potato", "s5-9x2-draw-five-jack": "Four Corners Eight Edges", "o6-16-pass-bid-most": "Hoarders", "h2-2x": "Two Rivers"}
ONCE = ONCE | {g for g in OWN if game_of(g).once}
BOARD = BOARD | {g: game_of(g).board for g in OWN}


class Two(str):
    """A game with the option "Double board" on: the same as its key, but called plo-double in names of checks and pictures."""
    def __format__(self, spec): return self[:] + "-double"
    __repr__ = __str__ = lambda self: f"{self}"


class Sim:
    """A real table with everybody seated. Seat i is person i."""

    def __init__(self, n=6, game="nlhe", stacks=None, blinds=(10, 20), run_twice="off", now=1_000_000.0, roll="off", cents=False, straddle=False, sides=None, auction=False):
        n = min(n, game_of(game[:]).seats)  # one deck
        self.now, self.version, stacks = now, 0, (stacks or [2000] * n)[:n]
        first = parse(NewTable, {"title": "Friday", "name": NAMES[0], "stack": stacks[0], "pin": "123456", "stakes": {"small_blind": blinds[0], "big_blind": blinds[1]}, "run_twice": run_twice, "roll": roll, "games": [game[:]], "names": {k: v for k, v in OWN.items() if k == game[:]}, "double": isinstance(game, Two), "cents": cents, "straddle": straddle, "peel": "off", **(sides or {})})  # the river peel has tools/check_peel.py
        t = self.t = Table.create(first, ["00", "x"], digest("0"), Clock(), self.now)
        for i in range(1, n):
            t.request(digest(str(i)), parse(SeatRequest, {"name": NAMES[i], "stack": stacks[i], "cents": cents, "sides": list(t._asks().values())}), None, self.now)
            t.command(t.host, {"type": "approve", "request": list(t.requests)[-1], "seat": i}, self.now)
        self.ids = [t.person(digest(str(i))).id for i in range(n)]
        for p in self.ids:
            t.set_online(p, True, self.now)
        for p in self.ids if straddle else ():
            t.command(p, {"type": "straddle", "on": True}, self.now)
        t.command(t.host, {"type": "start"}, self.now)
        if not auction:
            self.auction()

    def throws(self):
        """Crayfish, everybody all in: past the dice."""
        while self.t.hand and self.t.hand.waiting == "throw":
            self.now = max(self.now, self.t.deadline); self.t.tick(self.now)

    def all_in(self):
        """Everybody says yes to the side games that the host has just set."""
        for p in self.ids:
            for x in self.t._my_sides(self.t.people[p]):
                if not x["answer"]: self.t.command(p, {"type": "side_answer", "terms": x["terms"], "ok": True}, self.now)

    def auction(self):
        """Past the bids and picks a hand may begin with: nobody bids, the server picks."""
        t = self.t
        while t.hand and t.hand.auction and t.hand.auction["phase"] != "over":
            self.now = max(self.now, t.deadline); t.tick(self.now)

    def who(self):
        """The id of who decides. While everybody chooses at the same time: somebody who has not chosen yet, person 0 last."""
        if p := self.t._actor(): return p.id
        left = [i for i in self.ids if self.t.passing and i in self.t.passing]
        return left[-1] if left else None

    def act(self, action, **f):
        if action != "take": self.auction()
        if self.t.passing and action not in ("pass", "discard", "split"): return self.passive()  # no check, bet or fold there
        self.now += 1
        self.t.command(self.who(), {"type": "act", "hand": self.t.hand_id, "turn": self.t.hand.turn, "action": action, **f}, self.now)

    def passive(self):
        if self.t.hand.auction and self.t.hand.auction["phase"] != "over": return self.auction()
        if self.t.hand.waiting == "throw": return self.throws()
        if self.t.peeling: self.now = max(self.now, self.t.deadline); return self.t.tick(self.now)  # nobody bends the river up
        q = self.t.hand.legal(self.t.hand.to_pass[-1]) if self.t.passing else self.t.hand.legal()
        if q.get("pick"): return self.act(q["pick"]["do"], cards=list(range(q["pick"]["count"])))
        if q["draw"]: return self.act("draw", cards=[])
        self.act("check" if q["check"] else "call")

    def next(self):
        self.now = self.t.next_at
        self.t.tick(self.now)
        self.auction()

    def view(self, i=0):
        self.version += 1
        return {**json.loads(json.dumps(self.t.view_for(self.ids[i], self.now))), "type": "state", "now": int(self.now * 1000), "version": self.version}


class Browser:
    """The real page. Its files come from disk, its socket ends here."""

    def __init__(self, pw, name, unit="chips", panel=False, mobile=False, status="member", seated=True, more=None):
        self.w, self.h = {**SIZES, **MORE}[name]
        self.b = pw.chromium.launch()
        ctx = self.b.new_context(viewport={"width": self.w, "height": self.h}, device_scale_factor=2 if self.w < 900 else 1, has_touch=mobile or name in PHONES, is_mobile=mobile)
        ctx.add_init_script(f"""localStorage.setItem('poker-table',{json.dumps(json.dumps({"unit": unit}))});localStorage.setItem('poker.panel','{"open" if panel else "shut"}');
          Object.defineProperty(document,'hidden',{{get:()=>!!window.__still}});document.addEventListener('securitypolicyviolation',e=>console.error('CSP '+e.violatedDirective))""")
        self.screens, self.ux = [], []; self.errs, self.sent, self.ws, self.sim, self.last = [], [], None, None, (time.time(), 0)
        g = self.g = ctx.new_page()
        g.on("pageerror", lambda e: self.errs.append(str(e)[:200]))
        g.on("console", lambda m: m.type == "error" and self.errs.append(m.text[:200]))
        ctx.route("**/*", self._file)
        g.route_web_socket(re.compile("/ws$"), self._socket)
        self.status, self.more = status, more or {}
        g.goto("http://table.test/t/" + "x" * 16)
        if not seated: g.wait_for_timeout(500); return
        g.wait_for_function("()=>!document.querySelector('#room').hidden")
        for _ in range(100):
            if self.ws: break
            g.wait_for_timeout(30)
        g.evaluate("document.fonts.ready")

    def _file(self, route):
        path = route.request.url.split("table.test", 1)[-1].split("?")[0]
        if path == "/api/presets":
            return route.fulfill(json=LIST)
        if path.startswith("/api/"):
            return route.fulfill(json={"status": self.status, "title": "Friday", "host": "Maya", "watch": True, **self.more})
        f = ROOT / "poker/static" / (path.removeprefix("/static/") if path.startswith("/static/") else "index.html")
        if not f.is_file():
            return route.fulfill(status=204)
        route.fulfill(body=f.read_bytes(), headers={"content-type": mimetypes.guess_type(f.name)[0] or "font/woff2", "content-security-policy": CSP})

    def _socket(self, ws):
        again, self.ws = self.ws, ws
        ws.on_message(self._message)
        if again and self.sim: self.push()  # like the server. The page connects again when a check computes for longer than it waits for a pong

    def _message(self, data):
        m = json.loads(data)
        if m["type"] == "ping":  # the clock over here runs on from the last state sent
            at, now = self.last
            return self.ws.send(json.dumps({"type": "pong", "t": m["t"], "now": int(now + (time.time() - at) * 1000)}))
        if m["type"] == "screen": return self.screens.append(m["small"])  # no answer to that
        if m["type"] == "ux": return self.ux.extend(m["events"])  # nor to that
        self.sent.append(m)
        if not self.sim: return
        try:
            self.catch_up()
            self.sim.t.command(self.sim.ids[0], {k: v for k, v in m.items() if k not in ("id", "key")}, self.sim.now)
            self.ws.send(json.dumps({"re": m["id"], "type": "ok", **({"secret": "x" * 43, "expires_at": int(self.sim.now * 1000) + 300000} if m["type"] == "move" else {})}))
            if m["type"] == "throw": self.throw(0, self.sim.ids.index(m["person"]), m["item"])
            if m["type"] == "emote": self.emote(0, m["emote"], m.get("person"))
            if m["type"] in getattr(self, "waits", {}): self.ws.send(json.dumps({"type": "wait", "what": m["type"], "hand": None, **self.waits[m["type"]]}))
            self.push()
        except Refused as e:
            self.ws.send(json.dumps({"re": m["id"], "error": str(e)}))

    def throw(self, a, b, item):
        self.ws.send(json.dumps({"type": "throw", "from": self.sim.ids[a], "to": self.sim.ids[b], "item": item}))

    def emote(self, a, emote, to=None):
        self.ws.send(json.dumps({"type": "emote", "from": self.sim.ids[a], "emote": emote, **({"to": to} if to else {})}))

    def give(self, state):
        at, now = self.last
        self.last = time.time(), max(state["now"], now + (time.time() - at) * 1000)
        self.ws.send(json.dumps(state))

    def catch_up(self):
        """Real time has gone by at the table too."""
        self.sim.now = max(self.sim.now, (self.last[1] + (time.time() - self.last[0]) * 1000) / 1000)

    def setting(self, line=None, part="Host"):
        """The settings at one part, or at the page behind one of its lines."""
        g = self.g
        if not g.locator("#view-settings:visible").count(): g.keyboard.press("s"); g.wait_for_timeout(450)
        if g.locator("#view-settings .pagehead:visible").count(): g.locator("#view-settings .goback").click()
        if (tab := g.locator("#panel .sections").get_by_role("tab", name=part, exact=True)).is_visible(): tab.click()
        g.locator("#set-host .advanced").evaluate("(e,on)=>{e.open=on}", part == "Host")
        if line: g.locator(f"#set-{part.lower()} button.go", has_text=line).first.click(); g.wait_for_timeout(120)

    def switch(self, words):
        """One of the lines that count at once."""
        return self.g.locator("#panel label.set", has_text=words)

    def save(self):
        self.g.locator("#set-form .btn.white").click(); self.g.wait_for_timeout(250)

    def push(self):
        self.catch_up()
        self.give(self.sim.view())

    def still(self, state, wait=60):
        """Draw a state at once, as a page that comes back does."""
        self.g.evaluate("window.__still=true")
        self.give(state)
        self.g.wait_for_timeout(wait)
        self.g.evaluate("window.__still=false;document.getAnimations().filter(a=>a instanceof CSSTransition||!a.effect?.target?.closest?.('.ring')).forEach(a=>{try{a.finish()}catch{a.cancel()}})")
        self.g.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")


# How many frames until something has landed where it can be seen, and whether anything flew on the way.
CALM = r"""()=>{let n=0,flew=false;window.calm=new Promise(done=>{const look=()=>{flew||=!!document.querySelector('.thing');[...document.querySelectorAll('.landed')].some(e=>getComputedStyle(e).opacity>.9)||++n>600?done([flew,n]):requestAnimationFrame(look)};look()})}"""

# What is on screen is what the state says.
SAME = r"""S=>{const E=[],root=document.querySelector('#table'),q=s=>[...root.querySelectorAll(s)],h=S.hand,me=S.you.seat??0/* somebody who watches */,slot=s=>(s-me+6)%6,live=h&&!h.done,BB=S.table.stakes.big_blind;
  const fmt=n=>JSON.parse(localStorage.getItem('poker-table')).unit=='bb'?(Math.round(n/BB*10)/10).toLocaleString('en-US')+' BB':S.table.cents?Math.floor(n/100).toLocaleString('en-US')+(n%100?'.'+String(n%100).padStart(2,'0'):''):n.toLocaleString('en-US');
  const ok=(n,a,b)=>{a=JSON.stringify(a);b=JSON.stringify(b);if(a!==b)E.push('wrong '+n+': '+a+' instead of '+b)};
  const on=h?.players.filter(p=>!p.folded).map(p=>p.seat),over=S.passing&&!S.you.watching&&h.kind!='flip'&&{'first pass':3,'second pass':2,'third pass':1}[h.street],far=over&&on.includes(me)?((h.places||1)-1)%(on.length-1)+1:0,next=k=>on[(on.indexOf(me)+k+on.length)%on.length],to=far?next(far):null,from=far?next(-far):null,pass=s=>s===to?(to===from?'Swap ':'Gets ')+over:s===from?'Passes you '+over:'';/* while cards are passed, who gets yours and whose you get are marked */
  const lg=h&&!h.done&&h.log.filter(e=>/^draw_/.test(e.type)).pop(),offer=lg?.type=='draw_open'?h.to_act:null;
  for(const p of S.people){const e=root.querySelector(`.seat[data-slot="${slot(p.seat)}"]`);ok('stack',e.querySelector('.st').textContent,fmt(p.stack));const hp=h?.players.find(x=>x.seat==p.seat),own=h?.done&&p.seat!=S.you.seat&&hp&&!hp.folded&&hp.cards.length&&hp.cards.every(c=>c.card)&&h.wins.some(w=>w.hand)&&!h.wins.some(w=>w.half||w.run)&&new Set(h.wins.map(w=>h.wins.filter(x=>x.pot==w.pot).map(x=>x.seat).sort().join())).size<2;/* then its hand stands there. Of several parts none does */if(S.sweats?.some(x=>x.cards&&x.from==p.id))ok('only you',/Only you$/.test(e.querySelector('.drew').textContent),true);else if(live&&S.shown[p.seat]&&(hp.folded?p.seat!==S.you.seat:hp.cards.some(c=>c.down)))ok('shown to all',/Shown$/.test(e.querySelector('.drew').textContent),true);else if(own)ok('hand named',!!e.querySelector('.drew').textContent,true);else ok('cards drawn',e.querySelector('.drew').textContent,pass(p.seat)||(L=>!L?.length||offer===p.seat?'':L[0]?'Drew '+L[0]:'Stood pat')(h?.players.find(x=>x.seat==p.seat)?.drew));ok('active plate',e.classList.contains('act'),S.passing?S.passing.waiting.some(w=>w.seat===p.seat):(S.timer??S.roll)?.seat===p.seat)}
  const code=e=>(e.querySelector('.r')??e.querySelector('.f text')).textContent.replace('10','T')+(e.querySelector('.f').style.color.match(/--(.)/)||[])[1],lost=new Set([...(h?.dice?.thrown||[]),...(h?.done&&S.rabbit?.dice||[])].map(d=>d.n-1)),up=q('.card.up').map(code).sort(),want=[...[...(h?.boards?[...h.boards[0],...h.boards[1].filter(c=>!h.boards[0].some(d=>d.card==c.card))]:h?.board||[]),...(h?.done&&S.rabbit?.cards||[])].filter((c,i,L)=>!lost.has(L.length>5?i%5:i)),...(h?.players||[]).flatMap(p=>h.done&&p.seat!=S.you.seat/* you still see all of yours */&&S.shown[p.seat]||S.sweats?.find(x=>x.cards&&x.from==p.person)?.cards||(live&&S.shown[p.seat]&&(p.folded?p.seat!==S.you.seat:p.cards.some(c=>c.down))?S.shown[p.seat]:p.cards))].filter(c=>c.card);
  ok('cards face up',up,want.map(c=>c.card).sort());ok('cards that are out',q('.card.out:not(.up)').length,lost.has(5)?lost.size*(h.boards?2:1)-(h.boards?2:1):lost.size*(h?.boards?2:1));ok('cards face down',q('.card:not(.up,.out)').length,(h?.players||[]).reduce((n,p)=>n+(S.sweats?.some(x=>x.cards&&x.from==p.person)?0:h.done&&S.shown[p.seat]?0:p.cards.filter(c=>c.down).length&&p.cards.length-(live&&S.shown[p.seat]?.length||p.cards.filter(c=>!c.down).length)),0));
  ok('bets',q('.chips:not(.ghost) .amt').map(e=>e.textContent).sort(),live?h.players.filter(p=>p.bet).map(p=>fmt(p.bet)).sort():[]);
  const G={nlhe:"Hold'em",pineapple:'Crazy Pineapple',plo:'PLO',plo5:'PLO5',plo6:'PLO6',sohe:'SOHE',sobacc:'SOHE Omahabac',sojack:'SOHE Omahajack',sodraw:'SOHE Drawmaha',sodrawbacc:'SOHE Drawmabacc',auctionplo:'Auction PLO',auctionbacc:'Auction Bacc',tictac:'Tic Tac',tesseract:'Tesseract',tictacbacc:'Tic Tac Draw Bacc',drawmaha49:'Drawmaha 49',pass49:'Pass 49',teamplo:'Team PLO',plo8:'Omaha Hi-Lo',bigo:'Big O',irish:'Irish'},id=(h||S.table).game;{const n=q('.mark.made-of:not([hidden])').length;if(n>1)E.push('what the pot is split into stands there twice')}q('.mark:not([hidden],.made-of)').forEach(e=>ok('name on the felt',e.textContent.replace('\u00a0',' '),(h?.by_dice&&h.by_dice.kind!='pay'?'Dice bomb':S.table.names[id]||G[id]||id[0].toUpperCase()+id.slice(1))+((h?h.double:S.table.double)&&!/-(2x|9x2)/.test(id)?' ×2':'')));
  if(S.legal)ok('call button',root.querySelector('.a.call span').textContent.replace(/^(Call|All in) /,'').replace('\u00a0',' '),S.legal.call?fmt(S.legal.call)+(h.players.some(p=>'partner' in p)?' each':''):'Check');return E}"""

MEASURE = r"""S=>{const root=document.querySelector('#table'),q=(s,e=root)=>[...e.querySelectorAll(s)],Z=+getComputedStyle(document.documentElement).getPropertyValue('--zoom')||1,R=e=>e.getBoundingClientRect(),B=[];
  const seen=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility=='visible',push=(n,o,r)=>r.width&&B.push({n,o,x:r.left,y:r.top,X:r.right,Y:r.bottom}),text=(n,o,e)=>{if(!seen(e)||!e.textContent)return;const d=document.createRange();d.selectNodeContents(e);push(n,o,d.getBoundingClientRect())};
  const seats=q('.seat').map(e=>({e,i:+e.dataset.slot,x:R(e).x+R(e).width/2,y:R(e).y+R(e).height/2})),near=r=>seats.reduce((a,b)=>Math.hypot(b.x-r.x-r.width/2,b.y-r.y-r.height/2)<Math.hypot(a.x-r.x-r.width/2,a.y-r.y-r.height/2)?b:a).i;
  for(const s of seats)push('plate '+s.i,'p'+s.i,R(s.e.querySelector('.plate')));q('.slot').forEach(e=>push('place on the board','b',R(e)));for(const s of seats){const n=B.length;text('cards drawn '+s.i,'d',s.e.querySelector('.drew'));if(B[n])B[n].y+=4}
  // A card face up is known by what it is, one face down belongs to the nearest seat.
  const code=e=>(e.querySelector('.r')??e.querySelector('.f text')).textContent.replace('10','T')+(e.querySelector('.f').style.color.match(/--(.)/)||[])[1],h=S.hand,of={};for(const p of h.players)for(const c of[...S.shown?.[p.seat]||[],...S.sweats?.find(x=>x.cards&&x.from==p.person)?.cards||p.cards])if(c.card){const i=(p.seat-(S.you.seat??0)+6)%6;of[c.card]=(of[c.card]??i)==i?i:-1} // with a second deck two people may hold the same card
  q('.card').forEach(c=>{const i=c.classList.contains('up')&&of[code(c)]!=-1?of[code(c)]:c.classList.contains('out')?null:near(R(c));push(i==null?'board':'cards '+i,i==null?'b':'p'+i,R(c));if(B.length)B[B.length-1].down=!c.classList.contains('up')});
  q('.chips').forEach(c=>{if(getComputedStyle(c).opacity=='0')return;const s=R(c.querySelector('svg')),m=3*Z,i=near(s);B.push({n:'chips '+i,o:'c'+i,x:s.left+m,y:s.top+m,X:s.right-m,Y:s.bottom-m*2});text('amount '+i,'c'+i,c.querySelector('.amt'))});
  if(seen(root.querySelector('.pot')))text('pot','pot',root.querySelector('.pot'));if(root.querySelector('.msg.on'))text('result','msg',root.querySelector('.msg span'));text('hand name','made',root.querySelector('.made'));q('.mark span').forEach(e=>{if(getComputedStyle(e.parentNode).opacity=='0')return;const n=B.length,many=e.firstElementChild;text(many?'what the pot is split into':'name on the felt','mark',e);if(B[n]){const r=B[n],k=many?2*Z:(r.Y-r.y)*.22;r.y+=k;r.Y-=k}}); // capitals: the letters, not the line
 push('dealer button','btn',R(root.querySelector('.dealer')));
  q('b,span,small',document.querySelector('#game')).forEach(e=>text('title','h',e));q('nav button',document).forEach(e=>{const s=e.querySelector('svg');if(seen(s))push('top icons','h',R(s))});{const own=root.querySelector('.later .mine');if(own&&seen(own))push('your rebuy','own',R(own));const next=root.querySelector('.later button');text('sit out next hand','next',next?.querySelector('span'))}q('.notice',document).forEach(e=>{if(!seen(e))return;if(root.classList.contains('large'))push('notice','n',R(e));else for(const k of e.children)push('notice','n',R(k))});
  const bad=new Set(),T=2.5;{const t=document.querySelector('#top').getBoundingClientRect();if(t.top>2)bad.add('the top bar is not at the top: '+Math.round(t.top))}for(let i=0;i<B.length;i++)for(let j=i+1;j<B.length;j++){const a=B[i],c=B[j];if(a.o==c.o||a.o=='d'&&c.down||c.o=='d'&&a.down/* what somebody drew may lie on the backs of cards */)continue;const w=Math.min(a.X,c.X)-Math.max(a.x,c.x),h=Math.min(a.Y,c.Y)-Math.max(a.y,c.y);if(w>T&&h>T)bad.add(a.n+' over '+c.n+' by '+Math.round(w)+'x'+Math.round(h))}
  const bar=R(root.querySelector('.bar')).top,panel=document.querySelector('#panel.open'),edge=panel&&innerWidth>=900?R(panel).left:innerWidth;
  for(const a of B){if(a.x<3||a.X>(a.o=='h'?innerWidth:edge)-3||a.y<0)bad.add(a.n+' runs off the screen');if(a.o=='n'){for(const e of q('.bar button,.pills button,.choose button')){const r=R(e);if(seen(e)&&Math.min(r.right,a.X)-Math.max(r.left,a.x)>T&&Math.min(r.bottom,a.Y)-Math.max(r.top,a.y)>T)bad.add('notice over the button '+e.textContent)}}else if(a.Y>bar+(a.n=='hand name'&&document.querySelector('.made.first')?7:1)/* two lines: into the padding above the buttons */&&a.o!='h')bad.add(a.n+' runs into the buttons')}
  q('.card').forEach(c=>{if(!c.querySelector('.in').getClientRects().length)bad.add('a card is not drawn')});if(getComputedStyle(root.querySelector('.pot')).backgroundColor!='rgba(0, 0, 0, 0)')bad.add('the pot has a box behind it');
  const F=R(root.querySelector('.felt'));for(const a of B)if(a.o=='mark'&&(a.x<F.left+6||a.X>F.right-6))bad.add('the name runs off the felt');
  const f=F,k=f.width/f.height;if(root.classList.contains('large')?k<1.6||k>2.6:k<.48||k>.85)bad.add('table shape is '+k.toFixed(2));if(f.left<edge*.05)bad.add('table touches the sides');
  if(document.documentElement.scrollWidth>innerWidth)bad.add('page scrolls sideways');if(!document.fonts.check('700 20px Overpass'))bad.add('font did not load');
  if(document.elementFromPoint(innerWidth/2,innerHeight-20)==document.documentElement)bad.add('nothing under the mouse at the bottom');
  const low=innerWidth>innerHeight?30:37;q('.bar button,.pills button').concat(q('nav button',document)).forEach(e=>{if(!seen(e))return;const r=R(e);if(matchMedia('(max-width:899px)').matches&&(r.width<low||r.height<low))bad.add('small target: '+(e.textContent||e.title));if(r.bottom>innerHeight+1||r.right>innerWidth+1)bad.add('button off the screen: '+e.textContent);if(e.scrollWidth>e.clientWidth+1)bad.add('text cut off: '+e.textContent)});
  q('.pills button,.go button,.adv button').forEach(e=>{if(!seen(e))return;const d=document.createRange();d.selectNodeContents(e);const a=d.getBoundingClientRect(),b=R(e);if(Math.abs(a.top+a.height/2-b.top-b.height/2)>4||Math.abs(a.left+a.width/2-b.left-b.width/2)>4)bad.add('text not in the middle: '+e.textContent)});
  // a name may lose its top edge to the cards, not its middle
  q('.card.up').forEach(c=>{const a=R(c);for(const s of seats){const e=s.e.querySelector('.n'),b=R(e);if(e.textContent&&a.left<b.right&&a.right>b.left&&a.top<b.top&&a.bottom>b.top+b.height*.62)bad.add('cards hide the name at seat '+s.i)}});
  const m=root.querySelector('.made'),was=m.textContent;const tight=seen(root.querySelector('.rollit'))||seen(root.querySelector('.outs>button:not([hidden])'));for(const t of tight?['Queens full of sevens']:['High: two pair, aces and tens  \u00b7  Low: 8-6-4-3-A','You would have had: ten high straight flush']){m.textContent=t;if(m.scrollWidth>m.clientWidth)bad.add('no room for: '+t)}m.textContent=was;const sp=root.classList.contains('split'),kids=[...m.childNodes];root.classList.add('split');for(const t of[...(tight?[['Omaha: pair of jacks.','Draw: king high.','Bacc: 4']]:[['Omaha: queens full of sevens.','Draw: queens full of sevens.','Blackjack: bust'],['Omaha: three of a kind, then full house.','Draw: three of a kind.','Blackjack: bust, then 21']])]){m.replaceChildren(...t.flatMap(x=>{const e=document.createElement('span');e.textContent=x;return[e,' ']}));if(m.scrollWidth>m.clientWidth||m.scrollHeight>m.clientHeight)bad.add('no room for: '+t.join(' '))}root.classList.toggle('split',sp);m.replaceChildren(...kids);
  q('.plate .st').forEach(e=>{if(e.scrollWidth>e.parentNode.offsetWidth)bad.add('plate too narrow for '+e.textContent)});
  return[...bad]}"""


def grow(state, n):
    """The same state with n cards each: no game here deals six yet, but the table must have room for them."""
    h = state["hand"]
    used = {c["card"] for c in [*h["board"], *(state.get("rabbit") or {}).get("cards", [])]} | {c["card"] for p in h["players"] for c in state["shown"].get(str(p["seat"]), p["cards"]) if "card" in c}
    rest = [r + s for r in "23456789TJQKA" for s in "cdhs" if r + s not in used]
    for p in h["players"]:
        for cards in {id(x): x for x in (p["cards"], state["shown"].get(str(p["seat"]), []))}.values():
            for _ in range(n - len(cards) if cards else 0):
                cards.append({**cards[0], "card": rest.pop()} if "card" in cards[0] else dict(cards[0]))
            del cards[n:]
    return state


def twice(state, dealt=4):
    """The state as the server sends it when the board runs twice (docs/API.md). `dealt`: how many cards of the two runs are out."""
    h = state["hand"]
    used = {c["card"] for c in h["board"]} | {c["card"] for p in h["players"] for c in state["shown"].get(str(p["seat"]), p["cards"]) if "card" in c}
    rest = [{**h["board"][0], "card": r + s} for r in "23456789TJQKA" for s in "cdhs" if r + s not in used]
    first = h["board"][:3 + min(dealt, 2)]
    h["boards"] = [first, h["board"][:3] + rest[:min(2, max(0, dealt - 2))]]
    h["board"] = first
    cut = next(i for i, e in enumerate(h["log"]) if e["type"] == "street" and e["name"] == "turn")
    h["log"] = h["log"][:cut] + [{"type": "run_twice"}] + [{"type": "street", "name": x, "run": r} for r in (1, 2) for x in ("turn", "river")][:dealt] + [e for e in h["log"][cut:] if e["type"] != "street"]
    h["wins"] = [{**w, "run": r, "amount": w["amount"] // 2 + (w["amount"] % 2 if r == 1 else 0)} for r in (1, 2) for w in h["wins"]]
    return state


def scenes(game):
    """(name, sim): the moments worth looking at. Every one is seen from all six seats, so the dealer button is at every place."""
    s = Sim(game=game)
    yield "blinds", s
    s = Sim(game=game)
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(6)]
    s.act("bet", amount=60), s.act("raise", amount=180), s.act("call"), s.act("call"), s.act("call")
    yield "usual bets", s
    s = Sim(game=game, stacks=[88000] * 6, blinds=(500, 1000))
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(12)]
    s.act("bet", amount=5950), [s.act("call") for _ in range(4)]
    yield "huge bets", s
    s = Sim(game=game, stacks=[900000] * 6, blinds=(5000, 10000))
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(12)]
    s.act("bet", amount=min(59500, s.t.hand.legal()["raise"]["max"])), [s.act("call") for _ in range(4)]
    yield "enormous bets", s
    s = Sim(game=game)
    while s.t.hand: s.passive()
    yield "showdown", s
    s = Sim(game=game, stacks=[2000, 700, 300, 2600, 1500, 1000])
    for street in range(4):  # everybody all in for a different amount: side pots
        while s.t.hand and s.t.hand.street == street:
            k = s.t.hand.legal()["raise"]
            s.act(k["kind"], amount=k["max"]) if k and random.random() < .8 else s.passive()
        if street == 0 and s.t.hand: yield "side pots", s
        if not s.t.hand: break
    yield "side pots won", s
    s = Sim(game=game)
    [s.passive() for _ in range(6)], s.act("check"), s.act("bet", amount=60)
    while s.t.hand: s.act("fold")
    yield "everybody folded", s
    s.t.command(s.ids[1], {"type": "rabbit", "hand": s.t.hand_id}, s.now)
    yield "rabbit hunt", s


def cent_scenes(game):
    """The same moments at a table with cents, and amounts as wide as they get."""
    s = Sim(game=game, cents=True, blinds=(10, 20))
    yield "blinds", s
    s = Sim(game=game, stacks=[123475] * 6, blinds=(25, 50), cents=True)
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(6)]
    s.act("bet", amount=135), s.act("raise", amount=405), s.act("call"), s.act("call"), s.act("call")
    yield "usual bets", s
    s = Sim(game=game, stacks=[246955] * 6, blinds=(600, 1235), cents=True)
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(12)]
    s.act("bet", amount=min(6172, s.t.hand.legal()["raise"]["max"])), [s.act("call") for _ in range(4)]
    yield "huge bets", s
    s = Sim(game=game, stacks=[9876543] * 6, blinds=(50000, 123475), cents=True)
    [s.passive() for _ in range(6)], [s.act("check") for _ in range(12)]
    s.act("bet", amount=min(612345, s.t.hand.legal()["raise"]["max"])), [s.act("call") for _ in range(4)]
    yield "enormous bets", s
    s = Sim(game=game, stacks=[1975] * 6, blinds=(1, 2), cents=True)
    [s.passive() for _ in range(24)]
    yield "showdown", s
    s = Sim(game=game, stacks=[123475, 70035, 30015, 260007, 150001, 100009], blinds=(10, 20), cents=True)
    while s.t.hand:
        k = s.t.hand.legal()["raise"]
        s.act(k["kind"], amount=k["max"]) if k and random.random() < .8 else s.passive()
    yield "side pots won", s


def layout(a):
    name, out, panel, square, *cents = a
    bad, shots = set(), {"usual bets", "enormous bets", "showdown", "side pots won", "rabbit hunt"}
    with sync_playwright() as pw:
        for unit in ("chips", "bb"):
            p = Browser(pw, name, unit, panel)
            for game, cards in (("tesseract", 4),) if square == "tesseract" else (("tictac", 4), ("tictac", 5)) if square else (("nlhe", 2), ("plo", 4), ("plo", 6), ("plo", 5), ("plo", 3)):
                if unit == "bb" and cards not in (2, 6) and not square: continue
                for label, s in (cent_scenes if cents else scenes)(game):
                    if cards in (3, 5) and not square and label != "side pots won": continue
                    for v in range(12 if label == "side pots won" and not square else 6):
                        state = grow(s.view(v % 6), cards)
                        if v > 5: twice(state)
                        state["version"] = p.version = getattr(p, "version", 0) + 1
                        p.still(state)
                        found = p.g.evaluate(MEASURE, state) + p.g.evaluate(SAME, state)
                        bad |= {f"{label}{' twice' * (v > 5)}, {cards} cards, {unit}: {x}" for x in found}
                        if v % 6 == 1 and unit == "chips" and label in shots or found and unit == "chips":
                            p.g.screenshot(path=f"{out}/{name}{'-panel' if panel else ''}{'-cents' if cents else ''}-{f'tesseract-{cards}' if square == 'tesseract' else f'square-{cards}' if square else cards}-{label.replace(' ', '-')}{'-twice' * (v > 5)}{'-BAD' if found else ''}.png")
                if square or cards != 4 or unit == "bb" or cents: continue
                s = Sim(game=game, stacks=[88000] * 6)
                [s.passive() for _ in range(6)]
                for many in (3, 4, 5):  # chance seldom makes this: many side pots, and the upper seats bet
                    state = s.view()
                    state["version"] = p.version = p.version + 1
                    state["hand"]["pots"] = [{**state["hand"]["pots"][0], "amount": x} for x in [1800, 2000, 1240, 1100, 900][:many]]
                    for x in state["hand"]["players"]: x["bet"] = 1100 if x["seat"] in (2, 4) else 0
                    p.still(state)
                    found = p.g.evaluate(MEASURE, state)
                    bad |= {f"{many} pots and bets: {x}" for x in found}
                    if many == 5 or found: p.g.screenshot(path=f"{out}/{name}{'-panel' if panel else ''}-{many}-pots.png")
            errs = p.errs
            p.b.close()
            bad |= {"page error: " + e for e in errs}
    return f"layout {name}{f' {square}' if square else ''}{' with cents' if cents else ''}{' with the panel' if panel else ''}", sorted(bad)


def play(a):
    """Uses every control on the page and checks its effect, for two cards and for four."""
    name, out, game = a
    phone, bad = name in PHONES, []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        n = 2 if game in ("nlhe", "auction") else 4
        shot = lambda label: g.screenshot(path=f"{out}/{name}-{game}-{label}.png")
        box = lambda s: ev("s=>{const r=document.querySelector(s).getBoundingClientRect();return[r.x+r.width/2,r.y+r.height/2,r.width,r.height]}", s)
        label = lambda: ev("document.querySelector('.a.raise span').textContent")
        mode = lambda: ev("document.querySelector('.bar').className")
        def fresh(before=3, **k):
            """A new hand, played by the others until it is seat 0's turn."""
            p.sim = Sim(game=game, **k)
            p.sim.version = getattr(p, "version", 0) + 100
            p.version = p.sim.version + 1000
            while p.sim.t._actor().id != p.sim.ids[0]: p.sim.passive()
            p.still(p.sim.view()); g.wait_for_timeout(450)
        fresh(); shot("my-turn")
        if phone:
            need(label() == "Raise", "the closed raise button says " + label()); g.click(".a.raise"); g.wait_for_timeout(120)
            need("sizing" in mode() and not p.sent, "Raise does not open the sizes"); gap = ev("document.querySelector('.go').getBoundingClientRect().top-document.querySelector('.size').getBoundingClientRect().bottom"); need(-2 < gap < 14, f"the sizes are not right above the buttons: {gap}")
        t, k = box(".track"), box(".knob"); x = t[0] + t[2] * .15
        g.mouse.move(k[0], k[1]); g.mouse.down(); g.mouse.move(x, t[1], steps=4); g.wait_for_timeout(80)
        need(abs(box(".knob")[0] - x) < 14, f"the slider does not follow the finger: {x:.0f}, knob {box('.knob')[0]:.0f}"); g.mouse.up()
        amount = ev("document.querySelector('.amount').textContent")
        need(label().endswith(" " + amount) and ev("document.querySelector('.ghost .amt').textContent") == amount, "the raise button shows another amount than the slider"); shot("sizing")
        if phone: g.click(".a.shut"); g.wait_for_timeout(120); need("sizing" not in mode() and label() == "Raise" and ev("!document.querySelector('.ghost')"), "Back does not put the sizes away")
        c = box(".card.mine"); g.mouse.move(c[0] - c[2] * .3, c[1]); g.mouse.down(); g.mouse.move(c[0] - c[2] * .3 + 40, c[1] - 30, steps=4); d = box(".card.mine")
        need(abs(d[0] - c[0] - 40) < 8 and abs(d[1] - c[1] + 30) < 8, "a card does not follow the finger")
        g.mouse.move(c[0], c[1] - p.h * .4, steps=3); g.mouse.up(); g.wait_for_timeout(120)
        need(p.sent and p.sent[-1].get("action") == "fold", "flicking the cards up does not fold"); g.mouse.move(3, p.h / 2); g.wait_for_timeout(1100)
        need(not ev("document.querySelector('.paying')"), "the flick that folds opens the box to sell a look")
        now = "[...document.querySelectorAll('.card.mine')].map(e=>{const r=e.getBoundingClientRect();return[e.classList.contains('up'),e.classList.contains('laid'),r.x+r.width/2,r.y+r.height/2]})"
        st = ev(now); need(len(st) == n and all(u and l for u, l, *_ in st) and abs(st[0][3] - c[1]) < 4 and abs(st[0][2] - c[0]) < 12, f"folded cards are not in place, face up and faded: {st}"); need(ev("document.querySelector('.made').classList.contains('past')"), "the hand reading is not dimmed after folding"); shot("folded")
        q = box(".card.laid"); g.mouse.move(q[0], q[1]); g.wait_for_timeout(300); need(all(l for _, l, *_ in ev(now)), "hovering changes the folded cards"); g.mouse.move(3, p.h / 2)
        while p.sim.t.hand: p.sim.act("fold"); p.push(); g.wait_for_timeout(40)
        g.wait_for_timeout(2400); need(ev("getComputedStyle(document.querySelector('.bar')).visibility") == "hidden" and g.is_visible(".pills .rabbit") and g.is_visible(".pills .show"), "Rabbit hunt and Show cards do not take the place of the buttons"); shot("everyone-folded")
        # one card of your choice: a tap marks it and shows nothing yet, and the button must not take the second half of a double tap
        text = lambda q: ev(f"document.querySelector('{q}').textContent"); count = len(p.sent); q = box(".card.mine"); g.mouse.click(q[0] - q[2] * .3, q[1]); g.click(".pills .show"); g.wait_for_timeout(450)
        need(len(p.sent) == count and text(".show span") == "Show this card", "a tap on your card does not mark it, or shows it at once: " + text(".show span")); shot("show-one")
        g.click(".pills .show"); g.wait_for_timeout(250); need(len(p.sent) == count + 1 and p.sent[-1].get("type") == "show" and len(p.sent[-1].get("cards", [])) == 1, f"not one card was shown: {p.sent[count:]}"); need("Everybody sees that card" in text(".msg"), "nothing says that it was shown")
        g.click(".pills .rabbit"); g.wait_for_timeout(6000 if game == "crayfish" else 1000)  # there the dice come after the cards
        need(ev("document.querySelector('.made').textContent.startsWith('" + (("Left: " if game in SQUARE else "Top: ") if isinstance(game, Two) else "You would have had: ") + "')||document.querySelector('.made').textContent.endsWith(', both')"), "the rabbit hunt does not say what you would have had within a second")
        state = p.sim.view(); need(len(state["rabbit"]["cards"]) == (BOARD[game] - len(state["hand"]["board"])) * len(state["hand"].get("boards", [0])), "the server gave no rabbit cards"); need(game != "crayfish" or len(state["rabbit"]["dice"]) == 2, "no dice in the rabbit hunt"); bad.extend("after the rabbit hunt: " + x for x in ev(SAME, state)); shot("rabbit")
        p.sim.next(); p.push(); g.wait_for_timeout(3600); bad.extend("next hand: " + x for x in ev(SAME, p.sim.view()))
        fresh()
        if phone: g.click(".a.raise")
        if game in ("nlhe", "auction"):
            g.click(".p:last-child"); need(label() == "All in 2,000", "no all in label: " + label()); g.click(".a.raise"); g.wait_for_timeout(60); need(p.sent[-1].get("amount") == 2000, "one press does not go all in")
            g.wait_for_timeout(1500); bad.extend("all in: " + x for x in ev(SAME, p.sim.view()))
        else: g.click(".p:last-child"); top = p.sim.t.hand.legal()["raise"]["max"]; g.click(".a.raise"); g.wait_for_timeout(60); need(p.sent[-1].get("amount") == top, "Pot does not raise by the pot")
        # early choice: pressed while waiting, sent when the turn comes
        p.sim = Sim(game=game); p.version += 2000; p.sim.version = p.version; p.still(p.sim.view()); g.wait_for_timeout(100)
        need("before" in mode() or p.sim.t._actor().id == p.sim.ids[0], "no buttons to choose early"); shot("before-my-turn")
        early = g.locator(".adv button").nth(2)
        if "before" in mode():
            early.click(); g.wait_for_timeout(900); count = len(p.sent)
            while p.sim.t._actor().id != p.sim.ids[0]: p.sim.passive()
            p.push(); g.wait_for_timeout(4300); need(len(p.sent) == count + 1 and p.sent[-1]["action"] in ("call", "check"), "the early choice was not played")
        # "Call any" is for the bets of this street: when the next card comes it must not check for me
        p.sim = s = Sim(game=game); mine = lambda: s.t._actor().id == s.ids[0]
        while s.t.hand: s.passive()
        s.next()  # now the button is not mine, so others act after me
        while not mine(): s.passive()
        while not s.t.hand.view(None)["board"] or not mine(): s.passive()
        s.passive(); street = s.t.hand.view(None)["street"]  # I have acted, somebody after me has not
        if s.t.hand.view(None)["street"] == street and not mine():
            p.version += 2000; s.version = p.version; p.still(s.view()); g.wait_for_timeout(200); count = len(p.sent)
            if "before" in mode():
                g.locator(".adv button").nth(2).click(); g.wait_for_timeout(200); need(ev("document.querySelector('[data-a=any]').getAttribute('aria-pressed')") == "true", "Call any does not stay on")
                while s.t.hand.view(None)["street"] == street or not mine(): s.passive(); p.push(); g.wait_for_timeout(250)
                g.wait_for_timeout(5500); need(len(p.sent) == count, f"Call any played the next street: {p.sent[count:]}"); need("wait" not in mode() and "before" not in mode(), "no buttons after Call any: " + mode())
            else: bad.append("Call any was not tried: " + mode())
        else: bad.append("Call any was not tried: I am the last to act")
        for key, title in (("v", "Appearance"), ("?", "Keys")):
            g.keyboard.press(key); g.wait_for_timeout(400); q = ev("(()=>{const d=document.querySelector('dialog[open]')||[...document.querySelectorAll('#set-look')].filter(e=>e.offsetParent).map(e=>e.closest('#panel'))[0];if(!d)return null;const r=d.getBoundingClientRect();return[r.left,r.top,r.right,r.bottom]})()")
            need(q and q[0] >= -1 and q[1] >= -1 and q[2] <= p.w + 1 and q[3] <= p.h + 1, f"{title} does not fit the window: {q}"); shot(title.split()[-1].lower()); g.keyboard.press("Escape"); g.wait_for_timeout(250)
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"play {name} {game}", bad


SQUARE = {g for g in ONCE if not game_of(g).dice}  # two boards are left and right


def chips(text): return float(re.sub(r"[^\d.]", "", text) or -1)


def chances(game, hands, board, dead=(), few=None, pots=()):
    """Every ending, or `few` of them, by the server's own hands: the chips each hand gets on average. pots: (amount, places of the hands in it). What nobody has a hand for goes to the Omaha part."""
    from pokerkit import OmahaEightOrBetterLowHand, OmahaHoldemHand, StandardHighHand
    used, parts = {*board, *dead, *(c for h in hands for c in h)}, parts_of(game) or ["omaha"]
    kinds = [APART[game][k] for k in parts] if game in APART else [StandardHighHand if game in ("nlhe", "pineapple", "irish", "auction") else LineHand if game == "tictac" else Line4Hand if game == "tesseract" else {"omaha": LineHand if game == "tictacbacc" else OmahaHoldemHand, "high": OmahaHoldemHand, "low": OmahaEightOrBetterLowHand, "draw": OwnHighHand, "points": PointsHand, "few": FewPointsHand, "bacc": LineBaccHand if game == "tictacbacc" else BaccHand, "blackjack": BlackjackHand}[k] for k in parts]
    left, won, n = [r + s for r in "23456789TJQKA" for s in "cdhs" if r + s not in used], [0] * len(hands), 0
    own = [kinds[parts.index("draw")].from_game("".join(h)) for h in hands] if "draw" in parts else None
    for end in [random.sample(left, BOARD[game] - len(board)) for _ in range(few)] if few else itertools.combinations(left, BOARD[game] - len(board)):
        b = "".join([*board, *end]); values = [own if kind == "draw" else [side(kinds[k], "".join(h), b) for h in hands] for k, kind in enumerate(parts)]
        for amount, who in pots:
            first = 1
            for k in reversed(range(len(parts))):
                best = {i: values[k][i] for i in who if values[k][i]}
                if not best: first += 1; continue
                top = max(best.values()); top = [i for i, x in best.items() if x == top]
                for i in top: won[i] += amount * (1 if k else first) / len(parts) / len(top)
        n += 1
    return [w / n for w in won]


def pots_of(view, part=1):
    """The hand's pots for chances(): seats become places among the hands still in."""
    seats = sorted(p["seat"] for p in view["hand"]["players"] if not p["folded"])
    return [(p["amount"] * part, [seats.index(s) for s in p["seats"]]) for p in view["hand"]["pots"]]


def side(kind, hole, board):
    try: return kind.from_game(hole, board)
    except ValueError: return None  # bust


def refused(log):
    """Cards that were drawn face up: everybody knows they cannot come."""
    out, card = [], None
    for e in log:
        if e["type"] == "draw_open": card = e["card"]["card"]
        elif e["type"] == "draw_keep": out.append(card)
        elif e["type"] == "reshuffle": out = []
    return out


def runs(a):
    """All in on the flop with everything face up: win chances, the question, two boards street by street, the results."""
    name, out, game = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        s = Sim(3, game, stacks=[2000, 2000, 1000] if game in ("nlhe", "pineapple") else [120, 120, 120], run_twice="ask")
        while s.t.hand.view(None)["street"] == "preflop": s.passive()
        early = []
        while s.t.hand.waiting != "runs":
            before, legal = s.view(), s.t.hand.legal(); k = legal["raise"]
            if legal.get("draw") or legal.get("draw_keep"): early.append(before)
            if legal.get("draw"): s.act("draw", cards=[6 if game_of(game).cut else 0], open=True)
            elif legal.get("draw_keep"): s.act("draw_keep", keep=len(early) % 4 == 0)
            else: s.act(k["kind"], amount=k["max"]) if k else s.passive()
        percent = "[...document.querySelectorAll('#table .seat:not(.empty)')].sort((a,b)=>a.dataset.slot-b.dataset.slot).map(e=>e.querySelector('.st').textContent)"
        text = "document.querySelector('.msg').textContent"
        hands = lambda v: [[c["card"] for c in x["cards"]] for x in sorted(v["hand"]["players"], key=lambda x: x["seat"])]
        def right(want, near, when):
            got = ev(percent)
            need(all("EV" in x and abs(chips(x) - w) < near for x, w in zip(got, want)), f"{when}: {got}, should be {[round(w, 1) for w in want]}")
        def match(v, when):  # the plates show chances, not stacks, until the pot is paid
            bad.extend(f"{when}: {x}" for x in ev(SAME, v) + ev(MEASURE, v) if (v["hand"]["done"] or "stack" not in x) and not re.search("over notice", x))  # out of chips: the notice may lie over the top seat
        for v in early: p.still(v); g.wait_for_timeout(120); need("EV" not in "".join(ev(percent)), "an EV before the draw is over")
        v = s.view(); gone = refused(v["hand"]["log"]); want = chances(game, hands(v), [c["card"] for c in v["hand"]["board"]], gone, pots=pots_of(v))
        if early: need(len(gone) > 0, "nobody refused an open card")
        p.still(before); p.sim = s; p.catch_up(); s.t.deadline = s.now + 10; p.push(); g.wait_for_timeout(4500); v = s.view()
        right(want, 1.01, "question"); match(v, "question")
        need(g.is_visible(".once") and g.is_visible(".twice") and not g.is_visible(".a.fold"), "the question has no buttons")
        need(re.match(r"Run it twice\? \d" + (r" \d from \S+, .+ to \S+$" if game == "pass49" else "$"), ev(text)), "no countdown: " + ev(text)); g.screenshot(path=f"{out}/{name}-{game}-ask.png")
        g.keyboard.press("2"); g.wait_for_timeout(150)
        need(p.sent and p.sent[-1].get("type") == "run_twice" and p.sent[-1].get("yes") is True and p.sent[-1].get("turn_id"), f"key 2 does not say yes: {p.sent[-1:]}")
        need(not g.is_visible(".twice") and ev(text).startswith("Waiting: run it twice?"), "the answer does not put the question away")
        for i in s.ids[1:]: s.t.command(i, {"type": "run_twice", "yes": True}, s.now)
        card = 0
        while s.t.hand:
            if card: p.catch_up(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
            if not s.t.hand: break
            card += 1; v = s.view(); one, two = ([c["card"] for c in x] for x in v["hand"]["boards"])
            want = [a + b for a, b in zip(chances(game, hands(v), one, [*gone, *two[3:]], pots=pots_of(v, .5)), chances(game, hands(v), two, [*gone, *one[3:]], pots=pots_of(v, .5)))] if len(two) < 5 else None
            p.push(); g.wait_for_timeout(1900); match(s.view(), f"card {card}")
            if want: right(want, 1.01, f"card {card}")
        n = 1 if game == "pass49" else 3  # there it is asked after the last pass
        need(card == n, f"{card} cards came before the result instead of {n}"); g.screenshot(path=f"{out}/{name}-{game}-two-boards.png")
        p.push(); parts, heard = parts_of(game), []
        if not parts:
            g.wait_for_timeout(2300); need(ev(text).startswith("First: "), "first result: " + ev(text)); g.screenshot(path=f"{out}/{name}-{game}-first.png")
            g.wait_for_function(f"()=>{text}.startsWith('Second: ')", timeout=5000); g.wait_for_timeout(1200); need(ev(text).startswith("Second: "), "the second result goes too soon: " + ev(text)); g.screenshot(path=f"{out}/{name}-{game}-second.png"); g.wait_for_timeout(3000)
        else:  # Omaha and the side hand on each board, the five you hold once. One line if somebody wins it all
            wins = s.view()["hand"]["wins"]
            for _ in range(260 if len(parts) > 3 else 155 if len(parts) > 2 else 130):
                t = ev("document.querySelector('.msg.on')?.textContent||''"); t in heard or heard.append(t); g.wait_for_timeout(100)
            for k, run in [(k, n) for n in (1, 2) for k in parts if not alone(game, k)] + [(k, 0) for k in parts if alone(game, k)]:
                q = {}; [q.__setitem__(w["seat"], q.get(w["seat"], 0) + w["amount"]) for w in wins if w["half"] == k and run in (0, w.get("run"))]
                head = titled(game, k) + {0: "", 1: ", first", 2: ", second"}[run] + ": "; said = [t for t in heard if t.startswith((head, head[:-2] + " "))]
                need(len(said) == 1 and (said[0].endswith(("all bust", "nobody has one")) if not q else f"{sum(q.values()):,}" in said[0] if len(q) == 1 else True), f"{head}{said}, the server says {q}")
            need(any(re.match(r"\w.* (wins?|scoops?)( [\d½¼¾]+ of \d)?: [\d,.]+$", t) for t in heard), f"no last line: {heard[-2:]}")
            g.screenshot(path=f"{out}/{name}-{game}-second.png"); g.wait_for_timeout(1500)
        match(s.view(), "paid"); need("EV" not in "".join(ev(percent)), "an EV is left on a plate")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"run it twice {name} {game}", bad


def cut_off(g, picture):
    """How many open board cards have ink in the strip along their top edge. From a picture: Chrome's own measures were right when it drew the numbers too large, and a second picture was right too."""
    at = g.evaluate("[...document.querySelectorAll('.stage>.card.up:not(.mine,.out)')].map(e=>{const r=e.getBoundingClientRect();return[r.x+r.width*.12,r.y+r.height*.02,r.width*.5,r.height*.04]})")
    return g.evaluate("""async([src,L])=>{const i=await createImageBitmap(new Blob([Uint8Array.from(atob(src),x=>x.charCodeAt(0))])),k=i.width/innerWidth,c=document.createElement('canvas');c.width=i.width;c.height=i.height;const x=c.getContext('2d');x.drawImage(i,0,0);
      return L.filter(([a,b,w,h])=>{const d=x.getImageData(Math.ceil(a*k),Math.ceil(b*k),Math.floor(w*k),Math.max(1,Math.floor(h*k))).data;let n=0;for(let j=0;j<d.length;j+=4){const o=j-j%(4*Math.floor(w*k));n+=Math.abs(d[j]-d[o])+Math.abs(d[j+1]-d[o+1])+Math.abs(d[j+2]-d[o+2])>150}/* against the start of its own row: the gold edge of a lit card is no ink */;return n>2}).length}""", [base64.b64encode(Path(picture).read_bytes()).decode(), at])


def boards(a):
    """Two boards: big bets of every seat round two boards, then a showdown that is read board by board and part by part."""
    name, out, game = a
    bad, said = [], "document.querySelector('.msg.on')?.textContent||''"
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        def check(when, v): g.screenshot(path=f"{out}/{name}-{game}-{when}.png"); bad.extend(f"{when}: {x}" for x in ev(MEASURE, v) + ev(SAME, v) if "stack" not in x and not ("bets" not in when and " over chips" in x))  # chips on their way to who won
        s = p.sim = Sim(6, game)
        for street in ("corners", "edges", "centre") if game_of(game[:]).board == game_of("tictac").board else ("flop", "turn", "river"):
            while s.t.hand.view(None)["street"] != street: s.passive()
            s.act("bet", amount=s.t.hand.legal()["raise"]["min"]); s.passive(); s.act("raise", amount=s.t.hand.legal()["raise"]["min" if game in ("nlhe", "pineapple", "auction") or game in OWN and game[0] == "h" else "max"])
            while s.t._actor().id != s.ids[0]: s.passive()
            p.still(s.view()); g.wait_for_timeout(500); check(f"bets-{street}", s.view())
            if (cut := cut_off(g, f"{out}/{name}-{game}-bets-{street}.png")): bad.append(f"bets-{street}: the numbers of {cut} board cards are cut off at the top")
        bad += ["page error: " + e for e in p.errs]; p.b.close(); p = Browser(pw, name); g, ev = p.g, p.g.evaluate  # another table, another clock
        s = p.sim = Sim(3, game, stacks=[2000] * 3)
        while s.t.hand and not s.t.hand.done: before = s.view(); s.passive()
        p.still(before); g.wait_for_timeout(300); s.now += 1
        ev("()=>{const L=window.saidAt=[],m=document.querySelector('.msg'),f=()=>{const t=m.matches('.on')?m.textContent:'';if(!L.length||L.at(-1)[0]!=t)L.push([t,performance.now()])};f();new MutationObserver(f).observe(m,{childList:true,subtree:true,characterData:true,attributes:true})}")
        p.push()
        names = {"high": "High", "low": "Low", "omaha": "Omaha", "holdem": "Hold'em", "draw": "Draw", "bacc": "Bacc", "blackjack": "Blackjack"}
        kinds = parts_of(game)
        own = {k: x for k, x in {"draw": "Draw", "points": titled(game, "points"), "few": "Low", "bacc": "Bacc", "blackjack": "Blackjack"}.items() if alone(game, k)}  # needs no board: said once, last
        want = [f"{names[x]}{side}" for side in ((", left", ", right") if game in SQUARE else (", top", ", bottom")) for x in kinds if x not in own] + [own[x] for x in kinds if x in own] if kinds else ["Left", "Right"] if game in SQUARE else ["Top", "Bottom"]
        heard, quiet = [], time.monotonic() + 9
        while time.monotonic() < quiet:
            if (text := ev(said)) and text not in heard and ": " in text:
                heard.append(text); quiet = time.monotonic() + 4; g.wait_for_timeout(700); g.screenshot(path=f"{out}/{name}-{game}-told-{len(heard)}.png"); bad += [f"{text}: {x}" for x in ev(OVER_ROW) if x != "nothing in the middle" or "bust" not in text and len(heard) <= len(want)]
            g.wait_for_timeout(50)
        times = ev("window.saidAt")  # by the clock of the page: a slow machine reads a line here when it is nearly over
        for (text, at), (_, end) in zip(times, times[1:]): need(text not in heard or end - at > 700, f"{text}: gone after {(end - at) / 1000:.1f} s")
        need(len(heard) == len(want) + 1 and all(map(str.startswith, heard, want)) and re.match(r"\w.* (wins?|scoops?)( [\d½¼¾]+ of \d)?: [\d,.]+$", heard[-1]), f"told {heard}")
        g.wait_for_timeout(700); check("paid", s.view())
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"two boards {name} {game}", bad


def dice(a):
    """Crayfish: everybody all in on the flop, then each die: the chances before it over every throw, what is out after it, a 6, and the same number again. One of the sizes without motion."""
    from poker import engine
    name, out, game = a; bad, real = [], engine._new_dice
    def need(ok, what): ok or bad.append(what)
    def fair(hand):  # what every seat still in gets on average, by the engine itself
        state, left, got = hand.dump(), len(hand.dice) - hand.thrown, {}
        for throw in itertools.product(range(1, 7), repeat=left):
            d = json.loads(json.dumps(state)); [x.update(n=n) for x, n in zip(d["dice"][hand.thrown:], throw)]; end = engine.Hand.load(d)
            while end.waiting: end.deal_next()
            for w in end.wins: got[w["seat"]] = got.get(w["seat"], 0) + w["amount"] / 6 ** left
        return got
    with sync_playwright() as pw:
        for numbers in ((3, 5), (2, 2), (6, 1)):
            p = Browser(pw, name); g, ev = p.g, p.g.evaluate; tag = f"{name}-dice-{game}-{''.join(map(str, numbers))}"
            if name == "portrait": g.emulate_media(reduced_motion="reduce"); g.reload(); g.wait_for_function("()=>!document.querySelector('#room').hidden"); g.wait_for_timeout(500)
            engine._new_dice = lambda n: [{**d, "n": x} for d, x in zip(real(n), numbers)]
            s = p.sim = Sim(6, game, stacks=[300, 300, 200, 2000, 2000, 2000]); engine._new_dice = real
            for _ in range(3): s.act("fold")
            while s.t.hand.view(None)["street"] == "preflop": s.passive()
            p.still(s.view()); g.wait_for_timeout(400)
            while s.t.hand.waiting != "throw":
                q = s.t.hand.legal()["raise"]; s.act(q["kind"], amount=q["max"]) if q else s.passive()
            p.push(); g.wait_for_timeout(3500)
            for n in (0, 1):
                want, hand = fair(s.t.hand), s.t.hand
                got = ev("Object.fromEntries([...document.querySelectorAll('#table .seat:not(.empty)')].map(e=>[e.dataset.slot,e.querySelector('.st').textContent]))")
                for q in hand.view(None)["players"]:
                    if not q["folded"]: need(abs(chips(got[str(q["seat"])]) - want.get(q["seat"], 0)) < 1.01 and "EV" in got[str(q["seat"])], f"{numbers}, before die {n + 1}: seat {q['seat']} says {got[str(q['seat'])]}, should be {want.get(q['seat'], 0):.1f}")
                need(ev("document.querySelectorAll('.stage>.card.out').length") == len(hand.view(None)["dice"]["out"]) * len(hand.view(None).get("boards", [0])), f"{numbers}: something is out before its die")
                s.now = max(s.now, s.t.deadline); s.t.tick(s.now); p.push(); g.wait_for_timeout(950); g.screenshot(path=f"{out}/{tag}-{n + 1}-lies.png")
                g.wait_for_timeout(1250); g.screenshot(path=f"{out}/{tag}-{n + 1}-out.png")
                if s.t.hand: v = s.view(); bad.extend(f"{numbers}, die {n + 1}: {x}" for x in ev(SAME, v) + ev(MEASURE, v) if "stack" not in x)
            g.wait_for_timeout(9000); v = s.view(); bad.extend(f"{numbers}, end: {x}" for x in ev(SAME, v) + ev(MEASURE, v)); g.screenshot(path=f"{out}/{tag}-end.png")
            bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"dice {name} {game}", bad


FLIPS = "(()=>{const l=[...document.querySelectorAll('dialog[open] .flips label')];return[...l.map(e=>e.textContent),l.find(e=>e.firstChild.checked)?.textContent]})()"  # the amounts to choose from, then the chosen one


def extras(a):
    """A flip, sitting out and running out of chips, against the real table."""
    name, out, what = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        shot = lambda n: g.screenshot(path=f"{out}/{name}-{what}-{n}.png")
        msg = lambda: ev("document.querySelector('.msg.on')?.textContent||''")
        def settled(when): v = s.view(); found = ev(SAME, v) + ev(MEASURE, v); bad.extend(f"{when}: {x}" for x in found); found and shot("BAD")
        s = p.sim = Sim(6)
        if what == "flip":
            p.still(s.view()); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(not p.sent and ev(FLIPS)[1] == "500", f"Shift F alone: {p.sent} {ev(FLIPS)}"); shot("0-choose"); g.keyboard.press("Enter"); g.wait_for_timeout(300); need(p.sent and p.sent[-1].get("type") == "flip_start" and p.sent[-1]["amount"] == 500, f"Shift F: {p.sent[-1:]}"); need(ev("document.querySelector('#toast').textContent") == "Flip for 500. Asked after this hand.", "no word about the flip: " + ev("document.querySelector('#toast').textContent"))
            while s.t.hand: s.act("fold") if not s.t.hand.legal()["check"] else s.passive()
            s.t.tick(s.now); p.push(); g.wait_for_timeout(2600); need(g.is_visible(".join") and g.is_visible(".pass") and not g.is_visible(".a.call"), "the flip does not ask"); s.now += 4; p.push(); g.wait_for_timeout(300)
            need(re.match(r"Flip for 500\? \d+$", msg()), "no countdown: " + msg()); settled("asked"); shot("0-ask")
            g.keyboard.press("1"); g.wait_for_timeout(200); need(p.sent[-1].get("type") == "flip_join" and p.sent[-1]["yes"] is True and not g.is_visible(".join"), "key 1 does not join")
            for i, yes in ((1, True), (2, False), (3, True)): s.t.command(s.ids[i], {"type": "flip_join", "yes": yes}, s.now)
            p.push(); g.wait_for_timeout(200); names = lambda: ev("[...document.querySelectorAll('#table .seat')].sort((a,b)=>a.dataset.slot-b.dataset.slot).map(e=>e.querySelector('.n').textContent)")
            need([i for i, x in enumerate(names()) if x == "In"] == [0, 1, 3], f"who is in: {names()}"); shot("1-in"); where = ev("(()=>{const r=document.querySelector('.dealer').getBoundingClientRect();return[r.x,r.y]})()")
            for i in (4, 5): s.t.command(s.ids[i], {"type": "flip_join", "yes": False}, s.now)
            while not s.t.hand_id or s.view()["hand"].get("kind") != "flip": p.catch_up(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
            p.push(); g.wait_for_timeout(1500); [ev("[...document.querySelectorAll('.st')].some(e=>e.textContent.includes('EV'))") or g.wait_for_timeout(100) for _ in range(40)]; need(ev("document.querySelector('#game').textContent").startswith("Flip for 500"), "the title does not say Flip"); need(ev("[...document.querySelectorAll('.st')].filter(e=>e.textContent.includes('EV')).length") == 3, "no EV in the flip"); shot("2-cards")
            [re.search("win|split", msg().lower()) or g.wait_for_timeout(250) for _ in range(48)]  # nobody hurries a flip: about 11 s in all
            need("win" in msg().lower() or "split" in msg().lower(), "no result: " + msg()); g.wait_for_timeout(8000); need([i for i, x in enumerate(names()) if x == "Not in"] == [2, 4, 5], f"who is not in: {names()}"); settled("won"); shot("3-won")
            need(not g.is_visible(".a.call"), "action buttons during a flip"); now = ev("(()=>{const r=document.querySelector('.dealer').getBoundingClientRect();return[r.x,r.y]})()"); need(max(abs(a - b) for a, b in zip(now, where)) < 1, f"the dealer button moved for a flip: {where} {now}")
            s.next(); p.push(); g.wait_for_timeout(4200); settled("next hand"); need(ev("document.querySelector('.bar').className.includes('none')") is False, "the buttons do not come back after the flip")
            # called off
            p.sent.clear(); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); g.keyboard.press("Enter"); g.wait_for_timeout(100); s.t.command(s.ids[0], {"type": "flip_cancel"}, s.now); p.push(); g.wait_for_timeout(100); need(msg() == "The flip is off", "calling it off says: " + msg())
            g.keyboard.press("p"); g.wait_for_timeout(500); g.screenshot(path=f"{out}/{name}-flip-4-players.png"); flip = g.locator(".quickrow").get_by_role("button", name="Flip"); flip.click(); g.wait_for_timeout(300); g.get_by_text("1,000", exact=True).last.click(); g.get_by_role("button", name="Start", exact=True).click(); g.wait_for_timeout(200); need(p.sent[-1].get("amount") == 1000, "Players does not start a flip"); flip.is_visible() or g.keyboard.press("p"); g.wait_for_timeout(500); flip.click(); g.locator("dialog[open]").get_by_role("button", name="Call it off").click(); g.wait_for_timeout(200); need(p.sent[-1]["type"] == "flip_cancel" and not s.t.flip, "Players does not cancel a flip")
        elif what == "propose":
            # The same as somebody who is not the host: a proposal, which the majority decides. I am seat 0, the host is seat 1.
            said = lambda: msg().replace("\xa0", " ")
            does = lambda i, type, **m: (p.catch_up(), s.t.command(s.ids[i], {"type": type, **m}, s.now), s.t.tick(s.now), p.push(), g.wait_for_timeout(250))
            does(0, "transfer", person=s.ids[1])
            def end(): p.catch_up(); [s.act("fold") for _ in iter(lambda: bool(s.t.hand), False)]; s.t.tick(s.now); p.push(); g.wait_for_timeout(3600)
            p.still(s.view()); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(ev(FLIPS) == ["100", "500", "1,000", "Other", "100"], f"the amounts, and the smallest first: {ev(FLIPS)}"); shot("0-choose")
            g.keyboard.type("1234"); g.wait_for_timeout(100); need(ev(FLIPS)[4] == "Other" and g.input_value("dialog[open] input[type=text]") == "1234", f"typing an amount: {ev(FLIPS)}"); shot("1-own")
            g.fill("dialog[open] input[type=text]", "2001"); g.keyboard.press("Enter"); g.wait_for_timeout(100); t = ev("document.querySelector('dialog[open] .error').textContent"); need("At most 2,000 now" in t and not p.sent, f"too much: {t} {p.sent}"); shot("2-too-much")
            for wrong in ("", "0", "abc", "1.5"): g.fill("dialog[open] input[type=text]", wrong); g.keyboard.press("Enter"); g.wait_for_timeout(60); need(not p.sent, f"{wrong!r} was sent: {p.sent}")
            g.fill("dialog[open] input[type=text]", "1,234"); g.keyboard.press("Enter"); g.wait_for_timeout(300); need(p.sent and p.sent[-1].get("amount") == 1234 and s.t.flip["vote"] and not ev("!!document.querySelector('dialog[open]')"), f"an own amount: {p.sent[-1:]}"); need("Flip for 1,234 proposed. Asked after this hand." in ev("document.querySelector('#toast').textContent"), "no word about it: " + ev("document.querySelector('#toast').textContent")); shot("3-later")
            end(); need(g.is_visible(".unflip") and not g.is_visible(".join") and not g.is_visible(".a.call"), "the one who proposed it cannot take it back"); s.now += 3; p.push(); g.wait_for_timeout(300); need(re.match(r"Your flip for 1,234: 1 of 6, needs 4\. \d+$", said()), "how it stands: " + said()); settled("mine"); shot("4-mine")
            g.keyboard.press("2"); g.wait_for_timeout(300); need(not s.t.flip and "Maya took the flip back" in said() and not g.is_visible(".unflip"), "key 2 does not take it back: " + said()); shot("5-back")
            g.keyboard.press("Shift+F"); g.wait_for_timeout(300); need(not ev("!!document.querySelector('dialog[open]')") and "Flip in 6 hands" in ev("document.querySelector('#toast').textContent"), "no word about the wait: " + ev("document.querySelector('#toast').textContent")); shot("6-wait"); g.wait_for_timeout(3500)
            s.t.flip_hands = 0; s.now += 61; s.t.tick(s.now); p.push(); g.wait_for_timeout(300)
            if not s.t.hand: s.next(); p.push()
            g.wait_for_timeout(3500); g.keyboard.press("Shift+F"); g.wait_for_timeout(400); need(ev(FLIPS)[4] == "100", f"the smallest is not first again: {ev(FLIPS)}"); g.click("dialog[open] .btn:has-text('Cancel')"); g.wait_for_timeout(200)
            # Somebody else's
            does(5, "flip_start", amount=500); need("Bartholomew Longname proposes a flip for 500 after this hand" in said(), "their proposal: " + said()); settled("theirs, later"); shot("7-later"); g.keyboard.press("Shift+F"); g.wait_for_timeout(200); need(not ev("!!document.querySelector('dialog[open]')") and "already on" in ev("document.querySelector('#toast').textContent"), "a second one"); g.wait_for_timeout(3000)
            end(); s.now += 3; p.push(); g.wait_for_timeout(300); need(g.is_visible(".join") and g.is_visible(".pass") and not g.is_visible(".unflip"), "I am not asked"); need(re.match(r"Bartholomew Longname: flip for 500\? 1 of 6, needs 4\. \d+$", said()), "the question: " + said()); settled("asked"); shot("8-ask")
            g.keyboard.press("1"); g.wait_for_timeout(200); does(2, "flip_join", yes=True); need(re.search(r"3 of 6, needs 4", said()), "after two more: " + said()); does(3, "flip_join", yes=True); need(re.search(r"4 of 6, enough", said()), "a majority: " + said()); settled("enough"); shot("9-enough")
            does(3, "flip_join", yes=False); does(4, "flip_join", yes=False); does(1, "flip_join", yes=False); need(not s.t.flip and "No flip: 3 of 6 said yes, 4 needed" in said(), "how it ended: " + said()); settled("no"); shot("a-no")
            need(s.t.flip_hands == 6, "no orbit after a no"); s.t.flip_hands = 0; p.push(); g.keyboard.press("p"); g.wait_for_timeout(500); shot("b-players"); g.locator(".quickrow").get_by_role("button", name="Flip").click(); g.wait_for_timeout(300); g.locator("dialog[open] label", has_text="Other").click(); need(ev("document.activeElement.type") == "text", "a tap on Other does not go to the field"); need(ev("(()=>{const d=document.querySelector('dialog[open]');return d.scrollWidth<=d.clientWidth&&d.scrollHeight<=d.clientHeight+1&&[...d.querySelectorAll('.flips span')].every(e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().height>=40)})()"), "the amounts do not fit"); shot("c-dialog"); g.keyboard.press("Escape")
        elif what == "talk":
            # Words and emotes at the seats: on the sender's own plate or on empty felt, never on anything that has to be read.
            OVER = """()=>{const T=[...document.querySelectorAll(".ptable .stage>.at:not(.seat,.msg,.chips,.off),.ptable .msg.on>span,.ptable .chips>*,.ptable .seat:not(.empty)>*:not(.ring),.ptable .bar,.ptable .pills,.ptable .choose,.ptable .made")].map(e=>[e,e.getBoundingClientRect()]).filter(([,r])=>r.width&&r.height);
              const plates=[...document.querySelectorAll('.ptable .seat:not(.empty) .plate')].map(e=>e.getBoundingClientRect()),E=[];
              for(const b of document.querySelectorAll('.talk button')){const r=b.getBoundingClientRect(),own=plates.find(p=>Math.abs(p.left-r.left)<1&&r.top>p.top-1&&r.top<p.bottom);
                if(!own){E.push('not on a plate');continue}if(r.left<own.left-1||r.right>own.right+1||r.right>innerWidth+1||r.left<-1)E.push('wider than the plate');
                for(const c of document.querySelectorAll('.ptable .card')){const t=c.getBoundingClientRect();if(+getComputedStyle(c).zIndex>20&&t.left<r.right-1&&t.right>r.left+1&&t.top<r.bottom-1&&t.bottom>r.top+1)E.push('over a card on the plate')}
                if(r.bottom>own.bottom+1)for(const[e,t]of T)if(t.left<r.right-1&&t.right>r.left+1&&t.top<r.bottom-1&&t.bottom>own.bottom+1)E.push('over '+e.className)}return E}"""
            BIG = "I had the nuts the whole way and you still called me down with that <b>garbage</b>, unbelievable, never again I promise you " * 2
            t0 = {}
            def say(i, text): p.catch_up(); s.now = max(s.now, t0.get(i, 0) + .01); t0[i] = s.now; s.t.command(s.ids[i], {"type": "chat", "text": text[:200]}, s.now)
            for game in ("nlhe", "plo6", "drawmaha"):
                s = p.sim = Sim(6, game=game, now=1_000_000.0 + 1000 * len(t0) + 5000 * ("nlhe", "plo6", "drawmaha").index(game)); s.version = getattr(p, "version", 0) + 9000; p.version = s.version
                for stage in ("bets", "result"):
                    if stage == "result":
                        while s.t.hand: s.act("draw", cards=[]) if s.t.hand.legal().get("draw") else s.passive()
                    p.still(s.view()); g.wait_for_timeout(900)
                    for i in range(6): say(i, BIG if i % 2 == 0 else "nice hand")
                    p.push(); g.wait_for_timeout(350); n = ev("document.querySelectorAll('.talk button').length"); need(n == 6, f"{game} {stage}: {n} of 6 lines at the seats"); over = ev(OVER); need(not over, f"{game} {stage}: {sorted(set(over))}"); shot(f"{game}-{stage}")
                    need(not ev("document.querySelector('.talk b')"), "text from others became HTML"); need(ev("[...document.querySelectorAll('.talk span')].every(e=>e.getBoundingClientRect().bottom<=e.parentNode.getBoundingClientRect().bottom+1)"), f"{game} {stage}: text runs out of its place")
                    g.wait_for_timeout(8200); need(ev("document.querySelectorAll('.talk button').length") == 0, "the words stay")
            g.keyboard.press("t"); g.wait_for_timeout(200); g.keyboard.press("Escape"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
            unread = lambda: not ev("document.querySelector('#nav-chat i').hidden")
            need(not unread(), "still unread after opening the chat"); say(3, "🔥"); p.push(); g.wait_for_timeout(300); need(ev("document.querySelector('.talk .emote')?.textContent") == "🔥" and not unread(), "an emote is not shown large, or counts as unread"); over = ev(OVER); need(not over, f"emote: {over}"); shot("emote")
            g.wait_for_timeout(2000); need(not ev("document.querySelector('.talk .emote')"), "the emote stays"); say(3, "gg"); p.push(); g.wait_for_timeout(200); need(unread(), "a line is not counted as unread")
            p.sent.clear(); g.keyboard.press("q"); g.wait_for_timeout(200); shot("bar"); r = ev("(()=>{const r=document.querySelector('.talkbar').getBoundingClientRect(),b=[...document.querySelectorAll('.talkbar button')].map(e=>e.getBoundingClientRect());return[r.left,r.right,Math.min(...b.map(x=>x.width)),Math.min(...b.map(x=>x.height))]})()")
            need(r[0] >= 0 and r[1] <= p.w and r[2] >= 34 and r[3] >= 40, f"the bar: {r}"); need(not unread(), "unread with the last lines on screen"); g.keyboard.press("3"); g.wait_for_timeout(300)
            need([m["emote"] for m in p.sent if m["type"] == "emote"] == ["tilt"] and not g.is_visible(".talkbar"), f"key 3 in the bar: {p.sent}"); need(ev("document.querySelector('.mood span')?.textContent") == "Maya: Tilted", "your own emote is not at your seat")
            p.setting(part="You"); g.get_by_label("Messages and emotes at the seats").uncheck(); g.wait_for_timeout(200); say(2, "hello"); p.push(); g.wait_for_timeout(300); need(not ev("document.querySelector('.talk button')"), "switched off, and still at the seats")
        elif what == "broke":
            # Losing all your chips, or somebody else losing theirs and asking for more: no notice says so before the table does, and nothing moves meanwhile.
            for loser, key in ((0, ".pills .buy:not([hidden])"), (1, "[id^=n-b]")):
                while True:
                    s = p.sim = Sim(3, stacks=[200 if i == loser else 2000 for i in range(3)], now=1_000_000.0 + 1000 * loser)  # never behind the page's clock, or it hurries
                    while s.t.hand and s.t._actor():
                        before = s.view(); legal = s.t.hand.legal(); mine = s.t._actor().id == s.ids[loser]
                        s.act("raise", amount=legal["raise"]["max"]) if mine and legal["raise"] else s.passive()
                    if not s.t.person(digest(str(loser))).stack: break
                if loser: s.t.command(s.ids[1], {"type": "rebuy", "amount": 2000}, s.now)
                s.t.request(digest("late"), parse(SeatRequest, {"name": "Zoe", "stack": 2000}), None, s.now)
                p.version = getattr(p, "version", 0) + 5000; before["version"] += p.version; s.version += p.version
                p.still(before); g.wait_for_timeout(1000)  # just after a page is back in front, sync.js replays nothing
                ev("""key=>{window.seen=[];clearInterval(window.seer);window.seer=setInterval(()=>seen.push([!!document.querySelector(key),!!document.querySelector('[id^=n-r]'),
                  document.querySelector('.msg.on')?.textContent||'',Math.round(document.querySelector('#table').getBoundingClientRect().height),document.querySelector('#nav-ledger i').hidden]),30)}""", key)
                p.give(s.view()); g.wait_for_timeout(600); shot(f"{loser}-during"); g.wait_for_timeout(13000); seen = ev("(clearInterval(seer),seen)")
                first = next((i for i, x in enumerate(seen) if x[0]), None); who = "you" if not loser else "another"
                if first is None: need(False, f"{who} out of chips: no notice at all"); continue
                need(first > 0 and any(re.search("win|split", x[2].lower()) for x in seen[:first + (not loser)])  # your own choice comes with the words, see check_rebuy.py
                    , f"{who} out of chips: the notice comes at {first * 30} ms, before the result ({seen[first][2]!r})")
                need(len({x[3] for x in seen[:first]}) == 1, f"{who} out of chips: the table changes size while it tells the result: {sorted({x[3] for x in seen[:first]})}")
                need(next(i for i, x in enumerate(seen) if x[1]) < 15, "the seat request waits for the result"); need(all(x[4] for x in seen[:first]), "the dot on Ledger gives it away"); shot(f"{loser}-after")
                if loser: continue
                # The choice is in the row below the table, with the time in the words, and not in a notice as well.
                pills = lambda: ev("[...document.querySelectorAll('.pills button')].filter(e=>e.offsetWidth).map(e=>e.querySelector('span')?.textContent||e.firstChild.textContent)")
                need(pills()[:2] == ["Rebuy 2,000", "Other amount"] and pills()[-1] == "Sit out", f"out of chips: {pills()}"); need(not ev("!!document.querySelector('#n-broke')"), "out of chips: a notice too")
                need(ev("[...document.querySelectorAll('.pills button')].filter(e=>e.offsetWidth).every(e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1})"), "the rebuy buttons do not fit")
                words = {w for w in (x[2] for x in seen) if "out of chips" in w}; need(words and all(re.search(r"chips\. [1-9]\d*$", w) for w in words), f"out of chips, the words: {sorted(words)}")
                v = s.view(); v["next_hand_at"] = None; p.version += 1; v["version"] = s.version = p.version; p.give(v); g.wait_for_timeout(700); need(not re.search(r"chips\. ?0?$", msg()), "without a countdown: " + msg())
                g.keyboard.press("2"); g.wait_for_timeout(300); need(ev("!!document.querySelector('dialog[open]')"), "Other amount opens nothing"); shot("0-other"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
                g.click(".pills .buy"); g.wait_for_timeout(300); need(p.sent[-1]["type"] == "rebuy" and p.sent[-1]["amount"] == 2000, f"Rebuy sends {p.sent[-1]}")
        else:
            while s.t._actor().id != s.ids[0]: s.passive()
            p.still(s.view()); g.wait_for_timeout(400); need(not g.is_visible(".sit"), "Sit out covers the buttons in a live hand")
            g.keyboard.press("Shift+O"); g.wait_for_timeout(200); need(p.sent[-1]["type"] == "sit_out" and msg() == "You sit out from the next hand" and g.is_visible(".a.call"), "sitting out in a live hand: " + msg())
            g.keyboard.press("Shift+O"); g.wait_for_timeout(200); need(p.sent[-1]["type"] == "sit_in" and msg() == "You stay in", "staying in: " + msg())
            g.click(".a.fold") if not s.t.hand.legal()["check"] else s.act("fold"); g.wait_for_timeout(700); need(g.is_visible(".sit"), "no Sit out after folding"); shot("0-folded"); g.click(".sit"); g.wait_for_timeout(200)
            while s.t.hand: s.act("fold") if not s.t.hand.legal()["check"] else s.passive()
            p.push(); g.wait_for_timeout(3500); s.next(); p.push(); g.wait_for_timeout(4000); settled("away"); shot("1-away")
            pills = ev("[...document.querySelectorAll('.pills button')].filter(e=>e.offsetWidth).map(e=>e.querySelector('span')?.textContent||e.textContent)"); need(pills == ["I'm back"] and not g.is_visible(".a.call"), f"while away: {pills}")
            g.click(".sit"); g.wait_for_timeout(200); need(p.sent[-1]["type"] == "sit_in" and msg() == "You are in from the next hand", "coming back: " + msg()); settled("back")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"{what} {name}", bad


def notices(a):
    """Somebody asks for a seat and you wait for chips while a hand is played: no word of it lies on a seat, a card, a bet, the pot or the top bar, and the table does not move."""
    name, out, panel = a
    bad = set()
    with sync_playwright() as pw:
        p = Browser(pw, name, panel=panel); g, ev, n = p.g, p.g.evaluate, 0
        size = "JSON.stringify(document.querySelector('.felt').getBoundingClientRect())"
        for game in ("nlhe", "plo6", Two("plo6"), "tictac", "tesseract", "drawmaha", Two("drawmabacc")):
            for stage in ("preflop", "open card", "end"):
                if stage == "open card" and "draw" not in game: continue
                for top in (2, 3, 4) if stage == "open card" else (0,):
                    s = p.sim = Sim(6, game=game, now=1_000_000.0 + 1000 * n); n += 1; h = s.t.hand; drew = False
                    s.t.command(s.ids[0], {"type": "rebuy", "amount": 40}, s.now) if s.t.host != s.ids[0] or stage != "end" else None
                    while s.t.hand and stage != "preflop":
                        if h.legal().get("draw"):
                            seat = [x.seat for x in s.t.people.values() if x.id == s.t._actor().id][0]
                            if stage == "open card" and (seat - s.t.people[s.ids[0]].seat) % 6 == top: s.act("draw", cards=[6 if game_of(game).cut else 0], open=True); drew = True; break
                            s.act("draw", cards=[])
                        else: s.passive()
                    if stage == "open card" and not drew: bad.add(f"{game}: no open card at seat {top}"); continue
                    p.version = getattr(p, "version", 0) + 1000; v = s.view(); v["version"] = p.version; p.still(v); g.wait_for_timeout(350); had = ev(size)
                    for who, note in ((NAMES[1], None), ("Zoe", None), ("Bartholomew the 2nd!", "It is me, from the other phone, the one with the broken screen")):
                        s.t.requests.clear() if hasattr(s.t.requests, "clear") else None
                        s.t.request(digest(f"r{who}{n}"), parse(SeatRequest, {"name": who, "stack": 2000, **({"note": note} if note else {})}), None, s.now)
                        v = s.view(); p.version += 1; v["version"] = p.version; p.still(v); g.wait_for_timeout(120)
                        found = {x for x in ev(MEASURE, v) if re.search("notice|your rebuy", x)} | ({"the table moves for a notice"} if ev(size) != had else set()) | (set() if ev("!!document.querySelector('.notice')?.checkVisibility()") else {"no notice"})
                        found |= set(ev("[...document.querySelectorAll('.notice .btn')].filter(e=>e.offsetWidth&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)).map(e=>'text cut off: '+e.textContent)"))
                        bad |= {f"{game} {stage}{' ' + str(top) * bool(top)}: {x}" for x in found}
                        if found or who == NAMES[1] or note: g.screenshot(path=f"{out}/{name}{'-panel' * panel}-notices-{game}{'-two' * isinstance(game, Two)}-{stage.replace(' ', '')}{top or ''}-{who[:3]}{'-BAD' * bool(found)}.png")
        bad |= {"page error: " + e for e in p.errs}; p.b.close()
    return f"notices {name}{' with the panel' if panel else ''}", sorted(bad)


PARTS = {"drawmaha": ["omaha", "draw"], "drawmaha49": ["omaha", "points"], "omahabac": ["omaha", "bacc"], "omahajack": ["omaha", "blackjack"], "drawmabacc": ["omaha", "draw", "bacc"], "auctionbacc": ["omaha", "draw", "bacc"], "drawmajack": ["omaha", "draw", "blackjack"], "tictacbacc": ["omaha", "draw", "bacc"], "pass49": ["omaha", "points", "few"], "plo8": ["high", "low"], "bigo": ["high", "low"]}
APART = {g: dict(zip(halves(kinds), kinds)) for g in SPLITS for kinds in [[hand_type(k) for k in GAMES[g]["hands"]]]}  # split in two hands
PARTS |= {game: list(kinds) for game, kinds in APART.items()}
parts_of = lambda game: PARTS.get(game) or (list(game_of(game[:]).recipe.halves) if game in OWN and len(game_of(game[:]).recipe.parts) > 1 else [])
alone = lambda game, part: part in ("draw", "points", "few")  # the board does not matter: said once
APART |= {g: dict(zip(game_of(g).recipe.halves, map(hand_type, GAMES[g]["hands"] if g in GAMES else game_of(g).rules["hands"]))) for g in OWN if len(game_of(g).recipe.parts) > 1}
titled = lambda game, part: {"holdem": "Hold'em", "few": "Low", **({"points": "High"} if game == "pass49" else {})}.get(part, part.capitalize())  # what the page calls it
KIND = {"High card": "high", "One pair": "pair of", "Two pair": " and ", "Three of a kind": "three ", "Straight": "straight", "Flush": "flush", "Full house": "full of", "Four of a kind": "four ", "Straight flush": "flush"}


def told_all(g):
    """Until the end of the hand has been told: only then the winners' plates are lit."""
    g.wait_for_timeout(700); g.wait_for_function("()=>document.querySelector('#table .seat.win')", timeout=30000); g.wait_for_timeout(1200)


def certain(mine, board):
    """Tic Tac Tomaha: the kind of hand you have whatever still comes. mine: "KhJs9c7h", board: in dealing order."""
    if len(board) == 16: return Line4Hand.from_game(mine, "".join(board)).entry.label.value
    if len(board) > 8: return LineHand.from_game(mine, "".join(board)).entry.label.value
    if len(board) == 8:
        left = [x + y for x in "23456789TJQKA" for y in "cdhs" if x + y not in mine and x + y not in board]
        return min(LineHand.from_game(mine, "".join([*board, c])) for c in left).entry.label.value
    ranks, best = mine[::2], (0, "High card")
    for a, b in itertools.combinations(ranks, 2):
        for i, j in itertools.combinations(range(4), 2):  # any two corners are in one line
            x = [a, b, board[i][0], board[j][0]]; n = sorted(x.count(y) for y in set(x))[::-1]
            best = max(best, {4: (7, "Four of a kind"), 3: (3, "Three of a kind"), 2: (2, "Two pair") if n[1:] == [2] else (1, "One pair"), 1: (0, "High card")}[n[0]])
    return best[1]


def split(a):
    """The split pot games: what the page says you hold and who won each part, against the server's own hands."""
    name, out, game = a
    bad, parts = [], PARTS[game]
    pre = {k: titled(game, k) + ": " for k in parts}
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(game=game)
        codes = lambda L: "".join(c["card"] for c in L)
        def made(v, when):
            h = v["hand"]; mine = next((codes(q["cards"]) for q in h["players"] if q["seat"] == 0 and not q["folded"]), "")
            if len(h["board"]) < 3 or not mine: return
            said = ev("document.querySelector('.made').textContent"); ok = said.startswith(pre[parts[0]])
            if game == "tictacbacc" and len(h["board"]) < 9:
                want = certain(mine, [c["card"] for c in h["board"]]); return KIND[want] in said.split("Draw: ")[0].lower() or bad.append(f"{when}: sure of {want}, but {said!r}")
            if "draw" in parts: ok = ok and KIND[str(APART.get(game, {}).get("draw", OwnHighHand).from_game(mine).entry.label.value)] in said.split("Draw: ")[-1].split("Bacc: ")[0].lower()
            if "points" in parts: n = sum(max(0, "KA23456789T".find(c)) for c in mine[::2]); ok = ok and said.endswith(f". {n} point{'s' * (n != 1)}")
            if "holdem" in parts: ok = ok and KIND[str(HoldemTwoHand.from_game(mine, codes(h["board"])).entry.label.value)] in said.split("Hold'em: ")[-1].split(". ")[0].lower()
            if side := {**{"bacc": LineBaccHand if game == "tictacbacc" else BaccHand, "blackjack": BlackjackHand}, **{k: x for k, x in APART.get(game, {}).items() if k in ("bacc", "blackjack")}}.get(parts[-1]):
                try: want = side.from_game(mine, codes(h["board"])).value
                except ValueError: want = "bust"
                ok = ok and said.endswith(f". {pre[parts[-1]]}{want}")
            else: want = ""
            ok or bad.append(f"{when}: holds {said!r}, last part {want}")
        for n in range(12):
            while s.t.hand:
                while s.t.hand and (d := s.t.hand.legal().get("draw")): s.act("draw", cards=[d.get("from", 0) + i for i in range(n % 4)])
                if s.t.hand: k = s.t.hand.legal()["raise"]; s.act("bet", amount=k["min"]) if n % 3 == 1 and k and k["kind"] == "bet" else s.passive()
                if s.t.hand:
                    v = s.view(); p.still(v, 40); made(v, "playing")
                    if n < 6 and any(q["drew"] for q in v["hand"]["players"]):  # how many each drew, on a page that saw none of it
                        found = ev(SAME, v) + ev(MEASURE, v); bad.extend(f"after the draw: {x}" for x in found)
                        if found or n == 1: g.screenshot(path=f"{out}/{name}-{game}-drew.png")
            v = s.view(); p.still(v); found = ev(SAME, v) + ev(MEASURE, v); bad.extend(f"over: {x}" for x in found); made(v, "over")
            if found or n < 2: g.screenshot(path=f"{out}/{name}-{game}-{n}.png")
            if n == 1:  # once with everything moving: each half is said, with what it paid
                s.next(); p.push(); g.wait_for_timeout(5000)
                while s.t.hand:
                    s.act("draw", cards=[]) if s.t.hand.legal().get("draw") else s.passive()
                    if s.t.hand: p.push(); g.wait_for_timeout(400)
                p.push(); heard = []
                for _ in range(130):
                    t = ev("document.querySelector('.msg.on')?.textContent||''"); t not in heard and heard.append(t); g.wait_for_timeout(100)
                    for k in parts:
                        if t.startswith(pre[k]) and len(heard) and heard[-1] == t:
                            bad.extend(f"told {k}: {x}" for x in ev(MEASURE, s.view()) if "pot" in x.split() and "board" in x and f"told {k}: {x}" not in bad); g.screenshot(path=f"{out}/{name}-{game}-said-{k}.png")
                w = s.view()["hand"]["wins"]
                ok = all(any(t.startswith((pre[k], pre[k][:-2] + " ")) and (f"{q[0]['amount']:,}" in t if len(q) == 1 else t.endswith(("all bust", "nobody has one")) if not q else True) for t in heard) for k in parts for q in [[x for x in w if x["half"] == k]])
                if not ok: bad.append(f"the result says {heard}, the server {[(x['half'], x['amount'], x['hand']) for x in w]}")
                found = ev(SAME, s.view()); bad.extend(f"moving: {x}" for x in found)
            s.next()
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"{game} {name}", bad


SEATS = "[...document.querySelectorAll('#table .seat:not(.empty)')].map(e=>[+e.dataset.slot,e.querySelector('.net').textContent,[...e.querySelectorAll('.pips i')].map(i=>i.v)])"
OVER_ROW = """async()=>{const Z=()=>[...document.querySelectorAll('.telling .card.lit')].filter(e=>getComputedStyle(e).zIndex=='28');
  await Promise.all(Z().flatMap(e=>e.getAnimations()).filter(a=>isFinite(a.effect.getComputedTiming().endTime)).map(a=>a.finished.catch(()=>0))); // on a slow machine they still fly, over whatever is on their way
  const R=e=>e.getBoundingClientRect(),lines=e=>{const d=document.createRange();d.selectNodeContents(e);return[...d.getClientRects()]},shows=e=>{for(;e;e=e.parentElement){const s=getComputedStyle(e);if(s.visibility=='hidden'||s.opacity<.1)return false}return true};
  for(const m of document.querySelectorAll('.mark:not([hidden]) span'))for(const e of document.querySelectorAll('.pot:not(.off) :is(small,span),.wanted:not(.off)'))if(shows(m)&&shows(e)&&lines(m).some(a=>{const k=(a.bottom-a.top)*.22;return lines(e).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom-k,b.bottom)-Math.max(a.top+k,b.top)>2)}))return['the name on the felt lies on '+e.textContent];
  const L=[...document.querySelectorAll('.telling .card.lit')].filter(e=>getComputedStyle(e).zIndex=='28').map(R),E=[],T=[...document.querySelectorAll('.pot:not(.off) :is(small,span),.msg.on b,.seat:not(.empty) .n,.seat:not(.empty) .st')];
  if(!document.querySelector('.telling'))return[];if(!L.length)return['nothing in the middle'];for(const r of L)if(r.left<0||r.right>innerWidth||r.top<0)E.push('a card leaves the screen');
  for(const e of T){const d=document.createRange();d.selectNodeContents(e);const t=d.getBoundingClientRect();if(!t.width||e.closest('.empty')||e.closest('.pot')&&getComputedStyle(e.closest('.pot')).opacity<.1)continue;for(const r of L)if(Math.min(r.right,t.right)-Math.max(r.left,t.left)>2.5&&Math.min(r.bottom,t.bottom)-Math.max(r.top,t.top)>3)E.push('a card in the middle lies over '+e.textContent)}
  const said=[],w=document.createTreeWalker(document.querySelector('.msg.on span')||document.createElement('i'),4);while(w.nextNode()){const d=document.createRange();d.selectNodeContents(w.currentNode);said.push(...d.getClientRects())}
  for(const c of document.querySelectorAll('.card')){if(+getComputedStyle(c).opacity<.3||getComputedStyle(c).zIndex=='10')continue;const r=R(c);if(said.some(m=>Math.min(r.right,m.right)-Math.max(r.left,m.left)>2.5&&Math.min(r.bottom,m.bottom)-Math.max(r.top,m.top)>3))E.push('the words lie on a card')}return[...new Set(E)]}"""


def ends(a):
    """The end of a hand: the winning cards in the middle, part after part, who won or lost what, how many parts, and the same end for a page that saw nothing of it."""
    name, out, game = a
    bad, still = [], name == "tablet"  # one of them without motion
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        for n in range(3):
            p = Browser(pw, name); g, ev = p.g, p.g.evaluate
            if still: g.emulate_media(reduced_motion="reduce"); g.reload(); g.wait_for_function("()=>!document.querySelector('#room').hidden"); g.wait_for_timeout(500)
            twice_ = n == 2 and game not in ONCE; s = p.sim = Sim(6 if n < 2 else 3, game=game, stacks=[2000, 700, 300, 2600, 1500, 1000] if n == 1 else [300] * 3 if n == 2 else None, run_twice="ask" if twice_ else "off", now=1_000_000.0 + n * 1000)
            had = {i: s.t.people[x].stack for i, x in enumerate(s.ids)}
            while s.t.hand:
                before = s.view(); q = s.t.hand.legal() if not s.t.hand.waiting else {}
                if s.t.hand.waiting == "runs": [s.t.command(i, {"type": "run_twice", "yes": True}, s.now) for i in list(s.t.asked)]
                elif s.t.hand.waiting: s.now = s.t.next_event(s.now); s.t.tick(s.now)
                elif q["draw"]: s.act("draw", cards=[])
                elif n and q.get("raise") and random.random() < .7: s.act(q["raise"]["kind"], amount=q["raise"]["max"])
                elif q.get("call") and n < 2 and random.random() < .15: s.act("fold")
                else: s.passive()
            v = s.view(); h, me = v["hand"], v["you"]["seat"]
            if not any(w["hand"] for w in h["wins"]): p.b.close(); continue
            p.still(before); g.wait_for_timeout(300); p.catch_up(); at = s.now; v = s.view(); p.give({**v, "next_hand_at": int(at * 1000) + 120000})
            seen, late = [], 0
            for _ in range(260):
                t = ev("(document.querySelector('.telling')||document.querySelector('.msg.on b'))&&document.querySelector('.msg.on')?.textContent||''")
                if t and t not in seen:
                    seen.append(t); g.wait_for_timeout(750)  # the words stand for 1.06 s: looked at first, the picture takes longer
                    bad += [f"{n}, {t}: {x}" for x in (ev(OVER_ROW) if not still else ["something moved"] * ev("!!document.querySelector('.telling')")) if x != "nothing in the middle" or "bust" not in t]
                    g.screenshot(path=f"{out}/{name}-ends-{game}-{n}-{len(seen)}.png")
                    if len(seen) == 1 and n == 1 and not still:  # another size in the middle of it
                        w, hh = {**SIZES, **MORE}[name]; g.set_viewport_size({"width": w - 20, "height": hh - 10}); g.wait_for_timeout(120); bad += [f"another size, {t}: {x}" for x in ev(OVER_ROW)]; g.set_viewport_size({"width": w, "height": hh})
                if ev("!!document.querySelector('#table .seat.win')"): late += 1
                if late > 8: break
                g.wait_for_timeout(100)
            g.wait_for_timeout(400); need(seen, f"{n}: nothing was told"); found = ev(SAME, v) + [x for x in ev(MEASURE, v) if "over notice" not in x]; bad += [f"{n}, after it: {x}" for x in found]
            under = ev("""[...document.querySelectorAll('nav button')].filter(b=>{const r=document.createRange();r.selectNodeContents(b);const a=r.getBoundingClientRect();return a.width&&[...document.querySelectorAll('.stage>.card')].some(c=>{const b=c.getBoundingClientRect();return a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-5})}).map(b=>b.textContent)"""); need(not under, f"{n}: cards lie on {under} in the bar")
            # chips won or lost, counted from the stacks
            fmt = lambda x: ("+" if x > 0 else "\u2212" if x < 0 else "") + f"{abs(x):,}"; now = {(i - me) % 6: s.t.people[x].stack - had[i] for i, x in enumerate(s.ids)}
            got = {slot: net for slot, net, _ in ev(SEATS)}; paid = {(e["seat"] - me) % 6 for e in h["log"] if e.get("amount") and e["type"] != "win"}
            need(got == {i: fmt(x) if i in paid else "" for i, x in now.items()}, f"{n}: won and lost {got}, the stacks say {now}")
            parts, L = parts_of(game) or ([1, 2] if h["wins"][0].get("run") else []), {slot: x for slot, _, x in ev(SEATS)}
            if len({w["pot"] for w in h["wins"]}) == 1:
                for q in h["players"]:
                    want, odd = [], []  # odd: the page shows even shares, so in a small pot the odd chip of each board is not in them
                    for k in parts if not q["folded"] and not q.get("mucked") and any(w["half"] or w.get("run") for w in h["wins"]) else []:
                        runs_ = [k] if k in (1, 2) else sorted({w.get("run") for w in h["wins"]}, key=str); L_ = [[w for w in h["wins"] if w.get("run") == r] for r in runs_]
                        each = [[w for w in x if k in (w["half"], w.get("run"))] or [w for w in x if w["half"] == parts[0]] for x in L_]; want.append(sum(sum(w["amount"] for w in here if w["seat"] == q["seat"]) / sum(w["amount"] for w in here) for here in each) / len(each)); odd.append(max(.02, len(runs_) / sum(w["amount"] for here in each for w in here)))  # board by board: where all are bust the first part has got that one's chips too
                    x = L[(q["seat"] - me) % 6]; need(len(x) == len(want) and all(abs(a - b) <= o for a, b, o in zip(x, want, odd)), f"{n}: marks {x} at seat {q['seat']}, should be {want}")
            look = "[document.querySelector('#table').querySelectorAll('.lit').length,document.querySelector('.msg.on')?.textContent," + SEATS + ",[...document.querySelectorAll('.card')].map(e=>{const r=e.getBoundingClientRect();return[e.code,Math.round(r.x),Math.round(r.y),Math.round(r.width)]}).sort()]"
            end = ev(look); g.screenshot(path=f"{out}/{name}-ends-{game}-{n}-end{'-BAD' * bool(found)}.png")
            if n == 0:  # somebody who paid leaves: the empty seat keeps no result, the others keep theirs
                gone = next(i for i in range(1, 6) if i in paid); s.t.command(s.ids[gone], {"type": "leave"}, s.now); p.give({**s.view(), "next_hand_at": int(at * 1000) + 120000}); g.wait_for_timeout(500)
                need(not ev("[...document.querySelectorAll('#table .seat.empty .under *')].some(e=>e.textContent&&e.checkVisibility())"), "a seat somebody left has a result"); need({x[0]: x[1:] for x in ev(SEATS) if x[0] != gone and x[1]} == {x[0]: x[1:] for x in end[2] if x[0] != gone and x[1]}, "somebody left, and the results of the others changed"); g.screenshot(path=f"{out}/{name}-ends-{game}-left.png")
            errs = p.errs; p.b.close(); p = Browser(pw, name); p.version = 1; p.still(before); g = p.g  # comes back in the middle of it
            p.give({**v, "now": int(p.last[1] + 2000), "next_hand_at": int(at * 1000) + 120000}); g.wait_for_timeout(2600); g.evaluate("window.__still=true;document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(50); g.evaluate("window.__still=false"); g.wait_for_timeout(500)
            other = g.evaluate(look); broke = any("out of chips" in (x[1] or "") for x in (end, other)); need(all(abs(a - b) < 3 for x, y in zip(end[3], other[3]) for a, b in zip(x[1:], y[1:])) and [end[0], broke or end[1], end[2]] == [other[0], broke or other[1], other[2]], f"{n}: a page that went away in the middle shows {other[:3]}, the others {end[:3]}")
            bad += ["page error: " + e for e in errs + p.errs]; p.b.close()
    return f"ends {name} {game}", bad


# Everything there to read or press: inside the screen, and on top where it is pressed. What scrolls may go on below, as long as the scrolling box itself is on the screen.
OUTSIDE = r"""([where,least])=>{const bad=new Set(),root=document.querySelector(where);if(!root||!root.checkVisibility({visibilityProperty:true,opacityProperty:true}))return[where+' is not there'];let n=0;
  const name=e=>(e.getAttribute('aria-label')||e.textContent||e.placeholder||e.className||e.tagName).toString().trim().slice(0,30),scrolls=(e,k)=>{for(let p=e.parentElement;p;p=p.parentElement){const c=getComputedStyle(p);if(/auto|scroll/.test(c['overflow'+k])&&(k=='Y'?p.scrollHeight>p.clientHeight+1:p.scrollWidth>p.clientWidth+1))return p}};
  const under=(h,y)=>{for(let p=h;p&&p!=y;p=p.parentElement)if(getComputedStyle(p).position=='sticky')return true}; // the row of buttons that stays while a form scrolls below it
  for(const e of[root,...root.querySelectorAll('button,input,textarea,select,a,h1,h2,h3,p,b,dt,dd,label,canvas,img,.track,.knob,.left')]){
    if(!e.checkVisibility({visibilityProperty:true,opacityProperty:true}))continue;const r=e.getBoundingClientRect();if(r.width<2||r.height<2)continue;n++;
    const y=scrolls(e,'Y'),x=scrolls(e,'X'),at=`${name(e)} (${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)})`;
    if(!x&&(r.left<-1||r.right>innerWidth+1))bad.add('over the side: '+at);if(!y&&(r.top<-1||r.bottom>innerHeight+1))bad.add('over the top or bottom: '+at);
    if(y){const q=y.getBoundingClientRect();if(q.top<-1||q.bottom>innerHeight+1)bad.add('scrolls outside the screen: '+at);if(r.bottom>q.bottom||r.top<q.top)continue}
    if(x){const q=x.getBoundingClientRect(),m=(r.left+r.right)/2;if(m>q.right||m<q.left)continue}
    if(e.matches('button,input:not([type=range]),select,textarea,.track')&&!e.disabled&&getComputedStyle(e).pointerEvents!='none'){const h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);if(!h||!(e.contains(h)||h.contains(e)||h.closest('.track')==e||y&&under(h,y)))bad.add('covered: '+at+' by '+(h?.className||h?.tagName))}}
  if(n<least)bad.add(where+' shows only '+n+' things');return[...bad]}"""


def fits(a):
    """Every panel, question, bar, dialog and form, opened once: nothing outside the screen or under something else."""
    name, out, _ = a
    bad, phone = [], name in PHONES
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        def look(what, where, least=2):
            g.wait_for_timeout(450); found = ev(OUTSIDE, [where, least]); bad.extend(f"{what}: {x}" for x in found)
            if found or phone: g.screenshot(path=f"{out}/{name}-fits-{what.replace(' ', '-').replace(',', '')}.png")
        def key(k): g.keyboard.press(k)
        def show(sim, mine=True, **more):
            while mine and sim.t._actor() and sim.t._actor().id != sim.ids[0]: sim.passive()
            p.version = getattr(p, "version", 0) + 1000; sim.version = p.version; p.still({**sim.view(), **more}); g.wait_for_timeout(450)
        # bet sizes: nobody raised yet, somebody did, a very big amount
        for what in ("first in", "raised before", "huge"):
            s = Sim(stacks=[9_000_000] * 6, blinds=(50_000, 100_000)) if what == "huge" else Sim()
            if what != "first in":
                k = s.t.hand.legal()["raise"]; s.act("raise", amount=k["min"])
            else: [s.passive() for _ in range(6)]
            show(s); label = ev("document.querySelector('.a.raise span').textContent")
            if ev("!document.querySelector('.ptable').classList.contains('large')"): g.click(".a.raise")
            look(f"sizes {what}", ".bar .size", 6); look(f"buttons {what}", ".bar .go")
            gap = ev("document.querySelector('.go').getBoundingClientRect().top-Math.max(...[...document.querySelectorAll('.p,.track,.amount')].map(e=>e.getBoundingClientRect().bottom))")
            if not -1 < gap < 16 and name != "phone-sideways": bad.append(f"sizes {what}: {gap:.0f} px from the buttons, not right above them")
            if ev("[...document.querySelectorAll('.p,.track,.amount,.knob')].filter(e=>e.getBoundingClientRect().width>20).length") < 5: bad.append(f"sizes {what}: some are missing")
            g.click(".amount"); look(f"exact amount {what}", "dialog.type"); key("Escape"); g.wait_for_timeout(150)
        # early choices, then what is asked on the table
        s = Sim(); s.passive(); show(s, False) if s.t._actor().id != s.ids[0] else None; look("early choices", ".bar .adv", 3)
        s = Sim(); [s.act("fold") for _ in range(5)]; show(s, False); g.wait_for_timeout(2500); look("after a hand", ".pills")
        over = s
        now = int(over.now * 1000)
        show(over, False, flip={"amount": 500, "deadline": now + 60000, "in": [], "yours": None, "eligible": over.ids}); look("flip", ".pills")
        show(over, False, flip=None, choosing={"seat": 0, "deadline": now + 60000, "games": READY, "bomb": 100, "yours": True}); g.wait_for_timeout(2600); look("dealer's choice", ".choose", 8)
        s = Sim(3, stacks=[500] * 3, run_twice="ask")
        while s.t.hand.waiting != "runs": k = s.t.hand.legal()["raise"]; s.act(k["kind"], amount=k["max"]) if k else s.passive()
        show(s, False); look("run it twice", ".pills")
        s = Sim(game="drawmabacc"); [s.passive() for _ in range(12)]; show_draw = lambda: s.t.hand.legal().get("draw")
        while not (show_draw() and s.t._actor().id == s.ids[0]): s.act("draw", cards=[]) if show_draw() else s.passive()
        show(s); key("1"); look("draw", ".pills")
        s.act("draw", cards=[0], open=True); show(s, False); look("open card", ".pills")
        # roll for it: the button beside the longest hand names and a fan, the bar
        for game in ("nlhe", "plo6", "drawmabacc"):
            s = river(game, 3); show(s); look(f"roll button {game}", ".rollit", 1); found = ev(MEASURE, s.view()); bad.extend(f"roll button {game}: {x}" for x in found)
            key("o"); look(f"roll bar {game}", ".mix", 3); [bad.append(f"roll bar {game}: {x}") for x in ev(MEASURE, s.view())]; key("Escape")
        # notices: two people asking, one of them under a name that is taken
        s = Sim(4)
        for i, (n, note) in enumerate((("Bartholomew the 2nd!", "It is me, from the other phone, the one with the broken screen"), (NAMES[1], None))): s.t.request(digest(f"r{i}"), parse(SeatRequest, {"name": n, "stack": 2000, **({"note": note} if note else {})}), None, s.now)
        size = "JSON.stringify(document.querySelector('#table').getBoundingClientRect())"; had = p.ev(size) if hasattr(p, "ev") else g.evaluate(size)
        show(s); look("notices", "#notices .notice", 1); look("top", "#top", 3); look("table with a notice", ".bar .go"); g.evaluate(size) == had or bad.append("the table moved for a notice")
        p.sim = s  # from here on something answers
        # the panel, every tab and section, and what opens from it
        for k, tab in (("p", "players"), ("l", "ledger"), ("a", "games"), ("t", "chat"), ("e", "log"), ("s", "settings")):
            key(k); look(tab, "#panel", 5)
            if tab == "players":
                g.locator("#panel .person button.small").nth(1).click(); look("manage a player", "#panel", 8); g.locator("#panel .tools:not([hidden]) button", has_text="Chips").first.click(); look("chips", "dialog[open]", 3); key("Escape"); g.wait_for_timeout(150)
            if tab == "settings":
                for part in ("You", "Host"):
                    p.setting(part=part); look(f"settings {part}", "#panel", 5)
                    for line in g.locator(f"#set-{part.lower()} button.go:visible").evaluate_all("L=>L.map(b=>b.querySelector('b').firstChild.textContent)"):
                        if line in ("Your next game", "Keys", "Move to another device", "Set a PIN", "Change your PIN"): continue  # dialogs, looked at on their own
                        row = g.locator(f"#set-{part.lower()} button.go", has_text=line).first
                        if row.is_disabled():  # one game all evening: the line is grey and says what it needs. With dealer's choice it opens
                            row.inner_text() == "Bomb pots\nOnly with dealer\u2019s choice or random bombs" or bad.append(f"settings {part}: grey, and it says {row.inner_text()!r}")
                            s.t.command(s.t.host, {"type": "settings", "choice": "hand"}, s.now); p.push(); g.wait_for_timeout(200)
                        p.setting(line, part)
                        if g.locator("dialog[open]").count(): look(f"settings {line}", "dialog[open]", 2); key("Escape"); g.wait_for_timeout(150); continue
                        look(f"settings {line}", "#panel", 2)
                        if g.locator("#view-settings:visible").count(): g.locator("#view-settings .goback").click()  # "Games tonight" leads to another tab
            key("Escape"); g.wait_for_timeout(450); g.keyboard.press("Escape") if ev("!!document.querySelector('#panel.open')") else None
        for k, what in (("?", "keys"), ("Shift+B", "rebuy"), ("Shift+M", "move"), ("Shift+X", "leave")):
            key(k); g.wait_for_timeout(200)
            if ev("!!document.querySelector('dialog[open]')"): look(what, "dialog[open]"); key("Escape"); g.wait_for_timeout(200)
            elif what != "rebuy": bad.append(what + " does not open")
        key("q"); look("emotes", ".talkbar", 9); key("Escape"); g.wait_for_timeout(150)
        key("h"); look("hand history", "#review", 3); key("h")
        # the pages before you sit
        g.goto("http://table.test/"); look("start page", "#s-create", 5); g.click("#open"); look("new table", "#lay", 6)
        for status, box in (("none", "#s-door"), ("pending", "#s-say"), ("declined", "#s-say")):
            p.status = status; p.more = {"refused": {"why": "removed", "left": 250}} if status == "declined" else {}; g.goto("http://table.test/t/" + "x" * 16); look("page " + status, box)
            if status == "declined" and "You can ask again in 4:" not in g.locator(box).inner_text(): bad.append("page declined: it does not say when")
            if status == "none":
                for door, page, n in (("#to-ask", "#s-ask", 6), ("#to-pin", "#s-pin", 4)): g.click(door); look("page " + page, page, n); g.click(page + " .back")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"fits {name}", bad


def river(game="nlhe", n=2, theirs=False, tries=60, folds=(), away=()):
    """A table where person 0 has the last decision of a hand, or is still in when somebody else has it."""
    for _ in range(tries):
        river.now += 1000; s = Sim(n, game=game, roll="ask", now=river.now)  # later each time: a page's clock never runs back
        if away:
            for i in away: s.t.command(s.ids[i], {"type": "sit_out"}, s.now)
            while s.t.hand and not s.t.hand.done: s.act("draw", cards=[]) if s.t.hand.legal().get("draw") else s.act("fold") if not s.t.hand.legal()["check"] else s.passive()
            s.next()
        while s.t.hand and not s.t.hand.done:
            k, street = s.t.hand.legal(), s.view()["hand"]["street"]
            if street in ("river", "centre", "middle") and s.t.hand.last_call:
                if (s.who() == s.ids[0]) == theirs: break
                return s
            if s.ids.index(s.who()) in folds and not k.get("draw") and not k.get("draw_keep"): s.act("fold"); continue
            if k.get("draw"): s.act("draw", cards=[])
            elif k.get("draw_keep"): s.act("draw_keep", keep=True)
            elif street in ("river", "centre", "middle") and k["check"] and k["raise"] and (s.who() != s.ids[0]) != theirs: s.act(k["raise"]["kind"], amount=min(k["raise"]["max"], k["raise"]["min"] * 6))
            else: s.passive()
    raise RuntimeError("no river decision for person 0")


river.now = 1_000_000.0


def throw(s, call):
    s.t.command(s.t._actor().id, {"type": "roll_offer", "turn_id": s.t.turn_id, "call": call}, s.now)


def shares(a):
    """Win chances while one state plays out a whole board: a flip, all in before the flop, all in on the flop. Read off the page as they appear, worked out afterwards."""
    name, out, (what, game) = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        flip = what == "flip"; s = p.sim = Sim(3, game, stacks=[2000] * 3 if flip else [60] * 3 if what == "preflop" else [120] * 3)
        if flip:
            s.t.command(s.ids[0], {"type": "flip_start", "amount": 500, "game": game}, s.now)
            while s.t.hand: s.act("fold") if not s.t.hand.legal()["check"] else s.passive()
            s.t.tick(s.now)
            while not s.t.flip: s.now = s.t.next_event(s.now); s.t.tick(s.now)
            for i in s.ids[:2]: s.t.command(i, {"type": "flip_join", "yes": True}, s.now)
            before = s.view(); s.t.command(s.ids[2], {"type": "flip_join", "yes": True}, s.now)
            while s.view()["hand"].get("kind") != "flip": s.now = s.t.next_event(s.now); s.t.tick(s.now)
        else:
            while what != "preflop" and s.t.hand.view(None)["street"] == "preflop": s.passive()
            while s.t.hand and not s.t.hand.done:
                before, k = s.view(), s.t.hand.legal()
                if k.get("draw"): s.act("draw", cards=[4])
                else: s.act(k["raise"]["kind"], amount=k["raise"]["max"]) if k["raise"] else s.passive()
        v = s.view(); h = v["hand"]; need(h["game"] == game, "another game"); rows = [[c["card"] for c in b] for b in h.get("boards", [h["board"]])]; two = len(rows); board = sum(rows, [])
        hands = {q["seat"]: [c["card"] for c in v["shown"].get(str(q["seat"]), q["cards"])] for q in h["players"] if not q["folded"]}
        p.still(before); g.wait_for_timeout(800); need("EV" not in ev("[...document.querySelectorAll('.st')].map(e=>e.textContent).join()"), "an EV before anybody is all in")
        ev("""()=>{window.__t=[];let was='';setInterval(()=>{const up=[...document.querySelectorAll('.card.up')].map(e=>e.code).filter(Boolean),st=[...document.querySelectorAll('#table .seat:not(.empty)')].sort((a,b)=>a.dataset.slot-b.dataset.slot).map(e=>e.querySelector('.st').textContent),x=JSON.stringify([up,st]);if(x!=was)__t.push([was=x,performance.now()])},25)}""")
        s.now += 1; p.push(); g.wait_for_timeout(5000); g.screenshot(path=f"{out}/{name}-shares-{what}-{game}.png"); g.wait_for_timeout(16000)
        T = [(*json.loads(x), t) for x, t in ev("__t")]; streets = {}
        for (up, st, t), (*_, t2) in zip(T, T[1:]):
            n = sum(c in board for c in up); open_ = sum(c in up for L in hands.values() for c in L) == sum(map(len, hands.values()))
            if any("EV" in x for x in st): need(open_, "an EV while a hand is closed"); need(all("EV" in x for x in st), f"EV on some plates only: {st}"); t2 - t > 90 and streets.__setitem__(n, st)
        need(set(streets) >= ({4, 12} | ({0} if what != "flop" else set()) if game == "tesseract" else {4, 8} | ({0} if what != "flop" else set()) if game.startswith("tictac") else {0, 3 * two, 4 * two} if what != "flop" else {3 * two, 4 * two}), f"chances only at {sorted(streets)} board cards")
        for n, st in streets.items():
            if n >= len(board) or n % two or (game.startswith("tictac") or game == "tesseract") and n not in (0, 4, 8 if game != "tesseract" else 12): continue  # the corners turn one by one, and the EV comes with the last
            many = BOARD[game] - n // two > 2  # too many ends for all: both sides try some
            each = [chances(game, [hands[i] for i in sorted(hands)], b[:n // two], refused(h["log"]) + [c for x in rows if x is not b for c in x[:n // two]], few=700 if many else None, pots=pots_of(v, 1 / two)) for b in rows]; want = list(map(sum, zip(*each)))
            need(all(abs(chips(x) - w) < (.08 * h["pot"] if many else 1.01) for x, w in zip(st, want)), f"{n} board cards: {st}, should be {[round(w, 1) for w in want]}")
        need("EV" not in ev("[...document.querySelectorAll('.st')].map(e=>e.textContent).join()"), "an EV is left on a plate"); bad.extend(f"end: {x}" for x in ev(SAME, s.view()))
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"shares {what} {game} {name}", bad


def square(a):
    """Tic Tac Tomaha, moving: the nine places are there from the first card, your hand and the winner's line are right, and the cards come where they belong."""
    name, out, game = a
    bad, tag, wide = [], {"tictac": "square", "tictacbacc": "square-bacc"}.get(game, "square-" + game), game == "tesseract"
    def need(ok, what): ok or bad.append(what)
    rows = [[0, 4, 1], [5, 8, 6], [2, 7, 3]]  # where each card lies, by the order in which it is dealt
    lines = [set(x) for x in [*rows, *zip(*rows), [rows[i][i] for i in range(3)], [rows[i][2 - i] for i in range(3)]]]
    if wide:
        rows = [[0, 4, 5, 1], [6, 12, 13, 7], [8, 14, 15, 9], [2, 10, 11, 3]]
        small = [[row[x:x + 3] for row in rows[y:y + 3]] for x in (0, 1) for y in (0, 1)]  # every Tic Tac Tomaha board in it
        lines = [set(x) for q in small for x in [*q, *zip(*q), [q[i][i] for i in range(3)], [q[i][2 - i] for i in range(3)]]]
    codes = lambda L: [c["card"] for c in L]
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(game=game); p.still(s.view())
        for n in range(8):
            while s.t.hand:
                while s.t.hand and s.t.hand.legal()["draw"]:
                    s.act("draw", cards=list(range(n % 4)))
                    if n < 2 and s.t.hand and s.t.hand.view(None)["street"] == "draw":
                        p.push(); g.wait_for_timeout(2500); v = s.view(); found = ev(SAME, v) + ev(MEASURE, v); bad += [f"draw: {x}" for x in found]; g.screenshot(path=f"{out}/{name}-{tag}-{n}-draw-{s.t.hand.to_act}{'-BAD' * bool(found)}.png")
                k = s.t.hand.legal()["raise"]; s.act("bet", amount=k["min"]) if n % 3 == 1 and k and k["kind"] == "bet" else s.passive()
                if s.t.hand: p.push(); g.wait_for_timeout(60)
                if s.t.hand and (n == 0 or n == 1 and s.t.hand.view(None)["street"] != "preflop"):
                    g.wait_for_timeout(4600 if wide else 3200); v = s.view(); found = ev(SAME, v) + ev(MEASURE, v); bad += [f"{v['hand']['street']}: {x}" for x in found]
                    need(ev("[...document.querySelectorAll('.slot')].filter(e=>e.checkVisibility()).length") == BOARD[game], "the places are not all there")
                    if found or s.t.hand.to_act == 1: g.screenshot(path=f"{out}/{name}-{tag}-{n}-{v['hand']['street']}{'-BAD' * bool(found)}.png")
                    board, mine = codes(v["hand"]["board"]), next(codes(q["cards"]) for q in v["hand"]["players"] if q["seat"] == 0); said = ev("document.querySelector('.made').textContent").lower()
                    if game == "tictac" or wide and len(board) == 16: need(KIND[certain("".join(mine), board)] in said if board else not said or ev("!!document.querySelector('.made.first')"), f"{len(board)} cards out, you hold {said!r}")
            v = s.view(); p.push(); g.wait_for_timeout(11500 if game != "tictacbacc" else 13000); found = ev(SAME, v) + ev(MEASURE, v); bad += [f"over: {x}" for x in found]
            at = {c: [round(x) for x in xy] for c, *xy in ev("[...document.querySelectorAll('.card.up')].map(e=>{const r=e.getBoundingClientRect();return[e.code,r.x,r.y]})")}
            board, lit = codes(v["hand"]["board"]), set(ev("[...document.querySelectorAll('.card.lit')].map(e=>e.code)"))
            need(all(len({at[board[i]][1] for i in row}) == 1 and all(at[board[i]][0] < at[board[j]][0] for i, j in zip(row, row[1:])) for row in rows) and all(at[board[a[0]]][1] < at[board[b[0]]][1] for a, b in zip(rows, rows[1:])), "the cards do not lie in the square")
            if game == "tictacbacc":  # its parts are told one by one: split() reads them
                if found or n < 2: g.screenshot(path=f"{out}/{name}-{tag}-{n}-over{'-BAD' * bool(found)}.png")
                s.next(); p.push(); g.wait_for_timeout(300); continue
            winners = {w["seat"] for w in v["hand"]["wins"]}; hole = {q["seat"]: set(codes(q["cards"])) for q in v["hand"]["players"] if q["seat"] in winners}
            up = {i for i, c in enumerate(board) if c in lit}; need(up in lines if len(winners) == 1 else any(x <= up for x in lines), f"lit on the board: places {sorted(up)}")
            need(any(len(L & lit) == 2 for L in hole.values()), "not two cards of a winner are lit")
            for q in winners:
                if len(winners) == 1: need((kind := Line4Hand if wide else LineHand).from_game("".join(hole[q]), "".join(board)) == kind("".join(lit)), "what is lit is not the winning hand")
            if found or n < 2: g.screenshot(path=f"{out}/{name}-{tag}-{n}-over{'-BAD' * bool(found)}.png")
            s.next(); p.push(); g.wait_for_timeout(300)
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"{tag} {name}", bad


def fronts(a):
    """All in with the top seat's five or six cards open: the question, then both boards, street by street. The pot must stay readable."""
    name, out, game = a
    bad, seen = [], 0
    with sync_playwright() as pw:
        for panel, notice in ((False, False), (False, True), (True, True)) if SIZES[name][0] >= 1200 else ((False, False), (False, True)):
            p = Browser(pw, name, panel=panel); g, ev = p.g, p.g.evaluate
            for third in (False, True):  # with a side pot, and the seat beside it open too
                s = Sim(6, game=game, stacks=[4000, 4000, 3000 if third else 4000, 2000, 4000, 4000], run_twice="ask", now=1_000_000.0 + 1000 * third); s.version = 1000 * third
                if notice: s.t.request(digest("new"), parse(SeatRequest, {"name": "Zoe", "stack": 2000}), None, s.now)  # the row on top pushes the cards below the plate
                while s.t.hand and s.t.hand.waiting != "runs":
                    i, k = s.ids.index(s.who()), s.t.hand.legal()
                    if k.get("draw"): s.act("draw", cards=[])
                    elif i in ((2, 3, 4) if third else (2, 3)): s.act(k["raise"]["kind"], amount=k["raise"]["max"]) if k["raise"] else s.passive()
                    else: s.act("fold") if not k["check"] else s.passive()
                def look(when):
                    v = s.view(); p.still(v, 80); found = [x for x in ev(SAME, v) + ev(MEASURE, v) if not re.match(r'wrong stack: "EV [\d,]+"', x)]; what = f"{when}{' with a notice' * notice}{' with a side pot' if third else ''}{', panel' if panel else ''}"; bad.extend(f"{what}: {x}" for x in found)
                    if not v["hand"]["done"] and not g.is_visible(".pot"): bad.append(f"{what}: no pot")
                    g.screenshot(path=f"{out}/{name}-front-{game}-{'BAD-' if found else ''}{when.replace(' ', '-')}{third * '-3'}{notice * '-notice'}{panel * '-panel'}.png")
                look("asked"); seen += len([1 for q in s.view()["hand"]["players"] if q["seat"] == 3 and all(c.get("card") for c in q["cards"])])
                for i in s.view()["run_twice"]["seats"]: s.t.command(s.ids[i], {"type": "run_twice", "yes": True}, s.now)
                for n in range(9):
                    look(f"step {n}")
                    if not s.t.hand or s.t.hand.done: break
                    s.now = s.t.next_event(s.now); s.t.tick(s.now)
            bad += ["page error: " + e for e in p.errs]; p.b.close()
        if not seen: bad.append("the top seat's cards were never open")
    return f"fronts {name} {game}", bad


def watchers(a):
    """The same roll on three phones: one still in, one who folded, one who only watches. Same words at the same moment, and no card or result before the server sends it."""
    name, out, game = a
    bad = []
    with sync_playwright() as pw:
        s = river(game, 5, theirs=True, folds=(3,), away=(4,)); P = [(who, i, Browser(pw, name)) for who, i in (("in", 0), ("folded", 3), ("watching", 4))]
        have = "[...document.querySelectorAll('.card')].map(e=>e.code||(e.querySelector('.r')||{}).textContent).filter(Boolean)"
        def private(when):
            for who, i, p in P:
                v = s.view(i); h = v["hand"]; sent = {c["card"] for L in ([h["board"]], [q["cards"] for q in h["players"]], v["shown"].values()) for q in L for c in q if c.get("card")}
                if any(c.get("card") for q in h["players"] if q["seat"] != i for c in q["cards"]) or h.get("roll") or h["wins"] or v["shown"]: bad.append(f"{when}, {who}: the server sends too much")
                more = [c for c in p.g.evaluate(have) if c not in sent]
                if more: bad.append(f"{when}, {who}: {len(more)} cards on the page that were not sent")
                if p.g.evaluate("document.querySelector('.dice').classList.contains('on')||/\\d: |rolled|Calling/.test(document.querySelector('#table').textContent)"): bad.append(f"{when}, {who}: the result is told")
        P[0][2].sim = s
        def give(still=False):
            P[0][2].catch_up()  # real time has gone by, or the page takes the state for one that was held up
            for who, i, p in P: v = s.view(i); (p.still(v) if still else p.give(v))
        give(True); [p.g.wait_for_timeout(200) for *_, p in P]; private("before")
        for *_, p in P: p.g.evaluate("""()=>{window.__t=[];const m=document.querySelector('.msg'),d=document.querySelector('.dice');let was='';setInterval(()=>{const t=(m.classList.contains('on')?m.textContent:'')+'|'+d.classList.contains('on')+'|'+document.querySelectorAll('.card.up:not(.mine)').length;if(t!=was)__t.push([was=t,performance.now()])},20)}""")
        P[0][2].catch_up()
        throw(s, 40)
        give(); P[0][2].g.wait_for_timeout(5500); [p.g.screenshot(path=f"{out}/{name}-watch-{game}-{who}.png") for who, _, p in P]; P[0][2].g.wait_for_timeout(17000)
        T = [p.g.evaluate("__t") for *_, p in P]; norm = lambda L: [(t, at - next(b for x, b in L if "for it" in x)) for t, at in L if not t.startswith("|")]
        N = [norm(t) for t in T]; cut = lambda n: [(t.rsplit("|", 1)[0], at) for t, at in n]; N = [cut(n) for n in N]; words = lambda n: [t for t, _ in n if re.match(r"Calling|\d+: ", t)]
        if not words(N[0]) or len({tuple(x.replace("You ", "") for x in words(n)) for n in N}) > 1: bad.append(f"not the same words: {[words(n) for n in N]}")
        for n in N[1:]:
            for (a1, t1), (b1, t2) in zip([x for x in N[0] if x[0] in words(N[0])], [x for x in n if x[0] in words(n)]):
                if abs(t1 - t2) > 250: bad.append(f"{a1!r} {t1:.0f} ms after the start, on another phone {t2:.0f}")
        for who, i, p in P:
            if p.g.evaluate(SAME, s.view(i)): p.g.wait_for_timeout(4000)  # four results take longer than one, but it must get there
            bad.extend(f"{who}: {x}" for x in p.g.evaluate(SAME, s.view(i)) + p.errs)
        for *_, p in P: p.b.close()
    return f"watchers {name} {game}", bad


def rolls(a):
    """Roll for it: the bar, my own roll, somebody else's played out both ways, and the page coming back in between."""
    name, out, game = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        shot = lambda n: g.screenshot(path=f"{out}/{name}-roll-{game}-{n}.png")
        msg = lambda: ev("document.querySelector('.msg.on')?.textContent||''").replace("\u00a0", " ")
        lit = lambda: ev("document.querySelector('.dice').classList.contains('on')")
        def check(when, v, *what):
            found = [x for w in what or (SAME, MEASURE) for x in ev(w, v)]; bad.extend(f"{when}: {x}" for x in found); found and shot("BAD-" + when.replace(" ", "-"))
        def load(s): p.sim = s; p.version = getattr(p, "version", 0) + 1000; s.version = p.version; p.last = (time.time(), 0); p.still(s.view()); g.wait_for_timeout(500)
        def hidden(s):  # nothing of the others before the server opened it
            v = s.view(); need(not v["hand"].get("roll") and not ev("document.querySelectorAll('.card.up:not(.mine)').length") > sum(map(len, v["hand"].get("boards", [v["hand"]["board"]]))) + sum(1 for q in v["hand"]["players"] if q["seat"] for c in q["cards"] if c.get("card")), "a card is open before the roll"); need(not lit(), "the bar is there before the roll")

        # My own. By tap, then by key. It is played at once.
        s = river(game, 3); load(s); need(g.is_visible(".rollit"), "no button for the roll"); check("before", s.view()); shot("0-button")
        g.click(".rollit"); g.wait_for_timeout(200); need(g.is_visible(".mix") and not g.is_visible(".a.call"), "the bar does not take the place of the buttons"); box = ev("(()=>{const r=document.querySelector('.odds').getBoundingClientRect();return[r.x,r.y,r.width,r.height]})()")
        g.mouse.click(box[0] + box[2] * .3, box[1] + box[3] / 2); val = lambda: int(ev("document.querySelector('.odds').getAttribute('aria-valuenow')")); need(val() == 30, f"a tap at 30% says {val()}"); g.mouse.move(box[0] + box[2] * .3, box[1] + 9); g.mouse.down(); g.mouse.move(box[0] - 40, box[1] + 9); g.mouse.up(); need(val() == 5, f"dragged past the end: {val()}")
        [g.keyboard.press("ArrowRight") for _ in range(7)]; need(val() == 40, f"arrow keys: {val()}"); g.keyboard.press("Shift+ArrowRight"); g.keyboard.press("Shift+ArrowLeft"); need(val() == 40, "shift and arrow"); shot("1-bar"); check("bar", s.view(), MEASURE)
        g.keyboard.press("Escape"); need(not g.is_visible(".mix") and g.is_visible(".a.call"), "Escape does not bring the buttons back"); g.keyboard.press("o"); need(val() == 50, "it does not start in the middle"); [g.keyboard.press("ArrowLeft") for _ in range(2)]
        need("All hands open first" in msg(), "the bar does not say that the hands open: " + msg()); hidden(s)
        p.sent.clear(); g.click(".throw"); g.wait_for_timeout(150); need([m["type"] for m in p.sent] == ["roll_offer"] and p.sent[0]["call"] == 40, f"sent: {p.sent}"); need(ev("document.querySelector('.go').inert"), "the buttons still work after the roll"); r = s.view()["hand"]["roll"]; need(msg() == "You roll for it", "it starts with: " + msg()); shot("2-thrown")
        g.keyboard.press("f"); g.keyboard.press("c"); g.wait_for_timeout(100); need(len(p.sent) == 1, "a key acted during the roll"); mine = f"{r['roll']}: You {r['picked']}"
        for _ in range(300):
            if msg() == mine: break
            g.wait_for_timeout(50)
        need(msg() == mine, f"my roll says {msg()}, not {mine}"); told_all(g); check("my roll, " + r["picked"], s.view()); shot("8-mine-" + r["picked"])

        # Somebody else's: nobody asks me, the hands open and it is played out both ways.
        for picked in ("call", "fold"):
            s = river(game, 3, theirs=True); load(s); need(not g.is_visible(".rollit"), "I can roll for somebody else"); hidden(s); throw(s, 95 if picked == "call" else 5); p.sent.clear(); p.push(); g.wait_for_timeout(150); need(msg().endswith(" rolls for it") and not p.sent, "it starts with: " + msg())
            v = s.view(); r = v["hand"]["roll"]; t = time.time(); seen, net = [], None
            if r["picked"] != picked: picked = r["picked"]
            opened = False
            while time.time() - t < 20:
                m = msg()
                if not seen or seen[-1][0] != m: seen.append((m, time.time() - t))
                if m.startswith("Calling") and not opened:
                    opened = True; net = m; g.wait_for_timeout(350); shot(f"5-{picked}-odds"); need(lit(), "no bar"); need(ev("(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('.msg'));const a=r.getBoundingClientRect(),b=document.querySelector('.dice').getBoundingClientRect(),c=Math.max(...[...document.querySelectorAll('.card.up:not(.mine)')].map(e=>e.getBoundingClientRect()).filter(e=>e.right>a.left&&e.left<a.right&&e.top<a.top).map(e=>e.bottom),0);return a.bottom<=b.top+3&&a.top>=c-3})()"), "the bar or a card covers the words: " + msg()); check(picked + " odds", {**v, "timer": None}, MEASURE); need(ev("[...document.querySelectorAll('.card.up:not(.mine)')].length") >= 5 + 2 * (len(ev("[...new Set([...document.querySelectorAll('#table .seat:not(.empty)')].map(e=>e.dataset.slot))]")) > 2), "the hands are not open"); need(not re.search(r"\d+: ", msg()), "the result is told too early")
                    need(str(r["roll"]) + ": " not in ev("document.querySelector('.live').textContent"), "the reader tells the result too early")
                if re.match(r"\d+: ", m) and len(seen) and seen[-1][0] == m and not any(x[0] == "shot" for x in seen): seen.append(("shot", 0)); seen.append((m, time.time() - t)); shot(f"6-{picked}-rolled"); at = ev("(()=>{const d=document.querySelector('.dice'),r=d.getBoundingClientRect(),i=d.querySelector('i').getBoundingClientRect();return(i.left-r.left)/r.width*100})()"); need(abs(at - r["roll"] + .5) < 1, f"the marker is at {at:.1f}, the roll was {r['roll']}")
                if re.search("wins? ", m) and not m.startswith("Calling") or "plit" in m: break
                g.wait_for_timeout(40)
            words = [x for x, _ in seen if x and x != "shot"]; took = seen[-1][1]; who = NAMES[r["seat"]]
            need(any(x == f"{r['roll']}: {who} {picked}s" for x in words), f"the roll is not told: {words}"); need(8 < took < 17, f"it takes {took:.1f} s"); told_all(g); need(not lit(), "the bar stays"); check(picked + " end", s.view()); shot(f"7-{picked}-end")
            # what calling is worth, from the stacks
            paid = sum(e["amount"] for e in v["hand"]["log"] if e is [x for x in v["hand"]["log"] if x.get("seat") == r["seat"] and x["type"] == "call"][-1]) if picked == "call" else 0
            if picked == "call": real = sum(w["amount"] for w in v["hand"]["wins"] if w["seat"] == r["seat"]) - paid; said = [int(re.sub(r"\D", "", x)) for x in re.findall(r"\d[\d,]*", net)]; said = said[1] - said[0] if len(said) == 2 else -said[0]; need(abs(real - said) <= 1, f"{net}, but it was {real}")
            load(s); need(msg() == f"{r['roll']}: {who} {picked}s", "back after the roll it says: " + msg()); check(picked + " back again", s.view(), SAME)
            s.next(); p.push(); g.wait_for_timeout(3500); check("next hand", s.view(), SAME); need(not ev("document.querySelector('.stage').classList.contains('hush')"), "the table stays dark")
        # Away in the middle of it: the end is right. Then with reduced motion.
        s = river(game, 3, theirs=True); load(s); throw(s, 40); p.push(); g.wait_for_timeout(3000); ev("window.__still=true;document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(100); ev("window.__still=false;document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(200); need(not lit() and not ev("document.querySelector('.stage').classList.contains('hush')"), "after a look away the roll is still on"); check("looked away", s.view(), SAME)
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"rolls {name} {game}", bad


MARKED = "[...document.querySelectorAll('.card.mine')].filter(e => e.sel).length"


# Every frame: the cards in your hand from left to right, by where they are going. High to low and later ones on top, also while new ones come.
ORDER = """()=>{window.__order=new Set();const R='23456789TJQKA',look=()=>{const L=[...document.querySelectorAll('.card.mine')].filter(e=>e.code&&e.at&&!e.offer&&!e.gone).sort((a,b)=>a.at[0]-b.at[0]);
  if(L.some((e,i)=>i&&(i!=window.__cut&&R.indexOf(e.code[0])>R.indexOf(L[i-1].code[0])||+e.style.zIndex<=+L[i-1].style.zIndex)))window.__order.add(L.map(e=>e.code[0]).join(' '));requestAnimationFrame(look)};look()}"""


def draws(a):
    """Drawmaha's draw with everything moving: others draw, stand pat, take one open and keep or swap it. You do each of these by tap and by key."""
    name, out, game = a
    bad, first, o = [], "corners" if game == "tictacbacc" else "flop", SPLITS[game].cut if game in SPLITS else 0  # the street before the draw, and how many cards stay
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(game=game)
        me = s.ids[0]
        def settled(when, shot=True):
            v = s.view(); found = ev(SAME, v) + ev(MEASURE, v)
            if found: g.wait_for_timeout(3000); found = ev(SAME, v) + ev(MEASURE, v)  # a busy computer plays late, but it must get there
            bad.extend(f"{when}: {x}" for x in found)
            if shot or found: g.screenshot(path=f"{out}/{name}-{game}-draw-{when.replace(' ', '-')}.png")
        def tap(i):  # the i-th card from the left, on the part that shows
            b = ev("[...document.querySelectorAll('.card.mine')].map(e=>e.getBoundingClientRect()).map(r=>[r.x,r.y,r.width,r.height]).sort((a,b)=>a[0]-b[0])")[i]
            x, y = b[0] + b[2] * .3, b[1] + b[3] * .45; g.touchscreen.tap(x, y) if name in PHONES else g.mouse.click(x, y); g.wait_for_timeout(350)
        for plan in ("keep", "swap", "two", "pat", "down"):
            p.push(); g.wait_for_timeout(4500 if plan != "keep" else 3500)
            early = {"two": [0, 3], "down": [2]}.get(plan, [])  # these are marked on the flop already
            while s.t.hand.view(None)["street"] != "draw":
                if early and s.t.hand.view(None)["street"] == first:
                    g.wait_for_timeout(2500); sent = len(p.sent)
                    if s.t._actor().id == me: s.passive(); p.push(); g.wait_for_timeout(1200)
                    if plan == "two": s.act("bet", amount=60) if s.t.hand.legal()["check"] else s.passive(); p.push(); g.wait_for_timeout(700)
                    for i in (*early, 1, 1): tap(o + i) if plan == "two" else (g.keyboard.press(str(o + i + 1)), g.wait_for_timeout(300))
                    ev(MARKED) == len(early) or bad.append(f"{plan}: {ev(MARKED)} cards marked on the flop instead of {len(early)}")
                    settled(f"{plan} marked early", True)
                    while s.t._actor() and s.t._actor().id != me and s.t.hand.view(None)["street"] == first: s.passive(); p.push(); g.wait_for_timeout(250)
                    if s.t.hand.view(None)["street"] == first:  # your turn to bet: the number keys pick a size again
                        g.wait_for_timeout(900); g.keyboard.press("2"); g.wait_for_timeout(200); ev(MARKED) == len(early) or bad.append(f"{plan}: a bet size key marks a card"); settled(f"{plan} marked my turn", True)
                    if len(p.sent) != sent: bad.append(f"{plan}: marking sent {p.sent[-1].get('type')}")
                    early = []
                s.passive(); p.push(); g.wait_for_timeout(250)
            g.wait_for_timeout(2500); n = 0
            while s.t.hand and s.t.hand.view(None)["street"] == "draw":
                legal, mine = s.t.hand.legal(), s.t._actor().id == me
                if not mine:
                    if legal["draw_keep"]: settled(f"{plan} other open", plan == "keep"); s.act("draw_keep", keep=n % 2 == 0)
                    else: n += 1; s.act("draw", **[{"cards": [o], "open": True}, {"cards": [o + 1, o + 3, o + 4]}, {"cards": [o + 2], "open": True}, {"cards": []}, {"cards": [*range(o, o + 5)]}][n % 5])
                    p.push(); g.wait_for_timeout(1900)
                    continue
                settled(f"{plan} asked", plan == "keep"); before = {c["card"] for c in next(q for q in s.view()["hand"]["players"] if q["seat"] == 0)["cards"]}
                if g.is_visible(".a.call") or not g.is_visible(".dr"): bad.append(f"{plan}: not the draw buttons")
                ev("!window.__order") and ev(f"window.__cut={o or None!r}".replace("None", "null")) in (o, None) and ev(ORDER); ev("window.__order.clear()")
                pick = {"keep": [1], "swap": [4], "down": [2], "two": [0, 3], "pat": []}[plan]
                for i in pick if plan not in ("two", "down") else []: tap(o + i) if plan in ("keep", "two") else (g.keyboard.press(str(o + i + 1)), g.wait_for_timeout(300))
                fan = [c["code"] for c in ev("[...document.querySelectorAll('.card.mine')].map(e=>({x:e.getBoundingClientRect().x,code:e.code})).sort((a,b)=>a.x-b.x)")]; gone = {fan[o + i] for i in pick}
                if plan in ("keep", "two"): g.screenshot(path=f"{out}/{name}-{game}-draw-{plan}-picked.png")
                want = {"two": "Draw 2", "pat": "Stand pat"}.get(plan, "Draw 1 face up"); t = ev("document.querySelector('.dr span').textContent"); t == want or bad.append(f"{plan}: the button says {t}")
                g.click(".dn") if plan == "down" else g.click(".dr"); g.wait_for_timeout(1700)
                m = p.sent[-1]; now = {c["card"] for c in next(q for q in s.view()["hand"]["players"] if q["seat"] == 0)["cards"]}
                if m.get("action") != "draw" or len(m["cards"]) != len(pick) or before - now != gone or bool(m.get("open")) != (plan in ("keep", "swap")): bad.append(f"{plan}: wrong draw")
                if plan in ("keep", "swap"):
                    settled(f"{plan} open", True); g.is_visible(".keep") or bad.append(f"{plan}: no Keep it")
                    g.click(".keep") if plan == "keep" else g.keyboard.press("2"); g.wait_for_timeout(1900)
                    if p.sent[-1].get("keep") is not (plan == "keep"): bad.append(f"{plan}: wrong answer to the open card")
                settled(f"{plan} drawn", plan == "keep")
                jumbled = ev("[...window.__order]"); jumbled and bad.append(f"{plan}: your hand is out of order for a moment: {len(jumbled)} times")
            g.wait_for_timeout(1500); settled(f"{plan} turn", plan == "keep")
            while s.t.hand: s.passive(); s.t.hand and (p.push(), g.wait_for_timeout(250))
            p.push(); told_all(g); settled(f"{plan} over", plan == "keep"); s.next()
        # marks go with the hand: folded, or over
        for end in ("fold", "over"):
            p.push(); g.wait_for_timeout(4500)
            while s.t.hand.view(None)["street"] in ("preflop", "split"): s.passive(); p.push(); g.wait_for_timeout(250)
            while s.t._actor().id != me: s.passive(); p.push(); g.wait_for_timeout(250)
            g.wait_for_timeout(2500); o and tap(0); tap(o + 1); ev(MARKED) == 1 or bad.append(f"{end}: no mark on your own turn")
            if end == "fold": s.act("fold")
            else:
                s.act("bet", amount=60) if s.t.hand.legal()["check"] else s.passive()
                while s.t.hand: s.act("fold") if s.t._actor().id != me and not s.t.hand.legal()["check"] else s.act("bet", amount=60) if s.t.hand.legal()["check"] else s.passive()
            p.push(); g.wait_for_timeout(2500); ev(MARKED) == 0 or bad.append(f"{end}: the mark stays"); settled(f"mark after {end}", end == "fold")
            while s.t.hand: s.act("draw", cards=[]) if s.t.hand.legal().get("draw") else s.passive()
            s.next()
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"draw {name} {game}", bad


PICKS = {"pineapple": ("discard", "flop", 3), "irish": ("discard", "flop", 4), **{g: ("split", "preflop", len(GAMES[g]["streets"][0][1])) for g in SPLITS}}  # the street on which you pick from your own cards, the one before it, cards dealt


def picks(a):
    """The discard of Crazy Pineapple and Irish and the split of SOHE with everything moving: everybody at the same time. First and last to choose, marked while the betting runs, changed, taken back, by key, by the clock, folded."""
    name, out, game = a
    (street, first, many), bad, count = PICKS[game], [], SPLITS[game].cut if game in SPLITS else game_of(game).recipe.discard
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(game=game); me = s.ids[0]
        mine = lambda: [c["card"] for c in next(q for q in s.view()["hand"]["players"] if q["seat"] == 0)["cards"]]
        fan = lambda: [x[1] for x in sorted(ev("[...document.querySelectorAll('.card.mine')].map(e=>[e.getBoundingClientRect().x,e.code])"))]
        on = lambda: s.t.hand and s.t.hand.view(None)["street"]
        def settled(when, shot=True):
            v = s.view(); look = lambda: ev(SAME, v) + ev(MEASURE, v); found = look()
            if found: g.wait_for_timeout(3000); found = look()
            bad.extend(f"{when}: {x}" for x in found)
            if shot or found: g.screenshot(path=f"{out}/{name}-{game}-pick-{when.replace(' ', '-')}{'-BAD' * bool(found)}.png")
        def tap(i):
            b = ev("[...document.querySelectorAll('.card.mine')].map(e=>e.getBoundingClientRect()).map(r=>[r.x,r.y,r.width,r.height]).sort((a,b)=>a[0]-b[0])")[i]
            x, y = b[0] + b[2] * .3, b[1] + b[3] * .45; g.touchscreen.tap(x, y) if name in PHONES else g.mouse.click(x, y); g.wait_for_timeout(350)
        for n, plan in enumerate(("asked", "marked early", "last", "changed", "key", "clock", "folded")):
            n and s.next(); p.push(); g.wait_for_timeout(4500 if n else 3000)
            if n == 0: settled(f"{many} cards")
            while on() == "preflop" and first != "preflop": s.passive(); p.push(); g.wait_for_timeout(200)
            if plan in ("marked early", "folded"):
                while s.t._actor().id != me: s.passive(); p.push(); g.wait_for_timeout(200)
                g.wait_for_timeout(2500); sent = len(p.sent)
                for i in range(count): tap(i)
                ev(MARKED) == count or bad.append(f"{plan}: {ev(MARKED)} marked"); settled(plan + " before the street", True)
                len(p.sent) == sent or bad.append("marking sent something")
                if plan == "folded":
                    s.act("bet", amount=60) if s.t.hand.legal()["raise"]["kind"] == "bet" else s.passive()
                    while s.t._actor().id != me: s.act("raise", amount=s.t.hand.legal()["raise"]["min"]) if s.t.hand.legal()["raise"] else s.passive()
                    s.act("fold"); p.push(); g.wait_for_timeout(1500)
            while on() == first: s.passive(); p.push(); g.wait_for_timeout(150)
            if plan == "folded":
                g.wait_for_timeout(2500); ev(MARKED) == 0 and not g.is_visible(".dr") or bad.append("folded, and still asked"); settled("folded")
            else:
                g.wait_for_timeout(2600); before, sent = mine(), len(p.sent); at = fan()
                want = {"asked": [at[-1]], "marked early": at[:1], "last": at[1:2], "changed": at[:1], "key": at[2:3], "clock": []}[plan]
                if count > 1: want = {"asked": at[-count:], "marked early": at[:count], "last": at[1:1 + count], "changed": at[2:2 + count], "key": [*at[:count - 1], at[-1]], "clock": []}[plan]
                g.is_visible(".dr") or bad.append(f"{plan}: no button"); full = plan == "marked early"
                g.is_enabled(".dr") == full or bad.append(f"{plan}: the button is {'off' if full else 'on'} with {ev(MARKED)} marked")
                if plan == "asked": settled("asked")
                if plan == "last":  # the others have chosen, and only that is told
                    while s.who() != me: s.passive(); p.push(); g.wait_for_timeout(300)
                    settled("last one")
                if plan == "changed": [tap(at.index(c)) for c in at[-count:]]; [tap(at.index(c)) for c in at[-count:]]
                if plan not in ("clock", "marked early"): [(g.keyboard.press(str(at.index(c) + 1)), g.wait_for_timeout(300)) if plan == "key" else tap(at.index(c)) for c in want]
                if want:
                    set(ev("[...document.querySelectorAll('.card.mine')].filter(e=>e.sel).map(e=>e.code)")) == set(want) or bad.append(f"{plan}: other cards marked")
                    settled(plan + " picked"); g.keyboard.press("c") if plan == "key" else g.click(".dr"); g.wait_for_timeout(600)
                    acts = [m for m in p.sent[sent:] if m["type"] == "act"]
                    if len(acts) != 1 or acts[0]["action"] != street or {before[i] for i in acts[0]["cards"]} != set(want): bad.append(f"{plan}: wrong message {[(m['action'], len(m.get('cards', []))) for m in acts]}")
                    if plan != "last":
                        g.is_visible(".dr") and bad.append(f"{plan}: sent, and the button stays"); ev(MARKED) == count or bad.append(f"{plan}: the chosen cards are not held out"); settled(plan + " waiting")
                        if plan == "asked": p.still(s.view(), 300); ev(MARKED) == count or bad.append("after a reload the page has forgotten the choice")
                        if plan in ("asked", "key"):  # and taken back, while others still choose: marked as before, and the button is there
                            g.wait_for_timeout(1500); sent = len(p.sent); g.keyboard.press("1") if plan == "key" else tap(0); g.wait_for_timeout(500)
                            [m["type"] for m in p.sent[sent:]] == ["take_back"] and me in s.t.passing or bad.append(f"{plan}: not taken back, {[m['type'] for m in p.sent[sent:]]}")
                            ev(MARKED) == count and g.is_visible(".dr") and g.is_enabled(".dr") or bad.append(f"{plan}: taken back, {ev(MARKED)} marked, and no button"); settled(plan + " taken back")
                            g.wait_for_timeout(1200); g.click(".dr"); g.wait_for_timeout(500); me in s.t.passing and bad.append(f"{plan}: not chosen again")
                else:
                    tap(0); p.catch_up()
                    for _ in range(8):
                        if s.t.passing: s.now = max(s.now, s.t.next_event(s.now)) + .01; s.t.tick(s.now)
                    s.t.passing and bad.append("the clock did not end it"); p.push()
                while on() == street: s.passive(); p.push(); g.wait_for_timeout(250)
                g.wait_for_timeout(1800); settled(plan + " done"); ev(MARKED) == 0 or bad.append(f"{plan}: a mark stays"); g.is_visible(".dr") and bad.append(f"{plan}: the button stays")
                len(fan()) == (2 if street == "discard" else many) or bad.append(f"{plan}: {len(fan())} cards left")
                set(want) & set(fan()) and street == "discard" and bad.append(f"{plan}: the card is still there")
                g.wait_for_timeout(1800); settled(plan + " next street", plan == "asked")
            while s.t.hand: s.passive(); s.t.hand and (p.push(), g.wait_for_timeout(250))
            p.push(); told_all(g); settled(plan + " over", n < 2)
            if plan == "clock": s.t.command(me, {"type": "sit_in"}, s.now)
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"picks {name} {game}", bad


def passes(a):
    """Omaha 49 Pass with everything moving: three, two and one card to whoever is this hand's number of places over, by tap, by key and by the clock, marked before, first and last to choose, after a reload and after a fold."""
    name, out, _ = a
    bad, need = [], lambda ok, what: ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        s = p.sim = Sim(game="pass49"); me = s.ids[0]
        far = lambda n: setattr(s.t, "hand", Hand.load(s.t.hand.dump() | {"places": n}))  # as chance might have it
        def whom(n, when):  # the button and the mark say who gets them
            to = s.t.people[s.t.dealt[s.t.hand.next_to(0)]].name; said, marks = g.inner_text(".dr span"), ev("[...document.querySelectorAll('#table .seat')].filter(e=>e.querySelector('.drew').textContent.match(/^(Gets|Swap) /)).map(e=>[e.querySelector('.n').textContent,e.querySelector('.drew').textContent])")
            need(said == f"Pass {n} to {to}", f"{when}: the button says {said!r}, not to {to}"); need([m[1] for m in marks] in ([f"Gets {n}"], [f"Swap {n}"]) and (marks[0][0] == to or marks[0][0] in ("Ready", "All in") or to.startswith(marks[0][0].rstrip("\u2026"))), f"{when}: marked is {marks}, not {to}")
            need(ev("(()=>{const b=document.querySelector('.dr'),r=document.createRange();r.selectNodeContents(b);const R=r.getBoundingClientRect(),B=b.getBoundingClientRect();return R.left>=B.left&&R.right<=B.right&&R.top>=B.top&&R.bottom<=B.bottom})()"), f"{when}: the words leave the button")
            return to
        def back():  # whose cards come to you
            L = [q["seat"] for q in s.t.hand.view(None)["players"] if not q["folded"]]; return s.t.people[s.t.dealt[next(x for x in L if s.t.hand.next_to(x) == 0)]].name
        far(2)
        mine = lambda: [c["card"] for c in next(q for q in s.view()["hand"]["players"] if q["seat"] == 0)["cards"]]
        fan = lambda: [x[1] for x in sorted(ev("[...document.querySelectorAll('.card.mine')].map(e=>[e.getBoundingClientRect().x,e.code])"))]
        street = lambda: s.t.hand and s.t.hand.view(None)["street"]
        high = lambda L: sorted(L, key=lambda c: (-"23456789TJQKA".index(c[0]), c[1]))
        def settled(when, shot=True):
            v = s.view(); look = lambda: ev(SAME, v) + ev(MEASURE, v); found = look()
            if found: g.wait_for_timeout(3000); found = look()
            bad.extend(f"{when}: {x}" for x in found)
            if shot or found: g.screenshot(path=f"{out}/{name}-pass49-{when.replace(' ', '-')}{'-BAD' * bool(found)}.png")
        def tap(i):
            b = sorted(ev("[...document.querySelectorAll('.card.mine')].map(e=>e.getBoundingClientRect()).map(r=>[r.x,r.y,r.width,r.height])"))[i]
            x, y = b[0] + b[2] * .3, b[1] + b[3] * .45; g.touchscreen.tap(x, y) if name in PHONES else g.mouse.click(x, y); g.wait_for_timeout(350)
        def to_pass(n):  # the street with the nth pass, everybody still to choose
            while street() != ("first pass", "second pass", "third pass")[n]: s.passive(); p.push(); g.wait_for_timeout(150)
            g.wait_for_timeout(2600)
        def others():
            while s.t.passing and s.who() != me: s.passive(); p.push(); g.wait_for_timeout(200)
        def moved(when, gave, before, shot=True):  # just sent, or the last one has: the cards are on their way
            g.wait_for_timeout(420); shot and g.screenshot(path=f"{out}/{name}-pass49-{when}-on-the-way.png")
            seen = [fan() for _ in range(6) if g.wait_for_timeout(120) is None]
            for f in seen: need(f == high(f) or None in f, f"{when}: cards out of order for a moment")
            now, came, words = mine(), ev("document.querySelector('.msg')?.textContent||''"), "document.querySelector('.msg')?.textContent||''"
            need(came == f"{len(gave)} from {giver}", f"{when}: they came from {giver}, told {came!r}")
            need(len(now) == 5 and not set(now) & set(gave) and set(before) - set(gave) < set(now), f"{when}: not the right cards moved")
            shot and g.screenshot(path=f"{out}/{name}-pass49-{when}-after.png")
            g.wait_for_timeout(1500); note = ev(words); need(fan() == high(mine()), f"{when}: the hand is not in order"); need(ev(MARKED) == 0, f"{when}: a mark stays"); need(f"to {to}" in note, f"{when}: told {note!r}, not to {to}"); need(not ev("[...document.querySelectorAll('.drew')].some(e=>/^(Gets|Swap|Passes)/.test(e.textContent))"), f"{when}: somebody is still marked"); need(not g.is_visible(".dr"), f"{when}: the button stays")
        acts = lambda: [m for m in p.sent if m["type"] == "act"]
        p.push(); g.wait_for_timeout(4000); settled("dealt", False)
        # first to choose, by tap
        to_pass(0); had = mine(); at = fan(); need(g.is_visible(".dr") and not g.is_enabled(".dr") and g.inner_text(".dr").startswith("Pass 3"), "no button Pass 3, or it is on with nothing marked"); to, giver = whom(3, "first"), back(); settled("choose")
        for i in (0, 2, 4): tap(i)
        need(g.is_enabled(".dr"), "three marked and the button is off"); tap(1); need(ev(MARKED) == 3, "a fourth card can be marked"); tap(1); tap(0)
        need(ev(MARKED) == 3, f"{ev(MARKED)} marked, not three"); gave = ev("[...document.querySelectorAll('.card.mine')].filter(e=>e.sel).map(e=>e.code)"); settled("picked")
        g.click(".dr"); g.wait_for_timeout(700); m = acts()
        need(len(m) == 1 and m[0]["action"] == "pass" and {had[i] for i in m[0]["cards"]} == set(gave), "a wrong message"); need(not g.is_visible(".dr") and ev(MARKED) == 3, "sent, but the cards are not held out, or the button stays"); settled("sent")
        p.still(s.view(), 300); need(ev(MARKED) == 3 and not g.is_visible(".dr"), "after a reload the page has forgotten the choice"); settled("sent and reloaded", False)
        while len(s.t.passing) > 1: s.passive(); p.push(); g.wait_for_timeout(200)
        settled("one is missing"); s.passive(); p.push(); moved("first", gave, had); settled("after the first pass", False)
        # the last to choose, by key, marked while the betting was on
        while street() == "flop" and s.who() != me: s.passive(); p.push(); g.wait_for_timeout(900)
        g.wait_for_timeout(1500); at, sent = fan(), len(acts()); tap(1); tap(3); need(ev(MARKED) == 2 and len(acts()) == sent, "marked ahead: nothing marked, or something sent"); settled("marked ahead")
        to_pass(1); others(); g.wait_for_timeout(300); had = mine(); need(g.is_enabled(".dr") and g.inner_text(".dr").startswith("Pass 2"), "marked ahead, but no button Pass 2"); to, giver = whom(2, "second"), back(); settled("last to choose")
        g.keyboard.press("2"); g.wait_for_timeout(200); g.keyboard.press("1"); g.wait_for_timeout(300); g.keyboard.press("c"); moved("second", [at[0], at[3]], had)
        # the clock
        to_pass(2); others(); had = mine(); tap(0); p.catch_up()
        for _ in range(3):
            if s.t.passing: s.now = max(s.now, s.t.next_event(s.now)) + .01; s.t.tick(s.now)
        need(not s.t.passing, "the clock did not end the pass"); p.push(); g.wait_for_timeout(2600); need(len(set(had) & set(mine())) == 4 and fan() == high(mine()), "by the clock: not one card moved")
        while s.t.hand: s.passive(); p.push(); g.wait_for_timeout(500)
        g.wait_for_timeout(2500); g.screenshot(path=f"{out}/{name}-pass49-showdown.png"); told_all(g); settled("over")
        s.t.command(me, {"type": "sit_in"}, s.now)
        # folded: not asked, and the others go on
        s.next(); p.push(); g.wait_for_timeout(4000)
        while s.who() != me: s.act("raise", amount=s.t.hand.legal()["raise"]["min"]) if s.t.hand.legal()["raise"] else s.passive(); p.push(); g.wait_for_timeout(200)
        s.act("fold"); p.push(); g.wait_for_timeout(1200); to_pass(0); need(not g.is_visible(".dr") and ev(MARKED) == 0, "folded, and still asked"); settled("folded")
        others(); g.wait_for_timeout(2500); settled("folded and passed", False)
        # all in with two passes to come
        n = s.version; s = p.sim = Sim(game="pass49"); s.version = n; me = s.ids[0]  # everybody with the same again, so there is one pot
        far(5); p.push(); g.wait_for_timeout(4000)
        while street() == "preflop" and s.t.hand: q = s.t.hand.legal(); s.act("raise", amount=q["raise"]["max"]) if q["raise"] else s.passive(); p.push(); g.wait_for_timeout(200)
        g.wait_for_timeout(2500); whom(3, "the longest name, the other way round"); settled("long name")
        while s.t.passing: s.passive()
        p.push(); g.wait_for_timeout(1500)
        while s.t.hand: s.t.tick(s.now) if not s.t.passing else [s.passive() for _ in s.t.hand.to_pass]; p.push(); g.wait_for_timeout(1500)
        told_all(g); settled("all in over", False)
        # who got mine folds before the next pass: said once, and the button has the new name
        n = s.version; s = p.sim = Sim(game="pass49"); s.version = n + 100; me = s.ids[0]; far(1); to_pass(0); old = s.t.people[s.t.dealt[s.t.hand.next_to(0)]]
        while s.t.passing: s.passive()
        p.push(); g.wait_for_timeout(2500)
        while street() == "flop":
            if s.who() == old.id and not s.t.hand.legal()["raise"]: s.passive()
            elif s.who() == old.id: s.act("fold")
            else: s.act("bet", amount=60) if s.t.hand.legal()["raise"] and s.t.hand.legal()["raise"]["kind"] == "bet" else s.passive()
            p.push(); g.wait_for_timeout(150)
        g.wait_for_timeout(1500); text = ev("document.querySelector('.msg').textContent"); to = s.t.people[s.t.dealt[s.t.hand.next_to(0)]].name
        need(old.name != to and text == f"{old.name} folded, you pass to {to}", f"{old.name} folded, {to} gets them, and told is {text!r}"); settled("another one gets them"); g.wait_for_timeout(3500)
        need("Pick 2" in ev("document.querySelector('.msg').textContent"), "after it the question"); p.push(); g.wait_for_timeout(300); need("folded" not in ev("document.querySelector('.msg').textContent"), "said twice")
        # the two marks at every seat, with the longest name, and one that says both
        for when, n, places, gone in (("from the long name", 6, 1, 0), ("swap with the top", 6, 3, 0), ("from the top", 6, 2, 1), ("from the top right", 6, 2, 0), ("heads up", 2, 1, 0)):
            v = s.version; s = p.sim = Sim(n, "pass49"); s.version = v + 100; far(places)
            while street() == "preflop": s.act("fold") if gone and s.who() == s.ids[5] and s.t.hand.legal()["fold"] else s.passive()
            p.still(s.view()); g.wait_for_timeout(300); settled(when); marks = ev("[...document.querySelectorAll('.drew')].map(e=>e.textContent).filter(Boolean)")
            need(sorted(marks) == (["Swap 3"] if s.t.hand.next_to(s.t.hand.next_to(0)) == 0 else ["Gets 3", "Passes you 3"]), f"{when}: marked is {marks}")
            if when != "from the long name": continue
            while len(s.t.passing) > 1: s.passive()
            p.still(s.view()); s.passive(); p.push(); g.wait_for_timeout(1700); need(ev("document.querySelector('.msg').textContent") == f"3 from {NAMES[5]}", "the longest name did not pass"); settled("it came from the long name")
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"passes {name}", bad


def felt(a):
    """The name of the game printed on the cloth: right in every game, readable on every felt in every colour, white for the hand in which the game changes."""
    name, out, _ = a
    bad = []
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        color = "getComputedStyle(document.querySelector('.mark span')).color"
        s = Sim(game="plo")
        p.still(s.view()); quiet = ev(color)
        for k, game in enumerate(("nlhe", "pineapple", Two("plo"), *PARTS), 1):
            s = Sim(game=game, now=s.now + 100, auction=True); s.version = 1000 * k
            v = s.view(); p.give(v); g.wait_for_timeout(1500)
            if ev(color) != "rgb(255, 255, 255)": bad.append(f"{game}: a new game is not shown in white: {ev(color)}")
            if game == "omahajack": g.screenshot(path=f"{out}/{name}-felt-new-game.png")
            g.wait_for_timeout(4200)
            if not s.t.hand.auction: bad += [f"{game}: {x}" for x in ev(SAME, v) + ev(MEASURE, v)]  # here the bids have only begun: their own checks look at that
            while s.t.hand: s.passive()
            s.next(); s.version += 1; p.give(s.view()); g.wait_for_timeout(2500)
            if ev(color) != quiet: bad.append(f"{game}: the name is not quiet again in the next hand: {ev(color)}")
        for cloth, colour, ratio in ev(CONTRAST):
            if ratio < 3: bad.append(f"{cloth} in {colour}: the name is hard to read, contrast {ratio:.1f}")
        g.screenshot(path=f"{out}/{name}-felt.png")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"felt {name}", bad


def money(a):
    """A table with cents from the first page on: what is typed, what is sent, and every place that says an amount."""
    name, out = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name, status="none", seated=False)
        g, ev = p.g, p.g.evaluate
        shot = lambda label: g.screenshot(path=f"{out}/{name}-cents-{label}.png")
        made = []
        def create(route):
            made.append(json.loads(route.request.post_data)); route.fulfill(status=429, json={"error": "slow_down"})
        g.route("**/api/tables", create)
        g.goto("http://table.test/"); g.wait_for_selector("#start"); g.click("#open"); g.get_by_role("button", name="Other").click()
        g.fill("#create [name=name]", "Maya"); g.fill("#create [name=pin]", "123456")
        need(g.input_value("#create [name=stack]") == "1,000", "a new table does not start with 1,000")
        g.fill("#create [name=small]", "0.10"); g.fill("#create [name=big]", "0.20")
        need(g.input_value("#create [name=stack]") == "20", "0.10/0.20 does not start with 20 but " + g.input_value("#create [name=stack]")); shot("create")
        g.click("#create .btn.red"); g.wait_for_timeout(200)
        need(made and made[-1]["stakes"] == {"small_blind": 10, "big_blind": 20} and made[-1]["stack"] == 2000 and made[-1].get("cents") is True, f"0.10 and 0.20 send {made[-1:]}")
        g.fill("#create [name=stack]", "12.5"); g.fill("#create [name=small]", ".25"); g.fill("#create [name=big]", ".5"); g.click("#create .btn.red"); g.wait_for_timeout(200)
        need(made[-1]["stack"] == 1250 and made[-1]["stakes"] == {"small_blind": 25, "big_blind": 50}, f"12.5, .25 and .5 send {made[-1:]}")
        g.fill("#create [name=stack]", "1,000"); g.fill("#create [name=small]", "5"); g.fill("#create [name=big]", "10"); g.click("#create .btn.red"); g.wait_for_timeout(200)
        need(made[-1]["stack"] == 1000 and made[-1]["stakes"]["big_blind"] == 10 and "cents" not in made[-1], f"whole blinds send {made[-1:]}")
        n = len(made); g.fill("#create [name=small]", "0.125"); g.click("#create .btn.red"); g.wait_for_timeout(200); need(len(made) == n, "0.125 is taken for an amount")
        p.b.close()

        p = Browser(pw, name)
        g, ev, phone = p.g, p.g.evaluate, name in PHONES
        shot = lambda label: g.screenshot(path=f"{out}/{name}-cents-{label}.png")
        text = lambda q: ev("q=>document.querySelector(q)?.textContent||''", q)
        s = p.sim = Sim(stacks=[123475, 5020, 2000, 99999, 1234, 40050], blinds=(25, 50), cents=True)
        while s.t._actor().id != s.ids[0]: s.passive()
        p.still(s.view()); g.wait_for_timeout(450); shot("my-turn")
        need("0.25/0.50" in text("#game"), "the top bar says " + text("#game")); need(text(".a.call span") == "Call 0.50", "the call button says " + text(".a.call span"))
        if phone: g.click(".a.raise"); g.wait_for_timeout(120)
        for typed, want, sent in (("2.35", "2.35", 235), ("7", "7", 700), ("1,000.5", "1,000.50", 100050), ("3.555", "1,000.50", 100050)):
            g.click(".amount"); g.fill(".exact", typed); g.click("dialog.type .big"); g.wait_for_timeout(80)
            need(text(".amount") == want, f"{typed} as an exact amount shows {text('.amount')}")
        g.click(".amount"); need(g.input_value(".exact") == "1,000.50" and ev("document.querySelector('.exact').inputMode") == "decimal", "the exact amount opens with " + g.input_value(".exact")); g.fill(".exact", "2.35"); g.click("dialog.type .big"); g.wait_for_timeout(100); shot("sizing")
        shown = ev("[...document.querySelectorAll('.p')].map(b=>+b.dataset.v)"); need(all(v % 1 == 0 for v in shown), f"bet sizes are not whole hundredths: {shown}")
        g.click(".a.raise"); g.wait_for_timeout(100); need(p.sent[-1].get("amount") == 235, f"a raise to 2.35 sends {p.sent[-1:]}")
        while s.t.hand: s.act("fold")
        p.push(); g.wait_for_timeout(2600)
        for key, label in (("l", "ledger"), ("e", "log"), ("s", "settings"), ("p", "players")):
            g.keyboard.press(key); g.wait_for_timeout(450); shot(label)
            wide = ev("()=>{const v=document.querySelector('.view:not([hidden])');return v.scrollWidth>v.clientWidth+1}"); need(not wide, f"{label} is wider than its panel")
            if label == "ledger":
                rows = ev("[...document.querySelectorAll('#view-ledger tbody tr')].filter(r=>r.children.length>1).map(r=>[...r.children].map(c=>c.textContent))"); v = s.view()["ledger"]
                want = [[x["name"], f"{x['bought_in'] / 100:,.2f}".removesuffix(".00"), f"{x['stack'] / 100:,.2f}".removesuffix(".00")] for x in sorted(v, key=lambda x: -x["net"])]
                need(sorted(r[:3] for r in rows) == sorted(want), f"the ledger says {rows}")
                g.click("#view-ledger button:has-text('Settle up')"); g.wait_for_timeout(200); shot("settle"); t = text("dialog[open] ul"); need(re.search(r"pays \w+0\.\d\d", t), "settle up says " + t); g.click("dialog[open] .btn:has-text('Close')")
                g.click("#view-ledger button:has-text('Add chips')"); g.wait_for_timeout(150); need("+50" in text("dialog[open] .quicks"), "the usual buy-in is " + text("dialog[open] .quicks")); g.fill("dialog[open] input", "10.25"); shot("rebuy")
                g.click("dialog[open] .btn.white"); g.wait_for_timeout(150); need(p.sent[-1].get("amount") == 1025, f"a rebuy of 10.25 sends {p.sent[-1:]}")
            if label == "log": t = text("#view-log .log"); need("joined with 50.20" in t and "rebought 10.25" in t and "\u00a4" not in t, "the log says " + t[-300:])
            if label == "settings":
                p.setting("Blinds"); blinds = ev("[...document.querySelectorAll('#set-form input[inputmode=decimal]')].filter(i=>i.checkVisibility()).map(i=>i.value)"); need(blinds == ["0.25", "0.50"], f"the settings show blinds of {blinds}"); shot("blinds")
                g.keyboard.press("p"); flip = g.locator(".quickrow").get_by_role("button", name="Flip"); flip.click(); g.wait_for_timeout(300); flips = ev(FLIPS); need(flips[:3] == ["2.50", "12.50", "25"], f"flips of {flips}"); g.keyboard.type("0.1"); g.keyboard.type("5"); shot("flip"); g.keyboard.press("Enter"); g.wait_for_timeout(200); need(p.sent[-1].get("amount") == 15, f"a flip for 0.15 sends {p.sent[-1:]}"); flip.is_visible() or g.keyboard.press("p"); g.wait_for_timeout(500); flip.click(); g.locator("dialog[open]").get_by_role("button", name="Call it off").click(); g.wait_for_timeout(200)
            g.keyboard.press("Escape"); g.wait_for_timeout(300)
        g.keyboard.press("h"); g.wait_for_timeout(500); shot("hands")
        if phone: g.click("#review li button"); g.wait_for_timeout(300); shot("hand")
        t = text("#review"); need("0.25/0.50" in t, "the hand history has no blinds with cents: " + t[:200]); need(not re.search(r"\d\.\d(?!\d)", t), "a single decimal in the history")
        g.keyboard.press("Escape"); g.wait_for_timeout(200)
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"money {name}", bad


def straddles(a):
    """The switch, the host's box, the first bets over a straddle, and the hand read again afterwards."""
    name, out = a
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev, phone = p.g, p.g.evaluate, name in PHONES
        shot = lambda label: g.screenshot(path=f"{out}/{name}-straddle-{label}.png")
        box = p.switch
        def settings(): p.setting(part="You"); g.wait_for_timeout(100)
        s = p.sim = Sim(); p.still(s.view()); settings()
        need(not box("Straddle when I can").is_visible(), "the switch is there while the host has straddles off")
        p.setting(); box("Straddles").click(); g.wait_for_timeout(200); shot("host")
        need(p.sent[-1].get("straddle") is True, f"the host's box sends {p.sent[-1:]}"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        s = p.sim = Sim(straddle=True); s.version = 100; s.t.command(s.ids[0], {"type": "straddle", "on": False}, s.now); p.still(s.view()); settings()
        need(box("Straddle when I can").is_visible() and not box("Straddle when I can").locator("input").is_checked(), "no switch, or on although it is off")
        box("Straddle when I can").click(); g.wait_for_timeout(200)
        need(p.sent[-1].get("type") == "straddle" and p.sent[-1].get("on") is True, f"the switch sends {p.sent[-1:]}")
        p.still(s.view()); need(box("Straddle when I can").locator("input").is_checked(), "the switch does not stay on"); box("Straddle when I can").scroll_into_view_if_needed(); g.wait_for_timeout(200); shot("switch"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        for cents in (False, True):
            s = p.sim = Sim(straddle=True, cents=cents, blinds=(25, 50) if cents else (10, 20), stacks=[123475] * 6 if cents else None); s.version = 300 if cents else 200; big = 50 if cents else 20
            while s.t._actor().id != s.ids[0]: s.passive()
            v = s.view(); p.still(v); g.wait_for_timeout(450); shot("cents" if cents else "my-turn")
            bad += [f"{'cents ' * cents}{x}" for x in ev(MEASURE, v) + ev(SAME, v)]
            if phone: g.click(".a.raise"); g.wait_for_timeout(150)
            got = ev("[...document.querySelectorAll('.p')].map(b=>[b.firstChild.textContent,+b.dataset.v])"); need(got[:4] == [["Min", 4 * big], ["2.5x", 5 * big], ["3x", 6 * big], ["4x", 8 * big]], f"bet sizes over a straddle: {got}")
            shot("sizes")
            while s.t.hand: s.act("fold")
        # dealt while looking: the chips go in, and the plate says what they are
        s.next(); p.push(); seen = []
        for _ in range(40): seen += ev("[...document.querySelectorAll('#table .seat .n')].map(e=>e.textContent)"); g.wait_for_timeout(50)
        need("Straddle" in seen, "no plate says Straddle"); g.wait_for_timeout(3000); v = s.view(); p.still(v); bad += ev(SAME, v)
        while s.t.hand: s.act("fold")
        p.push(); g.wait_for_timeout(2600); g.keyboard.press("h"); g.wait_for_timeout(500)
        if phone: g.click("#review li button"); g.wait_for_timeout(300)
        need(" straddles 1" in g.locator("#review").inner_text(), "the hand read again does not say who straddled"); shot("again"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        g.keyboard.press("w"); g.wait_for_timeout(300); g.click("dialog[open] summary:has-text('Straddle')"); g.wait_for_timeout(200); shot("rules")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"straddles {name}", bad


# The words of the result against every card, plate, mark and button.
UNDER = """()=>{const said=[],w=document.createTreeWalker(document.querySelector('.msg.on span')||document.createElement('i'),4),E=new Set();while(w.nextNode()){const d=document.createRange();d.selectNodeContents(w.currentNode);said.push(...d.getClientRects())}
  for(const e of document.querySelectorAll('.card,.seat .plate,.side,.net,.stake:not(.off),.dealer,.mark span,.bar button')){const r=e.getBoundingClientRect();if(r.width&&(e.innerHTML||e.className=='dealer')&&said.some(m=>Math.min(r.right,m.right)-Math.max(r.left,m.left)>1&&Math.min(r.bottom,m.bottom)-Math.max(r.top,m.top)>2))E.add('the words of the result and '+(e.className||e.tagName))}return[...E]}"""


def sides(a):
    """The side games: the host's form, the marks, a bounty card shown after a fold, who pays for a round, the rules, and the hand read again."""
    name, out, cents = a
    bad, cost = [], (dict(bounty_card=250, side_amount=1050) if cents else dict(bounty_card=50, side_amount=100))
    def need(ok, what): ok or bad.append(what)
    label = "sides-cents" if cents else "sides"
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev, phone = p.g, p.g.evaluate, name in PHONES or name == "low-phone"
        shot = lambda what: g.screenshot(path=f"{out}/{name}-{label}-{what}.png")
        text = lambda q: ev("q=>(document.querySelector(q)?.textContent||'').replaceAll('\u2060','')", q)
        marks = lambda: ev("[...document.querySelectorAll('.side')].map(e=>e.title)")
        kw = dict(cents=cents, blinds=(25, 50) if cents else (10, 20), stacks=[123475] * 6 if cents else [5000] * 6)
        # The form of the host.
        s = p.sim = Sim(**kw); p.still(s.view()); need(not any(marks()), f"marks without a side game: {marks()}")
        p.setting("Extras"); g.locator("#set-form .seg label:has-text('Squid')").first.click(); g.get_by_label("Per squid").fill("")
        p.save(); need("how many chips" in g.locator("#set-form").inner_text(), "a side game without an amount is sent")
        g.get_by_label("Per squid").fill("10.5" if cents else "100"); g.get_by_label("Squids in a round").select_option("12"); need(f"At most {'126' if cents else '1,200'} each, from the stack first" in g.locator("#set-form").inner_text(), "the form does not say the most you can lose"); g.locator("#set-form .btn.white").scroll_into_view_if_needed(); shot("host")
        p.save(); need({k: v for k, v in p.sent[-1].items() if k not in ("id", "key", "type")} == {"side_amount": cost["side_amount"], "side": "squid", "squids": 12}, f"the form sends {p.sent[-1:]}")
        g.keyboard.press("Escape"); g.wait_for_timeout(300)
        for n, kind in enumerate(("stand", "squid"), 1):
            s = p.sim = Sim(**kw, sides={**cost, "side": kind}); s.version = 1000 * n
            people = s.t.round["people"]
            for i, won in enumerate((0, 1, 12, 0, 2, 3)): people[s.ids[i]] = won
            if kind == "squid": s.t.round.update(total=24, remain=6, need=24 * s.t.side_amount)
            while s.t._actor().id != s.ids[0]: s.passive()
            v = s.view(); p.still(v); g.wait_for_timeout(500); told = text("#game small"); need(told.startswith(("Stand-up" if kind == "stand" else "Squid") + ", bounty card"), "under the name of the game it says " + told); shot(kind)
            need(sorted(x.split(".")[0] for x in marks() if x) == (["Still standing"] * 2 if kind == "stand" else ["1 squid", "12 squids", "2 squids", "3 squids", "No squid yet", "No squid yet"]), f"{kind} marks: {marks()}"); need(ev("document.querySelectorAll('.side.last').length") == 2, f"{kind}: the last two are not marked"); need(ev("!document.querySelector('.stake').classList.contains('off')") == (kind == "squid"), f"{kind}: the squid beside the pot")
            bad += [f"{kind}: {x}" for x in ev(MEASURE, v) + ev(SAME, v)]
            hit = ev("""()=>{const R=e=>e.getBoundingClientRect(),on=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1,bad=[];
              for(const m of document.querySelectorAll('.side,.stake:not(.off)'))if(m.innerHTML){const r=R(m);if(r.left<0||r.right>innerWidth)bad.push('a mark leaves the screen');
                for(const x of document.querySelectorAll('.card,.chips .amt,.chips .pile,.dealer,.st,.pot span,.a,.made'))if(x.offsetParent&&x.textContent+x.innerHTML&&getComputedStyle(x).visibility!='hidden'&&on(r,R(x)))bad.push('a mark over '+(x.className||x.tagName))}return [...new Set(bad)]}""")
            bad += [f"{kind}: {x}" for x in hit]
            need(kind != "squid" or text(".stake") == "6 left", "the squids left: " + text(".stake"))
            # Four of six have won; now one of the last two does.
            for i in range(6): people[s.ids[i]] = 0 if i in (0, 3) else 2
            seat = s.t.people[s.ids[3]].seat
            while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[3] else s.passive()
            p.push(); g.wait_for_timeout(5200)
            lines = s.t.history[-1]["pays"]; need(len(lines) == 1 and lines[0]["person"] == s.ids[0], f"{kind}: the round did not end")
            told = text(".msg"); need(told.startswith("You are the last one standing: pay" if kind == "stand" else "You have no squid: pay"), f"{kind}: the table says {told}"); shot(kind + "-paid")
            v = s.view(); bad += [f"{kind} paid: {x}" for x in ev(SAME, v)]; need(sorted(x for x in marks() if x) == ([] if kind == "stand" else ["1 squid"] + ["2 squids"] * 4), f"marks after the round: {marks()}")
            box = ev("()=>{const r=document.querySelector('.msg span').getBoundingClientRect();return[r.left,r.right,innerWidth]}"); need(box[0] >= 0 and box[1] <= box[2], f"{kind}: the line leaves the screen {box}")
        # A bounty nobody saw.
        s.next(); s.t.named = None
        while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[0] else s.passive()
        mine = s.view()["hand"]["players"]; card = next(q for q in mine if q["person"] == s.ids[0])["cards"][0]["card"]
        for i in s.ids[1:]:  # they have too little, so all five pay a part from their bankrolls at once
            q = s.t.people[i]; q.bought_in += cost["bounty_card"] * 2 // 5 - q.stack; q.stack = cost["bounty_card"] * 2 // 5
        s.t.named = s.t.history[-1]["bounty_card"] = s.t.own[s.ids[0]]["bounty_card"] = card; s.t.owed_card = {"person": s.ids[0], "amount": cost["bounty_card"]}; p.push(); g.wait_for_timeout(4200)
        need(s.t.people[s.ids[0]].seat in {w["seat"] for w in s.t.history[-1]["wins"]}, "the fold did not leave the pot to you")
        need(text(".show").startswith("Show ") and "cards" not in text(".show") and g.locator(".show").is_visible(), "no button to show the bounty card: " + text(".show")); shot("offer")
        bad += [f"offer: {x}" for x in ev(MEASURE, s.view())]
        s.now += 4.5  # as long as the page has shown the hand
        g.click(".show"); g.wait_for_timeout(200); need(p.sent[-1].get("type") == "show" and len(p.sent[-1].get("cards")) == 1, f"the button sends {p.sent[-1:]}")
        need(len(s.t.history[-1]["pays"]) == 1, "showing pays nothing"); g.wait_for_timeout(1500)
        told = text(".msg"); need(told.startswith("You win with the bounty card") and "from bankrolls" in told, "after showing the table says " + told); shot("bounty"); bad += [f"bounty: {x}" for x in ev(SAME, s.view()) if "face up" not in x]  # your other card stays open for you alone
        owed = ev("""()=>[...document.querySelectorAll('.debt')].filter(e=>e.textContent).map(e=>{const r=e.getBoundingClientRect();return[e.textContent,r.left>=-1&&r.right<=innerWidth+1&&r.width>40]})"""); need(owed == [["Bankroll \u2212" + ("1.50" if cents else "30"), True]] * 5, f"what came from the bankrolls: {owed}")
        g.keyboard.press("h"); g.wait_for_timeout(500); shot("hands")
        if phone or name == "sideways": g.click("#review li button", timeout=3000); g.wait_for_timeout(300)
        g.locator("#review button:has-text('End')").first.click(); g.wait_for_timeout(200)
        need("You win with the bounty card" in g.locator("#review").inner_text().replace("\u2060", ""), "the hand read again says nothing of the bounty"); shot("again"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        g.keyboard.press("w"); g.wait_for_timeout(300); g.click("dialog[open] summary:has-text('Squid')"); g.wait_for_timeout(200); shot("rules")
        need(("Squid, 10.50" if cents else "Squid, 100") in g.locator("dialog[open]").inner_text(), "the rules do not say what it costs"); need("more than half of the main pot to get it" in g.locator("dialog[open]").inner_text(), "the rules do not say when a hand is won"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        # Nobody has more than half of the main pot (in stand-up: all who still stand won as much), or somebody does, if possible without all of it: the line below the result says the first. "Scoops" is for who has everything.
        for n, (game, kind, deep) in enumerate([("nlhe", "squid", False), ("plo", "stand", False), ("sohe", "squid", True), (Two("plo"), "stand", True), (Two("plo"), "squid", False), ("tictacbacc", "squid", True), ("drawmabacc", "stand", True), ("drawmabacc", "squid", True)][:3 if cents else None]):
            for won in (False, True)[:1 + n % 2]:
                for seed in range(400):
                    more = {} if deep else dict(stacks=[x * (100 if cents else 1) for x in (2000, 700, 500, 2600, 1500, 1000)]); rnd = random.Random(seed)
                    s = Sim(**{**kw, **more}, game=game, sides={"side": kind, "side_amount": 1}, now=1_000_000.0 + seed)
                    while s.t.hand:
                        before, q = s.view(), s.t.hand.legal()
                        if q.get("raise") and not deep and rnd.random() < .6: s.act(q["raise"]["kind"], amount=q["raise"]["max"])
                        elif q.get("call") and rnd.random() < .3: s.act("fold")
                        else: s.passive()
                    wins = s.t.history[-1]["wins"]
                    scoop = len({w["seat"] for w in wins}) == 1
                    if s.t.next_at and wins[0]["hand"] and ((w := s.t.history[-1]["winner"]) and (len(w["most"]) == 1 if kind == "stand" else w["seat"] is not None)) == won and not scoop: break
                p.sim = s  # without the wait for a rebuy, which is told in the place of the result
                at = 10_000 * (2 * n + won + 1); s.version = at; before = {**before, "version": at - 1}; s.t.next_at += 120; line = {"squid": "No majority, the squid stays", "stand": "A tie, nobody sits down"}[kind]; says = not won and (kind == "squid" or n == 3)
                if says and kind == "stand": s.t.round["people"] = {pid: int(s.t.people[pid].seat not in s.t.history[-1]["winner"]["most"]) for pid in s.t.round["people"]}  # as if only these had been standing
                what = f"{'won' if won else 'shared'} {game} {kind}"
                p.still(before); g.wait_for_timeout(200); p.catch_up(); p.give({**s.view(), "rebuy_wait": None}); result = lambda: ev("document.querySelector('.msg.on span')?.innerText||''")
                try: g.wait_for_function("()=>document.querySelector('#table .seat.win')", timeout=25000)
                except Exception: bad.append(what + ": the end never came")
                g.wait_for_timeout(1500); told, v = result(), {**s.view(), "rebuy_wait": None}; found = [x for x in ev(MEASURE, v) if "result" not in x] + ev(SAME, v) + ev(UNDER); bad += [f"{what}: {x}" for x in found]; shot(what.replace(" ", "-"))
                need((line in told) == says, f"{what}: the table says {told}")
                if any(w["half"] or w.get("run") for w in wins): need(("scoop" in told) == scoop, f"{what}: the result is {told}")
                need(ev("!document.querySelector('.stake').classList.contains('off')") == (kind == "squid" and not won), f"{what}: the squid beside the pot")
                p.still(v); g.wait_for_timeout(200); need(result() == told, f"{what}: a page that comes later says {result()}, not {told}")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"{label} {name}", bad


# The bounty card and the marks of a streak against everything they must not touch.
CLEAR = r"""()=>{const R=e=>e.getBoundingClientRect(),bad=new Set(),on=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1,text=e=>{const d=document.createRange();d.selectNodeContents(e);return d.getBoundingClientRect()};
  const all=[...document.querySelectorAll('.card,.slot,.chips .amt,.chips .pile,.dealer,.plate,.tag,.net,.drew,.made,.bar button,.pills button,#game b,#game small,nav button,.pot,.msg.on span,.mark span')].filter(e=>e.getClientRects().length&&(e.textContent||e.innerHTML||e.matches('.dealer,.slot'))&&getComputedStyle(e).visibility!='hidden'&&getComputedStyle(e.closest('.chips')||e).opacity!='0');
  for(const m of document.querySelectorAll('.wanted:not(.off),.side')){if(!m.innerHTML||getComputedStyle(m).opacity=='0'||m.closest('.seat')?.dataset.slot==3&&document.querySelector('.card.at.fan.up,.notice'))continue;/* behind the open cards of the top seat, as the squid is */const r=text(m),n=m.className.split(' ')[0]=='side'?'the mark at '+m.closest('.seat').dataset.slot:'the bounty card';if(r.left<2||r.right>innerWidth-2||r.top<0)bad.add(n+' leaves the screen');
    for(const x of all){if(x.contains(m)||x.matches('.plate')&&x.parentNode==m.parentNode)continue;if(on(r,x.matches('.mark span,.pot,.msg span,.made')?text(x):R(x)))bad.add(n+' on '+(x.className||x.tagName)+' '+x.textContent.slice(0,12))}}
  return[...bad]}"""


def bounties(a):
    """The bounty card beside the name of the game, the mark on your own card, the streak at the seats, and what both pay. Alone and with the other side games."""
    name, out, cents = a
    bad, k = [], 100 if cents else 1
    def need(ok, what): ok or bad.append(what)
    label = "bounties-cents" if cents else "bounties"
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        shot = lambda what: g.screenshot(path=f"{out}/{name}-{label}-{what}.png")
        text = lambda q: ev("q=>(document.querySelector(q)?.textContent||'').replaceAll('\u2060','').replaceAll('\ufe0e','')", q)
        kw = dict(cents=cents, blinds=(25, 50) if cents else (10, 20), stacks=[123475] * 6 if cents else None)
        both = dict(bounty_card=1050 if cents else 50, hot_streak=2550 if cents else 25)
        each = "10.50" if cents else "50"
        # The form of the host, and the rules.
        s = p.sim = Sim(**kw); p.still(s.view()); need(ev("document.querySelector('.wanted').classList.contains('off')"), "a bounty card at a table without one")
        p.setting("Extras")
        for x, amount in (("Bounty card", each), ("Hot streak", "25.50" if cents else "25")): row = g.locator("#set-form .extra", has_text=x); row.locator(".switch").click(); row.locator(".field input").fill(amount)
        shot("host"); p.save(); need({k: v for k, v in p.sent[-1].items() if k not in ("id", "key", "type")} == both, f"the page sends {p.sent[-1:]}"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        # Every shape of board, with a streak at each seat, bets out, and beside the marks of a round.
        n = 0
        for game in ("nlhe", "plo6", Two("plo"), Two("drawmabacc"), "tictac", "tictacbacc", "tesseract"):
            for i, side in enumerate(({}, {"side": "stand"}, {"side": "squid"})):
                s = p.sim = Sim(**kw, game=game, sides={**both, **side, **({"side_amount": 50 * k} if side else {})}); n += 1; s.version = 1000 * n
                for _ in range(6): s.passive()
                if s.t.hand.legal()["raise"]: s.act(s.t.hand.legal()["raise"]["kind"], amount=min(60 * k, s.t.hand.legal()["raise"]["max"])); s.act("call")
                mine = next(q for q in s.t.hand.view(0)["players"] if q["seat"] == 0)["cards"]
                s.t.named = mine[(n + 1) % len(mine)]["card"] if i < 2 else next(c for c in ("2c", "3c", "4c", "5c", "6c", "7c") if all(x["card"] != c for x in mine))
                for seat in range(6):
                    s.t.streak = {"person": s.ids[seat], "won": 2 if seat % 2 else 9}
                    if s.t.round and s.t.round["kind"] == "squid": s.t.round["people"][s.ids[seat]] = seat * 2
                    v = s.view(); p.still(v); what = f"{game}{' ' + side['side'] if side else ''}"
                    bad += [f"{what}: {x}" for x in ev(CLEAR) + (ev(MEASURE, v) + ev(SAME, v) if seat < 1 else []) if x != "cards hide the name at seat 0"]  # five cards of your own do that without a side game too
                    need(len(ev("[...document.querySelectorAll('.run')].map(e=>e.textContent)")) == 1, f"{what}: the streak is not at one seat")
                    if seat == 1: shot(what.replace(" ", "-"))
                need(ev("document.querySelectorAll('.card.sought').length") == (i < 2), f"{what}: the mark on your own card")
                need(text(".wanted") == "Bounty " + s.t.named[0].replace("T", "10"), f"{what}: the bounty card says {text('.wanted')}")
            # The end of this one: nothing lies on the results either.
            while s.t.hand: s.passive()
            v = s.view(); v["rebuy_wait"] = None; p.still(v); bad += [f"{game} at the end: {x}" for x in ev(CLEAR)]; shot(f"{game}-end".replace(" ", "-"))
        # Won with it and nobody saw it: a button, and the payment. It is your third in a row as well.
        s = p.sim = Sim(**kw, sides=both); s.version = 50_000; s.t.streak = {"person": s.ids[0], "won": 2}
        mine = next(q for q in s.t.hand.view(0)["players"] if q["seat"] == 0)["cards"]; s.t.named = mine[1]["card"]
        p.still(s.view()); g.click(".wanted"); g.wait_for_timeout(120); need("in your hand: " + each + " from each" in text(".msg"), "a tap on the bounty card says " + text(".msg"))
        g.click(".run small"); g.wait_for_timeout(120); need(text("#toast").startswith(f"You won 2 in a row. One more pays {'25.50' if cents else '25'} from each.") and "more than half of the main pot" in text("#toast"), "a tap on the streak says " + text("#toast"))
        while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[0] else s.passive()
        p.push(); g.wait_for_timeout(5600); need([x["kind"] for x in s.t.history[-1]["pays"]] == ["streak"] and s.t.owed_card, "the hand did not end as meant")
        need(text(".msg").startswith("You win 3 in a row: "), "after the third the table says " + text(".msg")); need(text(".run") == f"3 wins in a row4th: +{'51' if cents else '50'} each", "the mark says " + text(".run"))
        bad += [f"offer: {x}" for x in ev(SAME, s.view())]; need(text(".show").startswith("Show ") and text(".show") != "Show cards", "no button to show the card: " + text(".show")); shot("offer")
        g.click(".show"); g.wait_for_timeout(300); need(p.sent[-1].get("type") == "show" and p.sent[-1].get("cards") == [1], f"the button sends {p.sent[-1:]}"); g.wait_for_timeout(1700)
        need(text(".msg") == "Paid: the hot streak and the bounty card", "after showing the table says " + text(".msg")); shot("paid"); bad += [f"paid: {x}" for x in ev(SAME, s.view()) + ev(CLEAR) if "face up" not in x]  # your other card stays open for you alone
        g.keyboard.press("w"); g.wait_for_timeout(300); g.click("dialog[open] summary:has-text('Bounty card')"); g.wait_for_timeout(200); shot("rules-card"); g.click("dialog[open] summary:has-text('Hot streak')"); g.wait_for_timeout(200); shot("rules-streak")
        need(f"Bounty card, {each}" in g.locator("dialog[open]").inner_text(), "the rules do not say what it costs"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"{label} {name}", bad


CONTRAST = r"""async()=>{const{setLook,CHOICES,cfg}=await import('/static/looks.js'),was=[cfg.cloth,cfg.felt],out=[],c=document.createElement('canvas').getContext('2d',{willReadFrequently:true}),e=document.querySelector('.mark span');
  const lum=s=>{c.fillStyle=s;c.fillRect(0,0,1,1);const[r,g,b]=[...c.getImageData(0,0,1,1).data].map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};
  for(const[a]of CHOICES.cloth)for(const[b]of CHOICES.felt){setLook('cloth',a);setLook('felt',b);const h=lum(getComputedStyle(document.documentElement).getPropertyValue('--felt-hi').trim());out.push([a,b,(lum(getComputedStyle(e).color)+.05)/(h+.05)])}
  setLook('cloth',was[0]);setLook('felt',was[1]);return out}"""


def live(a):
    """Random hands with every animation running and states arriving fast, slow or skipped. Whenever the page has settled it must match the state."""
    name, out, game = a
    bad, rnd = [], random.Random(f"{name} {game}")
    with sync_playwright() as pw:
        p = Browser(pw, name)
        s = p.sim = Sim(game=game, stacks=[2000, 700, 300, 2600, 1500, 1000], run_twice="ask")
        p.push()
        for step in range(70):
            for _ in range(rnd.choice([1, 1, 1, 2, 5])):  # more than one: the page never saw the states between
                if not s.t.hand:
                    if s.t.next_at is None:
                        for i in s.ids:
                            if not s.t.people[i].stack: s.t.people[i].stack = 1000
                        s.t._schedule(s.now)
                    s.next()
                    continue
                if s.t.asked:
                    for i in s.t.asked:
                        if s.t.asked: s.t.command(i, {"type": "run_twice", "yes": rnd.random() < .8}, s.now)
                    continue
                if s.t.hand.waiting: s.now = s.t.next_event(s.now); s.t.tick(s.now); continue
                legal = s.t.hand.legal()
                if legal["draw"]:
                    n = rnd.choice([0, 1, 1, 2, 3, 5]); s.act("draw", cards=rnd.sample(range(first := legal["draw"].get("from", 0), first + 5), n), **({"open": True} if n == 1 and rnd.random() < .7 else {})); continue
                if legal["draw_keep"]: s.act("draw_keep", keep=rnd.random() < .5); continue
                if s.t.passing: pick, many = s.t.hand.legal(seat := s.t.people[s.who()].seat)["pick"], len(s.t.hand.held[s.t.hand.seats.index(seat)]); s.act(pick["do"], cards=rnd.sample(range(many), pick["count"])); continue
                k, x = s.t.hand.legal()["raise"], rnd.random()
                if k and x < .25: s.act(k["kind"], amount=rnd.choice([k["min"], k["max"]]))
                elif x < .45 and not s.t.hand.legal()["check"]: s.act("fold")
                else: s.passive()
            p.push()
            g_wait = rnd.choice([20, 120, 500])
            p.g.wait_for_timeout(g_wait)
            if step % 6 == 5:
                p.g.wait_for_timeout(max(19000 if isinstance(game, Two) else 16000, int(1000 * ((s.t.own_until or 0) - s.now)) + 3000) if not s.t.hand else 4800)  # up to eight lines are told
                state = s.view()
                look = lambda: [x for x in p.g.evaluate(SAME, state) if not (s.t.hand and s.t.hand.waiting and 'stack' in x)] + p.g.evaluate(MEASURE, state)
                found = look()
                if found: p.g.wait_for_timeout(3000); [p.g.wait_for_timeout(500) for _ in range(80) if p.g.query_selector('.telling')]; found = look()  # as above: six all in, on two boards with three parts, are many more lines
                bad += [f"step {step}: {x}" for x in found]
                if found: p.g.screenshot(path=f"{out}/{name}-{game}-live-{step}-BAD.png")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return f"live {name} {game}", bad


def throws(args):
    """Things thrown at each other: tapping a seat, the choice, the flight, what lands. Nothing that has to be read or pressed is covered while a hand runs."""
    name, out = args
    bad = set()
    # Of everything thrown: is it over a card, a bet, the pot or a plate's text, by the order in which the stage paints it?
    OVER = """()=>{const st=document.querySelector('.stage'),z=e=>{while(e.parentNode!=st)e=e.parentNode;return+getComputedStyle(e).zIndex||0},E=new Set(),box=e=>e.getBoundingClientRect(),hit=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
      for(const t of st.querySelectorAll('.thing,.throws .landed'))for(const e of st.querySelectorAll('.card,.chips:not(.ghost),.pot:not(.off),.seat:not(.empty) .plate'))if(hit(box(t),box(e))&&z(t)>=z(e))E.add((t.className)+' over '+e.className);return[...E]}"""
    LEFT = "document.querySelectorAll('.thing,.landed,.mess').length"
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        need = lambda ok, why: ok or bad.add(why)
        shot = lambda k: g.screenshot(path=f"{out}/{name}-throws-{k}.png")
        s = p.sim = Sim(6, game="plo")
        while s.t._actor().id != s.ids[0]: s.passive()
        p.still(s.view()); g.wait_for_timeout(500)
        hit = lambda i: g.locator(".seat .spot").nth(i).click()
        for i in range(1, 6):
            hit(i); g.wait_for_timeout(40)
            r = ev("""()=>{const b=document.querySelector('.aim').getBoundingClientRect(),k=[...document.querySelectorAll('.things button')].map(e=>e.getBoundingClientRect()),a=document.querySelector('.bar').getBoundingClientRect(),top=document.querySelector('#top').getBoundingClientRect(),
              m=[...document.querySelectorAll('.card.mine')].map(e=>e.getBoundingClientRect());return{in:b.left>=0&&b.right<=innerWidth&&b.top>=0,bar:b.bottom<=a.top+1,small:Math.min(...k.map(x=>Math.min(x.width,x.height))),n:k.length,mine:m.some(x=>x.left<b.right&&x.right>b.left&&x.top+x.height*.5<b.bottom&&x.bottom>b.top)}}""")
            need(r["in"] and r["bar"], f"the choice for seat {i} is off the screen or over the buttons: {r}"); need(r["small"] >= 40 and r["n"] == 8, f"small things to tap: {r}"); need(not r["mine"], f"the choice for seat {i} covers your cards")
            if i == 1: shot("choice")
            g.keyboard.press("Escape"); need(not g.is_visible(".aim"), "Esc does not close the choice")
        need(not p.sent, f"looking at the choice sends {p.sent}")
        hit(2); g.locator(".things button").nth(0).click(); g.wait_for_timeout(30)
        need(p.sent and {k: v for k, v in p.sent[-1].items() if k not in ("id", "key")} == {"type": "throw", "person": s.ids[2], "item": "tomato"}, f"the first thing sends {p.sent}"); need(not g.is_visible(".aim"), "the choice stays")
        flown = landed = 0
        for k in range(12):
            over = ev(OVER); need(not over, f"while a hand runs: {over}"); flown += ev("document.querySelectorAll('.thing').length"); landed += ev("document.querySelectorAll('.mess').length")
            if ev("document.querySelectorAll('.mess').length") and landed == 1: shot("live")
            g.wait_for_timeout(90)
        need(flown and landed, f"nothing flew ({flown}) or nothing landed ({landed})"); g.wait_for_timeout(1800); need(ev(LEFT) == 0, "something stays on the table")
        need(g.is_visible(".a.call") and s.t._actor().id == s.ids[0], "the turn was touched")
        # Two quick taps on a seat are no call; on the felt they are what they were. The other keys stay the table's.
        p.sent.clear(); hit(3); hit(3); g.wait_for_timeout(150); need(not any(m["type"] == "act" for m in p.sent), "two taps on a seat act"); g.keyboard.press("Escape")
        g.keyboard.press("Shift+T"); need(g.is_visible(".aim"), "Shift T does nothing"); was = ev("document.querySelector('.aim b').textContent"); g.keyboard.press("ArrowLeft"); need(ev("document.querySelector('.aim b').textContent") != was, "the arrows do not change who"); g.keyboard.press("6"); g.wait_for_timeout(50)
        need([m.get("item") for m in p.sent] == ["rose"], f"key 6 sends {p.sent}"); g.wait_for_timeout(2300)
        g.locator(".seat .spot").nth(0).click(position={"x": 8, "y": 30} if p.w < 900 else {"x": 8, "y": 40}); g.wait_for_timeout(80); need(g.is_visible(".talkbar"), "your own seat does not open the emotes"); g.keyboard.press("Escape")
        # The choice goes when your turn comes.
        s.passive()
        while s.t.hand and s.t._actor().id != s.ids[5]: s.passive()
        p.still(s.view()); g.wait_for_timeout(300)
        while s.t._actor().id != s.ids[0]: hit(1) if not g.is_visible(".aim") else None; s.passive(); p.push(); g.wait_for_timeout(700)
        need(not g.is_visible(".aim"), "the choice stays open when your turn comes")
        # The hand ends while things fly. Until the page has told how, everything stays low; afterwards it flies over the table, and open cards still show.
        while s.t.hand: before = s.view(); s.passive()
        p.still(before); g.wait_for_timeout(1000); p.push(); g.wait_for_timeout(120); p.throw(1, 3, "egg"); g.wait_for_timeout(150); over = ev(OVER); need(ev("!!document.querySelector('.throws.low')") and not over, f"while the end is told: {over}")
        g.wait_for_timeout(9000 if name != "tiny" else 10000)
        for i, item in enumerate(("beer", "egg", "fish", "clover", "heart")): p.throw((i + 2) % 6, i + 1, item)
        g.wait_for_timeout(250); need(not ev("!!document.querySelector('.throws.low')"), "low after the hand"); shot("flying"); g.wait_for_timeout(800); shot("landed")
        over = [x for x in ev(OVER) if "card" in x and " up" in x and "landed" in x]
        need(not [x for x in over if "mine" in x], f"landed over your cards: {over}"); g.wait_for_timeout(1500); need(ev(LEFT) == 0, "something stays after the hand")
        for i in range(40): p.throw(1 + i % 5, 0, "pie")
        g.wait_for_timeout(100); need(ev(LEFT) <= 8, f"a flood draws {ev(LEFT)} things"); g.wait_for_timeout(2500); need(ev(LEFT) == 0, "the flood stays")
        # A deal in the middle of a throw.
        p.throw(1, 4, "tomato"); s.next(); p.push(); g.wait_for_timeout(200); over = ev(OVER); need(not over, f"the next hand is dealt: {over}"); g.wait_for_timeout(2500)
        p.throw(0, 1, "<img>"); p.throw(0, 1, "constructor"); g.wait_for_timeout(100); need(ev(LEFT) == 0, "an unknown thing is drawn")
        # Little motion: no flight, only what lands.
        g.emulate_media(reduced_motion="reduce"); ev(CALM); p.throw(1, 4, "egg"); flies, frames = ev("window.calm")  # in pictures the browser drew and not in time: a slow machine draws fewer
        need(not flies, "with little motion it flies"); need(frames <= 30, f"with little motion nothing is seen for {frames} frames"); need(ev("[...document.querySelectorAll('.mess')].every(e=>getComputedStyle(e).opacity<.5)"), "with little motion it hides the text of the plate"); shot("calm"); g.wait_for_timeout(1500); need(ev(LEFT) == 0, "with little motion it stays"); g.emulate_media(reduced_motion="no-preference")
        # Switched off by this person, then by the host.
        p.setting(part="You"); g.get_by_label("Things people throw").uncheck(); shot("settings"); p.throw(1, 4, "egg"); g.wait_for_timeout(100); need(ev(LEFT) == 0, "switched off, and still there"); ev("document.querySelectorAll('#table .seat .spot')[1].click()"); g.wait_for_timeout(60); need(g.is_visible(".aim .stack") and not g.is_visible(".things"), "switched off, a seat has more than the flip for its stack"); g.keyboard.press("Escape")
        g.get_by_label("Things people throw").check(); need(ev("document.querySelectorAll('.spot:not([hidden])').length") == 6, "switched on again, and no seat to tap")
        p.sent.clear(); p.setting(); p.switch("Throwing things").click(); g.wait_for_timeout(200); need(p.sent and p.sent[-1].get("throws") is False, f"the host's switch sends {p.sent}")
        while s.t.hand: s.passive()
        p.push(); g.wait_for_timeout(300); ev("document.querySelectorAll('#table .seat .spot')[1].click()"); g.wait_for_timeout(60); need(not g.is_visible(".things") and (g.keyboard.press("Escape"), p.setting(part="You"), not g.get_by_label("Things people throw").is_visible())[2], "off for the table, and still offered")
        bad.update(p.errs); p.b.close()
    return f"{name} throws", sorted(bad)


def sweats(args):
    """Somebody who has folded sees the cards of others, who are still in and have bets out: one of them, and all at once, with the dealer button at every place."""
    name, out, game = args
    bad = set()
    with sync_playwright() as pw:
        p, version = Browser(pw, name), 0
        for cents, blinds, stack in ((False, (10, 20), 2000), (False, (500, 1000), 88000), (True, (600, 1235), 246955)):
            s = Sim(6, game, stacks=[stack] * 6, blinds=blinds, cents=cents); t = s.t; s.version = version
            for deal in range(6):
                if deal: s.next()
                me = t.people[s.ids[0]].seat
                bets_on = 3 if game[:] in ("drawmaha", "drawmabacc", "tictacbacc") else 1  # after the draw, where there is one
                while t.hand.street < bets_on:
                    if t.hand.to_act == me and t.hand.legal()["fold"] and (t.hand.legal()["call"] or t.hand.street): s.act("fold")
                    else: s.passive()
                for _ in range(20):  # everybody bets, on the flop or after the first draw
                    k = t.hand.legal()
                    if t.hand.to_act == me: s.act("fold") if k["fold"] else s.passive()
                    elif not any(x["bet"] for x in t.hand.view(None)["players"]) and k["raise"]: s.act(k["raise"]["kind"], amount=min(k["raise"]["max"], 6 * blinds[1]))
                    elif (n := sum(x["bet"] > 0 for x in t.hand.view(None)["players"])) == 5: break
                    elif n == 4 and not t.hand.view(None)["players"][t.hand.seats.index(t.hand.to_act)]["bet"] and k["raise"]: s.act(k["raise"]["kind"], amount=k["raise"]["min"])  # a call would end the round
                    else: s.passive()
                else: raise AssertionError("not all of them have a bet out")
                assert [x["seat"] for x in t.hand.view(None)["players"] if x["folded"]] == [me], "somebody else folded too"
                state = s.view(); p.still(state); before = {*p.g.evaluate(MEASURE, state), *p.g.evaluate(SAME, state)}  # what is so without them is not theirs
                for who in (1, 2, 3, 4, 5, None):
                    if who is None: [s.t.command(s.ids[i], {"type": "sweat", "person": s.ids[0], "hand": t.hand_id}, s.now) for i in range(1, 6)]
                    else: t.sweats = {s.ids[who]: [s.ids[0]]}
                    state = s.view(); assert sum("cards" in x for x in state["sweats"]) == (1 if who else 5)
                    p.still(state)
                    found = {*p.g.evaluate(MEASURE, state), *p.g.evaluate(SAME, state)} - before
                    bad |= {f"{'one' if who else 'all'}: {x}" for x in found}
                    if found or deal == 1 and who in (1, 3, None) and not cents: p.g.screenshot(path=f"{out}/{name}-{game}-sweat-{blinds[0]}-{who or 'all'}{'-BAD' if found else ''}.png")
                while t.hand: s.act("fold") if t.hand.legal()["fold"] else s.passive()
            version = s.version
        bad |= {"page error: " + e for e in p.errs}
        p.b.close()
    return f"{name} {game} sweats", sorted(bad)


def sees(args):
    """Money for showing cards: the tap on a card, the box, the owner's question, the card for everybody, the payment after the hand, and nothing of it when the host has it off."""
    name, out, game = args
    bad = set()
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        need = lambda ok, why: ok or bad.add(why)
        shot = lambda k: g.screenshot(path=f"{out}/{name}-{game}-see-{k}.png")
        text = lambda q: ev("q=>document.querySelector(q)?.textContent||''", q)
        seen = lambda q: g.locator(q).is_visible()
        OVER = """()=>{const R=e=>e.getBoundingClientRect(),V=e=>e.checkVisibility({visibilityProperty:true}),on=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1,bad=[];
          for(const m of document.querySelectorAll('.sell,.nosell'))if(V(m)){const r=R(m);if(r.left<0||r.right>innerWidth||r.bottom>innerHeight)bad.push('a button leaves the screen');
            for(const x of document.querySelectorAll('.card,.a,.amt,.st,.made span,.rollit,.later button,.dealer'))if(V(x)&&(x.textContent.trim()||x.matches('.card'))&&on(r,R(x)))bad.push(m.className+' over '+x.className)}
          return [...new Set(bad)]}"""
        def look(k, state):
            shot(k); bad.update(f"{k}: {x}" for x in ev(MEASURE, state) + ev(SAME, state) + ev(OVER))
        def game_of(**kw):
            """Down to you and one more, on the river, and it is your turn, facing a bet."""
            p.sim = s = Sim(6, game=game, **kw); t = s.t
            while t.hand.view(None)["street"] != "river":
                left = [q for q in t.hand.view(None)["players"] if not q["folded"]]
                s.act("fold") if len(left) > 2 and s.who() != s.ids[0] and t.hand.legal()["fold"] else s.passive()
            if t._actor().id == s.ids[0]: s.act("check")
            s.act("bet", amount=min(100, t.hand.legal()["raise"]["max"]))
            return s, next(t.people[s.ids[x["seat"]]] for x in t.hand.view(None)["players"] if x["seat"] and not x["folded"])
        backs = lambda: ev("()=>[...document.querySelectorAll('.card.askable')].map(c=>{const r=c.getBoundingClientRect();return[r.left,r.top,r.right,r.bottom]})")
        # You ask.
        s, q = game_of(roll="ask" if name in ("iphone", "wide") else "off"); s.version = 100; p.still(s.view()); g.wait_for_timeout(300)
        n = len(cards := next(x for x in s.t.hand.view(None)["players"] if x["seat"] == q.seat)["cards"]); down = [i for i, c in enumerate(cards) if c.get("down")]
        L = backs(); need(len(L) == len(down), f"{len(L)} cards to ask for, not {len(down)}"); look("river", s.view())
        phone = g.evaluate("matchMedia('(hover: none)').matches"); need((text(".msg").startswith(f"Tap a card of {q.name}")) == phone, "the hint once on a phone: " + text(".msg"))
        g.keyboard.press("Tab"); L = backs()
        for i, r in enumerate(L):  # each card, by the part of it that shows
            right = L[i + 1][0] if i + 1 < len(L) and L[i + 1][0] > r[0] else r[2]; x, y = (r[0] + right) / 2, r[1] + 8
            g.mouse.click(x, y); g.wait_for_timeout(250); need(ev("()=>[...document.querySelectorAll('.card.askable')].map(c=>c.classList.contains('asked'))") == [j == i for j in range(len(L))], f"a tap on card {i} takes another")
            if i == len(L) // 2:
                shot("box"); need(ev("()=>document.activeElement.matches('.paying input')"), "the field has no focus")
                box = ev("()=>{const b=document.querySelector('.paying').getBoundingClientRect(),on=e=>{const r=e.getBoundingClientRect();return Math.min(b.right,r.right)-Math.max(b.left,r.left)>1&&Math.min(b.bottom,r.top+16)-Math.max(b.top,r.top)>1/* the plate hides the rest on a phone */};return[b.left>=0&&b.right<=innerWidth&&b.top>=0&&b.bottom<=innerHeight,![...document.querySelectorAll('.card.askable')].some(on)]}"); need(all(box), f"the box leaves the screen or lies on the cards {box}")
                if len(L) > 1:
                    g.click(".paying [aria-label='Card to the right']"); g.wait_for_timeout(200); need(ev("()=>[...document.querySelectorAll('.card.askable')].findIndex(c=>c.classList.contains('asked'))") == (i + 1) % len(L), "a step to the right")
                    g.click(".paying label:has-text('All cards')"); g.wait_for_timeout(200); need(g.locator(".card.asked").count() == len(L), "all cards are meant")
            g.keyboard.press("Escape"); g.wait_for_timeout(100); need(not g.locator(".paying,.card.asked").count(), "Escape does not close it")
        g.mouse.click(x, y); g.wait_for_timeout(200); g.mouse.click(g.viewport_size["width"] - 6, g.viewport_size["height"] - 6); g.wait_for_timeout(150); need(not g.locator(".paying").count(), "a tap elsewhere does not close it")
        need(not p.sent, f"sent {p.sent}")
        g.keyboard.press("Shift+P"); g.wait_for_timeout(200); need(g.locator(".paying").count() == 1, "no box by key"); g.fill(".paying .sum input", "0"); g.keyboard.press("Enter"); g.wait_for_timeout(100); need(not p.sent and text(".paying .error"), "0 is taken")
        g.fill(".paying .sum input", "40"); g.keyboard.press("Enter"); g.wait_for_timeout(400)
        need({k: p.sent[-1].get(k) for k in ("type", "card", "amount")} == {"type": "see_ask", "card": down[0], "amount": 40}, f"sent {p.sent[-1:]}")
        need(not g.locator(".paying").count() and not backs() and g.locator(".card.asked").count() == 1 and text(".msg").startswith(f"40 offered to {q.name}"), "after the offer: " + text(".msg")); look("waiting", s.view())
        p.catch_up(); s.t.see["until"] = s.now + 60; s.t.command(q.id, {"type": "see_answer", "turn_id": s.t.turn_id, "ok": True}, s.now); p.push(); g.wait_for_timeout(1200); look("shown", s.view())
        got = s.t.public_view(s.now)["shown"][str(q.seat)][0]; need(got["place"] == down[0], "another place")
        need(s.t._actor().id == s.ids[0] and g.locator(".a.call").is_visible(), "you cannot go on")
        s.act("fold"); p.push(); g.wait_for_timeout(5200); need(text(".msg").startswith(f"You pay {q.name} 40 for"), "after the hand: " + text(".msg")); look("paid", s.view())
        g.keyboard.press("l"); g.wait_for_timeout(400); shot("ledger"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
        g.keyboard.press("h"); g.wait_for_timeout(500); g.locator("#review li button").first.click(); g.wait_for_timeout(300); g.locator("#review button:has-text('End')").first.click(); g.wait_for_timeout(300); shot("again"); need(f"You pay {q.name} 40" in g.locator("#review").inner_text(), "the hand read again does not say it"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        # You are asked: a no, then a yes.
        for yes in (False, True):
            s, q = game_of(); s.version = 100000 * (1 + yes); s.act("raise", amount=s.t.hand.legal()["raise"]["min"]); me = s.t.people[s.ids[0]]
            p.still(s.view()); g.wait_for_timeout(200); need(not backs(), "you can ask when it is not your turn")
            p.catch_up(); s.t.command(q.id, {"type": "see_ask", "turn_id": s.t.turn_id, "card": 1, "amount": 60}, s.now); s.t.see["until"] += 60; p.push(); g.wait_for_timeout(700)
            need(seen(".sell") and seen(".nosell") and f"{q.name} offers 60 to see your" in text(".msg"), "no question: " + text(".msg")); need(g.locator(".card.mine.asked").count() == 1, "your card is not marked"); look(f"owner-{yes}", s.view())
            n = len(p.sent); g.keyboard.press("c" if yes else "f"); g.wait_for_timeout(500)
            need(len(p.sent) == n + 1 and p.sent[-1]["type"] == "see_answer" and p.sent[-1]["ok"] is yes, f"sent {p.sent[n:]}"); need(not seen(".sell"), "the question stays")
            need(bool(s.t.seen["open"]) == yes, "the server has something else")
            look(f"answered-{yes}", s.view())
            if yes: need(g.locator(".card.told").count() == 1, "your shown card has no mark")
        # The other way round: you sell a look, with everybody in and out of turn. By a tap on each of your cards, and by key.
        s = p.sim = Sim(6, game); s.version = 700000; me = s.ids[0]
        while s.who() == me: s.passive()
        p.still(s.view()); g.wait_for_timeout(300); own = [c["card"] for x in s.view()["hand"]["players"] if x["seat"] == 0 for c in x["cards"]]
        hands = lambda: sorted(ev("()=>[...document.querySelectorAll('.card.mine')].map(c=>{const r=c.getBoundingClientRect();return[r.x,r.y,r.width,c.code]})"))
        tap = lambda x, y: (g.mouse.move(x, y), g.mouse.down(), g.wait_for_timeout(650 * (game == "sohe")), g.mouse.up())  # held down where a tap marks a card: there for the split
        L = hands()
        for i, r in enumerate(L):
            x = (r[0] + (L[i + 1][0] if i + 1 < len(L) else r[0] + r[2])) / 2; tap(x, r[1] + 10); g.wait_for_timeout(300)
            need(g.locator(".paying").count() == 1 and ev("()=>[...document.querySelectorAll('.card.mine.asked')].map(c=>c.code)") == [r[3]], f"a tap on your card {i} offers another, or none")
            if not i: shot("sell-box"); need(ev("()=>{const b=document.querySelector('.paying').getBoundingClientRect();return b.left>=0&&b.right<=innerWidth&&b.top>=0&&b.bottom<=innerHeight}"), "the box to sell leaves the screen")
            g.keyboard.press("Escape"); g.wait_for_timeout(700); need(not g.locator(".paying,.card.asked").count(), "Escape does not close the box to sell")
        sent = len(p.sent); tap(x, r[1] + 10); g.wait_for_timeout(300); g.fill(".paying .sum input", "5"); g.keyboard.press("Enter"); g.wait_for_timeout(400)
        need(len(p.sent) == sent + 1 and {k: p.sent[-1].get(k) for k in ("type", "card", "amount")} == {"type": "sell", "card": own.index(r[3]), "amount": 5} and not g.locator(".paying").count(), f"sent {p.sent[sent:]}")
        p.catch_up(); buyer = s.t.people[s.ids[1]]
        if not s.t.seen["sells"]: s.t.command(me, {"type": "sell", "hand": s.t.hand_id, "card": own.index(r[3]), "amount": 5}, s.now)
        p.push(); g.wait_for_timeout(500); need(ev("()=>[...document.querySelectorAll('.card.mine.asked')].map(c=>c.code)") == [r[3]], "the card on offer is not marked"); look("sell-offered", s.view())
        s.t.command(buyer.id, {"type": "sell_pay", "hand": s.t.hand_id, "person": me, "n": s.t.seen["sold"]}, s.now); p.push(); g.wait_for_timeout(700); need(ev("()=>[...document.querySelectorAll('.card.mine.told')].map(c=>c.code)") == [r[3]], "your sold card has no mark"); look("sell-sold", s.view())
        # Others sell: one who is in, and one who has folded, at every seat.
        for k in (1, 2, 3, 4, 5):
            for gone in (False, True):
                s = p.sim = Sim(6, game); s.version = 710000 + 1000 * k + 500 * gone; q = s.t.people[s.ids[k]]
                if gone and s.who() != q.id: s.act("raise", amount=s.t.hand.legal()["raise"]["min"])  # so that everybody has something to fold to
                while gone and any(x["person"] == q.id and not x["folded"] for x in s.view()["hand"]["players"]): s.act("fold") if s.who() == q.id and s.t.hand.legal()["fold"] else s.passive()
                while s.t.hand.moving: s.passive()  # their fold was the last of the round, and now everybody splits
                p.still(s.view()); g.wait_for_timeout(200)
                s.t.command(q.id, {"type": "sell", "hand": s.t.hand_id, "card": None, "amount": 5}, s.now); p.push(); g.wait_for_timeout(200)
                s.t.command(me := s.ids[0], {"type": "sell_pay", "hand": s.t.hand_id, "person": q.id, "n": 1}, s.now); p.push(); g.wait_for_timeout(1000)
                want = s.view()["shown"][str(q.seat)][0]["card"]; need(ev("()=>[...document.querySelectorAll('.card:not(.mine).up')].map(c=>c.code)").count(want) == 1, f"seat {k}, folded {gone}: the card bought is not on the table"); look(f"sold-{k}-{'folded' if gone else 'in'}", s.view())
                bad -= {x for x in bad if "sold-3-in: cards 2 over cards 3" in x or "sold-3-in: cards 3 over cards 2" in x or "sold-3-in: cards 4 over cards 3" in x or "sold-3-in: cards 3 over cards 4" in x}  # MEASURE gives a back to the seat it lies nearest to: here it is one of the same hand
        # Off: nothing of it.
        s, q = game_of(); s.version = 900000; s.t.pay_to_see = False; p.still(s.view()); g.wait_for_timeout(200); need(not backs() and not g.locator(".card.asked").count(), "cards can be asked for when it is off")
        bad |= {"page error: " + e for e in p.errs}
        p.b.close()
    return f"{name} {game} sees", sorted(bad)


def teams(args):
    """Team PLO: who plays with whom, whose street it is, what a bet costs each, and an end in which two win together. With nothing of a partner's cards before that."""
    name, out, n, cents = args
    bad = set()
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        need = lambda ok, why: ok or bad.add(why)
        text = lambda q: ev("q=>document.querySelector(q)?.textContent||''", q)
        big = 1235 if cents else 20
        def look(k, state, mark=True):
            g.screenshot(path=f"{out}/{name}-teams{n}{'-cents' if cents else ''}-{k}.png"); bad.update(f"{k}: {x}" for x in ev(MEASURE, state) + ev(SAME, state))
            pairs = {frozenset((x["seat"], x["partner"])) for x in state["hand"]["players"]}
            lines = ev("()=>Object.fromEntries([...document.querySelectorAll('#table .seat[data-team]')].map(e=>[e.dataset.slot,e.dataset.team]))")
            me = state["you"]["seat"]; need(len({lines.get(str((a - me) % 6)) for a, b in pairs} - {None}) == n // 2 and all(lines.get(str((a - me) % 6)) == lines.get(str((b - me) % 6)) for a, b in pairs), f"{k}: the lines of the teams are {lines}")
            if not state["hand"]["done"] and (mate := next(x for x in state["hand"]["players"] if x["seat"] == next(y for y in state["hand"]["players"] if y["seat"] == me)["partner"])) and not mate["folded"] and state["hand"]["to_act"] is not None:
                tag = text(f'.seat[data-slot="{(mate["seat"] - me) % 6}"] .tag'); need(tag == (("Partner decides" if ev("!!document.querySelector('.ptable.large')") else "Decides") if mate["decides"] else "Partner"), f"{k}: your partner has the tag {tag!r}")
                for x in state["hand"]["players"]:  # in every other pair the one who decides on this street has the mark
                    if x["seat"] not in (me, mate["seat"]) and not x["folded"]: tag = text(f'.seat[data-slot="{(x["seat"] - me) % 6}"] .tag'); need(tag == "Decides" * x["decides"], f"{k}: seat {x['seat']} has the tag {tag!r}, decides: {x['decides']}")
                need(ev("document.querySelector('.bar').classList.contains('before')") == (not mate["decides"] and state["hand"]["to_act"] != me), f"{k}: buttons to choose early while the partner decides, or none")
                need(not any("card" in c for c in mate["cards"]) and ev(f"document.querySelectorAll('.card.up').length") == 2 + len(state["hand"]["board"]), f"{k}: too many open cards")
        def fresh(version, **k):
            p.sim = s = Sim(6, game="teamplo", stacks=[123456 if cents else 2000] * 6, blinds=(600, big) if cents else (10, 20), cents=cents, **k); s.version = version
            if n == 4:
                for i in (2, 5): s.t.command(s.ids[i], {"type": "sit_out"}, s.now)
                while s.t.hand: s.passive()
                s.next()
            return s
        me = lambda s: s.t.people[s.ids[0]].seat
        # Every street, for somebody who decides on the first and for somebody who decides on the second.
        for first in (True, False):
            s = fresh(1000 * (2 - first)); first or (p.push(), g.wait_for_timeout(3000))  # the end before is still there
            for _ in range(8):
                if next(x for x in s.t.hand.view(None)["players"] if x["seat"] == me(s))["decides"] == first: break
                while s.t.hand: s.passive()
                s.next()
            seen = set()
            while s.t.hand and not s.t.hand.done:
                state = s.view(); h = state["hand"]; key = h["street"], h["to_act"] == me(s), next(x for x in h["players"] if x["seat"] == me(s))["decides"]
                if key not in seen:
                    seen.add(key); p.still(state); g.wait_for_timeout(200); look(f"{'first' if first else 'second'}-{h['street']}{'-turn' if key[1] else ''}", state)
                    if key[1] and h["street"] in ("preflop", "flop"):
                        call = s.t.hand.legal()["call"]; need((text(".a.call span").replace("\u00a0", " ").endswith(" each")) == bool(call), "the call does not say each: " + text(".a.call span"))
                        if not g.is_visible(".p:last-child"): g.click(".a.raise"); g.wait_for_timeout(120)
                        top = s.t.hand.legal()["raise"]["max"]; g.click(".p:last-child"); g.wait_for_timeout(80); look(f"sizing-{h['street']}", state) if first else None
                        need(text(".a.raise span").replace("\u00a0", " ").endswith(" each"), "the raise does not say each: " + text(".a.raise span"))
                        g.click(".a.raise"); g.wait_for_timeout(1500); need(p.sent[-1].get("amount") == top, f"Pot sends {p.sent[-1]}, not {top}"); look(f"raised-{h['street']}{'' if first else '-2'}", s.view()); continue
                k = s.t.hand.legal()
                s.act(k["raise"]["kind"], amount=k["raise"]["min"]) if h["street"] in ("turn",) and k["raise"] and not any(x["bet"] for x in h["players"]) else s.passive()
            state = s.view(); p.push(); g.wait_for_timeout(9000); look("showdown" if first else "end", s.view()); need(" and " in text(".msg") or len({w["seat"] for w in s.view()["hand"]["wins"]}) > 2 and "Split pot" in text(".msg"), "the end does not name both: " + text(".msg"))
        # Everybody else folds.
        s = fresh(5000)
        while s.t.hand:
            before, ours = s.view(), {me(s), s.t.hand.partner(me(s))}; s.act("fold") if s.t.hand.legal()["fold"] and s.t.hand.to_act not in ours else s.passive()
        p.still(before); p.push(); g.wait_for_timeout(2500); look("folded", s.view())
        # All in: the hands of two open together, and the EV of both is the same.
        s = fresh(7000)
        while s.t.hand and not s.t.hand.done and s.t.hand.waiting != "runs" and s.t.hand.to_act is not None:
            before, k = s.view(), s.t.hand.legal(); s.act(k["raise"]["kind"], amount=k["raise"]["max"]) if k["raise"] else s.passive()
        after = s.view(); p.still(before); ev("()=>{window.__ev=[];setInterval(()=>{const L=[...document.querySelectorAll('#table .seat[data-team]')].map(e=>[e.dataset.team,e.querySelector('.st').textContent]).filter(x=>x[1].startsWith('EV'));L.length&&__ev.push(L)},100)}")
        p.push(); g.wait_for_function("()=>__ev.length>3", timeout=9000); g.screenshot(path=f"{out}/{name}-teams{n}{'-cents' if cents else ''}-allin.png"); need(not text('.seat[data-slot="3"] .tag'), "all in: your partner still has a tag"); g.wait_for_timeout(16000)
        got = ev("__ev"); need(bool(got), "no EV for an all in"); need(all(len({v for t2, v in L if t2 == t}) == 1 for L in got[2:-2] for t, _ in L), "partners have different EV"); look("allin-end", s.view())
        bad |= {"page error: " + e for e in p.errs}
        p.b.close()
    return f"{name} teams of {n}{' cents' if cents else ''}", sorted(bad)


def lows(args):
    """Omaha Hi-Lo or Big O with everybody in: an end with a low hand and one without. Both are said, and the split of the pot can be read."""
    name, out, game = args
    bad = set()
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        for n, low in enumerate((True, False)):
            s = p.sim = Sim(6, game=game, now=1_000_000.0 + n * 10000); s.version = n * 1000
            while True:
                while not s.t.hand: s.next()
                while s.t.hand: before = s.view(); s.passive()
                if any(w["half"] == "low" for w in s.view()["hand"]["wins"]) == low: break
            k = "low" if low else "no-low"
            p.still(before); g.wait_for_timeout(300); bad.update(f"{k}, river: {x}" for x in ev(SAME, before) + ev(MEASURE, before)); g.screenshot(path=f"{out}/{name}-{game}-{k}-river.png")
            v = s.view(); p.give({**v, "next_hand_at": int(s.now * 1000) + 120000}); told = []
            for _ in range(240):
                t = ev("document.querySelector('.msg.on')?.textContent||''")
                if t and t not in told: told.append(t); g.wait_for_timeout(750); g.screenshot(path=f"{out}/{name}-{game}-{k}-{len(told)}.png")
                if name not in ("portrait", "wide") and ev("[...document.querySelectorAll('.ptable:not(.large) .telling .made-of')].some(e=>+getComputedStyle(e).opacity>0&&!e.getAnimations().length)"): bad.add(f"{k}: the words on the cloth show behind the result")
                if len(told) > 1 and not ev("!!document.querySelector('.telling')") and ev("!!document.querySelector('#table .seat.win')"): break
                g.wait_for_timeout(100)
            g.wait_for_timeout(4000); bad.update(f"{k}, end: {x}" for x in ev(SAME, v) + ev(MEASURE, v)); g.screenshot(path=f"{out}/{name}-{game}-{k}-end.png")
            words = [t for t in told if "low" in t.lower()]
            if not words or any("nobody" in t for t in words) == low: bad.add(f"{k}: told {told}")
        bad |= {"page error: " + e for e in p.errs}
        p.b.close()
    return f"{name} lows {game}", sorted(bad)


def showing(args):
    """The one who shows: the button on a folded seat, the question behind it, and that no slip and no double tap gets through."""
    name, out = args
    bad = set()
    with sync_playwright() as pw:
        p = Browser(pw, name); g, ev = p.g, p.g.evaluate
        need = lambda ok, why: ok or bad.add(why)
        shot = lambda k: g.screenshot(path=f"{out}/{name}-showing-{k}.png")
        s = p.sim = Sim(6, game="nlhe"); sent = lambda: [m for m in p.sent if m["type"] == "sweat"]
        for i in range(1, 6): s.t.people[s.ids[i]].name = NAMES[i]
        BOXES = """()=>{const r=e=>{const b=e.getBoundingClientRect();return[b.left,b.top,b.right,b.bottom]},q=s=>[...document.querySelectorAll(s)].filter(e=>e.getClientRects().length).map(r);return{box:q('.aim')[0],offer:q('.offer')[0],things:q('.things button'),yes:q('.asks .white')[0],buttons:q('.asks button'),bar:q('.go button,.adv button'),mine:q('.card.mine'),w:innerWidth,h:innerHeight}}"""
        spot = lambda i: g.locator(".seat .spot").nth(i)
        # Everybody but us and one more folds, one after the other, so each seat gets its turn. We are on the move again and again.
        while s.t._actor().id != s.ids[0]: s.act("fold")
        if s.t.hand.legal()["call"]: s.act("call")
        out_now = lambda: [i for i in range(1, 6) if s.t.hand.seats.index(s.t.people[s.ids[i]].seat) in s.t.hand.folded]
        for _ in range(12):
            if s.t._actor().id == s.ids[0]: s.passive()
            elif len(out_now()) < 4: s.act("fold") if s.t.hand.legal()["fold"] else s.passive()
            else: break
        while s.t._actor().id != s.ids[0]: s.passive()
        p.still(s.view()); g.wait_for_timeout(300)
        need(len(out_now()) == 4 and g.is_visible(".a.call"), "the set-up is not what it should be")
        still_in = next(i for i in range(1, 6) if i not in out_now())
        spot(still_in).click(); g.wait_for_timeout(50); need(g.is_visible(".things") and not g.is_visible(".offer"), "cards offered to somebody still in"); g.keyboard.press("Escape")
        for n, i in enumerate(out_now()):
            spot(i).click(); g.wait_for_timeout(50); a = ev(BOXES); need(g.is_visible(".offer") and not sent(), "no button to show, or a tap on a seat shows")
            if not n: shot("choice")
            low = min(b[1] for b in a["bar"]); need(a["box"][3] <= low + 1 and a["box"][0] >= 0 and a["box"][2] <= a["w"] and a["box"][1] >= 0, f"seat {i}: over the action buttons, or off the screen: {a['box']} {low}")
            need(a["offer"][3] - a["offer"][1] >= 40, "the button to show is small"); gap = max(min(b[1] for b in a["things"]) - a["offer"][3], min(b[0] for b in a["things"]) - a["offer"][2]); need(gap >= 24, f"only {gap:.0f} px between the button and the things to throw")
            need(not any(m[0] < a["box"][2] and m[2] > a["box"][0] and m[1] + (m[3] - m[1]) / 2 < a["box"][3] and m[3] > a["box"][1] for m in a["mine"]), f"the choice for seat {i} covers your cards")
            x, y = (a["offer"][0] + a["offer"][2]) / 2, (a["offer"][1] + a["offer"][3]) / 2
            g.mouse.dblclick(x, y); g.mouse.click(x, y); g.wait_for_timeout(60); b = ev(BOXES); need(not sent() and g.is_visible(".asks"), "a double tap shows the cards")
            if not n: shot("question")
            low = min(x[1] for x in b["bar"]); need(b["box"][3] <= low + 1 and b["box"][1] >= 0 and b["box"][2] <= b["w"], f"seat {i}: the question is over the action buttons, or off the screen")
            need(not (b["yes"][0] < x < b["yes"][2] and b["yes"][1] < y < b["yes"][3]), "the last button is where the first one was"); need(all(k[3] - k[1] >= 40 for k in b["buttons"]), "small buttons in the question")
            g.locator(".asks button").nth(0).click(); g.wait_for_timeout(30); need(g.is_visible(".things") and not g.is_visible(".asks"), "Back does not go back"); g.keyboard.press("Escape")
        need(not sent() and not p.sent, f"looking sends {p.sent}")
        # The things still fly, with the button there.
        i = out_now()[0]; spot(i).click(); g.locator(".things button").nth(0).click(); g.wait_for_timeout(50); need([m["type"] for m in p.sent] == ["throw"], f"a tomato sends {p.sent}"); p.sent.clear(); g.wait_for_timeout(1800)
        # For real: the button, then the last word after a moment.
        spot(i).click(); g.locator(".offer").click(); g.locator(".asks .white").click(); g.wait_for_timeout(60); need(not sent(), "too quick, and it went through"); g.wait_for_timeout(500); g.locator(".asks .white").click(); g.wait_for_timeout(200)
        need([{k: v for k, v in m.items() if k not in ("id", "key")} for m in p.sent] == [{"type": "sweat", "person": s.ids[i], "hand": s.t.hand_id}], f"sent {p.sent}")
        need(not g.is_visible(".aim") and ev("document.querySelector('.msg span').textContent") == f"{NAMES[i]} can see your cards", "nothing says it was done"); shot("done")
        need(ev(f"document.querySelectorAll('#table .seat')[{i}].querySelector('.tag').textContent") == "Sees yours", "no mark at the seat"); spot(i).click(); g.wait_for_timeout(50); need(not g.is_visible(".offer"), "offered again"); g.keyboard.press("Escape")
        # By key: Shift C, the arrows change who, Enter; Esc and digits show nothing.
        p.sent.clear(); g.keyboard.press("Shift+C"); g.wait_for_timeout(500); who = lambda: ev("document.querySelector('.asks b').textContent"); need(g.is_visible(".asks"), "Shift C does nothing"); was = who(); g.keyboard.press("ArrowLeft"); need(who() != was and "cards?" in who(), "the arrows do not change who")
        for k in "123456": g.keyboard.press(k)
        need(not p.sent, f"digits send {p.sent}"); g.keyboard.press("Escape"); need(not g.is_visible(".aim"), "Esc does not close it"); g.keyboard.press("Shift+C"); g.keyboard.press("Enter"); need(not sent(), "Enter at once goes through"); g.wait_for_timeout(450); g.keyboard.press("Enter"); g.wait_for_timeout(200)
        need([m["type"] for m in p.sent] == ["sweat"] and s.t._actor().id == s.ids[0], f"Shift C and Enter send {p.sent}")
        # With throwing switched off the cards and a flip for their stack are left.
        for on in (True, False):
            s.t.throws = not on; p.push(); g.wait_for_timeout(100); left = [k for k in out_now() if s.ids[k] not in s.t.sweats[s.ids[0]]]
            if on:
                spot(left[0]).click(); g.wait_for_timeout(50); need(g.is_visible(".offer") and g.is_visible(".aim .stack") and not g.is_visible(".things") and not g.is_visible(".asks"), "without throwing a tap offers the cards and a flip"); shot("no-throws"); a, b = (g.locator(x).bounding_box() for x in (".offer", ".aim .stack:not(.face)")); need(a["y"] + a["height"] <= b["y"], "the two buttons lie on each other")
                g.locator(".offer").click(); g.wait_for_timeout(50); need(g.is_visible(".asks") and not g.is_visible(".aim .stack"), "the button does not ask"); g.locator(".asks button").nth(0).click(); need(g.is_visible(".offer") and not g.is_visible(".asks"), "Back does not go back"); g.keyboard.press("Escape")
        # The hand ends while the question is up, or your turn comes: it goes away.
        spot(left[0]).click(); g.locator(".offer").click(); s.passive(); s.passive(); p.push(); g.wait_for_timeout(200)
        if s.t.hand and s.t._actor().id == s.ids[0]: need(not g.is_visible(".aim"), "the question stays when your turn comes")
        while s.t.hand: s.passive()
        p.push(); g.wait_for_timeout(300); need(not g.is_visible(".aim"), "the question outlives the hand")
        g.wait_for_timeout(3000); spot(left[0]).click(); g.wait_for_timeout(50); need(not g.is_visible(".offer"), "offered after the hand"); g.keyboard.press("Escape")
        s.next(); s.t.sweat = False; p.push(); g.wait_for_timeout(2500)
        while s.t._actor().id != s.ids[0]: s.act("fold")
        p.push(); g.wait_for_timeout(600); need(not g.evaluate("[...document.querySelectorAll('.spot')].some(e=>/cards/.test(e.ariaLabel)&&!e.hidden)"), "offered though the host switched it off")
        bad |= {"page error: " + e for e in p.errs}
        p.b.close()
    return f"{name} showing", sorted(bad)


KNOWN = Path(__file__).with_name("known_problems.txt")


def known():
    """(name of the check, problem without its size) -> how large it may be."""
    out = {}
    for line in KNOWN.read_text().splitlines():
        if line and line[0] != "#":
            name, text = line.split(" | ")
            out[(name, sized(text)[0])] = sized(text)[1]
    return out


def sized(text):
    m = re.fullmatch(r"(.*) by (\d+)x(\d+)", text)
    return (m[1], (int(m[2]), int(m[3]))) if m else (text, (0, 0))


def judge(results, list_):
    """What is new, what is known, and which lines of the list are no longer true. A known overlap may not grow by more than 2 pixels either way."""
    new, old, ran = [], [], {name for name, _ in results}
    for name, bad in results:
        for text in bad:
            what, (w, h) = sized(text)
            most = list_.get((name, what))
            (old if most and w <= most[0] + 2 and h <= most[1] + 2 else new).append((name, text))
    seen = {(name, sized(text)[0]) for name, text in [*new, *old]}
    return new, old, [f"{name} | {what}" for name, what in list_ if name in ran and (name, what) not in seen]


def job(j):
    f, a, seed = j
    for _ in (0, 1):
        rng = sow(f"{seed} {f.__name__} {a[:1] + a[2:]}")  # the same cards for the same check, whatever else runs
        games_mod.chance = rng
        try: return f(a)
        except Exception as e: err = f"{type(e).__name__}: {str(e)[:400]}"
        if not any(x in err for x in ("Timeout", "Protocol", "BrowserType.launch")): break
    return f"{f.__name__} {a[:1] + a[2:]}", ["check stopped: " + err]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/check-table")); ap.add_argument("--only"); ap.add_argument("--part", help="3/20: the third of twenty equal parts, together they are everything"); ap.add_argument("--size", choices={**SIZES, **MORE}); ap.add_argument("--own", action="store_true", help="games that people put together: their ends and live hands"); ap.add_argument("--game", help="only the checks of this game"); ap.add_argument("--seed", default="1", help="other cards, to look for what these do not show. The list of known problems is for the usual ones"); ap.add_argument("--workers", type=int, default=max(6, (os.cpu_count() or 6) * 2 // 3))
    if os.environ.get("PYTHONHASHSEED") != "0": os.execve(sys.executable, [sys.executable, "-u", *sys.argv], {**os.environ, "PYTHONHASHSEED": "0"})  # the order of sets decides what is played too
    o = ap.parse_args(); kinds = set(re.findall(r'"(\w+)"', " ".join(re.findall(r'o\.only (?:!=|==|in) (?:\([^)]*\)|"\w+")', Path(__file__).read_text()))))
    if o.only and o.only not in kinds: ap.error(f"--only knows {', '.join(sorted(kinds))}")  # another word once ran something else, and said it was fine
    Path(o.out).mkdir(parents=True, exist_ok=True); start = time.time()
    [f.unlink() for f in Path(o.out).glob("*-BAD.png")]
    jobs = [(play, (n, o.out, game)) for n in ("iphone", "laptop", "desktop") for game in ("nlhe", "plo", Two("plo"), "tictac", "tesseract", "auction", "auctionplo", "crayfish")] * (o.only != "layout")
    jobs += [(layout, (n, o.out, panel, square)) for square in (False, "tictac", "tesseract") for n in SIZES for panel in (False, True) if not panel or SIZES[n][0] >= 1200] * (o.only != "play")
    jobs = [(live, (n, o.out, game)) for n in ("iphone", "laptop") for game in ("nlhe", "pineapple", "irish", "plo", Two("plo"), "tictac", "tesseract", "auction", "auctionplo", "crayfish", *PARTS)] * (o.only in (None, "live")) + [(live, (n, o.out, Two("plo"))) for n in ("small-phone", "desktop")] * (o.only in (None, "live")) + [(live, (n, o.out, Two(game))) for n, game in (("iphone", "drawmabacc"), ("laptop", "drawmajack"), ("small-phone", "sohe"), ("iphone", "nlhe"), ("laptop", "pineapple"), ("iphone", "omahajack"), ("small-phone", "crayfish"))] * (o.only in (None, "live")) + [j for j in jobs if o.only != "live"]
    jobs = [(runs, (n, o.out, game)) for n in ("iphone", "small-phone", "laptop") for game in ("nlhe", "pineapple", "plo", "auction", "auctionplo", *PARTS) if game not in ONCE and (game in ("nlhe", "pineapple", "plo") or n != "small-phone")] * (o.only in (None, "runs")) + [(shares, (n, o.out, w)) for n, *w in (("laptop", "flip", "drawmabacc"), ("iphone", "flip", "drawmaha49"), ("laptop", "flop", "drawmaha49"), ("iphone", "flip", "omahabac"), ("laptop", "preflop", "omahajack"), ("laptop", "flop", "drawmajack"), ("iphone", "flip", "tictac"), ("laptop", "flip", "pineapple"), ("iphone", "flip", "sohe"), ("iphone", "flip", Two("plo")), ("laptop", "flop", Two("plo")), ("iphone", "flop", Two("drawmabacc")), ("laptop", "flop", Two("omahajack")), ("iphone", "flop", Two("sohe")), ("laptop", "preflop", Two("nlhe")), ("laptop", "flop", "sohe"), ("laptop", "preflop", "tictac"), ("iphone", "flop", "omahabac"), ("laptop", "flip", "tictacbacc"), ("iphone", "flip", "sojack"), ("laptop", "flop", "sobacc"), ("laptop", "flip", "sodraw"), ("iphone", "flop", "sodraw"), ("iphone", "flop", Two("sojack")), ("iphone", "flop", "tictacbacc"), ("iphone", "flip", "tesseract"), ("laptop", "preflop", "tesseract"), ("iphone", "flop", "tesseract"))] * (o.only in (None, "runs")) + [(extras, (n, o.out, w)) for n in ("iphone", "small-phone", "laptop", "phone-sideways") for w in ("flip", "propose", "away", "broke", "talk")] * (o.only in (None, "extras")) + [(split, (n, o.out, w)) for n in ("iphone", "small-phone", "laptop") for w in PARTS] * (o.only in (None, "split")) + [(draws, (n, o.out, w)) for n in ("iphone", "small-phone", "laptop") for w in ("drawmaha", "drawmabacc", "tictacbacc", "sodraw")] * (o.only in (None, "draw")) + [(picks, (n, o.out, w)) for n in ("small-phone", "iphone", "laptop", "desktop") for w in PICKS] * (o.only in (None, "picks")) + [(picks, (n, o.out, "irish")) for n in ("low-phone", "sideways", "wide")] * (o.only in (None, "picks")) + [(felt, (n, o.out, "")) for n in ("small-phone", "laptop")] * (o.only in (None, "felt")) + [(fits, (n, o.out, "")) for n in (*sorted(PHONES), "phone-sideways", "tablet", "laptop")] * (o.only in (None, "fits")) + [j for j in jobs if o.only not in ("runs", "extras", "split", "draw", "picks", "felt", "fits")]
    jobs = [(rolls, (n, o.out, w)) for n in ("iphone-se", "iphone", "small-phone", "laptop") for w in ("nlhe", "plo6", Two("plo"), "tictac", "tesseract", "drawmabacc", "tictacbacc", "auction", "auctionplo", "auctionbacc", "crayfish", *PICKS)] * (o.only in (None, "rolls")) + [(watchers, ("iphone", o.out, w)) for w in ("nlhe", "drawmabacc")] * (o.only in (None, "rolls")) + [(fronts, (n, o.out, w)) for n in ("laptop", "desktop", "tablet") for w in ("plo5", "plo6", *PARTS) if w not in ONCE] * (o.only in (None, "fronts")) + ([(square, (n, o.out, w)) for n in ("iphone", "small-phone", "laptop", "macbook") for w in ("tictac", "tictacbacc", "tesseract")] + [(square, (n, o.out, "tesseract")) for n in ("phone-sideways", "tablet")]) * (o.only in (None, "square")) + [j for j in jobs if o.only not in ("rolls", "fronts", "square")]
    jobs = [(boards, (n, o.out, Two(game))) for n in SIZES for game in sorted(DOUBLE) if game in ("plo", "drawmabacc", "tictacbacc") or n in ("iphone", "small-phone", "laptop")] * (o.only in (None, "boards")) + [j for j in jobs if o.only != "boards"]
    jobs = [j for j in jobs if o.only != "cents"] + ([(layout, (n, o.out, panel, square, "cents")) for square in (False, "tictac", "tesseract") for n in SIZES for panel in (False, True) if not panel or SIZES[n][0] >= 1200] + [(money, (n, o.out)) for n in (*sorted(PHONES), "laptop", "desktop")]) * (o.only in (None, "cents"))
    jobs = [j for j in jobs if o.only != "straddles"] + [(straddles, (n, o.out)) for n in ("tiny", "iphone", "phone-app", "laptop", "desktop")] * (o.only in (None, "straddles"))
    jobs = [j for j in jobs if o.only != "notices"] + [(notices, (n, o.out, wide)) for n in SIZES for wide in (False, True) if not wide or SIZES[n][0] >= 900] * (o.only in (None, "notices"))
    jobs = [j for j in jobs if o.only != "sides"] + [(sides, (n, o.out, c)) for n in ("tiny", "iphone", "phone-app", "laptop", "desktop", *MORE) for c in (False, True)] * (o.only in (None, "sides"))
    jobs = [j for j in jobs if o.only != "bounties"] + [(bounties, (n, o.out, c)) for n in ("low-phone", "iphone", "sideways", "portrait", "wide") for c in (False, True)] * (o.only in (None, "bounties"))
    jobs = [j for j in jobs if o.only != "sweats"] + ([(sweats, (n, o.out, w)) for n in (*SIZES, *MORE) for w in ("nlhe", "plo", "plo6", Two("plo"), "drawmaha", "drawmabacc", "tictac", "tictacbacc", "sohe", "sojack", "sodraw", "sodrawbacc", "auction", "auctionplo", "auctionbacc", "crayfish")] + [(showing, (n, o.out)) for n in ("tiny", "iphone", "phone-app", "laptop", *MORE)]) * (o.only in (None, "sweats"))
    jobs = [j for j in jobs if o.only != "throws"] + [(throws, (n, o.out)) for n in ("tiny", "iphone", "phone-app", "phone-sideways", "tablet", "laptop")] * (o.only in (None, "throws"))
    jobs = [j for j in jobs if o.only != "ends"] + [(ends, (n, o.out, w)) for n in ("small-phone", "iphone", "laptop", "tablet", "phone-sideways") for w in ("nlhe", "plo6", "tictac", "tesseract", "auction", "auctionplo", "crayfish", *PARTS, Two("plo"), Two("crayfish"), Two("sohe"), Two("drawmaha49"), Two("pass49"), Two("tictac"), Two("tictacbacc"))] * (o.only in (None, "ends"))
    jobs = [j for j in jobs if o.only != "passes"] + [(passes, (n, o.out, "pass49")) for n in ("iphone", "phone-app", "laptop", *MORE)] * (o.only in (None, "passes"))
    jobs = [j for j in jobs if o.only != "teams"] + [(teams, (z, o.out, n, c)) for z in ("low-phone", "iphone", "sideways", "portrait", "wide") for n, c in ((6, False), (4, False), (6, True))] * (o.only in (None, "teams"))
    jobs = [j for j in jobs if o.only != "lows"] + [(lows, (z, o.out, w)) for z in ("low-phone", "iphone", "sideways", "portrait", "wide") for w in ("plo8", "bigo")] * (o.only in (None, "lows"))
    jobs = [j for j in jobs if o.only != "sees"] + [(sees, (n, o.out, w)) for n in ("low-phone", "iphone", "phone-app", "sideways", "portrait", "laptop", "wide") for w in ("nlhe", "plo6", "sohe")] * (o.only in (None, "sees"))
    jobs = [j for j in jobs if o.only != "dice"] + [(dice, (n, o.out, w)) for n in ("low-phone", "iphone", "sideways", "portrait", "wide") for w in ("crayfish", Two("crayfish"))] * (o.only in (None, "dice"))
    if o.own: jobs = [(f, (n, o.out, g)) for g in (*OWN, "plo", "sodrawbacc", "tictacbacc", "plo8", "bigo", "irish") for f, sizes in ((ends, ("low-phone", "iphone", "sideways", "portrait", "wide")), (live, ("low-phone", "wide"))) for n in sizes if not o.only or f.__name__ == o.only]
    if o.own: jobs += [(f, (n, o.out, w)) for f, W in ((runs, [g for g in OWN if g not in ONCE]), (boards, [Two(g) for g in OWN if game_of(g).double])) for w in W for n in ("low-phone", "wide") if not o.only or f.__name__ == o.only]
    if o.game: jobs = [j for j in jobs if any(g in str(j[1][2:]) for g in o.game.split(","))]
    if o.size: jobs = [j for j in jobs if j[1][0] == o.size]
    if o.part: k, n = map(int, o.part.split("/")); jobs = jobs[k - 1::n]
    if not jobs: sys.exit("nothing to check at this size")
    list_, all_ = known(), []
    with ProcessPoolExecutor(o.workers) as ex:
        for name, bad in ex.map(job, [(*j, o.seed) for j in jobs]):
            all_.append((name, bad)); new, old, _ = judge([(name, bad)], list_); print(("FAIL " if new else "known " if old else "ok   ") + name)
            [print("       " + x) for _, x in new[:12]]; len(new) > 12 and print(f"       and {len(new) - 12} more")
    new, old, gone = judge(all_, list_)
    for line in gone * (o.seed == "1"): print(f"GONE  {line}\n       no longer there: take it out of {KNOWN.name}, so that it cannot come back")
    total = len(new) + len(gone) * (o.seed == "1")
    print(f"{total} problems, {len(old)} known ones, {time.time() - start:.0f} s, pictures in {o.out}"); sys.exit(bool(total))
