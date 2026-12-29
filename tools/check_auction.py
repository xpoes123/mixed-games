"""The auction on the real page, at five sizes: bids, picks, the look and the cards turned over. Pictures and measurements.
  ~/code/games/games/venv/bin/python tools/check_auction.py [--out DIR] [--size NAME] [--game auction|auctionplo|auctionbacc]
Get 0 problems, then LOOK at the pictures."""
import argparse
import os

from check_table import Browser, Sim, Two, sync_playwright
from check_watch import view, watched

SIZES = ("low-phone", "iphone", "sideways", "portrait", "wide")

# Nothing of the auction lies on anything else, every lot can be pressed, and a card that is turned over has no face in the page.
CHECK = r"""()=>{const E=[],T=document.querySelector('#table'),box=e=>e.getBoundingClientRect(),up=e=>e.offsetParent!==null&&getComputedStyle(e).visibility!='hidden'&&+getComputedStyle(e).opacity>.2;
const lots=[...T.querySelectorAll('.card.lot')],hit=(a,b,m=1)=>a.left<b.right-m&&b.left<a.right-m&&a.top<b.bottom-m&&b.top<a.bottom-m;
const all=(q)=>[...T.querySelectorAll(q)].filter(up).filter(e=>box(e).width);
const things=[...all('.seat:not(.empty) .plate').map(e=>['a plate',e]),...all('.pot span,.pot small').map(e=>['the pot',e]),...all('.msg.on span').map(e=>['the words',e]),...all('.stage>.card:not(.lot)').map(e=>['a card at a seat',e]),...all('.chips .pile,.chips .amt').map(e=>['a bet',e]),...all('.bar:not(.none) .size,.dealer').map(e=>['the sizes or the button',e]),...all('.mark span').map(e=>['the name',e])];
for(const l of lots){const b=box(l);if(b.left<0||b.right>innerWidth)E.push('a lot leaves the screen');if(b.width>130||b.height<26)E.push('a lot has the wrong size');for(const [n,e] of things)if(hit(b,box(e),2))E.push('a lot lies on '+n)}
if(lots.length)for(const c of T.querySelectorAll('.stage>.card.up:not(.lot):not(.mine)')){const back=[...T.querySelectorAll('.stage>.card:not(.up)')].map(box),b=box(c);if(!back.some(x=>Math.abs(x.top-b.top)<12&&Math.abs(x.left-b.left)<b.width*1.8))E.push('an open pick lies apart from its backs')}
const rest=things.filter(([n])=>n!='the name');for(let i=0;i<rest.length;i++)for(let j=i+1;j<rest.length;j++){const [a,x]=rest[i],[b,y]=rest[j];if(a==b||[a,b].includes('a plate')&&[a,b].includes('a card at a seat')||a=='the sizes or the button'&&b=='the sizes or the button')continue;if([a,b].includes('the sizes or the button')&&[a,b].some(n=>n=='a plate'||n=='a card at a seat'))continue;if(hit(box(x),box(y),2))E.push(a+' and '+b+' touch')}
for(const c of T.querySelectorAll('.stage>.card:not(.lot)'))if(!c.classList.contains('up')&&c.querySelector('.f').childNodes.length)E.push('a face that is turned down is still in the page');
for(const e of all('.plate .n'))if(e.scrollWidth>e.clientWidth+1&&!/Longname/.test(e.textContent)&&/^(Bid|No bid|Has bid)/.test(e.textContent))E.push('cut: '+e.textContent);
return {errors:[...new Set(E)],lots:lots.length,w:lots[0]&&box(lots[0]).width,words:T.querySelector('.msg').textContent}}"""


KINDS = {  # what else can be going on: (Sim, Browser)
    "": ({}, {}), "blind": ({}, {}), "calm": ({}, {}), "keys": ({}, {}), "watch": ({}, {"status": "watching"}),
    "cents": ({"cents": True, "blinds": (2500, 5000), "stacks": [1234575] * 6}, {}), "bb": ({}, {"unit": "bb", "panel": True}),
    "bomb": ({"sides": {"bomb": 5, "choice": "random", "draw": "bombs"}}, {}), "double": ({}, {}),
    "bounty": ({"sides": {"bounty_card": 5}}, {}),  # its tag moves the lots down, and the last lot stays: beside the cards that the seats below have taken
}


def run(pw, size, game, out, n=6, kind=""):
    bad, tag = [], f"{size}-{game}-{n}{kind and '-' + kind}"
    sim, page = KINDS[kind]
    br = Browser(pw, size, mobile=size in ("low-phone", "iphone", "sideways"), **page)
    s = br.sim = Sim(n, Two(game) if kind == "double" else game, auction=True, **sim)
    while kind == "blind" and next(p["bet"] for p in s.t.hand.view(None)["players"] if p["seat"] == 0) != 20 or kind == "bomb" and not s.t.hand.view(None).get("bomb"):
        s.auction()
        while s.t.hand:
            s.act("fold")
        s.now = s.t.next_at
        s.t.tick(s.now)
    if kind == "watch":
        watched(s)
        s.view = lambda: view(s)
    if kind == "calm":
        br.g.emulate_media(reduced_motion="reduce")
    t, g = s.t, br.g
    seat = {i: t.people[p].seat for i, p in enumerate(s.ids)}

    def shot(name):
        r = g.evaluate(CHECK)
        bad.extend(f"{tag} {name}: {e}" for e in r["errors"])
        g.screenshot(path=f"{out}/{tag}-{name}.png")
        print(tag, name, f"lots {r['lots']} width {round(r['w'] or 0)}", "|", r["words"], flush=True)

    def bid(i, amount):
        s.now += .1
        t.command(s.ids[i], {"type": "bid", "hand": t.hand_id, "amount": amount}, s.now)

    def pick(best=True):
        br.catch_up()  # or the page thinks its five seconds are over
        s.now += .5
        t.command(t._actor().id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": "take", "cards": [min(set(range(n + 1)) - set(t.hand.auction["taken"])) if kind == "bounty" else t.hand.usual_lot()]}, s.now)

    br.still(s.view(), 200)
    shot("1-bids")
    if n > 2:
        bid(2, 200)
    bid(1, 40)
    br.still(s.view(), 200)
    g.wait_for_timeout(400)
    if kind == "watch":
        if g.locator(".bar button:visible").count():
            bad.append(f"{tag}: buttons for somebody who watches")
        bid(0, 40)
    elif kind == "keys":
        g.keyboard.press("2")
        g.keyboard.press("r")
    else:
        if n > 3:
            g.locator(".bar .p").nth(1).click()
        g.locator(".a.raise").click()
    g.wait_for_timeout(500)
    if kind != "watch" and not any(m["type"] == "bid" for m in br.sent):
        bad.append(f"{tag}: the bid was not sent")
    shot("2-bid-sent")
    for i in range(3, n):
        bid(i, [60, 0, 110][i - 3])
    br.give(s.view())
    g.wait_for_timeout(1700)
    shot("3-revealed")
    me, guard = t.people[s.ids[0]].seat, 0
    while t.hand.waiting != "look" and guard < 9:
        guard += 1
        if t.hand.to_act == me and kind != "watch":
            g.wait_for_timeout(500)
            shot("4-my-pick")
            was = len(br.sent)
            lot, card = t.hand.usual_lot(), g.locator(".card.lot").first
            if kind == "keys":
                g.keyboard.press(str(lot + 1))
            else:
                card.click()
            g.wait_for_timeout(450)
            if len(br.sent) != was or g.locator(".card.lot.lifted").count() != 1 or not g.inner_text(".dr").startswith("Take "):
                bad.append(f"{tag}: one press should lift the card and name it on the button")
            shot("4-lifted")
            if kind == "bounty":  # nothing more: it goes when the time is over
                g.wait_for_timeout(5000)
            elif kind == "keys":
                g.keyboard.press("c")
            elif n > 3:
                card.click()
            else:
                g.click(".dr")
            g.wait_for_timeout(150)
            g.screenshot(path=f"{out}/{tag}-5-flying.png")
            g.wait_for_timeout(700)
            if len(br.sent) == was or br.sent[-1].get("action") != "take":
                bad.append(f"{tag}: the pick was not sent")
                pick()
        else:
            pick()
            br.give(s.view())
            g.wait_for_timeout(700)
    g.wait_for_timeout(300)
    shot("6-look")
    s.now = t.deadline
    t.tick(s.now)
    br.give(s.view())
    g.wait_for_timeout(180)
    g.screenshot(path=f"{out}/{tag}-7-turning.png")
    g.wait_for_timeout(1400)
    shot("8-play")
    if left := g.locator(".card.lot").count():
        bad.append(f"{tag}: {left} open cards are still there")
    br.still(s.view(), 200)
    shot("9-reload")
    bad.extend(f"{tag}: {e}" for e in br.errs)
    br.b.close()
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="out")
    a.add_argument("--size")
    a.add_argument("--game")
    a.add_argument("--kind", choices=[k for k in KINDS if k], nargs="*")
    a.add_argument("--players", type=int, nargs="*", default=[6, 2])
    o = a.parse_args()
    os.makedirs(o.out, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in SIZES if not o.size else [o.size]:
            for game in ("auction", "auctionplo", "auctionbacc") if not o.game else [o.game]:
                for n, kind in [(6, k) for k in o.kind] if o.kind else [(n, "") for n in o.players]:
                    bad += run(pw, size, game, o.out, n, kind)
    print("\n".join(bad))
    print(len(bad), "problems")
    raise SystemExit(bool(bad))
