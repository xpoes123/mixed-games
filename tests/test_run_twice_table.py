"""Run it twice at the table: who is asked, how it is decided, what each person is told, and restarts."""
import json
import sys
from pathlib import Path

import pytest

from poker.table import Clock, Table
from test_privacy_hands import CARD, strings
from test_server_helpers import act, actor, site, table, wait_for
from test_table import NOW, add, code, fold_out, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import replay  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def view(t, p, now=NOW):
    return json.loads(json.dumps(t.view_for(p.id, now)))


def all_in(n=3, folds=0, **over):
    """Everybody all in before the flop, except the first `folds` to act, who fold."""
    t = make(n, run_twice="ask", **over)
    host(t, "start")
    for _ in range(folds):
        move(t, "fold")
    while t.hand and not t.hand.waiting:
        legal = t.hand.legal()
        if r := legal["raise"]:
            move(t, r["kind"], amount=r["max"])
        else:
            move(t, "call" if legal["call"] else "check")
    return t


def answer(t, p, yes=True, now=NOW, **fields):
    return t.command(p.id, {"type": "run_twice", "yes": yes, **fields}, now)


def asked(t):
    return [t.people[pid] for pid in t.asked]


def everyone(t, yes=True, now=NOW):
    for p in asked(t):
        answer(t, p, yes, now)


def reload(t, now=NOW):
    state, hand = json.loads(json.dumps(t.dump()))
    new = Table.load(state, hand, t.clock, now)
    new.restored(now, 0)
    return new


def play_out(t, now=NOW):
    while t.hand:
        now = t.next_event(now)
        t.tick(now)
    return now


def lines(t, p, now=NOW):
    return [x["text"] for x in view(t, p, now)["log"]]


def test_all_say_yes():
    t = all_in(4, folds=1)
    out = next(p for p in t.people.values() if p.id not in t.asked)
    for p in t.people.values():
        v = view(t, p)
        q = v["run_twice"]
        assert q["seats"] == sorted(x.seat for x in asked(t)) and q["deadline"] == int((NOW + 10) * 1000)
        assert q.get("yours", "not asked") == ("not asked" if p is out else None)
        assert v["timer"] is None and "legal" not in v and v["turn_id"] == f"{t.hand_id}:{t.hand.turn}" and v["next_hand_at"] is None
        assert all(all("card" in c for c in s["cards"]) for s in v["hand"]["players"] if not s["folded"]), "hands are shown first"
        assert "boards" not in v["hand"]
    everyone(t)
    assert t.asked is None
    now, seen = NOW, []
    while t.hand:
        v = view(t, out, now)
        assert v["run_twice"] is None and v["timer"] is None and v["turn_id"] is None and not v["hand"]["wins"]
        seen.append(tuple(map(len, v["hand"]["boards"])))
        assert t.next_event(now) == now + 1.5
        t.tick(now + 1.4)
        assert seen[-1] == tuple(map(len, view(t, out, now)["hand"]["boards"]))
        now += 1.5
        t.tick(now)
    assert seen == [(3, 0), (4, 0), (5, 0), (5, 3), (5, 4)]
    v = view(t, out, now)
    one, two = v["hand"]["boards"]
    assert len(one) == len(two) == 5 and len({c["card"] for c in one + two}) == 10 and v["hand"]["board"] == one
    assert {w["run"] for w in v["hand"]["wins"]} == {1, 2} and now + 8 < t.next_at < now + 10
    assert v["history"][-1]["boards"] == [one, two]
    assert lines(t, out, now)[-1] == "The rest of the board is dealt twice"
    assert code(t.command, out.id, {"type": "rabbit", "hand": v["hand"]["hand"]}, now) == "illegal"
    assert sum(p.stack for p in t.people.values()) == 4000


def test_one_no_runs_once_and_nobody_learns_whose():
    results = []
    for no in range(3):
        t = all_in(3)
        people = asked(t)
        before = [view(t, p) for p in people]
        for i, p in enumerate(people):
            if i == 2:  # everybody else has answered: the last one sees nothing different, whatever they said
                assert view(t, p) == before[2]
            answer(t, p, i != no)
            if i < 2:
                assert view(t, p)["run_twice"]["yours"] == (i != no)
                assert view(t, people[2]) == before[2]
        assert not t.hand
        v = view(t, people[0])
        assert "boards" not in v["hand"] and len(v["hand"]["board"]) == 5 and v["run_twice"] is None
        assert all("run" not in x for x in v["hand"]["wins"] + v["hand"]["log"])
        results.append([lines(t, p) for p in people])
        events = [{k: e[k] for k in e if k not in ("seq", "at")} for e in t.events if e["event"] == "runs"]
        assert events == [{"event": "runs", "number": 1, "count": 1}]
        assert not any(p.id in x["text"] or p.name in x["text"] for x in v["log"][-1:] for p in people)
    assert results[0] == results[1] == results[2]


@pytest.mark.parametrize("answers", [[], [True], [True, True], [False]])
def test_no_answer_in_time_is_a_no(answers):
    t = all_in(3)
    for p, yes in zip(asked(t), answers):
        answer(t, p, yes)
    t.set_online(asked(t)[-1].id, False, NOW + 1)  # being offline changes nothing: the ten seconds still run
    assert t.next_event(NOW + 1) == NOW + 10
    t.tick(NOW + 9.9)
    assert t.asked
    t.tick(NOW + 10)
    assert not t.hand and len(t.history[-1]["board"]) == 5 and "boards" not in t.history[-1]
    assert not any(p.sitting_out for p in t.people.values())


def test_someone_who_left_cannot_say_yes():
    for before in (False, True):
        t = all_in(3)
        p = next(p for p in asked(t) if p.id != t.host)
        if before:
            answer(t, p)
        t.command(p.id, {"type": "leave"}, NOW)
        assert not t.hand and "boards" not in t.history[-1]
    t = all_in(3)
    everyone(t)
    p = next(p for p in t.people.values() if p.id != t.host)
    t.command(p.id, {"type": "leave"}, NOW)  # too late to change it
    play_out(t)
    assert "boards" in t.history[-1] and sum(x["net"] for x in view(t, t.people[t.host])["ledger"]) == 0


def test_who_may_answer_and_when():
    t = make(4, run_twice="ask")
    assert code(answer, t, person(t, 1)) == "stale"
    host(t, "start")
    assert code(answer, t, person(t, 1)) == "stale"
    t = all_in(4, folds=1)
    out = next(p for p in t.people.values() if p.id not in t.asked)
    late = add(t, 5)
    question = t.turn_id
    for p in (out, late):
        assert code(answer, t, p) == "forbidden" and "yours" not in view(t, p)["run_twice"]
    p = asked(t)[0]
    assert code(answer, t, p, turn_id="x:1") == "stale"
    for bad in ({}, {"yes": 1}, {"yes": None}, {"yes": True, "seat": 1}):
        assert code(t.command, p.id, {"type": "run_twice", **bad}, NOW) == "invalid"
    assert code(move, t, "check", who=p) == "not_your_turn"
    answer(t, p, turn_id=question)
    answer(t, p, turn_id=question)  # twice is harmless
    assert t.asked[p.id] is True
    everyone(t)
    assert code(answer, t, p) == "stale" and code(answer, t, p, turn_id=question) == "stale"
    assert code(move, t, "check", who=p) == "not_your_turn"


def test_off_and_the_setting():
    t = all_in(3)
    host(t, "settings", run_twice="off")
    assert t.asked and view(t, person(t, 0))["table"]["run_twice"] == "ask"  # from the next hand
    everyone(t)
    now = play_out(t)
    assert view(t, person(t, 0))["table"]["run_twice"] == "off"
    for p in t.people.values():
        if not p.stack:
            host(t, "set_stack", now, person=p.id, stack=1000)
    t.tick(t.next_at or now)
    while t.hand:
        legal = t.hand.legal()
        assert not t.hand.waiting
        move(t, legal["raise"]["kind"] if legal["raise"] else "call" if legal["call"] else "check", now,
             **({"amount": legal["raise"]["max"]} if legal["raise"] else {}))
    assert len(t.history[-1]["board"]) == 5
    assert code(host, t, "settings", run_twice="always") == "invalid"
    old = json.loads(json.dumps(t.dump()[0]))
    del old["run_twice"], old["asked"]
    assert Table.load(old, None, t.clock, NOW).run_twice == "ask"


def test_restart_at_every_point():
    """The same evening with and without restarts: the same cards, wins and stacks."""
    t = all_in(3)
    plain = reload(t)
    everyone(plain)
    play_out(plain)
    people = asked(t)
    answer(t, people[0])
    now = NOW + 9
    t = reload(t, now)
    assert t.asked == {people[0].id: True, people[1].id: None, people[2].id: None}
    assert t.next_event(now) == now + 10  # time to come back
    answer(t, people[1], now=now)
    t = reload(t, now)
    answer(t, people[2], now=now)
    points = 0
    while t.hand:
        t, points = reload(t, now), points + 1
        now = t.next_event(now)
        t.tick(now)
    assert points == 5
    a, b = t.history[-1], plain.history[-1]
    assert a == b and [p.stack for p in t.people.values()] == [p.stack for p in plain.people.values()]


def test_a_void_in_the_middle_gives_everything_back():
    for answered in (False, True):
        t = all_in(3)
        if answered:
            everyone(t)
            t.tick(NOW + 1.5)
        t.void_hand(NOW + 2)
        v = view(t, person(t, 0))
        assert v["run_twice"] is None and v["hand"] is None and [p["stack"] for p in v["people"]] == [1000] * 3
        host(t, "start", NOW + 3)
        assert t.hand and not t.asked


def test_the_game_log_tells_every_run_and_no_card():
    t = all_in(3)
    everyone(t)
    play_out(t)
    end = next(e for e in t.events if e["event"] == "end")
    wins = t.history[-1]["wins"]
    assert end["wins"] == [{k: w[k] for k in ("run", "pot", "half", "seat", "amount")} for w in wins]
    assert [(e["name"], e["run"]) for e in t.events if e["event"] == "street"] == [
        ("preflop", None), *((s, run) for run in (1, 2) for s in ("flop", "turn", "river"))]
    assert [e["count"] for e in t.events if e["event"] == "runs"] == [2]
    assert not replay(t.events)[1]
    assert not [s for s in strings(t.events) if CARD.fullmatch(s) or s in {w["hand"] for w in wins}]


def test_answers_are_forgotten_once_decided():
    t = all_in(3)
    answer(t, asked(t)[0], False)
    everyone(t, True)
    assert t.dump()[0]["asked"] is None


def test_over_the_wire_a_restart_between_the_runs(tmp_path):
    """Real sockets and disk. A quiet answer must reach nobody else, and the stored deck must finish both runs."""
    clock = Clock(between_hands=30, runout=0.6)
    with site(tmp_path / "p.db", clock=clock) as s:
        ps = table(s, 3, run_twice="ask")
        ps[0].do("start")
        while not ps[0].state["run_twice"]:
            turn, p = ps[0].state["hand"]["turn"], actor(ps)
            r = p.state["legal"]["raise"]
            act(p, r["kind"], r["max"]) if r else act(p, "call")
            wait_for(lambda: all(q.state["hand"]["turn"] > turn for q in ps))
        wait_for(lambda: all(q.state["run_twice"] for q in ps))
        frames = [len(p.states) for p in ps]
        assert ps[1].send("run_twice", yes=True).get("ok")
        assert ps[1].state["run_twice"]["yours"] is True
        assert ps[0].send("run_twice", yes=True).get("ok") and len(ps[2].states) == frames[2]
        assert ps[2].send("run_twice", yes=True).get("ok")
        wait_for(lambda: len(ps[0].state["hand"].get("boards", [[]])[0]) == 5, 10)
        first = [c["card"] for c in ps[0].state["hand"]["boards"][0]]
    with site(tmp_path / "p.db", clock=clock) as s:
        s.room(ps[0].code).table.deadline = 0  # do not sit out the ten seconds of grace
        for p in ps:
            p.site = s
            p.open()
        wait_for(lambda: all(p.state["hand"]["done"] for p in ps), 20)
        hand = ps[2].state["hand"]
        assert [c["card"] for c in hand["boards"][0]] == first and len(hand["boards"][1]) == 5
        assert sum(p["stack"] for p in ps[0].state["people"]) == 3000


def test_the_blinds_put_everyone_all_in():
    t = make(2, run_twice="ask", stack=3)
    host(t, "set_stack", person=person(t, 1).id, stack=3)
    host(t, "start")
    assert t.asked and t.hand.turn == 0
    everyone(t)
    play_out(t)
    assert len(t.history[-1]["boards"][1]) == 5


def test_a_fold_asks_nothing():
    t = make(3, run_twice="ask")
    host(t, "start")
    fold_out(t)
    assert t.asked is None and not any(e["event"] == "runs" for e in t.events)
