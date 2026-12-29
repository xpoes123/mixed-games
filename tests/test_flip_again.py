"""Players may have the same flip once more, a few times, and a game in which people decide about their cards is not flipped by chance."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from poker import recipes as mix
from poker.games import READY, game as game_of
from poker.table import FLIPS, Refused
from test_flip_game import flips
from test_flip_roll import due, reload, send, view
from test_ledger import balanced
from test_table import NOW, add, code, fold_out, host, make, person

ROOT = Path(__file__).parent.parent


def play(t, by, yes, now, **m):
    """A flip that `by` asks for. Returns when its end has been seen."""
    send(t, person(t, by), "flip_start", now, **m)
    due(t, now)
    for i in range(len(t.people)):
        p = person(t, i)
        if t.flip and p.id in t._flippers() and t.flip["answers"].get(p.id) is None:
            send(t, p, "flip_join", now, yes=i in yes)
    if t.flip:
        due(t, max(now, t.own_until or 0))
    return max(now, (t.own_until or 0) - .1)


def again(t, i):
    return view(t, person(t, i))["you"]["flip_again"]


def test_who_was_in_it_may_have_it_again_and_then_an_orbit_is_played():
    t = make(5, games=["nlhe", "plo"])
    now = play(t, 1, (1, 2, 3), NOW, amount=49)
    for n in range(1, FLIPS + 1):
        assert len(flips(t)) == n and t.history[-1]["game"] == "nlhe"
        want = {"amount": 49, "game": "nlhe"} if n < FLIPS else None
        assert [again(t, i) for i in range(5)] == [None, want, want, want, None]  # the host needs no word for it
        assert code(send, t, person(t, 4), "flip_start", now, amount=49, game="nlhe") == "flip_wait"
        for other in ({"amount": 50, "game": "nlhe"}, {"amount": 49, "game": "plo"}, {"amount": 49}, {"amount": 49, "game": "nlhe", "of": person(t, 2).id}):
            assert code(send, t, person(t, 2), "flip_start", now, **other) == "flip_wait"
        if n < FLIPS:
            now = play(t, 2, (1, 2, 3), now, **want)
    assert code(send, t, person(t, 2), "flip_start", now, amount=49, game="nlhe") == "flip_wait"
    host(t, "flip_start", now, amount=49, game="nlhe")  # the host still can
    assert t.flip
    balanced(t)


def test_nobody_is_in_it_without_a_new_yes():
    t = make(4, games=["nlhe"])
    now = play(t, 1, (1, 2, 3), NOW, amount=20)
    send(t, person(t, 2), "flip_start", now, **again(t, 2))
    due(t, now)
    v = view(t, person(t, 1), now)
    assert v["flip"]["in"] == [person(t, 2).id] and v["flip"]["needs"] == 3 and v["flip"]["yours"] is None


@pytest.mark.parametrize("how", ["no", "back", "host", "nobody"])
def test_asked_in_vain_is_asked_once(how):
    t = make(4, games=["nlhe"])
    now = play(t, 1, (1, 2, 3), NOW, amount=20)
    if how == "no":
        play(t, 2, (), now, amount=20, game="nlhe")
    else:
        send(t, person(t, 2), "flip_start", now, amount=20, game="nlhe")
        due(t, now)
        send(t, person(t, 2), "flip_cancel", now) if how == "back" else host(t, "flip_cancel", now) if how == "host" else due(t, now + 100)
    assert not t.flip and len(flips(t)) == 1 and not any(again(t, i) for i in range(4))
    assert code(send, t, person(t, 1), "flip_start", now, amount=20, game="nlhe") == "flip_wait"


def test_the_next_hand_ends_it_and_the_orbit_counts_as_before():
    t = make(3, games=["nlhe"])
    host(t, "start")
    fold_out(t)
    now = play(t, 1, (0, 1, 2), t.own_until - .1, amount=20)
    assert again(t, 1) and t.flip_hands == 3
    now = t.next_event(now)
    while not t.hand:
        now = max(now, t.next_event(now))
        t.tick(now)
    assert not again(t, 1) and code(send, t, person(t, 1), "flip_start", now, amount=20, game="nlhe") == "flip_wait"
    fold_out(t, now)
    assert not again(t, 1) and t.flip_hands == 2


def test_not_with_flips_off_without_chips_or_for_who_was_not_there():
    t = make(4, games=["nlhe"])
    play(t, 1, (1, 2, 3), NOW, amount=1000)
    lost = [i for i in (1, 2, 3) if not person(t, i).stack]
    assert lost and all(again(t, i) is None for i in lost)
    add(t, "new", NOW)
    assert again(t, "new") is None
    host(t, "settings", flips=False)
    assert not any(again(t, i) for i in (1, 2, 3) if person(t, i).stack)


def test_a_restart_and_a_table_from_before():
    t = make(4, games=["nlhe"])
    play(t, 1, (1, 2, 3), NOW, amount=20)
    assert again(reload(t), 1) == {"amount": 20, "game": "nlhe"}
    state, hand = json.loads(json.dumps(t.dump()))
    del state["flip_more"]
    assert again(type(t).load(state, hand, t.clock, NOW), 1) is None


def test_the_hosts_flips_count_too():
    t = make(3, games=["nlhe"])
    now = NOW
    for _ in range(FLIPS):
        now = play(t, 0, (0, 1, 2), now, amount=5)
    assert not again(t, 1) and view(t)["you"]["flip_again"] is None
    play(t, 0, (0, 1, 2), now, amount=5)
    assert not again(t, 1)


# ---- the game

UNFAIR = {"sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "auction", "auctionplo", "auctionbacc", "drawmaha", "drawmaha49", "drawmabacc", "drawmajack", "tictacbacc", "pass49", "teamplo"}


@pytest.mark.parametrize("game", READY)
def test_a_game_with_decisions_about_cards_is_flipped_as_plo(game):
    assert game_of(game).flips == (game not in UNFAIR)
    t = make(4, games=[game])
    now = play(t, 1, (1, 2, 3), NOW, amount=20)
    want = "plo" if game in UNFAIR else game
    assert flips(t) == [want]
    assert again(t, 1) == {"amount": 20, "game": game if game == want else None}
    play(t, 2, (1, 2, 3), now, **again(t, 2))
    assert flips(t) == [want] * 2 and t.games == [game]
    balanced(t)


@pytest.mark.parametrize("game", ["sohe", "auction", "drawmaha", "pass49"])
def test_picked_on_purpose_it_is_that_game(game):
    t = make(4, games=[game, "nlhe"])
    now = play(t, 1, (1, 2, 3), NOW, amount=20, game=game)
    assert flips(t) == [game] and again(t, 1) == {"amount": 20, "game": game}
    play(t, 2, (1, 2, 3), now, **again(t, 2))
    assert flips(t) == [game] * 2


def test_the_question_says_plo():
    t = make(3, games=["sohe"])
    send(t, person(t, 1), "flip_start", amount=20)
    due(t)
    assert view(t)["flip"]["game"] == "plo" and "game" not in view(t)["flip_by"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_knows_the_same_of_every_game():
    keys = [mix.key_of(r) for r in mix.every()]
    code = f'import {{ flippable }} from "file://{ROOT}/poker/static/recipes.js"; import {{ readFileSync }} from "node:fs"; console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(flippable)));'
    said = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(keys), capture_output=True, text=True, check=True).stdout)
    assert said == [game_of(k).flips for k in keys]
