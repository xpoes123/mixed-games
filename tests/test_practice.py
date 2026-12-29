"""Practice tables: one person and up to five bots, over real sockets."""
import ast
import asyncio
import json
import random
import re
import sqlite3
import time
from collections import Counter
from pathlib import Path

import pytest

from poker import bots
from poker import server as srv
from poker.teams import hand_class
from poker.games import READY, game as game_of
from poker.table import Clock, NewTable, Table, digest, parse
from test_privacy_hands import Referee
from test_server_helpers import FREE, Player, site, wait_for

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
QUICK = Clock(between_hands=.05, ask=5, runout=.02, throw=.05, choose=5, flip=2, roll=.05, look=.05, told=.05, take=1, bid=1, again=.2, see=.2, saw=.2, peel=.2, call=.05, bomb=.05, bomb_dice=.05)  # what is missing here takes its real time, five seconds to look at every auction
HUMAN = random.Random(1)


def practice(s, name=None, cookie=None, **more):
    p = Player(s, name or "Guest", cookie)
    r = p.http("POST", "/api/practice", {**({"name": name} if name else {}), **more})
    if r.status_code == 200:
        p.code = r.json()["code"]
        assert set(r.json()) == {"code"}
        p.open()
    else:
        p.error = r.status_code, r.json()["error"]
    return p


def answer(p, rng=HUMAN):
    """The person's own next move, if there is one. Plays like a bot, but through the socket."""
    state = p.state
    if bots.asked(state):
        p.send(**bots.reply(state, rng))


def play(p, until, seconds=60):
    end = time.time() + seconds
    while not until():
        assert time.time() < end, "too slow"
        answer(p)
        time.sleep(.002)


def spy(monkeypatch):
    """Every command that a bot sends, and what the table said."""
    sent, real = [], Table.command
    def command(self, pid, raw, now):
        if pid not in self.bots:
            return real(self, pid, raw, now)
        try:
            out = real(self, pid, raw, now)
        except Exception as e:
            sent.append((raw, getattr(e, "code", type(e).__name__)))
            raise
        sent.append((raw, None))
        return out
    monkeypatch.setattr(Table, "command", command)
    return sent


def test_the_table_and_who_gets_in(tmp_path):
    with site(tmp_path / "p.db", bot_pace=.1) as s:
        p = practice(s)
        t, people = p.state["table"], p.state["people"]
        assert t["practice"] is True and t["status"] == "playing" and t["host"] == p.id and p.state["you"]["seat"] == 0 and not p.state["you"]["has_pin"]
        assert (sorted(t["games"]), t["choice"], t["bomb"], t["run_twice"], t["roll"]) == (sorted(READY), "hand", 5, "ask", "ask")
        assert t["stakes"]["small_blind"] == 5 and t["stakes"]["big_blind"] == 10
        assert [(x["name"] == "Guest", x.get("bot"), x["stack"], x["connected"]) for x in people] == [(True, None, 1000, True)] + [(False, True, 1000, True)] * 3
        assert len({x["name"] for x in people}) == 4 and p.state["choosing"]["yours"]  # the first choice is the person's
        stranger = Player(s, "Zed")
        assert stranger.ask(p.code).json() == {"error": "closed"}
        p.do("lock", locked=False)
        assert stranger.ask(p.code).status_code == 403 and stranger.status(p.code).json()["status"] == "none" and not p.state["requests"]
        bot = people[1]["id"]
        assert p.send("transfer", person=bot)["error"] == p.send("cohost", person=bot)["error"] == "invalid"
        assert practice(s, "Ada").state["people"][0]["name"] == "Ada"  # and no bot of that name
        assert practice(s, "a\nb").error == (400, "invalid")
        real = Player(s, "Maya").create().open()
        assert "practice" not in real.state["table"] and all("bot" not in x for x in real.state["people"])
        p.ws.send(json.dumps({"id": 0, "type": "leave"}))
        wait_for(lambda: p.closed)
        assert p.status().status_code == 404 and s.server._practice() != []


def test_bots_play_everything_from_their_own_view_only(tmp_path, monkeypatch):
    """The hard rule, first half: all that ever goes into a bot's head is checked like a message to its seat."""
    ref, sent, seen, heads, real, pick = Referee(), spy(monkeypatch), set(), [], bots.asked, random.Random(2)
    ref.watch(monkeypatch)
    def asked(state):
        if any(x["id"] == state["you"]["id"] and x.get("bot") for x in state["people"]) and (one := hash(text := json.dumps(state))) not in seen:
            seen.add(one)  # 500 of all of them, each as likely as any other. All together would take 3 GB
            if len(heads) < 500:
                heads.append(text)
            elif (place := pick.randrange(len(seen))) < 500:
                heads[place] = text
        return real(state)
    monkeypatch.setattr(srv.bots, "asked", asked)
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.004) as s:
        p = practice(s)
        p.do("settings", bomb=20)  # big pots, so that there are questions to answer
        t = s.room(p.code).table
        games, flips = Counter(), 0
        def done():
            nonlocal flips
            del p.states[:-1], p.got[:-1]
            for h in p.state["history"]:
                games[h["game"]] += 1
            if t.hand_number > 12 * (flips + 1) and not p.state["flip"]:
                flips += "ok" in p.send("flip_start", amount=20)
            return t.hand_number >= 60 and len(games) == len(READY) and {"run_twice", "rebuy", "roll_offer"} <= {raw["type"] for raw, _ in sent} and any(raw.get("action") == "draw_keep" for raw, _ in sent)
        play(p, done, 300)
        assert p.state["table"]["status"] == "playing" and sum(x["net"] for x in p.state["ledger"]) == 0
    did = Counter(raw["type"] + (":" + raw["action"] if "action" in raw else "") for raw, _ in sent)
    assert {"act:fold", "act:check", "act:call", "act:draw", "act:draw_keep", "run_twice", "flip_join", "choose_game", "rebuy", "house_open", "house_bet"} <= set(did), did
    assert "roll_offer" in did and "roll_answer" not in did, did
    assert any(raw.get("bomb") for raw, _ in sent) and not {why for _, why in sent} - {None, "table_full"}
    assert len(seen) > 500 == len(heads)
    for m in map(json.loads, heads):  # each is compared with every card of every hand
        ref.hunted.update({m["hand"]["hand"]: (m["rabbit"] or {}).get("by")} if m["hand"] else {})
        ref.check_frame(json.dumps(m), m["you"]["seat"])


def table(seed=0, **over):
    m = parse(NewTable, {**srv.PRACTICE, "name": "Guest", **over})
    t = Table.create(m, None, digest("x"), Clock(), 1000.0, ["Ada", "Bruno", "Cleo"])
    t.set_online(t.host, True, 1000.0)
    return t


def test_a_slow_first_connection_loses_nothing(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(turn=.1, bank=0, choose=.6, alone=60), away_after=.01, bot_pace=.01) as s:
        p = Player(s, "Guest")
        p.code = p.http("POST", "/api/practice", {}).json()["code"]
        time.sleep(1)  # longer than the time to choose
        t = s.room(p.code).table
        assert t.status == "waiting" and not t.hand and not t.log
        p.open()
        q = p.state["choosing"]
        assert q["yours"] and p.state["table"]["status"] == "playing" and 400 < q["deadline"] - p.state["now"] <= 600
        p.do("choose_game", game="plo6", bomb=True)
        p.wait(lambda st: st["hand"])
        assert p.state["hand"]["game"] == "plo6" and p.state["hand"]["bomb"] == 50


def test_other_cards_change_nothing():
    """The second half: the same seat with other cards in every place it cannot see thinks, and takes time, exactly the same."""
    assert {n.name for x in ast.walk(ast.parse(Path(bots.__file__).read_text())) if isinstance(x, ast.Import) for n in x.names} \
        | {x.module for x in ast.walk(ast.parse(Path(bots.__file__).read_text())) if isinstance(x, ast.ImportFrom)} == {"random", "dataclasses", "itertools", "math", "poker", "poker.games", "poker.ofcplay", "poker.recipes", "poker.sidebets"}  # none of these has a hand or a table in it
    assert "from poker import odds\n" in Path(bots.__file__).read_text() and not re.search(r"import .*(engine|table|store|server|secrets)|from poker\.(engine|table|store|server)", Path(bots.odds.__file__).read_text())
    from poker import ofcplay
    assert not {"Deal", "OfcTable", "Table", "Hand", "new_deck"} & set(vars(ofcplay))  # it takes the rules from poker/ofc.py, and no more
    checked = 0
    for seed in range(60):
        rng = random.Random(seed)
        t = table(choice="off", games=[READY[seed % len(READY)]])
        t.tick(1001.0)
        for _ in range(rng.randint(0, 14)):
            if not t.hand or not t._actor():
                break
            state = t.view_for(t._actor().id, 1001.0)
            if not bots.asked(state):  # they said yes to running it twice and wait for the others
                break
            t.command(t._actor().id, bots.reply(state, rng), 1001.0)
        for pid in t.bots:
            if not t.hand:
                break
            state = json.loads(json.dumps(t.view_for(pid, 1001.0)))
            seen = set(re.findall(r'"([2-9TJQKA][cdhs])"', json.dumps(state)))
            dump = json.loads(json.dumps(t.hand.dump()))
            deck = dump["decks"][-1]
            hidden = [i for i, c in enumerate(deck["cards"]) if c not in seen]
            if len(dump["decks"]) > 1 or not bots.asked(state):
                continue
            cards = [deck["cards"][i] for i in hidden]
            for i, c in zip(hidden, rng.sample(cards, len(cards))):
                deck["cards"][i] = c
            other, t.hand = t.hand, hand_class(t.hand.game).load(dump)
            again = json.loads(json.dumps(t.view_for(pid, 1001.0)))
            t.hand = other
            for think in (bots.reply, bots.delay):
                assert think(state, random.Random(seed)) == think(again, random.Random(seed))
            checked += 1
    assert checked > 20


def test_pace():
    t = table(choice="off", games=["nlhe"])
    rng, waits = random.Random(0), []
    while t._actor().id not in t.bots:
        t.command(t._actor().id, {"type": "act", "turn_id": t.turn_id, "action": "call"}, 1000.0)
    state = t.view_for(t._actor().id, 1000.0)
    waits = [bots.delay(state, rng) for _ in range(500)]
    assert .8 <= min(waits) and max(waits) <= 8.6 and 1.5 < sorted(waits)[250] < 4 and len(set(waits)) > 400
    big = json.loads(json.dumps(state))
    big["legal"]["call"] = 900
    assert min(bots.delay(big, rng) for _ in range(500)) > 1.5
    gone = json.loads(json.dumps(state))
    next(p for p in gone["hand"]["players"] if p["person"] == t.host)["folded"] = True
    assert max(bots.delay(gone, rng) for _ in range(500)) <= 2.9


@pytest.mark.parametrize("where", ["decide", "reply"])
def test_a_bot_that_breaks_checks_or_folds(tmp_path, monkeypatch, caplog, where):
    def broken(state, rng):
        raise ValueError("Ah Kd " + json.dumps(state["you"]))
    monkeypatch.setattr(bots, where, broken)
    sent = spy(monkeypatch)
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.01) as s:
        p = practice(s)
        p.do("settings", choice="off", games=["nlhe", "drawmaha"], rotate_every=1)
        def go():
            if q := p.state.get("legal"):
                p.send("act", turn_id=p.state["turn_id"], **({"action": "draw", "cards": []} if q["draw"] else {"action": "check" if q["check"] else "call"}))
            return s.room(p.code).table.hand_number >= 6
        wait_for(go, 30)
        assert not any(x["sitting_out"] for x in p.state["people"])  # nobody waited for the clock
    assert {r["action"] for r, _ in sent if r["type"] == "act"} <= {"check", "fold", "draw"} and sent
    assert "bot failed: ValueError" in caplog.text and p.code not in caplog.text
    assert not re.search(r"\b[2-9TJQKA][cdhs]\b", caplog.text) and p.id not in caplog.text


def test_limits(tmp_path):
    with site(tmp_path / "p.db", max_practice=3, max_tables=1, clock=Clock(turn=.1, bank=0, alone=.2, runout=.01, ask=.1), away_after=.02, bot_pace=.01) as s:
        a, b, c = (practice(s, n) for n in ("Ann", "Ben", "Cat"))
        assert practice(s, "Dan").error == (503, "busy")
        real = Player(s, "Maya").create()  # practice does not take the place of a real table
        assert s.http.get("/healthz").json() | {"boot": 0, "sockets": 0} == {
            "ok": True, "boot": 0, "tables": 1, "practice": 3, "hands": 0, "sockets": 0, "skipped": 0, "voided": 0, "held": 0, "busy": 0, "done": 0}
        again = practice(s, "Ann", a.cookie)  # the same browser: its old table is closed
        wait_for(lambda: a.closed == 4001)
        assert a.status().status_code == 404 and again.state["table"]["practice"] and len(s.server._practice()) == 3
        for p in (again, b, c):
            p.close()
        wait_for(lambda: all(r.table.asleep and not r.table.hand for r in s.server._practice()))
        more = [practice(s, n) for n in ("Eve", "Fay", "Gus")]  # those who are away make room, the longest away first
        assert not any(hasattr(p, "error") for p in more) and 3 < len(s.server._practice()) <= 6
        assert practice(s, "Hal").error == (503, "busy") and real.status().status_code == 200
    with site(tmp_path / "q.db", limits={**FREE, "practice": (2, .0001)}) as s:
        assert [getattr(practice(s), "error", None) for _ in range(3)] == [None, None, (429, "slow_down")]


def test_bots_wait_for_the_person_and_then_give_up(tmp_path):
    clock = Clock(turn=.2, bank=0, between_hands=.05, choose=.1, alone=.5, runout=.02, ask=.1)
    with site(tmp_path / "p.db", clock=clock, bot_pace=.01, away_after=.02, practice_seconds=1.5) as s:
        p = practice(s)
        p.do("settings", act_seconds=5, bank_seconds=0)
        t = s.room(p.code).table
        play(p, lambda: t.hand_number >= 3)
        p.close()
        wait_for(lambda: t.asleep and not t.hand, 40)  # their turns run out, on every street
        number = t.hand_number
        time.sleep(.4)
        assert t.hand_number == number and t.status == "paused"
        p.open()
        assert p.state["table"]["status"] == "playing"
        play(p, lambda: t.hand_number >= number + 3)
        p.do("pause")
        p.close()
        wait_for(lambda: p.id not in t.online)
        p.open()
        assert p.state["table"]["status"] == "paused"  # what the person paused stays paused
        p.close()
        time.sleep(1.7)
        asyncio.run_coroutine_threadsafe(s.server.sweep(), s.uvicorn.servers[0].get_loop()).result(5)  # the janitor comes once a minute
        assert p.status().status_code == 404 and not s.server.rooms


def test_a_restart_and_what_is_not_kept(tmp_path):
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.01) as s:
        p = practice(s)
        real = Player(s, "Maya").create()
        play(p, lambda: s.room(p.code).table.hand_number >= 3 and s.room(p.code).table.hand)
        ids = [x["id"] for x in p.state["people"]]
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.01) as s:
        t = s.room(p.code).table
        number = t.hand_number
        p.site = s
        p.open()
        assert [x["id"] for x in p.state["people"]] == ids and all(x["connected"] for x in p.state["people"])
        play(p, lambda: t.hand_number >= number + 4)
        s.server.store.backup(str(tmp_path / "backup.db"))
        assert real.code
    kept = sqlite3.connect(tmp_path / "backup.db").execute("SELECT key FROM tables").fetchall()
    assert kept == [(digest(real.code),)]
    log = sqlite3.connect(tmp_path / "gamelog.db").execute("SELECT event FROM events").fetchall()
    assert log and not any(x in e for e, in log for x in ids)


def test_tables_left_before_a_restart_make_room_after_it(tmp_path):
    clock = Clock(turn=60, alone=1.5, choose=.05)  # their last hand waits for them a long time
    with site(tmp_path / "p.db", max_practice=2, clock=clock, away_after=.02, bot_pace=.01) as s:
        gone = [practice(s, n) for n in ("Ann", "Ben")]
        for p in gone:
            p.close()
        wait_for(lambda: all(r.table.asleep and r.table.hand for r in s.server._practice()), 10)
    with site(tmp_path / "p.db", max_practice=2, clock=clock, away_after=.02, bot_pace=.01) as s:
        assert len(s.server._practice()) == 2 and not hasattr(practice(s, "Cat"), "error")


@pytest.mark.parametrize("game", ["nlhe", "plo6"])
def test_bots_play_like_friends(game):
    """Most hands are bet at, and not every other one ends all in, with somebody who never folds."""
    t, now, rng, all_in, bets = table(choice="off", games=[game], bomb=0, run_twice="off", roll="off"), 1000.0, random.Random(3), 0, 0
    while t.hand or t.hand_number < 150:
        if not t.hand:
            for p in t.people.values():
                p.stack = 1000
            t._schedule(now)
            now = t.next_at
            t.tick(now)
        p = t.people[t.see["to"]] if t.see else t._actor()  # money for a card: who is asked answers, and a no is an offer that runs out
        state = t.view_for(p.id, now)
        if not bots.asked(state):
            now = t.see["until"]
            t.tick(now)
            continue
        m = bots.reply(state, rng)
        if p.id == t.host and not t.see:
            m = {"type": "act", "turn_id": state["turn_id"], "action": "check" if state["legal"]["check"] else "call"}
        t.command(p.id, m, now)
        if not t.hand:
            won = Counter()
            for w in t.history[-1]["wins"]:
                won[w["seat"]] += w["amount"]
            all_in += any(p.stack == won[p.seat] for p in t.people.values())
            bets += any(e["type"] in ("bet", "raise") for e in t.history[-1]["log"])
    assert all_in <= {"nlhe": 45, "plo6": 75}[game] and bets > 75, (all_in, bets)


def test_no_bot_is_woken_after_the_stop(tmp_path):
    with site(tmp_path / "p.db", bot_pace=50) as s:
        p = practice(s)
        p.do("choose_game", game="nlhe", bomb=False)
        room = s.room(p.code)
        wait_for(lambda: room.bots or p.state.get("legal"))
        for _ in range(2):  # until it is a bot's turn
            if (st := p.state).get("legal"):  # read once: it can change in between
                p.send("act", turn_id=st["turn_id"], action="call")
        wait_for(lambda: room.bots)
        s.server.stopping = True
        room.bots.clear()
        s.server._wake_bots(room, time.time())
        assert not room.bots
        s.server.stopping = False


# ---- how many bots, and open-face

def match_of(p):
    o = p.state["you"]["openface"]
    return next((m for m in (p.state["openface"] or {"matches": []})["matches"] if m["match"] == o["match"]), None)


def last_match(p):
    return p.state["openface"]["matches"][-1]


def test_how_many_bots(tmp_path):
    with site(tmp_path / "p.db", bot_pace=.1) as s:
        for body in ({"bots": 0}, {"bots": 6}, {"bots": -1}, {"bots": "2"}, {"bots": 2.0}, {"bots": True}, {"bots": [2]}, {"game": "openface", "bots": 3}, {"game": "openface", "bots": 0},
                     {"game": "nlhe"}, {"game": None}, {"seats": 3}, {"only": {"point": 1}}, {"stack": 5}):
            assert practice(s, "Maya", **body).error == (400, "invalid"), body
        assert not s.server._practice()
        for n in range(1, 6):
            p = practice(s, "Ada", bots=n)
            people = p.state["people"]
            assert [x.get("bot") for x in people] == [None] + [True] * n and len({x["name"] for x in people}) == n + 1
            assert p.state["table"]["status"] == "playing" and "only" not in p.state["table"] and p.state["choosing"]["yours"]
            q = p.state["choosing"]
            assert all(game_of(g).takes(n + 1) for g in q["games"]) and len(q["games"]) >= 10
            assert q["ofc"]["fits"]  # with more than two bots the others sit that hand out
        assert [len(practice(s, **body).state["people"]) for body in ({}, {"name": "Maya"}, {"bots": None}, {"game": "openface"})] == [4, 4, 4, 2]


@pytest.mark.parametrize("n", [1, 5])
def test_heads_up_and_a_full_table_play(tmp_path, n):
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.004) as s:
        p = practice(s, bots=n)
        t, seen = s.room(p.code).table, {}
        def done():
            if (h := p.state["hand"]) and h.get("kind") != "flip":
                seen.setdefault(h["hand"], h)
            return t.hand_number >= 25
        play(p, done, 120)
        assert sum(x["net"] for x in p.state["ledger"]) == 0 and all(game_of(h["game"]).takes(len(h["players"])) for h in seen.values())
        assert any(len(h["players"]) == n + 1 for h in seen.values())
        for h in seen.values() if n == 1 else ():
            blinds = [e for e in h["log"] if e["type"] == "blind"]
            if len(h["players"]) == 2 and blinds:
                assert min(blinds, key=lambda e: e["amount"])["seat"] == h["button"], "the button has the small blind"
        assert n == 5 or len({h["button"] for h in seen.values()}) == 2


@pytest.mark.parametrize("n", [1, 2])
def test_open_face_against_bots(tmp_path, monkeypatch, n):
    """Straight into a match, whole hands, jokers, Fantasyland, the stop loss, and again. The bots see what their seat is sent."""
    ref, sent, heads, real = Referee(), spy(monkeypatch), [], bots.asked
    ref.watch(monkeypatch)
    def asked(state):
        out = real(state)
        if out and any(x["id"] == state["you"]["id"] and x.get("bot") for x in state["people"]):
            heads.append(json.dumps(state))
        return out
    monkeypatch.setattr(srv.bots, "asked", asked)
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.004) as s:
        p = practice(s, "Maya", game="openface", bots=n)
        room, stranger = s.room(p.code), Player(s, "Zed")
        assert p.state["table"]["only"] == {"point": 1, "stop": 100, "jokers": False} and p.state["table"]["practice"]
        m = match_of(p)
        assert m["number"] == 1 and m["running"] and len(m["people"]) == n + 1
        assert stranger.ask(p.code).json() == {"error": "closed"} and stranger.status(p.code).json()["status"] == "none"
        assert all(p.send(kind)["error"] == "forbidden" for kind in ("start", "rebuy", "sit_in"))
        play(p, lambda: last_match(p)["number"] >= 3, 90)
        others = [x["person"] for x in m["people"] if x["person"] != p.id]
        p.do("openface_leave", match=m["match"], on=True)
        play(p, lambda: last_match(p)["over"], 60)
        assert last_match(p)["over"] == {"why": "left", "by": p.id}  # with two bots as well: they do not play on
        p.do("openface_ask", to=others, terms={"point": 2, "stop": 10, "jokers": True})
        wait_for(lambda: match_of(p) and match_of(p)["match"] != m["match"])
        room.table.openface_game["matches"][-1]["fantasy"] = {others[0]: 15, p.id: 14}  # in the next hand
        assert match_of(p)["jokers"] and match_of(p)["stop"] == 10
        play(p, lambda: last_match(p)["over"], 120)
        over = last_match(p)
        assert over["over"]["why"] == "stop" and min(x["net"] for x in over["people"]) <= -20
        assert sum(x["net"] for x in p.state["ledger"]) == 0 == sum(x["net"] for x in over["people"]) and not p.state["hand"]
        assert not room.logging and not room.table.events
        ask = p.send("openface_ask", to=others[:1], terms={"point": 1, "stop": 100, "jokers": False})
        assert "ok" in ask
        if sent_now := p.state["you"]["openface"]["sent"]:  # taken back: a bot is not offended
            p.send("openface_cancel", ask=sent_now["ask"])
        assert not p.state["you"]["openface"]["wait"]
    assert {raw["type"] for raw, _ in sent} == {"openface_set", "openface_answer"} and not {why for _, why in sent} - {None}
    for m in map(json.loads, heads):
        ref.check_frame(json.dumps(m), m["you"]["seat"])


def test_open_face_waits_for_the_first_connection_and_survives_a_restart(tmp_path):
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.01) as s:
        p = Player(s, "Guest")
        p.code = p.http("POST", "/api/practice", {"game": "openface", "bots": 2}).json()["code"]
        assert not s.room(p.code).table.openface_game
        p.open()
        play(p, lambda: match_of(p)["number"] >= 2)
        p.close()
        wait_for(lambda: p.id not in s.room(p.code).table.online)
        n = len(p.states)
        p.open()  # back after a while: let in at once, to the same match
        assert len(p.states) > n and match_of(p) and p.send("openface_cancel", ask="x")["error"] == "stale"
        was = match_of(p)
        p.close()
    with site(tmp_path / "p.db", clock=QUICK, bot_pace=.01) as s:
        p.site = s
        p.open()
        assert match_of(p)["match"] == was["match"]
        play(p, lambda: last_match(p)["number"] >= was["number"] + 1)


def test_open_face_is_over_when_the_person_is_away(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(**{**vars(QUICK), "match": .1}), away_after=.02, bot_pace=.01, practice_seconds=1) as s:
        p = practice(s, game="openface", bots=2)
        t = s.room(p.code).table
        p.close()
        wait_for(lambda: t.openface_game["matches"][-1]["over"], 60)
        assert t.openface_game["matches"][-1]["over"]["why"] == "away" and not t.openface_now
        time.sleep(1.1)
        asyncio.run_coroutine_threadsafe(s.server.sweep(), s.uvicorn.servers[0].get_loop()).result(5)
        assert p.status().status_code == 404 and not s.server.rooms
