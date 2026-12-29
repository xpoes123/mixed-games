"""Do the bots play as somebody would who knows what the cards are for? In any game, from the state alone."""
import random
import time

import pytest

from poker import bots, recipes
from poker.engine import Hand
from poker.games import READY, Stakes, game

SEAT = 1


def spot(key, cards, board="", pot=300, call=0, stack=900, others=1, log=(), drew=(), boards=None, **legal):
    """What seat 1 is sent when it has to act."""
    def faces(text):
        return [{"card": c} for c in text.split()]
    down = [{"down": True}] * game(key).cards
    log = [{"type": "street", "name": "river" if len(board.split()) == 5 else "flop" if board else "preflop"}, *log]
    if call:
        log.append({"type": "bet", "seat": 2, "amount": call})
    row = {"stack": stack, "folded": False, "all_in": False, "drew": list(drew)}
    hand = {"game": key, "board": faces(board), "street": log[0]["name"], "pot": pot, "log": log,
            "players": [{"seat": SEAT, "bet": 0, "cards": faces(cards), **row}, *({"seat": 2 + n, "bet": call, "cards": down, **row} for n in range(others))]}
    if boards:
        hand["boards"] = [faces(b) for b in boards]
    may = {"fold": True, "check": not call, "call": call or None, "raise": {"kind": "raise" if call else "bet", "min": max(20, 2 * call), "max": stack, "pot": pot}, "draw": None, "draw_keep": False}
    return {"hand": hand, "legal": may | legal, "you": {"seat": SEAT}, "table": {"stakes": {"small_blind": 5, "big_blind": 10}}}


def does(state, who, times=40):
    return [bots.decide(state, random.Random(n), who)["action"] for n in range(times)]


@pytest.mark.parametrize("who", bots.CHARACTERS, ids=lambda w: w.name)
def test_nobody_folds_the_best_hand_or_calls_with_nothing(who):
    assert "fold" not in does(spot("nlhe", "Ah Kh", "Qh Jh Th 2c 2d", call=300, pot=600), who)
    assert does(spot("nlhe", "3h 2d", "Ac Kc Qc Js 9c", call=300, pot=600), who).count("call") <= 1
    # Nobody can beat the four kings that are held: a third for sure, at the price of a fifth.
    assert does(spot("drawmabacc", "Ks Kd Kh Kc 2c", "7d 8d 3s Jh 4c", call=100, pot=400, drew=[1]), who).count("fold") <= 1
    assert does(spot("drawmaha", "9h 9d 9s 9c 2d", "Ah Kh Qh 7c 5h", call=100, pot=400, drew=[0]), who).count("fold") == 0


def test_characters_differ():
    middling = spot("nlhe", "Jh Td", "Jc 7s 4d 2c Kh", call=150, pot=450)
    good = spot("plo", "Ah Kd 7c 6s", "Ad Kh 8s")
    first = spot("plo", "9h 8h 5c Kd", pot=15, call=0)
    calls = {w.name: does(middling, w, 100).count("call") for w in (bots.CALLER, bots.SOLID)}
    assert calls["the caller"] >= calls["the solid one"]
    bets = {w.name: does(good, w, 100).count("bet") for w in bots.CHARACTERS}
    assert bets["the splasher"] > bets["the quiet one"] + 20 and bets["the regular"] > bets["the caller"] + 20
    opens = {w.name: does(first, w, 100).count("bet") for w in bots.CHARACTERS}
    assert opens["the splasher"] > opens["the quiet one"] + 20, opens
    assert len({bots.character(n).name for n in ("Ada", "Bruno", "Cleo", "Dmitri", "Esme")}) == 5 and bots.character("Ada") is bots.character("Ada 27")


def test_a_big_loss_makes_some_looser():
    state = spot("nlhe", "9h 3d", pot=50, call=40)
    state["people"], state["you"] = [{"id": "me", "name": "Bruno"}], {"seat": SEAT, "id": "me"}
    def entered(stacks):
        state["history"] = [{"players": [{"person": "me", "stack": n}]} for n in stacks]
        return sum(bots.decide(state, random.Random(n))["action"] != "fold" for n in range(200))
    assert bots._loss(state | {"history": []}) == 0
    assert entered([1000, 1000]) < entered([1500, 300]) - 10


def test_they_draw_and_throw_away_what_costs_least():
    def away(key, cards, board, **legal):
        got = bots.decide(spot(key, cards, board, **{"draw": {"max": 5, "open": True}} | legal), random.Random(3), bots.REGULAR)["cards"]
        return {cards.split()[i] for i in got}
    assert away("drawmaha", "Ah Kh 9h 4h 2h", "Qs Jd 3c") == set()  # a flush in hand
    assert {"Kc", "Kd"}.isdisjoint(away("drawmaha", "Kc Kd Th 9s 2c", "Kh 4s 6d")) and away("drawmaha", "Kc Kd Th 9s 2c", "Kh 4s 6d")
    assert {"Tc", "9d", "Ts"}.isdisjoint(away("drawmaha49", "Tc 9d Kh 2s Ts", "3h 4s 6d"))  # points count
    pick = {"pick": {"do": "discard", "count": 1}, "draw": None}
    assert away("pineapple", "Ah Kh 2c", "Qh 7h 9s", **pick) == {"2c"}


def test_two_boards_count():
    assert "fold" not in does(spot("nlhe", "9h 9d", "9c 4s 2d 7h Js", call=100, pot=400, boards=["9c 4s 2d 7h Js", "Kc Ks Qd Ah As"]), bots.SOLID)


def test_strength_goes_by_every_part():
    def s(key, hole, board):
        return bots.strength(key, hole.split(), board.split())
    assert s("drawmaha49", "Tc Td 9h 9s 8c", "3h 4s 6d") > s("drawmaha49", "Kc Kd Qh Js 2c", "3h 4s 6d") + .2
    assert s("nlhe", "Ah Ad", "") > .75


def test_every_recipe_can_be_played():
    """A few hands of games that nobody has named, chosen anew each time; every move is one that the engine takes."""
    rng = random.SystemRandom()
    worst, moves = [], 0
    for r in [*(game(k).recipe for k in READY), *rng.sample(recipes.every(), 25)]:
        n = min(4, recipes.seats(r))
        h = Hand.new("h", recipes.key_of(r), [(i, 1000) for i in range(n)], 0, Stakes())
        while not h.done:
            if h.waiting == "bids":
                for seat in h.unsaid():
                    state = view(h, seat) | {"bid": {"most": h.may_bid(seat)}}
                    h.bid(seat, bots.bid(state, rng))
                h.close_bids()
            elif h.waiting:
                h.deal_next()
            else:
                seat = h.to_act if h.to_act is not None else h.to_pass[0]
                state, start = view(h, seat), time.process_time()
                m = bots.decide(state, rng)
                worst.append(time.process_time() - start)
                h.act(seat, m["action"], m.get("amount"), m.get("cards"), m.get("open", m.get("keep")))
                moves += 1
    assert moves > 300 and sum(worst) / len(worst) < .03, (sum(worst) / len(worst), max(worst))


def view(h, seat):
    return {"hand": h.view(seat), "legal": h.legal(seat), "you": {"seat": seat}, "table": {"stakes": {"small_blind": 5, "big_blind": 10}}}
