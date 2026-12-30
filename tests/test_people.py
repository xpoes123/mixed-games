"""The host sits people out, and lines of one person in the ledger become one."""
import json
import sys
import time
from pathlib import Path

import pytest

from poker.store import Store
from poker.table import Clock, SeatRequest, Table, close_name, digest, parse
from test_ledger import back, balanced, line, money, reload, say, view
from test_server_helpers import site
from test_table import NOW, add, code, fold_out, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import replay  # noqa: E402


def agreed(t):
    """The nets sum to zero, and the game log tells the same ledger."""
    balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()


def left(t, i, stack):
    """Player i leaves with this many chips; the host won or lost the rest."""
    p, h = person(t, i), t.people[t.host]
    moves = [{"from": p.id, "to": h.id, "amount": p.stack - stack}]
    if stack > p.stack:
        moves = [{"from": h.id, "to": p.id, "amount": stack - p.stack}]
    t._record(NOW, "side", moves=moves)
    h.stack, p.stack = h.stack + p.stack - stack, stack
    say(t, p, "leave")
    return p.id


# --- sitting somebody out ---

def test_put_out_on_your_turn_counts_from_the_next_hand():
    t = make(3)
    host(t, "start")
    while (p := t._actor()).id == t.host:
        move(t, "call")
    before = view(t, p)
    host(t, "put_out", person=p.id)
    now = view(t, p)
    assert t._actor() is p and now["legal"] == before["legal"] and now["timer"] == before["timer"]
    assert now["you"]["sitting_out"] and now["you"]["put_out"] == "P0" and view(t)["you"]["put_out"] is None
    assert view(t)["log"][-1]["text"] == f"P0 sat {p.name} out"
    move(t, "call")  # they still play this one
    fold_out(t)
    t.tick(NOW + 60)
    assert t.hand and not t._in_hand(p)
    t = reload(t)
    p = t.people[p.id]
    assert view(t, p)["you"]["put_out"] == "P0"
    say(t, p, "sit_in")  # their own button
    assert not p.sitting_out and view(t, p)["you"]["put_out"] is None
    fold_out(t)
    t.tick(NOW + 120)
    assert t._in_hand(p)
    e = [x for x in t.events if x["event"] == "put_out"]
    assert [(x["person"], x["by"]) for x in e] == [(p.id, t.host)]


def test_host_deals_back_in_but_not_against_their_own_choice():
    t = make(3)
    p = person(t, 1)
    host(t, "put_out", person=p.id)
    host(t, "put_in", person=p.id)
    assert not p.sitting_out and t.put_out == {}
    say(t, p, "sit_out")
    host(t, "put_out", person=p.id)  # does not make it the host's
    assert view(t, p)["you"]["put_out"] is None and code(host, t, "put_in", person=p.id) == "own_choice" and p.sitting_out
    say(t, p, "sit_in")
    host(t, "put_out", person=p.id)
    say(t, p, "sit_out")  # now they want it too
    assert code(host, t, "put_in", person=p.id) == "own_choice"
    p.timed_out = True
    host(t, "put_in", person=p.id)
    assert not p.sitting_out and code(host, t, "put_out", person=t.host) == "invalid"


def test_put_out_stays_when_a_lost_connection_is_back():
    """After running out of time while away one is dealt in again by coming back. Not after the host said no."""
    t = make(3, Clock(turn=30, bank=0))
    host(t, "start")
    if t._actor().id == t.host:
        move(t, "call")
    p = t._actor()
    t.set_online(p.id, False, NOW)
    t.tick(NOW + 31)
    assert p.dropped
    host(t, "put_out", person=p.id)
    t.set_online(p.id, True, NOW + 40)
    assert p.sitting_out and view(t, p)["you"]["put_out"] == "P0"


def test_a_stand_in_may_sit_people_out_and_a_cohost_not():
    t = make(3)
    a, b = person(t, 1), person(t, 2)
    assert code(say, t, a, "put_out", person=b.id) == "forbidden"
    host(t, "cohost", person=a.id)
    assert code(say, t, a, "put_out", person=b.id) == "forbidden"
    host(t, "cohost", person=None)
    t.set_online(t.host, False, NOW)
    say(t, a, "put_out", NOW + 301, person=t.host)
    assert t.people[t.host].sitting_out and t.put_out == {t.host: "P1"}
    assert code(say, t, a, "merge", NOW + 301, line=a.id, into=b.id) == "forbidden"


def test_leaving_forgets_who_sat_them_out():
    t = make(3)
    host(t, "put_out", person=person(t, 1).id)
    say(t, person(t, 1), "leave")
    assert t.put_out == {}


# --- the same browser ---

@pytest.mark.parametrize("cents", [False, True])
def test_back_with_more_and_with_fewer(cents):
    k = 100 if cents else 1
    t = make(3, cents=cents, stack=1000 * k)
    p = person(t, 1)
    host(t, "set_stack", person=p.id, stack=2500)
    left(t, 1, 2726)
    p = back(t, 1, "Other", 3000) if not cents else None
    if cents:
        t.request(digest("1"), parse(SeatRequest, {"name": "Other", "stack": 3000, "cents": True}), None, NOW)
        host(t, "buy_in", request=list(t.requests)[-1], free=True)
        host(t, "approve", request=list(t.requests)[-1])
        p = person(t, 1)
    assert money(t, p) == (2774, 3000, 226)  # only what is above the old chips is new
    say(t, p, "leave")
    host(t, "buy_in", line=p.id, free=True)
    t.request(digest("1"), parse(SeatRequest, {"name": "Third", "stack": 1000, "cents": cents}), None, NOW)
    host(t, "approve", request=list(t.requests)[-1])
    assert money(t, person(t, 1)) == (774, 1000, 226) and len(view(t)["ledger"]) == 3
    agreed(t)


def test_two_old_lines_of_one_browser_both_go_on():
    """Tables from the version before kept a line for every name."""
    t = make(4)
    left(t, 1, 700)
    left(t, 2, 1500)
    t.gone = [{**g, "token": digest("9")} for g in t.gone]
    p = back(t, 9, "Zed", 1000)
    assert money(t, p) == (800, 1000, 200) and len(view(t)["ledger"]) == 3
    agreed(t)


def test_lines_without_a_token_only_go_by_hand():
    t = make(3)
    a = left(t, 1, 1300)
    t.gone = [{k: v for k, v in g.items() if k not in ("token", "bank")} for g in t.gone]
    t = reload(t, forget=("merged", "browsers", "put_out"))
    p = back(t, 1, "P1", 1000)
    assert money(t, p) == (1000, 1000, 0)
    host(t, "merge", line=a, into=p.id)
    assert money(t, p) == (700, 1000, 300)
    agreed(t)


def test_back_under_another_name_before_the_hand_is_over():
    t = make(3)
    host(t, "start")
    p = t._actor()
    i = next(i for i in range(3) if person(t, i) is p)
    if p.id == t.host:  # who would stay host without a seat
        host(t, "transfer", person=person(t, (i + 1) % 3).id)
    move(t, "raise", amount=300)
    say(t, p, "leave")
    q = back(t, i, "Quick", 1000)
    assert len(view(t)["ledger"]) == 4
    fold_out(t)
    assert money(t, q) == (1000, 1015, 15) and len(view(t)["ledger"]) == 3
    agreed(t)


def test_kicked_and_back():
    t = make(3)
    host(t, "kick", person=person(t, 1).id)
    p = back(t, 1, "Better", 1200, now=NOW + 301)
    assert money(t, p) == (1200, 1200, 0) and len(view(t)["ledger"]) == 3


def test_the_browser_a_seat_moved_away_from_still_counts():
    t = make(3)
    p = person(t, 1)
    t.move_here(say(t, p, "move")["secret"], digest("laptop"), NOW)
    say(t, p, "leave")
    t = reload(t)
    q = back(t, 1, "Again", 1000)
    assert len(view(t)["ledger"]) == 3 and money(t, q) == (1000, 1000, 0)
    agreed(t)


def test_a_browser_two_people_at_the_table_used_belongs_to_the_last():
    t = make(3)
    p = person(t, 1)
    t.move_here(say(t, p, "move")["secret"], digest("laptop"), NOW)
    q = back(t, 1, "Friend", 1000)  # the phone is lent to somebody else while they play on
    say(t, p, "leave")
    say(t, q, "leave")
    r = back(t, 1, "Friend", 1000)
    assert sorted(x["name"] for x in view(t)["ledger"]) == ["Friend", "P0", "P1", "P2"] and not line(t, r)["left"]


def test_a_joined_line_does_not_take_a_browser_from_who_sits_at_it():
    """One browser left as P1, then took over the seat of P2. Joining P1 with P3 must not tie P2 to P3."""
    t = make(4)
    a, b, c = left(t, 1, 900), person(t, 2), person(t, 3)
    t.move_here(say(t, b, "move")["secret"], digest("1"), NOW)
    host(t, "merge", line=a, into=c.id)
    say(t, c, "leave")
    say(t, b, "leave")
    back(t, 1, "P2")
    assert sorted((x["name"], x["net"]) for x in view(t)["ledger"]) == [("P0", 100), ("P2", 0), ("P3", -100)]
    agreed(t)


def test_total_bankroll_counts_the_old_buy_in():
    t = make(3)
    left(t, 1, 0)
    t.request(digest("1"), parse(SeatRequest, {"name": "Zed", "stack": 1000, "limit": 2500, "ask": True}), None, NOW)
    host(t, "approve", request=list(t.requests)[-1])
    p = person(t, 1)
    assert money(t, p) == (2000, 1000, -1000)
    assert code(say, t, p, "rebuy", amount=600) == "own_limit"
    say(t, p, "rebuy", amount=500)
    assert money(t, p) == (2500, 1500, -1000)


# --- another device: only the host can say so ---

def test_host_joins_a_line_with_a_seated_player_and_takes_it_apart():
    t = make(3)
    a = left(t, 1, 1090)
    p = back(t, 7, "P1s", 1200)
    assert money(t, p) == (1200, 1200, 0)
    host(t, "start")  # also in a hand
    host(t, "merge", line=a, into=p.id)
    assert money(t, p) == (1110, 1200, 90) and p.stack == 1200 and len(view(t)["ledger"]) == 3
    assert view(t)["merged"] == [{"line": a, "name": "P1", "bought_in": 1000, "stack": 1090, "into": p.id}]
    assert "merged" not in view(t, p) and view(t)["log"][-1]["text"] == "P0 joined two ledger lines: P1 and P1s"
    agreed(t)
    t = reload(t)
    fold_out(t)
    net = money(t, t.people[p.id])[2]
    host(t, "unmerge", line=a)
    assert money(t, t.people[p.id])[2] == net - 90 and view(t)["ledger"][-1] == {"person": a, "name": "P1", "bought_in": 1000, "stack": 1090, "net": 90, "left": True}
    assert view(t)["merged"] == [] and code(host, t, "unmerge", line=a) == "no_line"
    agreed(t)


def test_two_lines_that_left_are_added_up():
    t = make(4)
    a, b = left(t, 1, 700), left(t, 2, 1500)
    host(t, "merge", line=a, into=b)
    assert view(t)["ledger"][-1] == {"person": b, "name": "P2", "bought_in": 2000, "stack": 2200, "net": 200, "left": True}
    agreed(t)
    host(t, "unmerge", line=a)
    assert {(x["bought_in"], x["stack"]) for x in view(t)["ledger"] if x["left"]} == {(1000, 700), (1000, 1500)}
    agreed(t)


def test_taking_apart_after_they_came_back_and_left():
    t = make(4)
    a, b = left(t, 1, 700), left(t, 2, 1500)
    host(t, "merge", line=a, into=b)
    p = back(t, 1, "Zed", 1000)  # the browser of the line put into the other one
    assert money(t, p) == (800, 1000, 200) and view(t)["merged"][0]["into"] == p.id
    say(t, p, "leave")
    host(t, "unmerge", line=a)
    assert sorted(x["net"] for x in view(t)["ledger"] if x["left"]) == [-300, 500]
    agreed(t)


def test_a_line_inside_a_line_comes_out_last():
    t = make(4)
    a, b = left(t, 1, 700), left(t, 2, 1500)
    p = person(t, 3)
    host(t, "merge", line=a, into=b)
    host(t, "merge", line=b, into=p.id)
    assert money(t, p)[2] == 200 and [x["line"] for x in view(t)["merged"]] == [b]
    assert code(host, t, "unmerge", line=a) == "no_line"
    host(t, "unmerge", line=b)
    host(t, "unmerge", line=a)
    assert money(t, p) == (1000, 1000, 0) and sorted(x["net"] for x in view(t)["ledger"] if x["left"]) == [-300, 500]
    agreed(t)


def taken_apart(t):
    """The browser of P1 has two lines that left, and the last one only because the host once put a line of theirs into it."""
    a, x, y = left(t, 1, 700), left(t, 2, 1500), person(t, 3)
    host(t, "merge", line=a, into=x)
    host(t, "merge", line=x, into=y.id)
    back(t, 1, "Again", 1000)
    left(t, 1, 900)
    host(t, "unmerge", line=x)
    assert sorted(z["net"] for z in view(t)["ledger"]) == [-100, -100, 0, 200]


def test_back_after_the_host_took_lines_apart():
    t = make(4)
    taken_apart(t)
    p = back(t, 1, "P1", 1000)
    assert money(t, p) == (900, 1000, 100) and len(view(t)["ledger"]) == 3  # -300 and +500 of the two together, and -100
    agreed(t)


def test_back_in_a_browser_the_seat_was_moved_away_from():
    """The same without the host: the last line knows the browser only from a move."""
    t = make(4)
    left(t, 1, 700)
    p = person(t, 2)
    t.browsers = {p.id: [digest("1")]}
    left(t, 2, 1500)
    p = back(t, 1, "P1", 1000)
    assert money(t, p) == (800, 1000, 200) and len(view(t)["ledger"]) == 3
    agreed(t)


def first_version(self, p, now):
    """Table._resume_line as it was in the release of Dec 28 2026."""
    old = None
    while lines := self._lines_of(p.token):
        old = lines[-1]
        if len(lines) == 1:
            break
        self._join_lines(lines[0], old["person"], now, by=None)
        self._follow(lines[0]["person"], old["person"])
    if old:
        self.gone = [g for g in self.gone if g is not old]
        p.bought_in += old["bought_in"] - old["stack"]
        self._take_place(old["person"], p.id)
        self._follow(old["person"], p.id)
    self._own_token(p)
    return old and old["person"]


@pytest.mark.parametrize("then", ["seated", "left", "back", "put into another"])
def test_a_ledger_that_counted_a_line_twice_comes_right(monkeypatch, then):
    t = make(4)
    taken_apart(t)
    with monkeypatch.context() as m:
        m.setattr(Table, "_resume_line", first_version)
        p = back(t, 1, "P1", 1000)
    assert money(t, p)[2] == 200 and sum(x["net"] for x in view(t)["ledger"]) == 200 and len(view(t)["ledger"]) == 4  # what was wrong
    if then != "seated":
        left(t, 1, 1100)
    if then == "back":
        back(t, 1, "P1", 500)
    if then == "put into another":
        host(t, "merge", line=p.id, into=person(t, 3).id)
    t = reload(t)
    wrong = replay(t.events)[1]
    assert len(wrong) == 1 and "counted twice" in wrong[0]
    assert t.mend(t.events, NOW) and not t.mend(t.events, NOW)
    v = view(t)["ledger"]
    want = 100 if then == "seated" else 200
    assert sorted(x["net"] for x in v) == sorted([want, -want] + [0] * (len(v) - 2)) and len(v) == (2 if then == "put into another" else 3)
    balanced(t)
    assert replay(t.events) == (v, wrong)  # the log tells what was wrong once, and is right from here
    t = reload(t)
    host(t, "start")
    fold_out(t)
    assert replay(t.events) == (view(t)["ledger"], wrong)


def test_a_right_ledger_is_never_touched():
    t = make(4)
    taken_apart(t)
    back(t, 1, "P1", 1000)
    before = t.dump()
    assert not t.off_balance() and not t.mend(t.events, NOW) and t.dump() == before
    t.people[t.host].bought_in += 5  # wrong in a way nobody knows
    assert not t.mend(t.events, NOW)


def test_the_server_puts_it_right_when_it_starts(tmp_path, monkeypatch):
    with site(tmp_path / "p.db") as s:
        t = make(4)
        taken_apart(t)
        with monkeypatch.context() as m:
            m.setattr(Table, "_resume_line", first_version)
            back(t, 1, "P1", 1000)
        s.server.gamelog.write(t.log_id, t.events[:-3])  # the last ones still wait in the table
        t.events = t.events[-3:]
        state, hand = t.dump()
    store = Store(str(tmp_path / "p.db"))
    store.save("k", {**json.loads(json.dumps(state)), "active": time.time()}, hand)
    store.close()
    with site(tmp_path / "p.db") as s:
        t = s.server.rooms["k"].table
        assert not t.off_balance() and len(t.gone) == 0 and len(t.people) == 3


def test_what_cannot_be_joined():
    t = make(4)
    a, p = left(t, 1, 700), person(t, 2)
    for one, other, why in ((a, a, "invalid"), (p.id, a, "no_line"), (a, "nobody", "no_line"), ("earlier", p.id, "no_line"), (a, "earlier", "no_line")):
        assert code(host, t, "merge", line=one, into=other) == why
    host(t, "start")
    q = t._actor()
    if q.id == t.host:
        move(t, "call")
        q = t._actor()
    move(t, "raise", amount=300)
    say(t, q, "leave")
    if q.id in t.people:  # their hand is still running
        assert code(host, t, "merge", line=a, into=q.id) == code(host, t, "merge", line=q.id, into=a) == "no_line"
    agreed(t)


@pytest.mark.parametrize("a, b, yes", [("n punt", "npunts", True), ("Leo", "leo2", True), ("Priya", "Prya", True), ("Maya", "Leo", False), ("Al", "Alan", False)])
def test_close_names(a, b, yes):
    assert close_name(a, b) is yes


def test_a_close_name_is_only_a_question_to_the_host():
    t = make(3)
    co = person(t, 2)
    host(t, "cohost", person=co.id)
    a = left(t, 1, 1090)
    t.request(digest("7"), parse(SeatRequest, {"name": "p-1", "stack": 1200}), None, NOW)
    r = view(t)["requests"][0]
    assert (r["near"], r["back"]) == ([a], None) and view(t, co)["requests"][0]["near"] == []
    assert code(say, t, co, "approve", request=r["id"], line=a) == "forbidden"
    assert code(host, t, "approve", request=r["id"], line="nobody") == "no_line" and len(t.requests) == 1
    host(t, "approve", request=r["id"], line=a)
    p = person(t, 7)
    assert money(t, p) == (1000, 1090, 90) and view(t)["merged"][0]["line"] == a
    agreed(t)


# --- the same stack as when they left ---

def request(t, i, name="Zed", now=NOW, **f):
    t.request(digest(str(i)), parse(SeatRequest, {"name": name, **f}), None, now)
    return view(t)["requests"][-1]


@pytest.mark.parametrize("cents", [False, True])
@pytest.mark.parametrize("asked", [None, 50, 1000, 9000])
@pytest.mark.parametrize("how", ["leave", "kick"])
def test_who_left_with_chips_comes_back_with_exactly_those(how, asked, cents):
    t = make(3, cents=cents)
    for q in t.people.values():
        q.stack = q.bought_in = 1000
    p = person(t, 1)
    p.stack, t.people[t.host].stack = 1420, 580
    say(t, p, "leave") if how == "leave" else host(t, "kick", person=p.id)
    now = NOW + 301
    assert t.status_for(digest("1"), now)["back"] == {"stack": 1420, "cents": cents}
    r = request(t, 1, now=now, cents=cents, **({"stack": asked} if asked else {}))
    assert r["stack"] == r["back"]["with"] == 1420 and t.status_for(digest("1"), now)["back"]["stack"] == 1420
    assert code(host, t, "approve", now, request=r["id"], stack=1421) == code(host, t, "approve", now, request=r["id"], stack=1) == "comes_back"
    host(t, "approve", now, request=r["id"], stack=1420)
    assert money(t, person(t, 1)) == (1000, 1420, 420)  # no buy-in on top
    balanced(t)


def test_after_that_a_top_up_is_a_rebuy_like_any_other():
    t = make(3)
    left(t, 1, 1420)
    p = back(t, 1, "Zed", same=True)
    say(t, p, "rebuy", amount=500)
    assert not p.rebuy["approved"]
    host(t, "settings", credit=1500)
    assert money(t, p) == (1500, 1920, 420)


def test_the_host_lets_them_buy_in_new_and_takes_it_back():
    t = make(4)
    host(t, "cohost", person=person(t, 2).id)
    a = left(t, 1, 1420)
    assert view(t)["comes_back"] == [{"line": a, "stack": 1420, "free": False}] and "comes_back" not in view(t, person(t, 2))
    for q in (person(t, 2), person(t, 3)):
        assert code(say, t, q, "buy_in", line=a, free=True) == "forbidden"
    host(t, "buy_in", line=a, free=True)  # at the line, before they ask
    t = reload(t)
    assert view(t)["comes_back"][0]["free"] and "back" not in t.status_for(digest("1"), NOW)
    r = request(t, 1, stack=300)
    assert (r["stack"], r["back"]["with"], r["back"]["stack"]) == (300, None, 1420)
    host(t, "buy_in", request=r["id"], free=False)
    assert view(t)["requests"][0]["stack"] == 1420
    host(t, "buy_in", request=r["id"], free=True)
    host(t, "approve", request=r["id"])
    p = person(t, 1)
    assert money(t, p) == (-120, 300, 420)
    say(t, p, "leave")  # that was for once
    assert view(t)["comes_back"] == [{"line": p.id, "stack": 300, "free": False}]
    for bad in ({}, {"line": a, "request": a}):
        assert code(host, t, "buy_in", free=True, **bad) == "invalid"
    assert code(host, t, "buy_in", line="f" * 16, free=True) == "no_line" and code(host, t, "buy_in", request="f" * 16, free=True) == "no_request"
    balanced(t)


def test_left_with_nothing_buys_in_as_always():
    t = make(3)
    left(t, 1, 0)
    assert "back" not in t.status_for(digest("1"), NOW) and view(t)["comes_back"] == []
    r = request(t, 1, stack=700)
    assert r["stack"] == 700 and r["back"]["with"] is None
    host(t, "approve", request=r["id"])
    assert money(t, person(t, 1)) == (1700, 700, -1000)


def test_on_another_device_the_host_says_who_it_is():
    t = make(3)
    a = left(t, 1, 1420)
    r = request(t, 9, "P-1", stack=1000)
    assert "back" not in t.status_for(digest("9"), NOW) and r["near"] == [a] and r["stack"] == 1000
    assert code(host, t, "approve", request=r["id"], stack=1000, line=a) == "comes_back"
    host(t, "approve", request=r["id"], line=a)
    assert money(t, person(t, 9)) == (1000, 1420, 420)
    t = make(3)
    a = left(t, 1, 1420)
    r = request(t, 9, "P-1", stack=1000)
    host(t, "buy_in", line=a, free=True)
    host(t, "approve", request=r["id"], stack=1000, line=a)
    assert money(t, person(t, 9)) == (580, 1000, 420)


def test_joined_after_they_sat_down_with_another_stack_moves_no_chips():
    t = make(3)
    a = left(t, 1, 1420)
    r = request(t, 9, "Zed", stack=1000)
    host(t, "approve", request=r["id"])
    p = person(t, 9)
    host(t, "merge", line=a, into=p.id)
    assert money(t, p) == (580, 1000, 420)
    agreed(t)


@pytest.mark.parametrize("into_last", [False, True])
def test_of_two_old_lines_the_last_one_left_counts(into_last):
    """Two lines of one person, joined by the host while they are gone or not at all."""
    t = make(4)
    a = left(t, 1, 700)
    say(t, person(t, 2), "chat", text="x")
    p = person(t, 2)
    p.stack, t.people[t.host].stack = 1500, t.people[t.host].stack - 500
    say(t, p, "leave", now=NOW + 60)
    host(t, "merge", line=a if into_last else p.id, into=p.id if into_last else a)
    only, = view(t)["comes_back"]
    assert only["stack"] == 1500
    for i in ("1", "2"):
        assert t.status_for(digest(i), NOW)["back"]["stack"] == 1500
    host(t, "unmerge", line=a if into_last else p.id)
    assert {x["line"]: x["stack"] for x in view(t)["comes_back"]} == {a: 700, p.id: 1500}
    host(t, "merge", line=a, into=p.id)
    q = back(t, 1, "Zed", same=True)
    assert money(t, q) == (1300, 1500, 200) and len(view(t)["ledger"]) == 3
    balanced(t)


def test_the_table_went_to_cents_since():
    t = make(3)
    a = left(t, 1, 1420)
    b = person(t, 2)
    say(t, b, "leave", now=NOW + 5)
    host(t, "merge", line=a, into=b.id)
    host(t, "settings", cents=True, stakes={"small_blind": 50, "big_blind": 100})
    assert t.status_for(digest("1"), NOW)["back"] == {"stack": 100_000, "cents": True}
    host(t, "unmerge", line=a)
    assert {x["line"]: x["stack"] for x in view(t)["comes_back"]} == {a: 142_000, b.id: 100_000}
    p = back(t, 1, "Zed", same=True)
    assert money(t, p) == (100_000, 142_000, 42_000)


def test_back_while_their_last_hand_still_runs():
    t = make(3)
    host(t, "start")
    p = t._actor()
    i = next(i for i in range(3) if person(t, i) is p)
    if p.id == t.host:  # who would stay host without a seat
        host(t, "transfer", person=person(t, (i + 1) % 3).id)
    move(t, "raise", amount=300)
    say(t, p, "leave")
    assert t.status_for(digest(str(i)), NOW)["back"] == {"stack": None, "cents": False}
    r = request(t, i, stack=5000)
    assert r["back"]["waits"] and r["stack"] == 700 and code(host, t, "approve", request=r["id"], stack=5000) == "comes_back"
    host(t, "approve", request=r["id"])
    q = person(t, i)
    say(t, q, "rebuy", amount=100)
    host(t, "rebuy_answer", person=q.id, ok=True)
    t = reload(t)
    while t.hand:
        move(t, "fold")
    assert money(t, person(t, i)) == (1100, 1115, 15) and t.coming == {}  # won the blinds, and then the rebuy
    balanced(t)


def test_tables_from_before_come_back_with_the_chips_of_their_line():
    t = make(3)
    left(t, 1, 1420)
    t.gone = [{k: v for k, v in g.items() if k not in ("back", "left_at")} for g in t.gone]
    t = reload(t, forget=("coming",))
    assert money(t, back(t, 1, "Zed", same=True)) == (1000, 1420, 420)


def test_sitting_out_or_put_out_is_not_leaving_and_strangers_learn_nothing():
    t = make(3)
    p = person(t, 1)
    say(t, p, "sit_out")
    assert view(t)["comes_back"] == [] and t.status_for(digest("1"), NOW)["status"] == "member"
    left(t, 1, 1420)
    for token in (None, digest("x"), digest("2")):
        assert "back" not in t.status_for(token, NOW)
    assert not any("comes_back" in view(t, q) for q in t.people.values() if q.id != t.host)


def test_cents_before_the_first_hand_keep_a_joined_line_whole():
    t = make(4)
    a = person(t, 1).id
    say(t, person(t, 1), "leave")
    host(t, "merge", line=a, into=person(t, 2).id)
    host(t, "settings", cents=True, stakes={"small_blind": 25, "big_blind": 50})
    host(t, "unmerge", line=a)
    assert next(x for x in view(t)["ledger"] if x["person"] == a)["bought_in"] == 100_000
    agreed(t)


def test_no_token_leaves_the_server():
    t = make(3)
    a = left(t, 1, 900)
    p = back(t, 7, "P1s")
    host(t, "merge", line=a, into=p.id)
    seen = json.dumps([view(t, q) for q in t.people.values()] + t.events)
    assert not any(digest(str(i)) in seen for i in range(9))
