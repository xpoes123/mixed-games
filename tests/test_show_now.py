"""Showing a card to the whole table for nothing while the hand is on: at once, for good, and without a change to the hand."""
import json

import pytest

from poker.table import SELL_WAIT, Table
from test_flip_roll import send, view
from test_pay_to_see import ask, at, cards_of, last_two, leaks, total
from test_sell_card import begin, end, pay, sell, to_draw, two
from test_table import NOW, add, all_pass, code, make, move


def free(t, p, card=None, now=NOW, changes=None):
    return send(t, p, "show_now", now, hand=t.hand_id, card=card, changes=t.hand.changes(p.seat) if changes is None else changes)


def hand_of(t):
    """All that must not change."""
    return t._actor(), t.deadline, t.turn_id, t.next_at, t.hand.dump(), {x.id: (x.stack, x.bought_in, x.bank) for x in t.people.values()}, list(t.quiet)


def test_a_chosen_card_at_once_for_everybody_and_the_hand_has_not_noticed():
    t = begin()
    w = add(t, 7)  # came later and only looks on
    q, _ = two(t)
    was, want = hand_of(t), cards_of(t, q)[1]
    free(t, q, 1)
    [place] = t.seen["open"][str(q.seat)]
    assert at(t, q, place) == want and leaks(t, q) == {want} and hand_of(t) == was and not t.seen["due"]
    assert view(t, w)["shown"] == t.public_view(NOW)["shown"] == {str(q.seat): [{"card": want, "place": place}]}
    assert t.log[-1]["text"] == f"{q.name} shows everybody a card" and want not in json.dumps(t.log)
    assert view(t, q)["you"]["sell"]["cards"] == [0] and code(free, t, q, 1) == "illegal"
    end(t)
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == [want] and not t.history[-1]["pays"] and total(t) == 0


def test_on_your_turn_the_clock_goes_on_also_for_who_has_run_out_of_time():
    t = begin(act_seconds=20)
    p = t._actor()
    t.quiet = [p.id]  # an offer would give them a whole turn again
    was = hand_of(t)
    free(t, p, now=NOW + 5)
    assert hand_of(t) == was and was[1] is not None


def test_a_random_card_is_drawn_from_what_is_closed_and_said_to_be_random():
    got = set()
    for _ in range(30):
        t = begin()
        q, _ = two(t)
        free(t, q)
        [card] = leaks(t, q)
        got.add(cards_of(t, q).index(card))
        assert t.log[-1]["text"] == f"{q.name} shows everybody a random card"
        free(t, q)
        assert leaks(t, q) == set(cards_of(t, q)) and view(t, q)["you"]["sell"] is None and code(free, t, q) == "illegal"
    assert got == {0, 1}


def test_the_place_says_nothing():
    places = set()
    for _ in range(30):
        t = begin()
        q, _ = two(t)
        free(t, q, 0)
        places.add(t.seen["open"][str(q.seat)][0])
    assert places == {0, 1}


def test_after_folding():
    t = begin()
    q = t._actor()
    names = cards_of(t, q)
    move(t, "fold")
    free(t, q, 0)
    assert leaks(t, q) == {names[0]}
    end(t)
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == [names[0]] and f'"{names[1]}"' not in json.dumps(t.public_view(NOW))


def test_no_wait_after_an_offer_and_none_between_two():
    t = begin()
    q, _ = two(t)
    sell(t, q), send(t, q, "sell_off", NOW)
    free(t, q), free(t, q)
    assert len(leaks(t, q)) == 2


@pytest.mark.parametrize("offered, shown, stands", [(0, 0, False), (0, 1, True), (None, 0, True)])
def test_what_happens_to_your_open_offer(offered, shown, stands):
    t = begin()
    q, p = two(t)
    sell(t, q, card=offered)
    free(t, q, shown)
    assert bool(view(t, p)["sells"]) == stands == bool(t.seen["sells"])
    if stands:  # who pays now gets the other one
        pay(t, p, q)
        assert leaks(t, q) == set(cards_of(t, q)) and len(t.seen["due"]) == 1
    else:
        assert code(pay, t, p, q) == "stale" and not t.seen["due"]
        free(t, q)
    assert not t.seen["sells"]


def test_the_last_card_ends_a_random_offer():
    t = begin()
    q, p = two(t)
    sell(t, q), free(t, q), free(t, q)
    assert not t.seen["sells"] and code(pay, t, p, q) == "stale" and not t.seen["due"]


def test_not_while_somebody_offers_you_money_but_whoever_offers_may():
    t, p, q = last_two()
    ask(t, p)
    was = t.see
    assert code(free, t, q) == "stale" and view(t, q)["you"]["sell"]["no"] == "stale" and not leaks(t, q)
    free(t, p)
    assert t.see == was and len(leaks(t, p)) == 1
    send(t, q, "see_answer", NOW, turn_id=t.turn_id, ok=False)
    assert code(free, t, q) == "stale"  # the offer runs on, and to end it would tell of the no
    t.tick(t.next_event(NOW) + .01)
    free(t, q, now=NOW + 30)
    assert len(leaks(t, q)) == 1


def test_no_longer_asked_for_what_lies_open():
    t, p, q = last_two()
    free(t, q)
    [place] = t.seen["open"][str(q.seat)]
    assert code(ask, t, p, card=place) == "illegal"
    free(t, q)
    assert "see" not in view(t, p)["legal"]


def test_refused():
    t = begin()
    q, _ = two(t)
    late = add(t, 7)
    assert code(free, t, q, 2) == "illegal" and code(free, t, late, changes=2) == "illegal"
    assert code(send, t, q, "show_now", hand="0" * 16, card=None, changes=2) == "stale" and code(send, t, q, "show_now", hand=t.hand_id, card=0) == "invalid"
    old, changes = t.hand_id, t.hand.changes(q.seat)
    end(t)
    assert code(send, t, q, "show_now", hand=old, card=None, changes=changes) == "stale"
    t = begin(pay_to_see=False)
    assert code(free, t, two(t)[0]) == "illegal"
    t = begin(6, "teamplo")
    assert code(free, t, two(t)[0], changes=4) == "illegal"
    t = begin(3, ofc="only", ofc_point=2)
    assert t.deal_now and code(free, t, next(iter(t.people.values())), changes=2) in ("stale", "illegal")


@pytest.mark.parametrize("draw", [[0], []])
def test_a_draw_turns_them_down_and_a_press_from_before_it_shows_nothing(draw):
    """The number of a card may be another card by then."""
    t = begin(game="drawmaha")
    to_draw(t)
    q = t._actor()
    before = t.hand.changes(q.seat)
    free(t, q, 0)
    move(t, "draw", cards=draw)
    if draw:
        assert not view(t, q)["shown"] and not leaks(t, q) and code(free, t, q, 1, NOW, before) == "stale"
        free(t, q, 0)
    assert len(leaks(t, q)) == 1


def test_not_while_cards_are_passed_or_bid_for():
    for game in ("pass49", "auction"):
        t = begin(game=game)
        q, _ = two(t)
        while not t.passing and t.hand.waiting != "bids":
            move(t, "check" if t.hand.legal()["check"] else "call")
        assert code(free, t, q) == "cards_move" and not leaks(t, q)
    t = begin(game="pass49")
    q, _ = two(t)
    free(t, q)
    while not t.passing:
        move(t, "check" if t.hand.legal()["check"] else "call")
    all_pass(t)
    assert not view(t, q)["shown"]
    free(t, q)


def test_a_restart_keeps_what_was_shown():
    t = begin()
    q, _ = two(t)
    free(t, q, 1)
    want = cards_of(t, q)[1]
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    q = t.people[q.id]
    assert leaks(t, q) == {want}
    free(t, q)
    end(t)
    assert total(t) == 0


def test_the_log_says_no_card():
    t = begin()
    q, _ = two(t)
    names = cards_of(t, q)
    free(t, q, 0), free(t, q)
    lines = [e for e in t.events if e["event"] == "show_now"]
    assert [e["cards"] for e in lines] == ["one", "random"] and all(set(e) == {"seq", "at", "event", "number", "person", "cards"} for e in lines)
    assert not any(f'"{c}"' in json.dumps([lines, t.log]) for c in names)


def test_the_rest_after_the_hand_is_still_long_enough_to_read():
    """What was shown during the hand does not use up the time for what is shown after it, and that comes once."""
    t = begin()
    q = t._actor()
    move(t, "fold")
    free(t, q, 0)
    end(t)
    late = t.next_at - .5
    was = t.next_at
    send(t, q, "show", late, cards=[1])
    assert t.next_at > was
    was = t.next_at
    send(t, q, "show", late + .2, cards=[0])
    assert t.next_at == was and len(t.history[-1]["shown"][str(q.seat)]) == 2


def test_selling_goes_on_beside_it():
    t = begin()
    q, p = two(t)
    free(t, q)
    sell(t, q), pay(t, p, q)
    assert leaks(t, q) == set(cards_of(t, q)) and [d["amount"] for d in t.seen["due"]] == [5] and SELL_WAIT > 0
