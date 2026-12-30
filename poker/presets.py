"""What a table starts with: which games, and what is on beside them, in the words of the `settings` message: one list, for the server's tests and for the page (GET /api/presets).
Two choices make a kind of table: "holdem_normal", "mixed_home" and so on.
A new setting must get a place here, in every preset or in LEFT: tests/test_presets.py fails until it has one."""

GAMES = {"holdem": ("Hold'em", ["nlhe"]), "plo": ("PLO", ["plo"]), "mixed": ("Mixed games", ["nlhe", "pineapple", "plo", "plo8"])}
TABLES = {"normal": "Normal", "home": "Home game"}
_HOME = ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"]  # the mixed games of a home game

# Just poker, the games in their order.
_NORMAL = {"throws": True, "sweat": True, "run_twice": "ask", "match": True,
           "choice": "off", "bomb": 0, "bomb_dice": "off", "double": False, "house": False, "ofc": "off", "side_bets": False, "build": "off", "flips": False, "openface": False, "craps": False, "roll": "off", "peel": "off", "pay_to_see": False,
           "straddle": False, "side": "off", "bounty_card": 0, "hot_streak": 0, "red_black": False}
_AT_HOME = {**_NORMAL, "flips": True, "openface": True, "roll": "ask", "peel": "big", "pay_to_see": True, "red_black": True}
# What the player with the button picks along with a game, so only where there is more than one.
_PICKED = {"choice": "hand", "bomb": 5, "bomb_dice": "both", "double": True, "house": True, "build": "host"}


def _settings(games: str, table: str) -> dict:
    if table == "normal":
        return {**_NORMAL, "games": GAMES[games][1]}
    return {**_AT_HOME, "games": _HOME, **_PICKED} if games == "mixed" else {**_AT_HOME, "games": GAMES[games][1]}


PRESETS = {f"{g}_{t}": {"games": g, "table": t, "settings": _settings(g, t)} for g in GAMES for t in TABLES}
# These have more than on and off. Whatever the host chose for them stays as long as the preset has them on as well: {key: what "off" is}
OFF = {"choice": "off", "bomb": 0, "bomb_dice": "off", "peel": "off", "ofc": "off"}
# Take money by themselves in every hand, so a preset may end them and never starts them.
PAID = {"side", "bounty_card", "hot_streak"}
# No preset touches these: amounts, time, the name, who may watch, and the details of what is on.
LEFT = {"title", "names", "stakes", "rotate_every", "draw", "even", "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "side_amount", "squids", "house_wait", "ofc_point", "ofc_jokers", "red_black_amount", "rake", "rake_cap", "credit", "watch", "cents", "buy_min", "buy_max"}
# All of it for the page.
LIST = {"games": {k: name for k, (name, _) in GAMES.items()}, "tables": TABLES, "presets": PRESETS, "off": OFF}
