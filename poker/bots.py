"""What a bot thinks: a state as one seat is sent it goes in, a command comes out. Knows nothing of tables, hands, sockets or clocks,
so a bot cannot use anything that its seat is not shown. Used by server.py for practice tables and by tools/bots.py."""
import random
from bisect import bisect
from collections import Counter
from itertools import combinations

from pokerkit import OmahaHoldemHand, StandardHighHand

from poker.games import DOUBLE, FIVES, GAMES, SPLITS
from poker.hands import BlackjackHand, Line4Hand, LineHand, PointsHand, best_lot, start_points, usual

SHOWS = .07  # of the hands in which a bot is left when a person has folded
NAMES = ["Ada", "Bruno", "Cleo", "Dmitri", "Esme", "Felix"]
RANKS = "23456789TJQKA"
MADE = ("High card", "One pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house", "Four of a kind", "Straight flush")
# How many random hands each of these beats, by own cards and board cards: two pair is a lot in Hold'em and little with six cards.
BEATS = {(2, 3): (.25, .71, .95, .98, .99, 1, 1, 1, 1), (2, 4): (.16, .55, .85, .94, .97, .99, .99, 1, 1), (2, 5): (.09, .40, .73, .87, .92, .96, .99, 1, 1),
         (4, 3): (.10, .46, .83, .94, .97, .99, .99, 1, 1), (4, 4): (.04, .30, .66, .83, .90, .95, .98, 1, 1), (4, 5): (.01, .16, .48, .70, .80, .89, .96, 1, 1),
         (5, 3): (.05, .37, .76, .91, .96, .98, .99, 1, 1), (5, 4): (.02, .22, .56, .77, .86, .93, .97, 1, 1), (5, 5): (0, .10, .37, .61, .74, .86, .95, .99, 1),
         (6, 3): (.02, .30, .68, .86, .93, .96, .98, 1, 1), (6, 4): (.01, .15, .47, .70, .81, .90, .96, 1, 1), (6, 5): (0, .05, .27, .50, .65, .80, .93, .99, 1)}
LINE = {8: (.01, .19, .53, .78, .9, .95, .98, 1, 1), 9: (0, .09, .36, .65, .81, .9, .96, 1, 1),  # the same on the square of Tic Tac Tomaha
        12: (0, .1, .38, .67, .86, .88, .96, 1, 1), 16: (0, .01, .14, .32, .53, .73, .88, .99, 1)}  # and with the sixteen cards of Tic Tac Tesseract
CORNERS = {0: .06, 1: .39, 2: .78, 3: .95, 6: 1}  # any two corners are in a line: by how many pairs two own cards make with them
CORNER = {1: .42, 2: .53, 3: .72}  # Tesseract: no line has two corners, so this many of a rank with two own cards and one of them
OWN = dict(zip(MADE, (.15, .5, .8, .9, .96, .97, .99, 1, 1)))  # the five cards themselves, against others who drew too


def _start(hole: list[str]) -> float:
    """Points for the cards before the flop."""
    ranks = sorted((RANKS.index(c[0]) for c in hole), reverse=True)
    suits, pairs = [c[1] for c in hole], [r for r in set(ranks) if ranks.count(r) > 1]
    near = sum(a - b in (1, 2) for a, b in zip(ranks, ranks[1:]))
    return sum(ranks) / len(ranks) + (max(pairs) / 2 + 4 if pairs else 0) + near * 4 / len(ranks) + (len(set(suits)) < len(suits))


def _starts(n: int) -> list[float]:
    rng, deck = random.Random(n), [r + s for r in RANKS for s in "cdhs"]
    return sorted(_start(rng.sample(deck, n)) for _ in range(500))


STARTS = {n: _starts(n) for n in (2, 3, 4, 5, 6)}


def _pairs(ranks: list[str]) -> int:
    return sum(n * (n - 1) // 2 for n in Counter(ranks).values())


def strength(game: str, hole: list[str], board: list[str]) -> float:
    """0 to 1: about how many random hands this one beats. Plausible, not good poker."""
    if game in SPLITS:  # one part of the pot is for the two picked cards, the others for the rest
        cut, parts = SPLITS[game].cut, len(GAMES[game]["hands"])
        return (strength("nlhe", hole[:cut], board) + (parts - 1) * strength(FIVES.get(game, "plo"), hole[cut:], board)) / parts
    if len(board) < 3:
        return bisect(STARTS[len(hole)], _start(hole)) / 500
    if len(hole) == 3:  # Crazy Pineapple before one goes: the best two of them
        return max(strength(game, hole[:i] + hole[i + 1:], board) for i in range(3))
    ranks, suits = [c[0] for c in hole], [c[1] for c in hole]
    omaha, line = game not in ("nlhe", "pineapple", "auction"), game.startswith("tictac") or game == "tesseract"
    if game == "tesseract" and len(board) < 12:
        return max(CORNER[max(Counter([*own, c[0]]).values())] for own in combinations(ranks, 2) for c in board)
    if line and len(board) < 8:
        return max(CORNERS[_pairs([*own, *two])] for own in combinations(ranks, 2) for two in combinations((c[0] for c in board), 2))
    label = (Line4Hand if game == "tesseract" else LineHand if line else OmahaHoldemHand if omaha else StandardHighHand).from_game("".join(hole), "".join(board)).entry.label.value
    score = (LINE[len(board)] if line else BEATS[len(hole), len(board)])[MADE.index(label)]
    if label == "One pair":
        score += .1 if max((c[0] for c in board), key=RANKS.index) in ranks else -.08
    if not omaha and len(board) == 5 and StandardHighHand.from_game("", "".join(board)).entry.label.value == label:
        score *= .45  # everybody has it
    if not line and game != "crayfish" and len(board) < 5 and any(sum(c[1] == s for c in board) == 2 and suits.count(s) >= 2 for s in "cdhs"):
        score = max(score, .6)  # may still be a flush
    if game in ("drawmaha49", "pass49"):  # half is for the points, and after a draw most have 20 to 40, the middle one 29
        have = PointsHand.from_game("".join(hole)).value
        side = max(have - 16, (24 - have) * (game == "pass49"))  # there the fewest win a part as well
        score = (score + min(1, max(0, side / 25))) / 2
    elif game.startswith("drawma") or game == "tictacbacc":  # a part of the pot is for the five cards themselves
        score = (score + OWN[StandardHighHand("".join(hole)).entry.label.value]) / 2
    return min(1, score)


def discard(cards: list[str], *boards: list[str]) -> list[int]:
    """The card that costs least: made hand or flush draw first, then as for somebody who runs out of time."""
    usual_one = usual("discard", cards, *boards)
    return [max(range(3), key=lambda i: (sum(strength("nlhe", cards[:i] + cards[i + 1:], b) for b in boards), i in usual_one))]


def _apart(cards: list[str], two: list[int]) -> list[str]:
    return [cards[i] for i in two] + [c for i, c in enumerate(cards) if i not in two]


def draw(cards: list[str], rng: random.Random) -> dict:
    """Keep four of a suit, else pairs and aces; a single new card is mostly taken open."""
    label = StandardHighHand("".join(cards)).entry.label.value
    suits, ranks = [c[1] for c in cards], [c[0] for c in cards]
    if label in ("Straight", "Flush", "Full house", "Straight flush"):
        away = []
    elif four := next((s for s in suits if suits.count(s) == 4), None):
        away = [i for i, s in enumerate(suits) if s != four]
    else:
        away = [i for i, r in enumerate(ranks) if ranks.count(r) == 1 and (r != "A" or label != "High card")]
    return {"action": "draw", "cards": away} | ({"open": True} if len(away) == 1 and rng.random() < .8 else {})


def draw_points(cards: list[str], boards: list[list[str]], rng: random.Random) -> dict:
    """Drawmaha 49: a new card is worth four points on average, so keep what has five or more, and the two cards of an Omaha hand from two pair up."""
    keep = {i for i, c in enumerate(cards) if PointsHand.worth(c[0]) >= 5}
    for board in boards:
        made = {two: OmahaHoldemHand.from_game("".join(cards[i] for i in two), "".join(board)) for two in combinations(range(5), 2)}
        two = max(made, key=made.get)
        if MADE.index(made[two].entry.label.value) > 1:
            keep.update(two)
    away = [i for i in range(5) if i not in keep]
    return {"action": "draw", "cards": away} | ({"open": True} if len(away) == 1 and rng.random() < .8 else {})


def give(cards: list[str], count: int, boards: list[list[str]]) -> list[int]:
    """Omaha 49 Pass: go for the most points or for the fewest, whichever these cards are nearer to. A pair, or a better Omaha hand on a board, is worth six points for every step."""
    def worth(away):
        kept = [c for i, c in enumerate(cards) if i not in away]
        made = sum(max(MADE.index(OmahaHoldemHand.from_game("".join(two), "".join(b)).entry.label.value) for two in combinations(kept, 2)) for b in boards if b)
        over = sum(PointsHand.worth(c[0]) - 4 for c in kept)  # a card is worth four on average
        return max(over, -1.5 * over) + 6 * (made + _pairs([c[0] for c in kept]))
    return list(max(combinations(range(len(cards)), count), key=worth))


def bid(state: dict, rng: random.Random) -> int:
    """What the best open card is worth to this seat more than a middling one. Now and then nothing."""
    hand, big, most = state["hand"], state["table"]["stakes"]["big_blind"], state["bid"]["most"]
    mine = [c["card"] for c in next(p for p in hand["players"] if p["seat"] == state["you"]["seat"])["cards"]]
    lots = sorted((start_points([*mine, lot["cards"][0]["card"]]) for lot in hand["auction"]["lots"]), reverse=True)
    more = (lots[0] - lots[len(lots) // 2]) * 2 / (1 + len(mine))  # it makes a pair of cards with each of them
    if rng.random() < .15:
        return 0
    amount = big * max(0, rng.gauss(more * .4, 1))
    step = max(1, big // 2)
    return min(most, max(hand["auction"]["most"] // 5, most // 4), int(amount / step) * step)


def decide(state: dict, rng: random.Random) -> dict:
    """The fields of an `act` message, taken from what `legal` allows."""
    hand, legal, seat = state["hand"], state["legal"], state["you"]["seat"]
    me = next(p for p in hand["players"] if p["seat"] == seat)
    mine = [c["card"] for c in me["cards"]]
    dice = hand.get("dice", {"out": [], "seals": [], "thrown": []})
    boards = [[c["card"] for i, c in enumerate(b) if i not in dice["out"]] for b in hand.get("boards", [hand["board"]])]  # each is for half the pot
    if take := legal.get("take"):
        return {"action": "take", "cards": [best_lot(mine, {k: hand["auction"]["lots"][k]["cards"][0]["card"] for k in take})]}
    if (pick := legal.get("pick")) and pick["do"] == "pass":
        return {"action": "pass", "cards": give(mine, pick["count"], boards)}
    if pick:
        return {"action": pick["do"], "cards": usual("split", mine) if pick["do"] == "split" else discard(mine, *boards)}
    if hand["game"] in SPLITS and not me.get("split"):  # what it is going to do
        mine = _apart(mine, usual("split", mine))
    if hand["game"] == "drawmaha49" and legal["draw"]:
        return draw_points(mine, [[c["card"] for c in b] for b in hand.get("boards", [hand["board"]])], rng)
    if hand["game"] == "drawmaha49" and legal["draw_keep"]:
        return {"action": "draw_keep", "keep": PointsHand.worth(mine[-1][0]) >= 5}
    if legal["draw"]:  # the first cards, picked in a split, stay
        first = legal["draw"].get("from", 0)
        move = draw(mine[first:], rng)
        return {**move, "cards": [first + i for i in move["cards"]]}
    if legal["draw_keep"]:  # the open card is the last one
        return {"action": "draw_keep", "keep": mine[-1][0] in [c[0] for c in mine[-5:-1]] or rng.random() < .4}
    if boards[0] and len(dice["thrown"]) < len(dice["seals"]):  # Crayfish: the average over what the next die can take. One that takes nothing counts for 6 and for the cards that are out
        boards = [b[:i] + b[i + 1:] for b in boards for i in range(len(b))] + boards * (6 - len(boards[0]))
    s = sum(strength(hand["game"], mine, b) for b in boards) / len(boards) + rng.gauss(0, .06)
    call, raise_, pot, big = legal["call"] or 0, legal["raise"], max(1, hand["pot"]), state["table"]["stakes"]["big_blind"]
    streets = [i for i, e in enumerate(hand["log"]) if e["type"] == "street"]
    raises = sum(e["type"] in ("bet", "raise", "complete") for e in hand["log"][streets[-1]:])  # on this street
    short = me["stack"] <= 20 * big
    want = (.76, .9, .95)[min(raises, 2)]  # few raise a raise, and hardly anybody raises that
    if raise_ and (rng.random() < (.75 if raises < 2 else .4) if s > want else raises == 0 and rng.random() < .05):
        # A third of the pot to all of it. Most of a stack only with a hand for it, or when there is not much left.
        amount = me["bet"] + call + int((pot + call) * rng.choice([.33, .5, .66, 1, 1]))
        amount = min(raise_["max"], max(raise_["min"], amount))
        most = amount - me["bet"] > me["stack"] / 3
        if most and short and s > .75:
            amount = raise_["max"]
        if not most or s > (.75 if short else .86):
            return {"action": raise_["kind"], "amount": amount}
    if legal["check"]:
        return {"action": "check"}
    if legal["call"] is None:
        return {"action": "fold"}
    need = .3 if call <= big and not hand["board"] else .4 + .6 * call / (pot + call) + .1 * max(0, raises - 1)
    if call > me["stack"] / 3 and not short:
        need = max(need, .78)
    return {"action": "call" if s > need else "fold"}


def house_bet(state: dict, rng: random.Random) -> dict:
    """Against a bank: one to five big blinds, now and then nothing."""
    h, big = state["house"], state["table"]["stakes"]["big_blind"]
    spot = "hand" if h["game"] == "blackjack" else rng.choice(["player", "player", "banker", "banker", "banker", "tie"])
    amount = 0 if rng.random() < .1 else min(h["most"][spot], big * (1 if spot == "tie" else rng.choice([1, 2, 2, 3, 5])))
    amount -= amount % 2 if spot == "hand" else 0
    return {"hand": h["hand"], "amount": amount, **({"spot": spot} if amount and spot != "hand" else {})}


def house_act(state: dict) -> str:
    """Blackjack, about as the book says."""
    h, seat = state["house"], state["you"]["seat"]
    mine = [c["card"][0] for c in next(p for p in h["players"] if p["seat"] == seat)["hands"][h["at"]]["cards"]]
    total, up, legal = BlackjackHand.worth(mine), BlackjackHand.worth([h["cards"][0]["card"][0]]), h["legal"]
    soft = "A" in mine and total == 11 + BlackjackHand.worth([*mine[:mine.index("A")], *mine[mine.index("A") + 1:]])
    if legal["split"] and mine[0] in "A8":
        return "split"
    if legal["double"] and total in (10, 11) and up < 10:
        return "double"
    if soft:
        return "stand" if total > 17 else "hit"
    return "stand" if total > 16 or total > 11 and 1 < up < 7 else "hit"


def asked(state: dict) -> tuple | None:
    """What this seat has to answer now, and a mark that changes with every new question."""
    hand, you = state["hand"], state["you"]
    me = next((p for p in state["people"] if p["id"] == you["id"]), None)
    if state.get("legal"):
        return "act", state["turn_id"]
    if (q := state.get("bid")) and q["yours"] is None:
        return "bid", hand["hand"]
    if (h := state.get("house")) and h["phase"] != "done":
        if h["legal"]:
            return "house_act", state["turn_id"]
        said = any(p["seat"] == you["seat"] and p["said"] for p in h["players"])
        return ("house_bet", h["hand"]) if h["most"] and not said else None
    if (q := state["run_twice"]) and q.get("yours", 0) is None:
        return "run_twice", state["turn_id"]
    if (q := state["flip"]) and you["id"] in q["eligible"] and q["yours"] is None:
        return "flip", q["deadline"]
    if (q := state["choosing"]) and q["yours"]:
        return "choose", q["deadline"]
    last = hand and (hand["hand"], hand["turn"])
    if me and not me["stack"] and (not hand or hand["done"]) and all(r["person"] != you["id"] for r in state["rebuys"]):
        return "rebuy", last
    if me and me["sitting_out"] and me["stack"]:
        return "sit_in", last
    if to := _shows(state):
        return "sweat", hand["hand"], to
    return None


def _shows(state: dict) -> str | None:
    """In a few hands a bot at a practice table that is still in lets a person who has folded see its cards, so that people find out this can be done.
    Which hands follows from the hand's public id, so the same hand always gives the same answer."""
    hand, you = state["hand"], state["you"]
    if not state["table"].get("practice") or not state["table"]["sweat"] or not hand or hand["done"] or hand.get("kind") == "flip":
        return None
    players = {p["person"]: p for p in hand["players"]}
    if you["id"] not in players or players[you["id"]]["folded"] or players[you["id"]]["shown"] or "roll" in hand \
            or random.Random(f"{hand['hand']} {you['seat']}").random() > SHOWS:
        return None
    seen = {(x["from"], x["to"]) for x in state["sweats"]}
    return next((p["id"] for p in state["people"] if not p.get("bot") and not p["left"] and p["id"] in players
                 and players[p["id"]]["folded"] and (you["id"], p["id"]) not in seen), None)


def reply(state: dict, rng: random.Random) -> dict:
    """The command for what is asked."""
    what, _, *more = asked(state)
    turn = {"turn_id": state["turn_id"]}
    if what == "act":
        if state["legal"].get("roll") and rng.random() < .15:
            return {"type": "roll_offer", **turn, "call": rng.choice([25, 50, 75])}
        return {"type": "act", **turn, **decide(state, rng)}
    if what == "bid":
        return {"type": what, "hand": state["hand"]["hand"], "amount": bid(state, rng)}
    if what == "house_bet":
        return {"type": what, **house_bet(state, rng)}
    if what == "house_act":
        return {"type": what, **turn, "action": house_act(state)}
    if what == "sweat":
        return {"type": "sweat", "hand": state["hand"]["hand"], "person": more[0]}
    if what == "run_twice":
        return {"type": "run_twice", **turn, "yes": rng.random() < .85}
    if what == "flip":
        return {"type": "flip_join", "yes": rng.random() < .8}
    if what == "choose":
        q = state["choosing"]
        if (h := q.get("house")) and not h["wait"] and rng.random() < .15:
            return {"type": "house_open", "game": rng.choice(h["games"]), "max_bet": h["usual"]}
        game = rng.choice(q["games"])
        return {"type": "choose_game", "game": game, **({"bomb": True} if q["bomb"] and rng.random() < .25 else {}),
                **({"double": True} if q["double"] and game in DOUBLE and rng.random() < .25 else {})}
    return {"type": "rebuy", "amount": 100 * state["table"]["stakes"]["big_blind"]} if what == "rebuy" else {"type": "sit_in"}


def safe(state: dict) -> dict:
    """For when thinking went wrong: stand pat, check or fold."""
    legal = state["legal"]
    pick = legal.get("pick")
    move = {"action": "take", "cards": legal["take"][:1]} if legal.get("take") else {"action": pick["do"], "cards": list(range(pick["count"]))} if pick else {"action": "draw", "cards": []} if legal["draw"] else {"action": "draw_keep", "keep": True} if legal["draw_keep"] \
        else {"action": "check" if legal["check"] else "fold"}
    return {"type": "act", "turn_id": state["turn_id"], **move}


def delay(state: dict, rng: random.Random) -> float:
    """Seconds a person would take. Only what everybody can see changes it, so it says nothing about the cards.
    Three times faster when no person is left in the hand."""
    wait, hand, legal = rng.triangular(.8, 3, 1.4), state["hand"], state.get("legal")
    if state.get("bid"):
        wait += rng.uniform(1.5, 4)  # seven cards to look at, and a number to think of
    elif legal and legal.get("take"):
        return wait * .6 + (1.5 if len(legal["take"]) == len(hand["auction"]["lots"]) else 0)  # the first one reads the bids before
    if legal and legal["call"]:
        me = next(p for p in hand["players"] if p["seat"] == state["you"]["seat"])
        if legal["call"] >= me["stack"] / 3 or legal["call"] >= hand["pot"] / 2 and legal["call"] >= 10 * state["table"]["stakes"]["big_blind"]:
            wait += rng.uniform(.8, 3)
    people = [p for p in state["people"] if not p.get("bot")]
    if hand and not hand["done"]:
        inside = {p["person"] for p in hand["players"] if not p["folded"]}
        watching = not any(p["id"] in inside for p in people)
    else:
        watching = all(p["sitting_out"] or not p["stack"] for p in people)
    if watching:
        wait /= 3
    opening = hand and hand["bomb"] and hand["street"] in ("flop", "corners") and hand["log"][-1]["type"] == "street"
    return wait + 3 if opening else wait  # as Clock.bomb: the page shows the antes, the deal and the flop first
