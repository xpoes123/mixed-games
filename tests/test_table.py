"""Table rules with a clock we hold: no sockets, no sleeping. Uses the real engine."""
import json
import re
from pathlib import Path

import pytest

from poker import table as mod
from poker.table import COMMANDS, Clock, NewTable, Refused, SeatRequest, Table, digest, fold_name, parse

STAKES = {"small_blind": 5, "big_blind": 10}
NOW = 1_000_000.0


def make(n=3, clock=Clock(), **over):
    m = parse(NewTable, {"title": "T", "name": "P0", "stack": 1000, "pin": "123456", "stakes": STAKES, "games": ["nlhe"], **over})
    t = Table.create(m, ["00", "x"], digest("0"), clock, NOW)
    for i in range(1, n):
        add(t, i)
    for p in t.people.values():
        t.set_online(p.id, True, NOW)
    return t


def add(t, i, now=NOW, **over):
    t.request(digest(str(i)), parse(SeatRequest, {"name": f"P{i}", "stack": 1000}), None, now)
    t.command(t.host, {"type": "approve", "request": list(t.requests)[-1], **over}, now)
    return t.person(digest(str(i)))


def person(t, i):
    return t.person(digest(str(i)))


def host(t, type, now=NOW, **fields):
    return t.command(t.host, {"type": type, **fields}, now)


def move(t, action, now=NOW, who=None, **fields):
    p = who or t._actor()
    return t.command(p.id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": action, **fields}, now)


def code(call, *a, **k):
    with pytest.raises(Refused) as e:
        call(*a, **k)
    return e.value.code


def total(t):
    return sum(t.view_for(t.host, NOW)["people"][i]["stack"] for i in range(len(t.people))) + (
        t.hand.view(None)["pot"] if t.hand else 0)


# --- time ---

def test_timeout_folds_when_facing_a_bet_and_sits_out():
    t = make(3, Clock(turn=30, bank=60))
    host(t, "start")
    p, turn = t._actor(), t.hand.turn
    t.tick(NOW + 89.9)
    assert t.hand.turn == turn
    t.tick(NOW + 90)
    assert t.hand.view(None)["log"][-1] == {"type": "fold", "seat": p.seat, "amount": None}
    assert p.sitting_out and p.bank == 0
    assert t.view_for(t.host, NOW + 90)["timer"]["deadline"] == int((NOW + 120) * 1000)


def test_timeout_checks_when_free():
    t = make(2, Clock(turn=30, bank=0))
    host(t, "start")
    move(t, "call")
    p = t._actor()
    assert t.hand.legal()["check"]
    t.tick(NOW + 30)
    assert {"type": "check", "seat": p.seat, "amount": None} in t.hand.view(None)["log"]


def test_time_bank_pays_only_for_the_overrun():
    t = make(2, Clock(turn=30, bank=60, bank_refill=5))
    host(t, "start")
    p = t._actor()
    move(t, "call", NOW + 50)
    assert p.bank == 40


def test_same_instant_action_and_timer():
    """Whoever gets the lock first wins and the other finds nothing left to do."""
    for timer_first in (True, False):
        t = make(3, Clock(turn=30, bank=0))
        host(t, "start")
        end, old, turn, p = NOW + 30, t.hand_id, t.hand.turn, t._actor()
        msg = {"type": "act", "hand": old, "turn": turn, "action": "call"}
        if timer_first:
            t.tick(end)
            assert code(t.command, p.id, msg, end) == "stale"
        else:
            t.command(p.id, msg, end)
            t.tick(end)
        assert t.hand.turn == turn + 1 and t.deadline == end + 30


def test_ticks_are_harmless_when_nothing_is_due():
    t = make(3)
    host(t, "start")
    before = json.dumps(t.dump(), sort_keys=True)
    for _ in range(5):
        t.tick(NOW + 1)
    assert json.dumps(t.dump(), sort_keys=True) == before


# --- hands follow each other ---

def fold_out(t, now=NOW):
    while t.hand:
        move(t, "fold", now)


def test_next_hand_comes_by_itself_and_the_button_moves():
    t = make(3, Clock(between_hands=6))
    host(t, "start")
    buttons, first = [t.button], t.hand_id
    fold_out(t)
    assert t.hand is None and t.next_event(NOW) == NOW + 6
    t.tick(NOW + 5.9)
    assert t.hand is None
    t.tick(NOW + 6)
    buttons.append(t.button)
    assert t.hand_id != first and buttons == [0, 1]
    assert total(t) == 3000


def test_games_rotate():
    t = make(2, games=["nlhe", "plo"], rotate_every=2)
    host(t, "start")
    seen = []
    for i in range(5):
        seen.append(t.hand.view(None)["game"])
        fold_out(t)
        t.tick(NOW + 6 * (i + 1) + 1000 * i)
        t.tick(t.next_at or 0)
    assert seen == ["nlhe", "nlhe", "plo", "plo", "nlhe"]


def test_pause_lets_the_hand_finish():
    t = make(2)
    host(t, "start")
    host(t, "pause")
    assert t.hand
    fold_out(t)
    t.tick(NOW + 100)
    assert t.hand is None and t.status == "paused"
    host(t, "start")
    assert t.hand


def test_game_waits_for_a_second_player_and_goes_on():
    t = make(1)
    assert code(host, t, "start") == "need_players"
    add(t, 1)
    host(t, "start")
    t.command(person(t, 1).id, {"type": "sit_out"}, NOW)
    fold_out(t)
    assert t.next_at is None
    t.command(person(t, 1).id, {"type": "sit_in"}, NOW + 50)
    t.tick(NOW + 56)
    assert t.hand


def test_blinds_can_put_everyone_all_in():
    t = make(2)
    for i in range(2):
        host(t, "set_stack", person=person(t, i).id, stack=3)
    host(t, "start")
    assert t.hand is None and t.history and sum(p.stack for p in t.people.values()) == 6
    t.tick(NOW + 6)
    assert t.hand is None  # one of them is broke


# --- people coming and going in a hand ---

def test_kick_and_leave_mid_hand():
    t = make(4)
    host(t, "start")
    acting = t._actor()
    waiting = next(p for p in t.people.values() if p not in (acting, t.people[t.host]))
    host(t, "kick", person=waiting.id)
    assert t._actor() is acting and t.deadline == NOW + 30, "someone else's exit must not touch the clock"
    assert waiting.id in t.people and waiting.token is None
    assert code(t.command, waiting.id, {"type": "chat", "text": "x"}, NOW) == "not_found"
    assert next(p for p in t.view_for(t.host, NOW)["people"] if p["id"] == waiting.id)["left"]
    while t.hand:
        assert t._actor() is not waiting
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert waiting.id not in t.people
    assert next(s for s in t.history[-1]["players"] if s["person"] == waiting.id)["folded"]


def test_leaving_on_your_turn_folds_at_once():
    t = make(3)
    host(t, "start")
    p, turn = t._actor(), t.hand.turn
    t.command(p.id, {"type": "leave"}, NOW + 7)
    assert t.hand.turn == turn + 1 and t.deadline == NOW + 37


def test_host_leaving_mid_hand_passes_host_to_the_longest_seated():
    t = make(4)
    t.command(t.host, {"type": "cohost", "person": person(t, 1).id}, NOW)
    host(t, "start")
    old = t.host
    t.command(old, {"type": "leave"}, NOW)
    assert t.host == person(t, 1).id and t.cohost is None
    fold_out(t)
    assert old not in t.people
    assert t.status_for(None, NOW)["host"] == "P1"


def test_everyone_leaving_mid_hand_closes_the_table():
    t = make(2)
    host(t, "start")
    for i in (0, 1):
        t.command(person(t, i).id, {"type": "leave"}, NOW)
    assert t.closed


def test_approved_mid_hand_is_dealt_in_next():
    t = make(2)
    host(t, "start")
    new = add(t, 2)
    v = t.view_for(new.id, NOW)
    assert new.id not in {s["person"] for s in v["hand"]["players"]} and "legal" not in v
    assert all(c == {"down": True} for s in v["hand"]["players"] for c in s["cards"])
    assert code(move, t, "fold", who=new) == "not_your_turn"
    assert code(add, t, 3, seat=0) == "seat_taken"
    fold_out(t)
    t.tick(NOW + 6)
    assert t._in_hand(new)


def test_stack_and_settings_wait_for_the_hand():
    t = make(2)
    host(t, "start")
    host(t, "set_stack", person=t.host, stack=5000)
    host(t, "settings", stakes={"small_blind": 50, "big_blind": 100}, title="New")
    assert t.people[t.host].stack == 1000 and t.stakes["big_blind"] == 10
    fold_out(t)
    assert t.people[t.host].stack == 5000 and t.stakes["big_blind"] == 100 and t.title == "New"


def test_table_full():
    t = make(6)
    assert code(add, t, 6) == "table_full"


def test_wrongly_approved_device_does_not_get_the_last_hand():
    t = make(3)
    host(t, "start")
    fold_out(t)
    p = person(t, 1)
    salts = {c["salt"] for s in t.own[p.id]["players"] if s["seat"] == p.seat for c in s["cards"]}
    assert salts and all(x in json.dumps(t.view_for(p.id, NOW)) for x in salts)
    t.set_online(p.id, False, NOW)
    t.request(digest("new"), parse(SeatRequest, {"name": "P1", "stack": 1}), None, NOW)
    host(t, "approve", request=list(t.requests)[0], replaces=p.id)
    assert t.person(digest("new")) is p
    assert not any(x in json.dumps(t.view_for(p.id, NOW)) for x in salts)


# --- acting ---

def test_old_hand_and_old_turn_are_stale():
    t = make(3)
    host(t, "start")
    p, msg = t._actor(), {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": "call"}
    t.command(p.id, msg, NOW)
    assert code(t.command, p.id, msg, NOW) == "stale"
    fold_out(t)
    assert code(t.command, p.id, msg, NOW) == "stale"
    t.tick(NOW + 6)
    assert code(t.command, t._actor().id, msg, NOW) == "stale"


def test_illegal_moves_change_nothing():
    t = make(3)
    host(t, "start")
    before = json.dumps(t.dump(), sort_keys=True)
    for action, more in (("check", {}), ("bet", {"amount": 50}), ("raise", {}), ("raise", {"amount": 11}), ("discard", {"cards": []}),
                         ("raise", {"amount": 1001}), ("call", {"amount": 10}), ("complete", {"amount": 20}), ("fold", {"cards": [0]})):
        assert code(move, t, action, **more) == "illegal", (action, more)
    assert json.dumps(t.dump(), sort_keys=True) == before


def test_shown_cards_do_not_keep_their_order():
    t = make(2, games=["plo"])
    host(t, "start")
    fold_out(t)
    p = person(t, 1)
    host_view = t.view_for(t.host, NOW)
    assert host_view["shown"] == {}
    t.command(p.id, {"type": "show", "cards": [3, 0]}, NOW)
    t.command(p.id, {"type": "show", "cards": [1, 0]}, NOW)
    cards = [c["card"] for c in t.view_for(t.host, NOW)["shown"]["1"]]
    assert cards == sorted(cards) and len(cards) == 3
    assert code(t.command, p.id, {"type": "show", "cards": [6]}, NOW) == "invalid"


# --- storing ---

def test_a_reloaded_table_is_the_same_table():
    t = make(3)
    host(t, "start")
    move(t, "call")
    t.request(digest("9"), parse(SeatRequest, {"name": "Z", "stack": 5, "note": "hi"}), None, NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    u = Table.load(state, hand, t.clock, NOW + 1)
    for p in t.people.values():
        u.set_online(p.id, True, NOW + 1)
    for p in t.people.values():
        assert u.view_for(p.id, NOW + 1) == t.view_for(p.id, NOW + 1)
    assert u.deadline == t.deadline
    late = Table.load(state, hand, t.clock, NOW + 5000)  # down for a long time: a moment to come back
    assert late.deadline == NOW + 5000 + mod.RESTART_GRACE


def test_finished_hand_leaves_no_secret_in_what_is_stored():
    t = make(3)
    host(t, "start")
    salts = t.hand.dump()["decks"][0]["salts"]
    fold_out(t)
    state, hand = t.dump()
    assert hand is None and not any(s in json.dumps(state) for s in salts)


def test_memory_is_bounded():
    t = make(3, Clock(between_hands=0))
    host(t, "start")
    for i in range(40):
        t.command(t.host, {"type": "chat", "text": "\u6f22" * 200}, NOW)
        host(t, "set_stack", person=person(t, 1).id, stack=1000)
        host(t, "set_stack", person=t.host, stack=1000)
        fold_out(t)
        t.tick(NOW)
    for i in range(500):
        t._refuse(f"t{i}", NOW, 1)
        t._remember(f"t{i}")
    assert len(t.history) == mod.MAX_HISTORY and len(t.chat) <= mod.MAX_CHAT and len(t.log) == mod.MAX_LOG
    assert len(t.declined) == len(t.played) == mod.MAX_REMEMBERED
    assert [("seals" in h) for h in t.history] == [False] * 9 + [True]
    assert len(json.dumps(t.view_for(t.host, NOW))) < 120_000


# --- messages ---

@pytest.mark.parametrize("raw", [
    {"type": "chat"}, {"type": "chat", "text": ""}, {"type": "chat", "text": "x" * 201}, {"type": "chat", "text": "a\u202eb"},
    {"type": "chat", "text": "a\x07"}, {"type": "chat", "text": 5}, {"type": "chat", "text": "hi", "extra": 1}, {"type": "chat", "text": "\u200d"},
    {"type": "chat", "text": "\ud800"}, {"type": "kick", "person": ["a"]}, {"type": "set_stack", "person": "x", "stack": -1},
    {"type": "set_stack", "person": "x", "stack": 1.5}, {"type": "set_stack", "person": "x", "stack": True},
    {"type": "set_stack", "person": "x", "stack": 10**30}, {"type": "lock", "locked": 1}, {"type": "settings", "games": []},
    {"type": "settings", "games": ["nlhe", "nlhe"]}, {"type": "settings", "games": ["stud"]}, {"type": "settings", "stakes": {"x": 1}},
    {"type": "settings", "stakes": {"big_blind": 1}}, {"type": "settings", "stakes": {"big_blind": 10**9}}, {"type": "settings", "rotate_every": 0},
    {"type": "act", "hand": "h", "turn": 0, "action": "cheat"}, {"type": "act", "hand": "h", "turn": 0, "action": "fold", "cards": [0, 0]},
    {"type": "show", "cards": []}, {"type": "show", "cards": [-1]}, {"type": "start", "now": 1}, {"type": "approve"},
])
def test_bad_messages(raw):
    t = make(2)
    before = json.dumps(t.dump(), sort_keys=True)
    assert code(t.command, t.host, raw, NOW) == "invalid"
    assert json.dumps(t.dump(), sort_keys=True) == before


@pytest.mark.parametrize("kind", [None, 5, [], "", "dump", "__init__", "ACT", "tick", "act "])
def test_unknown_types(kind):
    t = make(2)
    assert code(t.command, t.host, {"type": kind}, NOW) == "unknown_type"
    assert all(hasattr(t, f"_do_{k}") for k in COMMANDS)


@pytest.mark.parametrize("pin", ["12345", "1234567", "12345a", "\u0661\u0662\u0663\u0664\u0665\u0666", "123456\n", 123456])
def test_pins_are_six_plain_digits(pin):
    assert code(parse, SeatRequest, {"name": "A", "stack": 5, "pin": pin}) == "invalid"


def test_name_folding():
    same = [("Maya", "MÁYA"), ("Maya", "Мауа"), ("Bill", "Bi11"), ("Bill", "BIll"), ("Bob", "B0b"), ("morn", "mom"), ("Leo", "L e_o"), ("Sam", "5am")]
    assert all(fold_name(a) == fold_name(b) for a, b in same)
    assert fold_name("Maya") != fold_name("Mia") and fold_name("\U0001f600") != fold_name("\U0001f601")


def test_every_example_in_the_api_doc_is_accepted():
    doc = (Path(__file__).parent.parent / "docs" / "API.md").read_text()
    seen = set()
    for example in re.findall(r"`(\{\"id\": \d+, \"type\".*?\})`(?!\})", doc):
        raw = json.loads(example)
        kind = raw.pop("type")
        raw.pop("id")
        parse(COMMANDS[kind][1], raw)
        seen.add((kind, raw.get("action")))
    assert {k for k, _ in seen} == set(COMMANDS) and {a for _, a in seen if a} == {"fold", "check", "call", "bet", "raise", "discard", "complete"}
    state = json.loads(re.search(r'```json\n(\{"type": "state".*?)```', doc, re.S)[1])
    t = make(3)
    host(t, "start")
    real = {**t.view_for(t._actor().id, NOW), "requests": 0, "pin_locked": 0, "version": 0, "now": 0}
    assert set(state) == set(real)
    for key in ("table", "you", "hand", "legal", "timer"):
        assert set(state[key]) == set(real[key]), key
    assert set(state["people"][0]) == set(real["people"][0]) and set(state["hand"]["players"][0]) == set(real["hand"]["players"][0])
