"""Settle up (poker/static/panel.js): everybody ends at 0, nobody pays and gets, few payments."""
import json
import random
import re

from test_review import STATIC, node


def settle(ledgers):
    """The function alone: the rest of the file needs a page."""
    source = (STATIC / "panel.js").read_text()
    code = re.search(r"^export function settle\(.*?^}", source, re.M | re.S)[0].removeprefix("export ")
    return node(code + '\nimport { readFileSync } from "node:fs";\nconsole.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(settle)));', ledgers)


def test_everybody_ends_at_zero():
    rng, ledgers = random.Random(7), []
    for n in range(200):
        nets = [rng.randint(-3000, 3000) for _ in range(n % 9)]
        ledgers.append([{"name": f"P{i}", "net": x} for i, x in enumerate([*nets, -sum(nets)])])
    for ledger, paid in zip(ledgers, settle(ledgers), strict=True):
        net = {r["name"]: r["net"] for r in ledger}
        for p in paid:
            assert p["amount"] > 0 and net[p["from"]] < 0 < net[p["to"]]
            net[p["from"]] += p["amount"]
            net[p["to"]] -= p["amount"]
        assert not any(net.values()) and len(paid) < max(2, sum(r["net"] != 0 for r in ledger)), json.dumps(ledger)


def test_the_rake_is_paid_like_a_player_but_is_none():
    assert settle([[{"person": "a", "name": "Leo", "net": -50}, {"person": "b", "name": "Rake", "net": 45}, {"person": "rake", "name": "Rake", "net": 5}]]) == [
        [{"from": "Leo", "to": "Rake", "amount": 45}, {"from": "Leo", "to": "the rake", "amount": 5}]]


def test_who_came_back_counts_once_and_equal_amounts_go_together():
    assert settle([[{"name": "Leo", "net": -500}, {"name": "Maya", "net": 300}, {"name": "Leo", "net": 200}]]) == [[{"from": "Leo", "to": "Maya", "amount": 300}]]
    assert len(settle([[{"name": n, "net": x} for n, x in zip("ABCD", (-500, -200, 200, 500))]])[0]) == 2
