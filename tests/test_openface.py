"""Open-face matches beside the poker game: who is asked and told what, the stop loss, the money, and people who go. The hands themselves are in test_ofc.py."""
import json
import re
import random
import re

import pytest

from poker import bots, openface
from poker.craps import FUND
from poker.ofc import Deal, compare, royalty, score
from poker.openface import AGAIN, ANSWER, EACH, WORST, floor
from poker.table import MAX_CHIPS, Clock, NewTable, SeatRequest, Table, digest, parse
from test_flip_roll import send, view
from test_gamelog import cards_in, check_fields, replay
from test_ledger import back, balanced, reload
from test_table import NOW, STAKES, code, host, make, person

TERMS = {"point": 5, "stop": 100, "jokers": False}


def ids(t, *n):
    return [person(t, i).id for i in n]


def ask(t, by=0, to=(1,), now=NOW, **terms):
    send(t, person(t, by), "openface_ask", now, to=ids(t, *to), terms={**TERMS, **terms})
    return t.openface_game["asks"][-1]["id"]


def yes(t, i, a=None, now=NOW, ok=True):
    send(t, person(t, i), "openface_answer", now, ask=a or view(t, person(t, i), now)["you"]["openface"]["asks"][0]["ask"], ok=ok)


def match(t, by=0, to=(1,), now=NOW, **terms):
    a = ask(t, by, to, now, **terms)
    for i in to:
        yes(t, i, a, now)
    return t.openface_game["matches"][-1]["id"]


def m_of(t, i=-1):
    return t.openface_game["matches"][i]


def shown(t, i, now=NOW):
    v = view(t, person(t, i), now)
    return next(m for m in v["openface"]["matches"] if m["match"] == v["you"]["openface"]["match"])


def step(t, now=NOW, rng=random):
    """Whoever must, sets cards."""
    m = m_of(t)
    pid = next(iter(m["until"]))
    p = t.people[pid]
    v = next(x for x in t.view_for(pid, now)["openface"]["matches"] if x["match"] == m["id"])
    move = bots.ofc_set({"ofc": v["hand"], "you": {"seat": m["people"].index(pid)}}, rng, 2)
    move.pop("type")
    send(t, p, "openface_set", now, match=m["id"], **move)


def play(t, now=NOW, rng=random):
    """The hand that runs, to its end. If none does: the next one first."""
    if m_of(t)["next"]:
        now = m_of(t)["next"]
        t.tick(now)
    n = m_of(t)["number"]
    while m_of(t)["deal"] and m_of(t)["number"] == n:
        step(t, now, rng)
    return now


def rig(t, points):
    """The hand that runs ends with these points, in the order of the people. The last cards are still set."""
    now, real = play_but_last(t), Deal.points
    Deal.points = lambda d: {s: points[s] for s in d.players}
    try:
        while m_of(t)["deal"]:
            step(t, now)
    finally:
        Deal.points = real
    return now


def play_but_last(t, now=NOW):
    if m_of(t)["next"]:
        m_of(t)["fantasy"].clear()  # there all 13 cards are set in one step, which can be the last one
        now = m_of(t)["next"]
        t.tick(now)
    while sum(len(r) for b in m_of(t)["deal"]["ofc"]["boards"] for r in b[1]["rows"]) + 2 < 13 * len(m_of(t)["people"]):
        step(t, now)
    return now


def lines(t):
    return {x["person"]: x for x in view(t)["ledger"]}


# --- asking ---

def test_both_see_the_terms_and_a_yes_deals():
    t = make(3)
    a = ask(t, jokers=True)
    mine, theirs, other = (view(t, person(t, i))["you"]["openface"] for i in range(3))
    want = {"ask": a, "by": {"person": person(t, 0).id, "name": "P0"}, "to": [{"person": person(t, 1).id, "name": "P1"}], "yes": [], "point": 5, "stop": 100, "jokers": True, "match": None,
            "until": int((NOW + ANSWER) * 1000)}
    assert mine["sent"] == theirs["asks"][0] == want and not mine["asks"] and theirs["sent"] is None and not other["asks"] and other["sent"] is None
    assert view(t, person(t, 2))["openface"] is None, "nobody else hears of a challenge"
    yes(t, 1)
    m = shown(t, 1)
    assert m["running"] and [p["name"] for p in m["people"]] == ["P0", "P1"] and m["hand"]["jokers"] and (m["point"], m["stop"]) == (5, 100)
    assert code(send, t, person(t, 0), "openface_ask", to=ids(t, 2), terms=TERMS) == "face_busy"
    assert code(send, t, person(t, 2), "openface_ask", to=ids(t, 1), terms=TERMS) == "face_taken"
    assert "play open-face beside the game, 5 a point" in t.log[-1]["text"]


@pytest.mark.parametrize("how", ["no", "nothing"])
def test_after_a_no_the_same_person_cannot_ask_again_for_five_minutes(how):
    t, now = make(3), NOW
    a = ask(t)
    if how == "no":
        yes(t, 1, a, ok=False)
    else:
        now = NOW + ANSWER
        assert t.next_event(NOW) <= now
        t.tick(now)
    assert view(t, person(t, 0), now)["you"]["openface"]["sent"] is None and view(t, person(t, 0), now)["you"]["openface"]["wait"] == [{"person": person(t, 1).id, "until": int((now + AGAIN) * 1000)}]
    assert code(ask, t, 0, (1,), now + AGAIN - 1) == "face_wait"
    b = ask(t, 0, (2,), now)  # somebody else
    assert code(ask, t, 0, (1,), now) == "face_busy"  # one at a time
    ask(t, 1, (0,), now)  # and the other way round
    send(t, person(t, 0), "openface_cancel", now, ask=b)
    ask(t, 0, (1,), now + AGAIN)


def test_a_limit_that_is_too_small_is_told_to_its_owner_alone():
    t = make(2)
    p, q = person(t, 0), person(t, 1)
    q.limit = q.bought_in + 499
    before = view(t, p)["you"]["openface"], view(t, p)["people"]
    a = ask(t)
    assert code(yes, t, 1, a) == "own_limit" and view(t, q)["you"]["openface"]["left"] == 499
    v = view(t, p)
    assert v["you"]["openface"]["sent"]["yes"] == [] and v["people"] == before[1] and not re.search(r"\b499\b", json.dumps(v))  # an id may have these three in it
    yes(t, 1, a, ok=False)  # which looks like any other no
    p.limit = p.bought_in + 499
    assert code(ask, t, 0, (1,), NOW + AGAIN) == "own_limit"
    p.limit = q.limit = p.bought_in + 500
    match(t, 1, (0,), NOW + AGAIN)


def test_what_is_held_cannot_be_a_rebuy_too():
    t = make(3)
    p, q = person(t, 0), person(t, 1)
    p.limit = q.limit = 1600
    a = ask(t)
    assert t._held(p) == 500 and t._held(q) == 0 and t._purse(p) == 100
    assert code(send, t, p, "bankroll", limit=1499) == "limit_in_play"
    yes(t, 1, a)
    assert t._held(p) == t._held(q) == 500 and code(send, t, q, "rebuy", amount=101) == "own_limit"
    rig(t, (30, -30))
    assert (t._held(p), t._held(q), p.bought_in, q.bought_in) == (650, 350, 850, 1150), "what is held and the line come to the same all the time"
    assert t._purse(p) == t._purse(q) == 100
    balanced(t)


def test_a_match_a_card_a_colour_and_craps_stand_on_one_limit():
    """What one of them binds the others cannot have, whichever comes first."""
    def begin():
        t = make(3, red_black=True, red_black_amount=10)
        host(t, "start")
        p, q = person(t, 0), person(t, 1)
        send(t, q, "sell", NOW, hand=t.hand_id, card=None, amount=5)
        return t, p, q, lambda: send(t, p, "sell_pay", NOW, hand=t.hand_id, person=q.id, n=1), lambda: send(t, p, "red_black", NOW, hand=t.hand_id, colour="red")

    t, p, q, buy, pick = begin()
    p.limit = p.bought_in + 504
    match(t)
    assert t._surely(p) == 4 and code(buy) == "own_limit" and code(pick) == "illegal" and view(t, p)["sells"][0]["pay"] is False
    p.limit += 1
    buy()
    assert t._surely(p) == 0 and code(pick) == "illegal"
    t, p, q, buy, pick = begin()
    p.limit = p.bought_in + 514
    buy(), pick()
    assert t._purse(p) == 499 and code(ask, t) == "own_limit"
    p.limit += 1
    ask(t)
    assert t._surely(p) == 0
    balanced(t)
    # A bet at craps comes out of the same bankroll, and so does what its bank puts up.
    t, p, q, buy, pick = begin()
    t.craps, t.online = True, set(t.people)
    send(t, q, "craps_open", NOW, max_bet=20)
    g = t.craps_game
    def stake(amount):
        send(t, p, "craps_bet", NOW, game=g["id"], roll=t.craps_game["roll"], bet="pass", number=None, amount=amount)
    p.limit = p.bought_in + 24
    buy(), pick()
    assert t._purse(p) == 9 and code(stake, 10) == "own_limit"
    stake(9)
    assert t._surely(p) == t._purse(p) == 0
    t, p, q, buy, pick = begin()
    t.craps, t.online = True, set(t.people)
    send(t, q, "craps_open", NOW, max_bet=20)
    g = t.craps_game
    p.limit = p.bought_in + 24
    stake(20)
    assert t._surely(p) == 4 and code(buy) == "own_limit" and code(pick) == "illegal" and code(ask, t) == "own_limit"


def test_the_host_can_turn_it_off_and_practice_has_none():
    t = make(3)
    match(t)
    host(t, "settings", openface=False)
    v = view(t, person(t, 0))
    assert not v["you"]["openface"]["open"] and shown(t, 1)["running"], "the hand that runs is played"
    play(t)
    assert m_of(t)["over"]["why"] == "off" and view(t)["you"]["openface"] is None and "openface_ask" not in view(t)["you"]["can"]
    assert code(ask, t, 2, (0,)) == "illegal"
    balanced(t)
    u = make(2, openface=False)
    v = view(u)
    assert v["openface"] is None and v["you"]["openface"] is None and v["table"]["openface"] is False and not [k for k in v["you"]["can"] if k.startswith("openface")]
    w = Table.create(parse(NewTable, {"title": "T", "name": "P0", "stack": 1000, "pin": "123456", "stakes": STAKES, "games": ["nlhe"]}), None, digest("0"), Clock(), NOW, bots=["A", "B"])
    assert view(w)["you"]["openface"] is None


# --- the money ---

def test_the_most_one_hand_can_cost():
    """Front three aces, middle a royal flush and back one too, against nothing: no hand brings more."""
    x = score([["Ad", "As", "X2"], ["Th", "Jh", "Qh", "Kh", "Ah"], ["Tc", "Jc", "Qc", "Kc", "Ac"]])
    none = score([["2h", "3d", "4s"], ["2c", "3h", "5d", "7s", "8c"], ["6h", "4d", "9s", "Td", "8h"]])
    assert not x.foul and compare(x, none)["points"] == EACH == 103 and WORST == 2 * EACH
    assert 6 + max(royalty(0, (k, r)) for k in (0, 1, 3) for r in range(2, 15)) + max(royalty(1, (k, 14)) for k in range(9)) + max(royalty(2, (k, 14)) for k in range(9)) == EACH


def test_the_last_hand_is_paid_in_full_past_the_stop_and_past_the_limit():
    t = make(3)
    p, q = person(t, 0), person(t, 1)
    p.limit = q.limit = 1500
    match(t)
    now = rig(t, (-95, 95))
    assert not m_of(t)["over"] and m_of(t)["next"]
    rig(t, (-30, 30))
    m = m_of(t)
    assert m["over"]["why"] == "stop" and m["over"]["by"] == p.id and m["net"][p.id] == -625
    assert p.bought_in == 1625 > p.limit and q.bought_in == 375 and t._held(p) == t._held(q) == 0 and t._bankroll_left(p) == 0
    assert m["next"] is None and t._openface_due() is None
    row = lines(t)[p.id]
    assert (row["net"], row["beside"]) == (-625, {"openface": -625}) and p.stack == 1000
    balanced(t)
    ledger, wrong = replay(t.events)
    assert not wrong and {x["person"]: x["net"] for x in ledger} == {k: x["net"] for k, x in lines(t).items()}
    check_fields(t.events)


def test_exactly_the_stop_ends_it_and_fantasyland_is_no_reason_to_go_on():
    t = make(2)
    match(t)
    rig(t, (99, -99))
    assert not m_of(t)["over"]
    rig(t, (1, -1))
    assert m_of(t)["over"]["why"] == "stop" and m_of(t)["fantasy"] == {}


def test_the_highest_stakes_do_not_overflow():
    t = make(3)
    stop = 1000
    top = MAX_CHIPS // (stop + WORST)
    assert code(ask, t, point=top + 1, stop=stop) == "illegal"
    match(t, 0, (1, 2), point=top, stop=stop)
    rig(t, (-(stop - 1), stop - 1, 0))
    rig(t, (-WORST, EACH, EACH))
    assert m_of(t)["over"] and floor(stop, top) < -m_of(t)["net"][person(t, 0).id] <= MAX_CHIPS
    balanced(reload(t))


def test_three_play_and_it_ends_for_all():
    t = make(4)
    a = ask(t, 0, (1, 2))
    yes(t, 1, a)
    assert not t.openface_game["matches"] and view(t)["you"]["openface"]["sent"]["yes"] == [person(t, 1).id] and t._held(person(t, 1)) == 500
    yes(t, 2, a)
    rig(t, (150, -100, -50))
    assert m_of(t)["over"]["by"] == person(t, 1).id and [t._held(p) for p in t.people.values()] == [0] * 4
    balanced(t)


def test_random_matches_add_up():
    rng = random.Random(5)
    for jokers in (False, True):
        t = make(3)
        match(t, 0, (1, 2), jokers=jokers, stop=40)
        now, most = NOW, 0
        while not m_of(t)["over"] and m_of(t)["number"] < 12:
            now = play(t, now, rng)
            balanced(t)
            assert sum(m_of(t)["net"].values()) == sum(m_of(t)["points"].values()) == 0
        assert not replay(t.events)[1] and not cards_in(json.dumps(t.events))
        check_fields(t.events)


# --- beside the poker game ---

def test_neither_game_waits_for_the_other():
    t = make(3)
    host(t, "start")
    hand, turn = t.hand, t.hand.to_act
    match(t)
    play(t)
    assert t.hand is hand and t.hand.to_act == turn and [p.stack for p in t.people.values()] == [1000] * 3
    v = view(t, person(t, 0))
    assert v["hand"] and all(c.get("card") for p in v["hand"]["players"] if p["seat"] == 0 for c in p["cards"]), "their own cards at the table are still theirs to see"
    assert v["openface"]["matches"][0]["hand"]["phase"] == "done"
    balanced(t)


def test_several_matches_at_once():
    t = make(4)
    a, b = match(t, 0, (1,)), match(t, 2, (3,), point=7)
    assert a != b and [shown(t, i)["match"] for i in range(4)] == [a, a, b, b]
    v = view(t, person(t, 2))["openface"]["matches"]
    assert v[0]["hand"]["mine"] is None and v[1]["hand"]["mine"]
    x = person(t, 2)
    move = {"front": [0], "middle": [1, 2], "back": [3, 4], "round": 1}
    assert code(send, t, x, "openface_set", match=a, hand=v[0]["hand"]["hand"], **move) == "stale"
    assert code(send, t, x, "openface_leave", match=a, on=True) == "stale"


def test_the_clock_sets_and_who_never_answers_is_out():
    t, now = make(2), NOW
    match(t)
    quiet = person(t, 1).id
    while not m_of(t)["over"]:
        if quiet in m_of(t)["until"]:
            due = m_of(t)["until"][quiet]
            assert due - now <= (t.clock.match + 2 if quiet not in m_of(t)["slow"] else openface.SLOW)
            now = due
            t.tick(now)
        else:
            step(t, now)
    assert m_of(t)["number"] == 1 and (m_of(t)["over"]["why"], m_of(t)["over"]["by"]) == ("away", quiet)
    balanced(t)


def test_a_fault_ends_the_match_and_not_the_poker_hand(monkeypatch):
    t = make(3)
    host(t, "start")
    match(t)
    monkeypatch.setattr(t, "_face_auto", lambda *a: 1 / 0)
    now = next(iter(m_of(t)["until"].values()))
    t._beside_step(now)
    assert m_of(t)["over"]["why"] == "fault" and t.hand and not t.openface_now and t._held(person(t, 0)) == 0


# --- joining and leaving ---

def test_a_third_joins_when_both_agree():
    t = make(4)
    m = match(t)
    for i in (2, 3):
        send(t, person(t, i), "openface_ask", match=m)
    assert [len(view(t, person(t, i))["you"]["openface"]["asks"]) for i in (0, 1)] == [2, 2] and t._held(person(t, 2)) == 500
    a = t.openface_game["asks"][0]["id"]
    yes(t, 0, a)
    yes(t, 1, a)
    assert shown(t, 2)["joining"] == [{"person": person(t, 2).id, "name": "P2"}] and not t.openface_game["asks"], "full, so the other wish is off"
    assert t._held(person(t, 2)) == 500 and t._held(person(t, 3)) == 0
    play(t)
    t.tick(m_of(t)["next"])
    assert [p["name"] for p in shown(t, 2)["people"]] == ["P0", "P1", "P2"] and len(shown(t, 2)["hand"]["players"]) == 3
    balanced(t)


def test_leave_after_this_hand():
    t = make(3)
    m = match(t, 0, (1, 2))
    send(t, person(t, 0), "openface_leave", match=m, on=True)
    send(t, person(t, 0), "openface_leave", match=m, on=False)
    send(t, person(t, 1), "openface_leave", match=m, on=True)
    assert [p["leaving"] for p in shown(t, 2)["people"]] == [False, True, False]
    play(t)
    assert not m_of(t)["over"] and m_of(t)["people"] == ids(t, 0, 2), "the others play on"
    play(t)
    send(t, person(t, 2), "openface_leave", m_of(t)["next"] - 1, match=m, on=True)
    assert (m_of(t)["over"]["why"], m_of(t)["over"]["by"]) == ("left", person(t, 2).id)
    balanced(t)


@pytest.mark.parametrize("how", ["leave", "kick", "watch"])
def test_whoever_goes_has_the_hand_set_for_them_and_pays(how):
    t = make(3)
    match(t, 1, (2,))
    step(t)
    p, q = person(t, 1), person(t, 2)
    host(t, "kick", person=p.id) if how == "kick" else send(t, p, how)
    while not m_of(t)["over"]:
        step(t)
    assert (m_of(t)["over"]["why"], m_of(t)["over"]["by"]) == ("left", p.id) and lines(t)[p.id]["net"] == m_of(t)["net"][p.id] == -lines(t)[q.id]["net"]
    balanced(t)
    assert not replay(t.events)[1]


def test_who_comes_back_goes_on_on_the_same_line():
    t = make(3)
    match(t, 0, (1,))
    play(t)
    t.tick(m_of(t)["next"])
    old = person(t, 1).id
    send(t, person(t, 1), "leave")
    assert not m_of(t)["over"], "the other has not set their cards"
    p = back(t, 1, "P1", same=True)
    assert p.id != old and p.id in m_of(t)["people"] and shown(t, 1)["running"] and t._held(p) > 0
    while not m_of(t)["over"] and m_of(t)["number"] == 2 and m_of(t)["deal"]:
        step(t)
    balanced(t)
    assert not replay(t.events)[1] and lines(t)[p.id].get("beside", {}).get("openface", 0) == m_of(t)["net"][p.id]


def test_all_gone_closes_the_table_with_the_hand_paid():
    t = make(2)
    match(t)
    for i in (1, 0):
        send(t, person(t, i), "leave")
    assert not t.openface_now and sum(g["stack"] - g["bought_in"] for g in t.gone) == 0 and not replay(t.events)[1]


def test_the_end_of_the_game_waits_for_the_hand_and_not_for_the_match():
    t = make(3)
    host(t, "start")
    while t.hand:
        t.command(t._actor().id, {"type": "act", "action": "fold", "amount": None, "hand": t.hand_id, "turn": t.hand.turn}, NOW)
    match(t)
    host(t, "finish", on=True)
    now = NOW + 60 - 1
    t.tick(now)
    assert t.done and not t.over and m_of(t)["deal"], "nobody gets out of a hand by ending the game"
    play(t)
    t.tick(now + 1)
    assert t.over and m_of(t)["over"]["why"] == "done"
    balanced(t)


# --- stored ---

def test_a_restart_keeps_the_hand_and_a_rollback_keeps_the_ledger():
    t = make(3)
    match(t)
    rig(t, (10, -10))
    t.tick(m_of(t)["next"])
    step(t)
    later = NOW + 5000
    u = reload(t, later)
    assert m_of(u)["deal"] == m_of(t)["deal"] and u.next_event(later) > later and u._held(person(u, 0)) == 550
    play(u, later)
    balanced(u)
    old = reload(t, later, forget=("openface", "openface_game", "beside_net", "only"))
    assert old.openface_game is None and old.openface is True and old._held(person(old, 0)) == 0 and lines(old)[person(old, 0).id]["net"] == 50
    balanced(old)


# --- without a poker game ---

def alone(n=2, **over):
    t = make(1, only={**TERMS, "jokers": True}, **over)
    for i in range(1, n):
        t.request(digest(str(i)), parse(SeatRequest, {"name": f"P{i}"}), None, NOW)
        host(t, "approve", request=list(t.requests)[-1])
        t.set_online(person(t, i).id, True, NOW)
    return t


def test_a_table_with_nothing_but_a_match():
    t = alone(3)
    v = view(t, person(t, 1))
    assert v["table"]["only"] == v["you"]["openface"]["usual"] == {**TERMS, "jokers": True} and [p["stack"] for p in v["people"]] == [0, 0, 0] and all(x["bought_in"] == 0 for x in v["ledger"])
    assert t.status_for(None, NOW)["only"] == t.only
    for kind in ("start", "rebuy", "settings", "flip_start", "craps_open"):
        assert kind not in view(t)["you"]["can"] and code(t.command, t.host, {"type": kind}, NOW) == "forbidden"
    match(t, 0, (1, 2), jokers=True)
    rig(t, (150, -100, -50))
    match(t, 1, (0, 2), point=9)  # again, with other terms
    host(t, "finish", on=True)
    play(t)
    t.tick(NOW + 60)
    assert t.over and sum(x["net"] for x in t._ledger()) == 0
    balanced(t)
    assert not replay(t.events)[1]
    u = t.fresh(digest("0"), NOW)
    assert u.only == t.only and view(u)["people"][0]["stack"] == 0


def test_it_survives_a_restart_and_becomes_an_ordinary_table_for_an_older_version():
    t = alone()
    match(t)
    rig(t, (10, -10))
    u = reload(t)
    assert u.only == t.only and m_of(u)["next"]
    old = reload(t, forget=("openface", "openface_game", "beside_net", "only"))
    assert old.only is None and sorted(x["net"] for x in old._ledger()) == [-50, 50]


def test_a_match_and_a_craps_table_do_not_use_the_same_chips_twice():
    t = make(2, craps=True)
    p = person(t, 0)
    p.limit = 2600
    match(t)
    held = t._held(p)
    left = 1600 - held
    assert 0 < left and t._purse(p) == left and view(t, p)["you"]["craps"]["offer"]["most"] == left // FUND
    assert code(send, t, p, "craps_open", max_bet=left // FUND + 1) == "own_limit"
    send(t, p, "craps_open", max_bet=1)
    assert t._held(p) == held + FUND and set(t._besides_open()) == {"openface", "craps"}
    send(t, p, "craps_close", game=t.craps_game["id"], at_once=True)
    assert t._held(p) == held and t._besides_open() == ["openface"], "one ends, the other goes on"
