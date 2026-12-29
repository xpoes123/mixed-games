"""Showing your cards to somebody who has folded, on a real server with three pages: who shows, who has folded, and one who must see nothing. By touch on a phone and by key
on a laptop, with both pages loaded again in between, through a draw, to a showdown and to a hand nobody shows. Every message to the third page is searched, and what the pages keep.
  ~/code/games/games/venv/bin/python tools/check_sweat.py [--port N] [--hands 12] [--out DIR]"""
import argparse, json, os, signal, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

from ports import free_port

ROOT = Path(__file__).resolve().parent.parent
SIZES = [("Maya", 390, 664), ("Leo", 1366, 768), ("Sam", 360, 560), ("Priya", 740, 360)]
STAKES = {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10}


class Page:
    def __init__(self, browser, base, name, w, h):
        self.name, self.phone, self.base, self.states, self.errs = name, w < 900, base, [], []
        self.ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=self.phone, has_touch=self.phone, device_scale_factor=2 if self.phone else 1)
        self.g = g = self.ctx.new_page()
        g.on("websocket", lambda ws: ws.on("framereceived", self.got))
        g.on("pageerror", lambda e: self.errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and self.errs.append(m.text[:200]))

    def got(self, text):
        m = json.loads(text)
        if m.get("type") == "state": self.states.append(m)

    def post(self, path, body):
        r = self.ctx.request.post(self.base + path, data=json.dumps(body), headers={"content-type": "application/json", "origin": self.base})
        assert r.ok, r.text()
        return r.json()

    @property
    def s(self): return self.states[-1]

    @property
    def id(self): return self.s["you"]["id"]

    def spot(self, seat): self.tap(self.g.locator(".seat .spot").nth(seat))

    def tap(self, what): what.tap() if self.phone else what.click()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=free_port()); ap.add_argument("--hands", type=int, default=12); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/check-sweat"))
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True)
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
                b = pw.chromium.launch()
                try: play(b, base, o, need)
                finally: b.close()
        finally:
            server.send_signal(signal.SIGTERM); server.wait(10)
    for x in bad: print("FAIL " + x)
    print(f"{len(bad)} problems, pictures in {o.out}"); sys.exit(bool(bad))


def play(b, base, o, need):
    pages = [Page(b, base, *x) for x in SIZES]
    host = pages[0]
    code = host.post("/api/tables", {"title": "Friday", "name": host.name, "stack": 1000, "pin": "135790", "stakes": STAKES, "games": ["nlhe", "drawmaha", "pineapple", "sohe"], "rotate_every": 1, "run_twice": "off", "act_seconds": None})["code"]
    everybody = lambda ok: wait(pages, ok)
    for p in pages:
        if p is not host: p.post(f"/api/t/{code}/request", {"name": p.name, "stack": 1000})
    host.g.goto(f"{base}/t/{code}"); wait([host], lambda p: len(p.s["requests"]) == len(pages) - 1)
    send = lambda p, **m: p.g.evaluate("""async([code,m])=>new Promise((ok,no)=>{const w=new WebSocket(location.origin.replace('http','ws')+'/api/t/'+code+'/ws');w.onmessage=e=>{const d=JSON.parse(e.data);
      if(d.type=='state'&&!w.sent){w.sent=1;w.send(JSON.stringify({id:1,key:crypto.randomUUID(),...m}))}else if(d.re==1){w.close();d.error?no(new Error(d.error)):ok(d)}}})""", [code, m])
    for r in host.s["requests"]: send(host, type="approve", request=r["id"])
    for p in pages[1:]: p.g.goto(f"{base}/t/{code}")
    everybody(lambda p: len(p.s["people"]) == len(pages) and all(x["connected"] for x in p.s["people"]))
    send(host, type="start")
    shows = {"touch": 0, "key": 0, "draw": 0, "shown": 0, "hidden": 0}
    for n in range(o.hands):
        everybody(lambda p: p.s["hand"] and not p.s["hand"]["done"] and p.s["table"]["hand_number"] == n + 1 if "hand_number" in p.s["table"] else p.s["hand"] and not p.s["hand"]["done"])
        host.g.wait_for_timeout(2500)
        hid, game = host.s["hand"]["hand"], host.s["hand"]["game"]

        def actor():
            turn = max(p.s["hand"]["turn"] for p in pages); everybody(lambda p: p.s["hand"]["turn"] >= turn)
            return next((p for p in pages if "legal" in p.s), None)

        def move(p, kind=None, **f):
            k = p.s["legal"]; turn = p.s["hand"]["turn"]
            if not kind and k.get("pick"): kind, f = k["pick"]["do"], {"cards": list(range(k["pick"]["count"]))}
            kind = kind or ("draw" if k["draw"] else "draw_keep" if k.get("draw_keep") else "check" if k["check"] else "call")
            f = f or (({"cards": [1], "open": True} if n % 8 == 5 else {"cards": [0, 1]}) if kind == "draw" else {"keep": False} if kind == "draw_keep" else {})
            send(p, type="act", turn_id=p.s["turn_id"], action=kind, **f)
            everybody(lambda q: q.s["hand"]["hand"] != hid or q.s["hand"]["done"] or q.s["hand"]["turn"] > turn or "legal" not in p.s)  # the last: others still choose, and it stays one turn

        leo = actor(); move(leo, "fold"); live = [p for p in pages if p is not leo]
        maya = live[n % 3]; others = [p for p in live if p is not maya]
        seat, his = maya.s["you"]["seat"], leo.s["you"]["seat"]
        mine = lambda: next(x["cards"] for x in maya.s["hand"]["players"] if x["seat"] == seat)
        maya.g.wait_for_timeout(900)
        if maya.phone:
            maya.spot(his); maya.tap(maya.g.locator(".offer")); maya.g.wait_for_timeout(500); maya.g.screenshot(path=f"{o.out}/{n}-{game}-asks.png"); need(not maya.s["sweats"], "shown before the last word"); maya.tap(maya.g.locator(".asks .white")); shows["touch"] += 1
        else:
            maya.g.keyboard.press("Shift+C"); maya.g.wait_for_timeout(500); maya.g.screenshot(path=f"{o.out}/{n}-{game}-asks.png"); maya.g.keyboard.press("Enter"); shows["key"] += 1
        everybody(lambda p: p.s["sweats"]); leo.g.wait_for_timeout(1000)
        CODES = "s=>[...document.querySelectorAll(s)].map(c=>c.code).sort()"

        def right(when):
            on = leo.g.evaluate("document.querySelectorAll('.seat')[%d].querySelector('.drew').textContent" % seat)
            entry = [x for x in leo.s["sweats"] if "cards" in x]
            need(len(entry) == 1 and [c["salt"] for c in sorted(entry[0]["cards"], key=lambda c: c["i"])] == [c["salt"] for c in sorted(mine(), key=lambda c: c["i"])], f"{when}: other cards than the owner has")
            board = len({c["card"] for x in (leo.s["hand"].get("boards") or [leo.s["hand"]["board"]]) for c in x})
            up = leo.g.evaluate("document.querySelectorAll('.stage>.card.up:not(.mine)').length"); need(up == board + len(entry[0]["cards"]), f"{when}, {game}: {up} cards face up at {leo.name}'s, not {board} and {len(entry[0]['cards'])}")
            need(set(maya.g.evaluate(CODES, ".stage>.card.mine")) <= set(leo.g.evaluate(CODES, ".stage>.card.up:not(.mine)")), f"{when}, {game}: other cards on the screen than on the owner's")
            need(on.endswith("Only you"), f"{when}: not marked as only for them: {on!r}")
            for p in others:
                up = p.g.evaluate("document.querySelectorAll('.stage>.card.up:not(.mine)').length"); need(up == board, f"{when}: {p.name} sees {up} open cards, not {board}")
        right("at once")
        for p, k in ((leo, "sees"), (others[0], "third"), (maya, "shows")): p.g.screenshot(path=f"{o.out}/{n}-{game}-{k}-{p.name}.png")
        if n % 2 or game == "nlhe":
            for p in (leo, maya): p.g.reload(); p.g.wait_for_function("()=>document.querySelector('.card.mine')", timeout=15000)
            leo.g.wait_for_timeout(1200); right("loaded again")
        salts = {c["salt"] for c in mine()}
        early = n // 4 % 2  # somebody wins without showing: then the cards are nobody else's, for ever
        for _ in range(60):
            if host.s["hand"]["done"] or host.s["hand"]["hand"] != hid: break
            p = actor()
            if not p: host.g.wait_for_timeout(100); continue
            drew = p is maya and (p.s["legal"]["draw"] or p.s["legal"].get("draw_keep") or p.s["legal"].get("pick"))
            if early and host.s["hand"]["street"] not in (0, "preflop") and p is not maya and p.s["legal"]["fold"]: move(p, "fold")
            else: move(p)
            salts |= {c["salt"] for c in mine() if "salt" in c}
            if drew and not maya.s["hand"]["done"]:
                leo.g.wait_for_timeout(3500); right("after the draw"); leo.g.screenshot(path=f"{o.out}/{n}-{game}-drew-{leo.name}.png"); shows["draw"] += 1
        else: need(False, "the hand does not end")
        everybody(lambda p: p.s["hand"]["done"] or p.s["hand"]["hand"] != hid)
        end = next(m for m in reversed(leo.states) if m["hand"] and m["hand"]["hand"] == hid and m["hand"]["done"])
        who = next(x for x in end["hand"]["players"] if x["seat"] == seat)
        public = {c["salt"] for c in who["cards"] if "salt" in c}
        need(end["sweats"] == [], "it outlives the hand"); shows["shown" if public else "hidden"] += 1
        for _ in range(100):  # the page takes its time to show how a hand ends
            if leo.s["hand"]["hand"] != hid or "Only you" not in leo.g.evaluate("document.querySelector('.stage').textContent"): break
            leo.g.wait_for_timeout(100)
        else: need(False, "the mark stays after the hand")
        leo.g.wait_for_timeout(700); leo.g.screenshot(path=f"{o.out}/{n}-{game}-end-{'open' if public else 'closed'}-{leo.name}.png")
        if all(p.s["hand"]["hand"] == hid for p in (leo, maya)) and not public: need(not set(maya.g.evaluate(CODES, ".stage>.card.mine")) & set(leo.g.evaluate(CODES, ".stage>.card.up:not(.mine)")), f"{game}: the cards stay face up though nobody showed them")
        for p in others: need(not any(x in json.dumps(p.states) for x in salts - public), f"{p.name} was sent a card that was not for them")
        for p in (leo, *others):
            kept = p.g.evaluate("JSON.stringify({...localStorage})"); need(hid[:8] in kept, "the hand was not kept at all, so this proves nothing"); need(not any(x in kept for x in salts - public), f"{'who folded' if p is leo else 'the third page'} keeps the cards after the hand")
        print(f"hand {n + 1}, {game}: {maya.name} showed {leo.name}", flush=True)
    need(all(shows.values()), f"not everything came up: {shows}")
    for p in pages: need(not p.errs, f"{p.name}: {p.errs[:3]}")


def wait(pages, ok, secs=25):
    end = time.time() + secs
    while time.time() < end:
        if all(p.states and ok(p) for p in pages): return
        for p in pages: p.g.wait_for_timeout(20)
    raise AssertionError("waited too long")


if __name__ == "__main__":
    main()
