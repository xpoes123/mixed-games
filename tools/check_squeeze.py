"""Peeling in baccarat on real pages, against a real server in this process: one page has the player's side, the other the banker's. What lies on what, that both see the same bend, that no result
is there before the last card, the key, a plain turn without movement, that nobody has to do anything, and how long a round takes.
  python tools/check_squeeze.py [--out DIR] [--size NAME,..] [--n PLAYERS] [--how drag|key|calm|wait]     Then LOOK at the pictures."""
import argparse
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT), str(ROOT / "tests"), *map(str, ROOT.glob(".venv/lib/python3*/site-packages"))]
from check_peel import strip  # noqa: E402
from check_table import MORE, SIZES, sync_playwright  # noqa: E402
import test_server_helpers as helpers  # noqa: E402
from poker import house  # noqa: E402
from poker.table import Clock  # noqa: E402

SHOW = """()=>{const q=s=>document.querySelector('#table '+s),r=e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom]},c=q('.peel'),bad=[];if(!c||c.hidden)return null;
  const a=r(c);for(const e of document.querySelectorAll('#table .stage>.card, #table .plate, #table .total span, #table .chips .amt, #table .chips .on span, #table .bends, #table .dealer')){if(getComputedStyle(e).visibility=='hidden'||!e.offsetWidth)continue;const b=r(e),w=Math.min(a[2],b[2])-Math.max(a[0],b[0]),h=Math.min(a[3],b[3])-Math.max(a[1],b[1]);if(w>3&&h>3)bad.push((e.className||e.parentNode.className)+' '+Math.round(w)+'x'+Math.round(h))}
  if(a[0]<0||a[2]>innerWidth||a[1]<0||a[3]>innerHeight)bad.push('off the page');const f=q('.peel .flap');return {at:a,lap:bad,mine:c.classList.contains('mine'),bent:f.style.visibility=='visible',poly:f.style.clipPath,words:q('.bends').textContent,says:c.getAttribute('aria-label')}}"""
UP = "()=>document.querySelectorAll('#table .stage>.card.up').length"
READY = "(n)=>{const c=document.querySelector('#table .peel');return c&&!c.hidden&&document.querySelectorAll('#table .stage>.card.up').length===n}"


def go(size, n, out, how, deck):
    bad, tag, real = [], f"{size}-{n}-{how}", house._new_deck

    def rig(game):
        d = real(game)
        first = deck.split()
        d["cards"] = first + [c for c in d["cards"] if c not in first]
        d["order"] = list(range(len(d["cards"])))
        return d

    house._new_deck = rig
    try:
        with tempfile.TemporaryDirectory() as tmp, helpers.site(Path(tmp) / "p.db", clock=Clock(squeeze=5 if how == "wait" else 25, choose=90, bets=90, between_hands=20), limits=helpers.FREE) as s, sync_playwright() as pw:
            ps = helpers.table(s, n, games=["nlhe"], choice="hand", house=True, side_bets=True, peel="big")
            ps[0].do("start")
            bank = helpers.wait_for(lambda: next((p for p in ps if (p.state["choosing"] or {}).get("yours")), None))
            room, rest = s.room(ps[0].code), [p for p in ps if p is not bank]
            object.__setattr__(s.server.config, "origin", s.url); s.server.cookie = "id"  # from here on a browser may come over plain http
            b = pw.chromium.launch(); w, h = {**SIZES, **MORE, "plain-laptop": (1366, 768)}[size]; pages = []
            for p in rest[:2]:
                c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, has_touch=w < 900, is_mobile=w < 500, reduced_motion="reduce" if how == "calm" else "no-preference")
                c.add_cookies([{"name": "id", "value": p.cookie, "url": s.url}])
                g = c.new_page(); g.errs = []; g.on("pageerror", lambda e, g=g: g.errs.append(str(e)[:200])); g.on("console", lambda m, g=g: m.type == "error" and g.errs.append(m.text[:200]))
                g.goto(f"{s.url}/t/{p.code}"); g.wait_for_selector("#table .seat .plate"); pages.append(g)
            bank.do("house_open", game="baccarat", max_bet=100, sides=True)
            id_ = helpers.wait_for(lambda: room.table.round_now and room.table.hand_id)
            bets = [(100, "player", {"player_pair": 10}), (90, "banker", None), (40, "banker", None), (20, "tie", None), (30, "player", None)][: n - 1]
            for p, (amount, spot, side) in zip(rest, bets):
                p.do("house_bet", hand=id_, amount=amount, spot=spot, **({"sides": side} if side else {}))
            t0, shots = time.time(), []
            def need(ok, what): ok or bad.append(what)
            def shot(): shots.append([g.screenshot() for g in pages])
            third = len(deck.split()) > 4
            for turn, opened in enumerate((1, 3, 4)[: 3 if third else 2]):
                for g in pages: g.wait_for_function(READY, arg=opened, timeout=15000)
                me, friend = pages if "Player" in pages[0].evaluate(SHOW)["says"] else pages[::-1]  # the first page has the player's side
                me.wait_for_timeout(400)
                a, f = me.evaluate(SHOW), friend.evaluate(SHOW)
                need(a["mine"] and not f["mine"], "the wrong one peels")
                bad.extend(f"turn {turn}: lies on {x}" for x in {*a["lap"], *f["lap"]})
                print("   ", a["words"], "|", f["words"], "|", f["says"], flush=True)
                shot()
                for g in pages:
                    need(not re.search(r"wins|win \d|lose|Tie at", g.inner_text("#table")), "a result before the last card")
                    need(g.evaluate("scrollY") == 0, "the page has scrolled")
                if how == "wait":
                    me.wait_for_function("()=>document.querySelector('#table .peel').hidden", timeout=15000)
                    continue
                x0, y0, x1, y1 = a["at"]; cx, h_, m = (x0 + x1) / 2, y1 - y0, me.mouse
                if how == "calm":
                    m.click(cx, (y0 + y1) / 2)
                elif how == "key":
                    me.keyboard.down("z"); me.wait_for_timeout(700); shot(); me.wait_for_timeout(4500); me.keyboard.up("z")
                else:
                    m.move(cx + 10, y1 - 4); m.down()
                    for k, up in enumerate((.2, .5, 1.1, 1.5)):  # it stays with the hand until nearly all of it lies open
                        m.move(cx + 10 + 6 * k, y1 - 4 - up * h_, steps=8); me.wait_for_timeout(500); shot()
                        one, two = me.evaluate(SHOW), friend.evaluate(SHOW)
                    if not one or not two: shot(); strip(b, shots, f"{out}/{tag}.png", w, h); raise RuntimeError(f"gone: {one} {two} turn {room.table.hand and room.table.hand.turned}")
                    need(one["bent"] and two["bent"], "the friend does not see it bend")
                    P = [[float(v) for v in re.findall(r"-?[\d.]+", q["poly"])] for q in (one, two)]; need(len(P[0]) == len(P[1]) and all(abs(i - j) < 4 for i, j in zip(*P)), f"two different bends {P}")
                    m.up(); me.wait_for_timeout(400); m.move(cx, (y0 + y1) / 2); m.down(); m.up()
                me.wait_for_timeout(450); shot()
            for g in pages: g.wait_for_function("()=>/win|lose|comes back/.test(document.querySelector('#table .msg').textContent)", timeout=15000)
            print(f"    {time.time() - t0:.1f} s from the last bet to the result", flush=True)
            shot(); pages[0].wait_for_timeout(900); shot()
            for g in pages:
                need(g.evaluate(UP) == len(room.table.house_last["sides"]["player"]) + len(room.table.house_last["sides"]["banker"]), "not every card lies open")
                need(g.evaluate("[...document.querySelectorAll('#table .stage>.card')].every(c=>getComputedStyle(c).visibility=='visible')"), "a card is missing")
                need(g.evaluate("()=>{const w=[...document.querySelectorAll('#table .stage>.card')].map(c=>Math.round(c.getBoundingClientRect().width));return Math.max(...w)-Math.min(...w)<3}"), "a card has not come back to its size")
                bad.extend("page error: " + e for e in g.errs)
            strip(b, shots, f"{out}/{tag}.png", w, h); b.close()
    finally:
        house._new_deck = real
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="out"); a.add_argument("--size", default="low-phone,iphone,sideways,plain-laptop"); a.add_argument("--n", default="4,6"); a.add_argument("--how", default="drag")
    a.add_argument("--deck", default="Kh Kc 2h 2c 8d 8c", help="as they are dealt: player, banker, player, banker, thirds"); a = a.parse_args(); Path(a.out).mkdir(parents=True, exist_ok=True); total = 0
    for how in a.how.split(","):
        for size in a.size.split(","):
            for n in map(int, a.n.split(",")):
                print(size, n, how, flush=True)
                try: bad = go(size, n, a.out, how, a.deck)
                except Exception as e: import traceback; bad = [f"{type(e).__name__}: {e} line {traceback.extract_tb(e.__traceback__)[1].lineno}"[:600]]  # noqa: BLE001
                total += len(bad); print("  ok" if not bad else "", *dict.fromkeys(bad), sep="\n  ", flush=True)
    print(total, "problems"); sys.exit(total > 0)
