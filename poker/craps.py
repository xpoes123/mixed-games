"""Crapless craps beside the poker game, with a player as the bank. The first half has the rules, `CrapsTable` is the table's side of it. The page is static/craps.html.

Crapless: on the come-out 7 wins for the pass line, and every other number becomes the point, 2, 3, 11 and 12 too. There is no don't pass.
The rules and payouts are those of American tables, as in Maryland's "Crapless Craps Standard Rules" 1.1, with 11 to 2 on 2 and 12, 11 to 4 on 3 and 11 and pay table A for the bonus bets where it
leaves a choice. What it does not say is from the rulebook of Crown Perth (2 Dec 2026, chapter 4). So on average the bank keeps `EDGE` percent of each bet: tests/test_craps.py works that out exactly.
A win is rounded down to a whole chip, or a hundredth at a table with cents. The rest stays with the bank, as in a casino.
On a come-out the numbers (place bets), the hardways and the odds behind come bets are off, unless their owner has switched them on: they neither win nor lose. All other bets always count.
A number and a hardway stay up when they win. Every other bet comes back with its win.

Money comes from the bankroll, see beside.py. What lies in bets is held.
The bank puts up FUND times the max bet when it opens, and that is held too. This sum, what is left of it, is open to all, and it alone says which bets can be covered
(`need`). So nobody can read the bank's own limit off a refusal: whoever sets the limit too low for a max bet is told so when they open, and nobody else hears of it.

The dice are drawn when they are thrown and not before: there is nothing to keep secret, to seal or to leak. The throw, the results and the next bets are one step, stored before anybody is told.
"""
import copy
import secrets
from collections.abc import Collection, Iterator
from fractions import Fraction
from functools import cache
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

NUMBERS = (2, 3, 4, 5, 6, 8, 9, 10, 11, 12)
WAYS = {n: 6 - abs(7 - n) for n in range(2, 13)}  # of 36
LINE = (1, 1)  # pass line and come
PLACE = {n: {1: (11, 2), 2: (11, 4), 3: (9, 5), 4: (7, 5), 5: (7, 6)}[WAYS[n]] for n in NUMBERS}
ODDS = {n: {1: (6, 1), 2: (3, 1), 3: (2, 1), 4: (3, 2), 5: (6, 5)}[WAYS[n]] for n in NUMBERS}  # what the number is worth against a 7
FIELD = {2: (2, 1), 3: (1, 1), 4: (1, 1), 9: (1, 1), 10: (1, 1), 11: (1, 1), 12: (2, 1)}
HARD = {4: (7, 1), 6: (9, 1), 8: (9, 1), 10: (7, 1)}
SEVEN = (4, 1)
BONUS = {"small": (34, 1), "tall": (34, 1), "all": (175, 1)}
MAKE = {"small": {2, 3, 4, 5, 6}, "tall": {8, 9, 10, 11, 12}, "all": set(NUMBERS)}  # all of them before a 7
MOST_ODDS = 3  # times the bet they are behind
BONUS_PART = 10  # a bonus bet may be this part of the max bet, as it pays so much
# Times the max bet: what the bank puts up. Two players with everything at its highest need up to 109 (pass line and full odds on a 2 or 12, all numbers, field, hardways, any seven, bonus bets, a come bet).
# The rest is for come bets that have moved to a number: with full odds one takes 4.6 to 19. With another point there is far more room, as its odds take 3.6 to 9 and not 18.
FUND = 120
MOST = 10_000_000  # table.MAX_CHIPS

SHOWN, TALK = 3.0, 4.5  # seconds from one throw to the next at least: what the page takes to show it, and time for the others to bet
AWAY = 8.0  # until the dice go by themselves when nobody is there to throw them
CALM = 5.0  # they never go by themselves so soon after somebody changed a bet
KEPT = 12  # rolls in `rolls`
RULES = 2  # said in the game log, which plays the rounds again: those from before, with numbers that count on the come-out and other payouts, it cannot

# {"pass": n, "odds": n, "come": n, "comes": {"6": {"bet": n, "odds": n}}, "place": {"6": n}, "field": n, "hard": {"4": n}, "seven": n, "small": n, "tall": n, "all": n}, with only what is there.
# The numbers are text because JSON has no others as keys
Bets = dict
THROWS = [(n // 2, n - n // 2) for n in range(2, 13)]  # one for each total, the hard way where there is one: no other throw of that total pays more


def pays(rate: tuple[int, int], amount: int) -> int:
    return amount * rate[0] // rate[1]


def edges() -> dict:
    """What the bank keeps of a bet on average until it is decided, in percent, without the rounding: by the name of the bet, a place bet by its number, a hardway as "hard4"."""
    beats = {n: Fraction(WAYS[n], WAYS[n] + 6) for n in NUMBERS}  # the number before a 7
    line = Fraction(6, 36) + sum(Fraction(WAYS[n], 36) * beats[n] for n in NUMBERS)
    worth = lambda win, rate: -100 * (win * Fraction(*rate) - (1 - win))  # noqa: E731

    @cache  # without it all 10! orders, 20 seconds at every start of the server
    def made(left: frozenset) -> Fraction:  # all of these before a 7. A total that is not among them changes nothing
        return Fraction(1) if not left else sum(WAYS[n] * made(left - {n}) for n in left) / (6 + sum(WAYS[n] for n in left))

    field = sum(Fraction(WAYS[n], 36) * (FIELD[n][0] if n in FIELD else -1) for n in WAYS)
    return {"pass": worth(line, LINE), "come": worth(line, LINE), "odds": max(worth(beats[n], ODDS[n]) for n in NUMBERS), **{n: worth(beats[n], PLACE[n]) for n in NUMBERS}, "field": -100 * field,
            **{f"hard{n}": worth(Fraction(1, WAYS[n] + 6), HARD[n]) for n in HARD}, "seven": worth(Fraction(6, 36), SEVEN), **{k: worth(made(frozenset(MAKE[k])), BONUS[k]) for k in BONUS}}


EDGE = {str(k): round(float(v), 2) for k, v in edges().items()}


def total(b: Bets) -> int:
    return sum(total(x) if isinstance(x, dict) else x for x in b.values())


def tidy(b: Bets) -> Bets:
    """Without what is empty."""
    return {k: y for k, x in b.items() if (y := tidy(x) if isinstance(x, dict) else x)}


def together(a: Bets, b: Bets) -> Bets:
    return {k: together(a.get(k, {}), b.get(k, {})) if isinstance(a.get(k, b.get(k)), dict) else a.get(k, 0) + b.get(k, 0) for k in {**a, **b}}


def amounts(b: Bets) -> Iterator[tuple[str, int | None, int]]:
    """Every bet as (name, number, amount). Odds with a number are behind the come bet there, and a come bet that has moved is "comes"."""
    for k, x in b.items():
        if k == "comes":
            for n, c in x.items():
                yield "comes", int(n), c["bet"]
                yield "odds", int(n), c.get("odds", 0)
        elif isinstance(x, dict):
            yield from ((k, int(n), amount) for n, amount in x.items())
        else:
            yield k, None, x


def _rate(bet: str, number: int | None, point: int | None, dice: tuple[int, int]) -> tuple[int, int] | None:
    """What the bank must have for this bet if these are the next dice: what it pays then, or can still have to pay later on a bet that it may not give back."""
    n = sum(dice)
    if bet == "come" or bet == "pass" and not point:
        return LINE  # wins with a 7, or moves on and can win later
    if bet == "place":
        return PLACE[n] if n == number else None
    if bet == "hard":
        return HARD[n] if n == number and dice[0] == dice[1] else None
    if bet == "field":
        return FIELD.get(n)
    if bet == "seven":
        return SEVEN if n == 7 else None
    if n == 7:
        return None  # it is lost
    return ODDS[number or point] if bet == "odds" else BONUS.get(bet, LINE)


def needs(bets: dict[str, Bets], point: int | None) -> list[int]:
    """For each of THROWS, what the bank must have. What it wins with the same dice is not counted, so that nobody has to leave a bet there for the sake of another.
    A bet that is off counts as if it were on: then no switch and no new point can leave it without cover."""
    lines = [x for b in bets.values() for x in amounts(b)]
    return [sum(pays(r, amount) for bet, n, amount in lines if (r := _rate(bet, n, point, dice))) for dice in THROWS]


def need(bets: dict[str, Bets], point: int | None) -> int:
    """The bank must have this: enough for the worst next throw, and after it for all bets that stay until they are decided."""
    return max(needs(bets, point))


def asleep(b: Bets, point: int | None, on: bool) -> bool:
    """The next throw cannot decide anything of this."""
    return point is None and not on and not total({k: x for k, x in b.items() if k not in ("place", "hard")})


def kept(b: Bets, point: int | None, made: Collection[int]) -> Bets:
    """What cannot be taken down any more. Leaving must not be cheaper than losing."""
    return tidy({"pass": b.get("pass", 0) if point else 0, "comes": {n: {"bet": c["bet"]} for n, c in b.get("comes", {}).items()}, **{k: b.get(k, 0) if made else 0 for k in BONUS}})


def given_back(bets: dict[str, Bets]) -> dict[str, Bets]:
    """The bank has paid so much that it could not pay all of this again. What stays until it is decided it always can, with the odds."""
    return {pid: rest for pid, b in bets.items() if (rest := {k: x for k, x in b.items() if k not in ("place", "hard")})}


def throw(bets: dict[str, Bets], point: int | None, dice: tuple[int, int], on: Collection[str] = (), made: Collection[int] = ()) -> tuple[dict[str, dict[str, Bets]], dict[str, Bets], int | None, bool, list[int]]:
    """(for each person what they "won", "lost" and got "back" undecided, what is still on the table, the point now, was it a seven-out, the numbers since the last 7)."""
    n, results, rest = sum(dice), {}, {}
    seven, out = n == 7, n == 7 and point is not None
    made = [] if seven else sorted({*made, n})
    for pid, b in bets.items():
        won, lost, back, stay, works = {}, {}, {}, copy.deepcopy(b), point is not None or pid in on
        for k in ("pass", "odds"):
            if k in b and (seven or n == point):
                (lost if out else won)[k] = b[k] if out else pays(ODDS[point] if k == "odds" else LINE, b[k])
                del stay[k]
        for k, c in b.get("comes", {}).items():
            if seven or n == int(k):
                (lost if seven else won).setdefault("comes", {})[k] = {"bet": c["bet"]}  # 1 to 1
                if odds := c.get("odds"):
                    (back if not works else lost if seven else won).setdefault("comes", {}).setdefault(k, {})["odds"] = odds if seven or not works else pays(ODDS[n], odds)
                del stay["comes"][k]
        if "come" in b:
            if seven:
                won["come"] = pays(LINE, b["come"])
            else:  # the one that was there has just been decided
                stay.setdefault("comes", {})[str(n)] = {"bet": b["come"]}
            del stay["come"]
        for k, amount in b.get("place", {}).items():
            if works and n == int(k):
                won.setdefault("place", {})[k] = pays(PLACE[n], amount)
            elif works and seven:
                lost.setdefault("place", {})[k] = amount
                del stay["place"][k]
        for k, amount in b.get("hard", {}).items():
            if not works:
                continue
            if n == int(k) and dice[0] == dice[1]:
                won.setdefault("hard", {})[k] = pays(HARD[n], amount)
            elif seven or n == int(k):
                lost.setdefault("hard", {})[k] = amount
                del stay["hard"][k]
        for k, rate in (("field", FIELD.get(n)), ("seven", SEVEN if seven else None)):
            if k in b:
                (won if rate else lost)[k] = pays(rate, b[k]) if rate else b[k]
                del stay[k]
        for k in BONUS:
            if k in b and (seven or MAKE[k] <= set(made)):
                (lost if seven else won)[k] = b[k] if seven else pays(BONUS[k], b[k])
                del stay[k]
        if won or lost or back:
            results[pid] = {"won": tidy(won), "lost": lost, "back": back}
        if stay := tidy(stay):
            rest[pid] = stay
    return results, rest, None if n in (7, point) else point or n, out, made


def net_of(result: dict[str, Bets]) -> int:
    return total(result["won"]) - total(result["lost"])


def cap(bet: str, number: int | None, mine: Bets, point: int | None, made: Collection[int], max_bet: int) -> int | None:
    """The most that may lie there, whoever could pay for it. None: there can be none now, or it can no longer be changed."""
    if bet == "pass":
        return None if point else max_bet
    if bet == "come":
        return max_bet if point else None
    if bet == "odds":
        behind = mine.get("comes", {}).get(str(number), {}).get("bet") if number else point and mine.get("pass")
        return MOST_ODDS * behind if behind else None
    if bet in BONUS:
        return None if made else max_bonus(max_bet)
    return max_bet


def max_bonus(max_bet: int) -> int:
    return max(1, max_bet // BONUS_PART)


def place_of(b: Bets, bet: str, number: int | None) -> tuple[Bets, str]:
    """(where in their bets it lies, under which key)."""
    if bet == "odds" and number:
        return b.setdefault("comes", {}).setdefault(str(number), {}), "odds"
    return (b.setdefault(bet, {}), str(number)) if number else (b, bet)


class CrapsOpen(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    max_bet: Annotated[int, Field(gt=0, le=MOST)]


class CrapsOne(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    bet: Literal["pass", "odds", "come", "place", "field", "hard", "seven", "small", "tall", "all"]
    number: Literal[NUMBERS] | None = None
    amount: Annotated[int, Field(ge=0, le=MOST)]  # all of this bet from now on. 0: take it down


class CrapsBets(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    game: Annotated[str, Field(max_length=40)]
    roll: Annotated[int, Field(ge=0)]  # the throw they are for: what comes too late counts for nothing
    bets: Annotated[list[CrapsOne], Field(min_length=1, max_length=40)]


class CrapsBet(CrapsOne):
    """One bet, from a page of before there was CrapsBets."""
    game: Annotated[str, Field(max_length=40)]
    roll: Annotated[int, Field(ge=0)]


class CrapsOn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class CrapsRoll(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    game: Annotated[str, Field(max_length=40)]
    roll: Annotated[int, Field(ge=0)]


class CrapsClose(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    game: Annotated[str, Field(max_length=40)]
    at_once: bool  # and give every open bet back. Else after the next seven-out, or at once when nobody has bet


def _ms(t: float) -> int:
    return int(t * 1000)


class CrapsTable:
    """The part of Table that runs it. Nothing here waits for a hand or lets one wait. `craps_game` is never changed in place: the old one may be on its way to the disk."""

    def _crapsing(self) -> None:
        self.craps = False  # the host's switch
        # {"id", "bank", "max_bet", "fund": what is left of what the bank put up, "put": what that was, "point", "made": the numbers since the last 7, "bets": {person: Bets}, "on": who has switched theirs on,
        #  "roll": which throw comes next, "holder": who has the dice until a seven-out, "shooter": the same, or None while there is nothing to throw for, "seat": where they were thrown last,
        #  "fresh": not thrown since they were passed on, "slow": who let the clock throw, "from": not thrown before, "deadline": thrown by itself, None while there is nothing to throw for,
        #  "closing": over after the next seven-out, "last": the last throw as everybody saw it, "rolls": the last ones in short, "over": None, or {"why", "net"}: closed, kept so that the page can show how it ended}
        self.craps_game: dict | None = None

    @property
    def craps_now(self) -> dict | None:
        g = self.craps_game
        return g if g and not g["over"] else None

    @property
    def craps_on(self) -> bool:
        return self.craps and not self.practice and not self.only

    # ---- money

    def _craps_held(self, p) -> int:
        g = self.craps_now
        return 0 if not g else g["fund"] if g["bank"] == p.id else total(g["bets"].get(p.id, {}))

    # ---- commands

    def _craps_game_of(self, m) -> dict:
        g = self.craps_now
        if not g or m.game != g["id"]:
            raise self.no("stale")
        return copy.deepcopy(g)

    def _craps_most(self, p) -> int:
        """The highest max bet they can stand behind."""
        return int(min(MOST // FUND, self._purse(p) // FUND))

    def _do_craps_open(self, p, m: CrapsOpen, now: float) -> None:
        if not self.craps_on or p.id in self.bots:
            raise self.no("illegal")
        if self.craps_now:
            raise self.no("craps_open")
        if m.max_bet > self._craps_most(p):
            raise self.no("own_limit" if m.max_bet <= MOST // FUND else "illegal")
        put = m.max_bet * FUND
        self.craps_game = {"id": secrets.token_hex(8), "bank": p.id, "max_bet": m.max_bet, "put": put, "fund": put, "point": None, "made": [], "bets": {}, "on": [], "roll": 0, "holder": None, "shooter": None, "seat": p.seat, "fresh": True,
                           "slow": [], "from": now, "deadline": None, "closing": False, "last": None, "rolls": [], "over": None}
        self._beside_purses()
        self._record(now, "craps_open", person=p.id, max_bet=m.max_bet, fund=put, rules=RULES)
        self._say(now, f"{p.name} opened a craps table. Max bet ¤", m.max_bet)

    def _do_craps_bet(self, p, m: CrapsBet, now: float) -> None:
        self._do_craps_bets(p, CrapsBets(game=m.game, roll=m.roll, bets=[CrapsOne(bet=m.bet, number=m.number, amount=m.amount)]), now)

    def _do_craps_bets(self, p, m: CrapsBets, now: float) -> None:
        """All of them or none."""
        g = self._craps_game_of(m)
        if m.roll != g["roll"]:
            raise self.no("stale")
        if p.id == g["bank"]:
            raise self.no("forbidden")
        if any(x.number not in HARD if x.bet == "hard" else (x.number is None) == (x.bet == "place") if x.bet != "odds" else False for x in m.bets) or len({(x.bet, x.number) for x in m.bets}) < len(m.bets):
            raise self.no("invalid")
        mine, changed, more = g["bets"].get(p.id, {}), [], False
        was = total(mine)
        for x in m.bets:
            most = cap(x.bet, x.number, mine, g["point"], g["made"], g["max_bet"])
            if most is None:
                raise self.no("illegal")
            where, key = place_of(mine, x.bet, x.number)
            had = where.get(key, 0)
            if x.amount > max(had, most):
                raise self.no("illegal")
            if x.amount != had:
                where[key] = x.amount
                changed.append(x)
                more = more or x.amount > had
        if not changed:
            return
        g["bets"][p.id] = mine = tidy(mine)
        if not mine:
            del g["bets"][p.id]
        if more:
            if total(mine) - was > self._purse(p):
                raise self.no("own_limit")
            if need(g["bets"], g["point"]) > g["fund"]:
                raise self.no("craps_full")
        self._craps_changed(g, p, now)
        for x in sorted(changed, key=lambda x: not x.amount):  # what goes last: in between there is never a moment without bets, which would end the round for who reads this
            self._record(now, "craps_bet", person=p.id, bet=x.bet, number=x.number, amount=x.amount)

    def _do_craps_on(self, p, m: CrapsOn, now: float) -> None:
        g = copy.deepcopy(self.craps_now)
        if not g:
            raise self.no("stale")
        if p.id == g["bank"]:
            raise self.no("forbidden")
        if m.on == (p.id in g["on"]):
            return
        g["on"] = [*g["on"], p.id] if m.on else [x for x in g["on"] if x != p.id]
        self._craps_changed(g, p, now)
        self._record(now, "craps_on", person=p.id, on=m.on)

    def _craps_changed(self, g: dict, p, now: float) -> None:
        """They changed something, so they are there, and the clock leaves everybody a moment to see it."""
        g["slow"] = [x for x in g["slow"] if x != p.id]
        self._craps_next(g, now)
        if g["deadline"]:
            g["deadline"] = max(g["deadline"], now + CALM)
        self.craps_game = g
        self._beside_purses()

    def _do_craps_roll(self, p, m: CrapsRoll, now: float) -> None:
        g = self._craps_game_of(m)
        if m.roll != g["roll"]:
            raise self.no("stale")
        if g["shooter"] != p.id:
            raise self.no("not_your_turn")
        if now < g["from"]:
            raise self.no("illegal")
        self._craps_throw(now, "player")

    def _do_craps_close(self, p, m: CrapsClose, now: float) -> None:
        g = self._craps_game_of(m)
        if p.id != g["bank"]:
            raise self.no("forbidden")
        if m.at_once or not g["bets"]:
            return self._craps_end(now, "bank")
        if not g["closing"]:
            self.craps_game = {**g, "closing": True}
            self._record(now, "craps_closing", person=p.id)

    # ---- the dice

    def _craps_next(self, g: dict, now: float) -> None:
        """Whose dice they are, and when they are thrown if nobody does it. Who has them keeps them until a seven-out, also without a bet for a moment. Then they go round to the left, to who has a bet.
        They go on too when somebody is not there or let the clock do it."""
        if not g["bets"]:
            g.update(point=None, made=[])  # nobody waits for anything: the next bet begins with a come-out
        if all(asleep(b, g["point"], pid in g["on"]) for pid, b in g["bets"].items()):
            g.update(shooter=None, deadline=None)
            return
        was, held = g["shooter"], None if g["fresh"] else g["holder"]
        ring = sorted((p for p in self.people.values() if p.token and p.id != g["bank"] and (p.id in g["bets"] or p.id == held)), key=lambda p: (p.seat - g["seat"] - 1) % 16)
        here = [p.id for p in ring if p.id in self.online and p.id not in g["slow"]]
        if g["holder"] not in here:
            g["holder"], g["fresh"] = next(iter(here or [p.id for p in ring]), None), True
        g["shooter"] = g["holder"]
        if g["deadline"] is None or was != g["shooter"]:
            g["deadline"] = max(now, g["from"]) + (self.clock.craps if here else AWAY)

    def _craps_throw(self, now: float, by: str) -> None:
        """No more bets, and only now are there dice."""
        g = copy.deepcopy(self.craps_now)
        dice = (secrets.randbelow(6) + 1, secrets.randbelow(6) + 1)
        point, shooter = g["point"], g["shooter"]
        results, g["bets"], g["point"], out, g["made"] = throw(g["bets"], point, dice, g["on"], g["made"])
        nets = {pid: net_of(x) for pid, x in results.items()}
        bank = -sum(nets.values())
        g["fund"] += bank
        back = need(g["bets"], g["point"]) > g["fund"]
        if back:
            g["bets"] = given_back(g["bets"])
        self._beside_pay("craps", {**nets, g["bank"]: nets.get(g["bank"], 0) + bank})
        names = {pid: self._beside_name(pid) for pid in results}
        g["last"] = {"roll": g["roll"], "dice": list(dice), "was": point, "point": g["point"], "out": out, "shooter": shooter and self._beside_name(shooter), "bank": bank, "back": back,
                     "people": [{"person": pid, "name": names[pid], "net": nets[pid], **x} for pid, x in results.items()]}
        g["rolls"] = [*g["rolls"], {k: g["last"][k] for k in ("roll", "dice", "was", "point", "out")}][-KEPT:]
        g["roll"] += 1
        g["from"] = now + (TALK if len(g["bets"]) > 1 or len(results) > 1 else SHOWN)
        if by == "clock" and shooter and shooter not in g["slow"]:
            g["slow"] = [*g["slow"], shooter]
        elif by == "player":
            g["slow"] = [x for x in g["slow"] if x != shooter]
        g["deadline"], g["fresh"], g["holder"] = None, out, None if out else shooter
        if shooter in self.people:
            g["seat"] = self.people[shooter].seat
        self._craps_next(g, now)
        self.craps_game = g
        self._beside_purses()
        self._record(now, "craps_roll", dice=list(dice), was=point, point=g["point"], shooter=shooter, by=by, bank=g["bank"], bank_net=bank, back=back,
                     players=[{"person": pid, "net": n} for pid, n in nets.items()])
        if g["closing"] and (out or not g["bets"]):
            self._craps_end(now, "bank")
        elif not g["bets"] and g["fund"] < g["max_bet"]:
            self._craps_end(now, "broke")

    def _craps_due(self) -> float | None:
        g = self.craps_now
        return g and g["deadline"]

    def _craps_step(self, now: float) -> None:
        self._craps_throw(now, "clock")

    def _craps_wake(self, until: float) -> None:
        g = self.craps_game
        if not g:
            return
        if "made" not in g:  # opened under the rules of before Dec 30 2026. It goes on under these, with what the bank put up then
            last = g["last"] and {**g["last"], "people": [{**{k: x[k] for k in ("person", "name", "net")}, "won": {}, "lost": {}, "back": {}} for x in g["last"]["people"]]}
            g = {**g, "made": [g["point"]] if g["point"] else [], "on": [], "holder": g["shooter"], "last": last, "rolls": [{k: last[k] for k in ("roll", "dice", "was", "point", "out")}] if last else []}
            if not g["over"]:
                self._craps_next(g, until)
        self.craps_game = {**g, "deadline": g["deadline"] and max(g["deadline"], until)}

    # ---- people who go, and the end

    def _craps_leaves(self, p, now: float) -> None:
        """They gave up the seat, or were removed. What anybody may take down goes back to them. The rest stays until it is decided, on their line in the ledger, see `kept`.
        Without its bank the table closes."""
        g = self.craps_now
        if not g:
            return
        if g["bank"] == p.id:
            return self._craps_end(now, "left")
        if p.id not in g["bets"] and p.id not in g["on"]:
            return
        g = copy.deepcopy(g)
        g["on"] = [x for x in g["on"] if x != p.id]
        if stays := kept(g["bets"].pop(p.id, {}), g["point"], g["made"]):
            g["bets"][p.id] = stays
        self._craps_next(g, now)
        self.craps_game = g
        self._record(now, "craps_left", person=p.id, stays=total(g["bets"].get(p.id, {})))

    def _craps_follow(self, old: str, new: str) -> None:
        g = self.craps_now
        if g and old in g["bets"]:
            g = copy.deepcopy(g)
            g["bets"][new] = together(g["bets"].pop(old), g["bets"].get(new, {}))
            self.craps_game = g

    def _craps_end(self, now: float, why: str) -> None:
        """Every open bet goes back by being forgotten: it never left the bankroll."""
        g = self.craps_now
        if not g:
            return
        net, back = g["fund"] - g["put"], {pid: total(b) for pid, b in g["bets"].items()}
        self.craps_game = {**g, "bets": {}, "holder": None, "shooter": None, "deadline": None, "point": None, "made": [], "over": {"why": why, "net": net, "back": sum(back.values())}}
        self._beside_purses()
        self._record(now, "craps_end", bank=g["bank"], why=why, net=net, back=[{"person": pid, "amount": n} for pid, n in back.items()])
        self._say(now, f"The craps table is closed. The bank, {self._beside_name(g['bank'])}, " + ("wins ¤" if net > 0 else "loses ¤" if net else "breaks even"), *([abs(net)] if net else []))

    # ---- what people see

    def _craps_view(self) -> dict | None:
        """The same for everybody. Every field is named here."""
        g = self.craps_game
        if not g or not self.craps_on:
            return None
        b = g["bets"]
        return {
            "game": g["id"], "bank": g["bank"], "bank_name": self._beside_name(g["bank"]), "max_bet": g["max_bet"], "max_bonus": max_bonus(g["max_bet"]), "fund": g["fund"], "put": g["put"], "point": g["point"], "made": g["made"], "roll": g["roll"],
            "shooter": g["shooter"], "from": _ms(g["from"]), "deadline": g["deadline"] and _ms(g["deadline"]), "closing": g["closing"], "last": g["last"], "rolls": g["rolls"], "over": g["over"],
            "people": [{"person": pid, "name": self._beside_name(pid), "bets": {**x, "on": pid in g["on"]},
                        "pass": x.get("pass", 0), "odds": x.get("odds", 0), "place": [{"number": int(k), "amount": n} for k, n in sorted(x.get("place", {}).items(), key=lambda i: int(i[0]))]}  # these three for pages of before
                       for pid, x in b.items()],
        }

    def _craps_own(self, p) -> dict | None:
        """For them alone, because it goes by their own limit. `left`: how much more their limit lets them bet, None without one. `most`: how high each bet of theirs may be now. `offer`: what they could open with. `on`: their switch."""
        if not self.craps_on:
            return None
        g, purse = self.craps_now, self._purse(p)
        left = purse if p.limit else None
        if not g:
            big, top = self.stakes["big_blind"], self._craps_most(p)
            quick = [n for n in (big, 2 * big, 5 * big, 10 * big) if n <= top]
            return {"left": left, "most": None, "offer": top and {"most": top, "quick": quick or [top], "usual": quick[min(1, len(quick) - 1)] if quick else top, "times": FUND} or None, "on": False}
        if g["bank"] == p.id:
            return {"left": left, "most": None, "offer": None, "on": False}
        mine, point, now_needs = g["bets"].get(p.id, {}), g["point"], needs(g["bets"], g["point"])

        def most(bet: str, number: int | None = None) -> int | None:
            top = cap(bet, number, mine, point, g["made"], g["max_bet"])
            if top is None:
                return None
            had = mine.get("comes", {}).get(str(number), {}).get("odds", 0) if bet == "odds" and number else mine.get(bet, {}).get(str(number), 0) if number else mine.get(bet, 0)
            top = min(top, had + purse)
            for dice, all_of_it in zip(THROWS, now_needs):
                if rate := _rate(bet, number, point, dice):
                    room = g["fund"] - all_of_it + pays(rate, had)  # for this bet of theirs, with all others as they are
                    top = min(top, ((room + 1) * rate[1] - 1) // rate[0])
            return max(had, int(top))

        return {"left": left, "offer": None, "on": p.id in g["on"], "most": {
            **{k: most(k) for k in ("pass", "odds", "come", "field", "seven", *BONUS)}, "comes": {n: most("odds", int(n)) for n in mine.get("comes", {})},
            "place": {str(n): most("place", n) for n in NUMBERS}, "hard": {str(n): most("hard", n) for n in HARD}}}
