"""Straddles: twice the big blind from the player left of it, said ahead. Seats of `rig` are 1 to n, button on n, blinds 5 and 10."""
import json
import random
import sys
from pathlib import Path

import pytest

from poker import handfile as hf
from poker.engine import Hand
from poker.games import SINGLES, Stakes, can_straddle
from poker.table import Clock, Table
from test_bomb import step
from test_engine import check_down, play, rig
from test_handfile import node, plain, record
from test_table import NOW, code, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import replay  # noqa: E402

HOLES = ["AsAh", "KsKh", "QsQh", "7h3d", "8h8d"]


def straddled(n=4, stacks=None, game="nlhe", holes=HOLES):
    d = rig(holes[:n], stacks=stacks, game=game).dump()
    return Hand.load(d | {"straddle": True})


def posts(hand):
    return [(e["type"], e["seat"], e["amount"]) for e in hand.view(None)["log"] if e["type"] in ("blind", "straddle")]


# --- the hand ---

def test_the_straddler_acts_last_and_has_the_option():
    h = straddled(5)
    assert posts(h) == [("blind", 1, 5), ("blind", 2, 10), ("straddle", 3, 20)]
    assert h.to_act == 4 and h.legal()["call"] == 20 and h.legal()["raise"]["min"] == 40
    play(h, "4 call", "5 call", "1 call", "2 call")
    assert h.to_act == 3 and h.legal()["check"] and h.legal()["raise"]["min"] == 40
    play(h, "3 check")
    assert h.view(None)["street"] == "flop" and h.view(None)["pot"] == 100 and h.to_act == 1
    assert h.legal()["raise"] | {"max": 0} == {"kind": "bet", "min": 10, "max": 0, "pot": 100}  # after the flop the big blind again
    check_down(h)
    assert sum(h.stacks().values()) == 5000 and h.stacks()[1] == 1080


def test_three_players_and_the_button_straddles():
    h = straddled(3)
    assert posts(h)[2] == ("straddle", 3, 20) and h.to_act == 1 and h.legal()["call"] == 15
    play(h, "1 call", "2 call")
    assert h.to_act == 3 and h.legal()["check"]
    play(h, "3 raise 60", "1 fold", "2 call")
    assert h.to_act == 2 and h.view(None)["pot"] == 140


def test_everybody_folds_to_the_straddle():
    h = play(straddled(4), "4 fold", "1 fold", "2 fold")
    assert h.done and h.stacks() == {1: 995, 2: 990, 3: 1015, 4: 1000}


def test_raises_over_it():
    h = play(straddled(4), "4 raise 50")
    assert h.legal()["raise"]["min"] == 80  # another 30
    play(h, "1 fold", "2 raise 80")
    assert h.to_act == 3 and h.legal()["call"] == 60 and h.legal()["raise"]["min"] == 110


def test_the_pot_limit():
    h = straddled(4, game="plo", holes=["AsAhKcKd", "KsKhQcQd", "QsQhTcTd", "7h3d6h6d"])
    # 35 in the middle, call 20: the pot is 55, so 20 + 55
    assert h.legal()["raise"] == {"kind": "raise", "min": 40, "max": 75, "pot": 75}
    play(h, "4 raise 75")
    assert h.legal()["raise"]["pot"] == 75 + (110 + 70)  # the small blind has 5 in
    play(h, "1 fold", "2 fold", "3 call")
    assert h.view(None)["pot"] == 165 and h.legal()["raise"] | {"max": 0} == {"kind": "bet", "min": 10, "max": 0, "pot": 165}


def test_short_blinds_do_not_make_it_cheaper():
    h = straddled(4, stacks=[3, 4, 1000, 1000])
    assert posts(h) == [("blind", 1, 3), ("blind", 2, 4), ("straddle", 3, 20)] and h.legal()["call"] == 20
    check_down(play(h, "4 call"))
    assert sum(h.stacks().values()) == 2007 and h.stacks()[1] == 12


@pytest.mark.parametrize("n, game, stack, more", [(2, "nlhe", 1000, {}), (3, "nlhe", 20, {}), (3, "nlhe", 1000, {"bomb": 10}), (3, "nlhe", 1000, {"flip": 10})])
def test_not_everywhere(n, game, stack, more):
    with pytest.raises(ValueError, match="bad straddle"):
        Hand.new("h", game, [(i, stack) for i in range(n)], n - 1, Stakes(), straddle=True, **more)
    assert not can_straddle("lhe") and not can_straddle("stud") and can_straddle("drawmaha")


def test_it_survives_a_restart_in_the_middle():
    h = play(straddled(4), "4 raise 50")
    again = Hand.load(json.loads(json.dumps(h.dump())))
    assert again.view(3) == h.view(3)
    old = {k: v for k, v in rig(HOLES[:3]).dump().items() if k != "straddle"}  # as stored before there were any
    assert not Hand.load(old).straddle


def test_the_file_of_it():
    h = check_down(play(straddled(4), "4 call", "1 fold", "2 call"))
    obj = hf.dump_hand(h, 3)
    assert obj["v"] == 9 and [a["type"] for a in obj["actions"][:4]] == ["blind", "blind", "straddle", "street"]
    assert hf.loads(hf.dumps(obj)) == ([obj], []) and hf.dump_hand(h, 3, cents=True)["cents"] is True
    assert "blinds_or_straddles = [5, 10, 20, 0]" in hf.to_phh(hf.dump_hand(h, 3))


@pytest.mark.filterwarnings("ignore::UserWarning")
@pytest.mark.parametrize("game", SINGLES)
def test_random_hands_of_every_game_with_one(game):
    """The chips add up, and both writers give the file the highest version that a word in it needs."""
    records, want = [], []
    for seed in range(30):
        rng = random.Random(f"{game}{seed}")
        start = {s: rng.choice([30, 150, 1000]) + rng.randint(0, 9) for s in range(rng.randint(3, 6))}
        start[3 % len(start)] += 50  # left of the big blind: enough for one
        h = Hand.new("h", game, list(start.items()), 0, Stakes(), straddle=True)
        while not h.done:
            step(h, rng, .1)
        assert sum(h.stacks().values()) == sum(start.values())
        me = rng.choice(list(start))
        obj = hf.dump_hand(h, me)
        assert obj["v"] == (24 if h.places > 1 else {"sohe": 10, "sobacc": 20, "sojack": 20, "sodraw": 20, "sodrawbacc": 20, "tictacbacc": 12, "drawmaha49": 13, "tesseract": 14, "pass49": 21, "auction": 18, "auctionplo": 18, "auctionbacc": 18, "crayfish": 19, "irish": 25}.get(game, 9)) and hf.loads(hf.dumps(obj)) == ([obj], [])
        assert hf.compile_hand(obj).steps[-1]["stacks"] == h.stacks()
        records.append(record(h, start, me))
        want.append(obj)
    got = node("return data.map((r) => h.fromRecord(r));", records)
    assert [{k: v for k, v in g.items() if k != "actions"} for g in got] == [{k: v for k, v in w.items() if k != "actions"} for w in plain(want)]


# --- the table ---

def table(n=4, on=(0, 1, 2, 3, 4, 5), **over):
    t = make(n, Clock(between_hands=6), **{"straddle": True, **over})
    for i in on:
        if i < n:
            t.command(person(t, i).id, {"type": "straddle", "on": True}, NOW)
    return t


def straddler(t):
    return next((e["seat"] for e in t.hand.log if e["type"] == "straddle"), None)


def fold_out(t, now):
    while t.hand:
        move(t, "fold", now)


def test_it_goes_around_and_never_waits():
    t, now, got = table(), NOW, []
    host(t, "start")
    for _ in range(4):
        got.append((straddler(t) - t.button) % 4)
        fold_out(t, now)
        now = t.next_at
        t.tick(now)
    assert got == [3, 3, 3, 3]


def test_only_who_said_so():
    t, now, seats = table(on=[1]), NOW, set()
    host(t, "start")
    for _ in range(8):
        seats.add(straddler(t))
        fold_out(t, now)
        now = t.next_at
        t.tick(now)
    assert seats == {None, person(t, 1).seat}


def test_only_you_know_what_you_said():
    t = table(on=[1])
    assert t.view_for(person(t, 1).id, NOW)["you"]["straddle"] is True
    bare = t.view_for(t.host, NOW)
    assert bare["you"]["straddle"] is False and all("straddle" not in p for p in bare["people"])
    t.command(person(t, 1).id, {"type": "straddle", "on": False}, NOW)
    assert t.view_for(t.host, NOW) == bare and not any("straddle" in e["event"] for e in t.events)


def test_the_host_decides_if_there_are_any():
    t = make(3)
    p = person(t, 1).id
    assert t.view_for(p, NOW)["table"]["straddle"] is False
    assert code(t.command, p, {"type": "straddle", "on": True}, NOW) == "illegal"
    assert code(t.command, p, {"type": "settings", "straddle": True}, NOW) == "forbidden"
    host(t, "settings", straddle=True)
    for q in t.people.values():
        t.command(q.id, {"type": "straddle", "on": True}, NOW)
    host(t, "start")
    host(t, "settings", straddle=False)  # from the next hand
    assert straddler(t) is not None
    t.command(p, {"type": "straddle", "on": False}, NOW)
    fold_out(t, NOW)
    t.tick(t.next_at)
    assert straddler(t) is None


@pytest.mark.parametrize("n, stack, away", [(2, 1000, False), (4, 20, False), (4, 1000, True)])
def test_when_it_cannot_be(n, stack, away):
    t = table(n)
    for p in t.people.values():
        host(t, "set_stack", person=p.id, stack=stack)
        if away and p.id != t.host:
            t.set_online(p.id, False, NOW)
    host(t, "start")
    assert t.hand and (straddler(t) is None or away and t.dealt[straddler(t)] == t.host)  # the host is the only one here


def test_not_in_a_bomb_pot():
    t = table(4, games=["nlhe", "plo"], choice="hand", bomb=5)
    host(t, "start")
    t.command(t.choosing["person"], {"type": "choose_game", "game": "plo", "bomb": True}, NOW)
    t.tick(max(NOW, t.next_at or NOW))
    assert t.hand.bomb == 50 and straddler(t) is None


def test_the_log_adds_up_and_old_tables_load():
    t, now = table(cents=True, stakes={"small_blind": 25, "big_blind": 50}), NOW
    host(t, "start")
    for _ in range(3):
        move(t, "call", now)
        while t.hand:
            move(t, "check" if t.hand.legal()["check"] else "fold", now)
        now = t.next_at
        t.tick(now)
    lines, wrong = replay(t.events)
    assert not wrong and sum(x["net"] for x in lines) == 0
    assert [e["amount"] for e in t.events if e["event"] == "act" and e["action"] == "straddle"] == [100] * 4
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, Clock(), now).view_for(t.host, now)["you"]["straddle"] is True
    del state["straddle"]
    for p in state["people"] if isinstance(state["people"], list) else state["people"].values():
        del p["straddle"]
    old = Table.load(state, None, Clock(), now)
    assert not old.straddle and not any(p.straddle for p in old.people.values())
