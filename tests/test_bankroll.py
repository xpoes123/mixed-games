"""Who runs out of chips in a side game or against a bank pays the rest from their bankroll: an automatic buy-in that only their own limit can stop."""
import json
import random
import sys

import pytest

from poker import bots, house
from poker import table as mod
from poker.table import Clock, Refused, Table
from conftest import enough
from test_flip_roll import reload, send, view
from test_gamelog import check_fields, replay
from test_house import act, bet, open_bank, rig, stand_out
from test_house import table as bank_table
from test_sides import check, stacks, won
from test_table import NOW, add, code, host, make, person


def poor(t, i, stack, limit=None):
    host(t, "set_stack", person=person(t, i).id, stack=stack)
    person(t, i).limit = limit


def line(t, i):
    return next(x for x in view(t)["ledger"] if x["person"] == person(t, i).id)


# --- rounds ---

def squid(stack=60, n=3, **limits):
    """Four squids at 50: the most one can pay is 200."""
    t = make(n, Clock(between_hands=6), side="squid", side_amount=50, squids=4)
    poor(t, 2, stack, **limits)
    host(t, "start")
    return t


@pytest.mark.parametrize("limit", [None, 60, 100, 140, 151, 900])
def test_who_has_too_few_chips_is_in_the_round_and_pays_from_the_bankroll(limit):
    """Also past their own limit: they were told so, and said yes to all of it."""
    t = squid(limit=limit)
    assert len(t.round["people"]) == 3 and stacks(t) == [1000, 1000, 60]
    over = view(t, person(t, 2))["you"]["sides"][0]["over"]
    assert over == (0 if limit is None else max(0, 260 - limit)) and view(t)["you"]["sides"][0]["over"] == 0
    won(t, [0])
    won(t, [0])
    assert won(t, [1]) is None
    [pay] = t.history[-1]["pays"]
    assert pay["missing"] == 0 and pay["bankroll"] == [{"seat": 2, "person": person(t, 2).id, "name": "P2", "paid": 150, "amount": 90}]
    assert stacks(t) == [1100, 1050, 0] and line(t, 2) == {"person": person(t, 2).id, "name": "P2", "bought_in": 150, "stack": 0, "net": -150, "left": False, "side": 90}
    assert t.log[-1]["text"] == "P2 pays 150, 90 of it from the bankroll"
    check(t)


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_leaving_a_round_is_not_cheaper_than_losing_it(how):
    t = squid(n=4)
    t.void_hand(NOW)
    p, need = person(t, 2), t.round["need"]
    send(t, p, "leave") if how == "leave" else host(t, "kick", person=p.id)
    [gone] = t.gone
    assert t.aside[p.id] == need and t.side_in[p.id] == need - 60 and gone["bought_in"] == need
    check(t)
    for i in (0, 1, 3):
        won(t, [i])
    assert not t.round and not t.aside
    check(t)


# --- the bank ---

def test_a_bank_that_loses_more_than_its_stack():
    t = bank_table()
    poor(t, 0, 100)
    host(t, "start")
    p = open_bank(t, max_bet=500)
    rig(t.hand, "Th Qh 9c Kh Kd 8c")
    bet(t, 1, 500)
    bet(t, 2, 200)
    stand_out(t)
    assert stacks(t) == [0, 1500, 1200] and p.bought_in == 700 and line(t, 0)["side"] == 600
    v = view(t)
    [bank] = [x for x in v["house"]["players"] if x["seat"] == 0]
    assert (bank["net"], bank["stack"], bank["bankroll"]) == (-700, 0, 600) and v["house_past"][-1]["bankroll"] == 600
    said = next(x for x in t.log if "from the bankroll" in x["text"])
    assert said["text"] == "P0 loses 700, 600 of it from the bankroll"
    check(t)
    check_fields(t.events)


@pytest.mark.parametrize("how", ["stays", "leaves", "is removed", "loses the connection", "lowers the limit", "gets other chips", "restart"])
@pytest.mark.parametrize("limit", [None, 800])
def test_every_accepted_bet_is_paid_whatever_the_bank_does(how, limit):
    """Two players split and double both hands, and win everything: 8 times the max bet, the very worst there is."""
    t = bank_table()
    poor(t, 0, 100, limit)
    host(t, "transfer", person=person(t, 1).id)
    t.command(person(t, 1).id, {"type": "start"}, NOW)
    p, boss = person(t, 0), person(t, 1)
    offer = view(t, p)["choosing"]["house"]
    assert offer["worst"]["blackjack"] * 100 == 800 and (limit is None or offer["most"]["blackjack"] == 100)
    open_bank(t, max_bet=100)
    rig(t.hand, "8h 8d 6c 8s 8c Th 3h 3d Kh Kd 3s 3c Ks Kc Qh")
    bet(t, 1, 100)
    bet(t, 2, 100)
    act(t, "split")
    if how == "leaves":
        send(t, p, "leave")
    elif how == "is removed":
        send(t, boss, "kick", person=p.id)
    elif how == "loses the connection":
        t.set_online(p.id, False, NOW)
    elif how == "lowers the limit":
        assert code(send, t, p, "bankroll", limit=799) == "limit_in_play"
    elif how == "gets other chips":
        send(t, boss, "set_stack", person=p.id, stack=0)
    elif how == "restart":
        t = reload(t)
    for a in ("double", "double", "split", "double", "double"):
        assert view(t, t._actor())["house"]["legal"][a]
        act(t, a)
    assert not t.hand and [person(t, i).stack for i in (1, 2)] == [1400, 1400]
    mine = next(x for x in view(t, boss)["ledger"] if x["person"] == p.id)
    assert (mine["stack"], mine["bought_in"], mine["side"]) == (0, 800, 700)
    assert replay(t.events)[1] == []


def test_a_player_without_chips_bets_doubles_and_loses():
    t = bank_table()
    poor(t, 1, 0)
    host(t, "start")
    open_bank(t)
    assert view(t, person(t, 1))["house"]["most"] == {"hand": 100}
    rig(t.hand, "6h 9c 5h 8c 2d")
    bet(t, 2, 0)
    bet(t, 1, 100)
    v = view(t, person(t, 1))
    assert v["house"]["legal"]["double"] == 100 and all(x["stack"] >= 0 for x in [*v["people"], *v["house"]["players"]])
    act(t, "double")
    assert stacks(t) == [1200, 0, 1000] and person(t, 1).bought_in == 200
    assert view(t)["house_past"][-1]["players"][0]["bankroll"] == 200
    check(t)


def test_winning_costs_the_bankroll_nothing():
    """What was bet beyond the stack is only taken when it is lost."""
    t = bank_table()
    poor(t, 1, 10)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "Th 9c Kh 8c")
    bet(t, 2, 0)
    bet(t, 1, 100)
    stand_out(t)
    assert stacks(t) == [900, 110, 1000] and person(t, 1).bought_in == 10 and not t.side_in
    check(t)


def test_a_limit_stops_bets_and_doubles():
    t = bank_table()
    poor(t, 1, 50, limit=150)
    host(t, "start")
    open_bank(t, max_bet=200)
    p = person(t, 1)
    assert view(t, p)["house"]["most"] == {"hand": 150} and code(bet, t, 1, 152) == "no_room"
    rig(t.hand, "6h 9c 5h 8c 2d")
    bet(t, 1, 100)
    assert code(send, t, p, "bankroll", limit=99) == "limit_in_play"  # it would take back a bet that stands
    send(t, p, "bankroll", limit=120)
    bet(t, 2, 0)
    assert view(t, p)["house"]["legal"]["double"] is None
    send(t, p, "bankroll", limit=200)
    assert view(t, p)["house"]["legal"]["double"] == 100
    act(t, "double")
    assert (p.stack, p.bought_in) == (0, 200)
    check(t)


def test_a_limit_stops_the_bank():
    t = bank_table()
    p = person(t, 0)
    p.limit = 2600
    host(t, "start")
    assert view(t, p)["choosing"]["house"]["most"] == {"blackjack": 324, "baccarat": 118}  # two players: 4 and 11 times their bets
    assert code(send, t, p, "house_open", game="baccarat", max_bet=119) == "illegal"
    open_bank(t, max_bet=324)
    assert code(send, t, p, "bankroll", limit=2591) == "limit_in_play"
    send(t, p, "bankroll", limit=2592)


def test_a_limit_covers_a_bet_and_not_a_side_game():
    """The yes to a side game holds whatever the limit is, so only the bet stands in the way of a lower one."""
    t = bank_table(side="squid", side_amount=50, squids=4)
    poor(t, 1, 60)
    host(t, "start")
    open_bank(t)
    p = person(t, 1)
    if not t.round:
        t._sides_start(NOW)
        t._new_round(t._ready(), NOW)
    bet(t, 1, 100)
    assert code(send, t, p, "bankroll", limit=99) == "limit_in_play"
    send(t, p, "bankroll", limit=100)


def test_a_waiting_rebuy_comes_after_the_debt():
    t = bank_table()
    poor(t, 1, 50, limit=300)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "Th 9c 6h 9d")
    p = person(t, 1)
    bet(t, 2, 0)
    bet(t, 1, 100)
    p.rebuy = {"amount": 250, "at": NOW, "approved": True}
    stand_out(t)
    assert (p.stack, p.bought_in, p.rebuy) == (200, 300, None)
    check(t)


def test_nobody_waits_for_who_had_no_chips_and_did_not_bet():
    t = bank_table()
    poor(t, 1, 0)
    host(t, "start")
    open_bank(t)
    bet(t, 1, 0)
    bet(t, 2, 0)
    assert not t.hand and view(t)["rebuy_wait"] is None


def test_the_highest_bet_there_is_can_be_paid():
    assert house.MAX_BET == mod.MAX_CHIPS
    t = bank_table(6)
    host(t, "start")
    open_bank(t, "baccarat", max_bet=house.MAX_BET)
    for i in range(1, 6):
        bet(t, i, house.MAX_BET, spot="tie")
    assert not t.hand and all(0 <= x["stack"] < 2 ** 53 for x in view(t)["ledger"])
    check(t)


# --- what others can read ---

def test_a_limit_that_does_not_bind_shows_nowhere():
    """The same round with other limits: everybody else is sent the same."""
    def seen(limit):
        t = bank_table(side="squid", side_amount=20, squids=4)
        poor(t, 0, 40, limit)
        host(t, "start")
        other, out = person(t, 1), []

        def look():
            v = json.loads(json.dumps(view(t, other)))
            h = v["house"] or {}
            out.append({"people": [(x["name"], x["stack"]) for x in v["people"]], "log": [(x["text"], x.get("amounts")) for x in v["log"]], "sides": v["sides"], "choosing": v["choosing"] and v["choosing"]["house"],
                        "ledger": [(x["name"], x["bought_in"], x["stack"], x.get("side")) for x in v["ledger"]], "house": {k: h.get(k) for k in ("cap", "room", "max_bet", "most", "legal", "phase")},
                        "players": [(x["seat"], x["stack"], x.get("bankroll")) for x in h.get("players", [])], "round": v["round"] and [(x["won"], x["aside"]) for x in v["round"]["people"]]})
            assert limit is None or str(limit) not in json.dumps(out[-1])
        look()
        open_bank(t, max_bet=20)
        rig(t.hand, "Th Qh 9c Kh Kd 8c")
        look()
        bet(t, 1, 20)
        bet(t, 2, 20)
        look()
        stand_out(t)
        look()
        return out
    assert seen(None) == seen(907) == seen(5003)


def test_only_who_chooses_is_told_how_high_the_max_bet_may_be():
    t = bank_table()
    host(t, "start")
    assert view(t, person(t, 0))["choosing"]["house"] and all(view(t, person(t, i))["choosing"]["house"] is None for i in (1, 2))


# --- a restart, lines of the ledger, and older tables ---

def test_a_restart_in_a_round_with_a_bank_keeps_the_limits():
    t = bank_table()
    poor(t, 1, 50, limit=150)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "6h 9c 5h 8c 2d")
    bet(t, 1, 100)
    t = reload(t)
    assert t.hand.purses == {0: None, 1: 150, 2: None}
    bet(t, 2, 0)
    act(t, "stand")
    t = reload(t)
    assert (person(t, 1).stack, person(t, 1).bought_in, line(t, 1)["side"]) == (0, 100, 50)


def test_side_payments_stay_with_the_line():
    """Gone and back, and two lines of one person made one and taken apart again."""
    t = squid()
    won(t, [0])
    won(t, [0])
    won(t, [1])
    old, into = person(t, 2), person(t, 1).id
    send(t, old, "leave")
    of = lambda i: next(x for x in view(t)["ledger"] if x["person"] == i).get("side")  # noqa: E731
    assert of(old.id) == 90
    host(t, "merge", line=old.id, into=into)
    assert of(into) == 90
    host(t, "unmerge", line=old.id)
    assert of(into) is None and of(old.id) == 90
    add(t, 7, NOW, line=old.id)
    assert sum(x.get("side", 0) for x in view(t)["ledger"]) == 90
    check(t)


def test_a_table_of_the_older_version_loads():
    t = bank_table(side="squid", side_amount=20)
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    del state["side_in"]
    t = Table.load(state, hand, t.clock, NOW)
    assert t.side_in == {} and all("side" not in x for x in view(t)["ledger"])


# --- everything at once ---

@pytest.mark.parametrize("seed", range(10))
def test_a_wild_evening(seed, monkeypatch):
    """Every side game and the bank, small stacks, some limits, people who go and come back, restarts. After every step the ledger adds up."""
    rng, now, new = random.Random(seed), NOW, 5
    print("seed", seed)
    real = Table._from_bankroll

    def pay(t, p, amount, at):
        real(t, p, amount, at)
        side = sys._getframe(1).f_code.co_name != "_house_end"
        assert amount > 0 and (side or not p.limit or p.bought_in <= p.limit), "a bank took them past their own limit"
    monkeypatch.setattr(Table, "_from_bankroll", pay)
    t = make(5, Clock(turn=30, bank=5, between_hands=6), games=["nlhe", "plo"], choice="hand", house=True, side=("squid", "stand")[seed % 2], side_amount=20, squids=(0, 3, 6, 12)[seed % 4], bounty_card=60, hot_streak=40, rake=(0, 5)[seed // 2 % 2])
    for p in t.people.values():
        host(t, "set_stack", person=p.id, stack=rng.choice([20, 60, 150, 400]))
        p.limit = rng.choice([None, None, p.bought_in, p.bought_in + 70, 2000])
    host(t, "start")
    debts, rounds, voids, events, came, said = 0, 0, 0, [], [], []
    for _ in range(25000):
        if _ >= 2500 and debts > 3 and rounds > 5:
            break  # the cards decide how often there is a debt or a bank
        now += rng.choice([0, .5, 3])
        people = [p for p in t.people.values() if p.token]
        p, roll = rng.choice(people), rng.random()
        try:
            if roll < .02 and len(people) > 3:
                send(t, p, "leave", now)
            elif roll < .03 and len(people) > 3:
                host(t, "kick", now, person=p.id)
            elif roll < .06 and len(people) < 7:
                new += 1
                gone = [g["person"] for g in t.gone]
                add(t, new, now, stack=rng.choice([30, 200]), **({"line": rng.choice(gone)} if gone and rng.random() < .7 else {}))
            elif roll < .09:
                send(t, p, "rebuy", now, amount=rng.randint(20, 200), **({"limit": p.bought_in + 300} if rng.random() < .3 else {}))
            elif roll < .11:
                send(t, p, "bankroll", now, limit=rng.choice([None, p.bought_in + rng.randint(0, 200), rng.randint(1, 500)]))
            elif roll < .12:
                host(t, "set_stack", now, person=p.id, stack=rng.choice([0, 15, 100, 300]))
            elif roll < .14:
                t = reload(t, now)
                t.restored(now, 0)
                for q in t.people.values():
                    if q.token:
                        t.set_online(q.id, True, now)
            else:
                for q in people:
                    v = json.loads(json.dumps(view(t, q, now)))
                    if not bots.asked(v):
                        continue
                    h, offer = v["house"] or {}, v["choosing"] and v["choosing"].get("yours") and v["choosing"]["house"]
                    if offer and rng.random() < .5:
                        game = rng.choice(offer["games"])
                        n = min(offer["most"][game], rng.choice([20, 100, 600]))
                        m = {"type": "house_open", "game": game, "max_bet": n - n % 2}
                    elif h.get("most") and rng.random() < .7:
                        spot = rng.choice(list(h["most"]))
                        m = {"type": "house_bet", "hand": h["hand"], "amount": h["most"][spot], "spot": spot}
                    elif h.get("legal") and rng.random() < .5:
                        m = {"type": "house_act", "turn_id": v["turn_id"], "action": rng.choice([k for k in ("hit", "stand", "double", "split") if h["legal"][k]])}
                    else:
                        m = bots.reply(v, rng)
                    t.command(q.id, m, now)
                    break
        except Refused:
            pass
        t.tick(now)
        for e in t.events:
            debts += e["event"] == "chips" and e["why"] == "side"
            rounds += e["event"] == "house_end"
            voids += e["event"] == "void"
            assert e["event"] != "side" or not e["missing"], "a winner was not paid"
            if e["event"] == "chips" and e["why"] == "side":
                came.append(e["change"])
        # Whenever something comes out of a bankroll it is told in the log.
        said += [x for x in t.log if x["text"].find("from the bankroll") > 0 and x not in said]
        events, t.events = events + t.events, []
        v = view(t, now=now)
        assert sum(x["net"] for x in v["ledger"]) == 0 and all(x["stack"] >= 0 and 0 <= x.get("side", 0) <= max(0, x["bought_in"]) for x in v["ledger"])
        assert all(q["stack"] >= 0 for q in v["people"]) and all(n >= 0 for n in t.aside.values())
        if _ % 25 == 0:
            lines, wrong = replay(events)
            assert not wrong and lines == v["ledger"], wrong
    lines, wrong = replay(events)
    assert not wrong and lines == view(t, now=now)["ledger"], wrong
    check_fields(events)
    assert sorted(came) == sorted(int(x["text"].split(" of it from")[0].split()[-1].replace(",", "")) for x in said)
    assert not voids
    enough(debts > 3 and rounds > 5, (debts, rounds))
