"""Time to act and the time bank."""
import asyncio
import json
import random
import time

import pytest

from poker import bots, table as mod
from poker.table import Table
from test_choice import choose
from test_flip_roll import due, facing_a_bet, flip, offer, reload, send, view
from test_gamelog import check_fields
from test_server_helpers import Player, site, wait_for
from test_sync import Net, newest, say
from test_table import NOW, add, code, fold_out, host, make, move, person


def banks(t):
    return {p["seat"]: p["bank"] for p in view(t)["people"]}


def timer(t, now=NOW):
    return view(t, now=now)["timer"]


def test_defaults_and_limits():
    t = make(2)
    names = ("act_seconds", "bank_seconds", "bank_hands", "pick_seconds")
    assert [view(t)["table"][k] for k in names] == [30, 60, 20, 30] and banks(t) == {0: 60, 1: 60}
    for key, good, bad in ((names[0], (5, 600, None), (4, 601, 0, 30.0, "30", True)),
                           (names[1], (0, 1, 5, 600), (601, -1, 5.5, False, "60")),
                           (names[2], (2, 200), (1, 201, 0, 2.5, True)),
                           (names[3], (10, 45, 300, None), (9, 301, 0, 30.0, "30", True))):
        for x in good:
            host(t, "settings", **{key: x})
            assert view(t)["table"][key] == x and view(make(2, **{key: x}))["table"][key] == x
        for x in bad:
            assert code(host, t, "settings", **{key: x}) == code(make, 2, **{key: x}) == "invalid", (key, x)
    host(t, "settings", act_seconds=None)
    host(t, "settings", title="Other", bank_seconds=None)
    assert view(t)["table"]["act_seconds"] is view(t)["table"]["pick_seconds"] is None and view(t)["table"]["bank_seconds"] == 600
    check_fields(t.events)


def test_time_then_bank_then_fold():
    t = make(3, act_seconds=12, bank_seconds=40)
    host(t, "start")
    p = t._actor()
    assert timer(t) == {"seat": p.seat, "deadline": mod._ms(NOW + 12), "bank_deadline": mod._ms(NOW + 52)}
    move(t, "call", NOW + 11.9)
    assert p.bank == 40
    q = t._actor()
    move(t, "call", NOW + 11.9 + 12 + 7.5)
    assert q.bank == pytest.approx(32.5) and banks(t)[q.seat] == 32
    r, start = t._actor(), t.deadline
    due(t, start + 39.9)
    assert t._actor() is r
    due(t, start + 40)
    assert r.bank == 0 and r.sitting_out


def test_an_empty_bank_is_full_after_so_many_hands():
    for seconds, hands in ((60, 20), (60, 7), (100, 11), (5, 200)):
        t, now = make(3, bank_seconds=seconds, bank_hands=hands), NOW
        p = person(t, 1)
        p.bank = 0
        host(t, "start")
        for n in range(1, hands + 3):
            fold_out(t, now)
            assert p.bank == pytest.approx(min(seconds, n * seconds / hands)) and p.bank <= seconds
            assert (banks(t)[1] == seconds) == (n >= hands)
            now += 6
            due(t, now)


@pytest.mark.parametrize("how", ["sat out", "sitting out from the next hand", "away", "flip", "void"])
def test_what_earns_nothing(how):
    t = make(4)
    p = person(t, 1)
    p.bank = 10
    if how == "sat out":
        send(t, p, "sit_out")
    host(t, "start")
    if how == "sitting out from the next hand":
        send(t, p, "sit_out")
    if how == "away":
        t.set_online(p.id, False, NOW)
    if how == "void":
        t.void_hand(NOW)
    else:
        fold_out(t)
    if how == "flip":
        p.bank = 10
        flip(t, [0, 1, 2, 3], now=NOW + 7)
        assert t.history[-1]["kind"] == "flip"
    assert p.bank == 10


def test_one_hand_gives_one_refill():
    t = make(3)
    for p in t.people.values():
        p.bank = 0
    host(t, "start")
    fold_out(t)
    for _ in range(3):
        due(t, NOW + 1)
        host(t, "settings", NOW + 1, title="x")
        host(t, "pause", NOW + 1)
        t = reload(t, NOW + 2)
        send(t, person(t, 1), "sit_out")
        send(t, person(t, 1), "sit_in")
        t.set_online(person(t, 1).id, False, NOW + 2)
        t.set_online(person(t, 1).id, True, NOW + 2)
    assert set(banks(t).values()) == {3}


def test_changes_wait_for_the_hand_to_end():
    t = make(3)
    host(t, "start")
    person(t, 1).bank = 5
    host(t, "settings", act_seconds=10, bank_seconds=20, bank_hands=2)
    assert view(t)["table"]["act_seconds"] == 30 and banks(t) == {0: 60, 1: 5, 2: 60}
    move(t, "call")
    assert timer(t)["deadline"] == mod._ms(NOW + 30)
    fold_out(t)
    assert banks(t) == {0: 20, 1: 8, 2: 20}  # that hand still gave 60 / 20
    host(t, "settings", bank_seconds=300)
    assert banks(t) == {0: 20, 1: 8, 2: 20}
    due(t, NOW + 6)
    assert timer(t)["deadline"] == mod._ms(NOW + 16)
    host(t, "settings", bank_seconds=0)
    fold_out(t, NOW + 6)
    due(t, NOW + 12)
    assert set(banks(t).values()) == {0} and timer(t)["deadline"] == timer(t)["bank_deadline"]


def test_a_pause_uses_no_time():
    t = make(3)
    host(t, "start")
    person(t, 1).bank = 10
    host(t, "pause")
    fold_out(t)
    before = banks(t)
    due(t, NOW + 9999)
    assert banks(t) == before and before[1] == 13
    host(t, "start", NOW + 9999)
    assert timer(t)["deadline"] == mod._ms(NOW + 9999 + 30) and banks(t) == before


def test_a_restart_fills_nothing():
    t = make(3, act_seconds=10, bank_seconds=50)
    host(t, "start")
    p = t._actor()
    move(t, "call", NOW + 30)
    t = reload(t, NOW + 500)
    assert banks(t)[p.seat] == 30 and timer(t)["deadline"] == mod._ms(NOW + 510)
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("act_seconds", "bank_seconds", "bank_hands", "pick_seconds"):
        del state[k]
    assert [view(Table.load(state, hand, t.clock, NOW))["table"][k] for k in ("act_seconds", "bank_seconds", "bank_hands", "pick_seconds")] == [30, 60, 20, 30]


def test_leaving_and_coming_back_fills_nothing():
    t = make(4)
    host(t, "start")
    p = t._actor()
    i = p.seat
    send(t, p, "leave", NOW + 70)  # 40 seconds into the bank
    fold_out(t, NOW + 70)
    assert add(t, i, NOW + 71).bank == 20
    send(t, person(t, i), "leave", NOW + 71)
    host(t, "settings", NOW + 71, bank_seconds=10)
    assert add(t, i, NOW + 72).bank == 10
    assert add(t, 9, NOW + 72).bank == 10


# --- no limit ---

def test_without_a_limit_nobody_who_is_there_is_folded():
    t = make(3, act_seconds=None)
    host(t, "start")
    p, turn = t._actor(), t.turn_id
    assert timer(t) == {"seat": p.seat, "deadline": None, "bank_deadline": None} and t.next_event(NOW) is None
    due(t, NOW + 99999)
    assert t.turn_id == turn
    t = reload(t, NOW + 99999)
    p = t.people[p.id]
    assert t.turn_id == turn and timer(t)["deadline"] is None
    move(t, "call", NOW + 99999)
    assert p.bank == 60 and timer(t)["deadline"] is None


@pytest.mark.parametrize("how", ["gone", "sat out"])
def test_without_a_limit_who_is_not_there_has_30_seconds(how):
    t = make(3, act_seconds=None)

    def away(p, yes, now):
        if how == "gone":
            t.set_online(p.id, not yes, now)
        else:
            send(t, p, "sit_out" if yes else "sit_in", now)

    host(t, "start")
    p = t._actor()
    away(p, True, NOW + 100)
    assert timer(t)["deadline"] == timer(t)["bank_deadline"] == mod._ms(NOW + 130) == mod._ms(t.next_event(NOW + 100))
    due(t, NOW + 129)
    away(p, False, NOW + 129)
    assert timer(t)["deadline"] is None
    away(p, True, NOW + 200)
    q = person(t, (p.seat + 1) % 3)
    away(q, True, NOW + 220)  # not their turn yet
    assert timer(t)["deadline"] == mod._ms(NOW + 230)
    due(t, NOW + 230)
    assert t._actor() is q and p.sitting_out and p.bank == 60 and timer(t)["deadline"] == mod._ms(NOW + 260)


def test_without_a_limit_a_roll_is_possible_at_any_time():
    t = make(3, act_seconds=None)
    facing_a_bet(t)
    due(t, NOW + 9999)
    offer(t, now=NOW + 9999)
    assert not t.turn_id and view(t, now=NOW + 9999)["hand"]["roll"]["call"] == 40


def test_other_clocks_keep_their_own_times():
    t = make(3, games=["nlhe", "plo"], choice="hand", act_seconds=600, bank_seconds=300)
    host(t, "start")
    assert t.choosing["deadline"] == NOW + 30
    choose(t, "nlhe")
    due(t)
    fold_out(t)
    host(t, "flip_start", amount=5)
    due(t)
    assert t.flip["deadline"] == t.shown_at + 15


# --- to pick the game ---

def picking(**over):
    t = make(3, games=["nlhe", "plo"], choice="hand", **over)
    host(t, "start")
    return t


def test_the_time_to_pick_is_the_hosts_and_a_running_choice_keeps_its_own():
    t = picking(pick_seconds=45)
    assert view(t)["choosing"]["deadline"] == mod._ms(NOW + 45)
    choose(t, "plo")
    due(t)
    fold_out(t)
    until = t.shown_at + mod.READ + 45  # once the hand has been shown
    assert t.choosing["deadline"] == until
    host(t, "settings", pick_seconds=10)
    assert t.choosing["deadline"] == until and view(t)["table"]["pick_seconds"] == 10
    due(t, until - 1)
    assert t.choosing
    due(t, until)
    assert t.hand and t.events[-1] and [e["by"] for e in t.events if e["event"] == "choice"] == ["player", "clock"]
    fold_out(t, until)
    assert t.choosing["deadline"] == t.shown_at + mod.READ + 10


def test_to_pick_without_a_limit():
    t = picking(pick_seconds=None)
    p = t.people[t.choosing["person"]]
    assert view(t)["choosing"]["deadline"] is None and t._choice_due() is None
    due(t, NOW + 99999)
    t = reload(t, NOW + 99999)
    assert t.choosing == {"person": p.id, "deadline": None} and not t.hand
    host(t, "settings", NOW + 99999, pick_seconds=20)
    assert t.choosing["deadline"] == NOW + 99999 + 20
    choose(t, "plo", NOW + 99999)
    due(t, NOW + 99999)
    assert t.hand.game == "plo"
    check_fields(t.events)


@pytest.mark.parametrize("how", ["offline", "sit_out", "leave"])
def test_without_a_limit_who_is_not_there_does_not_hold_up_the_pick(how):
    t = picking(pick_seconds=None)
    p = t.people[t.choosing["person"]]
    if how == "offline":
        t.set_online(p.id, False, NOW + 100)
        due(t, NOW + 100)
        assert t.hand and t.hand.game == "nlhe" and [e["by"] for e in t.events if e["event"] == "choice"] == ["away"]
    else:
        send(t, p, how, NOW + 100)
        assert t.choosing["person"] != p.id and t.choosing["deadline"] is None
        due(t, NOW + 99999)
        choose(t, "plo", NOW + 99999)
        due(t, NOW + 99999)
        assert t.hand.game == "plo"


def test_a_bot_is_asked_again_after_a_pause_without_a_limit(tmp_path, monkeypatch):
    """The question reads the same as before, and was never answered."""
    delay = bots.delay
    monkeypatch.setattr(bots, "delay", lambda state, rng: 7 if bots.asked(state)[0] == "choose" else delay(state, rng))  # 1.4 s: the pause must come before the answer
    with site(tmp_path / "p.db", clock=mod.Clock(between_hands=.05), bot_pace=.2) as s:
        p = Player(s, "Maya")
        p.code = p.http("POST", "/api/practice", {}).json()["code"]
        p.open()
        p.do("settings", pick_seconds=None, games=["nlhe", "plo"])
        t, rng = s.room(p.code).table, random.Random(1)

        def to_a_bot():
            if bots.asked(p.state):
                m = bots.reply(p.state, rng)
                p.send(m.pop("type"), **m)
            return t.choosing and t.choosing["person"] in t.bots
        wait_for(to_a_bot, 40)
        number, who = t.hand_number, t.choosing["person"]
        p.do("pause")
        assert not t.choosing
        time.sleep(1.6)  # longer than any bot thinks
        p.do("start")
        assert t.choosing == {"person": who, "deadline": None}
        wait_for(lambda: t.hand_number > number, 8)


def test_the_server_starts_the_clock_when_the_connection_is_lost(tmp_path, monkeypatch):
    async def go():
        net = Net(tmp_path, monkeypatch)
        wires = [await net.open(c) for c in await net.seat(3, act_seconds=None)]
        say(wires[0], id=0, type="start")
        await net.settle()
        w = next(w for w in wires if "legal" in newest(w))
        other = next(x for x in wires if x is not w)
        turn = newest(w)["turn_id"]
        net.time.now += 1000
        await net.ring()
        assert newest(other)["turn_id"] == turn and newest(other)["timer"]["deadline"] is None
        w.up.put_nowait({"type": "websocket.disconnect"})
        for _ in range(100):  # away_after is 0, but on the loop's own clock
            await asyncio.sleep(0.01)
            if newest(other)["timer"]["deadline"]:
                break
        assert newest(other)["timer"]["deadline"] == mod._ms(net.time.now + 30)
        # A failed write goes back to the stored state, which knows nothing of who is connected.
        save, net.server.store.save = net.server.store.save, lambda *_: 1 / 0
        say(other, id="x", type="chat", text="x")
        await net.settle()
        net.server.store.save = save
        assert net.table.deadline == net.time.now + 30
        net.time.now += 30
        await net.ring()
        await net.settle()
        assert newest(other)["turn_id"] != turn
        await net.stop()
    asyncio.run(go())
