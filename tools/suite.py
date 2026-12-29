"""Everything a release needs, in one run: pytest, the browser steps beside it, restarts in the middle of hands. tools/release.sh calls it and tags what passes.

  tools/suite.py [--workers N] [--out FOLDER] [--alone]   run with the project's Python; PLAYWRIGHT is a Python that has playwright
  tools/suite.py slow FOLDER                         tests/slow.txt anew, from the times of that run

If TEST_HOST (or the file ~/.config/mixed-games/test-host) names a machine that ssh reaches, part of pytest runs there: tools/part.py. What has no result from there, for
whatever reason, runs here. `--alone` leaves it out. Wherever a test ran: each one that pytest finds must have a result, and one that was skipped has failed.

The quick checks come first, and stop it. After that everything runs to its end, so that one run shows every failure, each said at once as "now failed".

What failed is tried again on the same files, but a second try can only excuse waiting too long: a test whose failure was a time that ran out, and which
then passes five times, twice with the same cards and three times with others. It is named as FLAKY here, in result.json and in the tag. A wrong chip, a card in the wrong
place or any other failure stands, even if it never comes back: it was seen, and somebody has to look. More than two flaky ones fail the run too.

Last line: "PASSED", "PASSED, FLAKY: names" or "FAILED: names", or "STOPPED" by somebody. Without one of these the run was killed, say for want of memory.
"""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from part import MEMORY, PER_WORKER, available, differ, idle

ROOT = Path(__file__).resolve().parent.parent
BROWSERS, SPARE = 2600, 2000  # MB, measured: four browser steps at the same time, and what the machine keeps
FIRST = ["tests/test_modules.py", "tests/test_seed.py", "tests/test_engine.py", "tests/test_table.py"]
THERE, THERE_PYTHON = "data/mixed-games-test/suite", "data/mixed-games-test/venv/bin/python"
SPEED = .7  # of a worker there, next to one here. If it is more, it takes over some of what is left here
WORTH = 25  # seconds of work left for each worker here: less is not worth starting pytest there once more
PYTEST = ["--dist", "loadgroup", "--no-loadscope-reorder"]
_config = Path.home() / ".ssh/config"
SSH = ["ssh", "-F", str(_config) if _config.exists() else "none", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5"]  # -F: not the machine's own settings, which ssh refuses to read inside a sandbox, where nobody is root
WAITED = re.compile(r"^(AssertionError: (timed out waiting|too slow|(\w+: )?waited [\d.]+ s for |Locator expected )|TimeoutError\b)")
MOST_FLAKY = 2


def waited_too_long(why: str) -> bool:
    return bool(WAITED.match(why.strip().split("\n")[0]))


def host() -> str | None:
    file = Path.home() / ".config/mixed-games/test-host"
    return os.environ.get("TEST_HOST") or (file.read_text().strip() if file.exists() else None)


class Far:
    """A second machine for a part of pytest. Whatever goes wrong with it costs time and nothing else: `lines` holds the results that came."""

    def __init__(self, name: str):
        self.name, self.folder, self.workers, self.lines = name, f"{THERE}/run-{os.getpid()}-{int(time.time())}", 0, []
        self.took = 0

    def _do(self, *command, **more) -> subprocess.CompletedProcess:
        return subprocess.run(command, check=True, capture_output=True, text=True, timeout=120, **more)

    def ready(self) -> None:
        try:
            self._do(*SSH, self.name, f"mkdir -p {THERE} && find {THERE} -maxdepth 1 -name 'run-*' -mmin +120 -exec rm -rf {{}} +")
            self._do("rsync", "-a", "-e", shlex.join(SSH), "--exclude", ".venv", "--exclude", ".git", "--exclude", "__pycache__", f"{ROOT}/", f"{self.name}:{self.folder}/")
            said = json.loads(self._do(*SSH, self.name, f"{THERE_PYTHON} {self.folder}/tools/part.py ready").stdout)
            self.workers = said.get("workers", 0)
            say(f"second machine: {self.workers} workers" if self.workers else f"without the second machine: {said['no']}")
        except (subprocess.SubprocessError, OSError, ValueError) as e:
            say(f"without the second machine: {type(e).__name__} {(getattr(e, 'stderr', None) or '')[-300:]}")

    def run(self, shares: str) -> bool:
        """The second of two parts. Whether it got to its end."""
        return self._part("2/2", shares)

    def take(self, names: list[str]) -> bool:
        try:
            self._do(*SSH, self.name, f"cat > {self.folder}/only.txt", input="\n".join(names))
        except (subprocess.SubprocessError, OSError):
            return False
        return self._part("1/1", "1", "only.txt")

    def _part(self, *what: str) -> bool:
        start = time.monotonic()
        with subprocess.Popen([*SSH, self.name, f"{THERE_PYTHON} {self.folder}/tools/part.py run {what[0]} {what[1]} {self.workers} {' '.join(what[2:])}"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
            for line in p.stdout:
                try:
                    self.lines.append(json.loads(line))
                except ValueError:  # the connection broke in the middle of one
                    pass
            code = p.wait()
        took = round(time.monotonic() - start)
        self.took += took
        say(f"second machine: {'ok' if not code else f'exit code {code}'} after {took} s")
        return code in (0, 1)

    def clean(self) -> None:
        subprocess.run([*SSH, self.name, f"rm -rf {self.folder}"], capture_output=True, timeout=60)


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


class Suite:
    def __init__(self, a):
        self.python, self.browser, self.out = sys.executable, os.environ["PLAYWRIGHT"], Path(a.out).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        try:
            self.last = [x for x in json.loads((self.out / "result.json").read_text())["failed"] if x.startswith("tests/")][:20]
        except (OSError, ValueError, KeyError):
            self.last = []
        for old in self.out.glob("*.jsonl"):
            old.unlink()
        room = (available() - BROWSERS - SPARE) // PER_WORKER
        free = idle()  # when others keep the machine busy the browser steps would be late, and some have a clock that runs
        self.workers = min(a.workers, max(2, room), max(6, free))
        if self.workers < a.workers:
            say(f"{self.workers} workers, not {a.workers}: {available()} MB of memory are free, and {free} of {os.cpu_count()} threads")
        self.failed: dict[str, str] = {}  # name -> why
        self.flaky: dict[str, str] = {}
        self.took: dict[str, float] = {}
        self.running: list[subprocess.Popen] = []
        self.counts: dict[str, int] = {}  # where -> how many tests ran there
        self.far = Far(name) if not a.alone and (name := host()) else None

    def stop(self, *_) -> None:
        for p in self.running:
            os.killpg(p.pid, signal.SIGTERM)
        print("STOPPED", flush=True)
        os._exit(1)  # with it goes the connection to the second machine, which then stops by itself

    def run(self, name: str, command: list, nice: bool = True, **env) -> int:
        """Its output goes on as it comes."""
        start = time.monotonic()
        p = subprocess.Popen(["nice", "-n", "10", *command] if nice else command, cwd=ROOT, env={**os.environ, **MEMORY, **env}, start_new_session=True)
        self.running.append(p)  # each with all it starts, so that stop() leaves no browser and no worker behind
        code = p.wait()
        self.running.remove(p)
        self.took[name] = round(time.monotonic() - start)
        say(f"{name}: {'ok' if not code else f'exit code {code}'} after {self.took[name]} s")
        return code

    def pytest(self, name: str, *args, **env) -> list[dict]:
        """The failures. One that pytest cannot name, as when a worker dies, is a failure with the name of the part."""
        return self.bad(name, *self.results(name, *args, **env))

    def bad(self, name: str, lines: list[dict], code: int) -> list[dict]:
        bad = [x for x in lines if "test" in x and not x["ok"]]
        return bad if bad or not code else [{"test": name, "seed": None, "why": f"pytest ended with {code} and named no test"}]

    def results(self, name: str, *args, **env) -> tuple[list[dict], int]:
        report = self.out / f"{name}.jsonl"
        code = self.run(name, [self.python, "-m", "pytest", "-q", *args], POKER_REPORT=str(report), **env)
        return [json.loads(x) for x in report.read_text().splitlines()] if report.exists() else [], code

    def once_more(self) -> list[dict]:
        """What failed in the run before comes first: if it still does, that is known in seconds. It runs with all the others again."""
        if not self.last:
            return []
        lines, code = self.results("failed last time", *self.last)
        return self.bad("failed last time", lines, code) if code != 4 else []  # 4: one of them has another name now

    def whole(self) -> list[dict]:
        """All of pytest, here and on the second machine. The failures; and a test without a result is one."""
        args, far = ["-n", str(self.workers), *PYTEST], self.far if self.far and self.far.workers else None
        if far:
            shares = f"{self.workers},{far.workers * SPEED:.1f}"
            (taken := self.out / "taken.txt").unlink(missing_ok=True)
            other = threading.Thread(target=lambda: far.run(shares) and self.take_over(far, taken))
            other.start()
            here, code = self.results("pytest", *args, POKER_SHARD="1/2", POKER_SHARES=shares, POKER_TAKEN=str(taken))
            other.join()
            self.took["second machine"] = far.took
        else:
            here, code = self.results("pytest", *args)
        bad, there = self.bad("pytest", here, code), far.lines if far else []
        bad += [x for x in there if "test" in x and not x["ok"]]
        lists = [set(x["all"]) for x in here + there if "all" in x]
        every, done = set().union(*lists), {x["test"] for x in here + there if "test" in x}
        if not every or any(x != every for x in lists):
            return [*bad, {"test": "pytest", "seed": None, "why": "it did not find the same tests everywhere"}]
        self.counts = {"here": len({x["test"] for x in here if "test" in x}), "second machine": len({x["test"] for x in there if "test" in x} - {x["test"] for x in here if "test" in x})}
        if far and (left := sorted(every - done)):
            say(f"{len(left)} tests have no result from there and run here")
            names = self.out / "left.txt"
            names.write_text("\n".join(left))
            more, code = self.results("left", *args, f"@{names}")
            bad += self.bad("left", more, code)
            done |= (again := {x["test"] for x in more if "test" in x})
            self.counts["here"] += len(again)
        bad += [{"test": x, "seed": None, "why": "has no result"} for x in sorted(every - done)[:20]]
        self.counts["all"] = len(every)
        with open(self.out / "pytest.jsonl", "a") as f:  # one report of everything, for `slow` and whoever looks
            f.writelines(json.dumps({**x, "seconds": round(x["seconds"] * SPEED, 2)}) + "\n" for x in there if "test" in x)
        return bad

    def take_over(self, far: Far, taken: Path) -> None:
        """The second machine has done its part. How fast each is depends on what else runs there, so it takes from the end of what is left here, as often as that is worth it."""
        while True:
            lines = [json.loads(x) for x in (self.out / "pytest.jsonl").read_text().split("\n")[:-1]]
            gone = {x["test"] for x in lines if "test" in x} | (set(taken.read_text().split("\n")) if taken.exists() else set())
            left = [(name, n) for x in lines if "order" in x for name, n in x["order"] if name not in gone]
            if (work := sum(n for _, n in left)) < WORTH * self.workers:
                return
            names, much = [], 0
            for name, n in reversed(left):
                if much + n > work * far.workers / (far.workers + self.workers):
                    break
                names.append(name)
                much += n
            with open(taken, "a") as f:
                f.write("".join(x + "\n" for x in names))
            say(f"second machine: takes over {len(names)} of the {len(left)} tests that are left")
            if not names or not far.take(names):
                return

    def steps(self, name: str, *steps) -> dict[str, list[str]]:
        report = self.out / f"{name}.jsonl"
        code = self.run(name, [self.browser, "tools/e2e.py", *steps, "--report", str(report)], nice=False)
        lines = [json.loads(x) for x in report.read_text().splitlines()] if report.exists() else []
        bad = {x["step"]: x["why"] for x in lines if x["why"]}
        return bad if bad or not code else {name: [f"ended with {code} and named no step"]}

    def survive(self) -> None:
        if self.run("survive", [self.python, "tools/survive.py", "restart", "--rounds", "4"]):
            self.failed["survive"] = "see above"

    def browsers(self) -> None:
        self.bad_steps = self.steps("e2e")

    def again(self, bad: list[dict]) -> None:
        """Nothing else runs now, and that is fair: what counts against the game is no question of time."""
        late = lambda whys: all(waited_too_long(re.sub(r"^line \d+: ", "", w)) for w in whys)
        sure = bool(self.failed) or any(x["seed"] is None or not waited_too_long(x["why"]) for x in bad) or not all(map(late, self.bad_steps.values()))
        excused = MOST_FLAKY if sure else 0  # one fault that nothing excuses: it has failed, and trying the others again would only take time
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
            if excused < MOST_FLAKY and late(whys):
                excused += 1
                if not any(self.steps(f"e2e-again-{step}-{n}", step) for n in range(3)):
                    self.flaky[f"e2e {step}"] = whys[0][:200]
                    continue
            self.failed[f"e2e {step}"] = whys[0][:200]

    def all(self) -> bool:
        start = time.monotonic()
        asking = threading.Thread(target=self.far.ready) if self.far else None
        if asking:
            asking.start()
        bad = [{"test": "packages", "why": f"not those of the server: {', '.join(x)}"}] if (x := differ()) else self.pytest("quick", *FIRST) or self.once_more()
        if asking:
            asking.join()
        if bad:
            self.failed = {x["test"]: x["why"].split("\n")[0][:200] for x in bad}
        else:
            others = [threading.Thread(target=x) for x in (self.browsers, self.survive)]
            for x in others:
                x.start()
            bad = self.whole()
            for x in others:
                x.join()
            self.again(bad)
        if self.far:
            self.far.clean()
        self.took["all"] = round(time.monotonic() - start)
        (self.out / "result.json").write_text(json.dumps({"passed": not self.failed, "failed": self.failed, "flaky": self.flaky, "tests": self.counts, "seconds": self.took, "workers": self.workers}, indent=1))
        for what, names in (("FAILED", self.failed), ("FLAKY", self.flaky)):
            for name, why in names.items():
                print(f"{what} {name}\n    {why}")
        say(f"{self.took}")
        print(f"FAILED: {', '.join(self.failed)}" if self.failed else "PASSED" + (f", FLAKY: {', '.join(self.flaky)}" if self.flaky else ""), flush=True)
        return not self.failed


def slow(folder: str) -> None:
    lines = [json.loads(x) for x in Path(folder, "pytest.jsonl").read_text().splitlines()]
    slowest = sorted(((x["seconds"], x["test"]) for x in lines if x.get("seconds", 0) >= 1), reverse=True)
    (ROOT / "tests/slow.txt").write_text("".join(f"{s:.0f} {name}\n" for s, name in slowest))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="?", choices=["slow"])
    p.add_argument("folder", nargs="?")
    p.add_argument("--workers", type=int, default=int(os.environ.get("TEST_WORKERS", 8)))
    p.add_argument("--out", default=str(Path.home() / "data/mixed-games/suite"))
    p.add_argument("--alone", action="store_true")
    a = p.parse_args()
    if a.what:
        slow(a.folder)
    else:
        suite = Suite(a)
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(s, suite.stop)
        sys.exit(not suite.all())
