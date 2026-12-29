"""docs/HANDS.md, both readers. The JavaScript runs in node on the same files and hands; every answer must be the same."""
import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from pokerkit import HandHistory

from poker import engine, handfile as hf
from poker.engine import CARDS, Hand
from poker.games import SINGLES as READY, Stakes  # teams: test_teams_files.py
from test_engine import choose_cards, drawable

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
ROOT = Path(__file__).parent.parent
FILES = {p.stem: p.read_text() for p in sorted((ROOT / "tests/hands").glob("*.json"))}
BROKEN = json.loads(FILES.pop("broken"))
HANDS = int(os.environ.get("PLAYOUTS", 400))
# Until handfile.js reads version 3 and knows the newer games, the two are compared without those. This switches itself on.
JS = (ROOT / "poker/static/handfile.js").read_text()
JS_READS_2, JS_READS_3 = "run_twice" in JS, "draw_keep" in JS
JS_GAMES = list(hf.GAMES)
JS_FILES = {name: text for name, text in FILES.items() if (JS_READS_2 or not text.startswith('{"v":2')) and (JS_READS_3 or not text.startswith('{"v":3'))
            and not any(f'"key":"{g}"' in text for g in set(hf.GAMES) - set(JS_GAMES))}
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def node(body, data):
    """Runs `body` with `h` = handfile.js and `data`, gives back what it returns."""
    script = f"""import * as h from {json.dumps((ROOT / "poker/static/handfile.js").as_uri())};
        import {{readFileSync}} from "node:fs";
        const data = JSON.parse(readFileSync(0, "utf8"));
        const run = (f) => {{ try {{ return f(); }} catch (e) {{
          if (!(e instanceof h.HandError)) throw e; return {{message: e.message, action: e.action}}; }} }};
        const answer = await (() => {{ {body} }})();
        if ({{}}.polluted !== undefined) throw new Error("prototype polluted");
        process.stdout.write(JSON.stringify(answer));"""
    p = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(data), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def plain(x):
    return json.loads(json.dumps(x))


def js_differs(errors):
    return not JS_READS_3 and any("version" in e["message"] for e in errors)


def broken_text(case):
    o = json.loads(FILES[case["file"]])
    for op, path, *value in case["edits"]:
        *way, key = path
        at = o
        for k in way:
            at = at[k]
        if op == "set":
            at[key] = value[0]
        elif op == "cut":
            del at[key]
        else:
            at.insert(key, value[0])
    return json.dumps(o)


def draw(hand, r):
    """One step of a draw, if there is one."""
    if choose_cards(hand, r):
        return True
    legal = hand.legal()
    if legal["draw"]:
        away = r.sample(drawable(legal), r.choice([0, 1, 1, 2, 5]))
        hand.act(hand.to_act, "draw", None, away, len(away) == 1 and r.random() < .8)
    elif legal["draw_keep"]:
        hand.act(hand.to_act, "draw_keep", flag=r.random() < .5)
    return legal["draw"] or legal["draw_keep"]


def stacked(d, r):
    """A dump with known decks, the one for when the stub runs out too, so that a seed always gives the same hand."""
    decks = [d["decks"][0] | {"cards": r.sample(CARDS, 52), "order": list(range(52))} for _ in range(3)]
    return Hand.load(d | {"decks": decks} | ({"dice": [{**x, "n": r.randint(1, 6)} for x in d["dice"]]} if d.get("dice") else {}))


def random_hand(seed):
    """A finished engine hand with short stacks, side pots and all-ins in most of them."""
    r = random.Random(seed)
    seats = sorted(r.sample(range(6), r.randint(2, 6)))
    start = {s: r.choice([r.randint(1, 30), r.randint(20, 300), 1000]) for s in seats}
    d = Hand.new(f"h{seed}", READY[seed % len(READY)], list(start.items()), (button := r.choice(seats)), Stakes()).dump()
    left = sorted(seats, key=lambda s: (s <= button, s))[2:3]
    d["straddle"] = seed % 4 == 1 and any(start[s] > 20 for s in left)
    hand = stacked(d, r)
    while not hand.done:
        if draw(hand, r):
            continue
        legal, options = hand.legal(), []
        options += ["check"] * 3 if legal["check"] else ["fold"]
        options += ["call"] * 3 if legal["call"] else []
        options += ["raise"] * 2 if legal["raise"] else []
        action, amount = r.choice(options), None
        if action == "raise":
            raising = legal["raise"]
            action = raising["kind"]
            amount = r.choice([raising["min"], raising["max"], r.randint(raising["min"], raising["max"])])
        hand.act(hand.to_act, action, amount)
    return hand, start, r.choice([None, *seats])


def open_cards(hand):
    """Dealt face up in a draw, so everybody saw them, kept or not. Or in the middle, in an auction."""
    view = hand.view(None)
    return {e["card"]["card"] for e in view["log"] if e["type"] == "draw_open"} | {c["card"] for lot in view.get("auction", {}).get("lots", []) for c in lot["cards"]}


def record(hand, start, me, shown=None):
    """What the browser has: the state's hand, with names and starting stacks added."""
    view = plain(hand.view(me))
    return {"id": view["hand"], "game": view["game"], "button": view["button"], "stakes": asdict(hand.stakes), "me": me,
            "board": view["board"], **{k: view[k] for k in ("boards", "kind", "bomb", "by_dice", "places", "double", "rake") if k in view}, **({"lots": view["auction"]["lots"]} if "auction" in view else {}), "log": view["log"], "wins": view["wins"], "shown": shown or {}, **({"dice": [d["n"] for d in view["dice"]["thrown"]]} if "dice" in view else {}),
            "players": [{"seat": p["seat"], "name": f"Seat {p['seat']}", "stack_start": start[p["seat"]], "end": p["stack"],
                         "cards": p["cards"], "folded": p["folded"], "shown": p["shown"]} for p in view["players"]],
            "passed": next((p["passed"] for p in view["players"] if "passed" in p), [])}


@pytest.fixture(scope="module")
def played():
    return [random_hand(seed) for seed in range(HANDS)]


@pytest.fixture(scope="module")
def played_js(played):
    return [x for x in played if x[0].game in JS_GAMES]


# ---- fixtures

@pytest.mark.parametrize("name", FILES)
def test_good_files_pass_the_full_rules(name):
    hands, errors = hf.loads(FILES[name])
    assert hands and not errors
    assert hf.dumps(hands if name == "session" else hands[0]) == FILES[name]
    for hand in hands:
        steps = hf.compile_hand(hand).steps
        assert len(steps) == len(hand["actions"])
        start = {s["seat"]: s["stack"] for s in hand["seats"]}
        rakes = [a["amount"] for a in hand["actions"] if a["type"] == "rake"]
        for state in steps[:-1] if not hand["complete"] else steps:
            assert all(start[s] - state["put"][s] + state["won"][s] == state["stacks"][s] for s in start)
            assert sum(state["stacks"].values()) + state["pot"] + (sum(rakes) if any(a["type"] == "rake" for a in hand["actions"][:state["n"]]) else 0) == sum(start.values())


@pytest.mark.parametrize("case", BROKEN, ids=lambda c: c["why"])
def test_broken_files_name_the_action_and_the_reason(case):
    assert hf.loads(broken_text(case)) == ([], [{"hand": 1, "message": case["error"], "action": case["at"]}])


@needs_node
def test_javascript_agrees_on_every_fixture():
    texts = list(JS_FILES.values())
    answers = node("return data.map((t) => { const p = h.parse(t); return {...p, steps: p.hands.map(h.steps),"
                   " text: h.stringify(/^{\"v\":[1-5],\"hands\"/.test(t) ? p.hands : p.hands[0]), anon: h.stringify(p.hands, {anonymous: true})}; });", texts)
    for text, js in zip(texts, answers):
        hands, errors = hf.loads(text)
        assert js["errors"] == errors == []
        assert js["hands"] == hands and js["text"] == text
        assert js["steps"] == plain([hf.compile_hand(h).steps for h in hands])
        assert js["anon"] == hf.dumps([hf.anonymize(h) for h in hands])
    broken = [c for c in BROKEN if c["file"] in JS_FILES and not js_differs([{"message": c["error"]}])]
    for case, js in zip(broken, node("return data.map(h.parse);", [broken_text(c) for c in broken])):
        if case.get("python_only"):
            assert not js["errors"], case["why"]
        else:
            assert js == {"hands": [], "errors": [{"hand": 1, "action": case["at"], "message": case["error"]}]}, case["why"]


@needs_node
def test_both_know_the_same_games_and_limits():
    assert node("return [Object.fromEntries(h.GAMES), h.LIMITS, h.VERSION];", 0) == [{g: hf.GAMES[g] for g in JS_GAMES}, hf.LIMITS, hf.VERSION]


def test_each_game_family_and_action_has_a_fixture():
    hands = [h for text in FILES.values() for h in hf.loads(text)[0]]
    assert {h["game"]["key"] for h in hands} >= set(hf.GAMES)
    assert {a["type"] for h in hands for a in h["actions"]} == set(hf.FIELDS)


# ---- engine hands

def test_engine_hands_round_trip(played):
    seen = set()
    for hand, start, me in played:
        obj = hf.dump_hand(hand, me)
        compiled = hf.compile_hand(json.loads(hf.dumps(obj)))
        assert compiled.hand == obj
        last, view = compiled.steps[-1], hand.view(me)
        assert last["stacks"] == hand.stacks() and last["pot"] == 0
        assert sum(last["won"].values()) == view["pot"] == sum(s["pot"] for s in compiled.steps if s["type"] != "win" and
                                                               compiled.steps[s["n"]]["type"] == "win")
        assert last["revealed"] == sorted(p["seat"] for p in view["players"] if p["shown"])
        assert last["folded"] == sorted(p["seat"] for p in view["players"] if p["folded"])
        kinds = [a["type"] for a in obj["actions"]]
        seen |= {"return"} & set(kinds)
        seen |= {"side pot" for a in obj["actions"] if a["type"] == "win" and a["pot"]}
        seen |= {"split" for i, a in enumerate(obj["actions"]) if a["type"] == "win" and i
                 and obj["actions"][i - 1].get("pot") == a["pot"]}
        seen |= {"short post" for a in obj["actions"] if a["type"] == "blind" and a["amount"] not in (5, 10)}
    assert seen == {"return", "side pot", "split", "short post"}


def test_steps_match_the_engine_at_every_decision(played):
    """Pots, stacks, whose turn it is and the price, compared with a second run of the same hand."""
    for hand, _, _ in played[:200]:
        states = [s for s in hf.compile_hand(hf.dump_hand(hand)).steps if s["to_act"] is not None]
        d = hand.dump()
        actions = d.pop("actions")
        d["v"] %= 100  # nothing is passed yet
        again = Hand.load(d | {"actions": []})
        assert len(states) == sum(a[1] not in ("bid", "order", "take", "deal") for a in actions)
        left = iter(states)
        for action in actions:
            if action[1] in ("bid", "order", "take", "deal"):
                again.bid(action[0], action[2]) if action[1] == "bid" else again.close_bids(action[3]) if action[1] == "order" else again.act(*action) if action[1] == "take" else again.deal_next()
                continue
            state = next(left)
            view = again.view(None)
            if again.to_pass:  # a file tells it from the left of the button, whoever was first
                assert state["to_call"] is None and state["street"] == again.view(None)["street"]
                again.act(*action)
                continue
            assert state["to_act"] == again.to_act and state["to_call"] == (None if action[1].startswith(("draw", "discard", "split")) else again.legal()["call"] or 0)
            assert state["pot"] == view["pot"] and state["street"] == view["street"]
            assert state["pots"] == [{**p, "seats": sorted(p["seats"])} for p in view["pots"]]
            assert state["board"] == [c["card"] for c in view["board"]]
            for p in view["players"]:
                assert (state["stacks"][p["seat"]], state["bets"][p["seat"]]) == (p["stack"], p["bet"])
            again.act(*action)


@needs_node
def test_from_record_equals_the_python_export(played_js):
    hands = [(hand, record(hand, start, me), me) for hand, start, me in played_js]
    answers = node("return data.map((r) => run(() => { const x = h.fromRecord(r), t = h.stringify(x);"
                   " return [x, h.steps(x), t, h.parse(t).errors, h.anonymize(x)]; }));", [r for _, r, _ in hands])
    for (hand, _, me), js in zip(hands, answers):
        obj = hf.dump_hand(hand, me)
        assert js == plain([obj, hf.compile_hand(obj).steps, hf.dumps(obj), [], hf.dump_hand(hand, me, anonymous=True)])


@needs_node
def test_records_with_a_missing_tail_still_open(played_js):
    records = []
    for n, (hand, start, me) in enumerate(played_js):
        r = record(hand, start, me) | {"complete": False}
        cut = random.Random(n).randint(0, len(r["log"]))
        r["log"] = r["log"][:cut + (r["log"][cut:cut + 1] or [{}])[0].get("type", "").startswith("reshuffle")]  # no log ends between the street and its reshuffle: the board card may be one that was thrown away
        records.append(r)
    records[0]["players"][0]["end"] += 7  # does not add up: the stacks become unknown
    records[1]["players"][0].pop("end")
    answers = node("return data.map((r) => run(() => { const x = h.fromRecord(r); return [x, h.steps(x), h.stringify(x)]; }));", records)
    for i, (r, js) in enumerate(zip(records, answers)):
        assert type(js) is list, js
        obj, steps, text = js
        assert hf.loads(text) == ([obj], []) and steps == plain(hf.compile_hand(obj).steps)
        assert steps[-1]["type"] == "gap" and steps[-1]["done"]
        if i > 1:
            assert steps[-1]["stacks"] == {str(p["seat"]): p["end"] for p in r["players"]}
    assert all(x["stack"] is None for x in answers[0][0]["results"])


def refilled(seed, away=5):
    """Seat 0 folds on the flop, the other five throw away five or four cards each. The deck runs out, so the folded cards are dealt again."""
    d = Hand.new("r", "drawmabacc", [(s, 100) for s in range(6)], 5, Stakes()).dump()
    hand = stacked(d, random.Random(seed))
    while not hand.done:
        legal = hand.legal()
        if legal["draw"]:
            hand.act(hand.to_act, "draw", None, list(range(away)))
        elif hand.to_act == 0 and hand.view(None)["street"] == "flop":
            hand.act(0, "fold")
        else:
            hand.act(hand.to_act, "check" if legal["check"] else "call")
    return hand


@pytest.mark.parametrize("away", [5, 4])  # to another player, and to the board
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 5])
def test_a_folded_card_may_be_dealt_again(seed, away):
    hand = refilled(seed, away)
    mine = [c["card"] for p in hand.view(0)["players"] if p["seat"] == 0 for c in p["cards"]]
    others = [c["card"] for p in hand.view(None)["players"] if p["seat"] for c in p["cards"] if "card" in c] + [c["card"] for c in hand.view(None)["board"]]
    assert set(mine) & (set(others) if away == 5 else {c["card"] for c in hand.view(None)["board"]}) and len(set(others)) == len(others)
    start, log = {s: 100 for s in range(6)}, hand.view(0)["log"]
    whole = hf.dump_hand(hand, 0)
    assert hf.loads(hf.dumps(whole)) == ([whole], [])
    # The folded hand shown afterwards, to somebody who had not seen it.
    late = hf.dump_hand(hand, 3, shown={0: mine})
    assert hf.loads(hf.dumps(late)) == ([late], [])
    records = [record(hand, start, 0), record(hand, start, 3, shown={"0": mine})]
    records += [record(hand, start, me) | {"complete": False, "log": log[:n]} for me in (0, 3) for n in range(len(log) + 1)]
    # Still refused: the same card twice among those who are in, or in one hand.
    gap = {"type": "gap", "board": [], "wins": [], "hands": [{"seat": 1, "cards": ["As"], "folded": False, "shown": True}, {"seat": 2, "cards": ["As"], "folded": False, "shown": True}]}
    twice = whole | {"complete": False, "actions": [gap]}
    same = whole | {"complete": False, "actions": [gap | {"hands": [{"seat": 1, "cards": ["As", "As"], "folded": True, "shown": True}]}]}
    for bad in (twice, same):
        with pytest.raises(hf.HandError, match="a card appears twice"):
            hf.compile_hand(bad)
    if not shutil.which("node"):
        return
    answers, refused = node("return [data[0].map((r) => run(() => { const x = h.fromRecord(r); return [x, h.steps(x)]; })), data[1].map(h.verify)];", [records, [twice, same]])
    assert answers[0][0] == plain(whole) and answers[1][0] == plain(late)
    for js in answers:
        assert type(js) is list, js
        assert js[1] == plain(hf.compile_hand(js[0]).steps)
    assert refused == [{"message": "a card appears twice", "action": 1}] * 2


@needs_node
def test_cards_shown_by_choice():
    hand, start, _ = next(random_hand(n) for n in range(1000) if random_hand(n)[0].game in ("nlhe", "plo") and len(random_hand(n)[0].view(None)["wins"]) == 1
                          and not random_hand(n)[0].view(None)["wins"][0]["hand"])
    winner = hand.view(None)["wins"][0]["seat"]
    mine = [c["card"] for c in next(p for p in hand.view(winner)["players"] if p["seat"] == winner)["cards"]]
    for viewer in (winner, None):
        js = node("return h.fromRecord(data);", record(hand, start, viewer, shown={str(winner): [{"card": mine[1], "deck": 0, "i": 3, "salt": "0" * 32}]}))
        assert js == plain(hf.dump_hand(hand, viewer, shown={winner: [mine[1]]}))
        cards = hf.compile_hand(js).steps[-1]["cards"][winner]
        assert {"card": mine[1], "up": True} in cards and (viewer is None) == (mine[0] not in json.dumps(js))
        assert mine[0] not in hf.dumps(hf.anonymize(js)) and mine[1] in hf.dumps(hf.anonymize(js))


@needs_node
def test_records_of_stud_and_draw_hands():
    """Made from the fixtures, since the engine does not play these yet."""
    records, wanted = [], []
    for name in ("stud-showdown", "stud8-split", "razz-fold", "td27-three-draws", "td27-reshuffle", "o8-quartered"):
        obj = json.loads(FILES[name])
        steps = hf.compile_hand(obj).steps
        log = [{"type": "draw", "seat": a["seat"], "count": len(a["cards"])} if a["type"] == "draw" else a
               for a in obj["actions"] if a["type"] not in ("deal", "board", "return")]
        me, last = obj["me"], steps[-1]
        held = [[c["card"] or "??" for c in s["cards"][me]] for s, after in zip(steps, [*steps[1:], None])
                if after is None or after["type"] == "street" and s["street"]] if me is not None else None
        records.append({"game": obj["game"]["key"], "stakes": asdict(Stakes()), "button": obj["button"], "me": me, "board": last["board"],
                        "log": log, "wins": [a for a in obj["actions"] if a["type"] == "win"],
                        "players": [{"seat": s["seat"], "name": s["name"], "start": s["stack"], "held": held if s["seat"] == me else None,
                                     "cards": [c["card"] or {"down": True} for c in last["cards"][s["seat"]]]} for s in obj["seats"]]})
        wanted.append(obj)
    assert node("return data.map((r) => run(() => h.fromRecord(r)));", records) == wanted


@needs_node
def test_a_file_from_before_auction_drawmabacc_had_a_name():
    new = json.loads(FILES["auctionbacc-draw"])
    old = {**new, "v": 22, "game": {**new["game"], "key": "o5-draw-bid-five-bacc", "name": "Friday"}}
    text = hf.dumps(old)
    assert hf.loads(text) == ([old], []) and node("return h.parse(data);", text) == {"hands": [old], "errors": []}
    old["game"]["hands"] = ["omaha_high"]
    assert hf.loads(json.dumps(old))[1] and node("return h.parse(data).errors;", json.dumps(old))


# ---- run twice: version 2, or that of the game

SPLIT_V = dict.fromkeys(("drawmaha", "omahabac", "omahajack"), 3) | dict.fromkeys(("drawmabacc", "drawmajack"), 5) | {"tictac": 6, "tictacbacc": 12, "drawmaha49": 13, "tesseract": 14, "pineapple": 7, "irish": 25, "sohe": 10, "sobacc": 20, "sojack": 20, "sodraw": 20, "sodrawbacc": 20, "pass49": 21, "auction": 18, "auctionplo": 18, "auctionbacc": 18, "crayfish": 19}


def random_twice(seed):
    r = random.Random(seed)
    n = r.randint(2, 6)
    start = {s: r.choice([r.randint(11, 60), r.randint(20, 300), 200]) for s in sorted(r.sample(range(6), n))}
    d = Hand.new(f"t{seed}", READY[seed % len(READY)], list(start.items()), r.choice(list(start)), Stakes(), ask_runs=True).dump()
    hand = stacked(d, r)
    while hand.to_act is not None or hand.to_pass or hand.waiting in ("bids", "look"):
        if draw(hand, r):
            continue
        legal = hand.legal()
        if legal["raise"] and r.random() < .5:
            hand.act(hand.to_act, legal["raise"]["kind"], legal["raise"]["max"])
        else:
            hand.act(hand.to_act, "call" if legal["call"] else "check")
    if hand.waiting == "runs":
        hand.choose_runs(2)
    while hand.waiting:
        hand.deal_next()
    return hand, r.choice([None, *start])


def test_hands_run_twice_round_trip():
    twice = 0
    for hand, me in map(random_twice, range(HANDS)):
        obj, view = hf.dump_hand(hand, me), hand.view(me)
        text = hf.dumps(obj)
        assert hf.loads(text) == ([obj], []) and not any(salt in text for salt in hand.dump()["decks"][0]["salts"])
        last = hf.compile_hand(obj).steps[-1]
        assert last["stacks"] == hand.stacks() and last["pot"] == 0 and last["board"] == [c["card"] for c in view["board"]]
        if "boards" not in view:
            assert obj["v"] == max(24 * (hand.places > 1), SPLIT_V.get(hand.game, 1)) and "boards" not in last and "run" not in text.replace("runs", "")
            continue
        twice += 1
        assert obj["v"] == max(24 * (hand.places > 1), SPLIT_V.get(hand.game, 2)) and last["boards"] == [[c["card"] for c in b] for b in view["boards"]]
        assert [{k: w[k] for k in w if k != "type"} for w in obj["actions"] if w["type"] == "win"] == view["wins"]
        anonymous = hf.dumps(hf.dump_hand(hand, me, anonymous=True))
        public = open_cards(hand) | {c["card"] for p in hand.view(None)["players"] for c in p["cards"] if "card" in c} | {c for b in last["boards"] for c in b}
        assert set(re.findall(r'"([2-9TJQKA][cdhs])"', anonymous)) <= public
        # moving a chip from one run to the other is caught
        wins = [a for a in obj["actions"] if a["type"] == "win" and a["pot"] == 0]
        wins[0]["amount"] -= 1
        with pytest.raises(hf.HandError):
            hf.compile_hand(obj)
    assert twice > HANDS / 2


@needs_node
def test_records_of_hands_run_twice():
    hands = [(hand, me) for hand, me in map(random_twice, range(HANDS))]
    records = [record(hand, dict(hand.start), me) for hand, me in hands]
    ends = [r | {"complete": False, "log": r["log"][:random.Random(n).randint(0, len(r["log"]))]} for n, r in enumerate(records)]
    whole, cut = node("return data.map((all) => all.map((r) => run(() => { const x = h.fromRecord(r); return [x, h.steps(x)]; })));", [records, ends])
    assert whole == [plain([obj, hf.compile_hand(obj).steps]) for obj in (hf.dump_hand(hand, me) for hand, me in hands)]
    for r, js in zip(ends, cut):
        assert type(js) is list, js
        assert js[1] == plain(hf.compile_hand(js[0]).steps) and js[1][-1].get("boards") == ([[c["card"] for c in b] for b in r["boards"]] if "boards" in r else None)


@needs_node
def test_records_of_omaha_49_pass_by_its_old_rules(monkeypatch):
    """Until version 21 the pot had two parts. Such a hand in somebody's history is still told as it was, and its file can be read."""
    with monkeypatch.context() as m:
        now = engine.game_of("pass49")
        m.setattr(engine, "game_of", lambda key: replace(now, rules=now.rules | {"hands": ["OmahaHoldemHand", "PointsHand"]}))
        records = []
        for seed in range(12):
            hand, rng = Hand.new("h", "pass49", [(1, 300), (2, 300), (3, 300)], 1, Stakes(), ask_runs=seed % 3 == 0, double=seed % 3 == 1, flip=100 if seed % 4 == 2 and seed % 3 != 1 else None), random.Random(seed)
            hand = hand if hand.flip else Hand.load(hand.dump() | {"places": 1})  # so it was then
            while not hand.done:
                if hand.waiting == "runs":
                    hand.choose_runs(2)
                elif hand.waiting:
                    hand.deal_next()
                elif not choose_cards(hand, rng):
                    legal = hand.legal()
                    hand.act(hand.to_act, "raise" if (r := legal["raise"]) and r["kind"] == "raise" else r["kind"] if r else "call" if legal["call"] else "check", r and r["max"])
            records.append(record(hand, dict(hand.start), 1))
    assert all({w["half"] for w in r["wins"]} == {"omaha", "points"} for r in records)
    for js in node("return data.map((r) => run(() => h.fromRecord(r)));", records):
        assert type(js) is dict and js["game"]["hands"] == ["omaha_high", "own_points"] and js["v"] in (13, 16), js
        assert hf.loads(hf.dumps(js)) == ([js], [])
    assert {js["game"]["key"] for js in node("return data.map(h.fromRecord);", records)} == {"pass49", "pass49_double", "pass49_flip"}


@needs_node
def test_a_flip_from_a_record():
    for n, game in enumerate(JS_GAMES * 3):
        if game not in READY:
            continue
        start = {0: 50 + n, 2: 400, 5: 90}
        hand = Hand.new("f", game, list(start.items()), 2, Stakes(), flip=50)
        while hand.waiting:
            hand.deal_next()
        js = node("return h.fromRecord(data);", record(hand, start, 0))
        assert js == plain(hf.dump_hand(hand, 0)) and {s["stack"] for s in js["seats"]} == {50}


def test_three_parts_of_other_kinds_are_no_crash():
    o = json.loads(FILES["drawmabacc-three-parts"])
    o["game"] |= {"key": "mine", "hands": ["omaha_high", "own_high", "high"]}
    texts = [json.dumps(o)]
    hands, errors = hf.loads(texts[0])
    assert not hands and errors[0]["message"] == "the halves of this game are high and low"
    if shutil.which("node"):
        assert node("return data.map(h.parse);", texts)[0]["errors"] == errors


def test_a_session_has_the_version_of_its_newest_hand():
    one, two = (json.loads(FILES[name]) for name in ("nlhe-side-pot", "nlhe-run-twice"))
    assert hf.dumps([one]).startswith('{"v":1,') and hf.dumps([one, two]).startswith('{"v":2,')
    assert hf.loads(hf.dumps([one, two])) == ([one, two], [])
    with pytest.raises(hf.HandError):
        hf.to_phh(two)
    with pytest.raises(hf.HandError):
        hf.to_phh(json.loads(FILES["plo6-showdown"]))


def test_a_gap_in_a_hand_run_twice():
    hand = json.loads(FILES["nlhe-run-twice"]) | {"complete": False}
    cut = next(i for i, a in enumerate(hand["actions"]) if a.get("run") == 2)
    boards = ["3c", "4d", "9h", "Jd", "8s"], ["3c", "4d", "9h", "Qd", "2c"]
    gap = {"type": "gap", "board": boards[0], "board2": boards[1], "hands": [], "wins": [a for a in hand["actions"] if a["type"] == "win"]}
    gap["wins"] = [{k: w[k] for k in w if k != "type"} for w in gap["wins"]]
    for end in (cut + 1, cut, cut - 4, 5):  # the last two: it was not seen that it runs twice, or the run-out was not seen at all
        last = hf.compile_hand(hand | {"actions": [*hand["actions"][:end], gap]}).steps[-1]
        assert last["boards"] == list(boards) and last["stacks"] == {1: 38, 2: 35, 3: 72}
    for change in ({"board2": ["3c", "4d", "9h", "2c", "Qd"]}, {"board2": ["3c", "4d", "9h", "8s", "Jd"]}):
        with pytest.raises(hf.HandError):
            hf.compile_hand(hand | {"actions": [*hand["actions"][:cut + 1], gap | change]})
    with pytest.raises(hf.HandError):
        hf.compile_hand(hand | {"actions": [*hand["actions"][:cut], {k: gap[k] for k in gap if k != "board2"}]})


# ---- privacy

def test_exports_hold_only_what_the_seat_saw(played):
    for hand, _, me in played:
        secret = hand.dump()["decks"][0]
        view = hand.view(me)
        seen = open_cards(hand) | {c["card"] for p in view["players"] for c in p["cards"] if "card" in c} | {c["card"] for b in view.get("boards", [view["board"]]) for c in b}
        seen |= {c for p in view["players"] for x in p.get("passed", []) for c in x["gave"]}
        public = open_cards(hand) | {c["card"] for p in hand.view(None)["players"] for c in p["cards"] if "card" in c} | {c["card"] for b in view.get("boards", [view["board"]]) for c in b}
        text = hf.dumps(hf.dump_hand(hand, me, names={s: "Maya Q" for s in hand.stacks()}))
        anonymous = hf.dumps(hf.dump_hand(hand, me, names={s: "Maya Q" for s in hand.stacks()}, anonymous=True))
        found = [set(re.findall(r'"([2-9TJQKA][cdhs])"', t)) for t in (text, anonymous)]
        assert found[0] <= seen and found[1] <= public
        assert not any(salt in text for salt in secret["salts"]) and not any(s in text for s in sum(view["seals"], []))
        assert "Maya" not in anonymous and hand.id not in anonymous and '"me":null' in anonymous


def test_an_unfinished_hand_is_not_exported():
    with pytest.raises(ValueError):
        hf.dump_hand(Hand.new("h", "nlhe", [(1, 100), (2, 100)], 1, Stakes()), 1)


# ---- hostile files

HOSTILE = ["", "null", "[]", "3", "{", '{"v":1}', '{"v":1,"hands":[]}', '{"v":2,"hands":[{}]}', '{"v":1,"hands":[null,{}]}', "[" * 200000,
           '{"v":1,"hands":{}}', '{"__proto__":{"polluted":true}}', '{"v":1,"hands":[{"__proto__":{"polluted":true}}],"x":1}', "NaN", '{"v":Infinity}',
           '{"v":1e999}', '{"v":' + "9" * 5000 + "}", "\ufeff{}", '{"v":true,"hands":[]}', "x" * (hf.LIMITS["bytes"] + 1),
           '"' + "é" * (hf.LIMITS["bytes"] // 2) + '"']


@needs_node
def test_hostile_files_are_refused_by_both():
    one = json.loads(FILES["nlhe-side-pot"])
    many = json.dumps({"v": 1, "hands": [one] * (hf.LIMITS["hands"] + 1)})
    long = json.dumps(one | {"actions": one["actions"] + [one["actions"][-1]] * hf.LIMITS["actions"]})
    surrogate = FILES["nlhe-side-pot"].replace("Maya", "\\ud800")
    texts = [*HOSTILE, many, long, surrogate]
    for text, js in zip(texts, node("return data.map(h.parse);", texts)):
        hands, errors = hf.loads(text)
        assert hands == js["hands"] == [] and errors and js["errors"], text[:60]
        if text[:1] != "[" and not js_differs(js["errors"]):  # python stops at deep nesting, node reads on and finds no hand in it
            assert errors == js["errors"], text[:60]


def test_good_hands_survive_a_bad_one_and_whole_floats_are_fine():
    one = json.loads(FILES["nlhe-side-pot"])
    hands, errors = hf.loads(json.dumps({"v": 1, "hands": [one, one | {"button": 9}, one]}))
    assert hands == [one, one] and errors == [{"hand": 2, "action": None, "message": "button: nobody is in that seat"}]
    assert hf.loads(FILES["nlhe-side-pot"].replace('"amount":40}', '"amount":4e1}')) == ([one], [])


def mutate(o, r):
    """One random change anywhere in the file."""
    spots = []

    def walk(x):
        for k, v in list(x.items()) if type(x) is dict else enumerate(x):
            spots.append((x, k))
            if isinstance(v, (dict, list)):
                walk(v)
    walk(o)
    at, k = r.choice([s for s in spots if s[0] is not o.get("game") and s[1] != "game"] if r.random() < 0.9 else spots)
    old, roll = at[k], r.random()
    if roll < 0.15:
        del at[k]
    elif roll < 0.3 and type(at) is list:
        at.insert(k, copy.deepcopy(r.choice(at)))
    elif type(old) is int:
        at[k] = r.choice([old + 1, old - 1, 0, 1, 5, 10, 20, 40, 100, old * 2, None])
    elif type(old) is str:
        at[k] = r.choice([*hf.FIELDS, "??", "As", "Kd", "7c", "", "flop", "é\u2028"])
    else:
        at[k] = r.choice([None, [], {}, True, False, 0, "x", ["??"], ["As", "Kd"]])


@needs_node
def test_random_damage_gets_the_same_answer_from_both():
    r, texts = random.Random(7), []
    sources = [json.loads(t) for name, t in JS_FILES.items() if name != "session"]
    for _ in range(5000):
        o = copy.deepcopy(r.choice(sources))
        for _ in range(r.choice([1, 1, 2])):
            mutate(o, r)
        texts.append(json.dumps(o))
    refused = 0
    for text, js in zip(texts, node("return data.map((t) => { const p = h.parse(t); return [p.errors, p.hands.map(h.steps)]; });", texts)):
        try:
            hand = hf._read(json.loads(text))
            mine = [[], plain([hf._replay(hand)])]
        except hf.HandError as e:
            mine, refused = [[{"hand": 1, "message": e.message, "action": e.action}], []], refused + 1
        if js_differs(js[0]):
            continue
        assert js == mine, text
        assert not (hf.loads(text)[0] and js[0])  # python never accepts what the browser refuses
    assert 3000 < refused < 4990


# ---- schema, command line, PHH

def fits(x, s, root):
    """The parts of JSON Schema that hand.schema.json uses."""
    if "$ref" in s:
        return fits(x, root["$defs"][s["$ref"].rsplit("/", 1)[1]], root)
    assert set(s) <= {"$schema", "$defs", "title", "description", "type", "additionalProperties", "required", "properties", "items", "minItems",
                      "maxItems", "minimum", "maximum", "enum", "const", "pattern", "minLength", "maxLength", "anyOf", "oneOf"}
    types = {"object": dict, "array": list, "integer": int, "string": str, "boolean": bool, "null": type(None)}
    if "type" in s and type(x) is not types[s["type"]]:
        return False
    if "anyOf" in s and not any(fits(x, t, root) for t in s["anyOf"]) or "oneOf" in s and sum(fits(x, t, root) for t in s["oneOf"]) != 1:
        return False
    if "const" in s and (type(x) is not type(s["const"]) or x != s["const"]) or "enum" in s and x not in s["enum"]:
        return False
    if type(x) is dict:
        props = s.get("properties", {})
        return set(s.get("required", [])) <= set(x) and (s.get("additionalProperties", True) or set(x) <= set(props)) \
            and all(fits(v, props[k], root) for k, v in x.items() if k in props)
    if type(x) is list:
        return s.get("minItems", 0) <= len(x) <= s.get("maxItems", 1e9) and all(fits(v, s.get("items", {}), root) for v in x)
    if type(x) is int:
        return s.get("minimum", x) <= x <= s.get("maximum", x)
    if type(x) is str:
        return s.get("minLength", 0) <= len(x) <= s.get("maxLength", 1e9) and bool(re.search(s.get("pattern", "").replace("$", r"\Z"), x))
    return True


def test_schema_fits_the_code():
    schema = json.loads((ROOT / "docs/hand.schema.json").read_text())
    assert {a["properties"]["type"]["const"] for a in schema["$defs"]["action"]["oneOf"]} == set(hf.FIELDS)
    for text in FILES.values():
        assert fits(json.loads(text), schema, schema)
    r, refused = random.Random(3), 0
    sources = [json.loads(t) for name, t in FILES.items() if name != "session"]
    for _ in range(1500):  # whatever the code reads, the schema allows
        o = copy.deepcopy(r.choice(sources))
        mutate(o, r)
        if not fits(o, schema, schema):
            refused += 1
            with pytest.raises(hf.HandError):
                hf._read(o)
    assert refused > 300


def test_examples_in_the_docs_are_in_the_fixtures():
    text = (ROOT / "docs/HANDS.md").read_text().split("## Examples")[1].split("## Adding")[0]
    assert set(re.findall(r"`([a-z0-9-]+)\.json`", text)) <= set(FILES)
    for name, example in zip(re.findall(r"`([a-z0-9-]+)\.json`", text), re.split(r"\n\*\*", text)[1:]):
        lines = [json.loads(x) for x in re.findall(r'\{"type".*?\}', example)]
        actions = iter(json.loads(FILES[name])["actions"])
        assert lines and all(line in actions for line in lines), name


def test_command(tmp_path):
    bad = tmp_path / "bad.json"
    case = next(c for c in BROKEN if c["why"] == "call of the wrong size")
    bad.write_text(broken_text(case))

    def run(*args):
        return subprocess.run([sys.executable, "-m", "poker.handfile", *map(str, args)], capture_output=True, text=True, cwd=ROOT)
    good = run("check", ROOT / "tests/hands/session.json")
    assert (good.returncode, good.stdout, good.stderr) == (0, "3 ok, 0 broken\n", "")
    broken = run("check", bad)
    assert (broken.returncode, broken.stdout) == (1, "0 ok, 1 broken\n")
    assert broken.stderr == "hand 1, action 9: a call adds 190, not 150\n"
    assert run("check", tmp_path / "none.json").returncode == 2 and run().returncode == 2
    assert run("phh", ROOT / "tests/hands/stud8-split.json").stdout.startswith("variant = 'F7S/8'\n")


def test_phh_plays_to_the_same_stacks(played):
    """PokerKit reads our export. It gives all odd chips of a pot to one winner, so hands with odd chips may differ by those."""
    hands = [hf.dump_hand(hand, me) for hand, _, me in played[:300] if hand.game in hf.VARIANTS]
    hands += [h for name, t in FILES.items() if "new-game" not in name and "run-twice" not in name and not name.startswith(("dicebomb", "discard", "plo5", "plo6", "plo-double", "own", "teamplo", "plo8", "bigo", *SPLIT_V)) for h in hf.loads(t)[0] if h["complete"]]
    for hand in hands:
        if hand == json.loads(FILES["lhe-complete-after-short-raise"]):  # PokerKit's own limit games refuse the completion
            with pytest.raises(hf.HandError):
                hf.to_phh(hand)
            continue
        *_, state = HandHistory.loads(hf.to_phh(hand))
        ring = sorted(hand["results"], key=lambda r: (r["seat"] <= hand["button"], r["seat"]))
        ways = max([1, *(sum(a["type"] == "win" and a["pot"] == pot for a in hand["actions"]) for pot in range(9))])
        assert not state.status and all(abs(a - r["stack"]) < ways for a, r in zip(state.stacks, ring))
