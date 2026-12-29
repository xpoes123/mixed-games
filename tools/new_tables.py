"""Tells the owner when somebody opens a table: python tools/new_tables.py <gamelog.db> <file for what is told> <command>

Run every minute by poker-new-tables.timer. Reads the game log, so the server itself needs no way out. The command gets a title and a text:
who opened it, what it is called and how many joined. Not the link: it is not in the log. Practice tables are not in the log either.
"""
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

WAIT = 40  # seconds. deploy.sh lets bots play at a table for less than that, and closes it


def plain(text: str) -> str:
    """Names are written by strangers: no mentions, links or formatting where this is read."""
    return " ".join("".join(c if c.isalnum() or c in ".,'-!?" else " " for c in str(text)).split())[:40] or "?"


def new_tables(db: sqlite3.Connection, after: int, now: float) -> tuple[list[str], int]:
    """Lines for tables opened after `after` (ms) that are old enough and still open, and up to when that is all."""
    lines, upto = [], after
    first = sorted((json.loads(e)["at"], t, json.loads(e)) for t, e in db.execute("SELECT tbl, event FROM events WHERE seq=1"))
    for at, tbl, made in first:
        if at <= after or at > (now - WAIT) * 1000 or made["event"] != "create":
            continue
        upto = max(upto, at)
        events = [json.loads(e) for (e,) in db.execute("SELECT event FROM events WHERE tbl=? ORDER BY seq", (tbl,))]
        joins = [e for e in events if e["event"] == "join"]
        done = next((e["on"] for e in reversed(events) if e["event"] == "finish"), False)
        if joins and not done and not any(e["event"] == "close" for e in events):
            lines.append(f"{plain(joins[0]['name'])} opened \"{plain(made['title'])}\"" + (f", {len(joins)} at the table" if len(joins) > 1 else ""))
    return lines, upto


def main(log: str, told: str, command: str) -> None:
    now, told = time.time(), Path(told)
    if not told.exists():  # the first run: what is there already is not new
        told.write_text(str(int(now * 1000)))
        return
    db = sqlite3.connect(f"file:{log}?mode=ro", uri=True, timeout=5)
    lines, upto = new_tables(db, int(told.read_text()), now)
    if lines:  # when it fails, the next run tells it
        more = [f"and {len(lines) - 10} more"] if len(lines) > 10 else []
        subprocess.run([command, "New poker table" if len(lines) == 1 else f"{len(lines)} new poker tables", "\n".join(lines[:10] + more)], check=True, timeout=30)
    told.write_text(str(upto))


if __name__ == "__main__":
    main(*sys.argv[1:])
