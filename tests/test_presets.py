"""The kinds of table, Hold'em, PLO or mixed games, normal or as a home game: one list in poker/presets.py. And what the host has switched off cannot be reached by a message either."""
import json

import pytest

from poker.games import DOUBLE, READY
from poker.presets import GAMES, LEFT, LIST, OFF, PAID, PRESETS, TABLES
from poker.table import COMMANDS, NewTable, Settings, Table, _undrawable
from test_flip_roll import send, view
from test_server_helpers import Player, site
from test_table import NOW, code, host, make, move, person
from test_watch import let_in

ROLES = ("player", "cohost")
FIELDS = [k for k, f in Settings.model_fields.items() if not f.exclude]  # the others come from older pages, and nothing comes of them


def test_every_setting_has_a_place():
    fields = set(FIELDS)
    for name, preset in PRESETS.items():
        got = set(preset["settings"])
        assert not got & LEFT and got <= fields, name
        assert fields - got - LEFT <= set(), f"{name} says nothing of {fields - got - LEFT}: a new setting goes into every preset, or into LEFT"
        assert got <= set(NewTable.model_fields), f"{name}: not all of it can be set where a table is made"
        assert all(preset["settings"][k] in (0, "off") for k in PAID), f"{name} starts what costs money by itself"
    assert LEFT <= fields and set(OFF) <= set(PRESETS["mixed_home"]["settings"])
    assert list(PRESETS) == [f"{g}_{t}" for g in GAMES for t in TABLES]


def test_one_game_has_nothing_to_pick_and_a_normal_table_nothing_but_poker():
    for id, p in PRESETS.items():
        s = p["settings"]
        if len(s["games"]) == 1:
            assert s["choice"] == s["bomb_dice"] == s["build"] == "off" and not (s["bomb"] or s["house"] or s["double"]), id
        if id.endswith("_normal"):
            assert all(s[k] in (0, "off", False) for k in s if k not in ("games", "throws", "sweat", "run_twice", "match")), id
    assert PRESETS["holdem_home"]["settings"]["games"] == ["nlhe"] and PRESETS["plo_normal"]["settings"]["games"] == ["plo"] and len(PRESETS["mixed_normal"]["settings"]["games"]) == 4


@pytest.mark.parametrize("name", PRESETS)
def test_a_table_takes_it_and_keeps_its_amounts(name):
    t, s = make(3, stakes={"small_blind": 50, "big_blind": 100}, act_seconds=60, rake=2.5), PRESETS[name]["settings"]
    before = t._settings()
    host(t, "settings", **s)
    now = t._settings()
    assert {k: now[k] for k in s} == s and all(now[k] == before[k] for k in before if k not in s)
    assert set(s["games"]) <= set(READY) and not (s["choice"] == "random" and _undrawable("game", s["games"], s["bomb"])) and (not s["double"] or set(s["games"]) & set(DOUBLE))
    host(t, "start")
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    assert t._settings() == now


def test_a_table_from_before_keeps_what_it_has():
    t = make(3, games=["plo"])
    state, hand = json.loads(json.dumps(t.dump()))
    del state["flips"]
    t = Table.load(state, hand, t.clock, NOW)
    assert t.flips is True and t.games == ["plo"] and t.choice == "off"


OTHER = {"title": "Mine", "stakes": {"small_blind": 50, "big_blind": 100}, "games": ["plo"], "rotate_every": 3, "run_twice": "off", "roll": "off", "peel": "any", "choice": "hand", "draw": "all", "even": True, "act_seconds": 60, "pick_seconds": 45,
         "bank_seconds": 10, "bank_hands": 5, "bomb": 5, "bomb_dice": "pay", "double": True, "straddle": True, "house": True, "house_wait": 5, "side_bets": True, "build": "all", "names": {}, "bounty_card": 5, "hot_streak": 5, "side": "squid", "side_amount": 5, "squids": 5,
         "throws": False, "watch": False, "flips": False, "openface": False, "craps": False, "rake": 5, "rake_cap": 5, "sweat": False, "pay_to_see": False, "credit": 5000, "cents": True, "buy_min": 100, "buy_max": 5000, "match": False, "ofc": "on", "ofc_point": 7, "ofc_jokers": True, "red_black": True, "red_black_amount": 7}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("key", FIELDS)
def test_nobody_but_the_host_sets_anything(key, role):
    t = make(3)
    p = person(t, 1)
    if role == "cohost":
        host(t, "cohost", person=p.id)
    before = t.dump()[0]
    more = {"side": {"side_amount": 5}, "cents": {"stakes": OTHER["stakes"]}}.get(key, {})
    assert code(send, t, p, "settings", **{key: OTHER[key]}, **more) == "forbidden"
    after = t.dump()[0]
    assert {k: v for k, v in after.items() if k != "events"} == {k: v for k, v in before.items() if k != "events"}
    host(t, "settings", **{key: OTHER[key]}, **more)
    assert key == "cents" or t._settings()[key] is not None and (t._settings()[key] == OTHER[key] or key == "stakes")


def test_nobody_who_watches_sets_anything():
    t = make(3)
    w = let_in(t, 9)
    before = t._settings()
    for key in FIELDS:
        assert code(t.watch_command, w.id, {"type": "settings", key: OTHER[key]}, NOW) == "forbidden", key
    assert t._settings() == before and not t.new_settings


# What a player could start or answer, for everything that can be off. Each is refused, whoever sends it.
CLOSED = {"flips": [("flip_start", {"amount": 50}), ("flip_join", {"yes": True}), ("flip_ok", {}), ("flip_cancel", {})], "openface": [("openface_ask", {"to": ["x"], "terms": {"point": 1}})], "straddle": [("straddle", {"on": True})],
          "run_twice": [("runs", {"always": "twice"}), ("run_twice", {"yes": True})], "choice": [("pick_game", {"game": "nlhe"}), ("choose_game", {"game": "nlhe"})],
          "house": [("house_open", {"game": "blackjack", "max_bet": 10})], "roll": [("roll_offer", {"turn_id": "x", "call": 50})], "throws": [("throw", {"item": "egg"})], "sweat": [("sweat", {})]}


@pytest.mark.parametrize("key", CLOSED)
def test_what_is_off_cannot_be_reached(key):
    t = make(3, games=["nlhe", "plo"], choice="off")
    off = {"run_twice": "off", "roll": "off", "choice": "off"}.get(key, False)
    host(t, "settings", **{key: off})
    host(t, "start")
    for p in t.people.values():
        for kind, fields in CLOSED[key]:
            fields = dict(fields)
            if kind in ("throw", "sweat"):
                fields["person"] = next(q for q in t.people if q != p.id)
            if kind == "sweat":
                fields["hand"] = t.hand_id
            if kind == "roll_offer":
                fields["turn_id"] = t.turn_id
            assert code(lambda: send(t, p, kind, **fields)) in ("illegal", "stale", "no_flip", "forbidden", "too_late", "not_your_turn"), kind
    if key == "flips":
        assert not t.flip and not any(k.startswith("flip_") for p in t.people.values() for k in view(t, p)["you"]["can"])


@pytest.mark.parametrize("key,other", [("bomb", {"game": "nlhe", "bomb": True}), ("double", {"game": "nlhe", "double": True})])
def test_no_bomb_and_no_second_board_that_the_host_does_not_allow(key, other):
    t = make(3, games=["nlhe", "plo"], choice="hand")
    for p in t.people.values():
        assert code(send, t, p, "pick_game", **other) == "illegal"
        assert t.choosing is None or code(send, t, p, "choose_game", **other) in ("illegal", "forbidden")


def test_flips_go_off_with_the_next_hand_and_a_waiting_one_with_them():
    t = make(3)
    host(t, "start")
    host(t, "flip_start", amount=50)
    host(t, "settings", flips=False)
    assert t.flip and view(t, person(t, 1))["table"]["flips"] is True  # this hand was dealt while there were flips
    while t.hand:
        move(t, "fold")
    assert t.flip is None and t._settings()["flips"] is False and "flip_start" not in view(t, person(t, 1))["you"]["can"]
    host(t, "settings", flips=True)
    while t.hand:
        move(t, "fold")
    assert "flip_start" in view(t, person(t, 1))["you"]["can"]


def test_the_page_gets_the_list(tmp_path):
    with site(tmp_path / "p.db") as s:
        got = Player(s, "Maya").http("GET", "/api/presets").json()
    assert got == json.loads(json.dumps(LIST)) and set(got) == {"games", "tables", "presets", "off"}
    assert COMMANDS["settings"][0] == "host"
