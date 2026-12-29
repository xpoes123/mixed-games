"""Emotes: who may, how often, who hears of it, and that they leave no trace. In everything else they are like throws."""
import json
import re
import time
from pathlib import Path
from typing import get_args

import pytest

from poker import server as srv
from poker.table import Clock, Mood
from test_server_helpers import Player, act, actor, site, table, wait_for
from test_table import NOW, code, host, make, person

MOODS = list(get_args(Mood))


def test_the_page_draws_every_one_and_no_other():
    js = (Path(__file__).parent.parent / "poker/static/moods.js").read_text()
    drawn = re.findall(r"^  (\w+): \[\"", js[js.index("export const EMOTES"):js.index("export const IDS")], re.M)
    assert sorted(drawn) == sorted(MOODS)


def test_every_emote_has_a_sound_and_all_are_small():
    static = Path(__file__).parent.parent / "poker/static"
    clips, js = (static / "moodclips.js").read_text(), (static / "moods.js").read_text()
    placed = re.findall(r"(\w+): \[\d+, \d+\]", re.search(r"const TIME = \{(.*?)\};", js, re.S)[1])
    assert sorted(re.findall(r'"(\w+)":\[', clips)) == sorted(placed) == sorted(MOODS) and len(clips) < 150_000


@pytest.mark.parametrize("fields", [{}, {"emote": "brick"}, {"emote": "<b>"}, {"emote": ["wow"]}, {"emote": None}, {"emote": "Wow"}, {"emote": "wow", "person": "x"}, {"emote": "wow", "text": "hello"}, {"emote": "luck", "person": 5}])
def test_only_a_known_one_and_nothing_else(fields):
    t = make(3)
    assert code(t.command, t.host, {"type": "emote", **fields}, NOW) == "invalid"


def test_it_changes_nothing_and_the_host_can_turn_it_off():
    t = make(3)
    a, b, c = (person(t, i).id for i in range(3))
    host(t, "start")
    before = json.dumps(t.dump())
    for mood in MOODS:
        assert t.command(a, {"type": "emote", "emote": mood}, NOW) == {}  # also in the middle of a hand
    assert json.dumps(t.dump()) == before
    t.command(t.host, {"type": "kick", "person": c}, NOW)
    assert code(t.command, c, {"type": "emote", "emote": "bye"}, NOW) == "not_found"
    t = make(3)
    host(t, "settings", throws=False)
    assert code(t.command, person(t, 1).id, {"type": "emote", "emote": "wow"}, NOW) == "illegal"


def test_good_luck_may_be_to_somebody_else_who_sits_here():
    t = make(3)
    a, b, c = (person(t, i).id for i in range(3))
    before = json.dumps(t.dump())
    wish = lambda to, mood="luck": code(t.command, a, {"type": "emote", "emote": mood, "person": to}, NOW)
    assert t.command(a, {"type": "emote", "emote": "luck", "person": b}, NOW) == {} and json.dumps(t.dump()) == before
    assert [wish(b, m) for m in MOODS if m != "luck"] == ["invalid"] * (len(MOODS) - 1)
    assert wish(a) == "illegal" and wish("0" * 16) == "no_person"
    t.command(t.host, {"type": "kick", "person": c}, NOW)
    assert wish(c) == "no_person"
    host(t, "settings", throws=False)
    assert wish(b) == "illegal"


def test_everybody_sees_whom_it_was_wished(tmp_path):
    with site(tmp_path / "p.db", cool=srv.COOL) as s:
        ps = maya, leo, priya = table(s, 3)
        assert leo.send("emote", emote="luck", person=maya.id)["ok"]
        for p in ps:
            wait_for(lambda: p.emotes)
        assert [p.emotes for p in ps] == [[{"type": "emote", "from": leo.id, "emote": "luck", "to": maya.id}]] * 3
        assert leo.send("emote", emote="luck", person=priya.id)["error"] == "slow_down"  # the same wait as for every other
        assert maya.send("emote", emote="wow", person=leo.id)["error"] == "invalid" and maya.send("emote", emote="wow")["ok"]  # refused: no wait begins


def test_everybody_sees_it_once_and_nobody_later(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = maya, leo, priya = table(s, 3)
        time.sleep(.2)
        versions = [p.state["version"] for p in ps]
        for _ in range(2):  # sent again after a lost connection: seen once
            assert leo.send("emote", emote="cooler", key="k" * 8)["ok"]
        for p in ps:
            wait_for(lambda: p.emotes)
        time.sleep(.2)
        assert [p.emotes for p in ps] == [[{"type": "emote", "from": leo.id, "emote": "cooler"}]] * 3
        assert [p.state["version"] for p in ps] == versions
        late = Player(s, "Priya", priya.cookie)
        late.open(maya.code)
        stranger = Player(s, "Zed")
        stranger.ask(maya.code)
        assert "cooler" not in "".join(late.got) and "cooler" not in stranger.status(maya.code).text


def test_how_long_to_wait(monkeypatch):
    now = [100.]
    monkeypatch.setattr(srv.time, "monotonic", lambda: now[0])
    c = srv.Cooldown(**srv.COOL)
    left = lambda over=None: round(c.left("emote", "a", over), 3)

    def after(seconds, over=None):
        now[0] += seconds
        assert not left(over)
        c.take("emote", "a", over)
    assert not left() and c.message("emote", "a") is None
    after(0)
    assert left() == 5 and not c.left("emote", "b") and not c.left("throw", "a")  # each person, and emotes apart from throws
    after(5); after(5)
    assert left() == 20 and c.message("emote", "a") == {"type": "wait", "what": "emote", "ms": 20001, "of": 20000, "hand": None}
    now[0] += 19.9
    assert left() == .1
    after(.1)
    assert left() == 5  # waited out: counted from the start again
    after(5); after(26)
    assert left() == 5  # three, but not within 30 seconds
    after(5, "h1")  # the first after a hand
    assert left("h1") and not left("h2")
    c.take("emote", "a", "h2")
    assert left("h2") and left()


def test_a_reload_a_second_tab_and_another_emote_do_not_get_round_it(tmp_path):
    with site(tmp_path / "p.db", cool=srv.COOL) as s:
        maya, leo = table(s, 2)
        assert maya.send("emote", emote="wow")["ok"]
        assert [maya.send("emote", emote=m).get("error") for m in ("wow", "cry")] == ["slow_down"] * 2
        wait_for(lambda: maya.waits)
        assert len(maya.waits) == 1 and not leo.waits  # only their own pages hear of it
        w = maya.waits[0]
        assert {**w, "ms": 0} == {"type": "wait", "what": "emote", "ms": 0, "of": 5000, "hand": None} and 4000 < w["ms"] <= 5001
        again = Player(s, "Maya", maya.cookie)
        again.open(maya.code)
        wait_for(lambda: again.waits)
        assert again.waits[0]["ms"] <= w["ms"] and again.send("emote", emote="cry")["error"] == "slow_down"
        leo.do("emote", emote="wow")
        maya.do("throw", person=leo.id, item="egg")  # apart from throws, which have the same rule
        assert maya.send("throw", person=leo.id, item="rose")["error"] == "slow_down"
        wait_for(lambda: len(maya.waits) == 2)
        assert maya.waits[1]["what"] == "throw" and len(leo.emotes) == 2


def test_the_first_one_after_a_hand_never_waits(tmp_path):
    with site(tmp_path / "p.db", cool=srv.COOL, clock=Clock(turn=30, bank=30, between_hands=20)) as s:
        ps = maya, leo = table(s, 2)
        maya.do("start")
        who = actor(ps)
        assert who.send("emote", emote="sweat")["ok"] and who.send("emote", emote="sweat")["error"] == "slow_down"
        act(who, "fold")
        wait_for(lambda: who.state["hand"]["done"])
        assert who.send("emote", emote="cry")["ok"] and who.send("emote", emote="cry")["error"] == "slow_down"
        wait_for(lambda: len(who.waits) == 2)
        assert who.waits[1]["hand"] == who.state["hand"]["hand"]
