"""The host adds chips to somebody's stack: exactly that many, on top of what they have when the hand is over."""
import random

import pytest

from poker import table as mod
from test_ledger import balanced, line, money, reload, say, view
from test_table import NOW, code, fold_out, host, make, move, person


def waits(t):
    return view(t)["chips_next"]


def add(t, p, amount, now=NOW, **more):
    return host(t, "add_stack", now, person=p.id, amount=amount, **more)


def test_at_once_between_hands():
    t = make(2)
    p = person(t, 1)
    add(t, p, 1000)
    assert money(t, p) == (2000, 2000, 0) and waits(t) == []
    balanced(t)


def test_in_a_hand_it_is_on_top_of_what_they_have_when_it_is_over():
    """Typed as a total it was 55 off: the pot of the hand that ran came on top."""
    t = make(2)
    host(t, "start")
    loser, winner = t._actor(), next(p for p in t.people.values() if p is not t._actor())
    for p in (loser, winner):
        add(t, p, 1000)
    assert money(t, loser) == (1000, 1000, 0) and {x["person"]: (x["add"], x["set"]) for x in waits(t)} == {loser.id: (1000, None), winner.id: (1000, None)}
    fold_out(t)
    assert money(t, loser) == (2000, 1995, -5) and money(t, winner) == (2000, 2005, 5) and waits(t) == []
    balanced(t)


def test_twice_adds_up_and_null_takes_it_back():
    t = make(2)
    host(t, "start")
    p = t._actor()
    add(t, p, 300)
    add(t, p, 200)
    assert waits(t) == [{"person": p.id, "add": 500, "set": None}]
    add(t, p, None)
    assert waits(t) == []
    fold_out(t)
    assert money(t, p) == (1000, 995, -5)


def test_with_a_new_total():
    """The later word counts: a total takes the place of what was to be added, and what is added after it comes on top. A rebuy comes last."""
    t = make(2)
    host(t, "start")
    p = t._actor()
    add(t, p, 300)
    host(t, "set_stack", person=p.id, stack=2000)
    assert waits(t) == [{"person": p.id, "add": 0, "set": 2000}]
    add(t, p, 100)
    say(t, p, "rebuy", amount=40)
    if p.id != t.host:
        host(t, "rebuy_answer", person=p.id, ok=True)
    fold_out(t)
    assert money(t, p) == (2145, 2140, -5)
    balanced(t)
    host(t, "set_stack", person=p.id, stack=0)
    assert money(t, p)[1:] == (0, -5)


def test_a_restart_in_the_middle_and_an_old_table():
    t = make(2)
    host(t, "start")
    p = t._actor()
    add(t, p, 1000)
    u = reload(t)
    assert waits(u) == [{"person": p.id, "add": 1000, "set": None}]
    fold_out(u)
    assert money(u, p) == (2000, 1995, -5)
    balanced(u)
    old = reload(t, forget=("adding",))  # stored before there was this
    assert waits(old) == []
    fold_out(old)
    assert money(old, p) == (1000, 995, -5)


@pytest.mark.parametrize("amount", [0, -5, 10_000_001, 1.5, "100"])
def test_no_such_amount(amount):
    t = make(2)
    assert code(lambda: add(t, person(t, 1), amount)) == "invalid"


def test_the_most_chips():
    t = make(2)
    p = person(t, 1)
    assert code(lambda: add(t, p, 10_000_000)) == "too_many_chips"
    host(t, "start")
    p = t._actor()
    add(t, p, 9_998_000)
    assert code(lambda: add(t, p, 1001)) == "too_many_chips"
    say(t, p, "rebuy_cancel") if p.rebuy else None
    assert code(lambda: say(t, p, "rebuy", amount=1001)) == "too_many_chips", "what waits counts for a rebuy too"


def test_the_players_own_limit_holds_for_the_host_too():
    t = make(3)
    p = person(t, 1)
    say(t, p, "bankroll", limit=1500)
    assert code(lambda: add(t, p, 501)) == "own_limit"
    host(t, "start")
    add(t, p, 300)
    assert code(lambda: add(t, p, 201)) == "own_limit"
    assert code(lambda: say(t, p, "rebuy", amount=201)) == "own_limit"
    assert code(lambda: say(t, p, "bankroll", limit=1200)) == "limit_in_play", "not below what is on its way"
    fold_out(t)
    assert money(t, p)[0] == 1300
    balanced(t)


def test_only_the_host_and_only_somebody_here():
    t = make(3)
    p, q = person(t, 1), person(t, 2)
    host(t, "cohost", person=q.id)
    for who in (p, q):
        assert code(lambda who=who: say(t, who, "add_stack", person=p.id, amount=5)) == "forbidden"
        assert "chips_next" not in view(t, who) and "add_stack" not in view(t, who)["you"]["can"]
    assert "chips_next" not in t.public_view(NOW)
    say(t, p, "leave")
    assert code(lambda: add(t, p, 5)) == "no_person"


def test_nobody_else_is_told_before_it_is_there():
    t = make(3)
    host(t, "start")
    p = person(t, 1)
    before = view(t, p)
    add(t, p, 777)
    after = view(t, p)
    assert {k for k in after if after[k] != before[k]} <= {"version"}
    fold_out(t)
    assert any(777 in (e.get("amounts") or [e.get("amount")]) or "777" in str(e) for e in view(t, p)["log"])


def test_who_leaves_does_not_get_them():
    t = make(3)
    host(t, "start")
    p = t._actor()
    add(t, p, 1000)
    say(t, p, "leave")
    assert waits(t) == []
    fold_out(t)
    assert line(t, p)["bought_in"] == 1000
    balanced(t)


@pytest.mark.parametrize("seed", range(6))
def test_whatever_is_played_the_ledger_shows_what_was_added(seed):
    """Adding never shows as won or lost: `bought_in` is the first stack and every amount since."""
    rng = random.Random(seed)
    t, now = make(4, games=["nlhe", "plo"], rake=5), NOW
    people = [person(t, i) for i in range(4)]
    brought = {p.id: 1000 for p in people}
    host(t, "start")
    for _ in range(400):
        now += 3
        if rng.random() < .15:
            p, n = rng.choice(people), rng.randint(1, 900)
            add(t, p, n, now)
            brought[p.id] += n
        if rng.random() < .1:
            t = reload(t, now)
            people = [t.people[p.id] for p in people]
        if t.hand and not t.hand.waiting:
            legal = t.hand.legal()
            what = "check" if legal["check"] else rng.choice(["call", "call", "fold"])
            if legal["raise"] and rng.random() < .3:
                move(t, legal["raise"]["kind"], now, amount=rng.choice([legal["raise"]["min"], legal["raise"]["max"]]))
            else:
                move(t, what, now)
        else:
            t.tick(now)
        coming = {x["person"]: x["add"] for x in waits(t)}
        for p in people:
            assert line(t, p)["bought_in"] + coming.get(p.id, 0) == brought[p.id]
        balanced(t) if t.raked == 0 else None
        assert t.off_balance() + t.raked == 0
    assert t.hand_number > 5 and mod.MAX_CHIPS
