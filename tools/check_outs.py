"""Outs on the real page, against a real table in this process: every list worked out a second time in Python with the server's own hands, what lies where, keys, the remembered choice, the mark on a card.
  python tools/check_outs.py [--out DIR] [--size NAME,..] [--only WORDS]     Then LOOK at the pictures."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import APART, MORE, PARTS, SIZES, Browser, Sim, Two, refused, side, sync_playwright  # noqa: E402
from poker.hands import BaccHand, BlackjackHand, LineBaccHand, LineHand  # noqa: E402
from pokerkit import OmahaHoldemHand, StandardHighHand  # noqa: E402

DECK = [r + s for r in "23456789TJQKA" for s in "cdhs"]
# With four players the first has folded and only looks on.
JOBS = [("nlhe", 4), ("plo", 4), ("nlhe", 2), ("nlhe", 3), ("nlhe", 6), ("plo", 3), ("plo6", 6), ("drawmabacc", 3), ("sohe", 2), ("omahajack", 6), ("tictac", 3), ("tictacbacc", 2), ("nlhex2", 3), ("drawmabaccx2", 3), ("tictacx2", 2), ("pass49", 3), ("tesseract", 2)]
# What the list must not lie on: cards, plates, board, pot, words, buttons that can be pressed.
OVER = r"""()=>{const root=document.querySelector('#table'),q=s=>[...root.querySelectorAll(s)],R=e=>e.getBoundingClientRect(),seen=e=>e.getClientRects().length&&getComputedStyle(e).visibility=='visible',bad=[];
  const mine=q('.outs>*').filter(seen),others=[...q('.card'),...q('.plate'),...q('.pot span'),...q('.msg.on span'),...q('.dealer'),...q('.pills button'),...q('.later button')].filter(seen);
  for(const a of mine){const x=R(a);if(x.left<0||x.right>innerWidth||x.bottom>innerHeight)bad.push('outs run off the screen');for(const e of others){const y=R(e),w=Math.min(x.right,y.right)-Math.max(x.left,y.left),h=Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top);if(w>2.5&&h>2.5)bad.push(`outs over ${e.className||e.tagName} ${e.textContent.slice(0,20)} by ${Math.round(w)}x${Math.round(h)}`)}}
  const l=root.querySelector('.outs .list'),c=root.querySelector('.outs .cards');if(seen(l)){if(l.scrollHeight>l.clientHeight+1||c.scrollHeight>c.clientHeight+1||c.scrollWidth>c.clientWidth+1)bad.push('the list is cut off');for(const e of l.querySelectorAll('.slip,strong')){const a=R(e),b=R(l);if(a.bottom>b.bottom+1||a.top<b.top-1||a.right>b.right)bad.push('cut off: '+e.textContent)}}
  const b=root.querySelector('.outs>button'),m=root.querySelector('.made');if(seen(b)&&m.textContent){const r=document.createRange();r.selectNodeContents(m);const x=R(b),y=r.getBoundingClientRect();if(Math.min(x.right,y.right)-Math.max(x.left,y.left)>1&&Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>1)bad.push('the button lies on what you hold')}
  return[...new Set(bad)]}"""
# The lists as they stand on the page: [words, cards] of every group.
LISTS = r"""()=>[...document.querySelectorAll('.outs .group')].map(e=>[e.querySelector('strong').textContent,[...e.querySelectorAll('.slip')].flatMap(s=>{const [r,u]=s.getAttribute('aria-label').split(' of ');return u.split(', ').flatMap(x=>r.split(' ').map(y=>(y=='10'?'T':y)+x[0]))}).sort()])"""


def all_in(n, game, street="flop", stacks=None, fold=False):
    g = Two(game[:-2]) if game.endswith("x2") else game
    s = Sim(n, g, stacks=stacks or [1500] * n, run_twice="ask")
    s.t.hand.hold = False  # the river peel is looked at by check_peel.py
    while s.t.hand and s.t.hand.waiting != "runs" and not s.t.hand.done:
        q = {} if s.t.passing else s.t.hand.legal()
        now = s.view()["hand"]["street"]
        if fold and now not in ("preflop", "split") and s.who() == s.ids[0] and q.get("call"):
            s.act("fold")
        elif now not in ("preflop", "split", "first pass") and q.get("raise") and (now == street or now not in ("flop", "corners")) and not (fold and s.who() == s.ids[0]):
            s.keep = s.view()
            s.act(q["raise"]["kind"], amount=q["raise"]["max"])
        else:
            s.keep = s.view()
            s.passive()
    return s


def shares(game, hands, board, k):
    """Who has part `k` on this board, by the server's hands, also while cards are to come. {} when nobody has a hand for it: it goes to the first part."""
    parts = PARTS.get(game, ["omaha"])
    kinds = [APART[game][p] for p in parts] if game in APART else [StandardHighHand if game in ("nlhe", "pineapple", "auction") else LineHand if game.startswith("tictac") else OmahaHoldemHand,
             *({"bacc": LineBaccHand if game == "tictacbacc" else BaccHand, "blackjack": BlackjackHand}.get(p) for p in parts[1:])]
    got = {i: v for i, h in enumerate(hands) if (v := side(kinds[k], "".join(h), "".join(board)))}
    top = [i for i in got if got[i] == max(got.values())]
    return {i: 1 / len(top) for i in top} or (shares(game, hands, board, 0) if k else {})


def want(game, hands, board, dead, k, me):
    """{(who, "win" or "split"): cards}: every closed card laid down once."""
    closed, now, out = [c for c in DECK if c not in {*board, *dead, *(c for h in hands for c in h)}], shares(game, hands, board, k), {}
    for c in closed:
        is_, mine = shares(game, hands, [*board, c], k), now.get(me, 0)
        if is_.get(me) == 1:
            if mine < 1: out.setdefault((me, "win"), []).append(c)
        elif is_.get(me):
            if mine in (0, 1): out.setdefault((me, "split"), []).append(c)
        elif mine or me is None:
            for i in is_:
                if me is not None or i not in now: out.setdefault((i, "win"), []).append(c)
    rivals = [w for w in out if w[0] != me]
    if len(rivals) > 2:  # said as one
        out[None] = {c for w in rivals for c in out.pop(w)}
    return sorted(sorted(x) for x in out.values())


def views(v, me):
    """[(what it must be, part, board)] in the order of the tabs."""
    h, L = v["hand"], []
    live = sorted((p for p in h["players"] if not p["folded"]), key=lambda p: p["seat"])
    hands, gone, game = [[c["card"] for c in p["cards"]] for p in live], refused(h["log"]), h["game"]
    who = next((i for i, p in enumerate(live) if p["seat"] == me), None)
    boards = [[c["card"] for c in b] for b in h.get("boards") or [h["board"]]]
    for n, b in enumerate(boards):
        if len(b) not in ((8,) if game.startswith("tictac") else (3, 4)) or game == "tesseract": continue
        for k, part in enumerate(PARTS.get(game, ["omaha"])):
            if part in ("draw", "points", "few") or game in ("sobacc", "sojack") and k: continue
            L.append(want(game, hands, b, [*gone, *(c for m, x in enumerate(boards) if m != n for c in x)], k, who))
        if not h.get("double"): break
    return L


def one(size, game, n, out):
    bad = []
    with sync_playwright() as pw:
        p = Browser(pw, size, mobile=SIZES.get(size, MORE.get(size))[0] < 500); g = p.g
        def need(ok, what): ok or bad.append(what)
        def shot(x): g.screenshot(path=f"{out}/{size}-{game}-{n}-{x}.png")
        def right(v, when):
            """Every tab, against the count in Python."""
            L = views(v, 0); tabs = g.locator(".outs .tabs button"); m = tabs.count()
            need(m == (len(L) if len(L) > 1 else 0), f"{when}: {m} tabs for {len(L)} lists")
            for i, w in enumerate(L):
                if m: g.evaluate("i=>document.querySelectorAll('.outs .tabs button')[i].click()", i); g.wait_for_timeout(60)
                got = sorted(x[1] for x in g.evaluate(LISTS) if x[1]); need(got == w, f"{when}, list {i}: {g.evaluate(LISTS)}, should be {w}")
                bad.extend(f"{when}, list {i}: {x}" for x in g.evaluate(OVER)); shot(f"{when}{i or ''}")
        s = p.sim = all_in(n, game, fold=n == 4); v = s.view(); offered = bool(views(v, 0)) if s.t.hand else False
        p.still(s.keep); need(not g.evaluate("document.querySelector('.outs').innerText"), "offered before all cards are open")
        p.still(v); g.wait_for_timeout(500)
        need(g.is_visible(".outs>button") == offered, f"the button: {offered} expected"); shot("shut"); bad.extend(g.evaluate(OVER))
        if offered:
            g.keyboard.press("o"); g.wait_for_timeout(150); need(g.is_visible(".outs .list") and not g.is_visible(".outs>button"), "key O does not open it"); right(v, "ask")
            if not v["hand"].get("double") and s.t.asked:
                if s.ids[0] in s.t.asked: s.t.command(s.ids[0], {"type": "run_twice", "yes": game != "nlhe" or n != 2}, s.now)
                for i in s.ids[1:]:
                    if s.t.asked and i in s.t.asked: s.t.command(i, {"type": "run_twice", "yes": True}, s.now)
            if s.t.hand:  # twice: the board being dealt, card by card
                k = 0
                while s.t.hand:
                    v = s.view(); before = {c for x in g.evaluate(LISTS) for c in x[1]}; p.push(); g.wait_for_timeout(1300); k += 1
                    if views(v, 0): right(v, f"twice{k}-")
                    p.catch_up(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
            else:
                p.push(); g.wait_for_timeout(900); shot("run"); bad.extend(f"running: {x}" for x in g.evaluate(OVER)); g.wait_for_timeout(3200); shot("run2")
            p.still(s.view()) if s.t.hand is None else None; g.wait_for_timeout(200); need(not g.evaluate("document.querySelector('.outs').innerText"), "left over at the end")
            need(g.evaluate("JSON.parse(localStorage.getItem('poker-table')).outs") is True, "the choice is not remembered")
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="out"); a.add_argument("--size", default="low-phone,iphone,sideways,portrait,wide"); a.add_argument("--only", default=""); a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True); total = 0
    for size in a.size.split(","):
        for game, n in JOBS:
            if a.only and not re.fullmatch(a.only, f"{game}:{n}"): continue
            try: bad = one(size, game, n, a.out)
            except Exception as e: bad = [f"{type(e).__name__}: {e}"[:600]]  # noqa: BLE001
            total += len(bad); print(size, game, n, "ok" if not bad else "", *bad, sep="\n  " if bad else " ", flush=True)
    print(total, "problems"); sys.exit(total > 0)
