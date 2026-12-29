"""Money: every chip on the table is in someone's ledger line, and the lines always sum to zero."""
import json
import random
import subprocess
from functools import partial
from pathlib import Path

import pytest

from poker import table as mod
from poker.table import Clock, SeatRequest, Table, digest, parse
from conftest import enough
from test_server_helpers import Player, act, actor, join, site, table, wait_for
from test_table import NOW, add, code, fold_out, host, make, move, person


def say(t, p, type, now=NOW, **fields):
    return t.command(p.id, {"type": type, **fields}, now)


def view(t, p=None, now=NOW):
    return t.state_for(p.id if p else t.host, now)


def line(t, p):
    return next(x for x in view(t)["ledger"] if x["person"] == p.id)


def money(t, p):
    x = line(t, p)
    return x["bought_in"], x["stack"], x["net"]


def reload(t, now=NOW, forget=()):
    state, hand = json.loads(json.dumps(t.dump()))
    for k in forget:
        state.pop(k, None)
        for p in state["people"]:
            p.pop(k, None)
    u = Table.load(state, hand, t.clock, now)
    for p in u.people.values():
        if p.token:
            u.set_online(p.id, True, now)
    return u


def balanced(t):
    v = view(t)
    assert sum(x["net"] for x in v["ledger"]) == 0
    assert all(x["net"] == x["stack"] - x["bought_in"] and x["stack"] >= 0 for x in v["ledger"])
    here = {p["id"] for p in v["people"]}
    pot = (v["hand"]["pot"] if t.hand else 0) + sum(p["aside"] for p in (v["round"] or {"people": []})["people"])
    assert sum(p["stack"] for p in v["people"]) + pot == sum(x["stack"] for x in v["ledger"] if x["person"] in here)


# --- the ledger ---

def test_new_table():
    t = make(2)
    p = person(t, 1)
    assert view(t)["ledger"][1] == {"person": p.id, "name": "P1", "bought_in": 1000, "stack": 1000, "net": 0, "left": False}
    assert view(t, p)["ledger"] == view(t)["ledger"]


def test_bets_stay_in_your_line_until_the_hand_is_over():
    t = make(3)
    host(t, "start")
    p = t._actor()
    move(t, "raise", amount=300)
    assert money(t, p) == (1000, 1000, 0) and next(x for x in view(t)["people"] if x["id"] == p.id)["stack"] == 700
    fold_out(t)
    assert money(t, p) == (1000, 1015, 15)
    balanced(t)


def test_set_stack_is_written_to_bought_in():
    t = make(2)
    p = person(t, 1)
    host(t, "set_stack", person=p.id, stack=1500)
    assert money(t, p) == (1500, 1500, 0)
    host(t, "start")
    move(t, "fold")
    before = money(t, p)
    host(t, "set_stack", person=p.id, stack=0)
    assert money(t, p) == (before[0] - before[1], 0, before[2])
    t.tick(NOW + 6)
    balanced(t)


def test_set_stack_during_a_hand_reaches_the_ledger_when_it_does():
    t = make(2)
    host(t, "start")
    loser, winner = t._actor(), next(p for p in t.people.values() if p is not t._actor())
    host(t, "set_stack", person=loser.id, stack=2000)
    assert money(t, loser) == (1000, 1000, 0)
    fold_out(t)
    assert money(t, loser) == (2005, 2000, -5) and money(t, winner) == (1000, 1005, 5)


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_those_who_go_keep_their_line(how):
    t = make(3)
    p = person(t, 1)
    host(t, "set_stack", person=p.id, stack=700)
    say(t, p, "leave") if how == "leave" else host(t, "kick", person=p.id)
    x = line(t, p)
    assert (x["bought_in"], x["stack"], x["net"], x["left"], x["name"]) == (700, 700, 0, True, "P1")
    assert p.id not in {q["id"] for q in view(t)["people"]}
    assert line(reload(t), p) == x


def test_leaving_mid_hand_settles_when_the_hand_does():
    t = make(3)
    host(t, "start")
    p = t._actor()
    move(t, "raise", amount=300)
    host(t, "set_stack", person=p.id, stack=9000)  # these two never land
    say(t, p, "rebuy", amount=50)
    say(t, p, "leave")
    assert line(t, p)["left"] and money(t, p) == (1000, 1000, 0)
    assert view(t)["rebuys"] == [] and p.new_stack is None
    balanced(t)
    move(t, "call")
    move(t, "fold")
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert money(t, p) == (1000, 700, -300) and line(t, p)["left"]
    balanced(t)


def test_leaving_all_in_can_still_win():
    t = make(2)
    host(t, "start")
    p = person(t, 1)
    while t._actor() is not p:
        move(t, "call")
    move(t, "raise", amount=1000)
    say(t, p, "leave")
    move(t, "fold")
    assert money(t, p) == (1000, 1010, 10)
    balanced(t)


def test_cancelled_hand_returns_bets_and_delivers_chips():
    t = make(3)
    host(t, "start")
    p = t._actor()
    move(t, "raise", amount=300)
    say(t, p, "rebuy", amount=50)
    t.command(t.host, {"type": "rebuy_answer", "person": p.id, "ok": True}, NOW) if p.id != t.host else None
    t.void_hand(NOW)
    assert money(t, p) == (1050, 1050, 0)
    balanced(t)


def back(t, i, name, stack=1000, now=NOW, same=False):
    """Buys in anew, which the host has to allow for somebody who left with chips. `same`: with what they left with, as nobody has to allow."""
    t.request(digest(str(i)), parse(SeatRequest, {"name": name, "stack": stack}), None, now)
    old = view(t)["requests"][-1]["back"]
    if old and old["with"] and not old["waits"] and not same:
        host(t, "buy_in", now, request=list(t.requests)[-1], free=True)
    host(t, "approve", now, request=list(t.requests)[-1])
    return person(t, i)


def test_coming_back_goes_on_with_your_own_line():
    t = make(3)
    p = person(t, 1)
    p.stack, person(t, 2).stack = 400, 1600  # lost 600 to P2
    say(t, p, "leave")
    t = reload(t)
    p = back(t, 1, "p1", 1000)
    assert [x["person"] for x in view(t)["ledger"]].count(p.id) == 1 and len(view(t)["ledger"]) == 3
    assert money(t, p) == (1600, 1000, -600) and not line(t, p)["left"]
    balanced(t)


def test_coming_back_after_leaving_mid_hand():
    t = make(3)
    host(t, "start")
    p, i = t._actor(), next(i for i in range(3) if person(t, i) is t._actor())
    name = p.name
    if p.id == t.host:  # who would stay host without a seat
        host(t, "transfer", person=person(t, (i + 1) % 3).id)
    move(t, "raise", amount=300)
    say(t, p, "leave")
    fold_out(t)
    p = back(t, i, name, 500)
    assert money(t, p) == (485, 500, 15)
    balanced(t)


def test_another_name_in_the_same_browser_is_the_same_line():
    t = make(3)
    p = person(t, 1)
    p.stack, person(t, 2).stack = 1090, 910
    say(t, p, "leave")
    say(t, person(t, 2), "leave")
    t.request(digest("1"), parse(SeatRequest, {"name": "Stranger", "stack": 1200}), None, NOW)
    r = view(t)["requests"][0]
    assert r["back"] == {"bought_in": 1000, "stack": 1090, "with": 1090, "waits": False} and r["near"] == [] and "P1" not in json.dumps(r)
    host(t, "approve", request=r["id"], name="Renamed")  # what the host types makes no difference
    assert money(t, person(t, 1)) == (1000, 1090, 90)
    back(t, 7, "P2")  # a name proves nothing
    assert [(x["name"], x["left"]) for x in view(t)["ledger"]] == [("P0", False), ("Renamed", False), ("P2", False), ("P2", True)]
    assert "token" not in json.dumps(view(t)["ledger"]) and not any(digest(str(i)) in json.dumps(view(t)) for i in (1, 2, 7))
    balanced(t)


def test_the_table_is_not_told_that_a_browser_came_back():
    t = make(3)
    say(t, person(t, 1), "leave")
    back(t, 1, "Stranger")
    assert view(t)["log"][-1]["text"] == "Stranger joined with 1000"
    assert '"back"' not in json.dumps(view(t, person(t, 2))) and "merged" not in view(t, person(t, 2))


def test_ledger_is_bounded_and_still_sums_to_zero():
    t = make(2)
    for i in range(10, 10 + mod.MAX_GONE + 20):
        p = back(t, i, f"N{i}x")
        p.stack -= 7
        t.people[t.host].stack += 7
        say(t, p, "leave")
    v = view(t)["ledger"]
    assert len(v) == mod.MAX_GONE + 2 and [x["name"] for x in v if x["person"] == "earlier"] == ["Earlier players"]
    assert next(x["net"] for x in v if x["person"] == "earlier") == -7 * 21
    balanced(t)


# --- rebuys ---

def test_rebuy_is_asked_answered_and_lands():
    t = make(3)
    p = person(t, 1)
    say(t, p, "rebuy", NOW + 1, amount=500)
    want = {"person": p.id, "name": "P1", "amount": 500, "at": int((NOW + 1) * 1000), "approved": False, "limit": None, "match": None, "outside": None}
    assert view(t)["rebuys"] == view(t, p)["rebuys"] == [want] and view(t, person(t, 2))["rebuys"] == []
    assert p.stack == 1000 and code(say, t, p, "rebuy", amount=5) == "rebuy_open"
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert money(t, p) == (1500, 1500, 0) and view(t)["rebuys"] == [] and "P1 rebought 500" in view(t)["log"][-1]["text"]
    assert code(host, t, "rebuy_answer", person=p.id, ok=True) == "no_rebuy", "a double click pays once"
    assert p.stack == 1500


def test_host_may_change_the_amount_or_say_no():
    t = make(2)
    p = person(t, 1)
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=False)
    assert p.stack == 1000 and view(t, p)["rebuys"] == []
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=True, amount=200)
    assert p.stack == 1200


def test_cancel():
    t = make(2)
    p = person(t, 1)
    assert code(say, t, p, "rebuy_cancel") == "no_rebuy"
    say(t, p, "rebuy", amount=500)
    say(t, p, "rebuy_cancel")
    assert code(host, t, "rebuy_answer", person=p.id, ok=True) == "no_rebuy" and p.stack == 1000
    host(t, "start")
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=True)
    say(t, p, "rebuy_cancel")  # still possible until the chips arrive
    fold_out(t)
    assert line(t, p)["bought_in"] == 1000


def test_hosts_own_is_approved_at_once():
    t = make(2)
    h = t.people[t.host]
    say(t, h, "rebuy", amount=500)
    assert h.stack == 1500
    host(t, "start")
    say(t, h, "rebuy", amount=500)
    assert h.stack == 1500 and view(t)["rebuys"][0]["approved"]
    fold_out(t)
    assert line(t, h)["bought_in"] == 2000


def test_cohost_answers_others_but_never_their_own():
    t = make(3)
    co, p = person(t, 1), person(t, 2)
    host(t, "cohost", person=co.id)
    say(t, co, "rebuy", amount=500)
    say(t, p, "rebuy", amount=300)
    assert len(view(t, co)["rebuys"]) == 2 and not view(t, co)["rebuys"][0]["approved"]
    for ok in (True, False):
        assert code(say, t, co, "rebuy_answer", person=co.id, ok=ok) == "forbidden"
    assert code(say, t, p, "rebuy_answer", person=co.id, ok=True) == "forbidden"
    say(t, co, "rebuy_answer", person=p.id, ok=True)
    assert (co.stack, p.stack) == (1000, 1300)
    host(t, "rebuy_answer", person=co.id, ok=True)
    assert co.stack == 1500


def test_cohost_cannot_undo_an_approval():
    t = make(3)
    host(t, "cohost", person=person(t, 1).id)
    host(t, "start")
    host(t, "rebuy", amount=500)
    for ok in (True, False):
        assert code(say, t, person(t, 1), "rebuy_answer", person=t.host, ok=ok, amount=1) == "no_rebuy"
    assert view(t)["rebuys"][0]["amount"] == 500


def test_cohost_may_lower_an_amount_but_not_raise_it():
    t = make(3)
    co, p = person(t, 1), person(t, 2)
    host(t, "cohost", person=co.id)
    say(t, p, "rebuy", amount=300)
    assert code(say, t, co, "rebuy_answer", person=p.id, ok=True, amount=301) == "forbidden"
    assert p.stack == 1000 and view(t)["rebuys"][0]["amount"] == 300
    say(t, co, "rebuy_answer", person=p.id, ok=True, amount=299)
    assert p.stack == 1299
    say(t, p, "rebuy", amount=300)
    host(t, "rebuy_answer", person=p.id, ok=True, amount=5000)
    assert p.stack == 6299


@pytest.mark.parametrize("stack, lands", [(mod.MAX_CHIPS - 40, 40), (mod.MAX_CHIPS, 0)])
def test_a_rebuy_that_no_longer_fits_is_cut(stack, lands):
    t = make(2)
    p = person(t, 1)
    host(t, "start")
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=True)
    host(t, "set_stack", person=p.id, stack=stack)
    fold_out(t)
    assert p.stack == mod.MAX_CHIPS and p.rebuy is None
    assert ("P1 rebought 40" in json.dumps(view(t)["log"])) is (lands == 40) and "rebought 500" not in json.dumps(view(t)["log"])
    balanced(t)


def test_a_rebuy_never_takes_chips_from_someone_who_won_past_the_cap():
    t = make(2)
    p = person(t, 1)
    host(t, "start")
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=True)
    host(t, "pause")
    t.hand.stacks = lambda: {0: 0, 1: 2 * mod.MAX_CHIPS}
    p.bought_in, t.people[t.host].bought_in = mod.MAX_CHIPS, mod.MAX_CHIPS
    fold_out(t)
    assert p.stack == 2 * mod.MAX_CHIPS and p.rebuy is None
    balanced(t)


def test_a_new_host_can_answer_their_own_open_request():
    t = make(2)
    p = person(t, 1)
    say(t, p, "rebuy", amount=500)
    host(t, "transfer", person=p.id)
    assert p.stack == 1000
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert p.stack == 1500


def test_chips_wait_for_the_hand_even_for_those_not_in_it():
    t = make(2)
    host(t, "start")
    new, p = add(t, 2), person(t, 1)
    for q in (new, p):
        say(t, q, "rebuy", amount=500)
        host(t, "rebuy_answer", person=q.id, ok=True)
        assert money(t, q) == (1000, 1000, 0) and view(t, q)["rebuys"][0]["approved"]
    assert "rebought" not in json.dumps(view(t, new)["log"])
    t = reload(t)  # the approval outlives a restart
    new, p = person(t, 2), person(t, 1)
    fold_out(t)
    assert line(t, new)["bought_in"] == line(t, p)["bought_in"] == 1500 and view(t)["rebuys"] == []
    balanced(t)


def test_set_stack_and_rebuy_in_one_hand_both_count():
    t = make(2)
    p = person(t, 1)
    host(t, "start")
    say(t, p, "rebuy", amount=500)
    host(t, "rebuy_answer", person=p.id, ok=True)
    host(t, "set_stack", person=p.id, stack=2000)
    fold_out(t)
    assert p.stack == 2500
    balanced(t)


def test_too_many_chips():
    t = make(2)
    p = person(t, 1)
    assert code(say, t, p, "rebuy", amount=mod.MAX_CHIPS) == "too_many_chips"
    say(t, p, "rebuy", amount=500)
    assert code(host, t, "rebuy_answer", person=p.id, ok=True, amount=mod.MAX_CHIPS - 999) == "too_many_chips"
    assert view(t)["rebuys"][0]["amount"] == 500
    host(t, "rebuy_answer", person=p.id, ok=True, amount=mod.MAX_CHIPS - 1000)
    assert p.stack == mod.MAX_CHIPS


def test_requests_go_with_the_person():
    t = make(3)
    a, b = person(t, 1), person(t, 2)
    say(t, a, "rebuy", amount=500)
    say(t, a, "leave")
    say(t, b, "rebuy", amount=500)
    host(t, "kick", person=b.id)
    assert view(t)["rebuys"] == []
    assert code(host, t, "rebuy_answer", person=a.id, ok=True) == "no_person"
    a = back(t, 1, "P1")
    assert view(t, a)["rebuys"] == [] and code(host, t, "rebuy_answer", person=a.id, ok=True) == "no_rebuy"


def bust(t, timed_out=False, sit_out=False):
    """P1 loses everything, and nobody is ready to play on."""
    p = person(t, 1)
    while p.stack:
        if not t.hand:
            host(t, "set_stack", person=p.id, stack=5)  # small enough for the blinds to finish it
            t.next_at = None
            t._deal(NOW)
        while t.hand:
            move(t, "check" if t.hand.legal()["check"] else "call")
    p.timed_out = p.sitting_out = timed_out
    if sit_out:
        say(t, p, "sit_out")
    t.next_at = None
    return p


@pytest.mark.parametrize("state, dealt", [({}, True), ({"timed_out": True}, True), ({"sit_out": True}, False),
                                          ({"timed_out": True, "sit_out": True}, False)])
def test_broke_player_is_dealt_in_after_a_rebuy(state, dealt):
    t = make(2)
    t.status = "playing"
    p = bust(t, **state)
    say(t, p, "rebuy", amount=1000)
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert t.next_at == (t.own_until if dealt else None)
    t.tick(t.own_until)
    assert t._in_hand(p) is dealt


def test_topping_up_does_not_undo_a_time_out():
    t = make(2, Clock(turn=30, bank=0))
    host(t, "start")
    p = t._actor()
    t.tick(NOW + 30)
    assert p.sitting_out and p.stack
    host(t, "set_stack", person=p.id, stack=100)
    say(t, p, "rebuy", amount=5)
    if p.rebuy:
        host(t, "rebuy_answer", person=p.id, ok=True)
    assert p.stack == 105 and p.sitting_out


# --- tables stored before there was a ledger ---

@pytest.mark.parametrize("in_hand", [False, True])
def test_tables_from_the_version_before_still_load(in_hand):
    t = make(3)
    host(t, "start")
    if in_hand:
        move(t, "raise", amount=300)
    else:
        fold_out(t)
    t = reload(t, forget=("gone", "bought_in", "rebuy", "timed_out", "was"))
    v = view(t)
    assert len(v["ledger"]) == 3 and v["rebuys"] == [] and all(x["net"] == 0 for x in v["ledger"])
    balanced(t)
    if in_hand:
        fold_out(t)
        assert sorted(x["net"] for x in view(t)["ledger"]) == [-10, -5, 15]
    say(t, person(t, 1), "rebuy", amount=5)
    balanced(reload(t))


# --- everything at once ---

class Books:
    """Works out every ledger line again from outside, from the published hand results and what was approved."""

    def __init__(self, t):
        self.lines = {p.id: [p.stack, p.stack, False] for p in t.people.values()}  # bought in, stack, left
        self.hand = None

    def pay(self, pid, chips):
        self.lines[pid][0] += chips
        self.lines[pid][1] += chips

    def check(self, t, waiting):
        """waiting: person -> [new stack or None, approved rebuy], as it was before the step."""
        ids = [h["hand"] for h in t.history]
        # Two can end in one step: a resumed table deals at once, and the blinds may put everyone all in.
        for n, last in enumerate(t.history[ids.index(self.hand) + 1 if self.hand in ids else 0:]):
            self.hand = last["hand"]
            players = last["players"]
            rake = last.get("rake", 0)
            assert sum(s["stack"] for s in players) + rake == sum(self.lines[s["person"]][1] for s in players), "chips made or lost"
            if rake:
                self.lines["rake"] = [0, self.lines.get("rake", [0, 0])[1] + rake, True]
            for s in players:
                self.lines[s["person"]][1] = s["stack"]
            for pid, (stack, rebuy) in waiting.items() if not n else ():
                if t.people.get(pid) and t.people[pid].token:
                    if stack is not None:
                        self.pay(pid, stack - self.lines[pid][1])
                    self.pay(pid, rebuy)
        balanced(t)
        for p in t.people.values():
            if p.token:
                v = view(t, p)
                assert {x["person"]: [x["bought_in"], x["stack"], x["left"]] for x in v["ledger"]} == self.lines
                if p.id not in (t.host, t.cohost, t._stands_in(NOW)):
                    assert {r["person"] for r in v["rebuys"]} <= {p.id}


@pytest.mark.parametrize("seed", range(12))
def test_random_evenings(seed):
    rng = random.Random(seed)
    t = make(4, games=["nlhe", "plo"], rotate_every=2, run_twice="ask" if seed % 2 else "off", rake=(0, 5, 2.5)[seed % 3], rake_cap=(0, 40)[seed // 3 % 2])
    books, now, names, seen = Books(t), NOW, 100, set()
    gone = {}  # browser -> (name, person id) of those who left
    browsers = {person(t, i).id: (str(i), f"P{i}") for i in range(4)}
    hands = 0
    for step in range(1500):
        now += rng.choice([0, 0.5, 3])
        waiting = {p.id: [p.new_stack, p.rebuy["amount"] if p.rebuy and p.rebuy["approved"] else 0] for p in t.people.values()}
        here = [p for p in t.people.values() if p.token]
        p, amount = rng.choice(here), rng.choice([1, 7, 40, 300, 2500])
        was_playing, before = t.hand is not None, len(t.history) and t.history[-1]["hand"]
        what = rng.choices(["act", "tick", "timeout", "join", "go", "ask", "answer", "cancel", "set", "sit", "role", "pause", "restart"],
                           [60, 12, 1, 5, 2, 5, 6, 1, 1, 2, 1, 1, 3])[0]
        try:
            if what == "act" and t.asked:
                say(t, t.people[rng.choice(sorted(t.asked))], "run_twice", now, yes=rng.random() < 0.9)
            elif what == "act" and t.hand and t.hand.waiting:
                t.tick(now)
            elif what == "act" and t.hand:
                legal, actor_ = t.hand.legal(), t._actor()
                r = legal["raise"]
                choice = rng.choice(["fold", "quiet", "quiet", "quiet", "raise"])
                if choice == "raise" and r:
                    move(t, r["kind"], now, who=actor_, amount=rng.choice([r["min"], r["max"]]))
                elif choice == "fold" and legal["fold"]:
                    move(t, "fold", now, who=actor_)
                else:
                    move(t, "check" if legal["check"] else "call", now, who=actor_)
            elif what == "tick":
                now += 7
                t.tick(now)
            elif what == "timeout" and t.hand:
                now += 95
                t.tick(now)
            elif what == "join" and len(t.people) < 6:
                again = bool(gone) and rng.random() < 0.6
                if again:
                    browser = rng.choice(sorted(gone))
                    name, old = gone[browser]
                    if step % 3 == 0 and old not in t.people:  # else the lines become one when the hand ends: see test_people.py
                        names += 1
                        name = f"N{names}x"
                else:
                    names += 1
                    browser, name, old = str(names), f"N{names}x", None
                if w := t.watcher(digest(browser)):  # who got up as host, and may have given that away since
                    name = w.name
                    t.watch_command(w.id, {"type": "ask_seat", "stack": 500 + amount}, now)
                else:
                    t.request(digest(browser), parse(SeatRequest, {"name": name, "stack": 500 + amount}), None, now)
                if r := t._request_of(digest(browser)):  # another one may still wait from when the host could not say yes
                    host(t, "approve", now, request=r["id"])
                new = person(t, browser)
                t.set_online(new.id, True, now)
                was = books.lines.pop(old) if old else [0, 0, False]
                books.lines[new.id] = [was[0] - was[1] + new.stack, new.stack, False]
                browsers[new.id] = browser, name
                gone.pop(browser, None)
            elif what == "go" and len(here) > 1:
                browser, name = browsers[p.id]
                if p.id != t.host and rng.random() < 0.3:
                    host(t, "kick", now, person=p.id)
                    t.declined.clear()
                else:
                    say(t, p, "leave", now)
                books.lines[p.id][2] = True
                gone[browser] = name, p.id
            elif what == "ask":
                say(t, p, "rebuy", now, amount=amount)
                if p.id == t.host and not was_playing:
                    books.pay(p.id, amount)
            elif what == "answer" and any(q.rebuy for q in here):
                q = rng.choice([q for q in here if q.rebuy])
                ok, by = rng.random() < 0.8, t.people.get(t.cohost or t.host)
                paid = amount if rng.random() < 0.3 else q.rebuy["amount"]
                (partial(say, t, by) if by else partial(host, t))("rebuy_answer", now, person=q.id, ok=ok, amount=paid)
                if ok and not was_playing:
                    books.pay(q.id, paid)
            elif what == "cancel":
                say(t, p, "rebuy_cancel", now)
            elif what == "set":
                host(t, "set_stack", now, person=p.id, stack=amount)
                if p.new_stack is None:
                    books.pay(p.id, amount - books.lines[p.id][1])
            elif what == "sit":
                say(t, p, rng.choice(["sit_in", "sit_in", "sit_out"]), now)
            elif what == "role" and len(here) > 1:
                host(t, rng.choice(["cohost", "transfer"]), now, person=p.id)
            elif what == "pause":
                host(t, "pause", now)
            elif what == "restart":
                t = reload(t, now)
            if t.status != "playing" and rng.random() < 0.3:
                host(t, "start", now)
        except mod.Refused as e:
            seen.add(e.code)
        books.check(t, waiting)
        if t.history and t.history[-1]["hand"] != before:
            hands += 1
    enough(hands > 25, (hands, "hands"))
    assert seen <= {"rebuy_open", "no_rebuy", "forbidden", "need_players", "name_taken", "invalid"}, seen


# --- over the wire ---

def test_who_sees_what_and_restart(tmp_path):
    db = tmp_path / "p.db"
    with site(db, clock=Clock(between_hands=30)) as s:
        maya, leo, priya, sam = table(s, 4)
        maya.do("cohost", person=sam.id)
        pending = Player(s, "Pen")
        pending.ask(maya.code)
        maya.do("start")
        actor([maya, leo, priya, sam])
        n = len(priya.states)
        leo.do("rebuy", amount=777)
        for p in (maya, sam, leo):
            assert p.wait(lambda st: st["rebuys"])["rebuys"][0]["amount"] == 777
        maya.do("rebuy_answer", person=leo.id, ok=True)
        assert leo.wait(lambda st: st["rebuys"][0]["approved"])
        priya.do("chat", text="x")  # something she does see, so that anything sent before it has arrived
        priya.wait(lambda st: st["chat"])
        assert len(priya.states) == n + 1 and "777" not in "".join(json.dumps(st["rebuys"]) + json.dumps([e["text"] for e in st["log"]]) for st in priya.states)
        assert set(pending.status().json()) == {"status", "title", "host", "watch"}
        cookies, room, leo_id = [p.cookie for p in (maya, leo, priya, sam)], maya.code, leo.id
        for p in (maya, leo, priya, sam):
            p.close()
    with site(db, clock=Clock(between_hands=30)) as s:
        players = [Player(s, cookie=c) for c in cookies]
        for p in players:
            p.open(room)
        assert players[1].state["rebuys"][0]["approved"]
        while not players[0].state["hand"]["done"]:
            p = actor(players)
            assert "error" not in act(p, "fold")
            wait_for(lambda: len({(q.state["hand"]["turn"], q.state["hand"]["done"]) for q in players}) == 1 and "legal" not in p.state)
        x = next(x for x in players[2].state["ledger"] if x["person"] == leo_id)
        assert x["bought_in"] == 1777 and sum(x["net"] for x in players[2].state["ledger"]) == 0
        assert players[1].state["rebuys"] == []


def test_double_click_on_approve_pays_once(tmp_path):
    with site(tmp_path / "p.db") as s:
        maya, leo = table(s, 2)
        leo.do("rebuy", amount=500)
        ids = [maya.post("rebuy_answer", person=leo.id, ok=True) for _ in range(5)]
        answers = [wait_for(lambda i=i: maya.replies.get(i)) for i in ids]
        assert [a.get("error") for a in answers] == [None] + ["no_rebuy"] * 4
        assert leo.wait(lambda st: not st["rebuys"])["ledger"][1]["stack"] == 1500


def test_the_total_under_the_ledger():
    """What those who left took with them is in the total, but not on the table. Nor is the rake."""
    lines = [{"bought_in": 1000, "stack": 1500, "net": 500, "left": False}, {"bought_in": 2000, "stack": 900, "net": -1100, "left": False},
             {"bought_in": 500, "stack": 1000, "net": 500, "left": True}, {"bought_in": 0, "stack": 100, "net": 100, "left": True}]
    code = f"const m=await import({json.dumps(str(Path(mod.__file__).parent / 'static/money.js'))});console.log(JSON.stringify(m.ledgerSum({json.dumps(lines)})))"
    said = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60, check=True).stdout
    assert json.loads(said) == {"bought": 3500, "stack": 3500, "net": 0, "table": 2400}
