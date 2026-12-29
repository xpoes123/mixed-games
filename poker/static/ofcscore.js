// What rows of open-face Chinese are worth, as in poker/ofc.py, for the words beside your rows and the warning before a foul. The server decides.
// No DOM in here: tests/test_ofc.py runs it in node against that file.
export const ROOM = [3, 5, 5]; // front, middle, back
export const isJoker = (code) => code[0] === "X";
const RANKS = "..23456789TJQKA";
const ONE = ["", "", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Jack", "Queen", "King", "Ace"], many = (r) => ONE[r] + (r === 6 ? "es" : "s");

/** A value is a list: the kind of hand, 0 to 8, then the ranks that decide. A shorter one that is the same so far is less. */
export function less(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] < b[i];
  return a.length < b.length;
}
function worth(ranks, flush) { // high to low
  const n = new Map();
  for (const r of ranks) n.set(r, (n.get(r) || 0) + 1);
  const groups = [...n].sort((a, b) => b[1] - a[1] || b[0] - a[0]), [c1, c2] = groups.map((g) => g[1]), order = groups.map((g) => g[0]);
  if (ranks.length === 3) return [c1 === 3 ? 3 : c1 === 2 ? 1 : 0, ...order];
  if (order.length === 5) {
    const top = ranks[0] - ranks[4] === 4 ? ranks[0] : ranks.join() === "14,5,4,3,2" ? 5 : 0;
    return top ? [flush ? 8 : 4, top] : [flush ? 5 : 0, ...order];
  }
  return [c1 === 4 ? 7 : c1 === 3 ? (c2 === 2 ? 6 : 3) : c2 === 2 ? 2 : 1, ...order];
}
const known = new Map();
/** Everything these cards can be with so many jokers or cards still to come, best first. */
function ways(ranks, suited, wild) {
  const key = [ranks, suited, wild].join();
  if (known.has(key)) return known.get(key);
  const out = new Map(), size = ranks.length + wild;
  (function add(more, from) {
    if (more.length < wild) { for (let r = from; r > 1; r--) add([...more, r], r); return; }
    const full = [...ranks, ...more].sort((a, b) => b - a);
    if (more.some((r) => full.filter((x) => x === r).length > 4)) return;
    for (const flush of size === 5 && suited ? (wild ? [true, false] : [true]) : [false]) {
      if (flush && new Set(full).size < 5) continue;
      const v = worth(full, flush);
      out.set(v.join(), v);
    }
  })([], 14);
  const list = [...out.values()].sort((a, b) => (less(a, b) ? 1 : -1));
  known.set(key, list);
  return list;
}
/** The best that a row can be without being worth more than `limit`, or null. Places still empty count as any card. */
export function best(cards, limit, free = 0) {
  const real = cards.filter((c) => !isJoker(c)), ranks = real.map((c) => RANKS.indexOf(c[0])).sort((a, b) => b - a);
  return ways(ranks, new Set(real.map((c) => c[1])).size < 2, cards.length - real.length + free).find((v) => !limit || !less(limit, v)) || null;
}
/** [front, middle, back], or null when it is a foul whatever still comes. */
export function chain(rows) {
  const out = [];
  let limit = null;
  for (const i of [2, 1, 0]) {
    limit = best(rows[i], limit, ROOM[i] - rows[i].length);
    if (!limit) return null;
    out.unshift(limit);
  }
  return out;
}
export function royalty(row, [kind, high]) {
  if (!row) return kind === 3 ? high + 8 : kind === 1 ? Math.max(0, high - 5) : 0;
  if (kind === 8 && high === 14) return row === 1 ? 50 : 25;
  return (row === 1 ? [0, 0, 0, 2, 4, 8, 12, 20, 30] : [0, 0, 0, 0, 2, 4, 6, 10, 15])[kind];
}
/** Short, for beside a row. */
export const word = ([kind, a]) => [`${ONE[a]} high`, many(a), "Two pair", `Three ${many(a).toLowerCase()}`, "Straight", "Flush", "Full house", `Four ${many(a).toLowerCase()}`, a === 14 ? "Royal flush" : "Straight flush"][kind];
/** Fantasyland cards for this front, 0 for none. */
export const land = ([kind, high]) => (kind === 3 ? 17 : kind === 1 && high > 11 ? high + 2 : 0);
