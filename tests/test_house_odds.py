"""The games with a bank are meant to be even. This fails when somebody moves the rules or the payouts: measure again with tools/bank_odds.py."""
import random
import shutil
import sys
from pathlib import Path

import pytest
from conftest import enough

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import bank_odds as odds  # noqa: E402


@pytest.mark.parametrize("bet", [1, 2, 7, 25])
def test_baccarat_is_even_for_every_bet_at_every_size(bet):
    edges = odds.baccarat_edges(bet)
    assert set(edges) == {"player", "banker", "tie"} and all(abs(e) < .05 for e in edges.values()), edges
    assert all(abs(e - odds.MEASURED[spot]) < .001 for spot, e in edges.items()), edges


def test_the_deals_behind_it_are_the_real_ones():
    """The exact count uses its own way through a round, so it is held against rounds of the real code."""
    from poker.house import Round
    rng, ends = random.Random(2), odds.baccarat_ends()
    for _ in range(3000):
        deck = rng.sample(odds.CARDS, 52)
        r = Round.new("x", "baccarat", [(0, 1000), (1, 1000)], 0, 1000)
        r.bet(1, 10, "player")
        r.deck = {"cards": deck, "salts": [""] * 52, "order": list(range(52))}
        r.deal_next()
        a, b = (r._codes(r.sides[k]) for k in ("player", "banker"))
        assert ends[odds.points(a), odds.points(b), len(a), len(b)] > 0
    assert abs(sum(ends.values()) - 1) < 1e-9


def test_blackjack_pays_what_was_measured(tmp_path):
    """The edge comes from a second copy of the rules. As long as both pay the same for the same cards, what was measured holds."""
    if not shutil.which("gcc"):
        pytest.skip("needs gcc")
    exe = odds.build(str(tmp_path))
    odds.same(exe, 1500)
    assert abs(float(odds.run(exe, "exact", *odds.OURS)) - odds.MEASURED["perfect"]) < .005


def test_blackjack_bets_are_never_rounded():
    r = odds.Round.new("x", "blackjack", [(0, 1000), (1, 1000)], 0, 1000)
    for n in (1, 3, 25):
        with pytest.raises(odds.IllegalAction):
            r.bet(1, n, None)
    assert abs(odds.MEASURED["perfect"]) < .1 and abs(odds.MEASURED["chart"]) < .1


def test_what_the_page_says_the_bank_gains(tmp_path):
    """EDGE in poker/house.py is what a tile says. The best play is measured above, a sensible friend here."""
    from poker.house import EDGE
    ends = [-e for e in odds.baccarat_edges().values()]
    assert (min(ends), max(ends)) == pytest.approx(EDGE["baccarat"], abs=.001)
    if not shutil.which("gcc"):
        pytest.skip("needs gcc")
    mean, error, _ = map(float, odds.run(odds.build(str(tmp_path)), "sim", *odds.OURS, "friend", 1, 0, 4_000_000, 1).split())
    assert abs(mean + EDGE["blackjack"][1]) < 4 * error < .3


def test_the_book_is_the_best_play(tmp_path):
    """The table is what the tool makes now, and whoever plays only by it has the edge docs/SPEC.md gives for the best play."""
    if not shutil.which("gcc"):
        pytest.skip("needs gcc")
    exe = odds.build(str(tmp_path))
    assert odds.make_book(exe) == odds.BOOK.read_text()
    assert abs(odds.follow_book(exe) - odds.MEASURED["perfect"]) < .0006


def test_the_book_knows_only_what_the_player_sees_and_may_do():
    """In thousands of real rounds it always names a move that is allowed, and the bank's closed card or the deck changes nothing."""
    rng, moves = random.Random(4), set()
    for _ in range(3000):
        purse = rng.choice([None, 100, 150])
        r = odds.Round.new("x", "blackjack", [(0, 1000), (1, 1000)], 0, 1000, 10, {0: None, 1: purse and purse // 10})
        r.bets = {1: [10, "hand"]}
        r.deal_next()
        while not r.done:
            legal = r.legal()
            assert legal[legal["book"]]
            other = odds.Round.load(r.dump())
            other.deck = {**other.deck, "cards": [c if i in {*r.hands[1][0]["cards"], *r.hands[1][-1]["cards"], r.sides["bank"][0]} else "2c" for i, c in enumerate(r.deck["cards"])]}
            assert other.legal() == legal
            moves.add(legal["book"])
            r.act(1, legal["book"])
    assert moves <= (can := {"stand", "hit", "double", "split"})
    enough(moves == can, moves)


@pytest.mark.parametrize("cards, up, double, split, move", [
    ("8s 8h", "T", True, True, "split"), ("8s 8h", "T", True, False, "hit"), ("6s 5h", "6", True, False, "double"), ("6s 5h", "6", False, False, "hit"), ("Ts Kh", "6", True, True, "stand"),
    ("As 7h", "9", True, False, "hit"), ("9s 7h", "T", True, False, "hit"), ("5s 4h 7d", "T", False, False, "stand"),  # the 4 and the 5 that would have helped are gone
])
def test_some_pages_of_the_book(cards, up, double, split, move):
    from poker.house import book
    assert book(cards.split(), up, double, split, False) == move
