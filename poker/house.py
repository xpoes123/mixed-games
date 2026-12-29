"""One round of blackjack or baccarat against a player who is the bank. `Round` has the rules and the deck, `HouseTable` is the table's side of it.

"Bank" is what people read. In the code it is the house, because `bank` there is the time bank.
While a round runs it is `Table.hand`, in place of a poker hand: so it is stored, held for an update, voided and waited for in the same way.
Stacks do not change until it is over. Nothing here may put a card in an exception message or a log.

In blackjack and the side bets the rules are chosen so that nobody has an edge worth the name; baccarat is the one of every casino. tools/bank_odds.py measures it and says what other
rules would give.

Blackjack: two packs, shuffled for every round. The bank stands on every 17 and looks for a blackjack at once. A blackjack pays 3 to 2, and bets
are even amounts so that this is never rounded. Double on any first two cards, also after a split. One split for each player, any two cards of the
same worth, aces too, and those are played on like any hand. No insurance, no surrender. All cards of the players lie open, only the bank's second
card does not.
Baccarat: punto banco, one pack. Player pays 1 to 1, banker the same less a commission of 5 %, which stays with the bank. On a tie both get their bets back, and a bet on it pays 8 to 1.
What a win on the banker pays is rounded down to a whole chip (or cent), but is at least 1: nobody wins nothing.
Until December 29 there was no commission: a tie at 0, 1 or 2 counted as a win for the player's side, and a tie paid 9 to 1, or 11 to 1 when both sides took a third card. A round from then has
no `fee` and is paid by that. The other way round, a version from before the commission cannot read a round that has one (`dump`): it calls it off, and nobody has lost anything.

The bank sets the max bet, the most that one player may bet, and every bet up to it is good. Whoever loses more than their stack, the bank or a player, pays the rest
from their bankroll: an automatic buy-in when the round is over, see `Table._from_bankroll`. Only somebody's own limit can stop that, so `purses` has for each seat the
most it can lose, None without a limit. The max bet of a bank with a limit is so low that it can pay whatever happens (`WORST`): then nothing in the round is ever
refused because of the bank, and nobody can read its limit off that. A tie pays so much that it has a max of its own (`tie_top`): what such a bank can still pay, as a round number.
With `sides_on` there are small side bets too, see poker/sidebets.py: up to a fifth of the max bet each, only together with a bet, and paid when the round is over.
They are decided by the first cards, and kept from then on (`side_made`), as a split moves those. The bank's worst case has them in it (`worst`).
Baccarat may be peeled, see `turned`: whoever bet the most on a side turns that side's cards, as in a casino. The whole round is dealt in one go, as without it; what still lies
face down is in no view, nor is there a result, a third card nobody has got to yet or what a side bet has won.
Rounds from before this have no `purses`: there the bank stands behind the bets with its stack, `cap`, and a double, a split or a tie can be too much for it. Rounds from
before there was a max bet have no `max_bet` either, and a `cap` that the bank had set and all share. Both are only played to their end.
"""
import secrets
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from poker import sidebets
from poker.engine import CARDS, IllegalAction, seal

GAMES = {"blackjack": {"name": "Blackjack", "packs": 2, "spots": ("hand",)},
         "baccarat": {"name": "Baccarat", "packs": 1, "spots": ("player", "banker", "tie")}}
FEE = 5  # percent of a win on the banker, for the bank
TIE = 8
LOW_TIE, OLD_TIE, LONG_TIE = 2, 9, 11  # only for rounds without a fee: a tie up to here wins for the player's side, what a tie pays, and with six cards
MAX_PAST = 20
# What the bank gains on average, in percent of what is bet: from, to. In blackjack against the best play and against a sensible friend, in baccarat on banker and on player
# (on a tie it is 15.746, which would say nothing about a usual round).
# From tools/bank_odds.py, which reads them here; tests/test_house_odds.py measures them again.
EDGE = {"blackjack": (.055, .911), "baccarat": (1.012, 1.286)}
WAITS = (0, 2, 3, 5)  # orbits before somebody can be the bank again. No 1: the button never comes back sooner, so that would be no wait
WORST = {"blackjack": 4, "baccarat": 1}  # times the max bet, the most one player can win: a split with both hands doubled. A tie pays TIE times its own max
MAX_BET = 10_000_000  # table.MAX_CHIPS
PAUSE = 2.6  # seconds before the first decision, while the page shows the deal
DEALT, TURNED = 1.6, 1.9  # peeling: what the page needs to deal four cards and open the first, and to turn over a card that was peeled and get to the next. See PACE in static/house.js


def worth(cards: list[str]) -> tuple[int, bool]:
    """Blackjack: (the best total, does an ace count 11 in it)."""
    total = sum(1 if c[0] == "A" else 10 if c[0] in "TJQK" else int(c[0]) for c in cards)
    soft = total <= 11 and any(c[0] == "A" for c in cards)
    return total + 10 * soft, soft


def points(cards: list[str]) -> int:
    """Baccarat."""
    return sum(0 if c[0] in "TJQK" else 1 if c[0] == "A" else int(c[0]) for c in cards) % 10


def banker_draws(total: int, third: int | None) -> bool:
    """`third`: what the player's third card is worth, None if the player stood."""
    if third is None:
        return total <= 5
    return total <= 2 or total == 3 and third != 8 or total == 4 and 2 <= third <= 7 or total == 5 and 4 <= third <= 7 or total == 6 and third in (6, 7)


def _new_deck(packs: int) -> dict:
    """As in engine.py: `cards` sits at public positions, `order` is the secret order the positions are dealt in."""
    rng, n = secrets.SystemRandom(), 52 * packs
    return {"cards": rng.sample(CARDS * packs, n), "salts": [secrets.token_hex(16) for _ in range(n)], "order": rng.sample(range(n), n)}


def _pay(spot: str, bet: int) -> int:
    """The most this bet can win where the bank has a `cap`: by the rules before the fee, which paid more."""
    return bet * 3 // 2 if spot == "hand" else bet * LONG_TIE if spot == "tie" else bet


def _bet_for(spot: str, room: int) -> int:
    """The biggest bet that cannot win more than `room`."""
    return max(0, 2 * room // 3 // 2 * 2 if spot == "hand" else room // LONG_TIE if spot == "tie" else room)


def cover(game: str, stack: int, others: int) -> int:
    """The highest max bet with which a bank with this stack can pay all the others at once: in blackjack a blackjack for each."""
    return _bet_for(GAMES[game]["spots"][0], stack // others)


def worst(game: str, max_bet: int, sides: bool = False, tie_max: int = 0, tie: int = TIE) -> int:
    """The most one player can win from the bank. They have one bet, so it is on a tie or not."""
    return max(max_bet * WORST[game], tie_max * tie) + sides * sidebets.side_max(max_bet) * sidebets.WORST[game]


def top_bet(game: str, purse: int | None, others: int, sides: bool = False) -> int:
    """The highest max bet of a bank that can lose this much in all. None: as much as a bet can be."""
    most = MAX_BET if purse is None else max(0, bisect_right(range(MAX_BET + 1), purse // others, key=lambda n: worst(game, n, sides)) - 1)
    return most - most % 2 if game == "blackjack" else most


def tie_top(purse: int | None, others: int, max_bet: int, sides: bool = False) -> int:
    """The most for a bet on the tie: the max bet, or if the bank cannot pay that to all of them 1, 2 or 5 and noughts. Everybody sees it, and the exact amount would say how far
    the bank's limit goes. choose.js works it out too. 0: no bets on a tie."""
    if purse is None or (n := (purse // others - sides * sidebets.side_max(max_bet) * sidebets.WORST["baccarat"]) // TIE) >= max_bet:
        return max_bet
    ten = 10 ** (len(str(n)) - 1)
    return max((d * ten for d in (1, 2, 5) if d * ten <= n), default=0)


# ---- the book: the best move by our own rules, for a hand and the bank's open card. Cards here are 1 for an ace to 10 for all tens ----

BOOK = Path(__file__).with_name("book21.txt")  # made by tools/bank_odds.py --book


def kind(up: int, cards: list[int]) -> str:
    """Most hands of the same total do the same. 9:16 is a hard 16 against a 9, s for an ace that counts 11, 2 for the first two cards."""
    total, soft = sum(cards), 1 in cards and sum(cards) <= 11
    return f"{up}:{total + 10 * soft}{'s' * soft}{'/2' * (len(cards) == 2)}"


def key(up: int, split: int, cards: list[int]) -> str:
    """This very hand. After a split it matters that another such card is gone."""
    return f"{up}:{split}:{','.join(map(str, sorted(cards)))}"


@lru_cache(maxsize=1)
def _book() -> dict[str, str]:
    return dict(line.split() for line in BOOK.read_text().splitlines())


def book(codes: list[str], up: str, double: bool, split: bool, after_split: bool) -> str:
    """What to do with these cards, by nothing but them, the bank's open card and what may be done."""
    cards, bank = [worth([c])[0] % 11 or 1 for c in codes], worth([up])[0] % 11 or 1
    moves = _book().get(key(bank, cards[0] if after_split else 0, cards)) or _book()[kind(bank, cards)]
    return next(name for m in moves if (name := {"S": "stand", "H": "hit", "D": double and "double", "P": split and "split"}[m]))


def _sizes(big: int) -> list[int]:
    """Max bets to offer. Blackjack takes only even bets."""
    return [n * big * (1 + big % 2) for n in (1, 2, 5, 10, 25, 50, 100)]


class Round:
    """As much like engine.Hand as the table needs. `seats`: everybody dealt in with their stack, the bank too."""
    last_call = False

    @classmethod
    def new(cls, round_id: str, game: str, seats: list[tuple[int, int]], bank: int, cap: int, max_bet: int | None = None,
            purses: dict[int, int | None] | None = None, sides_on: bool = False, peel: bool = False) -> "Round":
        if game not in GAMES or not 1 <= cap <= dict(seats)[bank] or len(seats) < 2 or max_bet is not None and not 1 <= max_bet <= (
                top_bet(game, purses[bank], len(seats) - 1, sides_on) if purses else cover(game, cap, len(seats) - 1)) or sides_on and not (purses and max_bet):
            raise ValueError("bad round")
        r = cls()
        ring = sorted(seats, key=lambda s: (s[0] <= bank, s[0]))  # left of the bank first, the bank last
        r.id, r.game, r.bank, r.cap, r.max_bet, r.start = round_id, game, bank, cap, max_bet, [list(s) for s in ring]
        r.purses = purses and dict(purses)
        r.sides_on = sides_on
        r.tie_max = None if game != "baccarat" else tie_top(purses[bank], len(seats) - 1, max_bet, sides_on) if purses and max_bet else max_bet
        r.fee = FEE if game == "baccarat" else 0  # by which rules it is paid
        r.side_bets = {}  # seat -> {side bet: amount}. Only who has a bet too
        r.side_made = {}  # seat -> {side bet: what it won with, or None}, from the deal on
        r.deck, r.used = _new_deck(GAMES[game]["packs"]), 0
        r.bets = {}  # seat -> [amount, spot], or None: not this time
        r.hands = {}  # blackjack: seat -> [{"cards": positions, "bet", "end": None while it is played, "split", "doubled"}]
        r.sides = {"bank": [], "player": [], "banker": []}  # positions. "bank" in blackjack, the other two in baccarat
        r.hidden = False  # the bank's second card
        r.at = None  # [seat, which hand]
        r.peel, r.turned = peel and game == "baccarat", None  # turned: how many cards have been, once they are dealt to be peeled
        r.betting, r.done, r.turn, r.log = True, False, 0, []
        return r

    _KEPT = ("id", "game", "bank", "cap", "max_bet", "start", "deck", "used", "sides", "hidden", "at", "betting", "done", "turn", "log")

    def dump(self) -> dict:
        """SECRET. JSON has no numbers as keys, hence the lists."""
        kept = {k: getattr(self, k) for k in self._KEPT}
        if self.squeezed:
            # Kept as it was before the cards, and how far it has got. load() deals the same cards again, and so does a version from before there was peeling, after a rollback.
            kept |= {"betting": True, "used": 0, "sides": {k: [] for k in self.sides}, "turn": self.turn - self.turned - 1, "log": [e for e in self.log if e["type"] not in ("deal", "turn")]}
        if self.fee:
            del kept["game"]  # so that a version without the commission calls it off, and does not pay it by the old rules
        return {"v": 1, "house": {**kept, "fee": self.fee, "peel": self.peel, "turned": None if self.done else self.turned, "bets": [[s, b] for s, b in self.bets.items()],
                                  "hands": [[s, h] for s, h in self.hands.items()], "purses": self.purses and [[s, n] for s, n in self.purses.items()],
                                  "tie_max": self.tie_max, "sides_on": self.sides_on, "side_bets": [[s, x] for s, x in self.side_bets.items()], "side_made": [[s, x] for s, x in self.side_made.items()]}}

    @classmethod
    def load(cls, d: dict) -> "Round":
        r, d = cls(), {"fee": 0, **d["house"]}
        if d["fee"]:
            d["game"] = "baccarat"
        r.fee = d["fee"]
        for k in cls._KEPT:
            setattr(r, k, d.get(k) if k == "max_bet" else d[k])  # a round of the version before has none
        r.bets, r.hands = {s: b for s, b in d["bets"]}, {s: h for s, h in d["hands"]}
        r.purses = {s: n for s, n in d["purses"]} if d.get("purses") else None
        r.sides_on = d.get("sides_on", False)
        r.tie_max = d.get("tie_max", r.max_bet if r.game == "baccarat" else None)  # before it had its own, a tie went up to the max bet, which was low enough for that
        r.side_bets, r.side_made = ({s: x for s, x in d.get(k, [])} for k in ("side_bets", "side_made"))
        r.peel, r.turned = d.get("peel", False), None
        if (n := d.get("turned")) is not None:
            for _ in range(n + 1):
                r.deal_next()
        return r

    # ---- what the table asks

    @property
    def to_act(self) -> int | None:
        return self.at and self.at[0]

    @property
    def waiting(self) -> str | None:
        return "bets" if self.betting else "peel" if self.squeezed else None

    @property
    def _order(self) -> list[tuple[str, int]]:
        """The cards that are peeled: (side, which). The second of the player's side, the second of the banker's, and one third card, the player's if there is one. The other cards just open.
        Which one it is follows from what lies open by then: a banker's third card is not waited for after a player's, and that alone says nothing about either."""
        third = next((k for k in ("player", "banker") if len(self.sides[k]) > 2), None)
        return [("player", 1), ("banker", 1), *([(third, 2)] if third else [])]

    @property
    def squeezed(self) -> tuple[str, int] | None:
        """The card that is being peeled."""
        return None if self.turned is None or self.done else self._order[self.turned]

    @property
    def leader(self) -> int:
        """Who peels it: the biggest bet on that side, of equal ones the one that was there first. Nobody bet on it: the bank."""
        side, _ = self.squeezed
        last = {e["seat"]: (e["amount"], -n) for n, e in enumerate(self.log) if e["type"] == "bet" and e["spot"] == side and (self.bets.get(e["seat"]) or [0, None])[1] == side}
        return max(last, key=last.get, default=self.bank)

    @property
    def players(self) -> list[int]:
        return [s for s, _ in self.start if s != self.bank]

    def _purse(self, seat: int) -> float:
        n = self.purses[seat]
        return float("inf") if n is None else n

    def at_stake(self, seat: int) -> int:
        """The most this seat can lose by what it has said so far. The bank stands behind the max bet for everybody."""
        return worst(self.game, self.max_bet, self.sides_on, self.tie_max or 0, TIE if self.fee else LONG_TIE) * len(self.players) if seat == self.bank else self._staked(seat)

    # ---- bets

    def room(self, spot: str, but: int | None = None) -> int:
        """What the bank can still lose on this spot, without the bet of seat `but`."""
        return self.cap - sum(_pay(b[1], b[0]) for s, b in self.bets.items()
                              if b and (b[1] == "banker") == (spot == "banker") and s != but)  # a low tie pays player and tie at once

    def most(self, seat: int, spot: str) -> int:
        """The biggest bet of this seat now. The max bet of everybody else is set aside, whatever they have said so far, so only a tie can be limited by the bank."""
        if self.purses:
            own = int(min(self.tie_max if spot == "tie" else self.max_bet, self._purse(seat)))
            return own - own % 2 if spot == "hand" else own
        stack = dict(self.start)[seat]
        own = min(stack, self.max_bet or stack)
        if self.max_bet:
            main = GAMES[self.game]["spots"][0]
            room = self.cap - sum(max(_pay(main, self.max_bet), _pay(b[1], b[0]) if (b := self.bets.get(s)) else 0) for s in self.players if s != seat)
        else:
            room = self.room(spot, seat) - self.cap // len(self.players) * sum(s not in self.bets and s != seat for s in self.players)
        return min(own - own % 2 if spot == "hand" else own, _bet_for(spot, room))

    @property
    def side_max(self) -> int | None:
        """The most for one side bet. None: there are none."""
        return sidebets.side_max(self.max_bet) if self.sides_on else None

    def bet(self, seat: int, amount: int, spot: str | None, sides: dict[str, int] | None = None) -> None:
        """0: not this time. May be changed until the cards come, and what is not said again is taken back, side bets too."""
        spots = GAMES[self.game]["spots"]
        spot = spot or (spots[0] if len(spots) == 1 else None)
        if not self.betting or seat not in self.players or amount and spot not in spots:
            raise IllegalAction("illegal")
        if spot == "hand" and amount % 2:
            raise IllegalAction("illegal")
        if amount < 0 or amount and amount > self.most(seat, spot):
            raise IllegalAction("no_room")
        sides = {k: n for k, n in (sides or {}).items() if n}
        if sides and (not amount or not self.sides_on or not sides.keys() <= set(sidebets.BETS[self.game]) or min(sides.values()) < 0):
            raise IllegalAction("illegal")
        if sides and (max(sides.values()) > self.side_max or amount + sum(sides.values()) > self._purse(seat)):
            raise IllegalAction("no_room")
        self.side_bets.pop(seat, None)
        if sides:
            self.side_bets[seat] = sides
        self.bets[seat] = [amount, spot] if amount else None
        self.log.append({"type": "bet" if amount else "skip", "seat": seat, "amount": amount, "spot": spot if amount else None, **({"sides": dict(sides)} if sides else {})})

    def deal_next(self) -> None:
        """No more bets. Who said nothing is out. Or: the card that was peeled is turned over."""
        if self.squeezed:
            self.log.append({"type": "turn", "spot": self.squeezed[0]})
            self.turn, self.turned = self.turn + 1, self.turned + 1
            self.done = self.turned == len(self._order)
            return
        self.betting, self.turn = False, self.turn + 1
        self.bets = {s: self.bets[s] for s in self.players if self.bets.get(s)}
        if not self.bets:
            self.done = True
            return
        self.log.append({"type": "deal"})
        (self._deal_blackjack if self.game == "blackjack" else self._deal_baccarat)()

    # ---- cards

    def _next(self) -> int:
        self.used += 1
        return self.deck["order"][self.used - 1]

    def _codes(self, places: list[int]) -> list[str]:
        return [self.deck["cards"][i] for i in places]

    def _deal_blackjack(self) -> None:
        # Two packs hold 680 points, aces as 1. A hand ends at 30 at most and the bank's at 26, so ten seats with two hands each cannot use them up.
        self.hands = {s: [{"cards": [], "bet": b[0], "end": None, "split": False, "doubled": False}] for s, b in self.bets.items()}
        for _ in range(2):
            for hands in self.hands.values():
                hands[0]["cards"].append(self._next())
            self.sides["bank"].append(self._next())
        self.hidden = True
        up = self._codes(self.sides["bank"][:1])
        self._decide(lambda seat, bet: self._codes(self.hands[seat][0]["cards"]) + (up if bet == "three" else []))
        for (h,) in self.hands.values():
            if worth(self._codes(h["cards"]))[0] == 21:
                h["end"] = "blackjack"
        if worth(self._codes(self.sides["bank"]))[0] == 21:
            self._bank_plays()
        else:
            self._go_on()

    def _deal_baccarat(self) -> None:
        player, banker = self.sides["player"], self.sides["banker"]
        for _ in range(2):
            player.append(self._next())
            banker.append(self._next())
        self._decide(lambda seat, bet: self._codes(player if bet == "player_pair" else banker))
        value = lambda L: points(self._codes(L))  # noqa: E731
        if max(value(player), value(banker)) < 8:
            if value(player) <= 5:
                player.append(self._next())
            if banker_draws(value(banker), value(player[2:]) if len(player) > 2 else None):
                banker.append(self._next())
        self.turned, self.done = (0, False) if self.peel else (None, True)

    def _lies(self, side: str) -> list[int | None]:
        """Baccarat: the cards of a side as far as they are on the table, None for one face down."""
        cards = self.sides[side]
        if not self.squeezed:
            return cards
        at, n = self._order.index(self.squeezed), len(cards)
        shut = {"player": (1, 2, 2), "banker": (0, 1, 2)}[side][at]  # so many lie open
        n = 3 if self.squeezed == (side, 2) else 2
        return [i if k < shut else None for k, i in enumerate(cards[:n])]

    @property
    def sides_told(self) -> bool:
        """Do the cards lie open that decide the side bets?"""
        return not self.squeezed or self.turned > 1

    def _decide(self, cards) -> None:
        """The side bets, by the first cards. cards(seat, bet): those that count for it."""
        self.side_made = {s: {bet: sidebets.made(bet, cards(s, bet)) for bet in sides} for s, sides in self.side_bets.items()}

    def side_nets(self, seat: int) -> dict[str, int]:
        """What each side bet of this seat has won or lost. Empty before the cards."""
        return {bet: sidebets.net(bet, self.side_bets[seat][bet], what) for bet, what in self.side_made.get(seat, {}).items()}

    # ---- blackjack

    def _go_on(self) -> None:
        self.at = next(([s, i] for s, hands in self.hands.items() for i, h in enumerate(hands) if not h["end"]), None)
        if not self.at:
            self._bank_plays()

    def _bank_plays(self) -> None:
        bank = self.sides["bank"]
        self.at, self.hidden = None, False
        self.log.append({"type": "bank"})
        if any(h["end"] == "stand" for hands in self.hands.values() for h in hands):  # else there is nothing to play for
            while worth(self._codes(bank))[0] < 17:
                bank.append(self._next())
        self.done = True

    def _staked(self, seat: int) -> int:
        """All that lies on the table for this seat, side bets too."""
        return self._main(seat) + sum(self.side_bets.get(seat, {}).values())

    def _main(self, seat: int) -> int:
        return sum(h["bet"] for h in self.hands[seat]) if seat in self.hands else (self.bets.get(seat) or [0])[0]

    def _at_risk(self) -> int:
        """The most the bank can lose from here on."""
        return sum(0 if h["end"] == "bust" else _pay("hand", h["bet"]) if h["end"] == "blackjack" else h["bet"]
                   for hands in self.hands.values() for h in hands)

    def legal(self) -> dict:
        """double, split: what it costs, or None. `full`: one of them would be allowed, but the bank could not pay it. `book`: the best of what may be done."""
        seat, i = self.at
        hands, h = self.hands[seat], self.hands[seat][i]
        gone = self._main(seat) + max(0, -sum(self.side_nets(seat).values()))  # the side bets are decided by now
        first = len(h["cards"]) == 2 and (self._purse(seat) if self.purses else dict(self.start)[seat]) - gone >= h["bet"]
        a, b = (worth([c])[0] for c in self._codes(h["cards"][:2]))
        pair, covered = first and a == b and len(hands) == 1, bool(self.purses) or self._at_risk() + h["bet"] <= self.cap
        double, split = first and covered, pair and covered
        return {"hit": True, "stand": True, "double": h["bet"] if double else None, "split": h["bet"] if split else None, "full": first and not covered,
                "book": book(self._codes(h["cards"]), self._codes(self.sides["bank"][:1])[0], double, split, len(hands) == 2)}

    def act(self, seat: int, action: str, amount=None, cards=None, flag=None) -> None:
        """The same call as engine.Hand's, so that the table's clock can use it. Only the first two matter here."""
        if self.done or not self.at or seat != self.at[0] or action not in ("hit", "stand", "double", "split") or not self.legal()[action]:
            raise IllegalAction("illegal")
        hands, i = self.hands[seat], self.at[1]
        h = hands[i]
        self.log.append({"type": action, "seat": seat, "amount": h["bet"] if action in ("double", "split") else None, "hand": i})
        if action == "stand":
            h["end"] = "stand"
        elif action == "split":
            other = {**h, "cards": [h["cards"].pop()], "split": True}
            h["split"] = True
            hands.append(other)
            for x in hands:
                x["cards"].append(self._next())
                self._check(x, last=False)
        else:
            if action == "double":
                h["bet"], h["doubled"] = 2 * h["bet"], True
            h["cards"].append(self._next())
            self._check(h, last=action == "double")
        self.turn += 1
        self._go_on()

    def _check(self, h: dict, last: bool) -> None:
        total = worth(self._codes(h["cards"]))[0]
        h["end"] = "bust" if total > 21 else "stand" if last or total == 21 else None

    # ---- the end

    def winner(self) -> str:
        """Baccarat: the spot that won."""
        a, b = (points(self._codes(self.sides[k])) for k in ("player", "banker"))
        return "tie" if a == b else "player" if a > b else "banker"

    def _won(self, h: dict) -> int:
        bank = self.sides["bank"]
        total, mine = worth(self._codes(bank))[0], worth(self._codes(h["cards"]))[0]
        natural = total == 21 and len(bank) == 2
        if h["end"] == "blackjack":
            return 0 if natural else _pay("hand", h["bet"])
        if h["end"] == "bust" or natural or mine < total <= 21:
            return -h["bet"]
        return 0 if mine == total else h["bet"]

    def nets(self) -> dict[int, int]:
        """What each player won or lost. The bank has the other side of all of it."""
        if not self.bets:
            return {}
        return {s: n + sum(self.side_nets(s).values()) for s, n in self._main_nets().items()}

    def _main_nets(self) -> dict[int, int]:
        if self.game == "blackjack":
            return {s: sum(map(self._won, hands)) for s, hands in self.hands.items()}
        won, tie = self.winner(), self.winner() == "tie"
        if self.fee:
            pays = {"player": lambda n: n, "banker": lambda n: n * (100 - self.fee) // 100 or 1, "tie": lambda n: n * TIE}
            return {s: pays[spot](bet) if spot == won else 0 if tie else -bet for s, (bet, spot) in self.bets.items()}
        low = tie and points(self._codes(self.sides["player"])) <= LOW_TIE
        times = {"player": 1 if low or won == "player" else 0 if tie else -1, "banker": -1 if low or won == "player" else 0 if tie else 1,
                 "tie": -1 if not tie else LONG_TIE if len(self.sides["player"]) == len(self.sides["banker"]) == 3 else OLD_TIE}
        return {s: bet * times[spot] for s, (bet, spot) in self.bets.items()}

    def stacks(self) -> dict[int, int]:
        """Below 0: that much comes from their bankroll. Only with `purses`."""
        nets = self.nets()
        if self.purses:
            if any((sum(nets.values()) if s == self.bank else -nets.get(s, 0)) > self._purse(s) for s, _ in self.start):
                raise RuntimeError("house: more than somebody's limit allows")
        elif sum(nets.values()) > self.cap:
            raise RuntimeError("house: more than the cap")
        return {s: stack - sum(nets.values()) if s == self.bank else stack + nets.get(s, 0) for s, stack in self.start}

    def left(self) -> dict[int, int]:
        """Stacks without what is on the table, for as long as it runs. The bank bets nothing; before there was a max bet it put its cap aside."""
        aside = 0 if self.max_bet else self.cap
        return {s: max(0, stack - (aside if s == self.bank else self._staked(s))) for s, stack in self.start}

    # ---- what people see: the same for everybody

    def face(self, i: int) -> dict:
        return {"card": self.deck["cards"][i], "deck": 0, "i": i, "salt": self.deck["salts"][i]}

    def view(self, seat: int | None = None) -> dict:
        """Every card on the table lies open but the bank's second one. That one, and the deck, are in here only as seals."""
        nets, over = self.nets() if self.done else {}, self.done
        bank = [{"down": True} if self.hidden and n else self.face(i) for n, i in enumerate(self.sides["bank"])]
        left, spots = self.stacks() if over else self.left(), GAMES[self.game]["spots"]
        return {
            "hand": self.id, "game": self.game, "name": GAMES[self.game]["name"], "phase": "bets" if self.betting else "done" if over else "play",
            "turn": self.turn, "to_act": self.to_act, "at": self.at and self.at[1], "bank": self.bank, "cap": None if self.purses else self.cap, "max_bet": self.max_bet, "tie_max": self.tie_max, "fee": self.fee, "side_max": self.side_max, "cards": bank,
            "sides": {k: [{"down": True} if i is None else self.face(i) for i in self._lies(k)] for k in ("player", "banker")} if self.game == "baccarat" else None,
            "won": self.winner() if over and self.bets and self.game == "baccarat" else None,
            # what could be bet in all. Each player's own limit is in `most`
            "room": {k: _bet_for(k, self.room(k)) for k in spots} if self.betting and not self.purses else None,
            "players": [{"seat": s, "stack": max(0, left[s]), **({"bankroll": -left[s]} if left[s] < 0 else {}), "bet": self._main(s), "spot": (self.bets.get(s) or [0, None])[1], "said": s in self.bets,
                         # both None until the cards that decide it lie open
                         "side": [{"bet": k, "amount": n, "made": self.side_made.get(s, {}).get(k) if self.sides_told else None, "net": self.side_nets(s).get(k) if self.sides_told else None} for k, n in self.side_bets.get(s, {}).items()],
                         "net": (sum(-n for n in nets.values()) if s == self.bank else nets.get(s, 0)) if over else None,
                         "hands": [{"cards": [self.face(i) for i in h["cards"]], "bet": h["bet"], "end": h["end"], "doubled": h["doubled"],
                                    "net": self._won(h) if over else None} for h in self.hands.get(s, [])]} for s, _ in self.start],
            "log": [dict(e) for e in self.log],
            "seals": [seal(salt, i, card) for i, (salt, card) in enumerate(zip(self.deck["salts"], self.deck["cards"]))],
        }


def show_time(v: dict, told: int) -> float:
    """Seconds that static/house.js takes to show the end of a round, whose first `told` log lines are on the page already. See PACE there."""
    if not v["log"] or all(e["type"] != "deal" for e in v["log"]):
        return 0
    time, dealt = 1.0, any(e["type"] == "deal" for e in v["log"][:told])
    if v["game"] == "baccarat" and any(e["type"] == "turn" for e in v["log"]) and dealt:
        # the last one that was peeled, those after it of people who have gone, and a banker's third card that nobody peels
        return time + TURNED * sum(e["type"] == "turn" for e in v["log"][told:]) - .2 + 1.1 * all(len(L) > 2 for L in v["sides"].values())
    if v["game"] == "baccarat":
        return time + 4 * .5 + .4 + sum(len(L) - 2 for L in v["sides"].values()) * 1.1
    if not dealt:
        time += .11 * 2 * (sum(bool(p["hands"]) for p in v["players"]) + 1) + .6
    return time + .7 + .7 * (len(v["cards"]) - 2)


def _no(code: str) -> Exception:
    from poker.table import Refused  # which imports this module
    return Refused(code)


class HouseTable:
    """The part of Table that runs a round."""

    @property
    def round_now(self) -> Round | None:
        return self.hand if isinstance(self.hand, Round) else None

    def _house_offer(self) -> dict | None:
        """For whoever is choosing the game: what they may set as the max bet. `most` by game, which `max` is the least of."""
        if not self.house:
            return None
        p, others = self.people[self.choosing["person"]], max(1, len(self._house_players()) - 1)
        offer = self._max_bets(p.stack, others, self._can_pay(p))
        return offer and {**offer, **({} if self.side_bets else {"sides": {}, "side_worst": {}}), "wait": self._house_wait(p), "others": others, "edge": EDGE}

    def _orbits(self, p) -> int:
        """How often the button has come to them since they were the bank, the coming hand with it. Only their own turns count, whatever is dealt: so it is
        the same in every mode, a flip changes nothing, and nor does sitting out. Not one that comes after less than half the table has had it: who leaves and takes a seat
        behind the button gains nothing."""
        turns, last = self.hosted[p.id]
        return turns + (2 * (self.hand_number + 1 - last) >= len(self._ready()))

    def _house_wait(self, p) -> int:
        """For how many orbits they cannot be the bank yet, asked when the button comes to them."""
        return max(0, self.house_wait - self._orbits(p)) if p.id in self.hosted else 0

    def _house_turn(self, p) -> None:
        """The button came to them."""
        if p.id in self.hosted:
            n = self._orbits(p)
            if n != self.hosted[p.id][0]:
                self.hosted = {**self.hosted, p.id: [n, self.hand_number + 1]} if n < max(WAITS) else {k: v for k, v in self.hosted.items() if k != p.id}

    def _house_players(self) -> list:
        """Who is dealt in: also who has no chips but is here, as they can bet from their bankroll. Nobody is left out for their limit: everybody could tell."""
        here = [p for p in self.people.values() if p.token and not p.stack and not p.sitting_out and p.id in self.online]
        return sorted([*self._ready(), *here], key=lambda p: p.seat)

    def _max_bets(self, stack: int, others: int, purse: int | None = None) -> dict | None:
        """`purse`: the most they can lose, None without a limit. The usual one is so small that the stack also pays when everybody splits, doubles both hands and wins."""
        most = {g: n for g in GAMES if (n := top_bet(g, purse, others))}
        if not most:
            return None
        big, high = self.stakes["big_blind"], min(most.values())
        even = big * (1 + big % 2)  # blackjack takes only even bets
        sizes = [n for n in _sizes(big) if n <= high] or [high]
        usual = max([n for n in sizes if n <= min(25 * even, stack // (4 * others))], default=sizes[0])
        first = max(0, min(sizes.index(usual) - 1, len(sizes) - 3))
        low = min(max(2, big), high)
        sides = {g: n for g in most if (n := top_bet(g, purse, others, True)) >= low}  # the same with side bets, where the bank can stand behind those too
        return {"games": list(most), "sides": sides, "share": None if purse is None else purse // others, "min": low, "max": high, "most": most, "usual": usual, "quick": sizes[first:first + 3],
                # Times the max bet, the most on a tie and the most for one side bet: the very most to lose. share: what can be lost to each, which tie_top needs
                "worst": {g: WORST[g] * others for g in most}, "tie_worst": TIE * others, "side_worst": {g: sidebets.WORST[g] * others for g in sides}}

    def _do_house_open(self, p, m, now: float) -> None:
        """In place of a poker game: one round with this player as the bank."""
        if not self.choosing:
            raise _no("stale")
        if p.id != self.choosing["person"]:
            raise _no("forbidden")
        offer = self._house_offer()
        if offer and offer["wait"]:
            raise _no("bank_wait")
        if not offer or not offer["min"] <= m.max_bet <= offer["sides" if m.sides else "most"].get(m.game, 0) or m.game == "blackjack" and m.max_bet % 2:
            raise _no("illegal")
        self.house_next = {"game": m.game, "max_bet": m.max_bet, "sides": m.sides, "cap": p.stack}  # the cap is for the version before, after a rollback
        self.choosing, self.bombing, self.doubling, self.chooser = None, False, False, p.id
        self.orbit = None  # the round is not a game for once around: the next one with the button is asked
        self._record(now, "house_choice", person=p.id, game=m.game, max_bet=m.max_bet, sides=m.sides)
        self._say(now, f"{p.name} chose {GAMES[m.game]['name']} and is the bank. Max bet ¤" + (", with side bets" if m.sides else ""), m.max_bet)

    def _house_plan(self, plan: dict, bank, others: int, now: float) -> dict | None:
        """At the deal, when people may have come or chips gone since it was chosen. None: it cannot be."""
        if "max_bet" not in plan:  # chosen before the update: only a cap
            return plan
        for sides in (True, False) if plan.get("sides") and self.side_bets else (False,):
            top = top_bet(plan["game"], self._can_pay(bank), others, sides)
            # When it is too much: a usual size and not the very most, which would say how far their limit goes. And rather a smaller one than no side bets.
            most = plan["max_bet"] if top >= plan["max_bet"] else max((n for n in _sizes(self.stakes["big_blind"]) if n <= top), default=0)
            if most:
                if most != plan["max_bet"]:
                    self._say(now, "The max bet is ¤ now", most)
                if sides != plan.get("sides", False):
                    self._say(now, "No side bets this time")
                return {**plan, "max_bet": most, "sides": sides}
        return None

    def _house_begin(self, now: float, players: list, plan: dict) -> None:
        bank = next(p for p in players if p.seat == self.button)
        self.own, self.own_until, self.hunt, self.owed_card, self.rolled, self.house_last, self.ofc_last, self.quiet = {}, None, [], None, None, None, None, []
        self.hunt_dice = []
        self.dealt = {p.seat: p.id for p in players}
        self.names = {p.seat: p.name for p in players}
        self.hand_id = secrets.token_hex(8)
        most = plan.get("max_bet")
        self.hand = Round.new(self.hand_id, plan["game"], [(p.seat, p.stack) for p in players], bank.seat, bank.stack if most else min(plan["cap"], bank.stack), most,
                              {p.seat: self._can_pay(p) for p in players} if most else None, bool(most and plan.get("sides")), self.peel != "off")
        self.hand_number += 1
        self.logged = self.told = 0
        self._record(now, "house_deal", number=self.hand_number, hand=self.hand_id, game=plan["game"], cap=self.hand.purses[bank.seat] if most else self.hand.cap, max_bet=most, sides=self.hand.sides_on, fee=self.hand.fee, bank=bank.id,
                     players=[{"seat": p.seat, "person": p.id, "name": p.name, "stack": p.stack} for p in players])
        self.deadline = now + self.clock.bets
        self._advance(now, moved=True)

    def _do_house_bet(self, p, m, now: float) -> None:
        r = self.round_now
        if not r or m.hand != r.id or not r.betting:
            raise _no("stale")
        if self.dealt.get(p.seat) != p.id or p.seat == r.bank:
            raise _no("forbidden")
        try:
            r.bet(p.seat, m.amount, m.spot, m.sides)
        except IllegalAction as e:
            raise _no(e.code) from None
        self._present(p, now)
        self._record_actions(now, "player")
        self._advance(now, moved=False)

    def _do_house_act(self, p, m, now: float) -> None:
        if not self.round_now or m.turn_id != self.turn_id:
            raise _no("stale")
        if self._actor() is not p:
            raise _no("not_your_turn")
        try:
            self._play(now, "player", m.action)
        except IllegalAction:
            raise _no("illegal") from None
        self._present(p, now)
        self._acted(p, now)

    def _house_go_on(self, now: float, moved: bool) -> None:
        """As Table._go_on: people who have gone take back a bet before the cards, and stand after."""
        r = self.hand
        if r.betting:
            for s in r.players:
                if not self.people[self.dealt[s]].token and r.bets.get(s, 0) is not None:
                    r.bet(s, 0, None)
            self._record_actions(now, "left")
            if any(s not in r.bets and self.dealt[s] in self.online for s in r.players):
                return
            self._house_close(now)
            moved = True
        while r.squeezed and not self._squeezer():
            r.deal_next()  # nobody there who would peel it
            moved = True
        if r.squeezed:
            if moved:
                new = [e["type"] for e in r.log[self.told:]]
                self.deadline = now + DEALT * ("deal" in new) + TURNED * new.count("turn") + self.clock.squeeze
            return
        while not r.done and not self._actor().token:
            self._play(now, "left", "stand")
            moved = True
        if r.done:
            self._house_end(now)
        elif moved:
            self.deadline = None if self.act_seconds is None else now + (self.clock.again if self._actor().id in self.quiet else self.act_seconds) + (PAUSE if r.turn == 1 else 0)
            self.watch(now)

    def _squeezer(self) -> str | None:
        """Who peels the card that waits: the biggest bettor on that side, or the bank. None when they are not there."""
        p = self.people[self.dealt[self.round_now.leader]]
        return p.id if p.token and p.id in self.online else None

    def _house_close(self, now: float) -> None:
        """No more bets. Also from `tick`, when the time for them is up."""
        self.hand.deal_next()
        self._record_actions(now, "table")

    def _record_house(self, now: float, by: str) -> None:
        for e in self.hand.log[self.logged:]:
            if "seat" in e:
                self._record(now, "house_act", number=self.hand_number, seat=e["seat"], person=self.dealt[e["seat"]], action=e["type"],
                             amount=e["amount"], spot=e.get("spot"), sides=e.get("sides"), by=by)
        self.logged = len(self.hand.log)

    def _house_end(self, now: float) -> None:
        r, self.hand = self.hand, None
        ends, nets = r.stacks(), r.nets()
        won, start = -sum(nets.values()), dict(r.start)
        short = {s: -n for s, n in ends.items() if n < 0}  # who lost more than their stack
        for s, n in short.items():
            self._from_bankroll(self.people[self.dealt[s]], n, now)
            start[s], ends[s] = start[s] + n, 0
        self._record(now, "house_end", number=self.hand_number, hand=r.id, bank=self.dealt[r.bank],
                     players=[{"seat": s, "person": self.dealt[s], "start": n, "staked": 0 if s == r.bank else r._staked(s), "end": ends[s]} for s, n in start.items()])
        for seat, stack in ends.items():
            self.people[self.dealt[seat]].stack = stack
        self.house_last = self._house_names(r.view())
        if nets:  # a round without a bet or one that was called off is not one they had
            self._count(r.game)
            known = {*self.people, *(g["person"] for g in self.gone)}
            self.hosted = {k: v for k, v in self.hosted.items() if k in known} | {self.dealt[r.bank]: [0, self.hand_number]}
            self.house_past = [*self.house_past, {
                "hand": r.id, "game": r.game, "at": int(now * 1000), "max_bet": r.max_bet, "bank": self.names[r.bank], "won": won, **({"bankroll": short[r.bank]} if r.bank in short else {}),
                "after": self.history[-1]["hand"] if self.history else None,  # the poker hand it came after
                "players": [{"person": self.dealt[s], "name": self.names[s], "bet": r._staked(s), "net": n, **({"side": sum(r.side_nets(s).values())} if s in r.side_bets else {}), **({"bankroll": short[s]} if s in short else {})} for s, n in nets.items()]}][-MAX_PAST:]
            how = "wins ¤" if won > 0 else "loses ¤" if won else "breaks even"
            self._say(now, f"{GAMES[r.game]['name']}: the bank, {self.names[r.bank]}, {how}", *([abs(won)] if won else []))
        else:
            self._say(now, f"{GAMES[r.game]['name']}: nobody bet")
        for s, n in short.items():
            self._say(now, f"{self.names[s]} loses ¤, ¤ of it from the bankroll", -won if s == r.bank else -nets[s], n)
        self._round_check(now)
        self._between(now, dealt=True)
        # Who had no chips before and lost nothing is not broke by this round: the next hand does not wait for them again.
        self.dealt = {s: pid for s, pid in self.dealt.items() if dict(r.start)[s] or nets.get(s)}
        between = self.clock.between_hands
        self.spare = 0  # a random game after it is drawn with the deal
        self.shown_at = now + between * show_time(self.house_last, self.told) / 6
        self.own_until = now + (between * max(1, (show_time(self.house_last, self.told) + 3.5) / 6) if nets else between / 2)
        self._schedule(now)

    def _house_names(self, v: dict) -> dict:
        for p in v["players"]:
            p.update(person=self.dealt[p["seat"]], name=self.names[p["seat"]])
        return v

    def _house_view(self, me) -> dict | None:
        """The round that runs, or the last one until something else begins."""
        r = self.round_now
        if not r:
            return self.house_last
        v = self._house_names(r.view())
        v["deadline"] = int(self.deadline * 1000) if r.betting else None
        mine = me and self._in_hand(me)
        v["most"] = {k: r.most(me.seat, k) for k in GAMES[r.game]["spots"]} if r.betting and mine and me.seat != r.bank else None
        v["funds"] = r.purses[me.seat] if v["most"] and r.purses else None  # what the bet and the side bets may come to together
        v["legal"] = r.legal() if me and self._actor() is me else None
        v["own"] = dict(r.start)[me.seat] if mine and r.purses else None  # their chips without what is bet: what goes beyond them comes from the bankroll
        return v
