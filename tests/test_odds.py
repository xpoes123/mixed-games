"""odds.py says the same as the hand types that pay the pots, for any recipe."""
import random
import time

import pytest

from poker import odds, recipes
from poker.games import READY, game
from poker.hands import hand_type

ALL = [r for r in recipes.every() if r.limit == recipes.CARDS[r.cards]["limit"]]


def value(t, hole, board):
    try:
        return t.from_game("".join(hole), "".join(board))
    except ValueError:
        return None


def text(cards):
    return [odds.RANKS[c // 4] + odds.SUITS[c % 4] for c in cards]


@pytest.mark.parametrize("key", [*READY, *range(60)])
def test_the_same_winner_as_the_hand_types(key):
    """A number: any recipe, others each time."""
    r = game(key).recipe if type(key) is str else random.choice(ALL)
    rng, g, types = random.Random(recipes.key_of(r)), odds.showdown(r), [hand_type(n) for n in recipes.hands(r)]
    assert not g.slow, "a part that this file does not know"
    for _ in range(12):
        full = sum(r.deals)
        cards = rng.sample(range(52), full + 2 * r.count)
        board, a, b = cards[:full], cards[full:full + r.count], cards[full + r.count:]
        out = set(rng.sample(range(5), rng.randint(0, 2))) if r.dice else set()
        if r.cards == "pineapple":
            a, b = a[:2], b[:2]
        left = [c for i, c in enumerate(board) if i not in out]
        [x], [y] = g.scores(a, [g.board(board, out)]), g.scores(b, [g.board(board, out)])
        for t, v, w in zip(types, x, y):
            p, q = value(t, text(a), text(left)), value(t, text(b), text(left))
            assert (v is None, w is None) == (p is None, q is None)
            if p is not None and q is not None:
                assert (v > w, v == w) == (p > q, p == q), (recipes.key_of(r), t.__name__)


def test_any_number_of_cards():
    """A dice bomb: the best five of all, against the hand type that pays it."""
    rng, g, t = random.Random(5), odds.showdown(game("nlhe").recipe, True), hand_type("StandardHighHand")
    for n in range(3000):
        board, a, b = (lambda c: (c[:5], c[5:5 + n % 6 + 1], c[12:12 + n % 5 + 1]))(rng.sample(range(0, 52, 1 + n % 2), 18) if n % 3 else rng.sample([c for c in range(52) if c & 3 < 2], 18))
        [[v]], [[w]] = g.scores(a, [g.board(board)]), g.scores(b, [g.board(board)])
        p, q = value(t, text(a), text(board)), value(t, text(b), text(board))
        assert (v > w, v == w) == (p > q, p == q), (text(a), text(b), text(board))


def test_a_part_it_does_not_know_is_asked_of_the_hand_type(monkeypatch):
    r = game("drawmaha").recipe
    fast = odds.compare(r, [([odds.card(c) for c in "Ah Ad Kh Kd Kc".split()], 0)], [[]], [odds.Other(5)], random.Random(1))[0][0]
    monkeypatch.setattr(odds, "KNOWN", odds.KNOWN - {"five"})
    odds.showdown.cache_clear()
    try:
        assert odds.showdown(r).slow
        slow = odds.compare(r, [([odds.card(c) for c in "Ah Ad Kh Kd Kc".split()], 0)], [[]], [odds.Other(5)], random.Random(1))[0][0]
    finally:
        odds.showdown.cache_clear()
    assert abs(fast - slow) < .25 and fast > .6


def test_known_numbers():
    def eq(key, hand, board="", n=1, **kw):
        return odds.compare(game(key).recipe, [([odds.card(c) for c in hand.split()], 0)], [[odds.card(c) for c in board.split()]], [odds.Other(game(key).cards)] * n, random.Random(1), work=400000, **kw)[0]
    assert abs(eq("nlhe", "Ah Ad")[0] - .85) < .06 and abs(eq("nlhe", "7h 2d")[0] - .35) < .07
    assert abs(eq("nlhe", "Ah Ad", n=5)[0] - .49) < .08
    assert eq("nlhe", "Ah Kh", "Qh Jh Th 2c 3d") == (1, 1)
    share, scoop = eq("drawmaha", "2c 2d 7h 9s Jd", "2h 2s 5d 8c Kh")  # quads on the board side, a pair in hand
    assert .7 < share < 1 and .3 < scoop < 1
    assert eq("crayfish", "Ah Kh 2c 3d", "Qh Jh Th 9h 4c", dice=2)[0] < 1  # the die may take what it needs


def test_it_is_quick_for_every_recipe():
    """The most that one question costs, six at the table. The limit is wide, because other programs run beside the tests."""
    rng, worst = random.Random(3), 0
    for r in [*(game(k).recipe for k in READY), *random.sample(ALL, 30)]:
        n = min(6, recipes.seats(r))
        cards = rng.sample(range(52), r.count)
        start = time.process_time()
        odds.compare(r, [(cards, 0)], [[] for _ in range(r.boards)], [odds.Other(r.count, draws="draw" in r.steps, best_of=2)] * (n - 1), rng)
        worst = max(worst, time.process_time() - start)
    assert worst < .15, worst
