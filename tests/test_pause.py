"""How long the table waits after a hand: as long as the page needs to show it. tools/check_pace.py measures the page itself."""
import random

import pytest

from conftest import sow
from poker import table as mod
from poker.games import GAMES, ONCE, SINGLES
from poker.hands import OwnHighHand, PointsHand, hand_type
from test_choice import choose
from test_flip_roll import due, facing_a_bet, flip, offer, reload, send, view
from test_table import NOW, all_pass, host, make, move, person, through

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
ONE = {"nlhe", "pineapple", "irish", "plo", "plo5", "plo6", "tictac", "tesseract", "auction", "auctionplo", "crayfish"}  # the pot is not split


def play(game, street=None, answers=None, fold=False, players=3):
    """A hand to its end. Everybody all in on `street`, if any. (table, when it ended)"""
    t, now = make(players, games=[game], run_twice="off" if answers is None else "ask"), NOW
    host(t, "start")
    now = through(t, now)
    while t.hand:
        if t.asked:
            for pid in list(t.asked):
                t.command(pid, {"type": "run_twice", "yes": answers}, now)
        elif t.hand.waiting in ("deal", "throw"):
            now = t.next_event(now)
            t.tick(now)
        elif not all_pass(t, now):
            legal = t.hand.legal()
            if legal["draw"]:
                move(t, "draw", now, cards=[])
            elif fold and legal["call"]:
                move(t, "fold", now)
            elif legal["raise"] and street and t.hand.view(None)["street"] == street:
                move(t, legal["raise"]["kind"], now, amount=legal["raise"]["max"])
            else:
                move(t, "check" if legal["check"] else "call", now)
    return t, now


def parts(game, runs=1):
    """How many times a part of the pot is told: once for each run, but once in all where the board does not matter."""
    return sum(1 if issubclass(hand_type(h), (OwnHighHand, PointsHand)) else runs for h in GAMES[game]["hands"])


def wait(t, now):
    assert t.next_at in (None, t.own_until)
    return round(t.own_until - now, 6)


@pytest.mark.parametrize("game", SINGLES)
def test_the_quick_ones_stay_quick(game):
    assert 2.9 < wait(*play(game, fold=True)) < 3.1  # nobody wanted it
    t, now = play(game)
    if game in ONE:
        assert 6 < wait(t, now) < 9  # the winning cards are in the middle for four seconds
    else:
        assert 9 <= wait(t, now) < 12 + 2 * max(0, parts(game) - 3)  # two or three parts are told one after the other. SOHE Drawmabacc has a fourth


@pytest.mark.parametrize("game", SINGLES)
def test_what_has_more_to_show_gets_more(game):
    waits = [wait(*play(game, s)) for s in ("preflop", "edges" if game.startswith("tictac") else "sides" if game == "tesseract" else "turn")]
    assert 6 < waits[1] and waits[0] < (22 if game == "tesseract" else 20)  # sixteen board cards take their time
    if game == "crayfish":
        return  # the server throws each die by itself, so only the last one is left at the end
    if game in ONE:
        assert waits[0] > waits[1] + (0 if game in ("pineapple", "irish") else 2)  # there the flop is out before the last decision, whatever came first
    if game in ONCE:
        return
    # Each street of two runs is sent alone, and shown while the server waits for the next. Only the last one is left at the end.
    assert wait(*play(game, "flop", answers=True)) < 15 + 2 * max(0, parts(game, 2) - 5)  # five are the most that games of five cards have to tell, two seconds for each more


def test_nothing_hidden_counts():
    """The wait is worked out from the public view alone, which anybody at the table can do too."""
    for game in SINGLES:
        for seed in range(6):
            random.seed(seed)
            t, now = play(game, random.choice([None, "preflop", "flop"]))
            h = t.history[-1]
            [mine] = {wait(t, now)}
            told = [i for i in range(len(h["log"]) + 1) if any(round(mod._show_time(h, i) + rest, 6) == mine for rest in mod.REST)]
            assert told


def test_cards_shown_and_a_rabbit_hunt_are_seen_for_three_seconds():
    t, now = play("nlhe", fold=True)
    end = t.next_at
    host(t, "rabbit", now + .5, hand=t.history[-1]["hand"])
    assert t.next_at == t.own_until == now + 3.5
    host(t, "rabbit", now + 2, hand=t.history[-1]["hand"])  # it lies there already
    assert t.next_at == now + 3.5 > end
    host(t, "show", now + 3, cards=[0])
    assert t.next_at == t.own_until == now + 6
    host(t, "show", now + 5, cards=[1])  # once for each player, or one could hold up the table card by card
    assert t.next_at == t.own_until == now + 6
    due(t, now + 6)
    assert t.hand


def test_with_time_to_spare_nothing_is_added():
    t, now = play("nlhe", "preflop")
    before, t.next_at = t.own_until, t.own_until
    host(t, "show", now + 1, cards=[0, 1])
    assert t.own_until == t.next_at == before


def ending(pot, start):
    """A hand of two that ended in a showdown for this pot."""
    t = make(2, stakes={"small_blind": 10, "big_blind": 20})
    for p in t.people.values():
        p.stack = p.bought_in = start
    host(t, "start")
    move(t, "raise", amount=pot // 2) if pot > 40 else move(t, "call")
    move(t, "call" if pot > 40 else "check")
    while t.hand:
        move(t, "check")
    return t


@pytest.mark.parametrize("pot, start, size", [
    (40, 2000, 0), (280, 2000, 0), (300, 2000, 1), (800, 2000, 1), (1180, 2000, 1), (1200, 2000, 2), (1600, 2000, 2),
    (400, 400, 2), (400, 380, 2), (400, 420, 1), (200, 100, 0)])  # half a stack and 20 big blinds. A tiny stack all in is no big pot
def test_the_rest_goes_by_the_pot_in_big_blinds_and_by_the_stacks(pot, start, size):
    """Blinds of 10 and 20."""
    t = ending(pot, start)
    [won] = {sum(w["amount"] for w in t.history[-1]["wins"])}
    assert won == pot
    h = t.history[-1]
    assert t.spare + mod.REST[0] == mod.REST[size] or len(h["wins"]) > 1
    assert 6 < t.own_until - NOW - mod.REST[size] < 17


def test_a_bet_nobody_called_makes_no_pot_big():
    t = make(3)
    host(t, "start")
    move(t, "raise", amount=1000)
    move(t, "fold")
    move(t, "fold")
    assert wait(t, NOW) < 4


def test_with_the_bounty_on_every_fold_gives_time_to_show():
    """The same for all, whatever the winner had: the time must not tell."""
    waits = set()
    for seed in range(5):
        random.seed(seed)
        t = make(3, games=["nlhe"], bounty_card=20)
        host(t, "start")
        while t.hand:
            move(t, "fold")
        waits.add(wait(t, NOW))
    assert len(waits) == 1 and 4.9 < min(waits) < 5.2


def test_a_first_pause_is_as_long_as_before():
    t = make(2)
    host(t, "start")
    while t.hand:
        move(t, "fold")
    p = person(t, 1)
    t.command(p.id, {"type": "sit_out"}, NOW)
    due(t, t.next_at)
    assert not t.hand and t.next_at is None
    t.command(p.id, {"type": "sit_in"}, NOW + 60)
    assert t.next_at == NOW + 66


def test_a_restart_in_the_middle(monkeypatch):
    for seed in range(20):  # the first deck after which two still have chips
        sow(monkeypatch, seed)
        t, now = play("omahajack", "preflop")
        if t.next_at is not None:
            break
    at = t.own_until
    assert at > now + 6 and t.next_at is not None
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
    assert t.choosing["deadline"] == t.shown_at + mod.READ + 30
    choose(t, "plo", NOW + 1)
    flip(t, [0, 1, 2], now=NOW + 6)
    assert not t.choosing and t.next_at == t.own_until > NOW + 17


def test_a_roll_has_its_own_time_on_top():
    t = make(3)
    facing_a_bet(t)
    offer(t)
    assert 17 < t.own_until - NOW < 19  # 7.6 of it for the roll
