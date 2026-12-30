"""The end of a table. One where nothing was ever played is closed, and gone. Else the game is over for good: the host has ended it. Chips, seats and settings stand still from then on, and everybody who was there finds the
results behind the same link for a month. The host can open it again, or go on at a new table with the same settings."""
import base64
import hashlib
import secrets
from typing import Literal

from pydantic import BaseModel, ConfigDict

KEPT = 30 * 24 * 3600  # seconds a table stays after its end

# All that may be sent to a table that is done, besides what somebody who watches may do there.
AFTER = {"finish", "paid", "unpaid", "chat", "emote", "move", "move_answer", "set_pin", "unlock_pin"}
WATCH_AFTER = {"chat", "move", "leave"}


class Finish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class End(BaseModel):
    """From the list of tables on the start page, see Server.end."""
    model_config = ConfigDict(extra="forbid", strict=True)
    do: Literal["finish", "close", "leave"]
    after: bool = False  # with "leave": after the hand they are in


def next_code(code: str, seed: str) -> str:
    """The code of the table that came after. Made from the link that the caller already has, for the server keeps no codes."""
    return base64.urlsafe_b64encode(hashlib.sha256(f"{code}:{seed}".encode()).digest())[:16].decode()


class DoneTable:
    def _done(self) -> None:
        # {"at", "over": False while the last hand is still played or looked at, "next": seed of the table after, or None}
        self.done: dict | None = None

    @property
    def over(self) -> bool:
        return bool(self.done and self.done["over"])

    def _do_finish(self, p, m: Finish, now: float) -> None:
        if m.on == bool(self.done):
            return
        if m.on and (self.practice or not self._begun and not self.only):
            raise self.no("invalid")
        was, self.done = self.over, {"at": now, "over": False, "next": None} if m.on else None
        self._record(now, "finish", on=m.on, by=p.id)
        self._say(now, (f"{p.name} ended the game" + (". This hand is the last" if self.hand else "")) if m.on else f"{p.name} opened the game again" if was else f"{p.name} lets the game go on")

    @property
    def _begun(self) -> bool:
        """Is there anything to keep? Matches beside the game can be played before its first hand."""
        return bool(self.status != "waiting" or self.beside_net or self.craps_now or (self.openface_game or {}).get("matches"))

    @property
    def _may_close(self) -> bool:
        return not (self._begun or self.practice or self.done)

    def _do_close(self, p, m, now: float) -> None:
        """Nothing was played here: gone at once, for everybody, also who sits here or wants in. `_shut` refuses it once something was."""
        self.close(now, "host")
        self.people, self.watchers, self.requests, self.waitlist = {}, {}, {}, []  # and so `closed`

    def ending(self, token: str, now: float) -> dict:
        """What the button in the list on the start page would do, for the question it asks. Only for who sits or watches here, and nothing the table does not show them."""
        me, seat = self.who(token), self.person(token)
        if me.id == self.host and not self.practice:
            others = sum(bool(q.token) and q is not me for q in self.people.values()) + sum(w is not me for w in self.watchers.values())
            return {"do": "close", "others": others, "asking": len(self.requests)} if self._may_close else {"do": "finish", "running": bool(self.hand or any(m["deal"] for m in (self.openface_game or {}).get("matches", []))), "ending": bool(self.done)}
        out = {"do": "leave", "seat": bool(seat), "practice": self.practice}
        if seat and not self.practice:
            live = self._plays(seat)
            owed = 0 if live else self._leaving_costs(seat)
            debt = max(0, owed - seat.stack)
            aside = self.aside.get(seat.id, 0) if not live and self.round and self.round["people"].get(seat.id) == 0 else 0
            match = self._face_of(seat.id)
            out |= {"live": live and ("hand" if self.round_now is None else "round"), "last": not self._others(seat), "cents": self.cents, "match": bool(match),
                    "stack": None if self.only else seat.stack - owed + debt, "round": aside + owed, "bankroll": debt}
        return out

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
            self._apply_settings(now)  # what waited for its end: the table after this one starts with it
        self._each("end", now, "done")
        for q in self.people.values():
            q.rebuy = None
        self.raises, self.requests, self.waitlist, self.leaving, self.leaving_hands, self.closing, self.streak = {}, {}, [], {}, {}, None, None
        self.status = "paused"  # an older version finds a table that waits for its host
        self.done = {**self.done, "at": now, "over": True}
        self._say(now, "Game over")

    def _done_view(self) -> dict | None:
        """For the whole table. The way to the next one is not in it, only that there is one: see Server.status."""
        d = self.done
        return d and {"at": int(d["at"] * 1000), "over": d["over"], "next": d["next"] is not None}

    def _done_status(self, token: str | None) -> dict:
        """For the page before the table. The results only for a browser that had a seat here, also when it left earlier."""
        out, me = {"at": int(self.done["at"] * 1000)}, self.person(token)
        mine = [me.id] if me else [g["person"] for g in self._lines_of(token)] if token else []
        if mine and self.host != getattr(self.watcher(token), "id", None):  # the host goes in, seat or not, and has it there
            out |= {"ledger": self._ledger(), "you": mine, "cents": self.cents, "payments": self._payments_view()}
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
