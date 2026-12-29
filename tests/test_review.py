"""The hand reviewer's recorder and arithmetic (poker/static/review.js), run in node on states made by the real table."""
import hashlib
import json
import random
import re
import shutil
import subprocess
from itertools import combinations
from pathlib import Path

import pytest
from pokerkit import OmahaHoldemHand, StandardHighHand

from poker.engine import CARDS, Hand
from poker.handfile import TYPES, loads
from poker.hands import LineHand, describe, hand_type
from poker.table import Clock, Refused
from poker.teams import TeamHand
from conftest import enough
from test_engine import drawable
from test_table import NOW, host, make, person

STATIC = Path(__file__).parents[1] / "poker" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

CHECK = """
import * as R from "%(static)s/review.js";
import { parse, steps, stringify } from "%(static)s/handfile.js";
import { readFileSync } from "node:fs";
const { states, truth, seed } = JSON.parse(readFileSync(0, "utf8"));
let r = seed; const rnd = () => (r = r * 48271 %% 2147483647) / 2147483647;
const bad = []; const must = (ok, what) => { if (!ok) bad.push(what); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
class Box { // localStorage with a size limit
  constructor(limit = Infinity) { this.m = new Map(); this.limit = limit; }
  get length() { return this.m.size; }
  key(i) { return [...this.m.keys()][i] ?? null; }
  getItem(k) { return this.m.get(k) ?? null; }
  removeItem(k) { this.m.delete(k); }
  setItem(k, v) {
    let n = k.length + v.length; for (const [a, b] of this.m) if (a !== k) n += a.length + b.length;
    if (n > this.limit) throw new Error("full"); this.m.set(k, v); this.wrote?.(k, v);
  }
}
const open = (box) => { const s = new R.Store(box); s.open("t"); return s; };
const runs = {
  full() { const s = open(new Box()); states.forEach((x) => s.take(x)); return s; },
  ends() { const s = open(new Box()); states.forEach((x) => (!x.hand || x.hand.done || rnd() < .5) && s.take(x)); return s; }, // a slow page draws only the last of several states
  gaps() { const s = open(new Box()); states.forEach((x) => rnd() < .6 && s.take(x)); return s; },
  away() { const s = open(new Box()); states.forEach((x, i) => Math.floor(i / 25) %% 3 && s.take(x)); return s; },
  reload() { const box = new Box(); let s = open(box); states.forEach((x, i) => { if (i %% 7 === 3) s = open(box); s.take(x); }); return open(box); },
  tabs() {
    const box = new Box(), a = open(box), b = open(box); let from = null;
    box.wrote = (key, newValue) => { const to = from === a ? b : a; to.heard({ key, newValue }); };
    states.forEach((x) => { for (const s of [a, b]) if (rnd() < .7) { from = s; s.take(x); } }); return b;
  },
  late() { const box = new Box(), s = new R.Store(box); states.forEach((x, i) => { if (i === 60) s.open("t"); s.take(x); }); return open(box); }, // the hash of the code takes a moment
  blocked() { const s = open(new Proxy({}, { get() { throw new Error("no"); } })); states.forEach((x) => s.take(x)); must(!s.saving, "says it saves"); return s; },
  small() { const box = new Box(40000); box.m.set("poker.review.old.x", "{}"); box.m.set("other", "keep"); const s = open(box); states.forEach((x) => s.take(x)); must(box.getItem("other") === "keep", "deleted a stranger"); const kept = open(box).sorted(), all = s.sorted(); must(s.saving && kept.length && kept.at(-1).id === all.at(-1).id && (kept.length === all.length || kept[0].id !== all[0].id), "not the newest hands are saved"); return s; },
};
const cardsIn = (t) => t.match(/\\b[2-9TJQKA][cdhs]\\b/g) || [], out = {};
for (const [name, run] of Object.entries(runs)) {
  const s = run(), items = s.sorted(), seen = { hands: items.length, complete: 0, partial: 0, result: 0, void: 0 };
  for (const item of items) {
    const t = truth[item.id], hand = item.hand || R.compile(item.rec), f = R.facts(hand, item.rec), at = `${name} hand ${t.n}`;
    if (t.void) { must(f.void && !hand, `${at} void`); seen.void++; continue; }
    must(!f.void, `${at} is not void`);
    { const { states, ...rest } = f; must(same({ ...R.facts(hand, item.rec, true), pots: null }, { ...rest, pots: null }) && same(R.facts(hand, item.rec, true).pots, f.pots), `${at} read in brief`); }
    if (f.net !== null && f.me !== null) must(f.net === t.net, `${at} net`);
    if (f.done) must(f.won === t.won && f.pot === t.pot, `${at} pot`);
    must(f.cards.every((c, i) => c === "??" || t.mine.includes(c)), `${at} own cards`);
    must(R.result(f).length > 3 && !/undefined|null|NaN/.test(R.result(f)), `${at} words`);
    if (!hand) { seen.result++; must(name !== "full", `${at} has no hand`); continue; }
    const allowed = new Set([...t.shown, ...t.board, ...t.mine]), text = R.asText(hand);
    must(cardsIn(text).every((c) => allowed.has(c)) && !/undefined|null|NaN/.test(text), `${at} text`);
    must(same(Object.fromEntries(hand.seats.map((x) => [x.seat, x.stack])), t.start), `${at} start`);
    const open = new Set([...t.shown, ...t.board]);
    for (const hideNames of [true, false]) {
      const file = stringify(R.forFile(hand, { hideCards: true, hideNames }));
      must(cardsIn(file).every((c) => open.has(c)), `${at} file gives cards away`);
      must(!hideNames || !/"P\\d"/.test(file), `${at} file gives names away`);
      must(parse(file).errors.length === 0, `${at} file`);
    }
    must(same(parse(stringify(R.forFile(hand, { hideCards: false, hideNames: false }))).hands[0], hand), `${at} round trip`);
    if (!f.complete) { seen.partial++; must(name !== "full" || !t.turns.length, `${at} incomplete`); continue; }
    seen.complete++;
    must(same(Object.fromEntries(hand.results.map((x) => [x.seat, x.stack])), t.end), `${at} end`);
    if (["full", "reload", "late", "blocked"].includes(name)) must(same([...f.cards].sort(), [...t.last].sort()), `${at} lost own cards`);
    const turns = f.states.filter((x) => x.to_act !== null);
    must(same(turns.map((x) => [x.to_act, x.to_call || null]), t.turns), `${at} price to call`);
    for (const x of turns) { const o = R.odds(x); if (o) must(o.need > 0 && o.need < 1 && o.win <= x.pot, `${at} odds ${JSON.stringify(o)} pot ${x.pot}`); }
    const stop = R.stops(f.states); must(stop.at(-1) === f.states.length - 1 && turns.every((x) => stop.includes(x.n - 1) || ["pass", "discard", "split"].includes(f.states[x.n].type) && f.states[x.n].type === f.states[x.n - 1].type), `${at} stops`);
    must(f.showdown === t.showdown, `${at} showdown`);
  }
  seen.stats = R.stats(items.map((i) => R.facts(i.hand || R.compile(i.rec), i.rec)));
  delete seen.stats.line;
  out[name] = seen;
}
{ // clear: hands the server still lists stay away, later ones come
  const s = open(new Box()), half = states.findIndex((x, i) => i > states.length / 2 && x.hand?.done);
  states.slice(0, half + 1).forEach((x) => s.take(x)); s.clear(states[half]); s.take(states[half]);
  must(s.sorted().length === 0, "clear"); states.slice(half).forEach((x) => s.take(x)); must(s.sorted().length > 3, "after clear");
}
console.log(JSON.stringify({ bad: bad.slice(0, 20), count: bad.length, out }));
"""


def node(script, data):
    r = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(data), text=True, capture_output=True, timeout=100)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def aside(hand, seat):
    """What the richer of two partners does not play with. It is not in the file."""
    return hand.aside[seat] if isinstance(hand, TeamHand) else 0


def play(seed, monkeypatch, hands=45, players=None, **options):
    """States one player got, and what really happened."""
    rng, dealt, new, team = random.Random(seed), [], Hand.new, TeamHand.new
    # The table lets go of a hand that is over the moment it is dealt (blinds put everyone all in), so keep them here.
    monkeypatch.setattr(Hand, "new", lambda *a, **k: dealt.append(new(*a, **k)) or dealt[-1])
    monkeypatch.setattr(TeamHand, "new", lambda *a, **k: dealt.append(team(*a, **k)) or dealt[-1])
    t = make(players or rng.choice([2, 3, 6]), Clock(between_hands=6), **{"games": ["nlhe", "plo"], "rotate_every": 4, **options})
    me, now, states, truth, cancelled = person(t, 1), NOW, [], {}, False
    for p in t.people.values():
        p.straddle = True  # counts only at a table that allows it

    def snap():
        nonlocal now
        now += .5
        s = json.loads(json.dumps(t.view_for(me.id, now)))
        for h in [s["hand"], *s["history"]]:
            if h:
                h.pop("seals", None)
        states.append({**s, "now": int(now * 1000), "version": len(states)})

    def choose():
        nonlocal now
        if t.choosing:
            t.command(t.choosing["person"], {"type": "choose_game", "game": rng.choice(t.games), "bomb": rng.random() < .6}, now)
            if not t.hand and t.next_at:
                now = max(now, t.next_at)
            t.tick(now)

    host(t, "start", now)
    choose()
    while len(truth) < hands:
        hand = dealt[-1]
        assert hand.id not in truth
        seat = me.seat if t.dealt.get(me.seat) == me.id else None
        v = hand.view(seat)
        one = truth[hand.id] = {"n": len(truth), "start": {s: n - aside(hand, s) for s, n in sorted(hand.start)}, "void": False, "turns": [], "shown": [], "mine": [], "last": []}
        if seat is not None:
            one["mine"] = one["last"] = [c["card"] for p in v["players"] if p["seat"] == seat for c in p["cards"]]
        snap()
        cancel = not cancelled and len(truth) > 10 and not hand.done
        while t.hand:
            if t.asked:
                for pid in list(t.asked):
                    if t.asked:  # the first who wants it once ends it
                        t.command(pid, {"type": "run_twice", "yes": rng.random() < .9}, now)
                snap()
                continue
            if t.hand.waiting == "bids" and rng.random() < .9:  # otherwise the clock ends it
                bidder = rng.choice(t.hand.unsaid())
                t.command(t.dealt[bidder], {"type": "bid", "hand": t.hand_id, "amount": rng.choice([0, t.hand.may_bid(bidder), rng.randint(0, t.hand.may_bid(bidder))])}, now)
                snap()
                continue
            if t.hand.waiting:
                now = max(now, t.deadline)
                t.tick(now)
                snap()
                continue
            if t.passing:
                for q in list(t.passing):
                    pick, many = t.hand.legal(t.people[q].seat)["pick"], len(hand.held[hand.seats.index(t.people[q].seat)])
                    t.command(q, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": pick["do"], "cards": rng.sample(range(many), pick["count"])}, now)
                    if t.hand:
                        snap()
                log = hand.view(None)["log"]
                last = max(i for i, e in enumerate(log) if e["type"] == pick["do"])
                first = max(i for i, e in enumerate(log[:last]) if e["type"] != pick["do"]) + 1
                one["turns"] += [[e["seat"], None] for e in log[first:last + 1]]  # they stand there together, in the order of the table
                if seat is not None:
                    one["last"] = [c["card"] for q in hand.view(seat)["players"] if q["seat"] == seat for c in q["cards"]] or one["last"]
                    one["mine"] = one["mine"] + one["last"]
                continue
            legal, p = t.hand.legal(), t._actor()
            if legal.get("take"):
                t.command(p.id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": "take", "cards": [rng.choice(legal["take"])]}, now)
                if p.seat == seat:
                    one["mine"] = one["last"] = [c["card"] for q in hand.view(seat)["players"] if q["seat"] == seat for c in q["cards"]]
                snap()
                continue
            one["turns"].append([p.seat, legal["call"]])
            if legal["draw"] or legal["draw_keep"]:
                cards = rng.sample(drawable(legal), rng.choice([0, 1, 1, 2, 5])) if legal["draw"] else []
                what = {"action": "draw", "cards": cards, "open": len(cards) == 1 and rng.random() < .8} if legal["draw"] else {"action": "draw_keep", "keep": rng.random() < .5}
                t.command(p.id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, **what}, now)
                if seat is not None:
                    one["last"] = [c["card"] for q in hand.view(seat)["players"] if q["seat"] == seat for c in q["cards"]] or one["last"]
                    one["mine"] = one["mine"] + one["last"]
                snap()
                continue
            r = legal["raise"]
            options = ["check"] * 6 if legal["check"] else ["call"] * 6 + ["fold"] * 2
            action = rng.choice(options + ([r["kind"]] * 3 if r else []))
            extra = {"amount": rng.choice([r["min"], r["pot"] or r["max"], r["max"], rng.randint(r["min"], r["max"])])} if r and action == r["kind"] else {}
            t.command(p.id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": action, **extra}, now)
            if cancel and t.hand:
                snap()
                t.void_hand(now)
                one["void"] = cancelled = True
                snap()
                host(t, "start", now)
                choose()
                break
            if t.hand:
                snap()
        if not one["void"]:
            v = hand.view(None)
            won = {s: sum(w["amount"] for w in v["wins"] if w["seat"] == s) for s in one["start"]}
            one |= {"end": {s: n - aside(hand, s) for s, n in sorted(hand.stacks().items())}, "pot": v["pot"], "won": won.get(seat, 0),
                    "net": hand.stacks()[seat] - aside(hand, seat) - one["start"][seat] if seat is not None else None,
                    "board": [c["card"] for b in v.get("boards", [v["board"]]) for c in b], "showdown": any(w["hand"] for w in v["wins"]), "log": v["log"], "seat": seat}
            snap()
            if rng.random() < .3:
                p = rng.choice([q for q in t.people.values() if q.id in t.own])
                try:
                    t.command(p.id, {"type": "show", "cards": [rng.randint(0, 1)]}, now)
                    snap()
                except Refused:
                    pass
            shown = t.history[-1]["shown"]
            one["shown"] = [c["card"] for lot in v.get("auction", {}).get("lots", []) for c in lot["cards"]] + [e["card"]["card"] for e in v["log"] if e["type"] == "draw_open"] + [c["card"] for p in v["players"] for c in p["cards"] if c.get("card")] + [c["card"] for cs in shown.values() for c in cs]
        for p in t.people.values():  # rebuys and odd stacks between hands
            if p.stack < 10 or rng.random() < .15:
                host(t, "set_stack", now, person=p.id, stack=rng.choice([7, 60, 333, 1000, 2500]))
        if rng.random() < .1:
            host(t, "settings", now, stakes=rng.choice([{"small_blind": 5, "big_blind": 10}, {"small_blind": 10, "big_blind": 20}]))
        me.sitting_out = len(t.people) > 2 and rng.random() < .1
        snap()
        t._schedule(now)
        now = max(now, t.next_at or now)
        if dealt[-1].id in truth:
            t.tick(now)
            choose()
    return states, truth


@pytest.mark.parametrize("seed", range(1, 7))
def test_recorded_hands_match_the_table(seed, monkeypatch):
    states, truth = play(seed, monkeypatch, rake=(0, 7.5)[seed % 2], rake_cap=(0, 40)[seed % 4 // 2])
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
    out = got["out"]
    whole = [h for h in truth.values() if not h["void"]]
    # A hand that ended at the blinds with both of them short does not say what the stakes were, so it may be incomplete.
    assert out["full"]["complete"] >= sum(bool(h["turns"]) for h in whole) and out["full"]["hands"] == len(truth) and out["full"]["void"] == 1
    assert out["reload"] == out["full"] == out["blocked"] == out["late"]
    assert out["away"]["complete"] < len(whole)
    mine = [h for h in whole if h["seat"] is not None]
    before = [h["log"][:next((i for i, e in enumerate(h["log"]) if e.get("name") == "flop"), None)] for h in mine]
    chose = [{e["type"] for e in log if e.get("seat") == h["seat"]} & {"call", "bet", "raise"} for h, log in zip(mine, before)]
    s = out["full"]["stats"]
    assert s["hands"] == s["vpip"][1] + s["partial"] == len(mine)
    assert s["net"] == sum(h["net"] for h in mine) and s["biggest"] == max(h["won"] for h in mine)
    assert s["noNet"] == 0 and s["vpip"][0] == sum(bool(c) for c in chose) and s["pfr"][0] == sum(bool(c & {"bet", "raise"}) for c in chose)


@pytest.mark.parametrize("seed", range(1, 13))
def test_split_games_and_hands_run_twice(seed, monkeypatch):
    """Every hand seen from start to end replays in full: draws, open cards, both boards, the halves."""
    states, truth = play(seed, monkeypatch, 24, games=["drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "plo5", "tictac", "tesseract", "pineapple", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "nlhe", "pass49", "auction", "auctionplo", "crayfish"], rotate_every=1, double=seed % 3 == 0, run_twice="ask", rake=(0, 5)[seed % 2])
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
    out, whole = got["out"], [h for h in truth.values() if not h["void"]]
    assert out["full"]["complete"] >= sum(bool(h["turns"]) for h in whole) and out["full"]["hands"] == len(truth)
    # Both blinds short: from the end alone nobody can tell what the stakes were. There may still be turns, to draw.
    short = [h for h in whole if all(h["start"][e["seat"]] == e["amount"] for e in h["log"] if e["type"] == "blind")]
    assert out["ends"]["complete"] >= out["full"]["complete"] - len(short)
    assert out["reload"] == out["full"] == out["blocked"] == out["late"]


@pytest.mark.parametrize("seed", range(1, 5))
def test_teams(seed, monkeypatch):
    """Two win together, both get back what nobody called, and nothing says what a partner held who never showed it."""
    states, truth = play(seed, monkeypatch, players=(6, 4)[seed % 2], games=["teamplo"], bomb=(0, 5)[seed % 3 == 2], rake=(0, 5)[seed % 2])
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
    assert got["out"]["full"]["complete"] > 25


def test_picks_of_an_auction_are_not_kept_during_the_hand(monkeypatch):
    """What the others picked is gone from the browser once it is turned over, and there again when the hand is done."""
    states, _ = play(3, monkeypatch, 12, games=["auction", "auctionplo"], rotate_every=1)
    live = [s for s in states if s["hand"] and not s["hand"]["done"] and s["hand"]["auction"]["phase"] in ("picks", "look", "over")]
    assert {s["hand"]["auction"]["phase"] for s in live} == {"picks", "look", "over"}
    got = node("""
import { readFileSync } from "node:fs";
import * as R from "%s/review.js";
const cards = (x) => JSON.stringify(x).match(/"[2-9TJQKA][cdhs]"/g) || [];
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map((s) => cards(R.capture(s.hand, s)).map((c) => c.slice(1, 3)))));
""" % STATIC, live)
    for s, kept in zip(live, got):
        mine = {c["card"] for p in s["hand"]["players"] if p["person"] == s["you"]["id"] for c in p["cards"] if "card" in c}
        open_ = {c["card"] for p in s["hand"]["players"] if p["shown"] for c in p["cards"]}
        assert set(kept) <= mine | open_ | {c["card"] for b in s["hand"].get("boards", [s["hand"]["board"]]) for c in b}


@pytest.mark.parametrize("seed", range(1, 7))
def test_own_cards_when_the_deal_was_not_seen(seed, monkeypatch):
    """The page came late, or drew only the last of a burst of states: the hand still knows every card it had at the end."""
    states, truth = play(seed, monkeypatch, 12, games=["drawmaha"], run_twice="ask")
    late = [s for s in states if not s["hand"] or s["hand"]["done"] or any(e["type"] == "draw" and e["seat"] == s["you"]["seat"] for e in s["hand"]["log"])]
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const s = new R.Store(null); JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x));
console.log(JSON.stringify(s.sorted().filter((i) => i.hand && i.hand.complete).map((i) => [i.id, R.facts(i.hand).cards])));
""" % STATIC, late)
    drew = [(i, cards) for i, cards in got if any(e["type"] == "draw" and e["seat"] == truth[i]["seat"] for e in truth[i].get("log", []))]
    enough(drew, "a draw")
    assert all(sorted(cards) == sorted(truth[i]["last"]) for i, cards in drew)


@pytest.mark.parametrize("seed", range(1, 7))
def test_straddles(seed, monkeypatch):
    states, truth = play(seed, monkeypatch, straddle=True)
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
    whole = [h for h in truth.values() if not h["void"]]
    assert got["out"]["full"]["complete"] >= sum(bool(h["turns"]) for h in whole)
    enough(any(e["type"] == "straddle" for h in whole for e in h["log"]) or max(len(h["start"]) for h in truth.values()) == 2, "a straddle")


@pytest.mark.parametrize("seed", range(1, 7))
def test_bomb_pots(seed, monkeypatch):
    states, truth = play(seed, monkeypatch, 20, games=["nlhe", "drawmaha", "drawmaha49", "omahajack", "tictac", "tesseract", "pineapple", "sohe", "sodraw", "sojack", "drawmajack", "pass49"], choice="hand", bomb=3, double=True, run_twice="ask")
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]
    enough(any(s["hand"] and s["hand"]["bomb"] for s in states), "a bomb pot")
    assert got["out"]["full"]["complete"] >= sum(bool(h["turns"]) for h in truth.values() if not h["void"])


def test_second_hands_match_the_server():
    rng, cases = random.Random(5), []
    for _ in range(300):
        deal = rng.sample(CARDS, 10)
        hole, board = deal[:5], deal[5:5 + rng.choice([3, 4, 5])]
        for name in ("bacc_left", "blackjack_left", "line_bacc", "own_points", "own_few"):
            if name == "line_bacc":  # its own square, with four, eight or nine cards out
                board = rng.sample([c for c in CARDS if c not in hole], rng.choice([4, 8, 9]))
            try:
                want = describe(hand_type(TYPES[name]).from_game("".join(hole), "".join(board)))
            except ValueError:
                want = "Bust" if name != "line_bacc" else ""
            cases.append([name, hole, board, want])
    got = node("""
import * as W from "%s/review-worker.js";
import { readFileSync } from "node:fs";
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([n, h, b]) => W.sideHand(n, h, b))));
""" % STATIC, cases)
    assert got == [c[3] for c in cases] and "Bust" in got


def test_lines_match_the_server():
    """Tic Tac Tomaha: what the replay and the win chances call a hand, with four, eight and nine cards out."""
    rng, cases = random.Random(6), []
    for n in range(300):
        deal = rng.sample(CARDS, 13)
        hole, board = deal[:4], deal[4:4 + (4, 8, 9)[n % 3]]
        try:
            want = LineHand.from_game("".join(hole), "".join(board)).entry.label.value
        except ValueError:
            want = None
        cases.append([hole, board, want])
    got = node("""
import * as W from "%s/review-worker.js";
import { readFileSync } from "node:fs";
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([h, b]) => [W.lineValue(h, b) >> 20, W.strength(h, b, W.LINES)])));
""" % STATIC, cases)
    labels = ["High card", "One pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house", "Four of a kind", "Straight flush"]
    assert all((v, said) == (-1, "No line yet") if c[2] is None else labels[v] == c[2] for c, (v, said) in zip(cases, got, strict=True))


def test_storage_never_holds_the_table_code():
    code, other = "Zk3v9QeXw0aB_c1D", "Aa-3v9QeXw0aB_c1"
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const { code, other } = JSON.parse(readFileSync(0, "utf8")), m = new Map();
const box = { get length() { return m.size; }, key: (i) => [...m.keys()][i] ?? null, getItem: (k) => m.get(k) ?? null, removeItem: (k) => m.delete(k), setItem: (k, v) => m.set(k, v) };
m.set(`poker.hands.${code}.h1`, "a").set(`poker.hands.${code}.skip`, "[]").set(`poker.hands.${other}.h2`, "b").set("poker.panel", "open");
await R.moveOld(box); await R.moveOld(box);
console.log(JSON.stringify([...m]));
""" % STATIC, {"code": code, "other": other})
    one, two = (hashlib.sha256(c.encode()).hexdigest()[:16] for c in (code, other))
    assert dict(got) == {"poker.panel": "open", f"poker.review.{one}.h1": "a", f"poker.review.{one}.skip": "[]", f"poker.review.{two}.h2": "b"}


def test_cards_that_would_have_come_stay_apart(monkeypatch):
    states, truth = play(9, monkeypatch, 60)
    rabbits = {}
    for s in states:
        h = s["hand"]
        if h and h["done"] and s["next_hand_at"] and len(h["board"]) < 5 and not any(w["hand"] for w in h["wins"]):
            seen = {c["card"] for p in h["players"] for c in p["cards"] if c.get("card")} | {c["card"] for c in h["board"]} | set(truth[h["hand"]]["shown"])
            rabbits.setdefault(h["hand"], [c for c in CARDS if c not in seen][:5 - len(h["board"])])
            s["rabbit"] = {"by": s["you"]["id"], "cards": [{"card": c, "deck": 0, "i": 0, "salt": "00"} for c in rabbits[h["hand"]]]}
    assert rabbits
    got = node("""
import * as R from "%s/review.js";
import { stringify } from "%s/handfile.js";
import { readFileSync } from "node:fs";
const states = JSON.parse(readFileSync(0, "utf8")), run = (keep) => { const s = new R.Store(null); states.forEach((x) => s.take(keep ? x : { ...x, rabbit: null })); return s.sorted(); };
const out = (items) => items.filter((i) => i.hand).map((i) => [i.id, i.rabbit, R.facts(i.hand).board, R.asText(i.hand), stringify(i.hand)]);
console.log(JSON.stringify([out(run(true)), out(run(false))]));
""" % (STATIC, STATIC), states)
    assert {i: cards for i, cards, *_ in got[0] if cards} == {i: c for i, c in rabbits.items() if i in {x[0] for x in got[0]}}
    assert [[i, *rest] for i, _, *rest in got[0]] == [[i, *rest] for i, _, *rest in got[1]]  # board, text and file are the same without them


def test_hand_strength_and_equity():
    rng = random.Random(3)
    cases = []
    for _ in range(400):
        deal = rng.sample(CARDS, 13)
        a, b, board, omaha = deal[:4], deal[4:8], deal[8:], rng.random() < .3
        kind, n = (OmahaHoldemHand, 4) if omaha else (StandardHighHand, 2)
        x, y = (kind.from_game("".join(h[:n]), "".join(board)) for h in (a, b))
        cases.append([omaha, a[:n], b[:n], board, (x > y) - (x < y), x.entry.label.value])
    aces = [[list(a), list(k)] for a in combinations(["As", "Ah", "Ad", "Ac"], 2) for k in combinations(["Ks", "Kh", "Kd", "Kc"], 2)]
    hero, villain, flop = ["Ah", "Kh"], ["8s", "8c"], ["8h", "5h", "2c"]
    rest = [c for c in CARDS if c not in hero + villain + flop]
    share = 0
    for two in combinations(rest, 2):
        x, y = (StandardHighHand.from_game("".join(h), "".join([*flop, *two])) for h in (hero, villain))
        share += 1 if x > y else .5 if x == y else 0
    got = node("""
import * as W from "%s/review-worker.js";
import { readFileSync } from "node:fs";
const { cases, known, spot } = JSON.parse(readFileSync(0, "utf8"));
const v = (o, h, b) => (o ? W.omahaValue(h, b) : W.value([...h, ...b])), run = (hands, board) => { const g = W.equity(hands, board); for (;;) { const x = g.next(); if (x.done) return x.value.share; } };
console.log(JSON.stringify({ cases: cases.map(([o, a, b, board]) => [Math.sign(v(o, a, board) - v(o, b, board)), v(o, a, board) >> 20]), known: known.map((h) => run(h, [])), spot: run(spot.slice(0, 2), spot[2]) }));
""" % STATIC, {"cases": cases, "known": aces, "spot": [hero, villain, flop]})
    labels = ["High card", "One pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house", "Four of a kind", "Straight flush"]
    assert [[c[4], c[5]] for c in cases] == [[s, labels[k]] for s, k in got["cases"]]
    assert sum(got["known"]) / 36 == pytest.approx(.8195, abs=.0001)  # aces against kings over all suits, the usual figure
    assert got["spot"] == pytest.approx(share / 990)


def test_reviewer_never_builds_html_from_text():
    for name in ("review.js", "review-worker.js", "review-filters.js"):
        source = (STATIC / name).read_text()
        assert not re.search(r"innerHTML|insertAdjacentHTML|outerHTML|setAttribute\(\"style|fetch\(|WebSocket", source)
    assert "data:" not in (STATIC / "review.css").read_text()


def test_squids_are_kept_with_the_hand(monkeypatch):
    states, _ = play(6, monkeypatch, 30, side="squid", side_amount=20)
    want = {h["hand"]: h["squid"]["got"] for s in states for h in s["history"] if h["squid"] and h["squid"]["got"]}
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const m = new Map(), box = { get length() { return m.size; }, key: (i) => [...m.keys()][i] ?? null, getItem: (k) => m.get(k) ?? null, removeItem: (k) => m.delete(k), setItem: (k, v) => m.set(k, v) };
const read = () => { const s = new R.Store(box); s.open("t"); return s; }, s = read(); JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x));
console.log(JSON.stringify(read().sorted().map((x) => [x.id, x.squid ?? x.rec?.squid ?? 0])));
""" % STATIC, states)
    assert want and {i: n for i, n in got if n} == want


FILTERS = """
import * as F from "%s/review-filters.js";
const hand = (at, more = {}) => ({ at, pays: [], f: { me: 0, bb: 20, cents: false, game: "nlhe", pot: 100, net: 0, won: 0, put: false, atShowdown: false, folded: false, played: false, done: true, void: false, playing: [], ...more } });
const all = [
  hand(9, { pot: 2000, net: 1000, won: 2000, put: true, atShowdown: true, showdown: true, allIn: true, playing: ["Ana"] }),
  hand(8, { pot: 1000, net: -500, put: true, atShowdown: true, showdown: true, playing: ["Ana", "Ben"], game: "plo" }),
  hand(7, { pot: 400, net: -20, folded: true, playing: ["Ben"], game: "plo5", bomb: true }),
  hand(6, { pot: 60, net: 40, won: 60, put: true, game: "plo6" }),
  hand(5, { pot: 1000, net: null, me: null, playing: ["Ana", "Ben"], bb: 100 }),
  hand(4, { pot: 0, net: null, void: true, done: false }),
];
const chips = F.measure(all, "chips"), big = F.measure(all, "bb"), omaha = ["plo", "plo5", "plo6"];
const at = (on, m = chips) => all.filter((v) => F.test(v, on, m)).map((v) => v.at), on = (...keys) => keys.reduce((o, [g, k]) => F.press(o, g, k), F.none());
const some = on(["part", "won"], ["part", "put"]);
console.log(JSON.stringify({
  none: at(F.none()), won: at(on(["part", "won"])), either: at(on(["part", "won"], ["part", "lost"])), lostAtShowdown: at(on(["part", "lost"], ["part", "showdown"])), out: at(on(["part", "out"])),
  chips: at(on(["pot", 50])), big: at(on(["pot", 50]), big), again: at(on(["pot", 50], ["pot", 50])), other: at(on(["pot", 50], ["pot", 100])), same: [chips.same, F.measure(all.slice(0, 4), "bb").same, chips.base],
  both: at(on(["who", "Ana"], ["who", "Ben"])), kinds: at({ ...F.none(), kind: new Set(["allin", "bomb"]) }), bomb: at(on(["kind", "bomb"])),
  omaha: at(on(["games", omaha])), only: at(F.pressSize(on(["games", omaha]), omaha, "plo5")), two: at(F.pressSize(F.pressSize(on(["games", omaha]), omaha, "plo5"), omaha, "plo")),
  let: [...F.pressSize(F.pressSize(on(["games", omaha]), omaha, "plo5"), omaha, "plo5").games],
  would: [F.would(all, some, chips, "part", "lost"), F.would(all, some, chips, "part", "showdown"), F.would(all, some, chips, "who", "Ana"), F.would(all, some, chips, "pot", 100), F.would(all, some, chips, "games", omaha)],
  steps: F.potSteps(all, chips), stays: F.potSteps(all, chips, 300).includes(300), few: F.potSteps([], F.measure([], "bb")),
  order: Object.fromEntries(F.ORDER.map(([k]) => [k, F.order(all, k, chips).map((v) => v.at)])), players: F.players(all), count: F.count(on(["pot", 5], ["who", "Ana"], ["part", "won"])),
}));
"""


def test_filters():
    got = node(FILTERS % STATIC, 0)
    assert got["none"] == [9, 8, 7, 6, 5, 4]
    assert got["won"] == [9, 6] and got["either"] == [9, 8, 7, 6] and got["lostAtShowdown"] == [8] and got["out"] == [5]  # one group widens, two narrow; a cancelled hand is nothing of it
    assert got["chips"] == [9, 8, 5] and got["big"] == [9, 8] and got["again"] == got["none"] and got["other"] == [9]  # in big blinds each hand has its own
    assert got["same"] == [False, True, 20]
    assert got["both"] == [8, 5] and got["kinds"] == [] and got["bomb"] == [7]
    assert got["omaha"] == [8, 7, 6] and got["only"] == [7] and got["two"] == [8, 7] and sorted(got["let"]) == ["plo", "plo5", "plo6"]
    assert got["would"] == [1, 1, 1, 1, 1]
    assert got["steps"] and got["steps"] == sorted(set(got["steps"])) and got["stays"] and got["few"] == []
    assert got["order"] == {"new": [9, 8, 7, 6, 5, 4], "pot": [9, 8, 5, 7, 6, 4], "win": [9, 6, 7, 8, 5, 4], "loss": [8, 7, 6, 9, 5, 4]}
    assert got["players"] == ["Ana", "Ben"] and got["count"] == 3


def test_a_whole_table_fits_in_a_file(monkeypatch):
    """The 1,000 hands a browser keeps can be written, and read again here and there."""
    states, _ = play(3, monkeypatch, 20, games=["drawmaha", "plo6"], run_twice="ask")
    got = node("""
import * as R from "%s/review.js";
import { parse, stringify } from "%s/handfile.js";
import { readFileSync } from "node:fs";
const s = new R.Store(null); JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x));
const some = s.sorted().filter((x) => x.hand).map((x) => x.hand), file = stringify(Array.from({ length: 1000 }, (_, i) => ({ ...some[i %% some.length], id: `h${i}` }))), { hands, errors } = parse(file);
console.log(JSON.stringify({ hands: hands.length, errors, file }));
""" % (STATIC, STATIC), states)
    assert got["hands"] == 1000 and not got["errors"]
    hands, errors = loads(got["file"])
    assert len(hands) == 1000 and not errors


def test_a_hand_seen_again_after_the_next_one_was_cancelled():
    """The page came back during the next hand, with new blinds, so it had the last one from the history alone, without its blinds.
    Then that next hand is cancelled and the last one is on the table again, in full: its own blinds count, not the new ones."""
    t = make(3)
    me, now, states = person(t, 1), NOW, []

    def snap():
        states.append({**json.loads(json.dumps(t.view_for(me.id, now))), "now": int(now * 1000), "version": len(states)})

    host(t, "start", now)
    t.command(t._actor().id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": "fold"}, now)
    t.command(t._actor().id, {"type": "act", "hand": t.hand_id, "turn": t.hand.turn, "action": "fold"}, now)
    was = dict(t.stakes)
    host(t, "settings", now, stakes={"small_blind": 3 * was["small_blind"], "big_blind": 3 * was["big_blind"]})
    now = t.next_at
    t.tick(now)
    snap()  # the next hand is on
    t.void_hand(now)
    snap()
    assert [bool(states[0]["hand"]["done"]), bool(states[1]["hand"]["done"]), len(states[1]["history"])] == [False, True, 1]
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const s = new R.Store(null); JSON.parse(readFileSync(0, "utf8")).forEach((x) => s.take(x));
const h = s.sorted().map((x) => x.hand || R.compile(x.rec)).find((x) => x), f = R.facts(h);
console.log(JSON.stringify([f.complete, h.stakes.small_blind, h.stakes.big_blind, f.bb, f.states.filter((x) => x.to_act !== null).map((x) => x.to_call)]));
""" % STATIC, states)
    assert got == [True, was["small_blind"], was["big_blind"], was["big_blind"], [was["big_blind"], was["small_blind"]]]


def test_cards_seen_before_the_split_do_not_spoil_a_hand(monkeypatch):
    """SOHE Drawmaha: whoever saw the hand once before the split and then only its end still gets all of it."""
    states, truth = play(5, monkeypatch, 16, games=["sodraw", "sodrawbacc"])
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const all = JSON.parse(readFileSync(0, "utf8")), ends = new Map(all.filter((x) => x.hand?.done).map((x) => [x.hand.hand, R.capture(x.hand, x)])), out = [];
for (const x of all) if (x.hand && !x.hand.done && ends.has(x.hand.hand)) {
  const end = ends.get(x.hand.hand), split = (r) => r.log.some((e) => e.type === "split" && e.seat === r.me), early = R.capture(x.hand, x);
  const own = end.players.find((p) => p.seat === end.me)?.cards || []; // who mucked and was seen only before the split: nothing tells what they picked
  if (own.length && !own.includes("??") && R.compile(end)?.complete) out.push([!split(early) && split(end), R.compile(R.merge(early, end))?.complete ?? false]);
}
console.log(JSON.stringify(out));
""" % STATIC, states)
    assert sum(before for before, _ in got) > 10 and all(ok for _, ok in got)


def test_a_hand_kept_before_sohe_had_whole_hands_gives_its_result_only(monkeypatch):
    """Until Dec 28 2026 three of the games split their seven cards in another way. What a browser kept from then is not read with today's rules."""
    states, truth = play(2, monkeypatch, 6, games=["sobacc", "sodraw"], rotate_every=1)
    got = node("""
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const out = [];
for (const x of JSON.parse(readFileSync(0, "utf8"))) if (x.hand?.done) {
  const { v, ...old } = R.capture(x.hand, x), f = R.facts(R.compile(old), old);
  out.push([v, R.compile(old), f.complete, typeof R.result(f)]);
}
console.log(JSON.stringify(out));
""" % STATIC, states)
    assert len(got) >= 6 and all(x == [2, None, False, "string"] for x in got)
