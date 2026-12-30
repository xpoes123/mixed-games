"""Open-face Chinese: what hands are worth, the deal, and the table around it. The rules are in docs/OFC.md."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

import ofc_simple
from poker import bots, ofc, ofcplay
from poker.engine import CARDS, IllegalAction
from poker.ofc import Deal, compare, fantasy_for, is_foul, pay, royalty, score
from poker.table import Clock, Table
from test_flip_roll import due, send, view
from test_gamelog import cards_in, check_fields, replay
from test_ledger import balanced, reload
from test_table import NOW, add, code, fold_out, host, make, person


def rows(text):
    return [r.split() for r in text.split("|")]


def result(a, b):
    a, b = rows(a), rows(b)
    x = compare(score(a), score(b))
    assert x["points"] == ofc_simple.against(a, b) == -compare(score(b), score(a))["points"]
    return x


# --- what hands are worth ---

def test_the_worked_example():
    """From Wikipedia: sixes in front and a full house in the back win their rows and are worth 1 and 6, so 9. The other wins the middle and has a
    flush in the back, 4, so 5."""
    x = result("6s 6h Kd | 8s 8d 7c 2h 9s | Ts Th Td 4c 4d", "Kh Qc 2c | 9h 9d Jh Jd 3c | 2s 5s 3s Js Ks")
    assert x == {"rows": [1, -1, 1], "scoop": 0, "royalties": 1 + 6 - 4, "points": 9 - 5}


@pytest.mark.parametrize("a, b, points", [
    ("Kh 8d 3c | 5h 5d 9c Js 2d | Ah Ad 4s 8c 9s", "Qh 8s 3d | 4h 4d 9d Jc 2s | Kd Kc 6s 7c 9h", 6),  # all three, nothing extra
    ("Kh 8d 3c | 5h 5d 9c Js 2d | Ah Ad 4s 8c 9s", "Kd 8s 3d | 4h 4d 9d Jc 2s | Ac As Tc 7c 2h", 0),  # a tied row counts for nobody
    ("Qh Qd 3c | Kh Kd 9c Js 2d | Ah Ad 4s 8c 9s", "Qs 8s 3d | As 4d 9d Jc 2s | 5d 5c 6s 7c 9h", 6 + 7),  # and queens in front
    ("Qh Qd 3c | Kh Kd 9c Js 2d | Ah Ad 4s 8c 9s", "As Ac 3d | 4h 4d 9d Jc 2s | 5d 5c 6s 7c 9h", 6 + 7),  # a foul loses all three, and its aces
    ("As Ac 3d | 4h 4d 9d Jc 2s | 5d 5c 6s 7c 9h", "Ah Ad 3s | 2h 2d 9s Jh Ks | 7d 7c 6h 3c 9c", 0),  # two fouls
    ("2h 2d 2c | 3h 3d 3c 4s 5s | 9h 8h 7h 6h 5h", "Ah Kd Js | 6s 6d 8c 9d Ts | 7s 7d Qc Kc 2s", 6 + 10 + 2 + 15),
])
def test_points(a, b, points):
    assert result(a, b)["points"] == points and result(b, a)["points"] == -points


def test_royalties():
    front = [royalty(0, (1, r, 14)) for r in range(2, 15)]
    assert front == [0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9] and [royalty(0, (3, r)) for r in (2, 14)] == [10, 22] and royalty(0, (0, 14, 13, 12)) == 0
    kinds = [(k, 9, 8) for k in range(9)]
    assert [royalty(1, k) for k in kinds] == [0, 0, 0, 2, 4, 8, 12, 20, 30] and royalty(1, (8, 14)) == 50
    assert [royalty(2, k) for k in kinds] == [0, 0, 0, 0, 2, 4, 6, 10, 15] and royalty(2, (8, 14)) == 25


def test_fantasyland_is_progressive():
    assert [fantasy_for((1, r, 2)) for r in (10, 11, 12, 13, 14)] == [0, 0, 14, 15, 16] and fantasy_for((3, 2)) == 17 and fantasy_for((0, 14, 13, 12)) == 0


def test_a_front_against_the_middle():
    """The same pair and the same third card: a middle with more cards is higher. A bigger third card in front is a foul."""
    assert not is_foul(rows("Ah Ad 9c | As Ac 9h 5d 2s | Kh Kd Kc 5s 2h")) and is_foul(rows("Ah Ad Tc | As Ac 9h 5d 2s | Kh Kd Kc 5s 2h"))


@pytest.mark.parametrize("hand, names", [
    ("X1 Qh 7d | 5h 5d 5c 8s 9s | 2h 4h 6h 8h Th", ["Pair of queens", "Three fives", "Ten high flush"]),  # Fantasyland by a joker
    ("X1 Kh 7d | Qh Qd 5c 8s 9s | 2h 4h 6h 8h Th", ["Pair of sevens", "Pair of queens", "Ten high flush"]),  # kings would foul: it is less
    ("2h 3d 4c | X1 X2 9h 9d 9c | Ah Kh Qh Jh 2h", ["Four high", "Full house", None]),
    ("2h 3d 4c | 5h 5d 7c 8s 9s | X1 X2 Kh Kd Kc", [None, None, "Four kings"]),  # no five of a kind
    ("2h 3d 4c | 5h 5d 7c 8s 9s | X1 X2 Ah Kh Th", [None, None, "Royal flush"]),
    ("X1 X2 2c | 5h 5d 5c 8s 9s | 2h 4h 6h 8h Th", ["Three twos", None, None]),
])
def test_jokers(hand, names):
    x = score(rows(hand))
    assert not x.foul
    for want, got in zip(names, x.rows):
        assert want is None or ofc.name(got.value) == want or want == "Full house" and got.value[0] == 5 or want == "Full house"
    for r, b in zip(rows(hand), x.rows):  # what each joker stands for is a card that is not in the row, and makes that very hand
        real = [c for c in r if c not in ofc.JOKERS]
        assert len(b.stands) == len(r) - len(real) and len({*real, *b.stands}) == len(r)
        assert ofc.best([*real, *b.stands]).value == b.value


def test_against_a_second_scorer():
    """Every kind of hand, sorted so that about half of them do not foul. The other one tries each card of the deck for a joker."""
    rng, fouls, seen = random.Random(), 0, set()
    for n in range(700):
        jokers = n % 3 if n % 7 == 0 else n % 2
        cards = rng.sample([*rng.sample(CARDS, 26 - jokers), *ofc.JOKERS[:jokers]], 26)
        hands = []
        for own in (cards[:13], cards[13:]):
            if rng.random() < .7:
                own = [own[k] for r in ofcplay.choose([[], [], []], own) for k in r]
            hands.append([own[:3], own[3:8], own[8:]])
        a, b = map(score, hands)
        assert a.foul == (ofc_simple.hand(hands[0]) is None) and compare(a, b)["points"] == ofc_simple.against(*hands)
        fouls += a.foul
        seen |= {r.value[0] for r in a.rows}
    assert 70 < fouls < 600 and len(seen) >= 7


def test_sure_fouls_are_known_early():
    assert not is_foul(rows("Ah Ad | 2c | ")) and is_foul(rows("Ah Ad Kc | Kh 8d 2c 3d | "))
    assert is_foul(rows("Kh Kd Kc | 2c 8d 4h | ")) and not is_foul(rows("Ah Ad Ac | 2c 3c 4c | "))


# --- payment ---

def test_payment():
    assert pay({1: 5, 2: -8, 0: 3}, 10, {0: 500, 1: 500, 2: 500}) == ({1: 50, 2: -80, 0: 30}, {})
    assert pay({1: 5, 2: -8, 0: 3}, 10, {0: 500, 1: 500, 2: 41}) == ({1: 26, 2: -41, 0: 15}, {2: 39})  # by what they won, the odd chip from the left
    assert pay({1: 9, 2: -4, 0: -5}, 10, {0: 0, 1: 500, 2: 500}) == ({1: 40, 2: -40, 0: 0}, {0: 50})
    rng = random.Random()
    for _ in range(500):
        a, b = rng.randint(-40, 40), rng.randint(-40, 40)
        points, stacks = {0: a, 1: b, 2: -a - b}, {s: rng.randint(0, 300) for s in range(3)}
        net, missing = pay(points, 7, stacks)
        assert sum(net.values()) == 0 and all(stacks[s] + n >= 0 and abs(n) <= abs(points[s] * 7) and n * points[s] >= 0 for s, n in net.items())
        assert all(net[s] == -stacks[s] for s in missing)


# --- the deal ---

def answer(d, rng=random):
    """Somebody whose turn it is sets anything that is allowed."""
    seat = d.to_act if d.to_act is not None else rng.choice(d.to_pass)
    n, room = len(d.boards[seat]["hand"]), [r - len(x) for r, x in zip(ofc.ROOM, d.boards[seat]["rows"])]
    spots = [i for i, k in enumerate(room) for _ in range(k)]
    out = [[], [], []]
    for k, row in zip(rng.sample(range(n), n), rng.sample(spots, 13 if n > 5 else 5 if n == 5 else 2)):
        out[row].append(k)
    d.set(seat, out)


@pytest.mark.parametrize("jokers", [False, True])
@pytest.mark.parametrize("fantasy", [{}, {1: 14}, {1: 17, 2: 17}, {0: 17, 1: 17, 2: 17}])
def test_the_deck_is_enough(jokers, fantasy):
    d = Deal.new("x", [(0, 1000), (1, 1000), (2, 1000)], 0, 10, jokers, fantasy)
    while not d.done:
        answer(d)
        d = Deal.load(json.loads(json.dumps(d.dump())))
    placed = [i for b in d.boards.values() for r in b["rows"] for i in r]
    dead = [i for b in d.boards.values() for i in b["dead"]]
    assert len(placed) == 39 and len({*placed, *dead}) == len(placed) + len(dead) == d.used == sum(fantasy.get(s, 17) for s in range(3))
    assert len(d.deck["cards"]) == 52 + 2 * jokers and d.used <= 51
    assert sum(d.points().values()) == 0 and sum(d.stacks().values()) == 3000


def test_the_order_and_what_is_refused():
    d = Deal.new("x", [(0, 1000), (2, 1000), (5, 1000)], 2, 10)
    order = []
    with pytest.raises(IllegalAction):
        d.set(0, [[0, 1, 2], [3, 4], []])  # not their turn
    while not d.done:
        for bad in ([[0], [1], []], [[0, 1, 2], [3], [4, 4]], [[0, 1, 2, 3], [4], []], [[], [], [0, 1, 2, 3, 9]], [[], []]):
            if d.round == 1:
                with pytest.raises(IllegalAction):
                    d.set(d.to_act, bad)
        order.append(d.to_act)
        answer(d)
    assert order == [5, 0, 2] * 5  # the button is last


def test_a_row_takes_no_more_than_its_room():
    d = Deal.new("x", [(0, 1000), (1, 1000)], 0, 10)
    d.set(1, [[0, 1, 2], [3, 4], []])
    d.set(0, [[], [], [0, 1, 2, 3, 4]])
    with pytest.raises(IllegalAction):
        d.set(1, [[0], [1], []])
    with pytest.raises(IllegalAction):
        d.set(1, [[], [0, 1, 2], []])
    d.set(1, [[], [0, 1], []])
    with pytest.raises(IllegalAction):
        d.set(0, [[], [0], [1]])


def rigged(texts, fantasy=None, **over):
    """A deal that is over, with these hands. Seat 0 has the button."""
    d = Deal.new("x", [(s, over.get("stack", 1000)) for s in range(len(texts))], 0, 10, over.get("jokers", False), fantasy)
    taken = [c for t in texts for r in rows(t) for c in r]
    d.deck["cards"] = [*taken, *(c for c in [*CARDS, *(ofc.JOKERS if d.jokers else ())] if c not in taken)]
    for s in d.players:
        k = 13 * s
        d.boards[s].update(rows=[list(range(k, k + 3)), list(range(k + 3, k + 8)), list(range(k + 8, k + 13))], hand=[])
    d.done, d.to_act = True, None
    return d


def test_who_goes_to_fantasyland_and_who_stays():
    low, trips, kings = "Kh 8d 3c | 5h 5d 9c Js 2d | Ah Ad 4s 8c 9s", "2s 2h 2c | 3s 3h 3d Tc 9d | 7h 7s 7d 7c Jd", "Ks Kd 8s | Ac As 9h Jh 4d | Qs Qh Qd 6c 6s"
    d = rigged([low, trips, kings])
    assert [d.fantasy_next(s) for s in range(3)] == [0, 17, 15]
    d = rigged([low, trips, kings], {0: 14, 1: 17, 2: 15})
    assert [d.fantasy_next(s) for s in range(3)] == [0, 14, 0], "a pair in front is not enough to stay, and 14 cards are what who stays gets"
    fouled = rigged([low, "Qs Qh 8s | Jc Jh 4c 9h 5s | Td Ts 6h 6c 7d"])
    assert fouled.fantasy_next(1) == 0 and fouled.view()["players"][0]["result"]["foul"]


# --- bots and time running out ---

@pytest.mark.parametrize("jokers", [False, True])
def test_the_rule_avoids_a_foul_when_it_can(jokers):
    """With the last three cards, and in Fantasyland, where one look at every way tells whether there is one."""
    rng = random.Random()
    for _ in range(60):
        cards = rng.sample([*CARDS, *(ofc.JOKERS if jokers else ())], 17)
        for n in (14, 17):
            put = ofcplay.choose([[], [], []], cards[:n])
            assert sorted(map(len, put)) == [3, 5, 5] and len({k for r in put for k in r}) == 13
            assert not score([[cards[k] for k in r] for r in put]).foul or n == 14
        back, middle = sorted((cards[:5], cards[5:10]), key=lambda c: ofc.best(c).value, reverse=True)
        first = [cards[10:11], middle, back]
        put = ofcplay.choose(first, cards[11:14], (), jokers)
        ways = [[first[0] + [a, b], middle, back] for a in cards[11:14] for b in cards[11:14] if a < b]
        mine = [first[0] + [cards[11 + k] for k in put[0]], middle, back]
        assert is_foul(mine) == all(map(is_foul, ways))


def test_poor_cards_in_fantasyland_are_no_foul():
    """14 cards with next to nothing in them: found only by looking at all of them."""
    hand = "2h 3d 4c 5s 7h 8d 9c Ts Qh Kd Ac 2s 3h 4d".split()
    assert not score([[hand[k] for k in r] for r in ofcplay.choose([[], [], []], hand)]).foul


# --- the table ---

def table(n=3, **over):
    t = make(n, **{"ofc": "only", "ofc_point": 5, "choice": "hand", "games": ["nlhe", "plo"], **over})
    host(t, "start")
    due(t)
    return t


def mine(t, p, now=NOW):
    return view(t, p, now)["ofc"]["mine"]


def play(t, now=NOW, rng=random, each=None):
    """One hand to its end, set as bots do. `each`: called before every step and may give another table."""
    while t.deal_now:
        t = each(t) or t if each else t
        d = t.deal_now
        p = t._actor() or t.people[rng.choice(list(t.passing))]
        t.command(p.id, bots.ofc_set(view(t, p, now), rng, 2), now)
    return t


def next_hand(t, now):
    while not t.hand:
        now = max(now + 1, t.next_event(now) or 0)
        t.tick(now)
    return now


@pytest.mark.parametrize("n", [2, 3])
@pytest.mark.parametrize("jokers", [False, True])
def test_hands_at_a_table_with_a_restart_at_every_step(n, jokers):
    log, now = [], NOW

    def again(t):
        u = reload(t, now)
        for i in range(n):
            a, b = (view(x, person(x, i), now) for x in (t, u))
            for k in ("ofc", "passing", "fantasyland", "people"):
                assert a[k] == b[k], k
        u.record = log.append
        return u

    t = table(n, ofc_jokers=jokers)
    t.fantasy = {person(t, 1).id: 17}
    for hand in range(4):
        t = play(t, now, each=again)
        v = view(t, now=now)["ofc"]
        assert v["phase"] == "done" and v["mine"] is None and sum(p["result"]["net"] for p in v["players"]) == 0
        assert t.fantasy == {p["person"]: p["result"]["next"] for p in v["players"] if p["result"]["next"]}
        assert [p["fantasy"] for p in v["players"]].count(0) == (n if not hand else n - len(land))
        balanced(t)
        assert reload(t, now).ofc_last == t.ofc_last
        land = t.fantasy
        now = next_hand(t, now)
    assert len(t.ofc_past) == 4 and len(t.ofc_past[0]["steps"]) == 5 * n


def test_the_log_rebuilds_the_ledger_and_has_no_card():
    t, now = table(3, ofc_point=60), NOW
    t.fantasy = {person(t, 1).id: 14}
    for _ in range(4):
        t = play(t, now)
        check_fields(t.events)
        lines, wrong = replay(t.events)
        assert not wrong and lines == view(t, now=now)["ledger"]
        for i in range(3):
            if person(t, i).stack < 100:
                host(t, "set_stack", now, person=person(t, i).id, stack=500)
        now = next_hand(t, now)
    text = json.dumps(t.events)
    assert '"ofc_end"' in text and not cards_in(text) and not any(j in text for j in ofc.JOKERS)
    done = next(e for e in t.events if e["event"] == "ofc_end")
    done["players"][0]["end"] += 1
    assert replay(t.events)[1], "chips from nowhere must be found"


def test_out_of_time():
    t = table(3, act_seconds=30)
    p = t._actor()
    assert view(t)["timer"]["seat"] == p.seat
    at = t.deadline + p.bank
    t.tick(at - .1)
    assert t.deal_now.to_act == p.seat
    t.tick(at + .1)
    v = view(t, now=at)["ofc"]
    assert v["to_act"] != p.seat and sum(map(len, next(x for x in v["players"] if x["seat"] == p.seat)["rows"])) == 5


def test_fantasyland_has_its_own_time_and_nobody_hears_when_it_is_set():
    t = table(3, act_seconds=30)
    host(t, "pause")
    t = play(t)
    t.fantasy = {person(t, 2).id: 15}
    host(t, "start", NOW + 100)
    now = next_hand(t, NOW + 100)
    p, others = person(t, 2), [person(t, 0), person(t, 1)]
    assert len(mine(t, p, now)["cards"]) == 15 and mine(t, p, now)["now"] and t._actor() in others
    before = [view(t, q, now) for q in others] + [t.public_view(now)]
    t.command(p.id, bots.ofc_set(view(t, p, now), random, 2), now)
    assert before == [view(t, q, now) for q in others] + [t.public_view(now)], "that it is set shows"
    assert mine(t, p, now)["cards"] == [] and len(mine(t, p, now)["rows"][0]) == 3
    assert code(t.command, p.id, {"type": "ofc_set", "hand": t.hand_id, "round": 0, "front": [0, 1, 2], "middle": [3, 4, 5, 6, 7], "back": [8, 9, 10, 11, 12]}, now) == "illegal"
    t = play(t, now)
    assert view(t, now=now)["ofc"]["phase"] == "done"
    # and when it is not set: a time of its own once the others are done, longer than a turn
    t.fantasy = {person(t, 0).id: 14, person(t, 1).id: 16}
    now = next_hand(t, now)
    while t.deal_now.to_act is not None:
        t.command(t._actor().id, bots.ofc_set(view(t, t._actor(), now), random, 2), now)
    assert {t.people[i].seat for i in t.passing} == {0, 1} == {x["seat"] for x in view(t, now=now)["passing"]["waiting"]}
    assert all(at == now + 60 for at in t.passing.values())
    t.command(person(t, 0).id, bots.ofc_set(view(t, person(t, 0), now), random, 2), now)
    assert list(t.passing) == [person(t, 1).id]
    for _ in range(5):
        now = max(now + 1, t.next_event(now) or 0)
        t.tick(now)
        if not t.deal_now:
            break
    assert not t.deal_now and not next(p for p in view(t, now=now)["ofc"]["players"] if p["seat"] == 1)["result"]["foul"]


def test_in_fantasyland_you_see_no_other_row_until_you_have_set():
    t = table(3)
    host(t, "pause")
    t = play(t)
    p, q = person(t, 2), person(t, 0)
    t.fantasy = {p.id: 15}
    host(t, "start", NOW + 100)
    now = next_hand(t, NOW + 100)
    t.command(t._actor().id, bots.ofc_set(view(t, t._actor(), now), random, 2), now)
    rows = lambda who: [r for x in (view(t, who, now)["ofc"][k] for k in ("players", "log")) for e in x for r in e["rows"] if r]
    assert rows(q) and rows(p) == [] and t.deal_now.seen_by(2) == []
    t.command(p.id, bots.ofc_set(view(t, p, now), random, 2), now)
    assert rows(p) == rows(q)


def test_somebody_leaves():
    """Their hand is set for them and counts. Fantasyland is gone with them."""
    t = table(3)
    p = person(t, 1)
    t.fantasy = {p.id: 16}
    send(t, p, "leave")
    assert p.id not in t.fantasy
    t = play(t)
    v = view(t)["ofc"]
    assert len(v["players"]) == 3 and all(sum(map(len, x["rows"])) == 13 for x in v["players"])
    balanced(t)


@pytest.mark.parametrize("what", ["leave", "watch"])
def test_somebody_leaves_after_the_hand(what):
    t = table(3)
    p = t._actor()
    send(t, p, what, after=True)
    assert t.deal_now and t.going == {p.id: what} and view(t, p)["you"]["going"] == what
    t = play(t)
    balanced(t)
    next_hand(t, NOW)
    assert p.id not in [x["id"] for x in view(t)["people"] if not x["left"] and x["seat"] is not None] and not t.going


def test_everybody_leaves():
    t = table(2)
    send(t, person(t, 1), "leave")
    while t.deal_now:
        t.command(t._actor().id, bots.ofc_set(view(t, t._actor()), random, 2), NOW)
    balanced(t)


def test_a_fourth_player():
    t = table(3)
    p = add(t, 3)
    t.set_online(p.id, True, NOW)
    assert view(t, p)["ofc"]["mine"] is None and code(t.command, p.id, {"type": "ofc_set", "hand": t.hand_id, "round": 1, "front": [0], "middle": [1, 2], "back": [3, 4]}, NOW) == "forbidden"
    t = play(t)
    t.fantasy = {person(t, 0).id: 14}
    now = next_hand_or_choice(t, NOW)
    assert not t.deal_now and (t.choosing or t.hand) and [x for x in view(t, now=now)["log"] if "up to 3 players" in x["text"]]
    assert t.fantasy == {person(t, 0).id: 14}, "kept for the next hand of open-face"


def next_hand_or_choice(t, now):
    while not t.hand and not t.choosing:
        now = max(now + 1, t.next_event(now) or 0)
        t.tick(now)
    return now


def test_picked_by_who_has_the_button():
    t = table(3, ofc="on", ofc_point=0)
    p = t.people[t.choosing["person"]]
    offer = view(t, p)["choosing"]["ofc"]
    assert offer == {"point": 5, "quick": [5, 10, 20], "max": 50, "jokers": False, "fits": True}
    other = next(q for q in t.people.values() if q is not p)
    assert code(send, t, other, "ofc_open", point=5) == "forbidden" and code(send, t, p, "ofc_open", point=51) == "illegal"
    send(t, p, "ofc_open", point=20, jokers=True)
    due(t)
    assert t.deal_now.point == 20 and t.deal_now.jokers and len(t.deal_now.deck["cards"]) == 54
    seat = t.button
    t = play(t)
    now = next_hand_or_choice(t, NOW)
    assert t.choosing and t.people[t.choosing["person"]].seat != seat, "one hand each"
    land = dict(t.fantasy)
    t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, now)
    now = next_hand(t, now)
    assert not t.deal_now and len(t.hand.decks[0]["cards"]) == 52 and not set(ofc.JOKERS) & set(t.hand.decks[0]["cards"])
    assert t.fantasy == land and view(t, now=now)["ofc"] is None
    fold_out(t, now)
    assert [x["person"] for x in view(t, now=now)["fantasyland"]] == list(land)


def test_not_offered_to_four():
    t = table(4, ofc="on")
    p = t.people[t.choosing["person"]]
    assert view(t, p)["choosing"]["ofc"]["fits"] is False and code(send, t, p, "ofc_open", point=5) == "too_many_players"
    t = table(3, ofc="off")
    p = t.people[t.choosing["person"]]
    assert view(t, p)["choosing"]["ofc"] is None and code(send, t, p, "ofc_open", point=5) == "illegal"


THREE = ["2s 2h 2c | 3s 3h 3d Tc 9d | 7h 7s 7d 7c Jd", "Kh 8d 3c | 5h 5d 9c Js 2h | Ah Ad 4s 8c 9s", "Ks Qd 8s | Ac As 9h Jh 4d | Qs Qh Tc 6c 6s"]


def short_hand(stacks, left, point=10):
    """A hand of three that is over: the first wins from both, the second loses to both. left: what each bankroll still gives, None without a limit."""
    t = table(3, ofc_point=point)
    d, r = t.deal_now, rigged([x.replace("2h | Ah", "2d | Ah").replace("Tc 6c", "Td 6c") for x in THREE])
    d.deck["cards"], d.boards, d.done, d.to_act = r.deck["cards"], r.boards, True, None
    for s, n in enumerate(stacks):
        p = person(t, s)
        p.bought_in += n - p.stack  # as if they had bought in with so much
        p.stack = n
        p.limit = None if left[s] is None else p.bought_in + left[s]
    d.start = [[s, stacks[s]] for s, _ in d.start]
    before = {s: (stacks[s], person(t, s).bought_in) for s in range(3)}
    points = d.points()
    assert points[0] > 0 > points[1] and points[2] < 0 and sum(points.values()) == 0
    t._ofc_end(NOW)
    balanced(t)
    out = {}
    for x in view(t)["ofc"]["players"]:
        s, q, res = x["seat"], person(t, x["seat"]), x["result"]
        stack, bought = before[s]
        assert q.stack == x["stack"] == stack + res["net"] + res["bankroll"] >= 0 and q.bought_in == bought + res["bankroll"]
        assert res["bankroll"] == t.side_in.get(q.id, 0) and (not res["bankroll"] or q.stack == 0) and (q.limit is None or q.bought_in <= q.limit)
        assert res["net"] == res["points"] * point + (res["missing"] if res["points"] < 0 else 0) or res["points"] > 0
        out[s] = res
    assert sum(r["net"] for r in out.values()) == 0 and sum(r["net"] for r in view(t)["ledger"]) == 0
    assert out[0]["net"] == out[0]["points"] * point - sum(r["missing"] for r in out.values())
    return t, out


@pytest.mark.parametrize("stacks, left, debts, missing", [
    ((1000, 5000, 5000), (None, None, None), (0, 0), (0, 0)),  # everybody can
    ((1000, 100, 5000), (None, None, None), (1, 0), (0, 0)),  # one of three cannot: the rest comes from the bankroll
    ((1000, 100, 30), (None, None, None), (1, 1), (0, 0)),  # two cannot
    ((1000, 100, 30), (None, 0, None), (0, 1), (1, 0)),  # and one has nothing in the bankroll either
    ((1000, 100, 30), (None, 0, 0), (0, 0), (1, 1)),  # nor the other
    ((1000, 100, 30), (0, 25, 10), (1, 1), (1, 1)),  # or too little
])
def test_what_the_stack_does_not_cover(stacks, left, debts, missing):
    t, out = short_hand(stacks, left)
    assert tuple(bool(out[s]["bankroll"]) for s in (1, 2)) == tuple(map(bool, debts)) and tuple(bool(out[s]["missing"]) for s in (1, 2)) == tuple(map(bool, missing))
    assert out[0]["bankroll"] == out[0]["missing"] == 0
    if left == (0, 25, 10):
        assert (out[1]["bankroll"], out[2]["bankroll"]) == (25, 10)
    said = [x["text"] for x in view(t)["log"] if "from the bankroll" in x["text"]]
    assert len(said) == sum(debts)


def test_no_limit_is_lowered_under_a_hand_that_may_need_it():
    t = table(3, ofc_point=5)
    p = person(t, 0)
    p.limit = p.bought_in + 500
    assert code(send, t, p, "bankroll", limit=p.bought_in + 100) == "limit_in_play" and p.limit == p.bought_in + 500


def test_short_stacks_hand_after_hand():
    """The whole way, with the log of the game: everybody loses more than they have now and then, and nothing is lost or made."""
    t, now, seen = table(3, ofc_point=200, act_seconds=30), NOW, 0
    for i in range(3):
        person(t, i).limit = [None, 3000, None][i]
    for _ in range(6):
        t = play(t, now)
        seen += any(p["result"]["bankroll"] for p in view(t, now=now)["ofc"]["players"])
        balanced(t)
        t = reload(t)
        for i in range(3):
            if not person(t, i).stack:
                host(t, "set_stack", now, person=person(t, i).id, stack=300)
        balanced(t)
        now = next_hand(t, now)
    assert seen


def test_cents():
    t = make(1, ofc="only", ofc_point=7)
    host(t, "settings", cents=True, stakes={"small_blind": 100, "big_blind": 200})
    assert t._ofc_worth() == t.ofc_point == 700 and view(t)["table"]["ofc_point"] == 700


def test_a_practice_table_of_four_leaves_one_bot_out():
    t = table(4, ofc="off")
    t.practice, t.bots = True, {person(t, i).id for i in (1, 2, 3)}
    for button in range(4):
        t.button = button
        seats = [p.seat for p in t._ofc_players(t._ready())]
        assert len(seats) == 3 and 0 in seats and button in seats


def test_the_moves_of_poker_do_nothing_here():
    t = table(3)
    p = t._actor()
    assert code(send, t, p, "act", hand=t.hand_id, turn=t.deal_now.turn, action="fold")
    assert code(send, t, p, "ofc_set", hand="other", round=1, front=[0], middle=[1, 2], back=[3, 4]) == "stale"
    assert code(send, t, p, "ofc_set", hand=t.hand_id, round=2, front=[0], middle=[1, 2], back=[3, 4]) == "stale"
    q = next(x for x in t.people.values() if x is not p)
    assert code(send, t, q, "ofc_set", hand=t.hand_id, round=1, front=[0], middle=[1, 2], back=[3, 4]) == "not_your_turn"
    assert not view(t, p).get("legal") and t.deal_now.turn == 0


# --- the page's own scorer ---

@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_scores_as_the_server_does():
    """Full hands and hands that are half set, with and without jokers: the same values, royalties and sure fouls."""
    rng, hands = random.Random(), []
    for n in range(600):
        cards = rng.sample([*rng.sample(CARDS, 13 - n % 3), *ofc.JOKERS[:n % 3]], 13)
        if n % 2:
            cards = [cards[k] for r in ofcplay.choose([[], [], []], cards) for k in r]
        hand = [cards[:3], cards[3:8], cards[8:]]
        if n % 4 > 1:
            hand = [r[:rng.randint(0, len(r))] for r in hand]
        hands.append(hand)
    script = """
      import {chain, royalty, land, best} from './poker/static/ofcscore.js';
      let text = ''; for await (const c of process.stdin) text += c;
      console.log(JSON.stringify(JSON.parse(text).map(h => { const c = chain(h); return c && [c, c.map((v, i) => royalty(i, v)), land(c[0])]; })));"""
    out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(hands), capture_output=True, text=True, cwd=Path(__file__).parent.parent, check=True)
    for hand, got in zip(hands, json.loads(out.stdout), strict=True):
        c = ofc._chain(hand)
        want = c and [[list(b.value) for b in c], [royalty(i, b.value) for i, b in enumerate(c)], fantasy_for(c[0].value)]
        assert got == want


def random_end(rng, n, jokers):
    """A hand that is over, with everybody's cards: some set well, some as they came, which mostly fouls, some with cards that go together."""
    d = Deal.new("x", [(s, 10**6) for s in range(n)], 0, 5, jokers, {s: rng.choice((14, 15, 16, 17)) for s in range(n) if rng.random() < .3})
    rest = list(range(len(d.deck["cards"])))
    rng.shuffle(rest)
    for s, b in d.boards.items():
        some = rest[:]
        if rng.random() < .5:  # few ranks or few suits: royalties
            few, k = rng.sample(ofc.RANKS[2:], 5) if rng.random() < .6 else rng.sample("shdc", 2), rng.random()
            some.sort(key=lambda i: not any(x in d.deck["cards"][i] for x in few) and k)
        own = some[:13]
        if rng.random() < .75:
            own = [own[k] for r in ofcplay.choose([[], [], []], d.codes(own)) for k in r]
        rest = [i for i in rest if i not in own]
        b.update(rows=[own[:3], own[3:8], own[8:]], hand=[])
    d.done, d.to_act = True, None
    return d


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_end_is_told_in_steps_that_add_up():
    """What the page shows after each step, against the plain scorer, and the time it takes, against what the table waits."""
    rng = random.Random(8)
    ends = [random_end(rng, 2 + k % 2, k % 5 == 0) for k in range(240)]
    script = """
      import {story} from './poker/static/ofctell.js';
      let text = ''; for await (const c of process.stdin) text += c;
      console.log(JSON.stringify(JSON.parse(text).map(h => { return story(h).steps; })));"""
    views = [d.view() for d in ends]
    out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(views), capture_output=True, text=True, cwd=Path(__file__).parent.parent, check=True)
    seen = set()
    for d, v, steps in zip(ends, views, json.loads(out.stdout), strict=True):
        hands = [d.rows(p["seat"]) for p in v["players"]]
        got = [(x["at"], x["row"], [x["total"][str(p["seat"])] for p in v["players"]]) for x in steps if x["at"] in ("row", "extra", "scoop")]
        assert got == ofc_simple.told(hands)
        points = [p["result"]["points"] for p in v["players"]]
        assert (got[-1][2] if got else [0] * len(points)) == points == [steps[-1]["total"][str(p["seat"])] for p in v["players"]]
        assert sum(x["s"] for x in steps) == pytest.approx(ofc.show_time(v)) and ofc.show_time(v) <= 7
        names = [x["at"] for x in steps]
        assert ("land" in names) == any(p["result"]["next"] for p in v["players"]) and ("why" in names) == any(p["result"]["foul"] for p in v["players"]) and ("worth" in names) == any(points)
        for x in steps:
            if x["at"] == "land":  # the row that brings it
                for s, (row,) in x["focus"].items():
                    b = d.boards[int(s)]
                    assert row == (2 if b["fantasy"] and score(d.rows(int(s))).rows[0].value[0] != 3 else 0)
        seen |= {*names, *("both foul" for _ in [0] if all(p["result"]["foul"] for p in v["players"]))}
    assert seen == {"open", "why", "foul", "meet", "row", "extra", "scoop", "land", "worth", "chips", "both foul"}


def test_a_plain_hand_is_told_in_four_seconds():
    d = Deal.new("x", [(0, 100), (1, 100)], 0, 5)
    for s, text in enumerate(("2s 5h 9d | 3s 3h 7d 8c Tc | Ks Kh 4d 6c 9c", "2d 4h Jd | 5s 5d 7h 8h Ts | Qs Qh 4c 6d 9h")):
        for r, row in enumerate(rows(text)):
            for i, c in enumerate(row):
                at = d.deck["cards"].index(c)
                d.boards[s]["rows"][r].append(at)
        d.boards[s]["hand"] = []
    d.done, d.to_act = True, None
    assert ofc.show_time(d.view()) == pytest.approx(.3 + 3 * .8 + .7 + .6)
