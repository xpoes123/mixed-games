"""Flips, the public roll on the river, and sitting out."""
import asyncio
import json
import random
import re
from collections import Counter

import pytest

from poker import handfile
from poker import table as mod
from poker.engine import Hand
from poker.games import READY, Stakes
from poker.table import Clock, Refused, Table
from test_gamelog import check_fields, replay
from test_handfile import JS_GAMES, node, record
from test_ledger import balanced
from test_sync import Net, heard, newest, say
from test_table import NOW, add, code, host, make, move, person, total


def send(t, p, type, now=NOW, **m):
    return t.command(p.id, {"type": type, **m}, now)


def due(t, now=NOW):
    """What the server's timer does."""
    while (at := t.next_event(now)) is not None and at <= now:
        t.tick(now)


def view(t, p=None, now=NOW):
    return t.view_for(p.id if p else t.host, now)


def reload(t, now=NOW):
    return Table.load(*json.loads(json.dumps(t.dump())), t.clock, now)


def flip(t, yes, amount=100, now=NOW):
    host(t, "flip_start", now, amount=amount)
    due(t, now)
    for i in range(len(t.people)):
        if t.flip and person(t, i).id in t._flippers():
            send(t, person(t, i), "flip_join", now, yes=i in yes)
    due(t, now)


# --- flips ---

def test_a_flip_from_start_to_end():
    t = make(4)
    host(t, "flip_start", amount=300)
    assert view(t)["flip"] is None and view(t)["flip_next"] == 300
    due(t)
    ids = [person(t, i).id for i in range(4)]
    assert view(t)["flip"] == {"amount": 300, "game": "nlhe", "deadline": int((NOW + 15) * 1000), "in": [], "yours": None, "eligible": ids}
    send(t, person(t, 1), "flip_join", yes=True)
    send(t, person(t, 0), "flip_join", yes=True)
    send(t, person(t, 2), "flip_join", yes=True)
    send(t, person(t, 2), "flip_join", yes=False)
    due(t)
    v = view(t, person(t, 2))
    assert v["flip"]["in"] == ids[:2] and v["flip"]["yours"] is False and view(t, person(t, 3))["flip"]["yours"] is None
    send(t, person(t, 3), "flip_join", yes=False)
    due(t)
    v = view(t)
    hand = v["hand"]
    assert v["flip"] is None and hand["kind"] == "flip" and hand["game"] == "nlhe" and hand["done"] and len(hand["board"]) == 5
    assert [p["seat"] for p in hand["players"]] == [0, 1] and all(p["shown"] and len(p["cards"]) == 2 for p in hand["players"])
    assert hand["pot"] == 600 and Counter(e["type"] for e in hand["log"])["ante"] == 2 and "legal" not in v
    assert {e["type"] for e in hand["log"]} <= {"ante", "street", "show", "win"}
    assert sorted(p["stack"] for p in v["people"]) in ([700, 1000, 1000, 1300], [1000] * 4)
    balanced(t)
    assert v["history"][-1]["kind"] == "flip" and t.status == "waiting" and v["next_hand_at"] is None


def test_nobody_is_in_without_their_yes():
    for yes in ((), (1,)):
        t = make(3)
        flip(t, yes)
        assert not t.flip and not t.hand and not t.history and "The flip is off" in t.log[-1]["text"]
    t = make(3)
    host(t, "flip_start", amount=10)
    due(t)
    send(t, person(t, 1), "flip_join", yes=True)
    send(t, person(t, 2), "flip_join", yes=True)
    due(t, NOW + 14.9)
    assert not t.history
    due(t, NOW + 15)  # the host said nothing
    assert {p["seat"] for p in t.history[-1]["players"]} == {1, 2}


def test_who_may_join():
    t = make(4)
    host(t, "set_stack", person=person(t, 1).id, stack=99)
    send(t, person(t, 2), "sit_out")
    t.set_online(person(t, 3).id, False, NOW)
    assert code(host, t, "flip_start", amount=1001) == "flip_too_big"
    assert code(send, t, person(t, 0), "flip_join", yes=True) == "no_flip"
    host(t, "flip_start", amount=100)
    assert code(host, t, "flip_start", amount=100) == "flip_open" and code(send, t, person(t, 0), "flip_join", yes=True) == "no_flip"
    due(t)
    assert view(t)["flip"]["eligible"] == [person(t, 0).id, person(t, 2).id]
    for i in (1, 3):
        assert code(send, t, person(t, i), "flip_join", yes=True) == "forbidden"
    send(t, person(t, 0), "flip_join", yes=True)
    send(t, person(t, 2), "flip_join", yes=True)
    host(t, "set_stack", person=person(t, 0).id, stack=50)  # no longer able
    assert view(t)["flip"]["in"] == [person(t, 2).id]
    due(t)
    assert not t.flip and not t.history
    assert person(t, 2).sitting_out
    for bad in (0, -5, 1.5, "10", 10**8):
        assert code(host, t, "flip_start", amount=bad) == "invalid"


def test_a_flip_waits_for_the_hand_and_for_the_time_to_look_at_it():
    t = make(3)
    host(t, "start")
    button = t.button
    host(t, "flip_start", amount=50)
    due(t)
    assert t.hand and view(t)["flip"] is None and view(t)["flip_next"] == 50
    while t.hand:
        move(t, "fold")
    due(t)
    assert view(t)["flip"] and t.next_at is None
    for i in range(3):
        send(t, person(t, i), "flip_join", yes=True)
    due(t, NOW + 5.9)
    assert t.flip and "kind" not in view(t)["hand"]
    before = t.hands_in_game, t.button, [p.bank for p in t.people.values()]
    due(t, NOW + 6)
    assert t.history[-1]["kind"] == "flip" and (t.hands_in_game, t.button, [p.bank for p in t.people.values()]) == before
    assert t.next_at == t.own_until > NOW + 16  # it has a whole board to show
    due(t, t.next_at)
    assert t.hand and not t.hand.flip and t.button == (button + 1) % 3
    balanced(t)


def test_cancel_pause_and_restart():
    t = make(3)
    host(t, "start")
    while t.hand:
        move(t, "fold")
    host(t, "flip_start", amount=50)
    host(t, "flip_cancel")
    assert code(host, t, "flip_cancel") == "no_flip" and t.next_at == NOW + 6
    host(t, "pause")
    host(t, "flip_start", amount=50, now=NOW + 60)
    due(t, NOW + 60)
    send(t, person(t, 1), "flip_join", yes=True)
    t = reload(t, NOW + 74)
    assert view(t, person(t, 1))["flip"]["yours"] is True
    due(t, NOW + 76)
    send(t, person(t, 2), "flip_join", yes=True)  # the server was away: a little more time
    due(t, NOW + 84)
    assert t.history[-1]["kind"] == "flip" and t.status == "paused" and t.next_at is None


def test_leaving_and_losing_the_connection_take_the_yes_along():
    t = make(4)
    host(t, "flip_start", amount=50)
    due(t)
    for i in range(3):
        send(t, person(t, i), "flip_join", yes=True)
    send(t, person(t, 1), "leave")
    t.set_online(person(t, 2).id, False, NOW)
    send(t, person(t, 3), "flip_join", yes=True)
    due(t)
    assert {p["seat"] for p in t.history[-1]["players"]} == {0, 3}


@pytest.mark.parametrize("seed", range(40))
def test_flip_chips_files_and_storage(seed):
    rng = random.Random(seed)
    seats = sorted(rng.sample(range(6), rng.randint(2, 6)))
    start = {s: rng.randint(1, 500) for s in seats}
    amount = rng.randint(1, min(start.values()))
    h = Hand.new("f", "nlhe", list(start.items()), rng.choice(seats), Stakes(), False, amount)
    v = h.view(None)
    assert h.done and v["kind"] == "flip" and v["pot"] == amount * len(seats) and sum(h.stacks().values()) == sum(start.values())
    won = Counter()
    for w in h.wins:
        won[w["seat"]] += w["amount"]
    assert h.stacks() == {s: start[s] - amount + won[s] for s in h.stacks()} and max(won.values()) - min(won.values()) <= 1
    assert Hand.load(json.loads(json.dumps(h.dump()))).view(seats[0]) == h.view(seats[0])
    f = handfile.dump_hand(h, seat=seats[0])
    assert f["v"] == 1 and f["stakes"]["ante"] == amount and {s["stack"] for s in f["seats"]} == {amount}
    assert handfile.loads(handfile.dumps(f)) == ([f], [])
    for bad in (0, min(start.values()) + 1, 1.0, True):
        with pytest.raises(ValueError):
            Hand.new("f", "nlhe", list(start.items()), seats[0], Stakes(), False, bad)


# --- the roll ---

def facing_a_bet(t, bet=100):
    """On the river, everyone but the last has bet or called."""
    host(t, "start")
    while t.hand.street is None or t.hand.view(None)["street"] not in ("river", "centre"):
        move(t, "check" if t.hand.legal()["check"] else "call")
    move(t, "bet", amount=bet)
    while not t.hand.last_call:
        move(t, "call")
    return t


def offer(t, call=40, now=NOW, p=None, **m):
    return send(t, p or t._actor(), "roll_offer", now, **{"turn_id": t.turn_id, "call": call, **m})


def answer(t, yes=True, now=NOW, who=None):
    for pid in who or list(t.offer["answers"]):
        send(t, t.people[pid], "roll_answer", now, yes=yes)


def rolls(monkeypatch, value):
    monkeypatch.setattr(mod.secrets, "randbelow", lambda n: value - 1)


def held(t):
    """Seat -> cards, from inside the engine."""
    return {s: {c for c, _ in t.hand.held[i]} for i, s in enumerate(t.hand.seats)}


def seen(t, pid):
    """Every card in all that this person is sent."""
    return set(re.findall(r'"card": "(..)"', json.dumps(t.view_for(pid, NOW))))


def test_every_roll_plays_what_it_says(monkeypatch):
    start = facing_a_bet(make(3))
    offer(start, 40)
    state, seats = json.dumps(start.dump()), dict(start.dealt)
    for roll in range(1, 101):
        t = Table.load(*json.loads(state), start.clock, NOW)
        caller, hands = t._actor(), held(t)
        rolls(monkeypatch, roll)
        answer(t)
        picked = "call" if roll <= 40 else "fold"
        assert not t.hand and total(t) == 3000
        for pid in seats.values():
            v = view(t, t.people[pid])
            assert v["hand"]["roll"] == v["history"][-1]["roll"] == {"seat": caller.seat, "call": 40, "roll": roll, "picked": picked}
            assert v["hand"]["done"] and v["roll"] is None and "legal" not in v
            # Everybody's hand is open, whatever became of it.
            assert {s["seat"]: {c["card"] for c in s["cards"]} for s in v["hand"]["players"]} == hands
            assert {s["seat"]: s["folded"] for s in v["hand"]["players"]}[caller.seat] == (picked == "fold")
            showdown = {s["seat"] for s in v["hand"]["players"] if s["shown"]}
            assert {int(s): {c["card"] for c in cs} for s, cs in v["shown"].items()} == {s: h for s, h in hands.items() if s not in showdown}
        paid = {s["seat"]: s["stack"] for s in v["hand"]["players"]}[caller.seat]
        assert picked == "call" or paid == 990
        acts = [e for e in t.events if e["event"] == "act"]
        assert (acts[-1]["action"], acts[-1]["by"], acts[-1]["person"]) == (picked, "roll", caller.id)
        check_fields(t.events)


def test_the_roll_is_fair_and_from_secrets():
    n = Counter(mod.secrets.randbelow(100) + 1 for _ in range(20000))
    assert set(n) == set(range(1, 101))


def test_hands_stay_closed_until_the_last_yes(monkeypatch):
    t = facing_a_bet(make(4))
    first = t._actor()
    a, b, c = [p for p in t.people.values() if p is not first]
    hands = held(t)

    def closed():
        board = {x["card"] for x in view(t)["hand"]["board"]}
        for p in t.people.values():
            assert seen(t, p.id) == board | hands[p.seat]
        assert not t.hand.opened and "roll" not in view(t)["hand"]
    closed()
    offer(t)
    closed()
    quiet = view(t, first)
    answer(t, who=[a.id])
    answer(t, False, who=[b.id])
    closed()
    # Two have answered, and only they themselves can see that anything happened.
    assert view(t, first) == quiet
    assert view(t, c)["roll"] == quiet["roll"] == {"seat": first.seat, "call": 40, "deadline": mod._ms(NOW + 10), "yours": None,
                                                    "asked": sorted(p.seat for p in (a, b, c))}
    assert view(t, a)["roll"]["yours"] is True and view(t, b)["roll"]["yours"] is False
    answer(t, who=[b.id])  # changed their mind
    rolls(monkeypatch, 40)
    answer(t, who=[c.id])
    assert all(set().union(*hands.values()) <= seen(t, p.id) for p in t.people.values())


@pytest.mark.parametrize("how", ["no", "silence", "left", "offerer left"])
def test_a_declined_offer_leaks_nothing(how):
    t = facing_a_bet(make(3))
    first = t._actor()
    others = [p for p in t.people.values() if p is not first]
    hands, turn = held(t), t.turn_id
    now = NOW + 12  # 18 seconds of the turn are left
    offer(t, now=now)
    asked = t.turn_id
    assert asked != turn and view(t, first)["timer"] is None and "legal" not in view(t, first)
    assert code(move, t, "call", now) == code(send, t, first, "act", now, turn_id=turn, action="fold") == "stale"
    answer(t, who=[others[0].id])
    if how == "no":
        answer(t, False, now + 4, [others[1].id])
    elif how == "silence":
        assert t.next_event(now) == now + 10
        due(t, now + 9.9)
        assert t.offer
        due(t, now + 10)
    else:
        send(t, others[1] if how == "left" else first, "leave", now + 4)
    assert not t.offer
    then = now + (10 if how == "silence" else 4)
    texts = [x["text"] for x in t.log]
    assert texts.count("The roll was declined") == 1
    declined = [e for e in t.events if e["event"] == "roll_off"]
    assert [set(e) for e in declined] == [{"seq", "at", "event", "number"}]
    check_fields(t.events)
    if how == "offerer left":
        assert not t.hand or t._actor() is not first
        assert not hands[first.seat] & seen(t, others[0].id)
        return
    v = view(t, first)
    assert v["roll"] is None and v["legal"]["roll"] is False and v["legal"]["call"] and t.turn_id not in (turn, asked)
    assert v["timer"]["deadline"] == mod._ms(then + 18)
    board = {x["card"] for x in v["hand"]["board"]}
    assert all(seen(t, p.id) == board | hands[p.seat] for p in t.people.values())
    assert code(offer, t, now=then) == "illegal"  # one per turn
    assert code(send, t, others[0], "roll_answer", yes=True) == "stale"
    send(t, first, "act", then, turn_id=t.turn_id, action="fold")
    if not t.hand:
        assert "roll" not in t.history[-1] and total(t) == sum(x["bought_in"] for x in view(t)["ledger"] if not x["left"]) + sum(
            -x["net"] for x in view(t)["ledger"] if x["left"])


def test_who_may_offer_and_answer():
    t = make(4)
    host(t, "start")
    assert code(offer, t) == "illegal" and view(t, t._actor())["legal"]["roll"] is False
    folded = t._actor()
    move(t, "fold")
    while t.hand.view(None)["street"] != "river":
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert code(offer, t) == "illegal"  # nothing to call
    move(t, "bet", amount=50)
    assert code(offer, t) == "illegal"  # somebody still acts after them
    move(t, "call")
    p = t._actor()
    assert view(t, p)["legal"]["roll"] is True
    assert code(offer, t, p=next(q for q in t.people.values() if q is not p)) == "not_your_turn"
    assert code(offer, t, turn_id="x") == code(offer, t, hand="x") == "stale"
    for bad in (4, 96, 50.0, "50", None, True):
        assert code(offer, t, bad) == "invalid"
    assert code(send, t, folded, "roll_answer", yes=True) == "stale" and not t.offer
    offer(t, 95)
    assert code(send, t, folded, "roll_answer", yes=True) == code(send, t, p, "roll_answer", yes=True) == "forbidden"
    assert view(t, folded)["roll"]["yours"] is None and folded.seat not in view(t)["roll"]["asked"]
    send(t, folded, "leave")  # has nothing to do with it
    assert t.offer


def test_last_call_is_when_a_call_or_a_fold_ends_the_hand():
    """Against trying it on a copy, in every game, with stacks of all sizes."""
    rng, met = random.Random(1), Counter()
    for n in range(600):
        game = rng.choice(list(READY))
        hand = Hand.new(f"h{n}", game, [(i, rng.randint(1, 400)) for i in range(rng.randint(2, 4))], 0, Stakes())
        while not hand.done:
            legal, seat = hand.legal(), hand.to_act
            ends = []
            if legal["call"] and legal["fold"]:
                for action in ("call", "fold"):
                    copy = Hand.load(json.loads(json.dumps(hand.dump())))
                    copy.act(seat, action)
                    ends.append(copy.done)
            on_river = hand.view(None)["street"] in ("river", "centre")
            assert hand.last_call == (on_river and ends == [True, True]), game
            met[game, hand.last_call] += 1
            r = legal["raise"]
            if legal["draw"]:
                hand.act(seat, "draw", cards=[])
            elif r and rng.random() < 0.3:
                hand.act(seat, r["kind"], rng.choice([r["min"], r["max"]]))
            else:
                hand.act(seat, rng.choice(["check"] if legal["check"] else ["call", "call", "fold"] if legal["fold"] else ["call"]))
    assert met["nlhe", True] > 5 and met["plo", True] > 5


def test_the_host_can_turn_it_off():
    t = facing_a_bet(make(3, roll="off"))
    assert view(t)["table"]["roll"] == "off" and code(offer, t) == "illegal" and view(t, t._actor())["legal"]["roll"] is False
    move(t, "fold")
    host(t, "settings", roll="ask")
    assert view(t)["table"]["roll"] == "ask"


def test_the_time_bank_pays_only_for_the_time_before_the_offer(monkeypatch):
    for yes in (True, False):
        t = facing_a_bet(make(2))
        p = t._actor()
        p.bank = 20
        offer(t, now=NOW + 35)  # five seconds into the bank
        due(t, NOW + 44)
        assert t.offer
        answer(t, yes, NOW + 44)
        if yes:
            assert p.bank == 18  # 15 left and 3 for the hand
        else:
            assert view(t, p, NOW + 44)["timer"]["bank_deadline"] == mod._ms(NOW + 59)
            due(t, NOW + 59)
            assert not t.hand and p.sitting_out


def test_the_next_deal_waits_for_the_show():
    t = facing_a_bet(make(3))
    offer(t)
    answer(t)
    assert t.next_at == t.own_until == NOW + 17
    due(t, NOW + 16.9)
    assert not t.hand
    due(t, NOW + 17)
    assert t.hand and "roll" not in view(t)["hand"] and "roll" in view(t)["history"][-1]
    while t.hand:
        move(t, "fold", NOW + 17)
    assert t.next_at == NOW + 23


def test_a_flip_waits_for_the_show_too():
    t = facing_a_bet(make(3))
    host(t, "flip_start", amount=10)
    offer(t)
    answer(t)
    due(t)
    for p in list(t.people.values()):
        send(t, p, "flip_join", yes=True)
    due(t, NOW + 16)
    assert not t.hand and t.history[-1].get("kind") != "flip"
    due(t, NOW + 17)
    assert t.history[-1]["kind"] == "flip" and "roll" not in t.history[-1]


@pytest.mark.parametrize("roll", [1, 100])
@pytest.mark.parametrize("game", ["nlhe", "plo", "plo6", "tictac"])
def test_a_rolled_hand_in_a_file(monkeypatch, roll, game):
    t = facing_a_bet(make(3, games=[game]), 30)
    offer(t, 50)
    copy = Hand.load(json.loads(json.dumps(t.hand.dump())))
    rolls(monkeypatch, roll)
    copy.open_hands()
    copy.act(copy.to_act, "call" if roll == 1 else "fold")
    copy = Hand.load(json.loads(json.dumps(copy.dump())))
    answer(t)
    f = handfile.dump_hand(copy)
    up = {a["seat"]: set(a["cards"]) for a in f["actions"] if a["type"] == "show"}
    assert up == {s: {c for c, _ in copy.held[i]} for i, s in enumerate(copy.seats)}
    hands, wrong = handfile.loads(handfile.dumps(f))
    assert len(hands) == 1 and not wrong
    if game in JS_GAMES:  # and the page writes the same file from what it was sent
        start, viewer = dict(copy.start), copy.seats[0]
        assert node("return h.fromRecord(data);", record(copy, start, viewer, shown=copy.opened_cards())) == handfile.dump_hand(copy, viewer)


def test_never_a_second_roll(tmp_path, monkeypatch):
    """Resends, a disk that fails, and a server that dies right after."""
    async def go():
        net = Net(tmp_path, monkeypatch, clock=Clock(turn=30, bank=0))
        wires = [await net.open(c) for c in await net.seat(2)]
        say(wires[0], id=0, type="start")
        await net.settle()
        for n in range(1, 30):
            w = next(w for w in wires if "legal" in newest(w))
            legal = newest(w)["legal"]
            if legal["roll"]:
                break
            bet = {"action": "bet", "amount": 50} if newest(w)["hand"]["street"] == "river" else {"action": "check" if legal["check"] else "call"}
            say(w, id=n, type="act", turn_id=newest(w)["turn_id"], **bet)
            await net.settle()
        other = next(x for x in wires if x is not w)
        m = {"key": "offeroffer", "type": "roll_offer", "turn_id": newest(w)["turn_id"], "call": 50}
        for i in ("a", "b"):
            say(w, id=i, **m)
        await net.settle()
        assert heard(w, "a")[0]["ok"] and heard(w, "b")[0]["ok"] and sum(e["text"].count("offers a roll") for e in net.table.log) == 1

        await net.stop()  # an open offer lives through a restart, with time to come back
        net.time.now += 60
        net.start()
        w, other = await net.open(w.cookies["__Host-id"]), await net.open(other.cookies["__Host-id"])
        await net.ring()
        assert newest(other)["roll"]["deadline"] >= mod._ms(net.time.now + 10) and "legal" not in newest(w)

        calls, real = [], mod.secrets.randbelow
        monkeypatch.setattr(mod.secrets, "randbelow", lambda n: calls.append(n) or real(n))
        yes = {"key": "yesyesyes", "type": "roll_answer", "turn_id": newest(other)["turn_id"], "yes": True}
        save, net.server.store.save = net.server.store.save, lambda *_: 1 / 0
        sizes = len(w.down), len(other.down)
        say(other, id="lost", **yes)
        await net.settle()
        assert heard(other, "lost") == [{"re": "lost", "error": "server"}] and (len(w.down), len(other.down)) == (sizes[0], sizes[1] + 1)
        assert net.table.offer and not net.table.rolled and not net.table.hand.opened
        net.server.store.save = save
        say(other, id="kept", **yes)
        say(other, id="twice", **yes)
        await net.settle()
        rolled = newest(w)["hand"]["roll"]
        assert heard(other, "kept")[0]["ok"] and heard(other, "twice")[0]["ok"] and len(calls) == 2
        await net.stop()
        net.start()
        w, other = await net.open(w.cookies["__Host-id"]), await net.open(other.cookies["__Host-id"])
        say(other, id="after", **yes)
        say(w, id="late", **m)
        await net.settle()
        assert heard(other, "after")[0]["error"] == heard(w, "late")[0]["error"] == "stale" and len(calls) == 2
        assert newest(w)["hand"]["roll"] == rolled and all("card" in c for p in newest(w)["hand"]["players"] for c in p["cards"])
        await net.stop()
    asyncio.run(go())


def test_a_state_from_before_the_roll_loads():
    t = make(3)
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("roll", "offer", "offered"):
        del state[k]
    t = Table.load({**state, "mixes": {}, "mixes_shown": []}, hand, t.clock, NOW)
    assert view(t)["table"]["roll"] == "ask" and view(t)["roll"] is None


def test_a_rolled_game_adds_up_in_the_log():
    t, now, rng = make(4), NOW, random.Random(3)
    host(t, "start")
    for n in range(60):
        while t.hand:
            legal = t.hand.legal()
            if t._may_roll():
                offer(t, rng.randint(5, 95), now)
                answer(t, rng.random() < 0.8, now)
            elif t.hand.view(None)["street"] == "river" and legal["check"] and legal["raise"]:
                move(t, "bet", now, amount=legal["raise"]["min"])
            else:
                move(t, "check" if legal["check"] else "call", now)
        if n % 3 == 0:
            flip(t, rng.sample(range(4), rng.randint(0, 4)), rng.randint(1, 60), now)
        now += 17
        due(t, now)
        balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == view(t, now=now)["ledger"]
    kinds = Counter(e["event"] for e in t.events)
    assert kinds["roll"] > 20 and kinds["roll_off"] > 3 and kinds["roll_offer"] == kinds["roll"] + kinds["roll_off"]


# --- sitting out ---

def test_sitting_out_never_folds_the_hand_you_are_in():
    t = make(3)
    host(t, "start")
    p = t._actor()
    turn = t.turn_id
    send(t, p, "sit_out")
    assert t._actor() is p and t.turn_id == turn and t.next_event(NOW) >= NOW + 30
    assert view(t, p)["you"]["sitting_out"] and view(t, p)["legal"]["call"]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call")
    s = next(s for s in t.history[-1]["players"] if s["seat"] == p.seat)
    assert not s["folded"] and s["shown"] | s["mucked"]


def test_who_sits_out_blocks_no_deal():
    t = make(4)
    host(t, "start")
    send(t, person(t, 2), "sit_out")
    now = NOW
    for _ in range(4):
        while t.hand:
            move(t, "fold", now)
        now += 6
        due(t, now)
        assert t.hand and person(t, 2).seat not in t.dealt
    send(t, person(t, 1), "sit_out", now)
    send(t, person(t, 3), "sit_out", now)
    while t.hand:
        move(t, "fold", now)
    due(t, now + 60)
    assert not t.hand and t.next_at is None  # one player left: wait
    send(t, person(t, 1), "sit_in", now + 60)
    due(t, now + 66)
    assert set(t.dealt) == {0, 1}
