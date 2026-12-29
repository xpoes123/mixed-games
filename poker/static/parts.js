// What the pot is split into and what one does in a game, for the felt: a name alone ("Tic Tac ×2") does not say whether there is a draw or a bacc in it.
// Everything comes from the recipe of the game (gameOf in recipes.js), so it holds for a game that somebody made too.
import { gameOf } from "./recipes.js";

const WORD = { omaha: "Omaha", holdem: "Hold'em", draw: "Draw", bacc: "Bacc", blackjack: "Jack", points: "Most points", few: "Fewest points" };
/** {pot: the parts of the pot in words, acts: what one does besides, where no part says it already}. Null when the name says it all: one hand, one row of cards, nothing else. */
export function partsOf(key, { double = false, dice = false } = {}) {
  const f = gameOf(key);
  if (!f) return null;
  const pot = f.split || [f.omaha ? "omaha" : "holdem"], five = pot.includes("draw");
  const acts = [(double || f.two) && "Two boards", f.draw && !five && "Draw", f.pass && "Pass 3-2-1 cards", f.auction && "Auction", (dice || f.dice) && "Dice", f.discard && "Discard one"].filter(Boolean);
  if (pot.length === 1 && !acts.length && !f.side && !f.own) return null;
  return { pot: pot.map((id) => (id === "draw" && !f.draw ? "Own five" : WORD[id])), acts };
}
/** The same for a screen reader. */
export const partsText = (p) => `The pot goes to ${p.pot.join(", ")}${p.pot.length > 1 ? "" : " only"}${p.acts.length ? `. ${p.acts.join(", ")}` : ""}`;

export const partsHtml = (p) => `<span><em>${p.pot.map((x) => `<b>${x}${p.pot.length > 1 ? "" : " only"}</b>`).join(" ")}</em>${p.acts.length ? `<small>${p.acts.map((x) => `<b>${x.replace(" cards", "<i> cards</i>")}</b>`).join(" ")}</small>` : ""}</span>`;
