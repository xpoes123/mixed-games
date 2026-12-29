"""Getting one's seat back without a PIN, and setting a PIN from one's seat. Nobody gets into another's seat more easily than before."""
import json
import re
import statistics
import threading
import time

import pytest

from poker import server as srv
from poker.table import SeatRequest, digest, parse
from test_privacy_people import clock, pin  # noqa: F401
from test_server_helpers import FREE, Player, join, site, table, wait_for
from test_table import NOW, code, host, make


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as running:
        yield running


def back(s, host, name) -> Player:
    p = Player(s, name)
    p.code = host.code
    p.reply = p.http("POST", f"/api/t/{host.code}/request", {"name": name, "back": True})
    return p


def asked(host, name):
    return next(r for r in host.wait(lambda st: any(r["name"] == name for r in st["requests"]))["requests"] if r["name"] == name)


def from_outside(s, host, name, value):
    p = Player(s, name)
    p.code = host.code
    return pin(p, name, value).status_code


# --- the seat, without a PIN ---

def test_the_host_gives_the_seat_back(s):
    host, leo, priya = table(s, 3)
    leo_id, seat = leo.id, leo.state["you"]["seat"]
    leo.close()
    host.wait(lambda st: not next(p for p in st["people"] if p["id"] == leo_id)["connected"])
    phone = back(s, host, "leo")
    r = asked(host, "leo")
    assert r["wants_back"] and r["same_name_as"] == leo_id
    assert "requests" not in priya.state and phone.status().json()["status"] == "pending"
    host.do("approve", request=r["id"], replaces=leo_id)
    assert phone.status().json()["status"] == "member"
    phone.open()
    assert (phone.id, phone.state["you"]["seat"]) == (leo_id, seat)
    assert leo.status().json()["status"] == "none"  # the old cookie is out


def test_only_the_host_gives_it_and_the_old_device_may_say_no(s, clock):
    host, leo, priya = table(s, 3)
    host.do("cohost", person=priya.id)
    phone = back(s, host, "Leo")
    r = asked(priya, "Leo")
    assert priya.send("approve", request=r["id"], replaces=leo.id)["error"] == "forbidden"
    assert priya.send("approve", request=r["id"])["error"] == "name_taken"  # nor as somebody new with the same name
    host.do("approve", request=r["id"], replaces=leo.id)
    assert phone.status().json()["status"] == "pending"
    question = leo.wait(lambda st: st["you"]["move_request"])["you"]["move_request"]
    assert 25_000 < question["until"] - leo.state["now"] <= 30_000
    leo.do("move_answer", request=question["request"], mine=False)
    assert host.wait(lambda st: st["requests"][0]["refused"])
    clock.ahead += 60
    assert phone.status().json()["status"] == "pending" and leo.status().json()["status"] == "member"


def test_an_unknown_name_gets_the_same_answer_in_the_same_time(s):
    host, _ = table(s, 2)
    join(host, "Priya", pin="222222")
    now, answers, times = re.compile(r'"left":\d+'), set(), {"Leo": [], "Priya": [], "Nobody": []}
    for _ in range(12):
        for name in times:
            start = time.perf_counter()
            p = back(s, host, name)
            times[name].append(time.perf_counter() - start)
            seen = (p.reply, p.status())
            answers.add(tuple((r.status_code, r.text, tuple(sorted((k, v) for k, v in r.headers.items() if k not in ("date", "set-cookie")))) for r in seen))
            asked(host, name)
            host.do("decline", request=asked(host, name)["id"])
            host.wait(lambda st: not st["requests"])
            answers.add(("declined", now.sub("", p.status().text), p.http("POST", f"/api/t/{host.code}/request", {"name": name, "back": True}).text))
    assert len(answers) == 2, answers
    typical = {k: statistics.median(v) for k, v in times.items()}
    assert max(typical.values()) < 3 * min(typical.values()), typical
    assert json.loads(p.status().text).keys() == {"status", "title", "host", "watch", "refused"}


def test_only_host_and_cohost_hear_that_nobody_has_the_name(s):
    host, leo = table(s, 2)
    p = back(s, host, "Nobody")
    r = asked(host, "Nobody")
    assert r["wants_back"] and r["same_name_as"] is None
    assert not any("Nobody" in text for text in leo.got) and "Nobody" not in p.status().text


def test_a_lock_and_a_no_count_here_too(s):
    host, leo = table(s, 2)
    assert host.do("lock", locked=True)
    assert {back(s, host, n).reply.text for n in ("Leo", "Nobody")} == {'{"error":"closed"}'}
    host.do("lock", locked=False)
    p = back(s, host, "Leo")
    assert p.http("POST", f"/api/t/{host.code}/request", {"name": "Zed", "back": True, "watch": True}).status_code == 400
    for _ in range(2):
        host.do("decline", request=asked(host, "Leo")["id"])
        host.wait(lambda st: not st["requests"])
        s.room(host.code).table.declined[digest(p.cookie)][1] = 0  # five minutes later
        r = p.http("POST", f"/api/t/{host.code}/request", {"name": "Leo", "back": True})
    assert r.json()["status"] == "pending"


# --- a PIN from the seat ---

def test_set_a_pin_later_and_use_it(s):
    host = Player(s, "Maya").create().open()
    leo, priya = join(host, "Leo"), join(host, "Priya")
    assert not leo.state["you"]["has_pin"] and from_outside(s, host, "Leo", "864209") == 404
    leo.do("set_pin", pin="864209")
    assert leo.wait(lambda st: st["you"]["has_pin"])
    seen = "".join(host.got + priya.got)
    assert "864209" not in seen and "864209" not in "".join(leo.got) and leo.state["log"] == priya.state["log"]
    leo_id, phone = leo.id, Player(s, "Leo")
    phone.code = host.code
    assert pin(phone, "Leo", "864209").status_code == 200 and phone.open().id == leo_id
    assert wait_for(lambda: leo.closed) == 4001


def test_changing_it_takes_the_old_one(s):
    host = Player(s, "Maya").create().open()  # 135790
    assert host.send("set_pin", pin="864209")["error"] == "invalid"
    assert host.send("set_pin", pin="864209", old="000000")["error"] == "wrong_pin"
    assert from_outside(s, host, "Maya", "864209") == 404
    host.do("set_pin", pin="864209", old="135790")
    assert from_outside(s, host, "Maya", "135790") == 404
    assert from_outside(s, host, "Maya", "864209") == 200


@pytest.mark.parametrize("bad", ["12345", "1234567", "abcdef", "", 123456, None, "１２３４５６"])
def test_a_pin_is_six_digits_here_too(s, bad):
    host = Player(s, "Maya").create().open()
    leo = join(host, "Leo")
    assert leo.send("set_pin", pin=bad)["error"] == "invalid" and not leo.state["you"]["has_pin"]


def test_tries_from_the_seat_and_from_outside_are_the_same_five(s, clock):
    host = Player(s, "Maya").create().open()
    leo = join(host, "Leo", pin="222222")
    for i in range(3):
        assert leo.send("set_pin", pin="864209", old=f"00000{i}")["error"] == "wrong_pin"
    for i in range(2):
        assert from_outside(s, host, "Leo", f"11111{i}") == 404
    assert host.wait(lambda st: st["pin_locked"] == [leo.id])
    assert leo.send("set_pin", pin="864209", old="222222")["error"] == "pin_locked"
    assert from_outside(s, host, "Leo", "222222") == 404
    clock.ahead += 3610
    leo.do("set_pin", pin="864209", old="222222")
    assert from_outside(s, host, "Leo", "864209") == 200


def test_guesses_at_once_share_the_five(s, monkeypatch):
    host = Player(s, "Maya").create().open()
    salt, real, checked = s.room(host.code).table.people[host.id].pin[0], srv.hash_pin, []
    monkeypatch.setattr(srv, "hash_pin", lambda p, x: checked.append(x) or real(p, x))
    ids = [host.post("set_pin", pin="864209", old=f"{i:06d}") for i in range(15)]
    wait_for(lambda: all(i in host.replies for i in ids))
    assert checked.count(salt) == 5 and {host.replies[i]["error"] for i in ids} == {"wrong_pin", "pin_locked"}


def test_pins_have_a_limit_of_their_own(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "set_pin": (2, 0.001)}) as s:
        host = Player(s, "Maya").create().open()
        leo, priya = join(host, "Leo"), join(host, "Priya")
        leo.do("set_pin", pin="222222")
        leo.do("set_pin", pin="333333", old="222222")
        assert leo.send("set_pin", pin="444444", old="333333")["error"] == "slow_down"
        priya.do("set_pin", pin="555555")


def test_sent_again_it_is_done_once(s):
    host = Player(s, "Maya").create().open()
    first = host.do("set_pin", pin="864209", old="135790", key="k" * 12)
    again = host.do("set_pin", pin="864209", old="135790", key="k" * 12)
    assert again["version"] == first["version"] and s.room(host.code).table.people[host.id].pin_tries == 0


def test_it_survives_a_restart_with_the_tries(tmp_path):
    with site(tmp_path / "p.db") as s:
        host = Player(s, "Maya").create().open()
        leo = join(host, "Leo")
        leo.do("set_pin", pin="864209")
        for _ in range(4):
            leo.send("set_pin", pin="999999", old="000000")
    raw = b"".join(f.read_bytes() for f in tmp_path.glob("p.db*"))
    assert b"864209" not in raw
    with site(tmp_path / "p.db") as s:
        host.site = leo.site = s
        leo.open()
        assert leo.state["you"]["has_pin"] and s.room(host.code).table.people[leo.id].pin_tries == 4
        assert leo.send("set_pin", pin="999999", old="000000")["error"] == "wrong_pin"
        assert leo.send("set_pin", pin="999999", old="864209")["error"] == "pin_locked"


def test_slow_hashing_holds_up_nobody_and_a_lost_seat_sets_nothing(s, monkeypatch):
    host, leo = table(s, 2)
    go, inside, real = threading.Event(), threading.Event(), srv.hash_pin
    monkeypatch.setattr(srv, "hash_pin", lambda p, salt: inside.set() or go.wait(5) and real(p, salt))
    leo_id = leo.id
    leo.post("set_pin", pin="864209")
    try:
        assert inside.wait(5) and host.do("chat", text="still here")
        phone = Player(s, "Leo")  # the seat moves on while the old page's PIN is being hashed
        phone.code = host.code
        assert phone.http("POST", f"/api/t/{host.code}/move", {"secret": leo.do("move")["secret"]}).status_code == 200
    finally:
        go.set()
    phone.open()
    time.sleep(.3)
    assert s.room(host.code).table.people[leo_id].pin is None and not phone.state["you"]["has_pin"]


def test_not_for_watchers_nor_at_practice(s):
    host, leo = table(s, 2)
    leo.do("watch")
    assert leo.send("set_pin", pin="864209")["error"] == "forbidden" and "set_pin" not in leo.state["you"]["can"]
    alone = Player(s, "Ines")
    alone.code = alone.http("POST", "/api/practice", {"name": "Ines"}).json()["code"]
    alone.open()
    assert alone.send("set_pin", pin="864209")["error"] == "forbidden"


def test_who_watches_sees_no_wish_for_a_seat_and_comes_back_with_their_own_chips(s):
    host, leo, priya = table(s, 3)
    leo_id = leo.id
    had = next(p["stack"] for p in host.state["people"] if p["id"] == leo_id)
    leo.do("watch")
    phone = back(s, host, "Priya")
    asked(host, "Priya")
    host.do("chat", text="hello")
    leo.wait(lambda st: any(c["text"] == "hello" for c in st["chat"]))
    assert "requests" not in leo.state and "wants_back" not in json.dumps(leo.state)
    leo.do("ask_seat", stack=had + 500)
    r = asked(host, "Leo")
    assert not r["wants_back"] and r["stack"] == had and "requests" not in leo.state
    host.do("approve", request=r["id"])
    assert next(p["stack"] for p in host.wait(lambda st: any(p["name"] == "Leo" for p in st["people"]))["people"] if p["name"] == "Leo") == had
    phone.close()


def test_one_person_who_asks_from_two_devices_is_not_shut_out():
    t = make(2)
    for n, name in ((7, "Noor"), (8, "Noor"), (9, "Zed")):
        t.request(digest(f"new{n}"), parse(SeatRequest, {"name": name, "stack": 1000}), None, NOW)
    first, second, zed = t.requests
    assert [r["twice"] for r in t.view_for(t.host, NOW)["requests"]] == [True, True, False]
    assert code(host, t, "decline", request=zed, same=True) == "illegal" and zed in t.requests
    host(t, "decline", request=first, same=True)
    assert not t.declined and t.status_for(digest("new7"), NOW)["status"] == "none" and [r["twice"] for r in t.view_for(t.host, NOW)["requests"]] == [False, False]
    assert code(host, t, "decline", request=second, same=True) == "illegal"
    host(t, "decline", request=second)
    assert t.status_for(digest("new8"), NOW)["status"] == "declined"
