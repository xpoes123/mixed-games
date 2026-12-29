"""What everybody chooses at the same time can be taken back while somebody else still has to choose. Nobody learns anything from it, and it buys no time."""
import json
import random

import pytest

from poker.engine import CARDS, Hand, IllegalAction
from poker.games import Stakes
from poker.table import Table, _ms
from test_flip_roll import due, reload
from test_gamelog import check_fields, replay
from test_ledger import balanced
from test_pineapple import own
from test_table import NOW, code, fold_out, host, make, move, person, to_the_choice

GAMES = {"pass49": 3, "pineapple": 1, "irish": 2, "sohe": 2, "sobacc": 2}


def at_the_choice(game, n=3, **over):
    t = make(n, games=[game], **{"act_seconds": 30, "bank_seconds": 60} | over)
    host(t, "start")
    to_the_choice(t)
    return t


def do(t):
    return t.hand.legal(t.hand.to_pass[0])["pick"]["do"]


def choose(t, i, cards, now=NOW):
    move(t, do(t), now, person(t, i), cards=cards)


def back(t, i, now=NOW, **m):
    return t.command(person(t, i).id, {"type": "take_back", "hand": t.hand_id, "turn": t.hand.turn, **m}, now)


def seen(t, i, now=NOW):
    return json.loads(json.dumps(t.view_for(person(t, i).id, now)))


def may(t, i, now=NOW):
    return seen(t, i, now)["you"]["take_back"]


@pytest.mark.parametrize("game", GAMES)
def test_as_if_nothing_had_been_chosen(game):
    n = GAMES[game]
    t = at_the_choice(game)
    before, dump = {i: seen(t, i) for i in range(3)}, t.hand.dump()
    first, second = list(range(n)), list(range(1, n + 1))
    assert not any(may(t, i) for i in range(3))
    choose(t, 1, first)
    assert [bool(may(t, i)) for i in range(3)] == [False, True, False] and may(t, 1)["until"] == _ms(NOW + 90)
    back(t, 1)
    assert {i: seen(t, i) for i in range(3)} == before, "the others see what they saw before anybody chose, and so does the one who took it back"
    assert t.hand.dump() == dump, "a stored hand, also one read by an older version, has no trace of it"
    seat = person(t, 1).seat
    had = own(t.hand, seat)
    choose(t, 1, second)
    choose(t, 0, first)
    choose(t, 2, first)
    now = own(t.hand, seat)
    if game == "pass49":
        assert t.hand.passed[t.hand.seats.index(seat)][0]["gave"] == sorted((had[i] for i in second), key=CARDS.index)
    elif game in ("sohe", "sobacc"):
        assert set(now[:2]) == {had[i] for i in second}
    else:
        assert sorted(now) == sorted(c for i, c in enumerate(had) if i not in second)
    assert not any(may(t, i) for i in range(3)) and t.chose == {}
    fold_out(t)
    check_fields(t.events)
    assert replay(t.events)[1] == []
    balanced(t)


@pytest.mark.parametrize("game", GAMES)
def test_the_last_one_cannot_and_nobody_can_after_it(game):
    t, first = at_the_choice(game), list(range(GAMES[game]))
    turn = t.hand.turn
    for i in range(3):
        assert code(back, t, i) == "stale", "nothing chosen yet"
        choose(t, i, first)
    for i in range(3):
        assert code(back, t, i) == code(back, t, i, turn=turn) == "stale"


def test_two_at_once():
    """The last choice and the taking back arrive together. Whichever is first counts, and the other does no harm."""
    for back_first in (True, False):
        t = at_the_choice("pass49", 2)
        turn = t.hand.turn
        choose(t, 0, [0, 1, 2])
        if back_first:
            back(t, 0, turn=turn)
            move(t, "pass", NOW, person(t, 1), cards=[0, 1, 2])
            assert t.hand.to_pass == [person(t, 0).seat] and may(t, 1) and not may(t, 0)
            choose(t, 0, [2, 3, 4])
        else:
            choose(t, 1, [0, 1, 2])
            assert code(back, t, 0, turn=turn) == "stale"
        assert t.hand.turn > turn and not t.hand.to_pass
    t = at_the_choice("pass49")
    choose(t, 0, [0, 1, 2])
    choose(t, 1, [0, 1, 2])
    back(t, 0)
    assert code(back, t, 0) == "stale"
    back(t, 1)
    assert len(t.hand.to_pass) == 3 and len(t.passing) == 3


def test_the_time_is_the_same_as_without_it():
    t = at_the_choice("pass49")
    p, ends = person(t, 1), NOW + 90
    p.bank = 60
    for at in (10, 31, 50, 80):  # past the 30 seconds the bank runs, and not twice
        choose(t, 1, [0, 1, 2], NOW + at)
        assert p.bank == pytest.approx(60 - max(0, at - 30))
        assert may(t, 1, NOW + at)["until"] == _ms(ends)
        back(t, 1, NOW + at + 2)
        assert p.bank == pytest.approx(60) and t.passing[p.id] == NOW + 30 and t._pass_ends(p.id) == ends
    choose(t, 1, [1, 2, 3], NOW + 85)
    assert may(t, 1, NOW + 89.9) and may(t, 1, NOW + 90) is None and code(back, t, 1, NOW + 90) == "stale"


def test_out_of_time_what_was_chosen_first_counts():
    for left in (False, True):
        t = at_the_choice("pineapple")
        seat = person(t, 1).seat
        had = own(t.hand, seat)
        usual = t.hand.usual_pick(seat)[0]
        mine = (usual + 1) % 3  # not the card that the server would pick itself
        choose(t, 1, [mine])
        back(t, 1)
        t = reload(t)
        for i in range(3):
            t.set_online(person(t, i).id, True, NOW)
        choose(t, 0, [0])
        choose(t, 2, [0])
        if left:
            t.command(person(t, 1).id, {"type": "leave"}, NOW + 1)
        else:
            due(t, NOW + 90)
            assert person(t, 1).sitting_out
        assert t.hand.held[t.hand.seats.index(seat)] == [[c, False] for i, c in enumerate(had) if i != mine]


def test_who_was_chosen_for_cannot_take_that_back():
    t = at_the_choice("pass49", act_seconds=10, bank_seconds=0)
    t.passing[person(t, 0).id] = t.passing[person(t, 2).id] = NOW + 50
    due(t, NOW + 10)
    assert person(t, 1).id not in t.passing and not may(t, 1, NOW + 10) and code(back, t, 1, NOW + 10) == "stale"


def test_all_in_and_the_cards_stay_closed():
    t = make(3, games=["pass49"], act_seconds=30)
    for i in range(3):
        person(t, i).stack = 40
    host(t, "start")
    while not t.passing:
        r = t.hand.legal()["raise"]
        move(t, r["kind"], amount=r["max"]) if r else move(t, "call" if t.hand.legal()["call"] else "check")
    assert t.hand.view(None)["street"] == "first pass" and all(p["all_in"] for p in t.hand.view(None)["players"])
    before = {i: seen(t, i) for i in range(3)}
    choose(t, 0, [0, 1, 2])
    back(t, 0)
    assert {i: seen(t, i) for i in range(3)} == before
    for i in (1, 0, 2):
        choose(t, i, [0, 1, 2])
    assert t.hand.view(None)["street"] == "second pass"


def test_away_without_a_limit():
    t = at_the_choice("pass49", act_seconds=None)
    choose(t, 1, [0, 1, 2])
    assert may(t, 1) == {"until": None}
    t.set_online(person(t, 1).id, False, NOW)
    back(t, 1)  # it was on its way when the line went
    assert t.passing[person(t, 1).id] == NOW + 30, "who is not there holds up nobody for long"
    due(t, NOW + 30)
    assert person(t, 1).id not in t.passing


def test_a_restart_in_the_middle():
    t = at_the_choice("pass49")
    choose(t, 1, [0, 1, 2])
    t = reload(t)
    assert may(t, 1)["until"] == _ms(NOW + 90)
    back(t, 1)
    twin = reload(t)
    assert twin.hand.dump() == t.hand.dump() and len(twin.hand.to_pass) == 3 and twin.turn_id == t.turn_id
    state, hand = json.loads(json.dumps(twin.dump()))
    del state["chose"]  # stored by a version that knows nothing of it
    old = Table.load(state, hand, t.clock, NOW)
    assert len(old.passing) == 3 and not may(old, 1)
    choose(old, 1, [2, 3, 4])
    assert may(old, 1)


def test_only_your_own():
    t = at_the_choice("pass49")
    choose(t, 1, [0, 1, 2])
    assert code(back, t, 0) == code(back, t, 2) == "stale" and len(t.passing) == 2
    assert code(back, t, 1, hand="0" * 16) == code(back, t, 1, turn=t.hand.turn + 1) == "stale"
    assert "take_back" not in t.public_view(NOW).get("you", {}) and '"take_back"' not in json.dumps(t.public_view(NOW))


@pytest.mark.parametrize("game", GAMES)
def test_what_it_was_reaches_nobody(game):
    """The same hand, with one card or another chosen first and taken back: everybody else gets the same bytes all along, and so does the game log."""
    n = GAMES[game]

    def play(first):
        random.seed(5)
        t = at_the_choice(game, 4)
        d = t.hand.dump()
        d["decks"][0] |= {"cards": CARDS, "order": list(range(52)), "salts": [f"{i:032x}" for i in range(52)]}
        t.hand = Hand.load(d | {"id": "h", "places": 1})
        told = []

        def look():
            for i in range(4):
                if i != 1:
                    told.append(json.dumps(scrub(seen(t, i))))
            told.append(json.dumps(scrub(t.public_view(NOW))) + json.dumps(scrub(t.events)))
        choose(t, 1, first)
        look()
        back(t, 1)
        look()
        choose(t, 1, list(range(n)))
        look()
        for i in (3, 0, 2):
            choose(t, i, list(range(n)))
            look()
        fold_out(t)
        look()
        return told

    def scrub(x):
        if isinstance(x, dict):
            return {k: scrub(v) for k, v in x.items() if not isinstance(v, str) or k not in ("turn_id", "boot", "person", "id", "by", "host", "request", "hand")}
        return [scrub(v) for v in x] if isinstance(x, list) else x
    assert play(list(range(n))) == play(list(range(1, n + 1)))


def test_in_teams_nobody_chooses_at_the_same_time():
    t = make(4, games=["teamplo"])
    host(t, "start")
    assert not t.passing and not any(may(t, i) for i in range(4)) and all(code(back, t, i) == "stale" for i in range(4))


def test_the_engine_refuses_what_there_is_not():
    h = Hand.new("h", "pass49", [(1, 1000), (2, 1000), (3, 1000)], 3, Stakes())
    for seat in (1, 9):
        with pytest.raises(IllegalAction):
            h.take_back(seat)
