// What of this page is used, how long things take and what goes wrong, so that it can be made better. Off in the settings, under You. docs/SPEC.md, Usage log.
// Names, numbers and nothing else: no text that stands on the page, nothing typed, nothing about the cards. A press only leaves a note here; it is looked at when the page
// has nothing to do, and goes out with others every 10 seconds. Nobody waits for it, nothing comes back, and without a connection it is dropped.
import { cfg, onLook } from "./looks.js";

// These three are JSON: poker/uxlog.py reads them here, and stores no other name.
/** An id, a class or a tag, alone or inside another ("sit@pills") -> what it is called. The nearest one counts. What two answers to a question are is not told apart. */
const CONTROLS = {
  "#nav-link": "copy-link", "#nav-hands": "hands", "#nav-chat": "chat", "#nav-table": "table-menu", "#nav-players": "players", "#nav-ledger": "ledger", "#nav-games": "games",
  "#nav-settings": "settings", "#nav-leave": "leave", "#game": "game-name", "#game-i": "rules", "info": "rules", "#shade": "close-panel", "icon@tabrow": "close-panel", "goback": "back",
  "#tab-players": "players", "#tab-ledger": "ledger", "#tab-games": "games", "#tab-settings": "settings", "#notices": "notice",
  "#view-players": "in-players", "#view-ledger": "in-ledger", "#view-games": "in-games", "#view-settings": "in-settings", "#view-chat": "in-chat", "#view-log": "in-log",
  "#review": "in-hands", "#over": "in-results", "dialog": "in-dialog", "keysrow": "keys", "tablist": "tab",
  "adv": "decide-ahead", "go@bar": "act", "act21": "act", "pre@size": "bet-size", "slide": "bet-slider", "amount": "exact-amount", "rollit": "roll", "mix@bar": "roll", "wager": "bank-bet",
  "add@later": "add-chips", "mine@later": "take-back", "later": "sit-out", "sit@pills": "sit-out", "seatme": "take-seat", "only@pills": "give-up-seat", "unwatch": "give-up-seat",
  "join@pills": "flip-or-seat", "pass@pills": "flip-or-seat", "unflip": "take-back", "dr": "draw-choice", "dn": "draw-choice", "keep@pills": "draw-choice", "swap@pills": "draw-choice",
  "once@pills": "run-twice", "twice@pills": "run-twice", "peelit": "peel", "show@pills": "show-cards", "rabbit@pills": "rabbit", "again@pills": "flip-again", "tosee": "pay-to-see", "paying": "pay-to-see",
  "question": "in-pick", "mix-tabs": "builder", "mix-rows": "builder", "own@grid": "builder", "random@grid": "random-game", "tile": "game-tile", "allgames": "all-games", "gm-sizes": "card-count", "bombs": "bomb-or-boards", "caps": "max-bet",
  "throws": "throw", "moods": "emote", "talkbar": "chat-bar", "mypic": "my-picture",
  "card": "card", "seat": "seat", "chips": "chips", "pot": "pot", "dealer": "dealer-button"
};
/** The tabs of the panel, the pages of the settings, the hand history, and any dialog. */
const PLACES = ["players", "ledger", "games", "settings", "chat", "log", "who", "bomb", "blinds", "time", "credit", "rake", "extras", "buyin", "name", "one", "look", "runs", "topup", "bets", "hands", "dialog", "ofc"];
/** Of these settings (looks.js) only that they were changed. */
const SETTINGS = ["cloth", "felt", "rail", "room", "pat", "back", "face", "chips", "plate", "moving", "deck", "unit", "vol", "mute", "talk", "moods", "throws", "runs", "bets", "odds", "left", "notify", "outs", "peel", "usage"];

const EVERY = 10_000, MOST = 200, ROOM = 3800, HOUR = 3_600_000; // ROOM: characters of one message; the server takes 4096
const COUNTED = new Set(["press", "dead", "did", "no", "set"]);
const SECRET = new Set(["like", "see_answer", "red_black", "red_black_keep"]); // told to nobody, so not here either. The box for red or black has no name above for the same reason
const THINGS = new Set(["card", "seat", "chips", "pot", "dealer-button"]); // no buttons: pressed, and nothing may happen
const ANSWERS = { act: "act", ofc_set: "act", roll_offer: "act", house_act: "act", bid: "bet", house_bet: "bet", choose_game: "game", house_open: "game" }; // what ends which kind of turn
const NEAR = 1500; // so soon after a press it was the press

let out = [], notes = [], waiting = false, on = null; // on: {tell, state, rtt, stop} while there is a table
let input = -HOUR, pressed = { name: "", at: -HOUR }, mine = null, lost = 0;
const places = new Set(), here = {}, wrong = new Set();
const now = () => performance.now();
const live = () => !!on && cfg.usage && !on.state()?.table.practice;

function add(kind, what, how = "", n = 1) {
  if (!live()) return;
  const same = COUNTED.has(kind) && out.find((e) => e[0] === kind && e[1] === what && e[2] === how);
  if (same) same[3]++;
  else if (out.length < MOST) out.push([kind, what, how, Math.min(HOUR, Math.max(0, Math.round(n)))]);
}
/** Everything that takes work waits until the page has nothing to do, in its order. */
function note(work) {
  if (!live() || notes.length >= MOST) return;
  notes.push(work);
  if (waiting) return;
  waiting = true;
  (globalThis.requestIdleCallback || ((f) => setTimeout(f, 200)))(look, { timeout: 2000 });
}
function look() { waiting = false; for (const work of notes.splice(0)) try { work(); } catch { /* worth nothing to anybody at the table */ } }
function flush() {
  look();
  if (!live()) { out = []; return; }
  const events = [];
  for (let size = 0; out.length && events.length < 80 && (size += JSON.stringify(out[0]).length + 1) < ROOM; ) events.push(out.shift());
  if (events.length) on.tell({ type: "ux", events });
}

// ---------- presses ----------

const marks = (n) => [n.id && `#${n.id}`, n.localName, ...n.classList || []].filter(Boolean);
function nameOf(path) {
  const all = path.filter((n) => n.localName).map(marks);
  for (const [i, own] of all.entries()) for (const m of own) {
    if (CONTROLS[m]) return CONTROLS[m];
    for (const above of all.slice(i + 1)) for (const a of above) if (CONTROLS[`${m}@${a}`]) return CONTROLS[`${m}@${a}`];
  }
  return "other";
}
const works = (n) => n.matches?.("button, a, input, select, textarea, label, summary, option, [role=slider], [role=tab]") || n.onclick || n.onpointerdown;
/** `click` for what was pressed. A switched off button gives none, so for those the finger that goes up. */
function press(e) {
  const path = e.composedPath(), at = now(), m = mine, off = path.some((n) => n.disabled), up = e.type === "pointerup";
  input = at;
  if (up !== off) return;
  note(() => {
    const name = nameOf(path);
    if (off) return add("dead", name, "off");
    if (!path.some(works) && getComputedStyle(path[0]).cursor !== "pointer") return THINGS.has(name) && add("dead", name, "nothing");
    pressed = { name, at };
    if (name === "builder" && m) m.built = true;
    add("press", name, e.detail ? "" : "key");
  });
}

// ---------- what is open ----------

function begin(what) {
  const p = { what, at: now(), used: false, how: "key" };
  places.add(p);
  note(() => { if (pressed.name && Math.abs(p.at - pressed.at) < NEAR) p.how = pressed.name; add("open", what, p.how, 0); });
  return p;
}
function end(p) {
  if (!places.delete(p)) return;
  const ms = now() - p.at, kind = p.used ? "shut" : "left";
  note(() => add(kind, p.what, p.how, ms));
}
/** One place of its group is open now, or none: "panel", "page" of the settings, "review". */
export function seen(group, what) {
  if (here[group]?.what === (what || undefined)) return;
  if (here[group]) end(here[group]);
  here[group] = what ? begin(what) : null;
  if (group === "panel" && what !== "settings") seen("page", null);
}
/** A dialog just opened. Which button opened it is its name: its title can hold somebody's. */
export function asked(d) {
  const p = begin("dialog");
  d.addEventListener("close", () => end(p), { once: true });
}

// ---------- turns and commands ----------

/** `t`: what app.js calls the turn, or "" when it is over. */
export function turn(t) {
  if (mine) { const { what, at } = mine, ms = now() - at; note(() => add("turn", what, "late", ms)); } // over, and not by them
  mine = t ? { what: t === "game" ? "game" : t.startsWith("bet ") ? "bet" : "act", at: now(), built: false } : null;
}
export function sent(type, fields, answer) {
  if (SECRET.has(type)) return;
  const at = now(), m = ANSWERS[type] && ANSWERS[type] === mine?.what ? mine : null, self = at - input < NEAR, ahead = m && input < m.at;
  if (self) for (const p of places) p.used = true;
  if (m) mine = null;
  const random = fields?.game === "random", asks = type === "pick_game" && fields?.game && [...places].at(-1);
  if (m) note(() => (m.what === "game" ? add("pick", type === "house_open" ? "bank" : "game", random ? "random" : m.built ? "builder" : "menu", at - m.at) : add("turn", m.what, ahead ? "ahead" : "", at - m.at)));
  if (asks) note(() => add("pick", "game", "ahead", at - asks.at));
  answer.then(() => note(() => add("did", type)), (e) => note(() => add("no", type, e.message)));
}

// ---------- what goes wrong, and how quick it is ----------

/** Where, and what kind of mistake: the message without addresses, numbers and anything in quotes. The server keeps only words that are the browser's own. */
export function bad(e, file = "") {
  const at = /\/static\/([\w-]+)\.js[^:]*:(\d+)/.exec(`${e?.stack || ""} ${file}`);
  if (!at || wrong.size > 20 || wrong.has(at[0])) return;
  wrong.add(at[0]);
  const words = `${e?.name || ""} ${e?.message || ""}`.replace(/\w+:\/\/\S*|(["'`\u201C]).*?["'`\u201D]|\d+|[^ -~]/g, " ").slice(0, 100);
  note(() => add("error", at[1], words, +at[2]));
}
export function online(yes) {
  if (!yes) lost ||= now();
  else if (lost) { const ms = now() - lost; lost = 0; note(() => { add("gone", "socket", "", ms); page(); }); } // perhaps another server: it knows nothing about this page
}
function page() {
  const w = document.documentElement.clientWidth, h = document.documentElement.clientHeight;
  add("page", Math.min(w, h) < 500 ? "phone" : w < 900 ? "tablet" : "laptop", matchMedia("(pointer: coarse)").matches ? "touch" : "mouse", 0);
}

/** tell(message): sends it or drops it. state(): the newest one. rtt(): ms, or null. Returns how to stop. */
export function start({ tell, state, rtt }) {
  on?.stop();
  const all = new AbortController(), { signal } = all, quiet = { signal, capture: true, passive: true };
  let frames = 0, longest = 0, watch = null;
  const kind = globalThis.PerformanceObserver?.supportedEntryTypes?.find((t) => t === "long-animation-frame" || t === "longtask"); // Safari and Firefox count none
  if (kind) { watch = new PerformanceObserver((list) => { if (document.hidden) return; for (const { duration } of list.getEntries()) { frames++; longest = Math.max(longest, duration); } }); watch.observe({ type: kind }); }
  const timers = [setInterval(flush, EVERY), setInterval(() => {
    if (document.hidden) return;
    if (rtt() !== null) add("speed", "trip", "", rtt());
    if (!watch) return;
    add("slow", "frames", "", Math.min(200, frames));
    if (frames) add("speed", "longest", "", longest);
    frames = longest = 0;
  }, 60_000)];
  for (const t of ["click", "pointerup"]) document.addEventListener(t, press, quiet);
  document.addEventListener("keydown", () => { input = now(); }, quiet); // when, never which
  document.addEventListener("visibilitychange", () => { if (document.hidden) flush(); }, { signal });
  addEventListener("error", (e) => bad(e.error || e, `${e.filename}:${e.lineno}`), { signal });
  addEventListener("unhandledrejection", (e) => bad(e.reason), { signal });
  on = { tell, state, stop() { flush(); all.abort(); watch?.disconnect(); timers.forEach(clearInterval); on = mine = null; lost = 0; out = []; notes = []; places.clear(); for (const k in here) delete here[k]; } };
  page();
  return on.stop;
}

const was = { ...cfg };
onLook((k) => {
  if (k === "usage" && !cfg.usage) { out = []; notes = []; }
  if (SETTINGS.includes(k) && was[k] !== cfg[k]) add("set", k); // looks.js also says so when a file of its own has come
  was[k] = cfg[k];
});
// Switched off in another tab of this browser: off here too.
addEventListener("storage", (e) => { if (e.key === "poker-table") try { cfg.usage = JSON.parse(e.newValue)?.usage !== false; if (!cfg.usage) out = []; } catch { /* not ours */ } });
