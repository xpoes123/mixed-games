"""Outs (poker/static/outs.js) against the engine: every card that can come next is really dealt, and what the page would say is worked out from open cards only."""
import json
import os
import random
import re

import pytest

from poker.engine import CARDS
from poker.games import READY
from poker.hands import hand_type
from test_chances import PARTS, SQUARES, all_in, endings, open_cards, public
from test_review import STATIC, node

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
SPOTS = int(os.environ.get("SPOTS", 3))  # for each game and street
AUCTIONS = {"auction": "nlhe", "auctionplo": "plo", "auctionbacc": "drawmabacc"}  # the same showdown
OFFERED = [g for g in PARTS if g != "tesseract"]
SETTLED = {"draw", "points", "few"}


def js(spots, me=0):
    """[{now, next, sorted}] for each [parts, hands, board, log]."""
    return node("""
import { nextCard, oneDue, sorted } from "%s/outs.js";
import { refused } from "%s/chances.js";
import { readFileSync } from "node:fs";
const out = [];
for (const [parts, hands, board, log, square, me] of JSON.parse(readFileSync(0, "utf8"))) {
  const t = performance.now(), got = nextCard(parts, hands, board, refused(log), square), ms = performance.now() - t;
  out.push({ due: oneDue(square, board.length), now: got.now, next: Object.fromEntries(got.next), ms, sorted: (parts || ["high"]).map((_, k) => { const s = sorted(got, k, me); return { ...s, lose: Object.fromEntries(s.lose) }; }) });
}
console.log(JSON.stringify(out));
""" % (STATIC, STATIC), [[*s, 3 if s[0] and s[0][0] == "line" else 0, me] for s in spots])


def paid(hand, seats, parts):
    """Each seat's share of each part, as the engine paid it."""
    k = len(parts or [1])
    names = [None] if k == 1 else ["omaha" if p == "line" else p for p in parts]
    whole = sum(w["amount"] for w in hand.wins) / k
    got = [[sum(w["amount"] for w in hand.wins if w["seat"] == s and w["half"] == name) for s in seats] for name in names]
    return [[x / whole for x in row] for row in got]


def merged(shares, busted):
    """What the page says part by part, put together as the engine names it: a part nobody has a hand for is in the first one."""
    first = [sum(shares[k][i] for k in [0, *busted]) for i in range(len(shares[0]))]
    return [first, *([0] * len(shares[0]) if k in busted else row for k, row in enumerate(shares) if k)]


def spots(game, street, players=3):
    rng = random.Random(f"{game} {street}")
    return [all_in(game, street, rng, players=players if n % 2 else 2) for n in range(SPOTS)]


@pytest.mark.parametrize("game", OFFERED)
def test_every_last_card_as_the_engine_pays_it(game):
    hands = spots(game, "edges" if game in SQUARES else "turn")
    given = [open_cards(h.view(None)) for h in hands]
    for hand, got, ((parts, _, board, _), seats) in zip(hands, js([g[0] for g in given]), given, strict=True):
        assert got["due"] and len(board) == (8 if game in SQUARES else 4)
        told, n = got["next"], 0
        for end in endings(hand):
            end.choose_runs(1)
            card = end.view(None)["board"][-1]["card"]
            want = paid(end, seats, parts)
            busted = [k for k, row in enumerate(want) if k and not any(row)]
            for a, b in zip(merged(told[card], busted), want, strict=True):
                assert a == pytest.approx(b, abs=.01), (game, card)
            n += 1
        assert n == len(told)  # every card that nobody can see is counted, no other


@pytest.mark.parametrize("game", [g for g in OFFERED if g not in SQUARES and g != "pass49"])
def test_who_is_ahead_on_the_turn(game):
    """With two cards to come it is about the next one only: whose hand is best with four board cards, by the engine's own hand types."""
    from poker.games import GAMES
    kinds = [hand_type(t) for t in GAMES[game]["hands"]]

    def best(kind, hands, board):
        got = {}
        for i, h in enumerate(hands):
            try:
                got[i] = kind.from_game("".join(h), "".join(board))
            except ValueError:
                pass  # bust
        top = [i for i, x in got.items() if x == max(got.values())]
        return [(i in top) / len(top) if top else 0 for i in range(len(hands))]
    given = [open_cards(h.view(None))[0] for h in spots(game, "flop")]
    for got, (_, hands, board, _) in zip(js(given), given, strict=True):
        assert got["due"] and len(board) == 3
        for shares, b in [(got["now"], board), *((x, [*board, c]) for c, x in got["next"].items())]:
            want = [best(kind, hands, b) for kind in kinds]
            assert shares == [pytest.approx(row if any(row) else want[0]) for row in want]


def test_every_game_is_thought_of():
    assert {*PARTS, *AUCTIONS, "crayfish", "teamplo"} == set(READY)  # Crayfish: the board is all there before the dice
    one = node('import { oneDue } from "%s/outs.js"; console.log(JSON.stringify([0, 3, 4].map((s) => [...Array(17).keys()].filter((n) => oneDue(s, n)))));' % STATIC, None)
    assert one == [[3, 4], [8], []]  # five in a row, the square of nine, the square of sixteen: never where several cards come at once


def test_the_words_of_each_side():
    """A pair against a flush draw that has a pair of its own to hit: 9 hearts, less the one that is out, and so on, counted by hand."""
    behind = [None, [["Ah", "Kh"], ["Qs", "Qd"]], ["2h", "7h", "9c", "3s"], []]
    out = sorted([r + "h" for r in "3456789TJQ" if r != "7"] + ["As", "Ad", "Ac", "Ks", "Kd", "Kc"])
    [me], [other], [third] = js([behind]), js([behind], 1), js([behind], -1)
    assert me["sorted"][0]["state"] == "behind" and sorted(me["sorted"][0]["win"]) == out and not me["sorted"][0]["split"] and not me["sorted"][0]["lose"]
    assert other["sorted"][0]["state"] == "ahead" and not other["sorted"][0]["win"] and sorted(other["sorted"][0]["lose"]["0"]) == out
    assert third["sorted"][0]["state"] == "watching" and sorted(third["sorted"][0]["lose"]["0"]) == out
    [split] = js([[None, [["2c", "2d"], ["3s", "3d"]], ["Td", "Jc", "Qh", "Ks"], []]])  # a straight on the board is everybody's
    assert sorted(split["sorted"][0]["split"]) == sorted(r + x for r in "A9" for x in "cdhs") and split["sorted"][0]["win"] == ["2h", "2s"]
    [dead] = js([[None, [["2h", "3d"], ["As", "Ad"]], ["Ac", "Ah", "Kh", "9s"], []]])
    assert dead["sorted"][0] == {"state": "behind", "win": [], "split": [], "lose": {}}


def alive(*spot):
    return node("""
import { stillAlive } from "%s/outs.js";
import { readFileSync } from "node:fs";
console.log(JSON.stringify(await stillAlive(...JSON.parse(readFileSync(0, "utf8")))));
""" % STATIC, spot)


def test_needs_both_cards():
    assert alive(None, [["2h", "3h"], ["As", "Ad"]], ["Ac", "Kh", "9s"], [], 0, 0) is True  # running fours and fives make a wheel
    assert alive(None, [["2h", "3d"], ["As", "Ad"]], ["Ac", "Ah", "Kh"], [], 0, 0) is False


@pytest.mark.parametrize("game", OFFERED)
def test_closed_cards_leave_no_trace(game):
    """Folded, thrown away, passed on or next in the deck: swap them for others, and every viewer's page says the same. Nor is any of them missing from the lists."""
    rng, found = random.Random(game + "outs"), 0
    while found < 3:
        hand = all_in(game, "edges" if game in SQUARES else "flop", rng, players=4)
        view = hand.view(None)
        if game != "pass49" and not any(p["folded"] for p in view["players"]):
            continue
        found += 1
        spot, _ = open_cards(view)
        others = list(endings(hand, 5, rng))
        assert all(public(o) == public(hand) for o in others)
        got = js([open_cards(o.view(None))[0] for o in [hand, *others]])
        assert len({json.dumps([x["now"], x["next"]]) for x in got}) == 1
        seen = {*(c for h in spot[1] for c in h), *spot[2], *(e["card"]["card"] for e in spot[3] if e["type"] == "draw_open")}
        assert {*CARDS} - seen <= set(got[0]["next"])  # the folded ones are on it like any other
        folded = [s for s, p in zip(hand.seats, view["players"], strict=True) if p["folded"]]
        for seat in folded:  # also for who folded: their own page has their cards, and the lists are made without them
            own = {c["card"] for p in hand.view(seat)["players"] if p["seat"] == seat for c in p["cards"]}
            assert len(own) >= 2 and own <= set(got[0]["next"])


def test_it_only_has_what_lies_open():
    source, table = (STATIC / "outs.js").read_text(), (STATIC / "table.js").read_text()
    assert re.findall(r"^import .*from \"(.*)\";$", source, re.M) == ["./chances.js", "./review-worker.js"]
    assert not re.search(r"fetch|WebSocket|window|localStorage|globalThis|import\(|postMessage|seals|rabbit|\bS\b", source)
    [body] = re.findall(r"function helpful\((.*?)\n  }\n", table, re.S)  # what the table hands over: the hands still in, and cards that are face up
    assert not re.search(r"\bme\(\)|H\.board|H\.players|hand\.board|rEl|S\.hand|S\.rabbit|S\.sweats|send\(", body)
    assert "contains('up')" in body


def test_nothing_about_outs_is_sent():
    from pathlib import Path
    for f in ("table.py", "engine.py", "server.py", "watch.py"):
        assert "outs" not in re.findall(r"[a-z]+", (Path(STATIC).parent / f).read_text())


def test_it_is_quick():
    given = [open_cards(all_in(g, "flop", random.Random(5), players=6).view(None))[0] for g in ("plo6", "drawmabacc")]
    assert max(x["ms"] for x in js(given)) < 250  # 5 or so on a free machine

