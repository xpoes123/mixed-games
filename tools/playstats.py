"""How a table plays, counted from what everybody saw: chips, folds, bets, times. Never a card, a name or a table.

  ssh SERVER python3 - /var/lib/poker/gamelog.db < tools/playstats.py     the people, from the game log (opened read only)

Prints JSON with totals only: per game, and per kind of player when at least two people are of that kind. Tables with a bot's name at them are left out,
and tables whose players answer faster than people can. tools/action.py counts the bots with the same functions, so the two can be laid side by side.
Needs nothing but Python, because it is sent to the server as it is."""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from math import sqrt
from statistics import mean, median

BOTS = {"Ada", "Bruno", "Cleo", "Dmitri", "Esme", "Felix"}
BET_STREETS = ("preflop", "flop", "corners", "turn", "edges", "sides", "river", "centre", "middle")  # the others are for draws, splits and passes
SIZES = ((.4, "to 40%"), (.75, "to 75%"), (1.1, "to pot"), (9e9, "over"))
RAISES = ("bet", "raise", "complete")


def count(hand: dict) -> tuple[Counter, dict, dict]:
    """One hand: totals, lists of numbers, and totals by seat. `hand`: big (the big blind), bomb, start {seat: chips}, log as in a hand's view, with `at` in seconds and `by` if they are known,
    end {seat: chips} without what came back."""
    c, lists, own = Counter(hands=1, bombs=bool(hand["bomb"])), defaultdict(list), defaultdict(Counter)
    big, left, put, bets = hand["big"], dict(hand["start"]), Counter(), Counter()
    inside, street, level, raises, before, last_raise = set(left), -1, 0, 0, None, None
    entered, first_raise, contested = set(), None, set()
    for e in hand["log"]:
        kind, seat = e["type"], e.get("seat")
        wait, before = e["at"] - before if before is not None and "at" in e else None, e.get("at")
        if kind == "street":
            if e["name"] not in BET_STREETS:
                continue
            street += 1
            if street:
                bets.clear()
                level = raises = 0
                c[f"players_{street}"] += len(inside)
                c[f"street_{street}"] += 1
                if street == 1:
                    for s in inside:
                        own[s]["flops"] += 1
            continue
        if kind in ("blind", "straddle", "ante", "bid"):
            n = min(left[seat], e["amount"])
            left[seat] -= n
            put[seat] += n
            if kind in ("blind", "straddle"):
                bets[seat] += n
                level = max(level, bets[seat])
            continue
        if kind not in ("fold", "check", "call", *RAISES) or e.get("by", "player") not in ("player", None):
            if kind == "fold":  # the clock did it, or they left
                inside.discard(seat)
            continue
        pot, price = sum(put.values()), min(left[seat], max(0, level - bets[seat]))
        c["decisions"] += 1
        own[seat]["decisions"] += 1
        if wait is not None and 0 <= wait < 120:
            hard = "free" if not price else "big" if price >= pot / 3 and price >= 10 * big else "price"
            lists[f"wait_{hard}"].append(wait)
        does = "raise" if kind in RAISES else kind
        if street <= 0:
            if seat not in entered and not own[seat]["had"]:
                own[seat]["had"] += 1
                c["chances"] += 1
            if does in ("call", "raise") and seat not in entered:
                entered.add(seat)
                c["enter"] += 1
                own[seat]["enter"] += 1
            if not raises:
                c["open_chances"] += 1
                own[seat]["open_chances"] += 1
                c["opens"] += does == "raise"
                own[seat]["opens"] += does == "raise"
            else:
                c[f"pre_raised_{does}"] += 1
        else:
            own[seat]["post"] += 1
            if price:
                size = next(name for most, name in SIZES if price / max(1, pot - price) <= most)
                c[f"faced_{street}_{size}_{does}"] += 1
                c[f"faced_{does}"] += 1
                own[seat][f"faced_{does}"] += 1
                if raises > 1:
                    c[f"reraised_{does}"] += 1
            else:
                c["bet_chances"] += 1
                c["bets"] += does == "raise"
                own[seat]["bet_chances"] += 1
                own[seat]["bets"] += does == "raise"
        if does == "fold":
            inside.discard(seat)
        elif does == "call":
            n = min(left[seat], e["amount"])
            left[seat], put[seat], bets[seat] = left[seat] - n, put[seat] + n, bets[seat] + n
        elif does == "raise":
            n = min(left[seat], e["amount"] - bets[seat])
            size = (e["amount"] - level) / max(1, pot + price)
            left[seat], put[seat], bets[seat] = left[seat] - n, put[seat] + n, bets[seat] + n
            if left[seat]:  # an all in says how much was left, not how much was wanted
                lists["size_first" if street <= 0 else "size_bet"].append(size)
            c["all_in_raises"] += not left[seat]
            level, raises = max(level, bets[seat]), raises + 1
            own[seat]["raises"] += 1
    paid = sorted(put.values())
    pot = sum(paid) - (paid[-1] - paid[-2])  # what nobody called went back
    lists["pot"].append(pot / big)
    c["showdowns"] += len(inside) > 1
    c["all_ins"] += any(not left[s] for s in inside) and len(inside) > 1
    c["dealt"] += len(left)
    c["seen"] += c["players_1"]
    for s in left:
        own[s]["hands"] += 1
        own[s]["down"] += s in inside and len(inside) > 1
    return c, lists, own


def add(total: tuple, one: tuple) -> None:
    total[0].update(one[0])
    for k, v in one[1].items():
        total[1][k] += v


def share(n: int, of: int) -> dict | None:
    """In percent, with the half of the range in which the true number is 19 times of 20."""
    if not of:
        return None
    p = (n + 1.92) / (of + 3.84)
    return {"pct": round(100 * n / of, 1), "give": round(196 * sqrt(p * (1 - p) / (of + 3.84)), 1), "of": of}


def say(total: tuple) -> dict:
    c, lists = total
    def many(name, digits=2):
        x = sorted(lists[name])
        return {"median": round(median(x), digits), "mean": round(mean(x), digits), "p90": round(x[int(.9 * (len(x) - 1))], digits), "of": len(x)} if x else None
    faced = c["faced_fold"] + c["faced_call"] + c["faced_raise"]
    raised = sum(c[f"pre_raised_{x}"] for x in ("fold", "call", "raise"))
    again = sum(c[f"reraised_{x}"] for x in ("fold", "call", "raise"))
    by = {}
    for street in (1, 2, 3):
        for _, size in SIZES:
            n = {x: c[f"faced_{street}_{size}_{x}"] for x in ("fold", "call", "raise")}
            if sum(n.values()):
                by[f"{('flop', 'turn', 'river')[street - 1]} {size}"] = {"call": share(n["call"], sum(n.values())), "raise": share(n["raise"], sum(n.values()))}
    return {"hands": c["hands"], "bombs": c["bombs"], "players": round(c["dealt"] / c["hands"], 1), "sees_flop": share(c["seen"], c["dealt"]), "enters": share(c["enter"], c["chances"]),
            "opens": share(c["opens"], c["open_chances"]), "raised_before_flop": {x: share(c[f"pre_raised_{x}"], raised) for x in ("fold", "call", "raise")},
            "bets_unbet": share(c["bets"], c["bet_chances"]), "faced": {x: share(c[f"faced_{x}"], faced) for x in ("fold", "call", "raise")},
            "faced_a_raise": {x: share(c[f"reraised_{x}"], again) for x in ("fold", "call", "raise")}, "by_street_and_size": by,
            "size_first": many("size_first"), "size_bet": many("size_bet"), "showdowns": share(c["showdowns"], c["hands"]), "all_ins": share(c["all_ins"], c["hands"]),
            "pot_bb": many("pot", 1), "wait_free": many("wait_free", 1), "wait_price": many("wait_price", 1), "wait_big": many("wait_big", 1), "decisions_a_hand": round(c["decisions"] / c["hands"], 1)}


def fresh() -> tuple:
    return Counter(), defaultdict(list)


def kind(o: Counter) -> str:
    enters = o["enter"] / max(1, o["had"])
    raises = o["raises"] / max(1, o["decisions"])
    return f"{'loose' if enters >= .6 else 'tight'}, {'raises often' if raises >= .2 else 'raises seldom'}"


def people(path: str) -> dict:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    tables = defaultdict(list)
    for name, event in db.execute("SELECT tbl, event FROM events ORDER BY tbl, seq"):
        tables[name].append(json.loads(event))
    db.close()
    games, all_, everybody, left_out, kept = defaultdict(fresh), fresh(), defaultdict(Counter), 0, 0
    chosen, chosen_bomb, more, evenings, spans = Counter(), 0, 0, 0, []
    for events in tables.values():
        names = {e["name"].split()[0] for e in events if e["event"] == "join"}
        waits = [b["at"] - a["at"] for a, b in zip(events, events[1:]) if b["event"] == "act" and b.get("by") == "player"]
        deals = sum(e["event"] == "deal" for e in events)
        if not deals:
            continue
        if names & BOTS or not waits or median(waits) < 1000:
            left_out += deals
            continue
        evenings += 1
        stacked, hand, last = Counter(), None, None
        for e in events:
            what = e["event"]
            if what == "choice" and e["by"] == "player":
                chosen[e["game"]] += 1
                chosen_bomb += bool(e.get("bomb"))
            elif what == "chips" and e.get("change", 0) > 0:
                more += 1
            elif what == "deal":
                hand = None if e["flip"] else {"game": e["game"], "big": e["stakes"]["big_blind"], "bomb": e["bomb"], "start": {p["seat"]: p["stack"] for p in e["players"]}, "log": [],
                                               "who": {p["seat"]: p["person"] for p in e["players"]}}
                if last and e["at"] - last < 180_000 and hand:
                    spans.append((e["at"] - last) / 1000)
                last = e["at"] if hand else None
            elif hand and what == "street":
                hand["log"].append({"type": "street", "name": e["name"], "at": e["at"] / 1000})
            elif hand and what == "act":
                hand["log"].append({"type": e["action"], "seat": e["seat"], "amount": e["amount"], "by": "player" if e["by"] in ("player", "table") else e["by"], "at": e["at"] / 1000})
            elif hand and what == "end":
                one = count(hand)
                kept += 1
                add(games[hand["game"]], one)
                add(all_, one)
                for seat, o in one[2].items():
                    everybody[hand["who"][seat]].update(o)
                hand = None
    kinds = defaultdict(list)
    for o in everybody.values():
        kinds[kind(o) if o["hands"] >= 30 else "fewer than 30 hands"].append(o)
    def group(those):
        t = sum(those, Counter())
        faced = t["faced_fold"] + t["faced_call"] + t["faced_raise"]
        return {"people": len(those), "hands": t["hands"], "enters": share(t["enter"], t["had"]), "opens": share(t["opens"], t["open_chances"]), "bets_unbet": share(t["bets"], t["bet_chances"]),
                "folds_to_a_bet": share(t["faced_fold"], faced), "raises_a_bet": share(t["faced_raise"], faced), "showdown": share(t["down"], t["hands"])}
    small = [k for k, v in kinds.items() if len(v) < 2]
    rest = [o for k in small for o in kinds.pop(k)]
    out = {k: group(v) for k, v in sorted(kinds.items())}
    if len(rest) > 1:
        out["others"] = group(rest)
    return {"tables": evenings, "hands": kept, "left_out_as_bots": left_out, "seconds_a_hand": {"median": median(spans), "mean": round(mean(spans), 1), "of": len(spans)} if spans else None, "chips_added": more,
            "chosen_by_people": dict(chosen.most_common()), "chosen_as_bomb": chosen_bomb, "all": say(all_), "games": {g: say(t) for g, t in sorted(games.items(), key=lambda x: -x[1][0]["hands"])}, "kinds": out}


if __name__ == "__main__":
    print(json.dumps(people(sys.argv[1]), indent=1))
