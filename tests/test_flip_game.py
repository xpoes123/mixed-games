"""Who starts a flip may also pick its game, or a random one. The hands that follow never notice."""
import json

import pytest

from poker.games import READY, SINGLES, name_of
from poker.table import RANDOM, Refused
from test_flip_roll import due, reload, send, view
from test_flip_stack import fold_out, say, told
from test_gamelog import check_fields, replay
from test_ledger import balanced
from test_table import NOW, code, host, make, person


def flip(t, by=0, now=NOW, amount=100, **m):
    send(t, person(t, by), "flip_start", now, amount=amount, **m)
    due(t, now)


def all_in(t, now=NOW):
    for i in range(len(t.people)):
        if t.flip:
            say(t, i, now=now)
    due(t, max(now, t.own_until or 0))


def flips(t):
    return [h["game"] for h in t.history if h.get("kind") == "flip"]


@pytest.mark.parametrize("game", SINGLES)
def test_every_game_with_a_full_table(game):
    t = make(6, games=list(READY))
    flip(t, game=game)
    v = view(t)
    assert v["flip"]["game"] == v["flip_by"]["game"] == game
    assert f"P0 offers a flip for 100 each: {name_of(game)}" in [line["text"].replace("\u00a4", "100") for line in t.log]
    all_in(t)
    assert flips(t) == [game] and len(t.history[-1]["players"]) == 6
    assert t.events[[e["event"] for e in t.events].index("flip")]["game"] == game
    balanced(t)
    check_fields(t.events)
    assert replay(t.events)[1] == []


def test_without_a_game_it_is_as_before():
    t = make(3, games=["plo", "nlhe"])
    flip(t)
    assert view(t)["flip"]["game"] == "plo" and "game" not in view(t)["flip_by"]


def test_only_games_of_this_table():
    t = make(3, games=["nlhe", "plo"])
    for game in ("sohe", "blackjack", "baccarat", "nonsense"):
        assert code(lambda: flip(t, game=game)) and not t.flip
    with pytest.raises(Refused, match="illegal"):
        flip(t, game="sohe")
    flip(t, game="plo")
    assert t.flip


def test_a_random_one_is_drawn_when_it_is_dealt():
    seen = set()
    for _ in range(40):
        t = make(3, games=["nlhe", "plo", "sohe"])
        flip(t, game=RANDOM)
        assert view(t)["flip"]["game"] == view(t)["flip_by"]["game"] == RANDOM and "a random game" in told(t)[-1]
        t = reload(t, NOW)
        all_in(t)
        seen.update(flips(t))
        assert f"Random game for the flip: {name_of(flips(t)[0])}" in told(t)
    assert seen == {"nlhe", "plo", "sohe"}


@pytest.mark.parametrize("over", [{"rotate_every": 2}, {"choice": "hand"}, {"choice": "orbit"}])
@pytest.mark.parametrize("game", ["plo", RANDOM])
def test_the_next_hands_do_not_notice(over, game):
    """The same table with and without two flips in between: same games, same buttons, same person to choose."""
    def evening(flipping):
        t, now, seen = make(3, games=["nlhe", "sohe", "plo"], **over), NOW, []
        host(t, "start")
        for n in range(9):
            for _ in range(20):
                if t.hand:
                    break
                if t.choosing:
                    seen.append(("chooses", t.choosing["person"] == person(t, 0).id, person(t, 0).seat))
                    t.command(t.choosing["person"], {"type": "choose_game", "game": ["sohe", "nlhe", "plo"][n % 3]}, now)
                now = max(now, t.next_event(now) or now)
                t.tick(now)
            seen.append((t.hand.game, t.button, t.hands_in_game))
            if flipping and n in (1, 4):
                flip(t, now=now, game=game)
            fold_out(t, now)
            if t.flip:
                before = t.game_index, t.button, t.hands_in_game, t.chooser, t.orbit, dict(t.picked)
                all_in(t, now)
                assert (t.game_index, t.button, t.hands_in_game, t.chooser, t.orbit, t.picked) == before
                flip(t, now=now)  # nor is it the hand before for the next flip
                last = next(h["game"] for h in reversed(t.history) if h.get("kind") != "flip")
                assert view(t)["flip"]["game"] == ("plo" if last == "sohe" else last)  # nobody has to split their cards in a flip
                host(t, "flip_cancel", now)
        assert len(flips(t)) == 2 * flipping
        balanced(t)
        return seen
    assert evening(True) == evening(False)


def test_a_proposal_for_a_stack_after_the_hand():
    t = make(4, games=["nlhe", "drawmaha"])
    host(t, "start")
    flip(t, 1, amount=1000, of=person(t, 2).id, game="drawmaha")
    v = view(t)
    assert v["flip"] is None and v["flip_by"] == {"person": person(t, 1).id, "vote": True, "of": person(t, 2).id, "game": "drawmaha"}
    assert told(t)[-1] == "P1 proposes a flip for P2's stack: Drawmaha"
    t = reload(t, NOW)
    fold_out(t)
    assert view(t)["flip"]["game"] == "drawmaha"
    all_in(t)
    assert flips(t) == ["drawmaha"]


def test_a_game_taken_off_the_list_meanwhile():
    t = make(3, games=["nlhe", "plo"])
    host(t, "start")
    flip(t, game="plo")
    t.games = ["nlhe"]
    fold_out(t)
    assert not t.flip and "No flip: Pot Limit Omaha is no longer on the list" in told(t)


def test_an_older_server_can_read_it():
    t = make(3, games=["nlhe", "plo"])
    flip(t, game="plo")
    state = json.loads(json.dumps(t.dump()))[0]
    assert state["flip"]["game"] == "plo"
    del t.flip["game"]  # and one of the older server is read here
    assert view(t)["flip"]["game"] == "nlhe"
