"""Shared by the server and privacy tests: a real uvicorn on a real port, and players that keep every byte they get."""
import asyncio
import contextlib
import json
import threading
import time
from collections import deque
from collections.abc import Sequence

import httpx
import uvicorn
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from poker import server as srv
from poker.table import Clock

ORIGIN = "https://poker.djiang.xyz"
STAKES = {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10}
FREE = {k: (10**6, 10**6) for k in srv.LIMITS}
NO_WAIT = {"gap": 0, "many": 10**6, "within": 0, "pause": 0}  # between emotes, and between throws
FAST = Clock(turn=30, bank=30, between_hands=0.4, see=.3, saw=.3)


class Ahead:
    """The server's clock in tests with a real server: the real one, and as far ahead as Site.skip() has put it. Goes back at the start of each test (conftest.py)."""
    by = 0.

    def time(self):
        return time.time() + self.by

    def __getattr__(self, name):
        return getattr(time, name)


AHEAD = srv.time = Ahead()
SHOWING = ("deal", "throw", "look")  # see Hand.waiting: the hand goes on by itself, and nobody is asked anything


class Site:
    """The app as production runs it, apart from the port and whatever config a test overrides."""

    def __init__(self, db, **config):
        config = {"limits": FREE, "cool": NO_WAIT, "clock": FAST, "idle_seconds": 3600, "away_after": 0.05, **config}
        self.config = srv.Config(db=str(db), **config)
        self.app = srv.create_app(self.config)
        options = {**srv.uvicorn_options(self.config), "port": 0}
        self.uvicorn = uvicorn.Server(uvicorn.Config(self.app, **options))
        self.thread = threading.Thread(target=self.uvicorn.run, daemon=True)
        self.thread.start()
        wait_for(lambda: self.uvicorn.started or not self.thread.is_alive())
        assert self.uvicorn.started, "server did not start"
        self.port = self.uvicorn.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.http = httpx.Client(base_url=self.url, timeout=10, limits=httpx.Limits(keepalive_expiry=2))  # the server hangs up after 5 seconds: a request at that very moment would fail

    @property
    def server(self) -> srv.Server:
        return self.app.app.state.server

    def room(self, code):
        return self.server.rooms[srv.digest(code)]

    def skip(self, hand):
        """`hand`: what the players see of one. Where all that happens next is that some time runs out - its end is shown, the next street comes - that is now. Nothing is left
        out: each such time is a step of its own, with its own messages. While anybody may act or answer, or once the table is further than `hand`, it does nothing."""
        async def step():
            for room in list(self.server.rooms.values()):
                async with room.lock:
                    t, now = room.table, srv.time.time()
                    if hand["done"]:
                        waits = not t.hand and t.next_at is not None and not t.choosing and not t.flip and t.history and t.history[-1]["hand"] == hand["hand"]
                    else:
                        waits = t.hand and t.hand.id == hand["hand"] and t.hand.turn == hand["turn"] and t.hand.waiting in SHOWING
                    if waits and (at := t.next_event(now)) is not None and now < at < now + 60:
                        AHEAD.by += at - now
                        self.server._set_timer(room)
        asyncio.run_coroutine_threadsafe(step(), self.uvicorn.servers[0].get_loop()).result(10)

    def stop(self):
        self.http.close()
        self.uvicorn.should_exit = True
        self.thread.join(15)
        assert not self.thread.is_alive()


@contextlib.contextmanager
def site(db, **config):
    s = Site(db, **config)
    try:
        yield s
    finally:
        s.stop()


def wait_for(check, seconds=8, idle=None):
    """`idle`: called as long as it is not there yet, see Site.skip."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := check():
            return result
        if idle:
            idle()
        time.sleep(0.003)
    raise AssertionError("timed out waiting")


class States(Sequence):
    """Every state somebody was sent. Only the newest few are kept as read, the others as text and read anew: as Python objects those of an evening take some 400 MB."""

    def __init__(self):
        self.texts, self.read = [], deque(maxlen=4)

    def append(self, text, state):
        self.read.append((text, state))
        self.texts.append(text)

    def _of(self, text):
        return next((state for t, state in reversed(tuple(self.read)) if t is text), None) or json.loads(text)

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, i):
        return [self._of(t) for t in self.texts[i]] if isinstance(i, slice) else self._of(self.texts[i])

    def __iter__(self):
        return (self._of(t) for t in list(self.texts))

    def __delitem__(self, i):
        del self.texts[i]


class Player:
    def __init__(self, site: Site, name="Maya", cookie=None):
        self.site, self.name, self.cookie = site, name, cookie
        self.code = self.ws = None
        self.got: list[str] = []  # every body and every frame, as received
        self.replies: dict = {}
        self.states = States()
        self.pongs: list[dict] = []
        self.throws: list[dict] = []
        self.bends: list[dict] = []
        self.emotes: list[dict] = []
        self.waits: list[dict] = []
        self.closed = None
        self.next_id = 0

    # HTTP

    def headers(self, origin=ORIGIN):
        h = {"Origin": origin} if origin else {}
        if self.cookie:
            h["Cookie"] = f"__Host-id={self.cookie}"
        return h

    def http(self, method, path, body=None, origin=ORIGIN):
        r = self.site.http.request(method, path, headers=self.headers(origin),
                                   content=None if body is None else json.dumps(body))
        self.got.append(r.text)
        if "set-cookie" in r.headers:
            self.cookie = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
        return r

    def create(self, **over):
        r = self.http("POST", "/api/tables", {"title": "Friday", "name": self.name, "stack": 1000, "pin": "135790",
                                              "stakes": STAKES, "games": ["nlhe"], "rotate_every": 6,
                                              "run_twice": "off", **over})  # tests of running it twice turn it on
        assert r.status_code == 200, r.text
        self.code = r.json()["code"]
        return self

    def ask(self, code, **over):
        self.code = code
        return self.http("POST", f"/api/t/{code}/request", {"name": self.name, "stack": 1000, **over})

    def status(self, code=None):
        return self.http("GET", f"/api/t/{code or self.code}")

    # WebSocket

    def open(self, code=None):
        self.ws = connect(f"ws://127.0.0.1:{self.site.port}/api/t/{code or self.code}/ws", origin=ORIGIN,
                          additional_headers={"Cookie": f"__Host-id={self.cookie}"} if self.cookie else {},
                          compression=None, max_size=None, legacy=True)
        self.closed = None
        n = len(self.states)
        threading.Thread(target=self._read, args=(self.ws,), daemon=True).start()
        wait_for(lambda: len(self.states) > n or self.closed)
        return self

    def _read(self, ws):
        try:
            for text in ws:
                self.got.append(text)
                m = json.loads(text)
                if m.get("type") == "state":
                    self.states.append(text, m)
                elif m.get("type") == "pong":
                    self.pongs.append(m)
                elif m.get("type") == "throw":
                    self.throws.append(m)
                elif m.get("type") == "peel_at":
                    self.bends.append(m)
                elif m.get("type") == "emote":
                    self.emotes.append(m)
                elif m.get("type") == "wait":
                    self.waits.append(m)
                else:
                    self.replies[m["re"]] = m
        except ConnectionClosed:
            pass
        self.closed = ws.close_code or 1006

    def post(self, type, **fields):
        self.next_id += 1
        self.ws.send(json.dumps({"id": self.next_id, "type": type, **fields}))
        return self.next_id

    def send(self, type, **fields):
        n = self.post(type, **fields)
        return wait_for(lambda: self.replies.get(n))

    def do(self, type, **fields):
        r = self.send(type, **fields)
        assert r.get("ok"), r
        return r

    @property
    def state(self):
        return self.states[-1]

    def wait(self, check, seconds=8):
        return wait_for(lambda: check(self.state) and self.state, seconds)

    @property
    def id(self):
        return self.state["you"]["id"]

    def close(self):
        if self.ws:
            self.ws.close()


def join(host: Player, name, **over) -> Player:
    p = Player(host.site, name)
    r = p.ask(host.code, **over)
    assert r.json()["status"] == "pending", r.text
    request = wait_for(lambda: next((r for r in host.state["requests"] if r["name"] == name), None))
    host.do("approve", request=request["id"])
    return p.open()


def table(site, n=3, **over) -> list[Player]:
    """A host and n-1 approved players, all connected."""
    host = Player(site, "Maya").create(**over).open()
    players = [host, *(join(host, name) for name in ["Leo", "Priya", "Sam", "Noor", "Kim"][:n - 1])]
    for p in players:
        for x in p.state["you"]["sides"]:
            if x["ask"]:
                p.do("side_answer", terms=x["terms"], ok=True)
    return players


def actor(players):
    """The player to act, once everyone has the same turn."""
    def find():
        hands = [p.state["hand"] for p in players]
        if any(h is None or h["done"] for h in hands) or len({(h["hand"], h["turn"]) for h in hands}) != 1:
            return None
        return next((p for p in players if "legal" in p.state), None)
    return wait_for(find)


def act(p: Player, action, amount=None, state=None):
    hand = (state or p.state)["hand"]
    extra = {} if amount is None else {"amount": amount}
    return p.send("act", hand=hand["hand"], turn=hand["turn"], action=action, **extra)
