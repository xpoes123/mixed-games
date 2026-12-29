"""SOHE with seven cards: before the flop two are picked for Hold'em, and the other five are a hand of Omahabac, Omahajack, Drawmaha or Drawmabacc."""
import json
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from poker import engine
from poker.bots import decide
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import DOUBLE, GAMES, READY, SEATS, SPLITS, Stakes, may_reshuffle
from poker.hands import describe, hand_type, usual
from poker.table import Table
from conftest import enough
from test_engine import OFF, choose_cards, drawable
from test_engine_playouts import choose
from test_pineapple import own
from test_run_twice import rig
from test_sohe import playout, to_the_split, two
from test_split_games import Dealer, paid_from_log, settle
from test_table import NOW, all_pass, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
SISTERS = ("sobacc", "sojack", "sodraw", "sodrawbacc")
DRAWN = ("sodraw", "sodrawbacc")
MOST = 5  # cards in a draw
FIVES = {"sobacc": "omahabac", "sojack": "omahajack", "sodraw": "drawmaha", "sodrawbacc": "drawmabacc"}  # the game that the other five play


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
    assert cut == 2 and len(h.view(None)["board"]) == 0
    had = {seat: own(h, seat) for seat in (1, 2, 3)}
    for seat in (3, 1, 2):  # in any order
        assert h.to_act is None and h.legal(seat) == OFF | {"pick": {"do": "split", "count": cut}}
        for bad in (list(range(cut - 1)), list(range(cut + 1)), [0] * cut, [*range(cut - 1), 7]):
            before = h.dump()
            with pytest.raises(IllegalAction) as e:
                h.act(seat, "split", cards=bad)
            assert e.value.code == "bad_cards" and h.dump() == before
        h.act(seat, "split", cards=[6, 1, 3][:cut])
    for seat, before in had.items():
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
    a, b = "Ah8hKd4s5cQsTc", "9s9dKs6s6d3c2d"
    # 1: KQ for Hold'em. The five make a flush with Ah 8h, and 4 5 T are left: 9, or 19. 2: three nines, and with K 6 6 3 2 a pair of sixes that leaves K 3 2: 5, or 15.
    ways = [(1, [2, 5]), (2, [0, 1])]
    assert play_out("sobacc", [a, b], board, ways) == [("omaha", 1, 7, "Flush"), ("holdem", 2, 7, "Three of a kind"), ("bacc", 1, 6, "9")]
    assert play_out("sojack", [a, b], board, ways) == [("omaha", 1, 7, "Flush"), ("holdem", 2, 7, "Three of a kind"), ("blackjack", 1, 6, "19")]
    # K Q T and K 6 6 are left: both bust, and the best Omaha hand has their part too, as in Omahajack.
    assert play_out("sojack", [a, b], board, [(1, [3, 4]), (2, [5, 6])]) == [("omaha", 1, 13, "Flush"), ("holdem", 1, 7, "One pair")]
    # The flush was given to Hold'em: now it does not count for Omaha.
    assert play_out("sobacc", [a, b], board, [(1, [0, 1]), (2, [3, 4])])[:2] == [("omaha", 2, 7, "Three of a kind"), ("holdem", 1, 7, "Flush")]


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
    assert [(w["half"], w["seat"], w["hand"]) for w in down(h).wins][1:] == [("holdem", 1, "Flush"), ("draw", 1, "Four of a kind")]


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
    assert "9h" in own(h, 3) and [(w["half"], w["seat"], w["hand"]) for w in h.wins if w["half"] != "omaha"] == [("holdem", 2, "Two pair"), ("draw", 1, "Flush")]


def test_four_parts():
    h = to_the_split(rig(["AhKhQc7s7d7c2s", "9s9dKs6s6d3c2d"], "2h9h5h" + "4c" + "8d", [101, 101], "sodrawbacc"))
    h.act(1, "split", cards=[0, 1])
    h.act(2, "split", cards=[0, 1])
    # 1: 7 7 for Omaha leaves Q 7 2: 9. 2: 6 with 3 makes a straight to the 6 and leaves K 6 2: 8.
    assert [(w["half"], w["seat"], w["amount"], w["hand"]) for w in down(h).wins] == [
        ("omaha", 2, 5, "Straight"), ("holdem", 1, 5, "Flush"), ("draw", 1, 5, "Three of a kind"), ("bacc", 1, 5, "9")]


def made(kind, *cards):
    try:
        return kind.from_game(*cards)
    except ValueError:  # over 21, or no hand in the game it belongs to
        return None


def test_the_five_are_the_same_as_in_their_own_game():
    """Every part but Hold'em's is what the other game gives for the same five cards."""
    for seed in range(200):
        rng = random.Random(seed)
        cards = rng.sample(CARDS, 12)
        hole, board = cards[:7], "".join(cards[7:])
        for game, five in FIVES.items():
            types = [hand_type(name) for name in GAMES[game]["hands"]]
            assert types.pop(1) is SPLITS[game]
            for ours, theirs in zip(types, (hand_type(name) for name in GAMES[five]["hands"]), strict=True):
                a, b = (made(kind, "".join(xs), board) for kind, xs in ((ours, hole), (theirs, hole[2:])))
                assert (a is None) == (b is None) and (a is None or describe(a) == describe(b))


def test_out_of_time_gives_holdem_the_highest_pair_or_the_two_highest():
    for hole, want in (("2c9d9hAsKc3d3h", "9d9h"), ("2c9dThAsKc3d4h", "AsKc"), ("2c2dThTs9c9d9h", "ThTs")):
        cards = two(hole)
        assert {cards[i] for i in usual("split", cards)} == set(two(want))


# ---- random hands

@pytest.mark.parametrize("game", ["sobacc", "sojack"])
def test_playouts(game):
    tally = Counter()
    for seed in range(250):
        playout(seed, tally, game)
    enough(all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "one each", "gave up after it")), tally)


@pytest.mark.parametrize("game", DRAWN)
def test_playouts_with_a_draw(game):
    tally = Counter()
    for seed in range(250):
        rng = random.Random(seed)
        seats = rng.sample(range(10), rng.randint(2, 6))
        sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
        start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
        d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=rng.random() < .6).dump()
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
                for s in ring:
                    assert sorted(own(hand, s)) == sorted(dealer.hole[s]) and (own(hand, s) == dealer.hole[s] or not hand.to_pass)
                    dealer.hole[s] = own(hand, s)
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
        got = settle(game, ring, paid, dealer.folded, dealer.hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        tally.update({"twice": "boards" in view, "side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "showdown": len(live) > 1,
                      "reshuffle": len(hand.dump()["decks"]) > 1, "refused": any(e.get("keep") is False for e in view["log"])})
    enough(all(tally[k] for k in ("twice", "side pots", "fold", "showdown", "reshuffle", "refused")), tally)


# ---- the deck

@pytest.mark.parametrize("last", ["five", "refuse", "fold"])
@pytest.mark.parametrize("game", DRAWN)
def test_six_players_who_all_draw_five(game, last):
    """42 cards held and 3 on the flop leave 7. Then the discards of the others: never your own, and never a card twice."""
    for seed in range(80):
        rng = random.Random(seed)
        h = Hand.new("h", game, [(i, 300) for i in range(6)], 5, Stakes(), ask_runs=True)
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


def all_draw(game, n, double=False, twice=False, fold=False):
    """Everybody throws all five away, and the board is dealt to its end."""
    h = Hand.new("h", game, [(i, 300) for i in range(n)], 0, Stakes(), ask_runs=twice, double=double)
    rng = random.Random(1)
    while not h.done:
        legal = h.legal()
        if choose_cards(h, rng):
            continue
        if h.waiting:
            h.choose_runs(2) if h.waiting == "runs" else h.deal_next()
        elif legal["draw"]:
            h.act(h.to_act, "draw", cards=list(drawable(legal)))
        elif twice and legal["raise"]:
            h.act(h.to_act, legal["raise"]["kind"], legal["raise"]["max"])
        elif fold and legal["check"] and h.view(None)["street"] == "flop" and not h.folded:
            h.act(h.to_act, "fold")
        else:
            h.act(h.to_act, "call" if legal["call"] else "check")
    return [e["of"] for e in h.log if e["type"] == "reshuffle"]


@pytest.mark.parametrize("game", [g for g in READY if any(s[3] is True for s in GAMES[g]["streets"])])
def test_when_the_deck_can_run_out(game):
    """What the page says where the game is picked, for every number of players: with no fewer can it ever happen, and with these it does."""
    assert MOST == 5
    for n in range(2, min(6, SEATS[game]) + 1):
        for double in (False, True) if game in DOUBLE else (False,):
            assert bool(all_draw(game, n, double)) == may_reshuffle(game, n, double), (game, n, double)
        assert bool(all_draw(game, n, twice=True)) == may_reshuffle(game, n, True), (game, n)
    assert set(all_draw(game, min(6, SEATS[game]))) == {"discards"}


def test_what_goes_back_in_is_told():
    assert not any(may_reshuffle(g, 6, True) for g in READY if not any(s[3] is True for s in GAMES[g]["streets"]))
    assert all_draw("sodraw", 6, fold=True) == ["folded", "discards"]  # what was thrown away in this very draw comes last
    t = make(6, games=["sodrawbacc"])
    host(t, "start")
    while t.hand:
        legal = t.hand.legal()
        if not all_pass(t):
            move(t, *(("draw",) if legal["draw"] else ("check" if legal["check"] else "call",)), **({"cards": list(drawable(legal))} if legal["draw"] else {}))
    assert "The deck ran out: discards shuffled back in" in [e["text"] for e in t.view_for(person(t, 0).id, NOW)["log"]]


@pytest.mark.parametrize("game", SISTERS)
def test_a_hand_dealt_with_the_older_rules_is_not_read(game):
    """The server then cancels it and gives the bets back: `_load` in poker/server.py does what is done here."""
    d = Hand.new("h", game, [(1, 100), (2, 100)], 1, Stakes()).dump()
    assert d["v"] == 2 and Hand.load(d).game == game
    with pytest.raises(ValueError, match="older rules"):
        Hand.load(d | {"v": 1})
    assert Hand.new("h", "sohe", [(1, 100), (2, 100)], 1, Stakes()).dump()["v"] == 1
    t = make(3, games=[game])
    host(t, "start")
    move(t, "call")
    state, hand = json.loads(json.dumps(t.dump()))
    with pytest.raises(ValueError, match="older rules"):
        Table.load(state, hand | {"v": 1}, t.clock, NOW)
    t = Table.load(state, None, t.clock, NOW)
    t.void_hand(NOW)
    assert t.hand is None and {p.stack for p in t.people.values()} == {1000} and t.games == [game]


def test_an_older_version_keeps_the_rest_of_the_list():
    t = make(3, games=["nlhe", "sodrawbacc", "auction", "sodraw"])
    state, _ = json.loads(json.dumps(t.dump()))
    assert state["games"] == ["nlhe", "sodraw"] and state["auctions"] == [["nlhe", "auction", "sodraw"], 0]
    assert Table.load(state, None, t.clock, NOW).games == t.games


def test_how_many_play_and_which_have_two_boards():
    assert {g: SEATS[g] for g in SISTERS} == dict.fromkeys(SISTERS, 6)
    assert DOUBLE >= {"sobacc", "sojack"} and not DOUBLE & set(DRAWN)
    for game in DRAWN:
        with pytest.raises(ValueError):
            Hand.new("h", game, [(1, 100), (2, 100)], 1, Stakes(), double=True)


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
        if street == "split":  # one has split before the server starts again, two are out of time
            streets.add(street)
            before, seats = {s: own(t.hand, s) for s in t.hand.seats}, t.hand.to_pass
            if len(seats) == 3:
                move(t, "split", now, person(t, 0), cards=[5, 6])
                assert len(t.hand.to_pass) == 2 and before == {s: own(t.hand, s) for s in t.hand.seats}
                continue
            assert len(seats) == 2 and all(until > now for until in t.passing.values())
            now = max(t.passing.values())
            t.tick(now)
            assert t.hand.view(None)["street"] == "flop" and set(own(t.hand, person(t, 0).seat)[:2]) == set(before[person(t, 0).seat][5:])
            assert all(sorted(own(t.hand, s)) == sorted(before[s]) and set(own(t.hand, s)[:2]) == {before[s][i] for i in usual("split", before[s])} for s in seats)
        elif street == "draw":  # out of time: the server stands pat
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
    assert streets == {"split"} | ({"draw"} if game in DRAWN else set())


@pytest.mark.parametrize("game", DRAWN)
def test_how_the_others_split_and_drew_is_in_nothing_you_are_sent(game):
    """With a draw: neither the picks nor the places of what was thrown away, only how many."""
    for seed in range(15):
        rng = random.Random(seed)
        t = make(4, games=[game])
        host(t, "start")
        while t.hand:
            legal = t.hand.legal()
            if all_pass(t, rng=rng):
                pass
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
    """Every answer is legal, and what is drawn to is never a card for Hold'em."""
    seen = Counter()
    for seed in range(12):
        rng, t = random.Random(seed), make(4, games=[game])
        host(t, "start")
        while t.hand:
            if t.hand.waiting or t.asked:
                break
            p = t._actor() or t.people[next(iter(t.passing))]
            move_ = decide(t.view_for(p.id, NOW), rng)
            legal = t.hand.legal()
            if move_["action"] == "draw":
                assert set(move_["cards"]) <= set(drawable(legal))
            seen[move_["action"]] += 1
            move(t, move_.pop("action"), who=p, **move_)
    assert game in DRAWN or not seen["draw"]
    enough(seen["split"] and (seen["draw"] or game not in DRAWN), seen)
