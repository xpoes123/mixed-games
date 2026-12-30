"""Red or black: before the flop whoever is in the hand may say, once, which colour most of its three cards will have. Who is right shares what the others pay.
Like the side games it goes from stack or bankroll to stack when the hand is over, and never through the pot. It asks for no yes beforehand: a pick is one."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .games import game as game_of

Colour = Literal["red", "black"]


class RedBlack(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    hand: Annotated[str, Field(max_length=32)]
    colour: Colour


class RedBlackKeep(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    colour: Colour | None  # None: no more from the next hand on


def one_flop(game: str) -> bool:
    """Does the first of the board come as three cards? Not on the squares, and not in Crayfish."""
    return next((street[2] for street in game_of(game).rules["streets"] if street[2]), 0) == 3


def flop_colour(view: dict) -> str | None:
    """Of the first three cards, with two boards or run twice those of the first. None: they do not lie yet."""
    flop = (view.get("boards") or [view["board"]])[0][:3]
    return None if len(flop) < 3 else "red" if sum(c["card"][1] in "hd" for c in flop) > 1 else "black"


class RedBlackTable:
    def _red_black(self) -> None:
        self.red_black, self.red_black_amount = False, 0
        # Person id -> colour, for the hand that is played. Everybody is told at once.
        self.colours: dict[str, str] = {}
        # SECRET: person id -> [colour, what a pick cost when they said it]. It is their pick in every hand they are dealt into, until they stop it or the price is another.
        self.colours_kept: dict[str, list] = {}

    def _red_black_worth(self) -> int:
        """What a pick costs. It cannot change in a hand: settings wait for its end."""
        return self.red_black_amount or self.stakes["big_blind"] or 2 * self.stakes["small_bet"]

    def _colour_owed(self, p) -> int:
        return self._red_black_worth() if p.id in self.colours else 0

    def _colours_open(self, p) -> bool:
        """Is there something left to decide before the flop? Once everybody is all in the cards lie open, and who picks then would know more than who picked before."""
        hand = self.hand
        if not self.red_black or not hand or self.round_now or self.deal_now or hand.flip or not self._in_hand(p) or p.id in self.colours or not one_flop(hand.game) or hand.waiting not in (None, "bids", "look"):
            return False
        view, left = hand.view(None), self._surely(p)
        return flop_colour(view) is None and any(s["seat"] == p.seat and not s["folded"] for s in view["players"]) and (left is None or left >= self._red_black_worth())

    def _do_red_black(self, p, m: RedBlack, now: float) -> None:
        """Everybody is told who, which colour and for how much. Nobody comes back from being away by it."""
        if not self.hand or m.hand != self.hand_id:
            raise self.no("stale")
        if not self._colours_open(p):
            raise self.no("illegal")
        self.colours = {**self.colours, p.id: m.colour}
        self._record_colours(now, [p.id])
        self._say(now, f"{p.name} bets {m.colour.capitalize()}, ¤", self._red_black_worth())

    def _record_colours(self, now: float, ids) -> None:
        for pid in ids:
            self._record(now, "red_black", number=self.hand_number, person=pid, colour=self.colours[pid], amount=self._red_black_worth())

    def _do_red_black_keep(self, p, m: RedBlackKeep, now: float) -> None:
        """From the next hand on: what is picked for this one stands. Nobody else is told."""
        if m.colour and not self.red_black:
            raise self.no("illegal")
        self.colours_kept = {pid: x for pid, x in self.colours_kept.items() if pid != p.id} | ({p.id: [m.colour, self._red_black_worth()]} if m.colour else {})

    def _keep_colours(self, players, flip) -> None:
        """At the deal, before anybody has seen a card, so in a bomb pot too. Who cannot pay for it sits this one out and keeps their colour."""
        self.colours_kept = {pid: x for pid, x in self.colours_kept.items() if self.red_black and pid in self.people and x[1] == self._red_black_worth()}
        if self.colours_kept and not flip and one_flop(self.hand.game):
            able = [p.id for p in players if (left := self._surely(p)) is None or left >= self._red_black_worth()]
            self.colours = {pid: self.colours_kept[pid][0] for pid in able if pid in self.colours_kept}

    def _my_kept_colour(self, me) -> str | None:
        """None too once the price is another: they said yes to the old one."""
        colour, cost = self.colours_kept.get(me.id, (None, 0))
        return colour if self.red_black and cost == self._red_black_worth() else None

    def _colour_result(self, hand) -> dict | None:
        """{"colour", "wins": [(person id, amount)], "losers": [person ids]} once the flop lies and there is somebody on both sides. Everybody by seat from the left of the
        button: what does not divide goes one each to the first winners."""
        colour = self.colours and flop_colour(hand.view(None))
        if not colour:
            return None
        order = [self.dealt[seat] for seat in sorted(self.dealt, key=lambda seat: (seat <= hand.button, seat))]
        right, losers = ([pid for pid in order if pid in self.colours and (self.colours[pid] == colour) == won] for won in (True, False))
        if not right or not losers:
            return None
        share, odd = divmod(len(losers) * self._red_black_worth(), len(right))
        return {"colour": colour, "wins": [(pid, share + (i < odd)) for i, pid in enumerate(right)], "losers": losers}

    def _colour_wins(self, result: dict) -> list[dict]:
        return [{"person": pid, "name": self.people[pid].name, "amount": n} for pid, n in result["wins"]]

    def _picks_view(self) -> list[dict]:
        """For everybody, until the flop lies: who has which colour, for how much. Not whether it is one for every hand."""
        if not self.colours or not self.hand or flop_colour(self.hand.view(None)):
            return []
        return [{"person": pid, "name": self.people[pid].name, "colour": colour, "amount": self._red_black_worth()} for pid, colour in self.colours.items()]

    def _colour_view(self) -> dict | None:
        """For everybody, while the hand runs on: who wins what. Who pays it is said when they do, and what goes back is only said to whose it is."""
        result = self.colours and self.hand and self._colour_result(self.hand)
        return {"colour": result["colour"], "wins": self._colour_wins(result)} if result else None

    def _my_colour(self, me) -> dict | None:
        """None: they have no pick, and may not make one."""
        pick = self.colours.get(me.id)
        if not pick and not self._colours_open(me):
            return None
        return {"amount": self._red_black_worth(), "pick": pick, "flop": flop_colour(self.hand.view(None)) if pick else None}

    def _colour_pay(self, hand, now: float) -> None:
        """The hand is over and in the history. Without a flop, or with nobody on the other side, nothing moves."""
        result, each = self._colour_result(hand), self._red_black_worth()
        self.colours = {}
        if not result:
            return
        moves, owed = [], [[self.people[pid], each] for pid in result["losers"]]
        for pid, due in result["wins"]:
            while due:
                n = min(due, owed[0][1])
                moves.append((owed[0][0], self.people[pid], n))
                due, owed[0][1] = due - n, owed[0][1] - n
                if not owed[0][1]:
                    owed.pop(0)
        wins = self._colour_wins(result)
        debts = self._hand_over(moves, now, "colour", self.people[wins[0]["person"]], each, colour=result["colour"], wins=wins)
        for sums in sorted({w["amount"] for w in wins} - {0}, reverse=True):
            names = [w["name"] for w in wins if w["amount"] == sums]
            self._say(now, f"{result['colour'].capitalize()} flop: {' and '.join([', '.join(names[:-1]), names[-1]] if names[1:] else names)} win{'' if names[1:] else 's'} ¤{' each' if names[1:] else ''}", sums)
        self._say_debts(now, debts)
