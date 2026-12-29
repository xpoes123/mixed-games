"""Side games: stand-up and squid. Hands are made up at the table's own `_side_games` or dealt from a chosen deck."""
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
from conftest import enough
from test_bomb import settle, step
from test_split_games import live_boards
from test_engine import DRY, drawable, rig
from test_engine_playouts import paid_from_log
from test_table import NOW, add, all_in, all_pass, by_host, code, host, make, move, person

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
    assert lines == t._ledger() and sum(x["net"] for x in lines) == 0
    assert all(p.stack >= 0 for p in t.people.values())


def won(t, *pots):
    """As if the hand had ended with these pots: the seats that share each, or {seat: chips}. The hand itself moves no chips."""
    t.hand = None
    if not t.history:
        t.history = [{"pays": [], "squid": None, "shown": {}, "game": "plo", "players": []}]
    wins = [{"pot": i, "half": None, "seat": s, "amount": n} for i, seats in enumerate(pots) for s, n in (seats if isinstance(seats, dict) else dict.fromkeys(seats, 1)).items()]
    t.history[-1]["pays"], t.history[-1]["squid"] = [], None
    t._side_games(SimpleNamespace(wins=wins, game="plo", rules=GAMES["plo"]), NOW)
    t._round_check(NOW)
    return t.round and {t.people[pid].seat: n for pid, n in t.round["people"].items()}


def next_hand(t):
    if not t.hand:
        t._sides_start(NOW)
        t._new_round(t._ready(), NOW)
        here = t._ready()
        t._begin(NOW, here, "nlhe", t.button if t.button in [p.seat for p in here] else here[0].seat)


def aside(t):
    return {p.seat: t.aside[p.id] for p in t.people.values() if p.id in t.aside}


def older(t, cap=3):
    """The table as the version stores it that set chips aside from everybody and had a most for one player, with a round that has just begun."""
    t.void_hand(NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    n, r = len(t.round["people"]) - 1, state["round"]
    need = r["amount"] * n * (cap if r["kind"] == "squid" else 1)
    del state["said"], state["on"], state["squids"]
    state["side_cap"], state["aside"] = cap, dict.fromkeys(r["people"], need)
    state["round"] = {**{k: r[k] for k in ("kind", "amount", "people", "stake")}, "cap": cap if r["kind"] == "squid" else None, "need": need}
    events = [e for e in state["events"] if e["event"] != "round"]
    events.append({"event": "round", "at": 0, "kind": r["kind"], "amount": r["amount"], "cap": cap, "aside": need, "people": list(r["people"]),
                            "each": [{"person": p, "amount": need} for p in r["people"]]})
    state["events"] = [{**e, "seq": i} for i, e in enumerate(events, 1)]
    t = Table.load(state, hand, t.clock, NOW)
    t.restored(NOW, 0)
    return t


# --- hands of a chosen deck ---

def everybody_folds(t, but):
    while t.hand:
        move(t, "fold" if t._actor().seat != but else "call", NOW)


def ring(t):
    """Seats in the order of the holes."""
    return sorted(t.dealt, key=lambda s: (s <= t.button, s))


def test_the_7_2_bounty_is_gone(monkeypatch):
    """Tables that had it load and play on without it, also in the middle of a hand, an old page may still send it, and what was paid stays readable."""
    t = table(4, [DEUCE, *OTHERS], monkeypatch, board="7c 7d 2s Js 4c", side="squid", side_amount=10)
    state, hand = json.loads(json.dumps(t.dump()))
    assert "bounty" not in state  # an older version then takes it as off
    paid = {"kind": "bounty", "seat": 0, "person": t.host, "name": "P0", "each": 50, "missing": 0, "left": False, "moves": [{"from": 1, "to": 0, "amount": 50, "squids": None}]}
    state.update(bounty=50, new_settings={"bounty": 40, "side_amount": 20})
    t = Table.load(state, hand, t.clock, NOW)
    lucky = t.people[t.dealt[ring(t)[0]]]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", NOW)
    assert not t.history[-1]["pays"] and (t.side_amount, t.new_settings) == (10, {"side_amount": 20}) and lucky.stack == 1030  # the round is played to its end first
    host(t, "settings", bounty=50, hot_streak=5)
    assert t.hot_streak == 5 and "bounty" not in t.state_for(t.host, NOW)["table"] and all("bounty" not in e for e in t.events)
    host(t, "settings", bounty=50)
    t.history[-1]["pays"].append(paid)
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).view_for(t.host, NOW)["history"][-1]["pays"] == [paid]
    check(t)


# --- stand-up ---

def test_stand_up():
    t = table(4, side="stand", side_amount=20)
    assert t.round == {"kind": "stand", "amount": 20, "stake": 1, "need": 60, "total": None, "remain": None, "people": {person(t, i).id: 0 for i in range(4)}}
    v = t.state_for(t.host, NOW)
    assert v["round"]["people"] == [{"person": person(t, i).id, "won": 0, "aside": 0} for i in range(4)]
    assert stacks(t) == [1000] * 4  # nothing is set aside
    assert won(t, [0, 1, 2, 3]) == {0: 0, 1: 0, 2: 0, 3: 0}  # all won as much: somebody has to be the last one
    won(t, [0, 1], [0])  # half of the main pot, and the side pot with it
    assert won(t, [0, 1]) == {0: 2, 1: 1, 2: 0, 3: 0}  # two won as much: both sit down, or stay there
    assert won(t, [2, 3]) == won(t, [2, 3, 0]) == {0: 2, 1: 1, 2: 0, 3: 0}  # only these two stand
    assert won(t, [0]) == {0: 3, 1: 1, 2: 0, 3: 0} and stacks(t) == [1000] * 4
    assert won(t, [3]) is None
    assert stacks(t) == [1020, 1020, 940, 1020] and t.log[-1]["text"] == "P2 was the last one standing and pays 20 each"
    assert not t.aside
    check(t)
    next_hand(t)
    assert set(t.round["people"].values()) == {0}


def test_the_last_two_cannot_sit_down_together():
    t = table(3, side="stand", side_amount=20)
    won(t, [0])
    assert won(t, [1, 2]) == {0: 1, 1: 0, 2: 0} and stacks(t) == [1000] * 3 and not t.history[-1]["pays"]
    assert won(t, [2]) is None and stacks(t) == [1020, 960, 1020]
    check(t)


# --- squid ---

def test_squid():
    t = table(4, side="squid", side_amount=10, squids=3)
    assert stacks(t) == [1000] * 4 and (t.round["total"], t.round["remain"], t.round["need"]) == (3, 3, 30)
    assert won(t, [0, 1]) == {0: 0, 1: 0, 2: 0, 3: 0} and t.round["stake"] == 2  # shared: it stays in the middle
    assert t.history[-1]["squid"] == {"seat": None, "person": None, "stake": 1, "got": 0, "held": 0, "why": "tie"}
    assert t.log[-1]["text"] == "No majority, so the next hand is for 2 squids"
    assert won(t, [0, 1], [1]) == {0: 0, 1: 0, 2: 0, 3: 0} and t.round["stake"] == 3  # nor half and a side pot
    won(t, [0, 1])
    assert t.round["stake"] == 3  # there are no more
    t.round["stake"] = 2
    assert won(t, {1: 5}, {1: 1}) == {0: 0, 1: 2, 2: 0, 3: 0} and (t.round["stake"], t.round["remain"]) == (1, 1)  # one each hand, not one each pot
    assert t.history[-1]["squid"] == {"seat": 1, "person": person(t, 1).id, "stake": 2, "got": 2, "held": 2, "why": None}
    assert won(t, [0]) is None  # the last one is gone, and two have none
    assert stacks(t) == [1020, 1040, 970, 970] and [x["text"] for x in t.log[-2:]] == ["P2 has no squid and pays 10 for each squid", "P3 has no squid and pays 10 for each squid"]
    for pay in t.history[-1]["pays"]:
        assert [(m["to"], m["amount"], m["squids"]) for m in pay["moves"]] == [(0, 10, 1), (1, 20, 2)] and pay["missing"] == 0
    check(t)


@pytest.mark.parametrize("n", [3, 4, 6])
def test_auto_is_two_more_than_players_when_the_round_starts(n):
    t = table(n, side="squid", side_amount=10)
    assert (t.round["total"], t.round["remain"], t.round["need"]) == (n + 2, n + 2, 10 * (n + 2))
    assert t.state_for(t.host, NOW)["sides"]["asked"][0]["most"] == 80  # with every seat taken
    won(t, [0])
    if n < 6:
        add(t, "Late")
        assert won(t, [0]) and t.round["total"] == n + 2 and t.round["remain"] == n  # it keeps its number


@pytest.mark.parametrize("total", [1, 2, 3, 6, 24])
def test_the_total(total):
    t = table(4, side="squid", side_amount=10, squids=total)
    assert t.round["need"] == 10 * total
    for i in range(total - 1):
        assert won(t, [0])[0] == i + 1 and t.round["remain"] == total - 1 - i
    assert won(t, [0]) is None and stacks(t) == [1000 + 30 * total] + [1000 - 10 * total] * 3  # nobody else won one: the most there is to lose
    check(t)


def test_it_ends_early_with_one_left_without():
    t = table(3, side="squid", side_amount=10, squids=9)
    for s in (0, 0, 1):
        won(t, [s])
    assert t.round is None and stacks(t) == [1020, 1010, 970]
    check(t)


def test_everybody_has_one_when_the_last_is_gone():
    t = table(3, side="squid", side_amount=10, squids=3)
    t.round["people"] = {pid: 1 for pid in t.round["people"]}  # one was in the middle of a leaving
    t.round["remain"] = 1
    assert won(t, [0]) is None and stacks(t) == [1000] * 3 and t.log[-1]["text"] == "The squid round is over, nobody pays"
    next_hand(t)
    assert t.round["remain"] == 3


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


def WON(squid, stand):
    """Who won more than half of the main pot, and the seats that won the most chips. All three of three do not sit down."""
    return {"squid": ({}, 2) if squid is None else ({squid: 1}, 1), "stand": (dict.fromkeys(stand, 1) if len(stand) < 3 else {}, 1)}


SCOOP = lambda seat: WON(seat, [seat])
SHOVE = ["3 raise 1000", "1 call", "2 call"]


@pytest.mark.parametrize("holes, stacks, moves, want", [
    (["AsAh", "KsKh", "QsQh"], [1000] * 3, SHOVE, SCOOP(1)),
    (["AsKh", "AhKs", "QsTh"], [1000] * 3, SHOVE, WON(None, [1, 2])),  # a tie
    (["AsAh", "KsKh", "QsQh"], [400, 1000, 1000], ["3 raise 1000", "1 call", "2 call"], WON(1, [1, 2])),  # 1200 each: the side pot is another's
    (["AsAh", "KsKh", "QsQh"], [300, 1000, 1000], ["3 raise 1000", "1 call", "2 call"], WON(1, [2])),  # 900, and 1400 in the side pot
    (["AsAh", "KsKh", "QsQh"], [400, 700, 1000], ["3 raise 1000", "1 call", "2 call"], SCOOP(1)),  # 1200, 600 in the side pot, and 300 that nobody called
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
    return SimpleNamespace(game=game, rules=GAMES[game], seats=list(seats), wins=[{"pot": p[0] if p else 0, "half": h, "run": r, "seat": s, "amount": n} for h, r, s, n, *p in wins])


@pytest.mark.parametrize("game, wins, want, most", [
    ("drawmaha", [("omaha", 1, 0, 26), ("omaha", 2, 1, 25), ("draw", 1, 1, 25), ("draw", 2, 1, 25)], 1, [1]),  # three quarters
    ("drawmaha", [("omaha", None, 0, 51), ("draw", None, 1, 50)], None, [0, 1]),  # equal halves, and an odd chip
    ("drawmaha", [("omaha", 1, 0, 26), ("draw", 1, 1, 25), ("omaha", 2, 1, 25), ("draw", 2, 0, 25)], None, [0, 1]),
    ("drawmaha", [("omaha", None, 0, 40), ("draw", None, 0, 20), ("draw", None, 2, 20)], 0, [0]),  # one part and half of the other
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 1, 33), ("bacc", None, 2, 33)], None, [0, 1, 2]),
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 1, 17), ("draw", None, 0, 16), ("bacc", None, 2, 33)], None, [0]),  # exactly half, 50 of 100
    ("drawmabacc", [("omaha", None, 0, 18), ("omaha", None, 1, 17), ("draw", None, 0, 35), ("bacc", None, 2, 34)], None, [0]),  # and 53 of 104
    ("drawmabacc", [("omaha", None, 0, 34), ("draw", None, 0, 33), ("bacc", None, 2, 33)], 0, [0]),
    ("drawmajack", [("omaha", None, 0, 67), ("draw", None, 1, 33)], 0, [0]),  # all bust: that part is the first one's
    ("drawmajack", [("omaha", None, 0, 34), ("omaha", None, 1, 33), ("draw", None, 2, 33)], None, [0, 1, 2]),  # a third each
    ("drawmajack", [("omaha", 1, 0, 34), ("draw", 1, 1, 17), ("omaha", 2, 1, 17), ("draw", 2, 1, 17), ("blackjack", 2, 0, 16)], None, [0, 1]),  # bust on one board only
    ("nlhe", [(None, 1, 1, 51), (None, 2, 0, 50)], None, [0, 1]),
    ("nlhe", [(None, 1, 1, 26), (None, 1, 2, 25), (None, 2, 1, 50)], 1, [1]),
    ("nlhe", [(None, None, 1, 51), (None, None, 2, 50)], None, [1, 2]),
    ("nlhe", [(None, None, 1, 30), (None, None, 2, 900, 1)], 1, [2]),  # the side pot is bigger
    ("nlhe", [(None, None, 1, 15), (None, None, 2, 15), (None, None, 2, 900, 1)], None, [2]),
    ("drawmabacc", [("omaha", None, 0, 1), ("draw", None, 1, 1)], None, []),  # two chips, three parts
    ("drawmabacc", [("omaha", None, 0, 1), ("draw", None, 0, 1)], 0, [0]),
])
def test_more_than_half_of_the_main_pot_and_the_most_of_all(game, wins, want, most):
    h = pot(game, *wins)
    assert (mod.hand_winner(h), mod.most_chips(h)) == (want, most) and played(h) == WON(want, most)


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
        got = {s: (s in first) / len(first) + (s in second) / len(second) for s in first | second}
        most = [s for s in got if got[s] == max(got.values())]
        assert played(h) == WON(won[0] if won else None, most)
        seen.add(bool(won))
        if len(seen) == 2 and seed > 20:
            return
    assert False, seen


def test_the_squid_waits_through_a_restart():
    t = table(3, side="squid", side_amount=10, squids=7)
    end_hand(t)  # everybody folds
    [first] = [t.people[pid].seat for pid, n in t.round["people"].items() if n]
    a, b = [s for s in range(3) if s != first]
    for n in (2, 3, 4):
        won(t, [a, b])
        assert t.round["stake"] == n
    t = Table.load(*stored(t), t.clock, NOW)
    t.restored(NOW, 0)
    assert t.round["stake"] == 4 and won(t, [first])[first] == 5 and (t.round["stake"], t.round["remain"]) == (1, 2)
    assert won(t, [b]) is None and stacks(t)[a] == 1000 + mine(t, a) - 60
    check(t)


def mine(t, seat):
    """Chips won or lost in the hands that were really played."""
    pid = next(p.id for p in t.people.values() if p.seat == seat)
    return sum(p["end"] - p["start"] for e in t.events if e["event"] == "end" for p in e["players"] if p["person"] == pid)


@pytest.mark.parametrize("cap", [1, 2, 3, 5])
def test_a_round_with_a_cap_ends_as_it_began(cap):
    """Of the version before: everybody's most was set aside, and one player could hold so many."""
    t = older(table(3, side="squid", side_amount=10), cap)
    assert stacks(t) == [1000 - 20 * cap] * 3 and t.squids == 2 * cap and not t._must_say(person(t, 1))
    for _ in range(4):
        won(t, [0, 1])  # five at stake
    assert won(t, [0]) == {0: cap, 1: 0, 2: 0} and t.round["stake"] == 1  # the rest is gone
    assert won(t, [0]) == {0: cap, 1: 0, 2: 0} and t.round["stake"] == 1 and t.history[-1]["squid"]["why"] == "cap"
    assert won(t, [1]) is None and stacks(t) == [1000 + 10 * cap, 1010, 990 - 10 * cap] and not t.aside
    check(t)
    next_hand(t)
    assert t.round["total"] == 2 * cap and t.round["need"] == 20 * cap  # what one could lose before


# --- the money ---

def test_all_of_the_stack_can_be_bet_and_who_is_broke_still_pays(monkeypatch):
    t = table(3, ["AsAh", "KsKh", "QsQh"], monkeypatch, side="squid", side_amount=100, squids=4)
    while t.hand:
        legal = t.hand.legal()
        move(t, legal["raise"]["kind"], NOW, amount=legal["raise"]["max"]) if legal["raise"] else move(t, "call", NOW)
    rich, a, b = sorted(t.people.values(), key=lambda p: -p.stack)
    assert (rich.stack, a.stack, b.stack) == (3000, 0, 0) and t.round["people"] == {rich.id: 1, a.id: 0, b.id: 0}
    t.command(a.id, {"type": "rebuy", "amount": 500}, NOW)
    host(t, "rebuy_answer", person=a.id, ok=True) if a.id != t.host else None
    assert a.stack == 500 and a.id in t.round["people"]
    a.limit = b.limit = 1000  # they said yes to all of it, so their own limit does not stop it
    won(t, [a.seat])
    assert t.round is None and (rich.stack, a.stack, b.stack, b.bought_in) == (3100, 600, 0, 1200)
    [pay] = t.history[-1]["pays"]
    assert pay["missing"] == 0 and pay["bankroll"] == [{"seat": b.seat, "person": b.id, "name": b.name, "paid": 200, "amount": 200}]
    check(t)


@pytest.mark.parametrize("side", ["squid", "stand"])
@pytest.mark.parametrize("seed", range(20))
def test_random_rounds_add_up(side, seed):
    """People win, lose chips, go, come back, buy, change their limit, and the server restarts. Winners are always paid in full, and nobody pays more than was said."""
    rng = random.Random(seed)
    n, squids = rng.randint(3, 6), rng.choice([0, 0, 2, 4, 9])
    t = table(n, side=side, side_amount=rng.choice([7, 50, 333]), squids=squids, stack=rng.choice([20, 300, 1000]))
    new, seen, events = n, 0, []
    for _ in range(150):
        for p in t.people.values():  # none of these hands is played, so nobody is broke by one
            if not t.hand and not p.stack:
                host(t, "set_stack", person=p.id, stack=30)
        next_hand(t)
        people, r = [p for p in t.people.values() if p.token], t.round
        most, roll, p = r and r["need"], rng.random(), rng.choice(people)
        if roll < .1 and len(people) > 3:
            without, t.hand = r and r["people"].get(p.id) == 0, None
            t.command(p.id, {"type": "leave"}, NOW) if p.id == t.host or roll < .06 else host(t, "kick", person=p.id)
            assert not t.round or t.aside.get(p.id, 0) == (most if without else 0)
        elif roll < .2 and len(t.people) < 6:
            back = add(t, new, **({"line": rng.choice(t.gone)["person"]} if t.gone and rng.random() < .5 else {}))
            assert back
            new += 1
        elif roll < .3:
            t.hand = None
            p.limit = rng.choice([None, p.bought_in, p.bought_in + 100])
            host(t, "set_stack", NOW, person=p.id, stack=rng.choice([1, 40, 500]))
        elif roll < .35:
            t.hand = None
            t = Table.load(*stored(t), t.clock, NOW)
            t.restored(NOW, 0)
        else:
            seats = sorted(t.dealt) or [q.seat for q in people]
            seats = [x for x in seats if t.dealt.get(x) in t.people]
            if not seats:
                continue
            won(t, rng.sample(seats, min(len(seats), rng.choice([1, 1, 1, 2]))))
            for pay in t.history[-1]["pays"]:
                seen += 1
                paid = sum(m["amount"] for m in pay["moves"])
                assert pay["missing"] == 0 and paid <= most
                if not pay["left"]:
                    assert all(m["amount"] == pay["each"] * (m["squids"] or 1) for m in pay["moves"])
                else:
                    assert paid == most  # never cheaper than losing
        for q in t.people.values():
            assert q.stack >= 0
    lines, wrong = replay(t.events)
    assert not wrong and sum(x["net"] for x in lines) == 0
    check(t)
    enough(seen > 5, seen)


def test_a_void_hand_changes_nothing():
    t = table(4, side="squid", side_amount=10)
    before = json.dumps(t.round)
    move(t, "call")
    t.void_hand(NOW)
    assert json.dumps(t.round) == before and stacks(t) == [1000] * 4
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
        assert sum(paid.values()) == sum(w["amount"] for w in hand.wins)  # so what nobody called is nobody's win
        hole = {s: [c["card"] for c in next(p for p in hand.view(s)["players"] if p["seat"] == s)["cards"]] for s in ring}
        boards = live_boards(view)
        if len(folded) == 3:
            most = [want := next(s for s in ring if s not in folded)]
        else:
            main, every = Counter(), Counter()
            for (_, n, s), x in settle(game, ring, {s: x * 5040 for s, x in paid.items()}, folded, hole, boards).items():
                main[s] += x * (n == 0)
                every[s] += x
            want = next((s for s, x in main.items() if 2 * x > main.total()), None)
            most = sorted(s for s, x in every.items() if x == max(every.values()))
        assert (mod.hand_winner(hand), mod.most_chips(hand)) == (want, most), (seed, view["wins"])
        seen["most, not half"] += want is None and len(most) == 1
        seen["folded" if len(folded) == 3 else "nobody" if want is None else "won"] += 1
        seen["not all of it"] += want is not None and len({w["seat"] for w in hand.wins}) > 1
    enough(seen["won"], seen)
    parts = len(GAMES[game]["hands"])  # with one part and one board nobody wins only in a tie, and that is rare
    enough((seen["nobody"] or parts == 1) and (seen["not all of it"] or parts < 3), seen)


def test_the_page_is_told_who_won():
    t = table(4, side="stand", side_amount=20)
    assert t.state_for(t.host, NOW)["winner"] is None
    end_hand(t)
    v = t.state_for(t.host, NOW)
    assert v["winner"] == v["history"][-1]["winner"] == {"seat": (seat := t.history[-1]["wins"][0]["seat"]), "most": [seat]} and "winner" not in v["hand"]
    del t.history[-1]["winner"]  # as an older version stored it
    t = Table.load(*stored(t), t.clock, NOW)
    v = t.state_for(t.host, NOW)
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


def test_leaving_before_a_win_costs_the_most_there_is_to_lose():
    t = table(4, side="squid", side_amount=10, squids=9)
    won(t, [0])
    won(t, [0])
    gone = go(t, 3)
    v = t.state_for(t.host, NOW)
    assert v["round"]["left"] == [{"person": gone.id, "name": "P3", "aside": 90}] and v["ledger"][-1]["stack"] == 1000
    assert len(t.round["people"]) == 3 and stacks(t) == [1000] * 3
    check(t)
    assert won(t, [1]) is None
    # 90 from who left, two squids to one; and the usual from the one without
    assert stacks(t) == [1000 + 60 + 20, 1000 + 30 + 10, 1000 - 30]
    left, last = t.history[-1]["pays"]
    assert left["left"] and left["seat"] is None and sum(m["amount"] for m in left["moves"]) == 90 and not last["left"]
    assert t.state_for(t.host, NOW)["ledger"][-1]["net"] == -90
    check(t)


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_leaving_as_one_of_the_last_two_ends_it_and_only_they_pay(how):
    t = table(4, side="stand", side_amount=20)
    won(t, [0])
    won(t, [1])
    go(t, 3, how)
    assert t.round is None and stacks(t) == [1020] * 3 and not t.aside
    assert t.log[-1]["text"] == "P3 left the stand-up round without a win: their 60 go to the others"
    check(t)


def test_leaving_after_a_win_costs_nothing():
    t = table(4, side="squid", side_amount=10)
    won(t, [3])
    go(t, 3)
    assert len(t.round["people"]) == 3 and not t.aside
    won(t, [0])
    assert won(t, [1]) is None and stacks(t) == [1010, 1010, 980] and t.state_for(t.host, NOW)["ledger"][-1]["net"] == 0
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
    assert t.round is None and sum(stacks(t)) == 3000 + 60 + sum(e["end"] - e["start"] < 0 and e["start"] - e["end"] for x in t.events if x["event"] == "end" for e in x["players"] if e["person"] == p.id)
    check(t)


def test_nobody_left_to_play_with_gives_everything_back():
    t = table(3, side="squid", side_amount=10, squids=2)
    won(t, [0])
    go(t, 1)
    assert t.round is None  # one left without: who went pays, nobody else
    assert stacks(t) == [1020, 1000]
    t = table(3, side="squid", side_amount=10)
    t.void_hand(NOW)
    go(t, 1)
    assert len(t.round["people"]) == 2
    go(t, 2)
    assert t.round is None and not t.aside and stacks(t) == [1000] and all(x["net"] == 0 for x in t.state_for(t.host, NOW)["ledger"])
    check(t)


def test_coming_back_before_the_end_takes_the_place_again():
    t = table(4, side="stand", side_amount=20)
    t.void_hand(NOW)
    go(t, 3)
    back = add(t, 3)
    assert t.round["people"][back.id] == 0 and t.aside[back.id] == 60 and not t.state_for(t.host, NOW)["round"]["left"]
    assert all(x["net"] == 0 for x in t.state_for(t.host, NOW)["ledger"])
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
    assert code(t.command, p, {"type": "settings", "side_amount": 5}, NOW) == "forbidden"
    assert code(host, t, "settings", side="squid") == "invalid"
    assert code(host, t, "settings", side="both", side_amount=5) == "invalid"
    assert code(host, t, "settings", side_amount=-1) == "invalid"
    host(t, "settings", side="squid", side_amount=10)
    assert t.side == "off"  # from the next hand
    everybody_folds(t, but=-1)
    t.tick(t.next_at)
    assert t.round["kind"] == "squid" and {k: t.view_for(p, NOW)["table"][k] for k in ("side", "side_amount")} == {"side": "squid", "side_amount": 10}
    host(t, "settings", side_amount=10, side="squid", squids=0, side_cap=3)  # as an older page may still send
    everybody_folds(t, but=-1)
    assert t.round["amount"] == 10 and not t.new_settings  # nothing new for it
    assert code(host, t, "settings", squids=25) == code(host, t, "settings", side_amount=mod.MAX_CHIPS) == "invalid"
    check(t)


# --- the host changes or ends the game while a round runs: it is paid out first ---

def waiting(t):
    return t.state_for(t.host, NOW)["next_settings"]


@pytest.mark.parametrize("hand", [True, False])
@pytest.mark.parametrize("side, change", [("stand", {"side": "off"}), ("stand", {"side_amount": 5}), ("stand", {"side": "squid"}),
                                          ("squid", {"side": "off"}), ("squid", {"side_amount": 5}), ("squid", {"squids": 1}), ("squid", {"side": "stand"})])
def test_a_change_waits_until_the_round_is_paid(side, change, hand):
    t = table(3, side=side, side_amount=20, squids=3)
    was = {k: getattr(t, k) for k in mod.ROUND_KEYS}
    if not hand:
        t.void_hand(NOW)
    host(t, "settings", **change, straddle=True)
    assert t.news["round"] and t.state_for(person(t, 1).id, NOW)["news"]["round"]
    if hand:
        t.void_hand(NOW)
    assert t.straddle and waiting(t) == change and t.round and {k: getattr(t, k) for k in was} == was  # the rest does not wait
    assert "next_settings" not in t.state_for(person(t, 1).id, NOW)
    won(t, [0])
    t = Table.load(*stored(t), t.clock, NOW)  # an update of the server in between
    t._schedule(NOW)
    assert waiting(t) == change and t.on and t.round["amount"] == 20
    won(t, [1])
    assert t.round is None and stacks(t) == [1020, 1020, 960]
    t._between(NOW)
    t._schedule(NOW)
    assert not waiting(t) and {k: getattr(t, k) for k in change} == change and not t.on
    next_hand(t)
    assert (t.round is None) if t.side == "off" else (t.round["kind"], t.round["amount"]) == (t.side, t.side_amount)
    check(t)


def test_the_host_can_change_it_back_and_nobody_is_asked_again():
    t = table(4, side="stand", side_amount=20)
    host(t, "settings", side="off")
    host(t, "settings", side="stand")
    t.void_hand(NOW)
    assert not waiting(t) and t.on == {"side": "stand:20:0"}
    host(t, "settings", side="off")  # and between two hands
    assert waiting(t) == {"side": "off"}
    host(t, "settings", side="stand")
    assert not waiting(t) and t.on == {"side": "stand:20:0"} and not t._my_sides(person(t, 1))[0]["ask"]
    for i in (0, 1, 2):
        won(t, [i])
    assert stacks(t) == [1020, 1020, 1020, 940]
    next_hand(t)
    assert t.round
    check(t)


def test_leaving_still_pays_and_what_waited_starts_when_that_ends_the_round():
    t = table(3, side="stand", side_amount=20)
    t.void_hand(NOW)
    host(t, "settings", side="off")
    won(t, [0])
    go(t, 2, "kick")
    assert t.round is None and stacks(t) == [1020, 1020] and (t.side, t.new_settings, t.on) == ("off", {}, {})
    check(t)


def test_a_change_that_waits_asks_only_about_the_new_game():
    """Who comes in the middle gets cards without a yes to a game that no new round is played of, and the old round does not stop for a no to the new one."""
    t = table(3, side="stand", side_amount=20)
    t.void_hand(NOW)
    by_host(t, "settings", side_amount=50)
    asked = t.state_for(t.host, NOW)["sides"]
    assert [(x["terms"], x.get("later")) for x in asked["asked"]] == [("stand:50:0", True)] and asked["on"] == ["stand"] and not asked["wait"]
    t.command(person(t, 1).id, {"type": "side_answer", "terms": "stand:50:0", "ok": False}, NOW)
    t.request(mod.digest("9"), parse(SeatRequest, {"name": "P9", "stack": 1000}), None, NOW)
    by_host(t, "approve", request=list(t.requests)[-1])
    assert len(t._ready()) == 4 and t.round and t.on == {"side": "stand:20:0"}
    won(t, [0])
    won(t, [1])
    t._between(NOW)
    t._schedule(NOW)
    assert stacks(t) == [1020, 1020, 960, 1000] and t.side_amount == 50 and "later" not in t.state_for(t.host, NOW)["sides"]["asked"][0]
    next_hand(t)
    assert not t.round and not t.on
    check(t)


def test_visitors_learn_nothing_and_old_tables_load():
    t = table(3, side="squid", side_amount=10)
    assert set(t.status_for("x", NOW)) == {"status", "title", "host", "watch", "sides"}  # taking a seat is a yes, so they are told of it
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, t.clock, NOW).round == t.round
    for k in ("side", "side_amount", "squids", "said", "on", "round", "aside"):
        del state[k]
    for h in state["history"]:
        del h["pays"], h["squid"]
    old = Table.load(state, hand, t.clock, NOW)
    assert (old.side, old.round) == ("off", None) and old.view_for(old.host, NOW)["pays"] == []


def stored(t):
    return json.loads(json.dumps(t.dump()))


def test_a_restart_in_the_middle_of_a_round():
    t = table(4, side="squid", side_amount=10, squids=9)
    t = Table.load(*stored(t), t.clock, NOW)  # in a hand
    t.restored(NOW, 0)
    assert t.on == {"side": "squid:10:9"} and stacks(t) == [1000] * 4
    won(t, [0])
    go(t, 3)
    events, t = t.events, Table.load(*stored(t), t.clock, NOW)  # and between two
    t.restored(NOW, 0)
    assert t.events[:len(events)] == events and stacks(t) == [1000] * 3 and sum(t.aside.values()) == 90
    assert won(t, [1]) is None and stacks(t) == [1055, 1055, 980]
    check(t)


def test_leaving_an_older_round_costs_what_was_set_aside():
    t = older(table(4, side="stand", side_amount=20))
    won(t, [0])
    go(t, 3)
    assert t.aside[t.gone[-1]["person"]] == 60 and stacks(t) == [1000, 940, 940]
    assert won(t, [1]) is None and stacks(t) == [1050, 1050, 960]
    check(t)


def old_round(t):
    """The table as a version from before chips were set aside stores it."""
    state, hand = stored(t)
    del state["aside"], state["squids"], state["said"], state["on"]
    state["round"] = {k: state["round"][k] for k in ("kind", "amount", "people")}
    return state, hand


def test_a_round_of_an_older_version_ends_as_it_began():
    t = table(4, side="squid", side_amount=10)
    t.void_hand(NOW)
    t = Table.load(*old_round(t), t.clock, NOW)
    t._record(NOW, "restored", number=None)  # as that version wrote it
    assert stacks(t) == [1000] * 4 and t.squids == 9
    host(t, "settings", side="squid", side_amount=10)
    assert t.round
    for _ in range(4):
        won(t, [0])
    assert t.round["people"][person(t, 0).id] == 4  # without a cap, and nothing is set aside
    person(t, 3).set_chips(30)
    won(t, [1])
    assert won(t, [2]) is None and stacks(t) == [1040, 1010, 1010, 0] and t.history[-1]["pays"][0]["missing"] == 0 and person(t, 3).bought_in == 60


def test_leaving_a_round_of_an_older_version_costs_nothing():
    t = table(3, side="stand", side_amount=20)
    t.void_hand(NOW)
    t = Table.load(*old_round(t), t.clock, NOW)
    won(t, [0])
    go(t, 2)
    assert t.round is None and stacks(t) == [1000, 1000]


def test_going_back_a_version_gives_the_chips_back():
    t = table(4, side="squid", side_amount=10, squids=9)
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
    assert t.round["amount"] == 25 and t.log[-1]["amounts"] == [125]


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
    t = make(5, Clock(between_hands=6), games=["nlhe", "plo", "sohe", "pineapple", "tictacbacc", "drawmaha49", "pass49"], rotate_every=2, double=seed % 3 == 1, bounty_card=30, run_twice="ask", side=["stand", "squid"][seed % 2], side_amount=15, squids=[0, 3, 7, 12][seed % 4])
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
            if legal["draw"]:
                move(t, "draw", now, cards=rng.sample(drawable(legal), rng.randint(0, 5)))
            elif r and rng.random() < .15:
                move(t, r["kind"], now, amount=r["max"])
            else:
                move(t, "check" if legal["check"] else rng.choice(["fold", "fold", "call"]), now)
        for p in list(t.people.values()):
            if not t.hand and t.view_for(p.id, now)["you"]["bounty_card"]:
                t.command(p.id, {"type": "show", "cards": list(range(len(next(s for s in t.own[p.id]["players"] if s["seat"] == p.seat)["cards"])))}, now)
            if not t.hand and not p.stack:
                host(t, "set_stack", now, person=p.id, stack=700)
        now += 3
        t.tick(now)
        assert sum(x["net"] for x in t.state_for(t.host, now)["ledger"]) == 0 and all(p.stack >= 0 for p in t.people.values())
    events += t.events
    lines, wrong = replay(events)
    assert not wrong and lines == t._ledger()
    enough(sum(e["event"] == "side" and e["kind"] != "card" for e in events) >= 2, "side games paid")
    if t.side == "squid":  # some hands were nobody's, and the squid came to somebody later
        enough((why := {e["why"] for e in events if e["event"] == "squid"}) >= {"tie", None}, why)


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
    assert json.dumps(t.round) == before and t.aside == kept and not t.state_for(t.host, NOW)["squid"]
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
    chips = stacks(t)
    t.command(a, {"type": "leave"}, NOW)
    if t.hand:
        assert not t.aside, "no chips move while cards are out"
        while t.hand:
            t.command(t._actor().id, {"type": "house_act", "turn_id": t.turn_id, "action": "stand"}, NOW)
    # one squid, and one without: the one who left pays, nobody else pays
    assert t.round is None and not t.aside and t.people[b].id == b and r.done
    line = next(g for g in t.gone if g["person"] == a)
    assert line["stack"] <= max(chips) + 20 and any(e["event"] == "side" and e["person"] == a and e["left"] for e in t.events)
    check(t)


@pytest.mark.parametrize("undo", [False, True])
def test_the_host_joins_the_line_of_somebody_who_has_chips_set_aside(undo):
    t = table(4, side="squid", side_amount=10, squids=3)
    end_hand(t)
    gone = next(pid for pid, n in t.round["people"].items() if not n and pid != t.host)
    t.command(gone, {"type": "leave"}, NOW)
    assert t.aside[gone] == 30 and gone not in t.round["people"]
    check(t)
    new = add(t, "Back")
    host(t, "merge", line=gone, into=new.id)
    assert t.aside[new.id] == 30 and gone not in t.aside and t.round["people"][new.id] == 0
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
    t = table(4, side="squid", side_amount=10, squids=3)
    end_hand(t)
    p = next(t.people[pid] for pid, n in t.round["people"].items() if not n and pid != t.host)
    token = p.token
    t.command(p.id, {"type": "leave"}, NOW)
    t.request(token, parse(SeatRequest, {"name": "Other", "stack": 500}), None, NOW)
    host(t, "approve", request=next(iter(t.requests)))
    new = t.person(token)
    assert t.aside[new.id] == 30 and t.round["people"][new.id] == 0 and p.id not in t.aside
    check(t)
