"""The permanent game log: enough to rebuild the ledger, and never a card."""
import json
import random
import re
import sqlite3
import sys
from pathlib import Path

import pytest

from poker import buying, craps, done, evening, house, ofc, openface, payments, redblack
from poker import store as store_mod
from poker import table as mod
from poker import waitlist, watch
from poker.store import GameLog
from poker.table import Clock, Table
from conftest import enough
from test_privacy_hands import CARD, strings
from test_server_helpers import Player, act, actor, join, site, table, wait_for
from test_table import NOW, add, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import read, replay  # noqa: E402

# Written out on purpose: a new field in the log must be added here, and so be looked at, before the suite passes.
SETTINGS = {"build", "title", "stakes", "games", "names", "rotate_every", "run_twice", "roll", "peel", "choice", "draw", "even", "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "bomb", "bomb_dice", "double", "straddle", "house", "openface", "craps", "ofc", "ofc_point", "ofc_jokers", "red_black", "red_black_amount", "house_wait", "side_bets", "bounty_card", "hot_streak", "side", "side_amount", "squids", "rake", "rake_cap", "throws", "sweat", "pay_to_see", "watch", "credit", "flips", "buy_min", "buy_max", "match"}
FIELDS = {
    "create": SETTINGS | {"starting_stack", "cents"}, "snapshot": SETTINGS | {"host", "people", "gone", "cents", "raked"}, "settings": SETTINGS | {"names", "by"},
    "settings_now": SETTINGS, "restored": {"number", "aside", "raked", "beside"}, "close": {"why"},
    "request": {"request", "name", "stack", "limit", "watch"}, "decline": {"request", "by"},
    "wait": {"request", "name", "stack", "by"}, "wait_ask": {"request"}, "wait_pass": {"request"}, "wait_first": {"request", "by"}, "wait_end": {"request", "why", "by"},
    "join": {"person", "name", "seat", "stack", "bought_in", "limit", "by", "resumes"}, "leave": {"person"}, "kick": {"person", "by"},
    "out": {"person", "name", "stack", "bought_in"}, "sit_out": {"person"}, "sit_in": {"person"},
    "put_out": {"person", "by"}, "put_in": {"person", "by"}, "merge": {"person", "into", "by"},
    "unmerge": {"person", "name", "bought_in", "stack", "into", "into_bought_in", "into_stack", "side", "beside", "by"},
    "timeout": {"person", "connected"}, "device": {"person", "via"}, "device_approve": {"person", "by"},
    "device_answer": {"person", "mine"}, "host": {"person", "by"}, "cohost": {"person", "by"}, "lock": {"locked", "by"}, "last_round": {"on", "by"}, "finish": {"on", "by"}, "paid": {"person", "to", "amount", "by"}, "unpaid": {"person", "to", "amount", "by"}, "leaving": {"person", "minutes", "hands"},
    "unlock_pin": {"person", "by"}, "set_pin": {"person"}, "start": {"by"}, "pause": {"by"},
    "set_stack": {"person", "stack", "by"}, "add_stack": {"person", "amount", "by"}, "rebuy": {"person", "amount", "limit"}, "rebuy_cancel": {"person"}, "top_up": {"person", "to", "match"}, "bankroll": {"person", "limit", "asks"}, "credit": {"person", "limit", "by"}, "buy_in": {"person", "free", "by"}, "bankroll_answer": {"person", "ok", "limit", "by"},
    "rebuy_answer": {"person", "ok", "amount", "by"}, "chips": {"person", "why", "change", "stack", "bought_in"},
    "flip": {"amount", "by", "vote", "of", "game", "double"}, "flip_ask": {"amount", "of"}, "flip_ok": {"by"}, "flip_join": {"person", "yes"}, "flip_off": {"by"},
    "choice": {"person", "game", "bomb", "double", "by"}, "roll": {"number", "person", "call", "roll", "picked"},
    "deal": {"number", "hand", "game", "flip", "bomb", "by_dice", "double", "straddle", "button", "stakes", "players"}, "street": {"number", "name", "run"}, "runs": {"number", "count", "by"},
    "sweat": {"number", "person", "to"}, "sell": {"number", "person", "amount", "cards"}, "show_now": {"number", "person", "cards"}, "see_ask": {"number", "person", "to", "amount", "cards"}, "see": {"number", "person", "payer", "amount", "cards"},
    "red_black": {"number", "person", "colour", "amount"}, "stand_in": {"number", "person", "to"}, "take_back": {"number", "seat", "person"},
    "act": {"number", "seat", "person", "action", "amount", "count", "by"},
    "end": {"number", "hand", "pots", "wins", "rake", "players"}, "void": {"number", "hand"},
    "house_choice": {"person", "game", "max_bet", "sides"}, "house_deal": {"number", "hand", "game", "cap", "max_bet", "sides", "fee", "bank", "players"},
    "house_act": {"number", "seat", "person", "action", "amount", "spot", "sides", "by"}, "house_end": {"number", "hand", "bank", "players"},
    "ofc_choice": {"person", "point", "jokers"}, "ofc_deal": {"number", "hand", "point", "jokers", "button", "players"}, "ofc_set": {"number", "seat", "person", "round", "by"},
    "ofc_end": {"number", "hand", "point", "players"},
    "openface_ask": {"person", "to", "point", "stop", "jokers", "match"}, "openface_start": {"match", "who", "point", "stop", "jokers"}, "openface_join": {"match", "person"},
    "openface_deal": {"match", "number", "hand", "button", "who", "fantasy"}, "openface_set": {"match", "number", "person", "round", "by"}, "openface_end": {"match", "number", "hand", "point", "players"},
    "openface_out": {"match", "person", "why"}, "openface_over": {"match", "why", "by", "players"},
    "watch": {"person", "name", "by", "was"}, "watch_end": {"person", "why", "by"},
    "side_answer": {"person", "terms", "ok"}, "side_on": {"terms", "people"}, "side_off": {"terms"},
    "round": {"kind", "amount", "total", "need", "people"}, "aside_more": {"person", "amount"}, "round_off": {"kind"}, "aside_back": {"why", "back"},
    "side": {"kind", "number", "person", "each", "missing", "aside", "left", "moves"}, "squid": {"number", "person", "stake", "got", "held", "why"},
    "craps_open": {"person", "max_bet", "fund", "rules"}, "craps_on": {"person", "on"}, "craps_bet": {"person", "bet", "number", "amount"}, "craps_closing": {"person"}, "craps_left": {"person", "stays"},
    "craps_roll": {"dice", "was", "point", "shooter", "by", "bank", "bank_net", "back", "players"}, "craps_end": {"bank", "why", "net", "back"},
}
INNER = {"players": [{"seat", "person", "name", "stack"}, {"seat", "person", "start", "paid", "won", "refund", "end"}, {"seat", "person", "start", "staked", "end"},
                     {"seat", "person", "name", "stack", "fantasy"}, {"seat", "person", "start", "points", "missing", "end"},
                     {"person", "points", "net"}, {"person", "net"}],
         "wins": [{"run", "pot", "half", "seat", "amount"}], "people": [{"person", "name", "seat", "stack", "bought_in", "left"}],
         "gone": [{"person", "name", "stack", "bought_in"}], "back": [{"person", "amount"}]}
HAND_NAMES = re.compile(r"pair|flush|straight|kind|full house|high card|quads|trips", re.I)


def check_fields(events):
    for e in events:
        assert set(e) == FIELDS[e["event"]] | {"seq", "at", "event"}, e["event"]
        for key, shapes in INNER.items():
            assert all(set(x) in shapes for x in e.get(key) or [] if e["event"] not in ("round", "side_on") and (e["event"], key) != ("craps_roll", "back"))
        assert all(set(x) == {"from", "to", "amount"} for x in e.get("moves", []))


def recorded(source):
    """Every kind of event the code can make."""
    return set(re.findall(r'_record\(now, "(\w+)"', source))


def test_every_kind_of_event_is_listed():
    assert recorded(Path(mod.__file__).read_text()) | recorded(Path(house.__file__).read_text()) | recorded(Path(watch.__file__).read_text()) | recorded(Path(evening.__file__).read_text()) | recorded(Path(buying.__file__).read_text()) | recorded(Path(done.__file__).read_text()) | recorded(Path(waitlist.__file__).read_text()) | recorded(Path(ofc.__file__).read_text()) | recorded(Path(payments.__file__).read_text()) | recorded(Path(openface.__file__).read_text()) | recorded(Path(craps.__file__).read_text()) | recorded(Path(redblack.__file__).read_text()) | {"join"} == set(FIELDS)


def cards_in(text: str) -> list[str]:
    """Cards in whole pieces of quoted text, also in rows that are gone. Only there: SQLite cuts old rows anywhere and puts its own bytes
    behind them, so `"seat": 2` with an s after it, or the first two letters of an id, are not cards."""
    whole = re.findall(r'(?<=[\[{:, ])"([^"]*)"(?=[\]},:])', text)
    return [x for x in whole if re.search(r"(?<![0-9A-Za-z])" + CARD.pattern + r"(?![0-9A-Za-z])", x)]


def test_the_scan_knows_a_card_from_a_cut_row():
    for leak in ({"card": "3s"}, {"cards": ["Ah", "Td"]}, {"by": "won with Ks Kd"}, {"2c": 1}):
        assert cards_in("xx\n" + json.dumps({"seat": 1, **leak, "by2": "x"})[3:] + "\nyy"), leak
    for cut in ('"number": 18, "seat": 2s', '"seat": 2s{"seq": 4, "event": "act"}', '"person": "9d', '"run": 1}4d', '{"seq": 4s', "3s{X"):
        assert not cards_in(cut), cut


def test_no_card_ever_reaches_the_log(tmp_path, monkeypatch):
    """Showdowns, shown cards and rabbit hunts, then every byte of the file."""
    hidden, new = set(), mod.Hand.new

    def spy(*a):
        h = new(*a)
        deck = h.dump()["decks"][0]
        hidden.update(deck["salts"], h.view(None)["seals"][0])
        return h

    monkeypatch.setattr(mod.Hand, "new", spy)
    rng = random.Random(5)
    endings = set()
    with site(tmp_path / "p.db", clock=Clock(between_hands=0.15, runout=0.02)) as s:
        ps = table(s, 4, games=["plo", "nlhe"], rotate_every=2, run_twice="ask")
        ps[0].do("chat", text="marker-in-the-chat")
        hidden |= {"marker-in-the-chat", ps[0].code, "135790", *(p.cookie for p in ps)}
        ps[0].do("start")
        last = None
        for n in range(24):
            wait_for(lambda: all(p.state["hand"] and not p.state["hand"]["done"] and p.state["hand"]["hand"] != last for p in ps))
            while not ps[0].state["hand"]["done"]:
                turn = ps[0].state["hand"]["turn"]
                if ps[0].state["run_twice"]:
                    said = [q.send("run_twice", yes=True) for q in ps if "yours" in (q.state["run_twice"] or {})]
                    assert all(a.get("ok") for a in said)
                if ps[0].state["hand"]["to_act"] is None:  # the rest of the board is coming
                    wait_for(lambda: all(q.state["hand"]["turn"] != turn or q.state["hand"]["done"] for q in ps))
                    continue
                p = actor(ps)
                legal = p.state["legal"]
                if n % 3 and rng.random() < 0.4 and not legal["check"]:
                    act(p, "fold")
                elif legal["raise"] and rng.random() < 0.15:
                    act(p, legal["raise"]["kind"], legal["raise"]["max"])
                else:
                    act(p, "check" if legal["check"] else "call")
                wait_for(lambda: len({(q.state["hand"]["turn"], q.state["hand"]["done"]) for q in ps}) == 1)
            done = ps[1].state["hand"]
            last = done["hand"]
            endings.add("twice" if "boards" in done else "once")
            endings.add("showdown" if any(x["shown"] for x in done["players"]) else "fold")
            ps[1].send("show", cards=[0, 1])
            if ps[1].send("rabbit", hand=last).get("ok"):
                endings.add("rabbit")
            for q in ps[0].state["people"]:
                if q["stack"] < 100:
                    ps[0].do("set_stack", person=q["id"], stack=1000)
        assert endings == {"showdown", "fold", "rabbit", "twice", "once"}
        ids = {p.id for p in ps}
        ledger = ps[0].state["ledger"]
        ps[0].do("pause")
        room = s.room(ps[0].code)
        wait_for(lambda: not room.table.events)
        log_id = room.table.log_id
    raw = b"".join(f.read_bytes() for f in tmp_path.iterdir() if f.name.startswith("gamelog.db"))
    assert (tmp_path / "gamelog.db").stat().st_mode & 0o777 == 0o600
    assert all(i.encode() in raw for i in ids), "the scan must be able to find things"
    assert not [h for h in hidden if h.encode() in raw]
    text = "\n".join(x.decode() for x in re.findall(rb"[\x20-\x7e]{4,}", raw))
    assert not cards_in(text) and not HAND_NAMES.search(text)
    [(tbl, events)] = read(tmp_path / "gamelog.db").items()
    assert tbl == log_id
    assert not [x for x in strings(events) if CARD.search(re.sub(r"^[0-9a-f]{16}$", "", x))]
    check_fields(events)
    lines, wrong = replay(events)
    assert not wrong and sum(e["event"] == "end" for e in events) >= 24
    assert {(x["person"], x["bought_in"]) for x in lines} == {(x["person"], x["bought_in"]) for x in ledger}


@pytest.mark.parametrize("seed", range(12))
def test_ledger_from_the_log_alone(seed):
    """Everything that moves chips, at random. After each step the log must tell the same ledger as the state."""
    rng = random.Random(seed)
    print("seed", seed)
    t, now, events, new = make(3, Clock(turn=30, bank=5, between_hands=6), games=["nlhe", "plo"], rotate_every=3, run_twice="ask", red_black=True,
                             bounty_card=15, double=seed % 2 == 0, side=("off", "stand", "squid")[seed % 3], side_amount=(0, 40, 25)[seed % 3], squids=(0, 3, 6, 12)[seed % 4], rake=(0, 5, 10)[seed % 3], rake_cap=(0, 12)[seed // 3 % 2]), NOW, [], 3
    host(t, "start")
    for _ in range(500):
        now += 1
        people = [p for p in t.people.values() if p.token]
        p = rng.choice(people)
        roll = rng.random()
        try:
            if t.state_for(p.id, now)["you"]["red_black"] and p.id not in t.colours:
                t.command(p.id, {"type": "red_black", "hand": t.hand_id, "colour": rng.choice(["red", "black"])}, now)
            if t.asked and roll < 0.7:
                t.command(rng.choice(sorted(t.asked)), {"type": "run_twice", "yes": rng.random() < 0.9}, now)
            elif t.hand and t.hand.waiting and roll < 0.7:
                now += 2
            elif roll < 0.7 and t.hand:
                legal, who = t.hand.legal(), t._actor()
                r = legal["raise"]
                if r and rng.random() < 0.25:
                    move(t, r["kind"], now, amount=rng.choice([r["min"], r["max"], rng.randint(r["min"], r["max"])]))
                else:
                    move(t, "check" if legal["check"] else rng.choice(["fold", "call", "call"]), now)
            elif roll < 0.75:
                t.command(p.id, {"type": "rebuy", "amount": rng.randint(1, 2000)}, now)
            elif roll < 0.8:
                host(t, "rebuy_answer", now, person=p.id, ok=rng.random() < 0.8)
            elif roll < 0.83:
                host(t, "set_stack", now, person=p.id, stack=rng.randint(0, 3000))
            elif roll < 0.86 and len(people) > 2:
                t.command(p.id, {"type": "leave"}, now)
            elif roll < 0.88 and len(people) > 2:
                host(t, "kick", now, person=p.id)
            elif roll < 0.93:
                new = new + 1 if rng.random() < 0.5 else rng.randrange(3, new + 1)
                gone = [g["person"] for g in t.gone]
                add(t, new, now, **({"name": f"Q{now:.0f}"} if rng.random() < 0.5 else {}), **({"line": rng.choice(gone)} if gone and rng.random() < 0.3 else {}))
            elif roll < 0.94 and t.gone:
                into = rng.choice([*people, *t.gone])
                host(t, "merge", now, line=rng.choice(t.gone)["person"], into=into["person"] if isinstance(into, dict) else into.id)
            elif roll < 0.943 and t.merged:
                host(t, "unmerge", now, line=rng.choice(t.merged)["line"]["person"])
            elif roll < 0.946:
                host(t, "settings", now, rake=rng.choice([0, .5, 7.5]), rake_cap=rng.choice([0, 3, 90]))
            elif roll < 0.95:
                now += rng.choice([6, 40])
            elif roll < 0.96:
                t.void_hand(now)
                host(t, "start", now)
            else:
                state, hand = json.loads(json.dumps(t.dump()))
                t = Table.load(state, hand, t.clock, now)
                t.restored(now, 0)
        except mod.Refused:
            pass
        t.tick(now)
        lines = {x["person"] for x in t._ledger()}
        if rng.random() < .05 and len(t.payments) < payments.MOST_PAYMENTS:
            one, two = rng.sample(sorted(lines), 2)
            host(t, "paid", now, payer=one, to=two, amount=5, seen=sum((x["payer"], x["to"]) == (one, two) for x in t._payments_view()))
        assert {t._lines_now()(x[k]) for x in t.payments for k in ("payer", "to")} <= lines  # however lines are joined, parted and gone on with
        assert [e["seq"] for e in t.events] == list(range(t.events[0]["seq"], t.seq + 1)) if t.events else True
        events, t.events = events + t.events, []
        lines, wrong = replay(events)
        assert not wrong, wrong
        assert lines == t._ledger()
        assert sum(x["net"] for x in lines) == 0
    check_fields(events)
    enough(sum(e["event"] == "end" for e in events) > 3, "hands")


def test_a_table_from_before_the_log_starts_with_a_snapshot():
    t = make(3)
    t.command(person(t, 1).id, {"type": "leave"}, NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("hand_number", "log_id", "seq", "events", "online"):
        del state[k]
    old = Table.load(state, hand, t.clock, NOW)
    old.restored(NOW, 0)
    lines, wrong = replay(old.events)
    assert not wrong and lines == old.view_for(old.host, NOW)["ledger"] and [e["event"] for e in old.events] == ["snapshot", "restored"]


def test_the_log_says_what_the_games_somebody_made_are_called():
    """`games` has only their keys. The names stand in every event that has the settings."""
    key, t = "s5-9-draw-five", make(3)
    host(t, "settings", games=["nlhe", key], names={key: "Four Corners"})
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    new = Table.load(state, hand, t.clock, NOW)
    new.restored(NOW, 0)
    seen = [e for e in t.events + new.events if key in (e.get("games") or [])]
    assert "settings" in {e["event"] for e in seen} and all(e["names"] == {key: "Four Corners"} for e in seen)
    check_fields(t.events + new.events)


def test_who_acted_for_whom():
    t = make(3, Clock(turn=30, bank=0))
    host(t, "start")
    p = t._actor()
    t.tick(NOW + 31)
    leaver = t._actor()
    t.command(leaver.id, {"type": "leave"}, NOW + 32)
    acts = [(e["person"], e["action"], e["by"]) for e in t.events if e["event"] == "act"]
    assert [a[2] for a in acts[:2]] == ["table"] * 2 and acts[2:] == [(p.id, "fold", "clock"), (leaver.id, "fold", "left")]
    end = next(e for e in t.events if e["event"] == "end")
    assert end["pots"] == [10] and sorted(x["refund"] for x in end["players"]) == [0, 0, 5]


def test_restart_and_a_broken_log_lose_and_double_nothing(tmp_path, monkeypatch, caplog):
    real, broken = GameLog.write, [False]

    def write(self, *a):
        if broken[0]:
            raise sqlite3.OperationalError("disk full near Ah " + str(a[0]))
        real(self, *a)

    monkeypatch.setattr(store_mod.GameLog, "write", write)
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        log_id = s.room(ps[0].code).table.log_id
        broken[0] = True
        ps[0].do("start")
        act(actor(ps), "call")  # the game does not mind
        assert act(actor(ps), "call").get("ok")
        assert s.room(ps[0].code).table.events
    assert "game log failed: OperationalError" in caplog.text and "Ah" not in caplog.text and log_id not in caplog.text
    broken[0] = False
    with site(tmp_path / "p.db") as s:  # what was waiting is written now
        wait_for(lambda: not s.room(ps[0].code).table.events)
        for p in ps:
            p.site = s
            p.open()
        act(actor(ps), "check")
        room = s.room(ps[0].code)
        # A crash after writing the log but before the main database heard of it: the events come again.
        wait_for(lambda: not room.table.events)
        s.server.gamelog.write(log_id, [{"seq": 3, "at": 0, "event": "again"}])
        code = ps[0].code
    with site(tmp_path / "p.db") as s:
        for p in reversed(ps):  # the host last: before that they would stay as somebody who watches
            p.site = s
            p.open()
            assert p.post("leave") and wait_for(lambda p=p: p.closed) == 4001
        wait_for(lambda: Player(s).status(code).status_code == 404)
    events = read(tmp_path / "gamelog.db", log_id)[log_id]  # kept although the table is gone
    assert not replay(events)[1] and [e["seq"] for e in events] == list(range(1, len(events) + 1))
    kinds = [e["event"] for e in events]
    assert kinds.count("restored") == 2 and "again" not in kinds and kinds[-1] == "close" and kinds.count("leave") == 3
    assert sqlite3.connect(tmp_path / "p.db").execute("SELECT count(*) FROM tables").fetchone() == (0,)


def test_a_table_that_closed_while_the_log_was_broken_is_logged_at_the_next_start(tmp_path, monkeypatch):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        a.do("start")
        actor([a, b])
        room = s.room(a.code)
        wait_for(lambda: not room.table.events)
        with monkeypatch.context() as m:
            m.setattr(GameLog, "write", lambda *_: 1 / 0)
            for p in (b, a):  # the host last, who would stay as somebody who watches
                p.post("leave")
                wait_for(lambda p=p: p.closed)
            wait_for(lambda: not s.server.rooms)
            s.server.disk.submit(int).result()
    db = sqlite3.connect(tmp_path / "p.db")
    assert db.execute("SELECT hand FROM tables").fetchall() == [(None,)], "no deck is kept waiting"
    db.close()
    with site(tmp_path / "p.db") as s:
        assert not s.server.rooms
    events = read(tmp_path / "gamelog.db")[room.table.log_id]
    assert events[-1]["event"] == "close" and not replay(events)[1]
    assert sqlite3.connect(tmp_path / "p.db").execute("SELECT count(*) FROM tables").fetchone() == (0,)


def test_an_older_database_does_not_overwrite_the_log(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        room = s.room(a.code)
        wait_for(lambda: not room.table.events)
        s.server.gamelog.write(room.table.log_id, [{"seq": 40, "at": 0, "event": "later"}])
    with site(tmp_path / "p.db") as s:
        assert s.room(a.code).table.seq == 41
