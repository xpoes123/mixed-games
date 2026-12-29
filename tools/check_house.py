"""Pictures of and checks for a round of blackjack or baccarat with a player as the bank, on the real page (see check_table.py for how).
  ~/code/games/games/venv/bin/python tools/check_house.py [--out DIR] [--size NAME] [--only live, first, or one of scenes()]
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
  const add = (kind, q, f = (e) => e) => document.querySelectorAll(q).forEach((x) => { const e = f(x), r = e && seen(e); if (r && (e.textContent.trim() || kind === 'plate' || kind === 'card')) all.push([kind, r, e.textContent.trim().slice(0, 24), e.closest('.seat')]); });
  add('total', '.total span'); add('amount', '.chips .amt'); add('spot', '.chips .on'); add('plate', '.seat:not(.empty) .plate'); add('cap', '.cap b'); add('cap', '.cap span'); add('dealer', '.dealer');
  add('msg', '.msg.on span'); add('ask', '.choose > :not([hidden])'); add('tag', '.seat .tag'); add('debt', '.seat .debt'); add('later', '.later button:not(.mine, .owed)'); add('pot', '.pot:not(.off)', (e) => e.querySelector('small'));
  for (const n of document.querySelectorAll('.notice')) for (const e of document.querySelector('.ptable').classList.contains('large') ? [n] : n.children) { const r = seen(e); if (r) all.push(['notice', r, e.textContent.trim().slice(0, 24)]); }
  add('own', '.wager .sidedoor'); add('own', '.later .mine'); add('own', '.later .owed');
  const cards = [...document.querySelectorAll('.stage > .card')].map((e) => ['card', seen(e), '']).filter((x) => x[1]);
  const hit = (a, b, by = 2) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > by && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > by;
  for (let i = 0; i < all.length; i++) {
    const [k, r, t] = all[i];
    if (r.left < -1 || r.right > zoomed + 1 || r.bottom > innerHeight + 1 || k === 'ask' && r.top < document.querySelector('#top').getBoundingClientRect().bottom) bad.push(`${k} "${t}" off the screen`);
    for (let j = i + 1; j < all.length; j++) { const [k2, r2, t2] = all[j]; if ((k === 'plate' && k2 === 'tag') || (k === 'tag' && k2 === 'plate')) continue; if ([k, k2].includes('debt') && all[i][3] && all[i][3] === all[j][3]) continue; /* on its own seat */ if (hit(r, r2, k === 'dealer' && k2 === 'notice' ? 4 : 2)) bad.push(`${k} "${t}" on ${k2} "${t2}"`); }
    if (['amount', 'cap', 'msg', 'plate', 'ask', 'dealer', 'spot', 'tag', 'notice', 'own', 'debt'].includes(k)) for (const [, c] of cards) if (hit(r, c, k === 'plate' ? 6 : 2)) { bad.push(`${k} "${t}" on a card`); break; }
  }
  for (const [, c] of cards) if (c.left < -1 || c.right > zoomed + 1) { bad.push('card off the screen'); break; }
  for (const b of document.querySelectorAll('.choose > :not([hidden]) button, .choose > :not([hidden]) input')) if (b.offsetWidth && b.scrollWidth > b.clientWidth + 1) bad.push(`"${b.textContent}" is cut`);
  for (const b of document.querySelectorAll('.choose > :not([hidden]) button:not(.link)')) if (b.offsetWidth && b.getBoundingClientRect().height < (innerHeight < 500 ? 30 : 36)) bad.push(`"${b.textContent}" is low`);
  return [...new Set(bad)];
}"""


# The small words in the corner of a tile lie inside it and not on its name.
TILES = """() => [...document.querySelectorAll('.question .grid .tile:is([data-id=blackjack], [data-id=baccarat])')].flatMap((b) => {
  const s = b.querySelector('small'), r = document.createRange(), name = b.querySelector('b'); if (!s) return [`nothing in the corner of ${b.textContent}`];
  r.selectNode(name); const n = r.getBoundingClientRect(), e = s.getBoundingClientRect(), t = b.getBoundingClientRect();
  return e.left < t.left + 2 || e.right > t.right || e.bottom > t.bottom || n.bottom - 2 > e.top && e.bottom - 2 > n.top && n.right > e.left && n.left < e.right ? [`"${s.textContent}" does not fit on ${name.textContent}`] : [];
})"""


class House(Sim):
    """A table where seat `bank` is the bank. deck: the cards in the order they come."""

    sides = False  # may side bets be made

    def __init__(self, game="blackjack", n=6, bank=3, max_bet=None, deck=None, cents=False, stack=2000, games=("nlhe", "plo"), double=False, stacks=None):
        super().__init__(n, stacks=stacks or [stack] * n, cents=cents)
        t = self.t
        t.command(t.host, {"type": "settings", "choice": "hand", "house": True, "side_bets": True, "peel": "off", "games": list(games), "bomb": 5, "double": double, "title": "Friday"}, self.now)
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

    def poor(self, stack, *seats):
        """The bank, or these seats, have only this much. The rest comes from their bankrolls."""
        for i in seats or [self.bank]:
            p = self.t.people[self.ids[i]]
            p.bought_in += stack - p.stack
            p.stack = stack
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
            self.t.command(self.at(self.bank), {"type": "house_open", "game": self.game, "max_bet": self.max_bet or offer["usual"], "sides": self.sides}, self.now)
            for _ in range(20):
                if self.t.hand and self.t.round_now:
                    break
                self.now = max(self.now, self.t.next_event(self.now) or self.now)
                self.t.tick(self.now)
        finally:
            house._new_deck = real
        return self

    def with_sides(self):
        self.sides = True
        return self

    def bet(self, seat, amount, spot=None, **sides):
        self.t.command(self.at(seat), {"type": "house_bet", "hand": self.t.hand_id, "amount": amount, **({"spot": spot} if spot else {}), **({"sides": sides} if sides else {})}, self.now)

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


def play(deck, n=6, bank=3, amount=40, cents=False, max_bet=50, poor=None):
    s = House("blackjack", n, bank, max_bet=max_bet, deck=deck, cents=cents)
    if poor is not None:
        s.poor(poor, *range(n))
    s.open()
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
        if not name.startswith(("choose", "after", "two", "side-limit", "bacc-tiemax-bank")):  # at the own limit nobody can ask for more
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
    yield "choose-baccarat-tiemax", lambda: _few(House("baccarat", 6, 0, cents=True))  # a limit so low that the tie has a lower max
    yield "bacc-tiemax", lambda: (lambda s: (s.bet(4, 1000, "tie"), s)[-1])(_few(House("baccarat", 6, 3, max_bet=10000, cents=True), 3).open())
    yield "bacc-tiemax-bank", lambda: _few(House("baccarat", 6, 0, max_bet=10000, cents=True)).open()
    yield "choose-over", lambda: _limited(House("blackjack", 6, 0, cents=True))  # the last question, as the page keeps what was typed
    yield "bets", lambda: bets()
    yield "bets-in", lambda: bets(me=True)
    yield "bets-bank", lambda: (lambda s: (s.bet(4, 40), s.bet(5, 0), s)[-1])(House("blackjack", 6, 0).open())
    yield "bets-cents", lambda: bets(cents=True)
    yield "bacc-bets", lambda: bets(game="baccarat")
    yield "choose-debt", lambda: House("blackjack", 6, 0).poor(300)
    yield "bets-debt", lambda: House("blackjack", 6, 3).poor(0, 0).open()
    yield "bets-in-debt", lambda: _in_debt(House("blackjack", 6, 3).poor(10, 0).open())
    yield "bacc-debt", lambda: House("baccarat", 6, 3).poor(0, 0).open()
    yield "play-debt", lambda: _to_me(play("Kh 7d 8c 8s Tc 6h 5d 7s 8h 8c Td Th 2c 3s 3h 4c 5c", poor=60))
    yield "play-debt-big", lambda: _to_me(play("Kh 7d 8c 8s Tc 6h 5d 7s 8h 8c Td Th 2c 3s 3h 4c 5c", amount=20000, max_bet=20000, poor=20020))
    yield "done-debt", lambda: _stand(play("Kh 7d 6c 8s Tc Th 5d 7s 8h 8c 2d Td 2c 3s 3h 4c 5c", poor=15))
    yield "done-debt-bank", lambda: _stand(play("Th Kh Td Qs Jc 9c Kd Qh Ts Jd Kc 8c", bank=0, poor=15))
    yield "play", lambda: play("Kh 7d 9c 8s Tc 6h 5d 7s 9h 8c Td Th 2c 9s 3h").do("hit", "stand") and _to_me(play("Kh 7d 8c 8s Tc 6h 5d 7s 8h 8c Td Th 2c 3s 3h 4c 5c"))
    yield "play-other", lambda: play("Kh 7d 8c 8s Tc 6h Ad 7s 8h 8c Td Th 2c 3s 3h 4c 5c")
    yield "split", lambda: split_all(play(MANY), True) and _splits()
    yield "split-done", lambda: split_all(play(MANY), True)
    yield "top", lambda: play("Kh 7d 9c 8s Tc 6h 5d 7s 9h 8c Td Th 2c 9s 3h", bank=2)
    yield "top-split", lambda: split_all(play(MANY, bank=2), True) and _splits(bank=2)
    yield "done", lambda: _stand(play("Kh 7d Ac 8s Tc 6h Td 7s Kh 5c Td Th 2c 3s 3h 4c 5c"))
    yield "bacc-done", lambda: _bacc()
    yield "bacc-tie", lambda: _bacc("9h 6c Kd 3h 2s 2d 5c 5d")
    yield "bacc-commission", lambda: _paid()
    yield "bacc-before", lambda: _paid(True)
    yield "after-broke", lambda: _broke()
    yield "after-flip", lambda: _flip()
    yield "after-vote", lambda: _flip(vote=True)
    # Side bets: the button for them, their rows, by the bets, and what they won
    yield "side-shut", lambda: _side()
    yield "side-open", lambda: _side()
    yield "side-chosen", lambda: _side()
    yield "side-in", lambda: _side(True)
    yield "side-play", lambda: _to_me(_side(True))
    yield "side-done", lambda: _stand(_side(True))
    yield "side-cents", lambda: _to_me(_side(True, cents=True))
    yield "side-split", lambda: _side(True, me=None)
    yield "side-bacc-shut", lambda: _side(game="baccarat")
    yield "side-bacc-open", lambda: _side(game="baccarat")
    yield "side-bacc-in", lambda: _side(True, "baccarat", me=None)
    yield "side-bacc-done", lambda: _side(True, "baccarat")
    yield "side-limit", lambda: _side(limit=50)
    yield "two", lambda: _stand(play("Kh Td 6c 7d", n=3, bank=1))


SIDE = "Kh 7d 8c 8s 8h 6h Kd 7s 8d 8c 8h Th 2c 3s 3h 4c 5c"  # a pair for everybody, and the same card twice for seat 2
SIDE_BACC = "9h 9c 9d 9s"


def _side(all_in=False, game="blackjack", me=20, cents=False, limit=None):
    """Everybody with side bets. me: what you bet, None: not yet."""
    s = House(game, 6, 3, max_bet=100, deck=SIDE if game == "blackjack" else SIDE_BACC, cents=cents).with_sides()
    if limit:
        s.t.people[s.ids[0]].limit = limit
        s.poor(limit, 0)
    s.open()
    a, b = house.sidebets.BETS[game]
    spot = "tie" if game == "baccarat" else None
    s.bet(4, 40, spot, **{a: 4})
    s.bet(5, 100, spot, **{a: 20, b: 20})
    if all_in:
        s.bet(1, 40, spot, **{b: 10})
        s.bet(2, 100, spot, **{a: 20})
        if me:
            s.bet(0, me, spot, **{a: 4, b: 10})
    return s


def _limited(s):
    p = s.t.people[s.ids[0]]
    p.limit = p.bought_in + 100
    return s


def _few(s, seat=0):
    """726.02 is all they can lose."""
    s.poor(72602, seat)
    p = s.t.people[s.ids[seat]]
    p.limit = p.bought_in
    return s


def _in_debt(s):
    s.bet(0, 40)
    return s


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


def _paid(old=False):
    """You are on Banker, which wins. old: a round from before the commission, which ends with a tie that wins for Player."""
    s = House("baccarat", 6, 3, deck="Kh Kc 2h 2c 8d 8c" if old else "Kh 3c 6h 4c").open()
    s.t.hand.fee = 0 if old else s.t.hand.fee
    for seat, a in ((4, 40), (5, 60), (1, 0), (2, 0), (0, 100)):
        s.bet(seat, a, "player" if old or seat == 4 else "banker")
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


def live_sides(pw, size, out):
    """Side bets by tap or by key: the bet has them, a win is said long enough to read it, and nothing of it before the cards lie there."""
    bad, phone = [], size in PHONES
    for game, deck in (("blackjack", SIDE.replace("Kd", "5d", 1)), ("baccarat", SIDE_BACC)):
        b = Browser(pw, size)
        g, s = b.g, House(game, 6, 3, max_bet=100, deck=deck).with_sides().open()
        b.sim = s
        b.still(s.view(0))
        g.wait_for_timeout(500)
        if phone:
            g.tap(".sidedoor")
            g.tap(".asides button >> nth=0")
            g.tap(".sidedoor")
            g.tap(".wager .a:not(.no)")
        else:
            for key in ("s", "1", "s", "Enter" if game == "blackjack" else "p"):
                g.keyboard.press(key)
        g.wait_for_timeout(400)
        mine = s.view(0)["house"]["players"][2]
        if [(x["bet"], x["amount"]) for x in mine["side"]] != [(house.sidebets.BETS[game][0], 4)] or "4 at the side" not in g.inner_text(".wager p"):
            bad.append(f"{size} {game}: the side bet did not get through: {mine['side']}")
        for seat in (4, 5, 1, 2):
            s.bet(seat, 20, "tie" if game == "baccarat" else None, **{house.sidebets.BETS[game][1]: 10})
        b.push()
        said, cards, start = [], None, time.time()
        while time.time() - start < 7:
            on = g.evaluate("()=>[document.querySelector('.msg.on')?.textContent||'',document.querySelectorAll('.stage>.card').length,document.querySelectorAll('.chips .won').length]")
            if on[2] and cards is None:
                cards = on[1]
                g.screenshot(path=out / f"live-side-{game}-{size}.png")
                bad += [f"{size} {game} side: {x}" for x in g.evaluate(CHECK)]
            if "pays" in on[0]:
                said.append(time.time())
            g.wait_for_timeout(50)
        if cards != (12 if game == "blackjack" else 4):
            bad.append(f"{size} {game}: side bets were told with {cards} cards on the table")
        if len(said) < 2 or said[-1] - said[0] < (1.8 if game == "blackjack" else .9):
            bad.append(f"{size} {game}: a win at the side stood {said[-1] - said[0] if said else 0:.1f} s")
        else:
            print(f"{size} {game}: a win at the side stood {said[-1] - said[0]:.1f} s")
        bad += b.errs
        b.b.close()
    return bad


def live_switch(pw, size, out):
    """The host's switch for side bets: in the form only with a bank, and without it no word of them when a bank is opened."""
    bad = []
    b = Browser(pw, size)
    g, s = b.g, House("blackjack", 6, 0)
    b.sim = s
    box = lambda words: g.locator(f"#set-host label.set:has-text('{words}')")

    def settings():
        s.version = getattr(s, "version", 0) + 100
        b.still(s.view(0))
        g.wait_for_timeout(400)
        b.setting()
        g.wait_for_timeout(450)

    settings()
    if not box("The bank may allow side bets").locator("input").is_checked():
        bad.append(f"{size}: the host's box is off although the table has side bets")
    box("The bank may allow side bets").scroll_into_view_if_needed()
    g.screenshot(path=out / f"live-switch-{size}-host.png")
    box("The bank may allow side bets").click()
    g.wait_for_timeout(300)
    if not b.sent or b.sent[-1].get("side_bets") is not False:
        bad.append(f"{size}: the switch sends {b.sent[-1:]}")
    s.t.house = False
    settings()
    if box("The bank may allow side bets").is_visible():
        bad.append(f"{size}: a box for side bets without a bank")
    b.b.close()
    for on in (True, False):
        b = Browser(pw, size)
        g, s = b.g, House("blackjack", 6, 0)
        b.sim = s
        s.t.side_bets = on
        b.still(s.view(0))
        g.wait_for_timeout(500)
        g.click(".question .tile[data-id=blackjack]")
        g.wait_for_timeout(200)
        seen = "Side bets" in g.inner_text(".choose")
        g.click(".choose button:has-text('Rules')")
        g.wait_for_timeout(300)
        told = "Perfect Pairs" in g.evaluate("()=>document.querySelector('.rules').textContent")
        if (seen, told) != (on, on):
            bad.append(f"{size}: side bets {'on' if on else 'off'}, but in the question {seen} and in the rules {told}")
        bad += b.errs
        b.b.close()
    return bad


def live(pw, size, out):
    """A round of each game played in the page, by tap or by key: everything shown in time, and nothing left behind. Returns what is wrong."""
    bad, phone = [], size in PHONES
    bad += live_sides(pw, size, out)
    bad += live_switch(pw, size, out)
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
                press("b", "Book")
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


def firsts(pw, size, out):
    """The first round with a bank in this browser: the lines that surprise people until one's own bet, or for the bank until the cards; the i, which opens this game's rules; and that a tie gives the bets back."""
    bad = []
    for game, bank, asked in ((g, k, q) for g in ("blackjack", "baccarat") for k in (3, 0) for q in (False, True)):
        b = Browser(pw, size)
        g, first = b.g, b.g.locator(".notice.first")
        name = f"first-{game}{'-bank' if not bank else ''}{'-asked' if asked else ''}-{size}"
        s = b.sim = House(game, 6, bank, deck="Kh Kc 2h 2c 8d 8c" if game == "baccarat" else None).open()
        for seat, n, spot in ((4, 40, "player"), (5, 100, "banker"), (1, 0, None)):
            s.bet(seat, n, spot if game == "baccarat" else None)
        if asked:
            _asked(s)
        b.still(s.view(0))
        g.wait_for_timeout(600)
        need = lambda ok, what: ok or bad.append(f"{name}: {what}")
        need(asked or first.count() == 1 and first.is_visible(), "no first lines")  # they wait while something else is asked
        g.screenshot(path=out / f"{name}.png")
        bad += [f"{name}: {x}" for x in g.evaluate(CHECK) + b.errs]
        cut = first.count() and first.evaluate("e => [...e.querySelectorAll('p')].some((p) => p.scrollHeight > p.clientHeight + 2 && getComputedStyle(p).display !== 'inline')")
        need(not cut, "the lines are cut off")
        if not asked:
            i = g.locator(".stage > .info.at:not([hidden]), #game-i").locator("visible=true")
            need(i.count() == 1, f"{i.count()} times an i")
            if i.count():
                i.first.click()
                g.wait_for_timeout(400)
                need(g.inner_text("dialog[open] h2").lower() == game, "the i opens other rules")
                need(g.locator("dialog[open] li").first.inner_text().startswith("Blackjack, an ace and a ten on the first two cards, pays 3 to 2" if game == "blackjack" else "Player pays 1 to 1. Banker pays 95 for 100"), "what surprises is not first in the rules")
                g.screenshot(path=out / f"{name}-rules.png")
                g.keyboard.press("Escape")
                g.wait_for_timeout(300)
            if bank:
                s.bet(0, 20, "player" if game == "baccarat" else None)
                b.push()
                g.wait_for_timeout(400)
                need(not first.count(), "the lines stay after the bet")
            s.bet(2, 0)
            if not bank:
                s.bet(3, 0)
            b.push()
            g.wait_for_timeout(500)
            need(not first.count(), "the lines stay when the cards come")
            if game == "baccarat":
                try:
                    g.wait_for_function("()=>/Tie\\. Your bet comes back|Tie\\. (You|The bank) (win|lose|break)/.test(document.querySelector('.msg.on')?.textContent)", timeout=12000)
                except Exception:
                    bad.append(f"{name}: a tie does not say what it does")
                g.wait_for_timeout(300)
                g.screenshot(path=out / f"{name}-tie.png")
                bad += [f"{name} tie: {x}" for x in g.evaluate(CHECK)]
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
        for size in (a.size.split(",") if a.size else SIZES) if a.only in (None, "first") else ():
            for x in firsts(pw, size, a.out):
                bad += 1
                print(x)
        for size in () if a.only in ("live", "first") else a.size.split(",") if a.size else SIZES:
            b = Browser(pw, size)
            for name, make in scenes():
                if a.only not in (None, "scenes", name) and not (a.only == "debt" and "-debt" in name and not name.endswith("-asked")) and not (a.only == "asked" and name.endswith("-asked")) and not (a.only == "side" and name.startswith("side-") and not name.endswith("-asked")):
                    continue
                s = b.sim = make()
                version += 1  # the page wants them to grow
                b.still({**s.view(0), "version": version}, 250)
                b.g.wait_for_timeout(450)
                found_ev = []
                if name.startswith("choose"):
                    b.g.wait_for_selector(".question:not([hidden])", timeout=8000)
                    if name.endswith(("-bank", "-debt")):
                        b.g.click(f".question .tile[data-id={'baccarat' if 'baccarat' in name else 'blackjack'}]")
                        if not b.g.inner_text(".question .ev").startswith("EV about +" if "baccarat" in name else "EV about 0"):
                            found_ev.append("no word about the bank's average gain")
                    if name.endswith("-wait") and b.g.locator(".question .tile:disabled:has-text('in 2 orbits')").count() != 2:
                        found_ev.append("the tiles of the bank do not say how long to wait")
                    found_ev += b.g.evaluate(TILES)
                    if name.endswith("-over"):  # more than their own limit allows
                        b.g.click(".question .tile[data-id=blackjack]")
                        b.g.fill("[aria-label='Another max bet']", "1900")
                    if name.endswith("-tiemax"):
                        b.g.click(".question .tile[data-id=baccarat]")
                        b.g.fill("[aria-label='Another max bet']", "100")
                        told = b.g.inner_text(".question .deal"), b.g.inner_text(".question .worst")
                        if "max bet 100, tie 10" not in told[0] or "At worst you lose 500" not in told[1]:
                            found_ev.append(f"the max of a tie: {told}")
                    if name.endswith("-omaha"):
                        b.g.click(".tile[data-id=plo]")
                if name.endswith(("-open", "-chosen", "-limit")):  # the rows for the side bets
                    b.g.wait_for_timeout(100)
                    b.g.click(".wager .sidedoor")
                    if not name.endswith("-open"):
                        for i in (2, 4):
                            b.g.click(f".wager .asides button >> nth={i}")
                        b.g.click(".wager .sidedoor")
                if name.startswith("bacc-tiemax") and "Max bet 100, Tie 10" not in (cap := b.g.inner_text(".cap")):
                    found_ev.append(f"the max of a tie is not on the table: {cap}")
                if want := {"bacc-commission": "Banker wins. You win 95 (5% commission)", "bacc-before": "Tie at 0: Player wins. You win 100"}.get(name):
                    if (told := b.g.inner_text(".msg")).strip() != want:
                        found_ev.append(f"{told}, not {want}")
                if name == "bacc-bets":
                    for much, words in (("1", "wins 1"), ("25", "wins 23"), ("100", "0.95 to 1")):
                        b.g.fill("[aria-label='Another amount']", much)
                        if words not in (told := b.g.inner_text(".wager .a.banker")):
                            found_ev.append(f"a bet of {much} on Banker: {told}, not {words}")
                        found_ev += b.g.evaluate(CHECK)
                if name == "bacc-tiemax":  # more than a tie takes, and not more
                    for much, words in (("50", "max 10"), ("10", "8 to 1")):
                        b.g.fill("[aria-label='Another amount']", much)
                        tie = b.g.locator(".wager .a.tie")
                        if words not in tie.inner_text() or tie.is_disabled() != (much == "50") or b.g.locator(".wager .a.banker").is_disabled():
                            found_ev.append(f"a bet of {much}: {tie.inner_text()}")
                        if much == "50":
                            b.g.screenshot(path=a.out / f"{name}-over-{size}.png")
                            found_ev += b.g.evaluate(CHECK)
                found = found_ev + b.g.evaluate(CHECK) + b.errs
                if "-debt" in name and not name.endswith("-asked"):  # nobody may miss what comes out of a bankroll
                    v = s.view(0)
                    want = {f"Bankroll \u2212{p['bankroll']}" for p in (v["house"] or {"players": []})["players"] if p.get("bankroll")}
                    told = b.g.evaluate("[...document.querySelectorAll('.bk')].filter(e => e.offsetWidth).map(e => e.textContent)")
                    if not told or not want <= set(told):
                        found.append(f"bankroll: {told}, not {want}")
                    if name.startswith("done") and not (b.g.is_visible(".later .owed") and "came from your bankroll. Bought in: " in b.g.inner_text(".later .owed")):
                        found.append("you are not told what came from your bankroll")
                if (legal := (s.view(0)["house"] or {}).get("legal")) and (told := b.g.inner_text(".act21 .book span")) != f"Book: {legal['book'].capitalize()}":
                    found.append(f"the book says {told}, not {legal['book']}")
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
