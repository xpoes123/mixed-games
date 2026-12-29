"""One part of pytest on a second machine. tools/suite.py copies the files there and calls this, first `ready` and then `run`. Python alone, nothing to install.

  part.py ready                    makes the packages ready, exactly those of deploy/constraints.txt. Says {"workers": N}, or {"no": why}
  part.py run 2/2 8,4.8 WORKERS    runs that part, or with the name of a file as well only the tests in it. Each line it says is one of the report of tests/conftest.py, what pytest says goes to the other output

The other machine has work of its own: nothing starts while a game is on its TV or its memory is short, and what runs is killed when that changes, or when whoever called is gone.
Then it ends with 75, and suite.py runs at home what has no result.
"""
import fcntl
import hashlib
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
import urllib.request
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACE = Path.home() / "data/mixed-games-test/suite"
MOST, PER_WORKER, KEEP = 12, 250, 4000  # MB: what a worker needs on average when all are at work, and what the machine keeps
MEMORY = {"MALLOC_MMAP_THRESHOLD_": "32768", "MALLOC_TRIM_THRESHOLD_": "1000000"}  # a state is a text of 60 KB: given back when it is gone. Without this a worker grows from test to test, to three times as much
LISTS = [ROOT / "deploy/constraints.txt", ROOT / "deploy/test-constraints.txt"]
GIVEN_UP = 75


def available() -> int:
    """MB of memory free for this. On Linux only."""
    return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024


def idle() -> int:
    """How many threads of the processor do nothing, from one second. The load average still knows of what was over minutes ago."""
    def now():
        n = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:9]]
        return n[3] + n[4], sum(n)
    before = now()
    time.sleep(1)
    (free, all_) = (b - a for a, b in zip(before, now()))
    return round(free / all_ * os.cpu_count())


def differ() -> list[str]:
    """Packages of this Python that are not the ones the server runs with."""
    out = []
    for line in "\n".join(x.read_text() for x in LISTS).split():
        name, want = line.split("==")
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            have = "none"
        if have != want:
            out.append(f"{name} {have}, not {want}")
    return out


def busy() -> str | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:7790/healthz", timeout=3) as r:
            return "a game is on" if json.load(r)["active"] else None
    except (OSError, ValueError, KeyError):
        return "it does not say whether a game is on"


def python() -> Path:
    """A Python with exactly these packages. Made once for each list of them."""
    home = PLACE / ("venv-" + hashlib.sha256(b"".join(x.read_bytes() for x in LISTS)).hexdigest()[:12])
    if not home.exists():
        part = home.with_name(f"{home.name}.{os.getpid()}")
        subprocess.run([sys.executable, "-m", "venv", part], check=True)
        subprocess.run([part / "bin/python", "-m", "pip", "install", "-q", "--only-binary=:all:", "--no-deps", *(a for x in LISTS for a in ("-r", x))], check=True, stdout=sys.stderr)
        part.rename(home)  # only its programs in bin name the old folder, and `python -m` needs none of them
    return home / "bin/python"


def ready() -> dict:
    if why := busy():
        return {"no": why}
    workers = min(MOST, (available() - KEEP) // PER_WORKER)
    if workers < 3:
        return {"no": f"only {available()} MB of memory are free"}
    python()
    return {"workers": workers}


def run(shard: str, shares: str, workers: str, only: str = "") -> int:
    lock = open(PLACE / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another run is on there", file=sys.stderr)
        return GIVEN_UP
    report = ROOT / "report.jsonl"
    report.unlink(missing_ok=True)
    env = {**os.environ, **MEMORY, "PYTHONPATH": str(ROOT), "POKER_REPORT": str(report), "POKER_SHARD": shard, "POKER_SHARES": shares, **({"POKER_ONLY": str(ROOT / only)} if only else {})}
    tests = subprocess.Popen(["nice", "-n", "10", python(), "-m", "pytest", "-q", "-n", workers, "--dist", "loadgroup", "--no-loadscope-reorder"], cwd=ROOT, env=env,
                             stdin=subprocess.DEVNULL, stdout=sys.stderr, start_new_session=True)
    said, why = 0, None
    try:
        while tests.poll() is None and not why:
            gone = bool(select.select([sys.stdin], [], [], 2)[0]) and not os.read(0, 1)
            why = "whoever called is gone" if gone else busy() or ("memory is short" if available() < KEEP - 1000 else None)
            said = tell(report, said)
    finally:
        if tests.poll() is None:
            os.killpg(tests.pid, signal.SIGKILL)
        tests.wait()
    tell(report, said)
    if why:
        print(f"given up: {why}", file=sys.stderr)
    return GIVEN_UP if why else tests.returncode


def tell(report: Path, said: int) -> int:
    """The whole lines that are new."""
    if report.exists():
        with open(report, "rb") as f:
            f.seek(said)
            new = f.read()
        new = new[:new.rfind(b"\n") + 1]
        sys.stdout.buffer.write(new)
        sys.stdout.flush()
        said += len(new)
    return said


if __name__ == "__main__":
    PLACE.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "ready":
        print(json.dumps(ready()))
    else:
        sys.exit(run(*sys.argv[2:]))
