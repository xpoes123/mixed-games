"""Who already paid whom, on the real page: ticks and "Add a payment" in Settle up, for the host, a player and somebody who watches, long names, cents, and when the game is over.
  ~/code/games/games/venv/bin/python tools/check_payments.py [--only size]   Pictures in ~/data/mixed-games/shots/payments"""
import argparse
import sys
from pathlib import Path

from check_table import SIZES, Browser, Sim, SeatRequest, digest, parse, sync_playwright

OUT = Path.home() / "data/mixed-games/shots/payments"
MINE = {"360x560": (360, 560), "390x664": (390, 664), "740x360": (740, 360), "820x1100": (820, 1100), "1366x768": (1366, 768)}
SIZES.update(MINE)
FITS = """()=>{const out=[];for(const b of document.querySelectorAll('dialog[open],.view:not([hidden]),#over:not([hidden])')){if(!b.checkVisibility())continue;const r=b.getBoundingClientRect();
  if(b.scrollWidth>b.clientWidth+1)out.push('scrolls sideways: '+(b.id||b.ariaLabel));if(r.right>innerWidth+1||r.left<-1||r.bottom>innerHeight+1||r.top<-1)out.push('off the screen: '+(b.id||b.ariaLabel));
  for(const e of b.querySelectorAll('button,label.check,select,input:not([type=checkbox]),li b,li small,h2'))if(e.checkVisibility()){const q=e.getBoundingClientRect();if(q.right>r.right+1||q.left<r.left-1)out.push('sticks out: '+e.textContent);
    if(e.matches('.settle label,.link,select')&&!e.closest('tr')&&q.height<43)out.push('too small to touch: '+e.textContent)}}
  if(document.documentElement.scrollWidth>innerWidth)out.push('the page scrolls sideways');return out}"""


def check(pw, size):
    bad, w = [], int(size.split("x")[0])
    LONG = "Wolfeschlegelsteinha"  # 20 letters without a space

    def need(ok, what):
        ok or bad.append(what)

    def page(me):
        """The same evening for person `me`, five players, cents, all in different amounts."""
        p = Browser(pw, size, mobile=w < 900)
        s = p.sim = Sim(5, "nlhe", stacks=[250000] * 5, blinds=(25, 50), cents=True)
        while s.t.hand: s.act("fold")
        t, ids = s.t, s.ids
        t.command(t.host, {"type": "pause"}, s.now)
        for i, n in enumerate((-123450, 100025, 60000, -40575, 4000)):
            t.people[ids[i]].stack = 250000 + n
        t.people[t.host].stack -= t.off_balance()
        t.people[ids[1]].name = LONG
        s.ids = ids[me:] + ids[:me]
        p.push()
        p.g.wait_for_timeout(500)  # drawn, so that a key finds the table
        return p, s, ids

    def shot(p, name):
        p.g.wait_for_timeout(400)
        p.g.screenshot(path=OUT / f"{size}-{name}.png")
        for x in p.g.evaluate(FITS): bad.append(f"{name}: {x}")

    def rows(p, where="dialog[open]"):
        return [" ".join(x.split()) for x in p.g.locator(f"{where} .settle li").all_inner_texts()]

    def open_settle(p):
        p.g.keyboard.press("l"); p.g.locator("#view-ledger").wait_for(timeout=5000); p.g.wait_for_timeout(300)
        p.g.locator("#view-ledger").get_by_role("button", name="Settle up").click()

    def add(p, who, to, n, name=None):
        p.g.locator(":is(dialog[open],#over)").get_by_role("button", name="Add a payment").last.click()
        d = p.g.locator("dialog[open]", has_text="Who paid").last
        if who: d.locator("select").nth(0).select_option(who)
        if to: d.locator("select").nth(1).select_option(to)
        d.locator("input").fill(n)
        if name: shot(p, name)
        return d

    try:
        p, s, ids = page(0)
        nets = [x["net"] for x in s.t._ledger()]
        open_settle(p); shot(p, "host")
        before = rows(p)
        need(len(before) == 4 and all("pays" in x for x in before) and p.g.locator("dialog[open] .check").count() == 4, f"the host's lines: {before}")
        p.g.locator("dialog[open] .check input").first.click(); p.g.wait_for_timeout(500)
        after = rows(p)
        need(after[:3] == before[1:] and "paid" in after[3] and "Written down by Maya" in after[3], f"a tick is not a payment: {after}")
        d = add(p, ids[4], ids[1], "12.5", "form"); d.get_by_role("button", name="Add", exact=True).click(); p.g.wait_for_timeout(500)
        need(s.t.payments[-1] | {"id": 0} == {"id": 0, "payer": ids[4], "to": ids[1], "amount": 1250, "by": "Maya"}, "another payment than was typed")
        d = add(p, None, None, "0"); d.get_by_role("button", name="Add", exact=True).click(); p.g.wait_for_timeout(200)
        need("Type an amount" in d.inner_text() and len(s.t.payments) == 2, "nothing was typed, and it does not say so")
        d.locator("select").nth(0).select_option(ids[1]); d.locator("select").nth(1).select_option(ids[1])
        need(d.locator("select").nth(0).input_value() != ids[1], "somebody can pay themselves")
        d.get_by_role("button", name="Cancel").click()
        s.t.command(ids[2], {"type": "paid", "payer": ids[3], "to": ids[2], "amount": 700, "seen": 0}, s.now); p.push(); p.g.wait_for_timeout(500)
        need(any("Written down by Priya" in x for x in rows(p)), "a payment of somebody else does not show in the open window"); shot(p, "some")
        n = len(s.t.payments)
        p.g.locator("dialog[open] .paid input").last.click(); p.g.wait_for_timeout(500)
        need(len(s.t.payments) == n - 1 and not any("Priya" in x and "Written" in x for x in rows(p)), "it is not taken back")
        # pressed on what the page did not know yet
        d = add(p, ids[3], ids[2], "9"); s.t.command(ids[2], {"type": "paid", "payer": ids[3], "to": ids[2], "amount": 900, "seen": 0}, s.now)
        d.get_by_role("button", name="Add", exact=True).click(); p.g.wait_for_timeout(300)
        need("just changed" in d.inner_text() and len(s.t.payments) == n, "two people wrote down the same one"); shot(p, "changed")
        p.push(); p.g.wait_for_timeout(400); d.get_by_role("button", name="Cancel").click()
        for i in range(9): s.t.command(ids[0], {"type": "paid", "payer": ids[2], "to": ids[1], "amount": 100 + i, "seen": i}, s.now)
        p.push(); shot(p, "many")
        p.g.locator("dialog[open]").evaluate("d=>d.scrollTo(0,1e5)"); shot(p, "many-end")
        need([x["net"] for x in s.t._ledger()] == nets, "the nets moved")
        s.t.command(s.t.host, {"type": "finish", "on": True}, s.now); s.t.tick(s.now + 60); p.push()
        p.g.locator("#over").wait_for(); shot(p, "over")
        need(len(rows(p, "#over")) >= 12, "the payments are not on the last page")
        p.g.locator("#over .settle .paid input").last.scroll_into_view_if_needed(); shot(p, "over-paid")
        n = len(s.t.payments); p.g.locator("#over .settle .paid input").last.click(); p.g.wait_for_timeout(500); need(len(s.t.payments) == n - 1, "cannot be taken back on the last page")
        d = add(p, ids[2], ids[1], "3", "over-form"); d.get_by_role("button", name="Add", exact=True).click(); p.g.wait_for_timeout(500); need(len(s.t.payments) == n, "cannot be added on the last page")
        bad.extend(p.errs); p.b.close()

        p, s, ids = page(3)  # neither host nor co-host
        open_settle(p); shot(p, "player")
        need(0 < p.g.locator("dialog[open] .check").count() < 4, "a player has other ticks than their own")
        d = add(p, None, None, "5", "player-form")
        a, b = d.locator("select").nth(0), d.locator("select").nth(1)
        a.select_option(ids[2]); need(b.input_value() == ids[3], "a player is in no part of it"); b.select_option(ids[1]); need(a.input_value() == ids[3], "a player is in no part of it")
        d.get_by_role("button", name="Add", exact=True).click(); p.g.wait_for_timeout(500)
        need([(x["payer"], x["to"], x["amount"]) for x in s.t.payments] == [(ids[3], ids[1], 500)], "the player's payment")
        bad.extend(p.errs); p.b.close()

        p, s, ids = page(0)  # who watches sees Settle up once there are payments, to read only
        s.t.request(digest("eyes"), parse(SeatRequest, {"name": "Noa", "watch": True}), None, s.now)
        s.t.command(s.t.host, {"type": "approve", "request": list(s.t.requests)[-1]}, s.now)
        eyes, real = next(iter(s.t.watchers)), s.view
        def view(i=0):
            v = real(i); import json
            return {**json.loads(json.dumps(s.t.watch_view(eyes, s.now))), "type": "state", "now": v["now"], "version": v["version"]}
        s.view = view
        p.push(); p.g.keyboard.press("l"); p.g.wait_for_timeout(400)
        button = p.g.locator("#view-ledger").get_by_role("button", name="Settle up")
        need(not button.is_visible(), "Settle up for who watches, without a payment")
        s.t.command(ids[0], {"type": "paid", "payer": ids[0], "to": ids[1], "amount": 4000, "seen": 0}, s.now); p.push(); button.click(); shot(p, "watcher")
        need(any("paid" in x for x in rows(p)) and not p.g.locator("dialog[open] input").count() and not p.g.get_by_role("button", name="Add a payment").count(), "who watches can write")
        bad.extend(p.errs); p.b.close()
    except Exception as e:  # noqa: BLE001
        try: p.g.screenshot(path=OUT / f"{size}-FAIL.png")
        except Exception: pass  # noqa: BLE001, S110
        bad.append(f"{type(e).__name__} {str(e)[:500]}")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    only = ap.parse_args().only
    OUT.mkdir(parents=True, exist_ok=True)
    wrong = 0
    with sync_playwright() as pw:
        for size in MINE:
            if only in (None, size):
                bad = check(pw, size)
                wrong += len(bad)
                print(size, "ok" if not bad else "\n  ".join(["", *bad]), flush=True)
    print(f"{wrong} problems")
    sys.exit(bool(wrong))
