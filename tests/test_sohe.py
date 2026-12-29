"""Simultaneous Omaha Hold'em: six cards, split before the flop in two for Hold'em and four for Omaha. How is nobody's business until the showdown."""
import json
import random
from collections import Counter

import pytest

from poker.engine import CARDS, Hand, IllegalAction
from poker.games import SPLITS, Stakes
from poker.hands import usual
from poker.table import Table
from conftest import enough
from test_bomb import settle
from test_engine import OFF, choose_cards
from test_engine_playouts import check_hidden_cards_change_nothing, check_views, choose
from test_pineapple import Bare, own
from test_run_twice import faces, rig
from test_split_games import paid_from_log
from test_table import NOW, host, make, move, person, to_the_choice

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def to_the_split(h):
    while h.view(None)["street"] != "split":
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    return h


def two(x):
    return [x[i:i + 2] for i in range(0, len(x), 2)]


def test_the_streets_one_by_one():
    h = Hand.new("h", "sohe", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    seen = []
    while not h.done:
        v = h.view(None)
        seen.append((v["street"], len(v["board"]), h.to_act, [p.get("split", False) for p in v["players"]]))
        if v["street"] == "split":  # everybody at the same time, in any order
            assert h.legal() == OFF and h.to_pass == [1, 2, 3]
            before = {seat: own(h, seat) for seat in (1, 2, 3)}
            for n, seat in enumerate((2, 3, 1)):
                assert h.legal(seat) == OFF | {"pick": {"do": "split", "count": 2}} and not any(p.get("split") for p in h.view(None)["players"])
                assert sum(p["ready"] for p in h.view(None)["players"]) == n
                h.act(seat, "split", cards=[4, 1])
            for seat, had in before.items():
                after = own(h, seat)
                assert set(after[:2]) == {had[4], had[1]} and set(after[2:]) == {had[i] for i in (0, 2, 3, 5)}
        else:
            assert "pick" not in h.legal()
            h.act(h.to_act, "check" if h.legal()["check"] else "call")
    no, yes = [False] * 3, [True] * 3
    assert seen == [("preflop", 0, 3, no), ("preflop", 0, 1, no), ("preflop", 0, 2, no),
                    ("split", 0, None, no),
                    *((street, n, s, yes) for street, n in (("flop", 3), ("turn", 4), ("river", 5)) for s in (1, 2, 3))]
    assert [e for e in h.log if e["type"] == "split"] == [{"type": "split", "seat": seat} for seat in (1, 2, 3)]


def test_only_the_split_counts():
    """Seat 1 has both nuts in six cards, but puts the aces on the wrong side. One of its Hold'em cards never helps Omaha."""
    def play(ways):
        h = to_the_split(rig(["AhAdKhQh2c3d", "8s8c9s9cTsTc"], "2h7h9h" + "Jh" + "4c", [100, 100], "sohe"))
        for seat, cards in ways:
            h.act(seat, "split", cards=cards)
        while not h.done:
            h.act(h.to_act, "check" if h.legal()["check"] else "call")
        return h.view(None)
    good, bad = play([(1, [0, 4]), (2, [2, 3])]), play([(1, [1, 5]), (2, [2, 3])])
    assert [(w["half"], w["seat"], w["hand"]) for w in good["wins"]] == [("omaha", 1, "Flush"), ("holdem", 1, "Flush")]
    assert [(w["half"], w["seat"], w["hand"]) for w in bad["wins"]] == [("omaha", 1, "Flush"), ("holdem", 2, "Three of a kind")]
    seat2 = next(p for p in bad["players"] if p["seat"] == 2)
    assert set(two(faces(seat2["cards"]))[:2]) == {"9s", "9c"}, "in a showdown the two for Hold'em come first"


def test_what_is_refused():
    h = to_the_split(Hand.new("h", "sohe", [(1, 1000), (2, 1000)], 2, Stakes()))
    before = h.dump()
    for action, more, why in (("check", {}, "not_allowed"), ("fold", {}, "not_allowed"), ("discard", {"cards": [0]}, "not_allowed"), ("split", {}, "bad_cards"),
                              ("split", {"cards": [0]}, "bad_cards"), ("split", {"cards": [0, 1, 2]}, "bad_cards"), ("split", {"cards": [0, 0]}, "bad_cards"), ("split", {"cards": [0, 6]}, "bad_cards"),
                              ("split", {"cards": [0, 1], "flag": True}, "bad_cards"), ("split", {"cards": [0, 1], "amount": 5}, "bad_amount")):
        with pytest.raises(IllegalAction) as e:
            h.act(1, action, **more)
        assert e.value.code == why and h.dump() == before


@pytest.mark.parametrize("hole, want", [("2c2dAhKhQs9c", ["2c", "2d"]), ("2c2dKhKsQs9c", ["Kh", "Ks"]), ("AcKd4s9h8h2d", ["Ac", "Kd"]), ("3s9sTc5dQhJh", ["Qh", "Jh"]), ("5c5d5h5sAh2h", ["5c", "5d"])])
def test_out_of_time_keeps_the_best_pair_for_holdem(hole, want):
    got = [two(hole)[i] for i in usual("split", two(hole), [])]
    assert len(got) == 2 and [c[0] for c in got] == [c[0] for c in want]


def playout(seed, tally, game="sohe"):
    rng = random.Random(seed)
    seats = rng.sample(range(10), rng.randint(2, 6))
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
    start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
    d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=rng.random() < .6).dump()
    d["decks"][0]["order"] = list(range(52))
    hand, ring = Hand.load(d), sorted(seats, key=lambda s: (s <= button, s))
    hole, folded, did = {s: own(hand, s) for s in ring}, set(), []
    while not hand.done:
        view, seat = hand.view(None), hand.to_act
        assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
        board = list(dict.fromkeys(c["card"] for b in view.get("boards", [view["board"]]) for c in b))
        check_views(hand, hand.dump(), hole, board)
        if rng.random() < .1:
            check_hidden_cards_change_nothing(hand, rng.choice([None, *seats]), hole, board, folded, rng)
        if hand.waiting:
            assert set(ring) - folded <= set(did), "open before everybody has split"
            hand.choose_runs(rng.choice([1, 2])) if hand.waiting == "runs" else hand.deal_next()
            continue
        assert not any(p["shown"] for p in view["players"])
        if hand.to_pass:
            while hand.to_pass:
                assert all(own(hand, s) == hole[s] for s in ring)
                check_views(Bare(hand), hand.dump(), hole, board)
                choose_cards(hand, rng)
            for s in [s for s in ring if s not in folded]:
                assert sorted(own(hand, s)) == sorted(hole[s])
                hole[s] = own(hand, s)
                did.append(s)
        else:
            action, amount = choose(hand.legal(), rng, rng.choice([.1, .3]), rng.choice([0, 1, 3]))
            hand.act(seat, action, amount)
            folded |= {seat} if action == "fold" else set()
        if rng.random() < .1:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
            assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
    view, live = hand.view(None), [s for s in ring if s not in folded]
    assert [e["seat"] for e in view["log"] if e["type"] == "split"] == did
    paid = paid_from_log(view["log"], ring)
    paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
    runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: [c["card"] for c in view["board"]]}
    got = settle(game, ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
    result = Counter()
    for w in view["wins"]:
        result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
    assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
    tally.update({"twice": "boards" in view, "side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "showdown": len(live) > 1,
                  "one each": len(live) == 2 and len(view["wins"]) == (2 if game == "sohe" else 3) and len({w["seat"] for w in view["wins"]}) == 2, "gave up after it": bool(folded & set(did))})


def test_playouts():
    tally = Counter()
    for seed in range(400):
        playout(seed, tally)
    enough(all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "one each", "gave up after it")), tally)


def test_a_flip_needs_no_split():
    h = Hand.new("h", "sohe", [(1, 100), (2, 100)], 1, Stakes(), flip=50)
    v = h.view(None)
    assert h.done and all(len(p["cards"]) == 6 and p["shown"] and p["split"] for p in v["players"]) and "split" not in {e["type"] for e in v["log"]}


def test_the_clock_splits_and_who_left_too():
    t = make(3, games=["sohe"], act_seconds=30, bank_seconds=0)
    host(t, "start")
    to_the_choice(t)
    late, gone, away = (person(t, i) for i in range(3))
    had, now = {p.seat: own(t.hand, p.seat) for p in (late, gone, away)}, NOW + 30
    t.command(gone.id, {"type": "leave"}, NOW + 5)
    assert sorted(t.passing) == sorted([late.id, away.id]) and set(t.passing.values()) == {now}  # one time for all
    t.tick(now)
    assert t.hand.view(None)["street"] == "flop" and t.passing is None and late.timed_out and away.timed_out
    assert all(set(own(t.hand, seat)[:2]) == {cards[i] for i in usual("split", cards, [])} for seat, cards in had.items())
    assert sorted(e["by"] for e in t.events if e["event"] == "act" and e["action"] == "split") == ["clock", "clock", "left"]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", now)


@pytest.mark.parametrize("game", ["pineapple", "sohe"])
def test_a_hand_an_older_version_stored_in_the_middle(game):
    """There it went in turn: the first had chosen, the second was on the clock, and nothing said who is waited for."""
    t = make(3, games=[game], act_seconds=30, bank_seconds=0)
    host(t, "start")
    to_the_choice(t)
    first = min(t.passing, key=lambda pid: t.hand.seats.index(t.people[pid].seat))
    pick = t.hand.legal(t.people[first].seat)["pick"]
    move(t, pick["do"], NOW, t.people[first], cards=list(range(pick["count"])))
    state, hand = json.loads(json.dumps(t.dump()))
    t = Table.load(state | {"passing": None, "deadline": NOW + 12}, hand, t.clock, NOW + 100)
    assert first not in t.passing and set(t.passing.values()) == {NOW + 130} and t.deadline is None
    t.tick(t.next_event(NOW + 100))
    assert not t.hand.to_pass and [e["by"] for e in t.events if e.get("action") == pick["do"]][-2:] == ["clock", "clock"]
    assert [e["seat"] for e in t.hand.log if e["type"] == pick["do"]] == t.hand.seats


@pytest.mark.parametrize("game", ["sohe", "sobacc", "sojack"])
def test_how_somebody_split_reaches_nobody(game):
    """The same hand played with another split gives everybody else the same bytes: states, log, history, game log, rabbit hunt, after folds and a restart."""
    def play(ways):
        t = make(3, games=[game])
        host(t, "start")
        d = t.hand.dump()  # the same cards every time
        d["decks"][0] |= {"cards": CARDS, "order": list(range(52)), "salts": [f"{i:032x}" for i in range(52)]}
        t.hand = Hand.load(d | {"id": "h"})
        to_the_choice(t)
        told = {i: [] for i in range(3)}

        def look(t):
            for i in range(3):
                told[i].append(t.view_for(person(t, i).id, NOW))
            told.setdefault("events", []).append(json.loads(json.dumps(t.events)))
        for n in range(3):
            p = person(t, (n + 1) % 3)
            move(t, "split", who=p, cards=ways[p.seat][:SPLITS[game].cut])
            look(t)
            state, hand = json.loads(json.dumps(t.dump()))
            t = Table.load(state, hand, t.clock, NOW)
            for q in t.people.values():
                t.set_online(q.id, True, NOW)
            look(t)
        move(t, "bet", amount=10)
        move(t, "fold")
        look(t)
        move(t, "fold")
        assert t.hand is None
        t.command(person(t, 1).id, {"type": "rabbit", "hand": t.history[-1]["hand"]}, NOW)
        look(t)
        return t, told

    def scrub(x):  # what differs between any two tables: random names of things
        if isinstance(x, dict):
            return {k: scrub(v) for k, v in x.items() if not isinstance(v, str) or k not in ("turn_id", "boot", "person", "id", "by", "host", "request", "hand")}
        return [scrub(v) for v in x] if isinstance(x, list) else x
    t0, a = play({s: [0, 1, 2] for s in range(10)})
    order = {i: person(t0, i).seat for i in range(3)}
    for i, seat in order.items():
        ways = {s: [0, 1, 2] if s == seat else [2, 5, 4] for s in range(10)}
        t1, b = play(ways)
        assert {j: person(t1, j).seat for j in range(3)} == order
        assert scrub(a[i]) == scrub(b[i]), "a state told how somebody else split"
        assert scrub(a["events"]) == scrub(b["events"])
        other = next(j for j in order if j != i)
        assert scrub(a[other]) != scrub(b[other])  # the check can fail: its own split does show
