// Make your own game: what the page does with recipes. What there is, what goes together and the keys come from recipes.js, which the server reads too; nothing of that is said a second time here.
// `double` on a recipe: the table's Double board, where there is no board of its own for two (dice).
import { MIX, against, doubles, isTeam, keyOf, mayReshuffle, recipe, recipeOf, seats } from "./recipes.js";
import { FACTS, factsOf } from "./games.js";

export { factsOf, keyOf, recipeOf };
const extras = (r) => r.parts.filter((p) => !MIX.cards[r.cards].parts.includes(p)), usual = (r) => r.limit === MIX.cards[r.cards].limit;
export const playersOf = (r) => Math.min(MIX.seats, seats(r, isTwo(r) ? 2 : 1));
/** Can the deck run out in the draw? twice: where the hand may be run twice, as may_reshuffle in poker/games.py. */
export const maybeShort = (r, players, twice) => mayReshuffle(r, players, isTwo(r) || twice ? 2 : 1);

const pair = (board, n) => Object.keys(MIX.board).find((b) => MIX.board[b].boards === n && String(MIX.board[b].deals) === String(MIX.board[board].deals)); // the same board once or twice
export const isTwo = (r) => MIX.board[r.board].boards === 2 || !!r.double;
/** The board without the second one beside it. */
export const shape = (r) => pair(r.board, 1);
/** What is sent for it. Two boards of a game with a name are that game with the table's double board, where the host has that on. games: a recipe with two boards that is itself on the list stays one. */
export function orderOf(r, option = true, games = []) {
  const one = { ...r, board: shape(r), double: false }, key = keyOf(one);
  return isTwo(r) && (r.double || option && key in FACTS && doubles(one) && !games.includes(keyOf(r))) ? { game: key, double: true } : { game: keyOf(r), double: false };
}
export const withDouble = (r) => { const two = pair(r.board, 2); return two ? { ...r, board: two } : { ...r, double: true }; };

/** Why this many cannot play it, or nothing. */
export const tooMany = (r, players) => (isTeam(r) ? against(r, players) : players > playersOf(r) ? `Enough cards for ${playersOf(r)} players only.` : "");
/** Toggle t of a group is pressed: {recipe}, or {why} not, also for so many players. Other cards take along what goes with them. */
export function press(r, group, t, players = 2) {
  if (group === "cards") {
    let next = recipe({ cards: t, limit: usual(r) ? undefined : r.limit });
    const add = (x) => { const y = { ...recipe(x), double: x.double }; if (!against(y) && !tooMany(y, players)) next = y; };
    for (const x of r.steps) add({ ...next, steps: [...next.steps, x] });
    for (const x of extras(r)) add({ ...next, parts: [...next.parts, x] });
    add({ ...next, board: shape(r) });
    if (isTwo(r)) add(withDouble(next));
    return { recipe: next };
  }
  if (group === "two" && !isTwo(r) && !pair(r.board, 2) && !doubles(r)) return { why: "There is no second board with that one." };
  const flip = (L) => (L.includes(t) ? L.filter((x) => x !== t) : [...L, t]), board = group === "board" ? (isTwo(r) && pair(t, 2)) || t : r.board;
  const next = group === "two" ? (isTwo(r) ? { ...r, board: shape(r), double: false } : withDouble(r)) : { ...recipe({ ...r, board, ...(group !== "board" && { [group]: group === "limit" ? t : flip(r[group]) }) }), double: group !== "board" && r.double };
  const no = against(next) || (tooMany(r, players) ? "" : tooMany(next, players));
  return no ? { why: no } : { recipe: next };
}

const NUMBER = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven"], small = (n) => NUMBER[n].toLowerCase();
const HOW = { nine: "The board is a square of nine", nines: "The board is a square of nine, twice", sixteen: "The board is a square of sixteen", dice: "Two dice can take cards off the board", two: "Two boards, half the pot on each" };
/** What it is, in a sentence or two. */
export function sentenceOf(r) {
  const c = MIX.cards[r.cards], n = c.count, bid = r.steps.includes("auction"), more = [r.steps.includes("draw") && "a draw after the flop", r.steps.includes("pass") && "you pass three, two, then one"].filter(Boolean);
  const cards = bid ? `${NUMBER[n - 1]} card${n > 2 ? "s" : ""} and one from an auction` : c.cut ? `${NUMBER[n]} cards: two for Hold'em, ${small(n - c.cut)} for Omaha` : c.discard ? `${NUMBER[n]} cards, ${small(c.discard)} ${c.discard > 1 ? "go" : "goes"} after the flop` : `${NUMBER[n]} cards`;
  if (isTeam(r)) return "Two cards. With the player across you make one Omaha hand.";
  return `${[cards, ...more].join(", ")}.${r.board === "row" && !r.double ? "" : ` ${HOW[r.board] || HOW.two}${r.double && HOW[r.board] ? ", on two boards" : ""}.`}`;
}
// ---------- your own games: in this browser, for other evenings ----------
const KEEP = "poker.own", LONGEST = 24, MOST = 30;
/** Everything in the storage is checked: what no longer goes together is left out. */
export function ownGames() {
  try { return JSON.parse(localStorage.getItem(KEEP) || "[]").flatMap((x) => { const r = typeof x?.name === "string" && typeof x.key === "string" && recipeOf(x.key); return r ? [{ name: x.name.slice(0, LONGEST), recipe: r }] : []; }); } catch { return []; }
}
const keep = (L) => { try { localStorage.setItem(KEEP, JSON.stringify(L.slice(0, MOST).map((x) => ({ name: x.name, key: keyOf(x.recipe) })))); return true; } catch { return false; } };
export const ownOf = (r) => ownGames().find((x) => keyOf(x.recipe) === keyOf(r));
/** Two games with the same recipe are one game: saving again gives it the new name. */
export const saveOwn = (name, r) => keep([{ name: name.trim().slice(0, LONGEST), recipe: r }, ...ownGames().filter((x) => keyOf(x.recipe) !== keyOf(r))]);
export const dropOwn = (r) => keep(ownGames().filter((x) => keyOf(x.recipe) !== keyOf(r)));
/** The facts of any game by its key, for a picture or its type. */
export const factsFor = (id) => FACTS[id] || (recipeOf(id) ? factsOf(recipeOf(id)) : null);
