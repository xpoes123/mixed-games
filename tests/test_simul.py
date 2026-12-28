"""The sisters of SOHE: seven cards, split before the flop in three for baccarat or blackjack and four for Omaha, or in two for Hold'em and five that are drawn to."""
import itertools
import json
import random
from collections import Counter

import pytest

from poker import engine
from poker.bots import decide
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import DOUBLE, SEATS, SPLITS, Stakes
from poker.hands import usual
from poker.table import Table
from test_engine import OFF, choose_cards, drawable
from test_engine_playouts import choose
from test_pineapple import own
from test_run_twice import rig
from test_sohe import playout, to_the_split, two
from test_split_games import Dealer, bacc, blackjack, paid_from_log, settle
from test_table import NOW, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
SISTERS = ("sobacc", "sojack", "sodraw")


def down(h):
    """Checked to the end, nobody draws."""
    while not h.done:
        legal = h.legal()
        h.act(h.to_act, "draw", cards=[]) if legal["draw"] else h.act(h.to_act, "check" if legal["check"] else "call")
    return h


# ---- by hand

@pytest.mark.parametrize("game", SISTERS)
def test_the_split_step_by_step(game):
    h = to_the_split(Hand.new("h", game, [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes()))
    cut = SPLITS[game].cut
    assert cut == (2 if game == "sodraw" else 3) and len(h.view(None)["board"]) == 0
    for seat in (1, 2, 3):
        assert h.to_act == seat and h.legal() == OFF | {"pick": {"do": "split", "count": cut}}
        for bad in (list(range(cut - 1)), list(range(cut + 1)), [0] * cut, [*range(cut - 1), 7]):
            before = h.dump()
            with pytest.raises(IllegalAction) as e:
                h.act(seat, "split", cards=bad)
            assert e.value.code == "bad_cards" and h.dump() == before
        before = own(h, seat)
        h.act(seat, "split", cards=[6, 1, 3][:cut])
        after = own(h, seat)
        assert set(after[:cut]) == {before[i] for i in [6, 1, 3][:cut]} and sorted(after) == sorted(before)
    assert h.view(None)["street"] == "flop" and [e for e in h.log if e["type"] == "split"] == [{"type": "split", "seat": s} for s in (1, 2, 3)]


def play_out(game, holes, board, ways, stacks=(100, 100)):
    h = to_the_split(rig(holes, board, list(stacks), game))
    for seat, cards in ways:
        h.act(seat, "split", cards=cards)
    return [(w["half"], w["seat"], w["amount"], w["hand"]) for w in down(h).wins]


def test_only_the_split_counts():
    board = "2h7h9h" + "Jd" + "4c"
    a, b = "Ah8hKd4s5cQsTc", "9s9dKs6s6d3c2d"  # 1: a flush for Omaha, 4 5 T for baccarat: 9. 2: three nines, and 6 K 3: 9 too, or 6 6 2: 4
    assert play_out("sobacc", [a, b], board, [(1, [3, 4, 6]), (2, [2, 3, 6])]) == [("omaha", 1, 10, "Flush"), ("bacc", 1, 10, "9")]
    assert play_out("sobacc", [a, b], board, [(1, [0, 1, 6]), (2, [2, 3, 5])]) == [("omaha", 2, 10, "Three of a kind"), ("bacc", 1, 5, "9"), ("bacc", 2, 5, "9")]
    assert play_out("sojack", [a, b], board, [(1, [3, 4, 6]), (2, [2, 3, 4])]) == [("omaha", 1, 10, "Flush"), ("blackjack", 1, 10, "19")]  # 22 is over
    assert play_out("sojack", [a, b], board, [(1, [2, 5, 6]), (2, [2, 3, 4])]) == [("omaha", 1, 20, "Flush")]  # all bust: no blackjack part


def test_the_five_are_their_own_hand_and_the_two_stay():
    h = to_the_split(rig(["AhKhQc7s7d7c2s", "9s9dKs6s6d3c2d"], "2h9h5h" + "7hAc" + "AdQsJcTd3s" + "4c" + "8d", [100, 100], "sodraw"))
    h.act(1, "split", cards=[0, 1])
    h.act(2, "split", cards=[0, 1])
    while not h.legal()["draw"]:
        h.act(h.to_act, "check")
    assert h.view(None)["street"] == "draw" and h.legal() == OFF | {"draw": {"max": 5, "open": True, "from": 2}}
    for bad in ([0], [1, 3], [7], [2, 2]):
        with pytest.raises(IllegalAction) as e:
            h.act(1, "draw", cards=bad)
        assert e.value.code == "bad_cards"
    before = own(h, 1)
    h.act(1, "draw", cards=[before.index("Qc"), before.index("2s")])
    assert own(h, 1)[:2] == before[:2] and set(before[:2]) == {"Ah", "Kh"} and len(own(h, 1)) == 7
    h.act(2, "draw", cards=[2, 3, 4, 5, 6])
    assert set(own(h, 2)[:2]) == {"9s", "9d"}
    wins = [(w["half"], w["seat"], w["hand"]) for w in down(h).wins]
    assert [w[:2] for w in wins] == [("holdem", 1), ("draw", 1)] and [w[2] for w in wins] == ["Flush", "Four of a kind"]


def test_a_card_drawn_face_up_is_not_for_holdem():
    """It alone with the board would be jacks and nines, and who shows before its owner would throw away a Hold'em hand better than the first one's."""
    h = to_the_split(rig(["As2dJd5d8dAd3d", "7d4d9d3c2cKd5s", "5c3h7c4c8h3sTd"], "7hJc6d" + "9h" + "Jh" + "9s", [100] * 3, "sodraw"))
    for seat in (1, 2, 3):
        h.act(seat, "split", cards=[0, 1])
    while not h.done:
        if h.legal()["draw"]:
            one = h.to_act == 3
            h.act(h.to_act, "draw", cards=[own(h, 3).index("Td")] if one else [], flag=True if one else None)
        elif h.legal()["draw_keep"]:
            h.act(3, "draw_keep", flag=True)
        else:
            h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert "9h" in own(h, 3) and [(w["half"], w["seat"], w["hand"]) for w in h.wins] == [("holdem", 2, "Two pair"), ("draw", 1, "Flush")]


def test_out_of_time_keeps_the_best():
    for seed in range(300):
        rng = random.Random(seed)
        hole = rng.sample(CARDS, 7)
        for game, value in (("sobacc", bacc), ("sojack", lambda c: blackjack(c) or -1)):
            got = usual("split", hole, [], first=SPLITS[game])
            assert len(set(got)) == 3 and value([hole[i] for i in got]) == max(map(value, itertools.combinations(hole, 3)))
        assert len(set(usual("split", hole, [], first=SPLITS["sodraw"]))) == 2


# ---- random hands

@pytest.mark.parametrize("game", ["sobacc", "sojack"])
def test_playouts(game):
    tally = Counter()
    for seed in range(250):
        playout(seed, tally, game)
    assert all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "one each", "gave up after it")), tally


def test_playouts_with_a_draw():
    tally = Counter()
    for seed in range(250):
        rng = random.Random(seed)
        seats = rng.sample(range(10), rng.randint(2, 6))
        sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
        start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
        d = Hand.new("h", "sodraw", list(start.items()), button, Stakes(), ask_runs=rng.random() < .6).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand, ring = Hand.load(d), sorted(seats, key=lambda s: (s <= button, s))
        dealer, table, drawn = Dealer(hand, ring), [], []
        while True:
            view = hand.view(None)
            now = list(dict.fromkeys(c["card"] for b in view.get("boards", [view["board"]]) for c in b))
            if len(hand.dump()["decks"]) == 1:
                del dealer.stub[:len(now) - len(table)]
            table = now
            dealer.check(table)
            assert sum(p["stack"] for p in view["players"]) + (0 if hand.done else view["pot"]) == sum(start.values())
            if rng.random() < .15:
                twin = Hand.load(json.loads(json.dumps(hand.dump())))
                assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats)) and twin.legal() == hand.legal()
            if hand.done:
                break
            if hand.waiting:
                hand.choose_runs(rng.choice([1, 2])) if hand.waiting == "runs" else hand.deal_next()
                continue
            legal, seat = hand.legal(), hand.to_act
            if choose_cards(hand, rng):
                assert sorted(own(hand, seat)) == sorted(dealer.hole[seat])
                dealer.hole[seat] = own(hand, seat)
            elif legal["draw"]:
                away = rng.sample(drawable(legal), rng.choice([0, 1, 1, 3, 5, 5]))
                dealer.draw(seat, away, rng.random() < .7 if len(away) == 1 else None)
                drawn.append(seat)
            elif legal["draw_keep"]:
                dealer.keep(seat, rng.random() < .5)
            else:
                action, amount = choose(legal, rng, rng.choice([.05, .3]), rng.choice([0, 1, 3]))
                hand.act(seat, action, amount)
                dealer.folded |= {seat} if action == "fold" else set()
        live = [s for s in ring if s not in dealer.folded]
        assert drawn == [s for s in ring if s in drawn] and (len(live) == 1 or set(live) <= set(drawn))
        paid = paid_from_log(view["log"], ring)
        paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
        runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: table}
        got = settle("sodraw", ring, paid, dealer.folded, dealer.hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        tally.update({"twice": "boards" in view, "side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "showdown": len(live) > 1,
                      "reshuffle": len(hand.dump()["decks"]) > 1, "refused": any(e.get("keep") is False for e in view["log"])})
    assert all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "reshuffle", "refused")), tally


# ---- the deck

@pytest.mark.parametrize("last", ["five", "refuse", "fold"])
def test_six_players_who_all_draw_five(last):
    """42 cards held and 3 on the flop leave 7. Then the discards of the others: never your own, and never a card twice."""
    for seed in range(80):
        rng = random.Random(seed)
        h = Hand.new("h", "sodraw", [(i, 300) for i in range(6)], 5, Stakes(), ask_runs=True)
        gone, seen_gone = {i: set() for i in range(6)}, []
        while not h.done:
            legal, seat = h.legal(), h.to_act
            if choose_cards(h, rng):
                continue
            if legal["draw"]:
                n = 1 if last == "refuse" and seat % 2 else 5
                before = own(h, seat)
                h.act(seat, "draw", cards=rng.sample(drawable(legal), n), flag=True if n == 1 else None)
                gone[seat] |= set(before) - set(own(h, seat))
            elif legal["draw_keep"]:
                before = own(h, seat)
                h.act(seat, "draw_keep", flag=False)
                gone[seat] |= set(before) - set(own(h, seat))
            elif h.waiting:
                h.choose_runs(2) if h.waiting == "runs" else h.deal_next()
            elif last == "fold" and h.view(None)["street"] == "flop" and seat == 0:
                h.act(seat, "fold" if legal["fold"] else "check")
            else:
                h.act(seat, legal["raise"]["kind"] if legal["raise"] else "call" if legal["call"] else "check", legal["raise"] and legal["raise"]["max"])
            v = h.view(None)
            boards = {c["card"] for b in v.get("boards", [v["board"]]) for c in b}
            held = [c for p in v["players"] if not p["folded"] for c in own(h, p["seat"])]
            assert len(held) == len(set(held)) and not boards & set(held)
            assert all(not set(own(h, p)) & gone[p] for p in gone), "your own discard came back"
        assert sum(h.stacks().values()) == 1800 and any(e["type"] == "reshuffle" for e in h.log)


def test_how_many_play_and_which_have_two_boards():
    assert {g: SEATS[g] for g in SISTERS} == dict.fromkeys(SISTERS, 6)
    assert DOUBLE >= {"sobacc", "sojack"} and "sodraw" not in DOUBLE
    with pytest.raises(ValueError):
        Hand.new("h", "sodraw", [(1, 100), (2, 100)], 1, Stakes(), double=True)


@pytest.mark.parametrize("game", ["sobacc", "sojack"])
def test_seven_are_too_many(game, monkeypatch):
    monkeypatch.setattr(engine, "MAX_SEATS", 9)
    with pytest.raises(ValueError, match="bad seats"):
        Hand.new("h", game, [(i, 100) for i in range(7)], 0, Stakes())


# ---- at the table

@pytest.mark.parametrize("game", SISTERS)
def test_restart_and_clock_in_the_split_and_in_the_draw(game):
    t, now, streets = make(3, games=[game], act_seconds=30, bank_seconds=0), NOW, set()
    host(t, "start")
    while t.hand:
        street = t.hand.view(None)["street"]
        state, hand = json.loads(json.dumps(t.dump()))
        views = {p: json.loads(json.dumps(t.view_for(p, now)["hand"])) for p in t.people}
        t = Table.load(state, hand, t.clock, now)
        for p in t.people:
            t.set_online(p, True, now)
            assert json.loads(json.dumps(t.view_for(p, now)["hand"])) == views[p]
        if street in ("split", "draw"):  # out of time: the server picks, and stands pat
            streets.add(street)
            before, seat, turn = own(t.hand, t.hand.to_act), t.hand.to_act, t.hand.turn
            now = max(now, t.deadline)
            t.deadline = now
            now = t.next_event(now) + .01
            t.tick(now)
            assert t.hand.turn > turn and sorted(own(t.hand, seat)) == sorted(before)
        else:
            legal = t.hand.legal()
            move(t, "check" if legal["check"] else "call", now)
    assert streets == {"split"} | ({"draw"} if game == "sodraw" else set())


def test_how_the_others_split_and_drew_is_in_nothing_you_are_sent():
    """With a draw: neither the picks nor the places of what was thrown away, only how many."""
    for seed in range(15):
        rng = random.Random(seed)
        t = make(4, games=["sodraw"])
        host(t, "start")
        while t.hand:
            legal = t.hand.legal()
            if pick := legal.get("pick"):
                move(t, "split", cards=rng.sample(range(7), pick["count"]))
            elif legal["draw"]:
                move(t, "draw", cards=rng.sample(drawable(legal), rng.choice([0, 2, 3, 5])))
            else:
                move(t, *(("fold",) if legal["call"] and rng.random() < .2 else ("check" if legal["check"] else "call",)))
            if t.hand and t.hand.to_act is not None:
                for i in range(4):
                    p = person(t, i)
                    text = json.dumps(t.view_for(p.id, NOW))
                    others = {c for q in range(4) if (s := person(t, q).seat) != p.seat for c in own(t.hand, s)} - set(own(t.hand, p.seat))
                    assert not [c for c in others if f'"{c}"' in text]
                    log = t.view_for(p.id, NOW)["hand"]["log"]
                    assert all(set(e) == {"type", "seat"} for e in log if e["type"] == "split") and all(set(e) == {"type", "seat", "count"} for e in log if e["type"] == "draw")


# ---- the bots

@pytest.mark.parametrize("game", SISTERS)
def test_bots_split_and_draw(game):
    """Every answer is legal, the split is never a bust hand if there is another, and what is drawn to is never a card for Hold'em."""
    seen = Counter()
    for seed in range(12):
        rng, t = random.Random(seed), make(4, games=[game])
        host(t, "start")
        while t.hand:
            if t.hand.waiting or t.asked:
                break
            p = t._actor()
            move_ = decide(t.view_for(p.id, NOW), rng)
            held, legal = own(t.hand, p.seat), t.hand.legal()
            if move_["action"] == "split" and game != "sodraw":
                value = {"sobacc": bacc, "sojack": lambda c: blackjack(c) or -1}[game]
                assert value([held[i] for i in move_["cards"]]) == max(map(value, itertools.combinations(held, 3)))
            if move_["action"] == "draw":
                assert set(move_["cards"]) <= set(drawable(legal))
            seen[move_["action"]] += 1
            move(t, move_.pop("action"), **move_)
    assert seen["split"] and (seen["draw"] > 0) == (game == "sodraw")
