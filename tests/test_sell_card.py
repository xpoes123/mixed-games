"""Sell a look: anybody dealt in offers to show the whole table a card for money. The first who pays gets it, and the money moves when the hand is over."""
import json

import pytest

from poker.table import SELL_WAIT, Table
from test_flip_roll import send, view
from test_cents import needs_node
from test_pay_to_see import at, cards_of, fold_out, last_two, leaks, total
from test_review import STATIC, node
from test_table import NOW, add, all_pass, code, host, make, move


def begin(n=4, game="nlhe", **over):
    t = make(n, games=[game], **over)
    host(t, "start")
    return t


def sell(t, p, amount=5, card=None, now=NOW):
    return send(t, p, "sell", now, hand=t.hand_id, card=card, amount=amount)


def pay(t, p, q, now=NOW, n=None):
    return send(t, p, "sell_pay", now, hand=t.hand_id, person=q.id, n=n or t.seen["sold"])


def two(t):
    """Who sells, out of turn, and who buys."""
    L = [p for p in t.people.values() if p is not t._actor()]
    return L[0], L[1]


def end(t):
    while t.hand:
        move(t, "fold" if not t.hand.legal()["check"] else "check") if not t.passing else all_pass(t)


def test_a_random_card_out_of_turn_with_more_than_two_in():
    t = begin()
    q, p = two(t)
    actor, until, turn, pot, stacks = t._actor(), t.deadline, t.turn_id, t.hand.view(None)["pot"], {x.id: x.stack for x in t.people.values()}
    sell(t, q)
    [x] = view(t, p)["sells"]
    assert x == {"person": q.id, "n": 1, "amount": 5, "card": None, "pay": True} and not leaks(t, q)
    assert view(t, q)["sells"][0]["yours"] is None and "pay" not in view(t, q)["sells"][0] and t.public_view(NOW)["sells"] == [{k: v for k, v in x.items() if k != "pay"}]
    pay(t, p, q)
    [open_] = t.seen["open"][str(q.seat)]
    assert leaks(t, q) == {at(t, q, open_)} and not view(t, p)["sells"]
    assert all(view(t, y)["shown"] == {str(q.seat): [{"card": at(t, q, open_), "place": open_}]} for y in t.people.values()) and t.public_view(NOW)["shown"]
    assert (t._actor(), t.deadline, t.turn_id, t.hand.view(None)["pot"], {y.id: y.stack for y in t.people.values()}) == (actor, until, turn, pot, stacks)  # the hand has not noticed
    end(t)
    lines = {s["seat"]: s["stack"] for s in t.history[-1]["players"]}
    assert (p.stack, q.stack) == (lines[p.seat] - 5, lines[q.seat] + 5) and total(t) == 0 and not t.seen["due"]
    [paid] = t.history[-1]["pays"]
    assert (paid["kind"], paid["person"], paid["to"], paid["each"]) == ("see", p.id, q.id, 5)


def test_a_chosen_card_is_offered_by_its_place_alone():
    t = begin()
    q, p = two(t)
    sell(t, q, card=1)
    [x] = view(t, p)["sells"]
    want = cards_of(t, q)[1]
    assert at(t, q, x["card"]) == want and view(t, q)["sells"][0]["yours"] == 1 and "yours" not in x and not leaks(t, q)
    pay(t, p, q)
    assert leaks(t, q) == {want}


def test_the_places_of_a_card_come_by_chance():
    seen = set()
    for _ in range(30):
        t = begin()
        q, p = two(t)
        sell(t, q, card=0)
        seen.add(view(t, p)["sells"][0]["card"])
    assert seen == {0, 1}


def test_the_first_who_pays_gets_it():
    t = begin()
    q, p = two(t)
    r = next(x for x in t.people.values() if x not in (p, q))
    sell(t, q)
    pay(t, p, q)
    assert code(pay, t, r, q) == "stale" and [d["from"] for d in t.seen["due"]] == [p.id] and len(t.seen["open"][str(q.seat)]) == 1


def test_a_new_offer_is_not_the_one_you_read():
    t = begin()
    q, p = two(t)
    sell(t, q, 5)
    send(t, q, "sell_off", NOW)
    assert not view(t, p)["sells"] and code(pay, t, p, q) == "stale"
    assert code(sell, t, q, 500) == "too_soon" and view(t, q)["you"]["sell"]["at"] == int((NOW + SELL_WAIT) * 1000)
    sell(t, q, 500, now=NOW + SELL_WAIT)
    assert code(pay, t, p, q, n=1) == "stale" and not t.seen["due"]


def test_after_folding_and_who_folded_may_pay():
    t = begin()
    q = t._actor()
    names = cards_of(t, q)
    move(t, "fold")
    p = t._actor()
    move(t, "fold")
    assert view(t, q)["you"]["sell"]["cards"] == [0, 1]
    sell(t, q, card=0), pay(t, p, q)
    assert leaks(t, q) == {names[0]}
    fold_out(t) if t.hand.legal()["check"] else move(t, "fold")
    assert [c["card"] for c in t.history[-1]["shown"][str(q.seat)]] == [names[0]] and f'"{names[1]}"' not in json.dumps(view(t, p)) and total(t) == 0


def test_all_cards_one_after_the_other_and_then_none():
    t = begin()
    q, p = two(t)
    for k in range(2):
        now = NOW + k * SELL_WAIT
        sell(t, q, now=now), pay(t, p, q, now)
    assert leaks(t, q) == set(cards_of(t, q)) and view(t, q)["you"]["sell"] is None and code(sell, t, q, now=NOW + 99) == "illegal"


def test_who_cannot_pay_after_losing_everything_cannot_buy():
    t = begin()
    q, p = two(t)
    p.limit = p.bought_in + 7
    sell(t, q, 8)
    assert view(t, p)["sells"][0]["pay"] is False and code(pay, t, p, q) == "own_limit" and not t.seen["due"] and not leaks(t, q)
    send(t, q, "sell_off", NOW)
    sell(t, q, 7, now=NOW + SELL_WAIT), pay(t, p, q, NOW + SELL_WAIT)
    assert t._surely(p) == 0


def test_a_colour_and_a_card_are_paid_from_one_limit():
    """Red or black and a look for sale both stand on what is left after the stack is lost: the second counts the first, whichever comes first."""
    for first in ("colour", "card"):
        t = begin(red_black=True, red_black_amount=10)
        q, p = two(t)
        p.limit = p.bought_in + 14
        colour = lambda who, c: send(t, who, "red_black", NOW, hand=t.hand_id, colour=c)
        sell(t, q, 5)
        if first == "colour":
            colour(p, "red")
            assert view(t, p)["sells"][0]["pay"] is False and code(pay, t, p, q) == "own_limit"
            assert "red" not in json.dumps([view(t, x)["sells"] for x in t.people.values() if x is not p])
        else:
            pay(t, p, q)
            assert view(t, p)["you"]["red_black"] is None and code(colour, p, "red") == "illegal"
    p.limit = p.bought_in + 15
    colour(p, "red"), colour(q, "black")
    assert t._surely(p) == 0
    end(t)
    kinds = [x["kind"] for x in t.history[-1].get("pays", [])]
    assert "see" in kinds and total(t) == 0 and not t.colours and not t.seen["due"]


def test_who_lost_every_chip_pays_from_the_bankroll():
    t = begin(2)
    p = t._actor()
    q = next(x for x in t.people.values() if x is not p)
    sell(t, q, 30), pay(t, p, q)
    move(t, "raise", amount=t.hand.legal()["raise"]["max"])
    move(t, "call")
    while t.hand:
        t.tick(t.next_event(NOW) + .01)
    assert total(t) == 0 and sum(x["amount"] for m in t.history[-1]["pays"] for x in m["moves"]) == 30


def test_refused():
    t = begin()
    q, p = two(t)
    assert code(sell, t, q, card=2) == "illegal" and code(send, t, q, "sell", hand="0" * 16, card=None, amount=5) in ("stale", "invalid")
    sell(t, q)
    assert code(pay, t, q, q) == "forbidden" and code(send, t, p, "sell_pay", hand=t.hand_id, person=p.id, n=1) == "stale"
    old, n = t.hand_id, t.seen["sold"]
    end(t)
    assert code(send, t, p, "sell_pay", hand=old, person=q.id, n=n) == "stale" and code(sell, t, q) == "stale"


def test_switched_off_and_watchers_only_read():
    t = begin(pay_to_see=False)
    q, _ = two(t)
    assert code(sell, t, q) == "illegal" and "sell" not in view(t, q)["you"] and view(t, q)["sells"] == []


def test_somebody_who_came_during_the_hand_cannot_pay():
    """They could leave before the hand is over, and with that before paying."""
    t = begin()
    q, _ = two(t)
    p = add(t, 7)
    sell(t, q)
    assert "pay" not in view(t, p)["sells"][0] and code(pay, t, p, q) == "forbidden"


def test_not_in_open_face():
    t = begin(3, ofc="only", ofc_point=2)
    p = next(iter(t.people.values()))
    assert t.deal_now and view(t, p)["you"].get("sell") is None and view(t, p)["sells"] == []
    assert code(sell, t, p) == code(sell, t, p, 5, 0) == "illegal" and code(pay, t, p, p, n=1) == "stale"


def test_a_restart_keeps_the_offer():
    t = begin()
    q, p = two(t)
    sell(t, q, card=1)
    want, n = cards_of(t, q)[1], view(t, p)["sells"]
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    q, p = t.people[q.id], t.people[p.id]
    assert view(t, p)["sells"] == n and code(sell, t, q) == "too_soon"
    pay(t, p, q)
    assert leaks(t, q) == {want}
    end(t)
    assert total(t) == 0


def test_a_table_from_before():
    t = begin()
    state, hand = json.loads(json.dumps(t.dump()))
    state["seen"] = {k: state["seen"][k] for k in ("offers", "turn", "open", "due", "order")}
    t = Table.load(state, hand, t.clock, NOW)
    q, p = two(t)
    sell(t, q), pay(t, p, q)
    assert len(leaks(t, q)) == 1


def to_draw(t):
    while not t.hand.legal()["draw"]:
        move(t, "check" if t.hand.legal()["check"] else "call")


@pytest.mark.parametrize("draw", [[0], []])
def test_a_draw_ends_the_offer_and_what_was_shown(draw):
    """And whether the card that was shown is still there nobody can tell."""
    t = begin(game="drawmaha")
    to_draw(t)
    q = t._actor()
    p = next(x for x in t.people.values() if x is not q)
    sell(t, q), pay(t, p, q)
    now = NOW + SELL_WAIT
    sell(t, q, card=view(t, q)["you"]["sell"]["cards"][0], now=now)  # not the one that was sold
    n = t.seen["sold"]
    move(t, "draw", now, cards=draw)
    if draw:
        assert not view(t, p)["sells"] and not view(t, p)["shown"] and not leaks(t, q) and code(pay, t, p, q, now, n) == "stale"
        sell(t, q, card=0, now=now + SELL_WAIT), pay(t, p, q, now + SELL_WAIT)
        assert leaks(t, q) == {cards_of(t, q)[0]}
    else:  # stood pat: the same cards
        assert len(view(t, p)["sells"]) == 1 and len(leaks(t, q)) == 1


def test_not_while_cards_are_passed_and_the_pass_ends_the_offer():
    t = begin(game="pass49")
    q, p = two(t)
    sell(t, q)
    while not t.passing:
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert not view(t, p)["sells"] and code(pay, t, p, q) == "stale" and code(sell, t, q, now=NOW + SELL_WAIT) == "cards_move" and view(t, q)["you"]["sell"]["no"] == "cards_move"
    all_pass(t)
    assert not t.passing and not view(t, p)["sells"] and view(t, q)["you"]["sell"]["no"] is None


def test_not_while_there_is_an_auction():
    t = begin(game="auction")
    q, p = two(t)
    while t.hand.waiting != "bids":
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert code(sell, t, q) == "cards_move"


def test_not_beside_an_open_offer_to_the_same_player():
    t, p, q = last_two()
    sell(t, q, card=0)
    send(t, p, "see_ask", NOW, turn_id=t.turn_id, card=None, amount=60)
    assert not view(t, p)["sells"] and code(pay, t, p, q) == "stale"
    send(t, q, "see_answer", NOW, turn_id=t.turn_id, ok=True)
    assert not view(t, p)["sells"] and len(t.seen["due"]) == 1 and leaks(t, q) == set(cards_of(t, q))


def test_the_log_says_no_card():
    t = begin()
    q, p = two(t)
    sell(t, q, card=0), pay(t, p, q)
    name = cards_of(t, q)[0]
    lines = [e for e in t.events if e["event"] in ("sell", "see")]
    assert len(lines) == 2 and f'"{name}"' not in json.dumps(lines) and not {"place", "card"} & {k for e in lines for k in e}


def test_nothing_is_sold_in_a_game_for_teams_but_a_colour_can_be_picked():
    """A partner's cards come at the showdown, for the partner as for everybody."""
    t = begin(6, "teamplo", red_black=True)
    p = next(iter(t.people.values()))
    assert view(t, p)["you"]["sell"] is None and view(t, p)["sells"] == [] and code(sell, t, p) == "illegal"
    picks = dict(zip(t.people, ("red", "black", "red", "black", "red", "black")))
    for pid, colour in picks.items():
        assert view(t, t.people[pid])["you"]["red_black"]["pick"] is None
        send(t, t.people[pid], "red_black", NOW, hand=t.hand_id, colour=colour)
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call")
        for pid in t.people:
            view(t, t.people[pid])
    [x] = t.history[-1]["pays"]
    assert x["kind"] == "colour" and {w["person"] for w in x["wins"]} == {pid for pid, c in picks.items() if c == x["colour"]} and total(t) == 0


def test_five_looks_hold_up_the_next_deal_no_longer_than_one():
    """The page shows all of them at once. The money, the log and the history stay one by one."""
    def after(looks, colours=False):
        t = begin(6, red_black=True)
        people = list(t.people.values())
        for i in range(looks):
            sell(t, people[i], amount=5 + i)
            pay(t, people[5], people[i])
        if colours:  # to the flop, or nobody wins
            for x, colour in zip(people, ("red", "black", "red")):
                send(t, x, "red_black", NOW, hand=t.hand_id, colour=colour)
        while not t.hand.view(None)["board"]:
            move(t, "check" if t.hand.legal()["check"] else "call")
        while t.hand:
            if t.hand.legal()["check"]:
                move(t, "bet", amount=20)
            move(t, "fold")
        pays = t.history[-1]["pays"]
        assert [p["kind"] for p in pays] == ["see"] * looks + ["colour"] * colours and [p["each"] for p in pays[:looks]] == [5 + i for i in range(looks)]
        assert sum("they showed" in e["text"] for e in t.log) == looks and total(t) == 0
        return t.next_at - NOW

    one = after(1)
    assert after(5) == pytest.approx(one) and after(5, True) == pytest.approx(one) and after(0) < one


@needs_node
def test_what_the_page_says_of_several_payments_at_once():
    look = {"kind": "see", "person": "a", "name": "Ann", "to": "b", "to_name": "Ben", "each": 5, "cards": "one", "left": False, "moves": []}
    colour = {"kind": "colour", "person": "a", "name": "Ann", "each": 10, "colour": "red", "wins": [{"person": "a", "name": "Ann", "amount": 10}], "left": False, "moves": []}
    squid = {"kind": "squid", "person": "a", "name": "Ann", "each": 50, "left": False, "moves": []}
    said = node(f"""import {{payWords}} from "{STATIC}/money.js"; const [look, colour, squid] = {json.dumps([look, colour, squid])};
        console.log(JSON.stringify([[look], [look, look, look], [look, look, colour], [look, {{...colour, kind: "card"}}, colour], [look, look, squid]].map((x) => payWords(x, "z", false))))""", None)
    assert said == ["Ann pays Ben 5 for a card", "3 looks paid, 15 in all", "Paid: the red flop and 2 looks", "Paid: the bounty card, the red flop and a look", "Ann has no squid: pays 50 for each squid"]
