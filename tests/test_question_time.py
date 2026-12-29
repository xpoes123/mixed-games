"""What is asked after a hand: everybody has the full time to answer, counted from when the page has shown the end of the hand and the buttons can come."""
import random

import pytest

from poker import table as mod
from poker.house import show_time as house_time
from poker.ofc import show_time as ofc_time
from test_flip_roll import due, reload, send, view
from test_table import NOW, all_pass, host, make, move, person


def play(t, now=NOW):
    """Down to the showdown, everybody calls. Returns how long the page takes to show its end."""
    rng = random.Random(1)
    while t.hand:
        told, legal = t.told, t.hand.legal()
        if t.hand.waiting:
            due(t, t.deadline)
        elif not all_pass(t, now, rng=rng):
            move(t, *(("draw",) if legal["draw"] else ("check" if legal["check"] else "call",)), now, **({"cards": []} if legal["draw"] else {}))
    return mod._show_time(t.history[-1], told, t.history[-1]["pays"])


SPLIT = [("drawmabacc", {}), ("tictacbacc", {"double": True}), ("nlhe", {})]


@pytest.mark.parametrize("of", [False, True])
@pytest.mark.parametrize("game,over", SPLIT)
def test_a_flip_after_a_long_end_leaves_all_the_time_to_say_yes(game, over, of):
    t = make(4, games=[game], **over)
    host(t, "start")
    send(t, person(t, 1), "flip_start", NOW, amount=50, **({"of": person(t, 1).id} if of else {}))
    show = play(t)
    if game != "nlhe":
        assert show > 8  # long enough for people to have missed the question
    due(t, NOW)
    assert view(t)["flip"]["deadline"] >= mod._ms(NOW + show + t.clock.flip)
    for i in range(4):
        t.tick(NOW + show + t.clock.flip - .1)
        send(t, person(t, i), "flip_join", NOW + show + t.clock.flip - .1, yes=True)
    due(t, NOW + show + t.clock.flip)
    assert t.history[-1]["kind"] == "flip"


def test_a_flip_started_while_the_end_is_shown_and_one_long_after():
    t = make(4, games=["drawmabacc"])
    host(t, "start")
    show = play(t)
    send(t, person(t, 0), "flip_start", NOW + 2, amount=50)
    due(t, NOW + 2)
    assert t.flip["deadline"] == pytest.approx(NOW + show + 15, abs=.01)
    host(t, "flip_cancel", NOW + 3)
    host(t, "pause", NOW + 3)
    send(t, person(t, 0), "flip_start", NOW + 100, amount=50)
    due(t, NOW + 100)
    assert t.flip["deadline"] == NOW + 115


def test_who_picks_the_game_has_the_time_from_when_the_question_comes():
    for game, over in SPLIT:
        t = make(3, games=[game, "plo"], choice="hand", pick_seconds=30, **over)
        host(t, "start")
        due(t, NOW)
        send(t, t.people[t.choosing["person"]], "choose_game", NOW, game=game, double=bool(over))
        due(t, t._deal_at())
        now = NOW + 200
        for pid in t.passing or ():
            t.passing[pid] = now + 30
        show = play(t, now)
        assert t.choosing["deadline"] == pytest.approx(now + show + mod.READ + 30, abs=.01)  # static/choose.js leaves the result alone for READ


def test_a_restart_keeps_an_open_question():
    t = make(4, games=["drawmabacc"])
    host(t, "start")
    send(t, person(t, 1), "flip_start", NOW, amount=50)
    play(t)
    due(t, NOW)
    until = t.flip["deadline"]
    assert reload(t, NOW).flip["deadline"] == until
