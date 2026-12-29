"""How much action a game makes: bots of several characters play it, and what a table would feel is counted.

  tools/action.py                              every game with a name
  tools/action.py nlhe plo o5-9-draw-five      these; any key of poker/recipes.py
  tools/action.py --deals 60 --stack 100 --workers 4 --json out.json

Each deal is played once for every seat with the characters moved on by one, so that luck with the cards falls on all of them alike. The numbers after +- are where the true
one lies 19 times of 20, counted by deals."""
import argparse
import json
import multiprocessing
import os
import random
import sys
import time
from collections import Counter, defaultdict
from math import sqrt
from pathlib import Path
from statistics import mean, median, stdev

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import playstats  # noqa: E402
from poker import bots, odds, recipes  # noqa: E402
from poker.engine import CARDS, Hand  # noqa: E402
from poker.games import READY, Stakes, game  # noqa: E402

BIG = 10
BETTER = {bots.SOLID.name, bots.REGULAR.name}
SECONDS = {"free": 4.1, "price": 3.7, "big": 3.9, "pick": 6.5, "hand": 19.0}  # people's own times, see people.json. "hand": the deal, the showdown, choosing the next game


def deck(rng) -> dict:
    return {"cards": rng.sample(CARDS, 52), "salts": [f"{rng.getrandbits(128):032x}" for _ in range(52)], "order": rng.sample(range(52), 52)}


def seat_view(hand, seat) -> dict:
    """What decide() asks of a state. The hand's part is the same call that a real table makes for that seat."""
    return {"hand": hand.view(seat), "legal": hand.legal(seat), "you": {"seat": seat}, "table": {"stakes": {"small_blind": BIG // 2, "big_blind": BIG}}}


def play(hand, who, rng, tell=None) -> dict:
    """To the end. `who`: seat -> character. Returns what happened on the way that the log does not say."""
    waits, streets, took = Counter(), [], []
    def look():
        """Who would win how much if it were dealt out now, when a street with bets begins."""
        name, s = hand.rules["streets"][hand.street][0], hand.state
        if name in playstats.BET_STREETS and (not streets or streets[-1][0] != name) and not hand.done and not (hand.auction and hand.auction["phase"] != "over"):
            inside = [i for i in s.player_indices if s.statuses[i]]
            boards = [[odds.card(repr(c)) for c in s.whole_board(k)] for k in s.board_indices]
            hands = [[odds.card(c) for c, _ in hand.held[i]] for i in inside]
            r, table = hand.kind.recipe, odds.showdown(hand.kind.recipe)
            if r.cut and not hand.split:
                hands = [table.split(h) for h in hands]
            if len(inside) > 1 and all(len(h) == len(hands[0]) for h in hands):
                got = odds.shares(r, hands, boards, rng, s.out, len(hand.dice) - hand.thrown, n=40)
                streets.append((name, dict(zip((hand.seats[i] for i in inside), got))))
    while not hand.done:
        look()
        if hand.waiting == "bids":
            for seat in hand.unsaid():
                state = seat_view(hand, seat) | {"bid": {"most": hand.may_bid(seat)}, "you": {"seat": seat, "id": seat}, "people": [{"id": seat, "name": ""}]}
                hand.bid(seat, bid(state, rng, who[seat]))
            hand.close_bids()
            continue
        if hand.waiting:
            hand.deal_next()
            continue
        seat = hand.to_act if hand.to_act is not None else hand.to_pass[0]
        state, start = seat_view(hand, seat), time.process_time()
        move = bots.decide(state, rng, who[seat])
        took.append(time.process_time() - start)
        legal, pot = state["legal"], state["hand"]["pot"]
        call = legal["call"] or 0
        waits["pick" if not (legal["fold"] or legal["check"] or call) else "free" if not call else "big" if call >= 10 * BIG and call >= pot / 3 else "price"] += 1
        if tell:
            tell(state, seat, move)
        hand.act(seat, move["action"], move.get("amount"), move.get("cards"), move.get("open", move.get("keep")))
    return {"waits": waits, "streets": streets, "took": took}


def bid(state, rng, who):
    real = bots._who
    bots._who = lambda _: who
    try:
        return bots.bid(state, rng)
    finally:
        bots._who = real


def cast(players, rng):
    """Characters for a table: at least one better player and one who is not, as far as there is room."""
    while True:
        who = rng.sample([*bots.CHARACTERS, bots.WHO["Felix"]], players)
        if 0 < sum(w.name in BETTER for w in who) < players:
            return who


def one_deal(job):
    key, players, stack, seed, bomb = job
    rng = random.Random(f"{key} {players} {stack} {seed}")
    cards, who, out = deck(rng), cast(players, rng), []
    dice = [{"n": rng.randint(1, 6), "salt": f"{rng.getrandbits(128):032x}"} for _ in range(game(key).dice)]
    for turn in range(players):
        seats = {s: who[(s + turn) % players] for s in range(players)}
        hand = Hand(f"{seed} {turn}", key, [(s, stack * BIG) for s in range(players)], 0, Stakes(), [{k: list(v) for k, v in cards.items()}], False, bomb=bomb * BIG if bomb else None, dice=dice)
        way = play(hand, seats, rng)
        end, log = hand.stacks(), hand.log
        counted = playstats.count({"big": BIG, "bomb": bomb, "start": dict(hand.start), "log": log})
        won = Counter()
        for w in hand.wins:
            won[w["seat"]] += w["amount"]
        down = counted[0]["showdowns"]
        lead = [max(got, key=got.get) for _, got in way["streets"]] + ([max(won, key=won.get)] if down else [])
        close = [sorted(got.values())[-2] / max(got.values()) for name, got in way["streets"][1:]]
        out.append({"c": counted[0], "lists": dict(counted[1]), "net": {seats[s].name: (end[s] - stack * BIG) / BIG for s in seats}, "waits": way["waits"], "took": way["took"],
                    "scoop": down and len(won) == 1, "changes": sum(a != b for a, b in zip(lead, lead[1:])) if down else None, "close": mean(close) if close else None,
                    "own": {seats[s].name: dict(o) for s, o in counted[2].items()}})
    return key, players, out


def spread(by_deal):
    """(mean, +-) of one number for each deal."""
    x = [v for v in by_deal if v is not None]
    return (round(mean(x), 3), round(1.96 * stdev(x) / sqrt(len(x)), 3)) if len(x) > 1 else (round(mean(x), 3) if x else 0, None)


def table(deals) -> dict:
    """The line of one game with so many players."""
    hands = [h for d in deals for h in d]
    def per(f):
        return spread([mean(v) if (v := [x for h in d if (x := f(h)) is not None]) else None for d in deals])
    pots = [h["lists"]["pot"][0] for h in hands]
    hour = [3600 / (SECONDS["hand"] + sum(SECONDS[k] * n for k, n in h["waits"].items())) for h in hands]
    edge = [sum(v for h in d for k, v in h["net"].items() if k in BETTER) / max(1, sum(k in BETTER for h in d for k in h["net"])) for d in deals]
    luck = stdev([v for h in hands for v in h["net"].values()])
    e, half = spread(edge)
    total = playstats.fresh()
    for h in hands:
        playstats.add(total, (h["c"], h["lists"]))
    kinds = defaultdict(Counter)
    for h in hands:
        for k, o in h["own"].items():
            kinds[k].update(o)
            kinds[k]["net"] += h["net"][k]
    row = {"hands": len(hands), "deals": len(deals), "flop": per(lambda h: h["c"]["seen"] / h["c"]["dealt"]), "seen": per(lambda h: h["c"]["seen"]), "pot": per(lambda h: h["lists"]["pot"][0]), "pot_median": round(median(pots), 1),
           "all_in": per(lambda h: h["c"]["all_ins"]), "showdown": per(lambda h: h["c"]["showdowns"]), "scoop": per(lambda h: float(h["scoop"]) if h["c"]["showdowns"] else None),
           "changes": per(lambda h: h["changes"]), "close": per(lambda h: h["close"]), "hands_an_hour": round(3600 / mean(3600 / x for x in hour)), "edge": (e, half), "luck": round(luck, 1),
           "ms": round(1000 * mean(t for h in hands for t in h["took"]), 1), "ms_worst": round(1000 * max(t for h in hands for t in h["took"]), 1),
           "stats": playstats.say(total), "kinds": {k: {**{x: round(o[x] / max(1, o[y]), 3) for x, y in (("enter", "had"), ("opens", "open_chances"), ("bets", "bet_chances"), ("down", "hands"))},
                                                        "folds": round(o["faced_fold"] / max(1, o["faced_fold"] + o["faced_call"] + o["faced_raise"]), 3), "net": round(o["net"] / o["hands"], 2), "hands": o["hands"]} for k, o in kinds.items()}}
    return row


def score(row, yard) -> tuple[float, float]:
    """See SCORE. `yard`: the line of Hold'em with as many players and the same stacks."""
    parts = {"chips": (row["pot"], yard["pot"]), "seen": (row["seen"], yard["seen"]), "changes": (row["changes"], yard["changes"]), "close": (row["close"], yard["close"])}
    total = err = 0
    for name, weight in WEIGHTS.items():
        if name == "speed":
            total += weight * row["hands_an_hour"] / yard["hands_an_hour"]
            continue
        (x, dx), (y, _) = parts[name]
        x = min(x / max(y, .01), 4) if name != "chips" else min(sqrt(x / max(y, .01)), 4)
        total += weight * x
        err += (weight * x * (dx or 0) / max(parts[name][0][0], .01) * (.5 if name == "chips" else 1)) ** 2
    return round(100 * total), round(100 * sqrt(err))


WEIGHTS = {"chips": .35, "seen": .2, "changes": .2, "close": .15, "speed": .1}
SCORE = """Hold'em with as many players and equal stacks is 100. More than a third of the score is how big the pots get (the square root of the average, so that a pot four times as big counts double),
a fifth each how many see the first board cards and how often somebody else takes the lead from street to street in hands that are shown down, the rest how close the second hand is behind the first (15 %) and
how many hands there are in an hour (10 %). Games closer to each other than their +- are equal. It says how much happens, not how much fun it is, and it comes from bots."""


def line(key, players, row, points=None):
    def pm(x, k=1, digits=0):
        return f"{x[0] * k:.{digits}f}" + (f"±{x[1] * k:.{digits}f}" if x[1] is not None else "")
    return (f"{key:<26} {players}p score {f'{points[0]}±{points[1]}' if points else '-':>8} flop {pm(row['flop'], 100):>6}% pot {pm(row['pot']):>7} med {row['pot_median']:>5} all-in {pm(row['all_in'], 100):>6}% showdown {pm(row['showdown'], 100):>6}% "
            f"scoop {pm(row['scoop'], 100):>6}% lead {pm(row['changes'], 1, 2):>9} close {pm(row['close'], 100):>5}% {row['hands_an_hour']:>3}/h edge {pm(row['edge'], 1, 1):>9} luck {row['luck']:>5} {row['ms']}ms (worst {row['ms_worst']})")


def names(key):
    return game(key).rules["name"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("games", nargs="*")
    p.add_argument("--deals", type=int, default=60)
    p.add_argument("--players", type=int, nargs="+", default=[3, 6])
    p.add_argument("--stack", type=int, default=100, help="in big blinds")
    p.add_argument("--bomb", type=int, help="every hand a bomb pot of so many big blinds")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--json")
    a = p.parse_args()
    os.nice(max(0, 15 - os.nice(0)))
    keys = list(dict.fromkeys(["nlhe", *(a.games or READY)]))
    jobs = [(k, n, a.stack, seed, a.bomb) for k in keys for n in a.players if n <= game(k).seats for seed in range(a.deals)]
    got = defaultdict(list)
    with multiprocessing.get_context("spawn").Pool(a.workers) as pool:
        for key, players, out in pool.imap_unordered(one_deal, jobs, chunksize=4):
            got[key, players].append(out)
    rows = {k: table(v) for k, v in got.items()}
    for (key, players), row in sorted(rows.items(), key=lambda x: (x[0][1], -score(x[1], rows["nlhe", x[0][1]])[0])):
        row["score"] = score(row, rows["nlhe", players])
        print(line(key, players, row, row["score"]))
    if a.json:
        Path(a.json).write_text(json.dumps({"stack": a.stack, "bomb": a.bomb, "score": SCORE, "games": [{"key": k, "name": names(k), "players": n, **row} for (k, n), row in rows.items()]}, indent=1))
