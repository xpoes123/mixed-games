"""Dealer's choice: a game picked by chance. The server draws it just before the deal."""
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from poker import games as games_mod
from poker import table as mod
from poker.games import DOUBLE, FAMILY, RANDOM, READY, draw_game, name_of
from poker.table import DRAW, Table
from test_choice import chooser, table
from test_flip_roll import due, flip, reload, send, view
from test_gamelog import check_fields, replay
from test_ledger import balanced
from test_table import NOW, add, code, fewer_seats, fold_out, host, person


def entry(game):
    return FAMILY.get(game, game)


def drawn(t):
    """(person, game) for every game that was drawn."""
    return [(e["person"], e["game"]) for e in t.events if e["event"] == "choice" and e["by"] == "random"]


def ready(**over):
    """Just after a first hand, as if the pot had been big: somebody is asked, and the next deal is at NOW + 6."""
    t = table(3, **{"games": list(READY), **over})
    host(t, "start")
    send(t, chooser(t), "choose_game", game=t.games[0])
    due(t)
    fold_out(t)
    assert t.next_at == t.own_until < NOW + 6 and t.choosing
    t.next_at = t.own_until = NOW + 6
    t.spare = 3
    return t


# --- the draw ---

def test_every_entry_of_the_menu_is_as_likely_and_then_every_number_of_cards():
    n = 24_000
    seen = Counter(draw_game(list(READY)) for _ in range(n))
    menu = Counter(entry(g) for g in seen.elements())
    assert set(seen) == set(READY) and len(menu) == 16
    assert all(abs(k - n / 16) < 6 * (n / 16) ** .5 for k in menu.values())  # six standard deviations
    assert all(abs(seen[g] - n / 48) < 6 * (n / 48) ** .5 for g in ("plo", "plo5", "plo6"))
    assert all(abs(seen[g] - n / 80) < 6 * (n / 80) ** .5 for g in ("sohe", "sobacc", "sojack", "sodraw", "sodrawbacc"))
    assert all(abs(seen[g] - n / 48) < 6 * (n / 48) ** .5 for g in ("auction", "auctionplo", "auctionbacc"))


def test_not_the_same_entry_twice_in_a_row():
    assert {draw_game(["nlhe", "plo", "plo5"], "plo5") for _ in range(100)} == {"nlhe"}
    assert {draw_game(["plo", "plo5", "plo6"], "plo5") for _ in range(200)} == {"plo", "plo6"}  # one entry: another number
    assert draw_game(["nlhe"], "nlhe") == "nlhe"
    assert {draw_game(["nlhe", "plo"], "sohe") for _ in range(100)} == {"nlhe", "plo"}


def test_it_is_drawn_with_the_secrets_module(monkeypatch):
    asked = []
    monkeypatch.setattr(games_mod.secrets, "choice", lambda x: asked.append(x) or x[-1])
    assert draw_game(["nlhe", "plo", "plo6"]) == "plo6" and asked == [[["nlhe"], ["plo", "plo6"]], ["plo", "plo6"]]


def test_the_families_are_those_of_the_page():
    source = (Path(mod.__file__).parent / "static/families.js").read_text()
    page = {}
    for sizes in re.findall(r"sizes: \[(\[.*\])\] \}", source):
        ids = re.findall(r'\[(?:\d|"[^"]+"), "(\w+)"\]', sizes)
        page |= dict.fromkeys(ids[1:], ids[0])
    assert page == FAMILY


# --- at the table ---

def test_nobody_knows_it_before_it_is_drawn():
    t = ready(house=True)
    p = chooser(t)
    before = {q.id: view(t, q, NOW + 1) for q in t.people.values()}
    send(t, p, "choose_game", NOW + 1, game=RANDOM)
    at = NOW + 6 - DRAW
    assert not t.choosing and not t.chooser and t.next_event(NOW + 1) == at
    due(t, at - .01)
    assert not drawn(t) and p.id not in t.picked
    for q in t.people.values():
        v = view(t, q, NOW + 2)
        assert v["table"]["game"] == before[q.id]["table"]["game"] and v["log"] == before[q.id]["log"] and v["choosing"] is None
        assert v["next_hand_at"] == int((NOW + 6) * 1000)
        assert v["you"]["pick"] == ({"game": RANDOM, "bomb": False, "double": False, "always": False} if q is p else None)
        assert RANDOM not in json.dumps({**v, "you": None})  # not even that it will be one
    due(t, at)
    (who, game), = drawn(t)
    assert who == p.id and not t.hand and p.pick is None and t.games[t.game_index] == game
    for q in t.people.values():
        v = view(t, q, at)
        assert v["log"][-1]["text"] == f"{p.name} chose a random game: {name_of(game)}" and v["table"]["game"] == game and v["next_hand_at"] == int((NOW + 6) * 1000)
    due(t, NOW + 6)
    assert t.hand.game == game and t.dealt[t.button] == p.id
    check_fields(t.events)


def test_with_no_time_left_it_is_drawn_with_the_deal():
    t = ready()
    p = chooser(t)
    send(t, p, "choose_game", NOW + 15, game=RANDOM)
    assert not drawn(t) and t.next_event(NOW + 15) <= NOW + 15
    t.tick(NOW + 15)
    assert t.hand.game == drawn(t)[0][1]


def test_the_end_of_a_hand_keeps_its_time():
    t = ready()
    p = chooser(t)
    send(t, p, "pick_game", game=RANDOM, always=True)
    t.spare = DRAW - .1
    due(t, NOW + 5.9)
    assert not drawn(t)
    due(t, NOW + 6)
    assert t.hand.game == drawn(t)[0][1]
    fold_out(t, NOW + 6)
    assert t.spare < DRAW  # a small pot: straight on


def test_who_asked_for_it_keeps_the_button_when_somebody_sits_down_before_them():
    t = table(4, games=list(READY))
    host(t, "start")
    send(t, chooser(t), "choose_game", game="nlhe")
    due(t, NOW + 6)
    send(t, person(t, 1), "sit_out", NOW + 6)
    fold_out(t, NOW + 6)
    p = chooser(t)
    assert p is person(t, 2)
    send(t, p, "choose_game", NOW + 7, game=RANDOM)
    t = reload(t, NOW + 7)
    send(t, person(t, 1), "sit_in", NOW + 7)
    assert not t.choosing
    due(t, NOW + 12)
    assert t.button == 2 and drawn(t)[0][0] == p.id and t.hand.game == drawn(t)[0][1]


def test_who_asked_for_it_and_goes_passes_the_choice_on():
    t = ready()
    p = chooser(t)
    send(t, p, "choose_game", NOW + 1, game=RANDOM)
    send(t, p, "sit_out", NOW + 2)
    assert t.choosing and chooser(t) is not p and t.kept is None
    due(t, NOW + 10)
    assert not t.hand and not drawn(t)


def test_it_can_be_changed_until_it_is_drawn():
    t = ready()
    p = chooser(t)
    send(t, p, "choose_game", game=RANDOM)
    send(t, p, "pick_game")
    assert chooser(t) is p
    send(t, p, "choose_game", game=RANDOM)
    send(t, p, "pick_game", game="tictac")
    due(t, NOW + 6)
    assert t.hand.game == "tictac" and not drawn(t) and t.button == p.seat


def test_every_time_draws_every_time_and_never_the_same_twice():
    t, now = ready(), NOW
    for p in t.people.values():
        send(t, p, "pick_game", game=RANDOM, always=True)
    first = t.picked.copy()
    for _ in range(60):
        now = t._deal_at()
        due(t, now)
        assert (t.dealt[t.button], t.hand.game) == drawn(t)[-1]
        fold_out(t, now)
    games = drawn(t)
    assert len(games) == 60 and all(p.pick["always"] for p in t.people.values())
    for i in range(3):
        mine = [entry(g) for g in [first.get(games[i][0]), *(g for _, g in games[i::3])]]
        assert all(a != b for a, b in zip(mine, mine[1:]))
    balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == view(t, now=now)["ledger"]
    check_fields(t.events)


def test_only_games_the_table_allows_and_the_players_can_play(monkeypatch):
    offered = []
    monkeypatch.setattr(mod, "draw_game", lambda games, last, weights: offered.append(games) or draw_game(games, last, weights))
    t = ready(games=["nlhe", "plo5", "sohe"], house=True)
    fewer_seats(monkeypatch, sohe=2)
    send(t, chooser(t), "choose_game", NOW + 7, game=RANDOM)
    due(t, NOW + 7)
    assert offered == [["nlhe", "plo5"]] and t.hand.game in offered[0]


def test_bomb_and_double_board_stay_the_persons_own_choice(monkeypatch):
    for game in ("tictac", "plo6"):
        monkeypatch.setattr(mod, "draw_game", lambda games, last, weights: game)
        t = ready(bomb=5, double=True)
        p = chooser(t)
        send(t, p, "choose_game", NOW + 7, game=RANDOM, bomb=True, double=True)
        due(t, NOW + 7)
        assert (t.hand.game, t.hand.bomb, t.hand.double) == (game, 50, game in DOUBLE)
        assert t.log[-1]["text"] == f"{p.name} chose a random game: {name_of(game, game in DOUBLE)}, bomb pot"
        check_fields(t.events)


def test_what_cannot_be():
    t = ready()
    p, other = chooser(t), next(q for q in t.people.values() if q is not chooser(t))
    assert code(send, t, p, "choose_game", game=RANDOM, bomb=True) == code(send, t, p, "choose_game", game=RANDOM, double=True) == "illegal"
    assert code(send, t, other, "choose_game", game=RANDOM) == "forbidden"
    assert code(host, t, "settings", games=[RANDOM, "nlhe"]) == "invalid"
    t = table(choice="off")
    assert code(send, t, person(t, 0), "pick_game", game=RANDOM) == "illegal"
    t = table(double=True, games=["tesseract"])
    assert code(send, t, person(t, 0), "pick_game", game=RANDOM, double=True) == "illegal"  # it never has two boards


@pytest.mark.parametrize("when", ["asked", "drawn"])
def test_a_restart(when):
    t = ready()
    p = chooser(t)
    send(t, p, "choose_game", NOW + 1, game=RANDOM)
    if when == "drawn":
        due(t, NOW + 5)
        game = drawn(t)[0][1]
    t = reload(t, NOW + 5)
    for q in t.people.values():
        t.set_online(q.id, True, NOW + 5)
    due(t, NOW + 6)
    assert len(drawn(t)) == 1 and t.hand.game == drawn(t)[0][1] and t.button == p.seat
    assert when == "asked" or t.hand.game == game
    assert t.picked[p.id] == t.hand.game and reload(t, NOW + 6).picked == t.picked


def test_a_table_from_before():
    t = ready()
    state, hand = json.loads(json.dumps(t.dump()))
    del state["kept"], state["picked"]
    t = Table.load(state, hand, t.clock, NOW)
    send(t, chooser(t), "choose_game", NOW + 7, game=RANDOM)
    due(t, NOW + 7)
    assert t.hand.game == drawn(t)[0][1]


def test_once_around_it_is_drawn_once():
    t, now, seen = table(3, "orbit", games=list(READY)), NOW, []
    host(t, "start")
    for p in t.people.values():
        send(t, p, "pick_game", game=RANDOM, always=True)
    for _ in range(9):
        now = t._deal_at()
        due(t, now)
        seen.append(t.hand.game)
        fold_out(t, now)
        t = reload(t, now)
    games = [g for _, g in drawn(t)]
    assert len(games) == 3 and seen == [g for g in games for _ in range(3)]


def test_a_flip_or_an_update_in_between_draws_nothing():
    t = ready()
    p = chooser(t)
    send(t, p, "choose_game", NOW + 1, game=RANDOM)
    t.hold(True, NOW + 1)
    due(t, NOW + 7)
    assert not drawn(t) and not t.hand
    t.hold(False, NOW + 7)
    flip(t, [0, 1, 2], now=NOW + 7)
    assert t.history[-1]["kind"] == "flip" and not drawn(t)
    due(t, t._deal_at())
    assert len(drawn(t)) == 1 and t.hand.game == drawn(t)[0][1] and t.button == p.seat


def test_the_bank_after_a_random_game_was_taken_back():
    t = ready(house=True)
    p = chooser(t)
    send(t, p, "choose_game", game=RANDOM)
    send(t, p, "pick_game")
    send(t, p, "house_open", game="blackjack", max_bet=100)
    assert t.kept is None
    due(t, NOW + 6)
    assert view(t)["house"]["game"] == "blackjack" and not drawn(t)
