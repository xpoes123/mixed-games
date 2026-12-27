"""Build the table sounds from studio recordings: cut single hits, layer a soft body underneath, vary, shape, balance.

Usage: mix.py <folder of source WAVs> [out.js]. Sources are listed in CREDITS.md and are not kept in the repo."""
import base64, json, os, pathlib, subprocess, sys
import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt

SR = 48000
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
rng = np.random.default_rng(7)
U = rng.uniform
s = lambda ms: int(ms * SR / 1000)
BRIGHT, BODY, ROOM = (float(v) for v in os.environ.get("MIX", "1.7,.8,.5").split(","))  # tuning knobs
cache = {}

def src(key):
    if key not in cache:
        f, = SRC.glob(f"*{key}*.wav")
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-map", "0:a", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
        cache[key] = np.frombuffer(r.stdout, np.float32).astype(float)
    return cache[key]

def filt(x, lo=None, hi=None, order=1):
    if lo: x = sosfilt(butter(order, lo, "high", fs=SR, output="sos"), x)
    if hi: x = sosfilt(butter(order, hi, "low", fs=SR, output="sos"), x)
    return x

def cut(key, at, ms, pre=4, fade=.55):
    """One hit: starts just before it lands, fades out over the last part."""
    x = src(key)[max(0, s(at - pre)):s(at + ms)].copy(); f = s(1.5); x[:f] *= np.linspace(0, 1, f)
    q = int(len(x) * fade); x[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    return x / (np.abs(x).max() + 1e-9)

def pitch(x, r): return np.interp(np.arange(0, len(x) - 1, r), np.arange(len(x)), x)

def lay(parts, tail=20):
    n = max(s(t) + len(x) for t, x, _ in parts) + s(tail); y = np.zeros(n)
    for t, x, g in parts: y[s(t):s(t) + len(x)] += g * x
    return y

CLACKS = [("chips_dropped_on_to_stack_8", 196, 110), ("chips_dropped_on_to_chips_5", 224, 62), ("chips_dropped_on_to_chips_5", 292, 58), ("chips_dropped_on_to_chips_5", 356, 90),
          ("chips_dropped_on_to_chips_5", 660, 80), ("chips_dropped_on_to_chips_5", 748, 120), ("chips_dropped_on_to_chips_5", 1200, 90), ("chips_dropped_on_to_chips_5", 1484, 45), ("chips_dropped_on_to_chips_5", 1300, 95)]

def clack(i=None, r=None, soft=9000):
    """A single clay chip landing. Softer landings are duller, as in life."""
    k, at, ms = CLACKS[rng.integers(len(CLACKS)) if i is None else i % len(CLACKS)]
    return filt(pitch(cut(k, at, ms), r or U(.80, .92)), 160, min(soft * BRIGHT, 16000))

def thump(level=1., r=None):
    """The soft weight under a landing: a felted chess piece set down, highs removed."""
    k, at = (("Castling_Movements_08", 332), ("Castling_Movements_08", 704), ("King_Takes", 912), ("King_Takes", 2000))[rng.integers(4)]
    return BODY * level * filt(pitch(cut(k, at, 150), r or U(.72, .86)), 60, 900, 2)

def room(x):
    """A few soft early reflections, as if off a table and near walls. No echo tail."""
    y = np.r_[x, np.zeros(s(70))]; d = filt(x, 250, 3800)
    for t, g in ((7.1, .20), (11.7, .16), (17.9, .13), (26.3, .10), (37.1, .07), (52.9, .04)): y[s(t):s(t) + len(d)] += ROOM * g * d
    return y

def finish(x, loud, ms=None):
    if ms: x = x[:s(ms)]
    if ROOM: x = room(x)
    x = filt(x, 45, 13500); q = min(len(x) // 2, s(45)); x[-q:] *= np.cos(np.linspace(0, np.pi / 2, q)) ** 2
    w = s(30); x = x * 10 ** (loud / 20) / np.sqrt(np.convolve(x ** 2, np.ones(w) / w, "same").max())
    return np.where(np.abs(x) > .6, np.sign(x) * (.6 + .35 * np.tanh((np.abs(x) - .6) / .35)), x)

def make():
    K = {}
    K["chip"] = [finish(lay([(0, clack(i, soft=6500), 1), (0, thump(), .35)]), -27, 120) for i in (0, 4, 6, 8, 3)]
    def clump(n, over, soft=10000):
        """n chips landing as one: all inside `over` ms, bunched at the start and never evenly spaced, so no beat can be heard."""
        t = np.r_[0, np.sort(over * U(0, 1, n - 1) ** 1.7)]; g = np.r_[1, U(.35, .85, n - 1)]
        P = []
        for a, v in zip(t, g):
            k, at, ms = CLACKS[rng.integers(len(CLACKS))]; r = U(.74, .95)
            P.append((a, filt(pitch(cut(k, at, 110 if "stack" in k else min(ms, 56), 3, .7), r), 150, soft * U(.6, 1.1)), v))
        return lay(P, 5)
    K["call"] = [finish(lay([(0, clump(3, 24), 1), (0, thump(), .7)], 5), -21, 190) for _ in range(5)]
    K["bet"] = [finish(lay([(0, clump(7, 48), 1), (0, thump(), 1.1)], 5), -19, 230) for _ in range(6)]
    K["big"] = [finish(lay([(0, clump(14, 85), 1), (0, thump(), 1.4), (22, thump(r=.7), 1.)], 5), -17, 290) for _ in range(4)]
    def slide(n, over, soft):
        """Chips rubbing along felt: so many tiny touches that it reads as one rustle."""
        y = np.zeros(s(over + 90))
        for a in U(0, over, n): x = clack(soft=soft); x = x[:s(26)] * np.linspace(1, 0, len(x[:s(26)])) ** 2; i = s(a); y[i:i + len(x)] += U(.2, 1) * x
        return y / np.abs(y).max()
    def allin():
        """The whole stack slides for 480 ms, swelling, then lands as one with a deep hit under it."""
        rub = slide(130, 470, 5200); rub *= np.interp(np.arange(len(rub)), [0, s(420), s(480), len(rub)], [.12, 1, .5, 0])
        return finish(lay([(0, rub, .5), (478, clump(20, 110), 1.2), (476, thump(r=.62), 1.5),
                           (476, filt(pitch(cut("Low_Boom_3", 32, 520, 6, .9), 1.2), 45, 420), .7), (476, filt(pitch(cut("Timpani_Hit", 368, 480, 6, .95), .8), 60, 700), .45)], 40), -12)
    K["allin"] = [allin() for _ in range(3)]
    note = lambda r: filt(pitch(cut("BALAFON", 260, 205, 6, .5), r), 200, 7000)
    K["alert"] = [finish(lay([(0, note(1.0), .85), (150, note(1.335), 1), (430, note(1.0), .85), (580, note(1.335), 1), (0, thump(), .3), (430, thump(), .3)], 60), -15)]
    K["tick"] = [finish(filt(cut("Clock_07", 48, 140), 150, 9000), -20)]
    def rake():
        rub = slide(110, 430, 5600); rub *= np.interp(np.arange(len(rub)), [0, s(150), s(430), len(rub)], [.2, 1, .7, 0])
        return finish(lay([(0, rub, .7), (400, clump(9, 70), 1), (400, thump(), 1.1)], 10), -20, 700)
    K["rake"] = [rake() for _ in range(3)]
    K["turn"] = [finish(lay([(0, filt(pitch(cut("Flip_Toss", 84, 82, 80, .2), r), 180, 9000), .9), (78 / r, thump(r=.95), .4)]), -23, 210) for r in (.86, .92, .98, 1.04)]
    toss = lambda r, soft: filt(pitch(cut("Flip_Toss", 84, 82, 80, .3), r), 160, soft)
    K["muck"] = [finish(lay([(0, toss(r, 5200), .8), (d, toss(r * 1.07, 4600), .6), (d + 60, thump(r=1.05), .22)], 5), -25, 260) for r, d in ((.74, 52), (.78, 46), (.71, 58))]
    knock = lambda r, d: finish(lay([(0, filt(pitch(cut("King_Takes", 912, 170), r), 70, 3200), 1), (d, filt(pitch(cut("King_Takes", 912, 170), r * 1.03), 70, 2800), .72)]), -21, 380)
    K["knock"] = [knock(.74, 150), knock(.78, 163), knock(.71, 156)]
    K["shuffle"] = [finish(filt(cut("handled_shuffled_and_tapped", 700, 1100, 500, .25), 150, 8000), -28)]
    return K

def encode(a):
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-sample_fmt", "s16", "-f", "flac", "-"], input=a.astype(np.float32).tobytes(), capture_output=True, check=True)
    return base64.b64encode(r.stdout).decode()   # lossless: compression was half of what sounded grainy

if __name__ == "__main__":
    K = make(); out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).with_name("clips.js")
    for k, v in K.items(): assert all(np.isfinite(a).all() and np.abs(a).max() < 1 for a in v), k
    out.write_text("const CLIPS=" + json.dumps({k: [encode(a) for a in v] for k, v in K.items()}, separators=(",", ":")) + ";\n")
    print({k: [len(a) * 1000 // SR for a in v] for k, v in K.items()}, out.stat().st_size // 1024, "KB")
