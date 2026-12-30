"""What the craps page says about prices, the edge and the next roll is what poker/craps.py does."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from poker import craps

PAGE = Path(craps.__file__).parent / "static/crapsbets.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def page(code, data=None):
    run = f"import * as b from {json.dumps(PAGE.as_uri())};\nconst data = {json.dumps(data)};\nconsole.log(JSON.stringify({code}));"
    return json.loads(subprocess.run(["node", "--input-type=module"], input=run, stdout=subprocess.PIPE, text=True, check=True).stdout)


def test_prices_and_edges():
    rate, edge = page("[b.RATE, b.EDGE]")
    want = {"pass": craps.LINE, "come": craps.LINE, "field": craps.FIELD[3], "field2": craps.FIELD[2], "field12": craps.FIELD[12], "seven": craps.SEVEN, **craps.BONUS,
            **{f"h{n}": r for n, r in craps.HARD.items()}, **{f"n{n}": r for n, r in craps.PLACE.items()}, **{f"o{n}": r for n, r in craps.ODDS.items()}}
    assert {k: tuple(v) for k, v in rate.items()} == want
    assert edge == {("n" + k if k.isdigit() else k.replace("hard", "h")): v for k, v in craps.EDGE.items()}


def some_bets(r, point, made):
    n = lambda: r.randint(1, 40)  # noqa: E731
    b = {"place": {str(k): n() for k in craps.NUMBERS if r.random() < .4}, "hard": {str(k): n() for k in craps.HARD if r.random() < .4}}
    b |= {k: n() for k in ("pass", "field", "seven", "small", "tall", "all") if r.random() < .5}
    if point and "pass" in b and r.random() < .6: b["odds"] = n()
    if point and r.random() < .5: b["come"] = n()
    b["comes"] = {str(k): {"bet": n(), **({"odds": n()} if r.random() < .5 else {})} for k in craps.NUMBERS if r.random() < .3}
    return craps.tidy(b)


def test_what_it_says_of_the_next_roll():
    """The gold and red amounts on the numbers. A hardway is left out but for the 7, as the page cannot know if a total comes the hard way."""
    r, asked, want = random.Random(5), [], []
    for _ in range(600):
        point = r.choice((None, *craps.NUMBERS))
        made = r.sample(craps.NUMBERS, r.randint(0, 4))
        on, bets, dice = r.random() < .5, some_bets(r, point, made), (r.randint(1, 6), r.randint(1, 6))
        counted = bets if sum(dice) == 7 else {k: v for k, v in bets.items() if k != "hard"}
        result = craps.throw({"p": counted}, point, dice, {"p"} if on else (), made)[0].get("p", {})
        asked.append([bets, point, on, sum(dice), made])
        want.append(craps.net_of(result) if result else 0)
    assert page("data.map(([bets, point, on, n, made]) => b.net(b.flat(bets), point, on, n, made) || 0)", asked) == want


def test_a_bet_keeps_its_place_on_the_wire():
    assert page("['n6','h8','o5','pass','all'].map((k) => b.wire(k, 7))") == [
        {"bet": "place", "number": 6, "amount": 7}, {"bet": "hard", "number": 8, "amount": 7}, {"bet": "odds", "number": 5, "amount": 7}, {"bet": "pass", "amount": 7}, {"bet": "all", "amount": 7}]
