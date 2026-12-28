"""Rake: a part of the pot goes to nobody at the table. Taken before anything is split, never over the cap for the whole hand, never without a flop."""
import json
import os
import random
import shutil

import pytest

from poker import handfile as hf
from poker.engine import Hand, rake_of, rake_shares
from poker.games import BOARD, DOUBLE, GAMES, READY, SEATS, Stakes, can_straddle
from poker.table import Clock, NewTable, Table, digest, hand_winner, parse
from test_engine import choose_cards, drawable
from test_gamelog import replay
from test_handfile import ROOT, node, record
from test_ledger import balanced, reload, view
from test_table import NOW, code, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")
PLAYOUTS, SEED = int(os.environ.get("PLAYOUTS", 840)), int(os.environ.get("SEED", 0))


def step(hand, rng, wild):
    """One random legal action, as what Hand.act takes."""
    seat = hand.to_act if not hand.to_pass else rng.choice(hand.to_pass)
    legal = hand.legal(seat)
    if pick := legal.get("pick"):
        return seat, pick["do"], None, hand.usual_pick(seat)
    if legal["draw_keep"]:
        return seat, "draw_keep", None, None, rng.random() < .5
    if legal["draw"]:
        cards = rng.sample(drawable(legal), rng.randint(0, legal["draw"]["max"]))
        return (seat, "draw", None, cards, True) if len(cards) == 1 and legal["draw"]["open"] and rng.random() < .5 else (seat, "draw", None, cards)
    r = legal["raise"]
    if r and rng.random() < wild:
        return seat, r["kind"], rng.choice([r["min"], r["max"], rng.randint(r["min"], r["max"])]), None
    if legal["call"] and rng.random() < .12:
        return seat, "fold", None, None
    return seat, "check" if legal["check"] else "call", None, None


def play(seed):
    """The same cards and actions with rake and without."""
    rng = random.Random(seed)
    game = READY[seed % len(READY)]
    n = rng.randint(2, min(6, SEATS[game]))
    seats = [(s, rng.choice([30, 200, 1000, 5000]) + rng.randint(0, 9)) for s in range(n)]
    bomb = rng.randint(1, 40) if rng.random() < .3 else None
    double = game in DOUBLE and rng.random() < .4
    straddle = not bomb and n > 2 and can_straddle(game) and seats[-1][1] > 20 and rng.random() < .3 and min(s for _, s in seats) > 20
    rake = rng.choice([.5, 1, 2.5, 5, 10]), rng.choice([0, 0, 1, 7, 50, 300])
    plain = Hand.new("h", game, seats, rng.randrange(n), Stakes(), not double and rng.random() < .7, None, bomb, straddle, double)
    wild = rng.choice([.1, .3, .7])
    while not plain.done:
        if plain.waiting == "runs":
            plain.choose_runs(rng.choice([1, 2]))
        elif plain.auction and plain.auction["phase"] != "over":
            choose_cards(plain, rng)
        elif plain.waiting:
            plain.deal_next()
        else:
            plain.act(*step(plain, rng, wild))
    return plain, Hand.load(plain.dump() | {"rake": list(rake)}), rake


def even(amount, parts):
    return [amount // len(parts) + (i < amount % len(parts)) for i in range(len(parts))]


def paid_again(plain, rake):
    """What everybody should win, from who won which part without rake: each pot smaller by its share, then cut as ever."""
    pots, out = {}, {}
    for w in plain.wins:
        pots.setdefault(w["pot"], []).append(w)
    amounts = [sum(w["amount"] for w in pots[i]) for i in sorted(pots)]
    for i, less in zip(sorted(pots), rake_shares(amounts, rake)):
        wins, runs = pots[i], sorted({w.get("run") for w in pots[i]}, key=lambda r: r or 0)
        parts = len(GAMES[plain.game]["hands"]) if any(w["half"] for w in wins) else 1
        had = {}  # run: who won the part before, and what each has of this board by now
        for run, amount in zip(runs, even(amounts[i] - less, runs)):
            here = [w for w in wins if w.get("run") == run]
            halves = list(dict.fromkeys(w["half"] for w in here))
            shares = even(amount, range(parts))
            shares = [sum(shares) - sum(shares[1:len(halves)]), *shares[1:len(halves)]] if len(halves) < parts else shares
            if len(halves) < parts and parts == 3:
                return None  # which of the others is missing is checked elsewhere; the sums are checked always
            for half, x in zip(halves, shares):
                winners = [w["seat"] for w in here if w["half"] == half]
                before = same[1] if (same := had.get(run)) and same[0] == set(winners) else dict.fromkeys(winners, 0)
                # The same people share the next part of this board too: the odd chips of both go round once, not twice to the first.
                both = dict(zip(winners, even(x + sum(before.values()), winners)))
                if min(both[s] - before[s] for s in winners) < 0:
                    both = {s: before[s] + n for s, n in zip(winners, even(x, winners))}
                had[run] = set(winners), both
                for seat in winners:
                    out[seat] = out.get(seat, 0) + both[seat] - before[seat]
    return {s: n for s, n in out.items() if n}


@pytest.mark.parametrize("chunk", range(14))
def test_any_hand_of_any_game(chunk):
    again, records, files = 0, [], []
    for seed in range(SEED + chunk, SEED + PLAYOUTS, 14):
        plain, raked, rake = play(seed)
        view, before = raked.view(None), plain.view(None)
        pot, taken = before["pot"], view.get("rake", 0)
        flop = bool(before["board"])
        assert taken == (rake_of(pot, *rake) if flop else 0), seed
        assert not rake[1] or taken <= rake[1]
        assert 0 <= taken * 100 <= pot * rake[0] and (rake[1] and taken == rake[1] or (taken + 1) * 100 > pot * rake[0] or not flop), seed
        won = {s: sum(w["amount"] for w in raked.wins if w["seat"] == s) for s in raked.seats}
        assert view["pot"] == pot == sum(won.values()) + taken and view["pots"] == before["pots"], seed
        assert sum(raked.stacks().values()) + taken == sum(s for _, s in raked.start) and min(raked.stacks().values()) >= 0, seed
        # Losers lose the same: nobody pays rake on top, and a bet nobody called is not touched.
        lost = {s: plain.stacks()[s] - sum(w["amount"] for w in plain.wins if w["seat"] == s) for s in plain.seats}
        assert {s: raked.stacks()[s] - won[s] for s in raked.seats} == lost, seed
        if pot >= 60:  # with a few chips a whole part may be worth nothing
            assert hand_winner(raked) == hand_winner(plain), seed
        if pot >= 60 and (want := paid_again(plain, taken)) is not None:
            again += 1
            assert {s: n for s, n in won.items() if n} == want, seed
        twin = Hand.load(raked.dump())
        assert twin.stacks() == raked.stacks() and twin.view(None) == view, seed
        # The hand as a file: both readers and PokerKit agree on every chip.
        files.append(hf.dump_hand(raked, 0))
        assert hf.loads(hf.dumps(files[-1])) == ([files[-1]], []), seed
        assert (files[-1]["v"] == 17 or "lots" in files[-1]["game"] and bool(taken)) == bool(taken) == any(a["type"] == "rake" for a in files[-1]["actions"]), seed
        last = hf.compile_hand(files[-1]).steps[-1]
        assert last["pot"] == 0 and last["stacks"] == raked.stacks(), seed
        records.append(record(raked, dict(raked.start), 0))
        nets = {s: n - dict(raked.start)[s] for s, n in raked.stacks().items()}
        records[-1]["net"] = {str(s): nets[s] for s in nets if s in lost}
    assert again
    if shutil.which("node"):
        ending = json.dumps((ROOT / "poker/static/ending.js").as_uri())
        got = node(f"return Promise.all([import({ending})]).then(([e]) => data.map((r) => {{ const x = h.fromRecord(r); return [x, h.steps(x), e.nets(r)]; }}));", records)
        for r, f, (x, steps, net) in zip(records, files, got):
            assert x == json.loads(json.dumps(f)) and steps == json.loads(json.dumps(hf.compile_hand(f).steps))
            assert {s: n for s, n in net.items() if n} == {s: n for s, n in r["net"].items() if n}


def hand(stacks, rake, game="nlhe", **more):
    return Hand.new("h", game, list(enumerate(stacks)), 0, Stakes(), rake=rake, **more)


def test_no_flop_no_rake():
    h = hand([1000, 1000, 1000], (10, 0))
    h.act(0, "raise", 100)
    h.act(1, "call")
    h.act(2, "fold")
    assert h.street == 1
    h = hand([1000, 1000, 1000], (10, 0))
    for a in ((0, "raise", 300), (1, "fold"), (2, "fold")):
        h.act(*a)
    assert h.done and "rake" not in h.view(None) and h.stacks() == {0: 1015, 1: 995, 2: 990}


def test_a_bet_nobody_calls_is_not_raked():
    h = hand([1000, 1000], (10, 0))
    for a in ((0, "raise", 50), (1, "call"), (1, "bet", 100), (0, "raise", 500), (1, "fold")):
        h.act(*a)
    # 50 each before the flop and 100 each after it: 300. The other 400 were never in the pot.
    assert h.view(None)["rake"] == 30 and h.view(None)["pot"] == 300 and h.stacks() == {0: 1120, 1: 850}


def test_one_cap_for_all_pots_and_boards():
    d = hand([100, 400, 1000], (5, 12), "plo", double=True, bomb=1000).dump()
    h = Hand.load(d)
    v = h.view(None)
    assert h.done and v["rake"] == 12 and v["pot"] == 900 and sum(h.stacks().values()) == 1488
    by = {i: sum(w["amount"] for w in v["wins"] if w["pot"] == i) for i in (0, 1)}
    assert by == {0: 296, 1: 592}  # 300 and 600: a third of the rake and two thirds


def test_shares():
    assert rake_shares([300, 600], 12) == [4, 8] and rake_shares([10, 10, 10], 2) == [2, 0, 0] and rake_shares([1, 99], 10) == [0, 10] and rake_shares([5], 0) == [0]
    rng = random.Random(1)
    for _ in range(2000):
        pots = [rng.randint(1, rng.choice([3, 50, 10**7])) for _ in range(rng.randint(1, 5))]
        out = rake_shares(pots, n := rng.randint(0, sum(pots) // 10))
        assert sum(out) == n and all(0 <= x < pot for x, pot in zip(out, pots)), (pots, n)


@pytest.mark.parametrize("percent, cap, total, taken", [(5, 0, 30, 1), (5, 0, 19, 0), (.5, 0, 200, 1), (.5, 0, 199, 0), (2.5, 0, 1234, 30), (10, 300, 1_000_000, 300), (9.5, 0, 6_000_000, 570_000)])
def test_rounded_down_to_the_smallest_unit(percent, cap, total, taken):
    assert rake_of(total, percent, cap) == taken


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_counts_the_same():
    rng = random.Random(3)
    cases = [([rng.randint(1, 10 ** rng.randint(1, 12)) for _ in range(rng.randint(1, 5))], rng.randint(1, 20) / 2, rng.choice([0, 1, 300, 10**9])) for _ in range(3000)]
    got = node(f"return import({json.dumps((ROOT / 'poker/static/ending.js').as_uri())}).then((e) => data.map(([pots, p, cap]) => {{ const n = e.rakeOf(pots.reduce((a, b) => a + b, 0), p, cap); return [n, e.rakeShares(pots, n)]; }}));", cases)
    assert got == [[n := rake_of(sum(pots), p, cap), rake_shares(pots, n)] for pots, p, cap in cases]


def test_a_flip_has_none_and_bad_rake_is_refused():
    with pytest.raises(ValueError):
        hand([100, 100], (5, 0), flip=50)
    for bad in ((0, 0), (11, 0), (5, -1), (5, 1.5)):
        with pytest.raises(ValueError):
            hand([100, 100], bad)
    assert "rake" not in hand([100, 100], None).dump() and BOARD["nlhe"]


# --- at the table ---

def table(n=3, **over):
    t = make(n, Clock(between_hands=6), **over)
    host(t, "start")
    return t


def rest(t, now=NOW):
    """The hand that runs, called and checked to the end."""
    while t.hand:
        if t.hand.waiting:
            now += 60
            t.tick(now)
        else:
            move(t, "check" if t.hand.legal()["check"] else "call", now)
    return now


def deal(t, now):
    while not t.hand:
        now += 1
        t.tick(now)
    return now


def the_rake(t):
    return next((x["stack"] for x in view(t)["ledger"] if x["person"] == "rake"), 0)


def told(t):
    return [x["text"] for x in t.log if "ake" in x["text"]]


def test_a_line_of_its_own_and_everybody_can_see_it():
    t = table(3, rake=10, rake_cap=0)
    assert told(t) == ["Rake is 10% of each pot with a flop"]
    rest(t)  # 10 from each
    last = view(t, person(t, 2))
    assert last["hand"]["rake"] == 3 and last["hand"]["pot"] == 30 and last["history"][-1]["rake"] == 3 and (last["table"]["rake"], last["table"]["rake_cap"]) == (10, 0)
    assert last["ledger"][-1] == {"person": "rake", "name": "Rake", "bought_in": 0, "stack": 3, "net": 3, "left": True}
    balanced(t)
    assert sum(p.stack for p in t.people.values()) == 2997
    end = next(e for e in t.events if e["event"] == "end")
    assert end["rake"] == 3 and sum(end["pots"]) == 27
    lines, wrong = replay(t.events)
    assert not wrong and lines == last["ledger"]


def test_a_change_waits_for_the_next_hand_and_is_said():
    t = table(3)
    host(t, "settings", rake=5, rake_cap=2)
    assert not told(t) and t.rake == 0
    now = rest(t)
    assert the_rake(t) == 0 and told(t) == ["Rake is 5% of each pot with a flop, up to 2 a hand"]
    now = deal(t, now)
    host(t, "settings", now, rake=10, rake_cap=0)
    rest(t, now)
    assert the_rake(t) == 1  # still 5 % of 30
    now = deal(t, now)
    host(t, "settings", now, rake=0)
    rest(t, now)
    assert the_rake(t) == 4 and told(t)[-1] == "There is no rake any more"
    host(t, "settings", now, rake_cap=50, title="Else")
    assert len(told(t)) == 3  # nothing changed for anybody
    rest(t, deal(t, now))
    assert the_rake(t) == 4
    balanced(t)


@pytest.mark.parametrize("bad", [{"rake": 10.5}, {"rake": .3}, {"rake": -1}, {"rake": "5"}, {"rake_cap": -1}, {"rake_cap": 1.5}])
def test_only_half_percents_up_to_ten(bad):
    assert code(host, table(3), "settings", **bad) == "invalid"


def test_bomb_pots_yes_flips_no():
    t = table(3, rake=10)
    now = rest(t)
    t.flip = None
    host(t, "flip_start", now, amount=500)
    for i in range(3):
        while not t.flip or t.flip["deadline"] is None:
            now += 1
            t.tick(now)
        t.command(person(t, i).id, {"type": "flip_join", "yes": True}, now)
    t.tick(now)
    while not t.history[-1].get("kind"):
        now += 1
        t.tick(now)
    assert t.history[-1]["pot"] == 1500 and "rake" not in t.history[-1] and the_rake(t) == 3
    balanced(t)
    h = Hand.new("h", "nlhe", [(0, 500), (1, 500)], 0, Stakes(), bomb=50, rake=(10, 0))
    while not h.done:
        h.act(h.to_act, "check")
    assert h.view(None)["rake"] == 10


def test_a_bounty_and_squids_are_not_raked():
    """They go from stack to stack: what leaves the table is only what the hands say."""
    t = table(4, rake=10, bounty=50, side="squid", side_amount=10, side_cap=1)
    now, seen = NOW, 0
    for _ in range(12):
        now = deal(t, rest(t, now))
        seen = sum(e.get("rake", 0) for e in t.events if e["event"] == "end")
        assert the_rake(t) == seen
        balanced(t)
    assert seen and any(e["event"] == "side" for e in t.events)
    lines, wrong = replay(t.events)
    assert not wrong


def test_cents():
    t = table(3, cents=True, stack=2000, stakes={"small_blind": 10, "big_blind": 25}, rake=5, rake_cap=300)
    assert next(x for x in t.log if "ake" in x["text"]) | {"at": 0} == {"at": 0, "text": "Rake is 5% of each pot with a flop, up to ¤ a hand", "amounts": [300]}
    rest(t)
    assert the_rake(t) == 3  # 3.75 hundredths
    balanced(t)
    u = make(2, rake=5, rake_cap=3)
    host(u, "settings", stakes={"small_blind": 10, "big_blind": 20}, cents=True)
    assert u.rake_cap == 300
    v = make(2, rake=5, rake_cap=3)
    host(v, "settings", stakes={"small_blind": 10, "big_blind": 20}, cents=True, rake_cap=150)
    assert v.rake_cap == 150


def test_a_restart_in_the_middle_and_tables_from_before():
    t = table(3, rake=10, rake_cap=5)
    now = deal(t, rest(t))
    u = reload(t, now)
    assert u.hand.rake == (10, 5) and u.raked == t.raked == 3
    rest(u, now + 20)
    assert the_rake(u) == 6
    balanced(u)
    # Saved by a version that knew nothing of it, in the middle of a hand.
    t = table(3)
    state, hand_ = t.dump()
    for k in ("rake", "rake_cap", "raked"):
        del state[k]
    assert "rake" not in hand_
    old = Table.load(state, hand_, t.clock, NOW)
    for p in old.people.values():
        old.set_online(p.id, True, NOW)
    rest(old, NOW + 20)
    assert (old.rake, old.raked) == (0, 0)
    balanced(old)


def test_everybody_leaves_and_the_line_stays():
    t = table(3, rake=10)
    now = rest(t)
    t.command(person(t, 1).id, {"type": "leave"}, now)
    assert the_rake(t) == 3 and code(host, t, "merge", now, line="rake", into=t.host) == "no_line"
    left = next(g["person"] for g in t.gone)
    assert code(host, t, "merge", now, line=left, into="rake") == "no_line"
    balanced(t)


def test_a_practice_table_has_none():
    m = parse(NewTable, {"title": "T", "name": "P0", "stack": 1000, "pin": "123456", "stakes": {"small_blind": 5, "big_blind": 10}, "games": ["nlhe"]})
    t = Table.create(m, None, digest("0"), Clock(), NOW, ["Bot"])
    assert code(host, t, "settings", rake=5) == "illegal" and t.rake == 0


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_words_on_the_felt_name_the_rake_beside_side_games():
    """On arrival, wide and narrow. Rake and side games come together, so each of them must be a name and a value."""
    rake, more = {"rake": 5, "rake_cap": 7}, {"bounty_card": 20, "hot_streak": 10, "side": "stand", "side_amount": 30}
    got = node(f"return import({json.dumps((ROOT / 'poker/static/money.js').as_uri())}).then((m) => data.map((t) => [m.sidesLine(t), m.sidesLine(t, true)]))",
               [rake, {**rake, "bounty_card": 20}, {**rake, **more}, more, {}])
    assert got == [["Rake 5%, up to 7"] * 2, ["Rake 5%, up to 7, Bounty card 20", "Rake\nBounty card"],
                   ["Rake 5%, up to 7, Bounty card 20, Hot streak 10, Stand-up 30", "3 side games and rake"],
                   ["Bounty card 20, Hot streak 10, Stand-up 30", "Bounty card\nHot streak\nStand-up"], ["", ""]]
