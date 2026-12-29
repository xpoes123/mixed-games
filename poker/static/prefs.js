// A player's own settings beside how the table looks: the bet buttons, the notice when it is your turn, and what goes along to another device.
import { cfg, CHOICES } from "./looks.js";

// ---------- bet buttons: four for the first raise, four for everything after it. "All in" or "Pot" always stands last ----------
/** [value, what it is called, on its button] */
export const BETS = {
  pre: [["min", "Minimum", "Min"], ...[2, 2.2, 2.5, 3, 3.5, 4, 5].map((n) => [n, `${n} big blinds`, `${n}x`])],
  post: [["min", "Minimum", "Min"], ...[[.25, "1/4"], [.33, "1/3"], [.5, "1/2"], [.67, "2/3"], [.75, "3/4"], [1, "Pot"], [1.5, "1.5 pot"], [2, "2 pots"]].map(([n, name]) => [n, n < 1 ? `${name} of the pot` : name, name])],
};
export const USUAL = { pre: ["min", 2.5, 3, 4], post: ["min", .5, .75, 1] };
/** Four sizes for each, all from the list. Anything else is not used at all. */
export const goodBets = (b) => !!b && Object.keys(BETS).every((k) => Array.isArray(b[k]) && b[k].length === 4 && b[k].every((v) => BETS[k].some(([x]) => x === v)));
/** The player's own buttons as [name, amount], from the smallest, or null for the usual ones. Only what lies between the least and the most here: in pot limit nothing reaches past the pot. `of(part of the pot)`, `blinds(n)`: that in chips. */
export function ownBets(first, { min, max, of, blinds }) {
  if (!goodBets(cfg.bets)) return null;
  const at = first ? "pre" : "post", seen = new Set();
  return cfg.bets[at].map((k) => [BETS[at].find(([v]) => v === k)[2], k === "min" ? min : first ? blinds(k) : of(k)])
    .filter(([, v]) => v >= min && v < max && !seen.has(v) && seen.add(v)).sort((a, b) => a[1] - b[1]);
}

// ---------- your turn while this page is not in sight ----------
/** Not on Android: there only an installed page may do it. */
export const canNotify = () => typeof Notification === "function" && !/Android/.test(navigator.userAgent) && Notification.permission !== "denied";
/** Asks the browser, when the player switches it on and never before. */
export const allowNotify = async () => (await Notification.requestPermission().catch(() => "denied")) === "granted";
let note = null;
/** Only these two words: whoever sees the screen learns nothing of the hand. */
export function notifyTurn(words = "Your turn") {
  if (!cfg.notify || !document.hidden || typeof Notification !== "function" || Notification.permission !== "granted") return;
  try {
    note = new Notification(words, { tag: "turn", silent: true }); // the page has its own sound
    note.onclick = () => { focus(); note?.close(); };
  } catch { /* not on this device */ }
}
export function turnSeen() { note?.close(); note = null; }

// ---------- to another device ----------
const LOOK = "poker-table", MOST = 3000, BYTES = 3900; // characters, as the server takes it, and bytes on the way, where a whole message has 4096
const flag = (v) => typeof v === "boolean", short = (v) => typeof v === "string" && v.length < 25, share = (v) => typeof v === "number" && v >= 0 && v <= 1;
const map = (good) => (v) => !!v && typeof v === "object" && !Array.isArray(v) && Object.keys(v).length < 12 && Object.entries(v).every(([k, x]) => short(k) && good(x));
// Without `moving`: whether tables move is for each device to say
const LOOKS = { vol: share, mute: flag, talk: flag, moods: flag, throws: flag, left: flag, peel: (v) => ["ask", "always"].includes(v), runs: (v) => ["ask", "once", "twice"].includes(v), odds: (v) => ["ev", "pct", "off"].includes(v), bets: (v) => v === null || goodBets(v), usage: (v) => v === false }; // usage: a no goes along, a yes does not
const looks = (v) => !!v && typeof v === "object" && Object.fromEntries(Object.entries(v).filter(([k, x]) => (k in LOOKS ? LOOKS[k](x) : k in CHOICES && (CHOICES[k].some(([c]) => c === x) || k === "face" && short(x)))));
const word = (v, n = 80) => typeof v === "string" && v.length > 0 && v.length <= n, plain = (v) => !!v && typeof v === "object" && !Array.isArray(v);
const list = (good, most) => (v) => Array.isArray(v) && v.length <= most && v.every(good); // whether a game exists is for likes.js, mix.js and lists.js to say: they look at all they read
const own = (x) => plain(x) && word(x.name, 24) && word(x.key), night = (x) => plain(x) && word(x.name, 24) && list((g) => word(g), 60)(x.games) && (x.names === undefined || plain(x.names) && Object.entries(x.names).every(([g, n]) => word(g) && word(n, 24)));
/** Everything of this browser that travels, what matters most first: {key: is this right, or what of it is}. A new list of a player's own gets a line here. Not the seats (poker.tables): each has its own key. Not the notice: every browser asks for itself. */
const KEEPS = { [LOOK]: looks, "poker.cards": map(short), "poker.flip": map((v) => short(v) || typeof v === "number" && v >= 0 && v < 1e9),
  "poker.stars": list((g) => word(g), 60), "poker.own": list(own, 30), "poker.lists": list(night, 10), "poker.played": list((g) => word(g), 200) };
const fits = (all) => all.length <= MOST && new TextEncoder().encode(JSON.stringify(all)).length <= BYTES;
const clean = (key, v) => { const got = KEEPS[key](v); return got === true ? v : got || null; };

export function pack() {
  const out = {};
  for (const key in KEEPS) try {
    let v = clean(key, JSON.parse(localStorage.getItem(key)));
    while (v?.length && !fits(JSON.stringify({ ...out, [key]: v }))) v = v.slice(0, -1); // a long list goes as far as there is room: the latest stand first
    if (v && v.length !== 0 && fits(JSON.stringify({ ...out, [key]: v }))) out[key] = v;
  } catch { /* nothing there, or storage blocked */ }
  return JSON.stringify(out);
}
/** What came with the seat, kept here. True: something was, and the page has to be read anew. */
export function unpack(all) {
  let had = false;
  try {
    const got = typeof all === "string" && all.length <= MOST ? JSON.parse(all) : null;
    for (const key in KEEPS) {
      const v = got && Object.hasOwn(got, key) && clean(key, got[key]);
      if (v) { localStorage.setItem(key, JSON.stringify(key === LOOK ? { ...cfg, ...v } : v)); had = true; }
    }
  } catch { /* not ours, or storage blocked: everything stays as it was */ }
  return had;
}
