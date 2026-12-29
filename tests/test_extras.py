"""What players are told of what is on besides the pots: the line under the game's name, the list, and one notice for what the host changes (static/extras.js)."""
import json
import subprocess
from pathlib import Path

from poker.table import NEWS_SECONDS
from test_flip_roll import view
from test_table import NOW, fold_out, host, make

STATIC = Path(__file__).parents[1] / "poker" / "static"
ASK = """
import { extras, newsWords, paidLine } from "file://%s/extras.js";
import { readFileSync } from "node:fs";
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((s) => ({ line: paidLine(s.table), keys: extras(s.table, s.people.length).map((x) => x.key), says: extras(s.table, s.people.length).map((x) => x.says).join(" "), news: s.news ? newsWords(s.news, s.table) : null }))));
""" % STATIC


def ask(*tables):
    p = subprocess.run(["node", "--input-type=module", "-e", ASK], input=json.dumps([view(t) for t in tables]), capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def test_only_what_is_on_is_listed():
    plain, some, many = make(3, flips=False), make(3), make(4)
    host(some, "settings", side="squid", side_amount=50, bounty_card=20)
    host(many, "settings", side="stand", side_amount=50, bounty_card=20, hot_streak=10, rake=5, games=["nlhe", "plo"], choice="hand", bomb=5, house=True, double=True, straddle=True)
    a, b, c = ask(plain, some, many)
    assert (a["line"], a["keys"]) == ("", [])
    assert b["line"] == "Squid, bounty card" and "Most you can lose: 250 a round." in b["says"]
    assert c["line"] == "Stand-up, bounty card +2" and c["keys"] == ["side", "bounty_card", "hot_streak", "rake", "bomb", "double", "house", "straddle", "flips"]


def news(t):
    return ask(t)[0]["news"]


def test_one_notice_says_who_and_what():
    t = make(3)
    assert t.news is None and news(t) is None
    host(t, "settings", side="squid", side_amount=50)
    assert news(t) == "P0 turned on squid, 50 each."
    late = NOW + NEWS_SECONDS + 1
    host(t, "settings", late, side_amount=100)
    assert news(t) == "P0 changed squid to 100 each."
    host(t, "settings", late + 1, bounty_card=20)  # soon after: one with it
    assert news(t) == "P0 changed the table. On: squid 100 each, bounty card 20 each."
    host(t, "settings", late + 40, side="off")
    assert news(t) == "P0 turned off squid."
    n = t.news["number"]
    host(t, "settings", late + 41, side="squid")  # and back again: nothing to say
    assert news(t) == "" and t.news["number"] == n + 1
    host(t, "settings", late + 90, title="Mine", act_seconds=30, credit=5000, buy_max=9000)
    assert t.news["number"] == n + 1  # nothing of that is news


def test_what_waits_for_the_round_says_so():
    t = make(3, side="stand", side_amount=50)
    host(t, "start")
    host(t, "settings", side="off")
    assert news(t) == "P0 turned off stand-up. After this round."
    host(t, "settings", straddle=True)
    assert news(t) == "P0 changed the table. On: straddles. Off: stand-up. From the next hand, stand-up after this round."
    fold_out(t)
    assert t.side == "stand" and t.round
    late, t.news = NOW + NEWS_SECONDS + 1, None  # else it is one with that of the same hand
    host(t, "settings", late, side="stand", side_amount=20)
    assert news(t) == "P0 turned on stand-up, 20 each. After this round."
    host(t, "settings", late + 60, straddle=False, side="squid")
    assert news(t) == "P0 changed the table. On: squid 20 each. Off: stand-up, straddles. Squid after this round."
    host(t, "settings", late + 120, straddle=True)
    assert news(t) == "P0 turned on straddles."


def test_what_waits_for_the_next_hand_says_so_and_a_hand_is_one_notice():
    t = make(3)
    host(t, "start")
    host(t, "settings", straddle=True)
    host(t, "settings", NOW + 100, stakes={"small_blind": 50, "big_blind": 100})
    assert news(t) == "P0 changed the table. Blinds 50/100. On: straddles. From the next hand."
    assert set(view(t, next(p for p in t.people.values() if p.id != t.host))["news"]["will"]) == {"straddle", "stakes"}
    fold_out(t)
    assert t.straddle and "news" not in t.dump()
