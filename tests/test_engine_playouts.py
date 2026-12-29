"""Random hands, checked at every step against rules written again here, without PokerKit.

PLAYOUTS=20000 pytest -n auto tests/test_engine_playouts.py   runs more. A failure prints its seed; SEED sets the first one.
"""
import hashlib
import itertools
import json
import os
import random

import pytest

from poker.engine import ACTIONS, CARDS, Hand, IllegalAction
from poker.games import Stakes
from conftest import enough

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
PLAYOUTS, CHUNKS = int(os.environ.get("PLAYOUTS", 1500)), 23  # 23 shares no factor with the seed pattern
HOLE = {"nlhe": 2, "plo": 4, "plo5": 5, "plo6": 6, "tictac": 4, "tesseract": 4}
SEED = int(os.environ.get("SEED", 0))


def rank5(cards):
    ranks = sorted(("23456789TJQKA".index(c[0]) for c in cards), reverse=True)
    groups = sorted(((ranks.count(r), r) for r in set(ranks)), reverse=True)
    shape, order = [n for n, _ in groups], [r for _, r in groups]
    flush = len({c[1] for c in cards}) == 1
    wheel = ranks == [12, 3, 2, 1, 0]
    straight = wheel or (len(order) == 5 and ranks[0] - ranks[4] == 4)
    if straight:
        order = [3 if wheel else ranks[0]]
    kind = (8 if straight and flush else 7 if shape[0] == 4 else 6 if shape == [3, 2] else 5 if flush else 4 if straight
            else 3 if shape[0] == 3 else 2 if shape[:2] == [2, 2] else 1 if shape[0] == 2 else 0)
    return kind, order


def lines(b):
    """The rows, columns and diagonals of the square, from the nine board cards in dealing order."""
    square = [[b[0], b[4], b[1]], [b[5], b[8], b[6]], [b[2], b[7], b[3]]]
    return [*square, *map(list, zip(*square)), [square[i][i] for i in range(3)], [square[i][2 - i] for i in range(3)]]


def rows_of_three(b):
    """Tic Tac Tesseract: every line of every 3 by 3 square in the 4 by 4 one, from the sixteen board cards in dealing order."""
    grid = [[b[0], b[4], b[5], b[1]], [b[6], b[12], b[13], b[7]], [b[8], b[14], b[15], b[9]], [b[2], b[10], b[11], b[3]]]
    for y, x in itertools.product(range(2), repeat=2):
        s = [row[x:x + 3] for row in grid[y:y + 3]]
        yield from [*s, *map(list, zip(*s)), [s[i][i] for i in range(3)], [s[i][2 - i] for i in range(3)]]


def best(game, hole, board):
    if game == "tesseract":
        return max(rank5(list(a) + b) for a in itertools.combinations(hole, 2) for b in rows_of_three(board))
    if game == "tictac":
        return max(rank5(list(a) + b) for a in itertools.combinations(hole, 2) for b in lines(board))
    if game == "nlhe":
        return max(rank5(c) for c in itertools.combinations(hole + board, 5))
    return max(rank5(a + b) for a in itertools.combinations(hole, 2) for b in itertools.combinations(board, 3))


def expected_stacks(start, ring, paid, folded, strength):
    """Side pots from what each seat paid. Layers with the same players are one pot; odd chips go round from the left."""
    pots, last = [], 0
    for level in sorted(set(paid.values())):
        amount = sum(min(p, level) - min(p, last) for p in paid.values())
        able = [s for s in ring if s not in folded and paid[s] >= level]
        last = level
        if not amount:
            continue
        assert able
        if pots and pots[-1][1] == able:
            pots[-1][0] += amount
        else:
            pots.append([amount, able])
    stacks = {s: start[s] - paid[s] for s in ring}
    for amount, able in pots:
        top = max(strength[s] for s in able) if len(able) > 1 else None
        winners = [s for s in able if len(able) == 1 or strength[s] == top]
        for n, s in enumerate(winners):
            stacks[s] += amount // len(winners) + (n < amount % len(winners))
    return stacks


def paid_from_log(log, ring):
    paid, street = dict.fromkeys(ring, 0), dict.fromkeys(ring, 0)
    for e in log:
        if e["type"] == "street" and e["name"] != "preflop":
            street = dict.fromkeys(ring, 0)
        elif e["type"] == "ante":
            paid[e["seat"]] += e["amount"]
        elif e["type"] in ("blind", "straddle", "call"):
            paid[e["seat"]] += e["amount"]
            street[e["seat"]] += e["amount"]
        elif e["type"] in ("bet", "raise"):
            paid[e["seat"]] += e["amount"] - street[e["seat"]]
            street[e["seat"]] = e["amount"]
    return paid


def walk(x):
    """Every dict in a JSON value."""
    if isinstance(x, dict):
        yield x
    for y in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from walk(y)


def check_views(hand, secret, hole, board):
    cards, salts = secret["decks"][0]["cards"], secret["decks"][0]["salts"]
    shown = {p["seat"] for p in hand.view(None)["players"] if p["shown"]}
    for viewer in [None, *hole]:
        view = hand.view(viewer)
        text = json.dumps(view)
        may_see = set(board) | set(hole.get(viewer, ())) | {c for s in shown for c in hole[s]}
        for card, salt in zip(cards, salts):
            assert (f'"{card}"' in text) == (salt in text) == (card in may_see)
        for d in walk(view):
            assert "down" not in d or d == {"down": True}
            if "card" in d:
                assert set(d) - {"visible"} == {"card", "deck", "i", "salt"}
                raw = bytes.fromhex(d["salt"]) + bytes([d["i"]]) + d["card"].encode()
                assert hashlib.sha256(raw).hexdigest() == view["seals"][d["deck"]][d["i"]]
        for p in view["players"]:
            if p["seat"] == viewer:
                assert [c["card"] for c in p["cards"]] == hole[viewer]
                assert all(c["visible"] == (viewer in shown) for c in p["cards"])
            else:
                assert not any("visible" in c for c in p["cards"])


def check_hidden_cards_change_nothing(hand, viewer, hole, board, folded, rng):
    """Swap the cards this seat may not see and replay: apart from the seals its view must be identical."""
    d = hand.dump()
    shown = {p["seat"] for p in hand.view(None)["players"] if p["shown"]}
    keep = set(board) | set(hole.get(viewer, ()))
    if shown:  # live hands decided the pot, so only folded and undealt cards may change
        keep |= {c for s in hole if s not in folded for c in hole[s]}
    deck = d["decks"][0]
    free = [i for i, c in enumerate(deck["cards"]) if c not in keep]
    mixed = rng.sample(free, len(free))
    old = list(deck["cards"])
    for a, b in zip(free, mixed):
        deck["cards"][a] = old[b]
        deck["salts"][a] = rng.randbytes(16).hex()
    a, b = hand.view(viewer), Hand.load(d).view(viewer)
    assert a.pop("seals") != b.pop("seals")
    assert a == b


def check_legal(hand, view, game, blind):
    seat, legal = hand.to_act, hand.legal()
    bets = {p["seat"]: p["bet"] for p in view["players"]}
    me = next(p for p in view["players"] if p["seat"] == seat)
    others = [p for p in view["players"] if p["seat"] != seat and not p["folded"]]
    top = max([*bets.values(), blind if view["street"] == "preflop" else 0])
    owed = min(top - me["bet"], me["stack"])
    if not any(p["stack"] for p in others):
        owed = min(owed, max(p["bet"] for p in others) - me["bet"])
    assert legal["fold"] and legal["draw"] is None and not legal["draw_keep"]
    assert (legal["call"] or 0) == owed and legal["check"] == (owed == 0)
    if r := legal["raise"]:
        stack = me["bet"] + me["stack"]
        pot = top + view["pot"] + top - me["bet"]
        assert r["kind"] == ("raise" if top else "bet")
        assert r["min"] == stack or r["min"] >= top + (blind if view["street"] == "preflop" else 10)
        assert r["pot"] == min(stack, max(pot, r["min"]))
        assert r["max"] == (stack if game == "nlhe" else r["pot"])
    before = hand.dump()
    kind = legal["raise"] and legal["raise"]["kind"]
    for action in ACTIONS:
        if action != kind and not (action in ("fold", "check", "call") and legal[action]):
            with pytest.raises(IllegalAction, match="not_allowed"):
                hand.act(seat, action, 20 if action in ("bet", "raise", "complete") else None)
    if kind:
        for amount in (legal["raise"]["min"] - 1, legal["raise"]["max"] + 1):
            with pytest.raises(IllegalAction, match="bad_amount"):
                hand.act(seat, kind, amount)
    for other in bets.keys() - {seat}:
        with pytest.raises(IllegalAction, match="not_your_turn"):
            hand.act(other, "fold")
    assert hand.dump() == before


def choose(legal, rng, fold, push):
    options = [a for a in ("check", "call") if legal[a]] * 3 + ["fold"] * (rng.random() < fold)
    if legal["raise"]:
        options += [legal["raise"]["kind"]] * push
    action = rng.choice(options)
    if action not in ("bet", "raise"):
        return action, None
    low, high = legal["raise"]["min"], legal["raise"]["max"]
    return action, rng.choice([low, low, high if rng.random() < .3 else low, min(high, low + rng.randint(0, 60)), rng.randint(low, high)])


def playout(seed):
    rng = random.Random(seed)
    game, n = list(HOLE)[seed % len(HOLE)], 2 + seed // len(HOLE) % 5  # 6 players at most. test_split_games.py has the others
    seats = rng.sample(range(1, 10), n)
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 101, 350], [7, 200, 1000]])
    start = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}
    button = rng.choice(seats)
    straddle = seed // len(HOLE) % 3 == 0 and n > 2 and start[sorted(seats, key=lambda s: (s <= button, s))[2]] > 20
    hand = Hand.new("h", game, list(start.items()), button, Stakes(), straddle=straddle)
    if rng.random() < .25:  # paired-up decks so ties and odd chips are common: board makes the hand
        d = hand.dump()
        deck, size = d["decks"][0], HOLE[game]
        royal = ["As", "Ks", "Qs", "Js", "Ts"]
        rest = [c for c in CARDS if c not in royal]
        rng.shuffle(rest)
        # Omaha cannot play the board: hand out matching ranks instead
        if game != "nlhe":
            rest.sort(key=lambda c: "23456789TJQKA".index(c[0]))
        deck["cards"], deck["order"] = rest[:n * size] + royal + rest[n * size:], list(range(52))
        hand = Hand.load(d)
    secret = hand.dump()
    dealt = [secret["decks"][0]["cards"][i] for i in secret["decks"][0]["order"]]
    ring = sorted(seats, key=lambda s: (s <= button, s))
    size = HOLE[game]
    hole = {s: dealt[i:n * size:n] for i, s in enumerate(ring)}
    runout = dealt[n * size:n * size + {"tictac": 9, "tesseract": 16}.get(game, 5)]
    fork, twin, folded, swap = rng.randint(0, 8), None, set(), rng.randint(0, 8)
    fold, push = rng.choice([.1, .4, .9]), rng.choice([0, 1, 1, 3])
    while True:
        view = hand.view(None)
        board = [c["card"] for c in view["board"]]
        assert board == runout[:len(board)]
        total = sum(p["stack"] for p in view["players"]) + (0 if hand.done else view["pot"])
        assert total == sum(start.values())
        assert all(type(p[k]) is int and p[k] >= 0 for p in view["players"] for k in ("stack", "bet"))
        check_views(hand, secret, hole, board)
        if hand.turn == swap or hand.done:
            check_hidden_cards_change_nothing(hand, rng.choice([None, *seats]), hole, board, folded, rng)
        if hand.done:
            break
        assert all(p["shown"] is False for p in view["players"]) and len(folded) < n - 1
        check_legal(hand, view, game, 20 if straddle else 10)
        if hand.turn == fork:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
        seat = hand.to_act
        action, amount = choose(hand.legal(), rng, fold, push)
        turn = hand.turn
        hand.act(seat, action, amount)
        assert hand.turn == turn + 1
        if twin:
            twin.act(seat, action, amount)
            assert twin.dump() == hand.dump() and all(twin.view(v) == hand.view(v) for v in [None, *seats])
        if action == "fold":
            folded.add(seat)

    live = [s for s in ring if s not in folded]
    shown = {p["seat"] for p in view["players"] if p["shown"]}
    paid = paid_from_log(view["log"], ring)
    strength = {s: best(game, hole[s], runout) for s in live} if len(live) > 1 else {}
    assert hand.stacks() == expected_stacks(start, ring, paid, folded, strength)
    uncalled = sorted(paid.values())[-1] - sorted(paid.values())[-2]
    top = max(ring, key=paid.get)
    won = {s: sum(w["amount"] for w in view["wins"] if w["seat"] == s) for s in ring}
    assert won == {s: hand.stacks()[s] - start[s] + paid[s] - (uncalled if s == top else 0) for s in ring}
    assert view["pot"] == sum(won.values()) == sum(paid.values()) - uncalled
    assert {p["seat"] for p in view["players"] if p["folded"]} == folded
    if len(live) == 1:
        assert not shown
        return "fold"
    all_in = any(paid[s] >= start[s] for s in live)
    # Who must show: everyone if somebody is all in, else in order from the last bettor, whoever is not already beaten.
    if all_in:
        assert shown == set(live)
        return "all-in"
    first, on_river = None, False
    for e in view["log"]:
        on_river |= e.get("name") in ("river", "centre", "middle")
        if on_river and e["type"] == "bet" or on_river and e["type"] == "raise":
            first = ring.index(e["seat"])
    order = ring[first or 0:] + ring[:first or 0]
    must, top = set(), None
    for s in order:
        if s in live and (top is None or strength[s] >= top):
            must.add(s)
            top = strength[s]
    assert shown == must
    return "showdown"


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_playouts(chunk):
    ends = {"fold": 0, "all-in": 0, "showdown": 0}
    for seed in range(SEED + chunk, SEED + PLAYOUTS, CHUNKS):
        try:
            ends[playout(seed)] += 1
        except BaseException:
            print("seed", seed)
            raise
    enough(PLAYOUTS < 1000 or all(ends.values()), ends)
