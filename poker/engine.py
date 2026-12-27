"""One hand of poker: deck, seals, legal actions, and what each seat may see.

PokerKit keeps the betting state and ranks hands. We own the deck: every card PokerKit gets is one we dealt.
Shapes are in docs/ENGINE.md. Nothing here may put a card in an exception message or a log.
"""
import hashlib
import secrets
import warnings
from dataclasses import asdict

import pokerkit
from pokerkit import Automation, BettingStructure, Deck, Mode, Opening, RankOrder, State, Street
from pokerkit import state as ops

from poker.games import CAP, GAMES, READY, Stakes

# PokerKit's warnings can contain cards, and Python prints warnings to stderr.
warnings.filterwarnings("ignore", module=r"pokerkit\.")

RANKS = "23456789TJQKA"
CARDS = [r + s for r in RANKS for s in "cdhs"]
ACTIONS = ("fold", "check", "call", "bet", "raise", "discard", "complete")
LIMITS = {"fixed": BettingStructure.FIXED_LIMIT, "pot": BettingStructure.POT_LIMIT, "no": BettingStructure.NO_LIMIT}
AUTOMATIONS = tuple(set(Automation) - {Automation.CARD_BURNING, Automation.HOLE_DEALING, Automation.BOARD_DEALING})


class IllegalAction(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class _State(State):
    """PokerKit with two corrections: odd chips, and fixed-limit betting around short all-ins (not tested yet).

    Fixed limit: `level` is the last full wager. An all-in at least half a bet above it is a full wager and becomes the
    new level. A smaller one changes nothing but the price to call: the next raise completes it to level + one bet, it does
    not count towards the cap, and it does not let anyone who already acted raise.
    """
    level = wagers = 0
    acted_at: dict

    @property
    def fixed(self):
        return self.betting_structure == BettingStructure.FIXED_LIMIT

    @property
    def bet_size(self):
        return self.street.min_completion_betting_or_raising_amount

    def _begin_betting(self):
        self.wagers = int(any(self.bets))  # blinds are the first bet, even if posted short
        self.level = self.bet_size if self.wagers else 0
        self.acted_at = {}
        super()._begin_betting()

    def _pop_actor_index(self):
        i = super()._pop_actor_index()
        self.acted_at[i] = self.level
        return i

    def _verify_completion_betting_or_raising(self):
        if not self.fixed:
            return super()._verify_completion_betting_or_raising()
        i, price = self.actor_index, self._get_calling_to_amount()
        if (i is None or self.wagers >= CAP or self.acted_at.get(i) == self.level or self.stacks[i] + self.bets[i] <= price
                or not any(self.statuses[j] and self.stacks[j] + self.bets[j] > price for j in self.player_indices if j != i)):
            raise ValueError("no raise")

    @property
    def min_completion_betting_or_raising_to_amount(self):
        if not self.fixed:
            return super().min_completion_betting_or_raising_to_amount
        try:
            self._verify_completion_betting_or_raising()
        except ValueError:
            return None
        i = self.actor_index
        return min(self.stacks[i] + self.bets[i], self.level + self.bet_size)

    def complete_bet_or_raise_to(self, amount=None, *, commentary=None):
        i = self.actor_index
        operation = super().complete_bet_or_raise_to(amount, commentary=commentary)
        if 2 * (operation.amount - self.level) >= self.bet_size:
            self.level = operation.amount
            self.wagers += 1
        self.acted_at[i] = self.level
        return operation

    def _split_amount(self, amount, player_indices):
        """Odd chips go one each, in order. PokerKit gives all of them to the first player."""
        share, odd = divmod(amount, len(player_indices))
        amounts = [0] * self.player_count
        for n, i in enumerate(player_indices):
            amounts[i] = share + (n < odd)
        return amounts

    def _get_odd_chip_order(self, player_indices, hands):
        """Button games: left of the button first. Stud: highest card by suit for high, lowest for low, all cards counting."""
        if self.streets[0].opening == Opening.POSITION or len(player_indices) < 2:
            return player_indices
        low = hands[player_indices[0]].low
        order = RankOrder.REGULAR if low else RankOrder.STANDARD
        best = min if low else max
        return sorted(player_indices, reverse=not low,
                      key=lambda i: best((order.index(c.rank), "cdhs".index(c.suit)) for c in self.hole_cards[i]))


def _new_deck() -> dict:
    """`cards` sits at public positions 0-51, `order` is the secret order the positions are dealt in."""
    rng = secrets.SystemRandom()
    return {"cards": rng.sample(CARDS, 52), "salts": [secrets.token_hex(16) for _ in range(52)],
            "order": rng.sample(range(52), 52)}


def seal(salt: str, i: int, card: str) -> str:
    return hashlib.sha256(bytes.fromhex(salt) + bytes([i]) + card.encode()).hexdigest()


class Hand:
    @classmethod
    def new(cls, hand_id: str, game: str, seats: list[tuple[int, int]], button: int, stakes: Stakes) -> "Hand":
        return cls(hand_id, game, seats, button, stakes, [_new_deck()])

    @classmethod
    def load(cls, d: dict) -> "Hand":
        hand = cls(d["id"], d["game"], d["seats"], d["button"], Stakes(**d["stakes"]), d["decks"])
        for action in d["actions"]:
            hand.act(*action)
        return hand

    def dump(self) -> dict:
        return {"v": 1, "id": self.id, "game": self.game, "seats": [list(s) for s in self.start], "button": self.button,
                "stakes": asdict(self.stakes), "decks": [{k: list(v) for k, v in d.items()} for d in self.decks],
                "actions": [list(a) for a in self.actions]}

    def __init__(self, hand_id, game, seats, button, stakes, decks):
        """Use new() or load()."""
        numbers = [s for s, _ in seats]
        if game not in GAMES:
            raise ValueError("unknown game")
        if game not in READY:
            raise ValueError("game not ready")
        if not 2 <= len(seats) <= 6 or len(set(numbers)) != len(seats) or button not in numbers:
            raise ValueError("bad seats")
        if any(type(x) is not int for s in seats for x in s) or min(stack for _, stack in seats) < 1:
            raise ValueError("bad stacks")
        self.id, self.game, self.button, self.stakes = hand_id, game, button, stakes
        self.start = [tuple(s) for s in seats]
        self.rules = GAMES[game]
        ring = sorted(self.start, key=lambda s: (s[0] <= button, s[0]))  # left of the button first, the button last
        self.seats = [s for s, _ in ring]
        n = len(ring)

        self.decks = list(decks)
        self._use_deck(0, CARDS)
        self.actions = []
        self.log = []
        self.wins = []
        self.street = None
        self.held = [[] for _ in ring]  # [card, is it up] per player, kept after folding
        self.drew = [[] for _ in ring]
        self.tossed = [()] * n  # discards of the current draw
        self.folded, self.shown, self.mucked = set(), set(), set()
        self.seen = 0  # PokerKit operations already read

        fixed, bring_in = self.rules["limit"] == "fixed", self.rules["forced"] == "bring_in"
        blinds = (stakes.small_bet // 2, stakes.small_bet) if fixed else (stakes.small_blind, stakes.big_blind)
        opens = [Opening[name] for name in self.rules["opens"]]
        self.state = _State(
            AUTOMATIONS, Deck.STANDARD, tuple(getattr(pokerkit, name) for name in self.rules["hands"]),
            tuple(Street(False, tuple(c == "u" for c in hole), board, draw, opens[i > 0],
                         blinds[1] * (2 if bet == "big" and fixed else 1), None)
                  for i, (_, hole, board, draw, bet) in enumerate(self.rules["streets"])),
            LIMITS[self.rules["limit"]], True, (stakes.ante if bring_in else 0,) * n, (0, 0) if bring_in else blinds,
            stakes.bring_in if bring_in else 0, tuple(stack for _, stack in ring), n,
            mode=Mode.TOURNAMENT,  # everyone shows once a player is all in and the betting is over
            full_blind_or_straddle_status=True)  # a short big blind still costs the others a full one
        try:
            self._run()
        except Exception as e:  # PokerKit messages can contain cards
            raise RuntimeError(f"engine: {type(e).__name__}") from None

    # ---- cards

    def _use_deck(self, number, pool):
        self.deck = number
        deck = self.decks[number]
        self.where = {card: i for i, card in enumerate(deck["cards"])}
        self.left = [i for i in deck["order"] if deck["cards"][i] in set(pool)]

    def _next_card(self, avoid=()):
        s = self.state
        if not self.left:
            # Stub gone. Shuffle folded hands and earlier discards; this draw's discards only if those run out too.
            pool = [repr(c) for c in s.reserved_cards] or [repr(c) for c in s.discarded_cards[s.street_index]]
            if self.deck + 1 == len(self.decks):
                self.decks.append(_new_deck())  # reseals all 52, held cards too, so a deck number tells nothing
            self._use_deck(self.deck + 1, pool)
            self.log.append({"type": "reshuffle", "deck": self.deck})
        cards = self.decks[self.deck]["cards"]
        i = next((i for i in self.left if cards[i] not in avoid), self.left[0])
        self.left.remove(i)
        return cards[i]

    # ---- running the hand

    def _run(self):
        """Deal and skip empty turns until somebody has a decision or the hand is over."""
        s = self.state
        while True:
            self._sync()
            if s.street_index is not None and s.street_index != self.street:
                self.street = s.street_index
                self.tossed = [()] * len(self.seats)
                self.log.append({"type": "street", "name": self.rules["streets"][self.street][0]})
            if not s.status:
                break
            player = s.hole_dealee_index
            if player is not None:
                s.deal_hole(self._next_card(self.tossed[player]))
            elif s.board_dealing_count:
                s.deal_board("".join(self._next_card() for _ in range(s.board_dealing_count)))
            elif s.actor_index is not None and not s.bring_in_status and not self._price() \
                    and s.min_completion_betting_or_raising_to_amount is None:
                s.check_or_call()
            else:
                break
        if self.done:
            if s.folded_status:
                # Everyone else folded. PokerKit leaves the winner's last bet out of the pot; count the part others matched.
                [winner] = [i for i in s.player_indices if s.statuses[i]]
                lost = [-x for i, x in enumerate(s.payoffs) if i != winner]
                self.wins = [{"pot": 0, "half": None, "seat": self.seats[winner], "amount": sum(lost) + max(lost), "hand": None}]
            for seat in self.seats:
                if amount := sum(w["amount"] for w in self.wins if w["seat"] == seat):
                    self.log.append({"type": "win", "seat": seat, "amount": amount})

    def _sync(self):
        """Copy what PokerKit did since last time: it clears hands as they fold or lose."""
        s = self.state
        for op in s.operations[self.seen:]:
            i = getattr(op, "player_index", None)
            if isinstance(op, ops.AntePosting):
                self.log.append({"type": "ante", "seat": self.seats[i], "amount": op.amount})
            elif isinstance(op, ops.BlindOrStraddlePosting):
                self.log.append({"type": "blind", "seat": self.seats[i], "amount": op.amount})
            elif isinstance(op, ops.HoleDealing):
                self.held[i] += [[repr(c), up] for c, up in zip(op.cards, op.statuses)]
            elif isinstance(op, ops.StandingPatOrDiscarding):
                self.tossed[i] = [repr(c) for c in op.cards]
                self.held[i] = [h for h in self.held[i] if h[0] not in self.tossed[i]]
                self.drew[i].append(len(op.cards))
            elif isinstance(op, ops.Folding):
                self.folded.add(i)
            elif isinstance(op, ops.HoleCardsShowingOrMucking) and i not in self.shown:
                (self.shown if op.hole_cards else self.mucked).add(i)
                self.log.append({"type": "show" if op.hole_cards else "muck", "seat": self.seats[i]})
            elif isinstance(op, ops.ChipsPushing) and not s.folded_status:
                self._won(op)
        self.seen = len(s.operations)

    def _won(self, op):
        s, k = self.state, op.hand_type_index
        for i, amount in enumerate(op.amounts):
            if not amount:
                continue
            text = None
            if i in self.shown:
                hand = s.hand_types[k or 0].from_game(  # k is None when one hand won it all
                    "".join(c for c, _ in self.held[i]), "".join(self._board()))
                text = hand.entry.label.value
                if hand.low:
                    order = RANKS if self.game == "td27" else "A" + RANKS[:-1]
                    text = "-".join(sorted((c.rank for c in hand.cards), key=order.index, reverse=True))
            split = len(s.hand_types) > 1 and k is not None
            self.wins.append({"pot": op.pot_index, "half": ("high", "low")[k] if split else None,
                              "seat": self.seats[i], "amount": amount, "hand": text})

    def _board(self):
        return [repr(c) for c in self.state.get_board_cards(0)]

    def _price(self):
        """Chips the player to act must add to call. Against only all-in players, no more than they can match."""
        s = self.state
        me, amount = s.actor_index, s.checking_or_calling_amount
        others = [i for i in s.player_indices if s.statuses[i] and i != me]
        if not any(s.stacks[i] for i in others):
            amount = min(amount, max(0, max(s.bets[i] for i in others) - s.bets[me]))
        return amount

    # ---- interface

    @property
    def done(self) -> bool:
        return not self.state.status

    @property
    def turn(self) -> int:
        return len(self.actions)

    @property
    def _player(self):
        s = self.state
        return s.actor_index if s.stand_patter_or_discarder_index is None else s.stand_patter_or_discarder_index

    @property
    def to_act(self) -> int | None:
        return None if self.done else self.seats[self._player]

    def stacks(self) -> dict[int, int]:
        return dict(zip(self.seats, self.state.stacks))

    def legal(self) -> dict:
        s = self.state
        legal = {"fold": False, "check": False, "call": None, "raise": None, "discard": None}
        if self.done:
            return legal
        if s.stand_patter_or_discarder_index is not None:
            return legal | {"discard": {"max": len(self.held[self._player])}}
        if s.bring_in_status:
            legal["call"] = s.effective_bring_in_amount
        else:
            price = self._price()
            legal |= {"fold": True, "check": not price, "call": price or None}
        low = s.min_completion_betting_or_raising_to_amount
        if low is not None:
            if s.fixed and (s.completion_status or max(s.bets) > s.level):
                kind = "complete"
            else:
                kind = "raise" if any(s.bets) else "bet"
            legal["raise"] = {"kind": kind, "min": low, "max": s.max_completion_betting_or_raising_to_amount,
                              "pot": None if s.fixed else s.pot_completion_betting_or_raising_to_amount}
        return legal

    def act(self, seat: int, action: str, amount: int | None = None, cards: list[int] | None = None) -> None:
        if self.done:
            raise IllegalAction("hand_over")
        if seat != self.to_act:
            raise IllegalAction("not_your_turn")
        if action not in ACTIONS:
            raise IllegalAction("unknown_action")
        legal, i, s = self.legal(), self._player, self.state
        raising = legal["raise"] is not None and action == legal["raise"]["kind"]
        if not raising and (action == "raise" or not legal.get(action)):
            raise IllegalAction("not_allowed")
        if raising:
            low, high = legal["raise"]["min"], legal["raise"]["max"]
            if amount is None and low == high:
                amount = low
            if type(amount) is not int or not low <= amount <= high:
                raise IllegalAction("bad_amount")
        elif amount is not None:
            raise IllegalAction("bad_amount")
        if action != "discard":
            ok = cards is None
        else:
            ok = type(cards) is list and all(type(c) is int and 0 <= c < len(self.held[i]) for c in cards) \
                and len(set(cards)) == len(cards)
        if not ok:
            raise IllegalAction("bad_cards")

        entry = {"type": action, "seat": seat, "amount": amount}
        if action == "discard":
            entry = {"type": "draw", "seat": seat, "count": len(cards)}
        elif action == "call":
            entry = {"type": "bring_in" if s.bring_in_status else "call", "seat": seat, "amount": legal["call"]}
        try:
            self.log.append(entry)
            if action == "discard":
                s.stand_pat_or_discard("".join(self.held[i][c][0] for c in cards))
            elif action == "fold":
                s.fold()
            elif raising:
                s.complete_bet_or_raise_to(amount)
            elif s.bring_in_status:
                s.post_bring_in()
            else:
                s.check_or_call()
            self.actions.append([seat, action, amount, None if cards is None else list(cards)])
            self._run()
        except Exception as e:  # PokerKit messages can contain cards
            raise RuntimeError(f"engine: {type(e).__name__}") from None

    # ---- what a seat may see

    def _face(self, card):
        i = self.where[card]
        return {"card": card, "deck": self.deck, "i": i, "salt": self.decks[self.deck]["salts"][i]}

    def _cards_for(self, i, viewer):
        held, shown, live = self.held[i], i in self.shown, self.state.statuses[i]
        if i == viewer:
            return [self._face(c) | {"visible": shown or (up and live)} for c, up in held]
        if shown:
            # Sorted, because the order they were dealt or drawn in is not public.
            down = iter(sorted((c for c, up in held if not up), key=CARDS.index))
            return [self._face(c if up else next(down)) for c, up in held]
        if live:
            return [self._face(c) if up else {"down": True} for c, up in held]
        return []

    def view(self, seat: int | None) -> dict:
        s = self.state
        viewer = self.seats.index(seat) if seat in self.seats else None
        return {
            "hand": self.id, "game": self.game, "name": self.rules["name"], "button": self.button, "turn": self.turn,
            "to_act": self.to_act, "done": self.done, "street": self.rules["streets"][self.street][0],
            "board": [self._face(c) for c in self._board()],
            "pot": sum(w["amount"] for w in self.wins) if self.done else s.total_pot_amount,
            "pots": [] if self.done else [{"amount": p.amount, "seats": [self.seats[i] for i in p.player_indices]}
                                          for p in s.pots],
            "players": [{"seat": n, "stack": s.stacks[i], "bet": s.bets[i], "folded": i in self.folded,
                         "all_in": not self.done and not s.stacks[i], "shown": i in self.shown, "mucked": i in self.mucked,
                         "drew": list(self.drew[i]), "cards": self._cards_for(i, viewer)}
                        for i, n in enumerate(self.seats)],
            "wins": [dict(w) for w in self.wins],
            "seals": [[seal(salt, i, card) for i, (salt, card) in enumerate(zip(d["salts"], d["cards"]))]
                      for d in self.decks[:self.deck + 1]],
            "log": [dict(e) for e in self.log],
        }
