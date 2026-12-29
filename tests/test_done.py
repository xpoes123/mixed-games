"""The host ends the game: when that happens, that nothing moves after it, who sees the results, a restart, a slip, and the table after."""
import json
import time

import pytest

from poker import server as srv
from poker.done import AFTER, next_code
from poker.table import COMMANDS, NewTable, Refused, Table, digest
from test_evening import go, reload
from test_gamelog import check_fields, replay
from test_server_helpers import Player, site, table, wait_for
from test_table import NOW, add, code, host, make, person
from test_watch import ask, let_in


def say(t, i, type, now=NOW, **m):
    return t.command(person(t, i).id, {"type": type, **m}, now)


def seen(t, i=0, now=NOW):
    return t.view_for(person(t, i).id, now)


def ended(n=3, **over):
    t = make(n, **over)
    host(t, "start")
    host(t, "finish", on=True)
    now = go(t, NOW)
    t.tick(now)
    assert t.over
    return t, now


def test_the_hand_is_played_and_its_end_seen_before_it_is_over():
    t = make(3)
    host(t, "start")
    host(t, "finish", on=True)
    assert seen(t)["done"] == {"at": int(NOW * 1000), "over": False, "next": False, "paid": []} and t.hand
    say(t, 1, "chat", text="gg")
    t = reload(t, NOW)
    while t.hand:
        t.command(t._actor().id, {"type": "act", "action": "fold", "hand": t.hand_id, "turn": t.hand.turn}, NOW)
    assert not t.over and t.next_at is None and t.next_event(NOW) == t.own_until  # somebody may still show what they won with
    host(t, "start")
    assert not t.hand
    t.tick(t.own_until)
    assert t.over and t.status == "paused" and seen(t)["done"]["over"] and t.next_event(NOW + 5000) is None
    assert sum(r["net"] for r in seen(t)["ledger"]) == 0
    check_fields([e for e in t.events if e["event"] != "restored"])


def test_between_hands_it_is_over_at_once_and_a_paused_table_can_be_ended():
    t = make(3)
    host(t, "start")
    now = go(t, NOW)
    host(t, "pause", now)
    host(t, "finish", now, on=True)
    assert t.over and t.next_at is None


def test_only_the_host_and_not_before_a_game():
    t = make(3)
    assert code(host, t, "finish", on=True) == "invalid"
    host(t, "start")
    host(t, "cohost", person=person(t, 1).id)
    for i in (1, 2):
        assert code(say, t, i, "finish", on=True) == "forbidden" and "finish" not in seen(t, i)["you"]["can"]
    assert t.done is None


def test_the_host_takes_it_back_in_the_last_hand():
    t = make(3)
    host(t, "start")
    host(t, "finish", on=True)
    host(t, "finish", on=False)
    now = go(t, NOW)
    t.tick(now)
    assert t.hand and t.done is None


def test_nothing_moves_after_it():
    """Whatever is sent by hand, by anybody."""
    t, now = ended()
    a, b = person(t, 0).id, person(t, 1).id
    before = json.dumps([t._settings(), seen(t)["ledger"], t.host, t.cohost, t.locked])
    for kind in COMMANDS.keys() - AFTER:
        for i in range(3):
            assert code(say, t, i, kind, now) in ("done", "forbidden"), kind
        assert code(host, t, kind, now) == ("forbidden" if kind == "take_host" else "done")  # that one is never the host's
        assert kind not in seen(t)["you"]["can"]
    for m in ({"type": "settings", "title": "X"}, {"type": "set_stack", "person": b, "stack": 5}, {"type": "leave"}, {"type": "start"}, {"type": "kick", "person": b}):
        assert code(t.command, a, m, now) == "done"
    with pytest.raises(Refused, match="closed"):
        add(t, 7, now)
    for later in (60, 3600, 86400):
        t.tick(now + later)
    assert json.dumps([t._settings(), seen(t)["ledger"], t.host, t.cohost, t.locked]) == before and not t.hand


def test_what_was_asked_for_is_dropped_and_what_was_set_aside_goes_back():
    t = make(4, side="squid", side_amount=20)
    host(t, "start")
    assert t.round
    say(t, 1, "rebuy", amount=500)
    ask(t, 7)
    say(t, 2, "leaving", minutes=15)
    host(t, "finish", on=True)
    now = go(t, NOW)
    t.tick(now)
    assert t.over and not (t.round or t.aside or t.requests or t.leaving or t.raises or any(p.rebuy for p in t.people.values()))
    assert sum(p.stack for p in t.people.values()) == 4000 and t.off_balance() == 0
    lines, wrong = replay(t.events)
    assert not wrong and lines == seen(t)["ledger"]


def test_a_flip_that_waits_is_called_off():
    t = make(3)
    host(t, "start")
    host(t, "flip_start", amount=100)
    host(t, "finish", on=True)
    now = go(t, NOW)
    t.tick(now)
    assert t.over and t.flip is None and not t.hand


def test_open_again_and_a_restart():
    t, now = ended()
    t = reload(t, now)
    t.tick(now + 90)
    assert t.over and seen(t)["done"]["over"]
    host(t, "finish", now, on=False)
    assert t.done is None and t.status == "paused" and not t.hand
    host(t, "start", now)
    assert t.hand


def test_an_old_table_loads_and_an_older_version_only_finds_a_pause():
    t, now = ended()
    state, hand = json.loads(json.dumps(t.dump()))
    assert state["status"] == "paused" and hand is None
    del state["done"]
    assert Table.load(state, None, t.clock, now).done is None


def test_whoever_pays_or_gets_it_ticks_it_off():
    t, now = ended()
    line = {"payer": "P1", "to": "P2", "amount": 40}
    say(t, 1, "paid", now, **line, paid=True)
    say(t, 2, "paid", now, **line, paid=True)
    assert seen(t)["done"]["paid"] == seen(t, 1)["done"]["paid"] == [line]
    assert code(say, t, 0, "paid", now, **line, paid=False) == "forbidden"  # the host neither
    say(t, 2, "paid", now, **line, paid=False)
    assert seen(t)["done"]["paid"] == []
    for bad in ({"to": "Nobody"}, {"to": "P1"}, {"amount": 0}, {"amount": 1.5}, {"more": 1}):
        assert code(say, t, 1, "paid", now, **{**line, "paid": True, **bad}) == "invalid"
    for n in range(60):
        say(t, 1, "paid", now, **{**line, "amount": n + 1}, paid=True)
    assert code(say, t, 1, "paid", now, **line | {"amount": 99}, paid=True) == "invalid"
    t = make(3)
    host(t, "start")
    assert code(say, t, 1, "paid", **line, paid=True) == "forbidden"


def test_who_sees_the_results():
    t = make(4)
    w = let_in(t, 8)
    host(t, "start")
    now = go(t, NOW)
    say(t, 3, "leave", now)
    assert "done" not in t.status_for(digest("3"), now)
    host(t, "finish", now, on=True)
    t.tick(now)
    left, stranger, watching = (t.status_for(digest(x), now)["done"] for x in ("3", "nobody", "8"))
    assert [r["name"] for r in left["ledger"] if r["person"] in left["you"]] == ["P3"] and left["ledger"] == seen(t)["ledger"]
    assert stranger == watching == t.status_for(None, now)["done"] == {"at": left["at"]}
    theirs = t.watch_view(w.id, now)
    assert theirs["done"] == {"at": left["at"], "over": True, "next": False} and theirs["ledger"] == [{k: v for k, v in x.items() if k != "side"} for x in seen(t)["ledger"]]  # as all evening; the door still tells them nothing
    assert code(t.watch_command, w.id, {"type": "ask_seat"}, now) == "done" and "ask_seat" not in theirs["you"]["can"]


def test_not_at_a_practice_table():
    t = Table.create(NewTable.model_validate({"title": "T", "name": "P0", "stack": 1000, "pin": "123456", "stakes": {"small_blind": 5, "big_blind": 10}, "games": ["nlhe"]}),
                     None, digest("0"), make(2).clock, NOW, ["Bot", "Bat"])
    t.status = "playing"
    assert code(host, t, "finish", on=True) == "invalid"


# --- with the server ---

def finish(players):
    players[0].do("start")
    players[0].do("finish", on=True)
    for _ in range(3):
        p = next((p for p in players if "legal" in p.state), None)
        if p:
            h = p.state["hand"]
            p.do("act", hand=h["hand"], turn=h["turn"], action="fold")
    return players[0].wait(lambda s: s["done"] and s["done"]["over"], 20)


def test_the_table_after(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = players = table(s, 2, games=["nlhe", "plo"], choice="hand", bomb=5, rake=5, act_seconds=60)
        a.do("settings", credit=500, throws=False)
        path = f"/api/t/{a.code}/again"
        assert a.http("POST", path, {}).status_code == 403  # the game still goes on
        finish(players)
        assert b.http("POST", path, {}).status_code == Player(s).http("POST", path, {}).status_code == 403
        assert a.http("POST", path, {}, "https://evil.example").status_code == 403
        new = a.http("POST", path, {}).json()["code"]
        assert a.http("POST", path, {}).json()["code"] == new != a.code and len(new) == 16
        assert b.wait(lambda x: x["done"]["next"]) and b.status().json()["done"]["next"] == new
        assert "next" not in Player(s).status(a.code).json()["done"] and new not in json.dumps(b.states)
        old, fresh = s.room(a.code).table, s.room(new).table
        assert fresh._settings() == old._settings() and fresh.starting_stack == old.starting_stack and fresh.people[fresh.host].pin == old.people[old.host].pin
        assert [p.name for p in fresh.people.values()] == ["Maya"] and fresh.status == "waiting" and not fresh.history
        assert Player(s, cookie=b.cookie).status(new).json()["status"] == "none"  # they ask, as always
        health = s.http.get("/healthz").json()
        assert (health["tables"], health["done"]) == (1, 1)
        stored = b"".join(f.read_bytes() for f in tmp_path.glob("p.db*"))
        assert new.encode() not in stored and a.code.encode() not in stored
    with site(tmp_path / "p.db") as s:
        assert Player(s, cookie=b.cookie).status(a.code).json()["done"]["next"] == new
        assert s.room(a.code).table.over


def test_kept_for_a_month_and_not_counted_as_open(tmp_path):
    with site(tmp_path / "p.db", max_tables=1, max_done=1, idle_seconds=.01) as s:
        first = table(s, 2)
        finish(first)
        second = table(s, 2)  # there is room again
        finish(second)
        sweep = lambda: srv.asyncio.run_coroutine_threadsafe(s.server.sweep(), s.uvicorn.servers[0].get_loop()).result(9)  # noqa: E731
        wait_for(lambda: s.server.rooms)
        s.server.config = s.server.config.__class__(**{**s.server.config.__dict__, "max_done": 5})
        time.sleep(.1)
        sweep()
        assert len(s.server.rooms) == 2  # long idle, and still there
        s.server.config = s.server.config.__class__(**{**s.server.config.__dict__, "max_done": 1})
        sweep()
        assert list(s.server.rooms) == [srv.digest(second[0].code)]  # the oldest went
        room = s.room(second[0].code)
        room.table.done = {**room.table.done, "at": time.time() - 31 * 86400}
        sweep()
        assert not s.server.rooms


def test_the_next_code_needs_the_link():
    assert next_code("a" * 16, "s") == next_code("a" * 16, "s") != next_code("b" * 16, "s")
