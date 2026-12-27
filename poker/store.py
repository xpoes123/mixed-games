"""SQLite, one row per table. Knows nothing about poker.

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


class Store:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Created 0600 before SQLite opens it; the -wal file copies the mode.
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        os.chmod(path, 0o600)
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

    def _scrub(self) -> None:
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def close(self) -> None:
        self._scrub()
        self.db.close()
