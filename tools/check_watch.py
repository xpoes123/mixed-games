"""Pictures of and checks for the page of somebody who watches, on the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_watch.py [--out DIR] [--size NAME] [--only table|beside|host|back]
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
        if g.locator(".pills button:visible").all_inner_texts() != ["Join the wait list" if v["full"] else "Ask for a seat", "Stop watching"]:
            found.append(f"buttons: {g.locator('.pills button:visible').all_inner_texts()}")
        if g.locator(".bar button:visible, .later button:visible, .choose button:visible, .card.mine, .spot:visible").count():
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
    g.keyboard.press("l")
    shot("ledger")
    if (seen := g.locator("#view-ledger button:visible").all_inner_texts())[:1] != ["Copy"] or len(seen) != 2:  # and the table log
        bad.append(f"{size}: the ledger of who watches has the buttons {seen}")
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


class Zero(Browser):
    """Person 0 in their browser, whoever they are at the table just now: what they press is really done."""

    def play(self, s):
        t, self.sim, plain = s.t, s, s.t.command
        t.command = lambda pid, raw, now: t.watch_command(pid, raw, now) if pid in t.watchers else plain(pid, raw, now)
        self.push()
        self.g.wait_for_timeout(700)

    def me(self):
        return self.sim.t.who(digest("0"))

    def _message(self, data):
        if self.sim:
            self.sim.ids[0] = self.me().id
        super()._message(data)

    def push(self):
        self.catch_up()
        self.sim.t.tick(self.sim.now)
        self.sim.ids[0] = self.sim.seen_by = self.me().id
        self.give(view(self.sim))


def host(pw, size, out):
    """The host without a seat: getting up in a hand, the second press, the tools, giving the role to somebody who watches, and going for good."""
    bad = []
    b = Zero(pw, size)
    g, s = b.g, Sim(n=4)
    t = s.t
    for n in ("Ines", "Bartholomew the 2nd!"):
        t.request(digest(n), parse(SeatRequest, {"name": n, "watch": True}), None, s.now)
        t.command(t.host, {"type": "approve", "request": list(t.requests)[-1]}, s.now)
        t.set_online(t.watcher(digest(n)).id, True, s.now)

    def shot(what):
        g.wait_for_timeout(500)
        g.screenshot(path=out / f"{size}-host-{what}.png")
        for box in g.locator("dialog[open]").all():
            if box.evaluate("e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().bottom>innerHeight+1"):
                bad.append(f"{size} host {what}: the dialog does not fit")

    def must(ok, words):
        if not ok:
            bad.append(f"{size} host: {words}")

    b.play(s)
    g.keyboard.press("Shift+X")
    shot("leave")
    g.locator("dialog[open]").get_by_text("Leave the seat and watch").click()
    g.wait_for_timeout(500)
    must(t.going == {t.host: "watch"}, "not noted for the end of the hand")
    shot("going")
    while t.hand:
        s.act("fold")
    b.push()
    s.now = t.own_until + 1
    b.push()
    must(t.host in t.watchers, "the role went with the seat")
    g.keyboard.press("Shift+X")
    g.keyboard.press("Enter")
    g.wait_for_timeout(300)
    must(not g.locator("dialog[open]").count() and t.host in t.online, "a second press asks to end the watching")
    t.request(digest("New"), parse(SeatRequest, {"name": "Nadia", "stack": 1500}), None, s.now)
    b.push()
    shot("watching")
    must(g.locator("#notices").get_by_text("Approve").count(), "no way to approve a request")
    for key, what in (("p", "players"), ("l", "ledger"), ("s", "settings")):
        g.keyboard.press(key)
        shot(what)
        must(g.locator(f"#view-{what}:visible").count(), f"{what} does not open")
    g.keyboard.press("p")
    g.wait_for_timeout(400)
    g.locator("#view-players").get_by_role("button", name="Make Ines the host").click()
    shot("make-host")
    g.keyboard.press("Escape")
    g.wait_for_timeout(200)
    g.keyboard.press("Escape")
    if g.locator("#panel .goback, #panel .close").count() and g.locator("#panel:visible").count():
        g.evaluate("document.activeElement.blur()")
    g.wait_for_timeout(1500)
    g.keyboard.press("Shift+X")
    shot("gone-ask")
    must(g.evaluate("document.activeElement.textContent") == "Cancel", "Enter would leave")
    b.status = "watching"
    g.locator("dialog[open]").get_by_role("button", name="Leave", exact=True).click()
    shot("gone")
    must(t.host_left and t.host in t.watchers, "leaving ended the role")
    b.sim = None
    b.ws = None
    g.get_by_role("button", name="Go back").click()
    g.wait_for_timeout(800)
    t.set_online(t.host, True, s.now)
    b.sim = s
    b.push()
    shot("back")
    must("settings" in t.watch_view(t.host, s.now)["you"]["can"] and g.locator("#room:visible").count(), "not back as host")
    t.command(t.host, {"type": "transfer", "person": t.watcher(digest("Ines")).id}, s.now)
    b.push()
    shot("given")
    bad += [f"{size} host: {x}" for x in b.errs]
    b.b.close()
    return bad


def back(pw, size, out):
    """The first page for who waits, and for who left and may sit down again; and the button of who watches after a seat."""
    bad = []
    asks = [{"terms": "squid:30:8", "game": "squid", "amount": 30, "squids": 8, "most": 240}, {"terms": "card:15:0", "game": "card", "amount": 15, "squids": 0, "most": 75}, {"terms": "streak:20:0", "game": "streak", "amount": 20, "squids": 0, "most": None}]
    sides, stack = {"cents": False, "games": asks}, {"stack": 1840, "cents": False}
    for what, more in (("waiting", {"status": "pending", "sides": sides, "back": stack}), ("again", {"status": "none", "seat": "free", "sides": sides, "back": stack}), ("again-plain", {"status": "none", "seat": "free", "back": stack})):
        b = Browser(pw, size, seated=False, status=more.pop("status"), more=more)
        b.g.wait_for_timeout(400)
        b.g.screenshot(path=out / f"{size}-back-{what}.png")
        first, box = b.g.locator("#say-do button").first, b.g.locator("#s-say").bounding_box()
        if what != "waiting" and (first.inner_text() != "Take your seat again" or first.bounding_box()["y"] + first.bounding_box()["height"] > b.h):
            bad.append(f"{size} back {what}: the button is {first.inner_text()} or out of sight")
        if box["height"] > b.h or b.g.evaluate("document.documentElement.scrollWidth>innerWidth"):
            bad.append(f"{size} back {what}: longer than the screen")
        if "sides" in more:
            row = b.g.locator(".sidelines summary").first
            row.click()
            if not b.g.locator(".sidelines details[open] p:visible").count() or row.bounding_box()["height"] < 44:
                bad.append(f"{size} back {what}: a side game does not open")
            b.g.screenshot(path=out / f"{size}-back-{what}-open.png")
        bad += [f"{size} back: {x}" for x in b.errs]
        b.b.close()
    b = Zero(pw, size)
    s, g = Sim(n=4), b.g
    s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now)
    b.play(s)
    s.t.command(s.ids[0], {"type": "watch"}, s.now)
    b.push()
    g.wait_for_timeout(700)
    g.screenshot(path=out / f"{size}-back-watching.png")
    g.locator(".seatme", has_text="Take your seat again").click()
    g.wait_for_timeout(500)
    if not b.me().id in s.t.people:
        bad.append(f"{size} back: the button did not seat them: {b.sent[-1:]}")
    bad += [f"{size} back: {x}" for x in b.errs]
    b.b.close()
    return bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("/tmp/check-watch"))
    p.add_argument("--size", choices=SIZES)
    p.add_argument("--only", choices=["table", "beside", "host", "back"])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else SIZES:
            found = [x for name, part in (("table", look), ("beside", beside), ("host", host), ("back", back)) if a.only in (None, name) for x in part(pw, size, a.out)]
            print(f"{size}: {len(found)} problems", flush=True)
            bad += found
    print("\n".join(dict.fromkeys(bad)))
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
