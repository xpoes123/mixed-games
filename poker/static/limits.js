// From pot limit to no limit: the first bet that pot limit would not have allowed is asked about once, on its own button, and the first hand with other limits says so.
import { MIX, gameOf } from "./recipes.js";

const AGAIN = 400, KEPT = "poker.nolimit"; // ms: a double-click is no answer. KEPT: the switch that was answered already, for a page that is loaded again
const limitOf = (h) => { const own = gameOf(h.game)?.recipe.limit; return h.by_dice?.limit || own; }; // a dice bomb has its own
/** This hand and those before it that the page knows, the newest first. Flips have no bets. */
const hands = (s, now) => [now, ...s.history.filter((h) => h.hand !== now.hand).reverse()].filter((h) => h.kind !== "flip" && limitOf(h));

/** "No limit" or "Pot limit" when the hand before this one had the other, else "". */
export function switched(s, hand) {
  const [now, before] = hands(s, hand).map(limitOf);
  return hand.kind !== "flip" && before && now !== before ? MIX.limit[now].name : "";
}
/** The first hand without a limit after the last one with pot limit. null: this one has a limit, or none of the last hands had. */
export function since(s) {
  const L = hands(s, s.hand), n = L.findIndex((h) => limitOf(h) === "pot");
  return s.hand.kind === "flip" || n < 1 ? null : L[n - 1].hand;
}
/** What the button says. to: up to where the bet goes. full: the most in pot limit. bet: what is to be matched. The size counts as players say it: a raise of the pot after the call is 1x. */
export function overText(what, to, full, bet) {
  const x = (to - bet) / (full - bet), n = x < 10 ? Math.floor(x * 10 + 1e-9) / 10 : Math.floor(x);
  return `No limit now. ${what}, ${n > 1 ? `${n}x` : "more than"} the pot`;
}

export function mountOver() {
  let known = null, at = 0;
  try { known = sessionStorage.getItem(KEPT); } catch { /* it asks once more */ }
  return {
    asking: () => at > 0,
    reset() { at = 0; },
    /** A press on the button. true: it is held back, and the button asks. */
    holds(s, to, full) {
      const first = since(s), now = performance.now();
      if (full == null || to <= full || !first || first === known) return false;
      const yes = at && now - at >= AGAIN;
      at = yes ? 0 : now;
      if (yes) { known = first; try { sessionStorage.setItem(KEPT, first); } catch { /* as above */ } }
      return !yes;
    },
  };
}
