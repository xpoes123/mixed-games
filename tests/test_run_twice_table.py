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
        assert q["seats"] == sorted(x.seat for x in asked(t)) and q["deadline"] == int(t.deadline * 1000) and NOW + 12 < t.deadline < NOW + 15  # ten seconds, once the page has shown the bet and the hands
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
    assert {w["run"] for w in v["hand"]["wins"]} == {1, 2} and now + 8 < t.next_at < now + 12
    assert v["history"][-1]["boards"] == [one, two]
    assert lines(t, out, now)[-1] == "The rest of the board is dealt twice"
    assert code(t.command, out.id, {"type": "rabbit", "hand": v["hand"]["hand"]}, now) == "illegal"
    assert sum(p.stack for p in t.people.values()) == 4000


def test_a_yes_is_seen_at_once_and_the_first_no_is_the_answer():
    t = all_in(4, folds=1)
    out = next(p for p in t.people.values() if p.id not in t.asked)
    first, second, third = asked(t)
    assert view(t, second)["run_twice"]["twice"] == []
    answer(t, first)
    for p in t.people.values():
        assert view(t, p)["run_twice"]["twice"] == [first.seat]
    assert view(t, first)["run_twice"]["yours"] is True and view(t, second)["run_twice"]["yours"] is None
    answer(t, second, False)  # the third is not waited for
    assert not t.hand and t.asked is None
    v = view(t, out)
    assert "boards" not in v["hand"] and len(v["hand"]["board"]) == 5 and v["run_twice"] is None
    assert all("run" not in x for x in v["hand"]["wins"] + v["hand"]["log"])
    assert v["log"][-1]["text"] == f"{second.name} wants it once: the rest of the board is dealt once"
    assert [(e["count"], e["by"]) for e in t.events if e["event"] == "runs"] == [(1, second.id)]
    assert code(answer, t, third) == "stale"


def test_who_folded_does_not_vote():
    t = all_in(4, folds=1)
    out = next(p for p in t.people.values() if p.id not in t.asked)
    always(t, out, "once")
    assert t.asked and list(t.asked.values()) == [None] * 3
    everyone(t)
    assert t.hand.waiting == "deal"


# --- "always once", "always twice" ---

def always(t, p, what, now=NOW):
    t.command(p.id, {"type": "runs", "always": what}, now)


def ready(t, *said):
    """Before the first hand: what P0, P1, ... say, then everybody all in."""
    for p, what in zip(t.people.values(), said):
        if what:
            always(t, p, what)
    host(t, "start")
    while t.hand and not t.hand.waiting:
        r = t.hand.legal()["raise"]
        move(t, r["kind"], amount=r["max"]) if r else move(t, "call")
    return t


def test_twice_from_everybody_asks_nobody_and_waits_until_the_hands_are_shown():
    t = ready(make(3, run_twice="ask"), "twice", "twice", "twice")
    assert t.asked is None and t.hand.waiting == "deal"
    first = t.next_event(NOW)
    assert NOW + 4 < first < NOW + 7, "the page shows three hands before the first card"
    t.tick(first)
    assert t.next_event(first) == first + 1.5
    play_out(t, first)
    assert len(t.history[-1]["boards"][1]) == 5
    assert [(e["count"], e["by"]) for e in t.events if e["event"] == "runs"] == [(2, None)]


@pytest.mark.parametrize("said", [("once", None, None), ("twice", "once", "twice"), (None, None, "once"), ("once", "once", "twice")])
def test_one_always_once_asks_nobody(said):
    t = ready(make(3, run_twice="ask"), *said)
    assert not t.hand and "boards" not in t.history[-1] and t.asked is None
    assert t.log[-1]["text"].split(" wants it once")[0] in [person(t, i).name for i, x in enumerate(said) if x == "once"]


def test_always_twice_answers_for_a_closed_page_and_the_others_are_asked():
    t = make(3, run_twice="ask")
    t.set_online(person(t, 1).id, False, NOW)
    always(t, person(t, 1), "twice")
    t = reload(ready(t, None, None, None))
    assert t.asked == {person(t, 0).id: None, person(t, 1).id: True, person(t, 2).id: None}
    assert view(t, person(t, 0))["run_twice"]["twice"] == [1] and view(t, person(t, 1))["run_twice"]["yours"] is True
    answer(t, person(t, 0))
    answer(t, person(t, 2))
    assert t.hand.waiting == "deal"


def test_the_setting_is_private_kept_and_goes_when_they_leave():
    t = make(3, run_twice="ask")
    me, other = person(t, 1), person(t, 2)
    assert view(t, me)["you"]["runs"] is None  # nothing said at this table, so the page says what it remembers
    before = {k: v for k, v in view(t, other).items() if k != "now"}
    always(t, me, "once")
    assert view(t, me)["you"]["runs"] == "once" and {k: v for k, v in view(t, other).items() if k != "now"} == before
    t = reload(t)
    assert t.runs == {me.id: "once"}
    for bad in ("never", True, None):
        assert code(always, t, t.people[me.id], bad) == "invalid"
    old, hand = json.loads(json.dumps(t.dump()))
    del old["runs"]
    assert Table.load(old, hand, t.clock, NOW).runs == {}
    t.command(me.id, {"type": "leave"}, NOW)
    assert t.runs == {}


def test_saying_always_while_it_is_asked_answers_it():
    t = all_in(3)
    a, b, c = asked(t)
    always(t, a, "ask")
    assert t.asked[a.id] is None
    always(t, a, "twice")
    assert t.asked[a.id] is True
    always(t, a, "once")  # from the next hand: the answer was given
    assert t.asked[a.id] is True
    always(t, b, "once")
    assert not t.hand and "boards" not in t.history[-1]


@pytest.mark.parametrize("answers", [[], [True], [True, True]])
def test_no_answer_in_time_is_a_no(answers):
    t = all_in(3)
    for p, yes in zip(asked(t), answers):
        answer(t, p, yes)
    t.set_online(asked(t)[-1].id, False, NOW + 1)  # being offline changes nothing: the time still runs
    until = t.deadline
    assert t.next_event(NOW + 1) == until > NOW + 10
    t.tick(until - .1)
    assert t.asked
    t.tick(until)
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
    everyone(t, True)
    assert t.dump()[0]["asked"] is None


def test_over_the_wire_a_restart_between_the_runs(tmp_path):
    """Real sockets and disk. A yes reaches everybody, and the stored deck must finish both runs."""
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
        assert ps[1].send("run_twice", yes=True).get("ok")
        assert ps[1].state["run_twice"]["yours"] is True
        wait_for(lambda: ps[0].state["run_twice"]["twice"] == ps[2].state["run_twice"]["twice"] == [1])
        assert ps[0].send("run_twice", yes=True).get("ok")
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
