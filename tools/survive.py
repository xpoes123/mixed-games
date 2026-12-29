"""What happens to games in progress when the server is killed, restarted or runs out of disk. Starts its own server and bots.

  tools/survive.py restart [--rounds 8]     kill -9 and planned restarts in turn, always in the middle of hands
  tools/survive.py disk                     a full disk during play, then room again (needs `unshare`, part of Linux)

Run with the project's Python. Exit code 0 means that no chip and no card changed.
"""
import argparse
import asyncio
import json
import os
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

import backup
from bots import NAMES, Bot
from gamelog import read, replay
from load import running, start_server
from ports import free_port

BASE = "http://127.0.0.1:{}"


async def seat(base: str, tables: int, seats: int, pace) -> list[list[Bot]]:
    out = []
    for t in range(tables):
        bots = [Bot(base, name, pace=pace, host=i == 0, headers={"X-Forwarded-For": f"10.0.{t}.{i + 1}"}, seed=t * 10 + i)
                for i, name in enumerate(NAMES[:seats])]
        for b in bots:
            b.friends = {x.name for x in bots}
        code = await bots[0].create(games=("nlhe", "plo"), rake=5, rake_cap=20)
        bots[0].life = asyncio.create_task(bots[0].run())
        for b in bots[1:]:
            b.life = asyncio.create_task(join(b, code))
        out.append(bots)
    await until("everybody to sit", lambda: all(b.state for bots in out for b in bots), 60)
    return out


async def join(b: Bot, code: str) -> None:
    await b.ask(code)
    await b.run()


async def until(what: str, test, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not test():
        if time.monotonic() > end:
            raise AssertionError(f"waited {seconds} s for {what}")
        await asyncio.sleep(.01)


async def health(base: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            return (await c.get(f"{base}/healthz")).json()
    except httpx.HTTPError:
        return None


async def started(server, base: str) -> None:
    end = time.monotonic() + 60
    while not await health(base):
        running(server)
        if time.monotonic() > end:
            raise AssertionError("waited 60 s for the server to start")
        await asyncio.sleep(.1)


def money(s: dict) -> dict:
    """Everything a player can see that a restart must not change."""
    return {"stacks": {p["id"]: p["stack"] for p in s["people"]}, "ledger": s["ledger"], "pot": s["hand"]["pot"],
            "bets": {p["seat"]: (p["bet"], p["folded"]) for p in s["hand"]["players"]},
            "cards": [[c.get("card") for c in p["cards"]] for p in s["hand"]["players"]],
            "board": [c["card"] for c in s["hand"]["board"]]}


def in_hand(bots: list[Bot]) -> bool:
    return all(b.state["hand"] and not b.state["hand"]["done"] for b in bots)


async def restart(a) -> None:
    base = BASE.format(a.port)
    with tempfile.TemporaryDirectory(dir=a.data) as folder:
        server = start_server(a.port, folder)
        try:
            await started(server, base)
            tables = await seat(base, a.tables, 4, (.2, .9))
            everyone = [b for bots in tables for b in bots]
            same = moved = 0
            for n in range(a.rounds):
                hard = n % 2 == 0
                await until("hands to go on", lambda: sum(in_hand(bots) for bots in tables) >= .8 * a.tables, 60)
                await asyncio.sleep(.2 * (n % 3))  # before the flop, during it, later
                before = {b: b.state for b in everyone}
                start = time.monotonic()
                server.send_signal(signal.SIGKILL if hard else signal.SIGTERM)
                await asyncio.to_thread(server.wait, 20)
                stopped = time.monotonic() - start
                before = {b: b.state for b in everyone}
                first: dict[Bot, tuple[dict, float]] = {}
                for b in everyone:
                    b.on_state = lambda m, b=b: b not in first and first.update({b: (m, time.monotonic() - start)})
                server = start_server(a.port, folder)
                await until("all bots to be back", lambda: running(server) and len(first) == len(everyone), 30)
                h = await health(base)
                assert h["ok"] and not h["skipped"] and not h["voided"] and h["tables"] == a.tables, h
                for b in everyone:
                    old, new = before[b], first[b][0]
                    assert new["boot"] != old["boot"]
                    assert sum(r["net"] for r in new["ledger"]) == 0
                    if new["turn_id"] == old["turn_id"] and new["hand"]["hand"] == old["hand"]["hand"] and not old["hand"]["done"]:
                        assert money(new) == money(old), f"{b.name}: chips or cards changed"
                        same += 1
                    else:  # the last action was stored but not told, or somebody acted before this one was back
                        assert sum(new_total(new)) == sum(new_total(old)) or bought(new) != bought(old)
                        moved += 1
                back = sorted(t for _, t in first.values())
                print(f"{'kill -9' if hard else 'planned'}: stopped in {stopped:.1f} s, {h['hands']} of {a.tables} hands going on, "
                      f"players back after {statistics.median(back):.1f} s (last {back[-1]:.1f} s)", flush=True)
            hands = [len(set().union(*(b.hands for b in bots))) for bots in tables]
            await until("play to go on", lambda: all(len(set().union(*(b.hands for b in bots))) > n + 1 for bots, n in zip(tables, hands)), 90)
            await close(everyone)
        finally:
            server.terminate()
            server.wait(20)
        print(f"{same} views identical after a restart, {moved} had moved on by an action, all with the same chips in total")
        finish(folder, everyone)


def new_total(s: dict) -> list[int]:
    return [r["stack"] for r in s["ledger"]]


def bought(s: dict) -> int:
    return sum(r["bought_in"] for r in s["ledger"])


async def close(everyone: list[Bot]) -> None:
    for b in everyone:
        await b.close()
        b.life.cancel()
    await asyncio.gather(*(b.life for b in everyone), return_exceptions=True)


def finish(folder: str, everyone: list[Bot], data: Path | None = None, quiet: bool = True) -> None:
    wrong = [w for events in read(Path(data or folder, "gamelog.db")).values() for w in replay(events)[1]]
    assert not wrong, wrong
    log = Path(folder, "server.log").read_text()
    codes = {b.code for b in everyone} | {c.value for b in everyone for c in b.http.cookies.jar}
    assert not any(c in log for c in codes), "the server's log holds a table code or a cookie"
    assert not quiet or not log, log
    errors = [e for b in everyone for e in b.errors if "server" not in e]
    assert not errors, errors
    print(f"game log adds up; server log: {len(log.splitlines())} lines, no codes or cookies")


async def disk(a) -> None:
    base = BASE.format(a.port)
    with tempfile.TemporaryDirectory(dir=a.data) as folder:
        small = Path(folder, "disk")
        small.mkdir()
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=4m", "tmpfs", small], check=True)
        try:
            await full_disk(a, base, folder, small)
        finally:
            subprocess.run(["umount", "-l", small])


async def full_disk(a, base: str, folder: str, small: Path) -> None:
    server = start_server(a.port, folder, small)
    try:
        await asyncio.sleep(2)
        tables = await seat(base, 3, 4, (.1, .4))
        everyone = [b for bots in tables for b in bots]
        await until("play", lambda: all(in_hand(bots) for bots in tables), 30)
        filler = small / "filler"
        with open(filler, "wb", buffering=0) as f:
            try:
                while f.write(b"x" * 512):
                    pass
            except OSError:
                pass
        await asyncio.sleep(12)
        h = await health(base)
        print("full for 12 s:", {k: h[k] for k in ("ok", "tables", "hands", "sockets")})
        assert server.poll() is None and not h["ok"] and h["sockets"] == len(everyone)
        try:
            backup.make(small / "poker.db", "manual", server.pid)
            raise AssertionError("a backup on a full disk claimed to work")
        except Exception as e:
            assert not isinstance(e, AssertionError), e
        assert not list(small.glob("backups/*"))
        lines = len(Path(folder, "server.log").read_text().splitlines())
        before = [money(b.state) for b in everyone if in_hand([b])]
        filler.unlink()
        hands = [len(bots[0].hands) for bots in tables]
        await until("play to go on by itself", lambda: all(len(bots[0].hands) > n + 1 for bots, n in zip(tables, hands)), 120)
        assert (await health(base))["ok"] and before
        assert all(sum(r["net"] for r in b.state["ledger"]) == 0 for b in everyone)
        print(f"{lines} log lines while full; play went on by itself once there was room")
        await close(everyone)
    finally:
        server.terminate()
        server.wait(20)
    finish(folder, everyone, small, quiet=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["restart", "disk"])
    p.add_argument("--rounds", type=int, default=8)
    p.add_argument("--tables", type=int, default=5)
    p.add_argument("--port", type=int, default=free_port())
    p.add_argument("--data", default=tempfile.gettempdir(), help="where the throwaway databases go")
    args = p.parse_args()
    if args.what == "disk" and os.geteuid() != 0:  # its own mounts, without being root outside
        os.execvp("unshare", ["unshare", "-Urm", sys.executable, *sys.argv])
    asyncio.run(restart(args) if args.what == "restart" else disk(args))
