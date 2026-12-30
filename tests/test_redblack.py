"""Red or black: a pick before the flop, told to everybody at once, paid when the hand is over from the stack and then the bankroll."""
import json
import random

import pytest

from poker.games import SINGLES
from poker.redblack import flop_colour, one_flop
from poker.table import Clock, Table
from poker.watch import Watcher
from test_flip_roll import flip, reload, send, view
from test_table import NOW, all_pass, code, host, make, move, person, through

ON = {"red_black": True}


def table(n=3, start=True, **over):
    t = make(n, **{**ON, **over})
    if start:
        host(t, "start")
    return t


def pick(t, i, colour="red", now=NOW):
    return send(t, person(t, i), "red_black", now, hand=t.hand_id, colour=colour)


def on(t, now=NOW):
    """One step further, without a bet."""
    if t.passing:
        return all_pass(t, now)
    if not t._actor():
        return t.tick(max(now, t.deadline))
    legal = t.hand.legal()
    move(t, "draw" if legal["draw"] else "draw_keep" if legal["draw_keep"] else "check" if legal["check"] else "call", now, **({"cards": []} if legal["draw"] else {"keep": True} if legal["draw_keep"] else {}))


def to_flop(t):
    while t.hand and flop_colour(t.hand.view(None)) is None:
        on(t)
    return flop_colour(t.hand.view(None) if t.hand else t.history[-1])


def to_end(t):
    while t.hand:
        on(t)


def nets(t):
    """What the picks alone moved: {name: chips}."""
    out = {}
    for x in t.history[-1]["pays"]:
        if x["kind"] == "colour":
            for m in x["moves"]:
                for seat, n in ((m["from"], -m["amount"]), (m["to"], m["amount"])):
                    name = next(p.name for p in t.people.values() if p.seat == seat)
                    out[name] = out.get(name, 0) + n
    return out


def flop_of(t, monkeypatch, colour):
    """From here on the flop counts as this colour, whatever comes."""
    monkeypatch.setattr("poker.redblack.flop_colour", lambda v: flop_colour(v) and colour)


def picked(game, **how):
    """A hand that the button chose."""
    t = table(3, games=[game, "plo5"], choice="hand", bomb=3, double=True)
    now = NOW
    while not t.hand:
        if t.choosing:
            t.command(t.choosing["person"], {"type": "pick_game", "game": game, **how}, now)
        now = max(now, t.next_event(now) or now)
        t.tick(now)
    return t


def ledger_sum(t):
    return sum(x["net"] for x in t._ledger())


# --- sums ---

@pytest.mark.parametrize("board, colour", [("Ah Kd 2s", "red"), ("Ah Ks 2c", "black"), ("Ah Kh 2h", "red"), ("As Kc 2c 3h 4h", "black"), ("Ah Kd", None), ("", None)])
def test_the_colour_of_a_flop(board, colour):
    cards = [{"card": c} for c in board.split()]
    assert flop_colour({"board": cards}) == colour == flop_colour({"board": [], "boards": [cards, [{"card": "2s"}] * 3]})


@pytest.mark.parametrize("red, black, amount, want", [
    ((0, 1), (2,), 10, {"P0": 5, "P1": 5, "P2": -10}),
    ((0,), (1, 2), 10, {"P0": 20, "P1": -10, "P2": -10}),
    ((0, 1, 2), (3, 4), 7, {"P1": 5, "P2": 5, "P0": 4, "P3": -7, "P4": -7}),  # 14 for three: P1 and P2 sit left of the button, P0 has it
    ((0, 1, 2, 3), (4,), 2, {"P1": 1, "P2": 1, "P4": -2}),
    ((0, 1), (), 10, {}), ((), (2,), 10, {}), ((), (), 10, {})])
def test_who_is_right_shares_what_the_others_pay(monkeypatch, red, black, amount, want):
    t = table(5, red_black_amount=amount)
    assert t.hand.button == person(t, 0).seat
    before = {p.name: p.stack for p in t.people.values()}
    for i in red:
        pick(t, i)
    for i in black:
        pick(t, i, "black")
    flop_of(t, monkeypatch, "red")
    to_end(t)
    assert nets(t) == want and len([x for x in t.history[-1]["pays"] if x["kind"] == "colour"]) == bool(want)
    pot = {p.name: p.stack - before[p.name] - want.get(p.name, 0) for p in t.people.values()}
    assert sum(pot.values()) == 0 and all(n >= -10 for n in pot.values())  # the pot was only what they called
    assert not t.colours and ledger_sum(t) == 0


def test_what_a_pick_costs_goes_with_the_blinds_unless_the_host_says():
    t = table()
    assert view(t)["table"]["red_black_amount"] == 10 and view(t)["you"]["red_black"] == {"amount": 10, "pick": None, "flop": None}
    host(t, "settings", stakes={"small_blind": 10, "big_blind": 25})
    assert view(t)["table"]["red_black_amount"] == 10  # what was picked for stays until the hand is over
    pick(t, 0), pick(t, 1, "black")
    to_end(t)
    assert sorted(nets(t).values()) == [-10, 10]
    assert view(t)["table"]["red_black_amount"] == 25
    host(t, "settings", red_black_amount=40)
    assert view(t)["table"]["red_black_amount"] == 40


def test_with_cents_the_amount_stays_what_it_was():
    t = make(1, **ON, red_black_amount=7)
    host(t, "settings", cents=True, stakes={"small_blind": 500, "big_blind": 1000})
    assert t.red_black_amount == 700 == view(t)["table"]["red_black_amount"]
    host(t, "settings", red_black_amount=0)
    assert view(t)["table"]["red_black_amount"] == 1000


def test_the_words_in_the_log(monkeypatch):
    t = table(4, red_black_amount=5)
    for i, colour in enumerate(["black", "red", "black", "red"]):
        pick(t, i, colour)
    flop_of(t, monkeypatch, "black")
    to_end(t)
    assert [x["text"] for x in t.log if "flop" in x["text"]] == ["Black flop: P2 and P0 win 5 each"]


# --- when ---

def test_once_a_hand_out_of_turn_and_only_before_the_flop():
    t = table()
    other = next(i for i in range(3) if person(t, i) is not t._actor())
    turn, clock = t.turn_id, t.deadline
    pick(t, other)
    assert (t.turn_id, t.deadline) == (turn, clock) and view(t, person(t, other))["you"]["red_black"]["pick"] == "red"
    assert code(pick, t, other) == code(pick, t, other, "black") == "illegal"
    assert code(send, t, person(t, 0), "red_black", hand="x", colour="red") == "stale"
    for bad in ({"colour": "green"}, {}, {"colour": "red", "amount": 5}):
        assert code(send, t, person(t, 0), "red_black", hand=t.hand_id, **bad) == "invalid"
    to_flop(t)
    late = next(i for i in range(3) if i != other)
    assert code(pick, t, late) == "illegal" and view(t, person(t, late))["you"]["red_black"] is None
    to_end(t)
    assert code(pick, t, late) == "stale" and view(t, person(t, other))["you"]["red_black"] is None
    t.tick(t.next_at)
    assert view(t, person(t, other))["you"]["red_black"]["pick"] is None


def test_folding_keeps_the_pick_and_ends_the_chance_of_one(monkeypatch):
    t = table(4)
    a = t._actor()
    send(t, a, "red_black", hand=t.hand_id, colour="red")
    move(t, "fold")
    b = t._actor()
    move(t, "fold")
    assert code(send, t, b, "red_black", hand=t.hand_id, colour="red") == "illegal" and view(t, b)["you"]["red_black"] is None
    c = t._actor()
    send(t, c, "red_black", hand=t.hand_id, colour="black")
    flop_of(t, monkeypatch, "red")
    to_end(t)
    assert nets(t) == {a.name: 10, c.name: -10}


def test_no_flop_nobody_pays():
    t = table()
    pick(t, 0), pick(t, 1, "black")
    move(t, "fold"), move(t, "fold")
    assert not t.hand and not t.history[-1]["pays"] and not t.colours and ledger_sum(t) == 0


def test_not_once_the_cards_lie_open(monkeypatch):
    """Everybody all in: who picks then would know cards that who picked before did not."""
    t = table(3, run_twice="ask")
    pick(t, 0), pick(t, 1, "black")
    move(t, "all_in" if t.hand.legal().get("all_in") else "raise", amount=t.hand.legal()["raise"]["max"])
    move(t, "call"), move(t, "call")
    assert t.asked and code(pick, t, 2) == "illegal" and view(t, person(t, 2))["you"]["red_black"] is None
    for pid in list(t.asked):
        t.command(pid, {"type": "run_twice", "yes": True}, NOW)
    now = NOW
    while t.hand:
        now = max(now, t.deadline)
        t.tick(now)
    h = t.history[-1]
    first, second = (flop_colour({"board": b}) for b in h["boards"])
    assert h["pays"][0]["colour"] == first # run twice: the first flop
    assert ledger_sum(t) == 0


def test_two_boards_count_the_first():
    seen = set()
    for _ in range(30):
        t = picked("nlhe", double=True)
        pick(t, 0), pick(t, 1, "black")
        to_end(t)
        h = t.history[-1]
        first, second = (flop_colour({"board": b}) for b in h["boards"])
        assert h["pays"][0]["colour"] == first
        seen.add(first == second)
    assert seen == {True, False}


@pytest.mark.parametrize("game", SINGLES)
def test_only_where_the_flop_is_three_cards(game):
    t = table(3, games=[game])
    can = game not in ("tictac", "tictacbacc", "tesseract", "crayfish")
    assert one_flop(game) == can == (view(t)["you"]["red_black"] is not None)
    if not can:
        assert code(pick, t, 0) == "illegal"
        return
    pick(t, 0), pick(t, 1, "black")
    through(t)
    colour = to_flop(t)
    assert view(t)["red_black"]["colour"] == colour and view(t)["hand"]["street"] != "preflop"
    to_end(t)
    assert nets(t) == {"P0": 10 if colour == "red" else -10, "P1": 10 if colour == "black" else -10}


def test_a_bomb_pot_only_with_a_moment_before_the_flop():
    for game, can in (("nlhe", False), ("plo", False), ("pass49", True), ("auction", True)):
        t = picked(game, bomb=True)
        assert t.hand.view(None)["bomb"] and (view(t)["you"]["red_black"] is not None) == can, game
        if not can:
            assert code(pick, t, 0) == "illegal"


def test_not_in_a_flip():
    t = make(3, games=["crayfish"], **ON)  # its flips wait for dice, so there is time
    host(t, "flip_start", amount=50)
    t.tick(NOW)
    for i in range(3):
        send(t, person(t, i), "flip_join", yes=True)
    t.hand or t.tick(NOW)
    assert t.hand.flip and view(t)["you"]["red_black"] is None and code(pick, t, 0) == "illegal"
    t = make(3, **ON)
    flip(t, {0, 1, 2})
    assert t.history[-1]["kind"] == "flip" and not t.history[-1]["pays"]


# --- money ---

def test_a_loser_without_chips_pays_from_the_bankroll(monkeypatch):
    t = table(3, red_black_amount=300)
    pick(t, 0), pick(t, 1, "black"), pick(t, 2, "black")
    flop_of(t, monkeypatch, "red")
    while person(t, 1) is not t._actor():
        move(t, "call")
    move(t, "raise", amount=t.hand.legal()["raise"]["max"])
    while t.hand:
        t.tick(t.deadline) if not t._actor() else move(t, "call")
    pay = next(x for x in t.history[-1]["pays"] if x["kind"] == "colour")
    lost = [i for i in (1, 2) if person(t, i).bought_in > 1000]
    assert ledger_sum(t) == 0 and nets(t) == {"P0": 600, "P1": -300, "P2": -300}
    assert {x["name"]: x["amount"] for x in pay.get("bankroll", [])} == {f"P{i}": person(t, i).bought_in - 1000 for i in lost}


def test_nobody_can_pick_past_their_own_limit():
    t = table(3)
    a, b = person(t, 0), person(t, 1)
    send(t, a, "bankroll", limit=1009)
    assert view(t, a)["you"]["red_black"] is None and code(pick, t, 0) == "illegal"
    send(t, a, "bankroll", limit=1010)
    pick(t, 0)
    assert code(send, t, a, "bankroll", limit=1005) == "limit_in_play" and t._surely(a) == 0
    send(t, b, "bankroll", limit=1005)
    assert a.limit == 1010 and b.limit == 1005
    to_end(t)
    send(t, a, "bankroll", limit=1005)


def test_who_leaves_still_pays_and_is_paid(monkeypatch):
    for i, j in ((0, 1), (1, 0)):
        t = table(4)
        pick(t, i), pick(t, j, "black")
        gone = person(t, 0)
        send(t, gone, "leave")
        with monkeypatch.context() as m:
            flop_of(t, m, "red")
            to_end(t)
        line = next(x for x in t._ledger() if x["person"] == gone.id)
        assert line["left"] and line["net"] >= 10 - 10 * (i == 0) if i == 0 else line["net"] <= -10
        assert ledger_sum(t) == 0


def test_a_cancelled_hand_gives_it_back():
    for flop in (False, True):
        t = table()
        pick(t, 0), pick(t, 1, "black")
        if flop:
            to_flop(t)
        t.void_hand(NOW)
        assert not t.colours and all(p.stack == 1000 for p in t.people.values())


# --- who knows what ---

def told(t):
    """All that every other person is sent, and who watches. A state that is the same is not sent at all: Server._tell."""
    return {pid: json.dumps(t.state_for(pid, NOW)) for pid in [*t.people, *t.watchers]}


def seen(t, i, colour, amount=10):
    return {"person": person(t, i).id, "name": person(t, i).name, "colour": colour, "amount": amount}


@pytest.mark.parametrize("game", ["nlhe", "pass49", "auction"])
def test_everybody_learns_who_which_colour_and_for_how_much_and_nothing_else(game):
    t = table(4, games=[game])
    t.watchers["w"] = Watcher("w", "Wes", "tok")
    want, clock = [], (t.turn_id, t.deadline, t.next_event(NOW))
    for i, colour in ((0, "red"), (2, "black"), (3, "red")):
        me, before, events, log = person(t, i).id, told(t), len(t.events), len(t.log)
        send(t, person(t, i), "red_black", hand=t.hand_id, colour=colour)
        want.append(seen(t, i, colour))
        for pid, text in told(t).items():
            a, b = json.loads(before[pid]), json.loads(text)
            assert a.pop("red_black_picks") == want[:-1] and b.pop("red_black_picks") == want
            assert b["log"].pop()["text"] == f"P{i} bets {colour.capitalize()}, 10"
            a["log"], b["log"] = a["log"][-len(b["log"]):], b["log"]
            if pid == me:
                assert a["you"].pop("red_black") == {"amount": 10, "pick": None, "flop": None} and b["you"].pop("red_black") == {"amount": 10, "pick": colour, "flop": None}
            assert a == b
        assert len(t.log) == log + 1 and [{k: v for k, v in e.items() if k not in ("seq", "at")} for e in t.events[events:]] == [{"event": "red_black", "number": 1, "person": me, "colour": colour, "amount": 10}]
    assert (t.turn_id, t.deadline, t.next_event(NOW)) == clock


def test_the_picks_go_with_the_flop():
    t = table(4)
    pick(t, 0), pick(t, 1, "black")
    move(t, "fold")
    assert t.public_view(NOW)["red_black_picks"] == [seen(t, 0, "red"), seen(t, 1, "black")]  # folded or not
    to_flop(t)
    assert t.public_view(NOW)["red_black_picks"] == []
    to_end(t)
    assert t.public_view(NOW)["red_black_picks"] == []


def test_whether_somebody_may_pick_is_told_to_them_alone():
    """Their own limit does not let them: nobody else gets a word of it, also not when they try."""
    t = table()
    a = person(t, 0)
    before = {pid: x for pid, x in told(t).items() if pid != a.id}
    a.limit = a.bought_in + 9
    assert code(pick, t, 0) == "illegal" and view(t, a)["you"]["red_black"] is None
    assert {pid: x for pid, x in told(t).items() if pid != a.id} == before


def test_who_is_away_does_not_come_back_by_a_pick():
    t = table(4)
    p = next(x for x in t.people.values() if x is not t._actor())
    p.sitting_out = p.timed_out = True
    send(t, p, "red_black", hand=t.hand_id, colour="red")
    assert t.colours and p.sitting_out and p.timed_out


def test_after_the_flop_the_winners_are_told_and_who_pays_only_when_they_do(monkeypatch):
    t = table(4)
    pick(t, 0), pick(t, 1), pick(t, 2, "black")
    flop_of(t, monkeypatch, "red")
    to_flop(t)
    said = t.public_view(NOW)["red_black"]
    assert said == {"colour": "red", "wins": [{"person": person(t, i).id, "name": f"P{i}", "amount": 5} for i in (1, 0)]}
    assert all(view(t, p)["red_black"] == said for p in t.people.values())
    assert view(t, person(t, 2))["you"]["red_black"] == {"amount": 10, "pick": "black", "flop": "red"} and view(t, person(t, 3))["you"]["red_black"] is None
    to_end(t)
    assert view(t)["red_black"] is None and view(t)["pays"][0]["wins"] == said["wins"]


def test_what_goes_back_is_said_only_to_whose_it_is():
    t = table(4)
    pick(t, 1), pick(t, 2)
    colour = to_flop(t)
    assert t.public_view(NOW)["red_black"] is None and [bool(view(t, person(t, i))["you"]["red_black"]) for i in range(4)] == [False, True, True, False]
    assert view(t, person(t, 1))["you"]["red_black"] == {"amount": 10, "pick": "red", "flop": colour}
    to_end(t)
    assert not t.history[-1]["pays"] and "flop" not in json.dumps(t.log)


# --- on and off, stored ---

def test_only_where_the_host_wants_it():
    t = table(3, red_black=False)
    assert view(t)["you"]["red_black"] is None and view(t)["table"]["red_black"] is False and code(pick, t, 0) == "illegal"
    host(t, "settings", red_black=True)
    assert code(pick, t, 0) == "illegal" and view(t)["news"]["will"] == {"red_black": True}  # from the next hand
    to_end(t)
    t.tick(t.next_at)
    pick(t, 0), pick(t, 1, "black")
    host(t, "settings", red_black=False)
    to_end(t)
    assert sorted(nets(t).values()) == [-10, 10]  # this hand still counts
    assert code(send, t, person(t, 1), "settings", red_black=True) == "forbidden"


@pytest.mark.parametrize("flop", [False, True])
def test_a_restart_in_between(flop):
    t = table()
    pick(t, 0), pick(t, 1, "black")
    if flop:
        to_flop(t)
    again = reload(t)
    assert again.colours == t.colours and all(again.state_for(p, NOW)[k] == t.state_for(p, NOW)[k] for p in t.people for k in ("you", "red_black", "red_black_picks"))
    to_end(again)
    assert sorted(nets(again).values()) == [-10, 10] and ledger_sum(again) == 0


def test_a_table_from_before_has_it_off():
    t = table()
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("red_black", "red_black_amount", "colours"):
        del state[k]
    old = Table.load(state, hand, Clock(), NOW)
    assert old.red_black is False and view(old)["you"]["red_black"] is None and code(pick, old, 0) == "illegal"


@pytest.mark.parametrize("seed", range(6))
def test_whatever_happens_it_adds_up(seed):
    rng, paid = random.Random(seed), 0
    t = table(6, games=["nlhe", "plo", "pineapple", "pass49", "sohe", "drawmaha"], rotate_every=1, double=seed % 2 == 0, run_twice="ask", red_black_amount=rng.choice([0, 3, 250]), bounty_card=20, side="squid", side_amount=5, rake=seed % 3)
    now = NOW
    for _ in range(600):
        now += 1
        for p in list(t.people.values()):
            if t.hand and p.token and rng.random() < .2:
                try:
                    send(t, p, "red_black", now, hand=t.hand_id, colour=rng.choice(["red", "black"]))
                except Exception as e:
                    assert getattr(e, "code", None) in ("illegal", "stale")
        if rng.random() < .05:
            t = reload(t, now)
        if t.passing or t.hand and not t._actor() and not t.asked:
            on(t, now)
        elif t.asked:
            t.command(rng.choice(sorted(t.asked)), {"type": "run_twice", "yes": True}, now)
        elif t.hand:
            r = t.hand.legal()["raise"]
            if t.hand.legal()["draw"] or t.hand.legal()["draw_keep"]:
                on(t, now)
            elif r and rng.random() < .15:
                move(t, r["kind"], now, amount=rng.choice([r["min"], r["max"]]))
            else:
                move(t, "check" if t.hand.legal()["check"] else rng.choice(["fold", "call"]), now)
        else:
            for p in t.people.values():
                if p.stack < 100:
                    p.set_chips(p.stack + 1000)
            now += 60
            t.tick(now)
        paid += any(x["kind"] == "colour" for h in t.history[-1:] for x in h["pays"])
        assert ledger_sum(t) == 0 and all(p.stack >= 0 for p in t.people.values())
    assert paid


# --- every hand ---

def keep(t, i, colour="red", now=NOW):
    return send(t, person(t, i), "red_black_keep", now, colour=colour)


def next_hand(t, now=NOW):
    while not t.hand:
        now = max(now, t.next_event(now) or now)
        t.tick(now)


def test_a_colour_for_every_hand_goes_in_at_each_deal_until_it_is_stopped():
    t = table()
    me = person(t, 0)
    keep(t, 0, "black")
    assert not t.colours and view(t, me)["you"]["red_black_every"] == "black"  # this hand is still theirs to choose
    for _ in range(2):
        to_end(t)
        next_hand(t)
        assert t.colours == {me.id: "black"} and view(t, me)["you"]["red_black"]["pick"] == "black"
        assert code(pick, t, 0, "red") == "illegal"
    t = reload(t)
    keep(t, 0, None)
    assert t.colours == {me.id: "black"} and view(t, person(t, 0))["you"]["red_black_every"] is None  # what is in stands
    to_end(t)
    next_hand(t)
    assert not t.colours


def test_another_price_stops_it():
    t = table()
    keep(t, 0)
    host(t, "settings", red_black_amount=500)
    to_end(t)
    next_hand(t)
    assert not t.colours and not t.colours_kept and view(t, person(t, 0))["you"]["red_black_every"] is None


def test_every_hand_never_goes_past_their_own_limit():
    t = table()
    me = person(t, 0)
    keep(t, 0)
    me.limit = me.bought_in + 9  # a pick is 10
    to_end(t)
    next_hand(t)
    assert not t.colours and t.colours_kept
    me.limit += 1
    to_end(t)
    next_hand(t)
    assert t.colours == {me.id: "red"}


def test_every_hand_counts_in_a_bomb_pot_and_not_in_a_flip(monkeypatch):
    t = table()
    keep(t, 0, "red"), keep(t, 1, "black")
    flop_of(t, monkeypatch, "red")
    for how, want in (({"bomb": 20}, {"P0": 10, "P1": -10}), ({"flip": 20}, {})):
        to_end(t)
        t._begin(NOW, list(t.people.values()), "nlhe", 0, **how)
        to_end(t)
        assert nets(t) == want and t.colours_kept and ledger_sum(t) == 0


def test_who_leaves_takes_their_colour_along():
    t = table(4)
    keep(t, 1)
    send(t, person(t, 1), "leave")
    to_end(t)
    next_hand(t)
    assert not t.colours_kept and not t.colours


def test_nobody_is_told_that_a_pick_is_one_for_every_hand():
    t = table()
    before, log, events = told(t), len(t.log), len(t.events)
    keep(t, 0)
    after = told(t)
    assert {pid for pid in after if after[pid] != before[pid]} == {person(t, 0).id} and len(t.log) == log and len(t.events) == events
    to_end(t)
    log = len(t.log)
    next_hand(t)
    other = view(t, person(t, 1))
    assert other["red_black_picks"] == [seen(t, 0, "red")] and other["you"]["red_black_every"] is None and "every" not in json.dumps(other["red_black_picks"])
    assert not any("bets Red" in x["text"] for x in t.log[log:])  # not a line in each hand
    assert [e["event"] for e in t.events].count("red_black") == 1


def test_every_hand_needs_the_game_to_be_on():
    t = make(3)
    host(t, "start")
    assert code(keep, t, 0) == "illegal"
