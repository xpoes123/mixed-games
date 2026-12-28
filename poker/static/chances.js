// The value of an all in: what each player gets on average, over the boards that can still come.
// It is given only cards that lie open on the table, never a state. So it cannot know, or give away, what comes next.
import { LINES, LINES4, best, masks, paired, worth } from "./review-worker.js";

const MANY = 20000, TIME = 900; // boards to try when there are too many for all; milliseconds of work at most, on a slow phone
const LEFT = { bacc: worth.bacc_left, blackjack: worth.blackjack_left };
const TWO_PAIR = 2 << 20; // the lowest value of it, see best()
const DECK = [...Array(52).keys()], id = (c) => "23456789TJQKA".indexOf(c[0]) * 4 + "cdhs".indexOf(c[1]);
const rank = (c) => id(c) >> 2;

/** One hand: the function fills `out` with a number for each part on a given board. More is better, below 0 is no hand (bust). */
function player(cards, parts) {
  const cut = parts.includes("holdem") ? 2 : cards.length === 7 ? 3 : 0;
  if (cut) { // split: the first cards are for Hold'em, baccarat or blackjack, the others for Omaha or a hand of their own
    const one = cards.slice(0, cut), rest = cards.slice(cut), fixed = (v) => (b, out) => { out[0] = v; };
    const plays = parts.map((p) => (p === "holdem" ? player(one, ["high"]) : p === "omaha" ? player(rest, ["omaha"]) : fixed(p === "draw" ? best(...masks(rest), 5) : LEFT[p](one.map(rank)))));
    return (b, out, threes) => { const v = plays.map((play) => { play(b, out, threes); return out[0]; }); v.forEach((x, k) => { out[k] = x; }); };
  }
  if (cards.length === 2) {
    const [c, d, h, s] = masks(cards);
    return (b, out) => { const m = [c, d, h, s]; for (const x of b) m[x & 3] |= 1 << (x >> 2); out[0] = best(...m, 7); };
  }
  const pairs = [], own = parts.includes("draw") ? best(...masks(cards), 5) : parts.includes("points") ? worth.own_points(cards.map(rank)) : 0, left = parts.findIndex((p) => LEFT[p]);
  cards.forEach((x, i) => cards.slice(i + 1).forEach((y) =>
    pairs.push([...masks([x, y]), 1 << rank(x) | 1 << rank(y), (id(x) & 3) === (id(y) & 3) ? id(x) & 3 : -1, left < 0 ? 0 : LEFT[parts[left]](cards.filter((c) => c !== x && c !== y).map(rank))])));
  return (b, out, threes) => {
    let top = -1, rest = -1;
    for (const [c, d, h, s, ranks, suit, value] of pairs) {
      let v = 0;
      for (const t of threes) {
        if (suit !== t[5] && (v >= TWO_PAIR || top >= TWO_PAIR) && !paired(ranks | t[4])) continue; // a pair at most: most of them, with 24 lines to look at
        v = Math.max(v, best(c | t[0], d | t[1], h | t[2], s | t[3], 5));
      }
      if (v > top) { top = v; rest = value; } else if (v === top && value > rest) rest = value; // cards speak: the pair that leaves most
    }
    parts.forEach((p, k) => { out[k] = k === 0 ? top : p === "draw" || p === "points" ? own : rest; });
  };
}

const THREES = [];
for (let i = 0; i < 5; i++) for (let j = i + 1; j < 5; j++) for (let k = j + 1; k < 5; k++) THREES.push([i, j, k]);

/** `parts`: as in wins[].half, for a pot that is not split nothing, and "line" first for the square of Tic Tac Tomaha, "line4" for that of sixteen. `dead`: open cards that cannot come any more. Cards are "Ah".
 *  `pots`: [{amount, who}], who: the hands that can win it. Without them one pot of 1, so shares from 0 to 1.
 *  Returns the average for each hand, or null once `wanted()` is false. Every board is counted when at most two cards are to come. */
export async function chances(parts, hands, board, dead, wanted = () => true, pots = [{ amount: 1, who: hands.map((_, i) => i) }]) {
  const games = parts || ["high"], start = board.map(id), out = new Set([...hands.flat(), ...board, ...dead].map(id));
  const deck = DECK.filter((c) => !out.has(c)), lines = { line: LINES, line4: LINES4 }[games[0]], need = (lines ? lines === LINES4 ? 16 : 9 : 5) - board.length, sum = hands.map(() => 0);
  const players = hands.map((h) => player(h, games)), got = hands.map(() => games.map(() => 0));
  // The same open cards give the same numbers on every screen.
  let seed = [...hands.flat(), ...board, ...dead].reduce((n, c) => Math.imul(n ^ id(c) + 1, 16777619), -2128831035);
  const random = (n) => { seed = seed + 0x6d2b79f5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return Math.floor(((t ^ t >>> 14) >>> 0) / 2 ** 32 * n); };
  const swap = (a, i) => { const j = i + random(a.length - i); [a[i], a[j]] = [a[j], a[i]]; return a[i]; };
  const all = need > 2 ? null : need === 2 ? deck.flatMap((a, i) => deck.slice(i + 1).map((b) => [a, b])) : need ? deck.map((c) => [c]) : [[]];
  let n = 0, used = 0, t = performance.now();
  for (const many = all ? all.length : MANY; n < many && used < TIME;) {
    const b = start.concat(all ? swap(all, n) : Array.from({ length: need }, (_, i) => swap(deck, i)));
    const threes = hands[0].length > 2 && (lines || THREES).map((x) => { const m = [0, 0, 0, 0]; for (const i of x) m[b[i] & 3] |= 1 << (b[i] >> 2); m.push(m[0] | m[1] | m[2] | m[3], x.every((i) => (b[i] & 3) === (b[x[0]] & 3)) ? b[x[0]] & 3 : -2); return m; });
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

/** The cards that somebody drew face up and refused: everybody saw them, and they are out of the deck until it is shuffled again. */
export function refused(log) {
  let open = null, out = [];
  for (const e of log) {
    if (e.type === "draw_open") open = e.card.card;
    else if (e.type === "draw_keep") { if (!e.keep) out.push(open); } else if (e.type === "reshuffle") out = [];
  }
  return out;
}
