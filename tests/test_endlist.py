"""The end of a table from the list on the start page, without opening it: who may, what each is told, and a table that never started."""
import json

import pytest

from poker.table import digest
from test_gamelog import check_fields, replay
from test_openface import ask as ask_match, match, play
from test_server_helpers import Player, act, actor, site, table, wait_for
from test_table import NOW, code, host, make, person
from test_watch import ask, let_in


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as running:
        yield running


def path(p):
    return f"/api/t/{p.code}/end"


def end(p, do, **more):
    return p.http("POST", path(p), {"do": do, **more})


def what(p):
    return p.http("GET", path(p)).json()


def watcher(boss, name="Noor"):
    w = Player(boss.site, name)
    w.ask(boss.code, watch=True)
    request = wait_for(lambda: next((r for r in boss.state["requests"] if r["name"] == name), None))
    boss.do("approve", request=request["id"])
    return w.open()


# --- the rule: closed as long as nothing was played, ended from then on ---

def test_a_table_that_never_started_is_closed_and_not_ended():
    t = make(3)
    let_in(t, 7)
    ask(t, 8)
    assert t.ending(digest("0"), NOW) == {"do": "close", "others": 3, "asking": 1}
    can = [t.state_for(x, NOW)["you"]["can"] for x in (person(t, 0).id, person(t, 1).id, t.watcher(digest("7")).id)]
    assert ["close" in x for x in can] == [True, False, False]
    host(t, "cohost", person=person(t, 1).id)
    assert code(t.command, person(t, 1).id, {"type": "close"}, NOW) == "forbidden"
    host(t, "close")
    assert t.closed and not t.requests and t.events[-1]["event"] == "close" and t.events[-1]["why"] == "host"
    assert not any(t.who(digest(x)) for x in "0178")
    check_fields(t.events)
    assert not replay(t.events)[1]


def test_once_it_has_started_it_cannot_be_closed():
    t = make(2)
    host(t, "start")
    assert t.ending(digest("0"), NOW) == {"do": "finish", "running": True, "ending": False}
    assert code(host, t, "close") == "forbidden" and "close" not in t.view_for(t.host, NOW)["you"]["can"]
    host(t, "finish", on=True)
    assert t.ending(digest("0"), NOW)["ending"] and code(host, t, "close") == "forbidden"


def test_a_host_who_watches_can_close_it():
    t = make(2)
    host(t, "watch")
    w = t.watchers[t.host]
    assert "close" in t.watch_view(w.id, NOW)["you"]["can"] and t.ending(w.token, NOW) == {"do": "close", "others": 1, "asking": 0}
    t.watch_command(w.id, {"type": "close"}, NOW)
    assert t.closed


def test_a_match_that_was_only_asked_for_does_not_keep_it():
    t = make(2)
    ask_match(t)
    assert t.openface_now and t.ending(digest("0"), NOW)["do"] == "close"
    host(t, "close")
    assert t.closed and not t.openface_now


def test_a_match_that_was_played_has_a_result_to_keep():
    t = make(2)
    match(t)
    assert t.status == "waiting" and t.ending(digest("0"), NOW) == {"do": "finish", "running": True, "ending": False}
    assert code(host, t, "close") == "forbidden"
    host(t, "finish", on=True)
    assert not t.over
    play(t)
    t.tick(NOW + 1)
    assert t.over and sum(r["net"] for r in t._ledger()) == 0


def test_a_table_with_nothing_but_matches():
    t = make(2, only={"point": 5, "stop": 100, "jokers": False})
    assert t.ending(digest("0"), NOW)["do"] == "close" and t.ending(digest("1"), NOW)["stack"] is None
    match(t, **t.only)
    assert t.ending(digest("0"), NOW)["do"] == "finish" and t.ending(digest("1"), NOW)["match"]


def test_what_leaving_a_round_costs_is_what_it_then_costs():
    t = make(4, side="squid", side_amount=20)
    host(t, "start")
    while t.hand:
        t.command(t._actor().id, {"type": "act", "action": "fold", "hand": t.hand_id, "turn": t.hand.turn}, NOW)
    i = next(i for i in range(1, 4) if t.round["people"].get(person(t, i).id) == 0)
    p, said = person(t, i), t.ending(digest(str(i)), NOW)
    assert said["round"] > 0 and not said["live"] and not said["last"]
    t.command(p.id, {"type": "leave"}, NOW)
    assert next(g for g in t.gone if g["person"] == p.id)["stack"] - t.aside[p.id] in (said["stack"], said["stack"] - t.aside[p.id])
    assert t.aside[p.id] == said["round"]


# --- with the server ---

def test_only_the_caller_is_told_that_they_host(s):
    a, b = table(s, 2)
    w, x = watcher(a), Player(s)
    a.do("cohost", person=b.id)
    assert a.status().json()["hosting"] is True
    for p in (b, w):
        assert "hosting" not in p.status().json()
    assert set(x.status(a.code).json()) == {"status", "title", "host", "watch"}


def test_a_stranger_gets_nothing_and_ends_nothing(s):
    a, b = table(s, 2)
    x, pending = Player(s), Player(s, "Sam")
    x.code = a.code
    pending.ask(a.code)
    for p in (x, pending):
        for r in (p.http("GET", path(p)), *(end(p, do) for do in ("finish", "close", "leave"))):
            assert (r.status_code, r.json()) == (404, {"error": "not_found"})
    x.code = "A" * 16
    assert x.http("GET", path(x)).json() == end(x, "close").json() == {"error": "not_found"}  # as for a table that does not exist
    assert a.status().json()["status"] == b.status().json()["status"] == "member"


def test_only_the_host_ends_or_closes(s):
    a, b = table(s, 2)
    w = watcher(a)
    a.do("cohost", person=b.id)
    for p in (b, w):
        assert what(p)["do"] == "leave" and [end(p, do).status_code for do in ("close", "finish")] == [403, 403]
    a.do("start")
    for p in (a, b, w):
        assert end(p, "close").status_code == 403
    for p in (b, w):
        assert end(p, "finish").status_code == 403
    assert s.room(a.code).table.done is None


def test_another_page_cannot_do_it_and_nothing_else_is_taken(s):
    a, _ = table(s, 2)
    for origin in ("https://evil.example", None):
        assert a.http("POST", path(a), {"do": "close"}, origin).status_code == 403
    for body in ({}, {"do": "kick"}, {"do": "close", "x": 1}, {"do": "leave", "after": 1}, [], "close"):
        assert a.http("POST", path(a), body).status_code == 400
    assert a.status().json()["status"] == "member"


def test_too_many_presses(tmp_path):
    from test_server_helpers import FREE
    with site(tmp_path / "p.db", limits={**FREE, "end": (2, .001)}) as s:
        a = Player(s).create()
        assert [end(a, "finish").status_code for _ in range(3)] == [400, 400, 429]


def test_closed_for_everybody_and_a_second_press(s):
    a, b = table(s, 2)
    assert what(a) == {"do": "close", "others": 1, "asking": 0}
    assert end(a, "close").json() == {"status": "closed"}
    assert wait_for(lambda: b.closed) == 4001 and b.status().status_code == a.status().status_code == end(a, "close").status_code == 404
    assert not s.server.rooms


def test_closed_with_the_page_shut_and_gone_after_a_restart(tmp_path):
    with site(tmp_path / "p.db") as s:
        a = Player(s).create()  # never opened
        assert end(a, "close").json() == {"status": "closed"}
    with site(tmp_path / "p.db") as s:
        assert not s.server.rooms


def test_the_command_at_the_table(s):
    a, b = table(s, 2)
    a.post("close")
    assert wait_for(lambda: a.closed) == wait_for(lambda: b.closed) == 4001 and a.status().status_code == 404


def test_ended_between_hands_at_once_and_pressed_twice(s):
    a, b = table(s, 2)
    a.do("start")
    a.do("pause")
    p = actor([a, b])
    act(p, "fold")
    wait_for(lambda: not s.room(a.code).table.hand and s.room(a.code).table.own_until is None)
    a.close()
    r = end(a, "finish").json()
    assert r["hosting"] and r["done"]["ledger"] and end(a, "finish").json()["done"]["at"] == r["done"]["at"]
    assert b.wait(lambda x: x["done"] and x["done"]["over"])
    assert a.http("GET", path(a)).json() == {"error": "done"} and end(b, "leave").json() == {"error": "done"}


def test_ended_in_the_middle_of_a_hand(s):
    a, b = table(s, 2)
    a.do("start")
    assert what(a) == {"do": "finish", "running": True, "ending": False}
    r = end(a, "finish").json()
    assert "done" not in r and b.wait(lambda x: x["done"] and not x["done"]["over"])["hand"]
    assert what(a)["ending"]
    act(actor([a, b]), "fold")
    assert wait_for(lambda: a.status().json().get("done"))["ledger"]


def test_leaving_in_a_hand_after_it_or_now(s):
    players = a, b, c = table(s, 3)
    a.do("start")
    assert what(b)["live"] == "hand"
    assert end(b, "leave", after=True).json()["status"] == "member"
    assert b.wait(lambda x: x["you"]["going"] == "leave")
    assert end(c, "leave").json()["status"] == "none" and wait_for(lambda: c.closed) == 4001
    for _ in range(3):
        if s.room(a.code).table.hand and (p := next((p for p in players[:2] if "legal" in p.state), None)):
            act(p, "fold")
    assert wait_for(lambda: b.status().json()["status"] == "none", 20)
    assert sum(r["net"] for r in a.state["ledger"]) == 0


def test_leaving_says_ones_own_chips_and_nobody_comes_online_by_it(s):
    a, b = table(s, 2)
    w = watcher(a)
    b.close()
    wait_for(lambda: b.id not in s.room(a.code).table.online)
    assert what(b) == {"do": "leave", "seat": True, "practice": False, "live": False, "last": False, "cents": False, "match": False, "stack": 1000, "round": 0, "bankroll": 0}
    assert b.id not in s.room(a.code).table.online
    r = end(b, "leave").json()
    assert (r["status"], r["back"]["stack"]) == ("none", 1000) and end(b, "leave").status_code == 404
    assert what(w) == {"do": "leave", "seat": False, "practice": False} and end(w, "leave").json()["status"] == "none"
    assert a.status().json()["status"] == "member"


def test_a_practice_table_is_left_and_so_closed(s):
    p = Player(s)
    p.code = p.http("POST", "/api/practice", {}).json()["code"]
    assert what(p) == {"do": "leave", "seat": True, "practice": True} and end(p, "leave").json() == {"status": "closed"}


def test_nothing_secret_in_the_question(s):
    a, b = table(s, 2)
    a.do("start")
    for p in (a, b):
        said = json.dumps(what(p))
        assert not any(q.name in said or q.id in said for q in (a, b)) and "card" not in said


# --- the start page: what a place at the table shows from there ---

def test_the_felt_shows_names_and_the_game_to_those_with_a_place_there():
    t = make(4)
    let_in(t, 7)
    ask(t, 8)
    host(t, "start")
    felt = {"names": ["P2", "P3", "P0"], "here": 3, "begun": True, "game": "nlhe", "blinds": [5, 10], "cents": False}
    assert t.status_for(digest("1"), NOW)["felt"] | {"here": 3} == felt
    assert t.status_for(digest("7"), NOW)["felt"]["names"] == ["P0", "P1", "P2", "P3"]
    for stranger in (None, digest("8"), digest("99")):
        assert set(t.status_for(stranger, NOW)) == {"status", "title", "host", "watch"}
    t.set_online(person(t, 0).id, False, NOW)
    t.set_online(person(t, 2).id, True, NOW)
    before = t.status_for(digest("1"), NOW)["felt"]["here"]
    t.set_online(person(t, 2).id, False, NOW)
    assert t.status_for(digest("1"), NOW)["felt"]["here"] == before - 1


def test_the_felt_during_a_hand_that_is_no_poker():
    """Open-face and a round against the bank have the place of the hand, and not all that a hand has."""
    from test_house import open_bank, table as bank
    from test_flip_roll import due
    from test_ofc import table as open3
    t = open3()
    game = lambda t: next(t.status_for(p.token, NOW)["felt"]["game"] for p in t.people.values())
    assert t.deal_now and game(t) == "openface"
    t.hand = None
    assert game(t) == "openface"
    t = open3(ofc="on", choice="off")
    assert game(t) in ("nlhe", "plo")
    t.hand = open3().hand
    assert game(t) == "openface"
    t = bank()
    host(t, "start")
    due(t)
    open_bank(t)
    assert game(t) == "blackjack"
    from test_craps import bets, table as craps
    t = craps()
    bets(t, 1, ("pass", 20), ("place", 6, 20))
    assert game(t) == "nlhe" and t.craps_now  # craps runs beside the poker game, before a hand and during one
    host(t, "start")
    assert t.hand and t.craps_now and game(t) == "nlhe"


def test_the_game_on_the_felt():
    game = lambda **more: make(2, games=["nlhe", "plo"], **more).status_for(digest("1"), NOW)["felt"]["game"]
    assert [game(), game(choice="random"), game(choice="hand")] == ["nlhe", "random", "dealer"]


def test_a_host_without_a_pin(s):
    boss = Player(s)
    r = boss.http("POST", "/api/tables", {"title": "T", "name": "Maya", "stack": 1000, "stakes": {"small_blind": 5, "big_blind": 10}, "games": ["nlhe"]})
    code_ = r.json()["code"]
    felt = boss.http("GET", f"/api/t/{code_}").json()["felt"]
    assert felt["begun"] is False and felt["names"] == [] and felt["used"] > 1e12
    for pin in ("000000", "123456"):
        assert Player(s).http("POST", f"/api/t/{code_}/pin", {"name": "Maya", "pin": pin}).json()["error"] == "not_found"


def test_what_the_start_page_keeps_is_what_a_new_table_takes():
    """static/mine.js KEPT: every setting of a table, or Start would begin with a part of last time. Never the PIN or a name."""
    import re
    from poker.server import STATIC
    from poker.table import NewTable, Settings
    kept = set(re.findall(r'"(\w+)"', re.search(r"export const KEPT = \[(.*?)\];", (STATIC / "mine.js").read_text(), re.S)[1]))
    assert kept == set(NewTable.model_fields) & set(Settings.model_fields) - {"cents"} - {k for k, f in Settings.model_fields.items() if f.exclude}
    assert not kept & {"pin", "name", "only"}
