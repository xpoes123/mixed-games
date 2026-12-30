"""Does the table wait long enough after a hand? Plays each kind of ending in the real page with nothing to hurry it, and compares the time
with what the server gives (poker/table.py, _show_time and Clock.roll).
  ~/code/games/games/venv/bin/python tools/check_pace.py [--games nlhe,plo,plo+2] [--ends fold,flip] [--workers 3]
Run after a change to the steps of static/table.js."""
import argparse
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from check_table import ONCE, Browser, Sim, Two
from playwright.sync_api import sync_playwright

from poker.games import READY, game as game_of
from poker.table import REST

ENDS = ("fold", "showdown", "river all in", "turn all in", "flop all in", "pre all in", "asked once", "twice", "flip", "stack flip", "roll", "squid round")
moves = lambda game: any(draw not in (False, "die") for *_, draw, _ in game_of(game).rules["streets"])  # somebody draws, splits, throws away or passes
READING = 1.2  # what the page itself wants to keep free at the end


def move(s, push):
    """One decision: `push` bets the most it can."""
    if s.t.passing: return s.passive()
    q = s.t.hand.legal()
    if q["draw"]: return s.act("draw", cards=[4], open=True) if s.now % 2 else s.act("draw", cards=[3, 4])
    if q["draw_keep"]: return s.act("draw_keep", keep=False)
    if push and q["raise"]: return s.act(q["raise"]["kind"], amount=q["raise"]["max"])
    s.act("check" if q["check"] else "call")


def ending(game, end, seed):
    """(sim, the state before the last step, the state of the ending) for person 0, who has folded before if somebody can be spared."""
    names = [name for name, *_, bet in game_of(game).rules["streets"] if bet != "none"]
    twice, street, last = "ask" if end in ("asked once", "twice") else "off", names[{"river all in": 3, "turn all in": 2, "flop all in": 1}.get(end, 0)], names[-1]
    team = game_of(game).team
    if end == "squid round":  # the last but one gets a squid, and person 0 pays the five others
        s = Sim(6, game, stacks=[9000] * 6, sides={"side": "squid", "side_amount": 50}, now=1_000_000.0 + seed)
        for i in (1, 2, 4, 5):
            s.t.round["people"][s.ids[i]] = 2
        s.t.round.update(total=12, remain=4)
        while s.t.hand:
            before = s.view()
            s.act("fold") if s.who() != s.ids[3] else move(s, False)
        return s, before, s.view()
    while True:
        seed += 1
        n = 4 if team else 3
        s = Sim(n, game, stacks=[2000, 900, 400, 400][:n] if end == "stack flip" else [200] * n if "all in" in end or twice == "ask" else [2000] * n, run_twice=twice, roll="ask" if end.startswith("roll") else "off", now=1_000_000.0 + seed)
        t, before = s.t, None
        if end in ("flip", "stack flip"):  # for a stack: with side pots, each told on its own
            t.command(t.host, {"type": "flip_start", "amount": 100, **({"of": s.ids[0]} if end == "stack flip" else {}), **({"double": True, "game": game[:]} if isinstance(game, Two) else {})}, s.now)
            while t.hand: move(s, False)
            s.now = t.own_until + .01; t.tick(s.now)
            before = s.view()
            for i in s.ids: t.flip and t.flip["answers"].get(i) is None and t.command(i, {"type": "flip_join", "yes": True}, s.now)
            while t.flip: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
            while t.hand: before = s.view(); s.now = t.next_event(s.now); t.tick(s.now)  # Crayfish: the dice of a flip, one after the other
            return s, before, s.view()
        while t.hand:
            before, h = s.view(), t.hand
            if h.waiting == "runs":
                for i in list(t.asked): t.asked and t.command(i, {"type": "run_twice", "yes": end == "twice"}, s.now)
            elif h.waiting in ("deal", "throw"):
                s.now = t.next_event(s.now); t.tick(s.now)
            elif h.view(None)["street"] == last and end.startswith("roll") and h.legal().get("call") and t.view_for(s.who(), s.now)["legal"].get("roll"):
                t.command(s.who(), {"type": "roll_offer", "turn_id": t.turn_id, "call": 50}, s.now)
            elif end == "fold" and h.legal()["call"]: s.act("fold")
            elif s.who() == s.ids[0] and h.legal()["call"] and not end.startswith("roll") and not team: s.act("fold")  # sees every hand open
            else: move(s, end not in ("fold", "showdown") and (h.view(None)["street"] == (last if end.startswith("roll") else street)))
        s.view(); after = s.view(); log = after["hand"]["log"][len(before["hand"]["log"]):]
        streets = sum(e["type"] == "street" for e in log)
        if end.startswith("roll") and not after["hand"].get("roll") or "all in" in end and end != "river all in" and not streets and not moves(game): continue
        return s, before, after


def one(job):
    game, end, seed = job
    s, before, after = ending(game, end, seed)
    with sync_playwright() as pw:
        p = Browser(pw, "laptop"); g = p.g
        p.still(before)
        given, rest = s.t.own_until - s.now, s.t.spare + REST[0]
        g.evaluate("()=>{window.__end=0;const f=()=>{if(performance.now()-window.__t>600&&(LIT?document.querySelectorAll('.side.lit').length==5:document.querySelector('.seat.win')))window.__end=performance.now();else requestAnimationFrame(f)};window.__t=performance.now();const o=document.querySelectorAll('.seat.win');o.forEach(e=>e.classList.remove('win'));requestAnimationFrame(f)}".replace("LIT", str(int(end == "squid round"))))
        now = int(max(after["now"], p.last[1] + (time.time() - p.last[0]) * 1000))  # an old state would be drawn at once
        p.give({**after, "now": now, "next_hand_at": now + 120_000})  # so nothing has to hurry
        g.wait_for_function("()=>window.__end", timeout=60_000)
        took = g.evaluate("(window.__end-window.__t)/1000")
        p.b.close()
        return game, end, took, given, len({(w.get('run'), w['half']) for w in after["hand"]["wins"]}), p.errs, rest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", default=",".join(READY)); ap.add_argument("--ends", default=",".join(ENDS)); ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(); bad = 0
    jobs = [(g, e, random.randrange(10**6)) for g in [Two(x[:-2]) if x.endswith("+2") else x for x in a.games.split(",")] for e in a.ends.split(",") if (e != "squid round" or game_of(g[:]).seats > 5) and not (game_of(g[:]).team and e in ("roll", "squid round")) and (g not in ONCE and not isinstance(g, Two) or e not in ("asked once", "twice"))]
    print(f"{'':26}page s  given s  left to read it")
    with ProcessPoolExecutor(a.workers) as ex:
        for game, end, took, given, wins, errs, rest in ex.map(one, jobs):
            left = given - took; fail = left < READING or errs or left > rest + 1.3; bad += bool(fail)
            print(f"{'FAIL' if fail else 'ok  '} {f'{game}':17} {end:12} {took:5.1f}   {given:5.1f}   {left:5.1f}  {wins} wins {errs or ''}", flush=True)
    print(f"{bad} problems"); sys.exit(bool(bad))
