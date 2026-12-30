"""The usage log (docs/SPEC.md): names from a list and steps of numbers, nothing else, and never in the way of a table."""
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from poker import uxlog
from poker.uxlog import COMMAND, CONTROLS, DAYS, KINDS, SECRET, UxLog, checked, evening
from test_server_helpers import FREE, Player, act, actor, join, site, table, wait_for

ROOT = Path(__file__).parents[1]
STATIC = ROOT / "poker" / "static"
NOW = 1_800_000_000
FINE = [["page", "phone", "touch", 0], ["press", "chat", "", 3], ["dead", "act", "off", 1], ["open", "ledger", "ledger", 0], ["left", "dialog", "leave", 2400], ["shut", "blinds", "key", 9000],
        ["turn", "act", "", 3100], ["pick", "game", "builder", 12_000], ["did", "chat", "", 1], ["no", "rebuy", "own_limit", 1], ["set", "cloth", "", 1], ["gone", "socket", "", 1800],
        ["speed", "trip", "", 43], ["slow", "frames", "", 7], ["error", "table", "TypeError Cannot read properties of undefined (reading 'x')", 12]]


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as running:
        yield running


def tell(p, *events):
    p.ws.send(json.dumps({"type": "ux", "events": list(events)}))


def rows(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute("SELECT evening, who, kind, what, how, n FROM events ORDER BY rowid").fetchall()
    finally:
        db.close()


def stored(s):
    """What has come so far, written now."""
    s.server.ux.flush().result(5)
    return rows(s.server.ux.path)


def heard(s, n):
    wait_for(lambda: len(s.server.ux.rows) >= n)


# --- what is kept ---

def test_every_kind_is_kept_and_only_as_steps(s):
    a = Player(s).create().open()
    tell(a, *FINE)
    heard(s, len(FINE) + 1)
    got = stored(s)
    assert {r[2] for r in got} == {*KINDS, "error", "release"} and len({r[1] for r in got}) == 1 and got[0][0] == evening(time.time())
    assert [r[2:] for r in got[1:]] == [
        ("page", "phone", "touch", 0), ("press", "chat", "", 3), ("dead", "act", "off", 1), ("open", "ledger", "ledger", 0), ("left", "dialog", "leave", 2000), ("shut", "blinds", "key", 7000),
        ("turn", "act", "", 3000), ("pick", "game", "builder", 10_000), ("did", "chat", "", 1), ("no", "rebuy", "own_limit", 1), ("set", "cloth", "", 1), ("gone", "socket", "", 1500),
        ("speed", "trip", "", 30), ("slow", "frames", "", 7), ("error", "table", "TypeError Cannot read properties of undefined reading \u2026", 12)]


def test_nothing_private_gets_in_through_any_field(s):
    """A card, a name, a chat text, a table code, a cookie, a person's id and a typed amount, in every place of every event."""
    a = Player(s, "Zebulon").create(title="Velvet Room").open()
    b = join(a, "Ottoline")
    a.do("chat", text="the sauce is burning")
    private = ["As", "Kd", "As Kd", "Zebulon", "Ottoline", "Velvet Room", "the sauce is burning", "sauce", a.code, a.cookie, a.id, b.id, "1234.56", "987654", 987654, 1234.56, -7]
    for x in private:
        events = [[*e[:i], x, *e[i + 1:]] for e in FINE for i in range(4)] + [[*e, x] for e in FINE] + [x, [x], [x] * 4, {"what": x}]
        for i in range(0, len(events), 20):
            tell(a, *events[i:i + 20])
            tell(b, ["error", "app", f"Error {x} is not defined {x}", 3], ["error", "app", f"{x}{x}", 3])
    tell(b, ["press", "chat", "", 1])
    wait_for(lambda: any(r[2:] == ("press", "chat", "", 1) for r in s.server.ux.rows))
    got = stored(s)
    assert len(got) > 50
    everything = Path(s.server.ux.path).read_bytes()
    for x in private:
        if len(str(x)) > 2:
            assert str(x).encode() not in everything, x
        assert not any(str(x) in str(v).split() for r in got for v in r[2:]), x
    known = {row for e in FINE if (row := checked(e))}
    for _, who, kind, what, how, n in got:  # and nothing else that is new either
        assert kind == "release" or kind == "error" and set(how.split()) <= uxlog.WORDS | {"\u2026"} or (kind, what, how, n) in known or kind in KINDS and what in KINDS[kind][0] and how in KINDS[kind][1] and n in KINDS[kind][2]
    game = {p for t in s.server.rooms.values() for p in t.table.people} | {t.table.log_id for t in s.server.rooms.values()} | set(s.server.rooms)
    assert not {str(v) for r in got for v in r} & game


def test_what_is_told_to_nobody_is_not_here_either():
    assert SECRET == {"like", "see_answer", "red_black", "red_black_keep"} and not SECRET & COMMAND
    assert not checked(["did", "like", "", 1]) and not checked(["no", "see_answer", "stale", 1])
    said = {x for x in CONTROLS if re.search("fold|call|raise|check|yes|no$|keep|swap|once|twice$", x)}
    assert said <= {"run-twice"}, "one answer to a question, or one action, told apart from the others"


def test_one_number_for_a_table_and_an_evening(tmp_path):
    log = UxLog(str(tmp_path / "ux.db"))
    for tbl, token, at in (("t1", "x", NOW), ("t1", "x", NOW + 60), ("t2", "x", NOW), ("t1", "y", NOW), ("t1", "x", NOW + 86_400)):
        log.take(tbl, token, [["did", "act", "", 1]], at)
    log.close()
    who = [r[1] for r in rows(log.path) if r[2] == "did"]
    assert who[0] == who[1] and len(set(who)) == 4
    assert evening(1_798_592_400) == evening(1_798_592_400 + 6 * 3600) == "2026-12-29"  # 8 in the evening and 2 at night in New York


# --- never sent, never answered ---

def test_nobody_is_sent_a_word_of_it(s):
    a, b = table(s, 2)
    a.do("start")
    actor([a, b])
    time.sleep(.2)
    n = len(a.got), len(b.got)
    tell(a, *FINE)
    tell(a, "junk", 7)
    a.ws.send(json.dumps({"type": "ux", "events": "no list"}))
    a.ws.send(json.dumps({"type": "ping", "t": 1}))
    wait_for(lambda: a.pongs)
    time.sleep(.2)
    assert (len(a.got), len(b.got)) == (n[0] + 1, n[1])
    assert s.http.get("/ux.db").status_code == s.http.get("/api/ux").status_code == 404


def test_not_for_practice(s):
    p = Player(s)
    p.code = p.http("POST", "/api/practice", {}).json()["code"]
    p.open()
    tell(p, *FINE)
    p.ws.send(json.dumps({"type": "ping", "t": 1}))
    wait_for(lambda: p.pongs)
    assert not s.server.ux.rows


# --- limits ---

def test_too_often_and_too_much_is_dropped(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "ux": (3, 0)}) as s:
        a = Player(s).create().open()
        for _ in range(20):
            tell(a, ["did", "act", "", 1])
        assert a.do("chat", text="hi") and not a.closed
        assert sum(r[2] == "did" for r in s.server.ux.rows) == 3
    log = UxLog(str(tmp_path / "ux2.db"))
    log.take("t", "x", [["did", "act", "", 1]] * 500, NOW)
    assert len(log.rows) == 81
    for _ in range(200):
        log.take("t", "x", [["did", "act", "", 1]] * 80, NOW)
    assert len(log.rows) < uxlog.WAITING + 81
    log.close()


@pytest.mark.parametrize("event", [[], ["press"], ["press", "chat", "", True], ["press", "chat", "", 1.0], ["press", "chat", "", -1], ["press", "chat", "", 201], ["press", ["chat"], "", 1], [["press"], "chat", "", 1],
                                   ["press", "nope", "", 1], ["press", "chat", "nope", 1], ["turn", "act", "", 3_600_001], ["error", "nope", "Error", 1], ["error", "app", "Error", 99_999], ["release", "x", "", 0], None, "press", {}])
def test_anything_else_is_thrown_away(event):
    assert checked(event) is None


# --- how long, how much ---

def test_old_evenings_go_by_themselves(tmp_path):
    log = UxLog(str(tmp_path / "ux.db"))
    for day in range(DAYS + 5):
        log.take("t", "x", [["did", "act", "", 1]], NOW + day * 86_400)
        log.flush().result(5)
    nights = {r[0] for r in rows(log.path)}
    assert len(nights) == DAYS and min(nights) == evening(NOW + 5 * 86_400)
    log.close()


def test_it_stays_small(tmp_path, monkeypatch):
    monkeypatch.setattr(uxlog, "PAGES", 60)
    monkeypatch.setattr(uxlog, "FULL", 50)
    log = UxLog(str(tmp_path / "ux.db"))
    for i in range(300):
        log.take("t", str(i), [["error", "app", "TypeError Cannot read properties of undefined", 5]] * 40, NOW)
        log.flush().result(5)
        assert Path(log.path).stat().st_size <= 60 * 4096 and not log.quiet
    assert len({r[1] for r in rows(log.path)}) > 10 and rows(log.path)[-1][1] == log.who["t", "299"]  # the newest are there
    log.close()
    assert uxlog.PAGES * 4096 < 50_000_000


# --- it never stops a table ---

@pytest.mark.parametrize("how", ["not a database", "a folder", "another version", "locked"])
def test_a_broken_file_stops_nothing(tmp_path, how, caplog):
    path, other = tmp_path / "ux.db", None
    if how == "not a database":
        path.write_text("x" * 5000)
    elif how == "a folder":
        path.mkdir()
    else:
        other = sqlite3.connect(path, isolation_level=None)
        other.execute("CREATE TABLE events (something TEXT)")
        if how == "locked":
            other.execute("BEGIN EXCLUSIVE")
    with site(tmp_path / "p.db") as s:
        players = table(s, 2)
        players[0].do("start")
        for _ in range(2):
            tell(players[0], *FINE)
            heard(s, 10)
            s.server.ux.flush()
            p = actor(players)
            assert act(p, "call" if p.state["legal"].get("call") else "check")["ok"]
            s.server.ux.job.result(5)
        assert not players[0].closed and not s.server.ux.rows
    assert [r.getMessage() for r in caplog.records if "usage log" in r.getMessage()] == [r.getMessage() for r in caplog.records if "usage log" in r.getMessage()][:1] != []
    if other:
        other.close()


def test_a_slow_disk_holds_up_nobody(tmp_path):
    log = UxLog(str(tmp_path / "ux.db"))
    real, log._write = log._write, lambda rows: (time.sleep(.5), real(rows))
    start = time.perf_counter()
    for i in range(50):
        log.take("t", str(i), FINE, NOW)
        log.flush()
    assert time.perf_counter() - start < .4 and log.rows
    log.close()
    assert len({r[1] for r in rows(log.path)}) == 50


# --- the page: static/ux.js in node, with as much of a browser as it touches ---

PAGE = """
const kept = new Map(%s), heard = {}, on = (t, f) => (heard[t] ||= []).push(f), idle = [];
globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)) };
globalThis.document = { querySelector() {}, documentElement: { dataset: {}, style: { setProperty() {} }, clientWidth: 390, clientHeight: 664 }, addEventListener: on, hidden: false };
globalThis.addEventListener = on; globalThis.window = globalThis; globalThis.matchMedia = () => ({ matches: true, addEventListener() {} });
globalThis.getComputedStyle = () => ({ cursor: "default" }); globalThis.requestIdleCallback = (f) => idle.push(f); globalThis.PerformanceObserver = undefined;
let ticks = []; globalThis.setInterval = (f, ms) => { ticks.push([f, ms]); return ticks.length; }; globalThis.clearInterval = () => {};
let clock = 1000; performance.now = () => clock;
const ux = await import("file://%s/ux.js"), { cfg, setLook } = await import("file://%s/looks.js");
const got = [], node = (localName, id = "", cls = "", more = {}) => ({ localName, id, classList: cls.split(" ").filter(Boolean), matches: () => localName === "button", ...more });
const fire = (t, e) => { for (const f of heard[t] || []) f(e); }, tap = (path, type = "click", detail = 1) => fire(type, { type, detail, composedPath: () => path });
const go = (table = {}) => ux.start({ tell: (m) => got.push(m), state: () => ({ table }), rtt: () => 40 });
const beat = () => { for (const [f, ms] of ticks) if (ms === 10_000) f(); }, minute = () => { for (const [f, ms] of ticks) if (ms === 60_000) f(); };
const events = () => { beat(); return got.splice(0).flatMap((m) => m.events); }, rest = () => new Promise((r) => setTimeout(r, 5));
%s
"""


def js(code, **kept):
    p = subprocess.run(["node", "--input-type=module", "-e", PAGE % (json.dumps([[k, json.dumps(v)] for k, v in kept.items()]), STATIC, STATIC, code)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout.splitlines()[-1])


def test_the_page_names_what_was_pressed_and_never_by_its_text():
    got = js("""go(); events();
      const pills = node("div", "", "pills"), bar = node("section", "", "bar wait");
      tap([node("span", "", "", { textContent: "Call 1,250" }), node("button", "", "a call", { textContent: "Call 1,250" }), node("div", "", "go"), bar]);
      tap([node("button", "", "sit", { textContent: "Ann is waiting" }), pills]); tap([node("button", "", "sit", { textContent: "Ann" }), pills]);
      tap([node("button", "nav-chat")], "click", 0);
      tap([node("button", "", "nobody-knows", { textContent: "Ann" })]);
      const off = node("button", "", "a raise", { disabled: true }); tap([off, node("div", "", "go"), bar], "pointerup");
      tap([node("div", "", "card at")]); tap([node("p", "", "words")]);
      console.log(JSON.stringify(events()));""")
    assert got == [["press", "act", "", 1], ["press", "sit-out", "", 2], ["press", "chat", "key", 1], ["press", "other", "", 1], ["dead", "act", "off", 1], ["dead", "card", "nothing", 1]]
    assert all(checked(e) for e in got)


def test_a_press_does_no_work_before_the_page_is_idle():
    assert js("""go(); idle.length = 0; const n = node("button", "nav-chat"); let looked = 0; Object.defineProperty(n, "id", { get() { looked++; return "nav-chat"; } });
      tap([n]); tap([n]); const before = looked; for (const f of idle.splice(0)) f(); console.log(JSON.stringify([before, looked > 0, got.length]));""") == [0, True, 0]


def test_places_turns_picks_and_answers():
    got = js("""go(); events();
      const ok = Promise.resolve({}), press = (id) => { tap([node("button", id)]); };
      press("nav-ledger"); ux.seen("panel", "ledger"); clock += 4000; ux.seen("panel", null);
      clock += 5000; ux.seen("panel", "settings"); ux.seen("page", "blinds"); clock += 3000; press("x"); ux.sent("settings", { stakes: 7 }, ok); ux.seen("panel", null);
      press("nav-leave"); let shut; ux.asked({ addEventListener: (t, f) => { shut = f; } }); clock += 2000; shut();
      clock += 9000; ux.turn("h 1"); clock += 3000; press("x"); ux.sent("act", { action: "raise", amount: 1250 }, ok); ux.turn("");
      clock += 9000; ux.turn("h 2"); clock += 700; ux.sent("act", {}, ok); ux.turn("");
      ux.turn("bet h"); clock += 20000; ux.turn("");
      ux.turn("game"); tap([node("button", "", ""), node("div", "", "mix-tabs")]); clock += 8000; press("x"); ux.sent("choose_game", { game: "x-6" }, ok); ux.turn("");
      ux.turn("game"); clock += 1000; ux.sent("choose_game", { game: "random" }, ok); ux.turn("");
      ux.sent("like", { game: "plo" }, ok); ux.sent("rebuy", { amount: 777 }, Promise.reject(new Error("own_limit")));
      await rest(); console.log(JSON.stringify(events().filter((e) => e[0] !== "press")));""")
    assert got == [["open", "ledger", "ledger", 0], ["left", "ledger", "ledger", 4000], ["open", "settings", "key", 0], ["open", "blinds", "key", 0], ["shut", "settings", "key", 3000], ["shut", "blinds", "key", 3000],
                   ["open", "dialog", "leave", 0], ["left", "dialog", "leave", 2000], ["turn", "act", "", 3000], ["turn", "act", "ahead", 700], ["turn", "bet", "late", 20_000], ["pick", "game", "builder", 8000],
                   ["pick", "game", "random", 1000], ["did", "settings", "", 1], ["did", "act", "", 2], ["did", "choose_game", "", 2], ["no", "rebuy", "own_limit", 1]]
    assert all(checked(e) for e in got) and not re.search("1250|777|raise|plo", json.dumps(got))


def test_no_price_card_or_colour_of_a_sale_or_a_pick():
    """What a press in the box for red or black is called tells nothing either: it has no name there."""
    got = js("""go(); events(); const ok = Promise.resolve({});
      ux.sent("sell", { hand: "h1", card: 2, amount: 1250 }, ok); ux.sent("sell_pay", { hand: "h1", person: "c96f", n: 7 }, ok); ux.sent("sell_off", {}, ok);
      ux.sent("sell", { hand: "h1", card: 3, amount: 1250 }, Promise.reject(new Error("too_soon"))); ux.sent("sell", {}, Promise.reject(new Error("cards_move")));
      const no = Promise.reject(new Error("illegal")); no.catch(() => {}); ux.sent("red_black", { hand: "h1", colour: "red" }, ok); ux.sent("red_black", { hand: "h1", colour: "black" }, no);
      for (const colour of ["red", "black"]) tap([node("i", "", "", { textContent: "Red" }), node("button", "", `btn ${colour}`, { textContent: colour }), node("div", "", "two"), node("section", "", "aim colours")]);
      tap([node("button", "", "btn white", { textContent: "Sell for 1,250" }), node("form"), node("section", "", "aim paying")]);
      await rest(); console.log(JSON.stringify(events()));""")
    assert sorted(got) == [["did", "sell", "", 1], ["did", "sell_off", "", 1], ["did", "sell_pay", "", 1], ["no", "sell", "cards_move", 1], ["no", "sell", "too_soon", 1], ["press", "other", "", 2], ["press", "pay-to-see", "", 1]]
    assert all(checked(e) for e in got) and not re.search("1250|c96f|h1|colour|red|black", json.dumps(got))


def test_errors_speed_and_a_lost_connection():
    got = js("""go(); const e = new TypeError("Cannot read properties of undefined (reading 'Ann') at https://poker.example/t/SECRETCODE 1250"); e.stack = "x\\n at f (https://poker.example/static/table.js:12:5)";
      ux.bad(e); ux.bad(e); fire("error", { error: null, message: "x", filename: "https://poker.example/static/app.js", lineno: 7 });
      ux.online(false); clock += 1800; ux.online(false); ux.online(true); minute();
      console.log(JSON.stringify(events()));""")
    assert got[0] == ["page", "phone", "touch", 0] and [e[1] for e in got if e[0] == "error"] == ["table", "app"] and ["table", 12] in [[e[1], e[3]] for e in got]
    assert not re.search("Ann|SECRET|1250|http", json.dumps(got)) and ["gone", "socket", "", 1800] in got and ["speed", "trip", "", 40] in got
    assert all(checked(e) for e in got)


def test_off_means_nothing_is_sent():
    everything = """const all = () => { tap([node("button", "nav-chat")]); ux.seen("panel", "chat"); ux.seen("panel", null); ux.turn("h 1"); ux.sent("act", {}, Promise.resolve({})); ux.online(false); ux.online(true);
      ux.bad(Object.assign(new Error("x"), { stack: "/static/app.js:1:1" })); minute(); setLook("deck", "2"); document.hidden = true; fire("visibilitychange"); document.hidden = false; };"""
    assert js(everything + "go(); all(); await rest(); beat(); console.log(got.length)", **{"poker-table": {"cloth": "classic", "usage": False}}) == 0
    assert js(everything + "go(); all(); await rest(); beat(); const n = got.splice(0).length; all(); got.length = 0; tap([node('button', 'nav-chat')]); setLook('usage', false); await rest(); beat(); all(); await rest(); beat();"
                           "console.log(JSON.stringify([n > 0, got.length]))") == [True, 0]
    assert js(everything + "go(); events(); tap([node('button', 'nav-chat')]); fire('storage', { key: 'poker-table', newValue: JSON.stringify({ usage: false }) }); all(); await rest(); beat(); console.log(got.length)") == 0
    assert js(everything + "go({ practice: true }); all(); await rest(); beat(); console.log(got.length)") == 0


def test_a_batch_fits_in_a_message_and_a_long_line_is_cut():
    sizes, left = js("""go(); events(); for (let i = 0; i < 5000; i++) { ux.online(false); clock += 100; ux.online(true); }
      for (let i = 0; i < 9; i++) beat(); console.log(JSON.stringify([got.map((m) => JSON.stringify(m).length), got.flatMap((m) => m.events).length]));""")
    assert max(sizes) < 4096 and left == 200


def test_the_lists_are_those_of_the_page():
    """A setting or a page of the settings that is new gets its name in ux.js, or it is not counted."""
    assert js("console.log(JSON.stringify(Object.keys(cfg)))") == json.loads(re.search(r"^const SETTINGS = (.*);$", (STATIC / "ux.js").read_text(), re.M)[1])
    panel, settings = (STATIC / "panel.js").read_text(), (STATIC / "settings.js").read_text()
    views = re.findall(r'\["(\w+)"', panel.split("const VIEWS = ")[1].split("\n")[0])
    pages = re.findall(r"^    (\w+): \[\"", settings.split("const PAGES = {")[1].split("\n  };")[0], re.M) + re.findall(r"(\w+): \[\"", settings.split("OWN = {")[1].split("}")[0])
    assert {*views, *pages, "hands", "dialog"} == uxlog.PLACES
    assert all(re.fullmatch(r"[a-z-]{2,20}", x) for x in CONTROLS)


# --- the report ---

def test_the_report(tmp_path):
    log = UxLog(str(tmp_path / "ux.db"), "abc")
    for night, people in ((NOW, 2), (NOW + 86_400, 4)):
        for i in range(people):
            log.take("t", str(i), [["page", "phone" if i % 2 else "laptop", "touch", 0], ["press", "chat", "", 2], ["turn", "act", "", 3000], ["left", "dialog", "leave", 1000]] + [["no", "rebuy", "own_limit", 1]] * (i == 0), night)
    log.close()
    out = tmp_path / "page.html"
    p = subprocess.run([sys.executable, ROOT / "tools" / "ux_report.py", log.path, "--html", out], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    assert (r["people"], r["people_before"]) == (4, 2) and r["used"] == [{"name": "chat", "count": 8, "people": 4, "few": False, "before": {"count": 4, "people": 2}}]
    assert r["refusals"][0]["few"] and r["places"][0]["name"] == "dialog from leave" and r["places"][0]["left"] == 4 and "sit-out" in r["never"]
    assert {x["name"]: x["people"] for x in r["screens"]} == {"phone": 2, "laptop": 2}
    text = out.read_text()
    assert "(few)" in text and "<script" not in text and "http" not in text
    assert not any(str(row[1]) in p.stdout + text for row in rows(log.path)), "a person's number is in the report"
