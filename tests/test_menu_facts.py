"""What the menu says about each game (static/games.js), against the rules the engine deals by, and every worked example against poker/hands.py."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from pokerkit import Card, StandardHighHand

from poker.games import GAMES, READY, SINGLES, SPLITS, game as game_of
from poker.hands import FOUR, describe, hand_type
from poker.house import GAMES as HOUSE_GAMES
from test_table import NOW, all_pass, host, make, move, through

STATIC = Path(__file__).parent.parent / "poker/static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
KIND = {"StandardHighHand": "holdem", "OmahaHoldemHand": "omaha", "OmahaEightOrBetterLowHand": "eight", "LineHand": "line", "Line4Hand": "line4", "HoldemTwoHand": "two", "OmahaFourHand": "four", "OwnHighHand": "five", "OwnRestHand": "five", "OmahaRestHand": "omaha5",
        "PointsHand": "points", "FewPointsHand": "low", "BaccHand": "bacc", "LineBaccHand": "bacc", "BlackjackHand": "jack", "BaccRestHand": "bacc", "BlackjackRestHand": "jack"}
STREET = {"preflop": "cards", "discard": "away", "first pass": "pass3", "second pass": "pass2", "third pass": "pass1", "sides": "sides4", "middle": "middle4"}  # the others have the engine's own names
THREE = ((0, 0), (2, 0), (0, 2), (2, 2), (1, 0), (0, 1), (2, 1), (1, 2), (1, 1))  # as FOUR in hands.py: column and row of each card in the order they are dealt


@pytest.fixture(scope="module")
def menu():
    code = f"""import * as G from {json.dumps(str(STATIC / "games.js"))};
        const all = Object.keys(G.FACTS), pics = {{}}, short = {{}};
        for (const id of all) short[id] = [2, 3, 4, 5, 6].map((n) => [false, true].map((d) => G.runsShort(id, n, d)));
        for (const id of all) pics[id] = [...(G.FACTS[id].steps || "").split(" ").filter(Boolean).map((s) => G.stepPic(s, id))];
        console.log(JSON.stringify({{facts: G.FACTS, steps: G.STEPS, parts: G.PARTS, types: G.TYPES, type: Object.fromEntries(all.map((id) => [id, G.typeOf(G.FACTS[id])])), short, pics}}));"""
    return json.loads(subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True).stdout)


def test_every_game_is_in_the_menu_with_its_steps(menu):
    assert set(menu["facts"]) == set(READY) | set(HOUSE_GAMES) | {"ofc"}
    for game, pics in menu["pics"].items():
        assert all(p.startswith("<svg") for p in pics) and "NaN" not in "".join(pics) and "undefined" not in "".join(pics), game
    assert all(20 < len(f["kin"]) <= 92 for f in menu["facts"].values())


@pytest.mark.parametrize("game", READY)
def test_the_facts_are_those_of_the_rules(menu, game):
    f, rules = menu["facts"][game], GAMES[game]
    assert f["hand"] == len(rules["streets"][0][1]) and f.get("lot", 0) == game_of(game).auction
    assert f["board"] == {5: "row", 9: "sq3", 16: "sq4"}[game_of(game).board]
    assert f["parts"] == [KIND[h] for h in rules["hands"]] and menu["type"][game] == ("one", "two", "three")[min(len(rules["hands"]), 3) - 1]
    assert f.get("split") == (SPLITS[game].cut if game in SPLITS else None)
    steps = [{"flop": "all", "turn": "die1", "river": "die2"}[s[0]] if game == "crayfish" and s[0] != "preflop" else STREET.get(s[0], s[0]) + "4" * (s[0] == "corners" and game_of(game).board == 16) for s in rules["streets"]]
    if game_of(game).recipe.discard == 2:
        steps = [s + "2" * (s == "away") for s in steps]
    if game_of(game).auction:
        steps = ["one", "bid", "pick", *steps[1:]]
    assert f["steps"].split() == steps
    bets = [s[4] != "none" for s in rules["streets"]]
    assert [bool(menu["steps"][s][1]) for s in steps] == ([False, False] if game_of(game).auction else []) + bets
    draws = {"discard": "away", "pass3": "pass", True: "draw", "die": "die"}
    assert f.get("act") == next((draws[s[3]] for s in rules["streets"] if s[3] in draws), None)
    left = [h for h in rules["hands"] if KIND[h] in ("bacc", "jack")]
    assert f.get("hollow", 0) == 3 * bool(left)
    assert f.get("goal") == next(({"p": 49, "b": 9, "j": 21}[KIND[h][0]] for h in rules["hands"] if KIND[h] in ("points", "bacc", "jack")), None)


NAMES = {"Flush": "Flush", "One pair": "Pair of ", "Two pair": "Two pair", "Three of a kind": "Three "}
WORDS = dict(zip("23456789TJQKA", "twos threes fours fives sixes sevens eights nines tens jacks queens kings aces".split()))


@pytest.mark.parametrize("game", READY)
def test_the_example_is_right(menu, game):
    """For every part of the pot: these cards are the best there are, no others, and they make what it says."""
    ex, rules = menu["facts"][game]["ex"], GAMES[game]
    you, board = ex["you"].split(), ex["board"].split()
    size = {5: None, 9: THREE, 16: FOUR}[game_of(game).board]
    assert len(board) == game_of(game).board and len(you) == len(rules["streets"][0][1]) - game_of(game).recipe.discard == len(rules["streets"][0][1]) - len(ex.get("out", "").split())
    you += ex.get("mate", "").split()  # in a team the cards of both
    everything = [*you, *board, *ex.get("out", "").split()]
    assert len(set(everything)) == len(everything)
    if size:  # from the order one reads it in to the order it is dealt in
        side = int(len(board) ** .5)
        board = [board[r * side + c] for c, r in size]
    assert len(ex["use"]) == len(rules["hands"])
    for (own, common, says), name in zip(ex["use"], rules["hands"]):
        kind, own, common = hand_type(name), own.split(), common.split()
        assert set(own) <= set(you) and set(common) <= set(board)
        best = kind.from_game("".join(you), "".join(board))
        if best.low:
            assert says == describe(best) and {str(c) for c in best.cards} == {str(c) for c in Card.parse("".join(own + common))}
            continue
        if hasattr(best, "value"):
            numbers = [int(n) for n in re.findall(r"\d+", says)]
            total = numbers[len(own)]
            assert not common and sum(numbers[:len(own)]) == total and numbers[-1] == best.value
            assert [kind.worth([c[0]]) % 10 if "Bacc" in name else kind.worth([c[0]]) for c in own] == numbers[:len(own)]
            if KIND[name] in ("bacc", "jack"):
                assert set(own) | set(ex["use"][0][0].split()) == set(you[SPLITS[game].cut if game in SPLITS else 0:])
            continue
        assert len(own) + len(common) == 5 and {str(c) for c in best.cards} == {str(c) for c in Card.parse("".join(own + common))}
        label = StandardHighHand("".join(own + common)).entry.label.value
        assert says.startswith(NAMES[label]), (says, label)
        many = [r for r in WORDS if sum(c[0] == r for c in own + common) > 1]
        assert label not in ("One pair", "Three of a kind") or says.endswith(WORDS[many[0]])


@pytest.mark.parametrize("game", SINGLES)
@pytest.mark.parametrize("n", [2, 3, 4, 5, 6])
def test_it_says_when_discards_come_back(menu, game, n):
    """Everybody stays in and draws five: the engine shuffles discards back in exactly when the menu says that it can."""
    for double in (False, True)[:1 + (game_of(game).double)]:
        t = make(n, games=[game, "nlhe" if game != "nlhe" else "plo"], double=double, choice="hand")
        host(t, "start")
        t.command(t.choosing["person"], {"type": "choose_game", "game": game, "double": double}, NOW)
        if not t.hand:
            t.tick(t._deal_at())
        assert t.hand.game == game and t.hand.double == double
        again, now, cut = False, through(t, NOW + 60), SPLITS[game].cut if game in SPLITS else 0
        while t.hand:
            hand = t.hand
            legal = hand.legal() if not t.passing else {}
            if t.passing:
                all_pass(t, now)
            elif legal.get("pick"):
                move(t, legal["pick"]["do"], now, cards=list(range(legal["pick"]["count"])))
            elif legal["draw"]:
                move(t, "draw", now, cards=list(range(cut, cut + 5)))
            else:
                move(t, "check" if legal["check"] else "call", now)
            again = again or any(e["type"] == "reshuffle" for e in hand.log)
        assert menu["short"][game][n - 2][double] == again
