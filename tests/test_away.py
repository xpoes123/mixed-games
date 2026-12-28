"""Who lets the clock run out is probably gone: the table waits for them once, not again and again."""
import pytest

from poker import table as mod
from test_choice import choose, chooser
from test_flip_roll import due, reload, send, view
from test_gamelog import check_fields
from test_table import NOW, code, fold_out, host, make, move, person


def tanked(**over):
    """Three players see a flop. The first to act lets the time run out and is checked; back to them on the turn."""
    t = make(3, act_seconds=20, bank_seconds=10, **over)
    host(t, "start")
    for _ in range(3):
        move(t, "check" if t.hand.legal()["check"] else "call")
    p, end = t._actor(), t._turn_ends()
    due(t, end - .1)
    assert t._actor() is p
    due(t, end)
    assert p.timed_out and p.sitting_out and t._in_hand(p)
    return t, p, end


def to_them(t, p, now):
    """The others check until it is their turn again."""
    while t._actor() is not p:
        move(t, "check", now)


def row(t, p, now=NOW):
    return next(x for x in view(t, now=now)["people"] if x["id"] == p.id)


def test_later_turns_are_short():
    t, p, now = tanked()
    assert row(t, p)["away"] and t._turn_ends() == now + 30, "the next player has all their time"
    to_them(t, p, now)
    assert view(t)["timer"] == {"seat": p.seat, "deadline": mod._ms(now + 5), "bank_deadline": mod._ms(now + 5)}
    due(t, now + 5)
    assert t._actor() is not p
    to_them(t, p, now + 5)
    due(t, now + 10)
    assert p.sitting_out and p.dropped is False
    fold_out(t, now + 10)
    due(t, now + 30)
    assert t.hand and not t._in_hand(p) and t.quiet == []
    check_fields(t.events)


def test_acting_in_the_short_time_brings_them_back():
    t, p, now = tanked()
    to_them(t, p, now)
    move(t, "check", now + 4)
    assert not p.sitting_out and not p.timed_out and not row(t, p)["away"] and t.quiet == []
    to_them(t, p, now + 4)
    assert t._turn_ends() == now + 24
    fold_out(t, now + 4)
    due(t, now + 30)
    assert t._in_hand(p)


def test_saying_so_brings_them_back_and_gives_the_time():
    t, p, now = tanked()
    to_them(t, p, now)
    send(t, p, "sit_in", now + 4)
    assert not p.sitting_out and view(t)["timer"]["deadline"] == mod._ms(now + 24)


@pytest.mark.parametrize("who", ["they", "the host"])
def test_a_wish_to_sit_out_outlives_acting(who):
    t, p, now = tanked()
    if p.id == t.host:
        host(t, "transfer", person=next(q.id for q in t.people.values() if q is not p))
    if who == "they":
        send(t, p, "sit_out", now)
    else:
        host(t, "put_out", person=p.id)
        assert not row(t, p)["away"] and view(t, p)["you"]["put_out"]
    to_them(t, p, now)
    assert t._turn_ends() == now + (20 if who == "they" else 5), "the host's word does not make them any faster"
    move(t, "check", now)
    assert p.sitting_out
    to_them(t, p, now)
    assert t._turn_ends() == now + 20


def test_who_wanted_out_and_then_goes_is_not_waited_for_again():
    t = make(3, act_seconds=20, bank_seconds=0)
    host(t, "start")
    for _ in range(3):
        move(t, "check" if t.hand.legal()["check"] else "call")
    p = t._actor()
    send(t, p, "sit_out")
    due(t, NOW + 20)
    to_them(t, p, NOW + 20)
    assert t._turn_ends() == NOW + 25 and not row(t, p)["away"]


def test_a_lost_connection_that_returns_brings_them_back():
    t = make(3, act_seconds=20, bank_seconds=0)
    host(t, "start")
    for _ in range(3):
        move(t, "check" if t.hand.legal()["check"] else "call")
    p = t._actor()
    t.set_online(p.id, False, NOW)
    due(t, NOW + 20)
    to_them(t, p, NOW + 20)
    assert p.dropped and t._turn_ends() == NOW + 25
    t.set_online(p.id, True, NOW + 22)
    assert not p.sitting_out and t._turn_ends() == NOW + 42
    # but one who was connected and let it run out is not back because a phone found its network again
    due(t, NOW + 42)
    t.set_online(p.id, False, NOW + 42)
    t.set_online(p.id, True, NOW + 43)
    to_them(t, p, NOW + 43)
    assert p.sitting_out and t._turn_ends() == NOW + 48


def test_restart_in_the_middle():
    t, p, now = tanked()
    t = reload(t, now)
    p = t.people[p.id]
    to_them(t, p, now)
    assert row(t, p)["away"] and t._turn_ends() == now + 5
    t = reload(t, now + 3)
    p = t.people[p.id]
    assert t._turn_ends() == now + 3 + mod.RESTART_GRACE
    move(t, "check", now + 3)
    assert not p.sitting_out


def test_the_hold_before_an_update_goes_on_with_short_turns():
    t, p, now = tanked()
    t.hold(True, now)
    to_them(t, p, now)
    due(t, now + 5)
    assert t._actor() is not p
    fold_out(t, now + 5)
    due(t, now + 60)
    assert not t.hand and not t.busy(now + 60)
    send(t, p, "sit_in", now + 60)
    t.hold(False, now + 60)
    due(t, now + 63)
    assert t._in_hand(p)


def test_without_a_limit_nothing_gets_shorter():
    t = make(3, act_seconds=None)
    host(t, "start")
    for _ in range(3):
        move(t, "check" if t.hand.legal()["check"] else "call")
    p = t._actor()
    t.set_online(p.id, False, NOW)
    due(t, NOW + 30)
    assert p.timed_out
    to_them(t, p, NOW + 30)
    assert t._turn_ends() == NOW + 60
    send(t, p, "sit_in", NOW + 31)
    t.set_online(p.id, True, NOW + 31)
    assert t._turn_ends() is None


# --- dealer's choice ---

def misses(t, now, times):
    """Lets the time to choose run out for P1 this often. In between everybody folds to them, so they never have to act."""
    p, n = person(t, 1), 0
    while True:
        assert chooser(t)
        if chooser(t) is p:
            n += 1
            now = t.choosing["deadline"]
            due(t, now)
            if n == times:
                return p, now
        else:
            choose(t, "nlhe", now)
        now = max(now, t.next_at or now)
        due(t, now)
        while t.hand:
            if t._actor() is p:
                return p, now
            move(t, "fold", now)


def table(**over):
    t = make(2, games=["nlhe", "plo"], choice="hand", **over)
    host(t, "start")
    if chooser(t) is person(t, 1):
        choose(t, "nlhe")
        due(t, max(NOW, t.next_at or NOW))
        fold_out(t)
    return t


def test_two_choices_missed_put_them_away_but_not_out_of_the_hand():
    t = table()
    p = person(t, 1)
    t.missed = {p.id: 1}
    t = reload(t)
    p, now = misses(t, NOW, 1)
    now = max(now, t.next_at or now)
    due(t, now)
    assert t._in_hand(p) and p.timed_out and row(t, p)["away"] and "did not choose twice" in str(t.log[-3:])
    while t._actor() is not p:
        move(t, "call", now)
    assert t._turn_ends() == now + 90, "slow is not gone: all the time for this hand"
    move(t, "call" if t.hand.legal()["call"] else "check", now)
    assert not p.sitting_out and t.missed == {}
    check_fields(t.events)


def test_one_miss_or_anything_done_in_between_is_only_slow():
    t = table()
    p, now = misses(t, NOW, 1)
    assert t.missed == {p.id: 1} and not p.sitting_out
    send(t, p, "chat", now, text="sorry")
    assert t.missed == {}


def test_without_a_limit_nobody_is_put_away_for_not_choosing():
    t = table(act_seconds=None)
    p = person(t, 1)
    t.missed = {p.id: 1}
    p, now = misses(t, NOW, 1)
    due(t, max(now, t.next_at or now))
    assert t._in_hand(p) and not p.sitting_out


def test_only_the_clock_reads_away():
    t = make(3)
    a, b = person(t, 1), person(t, 2)
    send(t, a, "sit_out")
    host(t, "put_out", person=b.id)
    assert [(x["sitting_out"], x["away"]) for x in view(t)["people"]] == [(False, False), (True, False), (True, False)]
    assert view(t, a)["you"]["put_out"] is None and view(t, b)["you"]["put_out"] == "P0"
    assert code(host, t, "put_in", person=a.id) == "own_choice"
