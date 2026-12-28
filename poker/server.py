"""HTTP, WebSocket, cookies, headers and rate limits around table.py and store.py.

Run with `python -m poker.server`. One process only: tables live in memory, SQLite is the backup.
Order for every change, all under the table's lock: change the table, store it, then tell people. Then the game log.

Time: whoever wants the lock notes the time first and waits for it afterwards (Room.turn). The lock is first come, first
served, so an action read before the deadline counts, however long the table was busy, and the clock waits its turn behind it.
Disk work runs in threads: a slow disk holds up one table's changes, never pings or other tables' play.
"""
import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import random
import re
import secrets
import signal
import socket
import sqlite3
import time
from collections import Counter, OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import get_args

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from poker import bots
from poker.games import READY
from poker.store import GameLog, Store
from poker.table import (Clock, MoveTakeover, NewPractice, NewTable, PinTakeover, Refused, SeatRequest, SetPin, Table, Thing, digest, hash_pin,
                         parse, same_name)

log = logging.getLogger("poker")
STATIC = Path(__file__).parent / "static"
MAX_BYTES = 4096  # one HTTP body or one WebSocket message
COOKIE_AGE = 365 * 24 * 3600
STATUS = {"invalid": 400, "origin": 403, "declined": 403, "closed": 403, "not_found": 404, "method": 405,
          "already_member": 409, "too_big": 413, "slow_down": 429, "server": 500, "busy": 503}
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; object-src 'none'; form-action 'self'; "
                               "frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=63072000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Robots-Tag": "noindex, nofollow",
}
# burst, then this many per second. Everything is per IP except message, chat, throw, set_pin, ping and screen, which are per person.
LIMITS = {"status": (60, 5), "create": (10, 1 / 360), "practice": (6, 1 / 60), "request": (10, 1 / 30), "takeover": (10, 1 / 60),
          "connect": (30, 1), "message": (20, 5), "chat": (5, 0.5), "throw": (3, 0.25), "set_pin": (5, 1 / 30), "ping": (40, 5), "screen": (6, 0.2)}
KEYS, KEY_SECONDS = 64, 120  # answers remembered per person, for commands sent again
MAX_REPLIES = 100  # waiting for one slow socket
HOLD_SECONDS = 240  # an update that takes longer has gone wrong: the tables go on
# Pages from another release load themselves again. Only what a browser gets counts.
RELEASE = hashlib.sha256(b"".join(f.name.encode() + f.read_bytes() for f in sorted(STATIC.rglob("*")) if f.is_file())).hexdigest()[:12]
PRACTICE = {"title": "Practice", "stack": 1000, "pin": "000000", "games": READY, "choice": "hand", "bomb": 5, "double": True, "house": True,
            "stakes": {"small_blind": 5, "big_blind": 10}}  # the PIN is asked for by NewTable, and then not used


@dataclass(frozen=True)
class Config:
    db: str = "data/poker.db"
    origin: str = "https://poker.djiang.xyz"
    insecure_cookies: bool = False  # local http only
    port: int = 7795
    clock: Clock = Clock()
    limits: dict = field(default_factory=lambda: LIMITS)
    max_tables: int = 200
    max_practice: int = 12  # practice tables where somebody plays; as many again may wait for their person to come back
    practice_seconds: float = 1800  # then such a table is gone
    bot_pace: float = 1  # tests are in a hurry
    max_sockets: int = 500
    max_sockets_ip: int = 30
    max_tabs: int = 4  # sockets per person; the oldest is dropped
    idle_seconds: float = 48 * 3600
    away_after: float = 5  # without a socket this long, others see you as gone

    def __post_init__(self):
        if self.insecure_cookies and not re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", self.origin):
            raise ValueError("insecure cookies are only allowed with an http://localhost origin")

    @classmethod
    def from_env(cls) -> "Config":
        e = os.environ
        return cls(db=e.get("POKER_DB", cls.db), origin=e.get("POKER_ORIGIN", cls.origin),
                   insecure_cookies=e.get("POKER_INSECURE_COOKIES") == "1", port=int(e.get("POKER_PORT", cls.port)))


class Limiter:
    """Token buckets, bounded: the least recently used are forgotten."""

    def __init__(self, limits: dict, size: int = 20_000):
        self.limits, self.size, self.buckets = limits, size, OrderedDict()

    def take(self, kind: str, who: str) -> bool:
        burst, rate = self.limits[kind]
        now = time.monotonic()
        left, at = self.buckets.pop((kind, who), (burst, now))
        left = min(burst, left + (now - at) * rate)
        self.buckets[kind, who] = (left - 1 if left >= 1 else left, now)
        if len(self.buckets) > self.size:
            self.buckets.popitem(last=False)
        return left >= 1


class Sock:
    """One connection. Of the states only the newest unsent one is kept. Answers are never dropped: with too many waiting
    the socket is closed instead, and the browser sends again what was not answered."""

    def __init__(self, ws: WebSocket, token: str, person: str):
        self.ws, self.token, self.person = ws, token, person
        self.fresh = True  # has not been sent a state yet
        self.small = False  # the page said that it is on a phone. Known only as long as this connection lives
        self.replies: list[str] = []
        self.state: str | None = None
        self.pong: str | None = None
        self.wake, self.stop = asyncio.Event(), asyncio.Event()
        self.close_code = 1000

    def reply(self, msg: dict) -> None:
        if len(self.replies) >= MAX_REPLIES:
            return self.kill(1013)
        self.replies.append(json.dumps(msg))
        self.wake.set()

    def push(self, state: str) -> None:
        self.state, self.fresh = state, False
        self.wake.set()

    def kill(self, code: int) -> None:
        if self.stop.is_set():
            return
        self.replies, self.state, self.pong, self.close_code = [], None, None, code
        self.stop.set()

    async def write(self) -> None:
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.pong or self.state or self.replies:
                # An answer is queued after the state it speaks of, so this order keeps "state first, then the answer".
                batch = [t for t in (self.pong, self.state, *self.replies) if t]
                self.pong, self.state, self.replies = None, None, []
                for text in batch:
                    await asyncio.wait_for(self.ws.send_text(text), 10)


class Room:
    def __init__(self, key: str, table: Table, active: float):
        self.key, self.table, self.active = key, table, active
        self.lock = asyncio.Lock()
        self.socks: list[Sock] = []
        self.sent: dict[str, tuple[str, int]] = {}  # person -> the last state made for them, and its version
        self.timer: asyncio.TimerHandle | None = None
        self.leaving: dict[str, asyncio.TimerHandle] = {}  # people without a socket whom the others still see as here
        # Token of the cookie -> key -> when, and the answer. By cookie and not by person: after a seat has moved to
        # another device, neither device can ask for the other's answers.
        self.answers: dict[str, OrderedDict[str, tuple[float, dict]]] = {}
        self.stored_seq = 0  # the game log may take events up to here
        self.logging = False
        self.bots: dict[str, tuple[tuple, asyncio.TimerHandle]] = {}  # bot -> what it was asked last, and when it answers

    def small(self) -> set[str]:
        """Who plays on a phone: what counts is their newest connection."""
        return {pid for pid, small in {s.person: s.small for s in self.socks}.items() if small}

    @asynccontextmanager
    async def turn(self):
        now = time.time()
        async with self.lock:
            yield now

    def remember(self, token: str, key: str, answer: dict, now: float) -> None:
        self.answers = {t: a for t, a in self.answers.items() if t == token or next(reversed(a.values()))[0] > now - KEY_SECONDS}
        mine = self.answers.setdefault(token, OrderedDict())
        mine[key] = now, answer
        while len(mine) > KEYS:
            mine.popitem(last=False)

    def remembered(self, token: str, key: str | None, now: float) -> dict | None:
        at, answer = self.answers.get(token, {}).get(key, (0, None))
        return answer if at > now - KEY_SECONDS else None


class Server:
    def __init__(self, config: Config):
        self.config = config
        self.limiter = Limiter(config.limits)
        self.rooms: dict[str, Room] = {}  # by SHA-256 of the table code; the code itself is never kept
        self.ips: Counter[str] = Counter()
        self.tasks: set[asyncio.Task] = set()
        self.rng = random.Random()  # for the bots' whims
        self.scrypt_slots = asyncio.Semaphore(2)
        self.cookie = "id" if config.insecure_cookies else "__Host-id"
        self.store: Store | None = None
        self.gamelog = GameLog(str(Path(config.db).with_name("gamelog.db")))
        # One thread each: SQLite wants its writes one after another, and the log must not hold up the tables.
        self.disk, self.log_disk = ThreadPoolExecutor(1), ThreadPoolExecutor(1)
        self.boot = secrets.token_hex(8)
        self.stopping = False
        self.disk_ok = True  # the last write of a table worked
        self.hold_file = Path(config.db).with_name("hold")  # deploy/deploy.sh makes it, says so with a signal, and takes it away
        self.hold_timer: asyncio.TimerHandle | None = None
        self.skipped = self.voided = 0  # tables and hands in the database that this version could not read

    def start(self) -> None:
        self.store = Store(self.config.db)
        now = time.time()
        held = self._hold_ends() > now
        for key, state, hand in self.store.load():
            try:
                room = Room(key, self._load(state, hand, now), state["active"])
                if room.table.closed:  # its last events did not reach the log
                    self._spawn("drop", self._drop(room))
                    continue
                self.rooms[key] = room
                room.table.hold(held, now)
                room.table.restored(now, self._last_logged(room.table.log_id))
                self._mend(room.table, now)
                state, hand = room.table.dump()
                self.store.save(key, {**state, "active": room.active}, hand)
                room.stored_seq = room.table.seq
            except Exception as e:
                self.skipped += 1
                _log_error("load table", e)
            if key in self.rooms:
                for pid in room.table.online:
                    if pid not in room.table.bots:
                        self._leaves(room, pid)
                self._log(room)
                self._set_timer(room)
                self._wake_bots(room, now)

        if held:
            self._hold_until(self._hold_ends())

    # --- an update while people play: tables finish what runs, wait, and go on after it. See deploy/deploy.sh ---

    def _hold_ends(self) -> float:
        try:
            return self.hold_file.stat().st_mtime + HOLD_SECONDS
        except OSError:
            return 0

    def _hold_until(self, end: float) -> None:
        if self.hold_timer:
            self.hold_timer.cancel()
        self.hold_timer = asyncio.get_running_loop().call_later(max(0, end - time.time()) + .1, self.hold) if end else None

    def hold(self) -> None:
        """The file came, went or is too old. Tables made in the meantime are not held: the bots that try the new version need one."""
        if self.stopping:
            return
        end = self._hold_ends()
        on = end > time.time()
        self._hold_until(end if on else 0)
        for room in list(self.rooms.values()):
            self._spawn("hold", self._hold(room, on))

    async def _hold(self, room: Room, on: bool) -> None:
        async with room.turn() as now:
            if room.key in self.rooms and room.table.held != on:
                room.table.hold(on, now)
                self._tell(room, now)

    def _mend(self, table: Table, now: float) -> None:
        if table.off_balance():
            try:
                logged = self.gamelog.read(table.log_id)
                table.mend(logged + [e for e in table.events if not logged or e["seq"] > logged[-1]["seq"]], now)
            except Exception as e:
                _log_error("mend ledger", e)

    def _last_logged(self, log_id: str) -> int:
        try:
            return self.gamelog.last(log_id)
        except Exception as e:
            _log_error("game log", e)
            return 0

    async def stop(self) -> None:
        self.stopping = True
        for room in self.rooms.values():
            _cancel_timers(room)
        while self.tasks:  # what was read is still carried out, stored and logged
            await asyncio.wait(self.tasks)
        for thread in (self.disk, self.log_disk):
            thread.shutdown()
        self.store.close()
        self.gamelog.close()

    def _spawn(self, where: str, work) -> None:
        async def guarded():
            try:
                await work
            except Exception as e:  # asyncio would log it with its text
                _log_error(where, e)

        task = asyncio.create_task(guarded())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _on_disk(self, call, *args):
        return asyncio.get_running_loop().run_in_executor(self.disk, call, *args)

    def _load(self, state: dict, hand: dict | None, now: float) -> Table:
        try:
            return Table.load(state, hand, self.config.clock, now)
        except Exception as e:
            if not hand:
                raise
            self.voided += 1
            _log_error("load hand", e)
            table = Table.load(state, None, self.config.clock, now)
            table.void_hand(now)
            return table

    # --- changing a table. Call these with room.lock held ---

    async def _save(self, room: Room, now: float) -> None:
        room.active = now
        table = room.table
        try:
            state, hand = table.dump()
            await self._on_disk(self.store.save, room.key, {**state, "active": now}, None if table.closed else hand)
            self.disk_ok = True
        except Exception as e:
            self.disk_ok = not isinstance(e, (sqlite3.Error, OSError))
            await self._undo(room, now)  # never get ahead of the disk
            raise
        room.stored_seq = table.seq
        if table.closed:
            await self._drop(room)
        else:
            self._log(room)

    async def _undo(self, room: Room, now: float) -> None:
        """Something unexpected broke half way: go back to the last stored state."""
        stored = await self._on_disk(self.store.get, room.key)
        if not stored:  # a new table that could not be stored
            self.rooms.pop(room.key, None)
            return
        state, hand = stored
        old, room.table = room.table, self._load(state, hand, now)
        room.table.online, room.table.host_away_since = old.online, old.host_away_since
        room.table.deadline, room.table.passing = state["deadline"], state.get("passing")
        room.table.watch(now)  # who is connected is not from the store

    def _log(self, room: Room) -> None:
        if room.table.events and not room.logging:
            room.logging = True
            self._spawn("game log", self._write_log(room))

    async def _write_log(self, room: Room) -> bool:
        """Events wait in the table, and so in the main database, until they are in the log. A crash or a full disk loses none."""
        try:
            while events := [e for e in room.table.events if e["seq"] <= room.stored_seq]:
                await asyncio.get_running_loop().run_in_executor(self.log_disk, self.gamelog.write, room.table.log_id, events)
                room.table.events = [e for e in room.table.events if e["seq"] > events[-1]["seq"]]
            return True
        except Exception as e:
            _log_error("game log", e)  # tried again with the next event
            return False
        finally:
            room.logging = False

    def _tell(self, room: Room, now: float, sender: str | None = None) -> None:
        """Send each person their own view, and only if it changed: a change you cannot see must not reach you
        as an identical message whose timing says something happened. `sender` gets a version even if their socket is gone."""
        for s in list(room.socks):
            if (p := room.table.who(s.token)) is None:
                room.socks.remove(s)
                s.kill(4001)
            elif p.id != s.person:  # got up to watch, or got a seat: the same browser, so the same socket
                room.sent[p.id] = "", room.sent.get(s.person, ("", 0))[1]  # their page only takes what is newer than what it has
                s.person, s.fresh = p.id, True
        for pid in room.table.online - {s.person for s in room.socks} - room.leaving.keys() - set(room.table.bots):
            self._leaves(room, pid)  # it was connected under its other id, whose timer means nobody now
        room.table.small = room.small()
        by_person: dict[str, list[Sock]] = {sender: []} if sender in room.table.people or sender in room.table.watchers else {}
        for s in room.socks:
            by_person.setdefault(s.person, []).append(s)
        for pid, socks in by_person.items():
            view = room.table.state_for(pid, now)
            text = json.dumps(view)
            last, version = room.sent.get(pid, ("", 0))
            if text != last or any(s.fresh for s in socks):
                sent_at = int(time.time() * 1000)  # not `now`, which may be from before a wait for the lock and the disk
                version = max(version + 1, sent_at)  # rises across restarts too
                room.sent[pid] = text, version
                message = json.dumps({**view, "version": version, "now": sent_at, "boot": self.boot, "release": RELEASE})
                for s in socks:  # all their tabs, or an answer in one could name a version only another has seen
                    s.push(message)
        # Without a socket only the version is kept: it must go on rising for them, but their cards need not stay here.
        room.sent = {pid: last if by_person.get(pid) else ("", last[1]) for pid, last in room.sent.items()
                     if pid in room.table.people or pid in room.table.watchers}
        self._set_timer(room)
        self._wake_bots(room, now)

    def _set_timer(self, room: Room) -> None:
        if room.timer:
            room.timer.cancel()
            room.timer = None
        now = time.time()
        if room.key in self.rooms and (at := room.table.next_event(now)) is not None:
            room.timer = asyncio.get_running_loop().call_later(max(0.0, at - now) + 0.001, self._ring, room)

    def _ring(self, room: Room) -> None:
        if not self.stopping:  # the disk is closing. What was due is stored with the table and done after the next start
            self._spawn("timer", self._on_timer(room))

    async def _on_timer(self, room: Room) -> None:
        async with room.turn() as now:
            if room.key not in self.rooms:
                return
            active = room.active
            try:
                room.table.tick(now)
            except Exception as e:
                _log_error("timer", e)
                await self._undo(room, now)
                if room.table.hand:
                    room.table.void_hand(now)
            try:
                await self._save(room, now)
            except Exception as e:  # nothing happened yet as far as anyone knows, so try again
                _log_error("timer", e)
                room.timer = asyncio.get_running_loop().call_later(1, self._ring, room)
                return
            if not any(s.person in room.table.people for s in room.socks):
                room.active = active  # a table playing on by itself still expires
            self._tell(room, now)

    # --- bots at practice tables. They answer from the state their seat would be sent, and from nothing else ---

    def _bot_state(self, room: Room, pid: str, now: float) -> dict:
        return json.loads(json.dumps(room.table.view_for(pid, now)))

    def _wake_bots(self, room: Room, now: float) -> None:
        """Lets every bot that has something new to answer do so after a moment."""
        if self.stopping or room.key not in self.rooms:
            return
        for pid in room.table.bots:
            try:
                p = room.table.people.get(pid)
                state = self._bot_state(room, pid, now) if p and p.token else None
                question = state and bots.asked(state)
                if not question or question == room.bots.get(pid, (None,))[0]:
                    continue
                wait = bots.delay(state, self.rng) * self.config.bot_pace
                if pid in room.bots:
                    room.bots[pid][1].cancel()
                room.bots[pid] = question, asyncio.get_running_loop().call_later(
                    wait, lambda pid=pid, question=question: self._spawn("bot", self._bot(room, pid, question)))
            except Exception as e:  # its turn clock runs out instead
                _log_error("bot", e)

    async def _bot(self, room: Room, pid: str, question: tuple) -> None:
        async with room.turn() as now:
            p = room.table.people.get(pid)
            if room.key not in self.rooms or not p or not p.token or bots.asked(state := self._bot_state(room, pid, now)) != question:
                return
            for think in (lambda: bots.reply(state, self.rng), lambda: bots.safe(state)):
                try:
                    room.table.command(pid, think(), now)
                    break
                except Exception as e:
                    _log_error("bot", e)
                    if not isinstance(e, Refused):
                        await self._undo(room, now)
                if question[0] != "act":
                    return  # the table goes on without an answer
            else:
                return
            try:
                await self._save(room, now)
            except Exception as e:
                _log_error("bot", e)
                room.bots.pop(pid)  # nothing happened, so it is asked again
            self._tell(room, now)

    def _throw(self, room: Room, who: str, to: str, item: str) -> None:
        """To everybody connected now, once. No part of the state: it has no version, is not stored, and who comes later never hears of it."""
        for s in room.socks:
            if len(s.replies) < MAX_REPLIES // 2:  # a slow connection misses it, and is not closed for it
                s.reply({"type": "throw", "from": who, "to": to, "item": item})

    def _throw_back(self, room: Room, bot: str, to: str) -> None:
        """A bot at a practice table answers every other time."""
        if bot in room.table.bots and self.rng.random() < .5:
            asyncio.get_running_loop().call_later(self.rng.uniform(1.5, 3) * self.config.bot_pace,
                                                  lambda: self._throw(room, bot, to, self.rng.choice(get_args(Thing))))

    def _practice(self) -> list[Room]:
        return [r for r in self.rooms.values() if r.table.practice]

    async def practice(self, request: Request) -> JSONResponse:
        """A table with bots for one person. The one they had before is closed."""
        self.check_origin(request)
        self.limit("practice", request)
        m = parse(NewPractice, await read_json(request))
        token, cookie = self.identity(request)
        rooms, now = self._practice(), time.time()
        mine = [r for r in rooms if r.table.person(token)]
        # Left for a while. Their last hand may still be timing out, but nobody waits for it.
        idle = sorted((r for r in rooms if r not in mine and _away(r, now) > self.config.clock.alone), key=lambda r: r.table.host_away_since)
        if len(rooms) - len(mine) - len(idle) >= self.config.max_practice:
            raise Refused("busy")
        code = secrets.token_urlsafe(12)
        names = self.rng.sample([n for n in bots.NAMES if not same_name(n, m.name)], 3)
        room = Room(digest(code), Table.create(parse(NewTable, {**PRACTICE, "name": m.name}), None, token, self.config.clock, now, names), now)
        self.rooms[room.key] = room  # nothing was awaited since the count, so two at once cannot both be the last one
        for old in mine + idle[:max(0, len(idle) + 1 - self.config.max_practice)]:
            async with old.turn():
                if old.key in self.rooms:
                    await self._drop(old)
        await self._save(room, now)
        return self.answer({"code": code}, cookie)

    def _leaves(self, room: Room, pid: str) -> None:
        """Their last socket is gone. A phone that changes network is back in a second or two, so tell nobody yet."""
        if timer := room.leaving.pop(pid, None):
            timer.cancel()
        room.leaving[pid] = asyncio.get_running_loop().call_later(
            self.config.away_after, lambda: self._spawn("away", self._gone(room, pid)))

    async def _gone(self, room: Room, pid: str) -> None:
        async with room.turn() as now:
            if room.key in self.rooms and not any(s.person == pid for s in room.socks):
                room.leaving.pop(pid, None)
                room.table.set_online(pid, False, now)
                self._tell(room, now)

    async def _drop(self, room: Room) -> None:
        self.rooms.pop(room.key, None)
        _cancel_timers(room)
        for s in room.socks:
            s.kill(4001)
        room.socks = []
        room.stored_seq = room.table.seq
        if await self._write_log(room):
            await self._on_disk(self.store.delete, room.key)
        else:  # keep it for the next start to try again, but not the deck
            await self._on_disk(self.store.save, room.key, {**room.table.dump()[0], "active": room.active}, None)

    async def janitor(self) -> None:
        while True:
            await asyncio.sleep(60)
            await self.sweep()

    async def sweep(self) -> None:
        for room in list(self.rooms.values()):
            try:
                async with room.turn() as now:
                    if room.key in self.rooms and (room.active < now - self.config.idle_seconds
                                                   or room.table.practice and _away(room, now) > self.config.practice_seconds):
                        room.table.close(now, "idle")
                        await self._drop(room)
            except Exception as e:
                _log_error("janitor", e)

    # --- for whoever runs the server ---

    async def health(self) -> dict:
        """Counts only. The answer goes through the disk's thread, so a stuck disk shows as no answer."""
        await self._on_disk(time.time)
        practice = self._practice()
        return {"ok": self.disk_ok, "boot": self.boot, "tables": len(self.rooms) - len(practice), "practice": len(practice),
                "hands": sum(r.table.hand is not None for r in self.rooms.values() if not r.table.practice), "sockets": self.ips.total(),
                "skipped": self.skipped, "voided": self.voided,
                "held": sum(r.table.held for r in self.rooms.values()),
                "busy": sum(r.table.held and r.table.busy(time.time()) for r in self.rooms.values() if r.socks)}

    def backup(self) -> None:
        """tools/backup.py asks with a signal, because only this process can open the database."""
        self._spawn("backup", self._on_disk(self.store.backup, str(Path(self.config.db).with_name("backup.db"))))

    async def watchdog(self) -> None:
        """Tells systemd that the event loop still turns. If it stops, systemd restarts us."""
        while True:
            _notify("WATCHDOG=1")
            await asyncio.sleep(5)

    # --- requests ---

    def ip(self, conn: Request | WebSocket) -> str:
        """The proxy's word is taken only when the peer is this machine. Caddy puts the address it saw last."""
        peer = conn.client.host if conn.client else ""
        try:
            addr = ipaddress.ip_address(peer)
            if addr.is_loopback and (forwarded := conn.headers.getlist("x-forwarded-for")):
                addr = ipaddress.ip_address(forwarded[-1].split(",")[-1].strip())
        except ValueError:
            return "unknown"
        addr = getattr(addr, "ipv4_mapped", None) or addr
        return str(addr) if addr.version == 4 else str(ipaddress.ip_network(f"{addr}/64", strict=False))

    def limit(self, kind: str, conn: Request | WebSocket) -> None:
        if not self.limiter.take(kind, self.ip(conn)):
            raise Refused("slow_down")

    def check_origin(self, conn: Request | WebSocket) -> None:
        if conn.headers.get("origin") != self.config.origin:
            raise Refused("origin")

    def token(self, conn: Request | WebSocket) -> str | None:
        cookie = conn.cookies.get(self.cookie)
        return digest(cookie) if cookie and re.fullmatch(r"[\w-]{43}", cookie, re.ASCII) else None

    def identity(self, request: Request) -> tuple[str, str | None]:
        """The caller's token, or a new one and the cookie to set. A cookie we did not issue is never adopted."""
        token = self.token(request)
        if token and any(r.table.knows(token) for r in self.rooms.values()):
            return token, None
        cookie = secrets.token_urlsafe(32)
        return digest(cookie), cookie

    def answer(self, body: dict, cookie: str | None = None) -> JSONResponse:
        response = JSONResponse(body)
        if cookie:
            response.set_cookie(self.cookie, cookie, max_age=COOKIE_AGE, path="/", httponly=True, samesite="lax",
                                secure=not self.config.insecure_cookies)
        return response

    def room(self, code: str) -> Room:
        room = self.rooms.get(digest(code))
        if not room:
            raise Refused("not_found")
        return room

    async def scrypt(self, pin: str, salt: str) -> str:
        async with self.scrypt_slots:
            return await asyncio.to_thread(hash_pin, pin, salt)

    async def new_pin(self, pin: str | None) -> list[str] | None:
        if pin is None:
            return None
        salt = secrets.token_hex(16)
        return [salt, await self.scrypt(pin, salt)]

    async def create(self, request: Request) -> JSONResponse:
        self.check_origin(request)
        self.limit("create", request)
        m = parse(NewTable, await read_json(request))
        pin = await self.new_pin(m.pin)
        if len(self.rooms) - len(self._practice()) >= self.config.max_tables:
            raise Refused("busy")
        token, cookie = self.identity(request)
        code, now = secrets.token_urlsafe(12), time.time()
        room = Room(digest(code), Table.create(m, pin, token, self.config.clock, now), now)
        self.rooms[room.key] = room
        await self._save(room, now)
        self._set_timer(room)
        return self.answer({"code": code}, cookie)

    async def status(self, request: Request, code: str) -> JSONResponse:
        self.limit("status", request)
        return self.answer(self.room(code).table.status_for(self.token(request), time.time()))

    async def ask(self, request: Request, code: str) -> JSONResponse:
        self.check_origin(request)
        self.limit("request", request)
        m = parse(SeatRequest, await read_json(request))
        room = self.room(code)
        pin = await self.new_pin(m.pin)
        async with room.turn() as now:
            self._alive(room)
            token, cookie = self.identity(request)
            room.table.request(token, m, pin, now)
            await self._save(room, now)
            self._tell(room, now)
            return self.answer(room.table.status_for(token, now), cookie)

    async def take_by_pin(self, request: Request, code: str) -> JSONResponse:
        """Unknown table, wrong name, wrong PIN, no PIN and locked: same work, same answer."""
        self.check_origin(request)
        self.limit("takeover", request)
        m = parse(PinTakeover, await read_json(request))
        room = self.rooms.get(digest(code))
        attempt = None
        if room:
            async with room.turn() as now:
                self._alive(room)
                if room.table.person(self.token(request)):
                    raise Refused("already_member")
                attempt = room.table.pin_attempt(m.name, now)
                await self._save(room, now)  # the guess is counted on disk before it is checked
                self._tell(room, now)
        pid, pin = attempt or ("", ["00" * 16, ""])
        hashed = await self.scrypt(m.pin, pin[0])
        if not room:
            raise Refused("not_found")
        async with room.turn() as now:
            self._alive(room)
            token, cookie = self.identity(request)
            room.table.pin_result(pid, pin, hashed, token, now)
            return await self._taken(room, token, cookie, now)

    async def take_by_secret(self, request: Request, code: str) -> JSONResponse:
        self.check_origin(request)
        self.limit("takeover", request)
        m = parse(MoveTakeover, await read_json(request))
        room = self.room(code)
        async with room.turn() as now:
            self._alive(room)
            if room.table.person(self.token(request)):
                raise Refused("already_member")
            token, cookie = self.identity(request)
            room.table.move_here(m.secret, token, now)
            return await self._taken(room, token, cookie, now)

    async def _taken(self, room: Room, token: str, cookie: str | None, now: float) -> JSONResponse:
        await self._save(room, now)
        self._tell(room, now)
        return self.answer(room.table.status_for(token, now), cookie)

    def _alive(self, room: Room) -> None:
        if room.key not in self.rooms:  # closed while we waited for the lock
            raise Refused("not_found")

    # --- the socket ---

    async def socket(self, ws: WebSocket, code: str) -> None:
        ip = self.ip(ws)
        try:
            self.check_origin(ws)
            self.limit("connect", ws)
            token = self.token(ws)
            room = self.room(code)
            person = room.table.who(token)
            if not person:
                raise Refused("not_found")  # the same answer as for a table that does not exist
            if self.ips[ip] >= self.config.max_sockets_ip or self.ips.total() >= self.config.max_sockets:
                raise Refused("slow_down")
        except Refused as e:
            await ws.send_denial_response(refusal(e))
            return
        sock = Sock(ws, token, person.id)
        self.ips[ip] += 1
        try:
            await ws.accept()
            async with room.turn() as now:
                self._alive(room)
                person = room.table.who(token) or person  # they may have got a seat, or got up, since
                sock.person = person.id
                mine = [s for s in room.socks if s.person == person.id]
                for old in mine[:max(0, len(mine) + 1 - self.config.max_tabs)]:
                    room.socks.remove(old)
                    old.kill(4002)
                room.socks.append(sock)
                if timer := room.leaving.pop(person.id, None):
                    timer.cancel()
                if person.id in room.table.people:  # somebody who only watches does not keep a table alive that nobody plays at
                    room.active = now
                if room.table.set_online(person.id, True, now):
                    await self._save(room, now)
                self._tell(room, now)  # also drops this socket if the person was removed meanwhile
            jobs = [asyncio.create_task(c) for c in (self._read(room, sock), sock.write(), sock.stop.wait())]
            try:
                done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for job in jobs:
                    job.cancel()
                results = await asyncio.gather(*jobs, return_exceptions=True)
            for r in results:
                if isinstance(r, Exception) and not isinstance(r, (RuntimeError, TimeoutError)) \
                        and type(r).__name__ not in ("WebSocketDisconnect", "ClientDisconnected"):
                    _log_error("socket", r)
        except Refused:
            pass
        finally:
            self.ips[ip] -= 1
            if not self.ips[ip]:
                del self.ips[ip]
            if sock in room.socks:  # no lock needed, nothing here waits
                room.socks.remove(sock)
            if room.key in self.rooms and sock.person in room.table.online and not any(s.person == sock.person for s in room.socks):
                self._leaves(room, sock.person)
            elif room.key in self.rooms and room.small() != room.table.small:  # an older connection is their newest now
                self._spawn("screen", self._screen(room))
            with suppress(Exception):  # already closed by the other side
                await ws.close(sock.close_code)

    async def _screen(self, room: Room) -> None:
        async with room.turn() as now:
            if room.key in self.rooms and room.small() != room.table.small:
                self._tell(room, now)

    async def _read(self, room: Room, sock: Sock) -> None:
        strikes = 0
        while True:
            event = await sock.ws.receive()
            if event["type"] != "websocket.receive":
                return
            text = event.get("text")
            if text is None or len(text.encode()) > MAX_BYTES:
                sock.close_code = 1009 if text else 1003
                return
            try:
                raw = json.loads(text)
            except (ValueError, RecursionError):
                raw = None
            # Kept apart from commands: a ping waits for no lock, costs no message, and says nothing about being here.
            ping = type(raw) is dict and raw.keys() == {"type", "t"} and raw["type"] == "ping" \
                and type(raw["t"]) in (int, float) and abs(raw["t"]) < 2**53
            screen = type(raw) is dict and raw.keys() == {"type", "small"} and raw["type"] == "screen" and type(raw["small"]) is bool  # the same goes for this
            if screen:
                sock.small = raw["small"]  # in any case, so that what counts is the last word. Said too often, it is told with the next state
            if not self.limiter.take("ping" if ping else "screen" if screen else "message", f"{room.key}{sock.person}"):
                strikes += 1
                if strikes > 50:
                    sock.close_code = 1008
                    return
                if not ping and not screen:
                    sock.reply({"re": _id(raw), "error": "slow_down"})
            elif ping:
                sock.pong = json.dumps({"type": "pong", "t": raw["t"], "now": int(time.time() * 1000)})
                sock.wake.set()
            elif screen:
                self._spawn("screen", self._screen(room))
            else:
                # Its own task, so that pings behind it need not wait, and it is finished even if this socket dies now.
                # Tasks start in the order they were made, so commands keep their order.
                self._spawn("command", self._command(room, sock, raw))

    async def _check_pin(self, room: Room, sock: Sock, raw: dict) -> Callable | Refused | None:
        """`set_pin` before its turn as a command: the try is counted and stored, and the slow hashing holds up nobody. Returns what is left to do."""
        async with room.turn() as now:
            p = room.table.person(sock.token) if room.key in self.rooms else None
            key = raw.get("key")
            if not p or p.id != sock.person or type(key) is str and room.remembered(sock.token, key, now):
                return None  # _command says what there is to say
            if not self.limiter.take("set_pin", f"{room.key}{sock.person}"):
                return Refused("slow_down")
            try:
                m = parse(SetPin, {k: v for k, v in raw.items() if k not in ("id", "key", "type")})
                was = room.table.pin_change(p.id, m, now)
            except Refused as e:
                return e
            if was:
                try:
                    await self._save(room, now)
                except Exception as e:
                    _log_error("command", e)
                    return Refused("server")
                self._tell(room, now)
        hashed = await self.scrypt(m.old, was[0]) if was else None
        pin = await self.new_pin(m.pin)
        return lambda person, raw, now: room.table.pin_changed(person, was, hashed, pin, now) or {}

    async def _command(self, room: Room, sock: Sock, raw: object) -> None:
        checked = await self._check_pin(room, sock, raw) if type(raw) is dict and raw.get("type") == "set_pin" else None
        async with room.turn() as now:
            p = room.table.who(sock.token) if room.key in self.rooms else None
            if not p or p.id != sock.person:
                return sock.kill(4001)
            re_id = _id(raw)
            if re_id is None:
                return sock.reply({"re": None, "error": "invalid"})
            del raw["id"]
            keyed, key = "key" in raw, raw.pop("key", None)
            if keyed and not (type(key) is str and 8 <= len(key) <= 40):
                return sock.reply({"re": re_id, "error": "invalid"})
            if known := room.remembered(sock.token, key, now):
                return sock.reply({"re": re_id, **known})
            if (kind := raw.get("type")) in ("chat", "throw") and not self.limiter.take(kind, f"{room.key}{sock.person}"):
                return sock.reply({"re": re_id, "error": "slow_down"})
            try:
                room.table.tick(now)  # a turn that ran out a moment ago is over, whoever gets here first
                try:
                    if isinstance(checked, Refused):
                        raise checked
                    do = checked or (room.table.watch_command if p.id in room.table.watchers else room.table.command)
                    answer = {"ok": True, **do(p.id, raw, now)}
                except Refused as e:
                    answer = {"error": e.code}
            except Exception as e:
                _log_error("command", e)
                await self._undo(room, now)
                answer = {"error": "server"}
            else:
                try:
                    await self._save(room, now)  # undoes it by itself if it fails
                except Exception as e:
                    _log_error("command", e)
                    answer = {"error": "server"}
            if room.key not in self.rooms:
                return
            p = room.table.who(sock.token) or p  # with `watch` they are somebody else now
            try:
                self._tell(room, now, p.id)
            except Exception:
                sock.kill(1011)  # or the browser would wait for an answer that never comes
                raise
            if room.table.who(sock.token) is None:
                return  # they left
            if "ok" in answer:
                answer["version"] = room.sent[p.id][1]
            if key and answer.get("error") != "server":
                room.remember(sock.token, key, answer, now)
            sock.reply({"re": re_id, **answer})
            if kind == "throw" and "ok" in answer:
                self._throw(room, p.id, raw["person"], raw["item"])
                self._throw_back(room, raw["person"], p.id)


# --- plumbing -------------------------------------------------------------------------------

def _id(raw: object) -> int | str | None:
    """The number a page gave its command, so that every answer finds the button it belongs to."""
    i = raw.get("id") if type(raw) is dict else None
    return i if type(i) in (int, str) and len(str(i)) <= 40 else None


def _cancel_timers(room: Room) -> None:
    for timer in (room.timer, *room.leaving.values(), *(timer for _, timer in room.bots.values())):
        if timer:
            timer.cancel()


def _away(room: Room, now: float) -> float:
    """Seconds since the host was last connected."""
    since = room.table.host_away_since
    return 0 if since is None else now - since


def _log_error(where: str, e: BaseException) -> None:
    """Type and place only. Messages and tracebacks can carry cards, names or codes."""
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    at = f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"
    log.error("%s failed: %s at %s", where, type(e).__name__, at)


def _notify(text: str) -> None:
    if path := os.environ.get("NOTIFY_SOCKET"):
        with suppress(OSError), socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(text.encode(), "\0" + path[1:] if path[0] == "@" else path)


def refusal(e: Refused) -> JSONResponse:
    return JSONResponse({"error": e.code}, STATUS[e.code])


async def read_json(request: Request) -> object:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            raise Refused("too_big")
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise Refused("invalid") from None


class Harden:
    """Outermost layer: headers on every response, errors included, and no exception text in the log."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        started = False
        cache = "no-store" if scope["path"].startswith("/api") else "no-cache"
        extra = [(k.lower().encode(), v.encode()) for k, v in {**HEADERS, "Cache-Control": cache}.items()]

        async def send_hardened(message):
            nonlocal started
            if message["type"] in ("http.response.start", "websocket.http.response.start"):
                started = True
                names = {k for k, _ in extra}
                message["headers"] = [h for h in message.get("headers", []) if h[0].lower() not in names] + extra
            await send(message)

        try:
            await self.app(scope, receive, send_hardened)
        except Exception as e:
            _log_error(scope["type"], e)
            if scope["type"] == "http" and not started:
                await refusal(Refused("server"))(scope, receive, send_hardened)


def create_app(config: Config) -> Harden:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # uvicorn logs the path of every request and socket, and the path holds the table code.
        logging.getLogger("uvicorn.access").disabled = True
        for name in ("uvicorn.error", "websockets"):
            logging.getLogger(name).setLevel(logging.WARNING)
        app.state.server = server = Server(config)
        server.start()
        with suppress(ValueError, RuntimeError):  # not the main thread, as in tests
            asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, server.backup)
            asyncio.get_running_loop().add_signal_handler(signal.SIGUSR2, server.hold)
        jobs = [asyncio.create_task(server.janitor()), asyncio.create_task(server.watchdog())]
        _notify("READY=1")
        yield
        _notify("STOPPING=1")
        for job in jobs:
            job.cancel()
        await server.stop()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan, redirect_slashes=False)

    @app.exception_handler(Refused)
    async def on_refused(request: Request, e: Refused):
        return refusal(e)

    @app.exception_handler(HTTPException)
    async def on_http(request: Request, e: HTTPException):
        return refusal(Refused({404: "not_found", 405: "method"}.get(e.status_code, "invalid")))

    @app.exception_handler(Exception)
    async def on_bug(request: Request, e: Exception):
        return refusal(Refused("server"))

    @app.get("/")
    @app.get("/t/{code}")
    async def page():
        return FileResponse(STATIC / "index.html")

    @app.get("/healthz")
    async def healthz(request: Request):
        # Caddy's requests come from this machine too, but it always says for whom.
        if (request.client.host if request.client else "") not in ("127.0.0.1", "::1") or "x-forwarded-for" in request.headers:
            raise Refused("not_found")
        health = await app.state.server.health()
        return JSONResponse(health, 200 if health["ok"] else 503)

    @app.post("/api/tables")
    async def create(request: Request):
        return await app.state.server.create(request)

    @app.post("/api/practice")
    async def practice(request: Request):
        return await app.state.server.practice(request)

    @app.get("/api/t/{code}")
    async def status(request: Request, code: str):
        return await app.state.server.status(request, code)

    @app.post("/api/t/{code}/request")
    async def ask(request: Request, code: str):
        return await app.state.server.ask(request, code)

    @app.post("/api/t/{code}/pin")
    async def take_by_pin(request: Request, code: str):
        return await app.state.server.take_by_pin(request, code)

    @app.post("/api/t/{code}/move")
    async def take_by_secret(request: Request, code: str):
        return await app.state.server.take_by_secret(request, code)

    @app.websocket("/api/t/{code}/ws")
    async def socket(ws: WebSocket, code: str):
        await app.state.server.socket(ws, code)

    app.mount("/static", StaticFiles(directory=STATIC))
    return Harden(app)


def uvicorn_options(config: Config) -> dict:
    return dict(host="127.0.0.1", port=config.port, workers=1, access_log=False, log_level="warning",
                proxy_headers=False, server_header=False, ws_max_size=MAX_BYTES, ws_max_queue=8,
                ws_per_message_deflate=False, limit_concurrency=1000, timeout_graceful_shutdown=5)


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.WARNING)
    _config = Config.from_env()
    uvicorn.run(create_app(_config), **uvicorn_options(_config))
