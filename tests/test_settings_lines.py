"""What the lines of the host's settings say (static/lines.js), and that a page sends only what was changed on it."""
import json
import subprocess
from pathlib import Path

from poker.presets import OFF, PRESETS
from test_flip_roll import send, view
from test_table import host, make

STATIC = Path(__file__).parents[1] / "poker" / "static"
ASK = """
import { changed, coming, presetOf, says, turns, waits } from "file://%s/lines.js";
import { setCents } from "file://%s/money.js";
import { readFileSync } from "node:fs";
const { states, changes, data, tables } = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify({
  says: states.map((s) => { setCents(s.table.cents); return says(coming(s), 21, (id) => id.toUpperCase()); }),
  waits: states.map((s) => ["stakes", "straddle", "title"].filter((k) => waits(s, [k]))),
  kinds: tables.map((t) => [presetOf(data, t) ?? null, Object.fromEntries(Object.keys(data.presets).map((id) => [id, turns(data, id, t)]))]),
  sent: changes.map(([a, b, keys]) => changed(a, b, keys)),
}));
""" % (STATIC, STATIC)


def ask(states=(), changes=(), tables=()):
    p = subprocess.run(["node", "--input-type=module", "-e", ASK], input=json.dumps({"states": list(states), "changes": list(changes), "tables": list(tables), "data": {"presets": PRESETS, "off": OFF}}), capture_output=True, text=True, timeout=60)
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


def test_a_preset_changes_only_what_differs_and_keeps_the_hosts_amounts():
    home = {**make(3)._settings(), **PRESETS["home"]["settings"]}
    more = [home, {**home, "bomb": 12.5, "choice": "orbit", "games": ["plo"]}, {**home, "flips": False}, {**home, "side": "squid", "side_amount": 100, "straddle": True, "side_bets": True}]
    same, own, off, squid = ask(tables=more)["kinds"]
    assert same[0] == "home" and same[1]["home"] == {} and set(same[1]["all"]) == {"games", "straddle", "side_bets"}
    assert own[0] == "home" and own[1]["home"] == {"games": PRESETS["home"]["settings"]["games"]}  # 12.5 big blinds and once around are the host's own
    assert off[0] is None and off[1]["home"] == {"flips": True}
    assert squid[0] == "all" and "side" not in squid[1]["all"] and squid[1]["home"] == {"side": "off", "straddle": False, "side_bets": False}  # Everything ends no side game
    for t in more:
        for id, turn in ask(tables=[t])["kinds"][0][1].items():
            assert ask(tables=[{**t, **turn}])["kinds"][0][0] == id
