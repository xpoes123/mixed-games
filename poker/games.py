"""The games as plain data. engine.py turns an entry into a PokerKit state."""
import secrets
from dataclasses import dataclass, fields
from functools import cache

from poker import recipes as mix
from poker.hands import hand_type
from poker.recipes import PASSES, Recipe

CAP = 4  # limit games: one bet and three raises per street, heads-up too


@dataclass(frozen=True)
class Stakes:
    small_bet: int = 20  # limit games; the big bet is twice this, the blinds are half of it and all of it
    ante: int = 4  # stud games
    bring_in: int = 5
    small_blind: int = 5  # no-limit and pot-limit games
    big_blind: int = 10

    def __post_init__(self):
        if any(type(getattr(self, f.name)) is not int for f in fields(self)):
            raise ValueError("stakes must be whole chips")
        if not (self.small_bet >= 2 and self.ante >= 0 and 1 <= self.bring_in < self.small_bet
                and 1 <= self.small_blind <= self.big_blind):
            raise ValueError("stakes out of range")


# street: (name, cards dealt to each player (d = down, u = up), board cards, is there a draw first, size of the bet)
# "discard" for the draw: everybody throws one or two cards away (Game.discard), at the same time, and gets none back. "split": everybody says, also at the same time, which of their cards are for which of two hands (Game.cut).
# "pass3": everybody at the same time chooses three cards for one other player, and the cards move together when the last one has chosen (passing()). Whom: see seats_over().
# "die": no card comes. A die is thrown for the board, and 1 to 5 turns that card of it face down, out of the hand. 6, or a card that is out already: nothing happens.
# Bet "none", on a draw street: no betting. Everybody in turn draws and gets the new cards before the next one decides, and may take a
# single card face up (Hand.act).


def seats_over(places: int, players: int) -> int:
    """How far to the left everybody's cards go with `players` still in, in a hand that was dealt to pass them `places` seats over. All go equally far, so everybody gets as many as they give.
    It goes round those left without the giver: with four and `places` 3 to the right, with three of them left 1 to the left. Never 0, which would be back to the giver. The page has the same in recipes.js."""
    return (places - 1) % (players - 1) + 1


def passing(draw) -> int:
    """How many cards everybody passes on a street, from its entry for the draw. 0: none."""
    return int(draw[4:]) if type(draw) is str and draw.startswith("pass") else 0


def _flop_streets(hole):
    return [("preflop", hole, 0, False, "small"), ("flop", "", 3, False, "small"), ("turn", "", 1, False, "big"),
            ("river", "", 1, False, "big")]


_STUD = [("3rd street", "ddu", 0, False, "small"), ("4th street", "u", 0, False, "small"), ("5th street", "u", 0, False, "big"),
         ("6th street", "u", 0, False, "big"), ("7th street", "d", 0, False, "big")]
_DRAW = [("before the draw", "ddddd", 0, False, "small"), ("first draw", "", 0, True, "small"),
         ("second draw", "", 0, True, "big"), ("third draw", "", 0, True, "big")]

# hands: names of hand types in hands.py, high before low. Pots split between them when someone has each.
# opens: who acts first, on the first street and on later ones (PokerKit Opening names).
# limit: fixed, pot or no. forced: blinds or bring_in (which also means antes).
GAMES = {
    "td27": {"name": "2-7 Triple Draw", "limit": "fixed", "forced": "blinds", "hands": ["StandardLowHand"],
             "opens": ["POSITION", "POSITION"], "streets": _DRAW},
    "lhe": {"name": "Limit Hold'em", "limit": "fixed", "forced": "blinds", "hands": ["StandardHighHand"],
            "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dd")},
    "o8": {"name": "Omaha 8 or Better", "limit": "fixed", "forced": "blinds",
           "hands": ["OmahaHoldemHand", "OmahaEightOrBetterLowHand"],
           "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddd")},
    "razz": {"name": "Razz", "limit": "fixed", "forced": "bring_in", "hands": ["RegularLowHand"],
             "opens": ["HIGH_CARD", "LOW_HAND"], "streets": _STUD},
    "stud": {"name": "Seven Card Stud", "limit": "fixed", "forced": "bring_in", "hands": ["StandardHighHand"],
             "opens": ["LOW_CARD", "HIGH_HAND"], "streets": _STUD},
    "stud8": {"name": "Stud 8 or Better", "limit": "fixed", "forced": "bring_in",
              "hands": ["StandardHighHand", "EightOrBetterLowHand"],
              "opens": ["LOW_CARD", "HIGH_HAND"], "streets": _STUD},
}
# The games that are played are recipes (recipes.py), in the order of the menu.
_NAMED = mix.MIX["names"]
GAMES |= {key: mix.rules(mix.of(key)) | {"name": name} for key, name in _NAMED.items()}
CHANGED = {"pass49": 2, "sobacc": 2, "sojack": 2, "sodraw": 2, "sodrawbacc": 2}  # the number of its rules, for a game whose rules have changed: a hand stored in the middle of it cannot go on
ORDER = list(GAMES)
READY = list(_NAMED)  # those with a name that can be played. Hand takes these, and every other recipe whose parts go together
MOST_BID = 10  # big blinds


@dataclass(frozen=True)
class Game:
    """What there is to know of a game by its key, wherever it is dealt, stored or shown. `game` finds it."""
    key: str
    rules: dict
    recipe: Recipe | None  # None for the games of old that are not ready

    @property
    def board(self) -> int:
        """Cards on one full board."""
        return sum(street[2] for street in self.rules["streets"])

    @property
    def cards(self) -> int:
        """How many everybody is dealt."""
        return len(self.rules["streets"][0][1])

    @property
    def seats(self) -> int:
        """How many players one deck is enough for."""
        return mix.seats(self.recipe) if self.recipe else mix.MIX["seats"]

    @property
    def two(self) -> bool:
        """Two boards, always."""
        return self.recipe is not None and self.recipe.boards == 2

    @property
    def double(self) -> bool:
        """Can it be dealt with two boards from the first flop on, when somebody asks for it, each worth half of what the board decides?"""
        return self.recipe is not None and mix.doubles(self.recipe)

    @property
    def once(self) -> bool:
        """Never run twice: a phone has no room for a second square, and with dice the board is there already."""
        return self.two or self.recipe is not None and bool(self.recipe.side or self.recipe.dice)

    @property
    def dice(self) -> int:
        return self.recipe.dice if self.recipe else 0

    @property
    def auction(self) -> bool:
        """The last card of the deal is picked from open ones in the middle, one for each player and one more."""
        return self.recipe is not None and "auction" in self.recipe.steps

    @property
    def cut(self) -> int:
        """How many cards everybody picks for Hold'em in a split. 0: there is none."""
        return self.recipe.cut if self.recipe else 0

    @property
    def team(self) -> bool:
        """Partners who sit across from each other play one hand: poker/teams.py deals it."""
        return self.recipe is not None and self.recipe.team

    @property
    def flips(self) -> bool:
        """Is it fair without a decision? Not where people split, bid, draw or pass, for a flip leaves that to chance, and not in teams: everybody flips for themselves."""
        return not (self.team or self.cut or self.auction or self.draws or any(passing(street[3]) for street in self.rules["streets"]))

    def takes(self, players: int) -> bool:
        """Can it be dealt to so many? A game for teams not to every number up to `seats`."""
        return players <= self.seats and (not self.team or players in mix.MIX["teams"])

    @property
    def draws(self) -> bool:
        return any(street[3] is True for street in self.rules["streets"])


@cache
def _made(key: str) -> Game | None:
    recipe = mix.of(key)
    return Game(key, mix.rules(recipe), recipe) if recipe else None


_KNOWN = {key: Game(key, rules, mix.of(key)) for key, rules in GAMES.items()}


def game(key: str) -> Game:
    """By the key of a game with a name, or of any recipe. KeyError if it is none."""
    found = _KNOWN.get(key) or _made(key)
    if not found:
        raise KeyError("no such game")
    return found


def playable(key) -> bool:
    return key in _NAMED if type(key) is str and key in _KNOWN else mix.of(key) is not None


def since_teams(key: str) -> bool:
    """Is it made of something that a version from before there were teams does not know?"""
    recipe = game(key).recipe
    return recipe is not None and (recipe.team or "low" in recipe.parts or recipe.discard > 1)


def may_reshuffle(key: str, players: int, more: bool = False) -> bool:
    """Can the deck run out in a hand of this game, so that discards and folded cards are shuffled back in? `more`: with two boards, or where it may be run twice."""
    recipe = game(key).recipe
    return recipe is not None and mix.may_reshuffle(recipe, players, 2 if more else None)


# The same facts about all games with a name at once, for tests and tools. The code asks game(): it knows the others too.
BOARD = {key: game(key).board for key in GAMES}
SEATS = {key: min(game(key).seats, game(key).seats if game(key).recipe.side == 4 else (mix.MIX["deck"] - 2 * BOARD[key] - game(key).auction) // game(key).cards) for key in READY}  # with cards for two whole boards
DOUBLE, ONCE, AUCTIONS = ({key for key in READY if getattr(game(key), what)} for what in ("double", "once", "auction"))
DICE = {key: game(key).dice for key in READY if game(key).dice}
SINGLES = [key for key in READY if not game(key).team]  # everybody plays for themselves
SPLITS = {key: t for key in READY for t in map(hand_type, GAMES[key]["hands"]) if hasattr(t, "cut")}

RANDOM = "random"  # what somebody may pick in place of a game: it is drawn just before the deal
FAMILY = {"plo5": "plo", "plo6": "plo", "sobacc": "sohe", "sojack": "sohe", "sodraw": "sohe", "sodrawbacc": "sohe", "auctionplo": "auction", "auctionbacc": "auction"}  # one entry where a game is picked, as in static/families.js


START = {"nlhe": 1, "plo": 1, "drawmaha": 1, "pineapple": .5, "sohe": .5, "tictac": .5}  # what a table likes before anybody has chosen anything
TAIL, LIKED = .2, .5  # how often a random game is one of the others, and from what weight on an entry is one that people like
chance = secrets.SystemRandom()


def draw_game(games: list[str], last: str | None = None, weights: dict[str, float] | None = None) -> str:
    """One of `games`: every entry of the menu is as likely as any other, then every game in it. Not the entry of `last` while there are others.
    With `weights` (poker/taste.py) mostly the entries that people like, those with more weight more often, and else one of the others, all alike."""
    entries: dict[str, list[str]] = {}
    for game in games:
        entries.setdefault(FAMILY.get(game, game), []).append(game)
    if len(entries) > 1:
        entries.pop(FAMILY.get(last, last), None)
        if weights is not None:
            return _draw_liked(entries, weights)
        return secrets.choice(secrets.choice(list(entries.values())))
    return secrets.choice([g for g in games if g != last] or games)


def _draw_liked(entries: dict[str, list[str]], weights: dict[str, float]) -> str:
    weight = {entry: sum(weights.get(g, 0) for g in games) for entry, games in entries.items()}
    liked = [entry for entry in entries if weight[entry] >= LIKED]
    others = [entry for entry in entries if weight[entry] < LIKED]
    # A few others share less, so that none of them comes more often than what people like. And one or two that people like do not take turns all evening.
    tail = max(min(TAIL, len(others) / len(entries) / 2), 1 - .4 * len(liked))
    if others and chance.random() < tail:
        entry = chance.choice(others)
    else:  # the root: what is chosen all the time comes most often, and not every other hand
        entry = chance.choices(liked, [weight[entry] ** .5 for entry in liked])[0]
    return chance.choices(entries[entry], [weights.get(g, 0) + LIKED for g in entries[entry]])[0]


def name_of(key: str, double: bool = False, own: str | None = None) -> str:
    """`own`: what somebody called a game of their own."""
    return (own or game(key).rules["name"]) + (", double board" if double and not game(key).two else "")


def pot_limit(name: str) -> str:
    """What a game without a limit is called in a dice bomb, which has pot limit whatever the game."""
    return name.replace("No Limit", "Pot Limit").replace("no limit", "pot limit")


def can_straddle(key: str) -> bool:
    rules = game(key).rules
    return rules["forced"] == "blinds" and rules["limit"] != "fixed" and not game(key).team  # whose would it be, in a team?


def flip_streets(key: str) -> list[tuple]:
    """The streets of a flip, in which nobody decides anything: no draw, and no card to throw away either, so everyone gets only what they would keep.
    Nor a split: the first cards dealt count as those picked."""
    streets = [street for street in game(key).rules["streets"] if not street[3] or street[3] == "die"]
    thrown = game(key).recipe.discard
    return [("preflop", streets[0][1][thrown:], *streets[0][2:]), *streets[1:]]
