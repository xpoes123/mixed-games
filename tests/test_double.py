"""Double board: two boards dealt together street by street, each worth half of every pot, or of every part of it that needs a board."""
import json
import random
from collections import Counter

import pytest

from poker import handfile as hf
from poker.engine import CARDS, Hand
from poker.games import AUCTIONS, DOUBLE, GAMES, READY, SEATS, Stakes
from poker.table import Table
from test_engine import drawable
from test_bomb import SCHEMA, settle, step
from test_chances import js
from test_engine_playouts import check_hidden_cards_change_nothing, check_views
from test_pineapple import own
from test_choice import choose, chooser, table as asked
from test_flip_roll import due, reload
from test_handfile import ROOT, fits, node, record
from test_run_twice import faces, rig
from test_split_games import paid_from_log
from test_table import NOW, code, fold_out, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def boards(view):
    return [faces(b) for b in view["boards"]]


def rigged(*args):
    return Hand.load(rig(*args, "plo").dump() | {"double": True, "ask_runs": False})


def call_down(h):
    while not h.done:
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    return h.view(None)


def test_both_boards_come_street_by_street():
    h, seen = Hand.new("h", "plo", [(1, 1000), (2, 1000)], 2, Stakes(), double=True), []
    while not h.done:
        v = h.view(None)
        assert v["board"] == v["boards"][0]
        seen.append((v["street"], *map(len, v["boards"])))
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert list(dict.fromkeys(seen)) == [("preflop", 0, 0), ("flop", 3, 3), ("turn", 4, 4), ("river", 5, 5)]
    v = h.view(None)
    cards = [c["card"] for b in v["boards"] for c in b]
    assert len(set(cards)) == 10 and SEATS["plo"] == 10
    assert [e for e in v["log"] if e["type"] == "street"] == [{"type": "street", "name": n} for n in ("preflop", "flop", "turn", "river")]


def test_each_board_is_half_the_pot_and_the_odd_chip_goes_to_the_first():
    # the deck gives the first board's flop, the second's, then a turn for each and a river for each
    v = call_down(rigged(["AsAhTc8d", "KsKhQc7d"], "Ad2h9c" + "Kd2s9d" + "Jc" + "Jd" + "3s" + "3h", [21, 21]))
    assert boards(v) == ["Ad2h9cJc3s", "Kd2s9dJd3h"]
    assert [(w["run"], w["seat"], w["amount"], w["hand"]) for w in v["wins"]] == [(1, 1, 10, "Three of a kind"), (2, 2, 10, "Three of a kind")]
    h = rigged(["AsAhTc8d", "KsKhQc7d", "QsQh6c5d"], "Ad2h9c" + "Kd2s9d" + "Jc" + "Jd" + "3s" + "3h", [21, 21, 21])
    while h.legal()["raise"]:
        h.act(h.to_act, h.legal()["raise"]["kind"], h.legal()["raise"]["max"])
    v = call_down(h)
    assert [(w["run"], w["seat"], w["amount"]) for w in v["wins"]] == [(1, 1, 32), (2, 2, 31)]


def test_all_in_everything_is_dealt_and_nobody_is_asked():
    h = Hand.new("h", "plo", [(1, 20), (2, 20)], 2, Stakes(), double=True)
    h.act(h.to_act, "raise", h.legal()["raise"]["max"])
    h.act(h.to_act, "call") if h.to_act else None
    while not h.done:
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert [len(b) for b in h.view(None)["boards"]] == [5, 5]
    t = make(2, games=["plo"], double=True, run_twice="ask", stack=200)
    host(t, "start")
    assert not t.hand.ask_runs


def test_everybody_folds_and_the_pot_is_whole():
    h = Hand.new("h", "plo", [(1, 1000), (2, 1000)], 2, Stakes(), double=True)
    h.act(h.to_act, "call")
    h.act(h.to_act, "check")
    h.act(h.to_act, "bet", 10)
    h.act(h.to_act, "fold")
    v = h.view(None)
    assert len(v["wins"]) == 1 and "run" not in v["wins"][0] and [len(b) for b in v["boards"]] == [3, 3]
    assert [e for e in v["log"] if e["type"] == "win"] == [{"type": "win", "seat": v["wins"][0]["seat"], "amount": v["wins"][0]["amount"]}]


@pytest.mark.parametrize("street, left", [("preflop", 10), ("flop", 4), ("turn", 2)])
def test_a_rabbit_hunt_shows_both_boards(street, left):
    """First what the first board lacks, then the second: the same cards that come when nobody folds."""
    h = Hand.new("h", "plo", [(1, 1000), (2, 1000)], 2, Stakes(), double=True)
    while h.view(None)["street"] != street or not h.legal()["raise"]:
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    twin = Hand.load(h.dump())
    h.act(h.to_act, h.legal()["raise"]["kind"], h.legal()["raise"]["min"])
    h.act(h.to_act, "fold")
    rest, full = [c["card"] for c in h.rest_of_board()], [[c["card"] for c in b] for b in call_down(twin)["boards"]]
    assert len(rest) == left and rest == [c for b in full for c in b[5 - left // 2:]]


def test_playouts():
    tally = Counter()
    for seed in range(400):
        rng = random.Random(seed)
        seats = rng.sample(range(10), rng.randint(2, 6))
        sizes = rng.choice([[1000], [3, 8, 14, 60], [40, 100, 350]])
        start, button = {s: rng.choice(sizes) + rng.randint(0, 2) for s in seats}, rng.choice(seats)
        d = Hand.new("h", "plo", list(start.items()), button, Stakes(), double=True).dump()
        d["decks"][0]["order"] = list(range(52))
        hand, ring, folded = Hand.load(d), sorted(seats, key=lambda s: (s <= button, s)), set()
        hole = {s: own(hand, s) for s in ring}
        while not hand.done:
            view = hand.view(None)
            assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values())
            board = [c["card"] for b in view["boards"] for c in b]
            check_views(hand, hand.dump(), hole, board)
            if rng.random() < .1:
                check_hidden_cards_change_nothing(hand, rng.choice([None, *seats]), hole, board, folded, rng)
            step(hand, rng, .1)
            folded = {p["seat"] for p in hand.view(None)["players"] if p["folded"]}
            if rng.random() < .1:
                twin = Hand.load(json.loads(json.dumps(hand.dump())))
                assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
        view, live = hand.view(None), [s for s in ring if s not in folded]
        paid = paid_from_log(view["log"], ring)
        paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
        runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)}
        got = settle("plo", ring, paid, folded, hole, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        tally.update({"side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "one each": len(live) > 1 and len({k[2] for k in got}) > 1, "scoop": len(live) > 1 and len({k[2] for k in got}) == 1})
    assert all(tally[k] for k in ("side pots", "fold", "one each", "scoop")), tally


def test_a_rabbit_hunt_at_a_table_shows_only_the_two_boards():
    t = make(3, games=["plo"], double=True)
    host(t, "start")
    for _ in range(3):
        move(t, "check" if t.hand.legal()["check"] else "call")
    hole = {c for s in t.dealt for c in own(t.hand, s)}
    dealt = {c["card"] for b in t.hand.view(None)["boards"] for c in b}
    move(t, "bet", amount=10)
    move(t, "fold")
    move(t, "fold")
    assert not t.view_for(person(t, 0).id, NOW)["rabbit"]
    t.command(person(t, 1).id, {"type": "rabbit", "hand": t.history[-1]["hand"]}, NOW)
    seen = {c["card"] for c in t.view_for(person(t, 2).id, NOW)["rabbit"]["cards"]}
    assert len(seen) == 4 and not seen & (hole | dealt)


@pytest.mark.parametrize("game, parts", [("plo", None), ("drawmaha49", ["omaha", "points"]), ("drawmabacc", ["omaha", "draw", "bacc"]), ("tictac", ["line"]), ("tictacbacc", ["line", "draw", "bacc"])])
def test_the_chances_are_what_the_engine_pays(game, parts):
    """All in with one card to come on each board. Each board is worth half, and the cards of the other one cannot come. Every closed card comes once on each board."""
    for seed in range(6):
        rng = random.Random(seed)
        d = Hand.new("h", game, [(i, 40000) for i in range(3)], 0, Stakes(50, 100), double=True).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand = Hand.load(d)
        while hand.view(None)["street"] != ("edges" if game.startswith("tictac") else "turn"):
            hand.act(hand.to_act, "draw", cards=[]) if hand.legal()["draw"] else hand.act(hand.to_act, "check" if hand.legal()["check"] else "call")
        while not hand.done:
            before, legal = hand.dump(), hand.legal()
            hand.act(hand.to_act, *([legal["raise"]["kind"], legal["raise"]["max"]] if legal["raise"] else ["call"]))
        view = hand.view(None)
        hands, boards = [[c["card"] for c in p["cards"]] for p in view["players"]], [[c["card"] for c in b[:-1]] for b in view["boards"]]
        gone = lambda b: [e for c in b for e in ({"type": "draw_open", "card": {"card": c}}, {"type": "draw_keep", "keep": False})]
        got = [sum(x) / 2 for x in zip(*js([[parts, hands, boards[0], gone(boards[1])], [parts, hands, boards[1], gone(boards[0])]]))]
        places, closed = Hand.load(before).left[:2], [c for c in CARDS if c not in sum(hands + boards, [])]
        want = [0.0] * 3
        for pair in zip(closed, closed[1:] + closed[:1]):
            twin = json.loads(json.dumps(before))
            cards = twin["decks"][0]["cards"]
            for i, c in zip(places, pair):
                j = cards.index(c)
                cards[i], cards[j] = cards[j], cards[i]
            end = Hand.load(twin)
            end.act(end.to_act, "call")
            assert [b[-1]["card"] for b in end.view(None)["boards"]] == list(pair)
            for w in end.wins:
                want[[p["seat"] for p in view["players"]].index(w["seat"])] += w["amount"] / 120000 / len(closed)
        assert got == pytest.approx(want, abs=.0005)


@pytest.mark.parametrize("bomb", [None, 50])
@pytest.mark.parametrize("game", sorted(DOUBLE - AUCTIONS))  # with bids in the pot: tests/test_auction.py
def test_every_game_that_can(game, bomb):
    """Random hands with one: who wins what is worked out again, and both hand files hold it."""
    tally, to_js = Counter(), []
    for seed in range(60):
        rng = random.Random(f"{game}{seed}")
        seats = rng.sample(range(8), rng.randint(2, 6))
        sizes = rng.choice([[1000], [3, 20, 60], [40, 100, 350]])
        start, button = {s: rng.choice(sizes) + rng.randint(0, 1) for s in seats}, rng.choice(seats)
        hand, ring = Hand.new("h", game, list(start.items()), button, Stakes(), bomb=bomb, double=True), sorted(seats, key=lambda s: (s <= button, s))
        while not hand.done:
            view = hand.view(None)
            assert sum(p["stack"] for p in view["players"]) + view["pot"] == sum(start.values()) and not hand.waiting
            out = [c["card"] for b in view["boards"] for c in b] + [c for s in ring for c in own(hand, s) if s not in {p["seat"] for p in view["players"] if p["folded"]}]
            assert len(out) == len(set(out)) and len({len(b) for b in view["boards"]}) == 1
            step(hand, rng, .4)
            if rng.random() < .1:
                twin = Hand.load(json.loads(json.dumps(hand.dump())))
                assert twin.dump() == hand.dump() and all(twin.view(s) == hand.view(s) for s in (None, *seats))
        view = hand.view(None)
        folded = {p["seat"] for p in view["players"] if p["folded"]}
        live, paid = [s for s in ring if s not in folded], paid_from_log(view["log"], ring)
        paid[max(paid, key=paid.get)] = sorted(paid.values())[-2]
        runs = {r: [c["card"] for c in b] for r, b in enumerate(view["boards"], 1)}
        got = settle(game, ring, paid, folded, {s: own(hand, s) for s in ring}, runs) if len(live) > 1 else {(None, 0, live[0]): sum(paid.values())}
        result = Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got and hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        assert view["name"] == GAMES[game]["name"] + ", double board" and view["double"] is True
        me = rng.choice([None, *seats])
        obj = hf.dump_hand(hand, me)
        assert (obj["v"], obj["game"]["key"], obj["game"]["boards"]) == ({"pass49": 16, "drawmaha49": 13, "tictacbacc": 12, "sobacc": 15, "sojack": 15}.get(game, 11), f"{game}_double", 2)
        assert fits(obj, SCHEMA, SCHEMA) and hf.loads(hf.dumps(obj)) == ([obj], []) and hf.compile_hand(obj).steps[-1]["stacks"] == hand.stacks()
        to_js.append((record(hand, start, me), obj))
        tally.update({"side pots": len({k[1] for k in got}) > 1, "fold": len(live) == 1, "shown": len(live) > 1})
    assert all(tally[k] for k in ("side pots", "shown", *(["fold"] * (not bomb)))), tally
    assert node("return data.map((r) => run(() => h.fromRecord(r)));", [r for r, _ in to_js]) == [o for _, o in to_js]


def test_which_games_can():
    for game in set(READY) - DOUBLE | {"lhe"}:
        with pytest.raises(ValueError):
            Hand.new("h", game, [(1, 100), (2, 100)], 1, Stakes(), double=True)
    with pytest.raises(ValueError, match="bad double"):
        Hand.new("h", "plo", [(1, 100), (2, 100)], 1, Stakes(), flip=5, double=True)
    assert all(SEATS[g] >= 6 for g in DOUBLE)
    page = (ROOT / "poker/static/panel.js").read_text()
    assert set(json.loads(page.split("export const DOUBLE = ")[1].split(";")[0])) == DOUBLE


# ---- at a table

def test_a_fixed_rotation_has_it_in_every_hand_that_can():
    t = make(3, games=["plo", "tesseract"], rotate_every=1, double=True)
    host(t, "start")
    seen = []
    for _ in range(4):
        v = t.view_for(t.host, NOW)["hand"]
        seen.append((v["game"], v.get("double", False), "boards" in v))
        fold_out(t)
        t.tick(t.next_at)
    assert seen == [("plo", True, True), ("tesseract", False, False)] * 2
    host(t, "settings", double=False)
    while t.hand:
        fold_out(t)
    t.tick(t.next_at)
    assert not t.hand.double


def test_the_button_asks_for_one():
    t = asked(3, games=["plo", "tesseract"], double=True)
    host(t, "start")
    assert t.view_for(t.host, NOW)["choosing"]["double"] is True
    p = chooser(t)
    assert code(t.command, p.id, {"type": "choose_game", "game": "tesseract", "double": True}, NOW) == "illegal"
    t.command(p.id, {"type": "choose_game", "game": "plo", "double": True}, NOW)
    t = reload(t)  # between the choice and the deal
    t.tick(t.next_at or NOW)
    assert t.hand.double and any("Pot Limit Omaha, double board" in x["text"] for x in t.log)
    fold_out(t)
    t.tick(t.next_at)
    choose(t, "plo", t.next_at or NOW)
    t.tick(t.next_at or NOW)
    assert not t.hand.double  # only the hand it was asked for


def test_off_means_off_and_a_pick_ahead_keeps_it():
    t = asked(3, games=["plo", "tesseract"])
    host(t, "start")
    assert code(t.command, chooser(t).id, {"type": "choose_game", "game": "plo", "double": True}, NOW) == "illegal"
    p = next(x for x in t.people.values() if x is not chooser(t))
    assert code(t.command, p.id, {"type": "pick_game", "game": "plo", "double": True}, NOW) == "illegal"
    t = asked(3, games=["plo", "tesseract"], double=True)
    host(t, "start")
    p = chooser(t)
    assert code(t.command, p.id, {"type": "pick_game", "game": "tesseract", "double": True}, NOW) == "illegal"
    assert code(t.command, p.id, {"type": "pick_game", "double": True}, NOW) == "illegal"
    t.command(p.id, {"type": "pick_game", "game": "plo", "double": True, "always": True}, NOW)
    others = [t.view_for(x.id, NOW) for x in t.people.values() if x.id != p.id]
    assert t.view_for(p.id, NOW)["you"]["pick"]["double"] and not any(v["you"]["pick"] for v in others)
    t.tick(t.next_at or NOW)
    assert t.hand.double and t.people[p.id].pick["double"]


def test_a_table_saved_before_there_were_two_boards():
    t = make(3, games=["plo"])
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("double", "doubling"):
        state.pop(k)
    old = Table.load(state, hand, t.clock, NOW)
    assert old.double is old.doubling is False


def test_switched_off_between_the_pick_and_the_deal():
    t = asked(3, games=["plo", "tesseract"], double=True)
    host(t, "start")
    t.command(chooser(t).id, {"type": "pick_game", "game": "plo", "double": True, "always": True}, NOW)
    host(t, "settings", double=False)
    t.tick(t.next_at or NOW)
    assert t.hand and not t.hand.double


def test_people_leave_and_the_server_starts_again_in_the_middle():
    """Drawmabacc with two boards: whoever is gone stands pat and folds, the chips add up, the hand goes on after a restart."""
    for seed in range(12):
        rng, now = random.Random(seed), NOW
        t = make(5, games=["drawmabacc"], double=True, stack=400)
        host(t, "start")
        gone, total = rng.randint(3, 14), sum(p.stack for p in t.people.values())
        for n in range(200):
            if not t.hand:
                break
            assert t.hand.double and t.hand.rules["boards"] == 2
            if n == gone and (left := [p for p in t.people.values() if p.id != t.host]):
                t.command(rng.choice(left).id, {"type": "sit_out"}, now)
                t = reload(t, now)
            now += 1
            if not t.hand or not t._actor():
                t.tick(t.next_event(now) or now)
                continue
            legal = t.hand.legal()
            if legal["draw"]:
                move(t, "draw", now, cards=rng.sample(drawable(legal), rng.randint(0, 5)))
            elif legal["raise"] and rng.random() < .3:
                move(t, legal["raise"]["kind"], now, amount=legal["raise"]["max"])
            else:
                move(t, "check" if legal["check"] else "call", now)
        assert not t.hand and t.history[-1]["double"] and sum(p.stack for p in t.people.values()) == total


def test_it_stays_for_the_whole_orbit():
    """As bombs do: once around keeps what was chosen, and when the clock runs out only the game goes on."""
    t, now, seen = asked(3, "orbit", games=["plo", "tesseract"], double=True), NOW, []
    host(t, "start")
    for _ in range(7):
        due(t, now)
        if t.choosing and len(seen) == 3:
            now = t.choosing["deadline"]
            due(t, now)
        elif t.choosing:
            t.command(chooser(t).id, {"type": "choose_game", "game": "plo", "double": True}, now)
            due(t, now)
        assert t.hand.game == "plo"
        seen.append(t.hand.double)
        fold_out(t, now)
        t = reload(t, now)
        now += 6
    assert seen == [True, True, True, False, False, False, True]


def test_drawmaha_49_by_hand():
    """The points are one half whatever the boards say, and each board decides half of the other half."""
    holes, board = ["AsAhTc8d2h", "KsKhQc7dJh"], "Ad9h9c" + "Kd2s9d" + "Jc" + "Jd" + "3s" + "3h"
    h = Hand.load(rig(holes, board, [41, 41], "drawmaha49").dump() | {"double": True, "ask_runs": False})
    while not h.done:
        legal = h.legal()
        h.act(h.to_act, "draw", cards=[]) if legal["draw"] else h.act(h.to_act, legal["raise"]["kind"], legal["raise"]["max"]) if legal["raise"] else h.act(h.to_act, "check" if legal["check"] else "call")
    v = h.view(None)
    assert v["name"] == "Drawmaha 49, double board"
    assert [(w["run"], w["half"], w["seat"], w["amount"], w["hand"]) for w in v["wins"]] == [
        (1, "omaha", 1, 21, "Full house"), (1, "points", 1, 20, "22 points"), (2, "omaha", 2, 21, "Three of a kind"), (2, "points", 1, 20, "22 points")]
    assert h.stacks() == {1: 61, 2: 21}
