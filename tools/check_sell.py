"""Selling a look at a card, on a real server with five pages: the box, the notice to the others and who may pay, by touch on a phone and by key on a laptop, in the hand and after folding,
taken back, two who pay at once, a second offer, and by holding a card down where a tap marks it. Every message to the others is searched for the card before it is paid for.
Then showing one for nothing during the hand (free): the two presses, a double tap and a flick that must show nothing, by key, beside an open offer, after folding, and what the others see.
  ~/code/games/games/venv/bin/python tools/check_sell.py [--only sell|free] [--port N] [--out DIR]"""
import argparse, json, os, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from check_sweat import ROOT, STAKES, Page, wait
from ports import free_port

SIZES = [("Maya", 390, 664), ("Leo", 1366, 768), ("Sam", 360, 560), ("Priya", 740, 360), ("Bartholomew Longfell", 820, 1100)]
IN = "s=>{const e=document.querySelector(s);if(!e)return false;const r=e.getBoundingClientRect();return r.width>0&&r.left>=-1&&r.top>=-1&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1&&[...e.querySelectorAll('button,p')].every(b=>b.scrollWidth<=b.clientWidth+1&&b.scrollHeight<=b.clientHeight+1)}"
# What the notice lies on: nobody's cards, plates, bets, the board or a button.
OVER = """()=>{const n=document.querySelector('.notice');if(!n)return['no notice'];const parts=(n.id.startsWith('n-sell')?[n]:[...n.children]).map(e=>e.getBoundingClientRect()),hit=[];
  for(const e of document.querySelectorAll('#table .plate,#table .card,#table .pills button:not([hidden]),#table .bar button,#table .chips'))if(e.offsetParent!==null&&getComputedStyle(e).visibility!='hidden'){const r=e.getBoundingClientRect();if(r.width&&parts.some(p=>Math.min(p.right,r.right)-Math.max(p.left,r.left)>2&&Math.min(p.bottom,r.bottom)-Math.max(p.top,r.top)>2))hit.push(e.className)}return hit}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=free_port()); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/check-sell"))
    ap.add_argument("--only", choices=["sell", "free"]); o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True)
    base, bad = f"http://127.0.0.1:{o.port}", []
    def need(ok, what):
        if not ok and what not in bad: bad.append(what)
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_PORT": str(o.port), "POKER_ORIGIN": base, "POKER_DB": f"{d}/p.db"}
        server = subprocess.Popen([str(ROOT / ".venv/bin/python"), "-m", "poker.server"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try: urllib.request.urlopen(base + "/"); break
                except OSError: time.sleep(.2)
            with sync_playwright() as pw:
                for part in [o.only] if o.only else ["sell", "free"]:
                    b = pw.chromium.launch()
                    try: play(b, base, o, need, part)
                    finally: b.close()
        finally:
            server.send_signal(signal.SIGTERM); server.wait(10)
    for x in bad: print("FAIL " + x)
    print(f"{len(bad)} problems, pictures in {o.out}"); sys.exit(bool(bad))


def play(b, base, o, need, part):
    pages = [Page(b, base, *x) for x in SIZES]; host = pages[0]
    code = host.post("/api/tables", {"title": "Friday", "name": host.name, "stack": 1000, "pin": "135790", "stakes": STAKES, "games": ["nlhe", "drawmaha", "pass49"], "rotate_every": 1, "run_twice": "off", "act_seconds": None})["code"]
    for p in pages[1:]: p.post(f"/api/t/{code}/request", {"name": p.name, "stack": 1000})
    host.g.goto(f"{base}/t/{code}"); wait([host], lambda p: len(p.s["requests"]) == len(pages) - 1)
    # One socket for all commands of a page: the server refuses somebody who connects all the time.
    send = lambda p, **m: p.g.evaluate("""async([code,m])=>{const w=window.said??=new WebSocket(location.origin.replace('http','ws')+'/api/t/'+code+'/ws');if(w.readyState==0)await new Promise((ok,no)=>{w.onopen=ok;w.onerror=()=>no(new Error('no socket'))});
      const id=window.saidLast=(window.saidLast||0)+1;return new Promise(ok=>{const on=e=>{const d=JSON.parse(e.data);if(d.re==id){w.removeEventListener('message',on);ok(d.error||'ok')}};w.addEventListener('message',on);w.send(JSON.stringify({id,key:crypto.randomUUID(),...m}))})}""", [code, m])
    for r in host.s["requests"]: send(host, type="approve", request=r["id"])
    for p in pages[1:]: p.g.goto(f"{base}/t/{code}")
    everybody = lambda ok: wait(pages, ok)
    everybody(lambda p: len(p.s["people"]) == len(pages) and all(x["connected"] for x in p.s["people"]))
    send(host, type="start")
    def fresh(old):
        everybody(lambda p: p.s["hand"] and not p.s["hand"]["done"] and p.s["hand"]["hand"] != old); host.g.wait_for_timeout(4500)
        return host.s["hand"]["hand"], host.s["hand"]["game"]
    def actor():
        turn = max(p.s["hand"]["turn"] for p in pages); everybody(lambda p: p.s["hand"]["turn"] >= turn)
        for _ in range(200):
            if p := next((p for p in pages if "legal" in p.s), None): return p
            if host.s["hand"]["done"]: return None
            host.g.wait_for_timeout(50)
        raise AssertionError(f"it is nobody's turn: {[(p.name, p.s['version'], p.s['timer'], p.s['table']['status'], {k: p.s['hand'][k] for k in ('street', 'to_act', 'done', 'turn')}, p.errs[:1]) for p in pages]}")
    def move(p, kind=None, **f):
        k, turn, hid = p.s["legal"], p.s["hand"]["turn"], p.s["hand"]["hand"]
        if not kind and k.get("pick"): kind, f = k["pick"]["do"], {"cards": list(range(k["pick"]["count"]))}
        kind = kind or ("draw" if k["draw"] else "check" if k["check"] else "call"); f = f or ({"cards": []} if kind == "draw" else {})
        send(p, type="act", turn_id=p.s["turn_id"], action=kind, **f)
        everybody(lambda q: q.s["hand"]["hand"] != hid or q.s["hand"]["done"] or q.s["hand"]["turn"] > turn or "legal" not in p.s)
    own = lambda p: [c["card"] for x in p.s["hand"]["players"] if x["seat"] == p.s["you"]["seat"] for c in x["cards"]]
    def press(p, i, held=0):  # by the part of the card that shows
        L = p.g.evaluate("()=>[...document.querySelectorAll('.card.mine')].map(c=>{const r=c.getBoundingClientRect();return[r.x,r.y,r.width]}).sort((a,b)=>a[0]-b[0])")
        x, y = (L[i][0] + (L[i + 1][0] if i + 1 < len(L) else L[i][0] + L[i][2])) / 2, L[i][1] + 10
        if not held and p.phone: p.g.touchscreen.tap(x, y)
        else: p.g.mouse.move(x, y); p.g.mouse.down(); p.g.wait_for_timeout(held); p.g.mouse.up()
        p.g.wait_for_timeout(400)
    def sell(p, price, random, i=0, held=0, key=False, tag=""):
        if key: p.g.keyboard.press("Shift+K"); p.g.wait_for_timeout(300)
        else: press(p, i, held)
        need(p.g.locator(".paying").count() == 1, f"{p.name}, {tag}: no box")
        if not p.g.locator(".paying").count(): return p.g.screenshot(path=f"{o.out}/{tag}-no-box.png")
        if random and not key: p.g.locator(".paying label", has_text="random").click()
        p.g.fill(".paying .sum input", str(price)); need(p.g.evaluate(IN, ".paying"), f"{p.name}, {tag}: the box or its words are cut off"); p.g.screenshot(path=f"{o.out}/{tag}-box-{p.name[:5]}.png")
        p.tap(p.g.locator(".paying button.white")); everybody(lambda q: any(x["person"] == p.id for x in q.s["sells"])); host.g.wait_for_timeout(500)
        cards = own(p)
        for q in pages:
            q.g.screenshot(path=f"{o.out}/{tag}-notice-{q.name[:5]}.png")
            need(q.g.evaluate(IN, ".notice"), f"{q.name}, {tag}: the notice or its words are cut off"); need(not (L := q.g.evaluate(OVER)), f"{q.name}, {tag}: the notice lies on {sorted(set(L))}")
            words = q.g.inner_text(".notice"); need(("Take it back" in words) if q is p else (f"Pay {price:,}" in words and "sells a look" in words and "shown to all" in words), f"{q.name}, {tag}: {words!r}")
            if q is not p: need(not any(f'"{c}"' in json.dumps([q.s["hand"], q.s["sells"], q.s["shown"]]) for c in cards), f"{q.name}, {tag}: was sent a card before anybody paid")
    def bought(p, tag):
        seat = str(p.s["you"]["seat"]); everybody(lambda q: q.s["shown"].get(seat) and not q.s["sells"]); host.g.wait_for_timeout(1300)
        card = p.s["shown"][seat][-1]["card"]; need(all(q.s["shown"][seat] == p.s["shown"][seat] for q in pages) and card in own(p), f"{tag}: not the same card for everybody")
        for q in pages:
            q.g.screenshot(path=f"{o.out}/{tag}-sold-{q.name[:5]}.png")
            need(card in q.g.evaluate("()=>[...document.querySelectorAll('#table .card.up')].map(c=>c.code)"), f"{q.name}, {tag}: the card is not on the table"); need(not q.g.locator(".notice[id^=n-sell]").count(), f"{q.name}, {tag}: the notice stays")
        return card

    def free(p, i=None, tag="", stop=False):
        """To the second question, and through it unless `stop`. i None: by key, a random one."""
        before = json.dumps(host.s["shown"])
        if i is None: p.g.keyboard.press("Shift+K"); p.g.wait_for_timeout(300)
        else: press(p, i)
        need(p.g.evaluate(IN, ".paying"), f"{p.name}, {tag}: no box, or it is cut off"); p.g.screenshot(path=f"{o.out}/{tag}-box-{p.name[:5]}.png")
        spot = p.g.locator(".paying .free").bounding_box(); p.tap(p.g.locator(".paying .free")); under = p.g.evaluate("([x,y])=>document.elementFromPoint(x,y)?.textContent", [spot["x"] + spot["width"] / 2, spot["y"] + spot["height"] / 2]); need(under == "No", f"{p.name}, {tag}: the second press lies where the first was"); r = p.g.evaluate("()=>{document.querySelector('.paying .white').click();return document.activeElement.textContent}"); p.g.wait_for_timeout(600)
        need(r == "No", f"{p.name}, {tag}: Enter twice would show it"); need(p.g.locator(".paying").count() == 1 and json.dumps(host.s["shown"]) == before, f"{p.name}, {tag}: the second half of a double tap shows it")
        words = p.g.inner_text(".paying"); need("can't take it back" in words and "Show everybody" in words and p.g.evaluate(IN, ".paying"), f"{p.name}, {tag}: {words!r}, or cut off"); p.g.screenshot(path=f"{o.out}/{tag}-sure-{p.name[:5]}.png")
        if stop: p.tap(p.g.locator(".paying .btn", has_text="No")); p.g.wait_for_timeout(200); return need(not p.g.locator(".paying").count() and json.dumps(host.s["shown"]) == before, f"{p.name}, {tag}: No does not stop it")
        seat, was = str(p.s["you"]["seat"]), (host.s["hand"]["turn"], host.s["hand"]["to_act"], host.s["hand"]["pot"], host.s["timer"], [x["stack"] for x in host.s["people"]])
        had = {c["card"] for c in host.s["shown"].get(seat, [])}; p.tap(p.g.locator(".paying .white")); everybody(lambda q: len(q.s["shown"].get(seat, [])) == len(had) + 1); host.g.wait_for_timeout(1300)
        [card] = {c["card"] for c in host.s["shown"][seat]} - had; need(was == (host.s["hand"]["turn"], host.s["hand"]["to_act"], host.s["hand"]["pot"], host.s["timer"], [x["stack"] for x in host.s["people"]]), f"{tag}: the hand has changed")
        need(card in own(p) and not p.g.locator(".paying").count(), f"{p.name}, {tag}: another card, or the box stays")
        for q in pages:
            q.g.screenshot(path=f"{o.out}/{tag}-shown-{q.name[:5]}.png"); need(card in q.g.evaluate("()=>[...document.querySelectorAll('#table .card.up')].map(c=>c.code)"), f"{q.name}, {tag}: the card is not on the table")
            need(f"{p.name} shows everybody a {'random ' if i is None else ''}card" in json.dumps(q.s["log"]), f"{q.name}, {tag}: the log does not say it")
            if q is not p: need(not any(f'"{c}"' in json.dumps([q.s["hand"], q.s["sells"], q.s["shown"]]) for c in own(p) if c != card and c not in had), f"{q.name}, {tag}: was sent another card")
        return card

    if part == "free":
        hid, game = fresh(None); maya, leo, sam, priya, bart = pages
        for q in pages: q.g.screenshot(path=f"{o.out}/free-hint-{q.name[:5]}.png")
        p = next(q for q in (sam, maya) if "legal" not in q.s); free(p, 0, "free-stop", stop=True); want = free(p, 0, "free"); need(p.g.evaluate("()=>[...document.querySelectorAll('.card.mine.told')].map(c=>c.code)") == [want], "your shown card has no mark")
        free(leo, None, "free-key")
        # Your own offer of a random card stands when you show another.
        sell(bart, 6, True, tag="free-beside"); press(bart, 0); need(not bart.g.locator(".paying .sum").count() and bart.g.locator(".paying .free").count() == 1, "beside an open offer: a second price, or nothing to show for free"); bart.g.keyboard.press("Escape")
        free(bart, 1, "free-offer"); need(len(host.s["sells"]) == 1, "the offer of a random card is gone"); bart.tap(bart.g.locator(".notice .btn", has_text="Take it back")); everybody(lambda x: not x.s["sells"])
        # A flick folds, and shows nothing. After it a tap still opens the box.
        while (x := actor()) is not priya: move(x)
        before = json.dumps(host.s["shown"]); x, y = priya.g.evaluate("()=>{const r=document.querySelector('.card.mine').getBoundingClientRect();return[r.x+8,r.y+10]}")
        priya.g.mouse.move(x, y); priya.g.mouse.down(); priya.g.mouse.move(x, y - 60, steps=4); priya.g.mouse.move(x, y - 170, steps=3); priya.g.mouse.up()
        if priya.s["legal"]["check"]: move(priya, "fold")
        everybody(lambda q: any(s["seat"] == priya.s["you"]["seat"] and s["folded"] for s in q.s["hand"]["players"])); priya.g.wait_for_timeout(2500)
        need(not priya.g.locator(".paying").count() and json.dumps(host.s["shown"]) == before, "the flick that folds opens the box or shows a card"); free(priya, 0, "free-folded")
        while host.s["hand"]["hand"] == hid and not host.s["hand"]["done"]:
            if x := actor(): move(x)
        host.g.wait_for_timeout(1500); need(all(str(q.s["you"]["seat"]) in q.s["shown"] or next(x for x in q.s["hand"]["players"] if x["seat"] == q.s["you"]["seat"])["shown"] for q in (p, leo, bart, priya)) and not host.s["pays"], "after the hand: what was shown is gone, or paid for")
        for q in pages: q.g.screenshot(path=f"{o.out}/free-end-{q.name[:5]}.png"); need(not q.errs, f"{q.name}: {q.errs[:2]}")
        return

    # Hold'em: out of turn, a random card, and the smallest phone pays.
    hid, game = fresh(None); maya, leo, sam, priya, bart = pages
    p = next(q for q in (maya, priya) if "legal" not in q.s); sell(p, 5, True, tag="random")
    money = {x["id"]: x["stack"] for x in host.s["people"]}; q = next(x for x in (sam, priya) if x is not p); q.tap(q.g.locator(".notice .btn", has_text="Pay 5")); bought(p, "random")
    need(money == {x["id"]: x["stack"] for x in host.s["people"]}, "money moved during the hand")
    # The longest name offers a card.
    sell(bart, 6, False, tag="long"); bart.tap(bart.g.locator(".notice .btn", has_text="Take it back")); everybody(lambda x: not x.s["sells"])
    host.g.wait_for_timeout(20500); sell(bart, 1250, True, tag="long-random"); 
    for q in (maya, sam):  # as if cards lay open at the seats on both sides: the name gets shorter, the rest is there
        q.g.evaluate("()=>[2,3,4].forEach(i=>document.querySelector(`#table .seat[data-slot='${i}'] .drew`).classList.add('own'))"); q.g.screenshot(path=f"{o.out}/long-random-between-{q.name}.png")
        need(q.g.evaluate("()=>{const n=document.querySelector('.notice'),t=n.querySelector('small');return n.offsetHeight<72&&t.scrollWidth<=t.clientWidth+1}"), f"{q.name}: the notice between open cards is too high or cut")
    bart.tap(bart.g.locator(".notice .btn", has_text="Take it back")); everybody(lambda x: not x.s["sells"])
    # By key on the laptop, taken back by its owner.
    if "legal" in leo.s: move(leo)
    sell(leo, 7, True, key=True, tag="by-key"); leo.tap(leo.g.locator(".notice .btn", has_text="Take it back")); everybody(lambda x: not x.s["sells"])
    # The smallest phone folds and then sells; two press at the same moment.
    while (x := actor()) is not sam: move(x)
    move(sam, "fold"); sam.g.wait_for_timeout(3000); sell(sam, 9, False, i=1, tag="folded")
    for x in (leo, priya): x.g.evaluate("()=>{[...document.querySelectorAll('.notice .btn')].find(b=>b.textContent=='Pay 9')?.click()}")
    bought(sam, "folded"); need(send(leo, type="sell_pay", hand=hid, person=sam.id, n=4) == "stale", "sold a second time"); need(len(host.s["shown"][str(sam.s["you"]["seat"])]) == 1, "paid twice")
    while host.s["hand"]["hand"] == hid and not host.s["hand"]["done"]:
        if x := actor(): move(x)
    host.g.wait_for_timeout(3500)
    pays = [x for x in host.s["pays"] if x["kind"] == "see"] or [x for h in host.s["history"][-1:] for x in h["pays"] if x["kind"] == "see"]; need([x["each"] for x in pays] == [5, 9], f"paid after the hand: {[x['each'] for x in pays]}")
    # Where a tap marks a card: hold it down. Drawmaha after the flop, Pass 49 before the first pass.
    for _ in range(2):
        hid, game = fresh(hid)
        if game == "drawmaha":
            while len(host.s["hand"]["board"]) < 3: move(actor())
            host.g.wait_for_timeout(2500)
        p = next(q for q in (sam, priya, maya) if "legal" not in q.s)
        press(p, 1); need(not p.g.locator(".paying").count() and p.g.evaluate("()=>[...document.querySelectorAll('.card.mine')].filter(c=>c.sel).length") == 1, f"{game}: a tap does not mark"); press(p, 1)
        sell(p, 4, False, i=1, held=700, tag=game); need(p.g.evaluate("()=>[...document.querySelectorAll('.card.mine')].filter(c=>c.sel).length") == 0, f"{game}: holding it down marks")
        x = next(q for q in pages if q is not p); x.tap(x.g.locator(".notice .btn", has_text="Pay 4")); bought(p, game)
        while host.s["hand"]["hand"] == hid and not host.s["hand"]["done"]:
            q = actor()  # while cards are passed: one of those who still choose
            if q and q.s["passing"]: need(send(q, type="sell", hand=hid, card=None, amount=5) == "cards_move", "sold while cards are passed")
            if q: move(q)
    for p in pages: need(not p.errs, f"{p.name}: {p.errs[:2]}")


if __name__ == "__main__":
    main()
