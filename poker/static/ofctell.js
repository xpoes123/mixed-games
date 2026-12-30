// The end of a hand of open-face Chinese, one thing after another: what is lit, what each row has brought so far, and how the points stand. ofc.js draws it.
// No DOM in here: tests/test_ofc.py and tools/check_openface.py run it in node and add everything up a second time.
import { chain } from "./ofcscore.js";

// Seconds that each thing stands before the next. show_time in poker/ofc.py adds up the same ones, so change both.
export const PACE = { open: .3, hidden: .9, why: 1.1, foul: .4, meet: .35, meet3: .45, row: .45, tie: .2, extra: .5, scoop: .6, land: .7, worth: .7, chips: .6, most: 7 };
const ALL = [0, 1, 2];

/** The rows that no card can save any more: two of them, or all three when only together they cannot be. */
export function broken(rows) {
  if (chain(rows)) return [];
  return [[1, 2], [0, 1]].find((L) => !chain(rows.map((r, i) => (L.includes(i) ? r : [])))) || ALL;
}
const sum = (L) => L.reduce((a, b) => a + b, 0);
/** What this seat gets out of all its pairs. `of(pair, side)`: what one of them brings to its first seat, for side 1. */
const all = (h, seat, of) => sum(h.pairs.map((x) => (x.a === seat ? of(x) : x.b === seat ? -of(x) : 0)));
const own = (h, seat, row) => h.players.find((p) => p.seat === seat).result.rows[row].royalty;
/** For a row: the points for winning it, and the royalties in it less those of the others. */
export const rowWon = (h, seat, row) => all(h, seat, (x) => x.rows[row]);
export const rowExtra = (h, seat, row) => all(h, seat, (x) => own(h, x.a, row) - own(h, x.b, row));
export const scooped = (h, seat) => all(h, seat, (x) => x.scoop);

/** The steps. Each says everything there is to see: `rows`: how far each row is told, 1 the names, 2 who won it, 3 its royalties, 4 it is over. `focus`: {seat: rows} that are lit while the rest is dim, null for no difference.
 *  `gold`: {seat: rows} that bring something extra. `total`: {seat: points so far}, null before the first. */
export function story(h) {
  const seats = h.players.map((p) => p.seat), foul = h.players.filter((p) => p.result.foul).map((p) => p.seat), sure = seats.filter((s) => !foul.includes(s));
  const total = Object.fromEntries(seats.map((s) => [s, 0])), each = (of) => Object.fromEntries(seats.map((s) => [s, of(s)]).filter(([, L]) => L.length)), out = [];
  let now = { at: "before", row: null, open: false, foul: false, wrong: {}, rows: [0, 0, 0], focus: null, gold: {}, total: null, land: false, chips: false };
  const step = (at, s, more) => out.push(now = { ...now, at, s, gold: {}, focus: null, row: null, ...more });
  const add = (of) => { for (const s of seats) total[s] += of(s); return { total: { ...total } }; };
  const upTo = (row, n) => ALL.map((r) => (r < row ? 4 : r === row ? n : 0));
  const before = now;
  step("open", h.players.some((p) => p.fantasy) ? PACE.hidden : PACE.open, { open: true });
  if (foul.length) {
    const wrong = Object.fromEntries(h.players.filter((p) => p.result.foul).map((p) => [p.seat, broken(p.rows.map((r) => r.map((f) => f.card)))]));
    step("why", PACE.why, { wrong, focus: wrong });
    step("foul", PACE.foul, { foul: true, wrong: {} });
  }
  if (sure.length) for (const row of ALL) {
    const won = Object.fromEntries(seats.map((s) => [s, rowWon(h, s, row)])), extra = Object.fromEntries(seats.map((s) => [s, rowExtra(h, s, row)])), even = !seats.some((s) => won[s]);
    if (sure.length > 1) step("meet", seats.length > 2 ? PACE.meet3 : PACE.meet, { row, rows: upTo(row, 1), focus: each((s) => (sure.includes(s) ? [row] : [])), total: { ...total } });
    step("row", even ? PACE.tie : PACE.row, { row, rows: upTo(row, 2), focus: each((s) => (sure.includes(s) && won[s] >= 0 ? [row] : [])), ...add((s) => won[s]) });
    if (seats.some((s) => extra[s])) {
      const has = each((s) => (own(h, s, row) ? [row] : []));
      step("extra", PACE.extra, { row, rows: upTo(row, 3), focus: { ...now.focus, ...has }, gold: has, ...add((s) => extra[s]) });
    }
  }
  const done = [4, 4, 4];
  if (h.pairs.some((x) => x.scoop)) step("scoop", PACE.scoop, { rows: done, focus: each((s) => (scooped(h, s) > 0 ? ALL : [])), ...add((s) => scooped(h, s)) });
  const land = h.players.filter((p) => p.result.next);
  if (land.length) {
    const why = Object.fromEntries(land.map((p) => [p.seat, [p.fantasy && chain(p.rows.map((r) => r.map((f) => f.card)))[0][0] !== 3 ? 2 : 0]])); // who is there already may stay for what is in the back
    step("land", PACE.land, { rows: done, focus: why, gold: why, land: true });
  }
  if (h.players.some((p) => p.result.points)) step("worth", PACE.worth, { rows: done, total: { ...total } });
  step("chips", PACE.chips, { rows: done, total: { ...total }, chips: true, land: true });
  const long = sum(out.map((x) => x.s)), k = Math.min(1, PACE.most / long);
  for (const x of out) x.s *= k;
  return { before, steps: out };
}
/** How a hand stays once it is told, and how it was from the start for who comes later. */
export const TOLD = { at: "end", row: null, open: true, foul: true, wrong: {}, rows: [4, 4, 4], focus: null, gold: {}, total: null, land: true, chips: true };
