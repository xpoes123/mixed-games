"""People who watch. A list of their own, apart from Table.people: they have no seat, chips or ledger line, so no rule about players
has to skip them. What they are sent is Table.public_view, which nobody's cards ever go into, and a few words about themselves."""
import hmac
import secrets
from dataclasses import asdict, dataclass

from poker.done import AFTER, WATCH_AFTER

MAX_WATCHERS = 10


@dataclass
class Watcher:
    id: str
    token: str  # SHA-256 of the cookie
    name: str
    pin: list[str] | None = None  # from when they had a seat, for when they have one again
    move: list | None = None  # as in Person
    gone: float | None = None  # since when without a connection


def _no(code: str) -> Exception:
    from poker.table import Refused  # which imports this module
    return Refused(code)


class WatchTable:
    """The part of Table that looks after them. In `online` they are listed by id, like people."""

    def watcher(self, token: str | None) -> Watcher | None:
        return next((w for w in self.watchers.values() if token and w.token == token), None)

    def who(self, token: str | None):
        """The person or the watcher this cookie belongs to. Never both."""
        return self.person(token) or self.watcher(token)

    def state_for(self, some_id: str, now: float) -> dict:
        return self.watch_view(some_id, now) if some_id in self.watchers else self.view_for(some_id, now)

    def watch_view(self, watcher_id: str, now: float) -> dict:
        from poker.table import HOST_TOOLS, WATCH_COMMANDS
        w, own, view = self.watchers[watcher_id], [], self.public_view(now)
        if w.id == self.host:  # the tools and what they need, and nothing of a player's: no cards here either
            own = [kind for kind in sorted(HOST_TOOLS) if not self._shut(kind) and (not self.over or kind in AFTER) and (self.flips or not kind.startswith("flip_"))]
            view |= {**self._book_view(w, now), **self._tools_view(w, now)}
            view["ledger"] = self._watch_ledger(w, view["ledger"])
            if view["done"]:
                view["done"]["paid"] = self._paid_view()
        else:  # what every player sees in the rows of the ledger, but not what came from a bankroll
            view["ledger"] = self._watch_ledger(w, [{k: v for k, v in line.items() if k not in ("side", "beside")} for line in self._ledger()])
        return {**view, "you": {"id": w.id, "name": w.name, "watching": True, "can": [*(kind for kind in WATCH_COMMANDS if (not self.over or kind in WATCH_AFTER) and (kind != "take_seat" or self._may_return(w.token, now))), *own],
                                                 "asked": self._request_of(w.token) is not None,
                                                 "wait": self._my_wait(w.token),
                                                 "back": self._own_back(w.token),
                                                 **({"has_pin": w.pin is not None} if w.id == self.host else {})}}  # what they will sit down with, if they left with chips

    def _watch_ledger(self, w: Watcher, lines: list[dict]) -> list[dict]:
        """`mine`: from when they had a seat themselves. Only they are told."""
        mine = {g["person"] for g in self._lines_of(w.token)} | {p.id for p in [self._still_in(w.token)] if p}
        return [{**line, "mine": True} if line["person"] in mine else line for line in lines]

    def watch_command(self, watcher_id: str, raw: dict, now: float) -> dict:
        """The only way in for watchers. What is not in WATCH_COMMANDS is refused, whatever it is."""
        from poker.table import COMMANDS, HOST_TOOLS, WATCH_COMMANDS, parse
        w = self.watchers.get(watcher_id)
        if not w:
            raise _no("not_found")
        raw = dict(raw)
        kind = raw.pop("type", None)
        if self.host_left and w.id == self.host and kind != "leave":
            self._watcher_online(w, True, now)  # said in one tab, and here is another
        if self._shut(kind):
            raise _no("forbidden")
        if w.id == self.host and isinstance(kind, str) and kind in HOST_TOOLS:
            if self.over and kind not in AFTER:
                raise _no("done")
            extra = getattr(self, f"_do_{kind}")(w, parse(COMMANDS[kind][1], raw), now)
            self._schedule(now)
            return extra or {}
        if not isinstance(kind, str) or kind not in WATCH_COMMANDS:
            raise _no("forbidden" if isinstance(kind, str) and kind in COMMANDS else "unknown_type")
        if self.over and kind not in WATCH_AFTER:
            raise _no("done")
        return getattr(self, f"_watcher_{kind}")(w, parse(WATCH_COMMANDS[kind], raw), now) or {}

    # ---- coming

    def _may_watch(self) -> bool:
        return self.watch_on and not self.practice

    def _name_for(self, name: str, token: str, now: float) -> None:
        """Nobody takes the name of somebody who watches or waits. One who is not connected gives way: usually it is the same person in another browser."""
        same = [w for w in self.watchers.values() if w.token != token and _same(w.name, name)]
        if any(x["token"] != token and _same(x["name"], name) for x in self.waitlist) or any(w.id in self.online or w.id == self.host for w in same):
            raise _no("name_taken")
        for w in same:
            self._end_watching(w, now, "replaced")

    def _place_for(self, now: float) -> None:
        if len(self.watchers.keys() - {self.host}) < MAX_WATCHERS:
            return
        gone = [w for w in self.watchers.values() if w.id not in self.online and w.id != self.host]
        if not gone:
            raise _no("watch_full")
        self._end_watching(min(gone, key=lambda w: w.gone or 0), now, "replaced")

    def _add_watcher(self, token: str, name: str, pin: list[str] | None, here: bool, now: float) -> Watcher:
        w = Watcher(secrets.token_hex(8), token, name, pin, gone=None if here else now)
        self.watchers[w.id] = w
        if here:
            self.online.add(w.id)
        return w

    def _approve_watcher(self, p, r: dict, m, now: float) -> None:
        if not self._may_watch():
            raise _no("closed")
        name = m.name or r["name"]
        if any(_same(q.name, name) for q in self.people.values() if q.token):
            raise _no("name_taken")
        self._name_for(name, r["token"], now)
        self._place_for(now)
        del self.requests[r["id"]]
        self.declined.pop(r["token"], None)
        w = self._add_watcher(r["token"], name, r["pin"], False, now)
        self._say(now, f"{w.name} is watching")
        self._record(now, "watch", person=w.id, name=w.name, by=p.id, was=None)

    def _do_watch(self, p, m, now: float) -> None:
        """A player gives up the seat and goes on watching. They were let in once, so nobody is asked again."""
        host = p.id == self.host
        try:
            if not host:  # who always may
                self._watch_room(now)
        except Exception:
            if m is None:  # it has become full or was switched off since they said it
                return self._do_leave(p, None, now)
            raise
        if m and m.after and self._plays(p):
            return self._go_later(p, "watch", now)
        self._went(p, now)
        w = (self._host_gets_up if host else self._add_watcher_of)(p, p.id in self.online, now)
        self._say(now, f"{p.name} left the seat and is watching" + (", still the host" if host else ""))
        self._record(now, "leave", person=p.id)
        self._record(now, "watch", person=w.id, name=w.name, by=p.id, was=p.id)
        self._remove(p, now)

    # ---- what they may do

    def _watcher_chat(self, w: Watcher, m, now: float) -> None:
        self._chat(now, w, m.text, watching=True)

    def _watcher_ask_seat(self, w: Watcher, m, now: float) -> None:
        """The normal request. Also at a locked table: that keeps strangers out, and this one was let in. The host's needs nobody's yes."""
        from poker.table import Approve, Refused
        self._ask(w.token, w.name, m.stack, m.limit, m.note, w.pin, now)
        if w.id == self.host:
            if not (r := self._request_of(w.token)):
                return  # in line already
            rid = r["id"]
            try:
                self._do_approve(w, Approve(request=rid), now)
            except Refused:
                self.requests.pop(rid, None)
                raise
            self._schedule(now)

    def _watcher_take_seat(self, w: Watcher, m, now: float) -> None:
        self.take_seat(w.token, m.sides, now)

    def _watcher_move(self, w: Watcher, m, now: float) -> dict:
        return self._move_link(w, m, now)

    def _watcher_leave(self, w: Watcher, m, now: float) -> None:
        if w.id == self.host:
            self._watcher_online(w, False, now)
            self.host_left = True
            if self.closed:
                self.close(now, "empty")
            return self._say(now, f"{w.name} left and is still the host")
        self._say(now, f"{w.name} stopped watching")
        self._end_watching(w, now, "left")

    # ---- going

    def _drop_watcher(self, w: Watcher) -> None:
        self.watchers.pop(w.id, None)
        self.online.discard(w.id)

    def _end_watching(self, w: Watcher, now: float, why: str, by: str | None = None) -> None:
        """What they asked for goes with them. A place in line they keep if it is not their doing: then they wait on the page they asked from."""
        self._drop_watcher(w)
        self.requests = {k: r for k, r in self.requests.items() if r["token"] != w.token}
        if why not in ("off", "replaced"):
            self._off_line(self._wait_of(w.token), why, now, by=by)
        self._record(now, "watch_end", person=w.id, why=why, by=by)

    def _kick_watcher(self, p, w: Watcher, now: float) -> None:
        from poker.table import KICK_WAIT
        if w.id == self.host:
            raise _no("invalid")
        self._refuse(w.token, now + KICK_WAIT, count=0, kicked=True)
        self._say(now, f"{w.name} was removed by the host")
        self._end_watching(w, now, "kicked", by=p.id)

    def _watching_off(self, now: float) -> None:
        self.requests = {k: r for k, r in self.requests.items() if not r.get("watch")}
        for w in [w for w in self.watchers.values() if w.id != self.host]:
            self._say(now, f"{w.name} stopped watching")
            self._end_watching(w, now, "off")

    def _watcher_seated(self, token: str, person_id: str, now: float) -> None:
        """This cookie has a seat now, so it no longer watches. If they are connected, they stay so."""
        if w := self.watcher(token):
            if w.id in self.online:
                self.online.add(person_id)
            self._drop_watcher(w)
            if w.id == self.host:
                self._host_is(person_id, now)
            self._record(now, "watch_end", person=w.id, why="seat", by=None)

    def _move_watcher(self, hashed: str, token: str, now: float) -> bool:
        """The rest of `move_here`: was it a watcher's link?"""
        w = next((w for w in self.watchers.values() if w.move and hmac.compare_digest(w.move[0], hashed) and now < w.move[1]), None)
        if not w:
            return False
        if self.person(token):
            raise _no("already_member")
        for other in list(self.watchers.values()):
            if other.token == token and other is not w:
                if other.id == self.host:
                    raise _no("already_member")
                self._drop_watcher(other)
        self.requests = {k: r if r["token"] != w.token else {**r, "token": token} for k, r in self.requests.items() if r["token"] != token}
        self._line_moves(w.token, token)
        self.declined.pop(token, None)
        self._watcher_moves(w, token, now, "link")
        return True

    def _watcher_moves(self, w: Watcher, token: str, now: float, via: str) -> None:
        # A line from when they had a seat goes on in the new browser too, if they ever sit down again.
        for pid in [g["person"] for g in self.gone if w.token in self._tokens(g)] + [p.id for p in self.people.values() if not p.token and p.was == w.token]:
            self.browsers = {**self.browsers, pid: [*self.browsers.get(pid, []), token][-10:]}
        w.token, w.move = token, None
        self._say(now, f"{w.name} moved to a new device")
        self._record(now, "device", person=w.id, via=via)

    def _watcher_online(self, w: Watcher, here: bool, now: float) -> bool:
        """True if it must be stored."""
        (self.online.add if here else self.online.discard)(w.id)
        w.gone = None if here else now
        if w.id != self.host:
            return False
        back = here and self.host_left
        self._host_here(here, now)
        if back:
            self.host_left = False
            self._say(now, f"{w.name}, the host, is back")
        return back

    # ---- a host without a seat: still the host, until they make somebody else host. Gone from the table, they are a watcher who is not there

    def _others(self, p) -> bool:
        """Does somebody go on sitting here without them? If not, the table closes when they get up."""
        return self.host in self.watchers and not self.host_left or any(q.token and q is not p and q.id not in self.bots for q in self.people.values())

    def _watch_room(self, now: float) -> None:
        if not self._may_watch():
            raise _no("closed")
        self._place_for(now)

    def _add_watcher_of(self, p, here: bool, now: float) -> Watcher:
        return self._add_watcher(p.token or p.was, p.name, p.pin, here, now)

    def _host_is(self, some_id: str, now: float) -> None:
        """The same person under another id. Not said: for the table nothing has changed."""
        self.host, self.host_left, self.host_tries = some_id, False, [0, 0.0]
        self._host_here(some_id in self.online, now)
        self._record(now, "host", person=some_id, by=None)

    def _host_here(self, here: bool, now: float) -> None:
        self.host_away_since, self.host_seen = None if here else now, now

    def _host_gets_up(self, p, here: bool, now: float) -> Watcher:
        w = self._add_watcher_of(p, here, now)
        self._host_is(w.id, now)
        return w

    def _stands_in(self, now: float) -> str | None:
        """While the host has neither a seat nor the page open, somebody must be able to answer who asks for a seat or chips: the co-host, or whoever
        sits here longest. Nothing more than that. Not one who asks for chips themselves, if there is another."""
        from poker.table import HOST_AWAY
        if self.host not in self.watchers or self.host in self.online or not self.host_left and now < (self.host_away_since or now) + HOST_AWAY:
            return None
        return _id(min(self._sitting_here(), key=lambda q: (bool(q.rebuy and not q.rebuy["approved"]), q.id != self.cohost, q.joined), default=None))

    def _sitting_here(self) -> list:
        return [q for q in self.people.values() if q.token and q.id in self.online and q.id not in self.bots]

    def _heir(self, now: float) -> str | None:
        """A host with neither this browser nor a PIN can never come back. After a day without them the co-host, or whoever sits here longest, may take over."""
        from poker.table import HOST_GONE
        if self.practice or self.host in self.online or now < self.host_seen + HOST_GONE:
            return None
        return _id(min(self._sitting_here(), key=lambda q: (q.id != self.cohost, q.joined), default=None))

    def _fills_in(self, p, kind: str, now: float) -> bool:
        """What the stand-in may: answer who asks, and let a game that was stopped go on. Not one that the host has called the last round of."""
        from poker.table import STAND_IN
        return kind in STAND_IN and self._lets_in(p, now) or kind == "start" and self.status == "paused" and not self.closing and not self.done and p.id == self._stands_in(now)

    def _lets_in(self, p, now: float) -> bool:
        return self._allowed(p, "approve", now) or p.id == self._stands_in(now)

    def _asks_whom(self, now: float) -> str:
        """The name on the page of who wants to come in."""
        who = self._stands_in(now) or self.host
        return (self.people.get(who) or self.watchers[who]).name

    def _host_try(self, w: Watcher, now: float) -> tuple[str, list[str]] | None:
        """As _count_try for a player."""
        from poker.table import PIN_LOCK, PIN_TRIES
        tries, until = self.host_tries
        if not w.pin or now < until:
            return None
        tries = 1 if until else tries + 1
        self.host_tries = [tries, now + PIN_LOCK if tries >= PIN_TRIES else 0.0]
        return w.id, w.pin

    def _host_by_pin(self, w: Watcher, pin: list[str], hashed: str, token: str, now: float) -> None:
        if w.pin != pin or not hmac.compare_digest(hashed, pin[1]):
            raise _no("not_found")
        if self.person(token):
            raise _no("already_member")
        if (other := self.watcher(token)) and other is not w:
            self._drop_watcher(other)
        self.requests = {k: r for k, r in self.requests.items() if r["token"] not in (token, w.token)}
        self._line_moves(w.token, token)
        self.declined.pop(token, None)
        self._watcher_moves(w, token, now, "pin")
        self.host_tries = [0, 0.0]

    # ---- stored

    def _dump_watchers(self) -> list[dict]:
        return [asdict(w) for w in self.watchers.values()]

    def _load_watchers(self, stored: list[dict]) -> None:
        self.watchers = {w["id"]: Watcher(**w) for w in stored}


def _same(a: str, b: str) -> bool:
    from poker.table import same_name
    return same_name(a, b)


def _id(p) -> str | None:
    return p and p.id
