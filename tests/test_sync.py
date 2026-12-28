"""Staying in step on bad networks: turn ids, safe resends, versions, pings, the deadline, dropped connections, restarts.

`Net` runs the real Server in one event loop with sockets, time and cards we hold, so every run with the same seed is the same run.
"""
import asyncio
import json
import random
import sqlite3
import time
from concurrent.futures import Future

import pytest

from poker import engine
from poker import server as srv
from poker import table as mod
from poker.table import Clock, NewTable, Table, digest, parse
from test_gamelog import read, replay
from test_server_helpers import FREE, ORIGIN, Player, act, actor, join, site, table, wait_for
from test_table import NOW, host, make, move, person


class HeldTime:
    def __init__(self):
        self.now = 1_700_000_000.0

    def time(self):
        return self.now

    monotonic = time


class Inline:
    """An executor without a thread."""

    def submit(self, call, *args):
        f = Future()
        try:
            f.set_result(call(*args))
        except Exception as e:
            f.set_exception(e)
        return f

    def shutdown(self):
        pass


class Wire:
    """What Server.socket needs of a WebSocket. `up` is what the server reads, `down` what it wrote."""

    def __init__(self, cookie):
        self.headers, self.cookies = {"origin": ORIGIN}, {"__Host-id": cookie}
        self.client = type("", (), {"host": "9.9.9.9"})
        self.up, self.down, self.code = asyncio.Queue(), [], None

    async def accept(self):
        pass

    async def receive(self):
        return await self.up.get()

    async def send_text(self, text):
        self.down.append(text)

    async def send_denial_response(self, response):
        self.code = response.status_code

    async def close(self, code):
        self.code = self.code or code


class Net:
    def __init__(self, tmp_path, monkeypatch, **config):
        self.time = HeldTime()
        monkeypatch.setattr(srv, "time", self.time)
        self.config = srv.Config(db=str(tmp_path / "p.db"), limits=FREE, max_sockets_ip=1000, **{"away_after": 0, **config})
        self.code, self.tasks, self.wires, self.server = "C" * 16, [], [], None
        self.start()

    def start(self):
        self.server = srv.Server(self.config)
        self.server.disk = self.server.log_disk = Inline()
        self.server.start()

    @property
    def room(self):
        return self.server.rooms[digest(self.code)]

    @property
    def table(self):
        return self.room.table

    async def seat(self, n, **over):
        """A table with n people whose cookies are easy to say again."""
        m = parse(NewTable, {"title": "T", "name": "P0", "stack": 1000, "pin": "123456", "stakes": {}, "games": ["nlhe"], **over})
        cookies = [str(i) * 43 for i in range(n)]
        t = Table.create(m, ["00", "x"], digest(cookies[0]), self.config.clock, self.time.now)
        for i in range(1, n):
            t._record_join(t._seat(digest(cookies[i]), f"P{i}", i, 1000, None), self.time.now, by=t.host, resumes=None)
        room = self.server.rooms[digest(self.code)] = srv.Room(digest(self.code), t, self.time.now)
        await self.server._save(room, self.time.now)
        return cookies

    async def open(self, cookie):
        wire = Wire(cookie)
        self.wires.append(wire)
        self.tasks.append(asyncio.create_task(self.server.socket(wire, self.code)))
        await self.settle()
        return wire

    async def settle(self, rounds=25):
        for _ in range(rounds):
            await asyncio.sleep(0)

    async def ring(self):
        """The table's timer, if it is due by our clock."""
        if digest(self.code) in self.server.rooms and (at := self.table.next_event(self.time.now)) is not None and at <= self.time.now:
            await self.server._on_timer(self.room)

    async def stop(self):
        for w in self.wires:
            w.up.put_nowait({"type": "websocket.disconnect"})
        await self.settle()
        await self.server.stop()
        await asyncio.gather(*self.tasks)
        self.tasks, self.wires = [], []


def say(wire, **m):
    wire.up.put_nowait({"type": "websocket.receive", "text": json.dumps(m)})


def heard(wire, re=None):
    out = [json.loads(t) for t in wire.down]
    return out if re is None else [m for m in out if m.get("re") == re]


def newest(wire):
    return [m for m in heard(wire) if m.get("type") == "state"][-1]


def netted(test):
    """Run an async test with a Net."""
    def run(tmp_path, monkeypatch):
        async def go():
            net = Net(tmp_path, monkeypatch, clock=Clock(turn=30, bank=0))
            await test(net)
            await net.stop()
        asyncio.run(go())
    run.__name__ = test.__name__
    return run


# --- rule 1: the turn id ---

def test_turn_id_is_new_for_every_decision_and_the_same_for_all():
    t, seen = make(3), set()
    assert t.view_for(t.host, NOW)["turn_id"] is None
    host(t, "start")
    while t.hand:
        ids = {t.view_for(p, NOW)["turn_id"] for p in t.people}
        assert len(ids) == 1 and not ids & seen and None not in ids
        seen |= ids
        move(t, "check" if t.hand.legal()["check"] else "call")
    assert t.view_for(t.host, NOW)["turn_id"] is None


def test_act_by_turn_id():
    t = make(3)
    host(t, "start")

    def send(p, **m):
        try:
            return t.command(p.id, {"type": "act", "action": "call", **m}, NOW)
        except srv.Refused as e:
            return e.code

    old, p = t.turn_id, t._actor()
    assert send(p) == send(p, hand=t.hand_id) == send(p, turn=0) == "invalid"
    assert send(p, turn_id="x") == send(p, turn_id=old, turn=5) == send(p, turn_id=old, hand="x") == "stale"
    # Wrong turn ids get the same answer from everyone, so they probe nothing.
    assert {send(q, turn_id=x) for q in t.people.values() for x in ("x", t.hand_id + ":1", t.hand_id)} == {"stale"}
    assert send(p, turn_id=old) == {}
    assert send(p, turn_id=old) == send(t._actor(), turn_id=old) == "stale"


# --- rules 2 and 3: resends and versions ---

@netted
async def test_a_key_sent_again_repeats_the_answer(net):
    a, b, *_ = await net.seat(3)
    wire, other = await net.open(a), await net.open(b)
    say(wire, id=1, key="k" * 8, type="chat", text="once")
    say(wire, id=2, key="k" * 8, type="chat", text="once")  # while the first is still being worked on
    say(other, id=1, key="k" * 8, type="chat", text="mine")  # the same key from somebody else is theirs
    await net.settle()
    wire.up.put_nowait({"type": "websocket.disconnect"})
    again = await net.open(a)
    say(again, id="x", key="k" * 8, type="chat", text="once")
    await net.settle()
    [first], [second], [third] = heard(wire, 1), heard(wire, 2), heard(again, "x")
    assert first["ok"] and first["version"] == second["version"] == third["version"]
    assert [c["text"] for c in net.table.chat] == ["once", "mine"]
    assert newest(again)["version"] > first["version"]


@netted
async def test_errors_are_repeated_but_not_those_worth_trying_again(net):
    a, _ = await net.seat(2)
    wire = await net.open(a)
    net.server.limiter = srv.Limiter({**FREE, "chat": (0, 0)})
    say(wire, id=1, key="aaaaaaaa", type="chat", text="x")
    say(wire, id=2, key="bbbbbbbb", type="rebuy_cancel")
    await net.settle()
    net.server.limiter = srv.Limiter(FREE)
    save = net.server.store.save
    net.server.store.save = lambda *_: 1 / 0
    say(wire, id=3, key="cccccccc", type="rebuy", amount=5)
    await net.settle()
    net.server.store.save = save
    say(wire, id=4, key="aaaaaaaa", type="chat", text="x")
    say(wire, id=5, key="cccccccc", type="rebuy", amount=5)
    say(wire, id=6, key="bbbbbbbb", type="rebuy_cancel")
    for n, key in enumerate(("short", "x" * 41, 12345678, None)):
        say(wire, id=10 + n, key=key, type="sit_in")
    await net.settle()
    assert [heard(wire, i)[0].get("error", "ok") for i in (1, 2, 3, 4, 5, 6)] == ["slow_down", "no_rebuy", "server", "ok", "ok", "no_rebuy"]
    assert all(heard(wire, 10 + n) == [{"re": 10 + n, "error": "invalid"}] for n in range(4))
    assert net.table.people[net.table.host].stack == 1005


@netted
async def test_remembered_answers_are_few_and_short_lived(net):
    a, _ = await net.seat(2)
    wire = await net.open(a)
    for i in range(200):
        say(wire, id=i, key=f"key-{i:04}", type="chat", text=str(i))
        await net.settle(6)
    assert len(net.room.answers[digest(a)]) == srv.KEYS
    say(wire, id="kept", key="key-0199", type="chat", text="199")
    say(wire, id="old", key="key-0001", type="chat", text="1")
    await net.settle()
    assert [c["text"] for c in net.table.chat][-2:] == ["199", "1"]
    net.time.now += srv.KEY_SECONDS + 1
    net.room.remember("somebody else", "key-0000", {}, net.time.now)
    assert set(net.room.answers) == {"somebody else"}


@netted
async def test_the_state_comes_before_the_answer(net):
    cookies = await net.seat(2)
    wires = [await net.open(c) for c in cookies]
    say(wires[0], id=1, type="start")
    await net.settle()
    for n in range(2, 6):
        w = next(w for w in wires if "legal" in newest(w))
        st = newest(w)
        say(w, id=n, type="act", turn_id=st["turn_id"], action="check" if st["legal"]["check"] else "call")
        await net.settle()
        seen = heard(w)
        at = next(i for i, m in enumerate(seen) if m.get("re") == n)
        before = [m for m in seen[:at] if m.get("type") == "state"][-1]
        assert before["version"] == seen[at]["version"] and before["turn_id"] != st["turn_id"]


@netted
async def test_a_command_is_finished_when_its_socket_dies(net):
    a, b = await net.seat(2)
    wire, other = await net.open(a), await net.open(b)
    await net.room.lock.acquire()
    say(wire, id=1, key="12345678", type="chat", text="last words")
    await net.settle()
    wire.up.put_nowait({"type": "websocket.disconnect"})
    await net.settle()
    net.room.lock.release()
    await net.settle()
    assert newest(other)["chat"][-1]["text"] == "last words"
    wire = await net.open(a)
    say(wire, id=2, key="12345678", type="chat", text="last words")
    await net.settle()
    assert heard(wire, 2)[0]["version"] <= newest(wire)["version"] and len(net.table.chat) == 1


@netted
async def test_an_answer_never_names_a_version_this_tab_has_not_seen(net):
    a, _ = await net.seat(2)
    first, _ = await net.open(a), await net.open(a)
    say(first, id=1, type="sit_in")  # changes nothing
    await net.settle()
    assert heard(first, 1)[0]["version"] == newest(first)["version"]


# --- privacy ---

@netted
async def test_a_moved_seat_takes_no_answers_along(net):
    """The answer to `move` holds a secret. Neither the new device nor the old one gets the other's by saying its key."""
    a, b = await net.seat(2)
    wire = await net.open(a)
    say(wire, id=1, key="movemove", type="move")
    await net.settle()
    secret = heard(wire, 1)[0]["secret"]
    net.table.move_here(secret, digest("9" * 43), net.time.now)
    phone, other = await net.open("9" * 43), await net.open(b)
    for w in (phone, other):
        say(w, id=2, key="movemove", type="sit_in")
    say(wire, id=3, key="movemove", type="move")
    await net.settle()
    assert wire.code == 4001 and not heard(wire, 3)
    assert all(set(heard(w, 2)[0]) == {"re", "ok", "version"} and secret not in "".join(w.down) for w in (phone, other))


@netted
async def test_others_hear_nothing_of_resends_probes_and_pings(net):
    a, b, c = await net.seat(3)
    wires = [await net.open(x) for x in (a, b, c)]
    say(wires[0], id=1, type="start")
    await net.settle()
    turn = next(w for w in wires if "legal" in newest(w))
    others = [w for w in wires if w is not turn]
    say(turn, id=2, key="samesame", type="act", turn_id=newest(turn)["turn_id"], action="call")
    await net.settle()
    counts = [len(w.down) for w in wires]
    say(turn, id=3, key="samesame", type="act", turn_id=newest(turn)["turn_id"], action="fold")
    say(turn, id=4, type="act", turn_id="x", action="fold")
    say(turn, type="ping", t=1)
    for w in others:
        say(w, id=3, key="samesame", type="act", turn_id="x", action="fold")
    await net.settle()
    assert [len(w.down) - n for w, n in zip(wires, counts)] == [3 if w is turn else 1 for w in wires]
    assert heard(turn, 3)[0]["ok"] and all(heard(w, 3) == [{"re": 3, "error": "stale"}] for w in others)


# --- rule 4: ping ---

@netted
async def test_ping_waits_for_nothing_and_changes_nothing(net):
    a, _ = await net.seat(2)
    wire = await net.open(a)
    net.server.limiter = srv.Limiter({**FREE, "ping": (5, 0), "message": (5, 0)})
    before = json.dumps(net.table.dump())
    await net.room.lock.acquire()
    say(wire, id=1, type="sit_in")
    for t in (1, 2.5, 3):
        say(wire, type="ping", t=t)
        await net.settle()
    assert [m for m in heard(wire) if m.get("type") == "pong"] == [{"type": "pong", "t": t, "now": int(net.time.now * 1000)} for t in (1, 2.5, 3)]
    assert not heard(wire, 1) and json.dumps(net.table.dump()) == before
    net.room.lock.release()
    for t in range(10):
        say(wire, type="ping", t=t)
    await net.settle()
    assert sum(m.get("type") == "pong" for m in heard(wire)) <= 5
    for i in range(2, 5):
        say(wire, id=i, type="sit_in")  # pings used up none of these
    await net.settle()
    assert all(heard(wire, i)[0].get("ok") for i in range(1, 5))
    n = len(wire.down)
    for junk in ({"type": "ping", "t": "x"}, {"type": "ping", "t": True}, {"type": "ping"}):
        say(wire, **junk)
        await net.settle()
    assert [json.loads(x) for x in wire.down[n:]] == [{"re": None, "error": "invalid"}, *[{"re": None, "error": "slow_down"}] * 2]
    say(wire, id=9, type="sit_in")
    await net.settle()
    assert heard(wire, 9) == [{"re": 9, "error": "slow_down"}]  # or the button on the page would wait for an answer that never comes


# --- the deadline ---

@pytest.mark.parametrize("early", [True, False])
def test_an_action_read_before_the_deadline_counts_however_long_the_table_is_busy(tmp_path, monkeypatch, early):
    @netted
    async def run(net):
        cookies = await net.seat(3)
        wires = [await net.open(c) for c in cookies]
        say(wires[0], id=1, type="start")
        await net.settle()
        w = next(w for w in wires if "legal" in newest(w))
        st = newest(w)
        await net.room.lock.acquire()
        net.time.now = st["timer"]["bank_deadline"] / 1000 + (-0.01 if early else 0.01)
        if not early:
            ring = asyncio.create_task(net.server._on_timer(net.room))
        say(w, id=2, type="act", turn_id=st["turn_id"], action="call")
        await net.settle()
        net.time.now += 3
        if early:
            ring = asyncio.create_task(net.server._on_timer(net.room))
            await net.settle()
        net.room.lock.release()
        await ring
        await net.settle()
        [r] = heard(w, 2)
        assert r.get("error", "ok") == ("ok" if early else "stale")
        assert next(p for p in newest(w)["people"] if p["id"] == st["you"]["id"])["sitting_out"] is not early
    run(tmp_path, monkeypatch)


# --- coming and going ---

def test_changing_network_does_not_flicker(tmp_path):
    with site(tmp_path / "p.db", away_after=0.4) as s:
        host, leo, priya = table(s, 3)
        time.sleep(0.1)
        n = len(priya.got)
        leo.close()
        leo.open()  # the old one died first
        old = leo.ws
        leo.open()  # the new one came first
        old.close()
        time.sleep(0.6)
        assert len(priya.got) == n
        leo.close()
        priya.wait(lambda st: not next(p for p in st["people"] if p["name"] == "Leo")["connected"])
        assert len(priya.got) == n + 1


@pytest.mark.parametrize("gone", [True, False])
def test_who_timed_out_while_disconnected_sits_in_again(gone):
    t = make(3, Clock(turn=30, bank=0))
    host(t, "start")
    p = t._actor()
    if gone:
        t.set_online(p.id, False, NOW + 1)
    t.tick(NOW + 29.9)
    assert t._actor() is p, "no more time"
    t.tick(NOW + 30)
    assert t._actor() is not p and p.sitting_out, "and no less"
    t = Table.load(*json.loads(json.dumps(t.dump())), t.clock, NOW + 31)
    t.set_online(p.id, False, NOW + 31)
    assert t.set_online(p.id, True, NOW + 32) is gone
    p = t.people[p.id]
    assert p.sitting_out is not gone
    t.command(p.id, {"type": "sit_out"}, NOW + 33)  # by choice stays by choice
    t.set_online(p.id, False, NOW + 34)
    assert not t.set_online(p.id, True, NOW + 35) and p.sitting_out


def test_planned_restart(tmp_path):
    with site(tmp_path / "p.db", away_after=2) as s:
        ps = table(s, 3)
        ps[0].do("start")
        actor(ps)
        before = [p.state for p in ps]
        key = "abcdefgh"
        assert ps[0].send("chat", key=key, text="x").get("ok")
    assert [wait_for(lambda p=p: p.closed) for p in ps] == [1012] * 3
    with site(tmp_path / "p.db", away_after=2) as s:
        ps[0].site = s
        ps[0].open()
        st = ps[0].state
        assert all(p["connected"] for p in st["people"]), "the others are given time to come back"
        assert st["boot"] != before[0]["boot"] and st["version"] > before[0]["version"] and st["turn_id"] == before[0]["turn_id"]
        ps[0].wait(lambda st: not any(p["connected"] for p in st["people"][1:]))


# --- slow disks and slow sockets ---

def test_a_slow_disk_holds_up_neither_pings_nor_other_tables(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        real = s.server.store.save

        def slow(*args):
            time.sleep(0.5)
            real(*args)

        s.server.store.save = slow
        n = a.post("chat", text="x")
        start = time.time()
        a.ws.send(json.dumps({"type": "ping", "t": 7}))
        wait_for(lambda: a.pongs)
        assert time.time() - start < 0.2 and n not in a.replies
        assert Player(s).status(a.code).status_code == 200 and time.time() - start < 0.4
        assert wait_for(lambda: a.replies.get(n))["ok"]
        s.server.store.save = real


def test_only_the_newest_state_waits_but_every_answer_does():
    async def run():
        sent, gate = [], asyncio.Event()

        class Slow:
            async def send_text(self, text):
                await gate.wait()
                sent.append(text)

        sock = srv.Sock(Slow(), "t", "p")
        writer = asyncio.create_task(sock.write())
        for i in range(50):
            sock.push(f"state {i}")
            sock.reply({"re": i})
            await asyncio.sleep(0)
        gate.set()
        for _ in range(300):
            await asyncio.sleep(0)
        assert [json.loads(x)["re"] for x in sent if x[0] == "{"] == list(range(50))
        assert [x for x in sent if x[0] != "{"][-1] == "state 49" and len(sent) < 55
        for i in range(srv.MAX_REPLIES + 1):
            sock.reply({"re": i})
        assert sock.stop.is_set() and sock.close_code == 1013 and not sock.replies
        writer.cancel()
    asyncio.run(run())


# --- everything at once ---

class Browser:
    """Does what docs/API.md tells a page to do, over a network that delays, doubles, reorders and cuts."""

    def __init__(self, net, cookie, rng):
        self.net, self.cookie, self.rng = net, cookie, rng
        self.wires = []  # [wire, messages read so far, messages on their way up]
        self.state, self.waiting, self.answers = None, {}, {}
        self.n, self.pressed = 0, {}

    def too_late(self, m):
        """The server remembers for two minutes, so nothing but an action is sent again after that."""
        return m["type"] != "act" and self.net.time.now > self.pressed[m["key"]] + 110

    async def connect(self):
        self.wires.append([await self.net.open(self.cookie), 0, []])
        self.read()
        self.waiting = {k: m for k, m in self.waiting.items() if not self.too_late(m)}
        for m in self.waiting.values():
            self.wires[-1][2].append(m)

    def cut(self):
        wire, _, _ = self.wires.pop(self.rng.randrange(len(self.wires)))  # what was on its way is lost
        wire.up.put_nowait({"type": "websocket.disconnect"})

    def read(self):
        for w in self.wires:
            wire, seen, _ = w
            for text in wire.down[seen:]:
                m = json.loads(text)
                if m.get("type") == "state":
                    if not self.state or m["boot"] != self.state["boot"]:
                        if self.state:  # the server has forgotten its answers
                            self.waiting = {k: c for k, c in self.waiting.items() if c["type"] == "act"}
                        self.state = m
                    elif m["version"] > self.state["version"]:
                        self.state = m
                elif m["re"] in self.waiting:
                    self.answers[m["re"]] = m, self.waiting.pop(m["re"])
                    if m.get("ok"):
                        assert self.state["version"] >= m["version"], "an answer before its state"
                elif m["re"] in self.answers:
                    first = self.answers[m["re"]][0]
                    assert m == first or m.get("error") == "stale", "two different answers to one command"
            w[1] = len(wire.down)

    def press(self):
        st, rng = self.state, self.rng
        self.n += 1
        key = f"{self.cookie[0]}-{self.n:07}"
        roll = rng.random()
        if "legal" in st:
            legal = st["legal"]
            m = {"type": "act", "turn_id": st["turn_id"], "action": "check" if legal["check"] else rng.choice(["fold", "call", "call"])}
            if legal["roll"] and rng.random() < 0.8:
                m = {"type": "roll_offer", "turn_id": st["turn_id"], "call": rng.randint(5, 95)}
            elif legal["raise"] and rng.random() < (0.6 if st["hand"]["street"] == "river" else 0.2):
                m |= {"action": legal["raise"]["kind"], "amount": rng.choice([legal["raise"]["min"], legal["raise"]["min"], legal["raise"]["max"]])}
        elif st["roll"] and roll < 0.7:
            m = {"type": "roll_answer", "turn_id": st["turn_id"], "yes": rng.random() < 0.8}
        elif st["choosing"] and st["choosing"]["yours"] and roll < 0.8:
            m = {"type": "choose_game", "game": rng.choice(st["choosing"]["games"]), "bomb": rng.random() < 0.5}
        elif st["flip"] and roll < 0.7:
            m = {"type": "flip_join", "yes": rng.random() < 0.8}
        elif roll < 0.3:
            m = {"type": "chat", "text": key}
        elif roll < 0.5:
            m = {"type": "rebuy", "amount": int(self.cookie[0]) * 10_000 + self.n}  # an amount nobody else asks for
        elif roll < 0.6 and st["rebuys"] and "rebuy_answer" in st["you"]["can"]:
            m = {"type": "rebuy_answer", "person": st["rebuys"][0]["person"], "ok": True}
        elif roll < 0.8 and st["turn_id"]:
            m = {"type": "act", "turn_id": st["turn_id"], "action": "fold"}  # not our turn, or not any more
        else:
            m = {"type": rng.choice(["sit_in", "sit_in", "sit_in", "sit_out", "pause", "start"])}
            if "flip_start" in st["you"]["can"] and rng.random() < 0.3:
                m = {"type": "flip_start", "amount": rng.randint(1, 300)} if rng.random() < 0.8 else {"type": "flip_cancel"}
        m = {"id": key, "key": key, **m}
        self.waiting[key] = m
        self.pressed[key] = self.net.time.now
        if self.wires:
            rng.choice(self.wires)[2].append(m)

    def deliver(self):
        ways = [w for w in self.wires if w[2]]
        if ways:
            wire, _, way = self.rng.choice(ways)
            m = way.pop(self.rng.randrange(len(way)))  # any order
            if self.too_late(m):
                self.waiting.pop(m["key"], None)
                return
            say(wire, **m)
            if self.rng.random() < 0.2:
                way.append(m)  # and again later


@pytest.mark.parametrize("seed", range(8))
def test_chaos(tmp_path, monkeypatch, seed):
    print("seed", seed)
    rng, cards = random.Random(seed), random.Random(seed)

    class Dealt:  # the same cards in every run with this seed
        SystemRandom = staticmethod(lambda: cards)
        token_hex = staticmethod(lambda n: cards.randbytes(n).hex())

    monkeypatch.setattr(engine, "secrets", Dealt)
    monkeypatch.setattr(mod.secrets, "randbelow", cards.randrange)
    applied, command = [], Table.command

    def spy(self, pid, raw, now):
        extra = command(self, pid, raw, now)
        applied.append((raw["type"], raw.get("turn_id") or raw.get("text") or raw.get("amount")))
        return extra

    monkeypatch.setattr(Table, "command", spy)

    async def run():
        net = Net(tmp_path, monkeypatch, clock=Clock(between_hands=6))
        people = [Browser(net, c, rng) for c in await net.seat(rng.choice([2, 4, 6]), games=["nlhe", "plo"], rotate_every=3,
                                                                     choice=["off", "hand", "orbit"][seed % 3],
                                                                     act_seconds=[30, None][seed % 2], bank_seconds=10, bank_hands=3, bomb=5)]
        for b in people:
            await b.connect()
        say(people[0].wires[0][0], id=0, type="start")
        restarts, cuts, late = 0, 0, 0
        for step in range(4000):
            b, roll = rng.choice(people), rng.random()
            net.time.now += rng.random() * 0.4
            if roll < 0.4:
                turn = next((x for x in people if x.state and "legal" in x.state), b)
                x = turn if rng.random() < 0.6 else b
                if x.state and x.wires and len(x.waiting) < 5:
                    x.press()
            elif roll < 0.9:
                for x in people:
                    x.deliver()
            elif roll < 0.93 and b.wires:
                b.cut()
                cuts += 1
            elif roll < 0.98 and len(b.wires) < 2:
                await b.connect()
            elif roll < 0.985:
                await net.settle()  # nothing lies around in the server that long
                net.time.now += 45
                late += 1
            if roll > 0.999 or step == 2000:
                restarts += 1
                for x in people:
                    while x.wires:
                        x.cut()
                if rng.random() < 0.5:
                    await net.stop()
                else:  # dies on the spot: nothing after the last write
                    for task in (*net.tasks, *net.server.tasks):
                        task.cancel()
                    await asyncio.gather(*net.tasks, return_exceptions=True)
                    net.server.store.close()
                    net.server.gamelog.close()
                    net.tasks, net.wires = [], []
                net.start()
            await net.settle(rng.randrange(12))
            await net.ring()
            if rng.random() < 0.7:
                b.read()
            v = net.table.view_for(net.table.host, net.time.now)
            assert sum(x["net"] for x in v["ledger"]) == 0
            assert sum(p["stack"] for p in v["people"]) + (v["hand"]["pot"] if net.table.hand else 0) == sum(x["stack"] for x in v["ledger"])

        # The network gets better: everyone back, everything answered.
        for b in people:
            while b.wires:
                b.cut()
        await net.settle()
        for b in people:
            await b.connect()
        for _ in range(60):
            for b in people:
                b.deliver()
            await net.settle()
            for b in people:
                b.read()
        for b in people:
            assert not b.waiting
            me = net.table.person(digest(b.cookie))
            fresh = json.loads(json.dumps(net.table.view_for(me.id, net.time.now)))
            assert {k: v for k, v in b.state.items() if k not in ("version", "now", "boot", "release")} == fresh
        once = [x for x in applied if x[0] in ("act", "roll_offer", "chat", "rebuy")]
        assert not {x for x in once if once.count(x) > 1}, "a command was carried out twice"
        for b in people:
            for m, sent in b.answers.values():
                if sent["type"] in ("chat", "rebuy"):
                    assert ((sent["type"], sent.get("text") or sent.get("amount")) in once) == ("ok" in m), "the answer was not true"
        ledger = net.table.view_for(net.table.host, net.time.now)["ledger"]
        hands = net.table.hand_number
        assert hands > 10 and restarts and cuts > 20 and late
        await net.stop()
        return ledger, hands

    ledger, hands = asyncio.run(run())
    [events] = read(tmp_path / "gamelog.db").values()
    lines, wrong = replay(events)
    assert not wrong and [x["net"] for x in lines] == [x["net"] for x in ledger]
    assert sum(e["event"] == "deal" for e in events) == hands
    assert sqlite3.connect(tmp_path / "p.db").execute("SELECT count(*) FROM tables").fetchone() == (1,)


def test_no_timer_rings_after_the_stop(tmp_path, capsys, caplog):
    """The last commands still arm their table's timer. The next start does what was due."""
    async def run():
        server = srv.Server(srv.Config(db=str(tmp_path / "p.db"), origin=ORIGIN))
        server.start()
        due = type("", (), {"next_event": lambda self, now: now, "tick": lambda self, now: rang.append(now)})()
        room = server.rooms["k"] = srv.Room("k", due, time.time())

        async def command():
            await asyncio.sleep(0.02)
            server._set_timer(room)

        server._spawn("command", command())
        await server.stop()
        await asyncio.sleep(0.05)

    rang = []
    asyncio.run(run())
    assert not rang
