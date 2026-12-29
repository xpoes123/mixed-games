"""Hand-built NLHE and PLO cases. Expected numbers are worked out from the rules, not read from the engine.

Seats are 1..n with the button on n, so seat 1 is the small blind. Heads-up, seat 2 is the button and small blind.
Blinds are 5 and 10.
"""
import hashlib
import inspect
import json

import pytest

from poker import engine
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import BOARD, GAMES, ORDER, READY, SEATS, Stakes
from poker.games import game as game_of

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
OFF = {"fold": False, "check": False, "call": None, "raise": None, "draw": None, "draw_keep": False}
DRY = "2c7d9hJs4c"  # no straight or flush for the hands used with it


def split(cards):
    return [cards[i:i + 2] for i in range(0, len(cards), 2)]


def choose_cards(hand, rng=None):
    """The step of a street on which players only pick from their own cards. True if it was one. Without `rng` the first cards go."""
    if hand.to_pass:  # any of them, in any order
        seat = rng.choice(hand.to_pass) if rng else hand.to_pass[0]
        pick, many = hand.legal(seat)["pick"], next(len(p["cards"]) for p in hand.view(None)["players"] if p["seat"] == seat)
        hand.act(seat, pick["do"], cards=rng.sample(range(many), pick["count"]) if rng else list(range(pick["count"])))
        return True
    if hand.waiting == "bids":  # and those of an auction. Equal bids are drawn with `rng` too, so that a seed always gives the same hand
        for seat in hand.unsaid():
            hand.bid(seat, rng.choice([0, 0, rng.randint(0, hand.may_bid(seat)), hand.may_bid(seat)]) if rng else 0)
        order = rng.sample(hand.seats, len(hand.seats)) if rng else list(hand.seats)
        hand.close_bids(sorted(order, key=lambda seat: -hand.own_bid(seat)))
        return True
    if hand.waiting in ("look", "throw"):
        hand.deal_next()
        return True
    if lots := hand.legal().get("take"):
        hand.act(hand.to_act, "take", cards=[rng.choice(lots) if rng else lots[0]])
        return True
    return False


def drawable(legal):
    """The places of the cards a draw may throw away. Two that were picked in a split stay."""
    first = legal["draw"].get("from", 0)
    return range(first, first + legal["draw"]["max"])


def rig(holes, board=DRY, stacks=None, game="nlhe"):
    """A hand with a chosen deck. The only way in is a dump, which production never takes from outside."""
    n = len(holes)
    d = Hand.new("h", game, [(i + 1, 1000) for i in range(n)], n, Stakes()).dump()
    d["seats"] = [[i + 1, s] for i, s in enumerate(stacks or [1000] * n)]
    top = [c for round_ in zip(*map(split, holes)) for c in round_] + split(board)
    assert len(set(top)) == len(top)
    d["decks"][0]["cards"] = top + [c for c in CARDS if c not in top]
    d["decks"][0]["order"] = list(range(52))
    return Hand.load(d)


def play(hand, *moves):
    """'2 raise 30' style moves."""
    for move in moves:
        seat, action, *amount = move.split()
        hand.act(int(seat), action, *map(int, amount))
    return hand


def check_down(hand):
    while not hand.done:
        hand.act(hand.to_act, "check")
    return hand


def player(hand, seat, viewer=None):
    return next(p for p in hand.view(viewer)["players"] if p["seat"] == seat)


def cards(hand, seat, viewer=None):
    return [c.get("card", "down") for c in player(hand, seat, viewer)["cards"]]


def shows(hand):
    return [(e["type"], e["seat"]) for e in hand.view(None)["log"] if e["type"] in ("show", "muck")]


# ---- blinds and order

def test_heads_up_button_posts_small_blind_and_acts_first_then_last():
    h = rig(["AsAh", "KsKh"])
    assert [(e["seat"], e["amount"]) for e in h.view(None)["log"] if e["type"] == "blind"] == [(1, 10), (2, 5)]
    assert h.to_act == 2 and h.legal()["call"] == 5
    play(h, "2 call")
    assert h.to_act == 1 and h.legal()["check"] and h.legal()["raise"]["kind"] == "raise"  # big blind's option
    play(h, "1 check")
    assert h.to_act == 1 and h.view(None)["street"] == "flop" and h.legal()["raise"]["kind"] == "bet"


def test_order_with_button_in_the_middle():
    h = Hand.new("h", "nlhe", [(6, 500), (1, 500), (4, 500), (2, 500)], 4, Stakes())
    assert [p["seat"] for p in h.view(None)["players"]] == [6, 1, 2, 4]
    assert h.to_act == 2


def test_everyone_folds_to_big_blind():
    h = play(rig(["AsAh", "7h2d", "KsKh"]), "3 fold", "1 fold")
    assert h.stacks() == {1: 995, 2: 1005, 3: 1000}
    assert shows(h) == [] and cards(h, 2) == ["down", "down"] and cards(h, 1) == []


def test_short_big_blind_costs_others_a_full_blind():
    h = rig(["7h3d", "AsAh", "KsKh"], stacks=[1000, 4, 1000])
    assert h.legal()["call"] == 10 and h.legal()["raise"]["min"] == 20
    play(h, "3 call")
    assert h.to_act == 1 and h.legal()["call"] == 5
    play(h, "1 fold")  # main 4+4+4 to seat 2, side 1+1 to seat 3, 5 uncalled back
    assert h.stacks() == {1: 995, 2: 12, 3: 997}


def test_short_big_blind_with_everyone_else_folded_costs_nothing_more():
    # Small blind 5 already covers the 4: no decision left, the odd 1 comes back.
    h = play(rig(["KsKh", "AsAh", "7h3d"], stacks=[1000, 4, 1000]), "3 fold")
    assert h.done and h.stacks() == {1: 996, 2: 8, 3: 1000}


def test_short_big_blind_heads_up_call_is_only_what_it_can_match():
    h = rig(["AsAh", "KsKh"], stacks=[7, 1000])
    assert h.legal() == OFF | {"fold": True, "call": 2}
    assert play(h, "2 call").stacks() == {1: 14, 2: 993}


def test_blinds_can_end_the_hand_at_the_deal():
    h = rig(["AsAh", "KsKh"], stacks=[3, 1000])
    assert h.done and h.to_act is None and h.legal() == OFF and h.stacks() == {1: 6, 2: 997}
    with pytest.raises(IllegalAction, match="hand_over"):
        h.act(1, "check")


def test_short_small_blind():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[3, 1000, 1000]), "3 call", "2 check")
    check_down(h)  # main 9 to seat 1, side 14 to seat 2
    assert h.stacks() == {1: 9, 2: 1004, 3: 990}


# ---- bet sizes

def test_no_limit_raise_sizes():
    h = rig(["AsAh", "KsKh", "QsQh"])
    assert h.legal() == OFF | {"fold": True, "call": 10, "raise": {"kind": "raise", "min": 20, "max": 1000, "pot": 35}}
    play(h, "3 raise 30")  # a raise of 20; after calling 25 the pot is 70
    assert h.legal() == OFF | {"fold": True, "call": 25, "raise": {"kind": "raise", "min": 50, "max": 1000, "pot": 100}}
    play(h, "1 raise 150")  # a raise of 120
    assert h.legal()["raise"]["min"] == 270 and h.legal()["call"] == 140


def test_pot_limit_sizes():
    h = rig(["AsAhKdQd", "KsKhTd8d", "QsQhTc8c"], game="plo")
    assert h.legal()["raise"] == {"kind": "raise", "min": 20, "max": 35, "pot": 35}
    with pytest.raises(IllegalAction, match="bad_amount"):
        h.act(3, "raise", 36)
    play(h, "3 raise 35")  # small blind calls 30: 5+10+35+30 = 80 in the pot, so up to 35+80
    assert h.legal()["raise"] == {"kind": "raise", "min": 60, "max": 115, "pot": 115}
    play(h, "1 call", "2 fold")  # pot 80
    assert h.legal()["raise"] == {"kind": "bet", "min": 10, "max": 80, "pot": 80}
    play(h, "1 bet 80")  # call 80 makes 240, raise to 80+240
    assert h.legal()["raise"]["max"] == 320


def test_all_in_below_the_minimum_raise_is_the_only_size():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[1000, 1000, 15]))
    assert h.legal()["raise"] == {"kind": "raise", "min": 15, "max": 15, "pot": 15}
    h.act(3, "raise")  # amount may be left out when there is one size
    assert player(h, 3)["all_in"] and h.legal()["raise"]["min"] == 25


def test_short_all_in_does_not_reopen_betting():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[1000, 1000, 160]), "3 call", "1 call", "2 check",
             "1 bet 100", "2 call", "3 raise 150")
    assert h.legal() == OFF | {"fold": True, "call": 50}
    play(h, "1 call")
    assert h.legal() == OFF | {"fold": True, "call": 50}


def test_player_yet_to_act_may_raise_a_short_all_in():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[1000, 160, 1000]), "3 call", "1 call", "2 check", "1 bet 100", "2 raise 150")
    assert h.legal()["raise"]["min"] == 250


def test_two_short_all_ins_that_add_up_to_a_raise_reopen():
    h = play(rig(["AsAh", "KsKh", "QsQh", "TsTh"], stacks=[1000, 160, 210, 1000]),
             "3 call", "4 call", "1 call", "2 check", "1 bet 100", "2 raise 150", "3 raise 200", "4 call")
    assert h.legal()["call"] == 100 and h.legal()["raise"]["min"] == 300


def test_no_raise_when_everyone_else_is_all_in():
    h = play(rig(["AsAh", "KsKh"], stacks=[1000, 300]), "2 raise 300")
    assert h.legal() == OFF | {"fold": True, "call": 290}


# ---- pots

def test_side_pots():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[100, 200, 300]), "3 raise 300", "1 call", "2 call")
    assert h.done and h.stacks() == {1: 300, 2: 200, 3: 100}
    assert [(w["seat"], w["amount"], w["hand"]) for w in h.view(None)["wins"]] == [(1, 300, "One pair"), (2, 200, "One pair")]


def test_folded_chips_stay_in_the_right_pots():
    # 1 all in 50. 2, 3 and 4 make it 150, then 4 bets and 2 folds.
    h = play(rig(["AsAh", "KsKh", "QsQh", "JhTd"], stacks=[50, 1000, 1000, 1000]),
             "3 raise 150", "4 call", "1 call", "2 call")
    assert h.view(None)["pots"] == [{"amount": 200, "seats": [1, 2, 3, 4]}, {"amount": 300, "seats": [2, 3, 4]}]
    play(h, "2 check", "3 check", "4 bet 100", "2 fold", "3 call")
    check_down(h)  # board 2 7 9 J 4 gives seat 4 jacks; seat 3 queens takes 300 + 200
    assert h.stacks() == {1: 200, 2: 850, 3: 1250, 4: 750}
    h2 = rig(["AsAh", "KsKh"], stacks=[1000, 1000])
    assert h2.view(None)["pots"] == [] and h2.view(None)["pot"] == 15


def test_one_player_left_with_chips_is_not_asked_to_check():
    h = play(rig(["AsAh", "KsKh", "QsQh"], stacks=[50, 1000, 1000]), "3 raise 50", "1 call", "2 call", "2 fold")
    assert h.done and h.stacks() == {1: 150, 2: 950, 3: 950}  # fold with a free check is allowed


def test_odd_chips_go_one_each_from_the_left_of_the_button():
    h = play(rig(["2h3h", "2s3s", "2d3d", "4h5h"], board="AsKsQhJdTc"), "3 call", "4 call", "1 fold", "2 check")
    check_down(h)  # 35 between three: 12, 12, 11
    assert h.stacks() == {1: 995, 2: 1002, 3: 1002, 4: 1001}


def test_split_side_pot_and_main_pot():
    h = play(rig(["AsAh", "KsQh", "KhQs"], stacks=[50, 500, 500]), "3 raise 500", "1 call", "2 call")
    assert h.stacks() == {1: 150, 2: 450, 3: 450}


# ---- hand ranking

@pytest.mark.parametrize("a, b, board, winner", [
    ("AsKs", "2h2d", "2s7sTsQd3c", 1),  # flush beats three of a kind
    ("AhKd", "6c7d", "2s3d4c5hJs", 2),  # seven-high straight beats the wheel
    ("AhAd", "KhQd", "KsKcAc2d2h", 1),  # aces full beat kings full
    ("AhQd", "AdJc", "As9c7d4h2s", 1),  # kicker
])
def test_holdem_showdowns(a, b, board, winner):
    h = check_down(play(rig([a, b], board), "2 call", "1 check"))
    assert h.stacks()[winner] == 1010


@pytest.mark.parametrize("a, b, board, winner", [
    ("AhKcKd2c", "Js5c8cQd", "3h7h9hJh5s", 2),  # one heart is no flush: kings lose to two pair
    ("AsAhAdAc", "KsKh3c4d", "KdQh9s7c2d", 2),  # four aces in hand are one pair
    ("AhQh3c4d", "AsAc8s9d", "KhJhTh2h5c", 1),  # royal flush with exactly two
    ("7c7d2s3h", "AcKd8h9d", "AhAdKhKs5c", 2),  # aces full, not two pair on board
])
def test_omaha_uses_exactly_two(a, b, board, winner):
    h = check_down(play(rig([a, b], board, game="plo"), "2 call", "1 check"))
    assert h.stacks()[winner] == 1010


# ---- who must show

def test_checked_through_first_to_act_shows_and_losers_muck():
    h = check_down(play(rig(["KsKh", "QsQh", "AsAh"]), "3 call", "1 call", "2 check"))
    assert shows(h) == [("show", 1), ("muck", 2), ("show", 3)]
    assert cards(h, 1) == ["Kh", "Ks"] and cards(h, 2) == [] and cards(h, 3, 1) == ["Ah", "As"]
    assert cards(h, 2, 2) == ["Qs", "Qh"]  # you keep your own mucked cards
    assert not any(c["visible"] for c in player(h, 2, 2)["cards"])
    assert all(c["visible"] for c in player(h, 1, 1)["cards"])


def test_last_bettor_shows_first():
    river = ["2 call", "1 check", "1 check", "2 check", "1 check", "2 check", "1 check", "2 bet 10", "1 call"]
    assert shows(play(rig(["QsQh", "AsAh"]), *river)) == [("show", 2), ("muck", 1)]
    assert shows(play(rig(["AsAh", "QsQh"]), *river)) == [("show", 2), ("show", 1)]


def test_tied_hand_shows():
    assert shows(check_down(play(rig(["AsKh", "AhKs"]), "2 call", "1 check"))) == [("show", 1), ("show", 2)]


def test_all_in_everybody_shows_but_not_the_folder():
    h = play(rig(["7s3h", "KsKh", "QsQh", "AsAh"], stacks=[1000, 1000, 1000, 100]),
             "3 call", "4 raise 100", "1 fold", "2 call", "3 call")
    assert not any(player(h, s)["shown"] for s in (2, 3, 4))  # side betting still open: nothing shown yet
    check_down(h)
    assert [player(h, s)["shown"] for s in (1, 2, 3, 4)] == [False, True, True, True]
    assert cards(h, 1) == []


def test_all_in_cards_are_up_before_the_board_runs_out():
    log = play(rig(["AsAh", "KsKh"]), "2 raise 1000", "1 call").view(None)["log"]
    kinds = [e["type"] for e in log]
    assert kinds.index("show") < kinds.index("street", kinds.index("show"))
    assert [e["name"] for e in log if e["type"] == "street"] == ["preflop", "flop", "turn", "river"]


def test_winner_without_a_call_shows_nothing():
    h = play(rig(["AsAh", "KsKh"]), "2 raise 30", "1 raise 200", "2 fold")
    assert h.stacks() == {1: 1030, 2: 970} and shows(h) == []
    assert cards(h, 1, 2) == ["down", "down"] and cards(h, 1, 1) == ["As", "Ah"]
    assert h.view(2)["wins"] == [{"pot": 0, "half": None, "seat": 1, "amount": 60, "hand": None}]


def test_shown_cards_do_not_tell_the_order_they_were_dealt():
    a = check_down(play(rig(["As2h", "KsKh"]), "2 call", "1 check"))
    b = check_down(play(rig(["2hAs", "KsKh"]), "2 call", "1 check"))
    assert cards(a, 1) == cards(b, 1)


# ---- views, seals, dump, input checking

def test_hidden_card_is_exactly_down_and_public_view_matches():
    h = rig(["AsAh", "KsKh"])
    assert player(h, 2, 1)["cards"] == [{"down": True}] * 2
    assert set(player(h, 1, 1)["cards"][0]) == {"card", "deck", "i", "salt", "visible"}
    assert h.view(99) == h.view(None)
    assert h.view(1)["log"] == h.view(None)["log"]


@pytest.mark.parametrize("game, cards, most", [("nlhe", 2, 21), ("pineapple", 3, 14), ("plo", 4, 10), ("plo5", 5, 8), ("plo6", 6, 7), ("plo double", 4, 10), ("sohe double", 6, 7), ("sohe", 6, 7), ("sobacc", 7, 6), ("sojack", 7, 6), ("sobacc double", 7, 6), ("sojack double", 7, 6), ("tictac", 4, 8), ("pass49", 5, 8), ("pass49 double", 5, 8)])
def test_the_deck_is_enough_for_a_full_table_and_two_boards(game, cards, most, monkeypatch):
    game, _, double = game.partition(" ")
    assert SEATS[game] == most and most * cards + 2 * BOARD[game] <= 52 < (most + 1) * cards + 2 * BOARD[game]
    monkeypatch.setattr(engine, "MAX_SEATS", 99)
    h = Hand.new("h", game, [(i, 5) for i in range(most)], 0, Stakes(), ask_runs=not double, double=bool(double))
    while h.to_act is not None or h.to_pass:
        choose_cards(h) or h.act(h.to_act, "call" if h.legal()["call"] else "check")
    if not double:  # which has its two already
        h.choose_runs(2)
    while not h.done:
        h.deal_next()
    v = h.view(None)
    faces = [c["card"] for x in [*v["boards"], *(p["cards"] for p in v["players"])] for c in x]
    asked_late = 3 * (game == "pineapple") or 4 * (game == "pass49" and not double)  # all in or not, everybody throws one away or passes first: both boards share what lay there
    assert len(faces) - asked_late == len(set(faces)) == most * (cards - (game == "pineapple")) + 2 * BOARD[game] - asked_late and len(v["seals"]) == 1  # never a second deck
    assert sum(h.stacks().values()) == 5 * most
    more = game_of(game).seats  # with one board, or twice from the first card on where no two are ever asked for
    assert more >= most and more * cards + BOARD[game] <= 52 < (more + 1) * cards + BOARD[game]
    with pytest.raises(ValueError, match="bad seats"):
        Hand.new("h", game, [(i, 5) for i in range(more + 1)], 0, Stakes())


def test_seal_format():
    h = Hand.new("h", "plo", [(1, 100), (2, 100)], 1, Stakes())
    [seals] = h.view(None)["seals"]
    assert len(set(seals)) == 52
    for c in player(h, 1, 1)["cards"]:
        raw = bytes.fromhex(c["salt"]) + bytes([c["i"]]) + c["card"].encode()
        assert len(raw) == 19 and hashlib.sha256(raw).hexdigest() == seals[c["i"]]


def test_decks_are_fresh_and_positions_random():
    decks = [Hand.new("h", "nlhe", [(1, 100), (2, 100)], 1, Stakes()).dump()["decks"][0] for _ in range(40)]
    assert len({tuple(d["cards"]) for d in decks}) == 40 and len({s for d in decks for s in d["salts"]}) == 40 * 52
    assert len({d["order"][0] for d in decks}) > 10
    assert all(sorted(d["cards"]) == sorted(CARDS) and sorted(d["order"]) == list(range(52)) for d in decks)


def test_production_cannot_choose_a_deck():
    assert list(inspect.signature(Hand.new).parameters) == ["hand_id", "game", "seats", "button", "stakes", "ask_runs", "flip", "bomb", "straddle", "double", "rake", "name", "hold", "by_dice"]


@pytest.mark.parametrize("args, code", [
    ((1, "check"), "not_your_turn"), ((None, "fold"), "not_your_turn"), ((3, "shove"), "unknown_action"),
    ((3, None), "unknown_action"), ((3, ["fold"]), "unknown_action"), ((3, "check"), "not_allowed"),
    ((3, "bet", 30), "not_allowed"), ((3, "complete", 30), "not_allowed"), ((3, "draw", None, []), "not_allowed"), ((3, "draw_keep"), "not_allowed"),
    ((3, "raise"), "bad_amount"), ((3, "raise", 19), "bad_amount"), ((3, "raise", 1001), "bad_amount"),
    ((3, "raise", 30.0), "bad_amount"), ((3, "raise", True), "bad_amount"), ((3, "raise", "30"), "bad_amount"),
    ((3, "raise", -5), "bad_amount"), ((3, "call", 10), "bad_amount"), ((3, "fold", 0), "bad_amount"),
    ((3, "call", None, [0]), "bad_cards"), ((3, "raise", 30, []), "bad_cards"),
])
def test_illegal_actions(args, code):
    h = rig(["AsAh", "KsKh", "QsQh"])
    before = h.dump(), h.view(1)
    with pytest.raises(IllegalAction) as e:
        h.act(*args)
    assert e.value.code == str(e.value) == code
    assert (h.dump(), h.view(1)) == before


def test_raise_is_not_allowed_when_there_is_none():
    h = play(rig(["AsAh", "KsKh"], stacks=[1000, 300]), "2 raise 300")
    with pytest.raises(IllegalAction, match="not_allowed"):
        h.act(1, "raise", 1000)


def test_dump_is_plain_json_and_resumes():
    h = play(rig(["AsAh", "KsKh", "QsQh"]), "3 raise 30", "1 call")
    twin = Hand.load(json.loads(json.dumps(h.dump())))
    assert twin.dump() == h.dump() and twin.turn == 2 and twin.to_act == 2
    assert all(twin.view(s) == h.view(s) for s in (None, 1, 2, 3))


@pytest.mark.parametrize("game", [g for g in ORDER if g not in ("nlhe", "pineapple", "plo", "plo5", "plo6", "teamplo", "plo8", "bigo", "irish", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "tictac", "tesseract", "auction", "auctionplo", "auctionbacc", "crayfish", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "pass49")])
def test_untested_games_refuse_to_start(game):
    assert game not in READY and game in GAMES
    with pytest.raises(ValueError, match="unknown game"):
        Hand.new("h", game, [(1, 100), (2, 100)], 1, Stakes())


@pytest.mark.parametrize("seats, button", [
    ([(1, 100)], 1), ([(1, 100), (1, 100)], 1), ([(1, 100), (2, 100)], 3), ([(1, 100), (2, 0)], 1),
    ([(1, 100), (2, 5.5)], 1), ([(i, 100) for i in range(7)], 1)])
def test_bad_seats(seats, button):
    with pytest.raises(ValueError):
        Hand.new("h", "nlhe", seats, button, Stakes())


@pytest.mark.parametrize("bad", [{"small_blind": 0}, {"big_blind": 4}, {"small_blind": 1.5}, {"bring_in": 20}, {"ante": -1},
                                 {"small_bet": True}])
def test_bad_stakes(bad):
    with pytest.raises(ValueError):
        Stakes(**bad)
