"""Every game that can be dealt has its rules on the page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from poker import house
from poker.games import GAMES, READY, game as game_of, may_reshuffle

STATIC = Path(__file__).parent.parent / "poker/static"


def rules(what: str):
    """Something of static/rules.js, asked of the file itself. What it loads wants a page: `any` is one that does nothing."""
    code = f"const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : any), set: () => true, apply: () => any, construct: () => any }}); for (const k of ['document', 'window', 'addEventListener', 'matchMedia', 'localStorage']) Object.defineProperty(globalThis, k, {{ value: any }}); const R = await import({json.dumps((STATIC / 'rules.js').as_uri())}), M = await import({json.dumps((STATIC / 'recipes.js').as_uri())}); console.log(JSON.stringify({what}));"
    return json.loads(subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True).stdout)


def test_every_game_has_rules():
    source = (Path(__file__).parent.parent / "poker/static/rules.js").read_text()
    told = dict(re.findall(r"^  (\w+): (\[.*)", source.split("const DICED")[0], re.M))
    assert set(told) == {g for g in READY if game_of(g).recipe.cards != "sohe5"}  # those are put together from the parts: the next test reads them
    for game, text in told.items():
        cards = len(GAMES[game]["streets"][0][1])
        if game_of(game).auction:  # the last card comes from the middle
            assert "AUCTION(" in text and ("POT" in source.split(f"  {game}: ")[1].split("],\n")[0]) == (GAMES[game]["limit"] == "pot")
            continue
        assert ("DRAW" in text or "FIVE" in text) == (len(GAMES[game]["hands"]) > 1 and cards == 5 and game not in ("pass49", "bigo"))  # both say five cards
        word = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven"}[cards]
        assert "DRAW" in text or "FIVE" in text or word in (text if game_of(game).team else text.split(".")[0])
        assert ("POT" in source.split(f"  {game}: ")[1].split("],\n")[0]) == (GAMES[game]["limit"] == "pot")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_first_lines_of_a_game_are_there_and_short():
    """They stand between the top seat and the one beside it. Every game but Hold'em has them."""
    lines = rules(f"Object.fromEntries({json.dumps(READY)}.map((g) => [g, R.firstLines(g)]).filter(([, two]) => two))")
    assert set(lines) == set(READY) - {"nlhe"}
    for game, two in lines.items():
        assert 0 < len(two) < 3 and all(x and len(x) <= 80 for x in two), game


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_draw_says_that_cards_come_back():
    """Wherever the deck can run out the rules say from how many players on, and nowhere else."""
    texts = rules(f"Object.fromEntries({json.dumps(READY)}.map((g) => [g, R.told(g)]))")
    for game in READY:
        said = [x for x in texts[game] if "the deck can run out" in x]
        first = next((n for n in range(2, 7) if may_reshuffle(game, n)), None)
        assert len(said) == (first is not None) and (first is None or said[0].startswith(f"With {first} players")), game


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_game_that_somebody_put_together_has_its_first_lines_too():
    lines = rules("Object.keys(M.MIX.cards).flatMap((cards) => Object.keys(M.MIX.steps).flatMap((s) => [[], ['bacc', 'fewest'], ['five', 'jack', 'most']].map((parts) => M.recipe({ cards, steps: [s, 'auction'], parts })))).filter((r) => !M.against(r)).map((r) => R.firstLines(M.keyOf(r)))")
    assert len(lines) > 10 and all(len(two) == 2 and all(x and len(x) <= 80 and "undefined" not in x for x in two) for two in lines), lines


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_round_with_a_bank_says_what_surprises_people():
    """Before the first bet, and first in the rules. The numbers are those of poker/house.py."""
    first = rules("Object.fromEntries(['blackjack', 'baccarat'].map((g) => [g, R.firstLines(g)]))")
    assert all(len(two) == 2 and all(0 < len(x) <= 90 for x in two) for two in first.values())
    assert first["baccarat"][0] == f"Banker wins pay {100 - house.FEE} for 100. A tie gives your bet back." and house._pay("hand", 20) == 30
    assert "3 to 2" in first["blackjack"][0] and "every 17" in first["blackjack"][0]
    source = (STATIC / "rules.js").read_text().split("const BANK = {")[1].split("\n};")[0]
    jack, bacc = source.split('"baccarat": ')
    assert "Two packs, shuffled" in jack and "One pack, shuffled" in bacc and [house.GAMES[g]["packs"] for g in ("blackjack", "baccarat")] == [2, 1]
    assert "Split aces are played on" in jack and f"bet on the tie pays {house.TIE} to 1" in bacc and f"keeps {house.FEE} %" in bacc and bacc.index("commission") < bacc.index("Aces count")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_when_the_lines_of_a_bank_are_there():
    """From the start of betting until your own bet, or the cards, once in a browser. The bank sees them too, who watches does not."""
    code = f"""const kept = {{}}; globalThis.localStorage = {{ getItem: (k) => kept[k] ?? null, setItem: (k, v) => (kept[k] = v) }};
      const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : any), set: () => true, apply: () => any, construct: () => any }});
      for (const k of ["document", "window", "addEventListener", "matchMedia"]) globalThis[k] ??= any;
      const {{ mountFirst }} = await import({json.dumps((STATIC / "evening.js").as_uri())});
      const s = (phase, said = false, watching = false, hand = "a") => ({{ hand: null, you: {{ id: "me", seat: 0, watching }}, house: {{ hand, game: "baccarat", phase, players: [{{ person: "me", seat: 0, said }}, {{ person: "x", seat: 1, said: true }}] }} }});
      const see = (...L) => {{ delete kept["poker.played"]; const f = mountFirst(); return L.map((x) => !!f.get(x)); }};
      console.log(JSON.stringify([see(s("bets"), s("bets"), s("bets", true), s("bets", false, false, "b")), see(s("bets"), s("play"), s("bets", false, false, "b")), see(s("bets", false, true)), see(s("play")), see(s("bets"), {{ hand: null, house: null, you: {{ id: "me" }} }})]));"""
    out = subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-600:]
    assert json.loads(out.stdout) == [[True, True, False, False], [True, False, False], [False], [False], [True, False]]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_game_says_what_it_is_in_one_line():
    code = f"""const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : any), set: () => true, apply: () => any, construct: () => any }});
      for (const k of ["document", "window", "addEventListener", "matchMedia", "localStorage"]) globalThis[k] ??= any;
      const m = await import({json.dumps((STATIC / "evening.js").as_uri())}); console.log(JSON.stringify({json.dumps(list(READY))}.map((g) => m.inShort(g)))); process.exit(0);"""
    out = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr[-600:]
    for game, line in zip(READY, json.loads(out.stdout), strict=True):
        assert 20 < len(line) <= 95 and line.endswith("."), (game, line)  # two lines on the smallest phone
