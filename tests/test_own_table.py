"""Games that people put together, at a table: the list, chance, flips, dealer's choice, a restart, and a step back to a version that knows nothing of them. What is dealt: test_own_games.py."""
import json

import pytest

from poker.games import READY, draw_game, game
from poker.recipes import every, key_of
from test_choice import chooser, due, send, table, view
from test_flip_game import all_in, flip, flips
from test_menu import play, reload
from test_table import NOW, code, host, make, person

A, B = "h2-9", "s5-2x-five-bacc-jack"
OWN = {key_of(r) for r in every()} - set(READY)


def names(t):
    return t.public_view(NOW)["table"]["names"]


@pytest.mark.parametrize("games", [["o5-few-pass"], ["o5-xx"], ["h2"], ["O5"], ["s5-2x-9"], ["o5-draw-pass"], ["h2-9 "], ["h2-9" + "-draw" * 20], [["h2-9"]], [None], [{}], [A, A], "h2-9"])
def test_no_page_is_believed(games):
    t = make(games=["nlhe"])
    assert code(host, t, "settings", games=games) == "invalid" and t.games == ["nlhe"]
    assert code(host, t, "docket", games=games, on=True) == "invalid" or games == [A, A]


@pytest.mark.parametrize("name", ["", " ", "x" * 25, 5, None, ["a"], "a\u202eb", "a\nb"])
def test_a_name_is_short_plain_text(name):
    t = make(games=["nlhe"])
    assert code(host, t, "settings", games=[A], names={A: name}) == "invalid"
    assert code(host, t, "settings", games=["nlhe"], names={"nlhe": "Mine"}) == "invalid" and names(t) == {}


def test_a_game_for_fewer_than_sit_here_is_refused():
    small = next(k for k in sorted(OWN) if game(k).seats < 6)
    t = make(6, games=["nlhe"])
    assert code(host, t, "settings", games=[A, small]) == "too_many_players" and t.games == ["nlhe"]
    host(t, "settings", games=[A])
    assert t.games == [A]


def test_the_list_goes_round_with_own_games_and_their_names():
    t = make(3, games=[A, "nlhe", B], names={A: "Lines"}, rotate_every=1)
    host(t, "start")
    seen = []
    for _ in range(4):
        seen.append(t.hand.game)
        play(t)
        t.tick(t.next_at)
        t.now_ = t.next_at or t.now_
    assert seen == [A, "nlhe", B, A] and names(t) == {A: "Lines"}
    assert all(A not in line["text"] and B not in line["text"] for line in t.log)


def test_chance_takes_them_as_often_as_any_entry():
    seen = [draw_game([A, B, "plo", "plo5"]) for _ in range(3000)]
    assert all(800 < seen.count(g) < 1200 for g in (A, B))
    t = make(3, games=[A, B], choice="random")
    host(t, "start")
    t.tick(NOW + 10)
    t.tick(NOW + 20)
    assert t.hand.game in (A, B)


@pytest.mark.parametrize("game", [A, B, "o5-dice-pass-few", "o6-16-pass-bid-most", "s5-draw-bid-five-bacc-jack"])
def test_a_flip_of_one(game):
    t = make(4, games=["nlhe", game], names={game: "Mine"})
    flip(t, game=game)
    assert "Mine" in " ".join(line["text"] for line in t.log)
    assert reload(t).flip["game"] == game
    all_in(t)
    assert flips(t) == [game] and sum(p.stack for p in t.people.values()) == 4000


def test_the_dealer_picks_one():
    t = table(3, games=["nlhe", A, B])
    host(t, "start")
    send(t, chooser(t), "choose_game", game=B)
    due(t)
    assert t.hand.game == B and "chose 7-card SOHE, two boards" in t.log[-1]["text"]
    p = t._next_button(t._ready())
    assert code(send, t, p, "pick_game", NOW, game="o5-dice") == "illegal"
    send(t, p, "pick_game", NOW, game=A, always=True)
    assert reload(t).people[p.id].pick["game"] == A and view(t, p)["you"]["pick"]["game"] == A


def test_a_restart_and_a_step_back():
    t = make(3, games=[A, "plo", B], names={A: "Lines", B: "Both"})
    host(t, "start")
    host(t, "settings", games=[B, "nlhe"], names={B: "Next"})
    again = reload(t)
    assert (again.games, again.own_names, again.new_settings, again.hand.game) == (t.games, t.own_names, t.new_settings, A)
    state = t.dump()[0]
    assert state["games"] == ["plo"] and state["game_index"] == 0 and state["new_settings"]["games"] == ["nlhe"] and "names" not in state["new_settings"]
    alone = make(3, games=[A, B])
    state = alone.dump()[0]
    assert state["games"] and set(state["games"]) <= set(READY) and reload(alone).games == [A, B]


def test_an_older_version_finds_no_game_that_it_does_not_know():
    """All that it reads. It drops the hand that is on, gives the bets back, and shows the hands that are over by their key."""
    t = table(3, games=["nlhe", A, B], names={A: "Lines"})
    host(t, "start")
    send(t, chooser(t), "choose_game", game=A)
    due(t)
    send(t, t._next_button(t._ready()), "pick_game", NOW, game=B, always=True)
    state = {k: v for k, v in t.dump()[0].items() if k not in ("own", "own_next", "own_names", "names_next", "flip_game", "counts", "usual", "likes", "like_names", "build", "liked", "history", "events")}
    left = [k for k, v in state.items() if f'"{A}"' in json.dumps(v) or f'"{B}"' in json.dumps(v)]
    assert left == ["picked", "people"]  # what somebody picked: it asks whether that is on its list
