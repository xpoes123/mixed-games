"""A second scorer for open-face, written the slow and plain way from docs/OFC.md: it tries every card for every joker, and shares nothing with poker/ofc.py."""
from itertools import product

RANK = {r: n for n, r in enumerate("23456789TJQKA", 2)}
DECK = [r + s for r in RANK for s in "shdc"]


def plain(cards):
    ranks = sorted((RANK[c[0]] for c in cards), reverse=True)
    by = sorted(ranks, key=lambda r: (ranks.count(r), r), reverse=True)
    same = sorted((ranks.count(r) for r in set(ranks)), reverse=True)
    if len(cards) == 3:
        return [{1: 0, 2: 1, 3: 3}[same[0]], *by]
    flush = len({c[1] for c in cards}) == 1
    if ranks == [14, 5, 4, 3, 2]:
        by, straight = [5, 4, 3, 2, 1], True
    else:
        straight = len(set(ranks)) == 5 and ranks[0] - ranks[4] == 4
    kind = 8 if straight and flush else 7 if same[0] == 4 else 6 if same == [3, 2] else 5 if flush else 4 if straight else 3 if same[0] == 3 else 2 if same[:2] == [2, 2] else 1 if same[0] == 2 else 0
    return [kind, *by]


def as_any(cards):
    """Every hand the row can be."""
    real, wild = [c for c in cards if c[0] != "X"], sum(c[0] == "X" for c in cards)
    return [plain([*real, *more]) for more in product(DECK, repeat=wild) if len({*real, *more}) == len(cards)]


def not_less(behind, before):
    return behind[:len(before)] >= before


def hand(rows):
    """[front, middle, back], or None for a foul."""
    front, middle, back = map(as_any, rows)
    b = max(back)
    m = max((v for v in middle if v <= b), default=None)
    f = m and max((v for v in front if not_less(m, v)), default=None)
    return [f, m, b] if f else None


def bonus(row, v):
    if row == 0:
        return v[1] + 8 if v[0] == 3 else max(0, v[1] - 5) if v[0] == 1 else 0
    n = [0, 0, 0, 0 if row == 2 else 1, 2, 4, 6, 10, 15][v[0]]
    n = 25 if v[0] == 8 and v[1] == 14 else n
    return n * 2 if row == 1 else n


def against(x, y):
    """Points for the first of two hands of three rows each."""
    a, b = hand(x), hand(y)
    if not a and not b:
        return 0
    if not a or not b:
        good = a or b
        n = 6 + sum(bonus(i, v) for i, v in enumerate(good))
        return n if a else -n
    won = sum(p > q for p, q in zip(a, b)) - sum(p < q for p, q in zip(a, b))
    return won + (3 if won == 3 else -3 if won == -3 else 0) + sum(bonus(i, v) for i, v in enumerate(a)) - sum(bonus(i, v) for i, v in enumerate(b))


def told(hands):
    """How everybody's points stand after each part of the end: [(part, row, points)], a part "row", "extra" for its royalties, or "scoop". Fouled everybody: nothing."""
    v, n = [hand(h) for h in hands], len(hands)
    points, out = [0] * n, []

    def part(name, row, of):
        """of(i, j): what the one gets from the other."""
        more = [sum(of(i, j) for j in range(n) if j != i) for i in range(n)]
        points[:] = [a + b for a, b in zip(points, more)]
        if name == "row" or any(more):
            out.append((name, row, points[:]))

    def beats(i, j, row):
        return 0 if not v[i] and not v[j] else 1 if not v[j] else -1 if not v[i] else (v[i][row] > v[j][row]) - (v[i][row] < v[j][row])

    for row in range(3) if any(v) else ():
        part("row", row, lambda i, j: beats(i, j, row))
        part("extra", row, lambda i, j: (bonus(row, v[i][row]) if v[i] else 0) - (bonus(row, v[j][row]) if v[j] else 0))
    part("scoop", None, lambda i, j: {3: 3, -3: -3}.get(sum(beats(i, j, r) for r in range(3)), 0))
    return out
