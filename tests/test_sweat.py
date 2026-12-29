"""Privacy rule 20: a player who is still in shows their own cards to one person who has folded, and to nobody else, until the hand is over."""
import json
import random
import time
from collections import Counter

import pytest

from poker import bots, house
from poker.games import READY
from poker.table import COMMANDS, Clock, SeatRequest, Sweat, Table, digest, parse
from test_flip_roll import flip
from test_house import open_bank, table as house_table
from test_privacy_hands import Referee, neutral, play_hand, salts_in
from test_server_helpers import FREE, Player, act, actor, join, site, table, wait_for
from test_table import NOW, add, code, host, make, move, person


def sweat(t, a, b, now=NOW, **over):
    return t.command(a.id, {"type": "sweat", "person": b.id, "hand": t.hand_id, **over}, now)


def cards_of(t, p):
    """What a player sees of their own hand."""
    hand = t.view_for(p.id, NOW)["hand"]
    return sorted(c["card"] for s in hand["players"] if s["seat"] == p.seat for c in s["cards"])


def got(t, viewer, owner):
    """The cards `viewer` is sent because `owner` shows them."""
    x = next((x for x in t.view_for(viewer.id, NOW)["sweats"] if x["from"] == owner.id and x["to"] == viewer.id), {})
    return sorted(c["card"] for c in x["cards"]) if "cards" in x else None


def salts_of(t, p):
    i = t.hand.seats.index(p.seat)
    return [t.hand._face(c)["salt"] for c, _ in t.hand.held[i]]


def folded(n=4, **over):
    """A hand with one player out. Returns the table, that one, and those still in."""
    t = make(n, **over)
    host(t, "start")
    leo = t._actor()
    move(t, "fold")
    return t, leo, [p for p in t.people.values() if p is not leo]


# --- who may ---

@pytest.mark.parametrize("fields", [{}, {"person": "x"}, {"hand": "x"}, {"person": ["x"], "hand": "x"}, {"person": None, "hand": "x"}, {"person": "x", "hand": 1},
                                    {"person": "x", "hand": "x", "cards": [0]}, {"person": "x", "hand": "x", "from": "y"}, {"person": "x", "hand": "x", "all": True}])
def test_only_a_person_and_the_hand(fields):
    t, _, _ = folded()
    assert code(t.command, t.host, {"type": "sweat", **fields}, NOW) == "invalid"
    assert set(Sweat.model_fields) == {"person", "hand"}  # never whose cards: they are the sender's


def test_only_from_somebody_in_to_somebody_who_folded():
    t, leo, (maya, sam, noor) = folded()
    late = person_at(t, 9)
    before = json.dumps(t.dump())
    assert code(sweat, t, maya, sam) == "illegal"  # still in
    assert code(sweat, t, maya, maya) == "illegal"
    assert code(sweat, t, leo, maya) == "illegal"  # who folded has nothing to show, and cannot ask
    assert code(sweat, t, leo, leo) == "illegal"
    assert code(sweat, t, maya, late) == "illegal"  # not dealt in
    assert code(sweat, t, late, leo) == "illegal"
    assert code(sweat, t, maya, leo, hand="0" * 16) == "stale"
    assert code(sweat, t, maya, leo, person="0" * 16) == "no_person"
    assert json.dumps(t.dump()) == before
    move(t, "fold")
    out = next(p for p in (maya, sam, noor) if t.hand.seats.index(p.seat) in t.hand.folded)
    sweat(t, next(p for p in (maya, sam, noor) if p is not out), leo)
    assert code(sweat, t, out, leo) == "illegal"


def person_at(t, i):
    p = add(t, i)
    t.set_online(p.id, True, NOW)
    return p


def test_the_cards_reach_that_one_person_and_nobody_else():
    t, leo, (maya, sam, noor) = folded()
    late = person_at(t, 9)
    mine, before = cards_of(t, maya), {p.id: t.view_for(p.id, NOW) for p in t.people.values()}
    lines = len(t.log)
    assert sweat(t, maya, leo) == {}
    assert got(t, leo, maya) == mine
    salts = salts_of(t, maya)
    for p in t.people.values():
        view = t.view_for(p.id, NOW)
        told = view.pop("sweats")
        assert [(x["from"], x["to"]) for x in told] == [(maya.id, leo.id)]
        assert [set(x) for x in told] == [{"from", "to", "cards"} if p is leo else {"from", "to"}]
        assert view.pop("log")[lines:] == [{"at": int(NOW * 1000), "text": f"{leo.name} can see {maya.name}'s cards"}]
        old = before[p.id]
        assert view == {k: v for k, v in old.items() if k not in ("sweats", "log")}  # nothing else, not for Leo either: his hand and history hold none of it
        if p not in (leo, maya):
            assert not any(s in json.dumps(t.view_for(p.id, NOW)) for s in salts)
    assert late.id not in t.sweats
    # What a card carries that everybody may see, and nothing more: not whether others see it, no choice, no order.
    [x] = [x for x in t.view_for(leo.id, NOW)["sweats"]]
    assert all(set(c) == {"card", "deck", "i", "salt"} for c in x["cards"])
    assert sweat(t, maya, leo) == {} and len(t.log) == lines + 1  # once is enough
    assert not {"sweat", "sweats"} & set(t.history[-1] if t.history else {})
    events = [e for e in t.events if e["event"] == "sweat"]
    assert [set(e) for e in events] == [{"seq", "at", "event", "number", "person", "to"}]


def test_several_people_one_after_another():
    t, leo, live = folded(5)
    maya = live[0] if t._actor() is not live[0] else live[1]
    sweat(t, maya, leo)
    noor = t._actor()
    if noor is maya:
        move(t, "call")
        noor = t._actor()
    move(t, "fold")
    assert got(t, noor, maya) is None  # each one is a choice of its own
    sam = next(p for p in live if p not in (maya, noor))
    sweat(t, maya, noor), sweat(t, sam, leo)
    assert got(t, noor, maya) == got(t, leo, maya) == cards_of(t, maya) and got(t, leo, sam) == cards_of(t, sam) and got(t, noor, sam) is None
    view = t.view_for(leo.id, NOW)["sweats"]
    assert sum("cards" in x for x in view) == 2 and len(view) == 3


def test_the_host_can_turn_it_off_and_nobody_else_starts_it():
    t, leo, (maya, sam, noor) = folded()
    assert COMMANDS["sweat"][0] == "member"  # the sender's own cards: no role adds anything
    assert t.view_for(leo.id, NOW)["table"]["sweat"] is True
    boss = t.people[t.host]
    other = next(p for p in t.people.values() if p is not boss)
    assert code(t.command, other.id, {"type": "settings", "sweat": False}, NOW) == "forbidden"
    host(t, "settings", sweat=False)
    sweat(t, maya, leo)  # settings change with the next hand
    while t.hand:
        move(t, "fold")
    t.tick(t.next_at)
    leo = t._actor()
    move(t, "fold")
    assert t.view_for(leo.id, NOW)["table"]["sweat"] is False and t.sweats == {}
    assert all(code(sweat, t, p, leo) == "illegal" for p in t.people.values())
    state, hand = json.loads(json.dumps(t.dump()))
    assert Table.load(state, hand, Clock(), NOW).sweat is False
    del state["sweat"], state["sweats"]  # as stored before there was such a thing
    old = Table.load(state, hand, Clock(), NOW)
    assert old.sweat is True and old.sweats == {}


# --- how long ---

def test_a_refusal_is_the_same_for_everybody():
    """`stale` says that the hand is over and nothing else, whoever asks about whomever. Before that every refusal here is `illegal`, also while the board may be run twice."""
    t, leo, (maya, sam, noor) = folded(run_twice="ask")
    old = t.hand_id

    def answers():
        return {code(sweat, t, a, b, hand=old) for a in t.people.values() for b in t.people.values() if not (t.hand and b is leo and a is not leo)}
    while not t.asked:
        q = t.hand.legal()
        if q["raise"]:
            move(t, q["raise"]["kind"], amount=q["raise"]["max"])
        else:
            move(t, "call")
        if not t.asked:
            assert answers() == {"illegal"}
    assert answers() == {"illegal"} and {code(sweat, t, p, leo, hand=old) for p in (maya, sam, noor)} == {"illegal"}  # their hands are open to all
    t.command(sorted(t.asked)[0], {"type": "run_twice", "yes": False}, NOW)
    while t.hand:
        t.tick(t.next_at)
    assert answers() == {"stale"}


@pytest.mark.parametrize("end", ["everybody folds", "showdown", "cancelled"])
def test_it_ends_with_the_hand(end):
    t, leo, (maya, sam, noor) = folded()
    sweat(t, maya, leo)
    salts, old = salts_of(t, maya), t.hand_id
    if end == "cancelled":
        t.void_hand(NOW)
    while t.hand:
        q = t.hand.legal()
        move(t, "fold" if end == "everybody folds" and t._actor() is not maya and q["fold"] else "check" if q["check"] else "call")
    assert t.sweats == {} and t.dump()[0]["sweats"] == {}
    public = json.dumps(t.history)
    for p in t.people.values():
        view = t.view_for(p.id, NOW)
        assert view["sweats"] == []
        if p is not maya:
            assert all((s in json.dumps(view)) == (s in public) for s in salts)  # only what the whole table saw at the end
    if end == "everybody folds":
        assert not any(s in public for s in salts)
    if end == "cancelled":
        host(t, "start")
    else:
        assert code(sweat, t, maya, leo, hand=old) == "stale"
        t.tick(t.next_at)
    assert t.hand and t.hand_id != old and all(t.view_for(p.id, NOW)["sweats"] == [] for p in t.people.values())  # the next one starts closed
    assert code(sweat, t, maya, leo, hand=old) == "stale" and code(sweat, t, maya, leo) == "illegal"


def test_a_fold_of_the_owner_takes_nothing_back_and_adds_nothing():
    t, leo, (maya, *_) = folded(5)
    sweat(t, maya, leo)
    mine = cards_of(t, maya)
    out = []
    while t._actor() is not maya:
        move(t, "raise" if not out and t.hand.legal()["raise"] else "call", **({"amount": t.hand.legal()["raise"]["min"]} if not out and t.hand.legal()["raise"] else {}))
        out.append(1)
    move(t, "fold")
    assert got(t, leo, maya) == mine and next(s for s in t.view_for(leo.id, NOW)["hand"]["players"] if s["seat"] == maya.seat)["cards"] == []
    other = next(p for p in t.people.values() if p not in (maya, leo) and t._actor() is p)
    move(t, "fold")
    assert code(sweat, t, maya, other) == "illegal" and got(t, other, maya) is None
    while t.hand:
        move(t, "fold")
    assert t.view_for(leo.id, NOW)["sweats"] == []


def test_all_in_still_counts_until_the_hands_open():
    t, leo, live = folded(4)
    a = t._actor()
    move(t, "raise", amount=t.hand.legal()["raise"]["max"])
    b = t._actor()
    sweat(t, a, leo)  # all in, and the others still think
    assert got(t, leo, a) == cards_of(t, a) and got(t, b, a) is None
    assert code(sweat, t, a, b) == "illegal"


def test_when_everybody_sees_the_hands_there_is_nothing_to_show():
    t = make(3, run_twice="ask")
    host(t, "start")
    leo = t._actor()
    move(t, "fold")
    maya = t._actor()
    sweat(t, maya, leo)
    move(t, "raise", amount=t.hand.legal()["raise"]["max"])
    sam = t._actor()
    move(t, "call")
    assert t.hand.waiting == "runs"  # run it twice? All hands are open
    assert code(sweat, t, sam, leo) == "illegal"
    assert got(t, leo, maya) == cards_of(t, maya)
    t.command(maya.id, {"type": "run_twice", "yes": True}, NOW)
    t.command(sam.id, {"type": "run_twice", "yes": True}, NOW)
    while t.hand:
        t.tick(t.deadline)
    assert t.view_for(leo.id, NOW)["sweats"] == []


def test_a_roll_that_folds_a_hand_leaves_the_rules_as_they_are():
    t, leo, (maya, sam, noor) = folded(roll="ask")
    sweat(t, maya, leo)
    while t.hand and not t.hand.last_call:
        q = t.hand.legal()
        if t.hand.street == 3 and q["raise"] and q["check"]:
            move(t, "bet", amount=q["raise"]["min"])
        else:
            move(t, "check" if q["check"] else "call")
    p = t._actor()
    t.command(p.id, {"type": "roll_offer", "turn_id": t.turn_id, "call": 5}, NOW)
    assert t.hand is None and all(t.view_for(q.id, NOW)["sweats"] == [] for q in t.people.values())


def test_a_flip_has_nothing_to_show():
    t = make(3)
    flip(t, {0, 1, 2}, amount=50)
    a, b, c = t.people.values()
    assert t.history[-1]["kind"] == "flip" and not t.hand and code(sweat, t, a, b) == "stale"


# --- who is who ---

def test_leaving_and_coming_back_as_somebody_else():
    t, leo, (maya, sam, noor) = folded(4)
    sweat(t, maya, leo)
    token = leo.token
    t.command(leo.id, {"type": "leave"}, NOW)
    assert code(sweat, t, sam, leo) == "no_person"
    t.request(token, parse(SeatRequest, {"name": leo.name + "x", "stack": 1000}), None, NOW)
    host(t, "approve", request=list(t.requests)[-1])
    back = t.person(token)
    assert back.id != leo.id and back.seat != leo.seat  # the same browser, but another person: they get nothing
    view = t.view_for(back.id, NOW)
    assert not any("cards" in x for x in view["sweats"]) and not any(s in json.dumps(view) for s in salts_of(t, maya))
    assert code(sweat, t, maya, back) == "illegal"


def test_the_owner_leaves_or_is_removed():
    for how in ("leave", "kick"):
        t, leo, live = folded(5)
        maya = next(p for p in live if p.id != t.host and p is not t._actor())
        sweat(t, maya, leo)
        mine = cards_of(t, maya)
        t.command(maya.id, {"type": "leave"}, NOW) if how == "leave" else host(t, "kick", person=maya.id)
        assert t.hand and got(t, leo, maya) == mine  # as after a fold: what was shown stays until the end
        while t.hand:
            move(t, "fold")
        assert t.view_for(leo.id, NOW)["sweats"] == []


def test_who_is_put_out_or_ran_out_of_time_in_the_middle():
    """The seat is still in the hand, so what was shown stays, both ways round. Showing is playing: it brings back whom the clock put away."""
    t, leo, live = folded(5)
    maya, noor = [p for p in live if p.id != t.host and p is not t._actor()][:2]
    sweat(t, maya, leo)
    mine = cards_of(t, maya)
    host(t, "put_out", person=maya.id), host(t, "put_out", person=leo.id)
    assert maya.sitting_out and leo.sitting_out and t.hand and got(t, leo, maya) == mine
    noor.sitting_out = noor.timed_out = True
    before = json.dumps(t.dump())
    assert code(sweat, t, noor, maya) == "illegal" and json.dumps(t.dump()) == before  # refused: nothing of it stays
    sweat(t, noor, leo)
    assert not noor.sitting_out and not noor.timed_out and maya.sitting_out and got(t, leo, noor) == cards_of(t, noor)


@pytest.mark.parametrize("game", house.GAMES)
def test_a_round_with_a_bank_is_no_hand_to_show(game):
    t = house_table(4)
    host(t, "start")
    bank, now = open_bank(t, game), NOW
    for p in t.people.values():
        if p is not bank:
            t.command(p.id, {"type": "house_bet", "hand": t.hand_id, "amount": 20, **({"spot": "player"} if game == "baccarat" else {})}, NOW)
    while t.hand:
        for p in t.people.values():
            for q in t.people.values():
                assert code(sweat, t, p, q) == "illegal" and t.view_for(p.id, NOW)["sweats"] == []
        now = max(now, t.next_event(now))
        t.tick(now)
    assert t.sweats == {} and t.house_last


def test_a_new_device_of_the_same_person_keeps_it_and_the_old_one_is_out():
    t, leo, (maya, *_) = folded()
    sweat(t, maya, leo)
    secret, old = t.command(leo.id, {"type": "move"}, NOW)["secret"], leo.token
    t.move_here(secret, digest("phone"), NOW)
    assert t.person(old) is None and t.person(digest("phone")) is leo and got(t, leo, maya) == cards_of(t, maya)
    secret = t.command(maya.id, {"type": "move"}, NOW)["secret"]
    t.move_here(secret, digest("maya's phone"), NOW)
    assert got(t, leo, maya) == cards_of(t, maya)


def test_a_restart_in_the_middle():
    t, leo, (maya, sam, noor) = folded()
    sweat(t, maya, leo)
    again = Table.load(*json.loads(json.dumps(t.dump())), Clock(), NOW + 5)
    for p in t.people.values():
        assert again.view_for(p.id, NOW)["sweats"] == t.view_for(p.id, NOW)["sweats"]
    assert got(again, again.people[leo.id], again.people[maya.id]) == cards_of(t, maya)
    state, _ = json.loads(json.dumps(t.dump()))
    lost = Table.load(state, None, Clock(), NOW)  # the hand could not be read: server.py cancels it
    lost.void_hand(NOW)
    assert lost.sweats == {} and all(lost.view_for(p, NOW)["sweats"] == [] for p in lost.people)


def test_whether_they_may_see_it_is_checked_again_for_every_view(monkeypatch):
    """The list alone opens nothing: even if it were wrong, only somebody who has folded in the live hand is sent cards."""
    t, leo, (maya, sam, noor) = folded()
    late = person_at(t, 9)
    t.sweats = {maya.id: [sam.id, late.id, leo.id, maya.id], leo.id: [maya.id, sam.id]}
    for p in t.people.values():
        assert (got(t, p, maya) is None) == (p is not leo) and got(t, p, leo) is None


# --- draws ---

@pytest.mark.parametrize("opened", [False, True])
def test_after_a_draw_they_see_the_new_cards_and_no_choice_before_it(opened):
    t, leo, _ = folded(4, games=["drawmaha"])
    while t.hand.street < 2 and not t.hand.legal()["draw"]:
        q = t.hand.legal()
        move(t, "check" if q["check"] else "call")
    maya = t._actor()
    sweat(t, maya, leo)
    first = cards_of(t, maya)
    sam = next(p for p in t.people.values() if p not in (leo, maya) and not t.hand.may_show(maya.seat, p.seat))
    if opened:
        move(t, "draw", cards=[1], open=True)
        five = cards_of(t, maya)
        assert len(five) == 5 and got(t, leo, maya) == five  # the open card too, as everybody
        view = t.view_for(leo.id, NOW)
        assert "legal" not in view and view["sweats"][0]["cards"][-1]["card"] == view["hand"]["log"][-1]["card"]["card"]
        move(t, "draw_keep", keep=False)
    else:
        move(t, "draw", cards=[0, 2])
    now = cards_of(t, maya)
    assert now != first and got(t, leo, maya) == now and got(t, sam, maya) is None
    [x] = t.view_for(leo.id, NOW)["sweats"]
    order = [r + s for r in "23456789TJQKA" for s in "cdhs"]
    assert [c["card"] for c in x["cards"]] == sorted(now, key=order.index)  # an order that does not say which are new


# --- whole hands over sockets, with every byte kept ---

GAMES = [(g, i) for i, g in enumerate(READY)] + [("nlhe double", 20), ("drawmaha double", 21), ("sohe double", 22)]


@pytest.mark.parametrize("game, seed", GAMES)
def test_whole_hands_with_shows_in_between_never_leak(tmp_path, monkeypatch, game, seed):
    game, _, double = game.partition(" ")
    ref, rng, tally = Referee(), random.Random(seed), Counter()
    ref.watch(monkeypatch)
    clock = Clock(turn=60, bank=30, between_hands=.4, runout=.03)
    with site(tmp_path / "p.db", clock=clock) as s:
        players = table(s, 5, games=[game], double=bool(double), run_twice="ask")
        stranger = Player(s, "Zed")

        def same():
            return len({json.dumps(neutral(q.state, q.state["you"]["seat"]), sort_keys=True) for q in players}) == 1 \
                and all(x["connected"] for q in players for x in q.state["people"])

        def over(reply, hand):
            """The one other answer: somebody has just wanted the board run once, and with that the hand was over before this page heard of it."""
            assert reply["error"] == "stale"
            wait_for(lambda: (now := players[0].state["hand"])["done"] or now["hand"] != hand["hand"])

        def show():
            """Whoever may shows somebody. Everybody else tries, and is refused."""
            hand = players[0].state["hand"]
            if not hand or hand["done"]:
                return
            seats = {p.state["you"]["seat"]: p for p in players}
            out = [seats[x["seat"]] for x in hand["players"] if x["folded"]]
            live = [seats[x["seat"]] for x in hand["players"] if not x["folded"] and not x["shown"]]
            if out and live and rng.random() < .5:
                a, b = rng.choice(live), rng.choice(out)
                n = len(ref.sweats[hand["hand"]])
                if not (reply := a.send("sweat", person=b.id, hand=hand["hand"])).get("ok"):
                    return over(reply, hand)
                wait_for(lambda: all(any((x["from"], x["to"]) == (a.id, b.id) for x in q.state["sweats"]) for q in players))
                tally["shown"] += len(ref.sweats[hand["hand"]]) - n
                tally["all in"] += next(x["all_in"] for x in hand["players"] if x["person"] == a.id)
                if rng.random() < .2:  # a page is loaded again: the one that sees, or the one that shows
                    p = rng.choice([a, b])
                    p.close()
                    wait_for(lambda: p.closed)
                    p.open()
                    wait_for(same)
                    tally["reload"] += 1
            for a, b in ((x, y) for x in players for y in players):
                if (a in out or b in live) and rng.random() < .06:
                    if (reply := a.send("sweat", person=b.id, hand=hand["hand"]))["error"] != "illegal":
                        return over(reply, hand)
                    tally["refused"] += 1

        def mood():
            show()
            wait_for(same)
            return rng.random() if rng.random() < .5 else .8

        def draw(p):
            if p is None:  # everybody chooses cards, and hands are shown while they choose
                turn = players[0].state["hand"]["turn"]
                for q in [q for q in players if "legal" in q.state]:
                    show()
                    assert q.send("act", hand=q.state["hand"]["hand"], turn=turn, action=(pick := q.state["legal"]["pick"])["do"],
                                  cards=rng.sample(range({"discard": 3, "split": 6}.get(pick["do"], 5)), pick["count"])).get("ok")
                return wait_for(lambda: all(q.state["hand"]["turn"] > turn or q.state["hand"]["done"] for q in players))
            show()
            wait_for(same)
            legal, hand = p.state["legal"], p.state["hand"]
            if legal["draw_keep"]:
                fields = {"action": "draw_keep", "keep": rng.random() < .5}
            else:
                n, first = rng.randrange(6), legal["draw"].get("from", 0)
                fields = {"action": "draw", "cards": rng.sample(range(first, first + 5), n), **({"open": True} if n == 1 and rng.random() < .7 else {})}
                tally["after"] += any(x["from"] == p.id for x in p.state["sweats"])
            assert p.send("act", hand=hand["hand"], turn=hand["turn"], **fields).get("ok")

        players[0].do("start")
        for number in range(14):
            play_hand(ref, players, mood, rng, draw)
            assert all(p.state["sweats"] == [] for p in players)
            done = players[0].state["hand"]
            assert players[1].send("sweat", person=players[2].id, hand=done["hand"])["error"] == "stale"
            stranger.http("GET", f"/api/t/{players[0].code}")
            for p in players[0].state["people"]:
                if p["stack"] < 300:
                    players[0].do("set_stack", person=p["id"], stack=1000)
    assert tally["shown"] > 8 and tally["refused"] > 8 and tally["reload"], tally
    assert not game.startswith("drawma") or tally["after"], tally
    frames = seen = 0
    for p in [*players, stranger]:
        for text in p.got:
            m = json.loads(text)
            if m.get("type") == "state":
                ref.check_frame(text, m["you"]["seat"])
                seen += any("cards" in x for x in m["sweats"])
                frames += 1
            else:
                assert not salts_in(text, ref.salts().keys())
    assert frames > 200 and seen > 8

    # The referee can fail: the cards that one person was sent, put into what another one got.
    sent = {}
    for f in (f for q in players for f in q.states):
        for y in f["sweats"]:
            for c in y.get("cards", ()):
                sent.setdefault((f["hand"]["hand"], f["hand"]["turn"], y["from"], y["to"]), c)
    for spy in players:
        for m in spy.states:
            for x in m["sweats"]:
                if "cards" not in x:
                    leak = sent.get((m["hand"]["hand"], m["hand"]["turn"], x["from"], x["to"]))
                    if leak and x["from"] != spy.id:
                        with pytest.raises(AssertionError, match="one person only"):
                            ref.check_frame(json.dumps(m | {"history": [], "sweats": [{**y, "cards": [leak]} if y is x else y for y in m["sweats"]]}), m["you"]["seat"])
                        return
    raise AssertionError("nothing to plant")


def out_and_in(ps):
    """The first to act folds. Returns them, and those still in."""
    leo = actor(ps)
    act(leo, "fold")
    wait_for(lambda: all(any(x["folded"] for x in p.state["hand"]["players"]) for p in ps))
    return leo, [p for p in ps if p is not leo]


def test_restart_reload_and_takeover_over_sockets(tmp_path):
    db = tmp_path / "p.db"
    with site(db, clock=Clock(turn=600)) as s:
        ps = table(s, 4)
        ps[0].do("start")
        leo, (maya, sam, noor) = out_and_in(ps)
        hand = maya.state["hand"]["hand"]
        maya.do("sweat", person=leo.id, hand=hand)
        cards = leo.wait(lambda st: st["sweats"])["sweats"][0]["cards"]
        assert len(cards) == 2
    with site(db, clock=Clock(turn=600)) as s:  # an update of the server
        for p in ps:
            p.site = s
            p.open()
        assert leo.state["sweats"][0]["cards"] == cards
        phone = Player(s, leo.name)
        assert phone.http("POST", f"/api/t/{leo.code}/move", {"secret": leo.do("move")["secret"]}).status_code == 200
        wait_for(lambda: leo.closed)
        phone.open(leo.code)
        assert phone.state["you"]["id"] == leo.id and phone.state["sweats"][0]["cards"] == cards
        n = len(leo.got)
        act(actor([maya, sam, noor]), "fold")
        phone.wait(lambda st: sum(x["folded"] for x in st["hand"]["players"]) == 2)
        assert len(leo.got) == n and leo.closed == 4001
        for p in (sam, noor):
            assert not any(c["salt"] in "".join(p.got) for c in cards)
        assert not (tmp_path / "gamelog.db").exists() or not any(c["salt"].encode() in f.read_bytes() for f in tmp_path.glob("gamelog.db*") for c in cards)


def test_as_many_as_any_other_small_command(tmp_path):
    with site(tmp_path / "p.db", limits={**FREE, "message": (12, 0)}, clock=Clock(turn=600)) as s:
        ps = table(s, 3)
        ps[0].do("start")
        leo, (maya, _) = out_and_in(ps)
        answers = [maya.send("sweat", person=leo.id, hand=maya.state["hand"]["hand"]).get("error") for _ in range(15)]
        assert answers[0] is None and answers[-1] == "slow_down"
        time_told = [st for st in leo.states if st["sweats"]]
        assert len(time_told) == 1  # asked for again, but there was nothing new to tell


# --- bots ---

def test_a_bot_shows_its_own_cards_now_and_then():
    shown, hands = 0, 600
    for i in range(hands):
        state = {"table": {"practice": True, "sweat": True}, "you": {"id": "b", "seat": 1}, "sweats": [], "people": [{"id": "me", "left": False}, {"id": "b", "bot": True, "left": False}],
                 "hand": {"hand": f"{i:016x}", "done": False, "players": [{"person": "me", "seat": 0, "folded": True, "shown": False}, {"person": "b", "seat": 1, "folded": False, "shown": False}]}}
        to = bots._shows(state)
        assert to in (None, "me") and bots._shows(state) == to
        shown += to is not None
        for change in ({"sweats": [{"from": "b", "to": "me"}]}, {"table": {"practice": True, "sweat": False}}, {"table": {"sweat": True}}):
            assert bots._shows({**state, **change}) is None
    assert 15 < shown < 80


def test_bots_at_a_practice_table(tmp_path, monkeypatch):
    monkeypatch.setattr(bots, "SHOWS", 1)
    with site(tmp_path / "p.db", bot_pace=.01, clock=Clock(turn=60, choose=60)) as s:
        p = Player(s, "Guest")
        p.code = p.http("POST", "/api/practice", {}).json()["code"]
        p.open()
        while not any("cards" in x for x in p.state["sweats"]):
            st = p.state
            if (q := st["choosing"]) and q["yours"]:
                p.send("choose_game", game="nlhe", bomb=False)
            elif st.get("legal"):
                p.send("act", turn_id=st["turn_id"], action="check" if st["legal"]["check"] else "fold")
            time.sleep(.01)
        me = p.id
        assert all(x["to"] == me for x in p.state["sweats"])
