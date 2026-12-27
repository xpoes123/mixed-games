"""Cut real recordings into takes for each table sound. Trimmed, levelled, nothing else.
python design/sounds/takes.py <reference dir>  ->  takes.js: {sound: [{id, clips}]}"""
import base64, json, pathlib, subprocess, sys
import numpy as np
from scipy.signal import butter, sosfilt
SR, REF, OUT = 44100, pathlib.Path(sys.argv[1]) / "fs", pathlib.Path(__file__).parent
s = lambda ms: int(ms * SR / 1000)
HP = butter(2, 70, "high", fs=SR, output="sos")
#        shortest, longest ms, silence that ends a take, how long before the main hit it may start, loudness, sources in order of preference
WANT = {
 "deal":    (40, 330, 45, 45, -17, [787405, 539274, 571577, 96127, 843344, 108395, 734631, 466796]),
 "turn":    (25, 260, 40, 25, -16, [96127, 108395, 564128, 571577, 539274, 502658, 554208]),
 "muck":    (90, 480, 60, 160, -19, [571581, 843344, 564128, 734631, 466796, 539274]),
 "knock":   (60, 700, 260, 15, -15, [742356, 388269, 543247, 63535, 838083, 578136, 256513]),
 "chip":    (15, 130, 22, 8, -20, [633997, 542642, 706982, 532866, 850377, 540369]),
 "call":    (60, 330, 55, 25, -16, [633997, 706982, 542642, 850377, 540369, 532866, 667567]),
 "bet":     (220, 650, 90, 60, -15, [540368, 850377, 633997, 542642, 667567, 706982, 850378]),
 "big":     (550, 1300, 140, 260, -14, [532861, 532860, 667567, 850378, 633997, 532866]),
 "rake":    (800, 2000, 220, 500, -16, [850377, 667567, 850378, 633997, 542642]),
 "shuffle": (900, 2900, 300, 2500, -21, [217503, 256508, 823805, 734631, 767311]),
}
cache = {}
def load(i):
    if i not in cache:
        f = REF / f"{i}.mp3"
        if not f.exists(): f = REF.parent / "knock" / f"{i}.mp3"
        if not f.exists(): cache[i] = None; return None
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
        cache[i] = sosfilt(HP, np.frombuffer(r.stdout, np.float32).astype(float))
    return cache[i]
def takes(x, lo, hi, gap, pre, n=3):
    h = s(2.5); k = len(x) // h; e = 20 * np.log10(np.sqrt((x[:k * h].reshape(k, h) ** 2).mean(1)) + 1e-7)
    floor = np.percentile(e, 10); th = max(floor + 9, e.max() - 38); on = np.nonzero(e > th)[0]
    if not len(on): return []
    grp = np.split(on, np.nonzero(np.diff(on) > gap / 2.5)[0] + 1); out = []
    for g in grp:
        a, b = g[0], g[-1] + 6; m = a + int(e[a:b].argmax())
        a = max(0, a - 1, m - int(pre / 2.5)); b = min(k, b, a + int(hi / 2.5))
        if (b - a) * 2.5 < lo: continue
        q = e[a:b].max() - max(floor, e[max(0, a - 12):max(1, a - 1)].max() if a > 2 else floor)
        out.append((q + .15 * (e[a:b].max() - e.max()), a, b))
    out.sort(reverse=True); return [x[a * h:b * h].copy() for _, a, b in out[:n]]
def level(x, target):
    f = s(4); x[:f] *= np.linspace(0, 1, f) ** .5; q = min(len(x) // 3, s(30)); x[-q:] *= np.linspace(1, 0, q) ** 2
    w = s(40); p = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, "same").max()); x *= 10 ** (target / 20) / p
    over = np.abs(x).max()
    return np.sign(x) * .97 * np.tanh(np.abs(x) / .97) if over > .8 else x   # soft limit, only when a tip would clip
js, info = {}, {}
for name, (lo, hi, gap, pre, loud, src) in WANT.items():
    js[name] = []
    for i in src:
        x = load(i); T = takes(x, lo, hi, gap, pre) if x is not None else []
        if not T: info.setdefault("nothing usable", []).append(f"{name}:{i}"); continue
        clips = []
        for t in T:
            y = level(t, loud).astype(np.float32); assert np.isfinite(y).all()
            clips.append(base64.b64encode(subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-b:a", "128k", "-f", "mp3", "-"], input=y.tobytes(), capture_output=True, check=True).stdout).decode())
        js[name].append({"id": i, "clips": clips}); info.setdefault(name, []).append(f"{i}:{'/'.join(str(len(t) * 1000 // SR) for t in T)}")
(OUT / "takes.js").write_text("const TAKES=" + json.dumps(js, separators=(",", ":")) + ";\n")
for k, v in info.items(): print(k, v)
print((OUT / "takes.js").stat().st_size // 1024, "KB")
