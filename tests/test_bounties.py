"""The bounty card and the hot streak: who is paid what, and that the named card says nothing about the deck."""
import json
import random
from collections import Counter
from types import SimpleNamespace

import pytest

from poker import table as mod
from poker.engine import CARDS
from poker.table import Clock, SeatRequest, Table, parse
from poker.games import GAMES
from conftest import enough
from test_privacy_hands import neutral
from test_sides import NOW, OTHERS, check, everybody_folds, replay, ring, stacks, stored, table
from test_table import all_pass, code, host, make, move, person

DECK = "KsKh AsAh QsQh 8h8d".split()


def name_it(monkeypatch, card):
    """The next bounty cards are all this one. Salts and shuffles go on as before."""
    monkeypatch.setattr(mod.secrets, "choice", lambda L: card if L is CARDS else random.choice(L))


def check_down(t):
    while t.hand:
        move(t, "check" if t.hand.legal()["check"] else "call", NOW)


def cards(monkeypatch, card, holes=DECK, n=3, board="Kc 9d 3s Js 4c", **over):
    name_it(monkeypatch, card)
    return table(n, holes, monkeypatch, board=board, **{"bounty_card": 50, **over})


# --- the bounty card: what it says ---

def test_it_is_drawn_before_the_deck_and_from_all_cards(monkeypatch):
    t, new, seen, asked = make(3, bounty_card=50), mod.Hand.new, [], []

    def deal(*a):
        seen.append(t.named)  # there already, and no deck yet
        assert t.hand is None
        return new(*a)
    choice = mod.secrets.choice
    monkeypatch.setattr(mod.Hand, "new", staticmethod(deal))
    monkeypatch.setattr(mod.secrets, "choice", lambda L: asked.append(list(L)) or choice(L))
    host(t, "start")
    for _ in range(400):
        t.hand = None
        t._begin(NOW, t._ready(), "nlhe", 0)
        assert t.state_for(t.host, NOW)["hand"]["bounty_card"] == t.named == seen[-1]
    assert all(L == CARDS for L in asked) and len(asked) == len(seen) == 401 and len(set(CARDS)) == 52
    assert len(set(seen)) == 52 or len(set(seen)) > 45  # 400 draws leave out one card in 2,400


def test_it_does_not_depend_on_where_the_card_is(monkeypatch):
    """In the hands dealt it is each player's as often as any card is: two in 52."""
    t, held = make(4, bounty_card=50), Counter()
    host(t, "start")
    for _ in range(3000):
        t._begin(NOW, t._ready(), "nlhe", 0)
        for s in range(4):
            mine = next(p["cards"] for p in t.hand.view(s)["players"] if p["seat"] == s)
            held[s] += t.named in [c["card"] for c in mine]
        t.hand = None
    assert all(70 < held[s] < 165 for s in range(4))  # 115 on average, 11 is one deviation


def test_nobody_else_can_tell_who_has_it(monkeypatch):
    """The same deal, with a card named that somebody holds, lies on the board, or nobody has: every other view is the same but for the name."""
    views = []
    for card in ("Kh", "Qs", "9d", "2c"):
        t = cards(monkeypatch, card, n=3)
        t.hand_id = t.hand.id = "same"
        seats = ring(t)
        while t.hand and t._actor().seat != seats[-1]:
            move(t, "call", NOW)
        out = []
        for i, seat in enumerate(seats):
            v = t.view_for(t.dealt[seat], NOW)
            assert v["hand"].pop("bounty_card") == card and v["you"]["bounty_card"] is None
            out.append({"hand": {**v["hand"], "seals": 0, "players": [{**p, "person": 0, "cards": [c.get("card") for c in p["cards"]]} for p in v["hand"]["players"]]},
                        "timer": v["timer"], "next": v["next_hand_at"], "pays": v["pays"], "wake": t.next_event(NOW), "log": len(v["log"]), "events": len(t.events)})
        views.append(out)
    assert all(v == views[0] for v in views)


def test_after_a_fold_only_the_winner_is_told(monkeypatch):
    dues = []
    for card in ("Kh", "2c"):
        t = cards(monkeypatch, card, holes=["AsAh", "KsKh", "QsQh"])  # the big blind has the kings
        lucky = t.people[t.dealt[ring(t)[1]]]
        everybody_folds(t, but=lucky.seat)
        views = {p.id: t.view_for(p.id, NOW) for p in t.people.values()}
        for pid, v in views.items():
            assert v["you"].pop("bounty_card") == (50 if card == "Kh" and pid == lucky.id else None) and not v["pays"]
        plain = [neutral(v, p.seat) for p in t.people.values() for v in [views[p.id]]]
        for v in plain:
            for q in v["hand"]["players"]:
                assert not any("card" in c for c in q["cards"])
                q["cards"] = []  # your own are your own
        assert all(v == plain[0] for v in plain)
        assert "owed" not in json.dumps(t.dump())
        dues.append((t.next_at, t.own_until, len(t.events), len(t.log)))
    assert dues[0] == dues[1]
    plain = cards(monkeypatch, None, holes=["AsAh", "KsKh", "QsQh"], bounty_card=0)
    everybody_folds(plain, but=ring(plain)[1])
    assert dues[0][0] >= plain.next_at + 1  # long enough to press the button, for everybody alike


def test_who_watches_hears_nothing_of_it(monkeypatch):
    """The winner holds the card and nobody saw it: not in a watcher's state, the history, the log or the game log."""
    told = []
    for card in ("Kh", "2c"):
        t = cards(monkeypatch, card, holes=["AsAh", "KsKh", "QsQh"])
        t.request("w" * 64, parse(SeatRequest, {"name": "W", "watch": True}), None, NOW)
        t.command(t.host, {"type": "approve", "request": list(t.requests)[-1]}, NOW)
        w = t.watcher("w" * 64)
        t.set_online(w.id, True, NOW)
        everybody_folds(t, but=ring(t)[1])
        assert bool(t.owed_card) == (card == "Kh")
        state = t.state_for(w.id, NOW)
        assert "bounty_card" not in state["you"] and "owed" not in json.dumps([state, t.events, t.history])
        assert state["hand"].pop("bounty_card") == state["history"][-1].pop("bounty_card") == card
        told.append((state["you"].keys(), state["pays"], state["next_hand_at"], [line["text"] for line in state["log"]], [e["kind"] if "kind" in e else e.get("type") for e in t.events]))
    assert told[0] == told[1]


def test_showing_another_card_pays_nothing_and_the_right_one_once(monkeypatch):
    t = cards(monkeypatch, "Kh", holes=["AsAh", "KsKh", "QsQh"])
    lucky = t.people[t.dealt[ring(t)[1]]]
    everybody_folds(t, but=lucky.seat)
    before, due = lucky.stack, t.next_at
    order = [c["card"] for c in next(p for p in t.own[lucky.id]["players"] if p["seat"] == lucky.seat)["cards"]]
    t.command(lucky.id, {"type": "show", "cards": [order.index("Ks")]}, NOW)
    assert lucky.stack == before and t.view_for(lucky.id, NOW)["you"]["bounty_card"] == 50
    t.command(lucky.id, {"type": "show", "cards": [order.index("Kh")]}, due - .1)
    assert lucky.stack == before + 100 and t.next_at == pytest.approx(due - .1 + mod.PAY)
    t.command(lucky.id, {"type": "show", "cards": [0, 1]}, due - .1)
    assert lucky.stack == before + 100
    check(t)


def test_not_shown_in_time_is_not_paid(monkeypatch):
    t = cards(monkeypatch, "Kh", holes=["AsAh", "KsKh", "QsQh"])
    everybody_folds(t, but=ring(t)[1])
    assert t.owed_card
    t.tick(t.next_at)
    assert t.hand and t.owed_card is None


# --- what it pays ---

def test_it_is_paid_at_the_showdown(monkeypatch):
    t = cards(monkeypatch, "Kh")  # three kings win
    lucky = t.people[t.dealt[ring(t)[0]]]
    check_down(t)
    [pay] = t.history[-1]["pays"]
    assert (pay["kind"], pay["person"], pay["each"], len(pay["moves"])) == ("card", lucky.id, 50, 2) and lucky.stack == 1020 + 100
    assert t.log[-1]["text"] == f"{lucky.name} won with the bounty card and gets 50 from each player"
    check(t)


@pytest.mark.parametrize("card", ["Ah", "Kc", "2c"])  # with the loser, on the board, nowhere
def test_nobody_is_paid_without_it(monkeypatch, card):
    t = cards(monkeypatch, card)
    check_down(t)
    assert not t.history[-1]["pays"] and t.owed_card is None and t.history[-1]["bounty_card"] == card


def fake(t, wins, held, seen=True, game="plo"):
    """As if a hand had ended with these wins and cards."""
    t.hand, t.history = None, [{"pays": [], "squid": None, "shown": {}, "game": "plo", "players": []}]

    def view(seat):
        return {"players": [{"seat": s, "cards": [{"card": c} if seen or s == seat else {"down": True} for c in L]} for s, L in held.items()]}
    t._side_games(SimpleNamespace(wins=[{"half": None, **w} for w in wins], game=game, rules=GAMES[game], view=view), NOW)
    return [(p["kind"], p["seat"], p["each"]) for p in t.history[-1]["pays"]]


@pytest.mark.parametrize("amounts, each", [
    ([(0, 90)], 50), ([(0, 30), (1, 60)], 16), ([(1, 60), (0, 30), (2, 0)], 16), ([(0, 45), (1, 45)], 25), ([(1, 90)], None), ([(0, 1), (1, 89)], None)])
def test_a_part_of_the_pot_pays_that_part(amounts, each):
    t = table(4, bounty_card=50)
    t.named = "Kh"
    wins = [{"pot": 0, "seat": s, "amount": n} for s, n in amounts]
    assert fake(t, wins, {0: ["Kh", "2c"], 1: ["Ad", "3c"], 2: ["4c", "5c"]}) == ([("card", 0, each)] if each else [])
    assert sum(stacks(t)) == 4000


def test_side_pots_boards_and_runs_count_together():
    t = table(4, bounty_card=40)
    t.named = "Kh"
    wins = [{"pot": 0, "run": 1, "seat": 0, "amount": 50}, {"pot": 0, "run": 2, "seat": 1, "amount": 50}, {"pot": 1, "seat": 0, "amount": 100}]
    assert fake(t, wins, {0: ["Kh"], 1: ["Ad"]}) == [("card", 0, 30)]


def test_thrown_away_is_gone(monkeypatch):
    t = make(3, games=["drawmaha"], bounty_card=50)
    name_it(monkeypatch, "Kh")
    host(t, "start")
    while t.hand:
        legal, seat = t.hand.legal(), t._actor().seat
        if legal["draw"]:
            mine = [c["card"] for c in next(p for p in t.hand.view(seat)["players"] if p["seat"] == seat)["cards"]]
            t.named = mine[0]  # whoever draws last threw this one away
            move(t, "draw", NOW, cards=[0])
        else:
            move(t, "check" if legal["check"] else "call", NOW)
    assert not t.history[-1]["pays"] and t.owed_card is None


def test_not_in_a_flip(monkeypatch):
    t = table(3, bounty_card=50, hot_streak=50)
    everybody_folds(t, but=-1)
    t.streak = {"person": t.host, "won": 2}
    t._begin(NOW, t._ready(), "nlhe", 0, 100)
    assert t.history[-1]["kind"] == "flip" and "bounty_card" not in t.history[-1] and not t.history[-1]["pays"] and t.streak["won"] == 2
    check(t)


@pytest.mark.parametrize("limit", [None, 1000, 1200])
def test_you_pay_from_the_stack_then_the_bankroll_also_past_a_limit(monkeypatch, limit):
    t = cards(monkeypatch, "Kh", bounty_card=1500)
    lucky = t.people[t.dealt[ring(t)[0]]]
    for p in t.people.values():
        p.limit = limit
    check_down(t)
    [pay] = t.history[-1]["pays"]
    assert pay["missing"] == 0 and [(x["paid"], x["amount"]) for x in pay["bankroll"]] == [(1500, 510)] * 2
    assert sorted(p.bought_in for p in t.people.values()) == [1000, 1510, 1510] and all(p.stack == 0 for p in t.people.values() if p is not lucky)
    check(t)


# --- the hot streak ---

def win(t, *who, pots=None, game="plo"):
    """A hand whose main pot these seats share alike, or the wins given."""
    wins = pots or [{"pot": 0, "seat": s, "amount": 13 // len(who) + (not i)} for i, s in enumerate(who)]
    return [e for k, s, e in fake(t, wins, {}, game=game) if k == "streak"]


def test_the_third_pays_and_each_after_it_more():
    t = table(4, hot_streak=10)
    assert [win(t, 1) for _ in range(5)] == [[], [], [10], [20], [30]]
    assert t.state_for(t.host, NOW)["streak"] == {"person": person(t, 1).id, "won": 5, "next": 40}
    assert stacks(t)[1] == 1000 + 3 * 60 and sum(stacks(t)) == 4000
    assert win(t, 2) == [] and t.streak == {"person": person(t, 2).id, "won": 1}


def test_a_hand_nobody_won_waits():
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    assert win(t, 1, 2) == [] and t.streak["won"] == 2  # exactly half is nobody
    assert win(t, 1) == [10]


def test_it_ends_with_a_hand_its_holder_gets_nothing_of():
    """Dealt in and no part of any pot: over, also when others share it and nobody wins the hand."""
    for wins in ({"who": (2, 3)}, {"pots": [{"pot": 0, "run": 1, "seat": 2, "amount": 7}, {"pot": 0, "run": 2, "seat": 3, "amount": 7}]},
                 {"pots": [{"pot": 0, "seat": 2, "amount": 5}, {"pot": 0, "seat": 3, "amount": 5}, {"pot": 1, "seat": 0, "amount": 90}]}):
        t = table(4, hot_streak=10)
        assert [win(t, 1) for _ in range(3)] == [[], [], [10]]
        before = stacks(t)
        assert win(t, *wins.get("who", ()), pots=wins.get("pots")) == [] and t.streak is None and stacks(t) == before
        assert t.state_for(t.host, NOW)["streak"] is None
        assert [win(t, 1) for _ in range(3)] == [[], [], [10]]  # from the start again


@pytest.mark.parametrize("game, wins", [
    ("plo", [{"pot": 0, "seat": 1, "amount": 6}, {"pot": 0, "seat": 2, "amount": 6}]),
    ("plo", [{"pot": 0, "seat": 1, "amount": 4}, {"pot": 0, "seat": 2, "amount": 4}, {"pot": 0, "seat": 3, "amount": 4}]),
    ("drawmabacc", [{"pot": 0, "half": h, "seat": s, "amount": 10} for h, s in (("omaha", 1), ("draw", 2), ("baccarat", 3))]),
    ("plo", [{"pot": 0, "seat": 2, "amount": 6}, {"pot": 0, "seat": 3, "amount": 6}, {"pot": 1, "seat": 1, "amount": 1}])])  # only a side pot
def test_a_part_of_a_hand_nobody_won_keeps_it(game, wins):
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    assert win(t, pots=wins, game=game) == [] and t.streak == {"person": person(t, 1).id, "won": 2}
    assert win(t, 1) == [10]


def test_a_part_does_not_help_when_somebody_else_wins_the_hand():
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    wins = [{"pot": 0, "half": h, "seat": s, "amount": 10} for h, s in (("omaha", 2), ("draw", 1), ("baccarat", 2))]
    assert win(t, pots=wins, game="drawmabacc") == [] and t.streak == {"person": person(t, 2).id, "won": 1}


def test_a_hand_they_are_not_dealt_into():
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    t.dealt = {seat: pid for seat, pid in t.dealt.items() if seat != 1}
    assert win(t, 2, 3) == [] and t.streak["won"] == 2  # nobody won it
    win(t, 2)
    assert t.streak == {"person": person(t, 2).id, "won": 1}


def test_a_hand_that_is_shared_without_them_costs_nobody_anything(monkeypatch):
    """Dealt and played to the end: two have the same hand, and the one with the streak has nothing."""
    t = table(3, ["AsKs", "AhKh", "Qc3d"], monkeypatch, hot_streak=50)
    t.streak = {"person": t.dealt[ring(t)[2]], "won": 5}
    check_down(t)
    assert len(t.history[-1]["wins"]) == 2 and t.streak is None and not t.history[-1]["pays"]
    check(t)


def test_more_than_half_of_the_main_pot_wins():
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    big_side = {"pot": 1, "seat": 2, "amount": 500}
    thirds = [{"pot": 0, "half": h, "seat": s, "amount": 10} for h, s in (("omaha", 1), ("draw", 2), ("baccarat", 1))]
    assert win(t, pots=[*thirds, big_side], game="drawmabacc") == [10]
    assert win(t, pots=[{"pot": 0, "run": 1, "seat": 1, "amount": 7}, {"pot": 0, "run": 2, "seat": 2, "amount": 6}]) == [] and t.streak["won"] == 3  # an odd chip decides nothing
    assert win(t, pots=[{"pot": 0, "seat": 2, "amount": 9}, {"pot": 1, "seat": 1, "amount": 900}]) == [] and t.streak == {"person": person(t, 2).id, "won": 1}


def test_leaving_ends_it_and_a_restart_does_not():
    t = table(4, hot_streak=10)
    win(t, 1), win(t, 1)
    state, hand = stored(t)
    again = Table.load(state, hand, t.clock, NOW)
    assert again.streak == t.streak and win(again, 1) == [10]
    t.command(person(t, 1).id, {"type": "leave"}, NOW)
    assert t.streak is None and t.state_for(t.host, NOW)["streak"] is None


def test_leaving_in_the_middle_of_the_hand():
    t = table(3, hot_streak=10)
    p = t._actor()
    t.streak = {"person": p.id, "won": 2}
    t.command(p.id, {"type": "leave"}, NOW)
    assert t.hand and t.streak is None
    everybody_folds(t, but=-1)
    assert t.streak and t.streak["won"] == 1
    check(t)


# --- both, the settings, old tables, and everything at once ---

def test_settings_cents_and_old_tables():
    t = make(3, bounty_card=5, hot_streak=7)
    assert code(host, t, "settings", bounty_card=-1) == code(host, t, "settings", hot_streak=1.5) == "invalid"
    host(t, "settings", cents=True, stakes={"small_blind": 50, "big_blind": 100})
    assert (t.bounty_card, t.hot_streak) == (500, 700)
    host(t, "start")
    view = t.state_for(t.host, NOW)
    assert view["table"]["bounty_card"] == 500 and view["table"]["hot_streak"] == 700 and view["hand"]["bounty_card"] in CARDS
    t.streak = {"person": t.host, "won": 2}
    host(t, "settings", hot_streak=0, bounty_card=0)
    assert t.streak and t.named  # from the next hand
    everybody_folds(t, but=-1)
    assert t.streak is None
    t.tick(t.next_at)
    assert t.named is None and "bounty_card" not in t.state_for(t.host, NOW)["hand"]
    state, hand = stored(t)
    for k in ("bounty_card", "hot_streak", "named", "streak"):
        del state[k]
    old = Table.load(state, hand, t.clock, NOW)
    assert (old.bounty_card, old.hot_streak, old.named, old.streak) == (0, 0, None, None) and old.view_for(old.host, NOW)["hand"]


def test_a_restart_in_the_middle_keeps_the_card(monkeypatch):
    t = cards(monkeypatch, "Kh")
    state, hand = stored(t)
    again = Table.load(state, hand, t.clock, NOW)
    assert again.view_for(again.host, NOW)["hand"]["bounty_card"] == "Kh"
    check_down(again)
    assert [p["kind"] for p in again.history[-1]["pays"]] == ["card"]


@pytest.mark.parametrize("seed", range(4))
def test_real_hands_add_up(seed):
    """All side games at once, with side pots, short stacks, cents, people leaving and coming, and restarts in the middle."""
    rng, now, events, new = random.Random(seed), NOW, [], 5
    more = {"cents": True} if seed % 2 else {}
    t = make(5, Clock(between_hands=6), games=["nlhe", "drawmaha", "tictac", "pineapple"], rotate_every=2, double=seed == 2, bounty=20, bounty_card=31, hot_streak=17, run_twice="ask",
             side=["stand", "squid"][seed % 2], side_amount=15, **more)
    host(t, "start")
    step, kinds = -1, set()
    while step < 899 or not kinds >= {"card", "streak"}:  # the cards are really random: now and then nobody wins three in a row for a whole evening
        step += 1
        assert step < 10_000, kinds
        now += 1
        kinds |= {e["kind"] for e in t.events if e["event"] == "side"}
        events, t.events = [*events, *t.events], []
        if t.hand and not all_pass(t, now, rng) and t._actor():
            legal = t.hand.legal()
            r = legal["raise"]
            if legal["draw"]:
                move(t, "draw", now, cards=rng.sample(range(5), rng.randint(0, 5)))
            elif r and rng.random() < .15:
                move(t, r["kind"], now, amount=r["max"])
            else:
                move(t, "check" if legal["check"] else rng.choice(["fold", "fold", "call"]), now)
        if step % 97 == 50 and len(t.people) > 3:
            t.command(rng.choice([p.id for p in t.people.values() if p.token]), {"type": "leave"}, now)
        elif step % 97 == 70 and len(t.people) < 6 and not t.hand:
            from test_table import add
            t.set_online(add(t, new, now).id, True, now)
            new += 1
        if step % 150 == 149:
            state, hand = stored(t)
            t = Table.load(state, hand, t.clock, now)
        for p in list(t.people.values()):
            you = t.view_for(p.id, now)["you"]
            if not t.hand and p.id in t.own and you["bounty_card"]:
                n = len(next(s for s in t.own[p.id]["players"] if s["seat"] == p.seat)["cards"])
                t.command(p.id, {"type": "show", "cards": list(range(n))}, now)
            if not t.hand and p.token and p.stack < 200:
                host(t, "set_stack", now, person=p.id, stack=700)
        now += 3
        t.tick(now)
        assert sum(x["net"] for x in t.state_for(t.host, now)["ledger"]) == 0 and all(p.stack >= 0 for p in t.people.values())
    events += t.events
    lines, wrong = replay(events)
    assert not wrong and lines == t._ledger()
    enough((paid := {e["kind"] for e in events if e["event"] == "side"}) >= {"card", "streak"}, paid)


def test_no_chip_stands_for_two_things(monkeypatch):
    """A match, a bet at craps, a look, a colour and the bounty card, by somebody who loses their whole stack in the same hand. All of it is paid, and what the match and craps
    hold stays theirs. Only the bounty may go past the limit, as everybody said yes to."""
    t = cards(monkeypatch, "Kh", holes=["AsAh", "KsKh", "QsQh"], red_black=True, red_black_amount=10, craps=True, openface=True)
    seats = ring(t)
    p, lucky, q = (t.people[t.dealt[s]] for s in seats)
    t.online = set(t.people)
    def tell(x, kind, **fields):
        t.command(x.id, {"type": kind, **fields}, NOW)
    p.limit = p.bought_in + 535
    tell(p, "openface_ask", to=[q.id], terms={"point": 5, "stop": 100, "jokers": False})
    tell(q, "openface_answer", ask=t.openface_game["asks"][-1]["id"], ok=True)
    tell(q, "craps_open", max_bet=20)
    tell(p, "craps_bet", game=t.craps_game["id"], roll=t.craps_game["roll"], bet="pass", number=None, amount=20)
    tell(q, "sell", hand=t.hand_id, card=None, amount=5)
    tell(p, "sell_pay", hand=t.hand_id, person=q.id, n=1)
    tell(p, "red_black", hand=t.hand_id, colour="red")  # the flop is black
    tell(lucky, "red_black", hand=t.hand_id, colour="black")
    assert t._surely(p) == t._purse(p) == 0 and t._held(p) == 520
    before = p.bought_in
    while t.hand:
        legal = t.hand.legal()
        if legal["raise"]:
            move(t, legal["raise"]["kind"], NOW, amount=legal["raise"]["max"])
        else:
            move(t, "check" if legal["check"] else "call", NOW)
    assert [x["kind"] for x in t.history[-1]["pays"]] == ["see", "colour", "card"]
    assert p.stack == 0 and p.bought_in == before + 5 + 10 + 50 and t._held(p) == 520 and p.bought_in + t._held(p) - p.limit == 50
    assert sum(x.stack - x.bought_in for x in t.people.values()) == 0
