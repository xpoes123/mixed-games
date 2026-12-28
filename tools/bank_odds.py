"""How fair are the two games with a bank? Everything as the player's edge in percent of the first bet: minus is good for the bank.
  .venv/bin/python tools/bank_odds.py            baccarat exactly, blackjack by the best play and by 100 million rounds for each way to play
  .venv/bin/python tools/bank_odds.py --same     only: does the second copy of the blackjack rules (bank_odds.c, needs gcc) pay what the real code pays?
Run it after a change to the rules in poker/house.py, and correct MEASURED, EDGE in poker/house.py, docs/SPEC.md and static/rules.js. tests/test_house_odds.py fails when the rules move."""
import argparse
import math
import random
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker.engine import IllegalAction  # noqa: E402, F401
from poker.house import EDGE, GAMES, Round, banker_draws, points, worth  # noqa: E402, F401

CARDS = [r + s for r in "A23456789TJQK" for s in "cdhs"]
OURS = (2, 0, 1, 2, 1, 0)  # packs, bank draws on soft 17, double after a split, hands after splits, split aces play on, surrender
MEASURED = {"player": .034, "banker": -.034, "tie": -.046, "perfect": -EDGE["blackjack"][0], "chart": -.077, "friend": -EDGE["blackjack"][1]}  # the page shows EDGE of poker/house.py


def baccarat_deals(packs: int = 1):
    """Every way a round can go: ((player's cards, banker's cards) as points, probability). Exact, no card comes twice."""
    count, n = [16 * packs] + [4 * packs] * 9, 52 * packs

    def draw(k):
        for v in range(10):
            if count[v]:
                p = count[v] / (n - k)
                count[v] -= 1
                yield v, p
                count[v] += 1
    for a, p1 in draw(0):
        for b, p2 in draw(1):
            for c, p3 in draw(2):
                for d, p4 in draw(3):
                    p, player, banker = p1 * p2 * p3 * p4, (a + c) % 10, (b + d) % 10
                    if max(player, banker) >= 8:
                        yield ((a, c), (b, d)), p
                        continue
                    for t, p5 in draw(4) if player <= 5 else [(None, 1)]:
                        mine = (a, c) if t is None else (a, c, t)
                        if banker_draws(banker, t):
                            for u, p6 in draw(4 + (t is not None)):
                                yield (mine, (b, d, u)), p * p5 * p6
                        else:
                            yield (mine, (b, d)), p * p5


def baccarat_ends(packs: int = 1) -> Counter:
    """(player's total, banker's, cards of each) -> probability."""
    out = Counter()
    for (a, b), p in baccarat_deals(packs):
        out[sum(a) % 10, sum(b) % 10, len(a), len(b)] += p
    return out


def real_baccarat(player: int, banker: int, cards_p: int, cards_b: int, bet: int = 20) -> dict:
    """What the real code pays for this end."""
    r = Round.new("x", "baccarat", [(s, 10**6) for s in range(4)], 0, 10**6)
    r.bets = {1: [bet, "player"], 2: [bet, "banker"], 3: [bet, "tie"]}
    codes = lambda total, n: ["K"] * (n - 1) + ["KA23456789"[total]]  # noqa: E731
    r.deck = {"cards": [c + "s" for c in codes(player, cards_p) + codes(banker, cards_b)], "salts": [], "order": []}
    r.sides.update(player=list(range(cards_p)), banker=list(range(cards_p, cards_p + cards_b)))
    return {spot: r.nets()[s] / bet for s, (_, spot) in r.bets.items()}


def baccarat_edges(bet: int = 20) -> dict:
    out = Counter()
    for end, p in baccarat_ends().items():
        for spot, net in real_baccarat(*end, bet).items():
            out[spot] += 100 * p * net
    return dict(out)


def candidates(packs: int = 1) -> list:
    """Other payouts: (words, player, banker), (words, tie)."""
    ends = list(baccarat_ends(packs).items())
    ev = lambda f: 100 * sum(p * f(a, b, x, y) for (a, b, x, y), p in ends)  # noqa: E731
    sign = lambda a, b: (a > b) - (a < b)  # noqa: E731
    player, banker = ev(lambda a, b, x, y: sign(a, b)), lambda f: ev(lambda a, b, x, y: f(b) if b > a else -(a > b))
    sides = [("even money", player, -player), ("5 % off every banker win", player, banker(lambda t: .95)), ("banker pays half with 6", player, banker(lambda t: .5 if t == 6 else 1)),
             ("banker's 7 with three cards gives the bet back", player, ev(lambda a, b, x, y: 0 if b == 7 and y == 3 and b > a else sign(b, a)))]
    for words, ties in (("a tie at 8 is the player's", {8}), ("a tie at 9 is the player's", {9}), ("ties at 3 and 5 are the player's", {3, 5}), ("ties at 0 to 2 are the player's", {0, 1, 2})):
        e = ev(lambda a, b, x, y: sign(a, b) or a in ties)
        sides.append((words, e, -e))
    tie = [(f"{n} to 1", ev(lambda a, b, x, y: n if a == b else -1)) for n in (8, 9, 10)]
    tie += [("9 to 1, 14 to 1 at 0 to 2", ev(lambda a, b, x, y: -1 if a != b else 14 if a < 3 else 9)), ("9 to 1, 10 to 1 from 6 up", ev(lambda a, b, x, y: -1 if a != b else 10 if a > 5 else 9)),
            ("9 to 1, 11 to 1 with six cards", ev(lambda a, b, x, y: -1 if a != b else 11 if x == y == 3 else 9))]
    return [sides, tie]


# ---- blackjack ----

def chart(total, soft, pair, double, split, up):
    """The usual chart for two packs. Aces are 1 in `pair` and 11 in `up`. The same as in bank_odds.c."""
    if split and (pair in (1, 8) or pair in (2, 3, 6) and up <= 7 or pair == 4 and up in (5, 6) or pair == 7 and up <= 8 or pair == 9 and up != 7 and up <= 9):
        return "split"
    if soft:
        if double and (total == 18 and 3 <= up <= 6 or total == 17 and 3 <= up <= 6 or total in (15, 16) and 4 <= up <= 6 or total in (13, 14) and up in (5, 6)):
            return "double"
        return "stand" if total >= 19 or total == 18 and up <= 8 else "hit"
    if double and (total == 11 or total == 10 and up <= 9 or total == 9 and up <= 6):
        return "double"
    return "stand" if total >= 17 or total >= 13 and up <= 6 or total == 12 and 4 <= up <= 6 else "hit"


def real_blackjack(deck: list[str], players: int, bet: int = 100, cap: int = 10**7) -> list[int]:
    """The nets of one round of the real code, everybody by the chart."""
    r = Round.new("x", "blackjack", [(s, 10**7) for s in range(players + 1)], 0, cap)
    r.bets = {s: [bet, "hand"] for s in r.players}
    r.deck = {"cards": deck, "salts": [""] * len(deck), "order": list(range(len(deck)))}
    r.deal_next()
    while not r.done:
        seat, i = r.at
        cards, legal = r._codes(r.hands[seat][i]["cards"]), r.legal()
        total, soft = worth(cards)
        up = worth(r._codes(r.sides["bank"][:1]))[0]
        r.act(seat, chart(total, soft, worth(cards[:1])[0] % 10 or 10 if cards[0][0] != "A" else 1, legal["double"], legal["split"], up))
    return list(r.nets().values())


def build(folder: str) -> str:
    subprocess.run(["gcc", "-O2", "-o", f"{folder}/odds", str(Path(__file__).with_name("bank_odds.c")), "-lm"], check=True)
    return f"{folder}/odds"


def run(exe: str, *args, given: str = "") -> str:
    return subprocess.run([exe, *map(str, args)], input=given, capture_output=True, text=True, check=True).stdout


def same(exe: str, rounds: int = 20000) -> None:
    rng = random.Random(5)
    for players, cap in ((1, 0), (5, 0), (5, 750), (5, 900)):
        decks = [rng.sample(CARDS * 2, 104) for _ in range(rounds)]
        lines = run(exe, "same", *OURS, "chart", players, cap, given="\n".join(" ".join(str(min(10, "A23456789TJQK".index(c[0]) + 1)) for c in d) for d in decks)).splitlines()
        wrong = sum(real_blackjack(d, players, cap=cap or 10**7) != [int(x) for x in line.split()] for d, line in zip(decks, lines, strict=True))
        print(f"the real code and the copy, {players} players, cap {cap or 'none'}: {rounds} rounds, {wrong} differ")
        if wrong:
            sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--same", action="store_true")
    ap.add_argument("--rounds", type=int, default=100_000_000)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    if not a.same:
        print("BACCARAT, exact")
        for packs in (1, 8):
            sides, tie = candidates(packs)
            print(f"  {packs} pack{'s' * (packs > 1)}: player  banker")
            for words, p, b in sides:
                print(f"    {words:48} {p:+.3f}  {b:+.3f}")
            for words, t in tie:
                print(f"    tie {words:44} {t:+.3f}")
        print("  the real code:", {k: round(v, 3) for k, v in baccarat_edges().items()})
    assert GAMES["blackjack"]["packs"] == OURS[0]
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(a.workers) as ex:
        exe = build(folder)
        same(exe)
        if a.same:
            return
        print("BLACKJACK: best play exact; the chart, a sensible friend and somebody who plays like the bank, simulated (+/- two standard errors)")
        rules = [("two packs, split aces play on: OURS", OURS), ("the same with surrender", (2, 0, 1, 2, 1, 1)), ("two packs, split aces get one card", (2, 0, 1, 2, 0, 0)), ("the same with surrender", (2, 0, 1, 2, 0, 1)),
                 ("no double after a split", (2, 0, 0, 2, 1, 0)), ("ours, up to four hands", (2, 0, 1, 4, 1, 0)), ("ours, bank draws on soft 17", (2, 1, 1, 2, 1, 0)), ("one pack, split aces play on", (1, 0, 1, 2, 1, 0)),
                 ("one pack, split aces get one card", (1, 0, 1, 2, 0, 0)), ("one pack, no double after a split", (1, 0, 0, 2, 0, 0)), ("four packs, split aces play on", (4, 0, 1, 2, 1, 0)), ("six packs, split aces get one card", (6, 0, 1, 2, 0, 0))]

        def line(item):
            words, r = item
            n = a.rounds if r == OURS else a.rounds // 4
            out = [run(exe, "sim", *r, way, 1, 0, n, 1).split() for way in ("chart", "friend", "bank")]
            best = "" if r[3] > 2 else f"{float(run(exe, 'exact', *r)):+.3f}"
            return f"  {words:38} best {best:7}" + "".join(f"  {way} {float(m):+.3f} ({2 * float(e):.3f})" for way, (m, e, _) in zip(("chart", "friend", "like the bank"), out))

        for text in ex.map(line, rules):
            print(text, flush=True)
        print("  ours with five players who bet 100 each, by the cap (750 is the least that takes these bets):")

        def tight(cap):
            out = [run(exe, "sim", *OURS, way, 5, cap, a.rounds // 10, 1).split() for way in ("chart", "friend")]
            return f"    cap {cap or 'none':5}" + "".join(f"  {way} {float(m):+.3f} ({2 * float(e):.3f}), {float(no):4.1f} % of doubles and splits refused" for way, (m, e, no) in zip(("chart", "friend"), out))

        for text in ex.map(tight, (750, 800, 900, 1000, 1250, 1500, 0)):
            print(text, flush=True)
        print("  what rounding a blackjack down would cost, in percent of the bet: " + ", ".join(f"bet {b}: {100 * natural_only() * .5 / b:.2f}" for b in (1, 3, 5, 25, 101)))


def natural_only() -> float:
    """How often a player has a blackjack and the bank has none, two packs."""
    p = 2 * 8 * 32 / (104 * 103)
    return p * (1 - 2 * 7 * 31 / (102 * 101))


if __name__ == "__main__":
    assert math.isclose(sum(baccarat_ends().values()), 1)
    main()
