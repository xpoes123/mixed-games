"""Throwing things at each other: who may, how often, who hears of it, and that it leaves no trace."""
import json
import time
from typing import get_args

import pytest

from poker.table import Clock, Table, Thing
from test_server_helpers import FREE, Player, act, actor, join, site, table, wait_for
from test_table import NOW, code, host, make, person

ITEMS = list(get_args(Thing))


@pytest.mark.parametrize("fields", [{}, {"item": "tomato"}, {"person": "x"}, {"person": "x", "item": "brick"}, {"person": "x", "item": "<b>"}, {"person": "x", "item": ["egg"]},
                                    {"person": "x", "item": None}, {"person": 5, "item": "egg"}, {"person": ["x"], "item": "egg"}, {"person": "x" * 33, "item": "egg"},
                                    {"person": "x", "item": "egg", "text": "hello"}, {"person": "x", "item": "egg", "cards": [0]}, {"person": "x", "item": "Egg"}])
def test_only_a_known_item_and_nothing_else(fields):
    t = make(3)
    assert code(t.command, t.host, {"type": "throw", **fields}, NOW) == "invalid"


def test_only_at_somebody_else_who_sits_here():
    t = make(3)
    a, b, c = (person(t, i).id for i in range(3))
    host(t, "start")
    before = json.dumps(t.dump())
    for item in ITEMS:
        assert t.command(a, {"type": "throw", "person": b, "item": item}, NOW) == {}  # also in the middle of a hand
    assert json.dumps(t.dump()) == before  # the table keeps nothing of it, so neither does the disk, the chat, a log or a restart
    assert code(t.command, a, {"type": "throw", "person": a, "item": "egg"}, NOW) == "illegal"
    assert code(t.command, a, {"type": "throw", "person": "0" * 16, "item": "egg"}, NOW) == "no_person"
    t.command(t.host, {"type": "kick", "person": c}, NOW)  # still in the hand, but gone
    assert code(t.command, a, {"type": "throw", "person": c, "item": "egg"}, NOW) == "no_person"
    assert code(t.command, c, {"type": "throw", "person": a, "item": "egg"}, NOW) == "not_found"


def test_the_host_can_turn_it_off():
    t = make(3)
    a, b = person(t, 0).id, person(t, 1).id
    assert t.view_for(b, NOW)["table"]["throws"] is True
    assert code(t.command, b, {"type": "settings", "throws": False}, NOW) == "forbidden"
    host(t, "settings", throws=False)
    assert t.view_for(b, NOW)["table"]["throws"] is False
    assert code(t.command, b, {"type": "throw", "person": a, "item": "egg"}, NOW) == "illegal"
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, Clock(), NOW).throws is False
    del state["throws"]  # as stored before there was such a thing
    assert Table.load(state, hand, Clock(), NOW).throws is True


def test_everybody_sees_it_once_and_nobody_later(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(turn=60, between_hands=60)) as s:
        ps = maya, leo, priya = table(s, 3)
        maya.do("start")
        wait_for(lambda: all(p.state["hand"] for p in ps))
        time.sleep(.2)
        seen, versions = [len(p.states) for p in ps], [p.state["version"] for p in ps]
        leo.do("throw", person=priya.id, item="tomato", key="k" * 8)
        assert leo.send("throw", person=priya.id, item="tomato", key="k" * 8)["ok"]  # sent again after a lost connection: thrown once
        for p in ps:
            wait_for(lambda: p.throws)
        time.sleep(.2)
        assert [p.throws for p in ps] == [[{"type": "throw", "from": leo.id, "to": priya.id, "item": "tomato"}]] * 3
        assert [len(p.states) for p in ps] == seen and [p.state["version"] for p in ps] == versions  # no state, so nothing to read from when one comes
        assert leo.send("throw", person=leo.id, item="egg")["error"] == "illegal" and leo.send("throw", person=priya.id, item="gun")["error"] == "invalid"
        late = Player(s, "Priya", priya.cookie)
        late.open(maya.code)
        assert "tomato" not in "".join(late.got)
        stranger = Player(s, "Zed")
        stranger.ask(maya.code)
        assert "tomato" not in stranger.status(maya.code).text
        time.sleep(.1)
        assert not late.throws and all(len(p.throws) == 1 for p in ps)
        who = actor(ps)
        act(who, "fold")  # the hand was not held up by any of it


def test_nobody_can_flood(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "throw": (3, 0)}) as s:
        maya, leo = table(s, 2)
        assert [maya.send("throw", person=leo.id, item="egg").get("error") for _ in range(5)] == [None] * 3 + ["slow_down"] * 2
        leo.do("throw", person=maya.id, item="rose")  # counted per person
        maya.do("chat", text="and apart from the chat")
        wait_for(lambda: len(leo.throws) == 4)
        time.sleep(.1)
        assert len(leo.throws) == 4


def test_a_slow_connection_is_not_closed_for_it(tmp_path):
    with site(tmp_path / "p.db") as s:
        maya, leo = table(s, 2)
        room = s.room(maya.code)
        sock = next(x for x in room.socks if x.person == leo.id)
        s.uvicorn.servers[0].get_loop().call_soon_threadsafe(lambda: [s.server._throw(room, maya.id, leo.id, "egg") for _ in range(500)])
        wait_for(lambda: leo.throws)
        maya.do("chat", text="x")
        leo.wait(lambda st: st["chat"])
        assert 0 < len(leo.throws) < 100 and not leo.closed and not sock.stop.is_set()


def test_bots_throw_back_now_and_then(tmp_path):
    with site(tmp_path / "p.db", bot_pace=.01) as s:
        p = Player(s, "Guest")
        r = p.http("POST", "/api/practice", {})
        p.code = r.json()["code"]
        p.open()
        bots = [x["id"] for x in p.state["people"] if x.get("bot")]
        for i in range(30):
            p.do("throw", person=bots[i % 3], item="pie")
        back = lambda: [m for m in p.throws if m["from"] in bots]
        wait_for(lambda: len(back()) >= 3)
        time.sleep(.2)
        assert len(back()) < 30 and all(m["to"] == p.id and m["item"] in ITEMS for m in back())
