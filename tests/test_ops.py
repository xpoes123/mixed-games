"""Health, backups and what a restore gives back."""
import json
import re
import sqlite3
import stat

import pytest

from poker.store import Store
from test_server_helpers import act, actor, site, table, wait_for
from tools import backup as tool


def test_health_is_for_this_machine_and_holds_only_counts(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        ps[0].do("start")
        r = s.http.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"ok": True, "boot": s.server.boot, "tables": 1, "practice": 0, "done": 0, "hands": 1, "sockets": 3, "skipped": 0, "voided": 0, "held": 0, "busy": 0}
        outside = s.http.get("/healthz", headers={"X-Forwarded-For": "203.0.113.9"})  # what Caddy sends
        nowhere = s.http.get("/nope")
        assert (outside.status_code, outside.content) == (nowhere.status_code, nowhere.content) == (404, b'{"error":"not_found"}')


def test_health_says_when_the_disk_is_full(tmp_path, monkeypatch):
    real, full = Store.save, [False]

    def save(self, *a):
        if full[0]:
            raise sqlite3.OperationalError("database or disk is full")
        real(self, *a)

    monkeypatch.setattr(Store, "save", save)
    with site(tmp_path / "p.db") as s:
        ps = table(s, 2)
        ps[0].do("start")
        full[0] = True
        before = [(p["id"], p["stack"]) for p in ps[0].states[-1]["people"]]
        assert act(actor(ps), "call")["error"] == "server"
        assert s.http.get("/healthz").status_code == 503
        full[0] = False
        assert [(p["id"], p["stack"]) for p in ps[0].states[-1]["people"]] == before
        assert act(actor(ps), "call").get("ok")  # nothing was lost, the same turn goes on
        assert s.http.get("/healthz").status_code == 200


def test_backup_and_restore_in_the_middle_of_a_hand(tmp_path):
    db = tmp_path / "live" / "p.db"
    with site(db) as s:
        ps = table(s, 3)
        ps[0].do("start")
        act(actor(ps), "raise", 60)
        room = s.room(ps[0].code)
        state, hand = room.table.dump()
        salts = set(re.findall(r'"([0-9a-f]{32})"', json.dumps(hand)))
        assert len(salts) >= 52
        s.server.store.backup(str(tmp_path / "b.db"))
        start = {p.id: p.stack for p in room.table.people.values()}
        raw = (tmp_path / "b.db").read_bytes()
        assert not [x for x in salts if x.encode() in raw], "a sealed card is in the backup"
        assert stat.S_IMODE((tmp_path / "b.db").stat().st_mode) == 0o600 and not list(tmp_path.glob("*.part"))
        assert act(actor(ps), "call").get("ok")  # the game goes on
    made = tool.make(db, "manual", 0)  # the server is stopped: the tool reads the file itself
    assert "1 unfinished hands without cards" in tool.check(made)
    assert stat.S_IMODE(made.stat().st_mode) == stat.S_IMODE(made.parent.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in made.iterdir())
    raw = b"".join(f.read_bytes() for f in made.iterdir())
    assert not [x for x in salts if x.encode() in raw]

    db.write_bytes(b"ruined")
    tool.restore(db, made, 0)
    with site(db) as s:
        assert s.http.get("/healthz").json() | {"boot": 0} == {"ok": True, "boot": 0, "tables": 1, "practice": 0, "done": 0, "hands": 0, "sockets": 0, "skipped": 0, "voided": 1, "held": 0, "busy": 0}
        for p in ps:
            p.site = s
            p.open()
        last = ps[0].states[-1]
        assert last["hand"] is None or last["hand"]["done"]
        assert {p["id"]: p["stack"] for p in last["people"]} == start == dict.fromkeys(start, 1000)  # bets returned
        assert sum(r["net"] for r in last["ledger"]) == 0 and last["table"]["status"] == "paused"
        ps[0].do("start")
        wait_for(lambda: actor(ps))  # and play goes on


def test_only_the_newest_backups_are_kept(tmp_path, monkeypatch):
    with site(tmp_path / "p.db") as s:
        table(s, 2)
    names = iter(f"20270101-0000{i:02}" for i in range(99))
    monkeypatch.setattr(tool.time, "strftime", lambda _: next(names))
    for _ in range(17):
        tool.make(tmp_path / "p.db", "nightly", 0)
    tool.make(tmp_path / "p.db", "deploy", 0)
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert len(kept) == 15 and kept[0].startswith("deploy") and kept[1] == "nightly-20270101-000003"


def test_a_failed_backup_leaves_nothing(tmp_path):
    (tmp_path / "p.db").write_bytes(b"not a database at all" * 100)
    with pytest.raises(sqlite3.DatabaseError):
        tool.make(tmp_path / "p.db", "nightly", 0)
    assert not list((tmp_path / "backups").iterdir())
