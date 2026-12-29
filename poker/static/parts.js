// What the pot is split into and what one does in a game, for the felt: a name alone ("Tic Tac ×2") does not say whether there is a draw or a bacc in it.
// Everything comes from the recipe of the game (gameOf in recipes.js), so it holds for a game that somebody made too.
import { gameOf } from "./recipes.js";

const WORD = { omaha: "Omaha", high: "High", low: "Low, 8 or better", holdem: "Hold'em", draw: "Draw hand", bacc: "Bacc", blackjack: "Jack", points: "Most points", few: "Fewest points" };
/** Parts that the cards in your hand play for, whatever lies on the board. */
export const FIVE = ["draw", "points", "few"];
/** {pot: the parts of the pot in words, acts: what one does besides, where no part says it already}. Null when the name says it all: one hand, one row of cards, nothing else. */
export function partsOf(key, { double = false, dice = false } = {}) {
  const f = gameOf(key);
  if (!f) return null;
  const pot = f.split || [f.omaha ? "omaha" : "holdem"], five = pot.includes("draw");
  // On two boards a part that needs the board is cut in two, and one that does not stays whole. Where there are both, five results do not mean fifths: "Draw 1/3", and "Others 1/6 a board".
  const own = pot.filter((x) => FIVE.includes(x)), others = pot.filter((x) => !FIVE.includes(x)), two = double || f.two, n = two && own.length ? pot.length : 0;
  const name = (id) => (id !== "draw" ? WORD[id] : !f.draw ? "Own five" : n ? "Draw" : WORD.draw) + (n && FIVE.includes(id) ? ` 1/${n}` : "");
  const acts = [two && (n ? `${others.length > 1 ? "Others" : name(others[0])} 1/${2 * n} a board` : "Two boards"), f.draw && !five && "One draw", f.pass && "Pass 3-2-1 cards", f.auction && "Auction", f.team && f.own && "Teams of two", (dice || f.dice) && "Dice", f.discard && (f.discard > 1 ? "Discard two" : "Discard one")].filter(Boolean);
  if (pot.length === 1 && !acts.length && !f.side && !f.own) return null;
  return { pot: pot.map(name), acts };
}
/** The same for a screen reader. */
export const partsText = (p) => `The pot goes to ${p.pot.join(", ")}${p.pot.length > 1 ? "" : " only"}${p.acts.length ? `. ${p.acts.join(", ")}` : ""}`;

export const partsHtml = (p) => `<span><em>${p.pot.map((x) => `<b>${x}${p.pot.length > 1 ? "" : " only"}</b>`).join(" ")}</em>${p.acts.length ? `<small>${p.acts.map((x) => `<b>${x.replace(" cards", "<i> cards</i>")}</b>`).join(" ")}</small>` : ""}</span>`;
