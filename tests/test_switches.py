"""What an audit of every switch, and of an evening with everything on, found."""
import json
import random

import pytest

from poker.table import Table
from test_flip_roll import due, reload, send, view
from test_table import NOW, by_host, code, host, make, move, person


def fold_out(t, now=NOW):
    while t.hand:
        move(t, "fold", now)


# --- the table goes on by itself ---

def test_resume_deals_nothing_over_a_flip_that_is_still_asked():
    t = make(4)
    host(t, "settings", flips=True)
    host(t, "start")
    host(t, "pause")
    fold_out(t)
    assert t.status == "paused"
    host(t, "flip_start", amount=100)
    assert t.flip
    host(t, "start")
    assert t.status == "playing" and not t.hand and t.flip
    now = NOW
    while t.flip or not t.hand or getattr(t.hand, "flip", None):
        now = max(now, t.next_event(now))  # there is always a next step
        t.tick(now)
    assert t.hand


@pytest.mark.parametrize("way", ["online", "sits"])
def test_somebody_who_comes_back_broke_is_topped_up_and_two_are_dealt_in(way):
    t = make(2)
    host(t, "settings", credit=5000)
    p = person(t, 1)
    send(t, p, "top_up", to=1000)
    host(t, "start")
    if way == "online":
        t.set_online(p.id, False, NOW)
    else:
        send(t, p, "sit_out")
    host(t, "set_stack", person=p.id, stack=0)
    fold_out(t)
    due(t, NOW + 60)
    assert not p.stack and not t.hand
    if way == "online":
        t.set_online(p.id, True, NOW + 60)
    else:
        send(t, p, "sit_in", NOW + 60)
    assert p.stack == 1000
    due(t, NOW + 120)
    assert t.hand
