"""Hand files of a game for teams (version 25): both readers, for everybody at the table, and nothing in them of a partner's cards."""
import copy
import json
import random
import subprocess
from pathlib import Path

import pytest

from poker import handfile as hf
from poker.engine import CARDS
from poker.games import Stakes
from poker.teams import TeamHand
from test_handfile import needs_node, node, plain, record


def play(seed):
    """A finished hand with short stacks, side pots, all-ins, partners who take over, bomb pots and a rake."""
    r = random.Random(seed)
    n = r.choice([4, 6])
    seats = sorted(r.sample(range(8), n))
    start = {s: r.choice([r.randint(3, 40), r.randint(20, 300), 1000]) for s in seats}
    d = TeamHand.new(f"t{seed}", "teamplo", list(start.items()), r.choice(seats), Stakes(), True, None, r.choice([None, None, 10]), rake=r.choice([None, (5, 1), (5, 6), (5, 0)])).dump()
    hand = TeamHand.load(d | {"decks": [d["decks"][0] | {"cards": r.sample(CARDS, 52), "order": list(range(52))}]})
    while not hand.done:
        if hand.waiting == "runs":
            hand.choose_runs(r.choice([1, 2]))
        elif hand.waiting:
            hand.deal_next()
        elif r.random() < .05:
            hand.stand_in(hand.to_act)
        else:
            legal, x = hand.legal(), r.random()
            if legal["raise"] and x < .4:
                hand.act(hand.to_act, legal["raise"]["kind"], r.randint(legal["raise"]["min"], legal["raise"]["max"]))
            else:
                hand.act(hand.to_act, "check" if legal["check"] else "fold" if x < .55 else "call")
    return hand, start


HANDS = [play(seed) for seed in range(60)]


def test_the_server_writes_what_it_can_read():
    for hand, start in HANDS:
        for seat in (None, *start):
            h = hf.dump_hand(hand, seat)
            assert h["v"] == 25 and h["game"]["team"] == 2
            steps = hf.compile_hand(h).steps
            ends = {x["seat"]: x["stack"] + hand.aside[x["seat"]] for x in h["results"]}
            assert ends == hand.stacks() and hf.loads(hf.dumps(h)) == ([h], [])
            assert steps[-1]["folded"] == sorted(s for s in start if next(p for p in hand.view(None)["players"] if p["seat"] == s)["folded"])


def test_nobody_reads_a_partners_cards_in_a_file():
    closed = 0
    for hand, start in HANDS:
        for seat in start:
            mate, h = hand.partner(seat), hf.dump_hand(hand, seat)
            if not next(p for p in hand.view(None)["players"] if p["seat"] == mate)["shown"]:
                closed += 1
                assert all(c == "??" for a in h["actions"] if a.get("seat") == mate for c in a.get("down", []) + a.get("cards", []))
    assert closed > 50


@needs_node
def test_the_page_writes_and_reads_the_same():
    records, files = [], []
    for hand, start in HANDS:
        for seat in (None, *start):
            records.append(record(hand, start, seat))
            files.append(hf.dump_hand(hand, seat, names={s: f"Seat {s}" for s in start}))
    answers = node("return data.map((r) => run(() => { const x = h.fromRecord(r); return [x, h.steps(x)]; }));", records)
    for file, answer in zip(files, answers):
        assert answer == plain([file, hf.compile_hand(file).steps])


@needs_node
def test_both_refuse_the_same_broken_files():
    good = next(hf.dump_hand(h) for h, _ in HANDS if any(e["type"] == "show" for e in h.log) and not h.raked and len({e["seat"] for e in h.log if e["type"] == "show"}) > 2)
    broken = []

    def edit(f):
        h = copy.deepcopy(good)
        f(h)
        broken.append(h)

    shows = [i for i, a in enumerate(good["actions"]) if a["type"] == "show"]
    edit(lambda h: h.update(v=24))
    edit(lambda h: h["game"].update(team=3))
    edit(lambda h: h["game"].pop("team"))
    edit(lambda h: h["seats"][0].update(stack=h["seats"][0]["stack"] + 1))
    edit(lambda h: h["seats"].pop())
    edit(lambda h: h["actions"].pop(shows[1]))
    edit(lambda h: h["actions"].__setitem__(shows[1], {"type": "muck", "seat": h["actions"][shows[1]]["seat"]}))
    edit(lambda h: h["actions"].insert(max(i for i, a in enumerate(h["actions"]) if a["type"] == "show") + 1, {"type": "rake", "amount": 1}))
    python = []
    for h in broken:
        with pytest.raises(hf.HandError) as e:
            hf.compile_hand(h)
        python.append(e.value.message)
    print(python)
    assert python == [x and x["message"] for x in node("return data.map(h.verify);", broken)]


def test_a_win_for_one_partner_only_is_refused():
    h = next(hf.dump_hand(h) for h, _ in HANDS if not h.raked and h.log[-1]["type"] == "win")
    h = json.loads(json.dumps(h))
    wins = [a for a in h["actions"] if a["type"] == "win"]
    wins[0]["amount"] += 1
    wins[1]["amount"] -= 1
    with pytest.raises(hf.HandError):
        hf.compile_hand(h)


@needs_node
def test_won_and_lost_by_the_log_is_what_the_stacks_say():
    """What nobody called goes back to both partners, half each."""
    rows = [{"log": h.log, "wins": h.view(None)["wins"], "rake": h.raked or 0} for h, _ in HANDS]
    path = Path(__file__).parents[1] / "poker/static/ending.js"
    run = subprocess.run(["node", "--input-type=module", "-e", f'import {{ nets }} from "{path}"; import {{ readFileSync }} from "node:fs"; console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(nets)));'],
                         input=json.dumps(rows), capture_output=True, text=True, check=True)
    for (hand, start), net in zip(HANDS, json.loads(run.stdout), strict=True):
        assert {int(s): n for s, n in net.items()} == {s: hand.stacks()[s] - start[s] for s in start if str(s) in net} and all(hand.stacks()[s] == start[s] for s in start if str(s) not in net)
