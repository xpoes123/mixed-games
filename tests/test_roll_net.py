"""What the page says a call costs and gets back during a roll ("Calling costs 780 and gets 1,360 back", worth() in static/table.js) against what the engine pays for that call."""
import os
import random
import re

import pytest

from poker.engine import Hand
from poker.games import DOUBLE, READY, Stakes, game as game_of
from test_engine import choose_cards, drawable
from test_review import STATIC, node

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
HANDS = int(os.environ.get("HANDS", 40))  # for each game


def facing_the_last_bet(game, rng, by_dice=None):
    """A random hand up to a river decision that a roll may settle, with uneven stacks. None if it ends before."""
    game, double = game.removesuffix("+2"), game.endswith("+2")  # two boards
    n = rng.randint(2, min(6, game_of(game).seats))
    seats = [(i, rng.choice([60, 150, 400, 1000, 2000]) + rng.randint(0, 9)) for i in range(n)]
    hand = Hand.new("h", game, seats, rng.randrange(n), Stakes(), bomb=23 if by_dice else rng.choice([None, None, 23]), double=double, rake=rng.choice([None, (5, 0), (10, 40)]), by_dice=by_dice)
    while not hand.done and not hand.last_call:
        legal = hand.legal()
        if choose_cards(hand, rng):
            pass
        elif legal["draw"]:
            hand.act(hand.to_act, "draw", cards=rng.sample(drawable(legal), rng.randint(0, 3)))
        elif legal["raise"] and rng.random() < (.8 if hand.view(None)["street"] == "river" else .25):
            k = legal["raise"]
            hand.act(hand.to_act, k["kind"], rng.choice([k["min"], k["max"], rng.randint(k["min"], k["max"])]))
        elif legal["call"] and rng.random() < .1:
            hand.act(hand.to_act, "fold")
        else:
            hand.act(hand.to_act, "check" if legal["check"] else "call")
    return None if hand.done else hand


def spots(game, rng, many, by_dice=None):
    """(the state's hand and the opened cards as the page gets them, what a call wins in truth, are there side pots, is the pot shared), for a call and a fold."""
    out = []
    while len(out) < 2 * many:
        if not (hand := facing_the_last_bet(game, rng, by_dice)):
            continue
        seat, d = hand.to_act, hand.dump()
        before = next(p["stack"] for p in hand.view(None)["players"] if p["seat"] == seat)
        net = None
        for pick in ("call", "fold"):
            h = Hand.load(d)
            h.open_hands()
            h.act(seat, pick)
            assert h.done
            view = h.view(None)
            if pick == "call":
                net = h.stacks()[seat] - before
                kinds = len({w["pot"] for w in view["wins"]}) > 1, len({w["seat"] for w in view["wins"]}) > 1
            out.append([view | {"roll": {"seat": seat, "call": 50, "roll": 1, "picked": pick}, "seals": []}, h.opened_cards(), net, *kinds, dict(zip(("rake", "rake_cap"), hand.rake or (0, 0)))])
    return out


def page(cases):
    source = (STATIC / "table.js").read_text()
    [rules] = re.findall(r"^(const RANKS = .*?)^const W = ", source, re.S | re.M)
    [worth] = re.findall(r"^(  function worth\(h\) \{.*?^  \})", source, re.S | re.M)
    [opened] = re.findall(r"^  const openOf = .*$", source, re.M)
    [less] = re.findall(r"^  const less = .*$", source, re.M)
    [codes] = re.findall(r"^  const codes = .*$", source, re.M)
    [left] = re.findall(r"^export (const left = .*)$", (STATIC / "die.js").read_text(), re.M)
    [street] = re.findall(r"^  const STREET = .*$", source, re.M)
    return node(f"""import {{ readFileSync }} from "node:fs";
import {{ byDice, byNumber as cutPots, rakeOf, rakeShares, tooFew }} from "{STATIC}/ending.js";
import {{ FIVE }} from "{STATIC}/parts.js";
import {{ gameOf, keyOf as gameKey, recipe, splitOf }} from "{STATIC}/recipes.js";
import {{ FOUR, LINES, LINES4, lowOf, lowWords }} from "{(STATIC / 'review-worker.js').as_uri()}";
const gameName = (id) => id;
{rules}
let S;
{codes}
{left}
{street}
{opened}
{less}
{worth}
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([h, shown, table]) => {{ S = {{ shown, table }}; const w = worth(h); return w.back - w.cost; }})));
""", [[*c[:2], c[5]] for c in cases])


@pytest.mark.parametrize("game", [*READY, "h2-9", "s5-9-five-bacc-jack", "s5-2x-most-few", "o5-dice-five-bacc", "o5-16-pass-bid-most", "s4-9x2-draw", *(f"{g}+2" for g in READY if g in DOUBLE)])
def test_calling_wins_or_loses_what_the_engine_pays(game):
    cases = spots(game, random.Random(game), HANDS * (5 if game_of(game.removesuffix("+2")).auction else 1))  # somebody all in with the bid alone is rare
    off = [abs(said - c[2]) for said, c in zip(page(cases), cases, strict=True)]
    print(f"{game}: {len(cases) // 2} hands, side pots {sum(c[3] for c in cases) // 2}, shared {sum(c[4] for c in cases) // 2}, "
          f"call and fold differ {sum(a != b for a, b in zip(off[::2], off[1::2]))}, not exact {sum(x > 0 for x in off)}, most {max(off)} chips")
    assert max(off) <= 6  # odd chips of parts and side pots go to somebody whole
