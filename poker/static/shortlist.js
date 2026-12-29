// Which games stand first where one is picked, when a table has many on. The rest is one press away, under "All games" (builder.js). It is the menu's
// "Most played" (_count in poker/menu.py) with your own stars and saved games before it. Nothing is switched off by it, and random games do not know of it.
export const SHORT = 14; // with so many entries of the menu or fewer all of them are there
// What a table shows before it has played enough to know better. Entries, as headOf in families.js has them.
const FIRST = ["pass49", "pineapple", "drawmabacc", "tictacbacc", "sohe", "auction", "plo", "drawmaha", "drawmaha49", "drawmajack", "tesseract", "omahabac", "crayfish", "tictac"];

/** heads: the entries of the games that are on, in the order of the menu. on: the one that is chosen already, always there. own: games you saved. usual: most played first. Returns those that stand first. */
export function shortOf(heads, { on = "", own = [], stars = [], usual = [] } = {}) {
  if (heads.length <= SHORT) return new Set(heads);
  const first = new Set([...own, ...stars, ...usual, ...FIRST, ...heads].filter((x) => heads.includes(x)));
  return new Set([...[...first].slice(0, SHORT), ...(heads.includes(on) ? [on] : [])]);
}
