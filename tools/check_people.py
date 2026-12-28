"""Sitting somebody out, and one ledger line for one person, pressed through on the real page at five sizes.
  ~/code/games/games/venv/bin/python tools/check_people.py [--only size]   Pictures in ~/data/mixed-games/shots/people"""
import argparse
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, SeatRequest, digest, parse, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/people"
SIZES.update({"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)})


def ask(s, i, name, stack):
    s.t.request(digest(str(i)), parse(SeatRequest, {"name": name, "stack": stack, "cents": True}), None, s.now)


def check(pw, size):
    bad = []
    p = Browser(pw, size, mobile=int(size.split("x")[0]) < 900)
    g, ev = p.g, p.g.evaluate

    def need(ok, what):
        ok or bad.append(what)

    def shot(name):
        g.wait_for_timeout(350)
        g.screenshot(path=OUT / f"{size}-{name}.png")
        wide = ev("()=>{const v=document.querySelector('.view:not([hidden])'),d=document.querySelector('dialog[open]');return [v&&v.scrollWidth>v.clientWidth+1,d&&d.scrollWidth>d.clientWidth+1,document.documentElement.scrollWidth>innerWidth]}")
        need(not any(wide), f"{name}: wider than its place {wide}")
        small = ev("()=>[...document.querySelectorAll('#view-players .btn,#view-ledger button')].filter(e=>e.checkVisibility()&&e.getBoundingClientRect().height<34).map(e=>e.textContent)")
        need(not small, f"{name}: too small to touch: {small}")

    def ledger():
        return [r.split("|") for r in ev("[...document.querySelectorAll('#view-ledger tbody tr')].map(r=>[...r.children].map(c=>(c.querySelector('span')||c).textContent).join('|'))")]

    try:
        s = p.sim = Sim(5, "nlhe", stacks=[2500] * 5, blinds=(25, 50), cents=True)
        t, ids = s.t, s.ids
        while s.t.hand:
            s.act("fold")
        t.command(t.host, {"type": "pause"}, s.now)
        a, h = t.people[ids[1]], t.people[t.host]
        a.name = "n punt"
        a.stack, h.stack, a.bought_in = a.stack + 226, h.stack - 226, a.bought_in
        t.command(ids[1], {"type": "leave"}, s.now)
        ask(s, 11, "npunts", 3000)
        p.push()
        shot("notice")
        need("Is it n punt, who left?" in g.locator("#notices").inner_text(), "the notice does not ask")
        g.keyboard.press("p")
        card = g.locator(".request")
        line = card.locator("select").first
        need(line.input_value() == "", "a line is chosen ahead")
        shot("request")
        line.select_option(index=1)
        need("n punt, bought in" in card.inner_text() and "Comes back with the" in card.inner_text(), "no result on the request")
        card.locator(".result").scroll_into_view_if_needed()
        shot("request-same")
        line.select_option(index=0)
        card.get_by_role("button", name="Approve").click()
        g.wait_for_timeout(200)
        need("line" not in p.sent[-1], "a new line was not a new line")

        row = g.locator(".person", has_text="Priya")
        row.get_by_role("button", name="Manage").click()
        shot("manage")
        row.get_by_role("button", name="Sit out next hand").click()
        g.wait_for_timeout(200)
        need(t.people[ids[2]].sitting_out and "Sitting out" in row.inner_text(), "Priya is not sitting out")
        shot("manage-out")
        row.get_by_role("button", name="Deal in").click()
        g.wait_for_timeout(200)
        need(not t.people[ids[2]].sitting_out, "Priya is not back in")
        me = g.locator(".person", has_text="You")
        me.get_by_role("button", name="Manage").click()
        need(me.locator(".tools .btn:visible").all_inner_texts() == ["Set chips"], "own tools are wrong")

        g.keyboard.press("l")
        g.locator("#view-ledger .sub:visible", has_text="Same person").first.scroll_into_view_if_needed()
        shot("ledger")
        before = ledger()
        g.locator("#view-ledger .sub:visible", has_text="Same person").click()
        d = g.locator("dialog[open]")
        d.locator(".btn.white").click()
        need(p.sent[-1]["type"] != "merge", "sent without a choice")
        d.locator("select").select_option(label="npunts")
        shot("same-dialog")
        said = d.locator(".result").inner_text()
        d.locator(".btn.white").click()
        g.wait_for_timeout(300)
        after = next(r for r in ledger() if r[0] == "npunts")
        need(p.sent[-1]["type"] == "merge" and all(x in said for x in after[1:]), f"promised {said}, got {after}")
        need(len(ledger()) == len(before) - 1, "still two lines")
        g.locator("#view-ledger .sub:visible", has_text="Undo").scroll_into_view_if_needed()
        shot("ledger-joined")
        g.locator("#view-ledger .sub:visible", has_text="Undo").click()
        shot("undo-dialog")
        g.locator("dialog[open] .btn.white").click()
        g.wait_for_timeout(300)
        need(sorted(ledger()) == sorted(before), f"undo gives {ledger()}, not {before}")

        ask(s, 1, "Somebody", 1000)  # the browser of the line that left
        p.push()
        g.keyboard.press("p")
        need("Was here before in this browser, bought in" in g.locator(".request").inner_text(), "the host is not told what they come back with")
        g.locator(".request .result").scroll_into_view_if_needed()
        shot("request-back")
        g.locator(".request").get_by_role("button", name="Approve").click()
        g.wait_for_timeout(200)
        need(not any("left" in x["name"] or x["left"] for x in s.view()["ledger"]), "a line was left over")
        g.keyboard.press("p")

        t.command(t.host, {"type": "transfer", "person": ids[2]}, s.now)
        t.command(t.host, {"type": "start"}, s.now)
        p.push()
        g.wait_for_timeout(2500)
        t.command(t.host, {"type": "put_out", "person": ids[0]}, s.now)
        p.push()
        g.wait_for_timeout(250)
        need("Priya sat you out from the next hand" in g.locator(".msg").inner_text(), "not told during the hand")
        shot("put-out-in-hand")
        while t.hand:
            s.act("fold")
        s.next()
        p.push()
        g.wait_for_timeout(3500)
        shot("put-out")
        need("Priya sat you out." in g.locator("#notices").inner_text(), "not told who did it")
        g.wait_for_timeout(450)
        g.locator(".sit").click()
        g.wait_for_timeout(300)
        need(not t.people[ids[0]].sitting_out and "sat you out" not in g.locator("#notices").inner_text(), "the button did not work")

        def clock_out():
            """Everybody else checks or calls; Maya lets the time run out."""
            for _ in range(9):
                if t._actor().id == ids[0]:
                    s.now = t._turn_ends()
                    t.tick(s.now)
                    return
                s.passive()

        while t.hand:
            s.act("fold")
        s.next()
        while t.hand and not t.hand.legal()["check"] or t._actor().id != ids[0]:  # a street on which Maya may check
            s.passive()
            if not t.hand:
                s.next()
        clock_out()
        p.push()
        g.wait_for_timeout(300)
        need(t._in_hand(t.people[ids[0]]) and "You ran out of time. From the next hand you are away." in g.locator("#notices").inner_text(), "no notice in the hand")
        shot("away-in-hand")
        t.command(ids[0], {"type": "sit_in"}, s.now)
        while t.hand:
            s.act("fold")
        s.next()
        while t._actor().id != ids[0] and t.hand:
            s.act("fold") if len([x for x in t.hand.view(None)["players"] if not x["folded"]]) > 2 else s.passive()
        s.now = t._turn_ends()
        t.tick(s.now)
        t.command(ids[3], {"type": "sit_out"}, s.now)
        while t.hand:
            s.act("fold")
        s.next()
        t.people[ids[2]].timed_out = t.people[ids[2]].sitting_out = True  # Priya, for how the others look
        p.push()
        g.wait_for_timeout(3500)
        need("You ran out of time, so you are away." in g.locator("#notices").inner_text(), "no notice after the hand")
        tags = ev("[...document.querySelectorAll('.ptable .tag')].map(e=>e.textContent).filter(Boolean)")
        need("Sitting out" in tags and tags.count("Away") >= 2, f"the seats say {tags}")
        shot("away")
        g.keyboard.press("p")
        need("Away" in g.locator(".person", has_text="Priya").inner_text() and "Sitting out" in g.locator(".person", has_text="Sam").inner_text(), "the list mixes them up")
        shot("away-list")
        g.keyboard.press("p")
        g.wait_for_timeout(450)
        t.command(ids[2], {"type": "sit_in"}, s.now)
        g.locator(".sit").click()
        g.wait_for_timeout(300)
        need(not t.people[ids[0]].sitting_out and "ran out" not in g.locator("#notices").inner_text(), "I'm back did not work")

        t.command(t.host, {"type": "cohost", "person": None}, s.now)  # the host goes, Maya stands in
        t.set_online(t.host, False, s.now)
        for q in list(t.people):
            if q not in (ids[0], t.host):
                t.set_online(q, False, s.now)
        s.now += 301
        p.push()
        g.keyboard.press("p")
        row = g.locator(".person", has_text="Priya")
        if not row.locator(".tools").is_visible():
            row.get_by_role("button", name="Manage").click()
        need(row.locator(".tools .btn:visible").all_inner_texts() == ["Sit out next hand"], "a stand-in sees other tools")
        need(g.locator(".person", has_text="You").get_by_role("button", name="Manage").count() == 0, "a stand-in can manage themselves")
        shot("stand-in")
        g.keyboard.press("p")
        # What a co-host reads when somebody asks. Only the host gives a seat away.
        t.command(t.host, {"type": "cohost", "person": ids[0]}, s.now)
        first = next(iter(t.people[q].name for q in t.people if q not in (ids[0], t.host)))
        for i, (name, back, words, buttons) in enumerate(((first, True, "wants their seat back, on another device. Only", [f"Not {first}", "Look"]),
                                                          ("Leopold", True, "wants a seat back but has none", ["Decline", "Look"]),
                                                          (first, False, "is already seated", ["Decline", "Look"]), ("Bartholomew the 2nd!", False, "All 6 are taken", ["Decline"]))):
            t.requests.clear()
            t.request(digest(f"back{i}"), parse(SeatRequest, {"name": name, "stack": 3000, "cents": True, **({"back": True} if back else {})}), None, s.now)
            p.push()
            g.wait_for_timeout(500)
            note = g.locator(".notice", has_text=name)
            need(words in note.inner_text(), f"the co-host reads: {note.inner_text()!r}")
            need(note.locator("button").all_inner_texts() == buttons, f"the co-host may press: {note.locator('button').all_inner_texts()}")
            cut = note.evaluate("n=>[...n.querySelectorAll('*'),n].filter(e=>e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline').length||n.getBoundingClientRect().right>innerWidth+.5")
            need(not cut, f"cut off: {words}")
            shot(f"cohost-{i}")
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
                print(size, "ok" if not bad else "\n  ".join(["", *bad]))
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
