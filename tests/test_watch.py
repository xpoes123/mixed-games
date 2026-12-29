"""Watching: what somebody without a seat is sent, may do, and what becomes of them. SPEC, Privacy rule 21."""
import json
import random
import time
from collections import Counter

import pytest

from poker import bots
from poker.games import BOARD, READY, game as game_of
from poker.table import COMMANDS, HOST_AWAY, WATCH_COMMANDS, Clock, SeatRequest, Table, digest, parse
from poker.watch import MAX_WATCHERS
from test_privacy_hands import Referee, neutral
from test_privacy_people import host_messages, refused_ws
from test_server_helpers import Player, act, actor, join, site, table, wait_for
from test_table import NOW, add, code, host, make, move, person

SERVER = {"version": 0, "now": 0, "boot": "", "release": ""}


def ask(t, i, now=NOW, **over):
    t.request(digest(str(i)), parse(SeatRequest, {"name": f"W{i}", "watch": True, **over}), None, now)
    return list(t.requests)[-1]


def let_in(t, i, now=NOW, here=True, **over):
    t.command(t.host, {"type": "approve", "request": ask(t, i, now, **over)}, now)
    w = t.watcher(digest(str(i)))
    if here:
        t.set_online(w.id, True, now)
    return w


def say(t, w, type, now=NOW, **fields):
    return t.watch_command(w.id, {"type": type, **fields}, now)


def public(state, seat=None):
    """A player's state without everything that is theirs."""
    s = neutral(state, seat)
    for key in ("ledger", "rebuys", "bankrolls", *SERVER):
        s.pop(key, None)
    for part in ("flip", "choosing"):
        (s[part] or {}).pop("yours", None)
    (s["choosing"] or {}).pop("pressed", None)
    for key in ("most", "legal", "own"):
        (s["house"] or {}).pop(key, None)
    return s


# --- what they are sent ---

@pytest.mark.parametrize("game", READY)
def test_never_a_hidden_card_in_any_game_or_phase(monkeypatch, game):
    """Whole evenings with everything a table can do. After every step what a watcher would be sent is held against the truth and against the players' states."""
    ref, rng, seen, now = Referee(), random.Random(READY.index(game)), Counter(), NOW
    ref.watch(monkeypatch)
    t = make(4, games=[game], choice="hand", bomb=2, double=True, house=True, house_wait=0, run_twice="ask", bounty=5, bounty_card=7, hot_streak=5, side=("stand", "squid")[READY.index(game) % 2], side_amount=5, straddle=True)
    w = let_in(t, 9)
    host(t, "start")

    def look():
        state = json.loads(json.dumps({**t.state_for(w.id, now), **SERVER}))
        ref.check_frame(json.dumps(state), None)
        assert "bounty_card" not in state["you"]  # who holds it is told to the winner alone
        mine = public(state)
        for p in t.people.values():
            theirs = json.loads(json.dumps(t.state_for(p.id, now)))
            if (theirs["choosing"] or {}).get("yours"):
                theirs["choosing"]["house"] = None  # told to them alone, as it depends on their limit
            if not (theirs["hand"] and theirs["hand"]["done"]):  # then their own cards still lie open to them
                assert public(theirs, p.seat) == mine
        h, r = state["hand"], state["house"]
        seen.update({"hands": bool(h and h["done"]), "folds": bool(h and any(p["folded"] for p in h["players"])), "live": bool(h and h["to_act"] is not None),
                     "draw": bool(h and h["street"] == "draw"), "pick": bool(h and h["street"] in ("discard", "split")), "pass": bool(state["passing"]), "twice": bool(h and "boards" in h and not h.get("double")),
                     "double": bool(h and h.get("double")), "asked": bool(state["run_twice"]), "flip": bool(h and h.get("kind") == "flip"), "roll": bool(h and "roll" in h),
                     "round": bool(r and r["phase"] == "play"), "rabbit": bool(state["rabbit"]), "shown": bool(state["shown"]), "sweat": bool(state["sweats"]), "showdown": bool(h and any(p["shown"] for p in h["players"]))})

    want = {"hands", "folds", "live", "flip", "round", "rabbit", "shown", "showdown", "sweat"} | ({"draw"} if game.startswith(("drawma", "tictacbacc")) else set())
    want |= {"pick"} if game in ("pineapple", "irish", "sohe") else {"pass"} if game == "pass49" else {"double", "twice", "asked", "roll"} if game in ("nlhe", "plo") else set()
    want -= {"sweat"} if game == "teamplo" else set()  # who has folded may not look into a hand that two play
    done, step = set(), 0
    while step < 250 or not all(seen[k] for k in want):  # the cards are really random, so it goes on until there was everything
        step += 1
        assert step < 10_000, want - set(+seen)  # after a draw there is something to hunt for in one hand of thirty or so
        look()
        views = {p.id: json.loads(json.dumps(t.view_for(p.id, now))) for p in t.people.values()}
        last = t.history[-1] if t.history else None
        if last and not t.hand and last["hand"] not in done:
            done.add(last["hand"])
            pid = rng.choice(last["players"])["person"]
            if len(last["board"]) < BOARD[game] and t.hunt:
                ref.hunted[last["hand"]] = pid
                t.command(pid, {"type": "rabbit", "hand": last["hand"]}, now)
            if pid in t.own:
                line = next(p for p in t.own[pid]["players"] if p["person"] == pid)
                if line["cards"] and not line["shown"]:
                    ref.shown[last["hand"]].setdefault(line["seat"], set()).add(line["cards"][0]["salt"])
                    t.command(pid, {"type": "show", "cards": [0]}, now)
            if len(done) % 4 == 0 and not t.flip and sum(p.stack >= 10 for p in t.people.values()) > 1:
                host(t, "flip_start", now, amount=10)
            continue
        if step % 40 == 20:  # the server restarts
            own, until, hunt = t.own, t.own_until, t.hunt
            t = Table.load(*json.loads(json.dumps(t.dump())), Clock(), now)
            t.own, t.own_until, t.hunt = own, until, hunt  # only so that there is still something to show
        if t.hand and not t.round_now and rng.random() < .3:  # somebody shows their cards to one who has folded: the watcher hears of it and sees nothing
            by_fold = {folded: [p["person"] for p in next(iter(views.values()))["hand"]["players"] if p["folded"] == folded and t.people[p["person"]].token] for folded in (True, False)}
            if by_fold[True] and by_fold[False] and t.hand.may_show(t.people[by_fold[False][0]].seat, t.people[by_fold[True][0]].seat):
                t.command(by_fold[False][0], {"type": "sweat", "person": by_fold[True][0], "hand": t.hand_id}, now)
                continue
        for pid, v in views.items():
            if bots.asked(v):
                reply = bots.reply(v, rng)
                offer = v["choosing"]["house"] if reply["type"] == "choose_game" else None
                banks = [g for g in offer["games"] if g != "blackjack" or offer["usual"] % 2 == 0] if offer else []  # blackjack takes only even bets
                if banks and rng.random() < .3:
                    reply = {"type": "house_open", "game": rng.choice(banks), "max_bet": offer["usual"]}
                if reply["type"] == "run_twice":
                    reply["yes"] = True  # the bots say no, and one no is enough
                if reply["type"] == "act" and len(done) % 5 == 1 and rng.random() < .5 and (v["legal"].get("raise") or v["legal"]["call"]):  # everything in, or it would never run twice
                    raise_ = v["legal"].get("raise")
                    reply = {**reply, "action": raise_["kind"], "amount": raise_["max"]} if raise_ else {k: x for k, x in reply.items() if k != "amount"} | {"action": "call"}
                if reply["type"] == "act" and len(done) % 5 in (2, 4) and v["legal"]["fold"] and rng.random() < .9 \
                        and ("draw" not in game_of(game).recipe.steps or any(p["drew"] for p in v["hand"]["players"] if p["person"] == pid)):  # before the draw there is nothing to hunt for
                     # with a few parts to win somebody nearly always calls, and then there is nothing to hunt for
                    reply = {"type": "act", "turn_id": v["turn_id"], "action": "fold"}
                if (v.get("legal") or {}).get("roll") and rng.random() < .5:
                    reply = {"type": "roll_offer", "turn_id": v["turn_id"], "call": 50}
                t.command(pid, reply, now)
                break
        else:
            for p in list(t.people.values()):
                if p.rebuy and not p.rebuy["approved"]:
                    host(t, "rebuy_answer", now, person=p.id, ok=True)
            now = max(now, t.next_event(now))
            t.tick(now)
    # The referee can fail: any card a player holds and nobody has seen, put into what the watcher was sent.
    t = make(3, games=[game])
    w = let_in(t, 9)
    host(t, "start")
    now = NOW
    state = {**t.watch_view(w.id, now), **SERVER, "history": []}
    ref.check_frame(json.dumps(state), None)
    hid = t.hand_id
    card = sorted(set().union(*ref.held[hid][t.hand.turn].values()) - ref.seen_open(state["hand"]) - ref.board[hid][t.hand.turn])[0]
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps({**state, "log": [{"at": 1, "text": card}]}), None)


def test_the_public_view_asks_for_nobodys_own(monkeypatch):
    """It is not a player's view with things taken out: the hand is asked only for what everybody sees."""
    t = make(3)
    w = let_in(t, 9)
    host(t, "start")
    seats, real = [], type(t.hand).view
    monkeypatch.setattr(type(t.hand), "view", lambda hand, seat: seats.append(seat) or real(hand, seat))
    monkeypatch.setattr(Table, "view_for", None)
    t.state_for(w.id, NOW)
    assert seats == [None]


def test_the_ledger_is_to_look_at_and_says_nothing_of_a_bankroll():
    t = make(4, side="squid", side_amount=5)
    w = let_in(t, 9)
    p = person(t, 1)
    p.bought_in += 30  # as if paid for a side game
    p.stack += 30
    t.side_in[p.id] = 30
    ours, theirs = t.view_for(t.host, NOW)["ledger"], t.watch_view(w.id, NOW)["ledger"]
    assert any("side" in x for x in ours) and theirs == [{k: v for k, v in x.items() if k != "side"} for x in ours]
    q = person(t, 2)
    t.command(q.id, {"type": "watch"}, NOW)
    was = t.watcher(digest("2"))
    assert [x["person"] for x in t.watch_view(was.id, NOW)["ledger"] if x.get("mine")] == [q.id]
    assert not any("mine" in x for x in t.watch_view(w.id, NOW)["ledger"] + t.view_for(t.host, NOW)["ledger"])
    ask(t, 30)
    for i in ("30", "nobody", "2", "9"):  # who waits, a stranger, and the door of who watches
        assert "ledger" not in json.dumps(t.status_for(digest(i), NOW))


def test_nothing_of_the_requests_or_private_choices():
    t = make(3, choice="hand", games=["nlhe", "plo"], straddle=True)
    w = let_in(t, 9)
    before = json.dumps(t.watch_view(w.id, NOW))
    t.command(person(t, 1).id, {"type": "rebuy", "amount": 777}, NOW)
    t.command(person(t, 1).id, {"type": "bankroll", "limit": 5555}, NOW)
    t.command(person(t, 2).id, {"type": "pick_game", "game": "plo"}, NOW)
    t.command(person(t, 2).id, {"type": "straddle", "on": True}, NOW)
    t.request(digest("7"), parse(SeatRequest, {"name": "Zed", "note": "hello"}), None, NOW)
    assert json.dumps(t.watch_view(w.id, NOW)) == before
    assert not {"rebuys", "bankrolls", "requests", "pin_locked", "merged", "legal"} & set(json.loads(before))


def test_a_player_who_gets_up_in_a_hand_keeps_no_cards():
    """Folded, all in or before their turn: from that moment only what everybody sees, whatever they held."""
    for all_in in (False, True):
        t = make(3)
        host(t, "start")
        p = t._actor()
        if all_in:
            move(t, "raise", amount=1000)
        salts = [c["salt"] for s in t.view_for(p.id, NOW)["hand"]["players"] if s["seat"] == p.seat for c in s["cards"]]
        t.command(p.id, {"type": "watch"}, NOW)
        w = t.watcher(p.was)
        assert w and w.id != p.id and w.id in t.online
        v = t.state_for(w.id, NOW)
        assert len(salts) == 2 and not [x for x in salts if x in json.dumps(v)] and t.own == {}
        assert next(s for s in v["hand"]["players"] if s["seat"] == p.seat)["folded"] != all_in


def test_cards_shown_to_one_who_folded_are_not_for_who_watches():
    t = make(3)
    w = let_in(t, 9)
    host(t, "start")
    folded = t._actor()
    move(t, "fold")
    owner = t._actor()
    t.command(owner.id, {"type": "sweat", "person": folded.id, "hand": t.hand_id}, NOW)
    salts = [c["salt"] for c in t.view_for(folded.id, NOW)["sweats"][0]["cards"]]
    assert len(salts) == 2 and t.watch_view(w.id, NOW)["sweats"] == [{"from": owner.id, "to": folded.id}]
    t.command(folded.id, {"type": "watch"}, NOW)  # and gets up: gone at once
    now_watching = t.watcher(folded.was)
    for some_id in (w.id, now_watching.id):
        v = json.dumps(t.state_for(some_id, NOW))
        assert not [x for x in salts if x in v]
    assert code(t.watch_command, w.id, {"type": "sweat", "person": owner.id, "hand": t.hand_id}, NOW) == "forbidden"
    assert code(t.command, owner.id, {"type": "sweat", "person": w.id, "hand": t.hand_id}, NOW) == "no_person"


# --- coming and going ---

def test_the_host_approves_and_the_table_hears_of_it():
    t = make(6)
    rid = ask(t, 9)
    assert t.status_for(digest("9"), NOW)["status"] == "pending"
    line = t.view_for(t.host, NOW)["requests"][0]
    assert line["watch"] and not line["watching"] and "requests" not in t.view_for(person(t, 1).id, NOW)
    host(t, "approve", request=rid)  # the table is full, which does not matter
    w = t.watcher(digest("9"))
    assert t.status_for(digest("9"), NOW)["status"] == "watching" and len(t.people) == 6
    assert t.log[-1]["text"] == "W9 is watching"
    assert t.view_for(person(t, 1).id, NOW)["watchers"] == [{"id": w.id, "name": "W9", "connected": False}]
    # They count nowhere: not for the start, the ledger, a flip or the host's stand-in.
    assert w.id not in {p["id"] for p in t.view_for(t.host, NOW)["people"]} and len(t.view_for(t.host, NOW)["ledger"]) == 6


def test_nobody_is_needed_or_waited_for():
    t = make(1)
    w = let_in(t, 9)
    assert code(host, t, "start") == "need_players"
    assert code(host, t, "flip_start", amount=10) == "flip_too_big"
    t.set_online(t.host, False, NOW)
    assert t._stand_in(NOW + HOST_AWAY + 1) is None
    for kind in ("cohost", "set_stack", "unlock_pin"):
        assert code(host, t, kind, person=w.id, **({"stack": 5} if kind == "set_stack" else {})) == "no_person"
    assert code(host, t, "throw", person=w.id, item="rose") == "no_person"


def test_a_watcher_can_send_five_things_and_a_sixth_after_a_seat():
    t = make(3)
    w = let_in(t, 9)
    host(t, "start")
    assert set(WATCH_COMMANDS) - {"take_seat"} == {"chat", "ask_seat", "move", "leave", "wait"} == set(t.watch_view(w.id, NOW)["you"]["can"])
    before = json.dumps(t.dump(), sort_keys=True)
    messages = {**host_messages(t.host), "act": {"turn_id": t.turn_id, "action": "fold"}, "throw": {"person": t.host, "item": "rose"}, "flip_start": {"amount": 5}}
    for kind in set(COMMANDS) - set(WATCH_COMMANDS):
        assert code(say, t, w, kind, **messages.get(kind, {})) == "forbidden", kind
        assert code(t.command, w.id, {"type": kind, **messages.get(kind, {})}, NOW) == "not_found"
    assert code(say, t, w, "nonsense") == "unknown_type"
    assert code(say, t, w, "chat", text="x", person=t.host) == "invalid"
    assert json.dumps(t.dump(), sort_keys=True) == before
    say(t, w, "chat", text="nice hand")
    assert t.view_for(t.host, NOW)["chat"][-1] | {"at": 0} == {"at": 0, "person": w.id, "name": "W9", "text": "nice hand", "watching": True}


def test_asking_for_a_seat_and_getting_it():
    t = make(3)
    w = let_in(t, 9)
    t.command(t.host, {"type": "lock", "locked": True}, NOW)  # keeps strangers out, not somebody the host let in
    say(t, w, "ask_seat", stack=500, note="deal me in")
    say(t, w, "ask_seat", stack=900)  # a second tap
    assert t.watch_view(w.id, NOW)["you"]["asked"] and t.status_for(w.token, NOW)["status"] == "watching"
    (r,) = t.view_for(t.host, NOW)["requests"]
    assert (r["name"], r["stack"], r["watch"], r["watching"]) == ("W9", 500, False, True)
    host(t, "approve", request=r["id"])
    p = t.person(w.token)
    assert p and p.stack == 500 and p.id != w.id and p.id in t.online and not t.watchers and w.id not in t.online
    assert sum(x["net"] for x in t.view_for(t.host, NOW)["ledger"]) == 0


def test_a_declined_seat_leaves_them_watching():
    t = make(3)
    w = let_in(t, 9)
    say(t, w, "ask_seat")
    host(t, "decline", request=next(iter(t.requests)))
    assert t.watcher(w.token) is w and not t.watch_view(w.id, NOW)["you"]["asked"]
    assert code(say, t, w, "ask_seat") == "declined"


def test_a_broke_player_watches_and_comes_back_to_the_same_line():
    t = make(3)
    p = person(t, 1)
    host(t, "set_stack", person=p.id, stack=0)
    p.bought_in = 1000  # lost at play
    person(t, 2).stack += 1000
    t.command(p.id, {"type": "watch"}, NOW)
    w = t.watcher(digest("1"))
    assert t.log[-1]["text"] == "P1 left the seat and is watching" and not t.requests
    line = next(x for x in t.view_for(t.host, NOW)["ledger"] if x["name"] == "P1")
    assert line["left"] and line["net"] == -1000
    say(t, w, "ask_seat", stack=300)
    host(t, "approve", request=next(iter(t.requests)))
    lines = [x for x in t.view_for(t.host, NOW)["ledger"] if x["name"] == "P1"]
    assert len(lines) == 1 and lines[0]["net"] == -1000 and lines[0]["bought_in"] == 1300
    assert sum(x["net"] for x in t.view_for(t.host, NOW)["ledger"]) == 0


def test_who_left_with_chips_to_watch_sits_down_with_those():
    t = make(3, run_twice="ask")
    p, chips = person(t, 1), person(t, 1).stack
    host(t, "settings", credit=5000)
    host(t, "credit", person=p.id, limit=9000)
    t.command(p.id, {"type": "runs", "always": "once"}, NOW)
    t.command(p.id, {"type": "watch"}, NOW)
    w, stranger = t.watcher(digest("1")), let_in(t, 8)
    say(t, w, "ask_seat", stack=chips + 300)
    # Their own number and nobody else's, and nothing of what is for players or the host.
    assert t.watch_view(w.id, NOW)["you"]["back"] == {"stack": chips, "cents": False} and t.watch_view(stranger.id, NOW)["you"]["back"] is None
    for who in (w, stranger):
        state = t.watch_view(who.id, NOW)
        assert not {"credits", "comes_back", "requests"} & state.keys() and not {"runs", "credit", "limit"} & state["you"].keys() and state["table"]["credit"] == 5000
    host(t, "approve", request=next(iter(t.requests)))
    assert person(t, 1).stack == chips and not t.watcher(digest("1"))


def test_one_ledger_line_through_watching_and_another_device():
    for in_hand in (False, True):
        t = make(3)
        if in_hand:
            host(t, "start")
        p = person(t, 2)
        t.command(p.id, {"type": "watch"}, NOW)
        w = t.watcher(digest("2"))
        t.move_here(say(t, w, "move")["secret"], digest("new"), NOW)
        while t.hand:
            move(t, "fold")
        say(t, w, "ask_seat", stack=500)
        host(t, "approve", request=list(t.requests)[-1])
        assert person(t, "new") and t.gone == [] and len(t.people) == 3
        assert digest("new") not in json.dumps([t.public_view(NOW), t.view_for(t.host, NOW)])


def test_the_host_removes_a_watcher():
    t = make(3)
    w = let_in(t, 9)
    say(t, w, "ask_seat")
    assert code(t.command, person(t, 1).id, {"type": "kick", "person": w.id}, NOW) == "forbidden"
    host(t, "kick", person=w.id)
    assert not t.watchers and not t.requests and w.id not in t.online and t.log[-1]["text"] == "W9 was removed by the host"
    assert t.status_for(w.token, NOW)["status"] == "declined" and code(ask, t, 9) == "declined"
    assert let_in(t, 9, NOW + 301).id != w.id  # only by being let in again


def test_ten_at_most_and_who_is_gone_makes_room():
    t = make(2)
    here = [let_in(t, 20 + i) for i in range(MAX_WATCHERS)]
    rid = ask(t, 40)
    assert code(host, t, "approve", request=rid) == "watch_full"
    assert code(t.command, person(t, 1).id, {"type": "watch"}, NOW) == "watch_full" and person(t, 1)
    t.set_online(here[3].id, False, NOW + 1)
    t.set_online(here[5].id, False, NOW + 2)
    host(t, "approve", request=rid)
    assert here[3].id not in t.watchers and here[5].id in t.watchers and len(t.watchers) == MAX_WATCHERS


def test_names():
    t = make(3)
    w = let_in(t, 9)
    assert code(host, t, "approve", request=ask(t, 8, name="P1")) == "name_taken"
    host(t, "approve", request=next(iter(t.requests)), name="Other")
    t.request(digest("5"), parse(SeatRequest, {"name": "w9"}), None, NOW)
    rid = next(iter(t.requests))
    assert code(host, t, "approve", request=rid) == "name_taken"  # nor may a player pass for somebody who watches
    t.set_online(w.id, False, NOW)
    host(t, "approve", request=rid)  # the same person in another browser, most likely
    assert w.id not in t.watchers and t.person(digest("5")).name == "w9"


def test_switched_off_locked_and_practice():
    t = make(3)
    w = let_in(t, 9)
    ask(t, 8)
    host(t, "settings", watch=False)
    assert not t.watchers and not t.requests and w.id not in t.online
    assert t.status_for(None, NOW)["watch"] is False and code(ask, t, 7) == "closed"
    assert code(t.command, person(t, 1).id, {"type": "watch"}, NOW) == "closed" and person(t, 1)
    host(t, "settings", watch=True)
    host(t, "lock", locked=True)
    assert code(ask, t, 7) == "closed"
    t.command(person(t, 1).id, {"type": "watch"}, NOW)  # was let in already
    assert t.watcher(digest("1"))
    t.practice = True
    assert t.status_for(None, NOW)["watch"] is False


def test_moving_to_another_device():
    t = make(3)
    w = let_in(t, 9)
    secret = say(t, w, "move")["secret"]
    assert code(t.move_here, secret, digest("1"), NOW) == "already_member"
    assert code(t.move_here, secret, digest("new"), NOW + 121) == "not_found"
    t.move_here(secret, digest("new"), NOW)
    assert t.watcher(digest("new")) is w and not t.watcher(digest("9")) and t.log[-1]["text"] == "W9 moved to a new device"
    assert code(t.move_here, secret, digest("other"), NOW) == "not_found"
    # Somebody who watches here and opens the link of their own seat has the seat then, and no longer watches.
    p = person(t, 1)
    t.move_here(t.command(p.id, {"type": "move"}, NOW)["secret"], digest("new"), NOW)
    assert p.token == digest("new") and not t.watchers and t.who(digest("new")) is p


def test_only_watchers_left_closes_the_table():
    t = make(2)
    let_in(t, 9)
    t.command(person(t, 1).id, {"type": "watch"}, NOW)
    assert not t.closed
    t.command(t.host, {"type": "leave"}, NOW)
    assert t.closed  # who is not the host does not keep it: test_seat_again.py


def test_kept_over_a_restart_and_an_old_table_has_none():
    t = make(3)
    w = let_in(t, 9)
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    again = Table.load(state, hand, Clock(), NOW)
    assert again.watchers == {w.id: w} and w.id in again.online
    assert again.watch_view(w.id, NOW)["hand"] == t.watch_view(w.id, NOW)["hand"]
    for key in ("watch", "watchers"):
        del state[key]
    old = Table.load(state, hand, Clock(), NOW)
    assert old.watch_on and not old.watchers and w.id not in old.online


# --- over real sockets ---

def watch(at, name="Wim", code=None):
    p = Player(at.site, name)
    assert p.ask(code or at.code, watch=True).json()["status"] == "pending"
    request = wait_for(lambda: next((r for r in at.state["requests"] if r["name"] == name), None))
    at.do("approve", request=request["id"])
    return p.open()


@pytest.mark.parametrize("game", ["nlhe", "drawmabacc", "pass49"])
def test_a_real_table_with_somebody_watching(tmp_path, monkeypatch, game):
    """Every byte a watcher gets over hands, a reconnect, a player who gets up in the middle, and a restart of the server."""
    ref, rng = Referee(), random.Random(1)
    ref.watch(monkeypatch)
    clock = Clock(turn=30, bank=30, between_hands=.3, runout=.05, see=.3, saw=.3, broke=.3, chips=.3, roll=.3)  # else the next hand waits longer than wait_for does
    with site(tmp_path / "p.db", clock=clock) as s:
        ps = table(s, 4, games=[game], run_twice="ask")
        w = watch(ps[0])
        assert w.state["you"]["watching"] and [x["name"] for x in w.state["ledger"]] == [x["name"] for x in ps[0].state["ledger"]]
        ps[0].do("start")

        def play(hands, players):
            ended = set()
            while len(ended) < hands:
                for r in ps[0].state["rebuys"]:  # else one of them has all the chips some day, and there is no next hand
                    if not r["approved"]:
                        ps[0].send(type="rebuy_answer", person=r["person"], ok=True)
                for p in players:
                    state = p.state
                    if state["hand"] and state["hand"]["done"]:
                        ended.add(state["hand"]["hand"])
                    if bots.asked(state):
                        p.send(**bots.reply(state, rng))  # an answer that came too late is refused, which is fine here
                time.sleep(.005)
            wait_for(lambda: w.state["history"])
        play(4, ps)
        w.close()
        play(1, ps)
        w.open()
        assert w.state["you"]["watching"]
        def others_turn():
            for p in ps:
                if bots.asked(p.state) and (p is ps[3] or "legal" not in p.state):  # also "run it twice?", which nobody has a turn for
                    p.send(**bots.reply(p.state, rng))
            return any("legal" in p.state for p in ps[:3])
        wait_for(others_turn)
        up = ps.pop()
        old = up.id
        up.do("watch")
        up.wait(lambda st: st["you"].get("watching"))
        assert up.closed is None and up.id != old  # the same socket goes on
        first = len(up.got)
        play(4, ps)
        assert [x["name"] for x in ps[0].wait(lambda st: len([x for x in st["watchers"] if x["connected"]]) == 2)["watchers"]] == ["Wim", "Sam"]
        frames = [(None, x) for x in w.got] + [(None, x) for x in up.got[first:]]
    assert len(frames) > 60
    for me, text in frames:
        if json.loads(text).get("type") == "state":
            assert json.loads(text)["you"]["watching"]
            ref.check_frame(text, me)
    with site(tmp_path / "p.db", clock=clock) as s:
        for p in (*ps, w, up):
            p.site = s
            p.open()
        assert w.state["you"]["watching"] and up.state["you"]["watching"] and len(ps[0].state["people"]) == 3


def test_one_socket_from_watching_to_a_seat_and_out(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        w = watch(a)
        w.do("ask_seat", stack=700)
        r = a.wait(lambda st: st["requests"])["requests"][0]
        assert r["watching"]
        a.do("approve", request=r["id"])
        w.wait(lambda st: not st["you"].get("watching"))
        assert w.closed is None and "rebuys" in w.state
        assert next(p for p in a.state["people"] if p["id"] == w.id)["connected"]
        w.do("chat", text="hi")
        a.do("kick", person=w.id)
        assert wait_for(lambda: w.closed) == 4001


def test_a_removed_watcher_is_a_stranger(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        w = watch(a)
        a.do("kick", person=w.id)
        assert wait_for(lambda: w.closed) == 4001
        assert refused_ws(w, a.code) == refused_ws(Player(s), "B" * 16)
        assert w.status().json() | {"refused": 0} == {"status": "declined", "title": "Friday", "host": "Maya", "watch": True, "refused": 0}
        out = watch(a, "Una")
        out.post("leave")
        assert wait_for(lambda: out.closed) == 4001 and out.status().json()["status"] == "none"
        assert a.wait(lambda st: not st["watchers"])


def test_a_seat_given_while_they_were_just_gone_does_not_look_connected_for_ever(tmp_path):
    with site(tmp_path / "p.db", away_after=.3) as s:
        a, b = table(s, 2)
        w = watch(a)
        w.do("ask_seat")
        r = a.wait(lambda st: st["requests"])["requests"][0]["id"]
        w.close()
        a.do("approve", request=r)
        a.wait(lambda st: any(p["name"] == "Wim" and not p["connected"] for p in st["people"]))


def test_a_hidden_change_sends_a_watcher_nothing(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        w = watch(ps[0])
        ps[0].do("start")
        turn = actor(ps)
        w.wait(lambda st: st["hand"])
        time.sleep(.05)
        before = len(w.got)
        assert act(turn, "raise", 1)["error"] == "illegal"
        ps[1].do("rebuy", amount=50)
        turn.do("move")
        time.sleep(.1)
        assert len(w.got) == before


def test_strangers_learn_only_whether_they_may_ask_to_watch(tmp_path):
    with site(tmp_path / "p.db") as s:
        a, b = table(s, 2)
        watch(a)
        z = Player(s, "Zed")
        assert z.status(a.code).json() == {"status": "none", "title": "Friday", "host": "Maya", "watch": True}
        a.do("settings", watch=False)
        assert z.status(a.code).json() == {"status": "none", "title": "Friday", "host": "Maya", "watch": False}
        assert z.ask(a.code, watch=True).json() == {"error": "closed"}
        assert z.ask(a.code).json()["status"] == "pending"
