// Hand strength and all-in equity for the reviewer. Runs as a worker, and is also imported by review.js.
// Every equity here is exact: all boards that can still come are counted.
const RANKS = "23456789TJQKA", SUITS = "cdhs";
const POP = new Uint8Array(8192), TOP = new Uint8Array(8192), TOP5 = new Int32Array(8192), STRAIGHT = new Uint8Array(8192);
for (let m = 1; m < 8192; m++) {
  POP[m] = POP[m >> 1] + (m & 1);
  TOP[m] = 31 - Math.clz32(m);
  for (let r = 12, n = 0; r >= 0 && n < 5; r--) if (m >> r & 1) TOP5[m] |= r << 4 * (4 - n++);
  for (let r = 12; r >= 4 && !STRAIGHT[m]; r--) if ((m >> r - 4 & 31) === 31) STRAIGHT[m] = r;
  if (!STRAIGHT[m] && (m & 0x100f) === 0x100f) STRAIGHT[m] = 3; // ace to five
}
/** Can five cards with these ranks be two pair or more? Flushes aside. */
export const paired = (ranks) => POP[ranks] < 4 || STRAIGHT[ranks] > 0;
const kind = (k, a = 0, b = 0, rest = 0) => k << 20 | a << 16 | b << 12 | rest;

/** Best five of 5 to 7 cards, given one 13-bit mask per suit. A higher number is a better hand; equal is a tie. */
export function best(c, d, h, s, n) {
  const all = c | d | h | s, extra = n - POP[all];
  if (POP[all] >= 5) {
    const f = POP[c] > 4 ? c : POP[d] > 4 ? d : POP[h] > 4 ? h : POP[s] > 4 ? s : 0;
    if (f) return STRAIGHT[f] ? kind(8, STRAIGHT[f]) : kind(5) | TOP5[f];
    if (STRAIGHT[all]) return kind(4, STRAIGHT[all]);
  }
  if (!extra) return TOP5[all];
  const even = all ^ c ^ d ^ h ^ s; // ranks held twice or four times
  if (extra === 1) return kind(1, TOP[even]) | TOP5[all ^ even] >> 8 << 4;
  const three = (c & d | h & s) & (c & h | d & s); // ranks held three or four times
  if (extra === 2 && three) return kind(3, TOP[three]) | TOP5[all ^ three] >> 12 << 8;
  const four = c & d & h & s;
  if (four) return kind(7, TOP[four], TOP[all ^ four]);
  if (three) {
    const t = TOP[three];
    return kind(6, t, TOP[(even | three) ^ 1 << t]);
  }
  const hi = TOP[even], lo = TOP[even ^ 1 << hi];
  return kind(2, hi, lo, TOP[all ^ 1 << hi ^ 1 << lo] << 8);
}

/** The same for any number of cards. With more than seven a flush and four of a kind can both be there. */
export function bestAny(c, d, h, s) {
  const all = c | d | h | s, suits = [c, d, h, s].filter((x) => POP[x] > 4), run = Math.max(0, ...suits.map((x) => STRAIGHT[x]));
  if (run) return kind(8, run);
  const four = c & d & h & s, three = (c & d | h & s) & (c & h | d & s) | c & d & (h | s) | h & s & (c | d), two = c & d | c & h | c & s | d & h | d & s | h & s;
  if (four) { const t = TOP[four]; return kind(7, t, TOP[all ^ 1 << t]); }
  const t = TOP[three], more = three && two ^ 1 << t;
  if (more) return kind(6, t, TOP[more]);
  if (suits.length) return kind(5) | Math.max(...suits.map((x) => TOP5[x]));
  if (STRAIGHT[all]) return kind(4, STRAIGHT[all]);
  if (three) return kind(3, t) | TOP5[all ^ 1 << t] >> 12 << 8;
  const hi = TOP[two], rest = two ^ 1 << hi;
  if (two && rest) return kind(2, hi, TOP[rest], TOP[all ^ 1 << hi ^ 1 << TOP[rest]] << 8);
  return two ? kind(1, hi) | TOP5[all ^ 1 << hi] >> 8 << 4 : TOP5[all];
}

const LOW = (r) => (r === 12 ? 1 : r < 7 ? 2 << r : 0), pairsOf = (xs) => xs.flatMap((a, i) => xs.slice(i + 1).map((b) => a | b));
/** The best low, eight or better, with exactly two of your ranks and three of the board: ace 1, two 2, three 4, up to eight 128. The highest card counts first, so the smaller number is the better low. 0: none. */
export function lowOf(hole, board) {
  const low = (ranks) => [...new Set(ranks.map(LOW))].filter(Boolean), b = low(board), twos = pairsOf(low(hole)), threes = b.flatMap((x, i) => pairsOf(b.slice(i + 1)).map((y) => x | y));
  let best = 0;
  for (const t of threes) for (const p of twos) if (!(t & p) && (!best || (t | p) < best)) best = t | p;
  return best;
}
/** "8-6-4-2-A", as the server says it. */
export const lowWords = (n) => [7, 6, 5, 4, 3, 2, 1, 0].filter((i) => n >> i & 1).map((i) => (i ? i + 1 : "A")).join("-");
const id = (card) => RANKS.indexOf(card[0]) * 4 + SUITS.indexOf(card[1]);
export function masks(cards) {
  const m = [0, 0, 0, 0];
  for (const c of cards) m[SUITS.indexOf(c[1])] |= 1 << RANKS.indexOf(c[0]);
  return m;
}
export const value = (cards) => best(...masks(cards), cards.length);

/** Omaha: exactly two from the hand and three from the board. */
export function omahaValue(hole, board) {
  let top = 0;
  for (let a = 0; a < hole.length; a++) for (let b = a + 1; b < hole.length; b++)
    for (let i = 0; i < board.length; i++) for (let j = i + 1; j < board.length; j++) for (let k = j + 1; k < board.length; k++)
      top = Math.max(top, value([hole[a], hole[b], board[i], board[j], board[k]]));
  return top;
}

/** Tic Tac Tomaha: the lines of the square, as places in dealing order (poker/hands.py). Two from the hand and one whole line, or -1. */
export const LINES = [[0, 4, 1], [5, 8, 6], [2, 7, 3], [0, 5, 2], [4, 8, 7], [1, 6, 3], [0, 8, 3], [1, 8, 2]];
/** Tic Tac Tesseract: the same on sixteen, any three neighbours. The page's one list of them: table.js and review.js take it from here. FOUR: column and row of each card. */
export const FOUR = [[0, 0], [3, 0], [0, 3], [3, 3], [1, 0], [2, 0], [0, 1], [3, 1], [0, 2], [3, 2], [1, 3], [2, 3], [1, 1], [2, 1], [1, 2], [2, 2]];
export const LINES4 = [[1, 0], [0, 1], [1, 1], [-1, 1]].flatMap(([dx, dy]) => FOUR.map(([x, y]) => [0, 1, 2].map((i) => FOUR.findIndex(([a, b]) => a === x + i * dx && b === y + i * dy))).filter((l) => !l.includes(-1)));
export const lineValue = (hole, board, lines = LINES) => Math.max(-1, ...lines.filter((l) => l.every((i) => i < board.length)).map((l) => omahaValue(hole, l.map((i) => board[i]))));

const ONE = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "jack", "queen", "king", "ace"];
const many = (r) => ONE[r] === "six" ? "sixes" : ONE[r] + "s";
const cap = (t) => t[0].toUpperCase() + t.slice(1);
const lead = (r) => cap(ONE[r]);

export function words(v) {
  const a = v >> 16 & 15, b = v >> 12 & 15;
  return [`${lead(a)} high`, `Pair of ${many(a)}`, `${cap(many(a))} and ${many(b)}`, `Three ${many(a)}`, `${lead(a)} high straight`,
    `${lead(a)} high flush`, `${cap(many(a))} full of ${many(b)}`, `Four ${many(a)}`, a === 12 ? "Royal flush" : `${lead(a)} high straight flush`][v >> 20];
}

/** What a hand is called, on any street. `lines`: the board is a square, and these are its lines. `any`: cards by number, the best five of all. `two`: Hold'em with more cards than two until some go, as three always are. */
export function strength(hole, board, lines, any = false, two = false) {
  if (any && board.length) return words(bestAny(...masks([...hole, ...board])));
  if (lines && board.length) { const v = lineValue(hole, board, lines); return v < 0 ? "No line yet" : words(v); }
  if (board.length >= 3 && (hole.length === 3 || two && hole.length > 3)) return words(Math.max(...hole.flatMap((a, i) => hole.slice(i + 1).map((b) => value([a, b, ...board])))));
  if (board.length >= 3) return words(hole.length > 2 ? omahaValue(hole, board) : value([...hole, ...board]));
  const r = hole.map((c) => RANKS.indexOf(c[0])).sort((x, y) => y - x);
  const suits = Object.values(Object.groupBy(hole, (c) => c[1])).filter((g) => g.length > 1).length;
  if (hole.length === 2) return r[0] === r[1] ? `Pair of ${many(r[0])}` : `${lead(r[0])} ${ONE[r[1]]}${suits ? " suited" : ""}`;
  const pairs = [...new Set(r.filter((x, i) => r.indexOf(x) !== i))];
  return (pairs.length ? pairs.map((x, i) => `${i ? "and " : "Pair of "}${many(x)}`).join(" ").replace(/^Pair of (\w+) and/, (_, w) => `${cap(w)} and`) : `${lead(r[0])} high`)
    + (suits === 2 ? ", double suited" : suits ? ", suited" : "");
}

const bacc = (ranks) => ranks.reduce((sum, r) => sum + (r < 8 ? r + 2 : r === 12 ? 1 : 0), 0) % 10;
const points = (ranks) => ranks.reduce((sum, r) => sum + (r < 9 ? r + 2 : r === 12 ? 1 : 0), 0);
export const worth = {
  bacc_left: bacc,
  own_points: points,
  blackjack_left(ranks) { // -1 is bust
    const sum = ranks.reduce((n, r) => n + (r === 12 ? 1 : Math.min(10, r + 2)), 0), total = ranks.includes(12) && sum < 12 ? sum + 10 : sum;
    return total > 21 ? -1 : total;
  },
};
/** The other parts of a split pot (poker/hands.py), by the name of the hand type in a file: your own cards without the board, the first two with it, or what the best Omaha hand leaves over. If several pairs
 *  make that hand, the best rest. */
export function sideHand(type, hole, board) {
  const lines = type.includes("line4") ? LINES4 : type.includes("line") ? LINES : null;
  if (type === "omaha_low8") { const n = board.length < 3 ? 0 : lowOf(...[hole, board].map((L) => L.map((c) => RANKS.indexOf(c[0])))); return n ? lowWords(n) : board.length < 3 ? "" : "No low"; }
  if (type.startsWith("holdem_two")) return strength(hole.slice(0, 2), board, lines);
  if (type.endsWith("_rest")) hole = hole.slice(2);
  if (type.startsWith("own_") && !/points|few/.test(type)) return words(value(hole));
  if (/points|few/.test(type)) { const n = points(hole.map((c) => RANKS.indexOf(c[0]))); return `${n} point${n === 1 ? "" : "s"}`; }
  if (board.length < 3) return "";
  let top = -1, rest = -1;
  for (let a = 0; a < hole.length; a++) for (let b = a + 1; b < hole.length; b++) {
    const two = [hole[a], hole[b]], v = lines ? lineValue(two, board, lines) : omahaValue(two, board), left = worth[type.includes("bacc") ? "bacc_left" : "blackjack_left"](hole.filter((_, i) => i !== a && i !== b).map((c) => RANKS.indexOf(c[0])));
    if (v > top) [top, rest] = [v, left]; else if (v === top) rest = Math.max(rest, left);
  }
  if (top < 0) return ""; // no line yet
  return rest < 0 ? "Bust" : String(rest);
}

/** Hold'em. Yields now and then so a page without workers can spread the work; returns {win, tie, share} for hands[0]. */
export function* equity(hands, board) {
  const held = hands.map(masks), start = masks(board), used = new Set([...hands.flat(), ...board].map(id));
  const deck = [...Array(52).keys()].filter((c) => !used.has(c)), n = held.length;
  const rate = hands.every((x) => x.length === 2) ? (c, d, h, s) => best(c, d, h, s, 7) : bestAny;
  let total = 0, wins = 0, ties = 0, share = 0;
  const bit = deck.map((c) => 1 << (c >> 2)), suit = deck.map((c) => c & 3);
  const count = (c, d, h, s) => {
    const m = held[0], mine = rate(c | m[0], d | m[1], h | m[2], s | m[3]);
    let same = 1;
    total++;
    for (let i = 1; i < n; i++) {
      const o = held[i], v = rate(c | o[0], d | o[1], h | o[2], s | o[3]);
      if (v > mine) return;
      if (v === mine) same++;
    }
    if (same > 1) ties++; else wins++;
    share += 1 / same;
  };
  const deal = (from, left, c, d, h, s) => {
    if (!left) return count(c, d, h, s);
    for (let i = from; i <= deck.length - left; i++) {
      const b = bit[i], u = suit[i];
      deal(i + 1, left - 1, u === 0 ? c | b : c, u === 1 ? d | b : d, u === 2 ? h | b : h, u === 3 ? s | b : s);
    }
  };
  const left = 5 - board.length;
  if (left < 3) deal(0, left, ...start);
  else for (let i = 0; i < deck.length; i++) for (let j = i + 1; j < deck.length; j++) {
    const m = [...start];
    m[suit[i]] |= bit[i];
    m[suit[j]] |= bit[j];
    deal(j + 1, left - 2, ...m);
    yield;
  }
  return { win: wins / total, tie: ties / total, share: share / total };
}

export function finish(run) {
  for (;;) { const { done, value } = run.next(); if (done) return value; }
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope)
  onmessage = ({ data: { key, hands, boards } }) => boards.forEach((b, i) => postMessage({ key, i, ...finish(equity(hands, b)) }));
