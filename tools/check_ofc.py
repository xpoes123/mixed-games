"""Pictures and checks of open-face Chinese on the real page, on five sizes, with two and three players, and a whole hand played with the pointer.

    PYTHONPATH=$PWD python tools/check_ofc.py --out out [--size small,laptop] [--only name] [--workers 1]
"""
import argparse
import itertools
import json
import random
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import check_table  # noqa: E402
from check_table import Browser, Sim  # noqa: E402
from poker import bots, ofc  # noqa: E402
from poker.server import digest, parse  # noqa: E402
from poker.table import SeatRequest  # noqa: E402

check_table.MORE.update({"small": (360, 560), "phone": (390, 664), "side": (740, 360), "tablet": (820, 1100), "laptop": (1366, 768), "uhd": (3840, 2160)})
SIZES = ("small", "phone", "side", "tablet", "laptop", "uhd")

CHECK = """() => {
  const bad = [], root = document.querySelector('.ofc'), W = innerWidth, H = innerHeight, box = e => e.getBoundingClientRect(), seen = e => { const r = box(e); return r.width && getComputedStyle(e).visibility !== 'hidden'; };
  if (!root || root.hidden) return ['the rows are not there'];
  const base = box(root), all = (q) => [...root.querySelectorAll(q)].filter(seen), name = e => e.className + ' ' + (e.closest('[data-seat]')?.dataset.seat ?? '') + ' ' + (e.textContent || '').slice(0, 24);
  const meet = (a, b, m = 1) => { const p = box(a), q = box(b); return Math.min(p.right, q.right) - Math.max(p.left, q.left) > m && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > m; };
  for (const e of all('.card, button, header, header b, header em, .row3 > p, .say3')) { const r = box(e); if (r.left < -1 || r.right > W + 1 || r.top < base.top - 1 || r.bottom > H + 1) bad.push('off the screen: ' + name(e)); }
  const parts = [...all('.slot3 > .card, .mine3 .row3:not([data-row="0"]), .others3 .row3:not([data-row="0"]), header, .sums3, .set3, .say3, .out3, .suits3'), ...[...document.querySelectorAll('.pills button')].filter(seen)];
  const kin = (a, b) => a.contains(b) || b.contains(a) || a.closest('.hand3') && b.closest('.hand3') || a.matches('.card') && b.matches('.card') && a.closest('.row3') && a.closest('.row3') === b.closest('.row3');
  parts.forEach((a, i) => parts.slice(i + 1).forEach(b => { if (meet(a, b, 2) && !kin(a, b)) bad.push(`${name(a)} lies on ${name(b)}`); }));
  for (const e of all('header b, header span, .row3 > p, .say3, .sums3 b, .set3')) if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' && !(e.matches('header b') && e.textContent.length > 9) && !/^Waiting for .{9}/.test(e.textContent)) bad.push('cut: ' + name(e));
  for (const e of document.querySelectorAll('.pills button')) { const r = box(e); if (seen(e) && (e.scrollWidth > e.clientWidth + 1 || r.right > W || r.bottom > H)) bad.push('cut: ' + e.textContent); }
  for (const e of all('.set3, .sums3')) if (box(e).height < 43) bad.push('low button');
  const felt = root.querySelector('.felt3'), f = box(felt), bend = parseFloat(felt.style.borderRadius) * f.width / felt.offsetWidth; // every row lies on the felt, inside its round corners too
  for (const r of all('.row3')) { const L = [...r.querySelectorAll('.slot3')].map(box), b = L[0], z = L.at(-1);
    for (const [x, y] of [[b.left, b.top], [z.right, b.top], [b.left, b.bottom], [z.right, b.bottom]]) { const dx = Math.max(f.left + bend - x, x - f.right + bend, 0), dy = Math.max(f.top + bend - y, y - f.bottom + bend, 0); if (x < f.left || x > f.right || y < f.top || y > f.bottom || Math.hypot(dx, dy) > bend + 1) { bad.push('off the felt: row ' + r.dataset.row + ' of ' + name(r)); break; } } }
  for (const b of all('.board3')) { const m = [...b.querySelectorAll('.row3')].map(r => { const s = [...r.querySelectorAll('.slot3')].map(box); return (s[0].left + s.at(-1).right) / 2; }); if (Math.max(...m) - Math.min(...m) > 1) bad.push('the rows are not a pyramid'); }
  for (const t of all('.mine3 .row3 > p')) if (box(t).right > f.right + 1) bad.push('over the rail: ' + name(t));
  const own = all('.mine3 .slot3')[0], small = all('.others3 .slot3')[0], low = document.querySelector('.notice') ? 28 : 36, up = all('.hand3 .picked')[0], back = all('.mine3 .row3').at(-1), hand = all('.hand3:not(.was, .rest) .card');
  if (up && back && box(up).top - box(back).bottom < box(own).height * .2) bad.push('the lifted card is only ' + (box(up).top - box(back).bottom).toFixed(0) + ' from your rows');
  if (own && box(own).width < low) bad.push('your cards are ' + box(own).width.toFixed(0) + ' wide');
  if (small && box(small).width < 24) bad.push('their cards are ' + box(small).width.toFixed(0) + ' wide');
  hand.forEach((c, i) => { const n = hand[i + 1], w = n && box(n).left > box(c).left ? box(n).left - box(c).left : box(c).width; if (w < 25) bad.push('a card to set shows only ' + w.toFixed(0)); });
  // no tag lies over a rank, a suit, what a joker was, or another word, and each can be read
  const pen = document.createElement('canvas').getContext('2d'), zoom = e => e.currentCSSZoom ?? 1, tags = all('.row3 > p, header em');
  const word = (r, css, t, z) => { pen.font = `${css.fontWeight} ${css.fontSize} ${css.fontFamily}`; const m = pen.measureText(t), base = r.top + r.height / 2 + z * (m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2; return { left: r.left, right: r.right, top: base - z * m.actualBoundingBoxAscent, bottom: base + z * m.actualBoundingBoxDescent }; };
  const marks = all('.slot3 > .card').flatMap(c => { const r = box(c), s = c.dataset.stands, css = getComputedStyle(c, '::after'), L = [...c.querySelectorAll('.f path')].map(e => [c.code + ' suit', box(e)]);
    for (const e of c.querySelectorAll('.r')) L.push([c.code + ' rank', word(box(e), getComputedStyle(e), e.textContent, zoom(e))]);
    if (s) { const z = zoom(c), h = parseFloat(css.lineHeight) * z; L.push([c.code + ' as ' + s, word({ left: r.left, right: r.right, top: r.bottom - parseFloat(css.paddingBottom) * z - h, height: h }, css, s, zoom(c))]); }
    return L; });
  const over = (p, q) => Math.min(p.right, q.right) - Math.max(p.left, q.left) > .5 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > .5;
  for (const t of tags) {
    const r = box(t), size = parseFloat(getComputedStyle(t).fontSize) * zoom(t), least = root.classList.contains('big3') ? 13 : 11;
    if (size < least - .01) bad.push(`a tag of ${size.toFixed(1)} px, ${least} is the least: ` + name(t));
    for (const [what, q] of marks) if (over(r, q)) bad.push(`${name(t)} covers ${what} by ${(Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top)).toFixed(1)}`);
    for (const e of [...tags, ...all('header b, header span, .sums3 b, .sums3 span')]) if (e !== t && over(r, box(e))) bad.push(`${name(t)} covers ${name(e)}`);
  }
  if (document.documentElement.scrollWidth > W) bad.push('the page is wider than the screen');
  return [...new Set(bad)];
}"""


def table(n=3, seed=1, jokers=False, land=None, cents=False, stacks=None, chat=()):
    """Everybody dealt in, person 0 is you. `land`: seat -> cards in Fantasyland."""
    random.seed(seed)
    s = Sim(n, "nlhe", stacks=stacks, cents=cents, **({"blinds": (10, 20)}))
    t = s.t
    t.ofc, t.ofc_point, t.ofc_jokers, t.choice = "only", 0, jokers, "off"
    t.hand = None
    t.ofc_last, t.history, t.log = None, [], []
    t.fantasy = {s.ids[k]: v for k, v in (land or {}).items()}
    t.button = (n - 1) if n > 1 else 0
    for i in range(n):
        t.people[s.ids[i]].stack = (stacks or [2000] * n)[i]
    t.next_at = s.now
    t.tick(s.now)
    assert t.deal_now, "no hand of open-face"
    return s


def setter(s, pid, rng):
    v = s.t.view_for(pid, s.now)
    s.t.command(pid, bots.ofc_set({**v, "ofc": v["ofc"]}, rng, 3), s.now)


def run(s, until, rng=None, skip=()):
    """Everybody sets as a bot does until `until(deal)`."""
    rng = rng or random.Random(5)
    while s.t.deal_now and not until(s.t.deal_now):
        d = s.t.deal_now
        s.now += 1
        if d.to_act is not None:
            setter(s, s.t._actor().id, rng)
        else:
            left = [p for p in s.t.passing if p not in skip]
            if not left:
                return s
            setter(s, left[0], rng)
    return s


def my_turn(s, number):
    me = s.t.people[s.ids[0]].seat
    return run(s, lambda d: d.round == number and d.to_act == me)


def scenes():
    for n in (2, 3):
        yield f"first-{n}", lambda n=n: my_turn(table(n), 1)
        yield f"wait-{n}", lambda n=n: run(table(n, seed=4), lambda d: d.round == 3 and d.to_act != 0)
        yield f"later-{n}", lambda n=n: my_turn(table(n, seed=2), 4)
        yield f"last-{n}", lambda n=n: my_turn(table(n, seed=3, jokers=True), 5)
        yield f"done-{n}", lambda n=n: run(table(n, seed=6), lambda d: False)
        yield f"land-{n}", lambda n=n: run(table(n, seed=7, jokers=True, land={0: 17}), lambda d: d.round == 3)
    yield "them-3", lambda: my_turn(table(3, seed=8, land={1: 15, 2: 14}), 3)
    yield "landdone-3", lambda: run(table(3, seed=9, jokers=True, land={1: 17, 2: 16}), lambda d: False)
    yield "broke-3", lambda: run(table(3, seed=9, jokers=True, land={1: 17, 2: 16}, stacks=[60, 2000, 90]), lambda d: False)
    yield "cents-3", lambda: run(table(3, seed=10, stacks=[1234567, 987654, 34500]), lambda d: False)


def live(pw, size, out):
    """A hand with taps and by dragging, to its end, as a person would, and how long the page and the bots need for it."""
    b, bad, rng = Browser(pw, size), [], random.Random(11)
    s = b.sim = table(3, seed=11)
    g = b.g
    b.push()
    g.wait_for_selector(".ofc:not([hidden])")
    g.wait_for_timeout(700)
    began, rounds = time.time(), 0

    def place(n, row, how):
        card = g.locator(".hand3 .card").nth(n)
        to = g.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.bounding_box()  # on a card of this round a tap takes it back
        z = (to["x"] + to["width"] / 2, to["y"] + to["height"] / 2)
        lifted = lambda: card.evaluate("e => e.matches('.picked')")
        if how == "keys":
            for _ in range(9):
                if lifted(): break
                g.keyboard.press("ArrowRight")
            g.keyboard.press(str(row + 1))
        else:
            r = card.bounding_box()
            a = (r["x"] + r["width"] * .3, r["y"] + r["height"] * .25)
            if how == "drag":
                g.mouse.move(*a); g.mouse.down(); g.mouse.move((a[0] + z[0]) / 2, (a[1] + z[1]) / 2, steps=3)
                one = g.locator(".card.held").bounding_box()
                s.now += 1; b.push(); g.wait_for_timeout(60)  # news from the table while the card hangs on the pointer
                if not g.locator(".card.held").count():
                    bad.append(f"{size} live: news from the table takes the card off the pointer")
                    g.mouse.up()
                    return
                g.mouse.move(*z, steps=3)
                two = g.locator(".card.held").bounding_box()
                if abs(two["x"] - one["x"] - (z[0] - a[0]) / 2) > 2 or abs(two["y"] - one["y"] - (z[1] - a[1]) / 2) > 2:
                    bad.append(f"{size} live: the card does not go with the pointer")
                g.mouse.up()
            elif how == "box":
                g.mouse.click(*z)
                if g.locator(f".mine3 [data-row='{row}'] .here3").count() != 1:
                    bad.append(f"{size} live: a tap on a box does not pick it")
                g.mouse.click(*a)
            else:
                if not lifted():
                    g.wait_for_timeout(330)  # the hand has moved together
                    r = card.bounding_box()
                    g.mouse.click(r["x"] + r["width"] * .3, r["y"] + r["height"] * .25)
                g.mouse.click(*z)
        g.wait_for_timeout(60 if how == "tap" else 330)

    while s.t.deal_now:
        d = s.t.deal_now
        if d.to_act != 0:
            s.now += 1
            setter(s, s.t._actor().id, rng)
            b.push()
            g.wait_for_timeout(300)
            continue
        want = bots.ofc_set(s.view(0), rng, 6)
        cards = [f["card"] for f in s.view(0)["ofc"]["mine"]["cards"]]
        how = ("tap", "drag", "keys", "box")[rounds % 4]
        if g.locator(".hand3 .picked, .here3").count():
            bad.append(f"{size} live: something is picked before a tap")
        for row, name in enumerate(("front", "middle", "back")):
            for k in want[name]:
                labels = g.eval_on_selector_all(".hand3 .card", "L => L.map(e => e.code)")
                place(labels.index(cards[k]), row, how)
        if rounds == 0:
            g.screenshot(path=out / f"live-placed-{size}.png")
        g.wait_for_timeout(300)
        if not g.is_visible(".set3"):
            bad.append(f"{size} live: no Set after round {d.round}'s cards were placed")
            break
        before = len([m for m in b.sent if m["type"] == "ofc_set"])
        if how == "keys":
            g.keyboard.press("Enter")
        else:
            g.click(".set3")
        g.wait_for_timeout(450)
        sent = [m for m in b.sent if m["type"] == "ofc_set"]
        if len(sent) != before + 1 or any(sorted(sent[-1][x]) != sorted(want[x]) for x in ("front", "middle", "back")):
            bad.append(f"{size} live: what was sent is not what was placed, by {how} in round {d.round}: {sent[before:]} for {want}, {cards}")
            break
        rounds += 1
    if s.t.deal_now:  # it could not be played on
        g.screenshot(path=out / f"live-stuck-{size}.png")
        b.b.close()
        return bad
    took, began = time.time() - began, time.time()
    g.wait_for_function("() => [...document.querySelectorAll('.sums3')].some(e => !e.hidden && /You (win|lose|break)/.test(e.textContent))", timeout=11000)
    told, given = time.time() - began, ofc.show_time(s.t.ofc_last)
    print(f"{size} live: {rounds} rounds in {took:.0f} s, the end told in {told:.1f} s of {given:.1f}")
    if told > given + 3:  # a busy machine is slower
        bad.append(f"{size} live: the end takes {told:.1f} s, {given:.1f} were counted")
    g.wait_for_timeout(800)
    bad += [f"{size} live: {x}" for x in g.evaluate(CHECK) + b.errs]
    g.screenshot(path=out / f"live-done-{size}.png")
    b.b.close()
    return bad


def quick(pw, size, out):
    """A round of three cards is a card and a row, twice, and Set, also with both in one row, and a tap takes a card back."""
    b, bad = Browser(pw, size), []
    s = b.sim = my_turn(table(3, seed=14), 2)
    b.push()
    g = b.g
    g.locator(".hand3 .card").first.wait_for()
    g.wait_for_timeout(900)
    if g.locator(".hand3 .picked, .here3").count():
        bad.append(f"{size} quick: something is picked before a tap")
    row = max(range(3), key=lambda r: (3, 5, 5)[r] - len(s.t.deal_now.boards[0]["rows"][r]))
    r = g.locator(f".mine3 [data-row='{row}']").bounding_box()
    at = (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
    for _ in range(2):
        g.locator(".hand3 .card").first.click()
        g.mouse.click(*at)
        g.wait_for_timeout(330)  # the hand moves together
    g.wait_for_timeout(700)
    if g.locator(".mine3 .card.move").count() != 2 or not g.is_visible(".set3"):
        bad.append(f"{size} quick: a card and a row, twice, do not set two cards")
    else:
        bad += [f"{size} quick: {x}" for x in g.evaluate(CHECK)]
        g.screenshot(path=out / f"quick-{size}.png")
        g.locator(".mine3 .card.move").last.click()
        g.wait_for_timeout(350)
        if g.locator(".mine3 .card.move").count() != 1 or g.is_visible(".set3") or g.locator(".hand3 .card.picked").count() != 1:
            bad.append(f"{size} quick: a tap does not take a card back")
        g.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
        g.wait_for_timeout(350)
        g.click(".set3")
        g.wait_for_timeout(300)
        if len([m for m in b.sent if m["type"] == "ofc_set"]) != 1:
            bad.append(f"{size} quick: Set did not send it")
    b.b.close()
    return bad + [f"{size} quick: {x}" for x in b.errs]


def keys(pw, out):
    """The first cards by keyboard alone, a foul on purpose, and taking it back."""
    b, bad = Browser(pw, "laptop"), []
    s = b.sim = my_turn(table(2, seed=12), 5)
    b.push()
    g = b.g
    g.locator(".hand3 .card").first.wait_for()
    g.wait_for_timeout(1200)
    g.keyboard.press("ArrowRight")  # nothing is picked by itself
    g.keyboard.press(next(str(r + 1) for r in (1, 2, 0) if len(s.t.deal_now.boards[0]["rows"][r]) < (3, 5, 5)[r]))
    try:
        g.wait_for_function("() => document.querySelectorAll('.mine3 .card.move').length === 1", timeout=5000)  # a busy machine is slower
    except Exception:
        bad.append("keys: the first card did not go into its row")
    g.keyboard.press("Backspace")
    g.wait_for_timeout(300)
    if g.locator(".mine3 .card.move").count():
        bad.append("keys: Backspace did not take it back")
    b.b.close()
    return bad


def foul(pw, size, out):
    """A sure foul is said before it is set."""
    b = Browser(pw, size)
    s = b.sim = table(2, seed=13)
    d = s.t.deal_now
    s = b.sim = my_turn(s, 1)
    d = s.t.deal_now
    top = ["Ah", "Ad", "As", "2c", "7d"]
    for place, code in zip(d.boards[0]["hand"], top):
        other = d.deck["cards"].index(code)
        d.deck["cards"][place], d.deck["cards"][other] = d.deck["cards"][other], d.deck["cards"][place]
    b.push()
    g = b.g
    g.wait_for_timeout(1000)
    for code, row in zip(top, (0, 0, 0, 1, 1)):
        g.locator(".hand3 .card").nth(g.eval_on_selector_all(".hand3 .card", "L => L.map(e => e.code)").index(code)).click(position={"x": 10, "y": 20})
        g.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
        g.wait_for_timeout(230)
    words, label = g.inner_text(".say3"), g.text_content(".set3")
    g.screenshot(path=out / f"foul-{size}.png")
    bad = [f"{size} foul: {x}" for x in g.evaluate(CHECK) + b.errs]
    if g.locator(".mine3 .card.move").count() != 5:
        bad.append(f"{size} foul: the five cards are not all in their rows")
    if "foul" in words or "foul" in label:
        bad.append(f"{size} foul: three aces in front can still be beaten by a better middle, and it says foul")
    found = None
    for seed in range(100, 300):  # and one that cannot be saved any more
        s = my_turn(table(2, seed=seed), 5)
        v = s.view(0)["ofc"]
        have, new = [[f["card"] for f in r] for r in next(p for p in v["players"] if p["seat"] == 0)["rows"]], [f["card"] for f in v["mine"]["cards"]]
        room = [r for r in range(3) for _ in range((3, 5, 5)[r] - len(have[r]))]
        for x, y in itertools.permutations(range(3), 2):
            rows = [[*r] for r in have]
            rows[room[0]].append(new[x])
            rows[room[1]].append(new[y])
            if ofc.is_foul(rows) and not ofc.is_foul(have):
                found = new[x], new[y], room
        if found:
            break
    b.sim = s
    b.push()
    g.wait_for_timeout(1000)
    for code, row in zip(found, found[2]):
        labels = g.eval_on_selector_all(".hand3 .card", "L => L.map(e => e.code)")
        if not g.locator(".hand3 .card").nth(labels.index(code)).evaluate("e => e.matches('.picked')"):
            g.locator(".hand3 .card").nth(labels.index(code)).click(position={"x": 10, "y": 20})
        g.locator(f".mine3 [data-row='{row}'] .slot3:not(:has(.card))").first.click()
        g.wait_for_timeout(230)
    g.wait_for_function("()=>![...document.querySelectorAll('.card')].some(e => e.getAnimations().some(a => a.playState == 'running'))")  # on a slow machine they still fly
    if "foul" not in g.inner_text(".say3") or "foul" not in g.text_content(".set3"):
        bad.append(f"{size} foul: a sure foul is not said")
    if not g.locator(".mine3 .row3.wrong").count():
        bad.append(f"{size} foul: its rows are not red")
    bad += [f"{size} sure foul: {x}" for x in g.evaluate(CHECK) + b.errs]
    g.screenshot(path=out / f"surefoul-{size}.png")
    b.b.close()
    return bad


def asks(n, games=("nlhe", "plo"), house=False):
    """Between two hands, and you pick the game. With four players it is dim."""
    s = Sim(n, "nlhe")
    t = s.t
    t.ofc, t.ofc_jokers, t.choice, t.games, t.house = "on", False, "hand", list(games), house
    for _ in range(12):
        while t.hand and not t.hand.done:
            s.act("fold")
        s.now = t.next_at
        t.tick(s.now)
        if t.choosing and t.choosing["person"] == s.ids[0]:
            return s
        if t.choosing:
            t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, s.now)
    raise AssertionError("you were never asked")


SEEN = """() => { const bad = [], W = innerWidth, H = innerHeight, q = document.querySelector('.question');
  if (!q || q.hidden) return ['nobody is asked'];
  for (const e of q.querySelectorAll('button, label, span')) { const r = e.getBoundingClientRect(); if (!r.width) continue; if (r.left < -1 || r.right > W + 1 || r.bottom > H + 1 || r.top < 0) bad.push('off the screen: ' + e.textContent); if (e.matches('button') && e.scrollWidth > e.clientWidth + 1) bad.push('cut: ' + e.textContent); if (e.matches('button') && !e.closest('p') && r.height < (H < 500 ? 32 : H < 600 ? 36 : 40)) bad.push('low: ' + e.textContent); }
  return bad; }"""


def around(pw, size, out):
    """Where it is picked, set up and read again, and what somebody sees who watches."""
    b, bad = Browser(pw, size), []
    g = b.g

    def shot(name, found=()):
        bad.extend(f"{size} {name}: {x}" for x in [*found, *b.errs])
        b.errs.clear()
        g.screenshot(path=out / f"{name}-{size}.png")

    s = b.sim = asks(3, ("nlhe", "plo", "sohe", "tictac", "drawmaha"), True)
    b.push()
    g.wait_for_selector(".question:not([hidden])", timeout=11000)
    g.wait_for_timeout(500)
    shot("pick", g.evaluate(SEEN))
    g.click(".question [data-t='q-ofc']")
    g.wait_for_timeout(200)
    shot("picked", g.evaluate(SEEN))
    g.click(".question button:has-text('Jokers')")
    g.wait_for_timeout(600)
    g.click(".question .deal")
    g.wait_for_timeout(500)
    if not any(m["type"] == "ofc_open" and m["jokers"] for m in b.sent):
        bad.append(f"{size} pick: it was not asked for")
    s.now = s.t.next_at
    s.t.tick(s.now)
    if not s.t.deal_now:
        bad.append(f"{size} pick: it was not dealt")
    run(s, lambda d: False)
    b.push()
    g.wait_for_timeout(6500)
    b.b.close()

    b = Browser(pw, size)
    g = b.g
    v = asks(4)
    b.sim = v
    b.push()
    g.wait_for_selector(".question:not([hidden])", timeout=11000)
    g.wait_for_timeout(400)
    dim = g.locator(".question [data-t='q-ofc']")
    shot("four", [*g.evaluate(SEEN), *([] if "2 or 3 players" in dim.inner_text() else ["it does not say why it cannot be picked"])])

    b.sim = s
    b.push()
    g.wait_for_timeout(1000)
    g.keyboard.press("l")
    try:
        g.wait_for_selector(".rounds button", state="attached", timeout=20000)  # the end is told first
    except Exception:
        pass
    g.wait_for_timeout(500)
    shot("ledger")
    line = g.locator(".rounds button").last
    if line.count():
        line.scroll_into_view_if_needed(timeout=3000)
        line.click()
        g.wait_for_timeout(500)
        shot("replay", g.evaluate("() => [...document.querySelectorAll('.dealbox .card, .dealbox button')].filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > innerWidth + 1); }).map(e => 'off the screen in the hand from before')"))
        g.keyboard.press("Escape")
    else:
        bad.append(f"{size} ledger: the hand from before is not there")
    g.keyboard.press("Escape")
    g.wait_for_timeout(500)
    g.locator("#nav-settings:visible, #nav-table:visible").first.click()
    g.wait_for_timeout(500)
    if g.locator("#tab-settings").is_visible():
        g.locator("#tab-settings").click()
    g.wait_for_timeout(300)
    g.locator("#panel .sections button:has-text('Host')").click()
    g.wait_for_timeout(300)
    g.evaluate("document.querySelectorAll('#view-settings details').forEach(d => d.open = true)")
    field = g.locator("#view-settings h3:text-is('Open-face')").first
    field.evaluate("e => e.scrollIntoView({ block: 'start' })")
    g.wait_for_timeout(200)
    shot("settings")
    b.b.close()

    b = Browser(pw, size)
    g = b.g
    s = b.sim = run(table(3, seed=8, land={1: 15}), lambda d: d.round == 4)
    s.t.request(digest("w"), parse(SeatRequest, {"name": "Uma", "watch": True}), None, s.now)
    s.t.command(s.t.host, {"type": "approve", "request": list(s.t.requests)[-1]}, s.now)
    who, version = s.t.watcher(digest("w")).id, s.version + 100
    s.view = lambda i=0: {**json.loads(json.dumps(s.t.state_for(who, s.now))), "type": "state", "now": int(s.now * 1000), "version": version}
    b.push()
    g.wait_for_timeout(1200)
    shot("watch", [*g.evaluate(CHECK), *(["called You"] if "You" in g.inner_text(".ofc") else [])])
    b.b.close()
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--size")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=1)  # there is one browser at a time anyway
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad, version, sizes = [], 0, a.size.split(",") if a.size else SIZES
    with sync_playwright() as pw:
        for size in sizes:
            if a.only in ("", "live"):
                bad += live(pw, size, a.out)
            if a.only in ("", "quick"):
                bad += quick(pw, size, a.out)
            if a.only in ("", "foul"):
                bad += foul(pw, size, a.out)
            if a.only in ("", "around"):
                bad += around(pw, size, a.out)
        if a.only in ("", "keys"):
            bad += keys(pw, a.out)
        for size in sizes if a.only not in ("live", "quick", "keys", "foul", "around") else ():
            b = Browser(pw, size)
            for name, make in scenes():
                if a.only and not name.startswith(a.only):
                    continue
                s = b.sim = make()
                version += 1
                b.still({**s.view(0), "version": version}, 250)
                b.g.wait_for_timeout(500)
                found = b.g.evaluate(CHECK) + b.errs
                b.errs.clear()
                b.g.screenshot(path=a.out / f"{name}-{size}.png")
                bad += [f"{size} {name}: {x}" for x in found]
            b.b.close()
    print(*bad, sep="\n")
    print(f"{len(bad)} problems")


if __name__ == "__main__":
    main()
