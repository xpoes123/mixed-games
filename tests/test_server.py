"""HTTP, cookies, headers, limits and races, against a running server."""
import json
import re
import sqlite3
import threading
import time

import pytest
from websockets.exceptions import ConnectionClosed, InvalidStatus

from poker import server as srv
from poker.table import Clock
from test_server_helpers import FREE, ORIGIN, Player, act, actor, join, site, table, wait_for


@pytest.fixture
def s(tmp_path):
    with site(tmp_path / "p.db") as running:
        yield running


# --- headers, cookies, origin ---

def test_headers_on_every_answer(s):
    host = Player(s).create()
    c = f"/api/t/{host.code}"
    cases = [
        ("GET", "/", None, ORIGIN, 200), ("GET", "/about", None, ORIGIN, 200), ("GET", f"/t/{host.code}", None, ORIGIN, 200), ("GET", "/static/app.js", None, ORIGIN, 200),
        ("GET", "/static/app.css", None, ORIGIN, 200), ("GET", "/static/nope", None, ORIGIN, 404), ("GET", "/static/%2e%2e/server.py", None, ORIGIN, 404),
        ("GET", "/static/", None, ORIGIN, 404), ("GET", "/nope", None, ORIGIN, 404), ("GET", "/api", None, ORIGIN, 404), ("GET", "/docs", None, ORIGIN, 404),
        ("GET", "/redoc", None, ORIGIN, 404), ("GET", "/openapi.json", None, ORIGIN, 404), ("GET", c, None, ORIGIN, 200), ("GET", c + "/ws", None, ORIGIN, 404),
        ("GET", c + "/", None, ORIGIN, 404), ("DELETE", c, None, ORIGIN, 405), ("PUT", "/api/tables", {}, ORIGIN, 405), ("POST", "/", {}, ORIGIN, 405),
        ("POST", "/api/tables", {"title": 1}, ORIGIN, 400), ("POST", "/api/tables", {}, "https://evil.example", 403),
        ("POST", c + "/request", {"name": "x" * 5000}, ORIGIN, 413), ("POST", c + "/request", {"name": "Z", "stack": 1}, ORIGIN, 409),
        ("POST", c + "/pin", {"name": "Z"}, ORIGIN, 400), ("POST", c + "/move", {"secret": "x"}, ORIGIN, 409)]
    answers = [host.http(m, path, body, origin) for m, path, body, origin, _ in cases]
    for r, case in zip(answers, cases, strict=True):
        assert r.status_code == case[4], case
        h = r.headers
        assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
        assert "unsafe" not in h["content-security-policy"]
        assert h["strict-transport-security"].startswith("max-age=") and h["x-content-type-options"] == "nosniff"
        assert h["referrer-policy"] == "no-referrer" and "noindex" in h["x-robots-tag"]
        assert h["cache-control"] == ("no-store" if case[1].startswith("/api") else "no-cache")
        assert "server" not in h and "x-powered-by" not in h
        if r.status_code >= 400:
            assert set(r.json()) == {"error"} and r.json()["error"] in srv.STATUS


def test_page_has_nothing_inline():
    html = (srv.STATIC / "index.html").read_text()
    assert "<style" not in html and "style=" not in html and " on" + "click" not in html
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S)
    assert len(scripts) == html.count("<script") > 0
    assert all(re.search(r' src="/static/[^"]+"', tag) and not body for tag, body in scripts)
    assert "innerHTML" not in (srv.STATIC / "app.js").read_text()


def test_cookie(s):
    p = Player(s)
    r = p.http("POST", "/api/tables", {"title": "T", "name": "A", "stack": 5, "pin": "123456", "stakes": {}, "games": ["plo"]})
    name, *flags = r.headers["set-cookie"].split("; ")
    assert name.startswith("__Host-id=") and len(name) == len("__Host-id=") + 43
    assert {"HttpOnly", "Secure", "SameSite=lax", "Path=/"} <= set(flags) and not any(f.startswith("Domain") for f in flags)
    assert p.cookie not in r.text and len(r.json()["code"]) == 16
    assert "set-cookie" not in p.http("GET", f"/api/t/{r.json()['code']}").headers


def test_a_cookie_we_did_not_issue_is_not_adopted(s):
    host = Player(s).create()
    p = Player(s, "Zed", cookie="A" * 43)
    r = p.ask(host.code)
    assert r.status_code == 200 and p.cookie != "A" * 43


def test_insecure_cookies_need_localhost(tmp_path, monkeypatch):
    assert srv.Config().insecure_cookies is False and srv.Config.from_env().origin == ORIGIN
    with pytest.raises(ValueError):
        srv.Config(insecure_cookies=True)
    with pytest.raises(ValueError):
        srv.Config(insecure_cookies=True, origin="http://localhost.evil.example")
    monkeypatch.setenv("POKER_INSECURE_COOKIES", "1")
    monkeypatch.setenv("POKER_ORIGIN", "http://127.0.0.1:7795")
    config = srv.Config.from_env()
    with site(tmp_path / "p.db", insecure_cookies=config.insecure_cookies, origin=config.origin) as s:
        r = Player(s).http("POST", "/api/tables", {"title": "T", "name": "A", "stack": 5, "pin": "123456", "stakes": {}, "games": ["plo"]},
                           origin=config.origin)
        assert r.headers["set-cookie"].startswith("id=") and "Secure" not in r.headers["set-cookie"]


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", "http://poker.djiang.xyz", "https://poker.djiang.xyz.evil.example"])
def test_wrong_origin(s, origin):
    host = Player(s).create()
    r = host.http("POST", f"/api/t/{host.code}/request", {"name": "Z", "stack": 1}, origin)
    assert (r.status_code, r.json()) == (403, {"error": "origin"})
    from websockets.sync.client import connect
    with pytest.raises(InvalidStatus) as e:
        connect(f"ws://127.0.0.1:{s.port}/api/t/{host.code}/ws", origin=origin, legacy=True,
                additional_headers={"Cookie": f"__Host-id={host.cookie}"})
    assert e.value.response.status_code == 403


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example"])
def test_another_site_cannot_take_a_seat_or_open_a_practice_table(s, origin):
    """Everything else about these is right, so only the origin stops them. The same request from our own page then works."""
    for what in ("pin", "move", "practice"):
        host, p = Player(s).create().open(), Player(s)
        body = {"pin": {"name": "Maya", "pin": "135790"}, "move": {"secret": what == "move" and host.do("move")["secret"]}, "practice": {}}[what]
        path = "/api/practice" if what == "practice" else f"/api/t/{host.code}/{what}"
        t = s.room(host.code).table
        wait_for(lambda: not t.events)  # written to the game log, which takes them out of the table
        tables, before = len(s.server.rooms), json.dumps(t.dump())
        r = p.http("POST", path, body, origin)
        assert (r.status_code, r.json()) == (403, {"error": "origin"}) and p.cookie is None, what
        assert len(s.server.rooms) == tables and json.dumps(t.dump()) == before and not host.closed, what
        assert p.http("POST", path, body).status_code == 200 and p.cookie, what


# --- limits ---

@pytest.mark.parametrize("kind, method, path, body", [
    ("status", "GET", "/api/t/x", None), ("create", "POST", "/api/tables", {}), ("request", "POST", "/api/t/x/request", {}),
    ("takeover", "POST", "/api/t/x/pin", {}), ("takeover", "POST", "/api/t/x/move", {})])
def test_rate_limit_per_ip(tmp_path, kind, method, path, body):
    with site(tmp_path / "p.db", limits={**FREE, kind: (3, 0)}) as s:
        p = Player(s)

        def go(ip):
            return s.http.request(method, path, headers={**p.headers(), "X-Forwarded-For": ip}, content=json.dumps(body)).status_code

        assert 429 not in [go("8.8.8.8") for _ in range(3)] and go("8.8.8.8") == 429
        assert go("1.2.3.4, 8.8.8.8") == 429, "only the last hop counts, the rest is the client's own claim"
        assert go("9.9.9.9") != 429
        assert [go(f"2001:db8:1:2::{i}") for i in range(4)][-1] == 429, "one IPv6 household is one client"


def test_ip_is_taken_from_the_proxy_only_on_loopback():
    from starlette.requests import Request
    server = srv.Server(srv.Config())

    def ip(peer, *forwarded):
        return server.ip(Request({"type": "http", "client": (peer, 1), "headers": [(b"x-forwarded-for", f.encode()) for f in forwarded]}))

    assert ip("127.0.0.1", "8.8.8.8") == ip("::1", "1.1.1.1", "9.9.9.9, 8.8.8.8") == "8.8.8.8"
    assert ip("7.7.7.7", "8.8.8.8") == "7.7.7.7"
    assert ip("127.0.0.1") == "127.0.0.1" and ip("127.0.0.1", "junk") == "unknown"
    assert ip("127.0.0.1", "::ffff:8.8.8.8") == "8.8.8.8"


def test_limiter_memory_is_bounded():
    lim = srv.Limiter({"a": (1, 0)}, size=100)
    assert all(lim.take("a", str(i)) for i in range(1000)) and len(lim.buckets) == 100


def test_message_and_chat_limits(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "chat": (2, 0), "message": (30, 0)}) as s:
        host = Player(s).create().open()
        assert [host.send("chat", text="x").get("error") for _ in range(3)] == [None, None, "slow_down"]
        for _ in range(100):
            try:
                host.post("sit_in")
            except ConnectionClosed:
                break
        assert wait_for(lambda: host.closed) == 1008


def test_big_and_binary_messages_close_the_socket(s):
    host = Player(s).create()
    host.open().ws.send("x" * 5000)
    assert wait_for(lambda: host.closed) == 1009
    host.open().ws.send(b"\x00")
    assert wait_for(lambda: host.closed) == 1003


def test_unreadable_messages(s):
    host = Player(s).create().open()
    for text in ("", "{", "[]", "5", "null", '{"type":"start"}', '{"id":null,"type":"start"}', '{"id":true,"type":"start"}', "[" * 4000,
                 json.dumps({"id": "x" * 41, "type": "start"}), '{"id":1.5}', '{"id":' + "9" * 41 + "}"):
        host.replies.clear()
        host.ws.send(text)
        assert wait_for(lambda: host.replies.get(None)) == {"re": None, "error": "invalid"}, text[:50]
    assert host.do("chat", text="fine")


def test_caps_on_tables_and_sockets(tmp_path):
    with site(tmp_path / "p.db", max_tables=2, max_sockets_ip=6, max_tabs=4) as s:
        host = Player(s).create()
        other = Player(s).create()
        r = Player(s).http("POST", "/api/tables", {"title": "T", "name": "A", "stack": 5, "pin": "123456", "stakes": {}, "games": ["plo"]})
        assert (r.status_code, r.json()) == (503, {"error": "busy"})
        tabs = []
        for _ in range(5):
            t = Player(s, cookie=host.cookie)
            t.code = host.code
            tabs.append(t.open())
        assert wait_for(lambda: tabs[0].closed) == 4002 and not any(t.closed for t in tabs[1:])
        wait_for(lambda: s.server.ips.total() == 4)
        other.open()
        Player(s, cookie=other.cookie).open(other.code)
        with pytest.raises(InvalidStatus) as e:
            Player(s, cookie=other.cookie).open(other.code)
        assert e.value.response.status_code == 429


def test_idle_tables_expire(tmp_path, monkeypatch):
    real = srv.asyncio.sleep

    async def quick(seconds):
        await real(0.02 if seconds == 60 else seconds)

    monkeypatch.setattr(srv.asyncio, "sleep", quick)
    with site(tmp_path / "p.db", idle_seconds=0.6) as s:
        host = Player(s).create().open()
        for _ in range(5):
            time.sleep(0.2)
            host.do("chat", text="awake")
        assert wait_for(lambda: host.closed) == 4001
        assert host.status().status_code == 404 and not s.server.rooms
    assert sqlite3.connect(tmp_path / "p.db").execute("SELECT count(*) FROM tables").fetchone() == (0,)


# --- races ---

def test_double_click(s):
    ps = table(s, 3)
    ps[0].do("start")
    p = actor(ps)
    hand = p.state["hand"]
    ids = [p.post("act", hand=hand["hand"], turn=hand["turn"], action="call") for _ in range(5)]
    replies = [wait_for(lambda i=i: p.replies.get(i)) for i in ids]
    assert [r.get("ok", r.get("error")) for r in replies] == [True] + ["stale"] * 4
    assert actor(ps).state["hand"]["turn"] == hand["turn"] + 1


def test_two_tabs_race_and_stay_in_step(s):
    ps = table(s, 2)
    ps[0].do("start")
    p = actor(ps)
    tab = Player(s, cookie=p.cookie)
    tab.code = p.code
    tab.open()
    assert tab.state["legal"] == p.state["legal"]
    state, results = p.state, []
    threads = [threading.Thread(target=lambda q=q: results.append(act(q, "call", state=state))) for q in (p, tab)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(r.get("error", "ok") for r in results) == ["ok", "stale"]
    wait_for(lambda: tab.state["hand"]["turn"] == p.state["hand"]["turn"] == state["hand"]["turn"] + 1)
    p.close()
    other = next(q for q in ps if q is not p)
    time.sleep(0.1)
    assert all(x["connected"] for x in other.state["people"]), "one tab is still open"


def test_disconnect_on_your_turn_times_out_and_folds(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(turn=0.5, bank=0, between_hands=30)) as s:
        ps = table(s, 3)
        ps[0].do("start")
        gone = actor(ps)
        seat = gone.state["you"]["seat"]
        gone.close()
        other = next(p for p in ps if p is not gone)
        st = other.wait(lambda st: any(e == {"type": "fold", "seat": seat, "amount": None} for e in st["hand"]["log"]))
        me = next(p for p in st["people"] if p["seat"] == seat)
        assert me["sitting_out"] and not me["connected"]


def test_action_and_timer_at_the_same_instant(tmp_path):
    """Send at the very end of the turn, many times over. Exactly one of the two may count."""
    with site(tmp_path / "p.db", clock=Clock(turn=0.12, bank=0, between_hands=0.02)) as s:
        a, b = table(s, 2)
        a.do("start")
        outcomes = set()
        for _ in range(25):
            def turn():  # on a slow machine a turn is over before anybody looks: they sit in again, or nothing is dealt
                for q in (a, b):
                    if next(x["sitting_out"] for x in q.state["people"] if x["id"] == q.id):
                        q.do("sit_in")
                return next((q for q in (a, b) if "legal" in q.state), None)
            p = wait_for(turn)
            st = p.state
            delay = st["timer"]["deadline"] / 1000 - time.time() + 0.002
            time.sleep(max(0, delay))
            r = act(p, "fold", state=st)
            outcomes.add(r.get("error", "ok"))
            for q in (a, b):
                q.do("sit_in")
            assert sum(x["stack"] for x in a.state["people"]) + (0 if a.state["hand"]["done"] else a.state["hand"]["pot"]) == 2000
        assert outcomes <= {"ok", "stale"}


def test_parallel_joins_and_approvals(s):
    host = Player(s, "Maya").create().open()
    people = [Player(s, f"N{i}") for i in range(8)]
    threads = [threading.Thread(target=p.ask, args=(host.code,)) for p in people]
    [t.start() for t in threads]
    [t.join() for t in threads]
    requests = host.wait(lambda st: len(st["requests"]) == 8)["requests"]
    ids = [host.post("approve", request=r["id"]) for r in requests for _ in range(2)]
    replies = [wait_for(lambda i=i: host.replies.get(i)) for i in ids]
    codes = [r.get("error", "ok") for r in replies]
    assert codes.count("ok") == 8 and codes.count("no_request") == 8  # five have a seat, three are in line
    seats = [p["seat"] for p in host.wait(lambda st: len(st["people"]) == 6)["people"]]
    assert seats == list(range(6)) and len(host.state["waitlist"]) == 3


def test_slow_reader_does_not_stop_the_table(s):
    import socket as sk
    host, leo = table(s, 2)
    raw = sk.create_connection(("127.0.0.1", s.port))
    raw.setsockopt(sk.SOL_SOCKET, sk.SO_RCVBUF, 2048)
    raw.sendall((f"GET /api/t/{leo.code}/ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                 f"Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\r\nOrigin: {ORIGIN}\r\nCookie: __Host-id={leo.cookie}\r\n\r\n").encode())
    wait_for(lambda: len(s.room(host.code).socks) == 3)
    start = time.time()
    for i in range(300):
        host.do("chat", text="x" * 200)
    assert time.time() - start < 8
    raw.close()


def test_versions_rise_and_restart_resumes(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        ps[0].do("start")
        p = actor(ps)
        act(p, "call")
        actor(ps)
        before = {q.name: q.state for q in ps}
    with site(tmp_path / "p.db") as s:
        for q in ps:
            q.site = s
            q.open()
        actor(ps)
        for q in ps:
            assert q.state["hand"]["players"] == before[q.name]["hand"]["players"]
            assert q.state["hand"]["seals"] == before[q.name]["hand"]["seals"]
            versions = [st["version"] for st in q.states]
            assert versions == sorted(set(versions))
        assert act(actor(ps), "fold").get("ok")


def test_nothing_is_told_before_it_is_stored(s, monkeypatch):
    host, leo = table(s, 2)
    order, store = [], s.server.store
    save, push = store.save, srv.Sock.push
    monkeypatch.setattr(store, "save", lambda *a: (order.append("save"), save(*a)))
    monkeypatch.setattr(srv.Sock, "push", lambda *a: (order.append("push"), push(*a)))
    host.do("chat", text="x")
    leo.wait(lambda st: st["chat"])
    assert order[0] == "save" and order.count("push") == 2

    def full(*a):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(store, "save", full)
    n = len(leo.got)
    assert host.send("chat", text="lost")["error"] == "server"
    time.sleep(0.05)
    assert len(leo.got) == n
    monkeypatch.setattr(store, "save", save)
    host.do("chat", text="back")
    assert [c["text"] for c in leo.wait(lambda st: len(st["chat"]) == 2)["chat"]] == ["x", "back"]
