"""Cards that can be repeated, for tests and for the checks of the page. The server has nothing of the kind: `secrets` is replaced from outside."""
import base64
import random
import secrets


def sow(seed, put=setattr):
    rng = random.Random(seed)
    random.seed(seed)
    for name, f in {"SystemRandom": lambda: rng, "choice": rng.choice, "randbelow": rng.randrange, "randbits": rng.getrandbits,
                    "token_bytes": lambda n=32: rng.randbytes(n), "token_hex": lambda n=32: rng.randbytes(n).hex(),
                    "token_urlsafe": lambda n=32: base64.urlsafe_b64encode(rng.randbytes(n)).rstrip(b"=").decode()}.items():
        put(secrets, name, f)
    return rng
