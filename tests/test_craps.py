"""Crapless craps beside the game: rules and payouts, what the bank can lose, whose money it is, leaving, restarts, and what nobody may learn."""
import json
import random
from fractions import Fraction

import pytest

from poker import craps
from poker.craps import FUND, NUMBERS, WAYS
from poker.table import RESTART_GRACE, Table
from test_flip_roll import send, view
from test_gamelog import check_fields, replay
from test_ledger import back, balanced, reload
from test_privacy_hands import Referee
from test_server_helpers import site, table as server_table
from test_table import NOW, code, host, make, person


def dice(monkeypatch, *throws):
    """The next throws. Anything else that is random stays so."""
    left, real = [n for t in throws for n in t], craps.secrets.randbelow
    monkeypatch.setattr(craps.secrets, "randbelow", lambda n: left.pop(0) - 1 if n == 6 and left else real(n))


def table(n=4, max_bet=20, **over):
    """P0 is the bank, everybody is there."""
    t = make(n, **{"craps": True, **over})
    t.online = {p.id for p in t.people.values()}
    send(t, person(t, 0), "craps_open", max_bet=max_bet)
    return t


def g(t):
    return t.craps_game


def bet(t, i, bet, amount, number=None, now=NOW, **over):
    send(t, person(t, i), "craps_bet", now, **{"game": g(t)["id"], "roll": g(t)["roll"], "bet": bet, "number": number, "amount": amount, **over})


def roll(t, now=None):
    """By who has the dice, as soon as they may."""
    now = g(t)["from"] if now is None else now
    send(t, t.people[g(t)["shooter"]], "craps_roll", now, game=g(t)["id"], roll=g(t)["roll"])
    good(t)


def net(t, i):
    return next(x for x in view(t)["ledger"] if x["person"] == person(t, i).id).get("beside", {}).get("craps", 0)


def good(t):
    balanced(t)
    assert sum(t.beside_net.get("craps", {}).values()) == 0
    if c := t.craps_now:
        assert craps.need(c["bets"], c["point"]) <= c["fund"], "the bank owes more than it put up"


# --- rules and prices ---

def test_what_each_bet_costs_exactly():
    e = craps.edges()
    assert e["odds"] == 0 and all(Fraction(*craps.ODDS[n]) == Fraction(6, WAYS[n]) for n in NUMBERS)
    assert e == {"pass": Fraction(-100) * (2 * Fraction(6, 36) + 2 * sum(Fraction(WAYS[n] ** 2, 36 * (WAYS[n] + 6)) for n in NUMBERS) - 1), "odds": 0,
                 2: Fraction(50, 7), 12: Fraction(50, 7), 3: Fraction(25, 4), 11: Fraction(25, 4), 4: Fraction(20, 3), 10: Fraction(20, 3), 5: 4, 9: 4, 6: Fraction(50, 33), 8: Fraction(50, 33)}
    assert craps.EDGE["pass"] == 5.38


def test_a_long_game_costs_what_the_rules_say():
    rng, lost, decided, point = random.Random(5), dict.fromkeys(["pass", "6", "4"], 0), dict.fromkeys(["pass", "6", "4"], 0), None
    for _ in range(300_000):
        bets = {"a": {"pass": 100, "place": {"6": 600, "4": 500}}}
        results, _, point, _ = craps.throw(bets, point, (rng.randint(1, 6), rng.randint(1, 6)))
        for k, n in results.get("a", {}).items():
            lost[k] -= n
            decided[k] += {"pass": 100, "6": 600, "4": 500}[k]
    for k in lost:
        assert 100 * lost[k] / decided[k] == pytest.approx(craps.EDGE[k], abs=1.2)


def test_seven_wins_the_come_out_and_every_other_number_is_a_point():
    mine = {"a": {"pass": 10, "place": {"6": 12}}}
    assert craps.throw(mine, None, (3, 4)) == ({"a": {"pass": 10, "6": -12}}, {}, None, False)
    for n in NUMBERS:
        two = (max(1, n - 6), n - max(1, n - 6))
        results, rest, point, out = craps.throw({"a": {"pass": 10}}, None, two)
        assert (results, rest, point, out) == ({}, {"a": {"pass": 10}}, n, False)
        rate = craps.ODDS[n]
        assert craps.throw({"a": {"pass": 10, "odds": 30}}, n, two) == ({"a": {"pass": 10, "odds": 30 * rate[0] // rate[1]}}, {}, None, False)
        assert craps.throw({"a": {"pass": 10, "odds": 30}}, n, (3, 4)) == ({"a": {"pass": -10, "odds": -30}}, {}, None, True)
        a, b = craps.PLACE[n]
        assert craps.throw({"a": {"place": {str(n): 7}}}, None, two)[:2] == ({"a": {str(n): 7 * a // b}}, {"a": {"place": {str(n): 7}}})  # rounded down, and it stays up


# --- a round ---

def test_a_round_from_the_first_bet_to_the_seven(monkeypatch):
    t = table()
    stacks = [p.stack for p in t.people.values()]
    bet(t, 1, "pass", 10)
    assert g(t)["shooter"] == person(t, 1).id
    bet(t, 2, "pass", 20)
    bet(t, 2, "place", 12, 6)
    dice(monkeypatch, (1, 3), (3, 3), (2, 2), (6, 1), (2, 5))
    roll(t)
    assert g(t)["point"] == 4 and not g(t)["last"]["people"]
    assert code(bet, t, 3, "pass", 10) == "illegal"  # only before the point
    assert code(bet, t, 1, "pass", 0) == "illegal"
    bet(t, 1, "odds", 30)
    assert code(bet, t, 1, "odds", 31) == "illegal" and code(bet, t, 3, "odds", 1) == "illegal"
    roll(t)
    assert net(t, 2) == 14 and g(t)["bets"][person(t, 2).id]["place"] == {"6": 12}
    roll(t)
    assert net(t, 1) == 10 + 60 and net(t, 2) == 34 and net(t, 0) == -104 and g(t)["point"] is None
    assert g(t)["shooter"] == person(t, 2).id  # the shooter has no bet left
    bet(t, 1, "pass", 20)
    roll(t)  # 7 on the come-out: the line wins, the numbers lose, and the dice stay
    assert net(t, 1) == 90 and net(t, 2) == 22 and not g(t)["bets"]
    assert [p.stack for p in t.people.values()] == stacks and person(t, 1).bought_in == 1000 - 90
    replay(t.events)
    check_fields(t.events)


def test_the_dice_go_on_after_a_seven_out_and_from_who_is_slow(monkeypatch):
    t = table()
    for i in (1, 2, 3):
        bet(t, i, "place", 12, 6)
        bet(t, i, "pass", 10)
    dice(monkeypatch, (1, 3), (3, 4), (2, 2), (2, 1))
    roll(t)
    assert g(t)["shooter"] == person(t, 1).id
    roll(t)
    assert not g(t)["bets"] and g(t)["shooter"] is None and g(t)["deadline"] is None
    for i in (1, 2, 3):
        bet(t, i, "pass", 10)
    # Whoever bets first is there first, and keeps the dice
    assert g(t)["shooter"] == person(t, 1).id or g(t)["shooter"] == person(t, 2).id
    first = g(t)["shooter"]
    due = g(t)["deadline"]
    assert t.next_event(due - 1) == due
    t.tick(due - .1)
    assert g(t)["point"] is None
    t.tick(due)
    assert g(t)["point"] == 4 and g(t)["shooter"] != first and first in g(t)["slow"]
    good(t)


def test_nobody_waits_when_there_is_no_bet():
    t = table()
    assert g(t)["deadline"] is None
    bet(t, 1, "pass", 10)
    assert g(t)["deadline"] == NOW + t.clock.craps
    bet(t, 1, "pass", 0)
    assert g(t)["deadline"] is None and g(t)["bets"] == {}
    bet(t, 1, "pass", 10)
    t.online.discard(person(t, 1).id)
    bet(t, 2, "pass", 10)
    assert g(t)["shooter"] == person(t, 2).id


def test_only_the_shooter_throws_and_only_once(monkeypatch):
    t = table()
    assert code(send, t, person(t, 1), "craps_roll", game=g(t)["id"], roll=0) == "not_your_turn"
    bet(t, 1, "pass", 10)
    assert code(send, t, person(t, 2), "craps_roll", game=g(t)["id"], roll=0) == "not_your_turn"
    dice(monkeypatch, (2, 2))
    roll(t)
    assert code(send, t, person(t, 1), "craps_roll", NOW + 60, game=g(t)["id"], roll=0) == "stale"
    assert code(send, t, person(t, 1), "craps_roll", game=g(t)["id"], roll=1) == "illegal"  # the last throw is still on its way
    assert code(bet, t, 1, "place", 10, 6, roll=0) == "stale"  # meant for the throw before
    assert code(bet, t, 1, "place", 10) == "invalid" and code(bet, t, 1, "pass", 10, 6) == "invalid"
    assert code(bet, t, 1, "place", 21, 6) == "illegal" and code(bet, t, 0, "place", 5, 6) == "forbidden"


# --- money ---

def test_the_bank_never_owes_more_than_it_put_up():
    rng = random.Random(3)
    for seed in range(25):
        t, now = table(6, max_bet=rng.choice([1, 7, 20])), NOW
        for _ in range(120):
            if not t.craps_now:
                break
            i = rng.randint(1, 5)
            most = view(t, person(t, i), now)["you"]["craps"]["most"]
            kind = rng.choice(["pass", "odds", "place", "place"])
            number = rng.choice(NUMBERS) if kind == "place" else None
            top = most["place"][str(number)] if number else most[kind]
            if top is not None:
                assert code(bet, t, i, kind, top + 1, number, now) in ("illegal", "craps_full", "own_limit"), "more was possible than they were told"
                bet(t, i, kind, rng.choice([top, top, 0 if kind != "pass" or not g(t)["point"] else top]), number, now)
            good(t)
            if g(t)["bets"] and rng.random() < .5:
                now = g(t)["deadline"]
                t.tick(now)
                good(t)
        replay(t.events)


def test_numbers_come_down_when_the_bank_can_no_longer_cover_them(monkeypatch):
    t = table(6, max_bet=10)
    for i in (1, 2, 3, 4):
        bet(t, i, "place", 10, 2)
    bet(t, 1, "pass", 10)
    dice(monkeypatch, *[(1, 1)] * 6)
    roll(t)
    assert g(t)["fund"] == 500 - 220 and g(t)["point"] == 2 and not g(t)["last"]["back"]
    roll(t)  # 220 more and the line: too little is left to pay it a third time
    assert g(t)["fund"] == 50 and g(t)["last"]["back"] and not g(t)["bets"]
    good(t)
    replay(t.events)


def test_the_bank_is_closed_when_it_has_less_than_one_bet(monkeypatch):
    t = table(2, max_bet=10)
    t.craps_game = {**g(t), "fund": 12}
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (3, 4))
    roll(t)
    assert g(t)["over"]["why"] == "broke" and not t.craps_now and net(t, 1) == 10


def test_a_limit_counts_what_lies_in_bets_and_the_other_way_round():
    t = table()
    p = person(t, 1)
    p.limit = 1030
    bet(t, 1, "pass", 20)
    assert [view(t, person(t, i))["you"]["craps"]["left"] for i in (0, 1, 2)] == [None, 10, None]
    assert view(t, p)["you"]["held"] == 20 and view(t, p)["you"]["craps"]["most"]["place"]["6"] == 10
    assert code(bet, t, 1, "place", 11, 6) == "own_limit"
    assert t._past_limit(p, 11) and not t._past_limit(p, 10) and t._can_pay(p) == p.stack + 10
    assert code(send, t, p, "bankroll", limit=1019) != "ok" and p.limit == 1030
    p.rebuy = {"amount": 8, "at": NOW}
    assert t._purse(p) == 2
    p.rebuy = None
    q = person(t, 2)
    send(t, person(t, 0), "craps_close", game=g(t)["id"], at_once=True)
    q.limit = 1000 + FUND * 3 + 7
    assert view(t, q)["you"]["craps"]["offer"]["most"] == 3
    assert code(send, t, q, "craps_open", max_bet=4) == "own_limit"
    send(t, q, "craps_open", max_bet=3)
    assert t._bankroll_left(q) == 7 and t._can_pay(q) == q.stack + 7


def test_nobody_reads_a_limit_off_the_page():
    """Two tables that differ only in what one player's own limit is."""
    views = []
    for limit in (None, 1015):
        random.seed(1)
        t = table()
        person(t, 1).limit = limit
        t.craps_game = {**g(t), "id": "x"}
        bet(t, 1, "pass", 10)
        views.append([view(t, person(t, i))["craps"] for i in (0, 2)] + [view(t, person(t, i))["you"]["craps"] for i in (0, 2)])
    for v in views:
        v[0]["people"][0]["person"] = v[1]["people"][0]["person"] = v[0]["shooter"] = v[1]["shooter"] = v[0]["bank"] = v[1]["bank"] = "?"
    assert views[0] == views[1]


def test_nothing_of_a_throw_is_known_before_it(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    monkeypatch.setattr(craps.secrets, "randbelow", lambda n: pytest.fail("dice before the throw"))
    t.tick(g(t)["deadline"] - .01)
    before = json.dumps(t.dump()[0]["craps_game"])
    assert '"last": null' in before and '"dice"' not in before
    monkeypatch.undo()
    roll(t)
    assert len(g(t)["last"]["dice"]) == 2


# --- leaving and the end ---

@pytest.mark.parametrize("how", ["leave", "kick"])
def test_who_leaves_gets_back_what_could_be_taken_down(monkeypatch, how):
    t = table()
    p, q = person(t, 1), person(t, 2)
    bet(t, 1, "pass", 10)
    bet(t, 1, "place", 10, 6)
    dice(monkeypatch, (2, 2), (2, 2))
    roll(t)
    bet(t, 1, "odds", 30)
    bet(t, 2, "place", 5, 5)
    send(t, p, "leave") if how == "leave" else host(t, "kick", person=p.id)
    assert g(t)["bets"][p.id] == {"pass": 10} and g(t)["shooter"] == q.id
    good(t)
    roll(t)
    [gone] = t.gone
    assert gone["bought_in"] == 990 and t.beside_net.get("craps", {})[gone["person"]] == 10
    replay(t.events)


def test_before_the_point_everything_goes_back_to_who_leaves():
    t = table()
    bet(t, 1, "pass", 10)
    send(t, person(t, 1), "leave")
    assert not g(t)["bets"] and g(t)["shooter"] is None and t.gone[0]["bought_in"] == 1000


@pytest.mark.parametrize("why", ["bank", "left", "off", "done", "closed"])
def test_every_open_bet_goes_back_when_it_ends(monkeypatch, why):
    t = table()
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (2, 2))
    roll(t)
    bet(t, 2, "place", 20, 6)
    if why == "bank":
        assert code(send, t, person(t, 1), "craps_close", game=g(t)["id"], at_once=True) == "forbidden"
        send(t, person(t, 0), "craps_close", game=g(t)["id"], at_once=True)
    elif why == "left":
        send(t, person(t, 0), "leave")
    elif why == "off":
        host(t, "settings", craps=False)
        assert view(t)["craps"] is None and view(t)["you"]["craps"] is None and not any(k.startswith("craps") for k in view(t)["you"]["can"])
        assert code(send, t, person(t, 1), "craps_open", max_bet=5) == "illegal"
    elif why == "done":
        t.done = {"at": NOW, "over": False, "paid": [], "next": None}
        t._end_game(NOW)
    else:
        t.close(NOW, "host")
    assert not t.craps_now and g(t)["over"] == {"why": why, "net": 0, "back": 30} and not any(t.beside_net.get("craps", {}).values())
    good(t)
    replay(t.events)


def test_the_bank_can_stop_after_the_next_seven_out(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (2, 2), (3, 4))
    roll(t)
    send(t, person(t, 0), "craps_close", game=g(t)["id"], at_once=False)
    assert t.craps_now and view(t)["craps"]["closing"]
    roll(t)
    assert g(t)["over"] == {"why": "bank", "net": 10, "back": 0} and net(t, 0) == 10


def test_a_fault_closes_it_and_leaves_the_hand_alone(monkeypatch):
    t = table()
    host(t, "start")
    hand = t.hand
    bet(t, 1, "pass", 10)
    monkeypatch.setattr(craps, "need", lambda *a: 1 / 0)
    due = g(t)["deadline"]
    t._beside_step(due)
    assert g(t)["over"]["why"] == "fault" and t.hand is hand and not any(t.beside_net.get("craps", {}).values())
    balanced(t)


# --- restarts ---

def test_a_restart_keeps_every_bet(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    bet(t, 1, "place", 12, 8)
    dice(monkeypatch, (2, 2))
    roll(t)
    bet(t, 1, "odds", 20)
    was = json.loads(json.dumps(g(t)))
    later = was["deadline"] + 500
    old = Table.load(*json.loads(json.dumps(t.dump())), t.clock, later)
    assert old.craps_game == {**was, "deadline": later + RESTART_GRACE} and old.beside_net == t.beside_net
    balanced(old)


def test_an_older_version_gives_open_bets_back(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (3, 4), (2, 2))
    roll(t)
    bet(t, 1, "pass", 20)
    roll(t)
    old = reload(t, forget=("craps", "craps_game", "beside_net"))
    p = old.people[person(t, 1).id]
    assert p.bought_in == 990 and old.craps_game is None and old._craps_held(p) == 0 and old.craps is False
    balanced(old)


def test_what_is_on_its_way_to_the_disk_never_changes(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    kept = t.dump()[0]
    text = json.dumps([kept["craps_game"], kept["beside_net"]])
    dice(monkeypatch, (2, 2))
    bet(t, 2, "place", 5, 5)
    roll(t)
    assert json.dumps([kept["craps_game"], kept["beside_net"]]) == text


def test_a_line_that_goes_on_takes_its_bets_along(monkeypatch):
    t = table()
    a, b = person(t, 1).id, person(t, 2).id
    bet(t, 1, "pass", 10)
    bet(t, 1, "place", 5, 6)
    bet(t, 2, "place", 7, 6)
    t.beside_net = {"craps": {a: 5, b: -5}}
    t._beside_follow(a, b)
    assert g(t)["bets"] == {b: {"pass": 10, "place": {"6": 12}}} and t.beside_net.get("craps", {}) == {b: 0}
    t._beside_follow(b, b)
    assert t.beside_net.get("craps", {}) == {b: 0}


def test_no_craps_for_bots_and_no_cents_after_it():
    t = table(max_bet=5)
    assert code(send, t, person(t, 1), "craps_open", max_bet=5) == "craps_open"
    assert code(host, t, "settings", cents=True) == "cents_late"


# --- through the server ---

def test_a_round_through_the_server_and_a_restart_in_the_middle(tmp_path):
    db = tmp_path / "a.db"
    referee = Referee()
    with site(db) as s:
        players = bank, a, b = server_table(s, 3, craps=True)
        page = s.http.get(f"/t/{bank.code}/craps")
        assert page.status_code == 200 and "craps.js" in page.text and page.headers["cache-control"] == s.http.get(f"/t/{bank.code}").headers["cache-control"]
        assert bank.do("craps_open", max_bet=20)["ok"]
        a.wait(lambda m: m["craps"])
        at = {"game": a.state["craps"]["game"], "roll": 0}
        a.do("craps_bet", **at, bet="pass", amount=10)
        b.do("craps_bet", **at, bet="place", number=6, amount=12)
        assert bank.send("craps_roll", **at)["error"] == "not_your_turn"
        shooter = next(p for p in players if p.id == p.state["craps"]["shooter"])
        assert shooter is a
        a.do("craps_roll", **at)
        for p in players:
            p.wait(lambda m: m["craps"]["last"])
        was = [{**p.state["craps"], "deadline": 0, "from": 0} for p in players]
        assert was[0] == was[1] == was[2]
        held = [p.state["you"]["held"] for p in players]
        for p in players:
            for text in p.got:
                if text.startswith("{") and '"type"' in text[:200] and json.loads(text).get("type") == "state":
                    referee.check_frame(text, None)
            p.close()
    with site(db) as s:
        for p, before, n in zip(players, was, held):
            p.site = s
            p.open()
            now = p.state["craps"]
            assert {**now, "deadline": 0, "from": 0} == before and p.state["you"]["held"] == n
            assert sum(x["net"] for x in p.state["ledger"]) == 0
        assert bank.do("craps_close", game=was[0]["game"], at_once=True)["ok"]
        assert not s.room(bank.code).table.off_balance()


def left_with_a_bet(monkeypatch, *more):
    """P1 is gone with 7 won on the 5 and 10 on the line at a point of 4."""
    t = table()
    bet(t, 1, "pass", 10)
    bet(t, 1, "place", 5, 5)
    bet(t, 2, "place", 5, 9)
    dice(monkeypatch, (2, 2), (2, 3), *more)
    roll(t)
    roll(t)
    send(t, person(t, 1), "leave")
    return t


def test_who_comes_back_has_their_bet_again(monkeypatch):
    t = left_with_a_bet(monkeypatch, (1, 3))
    p = back(t, 1, "P1", same=True)
    assert g(t)["bets"][p.id] == {"pass": 10} and t.beside_net.get("craps", {})[p.id] == 7 and t._craps_held(p) == 10
    roll(t)
    assert net(t, 1) == 17 and p.bought_in - p.stack == -17
    good(t)
    replay(t.events)


def test_lines_put_together_and_taken_apart_keep_what_craps_did(monkeypatch):
    t = left_with_a_bet(monkeypatch, (1, 3))
    old, q = t.gone[0]["person"], person(t, 2)
    host(t, "merge", line=old, into=q.id)
    assert g(t)["bets"][q.id] == {"pass": 10, "place": {"9": 5}} and t.beside_net.get("craps", {})[q.id] == 7
    good(t)
    roll(t)
    host(t, "unmerge", line=old)
    assert t.beside_net.get("craps", {})[old] == 7 and t.beside_net.get("craps", {})[q.id] == 10 and t._line_of(old)["bought_in"] == 993
    good(t)
    replay(t.events)


def test_getting_up_to_watch_is_leaving(monkeypatch):
    t = table()
    bet(t, 1, "place", 10, 6)
    send(t, person(t, 1), "watch")
    assert not g(t)["bets"]
    [w] = t.watchers
    seen = t.state_for(w, NOW)
    assert seen["craps"] and "craps" not in seen["you"] and not any(k.startswith("craps") for k in seen["you"]["can"])
    assert code(t.watch_command, w, {"type": "craps_bet", "game": g(t)["id"], "roll": 0, "bet": "pass", "amount": 5}, NOW) in ("forbidden", "unknown_type")
    send(t, person(t, 0), "watch")
    assert g(t)["over"]["why"] == "left"


def test_only_the_host_switches_it_on():
    from poker.presets import PRESETS
    assert not any(p["settings"]["craps"] for p in PRESETS.values())
    t = make(2, house=True)
    p = person(t, 1)
    assert not t.craps and "craps_open" not in view(t, p)["you"]["can"] and code(send, t, p, "craps_open", max_bet=1) == "illegal"
    assert not reload(t, forget=("craps", "craps_game", "beside_net")).craps, "a bank for blackjack does not bring craps along"
    assert code(send, t, p, "settings", craps=True) == "forbidden"
    host(t, "settings", craps=True)
    send(t, p, "craps_open", max_bet=1)
