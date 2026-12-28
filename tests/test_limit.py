"""A stop loss: the host approves the most somebody may buy in all, and rebuys up to it need no second yes."""
import json

import pytest

from poker.table import Approve, SeatRequest, Table, parse
from test_flip_roll import view
from test_table import NOW, code, digest, fold_out, host, make


def guest(t, limit=None, answer=None, stack=1000):
    t.request(digest("g"), parse(SeatRequest, {"name": "Gus", "stack": stack, **({"limit": limit} if limit else {})}), None, NOW)
    r = view(t)["requests"][0]
    assert r["limit"] == limit
    host(t, "approve", request=r["id"], **(answer or {}))
    p = t.person(digest("g"))
    t.set_online(p.id, True, NOW)
    return p


def rebuy(t, p, amount, **f):
    t.command(p.id, {"type": "rebuy", "amount": amount, **f}, NOW)


def test_rebuys_up_to_the_limit_are_instant_and_no_further():
    t = make(3)
    p = guest(t, 3000)
    assert view(t, p)["you"]["limit"] == 3000 and "3000" not in json.dumps(view(t, next(x for x in t.people.values() if x.id not in (p.id, t.host))))
    rebuy(t, p, 1000)
    rebuy(t, p, 1000)
    assert (p.stack, p.bought_in, p.rebuy) == (3000, 3000, None)
    rebuy(t, p, 1)
    assert p.stack == 3000 and not p.rebuy["approved"]
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert p.stack == 3001 and p.limit == 3000


def test_during_a_hand_they_wait_for_its_end():
    t = make(2)
    p = guest(t, 5000)
    host(t, "start")
    t.tick(t.next_event(NOW) or NOW)
    rebuy(t, p, 500)
    assert p.rebuy["approved"] and p.stack == 1000
    fold_out(t)
    assert p.rebuy is None and p.bought_in == 1500


@pytest.mark.parametrize("answer, limit", [({}, 3000), ({"limit": 2000}, 2000), ({"limit": 1000}, None), ({"stack": 4000}, None)])
def test_the_host_has_the_last_word(answer, limit):
    assert guest(make(3), 3000, answer).limit == limit


def test_a_higher_limit_needs_the_host_and_a_lower_one_does_not():
    t = make(3)
    p = guest(t)
    rebuy(t, p, 100, limit=4000)
    assert not p.rebuy["approved"] and p.limit is None
    host(t, "rebuy_answer", person=p.id, ok=False)
    assert p.limit is None
    rebuy(t, p, 100, limit=4000)
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert (p.limit, p.stack) == (4000, 1100)
    rebuy(t, p, 100, limit=9000)
    assert not p.rebuy["approved"]
    t.command(p.id, {"type": "rebuy_cancel"}, NOW)
    rebuy(t, p, 100, limit=2000)
    assert (p.limit, p.stack) == (2000, 1200)
    rebuy(t, p, 900)
    assert not p.rebuy["approved"]


def test_it_is_kept_and_old_tables_load():
    t = make(3)
    p = guest(t, 3000)
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).people[p.id].limit == 3000
    for q in state["people"]:
        q.pop("limit")
    assert Table.load(state, hand, t.clock, NOW).people[p.id].limit is None


# --- the total bankroll by itself, without buying ---

def bankroll(t, p, limit, now=NOW):
    t.command(p.id, {"type": "bankroll", "limit": limit}, now)


def answer(t, p, limit, ok=True, by=None):
    t.command((by or t.people[t.host]).id, {"type": "bankroll_answer", "person": p.id, "ok": ok, "limit": limit}, NOW)


def test_lowering_and_taking_it_away_count_at_once_and_raising_asks():
    t = make(3)
    p = guest(t, 5000)
    bankroll(t, p, 3000)
    assert p.limit == 3000 and view(t)["bankrolls"] == []
    assert code(bankroll, t, p, 999) == "below_bought_in" and p.limit == 3000
    bankroll(t, p, 1000)
    assert p.limit == 1000  # exactly what is in: every rebuy asks
    rebuy(t, p, 1)
    assert not p.rebuy["approved"]
    t.command(p.id, {"type": "rebuy_cancel"}, NOW)
    bankroll(t, p, 4000)
    assert p.limit == 1000 and view(t)["bankrolls"] == view(t, p)["bankrolls"] == [{"person": p.id, "name": "Gus", "limit": 4000, "at": NOW * 1000}]
    answer(t, p, 4000)
    assert (p.limit, p.stack, p.bought_in, view(t)["bankrolls"]) == (4000, 1000, 1000, [])
    rebuy(t, p, 3000)
    assert p.stack == p.bought_in == 4000  # needs no second yes
    bankroll(t, p, None)
    assert p.limit is None
    rebuy(t, p, 1)
    assert not p.rebuy["approved"]


def test_a_no_changes_nothing_and_a_yes_is_for_the_number_that_was_seen():
    t = make(3)
    p = guest(t, 2000)
    bankroll(t, p, 3000)
    answer(t, p, 3000, ok=False)
    assert p.limit == 2000 and view(t)["bankrolls"] == [] and code(answer, t, p, 3000) == "no_request"
    bankroll(t, p, 3000)
    bankroll(t, p, 9000)
    assert [r["limit"] for r in view(t)["bankrolls"]] == [9000] and code(answer, t, p, 3000) == "no_request" and p.limit == 2000
    bankroll(t, p, 2000)  # taking it back is to say what it was
    assert view(t)["bankrolls"] == [] and p.limit == 2000


def test_who_sees_asks_and_answers():
    t = make(4)
    p, co, other = guest(t), *(q for q in t.people.values() if q.name in ("P1", "P2"))
    host(t, "cohost", person=co.id)
    bankroll(t, p, 7654321)
    assert "7654321" in json.dumps(view(t, co)) and "7654321" not in json.dumps(view(t, other))
    assert code(answer, t, p, 7654321, by=other) == code(answer, t, p, 7654321, by=p) == "forbidden"
    bankroll(t, co, 5000)
    assert code(answer, t, co, 5000, by=co) == "forbidden" and co.limit is None
    answer(t, p, 7654321, by=co)
    assert p.limit == 7654321 and "7654321" not in json.dumps(view(t, other))
    assert code(bankroll, t, t.people[t.host], 5000) == "forbidden"
    host(t, "transfer", person=co.id)  # a host needs none
    assert view(t, co)["bankrolls"] == []
    for bad in (0, -1, 1.5, "5", True, 10**8):
        assert code(bankroll, t, p, bad) == "invalid"
    assert code(t.command, p.id, {"type": "bankroll"}, NOW) == "invalid"


def test_together_with_a_rebuy_the_newer_word_counts():
    t = make(2)
    p = guest(t)
    host(t, "start")
    t.tick(t.next_event(NOW) or NOW)
    rebuy(t, p, 100, limit=5000)
    host(t, "rebuy_answer", person=p.id, ok=True)
    bankroll(t, p, 3000)  # less than the host agreed to a moment ago
    assert p.limit == 3000 and view(t)["bankrolls"] == []
    fold_out(t)
    assert (p.limit, p.bought_in) == (3000, 1100)
    bankroll(t, p, 6000)
    rebuy(t, p, 100, limit=8000)
    assert view(t)["bankrolls"] == [] and view(t)["rebuys"][0]["limit"] == 8000


def test_in_a_hand_after_a_restart_and_when_they_leave():
    t = make(3)
    p = guest(t, 2000)
    host(t, "start")
    t.tick(t.next_event(NOW) or NOW)
    chips = [(q.stack, q.bought_in) for q in t.people.values()]
    bankroll(t, p, 6000)
    state, hand = json.loads(json.dumps(t.dump()))
    t = Table.load(state, hand, t.clock, NOW)
    p = t.people[p.id]
    assert view(t)["bankrolls"][0]["limit"] == 6000 and [(q.stack, q.bought_in) for q in t.people.values()] == chips
    assert not any("6000" in line["text"] for line in t.log)
    old = {k: v for k, v in state.items() if k != "raises"}
    assert view(Table.load(old, hand, t.clock, NOW))["bankrolls"] == []
    t.command(p.id, {"type": "leave"}, NOW)
    assert t.raises == {} and code(answer, t, p, 6000) == "no_person"


def test_cents_come_in_while_it_waits():
    t = make(3)
    p, q = guest(t, 2000), next(x for x in t.people.values() if x.name == "P1")
    bankroll(t, p, 3000)
    rebuy(t, q, 500, limit=4000)
    host(t, "settings", cents=True, stakes={"small_blind": 50, "big_blind": 100})
    assert t.raises[p.id]["limit"] == 300_000 and q.rebuy["limit"] == 400_000 and p.limit == 200_000
