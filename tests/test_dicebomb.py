"""Dice bombs: everybody's die says how much they put in, how many cards they get, or both."""
import json
import random
import re
from collections import Counter, defaultdict

import pytest
from pokerkit import StandardHighHand

from poker import bots, handfile as hf
from poker import table as mod
from poker.engine import CARDS, Hand, paid as put_in, seal
from poker.games import BOARD, READY, Stakes, game as game_of
from conftest import enough
from test_bomb import step
from test_chances import js
from test_flip_roll import due, flip, reload, send, view
from test_gamelog import check_fields, replay
from test_handfile import node as js_file, record
from test_ledger import balanced
from test_review import STATIC, node
from test_roll_net import page, spots
from test_table import NOW, code, fold_out, host, make, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
KINDS = ("pay", "cards", "both")


def new(kind, stacks, rng, game="nlhe", numbers=None, each=10, **more):
    hand = Hand.new("h", game, stacks, rng.choice(stacks)[0], Stakes(), bomb=each, by_dice=kind, **more)
    if numbers:
        d = hand.dump()
        hand = Hand.load({**d, "numbers": [{**x, "n": numbers[seat]} for x, seat in zip(d["numbers"], hand.seats)]})
    return hand


def fair(hand):
    """What everybody should have in the end, chip by chip: who can win the chip that somebody put in as their number `u`."""
    start, view = dict(hand.start), hand.view(None)
    seats, n = hand.seats, {t["seat"]: t["n"] for t in view["by_dice"]["thrown"]}
    ante = {e["seat"]: e["amount"] for e in view["log"] if e["type"] == "ante"}
    live = [p["seat"] for p in view["players"] if not p["folded"]]
    held, boards = {s: [c for c, _ in hand.held[seats.index(s)]] for s in seats}, [[c["card"] for c in b] for b in view.get("boards", [view["board"]])]
    best = [{s: StandardHighHand.from_game("".join(held[s]), "".join(b)) for s in live} for b in boards] if len(live) > 1 else [dict.fromkeys(live, 0)]
    won = Counter()
    for w in view["wins"]:
        won[w["seat"]] += w["amount"]
    put = {p["seat"]: start[p["seat"]] - p["stack"] + won[p["seat"]] for p in view["players"]}
    out = defaultdict(float)
    def give(chips, able):
        for b in best:
            top = [s for s in able if b[s] == max(b[x] for x in able)]
            for s in top:
                out[s] += chips / len(best) / len(top)
    for u in range(max(ante.values())):
        by = sum(x > u for x in ante.values())
        give(by, [s for s in live if start[s] >= n[s] * hand.bomb or ante[s] > u])
    more = {s: put[s] - ante[s] for s in seats}
    for u in range(max(more.values(), default=0)):
        give(sum(x > u for x in more.values()), [s for s in live if more[s] > u])
    return out, won


@pytest.mark.parametrize("kind", ["pay", "both"])
def test_the_chips_go_where_they_should(kind):
    seen = Counter()
    for seed in range(400):
        rng = random.Random(seed)
        sizes = rng.choice([[1000], [3, 20, 60], [40, 100, 350], [5, 500], [10, 30, 31]])
        hand = new(kind, [(i, rng.choice(sizes) + rng.randint(0, 2)) for i in range(rng.randint(2, 6))], rng, ask_runs=False)
        total = sum(x for _, x in hand.start)
        while not hand.done:
            step(hand, rng, fold=rng.choice([.1, .7]))
            assert sum(hand.stacks().values()) + (0 if hand.done else hand.view(None)["pot"]) == total
        out, won = fair(hand)
        view = hand.view(None)
        assert sum(p["amount"] for p in view["pots"]) == view["pot"]
        for w in view["wins"]:
            assert w["seat"] in view["pots"][w["pot"]]["seats"] or len({p["seat"] for p in view["players"] if not p["folded"]}) == 1
        assert all(abs(out[s] - won[s]) <= 1.01 * len(view["pots"]) for s in hand.seats), (seed, dict(out), dict(won), view["pots"])
        seen["short"] += bool(hand.state.short)
        seen["side"] += len(view["pots"]) > 1
        seen["fold"] += not any(w["hand"] for w in view["wins"])
    enough(min(seen.values()) > 5, seen)


@pytest.mark.parametrize("numbers, stacks, paid, short", [
    ([6, 1, 3], [500] * 3, [60, 10, 30], set()),  # nobody has to match a six
    ([6, 6], [25, 500], [25, 25], {0}),  # what only one of them could win comes back
    ([6, 5, 4], [7, 9, 8], [7, 8, 8], {0, 1, 2}),
    ([2, 6, 1], [20, 500, 500], [20, 60, 10], set()),  # just enough is enough
])
def test_what_is_put_in(numbers, stacks, paid, short):
    assert put_in(numbers, 10, stacks) == (paid, frozenset(short))


def test_somebody_short_of_chips_wins_from_each_what_they_put_in():
    rng = random.Random(1)
    hand = new("both", [(0, 5), (1, 500), (2, 500)], rng, numbers={0: 6, 1: 4, 2: 1})
    assert [(p["amount"], sorted(p["seats"])) for p in hand.view(None)["pots"]] == [(15, [0, 1, 2]), (40, [1, 2])]


@pytest.mark.parametrize("kind", KINDS)
def test_cards_dice_and_the_dump(kind):
    many = set()
    for seed in range(60):
        rng = random.Random(seed)
        hand = new(kind, [(i, 1000) for i in range(6)], rng, double=seed % 3 == 0, ask_runs=seed % 3 == 1)
        first, thrown = hand.view(None), hand.view(None)["by_dice"]["thrown"]
        assert [t["seat"] for t in thrown] == hand.seats and all(1 <= t["n"] <= 6 for t in thrown)
        assert first["by_dice"]["seals"] == [seal(t["salt"], t["i"], f"d{t['n']}") for t in thrown] and [t["i"] for t in thrown] == list(range(52, 58))
        for t in thrown:
            [p] = [p for p in first["players"] if p["seat"] == t["seat"]]
            many.add(len(p["cards"]))
            assert len(p["cards"]) == (2 if kind == "pay" else t["n"]) and 1000 - p["stack"] == (10 if kind == "cards" else 10 * t["n"])
        while not hand.done:
            step(hand, rng, fold=.05)
            again = Hand.load(json.loads(json.dumps(hand.dump())))
            assert again.view(None) == hand.view(None) and again.dump() == hand.dump()
        used = [c for held in hand.held for c, _ in held] + [c["card"] for b in hand.view(None).get("boards", [hand.view(None)["board"]]) for c in b]
        assert len(set(used)) == len(used) or hand.runs == 2  # then the boards begin with the same cards
    assert many <= (can := {2} if kind == "pay" else {1, 2, 3, 4, 5, 6})
    enough(many == can, many)


def test_six_sixes_fit_with_two_boards():
    rng = random.Random(3)
    hand = new("both", [(i, 60) for i in range(6)], rng, numbers=dict.fromkeys(range(6), 6), double=True)
    assert hand.done and 6 * 6 + 2 * 5 <= len(CARDS) and hand.deck == 0


@pytest.mark.parametrize("game", READY)
def test_pay_goes_with_every_game(game):
    kind = game_of(game)
    for seed in range(12):
        rng = random.Random(seed)
        hand = new("pay", [(i, rng.choice([8, 40, 300, 1000])) for i in range(min(kind.seats, rng.randint(2, 6)))], rng, game, double=kind.double and seed % 2 == 0, rake=(5, 0))
        total = sum(x for _, x in hand.start)
        while not hand.done:
            if hand.waiting == "bids":
                for s in hand.unsaid():
                    hand.bid(s, rng.randint(0, hand.may_bid(s)))
                hand.close_bids()
            elif hand.auction and hand.auction["phase"] == "picks" and hand.to_act is not None:
                hand.act(hand.to_act, "take", cards=[rng.choice(hand.legal()["take"])])
            else:
                step(hand, rng)
        view = hand.view(None)
        assert sum(hand.stacks().values()) + view.get("rake", 0) == total == sum(x for _, x in hand.start)
        assert sum(w["amount"] for w in view["wins"]) + view.get("rake", 0) == view["pot"] == sum(p["amount"] for p in view["pots"])


def test_what_is_refused():
    for more in ({"by_dice": "both", "game": "plo"}, {"by_dice": "cards", "game": "pineapple"}, {"by_dice": "all"}, {"by_dice": "pay", "bomb": None}, {"by_dice": "pay", "bomb": None, "flip": 10}):
        with pytest.raises(ValueError):
            Hand.new("h", more.pop("game", "nlhe"), [(0, 100), (1, 100)], 0, Stakes(), **{"bomb": 10, **more})


def test_an_older_version_refuses_the_hand():
    """It would deal it on with equal bets. An unknown game is a hand it cancels, and the chips go back."""
    assert new("both", [(0, 100), (1, 100)], random.Random(1)).dump()["game"] == "nlhe_dicepot"


# ---- the hand file and the page's sums

def random_play(kind, seed, game="nlhe", **more):
    rng = random.Random(f"{kind}{game}{seed}")
    sizes = rng.choice([[1000], [3, 20, 60], [40, 100, 350], [5, 500]])
    hand = new(kind, [(i, rng.choice(sizes) + rng.randint(0, 2)) for i in rng.sample(range(6), rng.randint(2, 6))], rng, game, **more)
    while not hand.done:
        step(hand, rng, fold=rng.choice([.1, .5]))
    return hand, rng.choice([None, *hand.seats])


@pytest.mark.parametrize("kind, game", [("pay", "nlhe"), ("cards", "nlhe"), ("both", "nlhe"), ("pay", "plo"), ("pay", "crayfish"), ("pay", "drawmaha"), ("pay", "pass49"), ("pay", "sohe")])
def test_files_and_what_was_won_and_lost(kind, game):
    records, files, nets = [], [], []
    for seed in range(60):
        twice = game == "nlhe" and seed % 3 == 1
        hand, me = random_play(kind, seed, game, ask_runs=twice, double=game == "nlhe" and seed % 3 == 0, rake=(5, 0) if seed % 4 == 0 else None)
        start, view = dict(hand.start), hand.view(None)
        obj = hf.dump_hand(hand, me)
        assert obj["v"] == 23 + (hand.places > 1) and obj["by_dice"]["kind"] == kind and hf.loads(hf.dumps(obj)) == ([obj], [])
        assert hf.compile_hand(obj).steps[-1]["stacks"] == hand.stacks()
        assert hf.compile_hand(hf.anonymize(obj))
        records.append(record(hand, start, me))
        files.append(obj)
        nets.append([{**{k: view[k] for k in ("log", "wins", "by_dice")}, "rake": view.get("rake", 0)}, {str(s): x - start[s] for s, x in hand.stacks().items()}])
    assert js_file("return data.map((r) => run(() => h.fromRecord(r)));", records) == files
    states = js_file("return data.map((x) => run(() => h.steps(x)));", files)
    assert states == json.loads(json.dumps([hf.compile_hand(x).steps for x in files]))
    assert node(f"""import {{ nets }} from "{STATIC}/ending.js"; import {{ readFileSync }} from "node:fs";
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((h) => nets(h))));""", [h for h, _ in nets]) == [x for _, x in nets]


def test_broken_files():
    good = hf.dump_hand(new("both", [(0, 10), (1, 60)], random.Random(2), numbers={0: 2, 1: 5}))
    assert good["by_dice"] == {"kind": "both", "numbers": [2, 5]}

    def why(change):
        o = json.loads(json.dumps(good))
        change(o)
        [_, [error]] = hf.loads(json.dumps(o))
        assert js_file("return h.parse(data).errors[0].message;", json.dumps(o)) == error["message"]
        return error["message"]

    assert why(lambda o: o.update(v=22)) == "hand: unknown field"
    assert why(lambda o: o["by_dice"].update(kind="all")) == "by_dice.kind: must be one of pay, cards, both"
    assert why(lambda o: o["by_dice"].update(numbers=[2, 7])) == "by_dice.numbers: must be a whole number from 1 to 6"
    assert why(lambda o: o["by_dice"].update(numbers=[2, 5, 1])) == "by_dice.numbers: must have one for each seat"
    assert why(lambda o: o["by_dice"].update(more=1)).startswith("by_dice: unknown")
    assert why(lambda o: o.pop("bomb")) == "by_dice: only in a bomb pot"
    assert why(lambda o: o["game"]["streets"][0].update(deal="ddd")).startswith(("by_dice: only Hold'em", "game"))
    assert why(lambda o: o["by_dice"].update(numbers=[6, 5])).endswith("is due 6 down and 0 up")
    assert why(lambda o: o["actions"][0].update(amount=9)).endswith("by the die")
    assert why(lambda o: o["actions"].pop(1)).endswith("must put in the ante first")


@pytest.mark.parametrize("kind", ["pay", "both"])
def test_a_roll_says_what_a_call_wins(kind):
    cases = spots("nlhe", random.Random(kind), 60, kind)
    assert any(c[0]["pots"][1:] for c in cases)
    if kind == "both":  # the page's own hand reader, with any number of cards
        assert {len(p["cards"]) for c in cases for p in c[0]["players"] if not p["folded"]} == {1, 2, 3, 4, 5, 6}
    assert max(abs(said - c[2]) for said, c in zip(page(cases), cases, strict=True)) <= 6


def test_the_page_reads_a_hand_of_any_size_as_the_engine_does():
    rng, deals = random.Random(5), []
    for _ in range(1500):
        cards = rng.sample(CARDS, 5 + rng.randint(1, 6))
        if rng.random() < .5:  # few ranks or suits, so that rare hands come
            cards = rng.sample([c for c in CARDS if c[0] in "A23456"] if rng.random() < .5 else [c for c in CARDS if c[1] in "cd"], len(cards))
        deals.append(cards)
    got = node(f"""import {{ bestAny, masks, words }} from "{STATIC}/review-worker.js"; import {{ readFileSync }} from "node:fs";
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((x) => {{ const v = bestAny(...masks(x)); return [v, words(v)]; }})));""", deals)
    real = [StandardHighHand.from_game("".join(x)) for x in deals]
    assert {len(d) for d in deals} == {6, 7, 8, 9, 10, 11}
    order = sorted(range(len(deals)), key=lambda i: real[i].entry.index)
    for a, b in zip(order, order[1:]):
        assert (got[a][0] == got[b][0]) == (real[a].entry.index == real[b].entry.index) and got[a][0] <= got[b][0], (deals[a], deals[b])


def test_the_chances_with_cards_by_number():
    """Every last card, as the engine pays it."""
    rng, spots_, want = random.Random(8), [], []
    for _ in range(6):
        numbers = [rng.randint(1, 6) for _ in range(3)]
        deck = rng.sample(CARDS, 52)
        board, hands = [deck.pop() for _ in range(4)], [[deck.pop() for _ in range(n)] for n in numbers]
        won = [0] * 3
        for last in deck:
            v = [StandardHighHand.from_game("".join(h), "".join([*board, last])) for h in hands]
            top = [i for i in range(3) if v[i] == max(v)]
            for i in top:
                won[i] += 1 / len(top) / len(deck)
        spots_.append([["any"], hands, board, []])
        want.append(won)
    for a, b in zip(js(spots_), want, strict=True):
        assert a == pytest.approx(b)


# ---- at the table

def table(n=3, dice="both", **over):
    return make(n, **{"games": ["nlhe", "plo"], "choice": "hand", "bomb": 5, "bomb_dice": dice, **over})


def bomb(t, game="plo", now=NOW, **more):
    send(t, t.people[t.choosing["person"]], "choose_game", now, game=game, bomb="dice" if t.bomb_dice != "off" else True, **more)
    due(t, now)


@pytest.mark.parametrize("dice, each, dealt, name", [("off", 50, "plo", "Pot Limit Omaha, bomb pot"), ("pay", 10, "plo", "Pot Limit Omaha, dice bomb"), ("cards", 50, "nlhe", "No Limit Hold'em, dice bomb"),
                                                    ("both", 10, "nlhe", "No Limit Hold'em, dice bomb")])
def test_what_the_host_picks_is_dealt(dice, each, dealt, name):
    t = table(dice=dice)
    host(t, "start")
    assert view(t)["choosing"]["bomb"] == 50 and view(t)["table"]["bomb_dice"] == dice
    bomb(t)
    hand = view(t)["hand"]
    assert t.hand.game == dealt and hand["bomb"] == each and t.log[-1]["text"].endswith(name) and ("by_dice" in hand) == (dice != "off")
    if dice != "off":
        n = {d["seat"]: d["n"] for d in hand["by_dice"]["thrown"]}
        assert {p["seat"]: 1000 - p["stack"] for p in hand["players"]} == {s: each * (1 if dice == "cards" else x) for s, x in n.items()}
        assert {p["seat"]: len(p["cards"]) for p in hand["players"]} == ({s: 4 for s in n} if dice == "pay" else n)
    assert t.deadline == pytest.approx(NOW + t.act_seconds + t.clock.bomb + (t.clock.bomb_dice if dice != "off" else 0))
    [deal] = [e for e in t.events if e["event"] == "deal"]
    assert deal["by_dice"] == (None if dice == "off" else dice)
    before = hand
    t = reload(t)
    assert view(t)["hand"] == before
    fold_out(t)
    bomb(t, "nlhe", NOW + 6)
    fold_out(t, NOW + 6)
    check_fields(t.events)
    balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()


def test_the_number_of_cards_is_public_and_the_cards_are_not():
    t = table(4)
    host(t, "start")
    bomb(t)
    for p in t.people.values():
        hand = view(t, p)["hand"]
        n = {d["seat"]: d["n"] for d in hand["by_dice"]["thrown"]}
        for q in hand["players"]:
            assert len(q["cards"]) == n[q["seat"]]
            assert all(("card" in c) == (q["seat"] == p.seat) for c in q["cards"])
        assert set(hand["by_dice"]) == {"kind", "limit", "seals", "thrown"} and all(set(d) == {"seat", "n", "i", "salt"} for d in hand["by_dice"]["thrown"])
    text = json.dumps(t.events)
    assert not re.search(r"[0-9a-f]{32}", text.replace(t.hand_id, ""))


def test_random_games_a_flip_and_no_straddle():
    t = make(3, games=["nlhe", "plo"], choice="random", draw="bombs", rotate_every=1, bomb=5, bomb_dice="both", straddle=True)
    for p in t.people.values():
        send(t, p, "straddle", on=True) if "straddle" in view(t, p)["you"]["can"] else None
    t._drawn_bomb = lambda: "dice"
    host(t, "start")
    now = NOW
    for _ in range(4):
        now = max(now, t.next_at or 0)
        due(t, now)
        assert t.hand.by_dice == "both" and not t.hand.straddle and "dice bomb" in t.log[-1]["text"]
        fold_out(t, now)
        now += 6
    balanced(t)


def test_settings_and_older_tables():
    assert code(table, dice="all") == "invalid"
    t = table()
    assert code(host, t, "settings", bomb_dice="all") == "invalid" and code(send, t, person(t, 1), "settings", bomb_dice="pay") == "forbidden"
    host(t, "start")
    host(t, "settings", bomb_dice="off")
    bomb(t, "nlhe")
    assert t.hand.by_dice is None and t.hand.bomb == 50
    state, hand = json.loads(json.dumps(t.dump()))
    del state["bomb_dice"]
    assert view(mod.Table.load(state, hand, t.clock, NOW))["table"]["bomb_dice"] == "off"
    t = table(bomb=0)
    host(t, "start")
    assert view(t)["choosing"]["bomb"] is None and code(bomb, t) == "illegal"  # no bombs, so no dice


def test_both_kinds_are_on_offer():
    t = table()
    host(t, "start")
    send(t, t.people[t.choosing["person"]], "choose_game", NOW, game="plo", bomb=True)
    due(t, NOW)
    assert t.hand.by_dice is None and t.hand.game == "plo" and t.hand.bomb == 50
    t = table(dice="off")
    host(t, "start")
    assert code(send, t, t.people[t.choosing["person"]], "choose_game", NOW, game="plo", bomb="dice") == "illegal"
    t = make(3, games=["nlhe"], choice="random", draw="bombs", rotate_every=1, bomb=5, bomb_dice="both")
    assert {t._drawn_bomb() for _ in range(60)} == {True, "dice"}
    t = table()  # picked ahead, and switched off before the deal
    host(t, "start")
    send(t, t.people[t.choosing["person"]], "pick_game", NOW, game="plo", bomb="dice")
    host(t, "settings", bomb_dice="off")
    due(t, NOW)
    assert t.hand.by_dice is None and t.hand.bomb is None


def test_bots_play_any_number_of_cards():
    rng = random.Random(4)
    for seed in range(40):
        t = table(rng.randint(2, 6), dice=rng.choice(["cards", "both"]), double=seed % 4 == 0)
        host(t, "start")
        bomb(t, "nlhe")
        while t.hand and t.hand.to_act is not None:
            p = t._actor()
            move = bots.decide(view(t, p), rng)
            send(t, p, "act", turn_id=view(t, p)["turn_id"], **move)
    assert bots.strength("nlhe", ["Ah"], ["As", "Ad", "2c"]) > bots.strength("nlhe", ["Kh"], ["As", "Ad", "2c"])
    assert bots.strength("nlhe", ["Ah", "2h", "3h", "4h", "5h", "9c"], ["Ks", "Kd", "2c"]) > .9


@pytest.mark.parametrize("kind", KINDS)
def test_nobody_bets_more_than_the_pot(kind):
    """Hold'em has no limit, but six cards against one would be all in on the flop."""
    hand = new(kind, [(i, 1000) for i in range(4)], random.Random(3), numbers={0: 1, 1: 2, 2: 6, 3: 3})
    pot = hand.view(None)["pot"]
    assert hand.view(None)["street"] == "flop" and hand.legal()["raise"]["max"] == pot < 900
    hand.act(hand.to_act, "bet", pot)
    assert hand.legal()["raise"]["max"] == 4 * pot  # the call, and then what lies there
    assert "Pot Limit" in hf.dump_hand(hand, 0)["game"]["name"] if hand.done else hand.rules["limit"] == "pot"
    plain = Hand.new("h", "nlhe", [(i, 1000) for i in range(4)], 0, Stakes(), bomb=10)
    assert plain.legal()["raise"]["max"] == 990  # an ordinary bomb pot is as it was
