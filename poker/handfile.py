"""The JSON hand format, versions 1 to 25: docs/HANDS.md.

Reads and checks files, and writes them from an engine hand. The first part does the same checks, in the same order and with the
same messages, as poker/static/handfile.js; change both together. The last part replays the hand through PokerKit.

    python -m poker.handfile check FILE
    python -m poker.handfile phh FILE
"""
import json
import re
import sys
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path

from pokerkit import Automation, Card, Deck, HandHistory, Mode, Opening, Street
from pokerkit import state as ops

from poker.engine import AUTOMATIONS, LIMITS as STRUCTURES, NUMBERS, Hand, _State, cut_pots, paid, rake_shares
from poker.games import CAP, GAMES as ENGINE_GAMES, flip_streets, game as game_of, name_of, pot_limit, playable, seats_over
from poker.recipes import LONGEST, NOW_NAMED
from poker.hands import describe, halves, hand_type

VERSION = 1  # what is written, unless the hand needs a newer word. 2: a board run twice. 3: draws in turn, open cards, HANDS_3. 4: bomb pots. 5: three parts. 6: HANDS_6. 7: discard. 8: cents. 9: straddles. 10: split. 11: two boards all along. 12: HANDS_12. 13: HANDS_13. 14: HANDS_14. 15: not used any more. 16: pass. 17: rake. 18: an auction. 19: a die. 20: HANDS_20, four parts. 21: HANDS_21. 23: dice bombs. 24: places. 25: teams
VERSIONS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25)
LIMITS = {"bytes": 8388608, "hands": 2000, "actions": 500, "seats": 10, "chips": 10**12, "name": 40}

# Hand type names in a file -> PokerKit classes.
HANDS = {"high": "StandardHighHand", "omaha_high": "OmahaHoldemHand", "low8": "EightOrBetterLowHand",
         "omaha_low8": "OmahaEightOrBetterLowHand", "low_a5": "RegularLowHand", "low27": "StandardLowHand", "badugi": "BadugiHand"}
HANDS_3 = {"own_high": "OwnHighHand", "bacc_left": "BaccHand", "blackjack_left": "BlackjackHand"}  # new in version 3
HANDS_6 = {"line_high": "LineHand"}  # new in version 6
HANDS_10 = {"omaha_four": "OmahaFourHand", "holdem_two": "HoldemTwoHand"}  # new in version 10
HANDS_12 = {"line_bacc": "LineBaccHand"}  # new in version 12: bacc_left takes any three of the board
HANDS_13 = {"own_points": "PointsHand"}  # new in version 13
HANDS_14 = {"line4_high": "Line4Hand"}  # new in version 14
HANDS_20 = {"omaha_rest": "OmahaRestHand", "own_rest": "OwnRestHand", "bacc_rest": "BaccRestHand", "blackjack_rest": "BlackjackRestHand"}  # new in version 20
HANDS_21 = {"own_few": "FewPointsHand"}  # new in version 21
HANDS_22 = {"line_rest": "LineRestHand", "line4_rest": "Line4RestHand", "holdem_two_line": "HoldemTwoLineHand", "holdem_two_line4": "HoldemTwoLine4Hand",
            "line_blackjack": "LineBlackjackHand", "line4_bacc": "Line4BaccHand", "line4_blackjack": "Line4BlackjackHand",
            "line_bacc_rest": "LineBaccRestHand", "line_blackjack_rest": "LineBlackjackRestHand", "line4_bacc_rest": "Line4BaccRestHand", "line4_blackjack_rest": "Line4BlackjackRestHand",
            "points_rest": "PointsRestHand", "few_rest": "FewPointsRestHand"}  # new in version 22: the other ways to put the same parts together
ALL = [(2, HANDS), (3, HANDS_3), (6, HANDS_6), (10, HANDS_10), (12, HANDS_12), (13, HANDS_13), (14, HANDS_14), (20, HANDS_20), (21, HANDS_21), (22, HANDS_22)]
TYPES = HANDS | HANDS_3 | HANDS_6 | HANDS_10 | HANDS_12 | HANDS_13 | HANDS_14 | HANDS_20 | HANDS_21 | HANDS_22
# `draw` of a street on which nobody gets new cards, the action it asks for: how many cards that names, and since which version. A split names
# as many as go to the hand type with a `cut`.
PICKS = {"discard": (0, 7), "split": (2, 10), "pass": (0, 16)}  # for a pass the street says it: "pass3". After a discard two cards are left: _thrown
PASS = re.compile("pass[1-6]")
HALVES = ["high", "low", "omaha", "draw", "bacc", "blackjack", "holdem", "points", "few"]  # the first two are all that versions 1 and 2 know
OPENS = ["position", "low_card", "high_card", "high_hand", "low_hand"]
STAKES = ["ante", "small_blind", "big_blind", "bring_in", "small_bet", "big_bet"]
DECISIONS = ["fold", "check", "call", "bet", "raise", "complete", "bring_in", "draw", "draw_keep", *PICKS]
FIELDS = {
    "ante": ["seat", "amount"], "blind": ["seat", "amount"], "straddle": ["seat", "amount"], "bring_in": ["seat", "amount"], "street": ["name"],
    "deal": ["seat", "down", "up"], "board": ["cards"], "fold": ["seat"], "check": ["seat"], "call": ["seat", "amount"],
    "bet": ["seat", "amount"], "raise": ["seat", "amount"], "complete": ["seat", "amount"], "draw": ["seat", "cards"], "draw_keep": ["seat", "keep"], "discard": ["seat", "cards"], "split": ["seat", "cards"], "pass": ["seat", "cards"],
    "reshuffle": [], "run_twice": [], "return": ["seat", "amount"], "show": ["seat", "cards"], "muck": ["seat"],
    "win": ["pot", "half", "seat", "amount", "hand"], "rake": ["amount"], "gap": ["board", "hands", "wins"],
    "auction": ["lots"], "bid": ["seat", "amount"], "take": ["seat", "cards"], "die": ["n"],
}


def _streets(rows):
    return [{"name": name, "deal": deal, "board": board, "draw": draw, "bet": bet} for name, deal, board, draw, bet in rows]


def rules_of(key: str, name: str | None = None) -> dict:
    """What a file says of a game, for every game that can be dealt."""
    kind = game_of(key)
    g = kind.rules
    return {"key": key, "name": name or g["name"], "limit": g["limit"], "cap": CAP if g["limit"] == "fixed" else None,
            "forced": g["forced"], "hands": [next(k for k, v in TYPES.items() if v == h) for h in g["hands"]],
            "opens": [o.lower() for o in g["opens"]],
            "streets": _streets(g["streets"]), **({"lots": 1} if kind.auction else {}), **({"boards": 2} if kind.two else {}), **({"team": 2} if kind.team else {})}


GAMES = {key: rules_of(key) for key in ENGINE_GAMES}
SEVEN = ("sobacc", "sojack", "sodraw", "sodrawbacc")  # SOHE with seven cards
OLD = {"pass49": {**GAMES["pass49"], "hands": ["omaha_high", "own_points"]}}  # before version 21: half for Omaha, half for the most points


class HandError(ValueError):
    """`action` is 1 for the first action, None when it is not about one."""

    def __init__(self, message: str, action: int | None = None):
        super().__init__(message)
        self.message, self.action = message, action

    def __str__(self):
        return self.message if self.action is None else f"action {self.action}: {self.message}"


def fail(message):
    raise HandError(message)


# ---- shape

def _fields(o, path, required, optional=()):
    if type(o) is not dict:
        fail(f"{path}: must be an object")
    if any(k not in required and k not in optional for k in o):
        fail(f"{path}: unknown field")
    for k in required:
        if k not in o:
            fail(f"{path}: {k} is missing")
    return o


def _int(x, path, low, high):
    if type(x) is not int or not low <= x <= high:
        fail(f"{path}: must be a whole number from {low} to {high}")
    return x


def _list(x, path, low, high):
    if type(x) is not list or not low <= len(x) <= high:
        fail(f"{path}: must be a list of {low} to {high}")
    return x


def _one_of(x, path, options):
    if type(x) is not str or x not in options:
        fail(f"{path}: must be one of {', '.join(options)}")
    return x


def _bool(x, path):
    if type(x) is not bool:
        fail(f"{path}: must be true or false")
    return x


# Control characters, line separators, bidi overrides, byte order mark and lone surrogates.
BAD_TEXT = re.compile("[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f\ufeff\ud800-\udfff]")
CARD = re.compile("[2-9TJQKA][cdhs]")


def _text(x, path, longest):
    if type(x) is not str or not 1 <= len(x) <= longest or BAD_TEXT.search(x):
        fail(f"{path}: must be plain text of 1 to {longest} characters")
    return x


def _match(x, path, pattern, what):
    return x if type(x) is str and re.fullmatch(pattern, x) else fail(f"{path}: {what}")


def _cards(x, path, low, high, unknown):
    for c in _list(x, path, low, high):
        if type(c) is not str or not (CARD.fullmatch(c) or unknown and c == "??"):
            fail(f'{path}: a card is like "Td"' + (', or "??" when unknown' if unknown else ""))
    return list(x)


def _pick(draw):
    """The action that a street without new cards asks for, None on any other street."""
    return None if type(draw) is not str else "pass" if PASS.fullmatch(draw) else draw if draw in PICKS and draw != "pass" else None


def _draw(x, path, v):
    return x if _pick(x) and v >= PICKS[_pick(x)][1] or x == "die" and v > 18 else _bool(x, path)


def _types(g):
    return [hand_type(TYPES[h]) for h in g["hands"]]


def _cut(g):
    """How many cards a split picks. They are the first of the hand from then on. 0 in a game without."""
    return next((t.cut for t in _types(g) if hasattr(t, "cut")), 0)


def _new_words(g):
    """Does this game need version 3?"""
    return any(h in HANDS_3 for h in g["hands"]) or any(s["bet"] == "none" for s in g["streets"])


def _thrown(g):
    """How many cards everybody throws away for good: one, or two of four from version 25."""
    return 2 if len(g["streets"][0]["deal"]) == 4 else 1


def _picks(g):
    """The version it needs for a street on which players throw a card away for good, split their cards or pass some on, or for one with a die. 0 without one."""
    return max(19 if s["draw"] == "die" else 25 if s["draw"] == "discard" and _thrown(g) > 1 else PICKS[_pick(s["draw"])][1] if _pick(s["draw"]) else 0 for s in g["streets"])


def _read_game(o, v=3):
    _fields(o, "game", ["key", "name", "limit", "cap", "forced", "hands", "opens", "streets"], ["boards"] * (v > 10) + ["lots"] * (v > 17) + ["team"] * (v > 24))
    if v < 20 and type(o["key"]) is str and o["key"].split("_")[0] in SEVEN:
        fail("game: SOHE had other rules with seven cards before version 20, and hands of those are not read any more")
    g = {
        "key": _match(o["key"], "game.key", "[a-z0-9_-]{1,52}", "must be 1 to 52 of a-z, 0-9, _ and -") if v > 21 else _match(o["key"], "game.key", "[a-z0-9_]{1,20}", "must be 1 to 20 of a-z, 0-9 and _"),
        "name": _text(o["name"], "game.name", 140 if v > 21 else 48 if v > 14 else LIMITS["name"]),
        "limit": _one_of(o["limit"], "game.limit", ["no", "pot", "fixed"]),
        "cap": None if o["cap"] is None else _int(o["cap"], "game.cap", 1, 100),
        "forced": _one_of(o["forced"], "game.forced", ["blinds", "bring_in"]),
        "hands": [_one_of(h, "game.hands", [k for since, kinds in ALL if since <= max(v, 2) for k in kinds]) for h in _list(o["hands"], "game.hands", 1, 5 if v > 21 else 4 if v > 19 else 3 if v > 4 else 2)],
        "opens": [_one_of(h, "game.opens", OPENS) for h in _list(o["opens"], "game.opens", 2, 2)],
        "streets": [],
    }
    for i, s in enumerate(_list(o["streets"], "game.streets", 1, 10)):
        path = f"game.streets[{i}]"
        _fields(s, path, ["name", "deal", "board", "draw", "bet"])
        g["streets"].append({
            "name": _text(s["name"], f"{path}.name", LIMITS["name"]),
            "deal": _match(s["deal"], f"{path}.deal", "(?=.{0,7}$)d*u*", "must be up to 7 letters, d for down, then u for up"),
            "board": _int(s["board"], f"{path}.board", 0, 8 if v > 13 else 5), "draw": _draw(s["draw"], f"{path}.draw", v),
            "bet": _one_of(s["bet"], f"{path}.bet", ["small", "big"] + ["none"] * (v > 2)),
        })
        if _pick(s["draw"]) and s["bet"] != "none":
            fail(f"{path}.bet: there is no betting on a street with a {_pick(s['draw'])}")
        if s["bet"] == "none" and (not s["draw"] or s["deal"] or s["board"]):
            fail(f"{path}.bet: only a street with nothing but a draw can go without betting")
        if s["draw"] == "die" and (s["deal"] or s["board"] or s["bet"] == "none" or sum(x["board"] for x in g["streets"][:-1]) != 5):
            fail(f"{path}.draw: a die is thrown for five board cards, and before a round of betting")
    if "lots" in o:
        g["lots"] = _int(o["lots"], "game.lots", 1, 6)
        first = g["streets"][0]
        if g["forced"] != "blinds" or first["draw"] or "u" in first["deal"] or len(first["deal"]) <= g["lots"]:
            fail("game.lots: only for blinds, and a first deal of more cards than that, all down")
    if "boards" in o:
        g["boards"] = _int(o["boards"], "game.boards", 2, 2)
        if not any(s["board"] for s in g["streets"]):
            fail("game.boards: this game has no board")
    if "team" in o:  # partners sit across from each other and play one hand. What one of them does, both do; only cards and wins are said for each
        g["team"] = _int(o["team"], "game.team", 2, 2)
        if g["forced"] != "blinds" or "lots" in g or "boards" in g or any(s["draw"] or "u" in s["deal"] for s in g["streets"]):
            fail("game.team: only for blinds, one board and cards dealt down, without draws")
    if g["cap"] is not None and g["limit"] != "fixed":
        fail("game.cap: only a fixed game has a cap")
    base = g["key"].split("_")[0]
    if "-" in base and not playable(NOW_NAMED.get(base, base)):
        fail("game.key: no game is made of these parts")
    key = NOW_NAMED.get(g["key"], g["key"])
    known = GAMES.get(g["key"]) or v > 21 and playable(key) and {**rules_of(key, g["name"]), "key": g["key"]}
    if known and known != g and not (g["key"] == "auctionplo" and {**known, "lots": 3} == g) and not (v < 21 and OLD.get(g["key"]) == g):  # so it was for a few hours: three cards were picked at once
        fail(f"game: these are not the rules of {g['key']}; a variant needs its own key")
    return g


def _read_stakes(o, g):
    _fields(o, "stakes", STAKES)
    s = {k: _int(o[k], f"stakes.{k}", 0, LIMITS["chips"]) for k in STAKES}
    blinds = g["forced"] == "blinds"
    if (not 1 <= s["small_blind"] <= s["big_blind"] or s["bring_in"]) if blinds \
            else (s["small_blind"] or s["big_blind"] or not s["bring_in"]):
        fail("stakes: the blinds or the bring-in do not fit the game")
    if (not 1 <= s["small_bet"] <= s["big_bet"] or s["bring_in"] >= s["small_bet"]) if g["limit"] == "fixed" or not blinds \
            else (s["small_bet"] or s["big_bet"]):
        fail("stakes: small_bet and big_bet do not fit the game")
    return s


def _run(o, path=""):
    """`run` is 1 or 2, on boards and wins after run_twice, and in a game with two boards."""
    return {"run": _int(o["run"], f"{path}run", 1, 2)} if "run" in o else {}


def _read_win(o, path="", v=3):
    return {**_run(o, path), "pot": _int(o["pot"], f"{path}pot", 0, 9),
            "half": None if o["half"] is None else _one_of(o["half"], f"{path}half", HALVES[:9 if v > 20 else 8 if v > 12 else 7 if v > 9 else 6 if v > 2 else 2]),
            "seat": _int(o["seat"], f"{path}seat", 0, 9), "amount": _int(o["amount"], f"{path}amount", 1, LIMITS["chips"]),
            "hand": None if o["hand"] is None else _text(o["hand"], f"{path}hand", LIMITS["name"])}


def _read_action(o, v=3):
    if type(o) is not dict:
        fail("must be an object")
    kind = o.get("type")
    if type(kind) is not str or kind not in FIELDS or kind == "run_twice" and v < 2 or kind == "draw_keep" and v < 3 or kind == "straddle" and v < 9 or kind == "rake" and v < 17 or kind in ("auction", "bid", "take") and v < 18 or kind == "die" and v < 19 or kind in PICKS and v < PICKS[kind][1]:
        fail("unknown type")
    run = ["run"] if v > 1 else []
    if kind == "deal":
        _fields(o, kind, ["type", "seat"], ["down", "up"])
    else:
        _fields(o, kind, ["type", *FIELDS[kind]], run if kind in ("board", "win") else ["board2", *["rake"] * (v > 16), *["dice"] * (v > 18)] if kind == "gap" and v > 1
                else ["open"] if kind == "draw" and v > 2 else [])
    if kind == "win":
        return {"type": kind, **_read_win(o, v=v)}
    if kind == "gap":
        most = 16 if v > 13 else 9 if v > 5 else 5
        a = {"type": kind, "board": _cards(o["board"], "board", 0, most, False),
             **({"board2": _cards(o["board2"], "board2", 0, most, False)} if "board2" in o else {}), "hands": [], "wins": []}
        for h in _list(o["hands"], "hands", 0, LIMITS["seats"]):
            _fields(h, "hands", ["seat", "cards", "folded", "shown"])
            a["hands"].append({"seat": _int(h["seat"], "seat", 0, 9), "cards": _cards(h["cards"], "cards", 0, 7, True),
                               "folded": _bool(h["folded"], "folded"), "shown": _bool(h["shown"], "shown")})
        a["wins"] = [_read_win(_fields(w, "wins", FIELDS["win"], run), v=v) for w in _list(o["wins"], "wins", 0, 100)]
        if "rake" in o:
            a["rake"] = _int(o["rake"], "rake", 1, LIMITS["chips"])
        if "dice" in o:
            a["dice"] = [_int(n, "dice", 1, 6) for n in _list(o["dice"], "dice", 1, 10)]
        return a
    a = {"type": kind, **_run(o)}
    for k in FIELDS[kind]:
        if k == "seat":
            a[k] = _int(o[k], k, 0, 9)
        elif k == "amount":
            a[k] = _int(o[k], k, int(kind != "bid"), LIMITS["chips"])
        elif k == "n":
            a[k] = _int(o[k], k, 1, 6)
        elif k == "lots":
            a[k] = [_cards(lot, k, 1, 6, False) for lot in _list(o[k], k, 3, LIMITS["seats"] + 1)]
        elif k == "name":
            a[k] = _text(o[k], k, LIMITS["name"])
        elif k == "keep":
            a[k] = _bool(o[k], k)
        elif k == "cards":
            count = 1 if kind == "discard" and v < 25 else PICKS[kind][0] if kind in PICKS else 0  # 0: the street says how many
            a[k] = _cards(o[k], k, count or int(kind != "draw"), count or (8 if kind == "board" and v > 13 else 2 if kind == "discard" else 6 if kind == "take" else 7), kind == "draw" or kind in PICKS)
        elif k in o:
            a[k] = _cards(o[k], k, 1, 7, k == "down")
    if "open" in o:  # only written when it is
        a["open"] = _bool(o["open"], "open") or fail("open: must be true or left out")
    if kind == "deal" and "down" not in a and "up" not in a:
        fail("deal: down or up is missing")
    return a


def _numbered(i, run, *args):
    try:
        return run(*args)
    except HandError as e:
        if e.action is None:
            e.action = i + 1
        raise


def _read(o) -> dict:
    """Shape only. Gives a clean copy with the fields in the documented order."""
    _fields(o, "hand", ["v", "game", "stakes", "button", "me", "seats", "complete", "actions", "results"], ["id", "at", "bomb", "by_dice", "places", "cents"])
    if type(o["v"]) is not int or o["v"] not in VERSIONS:
        fail("hand: only versions 1 to 25 can be read")
    if "bomb" in o and o["v"] < 4 or "cents" in o and o["v"] < 8 or "by_dice" in o and o["v"] < 23 or "places" in o and o["v"] < 24:
        fail("hand: unknown field")
    h = {"v": o["v"]}
    if "id" in o:
        h["id"] = _match(o["id"], "id", "[A-Za-z0-9_-]{1,40}", "must be 1 to 40 letters, digits, - or _")
    if "at" in o:
        h["at"] = _int(o["at"], "at", 0, 8640000000000000)
    h["game"] = _read_game(o["game"], h["v"])
    h["stakes"] = _read_stakes(o["stakes"], h["game"])
    if "bomb" in o:  # only written when it is one
        h["bomb"] = _int(o["bomb"], "bomb", 1, LIMITS["chips"])
        if h["game"]["forced"] != "blinds" or h["stakes"]["ante"] or not any(s["board"] for s in h["game"]["streets"][1:]):
            fail("bomb: only in a game with blinds and a board, and without another ante")
    if "by_dice" in o:  # only written when it is one
        d = o["by_dice"]
        _fields(d, "by_dice", ["kind", "numbers"])
        if type(d["kind"]) is not str or d["kind"] not in NUMBERS:
            fail(f"by_dice.kind: must be one of {', '.join(NUMBERS)}")
        if "bomb" not in h:
            fail("by_dice: only in a bomb pot")
        g = h["game"]
        if d["kind"] != "pay" and (g["hands"] != ["high"] or [s["deal"] for s in g["streets"]] != ["dd", *[""] * (len(g["streets"]) - 1)] or any(s["draw"] for s in g["streets"]) or "lots" in g):
            fail("by_dice: only Hold'em has cards by number")
        h["by_dice"] = {"kind": d["kind"], "numbers": [_int(n, "by_dice.numbers", 1, 6) for n in _list(d["numbers"], "by_dice.numbers", 2, LIMITS["seats"])]}
    if "places" in o:  # only written when the cards do not go to the next player on the left
        h["places"] = _int(o["places"], "places", 2, 9)
        if not any(_pick(s["draw"]) == "pass" for s in h["game"]["streets"]):
            fail("places: nothing is passed in this game")
    if "cents" in o:  # only written when it is so
        h["cents"] = _bool(o["cents"], "cents") or fail("cents: must be true or left out")
    if "team" in h["game"] and "by_dice" in h:
        fail("by_dice: not in a game for teams")
    h["button"] = _int(o["button"], "button", 0, 9)
    h["me"] = None if o["me"] is None else _int(o["me"], "me", 0, 9)
    h["seats"] = []
    for i, s in enumerate(_list(o["seats"], "seats", 2, LIMITS["seats"])):
        path = f"seats[{i}]"
        _fields(s, path, ["seat", "name", "stack"])
        h["seats"].append({"seat": _int(s["seat"], f"{path}.seat", 0, 9), "name": _text(s["name"], f"{path}.name", LIMITS["name"]),
                           "stack": _int(s["stack"], f"{path}.stack", 1, LIMITS["chips"])})
    if h.get("places", 1) >= len(h["seats"]):
        fail("places: must be less than the number of seats")
    if "by_dice" in h:
        numbers = h["by_dice"]["numbers"]
        if len(numbers) != len(h["seats"]):
            fail("by_dice.numbers: must have one for each seat")
        if h["by_dice"]["kind"] != "pay" and sum(numbers) + sum(s["board"] for s in h["game"]["streets"]) * h["game"].get("boards", 1) > 52:
            fail("by_dice.numbers: more cards than a deck has")
    seats = [s["seat"] for s in h["seats"]]
    if seats != sorted(set(seats)):
        fail("seats: must be in rising order, each seat once")
    if h["button"] not in seats:
        fail("button: nobody is in that seat")
    if h["me"] is not None and h["me"] not in seats:
        fail("me: nobody is in that seat")
    if "team" in h["game"]:
        if len(seats) not in (4, 6):
            fail("seats: teams of two need 4 or 6 players")
        stacks, ring, half = {s["seat"]: s["stack"] for s in h["seats"]}, sorted(seats, key=lambda s: (s <= h["button"], s)), len(seats) // 2
        if any(stacks[a] != stacks[b] for a, b in zip(ring, ring[half:])):
            fail("seats: partners must have the same stack, that of the shorter one")
    h["complete"] = _bool(o["complete"], "complete")
    h["actions"] = [_numbered(i, _read_action, a, h["v"]) for i, a in enumerate(_list(o["actions"], "actions", 1, LIMITS["actions"]))]
    h["results"] = []
    for i, r in enumerate(_list(o["results"], "results", len(seats), len(seats))):
        path = f"results[{i}]"
        _fields(r, path, ["seat", "stack"])
        if type(r["seat"]) is not int or r["seat"] != seats[i]:
            fail(f"{path}.seat: must list the same seats as seats, in the same order")
        unknown = r["stack"] is None and not h["complete"]
        h["results"].append({"seat": seats[i], "stack": None if unknown
                             else _int(r["stack"], f"{path}.stack", 0, LIMITS["chips"] * LIMITS["seats"])})
    return h


# ---- chips and cards, action by action

@dataclass(eq=False)
class _Player:
    seat: int
    stack: int
    bet: int = 0
    put: int = 0
    bid: int | None = None  # in the main pot whatever the others put in, and never matched: not part of `put`
    dead: int = 0  # the ante of a dice bomb in which the die says how much: like a bid
    won: int = 0
    folded: bool = False
    mucked: bool = False
    shown: bool = False
    cards: list = None  # [card or None, is it up]
    drew: list = None
    split: bool = False  # the first cards are those that were picked, the others for the other hand


class _Table:
    def __init__(self, hand):
        self.hand = hand
        self.players = [_Player(s["seat"], s["stack"], cards=[], drew=[]) for s in hand["seats"]]
        self.ring = sorted(self.players, key=lambda p: (p.seat <= hand["button"], p.seat))  # left of the button first
        self.size = hand["game"].get("team", 1)  # how many play one hand
        half = len(self.ring) // 2
        self.mates = {p.seat: self.ring[(i + half) % len(self.ring)] for i, p in enumerate(self.ring)} if self.size > 1 else {}
        self.street = -1
        self.straddle = 0  # what was put in
        self.board = []
        self.both = "boards" in hand["game"]  # two boards from the start, dealt one after the other on each street
        self.board2 = [] if self.both else None  # or the second board once it runs twice
        self.run = 1 if self.both else None  # 1 or 2, the board being dealt
        self.first = 0  # the first street of each run
        self.out = set()  # known cards that are not in the deck
        self.loose = set()  # those of them that were passed on, or perhaps not, by somebody whose choice is not known: anybody may hold them
        self.passing = []  # [player, the cards they pass, None for an unknown one] until the last one has said
        self.reshuffled = False  # then a card of a folded hand may be out a second time
        self.to_draw = []
        self.in_turn = False  # each player gets the new cards before the next one draws
        self.opening = False  # the card being dealt is one the player may refuse
        self.offered = None  # the player who has to say so
        self.to_deal = []  # (seat, "ddu")
        self.to_board = 0
        self.to_throw = False  # a die is due
        self.dice = []  # what was thrown: 1 to 5 took that card of the board out
        self.order = []  # who bid, the first to pick first
        self.lots = None  # in an auction: [cards, who took them]
        self.pots = None  # set by the rake, or the first win
        self.raked = 0
        self.showdown = False
        self.closed = False  # an uncalled bet went back: no more betting on this street
        self.done = False
        self.by_seat = dict(zip((s["seat"] for s in hand["seats"]), hand["by_dice"]["numbers"])) if "by_dice" in hand else {}  # everybody's die
        self.owed, self.short = None, frozenset()  # what each has to put in for their number, and who has too few chips for it
        if self.by_seat and hand["by_dice"]["kind"] != "cards":
            antes, short = paid(hand["by_dice"]["numbers"], hand["bomb"], [s["stack"] for s in hand["seats"]])
            self.owed, self.short = {p.seat: x for p, x in zip(self.players, antes)}, frozenset(self.players[i].seat for i in short)
        self.cut = _cut(hand["game"])
        for p in self.players:  # in a flip nobody splits: the cards come like that
            p.split = bool(self.cut) and all(s["draw"] != "split" for s in hand["game"]["streets"])

    @property
    def live(self):
        return [p for p in self.players if not p.folded and not p.mucked]

    def team(self, p):
        """Whoever does the same as this player, themselves first."""
        return [p, self.mates[p.seat]] if self.mates else [p]

    @property
    def left(self):
        """How many hands are left, which in teams is half as many as players."""
        return len({min(q.seat for q in self.team(p)) for p in self.live})

    @property
    def last(self):
        return self.street == len(self.hand["game"]["streets"]) - 1

    def player(self, seat):
        return next((p for p in self.players if p.seat == seat), None) or fail(f"nobody is in seat {seat}")

    def excess(self):
        """The part of the biggest bet nobody matched: (seat, amount) or None."""
        top, *others = sorted(self.players, key=lambda p: -p.put)
        second = next(p for p in others if p not in self.team(top))
        return (top.seat, top.put - second.put) if top.put > second.put else None

    def layers(self, paid):
        """Main and side pots from what each player put in, folded money included. A mucked hand still separates pots but wins none."""
        pots, last = [], 0
        bids = sum(p.bid or 0 for p in self.players)
        if apart := bids + sum(p.dead for p in self.players):
            pots.append({"amount": apart, "seats": [p.seat for p in self.players if not p.folded]})
        for level in sorted({paid(p) for p in self.players} - {0}):
            amount = sum(min(paid(p), level) - min(paid(p), last) for p in self.players)
            able = [p.seat for p in self.players if not p.folded and paid(p) >= level]
            last = level
            if pots and (not able or able == pots[-1]["seats"]):
                pots[-1]["amount"] += amount
            else:
                pots.append({"amount": amount, "seats": able})
        if self.short:
            cut = cut_pots([(p["amount"], p["seats"]) for p in pots], {p.seat: p.dead for p in self.players}, self.short, bids)
            pots = [{"amount": amount, "seats": list(seats)} for amount, seats in cut]
        for pot in pots:
            pot["seats"] = [s for s in pot["seats"] if not self.player(s).mucked]
        return pots

    def price(self, p):
        """Chips the player must add to call, as the engine counts it."""
        stakes = self.hand["stakes"]
        # A short blind still costs the others a full one.
        floor = 0 if self.street else self.straddle or stakes["big_blind"] if self.hand["game"]["forced"] == "blinds" else stakes["bring_in"]
        others = [q for q in self.live if q not in self.team(p)]
        amount = min(p.stack, max(max(q.bet for q in self.players), floor) - p.bet)
        if any(q.stack for q in others):
            return amount
        return min(amount, max(0, max((q.bet for q in others), default=0) - p.bet))

    def pay(self, p, amount, blind=True):
        if amount > p.stack:
            fail(f"seat {p.seat} has only {p.stack}")
        for q in self.team(p):
            q.stack -= amount
            q.put += amount
            if blind:
                q.bet += amount

    def take(self, card, held=False):
        """`held`: it does not come from the deck, somebody has it."""
        if card == "??":
            return None
        if held and card in self.loose:
            self.loose.remove(card)
            return card
        if card in self.out:
            fail(f"{card} is already out")
        self.out.add(card)
        return card

    def forget(self, p, cards, first=0):
        """What somebody picked in an auction was open. Once they split or throw away cards nobody knows, it may be any of theirs, or gone."""
        if "lots" in self.hand["game"] and "??" in cards:
            self.loose |= {c for c, _ in p.cards[first:] if c}
            p.cards[first:] = [[None, False] for _ in p.cards[first:]]

    def dealt(self):
        self.decided()
        if self.in_turn and self.to_deal:
            fail(f"seat {self.to_deal[0][0]} must be dealt cards first")
        if self.to_draw:
            fail(f"seat {self.to_draw[0]} must {_pick(self.hand['game']['streets'][self.street]['draw']) or 'draw'} first")
        if self.to_deal:
            fail(f"seat {self.to_deal[0][0]} must be dealt cards first")
        if self.to_board:
            fail("the board cards must be dealt first")
        if self.to_throw:
            fail("the die must be thrown first")
        if self.auction:
            fail("the auction is not over")

    @property
    def auction(self):
        """Is it still to come, or going on?"""
        return "lots" in self.hand["game"] and not self.street and sum(who is not None for _, who in self.lots or []) < len(self.players)

    def on_auction(self, a, _):
        size = self.hand["game"].get("lots")
        if not size or self.street or self.lots:
            fail("there is no auction now")
        if self.to_deal:
            fail(f"seat {self.to_deal[0][0]} must be dealt cards first")
        if len(a["lots"]) != len(self.players) + 1 or any(len(lot) != size for lot in a["lots"]):
            fail(f"{len(self.players) + 1} lots of {size} are due")
        self.lots = [[[self.take(c) for c in lot], None] for lot in a["lots"]]

    def on_bid(self, a, p):
        if not self.lots or p.bid is not None:
            fail(f"seat {p.seat} cannot bid now")
        if any(q.bid is not None and q.bid < a["amount"] for q in self.players):
            fail("the highest bid comes first")
        if a["amount"] > p.stack:
            fail(f"seat {p.seat} has only {p.stack}")
        p.stack -= a["amount"]
        p.bid = a["amount"]
        self.order.append(p)

    def on_take(self, a, p):
        if not self.auction or len(self.order) < len(self.players):
            fail("nobody can take cards now")
        if p is not (first := self.order[sum(who is not None for _, who in self.lots)]):
            fail(f"seat {first.seat} takes cards first")
        lot = next((x for x in self.lots if x[1] is None and x[0] == a["cards"]), None) or fail("those cards are not one of the lots that are left")
        lot[1] = p.seat
        p.cards += [[c, False] for c in lot[0]]

    def decided(self):
        if self.offered:
            fail(f"seat {self.offered.seat} must keep or refuse the open card first")

    def settle(self):
        """The betting on this street is over and every matched chip is in the pot."""
        if self.street < 0:
            fail("the first street has not started")
        self.dealt()
        self.finished()
        if back := self.excess():
            fail(f"seat {back[0]} must get {back[1]} back first (return)")
        for p in self.players:
            p.bet = 0

    def finished(self):
        if self.left < 2:
            return
        level = sorted((p.put for p in self.players), reverse=True)[self.size if self.excess() else 0]
        for p in self.live:
            if p.stack and p.put < level:
                fail(f"the betting is not over: seat {p.seat} still has to act")

    def reveal(self, p, shown):
        """Turn cards of this player face up, or name cards nobody knew. A whole hand that was split comes with the picked cards first."""
        if p.split and len(shown) == len(p.cards):
            self.turn_up(p, shown[:self.cut], p.cards[:self.cut])
            self.turn_up(p, shown[self.cut:], p.cards[self.cut:])
        else:
            self.turn_up(p, shown, p.cards)

    def turn_up(self, p, shown, cards):
        left = list(shown)
        for c in cards:
            if c[0] in left:
                left.remove(c[0])
                c[1] = True
        for card in left:
            slot = next((c for c in cards if c[0] is None), None) or fail(f"seat {p.seat} does not hold {card}")
            again = self.reshuffled and p.folded and all(c != card for c, _ in p.cards)
            slot[:] = [card if again else self.take(card, True), True]

    def apply(self, a):
        if self.done:
            fail("the hand is already over")
        p = self.player(a["seat"]) if "seat" in a else None
        if a["type"] in DECISIONS:
            self.decide(a, p)
        else:
            getattr(self, f"on_{a['type']}")(a, p)

    def on_ante(self, a, p):
        if self.street >= 0:
            fail(f"{a['type']} must come before the first street")
        if a["type"] == "blind" and "bomb" in self.hand:
            fail("a bomb pot has no blinds")
        if self.owed is not None:
            if p.dead or a["amount"] != self.owed[p.seat]:
                fail(f"seat {p.seat} has put in the ante already" if p.dead else f"the ante of seat {p.seat} is {self.owed[p.seat]} by the die")
            p.stack, p.dead = p.stack - a["amount"], a["amount"]
            return
        self.pay(p, a["amount"], a["type"] == "blind")

    on_blind = on_ante

    def on_straddle(self, a, p):
        g, big = self.hand["game"], self.hand["stakes"]["big_blind"]
        if self.street >= 0:
            fail("straddle must come before the first street")
        if "bomb" in self.hand or g["forced"] != "blinds" or g["limit"] == "fixed" or len(self.ring) < 3 or self.straddle or self.mates:
            fail("there can be no straddle here")
        if p is not self.ring[2]:
            fail(f"only seat {self.ring[2].seat}, left of the big blind, can straddle")
        if a["amount"] != 2 * big:
            fail(f"a straddle is twice the big blind, {2 * big}")
        self.pay(p, a["amount"])
        self.straddle = a["amount"]

    def on_street(self, a, _):
        streets = self.hand["game"]["streets"]
        again = self.run == 1 and self.last and not self.both
        if self.last and not again:
            fail("there are no more streets")
        street = self.first if again else self.street + 1
        following = streets[street]
        if self.pots is not None:
            fail("the pot has been won")
        if a["name"] != following["name"]:
            fail(f"the next street is {following['name']}")
        if self.street >= 0:
            self.settle()
        if self.left < 2:
            fail("only one player is left")
        if not street and self.owed is not None and (late := next((p.seat for p in self.ring if not p.dead), None)) is not None:
            fail(f"seat {late} must put in the ante first")
        self.street = street
        if again:
            self.run = 2
        self.closed = False
        seats = [p.seat for p in self.ring if not p.folded]
        due = following["deal"][0 if street else self.hand["game"].get("lots", 0):]  # the others come from the auction
        self.to_deal = [(s, due) for s in seats] if due else []
        if not street and self.by_seat and self.hand["by_dice"]["kind"] != "pay":
            self.to_deal = [(s, "d" * self.by_seat[s]) for s in seats]
        self.to_throw = following["draw"] == "die"
        self.to_draw = seats if following["draw"] and not self.to_throw else []
        self.to_board = following["board"]
        self.in_turn = following["bet"] == "none"

    def on_deal(self, a, p):
        self.decided()
        if self.to_draw and not (self.in_turn and self.to_deal):
            fail(f"seat {self.to_draw[0]} must draw first")
        if not self.to_deal:
            fail("no cards are due")
        (seat, due), down, up = self.to_deal[0], a.get("down", []), a.get("up", [])
        if seat != a["seat"]:
            fail(f"seat {seat} is dealt next")
        if "d" * len(down) + "u" * len(up) != due:
            fail(f"seat {seat} is due {due.count('d')} down and {due.count('u')} up")
        p.cards += [[self.take(c), False] for c in down]
        p.cards += [[self.take(c), True] for c in up]
        self.to_deal.pop(0)
        if self.opening:
            self.opening, self.offered = False, p

    def on_board(self, a, _):
        if self.to_draw or self.to_deal:
            self.dealt()
        if len(a["cards"]) != self.to_board:
            fail(f"{self.to_board} board cards are due" if self.to_board else "no board cards are due")
        self.check_run(a)
        board = self.board2 if self.run == 2 else self.board
        board += [self.take(c) for c in a["cards"]]
        if self.both:
            self.run = 3 - self.run
        self.to_board = self.to_board if self.both and self.run == 2 else 0

    def on_die(self, a, _):
        if not self.to_throw:
            fail("no die is due")
        self.to_throw = False
        self.dice.append(a["n"])

    def check_run(self, a):
        if self.pots is not None and None in self.pots[0]["runs"] and self.both:
            if "run" in a:
                fail("everybody else folded, so the pot is not split by boards")
            return
        if self.run is None and "run" in a:
            fail("the board has not been run twice")
        if self.run and "run" not in a:
            fail("run is missing")
        if self.run and a["type"] == "board" and a["run"] != self.run:
            fail(f"these cards belong to run {self.run}")

    def on_run_twice(self, *_):
        if self.both:
            fail("a game with two boards is not run twice")
        if self.run:
            fail("it is run twice already")
        if any(s["draw"] == "die" for s in self.hand["game"]["streets"]):
            fail("a game with dice is not run twice")
        if self.pots is not None or not self.showdown or self.last:
            fail("only an all-in with board cards to come can be run twice")
        self.dealt()
        if wait := next((q for q in self.live if not q.shown), None):
            fail(f"seat {wait.seat} must show first")
        if not any(s["board"] for s in self.hand["game"]["streets"][self.street + 1:]):
            fail("this game has no board to run twice")
        self.run, self.first, self.board2 = 1, self.street + 1, list(self.board)

    def on_reshuffle(self, *_):
        if not self.to_deal and not self.to_board:
            fail("nothing is being dealt")
        self.reshuffled = True
        self.out = {c for p in self.live for c, _ in p.cards if c} | set(self.board + (self.board2 or []))

    def decide(self, a, p):
        kind = a["type"]
        if self.street < 0:
            fail("the first street has not started")
        if self.pots is not None or self.showdown or self.closed:
            fail("the betting is over")
        if p.folded:
            fail(f"seat {p.seat} has folded")
        if kind == "draw_keep":
            if self.offered is not p:
                fail(f"seat {p.seat} has no open card to keep or refuse")
            self.offered = None
            if not a["keep"]:
                p.cards.pop()
                self.to_deal.append((p.seat, "d"))
            return
        draw = self.hand["game"]["streets"][self.street]["draw"]
        pick = _pick(draw)
        if kind in PICKS:
            if pick != kind or self.to_draw[:1] != [p.seat]:
                fail(f"seat {self.to_draw[0]} must {pick} first" if pick in PICKS and self.to_draw else f"there is no {kind} now")
            if kind == "pass":
                return self.pass_on(p, a["cards"], int(draw[4:]))
            if kind == "split" and len(a["cards"]) != self.cut:
                fail(f"a split names {self.cut} cards in this game" if self.cut else "nothing in this game says what a split is for")
            if kind == "discard" and len(a["cards"]) != _thrown(self.hand["game"]):
                fail(f"a discard names {_thrown(self.hand['game'])} cards in this game")
            self.forget(p, a["cards"])
            picked = []
            for card in a["cards"]:
                held = [c for c, _ in p.cards]
                known = None if card == "??" else card
                if known not in held:
                    fail(f"seat {p.seat} does not hold {card}" if known else f"seat {p.seat} has no unknown card to {kind}")
                picked.append(p.cards.pop(held.index(known)))
            if kind == "split":
                p.cards, p.split = picked + p.cards, True
            self.to_draw.pop(0)
            return
        if kind == "draw":
            if pick:
                fail("there is no draw now")
            if self.in_turn:
                self.decided()
                if self.to_deal:
                    fail(f"seat {self.to_deal[0][0]} must be dealt cards first")
            if self.to_draw[:1] != [p.seat]:
                fail(f"seat {self.to_draw[0]} must draw first" if self.to_draw else "there is no draw now")
            if "open" in a and (not self.in_turn or len(a["cards"]) != 1):
                fail("only a single card can be drawn open, and only when players draw in turn")
            first = self.cut if p.split else 0  # what was picked in a split stays
            self.forget(p, a["cards"], first)
            for card in a["cards"]:
                held = [c for c, _ in p.cards][first:]
                known = None if card == "??" else card
                if known not in held:
                    fail(f"seat {p.seat} does not hold {card}" + " among the cards that can be drawn to" * bool(first) if known else f"seat {p.seat} has no unknown card to discard")
                p.cards.pop(first + held.index(known))
            p.drew.append(len(a["cards"]))
            if a["cards"]:
                self.to_deal.append((p.seat, "u" if "open" in a else "d" * len(a["cards"])))
                self.opening = "open" in a
            self.to_draw.pop(0)
            return
        self.dealt()
        if self.left < 2:
            fail("only one player is left")
        if not self.street and "bomb" in self.hand:
            fail("a bomb pot has no betting on the first street")
        if not p.stack:
            fail(f"seat {p.seat} is all in")
        price, highest = self.price(p), max(q.bet for q in self.players)
        if kind == "fold":
            for q in self.team(p):
                q.folded = True
        elif kind == "check":
            if price:
                fail(f"seat {p.seat} cannot check, it is {price} to call")
        elif kind == "call":
            if not price:
                fail("there is nothing to call")
            if a["amount"] != price:
                fail(f"a call adds {price}, not {a['amount']}")
            self.pay(p, price)
        elif kind == "bring_in":
            if self.hand["game"]["forced"] != "bring_in" or self.street or highest:
                fail("there is no bring-in now")
            due = min(p.stack, self.hand["stakes"]["bring_in"])
            if a["amount"] != due:
                fail(f"the bring-in is {due}")
            self.pay(p, due)
        else:
            if kind == "bet" and highest:
                fail("there is a bet already, this is a raise")
            if kind == "raise" and not highest:
                fail("there is no bet to raise")
            if a["amount"] <= highest:
                fail(f"{kind} to {a['amount']} is not above the bet of {highest}")
            self.pay(p, a["amount"] - p.bet)

    def pass_on(self, p, cards, count):
        """Everybody chooses before any card moves; in a file they say so from the left of the button. Then all of them go so many places to the left as games.seats_over() says."""
        if len(cards) != count:
            fail(f"{count} card{'s' * (count > 1)} must be passed here")
        chosen = []
        for card in cards:
            if card == "??":
                chosen.append(None)
                continue
            free = [c for c in p.cards if not any(c is x for x in chosen)]
            slot = next((c for c in free if c[0] == card), None) or next((c for c in free if c[0] is None), None) or fail(f"seat {p.seat} does not hold {card}")
            if slot[0] is None:
                slot[0] = self.take(card, True)
            chosen.append(slot)
        self.passing.append([p, chosen])
        self.to_draw.pop(0)
        if self.to_draw:
            return
        for q, chosen in self.passing:
            q.cards = [c for c in q.cards if not any(c is x for x in chosen)]
            if None in chosen:  # any of the others may have gone
                self.loose |= {c for c, _ in q.cards if c}
                q.cards = [[None, False] for _ in q.cards[chosen.count(None):]]
        far = seats_over(self.hand.get("places", 1), len(self.passing))
        for k, (_, chosen) in enumerate(self.passing):
            self.passing[(k + far) % len(self.passing)][0].cards += [c or [None, False] for c in chosen]
        self.passing = []

    def on_return(self, a, p):
        if self.street < 0 or self.pots is not None:
            fail("there is no uncalled bet")
        if not ("bomb" in self.hand and self.auction and not self.lots and not self.to_deal):  # an ante that is too big for the others goes back before the bids
            self.dealt()
        self.finished()
        seat, amount = self.excess() or fail("there is no uncalled bet")
        if (seat, amount) != (a["seat"], a["amount"]):
            fail(f"the uncalled bet is {amount} from seat {seat}")
        for q in self.team(p):
            q.stack += amount
            q.put -= amount
            q.bet = max(0, q.bet - amount)
        self.closed = True

    def on_show(self, a, p):
        if self.pots is not None:  # by choice, after the hand
            if all([c, True] in p.cards for c in a["cards"]):
                fail("those cards are already shown")
            self.reveal(p, a["cards"])
            return
        self.face(p)
        if len(a["cards"]) != len(p.cards):
            fail(f"seat {p.seat} must show all {len(p.cards)} cards")
        if any(q.mucked for q in self.team(p)):
            fail("partners show or muck together")
        self.reveal(p, a["cards"])
        if not all(up for _, up in p.cards):
            fail(f"seat {p.seat} must show all {len(p.cards)} cards")
        p.shown = True

    def on_muck(self, a, p):
        self.face(p)
        if self.left < 2:
            fail("the last hand cannot be mucked")
        if any(q.shown for q in self.team(p)):
            fail("partners show or muck together")
        p.mucked = True

    def face(self, p):
        if self.pots is not None:
            fail("the pot has been won")
        self.settle()
        if p.folded or p.mucked:
            fail(f"seat {p.seat} is out of the hand")
        if p.shown:
            fail(f"seat {p.seat} has already shown")
        if self.left < 2 and not self.showdown:
            fail("only one player is left, there is no showdown")
        if not self.last and sum(bool(q.stack) for q in self.live) > self.size:
            fail("it is too early to show")
        self.showdown = True

    def open(self, rake=0):
        self.settle()
        if self.left > 1 or self.showdown:
            if not self.last or self.run == 1 and not self.both:
                fail("there are streets to come")
            if wait := next((q for q in self.live if not q.shown), None):
                fail(f"seat {wait.seat} must show or muck first")
        pots = self.layers(lambda q: q.put)
        if rake * 10 > sum(pot["amount"] for pot in pots):
            fail("the rake is over a tenth of the pot")
        if rake % self.size:
            fail("partners pay the same rake")
        for pot, less in zip(pots, rake_shares([pot["amount"] // self.size for pot in pots], rake // self.size)):  # all shares are of the chips of one partner
            pot["amount"] -= less * self.size  # an odd chip goes to run 1
            half = pot["amount"] // self.size // 2 * self.size
            pot["runs"] = {1: pot["amount"] - half, 2: half} if self.run and (self.left > 1 or self.showdown) else {None: pot["amount"]}
        self.pots, self.raked = pots, rake

    def on_rake(self, a, _):
        if self.pots is not None:
            fail("the rake is taken once, before the first win")
        self.open(a["amount"])

    def on_win(self, a, p):
        if self.pots is None:
            self.open()
        self.check_run(a)
        if a["pot"] >= len(self.pots):
            fail(f"there is no pot {a['pot']}")
        pot = self.pots[a["pot"]]
        if a["seat"] not in pot["seats"]:
            fail(f"seat {a['seat']} cannot win pot {a['pot']}")
        run = a.get("run")
        if a["amount"] > pot["runs"][run]:
            fail(f"only {pot['runs'][run]} is left in pot {a['pot']}" + (f" of run {run}" if run else ""))
        if a["half"] and len(self.hand["game"]["hands"]) < 2:
            fail("this game has no high and low half")
        if a["half"] and a["half"] not in (names := halves(_types(self.hand["game"]))):
            fail(f"the halves of this game are {', '.join(names[:-1])} and {names[-1]}")
        if a["hand"] is not None and not p.shown:
            fail("only a shown hand has a name")
        pot["amount"] -= a["amount"]
        pot["runs"][run] -= a["amount"]
        p.stack += a["amount"]
        p.won += a["amount"]

    def on_gap(self, a, _):
        if self.hand["complete"]:
            fail("gap belongs in an incomplete hand only")
        if a["board"][:len(self.board)] != self.board:
            fail("the board does not continue the one before")
        self.board = list(a["board"])
        second = a.get("board2")
        if self.run and second is None:
            fail("board2 is missing")
        if self.board2 is not None and second[:len(self.board2)] != self.board2:
            fail("board2 does not continue the one before")
        self.board2 = None if second is None else list(second)
        if "dice" in a or self.dice:
            dice = a.get("dice", [])
            if dice[:len(self.dice)] != self.dice or len(dice) > sum(s["draw"] == "die" for s in self.hand["game"]["streets"]):
                fail("the dice do not continue those before")
            self.dice = list(dice)
        for h in a["hands"]:
            p = self.player(h["seat"])
            p.cards = [[None if c == "??" else c, h["shown"] and c != "??"] for c in h["cards"]]
            p.folded, p.shown = h["folded"], h["shown"]
            p.split = p.split or bool(self.cut) and h["shown"]
        shared = next((i for i, (x, y) in enumerate(zip(self.board, second or [])) if x != y), len(second or []))
        # In a game with draws the deck may run out: then folded cards are dealt again, to others or to the board.
        again = any(s["draw"] and s["draw"] != "die" for s in self.hand["game"]["streets"])
        known, folded = self.board + (second or [])[shared:], []
        for p in self.players:
            own = [c for c, _ in p.cards if c]
            if again and p.folded:
                folded.append(own)
            else:
                known += own
        if any(len(set(cards)) != len(cards) for cards in [known, *folded]):
            fail("a card appears twice")
        for w in a["wins"]:
            self.player(w["seat"]).won += w["amount"]
        self.raked = a.get("rake", 0)
        for p, s, r in zip(self.players, self.hand["seats"], self.hand["results"]):
            p.bet = 0
            if r["stack"] is not None:
                p.stack = r["stack"]
                p.put = max(0, s["stack"] + p.won - r["stack"] - (p.bid or 0))
        self.pots = []
        self.done = True

    def finish(self):
        """After the last action."""
        results = self.hand["results"]
        if not self.hand["complete"]:
            if not self.done:
                fail("an incomplete hand must end with a gap")
            stacks = [r["stack"] for r in results]
            if None not in stacks and sum(stacks) + self.raked != sum(s["stack"] for s in self.hand["seats"]):
                fail("results: the stacks do not add up to the chips at the start")
            return
        if self.pots is None:
            fail("the hand stops before the pot is won")
        for i, pot in enumerate(self.pots):
            if pot["amount"]:
                fail(f"{pot['amount']} of pot {i} is not won by anyone")
        for p, r in zip(self.players, results):
            if r["stack"] != p.stack:
                fail(f"results: seat {p.seat} ends with {p.stack}, not {r['stack']}")

    def state(self, a, n, following):
        players = self.players
        actor = next((p for p in players if following and following["type"] in DECISIONS and p.seat == following["seat"]), None)
        call = None
        if actor and following["type"] == "bring_in":
            call = min(actor.stack, self.hand["stakes"]["bring_in"])
        elif actor and following["type"] not in ("draw", "draw_keep", *PICKS):
            call = self.price(actor)
        amount, seat = a.get("amount"), a.get("seat")
        pots = self.layers(lambda p: p.put - p.bet) if self.pots is None else [p for p in self.pots if p["amount"]]
        return {
            "n": n, "type": a["type"], "seat": seat, "amount": amount,
            "all_in": a["type"] in ("ante", "blind", "straddle", "bid", *DECISIONS) and bool(amount) and not self.player(seat).stack,
            "street": None if self.street < 0 else self.hand["game"]["streets"][self.street]["name"], "board": list(self.board),
            **({"boards": [list(self.board), list(self.board2)]} if self.board2 is not None else {}),
            **({"lots": [{"cards": list(cards), "seat": who} for cards, who in self.lots or []], "bids": {p.seat: p.bid for p in players}} if "lots" in self.hand["game"] else {}),
            **({"dice": list(self.dice)} if any(s["draw"] == "die" for s in self.hand["game"]["streets"]) else {}),
            "pot": 0 if self.done else sum(p.put + (p.bid or 0) + p.dead - p.won for p in players) - self.raked,
            "pots": [{"amount": p["amount"], "seats": list(p["seats"])} for p in pots],
            "bets": {p.seat: p.bet for p in players}, "stacks": {p.seat: p.stack for p in players},
            "put": {p.seat: p.put + (p.bid or 0) + p.dead for p in players}, **({"dead": {p.seat: p.dead for p in players}} if self.owed is not None else {}), "won": {p.seat: p.won for p in players},
            "cards": {p.seat: [{"card": c, "up": up} for c, up in p.cards] for p in players},
            "drew": {p.seat: list(p.drew) for p in players}, "folded": [p.seat for p in players if p.folded],
            "mucked": [p.seat for p in players if p.mucked], "revealed": [p.seat for p in players if p.shown], "split": [p.seat for p in players if p.split],
            "to_act": actor.seat if actor else None, "to_call": call, "done": self.done,
        }


def _replay(hand) -> list[dict]:
    table, states, actions = _Table(hand), [], hand["actions"]
    for i, a in enumerate(actions):
        _numbered(i, table.apply, a)
        if i == len(actions) - 1:
            _numbered(i, table.finish)
            table.done = True
        states.append(table.state(a, i + 1, actions[i + 1] if i + 1 < len(actions) else None))
    return states


# ---- the rules, by PokerKit

class _Rules:
    """The hand played again. Every card, bet and win must be one PokerKit agrees with."""

    def __init__(self, hand):
        g, stakes = hand["game"], hand["stakes"]
        if g["limit"] == "fixed" and g["cap"] != CAP:
            fail(f"game.cap: only {CAP} can be checked")
        self.hand, self.game = hand, g
        self.seats, self.size, self.halves = [p.seat for p in _Table(hand).ring], g.get("team", 1), {}  # halves: what the first of two partners showed, until the second one does
        ring, self.seats = self.seats, self.seats[:len(self.seats) // self.size]
        self.places = {seat: i % len(self.seats) for i, seat in enumerate(ring)}  # seat -> player of PokerKit. Two partners are one
        self.stacks = {s["seat"]: s["stack"] for s in hand["seats"]}
        bomb = hand.get("bomb")
        n, blinds = len(self.seats), g["forced"] == "blinds" and not bomb
        straddle = next((a["amount"] for a in hand["actions"] if a["type"] == "straddle"), 0) if n > 2 and blinds else 0
        sizes = {"none": 1, "small": stakes["small_bet"] or stakes["big_blind"], "big": stakes["big_bet"] or stakes["big_blind"]}
        table, antes, short = _Table(hand), (bomb or stakes["ante"],) * n, None
        if table.owed is not None:
            antes, short = tuple(table.owed[s] for s in self.seats), frozenset(i for i, s in enumerate(self.seats) if s in table.short)
        counts = [table.by_seat[s] for s in self.seats] if table.by_seat and hand["by_dice"]["kind"] != "pay" else None
        deals = ["d" * max(counts) if counts and not i else s["deal"] * self.size for i, s in enumerate(g["streets"])]
        self.types = _types(g)
        self.state = _State(
            tuple(a for a in AUTOMATIONS if a != Automation.HOLE_CARDS_SHOWING_OR_MUCKING), Deck.STANDARD, tuple(self.types),
            tuple(Street(False, tuple(c == "u" for c in deals[i]), 1 if s["draw"] == "die" else s["board"], bool(s["draw"]) and s["draw"] != "die", Opening[g["opens"][i > 0].upper()],
                         2 * stakes["big_blind"] if straddle and not i else sizes[s["bet"]], None) for i, s in enumerate(g["streets"])),
            STRUCTURES[g["limit"]], short is None, antes if short is None or n > 2 else antes[::-1], (stakes["small_blind"], stakes["big_blind"], *[straddle] * bool(straddle)) if blinds else (0, 0),
            stakes["bring_in"], tuple(self.stacks[s] for s in self.seats), n, starting_board_count=g.get("boards", 1), mode=Mode.TOURNAMENT, full_blind_or_straddle_status=True)
        self.state.quiet = {i for i, street in enumerate(g["streets"]) if street["bet"] == "none"} | ({0} if bomb else set())
        if short is not None:
            self.state.dead, self.state.short = antes, short
        if counts:
            self.state.deal_by_number(counts)
        if rake := next((a["amount"] for a in hand["actions"] if a["type"] == "rake"), 0):
            self.state.drop = lambda *_: rake // self.size
        self.state.whole = halves(self.types)[0] == "high" and any(a["type"] == "win" and a["half"] is None for a in hand["actions"])  # as older files have it
        self.opening, self.offer = False, None  # a card is offered to the player, not dealt, until it is kept
        self.posts = [("straddle" if straddle and kind == "blind" and op.player_index == 2 else kind, self.seats[op.player_index], op.amount) for op in self.state.operations
                      for kind, cls in (("ante", ops.AntePosting), ("blind", ops.BlindOrStraddlePosting)) if isinstance(op, cls)]
        self.shown = {}
        self.passing = []  # [player, cards] until everybody has said what they pass
        self.boards = {1: [], 2: []}
        self.wins = None
        self.held, self.bids = {}, {}  # with an auction PokerKit is given the cards when all have picked
        self.skipped = []  # per action, players who then could only check

    def idle(self):
        """Nobody may have a decision left."""
        s = self.state
        if s.actor_index is not None:
            fail(f"seat {self.seats[s.actor_index]} must act first")
        if s.showdown_index is not None:
            fail(f"seat {self.seats[s.showdown_index]} must show or muck first")

    def turn(self, seat, i, what="act"):
        if i is None:
            fail(f"nobody can {what} now")
        if i != self.places[seat]:
            fail(f"it is seat {self.seats[i]}'s turn")

    def apply(self, a):
        s, kind = self.state, a["type"]
        if kind in ("ante", "blind", "straddle"):
            if not self.posts or self.posts[0] != (kind, a["seat"], a["amount"]):
                fail("the next post is " + "{0} {2} from seat {1}".format(*self.posts[0]) if self.posts else "all posts are in")
            self.posts.pop(0)
        elif kind == "street":
            if self.posts:
                fail("the next post is {0} {2} from seat {1}".format(*self.posts[0]))
            self.idle()
        elif kind == "deal" and self.opening:
            self.opening, self.offer = False, a["up"][0]
        elif kind == "draw_keep":
            (s.deal_open if a["keep"] else s.refuse)(self.offer)
        elif kind == "deal" and "lots" in self.game and len(self.held) < len(self.seats):
            self.held[a["seat"]] = a["down"]
        elif kind == "bid":
            self.bids[a["seat"]] = a["amount"]
            if len(self.bids) == len(self.seats):
                s.take_bids([self.bids[seat] for seat in self.seats])
        elif kind == "take":
            self.held[a["seat"]] = self.held[a["seat"]] + a["cards"]
            if all(len(x) == len(self.game["streets"][0]["deal"]) for x in self.held.values()):
                for i, seat in enumerate(self.seats):
                    s.deal_hole("".join(self.held[seat]), i)
        elif kind == "deal":
            s.deal_hole("".join(a.get("down", []) + a.get("up", [])), self.places[a["seat"]])
        elif kind == "board":
            s.deal_board("".join(a["cards"]))
            for run in (a["run"],) if "run" in a else (1, 2):
                self.boards[run] += a["cards"]
        elif kind == "die":
            s.out = s.out | {a["n"] - 1} - {5}
            for _ in s.board_indices:
                s.deal_board("??")
        elif kind == "run_twice":
            self.idle()
            s.run_twice()
        elif kind == "draw":
            self.turn(a["seat"], s.stand_patter_or_discarder_index, "draw")
            self.forget(a)
            s.stand_pat_or_discard("".join(a["cards"]))
            self.opening = "open" in a
        elif kind == "pass":
            self.passing.append((self.seats.index(a["seat"]), a["cards"]))
            if len(self.passing) == sum(s.statuses):
                self.pass_on()
        elif kind in PICKS:
            self.turn(a["seat"], s.stand_patter_or_discarder_index, kind)
            self.forget(a)
            i = self.seats.index(a["seat"])
            held = [repr(c) for c in s.hole_cards[i]]
            places = list(range(len(held)))
            for card in a["cards"]:
                places.remove(next(k for k in places if held[k] == card))
            s.picked({i: places if kind == "discard" else [k for k in range(len(held)) if k not in places] + places})
        elif kind == "show" and self.wins is None:
            self.turn(a["seat"], s.showdown_index, "show")
            if self.size > 1 and s.showdown_index not in self.halves:
                self.halves[s.showdown_index] = a
            elif self.size > 1:
                first = self.halves[s.showdown_index]
                if first["seat"] == a["seat"]:
                    fail(f"the partner of seat {a['seat']} must show first")
                self.reveal(s, [first["seat"], a["seat"]], [c for x in sorted((first, a), key=lambda x: x["seat"] not in self.seats) for c in x["cards"]])
            else:
                self.reveal(s, [a["seat"]], a["cards"])
        elif kind == "muck" and self.size > 1 and s.showdown_index not in self.halves:
            self.turn(a["seat"], s.showdown_index, "muck")
            self.halves[s.showdown_index] = a
        elif kind == "muck":
            self.turn(a["seat"], s.showdown_index, "muck")
            if s.all_in_status:
                fail("everybody shows when a player is all in")
            s.show_or_muck_hole_cards(False, s.showdown_index)
        elif kind == "rake":
            self.idle()
        elif kind == "win":
            self.idle()
            self.win(a)
        elif kind in DECISIONS:
            self.decide(a)
        elif kind == "return":
            self.idle_actor()
        self.skipped.append([])
        while s.actor_index is not None and not s.bring_in_status and not self.price() \
                and s.min_completion_betting_or_raising_to_amount is None:
            self.skipped[-1].append(s.actor_index)  # nobody left to bet against
            s.check_or_call()

    def reveal(self, s, seats, shown):
        """The whole hand of who shows, with names for the cards that nobody knew."""
        i = s.showdown_index
        held = [repr(c) for c in s.hole_cards[i]]
        left = [c for c in shown if c not in held]
        cards = [left.pop(0) if c == "??" else c for c in held]
        s.show_or_muck_hole_cards("".join(cards), i)
        for seat in seats:
            self.shown[seat] = cards

    def forget(self, a):
        """As in _Table."""
        if "lots" in self.game and "??" in a["cards"]:
            s, i, [unknown] = self.state, self.seats.index(a["seat"]), Card.parse("??")
            first = _cut(self.game) if a["type"] == "draw" else 0
            hole = list(s.hole_cards[i])
            s._produce_cards(hole[first:])
            s.hole_cards[i] = hole[:first] + [unknown] * len(hole[first:])

    def pass_on(self):
        s, [unknown], gone = self.state, Card.parse("??"), []
        for i, cards in self.passing:
            hole, out = list(s.hole_cards[i]), []
            for name in sorted(cards, key="??".__eq__):  # the known ones first
                if name != "??":
                    [card] = Card.parse(name)
                    if card not in hole:  # nobody knew it so far
                        hole[[repr(c) for c in hole].index("??")] = card
                        s._consume_cards((card,))
                else:
                    s._produce_cards(hole)  # nobody knows from here on who has them
                    hole, card = [unknown] * len(hole), unknown
                hole.remove(card)
                out.append(card)
            s.hole_cards[i] = hole + out
            gone.append(out)
        far = seats_over(self.hand.get("places", 1), len(gone))
        s.passed({i: s.hole_cards[i][:-len(out)] + gone[k - far] for k, ((i, _), out) in enumerate(zip(self.passing, gone))})
        self.passing = []

    def idle_actor(self):
        if self.state.actor_index is not None:
            fail(f"seat {self.seats[self.state.actor_index]} must act first")

    price = Hand._price

    def decide(self, a):
        s, kind = self.state, a["type"]
        self.turn(a["seat"], s.actor_index)
        if kind == "bring_in":
            return s.post_bring_in() if s.bring_in_status else fail("there is no bring-in now")
        if s.bring_in_status and kind != "complete":
            fail(f"seat {a['seat']} must bring in or complete")
        if kind == "fold":
            return s.fold()
        if kind in ("check", "call"):
            return s.check_or_call()
        low, high = s.min_completion_betting_or_raising_to_amount, s.max_completion_betting_or_raising_to_amount
        if low is None:
            fail(f"seat {a['seat']} may not {kind} now")
        partial = s.fixed and (s.completion_status or max(s.bets) > s.level)
        right = "complete" if partial else "raise" if any(s.bets) else "bet"
        if kind != right:
            fail(f"this is a {right}, not a {kind}")
        if not low <= a["amount"] <= high:
            fail(f"a {kind} must be to {low}" + (f" up to {high}" if high > low else "") + f", not {a['amount']}")
        s.complete_bet_or_raise_to(a["amount"])

    def label(self, seat, k, run):
        return describe(self.types[k].from_game("".join(self.shown[seat]), "".join(c for place, c in enumerate(self.boards[run or 1]) if place not in self.state.out)))

    def win(self, a):
        s = self.state
        if self.wins is None:
            if s.status:
                fail("the hand is not over")
            self.wins = {}
            for op in s.operations:
                if isinstance(op, ops.ChipsPushing) and not s.folded_status:
                    for run, k, i, amount in s.winnings(op, lambda i: "".join(self.shown[self.seats[i]])):
                        half = halves(self.types)[k] if len(self.types) > 1 and k is not None else None
                        for seat in (seat for seat, place in self.places.items() if place == i):
                            self.wins[run, op.pot_index, half, seat] = (amount, k or 0)
        if s.folded_status:  # PokerKit counts an unmatched bet here, the format does not; the pots were checked before
            return
        run = a.get("run")
        key = run, a["pot"], a["half"], a["seat"]
        if key not in self.wins:
            fail(f"seat {a['seat']} does not win " + (f"the {a['half']} half of " if a["half"] else "") + f"pot {a['pot']}" + (f" of run {run}" if run else ""))
        amount, k = self.wins.pop(key)
        if amount != a["amount"]:
            fail(f"seat {a['seat']} wins {amount} of pot {a['pot']}, not {a['amount']}")
        if a["hand"] is not None and a["hand"] != (label := self.label(a["seat"], k, run)):
            fail(f"seat {a['seat']} has {label}, not {a['hand']}")


def _check_rules(hand) -> _Rules:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            rules = _Rules(hand)
        except HandError:
            raise
        except Exception:
            raise HandError("game: PokerKit cannot play these rules and stakes") from None
        for i, a in enumerate(hand["actions"]):
            if a["type"] == "gap":
                return rules
            try:
                _numbered(i, rules.apply, a)
            except HandError:
                raise
            except Exception:  # PokerKit messages are about its own objects
                raise HandError(f"PokerKit refuses this {a['type']}", i + 1) from None
        final = {seat: rules.state.stacks[i] for seat, i in rules.places.items()}
        if any(final[r["seat"]] != r["stack"] for r in hand["results"]):
            fail("results: PokerKit ends with other stacks")
        return rules


# ---- interface

@dataclass(frozen=True)
class Compiled:
    hand: dict
    steps: list[dict]


def compile_hand(obj: dict) -> Compiled:
    """Check a hand fully. `steps` has the table after each action. Raises HandError."""
    hand = _read(obj)
    states = _replay(hand)
    _check_rules(hand)
    return Compiled(hand, states)


def _whole(text):
    x = float(text)  # 40.0 and 4e1 are 40 for JavaScript too
    return int(x) if x.is_integer() else x


def loads(text: str) -> tuple[list[dict], list[dict]]:
    """Text of a file -> (hands, errors). errors: [{"hand", "action", "message"}], numbers from 1. Good hands are kept."""
    def file(message):
        return [], [{"hand": None, "action": None, "message": message}]

    if len(text) > LIMITS["bytes"] or len(text.encode("utf-8", "surrogatepass")) > LIMITS["bytes"]:
        return file(f"the file is over {LIMITS['bytes'] // 1048576} MB")
    try:
        data = json.loads(text, parse_float=_whole, parse_int=lambda x: int(x) if len(x) < 40 else float(x), parse_constant=lambda _: 1 / 0)
    except (ValueError, ArithmeticError, RecursionError):
        return file("the file is not JSON")
    try:
        todo = [data]
        if type(data) is dict and "hands" in data:
            _fields(data, "file", ["v", "hands"])
            if type(data["v"]) is not int or data["v"] not in VERSIONS:
                fail("file: only versions 1 to 25 can be read")
            todo = _list(data["hands"], "hands", 1, LIMITS["hands"])
    except HandError as e:
        return file(e.message)
    hands, errors = [], []
    for i, o in enumerate(todo):
        try:
            hands.append(compile_hand(o).hand)
        except HandError as e:
            errors.append({"hand": i + 1, "message": e.message, "action": e.action})
    return hands, errors


def anonymize(hand: dict) -> dict:
    """Without id, time, names, `me` and every down card that was not shown to the table."""
    h = _read(hand)
    h.pop("id", None)
    h.pop("at", None)
    h["me"] = None
    for i, s in enumerate(h["seats"]):
        s["name"] = f"Seat {i + 1}"
    for a in h["actions"]:
        if "down" in a:
            a["down"] = ["??"] * len(a["down"])
        if a["type"] == "draw" or a["type"] in PICKS:
            a["cards"] = ["??"] * len(a["cards"])
        if a["type"] == "gap":
            for g in a["hands"]:
                g["cards"] = g["cards"] if g["shown"] else ["??"] * len(g["cards"])
    return h


def _json(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def dumps(hands: dict | list[dict]) -> str:
    """File text of one hand or a list, the same bytes the browser writes. Raises HandError rather than write a broken file."""
    def one(h):
        h = _read(h)
        _replay(h)
        lines = ",\n".join(map(_json, h["actions"]))
        return "{" + ",\n".join(f'"actions":[\n{lines}\n]' if k == "actions" else f"{_json(k)}:{_json(v)}" for k, v in h.items()) + "}"
    if isinstance(hands, dict):
        return one(hands) + "\n"
    _list(hands, "hands", 1, LIMITS["hands"])
    return f'{{"v":{max(h["v"] for h in hands)},"hands":[\n' + ",\n".join(map(one, hands)) + "\n]}\n"


def dump_hand(hand: Hand, seat: int | None = None, names: dict[int, str] | None = None,
              shown: dict[int, list[str]] | None = None, anonymous: bool = False, cents: bool = False) -> dict:
    """A finished engine hand as `seat` saw it (None: as the public did). Built from view(), so it holds nothing that seat may not see.
    `cents`: the hand counted in hundredths."""
    if not hand.done:
        raise ValueError("the hand is not over")
    view, rules, stakes = hand.view(seat), rules_of(hand.game, hand.name), asdict(hand.stakes)
    if hand.flip and ("lots" in rules or "boards" in rules or any(s["draw"] and s["draw"] != "die" for s in rules["streets"])):  # other rules than the game's own, so another key
        rules = {**{k: v for k, v in rules.items() if k not in ("lots", "boards")}, "key": f"{hand.game}_flip", "streets": _streets(flip_streets(hand.game))}
    if hand.double and "boards" not in rules:
        rules = {**rules, "key": rules["key"] + ("2" if rules["key"].endswith("_flip") else "_double"), "name": name_of(hand.game, True, hand.name), "boards": 2}
    if rules["limit"] != hand.rules["limit"]:  # a dice bomb
        rules = {**rules, "key": f"{rules['key']}_pot", "name": pot_limit(rules["name"]), "limit": hand.rules["limit"]}
    blinds, fixed = rules["forced"] == "blinds", rules["limit"] == "fixed"
    small, sb = stakes["small_bet"], stakes["small_blind"]
    # A flip is written as what it is: a hand in which the ante is everyone's whole stack, or more than that for some. So files need no new words for it.
    start = {s: min(hand.flip or stack, stack) for s, stack in hand.start}
    if "team" in rules:  # and here: what the richer of two partners has beyond the other is not in the hand
        start = {s: stack - hand.aside[s] for s, stack in start.items()}
    ends = {s: stack - (dict(hand.start)[s] - start[s]) for s, stack in hand.stacks().items()}
    cards = {p["seat"]: [c.get("card", "??") for c in p["cards"]] for p in view["players"]}
    boards = [[c["card"] for c in board] for board in view.get("boards", [view["board"]])]
    h = {
        "v": max(8 * cents, 23 * bool(hand.by_dice), 24 * (hand.places > 1), 25 * ("team" in rules), 9 * bool(hand.straddle), 17 * bool(hand.raked), 18 * ("lots" in rules), 22 * (hand.game not in GAMES), _picks(rules), *(since for since, kinds in ALL[1:] if any(k in kinds for k in rules["hands"])),
                 11 * ("boards" in rules), 5 * (len(rules["hands"]) > 2), 4 * bool(hand.bomb), 3 * _new_words(rules), len(boards)), "id": hand.id, "game": rules,
        "stakes": {"ante": hand.flip or 0 if blinds else stakes["ante"], "small_blind": (small // 2 if fixed else sb) if blinds else 0,
                   "big_blind": (small if fixed else stakes["big_blind"]) if blinds else 0,
                   "bring_in": 0 if blinds else stakes["bring_in"], "small_bet": small if fixed else 0,
                   "big_bet": 2 * small if fixed else 0},
        **({"bomb": hand.bomb} if hand.bomb else {}), **({"by_dice": {"kind": hand.by_dice, "numbers": [n for _, n in sorted((d["seat"], d["n"]) for d in view["by_dice"]["thrown"])]}} if hand.by_dice else {}), **({"places": hand.places} if hand.places > 1 else {}), **({"cents": True} if cents else {}),
        "button": hand.button, "me": seat,
        "seats": [{"seat": s, "name": (names or {}).get(s, f"Seat {s}"), "stack": stack} for s, stack in sorted(start.items())],
        "complete": True, "actions": [], "results": [{"seat": s, "stack": stack} for s, stack in sorted(ends.items())],
    }
    passes = [dict(p) for q in view["players"] if q["seat"] == seat for p in q.get("passed", [])]
    first = {**cards}  # what each was dealt. You know what you gave away and got since
    for p in reversed(passes):
        first[seat] = [c for c in first[seat] if c not in p["got"]] + p["gave"]
    if seat in first and (lots := (view.get("auction") or {}).get("lots")):  # what you picked in an auction was not dealt to you
        took = [c["card"] for lot in lots if lot["seat"] == seat for c in lot["cards"]]
        first[seat] = [c for c in first[seat] if c not in took]
    table = _Table(h)
    draws = any(s["draw"] is True for s in rules["streets"])

    def add(kind, **rest):
        a = {"type": kind, **rest}
        table.apply(a)
        h["actions"].append(a)

    def back():
        if table.pots is None and (extra := table.excess()):
            add("return", seat=extra[0], amount=extra[1])

    def deal():
        while table.to_deal and (table.in_turn or not table.to_draw):
            s, due = table.to_deal[0]
            at = len(table.player(s).cards)
            known = first[s][at:at + len(due)] if not draws else []  # which card came when is not kept by the engine
            known += ["??"] * (len(due) - len(known))
            down = [c if s == seat else "??" for c, kind in zip(known, due) if kind == "d"]
            up = [c for c, kind in zip(known, due) if kind == "u"]
            add("deal", seat=s, **({"down": down} if down else {}), **({"up": up} if up else {}))
        while table.to_board and not table.to_draw:
            before = len(table.board2 if table.run == 2 else table.board)
            add("board", **({"run": table.run} if table.run else {}), cards=boards[(table.run or 1) - 1][before:before + table.to_board])

    log = view["log"]
    for e, following in zip(log, [*log[1:], {}]):
        kind = e["type"]
        if kind == "join" or table.mates and (kind in ("ante", "blind") and table.ring.index(table.player(e["seat"])) >= len(table.ring) // 2 or kind == "fold" and table.player(e["seat"]).folded):
            continue  # the partner does the same, which a file does not say
        if kind in ("street", "show", "muck") and table.street >= 0 or kind == "auction" and hand.bomb:
            back()
        if kind == "street":
            add(kind, name=e["name"])
        elif kind == "draw":
            add(kind, seat=e["seat"], cards=["??"] * e["count"], **({"open": True} if e.get("open") else {}))
        elif kind == "pass":
            gave = passes[0]["gave"] if e["seat"] == seat else passes[0]["got"] if e["to"] == seat else ["??"] * e["count"]
            add(kind, seat=e["seat"], cards=list(gave))
            if passes and following.get("type") != "pass":  # the last one of this pass
                passes.pop(0)
        elif kind in PICKS:
            own = kind == "split" and e["seat"] == seat and not draws  # with a draw to come the cards were dealt unknown
            add(kind, seat=e["seat"], cards=cards[seat][:table.cut] if own else ["??"] * (table.cut if kind == "split" else _thrown(rules)))
        elif kind == "draw_open":
            add("deal", seat=e["seat"], up=[e["card"]["card"]])
        elif kind == "draw_keep":
            add(kind, seat=e["seat"], keep=e["keep"])
        elif kind in ("reshuffle", "run_twice"):
            add(kind)
        elif kind == "show":
            add(kind, seat=e["seat"], cards=cards[e["seat"]])
        elif kind in ("fold", "check", "muck"):
            add(kind, seat=e["seat"])
        elif kind == "die":
            add(kind, n=e["n"])
        elif kind == "auction":
            add(kind, lots=[[c["card"] for c in lot["cards"]] for lot in view["auction"]["lots"]])
        elif kind == "take":
            add(kind, seat=e["seat"], cards=next([c["card"] for c in lot["cards"]] for lot in view["auction"]["lots"] if lot["seat"] == e["seat"]))
        elif kind not in ("win", "turned"):
            add(kind, seat=e["seat"], amount=e["amount"])
        if kind in ("street", "draw", "draw_keep", "reshuffle") and following.get("type") not in ("reshuffle", "draw_open"):
            deal()
    back()
    if hand.raked:
        add("rake", amount=hand.raked)
    for w in view["wins"]:
        add("win", **{k: w[k] for k in ("run", *FIELDS["win"]) if k in w})
    opened = {int(s): [c["card"] for c in xs] for s, xs in hand.opened_cards().items()}
    for s, xs in sorted(({**(shown or {}), **opened}).items()):
        if not all([c, True] in table.player(s).cards for c in xs):
            add("show", seat=s, cards=list(xs))
    return anonymize(h) if anonymous else _read(h)


VARIANTS = {"td27": "F2L3D", "lhe": "FT", "o8": "FO/8", "razz": "FR", "stud": "F7S", "stud8": "F7S/8", "nlhe": "NT", "plo": "PO"}


def to_phh(hand: dict) -> str:
    """The hand in PokerKit's PHH format. PHH has no split of wins or odd chips, and gives those its own way."""
    hand = compile_hand(hand).hand
    g, stakes = hand["game"], hand["stakes"]
    if g["key"] not in VARIANTS or not hand["complete"] or "bomb" in hand or any(a["type"] in ("run_twice", "rake") for a in hand["actions"]):
        fail("this hand cannot be written as PHH")
    ring = [p.seat for p in _Table(hand).ring]
    by_seat = {s["seat"]: s for s in hand["seats"]}
    ends = {r["seat"]: r["stack"] for r in hand["results"]}
    actions, over = [], False
    for a, skipped in zip(hand["actions"], _check_rules(hand).skipped):
        kind, p = a["type"], f"p{ring.index(a['seat']) + 1}" if "seat" in a else None
        over = over or kind == "win"
        text = "".join(a.get("cards", a.get("down", []) + a.get("up", [])))
        line = {"deal": f"d dh {p} {text}", "board": f"d db {text}", "fold": f"{p} f", "check": f"{p} cc", "call": f"{p} cc",
                "bring_in": f"{p} pb", "draw": f"{p} sd {text}".strip(), "show": f"{p} sm {text}", "muck": f"{p} sm"}.get(kind)
        if kind in ("bet", "raise", "complete"):
            line = f"{p} cbr {a['amount']}"
        if line and not over:
            actions.append(line)
        actions += [f"p{i + 1} cc" for i in skipped]
    posts = [stakes["small_blind"], stakes["big_blind"], *(a["amount"] for a in hand["actions"] if a["type"] == "straddle")]
    rules = {"blinds_or_straddles": posts + [0] * (len(ring) - len(posts))} \
        if g["forced"] == "blinds" else {"bring_in": stakes["bring_in"]}
    rules |= {"small_bet": stakes["small_bet"], "big_bet": stakes["big_bet"]} if g["limit"] == "fixed" else {"min_bet": stakes["big_blind"]}
    history = HandHistory(
        variant=VARIANTS[g["key"]], antes=[stakes["ante"]] * len(ring), starting_stacks=[by_seat[s]["stack"] for s in ring],
        ante_trimming_status=True, full_blind_or_straddle_status=True, actions=actions, seats=[s + 1 for s in ring],
        players=[by_seat[s]["name"].replace("'", "\u2019") for s in ring], finishing_stacks=[ends[s] for s in ring], **rules)
    try:
        list(history)
    except ValueError:  # its limit games treat a raise after a short all-in differently
        fail("PokerKit's PHH reader cannot play this hand")
    return history.dumps() + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("check", "phh"):
        print("usage: python -m poker.handfile check|phh FILE", file=sys.stderr)
        return 2
    try:
        with Path(argv[1]).open("rb") as f:
            text = f.read(LIMITS["bytes"] + 1).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        print("cannot read the file as UTF-8 text", file=sys.stderr)
        return 2
    hands, errors = loads(text)
    for e in errors:
        where = [f"{k} {e[k]}" for k in ("hand", "action") if e[k] is not None]
        print(": ".join([", ".join(where), e["message"]] if where else [e["message"]]), file=sys.stderr)
    if argv[0] == "check":
        print(f"{len(hands)} ok, {len(errors)} broken")
    elif hands:
        try:
            print(to_phh(hands[0]), end="")
        except HandError as e:
            print(e, file=sys.stderr)
            return 1
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
