"""A flip proposed by somebody other than the host: it needs a majority, and nobody is in it without their own yes."""
import random

import pytest

from poker import table as mod
from test_flip_roll import due, reload, send, view
from test_gamelog import check_fields
from test_ledger import balanced
from test_table import NOW, add, code, host, make, move, person, total

def propose(t, i=1, amount=100, now=NOW):
    send(t, person(t, i), "flip_start", now, amount=amount)
    due(t, now)


def say(t, i, yes, now=NOW):
    send(t, person(t, i), "flip_join", now, yes=yes)
    due(t, now)


def voters(n):
    """Nobody among them is the host, whose yes would be enough."""
    t = make(n)
    allowed = t._allowed
    t._allowed = lambda p, need, now: need != "approve" and allowed(p, need, now)
    return t


def last(t):
    return t.log[-1]["text"]


@pytest.mark.parametrize("n, needs", [(2, 2), (3, 2), (4, 3), (5, 3), (6, 4)])
def test_more_than_half_must_want_it(n, needs):
    for yes in range(n):  # besides the one who proposed
        t = voters(n)
        propose(t)
        ids = [person(t, i).id for i in range(n)]
        v = view(t, person(t, 0))
        assert v["flip"] == {"amount": 100, "game": "nlhe", "deadline": int((NOW + 15) * 1000), "in": [ids[1]], "needs": needs, "yours": None, "eligible": ids, "share": 100}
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
    t = voters(5)
    propose(t)
    say(t, 0, False)
    say(t, 2, False)
    assert t.flip  # the other two could still make it three
    say(t, 0, True)  # changed their mind
    say(t, 3, False)
    assert t.flip and view(t)["flip"]["in"] == [person(t, i).id for i in (0, 1)]
    say(t, 0, False)
    assert not t.flip and last(t) == "No flip: 1 of 5 said yes, 3 needed"
    t = voters(5)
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
    t = voters(4)
    propose(t)
    say(t, 0, True)
    due(t, NOW + 15)
    assert not t.history and last(t) == "No flip: 2 of 4 said yes, 3 needed"


def test_who_may_propose_and_what():
    t = make(4)
    host(t, "set_stack", person=person(t, 1).id, stack=0)
    host(t, "set_stack", person=person(t, 2).id, stack=250)
    host(t, "set_stack", person=person(t, 3).id, stack=5000)
    assert code(send, t, person(t, 1), "flip_start", amount=100) == "flip_short"
    assert code(send, t, person(t, 3), "flip_start", amount=5001) == "flip_too_big"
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


def waits(t, now=NOW):
    """Hands until a flip may be proposed. The same for everybody but the host, and the server holds to it."""
    said = {view(t, p, now)["you"]["flip_wait"] for p in t.people.values() if p.id != t.host}
    assert len(said) == 1 and view(t, None, now)["you"]["flip_wait"] is None
    n = said.pop()
    if n:
        for p in t.people.values():
            if p.id != t.host:
                assert code(send, t, p, "flip_start", now, amount=100) == "flip_wait"
    return n or 0


def fold(t, now):
    """One hand, whoever it is for."""
    if not t.hand:
        host(t, "start", now) if t.status != "playing" else t.tick(t.next_event(now))
        while not t.hand:
            t.tick(t.next_event(now))
    while t.hand:
        move(t, "fold", now)


@pytest.mark.parametrize("how", ["cancel", "no", "host", "nobody"])
@pytest.mark.parametrize("n", [2, 3, 5])
def test_a_proposal_that_came_to_nothing_costs_the_table_an_orbit(how, n):
    t = make(n)
    propose(t)
    if how == "cancel":
        send(t, person(t, 1), "flip_cancel")
    elif how == "no":
        send(t, person(t, 1), "flip_join", yes=False)
    elif how == "host":
        host(t, "flip_cancel")
    else:
        due(t, NOW + 100)
    assert not t.flip and not t.history
    now = NOW + 10_000  # time alone changes nothing
    for left in range(max(3, n), 0, -1):
        assert waits(t, now) == left
        now += 100
        fold(t, now)
    assert waits(t, now) == 0
    send(t, person(t, 1), "flip_start", now, amount=100)
    assert t.flip


def test_people_cannot_take_turns_or_come_back_as_somebody_new():
    t = make(3)
    propose(t)
    send(t, person(t, 1), "flip_cancel")
    assert waits(t) == 3
    send(t, person(t, 1), "leave")
    assert waits(t) == 3
    add(t, 4)
    t.set_online(person(t, 4).id, True, NOW)
    t.set_online(person(t, 2).id, False, NOW)
    t.set_online(person(t, 2).id, True, NOW)
    assert waits(t) == 3
    t = reload(t, NOW + 5)
    assert waits(t, NOW + 5) == 3
    host(t, "settings", NOW + 5, games=["plo"])
    host(t, "settings", NOW + 5, flips=False)
    assert view(t, person(t, 2), NOW + 5)["you"]["flip_wait"] is None and code(send, t, person(t, 2), "flip_start", NOW + 5, amount=5) != "flip_wait"
    host(t, "settings", NOW + 5, flips=True)
    fold(t, NOW + 9)
    assert waits(t, NOW + 9) == 2


def test_the_host_and_co_host_start_one_at_any_time():
    t = make(4)
    host(t, "cohost", person=person(t, 1).id)
    propose(t, 2)
    send(t, person(t, 2), "flip_cancel")
    assert view(t, person(t, 1))["you"]["flip_wait"] is None and view(t, person(t, 2))["you"]["flip_wait"] == 4
    for i in (0, 1, 0):
        send(t, person(t, i), "flip_start", amount=5)
        send(t, person(t, i), "flip_cancel")
    assert view(t, person(t, 2))["you"]["flip_wait"] == 4
    host(t, "transfer", person=person(t, 2).id)  # who was the host waits now
    assert code(send, t, person(t, 0), "flip_start", amount=5) == "flip_wait"
    send(t, person(t, 2), "flip_start", amount=5)


@pytest.mark.parametrize("by", [0, 1])
def test_a_flip_that_was_dealt_starts_it_and_counts_as_no_hand(by):
    t = make(4)
    for turn, now in enumerate((NOW, NOW + 100)):
        if not turn or not by:  # the host has another, and it starts again
            if turn:
                fold(t, now)
                now += 50
            send(t, person(t, by), "flip_start", now, amount=10)
            due(t, now)
            for i in range(4):
                if t.flip:
                    say(t, i, True, now)
            due(t, now)
            assert t.history[-1]["kind"] == "flip"
        assert waits(t, now) == 4
    assert waits(reload(t, now), now) == 4
    fold(t, now + 100)
    assert waits(t, now + 100) == 3


def test_a_table_saved_by_the_version_before():
    t = make(3)
    state, hand = t.dump()
    del state["flip_hands"]
    state["flip_wait"] = {person(t, 1).id: NOW + 50}
    t = mod.Table.load(state, hand, t.clock, NOW)
    assert waits(t) == 0 and "flip_wait" not in t.dump()[0]  # which that version would read as times


def test_during_a_hand_it_is_asked_after_it():
    t = make(3)
    host(t, "start")
    propose(t)
    v = view(t)
    assert v["flip"] is None and v["flip_next"] == 100 and v["flip_by"] == {"person": person(t, 1).id, "vote": True}
    assert code(send, t, person(t, 2), "flip_join", yes=True) == "no_flip"
    send(t, person(t, 1), "flip_cancel")
    assert waits(t) == 3
    for left in (2, 1, 0):  # the hand that runs counts
        fold(t, NOW + 10)
        assert waits(t, NOW + 10) == left
    while not t.hand:
        t.tick(t.next_event(NOW + 10))
    propose(t, amount=50, now=NOW + 10)
    while t.hand:
        move(t, "fold", NOW + 10)
    due(t, NOW + 10)
    assert view(t)["flip"]["in"] == [person(t, 1).id] and t.next_at is None
    say(t, 0, True, NOW + 11)
    say(t, 2, True, NOW + 11)
    assert t.flip and not t.hand and NOW + 12 < t.own_until < NOW + 14  # the hand before is still being looked at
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
    assert not t.flip and NOW + 2 < t.next_at < NOW + 4
    due(t, NOW + 6)
    assert t.hand and not t.hand.flip


def test_whoever_proposed_it_lost_the_chips_or_left_during_the_hand():
    for how in ("broke", "left", "away"):
        t = make(4)
        host(t, "start")
        propose(t, 2)
        if how == "broke":
            host(t, "set_stack", person=person(t, 2).id, stack=0)
        elif how == "left":
            send(t, person(t, 2), "leave")
        else:
            t.set_online(person(t, 2).id, False, NOW)
        while t.hand:
            move(t, "fold")
        due(t)
        assert not t.flip and last(t) == "The flip is off", how
        due(t, NOW + 6)
        while not t.hand:  # the one without chips may buy in first
            due(t, t.next_event(NOW))
        assert t.hand and not t.hand.flip


def test_people_go_while_it_is_asked():
    t = voters(5)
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
    t = voters(4)
    propose(t)
    t.set_online(person(t, 1).id, False, NOW)
    say(t, 0, True)
    say(t, 2, True)
    say(t, 3, False)
    assert set(t.dealt) == {0, 2} and person(t, 1).stack == 1000
    # They leave: nobody proposes it any more.
    t = voters(4)
    propose(t)
    say(t, 0, True)
    send(t, person(t, 1), "leave")
    due(t)
    assert not t.flip and not t.history and last(t) == "The flip is off"
    # Everybody else goes.
    t = voters(3)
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
    t.cohost, t.host = None, person(t, 2).id  # whose yes would be enough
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
    del state["flip"]["vote"], state["flip_hands"]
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


# --- the host or co-host approves it ---

@pytest.mark.parametrize("who", [0, 3])
def test_the_yes_of_the_host_or_cohost_is_enough(who):
    t = make(5)
    host(t, "cohost", person=person(t, 3).id)
    propose(t)
    assert view(t)["flip"]["needs"] == 3 and "ok" not in view(t)["flip_by"]
    say(t, who, True)
    assert view(t)["flip"]["needs"] is None and view(t)["flip_by"]["ok"] is True and last(t) == f"P{who} approves the flip"
    t = reload(t, NOW)
    for i in {0, 2, 3, 4} - {who}:
        say(t, i, False)
    assert set(t.dealt) == {1, who} and t.history[-1]["kind"] == "flip"  # and nobody else
    balanced(t)
    check_fields(t.events)


def test_approved_without_being_in_it():
    t = make(5)
    host(t, "start")
    propose(t)
    host(t, "flip_ok")  # during the hand already
    assert code(host, t, "flip_ok") == "no_flip" and code(send, t, person(t, 2), "flip_ok") == "forbidden"
    while t.hand:
        move(t, "fold")
    due(t)
    assert view(t)["flip"]["needs"] is None and view(t)["flip"]["yours"] is None
    say(t, 0, False)
    say(t, 2, True)
    due(t, NOW + 60)
    assert set(t.history[-1]["players"][i]["seat"] for i in range(2)) == {1, 2} and t.history[-1]["kind"] == "flip"


@pytest.mark.parametrize("who", [0, 3])
def test_let_them_flip_and_stay_out(who):
    """In one step: at no moment is the host or co-host in it. A second press changes nothing."""
    t = make(5)
    host(t, "cohost", person=person(t, 3).id)
    p = person(t, who)
    assert code(send, t, p, "flip_ok", out=True) == "no_flip"
    propose(t)
    for _ in range(2):
        send(t, p, "flip_ok", out=True)
        v = view(t, p)["flip"]
        assert v["needs"] is None and v["yours"] is False and p.id not in v["in"] and view(t)["flip_by"]["ok"]
    assert [x["text"] for x in t.log].count(f"P{who} approves the flip") == 1 and sum(e["event"] == "flip_join" and e["person"] == p.id for e in t.events) == 1
    other = person(t, 3 - who)
    send(t, other, "flip_ok", out=True)  # both pressed in the same moment
    assert view(t, other)["flip"]["yours"] is False
    t = reload(t, NOW)
    say(t, 2, True)
    say(t, 4, False)
    assert set(t.dealt) == {1, 2} and person(t, who).stack == 1000
    assert code(send, t, person(t, who), "flip_ok", out=True) == "no_flip"  # it is on already
    balanced(t)
    check_fields(t.events)


def test_let_them_flip_as_it_gets_its_majority_or_is_taken_back():
    t = voters(5)
    del t._allowed  # and now there is a host
    propose(t)
    say(t, 2, True)
    say(t, 3, True)  # three of five: enough, and it waits for the others
    assert t.flip and view(t)["flip"]["needs"] == 3
    host(t, "flip_ok", out=True)
    say(t, 4, False)
    assert set(t.dealt) == {1, 2, 3}
    t = make(3)
    propose(t)
    send(t, person(t, 1), "flip_cancel")
    assert code(host, t, "flip_ok", out=True) == "no_flip"
    propose_ = person(t, 1)
    t.flip_hands = 0
    propose(t)
    host(t, "cohost", person=propose_.id)
    assert code(send, t, propose_, "flip_ok", out=True) == "forbidden"  # their own: they can take it back


@pytest.mark.parametrize("watches", [True, False])
def test_a_host_who_cannot_be_in_it_lets_them_or_calls_it_off(watches):
    for off in (False, True):
        t = make(4)
        if watches:
            host(t, "watch")
        else:
            host(t, "set_stack", person=t.host, stack=0)
        seen = lambda: t.watch_view(t.host, NOW) if watches else view(t, person(t, 0))  # noqa: E731
        does = lambda **m: (t.watch_command if watches else t.command)(t.host, m, NOW)  # noqa: E731
        propose(t)
        assert t.host not in seen()["flip"]["eligible"] and {"flip_ok", "flip_cancel"} <= set(seen()["you"]["can"])
        if off:
            does(type="flip_cancel")
            assert not t.flip
            continue
        does(type="flip_ok", out=True)
        assert t.flip["ok"] and t.host not in t.flip["answers"]
        say(t, 2, True)
        say(t, 3, False)
        assert set(t.dealt) == {1, 2}
        check_fields(t.events)


def test_approved_it_still_needs_two():
    t = make(3)
    propose(t)
    host(t, "flip_ok")
    say(t, 0, False)
    say(t, 2, False)
    assert not t.flip and not t.history and code(host, t, "flip_ok") == "no_flip"
    host(t, "flip_start", amount=5)
    assert code(host, t, "flip_ok") == "no_flip"  # nothing to approve


# --- who has less than the amount ---

@pytest.mark.parametrize("game", ["nlhe", "drawmabacc", "sohe"])
@pytest.mark.parametrize("vote", [False, True])
def test_three_different_stacks(game, vote):
    for _ in range(25):
        t = make(4, games=[game])
        for i, n in enumerate((1000, 740, 333, 500)):
            host(t, "set_stack", person=person(t, i).id, stack=n)
        send(t, person(t, 1 if vote else 0), "flip_start", amount=900)  # nobody but the first has that
        due(t)
        assert [view(t, person(t, i))["flip"]["share"] for i in range(4)] == [740, 740, 333, 500]
        for i, yes in enumerate((True, True, True, False)):
            if t.flip:
                say(t, i, yes)
        h = t.history[-1]
        assert h["kind"] == "flip" and h["pot"] == 740 * 2 + 333 and {e["seat"]: e["amount"] for e in h["log"] if e["type"] == "ante"} == {0: 740, 1: 740, 2: 333}
        assert sum(w["amount"] for w in h["wins"]) == h["pot"] and total(t) == 1000 + 740 + 333 + 500 and person(t, 3).stack == 500
        assert person(t, 0).stack >= 260 and person(t, 2).stack <= 999
        balanced(t)
        check_fields(t.events)
        for i in (1, 2):
            if not person(t, i).stack:  # and buys in again
                send(t, person(t, i), "rebuy", amount=300)
        t.tick(NOW + 60)
        balanced(t)


def test_a_rebuy_while_it_is_asked_and_cents():
    t = make(3, cents=True, stakes={"small_blind": 5, "big_blind": 10})
    host(t, "set_stack", person=person(t, 1).id, stack=125)
    host(t, "flip_start", amount=999)
    due(t)
    say(t, 1, True)
    say(t, 2, True)
    assert view(t, person(t, 1))["flip"]["share"] == 125
    host(t, "set_stack", person=person(t, 1).id, stack=600)  # it would take more now: asked again
    v = view(t, person(t, 1))["flip"]
    assert v["share"] == 600 and v["yours"] is None and code(send, t, person(t, 1), "flip_join", yes=True, amount=125) == "stale"
    say(t, 1, True)
    say(t, 0, False)
    assert t.history[-1]["pot"] == 1200
    balanced(t)


def test_once_more_the_same():
    """What the page of the host sends for "Flip again": an ordinary flip."""
    t = make(3, games=["nlhe", "plo"])
    send(t, person(t, 0), "flip_start", amount=50, game="plo")
    due(t)
    for i in range(3):
        say(t, i, True)
    assert view(t)["history"][-1]["each"] == 50
    assert code(send, t, person(t, 1), "flip_start", amount=51, game="plo") == "flip_wait"  # the very same is open to all who were in it, see test_flip_again.py
    host(t, "flip_start", amount=50, game="plo")
    due(t, t.own_until)
    assert view(t)["flip"]["game"] == "plo" and view(t)["flip"]["amount"] == 50
