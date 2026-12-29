// The table waits for you and nothing happens: the sound of your turn once more, and only once. Whoever moves the mouse, touches the page or types is there and is left alone.
export const AFTER = 10_000; // ms without a sign of life
const LOOK = 500;

/** key(): what is asked of you, "" for nothing. A press on `root` answers for good, any other only puts it off. late(): the last seconds have a sound of their own. again(): say it once more. */
export function mountRemind({ root, key, late, again, signal, now = () => performance.now() }) {
  let on = "", since = 0, over = true, there = -1e9, at = "";
  const alive = () => { there = now(); }, press = (e) => { alive(); if (root.contains(e.target) || e.type === "keydown" && !e.target.closest?.("input,textarea,[contenteditable]")) over = true; };
  const moved = (e) => { const p = `${e.screenX} ${e.screenY}`; if (p !== at) alive(); at = p; }; // a card that is dealt under a mouse at rest is no move
  for (const [name, f] of [["pointerdown", press], ["keydown", press], ["pointermove", moved], ["wheel", alive]]) globalThis.addEventListener(name, f, { capture: true, passive: true, signal });
  const look = () => {
    const k = key(), t = now();
    if (k !== on) { on = k; since = t; over = !k; }
    if (over || t - Math.max(since, there) < AFTER) return;
    over = true;
    if (!late()) again();
  };
  const timer = setInterval(look, LOOK);
  signal.addEventListener("abort", () => clearInterval(timer));
  return { look, /** It was said already, by something else. */ said() { on = key(); over = true; } };
}
