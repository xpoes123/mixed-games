"""The river peel: when it is on offer, that the offer knows only what lies open, that nothing but the card itself is sent before it has turned, and every way it can end."""
import copy
import json
import random
import re

import pytest

import poker.peel as peel
from poker.engine import CARDS, Hand
from poker.games import Stakes
from poker.peel import BIG_POT, GAMES_TO_PEEL, offered, place, rivers, worth_it
from poker.table import Clock, Table
from conftest import enough
from test_chances import all_in as open_hand, endings, open_cards
from test_run_twice_table import play_out, reload
from test_server_helpers import FREE, act, actor, site, table as seated, wait_for
from test_table import NOW, code, host, make, move

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


@pytest.mark.parametrize("game", sorted(GAMES_TO_PEEL - {"auction", "auctionplo", "auctionbacc"}))
def test_the_offer_against_the_engine(game):
    """Every river is really dealt: who gets each part, and whether one hand can win it all and something can still change."""
    rng, seen = random.Random(game), set()
    for n in range(12):
        hand = open_hand(game, "turn", rng, players=2 + n % 3)
        (_, holes, board, log), seats = open_cards(hand.view(None))
        told, scoop, ends = dict(rivers(game, holes, board, peel.refused(log))), False, set()
        for end in endings(hand):
            end.choose_runs(1)
            won = {}
            for w in end.wins:
                won.setdefault(w["half"], set()).add(seats.index(w["seat"]))
            card = end.view(None)["board"][-1]["card"]
            parts = told.pop(card)
            assert {frozenset(x) for x in won.values()} == set(parts), (game, card)
            scoop |= len(set().union(*won.values())) == 1
            ends.add(tuple(sorted((str(k), tuple(sorted(v))) for k, v in won.items())))
        assert not told
        want = scoop and len({p for p in rivers_of(game, holes, board, log)}) > 1
        assert worth_it(game, holes, board, peel.refused(log)) == want
        seen.add(want)
    enough(True in seen, seen)


def rivers_of(game, holes, board, log):
    return [parts for _, parts in rivers(game, holes, board, peel.refused(log))]


def test_nothing_to_peel_for():
    assert not worth_it("nlhe", [["As", "Ad"], ["2h", "3d"]], ["Ah", "Ac", "Kh", "9s"])  # decided
    assert worth_it("nlhe", [["As", "Ad"], ["Kh", "Qh"]], ["2h", "7h", "9c", "3s"])
    assert not worth_it("omahabac", [["As", "Ad", "9c", "Tc", "Jd"], ["2h", "3d", "9d", "Td", "Js"]], ["Ah", "Ac", "Kh", "Ks"])  # one has the quads, and what is left over is the same nine points in every hand


def ready(game="nlhe", n=2, wants=True, tries=400, **over):
    """A table on which everybody is all in, hands open, and the river waits for somebody to peel it (or, with wants=False, the hand just went on)."""
    for _ in range(tries):
        t = make(n, **{"games": [game], "run_twice": "off", "peel": "big", **over})
        host(t, "start")
        while t.hand and not t.hand.waiting:
            legal = t.hand.legal()
            street = t.hand.view(None)["street"]
            if (r := legal.get("raise")) and street == "turn":
                move(t, r["kind"], amount=r["max"])
            else:
                move(t, "call" if legal["call"] else "check")
        if bool(t.peeling) == wants:
            return t
    raise AssertionError("never happened")


def see(t, p, now=NOW):
    return json.loads(json.dumps(t.view_for(p.id, now)))


def cards(x):
    return re.findall(r'"card": "(\w\w)"', json.dumps(x))


def test_offered_taken_turned():
    t = ready()
    a, b = t.people.values()
    nxt, stacks = t.hand.next_card(), sum(p.stack for p in t.people.values())
    river = nxt["card"]
    for p in (a, b):
        v = see(t, p)
        assert v["peel"] == {"by": None, "deadline": int(t.deadline * 1000)} and not v["hand"]["done"] and len(v["hand"]["board"]) == 4
        assert f'"{river}"' not in json.dumps(v) and nxt["salt"] not in json.dumps(v) and river not in cards(v)  # in quotes: "7d" alone is in many a seal
        assert not v["hand"]["wins"] and v["turn_id"] is None
    assert code(t.command, a.id, {"type": "peel_turn", "hand": t.hand_id}, NOW) == "stale"
    t.command(b.id, {"type": "peel", "hand": t.hand_id}, NOW + 1)
    assert code(t.command, a.id, {"type": "peel", "hand": t.hand_id}, NOW + 1) == "stale"  # the first one has it
    for p in (a, b):
        v = see(t, p, NOW + 1)
        assert v["peel"]["by"] == b.id and v["peel"]["card"]["card"] == river and v["peel"]["deadline"] == int((NOW + 9) * 1000)
        rest = {k: x for k, x in v.items() if k != "peel"}  # what came of it is nowhere, and the card is only there
        assert river not in cards(rest) and not v["hand"]["wins"] and not v["hand"]["done"] and len(v["hand"]["board"]) == 4 and not v["history"] and v["shown"] == {}
        assert [x["stack"] for x in v["people"]] == [0, 0]
        assert v["log"][-1]["text"] == f"{b.name} peels the river"
    assert code(t.command, a.id, {"type": "peel_turn", "hand": t.hand_id}, NOW + 2) == "stale"
    t.command(b.id, {"type": "peel_turn", "hand": t.hand_id}, NOW + 2)
    v = see(t, a, NOW + 2)
    assert not t.hand and v["peel"] is None and v["hand"]["done"] and v["hand"]["board"][-1]["card"] == river and v["hand"]["wins"]
    assert sum(p.stack for p in t.people.values()) == stacks


def test_it_turns_by_itself():
    t = ready()
    p = next(iter(t.people.values()))
    t.command(p.id, {"type": "peel", "hand": t.hand_id}, NOW)
    t.tick(NOW + 7.9)
    assert t.hand
    t.tick(NOW + 8)
    assert not t.hand and t.history


def test_nobody_presses_and_nobody_waits_longer():
    """The next hand comes as late as it would without any of this: what the page waits before a river is the time in which it stands on offer."""
    t = ready()
    came = t.deadline
    t.tick(came)
    assert not t.hand
    held = t.own_until - NOW
    view = {**t.history[-1], "log": t.own[next(iter(t.own))]["log"], "game": "nlhe"}
    told = max(i for i, e in enumerate(view["log"]) if e["type"] in ("call", "raise"))
    from poker.table import LONG, REST, _show_time
    show = _show_time(view, told)
    assert held == pytest.approx(show + min(REST[2], max(REST[1], LONG - show)), abs=.6)


@pytest.mark.parametrize("how", ["leave", "offline"])
def test_who_goes_lets_go_of_it(how):
    t = ready(n=3)
    p = t.people[t.dealt[t.hand.seats[0]]]
    t.command(p.id, {"type": "peel", "hand": t.hand_id}, NOW)
    if how == "leave":
        t.command(p.id, {"type": "leave"}, NOW + 1)
    else:
        t.set_online(p.id, False, NOW + 1)
        assert t.next_event(NOW + 1) <= NOW + 1
        t.tick(NOW + 1)
    assert not t.hand and t.history[-1]["wins"]


def test_a_restart_in_the_middle():
    t = ready()
    was = t.hand.next_card()["card"]
    t = reload(t)
    assert t.peeling["by"] is None and t.hand.waiting == "river"
    p = next(iter(t.people.values()))
    t.command(p.id, {"type": "peel", "hand": t.hand_id}, NOW)
    t = reload(t)
    assert see(t, p)["peel"]["card"]["card"] == was
    play_out(t)
    assert t.history[-1]["board"][-1]["card"] == was
    state, hand = json.loads(json.dumps(t.dump()))
    del state["peel"], state["peeling"]  # a table of before
    assert Table.load(state, hand, Clock(), NOW).peel == "big"


def test_who_may():
    t = ready(n=3)
    t.hand.folded.add(t.hand.seats.index(1))  # as if
    out = t.people[t.dealt[1]]
    t.hand.view = (lambda f: lambda s: {**(v := f(s)), "players": [{**x, "folded": x["folded"] or x["seat"] == 1} for x in v["players"]]})(t.hand.view)
    assert code(t.command, out.id, {"type": "peel", "hand": t.hand_id}, NOW) == "forbidden"
    assert code(t.command, t.host, {"type": "peel", "hand": "0" * 16}, NOW) == "stale"
    assert code(t.command, t.host, {"type": "peel", "hand": t.hand_id, "at": [0, 0, 0, 0]}, NOW) == "invalid"


def test_the_switch_and_the_size_of_the_pot():
    assert BIG_POT == 60
    for setting, stack, want in (("off", 1000, False), ("big", 290, False), ("any", 290, True), ("big", 310, True)):
        t = make(2, games=["nlhe"], run_twice="off", stack=stack, peel=setting)
        assert t.view_for(t.host, NOW)["table"]["peel"] == setting
        view = {"game": "nlhe", "board": [{"card": c} for c in ("2h", "7h", "9c", "3s")], "log": [], "pots": [{"amount": 2 * stack, "seats": [0, 1]}],
                "players": [{"seat": 0, "folded": False, "cards": [{"card": "As"}, {"card": "Ad"}]}, {"seat": 1, "folded": False, "cards": [{"card": "Kh"}, {"card": "Qh"}]}]}
        assert offered(view, setting, 10) is want
    host(t, "settings", peel="off")
    assert t.peel == "off" and code(t.command, t.host, {"type": "settings", "peel": "always"}, NOW) == "invalid"
    side = {**view, "pots": [{"amount": 10, "seats": [0, 1]}, {"amount": 5000, "seats": [1]}]}
    assert not offered(side, "big", 10)  # what nobody can win from anybody does not make a pot big


@pytest.mark.parametrize("over", [{"double": True}, {"games": ["sohe"]}, {"games": ["tictac"]}, {"games": ["tesseract"]}, {"games": ["sodraw"]}, {"games": ["tictacbacc"]}])
def test_only_with_one_river(over):
    for _ in range(12):
        t = make(2, **{"games": ["plo"], "run_twice": "off", "peel": "any", **over})
        host(t, "start")
        assert not t.hand or not t.hand.hold


def test_run_twice_has_no_peel_and_once_has():
    seen = set()
    for i in range(200):
        t = make(2, games=["nlhe"], run_twice="ask", peel="big")
        host(t, "start")
        while t.hand and not t.hand.waiting:
            legal = t.hand.legal()
            move(t, legal["raise"]["kind"], amount=legal["raise"]["max"]) if legal["raise"] and t.hand.view(None)["street"] == "turn" else move(t, "call" if legal["call"] else "check")
        assert t.hand.waiting == "runs" and t.peeling is None
        for pid in list(t.asked):
            if t.asked:
                t.command(pid, {"type": "run_twice", "yes": bool(i % 2)}, NOW)
        if i % 2:
            assert t.peeling is None and t.hand.waiting == "deal"
            play_out(t)
        seen.add((i % 2, bool(t.peeling)))
    assert seen == {(0, True), (0, False), (1, False)}


@pytest.mark.parametrize("game", sorted(GAMES_TO_PEEL - {"auction", "auctionplo", "auctionbacc", "pass49"}))
def test_the_offer_is_no_tell(game):
    """Swap the cards nobody can see, the river among them and folded ones: the offer stays, or stays away. And no code that decides it is given the hand."""
    rng, both = random.Random(game + "tell"), set()
    for n in range(80):
        if n >= 8 and True in both:  # the cards are not from the seed
            break
        hand = open_hand(game, "turn", rng, players=4)
        same = {offered(o.view(None), "any", 10) for o in [hand, *endings(hand, 6, rng)]}
        assert len(same) == 1
        both |= same
    enough(True in both, both)


def test_the_time_is_no_tell_either():
    """The offer stands as long whatever the river is."""
    t = ready()
    dump, ends = t.hand.dump(), set()
    seen = set(cards(t.hand.view(None)))
    closed = [c for c in CARDS if c not in seen]
    for c in closed[:12]:
        d = copy.deepcopy(dump)
        deck = d["decks"][0]["cards"]
        i, j = t.hand.left[0], deck.index(c)
        deck[i], deck[j] = deck[j], deck[i]
        t.hand, t.peeling = Hand.load(d), None
        assert t._peel_offer(NOW)
        ends.add(t.deadline)
    assert len(ends) == 1


def test_where_it_is_bent():
    assert place([0, 500, 300, 500]) == [0, 500, 300, 500] and place([1000, 1000, -850, 1850])
    for bad in (None, [], [0, 0, 0], [500, 500, 0, 0], [0, 0, 0, 1851], [0, 0, -851, 0], [0, 0, 0, .5], [0, 0, 0, True], [0, 0, 0, "1"], [-1, 0, 0, 0], {"a": 1}, [0, 0, 0, 0, 0]):
        assert place(bad) is None


def test_the_hold_survives_a_dump_and_adds_nothing_without():
    h = Hand.new("h", "nlhe", [(0, 1000), (1, 1000)], 0, Stakes())
    assert "hold" not in h.dump() and not h.hold


def to_the_river(ps):
    """Checks to the turn, and everybody all in there."""
    ps[0].do("start")

    def ready():
        return "peel" if all(p.state["peel"] for p in ps) else next((p for p in ps if "legal" in p.state and p.state["legal"]
                                                                       and len({(q.state["hand"] or {}).get("turn") for q in ps}) == 1), None)
    while (who := wait_for(ready)) != "peel":
        h, legal = who.state["hand"], who.state["legal"]
        if legal["raise"] and h["street"] == "turn":
            act(who, legal["raise"]["kind"], amount=legal["raise"]["max"])
        else:
            act(who, "call" if legal["call"] else "check")
        wait_for(lambda: who.state["hand"]["turn"] != h["turn"] or who.state["peel"])
    return ps[0].state["hand"]["hand"]


def bend(p, hand, at):
    p.ws.send(json.dumps({"type": "peel_at", "hand": hand, "at": at}))


def test_everybody_sees_it_bend(tmp_path, monkeypatch):
    """Three browsers and a real server: the positions go to the others only, from the one who peels only, and are not stored."""
    monkeypatch.setattr(peel, "worth_it", lambda *a: True)
    with site(tmp_path / "p.db", limits={**FREE, "peel_at": (6, 0)}) as s:
        ps = seated(s, 3, games=["nlhe"], peel="any")
        hand, room = to_the_river(ps), s.room(ps[0].code)
        bend(ps[1], hand, [0, 500, 300, 500])  # nobody peels it yet
        ps[1].do("peel", hand=hand)
        version = ps[0].state["version"]
        bend(ps[0], hand, [0, 500, 300, 500])  # not theirs
        for at in ([0, 500, 300, 500], [0, 500, 300, "x"], [0, 500, 9000, 500], [0, 500, 400, 510]):
            bend(ps[1], hand, at)
        wait_for(lambda: all(len(ps[i].bends) == 2 for i in (0, 2)))
        assert ps[0].bends == ps[2].bends == [{"type": "peel_at", "hand": hand, "at": x} for x in ([0, 500, 300, 500], [0, 500, 400, 510])] and not ps[1].bends
        for _ in range(20):
            bend(ps[1], hand, [0, 500, 310, 500])  # too many
        ps[0].do("chat", text="slowly")  # comes after them
        assert len(ps[0].bends) < 7 and not ps[1].closed
        assert "peel_at" not in json.dumps(room.table.dump()) and "500, 310" not in json.dumps(room.table.dump()[0])
        assert version <= ps[0].state["version"]
        ps[1].do("peel_turn", hand=hand)
        wait_for(lambda: all(p.state["hand"]["done"] for p in ps))


def test_who_comes_back_in_the_middle_is_told_no_result(tmp_path, monkeypatch):
    monkeypatch.setattr(peel, "worth_it", lambda *a: True)
    with site(tmp_path / "p.db", limits=FREE) as s:
        ps = seated(s, 2, games=["nlhe"], peel="any")
        hand = to_the_river(ps)
        ps[0].do("peel", hand=hand)
        n = len(ps[1].states)
        ps[1].open()
        v = ps[1].states[n]
        assert v["peel"]["by"] == ps[0].id and v["peel"]["card"]["card"] and not v["hand"]["done"] and not v["hand"]["wins"] and len(v["hand"]["board"]) == 4


def test_a_river_of_auction_drawmabacc_worked_out_by_hand():
    """On paper, with the 3h as the river. Omaha: a flush with 9h Th, against nines and threes, and eights and threes. Draw: K Q 9 against K T 9 and queen high.
    Baccarat with what Omaha leaves: 6 7 K is 3, 5 6 Q is 1, 4 5 6 is 5."""
    holes = [x.split() for x in ("6s 7d 9h Th Kc", "5c 6h 9c Qc Kd", "4s 5s 6d 8s Qh")]
    assert dict(rivers("auctionbacc", holes, "8h 2h 9d 3c".split()))["3h"] == ({0}, {1}, {2})
