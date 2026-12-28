"""SQLite, one row per table, and the game log in a file of its own. Knows nothing about poker.

`state` is everything needed to rebuild the table. `hand` is the live hand, SECRET, and is
NULL whenever no hand is running.

Erasing: secure_delete overwrites freed bytes in the database file, and the write-ahead log is
checkpointed and truncated to nothing when a hand ends. What this cannot do is scrub the disk
blocks the old log occupied: copy-on-write filesystems, SSD wear levelling, snapshots and swap
can all keep old bytes for a while. Anyone who can read the raw disk is outside this defence.
"""
import json
import os
import sqlite3
from pathlib import Path


def _private(path: str) -> None:
    """Created 0600 before SQLite opens it; the -wal file copies the mode."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
    os.chmod(path, 0o600)


def backup_tables(db: sqlite3.Connection, path: str) -> None:
    """A copy that never holds a card of an unfinished hand, not even while it is being written: those rows are changed in
    memory first. Restored, such a hand is cancelled and its bets go back. The file appears whole or not at all."""
    copy, part = sqlite3.connect(":memory:"), f"{path}.part"
    try:
        db.execute("SELECT count(*) FROM tables").fetchone()  # fails if another process has it locked; backup() would wait for ever
        db.backup(copy)
        copy.execute("""UPDATE tables SET hand='{"void": true}', state=json_set(state, '$.mixes', json('{}'), '$.mixes_shown', json('[]'))
                        WHERE hand IS NOT NULL""")
        copy.execute("DELETE FROM tables WHERE json_extract(state, '$.practice')")  # nobody needs those back
        copy.commit()
        copy.execute("VACUUM")
        Path(part).unlink(missing_ok=True)
        _private(part)
        out = sqlite3.connect(part)
        try:
            copy.backup(out)
            out.execute("PRAGMA journal_mode=DELETE")
        finally:
            out.close()
        os.replace(part, path)
    finally:
        copy.close()
        Path(part).unlink(missing_ok=True)


class Store:
    def __init__(self, path: str):
        _private(path)
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=1)
        # Exclusive: a second process on the same file fails to start instead of corrupting tables.
        for pragma in ("locking_mode=EXCLUSIVE", "secure_delete=ON", "journal_mode=WAL", "synchronous=FULL",
                       "temp_store=MEMORY"):
            self.db.execute(f"PRAGMA {pragma}")
        self.db.execute("CREATE TABLE IF NOT EXISTS tables (key TEXT PRIMARY KEY, state TEXT NOT NULL, hand TEXT)")
        self._had_hand = {k for (k,) in self.db.execute("SELECT key FROM tables WHERE hand IS NOT NULL")}

    def save(self, key: str, state: dict, hand: dict | None) -> None:
        self.db.execute(
            "INSERT INTO tables VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET state=excluded.state, hand=excluded.hand",
            (key, json.dumps(state), None if hand is None else json.dumps(hand)))
        if hand is not None:
            self._had_hand.add(key)
        elif key in self._had_hand:
            self._scrub()
            self._had_hand.discard(key)

    def load(self) -> list[tuple[str, dict, dict | None]]:
        return [(k, json.loads(s), json.loads(h) if h else None)
                for k, s, h in self.db.execute("SELECT key, state, hand FROM tables")]

    def get(self, key: str) -> tuple[dict, dict | None] | None:
        row = self.db.execute("SELECT state, hand FROM tables WHERE key=?", (key,)).fetchone()
        return row and (json.loads(row[0]), json.loads(row[1]) if row[1] else None)

    def delete(self, key: str) -> None:
        self.db.execute("DELETE FROM tables WHERE key=?", (key,))
        self._had_hand.discard(key)
        self._scrub()

    def backup(self, path: str) -> None:
        backup_tables(self.db, path)

    def _scrub(self) -> None:
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def close(self) -> None:
        self._scrub()
        self.db.close()


class GameLog:
    """Append-only: what happened at every table, as JSON without cards (see Table._record). Kept until the owner deletes the file.

    Opened when first used, and again after an error: a log that cannot be written must never stop a game.
    `seq` counts per table, so events written twice, as after a crash, are there once. Others may read or back it up meanwhile.
    """

    def __init__(self, path: str):
        self.path, self.db = path, None

    def _open(self) -> sqlite3.Connection:
        if not self.db:
            _private(self.path)
            self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False, timeout=1)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("CREATE TABLE IF NOT EXISTS events (tbl TEXT, seq INTEGER, event TEXT NOT NULL, PRIMARY KEY (tbl, seq)) "
                            "WITHOUT ROWID")
        return self.db

    def write(self, tbl: str, events: list[dict]) -> None:
        try:
            db = self._open()
            db.execute("BEGIN IMMEDIATE")
            db.executemany("INSERT OR IGNORE INTO events VALUES (?,?,?)", [(tbl, e["seq"], json.dumps(e)) for e in events])
            db.execute("COMMIT")
        except Exception:
            self.close()  # which also rolls back
            raise

    def read(self, tbl: str) -> list[dict]:
        return [json.loads(e) for (e,) in self._open().execute("SELECT event FROM events WHERE tbl=? ORDER BY seq", (tbl,))]

    def last(self, tbl: str) -> int:
        return self._open().execute("SELECT coalesce(max(seq), 0) FROM events WHERE tbl=?", (tbl,)).fetchone()[0]

    def close(self) -> None:
        if self.db:
            self.db.close()
            self.db = None
