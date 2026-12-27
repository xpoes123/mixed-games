"""The games as plain data. engine.py turns an entry into a PokerKit state."""
from dataclasses import dataclass, fields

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
# Bet "none", on a draw street: no betting. Everybody in turn draws and gets the new cards before the next one decides, and may take a
# single card face up (Hand.act).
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
    "plo": {"name": "Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
            "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddd")},
    # The same with more cards to choose from: still exactly two of your own and three of the board.
    "plo5": {"name": "5-Card Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
             "opens": ["POSITION", "POSITION"], "streets": _flop_streets("ddddd")},
    "plo6": {"name": "6-Card Pot Limit Omaha", "limit": "pot", "forced": "blinds", "hands": ["OmahaHoldemHand"],
             "opens": ["POSITION", "POSITION"], "streets": _flop_streets("dddddd")},
    # Nine board cards in a square: the corners, then the edges, then the centre. Two of your own and the three of one line. hands.LINES says where each lies.
    "tictac": {"name": "Tic Tac Tomaha", "limit": "pot", "forced": "blinds", "hands": ["LineHand"], "opens": ["POSITION", "POSITION"],
               "streets": [("preflop", "dddd", 0, False, "small"), ("corners", "", 4, False, "small"), ("edges", "", 4, False, "big"), ("centre", "", 1, False, "big")]},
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
# Drawmaha with a third part: what the best Omaha hand leaves of the five cards after the draw.
GAMES |= {key: GAMES["drawmaha"] | {"name": name, "hands": [*GAMES["drawmaha"]["hands"], side]}
          for key, name, side in (("drawmabacc", "Drawmabacc", "BaccHand"), ("drawmajack", "Drawmajack", "BlackjackHand"))}
ORDER = list(GAMES)
BOARD = {game: sum(street[2] for street in rules["streets"]) for game, rules in GAMES.items()}  # cards on a full board
# How many players one deck serves in a flop game: everyone's cards and two whole boards, for running it twice. No card is burned.
SEATS = {game: (52 - 2 * BOARD[game]) // len(rules["streets"][0][1]) for game, rules in GAMES.items() if BOARD[game]}
SEATS |= dict.fromkeys(("drawmaha", "drawmabacc", "drawmajack"), 6)  # the draw may use up the deck, then discards come back. Six leave enough of them for everyone


def can_straddle(game: str) -> bool:
    return GAMES[game]["forced"] == "blinds" and GAMES[game]["limit"] != "fixed"


ONCE = {"tictac"}  # never run twice at a table: a phone has no room for a second square
READY = ["nlhe", "plo", "plo5", "plo6", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"]  # tested. Hand refuses to start any other game; add one here when it has its own tests
