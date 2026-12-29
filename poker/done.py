"""The game is over for good: the host has ended it. Chips, seats and settings stand still from then on, and everybody who was there finds the
results behind the same link for a month. The host can open it again, or go on at a new table with the same settings."""
import base64
import hashlib
import secrets
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

KEPT = 30 * 24 * 3600  # seconds a table stays after its end
MOST_PAID = 60  # ticks. More payments than people are never needed

# All that may be sent to a table that is done, besides what somebody who watches may do there.
AFTER = {"finish", "paid", "chat", "emote", "move", "move_answer", "set_pin", "unlock_pin"}
WATCH_AFTER = {"chat", "move", "leave"}

Who = Annotated[str, Field(min_length=1, max_length=40)]


class Finish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class Paid(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    payer: Who
    to: Who
    amount: Annotated[int, Field(gt=0, lt=2**53)]
    paid: bool


def next_code(code: str, seed: str) -> str:
    """The code of the table that came after. Made from the link that the caller already has, for the server keeps no codes."""
    return base64.urlsafe_b64encode(hashlib.sha256(f"{code}:{seed}".encode()).digest())[:16].decode()


class DoneTable:
    def _done(self) -> None:
        # {"at", "over": False while the last hand is still played or looked at, "paid": [[payer, to, amount]], "next": seed of the table after, or None}
        self.done: dict | None = None

    @property
    def over(self) -> bool:
        return bool(self.done and self.done["over"])

    def _do_finish(self, p, m: Finish, now: float) -> None:
        if m.on == bool(self.done):
            return
        if m.on and (self.practice or self.status == "waiting" and not self.only):
            raise self.no("invalid")
        was, self.done = self.over, {"at": now, "over": False, "paid": [], "next": None} if m.on else None
        self._record(now, "finish", on=m.on, by=p.id)
        self._say(now, (f"{p.name} ended the game" + (". This hand is the last" if self.hand else "")) if m.on else f"{p.name} opened the game again" if was else f"{p.name} lets the game go on")

    def _end_game(self, now: float) -> None:
        """No hand runs any more. When its end has been seen, for until then somebody may still show a card that pays a bounty, everything stands still."""
        if self.over:
            return
        self.next_at, self.choosing, self.drawing = None, None, False
        if self.own_until is not None and now < self.own_until or self._face_finishes(now):
            return
        if self.flip:
            self.flip = None
            self._record(now, "flip_off", by=None)
        if self.round:
            self._end_round(now)
        self._each("end", now, "done")
        for q in self.people.values():
            q.rebuy = None
        self.raises, self.requests, self.waitlist, self.leaving, self.leaving_hands, self.closing, self.streak = {}, {}, [], {}, {}, None, None
        self.status = "paused"  # an older version finds a table that waits for its host
        self.done = {**self.done, "at": now, "over": True}
        self._say(now, "Game over")

    def _do_paid(self, p, m: Paid, now: float) -> None:
        """Said by whoever pays or gets the money. The page works out who pays whom, from the ledger, and shows only the ticks that fit."""
        names = {r["name"] for r in self._ledger()}
        if not self.over or p.name not in (m.payer, m.to):
            raise self.no("forbidden")
        if m.payer == m.to or {m.payer, m.to} - names - {"the rake"}:
            raise self.no("invalid")
        line = [m.payer, m.to, m.amount]
        paid = [x for x in self.done["paid"] if x != line] + [line] * m.paid
        if len(paid) > MOST_PAID:
            raise self.no("invalid")
        self.done = {**self.done, "paid": paid}

    def _done_view(self) -> dict | None:
        """For the whole table. The way to the next one is not in it, only that there is one: see Server.status."""
        d = self.done
        return d and {"at": int(d["at"] * 1000), "over": d["over"], "next": d["next"] is not None}

    def _paid_view(self) -> list[dict]:
        """For whoever sees the ledger, so not for somebody who watches."""
        return [{"payer": a, "to": b, "amount": n} for a, b, n in self.done["paid"]]

    def _done_status(self, token: str | None) -> dict:
        """For the page before the table. The results only for a browser that had a seat here, also when it left earlier."""
        out, me = {"at": int(self.done["at"] * 1000)}, self.person(token)
        mine = [me.id] if me else [g["person"] for g in self._lines_of(token)] if token else []
        if mine and self.host != getattr(self.watcher(token), "id", None):  # the host goes in, seat or not, and has it there
            out |= {"ledger": self._ledger(), "you": mine, "cents": self.cents, "paid": self._paid_view()}
        return out

    def _was_here(self, token: str | None) -> bool:
        return bool(token and (self.who(token) or self._lines_of(token)))

    def new_seed(self) -> str:
        return secrets.token_hex(8)

    def fresh(self, token: str, now: float):
        """A new table for the same evening next week: title, games and all settings, everybody's chips anew. Only the host sits there already."""
        from poker.table import NewTable, parse
        host = self.people.get(self.host) or self.watchers[self.host]
        t = type(self).create(parse(NewTable, {"title": self.title, "name": host.name, "stack": self.starting_stack, "pin": "000000", "stakes": self.stakes,
                                               "games": self.games, "names": self.own_names, "cents": self.cents, "only": self.only}), host.pin, token, self.clock, now)
        t.new_settings = self._settings()
        t._apply_settings(now)
        t.people[t.host].bank, t.liked = t.bank_seconds, self.liked
        return t
