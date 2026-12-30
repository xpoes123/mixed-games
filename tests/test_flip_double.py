"""A flip on two boards: half the pot on each, said to everybody before they say yes."""
import json
import random
from collections import Counter

import pytest

from poker import handfile as hf
from poker.engine import CARDS, Hand
from poker.games import RANDOM, READY, Stakes, game as game_of, name_of
from poker.table import FLIPS, Refused
from conftest import enough
from test_bomb import settle
from test_flip_again import again, play
from test_flip_game import all_in, flip, flips
from test_flip_games import SCHEMA
from test_flip_roll import due, reload, send, view
from test_flip_stack import fold_out, stacks, told
from test_gamelog import check_fields, replay
from test_handfile import JS_GAMES, fits, needs_node, node, plain, record
from test_ledger import balanced
from test_split_games import live_boards, throw
from test_table import NOW, code, host, make, move, person

CAN = [g for g in READY if game_of(g).double]
CANNOT = [g for g in READY if g not in CAN]


def last(t):
    return t.history[-1]


# --- the money ---

@pytest.mark.parametrize("game", CAN)
def test_the_money_against_a_count_of_its_own(game):
    """Two to six people, any stacks and shares: every part of every pot on each board, against `settle`, which knows nothing of the engine."""
    tally = Counter()
    for seed in range(60):
        rng = random.Random(f"{game}{seed}")
        seats = rng.sample(range(6), rng.randint(2, 6))
        start, button = {s: rng.randint(1, rng.choice([9, 400])) for s in seats}, rng.choice(seats)
        top = sorted(start.values())[-2]
        amount = rng.randint(1, top) if seed % 3 else top
        d = Hand.new("h", game, list(start.items()), button, Stakes(), flip=amount, double=True).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand = throw(Hand.load(d))
        v, ring = hand.view(None), sorted(seats, key=lambda s: (s <= button, s))
        paid = {s: min(amount, start[s]) for s in ring}
        assert hand.done and v["double"] is True and v["kind"] == "flip" and v["name"] == name_of(game, True)
        assert {e["seat"]: e["amount"] for e in v["log"] if e["type"] == "ante"} == paid
        assert [len(b) for b in v["boards"]] == [game_of(game).board] * 2
        hole, boards = {p["seat"]: [c["card"] for c in p["cards"]] for p in v["players"]}, live_boards(v)
        every = [c for cards in hole.values() for c in cards] + [c["card"] for b in v["boards"] for c in b]
        assert len(set(every)) == len(every)
        got, result = settle(game, ring, paid, set(), hole, boards), Counter()
        for w in v["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and sum(got.values()) == sum(paid.values())
        assert hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        obj = hf.dump_hand(hand, rng.choice([None, *seats]))
        assert obj["game"]["boards"] == 2 and fits(obj, SCHEMA, SCHEMA) and hf.loads(hf.dumps(obj)) == ([obj], [])
        winners = {k[2] for k in got}
        tally.update({"side pots": len({k[1] for k in got}) > 1, "scoop": len(winners) == 1, "one each": len(winners) > 1, "odd": sum(paid.values()) % 2, "six": len(seats) == 6, "two": len(seats) == 2})
    enough(all(tally[k] for k in ("side pots", "scoop", "one each", "odd", "six", "two")), tally)


@needs_node
def test_the_browser_writes_the_same_file_of_it():
    for game in CAN:
        if game not in JS_GAMES:
            continue
        start = {0: 60, 2: 400, 5: 25}
        hand = throw(Hand.new("f", game, list(start.items()), 2, Stakes(), flip=60, double=True))
        assert node("return h.fromRecord(data);", record(hand, start, 0)) == plain(hf.dump_hand(hand, 0)), game


@pytest.mark.parametrize("game", CANNOT)
def test_not_a_game_that_cannot(game):
    with pytest.raises(ValueError):
        Hand.new("h", game, [(0, 100), (1, 100), (2, 100), (3, 100)], 0, Stakes(), flip=50, double=True)
    t = make(4, games=[game, "nlhe"])
    assert code(host, t, "flip_start", amount=50, game=game, double=True) == "illegal" and not t.flip


def test_nor_one_with_two_boards_of_its_own():
    game = next(k for k in map(str, _twos()))
    assert not game_of(game).double
    with pytest.raises(ValueError, match="bad double"):
        Hand.new("h", game, [(0, 100), (1, 100)], 0, Stakes(), flip=50, double=True)
    assert not Hand.new("h", game, [(0, 100), (1, 100)], 0, Stakes(), flip=50).double


def _twos():
    from poker import recipes as mix
    return (k for r in mix.every() if game_of(k := mix.key_of(r)).two)


# --- at the table ---

@pytest.mark.parametrize("game", CAN)
def test_every_game_at_a_full_table_whatever_the_hosts_switch(game):
    t = make(6, games=list(READY))
    assert t.double is False
    flip(t, game=game, double=True)
    v = view(t)
    assert v["flip_by"]["double"] is True and v["flip"]["game"] == game
    assert told(t)[-1].endswith(f" each: {name_of(game)}, double board")
    all_in(t)
    assert flips(t) == [game] and last(t)["double"] is True and last(t)["name"] == name_of(game, True) and len(last(t)["players"]) == 6
    assert [e["double"] for e in t.events if e["event"] in ("flip", "deal")] == [True, True]
    assert view(t)["history"][-1]["double"] is True
    balanced(t)
    check_fields(t.events)
    assert replay(t.events)[1] == []


def test_without_the_word_nothing_is_new():
    t = make(3, games=["plo"], double=True)  # a flip has one board, also where every hand has two
    flip(t)
    assert "double" not in view(t)["flip_by"] and "double board" not in told(t)[-1] and "double" not in t.flip
    all_in(t)
    assert "double" not in last(t) and "boards" not in last(t)


def test_without_a_game_it_is_named_alone_and_plo_stands_in():
    t = make(3, games=["nlhe"])
    flip(t, double=True)
    assert told(t)[-1].endswith("each: double board") and view(t)["flip"]["game"] == "nlhe"
    all_in(t)
    assert flips(t) == ["nlhe"] and last(t)["double"]
    t = make(3, games=["tesseract"])  # is flipped as itself, but has no second board
    flip(t, double=True)
    assert view(t)["flip"]["game"] == "plo"
    all_in(t)
    assert flips(t) == ["plo"] and last(t)["double"]


def test_a_random_one_is_drawn_from_those_that_can():
    for _ in range(40):
        t = make(3, games=["tesseract", "sodraw", "nlhe", "plo"])
        flip(t, game=RANDOM, double=True)
        assert told(t)[-1].endswith("a random game, double board")
        t = reload(t, NOW)
        all_in(t)
        assert flips(t)[0] in ("nlhe", "plo") and last(t)["double"] and f"Random game for the flip: {name_of(flips(t)[0], True)}" in told(t)
    t = make(3, games=["tesseract", "sodraw"])
    assert code(host, t, "flip_start", amount=50, game=RANDOM, double=True) == "illegal"
    host(t, "flip_start", amount=50, game=RANDOM)


def test_the_host_takes_off_every_game_that_can():
    t = make(3, games=["tesseract", "nlhe"])
    host(t, "start")
    send(t, person(t, 1), "flip_start", amount=50, game=RANDOM, double=True)
    host(t, "settings", games=["tesseract"])
    while t.hand:
        move(t, "fold")
    due(t)
    assert not t.flip and "No flip: no game on the list can have two boards" in told(t)
    t = make(3, games=["tesseract", "nlhe"])
    flip(t, game=RANDOM, double=True)  # and while everybody is asked
    host(t, "settings", games=["tesseract"])
    for i in range(3):
        send(t, person(t, i), "flip_join", yes=True)
    due(t, NOW + 60)
    assert not t.flip and not flips(t)


def test_a_proposal_says_it_and_needs_its_majority():
    t = make(5, games=["nlhe", "plo"])
    send(t, person(t, 1), "flip_start", amount=50, game="plo", double=True)
    due(t)
    assert told(t)[-1] == "P1 proposes a flip for 50 each: Pot Limit Omaha, double board"
    assert all(view(t, person(t, i))["flip_by"] == {"person": person(t, 1).id, "vote": True, "game": "plo", "double": True} for i in range(5))
    send(t, person(t, 2), "flip_join", yes=True)
    for i in (0, 3, 4):
        send(t, person(t, i), "flip_join", yes=False) if t.flip else None
        due(t)
    assert not t.flip and not flips(t)


def test_again_is_the_same_with_two_boards_and_nothing_else():
    t = make(4, games=["nlhe", "plo"])
    now, want = play(t, 1, (1, 2, 3), NOW, amount=20, game="plo", double=True), {"amount": 20, "game": "plo", "double": True}
    assert again(t, 2) == want and again(reload(t), 2) == want
    assert code(send, t, person(t, 2), "flip_start", now, amount=20, game="plo") == "flip_wait"  # another flip than that
    for n in range(2, FLIPS + 1):
        now = play(t, 2, (1, 2, 3), now, **want)
        assert len(flips(t)) == n and last(t)["double"]
    balanced(t)
    t = make(4, games=["nlhe", "plo"])
    now = play(t, 1, (1, 2, 3), NOW, amount=20, game="plo")
    assert again(t, 2) == {"amount": 20, "game": "plo"} and code(send, t, person(t, 2), "flip_start", now, amount=20, game="plo", double=True) == "flip_wait"


def test_for_a_whole_stack_with_side_pots():
    t = make(4, games=["plo"])
    stacks(t, 1000, 401, 900, 33)
    send(t, person(t, 0), "flip_start", of=person(t, 2).id, amount=900, double=True)
    due(t)
    assert "P0 offers a flip for P2's stack: double board" in told(t)
    all_in(t)
    assert last(t)["double"] and last(t)["pot"] == 900 + 401 + 900 + 33 and {w["run"] for w in last(t)["wins"]} == {1, 2}
    balanced(t)


def test_side_games_streak_and_rake_stand_still():
    t = make(4, games=["plo"], bounty_card=15, hot_streak=20, rake=5, side="off")
    before = {p.id: p.stack for p in t.people.values()}
    flip(t, double=True)
    all_in(t)
    assert last(t)["winner"] is None and last(t)["pays"] == [] and not last(t).get("rake") and not t.streak and not t.raked
    assert sum(p.stack for p in t.people.values()) == sum(before.values())


def test_the_hands_after_it_have_one_board():
    t = make(3, games=["plo"])
    host(t, "start")
    flip(t, double=True)
    fold_out(t)
    all_in(t)
    now = NOW
    while not t.hand:
        now = max(now, t.next_event(now))
        t.tick(now)
    assert last(t)["double"] and not t.hand.double and not t.doubling


# --- saved states ---

def test_an_open_one_survives_a_restart_and_one_from_before_has_one_board():
    t = make(3, games=["plo"])
    flip(t, double=True)
    t = reload(t)
    assert view(t)["flip_by"]["double"] is True
    all_in(t)
    assert last(t)["double"]
    t = make(3, games=["plo"])
    flip(t, game="plo")
    state, hand = json.loads(json.dumps(t.dump()))
    assert "double" not in state["flip"]  # the same as a table of the version before
    t = type(t).load(state, hand, t.clock, NOW)
    all_in(t)
    assert flips(t) == ["plo"] and "double" not in last(t)


def throwing(boards=True):
    """Crayfish: the only flip that takes more than one step."""
    t = make(3, games=["crayfish"])
    flip(t, double=boards)
    for i in range(3):
        send(t, person(t, i), "flip_join", yes=True)
    t.tick(max(NOW, t._flip_due()))
    assert t.hand and t.hand.flip and t.hand.waiting == "throw"
    return t


def test_a_restart_between_the_dice():
    t = throwing()
    t = reload(t)
    assert t.hand.flip and t.hand.double
    while t.hand:
        t.tick(t.next_event(NOW))
    assert last(t)["double"] and last(t)["kind"] == "flip"
    balanced(t)


# --- privacy ---

def test_no_card_of_either_board_before_it_is_dealt():
    """Nobody is told a card while people are asked, for there is no deck yet: it is drawn as the flip is dealt."""
    t = make(4, games=["crayfish", "plo"])
    flip(t, game="plo", double=True)
    assert t.hand is None and "deck" not in json.dumps(t.dump()[0]["flip"])
    for x in t.people.values():
        v = view(t, x)
        assert not v["hand"] and set(v["flip_by"]) <= {"person", "vote", "of", "game", "double", "ok"}


def test_between_the_dice_nobody_reads_more_than_lies_open():
    t = throwing()
    for p in t.people.values():
        v = view(t, p)["hand"]
        public = {c["card"] for b in v["boards"] for c in b} | {c["card"] for x in v["players"] for c in x["cards"]}
        text = json.dumps(view(t, p))
        assert len(public) == 10 + 3 * 4 and not any(f'"{c}"' in text for c in CARDS if c not in public)
        assert not any(d["salt"] in text for d in t.hand.dice[t.hand.thrown:]) and len(t.hand.dice) > t.hand.thrown


def test_the_message_is_checked():
    t = make(3, games=["plo"])
    with pytest.raises((Refused, Exception)):
        send(t, person(t, 0), "flip_start", amount=50, double="maybe")
    assert not t.flip
