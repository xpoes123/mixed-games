"""How far somebody may buy in again: their own limit, which nobody gets past, and below it the credit line, up to which the host need not be asked."""
import json

import pytest

from poker.table import Refused, SeatRequest, Table, Wait, parse
from test_flip_roll import view
from test_table import NOW, code, digest, fold_out, host, make


def guest(t, limit=None, answer=None, stack=1000, asks=True):
    """With a limit they also ask to buy up to it without asking each time, unless `asks` is false."""
    t.request(digest("g"), parse(SeatRequest, {"name": "Gus", "stack": stack, **({"limit": limit, "ask": asks} if limit else {})}), None, NOW)
    r = view(t)["requests"][0]
    assert r["limit"] == limit and r["ask"] is bool(limit and asks)
    host(t, "approve", request=r["id"], **(answer or {}))
    p = t.person(digest("g"))
    t.set_online(p.id, True, NOW)
    return p


def rebuy(t, p, amount, **f):
    t.command(p.id, {"type": "rebuy", "amount": amount, **f}, NOW)


def ask(t, p, amount, **f):
    """What became of it: "yes" at once, "asked", or the error."""
    before = p.bought_in
    try:
        rebuy(t, p, amount, **f)
    except Refused as e:
        return e.code
    out = "yes" if p.bought_in == before + amount else "asked"
    if p.rebuy:
        t.command(p.id, {"type": "rebuy_cancel"}, NOW)
    return out


def test_rebuys_up_to_the_limit_are_instant_and_no_further():
    t = make(3)
    p = guest(t, 3000)
    assert view(t, p)["you"]["limit"] == 3000 and "3000" not in json.dumps(view(t, next(x for x in t.people.values() if x.id not in (p.id, t.host))))
    rebuy(t, p, 1000)
    rebuy(t, p, 1000)
    assert (p.stack, p.bought_in, p.rebuy) == (3000, 3000, None)
    assert ask(t, p, 1) == "own_limit" and p.stack == 3000


@pytest.mark.parametrize("limit, line, alone, amount, result", [  # everybody has bought in for 1000. The table in docs/SPEC.md
    (None, 0, None, 1, "asked"),
    (None, 3000, None, 2000, "yes"), (None, 3000, None, 2001, "asked"),
    (None, 0, 3000, 2000, "yes"), (None, 0, 3000, 2001, "asked"),
    (None, 3000, 5000, 4000, "yes"), (None, 3000, 5000, 4001, "asked"),
    (None, 5000, 3000, 4000, "yes"),  # whichever is more
    (2000, 0, None, 1000, "asked"), (2000, 0, None, 1001, "own_limit"),
    (2000, 3000, None, 1000, "yes"), (2000, 3000, None, 1001, "own_limit"),
    (2000, 0, 3000, 1000, "yes"), (2000, 0, 3000, 1001, "own_limit"),
    (5000, 3000, None, 2000, "yes"), (5000, 3000, None, 2001, "asked"), (5000, 3000, None, 4001, "own_limit"),
])
@pytest.mark.parametrize("unit", [1, 100])
def test_every_combination(limit, line, alone, amount, result, unit):
    t = make(3)
    p = guest(t)
    p.limit = limit
    host(t, "settings", credit=line)
    if alone:
        host(t, "credit", person=p.id, limit=alone)
    if unit == 100:
        host(t, "settings", cents=True, stakes={"small_blind": 50, "big_blind": 100})
        amount = amount * 100 if result == "yes" else (amount - 1) * 100 + 1  # one cent too many
        p.stack = p.bought_in = 100_000  # who has not played yet got the new usual stack
        assert t.credit == line * 100
    if (limit, line, alone) == (2000, 0, None) and result == "asked":
        amount = 1000 * unit
    assert ask(t, p, amount) == result
    assert all(x["net"] == 0 for x in view(t)["ledger"])


def test_the_host_never_asks_and_keeps_to_their_own_limit():
    t = make(2)
    h = t.people[t.host]
    assert view(t)["you"]["credit"] is None and ask(t, h, 50_000) == "yes"
    bankroll(t, h, 60_000)
    assert h.limit == 60_000 and t.raises == {}  # nobody to ask
    assert ask(t, h, 9000) == "yes" and ask(t, h, 1) == "own_limit"


def test_nobody_gets_past_their_own_limit_not_by_the_host_either():
    t = make(3)
    p = guest(t, stack=1000)
    bankroll(t, p, 2000)
    answer(t, p, 2000, ok=False)
    rebuy(t, p, 500)
    assert not p.rebuy["approved"]  # the no was only about asking
    assert code(host, t, "rebuy_answer", person=p.id, ok=True, amount=1001) == "own_limit" and p.rebuy
    assert code(bankroll, t, p, 1499) == "rebuy_waits" and p.limit == 2000
    host(t, "rebuy_answer", person=p.id, ok=True, amount=1000)
    assert p.bought_in == 2000
    t.request(digest("z"), parse(SeatRequest, {"name": "Zoe", "stack": 1000, "limit": 1500}), None, NOW)
    r = view(t)["requests"][0]
    assert code(host, t, "approve", request=r["id"], stack=1501) == "own_limit" and t.requests


def test_without_a_line_a_winner_who_came_back_asks_too():
    t = make(3)
    p = guest(t)
    p.bought_in, t.people[t.host].bought_in = -4000, t.people[t.host].bought_in + 5000  # left with more than they brought
    assert ask(t, p, 1) == "asked"
    rebuy(t, p, 1)
    host(t, "settings", title="Another name")
    assert not p.rebuy["approved"]
    host(t, "settings", credit=100)
    assert p.rebuy is None and p.bought_in == -3999


def test_two_at_once_and_what_the_line_lets_through():
    t = make(3)
    p, q = guest(t), next(x for x in t.people.values() if x.name == "P1")
    host(t, "settings", credit=2000)
    rebuy(t, p, 1000)
    assert p.bought_in == 2000 and ask(t, p, 1) == "asked"  # the first one counts already
    rebuy(t, p, 1500)
    assert code(rebuy, t, p, 10) == "rebuy_open"
    rebuy(t, q, 1500)
    assert [r["approved"] for r in view(t)["rebuys"]] == [False, False]
    host(t, "credit", person=q.id, limit=2500)  # covers what waits
    assert q.rebuy is None and q.bought_in == 2500 and p.rebuy
    host(t, "settings", credit=3500)
    assert p.rebuy is None and p.bought_in == 3500 and view(t)["rebuys"] == []
    host(t, "settings", credit=0)
    host(t, "credit", person=q.id, limit=None)
    assert ask(t, p, 1) == ask(t, q, 1) == "asked" and t.credits == {}


def test_in_a_hand_the_line_lets_through_and_the_chips_come_after_it():
    t = make(3)
    p = next(x for x in t.people.values() if x.name == "P1")
    host(t, "start")
    host(t, "settings", credit=2000)  # as every setting: from the next hand on
    rebuy(t, p, 1000)
    host(t, "credit", person=p.id, limit=2000)
    stack = p.stack
    assert p.rebuy["approved"] and p.bought_in == 1000
    fold_out(t)
    assert p.bought_in == 2000 and p.stack >= stack and t.credit == 2000


def test_with_a_line_a_limit_asks_nobody():
    t = make(3)
    host(t, "settings", credit=2000)
    p = guest(t, 5000)
    assert p.limit == 5000 and t.credits == {} and view(t, p)["you"]["credit"] == 2000
    bankroll(t, p, 9000)
    assert p.limit == 9000 and t.raises == {}
    assert ask(t, p, 1001, limit=8000, ask=True) == "asked" and p.limit == 8000 and t.credits == {}


def test_only_the_host_gives_it_and_only_the_two_see_it():
    t = make(4)
    p, co, other = guest(t), *(q for q in t.people.values() if q.name in ("P1", "P2"))
    host(t, "cohost", person=co.id)
    host(t, "credit", person=p.id, limit=7654321)
    assert "7654321" in json.dumps(view(t)) and view(t, p)["you"]["credit"] == 7654321
    assert not any("7654321" in json.dumps(view(t, q)) for q in (co, other))
    for q in (co, other, p):
        assert code(t.command, q.id, {"type": "credit", "person": p.id, "limit": 5}, NOW) == "forbidden"
    assert code(host, t, "credit", person=t.host, limit=5) == "invalid" and code(host, t, "credit", person="f" * 16, limit=5) == "no_person"
    for bad in (0, -1, 1.5, "5", True, 10**8):
        assert code(host, t, "credit", person=p.id, limit=bad) == "invalid"
    host(t, "transfer", person=p.id)
    assert view(t, p)["you"]["credit"] is None and code(host, t, "credit", person=p.id, limit=5) == "invalid"


def test_during_a_hand_they_wait_for_its_end():
    t = make(2)
    p = guest(t, 5000)
    host(t, "start")
    t.tick(t.next_event(NOW) or NOW)
    rebuy(t, p, 500)
    assert p.rebuy["approved"] and p.stack == 1000
    fold_out(t)
    assert p.rebuy is None and p.bought_in == 1500


@pytest.mark.parametrize("answer, free", [({}, 3000), ({"limit": 2000}, 2000), ({"limit": 1000}, 1000)])
def test_the_host_has_the_last_word_on_what_needs_no_asking(answer, free):
    t = make(3)
    p = guest(t, 3000, answer)
    assert (p.limit, view(t, p)["you"]["credit"]) == (3000, free)


def test_a_limit_counts_at_once_and_the_host_says_what_needs_no_asking():
    t = make(3)
    p = guest(t)
    rebuy(t, p, 100, limit=4000, ask=True)
    assert not p.rebuy["approved"] and p.limit == 4000
    host(t, "rebuy_answer", person=p.id, ok=False)
    assert p.limit == 4000 and t.credits == {}
    rebuy(t, p, 100, limit=4500, ask=True)
    host(t, "rebuy_answer", person=p.id, ok=True)
    assert (p.limit, p.stack, t.credits[p.id]) == (4500, 1100, 4500)
    rebuy(t, p, 100, limit=9000, ask=True)  # the chips are covered, the rest is asked
    assert (p.limit, p.stack) == (9000, 1200) and [r["limit"] for r in view(t)["bankrolls"]] == [9000]
    rebuy(t, p, 100, limit=2000)
    assert (p.limit, p.stack) == (2000, 1300) and view(t)["bankrolls"] == []
    assert ask(t, p, 701) == "own_limit" and ask(t, p, 700) == "yes"


def test_it_is_kept_and_old_tables_load():
    t = make(3)
    p = guest(t, 3000)
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).people[p.id].limit == 3000 and Table.load(state, hand, t.clock, NOW).credits == {p.id: 3000}
    old = {k: v for k, v in state.items() if k not in ("credit", "credits")}
    assert Table.load(old, hand, t.clock, NOW).credits == {p.id: 3000} and Table.load(old, hand, t.clock, NOW).credit == 0  # the host had agreed to it
    for q in state["people"]:
        q.pop("limit")
    assert Table.load(state, hand, t.clock, NOW).people[p.id].limit is None


# --- their own limit by itself, without buying ---

def bankroll(t, p, limit, now=NOW, asks=True):
    t.command(p.id, {"type": "bankroll", "limit": limit, **({"ask": True} if asks else {})}, now)


def answer(t, p, limit, ok=True, by=None):
    t.command((by or t.people[t.host]).id, {"type": "bankroll_answer", "person": p.id, "ok": ok, "limit": limit}, NOW)


def test_it_counts_at_once_and_more_than_was_agreed_asks():
    t = make(3)
    p = guest(t, 5000)
    bankroll(t, p, 3000)
    assert p.limit == 3000 and view(t)["bankrolls"] == []
    assert code(bankroll, t, p, 999) == "below_bought_in" and p.limit == 3000
    bankroll(t, p, 1000)
    assert p.limit == 1000 and ask(t, p, 1) == "own_limit"  # exactly what is in
    bankroll(t, p, 4000)
    assert p.limit == 4000 and view(t)["bankrolls"] == []  # agreed to before
    bankroll(t, p, 6000)
    assert p.limit == 6000 and view(t)["bankrolls"] == view(t, p)["bankrolls"] == [{"person": p.id, "name": "Gus", "limit": 6000, "at": NOW * 1000}]
    answer(t, p, 6000)
    assert (p.limit, p.stack, p.bought_in, view(t)["bankrolls"]) == (6000, 1000, 1000, [])
    rebuy(t, p, 5000)
    assert p.stack == p.bought_in == 6000  # needs no second yes
    bankroll(t, p, None)
    assert p.limit is None and ask(t, p, 1) == "asked"


def test_a_no_leaves_the_limit_and_a_yes_is_for_the_number_that_was_seen():
    t = make(3)
    p = guest(t, 2000)
    bankroll(t, p, 3000)
    answer(t, p, 3000, ok=False)
    assert p.limit == 3000 and t.credits[p.id] == 2000 and view(t)["bankrolls"] == [] and code(answer, t, p, 3000) == "no_request"
    bankroll(t, p, 4000)
    bankroll(t, p, 9000)
    assert [r["limit"] for r in view(t)["bankrolls"]] == [9000] and code(answer, t, p, 4000) == "no_request" and t.credits[p.id] == 2000
    bankroll(t, p, 9000, asks=False)  # taking the question back is to say the same without it
    assert view(t)["bankrolls"] == [] and p.limit == 9000


def test_who_sees_asks_and_answers():
    t = make(4)
    p, co, other = guest(t), *(q for q in t.people.values() if q.name in ("P1", "P2"))
    host(t, "cohost", person=co.id)
    bankroll(t, p, 7654321)
    assert "7654321" in json.dumps(view(t, co)) and "7654321" not in json.dumps(view(t, other))
    assert code(answer, t, p, 7654321, by=other) == code(answer, t, p, 7654321, by=p) == "forbidden"
    bankroll(t, co, 5000)
    assert code(answer, t, co, 5000, by=co) == "forbidden" and co.id not in t.credits
    answer(t, p, 7654321, by=co)
    assert t.credits[p.id] == 7654321 and "7654321" not in json.dumps(view(t, other))
    host(t, "transfer", person=co.id)  # a host asks nobody
    assert view(t, co)["bankrolls"] == []
    for bad in (0, -1, 1.5, "5", True, 10**8):
        assert code(bankroll, t, p, bad) == "invalid"
    assert code(t.command, p.id, {"type": "bankroll"}, NOW) == "invalid"


def test_together_with_a_rebuy_the_newer_word_counts():
    t = make(2)
    p = guest(t)
    host(t, "start")
    t.tick(t.next_event(NOW) or NOW)
    rebuy(t, p, 100, limit=5000, ask=True)
    host(t, "rebuy_answer", person=p.id, ok=True)
    bankroll(t, p, 3000)  # changed again before the chips are there
    assert p.limit == 3000 and view(t)["bankrolls"] == []
    fold_out(t)
    assert (p.limit, p.bought_in) == (3000, 1100)
    bankroll(t, p, 6000)
    rebuy(t, p, 4000, limit=8000, ask=True)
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
    rebuy(t, q, 500, limit=4000, ask=True)
    host(t, "settings", cents=True, stakes={"small_blind": 50, "big_blind": 100})
    assert t.raises[p.id]["limit"] == 300_000 and q.rebuy["limit"] == 400_000 and p.limit == 300_000 and t.credits == {p.id: 200_000}


# --- a limit only sets a limit. To be let up to it without asking is a question of its own ---

@pytest.mark.parametrize("how", ["seat", "watcher", "alone", "rebuy"])
@pytest.mark.parametrize("asks", [False, True])
def test_a_limit_asks_the_host_for_nothing_unless_they_say_so(how, asks):
    t, ask_ = make(3), {"ask": True} if asks else {}
    if how == "seat":
        p = guest(t, 3000, asks=asks)
    elif how == "watcher":
        t.request(digest("g"), parse(SeatRequest, {"name": "Gus", "watch": True}), None, NOW)
        host(t, "approve", request=view(t)["requests"][0]["id"])
        t.watch_command(t.watcher(digest("g")).id, {"type": "ask_seat", "limit": 3000, **ask_}, NOW)
        assert view(t)["requests"][0]["ask"] is asks
        host(t, "approve", request=view(t)["requests"][0]["id"])
        p = t.person(digest("g"))
    else:
        p = guest(t)
        if how == "alone":
            bankroll(t, p, 3000, asks=asks)
            assert [r["limit"] for r in view(t)["bankrolls"]] == [3000] * asks
            if asks:
                answer(t, p, 3000)
        else:
            rebuy(t, p, 1, limit=3000, **ask_)
            assert view(t)["rebuys"][0]["limit"] == (3000 if asks else None)
            host(t, "rebuy_answer", person=p.id, ok=True)
    assert p.limit == 3000 and t.credits == ({p.id: 3000} if asks else {}) and t.raises == {}
    assert ask(t, p, 1) == ("yes" if asks else "asked") and ask(t, p, 3000) == "own_limit"


def test_the_same_limit_can_ask_later_and_a_new_one_without_it_takes_the_question_back():
    t = make(3)
    p = guest(t)
    bankroll(t, p, 3000, asks=False)
    bankroll(t, p, 3000)
    assert [r["limit"] for r in view(t)["bankrolls"]] == [3000]
    bankroll(t, p, 2000, asks=False)
    assert view(t)["bankrolls"] == [] and p.limit == 2000 and t.credits == {}
    bankroll(t, p, None)  # no number, nothing to ask for
    assert view(t)["bankrolls"] == [] and p.limit is None


def test_what_the_host_has_granted_stays_when_only_the_limit_changes():
    t = make(3)
    p = guest(t, 3000)
    for limit in (5000, 2000, None, 3000):
        bankroll(t, p, limit, asks=False)
        assert t.credits == {p.id: 3000} and t.raises == {}
    assert ask(t, p, 2000) == "yes"


def test_the_host_may_give_a_line_of_their_own_to_who_did_not_ask():
    t = make(3)
    p = guest(t, 3000, {"limit": 2000}, asks=False)
    assert (p.limit, t.credits) == (3000, {p.id: 2000})


def test_requests_of_an_older_version():
    """Its form said nothing of asking, so what waits for an answer asks for no line. Who is on the wait list has the host's yes to it already."""
    t = make(3)
    t.request(digest("g"), parse(SeatRequest, {"name": "Gus", "limit": 3000, "ask": True}), None, NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    for r in state["requests"].values():
        del r["ask"]
    old = Table.load(state, hand, t.clock, NOW)
    r = view(old)["requests"][0]
    assert r["limit"] == 3000 and r["ask"] is False
    host(old, "approve", request=r["id"])
    p = old.person(digest("g"))
    assert p.limit == 3000 and old.credits == {}


def test_the_wait_list_keeps_the_question():
    for asks, older in ((True, False), (False, False), (True, True)):
        t = make(6)
        t.request(digest("g"), parse(SeatRequest, {"name": "Gus", "limit": 3000, "ask": asks}), None, NOW)
        host(t, "approve", request=view(t)["requests"][0]["id"])
        state, hand = json.loads(json.dumps(t.dump()))
        if older:
            [x.pop("ask") for x in state["waitlist"]]
        t = Table.load(state, hand, t.clock, NOW)
        host(t, "kick", person=next(x.id for x in t.people.values() if x.name == "P3"))
        t.tick(NOW)
        t.wait_says(digest("g"), Wait(do="sit"), NOW)
        p = t.person(digest("g"))
        assert p.limit == 3000 and t.credits == ({p.id: 3000} if asks else {})
