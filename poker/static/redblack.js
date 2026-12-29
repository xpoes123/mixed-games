// Red or black: tap the empty board before the flop and say which colour most of it will have. The small box for it; what came of it is a line of money.js.
import { el, num, toast, why } from "./panel.js";

const EARLY = 400; // a second tap on the felt is a check, and must not land on a colour

/** now(): the newest state. may(): can you still pick. spot(): the middle of the board on the screen, [x, y]. */
export function mountColours(root, { send, now, may, spot, said }) {
  let box = null, hand = null;
  function close() {
    if (!box) return false;
    const b = box; box = null;
    if (b.contains(document.activeElement)) document.activeElement.blur();
    b.remove();
    return true;
  }
  function open() {
    close();
    if (!may()) return;
    const s = now(), cost = num(s.you.red_black.amount), since = performance.now(); hand = s.hand.hand;
    const take = async (colour) => {
      if (!box || performance.now() - since < EARLY) return;
      close();
      try { await send("red_black", { hand, colour }); said(colour, cost); }
      catch (err) { if (err.message !== "closed") toast(["stale", "illegal"].includes(err.message) ? "Too late for this flop." : why(err)); }
    };
    const pick = (colour, label, suits) => el("button", { type: "button", class: `btn ${colour}`, onclick: () => take(colour) }, el("i", { "aria-hidden": "true" }, suits), label);
    box = el("section", { class: "aim colours", role: "dialog", tabindex: "-1", "aria-label": `Red or black flop, for ${cost}` },
      el("div", {}, el("p", {}, "Red or black flop, for ", el("b", {}, cost)), el("div", { class: "two" }, pick("red", "Red", "\u2665\ufe0e\u2666\ufe0e"), pick("black", "Black", "\u2660\ufe0e\u2663\ufe0e")), el("small", {}, s.hand.boards ? "Most of the top flop. Secret until then." : "Most of 3 cards. Secret until then.")));
    box.addEventListener("keydown", (e) => {
      const colour = { r: "red", b: "black" }[e.key.toLowerCase()];
      if (colour && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); take(colour); }
      if (e.key !== "Escape") e.stopPropagation(); // the keys of the table are not meant
    });
    root.append(box); put(); box.focus({ preventScroll: true }); // on neither colour, or it looks chosen
  }
  function put() {
    if (!box) return;
    const [x, y] = spot(), w = box.offsetWidth, h = box.offsetHeight;
    box.style.left = `${Math.max(8, Math.min(innerWidth - 8 - w, x - w / 2))}px`; box.style.top = `${Math.max(8, Math.min(innerHeight - 8 - h, y - h / 2))}px`;
  }
  const away = (e) => { if (box && !box.contains(e.target)) close(); };
  addEventListener("pointerdown", away, true); addEventListener("resize", put);
  return { open, close, update: () => { if (box && (now()?.hand?.hand !== hand || !may())) close(); }, off: () => { close(); removeEventListener("pointerdown", away, true); removeEventListener("resize", put); } };
}
