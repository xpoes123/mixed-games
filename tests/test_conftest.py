"""The tests' own machinery: what may be played again, what may not, and that nothing of it reaches the real decks."""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import suite  # noqa: E402

GAME = """
import secrets
from conftest import enough
from pathlib import Path
import pytest
SEEN = Path(__file__).with_name("seen")

@pytest.fixture
def there(tmp_path):
    (tmp_path / "mine").write_text("")
    return SEEN.read_text().count("x") if SEEN.exists() else 0

def test_comes_the_third_time(there):
    with SEEN.open("a") as f:
        f.write("x" + str(secrets.randbits(64)) + " ")
    enough(there >= 2, there)

def test_never_comes():
    enough(False, "a royal flush")

def test_a_fault_counts_at_once():
    with SEEN.with_name("fault").open("a") as f:
        f.write("x")
    assert 1 == 2
"""


def run(folder, *args, **env):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "POKER_"))} | {"PYTHONPATH": f"{ROOT}:{ROOT / 'tests'}"} | env
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "conftest", "-p", "no:cacheprovider", *args], cwd=folder, env=env, capture_output=True, text=True, timeout=100)
    return r.returncode, r.stdout + r.stderr


def test_too_few_is_played_again_and_a_fault_is_not(tmp_path):
    (tmp_path / "test_it.py").write_text(GAME)
    for workers in ([], ["-n", "2", "--dist", "loadgroup", "--no-loadscope-reorder"]):
        for f in ("seen", "fault", "report"):
            (tmp_path / f).unlink(missing_ok=True)
        code, said = run(tmp_path, *workers, POKER_REPORT=str(tmp_path / "report"))
        assert code == 1 and "2 failed, 1 passed" in said, said
        assert "played again with other cards, 2 x: test_it.py::test_comes_the_third_time" in said and "4 x: test_it.py::test_never_comes: " in said, said
        draws = (tmp_path / "seen").read_text().split()
        assert len(draws) == len(set(draws)) == 3 and (tmp_path / "fault").read_text() == "x"  # other cards each time, and one try for a fault
        lines = [json.loads(x) for x in (tmp_path / "report").read_text().splitlines()]
        report = {x["test"].split("::")[1]: x for x in lines if "test" in x}
        assert [sorted(x["all"]) for x in lines if "all" in x] == [sorted(f"test_it.py::{name}" for name in report)]  # all that there is, said once
        assert {k: (x["ok"], x["again"]) for k, x in report.items()} == {"test_comes_the_third_time": (True, 2), "test_never_comes": (False, 4), "test_a_fault_counts_at_once": (False, 0)}
        assert all(x["seed"] is not None for x in report.values()) and not any(suite.waited_too_long(x["why"]) for x in report.values() if not x["ok"])


def test_only_waiting_too_long_can_be_excused():
    yes = ("AssertionError: timed out waiting", "AssertionError: Maya: waited 15 s for to watch again", "AssertionError: too slow\nassert 1 < 0", "TimeoutError: Locator.click: Timeout 12000ms exceeded.",
           "AssertionError: Locator expected to be visible", "TimeoutError: ")
    no = ("assert 1 == 2", "AssertionError: a hole card on the board", "AssertionError: Leo was sent a hidden card's salt in another field", "conftest.TooFew: too little came up: TimeoutError",
          "AssertionError: Leo: chips or cards changed", "AssertionError: the cards are for one person only", "KeyError: 'waited 3 s'", "", "Leo: console: TimeoutError")
    assert [suite.waited_too_long(x) for x in yes] == [True] * len(yes) and [suite.waited_too_long(x) for x in no] == [False] * len(no)


def test_the_real_decks_know_no_seed():
    """A deck that somebody can work out from a seed is the end of the game. The tests patch `secrets` from outside; in poker/ nothing may offer a way in."""
    for f in sorted((ROOT / "poker").glob("*.py")):
        text = f.read_text()
        assert not any(x in text for x in ("POKER_SEED", "conftest", "quick_lookup")), f.name
        if f.name not in ("bots.py", "server.py", "ofcplay.py"):  # what the bots feel like, and where they set a card. None of them deals
            tree = ast.parse(text)
            names = {a.name for x in ast.walk(tree) if isinstance(x, ast.Import) for a in x.names} | {x.module for x in ast.walk(tree) if isinstance(x, ast.ImportFrom)}
            assert not names & {"random", "numpy"}, f"{f.name} imports random"
    code = "import random; random.seed(1); from poker.engine import _new_deck; from poker.house import _new_deck as h; from poker.ofc import new_deck as o; print(_new_deck(), h(1)); print('open-face', o(True)['cards'])"
    decks = [subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "POKER_SEED": "1", "PYTHONHASHSEED": "1"}, capture_output=True, text=True, check=True).stdout for _ in range(3)]
    assert len(set(decks)) == 3 == len({x.split("open-face")[1] for x in decks})


PLAIN = """
import pytest
@pytest.mark.parametrize("n", range(40))
def test_it(n):
    pass

def test_left_out():
    pytest.skip("no node here")

@pytest.mark.skipif(True, reason="no gcc here")
def test_left_out_before():
    pass
"""


def test_two_unequal_parts_are_everything_and_skipped_is_not_passed(tmp_path):
    (tmp_path / "test_it.py").write_text(PLAIN)
    ran = []
    for part in ("1/2", "2/2"):
        file = tmp_path / part[0]
        run(tmp_path, POKER_REPORT=str(file), POKER_SHARD=part, POKER_SHARES="3,1")
        lines = [json.loads(x) for x in file.read_text().splitlines()]
        [every] = [x["all"] for x in lines if "all" in x]
        assert len(every) == 42 == len(set(every))
        ran.append([x["test"] for x in lines if "test" in x])
        for x in lines:
            if "left_out" in x.get("test", ""):
                assert not x["ok"] and x["why"].startswith("skipped: ") and not suite.waited_too_long(x["why"])
    assert sorted(ran[0] + ran[1]) == sorted(every) and 9 <= len(ran[1]) <= 12


class There:
    """Stands for the second machine. `lines`: what it said before it ended."""
    workers, took = 4, 1

    def __init__(self, *lines):
        self.says, self.lines = lines, []

    def run(self, shares):
        self.lines += self.says


def whole(tmp_path, monkeypatch, there, here=("a", "b"), every=("a", "b", "c", "d"), left=None):
    """What a run says is wrong. Returns that, and which tests were run here in the end because nothing came from there."""
    monkeypatch.setenv("PLAYWRIGHT", "none")
    s, asked = suite.Suite(type("", (), {"out": str(tmp_path / "out"), "workers": 2, "alone": True})), []
    s.far = there

    def results(name, *args, **env):
        if name == "left":
            asked.extend((tmp_path / "out/left.txt").read_text().split())
            return [{"all": asked}, *(left if left is not None else [line(x) for x in asked])], 0
        assert there is None or (env["POKER_SHARD"], env["POKER_SHARES"]) == ("1/2", f"2,{4 * suite.SPEED:.1f}")
        return [{"all": [*every]}, *map(line, here)], 0
    monkeypatch.setattr(s, "results", results)
    return [(x["test"], x["why"]) for x in s.whole()], asked


def line(name, ok=True, why="assert 1 == 2"):
    return {"test": name, "ok": ok, "seconds": 1, "seed": 1, **({} if ok else {"why": why})}


def test_whatever_the_second_machine_does_every_test_has_a_result(tmp_path, monkeypatch):
    every = {"all": ["a", "b", "c", "d"]}
    go = lambda *there, **more: whole(tmp_path, monkeypatch, There(*there), **more)
    assert go(every, line("c"), line("d")) == ([], [])
    assert go(every, line("c")) == ([], ["d"])  # a game began on its TV
    assert go() == ([], ["c", "d"])  # it never answered
    assert go(every, line("c", False), line("d")) == ([("c", "assert 1 == 2")], [])  # a failure there is a failure
    assert go(every, line("c", False)) == ([("c", "assert 1 == 2")], ["d"])  # also when it did not get to the end
    assert go(every, line("c"), left=[line("d", False)])[0] == [("d", "assert 1 == 2")]
    assert go(every, line("c"), left=[])[0] == [("d", "has no result")]
    assert go({"all": ["a", "b", "c"]}, line("c"))[0] == [("pytest", "it did not find the same tests everywhere")]  # not the same files
    assert whole(tmp_path, monkeypatch, None, here="abcd")[0] == [] and whole(tmp_path, monkeypatch, None, here="abc")[0] == [("d", "has no result")]
    assert whole(tmp_path, monkeypatch, None, here="", every="")[0]


def test_what_the_second_machine_takes_over_is_left_out_here_and_needs_a_result(tmp_path, monkeypatch):
    (tmp_path / "test_it.py").write_text(PLAIN)
    names = [f"test_it.py::test_it[{n}]" for n in (3, 4)]
    (tmp_path / "taken").write_text("\n".join(names) + "\n")
    (tmp_path / "only").write_text("\n".join(names) + "\n")
    ran = []
    for more in ({"POKER_TAKEN": "taken"}, {"POKER_ONLY": "only"}):
        name = tmp_path / [*more][0]
        run(tmp_path, POKER_REPORT=str(name), POKER_SHARD="1/1", **{k: str(tmp_path / v) for k, v in more.items()})
        lines = [json.loads(x) for x in name.read_text().splitlines()]
        ran.append({x["test"] for x in lines if "test" in x})
        assert len(next(x["all"] for x in lines if "all" in x)) == 42
    assert len(ran[0]) == 40 and not ran[0] & set(names) and ran[1] == set(names)

    # What is taken: from the end of what is left, once each, and nothing when little is left.
    monkeypatch.setenv("PLAYWRIGHT", "none")
    s = suite.Suite(type("", (), {"out": str(tmp_path / "out"), "workers": 2, "alone": True}))
    s.workers, took = 2, []
    there = type("", (), {"workers": 2, "take": lambda self, names: took.append(names) or len(took) < 5})()
    (s.out / "pytest.jsonl").write_text("".join(json.dumps(x) + "\n" for x in ({"all": []}, {"order": [[f"t{n}", 10] for n in range(21)]}, line("t0"))))
    s.take_over(there, tmp_path / "taken2")
    assert took == [[f"t{n}" for n in range(20, 10, -1)], [f"t{n}" for n in range(10, 5, -1)], ["t5", "t4"]]
    s.take_over(there, tmp_path / "taken2")
    assert len(took) == 3


def test_what_only_waited_is_tried_again_unless_something_is_wrong_for_certain(tmp_path, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT", "none")
    late, wrong = line("tests/a", False, "AssertionError: timed out waiting"), line("tests/b", False)
    for bad, steps, tried in (([late], {}, 5), ([late, wrong], {}, 0), ([late], {"play": ["line 3: AssertionError: a card"]}, 0), ([late], {"play": ["line 3: TimeoutError: "]}, 8)):
        s, tries = suite.Suite(type("", (), {"out": str(tmp_path / "out"), "workers": 2, "alone": True})), []
        s.bad_steps = steps
        monkeypatch.setattr(s, "pytest", lambda *args, **env: tries.append(args) or [])
        monkeypatch.setattr(s, "steps", lambda *args: tries.append(args) or {})
        s.again(bad)
        assert len(tries) == tried and bool(s.failed) == (not tried) and len(s.flaky) + len(s.failed) == len(bad) + len(steps)


def test_the_packages_here_are_those_of_the_server():
    assert suite.differ() == []
