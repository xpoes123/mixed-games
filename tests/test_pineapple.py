"""Crazy Pineapple: three cards, one thrown away for good after the flop betting. What is thrown away is as private as a folded hand."""
import json
import random
from collections import Counter

import pytest

from poker.engine import Hand, IllegalAction
from poker.games import Stakes
from poker.hands import usual
from poker.table import Clock, Table
from test_bomb import settle
from test_engine import OFF, choose_cards
from test_engine_playouts import check_hidden_cards_change_nothing, check_views, choose
from test_privacy_draws import check_rest
from test_privacy_hands import Referee, neutral, play_hand
from test_run_twice import faces, rig
from test_server_helpers import Player, site, table, wait_for
from test_split_games import paid_from_log
from test_table import NOW, code, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def own(hand, seat):
    return [c["card"] for p in hand.view(seat)["players"] if p["seat"] == seat for c in p["cards"]]


def to_the_discard(h):
    while h.view(None)["street"] != "discard":
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    return h


def test_the_streets_one_by_one():
    h = Hand.new("h", "pineapple", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    seen = []
    while not h.done:
        v = h.view(None)
        seen.append((v["street"], len(v["board"]), h.to_act, [len(p["cards"]) for p in v["players"]]))
        if v["street"] == "discard":
            assert h.legal() == OFF | {"pick": {"do": "discard", "count": 1}}
            h.act(h.to_act, "discard", cards=[0])
        else:
            assert "pick" not in h.legal() and h.legal()["raise"]["max"] == h.stacks()[h.to_act] + next(p["bet"] for p in v["players"] if p["seat"] == h.to_act)
            h.act(h.to_act, "check" if h.legal()["check"] else "call")
    three, two = [3] * 3, [2] * 3
    assert seen == [("preflop", 0, 3, three), ("preflop", 0, 1, three), ("preflop", 0, 2, three), *(("flop", 3, s, three) for s in (1, 2, 3)),
                    ("discard", 3, 1, three), ("discard", 3, 2, [2, 3, 3]), ("discard", 3, 3, [2, 2, 3]),
                    *((street, n, s, two) for street, n in (("turn", 4), ("river", 5)) for s in (1, 2, 3))]
    assert h.legal() == OFF and all(not p["drew"] for p in h.view(None)["players"])


def test_what_is_kept_counts_and_nothing_else():
    """Three aces, one of them thrown away: the flush that needed it is gone, and no hand uses three of a player's cards."""
    h = to_the_discard(rig(["AhAdKh", "QsQd2c"], "3h7h9h" + "Jh" + "4c", [100, 100], "pineapple"))
    h.act(1, "discard", cards=[0])  # keeps the ace of diamonds and the king of hearts
    h.act(2, "discard", cards=[2])
    while not h.done:
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    v = h.view(None)
    assert [(w["seat"], w["half"], w["hand"]) for w in v["wins"]] == [(1, None, "Flush")]
    assert faces(v["players"][0]["cards"]) == "KhAd" and v["players"][1]["mucked"] and not v["players"][1]["cards"]  # sorted, so not even the place of the lost card shows


def test_what_is_refused():
    h = to_the_discard(Hand.new("h", "pineapple", [(1, 1000), (2, 1000)], 2, Stakes()))
    before = h.dump()
    for action, more, why in (("check", {}, "not_allowed"), ("fold", {}, "not_allowed"), ("draw", {"cards": [0]}, "not_allowed"), ("split", {"cards": [0, 1]}, "not_allowed"),
                              ("discard", {}, "bad_cards"), ("discard", {"cards": []}, "bad_cards"), ("discard", {"cards": [0, 1]}, "bad_cards"), ("discard", {"cards": [3]}, "bad_cards"),
                              ("discard", {"cards": [True]}, "bad_cards"), ("discard", {"cards": [0], "flag": True}, "bad_cards"), ("discard", {"cards": [0], "amount": 5}, "bad_amount")):
        with pytest.raises(IllegalAction) as e:
            h.act(h.to_act, action, **more)
        assert e.value.code == why and h.dump() == before
    with pytest.raises(IllegalAction, match="not_your_turn"):
        h.act(2 if h.to_act == 1 else 1, "discard", cards=[0])
    other = Hand.new("h", "nlhe", [(1, 1000), (2, 1000)], 2, Stakes())
    with pytest.raises(IllegalAction, match="not_allowed"):
        other.act(other.to_act, "discard", cards=[0])


@pytest.mark.parametrize("hole, flop, gone", [("AhAdKh", "3h7h9h", 1), ("2c2d3h", "2h8s9s", 2), ("AcKd4s", "7h8h2d", 2), ("Ts9s2c", "8s7s6s", 2), ("AcQd4s", "4h8h2d", 1), ("5c5d5h", "KhQs2d", 0)])
def test_out_of_time_keeps_the_best_two(hole, flop, gone):
    def two(x):
        return [x[i:i + 2] for i in range(0, len(x), 2)]
    [i] = usual("discard", two(hole), two(flop))
    assert i == gone or two(hole)[i][0] == two(hole)[gone][0]


def playout(seed, tally):
    rng = random.Random(seed)
    seats = rng.sample(range(10), rng.randint(2, 6))
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
    start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
    d = Hand.new("h", "pineapple", list(start.items()), button, Stakes(), ask_runs=rng.random() < .6).dump()
    d["decks"][0]["order"] = list(range(52))
    hand, ring = Hand.load(d), sorted(seats, key=lambda s: (s <= button, s))
    hole, folded, threw = {s: own(hand, s) for s in ring}, set(), []
    while not hand.done:
        view, seat = hand.view(None), hand.to_act
        assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
        board = list(dict.fromkeys(c["card"] for b in view.get("boards", [view["board"]]) for c in b))
        check_views(hand, hand.dump(), hole, board)
        if rng.random() < .1:
            check_hidden_cards_change_nothing(hand, rng.choice([None, *seats]), hole, board, folded, rng)
        if hand.waiting:
            assert not any(len(hole[s]) == 3 for s in ring if s not in folded), "open before everybody has thrown one away"
            hand.choose_runs(rng.choice([1, 2])) if hand.waiting == "runs" else hand.deal_next()
            continue
        assert not any(p["shown"] for p in view["players"])
        if choose_cards(hand, rng):
            left = own(hand, seat)
            assert len(left) == 2 and left == [c for c in hole[seat] if c in left]
            hole[seat] = left
            threw.append(seat)
        else:
            action, amount = choose(hand.legal(), rng, rng.choice([.1, .3]), rng.choice([0, 1, 3]))
            hand.act(seat, action, amount)
            folded |= {seat} if action == "fold" else set()
        if rng.random() < .1:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
            assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
    view, live = hand.view(None), [s for s in ring if s not in folded]
    assert threw == [s for s in ring if s in threw]  # once each, from the left of the button
    paid = paid_from_log(view["log"], ring)
    paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
    runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: [c["card"] for c in view["board"]]}
    got = settle("pineapple", ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
    result = Counter()
    for w in view["wins"]:
        result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
    assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
    tally.update({"twice": "boards" in view, "side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "showdown": len(live) > 1, "gave up after it": any(len(hole[s]) == 2 for s in folded)})


def test_playouts():
    tally = Counter()
    for seed in range(500):
        playout(seed, tally)
    assert all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "gave up after it")), tally


def secrets_of(t):
    """The cards of everybody in the hand, by seat."""
    return {s: set(own(t.hand, s)) for s in t.dealt}


def test_the_clock_and_who_left_throw_one_away():
    t = make(3, games=["pineapple"], act_seconds=30, bank_seconds=0)
    host(t, "start")
    now = NOW
    to_the_discard(t.hand)
    first, had = t._actor(), own(t.hand, t.hand.to_act)
    board = [c["card"] for c in t.hand.view(None)["board"]]
    t.deadline = now
    now = t.next_event(now) + .01
    t.tick(now)
    [i] = usual("discard", had, board)
    assert t._actor() is not first and own(t.hand, first.seat) == had[:i] + had[i + 1:]
    assert t.events[-1]["event"] == "act" and (t.events[-1]["action"], t.events[-1]["by"]) == ("discard", "clock")
    gone = t._actor()
    t.command(gone.id, {"type": "leave"}, now)
    assert t.hand.to_act != gone.seat
    while t.hand:
        choose_cards(t.hand) or move(t, "check" if t.hand.legal()["check"] else "call", now)


def test_a_thrown_card_reaches_nobody():
    """Not the state of anyone, its owner included, nor the log, the history, the game log or a rabbit hunt. Also after a fold and a restart."""
    t = make(3, games=["pineapple"])
    host(t, "start")
    to_the_discard(t.hand)
    had = secrets_of(t)
    gone = {}
    def nowhere(t):
        for i in range(3):
            text = json.dumps(t.view_for(person(t, i).id, NOW))
            assert not [c for c in gone.values() if f'"{c}"' in text]
        text = json.dumps(t.events)
        assert not [c for cards in had.values() for c in cards if f'"{c}"' in text]
    for _ in range(3):
        p = t._actor()
        cards = own(t.hand, p.seat)
        move(t, "discard", cards=[1])
        gone[p.seat] = cards[1]
        nowhere(t)
        state, hand = json.loads(json.dumps(t.dump()))
        t = Table.load(state, hand, t.clock, NOW)  # the server starts again
        for q in t.people.values():
            t.set_online(q.id, True, NOW)
        nowhere(t)
    assert {e["type"] for e in t.hand.log if "seat" in e} >= {"discard"} and all(set(e) == {"type", "seat"} for e in t.hand.log if e["type"] == "discard")
    folder = t._actor()
    move(t, "bet", amount=10)
    move(t, "fold")
    nowhere(t)
    move(t, "fold")
    assert t.hand is None and len(t.history[-1]["board"]) == 4
    nowhere(t)
    t.command(folder.id, {"type": "rabbit", "hand": t.history[-1]["hand"]}, NOW)
    t.command(folder.id, {"type": "show", "cards": [0, 1]}, NOW)
    assert code(t.command, folder.id, {"type": "show", "cards": [2]}, NOW) == "invalid"
    nowhere(t)
    state, hand = t.dump()
    assert hand is None and not [c for c in gone.values() if f'"{c}"' in json.dumps(state)]


def test_a_flip_is_two_cards():
    h = Hand.new("h", "pineapple", [(1, 100), (2, 100)], 1, Stakes(), flip=50)
    v = h.view(None)
    assert h.done and all(len(p["cards"]) == 2 and p["shown"] for p in v["players"]) and "discard" not in {e.get("name") for e in v["log"]}


def test_a_message_with_the_wrong_cards_changes_nothing():
    t = make(2, games=["pineapple"])
    host(t, "start")
    to_the_discard(t.hand)
    turn = t.hand.turn
    for more in ({}, {"cards": [0, 1]}, {"cards": [3]}, {"cards": [0], "keep": True}, {"cards": [0], "open": True}, {"cards": [0], "amount": 1}):
        assert code(move, t, "discard", **more) == "illegal"
    assert t.hand.turn == turn
    move(t, "discard", cards=[2])
    fold = t._actor()
    assert t.view_for(fold.id, NOW)["legal"]["pick"] == {"do": "discard", "count": 1}


@pytest.mark.parametrize("game, seed", [("pineapple", 0), ("pineapple", 1), ("sohe", 2), ("sohe", 3), ("plo double", 4), ("pineapple double", 5), ("sohe double", 6), ("sobacc", 7), ("sojack double", 8)])
def test_over_real_sockets_nobody_learns_what_was_picked(tmp_path, monkeypatch, game, seed):
    """Rules 1 and 2 with everything a table does around them, checked by a referee that knows the deck."""
    ref, rng, tally, stack = Referee(), random.Random(seed), Counter(), 1000 if "pineapple" in game else 300  # pot limit: all in sooner
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=0.5, runout=0.05)) as s:
        players = table(s, 5, games=[game.split()[0]], double="double" in game, run_twice="ask", stack=stack)
        stranger = Player(s, "Zed")

        def back(p):
            p.close()
            wait_for(lambda: p.closed)
            p.open()
            wait_for(lambda: all(x["connected"] for q in players for x in q.state["people"])
                     and len({json.dumps(neutral(q.state, q.state["you"]["seat"]), sort_keys=True) for q in players}) == 1)

        def pick(p):
            hand, seat, what = p.state["hand"], p.state["you"]["seat"], p.state["legal"]["pick"]
            many = len(next(x for x in hand["players"] if x["seat"] == seat)["cards"])
            tally[what["do"]] += 1
            if tally[what["do"]] % 5 == 0:
                back(rng.choice(players))
            assert p.send("act", hand=hand["hand"], turn=hand["turn"], action=what["do"], cards=rng.sample(range(many), what["count"])).get("ok")
            wait_for(lambda: all(q.state["hand"]["turn"] > hand["turn"] for q in players))

        players[0].do("start")
        wanted = [k for k in ("twice", "folds", "showdown", "rabbit") if k != "twice" or "double" not in game]
        for number, plan in enumerate((.9, .1, .6, .9, .4) * 6):
            if number > 9 and all(tally[k] for k in wanted):  # the cards are not from the seed
                break
            play_hand(ref, players, lambda: plan if plan != .6 else rng.random(), rng, pick)
            done = players[0].state["hand"]
            tally.update({"twice": any(e["type"] == "run_twice" for e in done["log"]), "folds": any(p["folded"] for p in done["players"]), "showdown": any(p["shown"] for p in done["players"])})
            if number % 3 == 0:
                p = players[rng.randrange(5)]
                line = next(q for q in p.state["hand"]["players"] if q["seat"] == p.state["you"]["seat"])
                ref.shown[done["hand"]].setdefault(line["seat"], set()).add(line["cards"][1]["salt"])
                assert p.send("show", cards=[1]).get("ok")
            if len(done["board"]) < 5:
                ref.hunted[done["hand"]] = players[-1].id
                assert players[-1].send("rabbit", hand=done["hand"]).get("ok")
                tally["rabbit"] += 1
            stranger.http("GET", f"/api/t/{players[0].code}")
            for p in players[0].state["people"]:
                if p["stack"] < stack * .4:
                    players[0].do("set_stack", person=p["id"], stack=stack)
    assert all(tally[k] for k in wanted) and not ("double" in game and tally["twice"]), tally
    frames = 0
    for p in [*players, stranger]:
        for text in p.got:
            m = json.loads(text) if text[:1] == "{" else {}
            if m.get("type") == "state":
                ref.check_frame(text, m["you"]["seat"])
                frames += 1
            else:
                check_rest(ref, text)
    assert frames > 200
    # The referee can fail: a card that somebody threw away, put into a later state of another player.
    planted = 0
    for m in [m for m in players[0].states if m["hand"] and m["hand"]["street"] in ("turn", "river") and not m["hand"]["done"]][::7]:
        hid, seat = m["hand"]["hand"], m["you"]["seat"]
        now = set().union(*ref.held[hid][m["hand"]["turn"]].values())
        for card in {c for x, cards in ref.held[hid][0].items() if x != seat for c in cards} - now:
            with pytest.raises(AssertionError, match="not theirs"):
                ref.check_frame(json.dumps(m | {"history": [], "log": [{"at": 1, "text": card}]}), seat)
            planted += 1
    assert planted > 3 or game != "pineapple"
