// Games of one kind are one entry where a game is picked, and then the number of cards, or a word for what makes the difference. Everywhere else they keep
// their names. Another one is one more pair here, another family one more line. `what`: what is picked in it.
import { gameName, shortName } from "./panel.js";

/** From how many players on the deck can run out in the games with a draw, so that discards are shuffled back in: with one board, and with two or where it may be run
 * twice. As may_reshuffle in poker/games.py. */
const RUNS_OUT = { sodraw: [4, 4], sodrawbacc: [4, 4], drawmaha: [5, 5], drawmaha49: [5, 5], drawmabacc: [5, 5], drawmajack: [5, 5], tictacbacc: [5, 4] };
export const runsOut = (id, players, more) => players >= (RUNS_OUT[id]?.[+!!more] || Infinity);
export const REUSED = "Discards may be shuffled back in";
/** How many would be dealt in now. */
export const ready = (s) => s.people.filter((p) => !p.left && !p.sitting_out && p.stack > 0).length;

const FAMILIES = [
  { name: "Omaha", title: "Pot Limit Omaha", sizes: [[4, "plo"], [5, "plo5"], [6, "plo6"]] },
  { name: "SOHE", what: "With", title: "Two hands at once: you split your cards", sizes: [["Omaha", "sohe"], ["Omahabac", "sobacc"], ["Omahajack", "sojack"], ["Drawmaha", "sodraw"], ["Drawmabacc", "sodrawbacc"]] },
  { name: "Auction", what: "With", title: "Bid to pick a card first", sizes: [["Hold'em", "auction"], ["Omaha", "auctionplo"]] },
];

const KEY = "poker.cards", kept = {}; // family -> the game last picked, for when storage is blocked too
try { Object.assign(kept, JSON.parse(localStorage.getItem(KEY))); } catch { /* storage blocked */ }

/** What to show for these games, in their order: [{name, title, games, what, sizes: [[number or word, id], ...]}]. `sizes` is empty for a game that is alone here. */
export function entries(ids) {
  const out = [];
  for (const id of ids) {
    const f = FAMILIES.find((x) => x.sizes.some(([, g]) => g === id)), sizes = f ? f.sizes.filter(([, g]) => ids.includes(g)) : [];
    if (sizes.length < 2) out.push({ name: shortName(id), title: gameName(id), games: [id], sizes: [] });
    else if (!out.some((e) => e.name === f.name)) out.push({ name: f.name, title: f.title, games: sizes.map(([, g]) => g), what: f.what || "Cards", sizes });
  }
  return out;
}

/** Which game pressing an entry means: the one that is on already, else with the number picked last. */
export const pressed = (entry, on) => entry.games.find((g) => g === on) || entry.games.find((g) => g === kept[entry.name]) || entry.games[0];

export function remember(id) {
  const f = FAMILIES.find((x) => x.sizes.some(([, g]) => g === id));
  if (!f || kept[f.name] === id) return;
  kept[f.name] = id;
  try { localStorage.setItem(KEY, JSON.stringify(kept)); } catch { /* storage blocked */ }
}
