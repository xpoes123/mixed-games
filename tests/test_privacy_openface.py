"""Matches of open-face beside a poker game, over real sockets: nobody is sent a card that is not theirs to see, of the match or of the poker hand, and nobody is told of a limit."""
import json
import random
import re
import sqlite3

import pytest

from poker import bots
from poker.table import Clock
from test_gamelog import cards_in
from test_privacy_hands import Referee
from test_server_helpers import Player, site, table, wait_for
from test_watch import watch


def mine_of(p):
    s = p.state
    return next((m for m in (s["openface"] or {"matches": []})["matches"] if m["match"] == s["you"]["openface"]["match"]), None)


def test_a_match_beside_a_poker_hand_leaks_nothing(tmp_path, monkeypatch):
    ref, rng = Referee(), random.Random(3)
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(between_hands=.1)) as s:
        ps = table(s, 4, games=["nlhe"], watch=True)
        eye, room = watch(ps[0]), s.room(ps[0].code)
        ps[0].do("start")
        ids = [p.id for p in ps]
        ps[2].do("bankroll", limit=ps[2].state["ledger"][0]["bought_in"] + 317)
        ps[1].do("openface_ask", to=[ids[2]], terms={"point": 5, "stop": 100, "jokers": True})
        ask = wait_for(lambda: ps[2].state["you"]["openface"]["asks"])[0]["ask"]
        others = [len(p.got) for p in (ps[0], ps[1], ps[3], eye)]
        assert ps[2].send("openface_answer", ask=ask, ok=True)["error"] == "own_limit"
        assert [len(p.got) for p in (ps[0], ps[1], ps[3], eye)] == others, "nobody else hears that it failed"
        ps[2].do("bankroll", limit=None)
        ps[2].do("openface_answer", ask=ask, ok=True)
        early = 0
        for n in range(4):
            wait_for(lambda: all((m := mine_of(p)) and m["running"] and m["number"] == n + 1 for p in ps[1:3]))
            while True:
                able = [p for p in ps[1:3] if ((mine_of(p) or {}).get("hand") or {}).get("mine") and mine_of(p)["hand"]["mine"]["now"]]
                if not able:
                    if room.table.openface_game["matches"][0]["number"] > n + 1 or room.table.openface_game["matches"][0]["next"] or room.table.openface_game["matches"][0]["over"]:
                        break
                    continue
                p = rng.choice(able)
                m = mine_of(p)
                move = bots.ofc_set({"ofc": m["hand"], "you": {"seat": next(x["seat"] for x in m["hand"]["players"] if x["person"] == p.id)}}, rng, 2)
                move.pop("type")
                everyone = [q for q in (*ps, eye) if q is not p]
                wait_for(lambda: all(room.sent[q.state["you"]["id"]][1] == q.state["version"] for q in everyone))
                counts = [len(q.got) for q in everyone]
                r = p.send("openface_set", match=m["match"], **move)
                if move["round"] == 0 and m["hand"]["to_act"] is not None and r.get("ok"):
                    early += 1
                    assert counts == [len(q.got) for q in everyone], "it shows when somebody in Fantasyland is done"
                if not r.get("ok"):
                    assert r["error"] in ("stale", "not_your_turn"), r
            if n < 2:  # one in Fantasyland in the next hand
                g = room.table._face()
                g["matches"][0]["fantasy"] = {ids[1 + n]: 15}
                room.table.openface_game = g
            if n == 3:
                ps[1].send("openface_leave", match=m["match"], on=True)
        wait_for(lambda: not room.logging)
        assert ps[0].state["hand"], "the poker hand went on"
        secret = {v for cards, *_ in ref.deals.values() for v in cards}
        stranger = Player(s, "Zed")
        stranger.http("GET", f"/api/t/{ps[0].code}")
        assert not [v for v in secret if any(v in text for text in stranger.got)]
    log = [e for (e,) in sqlite3.connect(tmp_path / "gamelog.db").execute("SELECT event FROM events")]
    assert any('"openface_end"' in e for e in log) and not [e for e in log if cards_in(e) or re.search(r"[0-9a-f]{32}", e)]
    for p in (*ps, eye):
        for text in p.got:
            if json.loads(text).get("type") == "state":
                ref.check_frame(text, json.loads(text)["you"].get("seat"))
                if p is not ps[2]:
                    assert '"left":317' not in text.replace(" ", "")
    assert early, "nobody was done in Fantasyland before the others"
    # The referee must be able to fail: a card that somebody threw away, sent to who only watches.
    seen = next(x for x in map(json.loads, reversed(ps[1].got)) if x.get("openface") and (h := x["openface"]["matches"][0]["hand"]) and h["mine"] and h["mine"]["dead"])
    dead = seen["openface"]["matches"][0]["hand"]["mine"]["dead"][0]
    fake = next(x for x in map(json.loads, reversed(eye.got)) if x.get("openface") and x["openface"]["matches"][0]["number"] == seen["openface"]["matches"][0]["number"])
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps({**fake, "log": [{"at": 1, "text": dead["salt"]}]}), None)
    assert not any(m["hand"]["mine"] for p in (ps[0], ps[3], eye) for t in p.got if (x := json.loads(t)).get("openface") for m in x["openface"]["matches"] if m["hand"])
