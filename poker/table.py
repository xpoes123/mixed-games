"""One table: people, join requests, seats, stacks, rotation, timers, and the only projection sent to clients.

No I/O and no clock: every entry point takes `now` in epoch seconds. The server calls `tick` when
`next_event` says so, saves `dump()`, then sends each person their own `view_for`.
"""
import hashlib
import hmac
import secrets
import unicodedata
from dataclasses import asdict, dataclass
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from poker.engine import Hand, IllegalAction
from poker.games import READY, Stakes

SEATS = 6
MAX_CHIPS = 10_000_000
MAX_PENDING = 10
MAX_CHAT = 50
MAX_LOG = 60
MAX_HISTORY = 10
MAX_REMEMBERED = 200  # declined and returning visitors
DECLINE_WAIT = 300
KICK_WAIT = 300
HOST_AWAY = 300
RESTART_GRACE = 10
MOVE_SECONDS = 120
ASK_SECONDS = 30
PIN_TRIES = 5
PIN_LOCK = 3600


class Refused(Exception):
    """A fixed error code, safe to send to the person who caused it."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --- messages -------------------------------------------------------------------------------

def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).strip()
    # Rejects control characters and bidi overrides; the joiner is needed by emoji.
    visible = text.replace("\u200d", "")
    if not visible or not visible.isprintable():
        raise ValueError
    return text


def _text(limit: int):
    return Annotated[str, Field(min_length=1, max_length=limit), AfterValidator(_clean)]


def _distinct(items: list) -> list:
    if len(set(items)) != len(items):
        raise ValueError
    return items


def _stakes(raw: dict) -> dict:
    try:
        stakes = asdict(Stakes(**raw))
    except TypeError:
        raise ValueError from None
    if max(stakes.values()) > MAX_CHIPS:
        raise ValueError
    return stakes


Name = _text(20)
Title = _text(40)
Pin = Annotated[str, Field(pattern="^[0-9]{6}$")]
Id = Annotated[str, Field(min_length=1, max_length=32)]
Stack = Annotated[int, Field(ge=1, le=MAX_CHIPS)]
StakesIn = Annotated[dict, Field(max_length=5), AfterValidator(_stakes)]
Games = Annotated[list[Literal[tuple(READY)]], Field(min_length=1, max_length=len(READY)), AfterValidator(_distinct)]
RotateEvery = Annotated[int, Field(ge=1, le=100)]
Positions = Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(max_length=7), AfterValidator(_distinct)]


class Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Empty(Msg):
    pass


class NewTable(Msg):
    title: Title
    name: Name
    stack: Stack
    pin: Pin
    stakes: StakesIn
    games: Games
    rotate_every: RotateEvery = 6


class SeatRequest(Msg):
    name: Name
    stack: Stack
    note: _text(140) | None = None
    pin: Pin | None = None


class PinTakeover(Msg):
    name: Name
    pin: Pin


class MoveTakeover(Msg):
    secret: Annotated[str, Field(max_length=64)]


class Act(Msg):
    hand: Id
    turn: Annotated[int, Field(ge=0, le=100_000)]
    action: Literal["fold", "check", "call", "bet", "raise", "discard", "complete"]
    amount: Annotated[int, Field(ge=0, le=MAX_CHIPS * SEATS)] | None = None
    cards: Positions | None = None


class Show(Msg):
    cards: Annotated[Positions, Field(min_length=1)]


class Chat(Msg):
    text: _text(200)


class MoveAnswer(Msg):
    request: Id
    mine: bool


class Approve(Msg):
    request: Id
    stack: Stack | None = None
    seat: Annotated[int, Field(ge=0, lt=SEATS)] | None = None
    name: Name | None = None
    replaces: Id | None = None


class RequestId(Msg):
    request: Id


class Target(Msg):
    person: Id


class CoHost(Msg):
    person: Id | None


class SetStack(Msg):
    person: Id
    stack: Annotated[int, Field(ge=0, le=MAX_CHIPS)]


class Lock(Msg):
    locked: bool


class Settings(Msg):
    title: Title | None = None
    stakes: StakesIn | None = None
    games: Games | None = None
    rotate_every: RotateEvery | None = None


# Who may send what. `command` is the only way in, and refuses any type missing from here.
#   member: anyone seated   approve: host or co-host   pause: host, or the stand-in while the host is away
COMMANDS: dict[str, tuple[str, type[Msg]]] = {
    "act": ("member", Act),
    "sit_out": ("member", Empty),
    "sit_in": ("member", Empty),
    "leave": ("member", Empty),
    "show": ("member", Show),
    "chat": ("member", Chat),
    "move": ("member", Empty),
    "move_answer": ("member", MoveAnswer),
    "approve": ("approve", Approve),
    "decline": ("approve", RequestId),
    "start": ("pause", Empty),
    "pause": ("pause", Empty),
    "kick": ("host", Target),
    "set_stack": ("host", SetStack),
    "settings": ("host", Settings),
    "transfer": ("host", Target),
    "cohost": ("host", CoHost),
    "lock": ("host", Lock),
    "unlock_pin": ("host", Target),
}


def parse(model: type[Msg], raw: object) -> Msg:
    try:
        return model.model_validate(raw)
    except (ValidationError, RecursionError):
        raise Refused("invalid") from None


# Letters that look alike on screen, applied after accents and case are removed.
_LOOKALIKES = str.maketrans({
    **dict(zip("авеікмнорстухѕјԁԛԝӏгпьё", "abeikmhopctyxsidqwirnbe", strict=True)),
    **dict(zip("αβεικνορτυχωηςσ", "abeiknoptuxwnss", strict=True)),
    **dict(zip("01358$@|!", "oiesbsaii", strict=True)),
    "l": "i", "j": "i", "ı": "i", "ø": "o", "đ": "d", "ł": "i", "æ": "ae", "œ": "oe",
})


def fold_name(name: str) -> str:
    """Two names with the same fold are treated as the same name."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", name).casefold()).translate(_LOOKALIKES)
    text = "".join(c for c in text if c.isalnum()).replace("rn", "m").replace("vv", "w")
    return text or name.casefold()


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def hash_pin(pin: str, salt: str) -> str:
    """Slow on purpose (tens of ms). Call it off the event loop."""
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


# --- the table ------------------------------------------------------------------------------

@dataclass
class Person:
    id: str
    token: str | None  # SHA-256 of the cookie; None once they have left or been kicked mid-hand
    name: str
    seat: int
    stack: int
    joined: int
    bank: float
    pin: list[str] | None = None  # [salt, scrypt]
    pin_tries: int = 0
    pin_locked_until: float = 0
    move: list | None = None  # [SHA-256 of the transfer secret, expires]
    sitting_out: bool = False
    new_stack: int | None = None  # waits for the hand to end


@dataclass(frozen=True)
class Clock:
    turn: float = 30
    bank: float = 60
    bank_refill: float = 5  # per hand
    between_hands: float = 6


class Table:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.people: dict[str, Person] = {}
        self.requests: dict[str, dict] = {}
        self.declined: dict[str, list] = {}  # token -> [times declined, may ask again at]
        self.played: list[str] = []  # tokens that have been seated here
        self.host = ""
        self.cohost: str | None = None
        self.host_away_since: float | None = None
        self.locked = False
        self.status = "waiting"  # waiting | playing | paused
        self.title = ""
        self.stakes: dict = {}
        self.games: list[str] = []
        self.rotate_every = 1
        self.new_settings: dict = {}
        self.game_index = 0
        self.hands_in_game = 0
        self.button = -1
        self.joins = 0
        self.chat: list[dict] = []
        self.log: list[dict] = []
        self.history: list[dict] = []
        self.hand: Hand | None = None
        self.hand_id = ""
        self.dealt: dict[int, str] = {}  # seat -> person id, for the live or last hand
        self.names: dict[int, str] = {}
        self.deadline = 0.0
        self.next_at: float | None = None
        # Memory only, never saved: who is connected, and players' own cards for the short
        # time after a hand in which they may show them.
        self.online: set[str] = set()
        self.own: dict[str, dict] = {}
        self.own_until: float | None = None

    @classmethod
    def create(cls, m: NewTable, pin: list[str], token: str, clock: Clock, now: float) -> "Table":
        t = cls(clock)
        t.title, t.stakes, t.games, t.rotate_every = m.title, m.stakes, m.games, m.rotate_every
        t.host = t._seat(token, m.name, 0, m.stack, pin).id
        t.host_away_since = now
        return t

    # --- who is asking ---

    def person(self, token: str | None) -> Person | None:
        return next((p for p in self.people.values() if token and p.token == token), None)

    def knows(self, token: str) -> bool:
        return bool(self.person(token) or self._request_of(token) or token in self.declined or token in self.played)

    def status_for(self, token: str | None, now: float) -> dict:
        """All that anyone who is not seated ever learns."""
        status = "none"
        if self.person(token):
            status = "member"
        elif token and self._request_of(token):
            status = "pending"
        elif token and self._refused(token, now):
            status = "declined"
        return {"status": status, "title": self.title, "host": self.people[self.host].name}

    def _request_of(self, token: str) -> dict | None:
        return next((r for r in self.requests.values() if r["token"] == token), None)

    def _refused(self, token: str, now: float) -> bool:
        times, until = self.declined.get(token, (0, 0))
        return times >= 2 or now < until

    def request(self, token: str, m: SeatRequest, pin: list[str] | None, now: float) -> None:
        if self.person(token):
            raise Refused("already_member")
        if self._request_of(token):
            return  # a double click
        if self._refused(token, now):
            raise Refused("declined")
        if self.locked or len(self.requests) >= MAX_PENDING:
            raise Refused("closed")
        rid = secrets.token_hex(8)
        # replaces: the seat the host said this person may take back. ask_until: when the old
        # device's time to object runs out, None while it has not been connected.
        self.requests[rid] = {"id": rid, "token": token, "name": m.name, "stack": m.stack, "note": m.note, "pin": pin,
                              "at": now, "replaces": None, "ask_until": None, "refused": False}

    def _allowed(self, p: Person, need: str, now: float) -> bool:
        return (need == "member" or p.id == self.host
                or need == "approve" and p.id == self.cohost
                or need == "pause" and p.id == self._stand_in(now))

    def _stand_in(self, now: float) -> str | None:
        """Longest-seated connected player, once the host has been away long enough and named no co-host."""
        if self.cohost or self.host_away_since is None or now < self.host_away_since + HOST_AWAY:
            return None
        here = [p for p in self.people.values() if p.token and p.id != self.host and p.id in self.online]
        return min(here, key=lambda p: p.joined).id if here else None

    # --- taking a seat back ---

    def pin_attempt(self, name: str, now: float) -> tuple[str, list[str]] | None:
        """Count a guess before it is checked, so parallel guesses cannot share one try.
        None when nothing could match; the caller must do the same work and give the same answer."""
        p = next((p for p in self.people.values() if p.token and fold_name(p.name) == fold_name(name)), None)
        if not p or not p.pin or now < p.pin_locked_until:
            return None
        if p.pin_locked_until:
            p.pin_tries, p.pin_locked_until = 0, 0
        p.pin_tries += 1
        if p.pin_tries >= PIN_TRIES:
            p.pin_locked_until = now + PIN_LOCK
        return p.id, p.pin

    def pin_result(self, person_id: str, pin: list[str], hashed: str, token: str, now: float) -> None:
        p = self.people.get(person_id)
        if not p or not p.token or p.pin != pin or not hmac.compare_digest(hashed, pin[1]):
            raise Refused("not_found")
        p.pin_tries, p.pin_locked_until = 0, 0
        self._give_seat(p, token, now)

    def move_here(self, secret: str, token: str, now: float) -> None:
        hashed = digest(secret)
        for p in self.people.values():
            if p.token and p.move and hmac.compare_digest(p.move[0], hashed) and now < p.move[1]:
                return self._give_seat(p, token, now)
        raise Refused("not_found")

    def _give_seat(self, p: Person, token: str, now: float) -> None:
        """The person stays the same: seat, chips, cards and role. Only the cookie changes, which signs out the old one."""
        self.requests = {k: r for k, r in self.requests.items() if r["token"] != token}
        self.declined.pop(token, None)
        p.token, p.move = token, None
        self._remember(token)
        self._say(now, f"{p.name} moved to a new device")

    def _approved_moves(self, now: float) -> None:
        """Host-approved takeovers. Only ever called between hands, so a wrong approval shows no live cards."""
        for r in list(self.requests.values()):
            if r["replaces"] and (r["ask_until"] is None or now >= r["ask_until"]):
                p = self.people.get(r["replaces"])
                if not p or not p.token:
                    r["replaces"] = r["ask_until"] = None
                    continue
                self.own.pop(p.id, None)
                p.pin = r["pin"] or p.pin
                p.pin_tries, p.pin_locked_until = 0, 0
                self._give_seat(p, r["token"], now)

    # --- commands ---

    def command(self, person_id: str, raw: dict, now: float) -> dict:
        """Returns extra fields for the reply to the sender."""
        p = self.people.get(person_id)
        if not p or not p.token:
            raise Refused("not_found")
        raw = dict(raw)
        kind = raw.pop("type", None)
        if not isinstance(kind, str) or kind not in COMMANDS:
            raise Refused("unknown_type")
        need, model = COMMANDS[kind]
        if not self._allowed(p, need, now):
            raise Refused("forbidden")
        extra = getattr(self, f"_do_{kind}")(p, parse(model, raw), now)
        self._schedule(now)
        return extra or {}

    def _do_act(self, p: Person, m: Act, now: float) -> None:
        if not self.hand or m.hand != self.hand_id or m.turn != self.hand.turn:
            raise Refused("stale")
        if self._actor() is not p:
            raise Refused("not_your_turn")
        try:
            self.hand.act(p.seat, m.action, m.amount, m.cards)
        except IllegalAction:
            raise Refused("illegal") from None
        p.bank = max(0.0, p.bank - max(0.0, now - self.deadline))
        self._advance(now, moved=True)

    def _do_sit_out(self, p: Person, m: Empty, now: float) -> None:
        p.sitting_out = True

    def _do_sit_in(self, p: Person, m: Empty, now: float) -> None:
        p.sitting_out = False

    def _do_leave(self, p: Person, m: Empty, now: float) -> None:
        self._say(now, f"{p.name} left")
        self._remove(p, now)

    def _do_show(self, p: Person, m: Show, now: float) -> None:
        own = self.own.get(p.id)
        if self.hand or not own:
            raise Refused("too_late")
        cards = next(s["cards"] for s in own["players"] if s["seat"] == p.seat)
        if max(m.cards) >= len(cards):
            raise Refused("invalid")
        shown = self.history[-1]["shown"]
        cards = [*shown.get(str(p.seat), []), *(_card(cards[i], own=False) for i in m.cards)]
        # Sorted, because the order of a hand tells which cards were drawn last.
        shown[str(p.seat)] = [c for _, c in sorted({c["card"]: c for c in cards}.items())]

    def _do_chat(self, p: Person, m: Chat, now: float) -> None:
        self.chat = [*self.chat, {"at": _ms(now), "person": p.id, "name": p.name, "text": m.text}][-MAX_CHAT:]

    def _do_move(self, p: Person, m: Empty, now: float) -> dict:
        secret = secrets.token_urlsafe(32)
        p.move = [digest(secret), now + MOVE_SECONDS]
        return {"secret": secret, "expires_at": _ms(now + MOVE_SECONDS)}

    def _do_move_answer(self, p: Person, m: MoveAnswer, now: float) -> None:
        r = self.requests.get(m.request)
        if not r or r["replaces"] != p.id:
            raise Refused("no_request")
        if m.mine:
            r["ask_until"] = now
            if not self.hand:
                self._approved_moves(now)
        else:
            r["replaces"], r["ask_until"], r["refused"] = None, None, True

    def _do_approve(self, p: Person, m: Approve, now: float) -> None:
        r = self.requests.get(m.request)
        if not r:
            raise Refused("no_request")
        if m.replaces is not None:
            old = self._target(m.replaces)
            if p.id != self.host:
                raise Refused("forbidden")  # or a co-host could give themselves an absent player's seat, chips and cards
            r["replaces"], r["refused"] = old.id, False
            r["ask_until"] = now + ASK_SECONDS if old.id in self.online else None
            if not self.hand:
                self._approved_moves(now)
            return
        name = m.name or r["name"]
        if any(fold_name(q.name) == fold_name(name) for q in self.people.values()):
            raise Refused("name_taken")
        taken = {q.seat for q in self.people.values()}
        free = [s for s in range(SEATS) if s not in taken]
        if not free:
            raise Refused("table_full")
        if m.seat is not None and m.seat not in free:
            raise Refused("seat_taken")
        del self.requests[r["id"]]
        self.declined.pop(r["token"], None)
        new = self._seat(r["token"], name, free[0] if m.seat is None else m.seat, m.stack or r["stack"], r["pin"])
        self._say(now, f"{new.name} joined with {new.stack}")

    def _do_decline(self, p: Person, m: RequestId, now: float) -> None:
        r = self.requests.pop(m.request, None)
        if not r:
            raise Refused("no_request")
        self._refuse(r["token"], now + DECLINE_WAIT, count=1)

    def _do_kick(self, p: Person, m: Target, now: float) -> None:
        target = self._target(m.person)
        if target is p:
            raise Refused("invalid")
        self._refuse(target.token, now + KICK_WAIT, count=0)
        self._say(now, f"{target.name} was removed by the host")
        self._remove(target, now)

    def _do_set_stack(self, p: Person, m: SetStack, now: float) -> None:
        target = self._target(m.person)
        if self._in_hand(target):
            target.new_stack = m.stack
        else:
            target.stack = m.stack
        self._say(now, f"Host set {target.name}'s stack to {m.stack}")

    def _do_start(self, p: Person, m: Empty, now: float) -> None:
        if p.id != self.host and self.status != "paused":
            raise Refused("forbidden")  # a stand-in resumes, never starts
        if self.status == "playing":
            return
        if len(self._ready()) < 2:
            raise Refused("need_players")
        self.status = "playing"
        if not self.hand:
            self._deal(now)

    def _do_pause(self, p: Person, m: Empty, now: float) -> None:
        if self.status == "playing":
            self.status = "paused"
            self.next_at = None

    def _do_settings(self, p: Person, m: Settings, now: float) -> None:
        self.new_settings.update({k: v for k, v in m.model_dump().items() if v is not None})
        if not self.hand:
            self._apply_settings()

    def _do_transfer(self, p: Person, m: Target, now: float) -> None:
        self._make_host(self._target(m.person), now)

    def _do_cohost(self, p: Person, m: CoHost, now: float) -> None:
        target = self._target(m.person) if m.person is not None else None
        if target is p:
            raise Refused("invalid")
        self.cohost = target.id if target else None

    def _do_lock(self, p: Person, m: Lock, now: float) -> None:
        self.locked = m.locked

    def _do_unlock_pin(self, p: Person, m: Target, now: float) -> None:
        target = self._target(m.person)
        target.pin_tries, target.pin_locked_until = 0, 0

    # --- people ---

    def _target(self, person_id: str) -> Person:
        p = self.people.get(person_id)
        if not p or not p.token:
            raise Refused("no_person")
        return p

    def _seat(self, token: str, name: str, seat: int, stack: int, pin: list[str] | None) -> Person:
        self.joins += 1
        p = Person(secrets.token_hex(8), token, name, seat, stack, self.joins, self.clock.bank, pin)
        self.people[p.id] = p
        self._remember(token)
        return p

    def _remember(self, token: str) -> None:
        self.played = [*(t for t in self.played if t != token), token][-MAX_REMEMBERED:]

    def _refuse(self, token: str, until: float, count: int) -> None:
        times = self.declined.pop(token, [0, 0])[0] + count
        self.declined[token] = [times, until]
        while len(self.declined) > MAX_REMEMBERED:
            del self.declined[next(iter(self.declined))]

    def _remove(self, p: Person, now: float) -> None:
        in_hand = self._in_hand(p)
        p.token = None
        self.online.discard(p.id)
        self.own.pop(p.id, None)
        if self.cohost == p.id:
            self.cohost = None
        if not in_hand:
            del self.people[p.id]
        left = [q for q in self.people.values() if q.token]
        if p.id == self.host and left:
            self._make_host(min(left, key=lambda q: q.joined), now)
        if in_hand and left:
            self._advance(now, moved=False)

    def _make_host(self, p: Person, now: float) -> None:
        if p.id == self.host:
            return
        self.host = p.id
        if self.cohost == p.id:
            self.cohost = None
        self.host_away_since = None if p.id in self.online else now
        self._say(now, f"{p.name} is now the host")

    @property
    def closed(self) -> bool:
        return not any(p.token for p in self.people.values())

    def set_online(self, person_id: str, here: bool, now: float) -> None:
        if person_id not in self.people or here == (person_id in self.online):
            return
        (self.online.add if here else self.online.discard)(person_id)
        if person_id == self.host:
            self.host_away_since = None if here else now
        for r in self.requests.values():
            if here and r["replaces"] == person_id and r["ask_until"] is None:
                r["ask_until"] = now + ASK_SECONDS

    # --- hands ---

    def _in_hand(self, p: Person) -> bool:
        return self.hand is not None and self.dealt.get(p.seat) == p.id

    def _actor(self) -> Person | None:
        return self.people[self.dealt[self.hand.to_act]] if self.hand else None

    def _ready(self) -> list[Person]:
        return sorted((p for p in self.people.values() if p.token and p.stack > 0 and not p.sitting_out),
                      key=lambda p: p.seat)

    def _schedule(self, now: float) -> None:
        if self.status == "playing" and not self.hand and self.next_at is None and len(self._ready()) >= 2:
            self.next_at = now + self.clock.between_hands

    def _deal(self, now: float) -> None:
        self.next_at = None
        players = self._ready()
        if len(players) < 2:
            return
        self.own, self.own_until = {}, None
        self.button = next((p.seat for p in players if p.seat > self.button), players[0].seat)
        self.dealt = {p.seat: p.id for p in players}
        self.names = {p.seat: p.name for p in players}
        self.hand_id = secrets.token_hex(8)
        self.hand = Hand.new(self.hand_id, self.games[self.game_index], [(p.seat, p.stack) for p in players],
                             self.button, Stakes(**self.stakes))
        self._advance(now, moved=True)

    def _advance(self, now: float, moved: bool) -> None:
        """After anything that may change whose turn it is. People who have gone act at once."""
        while not self.hand.done and not self._actor().token:
            self._auto_act(leaving=True)
            moved = True
        if self.hand.done:
            self._finish(now)
        elif moved:
            self.deadline = now + self.clock.turn

    def _auto_act(self, leaving: bool) -> None:
        legal, seat = self.hand.legal(), self.hand.to_act
        if legal["discard"]:
            self.hand.act(seat, "discard", cards=[])
        elif legal["fold"] and (leaving or not legal["check"]):
            self.hand.act(seat, "fold")
        elif legal["check"]:
            self.hand.act(seat, "check")
        else:  # the stud bring-in can do neither
            self.hand.act(seat, "call")

    def _finish(self, now: float) -> None:
        hand, self.hand = self.hand, None
        for seat, stack in hand.stacks().items():
            self.people[self.dealt[seat]].stack = stack
        self.own = {pid: self._hand_view(hand, seat) for seat, pid in self.dealt.items() if self.people[pid].token}
        self.own_until = now + self.clock.between_hands
        for old in self.history:
            old.pop("seals", None)  # too big to keep for every old hand
            old.pop("log", None)
        self.history = [*self.history, {**self._hand_view(hand, None), "shown": {}}][-MAX_HISTORY:]
        self.hands_in_game += 1
        if self.hands_in_game >= self.rotate_every:
            self.hands_in_game = 0
            self.game_index = (self.game_index + 1) % len(self.games)
        self._between(now)
        self._schedule(now)

    def _between(self, now: float) -> None:
        """Everything that was waiting for the hand to end."""
        for p in list(self.people.values()):
            if not p.token:
                del self.people[p.id]
                continue
            if p.new_stack is not None:
                p.stack, p.new_stack = p.new_stack, None
            p.bank = min(self.clock.bank, p.bank + self.clock.bank_refill)
        self._apply_settings()
        self._approved_moves(now)

    def _apply_settings(self) -> None:
        new, self.new_settings = self.new_settings, {}
        current = self.games[self.game_index]
        for key in ("title", "stakes", "games", "rotate_every"):
            if key in new:
                setattr(self, key, new[key])
        if current in self.games:
            self.game_index = self.games.index(current)
        else:
            self.game_index = self.hands_in_game = 0
        self.hands_in_game = min(self.hands_in_game, self.rotate_every - 1)

    def void_hand(self, now: float) -> None:
        """The rules engine failed. Stacks still hold their pre-hand values, so drop the hand and pause."""
        self.hand = self.next_at = None
        self.status = "paused"
        self._between(now)
        self._say(now, "The hand was cancelled and all bets returned")

    # --- time ---

    def _turn_ends(self) -> float:
        return self.deadline + self._actor().bank

    def next_event(self, now: float) -> float | None:
        times = [self.next_at, self.own_until]
        if self.hand:
            times.append(self._turn_ends())
        else:
            times += [r["ask_until"] for r in self.requests.values() if r["replaces"]]
        if self.host_away_since is not None and self.host_away_since + HOST_AWAY > now:
            times.append(self.host_away_since + HOST_AWAY)
        return min((t for t in times if t is not None), default=None)

    def tick(self, now: float) -> None:
        """Do whatever is due. Safe to call at any time, any number of times."""
        if self.hand and now >= self._turn_ends():
            p = self._actor()
            p.bank = 0
            p.sitting_out = True
            self._say(now, f"{p.name} ran out of time")
            self._auto_act(leaving=False)
            self._advance(now, moved=True)
        if self.own_until is not None and now >= self.own_until:
            self.own, self.own_until = {}, None
        if not self.hand:
            self._approved_moves(now)
        if self.next_at is not None and now >= self.next_at:
            self._deal(now)

    def _say(self, now: float, text: str) -> None:
        self.log = [*self.log, {"at": _ms(now), "text": text}][-MAX_LOG:]

    # --- what each person sees. Every field is named here; nothing is passed through ---

    def view_for(self, person_id: str, now: float) -> dict:
        me = self.people[person_id]
        actor = self._actor()
        hand = None
        if self.hand:
            hand = self._hand_view(self.hand, me.seat if self._in_hand(me) else None)
        elif self.history:
            hand = self.own.get(me.id) or {k: v for k, v in self.history[-1].items() if k != "shown"}
        chips = {s["seat"]: s["stack"] for s in hand["players"]} if self.hand else {}
        view = {
            "type": "state",
            "table": {
                "title": self.title, "status": self.status, "locked": self.locked,
                "host": self.host, "cohost": self.cohost, "stakes": self.stakes, "games": self.games,
                "rotate_every": self.rotate_every, "game": self.games[self.game_index],
                "next_game": self.games[(self.game_index + 1) % len(self.games)],
                "hands_left": self.rotate_every - self.hands_in_game,
            },
            "you": {
                "id": me.id, "seat": me.seat, "sitting_out": me.sitting_out, "has_pin": me.pin is not None,
                "can": [kind for kind, (need, _) in COMMANDS.items() if self._allowed(me, need, now)],
                "move_request": next(
                    ({"request": r["id"], "until": _ms(r["ask_until"])} for r in self.requests.values()
                     if r["replaces"] == me.id and r["ask_until"] and r["ask_until"] > now), None),
            },
            "people": [
                {"id": p.id, "name": p.name, "seat": p.seat, "stack": chips[p.seat] if self._in_hand(p) else p.stack,
                 "sitting_out": p.sitting_out, "connected": p.id in self.online, "left": p.token is None}
                for p in sorted(self.people.values(), key=lambda p: p.seat)],
            "hand": hand,
            "shown": self.history[-1]["shown"] if self.history and not self.hand else {},
            "timer": actor and {"seat": actor.seat, "deadline": _ms(self.deadline),
                                "bank_deadline": _ms(self._turn_ends())},
            "next_hand_at": self.next_at and _ms(self.next_at),
            "chat": self.chat,
            "log": self.log,
            "history": [{k: v for k, v in h.items() if k not in ("seals", "log")} for h in self.history],
        }
        if actor is me:
            view["legal"] = _legal(self.hand.legal())
        if self._allowed(me, "approve", now):
            view["requests"] = [
                {"id": r["id"], "name": r["name"], "note": r["note"], "stack": r["stack"], "at": _ms(r["at"]),
                 "played_before": r["token"] in self.played,
                 "same_name_as": next((p.id for p in self.people.values()
                                       if p.token and fold_name(p.name) == fold_name(r["name"])), None),
                 "replaces": r["replaces"], "refused": r["refused"]}
                for r in self.requests.values()]
        if me.id == self.host:
            view["pin_locked"] = [p.id for p in self.people.values() if now < p.pin_locked_until]
        return view

    def _hand_view(self, hand: Hand, seat: int | None) -> dict:
        v = hand.view(seat)
        return {
            **{k: v[k] for k in ("hand", "game", "name", "button", "turn", "to_act", "done", "street", "pot")},
            "board": [_card(c, own=False) for c in v["board"]],
            "pots": [{"amount": p["amount"], "seats": list(p["seats"])} for p in v["pots"]],
            "players": [
                {**{k: s[k] for k in ("seat", "stack", "bet", "folded", "all_in", "shown", "mucked")},
                 "person": self.dealt[s["seat"]], "name": self.names[s["seat"]], "drew": list(s["drew"]),
                 "cards": [_card(c, own=s["seat"] == seat) for c in s["cards"]]}
                for s in v["players"]],
            "wins": [{k: w[k] for k in ("pot", "half", "seat", "amount", "hand")} for w in v["wins"]],
            "seals": [list(deck) for deck in v["seals"]],
            "log": [{k: e[k] for k in ("type", "seat", "amount", "count", "name", "deck") if k in e} for e in v["log"]],
        }

    # --- storage. SECRET: goes to the store and nowhere else ---

    _SAVED = ("requests", "declined", "played", "host", "cohost", "locked", "status", "title", "stakes", "games",
              "rotate_every", "new_settings", "game_index", "hands_in_game", "button", "joins", "chat", "log",
              "history", "hand_id", "deadline", "next_at")

    def dump(self) -> tuple[dict, dict | None]:
        state = {k: getattr(self, k) for k in self._SAVED}
        state["people"] = [asdict(p) for p in self.people.values()]
        state["dealt"] = [[seat, pid, self.names[seat]] for seat, pid in self.dealt.items()]
        return state, self.hand.dump() if self.hand else None

    @classmethod
    def load(cls, state: dict, hand: dict | None, clock: Clock, now: float) -> "Table":
        t = cls(clock)
        for k in cls._SAVED:
            setattr(t, k, state[k])
        t.people = {p["id"]: Person(**p) for p in state["people"]}
        t.dealt = {seat: pid for seat, pid, _ in state["dealt"]}
        t.names = {seat: name for seat, _, name in state["dealt"]}
        t.hand = Hand.load(hand) if hand else None
        # The clock kept running while we were down, but nobody could act: leave time to reconnect.
        t.deadline = max(t.deadline, now + RESTART_GRACE)
        t.host_away_since = now
        t._schedule(now)
        return t


def _card(c: dict, own: bool) -> dict:
    if c.get("down"):
        return {"down": True}
    card = {k: c[k] for k in ("card", "deck", "i", "salt")}
    return {**card, "visible": c["visible"]} if own else card


def _legal(legal: dict) -> dict:
    r, d = legal["raise"], legal["discard"]
    return {"fold": legal["fold"], "check": legal["check"], "call": legal["call"],
            "raise": r and {k: r[k] for k in ("kind", "min", "max", "pot")}, "discard": d and {"max": d["max"]}}


def _ms(t: float) -> int:
    return int(t * 1000)
