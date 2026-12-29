"""The hot streak at a seat: the flame, its number and what the next win costs, the lines that are said once, the payment and the end. On the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_streak.py [--out DIR] [--size NAME,...] [--only still,told]
It is clear when somebody new can say from one picture who has the streak, how long it is and what the next win costs them."""
import argparse
from pathlib import Path

from check_table import CLEAR as ALL, MORE, PHONES, SIZES, Browser, Sim, Two, sync_playwright

CLEAR = ALL.replace(".card,.slot,", ".card,.slot,.stake:not(.off),")
assert CLEAR != ALL
BOX = """()=>{const m=document.querySelector('.side:has(.run)');if(!m)return[];const R=e=>e.getBoundingClientRect(),a=R(m),w=parseFloat(getComputedStyle(m).boxShadow.split('px')[3]),on=[...document.querySelectorAll('.card,.slot')].filter(e=>e.closest('.seat')!=m.closest('.seat')&&e.checkVisibility()&&getComputedStyle(e).opacity!='0').filter(e=>{const b=R(e);return b.width&&Math.min(a.right+w,b.right)-Math.max(a.left-w,b.left)>0&&Math.min(a.bottom+w,b.bottom)-Math.max(a.top-w,b.top)>0}).map(e=>'the mark at its seat touches a card, '+Math.round(R(e).top-a.bottom-w)+' px');return[...on,...document.querySelectorAll('.net,.drew,.stake:not(.off),.chips .pile,.chips .amt,.dealer')].filter(e=>e.textContent+e.innerHTML&&e.checkVisibility()).filter(e=>{const b=R(e);return b.width&&Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1}).map(e=>'the mark at its seat covers '+e.className)}"""
SIZES |= MORE | {"plain-laptop": (1366, 768)}
PHONES |= {"low-phone"}
NTH = {2: "3rd", 3: "4th", 5: "6th", 12: "13th"}
SEEN = """()=>{const e=document.querySelector('.run'),s=e?.closest('.seat');return{run:e?[...e.children].slice(1).map(x=>x.innerText):null,seat:s?+s.dataset.slot:null,hot:[...document.querySelectorAll('.seat.hot')].map(x=>+x.dataset.slot),msg:document.querySelector('.msg.on')?.innerText.replace('\\n',' / ')||'',
  cut:e?[...e.children].some(x=>x.scrollWidth>x.clientWidth+1&&x.tagName!='svg'&&x.clientWidth):false,ash:document.querySelectorAll('.ash').length,flare:!!e?.querySelector('.flame').getAnimations().length}}"""


def still(pw, size, out, bad):
    """1, 2, 3, 5 and 12 wins at every seat, alone and beside the marks of a round, on small and crowded tables."""
    p = Browser(pw, size); ev = p.g.evaluate; n = 0
    for game in ("nlhe", "plo6", Two("plo"), "tictac"):
        for side in ({}, {"side": "squid", "side_amount": 100}, {"side": "stand", "side_amount": 100}):
            s = p.sim = Sim(6, game=game, sides={"hot_streak": 50, **side}); n += 1; s.version = 1000 * n
            for _ in range(6): s.passive()
            if s.t.hand.legal()["raise"]: s.act(s.t.hand.legal()["raise"]["kind"], amount=60); s.act("call")
            what = f"{size} {game} {side.get('side', 'alone')}"
            for seat in range(6):
                for won in (1, 2, 3, 5, 12) if game == "nlhe" else (12,):
                    s.t.streak = {"person": s.ids[seat], "won": won}
                    if s.t.round and s.t.round["kind"] == "squid":
                        for i in range(6): s.t.round["people"][s.ids[i]] = (i * 2 + 1) % 4
                    p.still(s.view(), 40); x = ev(SEEN); pays = f"{50 * (won - 1):,}"
                    want = None if won < 2 else [f"{won} wins" + " in a row" * (not side), f"{NTH[won]}: +{pays} each" if not seat else f"{NTH[won]} costs you {pays}"]
                    if want and isinstance(game, Two) and seat in (2, 4) and not ev("!!document.querySelector('.ptable.large')"): want = [want[0].replace(" in a row", ""), want[1].replace(" you", "")]  # two boards reach up to there
                    if x["run"] != want or x["hot"] != ([seat] if want else []) or x["cut"]: bad.append(f"{what} seat {seat} won {won}: {x}")
                    if want: bad += [f"{what} seat {seat} won {won}: {y}" for y in ev(CLEAR) + ev(BOX) if "the mark at" in y]
                    if game == "nlhe" and seat in (1, 2) or won == 12 and seat in (2, 4): p.g.screenshot(path=f"{out}/{size}-{game}-{side.get('side', 'alone')}-{seat}-{won}.png".replace(" ", "-"))
    bad += [f"{size}: page error {e}" for e in p.errs]; p.b.close()


def shared(s):
    d = s.t.hand.dump(); deck, first = d["decks"][0]["cards"], 2 * len(s.ids)
    for i, c in enumerate("Th Jc Qd Ks Ah".split(), first): j = deck.index(c); deck[i], deck[j] = deck[j], deck[i]
    d["decks"][0]["order"] = list(range(52)); s.t.hand = type(s.t.hand).load(d)
    while s.t.hand:
        before = s.view(); s.act("fold") if s.t._actor().id == s.t.streak["person"] else s.passive()
    assert len(s.t.history[-1]["wins"]) == 5 and not s.t.streak
    return before


def end(s, winner):
    """Everybody else folds. None: the one with the streak folds, and all others share the pot with the straight on the board."""
    if winner is None: return shared(s)
    while s.t.hand:
        before = s.view(); s.passive() if s.t._actor().id == s.ids[winner] else s.act("fold")
    return before


def told(pw, size, out, bad, calm=False):
    """Two in a row, the third pays, somebody ends it: what is said, when, and once."""
    p = Browser(pw, size); g, ev = p.g, p.g.evaluate
    if calm: g.emulate_media(reduced_motion="reduce"); g.reload(); g.wait_for_timeout(900)
    now = 2_000_000.0
    # name, streak before, who wins, line, mark after, stacks
    for i, (what, was, winner, line, run) in enumerate((("over", 3, None, "Leo's streak is over", None),
            ("begins", 1, 1, "Leo has won 2 in a row. A third win takes 50 from everybody", ["2 wins in a row", "3rd costs you 50"]), ("pays", 2, 1, "Leo wins 3 in a row: 50 from each, 20 from the bankroll of", ["3 wins in a row", "4th costs you 100"]),
            ("ended", 3, 2, "Priya ends Leo's streak", None), ("ended-by-me", 2, 0, "You end Leo's streak", None))):
        s = p.sim = Sim(6, stacks=[2000] * 5 + [30 if what == "pays" else 2000], sides={"hot_streak": 50}, now=now + 1000 * i); s.version = 10_000 * (i + 1); s.t.streak = {"person": s.ids[1], "won": was}
        before = end(s, winner); p.still(before); g.wait_for_timeout(800)
        ev("()=>{const look=" + SEEN + ";window.seen=[];clearInterval(window.seer);window.seer=setInterval(()=>seen.push({t:performance.now(),...look()}),40)}")
        p.give({**s.view(), "rebuy_wait": None}); found = False
        for _ in range(70):
            g.wait_for_timeout(100)
            if not found and any(line in x["msg"] for x in ev("seen")): found = True; g.wait_for_timeout(120); g.screenshot(path=f"{out}/{size}{'-calm' * calm}-told-{what}.png"); break
        g.wait_for_timeout(2500); seen = ev("(clearInterval(seer),seen)"); x = seen[-1]; name = f"{size}{' calm' * calm} {what}"
        if not found: bad.append(f"{name}: never said {line!r}, but {sorted({y['msg'] for y in seen})}"); continue
        if x["run"] != run: bad.append(f"{name}: the mark is {x['run']}")
        first = next(j for j, y in enumerate(seen) if line in y["msg"]); changed = next((j for j, y in enumerate(seen) if y["run"] != seen[0]["run"]), None)
        if changed is not None and not any(w in seen[changed]["msg"] for w in (" win ", " wins ", "Split pot")): bad.append(f"{name}: the mark changes before the result is said, with {seen[changed]['msg']!r}")
        if what in ("ended", "ended-by-me", "over") and not calm and not any(y["ash"] for y in seen): bad.append(f"{name}: the flame does not go out")
        if what == "pays" and not calm and not any(y["flare"] for y in seen[first:]): bad.append(f"{name}: no flare")
        if calm and any(y["ash"] or y["flare"] for y in seen): bad.append(f"{name}: it moves")
        bad += [f"{name}: {y}" for y in ev(CLEAR) + ev(BOX) if "the mark at" in y]
        if what != "pays" and x["msg"].count(line) != 1: bad.append(f"{name}: at the end the table says {x['msg']!r}")
        r = ev("(()=>{const r=document.querySelector('.msg span').getBoundingClientRect();return[r.left,r.right,innerWidth]})()")
        if r[0] < 0 or r[1] > r[2]: bad.append(f"{name}: the line leaves the screen {r}")
        if what == "begins":
            p.still({**s.view(), "rebuy_wait": None}, 300); y = ev(SEEN)
            if line not in y["msg"].replace(" / ", " "): bad.append(f"{name}: a page that comes later says {y['msg']!r}")
        s.next(); p.push(); g.wait_for_timeout(2500); y = ev(SEEN)
        if "streak" in y["msg"] or "in a row" in y["msg"]: bad.append(f"{name}: said again in the next hand: {y['msg']!r}")
    bad += [f"{size}: page error {e}" for e in p.errs]; p.b.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/streak")); ap.add_argument("--size", default="low-phone,iphone,sideways,tablet,plain-laptop"); ap.add_argument("--only", default="still,told")
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); bad = []
    with sync_playwright() as pw:
        for size in o.size.split(","):
            if "still" in o.only: still(pw, size, o.out, bad)
            if "told" in o.only: told(pw, size, o.out, bad); told(pw, size, o.out, bad, calm=True) if size == "iphone" else None
            print(size, len(bad), *bad, sep="\n", flush=True)
    print("\n".join(bad)); print(len(bad), "problems")
