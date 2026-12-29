"""From pot limit to no limit, on the real page: a bet that pot limit would not have allowed is asked about once, on its own button; the call says "No limit".
  ~/code/games/games/venv/bin/python tools/check_overbet.py [--size WxH] [--out DIR]   Get 0 problems, then LOOK at the pictures."""
import argparse
import sys
import time
from pathlib import Path

from check_table import MORE, SIZES, Browser, Sim
from playwright.sync_api import sync_playwright

ALL = {**SIZES, **MORE}
WANT = ["360x560", "390x664", "740x360", "820x1100", "1366x768"]
FREE = "o5-nl"  # made at home, with the switch "No limit"
TEXT = "()=>document.querySelector('.a.raise span').innerText.replace(/\\s+/g,' ').trim()"
# the words are whole, inside the button, clear of its key and as large as words on a button have to be; nothing else moved
FITS = """()=>{const b=document.querySelector('.a.raise'),B=b.getBoundingClientRect(),bad=[],r=document.createRange();r.selectNodeContents(b);const R=r.getBoundingClientRect();
  if(R.left<B.left+2||R.right>B.right-2||R.top<B.top+1||R.bottom>B.bottom-1)bad.push(`the words leave the button: ${[R.left-B.left,B.right-R.right,R.top-B.top,B.bottom-R.bottom].map(Math.round)}`);
  if(b.scrollHeight>b.clientHeight+1||b.scrollWidth>b.clientWidth+1)bad.push('the words are cut off');if(parseFloat(getComputedStyle(b).fontSize)<13)bad.push('the words are small');
  if(document.documentElement.scrollWidth>innerWidth)bad.push('the page scrolls sideways');return bad}"""
BOX = "()=>[...document.querySelectorAll('.go .a')].filter(e=>e.getClientRects().length).map(e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)})"


def check(pw, size, out, cents, calm):
    w, h = map(int, size.split("x"))
    name = next((n for n, x in ALL.items() if tuple(x) == (w, h)), None)
    if not name: ALL[size] = MORE[size] = (w, h); name = size
    bad, need = [], lambda ok, what: ok or bad.append(what)
    s = Sim(4, "plo", cents=cents)
    t, me = s.t, s.ids[0]
    t.command(t.host, {"type": "settings", "games": ["plo", "nlhe", FREE], "choice": "hand"}, s.now)
    p = Browser(pw, name)
    p.sim, g = s, p.g
    if calm: g.emulate_media(reduced_motion="reduce")
    p.still(s.view())
    raises = lambda: [m for m in p.sent if m["type"] == "act" and m["action"] not in ("fold", "call", "check")]
    text = lambda: g.evaluate(TEXT)

    def deal(game, moving=False):
        """The next hand, to the page's own decision. moving: played as it comes, so that the call is seen."""
        while t.hand: s.act("fold") if t.hand.legal().get("fold") else s.passive()
        p.still(s.view())
        t.command(t.choosing["person"], {"type": "choose_game", "game": game, "bomb": False, "double": False}, s.now)
        while not t.hand: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
        said = ""
        if moving:
            p.push()
            g.wait_for_function("()=>!document.querySelector('.gamecall').hidden", timeout=15000)
            said = g.evaluate("()=>document.querySelector('.gamecall').innerText")
            g.wait_for_timeout(250)
            g.screenshot(path=out / f"{size}-call-{game}.png")
            g.wait_for_function("()=>document.querySelector('.gamecall').hidden", timeout=15000)
        turn()
        return said

    def turn():
        """On to where the page decides, and may raise by more than the pot."""
        while s.who() != me: s.passive()
        p.still(s.view())
        g.wait_for_timeout(500)

    def size_to(n):
        """An exact amount, typed as a player does. In cents: the words of it."""
        g.keyboard.press("Enter")
        g.locator(".exact").fill(str(n / 100 if cents else n))
        g.keyboard.press("Enter")
        g.wait_for_timeout(450)

    def limit(): return s.t.hand.legal()["raise"]

    # still pot limit: nothing is asked
    deal("plo")
    size_to(limit()["max"])
    g.keyboard.press("r")
    g.wait_for_timeout(300)
    need(len(raises()) == 1, "pot limit: the most was not sent at once")

    said = deal("nlhe", moving=True)
    need("No limit" in said, f"the call says {said!r}")
    # exactly the most of pot limit goes, and is no answer to the question
    full = limit()["pot"]
    size_to(full)
    g.keyboard.press("r")
    g.wait_for_timeout(300)
    need(len(raises()) == 2 and raises()[-1]["amount"] == full, f"the most in pot limit was held up: {text()!r}")

    said = deal("nlhe")
    full, most = limit()["pot"], limit()["max"]
    # one chip more is held
    size_to(full + 1)
    before = g.evaluate(BOX)
    g.keyboard.press("r")
    g.wait_for_timeout(120)
    need(len(raises()) == 2, "one chip more was sent at once")
    need("more than the pot" in text() and text().endswith("Press again"), f"one chip more: the button says {text()!r}")
    need(g.evaluate(BOX) == before, "the buttons moved")
    bad += [f"one chip more: {x}" for x in g.evaluate(FITS)]
    g.screenshot(path=out / f"{size}-one-more.png")
    # another amount starts over
    size_to(full + 2)
    need("Press again" not in text(), f"another amount still asks: {text()!r}")
    g.keyboard.press("r")
    g.wait_for_timeout(500)
    need(len(raises()) == 2 and "Press again" in text(), "another amount was not asked about")
    # all in, with a finger or the mouse; a double-click is one press
    size_to(most)
    b = g.locator(".a.raise")
    b.dblclick()
    g.wait_for_timeout(150)
    need(len(raises()) == 2, "a double-click sent it")
    need(text().startswith("No limit now. All in for ") and "x the pot" in text() and text().endswith("Press again"), f"all in: the button says {text()!r}")
    need("Press again" in g.locator(".ptable .live").last.text_content() or "Press again" in g.evaluate("[...document.querySelectorAll('[aria-live]')].map(e=>e.textContent).join('|')"), "it is not read out")
    bad += [f"all in: {x}" for x in g.evaluate(FITS)]
    g.screenshot(path=out / f"{size}-all-in.png")
    print(size, repr(text()), flush=True)
    # a key held down is one press as well
    g.wait_for_timeout(500)
    g.evaluate("()=>{const b=document.querySelector('.a.raise');b.focus();if(b.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',repeat:true,bubbles:true,cancelable:true})))b.click()}")
    need(len(raises()) == 2, "a key held down sent it")
    # the time runs out in between: the usual rule, and nothing of the first press
    seen = len(p.sent)
    s.now = t.next_event(s.now)
    while s.who() == me: s.now = max(s.now, t.next_event(s.now)); t.tick(s.now)
    p.push()
    g.wait_for_timeout(700)
    need(len(p.sent) == seen, f"something was sent when the time ran out: {p.sent[seen:]}")
    t.command(me, {"type": "sit_in"}, s.now) if t.people[me].sitting_out else None

    # a new turn starts over; the second press sends, and that was the last question
    deal("nlhe")
    size_to(limit()["max"])
    need("Press again" not in text(), "a new turn still asks")
    g.keyboard.press("r")
    g.wait_for_timeout(500)
    need(len(raises()) == 2 and "Press again" in text(), "all in was not asked about")
    n = limit()["max"]
    g.keyboard.press("r")
    g.wait_for_timeout(300)
    need(len(raises()) == 3 and raises()[-1]["amount"] == n, "the second press did not send it")
    while t.hand: s.act("fold") if s.who() != me and t.hand.legal().get("fold") else s.passive()
    deal("nlhe")
    size_to(limit()["max"])
    g.keyboard.press("r")
    g.wait_for_timeout(300)
    need(len(raises()) == 4, "it asks again without pot limit in between")
    while t.hand: s.act("fold") if s.who() != me and t.hand.legal().get("fold") else s.passive()

    # pot limit and back, to a game made at home
    said = deal("plo", moving=True)
    need("Pot limit" in said, f"the call says {said!r}")
    said = deal(FREE, moving=True)
    need(said.lower().count("no limit") == 1, f"the call of a game made at home says {said!r}")
    size_to(limit()["max"])
    b.click()
    g.wait_for_timeout(500)
    need(len(raises()) == 4 and "Press again" in text(), "a game made at home: not asked about")
    b.click()
    g.wait_for_timeout(300)
    need(len(raises()) == 5, "a game made at home: the second press did not send it")
    p.b.close()
    return bad + p.errs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", nargs="*", default=WANT)
    ap.add_argument("--cents", action="store_true")
    ap.add_argument("--calm", action="store_true")
    ap.add_argument("--out", type=Path, default=Path.home() / "data/mixed-games/shots/overbet")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in a.size:
            t0 = time.time()
            bad = check(pw, size, a.out, a.cents, a.calm)
            wrong += len(bad)
            print(size, "ok" if not bad else "\n  ".join(["", *bad]), round(time.time() - t0), "s", flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
