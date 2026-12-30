"""Crapless craps beside the game: rules and payouts, what the bank can lose, whose money it is, leaving, restarts, and what nobody may learn."""
import json
import random
from fractions import Fraction

import pytest

from poker import craps
from poker.craps import BONUS, FUND, HARD, NUMBERS, WAYS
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


def bets(t, i, *some, now=NOW):
    """Several at once: (bet, amount) or (bet, number, amount)."""
    send(t, person(t, i), "craps_bets", now, game=g(t)["id"], roll=g(t)["roll"], bets=[{"bet": x[0], "amount": x[-1], **({"number": x[1]} if len(x) == 3 else {})} for x in some])


def on(t, i, yes=True, now=NOW):
    send(t, person(t, i), "craps_on", now, on=yes)


def table_of(t, i):
    return g(t)["bets"].get(person(t, i).id, {})


def last_of(t, i):
    return next(({k: x[k] for k in ("won", "lost", "back") if x[k]} for x in g(t)["last"]["people"] if x["person"] == person(t, i).id), None)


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

ALL36 = [(a, b) for a in range(1, 7) for b in range(1, 7)]


def played(b, point):
    """What the bank keeps of this until it is decided, in percent, by `throw` itself over all 36 dice from each state it can come to. A bet that is on goes on as if the point stayed, only the line asks for it."""
    seen, line, bonus = {}, "pass" in b, set(b) & set(BONUS)

    def worth(b, point, made):
        key = (point, tuple(made), json.dumps(b, sort_keys=True))
        if key not in seen:
            sure, same = Fraction(0), 0
            for d in ALL36:
                results, rest, p, _, m = craps.throw({"a": b}, point, d, {"a"}, made)
                state = (p if line else point, tuple(m) if bonus else (), json.dumps(rest.get("a"), sort_keys=True))
                if results:
                    sure += craps.net_of(results["a"])  # decided: a number that won would only begin again
                elif state == key:
                    same += 1
                else:
                    sure += worth(rest["a"], state[0], list(state[1]))
            seen[key] = sure / (36 - same)
        return seen[key]

    return -100 * worth(b, point, []) / craps.total(b)


def test_the_bank_has_an_edge_on_every_bet_but_the_odds():
    """Worked out twice: from the chances, and by playing `throw` itself over all dice. No bet is even or better for the player, the odds are exactly even."""
    e, whole = craps.edges(), 60  # no win of 60 is rounded
    assert e.pop("odds") == 0 and all(Fraction(*craps.ODDS[n]) == Fraction(6, WAYS[n]) for n in NUMBERS)
    assert all(x > 0 for x in e.values()) and set(e) == {"pass", "come", "field", "seven", *NUMBERS, *BONUS, *(f"hard{n}" for n in HARD)}
    assert e["pass"] == e["come"] == Fraction(-100) * (2 * Fraction(6, 36) + 2 * sum(Fraction(WAYS[n] ** 2, 36 * (WAYS[n] + 6)) for n in NUMBERS) - 1)
    assert {k: round(float(x), 2) for k, x in e.items()} == {
        "pass": 5.38, "come": 5.38, 6: 1.52, 8: 1.52, 5: 4.0, 9: 4.0, 4: 6.67, 10: 6.67, 3: 6.25, 11: 6.25, 2: 7.14, 12: 7.14, "field": 5.56, "hard4": 11.11, "hard10": 11.11, "hard6": 9.09, "hard8": 9.09,
        "seven": 16.67, "small": 7.76, "tall": 7.76, "all": 7.46}
    for k in ("pass", "seven", *BONUS):
        assert played({k: whole}, None) == e[k], k
    for k in ("come", "field"):
        assert played({k: whole}, 4) == e[k], k
    for n in NUMBERS:
        assert played({"place": {str(n): whole}}, 4) == e[n]
    for n in HARD:
        assert played({"hard": {str(n): whole}}, 4) == e[f"hard{n}"]
    # A come bet with odds is worth the same in chips as without: the odds cost nothing, off or on.
    for n in NUMBERS:
        both, alone = ({"comes": {str(n): {"bet": whole, **x}}} for x in ({"odds": 3 * whole}, {}))
        assert played(both, 4) * 4 == played(alone, 4)


def test_rounding_never_favours_the_player():
    rates = [craps.LINE, craps.SEVEN, *craps.PLACE.values(), *craps.ODDS.values(), *craps.FIELD.values(), *HARD.values(), *BONUS.values()]
    assert all(craps.pays(r, n) == Fraction(*r) * n // 1 <= Fraction(*r) * n for r in rates for n in range(500))


def test_a_long_game_costs_what_the_rules_say():
    rng, point, made = random.Random(5), None, []
    stake = {"pass": 100, "come": 100, "field": 100, "seven": 100, "place": {"6": 600, "4": 500}, "hard": {"8": 100}}
    lost, decided = dict.fromkeys(["pass", "field", "seven", "6", "4", "8"], 0), dict.fromkeys(["pass", "field", "seven", "6", "4", "8"], 0)
    for _ in range(300_000):
        b = {k: x for k, x in stake.items() if k != "come" or point}
        results, _, point, _, made = craps.throw({"a": b}, point, (rng.randint(1, 6), rng.randint(1, 6)), {"a"}, made)
        for what, sign in (("won", -1), ("lost", 1)):
            r = results["a"][what]
            for k, n, own in [(k, r[k], stake[k]) for k in ("pass", "field", "seven") if k in r] + [(k, n, stake[w][k]) for w in ("place", "hard") for k, n in r.get(w, {}).items()]:
                lost[k] += sign * n
                decided[k] += own
    for k in lost:
        assert 100 * lost[k] / decided[k] == pytest.approx(craps.EDGE["hard8" if k == "8" else k], abs=2.5)


def one(b, point, two, on=("a",), made=()):
    results, rest, p, out, m = craps.throw({"a": b}, point, two, on, made)
    return {k: x for k, x in results.get("a", {}).items() if x}, rest.get("a", {}), p, out, m


def test_seven_wins_the_come_out_and_every_other_number_is_a_point():
    assert one({"pass": 10, "place": {"6": 12}}, None, (3, 4)) == ({"won": {"pass": 10}, "lost": {"place": {"6": 12}}}, {}, None, False, [])
    for n in NUMBERS:
        two = (max(1, n - 6), n - max(1, n - 6))
        assert one({"pass": 10}, None, two) == ({}, {"pass": 10}, n, False, [n])
        rate = craps.ODDS[n]
        assert one({"pass": 10, "odds": 30}, n, two) == ({"won": {"pass": 10, "odds": 30 * rate[0] // rate[1]}}, {}, None, False, [n])
        assert one({"pass": 10, "odds": 30}, n, (3, 4)) == ({"lost": {"pass": 10, "odds": 30}}, {}, None, True, [])
        a, b = craps.PLACE[n]
        assert one({"place": {str(n): 7}}, 5, two)[:2] == ({"won": {"place": {str(n): 7 * a // b}}}, {"place": {str(n): 7}})  # rounded down, and it stays up


def test_what_is_off_neither_wins_nor_loses():
    mine = {"place": {"4": 10, "6": 12}, "hard": {"4": 5}, "comes": {"4": {"bet": 10, "odds": 30}, "5": {"bet": 10}}}
    assert one(mine, None, (3, 4), on=()) == ({"lost": {"comes": {"4": {"bet": 10}, "5": {"bet": 10}}}, "back": {"comes": {"4": {"odds": 30}}}}, {"place": {"4": 10, "6": 12}, "hard": {"4": 5}}, None, False, [])
    assert one(mine, None, (2, 2), on=())[:2] == ({"won": {"comes": {"4": {"bet": 10}}}, "back": {"comes": {"4": {"odds": 30}}}}, {"place": {"4": 10, "6": 12}, "hard": {"4": 5}, "comes": {"5": {"bet": 10}}})
    assert one(mine, None, (1, 3), on=())[1]["hard"] == {"4": 5}
    assert one(mine, None, (3, 4))[1] == {} and "back" not in one(mine, None, (3, 4))[0]
    assert one(mine, None, (2, 2))[0] == {"won": {"place": {"4": 18}, "hard": {"4": 35}, "comes": {"4": {"bet": 10, "odds": 60}}}}
    assert one(mine, 9, (2, 2), on=()) == one(mine, 9, (2, 2)), "with a point everything is on"


def test_a_come_bet_moves_to_its_number():
    assert one({"come": 10}, 4, (3, 4)) == ({"won": {"come": 10}}, {}, None, True, [])
    assert one({"come": 10, "comes": {"6": {"bet": 5, "odds": 10}}}, 4, (3, 3))[:2] == ({"won": {"comes": {"6": {"bet": 5, "odds": 12}}}}, {"comes": {"6": {"bet": 10}}})  # the old one is paid, the new one takes its place
    assert one({"come": 10}, 4, (2, 2))[1:3] == ({"comes": {"4": {"bet": 10}}}, None)


def test_the_bets_for_one_roll_and_the_hardways():
    for d in ALL36:
        n = sum(d)
        won = one({"field": 10}, 4, d)
        assert won[:2] == ({"won": {"field": 20 if n in (2, 12) else 10}} if n not in (5, 6, 7, 8) else {"lost": {"field": 10}}, {})
        assert one({"seven": 10}, None, d, on=())[:2] == ({"won": {"seven": 40}} if n == 7 else {"lost": {"seven": 10}}, {})
        for k, rate in HARD.items():
            r, rest = one({"hard": {str(k): 10}}, 5, d)[:2]
            want = {"won": {"hard": {str(k): 10 * rate[0]}}} if n == k and d[0] == d[1] else {"lost": {"hard": {str(k): 10}}} if n in (k, 7) else {}
            assert r == want and bool(rest) == ("lost" not in want)


def test_the_bonus_bets_need_every_number_before_a_seven():
    b, made, point = {"small": 1, "tall": 2, "all": 3}, [], None
    for n in (2, 3, 4, 5, 4, 12, 11, 10, 9):
        r, b, point, _, made = one(b, point, (max(1, n - 6), n - max(1, n - 6)), (), made)
        assert not r
    r, b, point, _, made = one(b, point, (3, 3), (), made)
    assert r == {"won": {"small": 34}} and b == {"tall": 2, "all": 3}
    r, b, point, _, made = one(b, point, (2, 6), (), made)
    assert r == {"won": {"tall": 68, "all": 525}} and not b
    for p in (None, 6):
        assert one({"all": 3, "small": 1}, p, (3, 4), (), [2, 3])[0] == {"lost": {"all": 3, "small": 1}}


def test_need_is_enough_for_any_dice_to_come():
    """`needs` looks at one throw for each total. Whatever comes, and whatever comes after that, the bank can pay it."""
    rng = random.Random(11)
    full = lambda m, p: {"pass": m, "come": m, **({"odds": 3 * m} if p else {}), "place": {str(n): m for n in NUMBERS}, "field": m, "seven": m, "hard": {str(n): m for n in HARD}, **{k: max(1, m // 10) for k in BONUS}}  # noqa: E731
    for m in (20, 100, 500):
        two = [craps.need({"a": full(m, p), "b": full(m, p)}, p) / m for p in (*NUMBERS, None)]
        assert 100 < max(two) < 109 < FUND
    for _ in range(1500):
        point, made, bets = rng.choice([None, *NUMBERS]), [], {}
        for who in "ab":
            b = full(rng.choice([1, 7, 20]), point)
            b["comes"] = {str(n): {"bet": 7, "odds": rng.choice([0, 7, 21])} for n in rng.sample(NUMBERS, rng.randint(0, 6))}
            bets[who] = craps.tidy({k: b[k] for k in b if rng.random() < .6})
        bets = {k: b for k, b in bets.items() if b}
        fund = craps.need(bets, point) if bets else 0
        for _ in range(60):
            if not bets:
                break
            results, bets, point, _, made = craps.throw(bets, point, rng.choice(ALL36), rng.choice([(), ("a",)]), made)
            fund -= sum(craps.net_of(x) for x in results.values())
            if bets and craps.need(bets, point) > fund:
                bets = craps.given_back(bets)
            assert fund >= (craps.need(bets, point) if bets else 0)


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
    assert g(t)["shooter"] is None and g(t)["deadline"] is None and table_of(t, 2) == {"place": {"6": 12}}  # only bets that are off
    assert code(send, t, person(t, 1), "craps_roll", g(t)["from"] + 1, game=g(t)["id"], roll=g(t)["roll"]) == "not_your_turn"
    bet(t, 2, "pass", 20)
    assert g(t)["shooter"] == person(t, 1).id  # still theirs, until a seven-out
    bet(t, 1, "pass", 20)
    bet(t, 2, "pass", 0)
    roll(t)  # 7 on the come-out: the line wins, the numbers are off
    assert net(t, 1) == 90 and net(t, 2) == 34 and table_of(t, 2) == {"place": {"6": 12}} and view(t)["craps"]["made"] == []
    assert [p.stack for p in t.people.values()] == stacks and person(t, 1).bought_in == 1000 - 90
    assert [x["roll"] for x in g(t)["rolls"]] == [0, 1, 2, 3] and g(t)["rolls"][2] == {"roll": 2, "dice": [2, 2], "was": 4, "point": None, "out": False}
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
            kind = rng.choice(["pass", "odds", "place", "place", "come", "come odds", "come odds", "field", "hard", "seven", *BONUS])
            number = rng.choice(NUMBERS) if kind in ("place", "come odds") else rng.choice(list(HARD)) if kind == "hard" else None
            top = most["comes"].get(str(number)) if kind == "come odds" else most[kind][str(number)] if number else most[kind]
            kind = kind.removeprefix("come ")
            if rng.random() < .1:
                on(t, i, rng.random() < .6, now)
            if top is not None:
                assert code(bet, t, i, kind, top + 1, number, now) in ("illegal", "craps_full", "own_limit"), "more was possible than they were told"
                bet(t, i, kind, rng.choice([top, top, top // 2, 0]), number, now)
            else:
                assert code(bet, t, i, kind, 1, number, now) == "illegal"
            good(t)
            if g(t)["deadline"] and rng.random() < .5:
                now = g(t)["deadline"]
                t.tick(now)
                good(t)
        replay(t.events)


def test_numbers_come_down_when_the_bank_can_no_longer_cover_them(monkeypatch):
    t = table(6, max_bet=10)
    t.craps_game = {**g(t), "fund": 500, "put": 500}
    for i in (1, 2, 3, 4):
        bet(t, i, "place", 10, 2)
    bet(t, 1, "hard", 2, 8)
    bet(t, 1, "pass", 10)
    on(t, 1)
    dice(monkeypatch, *[(1, 1)] * 6)
    roll(t)  # only P1's number is on
    assert g(t)["fund"] == 500 - 55 and g(t)["point"] == 2 and not g(t)["last"]["back"]
    bet(t, 1, "odds", 10)
    roll(t)  # 220, the line and the odds
    assert g(t)["fund"] == 155 and g(t)["last"]["back"] and not g(t)["bets"]
    good(t)
    replay(t.events)


def test_the_bank_is_closed_when_it_has_less_than_one_bet(monkeypatch):
    t = table(2, max_bet=10)
    t.craps_game = {**g(t), "fund": 12}
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (3, 4))
    roll(t)
    assert g(t)["over"]["why"] == "broke" and not t.craps_now and net(t, 1) == 10


def test_several_bets_go_together_or_not_at_all(monkeypatch):
    t = table()
    numbers = [("place", n, 6) for n in NUMBERS]
    bets(t, 1, *numbers, ("pass", 10), ("field", 5), ("hard", 6, 5), ("seven", 5), ("small", 2), ("tall", 2), ("all", 1))
    was = json.dumps(g(t))
    for wrong, why in (([("place", 6, 12), ("place", 5, 21)], "illegal"), ([("place", 6, 12), ("come", 5)], "illegal"), ([("place", 6, 12), ("place", 6, 6)], "invalid"), ([("place", 6, 12), ("hard", 5, 6)], "invalid"),
                       ([("place", 6, 12), ("field", 4, 6)], "invalid"), ([("place", 6, 12), ("place", 6)], "invalid"), ([("place", 6, 12), ("small", 3)], "illegal"), ([("odds", 6, 1)], "illegal")):
        assert code(bets, t, 1, *wrong) == why and json.dumps(g(t)) == was
    person(t, 1).limit = 1000 + t._held(person(t, 1)) + 10
    assert code(bets, t, 1, ("place", 6, 12), ("place", 8, 12)) == "own_limit" and json.dumps(g(t)) == was
    bets(t, 1, ("place", 6, 16), ("place", 8, 0), ("place", 9, 12))  # what comes down pays for what goes up
    person(t, 1).limit = None
    replay(t.events)
    dice(monkeypatch, (2, 2))
    roll(t)
    bet(t, 1, "come", 10)
    # Everything that may come down, and one that does not lie there yet, with the point still on
    bets(t, 1, *[("place", n, 0) for n in NUMBERS], ("hard", 6, 0), ("come", 0))
    assert table_of(t, 1) == {"pass": 10, "small": 2, "tall": 2, "all": 1} and g(t)["point"] == 4
    for x in ("pass", "small", "tall", "all"):
        assert code(bet, t, 1, x, 0) == "illegal"
    assert code(bet, t, 2, "all", 1) == "illegal"  # a number has come: too late
    good(t)
    replay(t.events)


def test_one_bet_goes_as_another_comes_and_the_point_stays(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    dice(monkeypatch, (2, 2), (1, 2), (2, 2), (2, 2), (3, 4))
    roll(t)
    bet(t, 2, "come", 10)
    roll(t)
    bet(t, 2, "odds", 30, 3)
    bet(t, 2, "place", 10, 5)
    roll(t)  # the line is paid
    assert net(t, 1) == 10 and table_of(t, 2) == {"comes": {"3": {"bet": 10, "odds": 30}}, "place": {"5": 10}} and g(t)["shooter"] == person(t, 1).id  # the come bet itself is never off
    roll(t)
    bets(t, 2, ("odds", 3, 0), ("place", 5, 0), ("come", 5))
    assert g(t)["point"] == 4 and table_of(t, 2) == {"comes": {"3": {"bet": 10}}, "come": 5}
    replay(t.events)
    roll(t)
    assert net(t, 2) == -5 and g(t)["last"]["out"] and last_of(t, 2) == {"won": {"come": 5}, "lost": {"comes": {"3": {"bet": 10}}}}
    good(t)
    replay(t.events)


def test_the_switch_is_theirs_and_stays(monkeypatch):
    t = table()
    assert code(on, t, 0) == "forbidden" and view(t, person(t, 1))["you"]["craps"]["on"] is False
    on(t, 1)
    assert view(t, person(t, 1))["you"]["craps"]["on"] and not view(t, person(t, 2))["you"]["craps"]["on"] and g(t)["deadline"] is None
    for i in (1, 2):
        bet(t, i, "place", 10, 6)
    assert [x["bets"] for x in view(t)["craps"]["people"]] == [{"place": {"6": 10}, "on": True}, {"place": {"6": 10}, "on": False}]
    assert g(t)["shooter"] == person(t, 1).id and g(t)["deadline"]
    on(t, 1, False)
    assert g(t)["shooter"] is None and g(t)["deadline"] is None
    on(t, 1)
    dice(monkeypatch, (3, 4), (3, 4))
    roll(t)
    assert net(t, 1) == -10 and net(t, 2) == 0 and person(t, 1).id in g(t)["on"]
    send(t, person(t, 0), "craps_close", game=g(t)["id"], at_once=True)
    assert code(on, t, 1, False) == "stale"
    replay(t.events)


def test_the_clock_leaves_five_seconds_after_a_change():
    t = table()
    bet(t, 1, "pass", 10)
    due = g(t)["deadline"]
    bet(t, 2, "place", 10, 6, now=due - 20)
    assert g(t)["deadline"] == due
    bet(t, 2, "place", 0, 6, now=due - 1)
    assert g(t)["deadline"] == due + 4
    on(t, 2, now=due + 3)
    assert g(t)["deadline"] == due + 8 and g(t)["shooter"] == person(t, 1).id


def test_the_dice_stay_until_a_seven_out(monkeypatch):
    t = table()
    for i in (3, 1, 2):
        bet(t, i, "pass", 10)
    first = g(t)["shooter"]
    assert first == person(t, 3).id, "a bet of somebody else took the dice away"
    dice(monkeypatch, (2, 2), (2, 2), (3, 4), (2, 2), (3, 4))
    roll(t)
    roll(t)
    assert g(t)["shooter"] is None and not g(t)["bets"]
    bet(t, 1, "pass", 10)
    assert g(t)["shooter"] == first
    roll(t)
    bet(t, 1, "pass", 10)
    roll(t)
    assert g(t)["shooter"] == first
    roll(t)
    bet(t, 3, "pass", 10)
    bet(t, 1, "pass", 10)
    assert g(t)["last"]["out"] and g(t)["fresh"]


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


def test_bets_that_have_to_stay_play_on_without_their_owner(monkeypatch):
    t = table()
    p = person(t, 1)
    bets(t, 1, ("pass", 10), ("all", 2), ("small", 2), ("place", 6, 12), ("hard", 6, 5))
    dice(monkeypatch, (2, 2), (1, 2), (3, 4))
    roll(t)
    bets(t, 1, ("come", 10), ("odds", 30))
    roll(t)
    bets(t, 1, ("odds", 3, 30), ("come", 5), ("field", 5), ("seven", 5))
    on(t, 1)
    send(t, p, "leave")
    assert g(t)["bets"] == {p.id: {"pass": 10, "comes": {"3": {"bet": 10}}, "small": 2, "all": 2}} and not g(t)["on"] and g(t)["shooter"] is None and g(t)["deadline"]
    good(t)
    t.tick(g(t)["deadline"])
    assert not g(t)["bets"] and t.gone[0]["bought_in"] == 1024
    good(t)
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


def test_a_round_from_before_the_new_rules_goes_on(monkeypatch):
    t = table()
    bet(t, 1, "pass", 10)
    bet(t, 1, "place", 12, 6)
    dice(monkeypatch, (2, 2), (3, 3), (3, 4))
    roll(t)
    old = {k: x for k, x in g(t).items() if k not in ("made", "on", "holder", "rolls")}
    old = {**old, "fund": 20 * 50, "put": 20 * 50, "last": {**old["last"], "people": [{"person": person(t, 1).id, "name": "P1", "net": 14, "won": [{"bet": "6", "net": 14}]}]}}
    for x in t.events:
        if x["event"] == "craps_open":
            x.pop("rules")
    for over in (None, {"why": "bank", "net": 0, "back": 0}):
        t.craps_game = {**old, "over": over}
        new = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW + 5)
        assert g(new)["bets"] == old["bets"] and g(new)["made"] == [4] and view(new, person(new, 1), NOW + 5)["craps"]["last"]["people"][0]["won"] == {}
        balanced(new)
    t.craps_game = old
    new = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW + 5)
    assert g(new)["shooter"] == person(new, 1).id and code(bet, new, 1, "all", 1) == "illegal"
    roll(new)
    roll(new)
    assert net(new, 1) == 14 - 22 and not g(new)["bets"]
    good(new)
    replay(new.events)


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
        b.do("craps_on", on=True)
        b.do("craps_bets", **at, bets=[{"bet": "place", "number": 6, "amount": 12}, {"bet": "hard", "number": 8, "amount": 5}, {"bet": "field", "amount": 5}, {"bet": "all", "amount": 1}])
        assert b.send("craps_bets", **at, bets=[{"bet": "place", "number": 5, "amount": 5}, {"bet": "seven", "amount": 21}])["error"] == "illegal"
        assert bank.send("craps_on", on=True)["error"] == "forbidden"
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
