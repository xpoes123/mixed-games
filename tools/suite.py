"""Everything a release needs, in one run: pytest, the browser steps beside it, restarts in the middle of hands. tools/release.sh calls it and tags what passes.

  tools/suite.py [--workers N] [--out FOLDER]        run with the project's Python; PLAYWRIGHT is a Python that has playwright
  tools/suite.py slow FOLDER                         tests/slow.txt anew, from the times of that run

The quick checks come first, and stop it. After that everything runs to its end, so that one run shows every failure, each said at once as "now failed".

What failed is tried again on the same files, but a second try can only excuse waiting too long: a test whose failure was a time that ran out, and which
then passes five times, twice with the same cards and three times with others. It is named as FLAKY here, in result.json and in the tag. A wrong chip, a card in the wrong
place or any other failure stands, even if it never comes back: it was seen, and somebody has to look. More than two flaky ones fail the run too.

Last line: "PASSED", "PASSED, FLAKY: names" or "FAILED: names". Without one of these the run did not end by itself: it was killed, say for want of memory.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PER_WORKER, BROWSERS, SPARE = 600, 2600, 1000  # MB, measured: a worker at its peak, four browser steps at the same time, what the machine keeps
FIRST = ["tests/test_modules.py", "tests/test_seed.py", "tests/test_quick_lookup.py", "tests/test_engine.py", "tests/test_table.py"]
WAITED = re.compile(r"^(AssertionError: (timed out waiting|too slow|(\w+: )?waited [\d.]+ s for |Locator expected )|TimeoutError\b)")
MOST_FLAKY = 2


def waited_too_long(why: str) -> bool:
    return bool(WAITED.match(why.strip().split("\n")[0]))


def available() -> int:
    """MB of memory free for this. On Linux only."""
    return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


class Suite:
    def __init__(self, a):
        self.python, self.browser, self.out = sys.executable, os.environ["PLAYWRIGHT"], Path(a.out).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        for old in self.out.glob("*.jsonl"):
            old.unlink()
        room = (available() - BROWSERS - SPARE) // PER_WORKER
        self.workers = max(2, min(a.workers, room))
        if self.workers < a.workers:
            say(f"{self.workers} workers, not {a.workers}: only {available()} MB of memory are free")
        self.failed: dict[str, str] = {}  # name -> why
        self.flaky: dict[str, str] = {}
        self.took: dict[str, float] = {}

    def run(self, name: str, command: list, nice: bool = True, **env) -> int:
        """Its output goes on as it comes."""
        start = time.monotonic()
        code = subprocess.run(["nice", "-n", "10", *command] if nice else command, cwd=ROOT, env={**os.environ, **env}).returncode
        self.took[name] = round(time.monotonic() - start)
        say(f"{name}: {'ok' if not code else f'exit code {code}'} after {self.took[name]} s")
        return code

    def pytest(self, name: str, *args, **env) -> list[dict]:
        """The failures. One that pytest cannot name, as when a worker dies, is a failure with the name of the part."""
        report = self.out / f"{name}.jsonl"
        code = self.run(name, [self.python, "-m", "pytest", "-q", *args], POKER_REPORT=str(report), **env)
        lines = [json.loads(x) for x in report.read_text().splitlines()] if report.exists() else []
        bad = [x for x in lines if not x["ok"]]
        return bad if bad or not code else [{"test": name, "seed": None, "why": f"pytest ended with {code} and named no test"}]

    def whole(self) -> list[dict]:
        return self.pytest("pytest", "-n", str(self.workers), "--dist", "loadgroup", "--no-loadscope-reorder")

    def steps(self, name: str, *steps) -> dict[str, list[str]]:
        report = self.out / f"{name}.jsonl"
        code = self.run(name, [self.browser, "tools/e2e.py", *steps, "--report", str(report)], nice=False)
        lines = [json.loads(x) for x in report.read_text().splitlines()] if report.exists() else []
        bad = {x["step"]: x["why"] for x in lines if x["why"]}
        return bad if bad or not code else {name: [f"ended with {code} and named no step"]}

    def beside(self) -> None:
        self.bad_steps = self.steps("e2e")
        if self.run("survive", [self.python, "tools/survive.py", "restart", "--rounds", "4"]):
            self.failed["survive"] = "see above"

    def again(self, bad: list[dict]) -> None:
        """Nothing else runs now, and that is fair: what counts against the game is no question of time."""
        excused = 0
        for x in bad:
            name, why = x["test"], x["why"].strip().split("\n")[0][:200]
            if excused < MOST_FLAKY and x["seed"] is not None and waited_too_long(x["why"]):
                excused += 1
                tries = [self.pytest(f"again-{excused}-{n}", name, **({"POKER_SEED": str(x["seed"])} if n < 2 else {})) for n in range(5)]
                if not any(tries):
                    self.flaky[name] = why
                    continue
            self.failed[name] = why
        for step, whys in self.bad_steps.items():
            if excused < MOST_FLAKY and all(waited_too_long(re.sub(r"^line \d+: ", "", w)) for w in whys):
                excused += 1
                if not any(self.steps(f"e2e-again-{step}-{n}", step) for n in range(3)):
                    self.flaky[f"e2e {step}"] = whys[0][:200]
                    continue
            self.failed[f"e2e {step}"] = whys[0][:200]

    def all(self) -> bool:
        start = time.monotonic()
        if bad := self.pytest("quick", *FIRST):
            self.failed = {x["test"]: x["why"].split("\n")[0][:200] for x in bad}
        else:
            other = threading.Thread(target=self.beside)
            other.start()
            bad = self.whole()
            other.join()
            self.again(bad)
        self.took["all"] = round(time.monotonic() - start)
        (self.out / "result.json").write_text(json.dumps({"passed": not self.failed, "failed": self.failed, "flaky": self.flaky, "seconds": self.took, "workers": self.workers}, indent=1))
        for what, names in (("FAILED", self.failed), ("FLAKY", self.flaky)):
            for name, why in names.items():
                print(f"{what} {name}\n    {why}")
        say(f"{self.took}")
        print(f"FAILED: {', '.join(self.failed)}" if self.failed else "PASSED" + (f", FLAKY: {', '.join(self.flaky)}" if self.flaky else ""), flush=True)
        return not self.failed


def slow(folder: str) -> None:
    lines = [json.loads(x) for x in Path(folder, "pytest.jsonl").read_text().splitlines()]
    slowest = sorted(((x["seconds"], x["test"]) for x in lines if x["seconds"] >= 1), reverse=True)
    (ROOT / "tests/slow.txt").write_text("".join(f"{s:.0f} {name}\n" for s, name in slowest))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="?", choices=["slow"])
    p.add_argument("folder", nargs="?")
    p.add_argument("--workers", type=int, default=int(os.environ.get("TEST_WORKERS", 4)))
    p.add_argument("--out", default=str(Path.home() / "data/mixed-games/suite"))
    a = p.parse_args()
    if a.what:
        slow(a.folder)
    else:
        sys.exit(not Suite(a).all())
