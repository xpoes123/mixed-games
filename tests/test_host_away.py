"""The host role never moves by itself: not with the seat, the page, the clock, the chips or a restart. And what a host without a seat may do and is sent. SPEC, Joining."""
import json
import random

import pytest

from poker.table import AFTER, COMMANDS, HOST_AWAY, HOST_GONE, HOST_TOOLS, STAND_IN, WATCH_COMMANDS, Clock, Rebuy, Refused, Table, digest
from conftest import enough
from test_privacy_hands import Referee
from test_privacy_people import host_messages
from test_server_helpers import Player, join, site, table, wait_for
from test_table import NOW, code, fold_out, host, make, move, person
from test_watch import SERVER, ask, let_in, say

TOOLS = {"ledger", "rebuys", "bankrolls", "requests", "phones", "comes_back", "docket", "sides_said", "likes", "credits", "merged", "next_settings", "chips_next", "pin_locked"}
PIN = ["00" * 16, "ab" * 32]


def up(t, how="watch", now=NOW, **fields):
    """The host gives up the seat. Answers with the watcher they are now."""
    old = t.people[t.host]
    t.command(t.host, {"type": how, **fields}, now)
    w = t.watchers[t.host]
    assert w.name == old.name and t.host != old.id
    return w


def seat(t, p, type, now=NOW, **fields):
    return t.command(p.id, {"type": type, **fields}, now)


def after(t, now=NOW):
    """The hand's end has been seen."""
    now = max(now, t.own_until or now) + 1
    t.tick(now)
    return now


# --- it never moves ---

@pytest.mark.parametrize("mid", [False, True])
@pytest.mark.parametrize("how", ["watch", "leave"])
def test_the_seat_goes_and_the_role_stays(mid, how):
    t = make(4)
    if mid:
        host(t, "start")
    w = up(t, how)
    assert (w.id in t.online) == (how == "watch") and t.host_left == (how == "leave")
    if mid:
        fold_out(t)
    t = Table.load(*t.dump(), Clock(), NOW + 60)
    assert t.host == w.id and t.watchers[w.id].name == "P0" and t.host_left == (how == "leave")
    if how == "leave":
        assert t.set_online(w.id, True, NOW + 70) and "the host, is back" in t.log[-1]["text"]
    say(t, t.watchers[w.id], "settings", title="Still mine")


def test_not_by_the_page_the_clock_the_chips_or_a_restart():
    t = make(3)
    boss = t.host
    t.set_online(boss, False, NOW)
    host(t, "start")
    p = t.people[boss]
    now = NOW
    for _ in range(12):  # they time out, and are away
        now = (t.next_event(now) or now) + 1
        t.tick(now)
    assert p.timed_out and t.host == boss
    if t.hand:
        t.void_hand(now)
    p.stack = 0
    t.tick(now + 9999)
    t = Table.load(*t.dump(), Clock(), now + 10_000)
    assert t.host == boss and t._stands_in(now + 10_000) is None  # with a seat it is as it was: somebody may pause, no more


def test_nothing_that_ends_watching_ends_the_host():
    t = make(3)
    w = up(t)
    t.set_online(w.id, False, NOW)
    for i in range(20, 33):
        say(t, w, "approve", request=ask(t, i))
    say(t, w, "settings", watch=False)
    assert t.host == w.id and set(t.watchers) == {w.id}
    assert code(say, t, w, "kick", person=w.id) == "invalid"
    from poker.table import SeatRequest, parse
    t.request(digest("40"), parse(SeatRequest, {"name": "P0", "stack": 500}), None, NOW)
    assert code(say, t, w, "approve", request=list(t.requests)[-1]) == "name_taken"  # nobody comes in as the host


def test_make_host_works_on_who_watches():
    """A table where an older version gave the role away when the host got up."""
    t = make(3)
    w = let_in(t, 9)
    state, hand = t.dump()
    assert "host_now" not in state
    state.pop("going")
    t = Table.load(state, hand, Clock(), NOW)
    old = t.host
    host(t, "transfer", person=w.id)
    assert t.host == w.id and "settings" in t.state_for(w.id, NOW)["you"]["can"] and "settings" not in t.view_for(old, NOW)["you"]["can"]
    assert code(t.command, old, {"type": "pause"}, NOW) == "forbidden"
    say(t, t.watchers[w.id], "transfer", person=old)
    assert t.host == old and set(t.watch_view(w.id, NOW)["you"]["can"]) == set(WATCH_COMMANDS) - {"take_seat"}


def test_an_older_version_finds_a_host_with_a_seat():
    t = make(3)
    w = up(t)
    state, _ = json.loads(json.dumps(t.dump()))
    assert state["host"] == person(t, 1).id and state["host_now"][0] == w.id
    assert set(state["watchers"][0]) == {"id", "token", "name", "pin", "move", "gone"}  # one key more, and it could not load them


# --- what they may do ---

def test_every_tool_works_without_a_seat():
    for kind in sorted(HOST_TOOLS):
        t = make(4, flips=True)
        if kind != "close":  # only a table that never started
            host(t, "start")
        w = up(t)
        fields = {**host_messages(person(t, 2).id), "flip_start": {"amount": 5}}.get(kind, {})
        try:
            say(t, w, kind, **fields)
        except Refused as e:
            assert e.code not in ("forbidden", "unknown_type"), kind
        if t.closed:
            assert kind == "close"
            continue
        t.state_for(t.host, NOW)
        t.dump()
    assert {"settings", "kick", "approve", "pause", "set_stack", "transfer", "finish", "rebuy_answer"} <= HOST_TOOLS and not {"act", "bid", "show", "peel", "rebuy"} & HOST_TOOLS


def test_not_with_a_player_s_command():
    t = make(3)
    w = up(t)
    for kind in set(COMMANDS) - HOST_TOOLS - set(WATCH_COMMANDS):
        assert code(say, t, w, kind) == "forbidden", kind


def test_a_seat_again_needs_nobody():
    t = make(3)
    w = up(t)
    say(t, w, "ask_seat", stack=700)
    p = t.people[t.host]
    assert p.name == "P0" and p.stack == 1000 and not t.watchers and not t.requests and p.id in t.online  # with what they left with
    assert sum(r["net"] for r in t.view_for(t.host, NOW)["ledger"]) == 0 and len(t.view_for(t.host, NOW)["ledger"]) == 3


def test_a_seat_that_is_not_free_puts_the_host_in_line():
    t = make(6)
    w = up(t)
    t.command(t.host, {"type": "chat", "text": "hi"}, NOW) if t.host in t.people else say(t, w, "chat", text="hi")
    from poker.table import SeatRequest, parse
    t.request(digest("40"), parse(SeatRequest, {"name": "New", "stack": 500}), None, NOW)
    say(t, w, "approve", request=list(t.requests)[-1])
    say(t, w, "ask_seat")
    say(t, w, "ask_seat")
    assert [x["name"] for x in t.waitlist] == ["P0"] and not t.requests


# --- while they are gone ---

def test_somebody_can_let_people_in_and_nothing_more():
    t = make(4)
    w = up(t, "leave")
    first, second = person(t, 1), person(t, 2)
    can = lambda p, now=NOW: set(t.view_for(p.id, now)["you"]["can"])
    tools = {k for k, (need, _) in COMMANDS.items() if need != "member"}
    assert can(first) & tools == STAND_IN and not can(second) & tools and t.status_for(None, NOW)["host"] == "P1"
    for kind in sorted(tools - STAND_IN):
        assert code(t.command, first.id, {"type": kind, **host_messages(second.id).get(kind, {})}, NOW) == "forbidden", kind
    assert t.view_for(first.id, NOW)["table"]["host"] == w.id and not TOOLS - {"ledger", "rebuys", "bankrolls", "requests"} & set(t.view_for(first.id, NOW))
    from poker.table import SeatRequest, parse
    t.request(digest("40"), parse(SeatRequest, {"name": "New", "stack": 500}), None, NOW)
    assert "requests" in t.view_for(first.id, NOW) and "requests" not in t.view_for(second.id, NOW)
    seat(t, first, "approve", request=list(t.requests)[-1])
    # Not their own chips: then it is the next one who answers.
    seat(t, first, "rebuy", amount=300)
    assert code(t.command, first.id, {"type": "rebuy_answer", "person": first.id, "ok": True}, NOW) in ("forbidden", "invalid")
    seat(t, second, "rebuy_answer", person=first.id, ok=True)
    t.set_online(w.id, True, NOW)
    assert not can(first) & tools and t.host == w.id and t.status_for(None, NOW)["host"] == "P0"


def test_a_lost_connection_waits_five_minutes_and_a_co_host_comes_first():
    t = make(4)
    host(t, "cohost", person=person(t, 2).id)
    w = up(t)
    t.set_online(w.id, False, NOW)
    assert t._stands_in(NOW + HOST_AWAY - 1) is None and t._stands_in(NOW + HOST_AWAY + 1) == person(t, 2).id
    assert t.next_event(NOW) <= NOW + HOST_AWAY
    t.set_online(person(t, 2).id, False, NOW)
    assert t._stands_in(NOW + HOST_AWAY + 1) == person(t, 1).id
    t.set_online(w.id, True, NOW + 400)
    assert t._stands_in(NOW + 900) is None


def test_the_stand_in_lets_a_stopped_game_go_on_and_does_not_stop_it():
    t = make(4)
    first = person(t, 1)
    can = lambda: set(t.view_for(first.id, NOW)["you"]["can"])
    host(t, "start")
    fold_out(t)
    host(t, "pause")
    w = up(t)
    assert "start" not in can()  # the host is here
    say(t, w, "leave")
    assert "start" in can() and "pause" not in can() and code(seat, t, person(t, 2), "start") == "forbidden"
    seat(t, first, "start")
    assert t.status == "playing" and not {"start", "pause"} & can() and code(seat, t, first, "pause") == "forbidden"
    t = make(4)
    first = person(t, 1)
    up(t, "leave")
    assert "start" not in can() and code(seat, t, first, "start") == "forbidden"  # a game that has not begun is the host's to begin


# --- a day without them ---

def test_after_a_day_the_co_host_or_who_sits_longest_may_take_over():
    t = make(4)
    w = up(t, "leave")
    first, second, day = person(t, 1), person(t, 2), NOW + HOST_GONE
    can = lambda p, now: "take_host" in t.view_for(p.id, now)["you"]["can"]
    assert not can(first, day - 1) and code(seat, t, first, "take_host", day - 1) == "forbidden"
    assert can(first, day) and not can(second, day) and code(seat, t, second, "take_host", day) == "forbidden" and t.host == w.id  # nothing happens by itself
    t.set_online(w.id, True, NOW + 23 * 3600)  # was here an hour ago
    t.set_online(w.id, False, NOW + 23 * 3600)
    assert not can(first, day) and t.next_event(NOW + 23 * 3600 + HOST_AWAY + 1) <= NOW + 23 * 3600 + HOST_GONE
    late = NOW + 23 * 3600 + HOST_GONE
    t.cohost = second.id
    assert can(second, late) and not can(first, late)
    seat(t, second, "take_host", late)
    assert t.host == second.id and t.cohost is None and [x["text"] for x in t.log[-2:]] == ["P0 has not been here for a day", "P2 is now the host"]
    assert t.events[-1] | {"at": 0} == t.events[-1] | {"at": 0, "event": "host", "person": second.id, "by": second.id}
    t.set_online(w.id, True, late + 1)
    assert t.host == second.id and code(say, t, w, "settings", title="Mine") == "forbidden"


def test_a_restart_does_not_begin_the_day_anew_and_a_host_who_is_here_keeps_it():
    t = make(3)
    boss, first = t.host, person(t, 1).id
    t.set_online(boss, False, NOW)
    for hours in (6, 12, 18):
        t = Table.load(*t.dump(), Clock(), NOW + hours * 3600)
        t.set_online(first, True, NOW + hours * 3600)
    assert t._heir(NOW + HOST_GONE - 1) is None and t._heir(NOW + HOST_GONE) == first
    t = make(3)
    assert t._heir(NOW + 9 * HOST_GONE) is None and code(host, t, "take_host") == "forbidden"
    t.set_online(t.host, True, NOW)
    t = Table.load(*t.dump(), Clock(), NOW + 9 * HOST_GONE)  # here until the server stopped
    t.set_online(t.host, False, NOW + 9 * HOST_GONE + 30)
    assert t._heir(NOW + 9 * HOST_GONE + 60) is None


def test_a_host_who_watches_sets_a_pin():
    t = make(3)
    t.people[t.host].pin = None  # who was made host may have none
    other = let_in(t, 9)
    w = up(t)
    assert t.watch_view(w.id, NOW)["you"]["has_pin"] is False
    say(t, w, "set_pin", pin="135790")
    assert t.watch_view(w.id, NOW)["you"]["has_pin"] and code(say, t, w, "set_pin", pin="222222") == "invalid"
    for _ in range(4):
        assert code(say, t, w, "set_pin", pin="222222", old="000000") == "wrong_pin"
    say(t, w, "set_pin", pin="222222", old="135790")
    assert t.host_tries == [0, 0.0]
    for _ in range(5):
        assert code(say, t, w, "set_pin", pin="222222", old="000000") == "wrong_pin"
    assert code(say, t, w, "set_pin", pin="333333", old="222222") == "pin_locked"
    assert code(say, t, other, "set_pin", pin="135790") == "forbidden" and "has_pin" not in t.watch_view(other.id, NOW)["you"]


def test_back_by_name_and_pin():
    t = make(3)
    t.people[t.host].pin = PIN
    w = up(t, "leave")
    for _ in range(5):
        assert t.pin_attempt("P0", NOW) == (w.id, PIN)
        with pytest.raises(Refused):
            t.pin_result(w.id, PIN, "cd" * 32, digest("new"), NOW)
    assert t.pin_attempt("P0", NOW) is None  # five wrong ones, as for a seat
    assert t.pin_attempt("P0", NOW + 3601) == (w.id, PIN)
    t.pin_result(w.id, PIN, PIN[1], digest("new"), NOW + 3601)
    assert t.who(digest("new")) is w and t.who(digest("0")) is None and t.host == w.id


# --- they see no cards ---

@pytest.mark.parametrize("game", ["nlhe", "plo", "drawmaha", "sohe"])
def test_the_host_sees_what_any_watcher_sees_and_the_tools(monkeypatch, game):
    ref, rng, now, ends = Referee(), random.Random(3), NOW, 0
    ref.watch(monkeypatch)
    t = make(5, games=[game], bounty_card=7, run_twice="ask")
    other = let_in(t, 9)
    host(t, "start")
    up(t)
    for _ in range(400):
        mine, theirs = (json.loads(json.dumps({**t.state_for(x, now), **SERVER})) for x in (t.host, other.id))
        ref.check_frame(json.dumps(theirs), None)  # and the rest of the host's is the same, below
        assert not any(x in json.dumps([mine[k] for k in TOOLS & set(mine)]) for x in ('"cards"', '"salt"', '"card"'))
        assert set(mine) - set(theirs) <= TOOLS and not {"legal", "bid"} & set(mine)
        assert set(mine["you"]) - {"has_pin"} == set(theirs["you"])
        assert {k: v for k, v in mine.items() if k not in TOOLS | {"you"}} == {k: v for k, v in theirs.items() if k not in TOOLS | {"you"}}
        ends += bool(mine["hand"] and mine["hand"]["done"])
        if (a := t._actor()) and t.hand and rng.random() < .9:
            legal = t.view_for(a.id, now).get("legal") or {}
            for action in ("check", "call", "fold"):
                try:
                    t.command(a.id, {"type": "act", "turn_id": t.turn_id, "action": action}, now)
                    break
                except Refused:
                    continue
            else:
                now = (t.next_event(now) or now) + .1
                t.tick(now)
        else:
            now = (t.next_event(now) or now) + .1
            t.tick(now)
    enough(ends > 3, (ends, "hands"))


# --- leaving when the hand is over ---

@pytest.mark.parametrize("how", ["leave", "watch"])
def test_the_hand_is_played_first(how):
    t = make(3)
    host(t, "start")
    p = next(q for q in t.people.values() if q.id != t.host)
    seat(t, p, how, after=True)
    v = t.view_for(p.id, NOW)
    assert v["you"]["going"] == how and next(x for x in v["people"] if x["id"] == p.id)["leaving_hands"] == 0
    t = Table.load(*t.dump(), Clock(), NOW)
    fold_out(t) if t.hand else None
    assert t.people[p.id].token  # its end is looked at first
    after(t)
    assert p.id not in t.people and not t.going and bool(t.watcher(p.token)) == (how == "watch")
    assert sum(r["net"] for r in t.view_for(t.host, NOW)["ledger"]) == 0


def test_the_host_too():
    t = make(3)
    host(t, "start")
    old = t.host
    t.command(old, {"type": "leave", "after": True}, NOW)
    assert t.host == old
    fold_out(t)
    after(t)
    assert t.watchers[t.host].name == "P0" and t.host_left


def test_stay_takes_it_back_and_who_folded_goes_at_once():
    t = make(3)
    host(t, "start")
    p = t._actor()
    if p.id == t.host:
        host(t, "transfer", person=next(q.id for q in t.people.values() if q is not p))
    seat(t, p, "leave", after=True)
    seat(t, p, "leaving", minutes=None)
    assert t.view_for(p.id, NOW)["you"]["going"] is None and not t.leaving_hands
    move(t, "fold")
    seat(t, p, "leave", after=True)
    assert p.id not in t.people or not t.people[p.id].token


def test_a_second_press_does_not_end_the_watching():
    t = make(3)
    p = person(t, 1)
    seat(t, p, "watch", after=False)
    w = t.watcher(digest("1"))
    assert code(say, t, w, "leave", after=False) == "invalid" and w.id in t.watchers


def test_the_last_who_leaves_closes_the_table():
    t = make(2)
    up(t, "leave")
    seat(t, person(t, 1), "leave")
    assert t.closed  # while the host watches it stays: test_seat_again.py


# --- over the wire ---

def test_the_same_browser_comes_back_as_host(tmp_path):
    with site(tmp_path / "h.db") as s:
        players = table(s, 3)
        c = players[0].code
        boss = players[0]
        boss.send("leave")
        wait_for(lambda: boss.state["you"].get("watching"))
        boss.ws.close()
        assert boss.status().json()["status"] == "watching"
        wait_for(lambda: "approve" in players[1].state["you"]["can"])
        boss.open(c)
        wait_for(lambda: "approve" not in players[1].state["you"]["can"])
        assert boss.state["table"]["host"] == boss.state["you"]["id"] and "settings" in boss.state["you"]["can"] and boss.state["ledger"]


def test_a_pin_from_watching_brings_the_host_back_in_another_browser(tmp_path):
    with site(tmp_path / "p.db") as s:
        first, a, c = table(s, 3)
        first.do("transfer", person=a.id)
        a.send("watch")
        a.wait(lambda st: st["you"].get("watching"))
        assert "error" not in a.send("set_pin", pin="864209")
        a.wait(lambda st: st["you"]["has_pin"])
        c.send("watch")
        c.wait(lambda st: st["you"].get("watching"))
        assert c.send("set_pin", pin="864209")["error"] == "forbidden"
        new = Player(s, a.name)
        new.code = a.code
        assert new.http("POST", f"/api/t/{a.code}/pin", {"name": a.name, "pin": "864209"}).status_code == 200
        new.open()
        assert new.wait(lambda st: st["you"].get("watching"))["table"]["host"] == new.state["you"]["id"]
