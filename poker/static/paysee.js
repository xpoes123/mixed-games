// Pay to see: when only two are left, whoever decides can tap a card of the other and offer money to see it, or all of them. The words of it, and the small box to ask.
import { chipsSay, el, num, run, toast, why } from "./panel.js";
import { amount, cardText, keys } from "./money.js";

const nameOf = (s, id, call = (p) => p.name) => { const p = s.people.find((p) => p.id === id); return p ? call(p) : "They"; };

/** The line under the pot while an offer is open. mine: the name of your card that is meant. call: a short name. */
export function seeWords(s, mine, n, call) {
  const { by, to, amount: sum, card } = s.see, you = s.you.id;
  if (to === you) return s.see.no ? "" : `${nameOf(s, by, call)} offers ${n(sum)} to see ${card === null ? "all your cards" : `your ${cardText(mine)}`}`;
  return by === you ? `${n(sum)} offered to ${nameOf(s, to, call)}` : `${nameOf(s, by, call)} offers ${n(sum)} to see ${card === null ? "all cards" : "a card"}`;
}

/** now(): the newest state. cards(): the backs that can be asked for, [{ place, e }] from left to right. mark(places): lifts them. */
export function mountSee(root, { send, now, cards, mark }) {
  let box = null, turn = null;
  const may = () => now()?.turn_id === turn && now().legal?.see;
  function close() {
    if (!box) return false;
    const b = box; box = null; mark([]);
    if (b.contains(document.activeElement)) document.activeElement.blur();
    b.remove();
    return true;
  }
  function open(place) {
    close();
    const s = now(), see = s?.legal?.see, there = see ? cards() : [];
    if (!there.length) return;
    turn = s.turn_id;
    let at = Math.max(0, there.findIndex((c) => c.place === place)), all = false;
    const who = nameOf(s, see.person), big = s.table.stakes.big_blind || 2 * s.table.stakes.small_bet, first = Math.max(big, Math.round(s.hand.pot / 10 / big) * big); // a tenth of the pot, in big blinds
    const sum = el("input", { type: "text", inputmode: keys(), autocomplete: "off", maxlength: 10, "aria-label": "Your offer", value: num(Math.min(first, see.most ?? first)) }), ok = el("button", { class: "btn white" }, "Ask");
    const one = el("input", { type: "radio", name: "see", checked: true }), every = el("input", { type: "radio", name: "see" }), error = el("p", { class: "error", role: "alert" });
    const step = (d, label, sign) => el("button", { type: "button", class: "btn", "aria-label": label, onclick: () => { at = (at + d + there.length) % there.length; all = false; one.checked = true; show(); } }, sign);
    const which = el("span", { class: "sr", role: "status" }), show = () => { mark(all ? there.map((c) => c.place) : [there[at].place]); which.textContent = all ? "All cards" : `Card ${at + 1} of ${there.length}`; };
    one.onchange = every.onchange = () => { all = every.checked; show(); };
    const form = el("form", {}, el("p", {}, "Pay ", el("b", {}, who), " to see"),
      there.length > 1 && el("div", { class: "which" }, step(-1, "Card to the left", "‹"), el("div", { class: "seg", role: "radiogroup", "aria-label": "Cards" }, el("label", {}, one, el("span", {}, "This card")), el("label", {}, every, el("span", {}, "All cards"))), step(1, "Card to the right", "›")),
      el("div", { class: "sum" }, sum, ok), el("small", {}, see.most === null ? "Paid after the hand. Everybody sees it." : `At most ${num(see.most)}, as you can still lose your stack. Everybody sees it.`), error, which);
    form.onsubmit = async (e) => {
      e.preventDefault();
      const chips = amount(sum.value);
      if (!(chips > 0)) return void (error.textContent = chipsSay());
      if (chips > (see.most ?? Infinity)) return void (error.textContent = `At most ${num(see.most)}.`);
      const mineBox = box; ok.disabled = true;
      try { await send("see_ask", { turn_id: turn, card: all ? null : there[at].place, amount: chips }); if (box === mineBox) close(); }
      catch (err) { if (box === mineBox) close(); if (err.message !== "closed") toast(["stale", "illegal", "not_your_turn"].includes(err.message) ? "That is not possible any more." : why(err)); }
    };
    box = el("section", { class: "aim paying", role: "dialog", "aria-label": `Pay ${who} to see a card` }, form);
    box.addEventListener("keydown", (e) => { if (e.key !== "Escape") e.stopPropagation(); }); // the keys of the table are not meant
    root.append(box); show(); put(there);
    sum.focus({ preventScroll: true }); sum.select();
  }
  /** Beside the cards, and above the keyboard of a phone. */
  function put(there = cards()) {
    if (!box || !there.length) return;
    const all = there.map((c) => c.e.getBoundingClientRect()), l = Math.min(...all.map((r) => r.left)), t = Math.min(...all.map((r) => r.top)) - 10, r = Math.max(...all.map((x) => x.right)), b = Math.max(...all.map((x) => x.bottom)), v = visualViewport;
    const w = box.offsetWidth, h = box.offsetHeight, top = v.offsetTop + 8, foot = v.offsetTop + v.height - 8, x = Math.max(8, Math.min(innerWidth - 8 - w, (l + r) / 2 - w / 2)), fit = (y) => Math.max(top, Math.min(foot - h, y));
    const spots = [[x, b + 8], [x, t - 8 - h], [r + 8, fit((t + b - h) / 2)], [l - 8 - w, fit((t + b - h) / 2)]];
    const [left, y] = spots.find(([x, y]) => x >= 8 && x + w <= innerWidth - 8 && y >= top && y + h <= foot) || [x, fit(b + 8)];
    box.style.left = `${left}px`; box.style.top = `${y}px`;
  }
  const away = (e) => { if (box && !box.contains(e.target) && !e.target.closest?.(".askable")) close(); }, moved = () => put();
  addEventListener("pointerdown", away, true);
  visualViewport.addEventListener("resize", moved); visualViewport.addEventListener("scroll", moved);
  return { open, close, update: () => { if (box && !may()) close(); }, off: () => { close(); removeEventListener("pointerdown", away, true); visualViewport.removeEventListener("resize", moved); visualViewport.removeEventListener("scroll", moved); } };
}
