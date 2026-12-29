"""What of a player's own settings goes to another device, and what is taken from there (static/prefs.js); and their own bet buttons."""
import json
import subprocess
from pathlib import Path

STATIC = Path(__file__).parents[1] / "poker" / "static"
RUN = """
const kept = new Map(Object.entries(%s));
globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)) };
globalThis.document ??= { querySelector() {}, documentElement: { dataset: {}, style: { setProperty() {} } }, addEventListener() {}, hidden: false };
globalThis.addEventListener ??= () => {}; globalThis.window ??= globalThis; globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {} });
const { pack, unpack, ownBets, goodBets } = await import("file://%s/prefs.js"), { cfg } = await import("file://%s/looks.js");
const out = (x) => console.log(JSON.stringify(x));
%s
"""


def js(code, **kept):
    p = subprocess.run(["node", "--input-type=module", "-e", RUN % (json.dumps({k.replace("__", "."): json.dumps(v) for k, v in kept.items()}), STATIC, STATIC, code)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


LOOK = {"cloth": "pond", "deck": "2", "unit": "bb", "vol": .3, "mute": True, "odds": "pct", "left": True, "notify": True, "bets": {"pre": ["min", 2.2, 2.5, 3], "post": [.25, .5, 1, 2]}}
MINE = {"poker-table": LOOK, "poker__cards": {"Omaha": "plo5"}, "poker__flip": {"pick": 1, "chips": 500}, "poker__tables": [{"code": "secret"}]}


def test_what_goes_along_comes_out_the_same_and_nothing_else_goes():
    sent = js("out(pack())", **MINE)
    got = json.loads(sent)
    assert set(got) == {"poker-table", "poker.cards", "poker.flip"} and "secret" not in sent and "notify" not in sent
    assert {k: got["poker-table"][k] for k in LOOK if k != "notify"} == {k: v for k, v in LOOK.items() if k != "notify"}
    there = js(f"out([unpack({json.dumps(sent)}), Object.fromEntries(kept)])")
    assert there[0] is True and json.loads(there[1]["poker.cards"]) == {"Omaha": "plo5"}
    look = json.loads(there[1]["poker-table"])
    assert look["cloth"] == "pond" and look["bets"] == LOOK["bets"] and look["notify"] is False



def test_games_lists_and_stars_go_along_as_far_as_there_is_room():
    few = {"poker__stars": ["plo", "tictac"], "poker__own": [{"name": "Mine", "key": "x-6-3x2"}], "poker__lists": [{"name": "Night", "games": ["nlhe", "plo"], "names": {}}], "poker__played": ["nlhe"]}
    got = json.loads(js("out(pack())", **MINE, **few))
    assert {k: got[k] for k in got if k not in ("poker-table", "poker.cards", "poker.flip")} == {k.replace("__", "."): v for k, v in few.items()}
    many = {"poker__stars": [f"m{i}-" + "x" * 20 for i in range(60)], "poker__own": [{"name": "\u00e4" * 24, "key": f"{i}" + "k" * 60} for i in range(30)]}
    sent = js("out(pack())", **MINE, **many)
    got = json.loads(sent)
    assert len(sent) <= 3000 and len(json.dumps({"id": 99999, "type": "move", "prefs": sent}, ensure_ascii=False).encode()) <= 4096
    assert "poker-table" in got and 0 < len(got["poker.own"]) < 30 and got["poker.own"] == many["poker__own"][:len(got["poker.own"])]


def test_what_is_not_ours_is_left_out():
    bad = {"poker-table": {"cloth": "<img>", "deck": 4, "vol": 7, "left": "yes", "bets": {"pre": [1], "post": []}, "__proto__x": 1, "unit": "bb"}, "poker.tables": [1], "evil": "x", "poker.cards": {"a": {"b": 1}}, "poker.flip": ["x"]}
    ok, kept = js(f"out([unpack({json.dumps(json.dumps(bad))}), Object.fromEntries(kept)])")
    look = json.loads(kept["poker-table"])
    assert ok and set(kept) == {"poker-table"} and look["cloth"] == "classic" and look["unit"] == "bb" and look["bets"] is None and look["left"] is False and "__proto__x" not in look
    for junk in ("", "[]", "null", "{", "7", '"x"', "x" * 5000):
        assert js(f"out([unpack({json.dumps(junk)}), kept.size])") == [False, 0]
    assert js("out([unpack(undefined), unpack({}), kept.size])") == [False, False, 0]


def test_own_bet_buttons_keep_between_the_least_and_the_most():
    ask = "out([ownBets(true, {min: 40, max: 2000, of: (f) => f * 100, blinds: (n) => n * 20}), ownBets(false, {min: 40, max: 100, of: (f) => f * 100, blinds: (n) => n * 20}), ownBets(false, {min: 60, max: 5000, of: (f) => f * 100, blinds: (n) => n * 20})])"
    pre, pot, deep = js(ask, **MINE)
    assert pre == [["Min", 40], ["2.2x", 44], ["2.5x", 50], ["3x", 60]]
    assert pot == [["1/2", 50]]  # pot limit: the pot is the button after these, and 1/4 is less than the least
    assert deep == [["Pot", 100], ["2 pots", 200]]
    assert js(ask) == [None, None, None]
