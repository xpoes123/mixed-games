"""Win chances in all ins (poker/static/chances.js) against the engine: every ending of a real hand is played out, with the hand's own open cards."""
import copy
import json
import os
import random
import re
from itertools import combinations

import pytest

from poker.engine import CARDS, Hand
from poker.games import BOARD, Stakes
from test_engine import choose_cards, drawable
from test_review import STATIC, node

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
PARTS = {"nlhe": None, "pineapple": None, "irish": None, "plo": None, "plo5": None, "plo6": None, "plo8": ["high", "low"], "bigo": ["high", "low"], "tictac": ["line"], "tesseract": ["line4"], "drawmaha": ["omaha", "draw"], "drawmaha49": ["omaha", "points"], "omahabac": ["omaha", "bacc"], "omahajack": ["omaha", "blackjack"], "sohe": ["omaha", "holdem"], "sobacc": ["omaha", "holdem", "bacc"], "sojack": ["omaha", "holdem", "blackjack"], "sodraw": ["omaha", "holdem", "draw"], "sodrawbacc": ["omaha", "holdem", "draw", "bacc"],
         "drawmabacc": ["omaha", "draw", "bacc"], "drawmajack": ["omaha", "draw", "blackjack"], "tictacbacc": ["line", "draw", "bacc"], "pass49": ["omaha", "points", "few"]}
SQUARES = ("tictac", "tictacbacc", "tesseract")
SPOTS = int(os.environ.get("SPOTS", 2))  # for each game and street
BIG = Stakes(small_blind=500, big_blind=1000)  # so that odd chips do not show


def js(spots):
    """What the page would show: [shares] for each [parts, hands, board, log]."""
    return node("""
import { chances, refused } from "%s/chances.js";
import { readFileSync } from "node:fs";
performance.now = () => 0; // a slow machine must not count fewer boards
const out = [];
for (const [parts, hands, board, log, dice] of JSON.parse(readFileSync(0, "utf8"))) out.push(await chances(parts, hands, board, refused(log), undefined, undefined, dice));
console.log(JSON.stringify(out));
""" % STATIC, spots)


def open_cards(view):
    """What everybody sees on the table: what the page hands over, and the seats in the same order."""
    live = [p for p in view["players"] if not p["folded"]]
    return [PARTS[view["game"]], [[c.get("card") for c in p["cards"]] for p in live], [c["card"] for c in view["board"]], view["log"]], [p["seat"] for p in live]


def all_in(game, street, rng, players=3, flip=None):
    """A hand where everybody is all in on this street, all hands lie open and board cards are due."""
    while True:
        hand = Hand.new("h", game, [(i, 40000) for i in range(players)], 0, BIG, ask_runs=True, flip=flip)
        while not hand.done and hand.waiting != "runs":
            if choose_cards(hand, rng):
                continue
            legal = hand.legal()
            if not flip and hand.view(None)["street"] != "draw" and rng.random() < .1 and legal["call"] and players > 2 and game != "pass49":  # there `endings` would swap a card that somebody passed on before they folded
                hand.act(hand.to_act, "fold")
            elif legal["draw"]:
                away = rng.sample(drawable(legal), rng.choice([0, 1, 1, 1, 2, 3]))
                hand.act(hand.to_act, "draw", cards=away, flag=len(away) == 1)
            elif legal["draw_keep"]:
                hand.act(hand.to_act, "draw_keep", flag=rng.random() < .5)
            elif legal["raise"] and hand.view(None)["street"] == street:
                hand.act(hand.to_act, legal["raise"]["kind"], legal["raise"]["max"])
            else:
                hand.act(hand.to_act, "check" if legal["check"] else "call")
        if hand.waiting == "runs" and len(hand.dump()["decks"]) == 1:
            return hand


def endings(hand, few=None, rng=None):
    """The same hand with other cards on top of the deck. What is swapped away was closed: in the deck, folded or thrown away."""
    view, base = hand.view(None), hand.dump()
    seen = set(re.findall(r'"card": "(\w\w)"', json.dumps(view)))
    closed, places = [c for c in CARDS if c not in seen], hand.left[:BOARD[hand.game] - len(view["board"])]
    for end in [rng.sample(closed, len(places)) for _ in range(few)] if few else combinations(closed, len(places)):
        dump = copy.deepcopy(base)
        cards = dump["decks"][0]["cards"]
        for i, c in zip(places, end):
            j = cards.index(c)
            cards[i], cards[j] = cards[j], cards[i]
        yield Hand.load(dump)


def public(hand):
    return {k: v for k, v in hand.view(None).items() if k != "seals"}


def played(hands, seats):
    """Each seat's share of the pot, on average, as the engine pays it."""
    won, n = dict.fromkeys(seats, 0), 0
    for hand in hands:
        hand.choose_runs(1)
        assert hand.done
        pot = sum(w["amount"] for w in hand.wins)
        for w in hand.wins:
            won[w["seat"]] += w["amount"] / pot
        n += 1
    return [won[s] / n for s in seats]


@pytest.mark.parametrize("game", [g for g in PARTS if g not in SQUARES])
def test_every_ending_as_the_engine_pays_it(game):
    rng, spots, want = random.Random(game), [], []
    for street in ("flop", "turn"):
        for n in range(SPOTS if street == "turn" else max(1, SPOTS // 2)):
            hand = all_in(game, street, rng, players=2 + n % 2 if street == "flop" else 3)
            spot, seats = open_cards(hand.view(None))
            assert all(c for h in spot[1] for c in h)  # nothing is closed any more, so no draw is to come
            spots.append(spot)
            want.append(played(endings(hand), seats))
    for got, w in zip(js(spots), want, strict=True):
        assert sum(got) == pytest.approx(1)
        far = max(abs(a - b) for a, b in zip(got, w, strict=True))
        print(f"{game}: {100 * far:.4f} points")
        assert far < .0005


@pytest.mark.parametrize("game", ["tictac", "tictacbacc"])
def test_the_square(game):
    """With only the centre to come every ending counts, with the edges to come as well it is a large sample."""
    rng = random.Random("square" + game)
    for street, some in (("edges", None), ("edges", None), ("edges", None), ("corners", int(os.environ.get("PLAYOUTS", 700)))):
        hand = all_in(game, street, rng)
        spot, seats = open_cards(hand.view(None))
        assert len(spot[2]) == (8 if street == "edges" else 4)
        got, want = js([spot])[0], played(endings(hand, some, rng) if some else endings(hand), seats)
        assert sum(got) == pytest.approx(1) and max(abs(a - b) for a, b in zip(got, want, strict=True)) < (.09 if some else .0005)


def test_the_square_of_sixteen():
    """Four cards or twelve are to come: too many ways to count them all, here and in the page."""
    rng = random.Random("tesseract")
    for street, out in (("sides", 12), ("sides", 12), ("corners", 4)):
        hand = all_in("tesseract", street, rng)
        spot, seats = open_cards(hand.view(None))
        assert len(spot[2]) == out
        got, want = js([spot])[0], played(endings(hand, int(os.environ.get("PLAYOUTS", 500)), rng), seats)
        assert sum(got) == pytest.approx(1) and max(abs(a - b) for a, b in zip(got, want, strict=True)) < .1


@pytest.mark.parametrize("game", ["omahabac", "drawmajack"])
def test_before_the_flop(game):
    """Too many boards to count them all, here and in the page. A flip is the only way to see drawmajack hands open before the flop."""
    rng = random.Random(game)
    hand = all_in(game, "preflop", rng, flip=40000 if game == "drawmajack" else None)
    spot, seats = open_cards(hand.view(None))
    want = played(endings(hand, int(os.environ.get("PLAYOUTS", 500)), rng), seats)
    got = js([spot])[0]
    print(game, got, want)
    assert max(abs(a - b) for a, b in zip(got, want, strict=True)) < .09


@pytest.mark.parametrize("game", PARTS)
def test_the_next_cards_change_nothing(game):
    """Hands with the same open cards and other cards to come are the same to every viewer, and so are the numbers."""
    rng = random.Random(game + "x")
    hand = all_in(game, "corners" if game in SQUARES else "flop", rng)
    others = list(endings(hand, 6, rng))
    assert all(public(o) == public(hand) for o in others)
    assert len({json.dumps(x) for x in js([open_cards(o.view(None))[0] for o in others])}) == 1
    after = []
    for o in others:
        o.choose_runs(1)
        after.append(json.dumps([c["card"] for c in o.view(None)["board"]]))
    assert len(set(after)) > 1  # and other cards did come


def test_it_only_has_what_it_is_given():
    source = (STATIC / "chances.js").read_text()
    assert re.findall(r"^import .*from \"(.*)\";$", source, re.M) == ["./review-worker.js"]
    assert not re.search(r"fetch|WebSocket|document|window|localStorage|globalThis|import\(|postMessage|seals|rabbit", source)


@pytest.mark.parametrize("game", ["drawmaha", "drawmaha49", "drawmabacc", "drawmajack", "tictacbacc", "sodraw", "sodrawbacc"])
def test_nothing_is_open_before_the_draw(game):
    """So there is no number either: until the last draw somebody's hand is closed, or it is somebody's turn."""
    for seed in range(8):
        rng = random.Random(seed)
        hand, draws = Hand.new("h", game, [(i, 40000) for i in range(3)], 0, BIG, ask_runs=True), 0
        while not hand.done and hand.waiting != "runs":
            view = hand.view(None)
            if view["street"] in ("preflop", "split", "flop", "corners", "draw"):
                assert (hand.to_act is not None or hand.to_pass) and any(c.get("down") for p in view["players"] for c in p["cards"])
                draws += view["street"] == "draw"
            legal = hand.legal()
            if choose_cards(hand, rng):
                continue
            if legal["draw"]:
                hand.act(hand.to_act, "draw", cards=rng.sample(drawable(legal), 1), flag=True)
            elif legal["draw_keep"]:
                hand.act(hand.to_act, "draw_keep", flag=False)
            elif legal["raise"]:
                hand.act(hand.to_act, legal["raise"]["kind"], legal["raise"]["max"])
            else:
                hand.act(hand.to_act, "check" if legal["check"] else "call")
        assert draws


def test_the_rules():
    def one(parts, hands, board, log=()):
        return js([[parts, hands, board, list(log)]])[0]
    full = ["2c", "2d", "7h", "8s", "9c"]
    omaha_draw = one(["omaha", "draw"], [["Ah", "Ad", "3c", "4d", "6s"], ["Ks", "Kh", "Kd", "4c", "5h"]], full)
    assert omaha_draw == [.5, .5]  # aces up for Omaha, three kings in the hand
    bust = one(["omaha", "draw", "blackjack"], [["Ah", "Ad", "Tc", "Td", "5s"], ["Ks", "Kh", "Tc", "Qd", "4h"]], full)
    assert bust == [1, 0]  # both over 21: that third goes to the Omaha hand. The own five: aces and tens
    log = [{"type": "draw_open", "seat": 0, "card": {"card": "Qc"}}, {"type": "draw_keep", "seat": 0, "keep": False}]
    spot = [["omaha", "draw"], [["Qh", "Qd", "3c", "4d", "6s"], ["Ks", "Kh", "3d", "4c", "5h"]], ["2c", "2d", "7h", "8s"]]
    assert one(*spot, log)[0] < one(*spot)[0]  # one queen less can come
    assert one(*spot, [*log, {"type": "reshuffle", "deck": 1}]) == one(*spot)


@pytest.mark.parametrize("game", ["nlhe", "plo", "omahajack"])
def test_side_pots_in_chips(game, monkeypatch):
    """Three all in with different stacks: the page's chips are the engine's, pot by pot, and the pots told after the hand are those before it."""
    rng, new = random.Random(game + "side"), Hand.new
    monkeypatch.setattr(Hand, "new", lambda i, g, seats, *a, **k: new(i, g, [(s, 20000 * (s + 1)) for s, _ in seats], *a, **k))
    hand = next(h for h in iter(lambda: all_in(game, "flop", rng), None) if len(h.view(None)["pots"]) > 1 and all(not p["folded"] for p in h.view(None)["players"]))
    view = hand.view(None)
    (parts, hands, board, log), seats = open_cards(view)
    won, n = dict.fromkeys(seats, 0), 0
    for end in endings(hand):
        end.choose_runs(1)
        for w in end.wins:
            won[w["seat"]] += w["amount"]
        n += 1
    assert end.view(None)["pots"] == view["pots"]
    pots = [{"amount": p["amount"], "who": [seats.index(s) for s in p["seats"]]} for p in view["pots"]]
    got = node("""
import { chances } from "%s/chances.js";
import { readFileSync } from "node:fs";
performance.now = () => 0; // all 561 boards, as in js(): cut short on a slow machine it is a sample, and off by some per cent
const [parts, hands, board, pots] = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(await chances(parts, hands, board, [], () => true, pots)));
""" % STATIC, [parts, hands, board, pots])
    assert got == pytest.approx([won[s] / n for s in seats], abs=3)
