// What the poker table shows of the craps table beside it (craps.js): one line in the Games tab, and one notice when somebody opens it.
import { el } from "./panel.js";
import { num } from "./money.js";

const open = (s) => (s.craps && !s.craps.over ? s.craps : null);

export function crapsDoor() {
  const words = el("small"), link = el("a", { class: "set go", href: `${location.pathname.replace(/\/$/, "")}/craps` }, el("b", {}, "Crapless craps", words)), node = el("div", {}, el("h3", {}, "Beside the game"), el("div", { class: "block" }, link));
  return { node, update(s) {
    const g = open(s);
    node.hidden = !s.table.craps || !g && !!s.you.watching;
    words.textContent = !g ? "Nobody is the bank. You could be." : g.bank === s.you.id ? "You are the bank" : `${g.bank_name} is the bank, max bet ${num(g.max_bet)}`;
  } };
}

/** The notice, or nothing. was: the state before, none when the page has just come. */
export function crapsNews(was, s) {
  const g = open(s);
  return was && g && g.bank !== s.you.id && open(was)?.game !== g.game ? `${g.bank_name} opened a craps table. You find it under Games.` : "";
}
