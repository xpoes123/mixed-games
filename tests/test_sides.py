"""Side games: the 7-2 bounty, stand-up and squid. Hands are made up at the table's own `_side_games` or dealt from a chosen deck."""
import json
import random
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from poker import table as mod
from poker.engine import Hand
from poker.games import AUCTIONS, GAMES, ONCE, READY, Stakes
from poker.table import Clock, SeatRequest, Table, parse
from test_bomb import settle, step
from test_engine import DRY, drawable, rig
from test_engine_playouts import paid_from_log
from test_table import NOW, add, all_pass, code, host, make, move, person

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


def won(t, *pots):
    """As if the hand had ended with these pots: the seats that share each, or {seat: chips}. The hand itself moves no chips."""
    t.hand = None
    if not t.history:
        t.history = [{"pays": [], "squid": None, "shown": {}, "game": "plo", "players": []}]
    wins = [{"pot": i, "half": None, "seat": s, "amount": n} for i, seats in enumerate(pots) for s, n in (seats if isinstance(seats, dict) else dict.fromkeys(seats, 1)).items()]
    t.history[-1]["pays"], t.history[-1]["squid"] = [], None
    t._side_games(SimpleNamespace(wins=wins, game="plo"), NOW)
    t._round_check(NOW)
    return t.round and {t.people[pid].seat: n for pid, n in t.round["people"].items()}


def next_hand(t):
    if not t.hand:
        t._new_round(t._ready(), NOW)
        t._begin(NOW, t._ready(), "nlhe", t.button)


def aside(t):
    return {p.seat: t.aside[p.id] for p in t.people.values() if p.id in t.aside}


def worth(t):
    """What each seat has, with what is set aside."""
    return [p.stack + t.aside.get(p.id, 0) for p in sorted(t.people.values(), key=lambda p: p.seat)]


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
        assert v["you"].pop("bounty") == (50 if p is lucky else None) and v["you"].pop("bounty_card") is None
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
    assert t.round == {"kind": "stand", "amount": 20, "cap": None, "stake": 1, "people": {person(t, i).id: 0 for i in range(4)}}
    v = t.view_for(t.host, NOW)
    assert v["round"]["people"] == [{"person": person(t, i).id, "won": 0, "aside": 60} for i in range(4)]
    assert stacks(t) == [940] * 4 and [x["stack"] for x in v["ledger"]] == [1000] * 4  # still theirs
    assert won(t, [0, 1]) == {0: 0, 1: 0, 2: 0, 3: 0}  # half is not enough
    assert stacks(t) == [940] * 4
    won(t, [0], [3])  # the side pot does not matter
    assert won(t, [1]) == {0: 1, 1: 1, 2: 0, 3: 0}
    assert stacks(t) == [1000, 1000, 940, 940] and aside(t) == {2: 60, 3: 60}
    assert won(t, [0]) == {0: 2, 1: 1, 2: 0, 3: 0}
    assert won(t, [3]) is None
    assert stacks(t) == [1020, 1020, 940, 1020] and t.log[-1]["text"] == "P2 was the last one standing and pays 20 each"
    assert not t.aside
    check(t)
    next_hand(t)
    assert set(t.round["people"].values()) == {0}


def test_the_last_two_cannot_sit_down_together():
    t = table(3, side="stand", side_amount=20)
    won(t, [0])
    assert won(t, [1, 2]) == {0: 1, 1: 0, 2: 0} and stacks(t) == [1000, 960, 960] and not t.history[-1]["pays"]
    assert won(t, [2]) is None and stacks(t) == [1020, 960, 1020]
    check(t)


# --- squid ---

def test_squid():
    t = table(4, side="squid", side_amount=10)
    assert stacks(t) == [910] * 4  # 10 for each of 3 squids of 3 others
    assert won(t, [0, 1]) == {0: 0, 1: 0, 2: 0, 3: 0} and t.round["stake"] == 2  # shared: it stays in the middle
    assert t.history[-1]["squid"] == {"seat": None, "person": None, "stake": 1, "got": 0, "held": 0, "why": "tie"}
    assert t.log[-1]["text"] == "No majority, so the next hand is for 2 squids"
    assert won(t, [0, 1], [1]) == {0: 0, 1: 0, 2: 0, 3: 0} and t.round["stake"] == 3  # nor half and a side pot
    t.round["stake"] = 2
    assert won(t, {1: 5}, {1: 1}) == {0: 0, 1: 2, 2: 0, 3: 0} and t.round["stake"] == 1  # one each hand, not one each pot
    assert t.history[-1]["squid"] == {"seat": 1, "person": person(t, 1).id, "stake": 2, "got": 2, "held": 2, "why": None}
    assert stacks(t) == [910, 1000, 910, 910]
    assert won(t, [0]) == {0: 1, 1: 2, 2: 0, 3: 0}
    assert won(t, [3]) is None
    assert stacks(t) == [1010, 1020, 960, 1010] and t.log[-1]["text"] == "P2 has no squid and pays 10 for each squid"
    [pay] = t.history[-1]["pays"]
    assert [(m["to"], m["amount"], m["squids"]) for m in pay["moves"]] == [(0, 10, 1), (1, 20, 2), (3, 10, 1)] and pay["missing"] == 0
    check(t)


def played(hand, *kinds):
    """What a finished hand of the engine does to a new round of each kind: {kind: (won by seat, squids for the next hand)}."""
    out = {}
    for kind in kinds or ("squid", "stand"):
        t = table(len(hand.seats), side=kind, side_amount=20)
        t.hand, t.dealt = None, dict(zip(sorted(hand.seats), t.dealt.values()))
        t.history = [{"pays": [], "squid": None, "shown": {}, "game": hand.game, "players": []}]
        t._side_games(hand, NOW)
        by = {pid: s for s, pid in t.dealt.items()}
        out[kind] = {by[pid]: n for pid, n in t.round["people"].items() if n}, t.round["stake"]
    return out


SCOOP, NOBODY = (lambda seat: {"squid": ({seat: 1}, 1), "stand": ({seat: 1}, 1)}), {"squid": ({}, 2), "stand": ({}, 1)}
SHOVE = ["3 raise 1000", "1 call", "2 call"]


@pytest.mark.parametrize("holes, stacks, moves, want", [
    (["AsAh", "KsKh", "QsQh"], [1000] * 3, SHOVE, SCOOP(1)),
    (["AsKh", "AhKs", "QsTh"], [1000] * 3, SHOVE, NOBODY),  # a tie
    (["AsAh", "KsKh", "QsQh"], [400, 1000, 1000], ["3 raise 1000", "1 call", "2 call"], SCOOP(1)),  # the side pot is another's, and bigger
    (["QsQh", "AsAh", "KsKh"], [400, 1000, 1000], ["3 raise 1000", "1 call", "2 call"], SCOOP(2)),  # main and side
    (["AsAh", "KsKh", "QsQh"], [400, 1000, 1000], ["3 raise 1000", "1 call", "2 fold"], SCOOP(1)),  # 600 go back uncalled
    (["AsAh", "KsKh", "QsQh"], [1000] * 3, ["3 raise 40", "1 fold", "2 fold"], SCOOP(3)),
])
def test_main_pots_side_pots_and_bets_nobody_called(holes, stacks, moves, want):
    h = rig(holes, board="7c 8d 2s Js 4c", stacks=stacks)
    for m in moves:
        seat, action, *n = m.split()
        h.act(int(seat), action, *map(int, n))
    assert h.done
    assert played(h) == want


def pot(game, *wins, seats=(0, 1, 2)):
    """A finished hand with these wins: (part, run, seat, chips) and the pot, if it is not the main one."""
    return SimpleNamespace(game=game, seats=list(seats), wins=[{"pot": p[0] if p else 0, "half": h, "run": r, "seat": s, "amount": n} for h, r, s, n, *p in wins])


@pytest.mark.parametrize("game, wins, want", [
    ("drawmaha", [("omaha", 1, 0, 26), ("omaha", 2, 1, 25), ("draw", 1, 1, 25), ("draw", 2, 1, 25)], 1),  # three quarters
    ("drawmaha", [("omaha", None, 0, 51), ("draw", None, 1, 50)], None),  # equal halves, and an odd chip
    ("drawmaha", [("omaha", 1, 0, 26), ("draw", 1, 1, 25), ("omaha", 2, 1, 25), ("draw", 2, 0, 25)], None),
    ("drawmaha", [("omaha", None, 0, 40), ("draw", None, 0, 20), ("draw", None, 2, 20)], 0),  # one part and half of the other
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 1, 33), ("bacc", None, 2, 33)], None),
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 1, 17), ("draw", None, 0, 16), ("bacc", None, 2, 33)], None),  # exactly half, 50 of 100
    ("drawmabacc", [("omaha", None, 0, 18), ("omaha", None, 1, 17), ("draw", None, 0, 35), ("bacc", None, 2, 34)], None),  # and 53 of 104
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 0, 33), ("bacc", None, 2, 33)], 0),
    ("drawmajack", [("omaha", None, 0, 67), ("draw", None, 1, 33)], 0),  # all bust: that part is the first one's
    ("drawmajack", [("omaha", None, 0, 34), ("omaha", None, 1, 33), ("draw", None, 2, 33)], None),
    ("drawmajack", [("omaha", 1, 0, 34), ("draw", 1, 1, 17), ("omaha", 2, 1, 17), ("draw", 2, 1, 17), ("blackjack", 2, 0, 16)], None),  # bust on one board only
    ("nlhe", [(None, 1, 1, 51), (None, 2, 0, 50)], None),
    ("nlhe", [(None, 1, 1, 26), (None, 1, 2, 25), (None, 2, 1, 50)], 1),
    ("nlhe", [(None, None, 1, 51), (None, None, 2, 50)], None),
    ("nlhe", [(None, None, 1, 30), (None, None, 2, 900, 1)], 1),  # the side pot is bigger
    ("nlhe", [(None, None, 1, 15), (None, None, 2, 15), (None, None, 2, 900, 1)], None),
    ("drawmabacc", [("omaha", None, 0, 1), ("draw", None, 1, 1)], None),  # two chips, three parts
    ("drawmabacc", [("omaha", None, 0, 1), ("draw", None, 0, 1)], 0),
])
def test_more_than_half_of_the_main_pot(game, wins, want):
    h = pot(game, *wins)
    assert mod.hand_winner(h) == want and played(h) == (NOBODY if want is None else SCOOP(want))


@pytest.mark.filterwarnings("ignore::UserWarning")
def test_both_runs_count():
    seen = set()
    for seed in range(300):
        h, rng = Hand.new("h", "nlhe", [(s, 200) for s in range(3)], 0, Stakes(), ask_runs=True), random.Random(seed)
        while not h.done:
            if h.waiting == "runs":
                h.choose_runs(2)
            elif h.waiting:
                h.deal_next()
            else:
                r = h.legal()["raise"]
                h.act(h.to_act, r["kind"], r["max"]) if r else h.act(h.to_act, "call" if h.legal()["call"] else "check")
        first, second = ({w["seat"] for w in h.wins if w["run"] == n and not w["pot"]} for n in (1, 2))
        won = [s for s in first & second if 1 in (len(first), len(second))]  # one alone, and any share of the other
        assert played(h) == (SCOOP(*won) if won else NOBODY)
        seen.add(bool(won))
        if len(seen) == 2 and seed > 20:
            return
    assert False, seen


def test_the_squid_waits_through_a_restart_and_for_the_cap():
    t = table(3, side="squid", side_amount=10, side_cap=3)
    end_hand(t)  # everybody folds
    [first] = [t.people[pid].seat for pid, n in t.round["people"].items() if n]
    a, b = [s for s in range(3) if s != first]
    for n in (2, 3, 4, 5):
        won(t, [a, b])
        assert t.round["stake"] == n
    t = Table.load(*stored(t), t.clock, NOW)
    t.restored(NOW, 0)
    assert t.round["stake"] == 5 and won(t, [a, b])[a] == 0 and t.round["stake"] == 6
    assert won(t, [first])[first] == 3 and t.round["stake"] == 1  # two more, the rest is gone
    won(t, [a, b])
    assert won(t, [b]) is None and stacks(t)[a] == 1000 + mine(t, a) - 50
    check(t)


def mine(t, seat):
    """Chips won or lost in the hands that were really played."""
    pid = next(p.id for p in t.people.values() if p.seat == seat)
    return sum(p["end"] - p["start"] for e in t.events if e["event"] == "end" for p in e["players"] if p["person"] == pid)


@pytest.mark.parametrize("cap", [1, 2, 3, 5])
def test_the_cap(cap):
    t = table(3, side="squid", side_amount=10, side_cap=cap)
    assert stacks(t) == [1000 - 20 * cap] * 3
    for _ in range(4):
        won(t, [0, 1])  # five at stake
    assert won(t, [0]) == {0: cap, 1: 0, 2: 0} and t.round["stake"] == 1  # the rest is gone
    assert won(t, [0]) == {0: cap, 1: 0, 2: 0} and t.round["stake"] == 1 and t.history[-1]["squid"]["why"] == "cap"
    assert won(t, [1]) is None and stacks(t) == [1000 + 10 * cap, 1010, 990 - 10 * cap]
    check(t)


# --- setting aside ---

def test_who_cannot_cover_is_not_in_the_round():
    t = make(5, Clock(between_hands=6), side="squid", side_amount=10)
    host(t, "set_stack", person=person(t, 4).id, stack=95)
    host(t, "start")
    assert t.round["people"].keys() == {person(t, i).id for i in range(4)} and stacks(t) == [910] * 4 + [95]
    assert t.view_for(t.host, NOW)["short"] == {"need": 120, "people": [person(t, 4).id]}
    assert t.log[-1]["text"] == "P4 can't set aside 120 and is not in this round"
    assert won(t, [4]) == {0: 0, 1: 0, 2: 0, 3: 0}  # neither pays nor collects, and wins nobody's squid
    assert t.history[-1]["squid"]["why"] == "outside" and t.round["stake"] == 1
    for i in range(3):
        won(t, [i])
    assert stacks(t) == [1010, 1010, 1010, 970, 95]
    check(t)


def test_a_big_blind_is_left_to_play_with():
    t = make(3, Clock(), side="stand", side_amount=100)
    host(t, "set_stack", person=person(t, 2).id, stack=209)
    host(t, "start")
    assert not t.round and stacks(t) == [1000, 1000, 209]
    t = make(3, Clock(), side="stand", side_amount=100)
    play = max(t.stakes["big_blind"], t.stakes["small_bet"])
    host(t, "set_stack", person=person(t, 2).id, stack=200 + play)
    host(t, "start")
    assert t.round and person(t, 2).stack == play


def test_under_three_who_can_cover_no_round_and_it_is_said_once():
    t = make(4, Clock(between_hands=6), side="squid", side_amount=100, side_cap=5)
    host(t, "start")
    assert t.round is None and stacks(t) == [1000] * 4 and t.view_for(t.host, NOW)["short"] == {"need": 1500, "people": []}
    said = "No squid round: fewer than three can set aside enough. With everybody it takes 1500"
    assert [x["text"] for x in t.log].count(said) == 1
    won(t, [0])
    next_hand(t)
    assert [x["text"] for x in t.log].count(said) == 1
    host(t, "settings", side_cap=1)
    won(t, [0])
    t._apply_settings(NOW)
    next_hand(t)
    assert t.round and stacks(t) == [700] * 4 and t.short is None
    check(t)


def test_set_aside_chips_cannot_be_bet_or_flipped(monkeypatch):
    t = table(3, ["AsAh", "KsKh", "QsQh"], monkeypatch, side="stand", side_amount=400)
    assert stacks(t) == [200] * 3 and all(s["stack"] + s["bet"] == 200 for s in t.view_for(t.host, NOW)["hand"]["players"])
    while t.hand:
        legal = t.hand.legal()
        move(t, legal["raise"]["kind"], NOW, amount=legal["raise"]["max"]) if legal["raise"] else move(t, "call", NOW)
    assert sorted(stacks(t)) == [0, 0, 1400]  # 600 won, 800 free again
    assert sorted(aside(t).values()) == [800, 800] and sorted(worth(t)) == [800, 800, 1400]
    assert code(host, t, "flip_start", amount=500) == "flip_too_big"
    check(t)


def test_broke_and_a_rebuy_stay_in_the_round(monkeypatch):
    t = table(3, ["AsAh", "KsKh", "QsQh"], monkeypatch, side="squid", side_amount=100)
    while t.hand:
        legal = t.hand.legal()
        move(t, legal["raise"]["kind"], NOW, amount=legal["raise"]["max"]) if legal["raise"] else move(t, "call", NOW)
    rich, a, b = sorted(t.people.values(), key=lambda p: -p.stack)
    assert a.stack == b.stack == 0 and t.aside == {a.id: 600, b.id: 600}
    t.command(a.id, {"type": "rebuy", "amount": 500}, NOW)
    host(t, "rebuy_answer", person=a.id, ok=True) if a.id != t.host else None
    assert a.stack == 500 and t.aside[a.id] == 600
    check(t)
    won(t, [a.seat])
    assert a.stack == 500 + 600 + 100 and b.stack == 600 - 200 and t.round is None  # broke, and still pays
    check(t)


def test_a_void_hand_changes_nothing():
    t = table(4, side="squid", side_amount=10)
    before = json.dumps(t.round)
    move(t, "call")
    t.void_hand(NOW)
    assert json.dumps(t.round) == before and stacks(t) == [910] * 4 and sum(t.aside.values()) == 360
    check(t)


# --- people who come and go ---

@pytest.mark.filterwarnings("ignore::UserWarning")
@pytest.mark.parametrize("game", [*(g for g in READY if g not in AUCTIONS), "plo double", "sohe double", "drawmajack double", "drawmabacc double"])
def test_who_won_a_real_hand(game):
    """The pots worked out without the engine and with every bet 5040 times as big, where there are no odd chips: one has more than half of the first."""
    game, _, double = game.partition(" ")
    seen = Counter()
    for seed in range(60):
        rng, start = random.Random(seed), dict(enumerate(((200, 90, 330, 200), (200, 203, 7, 41))[seed % 3 == 0]))
        hand = Hand.new("h", game, list(start.items()), 0, Stakes(), double=bool(double), ask_runs=not double and game not in ONCE)
        while not hand.done:
            step(hand, rng, (.04, .4)[seed % 2])
        view, ring = hand.view(None), [1, 2, 3, 0]
        folded = {p["seat"] for p in view["players"] if p["folded"]}
        paid = paid_from_log(view["log"], ring)
        paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
        hole = {s: [c["card"] for c in next(p for p in hand.view(s)["players"] if p["seat"] == s)["cards"]] for s in ring}
        boards = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: [c["card"] for c in view["board"]]}
        if len(folded) == 3:
            want = next(s for s in ring if s not in folded)
        else:
            main = Counter()
            for (_, n, s), x in settle(game, ring, {s: x * 5040 for s, x in paid.items()}, folded, hole, boards).items():
                main[s] += x * (n == 0)
            want = next((s for s, x in main.items() if 2 * x > main.total()), None)
        assert mod.hand_winner(hand) == want, (seed, view["wins"])
        seen["folded" if len(folded) == 3 else "nobody" if want is None else "won"] += 1
        seen["not all of it"] += want is not None and len({w["seat"] for w in hand.wins}) > 1
    assert seen["won"], seen
    parts = len(GAMES[game]["hands"])  # with one part and one board nobody wins only in a tie, and that is rare
    assert (seen["nobody"] or parts == 1) and (seen["not all of it"] or parts < 3), seen


def test_the_page_is_told_who_won():
    t = table(4, side="stand", side_amount=20)
    assert t.view_for(t.host, NOW)["winner"] is None
    end_hand(t)
    v = t.view_for(t.host, NOW)
    assert v["winner"] == v["history"][-1]["winner"] == {"seat": t.history[-1]["wins"][0]["seat"]} and "winner" not in v["hand"]
    del t.history[-1]["winner"]  # as an older version stored it
    t = Table.load(*stored(t), t.clock, NOW)
    v = t.view_for(t.host, NOW)
    assert v["winner"] is None and v["history"][-1]["winner"] is None


def test_who_comes_later_waits_for_the_next_round():
    t = table(3, side="stand", side_amount=20)
    new = add(t, 3)
    won(t, [0])
    next_hand(t)
    assert t.dealt[3] == new.id and new.id not in t.round["people"]
    won(t, [3])
    assert won(t, [1]) is None and new.stack == 1000


def test_sitting_out_keeps_your_place():
    t = table(4, side="stand", side_amount=20)
    t.command(person(t, 3).id, {"type": "sit_out"}, NOW)
    won(t, [0])
    next_hand(t)
    assert 3 not in t.dealt
    won(t, [1])
    assert won(t, [2]) is None and person(t, 3).stack == 940


def go(t, i, how="leave"):
    p = person(t, i)
    t.command(p.id, {"type": "leave"}, NOW) if how == "leave" else host(t, "kick", person=p.id)
    return p


def test_leaving_before_a_win_leaves_the_chips_until_the_end():
    t = table(4, side="squid", side_amount=10)
    won(t, [0])
    won(t, [0])
    gone = go(t, 3)
    v = t.view_for(t.host, NOW)
    assert v["round"]["left"] == [{"person": gone.id, "name": "P3", "aside": 90}] and v["ledger"][-1]["stack"] == 1000
    assert len(t.round["people"]) == 3 and stacks(t) == [1000, 910, 910]
    check(t)
    assert won(t, [1]) is None
    # 90 from who left, two squids to one; and the usual from the one without
    assert stacks(t) == [1000 + 60 + 20, 1000 + 30 + 10, 1000 - 30]
    left, last = t.history[-1]["pays"]
    assert left["left"] and left["seat"] is None and sum(m["amount"] for m in left["moves"]) == 90 and not last["left"]
    assert t.view_for(t.host, NOW)["ledger"][-1]["net"] == -90
    check(t)


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_leaving_as_one_of_the_last_two_ends_it_and_only_they_pay(how):
    t = table(4, side="stand", side_amount=20)
    won(t, [0])
    won(t, [1])
    go(t, 3, how)
    assert t.round is None and stacks(t) == [1020] * 3 and not t.aside
    assert t.log[-1]["text"] == "P3 left the stand-up round without a win: the 60 set aside go to the others"
    check(t)


def test_leaving_after_a_win_costs_nothing():
    t = table(4, side="squid", side_amount=10)
    won(t, [3])
    go(t, 3)
    assert len(t.round["people"]) == 3 and sum(t.aside.values()) == 270
    won(t, [0])
    assert won(t, [1]) is None and stacks(t) == [1010, 1010, 980] and t.view_for(t.host, NOW)["ledger"][-1]["net"] == 0
    check(t)


def test_leaving_in_the_middle_of_a_hand_waits_for_its_end():
    t = table(4, side="stand", side_amount=20)
    won(t, [0])
    won(t, [1])
    next_hand(t)
    p = person(t, 3)
    t.command(p.id, {"type": "leave"}, NOW)
    assert t.hand and t.round  # no chips move while cards are out
    everybody_folds(t, but=0)
    assert t.round is None and sum(worth(t)) == 3000 + 60 + sum(e["end"] - e["start"] < 0 and e["start"] - e["end"] for x in t.events if x["event"] == "end" for e in x["players"] if e["person"] == p.id)
    check(t)


def test_nobody_left_to_play_with_gives_everything_back():
    t = table(3, side="squid", side_amount=10)
    won(t, [0])
    go(t, 1)
    assert t.round is None  # one left without: who went pays, nobody else
    assert stacks(t) == [1060, 1000]
    t = table(3, side="squid", side_amount=10)
    t.void_hand(NOW)
    go(t, 1)
    assert len(t.round["people"]) == 2
    go(t, 2)
    assert t.round is None and not t.aside and stacks(t) == [1000] and all(x["net"] == 0 for x in t.view_for(t.host, NOW)["ledger"])
    check(t)


def test_coming_back_before_the_end_takes_the_place_again():
    t = table(4, side="stand", side_amount=20)
    t.void_hand(NOW)
    go(t, 3)
    back = add(t, 3)
    assert t.round["people"][back.id] == 0 and t.aside[back.id] == 60 and not t.view_for(t.host, NOW)["round"]["left"]
    assert all(x["net"] == 0 for x in t.view_for(t.host, NOW)["ledger"])
    check(t)
    next_hand(t)
    won(t, [3])
    assert back.stack == 1000 and not t.aside.get(back.id)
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
    host(t, "settings", side_amount=10, side="squid", side_cap=3, bounty=6)
    everybody_folds(t, but=-1)
    assert t.round["amount"] == 10 and t.aside  # nothing new for it
    host(t, "settings", side_amount=30)
    assert t.round is None and not t.aside and t.log[-1]["text"] == "The squid round is over, nobody pays"
    assert code(host, t, "settings", side_cap=4) == "invalid"
    host(t, "settings", side="stand")
    next_hand(t)
    assert t.round["kind"] == "stand" and t.round["amount"] == 30
    check(t)


def test_visitors_learn_nothing_and_old_tables_load():
    t = table(3, side="squid", side_amount=10, bounty=5)
    assert set(t.status_for("x", NOW)) == {"status", "title", "host", "watch"}
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).round == t.round
    for k in ("bounty", "side", "side_amount", "side_cap", "round", "aside", "short"):
        del state[k]
    for h in state["history"]:
        del h["pays"], h["squid"]
    old = Table.load(state, hand, t.clock, NOW)
    assert (old.bounty, old.side, old.round) == (0, "off", None) and old.view_for(old.host, NOW)["pays"] == []


def stored(t):
    return json.loads(json.dumps(t.dump()))


def test_a_restart_in_the_middle_of_a_round():
    t = table(4, side="squid", side_amount=10)
    t = Table.load(*stored(t), t.clock, NOW)  # in a hand
    t.restored(NOW, 0)
    assert aside(t) == dict.fromkeys(range(4), 90) and stacks(t) == [910] * 4
    won(t, [0])
    go(t, 3)
    events, t = t.events, Table.load(*stored(t), t.clock, NOW)  # and between two
    t.restored(NOW, 0)
    assert t.events[:len(events)] == events and stacks(t) == [1000, 910, 910] and sum(t.aside.values()) == 270
    assert won(t, [1]) is None and stacks(t) == [1055, 1055, 980]
    check(t)


def test_a_round_begun_when_a_share_was_enough_goes_on_under_the_new_rule():
    t = table(4, side="stand", side_amount=20)
    t.void_hand(NOW)
    pids = [person(t, i).id for i in (0, 1)]
    for pid in pids:  # as the version before did for a shared pot
        t.round["people"][pid] = 1
    t._set_free(pids, "won", NOW)
    t = Table.load(*stored(t), t.clock, NOW)
    t.restored(NOW, 0)
    assert won(t, [2, 3]) == {0: 1, 1: 1, 2: 0, 3: 0}
    assert won(t, [2]) is None and stacks(t) == [1020, 1020, 1020, 940]
    check(t)


def old_round(t):
    """The table as a version from before chips were set aside stores it."""
    state, hand = stored(t)
    del state["aside"], state["side_cap"], state["short"]
    state["round"] = {k: state["round"][k] for k in ("kind", "amount", "people")}
    return state, hand


def test_a_round_of_an_older_version_ends_as_it_began():
    t = table(4, side="squid", side_amount=10)
    t.void_hand(NOW)
    t = Table.load(*old_round(t), t.clock, NOW)
    t._record(NOW, "restored", number=None)  # as that version wrote it
    assert stacks(t) == [1000] * 4 and t.side_cap == 3
    host(t, "settings", side="squid", side_amount=10, side_cap=3)
    assert t.round
    for _ in range(4):
        won(t, [0])
    assert t.round["people"][person(t, 0).id] == 4  # without a cap, and nothing is set aside
    person(t, 3).set_chips(30)
    won(t, [1])
    assert won(t, [2]) is None and stacks(t) == [1020, 1005, 1005, 0] and t.history[-1]["pays"][0]["missing"] == 30


def test_leaving_a_round_of_an_older_version_costs_nothing():
    t = table(3, side="stand", side_amount=20)
    t.void_hand(NOW)
    t = Table.load(*old_round(t), t.clock, NOW)
    won(t, [0])
    go(t, 2)
    assert t.round is None and stacks(t) == [1000, 1000]


def test_going_back_a_version_gives_the_chips_back():
    t = table(4, side="squid", side_amount=10)
    won(t, [0])
    go(t, 3)
    state, _ = stored(t)
    assert [p["stack"] for p in state["people"]] == [1000] * 3 and state["gone"][-1]["stack"] == 1000
    t._record(NOW, "restored", number=None)
    lines, wrong = replay(t.events)
    assert not wrong and [x["stack"] for x in lines] == [1000] * 4


def test_cents_only_come_before_a_round():
    t = table(3, side="squid", side_amount=10)
    assert code(host, t, "settings", cents=True, stakes={"small_blind": 10, "big_blind": 20}) == "cents_late"
    t = make(3, side="squid", side_amount=10)
    host(t, "settings", cents=True, stakes={"small_blind": 10, "big_blind": 20})
    host(t, "settings", side_amount=25)
    host(t, "start")
    assert t.round["amount"] == 25 and stacks(t) == [2000 - 150] * 3 and t.log[-1]["amounts"] == [150]


def test_the_end_of_a_round_gets_its_time():
    t = table(4, side="squid", side_amount=10)
    everybody_folds(t, but=0)
    plain = t.own_until
    t.tick(t.next_at)
    now = NOW + 6
    for i in range(4):
        t.round["people"][person(t, i).id] = int(i != 3)
    while t.hand:
        move(t, "fold" if t._actor().seat else "call", now)
    assert 3.5 < plain - NOW < 4.5 and t.next_at - now == pytest.approx(mod._show_time({**t.history[-1], "log": []}, 0, t.history[-1]["pays"]) + 2.6, abs=.8) and t.next_at - now > 6


@pytest.mark.parametrize("seed", range(6))
def test_real_hands_add_up(seed):
    rng, now = random.Random(seed), NOW
    t = make(5, Clock(between_hands=6), games=["nlhe", "plo", "sohe", "pineapple", "tictacbacc", "drawmaha49", "pass49"], rotate_every=2, double=seed % 3 == 1, bounty=30, run_twice="ask", side=["stand", "squid"][seed % 2], side_amount=15, side_cap=[1, 2, 3, 5][seed % 4])
    host(t, "start")
    events = []
    for _ in range(1500):
        now += 1
        events, t.events = [*events, *t.events], []  # the server writes them down
        if t.hand and all_pass(t, now, rng):
            pass
        elif t.hand and t._actor():
            legal = t.hand.legal()
            r = legal["raise"]
            if pick := legal.get("pick"):
                move(t, pick["do"], now, cards=list(range(pick["count"])))
            elif legal["draw"]:
                move(t, "draw", now, cards=rng.sample(drawable(legal), rng.randint(0, 5)))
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
    events += t.events
    lines, wrong = replay(events)
    assert not wrong and lines == t.view_for(t.host, now)["ledger"]
    assert sum(e["event"] == "side" and e["kind"] != "bounty" for e in events) >= 2
    if t.side == "squid":  # some hands were nobody's, and the squid came to somebody later
        assert {e["why"] for e in events if e["event"] == "squid"} >= {"tie", None}


# --- with a bank, and with ledger lines of one person ---

def bank_round(t, now=NOW, bet=0):
    """The next deal is a round of blackjack, up to the end of the bets."""
    t.house, t.house_next, t.chooser = True, {"game": "blackjack", "max_bet": 20, "cap": 200}, t._ready()[0].id
    t._deal(now)
    r = t.round_now
    for s in list(r.players):
        if s in t.dealt and t.round_now is r and r.betting:
            t.command(t.dealt[s], {"type": "house_bet", "hand": r.id, "amount": bet}, now)
    return r


def end_hand(t):
    while t.hand:
        move(t, "fold" if t.hand.legal()["fold"] else "check")


def test_a_round_with_a_bank_is_no_hand_of_a_side_game():
    t = make(4, Clock(between_hands=6), side="squid", side_amount=10)
    host(t, "start")
    end_hand(t)
    before, kept, had = json.dumps(t.round), dict(t.aside), {p.seat: p.stack for p in t.people.values()}
    r = bank_round(t, bet=20)
    assert dict(r.start) == had, "what is set aside cannot be bet"
    while t.hand:
        t.command(t._actor().id, {"type": "house_act", "turn_id": t.turn_id, "action": "stand"}, NOW)
    assert json.dumps(t.round) == before and t.aside == kept and not t.view_for(t.host, NOW)["squid"]
    check(t)
    # and no round of a side game begins with one
    t = make(4, Clock(between_hands=6), side="squid", side_amount=10)
    t.status = "playing"
    bank_round(t)
    assert t.round is None and not t.aside
    check(t)


def test_who_leaves_in_a_round_with_a_bank_is_out_of_the_side_game_when_it_ends():
    t = table(3, side="squid", side_amount=10)
    end_hand(t)
    winner = next(pid for pid, n in t.round["people"].items() if n)
    a, b = [pid for pid in t.round["people"] if pid != winner]
    r = bank_round(t, bet=20)
    chips = worth(t)
    t.command(a, {"type": "leave"}, NOW)
    if t.hand:
        assert t.aside[a] == 60, "no chips move while cards are out"
        while t.hand:
            t.command(t._actor().id, {"type": "house_act", "turn_id": t.turn_id, "action": "stand"}, NOW)
    # one squid, and one without: the one who left pays all they had set aside, nobody else pays
    assert t.round is None and not t.aside and t.people[b].id == b and r.done
    line = next(g for g in t.gone if g["person"] == a)
    assert line["stack"] <= max(chips) and any(e["event"] == "side" and e["person"] == a and e["left"] for e in t.events)
    check(t)


@pytest.mark.parametrize("undo", [False, True])
def test_the_host_joins_the_line_of_somebody_who_has_chips_set_aside(undo):
    t = table(4, side="squid", side_amount=10)
    end_hand(t)
    gone = next(pid for pid, n in t.round["people"].items() if not n and pid != t.host)
    t.command(gone, {"type": "leave"}, NOW)
    assert t.aside[gone] == 90 and gone not in t.round["people"]
    check(t)
    new = add(t, "Back")
    host(t, "merge", line=gone, into=new.id)
    assert t.aside[new.id] == 90 and gone not in t.aside and t.round["people"][new.id] == 0
    check(t)
    if undo:
        host(t, "unmerge", line=gone)
        check(t)
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW)
    for _ in range(40):
        if not t.round:
            break
        if not t.hand:
            t._deal(NOW)
        end_hand(t)
        check(t)
    assert not t.round and not t.aside
    check(t)


def test_back_under_another_name_is_in_the_round_again():
    t = table(4, side="squid", side_amount=10)
    end_hand(t)
    p = next(t.people[pid] for pid, n in t.round["people"].items() if not n and pid != t.host)
    token = p.token
    t.command(p.id, {"type": "leave"}, NOW)
    t.request(token, parse(SeatRequest, {"name": "Other", "stack": 500}), None, NOW)
    host(t, "approve", request=next(iter(t.requests)))
    new = t.person(token)
    assert t.aside[new.id] == 90 and t.round["people"][new.id] == 0 and p.id not in t.aside
    check(t)
