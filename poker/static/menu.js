// Lists of whole games: the pieces they are drawn with, and the tiles by type in the rules. What a game is comes from games.js. The picker with its toggles is builder.js.
import { TYPES, handPic, typeOf } from "./games.js";
import { factsFor } from "./mix.js";
import { entries, headOf, pressed } from "./families.js";
import { el } from "./panel.js";

const MANY = 16, FEW = 6; // from so many games there is a filter; up to so many need no types
const SHORT = { one: "One", three: "Thirds", bank: "Bank" }; // in the filter of a phone
/** SVG text from games.js as a node. */
export const pic = (text) => { const t = document.createElement("template"); t.innerHTML = text; return t.content.firstChild || ""; };
/** The picture of an entry: of its first game, and pale cards for those that others in it have more. */
export const entryPic = (e) => pic(handPic(factsFor(e.games[0]), e.what === "Cards" ? factsFor(e.games.at(-1)).hand - factsFor(e.games[0]).hand : 0));
const bars = (id) => { const n = { one: 1, two: 2, three: 3 }[id]; return n ? el("i", { class: "bars", "aria-hidden": "true" }, Array.from({ length: n }, () => el("b"))) : ""; };
export const typeHead = (id, label) => el("h4", {}, label, bars(id));
export const menuOf = (ids) => entries(ids).map((e) => ({ ...e, key: headOf(e.games[0]), type: typeOf(factsFor(e.games[0])) }));

/** The tiles. pick(id): one was pressed. draw({games, banks, on}): the games on the list, the rounds with a bank, and the one that is on. */
export function mountList({ pick }) {
  const node = el("div", { class: "gm-list" }), filter = el("div", { class: "gm-filter", role: "group", "aria-label": "Show" });
  let now = null, type = "";
  const tile = (e) => el("button", { type: "button", class: "tile", "data-id": e.key, "aria-pressed": String(e.games.includes(now.on)), title: e.title, onclick: () => pick(pressed(e, now.on)) }, entryPic(e), el("b", {}, e.name));
  function paint() {
    const all = [...menuOf(now.games), ...menuOf(now.banks || [])], types = TYPES.filter(([id]) => all.some((e) => e.type === id)), list = all.filter((e) => !type || e.type === type);
    filter.hidden = all.length < MANY;
    filter.replaceChildren(...[["", "All"], ...types].map(([id, label]) => el("button", { type: "button", "aria-pressed": String(type === id), onclick: () => { type = id; paint(); } }, SHORT[id] ? el("span", { class: "long" }, label) : label, SHORT[id] ? el("span", { class: "short" }, SHORT[id]) : "")));
    if (all.length <= FEW) node.replaceChildren(el("div", { class: "tiles" }, list.map(tile)));
    else node.replaceChildren(...types.map(([id, label]) => [id, label, list.filter((e) => e.type === id)]).filter(([,, L]) => L.length).map(([id, label, L]) => el("div", { class: "kind", role: "group", "aria-label": label }, typeHead(id, label), el("div", { class: "tiles" }, L.map(tile)))));
  }
  return { node, filter, draw(next) { now = next; type = ""; paint(); } };
}
