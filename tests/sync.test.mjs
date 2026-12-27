// node --test tests/sync.test.mjs
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { guess, makeClock, makeSync } from "../poker/static/sync.js";

/** Seat 0 is you, facing a bet of 10. */
function state({ version = 1, hand = "a", turn = 3, log = [{ type: "bet", seat: 1, amount: 10 }], legal = { fold: true, check: false, call: 10, raise: { kind: "raise", min: 20, max: 100 } }, chat = 0, done = false } = {}) {
  return { type: "state", version, turn_id: `${hand}:${turn}`, timer: { seat: 0 }, you: { id: "me", seat: 0 }, chat, ...(legal && { legal }),
    people: [{ id: "me", seat: 0, stack: 100 }, { id: "x", seat: 1, stack: 90 }],
    hand: { hand, turn, done, to_act: 0, pot: 25, log, players: [{ seat: 0, bet: 0, stack: 100, folded: false, all_in: false }, { seat: 1, bet: 10, stack: 90, folded: false, all_in: false }] } };
}
const after = (s, ...events) => ({ ...state({ version: s.version + 1, turn: s.hand.turn + events.length, log: [...s.hand.log, ...events], legal: null }) });
const CALL = { type: "call", seat: 0, amount: 10 }, FOLD = { type: "fold", seat: 0, amount: null }, CHECK = { type: "check", seat: 1, amount: null };

function setup() {
  let t = 0, busy = false;
  const seen = [], notes = [], sent = [], hurried = [];
  const s = makeSync({ hidden: () => setup.hidden, local: () => t, send: (type, fields) => new Promise((resolve, reject) => sent.push({ type, fields, resolve, reject: (m) => reject(new Error(m)) })) });
  s.table = { update: (state, { fresh }) => seen.push({ state, fresh }), busy: () => busy, hurry: (k) => hurried.push(k), note: (w) => notes.push(w) };
  return { s, seen, notes, sent, hurried, pass: (ms) => { t += ms; }, busy: (b) => { busy = b; } };
}
setup.hidden = false;

test("a guess touches your own chips and turn, and leaves the state it came from alone", () => {
  const s = state(), copy = structuredClone(s), g = guess(s, { action: "call" });
  assert.deepEqual(s, copy);
  assert.deepEqual([g.hand.players[0].bet, g.hand.players[0].stack, g.people[0].stack, g.hand.pot], [10, 90, 90, 35]);
  assert.deepEqual(g.hand.players[1], s.hand.players[1]);
  assert.deepEqual(g.hand.log.at(-1), CALL);
  assert.ok(!("legal" in g) && g.timer === null && g.hand.to_act === null && !g.hand.done);
  assert.deepEqual(guess(s, { action: "fold" }).hand.log.at(-1), FOLD);
  assert.equal(guess(s, { action: "raise", amount: 100 }).hand.players[0].all_in, true);
  assert.equal(guess(s, { action: "fold" }).hand.players[0].folded, true);
  assert.equal(guess(s, { action: "discard", cards: [] }), null);
});

test("an action is drawn before it is answered, carries the turn, and settles without a word", async () => {
  const { s, seen, notes, sent } = setup(), a = state();
  s.state(a);
  const done = s.send("act", { hand: "a", turn: 3, action: "call" });
  assert.ok(seen.at(-1).state.guess);
  assert.equal(sent[0].fields.turn_id, "a:3");
  s.state({ ...a, version: 2, chat: 1 }); // somebody chats meanwhile: the guess stays
  assert.ok(seen.at(-1).state.guess && seen.at(-1).state.chat === 1);
  const b = after(a, CALL);
  s.state(b);
  sent[0].resolve({ ok: true });
  await done;
  assert.equal(seen.at(-1).state, b);
  assert.ok(seen.every((x) => !x.fresh) && !notes.length);
});

test("refused: the table goes back, and only once", async () => {
  const { s, seen, notes, sent } = setup(), a = state();
  s.state(a);
  const done = s.send("act", { action: "call" });
  await assert.rejects(s.send("act", { action: "call" }), /stale/); // a second press while the first is out
  sent[0].reject("stale");
  await assert.rejects(done, /stale/);
  assert.equal(seen.at(-1).state, a);
  assert.equal(notes.length, 1);
  assert.equal(sent.length, 1);
});

test("the clock or another tab was first: what really happened is shown", () => {
  const { s, seen, notes } = setup(), a = state();
  s.state(a);
  s.send("act", { action: "call" }).catch(() => {});
  const b = after(a, FOLD);
  s.state(b);
  assert.deepEqual(seen.at(-1), { state: b, fresh: true });
  assert.equal(notes.length, 1);
});

test("a button from a state that is already history is not sent", async () => {
  const { s, sent, busy } = setup(), a = state();
  s.state(a);
  busy(true);
  s.state(after(a, FOLD)); // waits behind the animation
  await assert.rejects(s.send("act", { action: "call" }), /stale/);
  assert.equal(sent.length, 0);
  s.stop();
});

test("a short burst is played in order, spaced out, with nothing lost or twice", (t) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => mock.timers.reset());
  const { s, seen, pass } = setup(), a = after(state(), CHECK), b = after(a, CHECK), c = after(b, CHECK);
  s.state(state());
  for (const x of [a, b, c]) s.state(x);
  for (let i = 0; i < 6; i++) { pass(130); mock.timers.tick(130); }
  assert.deepEqual(seen.slice(1).map((x) => [x.state.version, x.fresh]), [[2, false], [3, false], [4, false]]);
});

test("far behind: straight to the newest, and the queue never outlives a second", (t) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => mock.timers.reset());
  const { s, seen, busy, hurried, pass } = setup();
  const L = [state()];
  for (let i = 0; i < 9; i++) L.push(after(L.at(-1), CHECK));
  s.state(L[0]);
  busy(true);
  for (const x of L.slice(1, 6)) s.state(x);
  assert.deepEqual([seen.length, seen.at(-1).state.version, seen.at(-1).fresh], [2, 5, true]);
  assert.ok(hurried.length);
  s.state(L[6]); // the leftover and one more
  pass(1001); mock.timers.tick(1001);
  assert.equal(seen.at(-1).state.version, 7);
});

test("a hidden tab gets everything at once; back in front, or after a long gap, nothing is replayed", () => {
  const { s, seen, busy, pass } = setup(), a = state(), b = after(a, CHECK), c = after(b, CHECK), d = after(c, CHECK);
  s.state(a);
  busy(true);
  setup.hidden = true;
  s.state(b);
  setup.hidden = false;
  assert.equal(seen.at(-1).state, b);
  s.awake();
  s.state(c);
  assert.deepEqual(seen.at(-1), { state: c, fresh: true });
  pass(5000);
  s.lost(); pass(4000); s.back();
  s.state(d);
  assert.deepEqual(seen.at(-1), { state: d, fresh: true });
});

test("a lost line counts from the last sign of life, not from when somebody noticed", (t) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => mock.timers.reset());
  const { s, seen, busy, pass } = setup(), a = state(), b = after(a, CHECK), c = after(b, CHECK);
  s.state(a);
  busy(true);
  pass(2000); s.lost(); // silent for 2 s, noticed only now
  pass(100); s.back();
  s.state(b);
  assert.deepEqual(seen.at(-1), { state: b, fresh: true });
  pass(500); s.lost(); pass(300); s.back(); // a blip
  s.state(c);
  assert.equal(seen.at(-1).state, b); // waits for its turn, as always
});

test("a frozen line that comes back is not played out, a slow clock is no frozen line", (t) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => mock.timers.reset());
  const { s, seen, busy, pass } = setup();
  const at = (s, now) => ({ ...s, now }), L = [state()];
  for (let i = 0; i < 4; i++) L.push(after(L.at(-1), CHECK));
  s.state(at(L[0], 70_000));
  busy(true);
  pass(2000); // what happened in between arrives all at once
  s.state(at(L[1], 70_600)); s.state(at(L[2], 71_900));
  assert.deepEqual([seen.at(-1).state.version, seen.at(-1).fresh], [3, true]);
  pass(20_000_000); // hours later their clock has fallen 2 s behind ours
  s.state(at(L[3], 71_900 + 19_998_000));
  assert.equal(seen.at(-1).state.version, 3);
});

test("the time a state was under way counts as waiting in line", (t) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => mock.timers.reset());
  const { s, seen, busy, pass } = setup(), a = state(), b = after(a, CHECK), c = after(b, CHECK);
  s.state({ ...a, now: 0 });
  busy(true);
  pass(3000);
  s.state({ ...b, now: 2100 }); s.state({ ...c, now: 2900 });
  pass(110); mock.timers.tick(110);
  assert.deepEqual([seen.at(-1).state.version, seen.at(-1).fresh], [3, true]);
});

test("the clock believes the quickest ping, never runs back, and starts over after a sleep", () => {
  let t = 0;
  const clock = makeClock(() => t), real = (x) => 1e6 + x;
  clock.atLeast(real(0) - 200); // a state that was 200 ms on its way
  const ping = (up, down) => { const t0 = t; t += up; const at = real(t); t += down; clock.pong(t0, at); };
  ping(300, 20);
  const early = clock.now();
  ping(25, 25);
  assert.ok(Math.abs(clock.now() - real(t)) <= 1 || clock.now() === early);
  let last = clock.now();
  for (let i = 0; i < 50; i++) { ping(10 + (i * 37) % 200, 10 + (i * 53) % 200); const n = clock.now(); assert.ok(n >= last); last = n; }
  assert.ok(Math.abs(clock.now() - real(t)) < 100);
  const slept = 60_000; // the page's own clock stood still
  for (let i = 0; i < 2; i++) { const t0 = t; t += 40; clock.pong(t0, real(t - 20) + slept); }
  assert.ok(Math.abs(clock.now() - real(t) - slept) < 5);
});
