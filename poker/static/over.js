// The game is over: what everybody won or lost, who pays whom, and the way to the next table. In place of the table, and for somebody who left before the end in place of the door.
import { button, byNet, copy, el, ledgerText, settleList } from "./panel.js";
import { num, signed } from "./money.js";

export const isOver = (s) => !!s?.done?.over;
export const dayOf = (at) => new Date(at).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
/** Their own result, over all their lines. */
export const ownNet = (done) => done.ledger.filter((r) => done.you.includes(r.person)).reduce((n, r) => n + r.net, 0);

/** d: {title, at, ledger, payments, you: ids of one's own lines}. No ledger: somebody who only watched.
 *  now, send: as in settleList(). actions: [label, onclick, class] below it all. */
export function overPage({ title, at, ledger, payments, you = [], now, send, actions = [] }) {
  const head = [el("h1", {}, "Game over"), el("p", { class: "when" }, `${title}, ${dayOf(at)}`)], end = el("div", { class: "ends" }, actions.map(([label, fn, cls = ""]) => button(label, fn, `btn wide ${cls}`)));
  if (!ledger) return [...head, el("p", { class: "note" }, "The results are there for those who played."), end];
  const nets = byNet(ledger).map((r) => el("li", { class: you.includes(r.person) ? "own" : null },
    el("span", {}, el("b", {}, r.name), r.person !== "rake" && ledger.some((x) => x.stack) && el("small", {}, `in ${num(r.bought_in)}, out ${num(r.stack)}`)), el("b", {}, r.person === "rake" ? num(r.stack) : signed(r.net))));
  return [...head, el("ul", { class: "nets" }, nets), el("h3", {}, "Settle up"), ...settleList({ ledger, payments, now, send }),
    ledger.some((r) => r.person === "rake") && el("p", { class: "note" }, "The rake is nobody's at the table. Agree on who keeps it."),
    button("Copy", () => copy(ledgerText({ table: { title }, ledger, payments }, at), "Results copied."), "btn wide"), end, el("p", { class: "note" }, "This link shows the results for 30 days.")].filter(Boolean);
}
