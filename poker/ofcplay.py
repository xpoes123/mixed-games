"""How to set the cards of open-face Chinese: what bots do, and what happens to somebody whose time runs out. Works on card codes alone and
knows nothing of tables or decks, so it cannot use a card that its seat is not shown."""
import random
from itertools import combinations, islice, permutations, product

from poker.ofc import JOKERS, ROOM, _chain, best, fantasy_for, is_foul, royalty, score, stays
from poker.engine import CARDS

FOUL = -16  # what a fouled hand is thought to cost: six points, and the royalties of the others
LAND = {14: 14, 15: 16, 16: 18, 17: 21}  # and what Fantasyland is worth, in points
STAY = 9
DRAWN = (0, 4, 7, 8, 8, 8)  # by empty places in a row: how many cards it is thought to choose from. More than its share, as every card can go to any row
KEEP = 12  # ways to set the cards that are looked at longer
TOP = 40  # Fantasyland: so many of the strongest fives of each kind are tried
PAIRS = 300


def strength(row: int, value: tuple) -> float:
    """About the chance to win this row, twice as much for each step of the kind of hand."""
    kind, high = value[0], value[1] / 14
    return (kind * 1.6 + high if row == 0 else kind * .32 + high * .25 if row == 1 else kind * .28 + high * .22) - (.9 if row else 0)


def gain(values: list[tuple], landed: bool = False) -> float:
    """What a legal hand is worth. `landed`: it is a Fantasyland hand already."""
    more = STAY * stays(values) if landed else LAND.get(fantasy_for(values[0]), 0)
    return sum(royalty(i, v) + strength(i, v) for i, v in enumerate(values)) + more


def choose(rows: list[list[str]], hand: list[str], dead: list[str] = (), jokers: bool = False, tries: int = 16, rng: random.Random | None = None) -> list[list[int]]:
    """Which of `hand` go to the front, the middle and the back, as places in it. `dead`: other cards that this seat has seen."""
    if len(hand) > 5:
        return _fantasy(hand)
    rng = rng or random.Random(len(dead))
    rounds = (13 - sum(map(len, rows)) - (5 if len(hand) == 5 else 2)) // 2  # that still come after this one
    ways, seen = [], set()
    for kept in combinations(range(len(hand)), 5 if len(hand) == 5 else 2):
        for spots in product(range(3), repeat=len(kept)):
            put = [[k for k, s in zip(kept, spots) if s == row] for row in range(3)]
            if any(len(rows[i]) + len(put[i]) > ROOM[i] for i in range(3)):
                continue
            after = [[*rows[i], *(hand[k] for k in put[i])] for i in range(3)]
            if (key := tuple(tuple(sorted(r)) for r in after)) not in seen:
                seen.add(key)
                ways.append((put, after))
    fine = [w for w in ways if not is_foul(w[1])] or ways
    if not rounds:
        return max(fine, key=lambda w: FOUL if is_foul(w[1]) else gain([x.value for x in score(w[1]).rows]))[0]
    known = {*hand, *dead, *(c for r in rows for c in r)}
    deck = [c for c in (*CARDS, *(JOKERS if jokers else ())) if c not in known]
    draws = [rng.sample(deck, min(len(deck), max(DRAWN))) for _ in range(tries)]
    spread = {}  # (row, its cards) -> for each draw what it can become, best first. Many ways share a row

    def futures(i, cards):
        key = i, tuple(sorted(cards))
        if key not in spread:
            free = ROOM[i] - len(cards)
            spread[key] = free, min(DRAWN[free], 3 * rounds), {}
        free, n, done = spread[key]
        for k, d in enumerate(draws):
            if k not in done:
                done[k] = sorted({best([*cards, *more]).value for more in combinations(d[:n], free)}, reverse=True)
            yield done[k]

    def expect(after, tries):
        total = 0.0
        if rounds == 1:  # one more time: every way to set the three cards
            open_rows = [i for i in range(3) for _ in range(ROOM[i] - len(after[i]))]
            for d in draws[:tries]:
                most = FOUL
                for a, b in {(a, b) for a, b in permutations(d[:3], 2)} if open_rows[0] != open_rows[1] else combinations(d[:3], 2):
                    chain = _chain([[*after[i], *(c for c, row in ((a, open_rows[0]), (b, open_rows[1])) if row == i)] for i in range(3)])
                    if chain:
                        most = max(most, gain([x.value for x in chain]))
                total += most
            return total / tries
        for front, middle, back in islice(zip(*(futures(i, after[i]) for i in range(3))), tries):
            b = back[0]
            m = next((v for v in middle if v <= b), None)
            f = m and next((v for v in front if v <= m), None)
            total += gain([f, m, b]) if f else FOUL
        return total / tries

    if len(fine) > KEEP:  # a short look at all of them, a longer one at the best
        fine = sorted(fine, key=lambda w: -expect(w[1], tries // 4 + 1))[:KEEP]
    return max(fine, key=lambda w: expect(w[1], tries))[0]


def _fantasy(hand: list[str]) -> list[list[int]]:
    """The best 13 of 14 to 17 cards, nearly always: of each kind of hand only the strongest are tried in the back and in the middle."""
    kinds, every = {}, []
    for five in combinations(range(len(hand)), 5):
        value = best([hand[k] for k in five]).value
        every.append((value, sum(1 << k for k in five), five))
        kinds.setdefault(value[0], []).append(every[-1])
    fives = sorted((x for some in kinds.values() for x in sorted(some, reverse=True)[:TOP]), reverse=True)
    pairs = [(royalty(2, b[0]) + royalty(1, m[0]) + STAY * (b[0][0] >= 7) + strength(1, m[0]) + strength(2, b[0]), b, m)
             for n, b in enumerate(fives) for m in fives[n + 1:] if not b[1] & m[1]]
    most, found = None, None
    for worth, b, m in sorted(pairs, key=lambda x: -x[0])[:PAIRS]:
        rest = [k for k in range(len(hand)) if not (b[1] | m[1]) >> k & 1]
        for three in combinations(rest, 3):
            f = best([hand[k] for k in three], m[0])
            if f and (most is None or (total := worth - STAY * (b[0][0] >= 7) + royalty(0, f.value) + strength(0, f.value) + STAY * stays([f.value, m[0], b[0]])) > most):
                most, found = total if most is not None else worth, [list(three), list(m[2]), list(b[2])]
    return found or _legal(hand, sorted(every, reverse=True)) or [[0, 1, 2], [3, 4, 5, 6, 7], [8, 9, 10, 11, 12]]


def _legal(hand: list[str], fives: list) -> list[list[int]] | None:
    """Poor cards: any way that is no foul, the best back first. None: there is none."""
    for n, b in enumerate(fives):
        for m in fives[n + 1:]:
            if not b[1] & m[1]:
                rest = [k for k in range(len(hand)) if not (b[1] | m[1]) >> k & 1]
                for three in combinations(rest, 3):
                    if best([hand[k] for k in three], m[0]):
                        return [list(three), list(m[2]), list(b[2])]
    return None
