"""People who watch. A list of their own, apart from Table.people: they have no seat, chips or ledger line, so no rule about players
has to skip them. What they are sent is Table.public_view, which nobody's cards ever go into, and a few words about themselves."""
import hmac
import secrets
from dataclasses import asdict, dataclass

from poker.done import WATCH_AFTER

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
        from poker.table import WATCH_COMMANDS
        w = self.watchers[watcher_id]
        return {**self.public_view(now), "you": {"id": w.id, "name": w.name, "watching": True, "can": [kind for kind in WATCH_COMMANDS if not self.over or kind in WATCH_AFTER],
                                                 "asked": self._request_of(w.token) is not None,
                                                 "back": self._own_back(w.token)}}  # what they will sit down with, if they left with chips

    def watch_command(self, watcher_id: str, raw: dict, now: float) -> dict:
        """The only way in for watchers. What is not in WATCH_COMMANDS is refused, whatever it is."""
        from poker.table import COMMANDS, WATCH_COMMANDS, parse
        w = self.watchers.get(watcher_id)
        if not w:
            raise _no("not_found")
        raw = dict(raw)
        kind = raw.pop("type", None)
        if not isinstance(kind, str) or kind not in WATCH_COMMANDS:
            raise _no("forbidden" if isinstance(kind, str) and kind in COMMANDS else "unknown_type")
        if self.over and kind not in WATCH_AFTER:
            raise _no("done")
        return getattr(self, f"_watcher_{kind}")(w, parse(WATCH_COMMANDS[kind], raw), now) or {}

    # ---- coming

    def _may_watch(self) -> bool:
        return self.watch_on and not self.practice

    def _name_for(self, name: str, token: str, now: float) -> None:
        """Nobody takes the name of somebody who watches. One who is not connected gives way: usually it is the same person in another browser."""
        same = [w for w in self.watchers.values() if w.token != token and _same(w.name, name)]
        if any(w.id in self.online for w in same):
            raise _no("name_taken")
        for w in same:
            self._end_watching(w, now, "replaced")

    def _place_for(self, now: float) -> None:
        if len(self.watchers) < MAX_WATCHERS:
            return
        gone = [w for w in self.watchers.values() if w.id not in self.online]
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
        if not self._may_watch():
            raise _no("closed")
        self._place_for(now)
        token = p.token
        w = self._add_watcher(token, p.name, p.pin, p.id in self.online, now)
        self._say(now, f"{p.name} left the seat and is watching")
        self._record(now, "leave", person=p.id)
        self._record(now, "watch", person=w.id, name=w.name, by=p.id, was=p.id)
        self._remove(p, now)

    # ---- what they may do

    def _watcher_chat(self, w: Watcher, m, now: float) -> None:
        self._chat(now, w, m.text, watching=True)

    def _watcher_ask_seat(self, w: Watcher, m, now: float) -> None:
        """The normal request. Also at a locked table: that keeps strangers out, and this one was let in."""
        self._ask(w.token, w.name, m.stack, m.limit, m.note, w.pin, now)

    def _watcher_move(self, w: Watcher, m, now: float) -> dict:
        return self._move_link(w, m, now)

    def _watcher_leave(self, w: Watcher, m, now: float) -> None:
        self._say(now, f"{w.name} stopped watching")
        self._end_watching(w, now, "left")

    # ---- going

    def _drop_watcher(self, w: Watcher) -> None:
        self.watchers.pop(w.id, None)
        self.online.discard(w.id)

    def _end_watching(self, w: Watcher, now: float, why: str, by: str | None = None) -> None:
        """What they asked for goes with them."""
        self._drop_watcher(w)
        self.requests = {k: r for k, r in self.requests.items() if r["token"] != w.token}
        self._record(now, "watch_end", person=w.id, why=why, by=by)

    def _kick_watcher(self, p, w: Watcher, now: float) -> None:
        from poker.table import KICK_WAIT
        self._refuse(w.token, now + KICK_WAIT, count=0)
        self._say(now, f"{w.name} was removed by the host")
        self._end_watching(w, now, "kicked", by=p.id)

    def _watching_off(self, now: float) -> None:
        self.requests = {k: r for k, r in self.requests.items() if not r.get("watch")}
        for w in list(self.watchers.values()):
            self._say(now, f"{w.name} stopped watching")
            self._end_watching(w, now, "off")

    def _watcher_seated(self, token: str, person_id: str, now: float) -> None:
        """This cookie has a seat now, so it no longer watches. If they are connected, they stay so."""
        if w := self.watcher(token):
            if w.id in self.online:
                self.online.add(person_id)
            self._drop_watcher(w)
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
                self._drop_watcher(other)
        self.requests = {k: r if r["token"] != w.token else {**r, "token": token} for k, r in self.requests.items() if r["token"] != token}
        self.declined.pop(token, None)
        # A line from when they had a seat goes on in the new browser too, if they ever sit down again.
        for pid in [g["person"] for g in self.gone if w.token in self._tokens(g)] + [p.id for p in self.people.values() if not p.token and p.was == w.token]:
            self.browsers = {**self.browsers, pid: [*self.browsers.get(pid, []), token][-10:]}
        w.token, w.move = token, None
        self._say(now, f"{w.name} moved to a new device")
        self._record(now, "device", person=w.id, via="link")
        return True

    def _watcher_online(self, w: Watcher, here: bool, now: float) -> None:
        (self.online.add if here else self.online.discard)(w.id)
        w.gone = None if here else now

    # ---- stored

    def _dump_watchers(self) -> list[dict]:
        return [asdict(w) for w in self.watchers.values()]

    def _load_watchers(self, stored: list[dict]) -> None:
        self.watchers = {w["id"]: Watcher(**w) for w in stored}


def _same(a: str, b: str) -> bool:
    from poker.table import same_name
    return same_name(a, b)
