"""Rake on the page: the host's form, the end of a hand, everybody's result, the ledger, who pays whom, the rules and the hand read again.
  ~/code/games/games/venv/bin/python tools/check_rake.py [--out DIR] [--size NAME]
Get 0 problems, then LOOK at the pictures."""
import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import MEASURE, SAME, Browser, Sim, Two  # noqa: E402  also puts Playwright and the server's packages in reach
from playwright.sync_api import sync_playwright  # noqa: E402

ALL = ("low-phone", "iphone", "sideways", "portrait", "wide")
GAMES = ("nlhe", Two("plo"), "tictac", "tesseract", "drawmabacc", "drawmaha49", Two("sohe"), "sobacc", Two("sojack"), "sodraw", "sodrawbacc")


def raked(game="nlhe", percent=5, cap=0, **kw):
    s = Sim(game=game, **kw)
    s.t.rake, s.t.rake_cap = percent, cap
    while s.t.hand:  # the first was dealt without
        s.act("fold")
    s.next()
    return s


def check(name, out):
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        shot = lambda what: g.screenshot(path=f"{out}/{name}-{what}.png")
        text = lambda q: ev("q=>(document.querySelector(q)?.innerText||'').trim()", q)
        pot = lambda: ev("()=>{const e=document.querySelector('.pot');return e.classList.contains('off')?'':e.textContent}")
        # The host's form.
        s = p.sim = Sim(); p.still(s.view()); g.keyboard.press("s"); g.get_by_role("tab", name="Host").click(); g.wait_for_timeout(450)
        form = g.locator("#set-host form"); need(not g.get_by_label("Most for one hand").is_visible(), "a cap without a rake")
        form.locator("label:has-text('Rake') select").select_option(label="2.5%"); g.get_by_label("Most for one hand").fill("60"); g.get_by_label("Most for one hand").scroll_into_view_if_needed(); g.wait_for_timeout(150); shot("form")
        form.locator(".btn.white").click(); g.wait_for_timeout(250); need({k: p.sent[-1].get(k) for k in ("rake", "rake_cap")} == {"rake": 2.5, "rake_cap": 60}, f"the form sends {p.sent[-1:]}")
        g.keyboard.press("Escape"); g.wait_for_timeout(300)
        n = 0
        for cents in (False, True):
            kw = dict(cents=True, blinds=(25, 50), stacks=[123475] * 6) if cents else {}
            for game in GAMES if not cents else ("nlhe", "drawmabacc"):
                n += 1; tag = f"{game}{'-cents' * cents}"
                s = p.sim = raked(game, 5, 0 if cents else 7, **kw); s.version = 1000 * n; p.still(s.view()); g.wait_for_timeout(300)
                if n == 1: need("Rake 5%, up to 7" in text(".msg"), "on arrival the table says " + text(".msg")); shot("arrival")
                while s.t.hand: before = s.view(); s.passive()
                p.still(before); g.wait_for_timeout(300); p.push(); seen, at, end = [], time.time(), None
                while time.time() - at < 26:
                    now = pot(); seen += [now] if seen[-1:] != [now] else []
                    if end is None and ev("!!document.querySelector('.telling')"): g.wait_for_timeout(350); shot(tag + "-telling"); end = 1
                    if re.fullmatch(r"Rake [\d.,]+", now): break
                    g.wait_for_timeout(100)
                for _ in range(40):
                    if not ev("!!document.querySelector('.telling')"): break
                    g.wait_for_timeout(100)
                g.wait_for_timeout(1500); shot(tag); v = s.view(); h = v["hand"]; want = f"Rake {h['rake'] / 100:.2f}" if cents else f"Rake {h['rake']}"
                need(pot() == want, f"{tag}: at the end the place of the pot says {pot()!r}, not {want}; before it {seen[-6:]}")
                bad += [f"{tag}: {x}" for x in ev(SAME, v)]; found = ev(MEASURE, v)
                net = ev("[...document.querySelectorAll('.seat .net')].map(e=>e.textContent).filter(Boolean).map(t=>+t.replace('\u2212','-').replace(/,/g,''))")
                need(abs(sum(net) * (100 if cents else 1) + h["rake"]) < .5, f"{tag}: the seats show {net}, the rake is {h['rake']}")
                p.still(s.view()); g.wait_for_timeout(200); need(pot() == want, f"{tag}: drawn again it says {pot()!r}")
                if found:  # what the same end without rake has too is not about rake
                    p.still({**v, "version": s.version + 1, "hand": {k: x for k, x in h.items() if k != "rake"}}); s.version += 1; g.wait_for_timeout(200); need(pot() == "", f"{tag}: without rake it says {pot()!r}")
                    was = ev(MEASURE, v); bad += [f"{tag}: {x}" for x in found if x not in was]
        # All others fold after the flop.
        s = p.sim = raked(percent=10); s.version = 50_000
        while s.t.hand.view(None)["street"] == "preflop": s.passive()
        s.act("bet", amount=100); p.still(s.view())
        while s.t.hand: s.act("fold")
        p.push(); g.wait_for_timeout(2500); need(pot() == "Rake 12", f"after a fold it says {pot()!r}"); shot("fold"); bad += [f"fold: {x}" for x in ev(MEASURE, s.view()) + ev(SAME, s.view())]
        # No flop: nothing.
        s.next()
        while s.t.hand: s.act("fold")
        p.push(); g.wait_for_timeout(2500); need(pot() == "", f"without a flop it says {pot()!r}")
        # All in with side pots: what the seats say to expect is what is left after the rake.
        s = p.sim = raked(percent=10, stacks=[2000, 700, 500, 2600, 1500, 1000]); s.version = 60_000
        while s.t.hand:
            before, q = s.view(), s.t.hand.legal(); s.act(q["raise"]["kind"], amount=q["raise"]["max"]) if q["raise"] else s.passive()
        p.still(before); p.push(); v = s.view(); whole = sum(x["amount"] for x in v["hand"]["pots"]); sums = []
        for _ in range(120):
            evs = ev("[...document.querySelectorAll('.seat .st')].map(e=>e.textContent).filter(t=>/^EV/.test(t)).map(t=>+t.slice(3).replace(/,/g,''))")
            if len(evs) == 6 and not sums: shot("ev")
            if len(evs) == 6: sums.append(sum(evs))
            g.wait_for_timeout(100)
        need(sums and all(abs(x - (whole - v["hand"]["rake"])) < 8 for x in sums), f"EV adds up to {sorted(set(sums))}, the pots are {whole} and the rake {v['hand']['rake']}")
        # Ledger, who pays whom, rules, the hand again.
        s = p.sim = raked(percent=10); s.version = 70_000
        for k in range(3):
            while s.t.hand: s.passive()
            if k < 2: s.next()
        p.still(s.view()); g.keyboard.press("l"); g.wait_for_timeout(450); rows = g.locator("#panel tbody tr").all_inner_texts()
        need(rows and rows[-1].split() == ["Rake", "36"], f"the last line of the ledger: {rows[-1:]}"); g.locator("#panel tbody tr").last.scroll_into_view_if_needed(); g.wait_for_timeout(150); shot("ledger")
        g.locator("button:has-text('Settle up')").first.click(); g.wait_for_timeout(300); said = g.locator("dialog[open]").inner_text()
        need("pays the rake" in said.replace("\n", " ") and "Agree on who keeps it" in said, "Settle up says " + said); shot("settle"); g.keyboard.press("Escape"); g.wait_for_timeout(200); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        g.keyboard.press("w"); g.wait_for_timeout(300); g.click("dialog[open] summary:has-text('Rake')"); g.wait_for_timeout(200); shot("rules"); need("Rake, 10%" in g.locator("dialog[open]").inner_text(), "the rules do not say how much"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
        s.next(); p.push(); g.wait_for_timeout(600)
        while s.t.hand: s.passive(); p.push(); g.wait_for_timeout(60)
        g.wait_for_timeout(7000); g.keyboard.press("h"); g.wait_for_timeout(500)
        if g.locator("#review li button").first.is_visible(): g.locator("#review li button").first.click(); g.wait_for_timeout(300)
        g.locator("#review button:has-text('End')").first.click(); g.wait_for_timeout(200); need("Rake 12" in g.locator("#review").inner_text(), "the hand read again says nothing of the rake"); shot("again")
        bad += ["page error: " + e for e in p.errs]
        p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/rake")); ap.add_argument("--size", choices=ALL)
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); total = 0
    for name in [o.size] if o.size else ALL:
        try: found = check(name, o.out)
        except Exception as e: found = [f"check stopped: {type(e).__name__}: {str(e)[:500]}"]
        total += len(found); print(("FAIL " if found else "ok   ") + name, *found, sep="\n       ", flush=True)
    print(f"{total} problems, pictures in {o.out}"); sys.exit(bool(total))
