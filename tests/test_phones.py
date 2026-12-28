"""The page says whether it is on a phone. Only the host and co-host learn who, and whoever picks the game that somebody is."""
import json
import re
from pathlib import Path

import pytest

from poker import games as games_mod
from poker.table import COMMANDS
from test_flip_roll import reload, send, view
from test_server_helpers import FREE, Player, site, table, wait_for
from test_table import NOW, host, make, person
from test_watch import watch

SAYS = ("phones", "small")  # every word for it in a state


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as s:
        yield s


def says(p, small):
    p.ws.send(json.dumps({"type": "screen", "small": small}))


def about(state):
    """Everything in a state that speaks of phones, wherever it is."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            out.extend((k, v) for k, v in x.items() if k in SAYS)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(state)
    return out


def test_only_the_host_and_co_host_learn_who(s):
    a, b, c = table(s, 3)
    assert a.state["phones"] == [] and not about(b.state) and not about(c.state)
    for p in (a, b, c):
        p.wait(lambda x: all(q["connected"] for q in x["people"]))  # that somebody has just connected is told too, and must not be counted
    frames = len(b.got), len(c.got)
    says(c, True)
    a.wait(lambda x: x["phones"] == [c.id])
    says(b, True)
    a.wait(lambda x: x["phones"] == [b.id, c.id])
    # Not even a message whose timing says that something was told.
    assert b.do("straddle", on=False) and (len(b.got), len(c.got)) == (frames[0] + 1, frames[1])
    a.do("cohost", person=b.id)
    b.wait(lambda x: x.get("phones") == [b.id, c.id])
    a.do("transfer", person=c.id)
    c.wait(lambda x: x.get("phones") == [b.id, c.id])
    a.wait(lambda x: "phones" not in x)
    c.do("cohost", person=None)
    b.wait(lambda x: "phones" not in x)
    for p in (a, b, c):  # each state ever sent, against the role its reader had in it
        for x in p.states:
            boss = p.id in (x["table"]["host"], x["table"]["cohost"])
            assert ("phones" in x) == boss and (boss or not about(x))


def test_the_newest_connection_counts(s):
    a, b = table(s, 2)
    says(b, True)
    a.wait(lambda x: x["phones"] == [b.id])
    laptop = Player(s, "Leo", b.cookie)
    laptop.code = b.code
    laptop.open()  # an older page, which says nothing
    a.wait(lambda x: x["phones"] == [])
    says(b, True)  # the older one of the two
    says(laptop, False)
    a.do("chat", text="x")
    assert a.state["phones"] == []
    laptop.close()
    a.wait(lambda x: x["phones"] == [b.id])
    says(b, False)
    a.wait(lambda x: x["phones"] == [])
    says(b, True)
    a.wait(lambda x: x["phones"] == [b.id])
    b.close()
    a.wait(lambda x: x["phones"] == [])
    b.open()  # nothing is kept from the connection before
    a.do("chat", text="y")
    assert a.state["phones"] == [] and s.room(a.code).small() == set()


def test_too_many_words_are_not_told_one_by_one_and_the_last_one_counts(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "screen": (4, 0)}) as s:
        a, b = table(s, 2)
        n = len(a.states)
        for i in range(21):
            says(b, i % 2 == 0)
        assert b.do("chat", text="x")  # it costs nobody the messages for play
        a.wait(lambda x: x["phones"] == [b.id])
        assert len(a.states) - n <= 5 and not b.closed and None not in b.replies
        for _ in range(60):
            says(b, True)
        assert wait_for(lambda: b.closed) == 1008


@pytest.mark.parametrize("raw", [{"type": "screen", "small": 1}, {"type": "screen", "small": "iPhone"}, {"type": "screen", "small": None}, {"type": "screen"},
                                 {"type": "screen", "small": True, "width": 390}, {"type": "screen", "small": [True]}])
def test_nothing_but_yes_or_no(s, raw):
    a, b = table(s, 2)
    b.ws.send(json.dumps(raw))
    assert wait_for(lambda: b.replies.get(None)) == {"re": None, "error": "invalid"}
    assert b.send(**raw)["error"] == "unknown_type" and "screen" not in COMMANDS
    a.do("chat", text="x")
    assert a.state["phones"] == []


def test_not_stored_and_not_in_the_log(s):
    a, b = table(s, 2)
    before = len(s.room(a.code).table.events)
    says(b, True)
    a.wait(lambda x: x["phones"] == [b.id])
    t = s.room(a.code).table
    assert len(t.events) == before and "small" not in t.dump()[0] and not reload(t).small
    assert not re.search(r"phone|screen", json.dumps(t.events) + json.dumps(t.log))


def test_who_picks_the_game_hears_only_that_somebody_is():
    t = make(3, choice="hand", games=["nlhe", "tictacbacc"])
    host(t, "start")
    send(t, t.people[t.choosing["person"]], "choose_game", game="nlhe")
    while t.next_event(NOW) is not None and t.next_event(NOW) <= NOW:
        t.tick(NOW)
    while t.hand:
        t.command(t._actor().id, {"type": "act", "turn_id": t.turn_id, "action": "fold"}, NOW)
    p, other = t.people[t.choosing["person"]], person(t, 2)
    assert p is person(t, 1) and not about(view(t, p))
    t.small = {other.id}
    assert about(view(t, p)) == [("small", True)] and not about(view(t, other)) and about(view(t)) == [("phones", [other.id])]
    t.small = {other.id, p.id}
    assert about(view(t, p)) == [("small", True)]  # one or two: the same to them
    t.small = {other.id}
    t.set_online(other.id, False, NOW)
    assert not about(view(t, p)) and view(t)["phones"] == []


def test_not_at_a_practice_table():
    t = make(2)
    t.practice, t.small = True, set(t.people)
    assert view(t)["phones"] == []


def test_the_page_names_only_real_games():
    source = (Path(games_mod.__file__).parent / "static/panel.js").read_text()
    named = re.findall(r'"(\w+)"', re.search(r"const CROWDED = \[(.*?)\]", source)[1])
    assert "tictacbacc" in named and set(named) <= {*games_mod.READY, "tesseract"}


def test_who_watches_hears_nothing_of_phones(s):
    a, b = table(s, 2)
    w = watch(a)
    frames = len(w.got)
    for p in (w, b):
        says(p, True)
    a.wait(lambda x: x["phones"] == [b.id])  # who watches does not count
    assert len(w.got) == frames and not any(about(x) for x in w.states)
