"""Load check: starts its own server, fills tables with bots and adds what a bad evening brings. Reports delay, CPU and memory.

  tools/load.py                   20 tables of 6, 4 people waiting at each, 200+ sockets, 10 slow phones, a flood of requests; a minute
  tools/load.py --calm            the same tables without the trouble
  tools/load.py --tables 50 --seconds 20

Run with the project's Python. Each person sends an X-Forwarded-For of their own, as Caddy would for people in different homes,
so the per-address limits stay on and count as they do in real use.
"""
import argparse
import asyncio
import json
import os
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from bots import NAMES, Bot

ROOT = Path(__file__).resolve().parent.parent
TICKS = os.sysconf("SC_CLK_TCK")


def free_port() -> int:
    """Below the range that outgoing connections use, so it is still free when a killed server wants it back."""
    while True:
        port = random.randrange(20000, 32000)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port


def running(server: subprocess.Popen) -> bool:
    """Say so at once if it is gone, for example because another program has its port. Bots would look for their table in vain."""
    assert server.poll() is None, f"the server under test has stopped by itself, exit {server.returncode}"
    return True


def start_server(port: int, folder: str, disk: str | None = None) -> subprocess.Popen:
    """The server's log goes to `folder`, its databases to `disk` or the same place."""
    env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": f"http://127.0.0.1:{port}",
           "POKER_PORT": str(port), "POKER_DB": f"{disk or folder}/poker.db", "MALLOC_ARENA_MAX": "2"}
    return subprocess.Popen([sys.executable, "-m", "poker.server"], cwd=ROOT, env=env,
                            stdout=open(f"{folder}/server.log", "a"), stderr=subprocess.STDOUT)


def cpu_seconds(pid: int) -> float:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / TICKS


def memory_mb(pid: int, key: str = "VmRSS") -> float:
    line = next(x for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith(key))
    return int(line.split()[1]) / 1024


async def main(a) -> int:
    with tempfile.TemporaryDirectory(dir=a.data) as folder:
        server = start_server(a.port, folder)
        try:
            await asyncio.sleep(2)
            running(server)
            return await measure(a, server, folder)
        finally:
            server.terminate()
            server.wait(20)


async def join(b: Bot, code: str) -> None:
    await b.ask(code)
    await b.run()


async def wait_at_the_door(base: str, code: str, ip: str, counts: dict) -> None:
    """Somebody the host never answers. The page asks every 2 to 3 seconds."""
    async with httpx.AsyncClient(base_url=base, headers={"Origin": base, "X-Forwarded-For": ip}, timeout=30) as c:
        r = await c.post(f"/api/t/{code}/request", json={"name": f"Door {ip[-3:]}", "stack": 1000, "note": "x" * 140})
        while True:
            counts[r.status_code] = counts.get(r.status_code, 0) + 1
            await asyncio.sleep(2.5)
            r = await c.get(f"/api/t/{code}")


async def flood(base: str, code: str, ip: str, counts: dict) -> None:
    """One address that asks as fast as it can: for pages, seats, PINs and tables."""
    async with httpx.AsyncClient(base_url=base, headers={"Origin": base, "X-Forwarded-For": ip}, timeout=30) as c:
        n = 0
        while True:
            n += 1
            what = [("GET", f"/api/t/{code}", None), ("POST", f"/api/t/{code}/request", {"name": f"F{n}", "stack": 1}),
                    ("POST", f"/api/t/{code}/pin", {"name": "Ada", "pin": "000000"}), ("POST", "/api/tables", {"title": 1}),
                    ("GET", "/api/t/AAAAAAAAAAAAAAAA", None)][n % 5]
            try:
                r = await c.request(what[0], what[1], json=what[2])
                counts[r.status_code] = counts.get(r.status_code, 0) + 1
            except httpx.HTTPError as e:
                counts[type(e).__name__] = counts.get(type(e).__name__, 0) + 1


async def slow_phone(b: Bot, base: str, counts: dict) -> None:
    """A second tab of a player, on a phone that has stopped reading while its socket stays open."""
    while True:
        try:
            async with connect(base.replace("http", "ws", 1) + f"/api/t/{b.code}/ws", origin=base, proxy=None, max_queue=1,
                               additional_headers={**b._cookie(), **b.headers}, ping_interval=None) as ws:
                ws.transport.pause_reading()
                counts["opened"] = counts.get("opened", 0) + 1
                await asyncio.sleep(3600)
        except (OSError, WebSocketException):
            counts["closed"] = counts.get("closed", 0) + 1
            await asyncio.sleep(2)


async def extra_tab(b: Bot, base: str) -> None:
    while True:
        try:
            async with connect(base.replace("http", "ws", 1) + f"/api/t/{b.code}/ws", origin=base, proxy=None,
                               additional_headers={**b._cookie(), **b.headers}) as ws:
                async for _ in ws:
                    pass
        except (OSError, WebSocketException):
            await asyncio.sleep(1)


async def measure(a, server, folder) -> int:
    base, tables, runs = f"http://127.0.0.1:{a.port}", [], []
    empty = memory_mb(server.pid)
    pace = (.05, .2) if a.fast else (1, 3)
    for t in range(a.tables):
        bots = [Bot(base, name, pace=pace, host=i == 0, timeouts=0, headers={"X-Forwarded-For": f"10.0.{t}.{i + 1}"}, seed=t * 10 + i)
                for i, name in enumerate(NAMES[:a.seats])]
        for b in bots:
            b.friends = {x.name for x in bots}
        code = await bots[0].create(games=("nlhe", "plo"))
        runs.append(asyncio.create_task(bots[0].run()))
        runs += [asyncio.create_task(join(b, code)) for b in bots[1:]]
        tables.append(bots)
    everyone = [b for bots in tables for b in bots]
    while not all(b.state for b in everyone):
        await asyncio.sleep(.1)
    door, flooded, slow = {}, {}, {}
    if not a.calm:
        for bots in tables:
            bots[0]._run_table = nothing  # the host stops answering the door, and new people come
        for t, bots in enumerate(tables):
            runs += [asyncio.create_task(wait_at_the_door(base, bots[0].code, f"10.1.{t}.{i + 1}", door)) for i in range(4)]
            runs += [asyncio.create_task(extra_tab(b, base)) for b in bots[1:5]]
        runs += [asyncio.create_task(flood(base, tables[0][0].code, f"10.2.0.{i % 5}", flooded)) for i in range(20)]
        runs += [asyncio.create_task(slow_phone(tables[i % a.tables][5 % a.seats], base, slow)) for i in range(10)]
        await asyncio.sleep(3)
    for b in everyone:
        b.acts.clear()
        b.bytes = 0
    health = await healthz(base)
    print(f"{len(everyone)} players at {a.tables} tables, {health['sockets']} sockets. Playing for {a.seconds} s", flush=True)
    cpu, start = cpu_seconds(server.pid), time.monotonic()
    checks = []
    while time.monotonic() - start < a.seconds:
        at = time.perf_counter()
        await healthz(base)
        checks.append(time.perf_counter() - at)
        await asyncio.sleep(1)
    took = time.monotonic() - start
    cpu = cpu_seconds(server.pid) - cpu
    acts = [x for b in everyone for x in b.acts]
    print(f"{sum(max(len(b.hands) for b in bots) for bots in tables)} hands, {len(acts)} acts")
    q = statistics.quantiles(acts, n=100)
    print(f"act to state: p50 {q[49] * 1000:.1f} ms, p99 {q[98] * 1000:.1f} ms, max {max(acts) * 1000:.1f} ms. healthz max {max(checks) * 1000:.0f} ms")
    full = memory_mb(server.pid)
    print(f"server CPU {100 * cpu / took:.1f}% of one core. Memory {empty:.0f} MB empty, {full:.0f} MB now (peak {memory_mb(server.pid, 'VmHWM'):.0f}), "
          f"{(full - empty) / a.tables:.2f} MB a table")
    print(f"sent to each player: {statistics.mean(b.bytes for b in everyone) / took / 1024:.1f} KB/s")
    for what, counts in (("waiting people", door), ("flood", flooded), ("slow phones", slow)):
        if counts:
            print(f"{what}: {json.dumps(counts)}" + (f", {sum(counts.values()) / took:.0f} a second" if what == "flood" else ""))
    sizes = {p.name: p.stat().st_size // 1024 for p in Path(folder).iterdir()}
    print(f"files, KB: {sizes}")
    errors = [e for b in everyone for e in b.errors]
    log = Path(folder, "server.log").read_text()
    print(f"refused acts: {errors or 'none'}; server log: {log[-1000:] or 'empty'}")
    for r in runs:
        r.cancel()
    await asyncio.gather(*runs, return_exceptions=True)
    for b in everyone:
        await b.close()
    return bool(errors or log)


async def nothing(_state) -> None:
    pass


async def healthz(base: str) -> dict:
    async with httpx.AsyncClient(timeout=10) as c:
        return (await c.get(f"{base}/healthz")).json()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tables", type=int, default=20)
    p.add_argument("--seats", type=int, default=6)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--calm", action="store_true")
    p.add_argument("--fast", action="store_true", help="bots that hardly think")
    p.add_argument("--port", type=int, default=free_port())
    p.add_argument("--data", default=tempfile.gettempdir(), help="where the throwaway databases go")
    sys.exit(asyncio.run(main(p.parse_args())))
