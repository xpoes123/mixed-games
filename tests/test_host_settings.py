"""The Host part of the settings is only shown to the host and co-host. The server is what keeps everybody else out."""
import json

import pytest

from poker.table import COMMANDS, HOST_AWAY, Table
from test_flip_roll import send, view
from test_table import NOW, code, host, make, move, person

SETTINGS = {"choice": "random", "games": ["plo"], "stakes": {"small_blind": 50, "big_blind": 100}, "act_seconds": 5, "bank_seconds": 0, "bomb": 5, "double": True,
            "house": True, "run_twice": "off", "roll": "off", "straddle": True, "throws": False, "sweat": False, "pay_to_see": False, "bounty_card": 5, "title": "Mine"}


@pytest.mark.parametrize("role", ["player", "cohost", "stand-in"])
def test_only_the_host_changes_the_table(role):
    t, now = make(3), NOW
    p = person(t, 1)
    if role == "cohost":
        host(t, "cohost", person=p.id)
    if role == "stand-in":
        t.host_away_since, now = NOW, NOW + HOST_AWAY
    before = t._settings()
    for key, value in SETTINGS.items():
        assert code(send, t, p, "settings", now, **{key: value}) == "forbidden", key
    assert code(send, t, p, "lock", now, locked=True) == "forbidden"
    assert t._settings() == before and not t.new_settings and not t.locked
    can = view(t, p, now)["you"]["can"]
    assert not {"settings", "lock"} & set(can)
    assert ("approve" in can) == (role == "cohost") and ("pause" in can) == (role == "stand-in")
    if role != "stand-in":
        assert code(send, t, p, "start", now) == "forbidden"


def test_the_host_may_and_loses_it_with_the_role():
    t = make(3)
    boss, p = t.people[t.host], person(t, 1)
    send(t, boss, "settings", title="Friday")
    send(t, boss, "transfer", person=p.id)
    assert code(send, t, boss, "settings", title="Mine") == "forbidden" and t.title == "Friday"
    send(t, p, "settings", title="Theirs")
    assert t.title == "Theirs" and COMMANDS["settings"][0] == "host"


def test_one_change_leaves_the_others_and_waits_where_only_the_host_sees_it():
    t = make(3)
    boss, p, q = t.people[t.host], person(t, 1), person(t, 2)
    host(t, "cohost", person=p.id)
    host(t, "start")
    before = t._settings()
    send(t, boss, "settings", stakes={"small_blind": 50, "big_blind": 100})  # two pages of the host's, each with one line of the settings
    send(t, boss, "settings", straddle=True)
    waits = view(t, boss)["next_settings"]
    assert waits["stakes"]["big_blind"] == 100 and waits["straddle"] is True and set(waits) == {"stakes", "straddle"} and t._settings() == before
    assert "next_settings" not in view(t, p) and "next_settings" not in view(t, q) and "next_settings" not in t.public_view(NOW)
    send(t, boss, "settings", straddle=False)  # taken back before it started
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    boss = t.people[t.host]
    assert view(t, boss)["next_settings"]["straddle"] is False
    while t.hand:
        move(t, "fold")
    assert t._settings() == {**before, "stakes": waits["stakes"]} and view(t, boss)["next_settings"] == {}
