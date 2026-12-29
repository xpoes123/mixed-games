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
        report = {x["test"].split("::")[1]: x for x in map(json.loads, (tmp_path / "report").read_text().splitlines())}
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
