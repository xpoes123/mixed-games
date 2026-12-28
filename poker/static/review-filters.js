// The hand history's filters and its order. No page in here: review.js draws it.
// A view is what review.js knows of a hand: {at, f: facts, pays, squid}. What you press in one group of YOURS widens it (won or lost), different groups narrow it
// (won, and at the showdown). Players and kinds narrow: hands with both of them, bomb pots with an all-in.

/** [key, words, group] */
export const YOURS = [["put", "Put chips in", "by choice"], ["showdown", "Showdown", "end"], ["won", "Won chips", "result"], ["lost", "Lost chips", "result"], ["folded", "Folded", "end"], ["out", "Not in the hand", "end"]];
const IS = {
  put: (f) => f.put, showdown: (f) => f.atShowdown, folded: (f) => f.me !== null && f.folded, out: (f) => f.me === null && !f.void,
  // Without a known result in chips a pot won is a win, and chips put in that did not win are lost.
  won: (f) => (f.net === null ? f.won > 0 : f.net > 0), lost: (f) => (f.net === null ? f.played && !f.won && f.done : f.net < 0),
};
export const KIND = [["allin", "All-in", (v) => v.f.allIn], ["shown", "Cards shown", (v) => v.f.showdown], ["bomb", "Bomb pot", (v) => v.f.bomb], ["double", "Double board", (v) => v.f.double],
  ["twice", "Run twice", (v) => v.f.twice], ["flip", "Flip", (v) => v.f.flip], ["squid", "Squid", (v) => Boolean(v.squid) || paid(v, "squid")], ["bounty", "7\u2060-\u20602 paid", (v) => paid(v, "bounty")], ["stand", "Stand-up paid", (v) => paid(v, "stand")]];
const paid = (v, kind) => v.pays.some((p) => p.kind === kind);
export const ORDER = [["new", "Newest"], ["pot", "Biggest pot"], ["win", "Biggest win"], ["loss", "Biggest loss"]];

export const none = () => ({ pot: 0, part: new Set(), games: new Set(), who: new Set(), kind: new Set() });
export const count = (on) => (on.pot ? 1 : 0) + on.part.size + on.games.size + on.who.size + on.kind.size;
const without = (set, x) => new Set([...set].filter((y) => y !== x));

/** Chips, also where amounts are hundredths: a file can hold hands of both kinds. */
const chips = (n, f) => n / (f.cents ? 100 : 1);
/** What pots are measured in. base: the newest big blind in chips. same: it was that in every hand, so one step is one amount too. */
export function measure(views, unit) {
  const newest = views.reduce((a, v) => (!a || v.at > a.at ? v : a), null), base = newest ? chips(newest.f.bb, newest.f) : 1;
  return { unit, base, same: views.every((v) => chips(v.f.bb, v.f) === base) };
}
/** A pot in big blinds: of its own hand, or in chips and then of the newest, so that a step is the same amount in every hand. */
const size = ({ f }, { unit, base }) => (unit === "bb" ? f.pot / f.bb : chips(f.pot, f) / base);

/** Does a hand pass? */
export function test(v, on, m) {
  const { f } = v;
  if (on.pot && !(size(v, m) >= on.pot)) return false;
  for (const group of ["by choice", "end", "result"]) {
    const asked = YOURS.filter(([key, , g]) => g === group && on.part.has(key));
    if (asked.length && !asked.some(([key]) => IS[key](f))) return false;
  }
  return (!on.games.size || on.games.has(f.game)) && [...on.who].every((name) => f.playing.includes(name)) && KIND.every(([key, , is]) => !on.kind.has(key) || is(v));
}

/** How many hands the list would have with this one pressed, and nothing else in its group that it would only add to. */
export function would(views, on, m, group, key) {
  const next = { ...on };
  if (group === "pot") next.pot = key;
  else if (group === "games") next.games = new Set(key);
  else if (group === "part") next.part = new Set([...on.part].filter((k) => g(k) !== g(key)).concat(key));
  else next[group] = new Set([...on[group], key]);
  return views.reduce((n, v) => n + test(v, next, m), 0);
}
const g = (key) => YOURS.find(([k]) => k === key)[2];

/** Press or let go. games: key is the ids of an entry of the menu, or of one of its kinds. */
export function press(on, group, key) {
  if (group === "pot") return { ...on, pot: on.pot === key ? 0 : key };
  if (group !== "games") return { ...on, [group]: on[group].has(key) ? without(on[group], key) : new Set([...on[group], key]) };
  const all = key.every((id) => on.games.has(id));
  return { ...on, games: new Set(all ? [...on.games].filter((id) => !key.includes(id)) : [...on.games, ...key]) };
}
/** One kind of an entry whose kinds are all on means only that one. The last one let go means all of them again. */
export function pressSize(on, entry, id) {
  const rest = [...on.games].filter((x) => !entry.includes(x)), now = entry.filter((x) => on.games.has(x)), next = now.length === entry.length ? [id] : now.includes(id) ? now.filter((x) => x !== id) : [...now, id];
  return { ...on, games: new Set([...rest, ...(next.length ? next : entry)]) };
}

const LADDER = [2, 3, 5, 10, 15, 20, 30, 50, 75, 100, 150, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 5000, 10000];
/** Pot sizes worth asking for, from these hands themselves: about the biggest half, quarter, tenth, twentieth and hundredth of them. */
export function potSteps(views, m, on = 0) {
  const sizes = views.map((v) => size(v, m)), n = (step) => sizes.filter((x) => x >= step).length, out = new Set(on ? [on] : []);
  const useful = LADDER.map((step) => [step, n(step)]).filter(([, k]) => k && k < views.length);
  if (useful.length) for (const share of [.5, .25, .1, .05, .01]) out.add(useful.reduce((a, b) => (Math.abs(b[1] - share * sizes.length) < Math.abs(a[1] - share * sizes.length) ? b : a))[0]);
  return [...out].sort((a, b) => a - b);
}

/** views: newest first. Hands without a known result come last where that is what counts. */
export function order(views, by, m) {
  const net = ({ f }) => (m.unit === "bb" ? f.net / f.bb : chips(f.net, f));
  const key = { pot: (v) => size(v, m), win: (v) => (v.f.net === null ? -Infinity : net(v)), loss: (v) => (v.f.net === null ? -Infinity : -net(v)) }[by];
  if (!key) return views;
  const worth = new Map(views.map((v) => [v, key(v)]));
  return [...views].sort((a, b) => worth.get(b) - worth.get(a) || 0); // equal ones stay newest first
}

/** Everybody but you who played a hand here, most hands first: [name, ...]. */
export function players(views) {
  const n = new Map();
  for (const { f } of views) for (const name of f.playing) n.set(name, (n.get(name) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([name]) => name);
}
