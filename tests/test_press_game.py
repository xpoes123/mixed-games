"""What somebody has pressed in the menu of games is dealt when their time runs out, and nobody else hears of it before."""
import json

import pytest

from poker.games import RANDOM
from poker.table import Table
from test_flip_roll import due, reload
from test_ledger import balanced
from test_table import NOW, code, fold_out, host, make, person

GAMES = ["nlhe", "plo", "sohe"]


def asked(n=3, **over):
    t = make(n, **{"games": GAMES, "choice": "hand", "pick_seconds": 20} | over)
    host(t, "start")
    assert t.choosing
    return t


def who(t):
    return t.people[t.choosing["person"]]


def press(t, p=None, now=NOW, **m):
    t.command((p or who(t)).id, {"type": "press_game", **m}, now)


def seen(t, now=NOW):
    return {p.id: json.dumps(t.view_for(p.id, now)) for p in t.people.values()} | {"all": json.dumps(t.public_view(now))}


def test_it_is_dealt_when_the_time_runs_out():
    t = asked()
    p = who(t)
    press(t, game="plo")
    press(t, game="sohe")
    due(t, t.choosing["deadline"] - .01)
    assert t.choosing and not t.hand
    due(t, t.next_event(NOW))
    assert t.hand.game == "sohe" and t.log[-1]["text"].startswith(f"{p.name} chose ") or any(x["text"].startswith(f"{p.name} chose ") for x in t.log)
    assert [(e["game"], e["by"]) for e in t.events if e["event"] == "choice"] == [("sohe", "player")] and p.id not in t.missed
    fold_out(t)
    balanced(t)


def test_nothing_pressed_or_nothing_left_of_it_is_as_before():
    for pressed in ([], [{"game": "plo"}, {}]):
        t = asked()
        for m in pressed:
            press(t, **m)
        due(t, t.choosing["deadline"])
        assert t.hand.game == "nlhe" and [e["by"] for e in t.events if e["event"] == "choice"] == ["clock"]


def test_nobody_else_hears_of_it():
    t = asked(bomb=5)
    p = who(t)
    before, events, log = seen(t), json.dumps(t.events), json.dumps(t.log)
    press(t, game="plo", bomb=True)
    after = seen(t)
    assert {k for k in before if before[k] != after[k]} == {p.id}, "a state that differs is sent, so this is also when others hear that something happened"
    assert json.dumps(t.events) == events and json.dumps(t.log) == log
    assert t.view_for(p.id, NOW)["choosing"]["pressed"] == {"game": "plo", "bomb": True, "double": False, "name": None}
    assert not any("pressed" in t.view_for(q.id, NOW)["choosing"] for q in t.people.values() if q is not p) and "pressed" not in t.public_view(NOW)["choosing"]


def test_bomb_two_boards_and_a_random_one():
    t = asked(bomb=5, double=True)
    press(t, game="plo", bomb=True, double=True)
    due(t, t.choosing["deadline"])
    assert (h := t.view_for(person(t, 0).id, NOW)["hand"])["game"] == "plo" and h["bomb"] and h["double"]
    t = asked()
    p = who(t)
    press(t, game=RANDOM)
    due(t, t.choosing["deadline"])
    assert t.hand and [(e["person"], e["by"]) for e in t.events if e["event"] == "choice"] == [(p.id, "random")]


def test_what_cannot_be_dealt_is_refused_or_forgotten():
    t = asked()
    p = who(t)
    other = next(q for q in t.people.values() if q is not p)
    assert code(press, t, other, game="plo") == "forbidden"
    assert code(press, t, game="omahabac") == code(press, t, game="plo", bomb=True) == code(press, t, game="plo", double=True) == "illegal"
    press(t, game="plo")
    host(t, "settings", games=["nlhe", "sohe"])
    if t.choosing:  # taken off the list since
        due(t, t.choosing["deadline"])
    assert t.hand.game in ("nlhe", "sohe")
    assert code(press, t, p, game="nlhe") == "stale"


def test_gone_with_something_pressed():
    t = asked()
    p = who(t)
    press(t, game="plo")
    t.set_online(p.id, False, NOW)
    due(t, NOW)
    assert not t.choosing and t.hand.game == "plo"
    t = asked()
    p = who(t)
    press(t, game="plo")
    t.command(p.id, {"type": "leave"}, NOW)
    assert not t.choosing or t.choosing["person"] != p.id and not t.choosing.get("pressed"), "the next one starts with nothing"


def test_a_restart_keeps_it_and_a_table_from_before_has_none():
    t = asked()
    press(t, game="sohe")
    t = reload(t)
    for q in t.people.values():
        t.set_online(q.id, True, NOW)
    assert t.view_for(who(t).id, NOW)["choosing"]["pressed"]["game"] == "sohe"
    state, hand = json.loads(json.dumps(t.dump()))
    del state["choosing"]["pressed"]
    old = Table.load(state, hand, t.clock, NOW)
    assert old.view_for(who(old).id, NOW)["choosing"]["pressed"] is None
    due(t, t.choosing["deadline"])
    assert t.hand.game == "sohe"


@pytest.mark.parametrize("choice", ["hand", "orbit"])
def test_whole_evenings(choice):
    t, now = asked(choice=choice), NOW
    for n in range(8):
        want = None
        while not t.hand:
            if t.choosing and n % 3:
                want = GAMES[n % 3]
                press(t, now=now, game=want)
            now = max(now, t.next_event(now) or now)
            t.tick(now)
        assert not want or t.hand.game == want
        fold_out(t, now)
        balanced(t)
