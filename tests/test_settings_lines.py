"""What the lines of the host's settings say (static/lines.js), and that a page sends only what was changed on it."""
import json
import random
import subprocess
from pathlib import Path

from poker.games import DOUBLE, READY
from poker.presets import LIST, OFF, PRESETS
from poker.table import Settings
from test_flip_roll import send, view
from test_table import host, make

STATIC = Path(__file__).parents[1] / "poker" / "static"
ASK = """
import { changed, coming, kindOf, LINES, pressed, relevant, says, waits } from "file://%s/lines.js";
import { extras } from "file://%s/extras.js";
import { setCents } from "file://%s/money.js";
import { readFileSync } from "node:fs";
const { states, changes, data, tables } = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify({
  says: states.map((s) => { setCents(s.table.cents); return says(coming(s), 21, (id) => id.toUpperCase()); }),
  waits: states.map((s) => ["stakes", "straddle", "title"].filter((k) => waits(s, [k]))),
  kinds: tables.map((t) => { const { games, table = null, near, differs } = kindOf(data, t); return { games, table, near, lines: relevant(t, differs), on: extras(t).map((x) => x.key),
    press: Object.fromEntries([...Object.keys(data.games).map((x) => [x, pressed(data, t, { games: x })]), ...Object.keys(data.tables).map((x) => [x, pressed(data, t, { table: x })])]) }; }),
  all: LINES,
  sent: changes.map(([a, b, keys]) => changed(a, b, keys)),
}));
""" % (STATIC, STATIC, STATIC)


def ask(states=(), changes=(), tables=()):
    p = subprocess.run(["node", "--input-type=module", "-e", ASK], input=json.dumps({"states": list(states), "changes": list(changes), "tables": list(tables), "data": LIST}), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def test_the_lines_say_what_the_server_has():
    plain, full, cents = make(3), make(3), make(3, cents=True, stakes={"small_blind": 25, "big_blind": 50})
    host(full, "settings", games=["nlhe", "plo"], choice="orbit", bomb=7.5, bounty_card=25, hot_streak=10, side="squid", side_amount=100, rake=2.5, rake_cap=60, credit=5000, act_seconds=60, bank_seconds=120, title="Friday")
    host(cents, "settings", act_seconds=None, side="stand", side_amount=1050, rotate_every=4, games=["nlhe", "plo"], bank_seconds=0)
    a, b, c = ask([view(t) for t in (plain, full, cents)])["says"]
    big = full.stakes["big_blind"]
    assert a["games"] == "NLHE" and a["who"] == "In order" and {a[k] for k in ("credit", "rake", "card", "streak", "side", "bomb")} == {"Off"}
    assert (b["games"], b["who"], b["bomb"], b["card"], b["streak"], b["side"], b["rake"], b["credit"], b["time"], b["name"]) == (
        "2 of 21", "The button, once around", f"{round(7.5 * big)} each", "25", "10", "Squid, 100", "2.5%, up to 60", "5,000", "1 min, bank 2 min, pick 30 s", "Friday")
    assert (c["blinds"], c["side"], c["time"], c["who"]) == ("0.25/0.50", "Stand-up, 10.50", "No limit", "In order, every 4 hands")


def test_what_waits_is_said_and_only_where_it_differs():
    t = make(3)
    host(t, "start")
    host(t, "settings", stakes={"small_blind": 50, "big_blind": 100}, straddle=t.straddle)
    v = view(t)
    got = ask([v, {k: x for k, x in v.items() if k != "next_settings"}])  # the second: a server from before
    assert got["says"][0]["blinds"] == "50/100" and got["says"][1]["blinds"] != "50/100" and got["waits"] == [["stakes"], []]


def test_a_page_sends_what_was_changed_and_two_pages_do_not_undo_each_other():
    t = make(3)
    host(t, "start")
    boss, before = t.people[t.host], {**t._settings()}
    first, second = {**before, "stakes": {**before["stakes"], "big_blind": 500}, "straddle": True}, {**before, "hot_streak": 50}
    one, two, none = ask(changes=[[before, first, ["stakes"]], [before, second, ["hot_streak", "stakes"]], [before, {**before}, list(before)]])["sent"]
    assert one == {"stakes": first["stakes"]} and two == {"hot_streak": 50} and none == {}
    send(t, boss, "settings", **one)
    send(t, boss, "settings", **two)
    assert t.new_settings["stakes"]["big_blind"] == 500 and t.new_settings["hot_streak"] == 50


BASE = {k: v for k, v in make(3)._settings().items()}
KIND = {id: {**BASE, **p["settings"]} for id, p in PRESETS.items()}
# At tables from before: the three there were until 29 December.
_SOME = {"throws": True, "sweat": True, "run_twice": "ask", "match": True, "ofc": "off", "craps": False, "side": "off", "bounty_card": 0, "hot_streak": 0}
_HOME = {**_SOME, "games": ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"], "choice": "hand", "bomb": 5, "bomb_dice": "both", "double": True, "house": True, "side_bets": False, "build": "host",
         "flips": True, "openface": True, "roll": "ask", "peel": "big", "pay_to_see": True, "straddle": False, "red_black": True}
OLD = {"simple": {**_SOME, "games": ["nlhe", "pineapple", "plo"], "choice": "off", "bomb": 0, "bomb_dice": "off", "double": False, "house": False, "side_bets": False, "build": "off", "flips": False, "openface": False, "roll": "off", "peel": "off", "pay_to_see": False, "straddle": False, "red_black": False},
       "home": _HOME, "all": {**_HOME, "games": list(READY), "side_bets": True, "straddle": True}}


def kinds(*tables):
    return ask(tables=tables)["kinds"]


def pair(k):
    return k["games"], k["table"]


def test_a_table_from_before_is_shown_as_its_pair_or_as_custom():
    simple, home, everything, only, one = kinds(*[{**BASE, **OLD[x]} for x in OLD], {**BASE, **OLD["simple"], "games": ["nlhe"]}, {**BASE, **OLD["home"], "games": ["nlhe"]})
    assert pair(simple) == ("mixed", "normal") and pair(home) == ("mixed", "home") and pair(everything) == ("mixed", None) and pair(only) == ("holdem", "normal") and pair(one) == ("holdem", None)
    assert simple["press"]["normal"] == {} and home["press"]["home"] == {} and everything["press"]["home"] == {"side_bets": False, "straddle": False}  # its own list of games stays


def test_every_press_leads_there_and_changes_nothing_else():
    ids = list(KIND)
    for id, k in zip(ids, kinds(*KIND.values())):
        assert "_".join(pair(k)) == id
        for press, change in k["press"].items():
            want = [press, k["table"]] if press in LIST["games"] else [k["games"], press]
            after = {**KIND[id], **change}
            assert after == KIND["_".join(want)] and all(KIND[id][key] != change[key] for key in change), (id, press)


def test_what_the_host_chose_stays():
    home, normal = KIND["mixed_home"], KIND["holdem_normal"]
    own, off, flips, alone = kinds({**home, "bomb": 12.5, "choice": "orbit", "games": ["plo", "sohe"]}, {**home, "flips": False}, {**normal, "flips": True, "side": "squid", "side_amount": 100}, {**home, "games": ["sohe"]})
    assert pair(own) == ("mixed", "home") and own["press"]["home"] == {}  # 12.5 big blinds, once around and the list are the host's own
    assert own["press"]["mixed"] == {"games": home["games"]} and "games" not in own["press"]["normal"] and own["press"]["holdem"]["choice"] == "off" and own["press"]["holdem"]["bomb"] == 0
    assert pair(off) == ("mixed", None) and off["near"] == "home" and off["press"]["home"] == {"flips": True} and "flips" not in off["press"]["plo"]
    assert pair(flips) == ("holdem", None) and flips["press"]["normal"] == {"flips": False, "side": "off"} and flips["press"]["plo"] == {"games": ["plo"]}
    assert flips["lines"] == ["extras"] and "extras" in off["lines"] and pair(alone) == ("mixed", "home") and "games" in alone["lines"]


def test_what_shows_at_each_kind():
    got = {id: k["lines"] for id, k in zip(KIND, kinds(*KIND.values()))}
    assert got["holdem_normal"] == got["plo_normal"] == [] and got["mixed_normal"] == ["games", "who"]
    assert got["holdem_home"] == got["plo_home"] == ["extras", "openface", "peel", "roll", "pay_to_see"]
    assert got["mixed_home"] == ["games", "who", "extras", "bomb", "bomb_dice", "double", "house", "openface", "build", "peel", "roll", "pay_to_see"]


ANY = {"games": None, "choice": ["off", "random", "hand", "orbit"], "draw": ["game", "all", "bombs"], "bomb": [0, 5, 7.5], "bomb_dice": ["off", "both", "pay", "cards"], "double": [False, True], "house": [False, True], "side_bets": [False, True], "straddle": [False, True],
       "ofc": ["off", "on", "only"], "ofc_jokers": [False, True], "build": ["off", "host", "all"], "side": ["off", "stand", "squid"], "side_amount": [5], "bounty_card": [0, 20], "hot_streak": [0, 20], "red_black": [False, True], "flips": [False, True], "openface": [False, True], "craps": [False, True],
       "roll": ["off", "ask"], "peel": ["off", "big", "any"], "pay_to_see": [False, True], "run_twice": ["off", "ask"], "sweat": [False, True], "throws": [False, True], "rake": [0, 5], "credit": [0, 5000], "locked": [False, True], "match": [False, True]}
# Where each thing that extras.js says is on has its line.
LINE = {"side": "extras", "bounty_card": "extras", "hot_streak": "extras", "red_black": "extras", "flips": "extras"}


def test_nothing_that_is_on_is_hidden():
    """Any settings at all, a thousand times. The other witness is extras.js, which tells the players what is on."""
    rnd, tables = random.Random(29), []
    for _ in range(1000):
        few = rnd.random() < .5  # one or two things by hand at a kind of table, or anything
        t = {**rnd.choice(list(KIND.values()))} if few else {**BASE}
        for k in rnd.sample(list(ANY), 2) if few else ANY:
            t[k] = rnd.sample(READY, rnd.choice([1, 1, 2, 5])) if k == "games" else rnd.choice(ANY[k])
        tables.append(t)
    for t, k in zip(tables, kinds(*tables)):
        lines = set(k["lines"])
        assert {LINE.get(x, x) for x in k["on"]} <= lines, (t, k)
        assert all((key in lines) for key in ("openface", "craps", "straddle", "pay_to_see") if t[key]) and all(key in lines for key in ("roll", "peel", "build", "ofc") if t[key] != "off")
        assert all(line in lines for line, on in (("credit", t["credit"]), ("rake", t["rake"]), ("lock", t.get("locked")), ("games", t["games"] not in (["nlhe"], ["plo"])), ("who", t["choice"] != "off")) if on)
        assert k["table"] or lines or not t["match"], f"Custom, and nothing says why: {t}"
        assert all(x in (0, "off", False) or key in ("games", "throws", "sweat", "run_twice", "match") for key, x in k["press"]["normal"].items())


def test_every_setting_has_its_line_in_advanced():
    """Each field of the settings is on one of the host's pages or a switch or menu of its own, whatever the kind. That each can be reached there: tools/check_settings.py."""
    page = (STATIC / "settings.js").read_text() + (STATIC / "lines.js").read_text()
    for key, f in Settings.model_fields.items():
        if not f.exclude and key not in ("names", "cents"):  # those come with the games and the blinds
            assert f'"{key}"' in page or f"  {key}: [" in page or f", {key}: [" in page, key
    assert set(ask()["all"]) >= {"games", "who", "extras", "bomb", "rake", "credit", "lock"}
