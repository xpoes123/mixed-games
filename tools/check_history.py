"""The hand history after a long evening, on the real page: what a line of the list says, the filters, the order, and that 1,000 hands stay quick.
  ~/code/games/games/venv/bin/python tools/check_history.py [--out DIR] [--hands 1000] [--slow 4]
The hands are played by the real table in this process and recorded by the page's own code in node, then put where the browser keeps them.
Everything the page says is worked out a second time here. Prints problems, exit code 1 if there are any. Then LOOK at the pictures."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_table import ROOT, Browser, Sim, sync_playwright  # noqa: E402

from poker.handfile import loads  # noqa: E402

CODE = "x" * 16  # the table of Browser
WHERE = ["low-phone", "iphone", "sideways", "portrait", "wide"]

RECORD = """
import * as R from "%s/poker/static/review.js";
import { readFileSync } from "node:fs";
const m = new Map(), box = { get length() { return m.size; }, key: (i) => [...m.keys()][i] ?? null, getItem: (k) => m.get(k) ?? null, removeItem: (k) => m.delete(k), setItem: (k, v) => m.set(k, v) };
const s = new R.Store(box); s.open(await R.tableId("%s"));
JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x));
console.log(JSON.stringify([...m]));
""" % (ROOT, CODE)


def evening(n, seed=1, games=("nlhe", "plo", "plo5", "drawmaha", "omahabac", "pineapple", "tesseract", "sohe", "sobacc", "sojack", "pass49"), stakes=((10, 20),), extra=None):
    """States seat 0 got while n hands were played: mostly folds and small pots, some of everything else."""
    r, states = random.Random(seed), []
    s = Sim(6, "nlhe", now=1_798_400_000.0)
    t, me = s.t, s.ids[0]
    snap = lambda: states.append(s.view())  # noqa: E731
    host = lambda type, **f: t.command(t.host, {"type": type, **f}, s.now)  # noqa: E731
    played, away = 0, False
    while played < n:
        kind = "flip" if played % 23 == 11 else "bomb" if played % 19 == 7 else "double" if played % 17 == 5 else ""
        while t.hand:  # play this one
            if t.asked:
                t.command(next(i for i, yes in t.asked.items() if yes is None), {"type": "run_twice", "yes": True}, s.now)
            elif t.hand.waiting:
                s.now += 3
                t.tick(s.now)
            elif t.passing:
                s.passive()
            else:
                q = t.hand.legal()
                up = q["raise"]
                x = r.random()
                if q["draw"] or q["draw_keep"] or q.get("pick"):
                    s.act("draw", cards=r.sample(range(5), r.choice([0, 1, 2, 3]))) if q["draw"] else s.act("draw_keep", keep=True) if q["draw_keep"] else s.passive()
                elif up and x < .13:
                    s.act(up["kind"], amount=up["max"] if x < .02 else min(up["max"], max(up["min"], round(r.choice([1, 1.5, 2]) * up["min"]))))
                else:
                    s.act("check" if q["check"] else "call" if r.random() < .45 else "fold")
            if not away:
                snap()
        snap()
        played += 1
        away = played % 29 in (3, 4)  # the page was shut: only the end is known
        for pid in s.ids:
            p = t.people[pid]
            if p.stack < 400 or p.stack > 6000:
                host("set_stack", person=pid, stack=r.choice([1500, 2000, 3000]))
        out = played % 31 in (6, 7)
        if t.people[me].sitting_out != out:
            t.command(me, {"type": "sit_out" if out else "sit_in"}, s.now)
        host("settings", games=[games[played // 12 % len(games)]], double=kind == "double" and games[played // 12 % len(games)] in ("nlhe", "plo", "plo5"), run_twice="ask",
             side="squid" if played % 60 > 40 else "off", side_amount=20, **{"bounty": 0, **(extra or {})}, stakes=dict(zip(("small_blind", "big_blind"), stakes[played * len(stakes) // (n + 1)])))
        if kind == "bomb":
            host("settings", choice="hand", bomb=3)
        elif t.choice != "off":
            host("settings", choice="off")
        if kind == "flip":
            host("flip_start", amount=200)
        for _ in range(60):
            if t.hand:
                break
            if t.choosing:
                g = games[played // 12 % len(games)]
                t.command(t.choosing["person"], {"type": "choose_game", "game": g, "bomb": g in ("nlhe", "plo", "plo5", "drawmaha")}, s.now)
            for pid in s.ids if t.flip and t.flip["deadline"] else ():
                if t.flip and pid not in t.flip["answers"] and (pid != me or played % 2):
                    t.command(pid, {"type": "flip_join", "yes": True}, s.now)
            s.now = max(s.now + 1, t.next_at or 0)
            t.tick(s.now)
            if not away:
                snap()
        if not t.hand:
            raise SystemExit(f"no next hand after {played}: {t.status}")
    return states


def saved(states, total=None):
    """What the browser keeps after these states: [[key, text]]. total: the same hands again and again until there are so many."""
    r = subprocess.run(["node", "--input-type=module", "-e", RECORD], input=json.dumps(states), text=True, capture_output=True, timeout=300)
    if r.returncode:
        raise SystemExit(r.stderr[-2000:])
    first = [(k, json.loads(v)) for k, v in json.loads(r.stdout) if not k.endswith(".skip")]
    first = [(k, v) for k, v in first if (v.get("hand") or v["rec"]["done"])]  # not the last one, which nobody finished
    out, n = [], len(first)
    for i in range(total or n):
        k, v = first[i % n]
        v = json.loads(json.dumps(v))
        h = v.get("hand") or v["rec"]
        h["id"] = f"{h['id']}-{i // n}"
        h["at"] += i // n * 5 * 3_600_000
        out.append([f"{k}-{i // n}", json.dumps(v, separators=(",", ":"), ensure_ascii=False)])
    return out


def truth(text):
    """What a saved hand was, worked out from its actions alone."""
    v = json.loads(text)
    h, pays, squid = v.get("hand"), v.get("pays") or (v.get("rec") or {}).get("pays") or [], v.get("squid") or (v.get("rec") or {}).get("squid")
    if not h:  # known by result only
        x = v["rec"]
        me = next((p for p in x["players"] if p["seat"] == x["me"]), None)
        pot, won = sum(w["amount"] for w in x["wins"]) + (x.get("rake") or 0), sum(w["amount"] for w in x["wins"] if w["seat"] == x["me"])
        bb = x["stakes"]["big_blind"]
        return {"id": x["id"], "at": x["at"], "game": x["game"], "pot": pot, "bb": bb, "net": None, "won": won > 0, "in": bool(me), "file": False, "tags": set(), "who": {p["name"] for p in x["players"] if not p["folded"] and p is not me},
                "folded": bool(me and me["folded"]), "showdown": bool(me and not me["folded"] and any(w["hand"] for w in x["wins"])), "put": bool(me and not me["folded"] and (won or x["board"])), "lost": bool(me and not me["folded"] and not won and x["board"])}
    acts, me, start, end = h["actions"], h["me"], {s["seat"]: s["stack"] for s in h["seats"]}, {r["seat"]: r["stack"] for r in h["results"]}
    wins = [a for a in acts if a["type"] == "win"] + [w for a in acts if a["type"] == "gap" for w in a["wins"]]
    folds = {a["seat"] for a in acts if a["type"] == "fold"} | {g["seat"] for a in acts if a["type"] == "gap" for g in a["hands"] if g["folded"]}
    puts = {a["seat"] for a in acts if a["type"] in ("call", "bet", "raise", "complete")}
    flip = bool(h["stakes"]["ante"]) and not h.get("bomb")
    left, allin, up = dict(start), False, {}
    for a in acts:  # raises and blinds are to an amount on their street, calls and antes add to it
        if a["type"] == "street" and a["name"] != "preflop":  # the blinds count on the first street
            up = {}
        if a["type"] in ("ante", "blind", "straddle", "call", "bet", "raise"):
            more = a["amount"] - up.get(a["seat"], 0) if a["type"] == "raise" else a["amount"]
            if a["type"] != "ante":
                up[a["seat"]] = up.get(a["seat"], 0) + more
            left[a["seat"]] -= more
            allin |= left[a["seat"]] == 0
    net, shown = (end[me] - start[me] if me is not None and end[me] is not None else None), any(w["hand"] for w in wins)
    tags = {name for name, yes in (("All-in", allin and not flip), ("Cards shown", shown), ("Bomb pot", h.get("bomb")), ("Double board", h["game"].get("boards")), ("Run twice", any(a["type"] == "run_twice" for a in acts)),
                                   ("Flip", flip), ("Squid", squid or any(p["kind"] == "squid" for p in pays))) if yes}
    return {"id": h["id"], "at": h["at"], "game": h["game"]["key"].removesuffix("_double").removesuffix("_flip"), "pot": sum(w["amount"] for w in wins) + sum(a["amount"] if a["type"] == "rake" else a.get("rake") or 0 for a in acts if a["type"] in ("rake", "gap")), "bb": h["stakes"]["big_blind"], "net": net, "won": (net or 0) > 0, "lost": (net or 0) < 0,
            "in": me is not None, "folded": me in folds, "showdown": me is not None and me not in folds and shown, "put": me in puts or flip and me is not None, "file": True, "tags": tags,
            "who": {s["name"] for s in h["seats"] if s["seat"] != me and (s["seat"] in puts or s["seat"] not in folds)}}


YOU = {"Put chips in": "put", "Showdown": "showdown", "Won chips": "won", "Lost chips": "lost", "Folded": "folded"}
FITS = """()=>{const r=document.querySelector('.rv'),bad=[];const seen=e=>e.offsetParent&&e.getClientRects().length;
for(const e of r.querySelectorAll('button,select')){if(!seen(e))continue;const b=e.getBoundingClientRect(),z=b.height/(e.offsetHeight||1);if(b.left<-1||b.right>innerWidth+1)bad.push('off the screen: '+(e.textContent||e.ariaLabel).slice(0,40)+' '+Math.round(b.right));if(e.offsetHeight<44)bad.push('too low: '+e.textContent.slice(0,40)+' '+e.offsetHeight)}
for(const q of ['.rv-rows','.rv-filters','.rv-scroll'])for(const e of r.querySelectorAll(q))if(seen(e)&&e.scrollWidth>e.clientWidth)bad.push(q+' scrolls sideways');
for(const e of r.querySelectorAll('.rv-net,.rv-size,.rv-row .rv-when,.rv-opt b,.rv-opt i,.rv-foot .btn,.rv-toggle'))if(seen(e)&&e.scrollWidth>e.clientWidth+1)bad.push('cut off: '+e.textContent);
return [...new Set(bad)]}"""


def one(size, kept, out, slow, unit="chips"):
    want, bad, notes = sorted((truth(v) for _, v in kept), key=lambda x: -x["at"]), [], []
    def need(ok, what): ok or bad.append(f"{size} {unit}: {what}")
    with sync_playwright() as pw:
        p = Browser(pw, size, unit=unit)
        g, s = p.g, Sim(3, "nlhe", now=1_799_900_000.0)
        # The page is not on https here, so it has no hash to find its hands by.
        g.add_init_script("Object.defineProperty(crypto,'subtle',{value:{digest:async()=>Uint8Array.from(%s).buffer}})" % list(hashlib.sha256(CODE.encode()).digest()))
        g.evaluate("kept=>kept.forEach(([k,v])=>localStorage.setItem(k,v))", kept)
        p.ws = None
        cdp = g.context.new_cdp_session(g)
        slower = lambda rate: cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})  # noqa: E731
        g.set_default_timeout(120_000)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})  # what the page works, not how long this computer lets it wait
        busy = lambda: next(m["value"] for m in cdp.send("Performance.getMetrics")["metrics"] if m["name"] == "TaskDuration") * 1000  # noqa: E731
        slower(slow)
        g.reload()
        g.wait_for_function("()=>!document.querySelector('#room').hidden")
        while not p.ws:
            g.wait_for_timeout(30)
        p.still({**s.view(), "version": 1})
        names, shots = sorted({n for w in want for n in w["who"]}), lambda name: g.screenshot(path=f"{out}/{size}-{unit}-{name}.png")
        rows = lambda: g.locator(".rv-row").count()  # noqa: E731
        listed = lambda: int(g.locator(".rv-show").inner_text().split()[1].replace(",", "")) if "Show" in g.locator(".rv-show").inner_text() else 0  # noqa: E731
        def option(section, label): return g.locator(f".rv-filters section[aria-label='{section}'] .rv-opt").filter(has=g.locator("b", has_text=label).filter(has_text=label)).filter(has_text=label).first
        def timed(what, script, most):
            slower(slow)
            before = busy()
            g.evaluate("async()=>{const idle=()=>new Promise(r=>requestAnimationFrame(()=>setTimeout(r)));await idle();" + script + ";await idle();await idle()}")
            ms = busy() - before
            slower(1)
            notes.append(f"{what} {ms:.0f} ms")
            need(ms < most, f"{what} took {ms:.0f} ms")
        def fits(what):
            for x in g.evaluate(FITS): need(False, f"{what}: {x}")

        timed("open at once", "document.activeElement?.blur();document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'h',bubbles:true}))", 2500)
        g.wait_for_selector(".rv-row")
        g.wait_for_timeout(200)
        need(rows() < 200, f"{rows()} rows are built at once")
        need(f"all {sum(w['file'] for w in want):,}" in g.locator(".rv-foot").inner_text(), "the export does not say all: " + g.locator(".rv-foot").inner_text())
        fits("list")
        shots("1-list")

        # the numbers beside the filters
        timed("filters open", "document.querySelector('.rv-toggle').click()", 700)
        got = g.evaluate("()=>Object.fromEntries([...document.querySelectorAll('.rv-filters section')].map(s=>[s.getAttribute('aria-label'),[...s.querySelectorAll('.rv-opt')].map(o=>[o.querySelector('b').textContent,o.querySelector('small').textContent,Number(o.querySelector('i').textContent.replace(/,/g,''))])]))")
        step = lambda label: float(label.replace(",", "").replace(" BB", ""))  # noqa: E731
        for label, more, n in got["Pot of at least"]:
            least = step(label) * (20 if unit == "bb" else 1)
            need(n == sum(w["pot"] >= least for w in want), f"pot {label}: {n}")
            need(step(more) * (1 if unit == "bb" else 20) == least, f"pot {label} is not {more}")
        need(len(got["Pot of at least"]) >= 4, "few steps for the pot")
        for label, _, n in got["You"]:
            real = sum(not w["in"] for w in want) if label == "Not in the hand" else sum(bool(w[YOU[label]]) for w in want)
            need(n == real, f"{label}: {n}, not {real}")
        for label, _, n in got["Who played it"]:
            need(n == sum(label in w["who"] for w in want), f"{label}: {n}")
        need(sorted(x[0] for x in got["Who played it"]) == names, "names")
        for label, _, n in got["Kind of hand"]:
            real = sum(label in w["tags"] for w in want)
            need(n == real, f"{label}: {n}, not {real}")
        need({x[0] for x in got["Kind of hand"]} == {"All-in", "Cards shown", "Bomb pot", "Double board", "Run twice", "Flip", "Squid"}, f"kinds: {got['Kind of hand']}")
        need(sum(n for *_, n in got["Game"]) == len(want), "the games do not add up")
        fits("filters")
        shots("2-filters")

        # pressed together
        big = got["Pot of at least"][1][0]
        least = step(big) * (20 if unit == "bb" else 1)
        g.locator(".rv-filters section[aria-label='Pot of at least'] .rv-opt").nth(1).click()
        timed("a filter pressed", "[...document.querySelectorAll('.rv-opt')].find(o=>o.querySelector('b').textContent=='Won chips').click()", 400)
        option("You", "Lost chips").click()
        fit = [w for w in want if w["pot"] >= least and (w["won"] or w["lost"])]
        need(listed() == len(fit), f"big pots won or lost: {listed()}, not {len(fit)}")
        option("You", "Won chips").click()  # let go: lost ones are left
        option("Kind of hand", "All-in").click()
        option("Who played it", names[0]).click()
        fit = [w for w in want if w["pot"] >= least and w["lost"] and "All-in" in w["tags"] and names[0] in w["who"]]
        need(listed() == len(fit), f"four filters: {listed()}, not {len(fit)}")
        fits("filters pressed")
        shots("3-pressed")
        g.locator(".rv-show").click()
        need(f"{len(fit)} of {len(want):,}" in g.locator(".rv-on").inner_text() and "all-in" in g.locator(".rv-on").inner_text(), "the line above the list: " + g.locator(".rv-on").inner_text())
        need(g.locator(".rv-foot").inner_text().startswith(f"Export {sum(w['file'] for w in fit)} hand"), "the export does not say how many: " + g.locator(".rv-foot").inner_text())
        g.locator(".rv-bar select").select_option("loss")
        g.wait_for_timeout(100)
        amount = lambda t: float(t.replace("\u2212", "-").replace(",", "").replace(" BB", "").replace("Pot", "") or 0)  # noqa: E731
        seen = [amount(t) for t in g.locator(".rv-net").all_text_contents() if t]
        real = sorted((w["net"] / (w["bb"] if unit == "bb" else 1) for w in fit if w["net"] is not None))
        need(len(seen) > 3 and all(abs(a - b) < .06 for a, b in zip(seen, real)), f"biggest loss first: {seen[:4]}, not {real[:4]}")
        fits("result")
        shots("4-result")

        # through the hands that fit, and back
        g.locator(".rv-row").nth(3).scroll_into_view_if_needed()
        there = g.locator(".rv-rows").evaluate("e=>e.scrollTop")
        fourth = g.locator(".rv-row .rv-net").nth(3).inner_text()
        g.locator(".rv-row").nth(3).click()
        need(f"4 of {len(fit)}" in g.locator(".rv-title").inner_text(), "which of how many: " + g.locator(".rv-title").inner_text())
        g.wait_for_timeout(300)
        fits("hand")
        shots("5-hand")
        narrow = g.locator(".rv-back").is_visible()
        if narrow:
            g.locator(".rv-back").click()
            need(abs(g.locator(".rv-rows").evaluate("e=>e.scrollTop") - there) < 2, "the list has moved")
            need(g.locator(".rv-row[aria-current]").count() == 1 and g.locator(".rv-row[aria-current] .rv-net").inner_text() == fourth, "the hand that was open is not marked")
            g.locator(".rv-row").nth(3).click()
        g.locator(".rv-top .icon").nth(1).click()
        need(f"5 of {len(fit)}" in g.locator(".rv-title").inner_text(), "the next hand")
        g.keyboard.press("ArrowUp")
        g.keyboard.press("ArrowUp")
        need(f"3 of {len(fit)}" in g.locator(".rv-title").inner_text(), "arrow up twice")
        if narrow: g.locator(".rv-back").click()

        # a new hand ends while the filters are on
        s.act("fold")
        s.act("fold")
        p.still({**s.view(), "version": 5})
        need(f"of {len(want) + 1:,}" in g.locator(".rv-on").inner_text(), "a hand that ended is not counted")
        g.locator(".rv-on .btn").click()
        need(g.locator(".rv-on").is_hidden(), "one press does not clear")

        # every order, and all rows when somebody goes there
        for by, key in (("pot", lambda w: -w["pot"]), ("win", lambda w: -(w["net"] if w["net"] is not None else -1e9)), ("loss", lambda w: w["net"] if w["net"] is not None else 1e9)):
            timed(f"order {by}", f"const e=document.querySelector('.rv-bar select');e.value='{by}';e.dispatchEvent(new Event('change'))", 500)
            col = ".rv-size" if by == "pot" else ".rv-net"
            seen = [amount(t) for t in g.locator(col).all_text_contents()[:30]]
            real = [(w["pot"] if by == "pot" else w["net"]) / (w["bb"] if unit == "bb" else 1) for w in sorted(want, key=key)[:30]]
            need(all(abs(a - b) < .06 for a, b in zip(seen, real)), f"{by}: {seen[:4]}, not {real[:4]}")
        g.locator(".rv-bar select").select_option("new")
        slower(slow)
        worst, wait = 0, "for(let i=0;i<3;i++)await new Promise(r=>requestAnimationFrame(()=>setTimeout(r)))"
        for _ in range(15):  # a flick: about three screens
            before = busy()
            g.locator(".rv-rows").evaluate("async e=>{e.scrollTop+=3*e.clientHeight;%s}" % wait)
            worst = max(worst, busy() - before)
        slower(1)
        for _ in range(100):  # then all the way
            if rows() == len(want) + 1: break
            g.locator(".rv-rows").evaluate("async e=>{e.scrollTop=1e9;%s}" % wait)
        g.locator(".rv-rows").evaluate("async e=>{e.scrollTop=1e9;await new Promise(r=>requestAnimationFrame(()=>setTimeout(r)))}")
        notes.append(f"a flick {worst:.0f} ms at worst")
        need(worst < 400, f"a flick took {worst:.0f} ms")
        need(rows() == len(want) + 1, f"{rows()} rows at the end of the list")
        fits("end of the list")
        shots("6-end")
        g.locator(".rv-rows").evaluate("e=>e.scrollTop=5000")
        g.wait_for_timeout(60)
        there = g.locator(".rv-rows").evaluate("e=>e.scrollTop")
        s.next(); p.still({**s.view(), "version": 9})
        need(abs(g.locator(".rv-rows").evaluate("e=>e.scrollTop") - there) < 2, "a new state moves the list")

        # keys
        g.locator(".rv-toggle").focus()
        g.evaluate("document.activeElement.blur()")
        g.keyboard.press("f")
        need(g.locator(".rv-show").is_visible(), "F does not open the filters")
        g.keyboard.press("Escape")
        need(not g.locator(".rv-show").count() and g.locator("#review:not([hidden])").count() == 1, "Escape does not close the filters alone")
        need(abs(g.locator(".rv-rows").evaluate("e=>e.scrollTop") - there) < 2, "the filters moved the list")

        # all of them into a file, and back in
        g.locator(".rv-foot .btn").first.click()
        shots("7-export")
        with g.expect_download() as d:
            g.locator(".rv-sheet .btn.white").click()
        text = Path(d.value.path()).read_text()
        hands, errors = loads(text)
        files = sum(w["file"] for w in want) + 1
        need(len(hands) == files and not errors, f"the file has {len(hands)} sound hands of {files}, errors {errors[:2]}")
        notes.append(f"file of {len(hands)} hands {len(text) / 1e6:.1f} MB")
        g.locator(".rv-tabs button[data-tab=imported]").click()
        slower(slow)
        before = busy()
        g.locator(".rv-import input[type=file]").set_input_files(d.value.path())
        g.wait_for_selector(".rv-report p")
        notes.append(f"import {busy() - before:.0f} ms")
        slower(1)
        need(f"{files:,} hands added." in g.locator(".rv-report").inner_text(), "import: " + g.locator(".rv-report").inner_text())
        need(f"all {files:,}" in g.locator(".rv-foot").inner_text(), "imported hands in the list")
        fits("imported")
        shots("8-imported")
        g.locator(".rv-tabs button[data-tab=stats]").click()
        need("undefined" not in g.locator(".rv-stats").inner_text() and "NaN" not in g.locator(".rv-stats").inner_text(), "odd words in the numbers")
        g.keyboard.press("Escape")
        need(g.locator("#review[hidden]").count() == 1, "Escape does not close the history")
        need(all(m["type"] in ("read", "seen", "ping") for m in p.sent), f"something was sent to the server: {[m['type'] for m in p.sent]}")
        for e in p.errs: need(False, "page error: " + e)
        p.b.close()
    return bad, notes


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/history"))
    a.add_argument("--hands", type=int, default=999, help="one more ends while the page is looked at, and the browser keeps 1,000")
    a.add_argument("--slow", type=float, default=4)
    a.add_argument("--size", default="")
    a.add_argument("--all-on", action="store_true", help="with a rake, a 7-2 bounty, a bounty card and a hot streak in every hand")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    kept, failed = saved(evening(250, extra={"rake": 5, "rake_cap": 30, "bounty": 15, "bounty_card": 25, "hot_streak": 10} if a.all_on else None), a.hands), 0
    print(f"{len(kept)} hands, {sum(len(k) + len(v) for k, v in kept):,} characters in the browser")
    for size, unit in [(w, "chips") for w in WHERE] + [("iphone", "bb")]:
        if a.size and size != a.size:
            continue
        bad, notes = one(size, kept, a.out, a.slow, unit)
        print("BAD" if bad else "ok ", size, unit, "|", ", ".join(notes))
        for x in bad[:20]: print("     ", x)
        failed += bool(bad)
    sys.exit(bool(failed))
