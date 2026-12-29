"""Pictures of the players on the real page: at the seats in crowded moments, choosing one, cutting a photo, and taking it away. Five sizes.
  ~/code/games/games/venv/bin/python tools/check_picture.py [--only SIZE] [--out DIR] [--quick]   Pictures in ~/data/mixed-games/shots/emotes/v2"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from check_emotes import FIVE, moments
from check_table import Browser, Sim, Two, sync_playwright
from poker.photo import clean
from poker.table import Face, Refused
from typing import get_args

FACES = list(get_args(Face))
# A picture that is seen lies on nothing, and nothing on it, but the edge of its own plate.
SEEN = """()=>{const st=document.querySelector('.stage'),R=e=>e.getBoundingClientRect(),out=[];
  const T=[...st.querySelectorAll('.card,.chips:not(.ghost)>*,.dealer:not(.off),.side,.drew,.pot:not(.off) span'),...document.querySelectorAll('.later button,.made,.bar button,.pills button')].filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility=='visible').map(e=>[(e.className.baseVal??e.className)+' '+e.textContent.slice(0,20),R(e)]);
  const P=[...st.querySelectorAll('.seat:not(.empty) .plate')].map(e=>R(e));
  for(const m of st.querySelectorAll('.pics .pic:not([hidden])')){const r=R(m),k=r.width*.12,on=!m.classList.contains('off');if(!on){out.push({on});continue}
    const hit=T.filter(([,t])=>t.width&&Math.min(r.right-k,t.right)-Math.max(r.left+k,t.left)>1&&Math.min(r.bottom-k,t.bottom)-Math.max(r.top+k,t.top)>1).map(x=>x[0]),under=Math.max(0,...P.map(p=>Math.max(0,Math.min(r.right,p.right)-Math.max(r.left,p.left))*Math.max(0,Math.min(r.bottom,p.bottom)-Math.max(r.top,p.top))))/r.width/r.height;
    out.push({on,size:Math.round(r.width),hit,under,off:r.left<-1||r.right>innerWidth+1})}
  return out}"""


class Page(Browser):
    def _file(self, route):
        path, sim = route.request.url.split("table.test", 1)[-1], self.sim
        if "/picture" not in path or path.startswith("/static"): return super()._file(route)
        try:
            if route.request.method == "POST":
                self.bodies.append(route.request.post_data_buffer)
                ref = sim.t.set_photo(sim.ids[0], clean(self.bodies[-1]), "again=1" in path)
                route.fulfill(json={"picture": ref}); self.push(); return
            self.fetched.append(path); photo = sim.t.photo(path.rsplit("/", 1)[1])
            return route.fulfill(body=photo, headers={"content-type": "image/jpeg"}) if photo else route.fulfill(status=404, json={"error": "not_found"})
        except (ValueError, Refused) as e:
            route.fulfill(status=400, json={"error": "invalid" if isinstance(e, ValueError) else e.code})


def check(pw, size, out, games, photo):
    Page.bodies, Page.fetched = [], []
    p = Page(pw, size, mobile=int(size.split("x")[0]) < 900); g, ev, bad, sizes, seen = p.g, p.g.evaluate, set(), [], [0, 0]
    shot = lambda k: g.screenshot(path=f"{out}/{size}-pic-{k}.png")
    small = clean(photo[1])
    for game in games:
        for what, s in moments(game):
            for i, who in enumerate(s.ids): s.t.set_photo(who, small, False) if i in (0, 3) else s.t.command(who, {"type": "picture", "face": FACES[(i * 2 + len(sizes)) % 12]}, s.now)
            p.sim = s; p.still(s.view()); g.wait_for_timeout(700); tag = f"{size} {game} {what}"
            for x in ev(SEEN):
                seen[x["on"]] += 1
                if not x["on"]: continue
                sizes.append(x["size"])
                if x["hit"] or x["under"] > .2 or x["off"]: bad.add(f"{tag}: a picture on {x}")
            shot(f"{str.__str__(game)}{'-double' if isinstance(game, Two) else ''}-{what}")
    if len(p.fetched) != len(set(p.fetched)): bad.add(f"{size}: a photo was fetched twice")
    print(f"{size}: {seen[1]} seen, {seen[0]} give way, {min(sizes, default=0)} to {max(sizes, default=0)} px")

    if seen[1] < seen[0]: bad.add(f"{size}: more than half of the pictures give way")
    s = p.sim = Sim(6, game="nlhe"); s.version = 100_000; t = s.t; boot = lambda b: p.still({**s.view(), "boot": b})
    for i in (1, 2, 4): t.command(s.ids[i], {"type": "picture", "face": FACES[i]}, s.now)
    boot("a"); mine = lambda: t.pictures.get(s.ids[0]); soon = lambda f: any(f() or g.wait_for_timeout(100) for _ in range(60)); shut = lambda: not ev("!!document.querySelector('dialog[open]')"); g.wait_for_timeout(300)
    g.keyboard.press("q"); g.wait_for_timeout(200); shot("bar"); g.get_by_label("Your picture").first.click(); g.wait_for_timeout(400); shot("choose")
    g.get_by_label("Owl", exact=True).click(); soon(lambda: mine() == "owl" and not ev("!!document.querySelector('dialog[open]')"))
    if mine() != "owl" or ev("!!document.querySelector('dialog[open]')"): bad.add(f"{size}: a face is not taken")
    p.setting(part="You"); own = g.locator("#set-you button.go", has_text="Your picture"); own.scroll_into_view_if_needed(); shot("settings"); own.click(); g.wait_for_timeout(300)
    g.locator("dialog input[type=file]").first.set_input_files(photo[0]); g.locator("dialog .picking > canvas").wait_for(); g.wait_for_timeout(200)
    b = g.locator("dialog .picking > canvas").bounding_box(); x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    was = ev("document.querySelector('dialog .picking > canvas').toDataURL()"); g.mouse.move(x, y); g.mouse.down(); g.mouse.move(x - 60, y + 20, steps=4); g.mouse.up(); g.mouse.wheel(0, -300); g.wait_for_timeout(200)
    if ev("document.querySelector('dialog .picking > canvas').toDataURL()") == was: bad.add(f"{size}: dragging and zooming do nothing")
    r = ev("(()=>{const d=document.querySelector('dialog:has(.picking)'),r=d.getBoundingClientRect(),u=[...d.querySelectorAll('button')].filter(b=>b.checkVisibility()&&b.textContent=='Use it')[0].getBoundingClientRect();return[r.left>=0,r.right<=innerWidth,u.bottom<=innerHeight,d.scrollWidth<=d.clientWidth+1]})()")
    if not all(r): bad.add(f"{size}: cutting does not fit {r}")
    shot("cut"); g.get_by_role("button", name="Use it").click(); soon(lambda: mine() not in (None, "owl") and p.bodies and shut())
    if not mine() or mine() == "owl" or not p.bodies or b"Exif" in p.bodies[-1] or b"Canon" in p.bodies[-1]: bad.add(f"{size}: the photo did not arrive, or with more than its pixels")
    else: print(f"{size}: photo of {len(p.bodies[-1])} bytes")
    g.keyboard.press("Escape"); g.wait_for_timeout(400); g.keyboard.press("p") if not ev("!!document.querySelector('#view-players:not([hidden])')?.checkVisibility()") else None
    g.wait_for_timeout(500); shot("players"); n = len(p.bodies)
    # a restart: the server has no photos any more, and this page sends its own again. After the host's no it does not
    boot("a"); t.photos.clear(); t.pictures.pop(s.ids[0]); boot("b"); soon(lambda: len(p.bodies) > n and mine())
    if len(p.bodies) != n + 1 or not mine(): bad.add(f"{size}: not sent again after a restart")
    boot("b"); t.command(t.host, {"type": "unpicture", "person": s.ids[0]}, s.now); boot("b"); g.wait_for_timeout(200); boot("c"); g.wait_for_timeout(500)
    if len(p.bodies) != n + 1 or mine(): bad.add(f"{size}: came back after it was taken away")
    if ev("getComputedStyle(document.querySelectorAll('.pics .pic')[0]).display") != "none": bad.add(f"{size}: taken away and still there")
    g.keyboard.press("Escape"); g.wait_for_timeout(300); g.keyboard.press("Escape"); g.keyboard.press("q"); g.wait_for_timeout(200); g.get_by_label("Your picture").first.click(); g.wait_for_timeout(500); shot("again")
    g.get_by_role("button", name="Use your last photo").click(); soon(lambda: mine() and shut())
    if not mine(): bad.add(f"{size}: the last photo is not offered")
    g.keyboard.press("q"); g.wait_for_timeout(200); g.get_by_label("Your picture").first.click(); g.wait_for_timeout(300); g.get_by_role("button", name="No picture").click(); soon(lambda: not mine() and shut())
    if mine(): bad.add(f"{size}: No picture")
    t.throws = False; p.push(); g.wait_for_timeout(300)
    if ev("document.querySelectorAll('.pics .pic:not([hidden])').length"): bad.add(f"{size}: off for the table and still there")
    bad.update(p.errs); p.b.close()
    return sorted(bad)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--only"); ap.add_argument("--quick", action="store_true"); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/emotes/v2")); a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True); all_bad = []
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        big, tiny = f"{d}/big.jpg", f"{d}/tiny.jpg"
        make = lambda size, to: subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"mandelbrot=s={size}:start_scale=.02", "-frames:v", "1", "-metadata", "comment=Canon", to], check=True)
        make("1600x1200", big); make("96x96", tiny)
        raw = Path(big).read_bytes(); Path(big).write_bytes(raw[:2] + b"\xff\xe1\x00\x16Exif\0\0Canon 42N 71W\0" + raw[2:])
        for size in FIVE:
            if a.only in (None, size):
                bad = check(pw, size, a.out, ["nlhe", "tictac"] if a.quick else ["nlhe", "plo6", "tictac", "tictacbacc", "tesseract", Two("drawmaha"), "auction"], (big, Path(tiny).read_bytes())); all_bad += bad
                print(size, f"{len(bad)} problems", *bad, sep="\n  ", flush=True)
    sys.exit(bool(all_bad))
