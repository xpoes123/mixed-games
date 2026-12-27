"""Rule 1 and 2: play real hands over real sockets, keep every byte, and check that no card reached anyone early or at all."""
import json
import random
import re
import time

import pytest

from poker import table as table_mod
from poker.table import Clock
from test_server_helpers import act, actor, site, table, wait_for

CARD = re.compile(r"[2-9TJQKA][cdhs]")
HEX32, HEX64 = re.compile(r"[0-9a-f]{32}"), re.compile(r"[0-9a-f]{64}")
ALLOWED_KEYS = {
    "state": {"boot", "turn_id", "flip", "flip_next", "rabbit", "run_twice", "roll", "choosing", "ledger", "rebuys", "type", "version", "now", "table", "you", "people", "hand", "legal", "timer", "shown", "next_hand_at", "chat",
              "history", "log", "requests", "pin_locked"},
    "hand": {"hand", "game", "name", "button", "turn", "to_act", "done", "street", "pot", "pots", "board", "boards", "players", "wins",
             "seals", "log", "kind", "roll", "bomb"},
    "player": {"seat", "person", "name", "stack", "bet", "folded", "all_in", "shown", "mucked", "drew", "cards"},
    "person": {"id", "name", "seat", "stack", "sitting_out", "connected", "left", "bank"},
    "log": {"type", "seat", "amount", "count", "name", "deck", "run", "pot", "half"},
    "win": {"pot", "half", "seat", "amount", "hand"},
    "card": {"card", "deck", "i", "salt"},
    "line": {"person", "name", "bought_in", "stack", "net", "left"},
    "rebuy": {"person", "name", "amount", "at", "approved"},
}


def strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif isinstance(x, str):
        yield x


class Referee:
    """Knows, from outside the server's projection, who may see what in each hand."""

    def __init__(self):
        self.secret = {}  # hand id -> salt -> card, all 52
        self.hole = {}  # hand id -> seat -> salts
        self.shown = {}  # hand id -> seat -> salts shown by choice
        self.order = {}  # hand id -> salts in the order the deck is dealt
        self.hunted = {}  # hand id -> who asked for the cards that would have come

    def watch(self, monkeypatch):
        """Look over the dealer's shoulder: the truth comes from the engine's secret dump, not from the server."""
        new = table_mod.Hand.new

        def spy(hand_id, game, seats, *rest):
            hand = new(hand_id, game, seats, *rest)
            deck = hand.dump()["decks"][0]
            self.secret[hand_id] = dict(zip(deck["salts"], deck["cards"], strict=True))
            self.hole[hand_id] = {seat: {c["salt"] for p in hand.view(seat)["players"] if p["seat"] == seat
                                         for c in p["cards"]} for seat, _ in seats}
            self.shown[hand_id] = {}
            self.order[hand_id] = [deck["salts"][i] for i in deck["order"]]
            return hand

        monkeypatch.setattr(table_mod.Hand, "new", spy)

    def check_hand(self, hand, me, shown=None):
        """`me` is the viewer's seat, or None for the public version kept in history."""
        hid = hand["hand"]
        folded = {s["seat"] for s in hand["players"] if s["folded"]}
        standing = {s["seat"] for s in hand["players"]} - folded
        for s in hand["players"]:
            for c in s["cards"]:
                if c == {"down": True}:
                    continue
                own = s["seat"] == me
                assert set(c) == ALLOWED_KEYS["card"] or own and set(c) == ALLOWED_KEYS["card"] | {"visible"}
                assert self.secret[hid][c["salt"]] == c["card"]
                assert c["salt"] in self.hole[hid][s["seat"]]
                if not own:
                    assert hand["done"] or hand["to_act"] is None, "an opponent's card before the hand ended or everyone was all in"
                    assert s["seat"] in standing and len(standing) > 1, "a folded or uncontested hand was sent"
                    assert s["shown"] and not s["mucked"]
        for seat, cards in (shown or {}).items():
            assert {c["salt"] for c in cards} <= self.shown[hid].get(int(seat), set())
            assert cards == sorted(cards, key=lambda c: c["card"]) and all(set(c) == ALLOWED_KEYS["card"] for c in cards)

    def entitled(self, state, me):
        """Every salt this state may contain."""
        ok = set()
        hands = [(state["hand"], state["shown"], me, state["rabbit"])] if state["hand"] else []
        hands += [(h, h["shown"], None, h["rabbit"]) for h in state["history"]]
        for hand, shown, seat, rabbit in hands:
            hid = hand["hand"]
            self.check_hand(hand, seat, shown)
            ok |= {c["salt"] for c in hand["board"]}
            if "boards" in hand:
                one, two = ([c["salt"] for c in b] for b in hand["boards"])
                after = self.order[hid][sum(map(len, self.hole[hid].values())):]
                shared = next((i for i, (a, b) in enumerate(zip(one, two)) if a != b), len(two))
                assert hand["boards"][0] == hand["board"] and one == after[:len(one)]
                assert two[shared:] == after[5:5 + len(two) - shared] and (len(one) == 5 or two == one[:len(two)])
                ok |= set(two)
            if rabbit:
                assert hand["done"] and set(rabbit) == {"by", "cards"} and rabbit["by"] == self.hunted[hid]
                assert all(set(c) == ALLOWED_KEYS["card"] and self.secret[hid][c["salt"]] == c["card"] for c in rabbit["cards"])
                after_holes = self.order[hid][sum(map(len, self.hole[hid].values())):][:5]
                assert [c["salt"] for c in hand["board"] + rabbit["cards"]] == after_holes
                ok |= {c["salt"] for c in rabbit["cards"]}
            assert not {c["salt"] for c in hand["board"]} & set().union(*self.hole[hid].values()), "a hole card on the board"
            ok |= self.hole[hid].get(seat, set())
            ok |= set().union(*self.shown[hid].values()) if self.shown[hid] else set()
            if hand["done"] or hand["to_act"] is None:
                ok |= set().union(*(self.hole[hid][s["seat"]] for s in hand["players"] if s["shown"] and not s["folded"]))
        return ok

    def check_frame(self, text, me):
        m = json.loads(text)
        if m.get("type") != "state":
            assert set(m) <= {"re", "ok", "error", "version"}, m
            return
        assert set(m) <= ALLOWED_KEYS["state"]
        for hand in [m["hand"], *m["history"]]:
            if hand:
                assert set(hand) <= ALLOWED_KEYS["hand"] | ({"shown", "rabbit"} if hand is not m["hand"] else set())
                assert all(set(s) == ALLOWED_KEYS["player"] for s in hand["players"])
                assert all(set(w) - {"run"} == ALLOWED_KEYS["win"] and ("run" in w) == ("boards" in hand) for w in hand["wins"])
                assert all(set(e) <= ALLOWED_KEYS["log"] for e in hand.get("log", []))
                assert all(w["hand"] is None or not re.search(rf"\b{CARD.pattern}\b", w["hand"]) for w in hand["wins"])
        assert all(set(p) == ALLOWED_KEYS["person"] for p in m["people"])
        assert all(set(x) == ALLOWED_KEYS["line"] for x in m["ledger"]) and sum(x["net"] for x in m["ledger"]) == 0
        assert all(set(r) == ALLOWED_KEYS["rebuy"] for r in m["rebuys"])
        ok = self.entitled(m, me)
        every = {salt: card for deck in self.secret.values() for salt, card in deck.items()}
        ok_cards = {every[s] for s in ok}
        # Whatever the field, however it got there:
        seals = {s for deck in (m["hand"] or {}).get("seals", []) for s in deck}
        for s in strings(m):
            if CARD.fullmatch(s):
                assert s in ok_cards, "a card that is not theirs to see"
            elif HEX32.fullmatch(s):
                assert s in ok, "a salt that is not theirs to see"
            elif HEX64.fullmatch(s):
                assert s in seals, "a hash that is not a seal"
        assert not [s for s in every if s in text and s not in ok]


def neutral(state, seat):
    """What is left after removing everything that is meant to differ between viewers."""
    s = json.loads(json.dumps(state))
    for key in ("version", "now", "you", "legal", "requests", "pin_locked"):
        s.pop(key, None)
    (s["run_twice"] or {}).pop("yours", None)
    if s["hand"]:
        for p in s["hand"]["players"]:
            if p["shown"]:
                p["cards"] = sorted(({k: c[k] for k in c if k != "visible"} for c in p["cards"]), key=str)
            elif p["seat"] == seat and s["hand"]["to_act"] is None:
                p["cards"] = []
            elif p["seat"] == seat and not s["hand"]["done"]:
                p["cards"] = [] if p["folded"] else [{"down": True} for _ in p["cards"]]
    return s


def play_hand(ref, players, mood, rng):
    while True:
        def settled():
            states = [p.state for p in players]
            hands = [st["hand"] for st in states]
            if any(h is None for h in hands) or len({(h["hand"], h["turn"], h["done"]) for h in hands}) != 1:
                return False
            return hands[0]["hand"] != getattr(ref, "last", None) and states
        states = wait_for(settled)
        hand = states[0]["hand"]
        if hand["done"]:
            ref.last = hand["hand"]
            return
        views = [neutral(st, st["you"]["seat"]) for st in states]
        assert all(v == views[0] for v in views), "two players were told different things"
        if hand["to_act"] is None:  # "run it twice?", or the rest of the board is coming
            assert not any("legal" in q.state for q in players)
            for q, st in zip(players, states):
                if st["run_twice"] and st["run_twice"].get("yours", 0) is None:
                    assert q.send("run_twice", yes=mood() < 0.9).get("ok")
            wait_for(lambda: all(q.state["hand"]["turn"] != hand["turn"] or q.state["hand"]["done"] for q in players))
            continue
        p = actor(players)
        legal = p.state["legal"]
        assert sum("legal" in q.state for q in players) == 1
        roll = mood()
        r = legal["raise"]
        if r and roll < 0.3:
            amount = rng.choice([r["min"], r["min"], r["pot"] or r["min"], r["max"]])
            reply = act(p, r["kind"], max(r["min"], min(r["max"], amount)))
        elif legal["call"] is not None and roll < 0.5 or not legal["check"] and legal["call"] is None:
            reply = act(p, "fold")
        else:
            reply = act(p, "check" if legal["check"] else "call")
        assert reply.get("ok"), reply


@pytest.mark.parametrize("game, seed", [*((g, s) for g in ("nlhe", "plo") for s in range(4)), ("plo5", 2), ("plo6", 3), ("omahabac", 1), ("omahajack", 2)])
def test_full_hands_never_leak_a_card(tmp_path, monkeypatch, game, seed):
    ref = Referee()
    ref.watch(monkeypatch)
    rng = random.Random(seed)  # choices only; cards are really random
    n = [2, 3, 5, 6][seed]
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=0.5, runout=0.05)) as s:
        players = table(s, n, games=[game], run_twice="ask")
        endings = set()
        players[0].do("start")
        for number in range(12):
            # Mostly random play, but every run sees a hand nobody folds and one that everybody folds.
            play_hand(ref, players, lambda: {3: 0.9, 4: 0.4}.get(number, rng.random()), rng)
            done = players[0].state["hand"]
            endings.add("showdown" if any(p["shown"] for p in done["players"]) else "uncontested")
            if number % 3 == 0:  # somebody shows one card by choice
                p = rng.choice(players)
                own = next(q for q in p.state["hand"]["players"] if q["seat"] == p.state["you"]["seat"])
                assert own["cards"], "your own cards must still be there to show"
                ref.shown[done["hand"]].setdefault(p.state["you"]["seat"], set()).add(own["cards"][1]["salt"])
                assert p.send("show", cards=[1]).get("ok")
            if len(done["board"]) < 5 and number % 2 == 0:
                ref.hunted[done["hand"]] = players[-1].id
                assert players[-1].send("rabbit", hand=done["hand"]).get("ok")
            for p in players[0].state["people"]:
                if p["stack"] < 200:
                    players[0].do("set_stack", person=p["id"], stack=1000)
        assert endings == {"showdown", "uncontested"}
    frames = 0
    for p in players:
        for text in p.got:
            m = json.loads(text)
            if m.get("type") == "state":
                ref.check_frame(text, m["you"]["seat"])
                frames += 1
    assert frames > 100
    # The referee itself must be able to fail: slip one hidden card into a good frame.
    spy = players[1]
    seat = spy.state["you"]["seat"]
    fake = next(m for m in map(json.loads, reversed(spy.got)) if m.get("hand"))
    fake["history"] = []  # ten hands together may well have shown all 52 cards
    ref.check_frame(json.dumps(fake), seat)
    hidden = next(card for salt, card in ref.secret[fake["hand"]["hand"]].items()
                  if card not in json.dumps(fake) and salt not in ref.entitled(fake, seat))
    fake["log"].append({"at": 1, "text": hidden})
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps(fake), seat)


def test_own_cards_go_away_after_the_showing_time(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(between_hands=0.2)) as s:
        a, b = table(s, 2)
        a.do("start")
        first = actor([a, b])
        own = next(p for p in first.state["hand"]["players"] if p["seat"] == first.state["you"]["seat"])["cards"]
        a.do("pause")
        act(first, "fold")
        first.wait(lambda st: st["hand"]["done"])
        assert own[0]["salt"] in json.dumps(first.state)
        first.wait(lambda st: own[0]["salt"] not in json.dumps(st), 3)
        assert first.send("show", cards=[0])["error"] == "too_late"
        t = s.room(a.code).table
        assert t.hand is None and t.own == {}


def test_changes_others_cannot_see_send_them_nothing(tmp_path):
    """No message at all, not an identical one: its arrival would be a signal."""
    from test_server_helpers import Player
    with site(tmp_path / "p.db") as s:
        host, leo, priya = table(s, 3)
        host.do("start")
        turn = actor([host, leo, priya])
        others = [p for p in (host, leo, priya) if p is not turn]
        time.sleep(0.05)
        before = [len(p.got) for p in others]
        assert act(turn, "raise", 1)["error"] == "illegal"  # a slip by the person thinking
        assert turn.send("act", hand="nope", turn=0, action="fold")["error"] == "stale"
        assert turn.send("move").get("ok")
        time.sleep(0.1)
        assert [len(p.got) for p in others] == before
        before = [len(p.got) for p in (leo, priya)]
        assert Player(s, "Zed").ask(host.code).status_code == 200
        host.wait(lambda st: st["requests"])
        time.sleep(0.1)
        assert [len(p.got) for p in (leo, priya)] == before


def test_errors_do_not_depend_on_cards(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        ps[0].do("start")
        turn = actor(ps)
        waiting = [p for p in ps if p is not turn]
        replies = [{k: v for k, v in act(p, a).items() if k != "re"} for p in waiting for a in ("fold", "check", "call")]
        assert replies == [{"error": "not_your_turn"}] * 6


def test_no_message_queues_an_action():
    """Queued actions live in the browser only, so the server cannot give them away."""
    assert not {k for k in table_mod.COMMANDS if "queue" in k or "pre" in k}
    assert set(table_mod.Act.model_fields) == {"turn_id", "hand", "turn", "action", "amount", "cards", "open", "keep"}
