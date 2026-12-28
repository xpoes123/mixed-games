"""What a hand meant for each player (poker/static/ending.js), run in node on hands of the real table."""
import json
import random
import shutil

import pytest

from poker.games import DOUBLE, ONCE, READY  # ONCE: those on the square, which have no second board either
from test_review import STATIC, node
from test_table import NOW, all_pass, host, make, move

pytestmark = [pytest.mark.skipif(not shutil.which("node"), reason="needs node"), pytest.mark.filterwarnings("ignore::UserWarning")]


def played(game, seed, twice, double=False):
    """A random hand with stacks of different sizes: (its view, what each seat won or lost)."""
    rnd = random.Random(f"{game} {seed}")
    random.seed(seed)
    t, now = make(4, games=[game], run_twice="ask" if twice else "off", double=double), NOW
    for p in t.people.values():
        p.stack = rnd.choice([150, 400, 1000, 1000])
    had = {p.seat: p.stack for p in t.people.values()}
    host(t, "start")
    while t.hand:
        if t.asked:
            for pid in list(t.asked):
                t.command(pid, {"type": "run_twice", "yes": True}, now)
        elif t.hand.waiting == "bids":
            for seat in t.hand.unsaid():
                t.command(t.dealt[seat], {"type": "bid", "hand": t.hand_id, "amount": rnd.choice([0, rnd.randint(0, t.hand.may_bid(seat)), t.hand.may_bid(seat)])}, now)
        elif t.hand.waiting:
            now = t.next_event(now)
            t.tick(now)
        elif not all_pass(t, now, rnd):
            q = t.hand.legal()
            if q.get("take"):
                move(t, "take", now, cards=[rnd.choice(q["take"])])
            elif q.get("pick"):
                move(t, q["pick"]["do"], now, cards=t.hand.usual_pick())
            elif q["draw"]:
                move(t, "draw", now, cards=[])
            elif q["raise"] and rnd.random() < .3:
                move(t, q["raise"]["kind"], now, amount=rnd.choice([q["raise"]["min"], q["raise"]["max"]]))
            elif q["call"]:
                move(t, "fold" if rnd.random() < .15 else "call", now)
            else:
                move(t, "check", now)
    return t.history[-1], {p.seat: p.stack - had[p.seat] for p in t.people.values()}


@pytest.mark.parametrize("game", READY)
def test_won_and_lost_is_what_the_stacks_say(game):
    hands = [played(game, seed, twice) for seed in range(12) for twice in ({False} | ({True} if game not in ONCE else set()))]
    got = node(f"""import {{ nets }} from "{STATIC}/ending.js"; import {{ readFileSync }} from "node:fs";
    console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(nets)))""", [{"log": h["log"], "wins": h["wins"]} for h, _ in hands])
    for net, (h, want) in zip(got, hands):
        assert {int(s): n for s, n in net.items()} == {s: n for s, n in want.items() if str(s) in net}
        assert all(n == 0 for s, n in want.items() if str(s) not in net) and sum(net.values()) == 0


@pytest.mark.parametrize("game", [g for g in READY if g in DOUBLE])
def test_won_and_lost_and_the_parts_on_two_boards(game):
    hands = [h for h in (played(game, seed, False, True) for seed in range(16)) if any(w["hand"] for w in h[0]["wins"])]
    assert len(hands) > 3 and all(h["double"] and len(h["boards"]) == 2 for h, _ in hands)
    parts = {h["half"]: 1 for x, _ in hands for h in x["wins"]}
    names = [1, 2] if None in parts else [n for n in ("omaha", "draw", "points", "few", "bacc", "blackjack", "holdem") if n in parts]
    rows = [{"log": h["log"], "wins": h["wins"], "pots": h["pots"]} for h, _ in hands]
    got = node(f"""import {{ nets, partsWon }} from "{STATIC}/ending.js"; import {{ readFileSync }} from "node:fs";
    console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((h) => [nets(h), [0, 1, 2, 3].map((s) => partsWon(h.wins, s, {json.dumps(names)}))])))""", rows)
    for (net, won), (h, want) in zip(got, hands):
        assert {int(s): n for s, n in net.items()} == {s: n for s, n in want.items() if str(s) in net}
        if len({w["pot"] for w in h["wins"]}) > 1:
            continue  # each counts only the pots they could win
        assert all(abs(sum(x) - 1) < .001 for x in zip(*won)), "every part goes to somebody, once"
        for seat, x in enumerate(won):  # worth what they got, but for the odd chips
            assert abs(sum(x) / len(names) * sum(w["amount"] for w in h["wins"]) - sum(w["amount"] for w in h["wins"] if w["seat"] == seat)) <= 4 * len(h["wins"])


def test_parts_of_a_pot():
    w = lambda seat, half, amount, pot=0, run=None: {"seat": seat, "half": half, "amount": amount, "pot": pot, **({"run": run} if run else {})}  # noqa: E731
    three = ["omaha", "draw", "bacc"]
    cases = [
        ([w(0, "omaha", 100), w(0, "draw", 50), w(1, "draw", 50), w(1, "bacc", 100)], 0, three, None, [1, .5, 0], "1½"),
        ([w(0, "omaha", 100), w(0, "draw", 100), w(0, "bacc", 100)], 0, three, None, [1, 1, 1], "3"),
        ([w(1, "omaha", 100), w(1, "draw", 100)], 1, three, None, [1, 1, 1], "3"),  # all bust: the first part takes it
        ([w(0, None, 100, run=1), w(1, None, 100, run=2)], 1, [1, 2], None, [0, 1], "1"),
        ([w(0, None, 100, run=1), w(1, None, 34, run=2), w(2, None, 33, run=2), w(0, None, 33, run=2)], 1, [1, 2], None, [0, .333333], ""),
        # A side pot that seat 0 was not in does not count for it.
        ([w(0, "omaha", 50), w(0, "draw", 50), w(1, "omaha", 200, 1), w(1, "draw", 200, 1)], 0, three[:2], [{"seats": [0, 1]}, {"seats": [1, 2]}], [1, 1], "2"),
    ]
    got = node(f"""import {{ countOf, partsWon }} from "{STATIC}/ending.js"; import {{ readFileSync }} from "node:fs";
    console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([wins, seat, parts, pots]) => {{ const L = partsWon(wins, seat, parts, pots); return [L, countOf(L)]; }})))""", [c[:4] for c in cases])
    for (won, count), c in zip(got, cases):
        assert won == c[4] and count == c[5], c
