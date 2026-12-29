"""Nothing beside the felt tells how a hand ended before the table has: with a panel open and everybody all in, every frame is looked at until the table is done.
  ~/code/games/games/venv/bin/python tools/check_told.py [--workers 2] [--only once|twice|parts|rollcall|rollfold|fold|hidden|reload|frozen|calm|next]"""
import argparse, copy, re, sys, time
from concurrent.futures import ProcessPoolExecutor

from check_table import Browser, Sim, river

# What stands outside the table, noted whenever it changes, with whether the table was still at it. sync.js does not say so by itself,
# so this looks at what everybody sees: the winner's plate is lit (.win), or the board is not full yet.
WATCH = r"""()=>{const t=s=>document.querySelector(s)?.textContent||'',seen=window.__seen=[];let last='';
  const look=()=>{const o={players:[...document.querySelectorAll('#view-players .person')].map(e=>e.querySelector('b').textContent+' '+e.querySelector('.num').textContent+' '+e.querySelector('small').textContent).join('|'),
    ledger:[...document.querySelectorAll('#view-ledger tbody tr')].map(e=>[...e.children].map(c=>c.textContent).join(' ')).join('|'),asks:t('#view-ledger .rows'),log:t('#view-log .log'),
    notices:t('#notices'),title:document.title.replace(/^Your turn: /,""),live:[...document.querySelectorAll('[aria-live],[role=status]')].filter(e=>!e.closest('.ptable')&&e.id!='notices').map(e=>e.textContent).join('|'),
    hands:document.querySelectorAll('#review li').length+t('#review ul,#review ol'),dots:[...document.querySelectorAll('#top .dot,#panel .dot')].map(e=>+!e.hidden).join('')};
    const up=document.querySelectorAll('.ptable .card.up').length,msg=document.querySelector('.msg.on')?.textContent||'',s=JSON.stringify([o,up,msg]);
    if(s!==last){last=s;seen.push({at:performance.now(),up,msg,o})}window.__raf=requestAnimationFrame(look)};look()}"""


def show(p, tab):
    """Opens one tab, or the hands."""
    if tab == "hands": p.g.keyboard.press("h")
    else: p.g.keyboard.press({"players": "p", "ledger": "l", "log": "e"}[tab])
    p.g.wait_for_timeout(500)


def allin(s, until=None):
    """Everybody all in, one state short of the end. Returns that state."""
    before = s.view()
    while s.t.hand and s.t.hand.waiting != "runs":
        before, legal = s.view(), s.t.hand.legal()
        if legal.get("draw"): s.act("draw", cards=[]); continue
        if s.t.passing: s.passive(); continue
        k = legal["raise"]
        s.act(k["kind"], amount=k["max"]) if k else s.passive()
    return before


def chips(v): return [int(re.search(r" ([\d,]+) ", x)[1].replace(",", "")) for x in v.split("|") if x]


def lasting(s):
    """Would two people still have chips after everybody is all in? Looked up in a copy, so the hand itself stays to be played."""
    c = copy.deepcopy(s)
    allin(c)
    return sum(x.stack > 0 for x in c.t.people.values()) > 1


def right(p, s, tab, need, when):
    """What stands there now is what the server says."""
    v, ev = s.view(), p.g.evaluate
    if tab == "players":
        got = ev("[...document.querySelectorAll('#view-players .person')].map(e=>e.querySelector('.num').textContent)")
        need(got == [f"{x['stack']:,}" for x in v["people"]], f"{when}: Players says {got}")
    if tab == "ledger":
        got = ev("[...document.querySelectorAll('#view-ledger tbody tr')].filter(e=>e.children.length>2).map(e=>e.children[2].textContent)")
        need(got == [f"{x['stack']:,}" for x in sorted(v["ledger"], key=lambda x: -x["net"])], f"{when}: Ledger says {got}")


def told(a):
    name, tab, what = a
    bad = []
    need = lambda ok, x: ok or x in bad or bad.append(x)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        p = Browser(pw, name)
        g, ev = p.g, p.g.evaluate
        if what == "calm": g.emulate_media(reduced_motion="reduce"); g.reload(); g.wait_for_function("()=>!document.querySelector('#room').hidden"); g.wait_for_timeout(500)
        game = "drawmaha" if what == "parts" else "nlhe"
        s = Sim(3, game, stacks=[2000, 2000, 1000], run_twice="ask" if what == "twice" else "off")
        while what == "next" and not lasting(s): s = Sim(3, game, stacks=[2000, 2000, 1000])
        p.sim = s
        if what == "fold":
            s.passive(); before = s.view(); p.still(before); show(p, tab)
        else:
            if what.startswith("roll"):
                s = p.sim = river(game, 3)
                before = s.view()
            else: before = allin(s)
            p.still(before); show(p, tab)
        g.wait_for_timeout(1000)
        ev(WATCH); cut = None
        p.catch_up()
        if what == "fold":  # a bet leaves the stack at once, as ever
            k = s.t.hand.legal()["raise"]; s.act(k["kind"], amount=k["min"]); p.push(); g.wait_for_timeout(250); right(p, s, tab, need, "0.25 s after a raise")
            while s.t.hand: s.act("fold")
        if what == "twice":
            for i in s.ids: s.t.command(i, {"type": "run_twice", "yes": True}, s.now)
            p.push(); g.wait_for_timeout(1500)
            while s.t.hand:
                s.now = max(s.now, s.t.next_event(s.now)); s.t.tick(s.now)
                if s.t.hand: p.push(); g.wait_for_timeout(1700)
        if what.startswith("roll"):
            s.t.command(s.ids[0], {"type": "roll_offer", "turn_id": s.t.turn_id, "call": 95 if what == "rollcall" else 5}, s.now)
        poor = next((i for i, x in enumerate(s.ids) if not s.t.people[x].stack), None)
        if poor: s.t.command(s.ids[poor], {"type": "rebuy", "amount": 500}, s.now + .01)  # asking tells who lost
        mark = ev("performance.now()"); p.push()
        if what == "hidden":
            g.wait_for_timeout(700); ev("window.__still=true;document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(250); right(p, s, tab, need, "in a hidden tab")
            ev("window.__still=false;document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(250)
        elif what == "reload":
            g.wait_for_timeout(700); g.reload(); g.wait_for_function("()=>!document.querySelector('#room').hidden"); g.wait_for_timeout(500); p.push(); g.wait_for_timeout(300); show(p, tab)
        elif what == "frozen":
            g.wait_for_timeout(700); p.ws.close(); g.wait_for_timeout(17000)  # nothing more comes: the table finishes with what it has
        elif what == "next":
            g.wait_for_timeout(700); cut = ev("performance.now()"); s.next(); p.push()
            for _ in range(45):  # telling an all in takes about fifteen seconds, with side pots on a busy machine up to thirty
                g.wait_for_timeout(1000); wrong = []; right(p, s, tab, lambda ok, x: ok or wrong.append(x), "")
                if not wrong: break
        else: g.wait_for_timeout(30000 if what.startswith("roll") else 17000)
        right(p, s, tab, need, "at the end")
        if what in ("rollcall", "rollfold", "once", "twice", "parts", "fold", "next"):
            seen = ev("window.__seen"); log = [x for x in seen if x["at"] >= mark]
            need(len(log) > 1, "nothing happened")
            first = dict([x for x in seen if x["at"] < mark][-1]["o"])
            said = next((x["at"] for x in log if " win" in x["msg"] or "plit" in x["msg"] or re.match(r"\d+: ", x["msg"])), None)
            if cut: said = cut
            need(said, "the table did not tell the result")
            for x in log:
                if not said or x["at"] >= said: break
                for k, v in x["o"].items():
                    if k == "players" and not what.startswith("roll") and all(m <= n for m, n in zip(chips(v), chips(first[k]))): continue  # the last bet leaves a stack at once
                    if v != first[k]: need(False, f"{k} tells {((said or 0) - x['at']) / 1000:.1f} s early: {first[k][-90:]!r} -> {v[-90:]!r}"); first[k] = v
        bad += ["page error: " + e for e in p.errs if "WebSocket" not in e]
        p.b.close()
    return f"{what} {tab} {name}", bad


def job(j):
    try: return told(j)
    except Exception as e: return " ".join(j), [f"check stopped: {type(e).__name__}: {str(e)[:400]}"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--only"); o = ap.parse_args(); start = time.time()
    jobs = [("laptop", tab, w) for w in ("once", "twice", "parts") for tab in ("players", "ledger", "log", "hands")] + [("iphone", "ledger", "once")]
    jobs += [("laptop", tab, w) for w in ("rollcall", "rollfold", "fold", "next", "hidden", "reload", "frozen", "calm") for tab in ("players", "ledger")]
    total = 0
    with ProcessPoolExecutor(o.workers) as ex:
        for name, bad in ex.map(job, [j for j in jobs if o.only in (None, j[2])]):
            total += len(bad); print(("FAIL " if bad else "ok   ") + name, flush=True)
            for x in bad[:10]: print("       " + x)
    print(f"{total} problems, {time.time() - start:.0f} s"); sys.exit(bool(total))
