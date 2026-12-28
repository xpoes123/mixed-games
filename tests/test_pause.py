"""How long the table waits after a hand: as long as the page needs to show it. tools/check_pace.py measures the page itself."""
import random

import pytest

from poker import table as mod
from poker.games import ONCE, READY
from test_choice import choose
from test_flip_roll import due, facing_a_bet, flip, offer, reload, send, view
from test_table import NOW, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
ONE = {"nlhe", "pineapple", "plo", "plo5", "plo6", "tictac", "tesseract"}  # the pot is not split


def play(game, street=None, answers=None, fold=False, players=3):
    """A hand to its end. Everybody all in on `street`, if any. (table, when it ended)"""
    t, now = make(players, games=[game], run_twice="off" if answers is None else "ask"), NOW
    host(t, "start")
    while t.hand:
        if t.asked:
            for pid in list(t.asked):
                t.command(pid, {"type": "run_twice", "yes": answers}, now)
        elif t.hand.waiting == "deal":
            now = t.next_event(now)
            t.tick(now)
        else:
            legal = t.hand.legal()
            if legal.get("pick"):
                move(t, legal["pick"]["do"], now, cards=t.hand.usual_pick())
            elif legal["draw"]:
                move(t, "draw", now, cards=[])
            elif fold and legal["call"]:
                move(t, "fold", now)
            elif legal["raise"] and street and t.hand.view(None)["street"] == street:
                move(t, legal["raise"]["kind"], now, amount=legal["raise"]["max"])
            else:
                move(t, "check" if legal["check"] else "call", now)
    return t, now


def wait(t, now):
    assert t.next_at in (None, t.own_until)
    return round(t.own_until - now, 6)


@pytest.mark.parametrize("game", READY)
def test_the_quick_ones_stay_quick(game):
    assert wait(*play(game, fold=True)) == 6
    t, now = play(game)
    if game in ONE:
        assert 6 < wait(t, now) < 9.5  # the winning cards are in the middle for four seconds
    else:
        assert 9 <= wait(t, now) < 12  # two or three parts are told one after the other


@pytest.mark.parametrize("game", READY)
def test_what_has_more_to_show_gets_more(game):
    waits = [wait(*play(game, s)) for s in ("preflop", "edges" if game.startswith("tictac") else "sides" if game == "tesseract" else "turn")]
    assert 6 < waits[1] and waits[0] < (22 if game == "tesseract" else 20)  # sixteen board cards take their time
    if game in ONE:
        assert waits[0] > waits[1] + (0 if game == "pineapple" else 2)  # there the flop is out before the last decision, whatever came first
    if game in ONCE:
        return
    # Each street of two runs is sent alone, and shown while the server waits for the next. Only the last one is left at the end.
    assert wait(*play(game, "flop", answers=True)) < 15


def test_nothing_hidden_counts():
    """The wait is worked out from the public view alone, which anybody at the table can do too."""
    for game in READY:
        for seed in range(6):
            random.seed(seed)
            t, now = play(game, random.choice([None, "preflop", "flop"]))
            h = t.history[-1]
            [mine] = {wait(t, now)}
            told = [i for i in range(len(h["log"]) + 1) if round(6 * max(1, (mod._show_time(h, i) + mod.READ) / 6), 6) == mine]
            assert told


def test_a_rabbit_hunt_does_not_lengthen_it():
    t, now = play("nlhe", fold=True)
    before = t.next_at
    host(t, "rabbit", now + 1, hand=t.history[-1]["hand"])
    assert view(t, now=now + 1)["rabbit"]["cards"] and t.next_at == t.own_until == before == now + 6


def test_a_restart_in_the_middle():
    t, now = play("omahajack", "preflop")
    at = t.own_until
    assert at > now + 6
    if t.next_at is None:  # one player has everything
        pytest.skip("nobody left to play")
    t = reload(t, now + 3)
    assert t.next_at == t.own_until == at
    at = t._deal_at()  # a little later when somebody lost everything
    assert at == t.next_at + (t.clock.broke if t._broke() else 0) and view(t, now=now + 3)["next_hand_at"] == mod._ms(at)
    due(t, at - .1)
    assert not t.hand
    due(t, at)
    assert t.hand


def test_a_flip_after_a_restart_waits_for_the_hand_before():
    t = make(3)
    flip(t, [0, 1, 2])
    at = t.own_until
    host(t, "flip_start", NOW + 1, amount=20)
    due(t, NOW + 1)
    t = reload(t, NOW + 2)
    for i in range(3):
        send(t, person(t, i), "flip_join", NOW + 3, yes=True)
    due(t, at - .1)
    assert len(t.history) == 1
    due(t, at)
    assert len(t.history) == 2


def test_a_choice_counts_from_the_end_of_what_is_shown():
    t = make(3, games=["omahabac", "plo"], choice="hand")
    host(t, "start")
    choose(t, "omahabac")
    due(t)
    while t.hand:
        legal = t.hand.legal()
        move(t, "fold") if legal["call"] else move(t, "check")
    assert t.choosing["deadline"] == NOW + 20
    choose(t, "plo", NOW + 1)
    flip(t, [0, 1, 2], now=NOW + 6)
    assert not t.choosing and t.next_at == t.own_until > NOW + 17


def test_a_roll_has_its_own_time_on_top():
    t = make(3)
    facing_a_bet(t)
    offer(t)
    assert 20 < t.own_until - NOW < 22
