"""Who was the bank waits some orbits before they can be it again. And what the page says the bank gains."""
import json

import pytest

from poker import house
from poker.table import Table
from test_flip_roll import due, send, view
from test_house import NOW, adds_up, stand_out, table
from test_ledger import back, reload
from test_table import code, fold_out, host, person


class Now:
    at = NOW


def on(t):
    """Time goes on until there is a hand or a question."""
    for _ in range(50):
        due(t, Now.at)
        if t.hand or t.choosing:
            return
        Now.at = max(Now.at, t.next_event(Now.at) or Now.at)
    raise AssertionError("nothing happens")


def chooser(t):
    return t.people[t.choosing["person"]]


def told(t, p):
    return view(t, p, Now.at)["choosing"]["house"]


def wait(t):
    """What the one who is choosing now is told."""
    return told(t, chooser(t))["wait"]


def opens(t, p, game="blackjack", max_bet=10):
    send(t, p, "house_open", Now.at, game=game, max_bet=max_bet)
    on(t)
    assert t.round_now


def be_bank(t, game="blackjack", bets=True):
    p = chooser(t)
    opens(t, p, game)
    for s in list(t.hand.players):
        send(t, t.people[t.dealt[s]], "house_bet", Now.at, hand=t.hand_id, amount=10 if bets else 0, **({"spot": "player"} if game == "baccarat" and bets else {}))
    stand_out(t, Now.at)
    on(t)
    return p


def poker(t):
    p = chooser(t)
    send(t, p, "choose_game", Now.at, game="nlhe")
    on(t)
    assert t.button == p.seat
    fold_out(t, Now.at)
    on(t)
    return p


def until(t, p):
    """Poker until the button comes to them."""
    for _ in range(30):
        if chooser(t) is p:
            return wait(t)
        poker(t)
    raise AssertionError("they never got the button")


def ready(n=4, **over):
    t = table(n, **over)
    host(t, "start", Now.at)
    on(t)
    return t


def refused(t, p, game="blackjack"):
    return code(send, t, p, "house_open", Now.at, game=game, max_bet=10)


@pytest.mark.parametrize("n", [2, 3, 6])
@pytest.mark.parametrize("orbits", [0, 2, 3, 5])
def test_again_after_so_many_orbits(n, orbits):
    t = ready(n, house_wait=orbits)
    p, hands = be_bank(t), t.hand_number
    for left in range(orbits - 1, 0, -1):
        assert until(t, p) == left
        for game in house.GAMES:  # one count for both
            assert refused(t, p, game) == "bank_wait"
        poker(t)
    assert until(t, p) == 0 and be_bank(t, "baccarat") is p
    assert t.hand_number - hands == n * max(1, orbits), "an orbit is as many hands as there are players"
    adds_up(t, Now.at)


def test_the_others_need_not_wait():
    t = ready(3)
    assert len({be_bank(t).id for _ in range(3)}) == 3
    assert wait(t) == 2


def test_a_round_without_bets_or_called_off_is_none():
    t = ready(3)
    p = be_bank(t, bets=False)
    assert not t.hosted and until(t, p) == 0
    opens(t, p)
    t = Table.load(json.loads(json.dumps(t.dump()[0])), None, t.clock, Now.at)  # its deck is lost: it is called off
    assert not t.hosted


def test_leaving_and_coming_back_is_no_way_round():
    t = ready(4)
    p = be_bank(t)
    i = next(i for i in range(4) if person(t, i) is p)
    if p.id == t.host:  # who would stay host without a seat
        host(t, "transfer", Now.at, person=person(t, (i + 1) % 4).id)
    send(t, p, "leave", Now.at)
    assert p.id not in t.people and p.id in t.hosted
    for _ in range(2):
        poker(t)
    q = back(t, i, "Somebody", now=Now.at, same=True)
    assert q.id != p.id and p.id not in t.hosted and t.hosted[q.id][0] == 0
    t.set_online(q.id, True, Now.at)
    assert until(t, q) == 2 and refused(t, q) == "bank_wait"


def test_a_seat_behind_the_button_is_no_orbit():
    t = ready(6)
    p = be_bank(t)
    p.seat, other = 99, next(q for q in t.people.values() if q.seat == (t.button + 1) % 6)
    p.seat, other.seat = other.seat, t.button  # as after leaving and taking the next seat
    t.choosing = None
    on(t)
    assert chooser(t) is p and wait(t) == 3


def test_restart_moving_device_and_flips():
    t = ready(3)
    p = be_bank(t)
    t = reload(t, Now.at)
    p = t.people[p.id]
    assert until(t, p) == 2
    was = json.dumps(t.hosted)
    t.hand_number += 5  # five flips
    assert json.dumps(t.hosted) == was and wait(t) == 2


def test_other_modes_count_too():
    """Only turns with the button count, whoever picked the game."""
    t = ready(3)
    p = be_bank(t)
    host(t, "settings", Now.at, choice="off")
    for _ in range(6):
        on(t)
        fold_out(t, Now.at)
    assert t.hosted[p.id][0] == 2


def test_the_host_sets_it():
    t = ready(3)
    assert view(t)["table"]["house_wait"] == 3
    p = be_bank(t)
    assert until(t, p) == 2
    host(t, "settings", Now.at, house_wait=0)
    assert wait(t) == 0
    host(t, "settings", Now.at, house_wait=5)
    assert wait(t) == 4 and code(host, t, "settings", Now.at, house_wait=4) == code(host, t, "settings", Now.at, house_wait=1) == "invalid"


def test_nobody_is_asked_when_only_the_bank_could_be_picked():
    t = ready(3, games=["nlhe"])
    p = be_bank(t)
    for _ in range(12):
        if t.choosing:
            assert chooser(t) is not p or wait(t) == 0
            if chooser(t) is p:
                break
            poker(t)
        else:
            fold_out(t, Now.at)
            on(t)
    assert chooser(t) is p


def test_a_table_from_before():
    state, hand = json.loads(json.dumps(ready(3).dump()))
    del state["house_wait"], state["hosted"]
    t = Table.load(state, hand, ready(3).clock, NOW)
    assert t.house_wait == 3 and t.hosted == {} and wait(t) == 0


def test_what_the_tile_is_told():
    t = ready(3)
    be_bank(t)
    offer = told(t, chooser(t))
    assert offer["others"] == 2 and offer["edge"] == house.EDGE and offer["wait"] == 0
