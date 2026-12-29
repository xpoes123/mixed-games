"""Rules 1 and 2 in the games with a draw, over real sockets: discards, closed draws and open cards, with everything a table does around them."""
import json
import random
import re
from collections import Counter

import pytest
from websockets.exceptions import InvalidStatus

from poker.games import BOARD, ONCE
from poker.table import Clock
from test_privacy_hands import Referee, neutral, play_hand, salts_in
from test_server_helpers import Player, site, table, wait_for

DRAWS = [("pat", 0), ("keep", 1), ("refuse", 1), ("closed", 1), ("two", 2), ("five", 5)]
PLANS = ["down", "all in", "turn", "throw", "random", "early", "all in", "turn", "random", "down", "random", "throw"]


def check_rest(ref, text):
    """Answers that are not a state: no card and no salt of any hand, whoever asks."""
    assert not re.search(r'"[2-9TJQKA][cdhs]"', text)
    assert not salts_in(text, ref.salts().keys()), "a salt in an answer"


@pytest.mark.parametrize("game, seed", [("drawmaha", 0), ("drawmaha49", 5), ("drawmabacc", 1), ("drawmajack", 2), ("tictacbacc", 3), ("drawmabacc double", 4), ("sodraw", 6), ("sodrawbacc", 7), ("tictacbacc double", 0)])
def test_draws_never_leak_a_card(tmp_path, monkeypatch, game, seed):
    game, _, double = game.partition(" ")
    ref, rng, tally = Referee(), random.Random(seed), Counter()
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=2, runout=0.05)) as s:
        players = table(s, 5, games=[game], double=bool(double), run_twice="ask")
        stranger, away = Player(s, "Zed"), players[3]

        def back(p):
            """Drops the connection and comes back in the middle of it."""
            p.close()
            wait_for(lambda: p.closed)
            p.open()
            wait_for(lambda: all(x["connected"] for q in players for x in q.state["people"])
                     and len({json.dumps(neutral(q.state, q.state["you"]["seat"]), sort_keys=True) for q in players}) == 1)

        def ask_around():
            for p in [*players, stranger]:
                for path in (f"/api/t/{players[0].code}", "/healthz", f"/t/{players[0].code}"):
                    p.http("GET", path)

        def draw(p):
            if p is None:
                return all_choose(players, rng, tally)
            hand, seat = p.state["hand"], p.state["you"]["seat"]
            def cards(q):
                return [c.get("card") for x in q.state["hand"]["players"] if x["seat"] == seat for c in x["cards"]]
            def send(action, **fields):
                assert p.send("act", hand=hand["hand"], turn=hand["turn"], action=action, **fields).get("ok")
                wait_for(lambda: all(q.state["hand"]["turn"] > hand["turn"] for q in players))
            if p.state["legal"]["draw_keep"]:
                back(rng.choice(players))
                keep = tally["keep"] <= tally["refuse"]
                card, tally["keep" if keep else "refuse"] = cards(p)[-1], tally["keep" if keep else "refuse"] + 1
                assert all(cards(q) == [None] * (len(cards(p)) - 1) + [card] for q in players if q is not p)
                return send("draw_keep", keep=keep)
            what, count = DRAWS[tally["draws"] % 6] if plan != "throw" else DRAWS[-1]
            tally["draws"] += 1
            if tally["draws"] % 4 == 0:
                back(p if tally["draws"] % 8 else rng.choice([q for q in players if q is not p]))
                tally["reconnect"] += 1
                ask_around()
            before, first = cards(p), p.state["legal"]["draw"].get("from", 0)
            out = rng.sample(range(first, first + 5), count)
            send("draw", cards=out, **({"open": True} if what in ("keep", "refuse") else {}))
            tally[what if count != 1 else "one"] += 1
            left = [c for i, c in enumerate(before) if i not in out]
            assert cards(p)[:len(left)] == left and len(cards(p)) == len(before) or p.state["hand"]["done"] or p.state["hand"]["to_act"] is None

        def mood():
            hand = players[0].state["hand"]
            facing = any("legal" in q.state and q.state["legal"]["call"] is not None for q in players)
            return {"down": .9, "throw": .9, "all in": .1, "early": .4 if facing else .1, "random": rng.random(),
                    "turn": .9 if hand["street"] in ("preflop", "split", "flop", "corners") else .4 if facing else .1}[plan]

        players[0].do("start")
        for number, plan in enumerate([*PLANS, *["all in"] * 12]):  # the last ones only until a hand has been run twice
            if number >= len(PLANS) and tally["twice"]:
                break
            play_hand(ref, players, mood, rng, draw)
            done = players[0].state["hand"]
            tally.update({"twice": "boards" in done or game in ONCE, "folds": any(p["folded"] for p in done["players"]),
                          "showdown": any(p["shown"] for p in done["players"]), "reshuffle": len(done["seals"]) > 1})
            in_it = [p for p in players if p.state["you"]["seat"] in {x["seat"] for x in done["players"]}]
            tally["watching"] += len(in_it) < 5
            if number % 3 == 0:  # somebody shows one card by choice, not one of the discards
                p = rng.choice(in_it)
                own = next(q for q in p.state["hand"]["players"] if q["seat"] == p.state["you"]["seat"])
                ref.shown[done["hand"]].setdefault(own["seat"], set()).add(own["cards"][1]["salt"])
                assert p.send("show", cards=[1]).get("ok")
            if len(done["board"]) < BOARD[game]:
                ref.hunted[done["hand"]] = in_it[-1].id
                reply = in_it[-1].send("rabbit", hand=done["hand"])
                if done["street"] in ("preflop", "split", "flop", "corners", "draw"):  # the draw would have changed the cards
                    assert reply["error"] == "too_late"
                elif reply.get("error") == "too_late":  # two squares and many draws: the deck had too few left for the rest
                    assert double and game == "tictacbacc"
                else:
                    assert reply.get("ok")
                    tally["rabbit"] += 1
            ask_around()
            if number == 2:
                with pytest.raises(InvalidStatus) as e:
                    stranger.open(players[0].code)
                stranger.got.append(e.value.response.body.decode())
                stranger.http("POST", f"/api/t/{players[0].code}/pin", {"name": "Maya", "pin": "000000"})
                stranger.ask(players[0].code)
            if number in (5, 9):  # hands watched from a seat at the table
                away.do("sit_out" if number == 5 else "sit_in")
            for p in players[0].state["people"]:
                if p["stack"] < 400:
                    players[0].do("set_stack", person=p["id"], stack=1000)
    assert all(tally[k] for k in ("pat", "keep", "refuse", "one", "two", "five", "reconnect", "twice", "folds", "showdown", "reshuffle", "rabbit", "watching")), tally

    frames = 0
    for p in [*players, stranger]:
        for text in p.got:
            m = json.loads(text) if text[:1] == "{" else {}
            if m.get("type") == "state":
                assert p is not stranger
                ref.check_frame(text, m["you"]["seat"])
                frames += 1
            else:
                check_rest(ref, text)
    assert frames > 300

    # The referee can fail: the closed discards of one player, put into what another was sent on that turn, or on any later one.
    planted = 0
    for spy in players[:2]:
        for m in [m for m in spy.states if m["hand"]][::25]:
            hid, seat = m["hand"]["hand"], m["you"]["seat"]
            m = m | {"history": []}  # ten hands together may well have shown all 52 cards
            turns = {t: hands for t, hands in ref.held[hid].items() if t <= m["hand"]["turn"]}
            gone = {c for x in ref.held[hid][0] if x != seat for hands in turns.values() for c in hands[x]}
            allowed = {ref.secret[hid][salt] for salt in ref.entitled(m, seat)}
            for card in sorted(gone - set().union(*ref.held[hid][m["hand"]["turn"]].values()) - allowed):
                for leak in (card, next(salt for salt, c in ref.secret[hid].items() if c == card)):
                    with pytest.raises(AssertionError, match="not theirs"):
                        ref.check_frame(json.dumps(m | {"log": [*m["log"], {"at": 1, "text": leak}]}), seat)
                    planted += 1
    assert planted > 10


def all_choose(players, rng, tally):
    """Everybody still in passes, throws away or splits: in any order, somebody may lose the line in the middle, and nothing but who is ready is told before the last one."""
    turn, left = players[0].state["hand"]["turn"], [p for p in players if "legal" in p.state]
    rng.shuffle(left)
    for i, p in enumerate(left):
        hand, pick = p.state["hand"], p.state["legal"]["pick"]
        many = len(next(x for x in hand["players"] if x["seat"] == p.state["you"]["seat"])["cards"])
        assert p.send("act", hand=hand["hand"], turn=turn, action=pick["do"], cards=rng.sample(range(many), pick["count"])).get("ok")
        if i < len(left) - 1:
            wait_for(lambda: all(sum(x.get("ready", False) for x in q.state["hand"]["players"]) > i for q in players))
            assert all(q.state["hand"]["turn"] == turn for q in players)
            if rng.random() < .2:  # back in the middle of it, with or without having chosen
                q = rng.choice(players)
                q.close()
                wait_for(lambda: q.closed)
                q.open()
                wait_for(lambda: all(x["connected"] for y in players for x in y.state["people"]))
                tally["reconnect"] += 1
    wait_for(lambda: all(q.state["hand"]["turn"] > turn or q.state["hand"]["done"] for q in players))
    tally[pick["do"]] += 1


def test_passes_never_leak_a_card(tmp_path, monkeypatch):
    """Cards that go from hand to hand: who gives and who gets know them, for good, and nobody else, not even that a choice was made early or how."""
    ref, rng, tally = Referee(), random.Random(6), Counter()
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=0.5, runout=0.05)) as s:
        players = table(s, 5, games=["pass49"], run_twice="ask")
        stranger = Player(s, "Zed")

        players[0].do("start")
        for number in range(10):
            plan = [.9, .1, .4, .9, .5][number % 5]
            play_hand(ref, players, lambda: plan if plan != .5 else rng.random(), rng, lambda _: all_choose(players, rng, tally))
            done = players[0].state["hand"]
            tally.update({"twice": "boards" in done, "folds": any(p["folded"] for p in done["players"]), "showdown": any(p["shown"] for p in done["players"])})
            if len(done["board"]) < 5:
                ref.hunted[done["hand"]] = players[1].id
                tally["rabbit"] += bool(players[1].send("rabbit", hand=done["hand"]).get("ok"))
            for p in [*players, stranger]:
                for path in (f"/api/t/{players[0].code}", "/healthz"):
                    p.http("GET", path)
            for p in players[0].state["people"]:
                if p["stack"] < 400:
                    players[0].do("set_stack", person=p["id"], stack=1000)
    assert all(tally[k] for k in ("pass", "reconnect", "folds", "showdown")), tally

    frames = planted = 0
    for p in [*players, stranger]:
        for text in p.got:
            m = json.loads(text) if text[:1] == "{" else {}
            if m.get("type") == "state":
                assert p is not stranger
                ref.check_frame(text, m["you"]["seat"])
                frames += 1
            else:
                check_rest(ref, text)
    assert frames > 200
    # The referee can fail: what one player passed, told to somebody who neither gave nor got it.
    for m in [m for m in players[0].states if m["hand"] and m["hand"]["street"] not in ("preflop", "first pass") and not m["hand"]["done"]][::10]:
        hid, me = m["hand"]["hand"], m["you"]["seat"]
        m = m | {"history": []}
        allowed = {ref.secret[hid][salt] for salt in ref.entitled(m, me)}
        for seat in ref.held[hid][0]:
            for card in {c for x in ref.passed(hid, m["hand"]["turn"], seat) for c in x["gave"]} - allowed:
                with pytest.raises(AssertionError, match="not theirs"):
                    ref.check_frame(json.dumps(m | {"log": [*m["log"], {"at": 1, "text": card}]}), me)
                planted += 1
    assert planted > 10
