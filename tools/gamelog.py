"""Read the game log on the server: who sat, every chip in and out, every action. It holds no cards.

  python tools/gamelog.py /var/lib/poker/gamelog.db                    the tables in it
  python tools/gamelog.py /var/lib/poker/gamelog.db <table>            everything that happened there
  python tools/gamelog.py /var/lib/poker/gamelog.db <table> --ledger   who won and lost what, worked out from the log alone

A table with cents keeps every amount in hundredths. The list of events says so and shows them as they are kept; the ledger shows them as 12.50.

Safe while the server runs. A copy of the file is safe to keep: `sqlite3 gamelog.db ".backup copy.db"`.
"""
import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker import craps  # noqa: E402
from poker.table import _chips_in  # noqa: E402


def read(path, tbl=None):
    """All events by table, or those of one table."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        out = {}
        for name, event in db.execute("SELECT tbl, event FROM events WHERE ?1 IS NULL OR tbl = ?1 ORDER BY tbl, seq", (tbl,)):
            out.setdefault(name, []).append(json.loads(event))
        return out
    finally:
        db.close()


def replay(events):
    """(ledger lines as in state.ledger, problems found), from the events alone."""
    people, gone, wrong, hand, last = {}, [], [], None, 0
    raked = 0
    side = {}  # person -> how much of what they brought paid for side games and the bank
    beside = {}  # game -> person -> what it has done to their line
    bets, point, made, on = None, None, [], []  # the craps table that is open. No bets: one from a version with other rules, taken as it was
    aside = {}  # person -> chips set aside for a side game. Not in their stack; a line in `gone` has them in it

    def check(ok, what):
        if not ok:
            wrong.append(f"event {e['seq']}: {what}")

    def line_of(who):
        return people.get(who) or next(g for g in gone if g["person"] == who)

    def pay(game, players):
        check(sum(x["net"] for x in players) == 0, f"chips appeared or vanished in {game}")
        nets = beside.setdefault(game, {})
        for x in players:
            line_of(x["person"])["bought_in"] -= x["net"]
            nets[x["person"]] = nets.get(x["person"], 0) + x["net"]

    def follow(old, new):
        for nets in beside.values():
            if old in nets:
                nets[new] = nets.get(new, 0) + nets.pop(old)
        if bets and old in bets:
            bets[new] = craps.together(bets.pop(old), bets.get(new, {}))

    def total():
        return sum(p["stack"] + aside.get(x, 0) - p["bought_in"] for x, p in people.items()) + sum(g["stack"] - g["bought_in"] for g in gone)

    for e in events:
        kind = e["event"]
        check(e["seq"] == last + 1, "events are missing before this one")
        if not bets:
            point, made = None, []  # the next bet at craps begins with a come-out
        last = e["seq"]
        if kind == "snapshot":
            people = {p["person"]: dict(p) for p in e["people"]}
            gone = [dict(g) for g in e["gone"]]
            raked = e.get("raked", 0)
        elif kind == "join":
            before = total()
            gone = [g for g in gone if g["person"] != e["resumes"]]
            if e["resumes"] in aside:
                aside[e["person"]] = aside.pop(e["resumes"])
            if e["resumes"] in side:
                side[e["person"]] = side.pop(e["resumes"])
            follow(e["resumes"], e["person"])
            people[e["person"]] = {**{k: e[k] for k in ("person", "name", "seat", "stack", "bought_in")}, "left": False}
            check(total() == before, "a line was lost or counted twice when somebody came back")
        elif kind == "chips":
            p = people[e["person"]]
            check(p["stack"] + e["change"] == e["stack"] and p["bought_in"] + e["change"] == e["bought_in"], "chips do not add up")
            p.update(stack=e["stack"], bought_in=e["bought_in"])
            if e["why"] == "side":
                side[e["person"]] = side.get(e["person"], 0) + e["change"]
        elif kind in ("leave", "kick"):
            people[e["person"]]["left"] = True
        elif kind == "out":
            p = people.pop(e["person"])
            check((p["stack"] + aside.get(e["person"], 0), p["bought_in"]) == (e["stack"], e["bought_in"]), "left with other chips than they had")
            gone.append({k: e[k] for k in ("person", "name", "stack", "bought_in")})
        elif kind == "merge":
            line = next(g for g in gone if g["person"] == e["person"])
            gone = [g for g in gone if g is not line]
            kept = aside.pop(e["person"], 0)
            if kept:
                aside[e["into"]] = aside.get(e["into"], 0) + kept
            if e["person"] in side:
                side[e["into"]] = side.get(e["into"], 0) + side.pop(e["person"])
            follow(e["person"], e["into"])
            if e["into"] in people:  # what they left with comes off what they brought back
                people[e["into"]]["bought_in"] += line["bought_in"] - line["stack"] + kept
            else:
                gone = [{**g, "bought_in": g["bought_in"] + line["bought_in"], "stack": g["stack"] + line["stack"]} if g["person"] == e["into"] else g for g in gone]
        elif kind == "unmerge":
            into = people.get(e["into"]) or next(g for g in gone if g["person"] == e["into"])
            check(into["stack"] - into["bought_in"] == e["into_stack"] - e["into_bought_in"] + e["stack"] - e["bought_in"], "taking two lines apart changed their result")
            check(e["into"] not in people or into["stack"] == e["into_stack"], "taking two lines apart moved chips at the table")
            into.update(bought_in=e["into_bought_in"], stack=e["into_stack"])
            if e.get("side"):
                side[e["person"]], side[e["into"]] = e["side"], side.get(e["into"], 0) - e["side"]
            for x, n in e.get("beside", {}).items():
                beside[x][e["person"]], beside[x][e["into"]] = n, beside[x].get(e["into"], 0) - n
            gone.append({k: e[k] for k in ("person", "name", "stack", "bought_in")})
        elif kind == "openface_end":  # a hand of a match beside the game. What it cost is paid in full
            check(all(x["net"] == x["points"] * e["point"] for x in e["players"]), "points of an open-face match were not paid as they should be")
            pay("openface", e["players"])
        elif kind == "craps_open":
            bets, point, made, on = {} if e.get("rules") == craps.RULES else None, None, [], []
        elif kind == "craps_on":
            on = [*on, e["person"]] if e["on"] else [x for x in on if x != e["person"]]
        elif kind == "craps_bet" and bets is not None:
            mine = bets.setdefault(e["person"], {})
            check(craps.cap(e["bet"], e["number"], mine, point, made, e["amount"] * craps.BONUS_PART) is not None, "a craps bet that was not possible then")
            where, key = craps.place_of(mine, e["bet"], e["number"])
            where[key] = e["amount"]
            if mine := craps.tidy(mine):
                bets[e["person"]] = mine
            else:
                del bets[e["person"]]
        elif kind == "craps_left":
            on = [x for x in on if x != e["person"]]
            if bets is not None:
                stays = craps.kept(bets.pop(e["person"], {}), point, made)
                check(e["stays"] == craps.total(stays), "a craps bet was lost or kept when somebody left")
                if stays:
                    bets[e["person"]] = stays
        elif kind == "craps_roll":
            if bets is not None:  # the same throw, worked out again
                check(point == e["was"], "another point than before")
                results, bets, point, _, made = craps.throw(bets, point, tuple(e["dice"]), on, made)
                check({who: craps.net_of(x) for who, x in results.items()} == {x["person"]: x["net"] for x in e["players"]}, "a craps bet was not paid as it should be")
                if e["back"]:
                    bets = craps.given_back(bets)
            pay("craps", [*e["players"], {"person": e["bank"], "net": e["bank_net"]}])
        elif kind == "craps_end":
            check(bets is None or {x["person"]: x["amount"] for x in e["back"]} == {who: craps.total(b) for who, b in bets.items()}, "other bets came back than were open at craps")
            bets = None
        elif kind == "deal":
            hand = []
            check(all(people[p["person"]]["stack"] == p["stack"] for p in e["players"]), "dealt in with other chips than they had")
        elif kind == "street" and hand is not None:
            hand.append({"type": "street"})
        elif kind == "act" and hand is not None:
            hand.append({"type": e["action"], "seat": e["seat"], "amount": e["amount"]})
        elif kind == "round":
            each = {x["person"]: x["amount"] for x in e["each"]} if "each" in e else dict.fromkeys(e["people"], e["aside"]) if e.get("aside") else {}
            for x, n in each.items():
                people[x]["stack"] -= n
                aside[x] = n
                check(people[x]["stack"] >= 0, "more was set aside than there was")
        elif kind == "aside_more":  # they left, with less set aside than the round can cost
            people[e["person"]]["stack"] -= e["amount"]
            aside[e["person"]] = aside.get(e["person"], 0) + e["amount"]
            check(people[e["person"]]["stack"] >= 0, "more was set aside than there was")
        elif kind == "aside_back":
            for x in e["back"]:
                check(aside.pop(x["person"], 0) == x["amount"], "other chips came back than were set aside")
                if x["person"] in people:
                    people[x["person"]]["stack"] += x["amount"]
        elif kind == "side":
            left = e.get("aside", 0)  # this much of the payment was set aside before
            if left:
                aside[e["person"]] = aside.get(e["person"], 0) - left
                check(aside[e["person"]] >= 0, "a side game took more than was set aside")
            for m in e["moves"]:
                a, line = min(left, m["amount"]), people.get(m["from"]) or next(g for g in gone if g["person"] == m["from"])
                left -= a
                line["stack"] -= m["amount"] - a if m["from"] in people else m["amount"]
                people[m["to"]]["stack"] += m["amount"]
                check(line["stack"] >= 0 <= m["amount"], "a side game took more chips than there were")
            check(left == 0, "a side game took chips that nobody got")
        elif kind == "house_deal":  # a round against a bank: what each seat has on the table
            hand = {}
            check(all(people[p["person"]]["stack"] == p["stack"] for p in e["players"]), "dealt in with other chips than they had")
            cap = e["cap"]
        elif kind == "house_act" and hand is not None:
            if e["action"] in ("bet", "skip"):
                hand[e["seat"]] = e["amount"] + sum((e.get("sides") or {}).values())
            else:
                hand[e["seat"]] = hand.get(e["seat"], 0) + (e["amount"] or 0)
        elif kind == "house_end":
            ps = e["players"]
            check(hand is None or all(p["staked"] == hand.get(p["seat"], 0) for p in ps), "the bets and the chips on the table differ")
            check(sum(p["start"] for p in ps) == sum(p["end"] for p in ps), "chips appeared or vanished")
            for p in ps:
                bank = p["person"] == e["bank"]
                check(people[p["person"]]["stack"] == p["start"] and p["end"] >= 0 and (hand is None or not bank or cap is None or p["start"] - p["end"] <= cap)
                      and (bank or p["end"] >= p["start"] - p["staked"]), f"seat {p['seat']} does not add up")
                people[p["person"]]["stack"] = p["end"]
            hand = None
        elif kind == "ofc_deal":  # open-face: nothing is on the table until it is over
            hand = []
            check(all(people[p["person"]]["stack"] == p["stack"] for p in e["players"]), "dealt in with other chips than they had")
        elif kind == "ofc_end":
            ps = e["players"]
            check(sum(p["points"] for p in ps) == 0 and sum(p["start"] for p in ps) == sum(p["end"] for p in ps), "chips appeared or vanished")
            for p in ps:
                won, due = p["end"] - p["start"], p["points"] * e["point"]
                check(people[p["person"]]["stack"] == p["start"] and p["end"] >= 0 and (won == due + p["missing"] if due < 0 else 0 <= won <= due), f"seat {p['seat']} does not add up")
                people[p["person"]]["stack"] = p["end"]
            hand = None
        elif kind == "restored":
            check(raked == e.get("raked", raked), "another rake than before the restart")
            if "craps" not in e.get("beside", []):  # an older version has given back what was open
                bets = None
            raked = e.get("raked", 0)  # an older version knows of none and has lost count
            # A version from before chips were set aside says nothing of them: it has given them back.
            if e.get("aside") is None:
                for x in aside:
                    if x in people:
                        people[x]["stack"] += aside[x]
                aside = {}
            else:
                check({x["person"]: x["amount"] for x in e["aside"]} == {k: v for k, v in aside.items() if v}, "other chips are set aside than before the restart")
        elif kind == "void":
            hand = None
        elif kind == "end":
            ps = e["players"]
            if hand is not None:
                paid = _chips_in(hand)
                check(all(p["paid"] == paid.get(p["seat"], 0) for p in ps), "the actions and the chips paid differ")
            rake = e.get("rake", 0)
            raked += rake
            check(sum(p["start"] for p in ps) == sum(p["end"] for p in ps) + rake and rake >= 0, "chips appeared or vanished")
            check(sum(e["pots"]) == sum(p["won"] for p in ps) == sum(p["paid"] - p["refund"] for p in ps) - rake, "the pot was not paid out")
            for p in ps:
                check(people[p["person"]]["stack"] == p["start"] and p["refund"] >= 0
                      and p["end"] == p["start"] - p["paid"] + p["won"] + p["refund"], f"seat {p['seat']} does not add up")
                people[p["person"]]["stack"] = p["end"]
            hand = None
    lines = sorted(people.values(), key=lambda p: p["seat"]) + [{**g, "left": True} for g in gone]
    for p in people.values():
        p["stack"] += aside.get(p["person"], 0)
    return [{"person": p["person"], "name": p["name"], "bought_in": p["bought_in"], "stack": p["stack"],
             "net": p["stack"] - p["bought_in"], "left": p["left"], **({"side": n} if (n := min(side.get(p["person"], 0), p["bought_in"])) > 0 else {}), **({"beside": n} if (n := {x: nets[p["person"]] for x, nets in beside.items() if nets.get(p["person"])}) else {})} for p in lines] + ([{"person": "rake", "name": "Rake", "bought_in": 0, "stack": raked, "net": raked, "left": True}] if raked else []), wrong


def amount(n, cents, plus=False):
    """12.50 for 1250 at a table with cents. Whole numbers only, no floats."""
    text = f"{abs(n) // 100:,}.{abs(n) % 100:02}" if cents else str(abs(n))
    return ("-" if n < 0 else "+" if plus else "") + text


def when(e):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["at"] / 1000))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file")
    a.add_argument("table", nargs="?")
    a.add_argument("--ledger", action="store_true")
    a = a.parse_args()
    tables = read(a.file, a.table)
    if not tables:
        sys.exit("nothing found")
    if not a.table:
        for tbl, events in tables.items():
            title = next(e["title"] for e in reversed(events) if e["event"] in ("create", "snapshot", "settings_now"))
            print(f"{tbl}  {when(events[0])} to {when(events[-1])}  {sum(e['event'] == 'end' for e in events):4} hands  {title}")
        return
    events = tables[a.table]
    lines, wrong = replay(events)
    cents = any(e.get("cents") for e in events if e["event"] in ("create", "snapshot"))
    if a.ledger:
        print(f"{'name':20} {'bought in':>12} {'stack':>12} {'net':>12}")
        for x in lines:
            print(f"{x['name']:20} {amount(x['bought_in'], cents):>12} {amount(x['stack'], cents):>12} {amount(x['net'], cents, True):>12}{'  left' if x['left'] else ''}{'  ' + amount(x['side'], cents) + ' of it side payments' if x.get('side') else ''}")
    else:
        if cents:
            print("Amounts are in hundredths: 1250 is 12.50.")
        names = {}
        for e in events:
            for p in [e, *e.get("people", []), *e.get("gone", [])]:
                if "person" in p and "name" in p:
                    names[p["person"]] = p["name"]
            shown = " ".join(f"{k}={names.get(v, v) if k in ('person', 'by', 'into', 'resumes', 'to') else v if isinstance(v, (str, int)) else json.dumps(v)}"
                             for k, v in e.items() if k not in ("seq", "at", "event") and v is not None)
            print(f"{e['seq']:6} {when(e)} {e['event']:14} {shown}")
    print("\n".join(["", "PROBLEMS", *wrong]) if wrong else "\nEvery chip accounted for, no events missing.")


if __name__ == "__main__":
    main()
