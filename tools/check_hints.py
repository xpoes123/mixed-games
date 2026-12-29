"""What people tripped over in a long home game, on the real page: a turn nobody noticed, a game nobody knew, and so on.
  ~/code/games/games/venv/bin/python tools/check_hints.py [--size NAME] [--only again, names, lines, chips, same, bank, sides or unit] [--out DIR]   Pictures in ~/data/mixed-games/shots/hints"""
import argparse
import sys
from pathlib import Path

from check_house import House
from check_table import MEASURE, SIZES, Browser, SeatRequest, Sim, Two, digest, parse, sync_playwright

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


def names(p, need, shot):
    """The first hand of a game says what it is beside your cards. Tic Tac Drawmabacc has the draw in its short name, and on a phone two squares name the parts at the deal."""
    g = p.g; large = lambda: g.evaluate("!!document.querySelector('.ptable.large')")
    g.evaluate("localStorage.removeItem('poker.played')")
    for i, game in enumerate(("plo", "tictacbacc", "crayfish")):
        fresh(p, Sim(6, game, now=2e6 + 1e5 * i)); shot(f"first-{game}")
        line = g.locator(".made.first"); need(line.count() == 1 and len(line.inner_text()) > 20, f"{game}: no line in the first hand")
    fresh(p, Sim(6, "plo", now=2.5e6)); need(g.locator(".made.first").count() == 0, "plo: said a second time")
    s = Sim(4, Two("tictacbacc"), now=3e6); fresh(p, s, 1500)
    said = g.locator(".gamecall").inner_text(); shot("names-call")
    need("Tic Tac Draw Bacc" in said, f"the call says {said!r}"); need(large() or "Omaha + Draw + Bacc" in said, f"no parts on a phone: {said!r}")
    g.wait_for_timeout(2500); mine(p); shot("names")
    head = g.locator("#game b"); need("Draw Bacc ×2" in head.inner_text() and head.evaluate("e=>e.scrollWidth<=e.clientWidth+1"), f"the page head says {head.inner_text()!r}")
    bad = g.evaluate(MEASURE, s.view()); need(not bad, f"two squares: {bad}")


def lines(p, need, shot):
    """The best line of each square is lit from the first complete line on, until the hand is over, and never after a fold."""
    g = p.g; g.evaluate("localStorage.setItem('poker.played',JSON.stringify(['tictac','tesseract','tictacbacc']))"); g.reload(); g.wait_for_timeout(1500); p.sim = None
    lit = lambda: g.evaluate("[...document.querySelectorAll('.card.sure:not(.mine)')].reduce((n,e)=>(n[e.run||0]=(n[e.run||0]||0)+1,n),{})")
    for i, (game, runs) in enumerate((("tictac", 1), (Two("tictac"), 2), ("tesseract", 1))):
        s = Sim(4, game, now=2e6 + 1e5 * i); fresh(p, s); need(not lit(), f"{game:}: a line before the flop"); n = 0
        while s.t.hand:
            board = len(s.view()["hand"]["board"])
            if board > (4 if runs == 2 else 3) and board != n:
                n = board; p.push(); g.wait_for_timeout(2600); x = lit(); shot(f"line-{i}-{board}")
                need(len(x) == runs and all(v in ((1, 2, 3) if (game, board) == ("tesseract", 4) else (2, 3)) for v in x.values()) and (board < (16 if game == "tesseract" else 9) or set(x.values()) == {3}), f"{game:} with {board} cards: lit {x}")
                if board == (16 if game == "tesseract" else 9): break
            s.passive()
        while s.who() != s.ids[0]: s.passive()
        s.act("fold"); p.push(); g.wait_for_timeout(1200); need(not lit(), f"{game:}: lit after a fold")


def chips(p, need, shot):
    """The host says no to more chips: who asked is told, once, and nobody else."""
    g = p.g; s = Sim(4, now=2e6); s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now)
    s.t.command(s.ids[0], {"type": "rebuy", "amount": 2000}, s.now); fresh(p, s)
    s.t.command(s.ids[1], {"type": "rebuy_answer", "person": s.ids[0], "ok": False}, s.now); p.push(); g.wait_for_timeout(400)
    line = g.locator(".later .owed"); need("said no to 2,000 more" in line.inner_text(), f"the line says {line.inner_text()!r}"); shot("chips-no"); bad = g.evaluate(MEASURE, s.view()); need(not bad, f"the no: {bad}")
    line.click(); g.wait_for_timeout(300); need(not line.is_visible(), "it stays after a tap")


def same(p, need, shot):
    """Two requests under one name: the first can go as the same person."""
    g = p.g; s = Sim(4, now=2e6)
    for k in ("a", "b"): s.t.request(digest(k), parse(SeatRequest, {"name": "Ruben", "stack": 1000, "sides": list(s.t._asks().values())}), None, s.now)
    fresh(p, s); need(g.locator(".notice").get_by_text("Same person").count(), "no button for the same person"); shot("same")
    g.locator(".notice").get_by_text("Same person").first.click(); g.wait_for_timeout(300)
    need(p.sent[-1].get("type") == "decline" and p.sent[-1].get("same") is True, f"it sends {p.sent[-1:]}")


def bank(p, need, shot):
    """Who the bank is, and Book in white for the first three rounds of blackjack."""
    g = p.g; g.evaluate("localStorage.removeItem('poker.booked')")
    for i in range(4):
        s = House(n=4, bank=3, deck="9h 8c Td Th 6c 9d 5s 4c"); s.open(); s.version = 1000 * (i + 1); p.sim = s; p.still(s.view())
        if not i: need("against " + s.t.people[s.ids[3]].name in g.locator("body").inner_text(), "the bank has no name"); shot("bank-bets")
        for seat in range(3): s.bet(seat, 40)
        for _ in range(8):
            if s.view()["house"]["to_act"] == 0: break
            s.do("stand")
        s.version += 10; p.still(s.view()); b = g.locator(".act21 .book"); b.wait_for(); g.wait_for_timeout(600); white = b.evaluate("e=>getComputedStyle(e).backgroundColor"); shot(f"bank-{i}")
        need((white == "rgb(255, 255, 255)") == (i < 3), f"round {i + 1}: Book is {white}")


def sides(p, need, shot):
    """A tap on the flame says how a hand is won and when it ends. The question of stand-up begins with what you have to do."""
    g = p.g
    for i in range(2):
        s = Sim(6, now=2e6 + 1e5 * i, sides={"hot_streak": 25}); s.t.streak = {"person": s.ids[2 * i], "won": 2}; fresh(p, s)
        g.locator(".run small").click(); g.wait_for_timeout(400); said = g.locator("#toast").inner_text(); shot(f"streak-{i}"); need("more than half of the main pot" in said and "ends" in said, f"the flame says {said!r}")
        r = g.evaluate("(()=>{const r=document.createRange();r.selectNodeContents(document.querySelector('#toast'));const b=r.getBoundingClientRect();return [b.left,b.right,innerWidth]})()"); need(r[0] >= 0 and r[1] <= r[2], f"cut: {r}")
    s = Sim(4, now=3e6); s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now); s.t.command(s.ids[1], {"type": "settings", "side": "stand", "side_amount": 50}, s.now); fresh(p, s)
    g.locator(".notice button").first.click(); g.wait_for_timeout(500); said = g.locator("dialog[open]").inner_text(); shot("standup"); need("Win the biggest share of the main pot to sit down. The last one standing pays" in said, f"the question is {said!r}")


def unit(p, need, shot):
    """U by accident: the first time it says the way back."""
    g = p.g; fresh(p, Sim(4, now=2e6)); g.evaluate("localStorage.removeItem('poker.unit')")
    for want in ("Amounts in big blinds. U changes back.", "Amounts: ", "Amounts: "):
        g.keyboard.press("u"); g.wait_for_timeout(300); said = g.locator(".msg").inner_text(); need(said.startswith(want), f"U says {said!r}, not {want!r}")
        if want.endswith("back."): shot("unit")


PARTS = {"again": again, "names": names, "lines": lines, "chips": chips, "same": same, "bank": bank, "sides": sides, "unit": unit}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--size"); ap.add_argument("--only"); ap.add_argument("--out", type=Path, default=OUT); a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in [a.size] if a.size else ["360x560", "390x664", "1366x768"]:
            for part in [a.only] if a.only else PARTS:
                bad = []
                p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
                p.g.set_default_timeout(8000)
                try: PARTS[part](p, lambda ok, what: ok or bad.append(what), lambda name: p.g.screenshot(path=a.out / f"{name}-{size}.png"))
                except Exception as e:  # noqa: BLE001
                    p.g.screenshot(path=a.out / f"FAIL-{part}-{size}.png"); bad.append(f"{type(e).__name__} {str(e)[:500]}")
                bad += p.errs
                p.b.close()
                wrong += len(bad)
                print(size, part, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
