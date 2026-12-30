"""One table: people, join requests, seats, stacks, rotation, timers, and the only projection sent to clients.

No I/O and no clock: every entry point takes `now` in epoch seconds. The server calls `tick` when
`next_event` says so, saves `dump()`, then sends each person their own `view_for`.
"""
import hashlib
import hmac
import math
import secrets
import unicodedata
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from fractions import Fraction
from functools import lru_cache
from typing import Annotated, Any, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator

from poker.beside import BesideTable
from poker.buying import BuyTable
from poker.craps import CrapsBet, CrapsBets, CrapsClose, CrapsOn, CrapsOpen, CrapsRoll, CrapsTable
from poker.done import AFTER, WATCH_AFTER, DoneTable, Finish
from poker.payments import Paid, PaymentsTable, Unpaid
from poker.redblack import RedBlack, RedBlackKeep, RedBlackTable
from poker.evening import EveningTable, LastRound, Leaving
from poker.engine import CARDS, Hand, IllegalAction
from poker.games import AUCTIONS, DICE, RANDOM, READY, Stakes, can_straddle, draw_game, game as game_of, name_of, playable, since_teams
from poker.hands import halves, hand_type
from poker.house import GAMES as HOUSE_GAMES, HouseTable, Round, cover as house_cover, WAITS
from poker.ofc import MAX_PLAYERS as FACE_PLAYERS, Deal, OfcOpen, OfcSet, OfcTable, OfcWhen
from poker.openface import FaceAnswer, FaceAsk, FaceCancel, FaceLeave, FaceSet, FaceTable, FaceTerms
from poker.menu import Build, Docket, Like, MenuTable, Name as MixName
from poker.taste import TasteTable
from poker.teams import TeamHand, hand_class
from poker.recipes import LONGEST, NOW_NAMED
from poker.peel import BIG_POT, PAUSE, PeelTable, peels
from poker.waitlist import Wait, WaitTable
from poker.watch import Watcher, WatchTable

SEATS = 6
AUTO_SQUIDS = 2  # so many more than players: by the hands of bots a round is then 5 to 10 hands, and one or two pay at up to six players
TOLD = ("side", "side_amount", "squids", "bounty_card", "hot_streak", "red_black", "red_black_amount", "rake", "rake_cap", "bomb", "bomb_dice", "double", "house", "ofc", "straddle", "flips", "stakes")  # settings of which everybody is told when they change
NEWS_SECONDS = 20
MAX_CHIPS = 10_000_000
MOST_OWN = 40  # games on a table's list that somebody put together
MAX_PENDING = 10
MAX_CHAT = 50
MAX_LOG = 60
MAX_HISTORY = 10
MAX_REMEMBERED = 200  # declined and returning visitors
MAX_EVENTS = 2000  # game log events waiting to be written; more pile up only while the log cannot be written
MAX_GONE = 100  # ledger lines of people who left; older ones are added together
DECLINE_WAIT = 300
NO_CHIPS = 60  # so long the page of whoever asked for chips knows of the host's no
DECLINED_AGAIN = 1800  # from the second no on, until somebody lets them in
KICK_WAIT = 300
BACK_SECONDS = 12 * 3600  # "tonight": so long somebody who got up by themselves gets a seat back without asking
HOST_AWAY = 300
HOST_GONE = 24 * 3600  # after this long without the host somebody else may take over. Not before: the host stays host until they give it away
RESTART_GRACE = 10
MOVE_SECONDS = 120
ASK_SECONDS = 30
PAY = 2.6  # how long the page says each payment of a side game
PAY_SQUIDS = .5  # and more for everybody who is paid for squids: static/sides.js counts them out one after the other
# After the end of a hand has been shown, before the next deal: a small pot, a usual one, a big one, see _size. Of it .3 is for the way to
# the browser and its timers, and static/table.js hurries to keep 1.2 of it free.
REST = (1.6, 2.1, 4.5)
LONG = 14  # the longer rest after a big pot does not stretch the wait past this: a runout that takes long is breath enough
FLIPS = 3  # in a row, that players may have without the host: one and "Flip again" twice. Enough to get even or not, and never as many as the hands of an orbit, so the evening stays a poker game
READ = 2.5  # after the end of a hand the game is asked for this much later, so that the result can be read: READ in static/choose.js
SEE = 3  # cards that somebody shows after the hand, or a rabbit hunt, are seen for this long at least
BOMB_IN, BOARDS_IN = 5, 4  # with everything drawn, one hand in so many is a bomb pot, and one in so many has two boards if the game can. The page says so
TURNED = .72  # a peeled river turns over large and then takes its place: so much longer than one that is just dealt
DRAW = 1.2  # a random game is drawn this long before the deal, if the end of the hand before leaves that much. static/choose.js runs the names by
DIE = 2.0  # Crayfish: how long the browser takes to throw one and turn the card over
RUNOUT = {"flop": 1.39, "turn": 2.0, "river": 2.7, "corners": 2.04, "edges": 3.04, "centre": 3.2, "sides": 3.6, "middle": 4.2}  # how long the browser takes over each when nobody can bet any more
SHUFFLE = 1.6  # how long the browser stops to say that discards are shuffled back in
PIN_TRIES = 5
ROUNDS = {"stand": "stand-up", "squid": "squid"}
ROUND_KEYS = ("side", "side_amount", "squids")  # the settings a round is played for
PIN_LOCK = 3600


class Refused(Exception):
    """A fixed error code, safe to send to the person who caused it."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --- messages -------------------------------------------------------------------------------

def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).strip()
    # Rejects control characters and bidi overrides; the joiner and the emoji style mark are needed by emoji.
    visible = text.replace("\u200d", "").replace("\ufe0f", "")
    if not visible or not visible.isprintable() or _BLANK & set(visible):
        raise ValueError
    return text


_BLANK = set("\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2800\u3164\uffa0")  # printable by Unicode's word, but draw nothing
# The scripts a name may be written in, by the first word of Unicode's character names. One per name; Japanese counts as one.
_SCRIPTS = {**{w: w for w in ("LATIN", "GREEK", "CYRILLIC", "HEBREW", "ARABIC", "DEVANAGARI", "THAI", "HANGUL")},
            **dict.fromkeys(("CJK", "HIRAGANA", "KATAKANA", "KATAKANA-HIRAGANA", "IDEOGRAPHIC", "BOPOMOFO"), "HAN")}
_KAZAKH_TATAR_UKRAINIAN = set("ґғҗқңүұһәө")


def _script(c: str) -> str | None:
    """The script of a letter or mark, or None for one that belongs in no ordinary name."""
    script = _SCRIPTS.get(unicodedata.name(c, "").split(" ")[0])
    low = c.lower()
    if (script == "LATIN" and low > "\u017f" or script == "GREEK" and not "α" <= low <= "ω"
            or script == "CYRILLIC" and not "а" <= low <= "џ" and low not in _KAZAKH_TATAR_UKRAINIAN):
        return None  # phonetic, historic and dialect letters: nearly all of the look-alikes
    return script


def _emoji(c: str) -> bool:
    return any(a <= c <= b for a, b in (("\u2600", "\u2757"), ("\u2763", "\u27bf"), ("\U0001f1e6", "\U0001f1ff"), ("\U0001f300", "\U0001faff")))


def _name(text: str) -> str:
    """Letters of one script, ASCII, common accents and emoji. So nobody can build a seated name from foreign letters."""
    scripts = set()
    for c in unicodedata.normalize("NFKD", text):
        if c.isascii() and not c.isalpha() or c in "\u200d\ufe0f‘’ʻʼ–—·" or _emoji(c) or "\u0300" <= c <= "\u036f" or c in "\u3099\u309a":
            continue
        script = _script(c) if unicodedata.category(c)[0] in "LM" else None
        if not script:
            raise ValueError
        scripts.add(script)
    if len(scripts) > 1:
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


def _game(key: str) -> str:
    """A game with a name, or the one key of a recipe whose parts go together. No page is believed: poker/recipes.py reads it."""
    if not playable(key):
        raise ValueError
    return key


def _own_games(names: dict) -> dict:
    if set(names) & set(READY):
        raise ValueError
    return names


Name = Annotated[_text(20), AfterValidator(_name)]
Title = _text(40)
Pin = Annotated[str, Field(pattern="^[0-9]{6}$")]
Id = Annotated[str, Field(min_length=1, max_length=32)]
Stack = Annotated[int, Field(ge=1, le=MAX_CHIPS)]
StakesIn = Annotated[dict, Field(max_length=5), AfterValidator(_stakes)]
Game = Annotated[str, Field(max_length=LONGEST), AfterValidator(_game)]
GameOrRandom = Literal[RANDOM] | Game
Games = Annotated[list[Game], Field(min_length=1, max_length=len(READY) + MOST_OWN), AfterValidator(_distinct)]
GameNames = Annotated[dict[Game, _text(24)], Field(max_length=MOST_OWN), AfterValidator(_own_games)]  # what people call the games they put together
RotateEvery = Annotated[int, Field(ge=1, le=100)]
RunTwice = Literal["ask", "off"]
PeelSetting = Literal["off", "big", "any"]  # "big": only pots of peel.BIG_POT big blinds or more
Roll = Literal["ask", "off"]  # "ask" means on. Nobody is asked any more, but stored tables have the word
Choice = Literal["off", "random", "hand", "orbit"]  # who picks the game: the table's order, chance, or dealer's choice before every hand or once around
Draw = Literal["game", "all", "bombs", "double_bombs"]  # what chance decides with `choice` "random": the game alone, bombs and boards too, or the game of what is always a bomb
ActSeconds = Annotated[int, Field(ge=5, le=600)] | None  # None: no limit
BankSeconds = Annotated[int, Field(ge=0, le=600)]
PickSeconds = Annotated[int, Field(ge=10, le=300)] | None  # None: no limit
BankHands = Annotated[int, Field(ge=2, le=200)]
BombDice = Literal["off", "pay", "cards", "both"]  # everybody's die says how many big blinds they put in, how many cards they get, or both
Bomb = Annotated[float, Field(ge=0, le=200, allow_inf_nan=False)]  # big blinds, also a part of one: the page asks for chips
Side = Literal["off", "stand", "squid"]
Thing = Literal["tomato", "egg", "pie", "fish", "beer", "rose", "clover", "heart"]  # drawn in static/throw.js
Mood = Literal["laugh", "cry", "tilt", "sweat", "think", "nh", "wow", "clown", "sleep", "rich", "bye", "beg", "sus", "cooler", "luck"]  # drawn in static/moods.js
Face = Literal["fox", "frog", "owl", "cat", "bear", "donkey", "fish", "shark", "whale", "penguin", "robot", "ghost"]  # drawn in static/picture.js
SideAmount = Annotated[int, Field(ge=0, le=MAX_CHIPS)]
Squids = Annotated[int, Field(ge=0, le=24)]  # in a round, 0: AUTO_SQUIDS more than players
SideTerms = Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=3)]  # see Table._asks
Rake = Annotated[float, Field(ge=0, le=10, multiple_of=.5, allow_inf_nan=False)]  # percent of the pot, 0: none
Positions = Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(max_length=7), AfterValidator(_distinct)]


class Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Empty(Msg):
    pass


class Leave(Msg):
    after: bool = False  # in a hand: when it is over. Without it: now, and the hand is folded


class NewTable(Msg):
    title: Title
    name: Name
    stack: Stack
    pin: Pin | None = None
    stakes: StakesIn
    games: Games
    names: GameNames = {}
    build: Build = "host"  # who may put a game of their own together where they pick one
    rotate_every: RotateEvery = 6
    run_twice: RunTwice = "ask"
    roll: Roll = "ask"
    peel: PeelSetting = "big"
    choice: Choice = "off"
    draw: Draw = "game"
    even: bool = False  # random games: all as often as each other. Else mostly what people at the table choose, see poker/taste.py
    act_seconds: ActSeconds = 30
    pick_seconds: PickSeconds = 30
    bank_seconds: BankSeconds = 60
    bank_hands: BankHands = 20
    bomb: Bomb = 0
    bomb_dice: BombDice = "off"
    double: bool = False  # two boards: in every hand of a game that can, or with dealer's choice when the chooser says so
    straddle: bool = False  # the player left of the big blind may put in twice as much before the deal
    house: bool = False  # with dealer's choice the button may also be the bank for a round of blackjack or baccarat
    ofc: OfcWhen = "off"  # open-face Chinese, for up to three: see ofc.py
    ofc_point: SideAmount = 0  # what a point is worth, 0: half a big blind
    ofc_jokers: bool = False
    house_wait: Literal[WAITS] = 3  # after how many orbits somebody can be the bank again, 0: at once
    side_bets: bool = False  # and may allow side bets in it, see sidebets.py
    flips: bool = True  # may there be flips. Off: nobody can start or propose one
    openface: bool = True  # may players challenge each other to open-face beside the game, see openface.py
    only: FaceTerms | None = None  # a table without a poker game: nothing but such a match, with these terms
    craps: bool = False  # may a player open a craps table beside the game, see craps.py
    throws: bool = True
    sweat: bool = True
    pay_to_see: bool = True
    watch: bool = True  # may people without a seat watch
    bounty: Annotated[Any, Field(exclude=True)] = None  # the 7-2 bounty of older versions: their pages still send it, and nothing comes of it
    bounty_card: SideAmount = 0  # one card is named before each hand: who wins with it gets this from everybody else dealt in, or their share of it. 0: off
    red_black: bool = False  # see redblack.py
    red_black_amount: SideAmount = 0  # what a pick costs, 0: one big blind
    hot_streak: SideAmount = 0  # from everybody else dealt in, to who wins three hands in a row, twice as much for the fourth and so on. 0: off
    side: Side = "off"  # a game that goes on over many hands: stand-up or squid
    side_amount: SideAmount = 0  # stand-up: to each other player. Squid: for each squid
    squids: Squids = 0  # how many a round has
    side_cap: Annotated[Any, Field(exclude=True)] = None  # older pages still send the most squids for one player, and nothing comes of it
    rake: Rake = 0  # play chips that go from each pot to nobody at the table
    rake_cap: SideAmount = 0  # the most for one hand, 0: no cap
    buy_min: SideAmount = 0  # the least to sit down with, and to have after buying again when broke. 0: none
    buy_max: SideAmount = 0  # the most a stack may be bought up to. 0: none
    match: bool = True  # may anybody buy up to the largest stack
    cents: bool = False  # every amount at this table is in hundredths. `settings` can turn it on until the first hand, and nothing turns it off

    @model_validator(mode="after")
    def _side_costs(self):
        if self.stack < self.buy_min or self.buy_max and self.stack > self.buy_max:  # it is the table's usual buy-in too
            raise ValueError
        if self.side != "off" and not _payable(self.side_amount, self.squids) or self.choice == RANDOM and _undrawable(self.draw, self.games, self.bomb):
            raise ValueError
        return self


class NewPractice(Msg):
    name: Name = "Guest"
    game: Literal["poker", "openface"] = "poker"
    bots: Annotated[int, Field(ge=1, le=5)] | None = None  # None: as many as is usual, pages from before do not say

    @model_validator(mode="after")
    def _seats(self):
        if self.game == "openface" and (self.bots or 0) >= FACE_PLAYERS:
            raise ValueError
        return self


class SeatRequest(Msg):
    name: Name
    stack: Stack | None = None  # the table's starting stack
    limit: Stack | None = None  # the most they will bring in all
    ask: bool = False  # and they ask the host to let them buy up to it without asking each time
    note: _text(140) | None = None
    pin: Pin | None = None
    cents: bool = False  # stack and limit are in hundredths of a chip, else in chips: who asks is not told which kind of table it is
    watch: bool = False  # not a seat: only to watch
    sides: SideTerms = []  # the side games they were told of, and take the seat with. For any other they are asked at the table
    back: bool = False  # "I already have a seat": the host is asked to give it to this device. Whether there is such a player is not answered

    @model_validator(mode="after")
    def _one_wish(self):
        if self.watch and self.back:
            raise ValueError
        return self


class AskSeat(Msg):  # from somebody who watches, and so knows the table's unit
    stack: Stack | None = None
    limit: Stack | None = None
    ask: bool = False
    note: _text(140) | None = None
    sides: SideTerms = []


class TakeSeat(Msg):  # who had one tonight, in the same browser
    sides: SideTerms = []


class PinTakeover(Msg):
    name: _text(20)  # not Name: someone seated before a rule was added must still get back
    pin: Pin


class SetPin(Msg):
    pin: Pin
    old: Pin | None = None  # needed when there is one


class Move(Msg):
    # How this browser is set up, for the one that takes over. The server passes it on unread: the page there keeps only what it knows.
    prefs: Annotated[str, Field(max_length=3000)] | None = None


class MoveTakeover(Msg):
    secret: Annotated[str, Field(max_length=64)]


class Act(Msg):
    turn_id: Id | None = None  # or, from older pages, both of the next two
    hand: Id | None = None
    turn: Annotated[int, Field(ge=0, le=100_000)] | None = None
    action: Literal["fold", "check", "call", "bet", "raise", "complete", "draw", "draw_keep", "discard", "split", "pass", "take"]
    amount: Annotated[int, Field(ge=0, le=2**53 - 1)] | None = None
    cards: Positions | None = None
    open: bool | None = None  # with draw
    keep: bool | None = None  # with draw_keep


class TakeBack(Msg):
    hand: Id
    turn: Annotated[int, Field(ge=0, le=100_000)]


class Bid(Msg):
    hand: Id
    amount: Annotated[int, Field(ge=0, le=MAX_CHIPS)]


class RunTwiceAnswer(Msg):
    turn_id: Id | None = None
    yes: bool


class Runs(Msg):
    always: Literal["ask", "once", "twice"]


class PeelHand(Msg):
    hand: Id
    turn: int | None = None  # baccarat: house.turn, which card is meant


class RollOffer(Msg):
    hand: Id | None = None
    turn_id: Id
    call: Annotated[int, Field(ge=5, le=95)]  # percent


class RollAnswer(Msg):  # only pages from before still send it
    turn_id: Id | None = None
    yes: bool


class PickGame(Msg):
    game: GameOrRandom | None = None  # None: ask me when I get the button
    bomb: bool | Literal["dice"] = False  # "dice": a dice bomb, if the host has them on offer
    double: bool = False
    always: bool = False  # not only the next time
    name: MixName | None = None  # for a game they put together


class Straddle(Msg):
    on: bool


class ChooseGame(Msg):
    game: GameOrRandom
    bomb: bool | Literal["dice"] = False  # "dice": a dice bomb, if the host has them on offer
    double: bool = False
    always: bool = False  # also a pick for every time after this
    name: MixName | None = None  # for a game they put together


class MarkGame(Msg):
    game: GameOrRandom | None = None  # None: nothing that could be dealt
    bomb: bool | Literal["dice"] = False
    double: bool = False
    name: MixName | None = None


class HouseOpen(Msg):
    game: Literal[tuple(HOUSE_GAMES)]
    max_bet: Stack  # for each player
    sides: bool = False  # may they make side bets


class HouseBet(Msg):
    hand: Id
    amount: Annotated[int, Field(ge=0, le=MAX_CHIPS)]  # 0: not this time
    spot: Literal["player", "banker", "tie"] | None = None  # baccarat
    sides: dict[Literal["pairs", "three", "player_pair", "banker_pair"], Annotated[int, Field(ge=0, le=MAX_CHIPS)]] | None = None  # see sidebets.py


class HouseAct(Msg):
    turn_id: Id
    action: Literal["hit", "stand", "double", "split"]


class FlipStart(Msg):
    amount: Stack  # with `of`: what the page showed for them
    of: Id | None = None  # for this person's whole stack, whatever it is when everybody is asked
    game: GameOrRandom | None = None  # None: that of the hand before
    double: bool = False  # on two boards. Not up to the host's `double`: who is in it has said yes to it


class FlipJoin(Msg):
    yes: bool
    amount: Stack | None = None  # what the page said it takes. A yes to less than it takes by now does not count


class FlipOk(Msg):
    out: bool = False  # and I am not in it myself


class Show(Msg):
    cards: Annotated[Positions, Field(min_length=1)]


class Rabbit(Msg):
    hand: Id


class Chat(Msg):
    text: _text(200)


class Throw(Msg):
    person: Id
    item: Thing


class Emote(Msg):
    emote: Mood
    person: Id | None = None  # only with "luck": whom it is wished


class Picture(Msg):
    face: Face | None  # one of the drawn ones, or none. A photo comes by HTTP: Table.set_photo


class Sweat(Msg):
    person: Id
    hand: Id


class SeeAsk(Msg):
    turn_id: Id
    card: Annotated[int, Field(ge=0, le=6)] | None = None  # the place of a card of the other's that lies face down for you. None: all of them
    amount: Stack


class SeeAnswer(Msg):
    turn_id: Id
    ok: bool


class Sell(Msg):
    hand: Id
    card: Annotated[int, Field(ge=0, le=6)] | None = None  # which of your own cards, as you were sent them. None: chance picks one when somebody pays
    amount: Stack


class ShowNow(Msg):
    hand: Id
    card: Annotated[int, Field(ge=0, le=6)] | None = None  # as in Sell. None: chance picks one
    changes: Annotated[int, Field(ge=0, le=10_000)]  # `you.sell.changes` as you read it: once your cards have changed, the number may be another card, and this cannot be taken back


class SellPay(Msg):
    hand: Id
    person: Id
    n: Annotated[int, Field(ge=1, le=10_000)]  # the offer you read, not one that came in its place


class MoveAnswer(Msg):
    request: Id
    mine: bool


class Approve(Msg):
    request: Id
    stack: Stack | None = None
    limit: Stack | None = None  # up to this they buy without asking, instead of up to the limit they set
    seat: Annotated[int, Field(ge=0, lt=SEATS)] | None = None
    name: Name | None = None
    replaces: Id | None = None
    line: Id | None = None  # the host says this is who left with that ledger line


class BuyIn(Msg):
    """Somebody who left with chips comes back with exactly those, unless the host says so here. One of the two:"""
    line: Id | None = None  # their line in the ledger
    request: Id | None = None  # or what they ask right now
    free: bool  # may they come back with another stack?

    @model_validator(mode="after")
    def _one(self):
        if (self.line is None) == (self.request is None):
            raise ValueError
        return self


class RequestId(Msg):
    request: Id


class Decline(RequestId):
    same: bool = False  # the same person asks from another device too: this request goes, and nobody is shut out


class Target(Msg):
    person: Id


class Merge(Msg):
    line: Id  # of somebody who left
    into: Id  # a seated person, or another line of somebody who left


class Unmerge(Msg):
    line: Id


class CoHost(Msg):
    person: Id | None


class SetStack(Msg):
    person: Id
    stack: Annotated[int, Field(ge=0, le=MAX_CHIPS)]


class AddStack(Msg):
    person: Id
    amount: Stack | None  # None: what still waits for the hand to end is taken back


class Rebuy(Msg):
    amount: Stack
    match: bool = False  # to the largest stack: `amount` is what the page said it takes, and never more is bought
    limit: Stack | None = None  # a new limit of their own
    ask: bool = False  # with a yes to the chips the host also lets them buy up to it without asking


class Bankroll(Msg):
    limit: Stack | None  # the most they will bring in all. None: take it away
    ask: bool = False  # and the host is asked to let them buy up to it without asking each time. Never by itself: who sets a limit protects themselves


class TopUp(Msg):
    to: Stack | None = None  # before each hand back to this, if it is less by then
    match: bool = False  # or to the largest stack. Neither: off


class BankrollAnswer(Msg):
    person: Id
    ok: bool
    limit: Stack  # what the approver was shown: a yes never counts for a number that came after it


class SideAnswer(Msg):
    terms: Annotated[str, Field(max_length=40)]  # what the page showed: a yes never counts for another amount or number
    ok: bool


class SideAsk(Msg):
    terms: Annotated[str, Field(max_length=40)]


class Credit(Msg):
    person: Id
    limit: Stack | None  # this much in all without asking, for one person. None: only what the table's credit line gives


class RebuyAnswer(Msg):
    person: Id
    ok: bool
    amount: Stack | None = None


class Lock(Msg):
    locked: bool


class Settings(Msg):
    title: Title | None = None
    stakes: StakesIn | None = None
    games: Games | None = None
    names: GameNames | None = None  # for own games on the list. Others keep the name they have
    build: Build | None = None
    rotate_every: RotateEvery | None = None
    run_twice: RunTwice | None = None
    roll: Roll | None = None
    peel: PeelSetting | None = None
    choice: Choice | None = None
    draw: Draw | None = None
    even: bool | None = None
    act_seconds: ActSeconds = None  # null is a value here and in the next, unlike in the others: see _do_settings
    pick_seconds: PickSeconds = None
    bank_seconds: BankSeconds | None = None
    bank_hands: BankHands | None = None
    bomb: Bomb | None = None
    bomb_dice: BombDice | None = None
    double: bool | None = None
    straddle: bool | None = None
    house: bool | None = None
    house_wait: Literal[WAITS] | None = None
    side_bets: bool | None = None
    ofc: OfcWhen | None = None
    ofc_point: SideAmount | None = None
    ofc_jokers: bool | None = None
    bounty: Annotated[Any, Field(exclude=True)] = None  # the 7-2 bounty of older versions: their pages still send it, and nothing comes of it
    bounty_card: SideAmount | None = None
    hot_streak: SideAmount | None = None
    red_black: bool | None = None
    red_black_amount: SideAmount | None = None
    side: Side | None = None
    side_amount: SideAmount | None = None
    throws: bool | None = None  # may people send emotes and throw things at each other
    watch: bool | None = None
    flips: bool | None = None
    openface: bool | None = None
    craps: bool | None = None
    squids: Squids | None = None
    side_cap: Annotated[Any, Field(exclude=True)] = None  # from older pages, see NewTable
    rake: Rake | None = None
    rake_cap: SideAmount | None = None
    sweat: bool | None = None  # may players show their cards to somebody who has folded
    pay_to_see: bool | None = None  # may one of the last two in a hand offer the other money to show cards
    credit: SideAmount | None = None  # up to this in all anybody buys in again without asking. 0: everybody asks
    buy_min: SideAmount | None = None
    buy_max: SideAmount | None = None
    match: bool | None = None
    cents: Literal[True] | None = None  # from now on every amount here is in hundredths, those in this message too


# Who may send what. `command` is the only way in, and refuses any type missing from here.
#   member: anyone seated   approve: host or co-host   pause: host, or the stand-in while the host is away
COMMANDS: dict[str, tuple[str, type[Msg]]] = {
    "act": ("member", Act),
    "take_back": ("member", TakeBack),
    "bid": ("member", Bid),
    "roll_offer": ("member", RollOffer),
    "roll_answer": ("member", RollAnswer),
    "run_twice": ("member", RunTwiceAnswer),
    "peel": ("member", PeelHand),
    "peel_turn": ("member", PeelHand),
    "runs": ("member", Runs),
    "choose_game": ("member", ChooseGame),
    "mark_game": ("member", MarkGame),
    "pick_game": ("member", PickGame),
    "house_open": ("member", HouseOpen),
    "house_bet": ("member", HouseBet),
    "house_act": ("member", HouseAct),
    "ofc_open": ("member", OfcOpen),
    "ofc_set": ("member", OfcSet),
    "openface_ask": ("member", FaceAsk),
    "openface_answer": ("member", FaceAnswer),
    "openface_cancel": ("member", FaceCancel),
    "openface_set": ("member", FaceSet),
    "openface_leave": ("member", FaceLeave),
    "craps_open": ("member", CrapsOpen),
    "craps_bet": ("member", CrapsBet),
    "craps_bets": ("member", CrapsBets),
    "craps_on": ("member", CrapsOn),
    "craps_roll": ("member", CrapsRoll),
    "craps_close": ("member", CrapsClose),
    "straddle": ("member", Straddle),
    "like": ("member", Like),
    "flip_join": ("member", FlipJoin),
    "flip_start": ("member", FlipStart),  # from anybody but the host and co-host it is a proposal, which needs a majority
    "flip_ok": ("approve", FlipOk),  # a proposal goes on without its majority
    "flip_cancel": ("member", Empty),  # host, co-host, or whoever started it
    "sit_out": ("member", Empty),
    "sit_in": ("member", Empty),
    "leave": ("member", Leave),
    "leaving": ("member", Leaving),
    "watch": ("member", Leave),
    "show": ("member", Show),
    "rabbit": ("member", Rabbit),
    "chat": ("member", Chat),
    "throw": ("member", Throw),
    "emote": ("member", Emote),
    "picture": ("member", Picture),
    "sweat": ("member", Sweat),
    "see_ask": ("member", SeeAsk),
    "see_answer": ("member", SeeAnswer),
    "sell": ("member", Sell),
    "sell_off": ("member", Empty),
    "sell_pay": ("member", SellPay),
    "show_now": ("member", ShowNow),
    "red_black": ("member", RedBlack),
    "red_black_keep": ("member", RedBlackKeep),
    "move": ("member", Move),
    "move_answer": ("member", MoveAnswer),
    "set_pin": ("member", SetPin),
    "rebuy": ("member", Rebuy),
    "rebuy_cancel": ("member", Empty),
    "side_answer": ("member", SideAnswer),
    "bankroll": ("member", Bankroll),
    "top_up": ("member", TopUp),
    "approve": ("approve", Approve),
    "decline": ("approve", Decline),
    "wait_first": ("approve", RequestId),  # the wait list: `request` is what they came with
    "wait_off": ("approve", RequestId),
    "rebuy_answer": ("approve", RebuyAnswer),
    "bankroll_answer": ("approve", BankrollAnswer),
    "start": ("pause", Empty),
    "pause": ("pause", Empty),
    "put_out": ("pause", Target),
    "put_in": ("pause", Target),
    "kick": ("host", Target),
    "unpicture": ("host", Target),
    "set_stack": ("host", SetStack),
    "add_stack": ("host", AddStack),
    "credit": ("host", Credit),
    "side_ask": ("host", SideAsk),
    "buy_in": ("host", BuyIn),
    "merge": ("host", Merge),
    "unmerge": ("host", Unmerge),
    "settings": ("host", Settings),
    "docket": ("host", Docket),
    "transfer": ("host", Target),
    "cohost": ("host", CoHost),
    "lock": ("host", Lock),
    "last_round": ("host", LastRound),
    "finish": ("host", Finish),
    "close": ("host", Empty),  # only while nothing was played, see _may_close
    "paid": ("member", Paid),  # payer, receiver, host or co-host
    "unpaid": ("member", Unpaid),
    "unlock_pin": ("host", Target),
    "take_host": ("heir", Empty),
}
# All that somebody who watches may send, see watch.py.
WATCH_COMMANDS: dict[str, type[Msg]] = {"chat": Chat, "ask_seat": AskSeat, "take_seat": TakeSeat, "move": Move, "leave": Empty, "wait": Wait}


# And what the host may besides while they have no seat: everything that is not a player's own.
HOST_TOOLS = {k for k, (need, _) in COMMANDS.items() if need not in ("member", "heir")} | {"flip_cancel", "paid", "unpaid", "set_pin"}
# All that whoever stands in for a host who has gone may do for them.
STAND_IN = {"approve", "decline", "rebuy_answer", "bankroll_answer"}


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
    "ð": "o", "þ": "p", "ħ": "h", "ŧ": "t", "ŋ": "n", "ĸ": "k", "μ": "m", "ζ": "z",
    "ү": "y", "ұ": "y", "һ": "h", "ө": "o", "қ": "k", "ң": "h", "ғ": "f", "ʻ": None, "ʼ": None,
})
# Greek capitals that look like other Latin letters than their small forms do.
_GREEK_CAPITALS = str.maketrans("ΗΥ", "HY")


@lru_cache(1000)  # asked for every pair of people in every state of a long evening
def fold_name(name: str) -> str:
    """Two names with the same fold are treated as the same name."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", name).casefold()).translate(_LOOKALIKES)
    text = "".join(c for c in text if c.isalnum()).replace("rn", "m").replace("vv", "w")
    return text or name.casefold()


def same_name(a: str, b: str) -> bool:
    keys_a, keys_b = ({fold_name(n), fold_name(n.translate(_GREEK_CAPITALS))} for n in (a, b))
    return bool(keys_a & keys_b)


def close_name(a: str, b: str) -> bool:
    """Close enough to ask the host whether it is one person. Never a reason to do anything by itself."""
    x, y = fold_name(a), fold_name(b)
    return same_name(a, b) or min(len(x), len(y)) > 2 and (x in y or y in x or SequenceMatcher(None, x, y).ratio() >= .75)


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
    stack: int  # during a hand still what they started it with
    joined: int
    bank: float
    pin: list[str] | None = None  # [salt, scrypt]
    pin_tries: int = 0
    pin_locked_until: float = 0
    move: list | None = None  # [SHA-256 of the transfer secret, expires]
    sitting_out: bool = False
    new_stack: int | None = None  # waits for the hand to end
    bought_in: int | None = None  # chips brought minus chips taken away; stack - bought_in is won or lost at play
    rebuy: dict | None = None  # {"amount", "at", "approved"}; once approved it waits for the hand to end
    pick: dict | None = None  # {"game", "bomb", "double", "always"}: chosen ahead for when they get the button. Only they see it before the deal
    straddle: bool = False  # does so whenever they can. Only they see it before the deal
    limit: int | None = None  # their own word: `bought_in` never grows past this by a rebuy. See Table._free_to for what needs no asking
    timed_out: bool = False  # sitting out because the clock ran out, not by choice
    dropped: bool = False  # and it ran out while they were disconnected: they sit in again when they are back
    was: str | None = None  # the token of someone who left, so that their ledger line goes on if they return

    def __post_init__(self):
        if self.bought_in is None:  # new here, or stored before there was a ledger
            self.bought_in = self.stack

    def set_chips(self, stack: int) -> None:
        """The only way chips come or go other than by playing."""
        self.bought_in += stack - self.stack
        self.stack = stack


@dataclass(frozen=True)
class Clock:
    turn: float = 30  # this and the bank: only for tables that do not say, they have settings of their own
    bank: float = 60
    again: float = 5  # to act later in a hand in which they already ran out of time
    away: float = 30  # to act without a time limit, for someone who is not there
    between_hands: float = 6
    ask: float = 10  # to answer "run it twice?"
    peel: float = 8  # to bend the river up, before it turns over by itself
    squeeze: float = 8  # and a card in baccarat: there are up to three in a round
    roll: float = 7.6  # what browsers need to show a roll, on top of the time between hands
    runout: float = 1.5  # between streets while it runs twice
    flip: float = 15  # to say yes to a flip
    choose: float = 30  # dealer's choice, from the end of the hand before: only for tables that do not say, as `turn`
    bomb: float = 3  # more for the first decision of a bomb pot, while the page shows the antes, the deal and the flop
    call: float = 2  # and of a hand of another game than the one before, while the page says which: static/call.js
    bomb_dice: float = 1.5  # and more on top of that while everybody's die is thrown
    broke: float = 10  # the next hand waits this long for somebody who just lost everything to ask for chips
    chips: float = 15  # and this long for the answer, once they asked
    bets: float = 20  # to bet against a bank
    craps: float = 25  # to throw the dice, for who has them
    bid: float = 15  # auction: for everybody to bid, from when the cards lie open
    take: float = 5  # to pick a card
    told: float = 1.5  # more for the first pick, while everybody reads the bids
    look: float = 5  # all picks stay open for this long after the last one
    throw: float = 1.8  # Crayfish, everybody all in: to read the chances before a die is thrown, once the page has shown what was before
    see: float = 10  # to answer an offer of money for showing cards
    saw: float = 5  # to act after that, at least
    seat: float = 45  # to sit down, for who is asked from the wait list
    match: float = 60  # to set cards in an open-face match beside the game: a hand of poker may be on too
    fantasy: float = 30  # more for the 14 to 17 cards of Fantasyland
    alone: float = 60  # after this long without the person, no more hands are dealt at a practice table


class Table(HouseTable, OfcTable, WatchTable, EveningTable, MenuTable, BuyTable, TasteTable, DoneTable, PaymentsTable, RedBlackTable, PeelTable, WaitTable, BesideTable, FaceTable, CrapsTable):
    no, MOST = Refused, MAX_CHIPS

    BESIDE = ("openface", "craps")  # games beside this one, see beside.py

    def __init__(self, clock: Clock):
        self._evening()
        self._menu()
        self._ofc_start()
        self._buying()
        self._taste()
        self._done()
        self._payments()
        self._red_black()
        self._waiting()
        self._besides()
        self._openfacing()
        self._crapsing()
        self.clock = clock
        self.people: dict[str, Person] = {}
        self.gone: list[dict] = []  # ledger lines of people who left, oldest first
        self.watchers: dict[str, Watcher] = {}
        self.merged: list[dict] = []  # {"line": as it was in `gone`, "into": person id, "added"}: put together by the host, who may undo it
        self.adding: dict[str, int] = {}  # person id -> chips the host gives them when the hand is over, on top of what they have then. Not a field of Person: an older version could not load it
        self.coming: dict[str, bool] = {}  # person id -> True: back before the hand they left in is over, and gets the stack they left with when it is
        self.browsers: dict[str, list[str]] = {}  # person id -> more tokens that are known to be theirs. SECRET, like every token
        self.quiet: list[str] = []  # who ran out of time in this hand and has not been heard of since
        self.missed: dict[str, int] = {}  # person id -> dealer's choices they let run out, with nothing done in between
        self.put_out: dict[str, str] = {}  # person id -> name of the host who sat them out
        self.requests: dict[str, dict] = {}
        self.declined: dict[str, list] = {}  # token -> [times declined, may ask again at]
        self.kicked: list[str] = []  # those of them whose last no was that they were removed
        self.played: list[str] = []  # tokens that have been seated here
        self.host = ""  # a person or, when they have no seat, a watcher. Only "Make host" gives it to somebody else
        self.host_left = False  # they pressed Leave, and are kept as a watcher who is not there
        self.host_tries = [0, 0.0]  # wrong PINs for a host without a seat, and until when it is locked. As in Person
        self.went: dict[str, dict] = {}  # token -> how somebody sat who got up by themselves, for BACK_HOURS: they need nobody's yes to come back. SECRET, like every token
        self.going: dict[str, str] = {}  # person id -> "leave" or "watch": when the hand is over and has been seen
        self.cohost: str | None = None
        self.host_away_since: float | None = None
        self.host_seen = 0.0  # when they were last here, if they are not. Unlike the time above it outlives a restart
        self.locked = False
        self.status = "waiting"  # waiting | playing | paused
        self.title = ""
        self.cents = False  # True: every amount in here is in hundredths. Only the page makes text of it
        self.stakes: dict = {}
        self.games: list[str] = []  # keys of games with a name, and of recipes that somebody put together
        self.own_names: dict[str, str] = {}  # what those are called at this table. Somebody typed it
        self.rotate_every = 1
        self.run_twice = "ask"  # or "off"
        self.roll = "ask"  # or "off". "ask" means on: see Roll
        self.peel = "big"  # see PeelSetting
        self.peeling: dict | None = None  # see PeelTable
        # Dealer's choice: the player who gets the button picks the game, before every "hand" or once per "orbit". "random": nobody
        # picks, a game is drawn every `rotate_every` hands. "off": the games come in their order.
        self.choice = "off"
        self.draw = "game"  # what is drawn then, see Draw. What came of it is in `bombing` and `doubling`, for as long as the game stays
        self.choosing: dict | None = None  # {"person", "deadline"} while the table waits for a choice
        self.chooser: str | None = None  # the choice for the next deal is settled, and this person gets the button. RANDOM: drawn for everybody, and the button goes on as always
        self.orbit: int | None = None  # the seat the last choice was made from
        self.kept: str | None = None  # was asked and wants a random game: gets the button, also if somebody sits down before them
        self.picked: dict[str, str] = {}  # person id -> the game they last had by choice or by chance. Not a field of Person, see `bots`
        self.drawing = False  # memory only: the next deal is a random game that has not been drawn
        self.ahead: str | None = None  # memory only: whose pick made ahead the next deal uses. They are told, as they are not asked
        self.spare = DRAW  # memory only: seconds between the last hand and the next that nobody needs to look at the hand
        self.bomb = 0  # big blinds everyone antes in a bomb pot, 0: there are none
        self.bomb_dice = "off"  # see BombDice: what the dice say in the dice bombs that are on offer beside the others. With "pay" and "both" a point is one big blind
        self.straddle = False  # is it allowed
        self.house = False  # may the button be the bank, see house.py
        self.house_wait = 3
        self.hosted: dict[str, list[int]] = {}  # person id -> [how often the button came to them since they were the bank, the hand that was last counted]
        self.side_bets = False  # and may they allow side bets
        self.house_next: dict | None = None  # {"game", "max_bet", "cap"}: chosen for the next deal in place of a poker game
        self.house_last: dict | None = None  # the last round as everybody saw it, until something else begins
        self.house_past: list[dict] = []  # a line for each round
        self.bounty_card, self.hot_streak = 0, 0
        self.named: str | None = None  # the bounty card of the live or last hand. Everybody sees it
        self.streak: dict | None = None  # {"person", "won"}: who has won hands in a row, and how many, see _count_streak
        self.side, self.side_amount, self.squids = "off", 0, 0
        self.rake, self.rake_cap = 0, 0  # percent, and the most for one hand
        self.raked = 0  # all that was taken so far. A line of its own in the ledger
        self.throws = True
        self.flips = True
        self.pictures: dict[str, str] = {}  # person -> a Face, or the id of a photo
        self.photos: dict[str, bytes] = {}  # never stored: after a restart the pages of those who are there send theirs again
        self.unpictured: list[str] = []  # whose picture the host took away
        self.watch_on = True
        self.sweat = True
        # Who shows their cards to whom in the live hand: person id -> ids, in the order they were shown. Only `_do_sweat` adds to it.
        self.sweats: dict[str, list[str]] = {}
        self.pay_to_see = True
        # The offer that is open: {"by", "to", "amount", "card": the place that is meant or None for all, "until", "left": what the clock of `by` still had, "no": answered so, which only `to` learns}.
        self.see: dict | None = None
        # Of the live hand: how many offers there were, the turn of the last one, seat as text -> the places that were shown for money, what is owed for them,
        # and seat as text -> which card (its number in the hand) lies at which place, drawn by chance when it is first asked about. SECRET.
        self.seen: dict = dict(NOTHING_SEEN)
        # Who is in which side game, by its terms (see _asks): person id -> {terms: yes or no}. Nobody pays for terms they have not said yes to.
        self.said: dict[str, dict[str, bool]] = {}
        self.on: dict[str, str] = {}  # what everybody has said yes to and is played: "side", "card" or "streak" -> terms
        # The stand-up or squid round being played, with what it was started for: {"kind", "amount", "people": {person id: hands or squids won},
        # "stake": squids for the next hand, "need": the most that one can lose, "total" and "remain": squids in the round and those nobody has yet, None in
        # stand-up}. Rounds begun before Dec 28 2026 have no "total" but "cap", the most squids for one: they end by their own rules.
        self.round: dict | None = None
        # Person id -> chips set aside for the round: of who left it before winning, whose line in `gone` has them in it, or came back into it. In a round
        # with a "cap" of everybody who has not won. Not in `Person.stack`, but still theirs: the ledger adds them.
        self.aside: dict[str, int] = {}
        self.side_in: dict[str, int] = {}  # person id, or that of a ledger line -> how much of `bought_in` paid for side games and the bank, see _from_bankroll
        self.bombing = False  # True or "dice": the chooser wants the next hand to be one, or with "orbit" every hand until the next choice
        self.double = False  # are two boards allowed
        self.doubling = False  # the chooser wants them, for as long as `bombing`
        self.act_seconds: float | None = clock.turn  # None: no limit
        self.pick_seconds: float | None = clock.choose  # to pick the game. None: no limit
        self.bank_seconds: float = clock.bank
        self.bank_hands = 20  # dealt hands that fill an empty bank
        self.starting_stack = 1000
        self.credit = 0  # the host's credit line: up to this in all anybody buys without asking. 0: none
        self.credits: dict[str, int] = {}  # person id -> the same for one person, as the host agreed. Not a field of Person, see bots
        self.raises: dict[str, dict] = {}  # person id -> {"limit", "at"}: wants to buy up to that without asking, and waits for the host
        self.new_settings: dict = {}
        self.game_index = 0
        self.wider = False  # load() put new games on the list and the log has not been told yet
        self.hands_in_game = 0
        self.button = -1
        self.joins = 0
        self.chat: list[dict] = []
        self.log: list[dict] = []
        self.history: list[dict] = []
        self.hand: Hand | Round | Deal | None = None
        self.hand_id = ""
        self.dealt: dict[int, str] = {}  # seat -> person id, for the live or last hand
        self.names: dict[int, str] = {}
        self.asked: dict[str, bool | None] | None = None  # "run it twice?": person id -> answer. A yes is open at once, a no ends it
        # While everybody chooses cards to pass: person id -> until when, for those still waited for (as `deadline`, with their own bank on top)
        self.passing: dict[str, float | None] | None = None
        # Of those who have chosen while others still have to: person id -> {"until", "used": what it took from their bank, "cards": places}. They may take it back. SECRET
        self.chose: dict[str, dict] = {}
        self.runs: dict[str, str] = {}  # person id -> "ask", "once" or "twice": their answer ahead of time, also while their page is closed. Not a field of Person, see `bots`
        # {"amount", "by", "deadline": None until the question is open, "answers": {person id: bool}, "vote": needs a majority}
        # "shares": {person id: the most they said yes to}. "ok": the host or co-host lets a proposal go on without its majority.
        # For somebody's stack also {"of": person id, "name": theirs}. Until the question is open `amount` is
        # then only what they had when it was started, for the page and for an older version of the server, which takes it as a plain amount.
        # "game": the one that was picked, RANDOM until it is dealt, or None.
        self.flip: dict | None = None
        self.flip_hands = 0  # to be played before anybody but the host or co-host may propose a flip. For the whole table, or people would take turns
        self.flip_more = False  # may who was in the last flip ask for the same again, without an orbit first? Until the next hand, and not once somebody has asked in vain
        self.rolled: dict | None = None  # the roll that ended the hand. It lives on in the history
        self.deadline: float | None = 0.0  # None: no limit, and the player to act is there
        self.next_at: float | None = None
        self.hand_number = 0
        # The game log: what happened, without any card. Waits here, saved with the table, until it is in the log's own file.
        self.log_id = secrets.token_hex(8)  # has nothing to do with the table code
        self.seq = 0
        self.events: list[dict] = []
        self.logged = 0  # lines of hand.log already in there
        self.told = 0  # lines of hand.log that the browsers had before what is happening now
        self.practice = False  # one person and bots; nobody else can get in. Nothing of it goes to the game log
        self.bots: list[str] = []  # who of the people are bots. Not a field of Person, which older versions could not read
        self.asleep = False  # paused because the person is away, and only until they are back
        self.online: set[str] = set()  # who is connected
        self.small: set[str] = set()  # memory only, and never in the log: who plays on a phone, set by the server before the views are made
        # Memory only, never saved: players' own cards for the short time after a hand in which they may show them.
        self.own: dict[str, dict] = {}
        self.own_until: float | None = None
        self.shown_at: float | None = None  # memory only: when the pages have shown the end of the last hand. What is asked after it can only be answered then
        # Memory only too: the board cards that would have come, until the next deal. The rest of the deck is gone.
        self.hunt: list[dict] = []
        self.no_chips: dict[str, dict] = {}  # person id -> {"amount", "by", "until"}: the host's no to more chips, for their own page only. Memory only
        self.hunt_dice: list[dict] = []  # Crayfish: the dice that were not thrown. Kept like the cards: memory only, until the next deal
        self.luggage: dict[str, list] = {}  # memory only, until the move or two minutes: id -> [SHA-256 of the transfer secret, expires, how their page is set up]
        self.news: dict | None = None  # memory only: what the host changed last, for a notice
        self.held = False  # memory only: an update of the server is coming, so no new hand or flip starts
        self.owed_card: dict | None = None  # {"person", "amount"}: won with the bounty card and nobody saw it, and their share of it. SECRET: only they are told

    @classmethod
    def create(cls, m: NewTable, pin: list[str] | None, token: str, clock: Clock, now: float, bots: list[str] = ()) -> "Table":
        """`bots`: names. With any it is a practice table, and starts by itself when the person connects."""
        t = cls(clock)
        t.practice = bool(bots)
        t.title, t.cents, t.stakes, t.games, t.rotate_every = m.title, m.cents, m.stakes, m.games, m.rotate_every
        t.run_twice, t.roll, t.peel, t.choice, t.bomb, t.bomb_dice, t.double, t.straddle = m.run_twice, m.roll, m.peel, m.choice, m.bomb, m.bomb_dice, m.double, m.straddle
        t.draw, t.even, t.own_names, t.build = m.draw, m.even, _named(m.names, m.games), m.build
        t.house, t.house_wait, t.side_bets, t.side, t.side_amount, t.squids, t.watch_on = m.house, m.house_wait, m.side_bets, m.side, m.side_amount, m.squids, m.watch
        t.flips, t.openface, t.craps, t.throws, t.sweat, t.pay_to_see = m.flips, m.openface, m.craps, m.throws, m.sweat, m.pay_to_see
        t.buy_min, t.buy_max, t.match = m.buy_min, m.buy_max, m.match
        t.rake, t.rake_cap = m.rake, m.rake_cap
        t.ofc, t.ofc_point, t.ofc_jokers = m.ofc, m.ofc_point, m.ofc_jokers
        t.bounty_card, t.hot_streak = m.bounty_card, m.hot_streak
        t.red_black, t.red_black_amount = m.red_black, m.red_black_amount
        for key in m.model_fields_set & {"act_seconds", "pick_seconds", "bank_seconds", "bank_hands"}:
            setattr(t, key, getattr(m, key))
        t.starting_stack = m.stack
        t.only = m.only and m.only.model_dump()
        p = t._seat(token, m.name, 0, 0 if t.only else m.stack, pin)
        t.host = p.id
        t._host_here(False, now)
        t._record(now, "create", **t._settings(), cents=t.cents, starting_stack=t.starting_stack)
        t._record_join(p, now, by=p.id, resumes=None)
        t._answers(p, list(t._asks().values()), True, now)  # who sets the side games is in
        t._say_rake(now) if t.rake else None
        if bots:
            for seat, name in enumerate(bots, 1):
                t.bots.append(t._seat(digest(secrets.token_hex(32)), name, seat, 0 if t.only else m.stack, None).id)
            t.online = set(t.bots)
        return t

    # --- who is asking ---

    def person(self, token: str | None) -> Person | None:
        return next((p for p in self.people.values() if token and p.token == token), None)

    def knows(self, token: str) -> bool:
        return bool(self.who(token) or self._request_of(token) or self._wait_of(token) or token in self.declined or token in self.played)

    def status_for(self, token: str | None, now: float) -> dict:
        """All that anyone who neither sits nor watches ever learns."""
        status = "none"
        if self.person(token):
            status = "member"
        elif self.watcher(token):
            status = "watching"
        elif token and (self._request_of(token) or self._wait_of(token)):
            status = "pending"
        elif token and self._refused(token, now):
            status = "declined"
        me = self.who(token)
        out = {"status": status, "title": self.title, "host": self._asks_whom(now), "watch": self._may_watch(), **({"only": self.only} if self.only else {}), **({"hosting": True} if me and me.id == self.host else {})}
        if status == "declined":
            out["refused"] = {"why": "removed" if token in self.kicked else "declined", "left": math.ceil(self.declined[token][1] - now)}
        if status in ("none", "pending") and token and (back := self._own_back(token)):
            out["back"] = back
        if self._may_return(token, now):
            out["seat"] = "line" if self._room_for_new(soon=False) <= 0 else "free"
        if status == "pending" and (wait := self._my_wait(token)):
            out["wait"] = {"place": wait["place"], "left": wait["until"] and max(0, wait["until"] - _ms(now))}
        if (asks := self._asks()) and status != "declined":  # who takes a seat is in, so they are told before
            out["sides"] = {"cents": self.cents, "games": [_side_item(terms) for terms in asks.values()]}
        if self.over:
            out["done"] = self._done_status(token)
        elif me:
            out["felt"] = self._felt(me)
        return out

    def _felt(self, me) -> dict:
        """For the start page of somebody who has a place here: whom they would see at the table from there, clockwise, and what is played. No chips, no cards."""
        seat = getattr(me, "seat", 0)
        others = sorted((p for p in self.people.values() if p.token and p.id != me.id), key=lambda p: (p.seat - seat) % SEATS)
        game = "openface" if self.only or self.ofc == "only" else getattr(self.hand, "game", "openface") if self.hand and not self.hand.done else "dealer" if self._dealers_choice else RANDOM if self.choice == RANDOM and len(self.games) > 1 else self.games[self.game_index]
        return {"names": [p.name for p in others], "here": sum(1 for q in (*others, *self.watchers.values()) if q.id in self.online and q.id != me.id), "begun": self._begun,
                "game": game, **({"called": self.own_names[game]} if game in self.own_names else {}), "blinds": [self.stakes["small_blind"], self.stakes["big_blind"]], "cents": self.cents}

    def _own_back(self, token: str) -> dict | None:
        """Their own chips, and only for the browser that left with them. `stack` None: the hand they left in still runs."""
        back = self._back_view(token)
        return {"stack": None if back["waits"] else back["with"], "cents": self.cents} if back and back["with"] else None

    def _request_of(self, token: str) -> dict | None:
        return next((r for r in self.requests.values() if r["token"] == token), None)

    def _refused(self, token: str, now: float) -> bool:
        return now < self.declined.get(token, (0, 0))[1]

    def request(self, token: str, m: SeatRequest, pin: list[str] | None, now: float) -> None:
        if self.who(token):
            raise Refused("already_member")
        if self.over or (self.locked or m.watch and not self._may_watch()) and not self._request_of(token) and not self._wait_of(token) and not self._refused(token, now):
            raise Refused("closed")
        self._ask(token, m.name, self._asked_for(m.stack, m.cents), self._asked_for(m.limit, m.cents), m.note, pin, now, m.watch, m.back, m.sides, m.ask)

    def _ask(self, token: str, name: str, stack: int | None, limit: int | None, note: str | None, pin: list[str] | None, now: float, watch: bool = False,
             wants_back: bool = False, sides: list[str] = (), ask: bool = False) -> None:
        if self._request_of(token) or self._wait_of(token):
            return  # a double click
        if self._refused(token, now):
            raise Refused("declined")
        if self.practice or len(self.requests) >= MAX_PENDING:
            raise Refused("closed")
        rid, stack = secrets.token_hex(8), stack or self._usual()
        # replaces: the seat the host said this person may take back. ask_until: when the old
        # device's time to object runs out, None while it has not been connected.
        self.requests[rid] = {"id": rid, "token": token, "name": name, "stack": stack, "limit": limit, "ask": bool(ask and limit), "note": note, "pin": pin,
                              "at": now, "replaces": None, "ask_until": None, "refused": False, "sides": list(sides), **({"watch": True} if watch else {}), **({"wants_back": True} if wants_back else {})}
        self._record(now, "request", request=rid, name=name, stack=stack, limit=limit, watch=watch)

    # --- coming back: who left with chips sits down with exactly those ---

    def _last_line(self, token: str | None) -> dict | None:
        """The line this browser left with last."""
        lines = self._lines_of(token) if token else []
        return max(enumerate(lines), key=lambda x: (x[1].get("left_at", 0), x[0]))[1] if lines else None

    def _back_with(self, line: dict) -> int | None:
        """The stack they come back with. None: they left with nothing, or the host lets them buy in anew. What they set aside for a side game
        comes back by itself, into the round."""
        stack = line.get("back", line["stack"]) - self.aside.get(line["person"], 0)
        return stack if stack > 0 and not line.get("free") and line["person"] != "earlier" else None

    def _still_in(self, token: str) -> Person | None:
        """Left or removed, but the hand they were in still runs."""
        return next((q for q in self.people.values() if not q.token and token in (q.was, *self.browsers.get(q.id, []))), None)

    def _back_view(self, token: str) -> dict | None:
        """For who approves. `with`: the stack they will sit down with, None if it can be chosen. `waits`: their last hand still runs, and they get what is left after it."""
        if left := self._still_in(token):
            n = self._behind(left)
            return {"bought_in": left.bought_in, "stack": n, "with": n or None, "waits": True}
        if not (lines := self._lines_of(token)):
            return None
        return {**{k: sum(g[k] for g in lines) for k in ("bought_in", "stack")}, "with": self._back_with(self._last_line(token)), "waits": False}

    def _do_buy_in(self, p: Person, m: BuyIn, now: float) -> None:
        if m.request:
            if m.request not in self.requests:
                raise Refused("no_request")
            line = self._last_line(self.requests[m.request]["token"])
        else:
            line = self._line_of(m.line)
        if not line:
            raise Refused("no_line")
        self.gone = [{**g, "free": m.free} if g is line else g for g in self.gone]
        self._record(now, "buy_in", person=line["person"], free=m.free, by=p.id)

    def _asked_for(self, amount: int | None, cents: bool) -> int | None:
        """What a stranger typed, in this table's unit. Never refused: that would tell them which kind of table it is. The host sees the result."""
        if amount is None or cents == self.cents:
            return amount
        return min(MAX_CHIPS, amount * 100) if self.cents else max(1, amount // 100)

    def _allowed(self, p: Person, need: str, now: float) -> bool:
        if need == "heir":
            return p.id == self._heir(now)
        return (need == "member" or p.id == self.host
                or need == "approve" and p.id == self.cohost
                or need == "pause" and p.id == self._stand_in(now))

    def _stand_in(self, now: float) -> str | None:
        """Longest-seated connected player, once the host has been away long enough and named no co-host. Only for a host with a seat, else see `_stands_in`."""
        if self.host not in self.people or self.cohost or self.host_away_since is None or now < self.host_away_since + HOST_AWAY:
            return None
        here = [p for p in self.people.values() if p.token and p.id != self.host and p.id in self.online and p.id not in self.bots]
        return min(here, key=lambda p: p.joined).id if here else None

    # --- taking a seat back ---

    def pin_attempt(self, name: str, now: float) -> tuple[str, list[str]] | None:
        """Count a guess before it is checked, so parallel guesses cannot share one try.
        None when nothing could match; the caller must do the same work and give the same answer."""
        if (w := self.watchers.get(self.host)) and same_name(w.name, name):
            return self._host_try(w, now)
        return self._count_try(next((p for p in self.people.values() if p.token and same_name(p.name, name)), None), now)

    def _count_try(self, p: Person | None, now: float) -> tuple[str, list[str]] | None:
        if not p or not p.pin or now < p.pin_locked_until:
            return None
        if p.pin_locked_until:
            p.pin_tries, p.pin_locked_until = 0, 0
        p.pin_tries += 1
        if p.pin_tries >= PIN_TRIES:
            p.pin_locked_until = now + PIN_LOCK
        return p.id, p.pin

    def pin_result(self, person_id: str, pin: list[str], hashed: str, token: str, now: float) -> None:
        if (w := self.watchers.get(self.host)) and w.id == person_id:
            return self._host_by_pin(w, pin, hashed, token, now)
        p = self.people.get(person_id)
        if not p or not p.token or p.pin != pin or not hmac.compare_digest(hashed, pin[1]):
            raise Refused("not_found")
        self._give_seat(p, token, now, "pin")
        p.pin_tries, p.pin_locked_until = 0, 0

    def _own_pin(self, some_id: str) -> Person | Watcher:
        """Whose PIN may be set: a player's, and that of a host who watches, or without this browser they would never be host again."""
        return self.watchers[some_id] if some_id == self.host and some_id in self.watchers else self._target(some_id)

    def pin_change(self, person_id: str, m: SetPin, now: float) -> list[str] | None:
        """The first half of setting a PIN from one's own seat: who has one must know it, or an unlocked phone lying about would be enough
        to take the seat for good. A guess counts like one from outside, against the same five. Returns what `old` is to be checked against."""
        p = self._own_pin(person_id)
        if self.practice:
            raise Refused("forbidden")  # nobody else gets in there
        if not p.pin:
            return None
        if m.old is None:
            raise Refused("invalid")
        attempt = self._host_try(p, now) if p.id in self.watchers else self._count_try(p, now)
        if not attempt:
            raise Refused("pin_locked")
        return attempt[1]

    def pin_changed(self, person_id: str, was: list[str] | None, hashed: str | None, pin: list[str], now: float) -> None:
        """The second half. `was` is what the first gave, `hashed` the old PIN as it was typed."""
        p = self._own_pin(person_id)
        if p.pin != was or was and not hmac.compare_digest(hashed, was[1]):
            raise Refused("wrong_pin")
        p.pin = pin
        if p.id in self.watchers:
            self.host_tries = [0, 0.0]
        else:
            p.pin_tries, p.pin_locked_until = 0, 0
        self._record(now, "set_pin", person=p.id)

    def _do_set_pin(self, p: Person, m: SetPin, now: float) -> None:
        """Both halves at once. The server does not come this way: it hashes in a thread between them."""
        was, salt = self.pin_change(p.id, m, now), secrets.token_hex(16)
        self.pin_changed(p.id, was, was and hash_pin(m.old, was[0]), [salt, hash_pin(m.pin, salt)], now)

    def move_here(self, secret: str, token: str, now: float) -> str | None:
        """Returns what the old browser sent along."""
        self._seat_by_link(secret, token, now)
        pid, prefs = next(((pid, x[2]) for pid, x in self.luggage.items() if hmac.compare_digest(x[0], digest(secret))), (None, None))
        self.luggage = _without(self.luggage, pid)
        return prefs

    def _seat_by_link(self, secret: str, token: str, now: float) -> None:
        hashed = digest(secret)
        for p in self.people.values():
            if p.token and p.move and hmac.compare_digest(p.move[0], hashed) and now < p.move[1]:
                return self._give_seat(p, token, now, "link")
        if not self._move_watcher(hashed, token, now):
            raise Refused("not_found")

    def _give_seat(self, p: Person, token: str, now: float, via: str) -> None:
        """The person stays the same: seat, chips, cards and role. Only the cookie changes, which signs out the old one."""
        if self.person(token):  # seated while the PIN was being hashed; two seats would survive a kick
            raise Refused("already_member")
        self.requests = {k: r for k, r in self.requests.items() if r["token"] != token}
        self._off_line(self._wait_of(token), "seat", now)
        self.declined.pop(token, None)
        if p.token:
            self.browsers = {**self.browsers, p.id: [*self.browsers.get(p.id, []), p.token][-10:]}
        p.token, p.move = token, None
        self._watcher_seated(token, p.id, now)
        self._own_token(p)
        self._remember(token)
        self._say(now, f"{p.name} moved to a new device")
        self._record(now, "device", person=p.id, via=via)

    def _approved_moves(self, now: float) -> None:
        """Host-approved takeovers. Only ever called between hands, so a wrong approval shows no live cards."""
        for r in list(self.requests.values()):
            if r["replaces"] and (r["ask_until"] is None or now >= r["ask_until"]):
                if self.person(r["token"]):
                    del self.requests[r["id"]]
                    continue
                p = self.people.get(r["replaces"])
                if not p or not p.token:
                    r["replaces"] = r["ask_until"] = None
                    continue
                self.own.pop(p.id, None)
                p.pin = r["pin"] or p.pin
                p.pin_tries, p.pin_locked_until = 0, 0
                self._give_seat(p, r["token"], now, "host")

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
        if not self._allowed(p, need, now) and not self._fills_in(p, kind, now):
            raise Refused("forbidden")
        if self.over and kind not in AFTER:
            raise Refused("done")
        if self._shut(kind):
            raise Refused("forbidden")
        extra = getattr(self, f"_do_{kind}")(p, parse(model, raw), now)
        self.missed = _without(self.missed, p.id)
        self._schedule(now)
        return extra or {}

    def _check_turn(self, p: Person, turn_id: str | None, hand: str | None, turn: int | None = None) -> None:
        if not self.hand or (turn_id or self.turn_id) != self.turn_id \
                or hand not in (None, self.hand_id) or turn not in (None, self.hand.turn):
            raise Refused("stale")
        if self._actor() is not p and not self._may_pass(p):
            raise Refused("not_your_turn")

    def _do_act(self, p: Person, m: Act, now: float) -> None:
        if m.turn_id is None and (m.hand is None or m.turn is None):
            raise Refused("invalid")
        self._check_turn(p, m.turn_id, m.hand, m.turn)
        flags = {"draw": m.open, "draw_keep": m.keep}
        if any(v is not None and k != m.action for k, v in flags.items()):
            raise Refused("illegal")
        if self._may_pass(p):
            return self._do_pass(p, m, now)
        try:
            self._play(now, "player", m.action, m.amount, m.cards, flags.get(m.action))
        except IllegalAction:
            raise Refused("illegal") from None
        self._present(p, now)
        self._see_end(now, least=False)
        self._acted(p, now)

    def _may_pass(self, p: Person) -> bool:
        return bool(self.passing) and p.id in self.passing

    def _do_pass(self, p: Person, m: Act, now: float) -> None:
        until, had = self.passing[p.id], p.bank
        try:
            self._pass(now, p, "player", m.action, m.amount, m.cards)
        except IllegalAction:
            raise Refused("illegal") from None
        self._use_bank(p, now, until)
        if self.passing:
            self.chose = {**self.chose, p.id: {"until": until, "used": had - p.bank, "cards": m.cards}}
        self._present(p, now)
        self._advance(now, moved=self.passing is None)

    def _pass(self, now: float, p: Person, by: str, action: str, amount: int | None, cards: list[int]) -> None:
        """One of those who choose at the same time has chosen. The log of the hand says nothing before the last one has, the game log that they have."""
        turn = self.hand.turn
        self.hand.act(p.seat, action, amount, cards)
        self._record(now, "act", number=self.hand_number, seat=p.seat, person=p.id, action=action, amount=None, count=len(cards), by=by)
        self.passing = _without(self.passing, p.id) if self.hand.turn == turn else None
        if not self.passing:
            self.chose = {}
        self._record_actions(now, by)

    def _back_until(self, p: Person, now: float) -> tuple[float | None, bool]:
        """Until when somebody who has chosen may take it back, None without a limit, and whether they may at all: while another one still has to choose, and in the time they had for it."""
        kept = self.chose.get(p.id)
        if not kept or not self.passing or p.id in self.passing:
            return None, False
        until = kept["until"]
        ends = until if until is None or self.act_seconds is None else until + p.bank + kept["used"]
        return ends, ends is None or now < ends

    def _do_take_back(self, p: Person, m: TakeBack, now: float) -> None:
        """They choose again, in what is left of the same time. The others see that they are still choosing, as before. If they then do not, what they had chosen counts."""
        if not self.hand or m.hand != self.hand_id or m.turn != self.hand.turn or not self._back_until(p, now)[1]:
            raise Refused("stale")
        self.hand.take_back(p.seat)
        kept = self.chose[p.id]
        p.bank += kept["used"]
        self.chose = {**self.chose, p.id: {**kept, "used": 0}}
        self.passing = {**self.passing, p.id: kept["until"]}
        self._record(now, "take_back", number=self.hand_number, seat=p.seat, person=p.id)
        self._present(p, now)
        self.watch(now)

    def _acted(self, p: Person, now: float) -> None:
        self._use_bank(p, now)
        self._advance(now, moved=True)

    def _use_bank(self, p: Person, now: float, until: float | None = None) -> None:
        if self.act_seconds is not None and not self._taking:
            p.bank = max(0.0, p.bank - max(0.0, now - (until or self.deadline)))

    def _may_roll(self) -> bool:
        """The player to act may let a public roll decide the last decision of the hand. The host's setting is everybody's consent: nobody is asked."""
        return self.roll == "ask" and self.hand.last_call

    def _do_roll_offer(self, p: Person, m: RollOffer, now: float) -> None:
        self._check_turn(p, m.turn_id, m.hand)
        if not self._may_roll():
            raise Refused("illegal")
        self._present(p, now)
        self._see_end(now, least=False)
        # Opened, rolled, played and stored in one step: nobody sees a hand or a roll and can still do something else.
        roll = secrets.randbelow(100) + 1  # 1 to 100
        picked = "call" if roll <= m.call else "fold"
        self.rolled = {"seat": p.seat, "call": m.call, "roll": roll, "picked": picked}
        self._record(now, "roll", number=self.hand_number, person=p.id, call=m.call, roll=roll, picked=picked)
        self._say(now, f"{p.name} rolled {roll}: {picked}")
        self.hand.open_hands()
        self._play(now, "roll", picked)
        self._acted(p, now)

    def _do_roll_answer(self, p: Person, m: RollAnswer, now: float) -> None:
        raise Refused("stale")  # from a page of before, when the others were asked

    def _do_choose_game(self, p: Person, m: ChooseGame, now: float) -> None:
        self._may_choose(p, m)
        p.pick = self._as_pick(m) if m.always or m.game == RANDOM else None
        if m.game == RANDOM:  # from here on as if picked ahead: nobody knows it before it is drawn
            self.choosing, self.kept = None, p.id
            return self._ask_choice(now)
        self.game_index = self._put_on(m.game, m.name)
        self.bombing, self.doubling = m.bomb, m.double
        self._chosen(now, "player")

    def _may_choose(self, p: Person, m: ChooseGame | MarkGame) -> None:
        if not self.choosing:
            raise Refused("stale")
        if p.id != self.choosing["person"]:
            raise Refused("forbidden")
        if m.game and m.game != RANDOM and m.game not in self._choices() and not self._builds(p, m.game) or m.bomb and not self._bomb_kind(m.bomb) or m.double and not self._can_double(m.game):
            raise Refused("illegal")

    def _do_mark_game(self, p: Person, m: MarkGame, now: float) -> None:
        """What is pressed in the menu, not yet dealt. SECRET until then. It counts when the time runs out."""
        self._may_choose(p, m)
        self.choosing = {**self.choosing, "pressed": m.model_dump() if m.game else None}

    def _choice_ends(self, now: float, by: str) -> None:
        """Out of time, or gone: what they had pressed, else the last game."""
        pressed = self.choosing.get("pressed")
        try:
            if pressed:
                return self._do_choose_game(self.people[self.choosing["person"]], ChooseGame(**pressed), now)
        except Refused:
            pass  # it can't be dealt any more: the host has changed something, or somebody came
        self._chosen(now, by)

    def _do_pick_game(self, p: Person, m: PickGame, now: float) -> None:
        if not self._dealers_choice or m.game and m.game not in (*self.games, RANDOM) and not self._builds(p, m.game) or m.bomb and not (self._bomb_kind(m.bomb) and m.game) or m.double and not self._can_double(m.game):
            raise Refused("illegal")
        p.pick = self._as_pick(m) if m.game else None
        if self.choosing and self.choosing["person"] == p.id:
            self.choosing = None
        self._ask_choice(now)

    def _do_straddle(self, p: Person, m: Straddle, now: float) -> None:
        """Said ahead, at any time, and good until taken back. So the deal never waits for it."""
        if m.on and not self.straddle:
            raise Refused("illegal")
        p.straddle = m.on

    def _do_flip_start(self, p: Person, m: FlipStart, now: float) -> None:
        if not self.flips:
            raise Refused("illegal")
        if self.flip:
            raise Refused("flip_open")
        vote = not self._allowed(p, "approve", now)
        if vote and self.flip_hands and not (not m.of and (last := self._flip_again(p)) and (m.amount, m.game, m.double) == (last["amount"], last["game"], last.get("double", False))):
            raise Refused("flip_wait")
        if m.game and (m.game not in (*self.games, RANDOM) or m.game != RANDOM and game_of(m.game).team) or m.double and m.game and not self._flip_doubles(m.game):
            raise Refused("illegal")
        of = self.people.get(m.of) if m.of else None
        if m.of and not (of and of.token and of.id in self.online and of.stack):
            raise Refused("flip_nobody")
        amount, here = of.stack if of else m.amount, [q.stack for q in self.people.values() if q.token and q.id in self.online and q.stack]
        if len(here) < 2 or not of and amount > max(here):  # somebody must have it. The others are in for all they have
            raise Refused("flip_too_big")
        if vote and not p.stack:
            raise Refused("flip_short")
        # Who proposes one is in it: that is their yes. The host may offer one and stay out.
        self._present(p, now)
        # But not to a stack that may still change, or is not what they saw: then they are asked like everybody else.
        sure = vote and (not of or not self.hand and m.amount == amount)
        self.flip = {"amount": amount, "by": p.id, "deadline": None, "answers": {p.id: True} if sure else {}, "vote": vote, "game": m.game, "shares": {}, **({"of": of.id, "name": of.name} if of else {}), **({"double": True} if m.double else {})}
        self.next_at = None
        self._record(now, "flip", amount=amount, by=p.id, vote=vote, of=of and of.id, game=m.game, double=m.double)
        if sure:
            self._record(now, "flip_join", person=p.id, yes=True)
        what = ", ".join([*(["a random game" if m.game == RANDOM else self._game_name(m.game)] if m.game else []), *(["double board"] if m.double else [])])
        does, what = f"{p.name} {'proposes' if vote else 'offers'} a flip for", what and f": {what}"
        if of:  # the amount is said when everybody is asked
            self._say(now, f"{does} {'their own' if of is p else of.name + chr(39) + 's'} stack{what}")
        else:
            self._say(now, f"{does} ¤ each{what}", amount)

    def _do_flip_join(self, p: Person, m: FlipJoin, now: float) -> None:
        if not self.flip or self.flip["deadline"] is None:
            raise Refused("no_flip")
        if p.id not in self._flippers():
            raise Refused("forbidden")
        others = sum(self.flip["answers"].get(pid, False) for pid in self._flippers() if pid != p.id)
        # Who says yes first is in. A random game is then drawn from those with cards for everybody.
        if m.yes and others >= max(game_of(g).seats for g in (self.games if self._flip_game() == RANDOM else [self._flip_game()])):
            raise Refused("table_full")
        share = self._flip_share(p.id)
        if m.yes and m.amount is not None and m.amount < share:
            raise Refused("stale")
        self._present(p, now)
        if self.flip.get("vote") and p.id == self.flip["by"] and not m.yes:
            return self._flip_back(p, now)
        self.flip = {**self.flip, "answers": {**self.flip["answers"], p.id: m.yes}, "shares": {**self.flip.get("shares", {}), p.id: share}}
        self._record(now, "flip_join", person=p.id, yes=m.yes)
        if m.yes and self._flip_voting() and self._allowed(p, "approve", now):
            self._do_flip_ok(p, FlipOk(), now)

    def _do_flip_ok(self, p: Person, m: FlipOk, now: float) -> None:
        """The host or co-host lets a proposal go on: no majority any more, two who say yes are enough. Nobody is in it by that. `out` is their own no in the same step."""
        if not self.flip or not (self._flip_voting() or m.out and self.flip.get("vote")):  # approved a moment ago: the no still counts
            raise Refused("no_flip")
        if m.out and p.id == self.flip["by"]:
            raise Refused("forbidden")
        self._present(p, now)
        if m.out and p.id in self._flippers() and self.flip["answers"].get(p.id) is not False:
            self.flip = {**self.flip, "answers": {**self.flip["answers"], p.id: False}}
            self._record(now, "flip_join", person=p.id, yes=False)
        if not self._flip_voting():
            return
        self.flip = {**self.flip, "ok": True}
        self._record(now, "flip_ok", by=p.id)
        self._say(now, f"{p.name} approves the flip")

    def _do_flip_cancel(self, p: Person, m: Empty, now: float) -> None:
        if not self.flip:
            raise Refused("no_flip")
        if p.id == self.flip["by"] and self.flip.get("vote"):
            return self._flip_back(p, now)
        if p.id != self.flip["by"] and not self._allowed(p, "approve", now):
            raise Refused("forbidden")
        self._flip_off(now, by=p.id)

    def _flip_back(self, p: Person, now: float) -> None:
        self._flip_off(now, by=p.id, words=f"{p.name} took the flip back")

    def _do_run_twice(self, p: Person, m: RunTwiceAnswer, now: float) -> None:
        if not self.asked or m.turn_id not in (None, self.turn_id):
            raise Refused("stale")
        if p.id not in self.asked:
            raise Refused("forbidden")
        self._present(p, now)
        self.asked = {**self.asked, p.id: m.yes}
        if self._runs_settled(now):
            self._advance(now, moved=True)

    def _do_runs(self, p: Person, m: Runs, now: float) -> None:
        """Said ahead, at any time, and good until taken back. It answers an open question too."""
        if self.run_twice == "off" and not self.asked:
            raise Refused("illegal")
        self.runs = {**self.runs, p.id: m.always}
        if m.always != "ask" and self.asked and self.asked.get(p.id, 0) is None:
            self._do_run_twice(p, RunTwiceAnswer(yes=m.always == "twice"), now)

    def _do_sit_out(self, p: Person, m: Empty, now: float) -> None:
        p.sitting_out, p.timed_out, p.dropped = True, False, False
        self.put_out = _without(self.put_out, p.id)
        self._awake(p, now)
        self._record(now, "sit_out", person=p.id)

    def _do_sit_in(self, p: Person, m: Empty, now: float) -> None:
        self._back_in(p, now)
        self._record(now, "sit_in", person=p.id)

    def _back_in(self, p: Person, now: float) -> None:
        p.sitting_out = p.timed_out = p.dropped = False
        self.put_out = _without(self.put_out, p.id)
        self._awake(p, now)

    def _awake(self, p: Person, now: float) -> None:
        """They were heard of again: normal time to act, from now if it is their turn."""
        if p.id not in self.quiet:
            return
        self.quiet = [x for x in self.quiet if x != p.id]
        if self._actor() is p and self.act_seconds is not None:
            self.deadline = max(self.deadline or 0, now + self.act_seconds)
        if self._may_pass(p) and self.act_seconds is not None:
            self.passing = {**self.passing, p.id: max(self.passing[p.id], now + self.act_seconds)}

    def _present(self, p: Person, now: float) -> None:
        """They play. If only the clock put them away, that brings them back; their own word or the host's stands."""
        if p.id not in self.people:
            return  # a host who watches
        if p.timed_out:
            self._back_in(p, now)
            self._record(now, "sit_in", person=p.id)
        self._awake(p, now)

    def _do_put_out(self, p: Person, m: Target, now: float) -> None:
        """As if they had said `sit_out` themselves: the running hand goes on, also when it is their turn."""
        target = self._no_bot(self._target(m.person))
        if target is p:
            raise Refused("invalid")
        if target.sitting_out and not target.timed_out:
            return  # their own choice, or a second click
        target.sitting_out, target.timed_out, target.dropped = True, False, False
        self.put_out = {**self.put_out, target.id: p.name}
        self._record(now, "put_out", person=target.id, by=p.id)
        self._say(now, f"{p.name} sat {target.name} out")

    def _do_put_in(self, p: Person, m: Target, now: float) -> None:
        target = self._no_bot(self._target(m.person))
        if target is p:
            raise Refused("invalid")
        if not target.sitting_out:
            return
        if target.id not in self.put_out and not target.timed_out:
            raise Refused("own_choice")  # or the host could make them pay blinds they do not want
        self._back_in(target, now)
        self._record(now, "put_in", person=target.id, by=p.id)
        self._say(now, f"{p.name} dealt {target.name} back in")

    def _do_leave(self, p: Person, m: Leave | None, now: float) -> None:
        if m and m.after and self._plays(p):
            return self._go_later(p, "leave", now)
        self._went(p, now)
        self._say(now, f"{p.name} left" + (" and is still the host" if p.id == self.host and self._others(p) else ""))
        self._record(now, "leave", person=p.id)
        self._remove(p, now)

    def _do_show(self, p: Person, m: Show, now: float) -> None:
        own = self.own.get(p.id)
        if self.hand or not own:
            raise Refused("too_late")
        cards = next(s["cards"] for s in own["players"] if s["seat"] == p.seat)
        if max(m.cards) >= len(cards):
            raise Refused("invalid")
        shown = self.history[-1]["shown"]
        if p.id not in self.seen["after"]:  # once for each player, or they could hold up the table. What they showed during the hand is not it
            self._linger(now)
            self.seen = {**self.seen, "after": [*self.seen["after"], p.id]}
        cards = [*shown.get(str(p.seat), []), *(_card(cards[i], own=False) for i in m.cards)]
        cards = {c["card"]: c for c in cards}
        shown[str(p.seat)] = [cards[c] for c in _in_order(next(s for s in own["players"] if s["seat"] == p.seat), own["game"], cards)]
        paid = len(self.history[-1]["pays"])
        if self.owed_card and self.owed_card["person"] == p.id and self.named in cards:
            amount, self.owed_card = self.owed_card["amount"], None
            self._pay_bounty(p, amount, now, "card")
        if (paid := len(self.history[-1]["pays"]) - paid) and self.next_at is not None:
            self.next_at = max(self.next_at, now + PAY * paid)

    def _do_rabbit(self, p: Person, m: Rabbit, now: float) -> None:
        if self.hand and m.hand == self.hand_id:
            raise Refused("illegal")
        last = self.history[-1] if self.history else None
        if self.hand or not last or m.hand != last["hand"]:
            raise Refused("too_late")
        if p.id not in {s["person"] for s in last["players"]}:
            raise Refused("forbidden")
        if last.get("rabbit"):
            return
        if len(last["board"]) >= game_of(last["game"]).board and len(last.get("dice", {}).get("thrown", [])) >= game_of(last["game"]).dice:
            raise Refused("illegal")
        if not self.hunt and not self.hunt_dice:
            raise Refused("too_late")  # the server restarted since
        last["rabbit"] = {"by": p.id, "cards": self.hunt, **({"dice": self.hunt_dice} if self.hunt_dice else {})}
        self.hunt, self.hunt_dice = [], []
        self._linger(now, more=DIE * len(last["rabbit"].get("dice", [])))
        self._say(now, f"{p.name} looked at the cards that would have come")

    def _linger(self, now: float, more: float = 0) -> None:
        """There is something new to look at, so the next deal leaves time for it."""
        until = now + (SEE + more) * self.clock.between_hands / Clock.between_hands
        self.own_until = self.own_until and max(self.own_until, until)
        self.next_at = self.next_at and max(self.next_at, until)

    def _do_chat(self, p: Person, m: Chat, now: float) -> None:
        self._chat(now, p, m.text)

    def _chat(self, now: float, who: Person | Watcher, text: str, **more) -> None:
        self.chat = [*self.chat, {"at": _ms(now), "person": who.id, "name": who.name, "text": text, **more}][-MAX_CHAT:]

    def _do_throw(self, p: Person, m: Throw, now: float) -> None:
        """Only whether it may be thrown. The table keeps nothing of it: server.py tells whoever is connected, once."""
        to = self.people.get(m.person)
        if not self.throws or to is p:
            raise Refused("illegal")
        if not to or not to.token:
            raise Refused("no_person")

    def _do_emote(self, p: Person, m: Emote, now: float) -> None:
        """Like a throw: only whether it may be sent."""
        if m.person is not None:
            if m.emote != "luck":
                raise Refused("invalid")
            return self._do_throw(p, m, now)  # to somebody else who sits here
        if not self.throws:
            raise Refused("illegal")

    # --- pictures: a drawn one by its name, a photo by a random id that says nothing. The photos themselves are only ever in memory ---

    def _do_picture(self, p: Person, m: Picture, now: float) -> None:
        if m.face and not self.throws:
            raise Refused("illegal")
        self._no_picture(p.id)
        self.unpictured = [x for x in self.unpictured if x != p.id]
        if m.face:
            self.pictures[p.id] = m.face

    def _do_unpicture(self, p: Person, m: Target, now: float) -> None:
        self._no_picture(self._target(m.person).id)
        self.unpictured = [*self.unpictured, m.person]

    def _no_picture(self, pid: str) -> None:
        self.photos.pop(self.pictures.pop(pid, None), None)

    def set_photo(self, pid: str, photo: bytes, again: bool) -> str:
        """`photo` has been through photo.clean. `again`: the page sends by itself what a restart lost, which must not bring back what the host took away."""
        if not self.throws or again and (pid in self.unpictured or pid in self.pictures):
            raise Refused("illegal")
        self._no_picture(pid)
        self.unpictured = [x for x in self.unpictured if x != pid]
        self.pictures[pid] = ref = secrets.token_urlsafe(16)
        self.photos[ref] = photo
        return ref

    def photo(self, ref: str) -> bytes | None:
        return self.photos.get(ref) if self.throws else None

    def _tidy_pictures(self) -> None:
        """A picture goes with the seat, however that was lost."""
        here = {p.id for p in self.people.values() if p.token}
        for pid in self.pictures.keys() - here:
            self._no_picture(pid)
        self.unpictured = [pid for pid in dict.fromkeys(self.unpictured) if pid in here]

    def _do_sweat(self, p: Person, m: Sweat, now: float) -> None:
        """Your own cards, to one person who has folded, until the hand is over. Nobody else can ask for it, and it cannot be taken back."""
        if not self.hand or m.hand != self.hand_id:
            raise Refused("stale")
        to = self.people.get(m.person)
        if not to or not to.token:
            raise Refused("no_person")
        if not self.sweat or self.round_now or self.deal_now or not self._in_hand(p) or not self._in_hand(to) or not self.hand.may_show(p.seat, to.seat):
            raise Refused("illegal")
        self._present(p, now)
        if to.id in self.sweats.get(p.id, []):
            return
        self.sweats = {**self.sweats, p.id: [*self.sweats.get(p.id, []), to.id]}
        self._record(now, "sweat", number=self.hand_number, person=p.id, to=to.id)
        self._say(now, f"{to.name} can see {p.name}'s cards")

    def _sweats_for(self, me: Person | None) -> list[dict]:
        """Everybody hears who shows whom. The cards are only in what that one person is sent, and whether they may be is checked again each time."""
        if not self.hand:
            return []
        out = []
        for owner, seen_by in self.sweats.items():
            for pid in seen_by:
                p, cards = self.people[owner], None
                if me and pid == me.id and me.token and self._in_hand(me) and self._in_hand(p):
                    cards = self.hand.cards_shown_to(p.seat, me.seat)
                out.append({"from": owner, "to": pid, **({"cards": [_card(c, own=False) for c in cards]} if cards else {})})
        return out

    # --- pay to see: when two are left, the one who decides offers the other money to show cards. The money is no part of the pot: it is owed from
    # the yes on and paid when the hand is over, so no bet, pot or stack of the hand changes, and the engine knows nothing of it ---

    def _may_see(self) -> dict | None:
        """What the player to act may offer now: {"person", "most"}. most: None without a limit. SECRET, as it tells the limit."""
        p, hand = self._actor(), self.hand
        if not self.pay_to_see or not p or not p.token or self.round_now or self.deal_now or hand.flip or self.see or self.seen["offers"] >= SEE_OFFERS or self.seen["turn"] == self.turn_id:
            return None
        legal = hand.legal()
        if legal["call"] is None and not legal["check"] or any(street[1] or street[3] not in (False, "die") for street in hand.rules["streets"][hand.street + 1:]):
            return None  # no bet to decide on, or their cards can still change
        left = [s["seat"] for s in hand.view(None)["players"] if not s["folded"]]
        if len(left) != 2:
            return None
        q = self.people[self.dealt[left[left[0] == p.seat]]]
        closed, most = self._closed(q), self._surely(p)
        if not q.token or not closed or most is not None and most < 1:
            return None
        return {"person": q.id, "most": most}

    def _closed(self, p: Person) -> list[int]:
        """The places of their cards that not everybody sees."""
        return [i for i in self.hand.down_places(p.seat) if i not in self.seen["open"].get(str(p.seat), [])]

    def _places(self, p: Person) -> list[int]:
        """Which of their cards lies at which place. By chance, as the order they hold them in tells what was dealt and what was drawn. The two parts of a split
        hand stay apart, which everybody sees, and what lies open stays where it is."""
        if str(p.seat) not in self.seen["order"]:
            line, down = next(s for s in self.hand.view(p.seat)["players"] if s["seat"] == p.seat), self.hand.down_places(p.seat)
            order, cut = list(range(len(line["cards"]))), game_of(self.hand.game).cut if line.get("split") else 0
            for part in ([i for i in down if (i < cut) == first] for first in (True, False)):
                mixed = secrets.SystemRandom().sample(part, len(part))
                for place, i in zip(part, mixed):
                    order[place] = i
            self.seen = {**self.seen, "order": {**self.seen["order"], str(p.seat): order}, "stamp": {**self.seen["stamp"], str(p.seat): self.hand.changes(p.seat)}}
        return self.seen["order"][str(p.seat)]

    def _seen_names(self, seat: str, hand) -> list[dict]:
        own = next(s["cards"] for s in hand.view(int(seat))["players"] if s["seat"] == int(seat))
        return [{"card": own[self.seen["order"][seat][place]]["card"], "place": place} for place in self.seen["open"][seat]]

    def _surely(self, p: Person) -> int | None:
        """What they can pay after this hand even if they lose every chip in it: what their limit leaves, without what they owe already. None: no limit."""
        return max(0, p.limit - p.bought_in - self._held(p) - self._see_owed(p)) if p.limit else None

    def _see_owed(self, p: Person) -> int:
        return sum(x["amount"] for x in self.seen["due"] if x["from"] == p.id) + (self.see["amount"] if self.see and self.see["by"] == p.id else 0) + self._colour_owed(p)

    def _do_see_ask(self, p: Person, m: SeeAsk, now: float) -> None:
        self._check_turn(p, m.turn_id, None)
        may = self._may_see()
        if not may or m.card is not None and m.card not in self._closed(self.people[may["person"]]):
            raise Refused("illegal")
        if may["most"] is not None and m.amount > may["most"]:
            raise Refused("own_limit")
        self._present(p, now)
        self._places(self.people[may["person"]])
        self.see = {"by": p.id, "to": may["person"], "amount": m.amount, "card": m.card, "until": now + self.clock.see, "left": self.deadline and self.deadline - now, "no": False}
        self.seen = {**self.seen, "offers": self.seen["offers"] + 1, "turn": self.turn_id}
        self.deadline = None  # their clock stands still
        self._record(now, "see_ask", number=self.hand_number, person=p.id, to=may["person"], amount=m.amount, cards=_how_many(m.card))
        self._say(now, f"{p.name} offers {self.people[may['person']].name} ¤ to show {'a card' if m.card is not None else 'all cards'}", m.amount)

    def _do_see_answer(self, p: Person, m: SeeAnswer, now: float) -> None:
        """A no changes nothing that anybody else can see: the offer runs on to its end, as without an answer."""
        x = self.see
        if not x or m.turn_id != self.turn_id or now >= x["until"]:
            raise Refused("stale")
        if x["to"] != p.id:
            raise Refused("forbidden")
        if x["no"]:
            raise Refused("stale")
        if not m.ok:
            self.see = {**x, "no": True}
            return
        places = self._closed(p) if x["card"] is None else [x["card"]]
        self._present(p, now)
        self._see_end(now)
        seat, payer, cards = str(p.seat), self.people[x["by"]], _how_many(x["card"])
        self.seen = {**self.seen, "open": {**self.seen["open"], seat: sorted([*self.seen["open"].get(seat, []), *places])}, "due": [*self.seen["due"], {"from": payer.id, "to": p.id, "amount": x["amount"], "cards": cards}]}
        self._record(now, "see", number=self.hand_number, person=p.id, payer=payer.id, amount=x["amount"], cards=cards)
        self._say(now, f"{p.name} shows everybody {'a card' if cards == 'one' else 'all cards'} for ¤ from {payer.name}", x["amount"])

    def _see_end(self, now: float, least: bool = True) -> None:
        """The offer is over and the clock of who made it goes on. least: with some seconds to act, whatever was left."""
        if not self.see:
            return
        x, self.see = self.see, None
        if (left := x["left"]) is not None:
            bank = self._actor().bank if self.act_seconds is not None and self._actor() else 0
            self.deadline = now + (max(left, self.clock.saw - bank) if least else left)
        self.watch(now)

    def _see_pay(self, now: float, told: bool = True) -> None:
        """What was agreed in the hand that is over. told: the hand is in the history, and the page shows it there."""
        owed, self.see, self.seen = self.seen["due"], None, dict(NOTHING_SEEN)
        for x in owed:
            p, q = self.people[x["from"]], self.people[x["to"]]
            debts = self._hand_over([(p, q, x["amount"])], now, "see", p, x["amount"], told, to=q.id, to_name=q.name, cards=x["cards"])
            self._say(now, f"{p.name} pays {q.name} ¤ for {'the card' if x['cards'] == 'one' else 'the cards'} they showed", x["amount"])
            self._say_debts(now, debts)

    # --- sell a look: anybody dealt in offers to show the whole table a card of theirs, and the first who pays gets it. Paid like the above, so the hand does not notice ---

    def _seen_moves(self) -> None:
        """Whoever drew, passed or threw away has other cards: what was shown and offered before is over, whether the card is still there or not, as the difference would tell."""
        for seat in self.seen["order"]:
            if self.seen["stamp"].get(seat) not in (None, self.hand.changes(int(seat))):  # None: from the version before
                self.seen = {**self.seen, **{k: _without(self.seen[k], seat) for k in ("order", "open", "stamp")}, "sells": _without(self.seen["sells"], self.dealt[int(seat)])}

    def _may_sell(self, p: Person) -> str | None:
        """None: yes. Else why not, as an error."""
        if not self.pay_to_see or not self.hand or self.round_now or self.deal_now or self.hand.flip or isinstance(self.hand, TeamHand) or not p.token or not self._in_hand(p) or not self._closed(p):
            return "illegal"  # for teams: a partner may not see it either
        return "cards_move" if self.passing or self.hand.moving else "stale" if self.see and self.see["to"] == p.id else None  # one offer for these cards at a time

    def _sells(self) -> dict[str, dict]:
        """The offers that can be taken now, by person."""
        return {pid: x for pid, x in self.seen["sells"].items() if (q := self.people.get(pid)) and not self._may_sell(q) and (x["card"] is None or x["card"] in self._closed(q))}

    def _do_sell(self, p: Person, m: Sell, now: float) -> None:
        if not self.hand or m.hand != self.hand_id:
            raise Refused("stale")
        if why := self._may_sell(p):
            raise Refused(why)
        order = self._places(p)
        if m.card is not None and (m.card not in order or order.index(m.card) not in self._closed(p)):
            raise Refused("illegal")
        if (at := self.seen["sold_at"].get(p.id)) is not None and now < at + SELL_WAIT:
            raise Refused("too_soon")
        self._present(p, now)
        x = {"n": self.seen["sold"] + 1, "amount": m.amount, "card": None if m.card is None else order.index(m.card)}
        self.seen = {**self.seen, "sold": x["n"], "sells": {**self.seen["sells"], p.id: x}, "sold_at": {**self.seen["sold_at"], p.id: now}}
        self._record(now, "sell", number=self.hand_number, person=p.id, amount=m.amount, cards="one" if m.card is not None else "random")

    def _do_sell_off(self, p: Person, m: Empty, now: float) -> None:
        self.seen = {**self.seen, "sells": _without(self.seen["sells"], p.id)}

    def _do_sell_pay(self, p: Person, m: SellPay, now: float) -> None:
        """The first one gets it: for the second the offer is gone."""
        x = self._sells().get(m.person) if self.hand and m.hand == self.hand_id else None
        if not x or x["n"] != m.n:
            raise Refused("stale")
        if m.person == p.id or not self._in_hand(p):  # who is not dealt in could leave before the hand is over, and with that before paying
            raise Refused("forbidden")
        if not self._can_buy(p, x["amount"]):
            raise Refused("own_limit")
        self._present(p, now)
        q = self.people[m.person]
        seat, place = str(q.seat), secrets.SystemRandom().choice(self._closed(q)) if x["card"] is None else x["card"]
        self.seen = {**self.seen, "open": {**self.seen["open"], seat: sorted([*self.seen["open"].get(seat, []), place])}, "sells": _without(self.seen["sells"], q.id),
                     "due": [*self.seen["due"], {"from": p.id, "to": q.id, "amount": x["amount"], "cards": "one"}]}
        self._record(now, "see", number=self.hand_number, person=q.id, payer=p.id, amount=x["amount"], cards="one")
        self._say(now, f"{q.name} shows everybody a card for ¤ from {p.name}", x["amount"])

    def _do_show_now(self, p: Person, m: ShowNow, now: float) -> None:
        """The same for nothing, and at once. It is no sign of life like an offer, as that can give the one to act more time: nothing of the hand changes.
        No wait between two: each card can be shown once, so there is an end to it."""
        if not self.hand or m.hand != self.hand_id:
            raise Refused("stale")
        if why := self._may_sell(p):
            raise Refused(why)
        if m.changes != self.hand.changes(p.seat):
            raise Refused("stale")
        order, closed = self._places(p), self._closed(p)
        if m.card is not None and (m.card not in order or order.index(m.card) not in closed):
            raise Refused("illegal")
        seat, place = str(p.seat), secrets.SystemRandom().choice(closed) if m.card is None else order.index(m.card)
        sells = self.seen["sells"]
        if (x := sells.get(p.id)) and (x["card"] == place or len(closed) == 1):
            sells = _without(sells, p.id)  # nobody pays for what lies open. An offer of another card, or of a random one of the rest, stands
        self.seen = {**self.seen, "open": {**self.seen["open"], seat: sorted([*self.seen["open"].get(seat, []), place])}, "sells": sells}
        self._record(now, "show_now", number=self.hand_number, person=p.id, cards="one" if m.card is not None else "random")
        self._say(now, f"{p.name} shows everybody a {'' if m.card is not None else 'random '}card")

    def _can_buy(self, p: Person, amount: int) -> bool:
        return (most := self._surely(p)) is None or amount <= most

    def _sells_view(self, me: Person | None = None) -> list[dict]:
        """yours: which card of your own it is. pay: could you, which tells your limit, so it is only for you."""
        return [{"person": pid, **x, **({} if not me or not self._in_hand(me) else {"yours": None if x["card"] is None else self._places(me)[x["card"]]} if pid == me.id else {"pay": self._can_buy(me, x["amount"])})}
                for pid, x in self._sells().items()]

    def _sell_view(self, me: Person) -> dict | None:
        """May you offer or show one? no: not just now. at: no offer before that. cards: those that can still be shown. changes: for show_now."""
        why = self._may_sell(me)
        if why == "illegal":
            return None
        order, at = self.seen["order"].get(str(me.seat)), self.seen["sold_at"].get(me.id)
        closed = self._closed(me)
        return {"no": why, "at": None if at is None else _ms(at + SELL_WAIT), "cards": sorted(order[k] for k in closed) if order else closed, "changes": self.hand.changes(me.seat)}

    def _see_view(self) -> dict | None:
        return self.see and {**{k: self.see[k] for k in ("by", "to", "amount", "card")}, "until": _ms(self.see["until"])}

    def _do_move(self, p: Person, m: Move, now: float) -> dict:
        return self._move_link(p, m, now)

    def _move_link(self, p: Person | Watcher, m: Move, now: float) -> dict:
        secret = secrets.token_urlsafe(32)
        p.move = [digest(secret), now + MOVE_SECONDS]
        self.luggage = {**_without(self.luggage, p.id), **({p.id: [*p.move, m.prefs]} if m.prefs else {})}
        return {"secret": secret, "expires_at": _ms(now + MOVE_SECONDS)}

    def _do_move_answer(self, p: Person, m: MoveAnswer, now: float) -> None:
        r = self.requests.get(m.request)
        if not r or r["replaces"] != p.id:
            raise Refused("no_request")
        self._record(now, "device_answer", person=p.id, mine=m.mine)
        if m.mine:
            r["ask_until"] = now
            if not self.hand:
                self._approved_moves(now)
        else:
            r["replaces"], r["ask_until"], r["refused"] = None, None, True

    # --- a seat again, without asking: who had one tonight, got up by themselves and is in the same browser ---

    def _went(self, p: Person, now: float) -> None:
        self.went = {**{k: x for k, x in self.went.items() if now < x["at"] + BACK_SECONDS}, p.token: {"at": now, "name": p.name, "limit": p.limit, "credit": self.credits.get(p.id), "seat": p.seat, "pin": p.pin}}

    def _may_return(self, token: str | None, now: float) -> bool:
        """The host has let them in once, and they come with what they left with or with nothing. Everything else is asked: another browser, new chips, after the host has removed or refused them."""
        x, line = self.went.get(token), self._last_line(token)
        return bool(x and now < x["at"] + BACK_SECONDS and not self.over and not self.person(token) and not self._wait_of(token) and not self._refused(token, now)
                    and not (line and line.get("free")) and (line or self._still_in(token)))

    def take_seat(self, token: str, sides: list[str], now: float) -> None:
        """With no seat free, or none but for who waits already, they stand in line like the others: a seat that was given up is open to all."""
        if not self._may_return(token, now):
            raise Refused("forbidden")
        x, w, was = self.went[token], self.watcher(token), self.requests
        self.requests = {k: r for k, r in was.items() if r["token"] != token}
        try:
            self._ask(token, w.name if w else x["name"], None, x["limit"], None, w.pin if w else x["pin"], now, sides=sides)
            r = self._request_of(token)
            r["credit"] = x["credit"]
            self._do_approve(None, Approve(request=r["id"], seat=None if x["seat"] in {q.seat for q in self.people.values()} else x["seat"]), now)
        except Refused:
            self.requests = was
            raise
        self._schedule(now)

    def _do_approve(self, p: Person | None, m: Approve, now: float) -> None:
        """p None: nobody was asked, see take_seat."""
        r = self.requests.get(m.request)
        if not r:
            raise Refused("no_request")
        if r.get("watch"):
            if m.replaces is not None:
                raise Refused("invalid")
            return self._approve_watcher(p, r, m, now)
        if m.replaces is not None:
            old = self._target(m.replaces)
            if p.id != self.host:
                raise Refused("forbidden")  # or a co-host could give themselves an absent player's seat, chips and cards
            r["replaces"], r["refused"] = old.id, False
            r["ask_until"] = now + ASK_SECONDS if old.id in self.online else None
            self._record(now, "device_approve", person=old.id, by=p.id)
            if not self.hand:
                self._approved_moves(now)
            return
        line = self._line_of(m.line) if m.line else None
        if line and p.id != self.host:
            raise Refused("forbidden")
        name = m.name or r["name"]
        own, waits = None if p else self._still_in(r["token"]), self._room_for_new() <= 0  # own: back while the hand they left in still runs, so that is their name
        if any(same_name(q.name, name) for q in self.people.values() if q is not own and (q.token or not waits)):
            raise Refused("name_taken")
        if not waits and m.seat is not None and m.seat in {q.seat for q in self.people.values()}:
            raise Refused("seat_taken")
        old, left = self._last_line(r["token"]) or line, self._still_in(r["token"])
        back = self._behind(left) or None if left else old and self._back_with(old)
        if back and m.stack not in (None, back):
            raise Refused("comes_back")
        if p and not back and not self.only and r.get("limit") and (m.stack or r["stack"]) > r["limit"]:
            raise Refused("own_limit")
        if waits:
            return self._in_line(p, r, m, name, now)
        self._name_for(name, r["token"], now)
        del self.requests[r["id"]]
        self.declined.pop(r["token"], None)
        self._take_seat(p, r, m, name, now, by=p and p.id)

    def _take_seat(self, p: Person | Watcher | None, r: dict, m: Approve, name: str, now: float, by: str | None) -> None:
        """At once, or from the wait list. `r`: what they asked for. `m`: what the host, `p`, made of it. `by` None: they had a seat tonight and asked nobody."""
        line = self._line_of(m.line) if m.line else None
        taken = {q.seat for q in self.people.values()}
        old, left = self._last_line(r["token"]) or line, self._still_in(r["token"])
        back = self._behind(left) or None if left else old and self._back_with(old)
        seat = next(s for s in range(SEATS) if s not in taken) if m.seat is None else m.seat
        new = self._seat(r["token"], name, seat, back or (0 if self.only else m.stack or r["stack"] if by else 0), r["pin"])
        self._watcher_seated(r["token"], new.id, now)
        if left:
            self.coming = {**self.coming, new.id: True}
        new.limit = r.get("limit")  # their own
        if limit := (m.limit or not self.credit and r.get("ask") and new.limit) if by else r.get("credit"):  # with a credit line the host has said how far anybody goes
            self.credits = {**self.credits, new.id: limit}
        self._record_join(new, now, by=by or new.id, resumes=self._resume_line(new, now))
        if yes := [terms for terms in self._asks().values() if terms in r.get("sides", [])]:  # they were told, and taking the seat is their yes
            self._answers(new, yes, True, now)
        self._say(now, f"{new.name} {'joined' if by else 'is back'}" + (" with ¤" if not self.only else ""), *([new.stack] if not self.only else []))
        self.went = _without(self.went, r["token"])
        if line in self.gone:  # not if it was their browser's anyway
            self._do_merge(p, Merge(line=line["person"], into=new.id), now)

    def _behind(self, p: Person) -> int:
        """Of somebody in the running hand: what is in front of them now."""
        view = self.hand.view(None)  # poker, a round with a bank or open-face
        return next((s["stack"] for s in view["players"] if s["seat"] == p.seat), 0)

    def _twin_request(self, r: dict) -> bool:
        """Is somebody else at the door under the same name?"""
        return not r["replaces"] and any(x is not r and not x["replaces"] and same_name(x["name"], r["name"]) for x in self.requests.values())

    def _do_decline(self, p: Person, m: Decline, now: float) -> None:
        r = self.requests.get(m.request)
        if not r:
            raise Refused("no_request")
        if m.same and not self._twin_request(r):
            raise Refused("illegal")
        del self.requests[r["id"]]
        if not m.same: self._refuse(r["token"], now + (DECLINE_WAIT if not self.declined.get(r["token"], (0,))[0] else DECLINED_AGAIN), count=1)
        self._record(now, "decline", request=r["id"], by=p.id)

    def _do_kick(self, p: Person, m: Target, now: float) -> None:
        if w := self.watchers.get(m.person):
            return self._kick_watcher(p, w, now)
        target = self._target(m.person)
        if target is p:
            raise Refused("invalid")
        self._refuse(target.token, now + KICK_WAIT, count=0, kicked=True)
        self._say(now, f"{target.name} was removed by the host")
        self._record(now, "kick", person=target.id, by=p.id)
        self._remove(target, now)

    def _do_set_stack(self, p: Person, m: SetStack, now: float) -> None:
        target = self._target(m.person)
        self.coming, self.no_chips = _without(self.coming, target.id), _without(self.no_chips, target.id)  # the host's word
        self.adding = _without(self.adding, target.id)  # the total is the later word
        self._record(now, "set_stack", person=target.id, stack=m.stack, by=p.id)
        if self._in_hand(target):
            target.new_stack = m.stack
        else:
            self._set_chips(target, m.stack, now, "set_stack")
        self._say(now, f"Host set {target.name}'s stack to ¤", m.stack)

    def _do_add_stack(self, p: Person, m: AddStack, now: float) -> None:
        """So many chips more, whatever they win or lose until they come. A buy-in the host makes for them, so their own limit holds."""
        target = self._target(m.person)
        if m.amount:
            self._check_room(target, m.amount)
            if self._past_limit(target, m.amount + self._promised(target) + (target.rebuy["amount"] if target.rebuy and target.rebuy["approved"] else 0)):
                raise Refused("own_limit")
        self._record(now, "add_stack", person=target.id, amount=m.amount, by=p.id)
        if m.amount is None:
            self.adding, target.new_stack = _without(self.adding, target.id), None
            return
        self.no_chips = _without(self.no_chips, target.id)
        self.adding = {**self.adding, target.id: self.adding.get(target.id, 0) + m.amount}
        if not self._in_hand(target) and target.id not in self.coming:  # who is back before their last hand is over gets what they left with first
            self._land_added(target, now)

    def _land_added(self, p: Person, now: float) -> None:
        """Nothing about it is public before this. What they won, or a debt, may leave less room than there was."""
        amount = int(min(self.adding.get(p.id, 0), MAX_CHIPS - p.stack, self._bankroll_left(p)))
        self.adding = _without(self.adding, p.id)
        if amount > 0:
            self._set_chips(p, p.stack + amount, now, "added")
            self._say(now, f"Host added ¤ to {p.name}'s stack", amount)

    def _do_merge(self, p: Person, m: Merge, now: float) -> None:
        """Two lines of one person. The server cannot know that they are, so the host says so. No chips move at the table."""
        line = self._line_of(m.line)
        into = self.people.get(m.into) or self._line_of(m.into)
        if into is line:
            raise Refused("invalid")
        if isinstance(into, Person) and not into.token:
            raise Refused("no_line")  # their hand is still running
        name = into.name if isinstance(into, Person) else into["name"]
        # What they had set aside for a side game goes on with whoever they are now, also if this is undone.
        kept = {**line, "stack": line["stack"] - self.aside.get(m.line, 0)}
        entry = {"line": kept, "into": m.into, "added": not isinstance(into, Person), **({"side": n} if (n := self.side_in.get(m.line)) else {}), **({"beside": n} if (n := self._beside_nets(m.line)) else {})}
        if entry["added"]:  # to undo which of the two was the last
            entry["last"] = {k: into[k] for k in LAST if k in into}
        for x in self.merged[:max(0, len(self.merged) + 1 - MAX_GONE)]:  # too long ago to be undone
            self._payments_follow(x["line"]["person"], x["into"])
        self.merged = [*self.merged, entry][-MAX_GONE:]
        self._join_lines(line, m.into, now, by=p.id)
        self._say(now, f"{p.name} joined two ledger lines: {line['name']} and {name}")

    def _do_unmerge(self, p: Person, m: Unmerge, now: float) -> None:
        entry = next((x for x in self._undoable() if x["line"]["person"] == m.line), None)
        if not entry:
            raise Refused("no_line")
        line, into = entry["line"], entry["into"]
        bought_in, stack = line["bought_in"], line["stack"] if entry["added"] else 0
        self._change_line(into, -bought_in if entry["added"] else line["stack"] - bought_in, -stack)
        if entry["added"] and "last" in entry:
            self.gone = [{**{k: v for k, v in g.items() if k not in LAST}, **entry["last"]} if g["person"] == into else g for g in self.gone]
        self.merged = [x for x in self.merged if x is not entry]
        if side := entry.get("side"):
            self.side_in = {k: n for k, n in {**self.side_in, line["person"]: side, into: self.side_in.get(into, 0) - side}.items() if n > 0}
        self._beside_part(line["person"], into, entry.get("beside", {}))
        theirs = self._tokens(line)
        if into in self.browsers:
            self.browsers = {**self.browsers, into: [x for x in self.browsers[into] if x not in theirs]}
        left = self.people.get(into)
        left = (left.name, left.bought_in, left.stack) if left else tuple(self._line_of(into)[k] for k in ("name", "bought_in", "stack"))
        self._record(now, "unmerge", person=line["person"], name=line["name"], bought_in=line["bought_in"], stack=line["stack"],
                     into=into, into_bought_in=left[1], into_stack=left[2], side=entry.get("side", 0), beside=entry.get("beside", {}), by=p.id)
        self._add_gone(line)
        self._say(now, f"{p.name} took two ledger lines apart again: {line['name']} and {left[0]}")

    def _free_to(self, p: Person) -> float:
        """Up to how much in all they may buy in without asking. Their own limit comes on top, see _past_limit."""
        # Without a line even who has taken more off the table than they brought asks: `bought_in` can be below 0.
        return float("inf") if p.id == self.host or p.id in self.bots else max(self.credit, self.credits.get(p.id, 0)) or float("-inf")

    def _past_limit(self, p: Person, amount: int, limit: int | None = None) -> bool:
        limit = limit or p.limit
        return bool(limit) and p.bought_in + self._held(p) + self.adding.get(p.id, 0) + amount > limit

    def _bankroll_left(self, p: Person) -> float:
        """What a debt may still bring in: nothing stops it but their own limit."""
        return max(0, p.limit - p.bought_in - self._held(p)) if p.limit else float("inf")

    def _can_pay(self, p: Person) -> int | None:
        """The most they can lose: their stack and what their limit leaves. None: they set none. SECRET, as it tells the limit."""
        return p.stack + self._bankroll_left(p) if p.limit else None

    def _from_bankroll(self, p: Person, amount: int, now: float) -> None:
        """A buy-in for what they owe in a side game or lost to a bank beyond their stack. Nobody is asked: it is a debt and no rebuy."""
        self._set_chips(p, p.stack + amount, now, "side")
        self.side_in = {**self.side_in, p.id: self.side_in.get(p.id, 0) + amount}

    def _promised(self, p: Person) -> int:
        """What their bankroll already stands behind, besides what the host adds after the hand: a bet or the bank in the round that runs, or money for cards they saw or on a colour. Side games they have said yes to, whatever their limit."""
        r = self.round_now
        return max(0, r.at_stake(p.seat) - p.stack) if r and r.purses and self._in_hand(p) else self._see_owed(p)

    def _set_limit(self, p: Person, limit: int | None) -> None:
        if limit and limit < (p.limit or float("inf")) and limit < p.bought_in + self._held(p) + self.adding.get(p.id, 0) + self._promised(p):
            raise Refused("limit_in_play")
        if self.deal_now and self._in_hand(p) and (limit or float("inf")) < (p.limit or float("inf")):
            raise Refused("limit_in_play")  # what they lose is only known at the end, and may need all of it
        p.limit = limit
        if (r := self.round_now) and r.purses and self._in_hand(p):
            r.purses[p.seat] = self._can_pay(p)

    def _do_rebuy(self, p: Person, m: Rebuy, now: float) -> None:
        if p.rebuy:
            raise Refused("rebuy_open")
        amount = min(m.amount, self._match_gap(p)) if m.match else m.amount
        self._check_room(p, amount)
        if self._has(p) >= self._buy_top(p):
            raise Refused("buy_full")
        outside = self._outside(p, amount)
        if outside and p.id == self.host:
            raise Refused("buy_range")  # they can set a stack by hand, and everybody reads that
        if self._past_limit(p, amount, m.limit):
            raise Refused("own_limit")
        free, asks = self._free_to(p), m.limit if m.ask and not self.credit else None
        within, asks = p.bought_in + self._held(p) + amount <= free and not outside, asks if asks and asks > free else None
        if m.limit:
            self._set_limit(p, m.limit)
            self.raises.pop(p.id, None)  # the newer word counts
            if within and asks:  # the chips need no yes, the rest does
                self.raises[p.id] = {"limit": asks, "at": now}
        at = now if self.hand or self.next_at is None else max(now, self.next_at)  # while the end is still shown the host's page keeps quiet about it: their time to answer runs from after it
        self.no_chips = _without(self.no_chips, p.id)
        p.rebuy = {"amount": amount, "at": at, "limit": None if within else asks, "approved": within, "auto": within, "match": m.match}
        self._record(now, "rebuy", person=p.id, amount=amount, limit=m.limit)
        if not self.hand:
            self._land_rebuy(p, now)

    def _do_rebuy_cancel(self, p: Person, m: Empty, now: float) -> None:
        if not p.rebuy:
            raise Refused("no_rebuy")
        p.rebuy = None
        self._record(now, "rebuy_cancel", person=p.id)

    def _do_rebuy_answer(self, p: Person, m: RebuyAnswer, now: float) -> None:
        target = self._target(m.person)
        if target is p and p.id != self.host:
            raise Refused("forbidden")  # a co-host must not give themselves chips
        if not target.rebuy or target.rebuy["approved"]:
            raise Refused("no_rebuy")  # also the second click, or the second of two approvers
        if not m.ok:
            self.no_chips = {**self.no_chips, target.id: {"amount": target.rebuy["amount"], "by": None if p.id == self.host else p.name, "until": now + NO_CHIPS}}
            target.rebuy = None
            self._record(now, "rebuy_answer", person=target.id, ok=False, amount=None, by=p.id)
            return
        amount = m.amount or target.rebuy["amount"]
        if amount > target.rebuy["amount"] and p.id != self.host:
            raise Refused("forbidden")
        self._check_room(target, amount)
        if self._past_limit(target, amount):
            raise Refused("own_limit")  # not even the host
        if target.rebuy.get("limit"):
            self.credits = {**self.credits, target.id: target.rebuy["limit"]}
        target.rebuy = {**target.rebuy, "amount": amount, "approved": True, "limit": None, "match": target.rebuy.get("match", False) and amount == target.rebuy["amount"]}
        self._record(now, "rebuy_answer", person=target.id, ok=True, amount=amount, by=p.id)
        if not self.hand:
            self._land_rebuy(target, now)

    def _do_bankroll(self, p: Person, m: Bankroll, now: float) -> None:
        """Their own limit, so it counts at once, up and down. Only with `ask` is the host asked whether they may buy up to it without asking;
        without it a question that waits is taken back. With a credit line that is said already. It changes what may be bought later, never chips, so also in the middle of a hand."""
        if m.limit and m.limit < p.bought_in and m.limit != p.limit:
            raise Refused("below_bought_in")
        if p.rebuy and m.limit and m.limit != p.limit and self._past_limit(p, p.rebuy["amount"], m.limit):
            raise Refused("rebuy_waits")
        asks = m.ask and bool(m.limit) and not self.credit and m.limit > self._free_to(p)
        self._set_limit(p, m.limit)
        self.raises.pop(p.id, None)
        if p.rebuy:
            p.rebuy = {**p.rebuy, "limit": None}
        if asks:
            self.raises[p.id] = {"limit": m.limit, "at": now}
        self._record(now, "bankroll", person=p.id, limit=m.limit, asks=asks)

    def _do_credit(self, p: Person, m: Credit, now: float) -> None:
        target = self._target(m.person)
        if target is p:
            raise Refused("invalid")  # a host asks nobody
        self.credits = {**_without(self.credits, target.id), **({target.id: m.limit} if m.limit else {})}
        self._record(now, "credit", person=target.id, limit=m.limit, by=p.id)
        self._let_through(now)

    def _let_through(self, now: float) -> None:
        """What waits for a yes and needs none any more, now that the host allows more."""
        for q in self.people.values():
            free = self._free_to(q) if q.id != self.host else float("-inf")  # a new host answers what they asked for before themselves
            if q.rebuy and not q.rebuy["approved"] and q.bought_in + self._held(q) + q.rebuy["amount"] <= free and not self._outside(q, q.rebuy["amount"]):
                if (q.rebuy.get("limit") or 0) > free:
                    self.raises[q.id] = {"limit": q.rebuy["limit"], "at": q.rebuy["at"]}
                q.rebuy = {**q.rebuy, "approved": True, "limit": None, "auto": True}
                self._record(now, "rebuy_answer", person=q.id, ok=True, amount=q.rebuy["amount"], by=self.host)
                if not self.hand:
                    self._land_rebuy(q, now)
            if q.id in self.raises and self.raises[q.id]["limit"] <= free:
                del self.raises[q.id]

    def _do_bankroll_answer(self, p: Person, m: BankrollAnswer, now: float) -> None:
        target = self._target(m.person)
        if target is p:
            raise Refused("forbidden")  # a co-host must not give it to themselves
        if self.raises.get(target.id, {}).get("limit") != m.limit:
            raise Refused("no_request")
        del self.raises[target.id]
        if m.ok:
            target.limit, self.credits = m.limit, {**self.credits, target.id: m.limit}
        self._record(now, "bankroll_answer", person=target.id, ok=m.ok, limit=m.limit, by=p.id)

    def _do_start(self, p: Person, m: Empty, now: float) -> None:
        if p.id != self.host and self.status != "paused":
            raise Refused("forbidden")  # a stand-in resumes, never starts
        if self.status == "playing":
            return
        if self.done:
            raise Refused("done")  # its last hand has been played
        if len(self._ready()) < 2:
            raise Refused("need_players")
        self.status = "playing"
        if self.closing and self.closing["over"]:
            self.closing = None  # they play on
        self._record(now, "start", by=p.id)
        if not self.hand and not self.held and not self.flip:  # a flip that is still asked comes first
            self._deal(now)
        self._schedule(now)

    def _do_pause(self, p: Person, m: Empty, now: float) -> None:
        if self.status == "playing":
            self.status = "paused"
            self.next_at = None
            self._record(now, "pause", by=p.id)

    def _do_settings(self, p: Person, m: Settings, now: float) -> None:
        if m.games and len(self.people) > _seats(m.games):
            raise Refused("too_many_players")
        side, amount, squids = (new if new is not None else self.new_settings.get(key, getattr(self, key))
                                for key, new in (("side", m.side), ("side_amount", m.side_amount), ("squids", m.squids)))
        if side != "off" and not _payable(amount, squids):
            raise Refused("invalid")
        if m.rake and self.practice:
            raise Refused("illegal")
        least, most = (new if new is not None else self.new_settings.get(key, getattr(self, key)) for key, new in (("buy_min", m.buy_min), ("buy_max", m.buy_max)))
        if most and least > most:
            raise Refused("invalid")
        asked = m.model_dump(exclude_none=True)
        if m.names is not None or m.games:
            games = asked.get("games", self.new_settings.get("games", self.games))
            names = _named({**self.own_names, **self.new_settings.get("names", {}), **(m.names or {})}, games)
            m = m.model_copy(update={"names": names}) if names or m.names is not None else m
        choice, draw, games, bomb = (asked.get(key, self.new_settings.get(key, getattr(self, key))) for key in ("choice", "draw", "games", "bomb"))
        if choice == RANDOM and (why := _undrawable(draw, games, bomb)):
            raise Refused(why)
        before = {key: self.new_settings.get(key, getattr(self, key)) for key in TOLD}
        if m.cents and not self.cents:
            self._to_cents(m, now)
        asks = self._asks()
        self.new_settings.update({k: v for k, v in m.model_dump(exclude_unset=True, exclude={"cents"}).items() if v is not None or k in ("act_seconds", "pick_seconds")})
        self._answers(p, [terms for game, terms in self._asks().items() if terms != asks.get(game)], True, now)  # who sets it is in
        self._record(now, "settings", **m.model_dump(exclude={"cents"}), by=p.id)
        self._tell_settings(p, before, now)
        if not self.hand:
            self._apply_settings(now)

    def _to_cents(self, m: Settings, now: float) -> None:
        """Only before the first hand: no cards, history or side game holds an amount yet. The usual stack becomes 100 of the new big blinds, any other keeps its worth."""
        if self.hand_number or self.hand or self.flip or self._besides_open() or any(self.beside_net.values()):
            raise Refused("cents_late")
        if not m.stakes:
            raise Refused("invalid")
        usual, new = self.starting_stack, min(MAX_CHIPS, 100 * m.stakes["big_blind"])

        def worth(n: int | None) -> int | None:
            return new if n == usual else n and n * 100
        people = list(self.people.values())
        if any(n and n != usual and n * 100 > MAX_CHIPS for q in people for n in (q.stack, q.bought_in)):
            raise Refused("too_many_chips")
        for q in people:
            q.stack, q.bought_in = worth(q.stack), worth(q.bought_in)
            q.limit = q.limit and max(q.bought_in, min(MAX_CHIPS, q.limit * 100))
            if q.rebuy:
                q.rebuy = {**q.rebuy, "amount": min(MAX_CHIPS, worth(q.rebuy["amount"])), "limit": q.rebuy.get("limit") and min(MAX_CHIPS, q.rebuy["limit"] * 100)}
        self.raises = {pid: {**r, "limit": min(MAX_CHIPS, r["limit"] * 100)} for pid, r in self.raises.items()}
        self.credit, self.credits = min(MAX_CHIPS, self.credit * 100), {pid: min(MAX_CHIPS, n * 100) for pid, n in self.credits.items()}
        for g in self.gone:  # nobody has won or lost anything
            g["stack"], g["bought_in"] = g["stack"] * 100, g["bought_in"] * 100
            if "back" in g:
                g["back"] *= 100
        self.merged = [{**x, "line": {**x["line"], "stack": x["line"]["stack"] * 100, "bought_in": x["line"]["bought_in"] * 100,
                                                    **({"back": x["line"]["back"] * 100} if "back" in x["line"] else {})},
                         **({"last": {**x["last"], "back": x["last"]["back"] * 100}} if "back" in x.get("last", {}) else {})} for x in self.merged]
        self.payments = [{**x, "amount": x["amount"] * 100} for x in self.payments]
        for q in self.requests.values():
            q["stack"], q["limit"] = min(MAX_CHIPS, worth(q["stack"])), q["limit"] and min(MAX_CHIPS, q["limit"] * 100)
        self._line_to_cents(worth, MAX_CHIPS)
        self.went = {k: {**x, **{what: x[what] and min(MAX_CHIPS, x[what] * 100) for what in ("limit", "credit")}} for k, x in self.went.items()}
        self.stakes = {k: v * 100 for k, v in self.stakes.items()}
        self.rake_cap = min(MAX_CHIPS, self.rake_cap * 100)
        before = self._asks()
        self.side_amount = min(MAX_CHIPS // 24, self.side_amount * 100)
        self._buying_to_cents(MAX_CHIPS)
        self.bounty_card, self.hot_streak = min(MAX_CHIPS, self.bounty_card * 100), min(MAX_CHIPS, self.hot_streak * 100)
        self.ofc_point = min(MAX_CHIPS, self.ofc_point * 100)
        self.red_black_amount = min(MAX_CHIPS, self.red_black_amount * 100)
        self.colours_kept = {pid: [colour, cost * 100] for pid, (colour, cost) in self.colours_kept.items()}
        if self.ofc_next:
            self.ofc_next = {**self.ofc_next, "point": self.ofc_next["point"] * 100}
        same = {terms: self._asks()[game] for game, terms in before.items()}  # the same chips in another unit: nobody is asked again
        self.said = {pid: {same[terms]: ok for terms, ok in said.items() if terms in same} for pid, said in self.said.items()}
        self.on = {game: same[terms] for game, terms in self.on.items()}
        if self.house_next:
            self.house_next = {k: v if k in ("game", "sides") else v * 100 for k, v in self.house_next.items()}
        self.starting_stack, self.cents = new, True
        self._record_snapshot(now)
        self._say(now, "The table plays with cents now. The usual buy-in is ¤", new)

    def _do_transfer(self, p: Person, m: Target, now: float) -> None:
        self._make_host(self.watchers.get(m.person) or self._no_bot(self._target(m.person)), now, by=p.id)

    def _do_take_host(self, p: Person, m: Empty, now: float) -> None:
        self._say(now, f"{(self.people.get(self.host) or self.watchers[self.host]).name} has not been here for a day")
        self._make_host(p, now, by=p.id)

    def _do_cohost(self, p: Person, m: CoHost, now: float) -> None:
        target = self._no_bot(self._target(m.person)) if m.person is not None else None
        if target is p:
            raise Refused("invalid")
        self.cohost = target.id if target else None
        self._record(now, "cohost", person=self.cohost, by=p.id)

    def _do_lock(self, p: Person, m: Lock, now: float) -> None:
        self.locked = m.locked
        self._record(now, "lock", locked=m.locked, by=p.id)

    def _do_unlock_pin(self, p: Person, m: Target, now: float) -> None:
        target = self._target(m.person)
        target.pin_tries, target.pin_locked_until = 0, 0
        self._record(now, "unlock_pin", person=target.id, by=p.id)

    # --- people ---

    def _target(self, person_id: str) -> Person:
        p = self.people.get(person_id)
        if not p or not p.token:
            raise Refused("no_person")
        return p

    def _no_bot(self, p: Person) -> Person:
        if p.id in self.bots:
            raise Refused("invalid")
        return p

    def _seat(self, token: str, name: str, seat: int, stack: int, pin: list[str] | None) -> Person:
        self.joins += 1
        p = Person(secrets.token_hex(8), token, name, seat, stack, self.joins, self.bank_seconds, pin)
        self.people[p.id] = p
        self._remember(token)
        return p

    def _check_room(self, p: Person, amount: int) -> None:
        if (p.stack if p.new_stack is None else p.new_stack) + self.adding.get(p.id, 0) + amount > MAX_CHIPS:
            raise Refused("too_many_chips")

    def _set_chips(self, p: Person, stack: int, now: float, why: str) -> None:
        change = stack - p.stack
        p.set_chips(stack)
        self._record(now, "chips", person=p.id, why=why, change=change, stack=p.stack, bought_in=p.bought_in)

    def _land_rebuy(self, p: Person, now: float) -> None:
        """Only between hands. Nothing about a rebuy is public before this."""
        if not p.rebuy or not p.rebuy["approved"]:
            return
        if limit := p.rebuy.get("limit"):  # approved by a version that kept it until the chips came
            p.limit, self.credits = limit, {**self.credits, p.id: limit}
        if not p.stack and p.timed_out:
            self._back_in(p, now)
        if p.rebuy.get("auto") and p.id != self.host and self._outside(p, p.rebuy["amount"]) == "below":  # broke since, and this is too little to start again with
            p.rebuy = {**p.rebuy, "approved": False, "auto": False}
            return
        # The hand, a debt or the host may have added chips since it was approved, and a rebuy never goes past their own limit.
        was, p.rebuy = p.rebuy, None
        most = min(was["amount"], max(0, MAX_CHIPS - p.stack), self._bankroll_left(p))
        amount = self._comes_to(p, was, most)
        self._note_buy(p, "match" if was.get("match") else "rebuy", was["amount"], amount)
        if most and not amount:
            return  # they have won enough since. Only they are told
        self._set_chips(p, p.stack + amount, now, "rebuy")
        if amount:
            self._say(now, f"{p.name} rebought ¤", amount)
        elif p.stack >= MAX_CHIPS:  # that somebody's own limit stopped it is nobody else's business
            self._say(now, f"{p.name} is at the chip limit, so the rebuy was dropped")

    def _close_line(self, p: Person, now: float) -> None:
        stack = p.stack + self.aside.get(p.id, 0)
        self._record(now, "out", person=p.id, name=p.name, stack=stack, bought_in=p.bought_in)
        line = {"person": p.id, "name": p.name, "bought_in": p.bought_in, "stack": stack, "token": p.was, "bank": p.bank,
                "back": stack, "left_at": now}  # `stack` may grow by joining lines. This is what they come back with
        self._add_gone(line)
        # They left in a hand and the same browser took a seat before it was over. Not somebody who was in that hand too.
        back = next((q for q in self.people.values() if q.token in self._tokens(line) and self.dealt.get(q.seat) != q.id), None)
        if back:
            back.bank = min(back.bank, p.bank)
            chips = self._back_with(line)
            self._join_lines(line, back.id, now, by=None)
            self._follow(p.id, back.id)
            if back.id in self.coming and chips:
                self._set_chips(back, chips, now, "back")
            self.coming = _without(self.coming, back.id)

    def _add_gone(self, line: dict) -> None:
        self.gone = [*self.gone, line]
        if len(self.gone) > MAX_GONE:
            a, b = self.gone[:2]
            self._payments_fold({a["person"], b["person"]})
            self.gone = [{"person": "earlier", "name": "Earlier players", "token": None,
                          **{k: a[k] + b[k] for k in ("bought_in", "stack")}}, *self.gone[2:]]
            self.merged = [x for x in self.merged if x["into"] not in (a["person"], b["person"])]
            if side := sum(self.side_in.get(g["person"], 0) for g in (a, b)):
                self.side_in = {**{k: n for k, n in self.side_in.items() if k not in (a["person"], b["person"])}, "earlier": side}
            for x in (a, b):
                self._beside_follow(x["person"], "earlier")
            self.browsers = {k: v for k, v in self.browsers.items() if k not in (a["person"], b["person"])}

    def _line_of(self, person_id: str) -> dict:
        line = next((g for g in self.gone if g["person"] == person_id != "earlier"), None)
        if not line:
            raise Refused("no_line")
        return line

    def _tokens(self, line: dict) -> set[str]:
        return {x for x in (line.get("token"), *self.browsers.get(line["person"], [])) if x}

    def _own_token(self, p: Person) -> None:
        """A browser counts for the last seat it took, not for one that somebody else at the table moved away from it."""
        self.browsers = {k: [x for x in v if x != p.token] if k in self.people and self.people[k].token else v for k, v in self.browsers.items()}

    def _change_line(self, person_id: str, bought_in: int, stack: int) -> None:
        if person_id in self.people:
            self.people[person_id].bought_in += bought_in
        else:
            self.gone = [{**g, "bought_in": g["bought_in"] + bought_in, "stack": g["stack"] + stack} if g["person"] == person_id else g for g in self.gone]

    def _join_lines(self, line: dict, into: str, now: float, by: str | None) -> None:
        """Two lines of people who left are added up. At the table the chips somebody left with come off what they brought back,
        as when they return in the same browser: their stack in the ledger stays the one in front of them."""
        seated = into in self.people
        if not seated:  # they come back with what they left with last
            last = max(self._line_of(into), line, key=lambda g: g.get("left_at", 0))
            last = {"back": last.get("back", last["stack"]), "left_at": last.get("left_at", 0), "free": last.get("free", False)}
            self.gone = [{**g, **last} if g["person"] == into else g for g in self.gone]
        self.gone = [g for g in self.gone if g is not line]
        self._change_line(into, line["bought_in"] - (line["stack"] if seated else 0), line["stack"])
        self._take_place(line["person"], into)
        seats = {q.token for q in self.people.values()}  # a browser somebody sits at counts for them, once they leave
        self.browsers = {**self.browsers, into: sorted({*self.browsers.get(into, []), *self._tokens(line)} - seats)}
        self._record(now, "merge", person=line["person"], into=into, by=by)

    def _follow(self, old: str, new: str) -> None:
        """The line `old` goes on as `new`, for good."""
        self.merged = [{**x, "into": new, "added": False} if x["into"] == old else x for x in self.merged]
        self._likes_follow(old, new)
        self._payments_follow(old, new)
        self.browsers = {**{k: v for k, v in self.browsers.items() if k != old}, new: sorted({*self.browsers.get(new, []), *self.browsers.get(old, [])})}

    def _undoable(self) -> list[dict]:
        """Not one inside a line that was itself put into another: that one comes first."""
        here = {*self.people, *(g["person"] for g in self.gone)}
        return [x for x in self.merged if x["into"] in here]

    def _lines_of(self, token: str) -> list[dict]:
        return [g for g in self.gone if token in self._tokens(g)]

    def _resume_line(self, p: Person, now: float) -> str | None:
        """The same browser: one line, whatever name they use now, with what they took away last time taken off what they brought."""
        old, lines = None, self._lines_of(p.token)  # more than one only from before the name stopped mattering, after a move to this browser, or after the host took lines apart
        if lines:
            into = lines[-1]["person"]
            p.bank = min(p.bank, *(x.get("bank", p.bank) for x in lines))
            for line in lines[:-1]:
                self._join_lines(line, into, now, by=None)
                self._follow(line["person"], into)
            old = self._line_of(into)  # as it is now, with the others in it. Not found by the browser: that is taken by now
            self.gone = [g for g in self.gone if g is not old]
            p.bought_in += old["bought_in"] - old["stack"]
            self._take_place(old["person"], p.id)
            self._follow(old["person"], p.id)
        self._own_token(p)
        return old and old["person"]

    def off_balance(self) -> int:
        """What all lines and the rake sum to. Always 0, but for tables where the fault below happened."""
        return self.raked + sum(p.stack + self.aside.get(p.id, 0) - p.bought_in for p in self.people.values()) + sum(g["stack"] - g["bought_in"] for g in self.gone)

    def mend(self, events: list[dict], now: float) -> bool:
        """The version of Dec 28 2026 could leave a line standing after somebody went on with it, when the browser had two: its result counted
        twice, and that of the other line not for them. `events`: the whole log. It is put right only if exactly one line did that."""
        off, here = self.off_balance(), {g["person"]: g for g in self.gone}
        twice = [(i, e) for i, e in enumerate(events) if e["event"] == "join" and e["resumes"] in here]
        if not off or len(twice) != 1:
            return False
        [(i, join)] = twice
        line, who = here[join["resumes"]], join["person"]
        for e in events[i + 1:]:  # whose line is that now?
            if e["event"] == "merge" and e["person"] == who:
                who = e["into"]
            elif e["event"] == "join" and e["resumes"] == who:
                who = e["person"]
        if who == line["person"] or who not in self.people and who not in here:
            return False
        self.gone = [g for g in self.gone if g is not line]
        self._change_line(who, off - (line["stack"] - line["bought_in"]), 0)
        self._payments_follow(line["person"], who)
        self._record_snapshot(now)  # the log goes on from the right lines
        name = self.people[who].name if who in self.people else here[who]["name"]
        self._say(now, f"The ledger counted a line of {name} twice. It is right again")
        return True

    def _take_place(self, old: str, new: str) -> None:
        """What `old` had set aside when they left goes with their line. At the table it puts them back in the round. So does what side games took from their bankroll."""
        if old in self.hosted:  # so nobody gets round the wait for the bank by leaving
            mine = self.hosted[old]
            self.hosted = {**{k: v for k, v in self.hosted.items() if k != old}, new: max(mine, self.hosted.get(new, mine), key=lambda x: (-x[0], x[1]))}
        if side := self.side_in.get(old):
            self.side_in = {**_without(self.side_in, old), new: self.side_in.get(new, 0) + side}
        self._beside_follow(old, new)
        if old not in self.aside:
            return
        n = self.aside.pop(old)
        self.aside[new] = self.aside.get(new, 0) + n
        self.round["people"].pop(old, None)
        if new in self.people:
            self.people[new].bought_in += n  # the whole line came off it, but these chips are still theirs
            self.round["people"].setdefault(new, 0)

    def _remember(self, token: str) -> None:
        self.played = [*(t for t in self.played if t != token), token][-MAX_REMEMBERED:]

    def _refuse(self, token: str, until: float, count: int, kicked: bool = False) -> None:
        times = self.declined.pop(token, [0, 0])[0] + count
        self.went = _without(self.went, token)
        self.declined[token] = [times, until]
        while len(self.declined) > MAX_REMEMBERED:
            del self.declined[next(iter(self.declined))]
        self.kicked = [t for t in self.kicked if t in self.declined and t != token] + [token] * kicked

    def _remove(self, p: Person, now: float) -> None:
        in_hand = self._in_hand(p)
        if self.see and p.id in (self.see["by"], self.see["to"]):
            self._see_end(now, least=self.see["to"] == p.id)
        p.was, p.token = p.token, None
        self._each("leaves", p, now)
        p.rebuy = p.new_stack = None
        self.adding = _without(self.adding, p.id)
        self.raises.pop(p.id, None)
        self.tops, self.bought = _without(self.tops, p.id), _without(self.bought, p.id)
        self.credits, self.coming = _without(self.credits, p.id), _without(self.coming, p.id)
        if self.streak and self.streak["person"] == p.id:
            self.streak = None
        self.online.discard(p.id)
        self.own.pop(p.id, None)
        self.put_out = _without(self.put_out, p.id)
        self._not_leaving(p.id)
        self.missed = _without(self.missed, p.id)
        self.fantasy = _without(self.fantasy, p.id)
        self.runs = _without(self.runs, p.id)
        self.said = _without(self.said, p.id)
        if self.cohost == p.id:
            self.cohost = None
        if in_hand and self._actor() is p:
            self._use_bank(p, now)
        if self._may_pass(p):
            self._use_bank(p, now, self.passing[p.id])
        if not in_hand:
            self._leave_round(p, now)
            self._close_line(p, now)
            del self.people[p.id]
            if not self.hand:  # else at its end: no chips move while cards are out
                self._round_check(now)
        left = [q for q in self.people.values() if q.token and q.id not in self.bots]
        if p.id == self.host and left:
            self._host_gets_up(p, False, now)
            self.host_left = True
        if in_hand and not self.closed:
            self._advance(now, moved=False)
        if self.closed:
            self.close(now, "empty")

    def close(self, now: float, why: str) -> None:
        if self.hand:
            self._record(now, "void", number=self.hand_number, hand=self.hand_id)
            self._see_pay(now, told=False)
        self._each("end", now, "closed")
        self._record(now, "close", why=why)

    def _make_host(self, p: Person | Watcher, now: float, by: str | None = None) -> None:
        if p.id == self.host:
            return
        self.host, self.host_left, self.host_tries = p.id, False, [0, 0.0]
        self.raises.pop(p.id, None)
        if self.cohost == p.id:
            self.cohost = None
        self._host_here(p.id in self.online, now)
        self._say(now, f"{p.name} is now the host")
        self._record(now, "host", person=p.id, by=by)

    @property
    def closed(self) -> bool:
        """Nobody has a seat, and the host does not watch either. Others who watch do not keep it open."""
        return not any(p.token and p.id not in self.bots for p in self.people.values()) and (self.host not in self.watchers or self.host_left)

    def set_online(self, person_id: str, here: bool, now: float) -> bool:
        """True if it changed something that must be stored."""
        if w := self.watchers.get(person_id):
            return self._watcher_online(w, here, now)
        if person_id not in self.people or here == (person_id in self.online):
            return False
        (self.online.add if here else self.online.discard)(person_id)
        if not here and self.hand and self.may_bend(person_id, self.hand_id):
            self.deadline = now  # nobody bends it any more: it turns over
        if person_id == self.host:
            self._host_here(here, now)
            if here and self.practice and self.only and not self.openface_game:
                self._face_practice(now)
                return True
            if here and self.practice and not self.only and (self.asleep or self.status == "waiting"):
                self.asleep = False
                self._do_start(self.people[person_id], Empty(), now)
                return True
        for r in self.requests.values():
            if here and r["replaces"] == person_id and r["ask_until"] is None:
                r["ask_until"] = now + ASK_SECONDS
        self.watch(now)
        p = self.people[person_id]
        if not here or not p.dropped and (p.stack or p.id not in self.tops):
            return False
        if p.dropped:
            self._back_in(p, now)
            self._record(now, "sit_in", person=p.id)
        self._schedule(now)
        return True

    # --- hands ---

    @property
    def turn_id(self) -> str | None:
        if not self.hand or self.hand.waiting in ("deal", "bids", "look", "throw", "river", "peel"):
            return None
        return f"{self.hand_id}:{self.hand.turn}"

    def _in_hand(self, p: Person) -> bool:
        return self.hand is not None and self.dealt.get(p.seat) == p.id

    def _actor(self) -> Person | None:
        return self.people[self.dealt[self.hand.to_act]] if self.hand and self.hand.to_act is not None else None

    def _ready(self) -> list[Person]:
        """Who is dealt in. Somebody new or back who has not said whether they are in the side games that run is not, until they do."""
        return sorted((p for p in self.people.values() if p.token and p.stack > 0 and not p.sitting_out and p.id not in self.going and not self._must_say(p)),
                      key=lambda p: p.seat)

    def _schedule(self, now: float, at: float | None = None) -> None:
        """`at`: when a hand has just ended, the time it needs to be seen. Otherwise the usual pause."""
        if self.done and not self.hand:
            self._end_game(now)
            return self.watch(now)
        self._close_round(now)
        self._sides_stop(now)
        if not self.hand and not self.flip and len(self._ready()) < 2:  # nothing will be dealt, so it is now or never
            self._top_ups(now)
        if self.status == "playing" and not self.hand and not self.flip and self.next_at is None and len(self._ready()) >= 2:
            self.next_at = at or max(now + self.clock.between_hands, self.own_until or 0)
        self._ask_choice(now)
        self.watch(now)

    def _broke(self) -> list[Person]:
        """Those who lost everything in the last hand and are still here. Not those who had nothing before it: they do not hold up the table."""
        return [p for p in sorted(self.people.values(), key=lambda p: p.seat)
                if self.dealt.get(p.seat) == p.id and p.token and not p.stack and p.id in self.online and not p.sitting_out and p.id not in self.going]

    def _deal_at(self) -> float | None:
        """When the next hand starts: `next_at`, or a little later while somebody may still get chips for it."""
        if self.next_at is None or self.hand:
            return self.next_at
        ask = self.next_at + self.clock.broke
        return max([self.next_at, *(max(self.next_at, min(p.rebuy["at"], ask)) + self.clock.chips if p.rebuy else ask for p in self._broke())])

    def _choices(self) -> list[str]:
        """The table's games with enough cards for those who would be dealt in."""
        return [g for g in self.games if game_of(g).takes(len(self._ready()) + len(self._broke()))]

    def _game_name(self, game: str, double: bool = False) -> str:
        return name_of(game, double, self.own_names.get(game))

    def _can_double(self, game: str | None) -> bool:
        return self.double and bool(game) and (any(game_of(g).double for g in self.games) if game == RANDOM else game_of(game).double)

    def _bomb_size(self, kind: bool | str = True) -> int | None:
        """Chips each, or with a die that says how much, chips for each point."""
        return max(1, round((1 if kind == "dice" and self.bomb_dice in ("pay", "both") else self.bomb) * self.stakes["big_blind"])) if self.bomb else None

    def _bomb_kind(self, asked: bool | str) -> bool | str:
        """What of a bomb somebody asked for can be dealt: the settings may have changed since."""
        return bool(asked and self.bomb) and ("dice" if asked == "dice" and self.bomb_dice != "off" else asked is True)

    def _bomb_for(self, game: str, kind: bool | str) -> bool | str:
        """Partners put in the same, so no die says how much."""
        return True if kind == "dice" and self.bomb_dice == "pay" and game_of(game).team else kind

    def _drawn_bomb(self) -> bool | str:
        """Which kind chance picks: with dice bombs on offer, half and half."""
        return "dice" if self.bomb_dice != "off" and secrets.randbelow(2) else True

    def _hand_name(self, game: str, double: bool, bomb: bool | str) -> str:
        """What the log says is dealt. With cards by number it is Hold'em, whatever game was picked."""
        bomb = self._bomb_for(game, bomb)
        if bomb == "dice" and self.bomb_dice in ("cards", "both"):
            return name_of("nlhe", double) + ", dice bomb"
        return self._game_name(game, double) + ("" if not bomb else ", dice bomb" if bomb == "dice" else ", bomb pot")

    def _next_button(self, players: list[Person]) -> Person:
        return next((p for p in players if p.seat > self.button), players[0])

    @property
    def _dealers_choice(self) -> bool:
        return self.choice in ("hand", "orbit")

    def _draw_due(self) -> bool:
        """With "random": is the next deal a game that has not been drawn? Also when more people sit there than the last one has cards for."""
        return self.choice == RANDOM and not self.hand and (not (self.chooser or self.hands_in_game) or self.games[self.game_index] not in self._choices())

    def _draw_for_all(self, now: float, dealing: bool) -> None:
        """"random": the same draw as for somebody who picks a random game, but against what the table played last, and for `rotate_every` hands."""
        games = self._choices()
        if self.status != "playing" or self.hand or self.flip or len(self._ready()) < 2 or not games or not self._draw_due():
            return
        if not dealing:
            self.drawing = True
            return
        was = self.games[self.game_index]
        if self.draw == "double_bombs":
            games = [g for g in games if game_of(g).double or game_of(g).two] or games
        game = draw_game(games, next((h["game"] for h in reversed(self.history) if h.get("kind") != "flip"), None), self._weights())
        self.game_index, self.hands_in_game, self.chooser = self.games.index(game), 0, RANDOM
        bomb = self.draw in ("bombs", "double_bombs") or self.draw == "all" and secrets.randbelow(BOMB_IN) == 0
        double = game_of(game).double and (self.draw == "double_bombs" or self.draw == "all" and secrets.randbelow(BOARDS_IN) == 0)
        bomb = bomb and self._drawn_bomb()
        self.bombing, self.doubling = bomb, double
        if len(games) == 1 and game == was and not bomb and not double:
            return  # nothing to tell
        self._record(now, "choice", person=None, game=game, bomb=bomb, double=double, by="random")
        self._say(now, f"Random game: {self._hand_name(game, double, bomb)}")

    def _picks_soon(self) -> str | None:
        """Who is asked for the next game after the hand or round that runs, as far as the seats say it now. They may as well pick while they wait."""
        if not self._dealers_choice or self.status != "playing" or not self.hand or getattr(self.hand, "flip", None):
            return None
        players = sorted((p for p in self.people.values() if p.token and not p.sitting_out and p.id not in self.going and (p.stack or self._in_hand(p))), key=lambda p: p.seat)
        if len(players) < 2:
            return None
        p = self._next_button(players)
        return p.id if self._asks_now(p) else None

    def _asks_now(self, p: Person) -> bool:
        """With "orbit": has the button been once around, so that it gets to, or over, the seat of the last choice?"""
        return self.choice != "orbit" or self.orbit is None or (self.orbit - self.button - 1) % SEATS <= (p.seat - self.button - 1) % SEATS

    def _ask_choice(self, now: float, dealing: bool = False) -> None:
        """Dealer's choice: ask whoever gets the button, or stop asking when it is not the time. Who is asked stays asked, also when
        somebody sits down before them, until they leave or sit out: then it goes to the next one. Who has picked a game ahead is
        not asked, and may change it until the deal, which uses it."""
        players, self.drawing, self.ahead = self._ready(), False, None
        if self._ofc_only(now, players):
            self.choosing = None
            return  # every hand is open-face: nothing to pick or draw
        if self.choice == RANDOM:
            self.choosing = None
            return self._draw_for_all(now, dealing)
        if self.choice == "off" or self.chooser or self.status != "playing" or self.hand or self.flip or len(players) < 2 \
                or len(self._choices()) < (1 if self.bomb or self.house or self.ofc == "on" or self.build == "all" or any(map(self._can_double, self._choices())) else 2):
            self.choosing = None
            return
        if self.choosing and any(p.id == self.choosing["person"] for p in players):
            return
        p = next((p for p in players if p.id == self.kept), None) or self._next_button(players)
        if not self._asks_now(p):
            self.choosing = None
            return
        if p.pick and (p.pick["game"] in (*self._choices(), RANDOM) or self._builds(p, p.pick["game"]) or p.pick.get("was_own") and game_of(p.pick["game"]).takes(len(players))):
            self.choosing, self.drawing = None, p.pick["game"] == RANDOM and not dealing
            self.ahead = None if dealing or p.id == self.kept else p.id  # `kept`: they were asked a moment ago and said random
            if dealing:
                chance = p.pick["game"] == RANDOM
                game = draw_game(self._choices(), self.picked.get(p.id), self._weights()) if chance else p.pick["game"]
                self.game_index, self.bombing = self._put_on(game, p.pick.get("name")), self._bomb_kind(p.pick["bomb"])
                self.doubling = p.pick.get("double", False) and self._can_double(game)  # one saved before there were two boards has no word for it
                p.pick = {k: v for k, v in p.pick.items() if k != "was_own"} if p.pick["always"] else None
                self.choosing = {"person": p.id, "deadline": now}
                self._chosen(now, "random" if chance else "ahead")
            return
        if self._house_wait(p) and len(self._choices()) < 2 and not self.bomb and not any(map(self._can_double, self._choices())):
            self.choosing = None  # only the bank could be chosen, and not by them yet
            return
        start = self._asked_at(now, READ)
        self.choosing = {"person": p.id, "deadline": self.pick_seconds and start + self.pick_seconds}
        self.kept = None

    def _draw_at(self) -> float | None:
        """When a random game is drawn: a moment before the deal, or with it if the hand before still needs that time."""
        at = self._deal_at() if self.drawing and not self.choosing and not self.held else None
        return at if at is None or self.spare < DRAW else at - DRAW

    def _choice_due(self) -> float | None:
        """When the last game goes on by itself. At once if the player is away, also without a limit. None: never, they are there and have no limit."""
        if not self.choosing:
            return None
        return self.choosing["deadline"] if self.choosing["person"] in self.online else 0

    def _chosen(self, now: float, by: str) -> None:
        p, self.choosing = self.people[self.choosing["person"]], None
        self.chooser, self.orbit, self.kept = p.id, p.seat, None
        if by in ("clock", "away"):
            self.bombing = self.doubling = False  # only the game goes on, not the bombs or boards somebody else chose
        if by == "clock":
            self.missed = {**self.missed, p.id: self.missed.get(p.id, 0) + 1}
        game = self.games[self.game_index]
        if by not in ("clock", "away"):
            self.picked = {pid: g for pid, g in self.picked.items() if pid in self.people} | {p.id: game}
            if by != "random" and p.id not in self.bots:
                self._like([game])
        self._record(now, "choice", person=p.id, game=game, bomb=self.bombing, double=self.doubling, by=by)
        name = self._hand_name(game, self.doubling, self.bombing)
        self._say(now, f"{p.name} chose {'a random game: ' if by == 'random' else ''}{name}" if by != "clock" and by != "away" else f"{p.name} did not choose, so {name} goes on")

    def _flippers(self) -> list[str]:
        """Who may say yes: here, connected, and with chips. Sitting out does not matter. Who has fewer than the amount is in for all they have."""
        return [p.id for p in sorted(self.people.values(), key=lambda p: p.seat)
                if p.token and p.id in self.online and p.stack]

    def _flip_share(self, pid: str) -> int:
        """The most this person can lose in the flip: its amount, but no more than they have, and than one of the others can match."""
        others = max((self.people[q].stack for q in self._flippers() if q != pid), default=self.flip["amount"])  # nobody else there just now: they may come back
        return min(self.flip["amount"], self.people[pid].stack, others)

    def _flip_said(self, pid: str) -> bool | None:
        """Their answer. A yes counts for what they were told it takes: when chips came in and it is more now, they are asked again."""
        yes = self.flip["answers"].get(pid)
        return None if yes and self._flip_share(pid) > self.flip.get("shares", {}).get(pid, self.flip["amount"]) else yes

    def _flip_voting(self) -> bool:
        """Is it a proposal that still needs a majority?"""
        return bool(self.flip.get("vote")) and not self.flip.get("ok")

    def _flip_needs(self) -> int | None:
        """How many must say yes to a proposed flip: more than half of those who are asked. None: the host's needs no majority."""
        return max(2, len(self._flippers()) // 2 + 1) if self._flip_voting() else None

    def _flip_in(self) -> list[str]:
        return [pid for pid in self._flippers() if self._flip_said(pid)]

    def _flip_lost(self) -> bool:
        """Can an open proposal not get its majority any more?"""
        waiting = [pid for pid in self._flippers() if self._flip_said(pid) is None]
        return self._flip_voting() and (self._flip_orphan() or len(self._flip_in()) + len(waiting) < self._flip_needs())

    def _flip_orphan(self) -> bool:
        by = self.people.get(self.flip["by"])
        return self._flip_voting() and (not by or not by.token)  # whoever proposed it has left the table

    def _flip_due(self) -> float | None:
        """When the flip needs `tick`: to open the question, or to close it. Not while a hand runs, and it closes no earlier than
        the time people have to look at the hand before, unless there will be none."""
        if not self.flip or self.hand or self.held and self.flip["deadline"] is None:
            return None
        if self.flip["deadline"] is None or self._flip_lost():
            return 0
        waiting = [pid for pid in self._flippers() if self._flip_said(pid) is None]
        return max(self.own_until or 0, self.flip["deadline"] if waiting else 0)

    def _flip_step(self, now: float) -> None:
        opens, game = self.flip["deadline"] is None, self.flip.get("game")
        if game and game not in (*self.games, RANDOM):  # the host has changed the list since
            return self._flip_off(now, words=f"No flip: {self._game_name(game)} is no longer on the list")
        if game and self.flip.get("double") and not self._flip_doubles(game):  # a random one, and the host has taken off all that can
            return self._flip_off(now, words="No flip: no game on the list can have two boards")
        if opens and (of := self.flip.get("of")):  # now is when their stack counts. From here on the amount is fixed, and they are asked like the others
            who = self.people.get(of)
            if not who or not who.token or not who.stack:
                return self._flip_off(now, words=f"No flip: {self.flip['name']} has {'no chips' if who and who.token else 'left'}")
            if who.stack != self.flip["amount"]:
                self.flip = {**self.flip, "amount": who.stack, "answers": {}}
        able = self._flippers()
        if opens:
            if len(able) < 2 or self._flip_voting() and self.flip["by"] not in able:
                return self._flip_off(now)
            self.flip = {**self.flip, "deadline": self._asked_at(now) + self.clock.flip}
            if of := self.flip.get("of"):
                self._record(now, "flip_ask", amount=self.flip["amount"], of=of)
                self._say(now, f"The flip for {self.flip['name']}'s stack is for ¤ each", self.flip["amount"])
            return
        players, needs = [self.people[pid] for pid in self._flip_in()], self._flip_needs()
        if len(able) < 2 or self._flip_orphan() or len(players) < 2 and not needs:
            return self._flip_off(now)
        if needs and len(players) < needs:
            return self._flip_off(now, words=f"No flip: {len(players)} of {len(able)} said yes, {needs} needed")
        # What nobody else in it can match stays with its owner.
        if self.flip.get("game") not in (None, RANDOM) and self.flip["by"] not in self.bots:
            self._like([self.flip["game"]])
        amount, game, double, self.flip = min(self.flip["amount"], sorted(p.stack for p in players)[-2]), self._flip_game(), self.flip.get("double", False), None
        self.flip_more = next((n for n, h in enumerate(reversed(self.history)) if h.get("kind") != "flip"), len(self.history)) + 1 < FLIPS
        if game == RANDOM:
            game = draw_game([g for g in self.games if game_of(g).takes(len(players)) and not game_of(g).team and (not double or game_of(g).double)] or ["plo"], None, self._weights())
            self._say(now, f"Random game for the flip: {self._game_name(game, double)}")
        # The button stays where it is for the next hand. If nobody sits there now, the last one before it stands in.
        button = max((p.seat for p in players if p.seat <= self.button), default=players[-1].seat)
        self._flip_rest()
        self._begin(now, players, game, button, amount, double=double)

    def _flip_again(self, p: Person) -> dict | None:
        """The flip that was just played, for somebody who was in it and may propose it once more. It has the same amount, game and boards, and needs a majority like any other."""
        last = self.history[-1] if self.history else {}
        if not self.flips or not self.flip_more or self.hand or self.flip or last.get("kind") != "flip" or last.get("hand") != self.hand_id or p.id not in self.dealt.values() or not p.stack:
            return None
        return {"amount": last["each"], "game": last["game"] if last["game"] in self.games else None, **({"double": True} if last.get("double") else {})}  # none: PLO in place of a game that is no good for it, see _flip_game

    def _flip_rest(self) -> None:
        """After a flip, or a proposal that came to nothing: first an orbit of hands, as many as people were dealt in, at least 3."""
        last = next((h["players"] for h in reversed(self.history) if h.get("kind") != "flip"), None)
        self.flip_hands = max(3, len(self.dealt if self.hand else last or self._ready()))

    def _flip_doubles(self, game: str) -> bool:
        """Can a flip of it be on two boards? Not one that has two of its own, nor a square of sixteen. A random one if any on the list can: it is then drawn from those."""
        return any(self._flip_doubles(g) for g in self.games) if game == RANDOM else game_of(game).double

    def _flip_game(self) -> str:
        """The one picked for the flip, or that of the hand before, or the one chosen since: PLO in place of one in which people decide about their cards, or that cannot have the two boards asked for. A flip changes neither
        the rotation nor the choice, and is no hand before for the next flip."""
        if self.flip and self.flip.get("game"):
            return self.flip["game"]
        last = next((h["game"] for h in reversed(self.history) if h.get("kind") != "flip"), None)
        game = last if self.choice == "off" and last in self.games else self.games[self.game_index]
        return game if game_of(game).flips and not (self.flip and self.flip.get("double") and not game_of(game).double) else "plo"

    def _flip_off(self, now: float, by: str | None = None, words: str = "The flip is off") -> None:
        flip, self.flip, self.flip_more = self.flip, None, False
        if flip.get("vote"):  # nobody is asked again and again
            self._flip_rest()
        self._record(now, "flip_off", by=by)
        self._say(now, words)
        self._schedule(now)
        if self.next_at is not None:  # the usual pause has been and gone
            self.next_at = min(self.next_at, max(self.own_until or 0, now + 2))

    def _deal(self, now: float) -> None:
        self._go(now, dealing=True)
        self._top_ups(now)  # who has come back since the last hand
        self.next_at = now
        self._ask_choice(now, dealing=True)
        if self.choosing:
            return
        self.next_at = self.kept = None
        players = self._ready()
        if len(players) < 2:
            return
        dealer = next((p for p in players if p.id == self.chooser), self._next_button(players))
        was, self.button = self.button, dealer.seat
        self._button_moved(was)
        self._count_hands(players)
        self._house_turn(dealer)
        if self._dealers_choice:
            self._fade()
        if self.missed.get(dealer.id, 0) > 1:
            # Everybody waited for them twice and heard nothing. They still get this hand, and playing it brings them back.
            self.missed = _without(self.missed, dealer.id)
            if self.act_seconds is not None:
                dealer.sitting_out, dealer.timed_out, dealer.dropped = True, True, dealer.id not in self.online
                self._record(now, "timeout", person=dealer.id, connected=dealer.id in self.online)
                self._say(now, f"{dealer.name} did not choose twice and is away from the next hand")
        plan, self.house_next = self.house_next, None
        bank = next((p for p in players if p.id == self.chooser), None)
        if plan and self.house and bank:
            here = self._house_players() if "max_bet" in plan else players
            if plan := self._house_plan(plan, bank, len(here) - 1, now):
                self.chooser = None
                return self._house_begin(now, here, plan)
        if open_face := self._ofc_plan(now, players):
            return self._ofc_begin(now, players, open_face)
        self._sides_start(now)
        self._new_round(players, now)  # not for a round with a bank: nobody wins a hand in it
        game = self._fitting(self.games[self.game_index], len(players), now)
        kind = self._bomb_for(game, self._bomb_kind(self.bombing))
        bomb, self.chooser, self.bombing = self._bomb_size(kind) if kind else None, None, self.choice in ("orbit", RANDOM) and self.bombing
        double = self.doubling and game_of(game).double if self.choice == RANDOM else self._can_double(game) and (self.choice == "off" or self.doubling)
        self.doubling = self.doubling and self.choice in ("orbit", RANDOM)
        by_dice = self.bomb_dice if kind == "dice" else None
        self._begin(now, players, "nlhe" if by_dice in ("cards", "both") else game, self.button, bomb=bomb, double=double, straddle=not bomb and self._straddles(players, game), by_dice=by_dice)

    def _fitting(self, game: str, players: int, now: float) -> str:
        """A game for teams was next, or chosen, and now there are three or five: the next one on the list that goes, or else the same without teams."""
        if game_of(game).takes(players) or not game_of(game).team:
            return game
        at = self.games.index(game)
        other = next((g for g in [*self.games[at:], *self.games[:at]] if game_of(g).takes(players)), "plo")
        self._say(now, f"{self._game_name(game)} needs 4 or 6 players: this hand is {self._game_name(other)}")
        return other

    def _straddles(self, players: list[Person], game: str) -> bool:
        """Has the player left of the big blind said so, are they here, and have they more chips than it takes? With three players that is the button."""
        if not self.straddle or len(players) < 3 or not can_straddle(game):
            return False
        p = players[([p.seat for p in players].index(self.button) + 3) % len(players)]
        return p.straddle and p.id in self.online and p.stack > 2 * self.stakes["big_blind"]

    def _begin(self, now: float, players: list[Person], game: str, button: int, flip: int | None = None,
               bomb: int | None = None, straddle: bool = False, double: bool = False, by_dice: str | None = None) -> None:
        self.own, self.own_until, self.hunt, self.owed_card, self.house_last, self.ofc_last, self.sweats = {}, None, [], None, None, None, {}
        self.hunt_dice = []
        # Before there is a deck, and nothing of it goes into the deck: the card says nothing about where any card is.
        self.named = secrets.choice(CARDS) if "card" in self.on and not flip and not game_of(game).team else None
        self.rolled = self.passing = self.peeling = self.see = None
        self.seen, self.colours, self.chose = dict(NOTHING_SEEN), {}, {}
        self.quiet = []
        self.dealt = {p.seat: p.id for p in players}
        self.names = {p.seat: p.name for p in players}
        self.hand_id = secrets.token_hex(8)
        self.hand = hand_class(game).new(self.hand_id, game, [(p.seat, p.stack) for p in players], button, Stakes(**self.stakes),
                             self.run_twice == "ask" and not flip and not double and not game_of(game).once, flip, bomb, straddle, double,
                             (self.rake, self.rake_cap) if self.rake and not flip else None, self.own_names.get(game), self.peel != "off" and not flip and not double and peels(game) and by_dice not in ("cards", "both"), by_dice)  # a flip is a bet between players, like the side games
        self._keep_colours(players, flip)
        self.hand_number += 1
        self.logged = self.told = 0
        self._record(now, "deal", number=self.hand_number, hand=self.hand_id, game=game, flip=flip, bomb=bomb, by_dice=by_dice, double=double, straddle=straddle,
                     button=button, stakes=self.stakes,
                     players=[{"seat": p.seat, "person": p.id, "name": p.name, "stack": p.stack} for p in players])
        self._record_colours(now, self.colours)
        self._record_actions(now, "table")
        self._advance(now, moved=True)
        last = self.history[-1] if self.history else None
        called = last and not flip and ((last["game"], bool(last.get("double"))) != (game, double) or bomb and not last.get("bomb") or by_dice and not last.get("by_dice"))
        more = self.clock.bomb * bool(bomb) + self.clock.bomb_dice * bool(by_dice)
        if self.hand and (self.hand.to_act is not None or self.hand.waiting == "bids") and self.deadline is not None:
            self.deadline += more + self.clock.call * bool(called)
        if bomb and self.passing and self.act_seconds is not None:
            self.passing = {pid: until + more for pid, until in self.passing.items()}

    def _advance(self, now: float, moved: bool) -> None:
        """After anything that may change whose turn it is."""
        self._go_on(now, moved)
        if self.hand:
            self._seen_moves()
            self.told = len(self.hand.log)

    @property
    def _taking(self) -> bool:
        """Is somebody picking in an auction? That has a short clock of its own, no time bank, and nobody is put away for missing it."""
        return self.hand is not None and not self.round_now and not self.deal_now and bool(self.hand.legal().get("take"))

    def _do_bid(self, p: Person, m: Bid, now: float) -> None:
        """SECRET until everybody has bid: the others see that somebody has, and nothing says how much, no log and no error of anybody else."""
        if not self.hand or self.round_now or self.deal_now or m.hand != self.hand_id or self.hand.waiting != "bids":
            raise Refused("stale")
        if not self._in_hand(p):
            raise Refused("forbidden")
        try:
            self.hand.bid(p.seat, m.amount)
        except IllegalAction:
            raise Refused("illegal") from None
        self._present(p, now)
        self._advance(now, moved=False)

    def _go_on(self, now: float, moved: bool) -> None:
        """People who have gone act at once."""
        if self.round_now:
            return self._house_go_on(now, moved)
        if self.deal_now:
            return self._ofc_go_on(now, moved)
        unseen = 0.0  # what the page still has to show before the first card, when nobody had to be asked
        while not self.hand.done:
            if self.hand.waiting == "bids":
                if moved:
                    self.deadline = now + self.clock.bid
                if any(self.dealt[s] in self.online for s in self.hand.unsaid()):
                    return
                self._close_bids(now)
            elif self.hand.waiting == "look":
                if moved:
                    self.deadline = now + self.clock.look
                return
            elif self.hand.waiting == "runs":
                if self.asked is None:
                    said, still_in = {"once": False, "twice": True}, [self.dealt[s["seat"]] for s in self.hand.view(None)["players"] if not s["folded"]]
                    self.asked = {pid: said.get(self.runs.get(pid)) for pid in still_in}
                    self.deadline = now + self.clock.ask + _show_time(self._hand_view(self.hand, None), self.told) * self.clock.runout / Clock.runout  # the page has its buttons when the last bet lies there
                    if self._runs_settled(now):
                        unseen, moved = _show_time(self._hand_view(self.hand, None), self.told) * self.clock.runout / Clock.runout, True
                        continue
                if all(self.people[pid].token for pid in self.asked):
                    return
                self._run_out(now, 1)  # someone who left cannot say yes
            elif self.hand.waiting == "deal":
                if moved:
                    self.deadline = now + self.clock.runout + unseen
                return
            elif self.hand.waiting == "throw":
                if moved:  # by what everybody has seen, so the time says nothing about the die
                    show = _show_time(self._hand_view(self.hand, None), self.told)
                    self.deadline = now + (show + Clock.throw) * self.clock.throw / Clock.throw
                return
            elif self.hand.waiting == "river":
                if self.peeling is None and not self._peel_offer(now):
                    self.hand.deal_next()
                    self._record_actions(now, "table")
                    moved = True
                    continue
                if (by := self.peeling["by"]) is None or self.people[by].token:
                    return
                self.hand.deal_next()  # whoever had it in their hands has left
                self._record_actions(now, "table")
            elif self.hand.to_pass:
                if self.passing is None:
                    self.deadline, self.passing = None, {self.dealt[seat]: None if self.act_seconds is None else now + self._time_for(self.dealt[seat]) for seat in self.hand.to_pass}
                    self.watch(now)
                gone = next((p for pid in self.passing if not (p := self.people[pid]).token), None)
                if not gone:
                    return
                self._pass_for(gone, now, leaving=True)
            elif self._actor().token:
                break
            elif not self._partner_decides(now):
                self._auto_act(now, leaving=True)
            moved = True
        if self.hand.done:
            self._finish(now)
        elif moved and self._taking:
            self.deadline = now + self.clock.take + (self.clock.told if len(self.hand.legal()["take"]) > len(self.dealt) else 0)
        elif moved:
            self.deadline = None if self.act_seconds is None else now + self._time_for(self._actor().id)
            self.watch(now)

    def _partner_decides(self, now: float) -> bool:
        """In a team the partner of whoever is not there decides, for the rest of the hand. Not when both are away."""
        p = self._actor()
        if not isinstance(self.hand, TeamHand) or not self.hand.stand_in(p.seat):
            return False
        other = self._actor()
        self._record(now, "stand_in", number=self.hand_number, person=p.id, to=other.id)
        self._say(now, f"{other.name} decides for {p.name} in this hand")
        return True

    def _time_for(self, pid: str) -> float:
        return self.clock.again if pid in self.quiet else self.act_seconds

    def watch(self, now: float) -> None:
        """Without a time limit only someone who is not there has a deadline, or they would hold up the table."""
        if self.act_seconds is None and self.passing:
            here = {pid for pid in self.passing if pid in self.online and not self.people[pid].sitting_out}
            self.passing = {pid: None if pid in here else until or now + self.clock.away for pid, until in self.passing.items()}
        if self.act_seconds is None and not self._taking and not self.see and (p := self._actor()):
            if p.id in self.online and not p.sitting_out:
                self.deadline = None
            elif self.deadline is None:
                self.deadline = now + self.clock.away

    def _close_bids(self, now: float) -> None:
        self.hand.close_bids()
        self._record_actions(now, "player")

    def _runs_settled(self, now: float) -> bool:
        """The first "once" decides it, and so does "twice" from everybody."""
        no = next((pid for pid, yes in self.asked.items() if yes is False), None)
        if no is None and None in self.asked.values():
            return False
        self._run_out(now, 1 if no else 2, no)
        return True

    def _run_out(self, now: float, count: int, by: str | None = None) -> None:
        """`by`: who wants it once. static/table.js reads the name off the log."""
        self.asked = None
        self._record(now, "runs", number=self.hand_number, count=count, by=by)
        self._say(now, "The rest of the board is dealt twice" if count == 2 else f"{self.people[by].name} wants it once: the rest of the board is dealt once" if by
                  else "The rest of the board is dealt once")
        self.hand.choose_runs(count)
        self._record_actions(now, "table")

    def _play(self, now: float, by: str, action: str, amount: int | None = None, cards: list[int] | None = None,
              flag: bool | None = None) -> None:
        self.hand.act(self.hand.to_act, action, amount, cards, flag)
        self._record_actions(now, by)

    def _pass_for(self, p: Person, now: float, leaving: bool) -> None:
        if self.deal_now:
            return self._ofc_auto(now, p, "left" if leaving else "clock")
        self._pass(now, p, "left" if leaving else "clock", self.hand.legal(p.seat)["pick"]["do"], None, self.chose[p.id]["cards"] if p.id in self.chose else self.hand.usual_pick(p.seat))

    def _auto_act(self, now: float, leaving: bool) -> None:
        if self.deal_now:
            return self._ofc_auto(now, self._actor(), "left" if leaving else "clock")
        legal, by = self.hand.legal(), "left" if leaving else "clock"
        if self.round_now:
            return self._play(now, by, "stand")
        if legal.get("take"):
            self._play(now, by, "take", cards=[self.hand.usual_lot()])
        elif legal["draw"]:
            self._play(now, by, "draw", cards=[])
        elif legal["draw_keep"]:
            self._play(now, by, "draw_keep", flag=True)
        elif legal["fold"] and (leaving or not legal["check"]):
            self._play(now, by, "fold")
        elif legal["check"]:
            self._play(now, by, "check")
        else:  # the stud bring-in can do neither
            self._play(now, by, "call")

    def _finish(self, now: float) -> None:
        self._seen_moves()
        hand, self.hand, self.sweats = self.hand, None, {}
        self._record_end(hand, now)
        for seat, stack in hand.stacks().items():
            self.people[self.dealt[seat]].stack = stack
        self.raked += hand.raked
        self.own = {pid: self._hand_view(hand, seat) for seat, pid in self.dealt.items() if self.people[pid].token}
        view, shown = self._hand_view(hand, None), hand.opened_cards()
        for seat in self.seen["open"]:  # for money. What the showdown opened is in the hand itself
            line, public = (next(s for s in self._hand_view(hand, n)["players"] if s["seat"] == int(seat)) for n in (int(seat), None))
            if not public["shown"] and seat not in shown:
                cards = {c["card"]: _card(c, own=False) for c in line["cards"]}
                shown[seat] = [cards[c] for c in _in_order(line, hand.game, {x["card"] for x in self._seen_names(seat, hand)} | {c["card"] for c in line["cards"] if c["visible"]})]  # with what lay open before
        self.hunt, self.hunt_dice = [_card(c, own=False) for c in hand.rest_of_board()], [_die(d) for d in hand.rest_of_dice()]
        for old in self.history:
            old.pop("seals", None)  # too big to keep for every old hand
            old.pop("log", None)
        each = {"each": max(e["amount"] for e in view["log"] if e["type"] == "ante")} if view.get("kind") == "flip" else {}
        self.history = [*self.history, {**view, "shown": shown, "rabbit": None, "pays": [], "squid": None, "winner": None if hand.flip or game_of(hand.game).team else {"seat": hand_winner(hand), "most": most_of_main(hand)}, **each}][-MAX_HISTORY:]
        self._see_pay(now)
        self._colour_pay(hand, now)
        self.hands_in_game += not hand.flip and not self._dealers_choice  # a flip is on top of the rotation
        if self.hands_in_game >= self.rotate_every:
            self.hands_in_game = 0
            if self.choice == "off":
                self.game_index = (self.game_index + 1) % len(self.games)
        if not hand.flip:
            self._count(hand.game)
            if not game_of(hand.game).team:  # nobody wins such a hand alone: streaks and rounds stand still
                self._side_games(hand, now)
        self._round_check(now)
        # What the page takes to show it, and a rest that depends on the pot.
        show = _show_time(view, self.told, self.history[-1]["pays"]) + (0 if not self.peeling else TURNED - PAUSE if self.peeling["by"] else -PAUSE)
        before, self.peeling = self.peeling["wait"] if self.peeling else 0, None  # the end of the same runout
        rest = min(self._rest(hand), max(REST[1], LONG - before - show))
        needs, self.spare = show + rest, rest - REST[0]
        slow, rolled = self.clock.between_hands / Clock.between_hands, self.clock.roll if self.rolled else 0
        self.shown_at, self.own_until = now + show * slow + rolled, now + needs * slow + rolled
        self._between(now, dealt=not hand.flip)
        self._schedule(now, self.own_until)

    def _asked_at(self, now: float, more: float = 0) -> float:
        """From when the time for a question after a hand counts: the page has its buttons once the end has been shown, and `more` seconds to read it."""
        return max(now, self.shown_at + more * self.clock.between_hands / Clock.between_hands) if self.shown_at else now

    def _rest(self, hand: Hand) -> float:
        """Only from what everybody knows: a bounty nobody has seen must not show in the time."""
        rest, folded = REST[_size(hand, self.stakes)], not any(w["hand"] for w in hand.wins)
        if not hand.flip and folded and self.named:
            return max(rest, 3.7)  # whoever won with the bounty card must find the button and press it
        if not hand.flip and "side" in self.on:
            return max(rest, 2.6)  # the squid goes to its winner, or somebody sits down
        return max(rest, REST[1]) if self.rolled or len({(w.get("run"), w["half"], w["pot"]) for w in hand.wins}) > 1 else rest  # the sum of the parts is said last

    # --- side games: chips that go from player to player between hands, and nothing is owed after. Each starts when everybody who plays has said yes to
    # exactly its terms, and who says yes says it to all it can cost: what a stack cannot pay comes from the bankroll at once, as a buy-in, also
    # past their own limit. So who wins is always paid in full, and nothing is set aside from anybody who stays ---

    def _asks(self) -> dict[str, str]:
        """The side games the host has turned on, also those that start with the next hand: "side", "card", "streak" -> terms, all that can change what one costs."""
        side, amount, squids, card, streak = (self.new_settings.get(k, getattr(self, k)) for k in ("side", "side_amount", "squids", "bounty_card", "hot_streak"))
        return {**({"side": f"{side}:{amount}:{squids if side == 'squid' else 0}"} if side != "off" else {}),
                **({"card": f"card:{card}:0"} if card else {}), **({"streak": f"streak:{streak}:0"} if streak else {})}

    def _said(self, p: Person, terms: str) -> bool | None:
        """None: they have not been heard."""
        return True if p.id in self.bots else self.said.get(p.id, {}).get(terms)

    def _playing(self) -> list[Person]:
        """Who has to say yes: not who sits out or has no chips, unless they lost them in the last hand."""
        broke = self._broke()
        return sorted((p for p in self.people.values() if p.token and not p.sitting_out and (p.stack > 0 or p in broke)), key=lambda p: p.seat)

    def _stopping(self, terms: str) -> bool:
        return any(self._said(p, terms) is False for p in self._playing())

    def _must_say(self, p: Person) -> bool:
        asks = self._asks().values()  # not for what only runs until its round is over
        return any(terms in asks and self._said(p, terms) is None and not self._stopping(terms) for terms in self.on.values())

    def _answers(self, p: Person, terms: list[str], ok: bool, now: float) -> None:
        known = {*self._asks().values(), *self.on.values()}
        self.said = {pid: {t: v for t, v in said.items() if t in known} for pid, said in self.said.items()}
        if terms:
            self.said[p.id] = {**self.said.get(p.id, {}), **dict.fromkeys(terms, ok)}
            self._record(now, "side_answer", person=p.id, terms=list(terms), ok=ok)

    def _do_side_answer(self, p: Person, m: SideAnswer, now: float) -> None:
        if m.terms not in (*self._asks().values(), *self.on.values()):
            raise Refused("side_stale")
        was = m.terms in self.on.values() and self._stopping(m.terms)
        self._answers(p, [m.terms], m.ok, now)
        if m.terms in self.on.values() and (stops := self._stopping(m.terms)) != was:
            self._say(now, f"{_side_name(m.terms)} {'stops after this ' + ('round' if self.round and m.terms == self.on.get('side') else 'hand') + ': not everybody is in any more' if stops else 'goes on: everybody is in again'}")

    def _do_side_ask(self, p: Person, m: SideAsk, now: float) -> None:
        """Those who are not in are asked once more."""
        if m.terms not in self._asks().values():
            raise Refused("side_stale")
        self.said = {pid: {t: ok for t, ok in said.items() if ok or t != m.terms} for pid, said in self.said.items()}
        if p.id in self.people:
            self._answers(p, [m.terms], True, now)

    def _sides_stop(self, now: float) -> None:
        """Between hands: a game somebody is out of, or that the host has changed, is over, a stand-up or squid round after it has been played to its end."""
        if self.hand:
            return
        if self.new_settings and not self.round:  # it ended between two hands, with somebody who left
            self._apply_settings(now)
        asks = self._asks()
        for game, terms in list(self.on.items()):
            if (terms != asks.get(game) or self._stopping(terms)) and not (game == "side" and self.round):
                self.on = _without(self.on, game)
                self._record(now, "side_off", terms=terms)
                if game == "streak":
                    self.streak = None

    def _sides_start(self, now: float) -> None:
        """Before a deal."""
        here = self._playing()
        for game, terms in self._asks().items():
            if game not in self.on and all(self._said(p, terms) for p in here):
                self.on = {**self.on, game: terms}
                self._record(now, "side_on", terms=terms, people=[p.id for p in here])
                self._say(now, f"Everybody is in: {_side_name(terms)}, ¤", _side_item(terms)["amount"])

    def _new_round(self, players: list[Person], now: float) -> None:
        """Before a deal. Everybody dealt in is in it, as they have all said yes."""
        if self.round or "side" not in self.on or len(players) < 3 or not all(self._said(p, self.on["side"]) for p in players):
            return
        total = (self.squids or len(players) + AUTO_SQUIDS) if self.side == "squid" else None
        need = self.side_amount * (total or len(players) - 1)
        self.round = {"kind": self.side, "amount": self.side_amount, "people": {p.id: 0 for p in players}, "stake": 1, "need": need, "total": total, "remain": total}
        self._record(now, "round", kind=self.side, amount=self.side_amount, total=total, need=need, people=[p.id for p in players])
        self._say(now, f"New {ROUNDS[self.side]} round{f' with {total} squid' + 's' * (total > 1) if total else ''}: the most you can lose is ¤", need)

    def _side_games(self, hand: Hand, now: float) -> None:
        if self.named and "card" in self.on:
            self._card_bounty(hand, now)
        if "streak" in self.on:
            self._count_streak(hand, now)
        if not self.round:
            return
        if self.round["kind"] == "squid":
            return self._give_squid(hand, now)
        people = self.round["people"]
        won = [pid for seat in most_of_main(hand) if (pid := self.dealt[seat]) in people]
        if won and all(n or pid in won for pid, n in people.items()) and sum(not people[pid] for pid in won) > 1:
            return  # a tie of all who still stand: somebody has to be the last one
        for pid in won:
            people[pid] += 1
        self._set_free(won, "won", now)

    def _card_bounty(self, hand: Hand, now: float) -> None:
        """Who holds the named card at the end gets as much of the amount as they won of all pots, rounded down."""
        won, pot = {}, sum(w["amount"] for w in hand.wins)
        for w in hand.wins:
            won[w["seat"]] = won.get(w["seat"], 0) + w["amount"]
        for seat, chips in won.items():
            held = next(s["cards"] for s in hand.view(seat)["players"] if s["seat"] == seat)
            if self.named not in [c["card"] for c in held]:
                continue
            p, each = self.people[self.dealt[seat]], self.bounty_card * chips // pot
            seen = next(s["cards"] for s in hand.view(None)["players"] if s["seat"] == seat)
            if each and self.named in [c.get("card") for c in seen]:
                self._pay_bounty(p, each, now, "card")
            elif each and p.token:
                self.owed_card = {"person": p.id, "amount": each}

    def _count_streak(self, hand: Hand, now: float) -> None:
        """Hands in a row: over with the first one that its holder is dealt in and gets nothing of, whoever won it, or that somebody else wins. A part of a pot that nobody won keeps it as it is."""
        seat = hand_winner(hand)
        if seat is None:
            got = {self.dealt[w["seat"]] for w in hand.wins}
            if self.streak and got and self.streak["person"] in self.dealt.values() and self.streak["person"] not in got:
                self.streak = None
            return
        p = self.people[self.dealt[seat]]
        self.streak = {"person": p.id, "won": self.streak["won"] + 1 if self.streak and self.streak["person"] == p.id else 1}
        if each := self._streak_pays(self.streak["won"]):
            self._pay_bounty(p, each, now, "streak", won=self.streak["won"])
        if not p.token:
            self.streak = None

    def _streak_pays(self, won: int) -> int:
        """What each of the others pays for this many in a row."""
        return self.hot_streak * max(0, won - 2)

    def _give_squid(self, hand: Hand, now: float) -> None:
        """One each hand, for who wins it (hand_winner). Nobody did: it stays, and the next hand has one more."""
        if not hand.wins:
            return
        r, seat = self.round, hand_winner(hand)
        people, stake, cap, pid, why, n = r["people"], r.get("stake", 1), r.get("cap"), None, None, 0
        if seat is None:
            why, r["stake"] = "tie", min(stake + 1, r["remain"]) if "total" in r else stake + 1
        elif (pid := self.dealt[seat]) not in people:
            why = "outside"  # the hand does not count: the squid waits for the next one
        else:
            n = stake if cap is None else min(stake, max(0, cap - people[pid]))
            why, r["stake"] = None if n else "cap", 1
            people[pid] += n
            if "total" in r:
                r["remain"] -= n
            self._set_free([pid], "won", now)
        held = people.get(pid, 0) if pid else 0
        self._record(now, "squid", number=self.hand_number, person=pid, stake=stake, got=n, held=held, why=why)
        self.history[-1]["squid"] = {"seat": seat, "person": pid, "stake": stake, "got": n, "held": held, "why": why}
        if why == "tie":
            self._say(now, f"No majority, so the next hand is for {r['stake']} squid{'s' * (r['stake'] > 1)}")

    def _round_check(self, now: float) -> None:
        """Between hands: who left is out of the round, and it may be over: with one left without a win, or no squid left. Everybody without one pays.
        Who left before winning pays the most that anybody could lose, and when their leaving ends the round nobody else pays."""
        r = self.round
        if not r:
            return
        people = r["people"]
        before = [pid for pid, n in people.items() if not n]
        for pid in list(people):
            if pid not in self.people or not self.people[pid].token:
                if pid in self.people:
                    self._leave_round(self.people[pid], now)
                del people[pid]
        without, out = [pid for pid, n in people.items() if not n], r.get("remain") == 0
        if len(people) >= 2 and len(without) > 1 and not out:
            return
        gone = [pid for pid, n in self.aside.items() if n and pid not in people]
        losers = without if out or without == before else []
        squid = r["kind"] == "squid"
        takers = [(self.people[pid], n if squid else 1) for pid, n in people.items() if pid not in losers]
        weight = sum(w for _, w in takers)
        if len(people) < 2 or not gone and not losers or not weight:
            return self._end_round(now)
        for pid in [*gone, *losers]:
            due = have = self.aside[pid] if pid in gone else r["amount"] * weight
            if pid not in gone and "total" not in r:  # begun when a limit still came first, and nobody was asked
                have = min(due, self.aside.get(pid, 0) + self.people[pid].stack + self._bankroll_left(self.people[pid]))
            parts = [have * w // weight for _, w in takers]
            for i in range(have - sum(parts)):  # odd chips, one each
                parts[i % len(parts)] += 1
            self._pay_round(pid, [(q, n, w) for (q, w), n in zip(takers, parts) if w], due - have, pid in gone, now)
        self.round = None
        self._set_free(list(self.aside), "over", now)

    def _leaving_costs(self, p: Person) -> int:
        """What leaving now would set aside, see _leave_round."""
        if not self.round or self.round["people"].get(p.id) != 0:
            return 0
        n = max(0, self.round.get("need", 0) - self.aside.get(p.id, 0))
        return n if "total" in self.round else min(n, p.stack + self._bankroll_left(p))

    def _leave_round(self, p: Person, now: float) -> None:
        """They go before they have won. The most that anybody could lose is set aside for the end of the round: leaving must not be cheaper than losing."""
        if not self.round or self.round["people"].get(p.id) != 0:
            return
        n = self._leaving_costs(p)
        if extra := max(0, n - p.stack):
            self._from_bankroll(p, extra, now)
        if n:
            p.stack -= n
            self.aside[p.id] = self.aside.get(p.id, 0) + n
            self._record(now, "aside_more", person=p.id, amount=n)
            self._say(now, f"{p.name} leaves without a win: ¤ for the {ROUNDS[self.round['kind']]} round" + (", ¤ of it from the bankroll" if extra else ""), *([n, extra] if extra else [n]))

    def _old_line(self, pid: str) -> dict:
        """The ledger line of somebody who left, also after it was added to the older ones."""
        return next(g for who in (pid, "earlier") for g in self.gone if g["person"] == who)

    def _pay_round(self, pid: str, moves: list[tuple[Person, int, int]], missing: int, left: bool, now: float) -> None:
        kind, each, p, total = self.round["kind"], self.round["amount"], self.people.get(pid), sum(n for _, n, _ in moves)
        aside = min(total, self.aside.get(pid, 0))
        if aside:
            self.aside[pid] -= aside
        extra = max(0, total - aside - p.stack) if p else 0
        if extra:
            self._from_bankroll(p, extra, now)
        if p:
            p.stack -= total - aside
        else:
            self._change_line(self._old_line(pid)["person"], 0, -aside)
            self.gone = [{**g, "back": g["back"] - aside} if g["person"] == pid and "back" in g else g for g in self.gone]
        for q, n, _ in moves:
            q.stack += n
        name = p.name if p else self._old_line(pid)["name"]
        self._record(now, "side", kind=kind, number=self.hand_number, person=pid, each=each, missing=missing, aside=aside, left=left,
                     moves=[{"from": pid, "to": q.id, "amount": n} for q, n, _ in moves])
        pay = {"kind": kind, "seat": p.seat if p else None, "person": pid, "name": name, "each": each, "missing": missing, "left": left,
               "moves": [{"from": p.seat if p else None, "to": q.seat, "amount": n, "squids": w if kind == "squid" else None} for q, n, w in moves],
               **self._debts([(p, total, extra)])}
        if self.history and not self.house_last and not self.ofc_last:  # after a round with a bank the line in the log has to do
            self.history[-1]["pays"].append(pay)
            if self.next_at is not None:
                self.next_at = max(self.next_at, now + _pay_time(pay))
        if left:
            return self._say(now, f"{name} left the {ROUNDS[kind]} round without a win: their ¤ go to the others", total)
        what = {"stand": "was the last one standing and pays ¤ each", "squid": "has no squid and pays ¤ for each squid"}[kind]
        self._say(now, f"{name} {what}" + (", ¤ was missing" if missing else ""), *([each, missing] if missing else [each]))
        self._say_debts(now, pay)

    def _debts(self, paid: list[tuple[Person, int, int]]) -> dict:
        """For `pays`: who paid how much in all, and how much of it from the bankroll. Only where that was needed."""
        debts = [{"seat": p.seat, "person": p.id, "name": p.name, "paid": n, "amount": extra} for p, n, extra in paid if extra]
        return {"bankroll": debts} if debts else {}

    def _say_debts(self, now: float, pay: dict) -> None:
        for d in pay.get("bankroll", []):
            self._say(now, f"{d['name']} pays ¤, ¤ of it from the bankroll", d["paid"], d["amount"])

    def _set_free(self, pids: list[str], why: str, now: float) -> None:
        """What was set aside goes back to the stack."""
        back = []
        for pid in pids:
            if n := self.aside.pop(pid, 0):
                back.append({"person": pid, "amount": n})
                if pid in self.people:
                    self.people[pid].stack += n  # who has left has them in their line already
        if back:
            self._record(now, "aside_back", why=why, back=back)

    def _pay_bounty(self, p: Person, amount: int, now: float, kind: str, won: int | None = None) -> None:
        """From everybody else dealt in: from the stack, and the rest from the bankroll. They were all in when the hand was dealt. won: for a streak, how many in a row."""
        payers = [q for q in sorted(self.people.values(), key=lambda q: q.seat) if q is not p and self.dealt.get(q.seat) == q.id]
        debts = self._hand_over([(q, p, amount) for q in payers], now, kind, p, amount, **({"won": won} if won else {}))
        what = {"card": "won with the bounty card", "streak": f"won {won} in a row"}[kind]
        self._say(now, f"{p.name} {what} and gets ¤ from each player", amount)
        self._say_debts(now, debts)

    def _hand_over(self, moves: list[tuple[Person, Person, int]], now: float, kind: str, who: Person, each: int, told: bool = True, **more) -> dict:
        """Moves are (who pays, whom, how much): from the stack, and the rest from the bankroll. who: whose payment it is in the words. Returns what came from bankrolls."""
        due: dict[str, int] = {}
        for q, _, n in moves:
            due[q.id] = due.get(q.id, 0) + n
        debts = self._debts([(self.people[pid], n, max(0, n - self.people[pid].stack)) for pid, n in due.items()])
        for x in debts.get("bankroll", []):
            self._from_bankroll(self.people[x["person"]], x["amount"], now)
        for q, p, n in moves:
            q.stack -= n
            p.stack += n
        self._record(now, "side", kind=kind, number=self.hand_number, person=who.id, each=each, missing=0, aside=0, left=False,
                     moves=[{"from": q.id, "to": p.id, "amount": n} for q, p, n in moves])
        if told:
            self.history[-1]["pays"].append({"kind": kind, "seat": who.seat, "person": who.id, "name": who.name, "each": each, "missing": 0, "left": False, **more,
                                             "moves": [{"from": q.seat, "to": p.seat, "amount": n, "squids": None} for q, p, n in moves], **debts})
        return debts

    def _end_round(self, now: float) -> None:
        self._record(now, "round_off", kind=self.round["kind"])
        self._say(now, f"The {ROUNDS[self.round['kind']]} round is over, nobody pays")
        self.round = None
        self._set_free(list(self.aside), "over", now)

    def _between(self, now: float, dealt: bool = False) -> None:
        """Everything that was waiting for the hand to end. `dealt`: a hand or a round with a bank, not a flip. It counts for the time banks of those who were there for it, and until the next flip."""
        self.flip_hands = max(0, self.flip_hands - dealt)
        for p in list(self.people.values()):
            if not p.token:
                self._close_line(p, now)
                del self.people[p.id]
                continue
            if p.new_stack is not None:
                self._set_chips(p, p.new_stack, now, "set_stack")
                p.new_stack = None
            self._land_added(p, now)
            self._land_rebuy(p, now)
            if dealt and self.dealt.get(p.seat) == p.id and p.id in self.online and not p.sitting_out:
                p.bank = min(self.bank_seconds, p.bank + self.bank_seconds / self.bank_hands)
        self._apply_settings(now)
        self._approved_moves(now)
        self._top_ups(now)

    def _settings(self) -> dict:
        return {"title": self.title, "stakes": self.stakes, "games": self.games, "names": self.own_names, "rotate_every": self.rotate_every,
                "run_twice": self.run_twice, "roll": self.roll, "peel": self.peel, "choice": self.choice, "draw": self.draw, "even": self.even,
                "act_seconds": self.act_seconds, "pick_seconds": self.pick_seconds, "bank_seconds": self.bank_seconds, "bank_hands": self.bank_hands, "bomb": self.bomb, "bomb_dice": self.bomb_dice, "double": self.double, "straddle": self.straddle,
                "house": self.house, "house_wait": self.house_wait, "side_bets": self.side_bets, "bounty_card": self.bounty_card, "hot_streak": self.hot_streak, "side": self.side, "side_amount": self.side_amount, "squids": self.squids, "rake": self.rake, "rake_cap": self.rake_cap, "throws": self.throws, "sweat": self.sweat, "pay_to_see": self.pay_to_see, "watch": self.watch_on, "credit": self.credit, "build": self.build, "flips": self.flips, "openface": self.openface, "craps": self.craps, "buy_min": self.buy_min, "buy_max": self.buy_max, "match": self.match,
                "ofc": self.ofc, "ofc_point": self.ofc_point, "ofc_jokers": self.ofc_jokers, "red_black": self.red_black, "red_black_amount": self.red_black_amount}

    def _say_rake(self, now: float) -> None:
        if not self.rake:
            return self._say(now, "There is no rake any more")
        self._say(now, f"Rake is {self.rake:g}% of each pot with a flop" + (", up to ¤ a hand" if self.rake_cap else ""), *([self.rake_cap] if self.rake_cap else []))

    def _held_back(self) -> dict:
        """Of the settings that wait: what would change the round that runs. It is paid out first, so nobody gets round paying by changing the game."""
        now, new = ({k: d.get(k, getattr(self, k)) for k in ROUND_KEYS} for d in ({}, self.new_settings))
        same = all(now[k] == new[k] for k in ROUND_KEYS if k != "squids" or now["side"] == "squid")
        return {} if not self.round or same else {k: v for k, v in self.new_settings.items() if k in ROUND_KEYS}

    def _tell_settings(self, p: Person, before: dict, now: float) -> None:
        """What everybody is told of a change: who, and only the settings in TOLD. What is changed soon after, or for the same hand, is one piece of news."""
        old = self.news
        same = old and old["person"] == p.id and (old["next"] and self.hand_number == old["hand"] or now < old["until"])
        was = {**before, **(old["was"] if same else {})}
        will = {key: self.new_settings.get(key, getattr(self, key)) for key in TOLD}
        keys = [key for key in TOLD if was[key] != will[key]]
        if not keys and not same:
            return
        held = self._held_back()
        if held and any(key in ROUND_KEYS for key in keys):  # the page knows only the settings of the round that runs
            keys = [key for key in TOLD if key in keys or key in ROUND_KEYS]
        self.news = {"number": (old["number"] if old else 0) + 1, "person": p.id, "name": p.name, "was": {k: was[k] for k in keys}, "will": {k: will[k] for k in keys}, "round": bool(held),
                     "next": self.hand is not None, "hand": self.hand_number, "until": now + NEWS_SECONDS}

    def _apply_settings(self, now: float) -> None:
        held = self._held_back()
        new, self.new_settings = {k: v for k, v in self.new_settings.items() if k not in held}, held
        current = self.games[self.game_index]
        if new.get("choice", self.choice) != self.choice:
            self.choosing = self.chooser = self.orbit = self.house_next = self.ofc_next = self.kept = None
            self.bombing = self.doubling = False
            if new["choice"] == RANDOM:
                self.hands_in_game = 0  # the next hand is the first one drawn
        elif self.choice == RANDOM and new.get("draw", self.draw) != self.draw:
            self.hands_in_game, self.chooser = 0, None  # drawn anew
        had, raked = self.games, (self.rake, self.rake and self.rake_cap)
        for key in ("title", "stakes", "games", "rotate_every", "run_twice", "roll", "peel", "choice", "draw", "even", "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "bomb", "bomb_dice", "double", "straddle",
                    "house", "house_wait", "side_bets", "bounty_card", "hot_streak", "side", "side_amount", "squids", "rake", "rake_cap", "throws", "sweat", "pay_to_see", "credit", "build", "flips", "openface", "craps", "buy_min", "buy_max", "match", "ofc", "ofc_point", "ofc_jokers", "red_black", "red_black_amount"):
            if key in new:
                setattr(self, key, new[key])
        if self.choosing and self.choosing["deadline"] is None and "pick_seconds" in new:  # who picks now without a limit may be who everybody waits for. A time that runs stays
            self.choosing = {**self.choosing, "deadline": self.pick_seconds and now + self.pick_seconds}
        if self.house_next and not self.house or self.ofc_next and self.ofc == "off":
            self.house_next = self.ofc_next = self.chooser = None  # what they chose is not there any more: they are asked again
        self.own_names = _named({**self.own_names, **new.get("names", {})}, self.games)
        self._listed(had)
        if (self.rake, self.rake and self.rake_cap) != raked:  # nobody pays it without having been told
            self._say_rake(now)
        if not self._face_open:
            self._face_finishes(now)
        if "watch" in new:
            self.watch_on = new["watch"]
            if not self.watch_on:
                self._watching_off(now)
        if not self.hot_streak:
            self.streak = None
        if not self.craps:
            self._craps_end(now, "off")
        if not self.flips and self.flip:
            self._flip_off(now)
        for p in self.people.values():
            p.bank = min(p.bank, self.bank_seconds)
        if current in self.games:
            self.game_index = self.games.index(current)
        else:
            self.game_index = self.hands_in_game = 0
            self.chooser = self.orbit = None  # drawn or chosen, and then taken off the list: drawn or asked again
        self.hands_in_game = min(self.hands_in_game, self.rotate_every - 1)
        if new:
            self._record(now, "settings_now", **self._settings())
        self._let_through(now)

    def void_hand(self, now: float) -> None:
        """The rules engine failed. Stacks still hold their pre-hand values, so drop the hand and pause."""
        self.hand = self.next_at = self.asked = self.rolled = self.passing = self.peeling = None
        self.sweats, self.colours, self.chose = {}, {}, {}
        self.status = "paused"
        self._record(now, "void", number=self.hand_number, hand=self.hand_id)
        self._see_pay(now, told=False)  # the cards were seen all the same
        self._round_check(now)
        self._between(now)
        self._say(now, "The hand was cancelled and all bets returned")

    # --- time ---

    def _turn_ends(self) -> float | None:
        actor = self._actor()
        if self.deadline is None or not actor or self.act_seconds is None or self._taking:
            return self.deadline
        return self.deadline + actor.bank

    def _pass_ends(self, pid: str) -> float | None:
        until = self.passing[pid]
        return until if until is None or self.act_seconds is None else until + self.people[pid].bank

    def next_event(self, now: float) -> float | None:
        times = [None if self.choosing or self.held else self._deal_at(), self._choice_due(), self._draw_at(), self.own_until, self._flip_due()]
        if self.hand:
            times += [self.see and self.see["until"], self._turn_ends(), *map(self._pass_ends, self.passing or ())]
        else:
            times += [r["ask_until"] for r in self.requests.values() if r["replaces"]]
            times += [now] * bool(self.going and self.own_until is None)
        if self.host_away_since is not None and self.host_away_since + HOST_AWAY > now:
            times.append(self.host_away_since + HOST_AWAY)
        if self.host not in self.online and self.host_seen + HOST_GONE > now:
            times.append(self.host_seen + HOST_GONE)
        times += [self._sleep_at(), self._line_due(now), *self._each("due")]
        return min((t for t in times if t is not None), default=None)

    def hold(self, on: bool, now: float) -> None:
        """Before an update of the server: what runs is finished, and nothing new starts. After it people get a moment to look."""
        if self.held and not on and self.next_at is not None:
            self.next_at = max(self.next_at, now + 3)
        self.held = on

    def busy(self, now: float) -> bool:
        """Is anything going on that an update would disturb? Also a hand's end being shown, or a question that is open."""
        return bool(self.hand or self.choosing or self.own_until or self.flip and self.flip["deadline"] is not None
                    or self.next_at is not None and now < self._deal_at())

    def _sleep_at(self) -> float | None:
        """When a practice table stops dealing because its person is away. The hand that runs is finished."""
        return self.host_away_since + self.clock.alone if self.practice and self.status == "playing" and self.host_away_since is not None else None

    def tick(self, now: float) -> None:
        """Do whatever is due. Safe to call at any time, any number of times."""
        if self.luggage:
            self.luggage = {pid: x for pid, x in self.luggage.items() if now < x[1]}
        if (at := self._sleep_at()) is not None and now >= at:
            self.asleep, self.status, self.next_at, self.choosing = True, "paused", None, None
        if self.see and now >= self.see["until"]:
            self._see_end(now)
        if self.hand and self.hand.waiting and now >= self.deadline:
            if self.hand.waiting == "runs":
                self._run_out(now, 1)
            elif self.hand.waiting == "bids":
                self._close_bids(now)
            else:
                self.hand.deal_next()
                self._record_actions(now, "table")
            self._advance(now, moved=True)
        elif self._taking and now >= self.deadline:
            self._auto_act(now, leaving=False)
            self._advance(now, moved=True)
        elif self.hand and (ends := self._turn_ends()) is not None and now >= ends:
            self._timed_out(self._actor(), now)
            if not self._partner_decides(now):
                self._auto_act(now, leaving=False)
            self._advance(now, moved=True)
        elif self.hand and self.passing and (late := [pid for pid in self.passing if (ends := self._pass_ends(pid)) is not None and now >= ends]):
            for pid in late:
                self._timed_out(self.people[pid], now)
                self._pass_for(self.people[pid], now, leaving=False)
            self._advance(now, moved=self.passing is None)
        if self.own_until is not None and now >= self.own_until:
            self.own, self.own_until = {}, None
            if self.done and not self.hand:
                self._end_game(now)
        self._go(now)
        if not self.hand:
            self._approved_moves(now)
        while (due := self._flip_due()) is not None and now >= due:
            self._flip_step(now)
        if (due := self._choice_due()) is not None and now >= due:
            self._choice_ends(now, "clock" if due else "away")
        if (due := self._draw_at()) is not None and now >= due:
            self._ask_choice(now, dealing=True)
        self._line_step(now)
        self._beside_step(now)
        if self.done and not self.over and not self.hand:
            self._end_game(now)  # a match beside the game was not over yet
        if self.next_at is not None and now >= self._deal_at() and not self.choosing and not self.held:
            self._deal(now)

    def _timed_out(self, p: Person, now: float) -> None:
        if self.act_seconds is not None:
            p.bank = 0
        if not p.sitting_out:
            p.timed_out, p.dropped = True, p.id not in self.online
        p.sitting_out = True
        if p.id not in self.quiet:
            self.quiet = [*self.quiet, p.id]
        self._record(now, "timeout", person=p.id, connected=p.id in self.online)
        self._say(now, f"{p.name} ran out of time")

    def _say(self, now: float, text: str, *amounts: int) -> None:
        """¤ stands for the next of `amounts`; no name can hold one. With cents the page puts them in."""
        if not self.cents:
            for amount in amounts:
                text = text.replace("¤", str(amount), 1)
        self.log = [*self.log, {"at": _ms(now), "text": text, **({"amounts": list(amounts)} if self.cents and amounts else {})}][-MAX_LOG:]

    # --- the game log: enough to settle any question about chips, and never a card, a hand's name, a seal or chat.
    # Every field is named where it is recorded; nothing is copied from a view or a dump ---

    def _record(self, now: float, event: str, **fields) -> None:
        if self.practice:
            return
        self.seq += 1
        self.events = [*self.events, {"seq": self.seq, "at": _ms(now), "event": event, **fields}][-MAX_EVENTS:]

    def _record_join(self, p: Person, now: float, by: str, resumes: str | None) -> None:
        self._record(now, "join", person=p.id, name=p.name, seat=p.seat, stack=p.stack, bought_in=p.bought_in, limit=p.limit, by=by,
                     resumes=resumes)

    def _record_actions(self, now: float, by: str) -> None:
        if self.round_now:
            return self._record_house(now, by)
        if self.deal_now:
            return  # see _ofc_put
        for e in self.hand.log[self.logged:]:
            if e["type"] == "street":
                self._record(now, "street", number=self.hand_number, name=e["name"], run=e.get("run"))
            elif e["type"] in ("ante", "blind", "straddle", "bring_in", "fold", "check", "call", "bet", "raise", "complete", "join", "draw", "bid", "take"):  # what people choose at the same time: _pass
                self._record(now, "act", number=self.hand_number, seat=e["seat"], person=self.dealt[e["seat"]],
                             action=e["type"], amount=e.get("amount"), count=e.get("count"), by=by)
            elif e["type"] == "reshuffle":
                self._say(now, f"The deck ran out: {WENT_BACK[e['of']]} shuffled back in")
        self.logged = len(self.hand.log)

    def _record_end(self, hand: Hand, now: float) -> None:
        start, end, paid, won = dict(hand.start), hand.stacks(), _chips_in(hand.log), dict.fromkeys(self.dealt, 0)
        pots: dict[int, int] = {}
        for w in hand.wins:
            won[w["seat"]] += w["amount"]
            pots[w["pot"]] = pots.get(w["pot"], 0) + w["amount"]
        self._record(now, "end", number=self.hand_number, hand=hand.id, pots=[pots[i] for i in sorted(pots)],
                     wins=[{"run": w.get("run"), "pot": w["pot"], "half": w["half"], "seat": w["seat"], "amount": w["amount"]} for w in hand.wins], rake=hand.raked,
                     players=[{"seat": s, "person": pid, "start": start[s], "paid": paid.get(s, 0), "won": won[s],
                               "refund": end[s] - start[s] + paid.get(s, 0) - won[s], "end": end[s]}
                              for s, pid in self.dealt.items()])

    def _record_snapshot(self, now: float) -> None:
        """For tables from before there was a log, when cents come in, and after mend(): it starts from here."""
        self._record(now, "snapshot", **self._settings(), cents=self.cents, host=self.host, raked=self.raked,
                     people=[{"person": p.id, "name": p.name, "seat": p.seat, "stack": p.stack, "bought_in": p.bought_in,
                              "left": p.token is None} for p in self.people.values()],
                     gone=[{"person": g["person"], "name": g["name"], "stack": g["stack"], "bought_in": g["bought_in"]}
                           for g in self.gone])

    def restored(self, now: float, last_seq: int) -> None:
        """The server started. If the log is ahead of us (an older copy of the database came back), go on after it."""
        self.seq = max(self.seq, last_seq)
        # What is set aside is said again: an older version of the server knows nothing of it, and gives it back by not saying it.
        self._record(now, "restored", number=self.hand_number if self.hand else None, aside=[{"person": pid, "amount": n} for pid, n in self.aside.items() if n], raked=self.raked, beside=self._besides_open())
        if self.wider:
            self.wider = False
            self._record(now, "settings_now", **self._settings())

    # --- what each person sees. Every field is named here; nothing is passed through ---

    def public_view(self, now: float) -> dict:
        """What the whole table sees, and so all that somebody who watches does. It knows of no person, and nothing here may ask for one's own."""
        actor = self._actor()
        hand, house, ofc = None, self._house_view(None), self._ofc_view(None)
        last = None if self.hand or house or ofc else self.history[-1] if self.history else None  # the hand still on the table
        if self.hand and not self.round_now and not self.deal_now:
            hand = self._hand_view(self.hand, None)
        elif last:
            hand = {k: v for k, v in last.items() if k not in ("shown", "rabbit", "pays", "squid", "winner")}
        chips = {s["seat"]: s["stack"] for s in (house or ofc or hand)["players"]} if self.hand else {}
        return {
            "type": "state",
            "turn_id": self.turn_id,
            "table": {
                "title": self.title, "status": self.status, "locked": self.locked,
                "host": self.host, "cohost": self.cohost, "stakes": self.stakes, "games": self.games, "names": self.own_names,
                "rotate_every": self.rotate_every, "run_twice": self.run_twice, "roll": self.roll, "peel": self.peel, "choice": self.choice, "draw": self.draw, "even": self.even,
                # Random games: what was drawn with `game`. None while that is still to come.
                "drawn": {"bomb": self.bombing, "double": self.doubling} if self.choice == RANDOM and not self._draw_due() else None,
                "act_seconds": self.act_seconds, "pick_seconds": self.pick_seconds, "bank_seconds": self.bank_seconds, "bank_hands": self.bank_hands, "bomb": self.bomb, "bomb_dice": self.bomb_dice, "double": self.double, "straddle": self.straddle,
                "throws": self.throws, "sweat": self.sweat, "pay_to_see": self.pay_to_see, "watch": self.watch_on, "credit": self.credit, "build": self.build, "flips": self.flips, "openface": self.openface, "craps": self.craps_on, "buy_min": self.buy_min, "buy_max": self.buy_max, "match": self.match,
                "ofc": self.ofc, "ofc_point": self._ofc_worth(), "ofc_jokers": self.ofc_jokers,
                "red_black": self.red_black, "red_black_amount": self._red_black_worth(),
                "house": self.house, "house_wait": self.house_wait, "side_bets": self.side_bets, "bounty_card": self.bounty_card, "hot_streak": self.hot_streak, "side": self.side, "side_amount": self.side_amount, "squids": self.squids, "rake": self.rake, "rake_cap": self.rake_cap, "game": self.games[self.game_index],
                # With dealer's choice nobody knows what comes next, or when.
                "next_game": self.games[(self.game_index + 1) % len(self.games)] if self.choice == "off" else None,
                **({"practice": True} if self.practice else {}), **({"cents": True} if self.cents else {}), **({"only": self.only} if self.only else {}),
                # 0: the next hand is a random game that is still to be drawn.
                "hands_left": None if self._dealers_choice else 0 if self._draw_due() else self.rotate_every - self.hands_in_game,
            },
            "menu": self._menu_view(),
            "people": [
                {"id": p.id, "name": p.name, "seat": p.seat, "stack": chips[p.seat] if self._in_hand(p) else p.stack,
                 "picture": self.pictures.get(p.id) if self.throws and p.token else None, "sitting_out": p.sitting_out, "away": p.sitting_out and p.timed_out, "connected": p.id in self.online, "left": p.token is None,
                 **({"bot": True} if p.id in self.bots else {}), **({"leaving": _ms(self.leaving[p.id])} if p.id in self.leaving else {}),
                 **({"leaving_hands": self.leaving_hands[p.id]} if p.id in self.leaving_hands else {}),
                 "bank": int(p.bank + 0.001)}  # before the turn that is running; its own part is in the timer
                for p in sorted(self.people.values(), key=lambda p: p.seat)],
            "watchers": [{"id": w.id, "name": w.name, "connected": w.id in self.online} for w in self.watchers.values()],
            "waitlist": self._line_view(),
            "full": self._room_for_new(soon=False) <= 0,  # who asks now goes on that list
            "hand": hand,
            "sweats": self._sweats_for(None),
            "house": house,  # a round with a bank, in place of a hand
            "house_past": self.house_past,
            "ofc": ofc,  # a hand of open-face, in place of a hand too
            "ofc_past": self.ofc_past,
            "fantasyland": [{"person": pid, "cards": n} for pid, n in self.fantasy.items()],
            "openface": self._openface_view(None),
            "craps": self._craps_view(),
            # While the hand runs: what was shown for money, by name and place. The number of a card would tell whether it was dealt or drawn.
            "shown": last["shown"] if last else {seat: self._seen_names(seat, self.hand) for seat in self.seen["open"]},
            "see": self._see_view(),
            "sells": self._sells_view(),
            "red_black": self._colour_view(), "red_black_picks": self._picks_view(),
            "rabbit": last.get("rabbit") if last else None,
            "pays": last.get("pays", []) if last else [],
            # Who got the squid of the last hand.
            "squid": last.get("squid") if last else None,
            # `seat`: who won more than half of the main pot, as squid counts it. `most`: who has the biggest share of it, as stand-up does.
            "winner": last.get("winner") if last else None,
            "round": self.round and self._round_view(),
            # From the stacks after each hand, which everybody has seen. `next`: what each other player pays if they win the next hand too.
            "streak": self.streak and {**self.streak, "next": self._streak_pays(self.streak["won"] + 1)},
            # `asked`: the games the host has turned on, with `later` when another round is played to its end first. `on`: those that are played, as everybody has said yes. `wait`: who is not dealt in before they
            # have said yes or no. Who is not in is for the host alone, below.
            "sides": {"asked": [{**_side_item(terms), **({"later": True} if game == "side" and self._held_back() else {})} for game, terms in self._asks().items()], "on": [t.split(":")[0] for t in self.on.values()],
                      "wait": [p.id for p in self._playing() if p.stack and self._must_say(p)]},
            # Never who has answered, or how: only that the question is open, and your own answer.
            "flip": {"amount": self.flip["amount"], "game": self._flip_game(), "deadline": _ms(self.flip["deadline"]),
                     "in": self._flip_in(), "needs": self._flip_needs(),
                     "eligible": self._flippers()}
                    if self.flip and self.flip["deadline"] is not None else None,
            "flip_next": self.flip["amount"] if self.flip and self.flip["deadline"] is None else None,
            "flip_by": {"person": self.flip["by"], "vote": self.flip.get("vote", False), **{k: self.flip[k] for k in ("of", "game", "double", "ok") if self.flip.get(k)}} if self.flip else None,
            "run_twice": self.asked and {"seats": sorted(self.people[pid].seat for pid in self.asked), "deadline": _ms(self.deadline),
                                         "twice": sorted(self.people[pid].seat for pid, yes in self.asked.items() if yes)},
            # The river waits for somebody to peel it, or is being peeled: from then on the card is there, and nothing that came of it.
            "peel": self._peel_view(),
            "timer": {"seat": self.people[self.see["to"]].seat, "deadline": _ms(self.see["until"]), "bank_deadline": _ms(self.see["until"])} if self.see else actor and {"seat": actor.seat, "deadline": self.deadline and _ms(self.deadline),
                                "bank_deadline": self.deadline and _ms(self._turn_ends())},
            # Everybody chooses at once what to pass, each with their own time. Who is in `waiting` has not chosen yet.
            "passing": {"waiting": [{"seat": self.people[pid].seat, "deadline": until and _ms(until), "bank_deadline": until and _ms(self._pass_ends(pid))}
                                    for pid, until in sorted(self.passing.items(), key=lambda x: self.people[x[0]].seat)]} if self.passing else None,
            "choosing": self.choosing and {"seat": self.people[self.choosing["person"]].seat, "deadline": self.choosing["deadline"] and _ms(self.choosing["deadline"]),
                                           "games": self._choices(), "bomb": self._bomb_size(), "double": self.double, "house": None, "ofc": self._ofc_offer()},
            "updating": self.held,
            "last_round": self._last_round_view(),
            "news": self.news and {k: self.news[k] for k in ("number", "person", "name", "was", "will", "next", "round")},
            "done": self._done_view(),
            "next_hand_at": None if self.choosing or self.held and now >= (self._deal_at() or 0) else self.next_at and _ms(self._deal_at()),
            # The next hand is held up for these people, who are out of chips. It does not say whether they asked for more.
            "rebuy_wait": {"people": [p.id for p in self._broke()], "from": _ms(self.next_at)}
            if self.next_at and not self.choosing and self._broke() and not (self.held and now >= self._deal_at()) else None,
            "chat": self.chat,
            "log": self.log,
            "history": [{"rabbit": None, "pays": [], "squid": None, "winner": None, **{k: v for k, v in h.items() if k not in ("seals", "log")}} for h in self.history],
        }

    def view_for(self, person_id: str, now: float) -> dict:
        """What the whole table sees, and on top of it what is this player's own."""
        me = self.people[person_id]
        until, may_back = self._back_until(me, now)
        view = {
            **self.public_view(now),
            "you": {
                "id": me.id, "seat": me.seat, "sitting_out": me.sitting_out, "has_pin": me.pin is not None, "limit": me.limit, "pick": me.pick and {k: v for k, v in me.pick.items() if k != "was_own"}, "pick_next": me.id == self.ahead and self.status == "playing" and not self.hand, "pick_soon": me.id == self._picks_soon(), "straddle": me.straddle,
                "runs": self.runs.get(me.id),
                "going": self.going.get(me.id),  # what they pressed in the middle of this hand
                "likes": self.likes.get(me.id),
                # Without asking, up to this in all. None: every rebuy asks, or none does.
                "credit": max(self.credit, self.credits.get(me.id, 0)) or None if me.id != self.host and me.id not in self.bots else None,
                # Your own cards won a bounty that nobody knows of. The others must not learn it, not even that there is one.
                "bounty_card": self.owed_card["amount"] if self.owed_card and self.owed_card["person"] == me.id else None,
                "top_up": self.tops.get(me.id) and {"to": self.tops[me.id]["to"], "match": self.tops[me.id]["to"] is None},
                "bought": self.bought.get(me.id),
                "red_black": self._my_colour(me), "red_black_every": self._my_kept_colour(me),
                "take_back": {"until": until and _ms(until)} if may_back else None,
                "flip_wait": self.flip_hands or None if self.flips and not self._allowed(me, "approve", now) else None,
                "flip_again": self._flip_again(me) if not self._allowed(me, "approve", now) else None,
                "can": [kind for kind, (need, _) in COMMANDS.items() if (self._allowed(me, need, now) or self._fills_in(me, kind, now)) and (self.flips or not kind.startswith("flip_")) and not self._beside_off(kind) and not self._shut(kind) and (not self.over or kind in AFTER)
                        and (kind != "rabbit" or self.hand or self.hunt or self.hunt_dice)],  # nothing to look at: a draw was still to come, or the server restarted
                "put_out": self.put_out.get(me.id),  # by whom
                "no_chips": {"amount": no["amount"], "by": no["by"]} if (no := self.no_chips.get(me.id)) and now < no["until"] else None,
                "held": self._held(me),  # bound in games beside this one, see beside.py
                "openface": self._openface_own(me, now),
                "craps": self._craps_own(me),
                "sides": self._my_sides(me),
                "move_request": next(
                    ({"request": r["id"], "until": _ms(r["ask_until"])} for r in self.requests.values()
                     if r["replaces"] == me.id and r["ask_until"] and r["ask_until"] > now), None),
            },
            **self._book_view(me, now),
        }
        view["sweats"] = self._sweats_for(me)
        if self._face_of(me.id):
            view["openface"] = self._openface_view(me)  # with their own cards
        if view["house"]:
            view["house"] = self._house_view(me)
        elif view["ofc"]:
            view["ofc"] = self._ofc_view(me)
        elif self.hand and self._in_hand(me):
            view["hand"] = self._hand_view(self.hand, me.seat)
        elif not self.hand and me.id in self.own:
            view["hand"] = self.own[me.id]
        if self.flip and view["flip"]:
            asked = me.id in self._flippers()
            view["flip"]["yours"] = self._flip_said(me.id) if asked else self.flip["answers"].get(me.id)
            view["flip"]["share"] = self._flip_share(me.id) if asked else None  # what it takes from you: less than the amount for who has less
        if self.hand and self.pay_to_see:
            view["sells"], view["you"]["sell"] = self._sells_view(me), self._sell_view(me)
        if self.see and self.see["to"] == me.id:
            view["see"]["no"] = self.see["no"]
            view["see"]["yours"] = None if self.see["card"] is None else self._places(me)[self.see["card"]]
        if self.asked and me.id in self.asked:
            view["run_twice"]["yours"] = self.asked[me.id]
        if self.choosing:
            view["choosing"]["yours"] = self.choosing["person"] == me.id
            if self.choosing["person"] == me.id:
                view["choosing"]["pressed"] = self.choosing.get("pressed")
            if view["choosing"]["yours"]:
                view["choosing"]["house"] = self._house_offer()  # how far it goes tells their limit
            if view["choosing"]["yours"] and self._phones():
                view["choosing"]["small"] = True  # that somebody here is on a phone. Not who, and not how many
        if self._actor() is me and view["hand"]:
            view["legal"] = {**_legal(self.hand.legal()), "roll": self._may_roll()}
            if may := self._may_see():
                view["legal"]["see"] = may
        elif self._may_pass(me) and view["hand"]:
            view["legal"] = {**_legal(self.hand.legal(me.seat)), "roll": False}
        if self.hand and self.hand.waiting == "bids" and self._in_hand(me):
            # The one place in which a bid is sent before all are in, and only to whoever made it.
            view["bid"] = {"most": self.hand.may_bid(me.seat), "yours": self.hand.own_bid(me.seat)}
        view.update(self._tools_view(me, now))
        return view

    def _book_view(self, me: Person | Watcher, now: float) -> dict:
        lets_in = self._lets_in(me, now)
        return {
            "ledger": self._ledger(),
            "payments": self._payments_view(),
            "rebuys": [{"person": p.id, "name": p.name, "amount": p.rebuy["amount"], "at": _ms(p.rebuy["at"]),
                        "approved": p.rebuy["approved"], "limit": p.rebuy.get("limit"),
                        "match": max((q for q in self.people.values() if q is not p and q.token), key=self._has).id if p.rebuy.get("match") and len(self.people) > 1 else None,
                        "outside": None if p.rebuy["approved"] else self._outside(p, p.rebuy["amount"])}
                       for p in sorted(self.people.values(), key=lambda p: p.rebuy["at"] if p.rebuy else 0)
                       if p.rebuy and (p is me or lets_in)],
            # Who asks to buy up to a sum without asking. For the same eyes as a rebuy.
            "bankrolls": [{"person": pid, "name": self.people[pid].name, "limit": r["limit"], "at": _ms(r["at"])}
                          for pid, r in self.raises.items() if pid == me.id or lets_in],
        }

    def _tools_view(self, me: Person | Watcher, now: float) -> dict:
        """What the host is sent on top of a player or, without a seat, of somebody who watches. The first part is also for who else lets people in."""
        view = {}
        if self._lets_in(me, now):
            view["requests"] = [
                {"id": r["id"], "name": r["name"], "note": r["note"], "stack": back and back["with"] or r["stack"], "limit": r.get("limit"), "ask": bool(r.get("ask")), "at": _ms(r["at"]),
                 "played_before": r["token"] in self.played,
                 "same_name_as": next((p.id for p in self.people.values()
                                       if p.token and same_name(p.name, r["name"])), None),
                 "twice": self._twin_request(r),
                 # What this very browser left with. Nothing says which name that was under.
                 "back": back,
                 # Names alone, so only a question to the host.
                 "near": [g["person"] for g in self.gone if g["person"] != "earlier" and g not in lines and close_name(g["name"], r["name"])]
                 if me.id == self.host else [],
                 "replaces": r["replaces"], "refused": r["refused"], "watch": bool(r.get("watch")), "wants_back": bool(r.get("wants_back")), "outside": None if r.get("watch") or back and back["with"] else self._seat_outside(r["stack"]), "watching": self.watcher(r["token"]) is not None}
                for r in self.requests.values() for lines, back in [(self._lines_of(r["token"]), self._back_view(r["token"]))]]
            if self._allowed(me, "approve", now):
                view["phones"] = self._phones()
        if me.id == self.host:
            # Of who left with chips: what they come back with, or that the host lets them buy in anew.
            view["comes_back"] = [{"line": g["person"], "stack": n, "free": bool(g.get("free"))} for g in self.gone if (n := self._back_with({**g, "free": False}))]
            view["docket"] = self.docket_view()
            here = self._playing()
            view["sides_said"] = [{"terms": t, "no": [p.id for p in here if self._said(p, t) is False], "open": [p.id for p in here if self._said(p, t) is None]}
                                  for t in self._asks().values()]
            view["likes"] = self.likes_view()
            view["credits"] = [{"person": pid, "limit": n} for pid, n in self.credits.items()]
            view["merged"] = [{"line": x["line"]["person"], **{k: x["line"][k] for k in ("name", "bought_in", "stack")}, "into": x["into"]}
                              for x in self._undoable()]
            # What was set and starts with the next hand, or after the round of stand-up or squid, so that a second page of the host's shows it and changes nothing back.
            view["next_settings"] = self.new_settings
            # And the chips the host has given somebody who is in the hand that runs: `set` a new total, `add` what comes on top.
            view["chips_next"] = [{"person": p.id, "add": self.adding.get(p.id, 0), "set": p.new_stack} for p in sorted(self.people.values(), key=lambda p: p.seat) if p.new_stack is not None or p.id in self.adding]
            view["pin_locked"] = [p.id for p in self.people.values() if now < p.pin_locked_until]
        return view

    def _ledger(self) -> list[dict]:
        # p.stack does not change until the hand is over, so chips already bet are still in it. What is set aside for a side game is theirs too.
        return ([_line(p.id, p.name, p.bought_in, p.stack + self.aside.get(p.id, 0), p.token is None, self.side_in.get(p.id, 0), self._beside_nets(p.id)) for p in sorted(self.people.values(), key=lambda p: p.seat)]
                + [_line(g["person"], g["name"], g["bought_in"], g["stack"], True, self.side_in.get(g["person"], 0), self._beside_nets(g["person"])) for g in self.gone]
                + ([_line("rake", "Rake", 0, self.raked, True)] if self.raked else []))  # nobody has these chips, and the lines still sum to zero

    def _phones(self) -> list[str]:
        """Who is here on a phone. Nobody to tell at a practice table."""
        return [] if self.practice else [p.id for p in sorted(self.people.values(), key=lambda p: p.seat) if p.token and p.id in self.online and p.id in self.small]

    def _my_sides(self, me: Person) -> list[dict]:
        """`ask`: they still have to say. `over`: how far past their own limit it can take them, which nobody else may learn."""
        out, ask = [], me in self._playing()
        for terms in self._asks().values():
            most, said = _side_item(terms)["most"], self._said(me, terms)
            out.append({"terms": terms, "answer": said, "ask": ask and said is None,
                        "over": max(0, me.bought_in + most - me.limit) if me.limit and most else 0})
        return out

    def _round_view(self) -> dict:
        r = self.round
        return {"kind": r["kind"], "amount": r["amount"], "cap": r.get("cap"), "total": r.get("total"), "remain": r.get("remain"), "stake": r.get("stake", 1), "need": r.get("need"),
                "people": [{"person": pid, "won": n, "aside": self.aside.get(pid, 0)} for pid, n in r["people"].items() if pid in self.people],
                # Left without a win. What they had set aside is paid out at the end.
                "left": [{"person": pid, "name": self._old_line(pid)["name"], "aside": n} for pid, n in self.aside.items() if n and pid not in self.people]}

    def _hand_view(self, hand: Hand, seat: int | None) -> dict:
        v = hand.view(seat)
        return {
            **{k: v[k] for k in ("hand", "game", "name", "kind", "bomb", "double", "places", "button", "turn", "to_act", "done", "street", "pot", "rake") if k in v},
            **({"bounty_card": self.named} if self.named else {}),
            "board": [_card(c, own=False) for c in v["board"]],
            **({"boards": [[_card(c, own=False) for c in b] for b in v["boards"]]} if "boards" in v else {}),
            "pots": [{"amount": p["amount"], "seats": list(p["seats"])} for p in v["pots"]],
            "players": [
                {**{k: s[k] for k in ("seat", "stack", "bet", "folded", "all_in", "shown", "mucked")},
                 "person": self.dealt[s["seat"]], "name": self.names[s["seat"]], "drew": list(s["drew"]), **({"split": True} if s.get("split") else {}),
                 **({"ready": s["ready"]} if "ready" in s else {}),
                 **({"partner": s["partner"], "decides": s["decides"]} if "partner" in s else {}),  # in a game for teams
                 # What they passed and got themselves, and have chosen now. The engine gives it to that seat alone.
                 **({"passed": [{k: p[k] for k in ("to", "gave", "from", "got")} for p in s["passed"]]} if s["seat"] == seat and "passed" in s else {}),
                 **({"passing": list(s["passing"])} if s["seat"] == seat and "passing" in s else {}),
                 "cards": [_card(c, own=s["seat"] == seat) for c in s["cards"]]}
                for s in v["players"]],
            "wins": [{k: w[k] for k in ("run", "pot", "half", "seat", "amount", "hand") if k in w} for w in v["wins"]],
            **({"roll": self.rolled} if self.rolled else {}),
            **({"auction": self._auction_view(v["auction"])} if "auction" in v else {}),
            **({"dice": {"seals": list(v["dice"]["seals"]), "thrown": [_die(d) for d in v["dice"]["thrown"]], "out": list(v["dice"]["out"])}} if "dice" in v else {}),
            **({"by_dice": {"kind": v["by_dice"]["kind"], "limit": v["by_dice"]["limit"], "seals": list(v["by_dice"]["seals"]), "thrown": [{"seat": d["seat"], **_die(d)} for d in v["by_dice"]["thrown"]]}} if "by_dice" in v else {}),
            "seals": [list(deck) for deck in v["seals"]],
            "log": [{k: e[k] for k in ("type", "seat", "amount", "count", "name", "deck", "run", "pot", "half", "open", "keep", "card", "to", "n", "of") if k in e} for e in v["log"]],
        }

    def _auction_view(self, a: dict) -> dict:
        return {"phase": a["phase"], "most": a["most"], "said": a["said"], "tied": a["tied"],
                "bids": a["bids"] and [{"seat": b["seat"], "amount": b["amount"]} for b in a["bids"]],
                "lots": a["lots"] and [{"cards": [_card(c, own=False) for c in lot["cards"]], "seat": lot["seat"]} for lot in a["lots"]],
                "deadline": _ms(self.deadline) if self.hand and a["phase"] in ("bids", "look") else None}

    # --- storage. SECRET: goes to the store and nowhere else ---

    _SAVED = ("build", "own_names", "requests", "declined", "kicked", "played", "host", "cohost", "locked", "status", "title", "stakes", "games",
              "rotate_every", "new_settings", "game_index", "hands_in_game", "button", "joins", "chat", "log",
              "history", "hand_id", "deadline", "next_at", "own_until", "gone",
              "starting_stack", "hand_number", "log_id", "seq", "events", "run_twice", "asked", "flip", "roll", "peel", "peeling",
              "choice", "draw", "even", "liked", "choosing", "chooser", "orbit", "kept", "picked",
              "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "bomb", "bomb_dice", "bombing", "double", "doubling", "practice", "bots", "asleep", "cents", "straddle",
              "bounty_card", "hot_streak", "named", "streak", "side", "side_amount", "squids", "said", "on", "rake", "rake_cap", "raked", "round", "aside", "side_in", "raises", "throws", "flips", "flip_hands", "flip_more",
              "house", "house_wait", "hosted", "side_bets", "house_next", "house_last", "house_past", "merged", "browsers", "put_out", "quiet", "missed", "sweat", "sweats", "runs", "credit", "credits", "coming", "passing", "chose", "closing", "done", "payments", "leaving", "leaving_hands", "going", "went", "counts", "usual", "likes", "like_names",
              "buy_min", "buy_max", "match", "tops", "pay_to_see", "see", "seen", "pictures", "unpictured", "waitlist", "adding",
              "ofc", "ofc_point", "ofc_jokers", "ofc_next", "ofc_last", "ofc_past", "ofc_full", "fantasy", "red_black", "red_black_amount", "colours", "colours_kept", "beside_net", "openface", "openface_game", "craps", "craps_game", "only")

    def dump(self) -> tuple[dict, dict | None]:
        self._tidy_pictures()
        state = {k: getattr(self, k) for k in self._SAVED}
        # "random" goes beside `choice`, now and for the next hand: an older version and its page do not know the word, and play the games in order.
        state["random"] = [self.choice == RANDOM, self.new_settings.get("choice") == RANDOM]
        if state["random"][0]:
            state["choice"] = "off"
        if state["random"][1]:
            state["new_settings"] = {**self.new_settings, "choice": "off"}
        if self.done:
            state["done"] = {**self.done, "paid": self._old_ticks()}
        # New games go beside the list as well: an older version cannot deal them, and plays the others. Each step is what the version before it knows.
        # Before the first of them there were no games that people put together.
        own = {g for g in (*self.games, *(self.new_settings.get("games") or [])) if g not in READY}
        state["new_settings"] = {k: v for k, v in state["new_settings"].items() if k != "names"}
        state["names_next"] = self.new_settings.get("names")
        if self.flip and self.flip.get("game") and self.flip["game"] not in (*READY, RANDOM):
            state["flip"], state["flip_game"] = {**self.flip, "game": None}, self.flip["game"]
        teams = {g for g in (*self.games, *(self.new_settings.get("games") or [])) if since_teams(g)}
        for key, new in (("hilo", {"plo8"}), ("teams", teams), ("named_since", set(NOW_NAMED.values())), ("own", own), ("dice", DICE), ("sohe5", {"sodrawbacc"}), ("auctions", AUCTIONS)):
            games, index = state["games"], state["game_index"]
            if set(games) & set(new):
                state[key] = [games, index]
                state["games"] = _older(games, new)
                state["game_index"] = state["games"].index(games[index]) if games[index] in state["games"] else 0
            if set(coming := state["new_settings"].get("games") or []) & set(new):
                state[f"{key}_next"] = coming
                state["new_settings"] = {**state["new_settings"], "games": _older(coming, new)}
        # With what is set aside: an older version reads this too, knows nothing of `aside`, and must not lose the chips.
        state["people"] = [{**asdict(p), "stack": p.stack + self.aside.get(p.id, 0)} for p in self.people.values()]
        if self.see and self.see["left"] is not None:  # an older version knows no offer, and must not find a turn without an end
            state["deadline"] = self.see["until"] + self.see["left"]
        state["online"] = sorted(self.online)
        state["watch"], state["watchers"] = self.watch_on, self._dump_watchers()
        state["away"], state["host_seen"] = self.host_away_since, self.host_seen
        if self.host in self.watchers and not self.closed:  # an older version knows only hosts with a seat, and finds the player who sits here longest
            state["host_now"] = [self.host, self.host_left, self.host_tries]
            state["host"] = min(((p.joined, p.id) for p in self.people.values() if p.token and p.id not in self.bots), default=(0, self.host))[1]
        state["dealt"] = [[seat, pid, self.names[seat]] for seat, pid in self.dealt.items()]
        state["known"] = list(READY)
        return state, self.hand.dump() if self.hand else None

    @classmethod
    def load(cls, state: dict, hand: dict | None, clock: Clock, now: float) -> "Table":
        t, raw, stored = cls(clock), state, (state := _renamed(state))
        # These are missing from tables stored by older versions.
        state = {"gone": [], "starting_stack": t.starting_stack, "hand_number": 0, "log_id": t.log_id, "seq": 0,
                 "events": [], "online": [], "run_twice": t.run_twice, "asked": None, "flip": None, "roll": t.roll, "peel": t.peel, "peeling": None,
                 "choice": t.choice, "draw": t.draw, "even": t.even, "liked": t.liked,
                 "choosing": None, "chooser": None, "orbit": None, "kept": None, "picked": {}, "own_until": None,
                 "act_seconds": t.act_seconds, "pick_seconds": t.pick_seconds, "bank_seconds": t.bank_seconds, "bank_hands": t.bank_hands,
                 "bomb": 0, "bomb_dice": "off", "bombing": False, "double": False, "doubling": False, "practice": False, "bots": [], "asleep": False, "cents": False, "straddle": False,
                 "bounty_card": 0, "hot_streak": 0, "named": None, "streak": None, "side": "off", "side_amount": 0, "squids": 0, "said": {}, "on": {}, "rake": 0, "rake_cap": 0, "raked": 0, "round": None, "aside": {}, "side_in": {}, "raises": {}, "throws": True, "flips": True, "flip_hands": 0, "flip_more": False,
                 "house": False, "house_wait": 3, "hosted": {}, "side_bets": False, "house_next": None, "house_last": None, "house_past": [],
                 "merged": [], "browsers": {}, "put_out": {}, "quiet": [], "missed": {}, "sweat": True, "sweats": {}, "runs": {}, "credit": 0, "coming": {}, "passing": None, "chose": {}, "closing": None, "done": None, "payments": [], "leaving": {}, "leaving_hands": {}, "going": {}, "went": {}, "own_names": {}, "build": "host", "counts": t.counts, "usual": t.usual, "likes": t.likes, "like_names": t.like_names, "buy_min": 0, "buy_max": 0, "match": True, "tops": {},
                 "pay_to_see": False, "see": None, "seen": dict(NOTHING_SEEN), "pictures": {}, "unpictured": [], "waitlist": [], "adding": {}, "kicked": [],  # the host of a table from before turns pay to see on
                 "ofc": "off", "ofc_point": 0, "ofc_jokers": False, "ofc_next": None, "ofc_last": None, "ofc_past": [], "ofc_full": False, "fantasy": {},
                 "red_black": False, "red_black_amount": 0, "colours": {}, "colours_kept": {}, "beside_net": {}, "openface": state.get("flips", True), "openface_game": None, "craps": False, "craps_game": None, "only": None,
                 # Until Dec 28 2026 every limit was one that the host had agreed to.
                 "credits": {p["id"]: p["limit"] for p in state["people"] if p.get("limit")}, **state}
        for key in ("auctions", "sohe5", "dice", "own", "named_since", "teams", "hilo"):  # the longest list last
            if key in state:
                state["games"], state["game_index"] = state[key]
            if f"{key}_next" in state:
                state["new_settings"] = {**state["new_settings"], "games": state[f"{key}_next"]}
        if state.get("names_next") is not None:
            state["new_settings"] = {**state["new_settings"], "names": state["names_next"]}
        if state.get("flip") and "flip_game" in state:
            state["flip"] = {**state["flip"], "game": state["flip_game"]}
        state["waitlist"] = [{"ask": x.get("by") is not None, **x} for x in state["waitlist"]]  # until Dec 29 2026 the host's yes was one to their limit too
        state["seen"] = {**NOTHING_SEEN, **state["seen"]}
        now_random, next_random = state.get("random", (False, False))
        if now_random:
            state["choice"] = RANDOM
        if next_random:
            state["new_settings"] = {**state["new_settings"], "choice": RANDOM}
        known = set(stored.get("known") or (_FIRST_GAMES if "double" not in stored else _FIRST_GAMES | _SECOND_GAMES))  # every game of the version that stored it
        t.wider = state["choice"] != "off" and known < set(READY) and {g for g in state["games"] if g in READY} == known
        if "squids" not in stored:  # it had the most squids for one player instead: the same most to lose
            n = max(3, sum(bool(p["token"]) for p in state["people"])) - 1
            cap = state.get("side_cap", 3)
            state["squids"] = min(24, cap * n) if state["side"] == "squid" else 0
            new = {k: v for k, v in state["new_settings"].items() if k != "side_cap"}
            if new.get("side", state["side"]) == "squid":
                new["squids"] = min(24, state["new_settings"].get("side_cap", cap) * n)
            state["new_settings"] = new
        for k in cls._SAVED:
            setattr(t, k, state[k])
        if t.wider:  # had every game there was: the host chose "all", so the new ones are in as well. Once
            now_on = t.games[t.game_index]
            t.games = [*READY, *(g for g in t.games if g not in READY)]
            t.game_index = t.games.index(now_on)
        t.people = {p["id"]: Person(**p) for p in state["people"]}
        t.own_names, t.like_names = ({key: name for key, name in names.items() if key not in READY} for names in (t.own_names, t.like_names))
        if t.new_settings.get("names"):
            t.new_settings = {**t.new_settings, "names": {key: name for key, name in t.new_settings["names"].items() if key not in READY}}
        for p, was in zip(state["people"], raw["people"]):  # a game somebody put together and picked ahead has a name now: they still get it, also where the host has not put that on
            if p.get("pick") and p["pick"]["game"] != was["pick"]["game"]:
                t.people[p["id"]].pick = {**{k: v for k, v in p["pick"].items() if k != "name"}, "was_own": True}
        if t.done:
            ticks, t.done = t.done.get("paid", []), {k: v for k, v in t.done.items() if k != "paid"}
            if "payments" not in stored:  # by a version that only had ticks
                t._load_ticks(ticks)
        t.pictures = {pid: face for pid, face in t.pictures.items() if face in get_args(Face)}
        for pid in t.people:
            t.people[pid].stack -= t.aside.get(pid, 0)
        if "said" not in stored:  # what runs goes on, and nobody is asked before something changes
            new, t.new_settings = t.new_settings, {}
            t.on, t.new_settings = t._asks(), new
            t.said = {pid: dict.fromkeys(t.on.values(), True) for pid, p in t.people.items() if p.token}
        t.dealt = {seat: pid for seat, pid, _ in state["dealt"]}
        t.names = {seat: name for seat, _, name in state["dealt"]}
        t.hand = (Round if "house" in hand else Deal if "ofc" in hand else hand_class(hand["game"])).load(hand) if hand else None
        t.logged = t.told = len(t.hand.log) if t.hand else 0
        if offer := state.get("offer"):  # an older version was asking the others about a roll: the same player decides again
            t.deadline = None if offer["left"] is None else now + offer["left"]
        # The clock kept running while we were down, but nobody could act: leave time to reconnect.
        t.deadline = None if t.see else t.deadline and max(t.deadline, now + RESTART_GRACE)
        t.see = t.see and {**t.see, "until": max(t.see["until"], now + RESTART_GRACE)}
        t.passing = t.passing and {pid: until and max(until, now + RESTART_GRACE) for pid, until in t.passing.items()}
        t.chose = {pid: {**x, "until": x["until"] and max(x["until"], now + RESTART_GRACE)} for pid, x in t.chose.items()}
        # Nobody is connected, but most were a moment ago. The server takes away those who do not come back.
        t.watch_on = state.get("watch", True)
        t._load_watchers(state.get("watchers", []))
        if (kept := state.get("host_now")) and kept[0] in t.watchers:
            t.host, t.host_left, t.host_tries = kept
        t.online = {pid for pid in state["online"] if pid in t.watchers or pid in t.people and t.people[pid].token}
        # A practice table left long ago must not look like one in use, or a restart would leave no room for new ones.
        t.host_away_since = None if t.host in t.online else t.practice and state.get("away") or now
        t.host_seen = now if t.host in t.online else state.get("host_seen", now)
        if t.flip and t.flip["deadline"] is not None:
            t.flip = {**t.flip, "deadline": max(t.flip["deadline"], now + RESTART_GRACE)}
        if t.choosing and t.choosing["deadline"] is not None:
            t.choosing = {**t.choosing, "deadline": max(t.choosing["deadline"], now + RESTART_GRACE)}
        t._each("wake", now + RESTART_GRACE)
        t.waitlist = [{**x, "until": x["until"] and now + clock.seat} for x in t.waitlist]  # who was asked is asked anew
        if isinstance(t.hand, Hand) and t.hand.to_pass and not t.passing:  # stored by a version in which they split and threw away in turn
            t._advance(now, moved=False)
        if not t.seq:
            t._record_snapshot(now)
        t._schedule(now)
        return t


WENT_BACK = {"discards": "discards", "folded": "folded cards", "both": "folded cards and discards"}
NOTHING_SEEN = {"offers": 0, "turn": None, "open": {}, "due": [], "order": {}, "stamp": {}, "sells": {}, "sold": 0, "sold_at": {}, "after": []}  # never changed in place
SEE_OFFERS = 2  # in one hand, of both players together
SELL_WAIT = 20  # seconds from one offer of yours to the next
LAST = ("back", "left_at", "free")  # of a ledger line: what its person comes back with

_FIRST_GAMES = {"nlhe", "plo", "plo5", "plo6", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"}  # every game there was before double boards
_SECOND_GAMES = {"pineapple", "sohe", "drawmaha49", "tictacbacc"}  # and those that came with them. Later versions store what they know


def _renamed(x):
    """What was stored, with the names of today for games that people put together before they had one."""
    if isinstance(x, dict):
        return {NOW_NAMED.get(k, k): _renamed(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_renamed(v) for v in x]
    return NOW_NAMED.get(x, x) if type(x) is str else x


def _older(games: list[str], new) -> list[str]:
    """Those that a version without the `new` ones knows. It cannot do with none."""
    return [g for g in games if g not in new] or ["nlhe"]


def _payable(amount: int, squids: int) -> bool:
    """Is it something, and can the most it costs be paid with a buy-in?"""
    return 0 < amount * max(squids, SEATS + AUTO_SQUIDS) <= MAX_CHIPS


def _side_item(terms: str) -> dict:
    """`most`: what one can lose at most, in a round of stand-up or squid with every seat taken, or in a hand with the bounty card. None: a hot streak has no end."""
    game, amount, squids = (int(x) if x.isdigit() else x for x in terms.split(":"))
    most = {"card": amount, "streak": None}.get(game, amount * (squids or SEATS + (AUTO_SQUIDS if game == "squid" else -1)))
    return {"terms": terms, "game": game, "amount": amount, "squids": squids or None, "most": most}


def _side_name(terms: str) -> str:
    return {"stand": "Stand-up", "squid": "Squid", "card": "Bounty card", "streak": "Hot streak"}[terms.split(":")[0]]


def _undrawable(draw: str, games: list[str], bomb: float) -> str | None:
    """Why random hands of this kind cannot be dealt. Said when it is set, so that nothing else is dealt in their place."""
    if draw == "double_bombs" and not any(game_of(g).double or game_of(g).two for g in games):
        return "no_double"
    return "invalid" if draw != "game" and not bomb else None


def _named(names: dict[str, str], games: list[str]) -> dict[str, str]:
    """Only for games on the list, so nobody can store words here that no one sees."""
    return {key: name for key, name in names.items() if key in games}


def _seats(games: list[str]) -> int:
    """The most players every one of these games has cards for."""
    return min(SEATS, *(game_of(g).seats for g in games))


def _without(d: dict, key: str) -> dict:
    """A new one: the old may be on its way to the disk."""
    return {k: v for k, v in d.items() if k != key}


def _line(person: str, name: str, bought_in: int, stack: int, left: bool, side: int = 0, beside: dict | None = None) -> dict:
    """beside: what of the result came from which game beside this one. It is in `bought_in`: a win is chips taken off the table, a loss chips brought. side: how much of `bought_in` was an automatic buy-in for a side game or the bank. The host may have taken chips back since."""
    side = min(side, bought_in)
    return {"person": person, "name": name, "bought_in": bought_in, "stack": stack, "net": stack - bought_in, "left": left, **({"side": side} if side > 0 else {}), **({"beside": beside} if beside else {})}


def _chips_in(log: list[dict]) -> dict[int, int]:
    """What each seat put in, from a hand's public log. Bets and raises there are totals for the street."""
    paid: dict[int, int] = {}
    bets: dict[int, int] = {}
    streets = 0
    for e in log:
        kind, seat = e["type"], e.get("seat")
        if kind == "street":
            streets += 1
            if streets > 1:  # the blinds come before the first one and count towards it
                bets = {}
        elif kind in ("bet", "raise", "complete"):
            paid[seat] = paid.get(seat, 0) + e["amount"] - bets.get(seat, 0)
            bets[seat] = e["amount"]
        elif kind in ("ante", "bid", "blind", "straddle", "bring_in", "call", "join"):
            paid[seat] = paid.get(seat, 0) + e["amount"]
            if kind not in ("ante", "bid"):
                bets[seat] = bets.get(seat, 0) + e["amount"]
    return paid


def hand_winner(hand: Hand) -> int | None:
    """The seat that won the hand: more than half of the main pot, over all its parts, boards and runs together. Exactly half is nobody's,
    side pots do not count, and when everybody else folds the last one has it all. For the hot streak and squid; stand-up asks most_of_main."""
    return next((seat for seat, share in _pot_shares(hand, 0).items() if share > Fraction(1, 2)), None)


def most_of_main(hand: Hand) -> list[int]:
    """The seat with the biggest share of the main pot, or all that have as much. For stand-up."""
    got = _pot_shares(hand, 0)
    return sorted(seat for seat, share in got.items() if share == max(got.values()))


def _pot_shares(hand: Hand, pot: int) -> dict[int, Fraction]:
    """What part of a pot each seat won. Counted in shares and not in chips, so that no odd chip decides."""
    parts, runs, got = len(hand.rules["hands"]), {}, {}
    for w in hand.wins:
        if w["pot"] == pot:
            runs.setdefault(w.get("run"), {}).setdefault(w["half"], {})[w["seat"]] = w["amount"]
    for halves in runs.values():
        if len(halves) < parts and len({seat for won in halves.values() for seat in won}) > 1 and sum(sum(won.values()) for won in halves.values()) < parts:
            return {}  # fewer chips than parts, shared: some parts were for nothing, and nobody knows whose they were
        for half, won in halves.items():
            whole = parts - len(halves) + 1 if half in (None, "omaha", "high") else 1  # the first part has that of any part nobody had a hand for
            for seat in won:
                got[seat] = got.get(seat, 0) + Fraction(whole, parts * len(won) * len(runs))
    return got


def _size(hand: Hand, stakes: dict) -> int:
    """Of the pot, for the time people want after it: 0 small, 1 usual, 2 big. What nobody called is not in it, and what the rake took is."""
    pot, end = (sum(w["amount"] for w in hand.wins) + hand.raked) / (stakes["big_blind"] or 2 * stakes["small_bet"]), hand.stacks()
    put = {s: start - end[s] + sum(w["amount"] for w in hand.wins if w["seat"] == s) for s, start in hand.start}
    deep = any(2 * put[s] >= start for s, start in hand.start)  # half of somebody's stack
    return 2 if pot >= BIG_POT or pot >= 20 and deep else 1 if pot >= 15 else 0


def _pay_time(pay: dict) -> float:
    """What static/sides.js takes for one payment, and time to read it."""
    return PAY + (PAY_SQUIDS * len(pay["moves"]) if pay["kind"] == "squid" else 0)


def _show_time(h: dict, told: int, pays: list[dict] = ()) -> float:
    """Seconds that static/table.js takes to show the end of a hand. They know the first `told` lines of its log. Only what everybody
    sees counts. A roll has Clock.roll on top of this. tools/check_pace.py measures the page against it."""
    if pays:  # there are 2 seconds before the first one, with the squid on its way, and the last one needs as much less
        lost = [_pay_time(p) for p in pays if p["kind"] in ROUNDS and not p["left"]]  # all who lose a round pay at once
        return _show_time(h, told) + max(lost, default=0) + (PAY if len(lost) < len(pays) else 0)  # and before or after them everything else does
    game = game_of(h["game"])
    parts = len(game.rules["hands"])
    won: dict[int, int] = {}
    for w in h["wins"]:
        won[w["seat"]] = won.get(w["seat"], 0) + w["amount"]
    log, flip, shows, time = h["log"][told:], h.get("kind") == "flip", 0, 0
    street = max((i for i, e in enumerate(h["log"][:told]) if e["type"] == "street" and e["name"] != "preflop"), default=0)
    if any(e["type"] in ("blind", "straddle", "ante", "call", "bet", "raise") for e in h["log"][street:]) and not (game.dice and any(e["type"] == "show" for e in h["log"][:told])):
        time += .75  # bets go to the pot
    if flip and not told:  # later in Crayfish: only a die is new
        n = len(h["players"][0]["cards"]) or 5
        time += 1.14 + len(h["players"]) * .14 + n * len(h["players"]) * (.04 if n > 2 else .075) + n * .07
    elif h.get("bomb") and not told:  # everybody was all in with their antes: the hand begins and ends in one go
        n = [len(p["cards"]) for p in h["players"]]
        time += 1.75 + (1.92 if h.get("by_dice") else .14 * len(n)) + sum(n) * (.04 if max(n) > 2 else .075) + .23 + max(n) * .07
    for i, e in enumerate(log):
        kind = e["type"]
        if kind == "show" and not h.get("roll"):
            shows += 1
            time += .06 if flip else .42
        elif kind == "muck" and not h.get("roll"):
            time += .2
        elif kind == "die":
            time += DIE
        elif kind == "street" and e["name"] in RUNOUT and not (game.dice and e["name"] != "flop"):
            time += .62 if e.get("run") else RUNOUT[e["name"]] + (.8 if e["name"] == "edges" else .26) * bool(h.get("double"))  # two boards: one row after the other
        elif kind == "run_twice":
            time += .7
        elif kind == "draw":
            time += .75 + .11 * e["count"]
        elif kind == "pass" and log[i - 1]["type"] != "pass":
            time += 1.03  # everybody's cards go at once
        elif kind == "draw_keep":
            time += .71
        elif kind == "reshuffle":
            time += SHUFFLE
        elif kind in ("discard", "split") and log[i - 1]["type"] != kind:
            time += .45  # so do these
        elif kind == "turned":  # everybody was all in with their bids
            time += .6
        elif kind in ("call", "bet", "raise") and any(e["seat"] in (p["seat"], p.get("partner")) and p["stack"] == won.get(p["seat"], 0) for p in h["players"]):
            time += .9  # all in
    if h.get("double") and game.recipe.side:
        time += .2  # two squares: more cards to set out and to light
    if shows and any(e["type"] == "street" for e in log):
        time += .5  # the win chances before the next card
    if h.get("roll"):
        time += .32 + .42 * sum(not p["folded"] or p["seat"] == h["roll"]["seat"] for p in h["players"])  # their hands open one by one
    if not any(w["hand"] for w in h["wins"]):
        return time + .59  # everybody else folded
    # Every part of the pot on each board is told on its own, the five you hold once.
    if any(w["half"] for w in h["wins"]):
        own = [k for k in halves([hand_type(k) for k in game.rules["hands"]]) if k in ("draw", "points", "few")]
        said = [k for k in own if any(w["half"] == k for w in h["wins"])]  # a pot of two chips has nothing for a third part
        lines, time = (parts - len(own)) * (2 if "boards" in h else 1) + len(said), time + .42
    else:
        by: dict[int, list[int]] = {}
        for w in h["wins"]:
            by.setdefault(w["pot"], []).append(w["seat"])
        lines = 2 if "boards" in h else len({tuple(sorted(seats)) for seats in by.values()})  # a side pot that others won is told on its own
    return time + .26 + (5.6 if lines == 1 else {2: 3, 3: 2.5}.get(lines, 2) * lines)


def _how_many(card: int | None) -> str:
    return "all" if card is None else "one"


def _in_order(line: dict, game: str, cards) -> list[str]:
    """`cards` of a hand as they are shown, by name. line: the hand as its owner sees it. Sorted, because the order of a hand tells which cards were drawn last.
    A split hand that is shown whole keeps its two parts."""
    whole = [c["card"] for c in line["cards"]] if line.get("split") and len(cards) == len(line["cards"]) else []
    cut = game_of(game).cut if whole else 0
    return sorted(whole[:cut]) + sorted(whole[cut:]) or sorted(cards)


def _card(c: dict, own: bool) -> dict:
    if c.get("down"):
        return {"down": True}
    card = {k: c[k] for k in ("card", "deck", "i", "salt")}
    return {**card, "visible": c["visible"]} if own else card


def _die(d: dict) -> dict:
    return {k: d[k] for k in ("n", "i", "salt")}


def _legal(legal: dict) -> dict:
    r, d = legal["raise"], legal["draw"]
    return {"fold": legal["fold"], "check": legal["check"], "call": legal["call"],
            "raise": r and {k: r[k] for k in ("kind", "min", "max", "pot")}, "draw": d and {k: d[k] for k in ("max", "open", "from") if k in d}, "draw_keep": legal["draw_keep"],
            **({"pick": dict(legal["pick"])} if "pick" in legal else {}), **({"take": list(legal["take"])} if "take" in legal else {})}


def _ms(t: float) -> int:
    return int(t * 1000)
