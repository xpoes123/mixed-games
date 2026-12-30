// The bets of the craps page: their names, what they pay and cost, their shape on the wire and on the page, and what a total would do to them. The rules are poker/craps.py.
export const NUMBERS = [2, 3, 4, 5, 6, 8, 9, 10, 11, 12], HARD = [4, 6, 8, 10];
export const SETS = { small: [2, 3, 4, 5, 6], all: NUMBERS, tall: [8, 9, 10, 11, 12] };
/** What each bet pays, by its key: [11, 2] is 11 to 2. The one list of prices on the page. tests/test_craps_page.py holds it and EDGE to poker/craps.py. */
export const RATE = {
  pass: [1, 1], come: [1, 1], field: [1, 1], field2: [2, 1], field12: [2, 1], seven: [4, 1], h4: [7, 1], h6: [9, 1], h8: [9, 1], h10: [7, 1], small: [34, 1], tall: [34, 1], all: [175, 1],
  n2: [11, 2], n3: [11, 4], n4: [9, 5], n5: [7, 5], n6: [7, 6], n8: [7, 6], n9: [7, 5], n10: [9, 5], n11: [11, 4], n12: [11, 2],
  o2: [6, 1], o3: [3, 1], o4: [2, 1], o5: [3, 2], o6: [6, 5], o8: [6, 5], o9: [3, 2], o10: [2, 1], o11: [3, 1], o12: [6, 1],
};
/** The edge of the bank in percent. */
export const EDGE = { pass: 5.38, come: 5.38, odds: 0, n2: 7.14, n3: 6.25, n4: 6.67, n5: 4, n6: 1.52, n8: 1.52, n9: 4, n10: 6.67, n11: 6.25, n12: 7.14, field: 5.56, h4: 11.11, h6: 9.09, h8: 9.09, h10: 11.11, seven: 16.67, small: 7.76, tall: 7.76, all: 7.46 };
export const price = (k) => RATE[k].join(" to ");
export const pays = (k, amount) => Math.floor((amount * RATE[k][0]) / RATE[k][1]);

// A key for every bet: pass, odds, come, field, seven, small, tall, all; n6 a number, h6 the hard way, c6 a come bet that lies on its number, o6 the odds behind that.
const PLAIN = ["pass", "odds", "come", "field", "seven", "small", "tall", "all"];
/** The shape of the server, flat: {pass: 10, n6: 12, c5: 10, o5: 30}. */
export function flat(b = {}) {
  const f = {};
  for (const k of PLAIN) if (b[k]) f[k] = b[k];
  for (const [n, x] of Object.entries(b.place || {})) f["n" + n] = x;
  for (const [n, x] of Object.entries(b.hard || {})) f["h" + n] = x;
  for (const [n, x] of Object.entries(b.comes || {})) { if (x.bet) f["c" + n] = x.bet; if (x.odds) f["o" + n] = x.odds; }
  return f;
}
/** `you.craps.most`, by the same keys. */
export function flatMost(m) {
  const f = {};
  for (const k of PLAIN) f[k] = m?.[k] ?? null;
  for (const [short, k] of [["n", "place"], ["h", "hard"], ["o", "comes"]]) for (const [n, x] of Object.entries(m?.[k] || {})) f[short + n] = x;
  return f;
}
/** One line of a craps_bets message. */
export function wire(k, amount) {
  const m = /^([nho])(\d+)$/.exec(k);
  return m ? { bet: { n: "place", h: "hard", o: "odds" }[m[1]], number: +m[2], amount } : { bet: k, amount };
}
export const sum = (f) => Object.values(f).reduce((a, b) => a + b, 0);
export const add = (a, b) => { const f = { ...a }; for (const [k, n] of Object.entries(b)) f[k] = (f[k] || 0) + n; return f; };
/** Those that are off on a come-out roll. */
export const sleeps = (k) => /^[nho]\d/.test(k);

/** What these bets win (or lose, below zero) if the next total is n. A hardway needs the dice and not only their total, so it counts only for the 7. `made`: the numbers since the last 7. */
export function net(f, point, on, n, made = []) {
  const works = !!point || on;
  let x = 0;
  for (const [k, a] of Object.entries(f)) {
    if (sleeps(k) && !works) continue;
    if (k === "pass") x += n === 7 ? (point ? -a : a) : n === point ? a : 0;
    else if (k === "odds") x += n === 7 ? -a : n === point ? pays(`o${point}`, a) : 0;
    else if (k === "come") x += n === 7 ? a : 0;
    else if (k === "field") x += [5, 6, 7, 8].includes(n) ? -a : pays(n === 2 || n === 12 ? `field${n}` : k, a);
    else if (k === "seven") x += n === 7 ? pays(k, a) : -a;
    else if (SETS[k]) x += n === 7 ? -a : SETS[k].every((m) => m === n || made.includes(m)) ? pays(k, a) : 0;
    else if (n === 7) x -= a;
    else if (n === +k.slice(1) && k[0] !== "h") x += k[0] === "c" ? a : pays(k, a);
  }
  return x;
}

export function nameOf(k, point) {
  const n = k.slice(1);
  return { pass: "Pass Line", odds: point ? `Odds on ${point}` : "Odds", come: "Come", field: "Field", seven: "Any Seven", small: "All Small", tall: "All Tall", all: "Make ’Em All" }[k] || { n: `Number ${n}`, h: `Hard ${n}`, c: `Come bet on ${n}`, o: `Odds on ${n}` }[k[0]];
}
/** What a bet needs and what it pays, for this amount. `num` writes amounts. */
export function tells(k, a, point, num) {
  const n = +k.slice(1), w = (key) => num(pays(key, a));
  if (k === "pass") return `7 wins on the first roll. Any other number must come again before a 7. ${num(a)} wins ${num(a)}.`;
  if (k === "come") return `Like the Pass Line, but it starts on the next roll. ${num(a)} wins ${num(a)}.`;
  if (k === "odds") return point ? `${point} before a 7. ${num(a)} wins ${w(`o${point}`)}. The bank has no edge here.` : "A second bet behind your Pass Line bet, once there is a point.";
  if (k === "field") return `One roll: 3, 4, 9, 10 and 11 win ${num(a)}, 2 and 12 win ${w("field2")}.`;
  if (k === "seven") return `One roll: a 7 wins ${w(k)}.`;
  if (SETS[k]) return `${k === "all" ? "Every number from 2 to 12" : `${SETS[k].slice(0, -1).join(", ")} and ${SETS[k].at(-1)}`} before a 7. ${num(a)} wins ${w(k)}.`;
  if (k[0] === "h") return `Two ${n / 2}s before a 7 or any other ${n}. ${num(a)} wins ${w(k)}.`;
  return `Each ${n} wins ${w(k)}, until a 7 takes the bet. Pays ${price(k)}.`;
}
/** What the roll was, in the words of the table. */
export function call({ dice: [a, b], was, out }) {
  const n = a + b;
  return out ? "Seven out" : was === n ? `${n}, the point` : !was && n !== 7 ? `${n} is the point` : a === b && HARD.includes(n) ? `Hard ${n}` : String(n);
}
