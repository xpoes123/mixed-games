"""What people tripped over in a long home game, on the real page: a turn nobody noticed, a game nobody knew, and so on.
  ~/code/games/games/venv/bin/python tools/check_hints.py [--size NAME] [--only again]   Pictures in ~/data/mixed-games/shots/hints"""
import argparse
import sys
from pathlib import Path

from check_table import MEASURE, SIZES, Browser, Sim, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/hints"
SIZES.update({"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)})
CALLS = "()=>window.played.filter(x=>x==='turnnote').length"
MOVES = "()=>document.getAnimations().filter(a=>a.effect.getTiming().iterations===2&&a.effect.getTiming().duration===420).map(a=>a.effect.target.className)"


def fresh(p, sim, wait=2600):
    """Another table for the same page, later than the last."""
    was, p.sim = p.sim, sim
    if was:
        sim.version, late = was.version, was.now + 90 - sim.now
        assert late < 0, "a new table must begin later: give Sim(now=...)"
    p.push()
    p.g.wait_for_timeout(wait)


def mine(p, wait=900):
    while p.sim.who() != p.sim.ids[0]: p.sim.passive()
    p.push()
    p.g.wait_for_timeout(wait)


def again(p, need, shot):
    g = p.g
    late = lambda n=0: 2e6 + 1e5 * n
    def count(ms, want, what, pulse=None):
        g.evaluate("window.played=[]")
        at, moved = 0, []
        while at < ms:
            g.wait_for_timeout(250); at += 250; moved += g.evaluate(MOVES)
        need(g.evaluate(CALLS) == want, f"{what}: said {g.evaluate(CALLS)} times, not {want}")
        if pulse is not None: need(any(pulse in x for x in moved), f"{what}: {pulse} does not pulse: {set(moved)}")
        else: need(not moved, f"{what}: something pulses: {set(moved)}")
    fresh(p, Sim(4, "plo", now=late())); mine(p)
    count(13000, 1, "a turn", "go")
    count(5000, 0, "the same turn")
    p.sim.act("call"); mine(p)
    g.mouse.click(8, p.h - 4); g.wait_for_timeout(100)
    count(6000, 0, "just touched")
    s = Sim(4, "pass49", now=late(1)); fresh(p, s)
    while not s.t.passing: s.passive()
    p.push(); g.wait_for_timeout(900)
    need(g.locator(".pills .dr").is_visible(), "no pass"); count(13000, 1, "a pass", "dr"); shot("again-pass")
    s = Sim(4, "drawmaha", now=late(2)); fresh(p, s)
    while not (s.t.hand.view(None)["street"] == "draw" and s.who() == s.ids[0]): s.passive()
    p.push(); g.locator(".pills .dr").wait_for(); g.wait_for_timeout(300); count(13000, 1, "a draw", "dr")
    s = Sim(4, "plo", now=late(3), sides={"games": ["nlhe", "plo"], "choice": "hand"}); fresh(p, s)
    for _ in range(9):
        if s.t.choosing and s.t.choosing["person"] == s.ids[0]: break
        if s.t.choosing: s.t.command(s.t.choosing["person"], {"type": "choose_game", "game": "plo"}, s.now)
        while s.t.hand: s.act("fold")
        s.next()
    p.push(); g.locator(".question").wait_for(); g.wait_for_timeout(300); count(13000, 1, "the choice of a game", "btn")
    s = Sim(3, "auction", now=late(4), auction=True); fresh(p, s)
    g.locator("section.bar.bidding").wait_for(); g.wait_for_timeout(300); count(12000, 1, "bids", "go")


PARTS = {"again": again}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--size"); ap.add_argument("--only"); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in [a.size] if a.size else ["360x560", "390x664", "1366x768"]:
            for part in [a.only] if a.only else PARTS:
                bad = []
                p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
                p.g.set_default_timeout(8000)
                try: PARTS[part](p, lambda ok, what: ok or bad.append(what), lambda name: p.g.screenshot(path=OUT / f"{name}-{size}.png"))
                except Exception as e:  # noqa: BLE001
                    p.g.screenshot(path=OUT / f"FAIL-{part}-{size}.png"); bad.append(f"{type(e).__name__} {str(e)[:500]}")
                bad += p.errs
                p.b.close()
                wrong += len(bad)
                print(size, part, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
