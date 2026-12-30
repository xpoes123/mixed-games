"""The wait list. Whom the host lets in while there is no seat stands in line, and is asked when one is free. A seat is for the line before it is for
somebody new. The chips are those the host said yes to, so nobody is asked twice. Who waits watches meanwhile; if nobody may watch here, they wait on
the page they asked from, and learn nothing but their place."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

MAX_LINE = 10
MISSES = 2  # this often without an answer, and they are off the list


class Wait(BaseModel):
    """What somebody in line says. `sit` and `pass` only while they are asked; `off` at any time."""
    model_config = ConfigDict(extra="forbid", strict=True)
    do: Literal["sit", "pass", "off"]


class WaitTable:
    def _waiting(self) -> None:
        # In their order: {"id", "token", "name", "pin", "stack", "limit", "ask", "sides": as in the request, "terms": {"stack", "limit", "line"} of the host's yes, "by": who gave it, None if they had a seat tonight and asked nobody, "credit": the line that seat had,
        # "until": a seat is kept for them and they are asked, "missed": how often they did not answer, "passed": not asked again before the table was full again}
        self.waitlist: list[dict] = []

    def _wait_of(self, token: str | None) -> dict | None:
        return next((x for x in self.waitlist if token and x["token"] == token), None)

    def _room(self, soon: bool = True) -> int:
        """Free seats, also those kept for somebody. `soon`: with the games that begin with the next hand, which only the host knows of."""
        from poker.table import SEATS, _seats
        return min(SEATS, _seats([*self.games, *(self.new_settings.get("games") or [] if soon else [])])) - len(self.people)

    def _room_for_new(self, soon: bool = True) -> int:
        """What is left when everybody in line who wants a seat has one."""
        return self._room(soon) - sum(not x["passed"] for x in self.waitlist)

    # ---- in and out

    def _in_line(self, p, r: dict, m, name: str, now: float) -> None:
        """The host's yes, or none needed (p None, see take_seat), and there is no seat for it yet."""
        if len(self.waitlist) >= MAX_LINE:
            raise self.no("line_full")
        self._name_for(name, r["token"], now)
        del self.requests[r["id"]]
        self.declined.pop(r["token"], None)
        self.waitlist = [*self.waitlist, {**{k: r.get(k) for k in ("id", "token", "pin", "stack", "limit", "ask", "credit")}, "name": name, "sides": r.get("sides", []),
                                          "terms": {"stack": m.stack, "limit": m.limit, "line": m.line}, "by": p and p.id, "until": None, "missed": 0, "passed": False}]
        self._record(now, "wait", request=r["id"], name=name, stack=m.stack or (r["stack"] if p else 0), by=p and p.id)
        self._say(now, f"{name} is on the wait list")
        if self._may_watch() and not self.watcher(r["token"]):
            try:
                self._place_for(now)
            except self.no:
                return  # too many watch: they wait on their page
            w = self._add_watcher(r["token"], name, r["pin"], False, now)
            self._record(now, "watch", person=w.id, name=name, by=p.id if p else w.id, was=None)

    def _off_line(self, x: dict | None, why: str, now: float, by: str | None = None) -> None:
        if x:
            self.waitlist = [y for y in self.waitlist if y["id"] != x["id"]]
            self._record(now, "wait_end", request=x["id"], why=why, by=by)

    def _line_moves(self, was: str, token: str) -> None:
        """Another browser is now who `was` was."""
        self.waitlist = [{**x, "token": token} if x["token"] == was else x for x in self.waitlist if x["token"] != token or was == token]

    def _line_to_cents(self, worth, most: int) -> None:
        up = lambda d: {k: min(most, worth(d[k])) if d[k] else d[k] for k in ("stack", "limit", "credit") if k in d}
        self.waitlist = [{**x, **up(x), "terms": {**x["terms"], **up(x["terms"])}} for x in self.waitlist]

    # ---- asking

    def _change(self, x: dict, **what) -> None:
        self.waitlist = [{**y, **what} if y["id"] == x["id"] else y for y in self.waitlist]

    def _next_in_line(self) -> dict | None:
        """Who is to be asked now, if a seat is free. Nobody while a hand still runs that they, or somebody of their name, have left: they take the seat after it."""
        x = next((x for x in self.waitlist if not x["until"] and not x["passed"]), None)
        gone = [q for q in self.people.values() if not q.token]
        return None if not x or self._still_in(x["token"]) or any(_same(q.name, x["name"]) for q in gone) else x

    def _line_rests(self) -> bool:
        """The game ends, or everybody looks at the ledger after the last round: nobody is asked before it goes on."""
        return bool(self.done or self.closing and self.closing["over"])

    def _line_due(self, now: float) -> float | None:
        asked, room = [x["until"] for x in self.waitlist if x["until"]], self._room()
        if self._line_rests():
            return now if asked else None
        if len(asked) > max(room, 0) or room <= 0 and any(x["passed"] for x in self.waitlist) or len(asked) < room and self._next_in_line():
            return now
        return min(asked, default=None)

    def _line_step(self, now: float) -> None:
        """Safe to call at any time, like tick."""
        rests, room = self._line_rests(), self._room()
        for x in [x for x in self.waitlist if x["until"]][0 if rests else max(room, 0):]:  # the seat is gone, by other games
            self._change(x, until=None)
        if rests:
            return
        if room <= 0:  # the seat they did not want is taken
            self.waitlist = [{**x, "passed": False} for x in self.waitlist]
        for x in [x for x in self.waitlist if x["until"] and now >= x["until"]]:
            self._no_answer(x, now)
        while sum(bool(x["until"]) for x in self.waitlist) < room and (x := self._next_in_line()):
            self._change(x, until=now + self.clock.seat)
            self._record(now, "wait_ask", request=x["id"])

    def _no_answer(self, x: dict, now: float) -> None:
        if x["missed"] + 1 >= MISSES:
            self._say(now, f"{x['name']} did not answer and is off the wait list")
            return self._off_line(x, "missed", now)
        at = self.waitlist.index(x)
        behind = next((i for i in range(at + 1, len(self.waitlist)) if not self.waitlist[i]["passed"]), at)  # one place back
        rest = [y for y in self.waitlist if y is not x]
        self.waitlist = [*rest[:behind], {**x, "until": None, "missed": x["missed"] + 1}, *rest[behind:]]

    # ---- what they say, and the host

    def wait_says(self, token: str | None, m: Wait, now: float) -> None:
        x = self._wait_of(token)
        if not x:
            raise self.no("no_wait")
        if m.do == "off":
            self._say(now, f"{x['name']} is off the wait list")
            self._off_line(x, "left", now)
        elif not x["until"] or self._line_rests():
            raise self.no("seat_gone")
        elif m.do == "pass":
            self._change(x, until=None, passed=True, missed=0)
            self._record(now, "wait_pass", request=x["id"])
        else:
            self._sits_down(x, now)
        self._schedule(now)

    def _sits_down(self, x: dict, now: float) -> None:
        from poker.table import Approve
        if self._room() <= 0:
            raise self.no("seat_gone")
        terms = {**x["terms"], "line": x["terms"]["line"] if any(g["person"] == x["terms"]["line"] for g in self.gone) else None}
        self._off_line(x, "seat", now)
        self._take_seat(self.people.get(self.host) or self.watchers[self.host], x, Approve(request=x["id"], **terms), x["name"], now, by=x["by"])

    def _watcher_wait(self, w, m: Wait, now: float) -> None:
        self.wait_says(w.token, m, now)

    def _entry(self, some_id: str) -> dict:
        x = next((x for x in self.waitlist if x["id"] == some_id), None)
        if not x:
            raise self.no("no_wait")
        return x

    def _do_wait_first(self, p, m, now: float) -> None:
        x = {**self._entry(m.request), "passed": False}
        self.waitlist = [x, *(y for y in self.waitlist if y["id"] != x["id"])]
        self._record(now, "wait_first", request=x["id"], by=p.id)

    def _do_wait_off(self, p, m, now: float) -> None:
        """Like a no to who asks: not again at once."""
        from poker.table import DECLINE_WAIT
        x = self._entry(m.request)
        self._refuse(x["token"], now + DECLINE_WAIT, count=0)
        self._say(now, f"{x['name']} was taken off the wait list")
        self._off_line(x, "removed", now, by=p.id)

    # ---- what is sent

    def _line_view(self) -> list[dict]:
        """For the whole table: who waits, in their order, and who is asked right now."""
        return [{"id": x["id"], "name": x["name"], "asked": x["until"] is not None} for x in self.waitlist]

    def _my_wait(self, token: str | None) -> dict | None:
        """Their own place, and until when they are asked."""
        x = self._wait_of(token)
        return x and {"place": self.waitlist.index(x) + 1, "until": x["until"] and int(x["until"] * 1000)}


def _same(a: str, b: str) -> bool:
    from poker.table import same_name
    return same_name(a, b)
