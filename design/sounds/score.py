"""Score sound sets against each other. Usage: score.py <out dir for renders> <set.js> [...]  Prints checks and writes one rendered hand per set."""
import base64, json, pathlib, subprocess, sys
import numpy as np
SR = 48000
HAND = [("shuffle", .2), ("chip", 2.4), ("chip", 2.7), ("call", 3.6), ("muck", 4.6), ("call", 5.5), ("knock", 6.6), ("turn", 7.6), ("turn", 7.75), ("turn", 7.9), ("knock", 9), ("bet", 10), ("muck", 11.2), ("call", 12.2), ("turn", 13.4), ("big", 14.6), ("call", 16), ("turn", 17), ("rake", 18.4)]
def load(p):
    t = pathlib.Path(p).read_text(); d = json.loads(t[t.index("{"):t.rindex("}") + 1])
    d = {k: v[0]["clips"] if isinstance(v[0], dict) else v for k, v in d.items()}
    dec = lambda b: np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], input=base64.b64decode(b), capture_output=True).stdout, np.float32).astype(float)
    return {k: [dec(b) for b in v] for k, v in d.items() if k != "deal"}
def lev(x): w = SR * 30 // 1000; return 10 * np.log10(np.convolve(x ** 2, np.ones(w) / w, "same").max() + 1e-12)
def hiss(x):
    h = SR // 250; e = 10 * np.log10((x[:len(x) // h * h].reshape(-1, h) ** 2).mean(1) + 1e-12); X = np.abs(np.fft.rfft(x * 1.)) ** 2
    return e.max() - e[-6:-1].mean()
def high(x): P = np.abs(np.fft.rfft(x)) ** 2; f = np.fft.rfftfreq(len(x), 1 / SR); return 100 * P[f > 8000].sum() / P.sum()
if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); 
    for p in sys.argv[2:]:
        S = load(p); n = pathlib.Path(p).stem; y = np.zeros(SR * 21); seen = {}
        for k, t in HAND:
            if k not in S: continue
            a = S[k][seen.get(k, 0) % len(S[k])]; seen[k] = seen.get(k, 0) + 1; i = int(t * SR); a = a[:len(y) - i]; y[i:i + len(a)] += a
        y *= .7 / np.abs(y).max(); subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", out / f"{n}.wav"], input=y.astype(np.float32).tobytes(), check=True)
        L = {k: np.mean([lev(a) for a in v]) for k, v in S.items()}; order = [L[k] for k in ("chip", "call", "bet", "big")]
        cor = max(np.corrcoef(v[i][:m], v[j][:m])[0, 1] for k, v in S.items() for i in range(len(v)) for j in range(i) for m in [min(len(v[i]), len(v[j]), 4000)])
        print(f"{n:14s} order {'ok' if order == sorted(order) else 'NO'} most-alike takes {cor:.2f} | " + " ".join(f"{k}:{L[k]:.0f}dB,end-{min(hiss(a) for a in v):.0f},hi{np.mean([high(a) for a in v]):.0f}%" for k, v in S.items()))
