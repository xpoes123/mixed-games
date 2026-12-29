"""The end of an evening and the first hand of a game, on the real page at five sizes: the last round, leaving in half an hour, Leave
near at hand, a pause as a guest sees it, and that the line that says what a game is lies on no seat, card or button in any game.
  ~/code/games/games/venv/bin/python tools/check_evening.py [--only size]   Pictures in ~/data/mixed-games/shots/evening"""
import argparse
import re
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/evening"
SIZES.update({"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)})
LOTS = ["auction", "auctionplo"]
GAMES = ["pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "tictac", "tesseract", "drawmaha", "drawmaha49", "pass49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc"]
BID = re.compile("^(Bid|No bid)")
COVERED = """()=>{const out=[],lines=[...document.querySelectorAll('.made.first,.notice.first p')],inView=e=>e.checkVisibility({opacityProperty:true});
for(const l of lines){const d=document.createRange();d.selectNodeContents(l);const a=d.getBoundingClientRect();if(!inView(l))out.push('hidden');if(l.matches('.made')&&a.height>38)out.push('three lines: '+l.textContent);if(a.left<4||a.right>innerWidth-4)out.push('cut: '+l.textContent);if(l.matches('p')&&l.scrollHeight>l.clientHeight+1)out.push('cut: '+l.textContent);
for(const e of document.querySelectorAll('.seat:not(.empty) .plate,.card,.bar button,.later button,.later label,#top button,.tag:not(:empty),.bar .size,.bar input,.pot span,.msg.on span,.dealer')){const b=e.getBoundingClientRect(),by=e.matches('.later button')?7:1;/* its words begin that far in */
if(inView(e)&&b.width&&a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-by&&b.top<a.bottom-1)out.push(l.textContent.slice(0,20)+' on '+e.className+' '+e.textContent.slice(0,12))}}return out}"""


def check(pw, size):
    bad = []
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
    p.g.set_default_timeout(8000)
    g, first = p.g, p.g.locator(".made.first, .notice.first")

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
        p.setting(part=tab or "You")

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
            if GAMES.index(game) % 2:  # until the flop, for who has not acted
                while p.sim.t.hand.view(None)["street"] == "preflop": p.sim.passive()
                p.push()
                g.wait_for_timeout(1500)
            else:
                while p.sim.who() != p.sim.ids[0]: p.sim.passive()
                p.push()
                g.wait_for_timeout(900)
                need(first.count() == 1, f"{game}: gone before their turn")
                turn = g.locator("section.bar[aria-label='Your action']:not(.wait) .go .a.call")
                turn.wait_for()
                g.wait_for_timeout(600)  # a press just as the buttons come does not count, and a busy machine draws late
                turn.click()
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
        g.locator("#nav-table:visible, #nav-players:visible").first.click()
        g.wait_for_timeout(500)
        out_, view = g.locator(".quickrow").get_by_role("button", name="Leave"), g.viewport_size
        box = out_.bounding_box()
        need(box and box["y"] + box["height"] <= view["height"], "Leave is out of sight")
        shot("players")
        out_.click()
        shot("leave")
        g.locator("dialog[open]").get_by_role("button", name="30 min").click()
        g.wait_for_timeout(300)
        need(p.sent[-1]["type"] == "leaving" and p.sent[-1]["minutes"] == 30 and not g.locator("dialog[open]").count(), "In 30 min was not sent")
        out_.click()
        need("you leave in 30 min" in g.locator("dialog[open]").inner_text(), "the dialog does not know")
        g.locator("dialog[open]").get_by_role("button", name="Take it back").click()
        g.wait_for_timeout(300)
        need(not t.leaving, "not taken back")
        d = g.locator("dialog[open]")
        out_.click()
        need(d.evaluate("d=>d.scrollHeight<=d.clientHeight+1&&d.getBoundingClientRect().top>=0"), "the dialog of Leave does not fit")
        need(not (small := d.evaluate("d=>[...d.querySelectorAll('button')].filter(b=>b.scrollWidth>b.clientWidth||b.offsetHeight<44||b.offsetWidth<44).map(b=>b.textContent)")), f"too small in Leave: {small}")
        d.get_by_role("button", name="10 hands").click()
        g.wait_for_timeout(300)
        need(t.leaving_hands == {ids[0]: 10} and not d.count(), f"10 hands: {t.leaving_hands}")
        out_.click()
        need("you leave in 10 hands" in d.inner_text(), "the dialog does not know the hands")
        shot("leave-said")
        d.get_by_role("button", name="Take it back").click()
        g.wait_for_timeout(300)
        out_.click()
        d.get_by_role("button", name="Other").click()
        own, sent = d.get_by_role("textbox"), len(p.sent)
        own.press("Enter")
        own.press_sequentially("0a")
        own.press("Enter")
        g.wait_for_timeout(300)
        need(len(p.sent) == sent and own.input_value() == "", "Enter without a number does something")
        own.press_sequentially("123")
        shot("leave-other")
        need(d.get_by_role("button", name="In 12 hands").is_visible(), "the button does not say the number")
        own.press("Enter")
        g.wait_for_timeout(300)
        need([m["type"] for m in p.sent[sent:]] == ["leaving"] and t.leaving_hands == {ids[0]: 12} and not d.count(), f"Enter sent {p.sent[sent:]}")
        t.command(ids[0], {"type": "leaving", "hands": None}, s.now)
        p.push()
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

        # in so many hands: the seats count, and I am asked when mine have been played
        for i, n in ((0, 1), (1, 99), (3, 8), (4, 2), (5, 1)):
            t.command(ids[i], {"type": "leaving", "hands": n}, s.now)
        p.push()
        shot("marks-hands")
        tags = lambda: sorted(g.locator(".seat .tag:not(:empty)").all_inner_texts())
        need(tags() == ["1 hand left", "2 hands left", "8 hands left", "99 hands left"], f"hands: {tags()}")
        need(not (cut := g.evaluate("[...document.querySelectorAll('.tag:not(:empty)')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent)")), f"hands cut: {cut}")
        fold()
        s.next()
        p.push()
        g.wait_for_timeout(2500)
        need("time to leave" not in said() and tags() == ["1 hand left", "7 hands left", "98 hands left", "Last hand"], f"in the last hand: {tags()} {said()!r}")
        shot("marks-last-hand")
        fold()
        p.push()
        g.locator(".notice", has_text="It is time to leave").wait_for()
        shot("hands-over")
        s.next()
        p.push()
        g.wait_for_timeout(2500)
        need(tags() == ["6 hands left", "97 hands left", "Last hand", "Leaving"] and "time to leave" in said(), f"after it: {tags()} {said()!r}")
        t.command(ids[0], {"type": "last_round", "on": True}, s.now)  # over with the question still open: one question only
        t.closing["left"] = []
        t.closing["over"], t.status = True, "paused"
        fold()
        p.push()
        d.wait_for(timeout=9000)
        need("Settle up" in d.inner_text(), "no Settle up")
        g.keyboard.press("Escape")
        shut()
        need("The last round is over." in said() and "time to leave" not in said(), f"two questions: {said()!r}")
        g.wait_for_timeout(600)  # a notice that has just come takes no press
        g.locator(".notice").get_by_role("button", name="Play on").click()
        g.wait_for_timeout(600)
        g.locator(".notice").get_by_role("button", name="Stay", exact=True).click()
        g.wait_for_timeout(300)
        need(ids[0] not in t.leaving_hands, "Stay does not stay after hands")
        for i in ids: t.command(i, {"type": "leaving", "minutes": None}, s.now)
        s.now += 5
        t.tick(s.now)
        p.push()
        g.wait_for_timeout(900)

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
