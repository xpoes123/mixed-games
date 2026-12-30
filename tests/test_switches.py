"""What an audit of every switch, and of an evening with everything on, found."""
import json

import pytest

from poker.table import Settings, digest
from test_flip_roll import due, reload, send, view
from test_table import NOW, by_host, host, make, move, person


def fold_out(t, now=NOW):
    while t.hand:
        move(t, "fold", now)


def back(t, now=NOW):
    """After a restart of the server, with everybody there again."""
    t = reload(t, now)
    for p in t.people.values():
        t.set_online(p.id, True, now)
    return t


# --- the table goes on by itself ---

def test_resume_deals_nothing_over_a_flip_that_is_still_asked():
    t = make(4)
    host(t, "settings", flips=True)
    host(t, "start")
    host(t, "pause")
    fold_out(t)
    assert t.status == "paused"
    host(t, "flip_start", amount=100)
    assert t.flip
    host(t, "start")
    assert t.status == "playing" and not t.hand and t.flip
    now = NOW
    while t.flip or not t.hand or getattr(t.hand, "flip", None):
        now = max(now, t.next_event(now))  # there is always a next step
        t.tick(now)
    assert t.hand


@pytest.mark.parametrize("way", ["online", "sits"])
def test_somebody_who_comes_back_broke_is_topped_up_and_two_are_dealt_in(way):
    t = make(2)
    host(t, "settings", credit=5000)
    p = person(t, 1)
    send(t, p, "top_up", to=1000)
    host(t, "start")
    if way == "online":
        t.set_online(p.id, False, NOW)
    else:
        send(t, p, "sit_out")
    host(t, "set_stack", person=p.id, stack=0)
    fold_out(t)
    due(t, NOW + 60)
    assert not p.stack and not t.hand
    if way == "online":
        t.set_online(p.id, True, NOW + 60)
    else:
        send(t, p, "sit_in", NOW + 60)
    assert p.stack == 1000
    due(t, NOW + 120)
    assert t.hand


# --- every setting of the host, both ways ---

OTHER = {"title": "Two", "stakes": {"small_blind": 10, "big_blind": 20, "small_bet": 40, "ante": 8, "bring_in": 10}, "games": ["nlhe", "plo"], "build": "all", "rotate_every": 2, "run_twice": "ask", "roll": "off", "peel": "any", "choice": "hand", "draw": "all",
         "even": True, "act_seconds": None, "pick_seconds": None, "bank_seconds": 0, "bank_hands": 50, "bomb": 5, "bomb_dice": "both", "double": True, "straddle": True, "house": True, "house_wait": 0, "side_bets": True, "ofc": "on",
         "ofc_point": 7, "ofc_jokers": True, "bounty_card": 5, "hot_streak": 5, "red_black": True, "red_black_amount": 7, "side": "squid", "side_amount": 5, "squids": 6, "throws": False, "watch": False, "flips": False,
         "openface": False, "craps": True, "rake": 5, "rake_cap": 9, "sweat": False, "pay_to_see": False, "credit": 5000, "buy_min": 100, "buy_max": 9000, "match": False}


def test_the_list_has_every_setting():
    old = {"names", "bounty", "side_cap", "cents"}  # names of games, what only older pages send, and what is never turned back
    assert set(OTHER) == set(Settings.model_fields) - old


@pytest.mark.parametrize("key", [k for k in OTHER if k not in ("side", "side_amount", "squids")])  # those wait for the end of a round: test_sides.py
def test_a_setting_changed_in_a_hand_counts_from_the_next_one_and_stays(key):
    """There and back again: for everybody, with a restart in the middle of the hand and after it, and with another host."""
    t, now = make(3), NOW
    host(t, "settings", **{"rake_cap": {"rake": 5}, "red_black_amount": {"red_black": True}}.get(key, {"title": "T"}))
    host(t, "start")
    first = t._settings()[key]
    seen = lambda: [view(t, p, now)["table"][key] for p in t.people.values()]  # noqa: E731
    for value in (OTHER[key], first):
        while not t.hand:
            now = max(now + .1, t.next_event(now) or 0)
            t.tick(now)
        before = seen()
        by_host(t, "settings", now, **{key: value})
        t = back(t, now)
        assert seen() == before and view(t, None, now)["next_settings"][key] == value
        fold_out(t, now)
        t = back(t, now)
        assert t._settings()[key] == value and seen() != before and all(x == seen()[0] for x in seen())
        by_host(t, "transfer", now, person=next(p.id for p in t.people.values() if p.id != t.host))
        assert t._settings()[key] == value


def test_a_new_time_to_pick_the_game_counts_for_who_is_picking_now():
    t = make(3)
    host(t, "settings", games=["nlhe", "plo"], choice="hand", pick_seconds=None)
    host(t, "start")
    assert t.choosing and t.choosing["deadline"] is None and t.next_event(NOW) is None  # nothing goes on until they pick
    who = t.choosing["person"]
    send(t, t.people[who], "mark_game", game="plo")
    host(t, "settings", pick_seconds=10)
    assert t.choosing == {"person": who, "deadline": NOW + 10, "pressed": t.choosing["pressed"]}
    due(t, NOW + 9)
    assert not t.hand
    due(t, NOW + 20)
    assert t.hand and t.hand.game == "plo"


@pytest.mark.parametrize("game", ["blackjack", "baccarat", "ofc"])
def test_switched_off_after_it_was_chosen_the_button_picks_again(game):
    t = make(3)
    host(t, "settings", games=["nlhe", "plo"], choice="hand", house=True, ofc="on")
    host(t, "start")
    p = t.people[t.choosing["person"]]
    if game == "ofc":
        send(t, p, "ofc_open", point=1)
    else:
        send(t, p, "house_open", game=game, max_bet=10)
    assert not t.choosing and t.chooser == p.id
    host(t, "settings", **({"ofc": "off"} if game == "ofc" else {"house": False}))
    assert t.choosing["person"] == p.id and view(t, p)["choosing"]["yours"]
    send(t, p, "choose_game", game="plo")
    due(t, NOW + 60)
    assert t.hand.game == "plo"


@pytest.mark.parametrize("choice", ["hand", "orbit"])
def test_a_game_taken_off_the_list_after_it_was_chosen_is_not_replaced_without_asking(choice):
    t = make(3)
    host(t, "settings", games=["nlhe", "plo", "drawmaha"], choice=choice)
    host(t, "start")
    p = t.people[t.choosing["person"]]
    send(t, p, "choose_game", game="plo")
    host(t, "settings", games=["nlhe", "drawmaha"])
    assert t.choosing["person"] == p.id
    send(t, p, "choose_game", game="drawmaha")
    due(t, NOW + 60)
    assert t.hand.game == "drawmaha"


# --- what a player sets for themselves, both ways ---

MINE = {  # what is sent for on, where it is seen, what is sent for off
    "pick_game": ({"game": "plo", "always": True}, "pick", {"game": None}),
    "straddle": ({"on": True}, "straddle", {"on": False}),
    "runs": ({"always": "once"}, "runs", {"always": "ask"}),
    "top_up": ({"to": 1500}, "top_up", {}),
    "red_black_keep": ({"colour": "red"}, "red_black_every", {"colour": None}),
    "bankroll": ({"limit": 5000}, "limit", {"limit": None}),
    "like": ({"games": ["plo"]}, "likes", {"games": []}),
}


@pytest.mark.parametrize("kind", MINE)
@pytest.mark.parametrize("dealt", [False, True])
def test_what_a_player_sets_stays_until_they_take_it_back(kind, dealt):
    """After a restart, with a new host, on another device and in the next hands."""
    on, key, off = MINE[kind]
    t, now = make(4), NOW
    host(t, "settings", games=["nlhe", "plo"], choice="hand" if kind == "pick_game" else "off", straddle=True, red_black=True, run_twice="ask")
    p = person(t, 1)
    mine = lambda: view(t, t.people[p.id], now)["you"][key]  # noqa: E731
    if dealt:
        host(t, "start")
        while not t.hand:
            send(t, t.people[t.choosing["person"]], "choose_game", now, game="nlhe") if t.choosing and t.choosing["person"] != p.id else None
            now = max(now + .1, t.next_event(now) or 0)
            t.tick(now)
    was = mine()
    send(t, p, kind, now, **on)
    has = mine()
    assert has and has != was
    t = back(t, now)
    by_host(t, "transfer", now, person=person(t, 2).id)
    secret = send(t, t.people[p.id], "move", now)["secret"]
    t.move_here(secret, "elsewhere", now)
    assert t.people[p.id].token == "elsewhere" and mine() == has
    while dealt and t.hand:
        move(t, "fold", now)
    t = back(t, now)
    assert mine() == has
    send(t, t.people[p.id], kind, now, **off)
    t = back(t, now)
    assert not mine() or mine() == was or mine() == "ask"


# --- switched in the middle of the game, as the two were that evening ---

def test_craps_switched_off_in_a_hand_runs_to_its_end_gives_the_bets_back_and_opens_again():
    t = make(4)
    host(t, "settings", craps=True)
    host(t, "start")
    bank, p = person(t, 2), person(t, 1)
    send(t, bank, "craps_open", max_bet=10)
    bet = lambda: send(t, p, "craps_bet", game=t.craps_game["id"], roll=t.craps_game["roll"], bet="pass", amount=10)  # noqa: E731
    host(t, "settings", craps=False)
    t = back(t)
    bank, p = person(t, 2), person(t, 1)
    bet()
    assert view(t, p)["craps"]["people"][0]["pass"] == 10
    fold_out(t)
    assert view(t, p)["craps"] is None and t.craps_game["over"]["back"] == 10 and t.off_balance() == 0
    before = p.stack, p.bought_in
    host(t, "settings", craps=True)
    send(t, bank, "craps_open", max_bet=10)
    bet()
    assert view(t, p)["craps"]["over"] is None and (p.stack, p.bought_in) == before


def test_red_or_black_switched_off_in_a_hand_still_pays_that_flop_and_no_later_one():
    t, now = make(3), NOW
    host(t, "settings", red_black=True)
    host(t, "start")
    for i, colour in enumerate(("red", "black", "black")):
        send(t, person(t, i), "red_black", hand=t.hand_id, colour=colour)
        send(t, person(t, i), "red_black_keep", colour=colour)
    host(t, "settings", red_black=False)
    t = back(t)
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call")
        due(t)
    pays = t.history[-1]["pays"]
    assert [x["kind"] for x in pays] == ["colour"] and not t.colours and t.off_balance() == 0
    for _ in range(2):  # and when it is on again nobody has a pick they did not make
        while not t.hand:
            now = max(now + .1, t.next_event(now) or 0)
            t.tick(now)
        assert not t.colours and all(view(t, p, now)["you"]["red_black_every"] is None for p in t.people.values())
        host(t, "settings", now, red_black=True)
        fold_out(t, now)
