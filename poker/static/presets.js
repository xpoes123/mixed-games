// Simple, Home game, Everything: one choice for the whole table, in the host's settings and where a table is made. The list comes from the server.
import { presetOf, turns } from "./lines.js";
import { presets } from "./net.js";
import { ask, el, text } from "./panel.js";

let data = null;
/** The list, asked for once. Null without an answer: then everything is set line by line, as ever. */
const load = async () => (data ||= await presets().catch(() => null));

/** The host's: a row for each, and what a press would change before anything does. `words(t)`: {key: [label, what it says]}. `use(settings)` sends them. */
export function presetRows(words, use) {
  const label = el("span"), rows = el("div", { class: "seg ways", role: "radiogroup", "aria-label": "Kind of table" }), node = el("div", { hidden: true }, el("h3", {}, "Kind of table", label), rows);
  let t = null, ending = false;
  function press(id) {
    const { name } = data.presets[id], change = turns(data, id, t);
    if (!Object.keys(change).length) return;
    const was = words(t), will = words({ ...t, ...change });
    ask({ title: `${name}?`, body: data.presets[id].says, ok: `Use ${name}`, onOk: () => use(change), fields: [
      el("dl", { class: "changes" }, Object.keys(change).map((k) => el("div", {}, el("dt", {}, was[k][0]), el("dd", {}, el("s", {}, was[k][1]), " ", will[k][1])))),
      ending && "side" in change && el("p", { class: "note" }, "The round that is on ends, and everybody gets back what was set aside."),
      el("p", { class: "note" }, "Blinds, chips and time stay as they are.")].filter(Boolean) });
  }
  return {
    node,
    /** `now`: the settings as they will be with the next hand. `round`: a side game is on. */
    update(now, round) {
      t = now; ending = round;
      if (!data) return void load().then((got) => { if (got && t) this.update(t, ending); });
      if (!rows.children.length) rows.append(...Object.entries(data.presets).map(([id, p]) => el("button", { type: "button", class: "preset", role: "radio", value: id, title: p.says, onclick: () => press(id) }, p.name)));
      const on = presetOf(data, t);
      for (const b of rows.children) b.setAttribute("aria-checked", String(b.value === on));
      text(label, on ? "" : "Custom");
      node.hidden = false;
    },
  };
}

/** Where a table is made: one row, and `games` (the form of panel.js) behind "Advanced". `moved()`: something was set from here. */
export function presetPick(games, moved) {
  const seg = el("div", { class: "seg", role: "group", "aria-label": "Kind of table" }), note = el("p", { class: "note" });
  const kind = el("fieldset", { hidden: true }, el("legend", {}, "Kind of table"), seg, note), more = el("details", { open: true, class: "advanced" }, el("summary", {}, "Advanced"), games.node);
  let from = {}, asked = false, touched = false;
  games.node.addEventListener("change", () => (touched = true));
  const picked = () => ({ ...from, games: games.games, choice: games.choice, bomb: games.bomb || 0, double: games.double, house: games.house });
  function set(id) {
    const s = from = data.presets[id].settings;
    games.set(s.games, s.choice, s.bomb, s.double, s.house);
    moved();
  }
  const start = () => load().then((got) => {
    if (!got) return;
    seg.append(...Object.entries(got.presets).map(([id, p]) => el("label", {}, el("input", { type: "radio", name: "kind", value: id, onchange: () => set(id) }), el("span", {}, p.name))));
    kind.hidden = false;
    if (touched) return moved(); // the list came late, and what was set by hand stays
    more.open = false;
    set("home");
  });
  return {
    node: el("div", { class: "kinds" }, kind, more),
    /** All that the table starts with. */
    get settings() { return picked(); },
    tidy() {
      if (!asked) { asked = true; start(); }
      if (!data) return;
      const on = presetOf(data, picked());
      for (const r of seg.querySelectorAll("input")) r.checked = r.value === on;
      const n = games.games.length;
      text(note, `${on ? data.presets[on].says : "Custom, as set under Advanced."} ${n} game${n === 1 ? "" : "s"}.`);
    },
  };
}
