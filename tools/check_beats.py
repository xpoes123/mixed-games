"""Do the sounds of the emotes fall on their movement? The loudest moments of each clip, against the widest of the part that makes it, both on the clock of the emote.

  nogpu.sh python tools/check_beats.py [--static DIR]   (nothing but static files is needed; ends with 1 if one is more than 40 ms off)

At a real table, on a slow phone and after a slow start, tools/check_emotes.py looks at how late a sound began."""
import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

# the part, what of it, and whether each time it gets there counts or only the first. y: 2D matrix d, x: a, up/down: how far it is moved, seen: opacity
WHAT = {"laugh": ("jaw", "tall", "all"), "cry": ("wail", "tall", "all"), "tilt": ("puffL[data-i='1']", "seen", "first"), "sweat": ("gulp", "flat", "first"), "think": ("brow", "up", "first"), "nh": ("hat", "fast", "first"),
        "wow": ("drop", "tall", "first"), "clown": ("honk", "flat", "all"), "sleep": ("bubble", "tall", "first"), "rich": ("shades", "down", "first"), "bye": ("off", "left", "first"), "beg": ("plead", "flat", "all"),
        "sus": ("glass", "tall", "first"), "cooler": ("ice", "down", "first"), "luck": ("leaf", "tall", "all")}
JS = """async (WHAT) => {
  const {EMOTES, TIME, drawEmote, play} = await import('/moods.js'), {CLIPS} = await import('/moodclips.js'), ac = new OfflineAudioContext(1, 48000, 48000), out = {};
  for (const [id, [part, how, often]] of Object.entries(WHAT)) {
    const [stay, begins] = TIME[id], sounds = [];
    for (const clip of CLIPS[id]) {
      const x = (await ac.decodeAudioData(Uint8Array.from(atob(clip), c => c.charCodeAt(0)).buffer)).getChannelData(0), from = x.findIndex(v => Math.abs(v) > .002), e = [];
      for (let ms = 0; from + ms * 48 < x.length; ms++) { let n = 0; for (let i = from + ms * 48 - 480; i < from + ms * 48 + 480; i++) n += (x[i] || 0) ** 2; e.push(Math.sqrt(n / 960)); }
      const most = Math.max(...e), peaks = e.flatMap((v, i) => v > most * (often === 'all' ? .3 : .9) && v === Math.max(...e.slice(Math.max(0, i - 60), i + 61)) ? [begins + i] : []);
      sounds.push({peaks: how === 'left' ? [begins] : peaks, end: begins + e.findLastIndex(v => v > most * .1)});
    }
    const d = document.createElement('div'); d.innerHTML = drawEmote(id); document.body.append(d); play(d.firstChild);
    const all = d.getAnimations({subtree: true}); all.forEach(a => a.pause());
    const node = d.querySelector(`[data-m=${part}`.replace(/^(\\[data-m=\\w+)(.*)$/, '$1]$2')), v = [], last = Math.max(...all.map(a => a.effect.getComputedTiming().endTime));
    let was = null;
    for (let t = 0; t <= stay; t += 2) {
      all.forEach(a => a.currentTime = t);
      const c = getComputedStyle(node), m = new DOMMatrix(c.transform);
      v.push({tall: m.d, flat: -m.d, up: -m.f, down: m.f, left: -m.e, seen: +c.opacity, fast: was ? Math.hypot(m.e - was.e, m.f - was.f) : 0}[how]); was = m;
    }
    const most = Math.max(...v), least = Math.min(...v), near = most - (most - least) * .02, times = [];
    v.forEach((x, i) => { if (x >= near && !(v[i - 1] >= near) && v[Math.max(0, i - 40)] < near) times.push(i * 2); });
    d.remove(); out[id] = {part, times: often === 'all' ? times : times.slice(0, 1), sounds, last: Math.min(last, stay), stay};
  }
  return out;
}"""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--static", default=str(Path(__file__).parent.parent / "poker/static")); a = ap.parse_args()
    quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *_: None, "extensions_map": {".js": "text/javascript", "": "text/html"}})
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=a.static)); threading.Thread(target=web.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch(); g = b.new_page(); g.route("**/blank", lambda r: r.fulfill(body="<!doctype html><body>", content_type="text/html")); g.goto(f"http://127.0.0.1:{web.server_port}/blank")
        got = g.evaluate(JS, WHAT); b.close()
    web.shutdown(); worst = 0
    for id, r in got.items():
        for n, s in enumerate(r["sounds"]):
            off = [min((p - t for p in s["peaks"]), key=abs) for t in r["times"]]
            off = [o for o in off if len(off) < 3 or abs(o) < 90] or off  # of many beats the last may be too quiet to count
            worst = max([worst, *map(abs, off)]); print(f"{id}{n + 1 if len(r['sounds']) > 1 else '':<2} {r['part'].split('[')[0]:8} at {r['times']}  sound off by {off} ms;  sound ends {s['end']}, movement {round(r['last'])}, gone {r['stay']}")
    print("worst", worst, "ms"); return int(worst > 40)


if __name__ == "__main__":
    sys.exit(main())
