"""A flip is played in the game of the hand before it, and changes nothing after."""
import json
import random
from collections import Counter

import pytest

from poker import handfile as hf
from poker import table as mod
from poker.engine import CARDS, Hand
from poker.games import SINGLES, Stakes
from conftest import enough
from test_bomb import settle
from test_choice import choose
from test_flip_roll import due, flip, send, view
from test_handfile import fits
from test_ledger import balanced
from test_split_games import GAMES as SPLIT, live_boards, throw
from test_table import NOW, code, fewer_seats, fold_out, host, make, person

SCHEMA = json.loads((hf.Path(__file__).parent.parent / "docs/hand.schema.json").read_text())


@pytest.mark.parametrize("game", SINGLES)
def test_every_game_pays_right(game):
    halves = Counter()
    for seed in range(150):
        rng = random.Random(f"{game}{seed}")
        seats = rng.sample(range(10), rng.randint(2, 6))
        start, amount, button = {s: rng.randint(100, 400) for s in seats}, rng.randint(1, 100), rng.choice(seats)
        d = Hand.new("h", game, list(start.items()), button, Stakes(), flip=amount).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand = throw(Hand.load(d))
        view = hand.view(None)
        ring = sorted(seats, key=lambda s: (s <= button, s))
        assert hand.done and view["kind"] == "flip" and view["game"] == game and "draw" not in {e.get("name") for e in view["log"]}
        hole = {p["seat"]: [c["card"] for c in hand.view(p["seat"])["players"][i]["cards"]] for i, p in enumerate(view["players"])}
        same = {"auctionbacc": "drawmabacc"}.get(game, game)  # a flip has no auction
        got = settle(same, ring, dict.fromkeys(ring, amount), set(), hole, live_boards(view))
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
            halves[w["half"]] += 1
        assert result == got
        assert hand.stacks() == {s: start[s] - amount + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        obj = hf.dump_hand(hand, rng.choice([None, *seats]))
        assert fits(obj, SCHEMA, SCHEMA) and hf.loads(hf.dumps(obj)) == ([obj], [])
    enough(set(halves) >= ({"high" if same in ("plo8", "bigo") else "omaha", *SPLIT[same]} if same in SPLIT else {None}), set(halves))


@pytest.mark.parametrize("choice", ["off", "hand", "orbit"])
@pytest.mark.parametrize("flips", [False, True])
def test_the_games_go_on_as_if_there_had_been_none(choice, flips):
    """The same evening with and without flips."""
    t, now, games = make(3, games=["plo", "drawmaha", "omahabac"], rotate_every=2, choice=choice), NOW, []
    rng = random.Random(4)
    host(t, "start")
    for n in range(9):
        due(t, now)
        if t.choosing:
            choose(t, rng.choice(t.games), now)
            due(t, now)
        games.append((t.hand.game, t.button))
        fold_out(t, now)
        now += 7
        if flips and n % 2:
            state = t.game_index, t.hands_in_game, t.button, t.orbit
            for _ in range(n % 3 + 1):
                flip(t, [0, 1, 2], 10, now)
                now = t.own_until
                assert view(t)["history"][-1]["kind"] == "flip" and view(t)["history"][-1]["game"] == ("plo" if games[-1][0] == "drawmaha" else games[-1][0])
            assert state == (t.game_index, t.hands_in_game, t.button, t.orbit)
        balanced(t)
    if choice == "off":
        assert [g for g, _ in games] == [g for g in ["plo", "drawmaha", "omahabac", "plo", "drawmaha"] for _ in (1, 2)][:9]
    rng = random.Random(4)
    if choice == "hand":
        assert [g for g, _ in games] == [rng.choice(t.games) for _ in games]
    if choice == "orbit":
        assert [g for g, _ in games] == [g for g in (rng.choice(t.games) for _ in range(3)) for _ in range(3)]
    assert [b for _, b in games] == [0, 1, 2] * 3


def test_before_the_first_hand_and_after_a_choice():
    t = make(3, games=["omahajack", "plo"], choice="hand")
    flip(t, [0, 1])
    assert t.history[-1]["game"] == "omahajack"
    host(t, "start")
    choose(t, "plo")  # chosen, but not dealt yet: a flip comes first
    due(t)
    fold_out(t)
    choose(t, "omahajack", NOW + 1)
    host(t, "flip_start", NOW + 1, amount=10)
    due(t, NOW + 1)
    assert view(t, now=NOW + 1)["flip"]["game"] == "omahajack"
    for i in range(3):
        send(t, person(t, i), "flip_join", NOW + 1, yes=True)
    due(t, NOW + 6)
    assert t.history[-1]["game"] == "omahajack" and t.history[-1]["kind"] == "flip"
    due(t, t.next_at)
    assert t.hand.game == "omahajack"


def test_no_more_people_than_the_deck_has_cards_for(monkeypatch):
    t = make(4, games=["plo6"])
    fewer_seats(monkeypatch, plo6=2)
    host(t, "flip_start", amount=10)
    due(t)
    for i in (0, 1):
        send(t, person(t, i), "flip_join", yes=True)
    assert code(send, t, person(t, 2), "flip_join", yes=True) == "table_full"
    send(t, person(t, 0), "flip_join", yes=True)  # already in
    send(t, person(t, 0), "flip_join", yes=False)
    for i in (2, 3):
        send(t, person(t, i), "flip_join", yes=i == 2)
    due(t)
    assert set(t.dealt) == {1, 2} and t.history[-1]["kind"] == "flip"
