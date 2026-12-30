"""Red or black on the real page: the hint, the box over the empty board, tap, keys and two taps, the line after the flop, who is paid, two boards, the host's setting.
  ~/code/games/games/venv/bin/python tools/check_redblack.py [--only size]   Pictures in ~/data/mixed-games/shots/redblack"""
import argparse
import json
import os
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, sync_playwright

from poker.redblack import flop_colour
from poker.table import Table

OUT = Path(os.environ.get("OUT") or Path.home() / "data/mixed-games/shots/redblack")
MINE = {"360x560": (360, 560), "360x640": (360, 640), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768), "1920x1080": (1920, 1080)}
SIZES.update(MINE)
WORDS = "()=>{const m=document.querySelector('.msg');return m&&m.classList.contains('on')?m.textContent:''}"
LIES = """()=>{const b=document.querySelector('.colours')?.getBoundingClientRect();if(!b)return ['no box'];const out=[];if(b.left<0||b.top<0||b.right>innerWidth||b.bottom>innerHeight)out.push('off the screen');
  for(const e of document.querySelectorAll('.colours button')){const r=e.getBoundingClientRect();if(r.height<43)out.push('too low to touch: '+r.height)}
  for(const e of document.querySelectorAll('.card.mine,.acts button,.bar button')){if(!e.checkVisibility())continue;const r=e.getBoundingClientRect();if(r.width&&Math.min(r.right,b.right)-Math.max(r.left,b.left)>3&&Math.min(r.bottom,b.bottom)-Math.max(r.top,b.top)>3)out.push('lies on '+e.className+' by '+Math.round(b.bottom-r.top))}return out}"""


def coming(t):
    """The colour of the flop that this deck gives when everybody calls."""
    c = Table.load(*json.loads(json.dumps(t.dump())), t.clock, 1_000_000.0)
    while c.hand and not (got := flop_colour(c.hand.view(None))):
        q = c.hand.legal()
        c.command(c._actor().id, {"type": "act", "hand": c.hand_id, "turn": c.hand.turn, "action": "check" if q["check"] else "call"}, 1_000_000.0)
    return got


def check(pw, size):
    bad, w = [], int(size.split("x")[0])
    other = {"red": "black", "black": "red"}

    def need(ok, what):
        ok or bad.append(what)

    def shot(name):
        p.g.screenshot(path=OUT / f"{size}-{name}.png")

    def table(n=6, cents=False, double=False, **sides):
        s = p.sim = Sim(n, "nlhe", stacks=[200000 if cents else 2000] * n, blinds=(50, 100) if cents else (5, 10), cents=cents, now=1_000_000.0 + 5000 * len(seen), sides={"red_black": True, **sides})
        seen.append(s); s.version = 10_000 * len(seen)
        if double:
            s.t.double = True
            while s.t.hand: s.act("fold")
            s.t._begin(s.now, [s.t.people[i] for i in s.ids], "nlhe", 0, double=True)
        p.push(); p.g.wait_for_timeout(2600)
        for _ in range(80):  # until the cards are dealt, which takes a slow machine longer
            if p.g.evaluate("()=>!document.querySelector('.tosee.flop').hidden"): break
            p.g.wait_for_timeout(100)
        return s

    def pick(s, i, colour):
        s.t.command(s.ids[i], {"type": "red_black", "hand": s.t.hand_id, "colour": colour}, s.now)

    def to_flop(s):
        while not s.t.hand.view(None)["board"]: s.passive(); p.push(); p.g.wait_for_timeout(120)

    def words(part, what, ms=4000):
        for _ in range(ms // 100):
            if part in (got := p.g.evaluate(WORDS)): return True
            p.g.wait_for_timeout(100)
        bad.append(f"{what}: {part!r} is not said, but {got!r}")

    seen, p = [], Browser(pw, size, mobile=w < 900)
    try:
        s = table()
        words("empty board", "the hint"); shot("hint")
        need(not p.g.locator(".colours").count(), "a box that nobody asked for")
        p.g.wait_for_timeout(5200)
        need(not p.g.evaluate(WORDS), "the hint stays"); shot("nothing")
        p.g.keyboard.press("Shift+R"); p.g.wait_for_timeout(500)
        at = p.g.evaluate("()=>{const r=document.querySelector('.colours').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}")
        p.g.keyboard.press("Escape"); p.g.wait_for_timeout(100)
        need(not p.g.locator(".colours").count(), "Escape leaves it open")
        tap = (lambda: p.g.touchscreen.tap(*at)) if w < 900 else (lambda: p.g.mouse.click(*at))
        tap(); p.g.wait_for_timeout(600)
        need(p.g.locator(".colours").count() == 1, "a tap on the board opens nothing"); shot("box")
        need(p.g.evaluate("()=>document.activeElement.className") == "aim colours", "one of the colours looks chosen")
        bad.extend(f"box: {x}" for x in p.g.evaluate(LIES))
        colour = coming(s.t); n = len(p.sent)
        p.g.locator(f".colours .{colour}").click(); p.g.wait_for_timeout(500)
        need([m["type"] for m in p.sent[n:]] == ["red_black"] and s.t.colours == {s.ids[0]: colour}, f"sent {p.sent[n:]}")
        words("Nobody knows until the flop", "the pick"); shot("picked")
        p.g.wait_for_timeout(2700); tap(); p.g.wait_for_timeout(600); need("You have" in p.g.locator(".colours").inner_text(), "a second tap does not say what you have")
        need(not p.g.locator(".colours .two").count() and p.g.locator(".colours .every").count() == 1, "a second pick is offered"); shot("mine")
        bad.extend(f"mine: {x}" for x in p.g.evaluate(LIES))
        p.g.keyboard.press("Escape")
        pick(s, 1, colour); pick(s, 2, other[colour])
        to_flop(s); words(f"{colour.capitalize()}. You and Leo win 5 each", "after the flop"); shot("flop")
        while s.t.hand: s.passive(); p.push(); p.g.wait_for_timeout(300)
        words(f"{colour.capitalize()}. You and Leo win 5 each", "when it is paid", 14000); p.g.wait_for_timeout(700); shot("paid")

        s = table(cents=True, red_black_amount=1250)
        colour = coming(s.t)
        p.g.keyboard.press("Shift+R"); p.g.wait_for_timeout(500); p.g.keyboard.press("r" if colour == "red" else "b"); p.g.wait_for_timeout(300)
        need(s.t.colours == {s.ids[0]: colour}, "the keys do not pick")
        to_flop(s); words(f"{colour.capitalize()}. Nobody took the other side: your 12.50 stays", "nobody else"); shot("back")

        s = table()  # every hand: switched on with the pick, there at the next deal, off with one press, and another price stops it
        p.g.keyboard.press("Shift+R"); p.g.wait_for_timeout(500); p.g.locator(".colours .every").click(); shot("every-on"); p.g.locator(".colours .black").click()
        words("every hand", "the pick for every hand")
        need(s.t.colours_kept.get(s.ids[0], [None])[0] == "black", "the pick is not kept")
        while s.t.hand: s.act("fold")
        s.next(); p.push(); p.g.wait_for_timeout(3500)
        need(s.t.colours == {s.ids[0]: "black"}, "it is not in the next hand")
        p.g.keyboard.press("Shift+R"); p.g.wait_for_timeout(500); need("Black every hand" in p.g.locator(".colours").inner_text(), "the box does not say it"); shot("every")
        bad.extend(f"every: {x}" for x in p.g.evaluate(LIES))
        p.g.locator(".colours .switch").click(); p.g.wait_for_timeout(300); need(not s.t.colours_kept, "it does not go off")
        p.g.locator(".colours .switch").click(); p.g.wait_for_timeout(300); need(s.t.colours_kept.get(s.ids[0], [None])[0] == "black", "it does not go on again"); p.g.keyboard.press("Escape")
        s.t.red_black_amount = 25; p.push(); words("Red or black is 25 now", "another price"); shot("price")

        s = table(double=True)
        p.g.keyboard.press("Shift+R"); p.g.wait_for_timeout(400)
        need("top flop" in p.g.locator(".colours").inner_text(), "with two boards it does not say which"); shot("two-boards")
        p.g.keyboard.press("Escape")

        s = table(3)
        while s.who() != s.ids[0]: s.passive()
        while not s.t.hand.legal()["check"]:  # until it is free for this player: they have to be the big blind
            while s.t.hand: s.act("fold")
            s.next()
            while s.t.hand and s.who() != s.ids[0]: s.act("call")
        p.push(); p.g.wait_for_timeout(3500)
        n = len(p.sent); tap(); p.g.wait_for_timeout(120); tap(); p.g.wait_for_timeout(700)
        need([m.get("action") for m in p.sent[n:]] == ["check"] and not p.g.locator(".colours").count(), f"two taps do not check: {p.sent[n:]}")

        p.g.keyboard.press("s"); p.g.wait_for_timeout(400)
        p.g.get_by_role("button", name="Extras").first.click(); p.g.wait_for_timeout(400)
        row = p.g.locator(".extra", has_text="Red or black"); row.scroll_into_view_if_needed(); p.g.wait_for_timeout(300); shot("setting")
        need(row.locator("input[type=text]").get_attribute("placeholder") == "10" and row.locator(".switch").is_checked(), "the setting is not shown as it is")
        row.locator("input[type=text]").fill("25"); p.g.locator("#set-form .btn.white").click(); p.g.wait_for_timeout(500)
        need((s.t.new_settings or {"red_black_amount": s.t.red_black_amount}).get("red_black_amount") == 25, "the amount is not saved")
    except Exception as e:  # noqa: BLE001
        try: shot("FAIL")
        except Exception: pass  # noqa: BLE001, S110
        bad.append(f"{type(e).__name__} {str(e)[:500]}")
    bad.extend(p.errs)
    p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    only = ap.parse_args().only
    OUT.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in MINE:
            if only in (None, size):
                bad = check(pw, size)
                wrong += len(bad)
                print(size, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
