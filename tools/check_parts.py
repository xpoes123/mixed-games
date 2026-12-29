"""What the felt says of a game (static/parts.js): there in every game, over nothing else, whole, and one press opens the rules.
With everybody's bets out and a bounty card, on the flop, and with the line that says who chose the game, by somebody with a long name.
  ~/code/games/games/venv/bin/python tools/check_parts.py [--size 390x664 ...] [--game KEY[+] ...] [--cloths] [--out DIR]   (+: on two boards)"""
import argparse
import re
import sys
from pathlib import Path

from check_table import BOARD, DOUBLE, MEASURE, MORE, OWN, SAME, Browser, Sim
from playwright.sync_api import sync_playwright

from poker import recipes

WANT = ["360x560", "390x664", "740x360", "820x1100", "1366x768"]
OWN |= {"s5-draw-five-bacc-most": "Grand Tour"}
GAMES = ["tictac+", "plo8", "bigo", "irish", "tictacbacc+", "drawmabacc", "pass49", "sobacc", "s5-draw-five-bacc-most", "tictac", "tictacbacc", "tesseract", "plo+", "auctionplo", "auctionbacc", "crayfish", "pineapple", "drawmaha49", "sodrawbacc", "drawmajack", *[g for g in OWN if g != "s5-draw-five-bacc-most"]]
TEXT = "()=>{const e=[...document.querySelectorAll('.mark.made-of:not([hidden])')].filter(e=>e.getClientRects().length&&getComputedStyle(e).opacity!='0'&&getComputedStyle(e).visibility=='visible');return e.map(e=>e.innerText.replace(/\\s+/g,' '))}"
WAITS = "()=>innerWidth<1000&&!!document.querySelector('.msg.on')"  # on a phone the parts wait while a message has their place
HIDDEN = """()=>{const m=document.querySelector('.msg.on span');if(!m)return 'it does not say who chose the game';const r=m.getBoundingClientRect(),parts=[...document.querySelectorAll('.mark.made-of:not([hidden])')].filter(e=>e.getClientRects().length&&getComputedStyle(e).opacity!='0').flatMap(e=>[...e.querySelectorAll('b')]),over=[...document.querySelectorAll('.card,.plate,.wanted:not(.off)'),...parts].some(e=>{const x=e.getBoundingClientRect();return Math.min(x.right,r.right)-Math.max(x.left,r.left)>4&&Math.min(x.bottom,r.bottom)-Math.max(x.top,r.top)>3});return over?'cards, a plate, the bounty or the parts lie over: '+m.textContent:''}"""


def deal(p, game, two, chooser=None):
    """A table on that game. chooser: with dealer's choice, and that seat has chosen it."""
    s = p.sim = Sim(6, game, now=p.last[1] / 1000 + 100 if p.last[1] else 1_000_000.0, auction=chooser is not None)
    p.version = s.version = getattr(p, "version", 0) + 1000
    t = s.t
    t.command(t.host, {"type": "settings", "bounty_card": 10, **({"double": True, "choice": "hand"} if two or chooser is not None else {})}, s.now)
    s.all_in()  # everybody plays for the bounty card
    if not two and chooser is None: t.hand and [s.act("fold") if t.hand.legal().get("fold") else s.passive() for _ in iter(lambda: bool(t.hand), False)]
    for _ in range(40):
        while t.hand: s.act("fold") if t.hand.legal().get("fold") else s.passive()
        while not t.choosing and not t.hand: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
        if t.choosing:
            right = chooser is None or t.choosing["person"] == s.ids[chooser % len(s.ids)]
            before = s.view() if right else None
            t.command(t.choosing["person"], {"type": "choose_game", "game": game, "bomb": False, "double": two}, s.now)
            if right and chooser is not None: return s, before
            while not t.hand: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
            if right: break
        else: break
    s.auction()
    return s, None


def bets(s):
    """Everybody still in raises, or calls when nobody may raise any more."""
    for _ in range(len(s.ids)):
        if s.t.passing or not s.t.hand or s.t.hand.waiting: break
        q = s.t.hand.legal()
        s.act("raise", amount=q["raise"]["min"]) if q.get("raise") else s.passive()


def look(pw, size, games, out):
    w, h = map(int, size.split("x"))
    MORE[size] = (w, h)
    p = Browser(pw, size)
    g, bad = p.g, []
    for k in games:
        two, game = k.endswith("+"), k.removesuffix("+")
        r = recipes.of(game)
        bare = w < h and (two or r.boards == 2) and (r.side == 3 or len(r.parts) > 3)  # two squares on a phone, or more words than a line holds: only the name, at the top of the page
        for when in ("bets", "flop"):
            s, _ = deal(p, game, two)
            if when == "bets": bets(s)
            else:
                for _ in range(60):
                    x = s.view()["hand"]
                    if not x or x.get("board") or any(x.get("boards") or []): break
                    s.passive()
            v = s.view()
            p.still(v)
            g.wait_for_timeout(700)
            said = g.evaluate(TEXT)
            here = [f"{len(said)} times what the pot is split into: {said}"] if len(said) != 1 and not (not said and (g.evaluate(WAITS) or bare)) else []
            if said and len(r.parts) == 1 and "only" not in said[0]: here.append(f"it says {said[0]!r}")
            here += [x for x in g.evaluate(MEASURE, v) + g.evaluate(SAME, v) if re.search("split into|bounty|message|result|pot ", x) and not re.search(r"by \d+x[1-3]$", x)]
            if here or when == "bets": g.screenshot(path=f"{out}/{size}-{game}{'-x2' if two else ''}-{when}.png")
            bad += [f"{k} {when}: {x}" for x in here]
        if said:
            g.locator(".mark.made-of:not([hidden]) b").last.click(timeout=5000)
            g.wait_for_timeout(150)
            if not g.locator("dialog[open]").count(): bad.append(f"{k}: a press opens no rules")
            g.keyboard.press("Escape")
        print(size, k, said, flush=True)
    for k in [x for x in games if x in ("tictacbacc+", "tictac+", "tictacbacc")]:
        two, game = k.endswith("+"), k.removesuffix("+")
        s, before = deal(p, game, two, 5)
        p.still(before)
        p.push()
        g.wait_for_timeout(700)
        x = g.evaluate(HIDDEN)
        g.screenshot(path=f"{out}/{size}-{game}{'-x2' if two else ''}-chose.png")
        print(size, k, repr(g.evaluate("document.querySelector('.msg span').textContent")), flush=True)
        if x: bad.append(f"{k}: {x}")
    p.b.close()
    return bad + p.errs


def cloths(pw, size, out):
    w, h = map(int, size.split("x"))
    MORE[size] = (w, h)
    p = Browser(pw, size)
    s, _ = deal(p, "tictacbacc", True)
    p.still(s.view())
    for c in p.g.evaluate("import('/static/looks.js').then(m=>m.CHOICES.cloth.map(x=>x[0]))"):
        p.g.evaluate("c=>import('/static/looks.js').then(m=>m.setLook('cloth',c))", c)
        p.g.wait_for_timeout(300)
        p.g.screenshot(path=f"{out}/{size}-cloth-{c}.png")
    p.b.close()
    return p.errs


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--size", nargs="*", default=WANT)
    a.add_argument("--game", nargs="*", default=GAMES)
    a.add_argument("--cloths", action="store_true", help="only pictures, on every cloth")
    a.add_argument("--out", type=Path, default=Path.home() / "data/mixed-games/shots/feltname/check")
    a = a.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in a.size:
            bad = cloths(pw, size, a.out) if a.cloths else look(pw, size, a.game, a.out)
            wrong += len(bad)
            print(size, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
