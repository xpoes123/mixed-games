"""Rules 2, 8, 9 and 11: what is left in logs, in errors and on disk."""
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import time

import httpx
import pytest

from poker import table as table_mod
from poker.table import Clock
from test_server_helpers import Player, act, actor, join, site, table, wait_for


class Process:
    """`python -m poker.server` exactly as systemd would run it, with its output kept."""

    def __init__(self, tmp_path, port=None):
        self.port = port or free_port()
        self.log = tmp_path / "server.log"
        with self.log.open("a") as out:
            self.proc = subprocess.Popen(
                [sys.executable, "-m", "poker.server"], stdout=out, stderr=subprocess.STDOUT,
                env={**os.environ, "POKER_DB": str(tmp_path / "data" / "p.db"), "POKER_PORT": str(self.port)})
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=10)
        wait_for(self._up, 20)

    def _up(self):
        assert self.proc.poll() is None, self.log.read_text()
        try:
            return self.http.get("/").status_code == 200
        except httpx.TransportError:
            return False

    def end(self, sig=signal.SIGTERM):
        self.http.close()
        self.proc.send_signal(sig)
        self.proc.wait(15)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def secrets_of(players, extra=()):
    out = set(extra)
    for p in players:
        out |= {p.cookie, p.code}
        for text in p.got:
            out |= set(re.findall(r'"salt": "([0-9a-f]{32})"', text))
    return {x for x in out if x}


def finish_hand(players):
    while not players[0].state["hand"]["done"]:
        p = actor(players)
        act(p, "check" if p.state["legal"]["check"] else "call")
        p.wait(lambda st: "legal" not in st or st["hand"]["done"])
        wait_for(lambda: len({(q.state["hand"]["turn"], q.state["hand"]["done"]) for q in players}) == 1)


def test_real_process_logs_nothing_secret_and_survives_kill(tmp_path):
    first = Process(tmp_path)
    second = None
    try:
        host = Player(first, "Maya").create().open()
        leo = join(host, "Leo")
        host.do("start")
        turn = actor([host, leo])
        assert act(turn, "call").get("ok")
        next_up = actor([host, leo])
        before, cards = next_up.state, next(p["cards"] for p in next_up.state["hand"]["players"]
                                            if p["seat"] == next_up.state["you"]["seat"])
        secret = host.do("move")["secret"]
        phone = Player(first)
        phone.http("POST", f"/api/t/{host.code}/move", {"secret": "wrong" + secret})
        phone.http("POST", f"/api/t/{host.code}/pin", {"name": "Maya", "pin": "864209"})
        phone.http("POST", f"/api/t/{host.code}/request", {"name": "Zed", "stack": "bad"})
        phone.http("POST", f"/api/t/{host.code}/request", {"name": "Leo", "back": True})
        assert leo.do("set_pin", pin="975318") and leo.send("set_pin", pin="975319", old="975310")["error"] == "wrong_pin"
        phone.http("GET", f"/api/t/{host.code}/nope")
        for text in ("{", "[]", "\x00", '{"id":1,"type":"act","hand":"' + "9" * 3000 + '"}'):
            host.ws.send(text)
        first.end(signal.SIGKILL)  # no goodbye: only what was stored counts
        second = Process(tmp_path, first.port)
        for p in (host, leo):
            wait_for(lambda p=p: p.closed)
            p.site = second
            p.open()
        after = next_up.state
        assert (after["hand"]["hand"], after["hand"]["turn"]) == (before["hand"]["hand"], before["hand"]["turn"])
        assert next(p["cards"] for p in after["hand"]["players"] if p["seat"] == after["you"]["seat"]) == cards
        assert after["legal"] == before["legal"] and after["version"] > before["version"]
        assert after["timer"]["deadline"] - after["now"] <= 30_000
        assert act(next_up, "check").get("ok")
        finish_hand([host, leo])
        assert leo.post("leave") and wait_for(lambda: leo.closed) == 4001
    finally:
        for p in (first, second):
            if p and p.proc.poll() is None:
                p.end()
    log = first.log.read_text()
    found = [x for x in secrets_of([host, leo], [secret, "864209", "135790", "975318", "975319", "975310", "/api/t"]) if x in log]
    assert not found and not re.search(r"\b[2-9TJQKA][cdhs]\b", log), log
    assert "Traceback" not in log, log


def test_a_bug_reveals_nothing_and_changes_nothing(tmp_path, monkeypatch):
    lines = []

    class Keep(logging.Handler):
        def emit(self, record):
            lines.append(self.format(record))

    with site(tmp_path / "p.db", clock=Clock(turn=0.6, bank=0, between_hands=30)) as s:
        keep = Keep()
        loggers = [logging.getLogger(n) for n in ("", "uvicorn", "uvicorn.error", "uvicorn.access")]
        for lg in loggers:
            lg.addHandler(keep)
        try:
            host, leo = table(s, 2)
            host.do("start")
            turn = actor([host, leo])
            dump = s.room(host.code).table.hand.dump()["decks"][0]

            def broken(self, *a, **k):
                self.turn = 999
                raise RuntimeError(f"deck was {dump['cards']} {dump['salts']} {host.code} {host.cookie}")

            stacks = [p["stack"] for p in host.state["people"]]
            with monkeypatch.context() as m:
                m.setattr(table_mod.Hand, "act", broken)
                assert act(turn, "fold")["error"] == "server"
                # The turn timer hits the same bug. The hand is called off instead of sticking.
                host.wait(lambda st: st["table"]["status"] == "paused")
            assert sum(p["stack"] for p in host.state["people"]) == 2000 and stacks != [1000, 1000]
            monkeypatch.setattr(table_mod.Table, "status_for", broken)
            r = host.status()
            assert (r.status_code, r.json()) == (500, {"error": "server"})
            assert r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"
            assert host.do("start")
        finally:
            for lg in loggers:
                lg.removeHandler(keep)
    text = "\n".join(lines)
    assert "RuntimeError at" in text  # it was noticed
    assert not [x for x in [host.code, host.cookie, *dump["salts"]] if x in text]
    assert not re.search(r"\b[2-9TJQKA][cdhs]\b", text) and "Traceback" not in text


def files(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


def test_database_forgets_the_deck_when_the_hand_ends(tmp_path):
    folder = tmp_path / "data"
    with site(folder / "p.db", clock=Clock(between_hands=30)) as s:
        players = table(s, 3)
        code, room = players[0].code, s.room(players[0].code)
        players[0].do("start")
        actor(players)
        salts = room.table.hand.dump()["decks"][0]["salts"]
        # Many writes first, so copies of the deck are spread over the log and, after a checkpoint, the main file.
        for i in range(30):
            players[i % 3].do("chat", text=f"line {i}")
        s.server.store.db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchall()
        for i in range(5):
            players[i % 3].do("chat", text=f"more {i}")
        during = b"".join(files(folder).values())
        assert all(x.encode() in during for x in salts), "the scan must be able to find them"
        for name in files(folder):
            assert (folder / name).stat().st_mode & 0o777 == 0o600, name
        # One folds, so there are cards nobody may ever see again.
        folder_ = actor(players)
        assert act(folder_, "fold").get("ok")
        folder_.wait(lambda st: "legal" not in st)
        finish_hand(players)
        public = json.dumps([players[0].state["history"], players[1].state["history"]])
        shown = {x for x in salts if x in public}
        assert 5 <= len(shown) < 12
        time.sleep(0.05)
        left = b"".join(files(folder).values())
        assert not [x for x in salts if x not in shown and x.encode() in left]
        folded = {c["salt"]: c["card"] for p in room.table.own[folder_.id]["players"] if p["seat"] == folder_.state["you"]["seat"]
                  for c in p["cards"]}
        assert folded and not any(x.encode() in left for x in folded)
        assert not any(x.encode() in left for p in players for x in (p.cookie, code))  # only hashes, ever
        assert b"135790" not in left
    assert not [x for x in salts if x not in shown and x.encode() in b"".join(files(folder).values())]


def test_a_second_process_cannot_open_the_same_database(tmp_path):
    from poker.store import Store
    with site(tmp_path / "p.db"):
        with pytest.raises(Exception, match="locked"):
            Store(str(tmp_path / "p.db"))
