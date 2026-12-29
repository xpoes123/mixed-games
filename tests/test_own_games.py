"""Games that people put together: any recipe is played at a real table by bots, and everything about it is checked from outside.
The suite takes a few recipes, others in each run. tools/check_recipes.py goes through all of them, with the same functions."""
import itertools
import json
import os
import random

import pytest

from poker import bots, handfile
from poker import recipes as mix
from poker.games import game as game_of
from poker.table import Clock, Table
from test_engine_playouts import lines, paid_from_log, rank5, rows_of_three
from test_handfile import node, plain, record
from test_privacy_hands import Referee, differing
from test_review import STATIC
from test_run_twice import layers, share
from test_split_games import blackjack, live_boards, points
from test_table import NOW, host, make

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
SAMPLE = int(os.environ.get("SAMPLE", 12))
MOST_STEPS = 400  # of a hand: anything above would never end


# ---- the rules once more, without PokerKit and poker/hands.py

def threes(r, board):
    """The board cards that can be played with two of your own."""
    return lines(board) if r.side == 3 and len(board) == 9 else rows_of_three(board) if r.side == 4 and len(board) == 16 else itertools.combinations(board, 3)


def low8(five):
    """How good a low of eight or better is, None if it is none: five different ranks up to 8, the ace is 1, straights and flushes do not count."""
    ranks = sorted({"A23456789TJQK".index(c[0]) + 1 for c in five}, reverse=True)
    return [-x for x in ranks] if len(ranks) == 5 and ranks[0] <= 8 else None


def scores(r, hole, board):
    """The worth of each part, in the order of r.parts. None: bust. `hole`: after the split the two for Hold'em are first."""
    two, rest = hole[:r.cut], hole[r.cut:]
    if r.parts[0] == "holdem":  # Hold'em cards
        return [max(rank5([*hole, *t]) for t in threes(r, board)) if r.side else max(map(rank5, itertools.combinations([*hole, *board], 5)))]
    made = [(rank5([*pair, *t]), pair) for pair in itertools.combinations(rest, 2) for t in threes(r, board)]
    top = max(v for v, _ in made)
    left = [[c for c in rest if c not in pair] for pair in {pair for v, pair in made if v == top}]
    side = {"omaha": lambda: top, "holdem": lambda: max(rank5([*two, *t]) for t in threes(r, board)) if r.side else max(map(rank5, itertools.combinations([*two, *board], 5))),
            "five": lambda: max(map(rank5, itertools.combinations(rest, 5))), "bacc": lambda: max(points(x) % 10 for x in left), "low": lambda: max((v for pair in itertools.combinations(rest, 2) for t in threes(r, board) if (v := low8([*pair, *t]))), default=None),
            "most": lambda: points(rest), "fewest": lambda: -points(rest),
            "jack": lambda: max((v for v in map(blackjack, left) if v is not None), default=None)}
    return [side[p]() for p in r.parts]


def payout(r, ring, paid, bids, folded, hole, runs):
    """{(run, pot, seat): chips}. `runs`: {None: board} or {1: board, 2: board}. Odd chips go to the first board, the first parts, and left of the button."""
    out, top = {}, sorted(paid.values())[-2]  # what nobody matched goes back
    pots, live = [list(x) for x in layers(ring, {s: min(x, top) for s, x in paid.items()}, folded)], [s for s in ring if s not in folded]
    if pots and pots[0][1] == live:  # bids lie in the main pot, whatever the others put in
        pots[0][0] += bids
    elif bids:
        pots.insert(0, [bids, live])
    for n, (amount, able) in enumerate(pots):
        for run, part in zip(runs, [amount] if len(runs) == 1 else [(amount + 1) // 2, amount // 2]):
            worth, won = {s: scores(r, hole[s], runs[run]) for s in able}, []
            for k in range(many := len(r.parts)):
                best = max((h[k] for h in worth.values() if h[k] is not None), default=None)
                chips, winners = (part + many - 1 - k) // many, [s for s in able if best is not None and worth[s][k] == best]
                if not winners:
                    won[0][1] += chips
                elif won and won[-1][0] == winners:  # the same players again: as one part
                    won[-1][1] += chips
                else:
                    won.append([winners, chips])
            for winners, chips in won:
                for s, x in share(chips, winners).items():
                    out[run, n, s] = out.get((run, n, s), 0) + x
    return {k: x for k, x in out.items() if x}


def as_paid(wins):
    out = {}
    for w in wins:
        out[w.get("run"), w["pot"], w["seat"]] = out.get((w.get("run"), w["pot"], w["seat"]), 0) + w["amount"]
    return out


# ---- a table of bots

def play(key, players, seed, hands=1):
    """Hands of one game. Gives back what is compared with the page's own reader afterwards: (records with their files, spots where everybody is all in)."""
    rng, r, g = random.Random(f"{key} {players} {seed}"), mix.of(key), game_of(key)
    ref, records, spots = Referee(), [], []
    with pytest.MonkeyPatch.context() as patch:
        ref.watch(patch)
        t = make(players, clock=Clock(), games=[key], run_twice="ask", double=g.double and rng.random() < .5, names={key: "Ours"} if not mix.MIX["names"].get(key) else {})
        for p in list(t.people.values())[1:]:
            host(t, "set_stack", person=p.id, stack=rng.choice([60, 300, 1000]))
        total, now, done = sum(p.stack for p in t.people.values()), NOW, 0
        host(t, "start")
        while done < hands:
            assert t.hand and t.hand.game == key
            ring, start = list(t.hand.seats), {p.seat: p.stack for p in t.people.values() if p.seat in t.hand.seats}
            hand, hid, spot, wild = t.hand, t.hand.id, None, rng.random() < .25
            for step in range(MOST_STEPS):
                states = look(ref, t, now)
                view = t.hand.view(None) if t.hand else states[0]["hand"]
                if view["hand"] != hid or view["done"]:
                    break
                hand = t.hand
                if hand.to_act is None and len(live := [p for p in view["players"] if not p["folded"]]) > 1 and all(p["shown"] for p in live) and not spot:
                    spot = view
                if rng.random() < .04:  # the server is restarted in the middle of it
                    t, was = Table.load(*json.loads(json.dumps(t.dump())), t.clock, now), t
                    assert t.hand.dump() == was.hand.dump() and [t.hand.view(s) for s in ring] == [was.hand.view(s) for s in ring]
                    for p in t.people.values():
                        t.set_online(p.id, True, now)
                    continue
                moved = False
                for pid in [st["you"]["id"] for st in states]:
                    if t.hand and t.hand.id == hid and (m := answer(plain(t.view_for(pid, now)), rng, wild)):
                        t.command(pid, m, now)
                        look(ref, t, now)
                        moved = True
                if not moved:
                    now += .5
                    t.tick(now)
            else:
                raise AssertionError(f"no end after {MOST_STEPS} steps")
            done += 1
            check_end(r, g, hand, ring, start, records)
            if spot:
                spots.append(spot)
            assert sum(p.stack for p in t.people.values()) + sum(t.aside.values()) == total
            while done < hands and not t.hand:
                for p in t.people.values():
                    if p.stack < 20:
                        total += 500 - p.stack
                        host(t, "set_stack", now=now, person=p.id, stack=500)
                now += 1
                t.tick(now)
    return records, spots


def answer(st, rng, wild=False):
    """What a bot sends for this state, None when it has nothing to say. `wild`: everybody goes all in."""
    at = {"hand": st["hand"]["hand"]}
    if (b := st.get("bid")) and b["yours"] is None:
        return {"type": "bid", **at, "amount": rng.choice([0, b["most"], rng.randint(0, b["most"])])}
    if st["run_twice"] and st["run_twice"].get("yours", 0) is None:
        return {"type": "run_twice", "turn_id": st["turn_id"], "yes": rng.random() < .9}
    if wild and "legal" in st and (st["legal"].get("raise") or st["legal"].get("call")):
        most = st["legal"]["raise"]
        return {"type": "act", **at, "turn": st["hand"]["turn"], **({"action": most["kind"], "amount": most["max"]} if most else {"action": "call"})}
    return {"type": "act", **at, "turn": st["hand"]["turn"], **bots.decide(st, rng)} if "legal" in st else None


def look(ref, t, now):
    """What everybody and a watcher is sent, past the referee."""
    sent = {"type": "state", "version": 1, "now": 1, "boot": "b", "release": "r"}  # what the server puts to it
    states = [plain(sent | t.view_for(p.id, now)) for p in list(t.people.values())]
    for st in states:
        ref.check_frame(json.dumps(st), st["you"]["seat"])
    out = plain(t.public_view(now))
    rows = [{k: v for k, v in line.items() if k != "side"} for line in t._ledger()]
    ref.check_frame(json.dumps({**sent, **out, "ledger": rows, "payments": t._payments_view(), "you": {"id": "w", "name": "Wim", "watching": True, "can": [], "asked": None, "wait": None, "back": None}}), None)
    return states


def check_end(r, g, hand, ring, start, records):
    view = hand.view(None)
    order = sorted(ring, key=lambda s: (s <= view["button"], s))  # from the left of the button
    assert sum(hand.stacks().values()) == sum(start.values()) and sum(w["amount"] for w in view["wins"]) == view["pot"]
    folded = {p["seat"] for p in view["players"] if p["folded"]}
    if len(folded) < len(ring) - 1:
        bids = sum(e["amount"] for e in view["log"] if e["type"] == "bid")
        hole = {s: [c for c, _ in hand.held[i]] for i, s in enumerate(hand.seats)}
        assert all(len(b) == g.board for b in view.get("boards", [view["board"]]))
        paid = paid_from_log(view["log"], ring)
        got, want = as_paid(view["wins"]), payout(r, order, paid, bids, folded, hole, live_boards(view))
        assert got == want, f"not the ones who should win: {set(got.items()) ^ set(want.items())}"
    me = random.Random(hand.id).choice([None, *ring])
    obj = handfile.dump_hand(hand, me)
    again = handfile.compile_hand(json.loads(handfile.dumps(obj)))
    assert again.hand == obj and again.steps[-1]["stacks"] == hand.stacks()
    records.append((record(hand, start, me) | {"name": hand.name}, plain(obj), plain(again.steps), handfile.dumps(obj)))


def check_page(played):
    """The page's reader makes the same file of what it saw, and its chances add up to all of every pot."""
    records, spots = [x for got, _ in played for x in got], [x for _, got in played for x in got]
    answers = node("return data.map((r) => run(() => { const x = h.fromRecord(r); return [x, h.steps(x), h.stringify(x), h.parse(h.stringify(x)).errors]; }));", [x[0] for x in records])
    for (rec, *want), js in zip(records, answers):
        assert js == [*want, []], f"{rec['game']}: the page reads the hand in another way{differing(js, [*want, []]) if type(js) is list else js}"
    body = """const { chances, refused } = await import(new URL("chances.js", FROM)), { gameOf } = await import(new URL("recipes.js", FROM));
        let n = 0; performance.now = () => n += 3; // a moment for each, so that a preflop all in is a sample
        const out = [];
        for (const v of data) { const g = gameOf(v.game), live = v.players.filter((p) => !p.folded);
          out.push(await chances(g.side ? [g.side === 4 ? "line4" : "line", ...(g.split || []).slice(1)] : g.split, live.map((p) => p.cards.map((c) => c.card)), v.board.map((c) => c.card), refused(v.log), undefined, undefined,
            v.dice ? { left: 2 - v.dice.thrown.length, out: v.dice.out } : null)); }
        return out;""".replace("FROM", json.dumps(STATIC.as_uri() + "/"))
    for v, got in zip(spots, node("return (async () => {" + body + "})();", spots)):
        assert len(got) == sum(not p["folded"] for p in v["players"]) and all(x >= 0 for x in got) and abs(sum(got) - 1) < 1e-9, f"{v['game']}: chances {got}"


def sizes(key):
    return sorted({2, min(6, game_of(key).seats)})


def test_any_recipe_at_a_table():
    keys = random.sample([mix.key_of(r) for r in mix.every()], SAMPLE)  # others in each run: conftest.py
    check_page([play(key, n, 0) for key in keys for n in sizes(key)])


def test_low_part_at_a_table():
    """Few recipes have the low: the sample above rarely meets one."""
    keys = [mix.key_of(r) for r in mix.every() if "low" in r.parts]
    check_page([play(key, n, 0) for key in random.sample(keys, 3) for n in sizes(key)])
