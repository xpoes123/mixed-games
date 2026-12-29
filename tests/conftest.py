"""Every test draws its cards from a seed of its own, new in each run. A failure shows it under "Captured stdout setup", and POKER_SEED repeats it."""
import base64
import os
import random
import secrets

import pytest


def sow(monkeypatch, seed):
    rng = random.Random(seed)
    random.seed(seed)
    for name, f in {"SystemRandom": lambda: rng, "choice": rng.choice, "randbelow": rng.randrange, "randbits": rng.getrandbits,
                    "token_bytes": lambda n=32: rng.randbytes(n), "token_hex": lambda n=32: rng.randbytes(n).hex(),
                    "token_urlsafe": lambda n=32: base64.urlsafe_b64encode(rng.randbytes(n)).rstrip(b"=").decode()}.items():
        monkeypatch.setattr(secrets, name, f)


@pytest.fixture(autouse=True)
def deck_seed(request, monkeypatch):
    seed = int(os.environ.get("POKER_SEED") or secrets.randbits(32))
    print(f'to repeat: POKER_SEED={seed} python -m pytest "{request.node.nodeid}"')
    sow(monkeypatch, seed)


def pytest_runtest_logreport(report):
    """Says at once what failed. The rest of a long run need not be over for it."""
    if report.failed and not os.environ.get("PYTEST_XDIST_WORKER"):
        print(f"\nnow failed: {report.nodeid}\n{report.longreprtext[-1500:]}", flush=True)
