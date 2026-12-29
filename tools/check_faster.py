"""What saves waiting: the next game picked during the hand, a draw said ahead, the last one to pass, and blinds for deep stacks. On the real page, at five sizes.
  ~/code/games/games/venv/bin/python tools/check_faster.py [--out DIR] [--size NAME] [--only soon|draw|last|deep]"""
import argparse, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from check_table import MARKED, MEASURE, Browser, Sim, sync_playwright


FIVE = ("small-phone", "iphone", "phone-sideways", "laptop", "desktop")
NOTE = "()=>{const n=document.querySelector('.notice');return n&&n.offsetWidth?n.innerText.replace(/\\s+/g,' '):''}"
CUT = "()=>[...document.querySelectorAll('.notice :is(.btn,.picknext),.pills button:not([hidden])')].filter(e=>e.offsetWidth&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)).map(e=>'text cut off: '+e.textContent)"
SAID = "()=>[...document.querySelectorAll('[aria-live],[role=status]')].map(e=>e.textContent).join('|')"


def street(s): return s.t.hand and s.t.hand.view(None)["street"]


def soon(p, need, shot):
    s = p.sim = Sim(6, "plo"); t, me = s.t, s.ids[0]
    t.command(t.host, {"type": "settings", "choice": "hand", "games": ["nlhe", "plo", "drawmaha"], "bomb": 5}, s.now)
    acts = lambda: [m for m in p.sent if m["type"] == "pick_game"]
    for how in ("same", "random", "menu", "allin"):
        while True:  # to a hand after which the button comes to you
            while t.hand: s.act("fold")
            if t.choosing: t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe" if how == "allin" else "plo"}, s.now)
            s.next()
            if t._picks_soon() == me: break
        p.push(); p.g.wait_for_timeout(3500)
        need("You pick next" not in p.g.evaluate(NOTE), f"{how}: offered before you have folded")
        while t._actor().id != me: s.passive()
        if how == "allin":
            k = t.hand.legal()["raise"]; s.act(k["kind"], amount=k["max"])
            while t.hand.to_act is not None and t._actor().id != me and not any(q["all_in"] for q in s.view()["hand"]["players"]): s.passive()
        else: s.act("fold")
        p.push(); p.g.wait_for_timeout(2200)
        said = p.g.evaluate(NOTE)
        need(all(w in said for w in ("You pick next", "Same again", "Random")), f"{how}: the offer reads {said!r}")
        need(not [x for x in p.g.evaluate(MEASURE, s.view()) if "notice" in x], f"{how}: {p.g.evaluate(MEASURE, s.view())}"); shot(f"soon-{how}")
        n = len(acts())
        if how == "menu":
            p.g.locator(".notice .picknext").click(); p.g.locator("dialog[open]", has_text="Your next game").wait_for(); shot("soon-menu-open"); p.g.keyboard.press("Escape"); p.g.wait_for_timeout(300)
            need(len(acts()) == n, "opening the menu picks something")
        else:
            p.g.locator(".notice").get_by_role("button", name="Random" if how == "random" else "Same again").click(); p.g.wait_for_timeout(500)
            got = acts()[n:]; need([m["game"] for m in got] == [{"random": "random", "allin": "nlhe"}.get(how, "plo")], f"{how}: sent {got}")
            need("You pick next" not in p.g.evaluate(NOTE), f"{how}: still offered after a pick"); shot(f"soon-{how}-picked")
            t.command(me, {"type": "pick_game"}, s.now)


def draw(p, need, shot):
    acts = lambda: [m for m in p.sent if m["type"] == "act"]
    s = p.sim = Sim(6, "drawmaha"); me = s.ids[0]
    for how in ("two", "changed", "up", "down"):
        p.push(); p.g.wait_for_timeout(3500)
        while street(s) != "draw": s.passive()
        if s.t._actor().id == me:  # first to draw: next hand
            while s.t.hand: s.passive()
            s.next(); p.push(); p.g.wait_for_timeout(3500)
            while street(s) != "draw": s.passive()
        p.push(); p.g.wait_for_timeout(4500); n = len(acts())
        need(not p.g.is_visible(".dr"), f"{how}: a button with nothing marked")
        for k in ("1", "4") if how in ("two", "changed") else ("3",): p.g.keyboard.press(k); p.g.wait_for_timeout(250)
        need(p.g.is_visible(".dr") and "when it's my turn" in p.g.inner_text(".dr"), f"{how}: no offer"); shot(f"draw-{how}-marked")
        p.g.locator(".dn" if how == "down" else ".dr").click(); p.g.wait_for_timeout(300)
        b = p.g.locator(".pills button[aria-pressed=true]"); need(b.count() == 1 and "on your turn" in b.inner_text(), f"{how}: not said that it goes by itself"); shot(f"draw-{how}-ahead")
        need(len(acts()) == n, f"{how}: something was sent before your turn")
        if how == "changed":
            p.g.keyboard.press("5"); p.g.wait_for_timeout(300); need(not p.g.locator(".pills button[aria-pressed=true]").count(), "other marks and it still goes by itself")
        while s.t._actor().id != me:
            need(len(acts()) == n, f"{how}: sent before your turn"); s.act("draw_keep", keep=True) if s.t.hand.legal()["draw_keep"] else s.act("draw", cards=[])
            if s.t._actor().id == me: p.push(); break  # and from here on it may go
            p.push(); p.g.wait_for_timeout(900)
        p.g.wait_for_timeout(2500); got = acts()[n:]
        if how == "changed": need(not got and p.g.is_visible(".dr") and p.g.evaluate(MARKED) == 3, f"changed: sent {got}"); s.act("draw", cards=[])
        else: need(len(got) == 1 and got[0]["action"] == "draw" and len(got[0]["cards"]) == (2 if how == "two" else 1) and bool(got[0].get("open")) == (how == "up"), f"{how}: sent {[{k: v for k, v in m.items() if k != 'key'} for m in got]}")
        while s.t.hand: s.act("draw_keep", keep=True) if s.t.hand.legal().get("draw_keep") else s.passive()
        s.next()


def last(p, need, shot):
    s = p.sim = Sim(5, "pass49"); me = s.ids[0]
    p.push(); p.g.wait_for_timeout(3500)
    while not s.t.passing: s.passive()
    p.push(); p.g.wait_for_timeout(3500)
    while s.who() != me:
        need("Everybody waits" not in p.g.evaluate(SAID), "told before you are the last"); s.passive(); p.push(); p.g.wait_for_timeout(200)
    p.g.wait_for_timeout(3200); need("Everybody waits for you" in p.g.evaluate(SAID), "the last one is not told"); shot("last-you")
    s = p.sim = Sim(5, "pass49", now=2_000_000.0); me = s.ids[0]  # and for who has folded
    while s.who() != me: s.passive()
    s.act("fold")
    while not s.t.passing: s.passive()
    while len(s.t.passing) > 1: s.passive()
    left = s.t.people[next(iter(s.t.passing))].name; v = s.view(); v["version"] = 9000; p.still(v); p.g.wait_for_timeout(800)
    need(f"Waiting for {left}" in p.g.evaluate("document.querySelector('.msg').textContent"), f"who has folded reads {p.g.evaluate('document.querySelector(`.msg`).textContent')!r}"); shot("last-folded")


def deep(p, need, shot):
    s = p.sim = Sim(4, "nlhe", stacks=[9000, 9000, 12000, 9000], blinds=(5, 10)); t = s.t
    p.push(); p.g.wait_for_timeout(3000); need("deep" not in p.g.evaluate(NOTE), "said in the middle of a hand")
    while t.hand: s.act("fold")
    p.push(); p.g.wait_for_timeout(2500); said = p.g.evaluate(NOTE)
    need("Stacks are deep. Raise the blinds to 10/20?" in said, f"the host reads {said!r}"); shot("deep")
    p.g.locator(".notice").get_by_role("button", name="Raise blinds").click(); p.g.wait_for_timeout(600)
    got = [m for m in p.sent if m["type"] == "settings"]; need(len(got) == 1 and (t.stakes["small_blind"], t.stakes["big_blind"]) == (10, 20), f"sent {got}, blinds {t.stakes}")
    p.g.evaluate("localStorage.removeItem('poker.deep:'+'x'.repeat(16))")
    t.command(t.host, {"type": "settings", "stakes": {"small_blind": 5, "big_blind": 10}}, s.now); p.push(); p.g.wait_for_timeout(600)
    p.g.locator(".notice").get_by_role("button", name="Not now").click(); p.g.wait_for_timeout(500); need("deep" not in p.g.evaluate(NOTE), "still there after Not now")
    s.next()
    while t.hand: s.act("fold")
    p.push(); p.g.wait_for_timeout(2500); need("deep" not in p.g.evaluate(NOTE), "asked again within the hour")


PARTS = {f.__name__: f for f in (soon, draw, last, deep)}


def one(a):
    size, part, out = a
    bad = []
    with sync_playwright() as pw:
        p = Browser(pw, size)
        def shot(name):
            p.g.screenshot(path=f"{out}/{size}-{name}.png"); bad.extend(f"{name}: {x}" for x in p.g.evaluate(CUT))
        try: PARTS[part](p, lambda ok, what: ok or bad.append(what), shot)
        except Exception as e: bad.append(f"{type(e).__name__}: {str(e)[:300]}"); p.g.screenshot(path=f"{out}/{size}-{part}-stopped.png")
        bad += ["page error: " + e for e in p.errs]; p.b.close()
    return f"{size} {part}", bad


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="out/faster"); a.add_argument("--size"); a.add_argument("--only"); a.add_argument("--workers", type=int, default=2); a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    jobs = [(size, part, a.out) for size in ([a.size] if a.size else FIVE) for part in ([a.only] if a.only else PARTS)]
    with ProcessPoolExecutor(a.workers) as pool: found = list(pool.map(one, jobs))
    for name, bad in found: print(name, "ok" if not bad else ""); [print("  ", x) for x in bad]
    n = sum(len(b) for _, b in found); print(n, "problems"); sys.exit(bool(n))
