"""Pictures of and checks for the page of somebody who watches, on the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_watch.py [--out DIR] [--size NAME] [--only table|beside]
The same measures as for a player: nothing on top of what must be read, and on screen exactly what the state says. The state is the one a watcher gets."""
import argparse
import json
import random
from pathlib import Path

import check_house
from check_table import MEASURE, SAME, Browser, SeatRequest, Sim, Two, digest, parse, scenes, sync_playwright

SIZES = {"low-phone": (360, 560), "iphone": (390, 664), "sideways": (740, 360), "upright-tablet": (820, 1100), "plain-laptop": (1366, 768)}
GAMES = ["nlhe", "plo", "plo5", Two("plo"), "tictac", "tesseract", "sodraw", "sodrawbacc", "drawmaha", "pineapple", "pass49"]


def watched(s, names=("Ines",)):
    """Somebody is let in to watch, and from here on the page gets what they get."""
    for n in names if not s.t.watchers else ():
        s.t.request(digest(n), parse(SeatRequest, {"name": n, "watch": True}), None, s.now)
        s.t.command(s.t.host, {"type": "approve", "request": list(s.t.requests)[-1]}, s.now)
        s.t.set_online(s.t.watcher(digest(n)).id, True, s.now)
    s.seen_by = s.t.watcher(digest(names[0])).id
    return s


def streets(game):
    """A hand of a game with streets of its own: each of them after a bet and two calls, and the end."""
    s = Sim(game=game)
    while s.t.hand:
        street, at = s.t.hand.street, 0
        while s.t.hand and s.t.hand.street == street:
            q = s.t.hand.legal() if not s.t.passing else {"raise": None}
            if at == 0 and q["raise"]:
                s.act(q["raise"]["kind"], amount=min(q["raise"]["max"], 60))
            else:
                s.passive()
            at += 1
            if at == 3 and s.t.hand and s.t.hand.street == street:
                yield f"street {street}", s
    yield "showdown", s


def view(s):
    s.version += 1
    return {**json.loads(json.dumps(s.t.state_for(s.seen_by, s.now))), "type": "state", "now": int(s.now * 1000), "version": s.version}


def look(pw, size, out):
    bad = []
    b = Browser(pw, size, status="watching")
    g = b.g

    def check(what, v, measure=True):
        b.still(v, 120)
        g.screenshot(path=out / f"{size}-{what}.png")
        found = (g.evaluate(MEASURE, v) if measure else []) + g.evaluate(SAME, v)
        if g.locator(".pills button:visible").all_inner_texts() != ["Ask for a seat", "Stop watching"]:
            found.append(f"buttons: {g.locator('.pills button:visible').all_inner_texts()}")
        if g.locator(".bar button:visible, .later button:visible, .choose button:visible, .card.mine, .spot:visible, #nav-ledger:visible").count():
            found.append("something is there for players only")
        if g.locator(".seat .n", has_text="You").count() or "You " in g.locator(".msg").inner_text():
            found.append("somebody is called You")
        bad.extend(f"{size} {what}: {x}" for x in found)

    version = 0
    for game in GAMES:
        random.seed(5)
        for what, s in (scenes if game in GAMES[:4] else streets)(game):
            watched(s)
            for button in range(6 if game == "nlhe" else 1):  # the dealer button at every place
                s.version = version = version + 1000
                v = view(s)
                if v["hand"]:
                    v["hand"]["button"] = (v["hand"]["button"] + button) % 6
                check(f"{game}-{what.replace(' ', '-')}" + (f"-{button}" if button else ""), v)
    for name, make in check_house.rounds():
        if name.startswith(("bets", "bacc", "play", "split", "top", "done")):
            s = watched(make())
            s.version = version = version + 1000
            b.still(view(s), 150)
            g.screenshot(path=out / f"{size}-{name}.png")
            bad += [f"{size} {name}: {x}" for x in g.evaluate(check_house.CHECK)]
    bad += [f"{size}: {x}" for x in b.errs]
    b.b.close()
    return bad


def beside(pw, size, out):
    """What lies beside the table: hand history, asking for a seat, who watches, and the ways a player gets there."""
    bad = []
    b = Browser(pw, size, status="watching")
    g = b.g

    def shot(what):
        g.wait_for_timeout(450)
        g.screenshot(path=out / f"{size}-{what}.png")
        for box in g.locator("dialog[open]").all():
            if box.evaluate("e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().bottom>innerHeight+1"):
                bad.append(f"{size} {what}: the dialog does not fit")

    def close():
        g.keyboard.press("Escape")
        g.wait_for_timeout(200)

    s = watched(Sim(n=6), ("Ines", "Tom", "Bartholomew the 2nd!"))
    while s.t.hand:
        b.still(view(s))
        s.passive()
    b.still(view(s))
    g.keyboard.press("h")
    g.locator("#review").get_by_text("Not dealt in").first.click()
    shot("review")
    close(), close()
    if g.locator("#review:visible").count():
        g.keyboard.press("h")
    g.keyboard.press("p")
    shot("players")
    g.keyboard.press("s")
    shot("settings")
    if g.locator("#panel button:visible", has_text="Sit out").count() or g.locator("#panel button:visible", has_text="Leave table").count():
        bad.append(f"{size}: settings for players")
    close()
    g.locator(".seatme").click()
    shot("ask-seat")
    close()
    g.locator(".unwatch").click()
    shot("stop")
    close()
    bad += [f"{size}: {x}" for x in b.errs]
    b.b.close()

    b = Browser(pw, size)
    g = b.g
    s = b.sim = Sim(n=6)
    t = s.t
    t.people[s.ids[0]].stack = 0
    s.now += 30
    while t.hand:
        s.passive()
    t.command(t.host, {"type": "transfer", "person": s.ids[1]}, s.now)
    t.people[s.ids[0]].stack = 0
    s.now += 60
    t.tick(s.now)
    b.still(s.view())
    shot("broke")
    if not g.locator(".only:visible").count():
        bad.append(f"{size} broke: no button to go on watching")
    bad += [f"{size} broke: {x}" for x in g.evaluate(MEASURE, s.view())]
    g.keyboard.press("Shift+X")
    shot("leave")
    close()
    bad += [f"{size}: {x}" for x in b.errs]
    b.b.close()
    return bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("/tmp/check-watch"))
    p.add_argument("--size", choices=SIZES)
    p.add_argument("--only", choices=["table", "beside"])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else SIZES:
            found = (look(pw, size, a.out) if a.only != "beside" else []) + (beside(pw, size, a.out) if a.only != "table" else [])
            print(f"{size}: {len(found)} problems", flush=True)
            bad += found
    print("\n".join(dict.fromkeys(bad)))
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
