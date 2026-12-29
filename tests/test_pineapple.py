"""Crazy Pineapple: three cards, one thrown away for good after the flop betting. Irish: four, and two of them. What is thrown away is as private as a folded hand."""
import json
import random
from collections import Counter

import pytest

from poker.engine import Hand, IllegalAction
from poker.games import Stakes, since_teams
from poker.hands import usual
from poker.table import Clock, Table
from conftest import enough
from test_bomb import settle
from test_engine import OFF, choose_cards
from test_engine_playouts import check_hidden_cards_change_nothing, check_views, choose
from test_privacy_draws import all_choose, check_rest
from test_privacy_hands import Referee, neutral, play_hand
from test_review import CHECK, STATIC, node, play as evening
from test_run_twice import faces, rig
from test_server_helpers import Player, site, table, wait_for
from test_split_games import paid_from_log
from test_table import NOW, code, host, make, move, person, to_the_choice

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
THROWN = {"pineapple": 1, "irish": 2}
both = pytest.mark.parametrize("game", THROWN)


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
        if v["street"] == "discard":  # everybody at the same time, in any order
            assert h.legal() == OFF and h.to_pass == [1, 2, 3] and [p["ready"] for p in v["players"]] == [False] * 3
            for seat in (3, 1, 2):
                turn, lines = h.turn, len(h.log)
                assert h.legal(seat) == OFF | {"pick": {"do": "discard", "count": 1}}
                h.act(seat, "discard", cards=[0])
                assert "pick" not in h.legal(seat) and [len(p["cards"]) for p in h.view(None)["players"]] == ([2] * 3 if seat == 2 else [3] * 3)
                assert (h.turn, len(h.log)) == (turn, lines) or seat == 2  # nothing is said before the last one
            assert [e["seat"] for e in h.log if e["type"] == "discard"] == [1, 2, 3]
        else:
            assert "pick" not in h.legal() and h.legal()["raise"]["max"] == h.stacks()[h.to_act] + next(p["bet"] for p in v["players"] if p["seat"] == h.to_act)
            h.act(h.to_act, "check" if h.legal()["check"] else "call")
    three, two = [3] * 3, [2] * 3
    assert seen == [("preflop", 0, 3, three), ("preflop", 0, 1, three), ("preflop", 0, 2, three), *(("flop", 3, s, three) for s in (1, 2, 3)),
                    ("discard", 3, None, three),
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
            h.act(1, action, **more)
        assert e.value.code == why and h.dump() == before
    h.act(1, "discard", cards=[0])
    with pytest.raises(IllegalAction, match="not_your_turn"):  # no second thoughts: the choice is made
        h.act(1, "discard", cards=[1])
    other = Hand.new("h", "nlhe", [(1, 1000), (2, 1000)], 2, Stakes())
    with pytest.raises(IllegalAction, match="not_allowed"):
        other.act(other.to_act, "discard", cards=[0])


@pytest.mark.parametrize("hole, flop, gone", [("AhAdKh", "3h7h9h", 1), ("2c2d3h", "2h8s9s", 2), ("AcKd4s", "7h8h2d", 2), ("Ts9s2c", "8s7s6s", 2), ("AcQd4s", "4h8h2d", 1), ("5c5d5h", "KhQs2d", 0)])
def test_out_of_time_keeps_the_best_two(hole, flop, gone):
    def two(x):
        return [x[i:i + 2] for i in range(0, len(x), 2)]
    [i] = usual("discard", two(hole), two(flop))
    assert i == gone or two(hole)[i][0] == two(hole)[gone][0]


class Bare:
    """A hand without what each knows of their own choice."""
    def __init__(self, hand):
        self.hand = hand

    def view(self, seat):
        v = self.hand.view(seat)
        assert not any("passing" in p for p in v["players"] if p["seat"] != seat)
        return {**v, "players": [{k: x for k, x in p.items() if k != "passing"} for p in v["players"]]}


def playout(seed, tally, game="pineapple"):
    rng, dealt = random.Random(seed), 2 + THROWN[game]
    seats = rng.sample(range(10), rng.randint(2, 6))
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
    start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
    d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=rng.random() < .6).dump()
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
            assert not any(len(hole[s]) == dealt for s in ring if s not in folded), "open before everybody has thrown theirs away"
            hand.choose_runs(rng.choice([1, 2])) if hand.waiting == "runs" else hand.deal_next()
            continue
        assert not any(p["shown"] for p in view["players"])
        if hand.to_pass:
            while hand.to_pass:
                assert hand.view(None)["street"] == "discard" and all(own(hand, s) == hole[s] for s in ring)
                check_views(Bare(hand), hand.dump(), hole, board)
                choose_cards(hand, rng)
            for s in [s for s in ring if s not in folded]:
                left = own(hand, s)
                assert len(left) == 2 and left == [c for c in hole[s] if c in left]
                hole[s] = left
                threw.append(s)
        else:
            action, amount = choose(hand.legal(), rng, rng.choice([.1, .3]), rng.choice([0, 1, 3]))
            hand.act(seat, action, amount)
            folded |= {seat} if action == "fold" else set()
        if rng.random() < .1:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
            assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
    view, live = hand.view(None), [s for s in ring if s not in folded]
    assert [e["seat"] for e in view["log"] if e["type"] == "discard"] == threw  # once each, told from the left of the button
    paid = paid_from_log(view["log"], ring)
    paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
    runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: [c["card"] for c in view["board"]]}
    got = settle(game, ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
    result = Counter()
    for w in view["wins"]:
        result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
    assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
    tally.update({"twice": "boards" in view, "side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "showdown": len(live) > 1, "gave up after it": any(len(hole[s]) == 2 for s in folded)})


@both
def test_playouts(game):
    tally = Counter()
    for seed in range(500 if game == "pineapple" else 250):
        playout(seed, tally, game)
    enough(all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "gave up after it")), tally)


def secrets_of(t):
    """The cards of everybody in the hand, by seat."""
    return {s: set(own(t.hand, s)) for s in t.dealt}


@both
def test_the_clock_and_who_left_throw_away(game):
    t = make(3, games=[game], act_seconds=30, bank_seconds=0)
    host(t, "start")
    now = NOW
    to_the_choice(t)
    late, gone, quick = (person(t, i) for i in range(3))
    had, board = {p.seat: own(t.hand, p.seat) for p in (late, gone)}, [c["card"] for c in t.hand.view(None)["board"]]
    move(t, "discard", now + 4, quick, cards=list(range(THROWN[game])))
    t.command(gone.id, {"type": "leave"}, now + 5)
    assert t.hand.to_pass == [late.seat] and t.passing == {late.id: NOW + 30}
    now = t.next_event(now + 5)
    assert now == NOW + 30
    t.tick(now)
    assert t.hand.view(None)["street"] == "turn" and t.passing is None
    for p in (late, gone):
        away = usual("discard", had[p.seat], board, count=THROWN[game])
        assert own(t.hand, p.seat) == [c for i, c in enumerate(had[p.seat]) if i not in away] and len(away) == THROWN[game]
    assert [(e["seat"], e["by"]) for e in t.events if e["event"] == "act" and e["action"] == "discard"] == [(quick.seat, "player"), (gone.seat, "left"), (late.seat, "clock")]
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", now)


@both
def test_a_thrown_card_reaches_nobody(game):
    """Not the state of anyone, its owner included, nor the log, the history, the game log or a rabbit hunt. Also after a fold and a restart."""
    t, away = make(3, games=[game]), list(range(1, 1 + THROWN[game]))
    host(t, "start")
    to_the_choice(t)
    had = secrets_of(t)
    gone, first = {}, {s: own(t.hand, s) for s in t.dealt}
    def nowhere(t):
        for i in range(3):
            text = json.dumps(t.view_for(person(t, i).id, NOW))
            assert not [c for L in gone.values() for c in L if f'"{c}"' in text]
        text = json.dumps(t.events)
        assert not [c for cards in had.values() for c in cards if f'"{c}"' in text]
    for n in range(3):
        p = person(t, n)
        gone[p.seat] = [own(t.hand, p.seat)[i] for i in away]
        move(t, "discard", who=p, cards=away)
        nowhere(t) if n == 2 else None  # until then it still lies in their own hand
        if n < 2:
            assert all(own(t.hand, s) == own_ for s, own_ in first.items()) and not any(e["type"] == "discard" for e in t.hand.log)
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
    assert hand is None and not [c for L in gone.values() for c in L if f'"{c}"' in json.dumps(state)]


@both
def test_a_flip_is_two_cards(game):
    h = Hand.new("h", game, [(1, 100), (2, 100)], 1, Stakes(), flip=50)
    v = h.view(None)
    assert h.done and all(len(p["cards"]) == 2 and p["shown"] for p in v["players"]) and "discard" not in {e.get("name") for e in v["log"]}


def test_a_message_with_the_wrong_cards_changes_nothing():
    t = make(2, games=["pineapple"])
    host(t, "start")
    to_the_choice(t)
    turn, p = t.hand.turn, person(t, 0)
    for more in ({}, {"cards": [0, 1]}, {"cards": [3]}, {"cards": [0], "keep": True}, {"cards": [0], "open": True}, {"cards": [0], "amount": 1}):
        assert code(move, t, "discard", who=p, **more) == "illegal"
    assert t.hand.turn == turn and len(t.passing) == 2
    move(t, "discard", who=p, cards=[2])
    assert "legal" not in t.view_for(p.id, NOW) and t.view_for(person(t, 1).id, NOW)["legal"]["pick"] == {"do": "discard", "count": 1}


def test_irish_by_hand():
    """Four cards of which two are played: a flush that needs three of them is none. One card or three are refused."""
    h = to_the_discard(rig(["AhAdKhQh", "QsQd2c2d"], "3h7h9s" + "Jc" + "4c", [100, 100], "irish"))
    assert h.legal(1)["pick"] == {"do": "discard", "count": 2} and h.legal(1)["raise"] is None
    for cards in ([0], [0, 1, 2], [1, 1], [3, 4]):
        with pytest.raises(IllegalAction):
            h.act(1, "discard", cards=cards)
    h.act(1, "discard", cards=[2, 3])
    assert own(h, 1) == ["Ah", "Ad", "Kh", "Qh"]  # nothing moves before the last one has chosen
    h.act(2, "discard", cards=[3, 2])
    assert own(h, 1) == ["Ah", "Ad"] and own(h, 2) == ["Qs", "Qd"]
    while not h.done:
        h.act(h.to_act, "check")
    assert [(w["seat"], w["amount"], w["hand"]) for w in h.view(None)["wins"]] == [(1, 20, "One pair")]
    assert usual("discard", ["Ah", "2c", "Kh", "2d"], ["3h", "7h", "9h"], count=2) == [1, 3] and since_teams("irish") and not since_teams("pineapple")
    assert Hand.new("h", "irish", [(1, 1000), (2, 1000)], 1, Stakes()).legal()["raise"]["max"] == 30  # the pot


@pytest.mark.parametrize("game, seed", [("pineapple", 0), ("pineapple", 1), ("irish", 1), ("sohe", 2), ("sohe", 3), ("plo double", 4), ("pineapple double", 5), ("sohe double", 6), ("sobacc", 7), ("sojack double", 8)])
def test_over_real_sockets_nobody_learns_what_was_picked(tmp_path, monkeypatch, game, seed):
    """Rules 1 and 2 with everything a table does around them, checked by a referee that knows the deck."""
    ref, rng, tally, stack = Referee(), random.Random(seed), Counter(), 1000 if "pineapple" in game else 300  # pot limit: all in sooner
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=1.5, runout=0.05)) as s:
        players = table(s, 5, games=[game.split()[0]], double="double" in game, run_twice="ask", stack=stack)
        stranger = Player(s, "Zed")

        players[0].do("start")
        wanted = [k for k in ("twice", "folds", "showdown", "rabbit") if k != "twice" or "double" not in game]
        for number, plan in enumerate((.9, .1, .6, .9, .4) * 6):
            if number > 9 and all(tally[k] for k in wanted):  # the cards are not from the seed
                break
            play_hand(ref, players, lambda: plan if plan != .6 else rng.random(), rng, lambda _: all_choose(players, rng, tally))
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
        sold = {ref.secret[hid][salt] for salt in ref.chosen(m["hand"])}  # all have seen it, also if it was thrown away later
        for card in {c for x, cards in ref.held[hid][0].items() if x != seat for c in cards} - now - sold:
            with pytest.raises(AssertionError, match="not theirs"):
                ref.check_frame(json.dumps(m | {"history": [], "log": [{"at": 1, "text": card}]}), seat)
            planted += 1
    assert planted > 3 or game != "pineapple"


@pytest.mark.parametrize("seed", (1, 2))
def test_the_history_of_an_evening_of_irish(seed, monkeypatch):
    states, truth = evening(seed, monkeypatch, 24, games=["irish", "nlhe"], choice=("off", "hand")[seed % 2], bomb=5, double=True, run_twice="ask")
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
