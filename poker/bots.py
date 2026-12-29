"""What a bot thinks: a state as one seat is sent it goes in, a command comes out. Knows nothing of tables, hands, sockets or clocks,
so a bot cannot use anything that its seat is not shown. Used by server.py for practice tables and by tools/bots.py.

It deals the rest of the hand to itself many times (odds.py), sees what share of the pot it gets, and then acts by its character: how little is enough to call,
how much it takes to bet, how far it believes the others. So it needs nothing about any one game."""
import random
from dataclasses import dataclass, replace
from itertools import combinations
from math import exp, log, log2

from poker import odds
from poker.games import game as game_of
from poker.ofcplay import choose
from poker.recipes import PASSES
from poker.sidebets import BETS as SIDE_BETS

SHOWS = .07  # of the hands in which a bot is left when a person has folded
BETS = ("bet", "raise", "complete")
DRAWING = ("draw", "split", "discard", "first pass", "second pass", "third pass")  # streets without bets


@dataclass(frozen=True)
class Character:
    """Shares of the pot are measured against an even one: with four players still in, 25 percent of the pot is 1, half of it 2."""
    name: str
    enter: float  # what it takes to come in for a big blind. Each doubling of the price asks for .07 more
    call: float  # the part of the price that its share must be worth: 1 is what the pot pays, less is wishful
    open: float  # what it takes to raise first, before the flop
    bet: float  # and to bet or raise after it. Each raise before asks for more
    often: float  # how often it then does
    bluff: float  # how often it bets with little, when nobody has
    trust: float  # how much it believes a bet of somebody else
    noise: float  # how far its judgement is off
    sizes: tuple[float, ...]  # of the pot
    scoop: float = 0  # how much more it likes a hand that can win every part, and less one that can only win one
    tilt: float = 0  # how much looser after a big loss


CALLER = Character("the caller", .3, .66, 1.2, 1.42, .55, .02, .5, .2, (.33, .5, .5), tilt=.08)  # wants to see it
SOLID = Character("the solid one", .6, .95, .98, 1.18, .85, .08, .9, .1, (.5, .66, .66, 1))
SPLASHER = Character("the splasher", .25, .74, .68, 1.04, .85, .16, .5, .22, (.75, 1, 1, 1), tilt=.15)
ROCK = Character("the quiet one", .48, .86, 1.45, 1.48, .8, .01, .8, .12, (.66, 1, 1))  # rarely raises, and then has it
REGULAR = Character("the regular", .5, .92, .86, 1.12, .88, .1, .8, .07, (.5, 1, 1, 1), scoop=.35)  # knows split pots
CHARACTERS = (CALLER, SOLID, SPLASHER, ROCK, REGULAR)
WHO = {"Ada": SOLID, "Bruno": SPLASHER, "Cleo": CALLER, "Dmitri": ROCK, "Esme": REGULAR, "Felix": replace(SPLASHER, name="the other splasher", open=.8, call=.7, bluff=.1)}
NAMES = list(WHO)


def character(name: str) -> Character:
    """The same name is always the same person."""
    return WHO.get(name.split()[0] if name else "") or CHARACTERS[sum(map(ord, name)) % len(CHARACTERS)]


class _Seat:
    """What one seat sees, as numbers for odds.py."""

    def __init__(self, state: dict, who: Character):
        hand, self.seat, self.who = state["hand"], state["you"]["seat"], who
        self.r = r = game_of(hand["game"]).recipe
        self.me = me = next(p for p in hand["players"] if p["seat"] == self.seat)
        self.mine = [odds.card(c["card"]) for c in me["cards"]]
        self.boards = [[odds.card(c["card"]) for c in b] for b in hand.get("boards", [hand["board"]])]
        self.free = hand.get("by_dice", {}).get("kind") in ("cards", "both")  # a dice bomb: everybody has another number of cards
        dice = hand.get("dice")
        self.out, self.dice = (dice["out"], len(dice["seals"]) - len(dice["thrown"])) if dice else ((), 0)
        self.split = bool(me.get("split")) or not r.cut
        self.draws = "draw" in r.steps and not me["drew"]
        gave = {p["to"]: p["gave"] for p in me.get("passed", [])[-1:]}  # they hold these now
        pushed = {}  # how hard each has pushed: a raise counts whole, a call of a bet a little, and before the flop half as much
        early, raised = True, False
        for e in hand["log"]:
            if e["type"] == "street":
                early, raised = e["name"] == "preflop" or e["name"] in DRAWING and early, False
            elif e["type"] in BETS:
                pushed[e["seat"]], raised = pushed.get(e["seat"], 0) + (.5 if early else 1.3), True
            elif e["type"] == "call" and raised:
                pushed[e["seat"]] = pushed.get(e["seat"], 0) + (.1 if early else .4)
        self.others = []
        if r.team:  # one hand for each other team. Of the partner nobody knows anything: their two cards are any two
            self.team = {self.seat, me["partner"]}
            for p in hand["players"]:
                if not p["folded"] and p["seat"] not in self.team and p["seat"] < p["partner"]:
                    self.others.append(odds.Other(2 * r.count, (), False, 1 + min(2.2, who.trust * sum(pushed.get(s, 0) for s in (p["seat"], p["partner"])))))
        for p in hand["players"] if not r.team else ():
            if p["seat"] != self.seat and not p["folded"] and (p["cards"] or r.count):
                known = [odds.card(c["card"]) for c in p["cards"] if "card" in c]
                count = len(p["cards"]) if self.free or r.discard and hand["street"] in ("turn", "river") else r.count
                best = who.trust * pushed.get(p["seat"], 0)
                if p["drew"]:  # they kept what was good, and more so who wanted no card, or only one
                    best += .8 + who.trust * (1.5 if not p["drew"][-1] else .5 if p["drew"][-1] == 1 else 0)
                best += 2 * ("pass" in r.steps)  # everybody keeps their best
                known = (known or [odds.card(c) for c in gave.get(p["seat"], []) if odds.card(c) not in self.mine])[:count]
                self.others.append(odds.Other(count, known, "draw" in r.steps and not p["drew"], 1 + min(2.2, best)))
        self.passes = sum(e["type"] == "street" and "pass" in e["name"] for e in hand["log"])

    def ask(self, options, rng, **more):
        more = {"out": self.out, "dice": self.dice, "split": self.split, "free": self.free} | more
        return odds.compare(self.r, options, self.boards, self.others, rng, **more)

    def best(self, options, rng, feel=None, **more) -> int:
        """Which option is worth most. With many of them a quick look leaves six. `feel`: what people like about each, as a share of the pot: many are worth the same, and then it decides."""
        def rank(got, left):
            return sorted(range(len(left)), key=lambda i: -got[i][0] - self.who.scoop * got[i][1] / 4 - (feel[left[i]] if feel else 0))
        left = list(range(len(options)))
        if len(options) > 8:
            left = [left[i] for i in rank(self.ask(options, rng, n=24, **more), left)[:6]]
        return left[rank(self.ask([options[i] for i in left], rng, n=90, **more), left)[0]]

    def worth(self, rng) -> tuple[float, float]:
        """(share of the pot, how often all of it), if everybody who is in stays in."""
        options = [(self.mine, 2 * self.r.team)]
        if self.draws:  # it will draw, or not
            game = odds.showdown(self.r)
            hand = self.mine if self.split else game.split(self.mine)
            kept = odds.keep(game, hand, game.board(self.boards[0], self.out) if self.boards[0] else None)
            options = [(hand, 0), (kept, len(hand) - len(kept))]
            return max(self.ask(options, rng, split=True))
        if "pass" in self.r.steps and self.passes < 3:
            options = self.kept(PASSES[self.passes])[:4]
        return max(self.ask(options, rng))

    def kept(self, count: int) -> list[tuple[list[int], int]]:
        """What may stay when `count` cards are passed, what looks best first."""
        game = odds.showdown(self.r)
        board = game.board(self.boards[0]) if self.boards[0] else None
        return [(list(cards), count) for cards in sorted(combinations(self.mine, len(self.mine) - count), key=lambda cards: odds.liking(game, cards, board), reverse=True)]


def strength(game: str, hole: list[str], board: list[str], rng: random.Random | None = None) -> float:
    """The share of the pot these cards get against one hand of any cards."""
    r = game_of(game).recipe
    boards = [[odds.card(c) for c in board]] * r.boards
    return odds.compare(r, [([odds.card(c) for c in hole], 0)], boards, [odds.Other(len(hole))], rng or random.Random(1), free=game == "nlhe" and len(hole) != 2)[0][0]


def _places(mine: list[int], cards) -> list[int]:
    return [i for i, c in enumerate(mine) if c in cards]


def _draw(s: _Seat, first: int, rng: random.Random) -> dict:
    """Every way to throw cards away, played out."""
    stay, rest = s.mine[:first], s.mine[first:]
    ways = [away for n in range(len(rest) + 1) for away in combinations(rest, n)]
    ranks, suits = [c // 4 for c in rest], [c & 3 for c in rest]
    good = [c for c in rest if "five" in s.r.parts and (ranks.count(c // 4) > 1 or suits.count(c & 3) > 3)]
    made = ()
    if s.boards[0] and s.r.parts[0] == "omaha":
        board = odds.showdown(s.r).board(s.boards[0], s.out)
        made = max((board.two(a, b), a, b) for a, b in combinations(rest, 2))[1:] if board.keys else ()
    # Nobody likes to break a pair, four of a suit, or what goes with the board.
    feel = [-.03 * sum(c in good for c in away) - .015 * sum(c in made for c in away) - .01 * sum(c >= 48 for c in away) for away in ways]
    away = ways[s.best([([*stay, *(c for c in rest if c not in away)], len(away)) for away in ways], rng, feel)]
    return {"action": "draw", "cards": [first + i for i in _places(rest, away)]} | ({"open": True} if len(away) == 1 and rng.random() < .8 else {})


def _pick(s: _Seat, legal: dict, rng: random.Random) -> dict | None:
    """The questions that are not about chips."""
    if pick := legal.get("pick"):
        if pick["do"] == "pass":
            options = s.kept(pick["count"])[:10]
            kept = options[s.best(options, rng)][0]
            return {"action": "pass", "cards": [i for i, c in enumerate(s.mine) if c not in kept]}
        if pick["do"] == "split":
            def looks(two):
                rest = [c for c in s.mine if c not in two]
                return 1.5 * odds.START[two[0]][two[1]] + sum(odds.START[a][b] for a, b in combinations(rest, 2)) / len(rest)
            twos = sorted(combinations(s.mine, 2), key=looks, reverse=True)[:8]
            options = [([*two, *(c for c in s.mine if c not in two)], 0) for two in twos]
            if s.draws:
                game = odds.showdown(s.r)
                options = [(kept := odds.keep(game, hand, None), len(hand) - len(kept)) for hand, _ in options]
            return {"action": "split", "cards": _places(s.mine, twos[s.best(options, rng, [.01 * odds.START[a][b] for a, b in twos], split=True)])}  # a pair or two high cards look right for Hold'em
        ways = list(combinations(range(len(s.mine)), pick["count"]))
        return {"action": "discard", "cards": list(ways[s.best([([c for i, c in enumerate(s.mine) if i not in away], 0) for away in ways], rng)])}
    if legal["draw"]:
        return _draw(s, legal["draw"].get("from", 0), rng)
    if legal["draw_keep"]:  # the open card is the last one
        return {"action": "draw_keep", "keep": s.best([(s.mine, 0), (s.mine[:-1], 1)], rng, gone=[s.mine[-1]]) == 0}
    return None


def _lots(state: dict, s: _Seat, rng: random.Random) -> list[tuple[int, float]]:
    """(lot, share of the pot with it) for each open card that is left."""
    lots = [(k, odds.card(lot["cards"][0]["card"])) for k, lot in enumerate(state["hand"]["auction"]["lots"]) if lot["seat"] is None]
    got = s.ask([([*s.mine, c], 0) for _, c in lots], rng, split=not s.r.cut)
    return [(k, share) for (k, _), (share, _) in zip(lots, got)]


def _who(state: dict) -> Character:
    you = state["you"]
    return character(next((p["name"] for p in state.get("people", []) if p["id"] == you.get("id")), ""))


def _loss(state: dict) -> float:
    """How big the worst of the last four hands was for this seat, in parts of 60 big blinds, up to 1. All of it was seen by everybody."""
    stacks = [next((p["stack"] for p in h["players"] if p.get("person") == state["you"].get("id")), None) for h in state.get("history", [])[-5:]]
    lost = max([a - b for a, b in zip(stacks, stacks[1:]) if a is not None and b is not None], default=0)
    return min(1, max(0, lost / (60 * state["table"]["stakes"]["big_blind"]) - .5) * 2)


def bid(state: dict, rng: random.Random) -> int:
    """What the best open card is worth to this seat more than a middling one, in a pot of the usual size. Now and then nothing."""
    who, big, most = _who(state), state["table"]["stakes"]["big_blind"], state["bid"]["most"]
    if rng.random() < .12:
        return 0
    got = sorted((share for _, share in _lots(state, _Seat(state, who), rng)), reverse=True)
    amount = big * max(0, (got[0] - got[len(got) // 2]) * 25 * (1.4 - who.call / 2) * exp(rng.gauss(0, 3 * who.noise)))
    step = max(1, big // 2)
    return min(most, max(state["hand"]["auction"]["most"] // 2, most // 4), int(amount / step) * step)


def decide(state: dict, rng: random.Random, who: Character | None = None) -> dict:
    """The fields of an `act` message, taken from what `legal` allows. `who`: for tools; else the name says it."""
    who, hand, legal = who or _who(state), state["hand"], state["legal"]
    s, big = _Seat(state, who), state["table"]["stakes"]["big_blind"]
    if legal.get("take"):
        return {"action": "take", "cards": [max(_lots(state, s, rng), key=lambda x: x[1])[0]]}
    if move := _pick(s, legal, rng):
        return move
    share, scoop = s.worth(rng)
    loose = who.tilt * _loss(state)
    nuts = share > .985
    same = random.Random(f"{hand.get('hand')} {s.seat}").gauss(0, 1)  # who likes their cards does so for the whole hand
    seen = min(1, share * exp(who.noise * (.8 * same + .5 * rng.gauss(0, 1))))
    if who.scoop and (len(s.r.parts) > 1 or len(s.boards) > 1):
        seen *= 1 + who.scoop * (scoop / max(share, .05) - .45)
    early = len(s.boards[0]) == 0
    n, parts = len(s.others) + 1, len(s.r.parts) * len(s.boards)
    plain = seen
    if not nuts:  # with more parts everybody has a share of something. People feel how good their cards are for this game, not the few percent that it makes
        seen = max(0, 1 + (seen * n - 1) * min(1.25 if early else 1.75, 1 + .25 * (parts - 1))) / n
    known = .3 * (s.r.parts == ("holdem",))  # Hold'em alone: everybody has seen it on television, and knows that there are hands to throw away
    even = seen * n  # 1: as good as the others
    me, call, pot = s.me, min(legal["call"] or 0, s.me["stack"]), max(1, hand["pot"] // (1 + s.r.team))  # in a team all chips here are those of one partner
    if s.r.team:
        me = me | {"stack": min(p["stack"] for p in hand["players"] if p["seat"] in s.team)}
        call = min(call, me["stack"])
    log = hand["log"]
    bets = [i for i, e in enumerate(log) if e["type"] == "street"]
    here = log[bets[-1]:]
    raises = sum(e["type"] in BETS for e in here)
    acted = {e["seat"] for e in here if e["type"] in ("check", "call", *BETS)} | {s.seat}
    last = all(p["folded"] or p["all_in"] or p["seat"] in acted or p.get("partner") in acted for p in hand["players"])
    river = len(s.boards[0]) == sum(s.r.deals) and not s.dice

    if raise_ := legal["raise"]:
        takes = (who.open if early else who.bet) + (.24 + known if early else .22) * raises - (.06 if last and not raises else 0) - loose + known * early / 2 - (.12 if me["stack"] < .7 * pot else 0)
        takes += .05 * max(0, n - 3)  # somebody of so many has something
        if me["stack"] >= pot:
            takes += .8 * min(.5, (pot + 2 * call) / me["stack"])  # a pot that eats up a stack is another matter than one with many chips behind
        if nuts and not early:
            does = rng.random() < (.95 if river else .85 if who is not CALLER else .6)
        else:
            takes -= .12 * (last and river and not raises)  # nobody is left who would bet it for them
            often = who.often if even < takes + .5 else (1 + who.often) / 2
            does = rng.random() < often / (1 + exp(min(50, (takes - even) / .09)))
        value = does
        if not does and not early and even < .75 and raises < 2:
            does = rng.random() < who.bluff * (1.6 if last else 1) * (1.4 if n == 2 else .6) * (1 if not raises else .25)
        if does:
            amount = me["bet"] + call + int((pot + call) * (rng.choice(who.sizes) if not early else max(.66, rng.choice(who.sizes))))
            if s.r.limit == "no" or amount - me["bet"] != call + pot + call:  # nobody but the button for the pot makes odd numbers
                step = max(1, big // 2) * (1 if amount < 10 * big else 5 if amount < 50 * big else 10)
                amount = round(amount / step) * step
            amount = min(raise_["max"], max(raise_["min"], amount))
            if me["stack"] - (amount - me["bet"]) < .3 * pot:
                amount = raise_["max"]  # what is left is too little to play with
            puts = amount - me["bet"]
            sure = nuts or value and even > takes + .2 or puts <= max(12 * big, me["stack"] / 3)
            if not sure and raise_["min"] - me["bet"] <= me["stack"] / 4:
                amount, sure = max(raise_["min"], me["bet"] + call + int((pot + call) / 3)), not raises
                sure = sure and amount - me["bet"] <= me["stack"] / 3
            if sure and amount <= raise_["max"]:
                return {"action": raise_["kind"], "amount": amount}
    if legal["check"]:
        return {"action": "check"}
    if legal["call"] is None:
        return {"action": "fold"}
    if nuts:
        return {"action": "call"}
    if early and call <= max(12 * big, me["stack"] / 6):
        ok = even > who.enter + known - loose + .07 * max(0, log2(max(1, call / big))) - (.15 if last and call <= big else 0) + .8 * call / me["stack"]
    else:
        price = call / (pot + call)
        eager = who.call - loose + (.12 if river else 0)  # nothing comes any more
        if call > 8 * big:
            eager += (1 - eager) * min(.5, 1.2 * call / me["stack"])  # for a whole stack even they think again
        if price < .25 and pot > me["stack"] and even > .6:
            eager *= .75  # too much of it is in there already
        ok = (plain if price < .3 else (plain + seen) / 2) > max(.05, price * eager)  # what is cheap they go by the price
    return {"action": "call" if ok else "fold"}


def house_bet(state: dict, rng: random.Random) -> dict:
    """Against a bank: one to five big blinds, now and then nothing, and now and then a side bet with it."""
    h, big = state["house"], state["table"]["stakes"]["big_blind"]
    spot = "hand" if h["game"] == "blackjack" else rng.choice(["player", "player", "banker", "banker", "banker", "tie"])
    amount = 0 if rng.random() < .1 else min(h["most"][spot], big * (1 if spot == "tie" else rng.choice([1, 2, 2, 3, 5])))
    amount -= amount % 2 if spot == "hand" else 0
    out = {"hand": h["hand"], "amount": amount, **({"spot": spot} if amount and spot != "hand" else {})}
    if amount and h["side_max"] and rng.random() < .3:
        most = min(h["side_max"], max(1, big // 5) * rng.choice([1, 1, 2]))
        sides = {bet: most for bet in SIDE_BETS[h["game"]] if rng.random() < .6}
        if sides and (h["funds"] is None or amount + sum(sides.values()) <= h["funds"]):
            out["sides"] = sides
    return out


def house_act(state: dict) -> str:
    """Blackjack, by the book like the button."""
    return state["house"]["legal"]["book"]


def ofc_set(state: dict, rng: random.Random, tries: int = 14) -> dict:
    """Open-face: which cards go where, from what this seat sees."""
    h, seat = state["ofc"], state["you"]["seat"]
    mine, codes = h["mine"], lambda faces: [c["card"] for c in faces]
    own = next(p for p in h["players"] if p["seat"] == seat)["rows"]
    dead = codes([*mine["dead"], *(c for p in h["players"] if p["seat"] != seat for r in p["rows"] for c in r)])
    rows = choose([codes(r) for r in own], codes(mine["cards"]), dead, h["jokers"], tries, rng)
    return {"type": "ofc_set", "hand": h["hand"], "round": mine["round"], **dict(zip(("front", "middle", "back"), rows))}


def _match(state: dict) -> dict | None:
    """The open-face match this seat plays in, when it is asked for cards there."""
    own = state["you"].get("openface")
    m = own and next((m for m in (state.get("openface") or {"matches": []})["matches"] if m["match"] == own["match"]), None)
    return m if m and m["running"] and (m["hand"].get("mine") or {}).get("now") else None


def openface_set(state: dict, rng: random.Random, tries: int = 14) -> dict:
    m = _match(state)
    seat = next(p["seat"] for p in m["hand"]["players"] if p["person"] == state["you"]["id"])  # counted in the match, not at the table
    return {**ofc_set({"ofc": m["hand"], "you": {"seat": seat}}, rng, tries), "type": "openface_set", "match": m["match"]}


def asked(state: dict) -> tuple | None:
    """What this seat has to answer now, and a mark that changes with every new question."""
    hand, you = state["hand"], state["you"]
    me = next((p for p in state["people"] if p["id"] == you["id"]), None)
    if q := state.get("see"):  # money for showing cards. Whoever offered it waits
        return ("see_answer", state["turn_id"]) if q["to"] == you["id"] and not q["no"] else None
    if state.get("legal"):
        return "act", state["turn_id"], bool(state["legal"].get("see"))  # after an offer it is asked again
    if (q := state.get("bid")) and q["yours"] is None:
        return "bid", hand["hand"]
    if (h := state.get("house")) and h["phase"] != "done":
        if q := state.get("peel"):
            return ("peel_turn", h["hand"], h["turn"]) if q["by"] == you["id"] else None
        if h["legal"]:
            return "house_act", state["turn_id"]
        said = any(p["seat"] == you["seat"] and p["said"] for p in h["players"])
        return ("house_bet", h["hand"]) if h["most"] and not said else None
    if (h := state.get("ofc")) and h["mine"] and h["mine"]["now"]:
        return "ofc_set", h["hand"], h["mine"]["round"]
    if (own := you.get("openface")) and own["asks"]:
        return "openface_answer", own["asks"][0]["ask"]
    if m := _match(state):
        return "openface_set", m["hand"]["hand"], m["hand"]["mine"]["round"]
    if state["table"].get("only"):
        return None  # no chips and no poker there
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
        if (may := state["legal"].get("see")) and rng.random() < .15 and not next(p for p in state["people"] if p["id"] == may["person"]).get("bot"):  # two bots would only keep everybody waiting
            amount = rng.choice([1, 2, 3]) * state["table"]["stakes"]["big_blind"]
            if may["most"] is None or amount <= may["most"]:
                seat = next(p["seat"] for p in state["people"] if p["id"] == may["person"])
                seen = {c["place"] for c in state["shown"].get(str(seat), [])}
                down = [i for i, c in enumerate(next(p["cards"] for p in state["hand"]["players"] if p["seat"] == seat)) if c.get("down") and i not in seen]
                return {"type": "see_ask", **turn, "card": rng.choice([*down, None]), "amount": amount}
        return {"type": "act", **turn, **decide(state, rng)}
    if what == "see_answer":
        return {"type": what, **turn, "ok": rng.random() < .5}  # whatever they hold
    if what == "bid":
        return {"type": what, "hand": state["hand"]["hand"], "amount": bid(state, rng)}
    if what == "house_bet":
        return {"type": what, **house_bet(state, rng)}
    if what == "house_act":
        return {"type": what, **turn, "action": house_act(state)}
    if what == "ofc_set":
        return ofc_set(state, rng)
    if what == "openface_set":
        return openface_set(state, rng)
    if what == "openface_answer":
        return {"type": what, "ask": state["you"]["openface"]["asks"][0]["ask"], "ok": True}
    if what == "peel_turn":
        return {"type": what, "hand": state["house"]["hand"], "turn": state["house"]["turn"]}
    if what == "sweat":
        return {"type": "sweat", "hand": state["hand"]["hand"], "person": more[0]}
    if what == "run_twice":
        return {"type": "run_twice", **turn, "yes": rng.random() < .85}
    if what == "flip":
        return {"type": "flip_join", "yes": rng.random() < .8}
    if what == "choose":
        q = state["choosing"]
        if (h := q.get("ofc")) and h["fits"] and rng.random() < .12:
            return {"type": "ofc_open", "point": h["point"], "jokers": h["jokers"]}
        if (h := q.get("house")) and not h.get("wait") and rng.random() < .15:
            game = rng.choice(h["games"])
            return {"type": "house_open", "game": game, "max_bet": h["usual"], "sides": h["usual"] <= h["sides"].get(game, 0) and rng.random() < .7}
        game = rng.choice(q["games"])
        return {"type": "choose_game", "game": game, **({"bomb": rng.choice([True, "dice"]) if state["table"].get("bomb_dice", "off") != "off" else True} if q["bomb"] and rng.random() < .25 else {}),
                **({"double": True} if q["double"] and game_of(game).double and rng.random() < .25 else {})}
    return {"type": "rebuy", "amount": 100 * state["table"]["stakes"]["big_blind"]} if what == "rebuy" else {"type": "sit_in"}


def safe(state: dict) -> dict:
    """For when thinking went wrong: stand pat, check or fold."""
    if (h := state.get("ofc")) and h["mine"]:
        return ofc_set(state, random.Random(0), 1)
    legal = state["legal"]
    pick = legal.get("pick")
    move = {"action": "take", "cards": legal["take"][:1]} if legal.get("take") else {"action": pick["do"], "cards": list(range(pick["count"]))} if pick else {"action": "draw", "cards": []} if legal["draw"] else {"action": "draw_keep", "keep": True} if legal["draw_keep"] \
        else {"action": "check" if legal["check"] else "fold"}
    return {"type": "act", "turn_id": state["turn_id"], **move}


def delay(state: dict, rng: random.Random) -> float:
    """Seconds a person would take. Only what everybody can see changes it, so it says nothing about the cards.
    Three times faster when no person is left in the hand."""
    hand, legal = state["hand"], state.get("legal")
    if state["table"].get("only") and state["you"]["openface"]["asks"]:
        return rng.uniform(.5, 1)  # it always says yes
    if hand is None and (q := state.get("peel")):
        return max(0, q["from"] - state["now"]) / 1000 + rng.uniform(.8, 1.8)  # once the page has dealt the card. No bot keeps the table waiting for a card
    wait = min(7, max(.8, exp(rng.gauss(log(1.9), .55))))  # as people here: half of their answers in 2 seconds, one in ten takes over 4
    if legal and hand and (legal.get("pick") or legal["draw"]):
        wait = min(9, 2.2 * wait)  # which cards to keep takes them twice as long and more
    elif legal and hand and hand["log"][-1]["type"] == "street":
        wait += rng.uniform(.4, 1.6)  # the first one looks at the new cards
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
        watching = not state["table"].get("only") and all(p["sitting_out"] or not p["stack"] for p in people)
    if watching:
        wait /= 3
    opening = hand and hand["bomb"] and hand["street"] in ("flop", "corners") and hand["log"][-1]["type"] == "street"
    return wait + 3 if opening else wait  # as Clock.bomb: the page shows the antes, the deal and the flop first
