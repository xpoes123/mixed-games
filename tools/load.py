"""Load check: starts its own server, fills tables with fast bots, reports CPU, memory and act-to-state delay.

  tools/load.py [--tables 5] [--seats 6] [--seconds 60] [--port 7848]

Run with the project's Python. Each bot sends its own X-Forwarded-For, as Caddy would for people in different homes,
so the per-address limits stay on and count as they do in real use.
"""
import argparse
import asyncio
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from bots import Bot, NAMES

ROOT = Path(__file__).resolve().parent.parent
TICKS = os.sysconf("SC_CLK_TCK")


def start_server(port: int, folder: str, disk: str | None = None) -> subprocess.Popen:
    env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": f"http://127.0.0.1:{port}",
           "POKER_PORT": str(port), "POKER_DB": f"{disk or folder}/poker.db"}
    return subprocess.Popen([sys.executable, "-m", "poker.server"], cwd=ROOT, env=env,
                            stdout=open(f"{folder}/server.log", "a"), stderr=subprocess.STDOUT)


def cpu_seconds(pid: int) -> float:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / TICKS


def memory_mb(pid: int, key: str) -> float:
    line = next(x for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith(key))
    return int(line.split()[1]) / 1024


async def main(a) -> int:
    with tempfile.TemporaryDirectory(dir=a.data) as folder:
        server = start_server(a.port, folder)
        try:
            await asyncio.sleep(2)
            return await measure(a, server, folder)
        finally:
            server.terminate()
            server.wait(10)


async def measure(a, server, folder) -> int:
    base, tables, runs = f"http://127.0.0.1:{a.port}", [], []
    for t in range(a.tables):
        bots = [Bot(base, name, pace=(.05, .2), host=i == 0, headers={"X-Forwarded-For": f"10.0.{t}.{i + 1}"}, seed=t * 10 + i)
                for i, name in enumerate(NAMES[:a.seats])]
        for b in bots:
            b.friends = {x.name for x in bots}
        code = await bots[0].create(games=("nlhe", "plo"))
        runs.append(asyncio.create_task(bots[0].run()))
        for b in bots[1:]:
            runs.append(asyncio.create_task(join(b, code)))
        tables.append(bots)
    everyone = [b for bots in tables for b in bots]
    while not all(b.state for b in everyone):
        await asyncio.sleep(.1)
    for b in everyone:
        b.acts.clear()
        b.bytes = 0
    print(f"{len(everyone)} bots seated at {a.tables} tables. Playing for {a.seconds} s")
    cpu, start = cpu_seconds(server.pid), time.monotonic()
    await asyncio.sleep(a.seconds)
    took = time.monotonic() - start
    cpu = cpu_seconds(server.pid) - cpu
    acts = [x for b in everyone for x in b.acts]
    print(f"{sum(max(len(b.hands) for b in bots) for bots in tables)} hands, {len(acts)} acts")
    q = statistics.quantiles(acts, n=100)
    print(f"act to state: p50 {q[49] * 1000:.1f} ms, p99 {q[98] * 1000:.1f} ms, max {max(acts) * 1000:.1f} ms")
    print(f"server CPU {100 * cpu / took:.1f}% of one core, memory {memory_mb(server.pid, 'VmRSS'):.0f} MB "
          f"(peak {memory_mb(server.pid, 'VmHWM'):.0f} MB)")
    print(f"sent to each bot: {statistics.mean(b.bytes for b in everyone) / took / 1024:.1f} KB/s")
    errors = [e for b in everyone for e in b.errors]
    log = Path(folder, "server.log").read_text()
    print(f"refused acts: {errors or 'none'}; server log: {log or 'empty'}")
    for b in everyone:
        await b.close()
    for r in runs:
        r.cancel()
    await asyncio.gather(*runs, return_exceptions=True)
    return bool(errors or log)


async def join(b: Bot, code: str) -> None:
    await b.ask(code)
    await b.run()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tables", type=int, default=5)
    p.add_argument("--seats", type=int, default=6)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--port", type=int, default=7848)
    p.add_argument("--data", default=str(Path.home() / "data/mixed-games"), help="where the throwaway database goes")
    sys.exit(asyncio.run(main(p.parse_args())))
