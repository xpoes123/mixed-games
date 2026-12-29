"""The host's setting `choice: "random"`: the server draws every game and nobody picks."""
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from poker import games as games_mod
from poker import table as mod
from poker.games import DOUBLE, GAMES, RANDOM, READY, SINGLES, name_of
from poker.table import DRAW, Table
from test_choice import chooser, table
from test_flip_roll import due, flip, reload, send, view
from test_gamelog import check_fields, replay
from test_ledger import balanced
from test_random import entry
from test_table import NOW, code, fewer_seats, fold_out, host, make, person


def rand(n=3, **over):
    return make(n, **{"games": list(READY), "choice": "random", "rotate_every": 1, **over})


def draws(t):
    return [e["game"] for e in t.events if e["event"] == "choice" and e["by"] == "random" and e["person"] is None]


def hands(t, n, now=NOW, restart=False):
    """The games of the next n hands, everybody folding, and the time after them."""
    seen = []
    for _ in range(n):
        if not t.hand:
            now = max(now, t._deal_at())
            due(t, now)
        seen.append(t.hand.game)
        now = fold_out(t, now)
        if restart:
            t = reload(t, now)
    return seen, now, t


def big(t, now=NOW):
    """As if the pot had been big: time to draw before the deal, which is at `now` + 6."""
    t.next_at = t.own_until = now + 6
    t.spare = 3


@pytest.fixture
def seeded(monkeypatch):
    monkeypatch.setattr(games_mod.secrets, "choice", random.Random(7).choice)


def test_nobody_is_asked_and_everybody_sees_the_game_before_the_cards():
    t = rand(house=True)
    host(t, "start")
    due(t)
    assert t.hand and t.button == 0
    fold_out(t)
    big(t)
    first = t.history[-1]["game"]
    for q in t.people.values():
        v = view(t, q, NOW + 1)
        assert v["choosing"] is None and v["next_hand_at"] == int((NOW + 6) * 1000) and v["table"]["choice"] == RANDOM
        assert v["table"]["game"] == first and v["table"]["next_game"] is None and v["table"]["hands_left"] == 0
    assert code(send, t, person(t, 1), "choose_game", game="nlhe") == code(send, t, person(t, 1), "house_open", game="blackjack", max_bet=100) == "stale"
    assert code(send, t, person(t, 1), "pick_game", game="nlhe") == "illegal"
    at = NOW + 6 - DRAW
    assert t.next_event(NOW + 1) == at
    due(t, at - .01)
    assert len(draws(t)) == 1
    due(t, at)
    game = draws(t)[1]
    assert not t.hand and entry(game) != entry(first)
    for q in t.people.values():
        v = view(t, q, at)
        assert v["log"][-1]["text"] == f"Random game: {name_of(game)}" and v["table"]["game"] == game and v["table"]["hands_left"] == 1
        assert v["next_hand_at"] == int((NOW + 6) * 1000)
    due(t, NOW + 6)
    assert t.hand.game == game and len(draws(t)) == 2 and t.button == 1
    check_fields(t.events)


def test_the_end_of_a_hand_keeps_its_time():
    t = rand()
    host(t, "start")
    _, now, t = hands(t, 1)
    big(t, now)
    t.spare = DRAW - .1
    due(t, now + 5.9)
    assert len(draws(t)) == 1
    due(t, now + 6)
    assert t.hand.game == draws(t)[1]


def test_the_draw_is_even_and_never_the_same_twice(seeded):
    t = rand(even=True)
    host(t, "start")
    seen, now, t = hands(t, 1500)
    menu = [entry(g) for g in seen]
    assert seen[-20:] == draws(t)[-20:] and all(a != b for a, b in zip(menu, menu[1:]))
    count = Counter(menu)
    each = 1500 / len({entry(g) for g in SINGLES})
    assert len(count) == len({entry(g) for g in SINGLES}) and all(abs(n - each) < 5 * each ** .5 for n in count.values())
    size = Counter(g for g in seen if entry(g) == "plo")
    assert len(size) == 3 and all(abs(n - count["plo"] / 3) < 5 * (count["plo"] / 3) ** .5 for n in size.values())
    balanced(t)


def test_the_log_replays():
    t = rand(bounty_card=5)
    host(t, "start")
    seen, now, t = hands(t, 12)
    assert seen == draws(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()
    assert next(e for e in t.events if e["event"] == "create")["choice"] == RANDOM
    check_fields(t.events)


@pytest.mark.parametrize("restart", [False, True])
def test_a_game_stays_for_as_many_hands_as_the_host_says(restart):
    t = rand(rotate_every=3)
    host(t, "start")
    seen, now, t = hands(t, 9, restart=restart)
    games = draws(t)
    assert len(games) == 3 and seen == [g for g in games for _ in range(3)]
    due(t, t._deal_at())
    left = [view(t)["table"]["hands_left"]]
    fold_out(t, now + 6)
    left.append(view(t)["table"]["hands_left"])
    assert left == [3, 2]


def test_one_game_and_only_omahas():
    t = rand(games=["sohe"])
    host(t, "start")
    seen, _, t = hands(t, 4)
    assert seen == ["sohe"] * 4 and not draws(t) and not any("Random" in x["text"] for x in t.log)
    t = rand(games=["plo", "plo5", "plo6"])
    host(t, "start")
    seen, _, t = hands(t, 12)
    assert all(a != b for a, b in zip(seen, seen[1:]))


def test_in_order_and_dealers_choice_are_as_they_were():
    t = make(3, games=["nlhe", "plo", "sohe"], rotate_every=2)
    host(t, "start")
    assert hands(t, 7)[0] == ["nlhe", "nlhe", "plo", "plo", "sohe", "sohe", "nlhe"] and not draws(t)
    t = table()
    host(t, "start")
    assert t.choosing and view(t)["table"]["hands_left"] is None


@pytest.mark.parametrize("before", ["off", "hand", "orbit"])
def test_switched_to_in_the_middle_of_a_hand(before):
    t = make(3, games=["nlhe", "plo", "sohe"], choice=before, rotate_every=6, bomb=5)
    host(t, "start")
    if t.choosing:
        send(t, chooser(t), "choose_game", game="plo", bomb=True)
    due(t)
    game, p = t.hand.game, person(t, 1)
    if before != "off":
        send(t, p, "pick_game", game="nlhe", always=True)
    host(t, "settings", choice="random", rotate_every=1, bomb=0)
    assert t.choice == before and t.hand.game == game
    t = reload(t)  # still waits for the next hand
    assert t.choice == before and t.new_settings["choice"] == RANDOM
    fold_out(t)
    assert t.choice == RANDOM and not t.choosing and view(t)["table"]["hands_left"] == 0
    seen, now, t = hands(t, 3)
    assert seen == draws(t) and seen[0] != game and not t.history[-1]["bomb"]
    # A pick made ahead waits quietly for when dealer's choice comes back.
    host(t, "settings", now, choice="hand")
    if before != "off":
        assert person(t, 1).pick["game"] == "nlhe"
        t.button = 0
        due(t, t._deal_at())
        assert t.hand.game == "nlhe" and t.dealt[t.button] == p.id
    else:
        assert t.choosing
    check_fields(t.events)


def test_switched_away_after_the_draw():
    t = rand(games=["nlhe", "plo", "sohe"])
    host(t, "start")
    _, now, t = hands(t, 1)
    big(t, now)
    due(t, now + 6 - DRAW)
    game = t.games[t.game_index]
    host(t, "settings", now + 5, choice="off", rotate_every=2)
    assert not t.chooser
    seen, now, t = hands(t, 3)
    order = t.games
    assert seen == [game, game, order[(order.index(game) + 1) % 3]]


def test_while_somebody_is_asked():
    t = table(games=["nlhe", "plo"])
    host(t, "start")
    assert t.choosing
    host(t, "settings", choice="random", rotate_every=1)
    assert not t.choosing
    due(t)
    assert t.hand.game == draws(t)[0]


def test_a_game_taken_off_the_list_after_the_draw(monkeypatch):
    t = rand(games=["nlhe", "plo", "sohe"])
    host(t, "start")
    _, now, t = hands(t, 1)
    big(t, now)
    due(t, now + 5)
    game = draws(t)[-1]
    rest = [g for g in t.games if g != game]
    host(t, "settings", now + 5, games=rest)
    due(t, now + 6)
    assert t.hand.game in rest and len(draws(t)) == 3 and t.hand.game == draws(t)[-1]


def test_a_game_without_enough_cards_is_never_dealt(monkeypatch):
    t = rand(4, games=["nlhe", "sohe", "plo5", "tictac"])
    fewer_seats(monkeypatch, sohe=3, plo5=2)
    host(t, "start")
    seen, now, t = hands(t, 30)
    assert set(seen) == {"nlhe", "tictac"}
    big(t, now)
    # Two go: every game fits, and one of the small ones is drawn. Then somebody comes back before the deal.
    for i in (2, 3):
        send(t, person(t, i), "sit_out", now)
    monkeypatch.setattr(mod, "draw_game", lambda games, last, weights: "plo5" if "plo5" in games else "tictac")
    due(t, now + 6 - DRAW)
    assert draws(t)[-1] == "plo5" and not t.hand
    send(t, person(t, 2), "sit_in", now + 5)
    due(t, now + 6)
    assert t.hand.game == draws(t)[-1] == "tictac" and t.button in t.dealt
    # In the middle of its hands too.
    t.rotate_every, now = 5, now + 6
    fold_out(t, now)
    send(t, person(t, 2), "sit_out", now)
    t.game_index = t.games.index("plo5")
    assert t.hands_in_game == 1 and view(t, now=now)["table"]["hands_left"] == 4
    send(t, person(t, 2), "sit_in", now)
    assert view(t, now=now)["table"]["hands_left"] == 0
    due(t, now + 6)
    assert t.hand.game == "tictac"


def dealt(t, n, now=NOW):
    """(game, bomb, two boards) of the next n hands, without playing them."""
    out = []
    for i in range(n):
        due(t, now + i)
        h = t.hand
        out.append((h.game, bool(h.bomb), h.double))
        t.void_hand(now + i)
        host(t, "start", now + i)
    return out


def test_what_the_host_set_for_the_other_ways_does_not_count():
    t = rand(bomb=5, double=True)  # only the game is drawn
    host(t, "start")
    assert not any(b or d for _, b, d in dealt(t, 30)) and not any("bomb" in x["text"] or "double" in x["text"] for x in t.log)
    assert t.bomb == 5 and t.double  # kept for dealer's choice


def test_full_random(seeded, monkeypatch):
    r = random.Random(3)
    monkeypatch.setattr(mod.secrets, "randbelow", r.randrange)
    t = rand(draw="all", bomb=5)
    host(t, "start")
    seen = dealt(t, 1500)
    can = [d for g, _, d in seen if g in DOUBLE]
    assert abs(sum(b for _, b, _ in seen) - 300) < 5 * 240 ** .5 and abs(sum(can) - len(can) / 4) < 5 * (len(can) * 3 / 16) ** .5
    assert not any(d for g, _, d in seen if g not in DOUBLE) and len({g for g, _, _ in seen}) == len(SINGLES)  # three players: no teams
    assert any(b and d for _, b, d in seen)
    check_fields(t.events)


def test_the_page_says_the_same_chances():
    page = (Path(mod.__file__).parent / "static/panel.js").read_text()
    assert f"About 1 in {mod.BOMB_IN} is a bomb pot, 1 in {mod.BOARDS_IN} has two boards" in page


@pytest.mark.parametrize("draw", ["bombs", "double_bombs"])
def test_only_bombs(draw):
    t = rand(draw=draw, bomb=5)
    host(t, "start")
    seen = dealt(t, 200)  # the few games without two boards have to come up
    assert all(b and d == (draw == "double_bombs") for _, b, d in seen)
    assert (set(SINGLES) - {g for g, _, _ in seen} >= set(SINGLES) - DOUBLE) == (draw == "double_bombs")


def test_everybody_sees_what_was_drawn_before_the_cards():
    t = rand(draw="double_bombs", bomb=5, games=["nlhe", "plo", "tictac"])
    host(t, "start")
    assert view(t)["table"]["drawn"] == {"bomb": True, "double": True} and t.hand.bomb == 50 and t.hand.double
    while t.hand:
        t.command(t._actor().id, {"type": "act", "turn_id": t.turn_id, "action": "fold"}, NOW)
    big(t)
    at = t._draw_at()
    assert view(t)["table"]["drawn"] is None and view(t)["table"]["draw"] == "double_bombs"
    due(t, at)
    game = draws(t)[-1]
    for q in t.people.values():
        v = view(t, q, at)
        assert not t.hand and v["table"]["drawn"] == {"bomb": True, "double": True} and v["log"][-1]["text"] == f"Random game: {name_of(game, True)}, bomb pot"
    t = reload(t, at)
    due(t, t._deal_at())
    assert (t.hand.game, t.hand.bomb, t.hand.double) == (game, 50, True)
    e = next(e for e in reversed(t.events) if e["event"] == "choice")
    assert (e["game"], e["bomb"], e["double"], e["person"]) == (game, True, True, None)
    check_fields(t.events)


def test_what_was_drawn_stays_with_its_game(monkeypatch):
    t = rand(draw="all", bomb=5, games=["nlhe", "plo"], rotate_every=3)
    monkeypatch.setattr(mod.secrets, "randbelow", lambda n: 0)
    host(t, "start")
    now = NOW
    for i in range(3):
        due(t, now)
        assert t.hand.bomb and t.hand.double and len(draws(t)) == 1
        monkeypatch.setattr(mod.secrets, "randbelow", lambda n: 1)
        while t.hand:
            t.command(t._actor().id, {"type": "act", "turn_id": t.turn_id, "action": "fold"}, now)
        t = reload(t, now)
        now = t._deal_at()
    due(t, now)
    assert len(draws(t)) == 2 and not t.hand.bomb and not t.hand.double


def test_one_game_with_bombs_is_told():
    t = rand(draw="bombs", bomb=5, games=["nlhe"])
    host(t, "start")
    assert t.log[-1]["text"] == "Random game: No Limit Hold'em, bomb pot"


def test_no_kind_that_cannot_be_dealt():
    t = make(3, games=["tesseract"])
    assert code(host, t, "settings", choice="random", draw="double_bombs", bomb=5) == "no_double"
    assert code(host, t, "settings", choice="random", draw="bombs") == "invalid" and not t.new_settings
    host(t, "settings", games=["nlhe", "tesseract"], choice="random", draw="double_bombs", bomb=5)
    assert code(host, t, "settings", games=["tesseract"]) == "no_double" and code(host, t, "settings", bomb=0) == "invalid"
    assert code(host, t, "settings", draw="anything") == "invalid"
    host(t, "settings", games=["tesseract"], draw="bombs")
    host(t, "settings", choice="off", bomb=0)
    for over in ({"draw": "bombs"}, {"draw": "double_bombs", "bomb": 5, "games": ["tesseract"]}):
        with pytest.raises(mod.Refused):
            rand(**over)
    assert make(3, draw="bombs").choice == "off"  # the kind alone says nothing


def test_another_kind_starts_with_the_next_hand(monkeypatch):
    t = rand(rotate_every=5)
    host(t, "start")
    due(t)
    host(t, "settings", draw="double_bombs", bomb=5)
    assert not t.hand.bomb and view(t)["table"]["draw"] == "game"
    fold_out(t)
    assert view(t)["table"]["hands_left"] == 0
    now = t.next_at  # an auction takes its time
    due(t, now)
    assert t.hand.bomb and t.hand.double and t.hand.game in DOUBLE
    host(t, "settings", now, choice="off")
    t.void_hand(now)
    host(t, "start", now)
    due(t, now)
    assert not t.hand.bomb and not t.hand.double


@pytest.mark.parametrize("drawn", [False, True])
def test_a_restart(drawn):
    t = rand()
    host(t, "start")
    _, now, t = hands(t, 1)
    if drawn:
        due(t, now + 5)
    before = draws(t)
    t = reload(t, now + 5)
    for q in t.people.values():
        t.set_online(q.id, True, now + 5)
    assert t.choice == RANDOM
    due(t, now + 6)
    assert draws(t)[:len(before)] == before and len(draws(t)) == 2 and t.hand.game == draws(t)[1]


def test_what_is_stored_can_be_read_by_the_version_before():
    t = rand()
    host(t, "start")
    due(t)
    assert t.dump()[0]["choice"] == "off" and t.dump()[0]["random"] == [True, False]
    host(t, "settings", choice="off")
    host(t, "settings", choice="random")
    state = t.dump()[0]
    assert state["new_settings"]["choice"] == "off" and state["random"] == [True, True] and t.new_settings["choice"] == RANDOM
    now = fold_out(t)
    due(t, now + 5)
    state, hand = json.loads(json.dumps(t.dump()))
    del state["random"]  # as that version stores it again
    t = Table.load(state, hand, t.clock, now + 5)
    assert t.choice == "off"
    due(t, now + 6)
    assert t.hand


def test_a_flip_or_an_update_in_between():
    t = rand()
    host(t, "start")
    _, now, t = hands(t, 1)
    t.hold(True, now + 1)
    due(t, now + 7)
    assert len(draws(t)) == 1 and not t.hand
    t.hold(False, now + 7)
    flip(t, [0, 1, 2], now=now + 7)
    assert t.history[-1]["kind"] == "flip" and len(draws(t)) == 1
    due(t, t._deal_at())
    assert len(draws(t)) == 2 and t.hand.game == draws(t)[1] and entry(draws(t)[0]) != entry(draws(t)[1])


def test_only_the_host_and_only_known_words():
    t = rand()
    assert code(send, t, person(t, 1), "settings", choice="off") == "forbidden"
    assert code(host, t, "settings", choice="anything") == "invalid"
    assert set(GAMES) >= set(READY)
