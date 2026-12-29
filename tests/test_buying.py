"""What may be bought: the host's least and most, matching the largest stack, topping up by itself, and what a page sends along to another device."""
import json

import pytest

from poker.table import MOVE_SECONDS, NewTable, Refused, SeatRequest, Table, digest, parse
from test_flip_roll import view
from test_ledger import say
from test_server_helpers import Player, site
from test_table import NOW, STAKES, code, fold_out, host, make, person


def buy(t, p, amount, **f):
    """What became of it: the chips that came at once, "waits", "asked" or the error."""
    before = p.stack
    try:
        t.command(p.id, {"type": "rebuy", "amount": amount, **f}, NOW)
    except Refused as e:
        return e.code
    if p.rebuy:
        return "waits" if p.rebuy["approved"] else "asked"
    return p.stack - before


def stacks(t, *n):
    for p, x in zip(sorted(t.people.values(), key=lambda p: p.seat), n):
        host(t, "set_stack", person=p.id, stack=x)


def table(**over):
    t = make(3, **over)
    host(t, "settings", credit=1_000_000)
    return t


def whole(t):
    assert sum(p.stack + t.aside.get(p.id, 0) - p.bought_in for p in t.people.values()) == 0


@pytest.mark.parametrize("over, own, other, amount, result", [
    ({}, 0, 1000, 1, 1), ({}, 0, 1000, 9000, 9000),  # no limits: as ever
    ({"buy_min": 400}, 0, 1000, 399, "asked"), ({"buy_min": 400}, 0, 1000, 400, 400),
    ({"buy_min": 400}, 100, 1000, 1, 1),  # only when broke
    ({"buy_max": 2000}, 500, 1000, 1500, 1500), ({"buy_max": 2000}, 500, 1000, 1501, "asked"),
    ({"buy_max": 2000}, 500, 3000, 2500, 2500), ({"buy_max": 2000}, 500, 3000, 2501, "asked"),  # the largest stack lies above it
    ({"buy_max": 2000, "match": False}, 500, 3000, 1500, 1500), ({"buy_max": 2000, "match": False}, 500, 3000, 1501, "asked"),
    ({"buy_max": 2000}, 2000, 1000, 1, "buy_full"), ({"buy_max": 2000, "match": False}, 2500, 9000, 1, "buy_full"),
])
def test_buying_again(over, own, other, amount, result):
    t = table()
    host(t, "settings", **over)
    stacks(t, 1000, own, other)
    assert buy(t, person(t, 1), amount) == result
    whole(t)


def test_the_host_keeps_the_limits_too_and_may_still_give_anything_by_hand():
    t = table()
    host(t, "settings", buy_min=400, buy_max=2000, match=False)
    stacks(t, 0, 0, 1000)
    h, p = person(t, 0), person(t, 1)
    assert buy(t, h, 399) == buy(t, h, 2001) == "buy_range" and buy(t, h, 2000) == 2000
    for amount, outside in ((100, "below"), (5000, "above")):
        assert buy(t, p, amount) == "asked" and view(t)["rebuys"][0]["outside"] == outside
        host(t, "rebuy_answer", person=p.id, ok=True)
        assert p.stack == amount
        host(t, "set_stack", person=p.id, stack=0)
    whole(t)


def test_match():
    t = table()
    stacks(t, 500, 300, 1750)
    p, big = person(t, 1), person(t, 2)
    assert buy(t, p, 1450, match=True) == 1450 and p.stack == big.stack
    assert buy(t, p, 100, match=True) == buy(t, big, 100, match=True) == "no_match"
    stacks(t, 500, 300, 1000)
    assert buy(t, p, 1450, match=True) == 700  # less than the page said: the stack has changed
    stacks(t, 500, 300, 4000)
    assert buy(t, p, 1450, match=True) == 1450  # more is never bought than it said
    host(t, "settings", match=False)
    assert buy(t, p, 100, match=True) == "illegal"
    whole(t)


def test_match_needs_a_yes_like_any_other_and_the_host_reads_whom():
    t = make(3)
    stacks(t, 500, 300, 1750)
    p, big = person(t, 1), person(t, 2)
    assert buy(t, p, 1450, match=True) == "asked"
    r = view(t)["rebuys"][0]
    assert (r["match"], r["amount"], r["outside"]) == (big.id, 1450, None)
    host(t, "set_stack", person=big.id, stack=1000)
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert p.stack == 1000  # what it came to by then


def test_what_is_bought_during_a_hand_is_worked_out_when_it_ends():
    t = table()
    stacks(t, 500, 300, 1750)
    p, big = person(t, 1), person(t, 2)
    host(t, "start")
    gap = t._has(big) - t._has(p)
    assert buy(t, p, gap, match=True) == "waits" and p.stack == 300
    fold_out(t)
    assert p.rebuy is None and 0 < p.stack <= big.stack and view(t, p)["you"]["bought"]["why"] == "match"
    whole(t)


def test_nothing_is_added_to_who_has_won_enough_by_then():
    t = table()
    host(t, "settings", buy_max=1000, match=False)
    p = person(t, 1)
    stacks(t, 1000, 900, 1000)
    host(t, "start")
    assert buy(t, p, 100) == "waits"
    said = len(t.log)
    t.hand, hand = None, t.hand  # as if it were over, with a pot for them
    host(t, "set_stack", person=p.id, stack=1300)
    t._land_rebuy(p, NOW)
    t.hand = hand
    assert p.stack == 1300 and p.rebuy is None and view(t, p)["you"]["bought"] == {"number": 1, "why": "rebuy", "asked": 100, "amount": 0}
    assert not any("rebought" in str(x) for x in t.log[said:]) and all(view(t, q)["you"]["bought"] is None for q in t.people.values() if q is not p)


def test_too_little_for_somebody_who_went_broke_meanwhile_asks_the_host():
    t = table()
    host(t, "settings", buy_min=400)
    p = person(t, 1)
    host(t, "start")
    assert buy(t, p, 50) == "waits"
    t.hand, hand = None, t.hand
    host(t, "set_stack", person=p.id, stack=0)
    t._land_rebuy(p, NOW)
    t.hand = hand
    assert p.stack == 0 and p.rebuy and not p.rebuy["approved"]


def test_more_credit_does_not_pass_the_hosts_limits():
    t = make(3)
    host(t, "settings", buy_max=2000, match=False)
    a, b = person(t, 1), person(t, 2)
    assert buy(t, a, 1500) == buy(t, b, 1000) == "asked"
    host(t, "settings", credit=100_000)
    assert a.stack == 1000 and not a.rebuy["approved"] and b.stack == 2000


# --- sitting down ---

def test_a_new_table():
    new = lambda **f: parse(NewTable, {"title": "T", "name": "P", "stack": 1000, "pin": "123456", "stakes": STAKES, "games": ["nlhe"], **f})
    assert (new().buy_min, new().buy_max, new().match) == (0, 0, True) and new(buy_min=1000, buy_max=1000)
    for f in ({"buy_min": 1001}, {"buy_max": 999}, {"buy_min": 1200, "buy_max": 800}, {"buy_min": -1}):
        assert code(new, **f) == "invalid"


def test_asking_for_a_seat():
    t = make(2)
    host(t, "settings", buy_min=1500, buy_max=2500, match=False)
    for i, (stack, outside) in enumerate([(None, None), (1499, "below"), (1500, None), (2500, None), (2501, "above")], 10):
        t.request(digest(str(i)), parse(SeatRequest, {"name": f"G{i}", **({"stack": stack} if stack else {})}), None, NOW)  # a stranger is told nothing
        r = view(t)["requests"][-1]
        assert (r["stack"], r["outside"]) == (stack or 1500, outside)
        host(t, "decline", request=r["id"])
    t.request(digest("x"), parse(SeatRequest, {"name": "Gus", "stack": 100}), None, NOW)
    assert set(t.status_for(digest("y"), NOW)) == {"status", "title", "host", "watch"}
    host(t, "approve", request=view(t)["requests"][0]["id"])  # by hand anything goes
    assert t.person(digest("x")).stack == 100
    host(t, "settings", match=True)
    host(t, "set_stack", person=t.host, stack=4000)
    assert t._seat_outside(4000) is None and t._seat_outside(4001) == "above"


@pytest.mark.parametrize("stack", [100, 9000])
def test_coming_back_with_the_same_chips_is_always_fine(stack):
    t = make(3)
    p = person(t, 1)
    host(t, "set_stack", person=p.id, stack=stack)
    t.command(p.id, {"type": "leave"}, NOW)
    host(t, "settings", buy_min=400, buy_max=2000, match=False)
    t.request(digest("1"), parse(SeatRequest, {"name": "P1"}), None, NOW)
    r = view(t)["requests"][0]
    assert (r["stack"], r["outside"]) == (stack, None)
    host(t, "approve", request=r["id"])
    assert person(t, 1).stack == stack


def test_the_least_cannot_be_above_the_most():
    t = make(2)
    assert code(host, t, "settings", buy_min=500, buy_max=400) == "invalid"
    host(t, "settings", buy_max=400)
    assert code(host, t, "settings", buy_min=500) == "invalid"
    host(t, "start")
    host(t, "settings", buy_max=1000)
    host(t, "settings", buy_min=600)  # against what waits for the next hand
    assert code(host, t, "settings", buy_max=500) == "invalid" and t.buy_max == 400


def test_cents_and_a_restart():
    t = make(2)
    p = person(t, 1)
    host(t, "settings", buy_min=400, buy_max=2000)
    t.command(p.id, {"type": "top_up", "to": 900}, NOW)
    host(t, "settings", cents=True, stakes={"small_blind": 25, "big_blind": 50})
    assert (t.buy_min, t.buy_max, t.tops) == (40_000, 200_000, {p.id: {"to": 90_000}})
    state, hand = json.loads(json.dumps(t.dump()))
    back = Table.load(state, hand, t.clock, NOW)
    assert (back.buy_min, back.tops) == (40_000, t.tops)
    for k in ("buy_min", "buy_max", "match", "tops"):
        del state[k]
    old = Table.load(state, hand, t.clock, NOW)
    assert (old.buy_min, old.buy_max, old.match, old.tops) == (0, 0, True, {})


# --- topping up ---

def top(t, p, **f):
    t.command(p.id, {"type": "top_up", **f}, NOW)


@pytest.mark.parametrize("over, own, f, result", [
    ({}, 600, {"to": 1000}, 1000), ({}, 1000, {"to": 1000}, 1000), ({}, 1200, {"to": 1000}, 1200), ({}, 0, {"to": 1000}, 1000),
    ({}, 600, {"match": True}, 3000), ({}, 5000, {"match": True}, 5000), ({"match": False}, 600, {"to": 900}, 900),
    ({"buy_max": 800, "match": False}, 600, {"to": 1000}, 800), ({"buy_max": 800}, 600, {"match": True}, 3000),
    ({"buy_min": 700}, 0, {"to": 500}, 0), ({"buy_min": 700}, 100, {"to": 500}, 500),
])
def test_topping_up(over, own, f, result):
    t = table()
    host(t, "settings", **over)
    stacks(t, 1000, own, 3000)
    p = person(t, 1)
    top(t, p, **f)
    assert p.stack == result and not p.rebuy
    assert (view(t, p)["you"]["bought"] or {}).get("amount") == (result - own or None)
    whole(t)


@pytest.mark.parametrize("why", ["credit", "limit", "away", "out"])
def test_it_never_asks_and_buys_all_or_nothing(why):
    t = make(3)
    p = person(t, 1)
    host(t, "settings", credit=0 if why == "credit" else 100_000)
    host(t, "set_stack", person=p.id, stack=300)
    if why == "limit":
        t.command(p.id, {"type": "bankroll", "limit": 900}, NOW)
    if why == "away":
        t.set_online(p.id, False, NOW)
    if why == "out":
        t.command(p.id, {"type": "sit_out"}, NOW)
    top(t, p, to=1000)
    assert p.stack == 300 and p.rebuy is None and view(t)["rebuys"] == []


def test_it_happens_after_the_hand_and_only_then():
    t = table()
    p = person(t, 1)
    host(t, "start")
    host(t, "set_stack", person=p.id, stack=400)  # waits for the end of the hand
    top(t, p, to=1000)
    assert p.stack == 1000 and t.hand
    fold_out(t)
    assert p.stack == 1000 and view(t, p)["you"]["bought"] == {"number": 1, "why": "top_up", "asked": 600, "amount": 600}
    whole(t)
    top(t, p)
    host(t, "set_stack", person=p.id, stack=400)
    t._between(NOW)
    assert p.stack == 400 and view(t, p)["you"]["top_up"] is None


def test_only_they_know_that_they_top_up():
    t = table()
    p = person(t, 1)
    top(t, p, to=987)
    assert view(t, p)["you"]["top_up"] == {"to": 987, "match": False}
    assert all("987" not in json.dumps(view(t, q)) for q in t.people.values() if q is not p) and "987" not in json.dumps(t.public_view(NOW))
    assert code(top, t, p, to=5, match=True) == "invalid"
    host(t, "settings", match=False)
    assert code(top, t, p, match=True) == "illegal"
    t.command(p.id, {"type": "leave"}, NOW)
    assert t.tops == {} == t.bought


# --- how a page is set up goes along to the other device ---

PREFS = json.dumps({"v": 1, "look": {"cloth": "pond"}})


def test_it_comes_with_the_seat_once_and_is_kept_nowhere():
    t = make(3)
    p = person(t, 1)
    secret = t.command(p.id, {"type": "move", "prefs": PREFS}, NOW)["secret"]
    assert "pond" not in json.dumps([t.dump(), t.events, t.log, [view(t, q) for q in t.people.values()]])
    assert code(t.move_here, "wrong", digest("new"), NOW) == "not_found"
    assert t.move_here(secret, digest("new"), NOW) == PREFS and t.luggage == {}
    secret = t.command(p.id, {"type": "move"}, NOW)["secret"]
    assert t.move_here(secret, digest("newer"), NOW) is None


def test_it_is_gone_with_the_link():
    t = make(2)
    p = person(t, 1)
    t.command(p.id, {"type": "move", "prefs": PREFS}, NOW)
    t.command(p.id, {"type": "move"}, NOW)  # another link, and nothing with it
    assert t.luggage == {}
    t.command(p.id, {"type": "move", "prefs": PREFS}, NOW)
    t.tick(NOW + MOVE_SECONDS)
    assert t.luggage == {}
    assert code(t.command, p.id, {"type": "move", "prefs": "x" * 3001}, NOW) == code(t.command, p.id, {"type": "move", "prefs": {"a": 1}}, NOW) == "invalid"


def test_over_the_wire(tmp_path):
    with site(tmp_path / "p.db") as s:
        maya = Player(s, "Maya")
        maya.create()
        maya.open()
        reply = maya.send("move", prefs=PREFS)
        other = Player(s, "Maya")
        got = other.http("POST", f"/api/t/{maya.code}/move", {"secret": reply["secret"]}).json()
        assert got["prefs"] == PREFS and got["status"] == "member"


def test_a_no_to_chips_is_told_to_who_asked_and_to_nobody_else():
    t = make(3)
    p, other = person(t, 1), person(t, 2)
    say(t, p, "rebuy", amount=2000)
    host(t, "rebuy_answer", person=p.id, ok=False)
    assert view(t, p)["you"]["no_chips"] == {"amount": 2000, "by": None}
    assert all(view(t, q)["you"]["no_chips"] is None for q in (other, person(t, 0)))
    assert not any("said no" in str(view(t, q)) for q in (p, other))
    assert t.view_for(p.id, NOW + 61)["you"]["no_chips"] is None
    say(t, p, "rebuy", amount=500)
    assert view(t, p)["you"]["no_chips"] is None
    host(t, "cohost", person=other.id)
    say(t, other, "rebuy_answer", person=p.id, ok=False)
    assert view(t, p)["you"]["no_chips"] == {"amount": 500, "by": other.name}
    host(t, "set_stack", person=p.id, stack=700)
    assert view(t, p)["you"]["no_chips"] is None
