"""One round of blackjack or baccarat against a player who is the bank. `Round` has the rules and the deck, `HouseTable` is the table's side of it.

"Bank" is what people read. In the code it is the house, because `bank` there is the time bank.
While a round runs it is `Table.hand`, in place of a poker hand: so it is stored, held for an update, voided and waited for in the same way.
Stacks do not change until it is over. Nothing here may put a card in an exception message or a log.

The rules are chosen so that nobody has an edge worth the name. tools/bank_odds.py measures it and says what the other rules would give.

Blackjack: two packs, shuffled for every round. The bank stands on every 17 and looks for a blackjack at once. A blackjack pays 3 to 2, and bets
are even amounts so that this is never rounded. Double on any first two cards, also after a split. One split for each player, any two cards of the
same worth, aces too, and those are played on like any hand. No insurance, no surrender. All cards of the players lie open, only the bank's second
card does not.
Baccarat: punto banco, one pack. Player and banker pay 1 to 1. On a tie they get their bets back, but one at 0, 1 or 2 counts as a win for the
player's side: that makes up for the banker drawing last. A tie pays 9 to 1, or 11 to 1 when both sides took a third card.

The bank sets the max bet, the most that one player may bet, and stands behind the bets with all its chips. Nobody can win more than those: `cap` in here. The max is
never higher than what they pay to everybody at once (`cover`), so a bet up to it is always good, whatever the others do. Only a tie, a double or a split can be too much.
Bets that lose do not make room for others. Rounds from before there was a max bet have no `max_bet`, and a `cap` that the bank had set and all share.
"""
import secrets

from poker.engine import CARDS, IllegalAction, seal

GAMES = {"blackjack": {"name": "Blackjack", "packs": 2, "spots": ("hand",)},
         "baccarat": {"name": "Baccarat", "packs": 1, "spots": ("player", "banker", "tie")}}
LOW_TIE = 2  # a tie up to here wins for the player's side
TIE, LONG_TIE = 9, 11  # what a tie pays, and with six cards. A low tie always has six
MAX_PAST = 20
# What the bank gains on average, in percent of what is bet: from, to. In blackjack against the best play and against a sensible friend, in baccarat by where the bets are.
# From tools/bank_odds.py, which reads them here; tests/test_house_odds.py measures them again.
EDGE = {"blackjack": (.055, .911), "baccarat": (-.034, .046)}
WAITS = (0, 2, 3, 5)  # orbits before somebody can be the bank again. No 1: the button never comes back sooner, so that would be no wait
PAUSE = 2.6  # seconds before the first decision, while the page shows the deal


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
    """The most this bet can win."""
    return bet * 3 // 2 if spot == "hand" else bet * LONG_TIE if spot == "tie" else bet


def _bet_for(spot: str, room: int) -> int:
    """The biggest bet that cannot win more than `room`."""
    return max(0, 2 * room // 3 // 2 * 2 if spot == "hand" else room // LONG_TIE if spot == "tie" else room)


def cover(game: str, stack: int, others: int) -> int:
    """The highest max bet with which a bank with this stack can pay all the others at once: in blackjack a blackjack for each."""
    return _bet_for(GAMES[game]["spots"][0], stack // others)


class Round:
    """As much like engine.Hand as the table needs. `seats`: everybody dealt in with their stack, the bank too."""
    last_call = False

    @classmethod
    def new(cls, round_id: str, game: str, seats: list[tuple[int, int]], bank: int, cap: int, max_bet: int | None = None) -> "Round":
        if game not in GAMES or not 1 <= cap <= dict(seats)[bank] or len(seats) < 2 or max_bet is not None and not 1 <= max_bet <= cover(game, cap, len(seats) - 1):
            raise ValueError("bad round")
        r = cls()
        ring = sorted(seats, key=lambda s: (s[0] <= bank, s[0]))  # left of the bank first, the bank last
        r.id, r.game, r.bank, r.cap, r.max_bet, r.start = round_id, game, bank, cap, max_bet, [list(s) for s in ring]
        r.deck, r.used = _new_deck(GAMES[game]["packs"]), 0
        r.bets = {}  # seat -> [amount, spot], or None: not this time
        r.hands = {}  # blackjack: seat -> [{"cards": positions, "bet", "end": None while it is played, "split", "doubled"}]
        r.sides = {"bank": [], "player": [], "banker": []}  # positions. "bank" in blackjack, the other two in baccarat
        r.hidden = False  # the bank's second card
        r.at = None  # [seat, which hand]
        r.betting, r.done, r.turn, r.log = True, False, 0, []
        return r

    _KEPT = ("id", "game", "bank", "cap", "max_bet", "start", "deck", "used", "sides", "hidden", "at", "betting", "done", "turn", "log")

    def dump(self) -> dict:
        """SECRET. JSON has no numbers as keys, hence the lists."""
        return {"v": 1, "house": {**{k: getattr(self, k) for k in self._KEPT}, "bets": [[s, b] for s, b in self.bets.items()],
                                  "hands": [[s, h] for s, h in self.hands.items()]}}

    @classmethod
    def load(cls, d: dict) -> "Round":
        r, d = cls(), d["house"]
        for k in cls._KEPT:
            setattr(r, k, d.get(k) if k == "max_bet" else d[k])  # a round of the version before has none
        r.bets, r.hands = {s: b for s, b in d["bets"]}, {s: h for s, h in d["hands"]}
        return r

    # ---- what the table asks

    @property
    def to_act(self) -> int | None:
        return self.at and self.at[0]

    @property
    def waiting(self) -> str | None:
        return "bets" if self.betting else None

    @property
    def players(self) -> list[int]:
        return [s for s, _ in self.start if s != self.bank]

    # ---- bets

    def room(self, spot: str, but: int | None = None) -> int:
        """What the bank can still lose on this spot, without the bet of seat `but`."""
        return self.cap - sum(_pay(b[1], b[0]) for s, b in self.bets.items()
                              if b and (b[1] == "banker") == (spot == "banker") and s != but)  # a low tie pays player and tie at once

    def most(self, seat: int, spot: str) -> int:
        """The biggest bet of this seat now. The max bet of everybody else is set aside, whatever they have said so far, so only a tie can be limited by the bank."""
        stack = dict(self.start)[seat]
        own = min(stack, self.max_bet or stack)
        if self.max_bet:
            main = GAMES[self.game]["spots"][0]
            room = self.cap - sum(max(_pay(main, self.max_bet), _pay(b[1], b[0]) if (b := self.bets.get(s)) else 0) for s in self.players if s != seat)
        else:
            room = self.room(spot, seat) - self.cap // len(self.players) * sum(s not in self.bets and s != seat for s in self.players)
        return min(own - own % 2 if spot == "hand" else own, _bet_for(spot, room))

    def bet(self, seat: int, amount: int, spot: str | None) -> None:
        """0: not this time. May be changed until the cards come."""
        spots = GAMES[self.game]["spots"]
        spot = spot or (spots[0] if len(spots) == 1 else None)
        if not self.betting or seat not in self.players or amount and spot not in spots:
            raise IllegalAction("illegal")
        if spot == "hand" and amount % 2:
            raise IllegalAction("illegal")
        if amount < 0 or amount and amount > self.most(seat, spot):
            raise IllegalAction("no_room")
        self.bets[seat] = [amount, spot] if amount else None
        self.log.append({"type": "bet" if amount else "skip", "seat": seat, "amount": amount, "spot": spot if amount else None})

    def deal_next(self) -> None:
        """No more bets. Who said nothing is out."""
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
        value = lambda L: points(self._codes(L))  # noqa: E731
        if max(value(player), value(banker)) < 8:
            if value(player) <= 5:
                player.append(self._next())
            if banker_draws(value(banker), value(player[2:]) if len(player) > 2 else None):
                banker.append(self._next())
        self.done = True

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
        return sum(h["bet"] for h in self.hands[seat]) if seat in self.hands else (self.bets.get(seat) or [0])[0]

    def _at_risk(self) -> int:
        """The most the bank can lose from here on."""
        return sum(0 if h["end"] == "bust" else _pay("hand", h["bet"]) if h["end"] == "blackjack" else h["bet"]
                   for hands in self.hands.values() for h in hands)

    def legal(self) -> dict:
        """double, split: what it costs, or None. `full`: one of them would be allowed, but the bank could not pay it."""
        seat, i = self.at
        hands, h = self.hands[seat], self.hands[seat][i]
        first = len(h["cards"]) == 2 and dict(self.start)[seat] - self._staked(seat) >= h["bet"]
        a, b = (worth([c])[0] for c in self._codes(h["cards"][:2]))
        pair, covered = first and a == b and len(hands) == 1, self._at_risk() + h["bet"] <= self.cap
        return {"hit": True, "stand": True, "double": h["bet"] if first and covered else None, "split": h["bet"] if pair and covered else None,
                "full": first and not covered}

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
        if self.game == "blackjack":
            return {s: sum(map(self._won, hands)) for s, hands in self.hands.items()}
        won, tie = self.winner(), self.winner() == "tie"
        low = tie and points(self._codes(self.sides["player"])) <= LOW_TIE
        times = {"player": 1 if low or won == "player" else 0 if tie else -1, "banker": -1 if low or won == "player" else 0 if tie else 1,
                 "tie": -1 if not tie else LONG_TIE if len(self.sides["player"]) == len(self.sides["banker"]) == 3 else TIE}
        return {s: bet * times[spot] for s, (bet, spot) in self.bets.items()}

    def stacks(self) -> dict[int, int]:
        nets = self.nets()
        if sum(nets.values()) > self.cap:
            raise RuntimeError("house: more than the cap")
        return {s: stack - sum(nets.values()) if s == self.bank else stack + nets.get(s, 0) for s, stack in self.start}

    def left(self) -> dict[int, int]:
        """Stacks without what is on the table, for as long as it runs. The bank bets nothing; before there was a max bet it put its cap aside."""
        aside = 0 if self.max_bet else self.cap
        return {s: stack - (aside if s == self.bank else self._staked(s)) for s, stack in self.start}

    # ---- what people see: the same for everybody

    def _face(self, i: int) -> dict:
        return {"card": self.deck["cards"][i], "deck": 0, "i": i, "salt": self.deck["salts"][i]}

    def view(self, seat: int | None = None) -> dict:
        """Every card on the table lies open but the bank's second one. That one, and the deck, are in here only as seals."""
        nets, over = self.nets() if self.done else {}, self.done
        bank = [{"down": True} if self.hidden and n else self._face(i) for n, i in enumerate(self.sides["bank"])]
        left, spots = self.stacks() if over else self.left(), GAMES[self.game]["spots"]
        return {
            "hand": self.id, "game": self.game, "name": GAMES[self.game]["name"], "phase": "bets" if self.betting else "done" if over else "play",
            "turn": self.turn, "to_act": self.to_act, "at": self.at and self.at[1], "bank": self.bank, "cap": self.cap, "max_bet": self.max_bet, "cards": bank,
            "sides": {k: [self._face(i) for i in self.sides[k]] for k in ("player", "banker")} if self.game == "baccarat" else None,
            "won": self.winner() if over and self.bets and self.game == "baccarat" else None,
            # what could be bet in all. Each player's own limit is in `most`
            "room": {k: _bet_for(k, self.room(k)) for k in spots} if self.betting else None,
            "players": [{"seat": s, "stack": left[s], "bet": self._staked(s), "spot": (self.bets.get(s) or [0, None])[1], "said": s in self.bets,
                         "net": (sum(-n for n in nets.values()) if s == self.bank else nets.get(s, 0)) if over else None,
                         "hands": [{"cards": [self._face(i) for i in h["cards"]], "bet": h["bet"], "end": h["end"], "doubled": h["doubled"],
                                    "net": self._won(h) if over else None} for h in self.hands.get(s, [])]} for s, _ in self.start],
            "log": [dict(e) for e in self.log],
            "seals": [seal(salt, i, card) for i, (salt, card) in enumerate(zip(self.deck["salts"], self.deck["cards"]))],
        }


def show_time(v: dict, told: int) -> float:
    """Seconds that static/house.js takes to show the end of a round, whose first `told` log lines are on the page already. See PACE there."""
    if not v["log"] or all(e["type"] != "deal" for e in v["log"]):
        return 0
    time, dealt = 1.0, any(e["type"] == "deal" for e in v["log"][:told])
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
        p, others = self.people[self.choosing["person"]], max(1, len(self._ready()) - 1)
        offer = self._max_bets(p.stack, others)
        return offer and {**offer, "wait": self._house_wait(p), "others": others, "edge": EDGE}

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

    def _max_bets(self, stack: int, others: int) -> dict | None:
        """The usual one is so small that the stack also pays when everybody splits, doubles both hands and wins."""
        most = {g: n for g in GAMES if (n := cover(g, stack, others))}
        if not most:
            return None
        big, high = self.stakes["big_blind"], min(most.values())
        even = big * (1 + big % 2)  # blackjack takes only even bets
        sizes = [n * even for n in (1, 2, 5, 10, 25, 50, 100) if n * even <= high] or [high]
        usual = max([n for n in sizes if n <= min(25 * even, stack // (4 * others))], default=sizes[0])
        first = max(0, min(sizes.index(usual) - 1, len(sizes) - 3))
        return {"games": list(most), "min": min(max(2, big), high), "max": high, "most": most, "usual": usual, "quick": sizes[first:first + 3]}

    def _do_house_open(self, p, m, now: float) -> None:
        """In place of a poker game: one round with this player as the bank."""
        if not self.choosing:
            raise _no("stale")
        if p.id != self.choosing["person"]:
            raise _no("forbidden")
        offer = self._house_offer()
        if offer and offer["wait"]:
            raise _no("bank_wait")
        if not offer or not offer["min"] <= m.max_bet <= offer["most"].get(m.game, 0) or m.game == "blackjack" and m.max_bet % 2:
            raise _no("illegal")
        self.house_next = {"game": m.game, "max_bet": m.max_bet, "cap": p.stack}  # the cap is for the version before, after a rollback
        self.choosing, self.bombing, self.doubling, self.chooser = None, False, False, p.id
        self.orbit = None  # the round is not a game for once around: the next one with the button is asked
        self._record(now, "house_choice", person=p.id, game=m.game, max_bet=m.max_bet)
        self._say(now, f"{p.name} chose {GAMES[m.game]['name']} and is the bank. Max bet ¤", m.max_bet)

    def _house_begin(self, now: float, players: list, plan: dict) -> None:
        bank = next(p for p in players if p.seat == self.button)
        self.own, self.own_until, self.hunt, self.owed, self.rolled, self.house_last, self.quiet = {}, None, [], None, None, None, []
        self.hunt_dice = []
        self.dealt = {p.seat: p.id for p in players}
        self.names = {p.seat: p.name for p in players}
        self.hand_id = secrets.token_hex(8)
        most = plan.get("max_bet")  # chosen before the update: only a cap
        if most and (now_covers := cover(plan["game"], bank.stack, len(players) - 1)) < most:  # people came, or chips went
            most = now_covers
            self._say(now, "The max bet is ¤ now, so that the bank can pay everybody", most)
        self.hand = Round.new(self.hand_id, plan["game"], [(p.seat, p.stack) for p in players], bank.seat, bank.stack if most else min(plan["cap"], bank.stack), most)
        self.hand_number += 1
        self.logged = self.told = 0
        self._record(now, "house_deal", number=self.hand_number, hand=self.hand_id, game=plan["game"], cap=self.hand.cap, max_bet=most, bank=bank.id,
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
            r.bet(p.seat, m.amount, m.spot)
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
        while not r.done and not self._actor().token:
            self._play(now, "left", "stand")
            moved = True
        if r.done:
            self._house_end(now)
        elif moved:
            self.deadline = None if self.act_seconds is None else now + (self.clock.again if self._actor().id in self.quiet else self.act_seconds) + (PAUSE if r.turn == 1 else 0)
            self.watch(now)

    def _house_close(self, now: float) -> None:
        """No more bets. Also from `tick`, when the time for them is up."""
        self.hand.deal_next()
        self._record_actions(now, "table")

    def _record_house(self, now: float, by: str) -> None:
        for e in self.hand.log[self.logged:]:
            if "seat" in e:
                self._record(now, "house_act", number=self.hand_number, seat=e["seat"], person=self.dealt[e["seat"]], action=e["type"],
                             amount=e["amount"], spot=e.get("spot"), by=by)
        self.logged = len(self.hand.log)

    def _house_end(self, now: float) -> None:
        r, self.hand = self.hand, None
        ends, nets = r.stacks(), r.nets()
        won = -sum(nets.values())
        self._record(now, "house_end", number=self.hand_number, hand=r.id, bank=self.dealt[r.bank],
                     players=[{"seat": s, "person": self.dealt[s], "start": start, "staked": 0 if s == r.bank else r._staked(s), "end": ends[s]} for s, start in r.start])
        for seat, stack in ends.items():
            self.people[self.dealt[seat]].stack = stack
        self.house_last = self._house_names(r.view())
        if nets:  # a round without a bet or one that was called off is not one they had
            known = {*self.people, *(g["person"] for g in self.gone)}
            self.hosted = {k: v for k, v in self.hosted.items() if k in known} | {self.dealt[r.bank]: [0, self.hand_number]}
            self.house_past = [*self.house_past, {
                "hand": r.id, "game": r.game, "at": int(now * 1000), "max_bet": r.max_bet, "bank": self.names[r.bank], "won": won,
                "after": self.history[-1]["hand"] if self.history else None,  # the poker hand it came after
                "players": [{"person": self.dealt[s], "name": self.names[s], "bet": r._staked(s), "net": n} for s, n in nets.items()]}][-MAX_PAST:]
            how = "wins ¤" if won > 0 else "loses ¤" if won else "breaks even"
            self._say(now, f"{GAMES[r.game]['name']}: the bank, {self.names[r.bank]}, {how}", *([abs(won)] if won else []))
        else:
            self._say(now, f"{GAMES[r.game]['name']}: nobody bet")
        self._round_check(now)
        self._between(now, dealt=True)
        between = self.clock.between_hands
        self.spare = 0  # a random game after it is drawn with the deal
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
        v["legal"] = r.legal() if me and self._actor() is me else None
        return v
