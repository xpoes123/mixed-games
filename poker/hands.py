"""Hand types: PokerKit's, and ours for the other parts of the split pot games. Only cards that PokerKit was given get here."""
from functools import total_ordering
from itertools import combinations

import pokerkit
from pokerkit import Card, StandardHighHand, StandardLowHand

RANKS = "23456789TJQKA"


class OwnHighHand(StandardHighHand):
    """The five cards in your hand, without the board."""

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        return super().from_game(hole_cards)


# The lines of the 3x3 board, as places in the order the cards are dealt: corners 0 1 / 2 3, edges top 4, left 5, right 6, bottom 7, centre 8.
LINES = ((0, 4, 1), (5, 8, 6), (2, 7, 3), (0, 5, 2), (4, 8, 7), (1, 6, 3), (0, 8, 3), (1, 8, 2))


class LineHand(StandardHighHand):
    """Two of your cards and the three of one row, column or diagonal."""

    @classmethod
    def from_game(cls, hole_cards, board_cards=()):
        hole, board = Card.clean(hole_cards), Card.clean(board_cards)
        lines = [tuple(board[i] for i in line) for line in LINES if max(line) < len(board)]
        if not lines:
            raise ValueError("no line")
        return max(cls(pair + line) for line in lines for pair in combinations(hole, 2))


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
    def from_game(cls, hole_cards, board_cards=()):
        """ValueError, as from PokerKit's hands, when there is no such hand: no flop yet, or bust."""
        hole, boards = Card.clean(hole_cards), list(combinations(Card.clean(board_cards), 3))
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


class BlackjackHand(_LeftHand):
    @staticmethod
    def worth(ranks):
        """-1 is bust."""
        total = sum(1 if r == "A" else 10 if r in "TJQK" else int(r) for r in ranks)
        total += 10 * ("A" in ranks and total <= 11)
        return total if total <= 21 else -1


def hand_type(name: str):
    return globals().get(name) or getattr(pokerkit, name)


def halves(types) -> tuple[str, ...]:
    """What the parts of a split pot are called, in the order of the hand types: `half` in a win, also when there are three parts."""
    ours = {OwnHighHand: "draw", BaccHand: "bacc", BlackjackHand: "blackjack"}
    return ("omaha", *(ours[t] for t in types[1:])) if len(types) > 1 and all(t in ours for t in types[1:]) else ("high", "low")[:len(types)]


def describe(hand) -> str:
    if isinstance(hand, _LeftHand):
        return str(hand.value)
    if not hand.low:
        return hand.entry.label.value
    order = RANKS if isinstance(hand, StandardLowHand) else "A" + RANKS[:-1]
    return "-".join(sorted((c.rank for c in hand.cards), key=order.index, reverse=True))
