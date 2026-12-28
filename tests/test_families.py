"""Games shown as one entry with a number of cards (static/families.js) differ in nothing but that number. Those with words split the same way."""
import re
from pathlib import Path

from poker.games import GAMES, READY, SPLITS


def test_the_games_of_a_family_differ_only_in_the_number_of_cards():
    source = (Path(__file__).parent.parent / "poker/static/families.js").read_text()
    families = re.findall(r'\{ name: "(\w+)", title: "[^"]+", sizes: \[(.*)\] \}', source)
    assert families
    for name, sizes in families:
        pairs = re.findall(r'\[(\d), "(\w+)"\]', sizes)
        assert len(pairs) > 1 and all(game in READY for _, game in pairs), name

        def rest(game):
            streets = GAMES[game]["streets"]
            return {**GAMES[game], "name": "", "streets": [(streets[0][0], "", *streets[0][2:]), *streets[1:]]}
        assert all(len(GAMES[game]["streets"][0][1]) == int(n) and rest(game) == rest(pairs[0][1]) for n, game in pairs), name


def test_the_games_with_a_word_all_split_their_cards():
    source = (Path(__file__).parent.parent / "poker/static/families.js").read_text()
    [sizes] = re.findall(r'\{ name: "SOHE", what: "With", title: "[^"]+", sizes: \[(.*)\] \}', source)
    assert [game for _, game in re.findall(r'\["([^"]+)", "(\w+)"\]', sizes)] == list(SPLITS) and set(SPLITS) <= set(READY)
    table = (Path(__file__).parent.parent / "poker/static/table.js").read_text()
    apart = dict((g, (int(cut), int(cards))) for g, cut, cards in re.findall(r"(\w+): \[(\d), '(?:[^'\\]|\\.)+', '[^']+', (\d)\]", table))
    [(cut, cards)] = re.findall(r"Object\.entries\(FIVES\)\.map\(\(\[game, five\]\) => \[game, \[(\d), '(?:[^'\\]|\\.)+', gameName\(five\), (\d)\]\]", table)  # the ones that split two and five
    [fives] = re.findall(r"FIVES = \{([^}]*)\}", (Path(__file__).parent.parent / "poker/static/ending.js").read_text())
    apart |= {g: (int(cut), int(cards)) for g in re.findall(r"(\w+):", fives)}
    assert apart == {g: (kind.cut, len(GAMES[g]["streets"][0][1])) for g, kind in SPLITS.items()}, "static/table.js says something else"
