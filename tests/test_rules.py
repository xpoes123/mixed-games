"""Every game that can be dealt has its rules on the page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from poker.games import AUCTIONS, GAMES, READY


def test_every_game_has_rules():
    source = (Path(__file__).parent.parent / "poker/static/rules.js").read_text()
    told = dict(re.findall(r"^  (\w+): (\[.*)", source, re.M))
    assert set(told) == set(READY)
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
    code = re.sub(r"^import.*$", "", source, flags=re.M).replace("export ", "") + "\nconsole.log(JSON.stringify(Object.fromEntries(Object.keys(FIRST).map((g) => [g, firstLines(g)]))));"
    lines = json.loads(subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True).stdout)
    assert set(lines) == set(READY) - {"nlhe"}
    for game, two in lines.items():
        assert 0 < len(two) < 3 and all(x and len(x) <= 80 for x in two), game
