"""PokerKit makes a hand of every five cards it tries, looks each up three or four times and compares them one by one. That was more than half of the time of the
whole test run. Here, in tests only, the five are looked up as numbers, in PokerKit's own table and in PokerKit's own order, and only the best becomes a hand.
What poker/hands.py does itself is not touched. test_quick_lookup.py holds both ways against each other, and the browser and restart checks,
which start the real server, run without this. POKERKIT=slow runs the tests without it too.
"""
from itertools import combinations

from pokerkit import Card, StandardHighHand
from pokerkit.hands import BoardCombinationHand, CombinationHand, Hand, HoleBoardCombinationHand
from pokerkit.lookups import Lookup

slow_key, slow_entry, slow_init = Lookup._get_key, Hand.entry, Hand.__init__
slow_games = {t: t.__dict__["from_game"] for t in (CombinationHand, BoardCombinationHand, HoleBoardCombinationHand)}
_PARTS = {}  # card -> its prime and a bit for its suit
for _card in Card.parse("".join(r + s for r in "23456789TJQKA" for s in "cdhs")):
    _PARTS[_card] = slow_key(StandardHighHand.lookup, (_card,))[0], 1 << "cdhs".index(_card.suit)


def _parts(cards):
    """None: a card that nobody knows, or something else that only PokerKit can read."""
    out = []
    for c in cards:
        try:
            out.append(c._parts)
        except AttributeError:
            if c not in _PARTS:
                return None
            c.__dict__["_parts"] = _PARTS[c]
            out.append(_PARTS[c])
    return out


def _get_key(self, cards):
    if type(cards) is not tuple or (parts := _parts(cards)) is None:
        return slow_key(self, cards)
    product, suit = 1, 15
    for p, s in parts:
        product *= p
        suit &= s
    return product, bool(suit) or not parts


def _entry(self):
    try:
        return self._found
    except AttributeError:
        self._found = slow_entry.fget(self)
        return self._found


def _init(self, cards):
    if type(cards) is not tuple or type(self.lookup)._get_key is not _get_key:
        return slow_init(self, cards)
    found = self.lookup._Lookup__entries.get(self.lookup._get_key(cards))
    if found is None:
        return slow_init(self, cards)  # says what is wrong
    self._Hand__cards, self._found = cards, found


def _best(cls, hole, board, tries):
    """`tries`: of the cards' numbers, every five that PokerKit would try, in its order. Of equal ones it keeps the first. None: no five make a hand."""
    entries, sign, best, which = cls.lookup._Lookup__entries, -1 if cls.low else 1, None, None
    for five in tries(hole, board):
        (a, p), (b, q), (c, r), (d, s), (e, t) = five
        if (found := entries.get((a * b * c * d * e, p & q & r & s & t != 0))) is not None and (best is None or found.index * sign > best):
            best, which = found.index * sign, five
    return which


def _quick(kind, tries):
    slow = slow_games[kind]

    def from_game(cls, hole_cards, board_cards=()):
        hole, board = Card.clean(hole_cards), Card.clean(board_cards)
        if cls.card_count != 5 or type(cls.lookup)._get_key is not _get_key or len({*hole, *board}) < len(hole) + len(board) \
                or (h := _parts(hole)) is None or (b := _parts(board)) is None or (five := _best(cls, h, b, lambda h, b: tries(cls, h, b))) is None:
            return slow.__get__(None, cls)(hole_cards, board_cards)
        cards = {p: c for p, c in zip(h + b, hole + board)}
        return cls(tuple(cards[p] for p in five))
    return classmethod(from_game)


def _any(cls, hole, board):
    return combinations(hole + board, 5)


def _some_of_the_board(cls, hole, board):
    return (five for three in combinations(board, cls.board_card_count) for five in combinations([*hole, *three], 5))


def _some_of_both(cls, hole, board):
    threes = list(combinations(board, cls.board_card_count))
    if cls.hole_card_count + cls.board_card_count == 5:
        return (two + three for two in combinations(hole, cls.hole_card_count) for three in threes)
    return (five for two in combinations(hole, cls.hole_card_count) for three in threes for five in combinations(two + three, 5))


quick_games = {CombinationHand: _quick(CombinationHand, _any), BoardCombinationHand: _quick(BoardCombinationHand, _some_of_the_board),
               HoleBoardCombinationHand: _quick(HoleBoardCombinationHand, _some_of_both)}


def install():
    Lookup._get_key, Hand.entry, Hand.__init__ = _get_key, property(_entry), _init
    for kind, f in quick_games.items():
        kind.from_game = f


def remove():
    Lookup._get_key, Hand.entry, Hand.__init__ = slow_key, slow_entry, slow_init
    for kind, f in slow_games.items():
        kind.from_game = f
