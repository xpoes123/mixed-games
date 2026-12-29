"""The last round and "leaving in 30 minutes": who may say it, when it is over, a restart in the middle, and that nobody is thrown out."""
import json
import random

import pytest

from poker import bots
from poker.table import Clock, Table
from test_table import NOW, code, host, make, move, person
from test_watch import let_in


def go(t, now):
    """Plays the running hand to its end by folding, and lets the time pass that its end needs. Returns the new time."""
    while t.hand:
        move(t, "fold" if t.hand.legal()["fold"] else "check", now)
    return now + 30


def deal(t, now):
    t.tick(now)
    assert t.hand
    return t.people[t.dealt[t.button]].id


def last(t):
    return t.state_for(t.host, NOW)["last_round"]


def reload(t, now):
    return Table.load(*json.loads(json.dumps(t.dump())), Clock(), now)


@pytest.mark.parametrize("n", [2, 3, 6])
def test_everybody_has_the_button_once_more_and_then_the_table_pauses(n):
    t = make(n)
    host(t, "start")
    host(t, "last_round", on=True)  # in the middle of a hand, which does not count
    assert last(t) == {"at": int(NOW * 1000), "hands": n, "over": False}
    now, buttons = go(t, NOW), []
    for left in range(n - 1, -1, -1):
        buttons.append(deal(t, now))
        assert last(t)["hands"] == left and t.status == "playing"
        if left == 1:
            t = reload(t, now)  # the server restarts in a hand
            for pid in t.people:
                t.set_online(pid, True, now)
        now = go(t, now)
    assert sorted(buttons) == sorted(t.people) and t.status == "paused" and last(t)["over"]
    t = reload(t, now)
    t.tick(now + 60)
    assert not t.hand and last(t)["over"] and t.next_at is None
    assert sum(r["net"] for r in t.state_for(t.host, now)["ledger"]) == 0
    host(t, "start", now)  # they play on after all
    assert t.hand and last(t) is None


def test_the_host_takes_it_back():
    t = make(3)
    host(t, "start")
    host(t, "last_round", on=True)
    now = go(t, NOW)
    host(t, "last_round", now, on=False)
    assert last(t) is None
    for _ in range(5):
        deal(t, now)
        now = go(t, now)
    assert t.status == "playing"


def test_only_the_host_may_and_only_once_there_was_a_hand():
    t = make(3)
    assert code(host, t, "last_round", on=True) == "invalid"
    host(t, "start")
    host(t, "cohost", person=person(t, 1).id)
    for i in (1, 2):
        assert code(t.command, person(t, i).id, {"type": "last_round", "on": True}, NOW) == "forbidden"
    assert last(t) is None and "last_round" not in t.view_for(person(t, 1).id, NOW)["you"]["can"]
    for bad in ({}, {"on": 1}, {"on": None}):
        assert code(host, t, "last_round", **bad) == "invalid"


def test_who_leaves_or_sits_out_is_not_waited_for_and_who_comes_later_is_not_counted():
    t = make(4)
    host(t, "start")
    host(t, "last_round", on=True)
    t.command(person(t, 1).id, {"type": "leave"}, NOW)
    t.command(person(t, 2).id, {"type": "sit_out"}, NOW)
    assert last(t)["hands"] == 2
    now = go(t, NOW)
    for _ in range(2):
        deal(t, now)
        now = go(t, now)
    assert t.status == "paused" and last(t)["over"]


def test_going_in_and_out_does_not_make_it_endless():
    t = make(3)
    host(t, "start")
    now = go(t, NOW)
    host(t, "last_round", now, on=True)
    p, hands = t._next_button(t._ready()), 0
    while t.status == "playing" and hands < 9:
        if t._next_button(t._ready()) is p:
            t.command(p.id, {"type": "sit_out"}, now)
        deal(t, now)
        t.command(p.id, {"type": "sit_in"}, now)
        now, hands = go(t, now), hands + 1
    assert t.status == "paused" and hands <= 3


def test_it_ends_at_once_when_nobody_is_left_to_play_with():
    t = make(2)
    host(t, "start")
    now = go(t, NOW)
    host(t, "last_round", now, on=True)
    t.command(person(t, 1).id, {"type": "leave"}, now)
    assert t.status == "paused" and last(t)["over"]


def test_a_flip_that_was_asked_for_comes_first():
    t = make(3)
    host(t, "start")
    now = go(t, NOW)
    host(t, "last_round", now, on=True)
    for i in range(3):
        deal(t, now)
        if i == 2:
            host(t, "flip_start", now, amount=50)
        now = go(t, now)
    assert t.flip and t.status == "playing"
    for pid in t.people:
        if t.flip["deadline"] is None:
            t.tick(now)
        t.command(pid, {"type": "flip_join", "yes": False}, now)
    t.tick(now + 60)
    assert not t.flip and not t.hand and t.status == "paused" and last(t)["over"]


# --- leaving in so many minutes ---

def mark(t, p, now=NOW):
    return {x["id"]: x.get("leaving") for x in t.state_for(t.host, now)["people"]}[p.id]


def test_leaving_is_a_mark_and_nobody_is_thrown_out():
    t = make(3)
    p = person(t, 1)
    assert mark(t, p) is None
    t.command(p.id, {"type": "leaving", "minutes": 30}, NOW)
    assert mark(t, p) == int((NOW + 1800) * 1000)
    host(t, "start")
    t = reload(t, NOW + 60)
    assert mark(t, t.people[p.id]) == int((NOW + 1800) * 1000)
    t.tick(NOW + 7200)
    q = t.people[p.id]
    assert q.token and q.seat == p.seat and mark(t, q)  # still here
    t.command(p.id, {"type": "leaving", "minutes": None}, NOW + 7200)
    assert mark(t, q) is None


@pytest.mark.parametrize("bad", [{}, {"minutes": 5}, {"minutes": "30"}, {"minutes": True}, {"minutes": 30, "person": "x"},
                                 {"hands": 0}, {"hands": 100}, {"hands": -1}, {"hands": "5"}, {"hands": 5.0}, {"hands": True}, {"hands": 5, "minutes": 30}, {"hands": 5, "minutes": None}, {"hands": 5, "person": "x"}])
def test_leaving_takes_three_times_or_1_to_99_hands_and_only_your_own(bad):
    t = make(2)
    assert code(t.command, person(t, 1).id, {"type": "leaving", **bad}, NOW) == "invalid"


def test_the_mark_goes_with_its_person():
    t = make(3)
    for i, how, what in ((1, "leave", {"minutes": 15}), (2, "watch", {"hands": 5})):
        p = person(t, i)
        t.command(p.id, {"type": "leaving", **what}, NOW)
        t.command(p.id, {"type": how}, NOW)
    assert t.leaving == t.leaving_hands == {}


# --- leaving in so many hands ---

def hands(t, p):
    return {x["id"]: x.get("leaving_hands") for x in t.public_view(NOW)["people"]}[p.id]


def test_hands_count_from_the_next_one_and_then_they_are_asked_and_stay():
    t = make(3)
    p = person(t, 1)
    host(t, "start")
    t.command(p.id, {"type": "leaving", "hands": 2}, NOW)  # in the middle of a hand, which does not count
    assert hands(t, p) == 2
    now = go(t, NOW)
    for left in (1, 0):
        deal(t, now)
        t = reload(t, now)
        p = t.people[p.id]
        for pid in t.people:
            t.set_online(pid, True, now)
        assert hands(t, p) == left  # after the one that runs
        now = go(t, now)
    assert hands(t, p) == -1
    deal(t, now)
    assert hands(t, p) == -1 and p.token and p.id in t.dealt.values()  # still here, and still asked
    t.command(p.id, {"type": "leaving", "minutes": None}, now)
    assert hands(t, p) is None


def test_minutes_or_hands_whichever_was_said_last():
    t = make(2)
    p = person(t, 1)
    t.command(p.id, {"type": "leaving", "minutes": 15}, NOW)
    t.command(p.id, {"type": "leaving", "hands": 99}, NOW)
    assert mark(t, p) is None and hands(t, p) == 99
    t.command(p.id, {"type": "leaving", "minutes": 60}, NOW)
    assert mark(t, p) and hands(t, p) is None
    t.command(p.id, {"type": "leaving", "hands": None}, NOW)
    assert mark(t, p) is None and hands(t, p) is None


def test_only_hands_they_are_dealt_into_count():
    t = make(3)
    p = person(t, 1)
    host(t, "start")
    now = go(t, NOW)
    t.command(p.id, {"type": "leaving", "hands": 1}, now)
    t.command(p.id, {"type": "sit_out"}, now)
    for _ in range(3):
        deal(t, now)
        now = go(t, now)
    assert hands(t, p) == 1
    t.command(p.id, {"type": "sit_in"}, now)
    deal(t, now)
    assert hands(t, p) == 0
    go(t, now)
    assert hands(t, p) == -1


def test_a_flip_does_not_count():
    t = make(3)
    host(t, "start")
    now = go(t, NOW)
    p = person(t, 1)
    t.command(p.id, {"type": "leaving", "hands": 1}, now)
    host(t, "flip_start", now, amount=50)
    for pid in t.people:
        if t.flip["deadline"] is None:
            t.tick(now)
        if pid != t.host:
            t.command(pid, {"type": "flip_join", "yes": True}, now)
    before = t.hand_number
    for _ in range(200):
        now += 1
        t.tick(now)
        if t.hand_number > before and not t.hand:
            break
    assert t.hand_number > before and hands(t, p) == 1


def test_a_round_with_a_bank_counts_as_one():
    from test_house import table
    t = table(3)
    host(t, "start")
    now, p = go(t, NOW), person(t, 1)
    t.command(p.id, {"type": "leaving", "hands": 2}, now)
    for _ in range(300):
        if t.round_now:
            break
        if t.choosing:
            who = t.choosing["person"]
            offer = t.view_for(who, now)["choosing"]["house"]
            t.command(who, {"type": "house_open", "game": "baccarat", "max_bet": offer["usual"]}, now)
        now += 1
        t.tick(now)
    assert t.round_now and hands(t, p) == 1


def test_with_the_last_round_both_end_after_the_same_hand():
    t = make(2)
    host(t, "start")
    p = person(t, 1)
    host(t, "last_round", on=True)
    t.command(p.id, {"type": "leaving", "hands": 2}, NOW)
    now = go(t, NOW)
    for _ in range(2):
        deal(t, now)
        now = go(t, now)
    assert t.status == "paused" and last(t)["over"] and hands(t, p) == -1


def test_who_watches_sees_both_like_everybody_and_may_send_neither():
    t = make(3)
    w = let_in(t, 9)
    host(t, "start")
    host(t, "last_round", on=True)
    t.command(person(t, 1).id, {"type": "leaving", "minutes": 60}, NOW)
    mine, theirs = t.view_for(person(t, 2).id, NOW), t.watch_view(w.id, NOW) if hasattr(t, "watch_view") else t.public_view(NOW)
    assert mine["last_round"] == theirs["last_round"] and mine["people"] == theirs["people"]
    assert "left" not in mine["last_round"]
    for m in ({"type": "last_round", "on": False}, {"type": "leaving", "minutes": 15}, {"type": "leaving", "hands": 5}):
        assert code(t.watch_command, w.id, m, NOW) == "forbidden"


def test_a_table_from_before_has_neither():
    t = make(2)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["closing"], state["leaving"], state["leaving_hands"]
    t = Table.load(state, hand, Clock(), NOW)
    assert last(t) is None and t.leaving == t.leaving_hands == {}


def test_a_table_from_when_there_were_only_minutes():
    t = make(2)
    p = person(t, 1)
    t.command(p.id, {"type": "leaving", "minutes": 30}, NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["leaving_hands"]
    t = Table.load(state, hand, Clock(), NOW)
    assert mark(t, p) == int((NOW + 1800) * 1000) and hands(t, p) is None


# --- with everything else that a table can do ---

def step(t, now, rng):
    """One thing happens: somebody whose turn it is does what a bot would, or the time goes on to the next event."""
    for pid in list(t.people):
        v = json.loads(json.dumps(t.view_for(pid, now)))
        if t.people[pid].token and not t.people[pid].sitting_out and bots.asked(v):
            t.command(pid, bots.reply(v, rng), now)
            return now
    now = max(now + .1, t.next_event(now) or 0)
    t.tick(now)
    return now


def play_out(t, now, rng, meanwhile=lambda t, now: None):
    """Until the table pauses by itself. Nobody gets the button a second time, and the ledger is even all along. Returns how many hands were dealt.
    The number shown may go up again: who is out of chips is not waited for, and buys in after all."""
    left, dealt, hands = set(t.closing["left"]), set(), t.hand_id
    for _ in range(3000):
        if t.status == "paused" and not t.hand:
            break
        now = step(t, now, rng)
        meanwhile(t, now)
        r = t.state_for(t.host, now)["last_round"]
        assert r["hands"] <= len(t.closing["left"]) and left.issuperset(t.closing["left"])
        assert sum(x["net"] for x in t.state_for(t.host, now)["ledger"]) == 0
        left = set(t.closing["left"])
        if t.hand and t.hand_id != hands:
            dealt.add(t.hand_id)
    assert t.status == "paused" and t.closing["over"] and not t.hand and t.next_at is None
    t.tick(now + 600)
    assert not t.hand
    return len(dealt)


EVERY = {"auction": {"games": ["auction"]}, "auctionplo": {"games": ["auctionplo"], "double": True}, "pass49": {"games": ["pass49"]}, "bombs": {"games": ["nlhe", "auctionplo", "drawmabacc"], "choice": "random", "draw": "bombs", "bomb": 5},
         "every bomb": {"games": ["auction", "plo"], "bomb": 1}, "chosen": {"games": ["nlhe", "auction", "pass49"], "choice": "hand"}, "sides": {"games": ["nlhe", "auction"], "side": "squid", "side_amount": 10, "bounty_card": 5, "rake": 5}}


@pytest.mark.parametrize("kind", EVERY)
def test_the_count_comes_down_in_every_kind_of_hand(kind):
    t, rng = make(4, act_seconds=30, **{k: v for k, v in EVERY[kind].items() if k in ("games", "double")}), random.Random(kind)
    host(t, "settings", **{k: v for k, v in EVERY[kind].items() if k not in ("games", "double")}) if len(EVERY[kind]) > 1 + ("double" in EVERY[kind]) else None
    host(t, "start")
    now = NOW
    host(t, "last_round", on=True)
    assert play_out(t, now, rng) <= 4


@pytest.mark.parametrize("game", ["auction", "auctionplo", "pass49"])
@pytest.mark.parametrize("how", ["leave", "sit_out", "watch", "put_out", "kick", "pause", "restart"])
def test_in_the_middle_of_bids_picks_or_a_pass(game, how):
    """Somebody still has to bid, to pick or to pass, says that they leave soon, and then goes: nobody waits for them and the round goes on to its end."""
    for phase in ("bids", "picks", "look") if game != "pass49" else ("pass",):
        t, rng, now = make(5, games=[game], act_seconds=30), random.Random(phase), NOW
        host(t, "start")
        host(t, "last_round", on=True)
        while not (t.hand and (t.hand.to_pass if phase == "pass" else t.hand.auction["phase"] == phase)):
            now = step(t, now, rng)
        p = t._actor() if phase == "picks" and t._actor().id != t.host else person(t, 2)
        t.command(p.id, {"type": "leaving", "minutes": 15}, now)
        if how == "restart":
            t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), now)
            for pid in t.people:
                t.set_online(pid, True, now)
            assert t.leaving[p.id] == now + 900
        elif how == "pause":
            host(t, "pause", now)
            while t.hand:
                now = step(t, now, rng)
            assert t.status == "paused" and not t.closing["over"]  # it has not ended the round
            host(t, "start", now)
            assert not t.closing["over"]
        elif how in ("put_out", "kick"):
            host(t, how, now, person=p.id)
        else:
            t.command(p.id, {"type": how}, now)
        assert (p.id in t.leaving) == (how in ("sit_out", "put_out", "pause", "restart"))
        assert play_out(t, now, rng) <= 5


def test_a_hand_that_is_called_off_and_a_flip_in_between():
    t, rng = make(3, act_seconds=30), random.Random(4)
    host(t, "start")
    host(t, "last_round", on=True)
    t.void_hand(NOW)  # which pauses the table
    assert t.status == "paused" and not t.closing["over"]
    host(t, "start")
    done = []

    def flip(t, now):
        if not done and not t.hand and not t.flip and t.status == "playing":
            host(t, "flip_start", now, amount=20)
            done.append(now)
    assert play_out(t, NOW, rng, flip) <= 5 and done
