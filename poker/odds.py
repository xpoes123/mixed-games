"""What a hand is worth, by dealing the rest of it many times. For every recipe, new ones too: the parts of the pot, the boards, the squares, dice, draws and passes all count.

Knows cards and recipes only, never a hand, a table or a clock. The hand types of hands.py say who wins, but take a hundred times longer than a bot has;
so the same rules stand here once more, over tables of numbers. tests/test_odds.py compares them with hands.py for every recipe it draws, and a part of the pot
that is not known here is asked of hands.py, with fewer tries.

A card is a number: rank * 4 + suit, a deuce is 0 to 3."""
from collections import Counter
from functools import cache
from itertools import combinations, combinations_with_replacement

from poker.hands import LINES, LINES4, RANKS, hand_type
from poker.recipes import Recipe, hands as hands_of

SUITS = "cdhs"
DECK = range(52)
KEY = [5 ** (c // 4) for c in DECK]  # the sum of five of these says which ranks they are
POINT = [(1 if c // 4 == 12 else 0 if 9 <= c // 4 <= 11 else c // 4 + 2) for c in DECK]  # ace 1, two to ten, pictures 0
TEN = [10 if 9 <= c // 4 <= 11 else p for c, p in zip(DECK, POINT)]  # as in blackjack
WORK = 20000  # what one decision may cost: about 5 ms on a desktop, two or three times that on a small server. See `tries`
LEAST = 40


def card(text: str) -> int:
    return RANKS.index(text[0]) * 4 + SUITS.index(text[1])


def _tables():
    """{sum of KEY: how good}, for five cards and for five of a suit. A higher number is a better hand."""
    def straight(ranks):
        return 3 if ranks == [12, 3, 2, 1, 0] else ranks[0] if all(a - b == 1 for a, b in zip(ranks, ranks[1:])) else None
    worth = {}
    for ranks in combinations_with_replacement(range(12, -1, -1), 5):
        count = Counter(ranks)
        if max(count.values()) == 5:
            continue
        shape = tuple(sorted(count.values(), reverse=True))
        order, top = sorted(count, key=lambda r: (-count[r], -r)), straight(list(ranks))
        key = sum(5 ** r for r in ranks)
        kind = {(1, 1, 1, 1, 1): 0, (2, 1, 1, 1): 1, (2, 2, 1): 2, (3, 1, 1): 3, (3, 2): 6, (4, 1): 7}[shape]
        worth[0, key] = (4, [top]) if top is not None else (kind, order)
        if kind == 0:
            worth[1, key] = (8, [top]) if top is not None else (5, order)
    place = {repr(v): n for n, v in enumerate(sorted(map(list, worth.values())), 1) for v in [tuple(v)]}
    return tuple({key: place[repr(v)] for (suited, key), v in worth.items() if suited == s} for s in (0, 1))


PLAIN, SUITED = _tables()


def _start(a: int, b: int) -> float:
    """Two cards before there is a board: high, paired, of a suit, close together."""
    high, low = max(a // 4, b // 4), min(a // 4, b // 4)
    return 10 + high if high == low else (high + low) / 2 + 2 * ((a ^ b) & 3 == 0) + max(0, 3 - (high - low))


START = [[_start(a, b) for b in DECK] for a in DECK]


class Board:
    """The cards that lie there and count, ready to be asked for the best hand with two others."""

    def __init__(self, cards, lines=None, out=()):
        n = len(cards)
        threes = [t for t in lines if t[0] < n and t[1] < n and t[2] < n] if lines else list(combinations([c for i, c in enumerate(cards) if i not in out], 3)) if n > 2 else ()
        self.cards, self.keys, self.suited, self.memo = [c for i, c in enumerate(cards) if i not in out], set(), {}, {}
        for t in threes:
            a, b, c = (cards[t[0]], cards[t[1]], cards[t[2]]) if lines else t
            key = KEY[a] + KEY[b] + KEY[c]
            self.keys.add(key)
            if a & 3 == b & 3 == c & 3:
                self.suited.setdefault(a & 3, []).append(key)
        self.fours = self.lows = None

    def two(self, a, b):
        """The best hand of these two and three of the board."""
        key = KEY[a] + KEY[b]
        best = self.memo.get(key)
        if best is None:
            best = self.memo[key] = max([PLAIN[key + k] for k in self.keys])
        if self.suited and (a ^ b) & 3 == 0 and a & 3 in self.suited:
            return max(best, max([SUITED[key + k] for k in self.suited[a & 3]]))
        return best

    def any(self, a, b):
        """The best of these two and the board, as in Hold'em: it may use one of them or none."""
        best = self.two(a, b)
        if len(self.cards) > 3:
            if self.fours is None:
                self.fours = [(sum(KEY[c] for c in four), four[0] & 3 if len({c & 3 for c in four}) == 1 else -1) for four in combinations(self.cards, 4)]
                five = self.cards if len(self.cards) == 5 else None
                self.whole = 0 if not five else _five(five)
            for c in (a, b):
                key = KEY[c]
                for k, suit in self.fours:
                    v = SUITED[key + k] if suit == c & 3 else PLAIN[key + k]
                    if v > best:
                        best = v
            if self.whole > best:
                return self.whole
        return best


def _five(five):
    key = sum([KEY[c] for c in five])
    return SUITED[key] if len({c & 3 for c in five}) == 1 else PLAIN[key]


def _most(cards):
    """The best five of any number of cards. With fewer than five only how many are alike."""
    count = Counter([c // 4 for c in cards])
    if len(cards) < 5:
        return sum([n * n for n in count.values()])
    def run(ranks):
        return next((sum([5 ** (top - i) for i in range(5)]) for top in range(12, 3, -1) if all([top - i in ranks for i in range(5)])), sum([5 ** r for r in (12, 0, 1, 2, 3)]) if {12, 0, 1, 2, 3} <= set(ranks) else None)
    suits = Counter([c & 3 for c in cards])
    suit = [{c // 4 for c in cards if c & 3 == s} for s, n in suits.items() if n > 4]
    got = [SUITED[run(one) or sum([5 ** r for r in sorted(one)[-5:]])] for one in suit]
    if line := run(count):
        got.append(PLAIN[line])
    first, *rest = sorted(count, key=lambda r: (-count[r], -r))
    if count[first] == 4:
        five = [first] * 4 + [max(rest)]
    elif count[first] == 3 and rest and count[rest[0]] > 1:
        five = [first] * 3 + [max(r for r in rest if count[r] > 1)] * 2
    elif count[first] == 2 and count[rest[0]] == 2:
        five = [first] * 2 + [rest[0]] * 2 + [max(rest[1:])]
    else:
        five = [first] * count[first] + sorted(rest, reverse=True)[:5 - count[first]]
    return max([*got, PLAIN[sum([5 ** r for r in five])]])


LOW = [1 << (c // 4 + 1) % 13 if c // 4 in (12, 0, 1, 2, 3, 4, 5, 6) else 0 for c in DECK]  # ace 1, two 2, three 4, up to eight 128. 0: too high for a low


def _lows(cards) -> list[int]:
    """Three different ranks of the board, eight or lower, each three once."""
    return [a | b | c for a, b, c in combinations(sorted({LOW[c] for c in cards} - {0}), 3)]


def _low(hand, threes) -> int | None:
    """Eight or better, with exactly two of the hand. The highest card counts first, so of two lows the smaller number is better, and here more is better. None: no low."""
    twos = [a | b for a, b in combinations({LOW[c] for c in hand} - {0}, 2)]
    return max([256 - (two | three) for three in threes for two in twos if not two & three], default=None)


def _bacc(three):
    return sum([POINT[c] for c in three]) % 10


def _jack(three):
    total = sum([TEN[c] for c in three])
    if total <= 11 and any(c >= 48 for c in three):
        total += 10
    return total if total <= 21 else -1


_LEFT = {"bacc": _bacc, "jack": _jack}
_OWN = {"five": lambda rest: _five(rest) if len(rest) == 5 else max(map(_five, combinations(rest, 5))),
        "most": lambda rest: sum([POINT[c] for c in rest]), "fewest": lambda rest: 1000 - sum([POINT[c] for c in rest])}
KNOWN = {"omaha", "holdem", "low", *_LEFT, *_OWN}


class Showdown:
    """Who has what in a game."""

    def __init__(self, r: Recipe, free: bool = False):
        self.free = free  # Hold'em with any number of cards, all of which count
        self.recipe, self.parts, self.cut = r, r.parts, r.cut
        self.lines = {0: None, 3: LINES, 4: LINES4}[r.side]
        self.slow = {k: hand_type(name) for k, (p, name) in enumerate(zip(r.parts, hands_of(r))) if p not in KNOWN}
        self.left = [p for p in r.parts if p in _LEFT]

    def board(self, cards, out=()):
        return Board(cards, self.lines, out)

    def split(self, hand):
        """Hold'em cards first, by the usual rule: the highest pair, or else the two highest."""
        by = sorted(hand, key=lambda c: c // 4, reverse=True)
        two = next(([a, b] for a, b in zip(by, by[1:]) if a // 4 == b // 4), by[:2])
        return two + [c for c in hand if c not in two]

    def scores(self, hand, boards):
        """For each board, what the hand has for each part. None: nothing that counts."""
        two, rest = hand[:self.cut], hand[self.cut:]
        own = {p: _OWN[p](rest) if len(rest) > 3 + (p == "five") else None for p in self.parts if p in _OWN}
        out = []
        for b in boards:
            has = dict(own)
            if b.keys:
                if self.free:
                    has["holdem"] = _most([*rest, *b.cards])
                elif "holdem" in self.parts:
                    best = b.two if self.lines else b.any
                    has["holdem"] = best(*two) if two else max([best(x, y) for x, y in combinations(rest, 2)])  # Pineapple: until one goes, the best two of three
                if "omaha" in self.parts:
                    made = [(b.two(x, y), x, y) for x, y in combinations(rest, 2)]
                    top = has["omaha"] = max(made)[0]
                    if "low" in self.parts:
                        if b.lows is None:
                            b.lows = _lows(b.cards)
                        has["low"] = _low(rest, b.lows)
                    for p in self.left:
                        worth = max([_LEFT[p]([c for c in rest if c != x and c != y]) for v, x, y in made if v == top])
                        has[p] = worth if worth >= 0 else None
            for k, t in self.slow.items():
                has[self.parts[k]] = _ask(t, hand, b.cards)
            out.append([has.get(p) for p in self.parts])
        return out

    def cost(self, cards: int) -> int:
        """Of one hand on one board, in looks at a table."""
        if self.free:
            return 40
        pairs = len(list(combinations(range(cards - self.cut), 2)))
        return 12 + pairs * (6 if not self.lines else 6 if len(self.lines) < 10 else 12) + 12 * ("holdem" in self.parts) + 10 * len(self.left) + pairs * ("low" in self.parts) + 600 * len(self.slow)


@cache
def showdown(r: Recipe, free: bool = False) -> Showdown:
    return Showdown(r, free)


def _ask(t, hand, board):
    def text(cards):
        return "".join(RANKS[c // 4] + SUITS[c & 3] for c in cards)
    try:
        return t.from_game(text(hand), text(board))
    except ValueError:
        return None


def _better(a, b):
    """Is hand `a` ahead of `b` in more parts?"""
    n = 0
    for x, y in zip(a, b):
        for v, w in zip(x, y):
            if v is not None and (w is None or v > w):
                n += 1
            elif w is not None and (v is None or w > v):
                n -= 1
    return n > 0


def _start_of(hand):
    return sum([START[a][b] for a, b in combinations(hand, 2)])


def liking(game: Showdown, hand, board: Board | None) -> float:
    """How good these cards look to somebody who chooses what to pass on: many points or few, whichever they are nearer to, cards that go together, and what they make with the board."""
    points = sum([POINT[c] - 4 for c in hand])  # a card is worth four on average
    goes = max(points if "most" in game.parts else 0, -points if "fewest" in game.parts else 0)
    made = max([board.two(a, b) for a, b in combinations(hand, 2)]) / 300 if board and board.keys and len(hand) > 1 else 0
    return _start_of(hand) / max(1, len(hand) - 1) + 1.5 * goes + made


def keep(game: Showdown, hand, board: Board | None):
    """What most people keep in a draw: a pair, four of a suit, tens and nines when points count, the two cards that make their hand."""
    first, rest = hand[:game.cut], hand[game.cut:]
    ranks, parts, stay = [c // 4 for c in rest], game.parts, set()
    if "five" in parts:
        if len(rest) == 5 and _five(rest) >= STRAIGHT:
            return hand
        stay = {c for c in rest if ranks.count(c // 4) > 1}
        if not stay:
            suits = [c & 3 for c in rest]
            stay = next(({c for c in rest if c & 3 == s} for s in range(4) if suits.count(s) >= 4), {c for c in rest if c >= 48})
    if "most" in parts:
        stay |= {c for c in rest if POINT[c] >= 5}
    elif "fewest" in parts:
        stay |= {c for c in rest if POINT[c] <= 3}
    if board and board.keys and "holdem" not in parts[:1]:
        value, *two = max((board.two(a, b), a, b) for a, b in combinations(rest, 2))
        if value > ONE_PAIR or parts == ("omaha",):
            stay.update(two)
    elif len(parts) == 1:
        stay |= {c for c in rest if c // 4 >= 9 or ranks.count(c // 4) > 1}
    return [*first, *(c for c in rest if c in stay)]


ONE_PAIR = max(v for k, v in PLAIN.items() if k in {sum(5 ** r for r in (12, 12, *x)) for x in combinations(range(12), 3)})  # the best pair
STRAIGHT = PLAIN[sum(5 ** r for r in (12, 3, 2, 1, 0))]


class Other:
    """Another player who is still in, as far as one knows: how many cards, which of them, whether they will still draw, and how many hands to pick the best from (1: any cards)."""

    def __init__(self, count, known=(), draws=False, best_of=1.0):
        self.count, self.known, self.draws, self.best_of = count, list(known), draws, best_of


def tries(game: Showdown, players: int, boards: int, cards: int, options: int = 1, work: int = WORK) -> int:
    each = game.cost(cards) * boards
    return max(LEAST, min(400, int(work / (each * (players * 1.3 + options) + 60))))


def compare(r: Recipe, options, boards, others, rng, out=(), dice=0, gone=(), split=True, work=WORK, n=None, free=False):
    """[(share of the pot, how often all of it)] for each option: (cards kept, how many new ones come). The same cards come for every option, so few tries tell them apart.
    `boards`: the cards on each so far. `out`: places that a die has turned down, `dice`: how many are still to be thrown. `gone`: cards that nobody can have.
    `free`: a dice bomb, all cards of everybody count.
    `split`: are the first cards those for Hold'em already, in the options? The others' are split by the usual rule."""
    game = showdown(r, free)
    full = sum(r.deals)
    mine = {c for kept, _ in options for c in kept}
    seen = mine | set(gone) | {c for b in boards for c in b} | {c for o in others for c in o.known}
    deck = [c for c in DECK if c not in seen]
    missing, new = full - len(boards[0]), max(n for _, n in options)
    now = [game.board(b, out) for b in boards]
    whole = now if not missing and not dice else None
    start, passed = not now[0].keys, "pass" in r.steps
    n = n or tries(game, len(others), len(boards), r.count * (1 + r.team), len(options), work)  # a team plays the cards of two
    total, all_of_it = [0.0] * len(options), [0] * len(options)
    if not split:
        options = [(game.split(kept), k) for kept, k in options]
    want = missing * len(boards) + new + sum(o.count * (5 if o.best_of > 1 else 1) + (o.count if o.draws else 0) for o in others)
    for _ in range(n):
        cards = rng.sample(deck, min(want, len(deck)))
        at = missing * len(boards)
        if whole:
            ends = whole
        else:
            turned = set(out)
            for _ in range(dice):
                turned.add(int(rng.random() * 6))  # place 5 is none
            ends = [game.board([*b, *cards[k * missing:(k + 1) * missing]], turned) for k, b in enumerate(boards)]
        fresh = cards[at:at + new]
        at += new
        rest = cards[at:]
        best = None
        for o in others:
            need = o.count - len(o.known)
            hand, more = [*o.known, *rest[:need]], rest[need:]
            if len(hand) < o.count:
                break  # so many players that the deck is short: whoever is left is not dealt in
            for _ in range(int(o.best_of + rng.random()) - 1):
                if len(more) < need or not need:
                    break
                other = [*o.known, *more[:need]]
                more = more[need:]
                if game.cut:
                    a, b = game.split(hand), game.split(other)
                else:
                    a, b = hand, other
                if liking(game, b, now[0]) > liking(game, a, now[0]) if passed else _start_of(b) > _start_of(a) if start else _better(game.scores(b, now), game.scores(a, now)):
                    hand, other = other, hand
                more += other[len(o.known):]  # nobody has these, so somebody else can
            rest = more
            if game.cut:
                hand = game.split(hand)
            if o.draws:
                hand = keep(game, hand, None if start else now[0])
                k = o.count - len(hand)
                hand, rest = [*hand, *rest[:k]], rest[k:]
                if len(hand) < o.count:
                    continue
            has = game.scores(hand, ends)
            if best is None:
                best = [[[v, 1] for v in b] for b in has]
            else:
                for b, h in zip(best, has):
                    for x, v in zip(b, h):
                        if v is None:
                            continue
                        if x[0] is None or v > x[0]:
                            x[0], x[1] = v, 1
                        elif v == x[0]:
                            x[1] += 1
        for k, (kept, more) in enumerate(options):
            won = _won(game.scores([*kept, *fresh[:more]], ends), best)
            total[k] += won
            all_of_it[k] += won > .999
    return [(t / n, a / n) for t, a in zip(total, all_of_it)]


def _won(has, best) -> float:
    if best is None:
        return 1.0
    won = 0.0
    for h, b in zip(has, best):
        first = None
        for v, (w, count) in zip(h, b):
            x = first if v is None and w is None else 0.0 if v is None else 1.0 if w is None or v > w else 1 / (1 + count) if v == w else 0.0
            if x is None:
                x = 1 / (1 + count)
            if first is None:
                first = x
            won += x
    return won / len(has) / len(has[0])


def shares(r: Recipe, hands, boards, rng, out=(), dice=0, gone=(), n=60):
    """What each of these hands gets of the pot on average, all of them known. For tools: no bot ever knows this."""
    game, full = showdown(r), sum(r.deals)
    seen = {c for h in hands for c in h} | {c for b in boards for c in b} | set(gone)
    deck, missing = [c for c in DECK if c not in seen], full - len(boards[0])
    n = n if missing or dice else 1
    total = [0.0] * len(hands)
    for _ in range(n):
        cards, turned = rng.sample(deck, missing * len(boards)), set(out)
        for _ in range(dice):
            turned.add(int(rng.random() * 6))
        ends = [game.board([*b, *cards[k * missing:(k + 1) * missing]], turned) for k, b in enumerate(boards)]
        has = [game.scores(h, ends) for h in hands]
        for k in range(len(boards)):
            first = None
            for p in range(len(game.parts)):
                got = [h[k][p] for h in has]
                top = max((v for v in got if v is not None), default=None)
                winners = first if top is None and first else [i for i, v in enumerate(got) if v == top]
                first = first or winners
                for i in winners:
                    total[i] += 1 / len(winners) / len(game.parts) / len(boards)
    return [t / n for t in total]
