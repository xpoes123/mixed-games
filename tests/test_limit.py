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
