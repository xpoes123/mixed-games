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

    def check(ok, what):
        if not ok:
            wrong.append(f"event {e['seq']}: {what}")

    for e in events:
        kind = e["event"]
        check(e["seq"] == last + 1, "events are missing before this one")
        last = e["seq"]
        if kind == "snapshot":
            people = {p["person"]: dict(p) for p in e["people"]}
            gone = [dict(g) for g in e["gone"]]
        elif kind == "join":
            gone = [g for g in gone if g["person"] != e["resumes"]]
            people[e["person"]] = {**{k: e[k] for k in ("person", "name", "seat", "stack", "bought_in")}, "left": False}
        elif kind == "chips":
            p = people[e["person"]]
            check(p["stack"] + e["change"] == e["stack"] and p["bought_in"] + e["change"] == e["bought_in"], "chips do not add up")
            p.update(stack=e["stack"], bought_in=e["bought_in"])
        elif kind in ("leave", "kick"):
            people[e["person"]]["left"] = True
        elif kind == "out":
            p = people.pop(e["person"])
            check((p["stack"], p["bought_in"]) == (e["stack"], e["bought_in"]), "left with other chips than they had")
            gone.append({k: e[k] for k in ("person", "name", "stack", "bought_in")})
        elif kind == "deal":
            hand = []
            check(all(people[p["person"]]["stack"] == p["stack"] for p in e["players"]), "dealt in with other chips than they had")
        elif kind == "street" and hand is not None:
            hand.append({"type": "street"})
        elif kind == "act" and hand is not None:
            hand.append({"type": e["action"], "seat": e["seat"], "amount": e["amount"]})
        elif kind == "side":
            for m in e["moves"]:
                people[m["from"]]["stack"] -= m["amount"]
                people[m["to"]]["stack"] += m["amount"]
                check(people[m["from"]]["stack"] >= 0 <= m["amount"], "a side game took more chips than there were")
        elif kind == "house_deal":  # a round against a bank: what each seat has on the table
            hand = {}
            check(all(people[p["person"]]["stack"] == p["stack"] for p in e["players"]), "dealt in with other chips than they had")
            cap = e["cap"]
        elif kind == "house_act" and hand is not None:
            if e["action"] in ("bet", "skip"):
                hand[e["seat"]] = e["amount"]
            else:
                hand[e["seat"]] = hand.get(e["seat"], 0) + (e["amount"] or 0)
        elif kind == "house_end":
            ps = e["players"]
            check(hand is None or all(p["staked"] == hand.get(p["seat"], 0) for p in ps), "the bets and the chips on the table differ")
            check(sum(p["start"] for p in ps) == sum(p["end"] for p in ps), "chips appeared or vanished")
            for p in ps:
                bank = p["person"] == e["bank"]
                check(people[p["person"]]["stack"] == p["start"] and p["end"] >= 0 and (hand is None or not bank or p["start"] - p["end"] <= cap)
                      and (bank or p["end"] >= p["start"] - p["staked"]), f"seat {p['seat']} does not add up")
                people[p["person"]]["stack"] = p["end"]
            hand = None
        elif kind == "void":
            hand = None
        elif kind == "end":
            ps = e["players"]
            if hand is not None:
                paid = _chips_in(hand)
                check(all(p["paid"] == paid.get(p["seat"], 0) for p in ps), "the actions and the chips paid differ")
            check(sum(p["start"] for p in ps) == sum(p["end"] for p in ps), "chips appeared or vanished")
            check(sum(e["pots"]) == sum(p["won"] for p in ps) == sum(p["paid"] - p["refund"] for p in ps), "the pot was not paid out")
            for p in ps:
                check(people[p["person"]]["stack"] == p["start"] and p["refund"] >= 0
                      and p["end"] == p["start"] - p["paid"] + p["won"] + p["refund"], f"seat {p['seat']} does not add up")
                people[p["person"]]["stack"] = p["end"]
            hand = None
    lines = sorted(people.values(), key=lambda p: p["seat"]) + [{**g, "left": True} for g in gone]
    return [{"person": p["person"], "name": p["name"], "bought_in": p["bought_in"], "stack": p["stack"],
             "net": p["stack"] - p["bought_in"], "left": p["left"]} for p in lines], wrong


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
            print(f"{x['name']:20} {amount(x['bought_in'], cents):>12} {amount(x['stack'], cents):>12} {amount(x['net'], cents, True):>12}{'  left' if x['left'] else ''}")
    else:
        if cents:
            print("Amounts are in hundredths: 1250 is 12.50.")
        names = {}
        for e in events:
            for p in [e, *e.get("people", []), *e.get("gone", [])]:
                if "person" in p and "name" in p:
                    names[p["person"]] = p["name"]
            shown = " ".join(f"{k}={names.get(v, v) if k in ('person', 'by') else v if isinstance(v, (str, int)) else json.dumps(v)}"
                             for k, v in e.items() if k not in ("seq", "at", "event") and v is not None)
            print(f"{e['seq']:6} {when(e)} {e['event']:14} {shown}")
    print("\n".join(["", "PROBLEMS", *wrong]) if wrong else "\nEvery chip accounted for, no events missing.")


if __name__ == "__main__":
    main()
