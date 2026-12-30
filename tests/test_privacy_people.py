"""Rules 3, 4, 6 and the joining rules: who may do what, and what strangers can find out."""
import json
import statistics
import threading
import time

import pytest
from websockets.exceptions import InvalidStatus

from poker import server as srv
from poker.table import COMMANDS, Clock, digest
from test_server_helpers import Player, act, actor, join, site, table, wait_for

# Written out on purpose: a new command must be added here, and so be given a test, before the suite passes.
MEMBER = {"red_black_keep", "craps_open", "craps_bet", "craps_bets", "craps_on", "craps_roll", "craps_close", "side_answer", "paid", "unpaid", "pick_game", "ofc_open", "ofc_set", "openface_ask", "openface_answer", "openface_cancel", "openface_set", "openface_leave", "like", "house_open", "house_bet", "house_act", "straddle", "runs", "act", "take_back", "bid", "sit_out", "sit_in", "leave", "leaving", "watch", "show", "chat", "throw", "emote", "picture", "sweat", "see_ask", "see_answer", "sell", "sell_off", "sell_pay", "show_now", "red_black", "move", "move_answer", "set_pin", "rebuy", "rebuy_cancel", "bankroll", "top_up", "rabbit", "run_twice", "peel", "peel_turn",
          "roll_offer", "roll_answer", "choose_game", "mark_game", "flip_join", "flip_start", "flip_cancel"}
APPROVER = {"approve", "wait_first", "wait_off", "flip_ok", "decline", "rebuy_answer", "bankroll_answer"}
PAUSER = {"start", "pause", "put_out", "put_in"}
HOST = {"side_ask", "credit", "buy_in", "merge", "unmerge", "kick", "unpicture", "set_stack", "add_stack", "settings", "docket", "transfer", "cohost", "lock", "last_round", "finish", "close", "unlock_pin"}


def host_messages(target, request="0" * 16):
    return {"approve": {"request": request}, "decline": {"request": request}, "wait_first": {"request": request}, "wait_off": {"request": request}, "flip_ok": {}, "start": {}, "pause": {}, "take_host": {},
            "put_out": {"person": target}, "put_in": {"person": target}, "merge": {"line": target, "into": target}, "unmerge": {"line": target},
            "kick": {"person": target}, "unpicture": {"person": target}, "set_stack": {"person": target, "stack": 5}, "add_stack": {"person": target, "amount": 5}, "settings": {"title": "Mine"}, "docket": {"games": ["plo"], "on": True},
            "transfer": {"person": target}, "cohost": {"person": target}, "lock": {"locked": True}, "last_round": {"on": True}, "finish": {"on": True}, "close": {},
            "unlock_pin": {"person": target}, "credit": {"person": target, "limit": 5000}, "side_ask": {"terms": "card:5:0"}, "buy_in": {"line": target, "free": True}, "rebuy_answer": {"person": target, "ok": True}, "bankroll_answer": {"person": target, "ok": True, "limit": 5000}}


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as running:
        yield running


class FakeTime:
    """Stands in for the time module inside the server."""

    def __init__(self):
        self.ahead = 0.0

    def time(self):
        return time.time() + self.ahead

    def monotonic(self):
        return time.monotonic() + self.ahead


@pytest.fixture
def clock(monkeypatch):
    fake = FakeTime()
    monkeypatch.setattr(srv, "time", fake)
    return fake


def refused_ws(p: Player, code):
    with pytest.raises(InvalidStatus) as e:
        p.open(code)
    r = e.value.response
    p.got.append(r.body.decode())
    return r.status_code, bytes(r.body), sorted((k.lower(), v) for k, v in r.headers.raw_items() if k.lower() != "date")


# --- roles ---

def test_every_command_has_a_role():
    assert {k for k, (need, _) in COMMANDS.items() if need == "member"} == MEMBER
    assert {k for k, (need, _) in COMMANDS.items() if need == "approve"} == APPROVER
    assert {k for k, (need, _) in COMMANDS.items() if need == "pause"} == PAUSER
    assert {k for k, (need, _) in COMMANDS.items() if need == "host"} == HOST


def test_host_commands_from_everyone_else(s):
    host, leo, priya = table(s, 3, craps=True)
    host.do("cohost", person=priya.id)
    Player(s, "Zed").ask(host.code)
    request = host.wait(lambda st: st["requests"])["requests"][0]["id"]
    wait_for(lambda: not s.room(host.code).table.events)  # written to the game log
    before = json.dumps(s.room(host.code).table.dump(), sort_keys=True)
    for kind, fields in host_messages(host.id, request).items():
        assert leo.send(kind, **fields)["error"] == "forbidden", kind
        assert leo.send(kind, junk=1)["error"] == "forbidden", kind  # role first, so shapes are not explained
        if kind not in APPROVER:
            assert priya.send(kind, **fields)["error"] == "forbidden", kind
    assert json.dumps(s.room(host.code).table.dump(), sort_keys=True) == before
    assert not set(leo.state["you"]["can"]) & (HOST | APPROVER | PAUSER)
    assert set(priya.state["you"]["can"]) == (MEMBER | APPROVER) - {"rabbit"}  # no hand yet, so nothing to hunt
    assert "requests" not in leo.state and "pin_locked" not in leo.state and not {"merged", "credits", "comes_back", "chips_next"} & set(leo.state) and "merged" in host.state
    assert "requests" in priya.state and "pin_locked" not in priya.state and not {"merged", "credits", "comes_back", "chips_next"} & set(priya.state)
    # and the co-host's do work (rebuy_answer: see test_ledger.py)
    assert priya.do("approve", request=request)
    Player(s, "Zoe").ask(host.code)
    assert priya.do("decline", request=priya.wait(lambda st: st["requests"])["requests"][0]["id"])


def test_cohost_cannot_give_away_the_hosts_seat(s):
    host, leo = table(s, 2)
    host.do("cohost", person=leo.id)
    friend = Player(s, "Maya")
    friend.ask(host.code)
    request = leo.wait(lambda st: st["requests"])["requests"][0]
    assert request["same_name_as"] == host.id
    host_id = host.id
    host.close()
    leo.wait(lambda st: not next(p for p in st["people"] if p["id"] == host_id)["connected"])
    assert leo.send("approve", request=request["id"], replaces=host_id)["error"] == "forbidden"
    assert friend.status().json()["status"] == "pending"


def test_cohost_cannot_take_an_absent_players_seat(s):
    host, leo, priya = table(s, 3)
    host.do("cohost", person=leo.id)
    victim, second = priya.id, Player(s, priya.name)
    priya.close()
    leo.wait(lambda st: not next(p for p in st["people"] if p["id"] == victim)["connected"])
    second.ask(host.code)
    request = leo.wait(lambda st: st["requests"])["requests"][0]["id"]
    assert leo.send("approve", request=request, replaces=victim)["error"] == "forbidden"
    assert second.status().json()["status"] == "pending"
    assert priya.status().json()["status"] == "member"  # still theirs
    host.do("approve", request=request, replaces=victim)  # the host can
    assert second.status().json()["status"] == "member"


def outsiders(s, host):
    """Everyone who must be shut out: name -> player."""
    stranger = Player(s, "Str")
    made_up = Player(s, "Fake", cookie="A" * 43)
    pending = Player(s, "Pen")
    pending.ask(host.code)
    declined = Player(s, "Dec")
    declined.ask(host.code)
    request = next(r for r in host.wait(lambda st: len(st["requests"]) == 2)["requests"] if r["name"] == "Dec")
    host.do("decline", request=request["id"])
    kicked, left = join(host, "Kic"), join(host, "Lef")
    host.do("kick", person=kicked.id)
    left.post("leave")
    for p in (kicked, left):
        assert wait_for(lambda p=p: p.closed) == 4001
    moved_id = join(host, "Mov")
    old = Player(s, "Mov", cookie=moved_id.cookie)
    old.code = host.code
    new = Player(s, "Mov")
    r = new.http("POST", f"/api/t/{host.code}/move", {"secret": moved_id.do("move")["secret"]})
    assert r.json()["status"] == "member"
    assert wait_for(lambda: moved_id.closed) == 4001
    return {"stranger": stranger, "made_up": made_up, "pending": pending, "declined": declined, "kicked": kicked,
            "left": left, "replaced": old}


def test_outsiders_get_the_status_fields_and_nothing_else(s):
    host, leo = table(s, 2)
    host.do("chat", text="hello friends")
    people = outsiders(s, host)
    want = {"stranger": "none", "made_up": "none", "pending": "pending", "declined": "declined", "kicked": "declined",
            "left": "none", "replaced": "none"}
    unknown = refused_ws(Player(s), "B" * 16)
    assert unknown[0] == 404 and unknown[1] == b'{"error":"not_found"}'
    for who, p in people.items():
        p.got.clear()
        r = p.status(host.code)
        said, why = r.json(), {"declined": "declined", "kicked": "removed"}.get(who)
        if why:  # only to that browser: which no it was, and for how long
            no = said.pop("refused")
            assert no.keys() == {"why", "left"} and no["why"] == why and 240 < no["left"] <= 300, who
        assert said == {"status": want[who], "title": "Friday", "host": "Maya", "watch": True, **({"back": {"stack": 1000, "cents": False}, "seat": "free"} if who == "left" else {})}, who  # their own chips
        assert refused_ws(p, host.code) == unknown, who
        assert refused_ws(p, "B" * 16) == unknown, who
        assert "Leo" not in "".join(p.got) and "hello" not in "".join(p.got)


def test_unknown_malformed_and_forbidden_are_one_answer(s):
    host, _ = table(s, 2)
    p = Player(s)
    answers = set()
    for code in ("B" * 16, "x", "..%2f", "%00", "é", "B" * 500, "none"):
        for method, path, body in (("GET", "", None), ("POST", "/request", {"name": "Zed", "stack": 5}),
                                   ("POST", "/move", {"secret": "x"}), ("POST", "/pin", {"name": "Maya", "pin": "000000"})):
            r = p.http(method, f"/api/t/{code}{path}", body)
            answers.add((r.status_code, r.text, tuple(sorted((k, v) for k, v in r.headers.items() if k != "date"))))
    for path, body in (("/move", {"secret": "x"}), ("/pin", {"name": "Maya", "pin": "000000"})):  # a real table
        r = p.http("POST", f"/api/t/{host.code}{path}", body)
        answers.add((r.status_code, r.text, tuple(sorted((k, v) for k, v in r.headers.items() if k != "date"))))
    assert len(answers) == 1 and next(iter(answers))[:2] == (404, '{"error":"not_found"}')
    pages = {(r.status_code, r.content, r.headers["etag"]) for r in
             (p.http("GET", f"/t/{c}") for c in (host.code, "B" * 16, "x"))}
    assert len(pages) == 1


def test_no_route_tells_a_stranger_who_is_playing(s):
    host, leo, _ = table(s, 3)
    p = Player(s, "Leo")
    bodies = [p.status(host.code).text, p.http("GET", f"/t/{host.code}").text,
              p.http("POST", f"/api/t/{host.code}/pin", {"name": "Leo", "pin": "000000"}).text]
    taken = p.ask(host.code)  # a seated name and a free one get the same answer
    free = Player(s, "Unheard").ask(host.code)
    assert taken.text == free.text and taken.status_code == free.status_code
    assert not any(n in b for b in [*bodies, taken.text] for n in ("Leo", "Priya", leo.id))


# --- joining ---

def test_note_and_played_before(s):
    host = Player(s, "Maya").create().open()
    leo = Player(s, "Leo")
    leo.ask(host.code, note="Sam's brother")
    r = host.wait(lambda st: st["requests"])["requests"][0]
    assert (r["note"], r["played_before"], r["same_name_as"]) == ("Sam's brother", False, None)
    host.do("approve", request=r["id"], stack=700, seat=4)
    leo.open()
    assert leo.state["you"]["seat"] == 4 and leo.state["people"][1]["stack"] == 700
    leo.post("leave")
    wait_for(lambda: leo.closed)
    leo.ask(host.code)
    assert host.wait(lambda st: st["requests"])["requests"][0]["played_before"] is True


@pytest.mark.parametrize("fake", ["maya", "Мауа", "M aya", "Máya", "MAYA", "ＭＡＹＡ"])
def test_lookalike_names(s, fake):
    host = Player(s, "Maya").create().open()
    Player(s, fake).ask(host.code)
    r = host.wait(lambda st: st["requests"])["requests"][0]
    assert r["same_name_as"] == host.id
    assert host.send("approve", request=r["id"])["error"] == "name_taken"
    assert host.do("approve", request=r["id"], name="Other")


def test_a_name_in_mixed_scripts_never_reaches_the_host(s):
    host = Player(s, "Maya").create().open()
    r = Player(s, "Mауа").ask(host.code)  # Latin M, then Cyrillic
    assert (r.status_code, r.json()) == (400, {"error": "invalid"}) and host.state["requests"] == []


def test_nobody_is_declined_for_good(s, clock):
    host = Player(s, "Maya").create().open()
    zed = Player(s, "Zed")
    for wait in (300, 1800, 1800):
        assert zed.ask(host.code).json()["status"] == "pending"
        host.do("decline", request=host.wait(lambda st: st["requests"])["requests"][0]["id"])
        host.wait(lambda st: not st["requests"])
        r = zed.ask(host.code)
        assert (r.status_code, r.json()) == (403, {"error": "declined"})
        said = zed.status().json()
        assert said["status"] == "declined" and said["refused"]["why"] == "declined" and wait - 20 < said["refused"]["left"] <= wait
        assert "refused" not in Player(s).http("GET", f"/api/t/{host.code}").json()  # nobody else hears of it
        clock.ahead += wait - 30
        assert zed.status().json()["status"] == "declined"
        clock.ahead += 31
        assert zed.status().json()["status"] == "none"
    assert zed.ask(host.code).json()["status"] == "pending"
    host.do("approve", request=host.wait(lambda st: st["requests"])["requests"][0]["id"])
    assert zed.status().json()["status"] == "member"
    assert digest(zed.cookie) not in s.room(host.code).table.declined  # they start anew


def test_lock(s):
    host = Player(s, "Maya").create().open()
    host.do("lock", locked=True)
    r = Player(s, "Zed").ask(host.code)
    assert (r.status_code, r.json()) == (403, {"error": "closed"})
    host.do("lock", locked=False)
    assert Player(s, "Zed").ask(host.code).status_code == 200


def test_requests_are_capped_and_one_per_cookie(s):
    host = Player(s, "Maya").create().open()
    zed = Player(s, "Zed")
    for _ in range(3):
        assert zed.ask(host.code).json()["status"] == "pending"
    assert len(host.wait(lambda st: st["requests"])["requests"]) == 1
    for i in range(9):
        assert Player(s, f"P{i}").ask(host.code).status_code == 200
    assert Player(s, "Last").ask(host.code).json() == {"error": "closed"}


def test_stand_in_can_only_pause_and_resume(s, clock):
    host, leo, priya = table(s, 3)
    host.do("start")
    host_id = host.id
    host.close()
    leo.wait(lambda st: not st["people"][0]["connected"])
    assert leo.send("pause")["error"] == "forbidden"
    clock.ahead += 301
    assert leo.do("pause")
    assert leo.state["you"]["can"] and leo.wait(lambda st: PAUSER <= set(st["you"]["can"]))
    assert priya.send("start")["error"] == "forbidden"
    for kind, fields in host_messages(host_id).items():
        if kind not in PAUSER:
            assert leo.send(kind, **fields)["error"] == "forbidden", kind
    assert leo.do("start") and leo.wait(lambda st: st["table"]["status"] == "playing")
    host.open()
    assert leo.send("pause")["error"] == "forbidden"
    host.do("cohost", person=priya.id)
    host.close()
    leo.wait(lambda st: not st["people"][0]["connected"])
    clock.ahead += 301
    assert leo.send("pause")["error"] == priya.send("pause")["error"] == "forbidden"  # a co-host was named


# --- taking a seat back ---

def pin(p: Player, name, value, code=None):
    return p.http("POST", f"/api/t/{code or p.code}/pin", {"name": name, "pin": value})


def my_cards(state):
    return next(p["cards"] for p in state["hand"]["players"] if p["seat"] == state["you"]["seat"])


@pytest.mark.parametrize("route", ["move", "pin"])
def test_takeover_mid_hand_keeps_everything(s, route):
    host, leo = table(s, 2)
    host.do("start")
    assert actor([host, leo]) is not None
    old_state, old_cookie = host.state, host.cookie
    second_tab = Player(s, "Maya", cookie=old_cookie)
    second_tab.code = host.code
    second_tab.open()
    phone = Player(s, "Maya")
    phone.code = host.code
    if route == "move":
        r = phone.http("POST", f"/api/t/{host.code}/move", {"secret": host.do("move")["secret"]})
    else:
        r = pin(phone, "maya", "135790")
    told = r.json()
    assert set(told.pop("felt")) == {"names", "here", "begun", "game", "blinds", "cents"}  # no chips, no cards
    assert told == {"status": "member", "title": "Friday", "host": "Maya", "watch": True, "hosting": True}
    assert wait_for(lambda: host.closed) == 4001 and wait_for(lambda: second_tab.closed) == 4001
    assert host.status().json()["status"] == "none" and refused_ws(host, host.code)[0] == 404
    phone.open()
    st = phone.state
    assert st["you"]["id"] == st["table"]["host"] == old_state["you"]["id"] and "kick" in st["you"]["can"]
    assert my_cards(st) == my_cards(old_state) and my_cards(st)[0]["card"]
    assert (st["hand"]["hand"], st["hand"]["turn"]) == (old_state["hand"]["hand"], old_state["hand"]["turn"])
    assert st["timer"] == old_state["timer"] and st.get("legal") == old_state.get("legal")
    assert leo.wait(lambda x: x["log"][-1]["text"] == "Maya moved to a new device")
    turn = actor([phone, leo])
    assert act(turn, "fold").get("ok")


def test_move_secret_is_single_use_and_expires(s, clock):
    host = Player(s, "Maya").create().open()

    def use(secret):
        p = Player(s)
        p.code = host.code
        return p, p.http("POST", f"/api/t/{host.code}/move", {"secret": secret})

    first, second = host.do("move")["secret"], host.do("move")["secret"]
    assert len(second) == 43 and use(first)[1].status_code == 404  # replaced by the second
    results = []
    threads = [threading.Thread(target=lambda: results.append(use(second))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(r.status_code for _, r in results) == [200] + [404] * 5
    phone = next(p for p, r in results if r.status_code == 200).open()
    late = phone.do("move")["secret"]
    clock.ahead += 121
    assert use(late)[1].status_code == 404
    fresh = phone.do("move")["secret"]
    clock.ahead += 119
    assert use(fresh)[1].status_code == 200


def test_five_wrong_pins_lock_for_an_hour(s, clock):
    host, leo = table(s, 2)
    phone = Player(s, "Maya")
    phone.code = host.code
    for _ in range(4):
        assert pin(phone, "Maya", "000000").status_code == 404
    assert host.state["pin_locked"] == []
    assert pin(phone, "Maya", "000000").status_code == 404
    assert host.wait(lambda st: st["pin_locked"] == [host.id])
    assert pin(phone, "Maya", "135790").status_code == 404
    clock.ahead += 3590
    assert pin(phone, "Maya", "135790").status_code == 404
    clock.ahead += 20
    assert pin(phone, "Maya", "000000").status_code == 404  # five fresh tries, not one
    assert pin(phone, "Maya", "135790").status_code == 200


def test_host_unlocks_a_pin(s):
    host = Player(s, "Maya").create().open()
    leo = join(host, "Leo", pin="222222")
    phone = Player(s, "Leo")
    phone.code = host.code
    for _ in range(5):
        pin(phone, "Leo", "000000")
    assert pin(phone, "Leo", "222222").status_code == 404
    host.do("unlock_pin", person=leo.id)
    assert pin(phone, "Leo", "222222").status_code == 200


def test_parallel_guesses_share_five_tries(s, monkeypatch):
    host = Player(s, "Maya").create()
    checked = []
    real = srv.hash_pin
    stored_salt = s.room(host.code).table.people[s.room(host.code).table.host].pin[0]
    monkeypatch.setattr(srv, "hash_pin", lambda p, salt: checked.append(salt) or real(p, salt))
    results = []

    def guess(i):
        p = Player(s)
        p.code = host.code
        results.append(pin(p, "Maya", f"{i:06d}").status_code)

    threads = [threading.Thread(target=guess, args=(i,)) for i in range(30)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [404] * 30
    assert checked.count(stored_salt) == 5 and len(checked) == 30  # scrypt ran for all, the real PIN was tested 5 times


def test_failed_pins_look_and_take_the_same(s):
    host = Player(s, "Maya").create().open()
    join(host, "Nop")  # has no PIN
    join(host, "Lok", pin="222222")
    p = Player(s)
    p.code = host.code
    for _ in range(5):
        pin(p, "Lok", "000000")
    cases = {"wrong name": ("Nobody", "111111", host.code), "wrong pin": ("Maya", "111111", host.code),
             "no pin": ("Nop", "111111", host.code), "locked": ("Lok", "222222", host.code),
             "no table": ("Maya", "135790", "B" * 16)}
    answers, times = set(), {k: [] for k in cases}
    for _ in range(4):
        for k, (name, value, code) in cases.items():
            start = time.perf_counter()
            r = pin(p, name, value, code)
            times[k].append(time.perf_counter() - start)
            answers.add((r.status_code, r.text, tuple(sorted((a, b) for a, b in r.headers.items() if a != "date"))))
    assert len(answers) == 1
    typical = {k: statistics.median(v) for k, v in times.items()}
    assert min(typical.values()) > 0.01, typical  # scrypt really ran
    assert max(typical.values()) < 3 * min(typical.values()), typical


def test_scrypt_does_not_hold_up_the_table(s, monkeypatch):
    host, leo = table(s, 2)
    release = threading.Event()
    monkeypatch.setattr(srv, "hash_pin", lambda p, salt: release.wait(5) and "x")
    p = Player(s)
    p.code = host.code
    t = threading.Thread(target=pin, args=(p, "Maya", "111111"))
    t.start()
    try:
        assert host.do("chat", text="still here")
        assert leo.wait(lambda st: st["chat"])
    finally:
        release.set()
        t.join()


def ask_for_seat_back(s, host, name):
    p = Player(s, name)
    p.ask(host.code, pin="999999")
    r = host.wait(lambda st: st["requests"])["requests"][0]
    assert r["same_name_as"]
    return p, r


def test_approved_takeover_waits_for_the_hand_to_end(s, clock):
    host, leo, priya = table(s, 3)
    host.do("start")
    actor([host, leo, priya])
    leo_id, cards = leo.id, my_cards(leo.state)
    leo.close()
    host.wait(lambda st: not next(p for p in st["people"] if p["id"] == leo_id)["connected"])
    phone, r = ask_for_seat_back(s, host, "Leo")
    host.do("approve", request=r["id"], replaces=leo_id)
    assert phone.status().json()["status"] == "pending"
    room = s.room(host.code)
    while room.table.hand:  # Leo's own cookie still works, and still acts
        if room.table._actor().id == leo_id:
            back = Player(s, "Leo", cookie=leo.cookie)
            back.code = host.code
            back.open()
            assert act(back, "fold").get("ok")
            back.close()
        else:
            p = next(p for p in (host, priya) if p.id == room.table._actor().id)
            p.wait(lambda st: st["hand"]["turn"] == room.table.hand.turn)
            act(p, "fold")
        assert not room.table.hand or phone.status().json()["status"] == "pending"
    host.do("pause")
    clock.ahead += 31  # if Leo looked in during the hand, he was asked and did not answer
    host.do("chat", text="next")
    assert phone.status().json()["status"] == "member"
    phone.open()
    assert phone.id == leo_id and not any(c["salt"] in "".join(phone.got) for c in cards)


def test_connected_owner_is_asked_and_can_refuse(s):
    host, leo = table(s, 2)
    phone, r = ask_for_seat_back(s, host, "Leo")
    host.do("approve", request=r["id"], replaces=leo.id)
    asked = leo.wait(lambda st: st["you"]["move_request"])["you"]["move_request"]
    assert host.state["you"]["move_request"] is None
    assert host.send("move_answer", request=asked["request"], mine=True)["error"] == "no_request"  # not the host's to answer
    leo.do("move_answer", request=asked["request"], mine=False)
    assert host.wait(lambda st: st["requests"][0]["refused"])["requests"][0]["replaces"] is None
    assert phone.status().json()["status"] == "pending" and leo.closed is None
    host.do("approve", request=r["id"], replaces=leo.id)
    leo_id = leo.id
    leo.post("move_answer", request=asked["request"], mine=True)
    assert wait_for(lambda: leo.closed) == 4001
    assert phone.open().id == leo_id


def test_silent_owner_loses_after_thirty_seconds(s, clock):
    host, leo = table(s, 2)
    phone, r = ask_for_seat_back(s, host, "Leo")
    host.do("approve", request=r["id"], replaces=leo.id)
    clock.ahead += 28
    host.do("chat", text="a")
    assert phone.status().json()["status"] == "pending"
    clock.ahead += 3
    host.do("chat", text="b")
    assert phone.status().json()["status"] == "member"
    assert wait_for(lambda: leo.closed) == 4001
    assert pin(Player(s), "Leo", "999999", host.code).status_code == 200  # the PIN from the request now counts


def test_kick_mid_hand_cuts_the_socket_and_folds(s):
    host, leo, priya = table(s, 3)
    host.do("start")
    actor([host, leo, priya])
    n = len(leo.got)
    host.do("kick", person=leo.id)
    assert wait_for(lambda: leo.closed) == 4001
    assert len(leo.got) == n, "something was sent after the kick"
    actor([host, priya])
    assert leo.status().json()["status"] == "declined"


def test_newcomer_in_a_vacated_seat_sees_no_old_cards(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(between_hands=30)) as s:
        host, leo, priya = table(s, 3)
        host.do("start")
        actor([host, leo, priya])
        salts = [c["salt"] for c in my_cards(leo.state)]
        seat = leo.state["you"]["seat"]
        while not host.state["hand"]["done"]:
            p = actor([host, leo, priya])
            act(p, "fold")
            p.wait(lambda st: "legal" not in st)
            wait_for(lambda: len({(q.state["hand"]["turn"], q.state["hand"]["done"]) for q in (host, leo, priya)}) == 1)
        leo.post("leave")
        wait_for(lambda: leo.closed)
        new = Player(s, "New")
        new.ask(host.code)
        host.do("approve", request=host.wait(lambda st: st["requests"])["requests"][0]["id"], seat=seat)
        new.open()
        assert new.state["you"]["seat"] == seat and not any(x in "".join(new.got) for x in salts)


@pytest.mark.parametrize("second", ["pin", "approve"])
def test_a_cookie_seated_while_its_pin_is_checked_gets_no_second_seat(s, monkeypatch, second):
    host = Player(s, "Maya").create().open()
    for name in ("Leo", "Sam"):
        join(host, name, pin="246802")
    x = Player(s, "Xen")
    x.ask(host.code)
    request = host.wait(lambda st: st["requests"])["requests"][0]["id"]
    hashing, go, real = threading.Barrier(3 if second == "pin" else 2), threading.Event(), srv.hash_pin

    def slow(*a):
        hashing.wait(8)
        go.wait(8)
        return real(*a)
    monkeypatch.setattr(srv, "hash_pin", slow)
    codes = []
    threads = [threading.Thread(target=lambda n=n: codes.append(pin(x, n, "246802", host.code).status_code))
               for n in (("Leo", "Sam") if second == "pin" else ("Leo",))]
    for t in threads:
        t.start()
    hashing.wait(8)
    if second == "approve":
        host.do("approve", request=request)
    go.set()
    for t in threads:
        t.join(8)
    tokens = [p.token for p in s.room(host.code).table.people.values()]
    assert len(set(tokens)) == len(tokens) and sorted(codes) == ([200, 409] if second == "pin" else [409])
