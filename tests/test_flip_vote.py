"""A flip proposed by somebody other than the host: it needs a majority, and nobody is in it without their own yes."""
import random

import pytest

from poker import table as mod
from test_flip_roll import due, reload, send, view
from test_gamelog import check_fields
from test_ledger import balanced
from test_table import NOW, code, host, make, move, person, total

WAIT = 60


def propose(t, i=1, amount=100, now=NOW):
    send(t, person(t, i), "flip_start", now, amount=amount)
    due(t, now)


def say(t, i, yes, now=NOW):
    send(t, person(t, i), "flip_join", now, yes=yes)
    due(t, now)


def last(t):
    return t.log[-1]["text"]


@pytest.mark.parametrize("n, needs", [(2, 2), (3, 2), (4, 3), (5, 3), (6, 4)])
def test_more_than_half_must_want_it(n, needs):
    for yes in range(n):  # besides the one who proposed
        t = make(n)
        propose(t)
        ids = [person(t, i).id for i in range(n)]
        v = view(t, person(t, 0))
        assert v["flip"] == {"amount": 100, "game": "nlhe", "deadline": int((NOW + 15) * 1000), "in": [ids[1]], "needs": needs, "yours": None, "eligible": ids}
        assert v["flip_by"] == {"person": ids[1], "vote": True} and view(t, person(t, 1))["flip"]["yours"] is True
        others = [i for i in range(n) if i != 1]
        for k, i in enumerate(others):
            if t.flip:
                say(t, i, k < yes)
        assert not t.flip and view(t)["flip_by"] is None
        if yes + 1 >= needs:
            assert set(t.dealt) == {1, *others[:yes]} and t.history[-1]["kind"] == "flip" and t.history[-1]["pot"] == 100 * (yes + 1)
            assert all(person(t, i).stack == 1000 for i in others[yes:])
        else:
            assert not t.history and last(t) == f"No flip: {yes + 1} of {n} said yes, {needs} needed"
            assert all(p.stack == 1000 for p in t.people.values())
        balanced(t)
        check_fields(t.events)


def test_the_hosts_and_cohosts_need_no_majority():
    t = make(5)
    host(t, "cohost", person=person(t, 2).id)
    for i in (0, 2):
        send(t, person(t, i), "flip_start", amount=10)
        due(t)
        assert view(t)["flip"]["needs"] is None and view(t)["flip"]["in"] == [] and view(t)["flip_by"] == {"person": person(t, i).id, "vote": False}
        for k in range(5):
            say(t, k, k in (3, 4))
        assert set(t.dealt) == {3, 4} and len(t.history) == 1 + (i == 2)
        due(t, NOW + 30)


def test_it_ends_early_when_all_have_answered_or_no_majority_is_left():
    t = make(5)
    propose(t)
    say(t, 0, False)
    say(t, 2, False)
    assert t.flip  # the other two could still make it three
    say(t, 0, True)  # changed their mind
    say(t, 3, False)
    assert t.flip and view(t)["flip"]["in"] == [person(t, i).id for i in (0, 1)]
    say(t, 0, False)
    assert not t.flip and last(t) == "No flip: 1 of 5 said yes, 3 needed"
    t = make(5)
    propose(t)
    for i in (0, 2):
        say(t, i, True)
    assert t.flip  # a majority, but the others may still want to be in
    due(t, NOW + 14.9)
    assert t.flip
    due(t, NOW + 15)
    assert set(t.dealt) == {0, 1, 2}
    assert person(t, 3).stack == person(t, 4).stack == 1000


def test_no_answer_is_no_yes():
    t = make(4)
    propose(t)
    say(t, 0, True)
    due(t, NOW + 15)
    assert not t.history and last(t) == "No flip: 2 of 4 said yes, 3 needed"


def test_who_may_propose_and_what():
    t = make(4)
    host(t, "set_stack", person=person(t, 1).id, stack=99)
    host(t, "set_stack", person=person(t, 2).id, stack=250)
    host(t, "set_stack", person=person(t, 3).id, stack=5000)
    assert code(send, t, person(t, 1), "flip_start", amount=100) == "flip_short"
    assert code(send, t, person(t, 3), "flip_start", amount=1001) == "flip_too_big"
    for bad in (0, -5, 1.5, "10", 10**8, None):
        assert code(send, t, person(t, 1), "flip_start", amount=bad) == "invalid"
    propose(t, 2, 137)  # any amount
    assert view(t)["flip"]["eligible"] == [person(t, i).id for i in (0, 2, 3)] and view(t)["flip"]["needs"] == 2
    assert code(send, t, person(t, 1), "flip_join", yes=True) == "forbidden"
    for i in (0, 3):  # one at a time, also for the host
        assert code(send, t, person(t, i), "flip_start", amount=10) == "flip_open"
    for i in (1, 3):
        assert code(send, t, person(t, i), "flip_cancel") == "forbidden"
    assert t.flip


@pytest.mark.parametrize("how", ["cancel", "no"])
def test_taking_it_back_and_the_wait(how):
    t = make(3)
    propose(t)
    send(t, person(t, 1), "flip_cancel") if how == "cancel" else send(t, person(t, 1), "flip_join", yes=False)
    assert not t.flip and last(t) == "P1 took the flip back" and code(send, t, person(t, 1), "flip_cancel") == "no_flip"
    assert view(t, person(t, 1))["you"]["flip_wait"] == mod._ms(NOW + WAIT)
    assert all(view(t, person(t, i))["you"]["flip_wait"] is None for i in (0, 2))  # nobody else's business
    assert code(send, t, person(t, 1), "flip_start", NOW + WAIT - 1, amount=100) == "flip_wait"
    propose(t, 2, now=NOW + 1)  # only the one person waits
    host(t, "flip_cancel", NOW + 2)
    assert last(t) == "The flip is off"
    host(t, "flip_start", NOW + 3, amount=5)  # and never the host
    host(t, "flip_cancel", NOW + 3)
    host(t, "flip_start", NOW + 3, amount=5)
    host(t, "flip_cancel", NOW + 3)
    t = reload(t, NOW + 4)
    assert code(send, t, person(t, 1), "flip_start", NOW + WAIT - 1, amount=100) == "flip_wait"
    propose(t, 1, now=NOW + WAIT)
    assert t.flip and view(t, person(t, 1), NOW + WAIT)["you"]["flip_wait"] is None


def test_the_wait_after_a_no_but_not_after_a_flip():
    t = make(3)
    propose(t)
    say(t, 0, True)
    say(t, 2, False)
    assert len(t.history) == 1
    propose(t, now=NOW + 1)
    due(t, NOW + 100)
    assert len(t.history) == 1 and code(send, t, person(t, 1), "flip_start", NOW + 101, amount=5) == "flip_wait"


def test_during_a_hand_it_is_asked_after_it():
    t = make(3)
    host(t, "start")
    propose(t)
    v = view(t)
    assert v["flip"] is None and v["flip_next"] == 100 and v["flip_by"] == {"person": person(t, 1).id, "vote": True}
    assert code(send, t, person(t, 2), "flip_join", yes=True) == "no_flip"
    send(t, person(t, 1), "flip_cancel")  # nobody was asked, so a slip costs little
    assert view(t, person(t, 1))["you"]["flip_wait"] == mod._ms(NOW + 10)
    propose(t, amount=50, now=NOW + 10)
    while t.hand:
        move(t, "fold", NOW + 10)
    due(t, NOW + 10)
    assert view(t)["flip"]["in"] == [person(t, 1).id] and t.next_at is None
    say(t, 0, True, NOW + 11)
    say(t, 2, True, NOW + 11)
    assert t.flip and not t.hand and t.own_until == NOW + 16  # the hand before is still being looked at
    due(t, NOW + 16)
    assert t.history[-1]["kind"] == "flip"
    balanced(t)


def test_a_no_after_a_hand_brings_the_next_hand():
    t = make(3)
    host(t, "start")
    propose(t)
    while t.hand:
        move(t, "fold")
    due(t)
    say(t, 0, False, NOW + 1)
    say(t, 2, False, NOW + 1)
    assert not t.flip and t.next_at == NOW + 6
    due(t, NOW + 6)
    assert t.hand and not t.hand.flip


def test_whoever_proposed_it_lost_the_chips_or_left_during_the_hand():
    for how in ("broke", "left", "away"):
        t = make(4)
        host(t, "start")
        propose(t, 2)
        if how == "broke":
            host(t, "set_stack", person=person(t, 2).id, stack=99)
        elif how == "left":
            send(t, person(t, 2), "leave")
        else:
            t.set_online(person(t, 2).id, False, NOW)
        while t.hand:
            move(t, "fold")
        due(t)
        assert not t.flip and last(t) == "The flip is off", how
        due(t, NOW + 6)
        assert t.hand and not t.hand.flip


def test_people_go_while_it_is_asked():
    t = make(5)
    propose(t)
    say(t, 0, True)
    say(t, 2, False)
    assert view(t)["flip"]["needs"] == 3
    send(t, person(t, 2), "leave")
    t.set_online(person(t, 4).id, False, NOW)
    due(t)
    assert view(t)["flip"]["needs"] == 2 and len(view(t)["flip"]["eligible"]) == 3  # counted among those who are here
    say(t, 3, False)
    assert set(t.dealt) == {0, 1} and t.history[-1]["kind"] == "flip"
    # The connection of the one who proposed it: they are out of it, the others decide.
    t = make(4)
    propose(t)
    t.set_online(person(t, 1).id, False, NOW)
    say(t, 0, True)
    say(t, 2, True)
    say(t, 3, False)
    assert set(t.dealt) == {0, 2} and person(t, 1).stack == 1000
    # They leave: nobody proposes it any more.
    t = make(4)
    propose(t)
    say(t, 0, True)
    send(t, person(t, 1), "leave")
    due(t)
    assert not t.flip and not t.history and last(t) == "The flip is off"
    # Everybody else goes.
    t = make(3)
    propose(t)
    for i in (0, 2):
        t.set_online(person(t, i).id, False, NOW)
    due(t)
    assert not t.flip and not t.history


def test_paused_and_a_restart_in_the_middle():
    t = make(3)
    host(t, "start")
    host(t, "pause")
    while t.hand:
        move(t, "fold")
    propose(t, now=NOW + 60)
    say(t, 0, True, NOW + 60)
    t = reload(t, NOW + 74)
    assert view(t)["flip"]["needs"] == 2 and view(t)["flip"]["in"] == [person(t, i).id for i in (0, 1)] and view(t)["flip_by"]["vote"]
    due(t, NOW + 76)
    assert t.flip  # the server was away: a little more time
    due(t, NOW + 84)
    assert t.history[-1]["kind"] == "flip" and set(t.dealt) == {0, 1} and t.status == "paused" and t.next_at is None


def test_an_update_waits_for_an_open_one_and_holds_back_the_next():
    t = make(3)
    t.hold(True, NOW)
    propose(t)
    assert view(t)["flip"] is None and view(t)["flip_next"] == 100 and not t.busy(NOW)
    t.hold(False, NOW + 1)
    due(t, NOW + 1)
    t.hold(True, NOW + 1)
    assert view(t)["flip"] and t.busy(NOW + 1)
    say(t, 0, True, NOW + 2)
    say(t, 2, True, NOW + 2)
    assert t.history[-1]["kind"] == "flip"


def test_a_flip_open_in_a_table_of_the_version_before():
    t = make(4)
    host(t, "flip_start", amount=50)
    due(t)
    say(t, 1, True)
    state, hand = t.dump()
    del state["flip"]["vote"], state["flip_wait"]
    t = mod.Table.load(state, hand, t.clock, NOW)
    assert view(t)["flip"]["needs"] is None and view(t)["flip_by"] == {"person": t.host, "vote": False}
    say(t, 0, False)
    say(t, 2, True)
    say(t, 3, False)
    assert set(t.dealt) == {1, 2} and t.history[-1]["kind"] == "flip"


def test_becoming_host_does_not_change_what_is_asked():
    t = make(4)
    propose(t)
    host(t, "transfer", person=person(t, 1).id)
    assert view(t)["flip"]["needs"] == 3
    send(t, person(t, 1), "flip_cancel")
    send(t, person(t, 1), "flip_start", amount=5)  # as the host at once
    assert t.flip and not t.flip["vote"]


@pytest.mark.parametrize("seed", range(30))
def test_nobody_pays_without_a_yes(seed):
    """Anybody does anything at any time. Chips add up, and who is dealt into a flip said yes last."""
    rng = random.Random(seed)
    t, now, seen = make(rng.randint(2, 6)), NOW, 0
    chips = total(t)
    if rng.random() < .5:
        host(t, "start")
    said = {}
    for _ in range(400):
        now += rng.choice((0, .5, 3))
        p, before = rng.choice(list(t.people.values())), t.flip
        kind = rng.choice(["flip_start", "flip_join", "flip_join", "flip_join", "flip_cancel", "online", "move", "move", "restart"])
        try:
            if kind == "flip_start":
                send(t, p, kind, now, amount=rng.choice((1, 50, 333, 900)))
                said = {p.id} if t.flip["vote"] else set()
                assert t.flip["vote"] == (p.id != t.host)
            elif kind == "flip_join":
                yes = rng.random() < .7
                send(t, p, kind, now, yes=yes)
                said = said | {p.id} if yes else said - {p.id}
            elif kind == "flip_cancel" and rng.random() < .2:
                send(t, p, kind, now)
                assert p.id in (t.host, before["by"])
            elif kind == "online":
                t.set_online(p.id, rng.random() < .8, now)
            elif kind == "move" and t.hand and t._actor():
                move(t, "fold" if rng.random() < .5 or not t.hand.legal()["check"] else "check", now)
            elif kind == "restart" and rng.random() < .1:
                t = reload(t, now)
        except mod.Refused:
            pass
        due(t, now)
        assert total(t) == chips
        done = [h for h in t.history if h.get("kind") == "flip"]
        if len(done) > seen and t.history[-1].get("kind") == "flip" and before and not t.flip:
            assert {q["person"] for q in done[-1]["players"]} <= said and len(done[-1]["players"]) >= 2
        seen = len(done)
    check_fields(t.events)
