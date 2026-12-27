"""A bad network on this machine: one listening port per player, in front of a server. Used by netlab.py.

Bytes arrive late, in bursts, or never, but always in order, as TCP would deliver them. Everything is drawn from a seed.
All `rtt` values are round trips in seconds; each direction gets half. `speed` runs the whole network that many times faster.

  delay, jitter   per direction
  stall           a lost packet: this chunk and everything behind it waits for the resend
  rate            bytes per second
  handshake       round trips before the first byte of a connection gets through (TCP and TLS)
Faults, by themselves (`fault_every`) or on request:
  cut             both ends see the connection close
  half            the connection looks open to both sides, but nothing passes any more, in either direction
  deaf, mute      the same in one direction only: deaf loses server -> player, mute loses player -> server
  outage          nothing passes for a while. Old connections come back late ("freeze") or never ("dead"); new ones wait
"""
import asyncio
import random
import socket
import time
from dataclasses import dataclass, replace

UP, DOWN = "up", "down"
CHUNK = 16 * 1024
WINDOW = 64 * 1024  # bytes under way before the sender has to wait


@dataclass(frozen=True)
class Profile:
    name: str
    rtt: float = .012
    jitter: float = .004  # mean of an exponential, per direction
    stall: float = 0.0    # chance per chunk
    stall_s: tuple = (.2, .6)
    rate: float = 6e6
    handshake: int = 2
    fault_every: float = 0.0  # seconds between faults, on average. 0: never
    faults: tuple = ("cut", "half", "deaf", "mute", "outage")
    outage_s: tuple = (.5, 4)

    def trip(self, rng: random.Random, size: int = 0, speed: float = 1) -> float:
        """One direction, without queueing behind earlier chunks. A message bigger than a chunk can lose any of its chunks."""
        t = self.rtt / 2 + rng.expovariate(1 / self.jitter) if self.jitter else self.rtt / 2
        t += max(rng.uniform(*self.stall_s) if rng.random() < self.stall else 0 for _ in range(1 + size // CHUNK))
        return (t + size / self.rate) / speed


PROFILES = {
    "wifi": Profile("wifi"),
    "lte": Profile("lte", rtt=.08, jitter=.012, stall=.01, rate=1.5e6),
    "train": Profile("train", rtt=.3, jitter=.04, stall=.05, stall_s=(.2, 1.2), rate=2.5e5, fault_every=12),
}


def calm(p: Profile) -> Profile:
    """The same line without faults that come by themselves, for measuring one planned fault at a time."""
    return replace(p, fault_every=0)


class Requests:
    """Rewrites the heads of the HTTP requests in one upward stream: the server's own origin, and a separate address for
    each player, as Caddy would pass on. A foreign Origin is left alone. After an upgrade the bytes pass untouched."""

    def __init__(self, mine: str, server: str, address: str):
        self.mine, self.server, self.address = mine, server, address
        self.buf, self.body, self.raw = b"", 0, False

    def feed(self, data: bytes) -> bytes:
        self.buf += data
        out = b""
        while self.buf:
            if self.raw:
                out, self.buf = out + self.buf, b""
            elif self.body:
                part, self.buf = self.buf[:self.body], self.buf[self.body:]
                self.body -= len(part)
                out += part
            else:
                end = self.buf.find(b"\r\n\r\n")
                if end < 0:
                    break
                head, self.buf = self.buf[:end].decode("latin-1"), self.buf[end + 4:]
                out += self._head(head)
        return out

    def _head(self, head: str) -> bytes:
        first, *lines = head.split("\r\n")
        kept = []
        for line in lines:
            key, _, value = line.partition(":")
            key, value = key.lower(), value.strip()
            if key == "content-length":
                self.body = int(value)
            if key == "upgrade":
                self.raw = True
            if key == "host":
                line = f"Host: {self.server}"
            if key == "origin" and value == f"http://{self.mine}":
                line = f"Origin: http://{self.server}"
            if key != "x-forwarded-for":
                kept.append(line)
        return "\r\n".join([first, *kept, f"X-Forwarded-For: {self.address}", "", ""]).encode("latin-1")


class Conn:
    def __init__(self, port: int):
        self.port = port  # the player's own end
        self.lost = set()  # directions in which nothing passes any more
        self.writers: list[asyncio.StreamWriter] = []
        self.gone = asyncio.Event()

    def abort(self) -> None:
        for w in self.writers:
            w.transport.abort()
        self.gone.set()


class Link:
    """One player's line. Give the player `base` instead of the server's address."""

    def __init__(self, server_port: int, profile: Profile, seed, address: str, speed: float = 1):
        self.server_port, self.profile, self.speed, self.address = server_port, profile, speed, address
        self.rng = {d: random.Random(f"{seed}/{d}") for d in (UP, DOWN)}
        self.weather_rng = random.Random(f"{seed}/weather")
        self.conns: set[Conn] = set()
        self.tasks: set[asyncio.Task] = set()
        self.up = asyncio.Event()
        self.up.set()
        self.quiet = False  # no new faults for now
        self.faults: list[tuple[float, str]] = []
        self.back_at = 0.0  # when the last outage ended, by time.time()
        self.port, self.base, self.listener, self._weather = 0, "", None, None

    async def open(self, port: int = 0) -> "Link":
        self.listener = await asyncio.start_server(self._accept, "127.0.0.1", port, limit=16 * 1024)
        self.port = self.listener.sockets[0].getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        if self.profile.fault_every:
            self._weather = asyncio.create_task(self._bad_weather())
        return self

    async def close(self) -> None:
        self.listener.close()
        for c in list(self.conns):
            c.abort()
        tasks = [t for t in (*self.tasks, self._weather) if t]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def lost(self, port: int) -> bool:
        """Is the connection from this local port one of the dead ones?"""
        return any(c.port == port and c.lost for c in self.conns)

    # --- faults ---

    async def _bad_weather(self) -> None:
        p, rng = self.profile, self.weather_rng
        while True:
            await asyncio.sleep(rng.expovariate(1 / p.fault_every) / self.speed)
            what = rng.choice(p.faults)
            kind, seconds = rng.choice(("freeze", "dead", "cut")), rng.uniform(*p.outage_s)
            if self.quiet:
                continue
            if what == "outage":
                await self.outage(seconds / self.speed, kind)
            else:
                self.fault(what)

    def fault(self, what: str) -> None:
        self.faults.append((time.time(), what))
        for c in list(self.conns):
            if what == "cut":
                c.abort()
            else:
                c.lost |= {"half": {UP, DOWN}, "deaf": {DOWN}, "mute": {UP}}[what]

    def down(self, kind: str = "dead") -> None:
        self.up.clear()
        if kind != "freeze":
            self.fault({"cut": "cut", "dead": "half"}[kind])
        else:
            self.faults.append((time.time(), "freeze"))

    def restore(self) -> float:
        self.back_at = time.time()
        self.up.set()
        return self.back_at

    async def outage(self, seconds: float, kind: str) -> None:
        self.down(kind)
        try:
            await asyncio.sleep(seconds)
        finally:
            self.restore()

    # --- bytes ---

    async def _accept(self, reader, writer) -> None:
        self.tasks.add(task := asyncio.current_task())
        conn = Conn(writer.get_extra_info("peername")[1])
        conn.writers.append(writer)
        self.conns.add(conn)
        try:
            await self.up.wait()
            # A small buffer towards the server, so that a slow line pushes back on it as a real one would.
            sock = socket.socket()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32 * 1024)
            sock.setblocking(False)
            try:
                await asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", self.server_port))
                up_reader, up_writer = await asyncio.open_connection(sock=sock, limit=16 * 1024)
            except OSError:
                sock.close()
                return  # the server is down: the player sees a refused connection
            conn.writers.append(up_writer)
            if conn.gone.is_set():
                return
            head = Requests(f"127.0.0.1:{self.port}", f"127.0.0.1:{self.server_port}", self.address)
            pumps = [asyncio.create_task(self._pump(conn, UP, reader, up_writer, head)),
                     asyncio.create_task(self._pump(conn, DOWN, up_reader, writer, None))]
            try:
                # A connection that lost a direction stays until somebody else ends it.
                while not all(p.done() for p in pumps) and not conn.gone.is_set():
                    await asyncio.wait([*(p for p in pumps if not p.done()), gone := asyncio.create_task(conn.gone.wait())],
                                       return_when=asyncio.FIRST_COMPLETED)
                    gone.cancel()
                    if any(p.done() for p in pumps) and not conn.lost:
                        break
            finally:
                for p in pumps:
                    p.cancel()
                await asyncio.gather(*pumps, return_exceptions=True)
        except asyncio.CancelledError:
            pass
        finally:
            conn.abort() if conn.lost or conn.gone.is_set() else [w.close() for w in conn.writers]
            self.conns.discard(conn)
            self.tasks.discard(task)

    async def _pump(self, conn: Conn, way: str, reader, writer, head: Requests | None) -> None:
        queue: asyncio.Queue = asyncio.Queue()
        room = asyncio.Event()
        room.set()
        flying = 0
        loop, rng, p = asyncio.get_running_loop(), self.rng[way], self.profile

        async def deliver() -> None:
            nonlocal flying
            while True:
                at, data = await queue.get()
                if (wait := at - loop.time()) > 0:
                    await asyncio.sleep(wait)
                await self.up.wait()
                if way not in conn.lost:
                    if not data:
                        return
                    writer.write(data)
                    await writer.drain()
                elif not data:
                    await conn.gone.wait()  # the goodbye is lost as well
                flying -= len(data)
                room.set()

        out = asyncio.create_task(deliver())
        try:
            last = loop.time() + (p.handshake * p.rtt / self.speed if way == UP else 0)
            while True:
                try:
                    data = await reader.read(CHUNK)
                except OSError:
                    data = b""
                if data and head:
                    data = head.feed(data)
                    if not data:
                        continue
                last = max(last + len(data) / p.rate / self.speed, loop.time() + p.trip(rng, len(data) - 1, self.speed))
                queue.put_nowait((last, data))
                if not data:
                    break
                flying += len(data)
                if flying > WINDOW:
                    room.clear()
                    await room.wait()
            await out
        except OSError:
            pass
        finally:
            out.cancel()
