"""Plays every recipe that is allowed, with two and with the most players, and checks all that tests/test_own_games.py checks of a few:
chips, winners, who sees what, a restart in the middle, the hand file in Python and JavaScript, and the chances.

    PYTHONPATH=. python tools/check_recipes.py --workers 4 [--seed 1] [--hands 1] [--only TEXT] [--every 10]

Prints one line for each game that failed, and at the end how many were played and how long the slowest took. About 0.4 s for each, on one core."""
import argparse
import multiprocessing as mp
import sys
import time
import traceback
import warnings
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def work(job):
    import test_own_games as own
    warnings.simplefilter("ignore")
    keys, seed, hands = job
    bad, slow, played = [], (0, ""), []
    for key in keys:
        for n in own.sizes(key):
            t = time.monotonic()
            try:
                played.append((key, n, own.play(key, n, seed, hands)))
            except Exception as e:
                at = traceback.extract_tb(e.__traceback__)[-1]
                bad.append(f"{key} with {n}: {type(e).__name__} {str(e)[:300]} ({Path(at.filename).name}:{at.lineno})")
            slow = max(slow, (time.monotonic() - t, f"{key} with {n}"))
    try:
        own.check_page([x for *_, x in played])
    except Exception:  # which one?
        for key, n, x in played:
            try:
                own.check_page([x])
            except Exception as e:
                bad.append(f"{key} with {n}: page: {str(e)[:300]}")
    return len(played), bad, slow, sum(len(x[1]) for *_, x in played)


def main():
    from poker import recipes as mix
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--hands", type=int, default=1)
    a.add_argument("--only", default="")
    a.add_argument("--every", type=int, default=1, help="only each n-th")
    o = a.parse_args()
    keys = [k for k in map(mix.key_of, mix.every()) if o.only in k][::o.every]
    jobs, start = [(keys[i:i + 20], o.seed, o.hands) for i in range(0, len(keys), 20)], time.monotonic()
    done = failed = spots = 0
    slowest = (0, "")
    with mp.get_context("spawn").Pool(o.workers) as pool:
        for i, (n, bad, slow, all_in) in enumerate(pool.imap_unordered(work, jobs), 1):
            done, failed, slowest, spots = done + n, failed + len(bad), max(slowest, slow), spots + all_in
            for line in bad:
                print(line, flush=True)
            if not i % 20:
                print(f"... {i * 20} of {len(keys)}", flush=True)
    print(f"{len(keys)} games, {done} tables played to the end, {spots} times all in with open hands, {failed} problems, slowest {slowest[0]:.1f} s ({slowest[1]}), {time.monotonic() - start:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
