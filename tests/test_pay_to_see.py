"""Pay to see: one of the last two in a hand offers the other money to show cards. The owner decides, everybody sees them, and the money moves when the hand is over."""
import json
import random
import re

import pytest

from poker import bots
from poker.games import GAMES, READY
from poker.table import Clock, Table
from conftest import enough
from test_flip_roll import send, view
from test_table import NOW, all_pass, code, host, make, move, person


def last_two(n=3, game="nlhe", street="river", **over):
    """A hand with two left who still decide, and the next to act facing nothing. Returns table, who decides, the other."""
    t = make(n, games=[game], **over)
    host(t, "start")
    while True:
        assert t.hand, "the hand ended before that"
        if t.passing:
            all_pass(t)
            continue
        legal, view_ = t.hand.legal(), t.hand.view(None)
        if legal.get("pick"):
            move(t, legal["pick"]["do"], cards=list(range(legal["pick"]["count"])))
        elif legal["draw"]:
            move(t, "draw", cards=[])
        elif legal["draw_keep"]:
            move(t, "draw_keep", keep=True)
        elif sum(not s["folded"] for s in view_["players"]) > 2:
            move(t, "fold")
        elif view_["street"] == street:
            break
        else:
            move(t, "check" if legal["check"] else "call")
    p = t._actor()
    return t, p, next(q for q in t.people.values() if q is not p and any(s["seat"] == q.seat and not s["folded"] for s in view_["players"]))


def ask(t, p, amount=60, card=0, now=NOW):
    return send(t, p, "see_ask", now, turn_id=t.turn_id, card=card, amount=amount)


def at(t, q, place):
    """The card that lies at this place for everybody else."""
    return cards_of(t, q)[t.seen["order"][str(q.seat)][place]]


def answer(t, q, ok=True, now=NOW):
    return send(t, q, "see_answer", now, turn_id=t.turn_id, ok=ok)


def cards_of(t, p):
    return [c["card"] for s in t.hand.view(p.seat)["players"] if s["seat"] == p.seat for c in s["cards"]]


def salts_of(t, p):
    d = t.hand.decks[t.hand.deck]
    return [d["salts"][d["cards"].index(c)] for c in cards_of(t, p)]


def others(t, q):
    return [x for x in t.people.values() if x is not q]


def leaks(t, q, now=NOW):
    """Which of the cards of `q` are in what anybody else is sent, whatever the field."""
    text = "".join(json.dumps(t.view_for(x.id, now)) for x in others(t, q)) + json.dumps(t.public_view(now))
    assert not any(s in text for s in salts_of(t, q))
    return {c for c in cards_of(t, q) if f'"{c}"' in text}


def total(t):
    return sum(x["net"] for x in view(t)["ledger"])


def fold_out(t, now=NOW):
    if t.hand.legal()["check"]:
        move(t, "bet", now, amount=20)
    move(t, "fold", now)


def test_the_card_at_one_place_for_everybody_and_paid_after_the_hand():
    t, p, q = last_two()
    may = view(t, p)["legal"]["see"]
    assert may == {"person": q.id, "most": None} and "legal" not in view(t, q)
    pot, stacks = t.hand.view(None)["pot"], {x.id: x.stack for x in t.people.values()}
    ask(t, p, card=1)
    assert not leaks(t, q)
    see = view(t, q)["see"]
    assert {k: see[k] for k in ("by", "to", "amount", "card", "no")} == {"by": p.id, "to": q.id, "amount": 60, "card": 1, "no": False}
    assert set(view(t, p)["see"]) == {"by", "to", "amount", "card", "until"} and cards_of(t, q)[see["yours"]] == at(t, q, 1)  # which card it is only its owner learns
    assert "see" not in view(t, p)["legal"] and view(t, p)["timer"]["seat"] == q.seat
    card = at(t, q, 1)
    answer(t, q)
    assert leaks(t, q) == {card} and all(view(t, x)["shown"] == {str(q.seat): [{"card": card, "place": 1}]} for x in t.people.values())
    assert t.hand.view(None)["pot"] == pot and {x.id: x.stack for x in t.people.values()} == stacks and t._actor() is p  # nothing of the hand has changed
    move(t, "check"), move(t, "check")
    end = t.history[-1]
    won = {w["seat"]: 0 for w in end["wins"]}
    for w in end["wins"]:
        won[w["seat"]] += w["amount"]
    lines = {s["seat"]: s["stack"] for s in end["players"]}
    assert (p.stack, q.stack) == (lines[p.seat] - 60, lines[q.seat] + 60) and total(t) == 0
    [pay] = end["pays"]
    assert (pay["kind"], pay["person"], pay["to"], pay["each"], pay["cards"]) == ("see", p.id, q.id, 60, "one") and "bankroll" not in pay
    assert t.seen["due"] == [] and t.see is None


def test_all_cards_stay_in_the_history_when_the_hand_ends_with_a_fold():
    t, p, q = last_two()
    names, salts = cards_of(t, q), salts_of(t, q)
    ask(t, p, card=None), answer(t, q)
    assert leaks(t, q) == set(names)
    move(t, "check"), move(t, "bet", amount=20), move(t, "fold")
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == sorted(names) and {c["salt"] for c in t.history[-1]["shown"][str(q.seat)]} == set(salts)
    assert t.history[-1]["winner"] == {"seat": q.seat}


def test_after_one_card_the_rest_stays_hidden_and_can_be_shown_as_ever():
    t, p, q = last_two()
    names = cards_of(t, q)
    ask(t, p), answer(t, q)
    one, other = at(t, q, 0), at(t, q, 1)
    move(t, "check"), move(t, "bet", amount=20), move(t, "fold")
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == [one] and f'"{other}"' not in json.dumps(view(t, p))
    send(t, q, "show", cards=[0, 1])
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == sorted(names) and len(t.history[-1]["pays"]) == 1


def test_a_card_drawn_face_up_stays_where_it_is_and_with_the_rest():
    t = make(2, games=["drawmaha"])
    host(t, "start")
    while t.hand.view(None)["street"] != "river":
        legal = t.hand.legal()
        if legal["draw"]:
            move(t, "draw", cards=[1], open=True)
        elif legal["draw_keep"]:
            move(t, "draw_keep", keep=True)
        else:
            move(t, "check" if legal["check"] else "call")
    p = t._actor()
    q = next(x for x in t.people.values() if x is not p)
    public = next(s["cards"] for s in t.hand.view(None)["players"] if s["seat"] == q.seat)
    up = [i for i, c in enumerate(public) if "card" in c]
    assert len(up) == 1
    assert code(ask, t, p, card=up[0]) == "illegal"
    names = cards_of(t, q)
    ask(t, p, card=None), answer(t, q)
    assert [c["place"] for c in view(t, p)["shown"][str(q.seat)]] == [i for i in range(5) if i not in up]
    move(t, "check"), move(t, "bet", amount=20), move(t, "fold")
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == sorted(names)


def test_a_no_and_no_answer_look_the_same():
    """The same table twice: once they say no, once nothing. Everybody else is told the same, at the same time."""
    t, p, q = last_two()
    ask(t, p)
    quiet = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW - 1000)
    quiet.see, quiet.own = json.loads(json.dumps(t.see)), t.own
    before = {x.id: view(t, x) for x in others(t, q)}
    events, wake = len(t.events), t.next_event(NOW)
    answer(t, q, ok=False)
    assert {x.id: view(t, x) for x in others(t, q)} == before and view(t, q)["see"]["no"] and (len(t.events), t.next_event(NOW)) == (events, wake)
    assert code(answer, t, q) == "stale" and not t.seen["open"]  # once said, it is said
    for at in (NOW + 9, NOW + 10, NOW + 11):
        t.tick(at), quiet.tick(at)
        assert {x.id: view(t, x, at) for x in others(t, q)} == {x.id: view(quiet, x, at) for x in others(t, q)} and not leaks(t, q, at)
    assert t.see is None and not t.seen["due"]
    assert view(t, p, NOW + 11)["log"] == before[p.id]["log"]


def test_the_clock_stands_still_and_then_leaves_time_to_act():
    t, p, q = last_two(act_seconds=20, bank_seconds=0)
    t.tick(NOW + 18), ask(t, p, now=NOW + 18)
    assert t.next_event(NOW + 18) == NOW + 28
    t.tick(NOW + 27.9)
    assert t._actor() is p and t.see
    t.tick(NOW + 28)
    assert t._actor() is p and not t.see and t.deadline == NOW + 33
    t.tick(NOW + 33)
    assert t._actor() is not p


def test_the_time_bank_is_neither_used_nor_filled():
    t, p, q = last_two(act_seconds=20, bank_seconds=30)
    p.bank = 30
    t.tick(NOW + 25), ask(t, p, now=NOW + 25)
    answer(t, q, now=NOW + 33)
    assert t.deadline == NOW + 28 and t._turn_ends() == NOW + 58  # 5 of the 30 are used, as before
    move(t, "check", NOW + 34)
    assert p.bank == pytest.approx(24)


def test_who_acts_first_takes_the_offer_back():
    t, p, q = last_two(act_seconds=20, bank_seconds=30)
    old = t.turn_id
    ask(t, p, now=NOW + 2), move(t, "check", NOW + 5)
    assert t.see is None and t._actor() is q
    assert code(send, t, q, "see_answer", turn_id=old, ok=True) == "stale" and code(answer, t, q) == "stale" and not leaks(t, q)


def test_no_limit_for_acting_stays_without_one():
    t, p, q = last_two(act_seconds=None)
    ask(t, p)
    t.set_online(p.id, False, NOW + 1)
    assert t.deadline is None
    t.tick(NOW + 10)
    assert t.deadline == NOW + 10 + t.clock.away  # not there: as ever
    t.set_online(p.id, True, NOW + 11)
    assert t.deadline is None


def test_once_a_turn_and_twice_a_hand():
    t, p, q = last_two()
    ask(t, p)
    assert code(ask, t, p) == "illegal"
    answer(t, q)
    assert code(ask, t, p) == "illegal" and "see" not in view(t, p)["legal"]
    move(t, "bet", amount=20)
    ask(t, q, 10), answer(t, p)
    move(t, "raise", amount=60)
    assert "see" not in view(t, p)["legal"] and code(ask, t, p) == "illegal"
    move(t, "call")
    assert [x["each"] for x in t.history[-1]["pays"]] == [60, 10] and total(t) == 0


def test_the_other_card_can_be_bought_after_the_first():
    t, p, q = last_two(street="turn")
    ask(t, p), answer(t, q)
    move(t, "check"), move(t, "check")
    if t._actor() is not p:
        move(t, "check")
    assert code(ask, t, p) == "illegal"  # it lies open already
    ask(t, p, card=1), answer(t, q)
    assert leaks(t, q) == set(cards_of(t, q))


def test_refused():
    t, p, q = last_two()
    third = next(x for x in t.people.values() if x not in (p, q))
    assert code(ask, t, q) == code(ask, t, third) == "not_your_turn" and code(answer, t, q) == "stale"
    for bad in (0, -5, 1.5, "60", None, True):
        assert code(ask, t, p, bad) == "invalid"
    assert code(send, t, p, "see_ask", turn_id="x:1", card=0, amount=5) in ("stale", "invalid") and code(ask, t, p, 5, -1) == code(ask, t, p, 5, 7) == "invalid" and code(ask, t, p, 5, 2) == "illegal"
    ask(t, p)
    assert code(answer, t, p) == code(answer, t, third) == code(answer, t, third, ok=False) == "forbidden"
    assert code(send, t, q, "see_answer", turn_id=t.turn_id, ok=True, card=0) == "invalid" and t.see and not leaks(t, q)  # the owner does not choose
    assert code(answer, t, q, now=NOW + 10) == "stale"


def test_three_left_or_a_hand_that_is_over():
    t = make(3)
    host(t, "start")
    assert "see" not in view(t, t._actor())["legal"] and code(ask, t, t._actor()) == "illegal"
    move(t, "fold")
    assert "see" in view(t, t._actor())["legal"]  # from the first round in which only two are left
    p = t._actor()
    move(t, "fold")
    assert code(send, t, p, "see_ask", turn_id="0" * 16, card=0, amount=5) in ("stale", "invalid")


def test_a_yes_for_the_hand_before_is_refused_and_the_next_one_starts_clean():
    t, p, q = last_two()
    ask(t, p)
    old = t.turn_id
    move(t, "check"), move(t, "check")
    assert code(send, t, q, "see_answer", turn_id=old, ok=True) == "stale"
    t.tick(t.next_at)
    assert t.hand and t.seen == {"offers": 0, "turn": None, "open": {}, "due": [], "order": {}} and code(send, t, q, "see_answer", turn_id=old, ok=True) == "stale"
    assert view(t)["shown"] == {} and view(t)["see"] is None


@pytest.mark.parametrize("who", ["asker", "owner"])
def test_somebody_leaves(who):
    t, p, q = last_two(act_seconds=20)
    ask(t, p)
    gone = p if who == "asker" else q
    names = cards_of(t, q)
    send(t, gone, "leave")
    assert t.see is None and code(send, t, q if gone is p else p, "see_answer", turn_id="0" * 16 + ":1", ok=True) == "stale"
    if t.hand:  # the owner went: the one to act goes on, with time
        assert t._actor() is p and t.deadline and "see" not in view(t, p)["legal"]
        move(t, "check")
    assert not t.history[-1]["pays"] and not any(f'"{c}"' in json.dumps(t.history[-1]) for c in names) and total(t) == 0


@pytest.mark.parametrize("who", ["asker", "owner"])
def test_who_leaves_after_the_yes_still_pays_or_is_paid(who):
    t, p, q = last_two()
    ask(t, p), answer(t, q)
    gone = p if who == "asker" else q
    send(t, gone, "leave")
    if t.hand:
        move(t, "check")
    line = next(g for g in t.gone if g["person"] == gone.id)
    assert t.history[-1]["pays"][0]["each"] == 60 and total(t) == 0
    assert line["stack"] == next(s["stack"] for s in t.history[-1]["players"] if s["person"] == gone.id) + (-60 if gone is p else 60)


# --- money ---

def test_what_a_stack_cannot_pay_comes_from_the_bankroll_and_everybody_hears_it():
    t, p, q = last_two()
    ask(t, p), answer(t, q)
    move(t, "bet", amount=t.hand.legal()["raise"]["max"])
    move(t, "fold")
    before = p.stack
    assert t.history[-1]["pays"][0].get("bankroll") is None and before
    t, p, q = last_two()
    ask(t, p, 2500), answer(t, q)  # more than they have in front of them
    move(t, "check"), move(t, "check")
    end = next(s["stack"] for s in t.history[-1]["players"] if s["seat"] == p.seat)
    [debt] = t.history[-1]["pays"][0]["bankroll"]
    assert debt == {"seat": p.seat, "person": p.id, "name": p.name, "paid": 2500, "amount": 2500 - end}
    line = next(x for x in view(t)["ledger"] if x["person"] == p.id)
    assert p.stack == 0 and line["bought_in"] == 1000 + debt["amount"] and line["side"] == debt["amount"] and total(t) == 0
    assert "from the bankroll" in t.log[-1]["text"] and p.name in t.log[-1]["text"]


def test_an_offer_stops_where_the_limit_would_not_cover_it_after_losing_every_chip():
    t, p, q = last_two(street="turn")
    send(t, p, "bankroll", limit=1100)
    assert view(t, p)["legal"]["see"]["most"] == 100
    assert code(ask, t, p, 101) == "own_limit"
    ask(t, p, 70)
    assert code(send, t, p, "bankroll", limit=1069) == "limit_in_play"  # already while it is open
    answer(t, q)
    assert code(send, t, p, "bankroll", limit=1069) == "limit_in_play"
    move(t, "check"), move(t, "check")
    while t._actor() is not p:
        move(t, "check")
    assert view(t, p)["legal"]["see"]["most"] == 30 and code(ask, t, p, 31, None) == "own_limit"
    assert not re.search(r"\b1100\b", json.dumps(view(t, q))) and "most" not in json.dumps(view(t, q)["see"])  # nobody else learns the limit
    ask(t, p, 30, None), answer(t, q)
    p_all = t.hand.legal()["raise"]["max"]
    move(t, "bet", amount=p_all), move(t, "call")
    assert p.bought_in <= 1100 and p.stack >= 0 and total(t) == 0
    t, p, q = last_two()
    send(t, p, "bankroll", limit=1000)
    assert "see" not in view(t, p)["legal"] and code(ask, t, p, 1) == "illegal"  # their chips may be lost in this hand


def test_a_cancelled_hand_is_paid_too_and_a_closed_table_adds_up():
    t, p, q = last_two()
    ask(t, p), answer(t, q)
    t.void_hand(NOW)
    assert (p.stack, q.stack) == (940, 1060) and total(t) == 0 and not t.history and t.see is None and not t.seen["due"]


def test_it_counts_for_no_side_game_and_no_rake():
    t, p, q = last_two(hot_streak=50, rake=5)
    ask(t, p, 500), answer(t, q)
    pot = t.hand.view(None)["pot"]
    move(t, "bet", amount=20), move(t, "fold")
    assert t.streak == {"person": p.id, "won": 1} and t.raked <= pot * 5 // 100 and t.history[-1]["winner"] == {"seat": p.seat} and total(t) == 0


# --- storage, log, settings ---

@pytest.mark.parametrize("when", ["asked", "said no", "shown"])
def test_a_restart_in_between(when):
    t, p, q = last_two(act_seconds=20)
    ask(t, p)
    if when != "asked":
        answer(t, q, ok=when == "shown")
    state, hand = json.loads(json.dumps(t.dump()))
    assert state["deadline"]  # an older version, which knows no offers, finds a clock that runs
    late = NOW + 500
    again = Table.load(state, hand, Clock(), late)
    a, b = again.people[p.id], again.people[q.id]
    assert again.seen["order"] == t.seen["order"]
    assert view(again, a, late)["shown"] == view(t, p)["shown"] and leaks(again, b, late) == leaks(t, q)
    if when == "asked":
        assert again.see["until"] > late and again.deadline is None
        answer(again, b, now=late)
    elif when == "said no":
        assert view(again, b, late)["see"]["no"]
        again.tick(again.see["until"])
        assert again._actor() is a and again.deadline > late and not leaks(again, b, late)
        return
    move(again, "check", late), move(again, "check", late)
    assert again.history[-1]["pays"][0]["each"] == 60 and total(again) == 0


def test_tables_from_before():
    t, p, q = last_two()
    state, hand = json.loads(json.dumps(t.dump()))
    del state["see"], state["seen"], state["pay_to_see"]
    old = Table.load(state, hand, Clock(), NOW)
    assert old.pay_to_see is False and "see" not in view(old, old.people[p.id])["legal"]


def test_the_game_log_has_the_money_and_no_card():
    t, p, q = last_two()
    names = cards_of(t, q)
    ask(t, p), answer(t, q)
    move(t, "check"), move(t, "check")
    [offer] = [e for e in t.events if e["event"] == "see_ask"]
    [yes] = [e for e in t.events if e["event"] == "see"]
    [paid] = [e for e in t.events if e["event"] == "side"]
    assert (offer["person"], offer["to"], offer["amount"]) == (p.id, q.id, 60) and (yes["person"], yes["payer"]) == (q.id, p.id) and paid["kind"] == "see"
    text = json.dumps(t.events) + json.dumps(t.log) + json.dumps(t.chat)
    assert not any(re.search(rf"\b{c}\b", text) for c in names)


def test_the_host_decides_and_off_means_gone():
    t, p, q = last_two()
    other = next(x for x in t.people.values() if x.id != t.host)
    assert view(t)["table"]["pay_to_see"] is True and code(send, t, other, "settings", pay_to_see=False) == "forbidden"
    host(t, "settings", pay_to_see=False)
    assert "see" in view(t, p)["legal"]  # settings change with the next hand
    move(t, "check"), move(t, "check"), t.tick(t.next_at)
    move(t, "fold")
    assert t.pay_to_see is False and "see" not in view(t, t._actor())["legal"] and code(ask, t, t._actor()) == "illegal"


# --- the games ---

@pytest.mark.parametrize("game", READY)
def test_in_every_game_only_when_the_cards_cannot_change_any_more(game):
    """And one card in all of them: the parts of a split hand lie apart, so everybody sees which it is of."""
    t = make(2, games=[game], stakes={"small_blind": 5, "big_blind": 10})
    host(t, "start")
    rules, seen = GAMES[game]["streets"], {}
    now = NOW
    for _ in range(80):
        if not t.hand:
            break
        if t.passing:
            all_pass(t, now)
            continue
        if t._actor() is None or t._taking:
            now = t.next_event(now)
            t.tick(now)
            continue
        p, legal = t._actor(), t.hand.legal()
        assert {seat: {c["card"] for c in cards} for seat, cards in view(t, p, now)["shown"].items()} == seen  # and it stays that card
        may = view(t, p, now)["legal"].get("see")
        later = any(s[1] or s[3] not in (False, "die") for s in rules[t.hand.street + 1:])
        if legal.get("pick"):
            assert not may
            move(t, legal["pick"]["do"], now, cards=list(range(legal["pick"]["count"])))
        elif legal["draw"]:
            assert not may
            move(t, "draw", now, cards=[4])
        elif legal["draw_keep"]:
            assert not may
            move(t, "draw_keep", now, keep=True)
        else:
            q = next(x for x in t.people.values() if x is not p)
            assert bool(may) == (not later and bool(t._closed(q)) and t.seen["offers"] < 2)
            if may and not seen:
                assert may["person"] == q.id
                held, before, cut = cards_of(t, q), leaks(t, q, now), t_cut(game)  # what somebody passed to them, they know
                public = next(x for x in t.hand.view(None)["players"] if x["seat"] == q.seat)
                assert public.get("split", False) is bool(cut)
                place = t._closed(q)[-1]
                ask(t, p, card=place, now=now)
                order = t.seen["order"][str(q.seat)]
                assert sorted(order) == list(range(len(held))) and all((i < cut) == (n < cut) for i, n in enumerate(order))
                assert all(order[i] == i for i, c in enumerate(public["cards"]) if not c.get("down"))
                assert leaks(t, q, now) == before
                answer(t, q, now=now)
                assert view(t, p, now)["shown"][str(q.seat)] == [{"card": at(t, q, place), "place": place}]
                assert leaks(t, q, now) == before | {at(t, q, place)}
                seen[str(q.seat)] = {at(t, q, place)}
            move(t, "check" if legal["check"] else "call", now)
    assert seen and not t.hand and total(t) == 0


def test_the_place_of_a_card_says_nothing_about_it():
    """Neither its rank nor its suit, nor whether it was dealt or drawn. New for each hand."""
    n, high, suit, first, seen = 400, [0] * 5, [0] * 5, [0] * 5, set()
    t, p, q = last_two(2, "drawmaha")
    own = next(s for s in t.hand.view(q.seat)["players"] if s["seat"] == q.seat)["cards"]
    ranks = sorted(own, key=lambda c: ("23456789TJQKA".index(c["card"][0]), c["card"][1]))
    names = [c["card"] for c in own]
    for _ in range(n):
        t.see, t.seen = None, {"offers": 0, "turn": None, "open": {}, "due": [], "order": {}}
        ask(t, p)
        order = t.seen["order"][str(q.seat)]
        high[order.index(names.index(ranks[-1]["card"]))] += 1
        suit[order.index(names.index(min(names, key=lambda c: c[1])))] += 1
        first[order.index(0)] += 1
        seen.add(tuple(order))
    assert all(45 <= x <= 120 for count in (high, suit, first) for x in count), (high, suit, first)  # 80 each, and more than 4 deviations of 8 are left on each side
    assert len(seen) > 90  # of 120


def t_cut(game):
    from poker.games import SPLITS
    return SPLITS[game].cut if game in SPLITS else 0


def test_not_in_a_flip():
    t = make(3)
    host(t, "flip_start", amount=10)
    for p in list(t.people.values()):
        if t.flip and t.flip["deadline"] is not None and p.id != t.host:
            send(t, p, "flip_join", yes=True)
    assert all("see" not in view(t, p).get("legal", {}) for p in t.people.values())


# --- bots ---

def test_bots_offer_and_answer_from_their_own_view_only():
    rng, said = random.Random(4), {"ask": 0, "yes": 0, "no": 0}
    for i in range(60):
        t, p, q = last_two(street=("turn", "river")[i % 2])
        for _ in range(12):
            state = json.loads(json.dumps(view(t, p)))
            assert bots.asked(state) == ("act", t.turn_id, True)
            r = bots.reply(state, rng)
            if r["type"] == "see_ask":
                break
        else:
            continue
        send(t, p, r.pop("type"), **r)
        said["ask"] += 1
        assert bots.asked(json.loads(json.dumps(view(t, p)))) is None  # it waits
        state = json.loads(json.dumps(view(t, q)))
        assert bots.asked(state) == ("see_answer", t.turn_id)
        r = bots.reply(state, rng)
        send(t, q, r.pop("type"), **r)
        said["yes" if r["ok"] else "no"] += 1
        assert bots.asked(json.loads(json.dumps(view(t, q)))) is None
        t.tick(NOW + 10)
        assert bots.asked(json.loads(json.dumps(view(t, p, NOW + 10)))) == ("act", t.turn_id, False)
    enough(all(n > 5 for n in said.values()), said)
