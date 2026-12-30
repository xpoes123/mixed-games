"""Pineapple open-face Chinese poker for two or three. `Deal` has the rules and the deck, `OfcTable` is the table's side of it.

While a hand runs it is `Table.hand`, in place of a poker hand, as a round with a bank is (house.py): so it is stored, held for an update,
voided and waited for in the same way. Stacks do not change until it is over. Nothing here may put a card in an exception message or a log.

The rules, and where they are from, are in docs/OFC.md. In short: five cards, all set; then four times three cards, two set and one thrown away
face down. Front of three, middle and back of five; back >= middle >= front, or the hand is fouled. A point for each row won, three more for all
three, royalties as usual, the difference of both hands. Queens or better in front bring Fantasyland: 14 cards at once with queens, 15 with kings,
16 with aces, 17 with three of a kind. Who has three of a kind in front or four of a kind in the back there stays, with 14.
"""
import secrets
from collections import Counter
from functools import lru_cache
from itertools import combinations_with_replacement
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from poker.engine import CARDS, IllegalAction, seal

MAX_PLAYERS = 3
ROOM = (3, 5, 5)  # front, middle, back
JOKERS = ("X1", "X2")
ROUNDS = 5
SCOOP = 3
STAY = 14
MAX_PAST = 10
PAUSE = 1.2  # seconds before the first decision, while the page deals
MOST = 10_000_000
RANKS = "..23456789TJQKA"
NAMES = ["", "", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Jack", "Queen", "King", "Ace"]
FRONT, MIDDLE, BACK = range(3)
_MIDDLE, _BACK = {3: 2, 4: 4, 5: 8, 6: 12, 7: 20, 8: 30}, {4: 2, 5: 4, 6: 6, 7: 10, 8: 15}


# ---- what cards are worth. A value is (kind, ranks that decide), kinds from 0 high card to 8 straight flush. A front has only three
# ranks to compare, so the same pair with a fourth card in the middle is higher, as it must be

@lru_cache(20_000)
def _worth(ranks: tuple, flush: bool) -> tuple:
    """`ranks`: high to low."""
    groups = sorted(Counter(ranks).items(), key=lambda g: (-g[1], -g[0]))
    counts, order = [n for _, n in groups], [r for r, _ in groups]
    if len(ranks) == 3:
        return ({3: 3, 2: 1, 1: 0}[counts[0]], *order)
    if len(order) == 5:
        top = ranks[0] if ranks[0] - ranks[4] == 4 else 5 if ranks == (14, 5, 4, 3, 2) else 0
        return (8 if flush else 4, top) if top else (5 if flush else 0, *order)
    return ({(4, 1): 7, (3, 2): 6, (3, 1): 3, (2, 2): 2, (2, 1): 1}[tuple(counts[:2])], *order)


@lru_cache(20_000)
def _ways(ranks: tuple, suited: bool, wild: int) -> list[tuple]:
    """Everything these cards can be with so many jokers or cards still to come, best first: (value, the ranks for them, is it a flush).
    One of them is any card that is not in the same row. So no five of a kind, and in a flush no rank twice."""
    size, out = len(ranks) + wild, {}
    for more in combinations_with_replacement(range(14, 1, -1), wild):
        full = tuple(sorted(ranks + more, reverse=True))
        if any(full.count(r) > 4 for r in more):
            continue
        for flush in {suited and size == 5, not wild and suited and size == 5}:
            if not flush or len(set(full)) == 5:
                out.setdefault(_worth(full, flush), (more, flush))
    return sorted(((v, *how) for v, how in out.items()), reverse=True)


class Best(NamedTuple):
    value: tuple
    stands: tuple  # for each joker the card it is


def is_joker(card: str) -> bool:
    return card in JOKERS


def best(cards: list[str], limit: tuple | None = None, free: int = 0) -> Best | None:
    """The best that a row can be without being worth more than `limit`. `free`: places that are still empty. None: it cannot."""
    real = [c for c in cards if c not in JOKERS]
    ranks, suits = tuple(sorted((RANKS.index(c[0]) for c in real), reverse=True)), {c[1] for c in real}
    wild = len(cards) - len(real) + free
    way = next((w for w in _ways(ranks, len(suits) < 2, wild) if limit is None or w[0] <= limit), None)
    if not way:
        return None
    stands, used = [], set(real)
    for r in way[1] if not free else ():
        s = next(s for s in "shdc" if RANKS[r] + s not in used and (not suits or (s in suits) == way[2] or len(suits) > 1))
        stands.append(RANKS[r] + s)
        used.add(stands[-1])
    return Best(way[0], tuple(stands))


def _chain(rows: list[list[str]]) -> list[Best] | None:
    """The back first, then the middle, then the front, each as good as the one behind it lets it be. A joker counts in its own row alone, so
    what is best for one row is never worse for another, and when this finds nothing every way fouls. Empty places count as cards that fit."""
    out, limit = [], None
    for i in (BACK, MIDDLE, FRONT):
        if not (x := best(rows[i], limit, ROOM[i] - len(rows[i]))):
            return None
        out.insert(0, x)
        limit = x.value
    return out


def is_foul(rows: list[list[str]]) -> bool:
    """Is it certain, whatever still comes? For a full hand: is it fouled?"""
    return _chain(rows) is None


class Score(NamedTuple):
    foul: bool
    rows: list[Best]


def score(rows: list[list[str]]) -> Score:
    """Of a full hand. Fouled: what each row would be by itself, for its name only."""
    chain = _chain(rows)
    return Score(chain is None, chain or [best(r) for r in rows])


def royalty(row: int, value: tuple) -> int:
    kind, high = value[:2]
    if row == FRONT:
        return high + 8 if kind == 3 else max(0, high - 5) if kind == 1 else 0
    if kind == 8 and high == 14:
        return 50 if row == MIDDLE else 25
    return (_MIDDLE if row == MIDDLE else _BACK).get(kind, 0)


def fantasy_for(front: tuple) -> int:
    """How many cards in Fantasyland this front brings, 0 for none."""
    return 17 if front[0] == 3 else {12: 14, 13: 15, 14: 16}.get(front[1], 0) if front[0] == 1 else 0


def stays(values: list[tuple]) -> bool:
    return values[FRONT][0] == 3 or values[BACK][0] >= 7


def name(value: tuple) -> str:
    def many(r):
        return NAMES[r] + ("es" if r == 6 else "s")

    kind, a, b = value[0], value[1], (*value, 0)[2]
    return [f"{NAMES[a]} high", f"Pair of {many(a).lower()}", f"{many(a)} and {many(b).lower()}", f"Three {many(a).lower()}", f"{NAMES[a]} high straight",
            f"{NAMES[a]} high flush", f"{many(a)} full of {many(b).lower()}", f"Four {many(a).lower()}", "Royal flush" if a == 14 else "Straight flush"][kind]


def compare(a: Score, b: Score) -> dict:
    """a against b, in points for a: each row, all three, and the royalties of a less those of b."""
    if a.foul or b.foul:
        rows = [b.foul - a.foul] * 3
    else:
        rows = [(x.value > y.value) - (x.value < y.value) for x, y in zip(a.rows, b.rows)]
    extra = [0 if s.foul else sum(royalty(i, r.value) for i, r in enumerate(s.rows)) for s in (a, b)]
    scoop = SCOOP * rows[0] if abs(sum(rows)) == 3 else 0
    return {"rows": rows, "scoop": scoop, "royalties": extra[0] - extra[1], "points": sum(rows) + scoop + extra[0] - extra[1]}


def pay(points: dict[int, int], point: int, stacks: dict[int, float]) -> tuple[dict[int, int], dict[int, int]]:
    """What each seat wins or loses in chips, and what is missing from those who cannot pay it all. In the order of `points`, from the left of the button.

    Everything is settled at once, against the sum of a player's points. Who loses pays what the stack has. When that is not all, those who won get
    their part of what there is, by what they won, and the odd chips go to the first of them. `stacks` is all somebody can pay with: Deal.settled adds
    what their bankroll still gives.
    """
    owed = {s: -n * point for s, n in points.items() if n < 0}
    paid = {s: min(n, stacks[s]) for s, n in owed.items()}
    due = {s: n * point for s, n in points.items() if n > 0}
    pool, whole = sum(paid.values()), sum(due.values())
    got = {s: pool * n // whole for s, n in due.items()}
    for s in list(got)[:pool - sum(got.values())]:
        got[s] += 1
    return {s: got.get(s, 0) - paid.get(s, 0) for s in points}, {s: owed[s] - paid[s] for s in owed if owed[s] > paid[s]}


def new_deck(jokers: bool) -> dict:
    """As in engine.py: `cards` sits at public positions, `order` is the secret order the positions are dealt in."""
    rng, cards = secrets.SystemRandom(), [*CARDS, *(JOKERS if jokers else ())]
    n = len(cards)
    return {"cards": rng.sample(cards, n), "salts": [secrets.token_hex(16) for _ in range(n)], "order": rng.sample(range(n), n)}


class Deal:
    """As much like engine.Hand as the table needs. `seats`: with their stacks. `fantasy`: seat -> how many cards."""
    last_call, waiting = False, None
    back: dict[int, float] = {}  # seat -> what their bankroll can add at the end, see _ofc_end. Never sent and never kept: it tells their limit

    @classmethod
    def new(cls, deal_id: str, seats: list[tuple[int, int]], button: int, point: int, jokers: bool = False, fantasy: dict[int, int] | None = None) -> "Deal":
        fantasy = fantasy or {}
        if not 2 <= len(seats) <= MAX_PLAYERS or button not in dict(seats) or point < 1 or any(n not in (14, 15, 16, 17) for n in fantasy.values()):
            raise ValueError("bad deal")
        d = cls()
        ring = sorted(seats, key=lambda s: (s[0] <= button, s[0]))  # left of the button first, the button last
        d.id, d.button, d.point, d.jokers, d.start = deal_id, button, point, jokers, [list(s) for s in ring]
        d.deck, d.used = new_deck(jokers), 0
        # Cards are places in the deck. "hand": dealt and not set yet
        d.boards = {s: {"rows": [[], [], []], "hand": [], "dead": [], "fantasy": fantasy.get(s, 0)} for s, _ in ring}
        d.round, d.to_act, d.done, d.turn, d.log = 0, None, False, 0, []
        for s, n in fantasy.items():
            if s in d.boards:
                d.boards[s]["hand"] = d._next(n)
        d._go_on()
        return d

    _KEPT = ("id", "button", "point", "jokers", "start", "deck", "used", "round", "to_act", "done", "turn", "log")

    def dump(self) -> dict:
        """SECRET. JSON has no numbers as keys, hence the lists."""
        return {"v": 1, "ofc": {**{k: getattr(self, k) for k in self._KEPT}, "boards": [[s, b] for s, b in self.boards.items()]}}

    @classmethod
    def load(cls, dumped: dict) -> "Deal":
        d, kept = cls(), dumped["ofc"]
        for k in cls._KEPT:
            setattr(d, k, kept[k])
        d.boards = {s: b for s, b in kept["boards"]}
        return d

    # ---- what the table asks

    @property
    def players(self) -> list[int]:
        return [s for s, _ in self.start]

    @property
    def to_pass(self) -> tuple[int, ...]:
        """Everybody else is done: the seats in Fantasyland that have not set their cards."""
        return () if self.done or self.to_act is not None else tuple(s for s, b in self.boards.items() if b["hand"])

    def round_of(self, seat: int) -> int:
        """The round that this seat sets cards in, 0 for Fantasyland."""
        return 0 if self.boards[seat]["fantasy"] else self.round

    def codes(self, places: list[int]) -> list[str]:
        return [self.deck["cards"][i] for i in places]

    def rows(self, seat: int) -> list[list[str]]:
        return [self.codes(r) for r in self.boards[seat]["rows"]]

    def blind(self, seat: int | None) -> bool:
        """Still setting in Fantasyland: that is done without a look at what the others set, or waiting would pay."""
        own = self.boards.get(seat)
        return bool(own and own["fantasy"] and own["hand"] and not self.done)

    def seen_by(self, seat: int) -> list[str]:
        """What lies open elsewhere, and what this seat threw away."""
        own = self.boards[seat]
        return self.codes([*own["dead"], *(i for s, b in self.boards.items() if s != seat and (self.done or not b["fantasy"] and not self.blind(seat)) for r in b["rows"] for i in r)])

    # ---- the hand

    def _next(self, n: int) -> list[int]:
        self.used += n
        return self.deck["order"][self.used - n:self.used]

    def _go_on(self) -> None:
        """Whose turn it is. The cards of a round are dealt to all at once, so that people can think while they wait. They are set in turn."""
        ring = [s for s in self.players if not self.boards[s]["fantasy"]]
        self.to_act = next((s for s in ring if self.boards[s]["hand"]), None)
        if self.to_act is None and ring and self.round < ROUNDS:
            self.round += 1
            for s in ring:
                self.boards[s]["hand"] = self._next(5 if self.round == 1 else 3)
            self.to_act = ring[0]
        if self.to_act is None and not any(b["hand"] for b in self.boards.values()):
            self.done = True
            self.turn += 1
            self.log += [{"seat": s, "round": 0, "rows": b["rows"]} for s, b in self.boards.items() if b["fantasy"]]

    def set(self, seat: int, rows: list[list[int]]) -> None:
        """`rows`: for the front, the middle and the back which of the cards in hand go there. The rest is thrown away.
        In Fantasyland nothing that anybody else sees changes by it, `turn` neither, until all is over."""
        b, places = self.boards.get(seat), [k for r in rows for k in r]
        if self.done or not b or not b["hand"] or not b["fantasy"] and seat != self.to_act:
            raise IllegalAction("illegal")
        n = 13 if b["fantasy"] else 5 if self.round == 1 else 2
        if len(rows) != 3 or len(places) != n or len(set(places)) != n or not all(0 <= k < len(b["hand"]) for k in places) \
                or any(len(b["rows"][i]) + len(rows[i]) > ROOM[i] for i in range(3)):
            raise IllegalAction("illegal")
        put = [[b["hand"][k] for k in r] for r in rows]
        b["dead"] = [*b["dead"], *(c for k, c in enumerate(b["hand"]) if k not in places)]
        b["rows"], b["hand"] = [[*old, *new] for old, new in zip(b["rows"], put)], []
        if not b["fantasy"]:
            self.log = [*self.log, {"seat": seat, "round": self.round, "rows": put}]
            self.turn += 1
        self._go_on()

    def act(self, *_, **__) -> None:
        raise IllegalAction("illegal")  # the commands of poker

    def legal(self, seat: int | None = None) -> dict:
        return {}

    # ---- the end

    def pairs(self) -> list[dict]:
        """Everybody against everybody else once: {"a", "b", and compare() for a}."""
        scores = {s: score(self.rows(s)) for s in self.players}
        return [{"a": a, "b": b, **compare(scores[a], scores[b])} for n, a in enumerate(self.players) for b in self.players[n + 1:]]

    def points(self) -> dict[int, int]:
        total = dict.fromkeys(self.players, 0)
        for x in self.pairs():
            total[x["a"]] += x["points"]
            total[x["b"]] -= x["points"]
        return total

    def settled(self) -> tuple[dict[int, int], dict[int, int]]:
        return pay(self.points(), self.point, {s: n + self.back.get(s, 0) for s, n in self.start})

    def debts(self) -> dict[int, int]:
        """Seat -> what they pay beyond their stack: it comes from the bankroll."""
        won = self.settled()[0]
        return {s: -won[s] - n for s, n in self.start if n + won[s] < 0}

    def stacks(self) -> dict[int, int]:
        won = self.settled()[0] if self.done else {}
        return {s: max(0, n + won.get(s, 0)) for s, n in self.start}

    def fantasy_next(self, seat: int) -> int:
        """How many cards in Fantasyland this seat gets in its next hand."""
        x = score(self.rows(seat))
        if x.foul:
            return 0
        values = [r.value for r in x.rows]
        return STAY * stays(values) if self.boards[seat]["fantasy"] else fantasy_for(values[FRONT])

    # ---- what people see

    def _face(self, i: int) -> dict:
        return {"card": self.deck["cards"][i], "deck": 0, "i": i, "salt": self.deck["salts"][i]}

    def view(self, seat: int | None = None) -> dict:
        """The rows lie open, those from Fantasyland when all is over. What a seat has to set and what it threw away is for that seat alone, and
        for nobody once it is over. That somebody in Fantasyland is done shows only in who is waited for. Until they are, they see no row of anybody."""
        blind = self.blind(seat)
        over, stacks = self.done, self.stacks()
        won, missing = self.settled() if over else ({}, {})
        points, debts = (self.points(), self.debts()) if over else ({}, {})
        mine = self.boards.get(seat) if not over else None
        return {
            "hand": self.id, "game": "ofc", "name": "Open-face Chinese", "phase": "done" if over else "play", "round": self.round, "turn": self.turn,
            "to_act": self.to_act, "button": self.button, "point": self.point, "jokers": self.jokers,
            "players": [{"seat": s, "stack": stacks[s], "fantasy": b["fantasy"], "waits": 0 if over or b["fantasy"] else len(b["hand"]),
                         "rows": [[self._face(i) for i in r] for r in b["rows"]] if over or not b["fantasy"] and not blind else [[], [], []],
                         **({"result": {**self._result(s), "points": points[s], "net": won[s], "missing": missing.get(s, 0), "bankroll": debts.get(s, 0)}} if over else {})}
                        for s, b in self.boards.items()],
            "pairs": self.pairs() if over else None,
            "mine": mine and {"round": self.round_of(seat), "now": bool(mine["hand"]) and (bool(mine["fantasy"]) or seat == self.to_act),
                              "cards": [self._face(i) for i in mine["hand"]], "dead": [self._face(i) for i in mine["dead"]],
                              "rows": [[self._face(i) for i in r] for r in mine["rows"]] if mine["fantasy"] else None},
            "log": [{"seat": e["seat"], "round": e["round"], "rows": [[], [], []] if blind else [list(r) for r in e["rows"]]} for e in self.log],
            "seals": [seal(salt, i, card) for i, (salt, card) in enumerate(zip(self.deck["salts"], self.deck["cards"]))],
        }

    def _result(self, seat: int) -> dict:
        rows = self.rows(seat)
        x = score(rows)
        return {"foul": x.foul, "next": self.fantasy_next(seat),
                "rows": [{"name": name(r.value), "royalty": 0 if x.foul else royalty(i, r.value), "stands": list(r.stands)} for i, r in enumerate(x.rows)]}


TELL = {"open": .3, "hidden": .9, "why": 1.1, "foul": .4, "meet": .35, "meet3": .45, "row": .45, "tie": .2, "extra": .5, "scoop": .6, "land": .7, "worth": .7, "chips": .6, "most": 7}


def show_time(v: dict) -> float:
    """Seconds that the page takes to show the end of a hand, until the chips have moved. The same steps as story() in static/ofctell.js: only what happens takes time."""
    players, pairs = {p["seat"]: p["result"] for p in v["players"]}, v["pairs"]
    sure = sum(not r["foul"] for r in players.values())
    t = TELL["hidden" if any(p["fantasy"] for p in v["players"]) else "open"] + (TELL["why"] + TELL["foul"]) * (sure < len(players))
    for row in range(3) if sure else ():
        won = any(x["rows"][row] for x in pairs)  # if nobody wins it from anybody, it is a tie
        extra = len({r["rows"][row]["royalty"] for r in players.values()}) > 1
        t += (TELL["meet3" if len(players) > 2 else "meet"] if sure > 1 else 0) + TELL["row" if won else "tie"] + TELL["extra"] * extra
    t += TELL["scoop"] * any(x["scoop"] for x in pairs) + TELL["land"] * any(r["next"] for r in players.values()) + TELL["worth"] * any(r["points"] for r in players.values()) + TELL["chips"]
    return min(t, TELL["most"])


# ---- messages

class Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Where = Annotated[list[Annotated[int, Field(ge=0, le=16)]], Field(max_length=5)]


class OfcOpen(Msg):
    point: Annotated[int, Field(ge=1, le=MOST)]
    jokers: bool = False


class OfcSet(Msg):
    hand: Annotated[str, Field(min_length=1, max_length=32)]
    round: Annotated[int, Field(ge=0, le=ROUNDS)]  # 0 in Fantasyland
    front: Where
    middle: Where
    back: Where


OfcWhen = Literal["off", "on", "only"]  # "on": with dealer's choice, by whoever has the button. "only": every hand, as long as there are three at most


def _no(code: str) -> Exception:
    from poker.table import Refused  # which imports this module
    return Refused(code)


TOO_MANY = f"Open-face is for up to {MAX_PLAYERS} players, so another game is dealt"


class OfcTable:
    """The part of Table that runs a hand of open-face."""

    def _ofc_start(self) -> None:
        self.ofc = "off"
        self.ofc_point, self.ofc_jokers = 0, False  # what is offered. 0: half a big blind
        self.ofc_next: dict | None = None  # {"point", "jokers"}: chosen for the next deal
        self.ofc_last: dict | None = None  # the last hand as everybody saw it, until something else begins
        self.ofc_past: list[dict] = []
        self.ofc_full = False  # it has been said that there are too many players for it
        self.fantasy: dict[str, int] = {}  # person id -> cards in their next hand of open-face, whatever is played before it. Everybody sees it

    @property
    def deal_now(self) -> Deal | None:
        return self.hand if isinstance(self.hand, Deal) else None

    def _ofc_worth(self) -> int:
        return self.ofc_point or max(1, self.stakes["big_blind"] // 2)

    def _ofc_players(self, players: list) -> list | None:
        """Who is dealt in, or None when it cannot be played. A practice table has four, so there one bot sits it out: never the person, nor the button."""
        if len(players) <= MAX_PLAYERS:
            return players if len(players) > 1 else None
        if not self.practice:
            return None
        first = sorted(players, key=lambda p: (p.id in self.bots, p.seat != self.button, (p.seat - self.button) % 6))[:MAX_PLAYERS]
        return sorted(first, key=lambda p: p.seat)

    def _ofc_only(self, now: float, players: list) -> bool:
        """Is every hand open-face? With too many players for it that is said, once."""
        if self.ofc != "only" or len(players) < 2:
            return False
        fits = self._ofc_players(players) is not None
        if not fits and not self.ofc_full:
            self._say(now, TOO_MANY)
        self.ofc_full = not fits
        return fits

    def _ofc_offer(self) -> dict | None:
        """For whoever is choosing the game."""
        if self.ofc != "on":
            return None
        usual, big = self._ofc_worth(), self.stakes["big_blind"]
        sizes = sorted({max(1, big // 2), big, 2 * big, usual})
        return {"point": usual, "quick": sizes, "max": max(5 * big, usual), "jokers": self.ofc_jokers, "fits": self._ofc_players([*self._ready(), *self._broke()]) is not None}

    def _do_ofc_open(self, p, m, now: float) -> None:
        """In place of a poker game: one hand of open-face."""
        if not self.choosing:
            raise _no("stale")
        if p.id != self.choosing["person"]:
            raise _no("forbidden")
        offer = self._ofc_offer()
        if not offer or m.point > offer["max"]:
            raise _no("illegal")
        if not self._ofc_players(self._ready()):
            raise _no("too_many_players")
        self.ofc_next = {"point": m.point, "jokers": m.jokers}
        self.choosing, self.bombing, self.doubling, self.chooser = None, False, False, p.id
        self.orbit = None  # one hand, not a game for once around: the next one with the button is asked
        self._record(now, "ofc_choice", person=p.id, point=m.point, jokers=m.jokers)
        self._say(now, f"{p.name} chose Open-face Chinese{' with jokers' if m.jokers else ''}, ¤ a point", m.point)

    def _ofc_plan(self, now: float, players: list) -> dict | None:
        """At the deal: is it a hand of open-face? If there are too many for it by now, that is said and the poker game goes on."""
        plan, self.ofc_next = self.ofc_next, None
        if self._ofc_only(now, players):
            return {"point": self._ofc_worth(), "jokers": self.ofc_jokers}
        if plan and self.ofc == "on":
            if self._ofc_players(players):
                return plan
            self._say(now, TOO_MANY)
        return None

    def _ofc_begin(self, now: float, players: list, plan: dict) -> None:
        players = self._ofc_players(players)
        self.chooser = None
        self.own, self.own_until, self.hunt, self.house_last, self.ofc_last, self.quiet, self.sweats = {}, None, [], None, None, [], {}
        self.rolled = self.passing = self.peeling = self.see = self.owed_card = self.named = None
        self.hunt_dice = []
        self.dealt = {p.seat: p.id for p in players}
        self.names = {p.seat: p.name for p in players}
        self.hand_id = secrets.token_hex(8)
        self.hand = Deal.new(self.hand_id, [(p.seat, p.stack) for p in players], self.button, plan["point"], plan["jokers"],
                             {p.seat: self.fantasy[p.id] for p in players if p.id in self.fantasy})
        self.hand_number += 1
        self.logged = self.told = 0
        self._record(now, "ofc_deal", number=self.hand_number, hand=self.hand_id, point=plan["point"], jokers=plan["jokers"], button=self.button,
                     players=[{"seat": p.seat, "person": p.id, "name": p.name, "stack": p.stack, "fantasy": self.fantasy.get(p.id, 0)} for p in players])
        self._advance(now, moved=True)
        if self.deadline is not None:
            self.deadline += PAUSE

    def _do_ofc_set(self, p, m, now: float) -> None:
        d = self.deal_now
        if not d or m.hand != d.id:
            raise _no("stale")
        if self.dealt.get(p.seat) != p.id:
            raise _no("forbidden")
        if m.round != d.round_of(p.seat):
            raise _no("stale")
        if m.round and d.to_act != p.seat:
            raise _no("not_your_turn")
        until = self.passing.get(p.id) if self.passing else None
        self._ofc_put(now, p, [m.front, m.middle, m.back], "player")
        if m.round:
            self._use_bank(p, now)
        elif until:
            self._use_bank(p, now, until)
        self._present(p, now)
        self._advance(now, moved=bool(m.round))

    def _ofc_put(self, now: float, p, rows: list[list[int]], by: str) -> None:
        d = self.hand
        number = d.round_of(p.seat)
        try:
            d.set(p.seat, rows)
        except IllegalAction:
            raise _no("illegal") from None
        if self.passing:
            self.passing = {pid: t for pid, t in self.passing.items() if pid != p.id} or None
        if number:  # of Fantasyland only that it was dealt, or the time would say when it was set
            self._record(now, "ofc_set", number=self.hand_number, seat=p.seat, person=p.id, round=number, by=by)

    def _ofc_auto(self, now: float, p, by: str) -> None:
        """Out of time, or gone: as a bot would, and without a foul if there is a way."""
        from poker.ofcplay import choose
        d = self.hand
        self._ofc_put(now, p, choose(d.rows(p.seat), d.codes(d.boards[p.seat]["hand"]), d.seen_by(p.seat), d.jokers, tries=6), by)

    def _ofc_go_on(self, now: float, moved: bool) -> None:
        """As Table._go_on: the hand of people who have gone is set for them, and counts."""
        d = self.hand
        while not d.done:
            if d.to_act is not None:
                if self._actor().token:
                    break
                self._ofc_auto(now, self._actor(), "left")
                moved = True
                continue
            if self.passing is None:  # only Fantasyland is left, each with their own time. There is much to look at
                self.deadline = None
                self.passing = {self.dealt[s]: None if self.act_seconds is None else now + self._time_for(self.dealt[s]) + (0 if self.dealt[s] in self.quiet else self.clock.fantasy)
                                for s in d.to_pass}
                self.watch(now)
            gone = next((p for pid in self.passing if not (p := self.people[pid]).token), None)
            if not gone:
                return
            self._ofc_auto(now, gone, "left")
        if d.done:
            self._ofc_end(now)
        elif moved:
            self.deadline = None if self.act_seconds is None else now + self._time_for(self._actor().id)
            self.watch(now)

    def _ofc_end(self, now: float) -> None:
        d, self.hand, self.passing = self.hand, None, None
        d.back = {s: self._bankroll_left(self.people[self.dealt[s]]) for s in d.players}
        ends, points, (won, missing), debts = d.stacks(), d.points(), d.settled(), d.debts()
        for s, n in debts.items():
            self._from_bankroll(self.people[self.dealt[s]], n, now)
        self._record(now, "ofc_end", number=self.hand_number, hand=d.id, point=d.point,
                     players=[{"seat": s, "person": self.dealt[s], "start": start + debts.get(s, 0), "points": points[s], "missing": missing.get(s, 0), "end": ends[s]} for s, start in d.start])
        for seat, stack in ends.items():
            self.people[self.dealt[seat]].stack = stack
        after = {self.dealt[s]: n for s in d.players if (n := d.fantasy_next(s)) and self.people[self.dealt[s]].token}
        self.fantasy = {pid: n for pid, n in self.fantasy.items() if pid not in self.dealt.values()} | after
        v = self.ofc_last = self._ofc_names(d.view())
        cards = {f["i"]: f["card"] for p in v["players"] for r in p["rows"] for f in r}
        self.ofc_past = [*self.ofc_past, {
            "hand": d.id, "at": int(now * 1000), "point": d.point, "jokers": d.jokers, "button": d.button, "pairs": v["pairs"],
            "players": [{k: p[k] for k in ("seat", "person", "name", "fantasy", "result")} for p in v["players"]],
            "steps": [{"seat": e["seat"], "round": e["round"], "rows": [[cards[i] for i in r] for r in e["rows"]]} for e in v["log"]]}][-MAX_PAST:]
        text = ", ".join(f"{self.names[s]} {n:+d}".replace("-", "\u2212") for s, n in points.items())
        self._say(now, f"Open-face: {text}" + (", ¤ was missing" if missing else ""), *([sum(missing.values())] if missing else []))
        for s, n in debts.items():
            self._say(now, f"{self.names[s]} loses ¤, ¤ of it from the bankroll", -won[s], n)
        for pid, n in after.items():
            self._say(now, f"{self.people[pid].name} gets {n} cards in Fantasyland in the next open-face hand")
        self._count("ofc")
        self._round_check(now)
        self._between(now, dealt=True)
        self.spare = 0
        self.shown_at = now + self.clock.between_hands * show_time(v) / 6
        self.own_until = now + self.clock.between_hands * (show_time(v) + 4.5) / 6
        self._schedule(now)

    def _ofc_names(self, v: dict) -> dict:
        for p in v["players"]:
            p.update(person=self.dealt[p["seat"]], name=self.names[p["seat"]])
        return v

    def _ofc_view(self, me) -> dict | None:
        """The hand that runs, or the last one until something else begins."""
        d = self.deal_now
        if not d:
            return self.ofc_last
        return self._ofc_names(d.view(me.seat if me and self._in_hand(me) else None))
