"""What a table starts with: what is on, and a first list of games, in the words of the `settings` message: one list, for the server's tests and for the page (GET /api/presets).
A new setting must get a place here, in every preset or in LEFT: tests/test_presets.py fails until it has one."""
from .games import READY

_ALL = {"throws": True, "sweat": True, "run_twice": "ask", "match": True}
PRESETS = {
    "simple": {"name": "Simple", "says": "Games in order. No bombs or flips.", "settings": {**_ALL,
        "games": ["nlhe", "pineapple", "plo"], "choice": "off", "bomb": 0, "bomb_dice": "off", "double": False, "house": False, "ofc": "off", "side_bets": False, "build": "off", "flips": False, "openface": False, "craps": False, "roll": "off", "peel": "off", "pay_to_see": False, "straddle": False,
        "side": "off", "bounty_card": 0, "hot_streak": 0, "red_black": False}},
    "home": {"name": "Home game", "says": "Dealer's choice, bombs, flips, a bank.", "settings": {**_ALL,
        "games": ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"],
        "choice": "hand", "bomb": 5, "bomb_dice": "both", "double": True, "house": True, "ofc": "off", "side_bets": False, "build": "host", "flips": True, "openface": True, "craps": False, "roll": "ask", "peel": "big", "pay_to_see": True, "straddle": False,
        "side": "off", "bounty_card": 0, "hot_streak": 0, "red_black": True}},
    "all": {"name": "Everything", "says": "Straddles too, side games if you like.", "settings": {**_ALL,
        "games": list(READY), "choice": "hand", "bomb": 5, "bomb_dice": "both", "double": True, "house": True, "ofc": "off", "side_bets": True, "build": "host", "flips": True, "openface": True, "craps": False, "roll": "ask", "peel": "big", "pay_to_see": True, "straddle": True, "red_black": True}},
}
# These have more than on and off. Whatever the host chose for them stays as long as the preset has them on as well: {key: what "off" is}
OFF = {"choice": "off", "bomb": 0, "bomb_dice": "off", "peel": "off", "ofc": "off"}
# Take money by themselves in every hand, so a preset may end them and never starts them.
PAID = {"side", "bounty_card", "hot_streak"}
# No preset touches these: amounts, time, the name, who may watch, and the details of what is on.
LEFT = {"title", "names", "stakes", "rotate_every", "draw", "even", "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "side_amount", "squids", "house_wait", "ofc_point", "ofc_jokers", "red_black_amount", "rake", "rake_cap", "credit", "watch", "cents", "buy_min", "buy_max"}
