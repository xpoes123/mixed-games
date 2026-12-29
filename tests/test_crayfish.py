"""Crayfish: Omaha with all five board cards at once. On the turn and the river a die takes out the board card with its number, a 6 takes none."""
import copy
import json
import random
import subprocess
from itertools import product
from pathlib import Path

import pytest

from poker import bots, engine
from poker.engine import Hand, seal
from poker.games import DICE, GAMES, READY, Stakes
from poker.table import Clock, Table, _show_time
from test_chances import js
from test_gamelog import cards_in
from test_table import NOW, code, host, make, move, person

C = Clock()


def view(t, now=NOW):
    return json.loads(json.dumps(t.view_for(t.host, now)))


def loaded(monkeypatch, *numbers):
    """The next hands get these dice."""
    real = engine._new_dice
    monkeypatch.setattr(engine, "_new_dice", lambda count: [{**d, "n": n} for d, n in zip(real(count), numbers)])


def shove(t):
    """The next player puts in all they can."""
    legal = t.hand.legal()["raise"]
    move(t, legal["kind"], amount=legal["max"]) if legal else move(t, "call")


def deal(n=3, stack=400, **more):
    return Hand.new("h", "crayfish", [(i, stack) for i in range(n)], 0, Stakes(), **more)


def check_to(hand, street):
    while hand.view(None)["street"] != street:
        hand.act(hand.to_act, "check" if hand.legal()["check"] else "call")


def all_in(hand):
    while not hand.done and not hand.waiting:
        legal = hand.legal()
        hand.act(hand.to_act, *((legal["raise"]["kind"], legal["raise"]["max"]) if legal["raise"] else ("call",)))


@pytest.mark.parametrize("dice, out", [((3, 5), [2, 4]), ((3, 3), [2]), ((6, 1), [0]), ((6, 6), []), ((5, 6), [4])])
@pytest.mark.parametrize("double", [False, True])
def test_the_course_of_a_hand(monkeypatch, dice, out, double):
    loaded(monkeypatch, *dice)
    hand = deal(double=double)
    assert hand.view(None)["board"] == [] and hand.view(None)["dice"]["thrown"] == []
    check_to(hand, "flop")
    boards = hand.view(None).get("boards", [hand.view(None)["board"]])
    assert [len(b) for b in boards] == [5] * (1 + double)
    check_to(hand, "turn")
    v = hand.view(None)
    assert [d["n"] for d in v["dice"]["thrown"]] == [dice[0]] and v["dice"]["out"] == sorted({dice[0] - 1} - {5})
    while not hand.done:
        hand.act(hand.to_act, "check")
    v = hand.view(None)
    assert v.get("boards", [v["board"]]) == boards, "the cards that are out are still known"
    assert v["dice"]["out"] == out and [e for e in v["log"] if e["type"] == "die"] == [{"type": "die", "n": n} for n in dice]
    # Who wins is decided by the cards that are left, two of your own and three of those.
    from pokerkit import OmahaHoldemHand
    for run, board in enumerate(boards, 1):
        live = "".join(c["card"] for i, c in enumerate(board) if i not in out)
        made = {p["seat"]: OmahaHoldemHand.from_game("".join(c["card"] for c in p["cards"]), live) for p in v["players"] if p["shown"]}
        wins = [w for w in v["wins"] if not double or w["run"] == run]
        assert {w["seat"] for w in wins} >= {s for s, h in made.items() if h == max(made.values())}
        assert all(made[w["seat"]] == max(made.values()) for w in wins)
    assert sum(hand.stacks().values()) == 1200


def test_nothing_of_a_die_is_known_before_it_is_thrown():
    """Sealed with the deck; the salt and the number come together, one die at a time. The server's own dump is the only other place."""
    hand = deal()
    truth = hand.dump()["dice"]
    all_in(hand)
    for thrown in range(3):
        for seat in (None, 0, 1, 2):
            v = hand.view(seat)
            text = json.dumps(v)
            assert v["dice"]["thrown"] == [{"n": d["n"], "i": 52 + i, "salt": d["salt"]} for i, d in enumerate(truth[:thrown])]
            assert not any(d["salt"] in text for d in truth[thrown:]) and set(v["dice"]) == {"seals", "thrown", "out"}
            assert v["dice"]["seals"] == [seal(d["salt"], 52 + i, f"d{d['n']}") for i, d in enumerate(truth)]
        assert (hand.waiting == "throw") == (thrown < 2) and hand.done == (thrown == 2)
        if thrown < 2:
            with pytest.raises(ValueError):
                hand.rest_of_dice()
            hand.deal_next()


def test_the_dice_are_fair_and_do_not_depend_on_the_cards(monkeypatch):
    calls = []
    monkeypatch.setattr(engine.secrets, "randbelow", lambda n: calls.append(n) or 0)
    assert [d["n"] for d in engine._new_dice(2)] == [1, 1] and calls == [6, 6]
    monkeypatch.undo()
    many = [d["n"] for _ in range(1500) for d in engine._new_dice(2)]
    assert set(many) == set(range(1, 7)) and all(400 < many.count(n) < 600 for n in range(1, 7))
    assert len({d["salt"] for _ in range(100) for d in engine._new_dice(2)}) == 200


@pytest.mark.parametrize("over", [{}, {"double": True}, {"flip": 100}, {"bomb": 50}])
def test_all_in_the_table_throws_each_die_at_its_time(over):
    """However the dice fall, the times are the same, so neither the clock nor an early answer tells anything."""
    times = set()
    for _ in range(12):
        t = make(3, games=["crayfish"])
        t.hand = None
        host(t, "start")
        h = t.hand = Hand.new(t.hand_id, "crayfish", [(s, 1000) for s in t.dealt], t.button, Stakes(), **over)
        t.told = 0
        all_in(h) if "flip" not in over else None
        t._advance(NOW, moved=True)
        now, at = NOW, []
        while t.hand:
            assert t.hand.waiting == "throw" and t.next_event(now) == t.deadline and "legal" not in view(t)
            before = json.dumps(t.public_view(now))
            t.tick(t.deadline - .01)
            assert json.dumps(t.public_view(now)) == before
            at.append(round(t.deadline - now, 3))
            now = t.deadline
            t.tick(now)
        assert len(at) == 2 and all(x > C.throw for x in at)
        times.add(tuple(at))
    assert len(times) == 1


def test_a_restart_between_the_dice():
    t = make(3, games=["crayfish"])
    host(t, "start")
    while t.hand.waiting != "throw":
        shove(t)
    t.tick(t.deadline)
    first, truth = view(t)["hand"]["dice"], t.hand.dump()["dice"]
    assert len(first["thrown"]) == 1
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW)
    t.restored(NOW, t.seq)
    assert view(t)["hand"]["dice"] == first and t.hand.waiting == "throw"
    while t.hand:
        t.tick(t.next_event(NOW))
    last = t.history[-1]
    assert [d["n"] for d in last["dice"]["thrown"]] == [d["n"] for d in truth] and sum(p.stack for p in t.people.values()) == 3000


def test_somebody_leaves_before_the_dice():
    t = make(3, games=["crayfish"])
    host(t, "start")
    while t.hand.waiting != "throw":
        shove(t)
    deadline = t.deadline
    t.command(person(t, 1).id, {"type": "leave"}, NOW)
    assert t.deadline == deadline, "the throw comes when it would have come"
    now = NOW
    while t.hand:
        now = t.next_event(now)
        t.tick(now)
    assert len(t.history[-1]["dice"]["thrown"]) == 2


@pytest.mark.parametrize("street, thrown", [("preflop", 0), ("flop", 0), ("turn", 1), ("river", 2)])
def test_the_rabbit_hunt_throws_the_dice_that_did_not_come(street, thrown):
    t = make(3, games=["crayfish"])
    host(t, "start")
    while t.hand.view(None)["street"] != street:
        move(t, "check" if t.hand.legal()["check"] else "call")
    truth = t.hand.dump()["dice"]
    while t.hand:
        move(t, "fold")
    assert not any(d["salt"] in json.dumps([view(t), t.dump()]) for d in truth[thrown:]), "thrown by nobody, so gone"
    ask = {"type": "rabbit", "hand": t.hand_id}
    if thrown == 2:
        return code(t.command, person(t, 1).id, ask, NOW) == "illegal"
    before = t.next_at
    t.command(person(t, 1).id, ask, NOW)
    v = view(t)
    assert [d["n"] for d in v["rabbit"]["dice"]] == [d["n"] for d in truth[thrown:]] and len(v["rabbit"]["cards"]) == (0 if thrown or street == "flop" else 5)
    assert all(seal(d["salt"], d["i"], f"d{d['n']}") == v["hand"]["dice"]["seals"][d["i"] - 52] for d in v["rabbit"]["dice"])
    assert t.next_at >= before and v["hand"]["dice"]["thrown"] == [{"n": d["n"], "i": 52 + i, "salt": d["salt"]} for i, d in enumerate(truth[:thrown])]


def test_it_is_not_run_twice_and_a_table_that_asks_for_it_goes_on():
    t = make(3, games=["crayfish"], run_twice="ask")
    host(t, "start")
    while not t.hand.waiting:
        shove(t)
    assert t.hand.waiting == "throw" and view(t)["run_twice"] is None


def test_an_older_version_keeps_the_table():
    """It knows no dice, and one before it no auctions either: each finds the games it can deal, and this version all of them again."""
    t = make(3, games=["crayfish", "auction", "plo"], choice="off")
    state, _ = t.dump()
    assert state["games"] == ["plo"] and state["dice"] == [["crayfish", "auction", "plo"], 0] and state["auctions"][0] == ["auction", "plo"]
    again = Table.load(json.loads(json.dumps(state)), None, Clock(), NOW)
    assert again.games == ["crayfish", "auction", "plo"] and again.game_index == 0
    alone = make(2, games=["crayfish"])
    host(alone, "settings", games=["crayfish", "nlhe"])
    state, _ = alone.dump()
    assert state["games"] == ["nlhe"]
    again = Table.load(json.loads(json.dumps(state)), None, Clock(), NOW)
    assert again.games == alone.games and again.new_settings == alone.new_settings


def test_bots_do_not_count_cards_that_are_out(monkeypatch):
    seen = []
    real = bots.odds.Board.__init__
    def board(self, *a):
        real(self, *a)
        seen.append(self.cards)
    monkeypatch.setattr(bots.odds.Board, "__init__", board)
    loaded(monkeypatch, 2, 4)
    t = make(3, games=["crayfish"])
    host(t, "start")
    for street, count in (("flop", {3, 4, 5}), ("turn", {3, 4}), ("river", {3})):
        while t.hand.view(None)["street"] != street:
            move(t, "check" if t.hand.legal()["check"] else "call")
        seen.clear()
        bots.decide(t.view_for(t._actor().id, NOW), random.Random(1))
        out = [bots.odds.card(c["card"]) for i, c in enumerate(view(t)["hand"]["board"]) if i in view(t)["hand"]["dice"]["out"]]
        assert {len(b) for b in seen} == count and not any(set(out) & set(b) for b in seen)


def test_the_page_counts_all_36_throws_as_the_engine_pays_them():
    """static/chances.js, before each die, against the same hand played out with every pair of dice."""
    rng, spots, want = random.Random(5), [], []
    for n in range(6):
        hand = Hand.new("h", "crayfish", [(i, 40000) for i in range(2 + n % 2)], 0, Stakes(small_blind=500, big_blind=1000))
        all_in(hand)
        for _ in range(n % 3 == 2):
            hand.deal_next()
        base, v, left = hand.dump(), hand.view(None), 2 - hand.thrown
        won = dict.fromkeys(hand.seats, 0)
        for numbers in product(range(1, 7), repeat=left):
            d = copy.deepcopy(base)
            for die, k in zip(d["dice"][hand.thrown:], numbers):
                die["n"] = k
            end = Hand.load(d)
            while end.waiting:
                end.deal_next()
            for w in end.wins:
                won[w["seat"]] += w["amount"] / sum(x["amount"] for x in end.wins) / 6 ** left
        spots.append([None, [[c["card"] for c in p["cards"]] for p in v["players"]], [c["card"] for c in v["board"]], v["log"], {"left": left, "out": v["dice"]["out"]}])
        want.append(list(won.values()))
    for got, w in zip(js([[["omaha"], *s[1:]] for s in spots]), want, strict=True):
        assert got == pytest.approx(w, abs=.0005)


def test_no_card_or_die_in_the_game_log():
    t = make(3, games=["crayfish"])
    host(t, "start")
    truth = t.hand.dump()["dice"]
    while t.hand:
        if t.hand.waiting:
            t.tick(t.deadline)
            continue
        shove(t)
    text = json.dumps([t.events, t.log])
    assert not cards_in(text) and not any(d["salt"] in text for d in truth)


def test_the_time_to_show_a_throw_is_counted():
    log = [{"type": "street", "name": "preflop"}, {"type": "street", "name": "flop"}]
    h = {"game": "crayfish", "log": log, "wins": [], "players": []}
    none = _show_time(h, 2)
    assert _show_time({**h, "log": [*log, {"type": "street", "name": "turn"}, {"type": "die", "n": 4}]}, 2) == pytest.approx(none + 2)


def test_what_the_game_is():
    assert "crayfish" in READY and DICE == {"crayfish": 2} and GAMES["crayfish"]["limit"] == GAMES["plo"]["limit"]


def test_a_rabbit_hunt_is_offered_while_a_die_or_a_card_is_left():
    hands = [{"board": ["2c"] * cards, "dice": dice and {"seals": ["a", "b"], "thrown": [1] * dice.count("x")}} for cards, dice in ((5, "xx"), (5, "x-"), (5, "--"), (5, None), (3, None))]
    out = subprocess.run(["node", "--input-type=module", "-e", f"const any = new Proxy(function () {{}}, {{ get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : any), apply: () => any, construct: () => any }}); for (const k of ['document', 'window', 'addEventListener', 'matchMedia', 'localStorage']) Object.defineProperty(globalThis, k, {{ value: any }}); const {{ huntable }} = await import({json.dumps(str(Path(bots.__file__).parent / 'static/die.js'))}); console.log(JSON.stringify({json.dumps(hands)}.map((h) => huntable(h, 5))))"], capture_output=True, text=True)
    assert json.loads(out.stdout) == [False, True, True, False, True], out.stderr[-500:]
