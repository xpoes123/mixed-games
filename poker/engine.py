"""One hand of poker: deck, seals, legal actions, and what each seat may see.

PokerKit keeps the betting state and ranks hands. We own the deck: every card PokerKit gets is one we dealt.
Shapes are in docs/ENGINE.md. Nothing here may put a card in an exception message or a log.
"""
import hashlib
import secrets
import warnings
from dataclasses import asdict

from pokerkit import Automation, BettingStructure, Card, Deck, Mode, Opening, Pot, RankOrder, State, Street
from pokerkit import state as ops

from poker.games import CAP, CHANGED, MOST_BID, Stakes, can_straddle, flip_streets, game as game_of, name_of, pot_limit, passing, playable, seats_over
from poker.hands import RANKS, best_lot, describe, halves, hand_type, usual

# PokerKit's warnings can contain cards, and Python prints warnings to stderr.
warnings.filterwarnings("ignore", module=r"pokerkit\.")

MAX_SEATS = 6
CARDS = [r + s for r in RANKS for s in "cdhs"]
ACTIONS = ("fold", "check", "call", "bet", "raise", "complete", "draw", "draw_keep", "discard", "split", "pass", "take")
_STORED = {"auctionplo": "auctionplo_3", "auctionbacc": "o5-draw-bid-five-bacc", "plo8": "o4-low"}  # dump() writes this name: for a few hours on Dec 28 2026 one card was dealt and three picked. A hand of the one kind cannot go on as the other, so both versions refuse it. Auction Drawmabacc was a game that people put together, with that key and the same rules: it goes on in both. So was Omaha Hi-Lo
BY_DICE = "_dicepot"  # "_dice" were those without a limit. dump() adds it to the game of a dice bomb: a version that knows no such bombs refuses the hand then, and the chips go back
NUMBERS = ("pay", "cards", "both")
PICKS = ("discard", "split")  # what a street without new cards asks for (games.py): as many as the game throws away or cuts off
LIMITS = {"fixed": BettingStructure.FIXED_LIMIT, "pot": BettingStructure.POT_LIMIT, "no": BettingStructure.NO_LIMIT}
AUTOMATIONS = tuple(set(Automation) - {Automation.CARD_BURNING, Automation.HOLE_DEALING, Automation.BOARD_DEALING})


class IllegalAction(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class _State(State):
    """PokerKit with two corrections: the parts of a split pot and their odd chips, and fixed-limit betting around short all-ins (not tested yet). And with streets
    that have no betting (`quiet`, their numbers): draws, on which each player gets the new cards before the next one draws, and the first
    street of a bomb pot.

    Fixed limit: `level` is the last full wager. An all-in at least half a bet above it is a full wager and becomes the
    new level. A smaller one changes nothing but the price to call: the next raise completes it to level + one bet, it does
    not count towards the cap, and it does not let anyone who already acted raise.
    """
    level = wagers = 0
    acted_at: dict
    quiet = frozenset()
    drop = None  # what the house takes: a function of (chips others matched, is there a flop) or None. See `pots`
    raked = 0
    _raking = False
    bids = None  # Auction: what each player paid for the pick. It lies in the main pot and nobody has to match it, so it makes no side pot
    dead = None  # Dice bomb: what each player put in for their number. Nobody has to match it either
    short = frozenset()  # and who had not enough chips for it: they win from each no more than they put in themselves, as with any all-in
    out = frozenset()  # Crayfish: places on the board whose cards a die has turned face down
    potted = 0  # all pots together when they are paid, the rake included
    whole = False  # an old hand file of a high-low game does not say of a pot that one hand won whole which halves that were

    @property
    def fixed(self):
        return self.betting_structure == BettingStructure.FIXED_LIMIT

    @property
    def bet_size(self):
        return self.street.min_completion_betting_or_raising_amount

    def _begin_betting(self):
        if self.street_index in self.quiet:
            self.opener_index = None
            return self._end_betting()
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

    def _verify_hole_dealing(self):
        if self.street_index not in self.quiet:
            super()._verify_hole_dealing()
        elif not any(self.hole_dealing_statuses):
            raise ValueError("no cards are due")

    def deal_open(self, card):
        """The player kept the card everybody saw."""
        self.hole_dealing_statuses[self.hole_dealee_index][0] = True
        self.deal_hole(card)

    def refuse(self, card):
        """The player did not. It is out of the deck, and another one is still due."""
        cards = tuple(Card.parse(card))
        self._consume_cards(cards)
        self.discarded_cards[self.street_index] += cards

    def picked(self, orders):
        """Everybody still in has thrown cards away for good, or put them in another order: {player: what is left, as places in the hand}."""
        for i, order in orders.items():
            hole, up = self.hole_cards[i], self.hole_card_statuses[i]
            self.discarded_cards[self.street_index] += [c for k, c in enumerate(hole) if k not in order]
            self.hole_cards[i], self.hole_card_statuses[i] = [hole[k] for k in order], [up[k] for k in order]
            self.standing_pat_or_discarding_statuses[i] = False
        self._update_dealing()

    def passed(self, hands):
        """Everybody still in has chosen: {player: the cards they hold now}. The same cards as before, between them. None goes to the discards or comes from the deck."""
        assert sorted(map(repr, sum(hands.values(), []))) == sorted(repr(c) for i in hands for c in self.hole_cards[i])
        for i, cards in hands.items():
            self.hole_cards[i], self.hole_card_statuses[i] = list(cards), [False] * len(cards)
            self.standing_pat_or_discarding_statuses[i] = False
        self._update_dealing()

    def whole_board(self, board_index):
        """Also what a die has turned down. A die itself is a street with one unknown card for PokerKit, so that an all in waits for it as for a turn card."""
        return [card for card in super().get_board_cards(board_index) if card]

    def get_board_cards(self, board_index):
        """The cards that count, for every hand PokerKit ranks."""
        return iter([card for place, card in enumerate(self.whole_board(board_index)) if place not in self.out])

    def deal_by_number(self, counts):
        """Right after the start: how many cards each player gets."""
        for due, count in zip(self.hole_dealing_statuses, counts):
            while len(due) > count:
                due.pop()

    @property
    def apart(self):
        """What each player has in the pots that no other has to match."""
        return [sum(x) for x in zip(self.bids or [0] * self.player_count, self.dead or [0] * self.player_count)]

    def take_bids(self, amounts):
        self.bids, self.ante_trimming_status = list(amounts), False
        for i, amount in enumerate(amounts):
            self.stacks[i] -= amount
            self.payoffs[i] -= amount

    def get_effective_ante(self, player_index):
        """Once the antes are posted, only `pots` asks this: for chips that are in the main pot whatever the others put in."""
        return self.apart[player_index] if self.bids or self.dead else super().get_effective_ante(player_index)

    def run_twice(self):
        """What PokerKit does itself when everyone picks two runouts. It never asks in tournament mode, which we need for the showing."""
        if not self.all_in_status or not self.board_dealing_count or self.runout_count:
            raise ValueError("cannot run it twice now")
        self.runout_count, self.street_return_index, self.street_return_count = 2, self.street_index, 1

    @property
    def run(self):
        """1 or 2: the board being dealt, None when there is only one."""
        return self.runout_count and 2 - self.street_return_count

    def winnings(self, op, hole):
        """(run, hand type index, player index, amount) for each winner of a pot or a part of it. `hole(i)`: that player's cards."""
        for i, amount in enumerate(op.amounts):
            if not amount:
                continue
            two = self.board_count == 2  # run twice, or a game with two boards
            if op.board_index is not None:
                yield op.board_index + 1 if two else None, op.hand_type_index, i, amount
                continue
            # One hand won everything, so PokerKit did not split the pot. Say what it won with, but not where an old hand file does not (`whole`).
            for board, part in _shares(self.board_indices, amount):
                parts = [(None, part)]
                if len(self.hand_types) > 1 and not self.whole:
                    parts = self._parts(part, lambda k: self._has(k, hole(i), board))
                yield from ((board + 1 if two else None, k, i, x) for k, x in parts if x)  # a pot of one chip, a bid, has nothing for the second board

    def _has(self, k, hole, board):
        try:
            return self.hand_types[k].from_game(hole, tuple(self.get_board_cards(board)))
        except ValueError:
            return None

    def _parts(self, amount, has):
        """[(hand type index, chips)]: equal parts, odd chips one each to the first ones. What nobody has a hand for goes to the first."""
        parts = dict(_shares(self.hand_type_indices, amount))
        for k in self.hand_type_indices[1:]:
            if not has(k):
                parts[0] += parts.pop(k)
        return [(k, x) for k, x in parts.items() if x]

    def _begin_chips_pushing(self):
        """The one way to every payment, whatever the game: showdown or fold, one board or two, side pots or not. The rake goes here, before anything is split."""
        self._raking, flop = self.drop is not None, bool(self.board_cards) if any(street.board_dealing_count for street in self.streets) else bool(self.street_index)
        put = sorted(-x - apart for x, apart in zip(self.payoffs, self.apart))
        self.potted = sum(put) + sum(self.apart) - (put[-1] - put[-2])  # what nobody called is no part of the pot
        if self._raking:
            self.raked = self.drop(self.potted, flop)
        super()._begin_chips_pushing()
        self._raking = False

    @property
    def pots(self):
        """PokerKit asks its own rake function pot by pot, so it cannot hold one cap for all of them, and it does so while betting goes on too."""
        if self.short and self._pots is None:
            beaten, self.statuses = self.statuses, list(self._showdown_statuses or self.statuses)  # who was in at the showdown says where the pots are cut, also with a hand that has lost since
            pots = self.by_number([(pot.amount, pot.player_indices) for pot in super().pots])
            self.statuses = beaten
            pots = [Pot(0, amount, tuple(i for i in who if beaten[i])) for amount, who in pots]
        else:
            pots = list(super().pots)
        if self._raking and self._pots is None:
            for pot, n in zip(pots, rake_shares([pot.amount for pot in pots], self.raked)):
                pot.raked_amount, pot.unraked_amount = n, pot.amount - n
        yield from pots

    def by_number(self, pots):
        """[(chips, players)] with everything that lies apart in the first one -> the same with a pot for each that somebody short of chips can win."""
        return cut_pots(pots, dict(enumerate(self.dead)), self.short, sum(self.bids or []))

    def _update_chips_pushing(self, operation=None):
        """Before the first push: PokerKit gives both odd chips of three parts to the first, and splits a part nobody has a hand for."""
        if operation is None and len(self.hand_types) > 1:
            pots = {}
            for amount, pot, board, _ in self._sub_pots:
                pots[pot, board] = pots.get((pot, board), 0) + amount
            self._sub_pots[:] = [(x, pot, board, k) for (pot, board), amount in pots.items() for k, x in (
                [(None, amount)] if board is None else self._parts(
                    amount, lambda k: any(self.get_up_hand(i, board, k) is not None for i in self._pots[pot].player_indices)))]
        super()._update_chips_pushing(operation)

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


def cut_pots(pots, dead, short, bids=0):
    """See _State.by_number. `dead`: {player: chips they put in for their number}, `short`: those who had too few, `bids`: chips of an auction."""
    if not pots or not any(i in short for i in pots[0][1]):
        return pots
    (amount, who), *others = pots
    out, under = [], 0
    for level in sorted({dead[i] for i in who if i in short}):
        part = bids + sum(min(x, level) - min(x, under) for x in dead.values())
        out.append((part, [i for i in who if i not in short or dead[i] >= level]))
        amount, under, bids = amount - part, level, 0
    full = [i for i in who if i not in short]
    if amount and others and list(others[0][1]) == full:
        others[0] = (others[0][0] + amount, full)
    elif amount:
        out.append((amount, full))
    return out + others


def _shares(parts, amount):
    """The amount in equal parts, odd chips to the first ones."""
    return [(x, amount // len(parts) + (n < amount % len(parts))) for n, x in enumerate(parts)]


def rake_of(total: int, percent: float, cap: int) -> int:
    """What the house takes from a pot: whole units, rounded down. percent: in halves. cap: the most for one hand, 0 for none."""
    n = total * round(percent * 2) // 200
    return min(n, cap) if cap else n


def rake_shares(pots: list[int], rake: int) -> list[int]:
    """What each pot gives of it: its share rounded down, and the rest from the biggest one. static/ending.js does the same."""
    if not rake:
        return [0] * len(pots)
    out = [rake * x // sum(pots) for x in pots]
    out[pots.index(max(pots))] += rake - sum(out)
    return out


def _new_deck() -> dict:
    """`cards` sits at public positions 0-51, `order` is the secret order the positions are dealt in."""
    rng = secrets.SystemRandom()
    return {"cards": rng.sample(CARDS, 52), "salts": [secrets.token_hex(16) for _ in range(52)],
            "order": rng.sample(range(52), 52)}


def paid(numbers, each, stacks):
    """Dice bomb: [chips each player puts in], {who has not enough for their number}. What only one player could win comes back before it is put in."""
    owed = [n * each for n in numbers]
    paid, short = [min(x, stack) for x, stack in zip(owed, stacks)], {i for i, (x, stack) in enumerate(zip(owed, stacks)) if stack < x}
    if len(paid) - len(short) < 2:
        top = max(range(len(paid)), key=lambda i: (i not in short, paid[i]))
        paid[top] = min(paid[top], max(x for i, x in enumerate(paid) if i != top))
    return paid, frozenset(short)


def _new_dice(count: int) -> list[dict]:
    return [{"n": 1 + secrets.randbelow(6), "salt": secrets.token_hex(16)} for _ in range(count)]


def seal(salt: str, i: int, card: str) -> str:
    """Of a card at position 0 to 51, or of a die: they follow from 52 on, and a three is "d3"."""
    return hashlib.sha256(bytes.fromhex(salt) + bytes([i]) + card.encode()).hexdigest()


def _rules(game: str, places: int, actions: list) -> int:
    """The number of the rules a stored hand was played by. Cards that did not go to the next player on the left have another one: a version from before `places` would give them to somebody else,
    so it must cancel the hand, and all bets go back."""
    return CHANGED.get(game, 1) + 100 * (places != 1 and any(a[1] == "pass" for a in actions))


class Hand:
    @classmethod
    def new(cls, hand_id: str, game: str, seats: list[tuple[int, int]], button: int, stakes: Stakes,
            ask_runs: bool = False, flip: int | None = None, bomb: int | None = None, straddle: bool = False,
            double: bool = False, rake: tuple[float, int] | None = None, name: str | None = None, hold: bool = False, by_dice: str | None = None) -> "Hand":
        """`flip`: everyone puts in this much before the deal, or all they have, and there is nothing to decide. Two must have that much.
        `bomb`: everyone antes this much, or all they have. No blinds, and the betting starts on the flop.
        `straddle`: the player left of the big blind puts in twice as much before the deal, and acts last on the first street.
        `double`: two boards all along, for games that can (Game.double). It is never run twice. Always so in a game that has two; but a flip has one, whatever the game.
        `rake`: percent and the most for one hand (0: no cap), taken from the pots before they are paid, if there was a flop.
        `name`: what the table calls a game that somebody put together.
        `hold`: with everybody all in the last card of the board waits for deal_next(), if there is one board, dealt once.
        `by_dice`: a dice bomb. Everybody's die is thrown before the deal. "pay": they put in `bomb` times their number. "cards": all put in `bomb` and get as many cards as their
        number. "both": both. With cards by number the game is Hold'em, and the best five of all your cards and the board count."""
        return cls(hand_id, game, seats, button, stakes, [_new_deck()], ask_runs, flip, bomb, straddle, double, rake, _new_dice(game_of(game).dice if playable(game) else 0), name, hold,
                   by_dice, _new_dice(len(seats)) if by_dice else (), 1 + secrets.randbelow(max(1, len(seats) - 1)))

    @classmethod
    def load(cls, d: dict) -> "Hand":
        if d["game"] in _STORED:  # from before
            raise ValueError("the rules of this game have changed")
        if d.get("v", 1) != _rules(d["game"], d.get("places", 1), d["actions"]):
            raise ValueError("a hand of older rules")  # the server cancels it and all bets go back
        rolls = d.get("by_dice"), d.get("numbers", ())
        if rolls[0]:
            d = {**d, "game": d["game"].removesuffix(BY_DICE)}
        hand = cls(d["id"], next((k for k, v in _STORED.items() if v == d["game"]), d["game"]), d["seats"], d["button"], Stakes(**d["stakes"]), d["decks"], d.get("ask_runs", False),
                   d.get("flip"), d.get("bomb"), d.get("straddle", False), d.get("double", False), d.get("rake"), d.get("dice", []), d.get("name"), d.get("hold", False), *rolls, d.get("places", 1))
        for seat, action, amount, cards, *flag in d["actions"]:
            if action == "runs":
                hand.choose_runs(amount)
            elif action == "deal":
                hand.deal_next()
            elif action == "open":
                hand.open_hands()
            elif action == "bid":
                hand.bid(seat, amount)
            elif action == "order":
                hand.close_bids(cards)
            else:
                hand.act(seat, action, amount, cards, *flag)
        return hand

    def dump(self) -> dict:
        return {"v": _rules(self.game, self.places, self.actions), "id": self.id, "game": _STORED.get(self.game, self.game) + BY_DICE * bool(self.by_dice), "seats": [list(s) for s in self.start], "button": self.button,
                "stakes": asdict(self.stakes), "ask_runs": self.ask_runs, "flip": self.flip, "bomb": self.bomb, "straddle": self.straddle, "double": self.double,
                **({"rake": list(self.rake)} if self.rake else {}), **({"name": self.name} if self.name else {}), **({"dice": [dict(d) for d in self.dice]} if self.dice else {}), **({"hold": True} if self.hold else {}),
                **({"by_dice": self.by_dice, "numbers": [dict(d) for d in self.numbers]} if self.by_dice else {}),
                **({"places": self.places} if self.places > 1 else {}),
                "decks": [{k: list(v) for k, v in d.items()} for d in self.decks],
                "actions": [list(a) for a in self.actions]}

    def __init__(self, hand_id, game, seats, button, stakes, decks, ask_runs, flip=None, bomb=None, straddle=False, double=False, rake=None, dice=(), name=None, hold=False, by_dice=None, rolls=(), places=1):
        """Use new() or load()."""
        numbers = [s for s, _ in seats]
        if not playable(game):
            raise ValueError("unknown game")
        self.kind = kind = game_of(game)
        if not 2 <= len(seats) <= min(MAX_SEATS, kind.seats) or len(set(numbers)) != len(seats) or button not in numbers:
            raise ValueError("bad seats")
        if any(type(x) is not int for s in seats for x in s) or min(stack for _, stack in seats) < 1:
            raise ValueError("bad stacks")
        if flip is not None and (type(flip) is not int or not 1 <= flip <= sorted(stack for _, stack in seats)[-2]):
            raise ValueError("bad flip")
        if bomb is not None and (type(bomb) is not int or bomb < 1 or flip is not None or not kind.board):
            raise ValueError("bad bomb")
        if by_dice is not None and (by_dice not in NUMBERS or not bomb or len(rolls) != len(seats) or by_dice != "pay" and game != "nlhe"):
            raise ValueError("bad dice bomb")
        self.by_dice, self.numbers = by_dice, [dict(d) for d in rolls]  # in the order of play, left of the button first. Everybody sees them from the start
        self.id, self.game, self.button, self.stakes = hand_id, game, button, stakes
        self.start = [tuple(s) for s in seats]
        if double and (not (kind.double or kind.two) or flip):
            raise ValueError("bad double")
        self.double = double or kind.two and not flip
        self.name, self.hold = name, hold
        if rake and (flip or not 0 < rake[0] <= 10 or type(rake[1]) is not int or rake[1] < 0):
            raise ValueError("bad rake")
        self.rake = tuple(rake) if rake else None
        self.rules = kind.rules | {"name": name_of(game, double, name)} | ({"boards": 2} if self.double else {})
        if by_dice and self.rules["limit"] == "no":  # six cards against one, all in on the flop: nobody would call
            self.rules = {**self.rules, "limit": "pot", "name": pot_limit(self.rules["name"])}
        self.straddle = straddle
        if flip:  # nothing to decide, so no draw either: the cards dealt count
            self.rules = {**self.rules, "streets": flip_streets(game)}
        if type(places) is not int or not 1 <= places < len(seats):
            raise ValueError("bad places")
        self.passes = any(passing(street[3]) for street in self.rules["streets"])  # not in a flip
        self.places = places if self.passes else 1  # drawn like the deck, and everybody sees it from the deal on
        ring = sorted(self.start, key=lambda s: (s[0] <= button, s[0]))  # left of the button first, the button last
        self.seats = [s for s, _ in ring]
        n = len(ring)
        if straddle and (n < 3 or flip or bomb or not can_straddle(game) or ring[2][1] <= 2 * stakes.big_blind):
            raise ValueError("bad straddle")

        counts = [d["n"] if by_dice in ("cards", "both") else kind.cards for d in self.numbers] or [kind.cards] * n
        if by_dice in ("cards", "both"):
            self.rules = {**self.rules, "streets": [("preflop", "d" * max(counts), *self.rules["streets"][0][2:]), *self.rules["streets"][1:]]}

        self.decks = list(decks)
        self.dice, self.thrown = [dict(d) for d in dice], 0  # SECRET, like the decks, but for the first `thrown`. Drawn and sealed before the deal
        self._use_deck(0, CARDS)
        self.ask_runs = ask_runs and not kind.dice and sum(counts) + 2 * kind.board + kind.auction <= len(CARDS)  # is there a second board in the deck?
        # A flip is a hand in which the ante is all that anybody has. The chips beside it never enter PokerKit.
        self.flip = flip
        self.aside = [0 if flip is None else max(0, stack - flip) for _, stack in ring]
        self.bomb = bomb
        self.runs = None  # how often the rest of the board is dealt, once that is decided
        self.actions = []
        self.log = []
        self.wins = []
        self.street = self.run = None
        self.held = [[] for _ in ring]  # [card, is it up] per player, kept after folding
        self.drew = [[] for _ in ring]
        self.cut, self.discard = kind.cut, kind.recipe.discard if kind.recipe else 0
        # Who has put their cards in two parts: then the first `cut` of `held` are those that were picked. In a flip the cards come like that.
        self.split = set(range(n)) if flip and kind.cut else set()
        self.tossed = [[] for _ in ring]  # discards of the current draw
        self.chosen = {}  # SECRET. player -> places of the cards they are going to pass, throw away or split off, until everybody has chosen
        self.passed = [[] for _ in ring]  # what each passed and got, for their own eyes
        self.early = 0  # how many entries of `actions` were a choice (`_choosing`) that others were still waited for on
        self.opening = False  # the next card is dealt face up, for the player to keep or refuse
        self.offer = None  # (player, card): that card, until they have decided
        # Auction: `lots`: the cards in the middle, `bids` by player, `order` in which they pick, `taken` lot -> player. phase: None, "bids", "picks", "look" (all picks lie open), "over"
        self.auction = {"phase": None, "lots": [], "bids": {}, "order": [], "tied": False, "taken": {}} if kind.auction and not flip else None
        self.folded, self.shown, self.mucked = set(), set(), set()
        self.opened = set()  # face up for everyone from open_hands() on, whatever happens to the hand after
        self.seen = 0  # PokerKit operations already read

        fixed, bring_in = self.rules["limit"] == "fixed", self.rules["forced"] == "bring_in"
        blinds = (stakes.small_bet // 2, stakes.small_bet) if fixed else (stakes.small_blind, stakes.big_blind)
        if straddle:
            blinds = (*blinds, 2 * blinds[1])
        antes, short = [flip or bomb or (stakes.ante if bring_in else 0)] * n, None
        if by_dice in ("pay", "both"):
            antes, short = paid([d["n"] for d in self.numbers], bomb, [stack for _, stack in ring])
        opens = [Opening[name] for name in self.rules["opens"]]
        # Antes: PokerKit changes them round for two players.
        self.state = _State(
            AUTOMATIONS, Deck.STANDARD, tuple(map(hand_type, self.rules["hands"])),
            tuple(Street(False, tuple(c == "u" for c in hole), 1 if draw == "die" else board, bool(draw) and draw != "die", opens[i > 0],
                         blinds[1] * (2 if bet == "big" and fixed or straddle and not i else 1), None)  # the first raise over a straddle is at least another one
                  for i, (_, hole, board, draw, bet) in enumerate(self.rules["streets"])),
            LIMITS[self.rules["limit"]], short is None, tuple(antes if n > 2 else antes[::-1]), (0, 0) if bring_in or bomb else blinds,
            stakes.bring_in if bring_in else 0, tuple(stack - aside for (_, stack), aside in zip(ring, self.aside)), n,
            starting_board_count=self.rules.get("boards", 1), mode=Mode.TOURNAMENT,  # everyone shows once a player is all in and the betting is over
            full_blind_or_straddle_status=True)  # a short big blind still costs the others a full one
        self.state.quiet = {i for i, street in enumerate(self.rules["streets"]) if street[4] == "none"} | ({0} if bomb else set())
        if short is not None:
            self.state.dead, self.state.short = antes, short
        self.state.deal_by_number(counts)
        if rake:
            self.state.drop = lambda total, flop: rake_of(total, *self.rake) if flop else 0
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

    def _next_card(self, avoid=(), taken=()):
        """`taken`: cards already dealt that PokerKit does not have yet."""
        s = self.state
        if not self.left:
            # Stub gone. Shuffle folded hands and earlier discards; this draw's discards only if those run out too.
            out = set(CARDS) - {repr(c) for c in s.cards_in_play} - set(taken) - ({lot for k, lot in enumerate(self.auction["lots"]) if k not in self.auction["taken"]} if self.auction else set())  # the open card that nobody picked is out of the hand
            pool = out - {c for tossed in self.tossed for c in tossed} or out
            if self.deck + 1 == len(self.decks):
                self.decks.append(_new_deck())  # reseals all 52, held cards too, so a deck number tells nothing
            self._use_deck(self.deck + 1, pool)
            # What went back in, from what everybody could count: hands that were folded, discards, or both.
            folded = {c for i in self.folded for c, _ in self.held[i]}
            self.log.append({"type": "reshuffle", "deck": self.deck, "of": "discards" if not pool & folded else "folded" if pool <= folded else "both"})
        cards = self.decks[self.deck]["cards"]
        i = next(i for i in self.left if cards[i] not in avoid)  # there are always others: recipes.seats() sees to it
        self.left.remove(i)
        return cards[i]

    # ---- running the hand

    def _run(self, go=False):
        """Deal and skip empty turns until somebody has a decision, we wait, or the hand is over. `go`: do not wait this time."""
        s = self.state
        while True:
            self._sync()
            if self.waiting and not go:
                break
            go = False
            if s.street_index is not None and (s.street_index, s.run) != (self.street, self.run):
                self.street, self.run = s.street_index, s.run
                self.tossed = [[] for _ in self.seats]
                self.log.append({"type": "street", "name": self.rules["streets"][self.street][0]} | ({"run": s.run} if s.run else {}))
            if not s.status:
                break
            player = s.hole_dealee_index
            if player is not None and self.auction and self.auction["phase"] != "over":
                if self.auction["phase"] or all(len(held) == len(self.rules["streets"][0][1]) - 1 for held in self.held):  # everybody has the cards they are dealt
                    self._open_auction()
                    break
            if player is not None:
                card = not self.street and self._bought(player) or self._next_card(self.tossed[player])  # what they picked is the end of the deal; later comes a draw
                if self.opening:
                    self.opening, self.offer = False, (player, card)
                    self.log.append({"type": "draw_open", "seat": self.seats[player], "card": self._face(card)})
                    break
                s.deal_hole(card)
            elif self._die_due:
                n = self.dice[self.thrown]["n"]
                self.thrown += 1
                if n < 6:
                    s.out = s.out | {n - 1}  # with two boards the same place on both
                self.log.append({"type": "die", "n": n})
                for _ in s.board_indices:
                    s.deal_board("??")
            elif s.board_dealing_count:
                cards = []
                while len(cards) < s.board_dealing_count:  # the deck may run out in the middle of the four edges of a square
                    cards.append(self._next_card(taken=cards))
                s.deal_board("".join(cards))
            elif s.actor_index is not None and not s.bring_in_status and not self._price() \
                    and s.min_completion_betting_or_raising_to_amount is None:
                s.check_or_call()
            else:
                break
        if self.done:
            if s.folded_status:
                # Everyone else folded. PokerKit leaves the winner's last bet out of the pot; count the part others matched.
                [winner] = [i for i in s.player_indices if s.statuses[i]]
                self.wins = [{"pot": 0, "half": None, "seat": self.seats[winner], "amount": s.potted - s.raked, "hand": None}]
            if any("run" in w for w in self.wins):
                self.log += [{"type": "win", **{k: w[k] for k in ("run", "pot", "half", "seat", "amount")}} for w in self.wins]
            for seat in self.seats:
                if amount := sum(w["amount"] for w in self.wins if w["seat"] == seat and "run" not in w):
                    self.log.append({"type": "win", "seat": seat, "amount": amount})

    def _sync(self):
        """Copy what PokerKit did since last time: it clears hands as they fold or lose."""
        s = self.state
        for op in s.operations[self.seen:]:
            i = getattr(op, "player_index", None)
            if isinstance(op, ops.AntePosting):
                self.log.append({"type": "ante", "seat": self.seats[i], "amount": op.amount})
            elif isinstance(op, ops.BlindOrStraddlePosting):
                self.log.append({"type": "straddle" if self.straddle and i == 2 else "blind", "seat": self.seats[i], "amount": op.amount})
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
        s = self.state
        def hole(i):
            return "".join(c for c, _ in self.held[i])
        for run, k, i, amount in s.winnings(op, hole):
            text = None
            if i in self.shown:  # k is None when one hand won it all
                text = describe(s.hand_types[k or 0].from_game(hole(i), tuple(s.get_board_cards((run or 1) - 1))))
            split = len(s.hand_types) > 1 and k is not None
            self.wins.append({"pot": op.pot_index, "half": halves(s.hand_types)[k] if split else None,
                              "seat": self.seats[i], "amount": amount, "hand": text} | ({"run": run} if run else {}))

    def _board(self, run=1):
        return [repr(c) for c in self.state.whole_board(run - 1)]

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
    def _die_due(self) -> bool:
        s = self.state
        return bool(s.board_dealing_count) and self.rules["streets"][s.street_index][3] == "die"

    @property
    def waiting(self) -> str | None:
        """"bids": in an auction, for bid() and close_bids(). "look": everybody has picked, and deal_next() turns the picks over and lets the hand go on.
        Or everyone is all in and has shown, and board cards are due. "runs": waiting for choose_runs(). "deal": it runs twice,
        waiting for deal_next(), so that nobody holds a card before its time. "throw": everyone is all in, and deal_next() throws the next die. "river": the last card is held back, see new(), and comes with deal_next()."""
        s = self.state
        if self.auction and self.auction["phase"] in ("bids", "look"):
            return self.auction["phase"]
        if self.done or not (s.all_in_status and s.board_dealing_count):
            return None
        if self._die_due:
            return "throw"
        if self.runs != 2 and not (self.ask_runs and not self.runs) and self.hold and s.board_count == 1 and s.street_index == len(self.rules["streets"]) - 1:
            return "river"
        return "deal" if self.runs == 2 else "runs" if self.ask_runs and not self.runs and self.state.board_count == 1 else None

    @property
    def last_call(self) -> bool:
        """Somebody faces a bet on the last board card and nobody acts after them: a call or a fold ends the hand."""
        return self.to_act is not None and self.street == len(self.rules["streets"]) - 1 and self.kind.board > 0 \
            and bool(self.legal()["call"]) and len(self.state.actor_indices) == 1

    def open_hands(self) -> None:
        """Turn every hand that is still in face up, before the last decision."""
        if not self.last_call:
            raise ValueError("not the last decision")
        self.opened = {i for i in self.state.player_indices if self.state.statuses[i]}
        self.actions.append([None, "open", None, None])

    def choose_runs(self, count: int) -> None:
        """1 deals the rest at once. 2 deals the first street of run 1; deal_next() does each one after it."""
        if self.waiting != "runs" or count not in (1, 2):
            raise ValueError("no such choice now")
        self.runs = count
        self.actions.append([None, "runs", count, None])
        if count == 2:
            self.state.run_twice()
            self.log.append({"type": "run_twice"})
        if self.waiting != "river":
            self._go()

    def deal_next(self) -> None:
        if self.waiting not in ("deal", "look", "throw", "river"):
            raise ValueError("no street is due")
        if self.auction and self.waiting == "look":
            self.auction["phase"] = "over"
            self.log.append({"type": "turned"})
        self.actions.append([None, "deal", None, None])
        self._go()

    def next_card(self) -> dict:
        """SECRET until somebody peels it: the card that deal_next() is going to deal."""
        if self.waiting != "river" or not self.left:
            raise ValueError("no card is held back")
        return self._face(self.decks[self.deck]["cards"][self.left[0]])

    # ---- the auction

    def _open_auction(self):
        a, n = self.auction, len(self.seats)
        if not a["phase"]:
            a["phase"], a["lots"] = "bids", [self._next_card() for _ in range(n + 1)]
            self.log.append({"type": "auction"})

    def _bought(self, i):
        """The card player i has picked."""
        return next((self.auction["lots"][lot] for lot, who in self.auction["taken"].items() if who == i), None) if self.auction else None

    @property
    def most(self) -> int:
        """The highest bid there is, for who has the chips."""
        return MOST_BID * self.stakes.big_blind

    def may_bid(self, seat: int) -> int:
        return min(self.most, self.state.stacks[self.seats.index(seat)])

    def own_bid(self, seat: int) -> int | None:
        """SECRET, but for who sits there."""
        return self.auction["bids"].get(self.seats.index(seat))

    def unsaid(self) -> list[int]:
        """Seats that have not bid yet."""
        return [n for i, n in enumerate(self.seats) if i not in self.auction["bids"]] if self.waiting == "bids" else []

    def bid(self, seat: int, amount: int) -> None:
        """Once for each player, and SECRET until close_bids(): only that they have bid is seen."""
        if seat not in self.unsaid():
            raise IllegalAction("not_allowed")
        if type(amount) is not int or not 0 <= amount <= self.may_bid(seat):
            raise IllegalAction("bad_amount")
        self.auction["bids"][self.seats.index(seat)] = amount
        self.actions.append([seat, "bid", amount, None])

    def close_bids(self, order: list[int] | None = None) -> None:
        """Who has said nothing bids 0. All bids go into the pot at once. `order`: seats, only for load(): equal bids were drawn."""
        if self.waiting != "bids":
            raise ValueError("no auction")
        a, n = self.auction, len(self.seats)
        bids = [a["bids"].get(i, 0) for i in range(n)]
        if order is None:
            drawn = secrets.SystemRandom().sample(range(n), n)
            order = [self.seats[i] for i in sorted(drawn, key=lambda i: -bids[i])]
        a["order"], a["tied"], a["phase"] = [self.seats.index(x) for x in order], len(set(bids)) < n, "picks"
        a["bids"] = {i: bids[i] for i in a["order"]}
        self.state.take_bids(bids)
        self.log += [{"type": "bid", "seat": self.seats[i], "amount": bids[i]} for i in a["order"]]
        self.actions.append([None, "order", None, list(order)])

    def usual_lot(self) -> int:
        """SECRET. For the player to pick, when they do not in time."""
        a = self.auction
        return best_lot([c for c, _ in self.held[self._player]], {k: lot for k, lot in enumerate(a["lots"]) if k not in a["taken"]})

    def _auction_view(self):
        """While the picks lie open everybody sees them, and from then on nobody is sent them again before the hand is over."""
        a = self.auction
        return {"phase": a["phase"], "most": self.most, "said": [n for i, n in enumerate(self.seats) if i in a["bids"]],
                "bids": None if a["phase"] == "bids" else [{"seat": self.seats[i], "amount": a["bids"][i]} for i in a["order"]], "tied": a["tied"],
                "lots": None if a["phase"] == "over" and not self.done else
                        [{"cards": [self._face(lot)], "seat": self.seats[a["taken"][k]] if k in a["taken"] else None} for k, lot in enumerate(a["lots"])]}

    def _go(self):
        try:
            self._run(go=True)
        except Exception as e:  # PokerKit messages can contain cards
            raise RuntimeError(f"engine: {type(e).__name__}") from None

    @property
    def raked(self) -> int:
        return self.state.raked

    @property
    def turn(self) -> int:
        """Goes up by one with everything everybody can see. What people choose at the same time is not, so all of it is one turn.
        Nor does a bid count: that somebody has bid is told on its own, and nobody's turn is over with it."""
        return sum(a[1] != "bid" for a in self.actions) - self.early

    @property
    def _player(self):
        s = self.state
        if self.offer:
            return self.offer[0]
        if self.auction and self.auction["phase"] == "picks":
            return self.auction["order"][len(self.auction["taken"])]
        return s.actor_index if s.stand_patter_or_discarder_index is None else s.stand_patter_or_discarder_index

    @property
    def to_act(self) -> int | None:
        """The one player who has to decide. None while everybody chooses at the same time: see to_pass."""
        return None if self.done or self.waiting or self._choosing else self.seats[self._player]

    @property
    def _choosing(self) -> tuple[str, int] | None:
        """What everybody still in does now at the same time, and with how many cards: "pass", "discard" or "split". Nobody learns anything from the order, so nobody waits for a turn."""
        s = self.state
        if self.done or s.stand_patter_or_discarder_index is None:
            return None
        kind = self.rules["streets"][s.street_index][3]
        return ("pass", passing(kind)) if passing(kind) else (kind, self.cut if kind == "split" else self.discard) if kind in PICKS else None

    @property
    def to_pass(self) -> list[int]:
        """The seats that still have to choose, when everybody does that at the same time."""
        return [n for i, n in enumerate(self.seats) if self.state.statuses[i] and i not in self.chosen] if self._choosing else []

    def next_to(self, seat: int) -> int:
        """Who gets what `seat` passes: so many places to the left among those still in as games.seats_over() says."""
        left = [n for i, n in enumerate(self.seats) if self.state.statuses[i]]
        return left[(left.index(seat) + seats_over(self.places, len(left))) % len(left)]

    def stacks(self) -> dict[int, int]:
        return dict(zip(self.seats, map(sum, zip(self.state.stacks, self.aside))))

    def _cut(self, i):
        """How many of the player's cards were picked in a split. They come first, and no draw changes them."""
        return self.cut if i in self.split else 0

    def usual_pick(self, seat: int) -> list[int]:
        """SECRET. The `cards` for somebody who does not choose in time: hands.usual says which. Of a pass somebody else sees them, and any rule would tell them
        something about the rest, so there chance picks."""
        held, (kind, count) = self.held[self.seats.index(seat)], self._choosing
        if kind == "pass":
            return secrets.SystemRandom().sample(range(len(held)), count)
        return usual(kind, [c for c, _ in held], *[self._board(run) for run in range(1, self.state.board_count + 1)], count=count)

    def legal(self, seat: int | None = None) -> dict:
        """`seat` matters only while everybody chooses at the same time."""
        s = self.state
        legal = {"fold": False, "check": False, "call": None, "raise": None, "draw": None, "draw_keep": False}
        if seat in self.to_pass:
            return legal | {"pick": dict(zip(("do", "count"), self._choosing))}
        if self.to_act is None:
            return legal
        if self.offer:
            return legal | {"draw_keep": True}
        if self.auction and self.auction["phase"] == "picks":
            return legal | {"take": [k for k in range(len(self.seats) + 1) if k not in self.auction["taken"]]}
        if s.stand_patter_or_discarder_index is not None:
            cut = self._cut(self._player)
            return legal | {"draw": {"max": len(self.held[self._player]) - cut, "open": s.street_index in s.quiet} | ({"from": cut} if cut else {})}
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

    def act(self, seat: int, action: str, amount: int | None = None, cards: list[int] | None = None,
            flag: bool | None = None) -> None:
        """`cards`: with "take", the number of the lot. `flag`: with "draw", deal the one new card face up; with "draw_keep", keep it."""
        if self.done:
            raise IllegalAction("hand_over")
        if seat is None or seat != self.to_act and seat not in self.to_pass:
            raise IllegalAction("not_your_turn")
        if action not in ACTIONS:
            raise IllegalAction("unknown_action")
        if self._choosing:
            return self._choose(seat, action, amount, cards, flag)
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
        if action == "take":
            ok = type(cards) is list and len(cards) == 1 and type(cards[0]) is int and cards[0] in legal["take"] and flag is None
        elif action != "draw":
            ok = cards is None and (type(flag) is bool if action == "draw_keep" else flag is None)
        else:
            ok = type(cards) is list and all(type(c) is int and self._cut(i) <= c < len(self.held[i]) for c in cards) \
                and len(set(cards)) == len(cards) \
                and (flag in (None, False) or flag is True and legal["draw"]["open"] and len(cards) == 1)
        if not ok:
            raise IllegalAction("bad_cards")

        entry = {"type": action, "seat": seat} | ({} if action == "take" else {"amount": amount})
        if action == "draw":
            entry = {"type": "draw", "seat": seat, "count": len(cards)} | ({"open": True} if flag else {})
        elif action == "draw_keep":
            entry = {"type": "draw_keep", "seat": seat, "keep": flag}
        elif action == "call":
            entry = {"type": "bring_in" if s.bring_in_status else "call", "seat": seat, "amount": legal["call"]}
        try:
            self.log.append(entry)
            if action == "take":
                self.auction["taken"][cards[0]] = i
                if len(self.auction["taken"]) == len(self.seats):
                    self.auction["phase"] = "look"
            elif action == "draw":
                self.opening = bool(flag)
                s.stand_pat_or_discard("".join(self.held[i][c][0] for c in cards))
            elif action == "draw_keep":
                card, self.offer = self.offer[1], None
                if flag:
                    s.deal_open(card)
                else:
                    s.refuse(card)
                    self.tossed[i].append(card)
            elif action == "fold":
                s.fold()
            elif raising:
                s.complete_bet_or_raise_to(amount)
            elif s.bring_in_status:
                s.post_bring_in()
            else:
                s.check_or_call()
            self.actions.append([seat, action, amount, None if cards is None else list(cards)] + ([] if flag is None else [flag]))
            self._run()
        except Exception as e:  # PokerKit messages can contain cards
            raise RuntimeError(f"engine: {type(e).__name__}") from None

    def _choose(self, seat, action, amount, cards, flag):
        """Somebody has chosen. Nothing moves and nothing is said before the last one has."""
        i, (kind, count), s = self.seats.index(seat), self._choosing, self.state
        if action != kind:
            raise IllegalAction("not_allowed")
        if amount is not None:
            raise IllegalAction("bad_amount")
        if flag is not None or type(cards) is not list or any(type(c) is not int or not 0 <= c < len(self.held[i]) for c in cards) or not len(set(cards)) == len(cards) == count:
            raise IllegalAction("bad_cards")
        self.chosen[i] = list(cards)
        self.actions.append([seat, kind, None, list(cards)])
        if self.to_pass:
            self.early += 1
            return
        try:
            chosen, self.chosen = dict(sorted(self.chosen.items())), {}
            if kind == "pass":
                self._pass_on(chosen, count)
            else:
                orders = {}
                for k, mine in chosen.items():  # in the order of the seats: who was quick is nobody's business
                    rest = [n for n in range(len(self.held[k])) if n not in mine]
                    orders[k] = rest if kind == "discard" else [*mine, *rest]
                    self.held[k] = [self.held[k][n] for n in orders[k]]
                    self.log.append({"type": kind, "seat": self.seats[k]})
                self.split |= set(chosen) if kind == "split" else set()
                s.picked(orders)
            self._run()
        except Exception as e:  # PokerKit messages can contain cards
            raise RuntimeError(f"engine: {type(e).__name__}") from None

    def take_back(self, seat: int) -> None:
        """What `seat` chose at the same time as the others, before the last one has: as if they had not. Nothing has moved, so nothing else changes, and `actions` holds no trace of it."""
        i = self.seats.index(seat) if seat in self.seats else None
        if self.done or not self._choosing or i not in self.chosen:
            raise IllegalAction("not_allowed")
        del self.chosen[i], self.actions[next(n for n in reversed(range(len(self.actions))) if self.actions[n][0] == seat)]
        self.early -= 1

    def _pass_on(self, chosen, count):
        s = self.state
        to = {k: self.seats.index(self.next_to(self.seats[k])) for k in sorted(chosen)}
        gave = {k: sorted((self.held[k][c][0] for c in chosen[k]), key=CARDS.index) for k in to}
        for k, other in to.items():
            self.log.append({"type": "pass", "seat": self.seats[k], "to": self.seats[other], "count": count})
            self.held[k] = [h for n, h in enumerate(self.held[k]) if n not in chosen[k]]
            giver = next(g for g, t in to.items() if t == k)
            self.passed[k].append({"to": self.seats[other], "gave": gave[k], "from": self.seats[giver], "got": gave[giver]})
        for k, other in to.items():
            self.held[other] += [[c, False] for c in gave[k]]
        cards = {repr(c): c for k in to for c in s.hole_cards[k]}
        s.passed({k: [cards[c] for c, _ in self.held[k]] for k in to})

    # ---- what a seat may see

    def _face(self, card):
        i = self.where[card]
        return {"card": card, "deck": self.deck, "i": i, "salt": self.decks[self.deck]["salts"][i]}

    def _sorted(self, i, cards, order=CARDS.index):
        """In an order that tells nothing, but the picked cards first when they were split."""
        cut = self._cut(i)
        return sorted(cards[:cut], key=order) + sorted(cards[cut:], key=order)

    def _cards_for(self, i, viewer, show=False):
        held, shown, live = self.held[i], show or i in self.shown or i in self.opened, self.state.statuses[i]
        if self.offer and self.offer[0] == i:
            held = [*held, [self.offer[1], True]]
        if self.auction and self.auction["phase"] in ("picks", "look"):
            held = [*held, *([c, True] for c in [self._bought(i)] if c)]
        if i == viewer:
            return [self._face(c) | {"visible": shown or (up and live)} for c, up in held]
        if shown:
            # Sorted, because the order they were dealt or drawn in is not public.
            down = iter(self._sorted(i, [c for c, up in held if not up]))
            return [self._face(c if up else next(down)) for c, up in held]
        if live:
            return [self._face(c) if up else {"down": True} for c, up in held]
        return []

    def down_places(self, seat: int) -> list[int]:
        """Where in the hand of a player, folded or not, the cards lie that not everybody has seen. Says no card."""
        i = self.seats.index(seat)
        return [] if i in self.shown | self.opened else [k for k, (_, up) in enumerate(self.held[i]) if not up]

    def changes(self, seat: int) -> int:
        """Another number as soon as this hand is not the same cards any more. Only from what everybody knows: how often they drew, passed, split or threw away, and how many cards they have."""
        own = sum(e.get("seat") == seat and e.get("count", 1) > 0 for e in self.log if e["type"] in ("draw", "draw_keep", "pass", "split", "discard"))
        return own * 10 + len(self.held[self.seats.index(seat)])

    @property
    def moving(self) -> bool:
        """Are cards of everybody on their way to somebody else, or to nobody: a pass, a split, an auction?"""
        return bool(self.to_pass or self.auction and self.auction["phase"] in ("bids", "picks", "look"))

    def may_show(self, seat: int, to: int) -> bool:
        """Is the player in `seat` still in, with cards that not everybody sees, and has the one in `to` folded?"""
        i = self.seats.index(seat)
        return not self.done and self.state.statuses[i] and i not in self.shown | self.opened and self.seats.index(to) in self.folded

    def cards_shown_to(self, seat: int, to: int) -> list[dict] | None:
        """What the player in `seat` holds now, for the one in `to`, whom they chose to show it. None unless that one has folded, and once the hand is over.
        A fold of `seat` takes nothing back. In the order a shown hand has, which tells nothing about the draw."""
        if self.done or self.seats.index(to) not in self.folded:
            return None
        return self._cards_for(self.seats.index(seat), None, True)

    def opened_cards(self) -> dict[str, list[dict]]:
        """Hands that open_hands() turned up and the showdown did not, as cards shown after the hand."""
        return {str(self.seats[i]): [self._face(c) for c in self._sorted(i, [c for c, _ in self.held[i]], str)]
                for i in sorted(self.opened - self.shown)}

    def rest_of_board(self) -> list[dict]:
        """The board cards that would have come, in order, with two boards first those of the first one. SECRET until somebody asks for them. No card is burned here,
        so they are simply next in the deck. None if a draw was still to come, since that would have changed them, or if the deck ran out."""
        if not self.done:
            raise ValueError("hand not over")
        cards = self.decks[self.deck]["cards"]
        rest, boards = iter(self.left), [[] for _ in self.state.board_indices]
        missing = [street[2] for street in self.rules["streets"][self.street + 1:]]
        if len(self.left) < sum(missing) * len(boards) or any(street[3] is True for street in self.rules["streets"][self.street + 1:]):
            return []
        for n in missing:  # dealt street by street, one board after the other
            for board in boards:
                board += [self._face(cards[next(rest)]) for _ in range(n)]
        return sum(boards, [])

    def _at(self, k):
        """The place of a player's die: after the deck, and after the dice of the game itself."""
        return len(CARDS) + len(self.dice) + k

    def _die(self, k):
        return {"n": self.dice[k]["n"], "i": len(CARDS) + k, "salt": self.dice[k]["salt"]}

    def rest_of_dice(self) -> list[dict]:
        """The dice that were not thrown because the hand ended before. SECRET like rest_of_board()."""
        if not self.done:
            raise ValueError("hand not over")
        return [self._die(k) for k in range(self.thrown, len(self.dice))]

    def _pots_were(self) -> list[dict]:
        """The pots that were paid, from what everybody lost or won."""
        won, start = dict.fromkeys(self.seats, 0), dict(self.start)
        for w in self.wins:
            won[w["seat"]] += w["amount"]
        apart = dict(zip(self.seats, self.state.apart))
        put = {n: start[n] - self.state.stacks[i] - self.aside[i] + won[n] - apart[n] for i, n in enumerate(self.seats)}
        live, pots, under, more = [n for i, n in enumerate(self.seats) if i not in self.folded], [], 0, sum(apart.values())
        for level in sorted({put[n] for n in live} - (set() if more else {0})):  # bids and dice lie in the first one, also for who could put in no more than that
            pots.append({"amount": more + sum(min(x, level) - min(x, under) for x in put.values()), "seats": [n for n in live if put[n] >= level]})
            under, more = level, 0
        if self.state.short:
            cut = self.state.by_number([(p["amount"], [self.seats.index(n) for n in p["seats"]]) for p in pots])
            pots = [{"amount": amount, "seats": [self.seats[i] for i in who]} for amount, who in cut]
        return pots

    def view(self, seat: int | None) -> dict:
        s = self.state
        viewer = self.seats.index(seat) if seat in self.seats else None
        mine = {} if viewer is None else ({"passed": [dict(p) for p in self.passed[viewer]]} if self.passed[viewer] else {}) \
            | ({"passing": sorted((self.held[viewer][c][0] for c in self.chosen[viewer]), key=CARDS.index)} if viewer in self.chosen else {})
        return {
            "hand": self.id, "game": self.game, "name": self.rules["name"], **({"kind": "flip"} if self.flip else {}), "bomb": self.bomb, **({"double": True} if self.double else {}), **({"places": self.places} if self.passes else {}), "button": self.button, "turn": self.turn,
            "to_act": self.to_act, "done": self.done, "street": self.rules["streets"][self.street][0],
            "board": [self._face(c) for c in self._board()],
            **({"boards": [[self._face(c) for c in self._board(run)] for run in (1, 2)]} if self.state.board_count == 2 else {}),
            "pot": sum(w["amount"] for w in self.wins) + s.raked if self.done else s.total_pot_amount,
            **({"rake": s.raked} if self.done and s.raked else {}),
            **({"auction": self._auction_view()} if self.auction else {}),
            **({"dice": {"seals": [seal(d["salt"], len(CARDS) + k, f"d{d['n']}") for k, d in enumerate(self.dice)],
                         "thrown": [self._die(k) for k in range(self.thrown)], "out": sorted(s.out)}} if self.dice else {}),
            **({"by_dice": {"kind": self.by_dice, "limit": self.rules["limit"], "seals": [seal(d["salt"], self._at(k), f"d{d['n']}") for k, d in enumerate(self.numbers)],
                            "thrown": [{"seat": n, "n": d["n"], "i": self._at(k), "salt": d["salt"]} for k, (n, d) in enumerate(zip(self.seats, self.numbers))]}} if self.by_dice else {}),
            "pots": self._pots_were() if self.done else [{"amount": p.amount, "seats": [self.seats[i] for i in p.player_indices]}
                                                         for p in s.pots],
            "players": [{"seat": n, "stack": s.stacks[i] + self.aside[i], "bet": s.bets[i], "folded": i in self.folded,
                         "all_in": not self.done and not s.stacks[i], "shown": i in self.shown, "mucked": i in self.mucked,
                         "drew": list(self.drew[i]), **({"split": True} if i in self.split else {}),
                         **({"ready": i in self.chosen} if self._choosing and s.statuses[i] else {}), **(mine if i == viewer else {}), "cards": self._cards_for(i, viewer)}
                        for i, n in enumerate(self.seats)],
            "wins": [dict(w) for w in self.wins],
            "seals": [[seal(salt, i, card) for i, (salt, card) in enumerate(zip(d["salts"], d["cards"]))]
                      for d in self.decks[:self.deck + 1]],
            "log": [dict(e) for e in self.log],
        }
