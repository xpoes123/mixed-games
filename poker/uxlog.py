"""The usage log: what of the page is pressed, how long things take and what goes wrong, so that it can be made better. See docs/SPEC.md, Usage log.

It believes nothing a page sends: an event is stored only if every part of it is on a list here or in static/ux.js, and a number only as the step
below it, so there is no place for a card, a name, a chat text, a table code or an amount. No time of day is kept, only which evening.
Nothing here is ever sent to a page, and nothing here can stop a table: what cannot be written is dropped.
"""
import json
import logging
import re
import secrets
import sqlite3
import time
from bisect import bisect_right
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from poker.store import _private
from poker.table import COMMANDS, WATCH_COMMANDS

log = logging.getLogger("poker")
STATIC = Path(__file__).parent / "static"
DAYS = 60
PAGES, FULL = 11_000, 10_000  # of 4 KB: the file never gets bigger than 45 MB, with SQLite's journal beside it 50. From FULL on the oldest tenth goes
WAITING = 5000  # rows in memory until the next write; more are dropped
TIMES = (0, 10, 20, 30, 50, 75, 100, 150, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 7000, 10_000, 15_000, 20_000, 30_000, 45_000, 60_000, 90_000,
         120_000, 300_000, 600_000, 1_800_000, 3_600_000)  # ms
COUNTS = (*range(21), 30, 50, 100, 200)
SECRET = {"like", "see_answer", "red_black", "red_black_keep"}  # these are in no log, privacy rules 26, 29 and 32
CODES = set("""already_member below_bought_in busy buy_full buy_range cards_move cents_late closed comes_back craps_full craps_open declined done flip_nobody flip_open flip_short flip_too_big flip_wait forbidden
 illegal invalid last_game limit_in_play line_full name_taken need_players no_double no_flip no_line no_match no_person no_rebuy no_request no_wait not_found not_your_turn offline
 own_choice own_limit pin_locked rebuy_open rebuy_waits seat_gone seat_taken server side_stale slow_down stale table_full too_big too_late too_many_chips too_soon too_many_players
 unknown_type watch_full wrong_pin""".split())
# What browsers say when a page has a bug. Any other word of such a message is left out: it could be somebody's.
WORDS = set("""Error TypeError ReferenceError RangeError SyntaxError InvalidStateError NotAllowedError NotFoundError AbortError QuotaExceededError SecurityError
 Cannot Can't cannot read set properties property of undefined null reading setting is not a an function defined iterable object constructor before initialization
 access lexical declaration Maximum call stack size exceeded Invalid array length Failed to execute on parameter type Node Element Unexpected token Assignment constant variable
 evaluating The operation was aborted insecure Load failed fetch dynamically imported module Importing script ResizeObserver loop completed with undelivered notifications""".split())


def _lists() -> list[set[str]]:
    """CONTROLS, PLACES and SETTINGS as they stand in the page's own code, so that a new name is written once."""
    text = (STATIC / "ux.js").read_text()
    got = [json.loads(re.search(rf"^const {name} = (.*?);$", text, re.S | re.M)[1]) for name in ("CONTROLS", "PLACES", "SETTINGS")]
    return [set(got[0].values()) | {"other"}, set(got[1]), set(got[2])]


CONTROLS, PLACES, SETTINGS = _lists()
COMMAND = (set(COMMANDS) | set(WATCH_COMMANDS)) - SECRET
LINES = {f.stem: f.read_bytes().count(b"\n") + 1 for f in STATIC.glob("*.js")}
NONE = {""}
# kind: [what, how, the steps of the number]. docs/SPEC.md says what each means.
KINDS = {
    "page": ({"phone", "tablet", "laptop"}, {"touch", "mouse"}, (0,)),
    "press": (CONTROLS, {"", "key"}, COUNTS),
    "dead": (CONTROLS, {"off", "nothing"}, COUNTS),
    "open": (PLACES, CONTROLS | {"key"}, (0,)),
    "shut": (PLACES, CONTROLS | {"key"}, TIMES),
    "left": (PLACES, CONTROLS | {"key"}, TIMES),
    "turn": ({"act", "bet", "game"}, {"", "ahead", "late"}, TIMES),
    "pick": ({"game", "bank"}, {"menu", "builder", "random", "ahead"}, TIMES),
    "did": (COMMAND, NONE, COUNTS),
    "no": (COMMAND, CODES, COUNTS),
    "set": (SETTINGS, NONE, COUNTS),
    "gone": ({"socket"}, NONE, TIMES),
    "speed": ({"trip", "longest"}, NONE, TIMES),
    "slow": ({"frames"}, NONE, COUNTS),
}


def said(text: str) -> str:
    """An error's message without any word that is not the browser's own."""
    return re.sub(r"(\u2026 ?)+", "\u2026 ", " ".join(w if w in WORDS else "\u2026" for w in re.findall(r"[\w']+", text[:120])[:16])).strip()


def checked(event: object) -> tuple[str, str, str, int] | None:
    """The row for an event, or None for anything that is not exactly one."""
    if type(event) is not list or [type(x) for x in event] != [str, str, str, int]:
        return None
    kind, what, how, n = event
    if kind == "error":
        return (kind, what, said(how), n) if 0 < n <= LINES.get(what, 0) else None
    whats, hows, steps = KINDS.get(kind, (NONE, NONE, (0,)))
    if kind not in KINDS or what not in whats or how not in hows or not 0 <= n <= steps[-1]:
        return None
    return kind, what, how, steps[bisect_right(steps, n) - 1]


def evening(now: float) -> str:
    """The date it began on. A day here goes from noon to noon UTC, which is morning in America: no game is cut in two."""
    return time.strftime("%Y-%m-%d", time.gmtime(now - 12 * 3600))


class UxLog:
    """`take` only touches memory. `flush`, once a minute, hands the rows to a thread of its own."""

    def __init__(self, path: str, release: str = ""):
        self.path, self.release, self.db = path, release, None
        self.night, self.cleaned, self.quiet = "", "", False
        self.who: dict[tuple[str, str], int] = {}  # table and cookie -> a random number for this evening. Only here: after a restart everybody gets another one
        self.rows: list[tuple] = []
        self.disk, self.job = ThreadPoolExecutor(1), None

    def take(self, table: str, token: str, events: object, now: float) -> None:
        good = [r for e in events[:80] if (r := checked(e))] if type(events) is list else []
        if not good or len(self.rows) >= WAITING:
            return
        if (night := evening(now)) != self.night:
            self.night, self.who = night, {}
        if (who := self.who.get((table, token))) is None:
            who = self.who[table, token] = secrets.randbits(48)
            good.insert(0, ("release", self.release, "", 0))  # which page the lines of errors belong to
        self.rows += [(night, who, *r) for r in good]

    def flush(self) -> Future | None:
        if self.rows and (self.job is None or self.job.done()):  # else a slow disk is still busy with the last ones
            rows, self.rows = self.rows, []
            self.job = self.disk.submit(self._write, rows)
        return self.job

    def _open(self) -> sqlite3.Connection:
        if not self.db:
            _private(self.path)
            self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False, timeout=1)
            for pragma in (f"max_page_count={PAGES}", "secure_delete=ON", "synchronous=NORMAL"):
                self.db.execute(f"PRAGMA {pragma}")
            self.db.execute("CREATE TABLE IF NOT EXISTS events (evening TEXT, who INTEGER, kind TEXT, what TEXT, how TEXT, n INTEGER)")
        return self.db

    def _write(self, rows: list[tuple]) -> None:
        try:
            db, night = self._open(), rows[-1][0]
            db.execute("BEGIN IMMEDIATE")
            if night != self.cleaned:
                db.execute("DELETE FROM events WHERE evening <= date(?, ?)", (night, f"-{DAYS} days"))
            if db.execute("PRAGMA page_count").fetchone()[0] - db.execute("PRAGMA freelist_count").fetchone()[0] > FULL:
                db.execute("DELETE FROM events WHERE rowid <= (SELECT min(rowid) + (max(rowid) - min(rowid)) / 10 FROM events)")
            db.executemany("INSERT INTO events (evening, who, kind, what, how, n) VALUES (?,?,?,?,?,?)", rows)
            db.execute("COMMIT")
            self.cleaned, self.quiet = night, False
        except Exception as e:  # these rows are lost, and that is all
            if not self.quiet:
                log.error("usage log failed: %s", type(e).__name__)
            self.quiet = True
            if self.db:
                self.db.close()  # which also rolls back
                self.db = None

    def close(self) -> None:
        if self.job:
            self.job.result()
        self.flush()
        self.disk.shutdown()
        if self.db:
            self.db.close()
