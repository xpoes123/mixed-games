// "Your hands" for who is not at the table any more: the hand history with its filters, replay and export, from what this browser saved while they were there.
// No seat, no socket and nothing from the server. Without saved hands, or where the browser keeps nothing, there is no button.
import { entries } from "./families.js";
import { cfg } from "./looks.js";
import { el, shortName, toast } from "./panel.js";

const root = document.getElementById("hands"), gate = document.getElementById("gate");
let offers = 0, btn = null, view = null;

const load = () => Promise.all([import("./review.js"), import("./table.js")]);
/** Is anything saved at all? Asked first, so that somebody new never loads the history. */
const some = () => { try { return Object.keys(localStorage).some((k) => /^poker\.(review|hands)\./.test(k)); } catch { return false; } };

/** "Your 212 hands", or "" when this browser has none of this table. */
export async function countHands(code) {
  try {
    const n = some() ? await (await import("./review.js")).savedHands(code) : 0;
    return n ? `Your ${n === 1 ? "hand" : `${n.toLocaleString("en-US")} hands`}` : "";
  } catch { return ""; } // it did not load: the page is as it was before there was this button
}

/** Puts the button at the end of a page, once it is known that there are hands. */
export async function offerHands(page, code, back = false) {
  hideHands();
  const mine = offers, words = await countHands(code);
  if (mine !== offers) return; // another page by now
  if (words) {
    page.append(btn = el("button", { type: "button", class: "kept", onclick: () => openHands(code, () => offerHands(page, code, true)) }, words));
    load().catch(() => {}); // so that it opens without a connection too
  }
  if (back) (btn || page.querySelector("h1"))?.focus();
}

export async function openHands(code, closed) {
  const mine = ++offers;
  try {
    const [{ mountReview }, { art }] = await load();
    if (mine !== offers || view) return;
    view = mountReview(root, { code, art, unit: () => cfg.unit, entries, short: shortName, past: () => { shut(); closed(); } });
  } catch { return void toast("The hands did not load. Try again."); }
  gate.inert = true;
  view.open();
}

function shut() {
  view?.destroy();
  view = null;
  root.hidden = true;
  gate.inert = false;
}
/** Another page comes: no button, and the hands close. */
export function hideHands() {
  offers++;
  btn?.remove();
  btn = null;
  if (view) shut();
}

// Before the history's own keys, which are heard only while it is open.
addEventListener("keydown", (e) => {
  if (!view || e.key !== "Escape" || document.querySelector("dialog[open]")) return;
  e.preventDefault();
  if (!view.back()) root.querySelector(".rv-head [aria-label=Close]").click();
}, true);
