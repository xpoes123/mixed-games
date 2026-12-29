"""From pot limit to no limit: where the page draws the line is the engine's own most in pot limit, and what it says and when (static/limits.js)."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from poker.engine import Hand, IllegalAction
from poker.games import Stakes

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
STATIC = Path(__file__).parent.parent / "poker/static"
DOES = {"no": "nlhe", "pot": "h2-pl"}  # the same game with either limit


def test_the_line_is_the_most_in_pot_limit():
    assert sum(play_both(seed) for seed in range(40)) > 100  # so often a bet could have been more


def play_both(seed):
    """The same hand with either limit, short stacks, straddles and bomb pots among them: `pot` in the one is `max` in the other, and one chip more is refused there only."""
    rng = random.Random(seed)
    seats = [(i, rng.choice([15, 90, 400, 1000, 5000])) for i in range(rng.randint(2, 5))]
    bomb = rng.choice([None, None, 50])
    free = Hand.new("h", DOES["no"], seats, 0, Stakes(), bomb=bomb)
    tied = Hand.load({**free.dump(), "game": DOES["pot"]})
    over = 0
    for _ in range(60):
        if free.done or free.to_act is None: break
        a, b, seat = free.legal(), tied.legal(), free.to_act
        assert tied.to_act == seat and (a["raise"] is None) == (b["raise"] is None)
        if r := a["raise"]:
            assert r["pot"] == b["raise"]["max"] <= r["max"]
            if r["pot"] < r["max"]:
                over += 1
                with pytest.raises(IllegalAction): Hand.load(tied.dump()).act(seat, r["kind"], r["pot"] + 1)
                Hand.load(free.dump()).act(seat, r["kind"], r["pot"] + 1)
            Hand.load(tied.dump()).act(seat, r["kind"], r["pot"])
        if r and rng.random() < .4: move = (r["kind"], rng.choice([r["min"], r["pot"]]))
        else: move = ("check" if a["check"] else "call",)
        for hand in (free, tied): hand.act(seat, *move)
    return over


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_when_it_asks_and_what_it_says():
    out = subprocess.run(["node", "--input-type=module"], input=f"""let clock = 1000; Object.defineProperty(performance, 'now', {{ value: () => clock }});
      const kept = {{}}; globalThis.sessionStorage = {{ getItem: (k) => kept[k] ?? null, setItem: (k, v) => {{ kept[k] = v; }} }};
      const {{ mountOver, overText, since, switched }} = await import({json.dumps((STATIC / 'limits.js').as_uri())});
      const s = (...games) => {{ const L = games.map((g, i) => ({{ hand: 'h' + i, game: g.replace('!', ''), kind: g.endsWith('!') ? 'flip' : undefined }})); return {{ hand: L.at(-1), history: L.slice(0, -1) }}; }};
      const say = (...g) => [switched(s(...g), s(...g).hand), since(s(...g))], done = s('plo', 'nlhe'); done.history.push(done.hand); // a hand that is over is in the history as well
      const o = mountOver(), at = (t, ...a) => {{ clock = t; return o.holds(...a); }}, now = s('plo', 'nlhe');
      console.log(JSON.stringify([
        [say('nlhe'), say('plo'), say('plo', 'nlhe'), say('plo', 'nlhe', 'nlhe'), say('nlhe', 'plo'), say('plo', 'plo5'), say('plo', 'nlhe!', 'nlhe'), say('plo', 'nlhe', 'plo!', 'nlhe'), say('plo', 'nlhe!'), say('plo', 'o4-nl'), say('nlhe', 'h2-pl'), say('nlhe', 'gone', 'plo'), [switched(done, done.hand), since(done)]],
        [at(1000, now, 100, 100), at(1000, now, 101, 100), at(1399, now, 101, 100), at(1798, now, 101, 100), at(2198, now, 101, 100), at(3000, now, 999, 100), at(3000, s('plo', 'nlhe', 'nlhe'), 999, 100)],
        [mountOver().holds(now, 101, 100), at(4000, s('nlhe', 'nlhe'), 101, 100), at(4000, s('plo', 'nlhe', 'plo', 'nlhe'), 101, 100), o.asking(), (o.reset(), o.asking()), at(9000, s('plo', 'nlhe', 'plo', 'nlhe'), 101, 100), at(9500, s('plo', 'nlhe', 'plo', 'nlhe'), 999, null)],
        [overText('All in for 2,000', 2000, 330, 0), overText('Raise to 71', 71, 70, 20), overText('Raise to 75', 75, 70, 20), overText('Bet 330', 330, 100, 0), overText('Bet 110', 110, 100, 0)]]))""",
        stdout=subprocess.PIPE, text=True, check=True).stdout
    when, presses, later, words = json.loads(out)
    no, pot, same = "No limit", "Pot limit", ""
    assert when == [[same, None], [same, None], [no, "h1"], [same, "h1"], [pot, None], [same, None], [no, "h2"], [same, "h1"], [same, None], [no, "h1"], [pot, None], [pot, None], [no, "h1"]]
    # exactly the most: sent. One chip more: held, a double-click too, and each such press starts the wait again. Then never again
    assert presses == [False, True, True, True, False, False, False]
    assert later == [False, False, True, True, False, True, False]
    assert words == ["No limit now. All in for 2,000, 6x the pot", "No limit now. Raise to 71, more than the pot", "No limit now. Raise to 75, 1.1x the pot", "No limit now. Bet 330, 3.3x the pot", "No limit now. Bet 110, 1.1x the pot"]
