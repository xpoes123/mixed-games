import json
import sqlite3
import stat
import time

import pytest

from tools import new_tables as N

NOW = 1_000_000.0


def log(path, *tables):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE events (tbl TEXT, seq INTEGER, event TEXT NOT NULL, PRIMARY KEY (tbl, seq)) WITHOUT ROWID")
    for i, (at, title, names, *more) in enumerate(tables):
        events = [{"event": "create", "title": title}, *({"event": "join", "name": n} for n in names), *({"event": e} for e in more)]
        db.executemany("INSERT INTO events VALUES (?,?,?)", [(f"t{i}", s, json.dumps({**e, "seq": s, "at": int(at * 1000)})) for s, e in enumerate(events, 1)])
    db.commit()
    return db


def test_only_new_open_tables_that_are_old_enough():
    db = log(":memory:", (NOW - 500, "Old", ["Ana"]), (NOW - 90, "Bots", ["A", "B"], "close"), (NOW - 60, "Friday", ["Maya", "Leo"]), (NOW - 5, "Later", ["Priya"]))
    lines, upto = N.new_tables(db, int((NOW - 100) * 1000), NOW)
    assert lines == ['Maya opened "Friday", 2 at the table'] and upto == int((NOW - 60) * 1000)
    assert N.new_tables(db, upto, NOW + 60)[0] == ['Priya opened "Later"']


def test_a_name_cannot_mention_or_link():
    assert N.plain("@everyone <http://x.y> `a` [b](c)") == "everyone http x.y a b c"
    assert N.plain("José's Friday") == "José's Friday" and N.plain("@@") == "?"


def test_told_once_and_again_if_it_failed(tmp_path):
    now, out, told, command = time.time(), tmp_path / "out", tmp_path / "told", tmp_path / "say"
    log(tmp_path / "log.db", (now - 60, "Friday", ["Maya"]))

    def run(script):
        command.write_text(f"#!/bin/sh\n{script}\n")
        command.chmod(command.stat().st_mode | stat.S_IXUSR)
        N.main(str(tmp_path / "log.db"), str(told), str(command))

    run(f'echo "$2" >> {out}')
    assert not out.exists()  # there before the first run
    told.write_text(str(int((now - 100) * 1000)))
    with pytest.raises(Exception):
        run("exit 1")
    run(f'echo "$1: $2" >> {out}')
    run(f'echo "$1: $2" >> {out}')
    assert out.read_text() == 'New poker table: Maya opened "Friday"\n'


def test_a_table_whose_game_is_over_already_is_not_told():
    db = log(":memory:", (NOW - 60, "Friday", ["Maya"]))
    for seq, on in ((3, True), (4, False), (5, True)):
        db.execute("INSERT INTO events VALUES ('t0', ?, ?)", (seq, json.dumps({"event": "finish", "on": on, "seq": seq})))
        assert bool(N.new_tables(db, 0, NOW)[0]) == (not on)
