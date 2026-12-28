"""Tables with cents: every amount is a whole number of hundredths, and only the page makes text of it."""
import json
import random
import re
import shutil
import sys
from pathlib import Path

import pytest

from poker import handfile as hf
from poker import table as mod
from poker.table import Clock, NewTable, SeatRequest, Settings, Table, digest, parse
from test_handfile import HANDS, node as js_file, plain, random_hand, record
from test_review import CHECK, STATIC, node, play
from test_server_helpers import Player, site, table
from test_table import NOW, all_pass, code, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import amount as log_amount, replay  # noqa: E402

BLINDS = {"small_blind": 25, "big_blind": 50}
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def cents(n=3, **over):
    return make(n, **{"cents": True, "stack": 5000, "stakes": BLINDS, **over})


def money(script, data):
    return node(f'import * as M from "{STATIC}/money.js";\nimport {{ readFileSync }} from "node:fs";\n'
                f'const data = JSON.parse(readFileSync(0, "utf8"));\nconsole.log(JSON.stringify(({script})(data)));', data)


@needs_node
def test_text_and_back():
    amounts = [*range(0, 1300), 9999, 10000, 123475, 100000, 9999999, 10_000_000, *random.Random(3).sample(range(10_000_000), 3000)]
    want = [f"{n // 100:,}" + (f".{n % 100:02}" if n % 100 else "") for n in amounts]
    assert money("d => d.map(n => M.num(n, true))", amounts) == want
    assert money("d => d.map(n => M.amount(M.num(n, true), true))", amounts) == amounts
    assert money("d => d.map(n => M.num(n, false))", amounts) == [f"{n:,}" for n in amounts]
    assert money("d => d.map(n => M.signed(n, true))", [20, -20, 0, -123475]) == ["+0.20", "\u22120.20", "0", "\u22121,234.75"]
    assert money("d => d.map(n => M.num(n, true))", [19.6, 20.4, 99.7]) == ["0.20", "0.20", "1"]  # averages: EV


@needs_node
def test_what_people_type():
    typed = {"0.10": 10, ".1": 10, ".25": 25, "0.5": 50, "0,10": 10, ",5": 50, "5.": 500, "20": 2000, "1,234.75": 123475, " 1 000 ": 100000, "10,000": 1000000, "0": 0,
             "1,50": None, "1,00": None, "1.500": None, "0.123": None, "": None, ".": None, "-1": None, "abc": None, "1.2.3": None, "1e3": None}
    assert money("d => d.map(s => M.amount(s, true))", list(typed)) == list(typed.values())
    assert money("d => d.map(s => M.amount(s, false))", ["1,500", "20", "0.5", ""]) == [1500, 20, None, None]
    yes, no = ["0.10", ".1", "1,000.50", "0,10", "10.00"], ["10", "1,000", "1,00", "5.", "", "x"]
    assert money("d => d.map(M.hasCents)", yes + no) == [True] * len(yes) + [False] * len(no)


def test_the_table_says_so_and_never_changes():
    t, old = cents(), make()
    assert t.view_for(t.host, NOW)["table"]["cents"] is True and "cents" not in old.view_for(old.host, NOW)["table"]
    assert code(host, t, "settings", cents=False) == "invalid"
    host(t, "settings", stakes={"small_blind": 10, "big_blind": 20})
    assert t.cents and t.view_for(t.host, NOW)["table"]["stakes"]["small_blind"] == 10
    for bad in ({"stack": 0.5}, {"stakes": {"small_blind": 0.1, "big_blind": 0.2}}, {"cents": 1}):
        assert code(parse, NewTable, {"title": "T", "name": "P", "stack": 1, "pin": "123456", "stakes": BLINDS, "games": ["nlhe"], **bad}) == "invalid"


def test_the_host_can_switch_until_the_first_hand():
    t, new = make(3), {"small_blind": 10, "big_blind": 20}
    a, b, c = t.people.values()
    b.stack = b.bought_in = 50  # asked for less than usual
    b.limit, c.limit, t.bounty = 200, t.starting_stack, 5
    t.request(digest("late"), SeatRequest(name="Late", stack=30, limit=90), None, NOW)
    assert code(host, t, "settings", cents=True) == "invalid" and not t.cents  # the blinds must come with it
    host(t, "settings", cents=True, stakes=new)
    v = t.view_for(t.host, NOW)
    assert v["table"]["cents"] is True and t.stakes["big_blind"] == 20 and t.starting_stack == 2000 and t.bounty == 500
    assert [(p.stack, p.bought_in, p.limit) for p in (a, b, c)] == [(2000, 2000, None), (5000, 5000, 20000), (2000, 2000, 100 * 1000)]
    assert [(r["stack"], r["limit"]) for r in t.requests.values()] == [(3000, 9000)] and all(x["net"] == 0 for x in v["ledger"])
    host(t, "settings", cents=True, stakes=new)  # again: nothing is multiplied twice
    assert a.stack == 2000 and t.stakes["big_blind"] == 20
    lines, wrong = replay(t.events)
    assert not wrong and lines == t.view_for(t.host, NOW)["ledger"]
    host(t, "start")
    whole = make()
    host(whole, "start")
    assert whole.hand_number and code(host, whole, "settings", cents=True, stakes=new) == "cents_late" and not whole.cents and not whole.new_settings


def test_saved_tables_load():
    t = make()
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    del state["cents"]  # as stored before there were any
    again = Table.load(state, hand, Clock(), NOW)
    assert not again.cents and "cents" not in again.view_for(again.host, NOW)["table"]
    t = cents()
    assert Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW).cents


def test_who_asks_does_not_know_which_table_it_is():
    def asks(t, **m):
        t.request(digest("new"), parse(SeatRequest, {"name": "New", **m}), None, NOW)
        r = t.requests.popitem()[1]
        return r["stack"], r["limit"]
    whole, small = make(), cents()
    assert asks(small, stack=20, limit=60) == asks(small, stack=2000, limit=6000, cents=True) == (2000, 6000)
    assert asks(whole, stack=20, limit=60) == asks(whole, stack=2000, limit=6000, cents=True) == (20, 60)
    assert asks(whole, stack=2050, cents=True) == (20, None) and asks(whole, stack=50, cents=True) == (1, None)
    assert asks(small) == (5000, None) and asks(whole) == (1000, None) and asks(small, stack=9_000_000) == (mod.MAX_CHIPS, None)


def test_a_stranger_gets_the_same_answers(tmp_path):
    with site(tmp_path / "a.db") as s:
        got = []
        for more in ({}, {"cents": True, "stakes": BLINDS}):
            h = Player(s, "Maya").create(**more)
            leo = Player(s, "Leo")
            asked = leo.ask(h.code, stack=2050, cents=True)
            got.append((asked.status_code, asked.json(), leo.status().json()))
        assert got[0] == got[1]


def test_log_lines_carry_the_amounts():
    t = cents()
    p = person(t, 1)
    assert t.log[-1]["text"].endswith("joined with ¤") and t.log[-1]["amounts"] == [100000]  # 1000 chips
    host(t, "set_stack", person=p.id, stack=1234)
    assert t.log[-1] == {"at": mod._ms(NOW), "text": "Host set P1's stack to ¤", "amounts": [1234]}
    host(t, "flip_start", amount=250)
    assert t.log[-1]["amounts"] == [250]
    host(t, "flip_cancel")
    assert "amounts" not in t.log[-1]
    old = make()
    host(old, "set_stack", person=person(old, 1).id, stack=1234)
    assert old.log[-1] == {"at": mod._ms(NOW), "text": "Host set P1's stack to 1234"}
    assert code(parse, SeatRequest, {"name": "a¤b"}) == "invalid"  # so a name cannot take an amount's place


@needs_node
def test_a_log_line_becomes_text():
    lines = [{"text": "Leo joined with ¤", "amounts": [2000]}, {"text": "¤ of ¤", "amounts": [25, 123475]}, {"text": "Leo joined with 1000"}, {"text": "Leo left"}]
    assert money("d => { M.setCents(true); return d.map(M.line); }", lines) == ["Leo joined with 20", "0.25 of 1,234.75", "Leo joined with 1000", "Leo left"]


def numbers(x):
    if isinstance(x, dict):
        x = x.values()
    if isinstance(x, (dict, list)) or hasattr(x, "__iter__") and not isinstance(x, str):
        for y in x:
            yield from numbers(y)
    else:
        yield x


@pytest.mark.parametrize("seed", range(6))
def test_hands_with_cents_add_up(seed):
    """Odd amounts, side pots, run twice and splits: whole numbers all the way, the ledger ends at 0 and the game log agrees."""
    rng = random.Random(seed)
    t = cents(5, games=["nlhe", "pineapple", "plo", "sohe", "sodraw", "sodrawbacc", "sojack", "drawmabacc", "tictacbacc", "drawmaha49", "pass49"], rotate_every=2, double=seed % 2 == 1, run_twice="ask", stakes={"small_blind": rng.choice([1, 10, 25]), "big_blind": rng.choice([26, 50])})
    now = NOW
    for p in t.people.values():
        host(t, "set_stack", person=p.id, stack=rng.randint(60, 4000))
    host(t, "start")
    hands = 0
    while hands < 25:
        now += 1
        if not t.hand:
            hands += 1
            for p in t.people.values():
                if not p.stack:
                    t.command(p.id, {"type": "rebuy", "amount": rng.randint(101, 1999)}, now)
                    if p.rebuy:
                        host(t, "rebuy_answer", person=p.id, ok=True, now=now)
            now = max(now, t.next_at or now) + 30
            t.tick(now)
        elif t.asked:
            for pid in list(t.asked):
                if t.asked:
                    t.command(pid, {"type": "run_twice", "yes": True}, now)
        elif t.hand.waiting:
            now += 5
            t.tick(now)
        elif not all_pass(t, now, rng):
            legal, r = t.hand.legal(), t.hand.legal()["raise"]
            if pick := legal.get("pick"):
                move(t, pick["do"], now, cards=list(range(pick["count"])))
            elif legal["draw"]:
                move(t, "draw", now, cards=[])
            elif r and rng.random() < .4:
                move(t, r["kind"], now, amount=rng.randint(r["min"], r["max"]))
            else:
                move(t, "check" if legal["check"] else rng.choice(["call", "call", "fold"]), now)
        v = t.view_for(t.host, now)
        assert sum(x["net"] for x in v["ledger"]) == 0
        assert not any(isinstance(x, float) for x in numbers([v["ledger"], v["people"], v["hand"], v["table"]["stakes"], v["rebuys"]]))
    lines, wrong = replay(t.events)
    assert not wrong and [x["net"] for x in lines] == [x["net"] for x in t.view_for(t.host, now)["ledger"]] or t.hand
    assert t.events[0]["cents"] is True


def test_the_log_on_the_server_reads_as_money():
    assert [log_amount(n, True, True) for n in (1250, -5, 123475)] == ["+12.50", "-0.05", "+1,234.75"] and log_amount(-1250, False) == "-1250"


# --- hand files and the history ---

def test_hand_files_say_that_they_count_in_hundredths():
    for seed in range(60):
        hand, start, me = random_hand(seed)
        obj = hf.dump_hand(hand, me, cents=True)
        bare = hf.dump_hand(hand, me)
        assert obj["v"] == max(8, bare["v"]) and obj["cents"] is True and "cents" not in bare and bare["v"] != 8
        assert {**obj, "v": bare["v"]} == {**bare, "cents": True}
        text = hf.dumps(obj)
        assert hf.loads(text) == ([obj], []) and hf.anonymize(obj)["cents"] is True
        assert hf.compile_hand(obj).steps == hf.compile_hand(bare).steps


@needs_node
def test_both_writers_agree():
    records, want = [], []
    for seed in range(min(60, HANDS)):
        hand, start, me = random_hand(seed)
        if hand.game in ("nlhe", "plo", "plo5", "plo6", "drawmaha", "tictac", "tesseract"):
            records.append(record(hand, start, me) | {"cents": True})
            want.append(hf.dump_hand(hand, me, cents=True))
    got = js_file("return data.map((r) => h.fromRecord(r));", records)
    assert records and [{k: v for k, v in g.items() if k != "actions"} for g in got] == [{k: v for k, v in w.items() if k != "actions"} for w in plain(want)]


@needs_node
@pytest.mark.parametrize("seed", [1, 2])
def test_history_with_cents(seed, monkeypatch):
    states, truth = play(seed, monkeypatch, cents=True, stakes=BLINDS)
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"] and got["out"]["full"]["stats"]["cents"] is True, got["bad"]
    text = node(f'import * as R from "{STATIC}/review.js";\nimport {{ readFileSync }} from "node:fs";\nconst s = new R.Store({{getItem: () => null, setItem() {{}}, removeItem() {{}}, key: () => null, length: 0}});'
                's.open("t"); JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x)); console.log(JSON.stringify(s.sorted().filter((x) => x.hand).map((x) => R.asText(x.hand))));', states)
    assert "0.25/0.50" in text[0].split("\n")[0] and not any(re.search(r"\.\d(?!\d)|\.\d{3}", x) for x in text)
