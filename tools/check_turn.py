"""Whose turn it is: one plate clearly lighter than the others with an edge that runs out, at every seat, on several tables, beside a streak, squid and a bounty card. On the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_turn.py [--out DIR] [--size NAME,...]
It is clear when somebody who has never seen the table says at once from one picture whose turn it is."""
import argparse
from pathlib import Path

from check_table import MORE, PHONES, SIZES, Browser, Sim, sync_playwright

SIZES |= MORE | {"plain-laptop": (1366, 768)}
PHONES |= {"low-phone"}
SEEN = """()=>{const L=c=>{const[r,g,b]=c.match(/[\\d.]+/g).slice(0,3).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b},C=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
  const all=[...document.querySelectorAll('.seat:not(.empty)')].map(e=>{const s=q=>getComputedStyle(e.querySelector(q)),bg=L(s('.plate').backgroundColor);return{slot:+e.dataset.slot,act:e.classList.contains('act'),win:e.classList.contains('win'),bg,text:Math.min(C(bg,L(s('.n').color)),C(bg,L(s('.st').color))),edge:+s('.ring').opacity,ring:s('.ring').getPropertyValue('--ring').trim(),dim:+s('.plate').opacity,t:+s('.ring').getPropertyValue('--t')}});
  return{act:all.filter(x=>x.act),win:all.filter(x=>x.win),edges:all.filter(x=>x.edge>.02).map(x=>x.slot),rest:Math.max(...all.filter(x=>!x.act&&!x.win).map(x=>x.bg)),C:all.every(x=>x.act)?[]:all.filter(x=>x.act).map(x=>C(x.bg,Math.max(...all.filter(y=>!y.act&&!y.win).map(y=>y.bg))))}}"""


def lit(x, slots, name, bad):
    """These seats have the turn and nobody else, and their plates differ from all others."""
    if [y["slot"] for y in x["act"]] != slots or x["edges"] != slots: bad.append(f"{name}: lit {[y['slot'] for y in x['act']]}, edges {x['edges']}, not {slots}")
    bad += [f"{name}: the plate is only {c:.1f} times as light as the others" for c in x["C"] if c < 2]
    bad += [f"{name}: the plate is dimmed" for y in x["act"] if y["dim"] < 1]
    bad += [f"{name}: words on the plate {y['text']:.1f}" for y in x["act"] if y["text"] < 6.5]


def check(pw, size, out, bad):
    p = Browser(pw, size); g, ev, n = p.g, p.g.evaluate, 0
    looks = [("orig", "classic")] if size not in ("low-phone", "plain-laptop") else [("orig", "classic"), ("ink", "classic"), ("slate", "classic")]
    for felt, cloth in looks:
        g.add_init_script(f"localStorage.setItem('poker-table','{{\"felt\":\"{felt}\",\"cloth\":\"{cloth}\"}}')"); g.reload(); g.wait_for_timeout(900)
        n += 1; s = p.sim = Sim(6, sides={"hot_streak": 50, "bounty_card": 20, "side": "squid", "side_amount": 100}, now=1_000_000.0 + 5000 * n); s.version = 1000 * n
        s.t.streak = {"person": s.ids[2], "won": 5}
        def shot(what): g.screenshot(path=f"{out}/{size}-{felt}-{what}.png")
        for i in range(6):
            s.t.round["people"] = {who: (j * 2 + 1) % 4 for j, who in enumerate(s.ids)}
            for what, left in (("turn", 19000), ("late", 1500), ("bank", -9000), ("bank-late", -27000), ("away", 4000)):
                p.catch_up(); v = s.view(); seat = v["timer"]["seat"]  # real time has gone by
                w = {**v, "timer": {**v["timer"], "deadline": v["now"] + left, "bank_deadline": v["now"] + left + 30000}}
                if what == "away": w["people"] = [{**q, "away": True, "connected": False} if q["seat"] == seat else q for q in w["people"]]
                p.still(w, 300); x = ev(SEEN); lit(x, [seat], f"{size} {felt} seat {seat} {what}", bad)
                want = {"turn": 19 / 30, "late": .05, "bank": .7, "bank-late": .1, "away": 4 / 30}[what]
                if x["act"] and abs(x["act"][0]["t"] - want) > .05: bad.append(f"{size} seat {seat} {what}: {x['act'][0]['t']:.2f} of the edge is left, not {want:.2f}")
                if x["act"] and x["act"][0]["ring"] != {"turn": "#fff", "bank": "#f0b23a"}.get(what, "#ff6f7d"): bad.append(f"{size} seat {seat} {what}: the edge is {x['act'][0]['ring']}")
                if what == "turn" or seat == 3: shot(f"{what}-{seat}")
            s.passive()
        while s.t.hand: s.passive() if s.t._actor().id == s.ids[1] else s.act("fold")
        p.still({**s.view(), "rebuy_wait": None}, 200); x = ev(SEEN)
        if x["edges"] or x["act"] or [y["slot"] for y in x["win"]] != [1]: bad.append(f"{size} {felt}: after the hand {x}")
        shot("won")
    # everybody passes cards at once: all who are waited for
    s = p.sim = Sim(6, game="pass49", now=1_100_000.0); s.version = 90_000
    while not s.t.passing: s.passive()
    p.still(s.view(), 300); lit(ev(SEEN), [y["slot"] for y in ev(SEEN)["act"]], f"{size} pass", bad); g.screenshot(path=f"{out}/{size}-pass.png")
    if len(ev(SEEN)["act"]) < 2: bad.append(f"{size}: only {ev(SEEN)['act']} are waited for")
    # played at the speed of bots, with and without motion: never two at once, and nothing flashes
    for calm in (False, True):
        if calm: g.emulate_media(reduced_motion="reduce")
        s = p.sim = Sim(6, now=1_200_000.0 + 9000 * calm); s.version = 100_000 + 5000 * calm; p.still(s.view(), 200)
        ev("()=>{const look=" + SEEN + ";window.seen=[];clearInterval(window.seer);window.seer=setInterval(()=>seen.push({at:performance.now(),...look()}),30)}")
        for i in range(8 if calm else 14):
            s.passive(); p.push()
            for k in range(3):
                g.wait_for_timeout(300)
                if size in ("low-phone", "plain-laptop") and not calm and 1 <= i < 5: g.screenshot(path=f"{out}/{size}-play-{i}-{k}.png")
        seen = ev("(clearInterval(seer),seen)")
        if any(len(y["act"]) > 1 or len(y["edges"]) > 1 for y in seen): bad.append(f"{size}{' calm' * calm}: two are lit at once")
        turns = [y["act"][0]["slot"] if y["act"] else None for y in seen]; moves = sum(a != b for a, b in zip(turns, turns[1:])); print(size, "calm" * calm, "turn moved or went", moves, "times in", round((seen[-1]["at"] - seen[0]["at"]) / 1000, 1), "s", flush=True)
        light = max(y["bg"] for x in seen for y in x["act"]);
        if light > .2: bad.append(f"{size}: the plate flashes, {light:.2f}")
    bad += [f"{size}: page error {e}" for e in p.errs]; p.b.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/turn")); ap.add_argument("--size", default="low-phone,iphone,sideways,tablet,plain-laptop")
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True); bad = []
    with sync_playwright() as pw:
        for size in o.size.split(","): check(pw, size, o.out, bad)
    print("\n".join(bad)); print(len(bad), "problems")
