"""Hands read again by somebody who is not at the table any more (static/myhands.js, savedHands in static/review.js, static/mine.js). The page itself: tools/check_myhands.py."""
import shutil

import pytest

from test_review import STATIC, node, play

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

BOX = """
import * as R from "%s/review.js";
import { readFileSync } from "node:fs";
const input = JSON.parse(readFileSync(0, "utf8")), m = new Map(), writes = [];
const box = { get length() { return m.size; }, key: (i) => [...m.keys()][i] ?? null, getItem: (k) => m.get(k) ?? null, removeItem: (k) => { writes.push(k); m.delete(k); }, setItem: (k, v) => { writes.push(k); m.set(k, v); } };
globalThis.window = { localStorage: box };
const say = (x) => console.log(JSON.stringify(x)), at = async (code, tidy) => { const s = new R.Store(box); s.open(await R.tableId(code), tidy); return s; };
""" % STATIC


def test_who_left_finds_the_hands_they_saw_and_no_more(monkeypatch):
    """They leave in the middle of a hand: it says that its end was not seen, and holds no card that was not on their page, nor does its replay."""
    states, _ = play(2, monkeypatch, 20, players=6)
    last = max(i for i, s in enumerate(states) if s["hand"] and not s["hand"]["done"] and s["hand"]["board"] and s["history"])
    got = node(BOX + """
const s = await at("a"); input.forEach((x) => s.take(x));
const n = await R.savedHands("a"), wrote = writes.length, again = await R.savedHands("a"), list = (await at("a", false)).sorted(), end = list.at(-1);
say({ n, again, quiet: writes.length === wrote, other: await R.savedHands("b"), list: list.length, id: end.id, says: R.result(R.facts(R.compile(end.rec), end.rec)), cards: JSON.stringify([end, R.compile(end.rec)]).match(/"[2-9TJQKA][cdhs]"/g).map((c) => c.slice(1, 3)) });
""", states[:last + 1])
    hand = states[last]["hand"]
    assert got["n"] == got["again"] == got["list"] > 5 and got["quiet"] and got["other"] == 0
    assert got["id"] == hand["hand"] and got["says"] == "The end was not seen"
    seen = {c["card"] for s in states[:last + 1] if s["hand"] and s["hand"]["hand"] == hand["hand"] for p in s["hand"]["players"] for c in p["cards"] if c.get("card")}
    assert set(got["cards"]) <= seen | {c["card"] for b in hand.get("boards") or [hand["board"]] for c in b}


def test_hands_deleted_after_leaving_stay_away(monkeypatch):
    """Back at the table the server lists its last ten hands again, the one that went on without them too. What was deleted before does not come back, what is new does."""
    states, _ = play(2, monkeypatch, 24, players=6)
    last = max(i for i, s in enumerate(states[:len(states) // 2]) if s["hand"] and not s["hand"]["done"])
    got = node(BOX + """
const [before, after] = input, s = await at("a"); before.forEach((x) => s.take(x));
const gone = s.sorted().map((x) => x.id).concat(s.live), late = await at("a", false); late.clear(null);
const none = await R.savedHands("a"), back = await at("a"); back.take(after[0]); const first = back.sorted().map((x) => x.id); after.forEach((x) => back.take(x));
const again = await at("a", false); again.clear(null); const both = await at("a"); both.take(after.at(-1));
say({ none, gone, came: first.concat(back.sorted().map((x) => x.id)), later: back.sorted().length, twice: both.sorted().length });
""", [states[:last + 1], [s for s in states[last:] if s["hand"] is None or s["hand"]["hand"] != states[last]["hand"]["hand"] or s["hand"]["done"]]])
    assert got["none"] == 0 and len(got["gone"]) > 5 and not set(got["gone"]) & set(got["came"]) and got["later"] > 5 and got["twice"] == 0


def test_reading_an_old_table_throws_nothing_away_and_an_evening_stays(monkeypatch):
    """Over the limit for all tables the oldest hands go when somebody plays, never when they only read. Three evenings of 280 hands with five and six cards fit."""
    states, _ = play(4, monkeypatch, 40, players=5, games=["plo5", "plo6", "drawmaha", "sohe", "sobacc", "pass49", "tesseract"], rotate_every=2)
    got = node(BOX + """
const s = await at("old"); input.forEach((x) => s.take(x));
const own = [...m].filter(([k]) => !k.endsWith("skip")), size = own.reduce((n, [k, v]) => n + k.length + v.length, 0) / own.length;
for (let i = 0; i < 30; i++) m.set(`poker.review.other.${i}`, JSON.stringify({ rec: { at: i, players: [], log: [], fill: "x".repeat(100_000) } }));
const all = m.size, n = await R.savedHands("old"); await at("old", false); const read = m.size; await at("new"); say({ size, all, read, n, played: m.size, hands: own.length });
""", states)
    assert got["n"] == got["hands"] and got["read"] == got["all"] > got["played"]
    assert got["size"] * 280 * 3 < 2_500_000, got["size"]


def test_no_storage_no_hands():
    assert node(BOX + """
const out = [await R.savedHands("a")];
window.localStorage = null; out.push(await R.savedHands("a"));
globalThis.window = { get localStorage() { throw new Error("blocked"); } }; out.push(await R.savedHands("a"));
globalThis.window = { localStorage: new Proxy({}, { get() { throw new Error("blocked"); } }) }; out.push(await R.savedHands("a"));
say(out);
""", {}) == [0, 0, 0, 0]


def test_a_closed_table_is_remembered_by_its_title_alone():
    got = node("""
const m = new Map(); globalThis.localStorage = { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) };
const { forget, keep, known, lastName, recall, shut } = await import("%s/mine.js");
keep("a", { name: "Leo", title: "Friday", seated: true, left: "words" }); keep("b", { name: "Leo", title: null }); keep("c", { title: "Sunday" });
shut("a"); shut("b"); shut("nobody"); const a = recall("a"); shut("a");
console.log(JSON.stringify({ a, same: recall("a").shut === a.shut, known: known(), name: lastName() }));
""" % STATIC, {})
    assert got["a"].pop("shut") > 1e12 and got["a"] == {"code": "a", "title": "Friday", "name": "Leo"}
    assert got["same"] and got["known"] == ["c", "a"] and got["name"] == "Leo"
