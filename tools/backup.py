"""Backups of the poker server's two databases: make, check, restore. Run as the user who owns them.

  tools/backup.py make nightly            also: deploy, manual. The newest 14 of each kind are kept
  tools/backup.py list
  tools/backup.py check   nightly-20270101-040000
  tools/backup.py restore nightly-20270101-040000      only while the server is stopped; what is there now is backed up first

The folder is `backups`, next to the database (--db, POKER_DB, or /var/lib/poker/poker.db), and only its owner can open it.
While the server runs only it can open its database, so it is asked by signal to write the copy (SQLite's backup API either way).
A backup never holds the cards of an unfinished hand. After a restore such a hand is cancelled and its bets are back in the stacks.
"""
import argparse
import contextlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from poker.store import backup_tables  # noqa: E402

KEEP = 14
KINDS = ("nightly", "deploy", "manual", "before-restore")


def server_pid() -> int:
    out = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", "poker"], capture_output=True, text=True).stdout
    return int(out.strip() or 0)


def make(db: Path, kind: str, pid: int) -> Path:
    folder = db.parent / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    folder.chmod(0o700)
    name = f"{kind}-{time.strftime('%Y%m%d-%H%M%S')}"
    part = folder / f".{name}"
    part.mkdir(mode=0o700)
    try:
        if pid:
            made = db.with_name("backup.db")
            made.unlink(missing_ok=True)
            os.kill(pid, signal.SIGUSR1)
            end = time.monotonic() + 30
            while not made.exists():
                if time.monotonic() > end:
                    raise RuntimeError("the server did not write a backup within 30 seconds")
                time.sleep(.05)
            made.rename(part / "poker.db")
        else:
            with contextlib.closing(sqlite3.connect(db, timeout=1)) as live:
                backup_tables(live, str(part / "poker.db"))
        if (log := db.with_name("gamelog.db")).exists():
            copy(log, part / "gamelog.db")
        check(part)
        part.rename(folder / name)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    for old in sorted(folder.glob(f"{kind}-2*"))[:-KEEP]:
        shutil.rmtree(old)
    return folder / name


def copy(source: Path, target: Path) -> None:
    os.close(os.open(target, os.O_RDWR | os.O_CREAT, 0o600))
    with contextlib.closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=10)) as a, \
            contextlib.closing(sqlite3.connect(target)) as b:
        a.backup(b)
        b.execute("PRAGMA journal_mode=DELETE")


def check(folder: Path) -> str:
    """Reads everything back. Raises if anything is wrong."""
    with contextlib.closing(sqlite3.connect(f"file:{folder / 'poker.db'}?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "poker.db is damaged"
        rows = db.execute("SELECT state, hand FROM tables").fetchall()
    for state, hand in rows:
        json.loads(state)
        assert hand in (None, '{"void": true}'), "poker.db holds cards"
    events = 0
    if (log := folder / "gamelog.db").exists():
        with contextlib.closing(sqlite3.connect(f"file:{log}?mode=ro", uri=True)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "gamelog.db is damaged"
            events = db.execute("SELECT count(*) FROM events").fetchone()[0]
    size = sum(f.stat().st_size for f in folder.iterdir())
    return f"{len(rows)} tables, {sum(h is not None for _, h in rows)} unfinished hands without cards, {events} log events, {size / 1024:.0f} KB"


def restore(db: Path, folder: Path, pid: int) -> None:
    if pid:
        sys.exit("The server is running. First: systemctl stop poker")
    check(folder)
    if db.exists():
        try:
            print("what was there:", make(db, "before-restore", 0).name)
        except (sqlite3.DatabaseError, AssertionError, ValueError):
            aside = db.with_name(f"damaged-{time.strftime('%Y%m%d-%H%M%S')}.db")
            shutil.copy2(db, aside)
            print("what was there is damaged and kept as", aside.name)
    fresh = db.with_name("restore.part")
    fresh.unlink(missing_ok=True)
    copy(folder / "poker.db", fresh)
    for extra in ("-wal", "-shm"):  # of the old database; next to the new one they would damage it
        db.with_name(db.name + extra).unlink(missing_ok=True)
    os.replace(fresh, db)
    log = db.with_name("gamelog.db")
    if not log.exists() and (folder / "gamelog.db").exists():  # else the live log is at least as new, and only ever grows
        copy(folder / "gamelog.db", log)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", type=Path, default=Path(os.environ.get("POKER_DB", "/var/lib/poker/poker.db")))
    p.add_argument("--pid", type=int, help="the server's process, if systemd does not run it; 0 if it is stopped")
    sub = p.add_subparsers(dest="what", required=True)
    sub.add_parser("make").add_argument("kind", choices=KINDS[:3])
    sub.add_parser("list")
    sub.add_parser("check").add_argument("name")
    sub.add_parser("restore").add_argument("name")
    a = p.parse_args()
    folder = a.db.parent / "backups"
    if a.what == "list":
        for f in sorted(folder.glob("*-2*"), key=lambda f: f.name[-15:]):
            print(f.name, check(f), sep="  ")
        return
    if a.what == "check":
        print(check(folder / a.name))
        return
    pid = server_pid() if a.pid is None else a.pid
    if a.what == "make":
        made = make(a.db, a.kind, pid)
        print(made.name, check(made), sep="  ")
    else:
        restore(a.db, folder / a.name, pid)
        print("restored", a.name)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, AssertionError, OSError, sqlite3.Error) as e:
        sys.exit(f"backup failed: {e}")
