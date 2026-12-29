"""A game for teams: partners who sit across from each other play one hand between them.

One team is one seat of an ordinary `Hand`, with four cards: the first two belong to one partner, the others to the other. That seat counts in the chips of ONE partner:
its stack is that of the shorter one, and what it bets, posts, wins or gets back, each of the two does. So a team's chips are twice what the engine says, pot limit is
right as it is, and no chip is ever odd between partners. What the richer one has beyond that stays beside the hand.
Everything outside sees people: this class says for each of them what the table, the hand files and the bots ask of a `Hand`. docs/SPEC.md, "Teams".
"""
from dataclasses import asdict, replace

from poker.engine import CARDS, Hand, IllegalAction
from poker.games import Stakes, game as game_of, name_of, playable
from poker.recipes import key_of

_SAME = ("id", "bomb", "stakes", "waiting", "done", "street", "runs", "ask_runs")  # what is the same for a team and for the people in it


def order_of(seats: list[int], button: int) -> list[int]:
    """Left of the button first, the button last."""
    return sorted(seats, key=lambda s: (s <= button, s))


def teams_of(seats: list[int], button: int) -> list[tuple[int, int]]:
    """Partners sit across from each other, in the order in which the teams act: so the button's team is the last. The first of each decides first."""
    ring = order_of(seats, button)
    return list(zip(ring[:len(ring) // 2], ring[len(ring) // 2:]))


def _half(rake):
    """What the rake is for the chips of one partner: together no more than the cap."""
    return rake and (None if rake[1] == 1 else (rake[0], rake[1] // 2))


class TeamHand:
    flip = by_dice = auction = None
    double = straddle = last_call = passes = False
    places = 1
    numbers = dice = ()
    to_pass = ()

    @classmethod
    def new(cls, hand_id: str, game: str, seats: list[tuple[int, int]], button: int, stakes: Stakes, ask_runs: bool = False, flip: None = None, bomb: int | None = None,
            straddle: bool = False, double: bool = False, rake: tuple[float, int] | None = None, name: str | None = None, hold: bool = False, by_dice: None = None) -> "TeamHand":
        """As Hand.new. There are no flips, straddles, double boards or dice bombs here, and no river to peel (`hold`)."""
        if flip or straddle or double or by_dice:
            raise ValueError("not for teams")
        one, stacks = cls._one(game, seats, button)
        return cls(Hand.new(hand_id, one, stacks, len(stacks) - 1, stakes, ask_runs, None, bomb, rake=_half(rake)), game, seats, button, rake, name)

    @classmethod
    def load(cls, d: dict) -> "TeamHand":
        one, stacks = cls._one(d["game"], d["seats"], d["button"])
        rake = _half(d.get("rake"))
        inner = {**{k: v for k, v in d.items() if k not in ("rake", "name")}, "game": one, "seats": stacks, "button": len(stacks) - 1, "actions": [], **({"rake": rake} if rake else {})}
        hand = cls(Hand.load(inner), d["game"], d["seats"], d["button"], d.get("rake"), d.get("name"))
        for seat, action, amount, cards in d["actions"]:
            if action == "runs":
                hand.choose_runs(amount)
            elif action == "deal":
                hand.deal_next()
            elif action == "away":
                hand.stand_in(seat)
            else:
                hand.act(seat, action, amount, cards)
        return hand

    @staticmethod
    def _one(game: str, seats, button: int) -> tuple[str, list[tuple[int, int]]]:
        """The game that a team plays as one, and its seats."""
        kind, stacks = game_of(game), dict(map(tuple, seats))
        if not kind.team or not kind.takes(len(stacks)) or len(stacks) != len(seats) or button not in stacks:
            raise ValueError("bad seats")
        return key_of(replace(kind.recipe, steps=())), [(i, min(stacks[a], stacks[b])) for i, (a, b) in enumerate(teams_of(list(stacks), button))]

    def __init__(self, one: Hand, game: str, seats, button: int, rake, name: str | None):
        """Use new() or load()."""
        self.one, self.game, self.kind, self.button, self.name = one, game, game_of(game), button, name
        self.start, self.rake = [tuple(s) for s in seats], tuple(rake) if rake else None
        stacks = dict(self.start)
        self.teams = teams_of(list(stacks), button)
        self.seats = order_of(list(stacks), button)
        self.aside = {seat: stacks[seat] - min(stacks[a], stacks[b]) for a, b in self.teams for seat in (a, b)}
        self.rules = self.kind.rules | {"name": name_of(game, False, name)}
        self.away = set()  # those whose partner decides for them until the hand is over
        self.actions, self.log, self.read = [], [], 0
        self._tell()

    def __getattr__(self, name):
        if name in _SAME:
            return getattr(self.one, name)
        raise AttributeError(name)

    # ---- who decides

    def partner(self, seat: int) -> int:
        return next(b if a == seat else a for a, b in self.teams if seat in (a, b))

    def _decides(self, team: int) -> int:
        """One of them on the first street and the turn, the other on the flop and the river. If that one is away, the partner."""
        first, other = self.teams[team][:: -1 if self.one.street % 2 else 1]
        return other if first in self.away and other not in self.away else first

    def stand_in(self, seat: int) -> bool:
        """The one in `seat` is not there: from here on their partner decides. False when that one is away too, and nothing changes."""
        if self.done or seat in self.away or self.partner(seat) in self.away:
            return False
        self.away.add(seat)
        self.actions.append([seat, "away", None, None])
        return True

    @property
    def to_act(self) -> int | None:
        return None if self.one.to_act is None else self._decides(self.one.to_act)

    @property
    def turn(self) -> int:
        return self.one.turn + len(self.away)

    # ---- what the table does

    def act(self, seat: int, action: str, amount: int | None = None, cards: list[int] | None = None, flag: bool | None = None) -> None:
        if self.done:
            raise IllegalAction("hand_over")
        if seat is None or seat != self.to_act:
            raise IllegalAction("not_your_turn")
        team = self.one.to_act
        bet = self.one.state.bets[team]
        self.one.act(team, action, amount, cards, flag)
        self.actions.append([seat, action, amount, None])
        self._tell(seat, bet)

    def choose_runs(self, count: int) -> None:
        self.one.choose_runs(count)
        self.actions.append([None, "runs", count, None])
        self._tell()

    def deal_next(self) -> None:
        self.one.deal_next()
        self.actions.append([None, "deal", None, None])
        self._tell()

    def legal(self, seat: int | None = None) -> dict:
        """Amounts are what each of the two puts in."""
        return self.one.legal()

    def _tell(self, by: int | None = None, bet: int = 0) -> None:
        """The new lines of the log, for people. "join": the partner of who has just called or bet puts in the same, `amount` more chips."""
        for e in self.one.log[self.read:]:
            if "seat" not in e:
                self.log.append(e)
                continue
            kind, team = e["type"], self.teams[e["seat"]]
            if kind in ("fold", "check", "call", "bet", "raise"):
                self.log.append({**e, "seat": by})
                if kind == "fold":
                    self.log.append({**e, "seat": self.partner(by)})
                elif kind != "check":
                    self.log.append({"type": "join", "seat": self.partner(by), "amount": e["amount"] - (0 if kind == "call" else bet)})
            else:  # antes, blinds, hands shown or not, what is won: both do it
                self.log += [{**e, "seat": seat} for seat in team]
        self.read = len(self.one.log)

    # ---- what the table asks

    def stacks(self) -> dict[int, int]:
        return {seat: stack + self.aside[seat] for i, stack in self.one.stacks().items() for seat in self.teams[i]}

    @property
    def wins(self) -> list[dict]:
        return [{**w, "seat": seat} for w in self.one.wins for seat in self.teams[w["seat"]]]

    @property
    def raked(self) -> int:
        return 2 * self.one.raked

    def may_show(self, seat: int, to: int) -> bool:
        """Nobody who has folded is shown a hand: it is half of somebody else's, who has not seen it."""
        return False

    def cards_shown_to(self, seat: int, to: int) -> None:
        return None

    def opened_cards(self) -> dict:
        return {}

    def rest_of_board(self) -> list[dict]:
        return self.one.rest_of_board()

    def rest_of_dice(self) -> list[dict]:
        return []

    def _cards_for(self, seat: int, team: int, viewer: int | None) -> list[dict]:
        """Never the partner's before the showdown: to `viewer` they are as closed as anybody's."""
        one, first = self.one, 2 * self.teams[team].index(seat)
        cards, shown = [c for c, _ in one.held[team][first:first + 2]], team in one.shown
        if seat == viewer:
            return [one._face(c) | {"visible": shown} for c in cards]
        if shown:
            return [one._face(c) for c in sorted(cards, key=CARDS.index)]
        return [{"down": True} for _ in cards] if one.state.statuses[team] else []

    def view(self, seat: int | None) -> dict:
        v = self.one.view(None)
        people = {p: {**line, "seat": p, "stack": line["stack"] + self.aside[p], "partner": self.partner(p), "decides": not self.done and p == self._decides(i), "cards": self._cards_for(p, i, seat)}
                  for i, line in enumerate(v["players"]) for p in self.teams[i]}
        return {**v, "game": self.game, "name": self.rules["name"], "button": self.button, "turn": self.turn, "to_act": self.to_act, "pot": 2 * v["pot"], **({"rake": self.raked} if "rake" in v else {}),
                "pots": [{"amount": 2 * p["amount"], "seats": [s for i in p["seats"] for s in self.teams[i]]} for p in v["pots"]],
                "players": [people[s] for s in self.seats], "wins": self.wins, "log": [dict(e) for e in self.log]}

    def dump(self) -> dict:
        """SECRET. A version that knows no teams refuses the game, and all bets go back."""
        one = self.one.dump()
        return {**{k: v for k, v in one.items() if k != "rake"}, "game": self.game, "seats": [list(s) for s in self.start], "button": self.button, "stakes": asdict(self.stakes),
                **({"rake": list(self.rake)} if self.rake else {}), **({"name": self.name} if self.name else {}), "actions": [list(a) for a in self.actions]}


def hand_class(game: str):
    """What deals this game, and loads a hand of it."""
    return TeamHand if playable(game) and game_of(game).team else Hand
