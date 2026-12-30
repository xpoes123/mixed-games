// The kind of a table: two short choices, the games (Hold'em, PLO, Mixed games) and the table (Normal, Home game). The list comes from the server, poker/presets.py.
//
// WHERE A TABLE IS MADE:   const kind = presetPick(games, moved)
//   games          gamesForm() of panel.js: this fills it and reads it
//   moved()        called when something was set from here: draw what depends on it, and call kind.tidy()
// Four parts, to be put anywhere, on the felt too, together or apart (kind.node holds them one under the other):
//   kind.choices   the two rows, .kinds2 > .seg > label > input + span, like the row of blinds
//   kind.lines     what counts for this kind and has no field on the form: the games, and what is on. Empty for a normal table with one game
//   kind.more      "Advanced", a <details> with everything. kind.lines open it. More can be appended to it
//   kind.node      all three
// Pick, read, set, remember:
//   kind.id        "holdem_normal", "mixed_home", ... and "" when it was put together by hand
//   kind.set(id)   as a press would
//   kind.called    the name for a line of text, "Hold'em" or "Mixed games, home game", and undefined when it was put together by hand
//   kind.settings  everything to send with POST /api/tables, but for the stakes, the names and the buy-in. kind.wrong: what is wrong with it, or nothing
//   kind.tidy()    after any change on the form. The first call fetches the list and picks what this browser made last, or mixed games as a home game. kind.ready: a promise for that
//   kind.remember() when the table is made: the next one starts with the same choices
//   kind.load(s)   start with these settings, all of them as a table has them, and not with a kind. kind.reset(): a kind after all
//
// IN THE HOST'S SETTINGS:  kindRows(words, use, custom), used by settings.js
import { gamesOf, kindOf, MENUS, pressed, SWITCHES } from "./lines.js";
import { presets } from "./net.js";
import { ask, button, dealersChoice, el, GAMES, menu, shortName, text } from "./panel.js";

let data = null;
/** The list, asked for once. Null without an answer: then everything is set line by line, as ever. */
const load = async () => (data ||= await presets().catch(() => null));
const ROWS = [["games", "Games"], ["tables", "Table"]], KEY = "poker.kind", FIRST = "mixed_home";
const ORDER = ["flips", "red_black", "openface", "straddle", "bomb_dice", "side_bets", "ofc", "craps", "build", "peel", "roll", "pay_to_see", "run_twice", "sweat", "throws"]; // of what a new table has beside its games

/** The host's: a press asks first and says what would change. `words(t)`: {key: [label, what it says]}. `use(settings)` sends them. `custom()`: to where it was put together. */
export function kindRows(words, use, custom) {
  const rows = ROWS.map(([, label]) => el("div", { class: "seg", role: "radiogroup", "aria-label": label })), node = el("div", { class: "kinds2", hidden: true }, rows);
  let t = null, ending = false;
  function press(to) {
    const change = pressed(data, t, to);
    if (!Object.keys(change).length) return;
    const was = words(t), will = words({ ...t, ...change }), name = to.games ? data.games[to.games] : data.tables[to.table];
    ask({ title: `${name}?`, body: "", ok: `Use ${name}`, onOk: () => use(change), fields: [
      el("dl", { class: "changes" }, Object.keys(change).map((k) => el("div", {}, el("dt", {}, was[k][0]), el("dd", {}, el("s", {}, was[k][1]), " ", will[k][1])))),
      ending && "side" in change && el("p", { class: "note" }, "The round that is on is paid first."),
      el("p", { class: "note" }, "Blinds, chips and time do not change.")].filter(Boolean) });
  }
  const one = (name, value, onclick) => el("button", { type: "button", role: "radio", value, onclick }, name);
  return {
    node,
    /** What makes this table another than its kind: the keys. */
    differs: (now) => (data ? kindOf(data, now).differs : []),
    /** `now`: the settings as they will be with the next hand. `round`: a side game is on. `loaded()`: the list has come. */
    update(now, round, loaded) {
      t = now; ending = round;
      if (!data) return void load().then((got) => { if (got && t) { this.update(t, ending); loaded?.(); } });
      if (!rows[0].children.length) {
        rows[0].append(...Object.entries(data.games).map(([id, name]) => one(name, id, () => press({ games: id }))));
        rows[1].append(...Object.entries(data.tables).map(([id, name]) => one(name, id, () => press({ table: id }))), one("Custom", "", custom));
      }
      const { games, table } = kindOf(data, t);
      for (const b of rows[0].children) b.setAttribute("aria-checked", String(b.value === games));
      for (const b of rows[1].children) b.setAttribute("aria-checked", String(b.value === (table || "")));
      rows[1].lastChild.hidden = !!table;
      node.hidden = false;
    },
  };
}

/** Where a table is made: see the top of this file. */
export function presetPick(games, moved) {
  const rows = ROWS.map(([, label]) => el("div", { class: "seg", role: "group", "aria-label": label })), choices = el("div", { class: "kinds2", hidden: true }, rows);
  // What the form of the games has no field for: as in the host's settings, which has it all. Games that take money by themselves wait for the table, where everybody is asked.
  const switches = ["straddle", "flips", "red_black", "openface", "craps", "side_bets", "run_twice", "roll", "sweat", "pay_to_see", "throws"].map((key) => {
    const [label, on, off] = SWITCHES[key] || [{ flips: "Flips", red_black: "Red or black" }[key], true, false], input = el("input", { type: "checkbox", role: "switch", class: "switch" });
    return { key, label, node: el("label", { class: "set" }, el("b", {}, label), input), get value() { return input.checked ? on : off; }, set value(v) { input.checked = v === on; } };
  });
  const menus = ["build", "bomb_dice", "peel", "ofc"].map((key) => { const [label, ...values] = MENUS[key], pick = menu(values); return { key, label, node: el("label", { class: "set" }, el("b", {}, label), pick.node), get value() { return pick.value; }, set value(v) { pick.value = v; } }; });
  const time = menu([[15, "15 seconds"], [30, "30 seconds"], [60, "1 min"], [null, "No limit"]], (n) => `${n} seconds`), all = [...menus, ...switches], by = Object.fromEntries(all.map((x) => [x.key, x]));
  time.value = 30;
  const every = button("All games", () => { games.games = Object.keys(GAMES); touched = true; moved(); }, "link");
  const rest = el("div", { class: "block", hidden: true }, el("label", { class: "set" }, el("b", {}, "Time to act"), time.node), ORDER.map((k) => by[k].node));
  const more = el("details", { open: true, class: "advanced" }, el("summary", {}, "Advanced"), every, games.node, rest);
  const line = (label, to) => { const value = el("span"); return { value, node: el("button", { type: "button", class: "set go", hidden: true, onclick: () => { more.open = true; to().scrollIntoView({ block: "start" }); } }, el("b", {}, label), value) }; };
  const list = line("Games", () => more), on = line("Also on", () => (dealersChoice(games) ? games.node.lastElementChild.previousElementSibling : rest)), lines = el("div", { class: "block" }, list.node, on.node);
  let from = {}, asked = null, touched = false, loaded = false, last = FIRST, own = []; // own: games of the table before that were put together there. This form has no boxes for them, so they stay until other games are picked
  more.addEventListener("change", () => { touched = true; moved(); });
  const chosen = () => { const now = [...games.games, ...own]; return from.games?.length === now.length && now.every((g) => from.games.includes(g)) ? from.games : now; }; // unchanged: in its own order
  const picked = () => ({ ...from, ...(data && Object.fromEntries(all.map((x) => [x.key, x.value]))), games: chosen(), choice: games.choice, bomb: games.bomb || 0, double: games.double, house: games.house });
  function put(s, late) {
    from = { ...from, ...s };
    const t = { ...picked(), ...s };
    for (const x of all) if (x.key in t) x.value = t[x.key];
    if (!late) games.set(t.games, t.choice, t.bomb, t.double, t.house, s.draw ?? games.draw, s.even ?? games.even);
    if (s.games) own = late ? [] : s.games.filter((g) => !games.games.includes(g));
    if ("act_seconds" in s) time.value = s.act_seconds;
    moved();
  }
  const full = () => ({ ...picked(), games: chosen().length ? chosen() : ["nlhe"] });
  const press = (to) => { last = to.games ? `${to.games}_${kindOf(data, full()).near}` : `${gamesOf(full())}_${to.table}`; put(pressed(data, full(), to)); };
  const start = () => load().then((got) => {
    if (!got) return;
    const one = (name, value, label, to) => el("label", {}, el("input", { type: "radio", name, value, onchange: to }), el("span", {}, label));
    rows[0].append(...Object.entries(got.games).map(([id, name]) => one("kind-games", id, name, () => press({ games: id }))));
    rows[1].append(...Object.entries(got.tables).map(([id, name]) => one("kind-table", id, name, () => press({ table: id }))), one("kind-table", "", "Custom", () => {}));
    choices.hidden = false;
    let known; try { known = localStorage.getItem(KEY); } catch { /* storage blocked */ }
    if (Object.hasOwn(got.presets, known || "")) last = known;
    rest.hidden = false;
    if (!touched) more.open = false;
    if (loaded) return moved();
    put(got.presets[last].settings, touched); // the list came late, and what was set by hand stays
  });
  const kind = {
    choices, lines, more, node: el("div", { class: "kinds" }, choices, lines, more),
    get id() { if (!data) return ""; const { games: g, table } = kindOf(data, full()); return table ? `${g}_${table}` : ""; },
    get called() { if (!kind.id) return undefined; const { games: g, table } = kindOf(data, full()); return table === "normal" ? data.games[g] : `${data.games[g]}, ${data.tables[table].toLowerCase()}`; },
    get ready() { return asked ||= start(); },
    get wrong() { return own.length && !games.games.length ? "" : games.wrong; },
    load(s) { loaded = true; from = {}; put(s); },
    reset() { loaded = false; from = {}; time.value = 30; if (data) put(data.presets[last].settings); },
    set(id) { if (data?.presets[id]) { last = id; put(data.presets[id].settings); } },
    get settings() { return { ...picked(), act_seconds: time.value }; },
    remember() { try { localStorage.setItem(KEY, kind.id || last); } catch { /* storage blocked: the next one starts as the first did */ } },
    tidy() {
      asked ||= start();
      const t = full(), dealer = dealersChoice(games), many = t.games.length > 1;
      by.bomb_dice.node.hidden = !dealer || !t.bomb; by.side_bets.node.hidden = !t.house; by.build.node.hidden = !dealer && by.build.value === "off";
      if (!data || choices.hidden) return;
      const { games: g, table } = kindOf(data, t);
      for (const r of rows[0].querySelectorAll("input")) r.checked = r.value === g;
      for (const r of rows[1].querySelectorAll("input")) r.checked = r.value === (table || "");
      rows[1].lastChild.hidden = !!table;
      // What is on beside plain poker. What every table has unless somebody says no is left out.
      const plain = data.presets[`${g}_normal`].settings, names = [t.choice === "random" ? "Random games" : dealer && "Dealer\u2019s choice", t.bomb && t.choice !== "off" && "bomb pots", t.double && "two boards", t.house && "the bank",
        { stand: "stand-up", squid: "squid" }[t.side], t.bounty_card && "bounty card", t.hot_streak && "hot streak", t.rake && "rake", // only from a table before: they have no field here, and pressing a kind ends all but the rake
        ...ORDER.map((k) => by[k]).filter((x) => !x.node.hidden && x.value !== plain[x.key]).map((x) => ({ openface: "open-face", craps: "craps", roll: "roll for the call", bomb_dice: "dice bombs", straddle: "straddles", side_bets: "side bets", run_twice: "never run twice", sweat: "folded see no cards", throws: "no emotes" }[x.key] || x.label.toLowerCase()))].filter(Boolean);
      const first = (words) => words.replace(/^./, (c) => c.toUpperCase());
      list.node.hidden = g !== "mixed"; on.node.hidden = !names.length; lines.hidden = list.node.hidden && on.node.hidden;
      text(list.value, t.games.length > 3 ? `${t.games.length} of ${Object.keys(GAMES).length}` : t.games.map((x) => shortName(x)).join(", "));
      text(on.value, first(names.length > 3 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(", ")));
      every.hidden = !many;
    },
  };
  return kind;
}
