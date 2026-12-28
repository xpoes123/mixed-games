"""Every game that can be dealt has its rules on the page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from poker.games import AUCTIONS, FIVES, GAMES, READY, may_reshuffle

STATIC = Path(__file__).parent.parent / "poker/static"


def test_every_game_has_rules():
    source = (Path(__file__).parent.parent / "poker/static/rules.js").read_text()
    told = dict(re.findall(r"^  (\w+): (\[.*)", source, re.M))
    assert set(told) == set(READY) - set(FIVES)  # those are put together from the parts: the next test reads them
    for game, text in told.items():
        cards = len(GAMES[game]["streets"][0][1])
        if game in AUCTIONS:  # the last card comes from the middle
            assert "AUCTION(" in text and ("POT" in text) == (GAMES[game]["limit"] == "pot")
            continue
        assert ("DRAW" in text or "FIVE" in text) == (len(GAMES[game]["hands"]) > 1 and cards == 5 and game != "pass49")  # both say five cards
        word = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven"}[cards]
        assert "DRAW" in text or "FIVE" in text or word in text.split(".")[0]
        assert ("POT" in source.split(f"  {game}: ")[1].split("],\n")[0]) == (GAMES[game]["limit"] == "pot")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_first_lines_of_a_game_are_there_and_short():
    """They stand between the top seat and the one beside it. Every game but Hold'em has them."""
    source = (Path(__file__).parent.parent / "poker/static/rules.js").read_text()
    code = re.sub(r"^import.*$", "", source, flags=re.M).replace("export ", "")
    code = f"import {{ FIVES, SPLIT }} from {json.dumps((STATIC / 'ending.js').as_uri())};\nconst gameName = (g) => ({json.dumps({g: GAMES[g]['name'] for g in GAMES})})[g];\n" + code + "\nconsole.log(JSON.stringify(Object.fromEntries(Object.keys(FIRST).map((g) => [g, firstLines(g)]))));"
    lines = json.loads(subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True).stdout)
    assert set(lines) == set(READY) - {"nlhe"}
    for game, two in lines.items():
        assert 0 < len(two) < 3 and all(x and len(x) <= 80 for x in two), game


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_draw_says_that_cards_come_back():
    """Wherever the deck can run out the rules say from how many players on, and nowhere else."""
    source = re.sub(r"^import.*$", "", (STATIC / "rules.js").read_text(), flags=re.M).replace("export ", "")
    code = f"import {{ FIVES, SPLIT }} from {json.dumps((STATIC / 'ending.js').as_uri())};\nconst gameName = (g) => g;\n{source}\nconsole.log(JSON.stringify(Object.fromEntries({json.dumps(READY)}.map((g) => [g, told(g)]))));"
    texts = json.loads(subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True).stdout)
    for game in READY:
        said = [x for x in texts[game] if "the deck can run out" in x]
        first = next((n for n in range(2, 7) if may_reshuffle(game, n)), None)
        assert len(said) == (first is not None) and (first is None or said[0].startswith(f"With {first} players")), game
