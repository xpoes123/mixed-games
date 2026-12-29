"""Team PLO: two partners, one hand. The rules, the chips, who decides, who is away, and that nothing of a partner's cards gets out."""
import json
import random
import sys
from pathlib import Path

import pytest
from pokerkit import OmahaHoldemHand

from conftest import enough
from poker.engine import Hand, IllegalAction
from poker.games import Stakes, game as game_of
from poker.table import Clock, Table
from poker.teams import TeamHand, hand_class, teams_of
from test_table import NOW, add, code, host, make, move, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from gamelog import replay  # noqa: E402


def deal(n=6, stack=1000, button=None, stacks=None, **more):
    seats = [(s, stack) for s in range(n)] if stacks is None else list(enumerate(stacks))
    return TeamHand.new("h", "teamplo", seats, len(seats) - 1 if button is None else button, Stakes(), more.pop("ask_runs", False), **more)


def cards_of(hand):
    """The truth, from the engine's secrets: seat -> two cards."""
    return {seat: [c for c, _ in hand.one.held[i][2 * k:2 * k + 2]] for i, team in enumerate(hand.teams) for k, seat in enumerate(team)}


def words(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from words(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from words(v)
    elif isinstance(x, str):
        yield x


def calls(hand):
    """Everybody checks or calls to the end."""
    while not hand.done:
        hand.act(hand.to_act, "check" if hand.legal()["check"] else "call")


# --- who plays with whom, and when ---

def test_partners_sit_across_and_the_button_team_is_last():
    assert teams_of([0, 1, 2, 3, 4, 5], 5) == [(0, 3), (1, 4), (2, 5)]
    assert teams_of([0, 1, 2, 3, 4, 5], 1) == [(2, 5), (3, 0), (4, 1)]
    assert teams_of([0, 2, 3, 5], 2) == [(3, 0), (5, 2)]


@pytest.mark.parametrize("n", [2, 3, 5])
def test_only_four_or_six(n):
    with pytest.raises(ValueError):
        deal(n)
    assert not game_of("teamplo").takes(n) and game_of("plo").takes(n)


@pytest.mark.parametrize("more", [{"flip": 10}, {"straddle": True}, {"double": True}, {"by_dice": "pay", "bomb": 10}])
def test_what_is_not_played_in_teams(more):
    with pytest.raises(ValueError):
        deal(**more)


def test_the_blinds_and_the_order_of_three_teams():
    h, order = deal(), []
    assert [(e["type"], e["seat"], e["amount"]) for e in h.log if e["type"] == "blind"] == [("blind", 0, 5), ("blind", 3, 5), ("blind", 1, 10), ("blind", 4, 10)]
    assert h.view(None)["pot"] == 30
    while not h.done:
        order.append((h.view(None)["street"], h.to_act))
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert order == [("preflop", 2), ("preflop", 0), ("preflop", 1), ("flop", 3), ("flop", 4), ("flop", 5), ("turn", 0), ("turn", 1), ("turn", 2), ("river", 3), ("river", 4), ("river", 5)]


def test_the_order_of_two_teams():
    """As heads-up: the button's team has the small blind, begins before the flop and is last after it."""
    h, order = deal(4), []
    assert [(e["seat"], e["amount"]) for e in h.log if e["type"] == "blind"] in ([(1, 5), (3, 5), (0, 10), (2, 10)], [(0, 10), (2, 10), (1, 5), (3, 5)])
    while not h.done:
        order.append(h.to_act)
        h.act(h.to_act, "check" if h.legal()["check"] else "call")
    assert order == [1, 0, 2, 3, 0, 1, 2, 3]


@pytest.mark.parametrize("n", [4, 6])
def test_in_an_orbit_everybody_has_every_place_equally_often(n):
    got = {s: [] for s in range(n)}
    for button in range(n):
        for i, team in enumerate(teams_of(list(range(n)), button)):
            for k, seat in enumerate(team):
                got[seat].append((i, k))
    assert all(sorted(x) == [(i, k) for i in range(n // 2) for k in (0, 1)] for x in got.values())


def test_only_the_one_who_decides_can_act():
    h = deal()
    for seat in {*range(6)} - {h.to_act}:
        with pytest.raises(IllegalAction) as e:
            h.act(seat, "call")
        assert e.value.code == "not_your_turn"
    assert [p["seat"] for p in h.view(None)["players"] if p["decides"]] == [0, 1, 2]


def test_a_fold_folds_both():
    h = deal()
    h.act(2, "fold")
    folded = {p["seat"]: p for p in h.view(None)["players"] if p["folded"]}
    assert set(folded) == {2, 5} and all(p["cards"] == [] for p in folded.values())
    assert [e["seat"] for e in h.log if e["type"] == "fold"] == [2, 5]


# --- chips ---

def test_the_pot_and_the_most_a_team_can_bet():
    """The team under the gun, blinds 5 and 10 for each: the pot is 30, a call makes it 50, so the team may put in 20 + 50 = 70, each of them 35."""
    h = deal()
    assert h.legal()["raise"]["pot"] == h.legal()["raise"]["max"] == 35
    h.act(2, "raise", 35)
    v = h.view(None)
    assert v["pot"] == 100 and {p["seat"]: p["bet"] for p in v["players"]} == {0: 5, 3: 5, 1: 10, 4: 10, 2: 35, 5: 35}
    assert h.log[-1] == {"type": "join", "seat": 5, "amount": 35}


def test_the_shorter_partner_sets_the_stack_and_the_rest_stays_out():
    h = deal(4, stacks=[40, 1000, 900, 1000])
    h.act(1, "raise", 30)
    assert h.legal()["raise"]["max"] == 40
    h.act(0, "raise", 40)
    h.act(1, "call")
    assert h.done and h.stacks()[2] >= 860 and h.stacks()[1] >= 960
    assert h.stacks()[2] - 900 == h.stacks()[0] - 40 and h.stacks()[1] == h.stacks()[3]


def test_side_pots_are_between_teams():
    h = deal(stacks=[1000, 100, 1000, 30, 1000, 1000], button=5)
    calls_all = 0
    while not h.done and calls_all < 40:
        L, calls_all = h.legal(), calls_all + 1
        h.act(h.to_act, L["raise"]["kind"], L["raise"]["max"]) if L["raise"] else h.act(h.to_act, "call" if L["call"] else "check")
    v = h.view(None)
    assert [p["amount"] for p in v["pots"]] == [6 * 30, 4 * 70] and [set(p["seats"]) for p in v["pots"]] == [set(range(6)), {1, 4, 2, 5}]


def omaha(h, team, run):
    """The best hand of a team, worked out apart from the engine."""
    own = cards_of(h)
    board = [c["card"] for c in (h.view(None)["boards"][run - 1] if run else h.view(None)["board"])]
    return OmahaHoldemHand.from_game("".join(sum((own[s] for s in team), [])), "".join(board))


def play(h, rng, away=.03):
    """At random to the end, loaded anew after every step."""
    seats = [s for s, _ in h.start]
    while not h.done:
        if h.waiting == "runs":
            h.choose_runs(rng.choice([1, 2]))
        elif h.waiting:
            h.deal_next()
        elif rng.random() < away:
            h.stand_in(h.to_act)
        else:
            L, r = h.legal(), rng.random()
            if L["raise"] and r < .35:
                h.act(h.to_act, L["raise"]["kind"], rng.randint(L["raise"]["min"], L["raise"]["max"]))
            elif L["check"]:
                h.act(h.to_act, "check")
            else:
                h.act(h.to_act, "fold" if r < .5 else "call")
        again = TeamHand.load(json.loads(json.dumps(h.dump())))
        assert all(again.view(s) == h.view(s) for s in (None, *seats)) and again.dump() == h.dump()
        yield h


def test_random_hands_pay_the_right_teams_to_the_chip():
    rng, shown, twice, sides = random.Random(random.random()), 0, 0, 0
    for _ in range(250):
        n = rng.choice([4, 6])
        seats = sorted(rng.sample(range(6), n))
        start = {s: rng.choice([1, 7, 33, 200, 201, 1000]) for s in seats}
        h = TeamHand.new("h", "teamplo", list(start.items()), rng.choice(seats), Stakes(), True, None, rng.choice([None, None, 25]), rake=rng.choice([None, (5, 0), (5, 1), (2.5, 3), (10, 8)]))
        for _ in play(h, rng):
            v = h.view(None)
            assert sum(p["stack"] for p in v["players"]) + (h.raked if h.done else v["pot"]) == sum(start.values())
            assert all(p["stack"] >= 0 for p in v["players"])
        v, end = h.view(None), h.stacks()
        assert sum(end.values()) + h.raked == sum(start.values())
        assert all(end[a] - start[a] == end[b] - start[b] for a, b in h.teams)  # partners win and lose the same
        assert not h.rake or not h.rake[1] or h.raked <= h.rake[1]
        assert sum(p["amount"] for p in v["pots"]) == sum(w["amount"] for w in h.wins) + h.raked == v["pot"]
        live = [t for t in h.teams if not any(p["folded"] for p in v["players"] if p["seat"] == t[0])]
        if len(live) == 1:
            assert {w["seat"] for w in h.wins} == set(live[0])
            continue
        shown, twice, sides = shown + 1, twice + ("boards" in v), sides + (len(v["pots"]) > 1)
        for k, pot in enumerate(v["pots"]):
            for run in (1, 2) if "boards" in v else (None,):
                able = [t for t in live if set(t) <= set(pot["seats"])]
                best = max(omaha(h, t, run) for t in able)
                won = {w["seat"] for w in h.wins if w["pot"] == k and w.get("run") == run}
                assert won == {s for t in able if omaha(h, t, run) == best for s in t} or pot["amount"] < 4 * len(able)
    enough(shown > 30 and twice > 5 and sides > 5, f"{shown} {twice} {sides}")


# --- cards ---

def test_nobody_is_sent_a_partners_cards_before_the_showdown():
    rng, opened = random.Random(random.random()), 0
    for _ in range(120):
        n = rng.choice([4, 6])
        h = deal(n, stack=rng.choice([60, 400]), button=rng.randrange(n), ask_runs=True)
        own = cards_of(h)
        for _ in play(h, rng):
            open_, v = {s for s in own if next(p for p in h.view(None)["players"] if p["seat"] == s)["shown"]}, None
            board = {c for r in (1, 2)[:h.one.state.board_count] for c in h.one._board(r)}
            for viewer in (None, *own):
                v = h.view(viewer)
                seen = {w for w in words(v) if len(w) == 2 and w[0] in "23456789TJQKA" and w[1] in "cdhs"}
                assert seen <= board | {c for s in {viewer, *open_} & set(own) for c in own[s]}
            assert all((a in open_) == (b in open_) for a, b in h.teams)  # both hands open together
            opened += bool(open_)
    enough(opened > 20)


def test_an_open_hand_does_not_say_who_was_dealt_what_first():
    h = deal(4)
    calls(h)
    for p in h.view(None)["players"]:
        if p["shown"]:
            names = [c["card"] for c in p["cards"]]
            assert sorted(names) == sorted(cards_of(h)[p["seat"]]) and len(names) == 2


def test_nobody_can_be_shown_a_hand_while_it_runs():
    h = deal()
    h.act(2, "fold")
    assert not any(h.may_show(a, b) or h.cards_shown_to(a, b) for a in range(6) for b in (2, 5)) and h.last_call is False


# --- somebody is not there ---

def test_the_partner_takes_over_for_the_rest_of_the_hand():
    h = deal()
    assert h.to_act == 2 and h.stand_in(2) and h.to_act == 5
    assert not h.stand_in(5)  # both cannot be away for each other
    h.act(5, "raise", 35)
    assert h.log[-2:] == [{"type": "raise", "seat": 5, "amount": 35}, {"type": "join", "seat": 2, "amount": 35}]
    h.act(0, "call"), h.act(1, "call")
    for street in ("flop", "turn", "river"):
        assert h.view(None)["street"] == street
        for _ in range(3):
            if h.to_act in (2, 5):
                assert h.to_act == 5
            h.act(h.to_act, "check")


# --- at the table ---

def table(n=6, **over):
    t = make(n, games=["teamplo"], **over)
    host(t, "start")
    return t


def me(t, p):
    return t.view_for(p.id, NOW)


def test_the_table_deals_it_and_says_who_plays_with_whom():
    t = table()
    v = me(t, t._actor())
    by = {p["seat"]: p for p in v["hand"]["players"]}
    assert all(by[p["partner"]]["partner"] == s and (p["partner"] - s) % 6 == 3 for s, p in by.items())
    assert sum(p["decides"] for p in by.values()) == 3 and v["legal"]["raise"]["pot"] == 35
    assert [sum("card" in c for c in p["cards"]) for p in by.values()].count(2) == 1 and all(len(p["cards"]) == 2 for p in by.values())
    waits = next(p for p in t.people.values() if p.seat == by[t._actor().seat]["partner"])
    assert "legal" not in me(t, waits) and code(move, t, "call", who=waits) == "not_your_turn"


def test_out_of_time_the_partner_decides_and_then_it_is_a_check_or_a_fold():
    t = table(act_seconds=20, bank_seconds=0)
    first = t._actor()
    other = next(p for p in t.people.values() if p.seat == t.hand.partner(first.seat))
    t.tick(t._turn_ends())
    assert t._actor() is other and first.sitting_out and first.timed_out and t.hand and not t.hand.view(None)["done"]
    assert t._turn_ends() > NOW + 20 + 15  # a clock of their own
    t.tick(t._turn_ends())
    assert {p["seat"] for p in t.hand.view(None)["players"] if p["folded"]} == {first.seat, other.seat}
    assert not any(e["action"] == "fold" and e["by"] != "clock" for e in t.events if e["event"] == "act")


def test_who_leaves_leaves_the_decision_to_the_partner():
    t = table()
    first = t._actor()
    other = next(p for p in t.people.values() if p.seat == t.hand.partner(first.seat))
    t.command(first.id, {"type": "leave"}, NOW)
    assert t._actor() is other and not any(p["folded"] for p in t.hand.view(None)["players"])
    move(t, "call")
    t.command(other.id, {"type": "leave"}, NOW)  # now nobody is left to decide
    while t.hand and not any(p["folded"] for p in t.hand.view(None)["players"]):
        move(t, "call" if t.hand.legal()["call"] else "check")
    assert t.hand and {p["seat"] for p in t.hand.view(None)["players"] if p["folded"]} == {first.seat, other.seat}


def test_without_a_clock_who_is_gone_does_not_hold_up_the_table():
    t = table(act_seconds=None)
    first = t._actor()
    other = t.hand.partner(first.seat)
    t.set_online(first.id, False, NOW)
    t.tick(t._turn_ends())
    assert t._actor().seat == other and t._turn_ends() is None


@pytest.mark.parametrize("choice", ["off", "hand", "random"])
def test_with_another_number_something_else_is_dealt(choice):
    t = make(5, games=["teamplo", "nlhe"], choice=choice)
    host(t, "start")
    for _ in range(6):
        while not t.hand:
            if t.choosing:
                assert t.view_for(t.choosing["person"], NOW)["choosing"]["games"] == ["nlhe"]
                assert code(t.command, t.choosing["person"], {"type": "choose_game", "game": "teamplo"}, NOW) == "illegal"
                t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, NOW)
            t.tick(t.next_event(NOW))
        assert t.hand.game == "nlhe"
        while t.hand:
            move(t, "fold")


def test_alone_on_the_list_it_is_dealt_without_teams():
    t = make(3, games=["teamplo"])
    host(t, "start")
    assert t.hand.game == "plo" and "needs 4 or 6 players" in " ".join(e["text"] for e in t.log)


def test_a_flip_is_everybody_for_themselves():
    t = make(4, games=["teamplo", "plo5"])
    assert code(host, t, "flip_start", amount=50, game="teamplo") == "illegal"
    host(t, "start")
    host(t, "flip_start", amount=50)
    while t.hand:
        move(t, "fold" if t.hand.legal()["fold"] else "check")
    t.tick(t._flip_due())
    for p in t.people.values():
        t.command(p.id, {"type": "flip_join", "yes": True}, NOW)
    t.tick(max(NOW, t._flip_due()))
    assert t.history[-1]["kind"] == "flip" and t.history[-1]["game"] == "plo"


def test_a_dice_bomb_where_the_die_says_how_much_is_a_plain_one():
    t = make(4, games=["teamplo", "plo"], choice="hand", bomb=5, bomb_dice="pay")
    host(t, "start")
    t.command(t.choosing["person"], {"type": "choose_game", "game": "teamplo", "bomb": "dice"}, NOW)
    t.tick(t.next_event(NOW))
    assert t.hand.game == "teamplo" and t.hand.bomb == 50 and t.hand.by_dice is None and t.hand.view(None)["street"] == "flop"
    assert not any("dice" in e["text"] for e in t.log) and t.hand.to_act == t.hand.teams[0][1]


@pytest.mark.parametrize("side", ["stand", "squid"])
def test_side_games_stand_still(side):
    t = make(4, games=["nlhe", "teamplo"], rotate_every=1, side=side, side_amount=10, bounty_card=10, hot_streak=10)
    host(t, "start")
    seen = []
    for _ in range(8):
        before = (dict(t.streak or {}), dict((t.round or {}).get("people", {})), (t.round or {}).get("stake"), t.bought)
        team = t.hand.game == "teamplo"
        assert (t.named is None) == team
        while t.hand:
            move(t, "fold" if t.hand.legal()["fold"] else "check")
        if team:
            seen.append(1)
            assert (dict(t.streak or {}), dict((t.round or {}).get("people", {})), (t.round or {}).get("stake"), t.bought) == before
            assert t.history[-1]["winner"] is None and not t.history[-1]["pays"] and t.history[-1]["squid"] is None
        t.tick(t.next_at)
        if not t.hand:
            break
    assert seen


def test_no_sweat_no_roll_no_offer_for_a_card():
    t = table(pay_to_see=True, roll="ask", sweat=True)
    move(t, "fold")
    gone = next(p for p in t.people.values() if next(x for x in t.hand.view(None)["players"] if x["seat"] == p.seat)["folded"])
    live = t._actor()
    assert code(t.command, live.id, {"type": "sweat", "hand": t.hand_id, "person": gone.id}, NOW) == "illegal"
    while t.hand:
        L = me(t, t._actor())["legal"]
        assert not L["roll"] and "see" not in L
        move(t, "call" if L["call"] else "check")


def test_an_evening_with_restarts_leavers_and_a_ledger_that_adds_up():
    """Everything at random. The table is stored and loaded in the middle of hands, and the log alone gives the same ledger."""
    rng, hands, over, away = random.Random(random.random()), 0, 0, 0
    for _ in range(12):
        t = make(6, games=["teamplo", "plo"], rotate_every=2, run_twice="ask", rake=5, rake_cap=7, bomb=3, choice=rng.choice(["off", "random"]), act_seconds=20)
        host(t, "start")
        now, number = NOW, 6
        for _ in range(260):
            r = rng.random()
            if r < .15:
                state, hand = json.loads(json.dumps(t.dump()))
                before = [t.view_for(p.id, now)["hand"] for p in t.people.values() if p.token]
                t = Table.load(state, hand, Clock(), now)
                assert not hand or [t.view_for(p.id, now)["hand"] for p in t.people.values() if p.token] == before  # your own cards of a hand that is over are not kept
            elif r < .17 and sum(bool(p.token) for p in t.people.values()) > 3:
                p = rng.choice([p for p in t.people.values() if p.token and p.id != t.host])
                t.command(p.id, {"type": "leave"}, now)
                away += 1
            elif r < .2 and len(t.people) < 6:
                add(t, number, now)
                t.set_online(person(t, number).id, True, now)
                number += 1
            elif t.asked:
                pid = rng.choice(list(t.asked))
                t.command(pid, {"type": "run_twice", "yes": rng.random() < .8}, now)
            elif t.hand and t._actor() and r < .95:
                L, x = t.hand.legal(), rng.random()
                if L["raise"] and x < .4:
                    move(t, L["raise"]["kind"], now, amount=rng.choice([L["raise"]["min"], L["raise"]["max"]]))
                else:
                    move(t, "check" if L["check"] else "fold" if x < .55 else "call", now)
            else:
                now = max(now, t.next_event(now) or now)
                t.tick(now)
            for p in t.people.values():
                if p.timed_out:
                    t.command(p.id, {"type": "sit_in"}, now)
            chips = sum(line["stack"] for line in t._ledger())
            assert t.hand or chips == sum(line["bought_in"] for line in t._ledger())
        played = [h for h in t.history if h["game"] == "teamplo"]
        hands, over = hands + len(played), over + sum(any(p["shown"] for p in h["players"]) for h in played)
        lines, wrong = replay(t.events) if t.events[0]["seq"] == 1 else ([], [])
        assert not wrong
    enough(hands > 20 and over > 5 and away > 3, f"{hands} {over} {away}")


# --- going back to the version before ---

def test_an_older_version_finds_a_list_without_it():
    t = make(4, games=["teamplo", "plo", "o4-team-nl"])
    host(t, "start")
    state, hand = json.loads(json.dumps(t.dump()))
    assert state["games"] == ["plo"] and state["game_index"] == 0
    with pytest.raises(ValueError):
        Hand.load({**hand, "game": "o4-teams"})  # as a game that a version does not know
    again = Table.load(state, hand, Clock(), NOW)
    assert again.games == t.games and again.hand.view(None) == t.hand.view(None) and hand_class("plo") is Hand
