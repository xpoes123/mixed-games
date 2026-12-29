"""The river peel on real pages, against a real server in this process: one page peels, a friend's looks on. What stands where, that both see the same bend, that no result is there before
the card has turned, the button, the key, a plain turn without movement. Strips of the motion, side by side.
  python tools/check_peel.py [--out DIR] [--size NAME,..] [--game NAME] [--n PLAYERS] [--look FACE]     Then LOOK at the pictures."""
import argparse
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT), str(ROOT / "tests"), *map(str, ROOT.glob(".venv/lib/python3*/site-packages"))]
from check_table import MORE, SIZES, sync_playwright  # noqa: E402
import poker.peel as rules  # noqa: E402
import test_server_helpers as helpers  # noqa: E402
from test_peel import to_the_river  # noqa: E402
from poker.table import Clock  # noqa: E402

SHOW = """()=>{const q=s=>document.querySelector('#table '+s),r=e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom]},c=q('.peel'),bad=[];if(!c||c.hidden)return null;
  const a=r(c);for(const e of document.querySelectorAll('#table .card, #table .plate')){const b=r(e),w=Math.min(a[2],b[2])-Math.max(a[0],b[0]),h=Math.min(a[3],b[3])-Math.max(a[1],b[1]);if(w>3&&h>3)bad.push(e.className+' '+Math.round(w)+'x'+Math.round(h))}
  if(a[0]<0||a[2]>innerWidth)bad.push('off the page');const f=q('.peel .flap');return {at:a,lap:bad,bent:f.style.visibility=='visible',poly:f.style.clipPath,words:q('.bends').textContent}}"""


def go(size, game, n, out, look, calm=False, key=False):
    bad, tag = [], f"{size}-{game}-{n}{'-calm' if calm else ''}{'-key' if key else ''}"
    keep, rules.worth_it = rules.worth_it, lambda *a: True
    try:
        with tempfile.TemporaryDirectory() as tmp, helpers.site(Path(tmp) / "p.db", clock=Clock(peel=40 if not calm else 8), limits=helpers.FREE) as s, sync_playwright() as pw:
            ps = helpers.table(s, n, games=[game], peel="any"); hand = to_the_river(ps); room = s.room(ps[0].code); river = room.table.hand.next_card()["card"]
            room.table.deadline += 60; s.uvicorn.servers[0].get_loop().call_soon_threadsafe(s.server._set_timer, room)  # the offer stands while two browsers start
            for p in ps: p.do("chat", text="hm")
            object.__setattr__(s.server.config, "origin", s.url); s.server.cookie = "id"  # from here on a browser may come over plain http
            b = pw.chromium.launch(); w, h = {**SIZES, **MORE}[size]; pages = []
            for p in ps[:2]:
                c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, has_touch=w < 900, is_mobile=w < 500, reduced_motion="reduce" if calm else "no-preference")
                c.add_init_script(f"if(!localStorage.getItem('poker-table'))localStorage.setItem('poker-table',JSON.stringify({{face:'{look}'}}))")
                c.add_cookies([{"name": "id", "value": p.cookie, "url": s.url}])
                g = c.new_page(); g.errs = []; g.on("pageerror", lambda e, g=g: g.errs.append(str(e)[:200])); g.on("console", lambda m, g=g: m.type == "error" and g.errs.append(m.text[:200]))
                g.goto(f"{s.url}/t/{p.code}"); pages.append(g)
                try: g.wait_for_function("()=>document.querySelector('#table .stage .card.up')", timeout=20000)
                except Exception:
                    g.screenshot(path=f"{out}/{tag}-failed.png"); raise RuntimeError(f"no table: {g.errs[:4]}, hand {room.table.hand and room.table.hand.waiting}, online {len(room.table.online)}") from None
            me, friend = pages; shots = []
            def need(ok, what): ok or bad.append(what)
            def shot(): shots.append([g.screenshot() for g in pages])
            for g in pages: g.wait_for_timeout(900)
            need(me.is_visible(".peelit") and friend.is_visible(".peelit"), "no button for who is in"); shot()
            me.keyboard.press("z") if key else me.click(".peelit"); me.wait_for_timeout(700)
            a, f = me.evaluate(SHOW), friend.evaluate(SHOW); need(a and f, "the card is not there")
            if not a or not f: raise RuntimeError("; ".join(bad + me.errs + friend.errs))
            bad.extend(f"lies on {x}" for x in a["lap"] + f["lap"]); shot()
            x0, y0, x1, y1 = a["at"]; cx, h_ = (x0 + x1) / 2, y1 - y0
            if key and not calm:
                me.keyboard.down("z"); me.wait_for_timeout(700); shot(); me.keyboard.up("z"); me.wait_for_timeout(500); shot(); me.keyboard.down("z"); me.wait_for_timeout(5000); me.keyboard.up("z")
            elif calm:
                need(not me.evaluate(SHOW)["bent"], "bends without movement"); me.mouse.click(cx, (y0 + y1) / 2)
            else:
                m = me.mouse; m.move(cx + 10, y1 - 4); m.down()
                for k, up in enumerate((.16, .34, .52, .8)):
                    m.move(cx + 10 + 6 * k, y1 - 4 - up * h_, steps=8); me.wait_for_timeout(420); shot()
                one, two = me.evaluate(SHOW), friend.evaluate(SHOW); need(one["bent"] and two["bent"], "the friend does not see it bend")
                P = [[float(v) for v in re.findall(r"-?[\d.]+", q["poly"])] for q in (one, two)]; need(len(P[0]) == len(P[1]) and all(abs(i - j) < 4 for i, j in zip(*P)), f"two different bends {P}")
                need(me.evaluate("scrollY") == 0, "the page has scrolled"); m.up(); me.wait_for_timeout(700); shot()
                m.move(x0 + 6, y0 + 6); m.down(); m.move(x0 + .3 * (x1 - x0), y0 + .35 * h_, steps=10); me.wait_for_timeout(450); shot(); m.up(); me.wait_for_timeout(300)
                need(room.table.hand is not None, "over before it was turned")
                for g in pages: need(river not in g.evaluate("[...document.querySelectorAll('#table .card')].map(c=>c.code).join()"), "the card is on the board already"); need("win" not in g.inner_text(".msg").lower(), "a result before it has turned")
                m.move(cx, (y0 + y1) / 2); m.down(); m.up()
            for wait in (250, 350, 500, 700, 1500):
                me.wait_for_timeout(wait); shot()
            need(me.evaluate("document.querySelectorAll('#table .peel[hidden]').length") == 1, "the big card is still there"); need(room.table.hand is None or room.table.hand_id != hand, "the hand goes on")
            for g in pages: bad.extend("page error: " + e for e in g.errs)
            strip(b, shots, f"{out}/{tag}.png", w, h); b.close()
    finally:
        rules.worth_it = keep
    return bad


def strip(b, shots, path, w, h):
    import base64
    g = b.new_page()
    k = 300 if w < 500 else 480
    rows = "".join("<div>" + "".join(f"<img width={k} src='data:image/png;base64,{base64.b64encode(s[i]).decode()}'>" for s in shots) + "</div>" for i in (0, 1))
    g.set_viewport_size({"width": (k + 6) * len(shots), "height": 200}); g.set_content(f"<body style='margin:0;background:#444;white-space:nowrap'>{rows}"); g.screenshot(path=path, full_page=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="out"); a.add_argument("--size", default="iphone,wide,low-phone,sideways,portrait"); a.add_argument("--game", default="nlhe,plo"); a.add_argument("--n", default="2,6"); a.add_argument("--look", default="modern")
    a.add_argument("--quick", action="store_true", help="without the key and the page that does not move"); a = a.parse_args(); Path(a.out).mkdir(parents=True, exist_ok=True); total = 0
    jobs = [(size, game, int(n), False, False) for size in a.size.split(",") for game in a.game.split(",") for n in a.n.split(",")] + ([] if a.quick else [("iphone", "nlhe", 3, True, False), ("wide", "nlhe", 3, False, True)])
    for size, game, n, calm, key in jobs:
        try: bad = go(size, game, n, a.out, a.look, calm, key)
        except Exception as e: bad = [f"{type(e).__name__}: {e}"[:600]]  # noqa: BLE001
        total += len(bad); print(size, game, n, "calm" * calm, "key" * key, "ok" if not bad else "", *bad, sep="\n  " if bad else " ", flush=True)
    print(total, "problems"); sys.exit(total > 0)
