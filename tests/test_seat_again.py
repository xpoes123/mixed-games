"""A seat again without asking: tonight, the same browser, up by themselves, with what they left with. And the table that stays while its host watches. SPEC, Joining."""
import json

import pytest

from poker.table import BACK_SECONDS, KICK_WAIT, Clock, SeatRequest, Table, digest, parse
from test_server_helpers import Player, site, table, wait_for
from test_table import NOW, code, fold_out, host, make, move, person
from test_watch import let_in, say


def ledger(t):
    lines = t.state_for(t.host, NOW)["ledger"]
    assert sum(x["net"] for x in lines) == 0
    return {x["name"]: (x["bought_in"], x["stack"]) for x in lines}


def leave(t, i, how="leave", now=NOW):
    t.command(person(t, i).id, {"type": how}, now)


def sit(t, i, now=NOW, sides=()):
    t.take_seat(digest(str(i)), list(sides), now)
    return person(t, i)


def test_the_same_seat_chips_and_line():
    t = make(4)
    p, old = person(t, 2), person(t, 2).seat
    p.stack, person(t, 3).stack, p.limit = 700, 1300, 2000
    before = ledger(t)
    leave(t, 2)
    assert t.status_for(digest("2"), NOW)["seat"] and "seat" not in t.status_for(digest("nobody"), NOW)
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW)
    q = sit(t, 2)
    assert (q.stack, q.seat, q.limit) == (700, old, 2000) and ledger(t) == before and q.id not in t.credits  # an own limit is no credit line
    assert not t.requests and not t.went and "is back" in t.log[-1]["text"]


def test_with_nothing_left_the_seat_comes_without_chips():
    t = make(3)
    person(t, 1).stack, person(t, 2).stack = 0, 2000
    before = ledger(t)
    leave(t, 1)
    assert sit(t, 1).stack == 0 and ledger(t) == before


@pytest.mark.parametrize("how", ["leave", "watch"])
def test_from_watching_and_in_a_hand(how):
    t = make(4)
    host(t, "start")
    p = t._actor()
    i = next(i for i in range(4) if person(t, i) is p)
    if p.id == t.host:
        host(t, "transfer", person=person(t, (i + 1) % 4).id)
    move(t, "raise", amount=300)
    leave(t, i, how)
    if how == "watch":
        w = t.watcher(digest(str(i)))
        assert "take_seat" in t.watch_view(w.id, NOW)["you"]["can"]
    q = sit(t, i)  # while their old hand runs
    assert q.name == p.name and t.coming
    fold_out(t)
    assert not t.coming and q.stack + sum(x.stack for x in t.people.values() if x is not q) == 4000
    assert not t.watcher(digest(str(i))) and len(ledger(t)) == 4 and sum(p.stack for p in t.people.values()) == 4000


def test_who_must_ask_as_before():
    t = make(6)
    for i, change in enumerate([lambda k: host(t, "kick", person=person(t, k).id), lambda k: leave(t, k), lambda k: leave(t, k), lambda k: leave(t, k)], 1):
        change(i)
    assert code(sit, t, 1) == "forbidden" and code(sit, t, 1, NOW + KICK_WAIT + 1) == "forbidden"  # removed
    assert code(t.take_seat, digest("other"), [], NOW) == code(t.take_seat, None, [], NOW) == "forbidden"  # another browser
    assert code(sit, t, 2, NOW + BACK_SECONDS + 1) == "forbidden"  # not tonight
    t.request(digest("3"), parse(SeatRequest, {"name": "P3"}), None, NOW)
    host(t, "decline", request=list(t.requests)[-1])
    assert code(sit, t, 3, NOW + 9999) == "forbidden"  # the host has said no since
    t.gone = [{**g, "free": True} for g in t.gone]
    assert code(sit, t, 4) == "forbidden"  # to buy in anew is the host's to allow
    assert code(sit, t, 0) == "forbidden"  # has a seat


def test_a_watcher_who_is_removed_or_never_sat_has_no_seat():
    t = make(3)
    leave(t, 1, "watch")
    w, never = t.watcher(digest("1")), let_in(t, 9)
    assert code(say, t, never, "take_seat") == "forbidden" and "take_seat" not in t.watch_view(never.id, NOW)["you"]["can"]
    host(t, "kick", person=w.id)
    assert code(sit, t, 1, NOW + 9999) == "forbidden"


def taken(t, i, name):
    t.request(digest(str(i)), parse(SeatRequest, {"name": name}), None, NOW)
    host(t, "approve", request=list(t.requests)[-1])


def line(t):
    return [(x["name"], x["until"] is not None) for x in t.waitlist]


def test_at_a_full_table_they_join_the_line_without_asking():
    t = make(6)
    host(t, "credit", person=person(t, 1).id, limit=3000)
    p = person(t, 1)
    p.stack, person(t, 2).stack = 700, 1300
    leave(t, 1)
    taken(t, 20, "New")
    before = ledger(t)
    assert t.status_for(digest("1"), NOW)["seat"] == "line"
    t.take_seat(digest("1"), [], NOW)
    w = t.watcher(digest("1"))
    assert line(t) == [("P1", False)] and not t.requests and t.watch_view(w.id, NOW)["you"]["wait"]["place"] == 1
    assert "take_seat" not in t.watch_view(w.id, NOW)["you"]["can"] and code(t.take_seat, digest("1"), [], NOW) == "forbidden"
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW)
    leave(t, 3)
    t.tick(NOW)
    assert line(t) == [("P1", True)]
    say(t, t.watcher(digest("1")), "wait", do="sit")
    q = person(t, 1)
    assert (q.stack, t.credits[q.id]) == (700, 3000) and {**ledger(t), "P3": None} == {**before, "P3": None} and not t.waitlist and digest("1") not in t.went


def test_off_the_line_they_may_come_back_and_with_nothing_they_get_nothing():
    t = make(6)
    person(t, 1).stack, person(t, 2).stack = 0, 2000
    leave(t, 1)
    taken(t, 20, "New")
    t.take_seat(digest("1"), [], NOW)
    say(t, t.watcher(digest("1")), "wait", do="off")
    assert not t.waitlist and t.status_for(digest("1"), NOW)["seat"] == "line"
    t.take_seat(digest("1"), [], NOW)
    leave(t, 3)
    t.tick(NOW)
    say(t, t.watcher(digest("1")), "wait", do="sit")
    assert person(t, 1).stack == 0 and ledger(t)["P1"] == (1000, 0)


def test_a_seat_that_is_kept_goes_to_the_line_first():
    t = make(6)
    taken(t, 20, "First")
    leave(t, 1)
    t.tick(NOW)
    assert line(t) == [("First", True)] and t.status_for(digest("1"), NOW)["seat"] == "line"
    t.take_seat(digest("1"), [], NOW)
    t.tick(NOW)
    assert line(t) == [("First", True), ("P1", False)] and len(t.people) == 5
    say(t, t.watcher(digest("1")), "wait", do="off")
    say(t, t.watcher(digest("20")), "wait", do="pass")  # they do not want this one
    assert t.status_for(digest("1"), NOW)["seat"] == "free" and sit(t, 1).stack == 1000


def test_the_line_waits_until_their_own_old_hand_is_over():
    t = make(6)
    host(t, "start")
    p = t._actor()
    i = next(i for i in range(6) if person(t, i) is p)
    if p.id == t.host:
        host(t, "transfer", person=person(t, (i + 1) % 6).id)
    move(t, "raise", amount=300)
    leave(t, i)
    assert t.status_for(digest(str(i)), NOW)["seat"] == "line"
    t.take_seat(digest(str(i)), [], NOW)
    t.tick(NOW)
    assert line(t) == [(p.name, False)]
    fold_out(t)
    t.tick(NOW + 60)
    assert line(t) == [(p.name, True)] or t.hand
    assert sum(x["net"] for x in t.state_for(t.host, NOW)["ledger"]) == 0


def test_a_host_without_a_seat_stands_in_line_but_may_go_first():
    t = make(6)
    leave(t, 0, "watch")
    taken(t, 20, "New")
    taken(t, 21, "First")
    say(t, t.watchers[t.host], "take_seat")
    assert line(t) == [("First", False), ("P0", False)]
    say(t, t.watchers[t.host], "wait_first", request=t.waitlist[-1]["id"])
    leave(t, 3)
    t.tick(NOW)
    assert line(t) == [("P0", True), ("First", False)]
    boss = t.host
    say(t, t.watchers[boss], "wait", do="sit")
    assert person(t, 0).id == t.host != boss and t.people[t.host].stack == 1000


def test_a_taken_name_and_a_full_line():
    t = make(6)
    leave(t, 1)
    taken(t, 20, "P1")
    leave(t, 2)
    assert code(sit, t, 1) == "name_taken" and digest("1") in t.went and not t.requests
    taken(t, 21, "Seven")
    for i in range(30, 40):
        taken(t, i, f"W{i}")
    leave(t, 3)
    assert code(sit, t, 3) == "line_full" and digest("3") in t.went and not t.requests


def test_cents_count_for_the_credit_line_too():
    t = make(6)
    host(t, "credit", person=person(t, 1).id, limit=3000)
    leave(t, 1)
    host(t, "settings", cents=True)
    assert sit(t, 1).stack == 100_000 and t.credits[person(t, 1).id] == 300_000


# --- the table stays while its host watches ---

def test_nobody_has_a_seat_and_the_host_watches():
    t = make(3)
    host(t, "start")
    leave(t, 0, "watch")
    for i in (1, 2):
        leave(t, i)
    assert not t.closed and not t.hand
    t.tick(NOW + 1000)
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW)
    for x in (t.host, None):
        t.state_for(x, NOW) if x else t.status_for(None, NOW)
    t.set_online(t.host, False, NOW)
    assert not t.closed  # a reload
    t.set_online(t.host, True, NOW)
    assert sit(t, 1).stack == 1000 - (person(t, 1).bought_in - person(t, 1).stack) and sum(x["net"] for x in t.state_for(t.host, NOW)["ledger"]) == 0
    leave(t, 1)
    t.watch_command(t.host, {"type": "leave"}, NOW)
    assert t.closed and t.events[-1]["event"] == "close"


def test_the_last_one_may_watch_as_host_only():
    t = make(2)
    leave(t, 1)
    leave(t, 0, "watch")
    assert not t.closed and t.host in t.watchers
    t = make(2)
    t.command(t.host, {"type": "leave"}, NOW)
    leave(t, 1)
    assert t.closed  # nobody is there


def test_over_the_wire(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b, c = table(s, 3)
        code_ = a.code
        assert b.post("leave") and wait_for(lambda: b.closed) == 4001
        assert b.status().json()["seat"] == "free"
        stranger = Player(s, "Eve")
        assert stranger.http("POST", f"/api/t/{code_}/seat", {}).status_code == 403
        assert b.http("POST", f"/api/t/{code_}/seat", {}).json()["status"] == "member"
        b.open()
        assert next(p for p in a.state["people"] if p["name"] == b.name)["stack"] == 1000 and not a.state["requests"]
        c.send("watch")
        c.wait(lambda st: st["you"].get("watching") and "take_seat" in st["you"]["can"])
        c.do("take_seat")
        c.wait(lambda st: not st["you"].get("watching"))


def test_into_the_line_over_the_wire(tmp_path):
    with site(tmp_path / "p.db") as s:
        people = table(s, 6)
        a, b = people[:2]
        b.post("leave")
        assert wait_for(lambda: b.closed) == 4001
        new = Player(s, "Eve")
        from test_server_helpers import join
        join(a, new)
        assert b.status().json()["seat"] == "line"
        assert b.http("POST", f"/api/t/{a.code}/seat", {}).json()["status"] == "watching"
        b.open()
        assert b.wait(lambda st: st["you"].get("wait"))["you"]["wait"]["place"] == 1 and not a.state["requests"]
