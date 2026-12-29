"""The split pot games. Winners, chips and the cards of the draw are worked out again here, without PokerKit and poker/hands.py."""
import hashlib
import itertools
import json
import os
import random
import re

import pytest

from poker import table as mod
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import BOARD, DOUBLE, ONCE, SEATS, Stakes
from poker.table import Clock, Table
from conftest import enough
from test_engine import OFF, play
from test_engine_playouts import choose, lines, paid_from_log, rank5
from test_run_twice import boards, faces, finish, layers, rig, share, won
from test_table import NOW, code, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
GAMES = {"plo8": ["low"], "bigo": ["low"], "drawmaha": ["draw"], "drawmaha49": ["points"], "omahabac": ["bacc"], "omahajack": ["blackjack"],
         "drawmabacc": ["draw", "bacc"], "drawmajack": ["draw", "blackjack"], "tictacbacc": ["draw", "bacc"], "sohe": ["holdem"], "sobacc": ["holdem", "bacc"], "sojack": ["holdem", "blackjack"], "sodraw": ["holdem", "draw"], "sodrawbacc": ["holdem", "draw", "bacc"], "pass49": ["points", "few"]}  # what is won next to "omaha", in order. Next to a low it is called "high"
APART = {"sohe": 2, "sobacc": 2, "sojack": 2, "sodraw": 2, "sodrawbacc": 2}  # split in two hands: how many cards are picked. They have their own playouts: test_sohe.py, test_simul.py
DRAWS = [g for g, parts in GAMES.items() if g not in (*APART, "pass49") and ("draw" in parts or "points" in parts)]
PLAYOUTS, CHUNKS = int(os.environ.get("PLAYOUTS", 1210)), 11  # not a multiple of the number of games: every chunk plays them all


# ---- the rules again

SQUARE = "tictacbacc"
FIRST = {g: 4 if g == SQUARE else 3 for g in GAMES}  # board cards before the draw


def omaha(pair, board):
    """With nine board cards: the three of one line."""
    return max(rank5(list(pair) + list(three)) for three in (lines(board) if len(board) == 9 else itertools.combinations(board, 3)))


def bacc(three):
    return sum({"A": 1, "T": 0, "J": 0, "Q": 0, "K": 0}.get(c[0]) if c[0] in "ATJQK" else int(c[0]) for c in three) % 10


def points(five):
    """Pictures are not in the row or stand at its start."""
    return sum(max(0, "KA23456789T".find(c[0])) for c in five)


def blackjack(three):
    """The best total over every way to count the aces, None when all of them are over 21."""
    ways = [(1, 11) if c[0] == "A" else (10,) if c[0] in "TJQK" else (int(c[0]),) for c in three]
    return max((t for t in map(sum, itertools.product(*ways)) if t <= 21), default=None)


def low(hole, board):
    """Minus the cards of the best eight or better, the highest first, so that more is better. None without one."""
    n = {"A": 1, **{str(i): i for i in range(2, 9)}}
    made = [sorted((n[c[0]] for c in two + three), reverse=True) for two in itertools.combinations(hole, 2) for three in itertools.combinations(board, 3) if all(c[0] in n for c in two + three)]
    return max(([-x for x in cards] for cards in made if len(set(cards)) == 5), default=None)


def hands_of(game, hole, board):
    """[Omaha hand, the others]. None when bust. APART: `hole` is after the split, the picked cards first."""
    if game in APART:
        one, rest = hole[:APART[game]], hole[APART[game]:]
        two = max(map(rank5, itertools.combinations(one + board, 5)))
        if game == "sohe":
            return [max(omaha(pair, board) for pair in itertools.combinations(rest, 2)), two]
        first, *others = hands_of({"sobacc": "omahabac", "sojack": "omahajack", "sodraw": "drawmaha", "sodrawbacc": "drawmabacc"}[game], rest, board)
        return [first, two, *others]
    pairs = {pair: omaha(pair, board) for pair in itertools.combinations(hole, 2)}
    top = max(pairs.values())
    left = [[c for c in hole if c not in pair] for pair, x in pairs.items() if x == top]
    side = {"low": lambda: low(hole, board), "draw": lambda: rank5(hole), "points": lambda: points(hole), "few": lambda: -points(hole), "bacc": lambda: max(map(bacc, left)),
            "blackjack": lambda: max((x for x in map(blackjack, left) if x is not None), default=None)}
    return [top, *(side[part]() for part in GAMES[game])]


def live_boards(view):
    """What settle() takes: {None: cards}, or {1: cards, 2: cards}, without those that a die took out in Crayfish."""
    out = view.get("dice", {}).get("out", ())
    boards = {r: b for r, b in enumerate(view["boards"], 1)} if "boards" in view else {None: view["board"]}
    return {r: [c["card"] for i, c in enumerate(b) if i not in out] for r, b in boards.items()}


def throw(hand):
    """The dice of Crayfish once everybody is all in. Any other hand as it is."""
    while hand.waiting == "throw":
        hand.deal_next()
    return hand


def settle(game, ring, paid, folded, hole, runs):
    """{(run, pot, seat): chips}. `runs`: {None: board} or {1: board, 2: board}. Odd chips: run 1, the first parts, left of the button."""
    out = {}
    for n, (amount, able) in enumerate(layers(ring, paid, folded)):
        for run, part in zip(runs, [amount] if len(runs) == 1 else [(amount + 1) // 2, amount // 2]):
            if len(able) == 1:
                shares = [{able[0]: part}]
            else:
                hands = {s: hands_of(game, hole[s], runs[run]) for s in able}
                many, won = 1 + len(GAMES[game]), []  # won: [winners, chips]
                for k in range(many):
                    best = max((h[k] for h in hands.values() if h[k] is not None), default=None)
                    chips, winners = (part + many - 1 - k) // many, [s for s in able if best is not None and hands[s][k] == best]
                    if not winners:
                        won[0][1] += chips
                    elif won and won[-1][0] == winners:  # the same players again: as one part
                        won[-1][1] += chips
                    else:
                        won.append([winners, chips])
                shares = [share(chips, winners) for winners, chips in won]
            for s, x in (pair for sh in shares for pair in sh.items()):
                out[run, n, s] = out.get((run, n, s), 0) + x
    return {k: x for k, x in out.items() if x}


# ---- random hands

class Dealer:
    """Follows the draw from outside: who holds what, and what the table has seen."""

    def __init__(self, hand, ring):
        self.hand, self.secret = hand, hand.dump()
        deck = self.secret["decks"][0]
        self.stub = [deck["cards"][i] for i in deck["order"]]
        self.n = n = len(hand.held[0])
        self.hole = {s: [self.stub[i] for i in range(k, n * len(ring), len(ring))] for k, s in enumerate(ring)}
        del self.stub[:n * len(ring)]
        self.gone = {s: [] for s in ring}  # thrown away by each player, a refused card included
        self.open = {}  # seat -> card the table sees
        self.seen = set()  # every card that was ever dealt open
        self.folded = set()

    def new_cards(self, seat, kept):
        """The cards the engine gave out: the next ones of the deck, or after a reshuffle any that are free."""
        now = [c["card"] for p in self.hand.view(seat)["players"] if p["seat"] == seat for c in p["cards"]]
        assert now[:len(kept)] == kept and len(now) == self.n
        new = now[len(kept):]
        assert new[:len(self.stub)] == self.stub[:len(new)]
        assert len(new) <= len(self.stub) or len(self.hand.dump()["decks"]) > 1
        del self.stub[:len(new)]
        assert not set(new) & set(self.gone[seat]), "your own discard came back"
        return new

    def draw(self, seat, away, flag):
        kept = [c for i, c in enumerate(self.hole[seat]) if i not in away]
        self.gone[seat] += [self.hole[seat][i] for i in away]
        self.hand.act(seat, "draw", None, away, flag)
        new = self.new_cards(seat, kept)
        self.hole[seat] = kept + new
        if flag:
            self.open[seat] = new[0]
            self.seen.add(new[0])

    def keep(self, seat, keep):
        self.hand.act(seat, "draw_keep", flag=keep)
        if not keep:
            self.gone[seat].append(self.open.pop(seat))
            self.hole[seat] = self.hole[seat][:-1] + self.new_cards(seat, self.hole[seat][:-1])

    def check(self, board):
        """Nobody is sent a card they may not see, or its salt; what they are sent is true."""
        held = [c for s in self.hole if s not in self.folded for c in self.hole[s]] + board
        assert len(set(held)) == len(held)
        public = self.hand.view(None)
        shown = {p["seat"] for p in public["players"] if p["shown"]}
        dump = self.hand.dump()
        for viewer in [None, *self.hole]:
            view = self.hand.view(viewer)
            text = json.dumps(view)
            may = set(board) | self.seen | set(self.hole.get(viewer, ())) | {c for s in shown for c in self.hole[s]}
            # a refused card may be dealt again to somebody else; then it is known to be somewhere, as at a real table
            assert set(re.findall(r'"([2-9TJQKA][cdhs])"', text)) <= may
            for deck in dump["decks"]:
                assert {c for c, salt in zip(deck["cards"], deck["salts"]) if salt in text} <= may
            for p in view["players"]:
                got = [c.get("card") for c in p["cards"]]
                if p["seat"] == viewer:
                    assert got == self.hole[viewer]
                elif p["seat"] in shown:
                    assert sorted(got) == sorted(self.hole[p["seat"]]) and all(L == sorted(L) for L in ([CARDS.index(c) for c in got[a:b]] for a, b in ((0, self.n - 5), (self.n - 5, self.n - 1))))
                elif p["folded"] or p["mucked"]:
                    assert not got
                else:  # the open card is always the last, so its place says nothing
                    assert got == ([None] * (self.n - 1) + [self.open[p["seat"]]] if p["seat"] in self.open else [None] * self.n)
            for e in view["log"]:
                assert set(e) <= {"type", "seat", "amount", "count", "name", "deck", "of", "run", "pot", "half", "open", "keep"} or e["type"] == "draw_open"
                if e["type"] == "draw_open":
                    c = e["card"]
                    assert c["card"] in self.seen
                    assert hashlib.sha256(bytes.fromhex(c["salt"]) + bytes([c["i"]]) + c["card"].encode()).hexdigest() == view["seals"][c["deck"]][c["i"]]


def playout(seed, tally):
    rng = random.Random(seed)
    games = [g for g in GAMES if g not in (*APART, "pass49")]  # that one has its own as well: tests/test_pass49.py
    game, n = games[seed % len(games)], 2 + seed // len(games) % 5
    seats = rng.sample(range(1, 10), n)
    sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 101, 350], [7, 200, 1000]])
    start = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}
    button = rng.choice(seats)
    d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=rng.random() < .7).dump()
    d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
    if rng.random() < .3:  # few ranks at the top: ties
        d["decks"][0]["cards"].sort(key=lambda c: c[0] not in "AKQJT987")
    hand = Hand.load(d)
    ring = sorted(seats, key=lambda s: (s <= button, s))
    dealer, before = Dealer(hand, ring), []
    fold, push = rng.choice([0, .1, .5]), rng.choice([0, 1, 3, 6])
    drawn, runs, swap = [], None, rng.randint(1, 12)
    while True:
        view = hand.view(None)
        flat = [c["card"] for c in view["board"]]
        table = flat + ([c["card"] for c in view["boards"][1] if c["card"] not in flat] if "boards" in view else [])
        for c in table[len(before):]:
            if len(hand.dump()["decks"]) == 1:
                assert c == dealer.stub.pop(0)
        before = table if len(table) > len(before) else before
        dealer.check(table)
        assert sum(p["stack"] for p in view["players"]) + (0 if hand.done else view["pot"]) == sum(start.values())
        if hand.turn == swap:
            twin = Hand.load(json.loads(json.dumps(hand.dump())))
            assert twin.dump() == hand.dump() and all(twin.view(v) == hand.view(v) for v in [None, *seats]) and twin.legal() == hand.legal()
        if hand.done:
            break
        if hand.waiting:
            assert game not in DRAWS or [s for s in drawn if s not in dealer.folded] == [s for s in ring if s not in dealer.folded]  # never before the last draw
            assert hand.legal() == OFF
            if hand.waiting == "runs":
                runs = rng.choice([1, 2, 2])
                hand.choose_runs(runs)
            else:
                hand.deal_next()
            continue
        assert not any(p["shown"] for p in view["players"])
        seat, legal = hand.to_act, hand.legal()
        if legal["draw"]:
            assert legal == OFF | {"draw": {"max": 5, "open": True}} and view["street"] == "draw" and len(table) == FIRST[game]
            away = rng.sample(range(5), rng.choice([0, 1, 1, 1, 2, 3, 5]))
            flag = rng.random() < .8 if len(away) == 1 else None
            dealer.draw(seat, away, flag)
            drawn.append(seat)
            assert next(p["drew"] for p in hand.view(None)["players"] if p["seat"] == seat) == [len(away)]
            assert (hand.to_act == seat) == bool(flag)
        elif legal["draw_keep"]:
            assert legal == OFF | {"draw_keep": True}
            dealer.keep(seat, rng.random() < .5)
        else:
            action, amount = choose(legal, rng, fold, push)
            hand.act(seat, action, amount)
            if action == "fold":
                dealer.folded.add(seat)
    assert drawn == [s for s in ring if s in drawn]  # once each, from the left of the button
    live = [s for s in ring if s not in dealer.folded]
    paid = paid_from_log(view["log"], ring)
    top = max(paid, key=paid.get)
    paid[top] = sorted(paid.values())[-2]  # the rest went back
    full = {None: flat} if "boards" not in view else {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)}
    if len(live) == 1:
        got = {(None, 0, live[0]): sum(paid.values())}
    else:
        assert all(len(b) == BOARD[game] for b in full.values())
        got = settle(game, ring, paid, dealer.folded, dealer.hole, full)
        if game in DRAWS:
            assert [s for s in drawn if s in live] == live
    result = {}
    for w in view["wins"]:
        key = w.get("run"), w["pot"], w["seat"]
        result[key] = result.get(key, 0) + w["amount"]
        assert w["half"] in (("high" if game in ("plo8", "bigo") else "omaha", *GAMES[game]) if len(live) > 1 else (None,))
        if w["hand"] and w["half"] in ("bacc", "blackjack"):
            assert w["hand"] == str(hands_of(game, dealer.hole[w["seat"]], full[w.get("run")])[-1])
        if w["hand"] and w["half"] == "points":
            n = points(dealer.hole[w["seat"]])
            assert w["hand"] == (f"{n} points" if n != 1 else "1 point")
    assert result == got
    assert hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
    for what, true in {"side pots": len({p for _, p, _ in got}) > 1 and len(live) > 1, "twice": "boards" in view, "fold": len(live) == 1,
                       "reshuffle": len(hand.dump()["decks"]) > 1, "refused": any(e.get("keep") is False for e in view["log"]),
                       "all bust": GAMES[game][-1] == "blackjack" and len(live) > 1 and any(hands_of(game, dealer.hole[s], b)[-1] is None for s in live for b in full.values())
                       and not any(w["half"] == "blackjack" for w in view["wins"]),
                       "scoop": len(live) > 1 and len(got) == 1, "kept": any(e.get("keep") for e in view["log"]),
                       "three": len(live) > 1 and len({w["half"] for w in view["wins"]}) == 3}.items():
        tally[what] = tally.get(what, 0) + bool(true)


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_playouts(chunk):
    tally = {}
    for seed in range(chunk, PLAYOUTS, CHUNKS):
        try:
            playout(seed * 7919, tally)
        except BaseException:
            print("seed", seed * 7919)
            raise
    enough(all(tally[k] for k in ("side pots", "twice", "fold", "refused", "kept", "scoop", "three")), tally)


@pytest.mark.parametrize("game, double", [(g, d) for g in DRAWS for d in (False, True) if not d or g in DOUBLE])
def test_the_deck_is_enough_when_six_players_throw_everything_away(game, double):
    """Also with two boards all along: 30 cards held and 6 on the flops, so 16 for 30 draws. Then the discards of the others."""
    for seed in range(60):
        rng = random.Random(seed)
        hand = Hand.new("h", game, [(i, 30) for i in range(6)], 5, Stakes(), ask_runs=not double, double=double)
        dealer = Dealer(hand, list(range(6)))
        while not hand.done:
            legal = hand.legal()
            if legal["draw"]:
                if hand.to_act == 0:
                    del dealer.stub[:FIRST[game] * (1 + double)]  # the flop
                n = 1 if hand.to_act == 5 and seed % 2 else 5
                dealer.draw(hand.to_act, rng.sample(range(5), n), True if n == 1 else None)
            elif legal["draw_keep"]:
                dealer.keep(hand.to_act, False)
            elif hand.waiting:
                hand.choose_runs(1 if game in ONCE else 2) if hand.waiting == "runs" else hand.deal_next()
            else:
                hand.act(hand.to_act, legal["raise"]["kind"] if legal["raise"] else "call", legal["raise"] and legal["raise"]["max"])
        view, late = hand.view(None), sum(e["type"] == "reshuffle" for e in hand.view(None)["log"])
        boards = view.get("boards", [view["board"]])
        # On the square the deck may run out a second time, in the middle of the four edges, and with two squares twice as many come.
        assert len(hand.dump()["decks"]) == 1 + late and late in ((1, 2) if game == SQUARE else (1,))
        dealer.check(list({c["card"]: 0 for b in boards for c in b}))
        assert len({c["card"] for b in boards for c in b}) == (BOARD[game] * (1 + double) if game in ONCE else 2 * BOARD[game] - FIRST[game] * (not double))


# ---- by hand

def to_draw(holes, rest, stacks=None, **more):
    """Seats 1..n, checked to the draw."""
    h = rig(holes, rest, stacks or [1000] * len(holes), "drawmaha")
    while h.legal()["draw"] is None:
        h.act(h.to_act, "call" if h.legal()["call"] else "check")
    return h


def test_the_draw_step_by_step():
    h = to_draw(["AsAh7c6d2s", "KsKhTd8d3c", "QsQh9c8c4h"], "2c7dTh" + "Jd5h" + "3s" + "4c5c" + "9s" + "2h")
    view = h.view(None)
    assert view["street"] == "draw" and h.to_act == 1 and h.legal() == OFF | {"draw": {"max": 5, "open": True}}
    h.act(1, "draw", None, [4], True)
    # the open card is there for all, and it is still seat 1's decision
    assert h.to_act == 1 and h.legal() == OFF | {"draw_keep": True}
    for viewer in (None, 2, 3):
        p = h.view(viewer)["players"][0]
        assert p["cards"][:4] == [{"down": True}] * 4 and p["cards"][4]["card"] == "Jd" and p["drew"] == [1]
    assert [c["visible"] for c in h.view(1)["players"][0]["cards"]] == [False] * 4 + [True]
    h.act(1, "draw_keep", flag=False)
    assert h.to_act == 2 and faces(h.view(1)["players"][0]["cards"]) == "AsAh7c6d5h" and h.view(None)["players"][0]["cards"] == [{"down": True}] * 5
    h.act(2, "draw", None, [2, 4], None)
    assert faces(h.view(2)["players"][1]["cards"]) == "KsKh8d3s4c"
    h.act(3, "draw", None, [], None)
    assert [{k: v for k, v in e.items() if k != "card"} for e in h.view(None)["log"] if e["type"].startswith("draw")] == [
        {"type": "draw", "seat": 1, "count": 1, "open": True}, {"type": "draw_open", "seat": 1}, {"type": "draw_keep", "seat": 1, "keep": False},
        {"type": "draw", "seat": 2, "count": 2}, {"type": "draw", "seat": 3, "count": 0}]
    assert h.view(None)["street"] == "turn" and h.to_act == 1 and faces(h.view(None)["board"]) == "2c7dTh5c"


def test_what_the_draw_refuses():
    h = to_draw(["AsAh7c6d2s", "KsKhTd8d3c"], "2c7dTh" + "Jd5h")
    before = h.dump()
    for seat, action, cards, flag, why in (
            (1, "draw", [0, 1], True, "bad_cards"), (1, "draw", [], True, "bad_cards"), (1, "draw", [5], None, "bad_cards"),
            (1, "draw", [1, 1], None, "bad_cards"), (1, "draw", None, None, "bad_cards"), (1, "draw", [1], 1, "bad_cards"),
            (1, "draw_keep", None, True, "not_allowed"), (1, "check", None, None, "not_allowed"), (1, "fold", None, None, "not_allowed"),
            (2, "draw", [], None, "not_your_turn")):
        with pytest.raises(IllegalAction, match=why):
            h.act(seat, action, None, cards, flag)
    assert h.dump() == before
    h.act(1, "draw", None, [0], True)
    before = h.dump()
    for action, cards, flag, why in (("draw", [1], None, "not_allowed"), ("draw_keep", None, None, "bad_cards"), ("draw_keep", [4], True, "bad_cards")):
        with pytest.raises(IllegalAction, match=why):
            h.act(1, action, None, cards, flag)
    assert h.dump() == before


def test_others_cannot_tell_what_or_where_you_discard():
    """The same hand played with other positions, and with other cards in the places nobody saw, looks the same to the others."""
    def played(away, mix):
        h = to_draw(["AsAh7c6d2s", "KsKhTd8d3c", "QsQh9c8c4h"], "2c7dTh" + "Jd5h3s4c" + "5c")
        if mix:
            d = h.dump()
            deck = d["decks"][0]
            free = [i for i, c in enumerate(deck["cards"]) if c not in ("Ks", "Kh", "Td", "8d", "3c", "2c", "7d", "Th", "Jd", "5h", "5c")]
            for i, c in zip(free, [deck["cards"][i] for i in reversed(free)]):
                deck["cards"][i] = c
            h = Hand.load(d)
        out = []
        for seat, cards, flag in ((1, away[:1], True), (1, None, True), (2, [0], False), (3, away, None)):
            h.act(seat, "draw_keep" if cards is None else "draw", None, cards, flag)
            out += [{k: v for k, v in h.view(viewer).items() if k != "seals"} for viewer in (None, 2)]
        return json.loads(re.sub(r'"salt": "\w+"', '"salt": ""', json.dumps(out)))
    assert played([0, 1], False) == played([3, 2], False) == played([4, 0], True)


def test_all_in_before_the_draw():
    h = rig(["AsAh7c6d2s", "KsKhTd8d3c"], "2c7dTh" + "Jd" + "5h" + "3s4c" + "9s" + "2h" + "Qc" + "Qd", [15, 15], "drawmaha")
    play(h, "2 call", "1 raise 15", "2 call")
    view = h.view(None)
    assert h.waiting is None and view["street"] == "draw" and h.to_act == 1 and not any(p["shown"] for p in view["players"])
    h.act(1, "draw", None, [4], True)
    h.act(1, "draw_keep", flag=True)
    assert not any(p["shown"] for p in h.view(None)["players"]) and h.waiting is None
    h.act(2, "draw", None, [2, 3, 4])
    assert h.waiting == "runs" and all(p["shown"] for p in h.view(None)["players"])
    h.choose_runs(2)
    finish(h)
    assert boards(h) == ["2c7dTh9s2h", "2c7dThQcQd"]
    # As Ah 7c 6d Jd: two pair on each board. Ks Kh 5h 3s 4c: kings up on each. Aces win the Omaha half and the five cards.
    assert won(h) == [(1, 0, "omaha", 1, 8, "Two pair"), (1, 0, "draw", 1, 7, "One pair"),
                      (2, 0, "omaha", 1, 8, "Two pair"), (2, 0, "draw", 1, 7, "One pair")]


def shown_down(holes, board, stacks, game):
    h = rig(holes, board, stacks, game)
    while not h.done:
        if h.waiting:
            h.choose_runs(1)
        else:
            legal = h.legal()
            h.act(h.to_act, legal["raise"]["kind"] if legal["raise"] else "call", legal["raise"] and legal["raise"]["max"])
    return [(w["half"], w["seat"], w["amount"], w["hand"]) for w in h.wins]


def test_bacc_by_hand():
    # AsAh plays, 9c Kd Td leave 9. KsKh plays, 9d 8h 2c leave 9 too: the half is split, the odd chip goes left of the button.
    assert shown_down(["AsAh9cKdTd", "KsKh9d8h2c"], "3c4s6hJdJc", [21, 21], "omahabac") == [
        ("omaha", 1, 21, "Two pair"), ("bacc", 1, 11, "9"), ("bacc", 2, 10, "9")]
    # Any pair of fives makes the same full house... with three fives the best three cards are left: 5 + 4 + 9 = 8, not a choice.
    assert hands_of("omahabac", ["5s", "5h", "5d", "4c", "9c"], ["Ks", "Kh", "Kd", "2c", "7s"])[1] == 8


@pytest.mark.parametrize("five, value", [("TcTdThTs9c", 49), ("TcTdThTs8c", 48), ("AcAdAhAs2c", 6), ("JcQdKhJsQc", 0), ("AcJdQhKsKc", 1), ("2c3d4h5s6c", 20), ("7c8d9hTsAc", 35), ("AcKdQhJsTc", 11)])
def test_points(five, value):
    from poker.hands import PointsHand, describe
    hand = PointsHand.from_game(five, "2s3s4s")
    assert hand.value == value == points([five[i:i + 2] for i in range(0, 10, 2)]) and describe(hand) == ("1 point" if value == 1 else f"{value} points")
    assert PointsHand.from_game("TcTdThTs9c") >= hand and (PointsHand.from_game("JcJdJhJsQc") < hand) == (value > 0)


def test_no_hand_and_no_card_beats_the_most_points():
    from poker.hands import PointsHand
    for deck in (CARDS, [c for c in CARDS if c[0] in "AJQKT9"]):
        for five in itertools.combinations(deck, 5) if len(deck) < 30 else (random.Random(i).sample(deck, 5) for i in range(3000)):
            assert PointsHand.worth([c[0] for c in five]) == points(five) <= 49


def test_points_by_hand():
    def drawn(stacks, holes, board="3c4s6hJdJc"):
        h = rig(holes, board, stacks, "drawmaha49")
        while not h.done:
            legal = h.legal()
            if legal["draw"]:
                h.act(h.to_act, "draw", None, [])
            elif h.waiting:
                h.choose_runs(1)
            else:
                h.act(h.to_act, legal["raise"]["kind"] if legal["raise"] else "call", legal["raise"] and legal["raise"]["max"])
        return [(w["half"], w["seat"], w["amount"], w["hand"]) for w in h.wins]
    # Aces win Omaha and count 1 each; kings count nothing.
    assert drawn([21, 21], ["AsAh9cKdQd", "KsKhTd8h2c"]) == [("omaha", 1, 21, "Two pair"), ("points", 2, 21, "20 points")]
    # The same total: that half is split, the odd chip to the first left of the button.
    assert drawn([22, 22, 22], ["AsAh9cKdQd", "KsKhTdAdKc", "QsQhTs5h8c"]) == [("omaha", 1, 33, "Two pair"), ("points", 3, 33, "23 points")]
    assert drawn([21, 21], ["AsAh9cKdQd", "KsKhTdAdKc"]) == [("omaha", 1, 21, "Two pair"), ("points", 1, 11, "11 points"), ("points", 2, 10, "11 points")]
    # Nobody has a point: still a hand, so the half is shared and not given to the Omaha hand.
    assert drawn([20, 20], ["KsKhQdJhJs", "QsQhJdJcQc"], "3c4s6h7d8c") == [("omaha", 1, 20, "One pair"), ("points", 1, 10, "0 points"), ("points", 2, 10, "0 points")]


def test_blackjack_by_hand():
    # Kings leave 9 + 8 + 2 = 19; aces leave K, T, 9: bust. The one who is bust may still win the Omaha half.
    assert shown_down(["AsAh9cKdTd", "KsKh9d8h2c"], "3c4s6hJdJc", [21, 21], "omahajack") == [
        ("omaha", 1, 21, "Two pair"), ("blackjack", 2, 21, "19")]
    # both bust: all of it goes to the Omaha hand
    assert shown_down(["AsAh9cKdTd", "KsKh9dQhTc"], "3c4s6hJdJc", [21, 21], "omahajack") == [("omaha", 1, 42, "Two pair")]


def test_a_side_pot_has_its_own_blackjack():
    # Seat 1 is short and has 20. In the side pot the others are both bust, so seat 2's kings take all of it.
    assert shown_down(["AsAh9cAd2h", "KsKh9dQhTc", "QsQdTh9s8d"], "3c4s6hJdJc", [20, 50, 50], "omahajack") == [
        ("omaha", 1, 30, "Two pair"), ("blackjack", 1, 30, "12"), ("omaha", 2, 60, "Two pair")]


def test_three_parts_by_hand():
    def drawn(game, stacks, holes, board="3c4s6hJdJc"):
        h = rig(holes, board, stacks, game)
        while not h.done:
            legal = h.legal()
            if legal["draw"]:
                h.act(h.to_act, "draw", None, [])
            elif h.waiting:
                h.choose_runs(1)
            else:
                h.act(h.to_act, legal["raise"]["kind"] if legal["raise"] else "call", legal["raise"] and legal["raise"]["max"])
        return [(w["half"], w["seat"], w["amount"], w["hand"]) for w in h.wins]
    # The aces win Omaha, three queens the five cards. Left over: 9 K T, Q 9 8 and 9 8 2.
    holes = ["AsAh9cKdTd", "QsQhQd9h8s", "KsKh9d8h2c"]
    assert drawn("drawmajack", [21, 21, 21], holes) == [("omaha", 1, 21, "Two pair"), ("draw", 2, 21, "Three of a kind"), ("blackjack", 3, 21, "19")]
    assert drawn("drawmabacc", [21, 21, 21], holes) == [("omaha", 1, 21, "Two pair"), ("draw", 2, 21, "Three of a kind"),
                                                        ("bacc", 1, 11, "9"), ("bacc", 3, 10, "9")]
    # Two odd chips, one each to Omaha and the draw. Both bust: the last third goes to the Omaha hand.
    assert drawn("drawmabacc", [22, 22], holes[:2]) == [("omaha", 1, 15, "Two pair"), ("draw", 2, 15, "Three of a kind"), ("bacc", 1, 14, "9")]
    assert drawn("drawmajack", [22, 22], holes[:2]) == [("omaha", 1, 29, "Two pair"), ("draw", 2, 15, "Three of a kind")]


def test_three_parts_on_the_square():
    """As the cards lie: Ks 7h Kd / 2c Ad 3d / 9h 8s 5c."""
    h = rig(["KcKh4d5s2s", "QsQhQd9c8c", "AcAh9dTs6c"], "KsKd9h5c" + "7h2c3d8s" + "Ad", [22, 22, 22], SQUARE)
    seen = []
    while not h.done:
        legal, v = h.legal(), h.view(None)
        if not seen or seen[-1][0] != v["street"]:
            seen.append((v["street"], len(v["board"]), h.to_act))
        if legal["draw"]:
            h.act(h.to_act, "draw", None, [])
        else:
            h.act(h.to_act, "check" if legal["check"] else "call")
    assert seen == [("preflop", 0, 3), ("corners", 4, 1), ("draw", 4, 1), ("edges", 8, 1), ("centre", 9, 1)]  # the draw as in Drawmabacc: after the second betting, then the next cards at once
    # Kings with the top row, and 4 5 2 left over: 1. Queens with the same row leave Q 9 8: 7. Aces with a diagonal leave 9 T 6: 5.
    assert [(w["half"], w["seat"], w["amount"], w["hand"]) for w in h.wins] == [("omaha", 1, 10, "Four of a kind"), ("draw", 2, 10, "Three of a kind"), ("bacc", 2, 10, "7")]


@pytest.mark.parametrize("left", range(6))
def test_the_deck_may_run_out_in_the_middle_of_the_edges(left):
    """Four cards are dealt at once, so what is already dealt of them must not come again after the shuffle."""
    for seed in range(20):
        rng = random.Random(seed)
        h = Hand.new("h", SQUARE, [(i, 1000) for i in range(6)], 5, Stakes())
        while not h.done:
            legal = h.legal()
            if legal["draw"]:
                if h.to_act == 5:
                    h.left = h.left[:left]
                h.act(h.to_act, "draw", None, rng.sample(range(5), 2) if h.to_act < 5 else [])
            else:
                h.act(h.to_act, "check" if legal["check"] else "call")
        v = h.view(None)
        out = [c for held in h.held for c, _ in held] + [c["card"] for c in v["board"]]
        assert len(out) == len(set(out)) == 39 and sum(e["type"] == "reshuffle" for e in v["log"]) == (left < 5)


def test_the_square_has_no_hand_before_its_edges():
    from poker.hands import LineBaccHand, LineHand
    for kind in (LineHand, LineBaccHand):
        with pytest.raises(ValueError):
            kind.from_game("KcKh4d5s2s", "KsKd9h5c")
    assert SQUARE in ONCE and SEATS[SQUARE] == 6


@pytest.mark.parametrize("three, value", [("AsAhAd", 13), ("AsKd9c", 20), ("AsKdQc", 21), ("Ts9d2c", 21), ("Ts9d3c", None), ("As9dTc", 20), ("As5d5c", 21)])
def test_blackjack_values(three, value):
    from poker.hands import BaccHand, BlackjackHand
    cards = [three[i:i + 2] for i in (0, 2, 4)]
    ranks = [c[0] for c in cards]
    assert blackjack(cards) == value and BlackjackHand.worth(ranks) == (-1 if value is None else value)
    assert BaccHand.worth(ranks) == bacc(cards)


@pytest.mark.parametrize("game", GAMES)
def test_flips(game):
    h = Hand.new("h", game, [(1, 500), (2, 300), (3, 120)], 1, Stakes(), flip=100)
    assert h.done and sum(h.stacks().values()) == 920 and sum(w["amount"] for w in h.wins) == 300 and h.view(None)["kind"] == "flip"


def test_no_rabbit_before_the_draw():
    early = play(rig(["AsAh7c6d2s", "KsKhTd8d3c"], "2c7dTh", [100, 100], "drawmaha"), "2 fold")
    assert early.rest_of_board() == []  # a draw was still to come and would have changed them
    late = to_draw(["AsAh7c6d2s", "KsKhTd8d3c"], "2c7dTh" + "Jd" + "5h" + "9s")
    late.act(1, "draw", None, [0])
    late.act(2, "draw", None, [])
    play(late, "1 bet 20", "2 fold")
    assert faces(late.view(None)["board"]) == "2c7dTh5h" and faces(late.rest_of_board()) == "9s"


# ---- at the table

def at_the_draw(n=3, game="drawmaha", **over):
    t = make(n, games=[game], **over)
    host(t, "start")
    while not t.hand.legal()["draw"]:
        move(t, "call" if t.hand.legal()["call"] else "check")
    return t


def seen_by(t, i=None):
    """Card strings in all that a player is sent."""
    return set(re.findall(r'"([2-9TJQKA][cdhs])"', json.dumps(t.view_for(person(t, i).id, NOW))))


@pytest.mark.parametrize("game", DRAWS)
def test_the_draw_at_a_table(game):
    t = at_the_draw(game=game)
    a = t._actor()
    others = [p for p in t.people.values() if p is not a]
    mine = [s for s in t.view_for(a.id, NOW)["hand"]["players"] if s["seat"] == a.seat][0]["cards"]
    assert t.view_for(a.id, NOW)["legal"]["draw"] == {"max": 5, "open": True}
    for bad in ({"cards": [0, 1], "open": True}, {"cards": [0], "keep": True}, {}):
        assert code(move, t, "draw", **bad) == "illegal"
    old = t.turn_id
    move(t, "draw", cards=[1], open=True)
    assert t.turn_id != old and t._actor() is a
    card = t.hand.offer[1]
    for p in others:
        v = t.view_for(p.id, NOW)
        assert "legal" not in v and v["hand"]["to_act"] == a.seat and v["hand"]["street"] == "draw"
        s = next(s for s in v["hand"]["players"] if s["seat"] == a.seat)
        assert s["drew"] == [1] and [c.get("card") for c in s["cards"]] == [None] * 4 + [card]
        assert f'"{mine[1]["card"]}"' not in json.dumps(v) and mine[1]["salt"] not in json.dumps(v)
    assert t.view_for(a.id, NOW)["legal"]["draw_keep"] is True
    assert code(move, t, "draw_keep") == "illegal" and code(move, t, "draw_keep", keep=True, open=True) == "illegal"
    state, hand = json.loads(json.dumps(t.dump()))  # a restart in the middle of it
    u = Table.load(state, hand, Clock(), NOW)
    assert u.hand.offer == t.hand.offer and u.view_for(others[0].id, NOW)["hand"] == t.view_for(others[0].id, NOW)["hand"]
    move(u, "draw_keep", keep=False)
    assert u._actor() is not a and u.hand.view(None)["log"][-1] == {"type": "draw_keep", "seat": a.seat, "keep": False}


def test_out_of_time_stands_pat_and_keeps_the_open_card():
    t = at_the_draw(clock=Clock(bank=0))
    a = t._actor()
    move(t, "draw", cards=[0], open=True)
    card = t.hand.offer[1]
    t.tick(NOW + 31)
    assert t.hand.offer is None and t.hand.held[t.hand.seats.index(a.seat)][-1] == [card, True]
    b = t._actor()
    assert b is not a
    t.tick(NOW + 62)
    assert t.hand.drew[t.hand.seats.index(b.seat)] == [0] and t._actor() is not b


def test_somebody_who_leaves_at_the_draw_holds_up_nobody():
    t = at_the_draw()
    a = t._actor()
    move(t, "draw", cards=[0], open=True)
    t.command(a.id, {"type": "leave"}, NOW)
    assert t.hand.offer is None and t.hand.to_act != a.seat and t.hand.legal()["draw"]


def test_run_twice_is_asked_after_the_draw_and_the_log_has_counts_only():
    t = make(2, games=["drawmaha"], run_twice="ask")
    host(t, "start")
    for _ in range(40):
        legal = t.hand.legal()
        if t.asked:
            break
        if legal["draw"]:
            assert t.asked is None and not any(s["shown"] for s in t.hand.view(None)["players"])
            move(t, "draw", cards=[2], open=True)
        elif legal["draw_keep"]:
            move(t, "draw_keep", keep=t._actor().seat == 0)
        elif legal["raise"]:
            move(t, legal["raise"]["kind"], amount=legal["raise"]["max"])
        else:
            move(t, "call")
    assert t.asked and all(s["shown"] for s in t.hand.view(None)["players"])
    for pid in list(t.asked):
        t.command(pid, {"type": "run_twice", "yes": True}, NOW)
    now = NOW
    while t.hand:
        now += 2
        t.tick(now)
    assert len(t.history[-1]["boards"][1]) == 5 and {w["half"] for w in t.history[-1]["wins"]} == {"omaha", "draw"}
    acts = [e for e in t.events if e["event"] == "act" and e["action"].startswith("draw")]
    assert [(e["action"], e["count"]) for e in acts] == [("draw", 1)] * 2 and all(e["amount"] is None for e in acts)
    assert not re.search(r'"[2-9TJQKA][cdhs]"|salt|"open"|"keep"|draw_', json.dumps(t.events))


@pytest.mark.parametrize("game", DRAWS)
def test_random_draws_at_a_table_leak_nothing(game):
    """All that everybody is sent, after every step, against the engine's own cards."""
    for seed in range(12):
        rng = random.Random(seed)
        t = make(2 + seed % 5, games=[game], run_twice="ask")
        host(t, "start")
        seen, now, t0 = set(), NOW, {}
        while t.hand:
            legal, p = t.hand.legal(), t.hand.to_act is not None and t._actor()
            if legal["draw"]:
                away = rng.sample(range(5), rng.choice([0, 1, 1, 2, 4]))
                move(t, "draw", cards=away, **({"open": True} if len(away) == 1 else {}))
            elif legal["draw_keep"]:
                move(t, "draw_keep", keep=rng.random() < .5)
            elif t.asked:
                for pid in list(t.asked):
                    t.command(pid, {"type": "run_twice", "yes": True}, NOW)
            elif not p:
                now += 2
                t.tick(now)
            else:
                action, amount = choose(legal, rng, .05, 1)
                move(t, action, **({"amount": amount} if amount is not None else {}))
            if not t.hand:
                break
            h = t.hand
            seen |= {h.offer[1]} if h.offer else set()
            public = seen | {repr(c) for c in h.state.get_board_cards(0)} | (set(h._board(2)) if h.runs == 2 else set())
            public |= {c for i in h.shown for c, _ in h.held[i]}
            for i, seat in enumerate(h.seats):
                pid = t.dealt[seat]
                v = json.dumps(t.view_for(pid, now))
                own = {c for c, _ in h.held[i]}
                assert set(re.findall(r'"([2-9TJQKA][cdhs])"', v)) <= public | own
                for deck in h.decks:
                    assert {c for c, salt in zip(deck["cards"], deck["salts"]) if salt in v} <= public | own
