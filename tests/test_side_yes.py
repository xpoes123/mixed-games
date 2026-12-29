"""Side games start when everybody who plays has said yes to exactly their terms, and nobody else ever pays for one."""
import json
import random
from collections import defaultdict

import pytest

from poker.table import Clock, Refused, SeatRequest, Table, digest, parse
from conftest import enough
from test_gamelog import check_fields, replay
from test_sides import check, end_hand, stacks, won
from test_table import NOW, add, all_in, code, make, move, person


def cmd(t, i, type, now=NOW, **fields):
    return t.command(person(t, i).id, {"type": type, **fields}, now)


def say(t, i, ok=True, game=0, now=NOW):
    cmd(t, i, "side_answer", now, terms=mine(t, i)[game]["terms"], ok=ok)


def mine(t, i):
    return t.view_for(person(t, i).id, NOW)["you"]["sides"]


def said(t):
    """What the host sees of who is not in, by seats."""
    return [{k: [t.people[pid].seat for pid in x[k]] for k in ("no", "open")} for x in t.state_for(t.host, NOW)["sides_said"]]


def deal(t):
    """The next hand, after this one has been folded."""
    end_hand(t)
    t.tick(t.next_at)
    assert t.hand
    return sorted(t.dealt)


def playing(n=4, **settings):
    t = make(n, Clock(between_hands=6))
    cmd(t, 0, "start")
    if settings:
        cmd(t, 0, "settings", **settings)
    return t


SQUID = {"side": "squid", "side_amount": 50, "squids": 8}


def test_it_starts_when_all_have_said_yes():
    t = playing(**SQUID)
    assert t.hand and mine(t, 1) == [{"terms": "squid:50:8", "answer": None, "ask": True, "over": 0}] and mine(t, 0)[0]["answer"] is True  # who sets it is in
    assert t.state_for(t.host, NOW)["sides"] == {"asked": [{"terms": "squid:50:8", "game": "squid", "amount": 50, "squids": 8, "most": 400}], "on": [], "wait": []}
    say(t, 1)
    say(t, 2)
    assert said(t) == [{"no": [], "open": [3]}]
    assert deal(t) == [0, 1, 2, 3] and not t.round and not t.on, "no answer is no yes, and holds nothing up"
    say(t, 3)
    assert not t.round  # from the next hand
    deal(t)
    assert t.on == {"side": "squid:50:8"} and t.round["need"] == 400 and len(t.round["people"]) == 4
    won(t, [0])
    t._deal(NOW)
    assert said(t) == [{"no": [], "open": []}]  # once, and not for each round
    check(t)


def test_one_is_not_in():
    t = playing(**SQUID)
    for i, ok in ((1, True), (2, False), (3, True)):
        say(t, i, ok)
    deal(t)
    assert not t.on and said(t) == [{"no": [2], "open": []}] and mine(t, 2)[0] == {"terms": "squid:50:8", "answer": False, "ask": False, "over": 0}
    v = t.view_for(person(t, 1).id, NOW)
    assert "sides_said" not in v and v["sides"]["on"] == [], "who is not in is for the host"
    assert code(cmd, t, 1, "side_ask", terms="squid:50:8") == "forbidden" and code(cmd, t, 0, "side_ask", terms="squid:50:9") == "side_stale"
    cmd(t, 0, "side_ask", terms="squid:50:8")
    assert said(t) == [{"no": [], "open": [2]}] and mine(t, 2)[0]["ask"] and not mine(t, 1)[0]["ask"]
    say(t, 2, False)
    cmd(t, 0, "settings", side_amount=20)  # another amount: everybody is asked anew
    assert said(t) == [{"no": [], "open": [1, 2, 3]}] and code(cmd, t, 1, "side_answer", terms="squid:50:8", ok=True) == "side_stale"
    for i in (1, 2, 3):
        say(t, i)
    deal(t)
    assert t.round["amount"] == 20 and t.round["need"] == 160
    cmd(t, 0, "settings", title="Another name")
    deal(t) if t.hand else None
    assert t.on and said(t) == [{"no": [], "open": []}]


def test_wanting_out_is_for_the_next_round():
    t = playing(**SQUID)
    all_in(t)
    deal(t)
    won(t, [0])
    say(t, 1, False)
    assert t.round and t.on and t.log[-1]["text"] == "Squid stops after this round: not everybody is in any more"
    won(t, [2])
    before = stacks(t)[1]
    assert won(t, [3]) is None and stacks(t)[1] == before - 150  # played to its end, and paid
    t._schedule(NOW)
    t._deal(NOW)
    assert not t.on and not t.round
    say(t, 1)
    deal(t)
    assert t.round


def test_the_card_and_the_streak():
    t = playing(3, bounty_card=20, hot_streak=10)
    v = t.state_for(t.host, NOW)["sides"]["asked"]
    assert [(x["game"], x["amount"], x["most"]) for x in v] == [("card", 20, 20), ("streak", 10, None)]
    say(t, 1, game=0)
    say(t, 2, game=0)
    say(t, 1, game=1)
    deal(t)
    assert t.named and t.on == {"card": "card:20:0"} and not t.streak
    end_hand(t)
    assert not t.streak
    say(t, 2, game=1)
    t._deal(NOW)
    assert set(t.on) == {"card", "streak"}
    say(t, 1, False, game=0)
    assert t.named and t.on["card"]  # the hand was dealt with it
    deal(t)
    assert not t.named and set(t.on) == {"streak"} and t.streak["won"] >= 1


def as_host(t, raw, now):
    """With a seat or without."""
    return (t.command if t.host in t.people else t.watch_command)(t.host, raw, now)


@pytest.mark.parametrize("ok", [True, False])
def test_back_from_away_is_asked_before_the_deal(ok):
    t = make(4, Clock(between_hands=6))
    cmd(t, 3, "sit_out")
    cmd(t, 0, "start")
    cmd(t, 0, "settings", **SQUID)
    assert not mine(t, 3)[0]["ask"] and said(t) == [{"no": [], "open": [1, 2]}]
    say(t, 1)
    say(t, 2)
    assert deal(t) == [0, 1, 2] and t.round
    cmd(t, 3, "sit_in")
    assert mine(t, 3)[0]["ask"]
    assert deal(t) == [0, 1, 2] and t.state_for(t.host, NOW)["sides"]["wait"] == [person(t, 3).id]
    say(t, 3, ok)
    end_hand(t)
    t.round and t._end_round(NOW)
    t._schedule(NOW)
    t._deal(NOW)
    assert sorted(t.dealt) == [0, 1, 2, 3] and bool(t.round) == bool(t.on) == ok


def test_two_players_and_one_has_not_said():
    """Nobody can be dealt in. A no ends the game, and the hands go on."""
    t = make(2, Clock(between_hands=6), bounty_card=5)
    add(t, 2)
    cmd(t, 2, "sit_out")
    cmd(t, 0, "start")
    assert t.on
    cmd(t, 1, "sit_out")
    end_hand(t)
    person(t, 2).sitting_out, t.said = False, {pid: x for pid, x in t.said.items() if pid != person(t, 2).id}
    t.tick(NOW + 60)
    assert not t.hand and t.state_for(t.host, NOW)["sides"]["wait"] == [person(t, 2).id]
    say(t, 2, False, now=NOW + 60)
    t.tick(NOW + 120)
    assert t.hand and not t.on and not t.named


def ask_in(t, i, **fields):
    t.request(digest(str(i)), parse(SeatRequest, {"name": f"P{i}", **fields}), None, NOW)
    cmd(t, 0, "approve", request=list(t.requests)[-1])
    return person(t, i)


def test_taking_a_seat_is_a_yes_to_what_one_was_told():
    t = playing(3, **SQUID)
    all_in(t)
    deal(t)
    told = t.status_for("x", NOW)["sides"]
    assert told == {"cents": False, "games": [{"terms": "squid:50:8", "game": "squid", "amount": 50, "squids": 8, "most": 400}]}
    assert t._must_say(ask_in(t, 3)) and t._must_say(ask_in(t, 4, sides=["squid:50:9", "card:5:0"]))  # an older page, and other terms
    new = ask_in(t, 5, sides=[told["games"][0]["terms"]])
    assert not t._must_say(new) and mine(t, 5)[0]["answer"] is True and new.id not in t.round["people"]
    assert deal(t) == [0, 1, 2, 5]


def test_only_oneself_is_told_how_far_over_the_limit_it_goes():
    t = make(3, Clock(between_hands=6))
    cmd(t, 1, "bankroll", limit=1250)
    cmd(t, 0, "start")
    cmd(t, 0, "settings", hot_streak=5, **SQUID)
    assert [x["over"] for x in mine(t, 1)] == [150, 0] and [x["over"] for x in mine(t, 0)] == [0, 0]
    assert "1250" not in json.dumps(t.state_for(t.host, NOW)["sides"]) + json.dumps(t.state_for(t.host, NOW)["sides_said"])


def test_a_restart_and_a_stored_table():
    t = playing(3, **SQUID)
    say(t, 1)
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    assert said(t) == [{"no": [], "open": [2]}] and not t.on
    say(t, 2)
    deal(t)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["said"], state["on"]
    t = Table.load(state, hand, t.clock, NOW)  # of a version that did not ask
    assert t.on == {"side": "squid:50:8"} and said(t) == [{"no": [], "open": []}]
    assert t._must_say(ask_in(t, 3))


def test_other_units_ask_nobody_again():
    t = make(3, side="squid", side_amount=10, bounty_card=5)
    cmd(t, 0, "settings", cents=True, stakes={"small_blind": 10, "big_blind": 20})
    assert [x["terms"] for x in mine(t, 1)] == ["squid:1000:0", "card:500:0"] and all(x["answer"] for x in mine(t, 1))


@pytest.mark.parametrize("seed", range(10))
def test_nobody_pays_who_has_not_said_yes_to_these_numbers(seed):
    """Everybody answers as they like, or not at all; the host changes things; people go, come, sit out and in. From the game log: who paid, and to what they had said yes."""
    rng, now, new, events = random.Random(seed), NOW, 5, []
    t = make(5, Clock(turn=30, bank=5, between_hands=6), side=rng.choice(["squid", "stand"]), side_amount=30, bounty_card=25)
    cmd(t, 0, "start")
    for n in range(15000):
        if n >= 1500 and sum(e["event"] == "side" and bool(e["moves"]) for e in events) > 3:
            break  # the cards decide how often somebody pays
        now += rng.choice([.5, 3])
        people = [p for p in t.people.values() if p.token]
        p, roll = rng.choice(people), rng.random()
        try:
            if roll < .01 and len(people) > 3:
                t.command(p.id, {"type": "leave"}, now)
            elif roll < .02 and len(people) < 6:
                new += 1
                terms = list(t._asks().values())
                t.request(digest(str(new)), parse(SeatRequest, {"name": f"P{new}", "sides": rng.choice([[], terms, terms])}), None, now)
                as_host(t, {"type": "approve", "request": list(t.requests)[-1]}, now)
                t.set_online(t.person(digest(str(new))).id, True, now)
            elif roll < .03:
                t.command(p.id, {"type": rng.choice(["sit_out", "sit_in", "sit_in"])}, now)
            elif roll < .035:
                as_host(t, {"type": "settings", **rng.choice([{"side": "off"}, {"side": "squid", "side_amount": rng.choice([10, 30]), "squids": rng.choice([0, 4, 6])}, {"side": "stand", "side_amount": 20},
                                                                       {"bounty_card": rng.choice([0, 15])}, {"hot_streak": rng.choice([0, 10])}])}, now)
            elif roll < .04:
                as_host(t, {"type": "side_ask", "terms": rng.choice(list(t._asks().values()) or ["x"])}, now)
            elif roll < .05:
                t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, now)
                t.restored(now, 0)
                for q in t.people.values():
                    q.token and t.set_online(q.id, True, now)
            elif roll < .25 and (asks := t._my_sides(p)):
                x = rng.choice(asks)
                if x["ask"] or rng.random() < .1:
                    t.command(p.id, {"type": "side_answer", "terms": x["terms"], "ok": rng.random() < .95}, now)
            elif not p.stack and not t.hand:
                as_host(t, {"type": "set_stack", "person": p.id, "stack": rng.choice([30, 500])}, now)
            elif t.hand and t._actor():
                legal = t.hand.legal()
                if legal["raise"] and rng.random() < .1:
                    move(t, legal["raise"]["kind"], now, amount=legal["raise"]["max"])
                else:
                    move(t, "check" if legal["check"] else rng.choice(["fold", "call"]), now)
        except Refused:
            pass
        t.tick(now)
        events, t.events = events + t.events, []
        assert sum(x["net"] for x in t.state_for(t.host, now)["ledger"]) == 0 and all(q.stack >= 0 for q in t.people.values())
    yes, on, dealt, ring, paid = defaultdict(set), {}, {}, None, 0
    for e in events:
        if e["event"] == "side_answer":
            for terms in e["terms"]:
                (yes[e["person"]].add if e["ok"] else yes[e["person"]].discard)(terms)
        elif e["event"] == "side_on":
            on["side" if e["terms"][:2] in ("sq", "st") and e["terms"][:6] != "streak" else e["terms"].split(":")[0]] = e["terms"]
        elif e["event"] == "round":
            ring = on["side"], set(e["people"]), e["need"]
            assert ring[0].split(":")[:2] == [e["kind"], str(e["amount"])] and all(ring[0] in yes[pid] for pid in ring[1])
        elif e["event"] == "deal" and not e["flip"]:
            dealt = {p["person"]: set(yes[p["person"]]) for p in e["players"]}
        elif e["event"] == "side" and e["moves"]:
            paid += 1
            by = defaultdict(int)
            for m in e["moves"]:
                by[m["from"]] += m["amount"]
            assert not e["missing"]
            if e["kind"] in ("squid", "stand"):
                assert set(by) == {e["person"]} and by[e["person"]] <= ring[2] and (e["person"] in ring[1] or e["left"])
            else:
                assert all(on[e["kind"]] in dealt[pid] for pid in by)
    enough(paid > 3, (paid, "payments"))
    check_fields(events)
    lines, wrong = replay(events)
    assert not wrong and lines == t.state_for(t.host, now)["ledger"]
