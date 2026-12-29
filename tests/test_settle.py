"""Settle up (poker/static/panel.js): everybody ends at 0, nobody pays and gets, few payments."""
import json
import random
import re

from test_review import STATIC, node


def settle(ledgers, payments=None):
    """The function alone: the rest of the file needs a page. `payments`: for each ledger."""
    source = (STATIC / "panel.js").read_text()
    code = re.search(r"^export function settle\(.*?^}", source, re.M | re.S)[0].removeprefix("export ")
    return node(code + '\nimport { readFileSync } from "node:fs";\nconsole.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([l, p]) => settle(l, p))));', [[x, p] for x, p in zip(ledgers, payments or [[]] * len(ledgers), strict=True)])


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


LEDGER = [{"person": "a", "name": "Leo", "net": -300}, {"person": "b", "name": "Maya", "net": 200}, {"person": "c", "name": "Noor", "net": -100}, {"person": "d", "name": "Priya", "net": 195}, {"person": "rake", "name": "Rake", "net": 5}]


def owed(*payments, ledger=LEDGER):
    return [(p["from"], p["to"], p["amount"]) for p in settle([ledger], [[dict(zip(("payer", "to", "amount"), x)) for x in payments]])[0]]


def test_a_payment_comes_off_its_own_line_and_the_others_stay():
    plan = owed()
    assert plan == [("Leo", "Maya", 200), ("Leo", "Priya", 100), ("Noor", "Priya", 95), ("Noor", "the rake", 5)]
    assert owed(("a", "d", 100)) == [plan[0], *plan[2:]] and owed(("a", "b", 50)) == [("Leo", "Maya", 150), *plan[1:]]
    assert owed(("a", "b", 120), ("a", "b", 80), ("c", "rake", 5)) == plan[1:3]
    assert owed(("a", "b", 200), ("a", "d", 100), ("c", "d", 95), ("c", "rake", 5)) == []


def test_paid_too_much_or_somebody_else_turns_the_balance():
    assert owed(("a", "b", 250), ("a", "d", 100), ("c", "d", 95), ("c", "rake", 5)) == [("Maya", "Leo", 50)]
    even = [{"person": "a", "name": "Leo", "net": 0}, {"person": "b", "name": "Maya", "net": 0}]
    assert owed(("a", "b", 30), ledger=even) == [("Maya", "Leo", 30)] and owed(("a", "b", 30), ("b", "a", 30), ledger=even) == []


def test_with_any_payments_everybody_still_ends_at_zero():
    rng, ledgers, paid = random.Random(5), [], []
    for n in range(2, 200):
        n = 2 + n % 7
        nets = [rng.randint(-3000, 3000) for _ in range(n - 1)]
        ledgers.append([{"person": str(i), "name": f"P{i}", "net": x} for i, x in enumerate([*nets, -sum(nets)])])
        paid.append([{"payer": str(a), "to": str(b), "amount": rng.randint(1, 4000)} for a, b in (rng.sample(range(n), 2) for _ in range(rng.randrange(5)))])
    for ledger, made, due in zip(ledgers, paid, settle(ledgers, paid), strict=True):
        net = {r["name"]: r["net"] for r in ledger}
        for a, b, n in [(f"P{p['payer']}", f"P{p['to']}", p["amount"]) for p in made] + [(p["from"], p["to"], p["amount"]) for p in due]:
            net[a] += n
            net[b] -= n
        assert not any(net.values()) and all(p["amount"] > 0 and p["from"] != p["to"] for p in due)
