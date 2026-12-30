// The picker of a game: whole games on top, one press each, and under them what the one that is on is made of, to change it into any other. What goes together is asked of mix.js.
// The games of tonight are in sight at once and stay where they are while it is open: a grid of four, kind by kind (KINDS in games.js). With many on, those that shortlist.js puts first, and in the row "All games" the others: pressed, they come in its place. The one that is on says in one line what it is, and there its number of cards is picked.
// A family (Omaha with 4, 5 or 6 cards) is one tile that opens on the one of it that was dealt last from here. Where words make the difference the tile keeps the name of the family (SOHE, Auction). What will be dealt stands beside the choices. What a game is made of takes the place of the grid after "Build a game". There, on a phone, the four groups are tabs that say what is chosen in them, so it is never a wall of buttons and never moves; with room they stand under each other.
import { FACTS, KINDS as PLACES, kindOf as placeOf } from "./games.js";
import { entries, headOf, pressed } from "./families.js";
import { dropOwn, isTwo, keyOf, maybeShort, orderOf, ownGames, ownOf, playersOf, press, recipeOf, saveOwn, sentenceOf, shape, tooMany, withDouble } from "./mix.js";
import { RANDOM, button, calledHere, dialog, el, gameName, run, shortName, spokenName } from "./panel.js";
import { isTeam } from "./recipes.js";
import { pic } from "./menu.js";
import { STAR, starred, stars } from "./likes.js";
import { shortOf } from "./shortlist.js";

const ORDER = Object.keys(FACTS), FEW = 8, WITH = { Omahabac: "Bacc", Omahajack: "Jack", Drawmaha: "Draw", Drawmabacc: "Draw, bacc" }; // FEW: up to so many tiles need no headings. WITH: short enough for five in a line

// The words on the buttons. What they are called in recipes.js, and in which order they stand.
const KINDS = [["holdem", "Hold'em", [["holdem", "2 cards"], ["pineapple", "3, toss one"], ["irish", "4, toss two"]]], ["omaha", "Omaha", [["omaha4", "4 cards"], ["omaha5", "5 cards"], ["omaha6", "6 cards"]]], ["both", "Both", [["sohe4", "2 + 4 cards"], ["sohe5", "2 + 5 cards"]]]];
const ROWS = { Pot: [["parts", "low", "Low"], ["parts", "five", "Best five"], ["parts", "bacc", "Baccarat"], ["parts", "jack", "Blackjack"], ["parts", "most", "High points"], ["parts", "fewest", "Low points"]],
  Board: [["board", "row", "Normal"], ["board", "nine", "Tic Tac"], ["board", "sixteen", "Tesseract"], ["board", "dice", "Dice"], ["two", "two", "Two boards"]],
  Extra: [["steps", "draw", "Draw"], ["steps", "pass", "Pass cards"], ["steps", "auction", "Auction"], ["steps", "team", "Teams"], ["limit", "no", "No limit"]] };
export const LABEL = { omaha: "Omaha", holdem: "Hold'em", ...Object.fromEntries(Object.values(ROWS).flat().map(([, id, label]) => [id, label])) };
/** What the pot is split between, in words. */
export const potOf = (r) => `The pot: ${r.parts.map((p) => LABEL[p]).join(", ")}.`;
const SHARE = ["", "", "Halves", "Thirds", "Quarters", "Fifths"];
const kindOf = (r) => KINDS.find(([, , L]) => L.some(([c]) => c === r.cards));
/** What each group says while it is shut. */
const SAYS = { Cards: (r) => `${kindOf(r)[1]} ${{ holdem: "", sohe4: "2+4", sohe5: "2+5" }[r.cards] ?? r.cards.slice(-1).replace("e", "3")}`, Pot: (r) => SHARE[r.parts.length] || LABEL[r.parts[0]], Board: (r) => (isTwo(r) ? (shape(r) === "row" ? "Two" : `2 ${LABEL[shape(r)]}`) : LABEL[r.board]),
  Extra: (r) => (r.steps.length > 1 ? `${r.steps.length} on` : r.steps.length ? LABEL[r.steps[0]].split(" ")[0] : "None") };
export const nameOf = (r) => { const o = orderOf(r); return o.game in FACTS ? shortName(o.game) + (o.double ? ", two boards" : "") : ownOf(r)?.name || calledHere(o.game) || "Your mix"; };
/** May this person put a game together where they pick theirs? The host says so for the table. The server asks the same, see _builds in poker/menu.py. */
export const mayBuild = (s) => s.table.build === "all" || s.table.build === "host" && s.you.can.includes("docket");
/** Why this cannot be dealt at this table now, or nothing. t: {games, double, build}. A mix comes on the list with its first deal, a game with a name is the host's to put on. */
export function blocked(r, t, players = null) {
  const o = orderOf(r, t.double, t.games);
  return tooMany(r, players) ? isTeam(r) ? "For 4 or 6 players" : `Enough for ${playersOf(r)} players` : !t.games.includes(o.game) && (!t.build || o.game in FACTS) ? "Not on tonight" : o.double && !t.double ? "Two boards are off tonight" : "";
}
/** What the host can do about a game that is off, where they build one. */
export const askFor = (send, now) => (id) => (now().you.can.includes("docket") ? button("Put it on", (e) => run(send("docket", { games: [id], on: true }), e.currentTarget), "link") : "");

/** pick({game, double}, recipe, how): what is on now, as it is sent; a round with a bank has no recipe, and `how` says if a whole game was pressed. ask(id): see askFor. changed(): own games were saved or deleted.
 *  draw({games, usual, banks, corner, random, flat, says, on, two, build, players, option, twice}): the games of tonight, what is played most (menu.usual of the state), the rounds of their own (a bank, open-face), what stands on the tile of one of those, if Random is one of the tiles, no headings where there is little room, words in place of what the game is, the one that is on, if it may be changed into any other (build; without it there are only the games of tonight, and the sizes of a family), how many play, if the table has the Double board, and if a hand may be run twice. */
export function mountBuilder({ pick, ask = () => "", changed = () => {}, numbered = false }) {
  const grid = el("div", { class: "grid", role: "group", "aria-label": "Games" }), tabs = el("div", { class: "mix-tabs", role: "group", "aria-label": "Change it" }), rows = el("div", { class: "mix-rows" });
  const make = (yes) => { making = yes; if (yes && !whole) put(r); paint(); changed(); [...node.querySelectorAll(yes ? ".mix-tabs button, .mix-rows button" : ".grid [aria-pressed=true]")].find((b) => b.checkVisibility())?.focus(); };
  const back = button("All games", () => make(false), "link"), node = el("div", { class: "builder" }, grid, tabs, rows), told = el("div", { class: "told", role: "status" });
  let now = null, r = recipeOf("nlhe"), whole = true, open = "Cards", faces = {}, tiles = [], quiet = 0, why = "", drawn = "", making = false;
  let of = "", first = null, more = false; // the games it was settled for, the entries that stand first, and whether the others are there too. Settled once, so that no tile moves under a finger
  const makes = () => making && !!now.build;
  const say = (words) => { clearTimeout(quiet); why = words; if (words) quiet = setTimeout(() => { why = ""; paint(); }, 6000); };
  const put = (next, how) => { r = next; whole = true; say(""); pick(order(), r, how); };
  const order = () => orderOf(r, now.option, now.games);
  const tryIt = (group, t) => press(r, group, t, now.players);
  function toggle(group, t) {
    if (group === "limit") t = r.limit === "no" ? "pot" : "no";
    const got = tryIt(group, t);
    if (got.why) { say(got.why); paint(); } else put(got.recipe);
  }
  const choose = (x) => { if (x.r) put(x.r, "whole"); else { whole = false; say(""); pick({ game: x.id, double: false }, null, "whole"); } };
  const chip = (group, t, label, on, dim, act = () => toggle(group, t)) => el("button", { type: "button", "data-t": t, "aria-pressed": String(!!on), class: dim ? "dim" : "", onclick: act }, label);
  /** Another kind of cards: with five for the Omaha part if there were five. */
  const kind = (id, L) => chip("cards", `k-${id}`, KINDS.find(([k]) => k === id)[1], whole && kindOf(r)[0] === id, false, () => kindOf(r)[0] !== id && toggle("cards", (L.find(([c]) => r.cards.endsWith("5") && c.endsWith("5")) || L[0])[0]));
  const place = (id) => (ORDER.includes(id) ? ORDER.indexOf(id) : ORDER.length), isMade = () => !now.games.includes(orderOf(r, now.option, now.games).game);
  /** The others come in the place of the row. Those that stand there already stay. */
  function showAll() {
    const had = grid.contains(document.activeElement);
    more = true;
    paint();
    const L = grid.querySelectorAll(".others .tile");
    L[L.length - 1]?.scrollIntoView({ block: "nearest" });
    if (had) L[0]?.focus({ preventScroll: true });
  }
  function paint() {
    const focus = (node.contains(document.activeElement) || told.contains(document.activeElement)) && document.activeElement.dataset.t, key = whole ? keyOf(r) : now.on, one = entries([...now.games].sort((a, b) => place(a) - place(b)));
    const all = [...one.map((e) => ({ head: headOf(e.games[0]), id: (faces[headOf(e.games[0])] = e.games.includes(now.on) ? now.on : faces[headOf(e.games[0])] || pressed(e)), r: recipeOf(e.games[0]), name: e.what === "With" ? e.name : "" })), ...(now.build ? ownGames() : []).filter((x) => !now.games.includes(keyOf(x.recipe))).map((x) => ({ id: keyOf(x.recipe), r: x.recipe, name: x.name })), ...(now.banks || []).map((id) => ({ id }))].map((x) => ({ ...x, r: x.r && recipeOf(x.id), kind: x.id in FACTS ? placeOf(FACTS[headOf(x.id)]) : "own" }));
    const heads = one.map((e) => headOf(e.games[0])), at = headOf(key || "");
    if (of !== heads.join()) { of = heads.join(); first = shortOf(heads, { on: at, own: ownGames().map((x) => keyOf(x.recipe)), stars: stars() || [], usual: now.usual }); }
    if (heads.includes(at) && !first.has(at)) more = true; // chosen somewhere else, in the rules or with the toggles
    const others = all.filter((x) => x.head && !first.has(x.head));
    const kinds = PLACES.map(([id, label]) => [label, all.filter((x) => !others.includes(x)).filter((x) => x.kind === id)]).map(([label, L]) => [L.some((x) => x.id === "ofc") ? (L.length > 1 ? "Other" : "Open-face") : label, L]).filter(([, L]) => L.length);
    tiles = [...kinds.flatMap(([, L]) => L), ...(more ? others : [])];
    const tile = (x) => { const i = tiles.indexOf(x), c = now.corner?.[x.id], name = x.name || spokenName(x.id); return el("button", { type: "button", class: `tile${name.length > 19 ? " long" : ""}`, "data-t": `q-${x.id}`, "data-id": x.id, title: c?.title || x.name || gameName(x.id), disabled: !!c?.off, "aria-pressed": String(x.id === key), onclick: () => choose(x) },
      el("b", {}, name), starred(x.id) ? pic(STAR) : "", c ? el("small", {}, c.text) : "", numbered && !c?.off && (x.kind === "bank" ? el("kbd", {}, x.id === "ofc" ? "O" : "JK"[now.banks.indexOf(x.id)]) : i < 9 ? el("kbd", {}, String(i + 1)) : "") || ""); };
    const last = [now.random ? el("button", { type: "button", class: "tile random", "data-t": "random", title: "Any game that is on tonight, drawn just before the deal", "aria-pressed": String(now.on === RANDOM && !whole), onclick: () => choose({ id: RANDOM }) }, el("b", {}, "Random"), numbered ? el("kbd", {}, "R") : "") : "",
      now.build ? el("button", { type: "button", class: "tile own", "data-t": "own", title: "Starts with the game that is chosen", onclick: () => make(true) }, el("b", {}, "Build a game")) : ""];
    const group = ([label, L], more) => el("div", { class: `kind${L[0].kind === "bank" ? " banks" : ""}`, role: "group", "aria-label": label }, el("h4", {}, label), L.map(tile), more);
    grid.classList.toggle("few", tiles.length <= FEW || !!now.flat);
    const lines = (n) => Math.ceil(n / 4), shown = tiles.length + last.filter(Boolean).length;
    const row = others.length && !more ? el("button", { type: "button", class: `allgames${lines(shown + others.length) - lines(shown) > 1 ? " two" : ""}`, "data-t": "all", "aria-expanded": "false", onclick: showAll }, el("b", {}, "All games"), el("small", {}, others.map((x) => (x.name || spokenName(x.id)).replaceAll(" ", "\u00a0")).join(", ")), numbered ? el("kbd", {}, "0") : "", el("i", { class: "chev" })) : "";
    grid.replaceChildren(...kinds.map((k, i) => group(k, i === kinds.length - 1 ? last : "")), ...(row ? [row] : others.length ? [el("div", { class: "kind others", role: "group", "aria-label": "More" }, el("h4", {}, "More"), others.map(tile))] : []));
    const on = (group, t) => whole && (group === "two" ? isTwo(r) : group === "board" ? shape(r) === t : group === "limit" ? r.limit === t : r[group].includes(t));
    tabs.replaceChildren(...["Cards", "Pot", "Board", "Extra"].map((id) => el("button", { type: "button", "data-t": `tab-${id}`, "aria-pressed": String(id === open), onclick: () => { open = id; paint(); } }, id, el("small", {}, whole ? SAYS[id](r) : "-"))));
    node.classList.toggle("plain", !makes());
    if (makes()) rows.replaceChildren(el("div", { class: `row cards${open === "Cards" ? " on" : ""}`, role: "group", "aria-label": "Cards" }, el("span", {}, "Cards"), el("div", {}, KINDS.map(([id, , L]) => kind(id, L))), el("div", {}, kindOf(r)[2].map(([c, label]) => chip("cards", c, label, whole && r.cards === c)))),
      ...Object.entries(ROWS).map(([id, L]) => el("div", { class: `row${open === id ? " on" : ""}`, role: "group", "aria-label": id }, el("span", {}, id), el("div", {}, L.map(([group, t, label]) => chip(group, t, label, on(group, t), !on(group, t) && tryIt(group, t).why))))));
    told.classList.toggle("short", !makes());
    if (!makes()) {
      rows.replaceChildren();
      const e = whole && !isMade() && one.find((x) => x.sizes.length && x.games.includes(now.on)), k = r && whole ? FACTS[orderOf(r).game]?.kin || `${sentenceOf(r)} ${potOf(r)}` : FACTS[now.on]?.kin;
      const words = now.says || (now.on === RANDOM && !whole ? "Drawn just before the deal." : e ? e.says : `${whole && isTwo(r) ? "Two boards, half the pot on each." : k}${whole && maybeShort(r, now.players, now.twice) ? " Discards can come back." : ""}`);
      told.replaceChildren(el("p", {}, e && !now.says ? [el("b", {}, (e.games[0] === now.on ? shortName : spokenName)(now.on)), el("span", {}, ` ${words}`)] : words), e && !now.says ? el("div", { class: `gm-sizes${e.what === "With" ? " words" : ""}`, role: "group", "aria-label": e.title }, e.sizes.map(([label, id]) => el("button", { type: "button", "data-t": id, "aria-pressed": String(id === now.on), title: gameName(id), onclick: () => put(recipeOf(id)) }, e.sizes.length > 4 && WITH[label] || String(label)))) : "");
      focus && (node.querySelector(`[data-t="${focus}"]`) || told.querySelector(`[data-t="${focus}"]`))?.focus();
      return;
    }
    const kept = whole && ownOf(r), named = !whole || orderOf(r).game in FACTS;
    told.replaceChildren(el("p", { class: "name" }, el("b", {}, whole ? nameOf(r) : shortName(now.on)), whole ? el("small", {}, isTeam(r) ? "4 or 6 players" : `2 to ${playersOf(r)} players`) : "", whole && !now.games.includes(order().game) && order().game in FACTS ? ask(order().game) : "", named ? "" : button(kept ? "Edit" : "Save", () => askName(r, () => { paint(); changed(); }), "link"), back),
      el("p", { class: why ? "why" : "" }, why || (now.on === RANDOM ? "Drawn just before the deal." : named ? `${FACTS[whole ? orderOf(r).game : now.on]?.kin || ""}${whole && isTwo(r) ? " Two boards, half the pot on each." : ""}` : `${sentenceOf(r)} ${potOf(r)}`) + (!why && whole && maybeShort(r, now.players, now.twice) ? " Discards can come back." : "")));
    if (focus) node.querySelector(`[data-t="${focus}"]`)?.focus();
  }
  return {
    node, told,
    /** Are the toggles there? */
    get making() { return makes(); },
    get recipe() { return whole ? r : null; },
    draw(next) {
      now = next;
      const at = recipeOf(next.on);
      whole = !!at || next.on === keyOf(r);
      if (at && (next.on !== order().game || !!next.two !== order().double)) r = next.two ? withDouble(at) : at; // chosen somewhere else
      const sign = JSON.stringify([next, r, ownGames(), stars()]);
      if (sign !== drawn) { drawn = sign; paint(); }
    },
    reset() { drawn = ""; making = false; open = "Cards"; faces = {}; of = ""; more = false; node.scrollTop = 0; say(""); },
    toggle,
    /** 1 to 9: the first whole games, again for the next number of cards. 0: the others too. */
    key(k) {
      if (k === "0" && !makes() && grid.querySelector(".allgames")) { showAll(); return true; }
      const x = /^[1-9]$/.test(k) && tiles[k - 1];
      if (x && !now.corner?.[x.id]) { if (x.id === (whole ? keyOf(r) : now.on)) step(1); else choose(x); }
      return !!x;
    },
    step,
  };
  function step(by) {
    if (!whole) return false;
    if (!makes()) {
      const L = entries(now.games).find((e) => e.games.includes(now.on))?.games || [];
      if (L.length > 1) put(recipeOf(L[(L.indexOf(now.on) + by + L.length) % L.length]));
      return true;
    }
    const L = kindOf(r)[2].map(([c]) => c);
    toggle("cards", L[(L.indexOf(r.cards) + by + L.length) % L.length]);
    return true;
  }
}
export function askName(r, done) {
  const own = ownOf(r), name = el("input", { type: "text", maxlength: 24, required: true, autocomplete: "off", value: own?.name || "" }), error = el("p", { class: "error", role: "alert" });
  const form = el("form", {}, el("label", { class: "field" }, el("span", {}, "Name"), name), el("p", { class: "note" }, "It stays in this browser."), error, el("button", { class: "btn white wide" }, "Save"), own ? button("Delete", () => { dropOwn(r); d.close(); done(); }, "btn wide redtext") : "");
  form.onsubmit = (e) => { e.preventDefault(); if (!name.value.trim()) return; if (!saveOwn(name.value, r)) { error.textContent = "This browser does not keep it."; return; } d.close(); done(); };
  const d = dialog(own ? "Your game" : "Name your game", form);
  name.focus();
}
