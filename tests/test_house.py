"""Blackjack and baccarat with the button as the bank."""
import json
import random

import pytest

from poker import bots, house
from poker.engine import CARDS, IllegalAction
from poker.house import Round, banker_draws, points, worth
from poker.table import Clock, Refused, Table
from conftest import enough
from test_flip_roll import due, flip, send, view
from test_gamelog import check_fields, replay
from test_ledger import balanced, reload
from test_table import NOW, code, fold_out, host, make, person

GAMES = ["nlhe", "plo"]


def rig(r, cards):
    """The next cards of the deck, in order."""
    first, n = cards.split(), len(r.deck["cards"])  # the same card three times is fine here
    r.deck = {"cards": (first + CARDS * 2)[:n], "salts": r.deck["salts"], "order": list(range(n))}
    r.used = 0


def blackjack(cards, bets=(10,), cap=1000, stacks=1000):
    """Seat 0 is the bank, seats 1, 2... bet. Cards: one to each player, one to the bank, twice, and then as they are drawn."""
    r = Round.new("x", "blackjack", [(s, stacks) for s in range(len(bets) + 1)], 0, cap)
    r.bets = {s: [n, "hand"] for s, n in enumerate(bets, 1)}
    rig(r, cards)
    r.deal_next()
    return r


def legal(r):
    return [k for k in ("double", "split") if r.legal()[k]]


# --- blackjack ---

def test_worth():
    for cards, total in {"Ah Kd": (21, True), "Ah Ad": (12, True), "Ah Ad Kc": (12, False), "7h 7d 7c": (21, False), "Ah 6d": (17, True), "Kh Qd 2c": (22, False)}.items():
        assert worth(cards.split()) == total


@pytest.mark.parametrize("cards, moves, net", [
    ("Th 9c Kh 8c", ["stand"], 10),  # 20 against 17
    ("Th 9c 7h 8c", ["stand"], 0),
    ("Th 9c 6h 9d", ["stand"], -10),
    ("Th 9c 6h 9d Kc", ["hit"], -10),  # bust
    ("Th 9c 6h 9d 5c", ["hit"], 10),  # 21 stands by itself
    ("Ah 9c Kh 9d", [], 15),  # a blackjack pays 3 to 2
    ("Ah Ac Kh Kd", [], 0),  # both
    ("Th Kc Th Ad", [], -10),  # the bank has it: over at once
    ("Th 9c 7h 7c Kd", ["stand"], 10),  # the bank draws on 16 and is bust
    ("Th Ac 8h 6c", ["stand"], 10),  # and stands on a soft 17
    ("6h 9c 5h 8c Td", ["double"], 20),
    ("6h 9c 5h 8c 2d", ["double"], -20),
    ("8h 9c 8d 8c Td 3c Tc", ["split", "stand", "double"], 30),  # 18 and 21 against 17: 10 and 20
    ("Ah 9c Ad 8c Kd 5c 5h", ["split", "hit"], 20),  # 21, no blackjack, and 21: split aces are played on
])
def test_a_hand(cards, moves, net):
    r = blackjack(cards)
    for m in moves:
        r.act(1, m)
    assert r.done and r.nets() == {1: net} and r.stacks() == {0: 1000 - net, 1: 1000 + net}


def test_odd_bets_round_down_for_a_blackjack():
    assert blackjack("Ah 9c Kh 9d", [5]).nets() == {1: 7} and blackjack("Ah 9c Kh 9d", [1]).nets() == {1: 1}


def test_what_may_be_doubled_and_split():
    r = blackjack("Kh 9c Qd 8c 5c Th")
    assert legal(r) == ["double", "split"]  # ten and ten, whatever the pictures
    r.act(1, "split")
    assert legal(r) == ["double"], "one split each"
    r.act(1, "hit")
    r = blackjack("4h 9c 5d 8c 2c")
    assert legal(r) == ["double"]
    r.act(1, "hit")
    assert legal(r) == []
    with pytest.raises(IllegalAction):
        r.act(1, "double")
    with pytest.raises(IllegalAction):
        r.act(2, "stand")
    with pytest.raises(IllegalAction):
        r.act(1, "fold")
    assert legal(blackjack("8h 9c 8d 8c", [600])) == [], "not without the chips for it"


def test_the_bank_does_not_draw_when_there_is_nothing_to_play_for():
    r = blackjack("Th 2c 6h 3c Kd")
    r.act(1, "hit")
    assert r.done and len(r.sides["bank"]) == 2
    assert len(blackjack("Ah 2c Kh 3c").sides["bank"]) == 2


def test_players_act_from_the_left_of_the_bank():
    r = Round.new("x", "blackjack", [(s, 100) for s in (0, 2, 3, 5)], 3, 100)
    assert r.players == [5, 0, 2]
    for s in r.players:
        r.bet(s, 6, None)
    rig(r, "Th Th Th 9c 5h 5h 5h 8c")
    r.deal_next()
    order = []
    while not r.done:
        order.append(r.to_act)
        r.act(r.to_act, "stand")
    assert order == [5, 0, 2]


# --- the cap ---

def test_everybody_is_sure_of_an_equal_share_and_gets_what_others_leave():
    r = Round.new("x", "baccarat", [(s, 1000) for s in range(5)], 0, 100)
    assert [r.most(s, "player") for s in r.players] == [25] * 4 and r.most(1, "tie") == 2
    r.bet(1, 10, "player")
    assert r.most(2, "player") == 40 and r.room("player") == 90
    r.bet(2, 40, "player")
    assert r.most(3, "player") == r.most(4, "player") == 25 and r.most(3, "banker") == 75
    with pytest.raises(IllegalAction, match="no_room"):
        r.bet(3, 26, "player")
    r.bet(3, 0, None)
    assert r.most(4, "player") == 50 and r.most(1, "player") == 35  # may still change it
    r.bet(1, 35, "player")
    assert r.most(4, "player") == 25
    r.bet(4, 25, "player")
    assert r.room("player") == 0


def test_blackjack_bets_leave_room_for_naturals():
    r = Round.new("x", "blackjack", [(0, 1000), (1, 1000)], 0, 100)
    assert r.most(1, "hand") == 66  # which can win 99
    with pytest.raises(IllegalAction):
        r.bet(1, 65, None)  # half of it cannot be paid
    r.bet(1, 66, None)
    rig(r, "Ah 9c Kh 9d")
    r.deal_next()
    assert r.stacks() == {0: 901, 1: 1099}


def test_a_double_and_a_split_only_while_the_bank_can_pay():
    r = blackjack("8h 5h 9c 8d 6h 8c 2c 3d", [40, 20], cap=100)
    assert r._at_risk() == 60 and legal(r) == ["double", "split"] and not r.legal()["full"]
    r.act(1, "split")
    r.act(1, "stand")
    r.act(1, "stand")
    assert r.to_act == 2 and r._at_risk() == 100 and legal(r) == [] and r.legal()["full"]
    # A bust hand can win nothing any more, so the next one may double.
    r = blackjack("Th 5h 9c 6d 6h 8c Kd 3d", [66, 34], cap=151)
    assert r._at_risk() == 100 and legal(r) == []
    r.act(1, "hit")
    assert legal(r) == ["double"]


def play(r, rng):
    while not r.done:
        assert r._at_risk() <= r.cap
        moves = [k for k in ("hit", "stand", "double", "split") if r.legal()[k]]
        r.act(r.to_act, rng.choice(["split"] if "split" in moves else moves))
        if rng.random() < .3:
            again = Round.load(json.loads(json.dumps(r.dump())))
            assert again.view() == r.view() and again.dump() == r.dump()
            r = again
    return r


@pytest.mark.parametrize("game", house.GAMES)
def test_never_more_than_the_cap_and_every_chip_is_there(game):
    rng, most = random.Random(3), 0
    for _ in range(1500):
        n = rng.randint(2, 8)
        seats = [(s, rng.randint(1, 300)) for s in range(n)]
        bank = rng.randrange(n)
        r = Round.new("x", game, seats, bank, rng.randint(1, dict(seats)[bank]))
        for s in rng.choices(r.players, k=2 * n):
            spot = rng.choice(house.GAMES[game]["spots"])
            assert r.most(s, spot) >= 0
            amount = r.most(s, spot) if rng.random() < .6 else rng.randint(0, r.most(s, spot))
            r.bet(s, amount - (amount % 2 if spot == "hand" else 0), spot)
        for spot in house.GAMES[game]["spots"]:
            assert r.room(spot) >= 0
        r.deal_next()
        r, before = play(r, rng), dict(seats)
        after = r.stacks()
        assert sum(after.values()) == sum(before.values()) and min(after.values()) >= 0
        assert before[bank] - after[bank] <= r.cap
        most += before[bank] - after[bank] == r.cap
    enough(most, "never came to the edge")


@pytest.mark.parametrize("game", house.GAMES)
def test_nobody_bets_over_the_max_and_the_bank_never_pays_more_than_it_has(game):
    rng, full, tight, broke = random.Random(5), 0, 0, 0
    for _ in range(1500):
        n = rng.randint(2, 8)
        seats = [(s, rng.randint(1, 400)) for s in range(n)]
        bank, stacks = rng.randrange(n), dict(seats)
        if not (high := house.cover(game, stacks[bank], n - 1)):
            continue
        with pytest.raises(ValueError):
            Round.new("x", game, seats, bank, stacks[bank], high + 1)
        most = high if rng.random() < .5 else rng.randint(1, high)
        r = Round.new("x", game, seats, bank, stacks[bank], most)
        for s in rng.choices(r.players, k=2 * n):
            spot = rng.choice(house.GAMES[game]["spots"])
            limit, wish = r.most(s, spot), min(most, stacks[s])
            wish -= wish % 2 if spot == "hand" else 0
            assert 0 <= limit <= wish and (spot == "tie" or limit == wish), "the max bet is always good"
            with pytest.raises(IllegalAction):
                r.bet(s, limit + 2, spot)
            full, tight = full + (limit == most), tight + (limit < wish)
            r.bet(s, limit if rng.random() < .7 else 0, spot)
        assert r.left()[bank] == stacks[bank]
        r.deal_next()
        r = play(r, rng)
        after = r.stacks()
        assert sum(after.values()) == sum(stacks.values()) and min(after.values()) >= 0
        broke += not after[bank]
    enough(full > 100 and (tight > 100 and broke or game == "blackjack"), (full, tight, broke))


def test_a_max_bet_is_the_only_limit_while_the_bank_has_enough():
    r = Round.new("x", "blackjack", [(s, 1000) for s in range(6)], 0, 1000, 50)
    for s in r.players:
        assert r.most(s, "hand") == 50
        r.bet(s, 50, None)
    # Everybody splits, doubles both hands and wins: just what the bank has.
    rig(r, " ".join(["8h"] * 5 + ["9c"] + ["8d"] * 5 + ["7c"] + ["3h 3d Tc Td"] * 5 + ["Kc"]))
    r.deal_next()
    while not r.done:
        assert not r.legal()["full"]
        r.act(r.to_act, "split" if r.legal()["split"] else "double")
    assert r.nets() == {s: 200 for s in r.players} and r.stacks()[0] == 0


def test_only_doubles_splits_and_ties_can_be_too_much_for_the_bank():
    r = Round.new("x", "blackjack", [(0, 90), *((s, 1000) for s in (1, 2, 3))], 0, 90, 20)
    for s in r.players:
        r.bet(s, 20, None)
    rig(r, "8h 8h Th 9c 8d 8d Td 8c 3h 4h 5h 6h")
    r.deal_next()
    r.act(1, "split")
    assert r._at_risk() == 80 and not r.legal()["double"] and r.legal()["full"]
    r = Round.new("x", "baccarat", [(s, 1000) for s in range(4)], 0, 300, 50)
    assert [r.most(1, k) for k in ("player", "banker", "tie")] == [50, 50, 18]  # 200 without the 50 each of the other two
    r.bet(1, 0, None)
    assert r.most(2, "tie") == 18, "who passed may still change it"
    r.bet(2, 18, "tie")
    assert [r.most(s, "player") for s in r.players] == [50] * 3 and r.most(3, "tie") == 4
    r.bet(1, 50, "player")
    r.bet(3, 50, "banker")
    with pytest.raises(IllegalAction, match="no_room"):
        r.bet(3, 5, "tie")


def test_the_deck_lasts_for_a_full_table_that_only_hits():
    for _ in range(300):
        r = Round.new("x", "blackjack", [(s, 1000) for s in range(10)], 0, 1000)
        for s in r.players:
            r.bet(s, 10, None)
        r.deck["order"].sort(key=lambda i: worth([r.deck["cards"][i]])[0] % 11)  # the small ones first
        r.deal_next()
        while not r.done:
            r.act(r.to_act, "split" if r.legal()["split"] else "hit")
        assert r.used < 104 and len(set(r.deck["order"][:r.used])) == r.used


# --- baccarat ---

def baccarat(cards, *bets, cap=1000):
    r = Round.new("x", "baccarat", [(s, 1000) for s in range(len(bets) + 1)], 0, cap)
    for s, (n, spot) in enumerate(bets, 1):
        r.bet(s, n, spot)
    rig(r, cards)
    r.deal_next()
    assert r.done
    return r


ALL = (20, "player"), (20, "banker"), (20, "tie")


@pytest.mark.parametrize("cards, sides, nets", [  # player, banker, player, banker, then the third ones
    ("9h 3c Kh 4c", (2, 2), (20, -20, -20)),  # a natural: nobody draws
    ("Kh 3c 6h 4c", (2, 2), (-20, 19, -20)),  # 6 stands, 7 stands
    ("Kh 3c 6h 2c 4d", (2, 3), (-20, 19, -20)),  # the player stood, so the banker draws on 5: 9
    ("Kh 3c 6h 2c Ad", (2, 3), (0, 0, 160)),  # 6 and 6
    ("Kh Kc 2h 6c 2d", (3, 2), (-20, 19, -20)),  # the banker wins with 6
    ("Kh Kc 2h 2c 8d 8c", (3, 3), (0, 0, 160)),  # a tie at 0 is one like any other
    ("Kh Kc Ah Kd Ad 2c", (3, 3), (0, 0, 160)),
    ("Kh Kc 2h 2c Ad Ac", (3, 3), (0, 0, 160)),
    ("Kh Kc 2h 3c 8d", (3, 2), (-20, 19, -20)),  # 3 does not draw against an 8. 0 against 3
])
def test_baccarat(cards, sides, nets):
    r = baccarat(cards, *ALL)
    assert (len(r.sides["player"]), len(r.sides["banker"])) == sides and tuple(r.nets().values()) == nets


def test_the_commission_is_rounded_for_the_bank_and_a_bet_of_1_wins_1():
    for n, wins in {1: 1, 2: 1, 3: 2, 10: 9, 19: 18, 20: 19, 21: 19, 25: 23, 50: 47, 1000: 950}.items():
        r = baccarat("Kh 3c 6h 4c", (n, "banker"))
        assert r.nets() == {1: wins} and r.stacks()[0] == 1000 - wins and r.view()["fee"] == 5
    assert baccarat("9h 3c Kh 4c", (3, "banker"), (3, "player")).nets() == {1: -3, 2: 3}


@pytest.mark.parametrize("cards, nets", [  # as test_baccarat was until December 29
    ("Kh 3c 6h 4c", (-20, 20, -20)), ("Kh 3c 6h 2c Ad", (0, 0, 180)), ("Kh Kc 2h 2c 8d 8c", (20, -20, 220)), ("Kh Kc Ah Kd Ad 2c", (20, -20, 220)), ("Kh Kc 2h 2c Ad Ac", (0, 0, 220))])
def test_a_round_from_before_the_commission_is_paid_by_its_own_rules(cards, nets):
    r = Round.new("x", "baccarat", [(s, 1000) for s in range(4)], 0, 1000, 20, dict.fromkeys(range(4)))
    for s, spot in enumerate(("player", "banker", "tie"), 1):
        r.bet(s, 20, spot)
    d = json.loads(json.dumps(r.dump()))
    del d["house"]["fee"]
    r = Round.load({"v": 1, "house": {**d["house"], "game": "baccarat"}})
    assert r.fee == r.view()["fee"] == 0 and r.at_stake(0) == 3 * 11 * 20
    r = Round.load(json.loads(json.dumps(r.dump())))  # saved once more by this version
    rig(r, cards)
    r.deal_next()
    assert tuple(r.nets().values()) == nets and Round.load(r.dump()).nets() == r.nets()


def test_a_version_without_the_commission_cannot_read_such_a_round():
    """After a rollback it is called off, and nothing is paid by the wrong rules: that version needs `game`, and cancels what it cannot load (server._load). Blackjack goes on there."""
    r = baccarat("Kh 3c 6h 4c", (100, "banker"))
    assert "game" not in r.dump()["house"] and Round.load(r.dump()).nets() == {1: 95} and Round.load(r.dump()).game == "baccarat"
    assert Round.new("x", "blackjack", [(0, 100), (1, 100)], 0, 100).dump()["house"]["game"] == "blackjack"


def test_the_bankers_third_card():
    draws = {0: "0123456789", 1: "0123456789", 2: "0123456789", 3: "012345679", 4: "234567", 5: "4567", 6: "67", 7: ""}
    for total, thirds in draws.items():
        assert "".join(str(t) for t in range(10) if banker_draws(total, t)) == thirds
        assert banker_draws(total, None) == (total <= 5)
    assert points(["Kh", "7c", "8d"]) == 5


# --- at the table ---

def table(n=3, **over):
    return make(n, **{"games": GAMES, "choice": "hand", "house": True, "side_bets": True, **over})


def open_bank(t, game="blackjack", max_bet=100, now=NOW, p=None):
    p = p or t.people[t.choosing["person"]]
    send(t, p, "house_open", now, game=game, max_bet=max_bet)
    due(t, max(now, t.next_at or 0))
    return p


def bet(t, i, amount, now=NOW, **m):
    return send(t, person(t, i), "house_bet", now, hand=t.hand_id, amount=amount, **m)


def act(t, action, now=NOW, p=None):
    return send(t, p or t._actor(), "house_act", now, turn_id=t.turn_id, action=action)


def stand_out(t, now=NOW):
    while t.hand:
        act(t, "stand", now)


def adds_up(t, now=NOW):
    balanced_round(t)
    check_fields(t.events)
    lines, wrong = replay(t.events)
    assert not wrong and [x for x in lines if not x["left"]] == [x for x in view(t, now=now)["ledger"] if not x["left"]]


def balanced_round(t):
    v = view(t)
    assert sum(x["net"] for x in v["ledger"]) == 0 and all(x["stack"] >= 0 for x in v["ledger"])
    if not t.hand:
        balanced(t)


def test_off_until_the_host_allows_it():
    t = table(house=False)
    host(t, "start")
    p = t.people[t.choosing["person"]]
    assert view(t)["choosing"]["house"] is None and code(send, t, p, "house_open", game="blackjack", max_bet=100) == "illegal"
    host(t, "settings", house=True)
    assert view(t)["choosing"]["house"] == {"games": ["blackjack", "baccarat"], "min": 10, "max": house.MAX_BET, "most": {"blackjack": house.MAX_BET, "baccarat": house.MAX_BET}, "usual": 100, "quick": [50, 100, 250], "wait": 0, "others": 2, "edge": house.EDGE, "share": None, "worst": {"blackjack": 8, "baccarat": 2}, "tie_worst": 16,
                                               "sides": {"blackjack": house.MAX_BET, "baccarat": house.MAX_BET}, "side_worst": {"blackjack": 76, "baccarat": 64}}
    assert code(send, t, person(t, 1), "house_open", game="blackjack", max_bet=100) == "forbidden"
    for n in (8, 51):
        assert code(send, t, p, "house_open", game="blackjack", max_bet=n) == "illegal"
    for bad in ({"game": "nlhe", "max_bet": 100}, {"game": "blackjack"}, {"game": "blackjack", "max_bet": 0}, {"game": "blackjack", "max_bet": house.MAX_BET + 2}, {"game": "blackjack", "cap": 100}):
        assert code(send, t, p, "house_open", **bad) == "invalid"
    host(t, "settings", house=False)
    assert code(send, t, p, "house_open", game="blackjack", max_bet=100) == "illegal"


def test_a_table_with_one_game_asks_for_the_bank():
    t = table(games=["nlhe"])
    host(t, "start")
    assert t.choosing and view(t)["choosing"]["games"] == ["nlhe"]
    host(t, "settings", house=False)
    assert not t.choosing


def test_a_round_from_start_to_end():
    t = table()
    host(t, "start")
    p = open_bank(t)
    assert p is person(t, 0) and t.button == 0
    v = view(t, person(t, 1))
    h = v["house"]
    assert v["hand"] is None and h["phase"] == "bets" and (h["cap"], h["room"], h["max_bet"]) == (None, None, 100) and h["deadline"] == (NOW + 20) * 1000 and h["most"] == {"hand": 100}
    assert [x["stack"] for x in v["people"]] == [1000, 1000, 1000], "the bank keeps its chips in front of it"
    assert view(t, p)["house"]["most"] is None
    assert code(bet, t, 0, 10) == "forbidden" and code(bet, t, 1, 102) == "no_room" and code(bet, t, 1, 101) == "illegal" and code(bet, t, 1, 5, spot="tie") == "illegal"
    rig(t.hand, "Th 9h 9c 7h 8d 8c 4d")
    bet(t, 1, 50)
    assert [x["stack"] for x in view(t)["people"]] == [1000, 950, 1000]
    bet(t, 2, 100)
    v = view(t, person(t, 1))
    assert v["house"]["phase"] == "play" and v["timer"]["seat"] == 1 and v["house"]["legal"] == {"hit": True, "stand": True, "double": 50, "split": None, "full": False, "book": "stand"}
    assert view(t, person(t, 2))["house"]["legal"] is None and "legal" not in v and v["timer"]["deadline"] == int((NOW + 30 + house.PAUSE) * 1000)
    assert v["house"]["cards"][1] == {"down": True}
    assert code(act, t, "stand", p=person(t, 2)) == "not_your_turn" and code(act, t, "split") == "illegal"
    assert code(send, t, person(t, 1), "act", turn_id=t.turn_id, action="fold") == "illegal"
    with pytest.raises(Refused, match="illegal"):
        send(t, person(t, 1), "roll_offer", turn_id=t.turn_id, call=50)
    old = t.turn_id
    act(t, "hit")
    assert code(send, t, person(t, 2), "house_act", turn_id=old, action="stand") == "stale"
    act(t, "stand")
    v = view(t)
    assert not t.hand and v["house"]["phase"] == "done" and v["hand"] is None
    assert [x["stack"] for x in v["people"]] == [950, 1050, 1000] and [x["net"] for x in v["house"]["players"]] == [50, 0, -50]
    line = v["house_past"][-1]
    assert (line["bank"], line["won"], line["max_bet"], line["after"]) == ("P0", -50, 100, None) and [x["net"] for x in line["players"]] == [50, 0]
    assert not v["history"] and "loses 50" in t.log[-1]["text"]
    adds_up(t)
    # The button goes on, and the next one is asked again. A poker hand clears the round.
    assert t.people[t.choosing["person"]] is person(t, 1)
    due(t, NOW + 60)
    assert t.hand.game == "nlhe" and t.button == 1 and view(t)["house"] is None
    fold_out(t, NOW + 60)
    adds_up(t)


def test_what_nobody_bets_on_is_over():
    t = table()
    host(t, "start")
    open_bank(t)
    bet(t, 1, 0)
    bet(t, 2, 0)
    assert not t.hand and not t.house_past and view(t)["house"]["phase"] == "done" and "nobody bet" in t.log[-1]["text"]
    adds_up(t)


def test_time_for_the_bets_runs_out():
    t = table()
    host(t, "start")
    open_bank(t, "baccarat")
    bet(t, 2, 10, spot="player")
    bet(t, 2, 30, spot="banker")  # changed
    due(t, NOW + 19.9)
    assert t.hand
    due(t, NOW + 20)
    assert not t.hand and not person(t, 1).sitting_out
    assert [(x["person"], x["bet"]) for x in t.house_past[-1]["players"]] == [(person(t, 2).id, 30)]
    adds_up(t)


def test_nobody_waits_for_who_is_away():
    t = table()
    host(t, "start")
    open_bank(t)
    t.set_online(person(t, 2).id, False, NOW)
    bet(t, 1, 10)
    assert not t.hand or not t.hand.betting


def test_the_turn_clock_stands_and_sits_out():
    t = table()
    host(t, "start")
    open_bank(t)
    rig(t.hand, "Th Th 9c 5h 5h 8c")
    bet(t, 1, 10)
    bet(t, 2, 10)
    p = t._actor()
    due(t, t._turn_ends())
    assert p.sitting_out and p.bank == 0 and t._actor() is person(t, 2)
    assert [e["by"] for e in t.events if e["event"] == "house_act"][-1] == "clock"


@pytest.mark.parametrize("how", ["leave", "kick"])
def test_people_leaving(how):
    def go(i):
        host(t, "kick", person=person(t, i).id) if how == "kick" else send(t, person(t, i), "leave")
    t = table(5)
    host(t, "start")
    open_bank(t)
    bet(t, 1, 10)
    go(1)  # before the cards: the bet goes back
    assert t.hand.bets == {1: None}
    rig(t.hand, "Th Th Th 9c 5h 5h 5h 8c")
    for i in (2, 3, 4):
        bet(t, i, 10)
    go(3)  # not their turn yet
    assert t._actor() is person(t, 2)
    go(2)
    assert t._actor() is person(t, 4)
    act(t, "stand")
    assert [len(t.people), len(t.gone)] == [2, 3] and sorted(g["stack"] for g in t.gone) == [990, 990, 1000]
    adds_up(t)


def test_the_bank_leaves_and_still_pays():
    t = table(3)
    host(t, "start")
    fold = open_bank(t)
    bet(t, 1, 10)
    rig(t.hand, "Th Th 9c 9h 9h 8c")
    bet(t, 2, 20)
    send(t, fold, "leave")
    assert t.hand and t.watchers[t.host].name == "P0"  # the host, without a seat
    stand_out(t)
    assert t.gone[-1]["stack"] == 970 and person(t, 1).stack == 1010
    adds_up(t)


def test_chips_from_outside_wait_for_the_end():
    t = table()
    host(t, "start")
    open_bank(t)
    host(t, "set_stack", person=person(t, 1).id, stack=5000)
    host(t, "rebuy", amount=100)
    assert person(t, 1).stack == 1000 and person(t, 0).stack == 1000
    bet(t, 1, 10)
    bet(t, 2, 10)
    stand_out(t)
    assert person(t, 1).stack == 5000
    adds_up(t)


@pytest.mark.parametrize("game", house.GAMES)
def test_restarts_anywhere(game):
    t, now = table(4), NOW
    host(t, "start")
    send(t, person(t, 0), "house_open", game=game, max_bet=50)
    t = reload(t)
    due(t)
    t = reload(t)
    assert t.hand.game == game and view(t)["house"]["deadline"] == (NOW + 20) * 1000
    spot = {} if game == "blackjack" else {"spot": "tie"}
    for i in (1, 2, 3):
        bet(t, i, 6, **spot)
        t = reload(t)
    while t.hand:
        seen = view(t, t._actor())
        t = reload(t)
        after = view(t, t._actor())
        assert after["house"] == seen["house"] and after["turn_id"] == seen["turn_id"]
        act(t, "hit")
    last = view(t)["house"]
    t = reload(t)
    assert view(t)["house"] == last and len(view(t)["house_past"]) == 1
    adds_up(t, now)


def test_a_broken_round_gives_everything_back():
    """Also what an older version does after a rollback, and a restored backup: they cannot read it."""
    t = table()
    host(t, "start")
    open_bank(t)
    bet(t, 1, 50)
    state, _ = json.loads(json.dumps(t.dump()))
    u = Table.load(state, None, t.clock, NOW)
    u.void_hand(NOW)
    assert [p.stack for p in u.people.values()] == [1000] * 3 and u.status == "paused" and view(u)["house"] is None
    adds_up(u)


def test_an_update_waits_for_the_round():
    t = table()
    host(t, "start")
    open_bank(t)
    t.hold(True, NOW)
    assert t.busy(NOW)
    bet(t, 1, 10)
    bet(t, 2, 10)
    stand_out(t)
    assert t.busy(NOW)  # the end is being shown
    due(t, NOW + 600)
    assert not t.hand and not t.busy(NOW + 600)


def test_side_games_and_the_rotation_do_not_see_it():
    t = table(3, side="stand", side_amount=5, bounty_card=10)
    host(t, "start")
    open_bank(t)
    assert t.round is None
    bet(t, 1, 10)
    bet(t, 2, 10)
    stand_out(t)
    assert t.round is None and t.games[t.game_index] == "nlhe"
    flip(t, [0, 1], now=t.own_until)
    assert t.history[-1]["kind"] == "flip"
    adds_up(t)


def test_once_around_asks_the_next_one_after_a_bank():
    t, now = table(3, choice="orbit"), NOW
    host(t, "start")
    open_bank(t)
    bet(t, 1, 0)
    bet(t, 2, 0)
    assert t.people[t.choosing["person"]] is person(t, 1)
    send(t, person(t, 1), "choose_game", game="plo")
    asked = []
    for n in range(4):
        now += 60
        due(t, now)
        asked.append(bool(t.choosing))
        if t.hand:
            fold_out(t, now)
    assert asked[:2] == [False, False]


def test_the_plan_is_dropped_when_the_bank_goes_before_the_deal():
    t = table(4)
    host(t, "start")
    open_bank(t)
    for i in (1, 2, 3):
        bet(t, i, 0)
    send(t, person(t, 1), "house_open", game="baccarat", max_bet=50)
    send(t, person(t, 1), "sit_out")
    due(t, NOW + 30)
    assert t.hand.game == "nlhe" and t.button == 2


def test_the_bank_has_what_it_has_at_the_deal():
    """With a limit of its own it opens for less when chips went since it was chosen: with a usual size, not the most it can pay."""
    t = table()
    host(t, "start")
    person(t, 1).limit = 12_000
    open_bank(t)
    bet(t, 1, 0)
    bet(t, 2, 0)
    send(t, person(t, 1), "house_open", game="baccarat", max_bet=800)
    person(t, 1).limit = 1110  # 1000 and 110 more: 555 for each of two
    due(t, NOW + 30)
    assert t.hand.max_bet == 500 and view(t, person(t, 2))["house"]["most"] == {"player": 500, "banker": 500, "tie": 50}
    assert any("max bet is 500 now" in x["text"] for x in t.log)
    adds_up(t)


def test_a_bank_that_can_no_longer_pay_everybody_deals_poker():
    t = table()
    host(t, "start")
    send(t, person(t, 0), "house_open", game="blackjack", max_bet=100)
    person(t, 0).stack = person(t, 0).bought_in = person(t, 0).limit = 2
    due(t)
    assert t.hand.game == "nlhe" and t.button == 0 and not t.house_next


def test_all_in_against_a_bank_with_cents():
    t = table(cents=True)
    host(t, "start")
    open_bank(t, max_bet=332)
    rig(t.hand, "Ah 2c 9c Kh 3c 8c Kd")
    assert view(t, person(t, 1))["house"]["max_bet"] == 332
    bet(t, 1, 332)
    bet(t, 2, 332)
    assert view(t)["house"]["players"][0]["hands"][0]["bet"] == 332
    stand_out(t)
    assert person(t, 1).stack == 100_000 + 498
    adds_up(t)


def test_bots_play_a_whole_evening():
    t, now, rng = table(5, side="squid", side_amount=5), NOW, random.Random(8)
    t.clock = Clock()
    host(t, "start")
    games = []
    while len(t.house_past) < 20:
        due(t, now)
        busy = False
        for p in list(t.people.values()):
            v = json.loads(json.dumps(view(t, p, now)))
            if bots.asked(v):
                m = bots.reply(v, rng)
                if (v["choosing"] or {}).get("yours") and v["choosing"]["house"] and not v["choosing"]["house"]["wait"] and rng.random() < .8:  # none for who has too few chips to host
                    m = {"type": "house_open", "game": rng.choice(v["choosing"]["house"]["games"]), "max_bet": v["choosing"]["house"]["usual"]}
                    games.append(m["game"])
                t.command(p.id, m, now)
                busy = True
        if not busy:
            now = max(now + .01, t.next_event(now) or now)
    assert set(games) == set(house.GAMES)
    adds_up(t, now)


@pytest.mark.parametrize("vote", [False, True])
def test_a_flip_asked_for_in_a_round_comes_after_it(vote):
    t = table(4)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "5h 5c 4c 9c 6h 5d 4d 8c Kd 2c 2d 2h 3c 3d Th Tc")  # nobody has a blackjack, which could end it at once
    for i in (1, 2, 3):
        bet(t, i, 10)
    send(t, person(t, 1 if vote else 0), "flip_start", amount=50)
    due(t)
    v = view(t)
    assert v["flip"] is None and v["flip_next"] == 50 and v["flip_by"]["vote"] is vote and v["house"]["phase"] == "play"
    t = reload(t)
    stand_out(t)
    due(t)
    v = view(t)
    assert v["flip"]["amount"] == 50 and v["choosing"] is None and v["house"]["phase"] == "done", "the round stays on the table under the question"
    for i in range(4):
        if t.flip and view(t, person(t, i))["flip"]["yours"] is None:
            send(t, person(t, i), "flip_join", yes=True)
    due(t, t.own_until)
    assert t.history[-1]["kind"] == "flip" and view(t)["house"] is None
    adds_up(t)


def test_bombs_and_two_boards_for_the_whole_round_end_with_a_bank():
    """As the next one with the button is asked again anyway."""
    t = table(3, choice="orbit", games=["nlhe", "plo"], bomb=5, double=True)
    host(t, "start")
    send(t, person(t, 0), "choose_game", game="nlhe", bomb=True, double=True)
    due(t)
    assert t.hand.bomb and t.bombing and t.doubling
    t.orbit = None  # the next one is asked
    now = NOW + 60
    fold_out(t, now)
    due(t, now)
    while not t.choosing:
        now += 1
        due(t, now)
    assert view(t, t.people[t.choosing["person"]], now)["choosing"].keys() == {"seat", "deadline", "games", "bomb", "double", "house", "ofc", "yours", "pressed"}
    open_bank(t, max_bet=40, now=now)
    due(t, max(now, t.next_at or 0))
    assert t.round_now and not t.bombing and not t.doubling
    adds_up(t, now)


def test_going_broke_in_a_round_holds_the_next_hand_for_a_rebuy():
    t = table(3, stack=100)
    host(t, "start")
    open_bank(t, max_bet=32)
    rig(t.hand, "Th 9h 9c 6h 8d 8c Kd")
    bet(t, 1, 32)
    person(t, 1).stack, t.hand.start[0][1] = 32, 32  # as much as they have
    person(t, 1).bought_in = 32
    bet(t, 2, 0)
    act(t, "hit")
    assert t.round_now is None and person(t, 1).stack == 0
    end = t.next_at
    assert t._deal_at() == end + t.clock.broke and person(t, 1) in t._broke()
    now = end + 1
    send(t, person(t, 1), "rebuy", now, amount=100)
    host(t, "rebuy_answer", now, person=person(t, 1).id, ok=True)
    assert person(t, 1).stack == 100 and t._deal_at() == end


def test_who_runs_out_of_time_in_a_round_is_away_and_playing_brings_them_back():
    t = table(3)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "5h 5c 9c 6h 5d 8c Kd 2c 2d 2h 3c 3d Th Tc")
    bet(t, 1, 10)
    bet(t, 2, 10)
    now = NOW + 200
    first = t._actor()
    due(t, now)
    assert first.id in t.quiet and view(t)["people"][first.seat]["away"]
    other = t._actor()
    assert other is not first and t.deadline - now >= t.act_seconds, "nobody else has less time for it"
    due(t, now + 200)
    assert t.round_now is None and other.timed_out
    # both sit out, so nothing is dealt. A proposal for a flip is a sign of life as well
    send(t, first, "flip_start", now + 201, amount=10)
    assert not first.sitting_out and not first.timed_out and not view(t, now=now + 201)["people"][first.seat]["away"]


def test_a_split_hand_after_the_time_ran_out_has_little_time_and_acting_gives_it_back():
    t = table(3)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "8h 5c 8d 6h 2c 3c 4d 5d 6c 2d 2h 3h Th Tc")
    bet(t, 1, 10)
    bet(t, 2, 0)
    act(t, "split")
    p, now = t._actor(), NOW + 200
    due(t, now)
    assert p.timed_out and t._actor() is p and t.deadline == now + t.clock.again, "the second hand"
    send(t, p, "house_act", now + 1, turn_id=t.turn_id, action="hit")
    assert not p.timed_out and p.id not in t.quiet
    if t._actor() is p:
        assert t.deadline >= now + 1 + t.act_seconds
    adds_up(t, now + 1)


@pytest.mark.parametrize("game", house.GAMES)
def test_a_round_saved_before_there_was_a_max_bet_is_played_to_its_end(game):
    def aged(t):  # as the version with only a cap left it
        state, hand = json.loads(json.dumps(t.dump()))
        for d in (hand and hand["house"], state["house_next"]):
            (d or {}).pop("max_bet", None)
        if hand:
            hand["house"] |= {"fee": 0, "game": game}
        return Table.load(state, hand, t.clock, NOW)
    t = table()
    host(t, "start")
    send(t, person(t, 0), "house_open", game=game, max_bet=100)
    t.house_next["cap"] = 300
    t = aged(t)
    due(t)
    v = view(t, person(t, 1))
    assert (v["house"]["cap"], v["house"]["max_bet"]) == (300, None) and v["people"][0]["stack"] == 700
    spot = {} if game == "blackjack" else {"spot": "player"}
    assert v["house"]["most"]["hand" if game == "blackjack" else "player"] == (100 if game == "blackjack" else 150)
    bet(t, 1, 100, **spot)
    t = aged(t)
    bet(t, 2, 20, **spot)
    t = aged(t) if t.hand else t
    stand_out(t)
    assert len(t.house_past) == 1 and view(t)["house"]["phase"] == "done"
    adds_up(t)


def test_the_log_of_an_old_round_still_adds_up():
    t = table()
    host(t, "start")
    open_bank(t)
    rig(t.hand, "Th 9c 9h 8c")
    bet(t, 1, 50)
    bet(t, 2, 0)
    stand_out(t)
    old = [{k: v for k, v in e.items() if k != "max_bet"} for e in t.events]
    for e in old:
        if e["event"] in ("house_deal", "house_choice"):
            e["cap"] = 300
    assert not replay(old)[1]
    next(e for e in old if e["event"] == "house_deal")["cap"] = 40
    assert replay(old)[1], "a bank that lost more than its cap must be found"


def test_a_change_to_cents_before_the_deal_takes_the_max_bet_along():
    t = table()
    t.house_next = {"game": "blackjack", "max_bet": 50, "cap": 1000}
    host(t, "settings", cents=True, stakes=t.stakes)
    assert t.house_next == {"game": "blackjack", "max_bet": 5000, "cap": 100_000}


@pytest.mark.parametrize("big, stack, others, usual, quick", [
    (10, 1000, 5, 50, [20, 50, 100]), (2, 200, 5, 10, [4, 10, 20]), (2, 200, 1, 50, [20, 50, 100]), (5, 500, 5, 20, [10, 20, 50]),
    (20, 30, 5, 20, [20, 40, 100]), (1, 3, 1, 2, [2, 4, 10]), (2, 100_000, 2, 50, [20, 50, 100]),
])
def test_the_sizes_offered(big, stack, others, usual, quick):
    t = table()
    t.stakes["big_blind"] = big
    offer = t._max_bets(stack, others)
    assert t._max_bets(9, 2, 1) is None and t._max_bets(9, 2, 7)["games"] == ["baccarat"] and t._max_bets(9, 2, 16)["games"] == ["blackjack", "baccarat"]  # 2 each, for a split with both doubled
    assert (offer["usual"], offer["quick"]) == (usual, quick) and all(n % 2 == 0 and offer["min"] <= n <= offer["max"] for n in quick)


def test_bots_play_blackjack_by_the_book():
    """What the Book button says, whatever the cards."""
    assert all(bots.house_act({"house": {"legal": {"book": move}}}) == move for move in ("hit", "stand", "double", "split"))
