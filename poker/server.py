"""HTTP, WebSocket, cookies, headers and rate limits around table.py and store.py.

Run with `python -m poker.server`. One process only: tables live in memory, SQLite is the backup.
Order for every change, all under the table's lock: change the table, store it, then tell people.
"""
import asyncio
import ipaddress
import json
import logging
import os
import re
import secrets
import time
from collections import Counter, OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from poker.store import Store
from poker.table import (Clock, MoveTakeover, NewTable, PinTakeover, Refused, SeatRequest, Table, digest, hash_pin,
                         parse)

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
# burst, then this many per second. Everything is per IP except message and chat, which are per person.
LIMITS = {"status": (60, 5), "create": (10, 1 / 360), "request": (10, 1 / 30), "takeover": (10, 1 / 60),
          "connect": (30, 1), "message": (20, 5), "chat": (5, 0.5)}


@dataclass(frozen=True)
class Config:
    db: str = "data/poker.db"
    origin: str = "https://poker.djiang.xyz"
    insecure_cookies: bool = False  # local http only
    port: int = 7795
    clock: Clock = Clock()
    limits: dict = field(default_factory=lambda: LIMITS)
    max_tables: int = 200
    max_sockets: int = 500
    max_sockets_ip: int = 30
    max_tabs: int = 4  # sockets per person; the oldest is dropped
    idle_seconds: float = 48 * 3600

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
    """One connection. Holds only the newest state, so a slow reader costs a bounded amount of memory."""

    def __init__(self, ws: WebSocket, token: str, person: str):
        self.ws, self.token, self.person = ws, token, person
        self.fresh = True  # has not been sent a state yet
        self.replies: deque[str] = deque(maxlen=50)
        self.state: str | None = None
        self.wake, self.stop = asyncio.Event(), asyncio.Event()
        self.close_code = 1000

    def reply(self, msg: dict) -> None:
        self.replies.append(json.dumps(msg))
        self.wake.set()

    def push(self, state: str) -> None:
        self.state, self.fresh = state, False
        self.wake.set()

    def kill(self, code: int) -> None:
        self.replies.clear()
        self.state, self.close_code = None, code
        self.stop.set()

    async def write(self) -> None:
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.replies or self.state:
                if self.replies:
                    text = self.replies.popleft()
                else:
                    text, self.state = self.state, None
                await asyncio.wait_for(self.ws.send_text(text), 10)


class Room:
    def __init__(self, key: str, table: Table, active: float):
        self.key, self.table, self.active = key, table, active
        self.lock = asyncio.Lock()
        self.socks: list[Sock] = []
        self.sent: dict[str, tuple[str, int]] = {}  # person -> the last state they were sent, and its version
        self.timer: asyncio.TimerHandle | None = None


class Server:
    def __init__(self, config: Config):
        self.config = config
        self.limiter = Limiter(config.limits)
        self.rooms: dict[str, Room] = {}  # by SHA-256 of the table code; the code itself is never kept
        self.ips: Counter[str] = Counter()
        self.tasks: set[asyncio.Task] = set()
        self.scrypt_slots = asyncio.Semaphore(2)
        self.cookie = "id" if config.insecure_cookies else "__Host-id"
        self.store: Store | None = None

    def start(self) -> None:
        self.store = Store(self.config.db)
        now = time.time()
        for key, state, hand in self.store.load():
            try:
                self.rooms[key] = room = Room(key, self._load(state, hand, now), state["active"])
                self._set_timer(room)
            except Exception as e:
                _log_error("load table", e)

    def stop(self) -> None:
        for room in self.rooms.values():
            if room.timer:
                room.timer.cancel()
        self.store.close()

    def _load(self, state: dict, hand: dict | None, now: float) -> Table:
        try:
            return Table.load(state, hand, self.config.clock, now)
        except Exception as e:
            if not hand:
                raise
            _log_error("load hand", e)
            table = Table.load(state, None, self.config.clock, now)
            table.void_hand(now)
            return table

    # --- changing a table. Call these with room.lock held ---

    def _save(self, room: Room, now: float) -> None:
        room.active = now
        if room.table.closed:
            self._drop(room)
            return
        try:
            state, hand = room.table.dump()
            self.store.save(room.key, {**state, "active": now}, hand)
        except Exception:
            if room.key in self.rooms:
                self._undo(room, now)  # never get ahead of the disk
            raise

    def _undo(self, room: Room, now: float) -> None:
        """Something unexpected broke half way: go back to the last stored state."""
        state, hand = self.store.get(room.key)
        old, room.table = room.table, self._load(state, hand, now)
        room.table.online, room.table.host_away_since = old.online, old.host_away_since
        room.table.deadline = state["deadline"]

    def _tell(self, room: Room, now: float) -> None:
        """Send each person their own view, and only if it changed: a change you cannot see must not reach you
        as an identical message whose timing says something happened."""
        for s in list(room.socks):
            if (p := room.table.person(s.token)) is None or p.id != s.person:
                room.socks.remove(s)
                s.kill(4001)
        by_person: dict[str, list[Sock]] = {}
        for s in room.socks:
            by_person.setdefault(s.person, []).append(s)
        for pid, socks in by_person.items():
            view = room.table.view_for(pid, now)
            text = json.dumps(view)
            last, version = room.sent.get(pid, ("", 0))
            changed = text != last
            if changed or any(s.fresh for s in socks):
                version = max(version + 1, int(now * 1000))  # rises across restarts too
                room.sent[pid] = text, version
                message = json.dumps({**view, "version": version, "now": int(now * 1000)})
                for s in socks:
                    if changed or s.fresh:
                        s.push(message)
        room.sent = {pid: last for pid, last in room.sent.items() if pid in by_person}
        self._set_timer(room)

    def _set_timer(self, room: Room) -> None:
        if room.timer:
            room.timer.cancel()
            room.timer = None
        now = time.time()
        if room.key in self.rooms and (at := room.table.next_event(now)) is not None:
            room.timer = asyncio.get_running_loop().call_later(max(0.0, at - now) + 0.001, self._spawn, room)

    def _spawn(self, room: Room) -> None:
        task = asyncio.create_task(self._on_timer(room))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _on_timer(self, room: Room) -> None:
        async with room.lock:
            if room.key not in self.rooms:
                return
            now = time.time()
            active = room.active
            try:
                room.table.tick(now)
                self._save(room, now)
            except Exception as e:
                _log_error("timer", e)
                self._undo(room, now)
                if room.table.hand:
                    room.table.void_hand(now)
                    self._save(room, now)
            if not room.socks:
                room.active = active  # a table playing on by itself still expires
            self._tell(room, now)

    def _drop(self, room: Room) -> None:
        self.rooms.pop(room.key, None)
        self.store.delete(room.key)
        if room.timer:
            room.timer.cancel()
        for s in room.socks:
            s.kill(4001)
        room.socks = []

    async def janitor(self) -> None:
        while True:
            await asyncio.sleep(60)
            for room in list(self.rooms.values()):
                async with room.lock:
                    if room.active < time.time() - self.config.idle_seconds and room.key in self.rooms:
                        self._drop(room)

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
        if len(self.rooms) >= self.config.max_tables:
            raise Refused("busy")
        token, cookie = self.identity(request)
        code, now = secrets.token_urlsafe(12), time.time()
        room = Room(digest(code), Table.create(m, pin, token, self.config.clock, now), now)
        self._save(room, now)
        self.rooms[room.key] = room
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
        async with room.lock:
            self._alive(room)
            now = time.time()
            token, cookie = self.identity(request)
            room.table.request(token, m, pin, now)
            self._save(room, now)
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
            async with room.lock:
                self._alive(room)
                if room.table.person(self.token(request)):
                    raise Refused("already_member")
                now = time.time()
                attempt = room.table.pin_attempt(m.name, now)
                self._save(room, now)  # the guess is counted on disk before it is checked
                self._tell(room, now)
        pid, pin = attempt or ("", ["00" * 16, ""])
        hashed = await self.scrypt(m.pin, pin[0])
        if not room:
            raise Refused("not_found")
        async with room.lock:
            self._alive(room)
            now = time.time()
            token, cookie = self.identity(request)
            room.table.pin_result(pid, pin, hashed, token, now)
            return self._taken(room, token, cookie, now)

    async def take_by_secret(self, request: Request, code: str) -> JSONResponse:
        self.check_origin(request)
        self.limit("takeover", request)
        m = parse(MoveTakeover, await read_json(request))
        room = self.room(code)
        async with room.lock:
            self._alive(room)
            if room.table.person(self.token(request)):
                raise Refused("already_member")
            now = time.time()
            token, cookie = self.identity(request)
            room.table.move_here(m.secret, token, now)
            return self._taken(room, token, cookie, now)

    def _taken(self, room: Room, token: str, cookie: str | None, now: float) -> JSONResponse:
        self._save(room, now)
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
            person = room.table.person(token)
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
            async with room.lock:
                self._alive(room)
                mine = [s for s in room.socks if s.person == person.id]
                for old in mine[:max(0, len(mine) + 1 - self.config.max_tabs)]:
                    room.socks.remove(old)
                    old.kill(4002)
                room.socks.append(sock)
                now = time.time()
                room.table.set_online(person.id, True, now)
                room.active = now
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
            async with room.lock:
                if sock in room.socks:
                    room.socks.remove(sock)
                if room.key in self.rooms and not any(s.person == sock.person for s in room.socks):
                    now = time.time()
                    room.table.set_online(sock.person, False, now)
                    self._tell(room, now)
            try:
                await ws.close(sock.close_code)
            except Exception:
                pass  # already closed by the other side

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
            if not self.limiter.take("message", f"{room.key}{sock.person}"):
                strikes += 1
                if strikes > 50:
                    sock.close_code = 1008
                    return
                sock.reply({"re": None, "error": "slow_down"})
                continue
            await self._message(room, sock, text)

    async def _message(self, room: Room, sock: Sock, text: str) -> None:
        try:
            raw = json.loads(text)
            re_id = raw.pop("id")
            if type(re_id) not in (int, str) or len(str(re_id)) > 40:
                raise ValueError
        except (ValueError, KeyError, AttributeError, TypeError, RecursionError):
            return sock.reply({"re": None, "error": "invalid"})
        if raw.get("type") == "chat" and not self.limiter.take("chat", f"{room.key}{sock.person}"):
            return sock.reply({"re": re_id, "error": "slow_down"})
        async with room.lock:
            now = time.time()
            p = room.table.person(sock.token) if room.key in self.rooms else None
            if not p or p.id != sock.person:
                return sock.kill(4001)
            try:
                room.table.tick(now)  # a turn that ran out a moment ago is over, whoever gets here first
                try:
                    answer = {"ok": True, **room.table.command(p.id, raw, now)}
                except Refused as e:
                    answer = {"error": e.code}
                self._save(room, now)
            except Exception as e:
                _log_error("command", e)
                self._undo(room, now)
                answer = {"error": "server"}
            sock.reply({"re": re_id, **answer})
            if room.key in self.rooms:
                self._tell(room, now)


# --- plumbing -------------------------------------------------------------------------------

def _log_error(where: str, e: BaseException) -> None:
    """Type and place only. Messages and tracebacks can carry cards, names or codes."""
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    at = f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"
    log.error("%s failed: %s at %s", where, type(e).__name__, at)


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
        janitor = asyncio.create_task(server.janitor())
        yield
        janitor.cancel()
        server.stop()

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

    @app.post("/api/tables")
    async def create(request: Request):
        return await app.state.server.create(request)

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
