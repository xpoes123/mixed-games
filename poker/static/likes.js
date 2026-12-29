// Stars: the games somebody likes. They are marked in their own menu, tonight and at the next table, and the host sees how many people like a game, never who.
// Kept in this browser as entries of the menu: a star on Omaha with five cards is one on Omaha.
import { headOf } from "./families.js";
import { factsFor, ownOf, recipeOf } from "./mix.js";
import { nowNamed } from "./recipes.js";
import { el, gameName } from "./panel.js";

const KEEP = "poker.stars", MOST = 60; // MOST_LIKES in poker/menu.py
let told = "", here = null; // here: only in memory, when the browser keeps nothing
const read = () => { try { return JSON.parse(localStorage.getItem(KEEP)); } catch { return null; } };
/** The latest first. Null when nothing was ever starred here. */
export const stars = () => { const L = here || read(); return Array.isArray(L) ? [...new Set(L.filter((g) => typeof g === "string").map(nowNamed).filter((g) => recipeOf(g) && factsFor(g)))].slice(0, MOST) : null; };
export const starred = (id) => !!stars()?.includes(headOf(id));
export function star(id, on) {
  const key = headOf(id), L = [...(on ? [key] : []), ...(stars() || []).filter((g) => g !== key)].slice(0, MOST);
  here = null;
  try { localStorage.setItem(KEEP, JSON.stringify(L)); } catch { here = L; }
  dispatchEvent(new Event("stars")); // app.js tells the server and draws every menu again
}
/** Tells the server when it knows something else, once for each change. Who watches has no menu, and is not asked. */
export function tellStars(send, s) {
  const L = stars(), sign = JSON.stringify([s.you.id, L]);
  if (!L || !s.you.can.includes("like") || sign === told) return;
  told = sign;
  if ([...L].sort().join() === [...(s.you.likes || [])].sort().join()) return;
  const names = Object.fromEntries(L.map((g) => [g, ownOf(recipeOf(g))?.name]).filter(([, name]) => name));
  send("like", { games: L, ...(Object.keys(names).length && { names }) }).catch(() => { told = ""; });
}
export const STAR = `<svg class="liked" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.6 9.7l5.8-.8z"/></svg>`;
/** The button on a game's line and on its rules. */
export function starButton(id) {
  const b = el("button", { type: "button", class: "star", "aria-label": `I like ${gameName(headOf(id))}`, title: "Marked in your menu. The host sees how many like it, not who", "data-k": `l-${headOf(id)}`, onclick: () => { star(id, !starred(id)); draw(); } });
  const draw = () => b.setAttribute("aria-pressed", String(starred(id)));
  b.innerHTML = STAR;
  draw();
  return b;
}
