"""The Host part of the settings is only shown to the host and co-host. The server is what keeps everybody else out."""
import pytest

from poker.table import COMMANDS, HOST_AWAY
from test_flip_roll import send, view
from test_table import NOW, code, host, make, person

SETTINGS = {"choice": "random", "games": ["plo"], "stakes": {"small_blind": 50, "big_blind": 100}, "act_seconds": 5, "bank_seconds": 0, "bomb": 5, "double": True,
            "house": True, "run_twice": "off", "roll": "off", "straddle": True, "throws": False, "sweat": False, "bounty": 5, "title": "Mine"}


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
