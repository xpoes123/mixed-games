"""Pictures of and checks for a round of blackjack or baccarat with a player as the bank, on the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_house.py [--out DIR] [--size NAME] [--only live, or one of scenes()]
Every table is rigged, so the pictures are the same each time. Nothing may lie off the screen or on top of what must be read."""
import argparse
import time
from pathlib import Path

from check_table import PHONES, SIZES, Browser, SeatRequest, Sim, digest, parse, sync_playwright
from poker import house
from poker.games import READY

SIZES |= {"low-phone": (360, 560), "sideways": (740, 360), "upright-tablet": (820, 1100), "plain-laptop": (1366, 768)}
PHONES |= {"low-phone"}

# What may not cover each other: totals, chips' amounts, plates, the caption, the line under the board, and the buttons.
CHECK = """() => {
  const zoomed = document.documentElement.clientWidth, bad = [];
  const seen = (e) => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width && r.height && c.visibility !== 'hidden' && +c.opacity > .1 ? r : null; };
  const all = [];
  const add = (kind, q, f = (e) => e) => document.querySelectorAll(q).forEach((x) => { const e = f(x), r = e && seen(e); if (r && (e.textContent.trim() || kind === 'plate' || kind === 'card')) all.push([kind, r, e.textContent.trim().slice(0, 24)]); });
  add('total', '.total span'); add('amount', '.chips .amt'); add('spot', '.chips .on'); add('plate', '.seat:not(.empty) .plate'); add('cap', '.cap b'); add('cap', '.cap span'); add('dealer', '.dealer');
  add('msg', '.msg.on span'); add('ask', '.choose > :not([hidden])'); add('tag', '.seat .tag'); add('later', '.later button:not(.mine)'); add('pot', '.pot:not(.off)', (e) => e.querySelector('small'));
  for (const n of document.querySelectorAll('.notice')) for (const e of document.querySelector('.ptable').classList.contains('large') ? [n] : n.children) { const r = seen(e); if (r) all.push(['notice', r, e.textContent.trim().slice(0, 24)]); }
  add('own', '.later .mine');
  const cards = [...document.querySelectorAll('.stage > .card')].map((e) => ['card', seen(e), '']).filter((x) => x[1]);
  const hit = (a, b, by = 2) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > by && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > by;
  for (let i = 0; i < all.length; i++) {
    const [k, r, t] = all[i];
    if (r.left < -1 || r.right > zoomed + 1 || r.bottom > innerHeight + 1 || k === 'ask' && r.top < document.querySelector('#top').getBoundingClientRect().bottom) bad.push(`${k} "${t}" off the screen`);
    for (let j = i + 1; j < all.length; j++) { const [k2, r2, t2] = all[j]; if ((k === 'plate' && k2 === 'tag') || (k === 'tag' && k2 === 'plate')) continue; if (hit(r, r2, k === 'dealer' && k2 === 'notice' ? 4 : 2)) bad.push(`${k} "${t}" on ${k2} "${t2}"`); }
    if (['amount', 'cap', 'msg', 'plate', 'ask', 'dealer', 'spot', 'tag', 'notice', 'own'].includes(k)) for (const [, c] of cards) if (hit(r, c, k === 'plate' ? 6 : 2)) { bad.push(`${k} "${t}" on a card`); break; }
  }
  for (const [, c] of cards) if (c.left < -1 || c.right > zoomed + 1) { bad.push('card off the screen'); break; }
  for (const b of document.querySelectorAll('.choose > :not([hidden]) button, .choose > :not([hidden]) input')) if (b.offsetWidth && b.scrollWidth > b.clientWidth + 1) bad.push(`"${b.textContent}" is cut`);
  for (const b of document.querySelectorAll('.choose > :not([hidden]) button:not(.link)')) if (b.offsetWidth && b.getBoundingClientRect().height < (innerHeight < 500 ? 30 : 36)) bad.push(`"${b.textContent}" is low`);
  return [...new Set(bad)];
}"""


# The small words in the corner of a tile lie inside it and not on its name.
TILES = """() => [...document.querySelectorAll('.question .banks button')].flatMap((b) => {
  const s = b.querySelector('small'), r = document.createRange(), name = b.firstChild; if (!s) return [`nothing in the corner of ${b.textContent}`];
  r.selectNode(name); const n = r.getBoundingClientRect(), e = s.getBoundingClientRect(), t = b.getBoundingClientRect();
  return e.left < t.left + 2 || e.right > t.right || e.bottom > t.bottom || n.bottom - 2 > e.top && n.right > e.left && n.left < e.right ? [`"${s.textContent}" does not fit on ${name.textContent}`] : [];
})"""


class House(Sim):
    """A table where seat `bank` is the bank. deck: the cards in the order they come."""

    def __init__(self, game="blackjack", n=6, bank=3, max_bet=None, deck=None, cents=False, stack=2000, games=("nlhe", "plo"), double=False, stacks=None):
        super().__init__(n, stacks=stacks or [stack] * n, cents=cents)
        t = self.t
        t.command(t.host, {"type": "settings", "choice": "hand", "house": True, "games": list(games), "bomb": 5, "double": double, "title": "Friday"}, self.now)
        self.game, self.max_bet, self.deck = game, max_bet, deck
        for _ in range(60):
            self.now += 1
            if t.choosing and t.choosing["person"] == self.ids[bank]:
                break
            if t.choosing:
                t.command(t.choosing["person"], {"type": "choose_game", "game": "nlhe"}, self.now)
            elif t.hand and not t.hand.done:
                self.act("fold")
            else:
                self.now = max(self.now, t.next_at or 0)
                t.tick(self.now)
        self.bank = bank

    def poor(self, stack):
        """The bank has only this much."""
        self.t.people[self.ids[self.bank]].stack = stack
        return self

    def at(self, seat):
        return self.ids[seat]

    def open(self):
        offer = self.view(self.bank)["choosing"]["house"]
        real = house._new_deck

        def rig(game):
            d = real(game)
            if self.deck:
                first = self.deck.split()
                d["cards"] = (first + d["cards"])[: len(d["cards"])]
                d["order"] = list(range(len(d["cards"])))
            return d

        house._new_deck = rig
        try:
            self.t.command(self.at(self.bank), {"type": "house_open", "game": self.game, "max_bet": self.max_bet or offer["usual"]}, self.now)
            for _ in range(20):
                if self.t.hand and self.t.round_now:
                    break
                self.now = max(self.now, self.t.next_at or self.now)
                self.t.tick(self.now)
        finally:
            house._new_deck = real
        return self

    def bet(self, seat, amount, spot=None):
        self.t.command(self.at(seat), {"type": "house_bet", "hand": self.t.hand_id, "amount": amount, **({"spot": spot} if spot else {})}, self.now)

    def do(self, *actions):
        for a in actions:
            self.now += 1
            v = self.view()["house"]
            self.t.command(self.at(v["to_act"]), {"type": "house_act", "turn_id": f"{v['hand']}:{v['turn']}", "action": a}, self.now)
        return self


SPLITS = "8h 7d 9c 8s Tc 6h 8d 7s 9h 8c Td Th"  # five pairs against a bank with 6 up
MANY = SPLITS + " 2c 2d 3c 3h 2s 5c 4d 3s 2h 9d 2c 4c 5h 6s 2d 3d 5s 9s 4h 8h Kd 3c 2h 6c 5d Qh 7c"
BACC = "9h 6c 5d Kh 4s 7d"


def bets(n=6, me=False, bank=3, cents=False, game="blackjack"):
    s = House(game, n, bank, cents=cents).open()
    for seat, a, spot in ((4, 40, "player"), (5, 100, "banker"), (1, 0, None), (2, 10, "tie")):
        s.bet(seat, a, spot if game == "baccarat" else None)
    if me:
        s.bet(0, 20, None if game == "blackjack" else "banker")
    return s


def play(deck, n=6, bank=3, amount=40, cents=False, max_bet=50):
    s = House("blackjack", n, bank, max_bet=max_bet, deck=deck, cents=cents).open()
    for i in range(n):
        if i != bank:
            s.bet(i, amount)
    return s


def split_all(s, end=False):
    """Everybody splits and hits each hand below 17 up to three cards."""
    done = {"seat": None}
    while (v := s.view()["house"])["phase"] == "play":
        p = next(x for x in v["players"] if x["seat"] == v["to_act"])
        codes = [c["card"] for c in p["hands"][v["at"]]["cards"]]
        if len(p["hands"]) == 1:
            if v["to_act"] == 0 and not end:
                return s
            s.do("split")
        else:
            s.do("hit" if house.worth(codes)[0] < 15 else "stand")
    return s


def _hosted(s):
    s.t.hosted = {s.ids[0]: [0, s.t.hand_number - 5]}
    return s


def _asked(s):
    """Somebody asks for a seat, and seat 0 waits for chips."""
    s.t.request(digest("late"), parse(SeatRequest, {"name": "Bartholomew the 2nd!", "stack": 2000, "note": "It is me, from the other phone, the one with the broken screen"}), None, s.now)
    s.t.command(s.t.host, {"type": "transfer", "person": s.ids[1]}, s.now)  # or the chips would need no yes
    s.t.command(s.ids[0], {"type": "rebuy", "amount": 400}, s.now)
    s.t.command(s.ids[1], {"type": "cohost", "person": s.ids[0]}, s.now)
    return s


def scenes():
    """Those of a round come twice, with nothing beside the table and with a notice."""
    for name, make in rounds():
        yield name, make
        if not name.startswith(("choose", "after", "two")):
            yield f"{name}-asked", lambda make=make: _asked(make())


def rounds():
    yield "choose", lambda: House("blackjack", 6, 0)
    yield "choose-many", lambda: House("blackjack", 6, 0, games=("nlhe", "plo", "plo5", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"))
    yield "choose-bank", lambda: House("blackjack", 6, 0, games=("nlhe", "plo", "plo5", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"))
    for name in ("all", "all-omaha", "all-bank"):  # every game and every option at once
        yield f"choose-{name}", lambda: House("blackjack", 6, 0, games=READY, double=True)
    yield "choose-wait", lambda: _hosted(House("blackjack", 6, 0))  # was the bank a short while ago
    yield "choose-many-wait", lambda: _hosted(House("blackjack", 6, 0, games=("nlhe", "plo", "plo5", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack")))
    yield "choose-baccarat-bank", lambda: House("baccarat", 6, 0)
    yield "choose-over", lambda: House("blackjack", 6, 0, cents=True)  # the last question, as the page keeps what was typed
    yield "bets", lambda: bets()
    yield "bets-in", lambda: bets(me=True)
    yield "bets-bank", lambda: (lambda s: (s.bet(4, 40), s.bet(5, 0), s)[-1])(House("blackjack", 6, 0).open())
    yield "bets-cents", lambda: bets(cents=True)
    yield "bacc-bets", lambda: bets(game="baccarat")
    yield "bacc-tie-short", lambda: House("baccarat", 6, 3, max_bet=200).poor(1000).open()
    yield "play-short", lambda: _short()
    yield "play", lambda: play("Kh 7d 9c 8s Tc 6h 5d 7s 9h 8c Td Th 2c 9s 3h").do("hit", "stand") and _to_me(play("Kh 7d 8c 8s Tc 6h 5d 7s 8h 8c Td Th 2c 3s 3h 4c 5c"))
    yield "play-other", lambda: play("Kh 7d 8c 8s Tc 6h Ad 7s 8h 8c Td Th 2c 3s 3h 4c 5c")
    yield "split", lambda: split_all(play(MANY), True) and _splits()
    yield "split-done", lambda: split_all(play(MANY), True)
    yield "top", lambda: play("Kh 7d 9c 8s Tc 6h 5d 7s 9h 8c Td Th 2c 9s 3h", bank=2)
    yield "top-split", lambda: split_all(play(MANY, bank=2), True) and _splits(bank=2)
    yield "done", lambda: _stand(play("Kh 7d Ac 8s Tc 6h Td 7s Kh 5c Td Th 2c 3s 3h 4c 5c"))
    yield "bacc-done", lambda: _bacc()
    yield "bacc-tie", lambda: _bacc("9h 6c Kd 3h 2s 2d 5c 5d")
    yield "after-broke", lambda: _broke()
    yield "after-flip", lambda: _flip()
    yield "after-vote", lambda: _flip(vote=True)
    yield "two", lambda: _stand(play("Kh Td 6c 7d", n=3, bank=1))


def _short():
    """Two have doubled, and now the bank cannot pay another double or a split."""
    s = House("blackjack", 6, 3, deck="Kh 7d 9c 8s Tc 6h 5d 7s 9h 8c Td Th 2c 3s 3h 4c 5c").poor(150).open()
    for i in (0, 1, 2, 4, 5):
        s.bet(i, 20)
    return s.do("double", "double")


def _to_me(s):
    while s.view()["house"]["to_act"] != 0:
        s.do("stand")
    return s


def _stand(s):
    while s.view()["house"]["phase"] == "play":
        s.do("stand")
    return s


def _splits(bank=3):
    """Everybody has split, and the last one is still playing."""
    s = play(MANY, bank=bank)
    while (v := s.view()["house"])["phase"] == "play":
        p = next(x for x in v["players"] if x["seat"] == v["to_act"])
        if v["to_act"] == (bank - 1) % 6 and len(p["hands"]) == 2 and v["at"] == 1:
            return s
        codes = [c["card"] for c in p["hands"][v["at"]]["cards"]]
        s.do("split" if len(p["hands"]) == 1 else "hit" if house.worth(codes)[0] < 15 else "stand")
    return s


def _bacc(deck=BACC):
    s = House("baccarat", 6, 3, deck=deck).open()
    for seat, a, spot in ((4, 40, "player"), (5, 60, "banker"), (0, 80, "player"), (1, 10, "tie"), (2, 0, None)):
        s.bet(seat, a, spot)
    return s


def _broke():
    """Seat 0 lost everything in a round: the same buttons as after a hand."""
    s = House("blackjack", 6, 3, deck="Kh 7d Th 8s Tc 6h Td 7s Kc 5c Td Th 2c 3s 3h 4c 5c", stacks=[60, 2000, 2000, 2000, 2000, 2000]).open()
    for i in (0, 1, 2, 4, 5):
        s.bet(i, 60 if i == 0 else 40)
    return _to_broke(s)


def _to_broke(s):
    while s.view()["house"]["phase"] == "play":
        v = s.view()["house"]
        s.do("hit" if v["to_act"] == 0 else "stand")
    assert not s.t.people[s.ids[0]].stack, "the cards of this scene no longer break seat 0"
    s.now += 11
    s.t.tick(s.now)
    return s


def _flip(vote=False):
    """A flip asked for during the round is put to everybody after it."""
    s = play("Kh 7d Ac 8s Tc 6h Td 7s Kh 5c Td Th 2c 3s 3h 4c 5c")
    s.t.command(s.ids[1 if vote else 0], {"type": "flip_start", "amount": 100}, s.now)
    _stand(s)
    for _ in range(3):
        s.t.tick(s.now)
    s.now += 5  # who won is said first
    return s


def live(pw, size, out):
    """A round of each game played in the page, by tap or by key: everything shown in time, and nothing left behind. Returns what is wrong."""
    bad, phone = [], size in PHONES
    for game, deck in (("blackjack", "Kh 7d 8c 8s Tc 6h 5d 7s 8h 8c Td 5s 2c 3s 3h 4c 5c 2d 9h Tc"), ("baccarat", "9h 6c 5d Kh 4s 7d"), ("baccarat", "2h 3c 2d Kh 4s 7d")):
        b = Browser(pw, size)
        g, n = b.g, 0

        def shot(label):
            nonlocal n
            n += 1
            g.screenshot(path=out / f"live-{game}-{size}-{n:02}-{label}.png")

        def press(key, text):
            if phone:
                g.tap(f".choose > :not([hidden]) button:has-text('{text}')")
            else:
                g.keyboard.press(key)

        def wait(what, ms=9000):
            try:
                g.wait_for_function(what, timeout=ms)
            except Exception:
                bad.append(f"{size} {game}: waited for {what}")

        s = b.sim = House(game, 6, 3, deck=deck).open()
        b.still(s.view(0))
        g.wait_for_timeout(500)
        shot("bets")
        press("1", "20")
        press("Enter" if game == "blackjack" else "p", "Bet 20" if game == "blackjack" else "Player")
        wait("()=>/Your bet: 20/.test(document.querySelector('.wager p')?.textContent)&&!document.querySelector('.wager p').hidden")
        shot("placed")
        press("c", "Change")
        press("2", "40")
        press("Enter" if game == "blackjack" else "p", "Bet 40" if game == "blackjack" else "Player")
        wait("()=>/Your bet: 40/.test(document.querySelector('.wager p').textContent)")
        for seat in (1, 2, 4):
            s.bet(seat, 40, "banker" if game == "baccarat" else None)
            b.push()
        g.wait_for_timeout(500)
        s.bet(5, 40, "player" if game == "baccarat" else None)
        if game == "blackjack":
            b.push()
            for _ in range(5):
                g.wait_for_timeout(150)
                shot("deal")
            wait("()=>document.querySelectorAll('.stage>.card').length===12")
            for a in ("stand", "stand"):
                s.do(a)
                b.push()
                g.wait_for_timeout(300)
            wait("()=>!document.querySelector('.act21').hidden")
            g.wait_for_timeout(400)
            shot("turn")
            press("p", "Split")
            wait("()=>document.querySelectorAll('.stage>.card').length>=14")
            wait("()=>!document.querySelector('.act21').hidden")
            g.wait_for_timeout(400)
            shot("split")
            for _ in range(6):
                if s.view()["house"]["to_act"] != 0:
                    break
                press("s", "Stand")
                g.wait_for_timeout(900)
            shot("after")
            s.do("stand")
            s.do("stand")
        t = s.t
        given = t.own_until - s.now
        start = time.time()
        b.push()
        while time.time() - start < 12 and not g.evaluate("()=>!!document.querySelector('.seat .n.say')&&/^[+\u2212]|Even/.test(document.querySelector('.seat[data-slot=\"0\"] .n').textContent)"):
            shot("end")
        took = time.time() - start
        shot("result")
        print(f"{size} {game}: shown in {took:.1f} s of {given:.1f}")
        if given - took < 1.5:
            bad.append(f"{size} {game}: {took:.1f} s to show, {given:.1f} given")
        g.wait_for_timeout(700)
        bad += [f"{size} {game}: {x}" for x in g.evaluate(CHECK) + b.errs]
        shot("rest")
        while s.t.house_last is not None:  # the next poker hand clears it all
            s.now = max(s.now, s.t.next_event(s.now) or s.now)
            s.t.tick(s.now)
        b.push()
        g.wait_for_timeout(3500)
        if left := g.evaluate("()=>document.querySelectorAll('.total,.chips .on').length+(document.querySelector('.cap').hidden?0:1)"):
            bad.append(f"{size} {game}: {left} things left on the table")
        shot("next")
        b.b.close()
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("/tmp/house"))
    ap.add_argument("--size")
    ap.add_argument("--only")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bad = version = 0
    with sync_playwright() as pw:
        for size in ("iphone", "laptop") if a.only in (None, "live") else ():
            for x in live(pw, size, a.out):
                bad += 1
                print(x)
        for size in () if a.only == "live" else a.size.split(",") if a.size else SIZES:
            b = Browser(pw, size)
            for name, make in scenes():
                if a.only not in (None, "scenes", name) and not (a.only == "asked" and name.endswith("-asked")):
                    continue
                s = b.sim = make()
                version += 1  # the page wants them to grow
                b.still({**s.view(0), "version": version}, 250)
                b.g.wait_for_timeout(450)
                found_ev = []
                if name.startswith("choose"):
                    b.g.wait_for_selector(".question:not([hidden])", timeout=8000)
                    if name.endswith("-bank"):
                        b.g.click("[aria-label='Be the bank'] button" + (" >> nth=1" if "baccarat" in name else ""))
                        if not b.g.inner_text(".question .ev").startswith("EV about 0"):
                            found_ev.append("no word about the bank's average gain")
                    if name.endswith("-wait") and b.g.locator("[aria-label='Be the bank'] button:disabled:has-text('in 2 orbits')").count() != 2:
                        found_ev.append("the tiles of the bank do not say how long to wait")
                    found_ev += b.g.evaluate(TILES)
                    if name.endswith("-over"):  # more than the chips cover
                        b.g.click("[aria-label='Be the bank'] button")
                        b.g.fill("[aria-label='Another max bet']", "1900")
                    if name.endswith("-omaha"):
                        b.g.click("[aria-label=Mode] button[title='Pot Limit Omaha']")
                found = found_ev + b.g.evaluate(CHECK) + b.errs
                if name.endswith("-asked"):
                    free = not b.g.evaluate("!!document.querySelector('.choose > :not([hidden]), .pills button:not([hidden])')")
                    if (free or b.w >= 700) and not b.g.is_visible(".notice"):
                        found.append("no notice")
                if round_ := s.view(0)["house"]:  # a page that comes in the middle of a round shows every card
                    n = sum(len(x["cards"]) for q in round_["players"] for x in q["hands"]) + len(round_["cards"]) + sum(map(len, (round_["sides"] or {}).values()))
                    shown = b.g.evaluate("[...document.querySelectorAll('.stage > .card')].filter(e => getComputedStyle(e).opacity > .1).length")
                    if shown != n:
                        found.append(f"{shown} cards on the table instead of {n}")
                if want := {"after-broke": [".buy", ".much", ".sit"], "after-flip": [".join", ".pass"], "after-vote": [".join", ".pass"]}.get(name):
                    found += [f"no {q}" for q in want if not b.g.is_visible(f".pills {q}")]
                if name == "after-vote" and b.g.inner_text(".seat[data-slot='1'] .n") != "In":
                    found.append("who proposed the flip is not marked as in")
                if name.startswith("choose"):  # it lies over the lower seats, as for any game
                    found = [x for x in found if "Your button" not in x and "on a card" not in x]
                b.errs.clear()
                bad += len(found)
                b.g.screenshot(path=a.out / f"{name}-{size}.png")
                if found:
                    print(f"{size} {name}: " + "; ".join(found))
            b.b.close()
    print(f"{bad} problems")


if __name__ == "__main__":
    main()
