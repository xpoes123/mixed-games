"""Matches of open-face beside the game, in real browsers against a server it starts itself: a challenge at a table, a third player, the end by the stop loss, and a table with nothing else.
`rows` needs no server: one hand after another with fouls, jokers, royalties, Fantasyland, long names and high points, from the first cards to the end of the match. No card may move by a pixel in a hand.
`tale`, as it: how the end is told, step by step.
Pictures of every moment on five sizes, and nothing over anything else on any of them.

    ~/code/games/games/venv/bin/python tools/check_openface.py [--out DIR] [--port N, else a free one] [rows] [tale] [table] [three] [alone]
"""
import argparse
import asyncio
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from playwright.async_api import async_playwright, expect

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
sys.path += [str(p) for p in Path(__file__).resolve().parent.parent.glob(".venv/lib/python3*/site-packages")]
import e2e  # noqa: E402
from e2e import DESKTOP, ROOT, World  # noqa: E402
from ports import free_port  # noqa: E402

SIZES = {"small": (360, 560), "phone": (390, 664), "side": (740, 360), "tablet": (820, 1100), "laptop": (1366, 768)}
ROWS = re.search(r'CHECK = """(.*?)"""', (ROOT / "tools/check_ofc.py").read_text(), re.S)[1]  # of the rows themselves
AROUND = """() => {
  const bad = [], W = innerWidth, H = innerHeight, box = e => e.getBoundingClientRect(), seen = e => { const r = box(e); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const root = document.querySelector('#openface'), what = e => `${e.tagName} ${e.className} "${(e.textContent || '').slice(0, 30)}"`, all = q => [...root.querySelectorAll(q)].filter(seen);
  for (const e of all('header a, header h1, .btn, .stops, .after, .calls section, .door > *')) { const r = box(e); if (r.left < -1 || r.right > W + 1 || r.top < -1 || r.bottom > H + 1 && !e.closest('.door')) bad.push('off the screen: ' + what(e)); if (e.matches('.btn, h1, a') && e.scrollWidth > e.clientWidth + 1) bad.push('cut: ' + what(e)); }
  const parts = [root.querySelector(':scope > header'), ...all('.stops, .calls, .after, .door, .ofc')], inside = all('.ofc .card, .ofc header, .ofc .row3 > p, .ofc .sums3 > *');
  for (const a of all('.after > *')) for (const b of inside) { const p = box(a), q = box(b); if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 1 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 1) bad.push('over each other: ' + what(a) + ' / ' + what(b)); }
  parts.forEach((a, i) => parts.slice(i + 1).forEach(b => { if (a.matches('.after, .ofc') && b.matches('.after, .ofc')) return; const p = box(a), q = box(b); if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 1 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 1) bad.push('over each other: ' + what(a) + ' / ' + what(b)); }));
  for (const e of all('.btn')) if (box(e).height < 43) bad.push('low button: ' + what(e));
  if (document.documentElement.scrollWidth > W) bad.push('wider than the screen');
  return [...new Set(bad)];
}"""
found: list[str] = []


class Server:
    env: dict
    log: str

    def start(self) -> None:
        with open(self.log, "a") as log:
            self.running = subprocess.Popen([str(ROOT / ".venv/bin/python"), "-m", "poker.server"], cwd=ROOT, env=self.env, stdout=log, stderr=log)

    def stop(self) -> None:
        self.running.terminate()
        self.running.wait(15)


SERVER = Server()


async def look(p, page, name: str, out: Path) -> None:
    """The same moment on every size, and back to its own."""
    for size, (w, h) in SIZES.items():
        await page.set_viewport_size({"width": w, "height": h})
        await page.wait_for_timeout(350)
        await page.screenshot(path=out / f"{name}-{size}.png")
        rows = await page.evaluate(ROWS) if await page.locator("#openface .ofc:visible").count() else []
        found.extend(f"{name} {size}: {x}" for x in [*rows, *(await page.evaluate(AROUND) if await page.locator("#openface").count() else [])])
    await page.set_viewport_size(p.view)


def mine(p) -> dict | None:
    o = p.state["you"].get("openface")
    return o and next((m for m in (p.state["openface"] or {"matches": []})["matches"] if m["match"] == o["match"]), None)


LOSES: set[str] = set()  # who sets their best cards in front, so that they foul


async def set_one(p, page) -> None:
    from poker import bots
    m = mine(p)
    have, me = m["hand"]["mine"], next(x for x in m["hand"]["players"] if x["person"] == p.state["you"]["id"])
    want = bots.ofc_set({"ofc": m["hand"], "you": {**p.state["you"], "seat": me["seat"]}, "people": p.state["people"]}, random.Random(), 3)
    if p.name in LOSES:
        places = sorted((k for n in ("front", "middle", "back") for k in want[n]), key=lambda k: "23456789TJQKAX".index(have["cards"][k]["card"][0]), reverse=True)
        room = [n - len(r) for n, r in zip((3, 5, 5), me["rows"])]
        want = {n: [places.pop(0) for _ in range(min(room[i], len(places)))] for i, n in enumerate(("front", "middle", "back"))}
    await expect(page.locator(".hand3 .card")).to_have_count(len(have["cards"]), timeout=10_000)
    await asyncio.sleep(.5)
    for row, name in enumerate(("front", "middle", "back")):
        for k in want[name]:
            there = await page.locator(".hand3 .card").evaluate_all("L => L.map(e => e.code)")
            await page.locator(".hand3 .card").nth(there.index(have["cards"][k]["card"])).click(position={"x": 10, "y": 18})
            await page.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
            await asyncio.sleep(.22)
    await page.locator(".set3").click()
    await p.until("the cards to count", lambda s: not (x := mine(p)) or not x["hand"]["mine"] or not x["hand"]["mine"]["now"] or x["hand"]["mine"]["round"] != have["round"], 8)


async def hand(pages: dict, shots=None, then=None) -> None:
    """One hand to its end. pages: {player: their page of the match}. shots: {round: name} to take pictures of the first one's page. then: {round: what else to do before the first one sets}."""
    first, end = next(iter(pages)), time.monotonic() + 240
    number, shots = mine(first)["number"], dict(shots or {})
    while (m := mine(first)) and m["number"] == number and m["running"]:
        assert time.monotonic() < end, "the hand does not end"
        p = next((p for p in pages if (x := mine(p)) and x["running"] and (x["hand"]["mine"] or {}).get("now")), None)
        if not p:
            await asyncio.sleep(.05)
            continue
        if p is first and (name := shots.pop(mine(p)["hand"]["mine"]["round"], None)):
            await shots_of(first, pages[first], name)
        if p is first and (do := (then or {}).pop(mine(p)["hand"]["mine"]["round"], None)):
            await do()
            continue
        await set_one(p, pages[p])


async def shots_of(p, page, name):
    await look(p, page, name, OUT)


def even(p) -> None:
    assert sum(x["net"] for x in p.state["ledger"]) == 0, "the ledger does not add up"


async def challenge(a, b, stop: int, shots: bool):
    """a taps b's seat and asks; b accepts in the notice, whose press opens the tab."""
    who = b.state["you"]["id"]
    await a.until("the other one to be there", lambda s: any(x["id"] == who and x["connected"] for x in s["people"]))
    await a.page.get_by_role("button", name=re.compile(f"challenge {b.name} to open-face", re.I)).click()
    button = a.page.get_by_role("button", name="Challenge to open-face")
    await expect(button).to_be_visible()
    if shots:
        await a.page.screenshot(path=OUT / "seat-menu.png")
    await button.click()
    d = a.page.locator("dialog[open]")
    await d.get_by_label("Stop loss in points").fill(str(stop))
    if shots:
        await look(a, a.page, "ask", OUT)
    await d.get_by_role("button", name="Challenge").click()
    await b.until("the challenge", lambda s: s["you"]["openface"]["asks"])
    if shots:
        await look(b, b.page, "asked", OUT)
    row = b.page.locator(".notice", has_text="challenges you")
    await expect(row).to_be_visible(timeout=10_000)
    await asyncio.sleep(.45)
    await row.get_by_role("button", name="Look").click()
    await expect(b.page.locator("dialog[open]")).to_contain_text("a point, stop loss")
    if shots:
        await look(b, b.page, "terms", OUT)
    async with b.ctx.expect_page() as opened:
        await b.page.locator("dialog[open]").get_by_role("button", name="Accept").click()
    theirs = await opened.value
    await asyncio.sleep(.6)  # the notice ignores presses for its first 0.4 s
    async with a.ctx.expect_page() as opened:
        await a.page.locator(".notice", has_text=re.compile("open-face match is on|Your turn at open-face")).get_by_role("button", name=re.compile("Open it|Go there")).click()
    return await opened.value, theirs


def listen(p, page) -> None:
    page.on("pageerror", lambda e: p.problems.append(f"match page: {e2e.clean(e)}"))
    page.on("console", lambda m: m.type == "error" and p._console(m))


async def poker(people, on: asyncio.Event) -> None:
    """The game at the table goes on by itself: whoever is to act there calls."""
    while True:
        await on.wait()
        for p in people:
            try:
                await p.act()
            except Exception:  # the page is being loaded, or the server is away
                pass
        await asyncio.sleep(.3)


async def table(w: World) -> str:
    a, b, c = people = [await w.person(n) for n in ("Ann", "Ben", "Cleo")]
    w.code = (await a.api("/tables", {"title": "Test", "name": "Ann", "stack": 1000, "pin": "135790", "games": ["nlhe"], "stakes": {"small_blind": 5, "big_blind": 10}}))["code"]
    await a.page.goto(f"/t/{w.code}")
    await a.until("the first state", lambda s: True)
    for p in (b, c):  # Ben will bring in 1,100 at most, so exactly a stop loss of 20 points at 5 is left
        await p.api(f"/t/{w.code}/request", {"name": p.name, "stack": 1000, "pin": "246802", **({"limit": 1100} if p is b else {})})
        await a.until("the request", lambda s: s["requests"])
        await w.approve(a, p.name)
        await p.page.goto(f"/t/{w.code}")
        await p.until("the first state", lambda s: True)
    await w.notice(a, "players are ready", "Start")
    await asyncio.gather(*(p.until("cards", lambda s: s["hand"]) for p in people))
    pa, pb = await challenge(a, b, 20, True)
    for p, page in ((a, pa), (b, pb)):
        listen(p, page)
    await asyncio.gather(*(p.until("the first hand", lambda s, p=p: mine(p)) for p in (a, b)))
    held = a.state["you"]["held"]
    assert held == 20 * 5, f"{held} held"
    LOSES.add("Ben")
    await look(a, a.page, "table-meanwhile", OUT)
    await a.page.keyboard.press("a")
    await expect(a.page.locator("#panel")).to_contain_text("Your match")
    await look(a, a.page, "games-tab", OUT)
    await a.page.keyboard.press("Escape")
    first_poker, on = a.state["hand"]["hand"], asyncio.Event()
    on.set()
    game = asyncio.create_task(poker(people, on))
    pc = await c.ctx.new_page()
    listen(c, pc)
    await pc.goto(f"/t/{w.code}/openface")
    await expect(pc.get_by_role("button", name="Ask to join")).to_be_visible(timeout=10_000)
    await look(c, pc, "door", OUT)
    await pc.get_by_role("button", name="Watch Ann and Ben").click()
    await expect(pc.locator(".ofc")).to_be_visible()
    await look(c, pc, "watching", OUT)

    async def again() -> None:
        """Loaded anew in the middle: the same hand, the same cards."""
        was = mine(a)["hand"]
        await pa.reload()
        await expect(pa.locator(".hand3 .card")).to_have_count(3, timeout=10_000)
        shown = await pa.locator(".mine3 .card").count()
        assert shown == sum(len(r) for x in was["players"] if x["person"] == a.state["you"]["id"] for r in x["rows"]), "not all cards are back"

    async def restart() -> None:
        was = mine(a)["hand"]
        on.clear()
        await asyncio.sleep(.5)
        SERVER.stop()
        await pa.wait_for_timeout(2500)
        await pa.screenshot(path=OUT / "server-away.png")
        for p in people:
            p.state = None
        SERVER.start()
        await asyncio.gather(*(p.until("the server again", lambda s: s["people"], 30) for p in people))
        now = mine(a)["hand"]
        assert (now["hand"], now["mine"]["cards"], now["players"]) == (was["hand"], was["mine"]["cards"], was["players"]), "another hand after the restart"
        await expect(pa.locator("#offline")).to_be_hidden(timeout=15_000)
        on.set()

    pages = {a: pa, b: pb}
    await hand(pages, {1: "first", 3: "third"}, {2: again, 4: restart})
    even(a)
    n = 1
    while mine(a):
        await a.until("a hand", lambda s: not mine(a) or mine(a)["running"], 30)
        if mine(a):
            if n == 1:
                await look(a, pa, "second", OUT)
            await hand(pages)
            n += 1
        assert n < 25, "nobody reaches the stop loss"
    await pa.wait_for_timeout(8000)
    over = a.state["openface"]["matches"][-1]
    lost = -min(x["net"] for x in over["people"])
    line = next(x for x in b.state["ledger"] if x["name"] == "Ben")
    assert over["over"]["why"] == "stop" and lost >= 100, f"{over['over']}, lost {lost}"
    assert line["bought_in"] == 1000 + lost and line["beside"] == {"openface": -lost}, f"{line} after losing {lost}"
    even(a)
    assert not a.state["you"]["held"] and not b.state["you"]["held"], "still held"
    await look(a, pa, "over", OUT)
    await look(b, pb, "over-lost", OUT)
    await expect(pa.locator("h1")).to_have_text("Match over")
    await expect(pa.locator(".stops")).to_contain_text("Ben reached the stop loss")
    assert a.state["hand"]["hand"] != first_poker, "the poker game stood still"
    # with three: Cleo is asked together with Ann, on the page of the match, and one of three reaches the stop loss for all
    LOSES.clear()
    await pa.get_by_role("button", name="Play again").click()
    past = pb.locator(".calls section").get_by_role("button", name="Accept")  # his limit is used up, and only he is told
    if lost > 0:
        await past.click()
        await expect(pb.locator("#toast")).to_contain_text(re.compile("That is past your (own )?limit"), timeout=5000)
        await pb.screenshot(path=OUT / "too-small.png")
        assert "limit" not in await pa.locator("#openface").inner_text()
        await pb.locator(".calls section").get_by_role("button", name="No thanks").click()
    await a.until("no challenge", lambda s: not s["you"]["openface"]["sent"])
    await pc.reload()
    await pc.get_by_label("Ben").uncheck()
    await pc.get_by_role("button", name="Play with Ann", exact=True).click()
    d = pc.locator("dialog[open]")
    await d.get_by_role("button", name="Challenge").click()
    await pa.locator(".calls section").get_by_role("button", name="Accept").click()
    await a.until("a match with Cleo", lambda s: mine(a))
    pages = {a: pa, c: pc}
    await hand(pages)
    await pa.locator(".after").get_by_role("button", name="Leave the match").click()
    await a.until("the end", lambda s: not mine(a))
    await pa.wait_for_timeout(8000)
    await look(a, pa, "left", OUT)
    game.cancel()
    # the ledger says what of it was open-face, and a turn at poker shows on the page of the match
    await a.page.bring_to_front()
    await a.page.keyboard.press("l")
    await expect(a.page.locator("#panel")).to_contain_text("at open-face")
    await look(a, a.page, "ledger", OUT)
    await a.page.keyboard.press("Escape")
    even(a)
    pages[b] = pb
    end = time.monotonic() + 40
    while not (turn := next((x for x in people if x.state.get("legal")), None)):
        assert time.monotonic() < end, "nobody has a turn at the table"
        await asyncio.sleep(.1)
    await expect(pages[turn].locator("header a")).to_have_text("Your turn", timeout=10_000)
    await look(turn, pages[turn], "poker-turn", OUT)
    return f"{n} hands, {lost} lost with a stop loss of 100"


async def three(w: World) -> str:
    """Three from the start, one hand to its end, on five sizes."""
    a, b, c = people = await w.table("Ann", "Ben", "Cleo", views=(DESKTOP, DESKTOP, DESKTOP), start=False)
    pages = {}
    for p in people:
        pages[p] = await p.ctx.new_page()
        listen(p, pages[p])
        await pages[p].goto(f"/t/{w.code}/openface")
    await a.until("everybody", lambda s: all(x["connected"] for x in s["people"]))
    await pages[a].get_by_role("button", name="Play with Ben and Cleo").click()
    d = pages[a].locator("dialog[open]")
    await d.get_by_label("Stop loss in points").fill("10")
    await d.get_by_label("Two jokers").check()
    await d.get_by_role("button", name="Challenge").click()
    for p in (b, c):
        await pages[p].locator(".calls section").get_by_role("button", name="Accept").click()
    await a.until("the first hand", lambda s: mine(a))
    n = 0
    while mine(a):
        await a.until("a hand", lambda s: not mine(a) or mine(a)["running"], 30)
        if mine(a):
            await hand(pages, {1: "three-first", 4: "three-fourth"} if not n else None)
            n += 1
            even(a)
            if n == 1:
                await expect(pages[a].locator(".after")).to_be_visible(timeout=12_000)  # the end is told
                await look(a, pages[a], "three-end", OUT)
    return f"{n} hands with three"


async def alone(w: World) -> str:
    a, b = await w.person("Ann"), await w.person("Ben", {"width": 390, "height": 844})
    await a.page.goto("/")
    for size, (x, y) in SIZES.items():
        await a.page.set_viewport_size({"width": x, "height": y})
        await a.page.wait_for_timeout(200)
        await a.page.screenshot(path=OUT / f"front-{size}.png")
    await a.page.set_viewport_size(DESKTOP)
    await a.page.get_by_role("button", name="Play open-face").click()
    d = a.page.locator("dialog[open]")
    await d.get_by_label("Your name", exact=True).fill("Ann")
    await d.get_by_label("A point is worth").fill("2")
    await d.get_by_label("Stop loss in points").fill("10")
    await d.get_by_label("6-digit PIN").fill("135790")
    await look(a, a.page, "new", OUT)
    await d.get_by_role("button", name="Open the table").click()
    await a.page.wait_for_url("**/openface")
    w.code = a.page.url.split("/")[-2]
    await a.until("the first state", lambda s: True)
    await expect(a.page.get_by_role("button", name="Copy the link for your friends")).to_be_visible()
    await look(a, a.page, "alone", OUT)
    await b.page.goto(f"/t/{w.code}")
    await b.page.get_by_role("button", name="Take a seat").click()
    await b.page.locator("#ask").get_by_label("Your name", exact=True).fill("Ben")
    await look(b, b.page, "ask-in", OUT)
    await b.page.get_by_role("button", name="Ask for a seat").click()
    await a.page.locator(".calls section", has_text="Ben wants to come in").get_by_role("button", name="Let in").click()
    await b.page.wait_for_url("**/openface")
    await a.page.get_by_role("button", name="Play with Ben").click()
    await b.page.locator(".calls section").get_by_role("button", name="Accept").click()
    await asyncio.gather(*(p.until("the first hand", lambda s, p=p: mine(p)) for p in (a, b)))
    n = 0
    while mine(a):
        await a.until("a hand", lambda s: not mine(a) or mine(a)["running"], 30)
        if mine(a):
            await hand({a: a.page, b: b.page})
            n += 1
            even(a)
    await a.page.wait_for_timeout(8000)
    await look(a, a.page, "alone-over", OUT)
    await a.page.get_by_role("button", name="Close").click()
    await a.page.get_by_role("button", name="Results and who pays whom").click()
    d = a.page.locator("dialog[open]")
    if any(x["net"] for x in a.state["ledger"]):
        await d.get_by_label("Paid").check()
        await a.until("the payment", lambda s: s["payments"])
        await expect(d.locator("li.paid")).to_have_count(1)
        await look(a, a.page, "settled", OUT)
    await d.get_by_role("button", name="Close").click()
    await a.page.get_by_role("button", name="End the game").click()
    await a.page.locator("dialog[open]").get_by_role("button", name="End the game").click()
    await a.page.wait_for_url(re.compile(r"/t/[\w-]+$"))
    await expect(a.page.locator("#over")).to_contain_text("Ann", timeout=10_000)
    await a.page.screenshot(path=OUT / "results.png")
    await a.page.get_by_role("button", name="Open this game again").click()
    await a.page.wait_for_url("**/openface")
    return f"{n} hands without a poker game"


# ---- rows: a match whose states are made here

PLACES = """() => { const z = [...document.querySelectorAll('.ofc .row3')].map(r => [`${r.closest('.mine3') ? 'your' : 'their'} row ${r.dataset.row}`, r]); z.push(['the felt', document.querySelector('.felt3')]);
  const cards = [...document.querySelectorAll('.ofc .row3 .card:not(.move)')].map(c => ['card ' + c.place, c.parentElement]);
  return Object.fromEntries([...z, ...cards].map(([n, e], i) => { const r = e.getBoundingClientRect(); return [n.startsWith('card') ? n : n + ' ' + i, [r.left, r.top, r.width, r.height]]; })); }"""


def scene(people: int, jokers=False, land=None, fouls=(), long=False, stop=100, point=5, number=1):
    """A match of `people`, you are the first. land: {person: cards}. fouls: who sets their best cards in front. Gives {moment: state}."""
    from check_table import Sim
    from poker import bots
    s = Sim(people)
    t, ids = s.t, s.ids
    if long:
        for i, name in enumerate(("Wilhelmina Longworth", "Bartholomew Williams", "Maximiliane Hohenau")[:people]):
            t.people[ids[i]].name = name
    t.openface = True
    t.command(ids[0], {"type": "openface_ask", "to": ids[1:], "terms": {"point": point, "stop": stop, "jokers": jokers}}, s.now)
    ask = t.openface_game["asks"][-1]["id"]
    if land:
        real, t._face_deal = t._face_deal, lambda m, now: (m["fantasy"].update({ids[k]: n for k, n in land.items()}), real(m, now))
    for p in ids[1:]:
        t.command(p, {"type": "openface_answer", "ask": ask, "ok": True}, s.now)
    if land:
        del t._face_deal
    rng, out = random.Random(number), {}

    def see() -> dict:
        s.version += 1
        return json.loads(json.dumps({**t.state_for(ids[0], s.now), "type": "state", "now": int(s.now * 1000), "version": s.version}))

    out["first"] = see()
    while (m := t.openface_game["matches"][-1])["deal"]:
        pid = next(iter(m["until"]))
        v = next(x for x in t.view_for(pid, s.now)["openface"]["matches"] if x["match"] == m["id"])
        have, seat = v["hand"]["mine"], m["people"].index(pid)
        move = bots.ofc_set({"ofc": v["hand"], "you": {"seat": seat}}, rng, 3)
        move.pop("type")
        if ids.index(pid) in fouls:
            left = [n - len(r) for n, r in zip((3, 5, 5), next(x for x in v["hand"]["players"] if x["seat"] == seat)["rows"])]
            best = sorted((k for n in ("front", "middle", "back") for k in move[n]), key=lambda k: "23456789TJQKAX".index(have["cards"][k]["card"][0]), reverse=True)
            move.update({n: [best.pop(0) for _ in range(min(left[i], len(best)))] for i, n in enumerate(("front", "middle", "back"))})
        if pid == ids[0]:
            out[f"turn-{have['round']}"] = see()
        t.command(pid, {"type": "openface_set", "match": m["id"], **move}, s.now)
        if pid == ids[0]:
            out["set"] = see()
    out["end"] = see()
    return out


SCENES = {"plain-2": {"people": 2}, "plain-3": {"people": 3}, "jokers-2": {"people": 2, "jokers": True, "fouls": (1,), "number": 2}, "jokers-3": {"people": 3, "jokers": True, "fouls": (2,), "number": 3},
          "foul-2": {"people": 2, "fouls": (0,)}, "foul-3": {"people": 3, "fouls": (0, 1), "stop": 10}, "land-2": {"people": 2, "land": {0: 17}, "jokers": True}, "land-3": {"people": 3, "land": {0: 14, 1: 17}, "jokers": True},
          "names-3": {"people": 3, "long": True, "land": {1: 16}, "stop": 10, "point": 1000}, "over-2": {"people": 2, "fouls": (1,), "stop": 10}}


async def rows(browser, only: str = "") -> str:
    import mimetypes
    from urllib.parse import urlparse
    seen, tags = 0, 0
    for name, how in SCENES.items():
        if only and not name.startswith(only):
            continue
        states, now = scene(**how), {}
        shapes = {k: v for k, v in states.items()}

        async def files(route):
            path = urlparse(route.request.url).path
            f = ROOT / "poker/static" / (path.removeprefix("/static/") if path.startswith("/static/") else "openface.html")
            await (route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "font/woff2") if f.is_file() else route.fulfill(status=204))

        def socket(ws):
            now["ws"] = ws
            ws.on_message(lambda x: json.loads(x)["type"] == "ping" and ws.send(json.dumps({"type": "pong", "t": json.loads(x)["t"], "now": now["state"]["now"]})))
            ws.send(json.dumps(now["state"]))

        for size, (w, h) in SIZES.items():
            ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1)
            await ctx.route("**/*", files)
            page = await ctx.new_page()
            page.on("pageerror", lambda e: found.append(f"{name}: {e}"))
            await page.route_web_socket(re.compile("/ws$"), socket)
            now["state"] = shapes["first"]
            await page.goto("http://table.test/t/" + "x" * 16 + "/openface")
            await page.wait_for_selector(".ofc:visible")
            await page.evaluate("document.fonts.ready")
            places: dict = {}

            async def still(moment: str) -> None:
                """Nothing that was there before may have moved, not by a tenth of a pixel."""
                for k, v in (await page.evaluate(PLACES)).items():
                    was = places.setdefault(k, (moment, v))
                    if off := max(abs(x - y) for x, y in zip(was[1], v)):
                        found.append(f"{name} {size}: {k if not k.startswith('card') else 'a card'} {'moves' if off > .05 else 'is off'} by {off:.1f} px from {was[0]} to {moment}")

            for moment, state in shapes.items():
                now["state"] = state
                now["ws"].send(json.dumps(state))
                if moment != "end":
                    await page.wait_for_timeout(200)
                    await page.wait_for_function("() => !document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().duration < 1500)")  # the cards have flown
                    if moment.startswith("turn") and (moment == "turn-5" or moment == "turn-0"):  # all of yours set, and the last one still to be sent
                        for _ in range(13):
                            if await page.locator(".set3:visible").count():
                                break
                            free = page.locator(".mine3 .slot3:not(:has(.card))").last
                            await free.click()
                            await page.wait_for_timeout(30)
                        await page.wait_for_timeout(400)
                    await still(moment)
                else:
                    if name in ("plain-2", "plain-3"):
                        for k in range(20):  # while it is told
                            await page.wait_for_timeout(400)
                            await still(f"{k * .4:.1f} s into the end")
                    else:
                        await page.wait_for_selector(".ofc.over3")
                        await page.evaluate("Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange'))")
                        await page.wait_for_timeout(700)
                        await page.wait_for_selector(".sums3:visible")
                    await still("the end")
                if moment in ("first", "turn-0", "turn-5", "end", "set"):
                    small = "your cards are 3[45] wide" if size == "side" and "land" in name else "-"  # a phone on its side with two lines of cards to set
                    found.extend(f"{name}-{moment} {size}: {x}" for x in [*await page.evaluate(ROWS), *await page.evaluate(AROUND)] if not re.fullmatch(small, x))
                    await page.screenshot(path=OUT / f"{name}-{moment}-{size}.png")
                    seen += 1
                    tags += await page.locator(".row3 > p:not(:empty)").count()
            await ctx.close()
    return f"{seen} moments measured, {tags} tags"


# ---- tale: how the end is told

def ending(hands, land=None, jokers=False, point=5, stop=100, watch=False):
    """A match in which these hands come to their end: {"first": two cards of yours still to be set, "end"}. hands: for each, you first, "front | middle | back". land: {person: cards}, who was in Fantasyland."""
    from check_table import Sim
    from poker.ofc import Deal
    n = len(hands)
    s = Sim(n + watch)
    t, ids = s.t, s.ids
    t.openface = True
    you = ids[n if watch else 0]
    t.command(ids[0], {"type": "openface_ask", "to": ids[1:n], "terms": {"point": point, "stop": stop, "jokers": jokers}}, s.now)
    for p in ids[1:n]:
        t.command(p, {"type": "openface_answer", "ask": t.openface_game["asks"][-1]["id"], "ok": True}, s.now)
    m = t.openface_game["matches"][-1]
    m["button"] = -1
    t._face_deal(m, s.now)
    d, at = Deal.load(m["deal"]), 0
    m["fantasy"] = {ids[k]: v for k, v in (land or {}).items()}
    for k, text in enumerate(hands):
        rows = [r.split() if isinstance(r, str) else r for r in (text.split("|") if isinstance(text, str) else text)]
        for r in rows:
            for i, code in enumerate(r):  # the deck lies as it has to
                j = d.deck["cards"].index(code)
                d.deck["cards"][at], d.deck["cards"][j] = d.deck["cards"][j], d.deck["cards"][at]
                r[i], at = at, at + 1
        d.boards[k].update(rows=rows, hand=[], dead=[], fantasy=(land or {}).get(k, 0))
    d.round, d.log = 5, []
    last = d.boards[0]
    d.to_act = None if last["fantasy"] else 0
    last["hand"] = [last["rows"][1].pop(), last["rows"][2].pop(), 51] if d.to_act == 0 else [*(i for r in last["rows"] for i in r), 51]
    if d.to_act is None:
        last["rows"] = [[], [], []]
    m["deal"], m["until"], m["acted"] = d.dump(), {ids[0]: s.now + 60}, ids[:n]
    out = {}
    for moment in ("first", "end"):
        s.version += 1
        out[moment] = json.loads(json.dumps({**t.state_for(you, s.now), "type": "state", "now": int(s.now * 1000), "version": s.version}))
        if moment == "first":
            move = {"front": [], "middle": [0], "back": [1]} if d.to_act == 0 else {"front": [0, 1, 2], "middle": [3, 4, 5, 6, 7], "back": [8, 9, 10, 11, 12]}
            t.command(ids[0], {"type": "openface_set", "match": m["id"], "hand": d.id, "round": d.round_of(0), **move}, s.now)
    return out


TALES = {
    "win": dict(hands=["Qs 5h 5d | 3s 3h 7d 7c Tc | Ks Kh Kd 6c 9c", "2d 4h Ad | 5s 5c 6h 6d Ts | Qh Qc Jc Js 9h"]),
    "foul": dict(hands=["6s 6h Ad | 2s 3h 4d 5c 6c | Kh Jh 8h 5h 2h", "Ks Kd 4c | 9s 9d 7c Td Jc | As Ac Qd Qc 3c"]),
    "own-foul": dict(hands=["Ks Kd 4c | 9s 9d 7c Td Jc | 8s 8c Qd Jd 3c", "6s 6h Ad | 2s 3h 4d 5c 6c | Kh Jh 8h 5h 2h"]),
    "both-foul": dict(hands=["Ks Kd 4c | 9s 9d 7c Td Jc | 8s 8c Qd Jd 3c", "As Ad 4h | 2s 3h 4d 5c 7h | Th Jh 8h 5h 2d"]),
    "three": dict(hands=["7s 7h Ad | 4s 4h 9c 9h Tc | Kh Jh 8h 5h 2h", "8s 8d Kc | 5s 6s 7d 8c 9d | Qs Qh Qd 3c 3h", "2c 6h Jd | Ts Th 5d 5c Ks | As Ac Jc Js 6d"]),
    "land": dict(hands=["Qs Qh 5d | Ks Kh 7d 7c Tc | Ad Jd 9d 6d 3d", "2s 4h Jh | 5s 5c 8h 8d Ts | Ah Ac 4c 6s 9h"]),
    "stay": dict(hands=["9s 9h 9d | Ks Kh Kd 7c Tc | 3s 4s 5s 6s 7s", "Qd 4h Jh | 5c 5h 8h 8d Ts | Ah Ac 4c 6d 9c"], land={0: 14}),
    "tie-3": dict(hands=["Qs 5h 5d | 3s 3h 7d 7c Tc | Ks Kh 4d 6c 9c", "Qh 5s 5c | 3d 3c 7s 7h Th | Kd Kc 4s 6d 9d", "2s 4h Jd | Ts Js Ad 8h 2d | Qd Qc 6s 9h Ah"]),
    "jokers-3": dict(hands=["Ks X1 7h | As Ah 8d 8c 2c | Td Th Tc 4s 4d", "3s 3d Js | 6s 6h 7d Jc 2h | 9s 9h 9d 5c X2", "Ad Qh Qc | Jd Jh 4c 8s 2s | 5s 5h 5d 7c 9c"], jokers=True, land={2: 15}),
    "stop": dict(hands=["2s 4h Jd | 5s 5c 8h 8d Ts | Qh Qc Jc Js 9h", "As Ah 6h | Ks Kh Kd 7c Tc | 3s 4s 6s 7s 9s"], stop=10, point=1000),
    "watched": dict(hands=["7s 7h Ad | 4s 4h 9c 9h Tc | Kh Jh 8h 5h 2h", "8s 8d Kc | 5s 6s 7d 8c 9d | Qs Qh Qd 3c 3h"], watch=True),
}
SEEN = """() => Object.fromEntries([...document.querySelectorAll('.ofc .board3')].map(b => [b.querySelector('header b').textContent, { says: b.querySelector('header').hidden ? null : b.querySelector('header span').textContent, tag: b.querySelector('header em').textContent,
  rows: [...b.querySelectorAll('.row3')].map(r => ({ tags: [...r.querySelectorAll('p b')].map(e => e.textContent), name: r.querySelector('p span')?.textContent ?? '', dim: r.classList.contains('dusk'), lit: r.classList.contains('lit') })) }]))"""
END = """() => { const e = document.querySelector('.ofc').cloneNode(true); e.querySelectorAll('.chip3').forEach(x => x.remove()); e.querySelectorAll('.veil[hidden]').forEach(x => x.replaceChildren()); e.querySelectorAll('[class]').forEach(x => x.setAttribute('class', [...x.classList].sort().join(' '))); const say = x => x.nodeType === 3 ? x.data : `<${x.nodeName} ${[...x.attributes].filter(a => a.value || a.name === 'hidden').map(a => `${a.name}=${a.value}`).sort().join(' ')}>${[...x.childNodes].map(say).join('')}`; return [...e.childNodes].map(say).join('\\n'); }"""
number = lambda t: int(re.sub(r"[^\d-]", "", t.replace("\u2212", "-")) or 0)


async def opened(browser, states, view, calm=False, late=False, clock=True):
    """The page of the match with states that were made here. Gives (its context, page, a way to send the end)."""
    import mimetypes
    from urllib.parse import urlparse
    w, h = view
    now = {"state": states["end" if late else "first"]}

    async def files(route):
        path = urlparse(route.request.url).path
        f = ROOT / "poker/static" / (path.removeprefix("/static/") if path.startswith("/static/") else "openface.html")
        await (route.fulfill(body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or "font/woff2") if f.is_file() else route.fulfill(status=204))

    def socket(ws):
        now["ws"] = ws
        ws.on_message(lambda x: json.loads(x)["type"] == "ping" and ws.send(json.dumps({"type": "pong", "t": json.loads(x)["t"], "now": now["state"]["now"]})))
        ws.send(json.dumps(now["state"]))

    ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 900 else 1, reduced_motion="reduce" if calm else "no-preference")
    await ctx.route("**/*", files)
    page = await ctx.new_page()
    page.on("pageerror", lambda e: found.append(f"tale: {e}"))
    await page.route_web_socket(re.compile("/ws$"), socket)
    if clock:
        await page.clock.install()
    await page.goto("http://table.test/t/" + "x" * 16 + "/openface")
    if await page.evaluate("document.querySelector('.ofc').hidden"):
        await page.get_by_role("button", name=re.compile("^Watch ")).click()
    await page.wait_for_selector(".ofc:visible")
    await page.evaluate("document.fonts.ready")

    def end():
        now["state"] = states["end"]
        now["ws"].send(json.dumps(states["end"]))
    return ctx, page, end


QUIET = "() => !document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().duration < 1500)"


async def tale(browser, only: str = "") -> str:
    """Every step of the end, one by one with a clock that stands: the points on the plates and on the tags against tests/ofc_simple.py, no card moved, nothing over a rank, a suit or each other.
    Then the same end by a tap, a key, less motion, coming late and playing it again, and how long it takes by a real clock."""
    sys.path.append(str(ROOT / "tests"))
    import ofc_simple
    from poker.ofc import show_time
    steps_seen, took = 0, []
    for name, how in TALES.items():
        if only and name not in only.split(","):
            continue
        states = ending(**how)
        table = next(m for m in states["end"]["openface"]["matches"])
        hand_, me = table["hand"], states["end"]["you"]["id"]
        who = ["You" if p["person"] == me else p["name"] for p in hand_["players"]]
        hands = [[[f["card"] for f in r] for r in p["rows"]] for p in hand_["players"]]
        want, ends = ofc_simple.told(hands), {}
        for size, view in SIZES.items():
            where = f"tale {name} {size}"
            ctx, page, end = await opened(browser, states, view)
            await page.wait_for_function(QUIET)
            before = await page.evaluate(PLACES)
            await page.clock.pause_at(await page.evaluate("Date.now() + 1000"))
            steps = await page.evaluate("async h => (await import('/static/ofctell.js')).story(h).steps", {**hand_, "players": [{**p, "result": {**p["result"], "next": 0 if table["over"] else p["result"]["next"]}} for p in hand_["players"]]})
            left = list(want)
            end()
            await page.wait_for_selector(".ofc.over3")
            total = None
            for i, x in enumerate(steps):
                await page.clock.run_for(1 if not i else round(steps[i - 1]["s"] * 1000))
                if x["at"] == "chips":  # the numbers run
                    await page.clock.run_for(500)
                    x["s"] -= .5
                await page.wait_for_function(QUIET)
                saw, here = await page.evaluate(SEEN), f"{where} {i} {x['at']} {x['row'] if x['row'] is not None else ''}"
                if x["at"] in ("row", "extra", "scoop"):
                    part, row, total = left.pop(0)
                    if (part, row) != (x["at"], x["row"]):
                        found.append(f"{here}: {part} {row} was to come")
                for k, n in enumerate(who):
                    b, shown = saw[n], sum(number(t) for r in saw[n]["rows"] for t in r["tags"])
                    if x["at"] == "chips":
                        if b["says"] is not None and number(b["says"].replace("Even", "0")) != hand_["players"][k]["result"]["net"]:
                            found.append(f"{here}: {n} has {b['says']}")
                    elif total and b["says"] is not None and number(b["says"]) != total[k]:
                        found.append(f"{here}: {n} has {b['says']}, not {total[k]}")
                    scoop = 0 if left or not want or want[-1][0] != "scoop" else want[-1][2][k] - (want[-2][2][k])
                    if total and shown + scoop != total[k]:
                        found.append(f"{here}: the tags of {n} make {shown}, not {total[k] - scoop}")
                    if x["at"] == "scoop" and scoop > 0 and number(b["tag"]) != scoop:
                        found.append(f"{here}: {b['tag']} for {scoop}")
                if total and "You" in who and x["at"] not in ("chips",) and number((await page.inner_text(".sums3 b")).split("\u00d7")[0]) != total[who.index("You")]:
                    found.append(f"{here}: the middle says {await page.inner_text('.sums3 b')}")
                after = await page.evaluate(PLACES)
                if off := max((abs(p - q) for k in before for p, q in zip(before[k], after[k])), default=0):
                    found.append(f"{here}: a card moves by {off:.2f} px")
                found.extend(f"{here}: {y}" for y in [*await page.evaluate(ROWS), *await page.evaluate(AROUND)] if not (size == "side" and "land" in how and re.fullmatch("your cards are 3[45] wide", y)))
                await page.screenshot(path=OUT / f"tale-{name}-{size}-{i:02}-{x['at']}{'' if x['row'] is None else x['row']}.png")
                steps_seen += 1
            await page.clock.run_for(1000)
            await page.wait_for_function(QUIET)
            ends[size] = await page.evaluate(END)
            await page.screenshot(path=OUT / f"tale-{name}-{size}-end.png")
            if name in ("three", "land", "own-foul") and "You" in who:  # once more, and it stays as it was
                await page.locator(".sums3").click()
                await page.get_by_role("button", name="Show it again").click()
                await page.clock.run_for(900)
                if await page.evaluate(END) == ends[size]:
                    found.append(f"{where}: it is not shown again")
                if not await page.locator(".after:visible").count():
                    found.append(f"{where}: showing it again hides what one can do")
                await page.clock.run_for(8000)
                await page.wait_for_function(QUIET)
                if await page.evaluate(END) != ends[size]:
                    found.append(f"{where}: another end after showing it again")
            await ctx.close()
            for way in ("tap", "key", "late", "calm") if size in ("phone", "side", "laptop") else ():
                ctx, page, end = await opened(browser, states, view, calm=way == "calm", late=way == "late")
                if way != "late":
                    await page.clock.pause_at(await page.evaluate("Date.now() + 1000"))
                    end()
                    await page.wait_for_selector(".ofc.over3")
                    await page.clock.run_for(1100)
                    if way == "tap":
                        await page.locator(".ofc").click(position={"x": view[0] // 2, "y": 80})
                    elif way == "key":
                        await page.keyboard.press("Enter")
                    else:
                        if moving := await page.evaluate("() => document.getAnimations().filter(a => !(a instanceof CSSTransition) || a.transitionProperty !== 'opacity' && !/color/.test(a.transitionProperty)).map(a => `${a.transitionProperty ?? a.animationName ?? 'animate'} of ${a.effect.target.className}`)"):
                            found.append(f"{where}: with less motion there still moves {moving}")
                        await page.clock.run_for(8000)
                else:
                    await page.wait_for_timeout(1000)  # the faces of the cards are drawn a moment after the first state
                await page.wait_for_function(QUIET)
                if await page.evaluate(END) != ends[size]:
                    (OUT / f"end-{name}-{size}-{way}.txt").write_text(await page.evaluate(END) + "\n" + ends[size])
                    found.append(f"{where}: another end by {way}")
                if not await page.locator(".after").is_visible():
                    found.append(f"{where}: nothing to do after {way}")
                await ctx.close()
        ctx, page, end = await opened(browser, states, SIZES["laptop"], clock=False)
        await page.wait_for_function(QUIET)
        await page.evaluate("""() => { window.took = new Promise(done => { let from; const see = () => { const over = document.querySelector('.ofc.over3'), f = document.querySelector('.after'); if (over) from ??= performance.now(); if (over && !f.hidden && f.style.visibility !== 'hidden') done(performance.now() - from); else requestAnimationFrame(see); }; see(); }); }""")
        end()
        ms, given = await page.evaluate("window.took"), show_time(hand_) * 1000
        given -= 700 * bool(table["over"] and any(p["result"]["next"] for p in hand_["players"]))
        took.append(f"{name} {ms / 1000:.1f} s")
        if not -60 < ms - given < 500:
            found.append(f"tale {name}: takes {ms:.0f} ms, {given:.0f} were counted")
        await ctx.close()
    return f"{steps_seen} steps measured. By a real clock: {', '.join(took)}"


async def main(a) -> int:
    base, failed = f"http://127.0.0.1:{a.port}", 0
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        SERVER.env = {**os.environ, "POKER_INSECURE_COOKIES": "1", "POKER_ORIGIN": base, "POKER_PORT": str(a.port), "POKER_DB": f"{folder}/poker.db"}
        SERVER.log = f"{folder}/log"
        SERVER.start()
        try:
            await asyncio.sleep(2)
            async with async_playwright() as pw:
                browser = await pw.chromium.launch()
                try:
                    for i, step in enumerate(a.steps or ["rows", "tale", "table", "three", "alone"]):
                        if step.startswith("rows"):
                            try:
                                print(step, "ok:", await rows(browser, step[5:]))  # rows:foul for one kind of them
                            except Exception:
                                failed += 1
                                print(step, "FAILED", traceback.format_exc()[-1500:])
                            continue
                        if step.startswith("tale"):
                            try:
                                print(step, "ok:", await tale(browser, step[5:]))
                            except Exception:
                                failed += 1
                                print(step, "FAILED", traceback.format_exc()[-1500:])
                            continue
                        w = World(browser, base, step, i)
                        try:
                            print(step, "ok:", await {"table": table, "three": three, "alone": alone}[step](w))
                        except Exception:
                            failed += 1
                            print(step, "FAILED", e2e.clean("".join(x for x in traceback.format_exc().splitlines(True) if "site-packages" not in x))[-1500:])
                            for p in w.players:
                                for k, page in enumerate(p.ctx.pages):
                                    await page.screenshot(path=OUT / f"failed-{step}-{p.name}-{k}.png")
                        found.extend(x for p in w.players for x in p.problems if "ERR_CONNECTION_REFUSED" not in x)  # the restart
                        found.extend(w.leaks.problems())
                        for p in w.players:
                            await p.ctx.close()
                finally:
                    await browser.close()
        finally:
            SERVER.stop()
    print(*sorted(set(found)), f"{len(set(found))} problems", sep="\n")
    return int(bool(failed or found))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="*", metavar="rows[:scene]|tale[:hand,hand]|table|three|alone")
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/ofc/side"))
    ap.add_argument("--port", type=int, default=free_port())
    args = ap.parse_args()
    OUT = Path(args.out)
    OUT.mkdir(parents=True, exist_ok=True)
    sys.exit(asyncio.run(main(args)))
