"""Recipes: every game with a name is one, and the page says the same about all of them as the server. What is dealt from them: test_mix.py."""
import json
import shutil
import subprocess
from itertools import chain, combinations, product
from pathlib import Path

import pytest

from poker import recipes as mix
from poker.games import READY, game
from poker.hands import halves, hand_type

ROOT = Path(__file__).parent.parent
# As they were written by hand before there were recipes. A game that changes here is another game: old hands of it would be read by new rules.
NAMED = json.loads((ROOT / "tests/named_games.json").read_text())


def subsets(x):
    return list(chain.from_iterable(combinations(x, n) for n in range(len(x) + 1)))


def anything():
    """Every set of toggles, those that do not go together too."""
    for cards, board, limit in product(mix.CARDS, mix.BOARDS, mix.LIMIT):
        for steps, parts in product(subsets(mix.STEPS), subsets(mix.PARTS)):
            yield mix.recipe(cards, board, steps, parts, limit)


@pytest.mark.parametrize("game", NAMED)
def test_every_game_with_a_name_is_a_recipe_with_the_same_rules(game):
    r = mix.of(game)
    assert mix.key_of(r) == game and mix.of(mix.MIX["named"][game]) is None  # one key for one recipe
    assert json.loads(json.dumps(mix.rules(r))) | {"name": NAMED[game]["name"]} == NAMED[game]


def test_all_named_games_are_there():
    assert set(NAMED) == set(READY) == set(mix.MIX["named"])


def test_a_key_stands_for_one_recipe():
    every = mix.every()
    keys = {mix.key_of(r): r for r in every}
    assert len(keys) == len(every) > 4000
    for key, r in keys.items():
        assert mix.of(key) == r and 2 <= len(key) <= mix.LONGEST and set(key) <= set("abcdefghijklmnopqrstuvwxyz0123456789-")
        assert mix.seats(r) >= 4 and key in mix.MIX["named"] or "-" in key or key[0] in "hos"
    for bad in ("", "o5-", "-o5", "o5-bacc-five", "o5-five-five", "o5-draw-pass", "O5", "o5 ", "o5-draw-pl", "h2", "o5-xx", "s5-2x-9", "x" * 41, None, 5, ["o5"], "holdem", "lhe", "random"):
        assert mix.of(bad) is None, bad


def test_the_parts_have_hands():
    for r in mix.every():
        types = [hand_type(name) for name in mix.hands(r)]
        assert (list(halves(types)) == r.halves or len(types) == 1) and [t.cut for t in types if hasattr(t, "cut")] == [r.cut] * bool(r.cut)
        assert sum(street[2] for street in mix.streets(r)) == sum(r.deals) and len(mix.streets(r)) <= 10


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_says_the_same_about_every_set_of_toggles():
    code = f"""import * as m from "file://{ROOT}/poker/static/recipes.js"; import {{ readFileSync }} from "node:fs";
      const said = (t) => {{ const r = m.recipe(t); return [m.keyOf(r), r.steps.join(), r.parts.join(), r.limit, m.seats(r), m.doubles(r), [2, 5, 6, 9].map((n) => m.against(r, n)), JSON.stringify(m.recipeOf(m.keyOf(r))) === JSON.stringify(r), [2, 3, 4, 5, 6].map((n) => [m.mayReshuffle(r, n), m.mayReshuffle(r, n, 2)])]; }};
      console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(said)));"""
    every = list(dict.fromkeys(anything()))
    ask = [{"cards": r.cards, "board": r.board, "steps": r.steps[::-1], "parts": r.parts[::-1], "limit": r.limit} for r in every]
    page = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(ask), capture_output=True, text=True, check=True).stdout)
    assert len(page) == len(every)
    for r, said in zip(every, page):
        assert said == [mix.key_of(r), ",".join(r.steps), ",".join(r.parts), r.limit, mix.seats(r), mix.doubles(r), [mix.against(r, n) for n in (2, 5, 6, 9)], mix.fits(r),
                        [[mix.may_reshuffle(r, n), mix.may_reshuffle(r, n, 2)] for n in range(2, 7)]], r


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_knows_the_same_facts_of_every_game():
    keys = [mix.key_of(r) for r in mix.every()]
    code = f"""import {{ gameOf, titleOf }} from "file://{ROOT}/poker/static/recipes.js"; import {{ readFileSync }} from "node:fs";
      console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((k) => {{ const g = gameOf(k); return g && [g.own, g.split, g.omaha, g.cards, g.cut, g.side, g.full, g.two, g.double, g.dice, g.draw, g.pass, g.auction, g.discard, titleOf(g.recipe)]; }})));"""
    page = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps([*keys, "stud", "nope", "o5-xx"]), capture_output=True, text=True, check=True).stdout)
    assert page[-3:] == [None] * 3
    for key, said in zip(keys, page):
        g = game(key)
        r = g.recipe
        assert said == [key not in NAMED, r.halves if len(r.parts) > 1 else None, "omaha" in r.parts, g.cards, g.cut, r.side, g.board, g.two, g.double, g.dice,
                        "draw" in r.steps, "pass" in r.steps, g.auction, r.cards == "pineapple", mix.title(r)], key
