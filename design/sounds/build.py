"""Mix our own table sounds from real recordings, write mp3s and sounds.js. Edit RECIPE, then:
python design/sounds/build.py <audio-src dir>"""
import base64, json, pathlib, subprocess, sys
import numpy as np
src, out = pathlib.Path(sys.argv[1]), pathlib.Path(__file__).parent
K = src / "kenney/Audio"
SETS = {  # name: (files, longest ms, peak)
    "deal": ([K / f"card-slide-{i}.ogg" for i in (1, 2, 4, 5, 6)], 330, .5),
    "turn": ([K / f"card-place-{i}.ogg" for i in (1, 2, 3, 4)], 330, .75),
    "muck": ([K / f"card-shove-{i}.ogg" for i in (1, 2, 3, 4)], 480, .55),
    "chip": ([K / f"chip-lay-{i}.ogg" for i in (1, 2)] + [K / f"chips-stack-{i}.ogg" for i in (2, 5)], 150, .5),
    "call": ([K / f"chips-collide-{i}.ogg" for i in (1, 2, 3, 4)] + [K / f"chips-stack-{i}.ogg" for i in (1, 4, 6)], 240, .75),
    "bet": ([K / f"chips-handle-{i}.ogg" for i in (3, 4)] + [K / "chips-stack-3.ogg"], 380, .85),
    "big": ([K / f"chips-handle-{i}.ogg" for i in (1, 5, 6)], 850, .95),
    "shuffle": ([K / "card-shuffle.ogg"], 2900, .4),
    "knock": ([src / "knock/256513.mp3"], 370, .9),  # two knuckle raps, cut before the third
}
# name: speed (<1 = deeper, heavier), cut (Hz, softens plastic brightness), warm (dB shelf below 400 Hz), thud (felt thump level), room
RECIPE = {
    "deal": (.96, 9000, 2, 0, .05), "turn": (.94, 8500, 3, .10, .06), "muck": (.95, 8000, 2, 0, .06),
    "chip": (.90, 8500, 3, .05, .05), "call": (.88, 8000, 4, .22, .08), "bet": (.87, 7800, 4, .38, .09),
    "big": (.86, 7500, 5, .50, .11), "shuffle": (.97, 8500, 2, 0, .05), "knock": (1.0, 3200, 4, .25, .07),
}
SR, js, rng = 44100, {}, np.random.default_rng(7)

def load(f):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).astype(float)

def onset(a):
    return a[max(0, int(np.argmax(np.abs(a) > .12 * np.abs(a).max())) - int(.002 * SR)):]

def tone(a, cut, warm):
    f = np.fft.rfftfreq(len(a), 1 / SR)
    g = 1 / np.sqrt(1 + (f / cut) ** 6) * (1 + (10 ** (warm / 20) - 1) / (1 + (f / 400) ** 2)) / np.sqrt(1 + (45 / np.maximum(f, 1)) ** 4)
    return np.fft.irfft(np.fft.rfft(a) * g, len(a))

def conv(a, b):
    n = len(a) + len(b); return np.fft.irfft(np.fft.rfft(a, n) * np.fft.rfft(b, n), n)[:len(a)]

# the thump of a hand on felt is the real knock with everything above 260 Hz removed
k = onset(load(src / "knock/256513.mp3"))[:int(.14 * SR)]
THUD = tone(k * np.linspace(1, 0, len(k)), 260, 0); THUD /= np.abs(THUD).max()
t = np.arange(int(.16 * SR)) / SR
ROOM = tone(rng.standard_normal(len(t)) * np.exp(-t / .035), 3500, 0); ROOM /= np.sqrt((ROOM ** 2).sum())

for name, (files, ms, peak) in SETS.items():
    speed, cut, warm, thud, room = RECIPE[name]; js[name] = []
    for n, f in enumerate(files):
        a = onset(load(f))[:int(ms * SR / 1000 * speed)]
        a[-int(.03 * SR):] *= np.linspace(1, 0, int(.03 * SR))
        a = np.interp(np.arange(0, len(a) - 1, speed), np.arange(len(a)), a)
        a = np.concatenate([a, np.zeros(int(.09 * SR))])
        a = tone(a, cut, warm); a /= np.abs(a).max()
        m = min(len(a), len(THUD)); a[:m] += thud * THUD[:m]
        a += room * conv(a, ROOM)
        a = np.tanh(1.15 * a / np.abs(a).max()); a *= peak / np.abs(a).max()
        a[:44] *= np.linspace(0, 1, 44); e = int(.05 * SR); a[-e:] *= np.linspace(1, 0, e) ** 2
        p = out / f"{name}-{n + 1}.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-b:a", "112k", p],
                       input=a.astype(np.float32).tobytes(), check=True)
        js[name].append(base64.b64encode(p.read_bytes()).decode())
(out / "sounds.js").write_text("const CLIPS=" + json.dumps(js, separators=(",", ":")) + ";\n")
print({k: len(v) for k, v in js.items()}, (out / "sounds.js").stat().st_size // 1024, "KB")
