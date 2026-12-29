"""Every test draws its cards from a seed of its own, new in each run. A failure shows it under "Captured stdout setup", and POKER_SEED repeats it.

A test of random play that needs enough of something to have happened says so with `enough(...)`. If the cards gave too little, the test is played again
from the start with other cards, five times at most, and the end of the run names it. Every other failure counts at once.
"""
import json
import os
import secrets
import sys
from pathlib import Path

import pytest
from _pytest.runner import runtestprotocol

import quick_lookup
from sow import sow as cards

if os.environ.get("POKERKIT") != "slow":
    quick_lookup.install()
TRIES = 5
SLOW = Path(__file__).with_name("slow.txt")


class TooFew(AssertionError):
    """The cards gave too little to show anything. Says nothing against the game, unless it goes on."""


def enough(there_was, said="") -> None:
    """Only for how much random play had to show. Never for a rule of the game."""
    if not there_was:
        raise TooFew(f"too little came up: {said}")


def sow(monkeypatch, seed):
    cards(seed, monkeypatch.setattr)


@pytest.fixture(autouse=True)
def deck_seed(request, monkeypatch):
    seed = int(os.environ.get("POKER_SEED") or secrets.randbits(32))
    print(f'to repeat: POKER_SEED={seed} python -m pytest "{request.node.nodeid}"')
    request.node.user_properties.append(("seed", seed))
    sow(monkeypatch, seed)
    if helpers := sys.modules.get("test_server_helpers"):
        helpers.AHEAD.by = 0.


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    report.too_few = bool(call.excinfo and call.excinfo.errisinstance(TooFew))
    return report


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    if (file := os.environ.get("POKER_TAKEN")) and Path(file).exists() and name_of(item) in Path(file).read_text().splitlines():
        return True  # the second machine has taken it over in the meantime. Without a result from there it runs again: tools/suite.py asks for one of every test
    item.ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    for n in range(1, TRIES + 1):
        reports = runtestprotocol(item, nextitem=nextitem, log=False)
        few = next((r for r in reports if r.too_few), None)
        if not few or n == TRIES or os.environ.get("POKER_SEED") or any(r.failed and not r.too_few for r in reports):
            break
        item.user_properties.append(("again", few.longrepr.reprcrash.message[:200]))
        item._initrequest()
    for r in reports:
        item.ihook.pytest_runtest_logreport(report=r)
    item.ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True


def name_of(x) -> str:
    """Of a report or a test. Without the group that xdist puts behind the name."""
    return x.nodeid.split("@")[0]


again: dict[str, list[str]] = {}


def pytest_runtest_logreport(report):
    """Says at once what failed. The rest of a long run need not be over for it. POKER_REPORT=file writes a line for each test, for tools/suite.py."""
    if os.environ.get("PYTEST_XDIST_WORKER"):
        return
    said = dict(report.user_properties)
    if report.failed:
        print(f"\nnow failed: {name_of(report)}\n{report.longreprtext[-1500:]}", flush=True)
    if report.when == "call" and (few := [x for k, x in report.user_properties if k == "again"]):
        again[name_of(report)] = few
    if (file := os.environ.get("POKER_REPORT")) and (report.failed or report.skipped or report.when == "call"):
        why = {"why": f"skipped: {report.longrepr[2]}"} if report.skipped else {"why": getattr(getattr(report.longrepr, "reprcrash", None), "message", report.longreprtext)[-1500:]} if report.failed else {}
        with open(file, "a") as f:
            f.write(json.dumps({"test": name_of(report), "ok": report.passed, "seconds": round(report.duration, 2), "seed": said.get("seed"), "again": len(again.get(name_of(report), [])), **why}) + "\n")


def pytest_terminal_summary(terminalreporter):
    for name, few in again.items():
        terminalreporter.write_line(f"played again with other cards, {len(few)} x: {name}: {few[-1]}")


def pytest_collection_modifyitems(config, items):
    """With several workers: the longest tests first, so that none of them is still running when all others are done.
    Tests that share an expensive fixture of their file go to one worker, together. slow.txt only sets the order: what is missing there comes last.
    POKER_SHARD=2/6 leaves the second of six parts that take about as long as each other, for six machines. POKER_SHARES=8,4.5: the first of two can do that much more.
    POKER_ONLY=file: of that part only the tests it names. The report names first all that there is, whatever the part, so that tools/suite.py can see that nothing was forgotten."""
    shard = os.environ.get("POKER_SHARD")
    file = os.environ.get("PYTEST_XDIST_WORKER", "gw0") == "gw0" and os.environ.get("POKER_REPORT")
    if file:
        with open(file, "a") as f:
            f.write(json.dumps({"all": [name_of(item) for item in items]}) + "\n")
    if not hasattr(config, "workerinput") and not shard:
        return
    seconds = {name: float(n) for n, name in (line.split(" ", 1) for line in SLOW.read_text().splitlines())}
    for name, n in list(seconds.items()):  # a case that is new takes about as long as the longest of its test
        seconds[name.split("[")[0]] = max(n, seconds.get(name.split("[")[0], 0))
    took, unit_of = {}, {}
    for item in items:
        shared = sorted({x for x in item.fixturenames if x in ("played", "played_js", "menu")})
        unit = f"{item.path.stem}-{shared[0]}" if shared else item.nodeid
        if shared:
            item.add_marker(pytest.mark.xdist_group(unit))
        unit_of[item] = unit
        took[unit] = took.get(unit, 0) + seconds.get(item.nodeid, seconds.get(item.nodeid.split("[")[0], .05))
    items.sort(key=lambda item: -took[unit_of[item]])
    if shard:
        part, parts = map(int, shard.split("/"))
        shares = [float(x) for x in os.environ.get("POKER_SHARES", ",".join("1" * parts)).split(",")]
        assert 1 <= part <= parts == len(shares)
        ends, place = [0.] * parts, {}
        for unit in dict.fromkeys(unit_of[item] for item in items):
            place[unit] = n = min(range(parts), key=lambda n: ends[n] + took[unit] / shares[n])
            ends[n] += took[unit] / shares[n]
        items[:] = [item for item in items if place[unit_of[item]] == part - 1]
        if only := os.environ.get("POKER_ONLY"):
            names = set(Path(only).read_text().splitlines())
            items[:] = [item for item in items if name_of(item) in names]
        if file:
            with open(file, "a") as f:
                f.write(json.dumps({"order": [[name_of(item), took[unit_of[item]]] for item in items]}) + "\n")
