"""Another game than the hand before: the first decision gets the time the page takes to say so, and the words for it (static/call.js)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_evening import go
from test_table import NOW, host, make

STATIC = Path(__file__).parent.parent / "poker/static"


def test_only_a_change_gives_the_first_decision_more_time():
    t = make(3, games=["plo", "nlhe"], rotate_every=2, act_seconds=30, bomb=0)
    host(t, "start")
    times, games, now = [], [], NOW
    for _ in range(5):
        times.append(round(t.deadline - now, 3))
        games.append(t.hand.game)
        now = go(t, now)
        now = t.next_at
        t.tick(now)
    assert games == ["plo", "plo", "nlhe", "nlhe", "plo"]
    assert times == [30, 30, 30 + t.clock.call, 30, 30 + t.clock.call]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_words():
    read = lambda f: re.sub(r"^import.*$", "", (STATIC / f).read_text(), flags=re.M).replace("export ", "")
    table = (STATIC / "table.js").read_text()
    consts = "\n".join(re.search(rf"^{start}.*?;$", table, re.M | re.S).group() for start in ("const OMAHA", "const APART"))
    facts = re.search(r"^const factsOf.*?\}\);$", table, re.M | re.S).group()
    run = f"""import {{ FIVES, SPLIT }} from {json.dumps((STATIC / 'ending.js').as_uri())};\nconst gameName = (g) => g;
      const firstLines = (() => {{ {read('rules.js')}\nreturn firstLines; }})();\n{read('call.js')}
      const factsOf = (() => {{ {consts}
      const FIVE = ['draw', 'points', 'few'], squared = (g) => g === 'tesseract' ? 4 : /^tictac/.test(g) ? 3 : 0;\n{facts}
      return factsOf; }})();
      const N2 = {{nlhe: 2, pineapple: 3, plo: 4, plo5: 5, tictac: 4, tesseract: 4, sobacc: 7, sojack: 7, sodraw: 7, sodrawbacc: 7}};
      const is = (game, more = {{}}) => ({{game, double: false, bomb: false, ...more, facts: factsOf({{game, players: [{{cards: Array(N2[game] || 5)}}]}})}});
      const say = (a, b, line, known) => {{ const w = wordsOf(a && is(...a), is(...b), line, 'Maya', known); return w && [w.over, w.extra, w.about]; }};
      console.log(JSON.stringify([
        say(['drawmabacc'], ['drawmajack'], 'Priya chose Drawmajack'), say(['drawmajack'], ['drawmajack'], 'Priya chose Drawmajack'),
        say(['drawmaha'], ['drawmabacc'], 'Maya chose Drawmabacc'), say(['drawmabacc'], ['drawmaha']), say(['drawmaha'], ['drawmaha49'], 'Random game: Drawmaha 49'),
        say(['plo'], ['plo5'], 'Leo chose a random game: 5-Card Pot Limit Omaha'), say(['plo'], ['tictac']), say(['tictac'], ['tesseract']), say(['sobacc'], ['sojack']), say(['sodraw'], ['sodrawbacc']),
        say(['plo'], ['plo', {{bomb: true}}]), say(['plo', {{bomb: true}}], ['plo']), say(['plo', {{bomb: true}}], ['plo', {{bomb: true}}]), say(['plo'], ['plo', {{double: true}}]), say(['plo', {{double: true}}], ['plo']),
        say(['plo'], ['nlhe']), say(['nlhe'], ['plo']), say(['nlhe'], ['plo'], '', true), say(null, ['plo']), say(null, ['plo'], 'A chose B chose Pot Limit Omaha')]))"""
    out = json.loads(subprocess.run(["node", "--input-type=module"], input=run, stdout=subprocess.PIPE, text=True, check=True).stdout)
    two = "Your hand is exactly two of your own cards and three from the board"
    assert out == [
        ["Priya picked", "", "Now blackjack, not baccarat"], None,
        ["You picked", "", "Now also baccarat"], ["Now", "", "Now without baccarat"], ["Random game", "", "Now the most points, not the best five in hand"],
        ["Leo picked random", "", "Now five cards, not four"], ["Now", "", "Now a square of nine, not a row of five"], ["Now", "", "Now a square of sixteen, not a square of nine"], ["Now", "", "Now blackjack, not baccarat"], ["Now", "", "Now also baccarat"],
        ["Now", "Bomb pot", ""], None, None, ["Now", "Two boards", ""], ["Now", "One board", ""],
        ["Now", "", ""], ["Now", "", two], ["Now", "", ""], None, ["A chose B picked", "", two]]


def test_another_game_long_after_the_last_choice():
    """The host has ended dealer's choice: the log still has the line of a choice, but it is not about this hand. That once stopped the whole table."""
    out = subprocess.run(["node", "--input-type=module"], input=f"""const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : any), set: () => true, apply: () => any, construct: () => any }});
      for (const k of ['document', 'window', 'addEventListener', 'matchMedia', 'localStorage', 'CSS']) Object.defineProperty(globalThis, k, {{ value: any }});
      const {{ mountCall }} = await import({json.dumps((STATIC / 'call.js').as_uri())}), call = mountCall(any, any, {{}});
      const s = {{ log: [{{ at: 1, text: "Leo chose Hold'em" }}], people: [], you: {{}} }}, is = (hand, game) => ({{ hand, game, double: false, bomb: false, facts: {{ cards: 2, board: 0, parts: ['holdem'], acts: '' }} }});
      call.next(is(1, 'nlhe'), s, "Hold'em"); call.next(is(2, 'pineapple'), s, 'Pineapple'); console.log(call.holds() > 0);
      call.next({{ ...is(3, 'pineapple'), bomb: true }}, s, 'Pineapple'); console.log(call.holds() > 0)""", stdout=subprocess.PIPE, text=True, check=True).stdout
    assert out.split() == ["true", "true"]  # the second: a bomb pot between two choices
