"""You lost everything: "Rebuy" comes with the words that say so, not earlier and not only after the show. On the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_rebuy.py [--out DIR] [--size NAME] [--only NAME]"""
import argparse
from pathlib import Path

from check_house import House
from check_table import MORE, PHONES, SIZES, Browser, Sim, Two, sync_playwright

SIZES |= MORE | {"plain-laptop": (1366, 768)}
PHONES |= {"low-phone"}
WATCH = """()=>{window.seen=[];window.tried=0;clearInterval(window.seer);const box=e=>{const r=e.getBoundingClientRect();return[r.left,r.top,r.right,r.bottom].map(Math.round)},on=e=>e.checkVisibility()&&+getComputedStyle(e).opacity>.1;
  window.seer=setInterval(()=>{const L=[...document.querySelectorAll('.pills button')].filter(on),B=L.map(box),bad=[];
    if(L.some(e=>e.matches('.buy')))for(const e of document.querySelectorAll('.stage>.card,.msg.on span,.pot:not(.off),.chips,.seat:not(.empty) .plate')){if(!on(e))continue;const r=box(e);for(const b of B)if(Math.min(r[2],b[2])-Math.max(r[0],b[0])>2&&Math.min(r[3],b[3])-Math.max(r[1],b[1])>2)bad.push(e.className)}
    if(L.some(e=>e.matches('.buy'))&&!window.tried){window.tried=1;document.querySelector('.pills .buy').click()} // at once: must not count
    seen.push({t:performance.now(),buy:L.some(e=>e.matches('.buy')),pills:JSON.stringify(L.map(e=>[e.className,box(e)])),msg:document.querySelector('.msg.on')?.textContent||'',notes:[...document.querySelectorAll('.notice')].map(e=>e.textContent).join('|'),busy:document.querySelector('.stage').classList.contains('telling'),
      felt:JSON.stringify(box(document.querySelector('.felt'))),bad:[...new Set(bad)],out:L.some(e=>{const r=box(e);return r[0]<0||r[2]>innerWidth||r[3]>innerHeight})})},30)}"""


def hand(want, stacks, now, **f):
    """All in before the flop until the deal ends as wanted. Gives the state before the last act and the table after it."""
    for _ in range(4000):
        s = Sim(len(stacks), stacks=stacks, now=now, **f)
        while s.t.hand and s.t._actor():
            before, legal = s.view(), s.t.hand.legal()
            s.act("raise", amount=legal["raise"]["max"]) if legal["raise"] else s.passive()
        while s.t.hand and (left := [p for p, yes in (s.t.asked or {}).items() if yes is None]):
            before = s.view(); s.t.command(left[-1], {"type": "run_twice", "yes": True}, s.now)
        while s.t.hand: before = s.view(); s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)  # street by street: the page gets the last one
        h = s.t.history[-1]
        if want(h, {(w.get("run") or 0, w["pot"]): w["seat"] for w in h["wins"]}, s): return before, s
    raise SystemExit("no such deal found")


broke = lambda s: not s.t.people[s.ids[0]].stack
SCENES = {
    "heads-up": ("wins", lambda now: hand(lambda h, w, s: broke(s), [500, 500], now)),
    # name: (what must be on the page when Rebuy comes, how it is made)
    "one-board": ("wins", lambda now: hand(lambda h, w, s: broke(s) and len(h["wins"]) == 1 and h["wins"][0]["seat"] == 1, [500, 500, 2000], now)),
    "twice": ("Second", lambda now: hand(lambda h, w, s: broke(s) and h.get("boards") and w.get((1, 0)) != w.get((2, 0)) and len({x["seat"] for x in h["wins"]}) > 1, [500, 500, 500], now, run_twice="ask")),
    "twice-saved": (None, lambda now: hand(lambda h, w, s: h.get("boards") and w.get((1, 0)) != 0 and w.get((2, 0)) == 0, [500, 500, 500], now, run_twice="ask")),
    "two-boards": ("Bottom", lambda now: hand(lambda h, w, s: broke(s) and len({x["seat"] for x in h["wins"]}) > 1, [500, 500, 500], now, game=Two("nlhe"))),
    "split": (": ", lambda now: hand(lambda h, w, s: broke(s) and len({x["half"] for x in h["wins"]}) > 1 and len({x["seat"] for x in h["wins"]}) > 1, [500, 500, 500], now, game="drawmaha")),
    "side-pot": ("Main pot", lambda now: hand(lambda h, w, s: broke(s) and w.get((0, 0)) == 1 and w.get((0, 1)) in (2, 3), [300, 300, 900, 900], now)),
    "in-the-side-pot": ("Side pot", lambda now: hand(lambda h, w, s: broke(s) and w.get((0, 0)) == 1 and w.get((0, 1)) == 2, [900, 300, 900], now)),
}


def bank(now):
    """Blackjack: person 0 bets all they have, stands on 17 and loses to 20."""
    s = House(n=4, bank=2, max_bet=40, stacks=[60, 2000, 2000, 2000], deck="Tc Th 7d Td")
    s.t.people[s.ids[0]].stack = 40
    s.open()
    for i in (0, 1, 3): s.bet(i, 0 if i else 40)
    before = s.view()
    while s.view()["house"]["phase"] == "play": before = s.view(); s.do("stand")
    if not broke(s): raise SystemExit("not broke in the round with the bank")
    return before, s


SCENES["bank"] = (None, bank)


def look(pw, size, name, out):
    must, make = SCENES[name]; bad = []; p = Browser(pw, size); g, ev = p.g, p.g.evaluate
    need = lambda ok, text: ok or bad.append(f"{name} {size}: {text}")
    before, s = make(2_000_000.0); before["version"] += 5000; s.version += 6000; p.sim = s
    p.still(before); g.wait_for_timeout(1000); ev(WATCH); p.give(s.view())
    came = False
    for _ in range(900):
        if came := ev("seen.some(x=>x.buy)") : break
        if name == "twice-saved" and ev("seen.length&&seen.at(-1).t-seen[0].t") > 16000: break
        g.wait_for_timeout(30)
    if name == "twice-saved": need(not came, "Rebuy, though half came back"); need(any("Second" in x["msg"] for x in ev("seen")), "the show was not played"); g.screenshot(path=f"{out}/{name}-{size}.png"); p.b.close(); return bad
    if not came: p.b.close(); return bad + [f"{name} {size}: no Rebuy at all"]
    g.wait_for_timeout(120); g.screenshot(path=f"{out}/{name}-{size}.png")
    need(not p.sent or p.sent[-1]["type"] != "rebuy", "no guard against a press by accident")
    g.wait_for_timeout(9000 if name != "bank" else 4000)
    seen = ev("(clearInterval(seer),seen)"); i = next(i for i, x in enumerate(seen) if x["buy"]); first = seen[i]
    end = next((j for j in range(i, len(seen)) if "out of chips" in seen[j]["msg"]), None); after = seen[i:]
    need(end is None or end > i + 20, f"it comes only {0 if end is None else round(seen[end]['t'] - first['t'])} ms before the end of the show")
    need(first["busy"] or name == "bank", f"the show was over: {[(round(b['t'] - first['t']), b['msg'], b['buy']) for a, b in zip([{'msg': 0, 'buy': 0}, *seen], seen) if (a['msg'], a['buy']) != (b['msg'], b['buy'])]}")
    if must: need(must in first["msg"], f"it comes with {first['msg']!r}, not with {must!r}")
    if name != "side-pot": need(not (later := {x["msg"] for x in after if ": " in x["msg"] and "wins" in x["msg"] and first["msg"][:6] != x["msg"][:6] and not x["msg"].split(": ")[0].endswith(tuple("0123456789")) and " of " not in x["msg"]}), f"told after Rebuy: {later}")
    need({x["pills"] for x in after if x["buy"]} == {after[-1]["pills"]}, f"the buttons change: {sorted({x['pills'] for x in after})}")
    need(len({x["felt"] for x in after}) == 1, f"the table moves: {sorted({(x['felt'], x['msg'], x['buy'], x['notes']) for x in after})}"); need(not any(x["out"] for x in after), "off the screen")
    need(not (over := sorted({c for x in after for c in x["bad"]})), f"on top of {over}")
    print(f"{name} {size}: {round((seen[end]['t'] if end else seen[-1]['t']) - first['t'])} ms earlier than before, with {first['msg']!r}")
    if not g.is_visible(".pills .buy"): p.b.close(); steps = [(round(b["t"] - first["t"]), b["msg"], b["buy"]) for a, b in zip(seen, seen[1:]) if (a["msg"], a["buy"]) != (b["msg"], b["buy"])]; return bad + [f"{name} {size}: Rebuy goes away. {steps} sent {[m['type'] for m in p.sent]}"]
    p.sent.clear(); g.click(".pills .buy"); g.wait_for_timeout(300); need([m["type"] for m in p.sent if m["type"] != "screen"] == ["rebuy"], f"a press sends {p.sent}"); need(not g.is_visible(".pills .buy"), "Rebuy stays after the press")
    need(not p.errs, f"page errors: {p.errs}"); p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/buysoon")); ap.add_argument("--size", default="low-phone,iphone,plain-laptop"); ap.add_argument("--only")
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); bad = []
    with sync_playwright() as pw:
        for name in SCENES if not o.only else o.only.split(","):
            for size in o.size.split(","): bad += look(pw, size, name, o.out)
    print("\n".join(bad)); print(len(bad), "problems")
