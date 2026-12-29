"""Finished hands of every game on the real page: the table, the history and the reviewer. The hands are played by the real table in
this process, at random, until each game had every ending in WANT, seen live and by somebody who only comes back at the end.
  ~/code/games/games/venv/bin/python tools/check_hands.py [--out DIR] [--games a,b]   A game with "+2" is played with a double board.
Prints problems, exit code 1 if there are any. Then LOOK at the pictures."""
import argparse
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_table import ONCE, Browser, Sim, Two, sync_playwright  # noqa: E402

from poker.games import READY, game as game_of  # noqa: E402

BASE = {"folded", "showdown", "side pot", "twice", "bomb"}


def endings(key):
    g = game_of(key)
    return BASE - ({"twice"} if key in ONCE else set()) | ({"kept", "refused", "stood pat"} if "draw" in g.recipe.steps else set()) | ({"all bust"} if "jack" in g.recipe.parts and "omaha" in g.recipe.parts else set())


def step(s, r, wild):
    """One decision of whoever has it. False when the hand is over."""
    t = s.t
    if t.asked:
        s.now += 1
        p = next(i for i, yes in t.asked.items() if yes is None)
        t.command(p, {"type": "run_twice", "yes": True}, s.now)
        return True
    if t.hand and t.hand.waiting == "bids":
        s.now += 1
        seat = r.choice(t.hand.unsaid())
        t.command(t.dealt[seat], {"type": "bid", "hand": t.hand_id, "amount": r.choice([0, r.randint(0, most := t.hand.may_bid(seat)), most])}, s.now)
        return True
    if t.hand and t.hand.waiting:
        s.now += 3
        t.tick(s.now)
        return True
    if not t.hand:
        return False
    if t.passing:
        seat = t.people[s.who()].seat
        pick = t.hand.legal(seat)["pick"]
        s.act(pick["do"], cards=r.sample(range(len(t.hand.held[t.hand.seats.index(seat)])), pick["count"]))
        return True
    legal = t.hand.legal()
    if legal["draw"]:
        cards = r.sample(able := range(legal["draw"].get("from", 0), len(t.hand.held[t.hand._player])), min(len(able), r.choice([0, 1, 1, 2, 5])))
        s.act("draw", cards=cards, **({"open": True} if len(cards) == 1 else {}))
    elif lots := legal.get("take"):
        s.act("take", cards=[r.choice(lots)])
    elif legal["draw_keep"]:
        s.act("draw_keep", keep=r.random() < .5)
    elif legal["raise"] and r.random() < wild:
        s.act(legal["raise"]["kind"], amount=legal["raise"]["max"])
    else:
        s.act("check" if legal["check"] else "call" if r.random() < .5 + wild else "fold")
    return True


def kinds(h):
    log, wins, out = h["log"], h["wins"], set()
    types = [e["type"] for e in log]
    out |= {"showdown"} if any(w["hand"] for w in wins) else {"folded"}
    out |= {"side pot"} if any(w["pot"] for w in wins) else set()
    out |= {"twice"} if h.get("boards") else set()
    out |= {"kept" if e["keep"] else "refused" for e in log if e["type"] == "draw_keep"} | ({"stood pat"} if {"type": "draw", "seat": h["button"], "count": 0} in log else set())
    out |= {"bomb"} if h.get("bomb") else set()
    if h["game"].endswith("jack") and "show" in types and any(not any(w["pot"] == p and w["half"] == "blackjack" for w in wins) for p in {w["pot"] for w in wins}):
        out.add("all bust")
    return out


def one(job):
    game, size, out = job
    key = game.removesuffix("+2")
    want = endings(key) | ({"twice"} if key != game else set())  # two boards
    r, bad, seen, n = random.Random(f"{game}{size}"), [], set(), 0
    def need(ok, what): ok or bad.append(f"{what} ({n})")
    with sync_playwright() as pw:
        p = Browser(pw, size)
        g, version = p.g, 0
        def give(s, still):
            nonlocal version
            version += 1
            state = {**s.view(), "version": version}
            p.still(state) if still else (p.give(state), g.wait_for_timeout(15))
            return state
        def review(state, kind):
            """Every hand opens from the list, and every step of it can be shown."""
            h = state["hand"] or state["history"][-1]
            g.evaluate("document.activeElement?.blur()")
            g.keyboard.press("h")
            g.wait_for_selector("#review:not([hidden])", timeout=3000)
            g.wait_for_selector(".rv-row", timeout=3000)
            need(g.locator(".rv-row").count() >= 1, f"{kind}: the hand is not in the history")
            need(late or "ncomplete" not in g.locator(".rv-row").first.inner_text(), f"{kind}: a hand seen from start to end is incomplete")
            g.locator(".rv-row").first.click()
            g.wait_for_timeout(60)
            text = g.locator(".rv-detail").inner_text()
            replay = g.locator(".rv-step.main").count() > 0
            need("Result" in text or replay, f"{kind}: no result and no replay")
            need("The end was not seen" not in text, f"{kind}: the end was not seen")
            count = 0
            while replay and g.locator(".rv-step.main").is_enabled() and count < 80:
                g.locator(".rv-step.main").click()
                count += 1
                words = g.locator(".rv-now").inner_text() + g.locator(".rv-table").inner_text()
                need(not any(x in words for x in ("undefined", "null", "NaN", "[object")), f"{kind}: odd words in {words!r}")
                if (" bids " in words or " picks " in words) and kind == "showdown": g.screenshot(path=f"{out}/{game}-{size}-auction-{'picks' if ' picks ' in words else 'bids'}.png")
                if kind in ("kept", "refused") and "open" in words: g.screenshot(path=f"{out}/{game}-{size}-{kind}-open.png")
            whole = g.locator("#review").inner_text()
            need(not any(x in whole for x in ("undefined", "NaN", "[object")), f"{kind}: odd words")
            g.screenshot(path=f"{out}/{game}-{size}-{kind.replace(' ', '-')}.png")
            if replay and size == "iphone":
                g.locator(".rv-share").scroll_into_view_if_needed()
                g.screenshot(path=f"{out}/{game}-{size}-{kind.replace(' ', '-')}-low.png")
                need(g.evaluate("(()=>{const e=document.querySelector('.rv-scroll');return e.scrollWidth<=e.clientWidth&&[...document.querySelectorAll('.rv-review tbody tr')].every(r=>r.offsetHeight<60)})()"), f"{kind}: the table under the hand does not fit")
            g.keyboard.press("Escape")
            g.wait_for_timeout(40)
            if g.locator("#review:not([hidden])").count(): g.locator("#review .icon[aria-label=Close]").click()
            return replay
        replays, shown, late, now = 0, 0, False, 1e6
        while n < 200 and not want <= seen or n < 8:
            n, late = n + 1, n % 3 == 2  # every third hand is seen only when it is over
            many = r.choice([2, 3, 5 if key.startswith("drawma") else 6])
            s = Sim(many, Two(key) if key != game else key, [r.choice([300, 700, 2000]) for _ in range(many)], run_twice="ask", now=now)
            if n % 4 == 1 and s.t.hand:  # a bomb pot
                while s.t.hand: s.act("fold")
                s.t.command(s.t.host, {"type": "settings", "choice": "hand", "bomb": 3}, s.now)
                s.next()
                s.t.command(s.t.choosing["person"], {"type": "choose_game", "game": key, "double": key != game, "bomb": True}, s.now)
                s.t.tick(s.now)
                if s.t.next_at and not s.t.hand: s.next()
            wild, k = r.choice([.02, .1, .5]), 0
            if not late: give(s, True)
            while step(s, r, wild) and k < 300:
                k += 1
                if not late: give(s, r.random() < .7)
            state = give(s, True)
            h = state["hand"] or state["history"][-1]
            new = kinds(h) - seen
            seen |= new
            g.wait_for_timeout(500 if new else 60)
            if new:
                g.screenshot(path=f"{out}/{game}-{size}-table-{sorted(new)[0].replace(' ', '-')}.png")
            for kind in new or ({"plain"} if n % 4 == 0 else ()):
                replays += review(state, kind)
                shown += not late
            if s.t.next_at:  # somebody can play on, so the page goes on
                s.next()
                need(give(s, True)["hand"], "no next hand")
            now = s.now + 60
        need(want <= seen, f"never came: {want - seen}")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    need(replays >= shown, f"only {replays} of {shown} can be replayed")
    return f"{game} {size}: {n} hands, {replays} replays, {', '.join(sorted(seen))}", sorted(set(bad))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/hands"))
    a.add_argument("--games", default=",".join(READY))
    a.add_argument("--workers", type=int, default=4)
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    failed = 0
    with ProcessPoolExecutor(a.workers) as ex:
        for name, bad in ex.map(one, [(g, size, a.out) for g in a.games.split(",") for size in ("iphone", "laptop")]):
            print("BAD" if bad else "ok ", name)
            for x in bad[:12]: print("     ", x)
            failed += bool(bad)
    sys.exit(bool(failed))
