"""Crapless craps beside the poker game, with a player as the bank. The first half has the rules, `CrapsTable` is the table's side of it. The page is static/craps.html.

Crapless: on the come-out 7 wins for the pass line, and every other number becomes the point, 2, 3, 11 and 12 too. There is no don't pass.
It pays what a casino pays (`LINE`, `PLACE`, `ODDS`), so on average the bank keeps `EDGE` percent of each bet: tests/test_craps_rules.py works that out exactly.
A win is rounded down to a whole chip, or a hundredth at a table with cents. The rest stays with the bank, as in a casino.
Every bet on the table counts on every roll, the come-out too. A line bet that is decided comes back; a number stays up when it wins, until a 7 or until it is taken down.

Money. No stack is ever touched: a result changes `Person.bought_in`, so it is on the same ledger line, and `craps_net` remembers how much of the line that is.
What lies in bets is held (`_craps_held`): it counts as brought in wherever somebody's own limit is asked. It has not moved, so a version of the server that knows nothing of
craps gives every open bet back by not mentioning it.
The bank puts up FUND times the max bet when it opens, and that is held too. This sum, what is left of it, is open to all, and it alone says which bets can be covered
(`need`). So nobody can read the bank's own limit off a refusal: whoever sets the limit too low for a max bet is told so when they open, and nobody else hears of it.

The dice are drawn when they are thrown and not before: there is nothing to keep secret, to seal or to leak. The throw, the results and the next bets are one step, stored before anybody is told.
"""
import copy
import logging
import secrets
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

NUMBERS = (2, 3, 4, 5, 6, 8, 9, 10, 11, 12)
WAYS = {n: 6 - abs(7 - n) for n in range(2, 13)}  # of 36
LINE = (1, 1)
PLACE = {n: {1: (11, 2), 2: (11, 4), 3: (9, 5), 4: (7, 5), 5: (7, 6)}[WAYS[n]] for n in NUMBERS}
ODDS = {n: {1: (6, 1), 2: (3, 1), 3: (2, 1), 4: (3, 2), 5: (6, 5)}[WAYS[n]] for n in NUMBERS}  # what the number is worth against a 7
MOST_ODDS = 3  # times the line bet
FUND = 50  # times the max bet: what the bank puts up. Two players with everything at its highest, or a table of friends with ordinary bets
MOST = 10_000_000  # table.MAX_CHIPS

SHOWN, TALK = 3.0, 7.0  # seconds from one throw to the next at least: what the page takes to show it, and time for the others to bet
AWAY = 8.0  # until the dice go by themselves when nobody is there to throw them

Bets = dict  # {"pass": n, "odds": n, "place": {"6": n}}, with only what is there. The numbers are text because JSON has no others as keys


def pays(rate: tuple[int, int], amount: int) -> int:
    return amount * rate[0] // rate[1]


def edges() -> dict:
    """What the bank keeps of a bet on average, in percent, without the rounding: "pass", "odds" and each number."""
    beats = {n: Fraction(WAYS[n], WAYS[n] + 6) for n in NUMBERS}  # the number before a 7
    line = Fraction(6, 36) + sum(Fraction(WAYS[n], 36) * beats[n] for n in NUMBERS)
    worth = lambda win, rate: -100 * (win * Fraction(*rate) - (1 - win))  # noqa: E731
    return {"pass": worth(line, LINE), "odds": max(worth(beats[n], ODDS[n]) for n in NUMBERS), **{n: worth(beats[n], PLACE[n]) for n in NUMBERS}}


EDGE = {str(k): round(float(v), 2) for k, v in edges().items()}


def total(b: Bets) -> int:
    return b.get("pass", 0) + b.get("odds", 0) + sum(b.get("place", {}).values())


def on_line(bets: dict[str, Bets], point: int | None) -> int:
    """What the bank pays if every line bet wins. Those cannot be taken back once there is a point, so this must always be there."""
    return sum(b.get("pass", 0) + (pays(ODDS[point], b.get("odds", 0)) if point else 0) for b in bets.values())


def on_number(bets: dict[str, Bets], n: int) -> int:
    return sum(pays(PLACE[n], b.get("place", {}).get(str(n), 0)) for b in bets.values())


def need(bets: dict[str, Bets], point: int | None) -> int:
    """The bank must have this: enough for the worst next throw, and after it still for all line bets."""
    return on_line(bets, point) + max(on_number(bets, n) for n in NUMBERS)


def throw(bets: dict[str, Bets], point: int | None, dice: tuple[int, int]) -> tuple[dict[str, dict[str, int]], dict[str, Bets], int | None, bool]:
    """(what each person won or lost by bet, what is still on the table, the point now, was it a seven-out)."""
    n, results, rest = sum(dice), {}, {}
    out = n == 7 and point is not None
    for pid, b in bets.items():
        won, stay = {}, copy.deepcopy(b)
        if b.get("pass") and (n == 7 or n == point):
            won["pass"] = pays(LINE, b["pass"]) if not out else -b["pass"]
            if b.get("odds"):
                won["odds"] = -b["odds"] if out else pays(ODDS[point], b["odds"])
            stay.pop("pass")
            stay.pop("odds", None)
        for k, amount in b.get("place", {}).items():
            if n == 7:
                won[k] = -amount
            elif n == int(k):
                won[k] = pays(PLACE[n], amount)
        if n == 7:
            stay.pop("place", None)
        if won:
            results[pid] = won
        if total(stay):
            rest[pid] = stay
    return results, rest, None if n in (7, point) else point or n, out


class CrapsOpen(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    max_bet: Annotated[int, Field(gt=0, le=MOST)]


class CrapsBet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    game: Annotated[str, Field(max_length=40)]
    roll: Annotated[int, Field(ge=0)]  # the throw it is for: one that comes too late counts for nothing
    bet: Literal["pass", "odds", "place"]
    number: Literal[NUMBERS] | None = None
    amount: Annotated[int, Field(ge=0, le=MOST)]  # all of this bet from now on. 0: take it down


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
        self.craps = True  # the host's switch
        # {"id", "bank", "max_bet", "fund": what is left of what the bank put up, "put": what that was, "point", "bets": {person: Bets}, "roll": which throw comes next,
        #  "shooter", "seat": where they were thrown last, "fresh": not thrown since they were passed on, "slow": who let the clock throw, "from": not thrown before, "deadline": thrown by itself, None while there is no bet,
        #  "closing": over after the next seven-out, "last": the last throw as everybody saw it, "over": None, or {"why", "net"}: closed, kept so that the page can show how it ended}
        self.craps_game: dict | None = None
        self.craps_net: dict[str, int] = {}  # person or ledger line -> what craps has done to it so far. Sums to zero

    @property
    def craps_now(self) -> dict | None:
        g = self.craps_game
        return g if g and not g["over"] else None

    @property
    def craps_on(self) -> bool:
        return self.craps and not self.practice

    # ---- money

    def _craps_held(self, p) -> int:
        g = self.craps_now
        return 0 if not g else g["fund"] if g["bank"] == p.id else total(g["bets"].get(p.id, {}))

    def _craps_purse(self, p) -> float:
        """How much more they can put on the table, or up as the bank. SECRET, as it tells their limit. What they asked to buy is not here either."""
        return max(0, self._bankroll_left(p) - self._promised(p) - (p.rebuy["amount"] if p.rebuy else 0))

    def _craps_line(self, pid: str) -> str:
        return pid if pid in self.people or any(g["person"] == pid for g in self.gone) else "earlier"

    def _craps_pay(self, pid: str, net: int) -> None:
        if net:
            line = self._craps_line(pid)
            self._change_line(line, -net, 0)
            self.craps_net = {**self.craps_net, line: self.craps_net.get(line, 0) + net}

    def _craps_purses(self) -> None:
        """A round of blackjack or baccarat keeps how much each can lose, and that has just changed."""
        r = self.round_now
        if r and r.purses:
            for p in self.people.values():
                if p.limit and self._in_hand(p):
                    r.purses[p.seat] = self._can_pay(p)

    # ---- commands

    def _craps_game_of(self, m) -> dict:
        g = self.craps_now
        if not g or m.game != g["id"]:
            raise self.no("stale")
        return copy.deepcopy(g)

    def _craps_most(self, p) -> int:
        """The highest max bet they can stand behind."""
        return int(min(MOST // FUND, self._craps_purse(p) // FUND))

    def _do_craps_open(self, p, m: CrapsOpen, now: float) -> None:
        if not self.craps_on or p.id in self.bots:
            raise self.no("illegal")
        if self.craps_now:
            raise self.no("craps_open")
        if m.max_bet > self._craps_most(p):
            raise self.no("own_limit" if m.max_bet <= MOST // FUND else "illegal")
        put = m.max_bet * FUND
        self.craps_game = {"id": secrets.token_hex(8), "bank": p.id, "max_bet": m.max_bet, "put": put, "fund": put, "point": None, "bets": {}, "roll": 0, "shooter": None, "seat": p.seat, "fresh": True,
                           "slow": [], "from": now, "deadline": None, "closing": False, "last": None, "over": None}
        self._craps_purses()
        self._record(now, "craps_open", person=p.id, max_bet=m.max_bet, fund=put)
        self._say(now, f"{p.name} opened a craps table. Max bet ¤", m.max_bet)

    def _do_craps_bet(self, p, m: CrapsBet, now: float) -> None:
        g = self._craps_game_of(m)
        if m.roll != g["roll"]:
            raise self.no("stale")
        if p.id == g["bank"]:
            raise self.no("forbidden")
        if (m.number is None) == (m.bet == "place"):
            raise self.no("invalid")
        mine = g["bets"].setdefault(p.id, {})
        was = total(mine)
        if m.bet == "place":
            where, key = mine.setdefault("place", {}), str(m.number)
        else:
            where, key = mine, m.bet
        had = where.get(key, 0)
        if m.bet == "pass" and g["point"] or m.bet == "odds" and not (g["point"] and mine.get("pass")):
            raise self.no("illegal")
        if m.amount > max(had, g["max_bet"] if m.bet != "odds" else MOST_ODDS * mine.get("pass", 0)):
            raise self.no("illegal")
        if m.amount:
            where[key] = m.amount
        else:
            where.pop(key, None)
        if m.amount > had:
            if m.amount - had > self._craps_purse(p):
                raise self.no("own_limit")
            if need(g["bets"], g["point"]) > g["fund"]:
                raise self.no("craps_full")
        if not mine.get("place"):
            mine.pop("place", None)
        if not total(mine):
            del g["bets"][p.id]
        if total(mine) == was:
            return
        g["slow"] = [x for x in g["slow"] if x != p.id]
        self._craps_next(g, now)
        self.craps_game = g
        self._craps_purses()
        self._record(now, "craps_bet", person=p.id, bet=m.bet, number=m.number, amount=m.amount)

    def _do_craps_roll(self, p, m: CrapsRoll, now: float) -> None:
        g = self._craps_game_of(m)
        if m.roll != g["roll"]:
            raise self.no("stale")
        if g["shooter"] != p.id:
            raise self.no("not_your_turn")
        if now < g["from"] or not g["bets"]:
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
        """Whose dice they are, and when they are thrown if nobody does it. They go round to the left, to who has a bet: on after a seven-out, or when somebody is not there or let the clock do it."""
        if not g["bets"]:  # nobody waits for anything: the next bet begins with a come-out
            g.update(shooter=None, point=None, deadline=None, fresh=True)
            return
        ring = sorted((p for p in self.people.values() if p.token and p.id in g["bets"]), key=lambda p: (p.seat - g["seat"] - 1) % 16)
        here = [p.id for p in ring if p.id in self.online and p.id not in g["slow"]]
        was = g["shooter"]
        if g["fresh"] or was not in here:
            g["shooter"] = next(iter(here or [p.id for p in ring]), None)
        if g["deadline"] is None or was not in here:
            g["deadline"] = max(now, g["from"]) + (self.clock.craps if here else AWAY)

    def _craps_throw(self, now: float, by: str) -> None:
        """No more bets, and only now are there dice."""
        g = copy.deepcopy(self.craps_now)
        dice = (secrets.randbelow(6) + 1, secrets.randbelow(6) + 1)
        point, shooter = g["point"], g["shooter"]
        results, g["bets"], g["point"], out = throw(g["bets"], point, dice)
        nets = {pid: sum(won.values()) for pid, won in results.items()}
        bank = -sum(nets.values())
        g["fund"] += bank
        back = need(g["bets"], g["point"]) > g["fund"]
        if back:  # the bank has paid so much that it could not pay all numbers again. The line bets it always can
            g["bets"] = {pid: rest for pid, b in g["bets"].items() if (rest := {k: v for k, v in b.items() if k != "place"})}
        for pid, net in nets.items():
            self._craps_pay(pid, net)
        self._craps_pay(g["bank"], bank)
        names = {pid: self._craps_name(pid) for pid in results}
        g["last"] = {"roll": g["roll"], "dice": list(dice), "was": point, "point": g["point"], "out": out, "shooter": shooter and self._craps_name(shooter), "bank": bank, "back": back,
                     "people": [{"person": pid, "name": names[pid], "net": nets[pid], "won": [{"bet": k, "net": n} for k, n in won.items()]} for pid, won in results.items()]}
        g["roll"] += 1
        g["from"] = now + (TALK if len(g["bets"]) > 1 or len(results) > 1 else SHOWN)
        if by == "clock" and shooter and shooter not in g["slow"]:
            g["slow"] = [*g["slow"], shooter]
        elif by == "player":
            g["slow"] = [x for x in g["slow"] if x != shooter]
        g["deadline"], g["fresh"] = None, out
        if shooter in self.people:
            g["seat"] = self.people[shooter].seat
        self._craps_next(g, now)
        self.craps_game = g
        self._craps_purses()
        self._record(now, "craps_roll", dice=list(dice), was=point, point=g["point"], shooter=shooter, by=by, bank=g["bank"], bank_net=bank, back=back,
                     players=[{"person": pid, "net": n} for pid, n in nets.items()])
        if g["closing"] and (out or not g["bets"]):
            self._craps_end(now, "bank")
        elif not g["bets"] and g["fund"] < g["max_bet"]:
            self._craps_end(now, "broke")

    def _craps_name(self, pid: str) -> str:
        line = self._craps_line(pid)
        return self.people[line].name if line in self.people else next((x["name"] for x in self.gone if x["person"] == line), "Earlier players")

    def _craps_due(self) -> float | None:
        g = self.craps_now
        return g and g["deadline"]

    def _craps_step(self, now: float) -> None:
        """From `tick`. A fault in here must not reach the poker hand, which would be called off for it: then this table is closed instead, and open bets go back."""
        if (due := self._craps_due()) is None or now < due:
            return
        before = self.craps_game, self.craps_net, self.gone, {p.id: p.bought_in for p in self.people.values()}
        try:
            self._craps_throw(now, "clock")
        except Exception as e:
            logging.getLogger("poker").error("craps failed: %s", type(e).__name__)
            self.craps_game, self.craps_net, self.gone, had = before
            for p in self.people.values():
                p.bought_in = had[p.id]
            self._craps_end(now, "fault")

    # ---- people who go, and the end

    def _craps_leaves(self, p, now: float) -> None:
        """They gave up the seat, or were removed. What anybody may take down goes back to them. A line bet with a point stays until it is decided, on their line in the ledger:
        leaving must not be cheaper than losing. Without its bank the table closes."""
        g = self.craps_now
        if not g:
            return
        if g["bank"] == p.id:
            return self._craps_end(now, "left")
        if p.id not in g["bets"]:
            return
        g = copy.deepcopy(g)
        mine = g["bets"].pop(p.id)
        if g["point"] and mine.get("pass"):
            g["bets"][p.id] = {"pass": mine["pass"]}
        self._craps_next(g, now)
        self.craps_game = g
        self._record(now, "craps_left", person=p.id, stays=total(g["bets"].get(p.id, {})))

    def _craps_follow(self, old: str, new: str) -> None:
        """A line of the ledger goes on as another."""
        if old == new:
            return
        if net := self.craps_net.get(old):
            self.craps_net = {**{k: n for k, n in self.craps_net.items() if k != old}, new: self.craps_net.get(new, 0) + net}
        g = self.craps_now
        if g and old in g["bets"]:
            g = copy.deepcopy(g)
            mine, theirs = g["bets"].pop(old), g["bets"].get(new, {})
            place = {k: mine.get("place", {}).get(k, 0) + theirs.get("place", {}).get(k, 0) for k in {**mine.get("place", {}), **theirs.get("place", {})}}
            g["bets"][new] = {**{k: n for k in ("pass", "odds") if (n := mine.get(k, 0) + theirs.get(k, 0))}, **({"place": place} if place else {})}
            self.craps_game = g

    def _craps_end(self, now: float, why: str) -> None:
        """Every open bet goes back by being forgotten: it never left the bankroll."""
        g = self.craps_now
        if not g:
            return
        net, back = g["fund"] - g["put"], {pid: total(b) for pid, b in g["bets"].items()}
        self.craps_game = {**g, "bets": {}, "shooter": None, "deadline": None, "point": None, "over": {"why": why, "net": net, "back": sum(back.values())}}
        self._craps_purses()
        self._record(now, "craps_end", bank=g["bank"], why=why, net=net, back=[{"person": pid, "amount": n} for pid, n in back.items()])
        self._say(now, f"The craps table is closed. The bank, {self._craps_name(g['bank'])}, " + ("wins ¤" if net > 0 else "loses ¤" if net else "breaks even"), *([abs(net)] if net else []))

    # ---- what people see

    def _craps_view(self) -> dict | None:
        """The same for everybody. Every field is named here."""
        g = self.craps_game
        if not g or not self.craps_on:
            return None
        b = g["bets"]
        return {
            "game": g["id"], "bank": g["bank"], "bank_name": self._craps_name(g["bank"]), "max_bet": g["max_bet"], "fund": g["fund"], "put": g["put"], "point": g["point"], "roll": g["roll"],
            "shooter": g["shooter"], "from": _ms(g["from"]), "deadline": g["deadline"] and _ms(g["deadline"]), "closing": g["closing"], "last": g["last"], "over": g["over"],
            "people": [{"person": pid, "name": self._craps_name(pid), "pass": x.get("pass", 0), "odds": x.get("odds", 0), "place": [{"number": int(k), "amount": n} for k, n in sorted(x.get("place", {}).items(), key=lambda i: int(i[0]))]}
                       for pid, x in b.items()],
        }

    def _craps_own(self, p) -> dict | None:
        """For them alone, because it goes by their own limit. `held`: what lies in bets or stands behind the bank. `left`: how much more their limit lets them bet, None without one. `most`: how high each bet of theirs may be now. `offer`: what they could open with."""
        if not self.craps_on:
            return None
        g, purse, held = self.craps_now, self._craps_purse(p), self._craps_held(p)
        left = purse if p.limit else None
        if not g:
            big, top = self.stakes["big_blind"], self._craps_most(p)
            quick = [n for n in (big, 2 * big, 5 * big, 10 * big) if n <= top]
            return {"held": 0, "left": left, "most": None, "offer": top and {"most": top, "quick": quick or [top], "usual": quick[min(1, len(quick) - 1)] if quick else top, "times": FUND} or None}
        if g["bank"] == p.id:
            return {"held": held, "left": left, "most": None, "offer": None}
        mine, point = g["bets"].get(p.id, {}), g["point"]
        free = g["fund"] - need(g["bets"], point)
        line, spare = on_line(g["bets"], point), purse
        up = lambda had, cap, more: max(had, int(min(cap, had + spare, more)))  # noqa: E731
        place = {}
        for n in NUMBERS:
            had, (a, d) = mine.get("place", {}).get(str(n), 0), PLACE[n]
            room = g["fund"] - line - on_number(g["bets"], n) + pays(PLACE[n], had)  # for this bet of theirs, with all others as they are
            place[str(n)] = up(had, g["max_bet"], ((room + 1) * d - 1) // a)
        odds = None
        if point and mine.get("pass"):
            had, (a, d) = mine.get("odds", 0), ODDS[point]
            odds = up(had, MOST_ODDS * mine["pass"], ((free + pays(ODDS[point], had) + 1) * d - 1) // a)
        return {"held": held, "left": left, "offer": None, "most": {"pass": None if point else up(mine.get("pass", 0), g["max_bet"], mine.get("pass", 0) + free), "odds": odds, "place": place}}
