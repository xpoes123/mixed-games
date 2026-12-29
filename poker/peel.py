"""The river peel: everybody is all in, all hands lie open, one card is to come, and a player in the hand bends it up slowly for the table.
Whether it is on offer is worked out from what lies open on the table and nothing else, so an offer, or none, says nothing about the card.
The card itself stays in the deck until the hand goes on: while somebody peels it, it is only shown, and there is no result to give away."""
from collections.abc import Callable
from functools import cache
from itertools import combinations
from math import prod

from pokerkit import StandardHighHand

from poker.engine import CARDS
from poker.games import READY, game as game_of
from poker.hands import PointsHand, hand_type
from poker.odds import _low, _lows, card

BIG_POT = 60  # big blinds. The pause after a hand (table.py, _size) has its longest step here too
PAUSE = 2.2  # what static/table.js waits before the last card of an all in. The offer stands in that time, so nobody waits longer


@cache
def peels(key: str) -> bool:
    """One board of five, one river: not where the board is a square or two, where dice end the hand, where cards are split in two hands, or two people hold one hand. Nor where nobody can win it all: the most points and the fewest."""
    kind = game_of(key)
    return kind.recipe is not None and kind.recipe.board == "row" and not kind.team and not kind.cut and not {"most", "fewest"} <= set(kind.recipe.parts)


GAMES_TO_PEEL = {g for g in READY if peels(g)}  # those with a name

_PRIME = {rank.value: n for rank, n in StandardHighHand.lookup._Lookup__multipliers.items()}  # PokerKit's own table, looked up without its card objects, which take far too long here
_VALUE = {key: entry.index for key, entry in StandardHighHand.lookup._Lookup__entries.items()}  # (product of the ranks, one suit) -> the higher the better


def _some(cards) -> tuple[int, str]:
    """The product of the ranks, and the suit if there is only one."""
    return prod(_PRIME[c[0]] for c in cards), cards[0][1] if len({c[1] for c in cards}) == 1 else ""


def _best(own: list[tuple[int, str]], board: list[tuple[int, str]]) -> int:
    return max(_VALUE[p * q, bool(s) and s == t] for p, s in own for q, t in board)


def _values(types, hole: list[str], board: list[str]) -> Callable[[str], list[int]]:
    """f(river): what this hand is worth for each part, below 0 for no hand."""
    if len(hole) == 2:
        known, five = [*hole, *board], _some
        was, fours = max(_VALUE[p, bool(s)] for p, s in map(five, combinations(known, 5))), [_some(x) for x in combinations(known, 4)]
        return lambda c: [max(was, _best([(_PRIME[c[0]], c[1])], fours))]
    pairs = [(_some(x), next((t.worth([c[0] for c in hole if c not in x]) for t in types[1:] if hasattr(t, "threes") and not issubclass(t, PointsHand)), 0)) for x in combinations(hole, 2)]
    threes, twos = [_some(x) for x in combinations(board, 3)], list(combinations(board, 2))
    was = [(_best([own], threes), left) for own, left in pairs]
    points = PointsHand.worth([c[0] for c in hole])
    fixed = {t: 99 - points if t.__name__ == "FewPointsHand" else points if t is PointsHand else _VALUE[_some(hole)[0], bool(_some(hole)[1])] for t in types[1:] if issubclass(t, PointsHand) or t.__name__ == "OwnHighHand"}

    own_cards, on = [card(c) for c in hole], [card(c) for c in board]

    def f(c):
        new = [_some((*x, c)) for x in twos]
        top, left = max((max(before, _best([own], new)), rest) for (own, _), (before, rest) in zip(pairs, was))
        return [top, *((_low(own_cards, _lows([*on, card(c)])) or -1) if t.__name__ == "OmahaEightOrBetterLowHand" else fixed.get(t, left) for t in types[1:])]
    return f


def rivers(game: str, holes: list[list[str]], board: list[str], dead: list[str] = ()):
    """For each card that nobody can see: who gets each part of the pot, as sets of places in `holes`."""
    types, seen = [hand_type(t) for t in game_of(game).rules["hands"]], {*board, *dead, *(c for h in holes for c in h)}
    hands = [_values(types, h, board) for h in holes]
    for c in CARDS:
        if c in seen:
            continue
        got, parts = [f(c) for f in hands], []
        for k in range(len(types)):
            top = max(x[k] for x in got)
            parts.append(frozenset(i for i, x in enumerate(got) if x[k] == top) if top >= 0 else parts[0])  # a part nobody has a hand for goes to the first one
        yield c, tuple(parts)


def worth_it(game: str, holes: list[list[str]], board: list[str], dead: list[str] = ()) -> bool:
    """Can the river still change who gets what, and can it give one of them the whole pot?"""
    first, scoop, change = None, False, False
    for _, parts in rivers(game, holes, board, dead):
        first = first or parts
        change = change or parts != first
        scoop = scoop or len(set(parts)) == 1 and len(parts[0]) == 1
        if scoop and change:
            return True
    return False


def offered(view: dict, setting: str, big_blind: int) -> bool:
    """From the hand as somebody without a seat sees it. The biggest pot that is still played for is the one that counts, as for the outs."""
    live = {p["seat"]: [c.get("card") for c in p["cards"]] for p in view["players"] if not p["folded"]}
    pots = [p for p in view["pots"] if len(p["seats"]) > 1]
    if setting == "off" or not peels(view["game"]) or view.get("double") or view.get("kind") == "flip" or "boards" in view or len(view["board"]) != 4 \
            or not pots or len(live) < 2 or any(None in h for h in live.values()) or setting == "big" and sum(p["amount"] for p in pots) < BIG_POT * big_blind:
        return False
    return worth_it(view["game"], [live[s] for s in max(pots, key=lambda p: p["amount"])["seats"]], [c["card"] for c in view["board"]],
                    [*(c for h in live.values() for c in h), *refused(view["log"])])


def refused(log: list[dict]) -> list[str]:
    """Cards drawn face up, not kept or in a hand that may have folded since: everybody saw them, and they are out of the deck until it is shuffled again."""
    card, out = None, []
    for e in log:
        if e["type"] == "draw_open":
            card = e["card"]["card"]
        elif e["type"] == "draw_keep":
            out.append(card)
        elif e["type"] == "reshuffle":
            out = []
    return out


def place(raw: object) -> list[int] | None:
    """Where the card is bent, checked: a point on its edge, and where that point is now, in thousandths of its width and height."""
    if type(raw) is not list or len(raw) != 4 or any(type(x) is not int for x in raw):
        return None
    a, b, x, y = raw
    return raw if 0 <= a <= 1000 and 0 <= b <= 1000 and (a in (0, 1000) or b in (0, 1000)) and -850 <= x <= 1850 and -850 <= y <= 1850 else None


def _no(code: str) -> Exception:
    from poker.table import Refused  # which imports this module
    return Refused(code)


class PeelTable:
    """The part of Table that offers it. `peel`: the host's setting. `peeling`: while the last card waits, {"by": person id, None as long as nobody has taken it, "wait": seconds it was on offer}."""

    def _peel_offer(self, now: float) -> bool:
        """The last card is due. True: it waits a moment for somebody to take it."""
        from poker.table import _show_time
        view = self._hand_view(self.hand, None)
        if not self.hand.left or not offered(view, self.peel, self.stakes["big_blind"] or 2 * self.stakes["small_bet"]):
            return False
        shown = [e["type"] for e in view["log"][self.told:]]
        # What the page still has to show, and the pause it makes before a last card in any case.
        wait = _show_time(view, self.told) - .59 + (.5 if "show" in shown and "street" not in shown else 0) + PAUSE
        self.peeling, self.deadline = {"by": None, "wait": wait}, now + wait
        return True

    def _do_peel(self, p, m, now: float) -> None:
        """Whoever is still in and says so first. From here on the card is in what everybody is sent, and nothing can be decided any more."""
        if not self.hand or m.hand != self.hand_id or not self.peeling or self.peeling["by"]:
            raise _no("stale")
        if not self._in_hand(p) or not any(x["seat"] == p.seat and not x["folded"] for x in self.hand.view(None)["players"]):
            raise _no("forbidden")
        self._present(p, now)
        self.peeling = {**self.peeling, "by": p.id}
        self.deadline = now + self.clock.peel
        self._say(now, f"{p.name} peels the river")

    def _do_peel_turn(self, p, m, now: float) -> None:
        """It is turned over: the hand goes on, and only now is there a result."""
        if not self.hand or m.hand != self.hand_id or not self.may_bend(p.id, m.hand) or m.turn != (self.round_now.turn if self.round_now else None):  # late, that press must not turn the next card
            raise _no("stale")
        self._present(p, now)
        self._river(now)

    def may_bend(self, person_id: str, hand: object) -> bool:
        if r := self.round_now:  # baccarat, see house.py
            return bool(hand == r.id and r.squeezed and self.dealt[r.leader] == person_id)
        return bool(self.hand and self.peeling and self.peeling["by"] == person_id and hand == self.hand_id)

    def _river(self, now: float) -> None:
        self.hand.deal_next()
        self._record_actions(now, "table")
        self._advance(now, moved=True)

    def _peel_view(self) -> dict | None:
        from poker.table import _card, _ms
        if (r := self.round_now) and r.squeezed:
            side, n = r.squeezed
            return {"by": self.dealt[r.leader], "deadline": _ms(self.deadline), "from": _ms(self.deadline - self.clock.squeeze), "side": side, "card": r.face(r.sides[side][n])}
        if not self.hand or not self.peeling:
            return None
        by = self.peeling["by"]
        return {"by": by, "deadline": _ms(self.deadline), **({"card": _card(self.hand.next_card(), own=False)} if by else {})}
