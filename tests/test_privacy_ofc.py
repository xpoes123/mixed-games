"""Open-face: the cards you have to set, what you threw away and a hand in Fantasyland are yours alone, and the first two stay so."""
import json
import random
import re
import sqlite3

import pytest

from poker import bots
from poker.table import Clock
from test_gamelog import cards_in
from test_privacy_hands import Referee, blind_rows, differing, neutral
from test_server_helpers import Player, site, table, wait_for
from test_watch import watch


def settled(ref, ps):
    v = [p.state for p in ps]
    marks = {(s["ofc"]["hand"], s["ofc"]["turn"]) if s["ofc"] else None for s in v}
    return v if len(marks) == 1 and None not in marks and ref.one_send(v) else None


@pytest.mark.parametrize("jokers", [False, True])
def test_hands_never_leak_a_card(tmp_path, monkeypatch, jokers):
    ref, rng, looked, landed = Referee(), random.Random(), 0, 0
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(between_hands=.1, choose=30)) as s:
        ps = table(s, 3, games=["nlhe"], ofc="only", ofc_point=2, ofc_jokers=jokers, watch=True)
        eye = watch(ps[0])
        room = s.room(ps[0].code)
        ps[0].do("start")
        last = None
        for n in range(20):
            if n >= 6 and looked >= 60 and landed >= 3:  # a hand with Fantasyland in it has fewer turns
                break
            wait_for(lambda: (st := settled(ref, ps)) and st[0]["ofc"]["hand"] != last and st[0]["ofc"]["phase"] == "play")
            while True:
                states = wait_for(lambda: settled(ref, ps))
                views = [neutral(x, x["you"]["seat"]) for x in states]
                assert all(v == views[0] for v in views), f"told different things: {sorted(set().union(*(differing(views[0], v) for v in views)))}"
                rows = [r for x in states if (r := blind_rows(json.loads(json.dumps(x["ofc"]))))]
                assert all(r == rows[0] for r in rows), "different rows"
                looked += 1
                h = states[0]["ofc"]
                if h["phase"] == "done":
                    break
                turn, able = h["turn"], [p for p in ps if p.state["ofc"]["mine"]["now"]]
                p = rng.choice(able)  # in Fantasyland whenever they like
                mine = p.state["ofc"]["mine"]
                wait_for(lambda: all(room.sent[q.state["you"]["id"]][1] == q.state["version"] for q in (*ps, eye)))  # what was sent before has come: who watches gets it last
                counts = [len(q.got) for q in (*ps, eye) if q is not p]
                assert p.send(**bots.ofc_set(p.state, rng, 2)).get("ok")
                if mine["round"] == 0:
                    landed += 1
                    if h["to_act"] is not None:  # nobody else is sent anything at all
                        assert counts == [len(q.got) for q in (*ps, eye) if q is not p]
                wait_for(lambda: all(not q.state["ofc"] or q.state["ofc"]["turn"] > turn or q.state["ofc"]["hand"] != h["hand"] or mine["round"] == 0 and not ((p.state["ofc"] or {}).get("mine") or {}).get("now") for q in ps))
            last = h["hand"]
            if n < 2:  # somebody in Fantasyland, and two
                room.table.fantasy = {p.id: 15 + 2 * k for k, p in enumerate(ps[:n + 1])}
        assert looked >= 60 and landed >= 3
        ps[0].do("pause")
        wait_for(lambda: not room.table.hand and not room.logging)
        secret = {v for cards, *_ in ref.deals.values() for v in cards}
        shown = {v for _, open_, _ in ref.deals.values() for v in open_[max(open_)]}
        kept = json.dumps(room.table.dump())
        assert not [v for v in secret - shown if v in kept], "the deck, or what was thrown away, is kept"
        stranger = Player(s, "Zed")
        for path in (f"/api/t/{ps[0].code}", "/healthz"):
            stranger.http("GET", path)
        assert not [v for v in secret if any(v in text for text in stranger.got)]
    for file in tmp_path.iterdir():
        if file.name.startswith("p.db"):
            raw = file.read_bytes().decode("latin1")
            assert not [v for v in secret - shown if v in raw]
    log = [e for (e,) in sqlite3.connect(tmp_path / "gamelog.db").execute("SELECT event FROM events")]
    assert any('"ofc_end"' in e for e in log) and not [e for e in log if cards_in(e) or re.search(r"[0-9a-f]{32}|foul|royalt|\bflush", e)]
    frames = [(p, text) for p in (*ps, eye) for text in p.got]
    for p, text in frames:
        if json.loads(text).get("type") == "state":
            ref.check_frame(text, json.loads(text)["you"].get("seat"))
    # The referee must be able to fail: with a card that somebody else threw away, by its salt and by its name.
    fake = next(m for m in (json.loads(t) for t in reversed(ps[0].got)) if m.get("ofc") and m["ofc"]["phase"] == "done")
    cards, open_, dealt = ref.deals[fake["ofc"]["hand"]]
    salt = next(v for v in dealt[max(dealt)][1] if v not in open_[max(open_)])
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps({**fake, "log": [{"at": 1, "text": salt}]}), 0)
