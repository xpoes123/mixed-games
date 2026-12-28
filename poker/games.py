"""The games as plain data. engine.py turns an entry into a PokerKit state."""
import secrets
from dataclasses import dataclass, fields

from poker.hands import hand_type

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
# "discard" for the draw: everybody in turn throws one card away and gets none back. "split": everybody in turn says which of their cards are for which of two hands (SPLITS).
# "pass3": everybody at the same time chooses three cards for the next player to the left who is still in, and the cards move together when the last one has chosen (passing()).
# "die": no card comes. A die is thrown for the board, and 1 to 5 turns that card of it face down, out of the hand. 6, or a card that is out already: nothing happens.
# Bet "none", on a draw street: no betting. Everybody in turn draws and gets the new cards before the next one decides, and may take a
# single card face up (Hand.act).
PASSES = (3, 2, 1)  # Omaha 49 Pass: how many cards go to the left before the flop, before the turn and before the river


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
    "nlhe": {"name": "No Limit Hold'em", "limit": "no", "forced": "blinds", "hands": ["StandardHighHand"],
             "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dd")},
    # Hold'em with a third card, thrown away after the flop betting.
    "pineapple": {"name": "Crazy Pineapple", "limit": "no", "forced": "blinds", "hands": ["StandardHighHand"], "opens": ["POSITION", "POSITION"],
                  "streets": [*_flop_streets("ddd")[:2], ("discard", "", 0, "discard", "none"), *_flop_streets("")[2:]]},
    "plo": {"name": "Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
            "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddd")},
    # Omaha with more cards to choose from: still exactly two of your own and three of the board.
    "plo5": {"name": "5-Card Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
             "opens": ["POSITION", "POSITION"], "streets": _flop_streets("ddddd")},
    "plo6": {"name": "6-Card Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
             "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddddd")},
    # Nine board cards in a square: the corners, then the edges, then the centre. Two of your own and the three of one line. hands.LINES says where each lies.
    "tictac": {"name": "Tic Tac Tomaha", "limit": "pot", "forced": "blinds", "hands": ["LineHand"], "opens": ["POSITION", "POSITION"],
               "streets": [("preflop", "dddd", 0, False, "small"), ("corners", "", 4, False, "small"), ("edges", "", 4, False, "big"), ("centre", "", 1, False, "big")]},
    # Sixteen board cards, four by four: the corners, the eight along the edges, the four in the middle. Two of your own and three in a row, see hands.LINES4.
    "tesseract": {"name": "Tic Tac Tesseract", "limit": "pot", "forced": "blinds", "hands": ["Line4Hand"], "opens": ["POSITION", "POSITION"],
                  "streets": [("preflop", "dddd", 0, False, "small"), ("corners", "", 4, False, "small"), ("sides", "", 8, False, "big"), ("middle", "", 4, False, "big")]},
    # Two hands at once: everybody splits six cards in two for Hold'em and four for Omaha before the flop, and each is worth half the pot.
    "sohe": {"name": "Simultaneous Omaha Hold'em", "limit": "pot", "forced": "blinds", "hands": ["OmahaFourHand", "HoldemTwoHand"], "opens": ["POSITION", "POSITION"],
             "streets": [_flop_streets("dddddd")[0], ("split", "", 0, "split", "none"), *_flop_streets("")[1:]]},
    # Auction: everybody is dealt all cards but one. The last one they pick from open cards in the middle, who bids most first. Then a hand like any other.
    "auction": {"name": "Auction Hold'em", "limit": "no", "forced": "blinds", "hands": ["StandardHighHand"], "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dd")},
    "auctionplo": {"name": "Auction Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"], "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddd")},
    # Omaha with the whole board at once. Before each of the last two rounds of betting a die may take a card of it away, so three to five are left.
    "crayfish": {"name": "Crayfish", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"], "opens": ["POSITION", "POSITION"],
                 "streets": [_flop_streets("dddd")[0], ("flop", "", 5, False, "small"), ("turn", "", 0, "die", "big"), ("river", "", 0, "die", "big")]},
    # Split pots, a part for each entry of `hands`: half for the best Omaha hand, half for the five cards you hold after the draw (also called Sviten Special), or for
    # what the three cards are worth that your best Omaha hand does not use.
    "drawmaha": {"name": "Drawmaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand", "OwnHighHand"],
                 "opens": ["POSITION", "POSITION"],
                 "streets": [*_flop_streets("ddddd")[:2], ("draw", "", 0, True, "none"), *_flop_streets("")[2:]]},
    "omahabac": {"name": "Omahabac", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand", "BaccHand"],
                 "opens": ["POSITION", "POSITION"], "streets": _flop_streets("ddddd")},
    "omahajack": {"name": "Omahajack", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand", "BlackjackHand"],
                  "opens": ["POSITION", "POSITION"], "streets": _flop_streets("ddddd")},
}
# Drawmaha with another half for the five cards: what they add up to. A line for each way to count them.
GAMES |= {key: GAMES["drawmaha"] | {"name": name, "hands": ["OmahaHoldemHand", points]}
          for key, name, points in (("drawmaha49", "Drawmaha 49", "PointsHand"),)}
# Drawmaha with a third part: what the best Omaha hand leaves of the five cards after the draw.
GAMES |= {key: GAMES["drawmaha"] | {"name": name, "hands": [*GAMES["drawmaha"]["hands"], side]}
          for key, name, side in (("drawmabacc", "Drawmabacc", "BaccHand"), ("drawmajack", "Drawmajack", "BlackjackHand"))}
# And the same on the square of Tic Tac Tomaha: the draw comes after the corners.
GAMES["tictacbacc"] = {**GAMES["drawmabacc"], "name": "Tic Tac Drawmabacc", "hands": ["LineHand", "OwnHighHand", "LineBaccHand"],
                       "streets": [GAMES["drawmaha"]["streets"][0], GAMES["tictac"]["streets"][1], GAMES["drawmaha"]["streets"][2], *GAMES["tictac"]["streets"][2:]]}
# SOHE with seven cards: two for Hold'em, and the other five are a whole hand of another game, with its parts and its draw. FIVES says which game.
FIVES = {"sobacc": "omahabac", "sojack": "omahajack", "sodraw": "drawmaha", "sodrawbacc": "drawmabacc"}
_REST = {"OmahaHoldemHand": "OmahaRestHand", "OwnHighHand": "OwnRestHand", "BaccHand": "BaccRestHand", "BlackjackHand": "BlackjackRestHand"}  # the same hands without the first two cards
GAMES |= {key: GAMES[five] | {"name": f"SOHE {GAMES[five]['name']}", "hands": ["OmahaRestHand", "HoldemTwoHand", *(_REST[h] for h in GAMES[five]["hands"][1:])],
                              "streets": [*GAMES["sohe"]["streets"][:2], *GAMES[five]["streets"][1:]]}
          for key, five in FIVES.items()}
for _key in FIVES:
    GAMES[_key]["streets"][0] = _flop_streets("ddddddd")[0]
# Five cards for Omaha, for the most points and for the fewest, a third of the pot each, and no draw: cards go to the left instead, as in Anaconda. After each round of betting come first the passes, then the next board cards.
_NAMES = ("first pass", "second pass", "third pass")
GAMES["pass49"] = {"name": "Omaha 49 Pass", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand", "PointsHand", "FewPointsHand"], "opens": ["POSITION", "POSITION"],
                   "streets": [_flop_streets("ddddd")[0], *(s for n, name, street in zip(PASSES, _NAMES, _flop_streets("")[1:]) for s in ((name, "", 0, f"pass{n}", "none"), street))]}
CHANGED = {"pass49": 2, "sobacc": 2, "sojack": 2, "sodraw": 2, "sodrawbacc": 2}  # the number of its rules, for a game whose rules have changed: a hand stored in the middle of it cannot go on
ORDER = list(GAMES)
# Games in which everybody splits their cards: the hand type for the cards that are picked. Its `cut` is how many.
AUCTIONS = {"auction", "auctionplo"}  # the last card of the first deal is picked from open ones in the middle, one for each player and one more
MOST_BID = 10  # big blinds
DICE = {game: n for game, rules in GAMES.items() if (n := sum(street[3] == "die" for street in rules["streets"]))}  # how many dice are thrown for the board
SPLITS = {game: t for game, rules in GAMES.items() for t in map(hand_type, rules["hands"]) if hasattr(t, "cut")}
BOARD = {game: sum(street[2] for street in rules["streets"]) for game, rules in GAMES.items()}  # cards on a full board
# How many players one deck serves in a flop game: everyone's cards and two whole boards, for running it twice. No card is burned.
SEATS = {game: (52 - 2 * BOARD[game]) // len(rules["streets"][0][1]) for game, rules in GAMES.items() if BOARD[game]}
SEATS |= dict.fromkeys(("drawmaha", "drawmaha49", "drawmabacc", "drawmajack", "tictacbacc", "sodraw", "sodrawbacc"), 6)  # the draw may use up the deck, then discards come back. Six leave enough of them for everyone
SEATS["tesseract"] = 9  # one board: a second one of sixteen cards would not leave enough, and it is never run twice
ONCE = {"tictac", "tesseract", "tictacbacc", "crayfish"}  # never run twice at a table: a phone has no room for a second square. In Crayfish the board is there already and only two dice are to come
# Can be dealt with two boards from the first flop on, each worth half of what the board decides. A deck for SEATS players has them. Then it is not run twice.
# Not sodraw and sodrawbacc: six players hold 42, so with two flops only four cards are left that the last one to draw five did not throw away.
DOUBLE = {"crayfish", "auction", "auctionplo", "nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "sojack", "tictac", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "pass49"}
READY = ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "auction", "auctionplo", "crayfish", "tictac", "tesseract", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "pass49"]  # tested. Hand refuses to start any other game; add one here when it has its own tests

DRAWN = 5  # so many cards at most somebody gets in the one draw of these games


def may_reshuffle(game: str, players: int, more: bool = False) -> bool:
    """Can the deck run out in a hand of this game, so that discards and folded cards are shuffled back in? It does when everybody throws all five away and the
    board is dealt to its end. `more`: with two boards, or where it may be run twice. static/families.js has the same as numbers of players."""
    if not any(street[3] is True for street in GAMES[game]["streets"]):
        return False
    return players * (len(GAMES[game]["streets"][0][1]) + DRAWN) + BOARD[game] * (1 + more) > 52


RANDOM = "random"  # what somebody may pick in place of a game: it is drawn just before the deal
FAMILY = {"plo5": "plo", "plo6": "plo", "sobacc": "sohe", "sojack": "sohe", "sodraw": "sohe", "sodrawbacc": "sohe", "auctionplo": "auction"}  # one entry where a game is picked, as in static/families.js


def draw_game(games: list[str], last: str | None = None) -> str:
    """One of `games`: every entry of the menu is as likely as any other, then every game in it. Not the entry of `last` while there are others."""
    entries: dict[str, list[str]] = {}
    for game in games:
        entries.setdefault(FAMILY.get(game, game), []).append(game)
    if len(entries) > 1:
        entries.pop(FAMILY.get(last, last), None)
        return secrets.choice(secrets.choice(list(entries.values())))
    return secrets.choice([g for g in games if g != last] or games)


def name_of(game: str, double: bool = False) -> str:
    return GAMES[game]["name"] + (", double board" if double else "")


def can_straddle(game: str) -> bool:
    return GAMES[game]["forced"] == "blinds" and GAMES[game]["limit"] != "fixed"


def flip_streets(game):
    """The streets of a flip, in which nobody decides anything: no draw, and no card to throw away either, so everyone gets only what they would keep.
    Nor a split: the first cards dealt count as those picked."""
    streets = [street for street in GAMES[game]["streets"] if not street[3] or street[3] == "die"]
    return [("preflop", "dd", *streets[0][2:]), *streets[1:]] if game == "pineapple" else streets
