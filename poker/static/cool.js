// The wait between two emotes, and between two throws. The server decides and says how long; here the choice grows pale, and a ring round
// each thing fills up until the next one is possible. A press meanwhile does nothing.
const waits = {}, shown = { emote: new Set(), throw: new Set() };
let over = null; // the hand that lies there finished: the first one after it never waits
export const left = (kind) => { const w = waits[kind]; return !w || over && over !== w.hand ? 0 : Math.max(0, w.till - performance.now()); };

function paint(kind) {
  const ms = left(kind);
  clearTimeout(waits[kind]?.timer);
  if (ms) waits[kind].timer = setTimeout(paint, ms + 20, kind);
  for (const node of shown[kind]) {
    node.getAnimations().forEach((a) => a.cancel()); // only the ring: what is inside moves by itself
    node.classList.toggle("cooling", ms > 0);
    for (const b of node.querySelectorAll("button")) if (ms) b.setAttribute("aria-disabled", "true"); else b.removeAttribute("aria-disabled");
    if (ms) node.animate([{ "--full": 1 - ms / waits[kind].of }, { "--full": 1 }], { duration: ms, fill: "forwards" });
  }
}
/** A choice whose buttons wait. Again when its buttons are new. Returns how to stop. */
export function cools(kind, node) { shown[kind].add(node); paint(kind); return () => shown[kind].delete(node); }
/** From the server: {what, ms, of, hand}. */
export function wait(m) { clearTimeout(waits[m.what]?.timer); waits[m.what] = { ...m, till: performance.now() + m.ms }; paint(m.what); }
export function handOver(state) {
  const now = state.hand?.done ? state.hand.hand : null;
  if (now !== over) { over = now; for (const kind in shown) paint(kind); }
}
/** Another table: nothing of the last one counts. */
export function forget() { over = null; for (const kind in shown) { clearTimeout(waits[kind]?.timer); delete waits[kind]; shown[kind].clear(); } }
