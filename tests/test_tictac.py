"""Tic Tac Tomaha: nine board cards in a square, two of your own and the three of one line. Random hands: test_engine_playouts.py and test_run_twice.py."""
import json

import pytest

from poker.engine import CARDS, Hand
from poker.games import Stakes
from poker.table import Table
from test_engine import OFF, play
from test_run_twice import faces, rig
from test_table import NOW, host, make, move

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def dealt(square):
    """The nine cards as the deck gives them, from three rows as they lie on the table: corners, edges, centre."""
    a, b, c = ([row[i:i + 2] for i in range(0, 6, 2)] for row in square.split())
    return "".join([a[0], a[2], c[0], c[2], a[1], b[0], b[2], c[1], b[1]])


def result(holes, square, stacks=None):
    h = rig(holes, dealt(square), stacks or [100] * len(holes), "tictac")
    while not h.done:
        if h.waiting:
            h.choose_runs(1)
        else:
            r = h.legal()["raise"]
            h.act(h.to_act, r["kind"] if r else "call", r and r["max"])
    assert faces(h.view(None)["board"]) == dealt(square)
    return [(w["pot"], w["half"], w["seat"], w["amount"], w["hand"]) for w in h.view(None)["wins"]]


@pytest.mark.parametrize("line", [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)])
def test_each_of_the_eight_lines(line):
    """Three hearts in one line, and a player with two more. The other has a pair of aces."""
    rest = iter(["2c", "4d", "6s", "8c", "Td", "Qs"])
    square = [["3h", "7h", "9h"][line.index(i)] if i in line else next(rest) for i in range(9)]
    rows = " ".join("".join(square[i:i + 3]) for i in (0, 3, 6))
    assert result(["KhJhAs5c", "AcAdKs5d"], rows) == [(0, None, 1, 200, "Flush")]


def test_three_that_are_no_line():
    # Hearts lie top left, top right and bottom right: no line. One pair of aces beats king high, and nobody plays three of their own cards.
    assert result(["KhJh4c5c", "AcAdAs5d"], "3h4d9h 6s8c2d Qs2s7h") == [(0, None, 2, 200, "One pair")]


def test_a_tie_and_the_odd_chip():
    # Queen and jack with ten nine eight in the middle row. 51 each in the main pot, the odd chip goes to the left of the button.
    assert result(["QcJc2h3h", "QdJd2s3s", "AhAd4h4s"], "KhKs5c Th9s8d 6c5d7c", [101, 101, 51]) \
        == [(0, None, 1, 77, "Straight"), (0, None, 2, 76, "Straight"), (1, None, 1, 50, "Straight"), (1, None, 2, 50, "Straight")]


def test_the_streets_one_by_one():
    h = Hand.new("h", "tictac", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    seen = []
    while not h.done:
        v = h.view(None)
        if not seen or seen[-1][0] != v["street"]:
            seen.append((v["street"], len(v["board"]), h.to_act))
        assert len(h.view(1)["players"][0]["cards"]) == 4 and h.legal()["raise"]["pot"]
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert seen == [("preflop", 0, 3), ("corners", 4, 1), ("edges", 8, 1), ("centre", 9, 1)] and h.legal() == OFF


def test_a_table_never_asks_to_run_it_twice():
    for game, asks in (("tictac", False), ("plo", True)):
        t = make(3, games=[game], run_twice="ask")
        host(t, "start")
        while t.hand and not t.asked and t.hand.to_act is not None:
            legal = t.hand.legal()
            move(t, legal["raise"]["kind"], amount=legal["raise"]["max"]) if legal["raise"] else move(t, "call")
        assert bool(t.asked) == asks and "boards" not in t.view_for(t.host, NOW)["hand"]
        if not asks:
            assert t.hand is None and len(t.history[-1]["board"]) == 9
            state, hand = json.loads(json.dumps(t.dump()))
            Table.load(state, hand, t.clock, NOW)


def test_the_deck_holds_for_six():
    h = Hand.new("h", "tictac", [(i, 30) for i in range(6)], 0, Stakes())
    while h.to_act is not None:
        h.act(h.to_act, h.legal()["raise"]["kind"], h.legal()["raise"]["max"]) if h.legal()["raise"] else h.act(h.to_act, "call")
    v = h.view(None)
    cards = [c["card"] for x in [v["board"], *(p["cards"] for p in v["players"])] for c in x]
    assert len(set(cards)) == len(cards) == 33 and set(cards) < set(CARDS) and len(v["seals"]) == 1 and sum(h.stacks().values()) == 180
