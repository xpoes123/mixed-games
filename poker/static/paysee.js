// Pay to see: when only two are left, whoever decides can tap a card of the other and offer money to see it, or all of them. The words of it, and the small box to ask. And your own cards: anybody shows the whole table one, for money (sell a look) or for nothing.
import { chipsSay, el, num, run, toast, why } from "./panel.js";
import { amount, cardText, keys } from "./money.js";

const nameOf = (s, id, call = (p) => p.name) => { const p = s.people.find((p) => p.id === id); return p ? call(p) : "They"; };

/** The line under the pot while an offer is open. mine: the name of your card that is meant. call: a short name. */
export function seeWords(s, mine, n, call) {
  const { by, to, amount: sum, card } = s.see, you = s.you.id;
  if (to === you) return s.see.no ? "" : `${nameOf(s, by, call)} offers ${n(sum)} to see ${card === null ? "all your cards" : `your ${cardText(mine)}`}`;
  return by === you ? `${n(sum)} offered to ${nameOf(s, to, call)}` : `${nameOf(s, by, call)} offers ${n(sum)} to see ${card === null ? "all cards" : "a card"}`;
}

/** A small box beside some cards. inside: presses on these leave it open. cards(): the elements. closed(): it is gone. */
function floating(root, inside, cards, closed) {
  let box = null;
  function close() {
    if (!box) return false;
    const b = box; box = null; closed();
    if (b.contains(document.activeElement)) document.activeElement.blur();
    b.remove();
    return true;
  }
  /** Beside the cards, and above the keyboard of a phone. */
  function put() {
    const there = box ? cards() : [];
    if (!there.length) return;
    const all = there.map((e) => e.getBoundingClientRect()), l = Math.min(...all.map((r) => r.left)), t = Math.min(...all.map((r) => r.top)) - 10, r = Math.max(...all.map((x) => x.right)), b = Math.max(...all.map((x) => x.bottom)), v = visualViewport;
    const w = box.offsetWidth, h = box.offsetHeight, top = v.offsetTop + 8, foot = v.offsetTop + v.height - 8, x = Math.max(8, Math.min(innerWidth - 8 - w, (l + r) / 2 - w / 2)), fit = (y) => Math.max(top, Math.min(foot - h, y));
    const spots = [[x, b + 8], [x, t - 8 - h], [r + 8, fit((t + b - h) / 2)], [l - 8 - w, fit((t + b - h) / 2)]];
    const [left, y] = spots.find(([x, y]) => x >= 8 && x + w <= innerWidth - 8 && y >= top && y + h <= foot) || [x, fit(b + 8)];
    box.style.left = `${left}px`; box.style.top = `${y}px`;
  }
  function open(label, form) {
    box = el("section", { class: "aim paying", role: "dialog", "aria-label": label }, form);
    box.addEventListener("keydown", (e) => { if (e.key !== "Escape") e.stopPropagation(); }); // the keys of the table are not meant
    root.append(box); put();
    return box;
  }
  const away = (e) => { if (box && !box.contains(e.target) && !e.target.closest?.(inside)) close(); };
  addEventListener("pointerdown", away, true);
  visualViewport.addEventListener("resize", put); visualViewport.addEventListener("scroll", put);
  return { open, close, put, now: () => box, off: () => { close(); removeEventListener("pointerdown", away, true); visualViewport.removeEventListener("resize", put); visualViewport.removeEventListener("scroll", put); } };
}

/** now(): the newest state. cards(): the backs that can be asked for, [{ place, e }] from left to right. mark(places): lifts them. */
export function mountSee(root, { send, now, cards, mark }) {
  let turn = null;
  const box = floating(root, ".askable", () => cards().map((c) => c.e), () => mark([])), { close } = box;
  const may = () => now()?.turn_id === turn && now().legal?.see;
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
      const mineBox = box.now(); ok.disabled = true;
      try { await send("see_ask", { turn_id: turn, card: all ? null : there[at].place, amount: chips }); if (box.now() === mineBox) close(); }
      catch (err) { if (box.now() === mineBox) close(); if (err.message !== "closed") toast(["stale", "illegal", "not_your_turn"].includes(err.message) ? "That is not possible any more." : why(err)); }
    };
    show(); box.open(`Pay ${who} to see a card`, form);
    sum.focus({ preventScroll: true }); sum.select();
  }
  return { open, close, update: () => { if (box.now() && !may()) close(); }, off: box.off };
}

/** The other way round: you show the whole table a card of yours, for money or for nothing. cards(): your cards, [{ index, e }] from left to right, those that can still be shown. mark(index or null): lifts it.
 *  shown(): it lies open. For nothing takes two presses in two places, as it cannot be taken back; the price first, as an offer can. */
export function mountSell(root, { send, now, cards, mark, shown }) {
  let hand = null, changes = null, picked = null;
  const box = floating(root, ".card.mine", () => cards().map((c) => c.e), () => mark(null)), { close } = box, sell = () => now()?.you.sell;
  const offer = (s) => s?.sells?.find((x) => x.person === s.you.id), late = (err) => ["stale", "illegal"].includes(err.message) ? "That is not possible any more." : why(err);
  function open(index) {
    close();
    const s = now(), there = sell() ? cards() : [];
    if (!there.length) return;
    if (sell().no) return toast(sell().no === "stale" ? "Not while somebody offers you money for your cards." : why(new Error(sell().no)));
    ({ hand } = s.hand); ({ changes } = sell()); picked = there.find((c) => c.index === index);
    const big = s.table.stakes.big_blind || 2 * s.table.stakes.small_bet, sum = el("input", { type: "text", inputmode: keys(), autocomplete: "off", maxlength: 10, "aria-label": "Your price", value: num(big) }), open_ = offer(s); // one offer at a time
    let any = !picked;
    const one = el("input", { type: "radio", name: "sell", checked: !any, disabled: any }), chance = el("input", { type: "radio", name: "sell", checked: any }), ok = el("button", { class: "btn white" }, "Sell"), error = el("p", { class: "error", role: "alert" }), show = () => mark(any ? null : picked.index);
    one.onchange = chance.onchange = () => { any = chance.checked; show(); };
    const free = el("button", { type: "button", class: "btn free", onclick: () => sure() }, "Show it for free");
    const form = el("form", {}, el("p", {}, el("b", {}, "Show the table a card")),
      el("div", { class: "seg", role: "radiogroup", "aria-label": "Card" }, picked && el("label", {}, one, el("span", {}, "This card")), el("label", {}, chance, el("span", {}, "A random card"))),
      ...(open_ ? [] : [el("div", { class: "sum" }, sum, ok), el("small", {}, "Whoever pays first, the whole table sees it, live. Paid after the hand.")]), error, free);
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (open_) return;
      const chips = amount(sum.value);
      if (!(chips > 0)) return void (error.textContent = chipsSay());
      const mineBox = box.now(); ok.disabled = true;
      try { await send("sell", { hand, card: any ? null : picked.index, amount: chips }); if (box.now() === mineBox) close(); }
      catch (err) { if (box.now() !== mineBox) return; ok.disabled = false; error.textContent = late(err); }
    };
    /** The second press: not at once, and where the first one was now lies No, as the foot of the box stays where it is. So a double tap shows nothing. */
    function sure() {
      const at = performance.now(), mineBox = box.now(), foot = mineBox.getBoundingClientRect().bottom, no = el("button", { type: "button", class: "btn", onclick: () => close() }, "No"), yes = el("button", { type: "button", class: "btn white" }, "Show it"), wrong = el("p", { class: "error", role: "alert" });
      yes.onclick = async () => {
        if (performance.now() - at < 500 || yes.disabled) return;
        yes.disabled = true;
        try { await send("show_now", { hand, card: any ? null : picked.index, changes }); if (box.now() === mineBox) close(); shown(); }
        catch (err) { if (box.now() === mineBox) wrong.textContent = late(err); }
      };
      form.onsubmit = (e) => e.preventDefault();
      form.replaceChildren(el("p", { class: "ask" }, any ? "Show everybody a random card?" : ["Show everybody your ", el("b", {}, cardText(picked.e.code)), "?"]), el("small", {}, "Free, right now. You can't take it back."), wrong, yes, no);
      mineBox.setAttribute("aria-label", "Show everybody a card for free"); mineBox.style.top = `${foot - mineBox.offsetHeight}px`; no.focus({ preventScroll: true });
    }
    show(); box.open("Show the table a card", form);
    if (!open_ && !matchMedia("(hover: none)").matches) { sum.focus({ preventScroll: true }); sum.select(); } // on a phone the keyboard would lie over the table before you have chosen
  }
  const gone = () => !sell() || sell().no || now().hand?.hand !== hand || sell().changes !== changes || picked && !sell().cards.includes(picked.index);
  return { open, close, update: () => { if (box.now() && gone()) close(); }, off: box.off };
}
