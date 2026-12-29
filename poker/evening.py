"""The end of an evening, the table's side of it: the last round, and who has said when they must go. Nobody is ever thrown out by either."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SEATS = 6


class LastRound(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class Leaving(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    minutes: Literal[15, 30, 60] | None = None
    hands: int | None = Field(None, ge=1, le=99)

    @model_validator(mode="after")
    def one(self):
        if len(self.model_fields_set) != 1:
            raise ValueError("minutes or hands")
        return self


class EveningTable:
    def _evening(self) -> None:
        # {"at", "left": ids of those the button has still to come to, "over": the round has been played and the table is paused for the ledger}
        self.closing: dict | None = None
        self.leaving: dict[str, float] = {}  # person id -> until when they can stay. Not a field of Person, see `bots`
        # Or for how many hands after the one that runs. -1: they have been played. Not in `leaving`: an older version reads times there
        self.leaving_hands: dict[str, int] = {}

    # --- the last round: the button comes to everybody who plays once more, and then the table pauses ---

    def _do_last_round(self, p, m: LastRound, now: float) -> None:
        if m.on == bool(self.closing and not self.closing["over"]):
            return
        if m.on and (self.practice or self.status == "waiting"):
            raise self.no("invalid")
        self.closing = {"at": now, "left": [q.id for q in self._ready()], "over": False} if m.on else None
        self._record(now, "last_round", on=m.on, by=p.id)
        self._say(now, f"{p.name} called the last round" if m.on else f"{p.name} took the last round back")

    def _button_moved(self, was: int) -> None:
        """At a deal. Whoever sat out as it went by had their turn too, or going in and out would make the round endless."""
        if self.closing and not self.closing["over"]:
            way = (self.button - was) % SEATS or SEATS
            passed = {p.id for p in self.people.values() if 0 < (p.seat - was) % SEATS <= way or way == SEATS}
            self.closing = {**self.closing, "left": [x for x in self.closing["left"] if x not in passed]}

    def _hands_left(self) -> int:
        """After the one that runs. Only those who can be dealt in count."""
        return len({p.id for p in self._ready()} & set(self.closing["left"]))

    def _close_round(self, now: float) -> None:
        """Between hands, once everybody has had the button, or nobody is left to play with. A flip that was asked for is played first."""
        if not self.hand:
            self.leaving_hands = {pid: n or -1 for pid, n in self.leaving_hands.items()}
        if self.closing and not self.closing["over"] and self.status == "playing" and not self.hand and not self.flip and (not self._hands_left() or len(self._ready()) < 2):
            self.closing = {**self.closing, "over": True}
            self.status, self.next_at, self.choosing = "paused", None, None
            self._record(now, "last_round", on=False, by=None)
            self._say(now, "The last round is over")

    def _last_round_view(self) -> dict | None:
        return self.closing and {"at": int(self.closing["at"] * 1000), "hands": 0 if self.closing["over"] else self._hands_left(), "over": self.closing["over"]}

    # --- "I have to go in half an hour", or in ten hands. The page asks them when it is over. The server only keeps the time, and counts ---

    def _count_hands(self, players) -> None:
        """At a deal, for who is dealt in. A round with a bank counts and a flip does not, as in the last round."""
        dealt = {p.id for p in players}
        self.leaving_hands = {pid: n - 1 if n > 0 and pid in dealt else n for pid, n in self.leaving_hands.items()}

    def _not_leaving(self, pid: str) -> None:
        self.leaving = {x: at for x, at in self.leaving.items() if x != pid}
        self.leaving_hands = {x: n for x, n in self.leaving_hands.items() if x != pid}
        self.going = {x: how for x, how in self.going.items() if x != pid}

    # --- Leave in the middle of a hand: when it is over, and everybody has seen how it ended ---

    def _plays(self, p) -> bool:
        """Has this person still a part in what runs? Not who has folded."""
        return self._in_hand(p) and (self.round_now is not None or self.deal_now is not None or not next(s["folded"] for s in self.hand.view(None)["players"] if s["seat"] == p.seat))

    def _go_later(self, p, how: str, now: float) -> None:
        self._not_leaving(p.id)
        self.going[p.id], self.leaving_hands[p.id] = how, 0  # "Last hand" at the seat
        self._record(now, "leaving", person=p.id, minutes=None, hands=0)

    def _go(self, now: float, dealing: bool = False) -> None:
        if self.going and not self.hand and (dealing or self.own_until is None):
            for pid, how in list(self.going.items()):
                p = self.people[pid]
                self._not_leaving(pid)
                if how == "watch" and self._others(p):  # else the table would close, and they wanted to see it
                    self._do_watch(p, None, now)
                elif how == "leave":
                    self._do_leave(p, None, now)
            self._schedule(now)

    def _do_leaving(self, p, m: Leaving, now: float) -> None:
        self._not_leaving(p.id)
        if m.hands:
            self.leaving_hands[p.id] = m.hands
            self._say(now, f"{p.name} leaves in {m.hands} hand{'s' * (m.hands > 1)}")
        if m.minutes:
            self.leaving[p.id] = now + m.minutes * 60
            self._say(now, f"{p.name} leaves in {m.minutes} minutes")
        self._record(now, "leaving", person=p.id, minutes=m.minutes, hands=m.hands)
