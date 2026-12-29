"""Side bets in blackjack and baccarat: what wins, what it pays, how even that is, and that the bank can always pay."""
import json
import random
import re
import shutil
import subprocess
import sys
from itertools import combinations_with_replacement, product
from pathlib import Path

import pytest

from poker import bots, house, sidebets
from poker.engine import CARDS, IllegalAction
from poker.house import Round, tie_top, top_bet, worst
from poker.table import Table
from conftest import enough
from test_flip_roll import due, send, view
from test_house import NOW, act, adds_up, bet, open_bank, rig, stand_out, table
from test_ledger import reload
from test_table import code, host, person

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import bank_odds as odds  # noqa: E402


def round_(game="blackjack", players=1, max_bet=50, purses=None, sides=True):
    seats = [(s, 1000) for s in range(players + 1)]
    return Round.new("x", game, seats, 0, 1000, max_bet, purses or dict.fromkeys(range(players + 1)), sides)


# --- what wins, by hands made by hand ---

@pytest.mark.parametrize("cards, what, net", [
    ("Kh Kc", "pair", 24), ("Kh Kd", "pair", 24), ("Kh Kh", "twin", 48), ("Kh Qh", None, -2), ("Ah As", "pair", 24), ("Th Kh", None, -2),
])
def test_perfect_pairs(cards, what, net):
    a, b = cards.split()
    r = round_()
    r.bet(1, 10, None, {"pairs": 2})
    rig(r, f"{a} 5c {b} 9d 6d 6s 6c Kc")
    r.deal_next()
    assert r.side_made == {1: {"pairs": what}} and r.side_nets(1) == {"pairs": net}
    assert r.view()["players"][0]["side"] == [{"bet": "pairs", "amount": 2, "made": what, "net": net}]


@pytest.mark.parametrize("cards, up, what, net", [
    ("2h 9h", "Kh", "flush", 27), ("9h 9h", "Kh", "flush", 27), ("9h 9h", "9c", "trips", 42), ("9h 9d", "9c", "trips", 42),
    ("Ah 3c", "2h", "straight", 30), ("Kc Ah", "Qh", "straight", 30), ("Kc Ah", "2h", None, -3), ("9c Jc", "Tc", "straight_flush", 57),
    ("Ac Qc", "Kc", "straight_flush", 57), ("4c 4d", "5c", None, -3), ("8c 7c", "7d", None, -3), ("Kc Kc", "Ac", "flush", 27),
])
def test_21_and_3(cards, up, what, net):
    a, b = cards.split()
    r = round_()
    r.bet(1, 10, None, {"three": 3})
    rig(r, f"{a} {up} {b} 7d")
    r.deal_next()
    assert r.side_nets(1) == {"three": net} and r.side_made[1]["three"] == what


@pytest.mark.parametrize("cards, player, banker", [
    ("9h 3c 9c 4c", 160, -10), ("9h 3c 8c 3d", -10, 160), ("Kh Tc Kc Td 2c 2d", 160, 160), ("Kh Tc Qc Jd 2c 2d", -10, -10), ("Kh 5c 2c 6d 2d Kd", -10, -10),
])
def test_pairs_in_baccarat(cards, player, banker):
    """Ten and king count the same but are no pair, and a third card never makes one."""
    r = round_("baccarat")
    r.bet(1, 20, "tie", {"player_pair": 10, "banker_pair": 10})
    rig(r, cards)
    r.deal_next()
    assert r.side_nets(1) == {"player_pair": player, "banker_pair": banker}
    assert r.nets()[1] == r._main_nets()[1] + player + banker


def test_every_payout_is_in_the_page():
    """house.js and rules.js write them again."""
    static = Path(house.__file__).parent / "static"
    page, rules = (static / "house.js").read_text(), (static / "rules.js").read_text()
    for bet, pays in sidebets.PAYS.items():
        [words] = re.findall(rf'\b{bet}: \["[^"]+", "([^"]+)"\]', page)
        assert re.findall(r"\d+", words) == [str(n) for n in pays.values()] + ["1"], bet
    assert {bet for bet in re.findall(r'(\w+): \["', page[page.index("const EXTRAS"):page.index("const MADE")])} == set(sidebets.PAYS)
    assert set(re.findall(r"(\w+): ", page[page.index("const MADE"):page.index("const aside")])) == {k for pays in sidebets.PAYS.values() for k in pays}
    for words in ("Pays 12 to 1, and 24 to 1 for the same card twice", "A flush pays 9 to 1, a straight 10, three of a kind 14 and a straight flush 19", "Pays 16 to 1"):
        assert words in rules


# --- how even ---

def test_side_bets_are_even():
    """By going through every deal. The nearest to even that whole payouts allow, and far below one percent on either side."""
    edges = odds.side_edges()
    assert set(edges) == {b for bets in sidebets.BETS.values() for b in bets} == set(sidebets.PAYS)
    assert all(abs(edges[b] - odds.SIDES[b]) < .001 for b in edges) and all(abs(e) < .01 for e in edges.values()), edges
    assert sidebets.made("three", ["Kc", "Kc", "Kc"]) == "trips"  # not in two packs


def test_a_second_way_to_count_21_and_3():
    """Straight from the packs, without the code that pays."""
    n = 104 * 103 * 102 // 6
    trips, straights = 13 * (8 * 7 * 6 // 6), 12 * 8 ** 3
    straight_flushes, flushes = 12 * 4 * 2 ** 3, 4 * (26 * 25 * 24 // 6)
    ways = {"trips": trips, "straight": straights - straight_flushes, "straight_flush": straight_flushes, "flush": flushes - straight_flushes}
    assert {k: v for k, v in odds.side_ways("three")[0].items() if k} == ways
    assert sum(ways[k] * (p + 1) for k, p in sidebets.PAYS["three"].items()) - n == 16  # of 182,104


@pytest.mark.parametrize("game", house.GAMES)
def test_the_real_code_pays_like_that(game):
    for name, (mean, error) in odds.side_rounds(game, 6000, 1).items():
        assert abs(mean - odds.SIDES[name]) < 4.5 * error, name


def test_nothing_wins_more_than_the_worst_case():
    pays = lambda bet, cards: sidebets.net(bet, 1, sidebets.made(bet, cards))  # noqa: E731
    some = [r + s for r in "A23JQK" for s in "chs"]
    both = max(pays("pairs", [a, b]) + pays("three", [a, b, up]) for (a, b), up in product(combinations_with_replacement(some, 2), some) if [a, b, up].count(a) < 3)
    assert both == sidebets.WORST["blackjack"] and sidebets.WORST["baccarat"] == 32


# --- limits ---

def test_how_much_and_when_not():
    assert [sidebets.side_max(n) for n in (1, 2, 9, 10, 24, 25, 100)] == [1, 1, 1, 2, 4, 5, 20]
    r = round_(max_bet=52)
    assert r.side_max == 10 and round_(sides=False).side_max is None
    for sides, why in (({"pairs": 11}, "no_room"), ({"three": -1}, "illegal"), ({"player_pair": 1}, "illegal"), ({"hand": 1}, "illegal")):
        with pytest.raises(IllegalAction, match=why):
            r.bet(1, 10, None, sides)
    with pytest.raises(IllegalAction, match="illegal"):
        r.bet(1, 0, None, {"pairs": 1})
    with pytest.raises(IllegalAction, match="illegal"):
        round_(sides=False).bet(1, 10, None, {"pairs": 1})
    assert not r.bets and not r.side_bets
    r.bet(1, 10, None, {"pairs": 10, "three": 0})
    assert r.side_bets == {1: {"pairs": 10}} and r.left()[1] == 980 and r.log[-1]["sides"] == {"pairs": 10}
    r.bet(1, 20, None)  # what is not said again is off
    assert r.side_bets == {} and r.left()[1] == 980 and "sides" not in r.log[-1]
    r.bet(1, 20, None, {"three": 5})
    r.bet(1, 0, None)
    assert r.side_bets == {} and r.left()[1] == 1000


def test_side_bets_count_for_a_players_own_limit():
    r = round_(purses={0: None, 1: 30})
    with pytest.raises(IllegalAction, match="no_room"):
        r.bet(1, 24, None, {"pairs": 4, "three": 4})
    r.bet(1, 14, None, {"pairs": 1, "three": 1})
    rig(r, "8h 5c 3h 9d")
    r.deal_next()
    assert r.legal()["double"] == 14  # 28 and the 2 that are lost
    r = round_(purses={0: None, 1: 30})
    r.bet(1, 14, None, {"pairs": 1, "three": 2})
    rig(r, "8h 5c 3h 9d")
    r.deal_next()
    assert r.legal()["double"] is None
    r = round_(purses={0: None, 1: 30})
    r.bet(1, 14, None, {"pairs": 1, "three": 2})
    rig(r, "8h 5c 8d 9d")
    r.deal_next()
    assert r.legal()["split"] == 14, "the pair has won, so nothing of the side bets is lost"


@pytest.mark.parametrize("game", house.GAMES)
def test_the_highest_max_bet_is_just_what_the_bank_can_pay(game):
    step = 2 if game == "blackjack" else 1
    for purse, others in product((0, 1, 45, 46, 400, 999, 12345, 10**9), (1, 2, 5)):
        for sides in (False, True):
            n = top_bet(game, purse, others, sides)
            assert not n or worst(game, n, sides, tie_top(purse, others, n, sides) if game == "baccarat" else 0) * others <= purse
            assert n == house.MAX_BET or worst(game, n + step, sides) * others > purse
    assert top_bet(game, None, 5, True) == house.MAX_BET


def test_the_worst_that_can_happen_is_covered():
    """The same card twice and the bank's third one of that rank, split, both hands doubled and won, for everybody."""
    n = top_bet("blackjack", 1000, 2, True)
    r = round_(players=2, max_bet=n, purses={0: 1000, 1: None, 2: None})
    for s in r.players:
        r.bet(s, n, None, {"pairs": r.side_max, "three": r.side_max})
    rig(r, "6h 6d 6c 6h 6d Tc 5c 5d Tc Td 5c 5d Tc Td Kc")
    r.deal_next()
    while not r.done:
        r.act(r.to_act, "split" if r.legal()["split"] else "double")
    assert r.nets() == dict.fromkeys(r.players, worst("blackjack", n, True)) and 0 <= r.stacks()[0] < 100
    with pytest.raises(ValueError):
        round_(players=2, max_bet=n + 2, purses={0: 1000, 1: None, 2: None})
    n = top_bet("baccarat", 1000, 2, True)
    r = round_("baccarat", players=2, max_bet=n, purses={0: 1000, 1: None, 2: None})
    for s in r.players:
        r.bet(s, n, "player", {"player_pair": r.side_max, "banker_pair": r.side_max})
    rig(r, "9h Kc 9d Ks")  # a pair on both sides, and Player wins
    r.deal_next()
    assert r.nets() == dict.fromkeys(r.players, n + 32 * r.side_max) and 0 <= r.stacks()[0]


TIES = ("Kh Kc Kd Ks 5c 5d", "9h 9c Kd Ks", "4h 4c 4d 4s")  # with six cards, short at 9, at 8 with two pairs
OTHERS = ("9h Kc 9d Ks", "Kh 9c Kd 9s", "4h Kc 4d 2s", "Kh 4c 2d 4s 5c 5d")


@pytest.mark.parametrize("sides", [False, True])
@pytest.mark.parametrize("others", [1, 2, 3, 4, 5])
def test_the_bank_never_owes_more_than_it_has_in_baccarat(others, sides):
    """Every mix of the highest bets on every spot, with and without side bets, at the highest max bet and below, against ties of every kind. stacks() raises if the bank cannot pay."""
    says = [None, *product(("player", "banker", "tie"), (False, True) if sides else (False,))]
    won = 0
    for purse in (others * 40, 1000, 72602):
        top = top_bet("baccarat", purse, others, sides)
        for max_bet in {top, max(1, top // 3), max(1, top // 20)}:
            for bets in combinations_with_replacement(says, others):
                r = round_("baccarat", others, max_bet, {0: purse, **dict.fromkeys(range(1, others + 1))}, sides)
                for s, say in enumerate(bets, 1):
                    if say and (amount := r.most(s, say[0])):
                        r.bet(s, amount, say[0], dict.fromkeys(sidebets.BETS["baccarat"], r.side_max) if say[1] else None)
                before = r.dump()
                for cards in TIES + OTHERS:
                    r = Round.load(before)
                    rig(r, cards)
                    r.deal_next()
                    r.stacks()
                    won = max(won, sum(r.nets().values()) / purse)
                    assert sum(r.nets().values()) <= r.at_stake(0) <= purse
    assert .9 < won <= 1


def test_the_tie_has_a_max_of_its_own():
    """From a real evening, in cents: 726.02 and five players. A round number, and the exact one is in nothing that is sent."""
    assert top_bet("baccarat", 72602, 5) == 14520 and tie_top(72602, 5, 14520) == 1000  # 18.15 is what could be paid
    assert [tie_top(n * 8, 1, 10**6) for n in (0, 1, 3, 9, 10, 19, 49, 50, 1999, 2000)] == [0, 1, 2, 5, 10, 10, 20, 50, 1000, 2000]
    assert tie_top(72602, 5, 700) == 700 and tie_top(None, 5, 700, True) == 700 == tie_top(72602, 1, 700, True)  # it can pay the max bet too
    r = round_("baccarat", 5, 14520, {0: 72602, 1: 300, **dict.fromkeys(range(2, 6))}, False)
    assert (r.view()["max_bet"], r.view()["tie_max"]) == (14520, 1000) and "1815" not in json.dumps({k: v for k, v in r.view().items() if k != "seals"})
    assert r.most(1, "tie") == 300 and r.most(2, "tie") == 1000 and r.most(2, "banker") == 14520
    with pytest.raises(IllegalAction, match="no_room"):
        r.bet(2, 1001, "tie")
    r.bet(2, 1000, "tie")
    assert Round.load(json.loads(json.dumps(r.dump()))).tie_max == 1000
    old = json.loads(json.dumps(round_("baccarat", 2, 40, {0: 1000, 1: None, 2: None}, False).dump()))
    old["house"] |= {"fee": 0, "game": "baccarat"}
    del old["house"]["tie_max"]  # of the version before: a tie up to the max bet, which was low enough for it
    r = Round.load(old)
    r.bet(1, 40, "tie")
    assert r.view()["tie_max"] == 40 and r.at_stake(0) == 2 * 11 * 40
    assert round_().view()["tie_max"] is None


def test_the_page_works_out_the_same_max_for_a_tie():
    """choose.js tells the bank before the deal what tie_top says at the deal."""
    if not shutil.which("node"):
        pytest.skip("needs node")
    source = (Path(house.__file__).parent / "static/choose.js").read_text()
    code = source[source.index("  const atSide ="):source.index("  const ev = el(")]
    cases = [(purse, others, n, sides) for purse, others, sides in product((None, 3, 45, 999, 12345, 72602, 10**8), (1, 2, 5), (False, True)) for top in [top_bet("baccarat", purse, others, sides)] for n in {top, top // 3, top // 20} if n]
    asked = [[None if p is None else p // o, o, n, s] for p, o, n, s in cases]
    script = f"let H, game = 'baccarat'; const sides = {{}}, house = () => H;\n{code}\nconsole.log(JSON.stringify({json.dumps(asked)}.map(([share, others, n, s]) => {{ H = {{ share, others, tie_worst: 8 * others, side_worst: {{ baccarat: 32 * others }} }}; sides.checked = s; return tieMax(n); }})));"
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [tie_top(*c) for c in cases]


@pytest.mark.parametrize("game", house.GAMES)
def test_any_round_adds_up_and_nobody_loses_more_than_they_can(game):
    rng, won, saved = random.Random(6), 0, 0
    for _ in range(1500):
        others, big = rng.randint(1, 5), rng.choice([50, 400, 3000])
        purses = {s: rng.choice([None, rng.randint(1, big)]) for s in range(others + 1)}
        if not (high := top_bet(game, purses[0], others, True)):
            continue
        r = round_(game, others, rng.randint(1, min(high, 200)), purses)
        for s in rng.choices(r.players, k=2 * others):
            spot = rng.choice(house.GAMES[game]["spots"])
            amount = rng.randint(0, r.most(s, spot))
            amount -= amount % 2 if spot == "hand" else 0
            try:
                r.bet(s, amount, spot, {b: rng.randint(0, r.side_max) for b in sidebets.BETS[game]})
            except IllegalAction:
                assert not amount or purses[s] is not None
        r.deal_next()
        first = r.view()["players"]
        while not r.done:
            assert [p["side"] for p in r.view()["players"]] == [p["side"] for p in first], "decided once"
            r.act(r.to_act, rng.choice([k for k in ("hit", "stand", "double", "split") if r.legal()[k]]))
            if rng.random() < .3:
                again = Round.load(json.loads(json.dumps(r.dump())))
                assert again.view() == r.view() and again.dump() == r.dump()
                r, saved = again, saved + 1
        nets, after = r.nets(), r.stacks()
        assert sum(after.values()) == 1000 * (others + 1)
        assert all(purses[s] is None or 1000 - after[s] <= purses[s] for s in after)
        assert all(n == sum(h["net"] for h in p["hands"]) + sum(x["net"] for x in p["side"]) for p in r.view()["players"] if game == "blackjack" and (n := nets.get(p["seat"])) is not None)
        won += sum(x > 0 for s in r.players for x in r.side_nets(s).values())
    enough(won > 50 and (saved > 50 or game == "baccarat"), (won, saved))


def test_nothing_is_told_before_the_cards_and_nothing_of_the_second_card():
    r = round_()
    r.bet(1, 10, None, {"pairs": 2, "three": 2})
    assert all(x["made"] is None and x["net"] is None for p in r.view()["players"] for x in p["side"])
    seen = set()
    for hole in ("2c", "6d", "9h", "Kc"):
        r = round_()
        r.bet(1, 10, None, {"pairs": 2, "three": 2})
        rig(r, f"8h 9c 8d {hole}")
        r.deck["salts"] = ["00" * 16] * 104
        r.deal_next()
        v = r.view()
        v.pop("seals")
        seen.add(json.dumps([v, r.legal(), house.show_time(v, 0)]))
    assert len(seen) == 1


# --- at the table ---

def opened(game="blackjack", max_bet=100, sides=True, n=3):
    t = table(n)
    host(t, "start")
    p = t.people[t.choosing["person"]]
    send(t, p, "house_open", game=game, max_bet=max_bet, sides=sides)
    due(t)
    return t


def test_the_bank_switches_them_on():
    t = opened()
    v = view(t, person(t, 1))
    assert v["house"]["side_max"] == 20 and any(x["text"].endswith("Max bet 100, with side bets") for x in v["chat"] + t.log)
    bet(t, 1, 10, sides={"pairs": 2})
    assert view(t, person(t, 2))["house"]["players"][0]["side"] == [{"bet": "pairs", "amount": 2, "made": None, "net": None}], "as open as the bets"
    assert view(t)["people"][1]["stack"] == 988
    assert code(bet, t, 2, 10, sides={"pairs": 21}) == "no_room" and code(bet, t, 2, 10, sides={"banker_pair": 1}) == "illegal"
    assert code(bet, t, 2, 10, sides={"tie": 1}) == "invalid" and code(bet, t, 2, 0, sides={"pairs": 1}) == "illegal"
    t = opened(sides=False)
    assert view(t)["house"]["side_max"] is None and code(bet, t, 1, 10, sides={"pairs": 1}) == "illegal"
    t = table()  # a page from before this says nothing of them
    host(t, "start")
    open_bank(t)
    assert view(t)["house"]["side_max"] is None


def test_a_round_with_side_bets_from_start_to_end():
    t = opened()
    rig(t.hand, "8h 9h 9c 8d 5h 8c Kc Kd")
    bet(t, 1, 10, sides={"pairs": 2, "three": 2})
    bet(t, 2, 20, sides={"pairs": 4})
    v = view(t)["house"]
    assert v["phase"] == "play" and [[x["net"] for x in p["side"]] for p in v["players"]] == [[24, -2], [-4], []]
    assert [x["stack"] for x in view(t)["people"]] == [1000, 986, 976], "chips move when the round is over"
    stand_out(t)
    # 16 and 14 against 17 lose
    v = view(t)
    assert [p["net"] for p in v["house"]["players"]] == [12, -24, 12] and [x["stack"] for x in v["people"]] == [1012, 1012, 976]
    assert [(p["bet"], p["net"], p.get("side")) for p in v["house_past"][-1]["players"]] == [(14, 12, 22), (24, -24, -4)]
    adds_up(t)
    assert not [e for e in t.events if "made" in json.dumps(e) or "twin" in json.dumps(e)], "the log would tell of cards"


def test_what_is_taken_back_and_who_leaves():
    t = opened("baccarat", n=4)
    bet(t, 1, 10, spot="player", sides={"player_pair": 5})
    bet(t, 1, 10, spot="banker")
    bet(t, 2, 10, spot="player", sides={"player_pair": 5, "banker_pair": 5})
    send(t, person(t, 2), "leave")
    assert t.hand.side_bets == {}
    bet(t, 3, 0)
    adds_up(t)


@pytest.mark.parametrize("game", house.GAMES)
def test_restarts_in_the_middle(game):
    t = table()
    host(t, "start")
    send(t, person(t, 0), "house_open", game=game, max_bet=50, sides=True)
    t = reload(t)
    due(t)
    t = reload(t)
    both = dict.fromkeys(sidebets.BETS[game], 3)
    for i in (1, 2):
        bet(t, i, 6, sides=both, **({} if game == "blackjack" else {"spot": "tie"}))
        t = reload(t)
    while t.hand:
        seen = view(t, t._actor())
        t = reload(t)
        assert view(t, t._actor())["house"] == seen["house"]
        act(t, "hit")
    adds_up(t)


def test_rounds_from_the_version_before_load():
    t = opened(sides=False)
    bet(t, 1, 10)
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("sides_on", "side_bets", "side_made"):
        del hand["house"][k]
    u = Table.load(state, hand, t.clock, NOW)
    assert view(u)["house"]["side_max"] is None and view(u)["house"] == view(t)["house"]
    bet(u, 2, 10)
    stand_out(u)
    adds_up(u)


def test_a_table_that_goes_over_to_cents_keeps_the_choice():
    t = table()
    host(t, "start")
    send(t, t.people[t.choosing["person"]], "house_open", game="baccarat", max_bet=50, sides=True)
    host(t, "settings", cents=True, stakes={"small_blind": 500, "big_blind": 1000})
    assert t.house_next["max_bet"] == 5000 and t.house_next["sides"] is True
    due(t)
    assert view(t)["house"]["side_max"] == 1000


def test_chosen_ahead_and_then_a_poorer_bank():
    t = table()
    host(t, "start")
    p = t.people[t.choosing["person"]]
    p.limit = 1000 + 1000  # 1000 in chips and 1000 more
    offer = view(t, p)["choosing"]["house"]
    assert offer["sides"]["blackjack"] < offer["most"]["blackjack"] == 250 and worst("blackjack", offer["sides"]["blackjack"], True) * 2 <= 2000
    assert code(send, t, p, "house_open", game="blackjack", max_bet=250, sides=True) == "illegal"
    send(t, p, "house_open", game="blackjack", max_bet=offer["sides"]["blackjack"], sides=True)
    p.limit = 1000  # as if they had lowered it: a smaller max bet, and the side bets stay
    due(t)
    v = view(t)["house"]
    assert v["max_bet"] == 20 and v["side_max"] == 4 and any(x["text"] == "The max bet is 20 now" for x in t.log)
    t = table()
    host(t, "start")
    p = t.people[t.choosing["person"]]
    send(t, p, "house_open", game="blackjack", max_bet=10, sides=True)
    p.limit, p.stack = 100, 100
    due(t)
    v = view(t)["house"]
    assert v["max_bet"] == 10 and v["side_max"] is None and any(x["text"] == "No side bets this time" for x in t.log)


def test_bots_bet_a_side_now_and_then():
    rng, n = random.Random(1), 0
    for game in house.GAMES:
        for _ in range(200):
            r = round_(game)
            h = {**r.view(), "most": {k: r.most(1, k) for k in house.GAMES[game]["spots"]}, "funds": None}
            m = bots.house_bet({"house": h, "table": {"stakes": {"big_blind": 10}}}, rng)
            r.bet(1, m["amount"], m.get("spot") or ("hand" if game == "blackjack" else None), m.get("sides"))
            n += bool(r.side_bets)
    assert 60 < n < 140


def test_cards_are_the_ones_of_the_packs():
    assert set(sidebets.RANKS) == {c[0] for c in CARDS}


def test_only_with_the_hosts_switch():
    t = table(side_bets=False)
    host(t, "start")
    p = t.people[t.choosing["person"]]
    offer = view(t, p)["choosing"]["house"]
    assert offer["sides"] == offer["side_worst"] == {} and view(t)["table"]["side_bets"] is False
    assert code(send, t, p, "house_open", game="blackjack", max_bet=100, sides=True) == "illegal"
    assert code(send, t, person(t, 2) if t.host != person(t, 2).id else person(t, 1), "settings", side_bets=True) == "forbidden"
    host(t, "settings", side_bets=True)
    assert view(t, p)["choosing"]["house"]["sides"] and view(reload(t))["table"]["side_bets"] is True
    # Chosen with them, and then the host turns them off: the round goes on without.
    send(t, p, "house_open", game="blackjack", max_bet=100, sides=True)
    host(t, "settings", side_bets=False)
    t.tick(NOW + 30)
    assert t.hand.max_bet == 100 and view(t)["house"]["side_max"] is None


def test_a_table_from_before_the_switch():
    state, hand = json.loads(json.dumps(table().dump()))
    del state["side_bets"]
    assert Table.load(state, hand, table().clock, NOW).side_bets is False
