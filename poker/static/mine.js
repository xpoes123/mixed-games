// What this browser remembers of the tables it was at, so that the way back is one press. For each: the link's code, the person's own name, what they
// asked for last, what they were told when they left, and the table's title, for when it is closed. Never a PIN, and nothing about others. Who they are is in the cookie, which no script can read.
const KEY = "poker.tables", MOST = 12;

function all() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(list) ? list.filter((t) => typeof t?.code === "string") : [];
  } catch { return []; } // storage blocked: the page works, it only knows less
}
const save = (list) => { try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MOST))); } catch { /* blocked */ } };

/** {code, name, title, seated, asked, left, shut}. shut: when it was found closed. seated: had a place here when it was last seen. asked: "seat", "back" or "watch". */
export const recall = (code) => all().find((t) => t.code === code) || {};
export const keep = (code, what) => save([{ ...recall(code), code, ...what }, ...all().filter((t) => t.code !== code)]);
export const forget = (code) => save(all().filter((t) => t.code !== code));
/** The table is closed for good. Its title stays, so that the start page can offer the hands this browser kept of it. */
export const shut = (code) => { const { title, name, shut, off } = recall(code); if (title) save(all().map((t) => (t.code === code ? { code, title, name, shut: shut || Date.now(), ...(off && { off: true }) } : t))); else forget(code); };
/** Not in the list on the start page any more, in its place among the others. `when`: which end of the table was taken off, for it can be opened and ended again. */
export const offList = (code, when) => save(all().map((t) => (t.code === code ? { ...t, off: when } : t)));
/** Every table it knows, the last one first. */
export const known = () => all().map((t) => t.code);
/** What they called themselves last, for the next table. */
export const lastName = () => all().find((t) => t.name)?.name || "";

// The settings of the last table this browser made or hosted: Start on the start page begins the next one with them. Never the PIN.
const NEW = "poker.new";
export const KEPT = ["title", "stakes", "games", "names", "build", "rotate_every", "run_twice", "roll", "peel", "choice", "draw", "even", "act_seconds", "pick_seconds", "bank_seconds", "bank_hands", "bomb", "bomb_dice", "double", "straddle", "house", "ofc", "ofc_point", "ofc_jokers",
  "house_wait", "side_bets", "flips", "openface", "craps", "throws", "sweat", "pay_to_see", "watch", "buy_min", "buy_max", "match", "side", "side_amount", "squids", "bounty_card", "hot_streak", "red_black", "red_black_amount", "rake", "rake_cap"];
let told = "";
/** t: `table` of a state, or what was sent to make one. stack: the buy-in, which only the maker knows; it holds as long as the blinds do. */
export function keepNew(t, stack) {
  const was = lastNew(), same = was && !!was.cents === !!t.cents && JSON.stringify(was.stakes) === JSON.stringify(t.stakes);
  const next = JSON.stringify({ ...Object.fromEntries(KEPT.filter((k) => t[k] !== undefined).map((k) => [k, t[k]])), cents: !!t.cents, stack: stack ?? (same ? was.stack : undefined) });
  if (next === told) return;
  told = next;
  try { localStorage.setItem(NEW, next); } catch { /* blocked */ }
}
/** What keepNew kept, or null. The server looks at every value again. */
export function lastNew() {
  try {
    const t = JSON.parse(localStorage.getItem(NEW));
    return Array.isArray(t?.games) && t.games.length && t.games.every((g) => typeof g === "string") && t.stakes?.big_blind > 0 && t.stakes.small_blind > 0 ? t : null;
  } catch { return null; }
}
export const dropNew = () => { told = ""; try { localStorage.removeItem(NEW); } catch { /* blocked */ } };
