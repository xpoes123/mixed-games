"""Tic Tac Tesseract: sixteen board cards, four by four. Two of your own and three neighbours in a row, a column or a diagonal. More random hands: test_engine_playouts.py."""
import itertools
import json
import random

import pytest

from poker.engine import CARDS, Hand
from poker.games import ONCE, SEATS, Stakes
from poker.hands import FOUR, LINES, LINES4, Line4Hand
from poker.table import Table
from test_engine import OFF
from test_engine_playouts import best, rank5
from test_review import STATIC, node
from test_run_twice import faces, rig
from test_table import NOW, host, make, move

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
DEALT = [0, 3, 12, 15, 1, 2, 4, 7, 8, 11, 13, 14, 5, 6, 9, 10]  # the places of the square, counted as one reads, in the order they are dealt


def dealt(square):
    """The sixteen cards as the deck gives them, from four rows as they lie on the table."""
    cards = [row[i:i + 2] for row in square.split() for i in range(0, 8, 2)]
    return "".join(cards[i] for i in DEALT)


def result(holes, square, stacks=None):
    h = rig(holes, dealt(square), stacks or [100] * len(holes), "tesseract")
    while not h.done:
        if h.waiting:
            h.choose_runs(1)
        else:
            r = h.legal()["raise"]
            h.act(h.to_act, r["kind"] if r else "call", r and r["max"])
    assert faces(h.view(None)["board"]) == dealt(square)
    return [(w["pot"], w["half"], w["seat"], w["amount"], w["hand"]) for w in h.view(None)["wins"]]


def the_lines():
    """The eight lines of a 3 by 3 square, in each of the four such squares, as places counted as one reads."""
    three = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
    return sorted({tuple(4 * (y + i // 3) + x + i % 3 for i in line) for y in (0, 1) for x in (0, 1) for line in three})


def test_there_are_24_lines():
    assert [y * 4 + x for x, y in FOUR] == DEALT
    assert sorted(tuple(sorted(DEALT[i] for i in line)) for line in LINES4) == the_lines() and len(the_lines()) == 24


@pytest.mark.parametrize("line", the_lines())
def test_each_of_them_plays(line):
    """Three hearts in one line and a player with two more, against a pair of aces."""
    rest = iter("2c 4d 6s 8c Td Qs 2d 4s 6c 8d Tc 3s 5c".split())
    cards = [["3h", "7h", "9h"][line.index(i)] if i in line else next(rest) for i in range(16)]
    assert result(["KhJhAs7c", "AcAdKs6h"], " ".join("".join(cards[i:i + 4]) for i in (0, 4, 8, 12))) == [(0, None, 1, 200, "Flush")]


@pytest.mark.parametrize("line", [x for x in itertools.combinations(range(16), 3) if x not in the_lines()][::23] + [(0, 1, 3), (0, 2, 3), (0, 4, 12), (0, 5, 15), (3, 6, 12), (3, 4, 5), (1, 2, 7)])
def test_nothing_else_does(line):
    """Three in a row with a gap, round a corner or anywhere: no flush."""
    rest = iter("2c 4d 6s 8c Td Qs 2d 4s 6c 8d Tc 3s 5c".split())
    cards = [["3h", "7h", "9h"][line.index(i)] if i in line else next(rest) for i in range(16)]
    assert result(["KhJhAs7c", "AcAdKs6h"], " ".join("".join(cards[i:i + 4]) for i in (0, 4, 8, 12)))[0][4] != "Flush"


def test_against_a_slow_plain_evaluation():
    rng, seen = random.Random(16), set()
    for _ in range(300):
        cards = rng.sample(CARDS, 24)
        board, hands = cards[8:], [cards[:4], cards[4:8]]
        ours, plain = [Line4Hand.from_game("".join(h), "".join(board)) for h in hands], [best("tesseract", h, board) for h in hands]
        assert (ours[0] > ours[1], ours[0] == ours[1]) == (plain[0] > plain[1], plain[0] == plain[1])
        for h, p in zip(ours, plain):
            assert rank5([repr(c) for c in h.cards]) == p
            seen.add(p[0])
    assert len(seen) >= 5


def test_the_page_has_the_same_lines():
    got = node('import { FOUR, LINES, LINES4 } from "%s/review-worker.js";\nconsole.log(JSON.stringify([FOUR, LINES, LINES4]));' % STATIC, [])
    norm = lambda lines: sorted(sorted(x) for x in lines)
    assert got[0] == [list(x) for x in FOUR] and norm(got[1]) == norm(LINES) and norm(got[2]) == norm(LINES4)


def test_a_tie_and_the_odd_chip():
    # Ten nine eight stand in the second row, next to a king. 51 each in the main pot, the odd chip goes to the left of the button.
    assert result(["QcJc2h3h", "QdJd2s3s", "AhAd4h4s"], "Ks6c2c5d KhTh9s8c Tc6h4c2d 7c5sKd3d", [101, 101, 51]) \
        == [(0, None, 1, 77, "Straight"), (0, None, 2, 76, "Straight"), (1, None, 1, 50, "Straight"), (1, None, 2, 50, "Straight")]


def test_side_pots_go_to_different_people():
    # The short stack has the flush, the middle one the straight, the big one a pair of aces.
    assert result(["KhJh2s2c", "QcJd3s3c", "AsAdQs4d"], "ThKc4h6c 5c9h8dKd 6d2d8h5d Js7sTd4c", [50, 120, 300]) \
        == [(0, None, 1, 150, "Flush"), (1, None, 2, 140, "Straight")]  # and 180 went back


def test_the_streets_one_by_one():
    h = Hand.new("h", "tesseract", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    seen = []
    while not h.done:
        v = h.view(None)
        if not seen or seen[-1][0] != v["street"]:
            seen.append((v["street"], len(v["board"]), h.to_act))
        assert len(h.view(1)["players"][0]["cards"]) == 4 and h.legal()["raise"]["pot"]
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert seen == [("preflop", 0, 3), ("corners", 4, 1), ("sides", 12, 1), ("middle", 16, 1)] and h.legal() == OFF


def test_one_deck_is_enough_and_nobody_is_asked_to_run_it_twice():
    assert "tesseract" in ONCE and SEATS["tesseract"] * 4 + 16 <= 52
    for n in (2, 3, 6):
        t = make(n, games=["tesseract"], run_twice="ask")
        host(t, "start")
        while t.hand and not t.asked and t.hand.to_act is not None:
            legal = t.hand.legal()
            move(t, legal["raise"]["kind"], amount=legal["raise"]["max"]) if legal["raise"] else move(t, "call")
        assert t.hand is None and not t.asked and len(t.history[-1]["board"]) == 16 and "boards" not in t.history[-1]
        assert sum(p.stack for p in t.people.values()) == 1000 * n
        cards = [c["card"] for x in [t.history[-1]["board"], *(p["cards"] for p in t.history[-1]["players"])] for c in x if "card" in c]
        assert len(cards) == len(set(cards)) == 16 + 4 * n and len(t.history[-1]["seals"]) == 1
        state, hand = json.loads(json.dumps(t.dump()))
        Table.load(state, hand, t.clock, NOW)


def test_it_goes_on_after_a_restart_on_every_street():
    h, streets = Hand.new("h", "tesseract", [(1, 500), (2, 500), (4, 500)], 4, Stakes()), set()
    while not h.done:
        again = Hand.load(json.loads(json.dumps(h.dump())))
        assert again.dump() == h.dump() and again.view(1) == h.view(1)
        streets.add(h.view(None)["street"])
        h = again
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert streets == {"preflop", "corners", "sides", "middle"}
