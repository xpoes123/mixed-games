"""Bomb pots. Winners and chips are worked out again without the engine."""
import json
import random
from collections import Counter

import pytest

from poker import handfile as hf
from poker import table as mod
from poker.engine import CARDS, Hand
from poker.games import AUCTIONS, DICE, SINGLES, Stakes
from conftest import enough
from test_choice import choose
from test_engine import OFF, choose_cards, drawable
from test_engine_playouts import choose as pick, paid_from_log
from test_flip_roll import due, flip, reload, send, view
from test_gamelog import check_fields, replay
from test_handfile import JS, fits, needs_node, node, record
from test_ledger import balanced
from test_run_twice import high, layers, share
from test_split_games import APART, DRAWS, GAMES as SPLIT, live_boards, settle as settle_split
from test_table import NOW, code, fewer_seats, fold_out, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
SCHEMA = json.loads((hf.Path(__file__).parent.parent / "docs/hand.schema.json").read_text())


def settle(game, ring, paid, folded, hole, runs):
    game = "drawmabacc" if game == "auctionbacc" else game  # the same showdown
    if game in SPLIT:
        return settle_split(game, ring, paid, folded, hole, runs)
    out = {}
    for n, (amount, able) in enumerate(layers(ring, paid, folded)):
        for run, part in zip(runs, [amount] if len(runs) == 1 else [(amount + 1) // 2, amount // 2]):
            hands = {s: high(game, hole[s], runs[run]) if len(able) > 1 else 0 for s in able}
            for s, x in share(part, [s for s in able if hands[s] == max(hands.values())]).items():
                out[run, n, s] = out.get((run, n, s), 0) + x
    return {k: x for k, x in out.items() if x}


def step(hand, rng, fold=.2, push=1):
    legal, seat = hand.legal(), hand.to_act
    if hand.waiting == "runs":
        hand.choose_runs(rng.choice([1, 2]))
    elif choose_cards(hand, rng):
        pass
    elif hand.waiting:
        hand.deal_next()
    elif legal["draw"]:
        hand.act(seat, "draw", cards=rng.sample(drawable(legal), rng.randint(0, 5)))
    else:
        action, amount = pick(legal, rng, fold, push)
        hand.act(seat, action, amount)


@pytest.mark.parametrize("game", [g for g in SINGLES if g not in AUCTIONS])  # with bids in the pot: tests/test_auction.py
def test_random_bomb_pots(game):
    tally, to_js = Counter(), []
    for seed in range(300 if game == "crayfish" else 120):
        rng = random.Random(f"{game}{seed}")
        seats = rng.sample(range(10), rng.randint(2, 6))
        sizes = rng.choice([[1000], [3, 20, 60], [40, 100, 350], [2, 30], [50, 51]])
        start = {s: rng.choice(sizes) + rng.randint(0, 1) for s in seats}
        button, bomb = rng.choice(seats), 50
        d = Hand.new("h", game, list(start.items()), button, Stakes(), ask_runs=rng.random() < .7, bomb=bomb).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand = Hand.load(d)
        ring = sorted(seats, key=lambda s: (s <= button, s))
        log, behind = hand.view(None)["log"], [s for s in ring if start[s] > bomb]
        assert log[:len(ring) + 1] == [{"type": "ante", "seat": s, "amount": min(bomb, start[s])} for s in ring] + [{"type": "street", "name": "preflop"}]
        assert log[len(ring) + 1]["type"] == ("street" if game in (*DRAWS, "pineapple", "irish", *APART, "pass49") or len(behind) > 1 else "show"), "no betting before the flop"
        if game in APART:  # the first thing anybody decides
            assert hand.view(None)["street"] == "split" and hand.to_act is None and hand.to_pass == ring
        elif game == "pass49":
            assert hand.view(None)["street"] == "first pass" and hand.to_act is None and sorted(hand.to_pass) == sorted(seats)
        elif len(behind) > 1:
            view = hand.view(None)
            assert (view["street"], len(view["board"]), hand.to_act) == (("corners", 4) if game.startswith("tictac") or game == "tesseract" else ("flop", 5 if game == "crayfish" else 3)) + (behind[0],) and view["pot"] == sum(min(bomb, x) for x in start.values())
            assert hand.legal()["check"] and hand.legal()["raise"]["min"] == min(10, start[behind[0]] - bomb)
        tally["all in from the ante"] += len(behind) < 2
        while not hand.done:
            view = hand.view(None)
            assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
            for p in view["players"]:  # no cards leaked: down until the player is all in with everybody else, or never
                assert p["shown"] or all(c.get("down") for c in p["cards"])
            step(hand, rng)
            if rng.random() < .2:
                twin = Hand.load(json.loads(json.dumps(hand.dump())))
                assert twin.dump() == hand.dump() and twin.view(None) == hand.view(None)
        view = hand.view(None)
        folded = {p["seat"] for p in view["players"] if p["folded"]}
        live = [s for s in ring if s not in folded]
        paid = paid_from_log(view["log"], ring)
        paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
        hole = {s: [c["card"] for c in next(p for p in hand.view(s)["players"] if p["seat"] == s)["cards"]] for s in ring}
        runs = live_boards(view)
        got = settle(game, ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and view["bomb"] == bomb
        assert hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        tally.update({"side pots": len({k[1] for k in got}) > 1, "twice": "boards" in view, "fold": len(live) == 1,
                      "short": min(start.values()) < bomb, "everybody": max(start.values()) <= bomb, "draw": any(p["drew"] for p in view["players"])})

        me = rng.choice([None, *seats])
        obj = hf.dump_hand(hand, me)
        assert (obj["v"], obj["bomb"]) == (24 if hand.places > 1 else 19 if game == "crayfish" else 21 if game == "pass49" else 14 if game == "tesseract" else 13 if game == "drawmaha49" else 12 if game == "tictacbacc" else 10 if game == "sohe" else 20 if game in APART else 7 if game == "pineapple" else 25 if game == "irish" else 6 if game == "tictac" else 5 if len(SPLIT.get(game, "")) == 2 else 4, bomb) and fits(obj, SCHEMA, SCHEMA) and hf.loads(hf.dumps(obj)) == ([obj], [])
        assert hf.compile_hand(obj).steps[-1]["stacks"] == hand.stacks()
        to_js.append((record(hand, start, me) | {"bomb": bomb}, obj))
    enough(all(tally[k] for k in ("all in from the ante", "side pots", *(["twice"] * (game not in DICE)), "fold", "short", "everybody")), tally)
    assert bool(tally["draw"]) == (game in (*DRAWS, "sodraw", "sodrawbacc")), tally
    if "bomb" in JS and f'rules("{game}"' in JS:  # switches itself on when handfile.js knows them
        assert node("return data.map((r) => run(() => h.fromRecord(r)));", [r for r, _ in to_js]) == [o for _, o in to_js]


def test_what_is_no_bomb():
    seats = [(1, 100), (2, 100)]
    for game, more in (("nlhe", {"bomb": 0}), ("nlhe", {"bomb": -5}), ("nlhe", {"bomb": 5.0}), ("nlhe", {"bomb": True}), ("nlhe", {"bomb": 5, "flip": 5})):
        with pytest.raises(ValueError, match="bad bomb"):
            Hand.new("h", game, seats, 1, Stakes(), **more)
    hand = Hand.new("h", "nlhe", seats, 1, Stakes())
    d = hand.dump()
    assert hand.view(None)["bomb"] is None and d.pop("bomb") is None and Hand.load(d).view(1) == hand.view(1)


def test_broken_files():
    d = Hand.new("h", "nlhe", [(1, 500), (2, 500), (3, 500)], 1, Stakes(), bomb=50).dump()
    hand = Hand.load(d)
    hand.act(2, "bet", 40)
    hand.act(3, "fold")
    hand.act(1, "fold")
    good = hf.dump_hand(hand)
    hf.compile_hand(good)

    def why(change):
        o = json.loads(json.dumps(good))
        change(o)
        [_, errors] = hf.loads(json.dumps(o))
        return errors[0]["message"] if errors else None

    assert why(lambda o: o.update(v=3)) == "hand: unknown field"
    assert why(lambda o: o.update(bomb=0)) == "bomb: must be a whole number from 1 to 1000000000000"
    assert why(lambda o: o["stakes"].update(ante=5)).startswith("bomb: only in a game with blinds")
    assert why(lambda o: o.update(bomb=60)) == "the next post is ante 60 from seat 2"
    assert why(lambda o: o["actions"].insert(3, {"type": "blind", "seat": 2, "amount": 5})) == "a bomb pot has no blinds"
    assert why(lambda o: o["actions"].insert(7, {"type": "check", "seat": 2})) == "a bomb pot has no betting on the first street"
    assert why(lambda o: o.pop("bomb"))
    with pytest.raises(hf.HandError):
        hf.to_phh(good)


# ---- at the table

def table(n=3, **over):
    return make(n, **{"games": ["nlhe", "plo"], "choice": "hand", "bomb": 5, **over})


def bomb(t, game="plo", now=NOW, yes=True):
    send(t, t.people[t.choosing["person"]], "choose_game", now, game=game, bomb=yes)
    due(t, now)


def test_the_chooser_picks_bomb_or_no_bomb():
    t = table()
    host(t, "start")
    p = t.people[t.choosing["person"]]
    for q in t.people.values():
        assert view(t, q)["choosing"] == {"seat": 0, "deadline": mod._ms(NOW + 30), "games": ["nlhe", "plo"], "bomb": 50, "double": False, "house": None, "ofc": None, "yours": q is p, **({"pressed": None} if q is p else {})}
    bomb(t)
    assert "bomb pot" in t.log[-1]["text"] and t.hand.bomb == view(t)["hand"]["bomb"] == 50 and t.button == p.seat
    assert t._actor().seat == 1 and view(t)["hand"]["street"] == "flop" and view(t)["hand"]["pot"] == 150
    fold_out(t)
    assert view(t)["history"][-1]["bomb"] == 50
    bomb(t, now=NOW + 6, yes=False)
    assert t.hand.bomb is None and view(t)["hand"]["bomb"] is None
    assert [(e["game"], e["bomb"]) for e in t.events if e["event"] == "choice"] == [("plo", True), ("plo", False)]
    assert [e["bomb"] for e in t.events if e["event"] == "deal"] == [50, None]
    check_fields(t.events)
    balanced(t)


def test_nobody_chose_means_no_bomb():
    t = table()
    host(t, "start")
    bomb(t)
    fold_out(t)
    at = t.choosing["deadline"]
    due(t, at)
    assert t.hand.game == "plo" and t.hand.bomb is None
    fold_out(t, at)
    t.set_online(t.choosing["person"], False, at)
    due(t, at + 6)
    assert t.hand.bomb is None and [e["by"] for e in t.events if e["event"] == "choice"] == ["player", "clock", "away"]


def test_refused_when_off_and_who_is_asked():
    for size in (0, 1, 2.5, 50):
        t = table(bomb=size)
        assert view(t)["table"]["bomb"] == size
    for bad in (-1, 201, "5", True):
        assert code(table, bomb=bad) == code(host, t, "settings", bomb=bad) == "invalid"
    t = table(bomb=0)
    host(t, "start")
    assert view(t)["choosing"]["bomb"] is None and code(bomb, t) == "illegal" and t.choosing
    choose(t, "plo")
    due(t)
    assert t.hand.bomb is None
    t = table(bomb=0, games=["plo"])
    host(t, "start")
    assert t.hand and not t.choosing  # nothing to ask
    t = table(games=["plo"])
    host(t, "start")
    assert view(t)["choosing"]["games"] == ["plo"]
    bomb(t)
    assert t.hand.bomb == 50
    t = table(choice="off")
    host(t, "start")
    assert t.hand.bomb is None


def test_games_without_enough_cards_are_not_offered(monkeypatch):
    t = table(4, games=["nlhe", "plo", "plo6"])
    fewer_seats(monkeypatch, plo6=3)
    host(t, "start")
    assert view(t)["choosing"]["games"] == ["nlhe", "plo"] and code(bomb, t, "plo6") == "illegal"
    send(t, person(t, 2), "sit_out")
    assert view(t)["choosing"]["games"] == ["nlhe", "plo", "plo6"]


def test_bombs_stay_for_the_whole_orbit():
    t, now, bombs = table(choice="orbit"), NOW, []
    host(t, "start")
    for _ in range(7):
        due(t, now)
        if t.choosing:
            if len(bombs) == 3:  # the second one lets the clock run out: the game goes on, the bombs do not
                now = t.choosing["deadline"]
                due(t, now)
            else:
                bomb(t, now=now)
        assert t.hand.game == "plo"
        bombs.append(bool(t.hand.bomb))
        fold_out(t, now)
        t = reload(t, now)
        now += 6
    assert bombs == [True, True, True, False, False, False, True]


def test_restart_flip_and_settings_between_choice_and_deal():
    t = table()
    host(t, "start")
    bomb(t)
    fold_out(t)
    send(t, t.people[t.choosing["person"]], "choose_game", NOW + 1, game="nlhe", bomb=True)
    t = reload(t, NOW + 2)
    flip(t, [0, 1, 2], now=NOW + 6)
    assert t.history[-1]["kind"] == "flip" and t.history[-1]["bomb"] is None
    host(t, "settings", NOW + 6, stakes={"small_blind": 10, "big_blind": 20}, bomb=2)
    now = t.next_at
    due(t, now)
    assert t.hand.bomb == 40 and t.hand.game == "nlhe"
    before = view(t, t._actor(), now)
    t = reload(t, now)
    assert view(t, t._actor(), now)["hand"] == before["hand"]
    fold_out(t, NOW + 12)
    send(t, t.people[t.choosing["person"]], "choose_game", NOW + 13, game="nlhe", bomb=True)
    host(t, "settings", NOW + 13, bomb=0)
    due(t, NOW + 18)
    assert t.hand and t.hand.bomb is None
    state, hand = json.loads(json.dumps(t.dump()))
    del state["bomb"], state["bombing"]
    assert view(mod.Table.load(state, hand, t.clock, NOW))["table"]["bomb"] == 0


def test_short_stacks_and_everybody_all_in_at_a_table():
    t = table(4, run_twice="ask")
    host(t, "set_stack", person=person(t, 1).id, stack=20)
    host(t, "set_stack", person=person(t, 2).id, stack=50)
    host(t, "start")
    bomb(t, "nlhe")
    assert t._actor() is person(t, 3) and {p["seat"]: p["all_in"] for p in view(t)["hand"]["players"]} == {0: False, 1: True, 2: True, 3: False}
    for p in t.people.values():
        cards = json.dumps(view(t, p)["hand"]["players"])
        assert cards.count('"card"') == 2  # nobody sees more than their own two
    while t.hand:
        move(t, "check")
    balanced(t)
    for p in t.people.values():
        host(t, "set_stack", person=p.id, stack=30)
    due(t, NOW + 1)
    at = t.next_at
    bomb(t, "nlhe", at)
    assert t.hand.waiting == "runs" and view(t)["hand"]["board"] == [] and view(t)["hand"]["pot"] == 120
    for p in list(t.people.values()):
        send(t, p, "run_twice", at, yes=True)
    due(t, at + 24)
    while t.hand:
        due(t, t.next_event(at + 24))
    assert len(view(t)["hand"]["boards"]) == 2
    balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()


def test_drawmaha_draws_after_the_flop():
    t = table(games=["drawmaha"])
    host(t, "start")
    bomb(t, "drawmaha")
    for _ in range(3):
        move(t, "check")
    assert view(t)["hand"]["street"] == "draw" and t.hand.legal() == OFF | {"draw": {"max": 5, "open": True}}


@needs_node
@pytest.mark.skipif("bomb" not in JS, reason="handfile.js does not know bomb pots yet")
def test_the_page_reads_them():
    hand = Hand.new("h", "nlhe", [(1, 20), (2, 30)], 1, Stakes(), bomb=50)
    text = hf.dumps(hf.dump_hand(hand))
    assert node("return h.parse(data).errors;", text) == []


def test_the_first_decision_gets_time_to_see_the_hand_begin():
    from poker import bots
    t = make(3)
    host(t, "settings", choice="hand", bomb=5)
    host(t, "start")
    now = NOW
    for bomb in (False, True):
        now = max(now, t.next_at or 0)
        due(t, now)
        send(t, t.people[t.choosing["person"]], "choose_game", now, game="nlhe", bomb=bomb)
        due(t, now)
        assert t.deadline == pytest.approx(now + t.act_seconds + (t.clock.bomb + t.clock.call if bomb else 0))  # a bomb after a hand without one is said large too
        assert (min(bots.delay(view(t, t._actor(), now), random.Random(n)) for n in range(40)) >= 3) == bomb
        move(t, "fold", now)
        assert t.deadline == pytest.approx(now + t.act_seconds)
        fold_out(t, now)


@pytest.mark.parametrize("size, chips", [(5, 50), (7.5, 75), (1 / 3, 3), (.001, 1), (200, 2000), (0, None)])
def test_any_size_in_chips(size, chips):
    t = make(3, stakes={"small_blind": 5, "big_blind": 10}, games=["nlhe", "plo"], choice="hand", bomb=size)
    assert t._bomb_size() == chips and reload(t)._bomb_size() == chips


@pytest.mark.parametrize("size", [-1, 201, True, "5", float("nan"), float("inf"), None])
def test_sizes_that_are_none(size):
    with pytest.raises(Exception):
        make(3, bomb=size)
