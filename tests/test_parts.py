"""What the felt says of a game: the parts of its pot and what one does in it (static/parts.js), for every recipe there is."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from poker import recipes

STATIC = Path(__file__).parent.parent / "poker/static"
WORDS = {"omaha": "Omaha", "low": "Low, 8 or better", "holdem": "Hold'em", "five": "Draw hand", "bacc": "Bacc", "jack": "Jack", "most": "Most points", "fewest": "Fewest points"}


def said(asked):
    run = f"""import {{ readFileSync }} from "node:fs";
      const {{ partsOf, partsText, partsHtml }} = await import({json.dumps((STATIC / 'parts.js').as_uri())});
      console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([k, o]) => {{ const p = partsOf(k, o); return p && [p.pot, p.acts, partsText(p), partsHtml(p)]; }})))"""
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", run], input=json.dumps(asked), capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_game_says_all_its_parts():
    all_ = recipes.every()
    for r, p in zip(all_, said([[recipes.key_of(r), {}] for r in all_]), strict=True):
        key = recipes.key_of(r)
        if p is None:
            assert len(r.parts) == 1 and r.board == "row" and (not r.steps and not r.discard or key == "teamplo"), key
            continue
        pot, acts, text, _ = p
        n = len(r.parts) if r.board in ("two", "nines") and {"five", "most", "fewest"} & {*r.parts} else 0  # two boards, and a part that needs none: paid once, the others once on each board
        share = lambda x: f" 1/{n}" if n and x in ("five", "most", "fewest") else ""
        assert pot == [("Own five" if x == "five" and "draw" not in r.steps else "Draw" if x == "five" and n else "High" if x == "omaha" and "low" in r.parts else WORDS[x]) + share(x) for x in r.parts], key
        assert not n or acts[0].endswith(f" 1/{2 * n} a board"), key
        assert (any(x.startswith("Draw") for x in pot) or "One draw" in acts) == ("draw" in r.steps), key
        assert ("Pass 3-2-1 cards" in acts, "Auction" in acts, "Dice" in acts, any(x == "Two boards" or "a board" in x for x in acts)) == ("pass" in r.steps, "auction" in r.steps, r.board == "dice", r.board in ("two", "nines")), key
        assert all(x in text for x in pot + acts), key


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_words():
    two = {"double": True}
    tictac, plain, both, bacc, nothing = said([["tictac", two], ["nlhe", {}], ["nlhe", two], ["tictacbacc", two], ["no-such-game", {}]])
    assert tictac[:3] == [["Omaha"], ["Two boards"], "The pot goes to Omaha only. Two boards"] and "Omaha only" in tictac[3]
    assert plain is None and nothing is None and both[2] == "The pot goes to Hold'em only. Two boards"
    assert bacc[:2] == [["Omaha", "Draw 1/3", "Bacc"], ["Others 1/6 a board"]] and "only" not in bacc[3]
    pass49, one = said([["pass49", two], ["tictacbacc", {}]])
    assert pass49[0][1:] == ["Most points 1/3", "Fewest points 1/3"] and pass49[1][0] == "Omaha 1/6 a board" and one[:2] == [["Omaha", "Draw hand", "Bacc"], []]
