// The value of an all in: what each player gets on average, over the boards that can still come.
// It is given only cards that lie open on the table, never a state. So it cannot know, or give away, what comes next.
import { LINES, LINES4, best, bestAny, lowOf, masks, paired, worth } from "./review-worker.js";

const MANY = 20000, TIME = 900; // boards to try when there are too many for all; milliseconds of work at most, on a slow phone
const LEFT = { bacc: worth.bacc_left, blackjack: worth.blackjack_left };
const TWO_PAIR = 2 << 20; // the lowest value of it, see best()
const DECK = [...Array(52).keys()], id = (c) => "23456789TJQKA".indexOf(c[0]) * 4 + "cdhs".indexOf(c[1]);
const rank = (c) => id(c) >> 2;

/** One hand: the function fills `out` with a number for each part on a given board. More is better, below 0 is no hand (bust). */
export function player(cards, parts, lines) {
  if (parts.includes("holdem")) { // split: the first two cards are for Hold'em, the others a hand of their own with all other parts
    const at = parts.indexOf("holdem"), two = player(cards.slice(0, 2), ["high"], lines), rest = player(cards.slice(2), parts.filter((p) => p !== "holdem"), lines);
    return (b, out, threes) => { two(b, out, threes); const [v] = out; rest(b, out, threes); out.splice(at, 0, v); out.length = parts.length; };
  }
  if (cards.length === 2 && !lines || parts[0] === "any") {
    const [c, d, h, s] = masks(cards), rate = cards.length === 2 ? best : bestAny;
    return (b, out) => { const m = [c, d, h, s]; for (const x of b) m[x & 3] |= 1 << (x >> 2); out[0] = rate(...m, 2 + b.length); };
  }
  const pairs = [], points = worth.own_points(cards.map(rank)), own = { draw: parts.includes("draw") ? best(...masks(cards), cards.length) : 0, points, few: 99 - points }, ranks = cards.map(rank), left = parts.filter((p) => LEFT[p]), rests = left.map(() => -1);
  cards.forEach((x, i) => cards.slice(i + 1).forEach((y) =>
    pairs.push([...masks([x, y]), 1 << rank(x) | 1 << rank(y), (id(x) & 3) === (id(y) & 3) ? id(x) & 3 : -1, left.map((p) => LEFT[p](cards.filter((c) => c !== x && c !== y).map(rank)))])));
  return (b, out, threes) => {
    let top = -1;
    for (const [c, d, h, s, ranks, suit, values] of pairs) {
      let v = 0;
      for (const t of threes) {
        if (suit !== t[5] && (v >= TWO_PAIR || top >= TWO_PAIR) && !paired(ranks | t[4])) continue; // a pair at most: most of them, with 24 lines to look at
        v = Math.max(v, best(c | t[0], d | t[1], h | t[2], s | t[3], 5));
      }
      if (v > top) { top = v; for (let i = 0; i < left.length; i++) rests[i] = values[i]; } else if (v === top) for (let i = 0; i < left.length; i++) if (values[i] > rests[i]) rests[i] = values[i]; // cards speak: the pair that leaves most
    }
    parts.forEach((p, k) => { out[k] = k === 0 ? top : p === "low" ? 256 - (lowOf(ranks, b.map((x) => x >> 2)) || 257) : own[p] ?? rests[left.indexOf(p)]; });
  };
}

const THREES = [];
for (let i = 0; i < 5; i++) for (let j = i + 1; j < 5; j++) for (let k = j + 1; k < 5; k++) THREES.push([i, j, k]);

/** The threes of board cards that player() plays with, `lines` on a square. They need not all be out yet. `gone`: places that dice took out. */
export const threesOf = (b, lines = null, gone = null) => (lines || THREES).filter((x) => x.every((i) => i < b.length && !gone?.has(i))).map((x) => { const m = [0, 0, 0, 0]; for (const i of x) m[b[i] & 3] |= 1 << (b[i] >> 2); m.push(m[0] | m[1] | m[2] | m[3], x.every((i) => (b[i] & 3) === (b[x[0]] & 3)) ? b[x[0]] & 3 : -2); return m; });

/** `parts`: as in wins[].half, for a pot that is not split nothing, "any" when the best five of all cards count however many somebody holds, and "line" first for the square of Tic Tac Tomaha, "line4" for that of sixteen. `dead`: open cards that cannot come any more. Cards are "Ah".
 *  `pots`: [{amount, who}], who: the hands that can win it. Without them one pot of 1, so shares from 0 to 1.
 *  `dice`, in Crayfish: {left: how many are still to be thrown, out: places on the board that are out already}. Then all their outcomes count too, 36 for two of them.
 *  Returns the average for each hand, or null once `wanted()` is false. Every board is counted when at most two cards are to come. */
export async function chances(parts, hands, board, dead, wanted = () => true, pots = [{ amount: 1, who: hands.map((_, i) => i) }], dice = null) {
  const games = parts || ["high"], start = board.map(id), out = new Set([...hands.flat(), ...board, ...dead].map(id));
  const deck = DECK.filter((c) => !out.has(c)), lines = { line: LINES, line4: LINES4 }[games[0]], need = (lines ? lines === LINES4 ? 16 : 9 : 5) - board.length, sum = hands.map(() => 0);
  const players = hands.map((h) => player(h, games, lines)), got = hands.map(() => games.map(() => 0));
  // The same open cards give the same numbers on every screen.
  let seed = [...hands.flat(), ...board, ...dead].reduce((n, c) => Math.imul(n ^ id(c) + 1, 16777619), -2128831035);
  const random = (n) => { seed = seed + 0x6d2b79f5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return Math.floor(((t ^ t >>> 14) >>> 0) / 2 ** 32 * n); };
  const swap = (a, i) => { const j = i + random(a.length - i); [a[i], a[j]] = [a[j], a[i]]; return a[i]; };
  const all = need > 2 ? null : need === 2 ? deck.flatMap((a, i) => deck.slice(i + 1).map((b) => [a, b])) : need ? deck.map((c) => [c]) : [[]];
  let throws = [new Set(dice?.out)]; // which places are out, for every way the dice can fall
  for (let i = 0; i < (dice?.left || 0); i++) throws = throws.flatMap((o) => [0, 1, 2, 3, 4, 5].map((k) => (k < 5 ? new Set([...o, k]) : o)));
  let n = 0, used = 0, t = performance.now();
  for (const many = all ? all.length * throws.length : MANY; n < many && used < TIME;) {
    const b = start.concat(all ? swap(all, Math.floor(n / throws.length)) : Array.from({ length: need }, (_, i) => swap(deck, i)));
    const gone = throws.length > 1 && !all ? throws[random(throws.length)] : throws[n % throws.length];
    const threes = (lines || hands[0].length > 2 && games[0] !== "any") && threesOf(b, lines, gone);
    players.forEach((play, i) => play(b, got[i], threes));
    for (const { amount, who } of pots) {
      let first = 1; // what nobody has a hand for goes to the first part
      for (let k = games.length - 1; k >= 0; k--) {
        let top = -1, same = 0;
        for (const i of who) if (got[i][k] > top) { top = got[i][k]; same = 1; } else if (got[i][k] === top) same++;
        if (top < 0) { first++; continue; }
        for (const i of who) if (got[i][k] === top) sum[i] += amount * (k ? 1 : first) / games.length / same;
      }
    }
    n++;
    const d = performance.now() - t;
    if (d > 5) { used += d; await new Promise((f) => setTimeout(f)); if (!wanted()) return null; t = performance.now(); } // never holds up a frame
  }
  return sum.map((x) => x / n);
}

/** The cards that somebody drew face up, refused or kept, also by who has folded since: everybody saw them, and they are out of the deck until it is shuffled again. */
export function refused(log) {
  let open = null, out = [];
  for (const e of log) {
    if (e.type === "draw_open") open = e.card.card;
    else if (e.type === "draw_keep") out.push(open); else if (e.type === "reshuffle") out = [];
  }
  return out;
}
