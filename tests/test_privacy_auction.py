"""Privacy rule 24, the auction: a bid is secret until all are in, and once the picks are turned over nobody is sent them again before the hand is over.
Every state in these hands also goes past the referee in test_privacy_hands.py; here are the moments that matter, one by one."""
import json
import random
import re
import time

import pytest

from poker import bots
from poker.table import Clock, Table
from test_gamelog import cards_in
from test_privacy_hands import Referee
from test_server_helpers import Player, site, table, wait_for
from test_table import NOW, code, host, make, move, person
from test_watch import SERVER, let_in

C = Clock()


def start(game="auction", n=3, **over):
    t = make(n, games=[game], **over)
    host(t, "start")
    assert t.hand.waiting == "bids" and t.deadline == NOW + C.bid
    return t


def bid(t, seat, amount, now=NOW):
    t.command(t.dealt[seat], {"type": "bid", "hand": t.hand_id, "amount": amount}, now)


def pick_all(t, now):
    while t.hand.waiting != "look":
        now = t.next_event(now)
        t.tick(now)
    return now


def everything(t, now, *watchers):
    """All that any browser could be sent, and what a new connection gets, which is the same."""
    return {**{p.id: t.view_for(p.id, now) for p in t.people.values()}, **{w.id: t.watch_view(w.id, now) for w in watchers}}


@pytest.mark.parametrize("game", ["auction", "auctionplo", "auctionbacc"])
def test_a_bid_is_secret_until_all_are_in(game):
    t = start(game)
    w = let_in(t, 9)
    a, b, c = t.dealt
    before = json.loads(json.dumps(everything(t, NOW, w)))
    bid(t, a, 73)
    after = json.loads(json.dumps(everything(t, NOW, w)))
    for pid, view in after.items():
        mine = pid == t.dealt[a]
        assert ("73" in json.dumps(view.get("bid"))) == mine
        assert view["hand"]["auction"]["said"] == [a] and view["hand"]["auction"]["bids"] is None
        # Beside the owner's own field nothing has moved but that somebody has bid: no stack, no pot, no log.
        old, new = before[pid], view
        assert old.pop("bid", None) == (None if pid == w.id else {"most": 100, "yours": None})
        assert new.pop("bid", None) == (None if pid == w.id else {"most": 100, "yours": 73 if mine else None})
        old["hand"]["auction"].pop("said"), new["hand"]["auction"].pop("said")
        assert old == new
    assert not re.search(r"(?<!\w)73(?!\w)", json.dumps([t.log, t.events, t.history, t.hand.log]))
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW)  # a restart keeps it, and keeps it secret
    t.restored(NOW, t.seq)
    for p in t.people.values():
        t.set_online(p.id, True, NOW)
    assert all((v.get("bid") or {}).get("yours") == (73 if p == t.dealt[a] else None) for p, v in everything(t, NOW).items())
    assert code(bid, t, a, 5) == "illegal"
    bid(t, b, 100)
    bid(t, c, 0)
    v = t.public_view(NOW)["hand"]
    assert v["auction"]["bids"] == [{"seat": b, "amount": 100}, {"seat": a, "amount": 73}, {"seat": c, "amount": 0}]
    assert "bid" not in t.view_for(t.dealt[a], NOW) and v["pot"] == 188


def test_every_refusal_is_the_same_for_all():
    """What somebody is told about a bid of their own says nothing about anybody else's."""
    t = start()
    a, b, c = t.dealt
    bid(t, a, 40)
    assert {code(bid, t, b, n) for n in (101, 10**6)} == {"illegal"}
    for bad in (-1, 1.5, "5", None, True):
        assert code(bid, t, b, bad) in ("bad_message", "illegal", "invalid")
    assert code(t.command, t.dealt[b], {"type": "bid", "hand": "0" * 16, "amount": 1}, NOW) == "stale"
    assert set(t.hand.unsaid()) == {b, c}


@pytest.mark.parametrize("game", ["auction", "auctionplo", "auctionbacc"])
def test_the_picks_are_gone_once_they_are_turned_over(game):
    t = start(game, n=4)
    w = let_in(t, 9)
    away = t.dealt[t.hand.unsaid()[0]]
    now = NOW
    for s in list(t.dealt):
        bid(t, s, 10 * s)
    now = pick_all(t, now)
    lots = t.public_view(now)["hand"]["auction"]["lots"]
    faces = {x["seat"]: [c["card"] for c in x["cards"]] for x in lots}
    salts = {x["seat"]: [c["salt"] for c in x["cards"]] for x in lots}
    assert set(faces) == {None, *t.dealt} and t.deadline == now + C.look
    for v in everything(t, now, w).values():
        assert all(all(c in json.dumps(v) for c in cards) for cards in faces.values())  # for five seconds they are everybody's
    t.set_online(away, False, now)
    now = t.deadline
    t.tick(now)
    assert t.hand.waiting is None and t.hand.to_act is not None

    def hidden():
        assert t.hand and not t.hand.done
        for who, v in everything(t, now, w).items():
            text = json.dumps(v)
            for seat in faces:
                if t.dealt.get(seat) != who:  # the one left over as well
                    assert not any(f'"{c}"' in text for c in faces[seat]) and not any(s in text for s in salts[seat])
            assert v["hand"]["auction"]["lots"] is None and "take" not in json.dumps(v["log"])
            assert all(set(e) == {"type", "seat"} for e in v["hand"]["log"] if e["type"] == "take")
    hidden()
    t.set_online(away, True, now)  # who comes back in the middle
    hidden()
    t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), now)
    t.restored(now, t.seq)
    for p in t.people.values():
        t.set_online(p.id, True, now)
    hidden()
    move(t, "fold", now)
    hidden()
    move(t, "call", now)
    hidden()
    while t.hand and not t.hand.done:
        move(t, "draw", now, cards=[0, 4]) if t.hand.legal().get("draw") else move(t, "check" if t.hand.legal()["check"] else "fold", now)
    past = t.history[-1]["auction"]  # it was open to the whole table, so afterwards it may be read again
    assert {x["seat"]: [c["card"] for c in x["cards"]] for x in past["lots"]} == faces and past["phase"] == "over"


def test_no_card_and_no_early_bid_in_the_game_log():
    t = start("auctionplo")
    for s in list(t.dealt):
        bid(t, s, 7 * (1 + s))
        assert s == max(t.dealt) or not [e for e in t.events if e.get("event") in ("bid", "act") and "amount" in e and e["amount"] in (7, 14, 21)]
    now = pick_all(t, NOW)
    t.tick(t.deadline)
    text = json.dumps(t.events)
    assert not cards_in(text) and sum(e.get("action") == "bid" for e in t.events) == 3 and sum(e.get("action") == "take" for e in t.events) == 3
    assert not re.search(r"\b[2-9TJQKA][cdhs]\b", text) and now > NOW


# ---- the clock

def test_who_does_not_bid_or_pick_in_time_stays_in_the_game():
    t = start()
    a, b, c = t.dealt
    bid(t, b, 30)
    t.tick(NOW + C.bid - .1)
    assert t.hand.waiting == "bids"
    now = NOW + C.bid
    t.tick(now)
    assert [x["amount"] for x in t.public_view(now)["hand"]["auction"]["bids"]] == [30, 0, 0]
    assert t._actor().seat == b and t.deadline == now + C.take + C.told  # they read the bids first
    banks = [p.bank for p in t.people.values()]
    now = t.deadline
    t.tick(now)
    assert t._actor().seat != b and t.deadline == now + C.take
    t.tick(t.deadline)
    t.tick(t.deadline)
    assert t.hand.waiting == "look" and not any(p.sitting_out for p in t.people.values()) and [p.bank for p in t.people.values()] == banks


def test_a_table_without_a_clock_has_these_all_the_same():
    t = start(act_seconds=None)
    t.tick(NOW + C.bid)
    now = pick_all(t, NOW + C.bid)
    t.tick(now + C.look)
    assert t.hand.to_act is not None and t.deadline is None


def test_nobody_waits_for_who_is_gone():
    t = start()
    a, b, c = t.dealt
    t.set_online(t.dealt[c], False, NOW)
    bid(t, a, 5)
    bid(t, b, 0)
    assert t.hand.waiting is None  # both who are here have bid
    t = start()
    a, b, c = t.dealt
    bid(t, a, 5)
    bid(t, b, 5)
    t.command(t.dealt[c], {"type": "leave"}, NOW)
    assert t.hand.waiting != "bids"
    now = NOW
    for _ in range(40):
        if not t.hand or t.hand.done or t.hand.waiting is None and "take" not in t.hand.legal():
            break
        now = t.next_event(now)
        t.tick(now)
    assert t.hand.view(None)["auction"]["phase"] == "over"


def test_an_older_version_can_load_the_table():
    """It does not know the games, so they are not in the list that it reads."""
    for games, left in ((["nlhe", "auction", "plo"], ["nlhe", "plo"]), (["auction", "auctionplo", "auctionbacc"], ["nlhe"])):
        t = make(3, games=games, rotate_every=1)
        state, _ = json.loads(json.dumps(t.dump()))
        assert state["games"] == left and state["game_index"] < len(left)
        assert Table.load(state, None, Clock(), NOW).games == games
        host(t, "settings", games=["auctionplo", "nlhe"])
        state, _ = json.loads(json.dumps(t.dump()))
        assert "auctionplo" not in state["games"] + (state["new_settings"].get("games") or [])


def test_over_real_sockets(tmp_path, monkeypatch):
    """A watcher, a stranger and somebody who keeps losing the connection. Every frame past the referee."""
    ref, rng = Referee(), random.Random(3)
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(turn=30, between_hands=.4, runout=.05, look=.4, told=.1, see=.3, saw=.3, peel=.3, roll=.3, broke=.3, chips=.3)) as s:  # all-ins one after the other must not use up the steps
        players = table(s, 4, games=["auction", "auctionplo"], rotate_every=1)
        stranger = Player(s, "Zed")
        watcher = Player(s, "Wim")
        watcher.ask(players[0].code, watch=True)
        request = wait_for(lambda: next(iter(players[0].state["requests"]), None))
        players[0].do("approve", request=request["id"])
        watcher.open()
        players[0].do("start")
        ended, phases, want = set(), set(), {(g, x) for g in ("auction", "auctionplo") for x in ("bids", "picks", "look", "over")}
        for step in range(4000):  # as many as it takes: how fast hands end is chance
            st = players[0].state
            if st["hand"]:
                phases.add((st["hand"]["game"], (st["hand"].get("auction") or {}).get("phase")))
                if st["hand"]["done"]:
                    ended.add(st["hand"]["hand"])
            if len(ended) >= 6 and want <= phases:
                break
            if step % 9 == 4:
                p = rng.choice([*players, watcher])
                p.close()
                wait_for(lambda: p.closed)
                p.open()
                stranger.http("GET", f"/api/t/{players[0].code}")
            for p in players:
                if question := bots.asked(p.state):
                    reply = bots.reply(p.state, rng)
                    kind = reply.pop("type")
                    if question[0] in ("act", "bid"):
                        seen = len(p.states)
                        if p.send(kind, **reply).get("ok"):
                            wait_for(lambda: len(p.states) > seen)
            time.sleep(.03)
        assert len(ended) >= 6 and want <= phases, (len(ended), phases)
    n = 0
    for p in [*players, stranger, watcher]:
        for text in p.got:
            m = json.loads(text) if text[:1] == "{" else {}
            if m.get("type") == "state":
                ref.check_frame(text, m["you"].get("seat"))
                n += 1
    assert n > 200 and not any('"card"' in x for x in stranger.got)
    # The referee can fail: a pick of somebody else, in a state from after they were turned over; and somebody else's bid.
    for m in [m for m in players[1].states if m["hand"] and not m["hand"]["done"]]:
        a, hid = m["hand"].get("auction"), m["hand"]["hand"]
        if a and a["phase"] == "over":
            mine = ref.held[hid][m["hand"]["turn"]][m["you"]["seat"]]
            for card in ref.lots[hid][0] - mine - ref.board[hid][m["hand"]["turn"]]:
                with pytest.raises(AssertionError):
                    ref.check_frame(json.dumps(m | {"history": [], "log": [{"at": 1, "text": card}]}), m["you"]["seat"])
            break
    else:
        raise AssertionError("no hand after the auction")
    m = next(m for m in players[1].states if "bid" in m and not m["hand"]["auction"]["said"])
    with pytest.raises(AssertionError):
        ref.check_frame(json.dumps(m | {"bid": {**m["bid"], "yours": 1}}), m["you"]["seat"])
