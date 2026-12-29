"""Auction: all cards but one are dealt, secret bids for who picks first from the open cards, and then a hand like any other. The rules, the chips and the restart;
what each seat is sent is in test_privacy_auction.py."""
import json
import random

import pytest

from poker import handfile as hf
from poker.engine import Hand, IllegalAction
from poker.games import GAMES as RULES, MOST_BID, Stakes, game as game_of, playable
from poker.hands import best_lot
from poker.server import Config, Server
from poker.table import Table, _chips_in, hand_winner
from test_table import NOW, host, make, move, person

STAKES = Stakes()
GAMES = ("auction", "auctionplo", "auctionbacc")
OWN = {"auction": 1, "auctionplo": 3, "auctionbacc": 4}  # how many cards everybody is dealt


def new(game="auction", stacks=(1000, 1000, 1000), button=0, **more):
    return Hand.new("h", game, [(i, n) for i, n in enumerate(stacks)], button, STAKES, **more)


def bid_all(hand, bids):
    for seat, amount in bids.items():
        hand.bid(seat, amount)
    hand.close_bids()


def take_all(hand):
    while hand.legal().get("take"):
        hand.act(hand.to_act, "take", cards=[hand.usual_lot()])
    assert hand.waiting == "look"


def play(hand, rng, bids=True):
    """Anything legal until the hand is over."""
    while not hand.done:
        if hand.waiting == "bids":
            for seat in hand.unsaid():
                if rng.random() < .85:
                    top = hand.may_bid(seat)
                    hand.bid(seat, rng.choice([0, top, rng.randint(0, top), rng.randint(0, min(top, 20))]))
            hand.close_bids()
        elif hand.waiting == "runs":
            hand.choose_runs(rng.choice([1, 2]))
        elif hand.waiting:
            hand.deal_next()
        else:
            legal, seat = hand.legal(), hand.to_act
            if legal.get("take"):
                hand.act(seat, "take", cards=[rng.choice(legal["take"])])
                continue
            if legal.get("draw"):
                hand.act(seat, "draw", cards=rng.sample(range(5), rng.choice([0, 2, 3])))
                continue
            moves = [a for a in ("check", "call") if legal[a]] * 3 + ["fold"] * (legal["fold"] and rng.random() < .3)
            r = legal["raise"]
            if r and rng.random() < .3:
                hand.act(seat, r["kind"], rng.choice([r["min"], r["max"], rng.randint(r["min"], r["max"])]))
            else:
                hand.act(seat, rng.choice(moves or ["fold"]))
    return hand


@pytest.mark.parametrize("game", GAMES)
def test_order_and_cards(game):
    hand = new(game)
    n = OWN[game]
    assert hand.waiting == "bids" and hand.to_act is None
    v = hand.view(None)
    assert [len(lot["cards"]) for lot in v["auction"]["lots"]] == [1] * 4 and all(p["cards"] == [{"down": True}] * n for p in v["players"])
    assert {p["seat"]: p["bet"] for p in v["players"]} == {1: 5, 2: 10, 0: 0}  # the blinds are out
    bid_all(hand, {0: 20, 1: 50, 2: 0})
    v = hand.view(None)
    assert [b["seat"] for b in v["auction"]["bids"]] == [1, 0, 2] and not v["auction"]["tied"]
    assert v["pot"] == 85 and v["pots"] == [{"amount": 70, "seats": [1, 2, 0]}]
    assert {p["seat"]: p["stack"] for p in v["players"]} == {0: 980, 1: 945, 2: 990}
    lots = [[c["card"] for c in lot["cards"]] for lot in v["auction"]["lots"]]
    for seat, lot in ((1, 2), (0, 0), (2, 3)):
        assert hand.to_act == seat and lot in hand.legal()["take"]
        with pytest.raises(IllegalAction):
            hand.act(seat, "check")
        hand.act(seat, "take", cards=[lot])
        assert [c["card"] for c in next(p for p in hand.view(None)["players"] if p["seat"] == seat)["cards"][n:]] == lots[lot]
    assert hand.waiting == "look" and hand.to_act is None
    hand.deal_next()
    assert hand.to_act == 0 and hand.legal()["call"] == 10  # an ordinary hand from here, left of the big blind first
    for seat, lot in ((1, 2), (0, 0), (2, 3)):
        assert [c["card"] for c in next(p for p in hand.view(seat)["players"] if p["seat"] == seat)["cards"][n:]] == lots[lot]
    if game == "auctionplo":
        assert hand.legal()["raise"]["max"] == 85 + 10 + 10  # the bids are in the pot that limits a raise


def test_what_is_refused():
    hand = new(stacks=(1000, 60, 1000))
    for seat, amount in ((0, -1), (0, MOST_BID * 10 + 1), (1, 56), (0, 1.0), (0, True), (0, None), (5, 0)):
        with pytest.raises(IllegalAction):
            hand.bid(seat, amount)
    hand.bid(1, 55)
    with pytest.raises(IllegalAction):
        hand.bid(1, 10)  # once
    with pytest.raises(IllegalAction):
        hand.act(0, "take", cards=[0])
    hand.close_bids()
    with pytest.raises(IllegalAction):
        hand.bid(0, 5)
    assert hand.to_act == 1  # all in, and picks first
    for cards in (None, [], [4], [-1], [0, 1], [True], "0"):
        with pytest.raises(IllegalAction):
            hand.act(1, "take", cards=cards)
    hand.act(1, "take", cards=[3])
    with pytest.raises(IllegalAction):
        hand.act(hand.to_act, "take", cards=[3])


def test_equal_bids_are_drawn():
    first = {0: 0, 1: 0, 2: 0}
    for _ in range(300):
        hand = new()
        bid_all(hand, {0: 30, 1: 30, 2: 0} if _ % 2 else {})
        assert hand.view(None)["auction"]["tied"]
        first[hand.to_act] += 1
        assert _ % 2 == 0 or hand.to_act != 2
    assert min(first.values()) > 20


def test_who_is_all_in_with_a_bid_plays_for_the_bids():
    """They have matched no bet, so they win what was bid and nothing that was bet."""
    hand = new(stacks=(40, 1000, 1000))
    bid_all(hand, {0: 40, 1: 5, 2: 0})
    take_all(hand)
    hand.deal_next()
    assert hand.view(None)["pots"] == [{"amount": 45, "seats": [1, 2, 0]}]
    assert hand.to_act == 1 and hand.legal()["call"] == 5
    hand.act(1, "raise", 50)
    hand.act(2, "call")
    assert hand.view(None)["pots"] == [{"amount": 45, "seats": [1, 2, 0]}, {"amount": 100, "seats": [1, 2]}]
    while not hand.done:
        hand.act(hand.to_act, "check")
    assert [p["amount"] for p in hand.view(None)["pots"]] == [45, 100] and sum(hand.stacks().values()) == 2040


def test_nobody_gets_a_bid_back():
    hand = new()
    bid_all(hand, {0: 100, 1: 0, 2: 0})
    take_all(hand)
    hand.deal_next()
    hand.act(0, "fold")
    hand.act(1, "fold")
    assert hand.done and hand.wins[0]["amount"] == 110 and hand.stacks() == {0: 900, 1: 995, 2: 1105}


@pytest.mark.parametrize("game", GAMES)
def test_chips_add_up(game):
    rng = random.Random(5)
    for k in range(1500):
        n = rng.randint(2, 6)
        stacks = [rng.choice([1, 3, 9, 14, 60, 200, 1000, 3000]) for _ in range(n)]
        how = rng.choice([{}, {}, {"bomb": 50}, {"double": True}, {"rake": (5, 30)}, {"ask_runs": True}, {"flip": min(stacks)}])
        if not how and n > 2 and min(stacks) > 20 and rng.random() < .5:
            how = {"straddle": True}
        hand = play(new(game, stacks, rng.randrange(n), **how), rng)
        v, end = hand.view(None), hand.stacks()
        assert sum(end.values()) + hand.raked == sum(stacks) and min(end.values()) >= 0
        assert sum(p["amount"] for p in v["pots"]) == sum(w["amount"] for w in v["wins"]) + hand.raked == v["pot"]
        paid = _chips_in(hand.log)
        won = {s: sum(w["amount"] for w in v["wins"] if w["seat"] == s) for s in end}
        back = [stacks[s] - end[s] + won[s] - paid.get(s, 0) for s in end]  # below zero: a bet nobody called
        assert max(back) <= 0 and sum(x < 0 for x in back) <= 1
        cards = [c["card"] for lot in (v["auction"]["lots"] if "auction" in v else []) for c in lot["cards"]] + [c for b in range(1, hand.state.board_count + 1) for c in hand._board(b)]
        # The pots and who wins them worked out again, by the reader of hand files: it knows nothing of the engine's.
        hf.compile_hand(hf.dump_hand(hand, rng.choice([None, *end])))
        main = {s: sum(w["amount"] for w in v["wins"] if w["seat"] == s and not w["pot"]) for s in end}
        if abs(2 * max(main.values()) - sum(main.values())) > 12:  # odd chips aside
            assert hand_winner(hand) == (max(main, key=main.get) if 2 * max(main.values()) > sum(main.values()) else None)
        shared = {"ask_runs": len(cards)}.get(next(iter(how), ""), 0)
        shared = shared or any(e["type"] == "reshuffle" for e in v["log"])  # a card that was picked, thrown away and shuffled back in
        assert shared or len(set(cards)) == len(cards)
        held = [c for p in hand.held for c, _ in p]
        assert len(set(held)) == len(held) == n * (1 + OWN[game])


@pytest.mark.parametrize("game", GAMES)
def test_restart_at_every_step(game):
    rng = random.Random(8)
    for k in range(60):
        hand = new(game, [rng.choice([30, 300, 1000]) for _ in range(rng.randint(2, 6))])
        while not hand.done:
            again = Hand.load(hand.dump())
            assert [again.view(s) for s in (None, *hand.seats)] == [hand.view(s) for s in (None, *hand.seats)] and again.dump() == hand.dump()
            hand = again
            if hand.waiting == "bids" and hand.unsaid() and rng.random() < .8:
                seat = rng.choice(hand.unsaid())
                hand.bid(seat, rng.randint(0, min(15, hand.may_bid(seat))))
            elif hand.waiting == "bids":
                hand.close_bids()
            elif hand.waiting:
                hand.deal_next()
            elif take := hand.legal().get("take"):
                hand.act(hand.to_act, "take", cards=[rng.choice(take)])
            elif hand.legal().get("draw"):
                hand.act(hand.to_act, "draw", cards=[1, 4])
            else:
                hand.act(hand.to_act, "check" if hand.legal()["check"] else rng.choice(["call", "call", "fold"]))


def test_a_flip_has_no_auction():
    for game in GAMES:
        hand = new(game, flip=100)
        assert hand.done and "auction" not in hand.view(None) and all(len(p["cards"]) == 1 + OWN[game] for p in hand.view(None)["players"])


def test_best_lot():
    assert best_lot(["As"], {0: "Kd", 1: "Ah", 3: "Ks"}) == 1
    assert best_lot(["9s"], {0: "2d", 1: "8s", 3: "8d"}) == 1
    assert best_lot(["As", "Kd", "9s"], {0: "2s", 1: "Ks", 3: "7d"}) == 1


def test_a_hand_from_when_three_cards_were_picked():
    """It cannot go on by the rules of today, so it is void and all chips go back. An older server refuses ours the same way: it does not know the name."""
    t = make(3, games=["auctionplo", "nlhe"])
    host(t, "start")
    t.command(t.dealt[0], {"type": "bid", "hand": t.hand_id, "amount": 40}, NOW)
    state, hand = t.dump()
    assert hand["game"] not in RULES and Hand.load(hand).game == "auctionplo"
    with pytest.raises(ValueError):
        Hand.load({**hand, "game": "auctionplo"})
    server = Server(Config(db=":memory:", clock=t.clock))
    old = server._load(state, {**hand, "game": "auctionplo"}, NOW)
    assert old.hand is None and server.voided == 1 and {p.stack for p in old.people.values()} == {1000}
    assert old.games == ["auctionplo", "nlhe"]


def test_a_game_that_got_its_name_goes_on():
    """Auction Drawmabacc was made of parts at some tables. The table, the hand in the middle of it and its file are read as before, and a version from before the name can play the hand too."""
    was, now = "o5-draw-bid-five-bacc", "auctionbacc"
    assert game_of(was_other := "o5-draw-bid-five").recipe and not playable(was)
    t = make(3, games=[now, was_other, "nlhe"])
    host(t, "start")
    t.command(t.dealt[0], {"type": "bid", "hand": t.hand_id, "amount": 40}, NOW)
    state, hand = json.loads(json.dumps(t.dump()))
    assert hand["game"] == was and now not in state["games"] + state["own"][0] and state["named_since"][0] == t.games  # a version from before the name
    assert Table.load(state, hand, t.clock, NOW).games == t.games
    old = {**{k: v for k, v in state.items() if k != "named_since"}, "own": [[was, was_other, "nlhe"], 0], "own_names": {was: "Ours", was_other: "Mine"}, "picked": {t.host: was}, "liked": {was: 1}}
    again = Table.load(old, hand, t.clock, NOW)
    assert again.games == t.games and again.hand.game == now and again.hand.view(None) == t.hand.view(None)
    assert again.own_names == {was_other: "Mine"} and again.picked == {t.host: now} and again.liked == {now: 1}
    json.dumps(again.view_for(again.host, NOW))


@pytest.mark.parametrize("phase", ["bids", "picks", "look"])
@pytest.mark.parametrize("game", ["auction", "auctionplo"])
def test_removed_or_up_to_watch_or_paused_in_the_middle_of_an_auction(game, phase):
    """With everything that comes from other features on: the auction goes on, and the hand, the rake and the ledger come out even."""
    t = make(6, games=[game], act_seconds=30, rake=5, rake_cap=30)
    host(t, "settings", bounty_card=20, hot_streak=10, side="squid", side_amount=5)
    host(t, "start")
    now = NOW
    t.command(t.dealt[1], {"type": "bid", "hand": t.hand_id, "amount": 40}, now)
    while phase != "bids" and t.hand.auction["phase"] != phase:
        now = t.next_event(now)
        t.tick(now)
    removed, watching, out = person(t, 2), person(t, 3), person(t, 4)
    host(t, "kick", person=removed.id)
    t.command(watching.id, {"type": "watch"}, now)
    seen = t.watch_view(next(iter(t.watchers)), now)
    assert not {"legal", "bid"} & set(seen) and (phase != "bids" or not seen["hand"]["auction"]["bids"])
    host(t, "put_out", person=out.id)
    host(t, "pause")
    assert t.hand and t.status == "paused"
    for _ in range(200):
        if not t.hand:
            break
        now = max(now + 1, t.next_event(now) or 0)
        t.tick(now)
    assert t.hand is None and out.sitting_out
    assert sum(r["net"] for r in t.view_for(t.host, now)["ledger"]) == 0


@pytest.mark.parametrize("double", [False, True])
def test_bids_are_no_flop_and_no_bet_for_the_rake(double):
    """Everybody folds before the flop: no rake, and the winner gets every bid. With a flop the bids are part of the pot that is raked."""
    for flop in (False, True):
        t = make(3, games=["auctionplo"], act_seconds=30, rake=10, rake_cap=0, double=double)
        host(t, "start")
        now, before = NOW, sum(p.stack for p in t.people.values()) + t.hand.view(None)["pot"]
        for seat, amount in zip(t.dealt, (50, 30, 0)):
            t.command(t.dealt[seat], {"type": "bid", "hand": t.hand_id, "amount": amount}, now)
        while t.hand.auction["phase"] != "over":
            now = t.next_event(now)
            t.tick(now)
        if flop:
            while not t.hand.view(None)["board"]:
                move(t, "check" if t.hand.legal()["check"] else "call", now=now)
        hand, pot = t.hand, t.hand.view(None)["pot"]
        while not hand.done:
            move(t, "check" if flop and hand.legal()["check"] and len(hand.folded) == 0 and not hand.legal()["fold"] else "fold", now=now)
        v = hand.view(None)
        assert v.get("rake", 0) == (v["pot"] // 10 if flop else 0) and v["pot"] <= pot
        assert sum(w["amount"] for w in v["wins"]) + v.get("rake", 0) == v["pot"] and v["pot"] >= 80
