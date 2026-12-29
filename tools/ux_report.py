"""What people do with the page, from the usage log (docs/SPEC.md, Usage log): one evening against the one before. Only counts, no person's own line.

  python tools/ux_report.py /var/lib/poker/ux.db                      JSON of the last evening
  python tools/ux_report.py /var/lib/poker/ux.db --evening 2026-12-28
  python tools/ux_report.py /var/lib/poker/ux.db --html page.html     and one page to look at. It holds everything it needs

Reads only, and safe while the server runs. Times are steps (poker/uxlog.py), so a median is that step or a little more. After a restart of the server, and on
another device, somebody counts as another person. Numbers from fewer than 3 people are marked: they say what one friend did, not what people do.
"""
import argparse
import html
import json
import sqlite3
import sys
from pathlib import Path
from statistics import quantiles

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker.uxlog import CONTROLS, PLACES  # noqa: E402

FEW = 3
READ = {"players", "ledger", "chat", "log", "hands"}  # opened to read: closed without choosing is what they are for
THINGS = {"card", "seat", "chips", "pot", "dealer-button", "other"}  # no features


def read(path: str) -> dict[str, list[tuple]]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        out: dict[str, list[tuple]] = {}
        for night, *row in db.execute("SELECT evening, who, kind, what, how, n FROM events ORDER BY evening, rowid"):
            out.setdefault(night, []).append(tuple(row))
        return out
    finally:
        db.close()


def times(values: list[int]) -> dict:
    cut = quantiles(values, n=10, method="inclusive") if len(values) > 1 else values * 9
    return {"times": len(values), "median_ms": round(cut[4]), "slowest_tenth_ms": round(cut[8])}


def group(rows: list[tuple], kinds: tuple, key, what) -> list[dict]:
    """One line for each `key` of a row, with what `what` makes of its rows, the number of people, and whether those are few."""
    found: dict = {}
    for r in rows:
        if r[1] in kinds:
            found.setdefault(key(r), []).append(r)
    return [{"name": k, **what(rs), "people": len(who := {r[0] for r in rs}), "few": len(who) < FEW} for k, rs in found.items()]


def count(rows): return {"count": sum(r[4] for r in rows)}


def aggregate(rows: list[tuple]) -> dict:
    size = {who: what for who, kind, what, _, _ in rows if kind == "page"}  # the last one counts
    screens = []
    for name in ("phone", "tablet", "laptop"):
        mine = [r for r in rows if size.get(r[0]) == name]
        if mine:
            people = len({r[0] for r in mine})
            by = {k: [r[4] for r in mine if r[1] == a and (not b or r[2] == b)] for k, a, b in (("turn", "turn", ""), ("trip", "speed", "trip"), ("frames", "slow", ""))}
            by["turn"] = [r[4] for r in mine if r[1] == "turn" and not r[3]]
            screens.append({"name": name, "people": people, "few": people < FEW, "touch": len({r[0] for r in mine if r[1] == "page" and r[3] == "touch"}),
                            "presses_each": round(sum(r[4] for r in mine if r[1] == "press") / people), "dead_each": round(sum(r[4] for r in mine if r[1] == "dead") / people, 1),
                            "turn_median_ms": times(by["turn"])["median_ms"] if by["turn"] else None, "trip_median_ms": times(by["trip"])["median_ms"] if by["trip"] else None,
                            "slow_frames_a_minute": round(sum(by["frames"]) / len(by["frames"]), 1) if by["frames"] else None})
    pressed = sorted(group(rows, ("press",), lambda r: r[2], count), key=lambda x: (-x["people"], -x["count"]))
    left = group(rows, ("shut", "left"), lambda r: r[2] if r[2] != "dialog" else f"dialog from {r[3]}",
                 lambda rs: {**times([r[4] for r in rs]), "left": sum(r[1] == "left" for r in rs)})
    steps = group([r for r in rows if r[3] not in ("ahead", "late") or r[1] == "pick"], ("turn", "pick"),
                  lambda r: {"act": "a turn", "bet": "a bet or bid", "game": "a game, all ways"}[r[2]] if r[1] == "turn" else f"pick a {r[2]}: {r[3]}", lambda rs: times([r[4] for r in rs]))
    return {
        "people": len({r[0] for r in rows}), "releases": sorted({r[2] for r in rows if r[1] == "release"}),
        "used": [x for x in pressed if x["name"] not in THINGS], "unnamed_presses": sum(x["count"] for x in pressed if x["name"] == "other"),
        "never": sorted(CONTROLS - THINGS - {x["name"] for x in pressed}), "never_opened": sorted(PLACES - {r[2] for r in rows if r[1] == "open"}),
        "commands": sorted(group(rows, ("did",), lambda r: r[2], count), key=lambda x: (-x["people"], -x["count"])),
        "steps": sorted(steps, key=lambda x: -x["median_ms"]),
        "turns": {k: sum(r[1] == "turn" and r[3] == h for r in rows) for k, h in (("decided", ""), ("decided_ahead", "ahead"), ("ended_without_them", "late"))},
        "places": sorted(({**x, "to_read": x["name"] in READ} for x in left), key=lambda x: (x["to_read"], -x["left"])),
        "refusals": sorted(group(rows, ("no",), lambda r: f"{r[2]}: {r[3]}", count), key=lambda x: -x["count"]),
        "dead": sorted(group(rows, ("dead",), lambda r: f"{r[2]}: {'switched off' if r[3] == 'off' else 'does nothing'}", count), key=lambda x: -x["count"]),
        "errors": sorted(group(rows, ("error",), lambda r: f"{r[2]}.js:{r[4]} {r[3]}", lambda rs: {"count": len(rs)}), key=lambda x: -x["count"]),
        "settings": sorted(group(rows, ("set",), lambda r: r[2], count), key=lambda x: -x["people"]),
        "lost_connection": next(iter(group(rows, ("gone",), lambda r: r[2], lambda rs: times([r[4] for r in rs]))), None),
        "screens": screens,
    }


def report(nights: dict[str, list[tuple]], night: str | None = None) -> dict:
    night = night or max(nights)
    before = max((n for n in nights if n < night), default=None)
    now, then = aggregate(nights[night]), aggregate(nights[before]) if before else {}
    for part in ("used", "commands", "steps", "places", "refusals", "dead", "errors", "settings", "screens"):
        old = {x["name"]: x for x in then.get(part, [])}
        for x in now[part]:
            o = old.get(x["name"])
            x["before"] = {k: o[k] for k in ("count", "median_ms", "times", "left", "people", "turn_median_ms") if k in o} if o else None
    return {"evening": night, "before": before, "people_before": then.get("people"), **now}


def ms(n: int | None) -> str:
    return "" if n is None else f"{n} ms" if n < 1000 else f"{n / 1000:.3g} s" if n < 60_000 else f"{n / 60_000:.3g} min"


CSS = """:root{color-scheme:light dark}body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}h2{font-size:1.1rem;margin:2rem 0 .3rem}p{margin:.2rem 0}
div{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:.25rem .6rem;border-bottom:1px solid #8884;white-space:nowrap}
td:first-child,th:first-child{text-align:left;white-space:normal}th{font-weight:500;opacity:.7}.few{opacity:.6}"""


def page(r: dict) -> str:
    e = html.escape

    def table(title, about, part, *cols):
        """cols: (heading, a line -> text)."""
        rows = r[part] if isinstance(part, str) else part
        body = "".join(f"<tr{' class=few' if x['few'] else ''}><td>{e(x['name'])}</td>" + "".join(f"<td>{e(str(f(x)))}</td>" for _, f in cols)
                       + f"<td>{x['people']}{' (few)' if x['few'] else ''}</td></tr>" for x in rows)
        head = "".join(f"<th>{e(h)}</th>" for h in ("", *(h for h, _ in cols), "People"))
        return f"<h2>{e(title)}</h2><p>{e(about)}</p>" + (f"<div><table><tr>{head}</tr>{body}</table></div>" if rows else "<p>Nothing.</p>")

    def was(key, show=str): return lambda x: show(x["before"][key]) if x["before"] and x["before"].get(key) is not None else "new" if not x["before"] and r["before"] else ""

    counts, medians = (("Times", lambda x: x["count"]), ("Before", was("count"))), (("Median", lambda x: ms(x["median_ms"])), ("Slowest tenth", lambda x: ms(x["slowest_tenth_ms"])), ("Median before", was("median_ms", ms)))
    turns, lost, most = r["turns"], r["lost_connection"], min(20, (len(r["used"]) + 1) // 2)
    return "".join(["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><meta name=robots content=noindex><title>How the table is used</title>",
        f"<style>{CSS}</style><h1>How the table is used</h1><p>Evening of {e(r['evening'])}: {r['people']} people.",
        f" Before: {e(r['before'])}, {r['people_before']} people." if r["before"] else " No evening before it.", f" Fainter lines, marked (few), come from fewer than {FEW} people.</p>",
        table("Slowest steps", f"From the question to the answer. Turns: {turns['decided']} decided, {turns['decided_ahead']} decided ahead, {turns['ended_without_them']} ended without them.", "steps", ("Times", lambda x: x["times"]), *medians),
        table("Most used", f"Pressed, by how many people. {r['unnamed_presses']} more presses were on buttons without a name in ux.js.", r["used"][:most], *counts),
        table("Least used", "Of those that were pressed at all.", r["used"][most:][::-1][:15], *counts),
        f"<p>Never pressed: {e(', '.join(r['never']) or 'nothing')}. Never opened: {e(', '.join(r['never_opened']) or 'nothing')}.</p>",
        table("Opened and left", "Closed with nothing done. For players, ledger, chat, log and hands that is normal.", "places", ("Opened", lambda x: x["times"]), ("Left", lambda x: x["left"]), ("Left before", was("left")), ("Open for", lambda x: ms(x["median_ms"]))),
        table("Refused", "What the server said no to.", "refusals", *counts), table("Pressed in vain", "Switched off, or not a button.", "dead", *counts), table("Errors", f"In release {e(', '.join(r['releases']))}.", "errors", *counts),
        table("Phones and laptops", "For each person. Safari and Firefox do not count slow frames (over 50 ms).", "screens", ("Presses", lambda x: x["presses_each"]), ("In vain", lambda x: x["dead_each"]), ("Turn", lambda x: ms(x["turn_median_ms"])), ("Turn before", was("turn_median_ms", ms)),
              ("Round trip", lambda x: ms(x["trip_median_ms"])), ("Slow frames a minute", lambda x: "" if x["slow_frames_a_minute"] is None else x["slow_frames_a_minute"])),
        f"<p>Connection lost {lost['times']} times by {lost['people']} people{' (few)' if lost['few'] else ''}, back after {ms(lost['median_ms'])} (median).</p>" if lost else "<p>No connection was lost.</p>",
        table("Commands", "What was done, by button or key.", "commands", *counts), table("Settings changed", "Which, not to what.", "settings", *counts), "</html>"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file")
    a.add_argument("--evening", help="the date it began on")
    a.add_argument("--html", type=Path)
    a = a.parse_args()
    nights = read(a.file)
    if not nights or a.evening and a.evening not in nights:
        sys.exit("nothing found")
    r = report(nights, a.evening)
    if a.html:
        a.html.write_text(page(r))
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
