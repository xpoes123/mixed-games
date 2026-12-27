"""Omahabac and Omahajack in the prototype: hand values, which three cards count, busts, and the split worked out a second time here.   tools/check_sidegames.py [url]"""
import itertools, pathlib, random, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = sys.argv[1] if len(sys.argv) > 1 else (ROOT / "design/feel.html").as_uri()
OUT = pathlib.Path.home() / "data/mixed-games/shots/check"; OUT.mkdir(parents=True, exist_ok=True); RANKS = "23456789TJQKA"


def high(cs):
    r = sorted((c >> 2 for c in cs), reverse=True); n = sorted(((r.count(x), x) for x in set(r)), reverse=True); shape = [a for a, _ in n]; flush = len({c % 4 for c in cs}) == 1
    top = r[0] if len(n) == 5 and r[0] - r[4] == 4 else 3 if r == [12, 3, 2, 1, 0] else -1
    cat = 8 if top >= 0 and flush else 7 if shape == [4, 1] else 6 if shape == [3, 2] else 5 if flush else 4 if top >= 0 else 3 if shape[0] == 3 else 2 if shape == [2, 2, 1] else 1 if shape[0] == 2 else 0
    return (cat, *([top] if top >= 0 else [x for _, x in n]))


def bacc(cs): return sum({12: 1, 11: 0, 10: 0, 9: 0, 8: 0}.get(c >> 2, (c >> 2) + 2) for c in cs) % 10


def jack(cs):
    sums = [sum(x) for x in itertools.product(*[(1, 11) if c >> 2 == 12 else (min((c >> 2) + 2, 10),) for c in cs])]
    return max([x for x in sums if x <= 21], default=-1)


def both(hand, board, side):
    """Best Omaha hand, then the best second hand among the pairs that make it."""
    L = []
    for pair in itertools.combinations(hand, 2): L.append((max(high((*pair, *b)) for b in itertools.combinations(board, 3)), side([c for c in hand if c not in pair])))
    return max(L)


def split(s, side):
    won, prev, live = [0] * 6, 0, [i for i in range(6) if s["live"][i]]
    R = [[both(c, b, side) if i in live else None for i, c in enumerate(s["cards"])] for b in s["boards"]]
    for lv in sorted({s["put"][i] for i in live}):
        whole = sum(max(0, min(x, lv) - prev) for x in s["put"]); prev, el = lv, [i for i in live if s["put"][i] >= lv]; two = len(R) == 2
        for n, r in enumerate(R):
            cut = lambda x: x if not two else x // 2 if n else x - x // 2
            for h, amount in ((0, cut(whole - whole // 2)), (1, cut(whole // 2))):
                q = 0 if h and all(r[i][1] < 0 for i in el) else h; m = max(r[i][q] for i in el); w = [i for i in el if r[i][q] == m]
                for k, i in enumerate(w): won[i] += amount // len(w) + (k < amount % len(w))
    return won


def one(job):
    game, w, h, what = job; side = bacc if game == "omahabac" else jack; tag = f"{game}-{what}-{w}"
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, bypass_csp=True).new_page(); errs = []
        g.set_default_timeout(30000); g.on("pageerror", lambda e: errs.append(str(e)[:200])); g.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        if what == "values": g.add_init_script("window.still=true")
        g.goto(f"{URL}?game={game}"); g.wait_for_timeout(600); assert not errs, errs; ev = g.evaluate; shot = lambda n: g.screenshot(path=OUT / f"{tag}-{n}.png")
        if what == "values":
            rng = random.Random(7); deals = [rng.sample(range(52), 60 // 6) for _ in range(400)]
            got = ev("L=>{setGame();return L.map(d=>{const r=both(d.slice(0,5),d.slice(5));return[r.o.cat,r.o.k,r.d.k]})}", deals); want = [both(d[:5], d[5:], side) for d in deals]
            assert all(x[0] == y[0][0] and x[2] == y[1] for x, y in zip(got, want)), "a hand is valued differently"
            for i in range(399): assert (got[i][1] > got[i + 1][1]) == (want[i][0] > want[i + 1][0]), "two hands compare differently"
            b.close(); return f"ok {tag}: 400 random hands match"
        ev("cfg.speed=3;window.agree=1;window.rolls=0;bot=" + ("p=>G.pre&&p.stack?['raise',most(p)]:['call'];P.forEach((p,i)=>p.stack=[1500,700,2001,1500,933,2000][i]);0" if what == "allin" else "()=>['call'];0"))
        for _ in range(14):
            g.wait_for_function("!!(turn||G.over||G.ask)")
            if ev("!!G.over"): break
            g.wait_for_timeout(400)
            if ev("!!G.ask"): g.keyboard.press("2"); g.wait_for_function("!G.ask")
            else: ev("turn&&turn(" + ("P[0].stack>call()?['raise',most(P[0])]:['call'])" if what == "allin" else "['call'])"))
            if ev("board.length==3"): shot("0flop")
        g.wait_for_function("G.over&&$('#msg').classList.contains('on')&&/:/.test($('#msg').textContent)")
        s = ev("({live:P.map(p=>!!p.live),put:P.map(p=>p.put),stack:P.map(p=>p.stack),cards:P.map(p=>p.cards),boards:G.two?G.boards:[board]})"); shot("1omaha")
        g.wait_for_function("/^(Bacc|Blackjack)/.test($('#msg').textContent)"); g.wait_for_timeout(350); shot("2side"); said = g.locator("#msg").text_content(); g.wait_for_function("!!G.paid")
        got = [x - y for x, y in zip(ev("P.map(p=>p.stack)"), s["stack"])]; assert got == split(s, side), (got, split(s, side)); assert what != "allin" or len(s["boards"]) == 2
        assert not errs, errs[:3]; b.close(); return f"ok {tag}: {said}, chips {got}"


if __name__ == "__main__":
    bad = 0; jobs = [(g, 390, 664, "play") for g in ("omahabac", "omahajack")] + [(g, 1280, 720, "allin") for g in ("omahabac", "omahajack")] + [(g, 1280, 720, "values") for g in ("omahabac", "omahajack")]
    with ProcessPoolExecutor(6) as ex:
        todo = {ex.submit(one, j): j for j in jobs}
        for f in as_completed(todo):
            try: print(f.result(), flush=True)
            except Exception as e: bad += 1; print("FAIL", todo[f], type(e).__name__, str(e)[:250], [x.strip()[-60:] for x in str(e.__cause__).splitlines() if "check_sidegames.py" in x][-1:], flush=True)
    sys.exit(bool(bad))
