"""Build the emote sounds: short pieces cut from recordings, cleaned, with the room of the table sounds (mix.py), and quieter than "your turn".

Usage: moods.py <folder of source files> [out.js] [folder for listening]. Sources are listed in CREDITS.md and are not kept in the repo.
Here only what is cut from where. When each one plays, so that it falls on the movement: TIME in static/moods.js."""
import base64, json, pathlib, subprocess, sys
import numpy as np
sys.argv, args = sys.argv[:1], sys.argv[1:]  # mix.py reads them when it is imported
import mix
from mix import SR, filt, finish, lay, pitch, s

LOUD, LONG = -27, -36  # the loudest 30 ms and the loudest 400 ms, in dB. "Your turn" has -24 and -32.4: whichever of the two is reached first counts
HEARD = .002  # a sound begins where it first gets this loud. static/sound.js looks for the same place, because decoders put different silences before an mp3
cache = {}

def cut(name, at, ms, rate=1., lo=90, hi=9000, fade=60, start=4, back=False):
    """ms of a file from `at`, both in the source's own time; rate under 1 is lower and slower. Soft at both ends, so nothing clicks. back: played backwards, `at` is then counted from the end."""
    if name not in cache:
        f, = pathlib.Path(args[0]).glob(f"{name}.*")
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-map", "0:a", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
        cache[name] = np.frombuffer(r.stdout, np.float32).astype(float)
    x = filt(pitch(cache[name][::-1 if back else 1][s(at):s(at + ms)], rate), lo, hi, 2)
    a, b = s(start), min(s(fade), len(x) // 2)
    x[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2; x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return x / np.abs(x).max()

def level(x, ms):
    c = np.r_[0, np.cumsum(np.r_[x ** 2, np.zeros(s(ms))])]
    return 10 * np.log10((c[s(ms):] - c[:-s(ms)]).max() / s(ms) + 1e-12)

def one(x):
    y = finish(lay([(0, x, 1)], 0), LOUD)
    y = y * 10 ** (min(LOUD - level(y, 30), LONG - level(y, 400)) / 20)
    return y[np.argmax(np.abs(y) > HEARD):]

def make():
    return {
        "laugh": [one(cut("laugh1", 385, 1560, 1.04, 110, 7500, 260))],
        "cry": [one(lay([(0, cut("cry2", 0, 800, 1., 150, 6500, 200, 25), 1), (840, cut("cry2", 0, 760, .92, 150, 6500, 260, 25), .7)], 0))],
        "tilt": [one(cut("kettle", 9000, 800, .86, 400, 7000, 200, 60))],
        "sweat": [one(lay([(0, cut("gulp", 0, 375, 1., 90, 8000), 1), (0, cut("gulp", 0, 375, 1., 1500, 8000), .3)], 0))],
        "think": [one(cut("think1", 0, 870, .88, 110, 6000, 120, 20))],
        "nh": [one(cut("pop-1", 0, 240, r)) for r in (.82, .9)],
        "wow": [one(cut("gasp2", 0, 455, .84, 110, 8000, 90))],
        "clown": [one(lay([(0, cut("horn", 90, 420, .97, 120, 5500, 120), 1), (700, cut("horn", 615, 420, .97, 120, 5500, 120), .8)], 0))],
        "sleep": [one(cut("snore", 450, 800, .74, 70, 4200, 160, 60))],
        "rich": [one(cut("till", 1420, 950, 1., 160, 8500, 300))],
        "bye": [one(cut("slide_whistle-1", 60, 830, 1., 250, 5000, 120, 15))],
        "beg": [one(lay([(0, cut("whimper", 20410, 560, 1.22, 250, 6000, 150, 20), 1), (500, cut("whimper", 20410, 560, 1.34, 250, 6000, 150, 20), .8)], 0))],
        "sus": [one(cut("think1", 250, 430, .8, 100, 3500, 90, 40, back=True))],  # a falling "hmm" backwards: it rises
        "cooler": [one(lay([(0, cut("ice1", 560, 640, 1., 150, 8000, 200), 1), (60, cut("ice2", 30, 200, .8, 120, 8000), .7)], 0))],
        "luck": [one(lay([(0, bell(.75), .8), (240, bell(1.), 1)], 0))],  # two notes of the small bell in the till, a fourth apart. Far above "your turn", and nothing of the drawer
    }

def bell(rate):
    x = cut("till", 2250, 420, rate, 900, 7000, 120)
    return x * np.exp(-np.arange(len(x)) / s(110))

def encode(a):
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-ar", "32000", "-c:a", "libmp3lame", "-b:a", "56k", "-id3v2_version", "0", "-f", "mp3", "-"], input=a.astype(np.float32).tobytes(), capture_output=True, check=True)
    return base64.b64encode(r.stdout).decode()

if __name__ == "__main__":
    K = make()
    out = pathlib.Path(args[1]) if len(args) > 1 else pathlib.Path(__file__).parents[2] / "poker/static/moodclips.js"
    for k, v in K.items(): assert all(np.isfinite(a).all() and np.abs(a).max() < 1 for a in v), k
    out.write_text("export const CLIPS=" + json.dumps({k: [encode(a) for a in v] for k, v in K.items()}, separators=(",", ":")) + ";\n")
    if len(args) > 2:
        for k, v in K.items():
            for i, a in enumerate(v): subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", f"{args[2]}/{k}-{i + 1}.wav"], input=a.astype(np.float32).tobytes(), check=True)
    print({k: [len(a) * 1000 // SR for a in v] for k, v in K.items()}, out.stat().st_size // 1024, "KB")
