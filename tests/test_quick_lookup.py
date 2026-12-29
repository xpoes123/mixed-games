"""The shortcut the tests take through PokerKit gives PokerKit's own answers."""
import itertools
import random

import pytest

import pokerkit
import quick_lookup
from pokerkit import Card
from poker import hands
from poker.games import GAMES, READY


@pytest.fixture(autouse=True)
def as_before():
    was = quick_lookup.Hand.entry is not quick_lookup.slow_entry
    yield
    (quick_lookup.install if was else quick_lookup.remove)()


def types():
    """Those of our games, and of PokerKit's the ones that differ in how the five are picked or which are good."""
    return {hands.hand_type(name) for g in READY for name in GAMES[g]["hands"]} | {getattr(pokerkit, name) for name in (
        "StandardHighHand", "StandardLowHand", "OmahaHoldemHand", "OmahaEightOrBetterLowHand", "EightOrBetterLowHand", "RegularLowHand", "GreekHoldemHand", "ShortDeckHoldemHand", "BadugiHand")}


def test_every_hand_type_picks_the_same_five_cards():
    deck, rng = [r + s for r in hands.RANKS for s in "cdhs"], random.Random(1)
    deals = [rng.sample(deck, 25) for _ in range(14)] + [[r + s for r in ranks for s in "cdhs"][:25] for ranks in ("AKQJT98", "2345678")]

    def answers():
        out = []
        for t, d in itertools.product(sorted(types(), key=lambda t: t.__name__), deals):
            for hole, board in ((2, 3), (2, 5), (4, 0), (4, 4), (4, 5), (5, 5), (4, 9), (4, 16), (6, 5)):
                got = []
                for i in (0, 1):  # two players with one board
                    try:
                        got.append(t.from_game("".join(d[i * hole:(i + 1) * hole]), "".join(d[12:12 + board][:board])))
                    except (ValueError, TypeError, IndexError, KeyError) as e:
                        got.append(type(e).__name__)
                a, b = got
                said = [x if isinstance(x, str) else str(x.value) if hasattr(x, "value") else repr(x) for x in got]
                out.append((t.__name__, *said) if str in map(type, got) else (t.__name__, *said, a < b, a == b, a > b, hands.describe(a)))
        return out
    quick_lookup.remove()
    slow = answers()
    quick_lookup.install()
    assert answers() == slow == answers() and sum(len(x) == 7 for x in slow) > 1200


def test_every_five_cards_by_rank_and_suit():
    """Each kind of five ranks once in one suit, where that can be, and once not: all entries of the table."""
    lookup = hands.StandardHighHand.lookup
    for ranks in itertools.combinations_with_replacement(hands.RANKS, 5):
        if max(map(ranks.count, ranks)) < 5:
            mixed = [r + "cdhs"[ranks[:i].count(r) if ranks.count(r) > 1 else i % 4] for i, r in enumerate(ranks)]
            for cards in [mixed] + [[r + "c" for r in ranks]] * (len(set(ranks)) == 5):
                cards = tuple(Card.parse("".join(cards)))
                assert quick_lookup._get_key(lookup, cards) == quick_lookup.slow_key(lookup, cards)
