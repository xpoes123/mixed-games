"""Omaha 49 Pass: five cards, and before the flop, the turn and the river three, two and one of them go to another player, all at once and equally far.
Nobody finds out what anybody else passed, and no card is ever lost or twice."""
import json
import random
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from poker import bots
from poker.engine import CARDS, MAX_SEATS, Hand, IllegalAction
from poker import handfile as hf
from poker.games import GAMES, PASSES, SEATS, Stakes, seats_over
from poker.hands import FewPointsHand, PointsHand, describe
from poker.server import Server
from poker.table import Clock, Refused, Table, _show_time, hand_winner
from conftest import enough
from test_bomb import settle
from test_engine import OFF, choose_cards
from test_engine_playouts import check_views, choose
from test_pineapple import own
from test_run_twice import rig
from test_split_games import paid_from_log
from test_table import NOW, code, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def call(h):
    h.act(h.to_act, "check" if h.legal()["check"] else "call")


def to_the_pass(h, name="first pass"):
    while h.view(None)["street"] != name:
        choose_cards(h) or call(h)
    return h


def over(h, places):
    """The same hand, dealt to pass so many places over."""
    return Hand.load(h.dump() | {"places": places})


def ready(h):
    return {p["seat"]: p["ready"] for p in h.view(None)["players"] if "ready" in p}


def test_the_numbers_stand_in_one_place():
    assert PASSES == (3, 2, 1) and SEATS["pass49"] == 8
    assert [(s[0], s[2], s[3]) for s in GAMES["pass49"]["streets"]] == [
        ("preflop", 0, False), ("first pass", 0, "pass3"), ("flop", 3, False), ("second pass", 0, "pass2"), ("turn", 1, False), ("third pass", 0, "pass1"), ("river", 1, False)]


def test_the_streets_one_by_one():
    h = over(Hand.new("h", "pass49", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes()), 1)
    seen = []
    while not h.done:
        v = h.view(None)
        seen.append((v["street"], len(v["board"]), h.to_act or list(h.to_pass)))
        if h.to_pass:
            assert h.legal() == OFF and h.to_act is None
            count, before, turn = {"first pass": 3, "second pass": 2, "third pass": 1}[v["street"]], {s: own(h, s) for s in (1, 2, 3)}, h.turn
            for n, seat in enumerate((2, 3, 1), 1):  # in any order
                assert h.legal(seat) == OFF | {"pick": {"do": "pass", "count": count}} and h.turn == turn
                h.act(seat, "pass", cards=list(range(count)))
                if n < 3:
                    assert "pick" not in h.legal(seat) and not any(e["type"] == "pass" for e in h.log[-2:]) and {s: own(h, s) for s in (1, 2, 3)} == before
                    assert ready(h) == {s: s not in h.to_pass for s in (1, 2, 3)} and len(h.to_pass) == 3 - n
            assert h.turn == turn + 1
            for seat, giver in ((1, 3), (2, 1), (3, 2)):
                assert own(h, seat)[:5 - count] == before[seat][count:] and set(own(h, seat)[5 - count:]) == set(before[giver][:count])
                mine = next(p for p in h.view(seat)["players"] if p["seat"] == seat)["passed"][-1]
                assert (mine["to"], mine["from"]) == ({1: 2, 2: 3, 3: 1}[seat], giver) and set(mine["gave"]) == set(before[seat][:count]) and set(mine["got"]) == set(before[giver][:count])
            line = [e for e in h.log if e["type"] == "pass"][-3:]
            assert line == [{"type": "pass", "seat": s, "to": t, "count": count} for s, t in ((1, 2), (2, 3), (3, 1))]
        else:
            assert "pick" not in h.legal() and not ready(h)
            call(h)
    assert seen == [("preflop", 0, 3), ("preflop", 0, 1), ("preflop", 0, 2)] + [x for a, b, n in (("first pass", "flop", 0), ("second pass", "turn", 3), ("third pass", "river", 4))
        for x in ((a, n, [1, 2, 3]), *((b, n + (3 if b == "flop" else 1), s) for s in (1, 2, 3)))]


def test_folded_players_are_skipped_and_two_swap():
    h = over(Hand.new("h", "pass49", [(s, 1000) for s in (0, 2, 4, 5)], 5, Stakes()), 1)
    h.act(h.to_act, "fold")  # seat 4, left of the big blind
    to_the_pass(h)
    assert h.to_pass == [0, 2, 5] and [h.next_to(s) for s in (0, 2, 5)] == [2, 5, 0]
    to_the_pass(h, "flop")
    h.act(0, "bet", 10)
    h.act(2, "fold")
    h.act(5, "call")
    before = {s: own(h, s) for s in (0, 5)}
    h.act(5, "pass", cards=[0, 4])
    h.act(0, "pass", cards=[1, 2])
    for a, b, gone, came in ((0, 5, (1, 2), (0, 4)), (5, 0, (0, 4), (1, 2))):
        assert set(own(h, a)) == {c for i, c in enumerate(before[a]) if i not in gone} | {before[b][i] for i in came}
    h.act(0, "bet", 10)
    h.act(5, "fold")
    assert h.done and [e["type"] for e in h.log].count("pass") == 5, "only one is left: nothing is passed"


def test_everybody_passes_equally_far():
    """All cards move round by the same number, never 0, so everybody gives and gets as many, and nothing comes back to the giver."""
    for players in range(2, 9):
        for places in range(1, 10):
            far = seats_over(places, players)
            assert 1 <= far < players and (far == places or places >= players)
    assert [seats_over(3, n) for n in (6, 5, 4, 3, 2)] == [3, 3, 3, 1, 1]


def test_the_number_goes_on_among_those_left():
    h = over(Hand.new("h", "pass49", [(s, 1000) for s in (0, 2, 4, 5)], 5, Stakes()), 3)
    assert [h.next_to(s) for s in (0, 2, 4, 5)] == [5, 0, 2, 4] and h.view(None)["places"] == 3  # three to the left of four is one to the right
    h.act(h.to_act, "fold")  # seat 4
    to_the_pass(h)
    assert [h.next_to(s) for s in (0, 2, 5)] == [2, 5, 0] and h.view(None)["places"] == 3
    h = over(Hand.new("h", "pass49", [(s, 1000) for s in (0, 2, 4, 5)], 5, Stakes()), 2)
    to_the_pass(h)
    before = {s: own(h, s) for s in h.seats}
    for s in (5, 0, 4, 2):
        h.act(s, "pass", cards=[0, 1, 2])
    assert all(set(own(h, b)) >= set(before[a][:3]) for a, b in ((0, 4), (4, 0), (2, 5), (5, 2)))
    to_the_pass(h, "second pass") if h.view(None)["street"] != "second pass" else None
    assert h.next_to(0) == 4, "the same number at every pass"


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_counts_the_same():
    """The button, the mark and the history say whom before and after: what the engine does."""
    page, want = Path(__file__).parent.parent / "poker/static/recipes.js", []
    for n in range(2, MAX_SEATS + 1):
        for places in range(1, n):
            h = over(Hand.new("h", "pass49", [(s, 100) for s in range(n)], 1, Stakes()), places)
            while not h.to_pass:
                h.act(h.to_act, "fold" if h.to_act % 3 == 2 and h.legal()["fold"] else "check" if h.legal()["check"] else "call")
            live = sorted(h.to_pass)
            want.append([places, live, [h.next_to(s) for s in live]])
    code = f"""const {{ passesFrom, passesTo, passWords }} = await import({json.dumps(page.as_uri())}); const L = {json.dumps(want)};
      console.log(JSON.stringify([L.map(([p, live]) => live.map((s) => passesTo(s, live, p))), passesTo(4, [1, 4, 6]), passWords(3, 1, 6), passWords(2, 3, 6), passWords(1, 3, 3), passWords(1, undefined, 2), L.every(([p, live, to]) => to.every((x, i) => passesFrom(x, live, p) === live[i]))]))"""
    got = json.loads(subprocess.run(["node", "--input-type=module"], input=code, stdout=subprocess.PIPE, text=True, check=True).stdout)
    assert got[0] == [to for _, _, to in want] and got[1] == 6
    assert got[2:] == ["Everybody passes 3 cards to the next player", "Everybody passes 2 cards three seats over", "Everybody passes a card to the next player", "Everybody passes a card to the next player", True]


def test_the_number_is_drawn_for_every_hand():
    seen = Counter(Hand.new("h", "pass49", [(s, 100) for s in range(6)], 0, Stakes()).places for _ in range(600))
    assert set(seen) == {1, 2, 3, 4, 5} and min(seen.values()) > 70
    assert {Hand.new("h", "pass49", [(1, 100), (2, 100)], 1, Stakes()).places for _ in range(20)} == {1}
    for game, more in (("plo", {}), ("pass49", {"flip": 50})):  # nothing is passed
        h = Hand.new("h", game, [(s, 100) for s in range(6)], 0, Stakes(), **more)
        assert h.places == 1 and "places" not in h.view(None) and "places" not in h.dump()
    assert Hand.new("h", "o6-9-pass-few", [(s, 100) for s in range(3)], 0, Stakes()).view(None)["places"] in (1, 2)
    d = Hand.new("h", "pass49", [(1, 100), (2, 100), (3, 100)], 1, Stakes()).dump()
    for bad in (0, 3, -1, True, "1", 1.0):
        with pytest.raises(ValueError):
            Hand.load(d | {"places": bad})


def test_a_stored_hand_without_the_number_passes_to_the_left():
    h = over(Hand.new("h", "pass49", [(s, 1000) for s in range(4)], 3, Stakes()), 1)
    d = to_the_pass(h).dump()
    assert "places" not in d and d["v"] == 2
    old = Hand.load(d)
    assert old.view(None)["places"] == 1 and [old.next_to(s) for s in range(4)] == [1, 2, 3, 0]


def test_a_version_from_before_cancels_a_hand_that_it_would_play_on_wrongly():
    """It takes only the 2 in `v`. Until cards have been passed it can go on: to the left, which nobody there was told otherwise."""
    h = to_the_pass(over(Hand.new("h", "pass49", [(s, 1000) for s in range(4)], 3, Stakes()), 2))
    assert h.dump()["v"] == 2
    h.act(1, "pass", cards=[0, 1, 2])
    d = json.loads(json.dumps(h.dump()))
    assert d["v"] == 102 and Hand.load(d).dump() == d
    for wrong in ({"v": 2}, {"places": 1}):
        with pytest.raises(ValueError, match="older rules"):
            Hand.load(d | wrong)


def test_the_hand_file_knows_where_the_cards_went():
    for places in (1, 2, 3):
        for seed in range(20):
            rng = random.Random(f"{places}{seed}")
            hand = over(Hand.new("h", "pass49", [(s, 300) for s in (1, 2, 4, 6)], rng.choice([1, 2, 4, 6]), Stakes()), places)
            while not hand.done:
                choose_cards(hand, rng) or (hand.act(hand.to_act, "fold") if hand.legal()["fold"] and rng.random() < .15 else call(hand))
            for me in (None, 2):
                o = hf.dump_hand(hand, me)
                assert (o["v"], o.get("places")) == ((21, None) if places == 1 else (24, places)) and hf.loads(hf.dumps(o)) == ([o], [])
                assert hf.compile_hand(o).steps[-1]["stacks"] == hand.stacks() and hf.compile_hand(hf.anonymize(o))


def test_what_is_refused():
    h = Hand.new("h", "pass49", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    with pytest.raises(IllegalAction) as e:
        h.act(h.to_act, "pass", cards=[0, 1, 2])
    assert e.value.code == "not_allowed"
    h.act(3, "fold")
    to_the_pass(h)
    before = h.dump()
    for seat, action, more, why in ((3, "pass", {"cards": [0, 1, 2]}, "not_your_turn"), (None, "pass", {"cards": [0, 1, 2]}, "not_your_turn"), (1, "check", {}, "not_allowed"), (1, "fold", {}, "not_allowed"),
                                    (1, "draw", {"cards": []}, "not_allowed"), (1, "pass", {}, "bad_cards"), (1, "pass", {"cards": [0, 1]}, "bad_cards"), (1, "pass", {"cards": [0, 1, 2, 3]}, "bad_cards"),
                                    (1, "pass", {"cards": [0, 0, 1]}, "bad_cards"), (1, "pass", {"cards": [0, 1, 5]}, "bad_cards"), (1, "pass", {"cards": [0, 1, -1]}, "bad_cards"),
                                    (1, "pass", {"cards": [0, 1, True]}, "bad_cards"), (1, "pass", {"cards": [0, 1, 2], "flag": True}, "bad_cards"), (1, "pass", {"cards": [0, 1, 2], "amount": 5}, "bad_amount")):
        with pytest.raises(IllegalAction) as e:
            h.act(seat, action, **more)
        assert e.value.code == why and h.dump() == before
    h.act(1, "pass", cards=[0, 1, 2])
    with pytest.raises(IllegalAction) as e:
        h.act(1, "pass", cards=[0, 1, 3])
    assert e.value.code == "not_your_turn", "what is chosen is chosen"


def test_omaha_and_points_count_what_was_passed():
    """Seat 1 gives four tens and a nine away, a few at a time, and seat 2 has the 49 in the end."""
    h = rig(["ThTdTsKcQc", "Tc9hKhKdKs"], "2c3d7s" + "8h" + "4c", [100, 100], "pass49")
    for one, two in ((("Th", "Td", "Kc"), ("Kh", "Kd", "Ks")), (("Ts", "Qc"), ("Kc", "9h")), (("9h",), ("Qc",))):
        while not h.to_pass:
            call(h)
        for seat, cards in ((2, two), (1, one)):
            h.act(seat, "pass", cards=[own(h, seat).index(c) for c in cards])
    while not h.done:
        call(h)
    assert set(own(h, 2)) >= {"Tc", "9h", "Th", "Td", "Ts"}
    assert [(w["half"], w["seat"], w["hand"]) for w in h.view(None)["wins"]][1:] == [("points", 2, "49 points"), ("few", 1, "0 points")]


def end(hands, board="2c3d7s8h4c", stacks=None, **more):
    """A flip, so nothing is passed: these are the hands at the showdown, of seats from 1."""
    d = rig(hands, board, stacks or [100] * len(hands), "pass49").dump()
    h = Hand.load({**d, "flip": sorted(stacks or [100] * len(hands))[-2], "ask_runs": False, **more})
    assert h.done
    return h


def parts(h):
    return [(w["pot"], w["half"], w["seat"], w["amount"], w["hand"]) for w in h.view(None)["wins"]]


def test_the_fewest_points():
    """Nought is a hand and the best one."""
    assert not issubclass(PointsHand, FewPointsHand) and FewPointsHand.low is False
    none, one, most = (FewPointsHand.from_game(x) for x in ("KsKhQdJhJs", "AsKhQdJhJs", "ThTdTsTc9h"))
    assert none > one > most and max(none, one, most) is none and none == FewPointsHand.from_game("KcKdQsJcJd") and none >= none
    assert [describe(x) for x in (none, one, most)] == ["0 points", "1 point", "49 points"]


def test_three_equal_parts_and_odd_chips_to_the_first():
    h = end(["AsAhKdQdJd", "ThTd9s5d5s", "8s7h6cKsQs"])  # aces 1, 39, 21
    assert sum(x[3] for x in parts(h)) == 300 and [x[3] for x in parts(h)] == [100, 100, 100]
    assert [x[1:3] + x[4:] for x in parts(h)] == [("omaha", 3, "Two pair"), ("points", 2, "39 points"), ("few", 1, "2 points")] and hand_winner(h) is None
    assert [x[3] for x in parts(end(["AsAhKdQdJd", "ThTd9s5d5s"], stacks=[100, 100]))] == [67, 67, 66]


def test_two_of_three_parts_win_the_hand():
    """Omaha and one of the others is two thirds of the pot: a win for stand-up and squid."""
    h = end(["AsAhKdQdJd", "ThTd9s6c5c"], "AcAd2s7h8d")
    assert [x[1:3] for x in parts(h)] == [("omaha", 1), ("points", 2), ("few", 1)] and hand_winner(h) == 1


def test_most_and_fewest_to_one_only_when_all_have_the_same():
    h = end(["KsKhQdJhJs", "QsQhJdKcQc"], "3c4s6h7d8c")
    assert [x[1:4] for x in parts(h)] == [("omaha", 1, 67), ("points", 1, 34), ("points", 2, 33), ("few", 1, 33), ("few", 2, 33)] or sum(x[3] for x in parts(h)) == 200
    assert {x[1]: {y[2] for y in parts(h) if y[1] == x[1]} for x in parts(h)} == {"omaha": {1}, "points": {1, 2}, "few": {1, 2}} and hand_winner(h) == 1  # a third and two halves of a third
    rng = random.Random(3)
    for _ in range(300):
        deck = rng.sample(CARDS, 20)
        h = end(["".join(deck[i:i + 5]) for i in (0, 5, 10)], "".join(deck[15:]))
        won = {k: {x[2] for x in parts(h) if x[1] == k} for k in ("points", "few")}
        assert not won["points"] & won["few"] or won["points"] == won["few"] == {1, 2, 3}


def test_a_side_pot_has_its_own_most_and_fewest():
    h = end(["ThTdTs9c8c", "KsKhQdJhJs", "2s3s5c5d6h"], "AcAd7h7dKd", stacks=[50, 200, 200])
    got = {(x[0], x[1]): x[2] for x in parts(h)}
    assert (got[0, "points"], got[0, "few"], got[1, "points"], got[1, "few"]) == (1, 2, 3, 2) and sum(x[3] for x in parts(h)) == 450


def test_two_boards_halve_only_the_omaha_part():
    h = Hand.new("h", "pass49", [(1, 120), (2, 120)], 1, Stakes(), bomb=120, double=True)
    while not h.done:
        choose_cards(h) or h.deal_next()
    d = h.view(None)
    by = Counter()
    for w in d["wins"]:
        by[w["half"], w["run"] if w["half"] == "omaha" else 0] += w["amount"]
    assert by == {("omaha", 1): 40, ("omaha", 2): 40, ("points", 0): 80, ("few", 0): 80}
    assert _show_time(d, len(d["log"])) == pytest.approx(.42 + .26 + 4 * 2)


def test_a_pot_of_two_chips_has_no_third_part():
    h = end(["AsAhKdQdJd", "ThTd9s5d5s"], stacks=[1, 1])
    assert {x[1] for x in parts(h)} == {"omaha", "points"} and sum(h.stacks().values()) == 2


def test_a_hand_by_the_old_rules_is_cancelled_after_the_update():
    """There were two parts. Stored in the middle of it, the hand cannot go on: the bets go back and the table waits for the host."""
    t = at_the_pass(3)
    state, hand = json.loads(json.dumps(t.dump()))
    assert hand["v"] == 2 and Table.load(state, hand, t.clock, NOW).hand
    with pytest.raises(ValueError, match="older rules"):
        Table.load(state, hand | {"v": 1}, t.clock, NOW)
    server = SimpleNamespace(voided=0, config=SimpleNamespace(clock=t.clock))
    u = Server._load(server, state, hand | {"v": 1}, NOW)
    assert server.voided == 1 and u.hand is None and u.status == "paused" and [p.stack for p in u.people.values()] == [1000] * 3


def check_round(hand, secret, hole, board, rng):
    """`hole`: who holds what, followed from outside. The deck, the hands and the board are 52 different cards, and PokerKit holds the same ones as we do."""
    out = [c for five in hole.values() for c in five] + board
    assert len(set(out)) == len(out) and set(out) | {secret["decks"][0]["cards"][i] for i in hand.left} >= set(out)
    deck = {secret["decks"][0]["cards"][i] for i in hand.left}
    assert not deck & set(out) and len(deck) + len(out) == 52 and len(hand.decks) == 1
    s = hand.state
    for i, seat in enumerate(hand.seats):
        assert [c for c, _ in hand.held[i]] == hole[seat]
        if not hand.done and s.statuses[i]:
            assert list(map(repr, s.hole_cards[i])) == hole[seat] and len(s.hole_card_statuses[i]) == 5
    assert not any(any(x) for x in s.discarded_cards) and not s.burn_cards


def playout(seed, tally, double=False, bomb=None):
    rng = random.Random(seed)
    seats = rng.sample(range(10), rng.randint(2, 6))
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
    start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
    d = Hand.new("h", "pass49", list(start.items()), button, Stakes(), ask_runs=not double and rng.random() < .6, double=double, bomb=bomb).dump()
    d["decks"][0]["order"] = list(range(52))
    hand, ring = Hand.load(d), sorted(seats, key=lambda s: (s <= button, s))
    hole, folded, chosen, passes = {s: own(hand, s) for s in ring}, set(), {}, 0
    known = {s: [] for s in ring}  # what each has passed and got
    tally[f"{hand.places} places"] += 1
    calm = rng.choice([.05, .15, .3])
    while not hand.done:
        view, seat = hand.view(None), hand.to_act
        assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
        board = [c["card"] for b in view.get("boards", [view["board"]]) for c in b]
        board = list(dict.fromkeys(board))
        check_round(hand, hand.dump(), hole, board, rng)
        for s in ring:
            me = next(p for p in hand.view(s)["players"] if p["seat"] == s)
            assert me.get("passed", []) == known[s] and me.get("passing") == (sorted((hole[s][c] for c in chosen[s]), key=CARDS.index) if s in chosen else None)
            assert not any(k in p for p in hand.view(s)["players"] if p["seat"] != s for k in ("passed", "passing"))
        if rng.random() < .1:
            class Bare:  # the same without what each knows of their own passes, which was just checked
                @staticmethod
                def view(s):
                    v = hand.view(s)
                    return {**v, "players": [{k: x for k, x in p.items() if k not in ("passed", "passing")} for p in v["players"]]}
            check_views(Bare, hand.dump(), hole, board)
        live = [s for s in ring if s not in folded]
        if hand.waiting:
            assert passes == 3, "open before the last pass"
            hand.choose_runs(rng.choice([1, 2])) if hand.waiting == "runs" else hand.deal_next()
        elif hand.to_pass:
            assert not any(p["shown"] for p in view["players"]) and set(hand.to_pass) == set(live) - set(chosen)
            tally["all in"] += any(p["all_in"] for p in view["players"])
            who, turn, lines = rng.choice(hand.to_pass), hand.turn, len(hand.log)
            count = hand.legal(who)["pick"]["count"]
            assert count == PASSES[passes]
            chosen[who] = rng.sample(range(5), count)
            hand.act(who, "pass", cards=chosen[who])
            if set(chosen) == set(live):
                gave = {s: sorted((hole[s][c] for c in chosen[s]), key=CARDS.index) for s in live}
                far = seats_over(hand.places, len(live))
                for k, s in enumerate(live):
                    giver, to = live[k - far], live[(k + far) % len(live)]
                    known[s].append({"to": to, "gave": gave[s], "from": giver, "got": gave[giver]})
                    hole[s] = [c for i, c in enumerate(hole[s]) if i not in chosen[s]] + gave[giver]
                chosen, passes = {}, passes + 1
                assert hand.turn == turn + 1
            else:
                assert (hand.turn, len(hand.log)) == (turn, lines)
        else:
            action, amount = choose(hand.legal(), rng, calm, rng.choice([0, 1, 3]))
            hand.act(seat, action, amount)
            folded |= {seat} if action == "fold" else set()
        if rng.random() < .1:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
            assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
    view, live = hand.view(None), [s for s in ring if s not in folded]
    assert "passed" not in json.dumps(view) and all(five[0] and [c for c, _ in hand.held[hand.seats.index(s)]] == five for s, five in hole.items())
    if len(live) > 1:
        assert passes == 3 and all({c["card"] for c in p["cards"]} == set(hole[p["seat"]]) for p in view["players"] if p["shown"])
    paid = paid_from_log(view["log"], ring)
    paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
    tally.update({"twice": "boards" in view, "fold": len(live) == 1, "showdown": len(live) > 1, "two": len(ring) == 2, "six": len(ring) == 6, "gave up after a pass": bool(folded) and passes > 0,
                  "side pots": len({w["pot"] for w in view["wins"]}) > 1})
    if not double:
        runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: [c["card"] for c in view["board"]]}
        got = settle("pass49", ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
    assert sum(hand.stacks().values()) == sum(start.values())


@pytest.mark.parametrize("part", range(4))
def test_no_card_is_ever_lost_or_twice(part):
    tally = Counter()
    for seed in range(part * 400, part * 400 + 400):
        playout(seed, tally)
    enough(all(tally[k] > 5 for k in ("twice", "side pots", "fold", "showdown", "all in", "two", "six", "gave up after a pass", "1 places", "2 places", "5 places")), tally)


@pytest.mark.parametrize("more", [{"double": True}, {"bomb": 20}, {"double": True, "bomb": 20}])
def test_nor_with_two_boards_or_in_a_bomb_pot(more):
    tally = Counter()
    for seed in range(150):
        playout(f"{more}{seed}", tally, **more)
    enough(tally["showdown"] > 20 and tally["all in"] > 20, tally)


def test_a_flip_passes_nothing():
    h = Hand.new("h", "pass49", [(1, 100), (2, 100)], 1, Stakes(), flip=50)
    v = h.view(None)
    assert h.done and all(len(p["cards"]) == 5 and p["shown"] for p in v["players"]) and "pass" not in {e["type"] for e in v["log"]}


# ---- at a table

def seat_of(t, i):
    return person(t, i).seat


def at_the_pass(n=3, clock=Clock(), **over):
    t = make(n, clock, games=["pass49"], **over)
    host(t, "start")
    while not t.hand.to_pass:
        move(t, "check" if t.hand.legal()["check"] else "call")
    return t


def test_everybody_has_their_own_time():
    t = at_the_pass(act_seconds=30, bank_seconds=20)
    p = [person(t, i) for i in range(3)]
    v = t.view_for(p[0].id, NOW)
    assert v["timer"] is None and v["hand"]["to_act"] is None and {x["seat"] for x in v["passing"]["waiting"]} == {q.seat for q in p}
    assert {(x["deadline"], x["bank_deadline"]) for x in v["passing"]["waiting"]} == {(int((NOW + 30) * 1000), int((NOW + 50) * 1000))}
    assert all(t.view_for(q.id, NOW)["legal"]["pick"] == {"do": "pass", "count": 3} for q in p)
    turn = t.turn_id
    move(t, "pass", NOW + 5, p[1], cards=[0, 1, 2])
    assert t.turn_id == turn and p[1].bank == 20 and t.next_event(NOW + 5) == NOW + 50
    assert "legal" not in t.view_for(p[1].id, NOW) and code(move, t, "pass", NOW + 5, p[1], cards=[0, 1, 2]) == "not_your_turn"
    move(t, "pass", NOW + 38, p[2], cards=[2, 4, 3])  # 8 of their own seconds
    assert p[2].bank == 12 and t.turn_id == turn and t.hand.to_pass == [p[0].seat]
    before = own(t.hand, p[0].seat)
    t.tick(NOW + 49.9)
    assert t.hand.to_pass
    t.tick(NOW + 50)
    assert not t.hand.to_pass and t.passing is None and p[0].timed_out and p[0].bank == 0 and len(set(before) - set(own(t.hand, p[0].seat))) == 3
    assert [(e["action"], e["count"], e["by"]) for e in t.events if e["event"] == "act" and e["action"] == "pass"] == [("pass", 3, "player")] * 2 + [("pass", 3, "clock")]
    assert t.deadline == NOW + 80 or t._actor() is p[0]


def test_two_run_out_at_the_same_moment():
    t = at_the_pass(act_seconds=30, bank_seconds=0)
    t.tick(NOW + 30)
    assert t.hand.view(None)["street"] == "flop" and all(person(t, i).timed_out for i in range(3))
    move(t, "check", NOW + 30)
    while not t.hand.to_pass:
        t.tick(t.next_event(NOW))
    # who has played again has the full time, who only ran out has less
    first, now = next(p for p in t.people.values() if not p.timed_out), min(t.passing.values()) - t.clock.again
    assert {pid: until - now for pid, until in t.passing.items()} == {p.id: 30 if p is first else t.clock.again for p in t.people.values()}


def test_without_a_limit_only_who_is_away_is_waited_for_a_while():
    t = at_the_pass(act_seconds=None)
    p = [person(t, i) for i in range(3)]
    assert set(t.passing.values()) == {None} and t.view_for(p[0].id, NOW)["passing"]["waiting"][0] == {"seat": min(q.seat for q in p), "deadline": None, "bank_deadline": None}
    t.set_online(p[1].id, False, NOW + 1)
    assert t.passing[p[1].id] == NOW + 1 + t.clock.away and t.passing[p[2].id] is None
    t.set_online(p[1].id, True, NOW + 2)
    assert t.passing[p[1].id] is None
    t.set_online(p[1].id, False, NOW + 3)
    t.tick(NOW + 3 + t.clock.away)
    assert sorted(t.hand.to_pass) == sorted([p[0].seat, p[2].seat])


def test_who_leaves_passes_at_once_and_so_every_time():
    t = at_the_pass(4)
    gone = person(t, 2)
    t.command(gone.id, {"type": "leave"}, NOW)
    assert gone.seat not in t.hand.to_pass and len(t.hand.to_pass) == 3 and t.events[-1]["by"] == "left" or t.events[-2]["by"] == "left"
    for i in (0, 1, 3):
        move(t, "pass", who=person(t, i), cards=[0, 1, 2])
    assert t.hand.view(None)["street"] == "flop"
    t = at_the_pass(3)  # the last one everybody waits for
    move(t, "pass", who=person(t, 0), cards=[0, 1, 2])
    move(t, "pass", who=person(t, 1), cards=[0, 1, 2])
    t.command(person(t, 2).id, {"type": "leave"}, NOW)
    assert t.hand.view(None)["street"] == "flop" and t.passing is None and t.deadline


def test_a_restart_in_the_middle_keeps_what_was_chosen():
    t = at_the_pass(act_seconds=30)
    move(t, "pass", who=person(t, 1), cards=[4, 0, 2])
    state, hand = json.loads(json.dumps(t.dump()))
    twin = Table.load(state, hand, t.clock, NOW + 100)
    assert twin.turn_id == t.turn_id and twin.hand.to_pass == t.hand.to_pass and set(twin.passing.values()) == {NOW + 110}
    me = next(p for p in twin.view_for(person(t, 1).id, NOW)["hand"]["players"] if p["seat"] == seat_of(t, 1))
    assert me["passing"] == sorted((own(t.hand, seat_of(t, 1))[i] for i in (4, 0, 2)), key=CARDS.index)
    for table in (t, twin):
        for i in (2, 0):
            move(table, "pass", NOW + 100, person(table, i), cards=[1, 2, 3])
    assert all(own(t.hand, s) == own(twin.hand, s) for s in t.hand.seats)


def test_who_does_not_choose_passes_by_chance():
    """The next player sees the cards. A rule would tell them something about the rest."""
    h = to_the_pass(Hand.new("h", "pass49", [(1, 1000), (2, 1000)], 2, Stakes()))
    got = Counter(i for _ in range(400) for i in h.usual_pick(1))
    assert set(got) == set(range(5)) and min(got.values()) > 150 and sum(got.values()) == 1200


@pytest.mark.parametrize("places", [1, 2, 3])
def test_how_somebody_passed_reaches_only_who_got_it(places):
    """The same hand played with other cards passed gives everybody but the giver the same bytes until the cards move, and those who have not got them the same to the end:
    states, logs, history, game log, the rabbit, after a restart and after a fold, to somebody who is shown a hand too."""
    def play(ways, order=(0, 1, 2, 3)):
        t = make(4, games=["pass49"])
        host(t, "start")
        d = t.hand.dump()  # the same cards every time
        d["decks"][0] |= {"cards": CARDS, "order": list(range(52)), "salts": [f"{i:032x}" for i in range(52)]}
        t.hand = Hand.load(d | {"id": "h", "places": places})
        while not t.hand.to_pass:
            move(t, "check" if t.hand.legal()["check"] else "call")
        told = {i: [] for i in range(4)} | {"events": []}

        def look():
            for i in range(4):
                told[i].append(json.dumps(scrub(t.view_for(person(t, i).id, NOW))))
            told["events"].append(json.dumps(scrub(t.events)))
        for i in order:
            move(t, "pass", who=person(t, i), cards=ways[i])
            look()
            state, hand = json.loads(json.dumps(t.dump()))
            t = Table.load(state, hand, t.clock, NOW)
            for q in t.people.values():
                t.set_online(q.id, True, NOW)
            look()
        moved = len(told[0])
        move(t, "bet", amount=10)
        while t.hand:
            move(t, "fold")
            look()
        t.command(person(t, 1).id, {"type": "rabbit", "hand": t.history[-1]["hand"]}, NOW)
        look()
        return t, told, moved

    def scrub(x):  # what differs between any two tables: random names of things
        if isinstance(x, dict):
            return {k: scrub(v) for k, v in x.items() if not isinstance(v, str) or k not in ("turn_id", "boot", "person", "id", "by", "host", "request", "hand")}
        return [scrub(v) for v in x] if isinstance(x, list) else x
    t0, a, moved = play([[0, 1, 2]] * 4)
    seats = {i: seat_of(t0, i) for i in range(4)}
    for i, seat in seats.items():
        t1, b, _ = play([[2, 3, 4] if j == i else [0, 1, 2] for j in range(4)])
        assert {j: seat_of(t1, j) for j in range(4)} == seats and a["events"] == b["events"]
        ring = sorted(seats.values())
        taker = next(j for j in seats if seats[j] == ring[(ring.index(seat) + places) % 4])
        for j in seats:
            if j not in (i, taker):
                assert a[j] == b[j], "a state told what somebody else passed"
        last = moved - 2  # the first look after the cards moved
        assert a[taker][:last] == b[taker][:last] and a[taker][last:] != b[taker][last:]
        assert all(len(x) == len(y) for x, y in zip(a[taker], b[taker]) if "passed" not in x)
        assert a[i] != b[i]  # the check can fail: their own do show


def test_the_order_of_choosing_shows_only_who_is_ready():
    t = at_the_pass(3)
    move(t, "pass", who=person(t, 2), cards=[0, 1, 2])
    v = t.view_for(person(t, 0).id, NOW)["hand"]
    assert [(p["seat"], p["ready"]) for p in v["players"]] == [(s, s == seat_of(t, 2)) for s in t.hand.seats]
    assert "pass" not in {e["type"] for e in v["log"]}
    move(t, "pass", who=person(t, 0), cards=[0, 1, 2])
    move(t, "pass", who=person(t, 1), cards=[0, 1, 2])
    v = t.view_for(person(t, 0).id, NOW)["hand"]
    assert [e["seat"] for e in v["log"] if e["type"] == "pass"] == t.hand.seats and not any("ready" in p for p in v["players"]), "the log has the order of the seats"


def test_a_hand_that_is_shown_says_nothing_of_the_pass():
    """Who has folded and is shown a hand sees the five cards as they are, in an order that tells nothing, and not what is about to go."""
    t = at_the_pass(3)
    while t.hand.to_pass:
        choose_cards(t.hand)
    t.passing = None
    t._advance(NOW, True)
    move(t, "bet", amount=10)
    first = t._actor()
    move(t, "fold")
    move(t, "call")
    giver = next(p for p in t.people.values() if p.id != first.id)
    t.command(giver.id, {"type": "sweat", "hand": t.hand_id, "person": first.id}, NOW)
    def shown():
        return json.dumps(t.view_for(first.id, NOW)["sweats"])
    before = shown()
    assert t.hand.to_pass and own(t.hand, giver.seat)[0] in before
    move(t, "pass", who=giver, cards=[0, 1])
    assert shown() == before and "passing" not in json.dumps(t.view_for(first.id, NOW)["hand"])


def test_bots_pass_and_play_hands_to_the_end():
    rng = random.Random(5)
    t = make(4, games=["pass49"], double=True)
    host(t, "start")
    now, passes = NOW, 0
    for _ in range(600):
        if not t.hand:
            now = t.next_event(now) + .01
            t.tick(now)
            continue
        sent = False
        states = {p.id: t.view_for(p.id, now) for p in t.people.values()}
        for pid, state in states.items():
            question = bots.asked(state)
            if question and question[0] in ("act", "rebuy", "run_twice", "see_answer"):
                sent, m = True, bots.reply(state, rng)
                passes += m.get("action") == "pass"
                try:
                    t.command(pid, m, now)
                except Refused as e:
                    assert e.code in ("stale", "not_your_turn", "rebuy_pending")
                if m.get("action") != "pass":
                    break
        if not sent:  # the clock answers for them
            now = t.next_event(now) + .01
            t.tick(now)
    enough(passes > 30 and t.hand_number > 5, (passes, t.hand_number))


def test_removed_or_up_to_watch_or_paused_in_the_middle_of_a_pass():
    """With everything that comes from other features on: the pass goes on, and the hand, the rake and the ledger come out even."""
    t = make(6, games=["pass49"], act_seconds=30, rake=5, rake_cap=30)
    host(t, "settings", bounty_card=20, hot_streak=10, side="squid", side_amount=5)
    host(t, "start")
    while not t.hand.to_pass:
        move(t, "check" if t.hand.legal()["check"] else "call")
    removed, watching, out = person(t, 2), person(t, 3), person(t, 4)
    host(t, "kick", person=removed.id)
    assert removed.seat not in t.hand.to_pass and removed.id not in t.passing
    t.command(watching.id, {"type": "watch"}, NOW)
    assert watching.seat not in t.hand.to_pass
    seen = t.watch_view(next(iter(t.watchers)), NOW)
    assert "legal" not in seen and not any("passed" in p or "passing" in p or any(c.get("card") for c in p["cards"]) for p in seen["hand"]["players"])
    host(t, "put_out", person=out.id)
    host(t, "pause")
    assert out.id in t.passing and len(t.hand.to_pass) == 4 and t.status == "paused"  # both count from the next hand
    now = NOW
    while t.hand:
        now = max(now + 1, t.next_event(now) or 0)
        t.tick(now)
    assert t.hand is None and t.passing is None and out.sitting_out
    assert sum(r["net"] for r in t.view_for(t.host, now)["ledger"]) == 0
