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
    K["call"] = [finish(lay([(0, clack(i), .8), (U(48, 66), clack(i + 3), 1), (U(120, 140), clack(i + 5, soft=6000), .4), (0, thump(), .5), (55, thump(), .45)]), -21, 300) for i in range(5)]
    K["bet"] = [finish(lay([(t, clack(soft=U(6500, 10000)), g) for t, g in zip(np.cumsum(np.r_[0, U(30, 62, 5)]), (.6, .8, .75, 1, .7, .45))] + [(0, thump(), .55), (95, thump(), .6)]), -19, 460) for _ in range(5)]
    def shove():
        t = np.sort(np.r_[0, U(0, 1, 15) ** .8 * 520]); body = cut("chips_dropped_on_to_chips_5", 1200, 480)
        return finish(lay([(a, clack(soft=U(5000, 9500)), U(.35, .9)) for a in t] + [(60, filt(pitch(body, .84), 160, 8500), .9), (0, thump(), .7), (210, thump(), .6), (430, thump(), .8)]), -17, 860)
    K["big"] = [shove() for _ in range(3)]
    def rake():
        t = np.sort(U(0, 700, 17)); return finish(lay([(a, clack(soft=U(4000, 7500)), .35 + .5 * np.sin(np.pi * min(1, a / 800 + .1))) for a in t] + [(690, clack(0), .8), (690, thump(), .8)]), -20, 950)
    K["rake"] = [rake() for _ in range(3)]
    K["turn"] = [finish(lay([(0, filt(pitch(cut("Flip_Toss", 84, 82, 80, .2), r), 180, 9000), .9), (78 / r, thump(r=.95), .4)]), -23, 210) for r in (.86, .92, .98, 1.04)]
    K["muck"] = [finish(lay([(0, filt(pitch(cut("dealt_on_to_felt", a, ms, 30), r), 140, 7000), 1), (40, thump(), .12)]), -26, 260) for a, ms, r in ((152, 170, .9), (356, 105, .85), (152, 170, 1.02))]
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
