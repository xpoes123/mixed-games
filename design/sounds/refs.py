"""Short excerpts of the real recordings, only for the prototype's side-by-side listening. Not used in play."""
import base64, json, subprocess, sys, pathlib
import numpy as np
import model as M
c, d, p, r, k, a = (M.load(f"fs/{i}.mp3") for i in (633997, 539274, 564128, 217503, 532861, 532861))
k = M.load("knock/256513.mp3"); hits = M.quiet_after(c, M.events(c), 85); dense = M.events(c, 30)
L = {"chip": c[hits[0]:][:M.s(100)], "call": c[dense[0]:][:M.s(230)], "bet": c[dense[1]:][:M.s(380)], "big": a[M.s(95):M.s(760)], "deal": M.cut(d, M.events(d, 160), 90, 330, 1)[0],
     "turn": M.cut(p, M.events(p, 120), 25, 170, 1)[0], "shuffle": r[:M.s(2300)], "knock": k[M.events(k, 150)[0]:][:M.s(400)]}
o = {}
for n, x in L.items():
    x = x / np.abs(x).max() * .7; q = min(len(x), 600); x[-q:] *= np.linspace(1, 0, q)
    o[n] = base64.b64encode(subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "-", "-map_metadata", "-1", "-b:a", "160k", "-f", "mp3", "-"], input=x.astype(np.float32).tobytes(), capture_output=True, check=True).stdout).decode()
(M.OUT / "refs.js").write_text("const REFS=" + json.dumps(o, separators=(",", ":")) + ";\n")
