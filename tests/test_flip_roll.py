"""Flips, the public roll on the river, and sitting out."""
import asyncio
import json
import random
import re
from collections import Counter

import pytest

from conftest import sow
from poker import handfile
from poker import table as mod
from poker.engine import Hand
from poker.games import DOUBLE, READY, Stakes
from poker.table import Clock, Refused, Table
from conftest import enough
from test_engine import choose_cards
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
        while getattr(t.hand, "flip", None) and t.hand.waiting == "throw":  # the dice of a flip in Crayfish, one after the other
            t.tick(t.deadline)


def view(t, p=None, now=NOW):
    return t.state_for(p.id if p else t.host, now)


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
    assert view(t)["flip"] == {"amount": 300, "game": "nlhe", "deadline": int((NOW + 15) * 1000), "in": [], "needs": None, "yours": None, "eligible": ids, "share": 300}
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
    host(t, "set_stack", person=person(t, 1).id, stack=0)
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
    host(t, "set_stack", person=person(t, 0).id, stack=0)  # no longer able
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
    due(t, t.own_until - .1)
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
    assert code(host, t, "flip_cancel") == "no_flip" and t.next_at == t.own_until > NOW + 2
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
    for bad in (0, sorted(start.values())[-2] + 1, 1.0, True):
        with pytest.raises(ValueError):
            Hand.new("f", "nlhe", list(start.items()), seats[0], Stakes(), False, bad)


# --- the roll ---

def facing_a_bet(t, bet=100, begun=False):
    """On the river, everyone but the last has bet or called."""
    if not begun:
        host(t, "start")
    while t.hand.street is None or t.hand.view(None)["street"] not in ("river", "centre", "middle"):
        move(t, "check" if t.hand.legal()["check"] else "call")
    move(t, "bet", amount=bet)
    while not t.hand.last_call:
        move(t, "call")
    return t


def offer(t, call=40, now=NOW, p=None, **m):
    return send(t, p or t._actor(), "roll_offer", now, **{"turn_id": t.turn_id, "call": call, **m})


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
    state, seats = json.dumps(start.dump()), dict(start.dealt)
    for roll in range(1, 101):
        t = Table.load(*json.loads(state), start.clock, NOW)
        caller, hands = t._actor(), held(t)
        rolls(monkeypatch, roll)
        offer(t, 40)
        picked = "call" if roll <= 40 else "fold"
        assert not t.hand and total(t) == 3000
        for pid in seats.values():
            v = view(t, t.people[pid])
            assert v["hand"]["roll"] == v["history"][-1]["roll"] == {"seat": caller.seat, "call": 40, "roll": roll, "picked": picked}
            assert v["hand"]["done"] and "legal" not in v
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


def test_the_roll_is_fair_and_the_chance_is_what_it_says(monkeypatch):
    """Through the table, with a random source that is the same in every run: it stands in for secrets, so what is checked is what the table makes of it."""
    sow(monkeypatch, 1)
    start = facing_a_bet(make(2))
    state, draws, source = json.dumps(start.dump()), [], mod.secrets.randbelow
    monkeypatch.setattr(mod.secrets, "randbelow", lambda n: draws.append((n, source(n))) or draws[-1][1])

    def roll(call):
        t = Table.load(*json.loads(state), start.clock, NOW)
        offer(t, call)
        return t.history[-1]["roll"]
    count = Counter()
    for i in range(3000):
        r = roll(5 + i % 91)
        count[r["roll"]] += 1
        assert r["picked"] == ("call" if r["roll"] <= r["call"] else "fold")
    assert [n for n, _ in draws] == [100] * 3000, "one number out of a hundred for each roll, and from secrets"
    assert set(count) == set(range(1, 101)) and sum((n - 30) ** 2 / 30 for n in count.values()) < 149  # chi squared, 99 degrees: a fair one is above it once in a thousand
    # Whatever the chance: with each of the hundred numbers once, exactly so many of them call, and they are the low ones.
    for call in (5, 6, 33, 50, 94, 95):
        number = iter(range(100))
        monkeypatch.setattr(mod.secrets, "randbelow", lambda n: next(number))
        got = [roll(call) for _ in range(100)]
        assert [r["roll"] for r in got] == list(range(1, 101)) and [r["picked"] for r in got] == ["call"] * call + ["fold"] * (100 - call)


def test_the_number_is_drawn_only_once_the_chance_is_settled(monkeypatch):
    """The host's setting is everybody's consent, so what is left to settle is the chance, by the player whose decision it is. Nothing is drawn before, nor for an offer that is refused."""
    t, off, drawn = make(3), facing_a_bet(make(3, roll="off")), []

    def draw(n):
        drawn.append((t.rolled, t.hand.done, bool(t.hand.opened)))
        return 40
    host(t, "start")
    monkeypatch.setattr(mod.secrets, "randbelow", draw)
    facing_a_bet(t, begun=True)
    p, other = t._actor(), next(q for q in t.people.values() if q is not t._actor())
    for q in t.people.values():
        assert "roll" not in view(t, q)["hand"]
    t.tick(NOW + 1)
    refused = [code(offer, t, 40, p=other), code(offer, t, 40, turn_id="x"), *(code(offer, t, bad) for bad in (4, 96, None, 40.5)), code(send, t, p, "roll_offer", turn_id=t.turn_id)]
    refused.append(code(offer, off, 40))
    assert refused == ["not_your_turn", "stale", *["invalid"] * 5, "illegal"] and not drawn
    turn = t.turn_id
    offer(t, 41)
    assert drawn == [(None, False, False)] and view(t)["hand"]["roll"] == {"seat": p.seat, "call": 41, "roll": 41, "picked": "call"}
    assert code(offer, t, 95, p=p, turn_id=turn) == "stale" and len(drawn) == 1, "a better chance after the number is known"


def test_hands_open_only_by_a_roll_and_never_a_folded_one(monkeypatch):
    """Privacy rule 16."""
    t = make(5)
    host(t, "start")
    folded = t._actor()
    move(t, "fold")
    while t.hand.view(None)["street"] != "river":
        move(t, "check" if t.hand.legal()["check"] else "call")
    hands, others = held(t), [p for p in t.people.values() if p is not folded]

    def closed():
        board = {x["card"] for x in view(t)["hand"]["board"]}
        for p in others:
            assert seen(t, p.id) == board | hands[p.seat]
        assert seen(t, folded.id) <= board | hands[folded.seat]
        assert not t.hand.opened and not t.rolled and "roll" not in view(t)["hand"]
    assert code(offer, t) == "illegal"  # nothing to call
    closed()
    move(t, "bet", amount=50)
    while not t.hand.last_call:
        assert code(offer, t) == "illegal"  # somebody still acts after them
        closed()
        move(t, "call")
    first = t._actor()
    assert code(offer, t, p=folded) == code(offer, t, p=next(p for p in others if p is not first)) == "not_your_turn"
    assert code(offer, t, turn_id="x") == code(offer, t, hand="x") == "stale"
    for bad in (4, 96, 50.0, "50", None, True):
        assert code(offer, t, bad) == "invalid"
    closed()
    assert view(t, first)["legal"]["roll"] is True
    rolls(monkeypatch, 41)
    offer(t)  # nobody is asked: one command, and the hand is over
    open_now = set().union(*(hands[p.seat] for p in others))
    for p in t.people.values():
        assert open_now <= seen(t, p.id) and view(t, p)["hand"]["roll"]["roll"] == 41 and view(t, p)["hand"]["done"]
        assert p is folded or not hands[folded.seat] & seen(t, p.id)


def test_a_roll_does_not_wait_for_somebody_who_left(monkeypatch):
    t = facing_a_bet(make(3))
    first = t._actor()
    gone = next(p for p in t.people.values() if p is not first)
    send(t, gone, "leave")
    assert t.hand and view(t, first)["legal"]["roll"] is True
    rolls(monkeypatch, 100)
    offer(t)
    assert not t.hand and view(t, first)["hand"]["roll"]["picked"] == "fold" and gone.id not in t.people
    assert sum(x["net"] for x in view(t, first)["ledger"]) == 0
    check_fields(t.events)


def test_an_answer_from_an_old_page_changes_nothing():
    t = facing_a_bet(make(3))
    before = json.dumps(t.dump())
    for p in t.people.values():
        assert code(send, t, p, "roll_answer", yes=True, turn_id=t.turn_id) == code(send, t, p, "roll_answer", yes=False) == "stale"
    assert json.dumps(t.dump()) == before


def test_last_call_is_when_a_call_or_a_fold_ends_the_hand():
    """Against trying it on a copy, in every game, with stacks of all sizes."""
    rng, met = random.Random(1), Counter()
    for n in range(150 * len(READY)):
        game = rng.choice(list(READY))
        hand = Hand.new(f"h{n}", game, [(i, rng.randint(1, 400)) for i in range(rng.randint(2, 4))], 0, Stakes(), double=game in DOUBLE and rng.random() < .3)
        while not hand.done:
            legal, seat = hand.legal(), hand.to_act
            ends, on_river = [], hand.view(None)["street"] in ("river", "centre", "middle")
            if on_river and legal["call"] and legal["fold"]:  # before that it is never the last call, whatever a copy would do
                for action in ("call", "fold"):
                    copy = Hand.load(json.loads(json.dumps(hand.dump())))
                    copy.act(seat, action)
                    ends.append(copy.done)
            assert hand.last_call == (on_river and ends == [True, True]), game
            met[game, hand.last_call] += 1
            r = legal["raise"]
            if choose_cards(hand, rng):
                pass
            elif legal["draw"]:
                hand.act(seat, "draw", cards=[])
            elif r and rng.random() < 0.3:
                hand.act(seat, r["kind"], rng.choice([r["min"], r["max"]]))
            else:
                hand.act(seat, rng.choice(["check"] if legal["check"] else ["call", "call", "fold"] if legal["fold"] else ["call"]))
    enough(met["nlhe", True] > 5 and met["plo", True] > 5, met)


def test_the_host_can_turn_it_off():
    t = facing_a_bet(make(3, roll="off"))
    assert view(t)["table"]["roll"] == "off" and code(offer, t) == "illegal" and view(t, t._actor())["legal"]["roll"] is False
    host(t, "settings", roll="ask")  # not in the middle of a hand that began without it
    assert view(t)["table"]["roll"] == "off" and code(offer, t) == "illegal" and not t.hand.opened
    move(t, "fold")
    assert view(t)["table"]["roll"] == "ask"


def test_the_time_bank_pays_until_the_roll():
    t = facing_a_bet(make(2))
    p = t._actor()
    p.bank = 20
    offer(t, now=NOW + 35)  # five seconds into the bank
    assert p.bank == 18  # 15 left and 3 for the hand


def test_the_next_deal_waits_for_the_show():
    t = facing_a_bet(make(3))
    offer(t)
    at = t.next_at
    assert at == t.own_until and NOW + 17 < at < NOW + 19
    due(t, at - .1)
    assert not t.hand
    due(t, at)
    assert t.hand and "roll" not in view(t)["hand"] and "roll" in view(t)["history"][-1]
    while t.hand:
        move(t, "fold", at)
    assert at + 2 < t.next_at == t.own_until < at + 4


def test_a_flip_waits_for_the_show_too():
    t = facing_a_bet(make(3))
    host(t, "flip_start", amount=10)
    offer(t)
    due(t)
    for p in list(t.people.values()):
        send(t, p, "flip_join", yes=True)
    at = t.own_until
    due(t, at - 1)
    assert not t.hand and t.history[-1].get("kind") != "flip"
    due(t, at)
    assert t.history[-1]["kind"] == "flip" and "roll" not in t.history[-1]


@pytest.mark.parametrize("roll", [1, 100])
@pytest.mark.parametrize("game", ["nlhe", "plo", "plo6", "tictac", "tesseract"])
def test_a_rolled_hand_in_a_file(monkeypatch, roll, game):
    t = facing_a_bet(make(3, games=[game]), 30)
    copy = Hand.load(json.loads(json.dumps(t.hand.dump())))
    rolls(monkeypatch, roll)
    copy.open_hands()
    copy.act(copy.to_act, "call" if roll == 1 else "fold")
    copy = Hand.load(json.loads(json.dumps(copy.dump())))
    offer(t, 50)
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
        calls, real = [], mod.secrets.randbelow
        monkeypatch.setattr(mod.secrets, "randbelow", lambda n: calls.append(n) or real(n))
        m = {"key": "offeroffer", "type": "roll_offer", "turn_id": newest(w)["turn_id"], "call": 50}
        save, net.server.store.save = net.server.store.save, lambda *_: 1 / 0
        sizes = len(w.down), len(other.down)
        say(w, id="lost", **m)
        await net.settle()
        assert heard(w, "lost") == [{"re": "lost", "error": "server"}] and (len(w.down), len(other.down)) == (sizes[0] + 1, sizes[1])
        assert not net.table.rolled and not net.table.hand.opened and "legal" in newest(w)
        net.server.store.save = save
        for i in ("kept", "twice"):
            say(w, id=i, **m)
        await net.settle()
        rolled = newest(other)["hand"]["roll"]
        assert heard(w, "kept")[0]["ok"] and heard(w, "twice")[0]["ok"] and len(calls) == 2
        await net.stop()
        net.start()
        w, other = await net.open(w.cookies["__Host-id"]), await net.open(other.cookies["__Host-id"])
        say(w, id="after", **m)
        say(other, id="old", type="roll_answer", yes=True)
        await net.settle()
        assert heard(w, "after")[0]["error"] == heard(other, "old")[0]["error"] == "stale" and len(calls) == 2
        assert newest(w)["hand"]["roll"] == rolled and all("card" in c for p in newest(w)["hand"]["players"] for c in p["cards"])
        await net.stop()
    asyncio.run(go())


def test_a_state_from_before_the_roll_loads():
    t = make(3)
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    del state["roll"]
    t = Table.load({**state, "mixes": {}, "mixes_shown": []}, hand, t.clock, NOW)
    assert view(t)["table"]["roll"] == "ask"


@pytest.mark.parametrize("left, ends", [(18, 18), (-3, 10), (0, 10), (None, None)])
def test_a_roll_that_was_being_asked_when_the_server_changed(left, ends):
    """An older version stored the open question. It is gone, no hand opens, and the same player decides again with the time they had."""
    t = facing_a_bet(make(3))
    first, hands = t._actor(), held(t)
    t.act_seconds = None if left is None else t.act_seconds
    state, hand = json.loads(json.dumps(t.dump()))
    asked = {p.id: None for p in t.people.values() if p is not first}
    t = Table.load({**state, "offer": {"person": first.id, "call": 40, "deadline": NOW + 5, "left": left, "answers": asked}, "offered": t.turn_id}, hand, t.clock, NOW + 60)
    first = t.people[first.id]
    assert t._actor() is first and t.deadline == (None if ends is None else NOW + 60 + ends)
    board = {x["card"] for x in view(t)["hand"]["board"]}
    assert all(seen(t, p.id) == board | hands[p.seat] for p in t.people.values()) and "offer" not in t.dump()[0]
    assert view(t, first)["legal"]["roll"] is True
    move(t, "call", NOW + 61)
    assert not t.hand and total(t) == 3000


def test_a_rolled_game_adds_up_in_the_log():
    t, now, rng = make(4), NOW, random.Random(3)
    host(t, "start")
    for n in range(60):
        while t.hand:
            legal = t.hand.legal()
            if t._may_roll():
                offer(t, rng.randint(5, 95), now)
            elif t.hand.view(None)["street"] == "river" and legal["check"] and legal["raise"]:
                move(t, "bet", now, amount=legal["raise"]["min"])
            else:
                move(t, "check" if legal["check"] else "call", now)
        if n % 3 == 0:
            flip(t, rng.sample(range(4), rng.randint(0, 4)), rng.randint(1, 60), now)
        now += 22
        due(t, now)
        balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()
    kinds = Counter(e["event"] for e in t.events)
    assert not {"roll_offer", "roll_off"} & set(kinds)
    enough(kinds["roll"] > 20, kinds)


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
