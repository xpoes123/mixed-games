"""An update of the server while people play: nothing starts, what runs is finished, and everything is as it was afterwards."""
import os
import re
import time

from poker import server as srv
from poker.table import Clock
from test_server_helpers import act, actor, site, table, wait_for


def on_loop(s, call):
    s.uvicorn.servers[0].get_loop().call_soon_threadsafe(call)


def hold(s, on=True):
    s.server.hold_file.touch() if on else s.server.hold_file.unlink(missing_ok=True)
    on_loop(s, s.server.hold)


def busy(s):
    return s.http.get("/healthz").json()["busy"]


def fold_round(ps):
    while not ps[0].states[-1]["hand"]["done"]:
        q = actor(ps)
        n = q.states[-1]["version"]
        assert act(q, "fold").get("ok")
        wait_for(lambda: all(p.states[-1]["version"] >= n and p.states[-1]["turn_id"] == ps[0].states[-1]["turn_id"] for p in ps))


KEEP = ("people", "ledger", "rebuys", "round", "history")


def seen(p):
    st = p.states[-1]
    return {k: st[k] for k in KEEP} | {"game": st["table"]["game"], "pick": st["you"].get("pick"), "button": st["hand"]["button"]}


def test_a_running_hand_is_finished_and_the_next_waits_through_a_restart(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        ps[0].do("start")
        hold(s)
        wait_for(lambda: all(p.states[-1]["updating"] for p in ps))
        assert busy(s) == 1 and act(actor(ps), "call").get("ok")  # the hand goes on as usual
        fold_round(ps)
        wait_for(lambda: busy(s) == 0)
        time.sleep(1.2)  # three times the usual pause
        first = ps[0].states[-1]["hand"]["hand"]
        assert ps[0].states[-1]["hand"]["done"]
        assert s.room(ps[0].code).table.hand is None
        before = [seen(p) for p in ps]
    with site(tmp_path / "p.db") as s:
        for p in ps:
            p.site = s
            p.open()
        time.sleep(1)
        assert all(p.states[-1]["updating"] for p in ps) and s.room(ps[0].code).table.hand is None, "a hand began before the new version was tried"
        assert [seen(p) for p in ps] == before
        other = table(s, 2)  # what the bots of deploy.sh do in the meantime
        other[0].do("start")
        wait_for(lambda: other[0].states[-1]["hand"])
        hold(s, False)
        wait_for(lambda: not ps[0].states[-1]["updating"])
        assert s.room(ps[0].code).table.hand is None, "people get a moment first"
        wait_for(lambda: ps[0].states[-1]["hand"]["hand"] != first and not ps[0].states[-1]["hand"]["done"])
        assert ps[0].states[-1]["hand"]["button"] != before[0]["button"]


def test_an_update_that_never_comes_lets_play_go_on(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "HOLD_SECONDS", 2)
    with site(tmp_path / "p.db") as s:
        ps = table(s, 2)
        hold(s)
        wait_for(lambda: ps[0].states[-1]["updating"])
        ps[0].do("start")
        assert ps[0].states[-1]["table"]["status"] == "playing" and not s.room(ps[0].code).table.hand
        wait_for(lambda: ps[0].states[-1]["hand"], 10)
        assert not ps[0].states[-1]["updating"]


def test_an_old_file_holds_nothing(tmp_path):
    (tmp_path / "hold").touch()
    os.utime(tmp_path / "hold", (1, 1))
    with site(tmp_path / "p.db") as s:
        assert not table(s, 2)[0].states[-1]["updating"]


def test_a_flip_waits_and_an_open_one_is_finished(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=.4, flip=1)) as s:
        ps = table(s, 2)
        hold(s)
        wait_for(lambda: ps[0].states[-1]["updating"])
        ps[0].do("flip_start", amount=100)
        time.sleep(.5)
        assert ps[0].states[-1]["flip"] is None and ps[0].states[-1]["flip_next"] == 100 and busy(s) == 0
        hold(s, False)
        wait_for(lambda: ps[0].states[-1]["flip"])
        hold(s)
        wait_for(lambda: busy(s) == 1)
        wait_for(lambda: busy(s) == 0, 20)


def test_the_page_knows_its_release():
    assert re.fullmatch("[0-9a-f]{12}", srv.RELEASE)
