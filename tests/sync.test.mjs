// node --test tests/sync.test.mjs
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { guess, makeClock, makeSync, untold } from "../poker/static/sync.js";

const plain = (x) => JSON.parse(JSON.stringify(x)); // a line without side bets has `side: undefined`, which is no difference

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

test("teams: what you do is drawn for your partner too, as the server writes it", () => {
  const s = state(), [me, x] = s.hand.players;
  s.hand.players = [{ ...me, person: "me", partner: 2 }, x, { ...me, seat: 2, person: "m", stack: 60, partner: 0 }]; s.people.push({ id: "m", seat: 2, stack: 60 });
  const g = guess(s, { action: "call" }), f = guess(s, { action: "fold" });
  assert.deepEqual([g.hand.pot, g.people.map((p) => p.stack), g.hand.players.map((p) => p.bet)], [45, [90, 90, 50], [10, 10, 10]]);
  assert.deepEqual(g.hand.log.slice(-2), [CALL, { type: "join", seat: 2, amount: 10 }]);
  assert.deepEqual(f.hand.log.slice(-2), [FOLD, { ...FOLD, seat: 2 }]);
  assert.deepEqual([f.hand.pot, f.hand.players.map((p) => p.folded)], [25, [true, false, true]]);
  assert.deepEqual(guess(s, { action: "raise", amount: 60 }).hand.players.map((p) => p.all_in), [true, false, true]); // the shorter one has no more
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

// ---------- beside the table: how a hand ended is told once the table has told it ----------

/** All in for 100 against 90, and you lost the part that was called. `more` is laid over the state after the end. */
function ended(more = {}) {
  const extra = (s, at) => ({ ...s, now: at, table: { status: "playing" }, ledger: [{ person: "me", bought_in: 100, stack: 100, net: 0 }, { person: "x", bought_in: 100, stack: 100, net: 0 }],
    rebuys: [], log: [], history: [], choosing: null, shown: {}, rabbit: null, next_hand_at: null });
  const a = extra(state({ legal: null }), 1000), z = extra(state({ version: 2, turn: 4, legal: null, done: true, log: [...a.hand.log, CALL, { type: "win", seat: 1, amount: 180 }] }), 2000);
  a.hand.wins = [];
  a.people[0].stack = 0;
  for (const s of [a, z]) s.hand.players.forEach((p, i) => { p.person = ["me", "x"][i]; });
  z.hand.wins = [{ pot: 0, seat: 1, amount: 180 }];
  z.hand.players[0].stack = z.people[0].stack = 10;
  z.hand.players[1].stack = z.people[1].stack = 180;
  z.ledger = [{ person: "me", bought_in: 100, stack: 10, net: -90 }, { person: "x", bought_in: 100, stack: 180, net: 80 }];
  return [a, { ...z, rebuys: [{ person: "x", amount: 5 }], log: [{ at: 2000, text: "rolled" }], history: [{ hand: "a" }], choosing: { yours: true }, ...more }];
}

test("payments of a side game are kept back too, also from those who were not in the hand", () => {
  const { s, busy, pass } = setup(), [a, z] = ended({}), line = (stack) => ({ person: "gone", bought_in: 100, stack, net: stack - 100 });
  a.ledger.push(line(100)); z.ledger.push(line(40)); z.pays = [{ person: "gone", moves: [] }];
  s.state(a); busy(true); s.state(z);
  assert.deepEqual(plain(s.told().ledger), a.ledger);
  busy(false); pass(200); s.idle();
  assert.equal(s.told(), z);
});

test("the rake of a hand tells that it is over, so its line waits too", () => {
  for (const before of [[], [{ person: "rake", bought_in: 0, stack: 7, net: 7 }]]) {
    const { s, busy, pass } = setup(), [a, z] = ended({});
    a.ledger.push(...before); z.ledger.push({ person: "rake", bought_in: 0, stack: 17, net: 17 }); z.hand.rake = 10;
    s.state(a); busy(true); s.state(z);
    assert.deepEqual(plain(s.told().ledger), a.ledger);
    assert.equal(s.told().hand.rake, 0);
    busy(false); pass(200); s.idle();
    assert.equal(s.told(), z);
  }
});

test("the end is kept back while the table tells it, and nothing else is", () => {
  const { s, busy, pass } = setup(), [a, z] = ended({ chat: 7 }), copy = structuredClone(z);
  s.state(a);
  assert.equal(s.told(), a);
  busy(true);
  s.state(z);
  const t = s.told();
  assert.deepEqual(t.people.map((p) => p.stack), [0, 0]);
  assert.deepEqual(plain(t.ledger), a.ledger);
  assert.deepEqual([t.rebuys, t.log, t.history, t.choosing, t.hand.done, t.hand.wins, t.chat], [[], [], [], null, false, [], 7]);
  assert.equal(s.told(), t); // the same object: nothing to draw again
  assert.deepEqual(z, copy);
  busy(false); pass(200); s.idle();
  assert.equal(s.told(), z);
  busy(true); // a rabbit hunt keeps the table busy again: what was told stays told
  s.state({ ...z, version: 3 });
  assert.equal(s.told().people[1].stack, 180);
});

test("nobody is left with old numbers", () => {
  const [a, z] = ended();
  { // the first state after a reload
    const { s, busy } = setup(); busy(true); s.state(z); assert.equal(s.told(), z);
  }
  { // a table that is not told but drawn: hidden, or back after a break
    const { s } = setup(); s.state(a); s.state(z); assert.equal(s.told(), z);
  }
  { // a table that got stuck
    const { s, busy, pass } = setup(); s.state(a); busy(true); s.state(z); pass(59_000); assert.notEqual(s.told(), z); pass(2000); assert.equal(s.told(), z);
  }
  { // the next hand comes before the end is told
    const { s, busy, pass } = setup(), next = { ...z, version: 3, now: 3000, hand: { ...a.hand, hand: "b" }, legal: { call: 5 } };
    s.state(a); busy(true); s.state(z); s.state(next);
    assert.deepEqual([s.told().people[1].stack, s.told().legal.call], [0, 5]);
    busy(false); pass(200); s.idle(); pass(200); s.idle(); assert.equal(s.told(), next); s.stop();
  }
});

test("a table that waits because somebody is broke does not say so early", () => {
  const [a, z] = ended({ table: { status: "waiting" } });
  assert.equal(untold(z, a, z.hand).table.status, "playing");
});

test("a roll is not told early, whether it ends the hand or not", () => {
  const [a, z] = ended(), roll = { seat: 0, call: 40, roll: 71, picked: "call" };
  a.people[0].stack = 100;
  const { s, busy, pass } = setup(), r = { ...z, version: 2, history: [], hand: { ...z.hand, done: false, wins: [], roll } }, end = { ...z, version: 3, hand: { ...z.hand, turn: 5, roll } };
  s.state(a); busy(true); s.state(r);
  assert.deepEqual([s.told().people[0].stack, s.told().log], [100, []]);
  s.state(end);
  assert.deepEqual([s.told().people[0].stack, plain(s.told().ledger)], [100, a.ledger]);
  busy(false); pass(200); s.idle(); pass(200); s.idle();
  assert.equal(s.told(), end);
  s.stop();
});

test("the end of a round with a bank is not told beside the table before the table has shown it", () => {
  const { s, busy } = setup(), a = state({ legal: null });
  const round = (phase, turn) => ({ hand: "r", turn, phase, won: null, log: [], players: [{ seat: 0, person: "me" }, { seat: 1, person: "x" }] });
  const at = (version, phase, stack, more = {}) => ({ ...a, version, hand: null, turn_id: null, house: round(phase, version), house_past: [], choosing: null, table: { status: "playing" }, log: [], history: [],
    people: [{ id: "me", seat: 0, stack, sitting_out: false }, { id: "x", seat: 1, stack: 90, sitting_out: false }], ledger: [{ person: "me", bought_in: 100, stack, net: stack - 100 }], now: version, ...more });
  s.state(at(1, "play", 80));
  busy(true);
  s.state(at(2, "done", 120, { house_past: [{ hand: "r" }], log: [{ at: 2, text: "the bank loses 20" }], chat: 5 }));
  const early = s.told();
  assert.deepEqual([early.people[0].stack, early.ledger[0].stack, early.house_past.length, early.log.length, early.chat], [80, 80, 0, 0, 5]);
  assert.equal(early.house.phase, "play");
  busy(false);
  s.idle();
  assert.equal(s.told().people[0].stack, 120);
  assert.equal(s.told().house.phase, "done");
});

test("while a change of game is read, what others do waits, and is shown after it, not jumped over", () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const { s, seen, pass } = setup(), a = state();
  let until = 0, t = 0;
  const go = (ms) => { t += ms; pass(ms); mock.timers.tick(ms); };
  s.table.holds = () => Math.max(0, until - t);
  s.state(a);
  until = 2600;
  go(2000);
  s.state(after(a, FOLD));
  go(500);
  assert.equal(seen.length, 1);
  go(200);
  assert.equal(seen.length, 2);
  assert.equal(seen[1].fresh, false);
  mock.timers.reset();
});

test("a table that never stops holding does not stop the game", () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const { s, seen, pass } = setup(), a = state();
  s.table.holds = () => 2600;
  s.state(a);
  s.state(after(a, FOLD));
  for (let i = 0; i < 50; i++) { pass(100); mock.timers.tick(100); }
  assert.equal(seen.length, 2);
  mock.timers.reset();
});
