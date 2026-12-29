"""Who already paid whom: who may say so, what becomes of it when ledger lines change, a restart, tables of older versions and going back to one."""
import json

import pytest

from poker.payments import MOST_PAID, MOST_PAYMENTS
from poker.table import MAX_GONE, Table, digest
from test_done import ended, say, seen
from test_evening import go, reload
from test_people import left
from test_gamelog import check_fields
from test_ledger import back
from test_table import NOW, add, code, host, make, person
from test_watch import let_in


def pay(t, i, a, b, amount=40, **over):
    a, b = (x if isinstance(x, str) else person(t, x).id for x in (a, b))
    return say(t, i, "paid", **({"payer": a, "to": b, "amount": amount, "seen": sum((x["payer"], x["to"]) == (a, b) for x in t._payments_view())} | over))


def paid(t):
    names = {r["person"]: r["name"] for r in t._ledger()}
    return [(names[x["payer"]], names[x["to"]], x["amount"]) for x in t._payments_view()]


def test_payer_receiver_host_and_cohost_at_any_time_and_no_net_moves():
    t = make(5)
    host(t, "cohost", person=person(t, 3).id)
    pay(t, 1, 1, 2, 10)  # before the first hand
    host(t, "start")
    before = [t._ledger(), {p.id: p.stack for p in t.people.values()}]
    pay(t, 2, 1, 2, 20)
    pay(t, 0, 1, 2, 30)
    pay(t, 3, 2, 1, 7)
    assert code(pay, t, 4, 1, 2) == "forbidden"
    assert paid(t) == [("P1", "P2", 10), ("P1", "P2", 20), ("P1", "P2", 30), ("P2", "P1", 7)]
    assert [x["by"] for x in seen(t, 4)["payments"]] == ["P1", "P2", "P0", "P3"] and seen(t, 4)["payments"] == seen(t)["payments"]
    assert t.log[-1]["text"] == "P3 wrote down: P2 paid P1 7"
    first, *_, last = (x["id"] for x in t.payments)
    assert code(say, t, 4, "unpaid", payment=first) == "forbidden"
    say(t, 2, "unpaid", payment=first)  # what the other wrote
    host(t, "unpaid", payment=last)
    assert t.log[-1]["text"] == "P0 took back: P2 paid P1 7" and code(host, t, "unpaid", payment=last) == "payments_changed"
    assert paid(t) == [("P1", "P2", 20), ("P1", "P2", 30)] and before == [t._ledger(), {p.id: p.stack for p in t.people.values()}]
    check_fields(t.events)


def test_the_server_checks_everything():
    t = make(3)
    for bad in ({"payer": "nobody"}, {"to": "rake"}, {"to": person(t, 1).id}, {"amount": 0}, {"amount": -5}, {"amount": 1.5}, {"amount": True}, {"amount": MOST_PAID + 1}, {"seen": None}, {"by": "P0"}):
        assert code(pay, t, 1, 1, 2, **bad) == "invalid", bad
    pay(t, 1, 1, 2)
    assert code(pay, t, 2, 1, 2, seen=0) == "payments_changed"  # both write down the same one
    for _ in range(MOST_PAYMENTS - 1):
        pay(t, 1, 1, 2)
    assert code(pay, t, 1, 2, 1) == "payments_full" and len(paid(t)) == MOST_PAYMENTS


def test_who_watches_sees_them_and_writes_none_but_a_host():
    t = make(3)
    w = let_in(t, 8)
    pay(t, 1, 1, 2)
    assert t.watch_view(w.id, NOW)["payments"] == seen(t)["payments"]
    assert code(t.watch_command, w.id, {"type": "paid", "payer": person(t, 1).id, "to": person(t, 2).id, "amount": 5, "seen": 1}, NOW) == "forbidden"
    host(t, "watch")
    assert t.host in t.watchers
    host(t, "paid", payer=person(t, 1).id, to=person(t, 2).id, amount=5, seen=1)
    assert t._payments_view()[-1]["by"] == "P0" and "paid" in t.state_for(t.host, NOW)["you"]["can"]


def test_the_rake_can_be_paid():
    t = make(3)
    t.raked = 12
    t.people[t.host].stack -= 12
    pay(t, 1, 1, "rake", 12)
    assert paid(t) == [("P1", "Rake", 12)] and t.log[-1]["text"] == "P1 wrote down: P1 paid the rake 12"
    assert code(pay, t, 1, 2, "rake") == "forbidden"
    assert reload(t, NOW)._payments_view() == t._payments_view()


def test_they_go_with_lines_that_are_joined_parted_and_come_back():
    t = make(4)
    pay(t, 1, 1, 2, 50)
    pay(t, 1, 1, 3, 60)
    a = left(t, 1, 700)
    assert paid(t) == [("P1", "P2", 50), ("P1", "P3", 60)]
    host(t, "merge", line=a, into=person(t, 2).id)
    assert paid(t) == [("P2", "P3", 60)]  # what one paid oneself is nothing
    pay(t, 2, 2, 3, 5)
    t = reload(t, NOW)
    host(t, "unmerge", line=a)
    assert paid(t) == [("P1", "P2", 50), ("P1", "P3", 60), ("P2", "P3", 5)]
    host(t, "merge", line=a, into=person(t, 2).id)
    b = left(t, 2, 900)  # and the line they are in now leaves, and comes back under another name
    assert paid(t) == [("P2", "P3", 60), ("P2", "P3", 5)] and b
    p = back(t, 2, name="Zoe")
    assert paid(t) == [("Zoe", "P3", 60), ("Zoe", "P3", 5)] and t._payments_view()[0]["payer"] == p.id


def test_lines_of_long_ago_are_the_earlier_players():
    t = make(4)
    a, b = person(t, 1).id, person(t, 2).id
    pay(t, 1, 1, 3, 50)
    pay(t, 2, 2, 3, 60)
    left(t, 1, 1000), left(t, 2, 1000)
    host(t, "merge", line=a, into=b)
    for i in range(MAX_GONE + 1):
        t._add_gone({"person": f"x{i}", "name": f"X{i}", "token": None, "bought_in": 0, "stack": 0})
    assert not t.merged and paid(t) == [("Earlier players", "P3", 50), ("Earlier players", "P3", 60)]


def test_hundredths():
    t = make(3)
    pay(t, 1, 1, 2, 25)
    host(t, "settings", cents=True, stakes={"small_blind": 10, "big_blind": 20})
    assert paid(t) == [("P1", "P2", 2500)]
    pay(t, 1, 1, 2, 1250)
    assert t.log[-1] | {"at": 0} == {"at": 0, "text": "P1 wrote down: P1 paid P2 ¤", "amounts": [1250]}


def test_when_it_is_over_and_opened_again():
    t = make(4)
    pay(t, 1, 1, 2, 50)
    host(t, "start")
    now = go(t, NOW)
    say(t, 3, "leave", now)
    host(t, "finish", now, on=True)
    t.tick(now)
    assert t.over
    pay(t, 2, 1, 2, 60)
    assert t.status_for(digest("3"), now)["done"]["payments"] == seen(t)["payments"] and len(seen(t)["payments"]) == 2
    assert "payments" not in t.status_for(digest("nobody"), now)["done"]
    host(t, "finish", now, on=False)
    assert paid(t) == [("P1", "P2", 50), ("P1", "P2", 60)]


def test_ticks_of_older_versions_carry_over_and_they_find_theirs():
    t, now = ended()
    t.raked = 5
    t.people[t.host].stack -= 5
    pay(t, 1, 1, 2, 40)
    pay(t, 2, 2, "rake", 5)
    state, hand = json.loads(json.dumps(t.dump()))
    ticks = [["P1", "P2", 40], ["P2", "the rake", 5]]
    assert state["done"]["paid"] == ticks and set(state["done"]) == {"at", "over", "next", "paid"}  # what that version knows
    del state["payments"]
    old = Table.load(state, hand, t.clock, now)
    assert paid(old) == [("P1", "P2", 40), ("P2", "Rake", 5)] and {x["by"] for x in old.payments} == {None}
    assert "paid" not in old.done and old.dump()[0]["done"]["paid"] == ticks


@pytest.mark.parametrize("over", [False, True])
def test_a_table_from_before_has_none(over):
    t = ended()[0] if over else make(3)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["payments"]
    assert Table.load(state, hand, t.clock, NOW).payments == []
