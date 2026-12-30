// Buying chips: the sheet behind "Add chips", topping up by itself, and the host's limits, on their settings page and on the page for a new table.
import { amount, num } from "./money.js";
import { ask, askBankroll, boughtIn, button, CHIPS, chipsSay, el, field, free, leftToBuy, limitWords, MOST, myself, run, text, toast, usualStack } from "./panel.js";

const say = (message) => Object.assign(new Error("say"), { say: message });
const others = (s) => s.people.filter((p) => p.id !== s.you.id && !p.left);
/** Who has the most of the others, as it is seen now. The table works it out again when the chips come. */
const largest = (s) => others(s).reduce((a, b) => (b.stack > (a?.stack ?? 0) ? b : a), null);
const has = (s) => myself(s)?.stack ?? 0;
/** Up to what a stack may be bought here. */
const most = (s) => (s.table.buy_max ? Math.max(s.table.buy_max, s.table.match ? largest(s)?.stack ?? 0 : 0) : Infinity);
/** "400 to 2,000 here": the host's limits, or nothing. */
export const limits = (t) => (t.buy_min && t.buy_max ? `${num(t.buy_min)} to ${num(t.buy_max)}` : t.buy_min ? `${num(t.buy_min)} or more` : t.buy_max ? `Up to ${num(t.buy_max)}` : "");
/** May this stack still be bought up? Whoever has the most the host allows sees no button. */
export const mayAdd = (s) => s.you.can.includes("rebuy") && leftToBuy(s) !== 0 && has(s) < most(s);
/** What one press on Rebuy buys: 100 big blinds, within the host's limits and your own. */
export const usualRebuy = (s) => {
  const top = most(s) - has(s), want = Math.min(Math.max(usualStack(s), has(s) ? 0 : s.table.buy_min || 0), top > 0 ? top : Infinity);
  return Math.min(leftToBuy(s) || Infinity, want);
};
/** Why the host would be asked for these chips although they may be bought without: outside the limits. */
const outside = (s, n) => (has(s) + n > most(s) ? "more" : !has(s) && n < (s.table.buy_min || 0) ? "less" : "");

export function askAdd(send, now) {
  const s = now(), mine = s.table.host === s.you.id, left = leftToBuy(s), who = s.table.match && largest(s), gap = who ? who.stack - has(s) : 0;
  const asks = (n) => !mine && (n > free(s) || outside(s, n)), short = left !== null && has(s) === 0 && left < (s.table.buy_min || 0);
  const row = (label, n, fields) => {
    const node = el("button", { type: "button", class: "buys", onclick: async () => { if (await run(send("rebuy", { amount: n, ...fields }), node)) d.close(); } },
      el("b", {}, label, el("small", {}, asks(n) ? "The host is asked" : "")), el("span", {}, `+${num(n)}`));
    return node;
  };
  const fits = (n) => n > 0 && n <= MOST && (left === null || n <= left), usual = usualRebuy(s);
  const quick = [gap > 0 && fits(gap) && row(`Match ${who.name}`, gap, { match: true }), fits(usual) && !(usual === gap && s.table.match) && !(mine && outside(s, usual)) && row(usual === usualStack(s) ? "Buy-in" : usual + has(s) === most(s) ? "Up to the maximum" : "As much as you may", usual)].filter(Boolean);
  const input = el("input", { ...CHIPS, required: false, "aria-label": "Other amount", placeholder: "Other amount" }), about = el("p", { class: "note", role: "status" });
  const tell = () => {
    const n = amount(input.value), out = n > 0 && outside(s, n);
    text(about, short ? `The least here is ${num(s.table.buy_min)}, and your limit leaves ${num(left)}. Raise it below, or ask the host for less.`
      : out && mine ? `That is ${out} than your limits for this table allow. Set a stack by hand under Players.` : out ? `That is ${out} than the table allows, so the host is asked.` : n > 0 && asks(n) ? "The host is asked." : "");
    about.hidden = !about.textContent;
  };
  input.oninput = tell;
  tell();
  const line = [limits(s.table) && `${limits(s.table)} here.`, s.hand && !s.hand.done || s.house || s.ofc ? "They come with the next hand." : ""].filter(Boolean).join(" ");
  // Last and quiet: your limit, and the way to change it. After it this sheet comes back, with what may be bought then.
  const change = el("p", { class: "note yourlimit" }, `${limitWords(s)}. `, el("button", { type: "button", class: "link", "aria-label": "Change your limit", onclick: () => { d.close(); askBankroll(send, now, () => mayAdd(now()) && askAdd(send, now)); } }, "Change"));
  const d = ask({
    title: "Add chips", ok: "Add", body: line, fields: [el("div", { class: "block quicks" }, quick), input, about, s.you.can.includes("bankroll") && change].filter(Boolean),
    onOk: async () => {
      const n = amount(input.value);
      if (!(n > 0 && n <= MOST)) throw say(chipsSay());
      if (left !== null && n > left) throw say(`That makes ${num(boughtIn(s) + n)} in all, more than your limit. You can change it below.`);
      if (mine && outside(s, n)) throw say(about.textContent);
      await send("rebuy", { amount: n });
    },
  });
  const first = d.querySelector(".buys"); // no keyboard over the sheet on a phone
  if (first) first.focus();
}

/** What came of chips that were on their way, for the one who gets them, or nothing to say. */
export function boughtWords(b) {
  if (b.why === "top_up") return `Topped up by ${num(b.amount)}.`;
  if (b.amount === b.asked) return "";
  return b.amount ? `Added ${num(b.amount)}, not ${num(b.asked)}: the stacks have changed.` : "No chips added: your stack is large enough now.";
}

/** Topping up before a hand: off, back to an amount, or to the largest stack. */
export function topUpPage(send, now, done) {
  const to = el("input", { ...CHIPS, required: false }), toField = field("Back to", to), note = el("p", { class: "note" }), error = el("p", { class: "error", role: "alert" });
  const radios = [["off", "Off"], ["to", "To an amount"], ["match", "To the largest"]].map(([v, label]) => [el("input", { type: "radio", name: "topup", value: v, onchange: () => { tidy(); if (kind() !== "to") save(); else if (!to.value) to.value = num(usualStack(now())); } }), label]);
  const kind = () => radios.find(([r]) => r.checked)?.[0].value || "off", ok = button("Save", () => save(), "btn white wide");
  async function save() {
    const n = amount(to.value), k = kind();
    text(error, k === "to" && !(n > 0 && n <= MOST) ? chipsSay() : "");
    if (!error.textContent && await run(send("top_up", k === "to" ? { to: n } : k === "match" ? { match: true } : {}))) { toast("Saved."); if (k === "to") done(); }
  }
  const tidy = () => {
    const s = now();
    toField.hidden = ok.hidden = kind() !== "to";
    radios[2][0].parentNode.hidden = !s.table.match;
    text(note, kind() === "off" ? "" : `Before a hand, with what you may buy without asking${s.table.host === s.you.id ? "" : `, now ${num(free(s))}`}.`);
  };
  return {
    node: el("form", { onsubmit: (e) => { e.preventDefault(); save(); } }, el("div", { class: "seg", role: "group", "aria-label": "Top up" }, radios.map(([r, label]) => el("label", {}, r, el("span", {}, label)))), toField, note, error, ok),
    says: (s) => (!s.you.top_up ? "Off" : s.you.top_up.match ? "To the largest stack" : `To ${num(s.you.top_up.to)}`),
    set(s) {
      const u = s.you.top_up;
      for (const [r] of radios) r.checked = r.value === (!u ? "off" : u.match ? "match" : "to");
      if (u?.to) to.value = num(u.to);
      tidy();
    },
  };
}

/** The host's three: the least, the most, and matching. `big`: the input or value of the big blind, so that each amount says how many that is. */
export function limitsForm(big) {
  const [low, high] = [1, 2].map(() => el("input", { ...CHIPS, required: false, placeholder: "None" })), match = el("input", { type: "checkbox", role: "switch", class: "switch", checked: true });
  const fields = [field("Minimum", low, " "), field("Maximum", high, " ")], n = (x) => (x.value.trim() ? amount(x.value) : 0);
  const form = {
    inputs: [low, high],
    nodes: [el("div", { class: "two" }, fields), el("p", { class: "note" }, "The least to sit down with, and the most a stack may be bought up to."),
      el("label", { class: "set" }, el("b", {}, "Match the stack", el("small", {}, "Anybody may buy up to the largest stack, past the maximum too.")), match)],
    get value() { return { buy_min: n(low), buy_max: n(high), match: match.checked }; },
    set(t) { low.value = t.buy_min ? num(t.buy_min) : ""; high.value = t.buy_max ? num(t.buy_max) : ""; match.checked = t.match; form.tidy(); },
    get wrong() { const v = form.value; return Number.isNaN(v.buy_min + v.buy_max) ? chipsSay() : v.buy_max && v.buy_min > v.buy_max ? "The minimum cannot be above the maximum." : ""; },
    tidy() { const bb = big(); fields.forEach((f, i) => { const v = n([low, high][i]); text(f.lastChild, v > 0 && bb > 0 ? `${+(v / bb).toFixed(1)} big blinds` : "\u00a0"); }); },
  };
  return form;
}
