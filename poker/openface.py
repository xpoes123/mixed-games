"""Open-face matches beside the poker game, for two or three: several hands of ofc.py in a row, on a page of their own, out of the bankroll (beside.py).

Somebody asks one or two others, with what a point is worth and the stop loss, and everybody asked sees both before they say yes. Neither changes in a match.
Hands follow each other until somebody leaves, does not answer, or is down by the stop loss or more. The hand in which that happens is paid in full, also what goes
over, even past the player's own limit. What is held is the stop loss and what has been won since, less what has been lost: with the ledger line it always comes to
the same, so nothing won in a match is out of it before it ends.

A point is worth so little that the worst that can be lost is a number like any other: (stop + WORST) points are at most MOST chips.

The poker game waits for nobody here, and nobody here for the poker game. A hand is stored as it is dealt and set, like the one on the table: with its deck, so the
state is SECRET. Nothing here may put a card in an exception message or a log.
"""
import copy
import secrets
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from poker.ofc import MAX_PLAYERS, MOST, PAUSE, ROUNDS, Deal, Where, show_time
from poker.engine import IllegalAction

STOP = 100  # in points, what is offered at first
IN_CHIPS = False  # True: the stop loss is said in chips, whatever a point is worth. This and `floor` are all that would change for the server
EACH = 3 + 3 + 22 + 50 + 25  # the most points one hand can cost against one other player: the rows, all three of them, and the royalties front, middle and back
WORST = EACH * (MAX_PLAYERS - 1)

ANSWER = 120.0  # seconds to say yes to a challenge
AGAIN = 300.0  # after a no, before the same person may ask the same one again
TOOK_BACK = 60.0  # after a challenge was withdrawn
SLOW = 10.0  # to set cards, for who let the clock do it the last time
KEPT = 1800.0  # how long a match that is over stays to be looked at

Point = Annotated[int, Field(ge=1, le=MOST)]
Stop = Annotated[int, Field(ge=10, le=1000)]
Id = Annotated[str, Field(min_length=1, max_length=32)]


def floor(stop: int, point: int) -> int:
    """The stop loss in chips."""
    return stop if IN_CHIPS else stop * point


def fits(stop: int, point: int) -> bool:
    return floor(stop, point) + WORST * point <= MOST


class Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FaceTerms(Msg):
    point: Point
    stop: Stop = STOP
    jokers: bool = False


class FaceAsk(Msg):
    """A challenge, with terms. Or, with `match`, the wish to join one that runs, which has its terms already."""
    to: Annotated[list[Id], Field(max_length=MAX_PLAYERS - 1)] = []
    terms: FaceTerms | None = None
    match: Id | None = None


class FaceAnswer(Msg):
    ask: Id
    ok: bool


class FaceCancel(Msg):
    ask: Id


class FaceSet(Msg):
    match: Id
    hand: Id
    round: Annotated[int, Field(ge=0, le=ROUNDS)]  # 0 in Fantasyland
    front: Where
    middle: Where
    back: Where


class FaceLeave(Msg):
    match: Id
    on: bool  # after this hand, or at once between two. False: stay after all


# All that can be done at a table that has nothing but matches, see Table.only.
ONLY = {"openface_ask", "openface_answer", "openface_cancel", "openface_set", "openface_leave", "leave", "watch", "chat", "emote", "move", "move_answer", "set_pin", "bankroll",
        "approve", "decline", "kick", "transfer", "cohost", "lock", "finish", "close", "paid", "unpaid", "unlock_pin", "merge", "unmerge", "take_host"}


def _ms(t: float) -> int:
    return int(t * 1000)


class FaceTable:
    """The part of Table that runs them. `openface_game` is never changed in place, see `_face`."""

    def _openfacing(self) -> None:
        self.openface = True  # the host's switch
        self.only: dict | None = None  # FaceTerms of a table without a poker game: no hand is ever dealt there and nobody has a stack
        # {"asks": [{"id", "by", "to": [person], "yes": [person], "terms", "match": to join or None, "until"}], "no": {"by>to": until when they may not ask},
        #  "matches": [{"id", "terms", "people": [person] in the order of the deal, "names", "points", "net", "fantasy": {person: cards}, "number": hands so far, "button": place in `people`,
        #    "deal": Deal.dump() or None between hands, "until": {person who is waited for: when}, "acted": who has set cards in this hand, "slow": who let the clock do it,
        #    "leaving", "joining", "last": the last hand as everybody saw it, "next": when the next is dealt, "over": None or {"why", "by", "at"}}]}
        self.openface_game: dict | None = None

    @property
    def openface_now(self) -> bool:
        g = self.openface_game
        return bool(g and (g["asks"] or any(not m["over"] for m in g["matches"])))

    @property
    def openface_on(self) -> bool:
        """May they be used? A hand that runs when the host turns them off is finished."""
        return self._face_open or self.openface_now

    @property
    def _face_open(self) -> bool:
        return bool(self.only or self.openface and not self.practice)  # with bots only where there is nothing else

    def _shut(self, kind: str) -> bool:
        return bool(self.only) and kind not in ONLY or kind == "close" and not self._may_close

    # ---- the state

    def _face(self) -> dict:
        """A copy to change, and to put back when all went well."""
        return copy.deepcopy(self.openface_game) or {"asks": [], "no": {}, "matches": []}

    def _face_match(self, g: dict, match: str) -> dict:
        m = next((m for m in g["matches"] if m["id"] == match and not m["over"]), None)
        if not m:
            raise self.no("stale")
        return m

    def _face_of(self, pid: str, g: dict | None = None) -> dict | None:
        """The match they play in or are about to."""
        g = g or self.openface_game
        return g and next((m for m in g["matches"] if not m["over"] and pid in (*m["people"], *m["joining"])), None)

    def _here(self, pid: str) -> bool:
        return pid in self.people and bool(self.people[pid].token)

    # ---- money

    def _openface_held(self, p) -> int:
        g = self.openface_game
        if not g:
            return 0
        held = sum(floor(a["terms"]["stop"], a["terms"]["point"]) for a in g["asks"] if p.id in (a["by"], *a["yes"]))
        if m := self._face_of(p.id):
            held += max(0, floor(m["terms"]["stop"], m["terms"]["point"]) + m["net"].get(p.id, 0))
        return held

    def _face_covers(self, p, terms: dict) -> None:
        """Only they are told that their limit does not reach that far."""
        if floor(terms["stop"], terms["point"]) > self._purse(p):
            raise self.no("own_limit")

    # ---- asking

    def _do_openface_ask(self, p, m: FaceAsk, now: float) -> None:
        if not self._face_open or self.done:
            raise self.no("illegal")
        g = self._face()
        if self._face_of(p.id, g) or any(a["by"] == p.id for a in g["asks"]):
            raise self.no("face_busy")
        if (m.match is None) == (m.terms is None) or bool(m.to) == bool(m.match):
            raise self.no("invalid")
        if m.match:
            x = self._face_match(g, m.match)
            to, terms = [q for q in x["people"] if q not in x["leaving"]], x["terms"]
            if len(x["people"]) + len(x["joining"]) >= MAX_PLAYERS or len(to) < 2:
                raise self.no("illegal")
        else:
            to, terms = m.to, m.terms.model_dump()
            if len(set(to)) != len(to) or p.id in to or any(not self._here(q) for q in to):
                raise self.no("invalid")
            if any(self._face_of(q, g) for q in to):
                raise self.no("face_taken")
            if not fits(terms["stop"], terms["point"]):
                raise self.no("illegal")
        if any(now < g["no"].get(f"{p.id}>{q}", 0) for q in to):
            raise self.no("face_wait")
        self._face_covers(p, terms)
        g["no"] = {k: t for k, t in g["no"].items() if now < t}
        g["asks"].append({"id": secrets.token_hex(8), "by": p.id, "to": to, "yes": [], "terms": terms, "match": m.match, "until": now + ANSWER})
        self._face_keep(g)
        self._record(now, "openface_ask", person=p.id, to=to, **terms, match=m.match)

    def _face_keep(self, g: dict) -> None:
        room = {m["id"]: set(m["people"]) for m in g["matches"] if not m["over"] and len(m["people"]) + len(m["joining"]) < MAX_PLAYERS}
        g["asks"] = [a for a in g["asks"] if not a["match"] or set(a["to"]) <= room.get(a["match"], set())]  # who asked to join a match that is over or full
        self.openface_game = g
        self._beside_purses()

    def _face_refused(self, g: dict, a: dict, until: float) -> None:
        g["asks"].remove(a)
        g["no"].update({f"{a['by']}>{q}": until for q in a["to"] if q not in a["yes"] and q not in self.bots})

    def _face_ask_of(self, g: dict, ask: str) -> dict:
        a = next((a for a in g["asks"] if a["id"] == ask), None)
        if not a:
            raise self.no("stale")
        return a

    def _do_openface_cancel(self, p, m: FaceCancel, now: float) -> None:
        g = self._face()
        a = self._face_ask_of(g, m.ask)
        if a["by"] != p.id:
            raise self.no("stale")
        self._face_refused(g, a, now + TOOK_BACK)
        self._face_keep(g)

    def _do_openface_answer(self, p, m: FaceAnswer, now: float) -> None:
        g = self._face()
        a = self._face_ask_of(g, m.ask)
        if p.id not in a["to"] or p.id in a["yes"]:
            raise self.no("stale")
        if not m.ok:
            self._face_refused(g, a, now + AGAIN)
            return self._face_keep(g)
        if self.done or not self._face_open:
            raise self.no("illegal")
        if not a["match"]:
            if self._face_of(p.id, g):
                raise self.no("face_busy")
            self._face_covers(p, a["terms"])
        a["yes"].append(p.id)
        if len(a["yes"]) == len(a["to"]):
            g["asks"].remove(a)
            if a["match"]:
                self._face_joins(g, a, now)
            else:
                self._face_begins(g, a, now)
        self._face_keep(g)

    def _face_free(self, g: dict, people: list[str]) -> None:
        """They play now: what they asked, and what was asked of them for another match, is off."""
        g["asks"] = [a for a in g["asks"] if a["match"] and a["by"] not in people or not {a["by"], *a["to"]} & set(people)]

    def _face_begins(self, g: dict, a: dict, now: float) -> None:
        people = [a["by"], *a["to"]]
        self._face_free(g, people)
        g["matches"] = [m for m in g["matches"] if not m["over"] or now < m["over"]["at"] + KEPT and not set(people) & set(m["people"])]
        m = {"id": secrets.token_hex(8), "terms": a["terms"], "people": people, "names": {q: self.people[q].name for q in people}, "points": dict.fromkeys(people, 0), "net": dict.fromkeys(people, 0),
             "fantasy": {}, "number": 0, "button": secrets.randbelow(len(people)), "deal": None, "until": {}, "acted": [], "slow": [], "leaving": [], "joining": [], "last": None, "next": None, "over": None}
        g["matches"].append(m)
        self._record(now, "openface_start", match=m["id"], who=people, **a["terms"])
        self._say(now, f"{' and '.join(m['names'].values()) if len(people) == 2 else ', '.join(m['names'].values())} play open-face beside the game, ¤ a point", a["terms"]["point"])
        self._face_deal(m, now)

    def _face_practice(self, now: float) -> None:
        """The person at a practice table is there: the first match begins, without asking."""
        g = self._face()
        self._face_begins(g, {"by": self.host, "to": list(self.bots), "terms": self.only}, now)
        self._face_keep(g)

    def _face_joins(self, g: dict, a: dict, now: float) -> None:
        m, p = self._face_match(g, a["match"]), self.people[a["by"]]
        self._face_free(g, [p.id])
        m["joining"].append(p.id)
        m["names"][p.id], m["points"][p.id], m["net"][p.id] = p.name, 0, 0
        self._record(now, "openface_join", match=m["id"], person=p.id)
        self._say(now, f"{p.name} joins the open-face match after this hand")

    # ---- a hand

    def _face_deal(self, m: dict, now: float) -> None:
        for pid in m["joining"]:
            m["people"].append(pid)
        n, t = len(m["people"]), m["terms"]
        m["button"], m["joining"] = (m["button"] + 1) % n, []
        # A stack that nothing can use up: whoever loses pays it all
        d = Deal.new(secrets.token_hex(8), [(i, WORST * t["point"]) for i in range(n)], m["button"], t["point"], t["jokers"], {i: m["fantasy"][pid] for i, pid in enumerate(m["people"]) if pid in m["fantasy"]})
        m.update(number=m["number"] + 1, next=None, last=None, acted=[], until={})
        self._record(now, "openface_deal", match=m["id"], number=m["number"], hand=d.id, button=m["people"][m["button"]], who=list(m["people"]),
                     fantasy=[{"person": pid, "cards": k} for pid, k in m["fantasy"].items()])
        self._face_go_on(m, d, now + PAUSE)

    def _face_put(self, m: dict, d: Deal, seat: int, rows: list[list[int]], by: str, now: float) -> None:
        pid, number = m["people"][seat], d.round_of(seat)
        try:
            d.set(seat, rows)
        except IllegalAction:
            raise self.no("illegal") from None
        m["until"].pop(pid, None)
        if by == "player":
            m["acted"] = [*{*m["acted"], pid}]
        m["slow"] = [q for q in m["slow"] if q != pid] + [pid] * (by == "clock")
        if number:  # of Fantasyland only that it was dealt, or the time would say when it was set
            self._record(now, "openface_set", match=m["id"], number=m["number"], person=pid, round=number, by=by)

    def _face_auto(self, m: dict, d: Deal, seat: int, by: str, now: float) -> None:
        """Out of time, or gone: as a bot would, and without a foul if there is a way."""
        from poker.ofcplay import choose
        self._face_put(m, d, seat, choose(d.rows(seat), d.codes(d.boards[seat]["hand"]), d.seen_by(seat), d.jokers, tries=6), by, now)

    def _face_go_on(self, m: dict, d: Deal, now: float) -> None:
        """Sets for who has gone, and gives everybody who is waited for their time."""
        while not d.done:
            waits = [d.to_act] if d.to_act is not None else list(d.to_pass)
            gone = next((s for s in waits if not self._here(m["people"][s])), None)
            if gone is None:
                more = 0 if d.to_act is not None else self.clock.fantasy
                m["until"] = {pid: m["until"].get(pid) or now + (SLOW if pid in m["slow"] else self.clock.match + more) for pid in (m["people"][s] for s in waits)}
                break
            self._face_auto(m, d, gone, "left", now)
        m["deal"] = d.dump()
        if d.done:
            self._face_paid(m, d, now)

    def _do_openface_set(self, p, m: FaceSet, now: float) -> None:
        g = self._face()
        x = self._face_match(g, m.match)
        if not x["deal"] or p.id not in x["people"]:
            raise self.no("stale")
        d, seat = Deal.load(x["deal"]), x["people"].index(p.id)
        if m.hand != d.id or m.round != d.round_of(seat):
            raise self.no("stale")
        if m.round and d.to_act != seat:
            raise self.no("not_your_turn")
        self._face_put(x, d, seat, [m.front, m.middle, m.back], "player", now)
        self._face_go_on(x, d, now)
        self._face_keep(g)

    def _face_paid(self, m: dict, d: Deal, now: float) -> None:
        """The hand is over: it is paid, whatever it cost, and then it is seen who plays on."""
        points, t = {m["people"][s]: n for s, n in d.points().items()}, m["terms"]
        nets = {pid: n * t["point"] for pid, n in points.items()}
        self._beside_pay("openface", nets)
        for pid in points:
            m["points"][pid] += points[pid]
            m["net"][pid] += nets[pid]
        m["fantasy"] = {m["people"][s]: n for s in d.players if (n := d.fantasy_next(s))}
        m["last"], m["deal"], m["until"] = self._face_named(m, d.view()), None, {}
        self._record(now, "openface_end", match=m["id"], number=m["number"], hand=d.id, point=t["point"], players=[{"person": pid, "points": n, "net": nets[pid]} for pid, n in points.items()])
        m["next"] = now + self.clock.between_hands * (show_time(m["last"]) + 4.5) / 6
        down = next((pid for pid in m["people"] if m["net"][pid] <= -floor(t["stop"], t["point"])), None)
        asleep = next((pid for pid in m["people"] if self._here(pid) and pid not in m["acted"] and pid not in m["leaving"]), None)
        if down:
            return self._face_over(m, "stop", down, now)
        if self.done or not self._face_open:
            return self._face_over(m, "done" if self.done else "off", None, now)
        for pid in [asleep] if asleep else []:
            self._face_out(m, pid, "away", now)
        for pid in list(m["people"]):
            if not m["over"] and (pid in m["leaving"] or not self._here(pid)):
                self._face_out(m, pid, "left", now)

    def _face_out(self, m: dict, pid: str, why: str, now: float) -> None:
        """They stop, between two hands. The others play on if there are two of them, or somebody is about to join. Bots do not play on by themselves."""
        if self.practice or len(m["people"]) + len(m["joining"]) <= 2:
            return self._face_over(m, why, pid, now)
        if pid in m["joining"]:
            m["joining"].remove(pid)
        else:
            i = m["people"].index(pid)
            m["people"].remove(pid)
            m["button"] -= i <= m["button"]  # the next to the left is next
            m["button"] %= max(1, len(m["people"]))
        m["leaving"] = [q for q in m["leaving"] if q != pid]
        m["fantasy"].pop(pid, None)
        self._record(now, "openface_out", match=m["id"], person=pid, why=why)
        self._say(now, f"{m['names'][pid]} is out of the open-face match: {self._signed(m['net'][pid])}", *([abs(n)] if (n := m["net"][pid]) else []))

    @staticmethod
    def _signed(n: int) -> str:
        return "+¤" if n > 0 else "\u2212¤" if n else "even"

    def _face_over(self, m: dict, why: str, by: str | None, now: float) -> None:
        m.update(over={"why": why, "by": by, "at": now}, deal=None, until={}, next=None, joining=[], leaving=[], fantasy={})
        self._record(now, "openface_over", match=m["id"], why=why, by=by, players=[{"person": pid, "net": m["net"][pid]} for pid in m["people"]])
        nets = [(m["names"][pid], m["net"][pid]) for pid in m["people"]]
        self._say(now, "The open-face match is over: " + ", ".join(f"{name} {self._signed(n)}" for name, n in nets), *(abs(n) for _, n in nets if n))

    def _do_openface_leave(self, p, m: FaceLeave, now: float) -> None:
        g = self._face()
        x = self._face_match(g, m.match)
        if p.id not in (*x["people"], *x["joining"]):
            raise self.no("stale")
        x["leaving"] = [q for q in x["leaving"] if q != p.id] + [p.id] * (m.on and p.id in x["people"])
        if m.on and (x["deal"] is None or p.id in x["joining"]):
            self._face_out(x, p.id, "left", now)
        self._face_keep(g)

    # ---- time

    def _openface_due(self) -> float | None:
        g = self.openface_game
        return g and min((*(a["until"] for a in g["asks"]), *(t for m in g["matches"] if not m["over"] for t in (*m["until"].values(), m["next"]) if t is not None)), default=None)

    def _openface_step(self, now: float) -> None:
        g = self._face()
        for a in [a for a in g["asks"] if now >= a["until"]]:
            self._face_refused(g, a, now + AGAIN)
        for m in g["matches"]:
            if m["over"]:
                continue
            if m["next"] is not None and now >= m["next"]:
                self._face_deal(m, now)
            elif late := [pid for pid, t in m["until"].items() if now >= t]:
                d = Deal.load(m["deal"])
                for pid in late:
                    self._face_auto(m, d, m["people"].index(pid), "clock", now)
                self._face_go_on(m, d, now)
        self._face_keep(g)

    def _openface_wake(self, until: float) -> None:
        if not self.openface_now:
            return
        g = self._face()
        for a in g["asks"]:
            a["until"] = max(a["until"], until)
        for m in g["matches"]:
            m["until"] = {pid: max(t, until) for pid, t in m["until"].items()}
            m["next"] = m["next"] and max(m["next"], until)
        self.openface_game = g

    # ---- people who go, and the end

    def _openface_leaves(self, p, now: float) -> None:
        """The hand that runs is set for them and counts: leaving must not be cheaper than losing."""
        if not self.openface_now:
            return
        g = self._face()
        g["asks"] = [a for a in g["asks"] if p.id not in (a["by"], *a["to"])]
        if m := self._face_of(p.id, g):
            if m["deal"] and p.id in m["people"]:
                self._face_go_on(m, Deal.load(m["deal"]), now)
            else:
                self._face_out(m, p.id, "left", now)
        self._face_keep(g)

    def _openface_follow(self, old: str, new: str) -> None:
        if not self.openface_game:
            return
        g, name = self._face(), lambda pid: new if pid == old else pid
        g["asks"] = [a for a in g["asks"] if old not in (a["by"], *a["to"])]
        for m in g["matches"]:
            if old in m["points"] and new in m["points"]:  # one line for two who play each other
                if not m["over"]:
                    m.update(over={"why": "fault", "by": None, "at": 0}, deal=None, until={}, next=None, joining=[], leaving=[], fantasy={})
                continue
            for k in ("people", "acted", "slow", "leaving", "joining"):
                m[k] = [name(pid) for pid in m[k]]
            for k in ("names", "points", "net", "fantasy", "until"):
                m[k] = {name(pid): x for pid, x in m[k].items()}
            for x in m["last"]["players"] if m["last"] else ():
                x["person"] = name(x["person"])
            if m["over"]:
                m["over"]["by"] = name(m["over"]["by"])
        self._face_keep(g)

    def _face_finishes(self, now: float) -> bool:
        """The host ends the game or turns this off. Between two hands a match is over at once. A hand that runs is played: nobody gets out of it like that. True while one is."""
        if not self.openface_now:
            return False
        g = self._face()
        g["asks"] = []
        for m in g["matches"]:
            if not m["over"] and m["deal"] is None:
                self._face_over(m, "done" if self.done else "off", None, now)
        self._face_keep(g)
        return self.openface_now

    def _openface_end(self, now: float, why: str) -> None:
        """At once. A hand that runs counts for nothing."""
        if not self.openface_now:
            return
        g = self._face()
        g["asks"] = []
        for m in g["matches"]:
            if not m["over"]:
                self._face_over(m, why, None, now)
        self._face_keep(g)

    # ---- what people see

    def _face_named(self, m: dict, v: dict) -> dict:
        for p in v["players"]:
            pid = m["people"][p["seat"]]
            p.update(person=pid, name=m["names"][pid])
            p.pop("stack")  # made up, see _face_deal
        return v

    def _openface_view(self, me) -> dict | None:
        """All matches, for everybody at the table and who watches it: the open cards, as Deal.view gives them. `me` alone also gets the cards that are theirs to set.
        Every field is named here."""
        g = self.openface_game
        if not g or not g["matches"]:
            return None
        out = []
        for m in g["matches"]:
            mine = m["people"].index(me.id) if me and me.id in m["people"] else None
            hand = self._face_named(m, Deal.load(m["deal"]).view(mine)) if m["deal"] else m["last"]
            out.append({
                "match": m["id"], **m["terms"], "number": m["number"], "hand": hand, "running": m["deal"] is not None,
                "people": [{"person": pid, "name": m["names"][pid], "points": m["points"][pid], "net": m["net"][pid], "fantasy": m["fantasy"].get(pid, 0), "leaving": pid in m["leaving"]} for pid in m["people"]],
                "joining": [{"person": pid, "name": m["names"][pid]} for pid in m["joining"]],
                "waiting": [{"person": pid, "deadline": _ms(t)} for pid, t in m["until"].items()],
                "next": m["next"] and _ms(m["next"]), "over": m["over"] and {"why": m["over"]["why"], "by": m["over"]["by"]},
            })
        return {"matches": out}

    def _openface_own(self, p, now: float) -> dict | None:
        """For them alone. `asks`: what they are asked. `sent`: what they asked. `wait`: whom they may not ask yet. `left`: what their limit leaves, None without one."""
        if not self.openface_on:
            return None
        g, m = self.openface_game or {"asks": [], "no": {}, "matches": []}, self._face_of(p.id)
        purse = self._purse(p)

        def ask(a: dict) -> dict:
            name = lambda pid: {"person": pid, "name": self.people[pid].name}  # noqa: E731
            return {"ask": a["id"], "by": name(a["by"]), "to": [name(q) for q in a["to"]], "yes": list(a["yes"]), **a["terms"], "match": a["match"], "until": _ms(a["until"])}
        return {
            "open": self._face_open and not self.done, "match": m and m["id"], "turn": bool(m) and p.id in m["until"],
            "asks": [ask(a) for a in g["asks"] if p.id in a["to"] and p.id not in a["yes"]], "sent": next((ask(a) for a in g["asks"] if p.id == a["by"]), None),
            "wait": [{"person": k.split(">")[1], "until": _ms(t)} for k, t in g["no"].items() if k.startswith(f"{p.id}>") and now < t],
            "left": purse if p.limit else None, "usual": self.only or {"point": max(1, self.stakes["big_blind"] // 2), "stop": STOP, "jokers": False}, "worst": [EACH, WORST],
        }
