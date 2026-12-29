"""A game is a recipe: cards, board, steps, parts of the pot, limit. The games with a name are recipes too. docs/MIX.md says how the parts go together.

What there is and what does not go is data, in one place for this file and for the page: static/recipes.js. `rules` makes of a recipe what the engine deals from.
"""
import json
from dataclasses import dataclass
from functools import cache
from itertools import chain, combinations, product
from pathlib import Path

MIX = json.loads((Path(__file__).parent / "static/recipes.js").read_text().split("/* data */", 1)[1].split("/* end */", 1)[0])
CARDS, BOARDS, STEPS, PARTS, LIMIT = (MIX[k] for k in ("cards", "board", "steps", "parts", "limit"))
LONGEST = 40  # characters of a key
PASSES = (3, 2, 1)  # how many cards everybody passes before each time that board cards come


@dataclass(frozen=True)
class Recipe:
    """Use `recipe` or `of`, which put everything in its order."""
    cards: str
    board: str = "row"
    steps: tuple[str, ...] = ()
    parts: tuple[str, ...] = ()
    limit: str = "pot"

    @property
    def count(self) -> int:
        """Cards for each player."""
        return CARDS[self.cards]["count"] // (2 if self.team else 1)

    @property
    def team(self) -> bool:
        """Two partners hold the cards of one hand between them. poker/teams.py"""
        return "team" in self.steps

    @property
    def cut(self) -> int:
        """How many of them everybody picks for Hold'em before the flop. They are the first from then on. 0: nobody splits their cards."""
        return CARDS[self.cards].get("cut", 0)

    @property
    def discard(self) -> int:
        """How many everybody throws away for good after the flop betting."""
        return CARDS[self.cards].get("discard", 0)

    @property
    def side(self) -> int:
        """Cards to a side of the square, 0 when the board is a row."""
        return BOARDS[self.board].get("side", 0)

    @property
    def deals(self) -> list[int]:
        return BOARDS[self.board]["deals"]

    @property
    def boards(self) -> int:
        return BOARDS[self.board]["boards"]

    @property
    def dice(self) -> int:
        return BOARDS[self.board].get("dice", 0)

    @property
    def halves(self) -> list[str]:
        """The parts as in wins[].half. With a low the best Omaha hand is the high one."""
        return ["high" if p == "omaha" and "low" in self.parts else PARTS[p]["half"] for p in self.parts]


def recipe(cards: str, board: str = "row", steps=(), parts=(), limit: str | None = None) -> Recipe:
    """What is left out is the usual. The parts of the cards are always in: Omaha for Omaha cards."""
    return Recipe(cards, board, tuple(s for s in STEPS if s in steps), tuple(p for p in PARTS if p in CARDS[cards]["parts"] or p in parts), limit or CARDS[cards]["limit"])


def _mix(r: Recipe) -> str:
    return "-".join(filter(None, (CARDS[r.cards]["key"], BOARDS[r.board]["key"], *(STEPS[s]["key"] for s in r.steps), *(PARTS[p]["key"] for p in r.parts),
                                  "" if r.limit == CARDS[r.cards]["limit"] else LIMIT[r.limit]["key"])))


NOW_NAMED = {"o5-draw-bid-five-bacc": "auctionbacc"}  # games that people put together before they had a name of their own: in stored tables and hand files
_NAMED = {mix: name for name, mix in MIX["named"].items()}


def key_of(r: Recipe) -> str:
    """Its one key: that of a game with a name if it is one, else its parts, like "o5-9-draw-five"."""
    return _NAMED.get(_mix(r), _mix(r))


def _ids(table, words):
    return [i for i, x in table.items() if x["key"] and x["key"] in words]


@cache
def _parse(mix: str) -> Recipe | None:
    first, *rest = mix.split("-")
    cards = next(iter(_ids(CARDS, [first])), None)
    if not cards:
        return None
    r = recipe(cards, next(iter(_ids(BOARDS, rest)), "row"), _ids(STEPS, rest), _ids(PARTS, rest), next(iter(_ids(LIMIT, rest)), None))
    return r if _mix(r) == mix else None


def of(key: str) -> Recipe | None:
    """The recipe of a key, None if it is none, or one whose parts do not go together. The parts of a game that has a name are not a key: there is one key for each recipe."""
    if type(key) is not str or len(key) > LONGEST or key in _NAMED:
        return None
    r = _parse(MIX["named"].get(key, key))
    return r if r and not against(r) else None


def seats(r: Recipe, boards: int | None = None) -> int:
    """How many players one deck is enough for. `boards`: dealt from the start, if it is not what the recipe says.

    No card is burned, so everybody's cards and the board must be there, and in an auction the card that nobody picks. When a draw uses up the deck, discards and folded
    cards are shuffled back in, but nobody gets back what they threw away in this draw: for the last one to draw as many cards as they can throw away must be outside
    the hands, their own old one included."""
    if r.team:
        return MIX["seats"]
    boards, left = boards or r.boards, MIX["deck"] - ("auction" in r.steps)
    n = (left - boards * sum(r.deals)) // r.count
    return min(n, (left - boards * r.deals[0] - (r.count - r.cut)) // r.count) if "draw" in r.steps else n


def doubles(r: Recipe) -> bool:
    """Can it also be dealt with two boards, when somebody asks for that before the hand? Only what goes with a full table."""
    return bool(BOARDS[r.board].get("double")) and not r.team and seats(r, 2) >= MIX["seats"]


def may_reshuffle(r: Recipe, players: int, boards: int | None = None) -> bool:
    """Can the deck run out, so that discards and folded cards are shuffled back in? It does when everybody throws away all they can and the board is dealt to its end."""
    return "draw" in r.steps and players * (2 * r.count - r.cut) + (boards or r.boards) * sum(r.deals) + ("auction" in r.steps) > MIX["deck"]


def against(r: Recipe, players: int | None = None) -> str | None:
    """Why these parts do not go together, or not with so many players, in one short sentence. None when they do. Without `players`: with any number."""
    has = {"cards": [r.cards], "board": [r.board], "steps": r.steps, "and": r.steps, "parts": r.parts, "with": r.parts}
    for rule in MIX["never"]:
        if all(set(any_) & set(has[k]) for k, any_ in rule["if"].items()):
            return rule["why"]
    if len(r.parts) > MIX["most_parts"]:
        return f"At most {MIX['most_parts']} parts."
    if r.team and players not in (None, *MIX["teams"]):
        return "Teams of two: this needs 4 or 6 players."
    return f"One deck is enough for {seats(r)} players." if (players or 2) > seats(r) else None


def fits(r: Recipe, players: int | None = None) -> bool:
    return against(r, players) is None


def _sets(x) -> list[tuple]:
    return list(chain.from_iterable(combinations(x, n) for n in range(len(x) + 1)))


def every() -> list[Recipe]:
    """All that go together."""
    out = {}
    for cards, board, limit in product(CARDS, BOARDS, LIMIT):
        for steps, parts in product(_sets(STEPS), _sets(PARTS)):
            r = recipe(cards, board, steps, parts, limit)
            if fits(r):
                out[r] = None
    return list(out)


# ---- what the engine deals from

_STREETS = {0: ("flop", "turn", "river"), 3: ("corners", "edges", "centre"), 4: ("corners", "sides", "middle")}
_NAMES = ("first pass", "second pass", "third pass")
_SHAPE = {0: "Omaha", 3: "Line", 4: "Line4"}


def hands(r: Recipe) -> list[str]:
    """The hand type in hands.py for each part, in the order of the parts."""
    line = "" if not r.side else _SHAPE[r.side]  # of the hand that is looked for first, for what it leaves
    rest = "Rest" if r.cut else ""
    omaha = "OmahaFourHand" if r.cards == "sohe4" and not r.side else f"{_SHAPE[r.side]}{rest}Hand" if r.side or rest else "OmahaHoldemHand"
    holdem = f"HoldemTwo{line}Hand" if r.cut else f"{line}Hand" if line else "StandardHighHand"
    own = {"omaha": omaha, "holdem": holdem, "low": "OmahaEightOrBetterLowHand", "five": f"Own{rest or 'High'}Hand", "bacc": f"{line}Bacc{rest}Hand", "jack": f"{line}Blackjack{rest}Hand",
           "most": f"Points{rest}Hand", "fewest": f"FewPoints{rest}Hand"}
    return [own[p] for p in r.parts]


def streets(r: Recipe) -> list[tuple]:
    """See games.py for what a street says. The order: deal, auction, bets, split, first pass, board, bets, discard or draw, second pass, board, bets, third pass, board, bets.
    Who bets for a team is no part of it: poker/teams.py."""
    out = [("preflop", "d" * r.count, 0, False, "small")]
    if r.cut:
        out.append(("split", "", 0, "split", "none"))
    for n, (name, cards) in enumerate(zip(_STREETS[r.side], r.deals)):
        if n == 1 and r.discard:
            out.append(("discard", "", 0, "discard", "none"))
        if n == 1 and "draw" in r.steps:
            out.append(("draw", "", 0, True, "none"))
        if "pass" in r.steps:
            out.append((_NAMES[n], "", 0, f"pass{PASSES[n]}", "none"))
        out.append((name, "", cards, False if cards else "die", "big" if n else "small"))
    return out


@cache
def rules(r: Recipe) -> dict:
    """What an entry of games.GAMES holds, but for the name, which here says the parts."""
    return {"name": title(r), "limit": r.limit, "forced": "blinds", "hands": hands(r), "opens": ["POSITION", "POSITION"], "streets": streets(r)}


def title(r: Recipe) -> str:
    """For a recipe that nobody has named: "5-card Omaha, draw, five in hand"."""
    c, usual = CARDS[r.cards], CARDS[r.cards]["parts"]
    more = [*([BOARDS[r.board]["name"]] if r.board != "row" else []), *(STEPS[s]["name"] for s in r.steps), *(PARTS[p]["name"] for p in r.parts if p not in usual),
            *([LIMIT[r.limit]["name"]] if r.limit != c["limit"] else [])]
    return ", ".join([c["name"], *(x[0].lower() + x[1:] for x in more)])
