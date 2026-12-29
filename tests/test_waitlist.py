"""The wait list: who is let in while no seat is free stands in line, and is asked when one is. SPEC, "The wait list"."""
import json
import threading

import pytest

from poker.table import COMMANDS, Clock, SeatRequest, Table, digest, parse
from poker.waitlist import MAX_LINE, MISSES, Wait
from test_privacy_hands import ALLOWED_KEYS, PLAYERS_ONLY
from test_privacy_people import refused_ws
from test_server_helpers import Player, join, site, table, wait_for
from test_table import NOW, add, by_host, code, fewer_seats, fold_out, host, make, person
from test_watch import let_in, say

SEAT = Clock().seat


def full(line=(), **over):
    """Six play, and these stand in line."""
    t = make(6, **over)
    for i in line:
        add(t, i)
        if w := t.watcher(digest(str(i))):
            t.set_online(w.id, True, NOW)
    return t


def names(t):
    return [x["name"] for x in t.waitlist]


def asked(t):
    return [x["name"] for x in t.waitlist if x["until"]]


def says(t, i, do, now=NOW):
    t.wait_says(digest(str(i)), Wait(do=do), now)


def leaves(t, i, now=NOW):
    t.command(person(t, i).id, {"type": "leave"}, now)
    due = t.next_event(now)
    if due is not None and due <= now:  # as the server's timer does
        t.tick(now)


def status(t, i, now=NOW):
    return t.status_for(digest(str(i)), now)


# --- into the line ---

def test_the_yes_of_the_host_puts_them_in_line_and_they_watch():
    t = full([6, 7])
    assert names(t) == ["P6", "P7"] and not t.requests and [w.name for w in t.watchers.values()] == ["P6", "P7"]
    view = t.state_for(t.watcher(digest("7")).id, NOW)
    assert view["full"] and view["waitlist"] == [{"id": x["id"], "name": x["name"], "asked": False} for x in t.waitlist]
    assert view["you"]["wait"] == {"place": 2, "until": None} and not view["you"]["asked"]
    assert t.next_event(NOW) is None and not asked(t)


def test_a_watcher_asks_and_a_no_leaves_them_out():
    t = full()
    w = let_in(t, 9)
    say(t, w, "ask_seat", stack=700)
    host(t, "decline", request=next(iter(t.requests)))
    assert not t.waitlist and code(say, t, w, "ask_seat") == "declined"
    t.declined = {}
    say(t, w, "ask_seat", stack=700)
    host(t, "approve", request=next(iter(t.requests)))
    say(t, w, "ask_seat", stack=9000)  # a second tap
    assert names(t) == ["W9"] and not t.requests and len(t.watchers) == 1


def test_a_seat_opens_and_they_sit_down_with_what_the_host_approved():
    t = full()
    t.request(digest("6"), parse(SeatRequest, {"name": "P6", "stack": 900, "limit": 3000}), None, NOW)
    host(t, "approve", request=next(iter(t.requests)), stack=800, limit=2500)
    leaves(t, 3)
    assert asked(t) == ["P6"] and t.next_event(NOW) == NOW + SEAT
    assert t.state_for(t.watcher(digest("6")).id, NOW)["you"]["wait"] == {"place": 1, "until": int((NOW + SEAT) * 1000)}
    says(t, 6, "sit", NOW + 5)
    p = person(t, 6)
    assert p.stack == p.bought_in == 800 and p.limit == 3000 and t.credits[p.id] == 2500 and p.seat == 3
    assert not t.waitlist and not t.requests and not t.watcher(digest("6")) and sum(x["net"] for x in t.view_for(t.host, NOW)["ledger"]) == 0


def test_during_a_hand_they_sit_down_and_are_dealt_into_the_next():
    t = full([6])
    host(t, "start")
    actor = t._actor()
    other = next(p for p in t.people.values() if p is not actor and p.id != t.host)
    t.command(other.id, {"type": "leave"}, NOW)
    t.tick(NOW)
    assert not asked(t)  # their hand still runs, and so they still have the seat
    fold_out(t)
    t.tick(NOW)
    assert asked(t) == ["P6"]
    says(t, 6, "sit")
    assert person(t, 6).id not in t.dealt.values()


# --- no answer, pass, off ---

def test_pass_asks_the_next_and_keeps_the_place():
    t = full([6, 7])
    leaves(t, 1)
    says(t, 6, "pass")
    t.tick(NOW)
    assert asked(t) == ["P7"] and names(t) == ["P6", "P7"]
    assert code(says, t, 6, "sit") == "seat_gone"
    says(t, 7, "sit")
    t.tick(NOW)
    assert not asked(t)
    leaves(t, 2)  # another seat
    assert asked(t) == ["P6"]


def test_when_everybody_passes_the_seat_is_for_whoever_comes():
    t = full([6])
    leaves(t, 1)
    says(t, 6, "pass")
    t.tick(NOW)
    assert not asked(t) and t.next_event(NOW) is None and not t.public_view(NOW)["full"]
    assert add(t, 8) and names(t) == ["P6"]
    t.tick(NOW)
    assert not t.waitlist[0]["passed"]


def test_no_answer_goes_one_place_back_and_then_off():
    t = full([6, 7, 8])
    leaves(t, 1)
    now = NOW + SEAT
    t.tick(now - .1)
    assert asked(t) == ["P6"]
    t.tick(now)
    assert names(t) == ["P7", "P6", "P8"] and asked(t) == ["P7"]
    t.tick(now := now + SEAT)
    assert names(t) == ["P6", "P7", "P8"] and asked(t) == ["P6"]
    t.tick(now := now + SEAT)
    assert names(t) == ["P7", "P8"] and asked(t) == ["P7"] and t.watcher(digest("6"))  # they go on watching
    assert MISSES == 2


def test_alone_in_line_is_asked_twice():
    t = full([6])
    leaves(t, 1)
    t.tick(NOW + SEAT)
    assert asked(t) == ["P6"] and t.waitlist[0]["until"] == NOW + 2 * SEAT
    t.tick(NOW + 2 * SEAT)
    assert not t.waitlist and t.next_event(NOW + 2 * SEAT) is None


def test_off_the_list_at_any_time():
    t = full([6, 7])
    says(t, 6, "off")
    assert names(t) == ["P7"] and t.watcher(digest("6")) and code(says, t, 6, "off") == "no_wait"
    leaves(t, 1)
    says(t, 7, "off")  # while asked
    assert not t.waitlist and t.next_event(NOW) is None
    t = full([6])
    say(t, t.watcher(digest("6")), "leave")
    assert not t.waitlist


# --- order ---

def test_nobody_overtakes_the_line():
    t = full([6])
    leaves(t, 1)
    assert not add(t, 8) and names(t) == ["P6", "P8"]
    leaves(t, 2)
    assert asked(t) == ["P6", "P8"]  # a seat for each
    leaves(t, 3)
    assert not t.public_view(NOW)["full"] and add(t, 9) and asked(t) == ["P6", "P8"]  # and one more than the line needs
    says(t, 8, "sit")
    says(t, 6, "sit")
    assert len(t.people) == 6 and not t.waitlist


def test_who_left_joins_the_line_and_comes_back_with_their_chips():
    t = full([6])
    leaves(t, 1)
    t.request(digest("1"), parse(SeatRequest, {"name": "P1"}), None, NOW)
    host(t, "approve", request=next(iter(t.requests)))
    assert names(t) == ["P6", "P1"] and asked(t) == ["P6"]
    says(t, 6, "sit")
    host(t, "set_stack", person=person(t, 2).id, stack=1300)
    leaves(t, 2)
    says(t, 1, "sit")
    assert person(t, 1).stack == 1000 and [x["name"] for x in t.view_for(t.host, NOW)["ledger"]].count("P1") == 1


def test_who_only_was_away_has_their_seat():
    t = full([6])
    p = person(t, 1)
    t.set_online(p.id, False, NOW)
    t.command(p.id, {"type": "sit_out"}, NOW)
    t.tick(NOW + 9999)
    assert not asked(t) and names(t) == ["P6"]
    t.request(digest("new"), parse(SeatRequest, {"name": "P1", "back": True}), None, NOW)  # another browser: the seat is theirs, no line
    host(t, "approve", request=next(iter(t.requests)), replaces=p.id)
    assert t.person(digest("new")) is p and names(t) == ["P6"]


def test_the_host_too():
    t = full([6])
    t.command(t.host, {"type": "watch"}, NOW)
    w = t.watchers[t.host]
    t.tick(NOW)
    say(t, w, "ask_seat")
    assert names(t) == ["P6", "P0"] and asked(t) == ["P6"] and t.watch_view(w.id, NOW)["you"]["wait"]["place"] == 2
    says(t, 6, "sit")
    leaves(t, 1)
    say(t, w, "wait", do="sit")
    assert t.people[t.host].name == "P0"


def test_the_host_and_co_host_move_and_remove():
    t = full([6, 7, 8])
    by_host(t, "cohost", person=person(t, 2).id)
    at = {x["name"]: x["id"] for x in t.waitlist}
    assert code(t.command, person(t, 3).id, {"type": "wait_first", "request": at["P8"]}, NOW) == "forbidden"
    assert code(t.command, person(t, 3).id, {"type": "wait_off", "request": at["P8"]}, NOW) == "forbidden"
    t.command(person(t, 2).id, {"type": "wait_first", "request": at["P8"]}, NOW)
    host(t, "wait_off", request=at["P6"])
    assert names(t) == ["P8", "P7"] and code(host, t, "wait_off", request=at["P6"]) == code(host, t, "wait_first", request=at["P6"]) == "no_wait"
    w = t.watcher(digest("6"))
    assert w and code(say, t, w, "ask_seat") == "declined"  # like any other no
    leaves(t, 1)
    host(t, "wait_off", request=at["P8"])  # who was being asked: the next one is
    t.tick(NOW)
    assert asked(t) == ["P7"]


# --- the rules that hold anyway ---

def test_limits_of_chips_and_of_the_list():
    t = full()
    t.request(digest("6"), parse(SeatRequest, {"name": "P6", "stack": 500, "limit": 600}), None, NOW)
    assert code(host, t, "approve", request=next(iter(t.requests)), stack=700) == "own_limit" and not t.waitlist
    t.requests = {}
    for i in range(10, 10 + MAX_LINE):
        add(t, i)
    assert len(t.waitlist) == MAX_LINE and code(add, t, 30) == "line_full" and len(t.requests) == 1


def test_a_name_in_line_is_taken():
    t = full([6], watch=False)
    t.request(digest("x"), parse(SeatRequest, {"name": "P6"}), None, NOW)
    assert code(host, t, "approve", request=next(iter(t.requests))) == "name_taken"
    leaves(t, 1)
    assert code(host, t, "approve", request=next(iter(t.requests)), name="p 6") in ("name_taken", "invalid")


def test_a_kick_ends_it():
    t = full([6])
    host(t, "kick", person=t.watcher(digest("6")).id)
    assert not t.waitlist and status(t, 6)["status"] == "declined"


def test_nobody_is_asked_when_the_evening_ends():
    t = full([6])
    host(t, "start")
    host(t, "last_round", on=True)
    t.closing = {**t.closing, "over": True}
    fold_out(t)
    t.status = "paused"
    leaves(t, 1)
    t.tick(NOW)
    assert not asked(t) and code(says, t, 6, "sit") == "seat_gone"
    t.closing = None  # they play on
    t.tick(NOW)
    assert asked(t) == ["P6"]
    host(t, "finish", on=True)
    t.tick(NOW)
    assert not asked(t)
    t.tick(NOW + 60)
    assert t.over and not t.waitlist


def test_games_for_fewer_players_take_the_seat_away_again(monkeypatch):
    fewer_seats(monkeypatch, plo=5)
    t = full([6])
    leaves(t, 1)
    assert asked(t) == ["P6"]
    host(t, "settings", games=["plo"])
    assert t.next_event(NOW) == NOW
    t.tick(NOW)
    assert not asked(t) and names(t) == ["P6"] and t.waitlist[0]["missed"] == 0
    host(t, "settings", games=["nlhe"])
    t.tick(NOW)
    assert asked(t) == ["P6"]


def test_cents_come_in_while_somebody_waits():
    t = full()
    t.request(digest("6"), parse(SeatRequest, {"name": "P6", "stack": 500, "limit": 600}), None, NOW)
    host(t, "approve", request=next(iter(t.requests)), stack=400)
    host(t, "settings", cents=True, stakes={"small_blind": 10, "big_blind": 20})
    leaves(t, 1)
    says(t, 6, "sit")
    assert t.cents and person(t, 6).stack == 40000 and person(t, 6).limit == 60000


# --- another device, no watching, a restart ---

def test_a_moved_browser_takes_the_place_along():
    t = full([6, 7])
    t.move_here(say(t, t.watcher(digest("6")), "move")["secret"], digest("new"), NOW)
    assert names(t) == ["P6", "P7"] and code(says, t, 6, "off") == "no_wait"
    t.move_here(say(t, t.watcher(digest("new")), "move")["secret"], digest("7"), NOW)  # to a browser that waits too: one place is enough
    assert names(t) == ["P6"]
    t.wait_says(digest("7"), Wait(do="off"), NOW)
    assert not t.waitlist


def test_without_watching_they_learn_their_place_and_no_more():
    t = full([6, 7], watch=False)
    assert names(t) == ["P6", "P7"] and not t.watchers
    assert status(t, 7) == {"status": "pending", "title": "T", "host": "P0", "watch": False, "wait": {"place": 2, "left": None}}
    leaves(t, 1)
    assert status(t, 6, NOW + 5)["wait"] == {"place": 1, "left": (SEAT - 5) * 1000} and status(t, 7)["wait"] == {"place": 2, "left": None}
    says(t, 6, "sit")
    assert status(t, 6)["status"] == "member" and status(t, 7)["wait"]["place"] == 1


def test_watching_is_switched_off_and_the_line_stays():
    t = full([6, 7])
    host(t, "settings", watch=False)
    assert not t.watchers and names(t) == ["P6", "P7"] and status(t, 6)["wait"]["place"] == 1


def test_ten_watch_already():
    t = full()
    for i in range(20, 30):
        let_in(t, i)
    add(t, 6)
    assert names(t) == ["P6"] and len(t.watchers) == 10 and status(t, 6)["wait"] == {"place": 1, "left": None}


def test_a_restart_keeps_the_line_and_asks_anew():
    t = full([6, 7])
    leaves(t, 1)
    state = json.loads(json.dumps(t.dump()))
    new = Table.load(*state, Clock(), NOW + 40)
    assert names(new) == ["P6", "P7"] and new.waitlist[0]["until"] == NOW + 40 + SEAT and new.next_event(NOW + 40) == NOW + 40 + SEAT
    says(new, 6, "sit", NOW + 60)
    assert person(new, 6)
    old = {k: v for k, v in state[0].items() if k != "waitlist"}  # from a version without it
    assert Table.load(old, None, Clock(), NOW).waitlist == []
    # An older version reads only the keys it knows. In those nothing is new.
    before = full().dump()[0]
    assert set(state[0]) == set(before) and all(set(w) == {"id", "token", "name", "pin", "move", "gone"} for w in state[0]["watchers"]) and not state[0]["requests"]


# --- privacy ---

def test_who_waits_gets_what_a_watcher_gets_and_their_place():
    t = full([6, 7])
    looks = let_in(t, 9)
    host(t, "start")
    for _ in range(2):
        line, other = (json.loads(json.dumps(t.state_for(w.id, NOW))) for w in (t.watcher(digest("6")), looks))
        assert set(line) <= ALLOWED_KEYS["state"] - PLAYERS_ONLY | {"you"} and line["you"]["wait"] and other["you"]["wait"] is None
        mine, theirs = line.pop("you"), other.pop("you")
        assert set(mine) == set(theirs) and line == other
        fold_out(t) if t.hand else None
        leaves(t, 1) if person(t, 1) else None


def test_only_names_and_never_what_they_asked_for():
    t = full([6, 7])
    t.waitlist = [{**x, "stack": 7654321, "terms": {**x["terms"], "stack": 7654321, "limit": 8765432}} for x in t.waitlist]
    leaves(t, 1)
    for who in [*t.people, *t.watchers]:
        sent = json.dumps(t.state_for(who, NOW))
        assert "7654321" not in sent and "8765432" not in sent and digest("6") not in sent and digest("7") not in sent
        assert all(set(x) == {"id", "name", "asked"} for x in json.loads(sent)["waitlist"])
    for who in ("7", "8"):
        assert "P6" not in json.dumps(t.status_for(digest(who), NOW))


def test_a_stranger_does_not_learn_that_the_table_is_full():
    assert status(full([6]), 99) == status(make(2), 99)


# --- over the wire ---

@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(seat=1.5, between_hands=.4)) as running:
        yield running


def in_line(host, name):
    p = Player(host.site, name)
    p.ask(host.code)
    host.do("approve", request=host.wait(lambda st: st["requests"])["requests"][0]["id"])
    host.wait(lambda st: not st["requests"])
    return p


def test_the_timer_asks_and_goes_on_to_the_next(s):
    players = table(s, 6)
    a, b = in_line(players[0], "Ann").open(), in_line(players[0], "Ben").open()
    assert b.state["you"]["wait"]["place"] == 2
    players[3].post("leave")
    a.wait(lambda st: st["you"]["wait"]["until"])
    b.wait(lambda st: st["you"]["wait"]["until"])  # Ann said nothing
    b.do("wait", do="sit")
    b.wait(lambda st: "seat" in st["you"])
    assert [p["name"] for p in b.state["people"]].count("Ben") == 1
    a.wait(lambda st: st["you"]["wait"]["place"] == 1)  # her page hears it a moment after his


def test_waiting_without_watching_over_http(s):
    players = table(s, 6, watch=False)
    a = in_line(players[0], "Ann")
    assert a.status().json()["wait"] == {"place": 1, "left": None}
    assert refused_ws(a, a.code)[0] == 404 and not a.states  # no socket, and so nothing of the table
    say_ = lambda p, do, **k: p.http("POST", f"/api/t/{players[0].code}/wait", {"do": do}, **k)
    assert say_(a, "sit").json()["error"] == "seat_gone" and say_(a, "sit", origin="https://else.where").status_code == 403
    assert say_(Player(s, "Eve"), "sit").json()["error"] == "no_wait" and say_(a, "jump").status_code == 400
    players[2].post("leave")
    wait_for(lambda: a.status().json()["wait"]["left"])
    assert say_(a, "sit").json()["status"] == "member"
    assert len(a.open().state["people"]) == 6


def test_two_at_the_last_seat_at_the_same_moment(s):
    players = table(s, 5)
    new = [Player(s, n) for n in ("Ann", "Ben")]
    [p.ask(players[0].code) for p in new]
    ids = [r["id"] for r in players[0].wait(lambda st: len(st["requests"]) == 2)["requests"]]
    players[0].do("cohost", person=players[1].id)
    both = [threading.Thread(target=p.do, args=("approve",), kwargs={"request": i}) for p, i in zip(players, ids)]
    [x.start() for x in both], [x.join() for x in both]
    st = players[0].wait(lambda st: len(st["people"]) == 6 and st["waitlist"])
    assert len(st["waitlist"]) == 1 and not st["requests"]
    assert sorted(p.status().json()["status"] for p in new) == ["member", "watching"]


def test_two_in_line_press_for_one_seat(s):
    players = table(s, 6)
    a, b = in_line(players[0], "Ann").open(), in_line(players[0], "Ben").open()
    players[3].post("leave")
    a.wait(lambda st: st["you"]["wait"]["until"])
    got = {}
    both = [threading.Thread(target=lambda p=p: got.update({p.name: p.send("wait", do="sit")})) for p in (a, b)]
    [x.start() for x in both], [x.join() for x in both]
    assert got["Ann"].get("ok") and got["Ben"].get("error") == "seat_gone"
    assert len(players[0].wait(lambda st: len(st["people"]) == 6)["people"]) == 6


# --- after a no: told what it was and until when ---

def told(t, token, now):
    out = t.status_for(token, now)
    assert ("refused" in out) == (out["status"] == "declined") and "refused" not in t.status_for(digest("a stranger"), now)
    return (out["refused"]["why"], out["refused"]["left"]) if "refused" in out else out["status"]


def no(t, token, now):
    t.request(token, parse(SeatRequest, {"name": "Zoe", "stack": 500}), None, now)
    t.command(t.host, {"type": "decline", "request": t._request_of(token)["id"]}, now)


def test_who_was_removed_reads_that_and_then_what_came_last():
    t = make(3)
    token = person(t, 2).token
    host(t, "kick", person=person(t, 2).id)
    assert told(t, token, NOW) == ("removed", 300) and told(t, token, NOW + 299.5) == ("removed", 1) and told(t, token, NOW + 300) == "none"
    assert told(Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW), token, NOW) == ("removed", 300)
    no(t, token, NOW + 400)
    assert told(t, token, NOW + 400) == ("declined", 300) and not t.kicked  # their first no: being removed is none
    no(t, token, NOW + 700)
    assert told(t, token, NOW + 700) == ("declined", 1800)
    no(t, token, NOW + 2500)
    assert told(t, token, NOW + 2500) == ("declined", 1800) and told(t, token, NOW + 4300) == "none"


def test_a_watcher_who_is_removed_reads_that():
    t = make(3)
    w = let_in(t, 9)
    host(t, "kick", person=w.id)
    assert told(t, w.token, NOW) == ("removed", 300)


def test_a_table_of_the_version_before_opens_to_who_was_shut_out():
    t = make(3)
    once, twice = digest("once"), digest("twice")
    no(t, once, NOW), no(t, twice, NOW), no(t, twice, NOW + 300)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["kicked"]
    state["declined"][twice] = [2, NOW + 600]  # it waited 5 minutes, and then for good
    t = Table.load(state, hand, t.clock, NOW + 300)
    assert told(t, once, NOW + 299) == ("declined", 1) and told(t, twice, NOW + 300) == ("declined", 300) and told(t, twice, NOW + 600) == "none"
    no(t, twice, NOW + 600)
    assert told(t, twice, NOW + 600) == ("declined", 1800)
