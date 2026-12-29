"""Big O: five cards, half for the best Omaha hand and half for the best low of eight or better. The low is worked out again here, without PokerKit, poker/hands.py or the page."""
import itertools
import random

import pytest

from poker import odds
from poker.engine import CARDS, Hand
from poker.games import Stakes, game as game_of, since_teams
from poker.hands import hand_type
from poker.presets import PRESETS
from test_engine_playouts import rank5
from test_handfile import needs_node, node as page
from test_review import CHECK, STATIC, node, play as evening
from test_run_twice import rig
from test_split_games import shown_down

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def low(hole, board):
    """[8, 6, 4, 3, 1], the smallest list is the best, or None."""
    n = {"A": 1, **{str(i): i for i in range(2, 9)}}
    all_ = [sorted((n[c[0]] for c in two + three), reverse=True) for two in itertools.combinations(hole, 2) for three in itertools.combinations(board, 3) if all(c[0] in n for c in two + three)]
    return min((x for x in all_ if len(set(x)) == 5), default=None)


def high(hole, board):
    return max(rank5(list(two + three)) for two in itertools.combinations(hole, 2) for three in itertools.combinations(board, 3))


def test_by_hand():
    # Aces for the high half, 6-4-3-2-A for the low one.
    assert shown_down(["AsAhKdQdJc", "Ac2h9sTsTc"], "3c4s6hKhJd", [20, 20], "bigo") == [("high", 1, 20, "Two pair"), ("low", 2, 20, "6-4-3-2-A")]
    # No three low cards on the board: all of it to the best hand.
    assert shown_down(["AsAhKdQdJc", "Ac2h9sTsTc"], "3c4s9hKhJd", [20, 20], "bigo")[0][:3] == ("high", 1, 40)
    # One player wins both halves.
    assert shown_down(["AsAh2dQdJc", "KcQh9sTsTc"], "3c4s6hKhJd", [20, 20], "bigo") == [("high", 1, 20, "One pair"), ("low", 1, 20, "6-4-3-2-A")]
    # Both have the same low and one has the better hand: three quarters. An odd chip of a half goes to the first left of the button.
    assert shown_down(["As2sKdKhJc", "Ac2h9sTsTc"], "3c4s6hQhJd", [21, 21], "bigo") == [("high", 1, 21, "One pair"), ("low", 1, 11, "6-4-3-2-A"), ("low", 2, 10, "6-4-3-2-A")]
    # A deuce on the board takes away one of the two low cards. A third one in the hand makes up for it.
    assert shown_down(["As2sKdKhJc", "Ac2h3sTsTc"], "2c4s6hQh7d", [20, 20], "bigo")[-1] == ("low", 2, 20, "6-4-3-2-A")


def test_a_side_pot_has_its_own_low():
    got = shown_down(["Ac2hKsKhQd", "9s9hTdTcJc", "7c8hQsQhJs"], "3c4s6hKdJd", [20, 50, 50], "bigo")
    assert [x[:3] for x in got] == [("high", 1, 30), ("low", 1, 30), ("high", 3, 30), ("low", 3, 30)]


def test_random_hands_pay_the_high_and_the_low():
    rng, lows = random.Random(8), 0
    for n in range(250):
        cards = rng.sample(CARDS, 5 + 5 * 3)
        board, holes = cards[:5], [cards[5 + 5 * i:10 + 5 * i] for i in range(3)]
        got = shown_down(["".join(h) for h in holes], "".join(board), [120] * 3, "bigo")
        won = {half: {s for h, s, *_ in got if h == half} for half in ("high", "low")}
        tops, bottoms = [high(h, board) for h in holes], [low(h, board) for h in holes]
        assert won["high"] == {i + 1 for i, x in enumerate(tops) if x == max(tops)}
        some = [x for x in bottoms if x]
        assert won["low"] == ({i + 1 for i, x in enumerate(bottoms) if x == min(some)} if some else set())
        assert sum(x[2] for x in got) == 360 and (not some or sum(x[2] for x in got if x[0] == "low") == 180)
        assert all(x[3] == "-".join("A" if c == 1 else str(c) for c in min(some)) for x in got if x[0] == "low")
        lows += bool(some)
    assert 100 < lows < 200


@needs_node
def test_the_page_and_the_bots_find_the_same_low():
    rng, spots = random.Random(4), []
    for n in range(400):
        cards = rng.sample([c for c in CARDS if c[0] in "A2345678" or n % 2], 9 + n % 2)
        spots.append([cards[:5], cards[5:]])
    said = node("""import { sideHand } from "%s/review-worker.js"; import { readFileSync } from "node:fs";
        console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([h, b]) => sideHand("omaha_low8", h, b))));""" % STATIC, spots)
    numbers = []
    for (hole, board), word in zip(spots, said, strict=True):
        x = low(hole, board)
        assert word == ("-".join("A" if c == 1 else str(c) for c in x) if x else "No low")
        y = odds._low([odds.card(c) for c in hole], odds._lows([odds.card(c) for c in board]))
        assert (x is None) == (y is None)
        numbers += [(x, y)] * (x is not None)
    assert all((a < b) == (v > w) for (a, v), (b, w) in itertools.combinations(numbers[:120], 2)) and len(numbers) > 200


@needs_node
@pytest.mark.parametrize("seed", (1, 2))
def test_the_history_of_an_evening(seed, monkeypatch):
    states, truth = evening(seed, monkeypatch, games=["bigo", "plo"], choice=("off", "hand")[seed % 2], bomb=5, double=True)
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]


def test_it_is_not_on_unless_somebody_says_so():
    """And a version from before it does not find it in a stored table."""
    assert [p["name"] for p in PRESETS.values() if "bigo" in p["settings"]["games"]] == ["Everything"]
    assert since_teams("bigo") and since_teams("o4-low") and not since_teams("plo5")
    assert game_of("bigo").seats == 9 and game_of("bigo").double and hand_type("OmahaEightOrBetterLowHand")
