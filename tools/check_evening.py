"""The end of an evening and the first hand of a game, on the real page at five sizes: the last round, leaving in half an hour, Leave
near at hand, a pause as a guest sees it, and that the two lines of rules lie on no seat, card or button in any game.
  ~/code/games/games/venv/bin/python tools/check_evening.py [--only size]   Pictures in ~/data/mixed-games/shots/evening"""
import argparse
import re
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/evening"
SIZES.update({"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)})
LOTS = ["auction", "auctionplo"]
GAMES = ["pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "sojack", "sodraw", "tictac", "tesseract", "drawmaha", "drawmaha49", "pass49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc"]
BID = re.compile("^(Bid|No bid)")
COVERED = """()=>{const out=[],lines=[...document.querySelectorAll('.notice.first p')],inView=e=>e.checkVisibility({opacityProperty:true});
for(const l of lines){const a=l.getBoundingClientRect();if(l.scrollHeight>l.clientHeight+1)out.push('cut: '+l.textContent);
for(const e of document.querySelectorAll('.seat:not(.empty) .plate,.card,.bar button,.later button,.later label,#top button,.tag:not(:empty),.bar .size,.bar input,.pot span,.msg.on span,.dealer')){const b=e.getBoundingClientRect();
if(inView(e)&&b.width&&a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1)out.push(l.textContent.slice(0,20)+' on '+e.className+' '+e.textContent.slice(0,12))}}return out}"""


def check(pw, size):
    bad = []
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
    p.g.set_default_timeout(8000)
    g, first = p.g, p.g.locator(".notice.first")

    def need(ok, what):
        ok or bad.append(what)

    def shot(name):
        g.wait_for_timeout(500)
        g.screenshot(path=OUT / f"{size}-{name}.png")

    def said():
        return g.locator("#notices").inner_text().replace("\n", " ")

    def deal(game, n=6, **sim):
        """Another table for the same page, which goes on counting from the last."""
        was, p.sim = p.sim, Sim(n, game, now=p.sim.now + 60 if p.sim else 1_000_000.0, **sim)
        if was: p.sim.version = was.version
        p.push()

    def fold():
        while p.sim.t.hand:
            p.sim.act("fold")

    def settings(tab=None):
        g.locator("#nav-settings").click()
        if tab: g.get_by_role("tab", name=tab).click()

    def shut():
        g.locator("#panel").get_by_role("button", name="Close panel").click()

    try:
        for game in LOTS:  # the lines while the lots lie open. They are about the bids, and go when all bids are in, also when one's own never came
            for n in (3, 6):
                deal(game, n, auction=True)
                g.wait_for_timeout(2600)
                need(first.count() == 1, f"{game} {n}: no first lines")
                need(not (over := g.evaluate(COVERED)), f"{game} {n}: {over}")
                shot(f"first-{game}-{n}")
                p.sim.now = p.sim.t.deadline
                p.sim.t.tick(p.sim.now)
                p.push()
                g.wait_for_timeout(300)
                need(p.sim.t.hand.auction["phase"] == "picks" and first.count() == 0, f"{game} {n}: the lines stay when the picks begin")
                g.evaluate("localStorage.removeItem('poker.played')")
            deal(game, auction=True)
            g.locator("section.bar.bidding").wait_for(state="attached")
            g.wait_for_timeout(1000)  # a press just as the buttons come does not count
            sent = len(p.sent)
            g.locator("section.bar").get_by_role("button", name=BID).first.click()
            g.wait_for_timeout(700)
            need([m["type"] for m in p.sent[sent:]] == ["bid"], f"{game}: sent after a bid: {p.sent[sent:]}")
            need(first.count() == 0, f"{game}: the lines stay after a bid")
            shot(f"bid-{game}")
        for game in GAMES:
            deal(game)
            g.wait_for_timeout(2600)
            need(first.count() == 1, f"{game}: no first lines")
            need(not (over := g.evaluate(COVERED)), f"{game}: {over}")
            shot(f"first-{game}")
            if GAMES.index(game) % 2: first.locator("p").first.click()
            else:
                while p.sim.who() != p.sim.ids[0]: p.sim.passive()
                p.push()
                g.wait_for_timeout(900)
                need(first.count() == 1, f"{game}: gone before their turn")
                g.locator("section.bar .go .a.call").click()
            g.wait_for_timeout(200)
            need(first.count() == 0, f"{game}: the lines stay")
        deal("plo")
        s = p.sim
        t, ids = s.t, s.ids
        t.people[ids[1]].name = "Bartholomew"
        p.push()
        g.wait_for_timeout(900)
        need(first.count() == 0, "said a second time")

        # leaving in so many minutes: my own, and somebody else's
        settings()
        g.wait_for_timeout(500)
        box, view = g.get_by_role("button", name="Leave table").bounding_box(), g.viewport_size
        need(box and box["y"] + box["height"] <= view["height"], "Leave table is out of sight")
        shot("settings")
        g.get_by_role("button", name="Leave table").click()
        shot("leave")
        g.locator("dialog[open]").get_by_role("button", name="In 30 min").click()
        g.wait_for_timeout(300)
        need(p.sent[-1]["type"] == "leaving" and p.sent[-1]["minutes"] == 30 and not g.locator("dialog[open]").count(), "In 30 min was not sent")
        g.get_by_role("button", name="Leave table").click()
        need("you leave in 30 min" in g.locator("dialog[open]").inner_text(), "the dialog does not know")
        g.locator("dialog[open]").get_by_role("button", name="Take it back").click()
        g.wait_for_timeout(300)
        need(not t.leaving, "not taken back")
        shut()
        for i, m in ((1, 60), (3, 30), (4, 15)):
            t.command(ids[i], {"type": "leaving", "minutes": m}, s.now)
        t.leaving[ids[5]] = s.now - 5  # their time is over
        p.push()
        shot("marks")
        tags = g.locator(".seat .tag:not(:empty)").all_inner_texts()
        need(sorted(tags) == ["15 min left", "30 min left", "60 min left", "Leaving"], f"marks: {tags}")
        need(not (cut := g.evaluate("[...document.querySelectorAll('.tag:not(:empty)')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent)")), f"marks cut: {cut}")
        t.leaving[ids[0]] = s.now + 2
        p.push()
        need("time to leave" not in said(), "asked too early")
        g.wait_for_timeout(2600)  # nothing comes from the server
        need("It is time to leave" in said(), "not asked when the time is over")
        shot("time-over")
        g.locator(".notice").get_by_role("button", name="Leave", exact=True).click()
        need("Leave the table?" in g.locator("dialog[open]").inner_text(), "Leave does not ask first")
        g.keyboard.press("Escape")
        g.locator(".notice").get_by_role("button", name="Stay", exact=True).click()
        g.wait_for_timeout(300)
        need(ids[0] not in t.leaving and "time to leave" not in said(), "Stay does not stay")

        # the last round
        settings("Host")
        g.get_by_role("button", name="Last round", exact=True).click()
        g.wait_for_timeout(400)
        need("Last round 6 more hands" in g.locator(".ptable").inner_text().replace("\n", " "), "the felt does not say it")
        need(g.get_by_role("button", name="Take the last round back").is_visible(), "cannot be taken back")
        shot("host")
        shut()
        shot("last-round")
        need("6 more hands" in g.locator("#game").inner_text(), f"the bar says {g.locator('#game').inner_text()!r}")
        need(not g.evaluate("(e=>e.scrollWidth>e.clientWidth+1||e.scrollWidth>document.querySelector('#game').clientWidth||e.getBoundingClientRect().right>document.querySelector('#game').getBoundingClientRect().right-20)(document.querySelector('#game small'))"), "the hands left are cut")
        for n in range(6, 0, -1):
            fold()
            p.push()
            g.wait_for_timeout(150)
            need(not g.locator("dialog[open]").count(), "Settle up came too early")
            s.next()
            p.push()
        g.wait_for_timeout(700)
        need("Last hand" in g.locator("#game").inner_text(), "the bar does not say Last hand")
        shot("last-hand")
        fold()
        p.push()
        g.wait_for_timeout(300)
        s.now += 30
        t.tick(s.now)
        need(t.status == "paused", "the table did not pause")
        p.push()
        g.locator("dialog[open]", has_text="Settle up").wait_for(timeout=9000)
        shot("over")
        need("being played" not in g.locator("dialog[open]").inner_text(), "Settle up speaks of a hand")
        g.keyboard.press("Escape")
        shut()
        p.push()
        shot("over-table")
        need(not g.locator("dialog[open]").count(), "Settle up came twice")
        need("The last round is over." in said(), "no notice at the end")
        g.locator(".notice").get_by_role("button", name="Play on").click()
        g.wait_for_timeout(400)
        need(t.status == "playing" and t.closing is None, "Play on does not")

        # a pause, as a guest sees it; and a seat that is empty again keeps no result
        t.host = ids[1]
        t.command(t.host, {"type": "pause"}, s.now)
        p.push()
        g.wait_for_timeout(300)
        need("Pausing after this hand." in said(), f"a guest reads {said()!r}")
        shot("guest-pausing")
        while t.hand: s.passive()
        p.push()
        g.wait_for_timeout(9000)
        need("The game is paused." in said(), f"a guest reads {said()!r}")
        t.command(ids[2], {"type": "leave"}, s.now)
        p.push()
        shot("guest-paused")
        need(not g.evaluate("[...document.querySelectorAll('.seat.empty .under *')].some(e=>e.textContent&&e.checkVisibility())"), "an empty seat has a result")
        bad.extend(p.errs)
    except Exception as e:  # noqa: BLE001
        g.screenshot(path=OUT / f"{size}-FAIL.png")
        bad.append(f"{type(e).__name__} {str(e)[:500]}")
    p.b.close()
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    only = ap.parse_args().only
    OUT.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in ("360x560", "390x664", "740x360", "820x1100", "1366x768"):
            if only in (None, size):
                bad = check(pw, size)
                wrong += len(bad)
                print(size, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
