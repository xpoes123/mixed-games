"""Baccarat with the cards peeled: who does it, in which order, that nothing is told before its card has turned, and that a round comes to the same as without."""
import copy
import json
import random

import pytest

from poker import bots, house
from poker.engine import CARDS
from poker.house import DEALT, TURNED, Round
from poker.table import Clock, Table
from test_flip_roll import due, send, view
from test_house import GAMES, adds_up, bet, open_bank, rig
from test_ledger import reload
from test_table import NOW, code, host, make, person

LONG = "Kh Kc 2h 2c 8d 8c"  # three cards on each side: a tie at 0
CLOCK = Clock()


def deal(cards=None, *bets, peel=True):
    r = Round.new("x", "baccarat", [(s, 1000) for s in range(len(bets) + 1)], 0, 1000, 100, {s: None for s in range(len(bets) + 1)}, True, peel)
    for s, (n, spot) in enumerate(bets, 1):
        r.bet(s, n, spot, {"player_pair": 5, "banker_pair": 5})
    if cards:
        rig(r, cards)
    r.deal_next()
    return r


def lies(r):
    return ["".join("x" if c.get("down") else "o" for c in r.view()["sides"][k]) for k in ("player", "banker")]


@pytest.mark.parametrize("cards, steps, end", [
    ("9h 3c Kh 4c", [["ox", "xx"], ["oo", "ox"]], ["oo", "oo"]),  # a natural
    ("Kh 3c 6h 2c 4d", [["ox", "xx"], ["oo", "ox"], ["oo", "oox"]], ["oo", "ooo"]),  # only the banker draws
    ("Kh Kc 2h 6c 2d", [["ox", "xx"], ["oo", "ox"], ["oox", "oo"]], ["ooo", "oo"]),  # only the player
    (LONG, [["ox", "xx"], ["oo", "ox"], ["oox", "oo"]], ["ooo", "ooo"]),  # and both: looks the same until it has turned
])
def test_one_card_after_another(cards, steps, end):
    r = deal(cards, (20, "player"), (20, "banker"))
    for n, want in enumerate(steps):
        v = r.view()
        assert lies(r) == want and r.squeezed and r.waiting == "peel" and v["phase"] == "play" and v["won"] is None and v["turn"] == n + 1
        assert all(p["net"] is None and p["stack"] == 1000 - 30 * (p["seat"] > 0) for p in v["players"])
        assert all((x["net"] is None) == (n < 2) for p in v["players"] for x in p["side"])
        r.deal_next()
    assert r.done and lies(r) == end and r.view()["won"]


def test_it_comes_to_the_same_as_without():
    rng = random.Random(3)
    for _ in range(300):
        bets = [(rng.randint(1, 100), rng.choice(["player", "banker", "tie"])) for _ in range(3)]
        cards = " ".join(rng.sample(CARDS, 6))
        a, b = deal(cards, *bets), deal(cards, *bets, peel=False)
        assert b.done
        while not a.done:
            a.deal_next()
        assert a.nets() == b.nets() and a.stacks() == b.stacks() and a.view()["sides"].keys() == b.view()["sides"].keys() and a.winner() == b.winner() and a.used == b.used


def closed(r):
    """What a page may know: the view but for the seals, and the card that is being turned."""
    v = r.view()
    v.pop("seals")
    side, n = r.squeezed
    return json.dumps([v, r.deck["cards"][r.sides[side][n]], r.leader], sort_keys=True)


def test_what_is_told_says_nothing_about_the_rest():
    """Every card that nobody has got to yet is another one: not a letter changes."""
    rng = random.Random(5)
    for _ in range(60):
        cards = rng.sample(CARDS, 12)
        r = deal(" ".join(cards), (20, "player"), (30, "banker"), (10, "tie"))
        for known in (3, 4, 5):  # player, banker, player, banker, third: those that have opened or are being turned
            if not r.squeezed:
                break
            seen, told = set(cards[:known]), closed(r)
            rest = [c for c in CARDS if c not in seen]
            for _ in range(8):
                other = deal(" ".join([*cards[:known], *rng.sample(rest, 7)]), (20, "player"), (30, "banker"), (10, "tie"))
                while other.turn < r.turn:
                    other.deal_next()
                if other.squeezed == r.squeezed:
                    assert strip(closed(other)) == strip(told)
                else:
                    assert r.turned == 2 or other.done  # the third cards follow from four that lie open
            r.deal_next()


def strip(told):
    """The salts are new in every deck."""
    v, *rest = json.loads(told)
    for L in v["sides"].values():
        for c in L:
            c.pop("salt", None)
    return v, rest


# --- at the table ---

def seated(n=4, cards=LONG, bets=(("player", 20), ("banker", 30), ("banker", 30)), **over):
    """Seat 0 is the bank."""
    t = make(n, **{"games": GAMES, "choice": "hand", "house": True, "side_bets": True, "peel": "big", **over})
    host(t, "start")
    open_bank(t, "baccarat")
    rig(t.hand, cards)
    for i, (spot, amount) in enumerate(bets, 1):
        bet(t, i, amount, spot=spot)
    return t


def by(t):
    p = view(t)["peel"]
    return p and (p["side"], next(i for i in range(len(t.people)) if person(t, i).id == p["by"]))


def turn(t, i, now=NOW, **m):
    return send(t, person(t, i), "peel_turn", now, **{"hand": t.hand_id, "turn": t.hand.turn, **m})


def test_the_biggest_bet_on_a_side_has_its_cards():
    t = seated()
    assert by(t) == ("player", 1)
    v = view(t, person(t, 3))
    assert v["house"]["phase"] == "play" and v["turn_id"] is None and v["peel"]["card"]["card"] == "2h"
    assert v["peel"]["from"] == (NOW + DEALT) * 1000 and v["peel"]["deadline"] == (NOW + DEALT + CLOCK.squeeze) * 1000
    turn(t, 1)
    assert by(t) == ("banker", 2)  # as much as the other, and first
    assert view(t)["peel"]["deadline"] == (NOW + TURNED + CLOCK.squeeze) * 1000
    turn(t, 2)
    assert by(t) == ("player", 1)
    turn(t, 1)
    assert not t.hand and view(t)["peel"] is None and view(t)["house"]["won"] == "tie"
    adds_up(t)


def test_a_bet_that_was_changed_counts_from_then():
    t = make(4, games=GAMES, choice="hand", house=True, peel="any")
    host(t, "start")
    open_bank(t, "baccarat")
    rig(t.hand, LONG)
    bet(t, 1, 50, spot="player")
    bet(t, 2, 50, spot="player")
    bet(t, 1, 60, spot="banker")
    bet(t, 1, 50, spot="player")
    bet(t, 3, 10, spot="tie")
    assert by(t) == ("player", 2)
    turn(t, 2)
    assert by(t) == ("banker", 0)  # nobody bet on it: the bank


def test_nobody_else_and_not_the_next_card():
    t = seated(bets=(("player", 20), ("player", 10), ("tie", 5)))
    for i in (0, 2, 3):
        assert code(turn, t, i) == "stale"
    assert code(send, t, person(t, 1), "peel", hand=t.hand_id) == "stale" and code(turn, t, 1, hand="0" * 16) == "stale"
    late = t.hand.turn
    turn(t, 1)
    turn(t, 0)
    assert by(t) == ("player", 1) and code(turn, t, 1, turn=late) == code(turn, t, 1, turn=None) == "stale"  # a second press for the card before
    assert t.may_bend(person(t, 1).id, t.hand_id) and not t.may_bend(person(t, 0).id, t.hand_id)


def test_the_time_runs_out_for_everyone():
    t, now, n = seated(), NOW, 0
    while t.hand:
        now = t.next_event(now)
        t.tick(now)
        n += 1
    assert n == 3 and now == NOW + DEALT + 2 * TURNED + 3 * CLOCK.squeeze  # the worst there is
    adds_up(t, now)


@pytest.mark.parametrize("how", ["offline", "leave"])
def test_who_goes(how):
    t = seated()
    if how == "leave":
        send(t, person(t, 1), "leave")
    else:
        t.set_online(person(t, 1).id, False, NOW)
        t.tick(NOW)
    assert view(t)["peel"]["side"] == "banker" and view(t)["peel"]["deadline"] == (NOW + TURNED + CLOCK.squeeze) * 1000
    turn(t, 2)
    assert not t.hand  # the third card is not waited for either
    adds_up(t)


def test_nobody_there_nobody_waits():
    t = make(3, games=GAMES, choice="hand", house=True, peel="big")
    host(t, "start")
    open_bank(t, "baccarat")
    bet(t, 1, 20, spot="player")
    for i in range(3):
        t.set_online(person(t, i).id, False, NOW)
    t.tick(NOW + 20)
    assert not t.hand and view(t)["house"]["phase"] == "done"


def test_off_with_the_same_setting_as_the_river():
    t = seated(peel="off")
    assert not t.hand and view(t)["house"]["phase"] == "done" and all(e["type"] != "turn" for e in view(t)["house"]["log"])
    t = make(3, games=GAMES, choice="hand", house=True, peel="any")
    host(t, "start")
    open_bank(t)
    bet(t, 1, 20), bet(t, 2, 20)
    assert view(t)["peel"] is None  # not in blackjack


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.parametrize("turns", [0, 1, 2])
def test_a_restart_in_the_middle(turns, old):
    """And a rollback: the version before knows nothing of this, reads the round as one before the cards, and deals the very same ones."""
    a, b = seated(), None
    for i in (1, 2)[:turns]:
        turn(a, i)
    seen = view(a, person(a, 3))
    if old:
        state, hand = json.loads(json.dumps(a.dump()))
        for k in ("peel", "turned"):
            hand["house"].pop(k)
        hand["house"] |= {"game": "baccarat"}  # but what is paid is told by `fee`, and a version from before that calls it off: tests/test_house.py
        b = Table.load(state, hand, a.clock, NOW)
        for p in b.people.values():
            b.set_online(p.id, True, NOW)
        assert b.hand.betting and b.hand.bets.keys() == a.hand.bets.keys()
        b.tick(b.deadline)
        assert not b.hand
    else:
        b = reload(a)
        after = view(b, person(b, 3))
        assert after["house"] == seen["house"] and {**after["peel"], "from": 0, "deadline": 0} == {**seen["peel"], "from": 0, "deadline": 0} and after["peel"]["deadline"] >= seen["peel"]["deadline"]  # a little more time after a restart
        b = reload(b)
        while b.hand:
            turn(b, by(b)[1])
    while a.hand:
        turn(a, by(a)[1])
    assert {p.id: p.stack for p in a.people.values()} == {p.id: p.stack for p in b.people.values()} and [x["net"] for x in view(b)["ledger"]] == [x["net"] for x in view(a)["ledger"]]
    adds_up(b)


def test_nothing_is_written_down_before_the_end():
    t = seated()
    for i in (1, 2):
        kept = json.dumps([t.events, t.log, t.house_past, view(t)["ledger"], [p.stack for p in t.people.values()]])
        assert "house_end" not in kept and "wins" not in kept and "loses" not in kept
        before = copy.deepcopy([t.events, view(t)["ledger"], view(t)["people"]])
        turn(t, i)
        assert [t.events, view(t)["ledger"], view(t)["people"]] == before
    turn(t, 1)
    assert "house_end" in json.dumps(t.events)


def test_bots_peel_quickly():
    t, now, rng, waits = make(5, games=GAMES, choice="hand", house=True, side_bets=True, peel="big"), NOW, random.Random(8), []
    host(t, "start")
    while len(t.house_past) < 8:
        due(t, now)
        busy = False
        for p in list(t.people.values()):
            v = {**json.loads(json.dumps(view(t, p, now))), "now": now * 1000}
            if q := bots.asked(v):
                if (v["choosing"] or {}).get("yours"):
                    m = {"type": "house_open", "game": "baccarat", "max_bet": v["choosing"]["house"]["usual"]} if not v["choosing"]["house"]["wait"] else bots.reply(v, rng)
                else:
                    m = bots.reply(v, rng)
                if q[0] == "peel_turn":
                    waits.append(now + bots.delay(v, rng) - v["peel"]["from"] / 1000)
                t.command(p.id, m, now)
                busy = True
        if not busy:
            now = max(now + .01, t.next_event(now) or now)
    assert len(waits) >= 16 and .79 < min(waits) and max(waits) < 1.81 < CLOCK.squeeze
    adds_up(t, now)


def test_the_page_and_the_server_count_the_same():
    page = (house.BOOK.parent / "static/house.js").read_text()
    pace = {k: float(v) for k, v in __import__("re").findall(r"(\w+): (\.?\d[\d.]*)", page[page.index("const PACE"):].split("}")[0])}
    assert 4 * pace["shut"] + pace["open"] == pytest.approx(DEALT)
    assert pace["over"] + pace["lands"] + pace["open"] == pytest.approx(TURNED) and pace["sides"] + pace["shut"] <= pace["open"] + .11
