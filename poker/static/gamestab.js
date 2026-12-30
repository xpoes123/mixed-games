// The Games tab of the panel, "On tonight": what is on besides the pots, what it costs and whether you are in, and under it the list of all games.
import { extras } from "./extras.js";
import { matchDoor } from "./facedoor.js";
import { crapsDoor } from "./crapsdoor.js";
import { gamesView } from "./gameslist.js";
import { askFlip, askPick, button, canPick, el, keyed, sideRow } from "./panel.js";

export function gamesTab(send, now, settings) {
  const pick = button("Pick your game", () => askPick(send, now), "btn wide"), more = el("div", { class: "block" }), games = gamesView(send, now), match = matchDoor(), craps = crapsDoor();
  const extra = el("div", {}, el("h3", {}, "Extras"), more), change = button("Change the extras", () => settings("extras"), "btn wide"), head = el("h3", {}, "Games"), ask = el("p", { class: "note" }, "Something you miss? Ask the host.");
  /** A line of what is on. For the host it opens the setting, and Back leads here again. A flip is started right here. */
  const about = (open, key) => {
    const name = document.createTextNode(""), says = el("small"), price = el("span"), start = key === "flips" && button("", () => askFlip(send, now), "btn small");
    const row = el(open ? "button" : "div", open ? { type: "button", class: "set go about", onclick: open } : { class: "set about" }, el("b", {}, name, says), price, !open && start);
    return { node: open && start ? el("div", { class: "flipline" }, row, start) : row, set(x) {
      if (start) { start.hidden = !now().you.can.includes("flip_start"); start.textContent = now().you.can.includes("flip_ok") ? "Start one" : "Propose one"; }
      name.data = x.name; says.textContent = x.says; price.textContent = x.price;
    } };
  };
  return {
    node: el("div", {}, pick, match.node, extra, change, head, games.node, ask, craps.node),
    update(s) {
      const mine = (x) => s.you.sides?.find((y) => y.terms === x.key), asked = (s.you.sides || []).map((y) => ({ key: y.terms, game: y.terms.split(":")[0] })); // also what only starts with the next hand
      const on = [...asked, ...extras(s.table, s.people.filter((p) => !p.left).length).filter((x) => !asked.some((y) => y.game === x.game))], host = s.you.can.includes("settings");
      pick.hidden = !canPick(s);
      extra.hidden = !on.length;
      change.hidden = !host;
      ask.hidden = host;
      keyed(more, on, (x) => x.key + (host ? "!" : ""), (x) => { const m = mine(x), open = host && (() => settings(x.game || x.key)); if (!m) return about(open, x.key); const row = sideRow(send, now, m.terms, open); return { node: row.node, set: (y) => row.set(mine(y)) }; });
      games.update(s);
      match.update(s);
      craps.update(s);
    },
    /** Straight to the list of games: above it stands what is on besides them. */
    list() { head.scrollIntoView({ block: "start" }); },
  };
}
