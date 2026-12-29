// A whole night's games with one press, for the host: ready lists, what people here like, and lists of one's own, which stay in this browser. A list changes the games and nothing else.
import { handPic } from "./games.js";
import { factsFor, ownOf, playersOf, recipeOf } from "./mix.js";
import { button, dialog, el, run } from "./panel.js";
import { pic } from "./menu.js";

const READY = [["Hold'em only", ["nlhe"]], ["Omaha night", ["plo", "plo5", "plo6"]], ["Split pots", ["drawmaha", "drawmaha49", "drawmabacc", "sohe"]], ["Crazy", ["tictac", "tesseract", "crayfish", "auction", "auctionplo"]]];
const KEEP = "poker.lists", MOST = 10, LONGEST = 24, LIKED = 8, SHOWN = 3;
const same = (a, b) => a.length === b.length && a.every((g) => b.includes(g));
/** What is read back is checked: a game that is none any more is left out. */
function saved() {
  try {
    return JSON.parse(localStorage.getItem(KEEP) || "[]").flatMap((x) => {
      const games = Array.isArray(x?.games) ? [...new Set(x.games.filter((g) => typeof g === "string" && recipeOf(g)))] : [];
      return typeof x?.name === "string" && games.length ? [{ name: x.name.slice(0, LONGEST), games, names: Object.fromEntries(games.filter((g) => typeof x.names?.[g] === "string").map((g) => [g, x.names[g].slice(0, LONGEST)])), own: true }] : [];
    }).slice(0, MOST);
  } catch { return []; }
}
const keep = (L) => { try { localStorage.setItem(KEEP, JSON.stringify(L.slice(0, MOST).map(({ name, games, names }) => ({ name, games, names })))); return true; } catch { return false; } };

/** All lists for this table, without the games that have too few cards for who is here. */
export function lists(s) {
  const n = s.people.filter((p) => !p.left).length, liked = Object.entries(s.likes?.games || {}).filter(([, k]) => k > 1).slice(0, LIKED).map(([g]) => g);
  return [...READY.map(([name, games]) => ({ name, games })), ...(liked.length ? [{ name: "Favourites", games: liked, title: "What more than one person here has starred" }] : []), ...saved()]
    .map((x) => ({ ...x, games: x.games.filter((g) => playersOf(recipeOf(g)) >= n) })).filter((x) => x.games.length);
}
/** What the games that are on are called, or nothing. */
export const listName = (s) => lists(s).find((x) => same(x.games, s.docket || s.table.games))?.name || "";

/** The lists above the host's switches, and under them which one is on. */
export function mountLists(send, now, changed) {
  const strip = el("div", { class: "nights", role: "group", "aria-label": "A whole night with one press" }), line = el("p", { class: "night", role: "status" });
  let before = null, set = null; // what a press replaced, as long as nothing else changed
  const put = async (x, btn, was) => {
    const known = { ...now().likes?.names, ...now().table.names, ...x.names }, names = Object.fromEntries(x.games.map((g) => [g, known[g] || ownOf(recipeOf(g))?.name]).filter(([g, name]) => name && !factsFor(g)?.kin));
    if (!await run(send("settings", { games: x.games, ...(Object.keys(names).length && { names }) }), btn)) return;
    before = was; set = x.games;
    changed();
  };
  function draw() {
    const s = now(), on = s.docket || s.table.games, all = lists(s), mine = all.find((x) => same(x.games, on)), at = strip.scrollLeft;
    if (set && !same(set, on) && !(before && same(before.games, on))) before = set = null; // the answer may be here before the state
    strip.replaceChildren(...all.map((x) => el("button", { type: "button", class: "tile", title: x.title || "", "data-k": `n-${x.name}`, "aria-pressed": String(x === mine), onclick: (e) => x !== mine && put(x, e.currentTarget, { games: on, names: s.table.names }) },
      el("b", {}, x.name), el("span", { class: "pics" }, x.games.slice(0, SHOWN).map((g) => pic(handPic(factsFor(g)))), x.games.length > SHOWN ? el("small", {}, `+${x.games.length - SHOWN}`) : ""))));
    strip.scrollLeft = at;
    line.replaceChildren(el("span", {}, `${mine ? `${mine.name}: ` : ""}${on.length} game${on.length > 1 ? "s" : ""}${on.join() !== s.table.games.join() ? " from the next hand" : ""}`),
      before ? button("Undo", (e) => put(before, e.currentTarget, null), "link") : "",
      mine ? (mine.own ? button("Delete list", () => { keep(saved().filter((x) => x.name !== mine.name)); changed(); }, "link") : "") : saved().length < MOST ? button("Save this list", () => ask(on, { ...s.table.names }), "link") : "");
  }
  function ask(games, names) {
    const name = el("input", { type: "text", maxlength: LONGEST, required: true, autocomplete: "off" }), error = el("p", { class: "error", role: "alert" });
    const form = el("form", {}, el("label", { class: "field" }, el("span", {}, "Name"), name), el("p", { class: "note" }, "It stays in this browser, for your next table too."), error, el("button", { class: "btn white wide" }, "Save"));
    form.onsubmit = (e) => {
      e.preventDefault();
      const said = name.value.trim();
      if (!said) return;
      if (READY.some(([n]) => n === said) || said === "Favourites") { error.textContent = "There is a list with that name."; return; }
      if (!keep([...saved().filter((x) => x.name !== said), { name: said, games, names }])) { error.textContent = "This browser does not keep it."; return; }
      d.close(); changed();
    };
    const d = dialog("Save this list", form);
    name.focus();
  }
  return { node: el("div", {}, strip, line), draw };
}
