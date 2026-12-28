"""Run it twice in the engine. Payouts are checked against rules written here, without PokerKit."""
import hashlib
import itertools
import json
import os
import random

import pytest

from poker import engine
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import SEATS, Stakes
from test_engine import OFF, play, player
from test_engine_playouts import best, check_views, choose, rank5

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
PLAYOUTS, CHUNKS = int(os.environ.get("PLAYOUTS", 1300)), 13  # 13 shares no factor with the 7 games
HOLE = {"nlhe": 2, "lhe": 2, "plo": 4, "o8": 4, "plo5": 5, "plo6": 6, "tictac": 4}


@pytest.fixture(autouse=True)
def every_flop_game(monkeypatch):
    monkeypatch.setattr(engine, "READY", list(HOLE))  # limit games are not open yet, but the rules must hold there too
    monkeypatch.setattr(engine, "MAX_SEATS", 9)


def rig(holes, boards, stacks, game="nlhe"):
    """Seats 1..n, button on n. `boards`: the board cards in the order they leave the deck."""
    n = len(holes)
    d = Hand.new("h", game, [(i + 1, s) for i, s in enumerate(stacks)], n, Stakes(), ask_runs=True).dump()
    split = [[h[i:i + 2] for i in range(0, len(h), 2)] for h in holes]
    top = [c for round_ in zip(*split) for c in round_] + [boards[i:i + 2] for i in range(0, len(boards), 2)]
    assert len(set(top)) == len(top)
    d["decks"][0] |= {"cards": top + [c for c in CARDS if c not in top], "order": list(range(52))}
    return Hand.load(d)


def finish(hand):
    while hand.waiting == "deal":
        hand.deal_next()
    assert hand.done
    return hand


def faces(cards):
    return "".join(c["card"] for c in cards)


def boards(hand):
    return [faces(b) for b in hand.view(None)["boards"]]


def won(hand):
    return [(w["run"], w["pot"], w["half"], w["seat"], w["amount"], w["hand"]) for w in hand.view(None)["wins"]]


# ---- the rules again

def high(game, hole, board):
    if game in ("tictac", "tesseract"):
        return best(game, hole, board)
    if game in ("pineapple", "auction") or HOLE.get(game) == 2:
        return max(rank5(c) for c in itertools.combinations(hole + board, 5))
    return max(rank5(a + b) for a in itertools.combinations(hole, 2) for b in itertools.combinations(board, 3))


def low(hole, board):
    """Best eight or better low as sorted ranks, smaller is better. None: no low."""
    lows = []
    for a in itertools.combinations(hole, 2):
        for b in itertools.combinations(board, 3):
            ranks = sorted(("A2345678".find(c[0]) for c in a + b), reverse=True)
            if len(set(ranks)) == 5 and ranks[-1] >= 0:
                lows.append(ranks)
    return min(lows, default=None)


def share(amount, winners):
    return {s: amount // len(winners) + (n < amount % len(winners)) for n, s in enumerate(winners)}


def layers(ring, paid, folded):
    """[[chips, who can win them]], main pot first."""
    pots, last = [], 0
    for level in sorted(set(paid.values()) - {0}):
        amount = sum(min(p, level) - min(p, last) for p in paid.values())
        able = [s for s in ring if s not in folded and paid[s] >= level]
        last = level
        if pots and pots[-1][1] == able:
            pots[-1][0] += amount
        else:
            pots.append([amount, able])
    return pots


def settle(game, ring, paid, folded, hole, two_boards):
    """{(run, pot, seat): chips}. Uncalled chips are off `paid`. Winners are kept in ring order, which gives them their odd chips."""
    out = {}
    for n, (amount, able) in enumerate(layers(ring, paid, folded)):
        for run, part in ((1, (amount + 1) // 2), (2, amount // 2)):
            board = two_boards[run - 1]
            highs = {s: high(game, hole[s], board) for s in able}
            lows = {s: low(hole[s], board) for s in able} if game == "o8" else {}
            best_low = min((x for x in lows.values() if x), default=None)
            up = [s for s in able if highs[s] == max(highs.values())]
            down = [s for s in able if best_low and lows[s] == best_low]
            if not down or up == down:
                shares = [share(part, up)]
            else:
                shares = [share((part + 1) // 2, up), share(part // 2, down)]
            for sh in shares:
                for s, x in sh.items():
                    if x:
                        out[run, n, s] = out.get((run, n, s), 0) + x
    return out


def playout(seed):
    rng = random.Random(seed)
    game = list(HOLE)[seed % 7]
    n = 2 + seed // 7 % (min(9, SEATS[game]) - 1)
    seats = rng.sample(range(1, 10), n)
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 101, 350], [7, 200, 1000]])
    start = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}
    button = rng.choice(seats)
    d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=True).dump()
    pool = CARDS if rng.random() < .7 else [c for c in CARDS if c[0] != "9"]  # more lows and ties
    first = rng.sample(pool, len(pool))
    d["decks"][0]["cards"] = first + [c for c in CARDS if c not in first]
    d["decks"][0]["order"] = list(range(52))
    hand = Hand.load(d)
    size, dealt = HOLE[game], d["decks"][0]["cards"]
    ring = sorted(seats, key=lambda s: (s <= button, s))
    hole = {s: dealt[i:n * size:n] for i, s in enumerate(ring)}
    folded, fold, push = set(), rng.choice([0, .1, .3]), rng.choice([1, 3, 6])
    while hand.to_act is not None:
        seat = hand.to_act
        action, amount = choose(hand.legal(), rng, fold, push)
        hand.act(seat, action, amount)
        if action == "fold":
            folded.add(seat)
    if hand.done:
        view = hand.view(None)
        assert "boards" not in view and hand.waiting is None and all("run" not in x for x in view["wins"] + view["log"])
        return "not asked"

    secret, view = hand.dump(), hand.view(None)
    assert hand.waiting == "runs" and not hand.done and hand.legal() == OFF
    live = [s for s in ring if s not in folded]
    assert len(live) > 1 and {p["seat"] for p in view["players"] if p["shown"]} == set(live)
    assert not any(p["bet"] for p in view["players"]) and sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
    paid = {p["seat"]: start[p["seat"]] - p["stack"] for p in view["players"]}  # the uncalled bet is back already
    assert sorted(paid.values())[-1] == sorted(paid.values())[-2]
    streets = [4, 4, 1] if game == "tictac" else [3, 1, 1]
    most = sum(streets)
    known = [c["card"] for c in view["board"]]
    k, deck = len(known), dealt[n * size:]
    assert known == deck[:k] and k < most
    check_views(hand, secret, hole, known)
    again = Hand.load(json.loads(json.dumps(secret)))
    assert again.dump() == secret and again.waiting == "runs"

    if rng.random() < .2:  # once: the same as if nobody had been asked
        hand.choose_runs(1)
        plain = Hand.load(secret | {"ask_runs": False})
        assert hand.done and "boards" not in hand.view(None)
        a, b = hand.view(None), plain.view(None)
        assert a.pop("turn") == b.pop("turn") + 1 and a == b
        return "once"

    hand.choose_runs(2)
    want = [deck[:most], deck[:k] + deck[most:2 * most - k]]
    steps, twin = [x for i, x in enumerate(streets) if sum(streets[:i]) >= k], None
    for step, due in enumerate(steps + steps):
        if step:
            assert hand.waiting == "deal" and hand.to_act is None and not hand.view(None)["wins"]
            if rng.random() < .3:
                twin = Hand.load(json.loads(json.dumps(hand.dump())))
            hand.deal_next()
            if twin:
                twin.deal_next()
                assert twin.dump() == hand.dump() and twin.view(None) == hand.view(None)
        dealt_1 = k + sum(steps[:step + 1])
        dealt_2 = k + sum(steps[:max(0, step + 1 - len(steps))])
        view = hand.view(None)
        assert [[c["card"] for c in b] for b in view["boards"]] == [want[0][:dealt_1], want[1][:dealt_2]]
        assert view["board"] == view["boards"][0]
        check_views(hand, secret, hole, want[0][:dealt_1] + want[1][k:dealt_2])
    assert hand.done and hand.waiting is None and hand.rest_of_board() == []

    result = settle(game, ring, paid, folded, hole, want)
    got = {}
    for w in view["wins"]:
        key = w["run"], w["pot"], w["seat"]
        got[key] = got.get(key, 0) + w["amount"]
    assert got == result
    assert hand.stacks() == {s: start[s] - paid[s] + sum(x for key, x in result.items() if key[2] == s) for s in ring}
    assert sum(hand.stacks().values()) == sum(start.values())
    assert [{k: e[k] for k in e if k != "type"} for e in view["log"] if e["type"] == "win"] \
        == [{k: w[k] for k in w if k != "hand"} for w in view["wins"]]
    assert [e.get("run") for e in view["log"] if e["type"] == "street"][-2 * len(steps):] == [1] * len(steps) + [2] * len(steps)
    return "side pots" if len({p for _, p, _ in result}) > 1 else "one pot"


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_playouts(chunk):
    ends = dict.fromkeys(["not asked", "once", "side pots", "one pot"], 0)
    for seed in range(chunk, PLAYOUTS, CHUNKS):
        try:
            ends[playout(seed * 7919)] += 1
        except BaseException:
            print("seed", seed * 7919)
            raise
    assert all(ends.values()), ends


# ---- by hand

def test_each_run_wins_half_and_the_odd_chip_goes_to_run_one():
    # 101 each and a folded small blind of 5: 207. Aces hold on run 1, kings hit on run 2.
    h = play(rig(["2c7d", "AsAh", "KsKh"], "3c4d9hJd8s" "KdQc5c6h7s", [500, 101, 101]), "3 raise 101", "1 fold", "2 call")
    assert h.waiting == "runs" and faces(h.view(None)["board"]) == ""
    h.choose_runs(2)
    assert boards(h) == ["3c4d9h", ""]
    finish(h)
    assert boards(h) == ["3c4d9hJd8s", "KdQc5c6h7s"]
    assert won(h) == [(1, 0, None, 2, 104, "One pair"), (2, 0, None, 3, 103, "Three of a kind")]


def test_all_in_on_the_turn_shares_four_cards():
    h = rig(["AsAh", "KsKh"], "3c4d9hJd" "8s" "Kd", [101, 101])
    play(h, "2 call", "1 check", "1 check", "2 check", "1 bet 91", "2 call")
    assert h.waiting == "runs" and faces(h.view(None)["board"]) == "3c4d9hJd"
    h.choose_runs(2)
    assert boards(h) == ["3c4d9hJd8s", "3c4d9hJd"] and not h.done
    finish(h)
    assert boards(h) == ["3c4d9hJd8s", "3c4d9hJdKd"]
    assert won(h) == [(1, 0, None, 1, 101, "One pair"), (2, 0, None, 2, 101, "Three of a kind")]
    assert h.stacks() == {1: 101, 2: 101}


def test_odd_pot_and_side_pot():
    # Seat 1 has 25, the others 60: main 75 (38 + 37), side 70 (35 + 35). Seat 1's aces hold only on run 1.
    h = rig(["AsAh", "KsKh", "QsQh"], "3c4d9hJd" "8s" "Qd", [25, 60, 60])
    play(h, "3 call", "1 call", "2 check", "1 check", "2 check", "3 check", "1 check", "2 bet 50", "3 call", "1 call")
    h.choose_runs(2)
    finish(h)
    assert [w[:5] for w in won(h)] == [(1, 0, None, 1, 38), (2, 0, None, 3, 37), (1, 1, None, 2, 35), (2, 1, None, 3, 35)]
    assert h.stacks() == {1: 38, 2: 35, 3: 72}


def test_one_hand_wins_both_runs_and_each_is_still_told():
    h = play(rig(["AsAh", "KsKh", "2c7h"], "3c4d9hJd8s" "5c6d9sJcTh", [51, 51, 51]), "3 raise 51", "1 call", "2 call")
    h.choose_runs(2)
    finish(h)
    assert won(h) == [(1, 0, None, 1, 77, "One pair"), (2, 0, None, 1, 76, "One pair")]
    assert [e for e in h.view(None)["log"] if e["type"] == "win"][0] == {
        "type": "win", "run": 1, "pot": 0, "half": None, "seat": 1, "amount": 77}


def test_high_low_splits_each_run():
    # Run 1 brings a low, run 2 does not.
    h = rig(["AcAd9s9h", "2c3dKsQh"], "4s5hTd8cJs" "JhTc7s6sJd", [20, 20], "o8")
    while h.to_act:
        legal = h.legal()
        h.act(h.to_act, "raise" if legal["raise"] else "call" if legal["call"] else "check")
    h.choose_runs(2)
    finish(h)
    assert [w[:5] for w in won(h)] == [(1, 0, "high", 1, 10), (1, 0, "low", 2, 10), (2, 0, "high", 1, 20)]


def test_a_player_with_chips_left_is_part_of_it():
    h = play(rig(["AsAh", "KsKh"], "3c4d9hJd8s", [1000, 50]), "2 raise 50", "1 call")
    assert h.waiting == "runs" and player(h, 1)["stack"] == 950


def test_blinds_can_put_everyone_all_in():
    h = rig(["AsAh", "KsKh"], "3c4d9hJd8s", [4, 3])
    assert h.waiting == "runs" and h.turn == 0 and not h.done


def test_not_asked():
    folds = play(rig(["AsAh", "KsKh"], "3c4d9hJd8s", [100, 100]), "2 raise 100", "1 fold")
    river = rig(["AsAh", "KsKh"], "3c4d9hJd8s", [100, 100])
    play(river, "2 call", "1 check", *["1 check", "2 check"] * 2, "1 bet 90", "2 call")
    off = Hand.load(rig(["AsAh", "KsKh"], "3c4d9hJd8s", [100, 100]).dump() | {"ask_runs": False})
    play(off, "2 raise 100", "1 call")
    old = off.dump()
    del old["ask_runs"]  # stored before this existed
    for h in (folds, river, off, Hand.load(old)):
        assert h.done and h.waiting is None and "boards" not in h.view(None)


def test_nothing_can_be_done_out_of_order():
    h = rig(["AsAh", "KsKh"], "3c4d9hJd8s", [100, 100])
    for call in (lambda: h.choose_runs(2), h.deal_next):
        with pytest.raises(ValueError):
            call()
    play(h, "2 raise 100", "1 call")
    for call in (lambda: h.choose_runs(3), h.deal_next, h.rest_of_board):
        with pytest.raises(ValueError):
            call()
    for seat in (1, 2, None):
        with pytest.raises(IllegalAction):
            h.act(seat, "check")
    turn = h.turn
    h.choose_runs(2)
    assert h.turn == turn + 1
    with pytest.raises(ValueError):
        h.choose_runs(2)


def test_undealt_cards_change_nothing_before_their_time():
    """Swap every card still in the deck at each stage: the public view differs only in the seals."""
    h = play(rig(["AsAh", "KsKh"], "3c4d9hJd8s", [100, 100]), "2 raise 100", "1 call")
    h.choose_runs(2)
    while not h.done:
        d, view = h.dump(), h.view(1)
        known = {c["card"] for b in view["boards"] for c in b} | {"As", "Ah", "Ks", "Kh"}
        deck = d["decks"][0]
        free = [i for i, c in enumerate(deck["cards"]) if c not in known]
        for a, card in zip(free, [deck["cards"][i] for i in reversed(free)]):
            deck["cards"][a], deck["salts"][a] = card, os.urandom(16).hex()
        other = Hand.load(d).view(1)
        assert view.pop("seals") != other.pop("seals") and view == other
        h.deal_next()
    view = h.view(None)
    for c in [c for b in view["boards"] for c in b]:
        assert hashlib.sha256(bytes.fromhex(c["salt"]) + bytes([c["i"]]) + c["card"].encode()).hexdigest() == view["seals"][0][c["i"]]
