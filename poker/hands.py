"""Hand types: PokerKit's, and ours for the other parts of the split pot games. Only cards that PokerKit was given get here."""
from functools import total_ordering
from itertools import combinations

import pokerkit
from pokerkit import Card, OmahaHoldemHand, StandardHighHand, StandardLowHand

RANKS = "23456789TJQKA"


class OwnHighHand(StandardHighHand):
    """The five cards in your hand, without the board."""

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        return super().from_game(hole_cards)


# The lines of the 3x3 board, as places in the order the cards are dealt: corners 0 1 / 2 3, edges top 4, left 5, right 6, bottom 7, centre 8.
LINES = ((0, 4, 1), (5, 8, 6), (2, 7, 3), (0, 5, 2), (4, 8, 7), (1, 6, 3), (0, 8, 3), (1, 8, 2))


# Tic Tac Tesseract, 4x4: the corners as above, the eight of the edges in reading order, then the four in the middle, in reading order too.
# The lines are those of its four squares of 3x3, each once: three neighbours across, down or diagonally, so never three with a gap.
FOUR = ((0, 0), (3, 0), (0, 3), (3, 3), (1, 0), (2, 0), (0, 1), (3, 1), (0, 2), (3, 2), (1, 3), (2, 3), (1, 1), (2, 1), (1, 2), (2, 2))  # column and row of each card
LINES4 = tuple(tuple(FOUR.index((x + i * dx, y + i * dy)) for i in range(3)) for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, 1))
               for y in range(4) for x in range(4) if 0 <= x + 2 * dx < 4 and y + 2 * dy < 4)


def _lines(board, lines=LINES):
    return [tuple(board[i] for i in line) for line in lines if max(line) < len(board)]


class LineHand(StandardHighHand):
    """Two of your cards and the three of one row, column or diagonal."""
    LINES = LINES

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        hole, lines = Card.clean(hole_cards), _lines(Card.clean(board_cards), cls.LINES)
        if not lines:
            raise ValueError("no line")
        return max(cls(pair + line) for line in lines for pair in combinations(hole, 2))


class Line4Hand(LineHand):
    """The same on the square of sixteen."""
    LINES = LINES4


# The simultaneous games: you hold two hands at once and say which cards are for which. The picked cards come first in the hand. `cut` says how many they are,
# on the hand type that plays them. The rest is a hand of its own: four cards for Omaha in SOHE, else five for a whole hand of another game (_Rest).

class HoldemTwoHand(StandardHighHand):
    """The first two of your cards, as in Hold'em."""
    cut = 2

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        hole = Card.clean(hole_cards)
        if len(hole) <= cls.cut:
            raise ValueError("not the whole hand")  # at the showdown PokerKit also asks what is open so far: a card drawn face up is not for Hold'em
        return super().from_game(hole[:cls.cut], board_cards)


class OmahaFourHand(OmahaHoldemHand):
    """The last four, as in Omaha."""

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        return super().from_game(Card.clean(hole_cards)[-4:], board_cards)


@total_ordering
class _LeftHand:
    """What the three cards are worth that the best Omaha hand leaves over. Cards speak: if several pairs make that Omaha hand,
    the one that leaves most counts. Equal values are equal hands."""
    low = False

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return type(self) is type(other) and self.value == other.value

    def __lt__(self, other):
        return self.value < other.value

    def __hash__(self):
        return hash(self.value)

    @staticmethod
    def worth(ranks):
        raise NotImplementedError

    @classmethod
    def threes(cls, board):
        return list(combinations(board, 3))

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        """ValueError, as from PokerKit's hands, when there is no such hand: no flop yet, or bust."""
        hole, boards = Card.clean(hole_cards), cls.threes(Card.clean(board_cards))
        if not boards or len(hole) != 5:
            raise ValueError("no hand")
        best = max((max(StandardHighHand(pair + three).entry.index for three in boards),
                    cls.worth([c.rank.value for c in hole if c not in pair])) for pair in combinations(hole, 2))
        if best[1] < 0:
            raise ValueError("bust")
        return cls(best[1])


class BaccHand(_LeftHand):
    @staticmethod
    def worth(ranks):
        return sum(0 if r in "TJQK" else 1 if r == "A" else int(r) for r in ranks) % 10


class LineBaccHand(BaccHand):
    """The best hand is one of LineHand."""

    @classmethod
    def threes(cls, board):
        return _lines(board)


class BlackjackHand(_LeftHand):
    @staticmethod
    def worth(ranks):
        """-1 is bust."""
        total = sum(1 if r == "A" else 10 if r in "TJQK" else int(r) for r in ranks)
        total += 10 * ("A" in ranks and total <= 11)
        return total if total <= 21 else -1


class _Rest:
    """Without the first two cards, which are for Hold'em: the other four or five, played as in the game they belong to."""

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        hole = Card.clean(hole_cards)
        if len(hole) < HoldemTwoHand.cut + 4:
            raise ValueError("not the whole hand")
        return super().from_game(hole[HoldemTwoHand.cut:], board_cards)


class OmahaRestHand(_Rest, OmahaHoldemHand):
    pass


class OwnRestHand(_Rest, OwnHighHand):
    pass


class BaccRestHand(_Rest, BaccHand):
    pass


class BlackjackRestHand(_Rest, BlackjackHand):
    pass


class PointsHand(_LeftHand):
    """What your cards add up to, whatever the board. Aces 1, pictures 0, so of five cards four tens and a nine are the most."""

    @staticmethod
    def worth(ranks):
        return sum(1 if r == "A" else 10 if r == "T" else 0 if r in "JQK" else int(r) for r in ranks)

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        hole = Card.clean(hole_cards)
        if len(hole) < 4:
            raise ValueError("no hand")
        return cls(cls.worth([c.rank.value for c in hole]))


class FewPointsHand(PointsHand):
    """The fewest points win, 0 is the best."""

    def __lt__(self, other):
        return self.value > other.value


# The same hands on the squares, and without the two cards for Hold'em. poker/recipes.py says which game has which, by these names: LineRestHand, Line4BaccHand, Line4BaccRestHand,
# LineBlackjackHand, HoldemTwoLineHand, PointsRestHand and so on.
def _more() -> dict[str, type]:
    out, squares = {}, {"Line": LINES, "Line4": LINES4}
    def add(name, *bases, **has):
        if name not in globals():
            out[name] = type(name, bases, {"__module__": __name__, **has})
        return out.get(name) or globals()[name]
    for line, lines in squares.items():
        whole = globals()[f"{line}Hand"]
        add(f"{line}RestHand", _Rest, whole)
        add(f"HoldemTwo{line}Hand", HoldemTwoHand, whole)
        for part, base in (("Bacc", BaccHand), ("Blackjack", BlackjackHand)):
            left = add(f"{line}{part}Hand", base, threes=classmethod(lambda cls, board, lines=lines: _lines(board, lines)))
            add(f"{line}{part}RestHand", _Rest, left)
    add("PointsRestHand", _Rest, PointsHand)
    add("FewPointsRestHand", _Rest, FewPointsHand)
    return out


globals().update(_more())
_HALVES = {HoldemTwoHand: "holdem", OwnHighHand: "draw", BaccHand: "bacc", BlackjackHand: "blackjack", FewPointsHand: "few", PointsHand: "points"}  # what comes from one of these is called so too


def usual(what: str, hole: list[str], *boards: list[str], count: int = 1) -> list[int]:
    """What is done for somebody who runs out of time, as places in the hand. "discard": the `count` cards without which the other two make the
    best hand with the flop, on the better of two flops first, and of equal ones the lowest. "split": the highest pair is for Hold'em, or else the two highest cards."""
    if what == "split":
        by = sorted(range(len(hole)), key=lambda i: RANKS.index(hole[i][0]), reverse=True)
        pairs = [[i, j] for i, j in zip(by, by[1:]) if hole[i][0] == hole[j][0]]
        return pairs[0] if pairs else by[:2]
    def kept(away):
        rest = [c for j, c in enumerate(hole) if j not in away]
        return sorted((StandardHighHand.from_game("".join(rest), "".join(b)) for b in boards), reverse=True), sorted((RANKS.index(c[0]) for c in rest), reverse=True)
    return list(max(combinations(range(len(hole)), count), key=kept))


def start_points(hole: list[str]) -> float:
    """What some cards are worth before the flop, two by two: high, paired, of a suit, close together. Simple, for whoever does not pick in time, and for bots."""
    total, paired = 0, set()
    for a, b in combinations(sorted(hole, key=lambda c: RANKS.index(c[0]), reverse=True), 2):
        high, low = RANKS.index(a[0]), RANKS.index(b[0])
        if high == low:
            total += 0 if high in paired else 10 + high  # a third card of a rank is no use
            paired.add(high)
        else:
            total += (high + low) / 2 + 2 * (a[1] == b[1]) + max(0, 3 - (high - low))
    return total


def best_lot(own: list[str], lots: dict[int, str]) -> int:
    """The open card that goes best with what somebody holds, of equal ones the first."""
    return max(lots, key=lambda k: (start_points([*own, lots[k]]), -k))


def hand_type(name: str):
    return globals().get(name) or getattr(pokerkit, name)


def halves(types) -> tuple[str, ...]:
    """What the parts of a split pot are called, in the order of the hand types: `half` in a win, also when there are more than two."""
    names = [next((name for t, name in _HALVES.items() if issubclass(kind, t)), None) for kind in types]
    return ("omaha", *names[1:]) if len(types) > 1 and all(names[1:]) else ("high", "low")[:len(types)]


def describe(hand) -> str:
    if isinstance(hand, PointsHand):
        return f"{hand.value} point{'s' * (hand.value != 1)}"
    if isinstance(hand, _LeftHand):
        return str(hand.value)
    if not hand.low:
        return hand.entry.label.value
    order = RANKS if isinstance(hand, StandardLowHand) else "A" + RANKS[:-1]
    return "-".join(sorted((c.rank for c in hand.cards), key=order.index, reverse=True))
