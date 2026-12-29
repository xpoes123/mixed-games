"""Random games: mostly what the table likes, now and then something else."""
import json
import random
from collections import Counter
from types import SimpleNamespace

import pytest

from poker import games as games_mod
from poker import table as mod
from poker.games import game as game_of
from poker.games import RANDOM, READY, START, TAIL, draw_game
from poker.table import Table
from poker.taste import HALF
from test_choice import chooser, table
from test_flip_game import all_in, flip, flips
from test_flip_roll import due, reload, send, view
from test_random import entry, ready
from test_table import NOW, code, fold_out, host, person

EIGHT = ["nlhe", "plo5", "drawmaha", "tictac", "pineapple", "sohe", "omahabac", "crayfish"]


@pytest.fixture(autouse=True)
def seeded(monkeypatch):
    monkeypatch.setattr(games_mod, "chance", random.Random(7))


def evening(games, weights, n=20_000):
    seen, last = [], None
    for _ in range(n):
        seen.append(last := draw_game(games, last, weights))
    assert all(entry(a) != entry(b) for a, b in zip(seen, seen[1:]))
    return Counter(map(entry, seen))


def test_four_in_five_are_liked_and_the_others_share_the_fifth():
    n, seen = 20_000, evening(list(READY), {"nlhe": 9, "plo5": 4, "drawmaha": 1, "tictac": 1})
    others = [k for g, k in seen.items() if g not in ("nlhe", "plo", "drawmaha", "tictac")]
    assert abs(sum(others) / n - TAIL) < .015 and len(others) == 16
    assert max(others) < 1.35 * min(others)
    assert seen["nlhe"] > seen["plo"] > seen["drawmaha"] > 2 * max(others)


def test_a_few_others_do_not_come_more_often_than_what_people_like():
    seen = evening(EIGHT, {g: 5 for g in EIGHT[:7]})
    assert 0 < seen["crayfish"] < min(seen[entry(g)] for g in EIGHT[:7])


def test_one_that_everybody_likes_does_not_take_every_other_hand():
    assert evening(EIGHT, {"nlhe": 50})["nlhe"] < 20_000 * .4


def test_only_what_is_offered_and_without_weights_all_alike():
    assert {draw_game(["omahabac"], "omahabac", {"nlhe": 3}) for _ in range(20)} == {"omahabac"}
    assert {draw_game(["nlhe", "omahabac"], "nlhe", {"nlhe": 90}) for _ in range(20)} == {"omahabac"}
    assert {draw_game(["plo", "plo5"], None, {"plo5": 90}) for _ in range(900)} == {"plo", "plo5"}


def test_only_what_people_choose_counts():
    t = ready()
    first = dict(t.liked)
    assert first == pytest.approx({"nlhe": HALF})  # chosen, then dealt
    send(t, chooser(t), "choose_game", NOW + 1, game=RANDOM)
    due(t, NOW + 7)
    assert t.hand and t.liked == pytest.approx({"nlhe": HALF ** 2})  # drawn: it only fades
    fold_out(t)
    p = chooser(t)
    p.pick = {"game": "omahabac", "bomb": False, "double": False, "always": False}
    t.bots = [p.id]
    t.choosing = None
    due(t, t.next_at)
    assert t.hand.game == "omahabac" and "omahabac" not in t.liked


def test_a_choice_counts_half_after_thirty_hands():
    t = table(3)
    t._like(["plo5"])
    for _ in range(30):
        t._fade()
    assert t.liked["plo5"] == pytest.approx(.5)


def test_random_for_everybody_changes_no_weight():
    t = table(3, games=list(READY), choice="random")
    t._like(["plo5"])
    before = dict(t.liked)
    host(t, "start")
    for _ in range(12):
        due(t, t.next_at or NOW)
        fold_out(t)
    assert t.hand_number > 8 and t.liked == before


def test_the_host_puts_games_on_the_list():
    t = table(3, games=["nlhe", "plo"])
    host(t, "docket", games=["omahabac"], on=True)
    assert t.liked == {"omahabac": 1}
    host(t, "docket", games=["crayfish", "tictac"], on=True)
    assert t.liked == {"omahabac": 1, "crayfish": .5, "tictac": .5}
    host(t, "docket", games=["omahabac"], on=False)
    assert t.liked["omahabac"] == 1  # not drawn while it is off, and not forgotten


def test_all_alike_is_the_hosts_switch():
    t = table(3)
    assert code(send, t, person(t, 1), "settings", even=True) == "forbidden"
    assert t._weights()
    host(t, "settings", even=True)
    assert t._weights() is None and view(t)["table"]["even"] is True


def test_a_restart_keeps_it_and_an_old_table_starts_anew():
    t = table(3)
    t._like(["plo5"])
    host(t, "settings", even=True)
    again = reload(t)
    assert again.liked == {"plo5": 1} and again.even is True
    state, hand = json.loads(json.dumps(t.dump()))
    del state["liked"], state["even"]
    old = Table.load(state, hand, t.clock, NOW)
    assert old.liked == {} and old._weights() == START


def test_nobody_is_told():
    t = table(3)
    t._like(["plo5"])
    for i in range(3):
        assert "liked" not in json.dumps(view(t, person(t, i)))
    assert all("liked" not in e for e in t.events)


def test_what_is_liked_but_has_no_cards_for_everybody_is_not_drawn(monkeypatch):
    few = "plo6"
    small = SimpleNamespace(**{k: getattr(game_of(few), k) for k in ("double", "two")}, seats=2, takes=lambda n: n <= 2)
    t = table(3, games=["nlhe", "omahabac", few], choice="random")
    monkeypatch.setattr(mod, "game_of", lambda g: small if g == few else game_of(g))
    t.liked = {few: 50}
    host(t, "start")
    seen = set()
    for _ in range(12):
        due(t, t.next_at or NOW)
        seen.add(t.hand.game)
        fold_out(t)
    assert seen == {"nlhe", "omahabac"}


@pytest.mark.parametrize("game", ["omahabac", RANDOM])
def test_the_game_somebody_picks_for_a_flip_counts_and_a_random_one_does_not(game):
    t = table(3, games=EIGHT)
    flip(t, game=game)
    all_in(t)
    assert flips(t) and t.liked == ({} if game == RANDOM else {game: 1})


def test_a_star_counts_for_the_game_of_its_entry_that_is_on_and_only_while_they_are_here():
    t = table(games=["nlhe", "plo5", "tictac"])
    p = person(t, 1)
    before = t._weights()
    send(t, p, "like", games=["plo", "drawmaha"])
    assert t._weights()["plo5"] == before.get("plo5", 0) + 2 and t._weights()["drawmaha"] == before["drawmaha"]
    del t.people[p.id]
    assert t._weights() == before
