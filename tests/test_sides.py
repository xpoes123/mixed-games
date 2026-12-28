"""Side games: the 7-2 bounty, stand-up and squid. Hands are made up at the table's own `_side_games` or dealt from a chosen deck."""
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from poker import table as mod
from poker.engine import Hand
from poker.games import Stakes
from poker.table import Clock, Table
from test_bomb import step
from test_engine import DRY, rig
from test_table import NOW, add, code, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import replay  # noqa: E402

DEUCE, OTHERS = "7h2d", ["AsAh", "KsKh", "QsQh", "8h8d", "9c9s"]


def table(n=4, holes=None, monkeypatch=None, board=DRY, **over):
    """With `holes` every hand is dealt them, in the order of the ring: left of the button first."""
    if holes:
        dealt = {k: rig(holes[:k], board=board).dump() for k in range(2, n + 1)}

        def new(hand_id, game, seats, button, stakes, *a):
            ring = sorted(seats, key=lambda s: (s[0] <= button, s[0]))
            return Hand.load({**dealt[len(seats)], "id": hand_id, "seats": [list(s) for s in ring], "button": button})
        monkeypatch.setattr(mod.Hand, "new", staticmethod(new))
    t = make(n, Clock(between_hands=6), **over)
    host(t, "start")
    return t


def stacks(t):
    return [p.stack for p in sorted(t.people.values(), key=lambda p: p.seat)]


def check(t):
    lines, wrong = replay(t.events)
    assert not wrong, wrong
    assert lines == t.view_for(t.host, NOW)["ledger"] and sum(x["net"] for x in lines) == 0
    assert all(p.stack >= 0 for p in t.people.values())


def won(t, *pots, kind="stand"):
    """As if the hand had ended with these pots: the seats that share each."""
    t.hand = None
    if not t.history:
        t.history = [{"pays": [], "shown": {}, "game": "plo", "players": []}]
    wins = [{"pot": i, "seat": s, "amount": 1} for i, seats in enumerate(pots) for s in seats]
    t._side_games(SimpleNamespace(wins=wins, game="plo"), NOW)
    return t.round and {t.people[pid].seat: n for pid, n in t.round["people"].items()}


def next_hand(t):
    if not t.hand:
        t._begin(NOW, t._ready(), "nlhe", t.button)


# --- 7-2 ---

def everybody_folds(t, but):
    while t.hand:
        move(t, "fold" if t._actor().seat != but else "call", NOW)


def ring(t):
    """Seats in the order of the holes."""
    return sorted(t.dealt, key=lambda s: (s <= t.button, s))


def test_a_shown_seven_deuce_is_paid_at_once(monkeypatch):
    t = table(4, [DEUCE, *OTHERS], monkeypatch, board="7c 7d 2s Js 4c", bounty=50)
    lucky = t.people[t.dealt[ring(t)[0]]]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", NOW)
    assert lucky.stack == 1000 + 30 + 150 and sorted(stacks(t))[:3] == [940, 940, 940]
    v = t.view_for(t.host, NOW)
    assert v["pays"] == v["history"][-1]["pays"] and v["you"]["bounty"] is None and "pays" not in v["hand"]
    [pay] = v["pays"]
    assert (pay["kind"], pay["person"], pay["each"], pay["missing"]) == ("bounty", lucky.id, 50, 0) and len(pay["moves"]) == 3
    assert t.log[-1]["text"] == f"{lucky.name} won with 7-2 and gets 50 from each player"
    check(t)


def test_after_a_fold_only_the_winner_is_told_and_may_show(monkeypatch):
    t = table(4, [OTHERS[0], DEUCE, *OTHERS[1:]], monkeypatch, bounty=50)  # the big blind
    lucky = t.people[t.dealt[ring(t)[1]]]
    everybody_folds(t, but=lucky.seat)
    assert lucky.stack == 1005 and not t.view_for(lucky.id, NOW)["pays"]
    for p in t.people.values():
        v = t.view_for(p.id, NOW)
        assert v["you"].pop("bounty") == (50 if p is lucky else None)
        assert "bounty" not in json.dumps({k: x for k, x in v.items() if k != "table"})
    assert "owed" not in json.dumps(t.dump())  # like the cards, never stored
    due = t.next_at
    t.command(lucky.id, {"type": "show", "cards": [0]}, NOW + 1)
    assert lucky.stack == 1005
    t.command(lucky.id, {"type": "show", "cards": [1]}, due - 1)
    assert lucky.stack == 1155 and t.view_for(lucky.id, NOW)["you"]["bounty"] is None and t.next_at > due
    t.command(lucky.id, {"type": "show", "cards": [0, 1]}, due - 1)
    assert lucky.stack == 1155  # once
    check(t)


def test_not_shown_in_time_is_not_paid(monkeypatch):
    t = table(3, [OTHERS[0], DEUCE, OTHERS[1]], monkeypatch, bounty=50)
    lucky = t.people[t.dealt[ring(t)[1]]]
    everybody_folds(t, but=lucky.seat)
    t.tick(t.next_at)
    assert t.hand and t.owed is None and code(t.command, lucky.id, {"type": "show", "cards": [0, 1]}, NOW) == "too_late"


@pytest.mark.parametrize("holes, board, over", [
    (["7h2d", "7s2c", "QsQh"], "7c 7d 2s Js 4c", {"bounty": 50}),  # shared
    (["7h3d", "KsKh", "QsQh"], "7c 7d 3s Js 4c", {"bounty": 50}),
    (["7h2d", "KsKh", "QsQh"], "Kc 9d 3s Js 4c", {"bounty": 50}),  # lost
    (["7h2d", "KsKh", "QsQh"], "7c 7d 2s Js 4c", {}),  # off
])
def test_no_bounty(monkeypatch, holes, board, over):
    t = table(3, holes, monkeypatch, board=board, **over)
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", NOW)
    assert not t.history[-1]["pays"] and t.owed is None


def test_you_pay_what_you_have(monkeypatch):
    t = table(3, [DEUCE, *OTHERS], monkeypatch, board="7c 7d 2s Js 4c", bounty=50)
    seats = ring(t)
    poor = t.people[t.dealt[seats[1]]]
    host(t, "set_stack", person=poor.id, stack=30)
    t.void_hand(NOW)
    t.button = seats[1]  # the next one moves on from here
    host(t, "start")
    lucky = t.people[t.dealt[ring(t)[0]]]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", NOW)
    [pay] = t.history[-1]["pays"]
    if lucky is not poor:
        assert poor.stack == 0 and pay["missing"] == 30 and t.log[-1]["text"].endswith(", 30 was missing")
    check(t)


# --- stand-up ---

def test_stand_up():
    t = table(4, side="stand", side_amount=20)
    assert t.round == {"kind": "stand", "amount": 20, "people": {person(t, i).id: 0 for i in range(4)}}
    assert t.view_for(t.host, NOW)["round"]["people"] == [{"person": person(t, i).id, "won": 0} for i in range(4)]
    assert won(t, [0, 1]) == {0: 1, 1: 1, 2: 0, 3: 0}  # a share is enough
    assert won(t, [0]) == {0: 2, 1: 1, 2: 0, 3: 0}
    assert won(t, [0], [3]) is None  # so is a side pot
    assert stacks(t) == [1020, 1020, 940, 1020] and t.log[-1]["text"] == "P2 was the last one standing and pays 20 each"
    check(t)
    next_hand(t)
    assert set(t.round["people"].values()) == {0}


def test_the_last_two_sit_down_together():
    t = table(3, side="stand", side_amount=20)
    won(t, [0])
    assert won(t, [1, 2]) is None and stacks(t) == [1000] * 3 and not t.history[-1]["pays"]


def test_the_last_one_standing_pays_what_they_have():
    t = table(4, side="stand", side_amount=20)
    person(t, 3).set_chips(50)
    won(t, [0])
    won(t, [1])
    won(t, [2])
    assert stacks(t) == [1017, 1017, 1016, 0] and t.history[-1]["pays"][0]["missing"] == 10


# --- squid ---

def test_squid():
    t = table(4, side="squid", side_amount=10)
    assert won(t, [0, 1]) == {0: 0, 1: 0, 2: 0, 3: 0}  # shared: no squid
    assert won(t, [0]) == {0: 1, 1: 0, 2: 0, 3: 0}
    assert won(t, [0], [1]) == {0: 2, 1: 1, 2: 0, 3: 0}
    assert won(t, [1], [1]) == {0: 2, 1: 3, 2: 0, 3: 0}
    assert won(t, [3]) is None
    assert stacks(t) == [1020, 1030, 940, 1010] and t.log[-1]["text"] == "P2 has no squid and pays 10 for each squid"
    check(t)


# --- people who come and go ---

@pytest.mark.filterwarnings("ignore::UserWarning")
@pytest.mark.parametrize("game", ["sohe", "plo double", "sohe double", "tictacbacc"])
def test_two_hands_or_two_boards_are_one_pot(game):
    game, _, double = game.partition(" ")
    """A squid only for who takes every part of a pot. Half of one, or one board, still sits you down in stand-up."""
    seen = {"shared": 0, "whole": 0, "nobody": 0}
    for seed in range(1000):
        if seed >= 60 and all(seen.values()):  # with four parts one player takes a whole pot in only 1 of 23 hands, so 60 are often too few
            break
        rng = random.Random(seed)
        got = {}
        for kind in ("squid", "stand"):
            t = table(3, side=kind, side_amount=20, games=[game])
            t.hand = None
            t.history = [{"pays": [], "shown": {}, "game": game, "players": []}]
            if kind == "squid":
                hand = Hand.new("h", game, [(s, 200) for s in t.dealt], t.button, Stakes(), double=bool(double))
                while not hand.done:
                    step(hand, rng, .02)
                parts = {}
                for w in hand.wins:
                    parts.setdefault(w["pot"], []).append(w["seat"])
            t._side_games(hand, NOW)
            got[kind] = {t.people[pid].seat: n for pid, n in t.round["people"].items()} if t.round else None
        whole = [s[0] for s in parts.values() if len(set(s)) == 1]
        if got["squid"]:
            assert got["squid"] == {s: whole.count(s) for s in got["squid"]}
        else:  # it ended at once: two of the three have one
            assert len(set(whole)) == 2
        if got["stand"]:
            assert got["stand"] == {s: int(any(s in x for x in parts.values())) for s in got["stand"]}
        halves = any(len({w.get("half"), w.get("run")} - {None}) for w in hand.wins)
        seen["shared"] += halves and any(len(set(s)) > 1 for s in parts.values())
        seen["whole"] += halves and bool(whole)
        seen["nobody"] += not whole
    assert all(seen.values()), seen


def test_who_comes_later_waits_for_the_next_round():
    t = table(3, side="stand", side_amount=20)
    new = add(t, 3)
    won(t, [0])
    next_hand(t)
    assert t.dealt[3] == new.id and new.id not in t.round["people"]
    won(t, [3])
    assert won(t, [1]) is None and new.stack == 1000


def test_sitting_out_or_broke_keeps_your_place():
    t = table(4, side="stand", side_amount=20)
    t.command(person(t, 3).id, {"type": "sit_out"}, NOW)
    won(t, [0])
    next_hand(t)
    assert 3 not in t.dealt
    won(t, [1])
    assert won(t, [2]) is None and person(t, 3).stack == 940


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_leaving_costs_nothing(how):
    t = table(4, side="stand", side_amount=20)
    gone = person(t, 3)
    won(t, [0])
    won(t, [1])
    if how == "leave":
        t.command(gone.id, {"type": "leave"}, NOW)
    else:
        host(t, "kick", person=gone.id)
    assert t.round is None and stacks(t) == [1000] * 3 and t.log[-1]["text"] == "The stand-up round is over, nobody pays"
    check(t)


def test_two_players_have_no_round():
    t = table(2, side="stand", side_amount=20)
    assert t.round is None
    add(t, 2)
    won(t, [0])
    next_hand(t)
    assert len(t.round["people"]) == 3


def test_a_flip_does_not_count():
    t = table(3, side="stand", side_amount=20)
    before = dict(t.round["people"])
    everybody_folds(t, but=-1)
    after = dict(t.round["people"])
    assert sum(after.values()) == sum(before.values()) + 1
    host(t, "flip_start", amount=100)
    t.tick(NOW)
    for p in list(t.people.values()):
        t.command(p.id, {"type": "flip_join", "yes": True}, NOW)
    now = NOW
    while t.history[-1].get("kind") != "flip" and now < NOW + 60:
        now += 1
        t.tick(now)
    assert t.history[-1]["kind"] == "flip" and t.round["people"] == after


# --- the settings ---

def test_settings():
    t = table(3)
    p = person(t, 1).id
    assert code(t.command, p, {"type": "settings", "bounty": 5}, NOW) == "forbidden"
    assert code(host, t, "settings", side="squid") == "invalid"
    assert code(host, t, "settings", side="both", side_amount=5) == "invalid"
    assert code(host, t, "settings", bounty=-1) == "invalid"
    host(t, "settings", side="squid", side_amount=10, bounty=5)
    assert t.side == "off"  # from the next hand
    everybody_folds(t, but=-1)
    t.tick(t.next_at)
    assert t.round["kind"] == "squid" and {k: t.view_for(p, NOW)["table"][k] for k in ("bounty", "side", "side_amount")} == {"bounty": 5, "side": "squid", "side_amount": 10}
    host(t, "settings", side_amount=30)
    everybody_folds(t, but=-1)
    assert t.round["amount"] == 10  # this round goes on as it began
    host(t, "settings", side="stand")
    assert t.round is None and t.side_amount == 30
    next_hand(t)
    assert t.round["kind"] == "stand" and t.round["amount"] == 30
    check(t)


def test_visitors_learn_nothing_and_old_tables_load():
    t = table(3, side="squid", side_amount=10, bounty=5)
    assert set(t.status_for("x", NOW)) == {"status", "title", "host"}
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).round == t.round
    for k in ("bounty", "side", "side_amount", "round"):
        del state[k]
    for h in state["history"]:
        del h["pays"]
    old = Table.load(state, hand, t.clock, NOW)
    assert (old.bounty, old.side, old.round) == (0, "off", None) and old.view_for(old.host, NOW)["pays"] == []


@pytest.mark.parametrize("seed", range(6))
def test_real_hands_add_up(seed):
    rng, now = random.Random(seed), NOW
    t = make(5, Clock(between_hands=6), games=["nlhe", "plo", "sohe", "pineapple", "tictacbacc", "drawmaha49"], rotate_every=2, double=seed % 3 == 1, bounty=30, run_twice="ask", side=["stand", "squid"][seed % 2], side_amount=15)
    host(t, "start")
    for _ in range(600):
        now += 1
        if t.hand and t._actor():
            legal = t.hand.legal()
            r = legal["raise"]
            if pick := legal.get("pick"):
                move(t, pick["do"], now, cards=list(range(pick["count"])))
            elif legal["draw"]:
                move(t, "draw", now, cards=rng.sample(range(5), rng.randint(0, 5)))
            elif r and rng.random() < .15:
                move(t, r["kind"], now, amount=r["max"])
            else:
                move(t, "check" if legal["check"] else rng.choice(["fold", "fold", "call"]), now)
        for p in list(t.people.values()):
            if not t.hand and t.view_for(p.id, now)["you"]["bounty"]:
                t.command(p.id, {"type": "show", "cards": [0, 1]}, now)
            if not t.hand and not p.stack:
                t.command(t.host, {"type": "set_stack", "person": p.id, "stack": 700}, now)
        now += 3
        t.tick(now)
        assert sum(x["net"] for x in t.view_for(t.host, now)["ledger"]) == 0 and all(p.stack >= 0 for p in t.people.values())
    lines, wrong = replay(t.events)
    assert not wrong and lines == t.view_for(t.host, now)["ledger"]
    assert sum(e["event"] == "side" and e["kind"] != "bounty" for e in t.events) >= 2
