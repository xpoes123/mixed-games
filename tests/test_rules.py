"""Every game that can be dealt has its rules on the page."""
import re
from pathlib import Path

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
