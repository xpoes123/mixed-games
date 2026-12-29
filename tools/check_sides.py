"""Who is in a side game: the question, the host's view of who is missing, the form, the way out, joining, a round under way and its end with two who pay.
  ~/code/games/games/venv/bin/python tools/check_sides.py [--out DIR] [--size NAME]
Get 0 problems, then LOOK at the pictures. The marks and the ends of the other games are in tools/check_table.py --only sides."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import MEASURE, SAME, SIZES, Browser, Sim, sync_playwright  # noqa: E402

SHOWN = "q=>(document.querySelector(q)?.innerText||'').replace(/\\s+/g,' ').trim()"
# Every word and button of a notice, the panel or the join page lies inside its box and the screen.
FITS = """()=>[...document.querySelectorAll('.notice p,.notice button,#panel .view:not([hidden]) *,#gate section p,#gate button')].filter(e=>e.checkVisibility()&&(e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline'&&e.clientWidth||e.getBoundingClientRect().right>innerWidth+1)).map(e=>'does not fit: '+(e.className||e.tagName)+' '+e.textContent.slice(0,30))"""


def check(size, out):
    bad = []
    def need(ok, what): ok or bad.append(what)
    with sync_playwright() as pw:
        p = Browser(pw, size)
        g, ev = p.g, p.g.evaluate
        g.set_default_timeout(20000)
        def shot(what, v=None):
            g.screenshot(path=f"{out}/{size}-{what}.png")
            bad.extend(f"{what}: {x}" for x in {*ev(FITS), *(ev(MEASURE, v) + ev(SAME, v) if v else [])})
        words = lambda q=".notice": ev(SHOWN, q)
        def fresh(version, me=1, **settings):
            """A hand under way, seen by person `me`: in this tool that is always the page's own person 0, so the host is another one."""
            s = p.sim = Sim(stacks=[2000, 1500, 90, 2000, 700, 2000]); s.version = version
            if me: s.t.command(s.t.host, {"type": "transfer", "person": s.ids[me]}, s.now)
            for _ in range(7): s.passive()
            if settings: s.t.command(s.t.host, {"type": "settings", **settings}, s.now)
            return s
        say = lambda s, i, ok=True, n=0: s.t.command(s.ids[i], {"type": "side_answer", "terms": s.t._my_sides(s.t.people[s.ids[i]])[n]["terms"], "ok": ok}, s.now)
        squid = dict(side="squid", side_amount=50, squids=8)
        # The question while a hand runs. It names the most there is to lose, and what lies past your own limit.
        s = fresh(1000, **squid); s.t.people[s.ids[0]].limit = 2250; v = s.view(); p.still(v); g.wait_for_timeout(300)
        need(words(".notice p") == "Squid: you can lose 400. Are you in?", "the question is " + words(".notice p")); need(ev("()=>[...document.querySelectorAll('.notice p')].every(e=>e.scrollHeight<=e.clientHeight+1)"), "the question is cut off"); shot("question", v)
        g.wait_for_timeout(300); g.click(".notice button"); g.wait_for_timeout(300)
        need("8 squids, 50 each. You can lose up to 400 in a round, from your stack first, then your bankroll. That can be 150 over your limit." in words("dialog[open]"), "the whole question is " + words("dialog[open]")); shot("question-whole")
        g.locator("dialog[open] .btn.white").click(); g.wait_for_timeout(300)
        need(p.sent[-1].get("type") == "side_answer" and p.sent[-1]["ok"] and p.sent[-1]["terms"] == "squid:50:8", f"the button sends {p.sent[-1:]}"); need(not words(), "after the answer there is still " + words())
        # Without a fixed number the most goes with the players.
        s = fresh(2000, side="stand", side_amount=50, bounty_card=20, hot_streak=10); p.still(s.view()); g.wait_for_timeout(300); shot("question-three", s.view())
        need("you can lose 250" in words(".notice p"), "stand-up: " + words(".notice p"))
        # Your own part of the settings: in, not in.
        g.keyboard.press("a"); g.wait_for_timeout(450); g.locator("#view-games .extra:has-text('Hot streak')").scroll_into_view_if_needed(); g.wait_for_timeout(200); shot("yours")
        g.locator("#view-games .extra:has-text('Bounty card') label:has-text('Not in')").click(); g.wait_for_timeout(200)
        need(p.sent[-1] == {**p.sent[-1], "type": "side_answer", "terms": "card:20:0", "ok": False}, f"Not in sends {p.sent[-1:]}"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        # The host: one has not answered, then one is not in.
        s = fresh(3000, me=0, **squid)
        for i in (1, 2, 3, 5): say(s, i)
        p.still(s.view()); g.wait_for_timeout(300); name = s.t.people[s.ids[4]].name
        need(f"Squid starts when {name} has said yes." in words("#notices"), "the host reads " + words("#notices")); shot("host-waits", s.view())
        say(s, 4, False); p.push(); g.wait_for_timeout(600); need(f"Squid does not start: {name} is not in." in words("#notices"), "the host reads " + words("#notices")); shot("host-one-missing", s.view())
        g.click(".notice button:has-text('Ask again')"); g.wait_for_timeout(300); need(p.sent[-1].get("type") == "side_ask" and "starts when" in words("#notices"), "asked again: " + words("#notices"))
        # The host's form.
        s = fresh(4000, me=0); s.t.people[s.ids[0]].limit = 2100; p.still(s.view()); p.setting("Extras"); g.locator("#set-form .seg label:has-text('Squid')").first.click()
        g.get_by_label("Per squid").fill("50"); need("At most 400 each with 6 players" in g.locator("#set-form").inner_text(), "Auto does not say the most"); g.get_by_label("Squids in a round").select_option("8")
        need("At most 400 each, from the stack first, then the bankroll. For you that can be 300 over your own limit." in g.locator("#set-form").inner_text(), "the form does not say the most"); g.get_by_label("Squids in a round").evaluate("e=>e.scrollIntoView({block:'center'})"); g.wait_for_timeout(150); shot("form")
        p.save(); need({k: p.sent[-1].get(k) for k in squid} == squid, f"the form sends {p.sent[-1:]}"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        # A round begins, is under way, and ends with two who pay, one of them from the bankroll.
        s.all_in()
        while s.t.hand: s.act("fold")
        p.still(s.view()); s.next(); p.push(); g.wait_for_timeout(2500); need(words(".msg") == "Squid: 8 squids, at most 400 to lose", "a round starts with " + words(".msg")); shot("round-starts", s.view())
        for won in (1, 3, 3, 5, 0):
            while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[won] and len([q for q in s.t.hand.view(None)["players"] if not q["folded"]]) > 1 else s.passive()
            s.next()
        s.version += 10; p.still(s.view()); g.wait_for_timeout(300); r = s.t.round
        need(words(".stake").endswith(f"{r['remain']} left"), "beside the pot: " + words(".stake")); shot("under-way", s.view())
        # The host turns it off: the round is paid first, the form says so, and it can be set back.
        note = lambda: g.locator("#set-form .note").evaluate_all("L=>L.filter(e=>e.checkVisibility()).map(e=>e.innerText).join(' ')")
        g.keyboard.press("Escape"); p.setting("Extras"); need("A change here waits until this round is paid." in note(), "the form in a round says " + note())
        g.locator("#set-form .seg label:has-text('Off')").first.click(); p.save(); g.wait_for_timeout(300)
        need(s.t.round and s.t.side == "squid" and s.t.new_settings == {"side": "off"}, f"off in a round: {s.t.new_settings}"); need("Starts after this round" in g.locator("#view-settings").inner_text(), "the line of Extras does not say when"); need("Saved. It starts after this round." in g.locator("body").inner_text(), "after Save it does not say when"); shot("off-waits")
        p.setting("Extras"); need("This is for after the round. Until then it is Squid, 50." in note(), "the form with a change that waits says " + note()); shot("off-waits-form")
        g.locator("#set-form .seg label:has-text('Squid')").first.click(); p.save(); g.wait_for_timeout(300)
        need(s.t.round and not s.t._held_back() and "Starts after this round" not in g.locator("#view-settings").inner_text(), f"set back: {s.t.new_settings}"); g.keyboard.press("Escape"); g.wait_for_timeout(300)
        for i, n in enumerate((2, 1, 0, 3, 0, 1)): r["people"][s.ids[i]] = n
        r.update(remain=1, stake=1); s.version += 10; p.still(s.view())
        while s.t.hand: s.act("fold") if s.t._actor().id != s.ids[3] else s.passive()
        s.t.dealt = {k: x for k, x in s.t.dealt.items() if x != s.ids[2]}  # else the wait for a rebuy is told in the place of the end
        p.push(); g.wait_for_timeout(3300); shot("pays"); g.wait_for_timeout(3500)
        a, b = s.t.people[s.ids[2]], s.t.people[s.ids[4]]; pays = s.t.history[-1]["pays"]
        need([x["person"] for x in pays] == [a.id, b.id] and all(sum(m["amount"] for m in x["moves"]) == 400 and not x["missing"] for x in pays), "the round did not end as meant")
        need(words(".msg").startswith(f"{a.name} and {b.name} have no squid: pay 50 for each squid, "), "the end says " + words(".msg")); shot("two-pay", s.view())
        # Somebody else at the table hears of it, and is asked about a new amount.
        s = p.sim = Sim(sides={"side": "stand", "side_amount": 50}); s.version = 8000; s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now); p.still(s.view()); g.wait_for_timeout(200)
        s.t.command(s.t.host, {"type": "settings", "side_amount": 20}, s.now); p.push(); g.wait_for_timeout(2200)
        told = g.locator("body").inner_text(); need(f"{s.t.people[s.t.host].name} changed stand-up to 20 each. After this round." in told, "the table does not hear of the change"); shot("change-waits")
        g.click(".notice button:has-text('Look')"); g.wait_for_timeout(300); need("It starts after this round, once everybody is in." in words("dialog[open]"), "the question about the next amount says " + words("dialog[open]")); shot("change-question"); g.keyboard.press("Escape"); g.wait_for_timeout(200)
        # Back from away, while it goes on: no cards before the answer.
        s = p.sim = Sim(sides=squid); s.version = 9000; s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now); s.t.command(s.ids[0], {"type": "sit_out"}, s.now); s.t.round["people"].pop(s.ids[0]); s.t.said = {k: x for k, x in s.t.said.items() if k != s.ids[0]}
        while s.t.hand: s.act("fold")
        s.next(); s.t.command(s.ids[0], {"type": "sit_in"}, s.now); p.still(s.view()); g.wait_for_timeout(300); shot("back", s.view()); g.click(".notice button"); g.wait_for_timeout(300); need("You get cards again once you have said." in words("dialog[open]"), "back at the table: " + words("dialog[open]"))
        g.locator("dialog[open] .btn:has-text('Not in')").click(); g.wait_for_timeout(300); need(p.sent[-1].get("ok") is False and not words("dialog[open]"), f"Not in sends {p.sent[-1:]}")
        bad += ["page error: " + e for e in p.errs]
        games = p.sim.t.status_for("x", s.now)["sides"]; p.b.close()
        # The way in, and the wait.
        for status, what in (("none", "join"), ("pending", "wait")):
            q = Browser(pw, size, status=status, seated=False, more={"sides": games})
            if status == "none": q.g.click("#to-ask"); q.g.wait_for_timeout(300)
            told = " ".join(q.g.locator("#gate").inner_text().split()); need("With a seat you are in: Squid: 8 squids, 50 each. You can lose up to 400 in a round" in told, f"{what}: {told}")
            q.g.screenshot(path=f"{out}/{size}-{what}.png"); bad += [f"{what}: {x}" for x in q.g.evaluate(FITS)] + ["page error: " + e for e in q.errs]; q.b.close()
    return bad


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--out", default="shots"); a.add_argument("--size", action="append"); a = a.parse_args(); Path(a.out).mkdir(parents=True, exist_ok=True); n = 0
    for size in a.size or ["low-phone", "iphone", "sideways", "portrait", "wide"]:
        found = check(size, a.out); n += len(found); print(size, *(found or ["ok"]), sep="\n  ", flush=True)
    raise SystemExit(f"{n} problems" if n else 0)
