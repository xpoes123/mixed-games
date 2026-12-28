// The side panel: people and host tools, ledger and rebuys, chat, settings, log.
// Also the small pieces the shell shares: el, toast, dialogs, wording. Other people's text only ever goes in as text nodes.

import { CHOICES, FACES, backOf, cfg, clothOf, onLook, setLook, swatch } from "./looks.js";
import { REUSED, entries, pressed, ready, remember, runsOut } from "./families.js";
import { amount, hasCents, keys, line, num, setCents, signed, whole } from "./money.js";
import { dealtIn, midway, wantsBet } from "./house.js";
import { showRules } from "./rules.js";
import { laterRow } from "./evening.js";
import { showNews } from "./news.js";
import { snd } from "./sound.js";
import { EMOTES, isEmote } from "./talk.js";

export { num };
const clock = (at) => new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const GAMES = { nlhe: "No Limit Hold'em", pineapple: "Crazy Pineapple", plo: "Pot Limit Omaha", plo5: "5-Card Pot Limit Omaha", plo6: "6-Card Pot Limit Omaha", sohe: "Simultaneous Omaha Hold'em",
  sobacc: "SOHE Omahabac", sojack: "SOHE Omahajack", sodraw: "SOHE Drawmaha", sodrawbacc: "SOHE Drawmabacc", tictac: "Tic Tac Tomaha", tesseract: "Tic Tac Tesseract", auction: "Auction Hold'em", auctionplo: "Auction Omaha", crayfish: "Crayfish",
  drawmaha: "Drawmaha", drawmaha49: "Drawmaha 49", omahabac: "Omahabac", omahajack: "Omahajack", drawmabacc: "Drawmabacc", drawmajack: "Drawmajack", tictacbacc: "Tic Tac Drawmabacc", pass49: "Omaha 49 Pass" };
const NOT_YET = []; // games the table cannot play yet
const SHORT = { nlhe: "Hold'em", pineapple: "Pineapple", plo: "PLO", plo5: "PLO5", plo6: "PLO6", sohe: "SOHE", tictac: "Tic Tac", tesseract: "Tesseract", auction: "Auction", auctionplo: "Auction PLO", tictacbacc: "Tic Tac Bacc", pass49: "Pass 49", blackjack: "Blackjack", baccarat: "Baccarat", random: "Random" };
export const RANDOM = "random"; // in place of a game: drawn just before the deal
export const DOUBLE = ["auction", "auctionplo", "crayfish", "nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "sojack", "tictac", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "pass49"]; // can be dealt with two boards, as in poker/games.py
const NO_DOUBLE = [["Tic Tac Tesseract", ["tesseract"]], ["SOHE Drawmaha", ["sodraw"]], ["SOHE Drawmabacc", ["sodrawbacc"]]], listed = (L) => L.join(" or "); // the others, in words
export const canDouble = (id, games) => DOUBLE.includes(id) || id === RANDOM && games.some((g) => DOUBLE.includes(g));
const CROWDED = ["tesseract", "tictacbacc"]; // small on a phone, as is every game with two boards. Pictures at 360 by 560 decided
export const crowded = (id, double) => !!double || CROWDED.includes(id);
/** What to say at those while somebody plays on a phone, else nothing. The host learns how many, whoever else picks the game only that. */
export const onPhones = (s) => s.phones ? (s.phones.length ? `Small on ${s.phones.length} phone${s.phones.length > 1 ? "s" : ""}` : "") : s.choosing?.small ? "Small on phones" : "";
export const shortName = (id, double) => (SHORT[id] || gameName(id)) + (double ? " ×2" : "");
export const gameName = (id, double) => (GAMES[id] || SHORT[id] || id) + (double ? ", double board" : "");
export const dealersChoice = (t) => t.choice === "hand" || t.choice === "orbit"; // else nobody picks: "off" is in order, "random" by chance
/** Random games, and the next one is not drawn yet. */
export const undrawn = (t) => t.choice === "random" && t.games.length > 1 && !t.hands_left;
/** Where nobody picks, the host's setting is for every hand of the games that can. */
export const comesDouble = (t, id) => t.choice === "random" ? id === t.game && !!t.drawn?.double : !!t.double && !dealersChoice(t) && DOUBLE.includes(id);
const chipsSay = () => (keys() === "decimal" ? `Type an amount like 20 or 0.50, up to ${num(MOST)}.` : "Type a number of chips, up to 10,000,000.");
const CHIPS = { type: "text", get inputmode() { return keys(); }, autocomplete: "off", maxlength: 10, required: true }; // copied for each field, so each gets the keys of its table
export const PIN = { type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 6, pattern: "[0-9]{6}", title: "6 digits" };

const WHY = {
  no_double: "None of these games can have two boards.",
  cents_late: "This table has played with whole chips. For cents, open a new table.",
  offline: "No connection. Try again in a moment.", server: "That did not work. Nothing was changed.",
  invalid: "That was not accepted. Check what you typed.", forbidden: "Only the host can do that.",
  flip_open: "A flip is already on.", flip_too_big: "A flip needs 2 connected players with chips, and one with that many.", no_flip: "The flip is already over.",
  flip_short: "You have no chips for a flip.", flip_wait: "Wait a moment before you propose another flip.", flip_nobody: "They have no chips now, or are not connected.",
  below_bought_in: "You have already bought in more than that.", own_limit: "That would take you past your own limit. You can change it under your name in the ledger.",
  comes_back: "They come back with what they left with. Let them buy in new first.",
  rebuy_waits: "You have asked for chips that would go past that. Take that back first.", no_request: "That request is gone.", no_person: "They are no longer at the table.",
  no_line: "That line cannot be changed right now. If their hand is still running, wait for its end.",
  wrong_pin: "That is not the PIN you have now. After 5 wrong tries it is locked for an hour, or until the host unlocks it.",
  pin_locked: "Too many wrong tries. The PIN is locked for an hour, or until the host unlocks it.",
  own_choice: "They sat out themselves. Only they can come back.",
  name_taken: "Someone at the table already has that name.", seat_taken: "That seat is taken.",
  table_full: "All 6 seats are taken.", watch_full: "10 people are watching already.", need_players: "Starting needs 2 players with chips.",
  slow_down: "Too many tries. Wait a few seconds.", unknown_type: "This table cannot do that yet.",
  closed: "This table is not taking requests right now.", declined: "The host said no. Try again in 5 minutes.",
  rebuy_open: "You already asked. Wait for the host.", no_rebuy: "That was already answered or taken back.",
  get too_many_chips() { return `That is more than ${num(MOST)} chips.`; }, already_member: "That browser already has a seat at this table.", busy: "Too many tables are open. Try again later.", origin: "Open the page from its own address.",
};
export const NAME = "That name does not work. Use letters of one alphabet only, and no invisible characters.";
export const MOST = 10_000_000; // the largest amount: chips, or hundredths at a table with cents
export const why = (e) => WHY[e.message] || WHY.server;

// ---------- small DOM tools ----------

/** el("button", {class, onclick, "aria-label": ..., disabled: true}, "text", node, ...) */
export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) node[k] = v;
    else if (k === "value") node.value = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
  return node;
}
const text = (node, s) => { if (node.textContent !== s) node.textContent = s; };
export const button = (label, onclick, cls = "btn") => el("button", { type: "button", class: cls, onclick }, label);
const field = (label, input, hint) => el("label", { class: "field" }, el("span", {}, label), input, hint && el("small", {}, hint));

/** A native menu for a number or null, from [value, label] pairs. A value that is not on it gets a line of its own, so saving never changes it. */
function menu(options, other) {
  const node = el("select"), fill = (list) => node.replaceChildren(...list.map(([v, label]) => el("option", { value: JSON.stringify(v) }, label)));
  fill(options);
  return {
    node,
    get value() { return JSON.parse(node.value); },
    set value(v) {
      fill(options.some(([o]) => o === v) ? options : [...options, [v, other(v)]]);
      node.value = JSON.stringify(v);
    },
  };
}

/** Keeps one node per key, so typing and focus survive the many states that change nothing here. make(item) -> {node, set(item)} */
function keyed(root, items, key, make) {
  const old = root.kept || new Map(), kept = new Map();
  let at = root.firstChild;
  for (const item of items) {
    const row = old.get(key(item)) || make(item);
    old.delete(key(item));
    kept.set(key(item), row);
    row.set(item);
    if (row.node === at) at = at.nextSibling;
    else root.insertBefore(row.node, at);
  }
  for (const row of old.values()) row.node.remove();
  root.kept = kept;
}

let toastTimer, skew = 0; // skew: the server's clock minus ours
export function toast(message) {
  const box = document.getElementById("toast");
  box.textContent = message;
  // A modal dialog is in the top layer, so the message has to be there too.
  if (box.showPopover) { if (box.matches(":popover-open")) box.hidePopover(); box.showPopover(); }
  box.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hush, 4000);
}
export function hush() {
  const box = document.getElementById("toast");
  box.classList.remove("on");
  if (box.hidePopover && box.matches(":popover-open")) box.hidePopover();
}

export async function copy(value, done) {
  try {
    await navigator.clipboard.writeText(value);
    toast(done);
  } catch {
    const area = el("textarea", { readonly: true, rows: 5, "aria-label": "Text to copy" });
    area.value = value;
    const d = dialog("Copy this", area);
    area.focus();
    area.select();
    return d;
  }
}

/** A plain modal. Resolves nothing; use ask() for a question. Removed from the page when closed. */
export function dialog(title, ...kids) {
  const d = el("dialog", { "aria-label": title }, el("h2", {}, title), ...kids);
  if (!kids.some((k) => k.matches?.("form"))) d.append(button("Close", () => d.close(), "btn wide"));
  // A press that starts on the backdrop closes; a drag out of a text field does not.
  d.onpointerdown = (e) => {
    const r = d.getBoundingClientRect();
    if (e.target === d && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) d.close();
  };
  d.onclose = () => d.remove();
  document.body.append(d);
  d.showModal();
  return d;
}

/** A question with optional fields {name: input}. onOk(values) may reject with an API code: the dialog stays and says why. */
export function ask({ title, body, fields = [], ok, danger, onOk }) {
  const error = el("p", { class: "error", role: "alert" });
  const yes = el("button", { class: danger ? "btn red" : "btn white" }, ok);
  const form = el("form", {}, body && el("p", {}, body), ...fields, error,
    el("div", { class: "pair" }, button("Cancel", () => d.close()), yes));
  const d = dialog(title, form);
  form.onsubmit = async (e) => {
    e.preventDefault();
    yes.disabled = true;
    error.textContent = "";
    try {
      await onOk();
      d.close();
    } catch (err) {
      error.textContent = err.say || why(err);
      yes.disabled = false;
    }
  };
  (form.querySelector("input") || yes).focus();
  form.querySelector("input")?.select();
  return d;
}
const say = (message) => Object.assign(new Error("say"), { say: message });

/** Runs a command from a button: no double clicks, and a refusal is said out loud. */
export async function run(promise, btn, done, words) {
  if (btn) btn.disabled = true;
  try {
    const reply = await promise;
    if (done) toast(done);
    return reply;
  } catch (e) {
    if (e.message !== "closed" && e.message !== "stale") toast(words?.[e.message] || why(e));
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ---------- questions used from more than one place ----------

export const myself = (s) => s.people.find((p) => p.id === s.you.id);
const flipSizes = (s) => [5, 25, 50].map((n) => n * (s.table.stakes.big_blind || 10));
const offersFlips = (s) => s.you.can.includes("approve"); // host and co-host. Anybody else's flip is a proposal, for the majority to decide
const myFlip = (s) => offersFlips(s) || s.flip_by?.person === s.you.id; // may this person call off the one that is on

/** The most a flip can be for: somebody here must have it. Who has less is in for all they have. */
function flipMost(s) {
  const has = (p) => s.ledger.find((r) => r.person === p.id)?.stack ?? p.stack; // with the chips bet in this hand
  const here = s.people.filter((p) => p.connected && !p.left).map(has).filter((n) => n > 0);
  return here.length > 1 && (offersFlips(s) || has(myself(s)) > 0) ? Math.max(...here) : 0;
}

/** The last flip of this table, to have it once more: its amount and its game, from the last ten hands. Null when that is not possible now. */
export function lastFlip(s) {
  const h = s.history.findLast((x) => x.kind === "flip"), sum = h?.each;
  return sum && !s.flip_by && s.you.can.includes("flip_start") && !((s.you.flip_wait || 0) > Date.now() + skew) && s.table.games.includes(h.game) && sum <= flipMost(s) ? { amount: sum, game: h.game } : null;
}
export const flipAgain = (send, last) => send("flip_start", last);
/** May this person let the proposal that is on go on without a majority. */
const mayApprove = (s) => !!s.flip_by?.vote && !s.flip_by.ok && s.you.can.includes("flip_ok");

/** Whose whole stack a flip can be for, you first. Who is all in may still win: it is what they have after the hand that counts. */
export function flipStacks(s) {
  const playing = midway(s) ? (s.hand || s.house).players.filter((p) => !p.folded).map((p) => p.person) : [];
  return s.people.filter((p) => p.connected && !p.left && (p.stack > 0 || playing.includes(p.id))).sort((a, b) => (a.seat - myself(s).seat + 6) % 6 - (b.seat - myself(s).seat + 6) % 6);
}

/** What a flip is dealt in without a choice, as _flip_game in poker/table.py: the game of the hand before, or the one chosen since. */
export function flipGame(s) {
  const last = s.hand && !s.hand.done ? s.hand : s.history.findLast((h) => h.kind !== "flip");
  return s.table.choice === "off" && last && s.table.games.includes(last.game) ? last.game : s.table.game;
}

/** The games of the table to pick one from, in place of the rest of the dialog `d` while it is open. A button beside the title says which one is on. */
function flipGames(d, now, moved) {
  const form = d.querySelector("form"), grid = el("div", { class: "modes", role: "group", "aria-label": "Game" }), cards = el("div", { class: "cards", role: "group" });
  const view = el("div", { class: "games", hidden: true }, grid, cards, button("Back", () => show(false), "btn wide"));
  let picked = null; // until then it is what comes without a choice
  const first = flipGame(now()), on = () => picked || flipGame(now());
  const name = el("b"), open = el("button", { type: "button", class: "game", "aria-expanded": "false", onclick: () => show(view.hidden) }, name);
  const choice = (label, id, title, more) => el("button", { type: "button", "aria-pressed": String(id === on()), title, onclick: () => pick(id, more) }, label);
  function pick(id, more) {
    picked = id;
    remember(id);
    more ? draw() : show(false); // a family opens into its games, everything else is done
  }
  function draw() {
    const all = entries(now().table.games), mine = (e) => e.games.includes(first), here = all.find((e) => e.games.includes(on()));
    grid.replaceChildren(...[...all.filter(mine), ...all.filter((e) => !mine(e))].map((e) => choice(e.name, pressed(e, on()), e.title, e.sizes.length > 0)), choice("Random", RANDOM, "Any of these games, drawn when the flip is dealt"));
    cards.hidden = !here?.sizes.length;
    cards.setAttribute("aria-label", here?.what === "Cards" ? "Number of cards" : here?.what || "");
    cards.replaceChildren(el("span", {}, here?.what || ""), ...(here?.sizes || []).map(([n, id]) => choice(String(n), id, gameName(id))));
    tell();
  }
  function tell() { text(name, shortName(on())); open.setAttribute("aria-label", `Game: ${gameName(on())}. Change`); }
  function show(yes) {
    view.hidden = !yes;
    form.hidden = yes;
    open.setAttribute("aria-expanded", String(yes));
    draw();
    yes ? grid.querySelector("[aria-pressed=true]")?.focus() : moved();
  }
  d.querySelector("h2").after(open);
  d.append(view);
  tell();
  return { get game() { return on(); }, tell };
}

const FLIP = "poker.flip"; // in this browser: {pick: 0 to 2 or "own", own: an amount, cents: the same at a table with cents}
/** One of three amounts or your own, with the last one chosen, so that Enter is enough. Or somebody's whole stack, which is never chosen
    from before; who proposes one has their own chosen first. `of`: whose stack is chosen already. Above it all the last flip, once more. */
export function askFlip(send, now, of) {
  const s = now(), offer = offersFlips(s), unit = s.table.cents ? "cents" : "own", secs = Math.ceil(((s.you.flip_wait || 0) - Date.now() - skew) / 1000);
  if (s.flip || s.flip_next) {
    if (!myFlip(s)) return toast(WHY.flip_open);
    if (mayApprove(s)) {
      const off = button("Call it off", async () => { if (await run(send("flip_cancel"), off)) d.close(); }, "btn wide redtext");
      const d = ask({ title: "Approve this flip?", ok: "Approve", fields: [off], body: "Then it needs no majority, only two who say yes. Nobody is in it without their own yes, you neither.", onOk: () => send("flip_ok") });
      return d;
    }
    return ask({ title: "Call off the flip?", ok: "Call it off", danger: true, onOk: () => send("flip_cancel") });
  }
  if (!offer && secs > 0) return toast(`You can propose another flip in ${secs} second${secs > 1 ? "s" : ""}.`);
  const sizes = flipSizes(s), most = flipMost(s);
  if (!most) return toast(offer || myself(s).stack ? WHY.flip_too_big : "You have no chips for a flip.");
  if (of && !flipStacks(s).some((p) => p.id === of)) return toast(WHY.flip_nobody);
  let last = {};
  try { last = JSON.parse(localStorage.getItem(FLIP)) || {}; } catch { /* storage blocked: nothing is remembered */ }
  const own = el("input", { ...CHIPS, required: false, value: last[unit] > 0 ? num(last[unit]) : "" });
  const ownField = field(["Your amount, ", el("i", {}, `up to ${num(most)} now`)], own);
  const radios = [...sizes, "own"].map((v) => el("input", { type: "radio", name: "flip", disabled: v > most, onchange: tidy }));
  const row = el("div", { class: `seg flips${sizes.some((n) => num(n).length > 7) ? " long" : ""}`, role: "radiogroup", "aria-label": "Amount" },
    radios.map((r, i) => el("label", {}, r, el("span", {}, i < 3 ? num(sizes[i]) : "Other"))));
  const stacks = flipStacks(s).map((p) => {
    const r = el("input", { type: "radio", name: "flip", onchange: tidy }), has = el("small"), x = { id: p.id, name: p.name, mine: p.id === s.you.id, r };
    x.node = el("label", { title: x.mine ? null : p.name }, r, el("span", {}, el("b", {}, x.mine ? "My stack" : p.name), has));
    x.set = () => { // the chips move on while this is open
      const at = flipStacks(now()).find((q) => q.id === p.id);
      r.disabled = !at;
      x.has = at?.stack || 0;
      text(has, at && !at.stack ? "all in" : num(x.has));
    };
    x.set();
    return x;
  });
  const whole = el("div", { class: "stacks", role: "radiogroup", "aria-label": "Or a whole stack" }, el("p", {}, "Or a whole stack"), stacks.map((x) => x.node));
  const body = el("span");
  function tidy() {
    const x = stacks.find((y) => y.r.checked), then = midway(now()) ? `after this ${now().hand ? "hand" : "round"}` : "";
    ownField.hidden = !radios[3].checked;
    text(body, x ? `Everyone in puts in what ${x.mine ? "you have" : `${x.name} has`}${then && ` ${then}`}, or all they have. No betting, best hand wins.${offer ? "" : ` More than half must say yes, or the host${then && ". You are asked too"}.`}`
      : `Everyone puts in this, or all they have. No betting, best hand wins.${offer ? then && ` It is asked ${then}.` : ` You are in. ${then ? `A${then.slice(1)} more` : "More"} than half must agree, or the host.`}`);
  }
  const other = (typed) => { radios[3].checked = true; tidy(); if (typed) own.value = typed; own.focus(); if (!typed) own.select(); };
  // A tap opens the phone's keys at once; the arrow keys only move the choice. A digit is the start of an amount.
  row.lastChild.onclick = (e) => { if (e.target !== radios[3]) { e.preventDefault(); other(); } };
  row.onkeydown = whole.onkeydown = (e) => { if (/^[\d.]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); other(e.key); } };
  const fits = sizes.findLastIndex((n) => n <= most), pick = last.pick === "own" ? 3 : [0, 1, 2].includes(last.pick) ? last.pick : 1;
  const start = of ? stacks.find((x) => x.id === of).r : !offer && stacks[0]?.mine ? stacks[0].r : pick === 3 || fits < 0 ? radios[3] : radios[Math.min(pick, fits)];
  start.checked = true;
  tidy();
  const before = !of && lastFlip(s), again = before && button(["Flip again: ", el("b", {}, `${s.table.games.length > 1 ? `${shortName(before.game)}, ` : ""}${num(before.amount)}`)], async () => { if (await run(flipAgain(send, before), again)) d.close(); }, "btn wide again");
  const d = ask({
    title: offer ? "Start a flip" : "Propose a flip", ok: offer ? "Start" : "Propose", fields: [again, row, ownField, whole].filter(Boolean), body,
    onOk: async () => {
      const x = stacks.find((y) => y.r.checked), game = games && { game: games.game };
      if (x) return send("flip_start", { of: x.id, amount: Math.max(1, x.has), ...game }); // what they have now, as shown. The server keeps who
      const i = radios.findIndex((r) => r.checked), chips = i === 3 ? amount(own.value) : sizes[i], top = flipMost(now());
      if (!(chips > 0)) throw say(chipsSay());
      if (chips > top) throw say(`At most ${num(top)} now. Nobody has more.`);
      await send("flip_start", { amount: chips, ...game });
      try { localStorage.setItem(FLIP, JSON.stringify({ ...last, pick: i === 3 ? "own" : i, ...(i === 3 && { [unit]: chips }) })); } catch { /* storage blocked */ }
    },
  });
  d.classList.add("flip");
  const games = s.table.games.length > 1 && flipGames(d, now, () => (radios.find((r) => r.checked) || stacks.find((x) => x.r.checked)?.r)?.focus());
  const fresh = setInterval(() => (d.isConnected && now() ? (stacks.forEach((x) => x.set()), tidy(), games && games.tell()) : clearInterval(fresh)), 500);
  start.focus();
}
export const usualStack = (s) => (s.table.stakes.big_blind || 10) * 100;
/** Rebuys this person may answer. A co-host may not approve their own, and the host's own needs no answer. */
export const openRebuys = (s) => s.you.can.includes("rebuy_answer") ? (s.rebuys || []).filter((r) => !r.approved && r.person !== s.you.id) : [];

const boughtIn = (s) => s.ledger?.find((r) => r.person === s.you.id)?.bought_in ?? 0;
/** Chips you may still buy before your own limit, or null if you set none. */
export const leftToBuy = (s) => s.you.limit ? Math.max(0, s.you.limit - boughtIn(s)) : null;
/** Chips the host lets you buy without asking: the credit line, or what was agreed for you alone. Never past your own limit. */
const free = (s) => Math.max(0, Math.min(s.you.credit ? s.you.credit - boughtIn(s) : 0, leftToBuy(s) ?? Infinity));

/** What one press on Rebuy asks for. */
export const usualRebuy = (s) => Math.min(leftToBuy(s) || Infinity, usualStack(s));
/** Has just lost everything while the next hand waits, while the game for it is chosen, or when too few are left to deal one. */
export const justBroke = (s) => s.you.can.includes("rebuy") && !!(s.rebuy_wait?.people.includes(s.you.id)
  || (s.choosing || !s.next_hand_at) && !midway(s) && !myself(s)?.stack && !s.you.sitting_out && (s.hand || s.house)?.players.some((p) => p.person === s.you.id));
/** Then the choice is in the row of buttons below the table (table.js), and no notice says it too (app.js). Not once they have asked, or have nothing left to buy. */
export const rebuyBelow = (s) => justBroke(s) && !(s.rebuys || []).some((r) => r.person === s.you.id) && leftToBuy(s) !== 0;

/** Who wants to buy up to some amount without asking, and this person may answer. Not a co-host's own. */
export const openBankrolls = (s) => s.you.can.includes("bankroll_answer") ? (s.bankrolls || []).filter((r) => r.person !== s.you.id) : [];
export const bankrollAsk = (r) => `${r.name} asks for a credit line of ${num(r.limit)}.`;

/** Your own limit, changed without buying. */
export function askBankroll(send, now) {
  const s = now(), had = boughtIn(s), top = el("input", { ...CHIPS, required: false, placeholder: "No limit", value: s.you.limit ? num(s.you.limit) : "" });
  ask({
    title: "Your limit", ok: "Save", fields: [field("Chips", top, "Leave it empty for no limit.")],
    body: `The most chips you will bring in all. So far that is ${num(had)}. It counts at once, and nobody can take you past it.`,
    onOk: async () => {
      const typed = top.value.trim(), limit = typed ? amount(typed) : null;
      if (typed && !(limit > 0 && limit <= MOST)) throw say(chipsSay());
      if (typed && limit < had && limit !== s.you.limit) throw say(`You have already bought in ${num(had)}.`);
      await send("bankroll", { limit });
      toast(!s.table.credit && limit > (s.you.credit || 0) && limit !== s.you.limit && s.table.host !== s.you.id ? "Saved. The host is asked for a credit line up to it." : "Saved.");
    },
  });
}

export function askRebuy(send, state) {
  const input = el("input", { ...CHIPS, value: num(usualRebuy(state)) });
  const mine = state.table.host === state.you.id, more = free(state), left = leftToBuy(state), top = el("input", { ...CHIPS, required: false, value: num(state.you.limit || 0) });
  ask({
    title: "Rebuy", ok: mine || more ? "Add chips" : "Ask for chips", fields: [field("Chips", input), left !== null && field("Your limit", top, `The most you will bring in all. ${num(left)} left.`)].filter(Boolean),
    body: more ? `Up to ${num(more)} you need not ask. The chips arrive between hands.${more === left ? "" : " For more the host is asked."}` : mine ? "The chips arrive between hands and go in the ledger." : "The host approves it. The chips arrive between hands.",
    onOk: async () => {
      const chips = amount(input.value), limit = left === null ? null : amount(top.value);
      if (!(chips > 0 && chips <= MOST) || left !== null && !(limit > 0 && limit <= MOST)) throw say(chipsSay());
      if (left !== null && boughtIn(state) + chips > limit) throw say(`That makes ${num(boughtIn(state) + chips)} in all, more than your limit.`);
      await send("rebuy", { amount: chips, ...(left !== null && limit !== state.you.limit && { limit }) });
    },
  });
}

/** Away from a practice table, which closes with it, to the start page. */
export const leavePractice = (send) => send("leave").catch(() => {}).finally(() => { location.href = "/"; });

/** Dealer's choice, ahead of time: every press counts at once, so there is nothing to save. */
export function askPick(send, now) {
  const small = el("p", { class: "note", role: "status" }); 
  const row = el("div"), cards = el("div", { role: "group", "aria-label": "Number of cards" }), bomb = el("div"), double = el("div"), t = now().table, all = entries(t.games);
  const always = el("input", { type: "checkbox", onchange: () => set({ always: always.checked })() }), every = el("label", { class: "check" }, always, "Every time I get the button");
  let pick = now().you.pick;
  const set = (change) => async (e) => {
    const next = change && { game: t.games[0], bomb: false, double: false, always: false, ...pick, ...change };
    if (next) next.double &&= canDouble(next.game, t.games);
    if (await run(send("pick_game", next || {}), e?.currentTarget)) { pick = next; remember(change?.game); }
    draw();
  };
  const choice = (label, on, change, title) => el("button", { type: "button", "aria-pressed": String(on), onclick: set(change), title }, label);
  function draw() {
    row.replaceChildren(choice("Ask me", !pick, null), ...(t.games.length > 1 ? [choice("Random", pick?.game === RANDOM, { game: RANDOM }, "Any of these games, drawn just before the deal")] : []), ...all.map((e) => choice(e.name, e.games.includes(pick?.game), { game: pressed(e, pick?.game) }, e.title)));
    const { sizes, what } = all.find((e) => e.games.includes(pick?.game)) || { sizes: [] };
    cards.hidden = !sizes.length;
    if (what) cards.setAttribute("aria-label", what === "Cards" ? "Number of cards" : what);
    cards.replaceChildren(el("span", {}, what || ""), ...sizes.map(([n, game]) => choice(String(n), pick.game === game, { game }, gameName(game))));
    bomb.hidden = !t.bomb || !pick;
    double.hidden = !t.double || !pick || !canDouble(pick.game, t.games);
    if (!double.hidden) double.replaceChildren(choice("One board", !pick.double, { double: false }), choice("Double board", pick.double, { double: true }));
    small.textContent = !pick ? "" : [crowded(pick.game, pick.double) && onPhones(now()), runsOut(pick.game, ready(now()), pick.double || t.run_twice !== "off") && REUSED].filter(Boolean).join(". ");
    small.hidden = !small.textContent;
    every.hidden = !pick;
    always.checked = !!pick?.always;
    if (pick) bomb.replaceChildren(choice("No bomb", !pick.bomb, { bomb: false }), choice(`Bomb ${num(Math.max(1, Math.round(t.bomb * t.stakes.big_blind)))}`, pick.bomb, { bomb: true }));
  }
  draw();
  dialog("Your game", el("div", { class: "ahead" }, el("p", {}, "Dealt when you get the button. Change it any time before that. Nobody sees it until then."), row,
    t.house && el("button", { type: "button", class: "bank", onclick: set(null) }, "For blackjack or baccarat, choose Ask me."), cards, bomb, double, small, every,
    button("Rules", () => showRules(t.games, !pick || pick.game === RANDOM ? t.game : pick.game, t.bomb > 0, t.straddle, t), "btn wide")));
}
export const canPick = (s) => dealersChoice(s.table) && s.you.can.includes("pick_game") && !s.choosing?.yours && (s.table.games.length > 1 || s.table.bomb > 0 || s.table.double && s.table.games.some((g) => DOUBLE.includes(g)));

/** From the page of somebody who watches: the normal request, for the host to say yes to. */
export function askSeat(send, now) {
  const s = now(), { back } = s.you, stack = el("input", { ...CHIPS, required: false, placeholder: "Table's usual buy-in" }), limit = el("input", { ...CHIPS, required: false, placeholder: "No limit set" }), note = el("input", { type: "text", maxlength: 140, autocomplete: "off" });
  ask({
    title: "Ask for a seat", ok: "Ask", body: (s.people.length > 5 ? "All 6 seats are taken now. The host can let you in when one is free." : "The host has to say yes. Until then you go on watching.")
      + (!back ? "" : back.stack ? ` You come back with ${num(back.stack)}, what you left with.` : " You come back with what you have left when the hand ends."),
    fields: [!back && field("Buy-in", stack, "Leave it empty for the usual amount."), field("Your limit", limit, "The most chips you will bring in all, the buy-in included. You can change it later."), field("Note to the host", note)].filter(Boolean),
    onOk: async () => {
      const chips = amount(stack.value), most = amount(limit.value);
      if (stack.value.trim() && !(chips > 0 && chips <= MOST) || limit.value.trim() && !(most > 0 && most <= MOST)) throw say(chipsSay());
      if (limit.value.trim() && most < (chips || 1)) throw say("Your limit counts the buy-in too, so it cannot be less than that.");
      await send("ask_seat", { ...(stack.value.trim() && { stack: chips }), ...(limit.value.trim() && { limit: most }), ...(note.value.trim() && { note: note.value.trim() }) });
    },
  });
}
export const canWatch = (s) => s.table.watch && s.you.can.includes("watch") && s.people.filter((p) => !p.left).length > 1;

export function askLeave(send, state) {
  if (state.you.watching) return ask({ title: "Stop watching?", ok: "Stop watching", body: "To come back, the host has to let you in again.", onOk: () => send("leave").catch((e) => { if (e.message !== "closed") throw e; }) });
  if (state.table.practice) return leavePractice(send); // nothing to lose there
  const me = myself(state), alone = state.people.filter((p) => !p.left).length < 2;
  const live = dealtIn(state), left = !live ? "" : state.hand ? "Your hand is folded and chips already bet stay in the pot. "
    : state.house.phase === "bets" && state.house.players.at(-1).person !== me.id ? "Your bet comes back. " : "This round is played to its end, and your chips in it still count. ";
  const aside = state.round?.people.find((x) => x.person === me.id)?.aside;
  const d = ask({
    title: "Leave the table?", ok: "Leave", danger: true, fields: [!alone && laterRow(send, state, Date.now() + skew, () => d.close()), canWatch(state) && button("Leave the seat and watch", async (e) => { if (await run(send("watch"), e.currentTarget)) d.close(); }, "btn wide")].filter(Boolean),
    body: alone ? "You are the last one here, so the table closes for good."
      : `${left}${aside ? `The ${num(aside)} you set aside for the ${state.round.kind === "stand" ? "stand-up" : "squid"} round goes to the others. ` : ""}You leave with ${num(me.stack)} chips and your seat opens up. The ledger keeps your result${me.stack ? ", and if you come back you come back with these chips" : ""}.`,
    onOk: () => send("leave").catch((e) => { if (e.message !== "closed") throw e; }),
  });
}

/** The way back from a lost phone. Who has a PIN types it first: the server wants it. */
function askPin(send, state) {
  const has = state.you.has_pin, old = el("input", { ...PIN, required: true }), next = el("input", { ...PIN, required: true });
  for (const i of [old, next]) i.addEventListener("input", () => { i.value = i.value.replace(/\D/g, ""); });
  ask({
    title: has ? "Change your PIN" : "Set a PIN", ok: "Save", fields: [has && field("The PIN you have now", old), field(has ? "New PIN" : "6-digit PIN", next)].filter(Boolean),
    body: "With your name and this PIN you get your seat back at once, on another phone or browser.",
    onOk: async () => { await send("set_pin", { pin: next.value, ...(has && { old: old.value }) }); toast("PIN saved."); },
  });
}

/** Someone uses the name of a seated player: a new device, or somebody else. */
export function askGiveSeat(send, request, person) {
  ask({
    title: `Give ${person.name}'s seat to this device?`, ok: "Give the seat",
    body: `Only do this if you know it is ${person.name}. The new device gets the seat, chips and cards. ` +
      (person.connected ? `${person.name}'s current device has 30 seconds to say no.` : "The old device is signed out."),
    onOk: () => send("approve", { request: request.id, replaces: person.id }),
  });
}

/** Two ledger lines of one person become one. Only the host can know that they are, so nothing is chosen ahead. */
function askSame(send, s, r) {
  const others = s.ledger.filter((x) => x.person !== r.person && !["earlier", "rake"].includes(x.person)).sort((a, b) => a.left - b.left);
  const pick = el("select", { required: true, onchange: () => show() }, el("option", { value: "" }, "Choose a player"), others.map((x) => el("option", { value: x.person }, x.left ? `${x.name} (left)` : x.name)));
  const result = el("p", { class: "note result", role: "status" });
  function show() {
    const x = others.find((o) => o.person === pick.value);
    text(result, x ? `${x.name}: ${afterwards(r, x)}.${x.left ? "" : ` The ${num(r.stack)} from before counts first, only the rest is bought in.`}` : "");
  }
  ask({
    title: `${r.name} is the same person as`, ok: "Make one line", fields: [pick, result],
    body: `${r.name} left with ${num(r.stack)}, bought in ${num(r.bought_in)}. Both lines become one. No chips move at the table, and you can undo it.`,
    onOk: () => send("merge", { line: r.person, into: pick.value }),
  });
}
/** Somebody who left with chips comes back with those. The host may let them buy in like somebody new, and take that back. */
const askAnew = (send, back, r) => back.free ? run(send("buy_in", { line: r.person, free: false })) : ask({
  title: `Let ${r.name} buy in new?`, ok: "Let them", onOk: () => send("buy_in", { line: r.person, free: true }),
  body: `${r.name} left with ${num(back.stack)} and would come back with exactly that. This lets them ask for any amount instead. The ledger keeps their result.`,
});
/** What the line of x says once r is in it. At the table their chips stay what they have in front of them. */
const afterwards = (r, x) => `bought in ${num(x.bought_in + r.bought_in - (x.left ? 0 : r.stack))}, ${x.left ? `left with ${num(x.stack + r.stack)}` : `now ${num(x.stack)}`}, net ${signed(x.net + r.stack - r.bought_in)}`;
const askApart = (send, s, m) => {
  const into = s.ledger.find((x) => x.person === m.into), net = m.stack - m.bought_in;
  ask({
    title: `Take ${m.name} apart again?`, ok: "Take apart", onOk: () => send("unmerge", { line: m.line }),
    body: `${m.name} gets a separate line again: bought in ${num(m.bought_in)}, left with ${num(m.stack)}, net ${signed(net)}. ${into.name} then has net ${signed(into.net - net)}. No chips move at the table.`,
  });
};

/** Who pays whom, so that everybody ends at 0: [{from, to, amount}]. Never more payments than people less one. Somebody who left and came back counts once.
 *  The rake gets its part like a player, and is never taken for one of that name.
 *  Equal amounts first, then the largest with the largest. ponytail: not always the fewest possible, that takes trying every group. */
export function settle(ledger) {
  const net = new Map();
  for (const r of ledger) { const key = r.person === "rake" ? 0 : r.name; net.set(key, (net.get(key) || 0) + r.net); }
  const side = (sign) => [...net].filter(([, n]) => n * sign > 0).map(([name, n]) => ({ name: name || "the rake", n: n * sign })), owe = side(-1), get = side(1), out = [];
  const most = (list) => list.reduce((a, b) => (b.n > a.n ? b : a));
  const pay = (a, b) => { const amount = Math.min(a.n, b.n); out.push({ from: a.name, to: b.name, amount }); a.n -= amount; b.n -= amount; };
  for (const a of owe) { const b = get.find((x) => x.n === a.n); if (b) pay(a, b); }
  for (;;) {
    const a = owe.filter((x) => x.n), b = get.filter((x) => x.n);
    if (!a.length || !b.length) return out;
    pay(most(a), most(b));
  }
}
const settleText = (s) => settle(s.ledger).map((p) => `${p.from} pays ${p.to} ${num(p.amount)}`);
export function showSettle(s) {
  const lines = settle(s.ledger);
  dialog("Settle up", lines.length ? el("ul", { class: "settle" }, lines.map((p) => el("li", {}, el("span", {}, el("b", {}, p.from), " pays ", el("b", {}, p.to)), el("b", {}, num(p.amount))))) : el("p", {}, "Nobody owes anything."),
    s.ledger.some((r) => r.person === "rake") && el("p", { class: "note" }, "The rake is nobody's at the table. Agree on who keeps it."),
    el("p", { class: "note" }, midway(s) ? "Up to the last hand. The one being played is not in it yet." : "Up to the last hand."), lines.length > 0 && button("Copy", () => copy(settleText(s).join("\n"), "Payments copied."), "btn wide"));
}

const byNet = (ledger) => [...ledger].sort((a, b) => (a.person === "rake") - (b.person === "rake") || b.net - a.net || a.name.localeCompare(b.name));
const ledgerText = (s) => [`${s.table.title}, ${new Date().toLocaleDateString([], { day: "numeric", month: "short" })}`,
  ...byNet(s.ledger)
    .map((r) => r.person === "rake" ? `Rake: ${num(r.stack)}` : `${r.name}: ${signed(r.net)} (in ${num(r.bought_in)}, ${r.left ? "left with" : "now"} ${num(r.stack)})`), ...settleText(s)].join("\n");

// ---------- the panel ----------

const TABS = [["players", "Players", "P"], ["ledger", "Ledger", "L"], ["chat", "Chat", "T"], ["settings", "Settings", "S"], ["log", "Log", "E"]];

export function mountPanel(root, { send, code }) {
  let state, tab = "players", seenChat = null, shut = true, seals = "";
  const views = {
    players: playersView(send, code, () => state), ledger: ledgerView(send, () => state), chat: chatView(send),
    settings: settingsView(send, () => state), log: logView(),
  };
  const tabs = {};
  const bar = el("div", { role: "tablist", class: "tabs", "aria-label": "Table panel" }, TABS.map(([id, label, key]) =>
    tabs[id] = el("button", { type: "button", role: "tab", id: `tab-${id}`, "aria-controls": `view-${id}`, title: `${label} (${key})`,
      onclick: () => open(id) }, label, el("i", { class: "dot", hidden: true }))));
  bar.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const list = TABS.filter(([id]) => !tabs[id].hidden), i = list.findIndex(([id]) => id === tab);
    open(list[(i + step + list.length) % list.length][0]);
    tabs[tab].focus();
  };
  const back = button("Your turn. Back to the table", () => close(), "btn white turn");
  const grip = el("div", { class: "grip" });
  const shutter = button("", () => close(), "icon");
  shutter.setAttribute("aria-label", "Close panel");
  shutter.append(icon("close"));
  root.replaceChildren(grip, el("div", { class: "tabrow" }, bar, shutter), back,
    ...TABS.map(([id]) => Object.assign(views[id].node, { id: `view-${id}` })));
  for (const [id] of TABS) {
    views[id].node.setAttribute("role", "tabpanel");
    views[id].node.setAttribute("aria-labelledby", `tab-${id}`);
    views[id].node.classList.add("view");
  }

  // Phones: pull the sheet down by its top edge to put it away.
  let from = null;
  grip.onpointerdown = (e) => { from = e.clientY; grip.setPointerCapture(e.pointerId); root.classList.add("drag"); };
  grip.onpointermove = (e) => { if (from !== null) root.style.translate = `0 ${Math.max(0, e.clientY - from)}px`; };
  grip.onpointerup = grip.onpointercancel = (e) => {
    if (from === null) return;
    root.classList.remove("drag");
    root.style.translate = "";
    if (e.type === "pointerup" && e.clientY - from > 70) close();
    from = null;
  };

  function show() {
    root.classList.toggle("open", !shut);
    root.inert = shut;
    for (const [id] of TABS) {
      tabs[id].setAttribute("aria-selected", id === tab);
      tabs[id].tabIndex = id === tab ? 0 : -1;
      views[id].node.hidden = id !== tab;
    }
    draw();
    root.dispatchEvent(new Event("panel"));
  }
  function draw() {
    if (!state) return;
    tabs.ledger.hidden = !!state.you.watching;
    if (state.you.watching && tab === "ledger") { tab = "players"; return show(); }
    const last = state.chat.at(-1)?.at || 0;
    if (seenChat === null || !shut && tab === "chat") seenChat = last;
    const dot = {
      players: (state.requests || []).length > 0, chat: unread() > 0,
      ledger: openRebuys(state).length + openBankrolls(state).length > 0,
    };
    for (const [id] of TABS) tabs[id].lastChild.hidden = !dot[id];
    back.hidden = !state.legal && !state.choosing?.yours && !state.house?.legal && !wantsBet(state);
    if (!shut) views[tab].update(state, seals);
  }
  const unread = () => state ? state.chat.filter((c) => c.at > (seenChat ?? 0) && c.person !== state.you.id && !isEmote(c.text)).length : 0;

  function open(id) {
    if (id && views[id]) tab = id;
    shut = false;
    show();
    if (id === "chat") views.chat.focus();
  }
  function close() {
    if (root.contains(document.activeElement)) document.activeElement.blur();
    shut = true;
    show();
  }
  show();
  return {
    /** The settings at Appearance, or away again. */
    look() {
      if (!shut && tab === "settings" && views.settings.section() === "look") return close();
      views.settings.section("look");
      open("settings");
    },
    update(next) { state = next; setCents(next.table.cents); skew = next.now - Date.now(); draw(); },
    open, close, unread,
    /** The last lines were read elsewhere. */
    read() { seenChat = state?.chat.at(-1)?.at || seenChat; draw(); },
    toggle(id) { if (!shut && tab === id) close(); else open(id); },
    get tab() { return shut ? null : tab; },
    setSeals(line) { seals = line; if (tab === "log") draw(); },
    destroy() { views.settings.destroy(); root.replaceChildren(); root.classList.remove("open"); shut = true; },
  };
}

// ---------- players ----------

function playersView(send, code, now) {
  const waiting = el("div", { class: "rows" }), people = el("div", { class: "rows" });
  const head = el("h3", {}, "Asking for a seat"), count = el("h3");
  const link = button("Copy link", () => copyLink(code), "btn wide"), friends = button("New table with friends", () => leavePractice(send), "btn wide");
  const note = el("p", { class: "note" }, "Friends open the link and ask for a seat. Nobody sits down until the host approves.");
  const eyes = el("h3"), watchers = el("div", { class: "rows" });
  const node = el("div", {}, head, waiting, count, people, eyes, watchers, link, note, friends);

  function request(first) {
    const name = el("b"), about = el("p", { class: "note" }), info = el("p", { class: "note" });
    const chips = el("input", { ...CHIPS, value: num(first.stack || 0) }), seat = el("select"), top = el("input", { ...CHIPS, required: false, placeholder: now().table.credit ? num(now().table.credit) : "None", value: first.limit && !now().table.credit ? num(first.limit) : "" }), offered = top.value;
    const before = el("p", { class: "note result" }), same = el("select", { onchange: () => sums() }), sameField = field("Ledger", same);
    chips.oninput = () => sums();
    const rename = el("input", { type: "text", maxlength: 20, autocomplete: "off", value: first.name });
    const renameField = field("Name at the table", rename);
    const yes = button("Approve", (e) => {
      const other = rename.value.trim() && rename.value.trim() !== r.name && { name: rename.value.trim() };
      if (r.watch) return run(send("approve", { request: r.id, ...other }), e.currentTarget, "", other && { invalid: NAME });
      const stack = held() || amount(chips.value);
      if (!(stack > 0 && stack <= MOST)) return toast(chipsSay());
      const extra = seat.value === "" ? {} : { seat: Number(seat.value) }, limit = top.value.trim() ? amount(top.value) : stack; // empty: every rebuy asks
      if (!(limit > 0 && limit <= MOST)) return toast(chipsSay());
      if (top.value.trim() !== offered) extra.limit = limit;
      if (rename.value.trim() && rename.value.trim() !== r.name) extra.name = rename.value.trim();
      if (same.value && !sameField.hidden) extra.line = same.value;
      run(send("approve", { request: r.id, stack, ...extra }), e.currentTarget, "", extra.name && { invalid: NAME });
    }, "btn white");
    const no = button("Decline", (e) => run(send("decline", { request: r.id }), e.currentTarget));
    const give = button("", () => askGiveSeat(send, r, now().people.find((p) => p.id === r.same_name_as)), "btn wide");
    const form = el("div", {}, el("div", { class: "two" }, field("Chips", chips), field("Credit line", top)), sameField, before, field("Seat", seat));
    const pair = el("div", { class: "pair" }, no, yes);
    const anew = button("", (e) => run(send("buy_in", { ...(same.value ? { line: same.value } : { request: r.id }), free: !!held() }), e.currentTarget), "sub");
    before.after(anew);
    let r = first, free = null, lines = null;
    /** The stack they come back with, as somebody who left with chips. 0: it can be chosen. */
    const left = () => now().comes_back?.find((x) => x.line === same.value);
    const held = () => same.value ? left() && !left().free ? left().stack : 0 : r.back?.with || 0;
    /** With the chips typed above, what the ledger will say for somebody who was here before. */
    function sums() {
      const old = r.back || now().ledger.find((x) => x.person === same.value), with_ = held();
      if (chips.disabled !== !!with_) { chips.disabled = !!with_; if (!with_) chips.value = num(r.stack); }
      if (with_) chips.value = num(with_);
      const stack = amount(chips.value);
      anew.hidden = !now().you.can.includes("buy_in") || !!r.back?.waits || !with_ && !(same.value ? left() : r.back?.stack);
      text(anew, with_ ? "Let them buy in new" : "Back with what they left with");
      const who = r.back ? "Was here before in this browser" : old?.name;
      text(before, !old ? "" : r.back?.waits ? "Their last hand still runs. They come back with what is left after it."
        : with_ ? `${who}, bought in ${num(old.bought_in)}. Comes back with the ${num(with_)} they left with.`
        : `${who}${r.back ? " and" : ""} left with ${num(old.stack)}, bought in ${num(old.bought_in)}.${stack > 0 && stack <= MOST ? ` With ${num(stack)} now, bought in becomes ${num(old.bought_in - old.stack + stack)}.` : ""}`);
      before.hidden = !old;
    }
    return {
      node: el("div", { class: "card request" }, name, about, info, give, renameField, form, pair),
      set(next) {
        r = next;
        const s = now(), twin = s.people.find((p) => p.id === r.same_name_as);
        text(name, r.name);
        text(about, [r.watch ? "Wants to watch." : r.wants_back ? "Wants their seat back." : r.watching && "Is watching.", r.note && `"${r.note}"`, r.played_before && !r.back && "Has played at this table before."].filter(Boolean).join(" "));
        about.hidden = !about.textContent;
        const host = s.you.can.includes("kick");
        text(info, r.replaces ? "Seat handed over. It moves when the hand ends and the old device has had its chance to say no."
          : r.refused ? `${twin ? twin.name : "The player"} said no from the current device.`
          : twin ? `${twin.name} is already seated. This may be ${twin.name} on a new device${host ? "." : ". Only the host can hand the seat over."}` : "");
        info.hidden = !info.textContent;
        give.hidden = !twin || !host || !!r.replaces || r.watch;
        if (twin) text(give, `Give ${twin.name}'s seat back`);
        renameField.hidden = !twin || !!r.replaces;
        yes.hidden = !!r.replaces;
        form.hidden = yes.hidden || r.watch;
        const near = r.back ? [] : s.ledger.filter((x) => r.near?.includes(x.person)), key = JSON.stringify(near.map((x) => [x.person, x.name]));
        if (key !== lines) {
          const was = same.value;
          same.replaceChildren(el("option", { value: "" }, "New line"), ...near.map((x) => el("option", { value: x.person }, `Same person as ${x.name}, who left`)));
          same.value = near.some((x) => x.person === was) ? was : "";
          lines = key;
        }
        sameField.hidden = !near.length || r.watch;
        sums();
        const open = [0, 1, 2, 3, 4, 5].filter((i) => !s.people.some((p) => p.seat === i));
        if (String(open) !== free) {
          const was = seat.value;
          seat.replaceChildren(el("option", { value: "" }, open.length ? "First free" : "None free"), ...open.map((i) => el("option", { value: i }, `Seat ${i + 1}`)));
          seat.value = open.includes(Number(was)) && was !== "" ? was : "";
          free = String(open);
        }
      },
    };
  }

  function person(first) {
    let p = first;
    const name = el("b"), tags = el("small"), stack = el("span", { class: "num" });
    const act = (label, fn, cls = "btn") => button(label, fn, cls);
    const cohost = act("", (e) => run(send("cohost", { person: now().table.cohost === p.id ? null : p.id }), e.currentTarget));
    const unlock = act("Unlock PIN", (e) => run(send("unlock_pin", { person: p.id }), e.currentTarget, "PIN unlocked."));
    const sit = act("", (e) => run(send(p.sitting_out ? "put_in" : "put_out", { person: p.id }), e.currentTarget));
    const tools = el("div", { class: "tools", hidden: true }, sit,
      act("Set chips", () => {
        const input = el("input", { ...CHIPS, value: num(p.stack) });
        ask({ title: `Set ${p.name}'s chips`, ok: "Set", fields: [field("Chips", input)],
          body: "The change goes in the ledger as chips bought or handed back. During a hand it waits for the end.",
          onOk: async () => {
            const n = amount(input.value);
            if (!(n >= 0 && n <= MOST)) throw say(chipsSay());
            await send("set_stack", { person: p.id, stack: n });
          } });
      }),
      act("Credit line", () => {
        const s = now(), had = s.credits?.find((x) => x.person === p.id)?.limit, input = el("input", { ...CHIPS, required: false, placeholder: s.table.credit ? num(s.table.credit) : "None", value: had ? num(had) : "" });
        ask({ title: `Credit line for ${p.name}`, ok: "Save", fields: [field("Chips", input, s.table.credit ? `Leave it empty for what everybody has, ${num(s.table.credit)}.` : "Leave it empty to be asked every time.")],
          body: `Up to this many chips in all, ${p.name} buys in again without asking you. So far that is ${num(s.ledger.find((r) => r.person === p.id)?.bought_in ?? 0)}.`,
          onOk: async () => {
            const typed = input.value.trim(), limit = typed ? amount(typed) : null;
            if (typed && !(limit > 0 && limit <= MOST)) throw say(chipsSay());
            await send("credit", { person: p.id, limit });
          } });
      }),
      cohost,
      act("Make host", () => ask({ title: `Make ${p.name} the host?`, ok: "Make host",
        body: "You stay in your seat and lose the host tools.", onOk: () => send("transfer", { person: p.id }) })),
      unlock,
      act("Remove", () => ask({ title: `Remove ${p.name}?`, ok: "Remove", danger: true,
        body: "They are signed out at once and lose the seat. They can ask again after 5 minutes.", onOk: () => send("kick", { person: p.id }) }), "btn redtext"));
    const phone = el("span", { class: "phone", role: "img", "aria-label": "On a phone", title: "On a phone" }, icon("phone"));
    const more = button("Manage", () => { tools.hidden = !tools.hidden; more.setAttribute("aria-expanded", !tools.hidden); }, "btn small");
    more.setAttribute("aria-expanded", "false");
    return {
      node: el("div", { class: "person" }, el("div", { class: "line" }, el("div", { class: "who" }, name, phone, tags), stack, more), tools),
      set(next) {
        p = next;
        const s = now(), self = p.id === s.you.id, locked = (s.pin_locked || []).includes(p.id);
        text(name, p.name);
        text(tags, [self && "You", p.bot && "Bot", p.id === s.table.host && "Host", p.id === s.table.cohost && "Co-host", p.left && "Left",
          !p.left && !p.connected && "Offline", p.away ? "Away" : p.sitting_out && "Sitting out", locked && "PIN locked"].filter(Boolean).join(", "));
        phone.hidden = !s.phones?.includes(p.id);
        text(stack, num(p.stack));
        const all = s.you.can.includes("set_stack"), can = (all || s.you.can.includes("put_out") && !self) && !p.left && !s.table.practice; // a stand-in can only sit people out
        more.hidden = !can;
        more.setAttribute("aria-label", `Manage ${p.name}`);
        if (!can) tools.hidden = true;
        [...tools.children].forEach((b, i) => { b.hidden = i > 1 && self || i > 0 && !all || i === 0 && self; }); // Set chips is also for yourself
        unlock.hidden = !locked;
        text(sit, p.sitting_out ? "Deal in" : "Sit out next hand");
        text(cohost, p.id === s.table.cohost ? "Remove co-host" : "Make co-host");
      },
    };
  }
  function watcher(first) {
    let w = first;
    const name = el("b"), tags = el("small"), out = button("Remove", () => ask({ title: `Remove ${w.name}?`, ok: "Remove", danger: true,
      body: "They stop watching at once. They can ask again after 5 minutes.", onOk: () => send("kick", { person: w.id }) }), "btn small");
    out.setAttribute("aria-label", `Remove ${w.name}`);
    return { node: el("div", { class: "person" }, el("div", { class: "line" }, el("div", { class: "who" }, name, tags), out)), set(next) {
      w = next;
      const s = now();
      text(name, w.name);
      text(tags, [w.id === s.you.id && "You", !w.connected && "Offline"].filter(Boolean).join(", "));
      out.hidden = !s.you.can.includes("kick");
    } };
  }
  return {
    node,
    update(s) {
      text(eyes, `${s.watchers.length} watching`);
      eyes.hidden = !s.watchers.length;
      keyed(watchers, s.watchers, (w) => w.id, watcher);
      const requests = s.requests || [];
      head.hidden = !requests.length;
      text(head, requests.some((r) => r.watch) ? "Asking to come in" : "Asking for a seat");
      keyed(waiting, requests, (r) => r.id, request);
      text(count, s.table.practice ? "Players" : `${s.people.length} of 6 seats taken`);
      link.hidden = note.hidden = !!s.table.practice;
      friends.hidden = !s.table.practice;
      keyed(people, s.people, (p) => p.id, person);
    },
  };
}
export const copyLink = (code) => copy(`${location.origin}/t/${code}`, "Link copied. Send it to your friends.");

// ---------- ledger ----------

function ledgerView(send, now) {
  let lines = null;
  const asks = el("div", { class: "rows" }), tops = el("div", { class: "rows" }), body = el("tbody"), none = el("p", { class: "note" }, "No ledger yet.");
  const table = el("table", {}, el("thead", {}, el("tr", {}, ["Name", "Bought in", "Now", "Net"].map((h) => el("th", { scope: "col" }, h)))), body);
  const rebuy = button("Rebuy", () => askRebuy(send, now()), "btn white");
  const share = button("Copy", () => copy(ledgerText(now()), "Ledger copied."));
  const even = button("Settle up", () => showSettle(now()), "btn wide");
  const rounds = el("div"), past = el("section", { class: "rounds" }, el("h3", {}, "Rounds with a bank"), rounds);
  const node = el("div", {}, asks, tops, table, none, el("div", { class: "pair" }, share, rebuy), even, past,
    el("p", { class: "note" }, "Play chips. Net is chips now minus chips bought. The numbers move when a hand ends."));
  // Under your own line, and only you see it: the most you will bring in all, and what you need not ask for.
  const mineRow = () => {
    const words = el("span");
    return { node: el("tr", { class: "mine" }, el("td", { colspan: 4 }, el("div", {}, words, el("button", { type: "button", class: "link", "aria-label": "Change your limit", onclick: () => askBankroll(send, now) }, "Change")))),
      set: ({ limit, more }) => text(words, `${limit ? `Your limit ${num(limit)}` : "You set no limit"}${more ? `. ${num(more)} more without asking` : ""}`) };
  };
  const row = (first) => {
    if (first.mine) return mineRow();
    let r;
    const cells = [el("th", { scope: "row" }), el("td"), el("td"), el("td")], name = el("span"), joined = el("div");
    const same = button("Same person as…", () => askSame(send, now(), r), "sub"), anew = button("", () => askAnew(send, now().comes_back.find((x) => x.line === r.person), r), "sub");
    cells[0].append(name, joined);
    return { node: el("tr", {}, cells), set(next) {
      r = next;
      const s = now(), rake = r.person === "rake"; // nobody's: no plus, and no colour
      (rake ? ["Rake", "", "", num(r.net)] : [r.left ? `${r.name} (left)` : r.name, num(r.bought_in), num(r.stack), signed(r.net)]).forEach((v, i) => text(i ? cells[i] : name, v));
      const ask = r.left && r.person !== "earlier" && !rake && s.you.can.includes("merge") && !s.table.practice && !s.people.some((p) => p.id === r.person);
      if (ask === !same.parentNode) ask ? name.after(same) : same.remove(); // not only hidden: a row says nothing but its numbers
      const mine = s.comes_back?.find((x) => x.line === r.person);
      if (mine) { text(anew, mine.free ? "May buy in new. Undo" : "Let them buy in new"); joined.before(anew); } else anew.remove();
      keyed(joined, (s.merged || []).filter((m) => m.into === r.person), (m) => m.line, (m) => ({ node: button(`With ${m.name}. Undo`, () => askApart(send, now(), m), "sub"), set(x) { m = x; } }));
      cells[3].className = rake ? "" : r.net < 0 ? "down" : r.net > 0 ? "up" : "";
    } };
  };
  return {
    node,
    update(s) {
      keyed(asks, s.rebuys || [], (r) => r.person, () => rebuyRow(send, now));
      keyed(tops, s.bankrolls || [], (r) => r.person, () => bankrollRow(send, now));
      const has = Array.isArray(s.ledger);
      table.hidden = share.hidden = even.hidden = !has;
      none.hidden = has;
      const own = s.you.can.includes("bankroll");
      keyed(body, byNet(s.ledger || []).flatMap((r) => own && r.person === s.you.id ? [r, { mine: true, person: "mine", limit: s.you.limit, more: free(s) }] : [r]), (r) => r.person, row);
      past.hidden = !s.house_past?.length;
      if (s.house_past !== lines) rounds.replaceChildren(...[...lines = s.house_past || []].reverse().map((r) => el("p", {}, el("b", {}, `${gameName(r.game)}, ${clock(r.at)}`),
        el("span", {}, [`${r.bank} (bank)\u00a0${signed(r.won)}`, ...r.players.filter((p) => p.bet).map((p) => `${p.name}\u00a0${signed(p.net)}`)].join(", ")))));
      rebuy.hidden = !s.you.can.includes("rebuy") || (s.rebuys || []).some((r) => r.person === s.you.id);
    },
  };
}

/** One rebuy: approve or decline for the host, take it back for the one who asked. */
function rebuyRow(send, now) {
  let r;
  const line = el("p"), chips = el("input", { ...CHIPS, "aria-label": "Chips" });
  const yes = button("Approve", (e) => {
    const n = amount(chips.value);
    if (!(n > 0 && n <= MOST)) return toast(chipsSay());
    run(send("rebuy_answer", { person: r.person, ok: true, amount: n }), e.currentTarget, "", { forbidden: "A co-host can give what was asked for, or less.", own_limit: `That is past the limit ${r.name} set. Only they can change it.` });
  }, "btn white");
  const no = button("Decline", (e) => run(send("rebuy_answer", { person: r.person, ok: false }), e.currentTarget));
  const undo = button("Take it back", (e) => run(send("rebuy_cancel"), e.currentTarget), "btn wide");
  const pair = el("div", { class: "trio" }, chips, no, yes);
  return {
    node: el("div", { class: "card" }, line, pair, undo),
    set(next) {
      if (!r || r.amount !== next.amount) chips.value = num(next.amount);
      r = next;
      const s = now(), mine = r.person === s.you.id;
      text(line, r.approved ? `${mine ? "You get" : `${r.name} gets`} ${num(r.amount)} when the hand ends.` : `${mine ? "You asked" : `${r.name} asks`} for ${num(r.amount)}${r.limit ? `, and a credit line of ${num(r.limit)}` : ""}.`);
      pair.hidden = !openRebuys(s).includes(r);
      undo.hidden = !mine;
    },
  };
}

/** Somebody wants to buy up to some amount without asking: yes or no for the host, take it back for the one who asked. */
function bankrollRow(send, now) {
  let r;
  const line = el("p"), reply = (ok) => (e) => run(send("bankroll_answer", { person: r.person, ok, limit: r.limit }), e.currentTarget);
  const pair = el("div", { class: "pair" }, button("Decline", reply(false)), button("Approve", reply(true), "btn white"));
  const undo = button("Take it back", (e) => run(send("bankroll", { limit: now().you.limit }), e.currentTarget), "btn wide");
  return {
    node: el("div", { class: "card" }, line, pair, undo),
    set(next) {
      r = next;
      const mine = r.person === now().you.id;
      text(line, `${mine ? `You asked for a credit line of ${num(r.limit)}.` : bankrollAsk(r)} Up to that in all ${mine ? "you buy" : "they buy"} in again without asking.`);
      pair.hidden = mine;
      undo.hidden = !mine;
    },
  };
}

// ---------- chat ----------

function chatView(send) {
  const lines = el("div", { class: "chat", role: "log", "aria-label": "Chat" });
  const input = el("input", { type: "text", maxlength: 200, autocomplete: "off", "aria-label": "Message", placeholder: "Message", enterkeyhint: "send" });
  const go = el("button", { class: "btn white" }, "Send");
  const form = el("form", { class: "say" }, input, go);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const words = input.value.trim();
    if (!words || go.disabled) return;
    if (await run(send("chat", { text: words }), go)) input.value = "";
  };
  const empty = el("p", { class: "note" }, "Nobody has said anything yet.");
  let last = "";
  return {
    node: el("div", { class: "chatview" }, empty, lines, el("div", { class: "faces" }, EMOTES.map(([e, name]) =>
      el("button", { type: "button", title: name, "aria-label": name, onclick: (ev) => run(send("chat", { text: e }), ev.currentTarget) }, e))), form),
    focus: () => { if (matchMedia("(hover:hover)").matches) input.focus(); },
    update(s) {
      const key = `${s.chat.length}/${s.chat.at(-1)?.at}/${s.chat.at(-1)?.person}`;
      if (key === last) return;
      const low = !last || lines.scrollHeight - lines.scrollTop - lines.clientHeight < 60;
      last = key;
      empty.hidden = s.chat.length > 0;
      lines.replaceChildren(...s.chat.map((c, i) => {
        const same = i && s.chat[i - 1].person === c.person && c.at - s.chat[i - 1].at < 120_000;
        return el("div", { class: c.person === s.you.id ? "me" : "" }, !same && el("small", {}, `${c.name}${c.watching ? " (watching)" : ""} ${clock(c.at)}`), el("p", {}, c.text));
      }));
      if (low) lines.scrollTop = lines.scrollHeight;
    },
  };
}

// ---------- which games, and who picks them: on the page for a new table and in the settings ----------

const HOW = [["off", "In order"], ["random", "Random"], ["dealer", "Dealer's choice"]], TURNS = [["hand", "Every hand"], ["orbit", "Once around"]];
const DRAWS = [["game", "Only the game"], ["all", "Full random"], ["bombs", "Only bombs"], ["double_bombs", "Only double board bombs"]];
/** The big blind is an input beside this form. A bomb is kept in big blinds, but everybody reads and types chips. `every`: the input for how many hands a game stays, if the page has one. */
export function gamesForm(prefix, big, every) {
  const boxes = Object.keys(GAMES).filter((id) => !NOT_YET.includes(id)).map((id) => [id, el("input", { type: "checkbox", name: "games", value: id })]);
  const kept = {}; // random games start with a new one for every hand, and what was there before comes back with the other two
  const radio = (name, change) => ([id]) => el("input", { type: "radio", name: prefix + name, value: id, oninput: change });
  const hows = HOW.map(radio("choice", (e) => {
    const chance = e.target.value === RANDOM;
    if (chance === (how === RANDOM)) { how = e.target.value; return; }
    how = e.target.value;
    kept[!chance] = [every?.value, bomb.value, own.value];
    const [hands, size, chips] = kept[chance] || (chance ? ["1", bomb.value, own.value] : kept[!chance]);
    if (every) every.value = hands;
    bomb.value = size;
    own.value = chips;
  })), turns = TURNS.map(radio("turns")), on = (list) => list.find((r) => r.checked).value;
  let how = "off", wasBomb = 0;
  const draws = el("select", {}, DRAWS.map(([value, label]) => el("option", { value }, label))), drawField = field("What is drawn", draws);
  const drawn = (...kinds) => how === RANDOM && kinds.includes(draws.value);
  const legend = el("legend", {}, "Games"), note = el("small"), smalls = el("small", { role: "status" }), reused = el("small", { role: "status" });
  const bomb = el("select"), own = el("input", { ...CHIPS, required: false, placeholder: "Chips each", "aria-label": "Chips each for a bomb pot" }), blind = () => amount(big.value) || 0;
  const bombField = field("Bomb pots", el("div", { class: "bombsize" }, bomb, own), " ");
  const twoBoards = el("input", { type: "checkbox" }), boardsText = document.createTextNode(""), doubleField = el("label", { class: "check" }, twoBoards, boardsText);
  const sizes = () => { // the same sizes in chips after the blinds change
    const was = bomb.value || "0", list = [["0", "Off"], ...[5, 10, 20].map((n) => [String(n), blind() ? `${num(n * blind())} each` : `${n} big blinds`]), ["own", "Custom"]];
    if ([...bomb.options].map((o) => o.text).join() !== list.map(([, label]) => label).join()) bomb.replaceChildren(...list.map(([value, label]) => el("option", { value }, label)));
    bomb.value = was;
    own.hidden = bomb.value !== "own";
  };
  bomb.onchange = () => { sizes(); if (!own.hidden) own.focus(); };
  const house = el("input", { type: "checkbox" }), houseField = field("", null);
  houseField.className = "check";
  houseField.replaceChildren(house, "The button may be the bank for blackjack or baccarat");
  house.addEventListener("change", () => form.tidy());
  const wait = menu([[0, "Any time"], [2, "After 2 orbits"], [3, "After 3 orbits"], [5, "After 5 orbits"]], (n) => `After ${n} orbits`), waitField = field("Bank again for the same player", wait.node);
  wait.value = 3;
  const chip = (input, label, title) => el("label", { title }, input, el("span", {}, label));
  // One box for a family of games, and one for each game in it.
  const whichOf = (e) => (e.what === "Cards" ? `Cards in ${e.name}` : `${e.name} ${e.what.toLowerCase()}`);
  const picks = el("div", { class: "picks" }), more = [], all = entries(boxes.map(([id]) => id)), boxOf = (id) => boxes.find(([x]) => x === id)[1];
  for (const e of all) {
    if (!e.sizes.length) { picks.append(chip(boxOf(e.games[0]), e.name, e.title)); continue; }
    let was = []; // so that a second press brings back the same numbers
    const own = e.games.map(boxOf), any = el("input", { type: "checkbox", oninput: () => {
      if (any.checked) for (const b of was.length ? was : [boxOf(pressed(e))]) b.checked = true;
      else { was = own.filter((b) => b.checked); for (const b of own) b.checked = false; }
    } });
    const row = el("div", { class: "picks sizes", role: "group", "aria-label": whichOf(e) }, el("small", {}, whichOf(e)), e.sizes.map(([n, id]) => chip(boxOf(id), String(n), gameName(id))));
    picks.append(chip(any, e.name, e.title));
    more.push({ row, tidy() { any.checked = own.some((b) => b.checked); row.hidden = !any.checked; } });
  }
  const turnsRow = el("div", { class: "seg", role: "group", "aria-label": "How often the button picks" }, turns.map((r, i) => chip(r, TURNS[i][1])));
  const form = {
    node: el("div", { class: "games" },
      el("fieldset", {}, legend, picks, more.map((m) => m.row), smalls, reused,
        button("Rules", () => showRules(boxes.map(([id]) => id), "", true, true, { bounty: true, all: true }), "link")),
      el("fieldset", {}, el("legend", {}, "Next game"), el("div", { class: "seg how" }, hows.map((r, i) => chip(r, HOW[i][1]))), turnsRow, drawField, note), bombField, doubleField, houseField, waitField),
    ready: 0, // how many would be dealt in now, from there too
    phones: "", // "Small on 2 phones", from the settings of a table
    get games() { return boxes.filter(([, box]) => box.checked).map(([id]) => id); },
    get choice() { return on(hows) === "dealer" ? on(turns) : on(hows); },
    get house() { return dealersChoice(form) && house.checked; },
    get wait() { return wait.value; },
    get draw() { return draws.value; },
    get bomb() { return drawn("game") ? wasBomb : bomb.value === "own" ? amount(own.value) / blind() : +bomb.value; },
    get double() { return twoBoards.checked && (how === RANDOM || !doubleField.hidden); },
    /** The size typed here, if it is. */
    get typed() { return bomb.value === "own" && !bombField.hidden ? own.value : ""; },
    set(games, choice, size = 0, double = false, bank = false, draw = "game", again = 3) {
      draws.value = draw;
      wasBomb = size;
      house.checked = bank;
      wait.value = again;
      own.inputMode = keys();
      sizes();
      bomb.value = [0, 5, 10, 20].includes(size) ? String(size) : "own";
      if (bomb.value === "own") own.value = num(Math.round(size * blind()));
      twoBoards.checked = double;
      for (const [id, box] of boxes) box.checked = games.includes(id);
      how = dealersChoice({ choice }) ? "dealer" : choice;
      delete kept.true;
      delete kept.false;
      for (const r of hows) r.checked = r.value === how;
      for (const r of turns) r.checked = r.value === (how === "dealer" ? choice : "hand");
      form.tidy();
    },
    /** Only double board bombs, and no game for them: said at once where that is set, and again on saving. */
    get boardless() { return drawn("double_bombs") && !form.games.some((g) => DOUBLE.includes(g)) ? "None of these games can have two boards. Add one that can, or draw something else." : ""; },
    /** What is wrong with it, or nothing. */
    get wrong() { return !form.games.length ? "Pick at least one game." : form.boardless ? form.boardless : !bombField.hidden && !(form.bomb >= 0 && form.bomb <= 200 && (bomb.value !== "own" || amount(own.value))) ? `Type how many chips a bomb pot costs each, up to ${num(200 * blind())}.`
      : dealersChoice(form) && form.games.length < 2 && !form.bomb && !form.double && !form.house ? "Dealer's choice needs at least 2 games to pick from, bomb pots, double boards or a bank." : ""; },
    tidy() {
      const { choice } = form, dealer = dealersChoice(form), hands = whole(every?.value ?? "1");
      for (const m of more) m.tidy();
      text(legend, dealer ? "Games to pick from" : "Games");
      turnsRow.hidden = !dealer;
      text(note, form.boardless || { off: "", random: `Nobody picks. ${hands > 1 ? `Every ${hands} hands` : "For every hand"} a game is drawn by chance, never the same twice in a row.${{
        game: "", all: " About 1 time in 5 it comes as a bomb pot, and 1 time in 4 with two boards.", bombs: " Always as a bomb pot.", double_bombs: " Always as a bomb pot with two boards, so only games that can have two are drawn." }[draws.value]}`, hand: "Whoever gets the button picks the game for that hand.", orbit: "The button picks a game, with or without bombs or two boards, and it stays until the button has gone once around." }[choice]);
      note.hidden = !note.textContent;
      drawField.hidden = how !== RANDOM;
      bombField.hidden = choice === "off" || drawn("game");
      if (how === RANDOM && !bombField.hidden && bomb.value === "0") bomb.value = "5";
      houseField.hidden = !dealer;
      waitField.hidden = !form.house;
      text(bombField.lastChild, `${dealer ? "The button may ask for one. " : ""}Everybody puts this in, and betting starts on the flop.`);
      const can = form.games.filter((g) => DOUBLE.includes(g)).length;
      doubleField.hidden = !can || how === RANDOM;
      boardsText.data = dealer ? "Allow a double board: two boards, half the pot on each" : `Double board: two boards, half the pot on each${can < form.games.length ? `. Not in ${listed(NO_DOUBLE.filter(([, ids]) => ids.some((g) => form.games.includes(g))).map(([name]) => name))}` : ""}`;
      const tight = [...form.games.filter((g) => crowded(g)).map((g) => shortName(g)), ...(how === RANDOM ? drawn("all", "double_bombs") : form.double) ? ["double boards"] : []];
      text(smalls, form.phones && tight.length ? `${form.phones}: ${tight.join(", ")}` : "");
      smalls.hidden = !smalls.textContent;
      const short = form.games.filter((g) => runsOut(g, form.ready, true)).map((g) => shortName(g));
      text(reused, short.length ? `${REUSED} with ${form.ready} players: ${short.join(", ")}` : "");
      reused.hidden = !short.length;
      sizes();
      for (const o of bomb.options) o.hidden = o.disabled = o.value === "0" && how === RANDOM;
    },
  };
  form.set(["nlhe"], "off");
  return form;
}

/** The usual blinds to tap, two of them with cents. They write into the two fields, where any others can be typed. */
export function blindsRow(small, big) {
  const row = el("div", { class: "blinds" }, [[".10", ".20"], [".25", ".50"], ["1", "2"], ["5", "10"]].map(([s, b]) => el("button", { type: "button", onclick: () => {
    for (const [input, v] of [[small, s], [big, b]]) { input.value = v.replace(/^\./, "0."); input.dispatchEvent(new Event("input", { bubbles: true })); }
  } }, `${s}/${b}`)));
  const same = (a, b) => amount(a, true) === amount(b, true);
  return { node: el("fieldset", {}, el("legend", {}, "Blinds"), row), tidy(whole = false) {
    for (const b of row.children) { const [s, l] = b.textContent.split("/"); b.setAttribute("aria-pressed", String(same(s, small.value) && same(l, big.value))); b.hidden = whole && s[0] === "."; }
  } };
}

// ---------- settings ----------

/** One choice of how the table looks: a button for each, drawn as it will be. */
function pick(k, label) {
  const row = el("div"), node = el("fieldset", { class: `pick ${k}` }, el("legend", {}, label), row);
  const words = k === "deck" || k === "unit";
  return () => {
    node.hidden = !CHOICES[k].length;
    const list = CHOICES[k].filter(([v]) => v !== "orig" || swatch(k, v)); // no Original for a design without colours of its own
    const chosen = list.some(([v]) => v === cfg[k]) ? cfg[k] : list[0]?.[0];
    if (row.children.length !== list.length || [...row.children].some((b, i) => b.value !== list[i][0]))
      row.replaceChildren(...list.map(([v, name]) => el("button", { type: "button", value: v, onclick: () => setLook(k, v), ...(!words && { title: name, "aria-label": name }) }, words && name)));
    for (const b of row.children) {
      b.setAttribute("aria-pressed", String(b.value === chosen));
      if (k === "felt" || k === "back") b.style.background = swatch(k, b.value);
      if (k === "pat") b.innerHTML = backOf(b.value);
      if (k === "face") b.replaceChildren(FACES.find((f) => f.id === b.value).draw("Kh", cfg.deck));
      if (k === "cloth") { const o = clothOf(314, 200, b.value, true); b.innerHTML = o.svg; b.style.background = `radial-gradient(${o.hi}, ${o.felt})`; }
    }
    return node;
  };
}

/** Your answer to "Run it twice?" ahead of time. The table keeps it, so it holds while this page is closed; the browser keeps it for the next table (app.js). */
function runsRow(send, now) {
  const radios = [["ask", "Ask me"], ["once", "Always once"], ["twice", "Always twice"]].map(([v, label]) => [el("input", { type: "radio", name: "runs", value: v, onchange: async () => {
    if (await run(send("runs", { always: v }))) setLook("runs", v);
    row.update(now());
  } }), label]);
  const row = {
    node: el("fieldset", {}, el("legend", {}, "Run it twice"), el("div", { class: "seg" }, radios.map(([r, label]) => el("label", {}, r, el("span", {}, label)))),
      el("p", { class: "note" }, "When players are all in. Twice needs everybody, so one \u201Conce\u201D decides it.")),
    update(s) {
      row.node.hidden = s.table.run_twice === "off" || !s.you.can.includes("runs");
      for (const [r] of radios) r.checked = r.value === (s.you.runs || "ask");
    },
  };
  return row;
}

function settingsView(send, now) {
  const title = el("input", { type: "text", maxlength: 40, required: true, autocomplete: "off" });
  const small = el("input", CHIPS), big = el("input", CHIPS), every = el("input", { ...CHIPS, inputmode: "numeric", maxlength: 3 });
  const games = gamesForm("set-", big, every);
  const twice = el("input", { type: "checkbox" }), roll = el("input", { type: "checkbox" }), straddle = el("input", { type: "checkbox" });
  const throws = el("input", { type: "checkbox" }), watch = el("input", { type: "checkbox" }), sweat = el("input", { type: "checkbox" });
  const watchRow = el("label", { class: "check" }, watch, el("span", {}, "Let people watch", el("small", {}, "You approve each of them. They see only what is open to the whole table. Off sends away who is watching.")));
  const [bounty, named, streak] = [1, 2, 3].map(() => el("input", { ...CHIPS, required: false, placeholder: "Off" })), cost = el("input", { ...CHIPS, required: false });
  const rake = menu(Array.from({ length: 21 }, (_, i) => [i / 2, i ? `${i / 2}%` : "Off"]), (n) => `${n}%`), rakeMost = el("input", { ...CHIPS, required: false, placeholder: "No cap" }), rakeField = field("Most for one hand", rakeMost);
  const rakes = el("div", {}, el("div", { class: "two" }, field("Rake", rake.node), rakeField), el("p", { class: "note" }, "A part of each pot that nobody at the table gets. No flop, no rake. Everybody sees it."));
  const sides = [["off", "Off"], ["stand", "Stand-up"], ["squid", "Squid"]].map(([id, label]) => [el("input", { type: "radio", name: "set-side", value: id }), label]);
  const side = () => sides.find(([r]) => r.checked)?.[0].value || "off", costField = field("", cost);
  const caps = [1, 2, 3, 5].map((n) => [el("input", { type: "radio", name: "set-cap", value: n }), n]), cap = () => Number(caps.find(([r]) => r.checked)?.[0].value || 3);
  const capField = el("fieldset", {}, el("legend", {}, "Most squids for one player"), el("div", { class: "seg" }, caps.map(([r, n]) => el("label", {}, r, el("span", {}, String(n)))))), top = el("p", { class: "note" });
  const everyField = field("Hands before the game changes", every);
  const secs = (n) => n >= 60 && n % 60 === 0 ? `${n / 60} min` : `${n} seconds`;
  const act = menu([[15, "15 seconds"], [30, "30 seconds"], [60, "1 min"], [null, "No limit"]], secs);
  const bank = menu([[0, "None"], [30, "30 seconds"], [60, "1 min"], [120, "2 min"]], secs);
  const refill = menu([[10, "10 hands"], [20, "20 hands"], [50, "50 hands"]], (n) => `${n} hands`);
  const bankField = field("Time bank", bank.node), refillField = field("Full again after", refill.node);
  const credit = el("input", { ...CHIPS, required: false, placeholder: "Off" }), creditField = field("Credit line", credit, "Up to this many chips in all, the first buy-in included, players buy in again without asking you. Somebody's own limit comes first.");
  /** A form of the host's. parts: its fields. keys: what it shows of state.table. fill(t), tidy(), and read(s): what to send, or what is wrong as text. */
  function hostForm(parts, keys, form) {
    const { fill, tidy } = form;
    let dirty = false, shown = "";
    const error = el("p", { class: "error", role: "alert" }), save = el("button", { class: "btn white wide", disabled: true }, "Save");
    const still = () => { tidy(); save.disabled = !dirty; };
    const node = el("form", { oninput: () => { dirty = true; error.textContent = ""; still(); } }, parts, error, el("p", { class: "note" }, "Changes start with the next hand."), el("div", { class: "saves" }, save));
    node.onsubmit = async (e) => {
      e.preventDefault();
      const s = now(), fields = form.read(s);
      if (typeof fields === "string") return void (error.textContent = fields);
      save.disabled = true;
      try {
        await send("settings", fields);
        dirty = false;
        toast(midway(s) ? "Saved. It starts with the next hand." : "Saved.");
      } catch (err) {
        error.textContent = why(err);
      }
      still();
    };
    return {
      node,
      update(t) {
        const key = JSON.stringify(keys.map((k) => t[k]));
        if (dirty || key === shown) return;
        shown = key;
        fill(t);
        still();
      },
    };
  }
  const nameField = field("Table name", title), usual = blindsRow(small, big), tight = () => !now().table.cents && !!(now().hand || now().house || now().history.length || now().house_past?.length); // a hand was played with whole chips
  const noCents = el("p", { class: "note" }, "This table has played with whole chips. For cents, ", el("a", { href: "/" }, "open a new table"), "."), newCents = el("p", { class: "note" }, "The usual buy-in becomes 100 big blinds.");
  const toCents = () => !now().table.cents && [small.value, big.value, games.typed, bounty.value, named.value, streak.value, cost.value, credit.value, rakeMost.value].some(hasCents);
  const form = hostForm([nameField, usual.node, noCents, el("div", { class: "two" }, field("Small blind", small), field("Big blind", big)), newCents, rakes, creditField,
    games.node, everyField,
    el("h3", {}, "Time"), field("Time to act", act.node), el("div", { class: "two" }, bankField, refillField),
    el("h3", {}, "At the table"), el("label", { class: "check" }, twice, "Ask to run it twice when players are all in"),
    el("label", { class: "check" }, roll, el("span", {}, "Roll for the last call", el("small", {}, "Anybody facing a bet on the river may open everybody's hand and let a number decide. Nobody is asked."))),
    el("label", { class: "check" }, straddle, "Allow straddles"),
    el("label", { class: "check" }, throws, "Let people throw things at each other"),
    el("label", { class: "check" }, sweat, "Let players show their cards to who folded"), watchRow,
    el("h3", {}, "Extras"), field("7-2 bounty", bounty, "From each player, to whoever wins a hold'em pot with seven-deuce."),
    field("Bounty card", named, "A card is named before each hand. Whoever wins with it gets this from each player, or half of it for half of the pot."),
    field("Hot streak", streak, "From each player, for the third win in a row. The fourth costs twice as much, the fifth three times, and so on."),
    el("fieldset", {}, el("legend", {}, "Side game"), el("div", { class: "seg" }, sides.map(([r, label]) => el("label", {}, r, el("span", {}, label))))), costField, capField, top],
  ["title", "stakes", "games", "rotate_every", "run_twice", "roll", "choice", "draw", "bomb", "double", "house", "house_wait", "straddle", "bounty", "bounty_card", "hot_streak", "side", "side_amount", "side_cap", "rake", "rake_cap", "throws", "sweat", "watch", "credit", "cents", "act_seconds", "bank_seconds", "bank_hands"], {
    fill(t) {
      title.value = t.title;
      small.inputMode = big.inputMode = "decimal";
      small.value = num(t.stakes.small_blind);
      big.value = num(t.stakes.big_blind);
      every.value = t.rotate_every;
      twice.checked = t.run_twice !== "off";
      roll.checked = t.roll !== "off";
      straddle.checked = !!t.straddle;
      throws.checked = t.throws;
      watch.checked = t.watch;
      sweat.checked = t.sweat;
      for (const x of [bounty, named, streak, cost, credit, rakeMost]) x.inputMode = "decimal";
      credit.value = t.credit ? num(t.credit) : "";
      named.value = t.bounty_card ? num(t.bounty_card) : "";
      streak.value = t.hot_streak ? num(t.hot_streak) : "";
      bounty.value = t.bounty ? num(t.bounty) : "";
      cost.value = t.side_amount ? num(t.side_amount) : "";
      rake.value = t.rake || 0; rakeMost.value = t.rake_cap ? num(t.rake_cap) : "";
      for (const [r] of sides) r.checked = r.value === t.side;
      for (const [r, n] of caps) r.checked = n === (t.side_cap || 3);
      act.value = t.act_seconds; bank.value = t.bank_seconds; refill.value = t.bank_hands;
      games.set(t.games, t.choice, t.bomb, t.double, t.house, t.draw, t.house_wait);
    },
    tidy() {
      usual.tidy(tight()); noCents.hidden = !tight(); newCents.hidden = tight() || !toCents();
      bankField.hidden = act.value === null; refillField.hidden = act.value === null || !bank.value;
      rakeField.hidden = !rake.value;
      costField.hidden = side() === "off"; capField.hidden = side() !== "squid";
      const more = toCents(), table = now().table.cents; setCents(more || table);
      const each = amount(cost.value), n = Math.max(3, now().people.filter((p) => !p.left).length), most = each * (side() === "squid" ? cap() : 1) * (n - 1);
      top.hidden = side() === "off"; text(top, top.hidden ? "" : `Win more than half of the main pot to ${side() === "squid" ? "get the squid" : "sit down"}.` + (!(each > 0) ? "" : ` Most you can lose: ${num(most)} a round with ${n} players. It is set aside when the round starts. A change here ends the round, and everybody gets it back.`));
      setCents(table);
      text(costField.firstChild, side() === "squid" ? "Per squid, from the one without" : "To each player, from the last one standing");
      games.tidy(); everyField.hidden = games.games.length < 2 || dealersChoice(games);
    },
    read(s) {
      const more = toCents();
      if (more && tight()) return WHY.cents_late;
      setCents(more || s.table.cents); // the form is read in the unit it asks for, the page goes on in the table's
      try { const f = this.fields(s); return more && typeof f !== "string" ? { ...f, cents: true } : f; } finally { setCents(s.table.cents); }
    },
    fields(s) {
      const sb = amount(small.value), bb = amount(big.value), n = whole(every.value);
      if (Number.isNaN(sb + bb)) return chipsSay();
      if (!(sb > 0) || !(bb >= sb)) return "The small blind cannot be bigger than the big blind.";
      const [from7, card, row, each, line, rakeCap] = [bounty, named, streak, cost, credit, rakeMost].map((x) => (x.value.trim() ? amount(x.value) : 0));
      if (Number.isNaN(from7 + card + row + each + line + rakeCap)) return chipsSay();
      if (side() !== "off" && !each) return "Type how many chips the side game costs.";
      if (games.wrong) return games.wrong;
      if (!(n >= 1 && n <= 100)) return "The game can change every 1 to 100 hands.";
      const order = [...s.table.games.filter((g) => games.games.includes(g)), ...games.games.filter((g) => !s.table.games.includes(g))];
      return { title: title.value.trim(), games: order, rotate_every: n, run_twice: twice.checked ? "ask" : "off", choice: games.choice, draw: games.draw, bomb: games.choice === "off" ? games.bomb || 0 : games.bomb, double: games.double, house: games.house, house_wait: games.wait,
        roll: roll.checked ? "ask" : "off", straddle: straddle.checked, throws: throws.checked, sweat: sweat.checked, watch: watch.checked, credit: line, bounty: from7, bounty_card: card, hot_streak: row, side: side(), side_amount: each, side_cap: cap(), ...(s.table.practice ? {} : { rake: rake.value, rake_cap: rakeCap }),
        act_seconds: act.value, bank_seconds: bank.value, bank_hands: refill.value,
        stakes: { ...s.table.stakes, small_blind: sb, big_blind: bb } };
    },
  });
  const cmd = (type, fields) => (e) => run(send(type, typeof fields === "function" ? fields() : fields), e.currentTarget);
  const play = button("", (e) => cmd(now().table.status === "playing" ? "pause" : "start")(e), "btn wide");
  const lock = button("", cmd("lock", () => ({ locked: !now().table.locked })), "btn wide");
  const sit = button("", (e) => cmd(myself(now()).sitting_out ? "sit_in" : "sit_out")(e), "btn wide");
  const move = button("Move to another device", () => askMove(send, now), "btn wide");
  const pin = button("", () => askPin(send, now()), "btn wide");
  const news = button("What's new", () => showNews(now(), send), "btn wide");
  const ahead = button("Pick your game", () => askPick(send, now), "btn wide");
  const leave = button("Leave table", () => askLeave(send, now()), "btn wide redtext"), exits = el("div", { class: "pair" }, sit, leave), round = button("", (e) => cmd("last_round", { on: !lastOn(now()) })(e), "btn wide");
  const flip = button("", () => askFlip(send, now), "btn wide"), noFlip = button("Call off the flip", cmd("flip_cancel"), "btn wide"), okFlip = button("Approve the flip", cmd("flip_ok"), "btn wide");
  const lockNote = el("p", { class: "note" }), others = el("p", { class: "note" }, "The host sets the games, the blinds and the rest.");
  const lastOn = (s) => !!s.last_round && !s.last_round.over;
  const vol = el("input", { type: "range", class: "vol", min: 0, max: 1, step: .05, oninput: (e) => setLook("vol", +e.target.value), onchange: () => snd.call() });
  const sound = el("input", { type: "checkbox", onchange: (e) => setLook("mute", !e.target.checked) });
  const under = el("input", { type: "checkbox", onchange: async () => { await run(send("straddle", { on: under.checked }), under); under.checked = now().you.straddle; } });
  const underRow = el("label", { class: "check", title: "Twice the big blind when you are left of it. You act last before the flop." }, under, "Straddle when I can");
  const talk = el("input", { type: "checkbox", onchange: (e) => setLook("talk", e.target.checked) });
  const things = el("input", { type: "checkbox", onchange: (e) => setLook("throws", e.target.checked) }), thingsRow = el("label", { class: "check" }, things, "Things people throw");
  const runs = runsRow(send, now);
  const amounts = pick("unit", "Amounts");
  const looks = [["cloth", "Felt"], ["felt", "Felt colour"], ["pat", "Card back"], ["back", "Back colour"], ["face", "Cards"], ["deck", "Suit colours"]].map(([k, label]) => pick(k, label));
  // What is only yours, and what changes the table for everybody. The second is there for the host and co-host alone, each with what they may do.
  const parts = {
    you: ["Yours", el("section", {}, exits, ahead, runs.node, underRow, move, pin, news, amounts(), el("label", { class: "check" }, talk, "Messages and emotes at the seats"), thingsRow, el("h3", {}, "Sound"), el("label", { class: "check" }, sound, "Sound on"), field("Volume", vol))],
    look: ["Appearance", el("section", {}, looks.map((draw) => draw()))],
    host: ["Host", el("section", {}, lock, lockNote, others, form.node)],
  };
  let part = "you", hosts = null; // hosts: is the part of the host there
  const heads = Object.entries(parts).map(([id, [label, node]]) => {
    Object.assign(node, { id: `set-${id}` }).setAttribute("role", "tabpanel");
    return el("button", { type: "button", role: "tab", "aria-controls": `set-${id}`, onclick: () => show(id) }, label);
  });
  function paint() {
    amounts();
    sound.checked = !cfg.mute;
    talk.checked = cfg.talk;
    things.checked = cfg.throws;
    vol.value = cfg.vol;
    if (part === "look") for (const draw of looks) draw();
  }
  function show(id) {
    part = id;
    Object.keys(parts).forEach((k, i) => { heads[i].setAttribute("aria-selected", String(k === id)); parts[k][1].hidden = k !== id; });
    paint();
  }
  show(part);
  return {
    node: el("div", {}, el("div", { class: "sections", role: "tablist", "aria-label": "Settings" }, heads), Object.values(parts).map(([, node]) => node)),
    section(id) { if (id) show(id); return part; },
    destroy: onLook(paint),
    update(s) {
      const can = (c) => s.you.can.includes(c), me = myself(s), was = hosts;
      hosts = [s.table.host, s.table.cohost].includes(s.you.id);
      if (hosts !== was) {
        heads.at(-1).hidden = !hosts;
        if (!hosts && part === "host") show("you");
        if (hosts) { lock.before(play, round); others.before(flip, okFlip, noFlip); } else exits.after(play, flip, noFlip); // a player may propose a flip, and pause while the host is away
      }
      ahead.hidden = !canPick(s);
      underRow.hidden = !s.table.straddle || !can("straddle");
      under.checked = s.you.straddle;
      runs.update(s);
      thingsRow.hidden = !s.table.throws;
      sit.hidden = !can("sit_out");
      text(sit, me?.sitting_out ? "Deal me in" : "Sit out next hand");
      play.hidden = !can("start") || s.table.status === "waiting" && !can("settings");
      text(play, { waiting: "Start the game", playing: "Pause after this hand", paused: "Resume" }[s.table.status]);
      round.hidden = !can("last_round") || !!s.table.practice || s.table.status === "waiting" || !!s.last_round?.over;
      text(round, lastOn(s) ? "Take the last round back" : "Last round");
      move.hidden = !can("move");
      pin.hidden = !can("set_pin") || !!s.table.practice;
      text(pin, s.you.has_pin ? "Change your PIN" : "Set a PIN");
      text(leave, s.you.watching ? "Stop watching" : "Leave table");
      nameField.hidden = watchRow.hidden = rakes.hidden = !!s.table.practice;
      lock.hidden = lockNote.hidden = !can("lock") || !!s.table.practice;
      text(lock, s.table.locked ? "Unlock the table" : "Lock the table");
      text(lockNote, s.table.locked ? "Locked. Nobody new can ask for a seat." : "Open. Anyone with the link can ask for a seat.");
      const on = s.flip || s.flip_next;
      flip.hidden = !!on || !can("flip_start");
      okFlip.hidden = !on || !mayApprove(s);
      noFlip.hidden = !on || !myFlip(s);
      text(flip, offersFlips(s) ? "Start a flip" : "Propose a flip");
      form.node.hidden = !can("settings");
      others.hidden = !form.node.hidden;
      if (games.phones !== onPhones(s) || games.ready !== ready(s)) { games.phones = onPhones(s); games.ready = ready(s); games.tidy(); }
      form.update(s.table);
    },
  };
}

/** A one-time link and its QR code. The secret lives in this closure and the picture, nowhere else. */
export async function askMove(send, now) {
  const reply = await run(send("move"));
  if (!reply) return;
  const url = `${location.origin}${location.pathname}#move=${reply.secret}`;
  const left = el("p", { class: "note" }), link = button("Copy link", () => copy(url, "Link copied. Open it on the other device."), "btn white wide");
  const again = button("Make a new one", () => { d.close(); askMove(send, now); }, "btn white wide");
  const code = qr(url);
  const d = dialog("Move to another device", el("p", {}, `Scan this with the other device, or open the link there. ${now().you.watching ? "You go on watching there." : "You keep your seat, chips and cards."} This device is signed out.`),
    code, left, link, again);
  const tick = () => {
    const s = Math.max(0, Math.round((reply.expires_at - Date.now() - skew) / 1000));
    text(left, s ? `Works once, for ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} more.` : "This code has run out.");
    code.classList.toggle("gone", !s);
    link.hidden = !s;
    again.hidden = !!s;
  };
  tick();
  const timer = setInterval(tick, 1000);
  d.addEventListener("close", () => clearInterval(timer));
}

// ---------- log ----------

function logView() {
  const list = el("ol", { class: "log" }), seals = el("p", { class: "note" });
  let last = "";
  return {
    node: el("div", {}, el("h3", {}, "Deck check"), seals,
      el("p", { class: "note" }, "The deck is sealed before each deal. This proves it was not changed after the deal. It does not prove the server did not look."),
      el("h3", {}, "Table log"), list),
    update(s, sealLine) {
      text(seals, sealLine || "Cards are checked as you see them.");
      const key = `${s.log.length}/${s.log.at(-1)?.at}/${s.log.at(-1)?.text}`;
      if (key === last) return;
      last = key;
      list.replaceChildren(...[...s.log].reverse().map((l) => el("li", {}, el("small", {}, clock(l.at)), el("span", {}, line(l)))));
    },
  };
}

// ---------- icons ----------

const ICONS = {
  close: "M6 6l12 12M18 6L6 18", link: "M10 14a4 4 0 0 0 6 .4l3-3a4 4 0 0 0-5.7-5.7l-1.5 1.500M14 10a4 4 0 0 0-6-.4l-3 3a4 4 0 0 0 5.7 5.7l1.5-1.5",
  hands: "M4 5v5h5M4.5 10a8 8 0 1 1-.5 4M12 8v4.500l3 2", ledger: "M5 3h14v18H5zM9 8h6M9 12h6M9 16h4",
  settings: "M4 7h9M19 7h1M16 4.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM4 17h1M11 17h9M8 14.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z",
  chat: "M4 5h16v11H10l-5 4v-4H4z", people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-4 2.7-6 6.5-6s6.5 2 6.5 6M16 4.500a3.5 3.5 0 0 1 0 6.500M18 14.500c2.3.8 3.5 2.7 3.5 5.5",
  phone: "M9 2h6a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3V5a3 3 0 0 1 3-3zM11 18h2",
  keys: "M2 6h20v12H2zM6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8",
};
const NS = "http://www.w3.org/2000/svg";
export function icon(name) {
  const svg = document.createElementNS(NS, "svg"), path = document.createElementNS(NS, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

// ---------- QR code: byte mode, error correction M, versions 1 to 9 (180 bytes, twice what a move link needs) ----------

const EC = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22], BLOCKS = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5]; // by version
function rawBits(v) { // room for data and error correction, in modules
  let n = (16 * v + 128) * v + 64;
  if (v > 1) { const a = Math.floor(v / 7) + 2; n -= (25 * a - 10) * a - 55; if (v > 6) n -= 36; }
  return n;
}
const dataBytes = (v) => Math.floor(rawBits(v) / 8) - EC[v] * BLOCKS[v];
function gf(a, b) { // multiply in GF(256), polynomial 0x11d
  let z = 0;
  for (let i = 7; i >= 0; i--) z = (z << 1) ^ ((z >> 7) * 0x11d) ^ ((b >> i & 1) * a);
  return z;
}

/** rows of booleans, true is dark */
export function qrMatrix(words) {
  const bytes = new TextEncoder().encode(words);
  let v = 1;
  while (v < 10 && dataBytes(v) < bytes.length + 2) v++;
  if (v > 9) throw new Error("too long");
  // data: mode 4, length, bytes, terminator, padding
  const nibbles = [4, bytes.length >> 4, bytes.length & 15, ...[...bytes].flatMap((b) => [b >> 4, b & 15]), 0];
  const data = [];
  for (let i = 0; i < nibbles.length; i += 2) data.push(nibbles[i] << 4 | nibbles[i + 1]);
  for (let pad = 0xec; data.length < dataBytes(v); pad ^= 0xec ^ 0x11) data.push(pad);
  // error correction, block by block
  const n = EC[v], gen = Array(n).fill(0);
  gen[n - 1] = 1;
  for (let i = 0, root = 1; i < n; i++, root = gf(root, 2))
    for (let j = 0; j < n; j++) gen[j] = gf(gen[j], root) ^ (gen[j + 1] || 0);
  const total = Math.floor(rawBits(v) / 8), short = BLOCKS[v] - total % BLOCKS[v], len = Math.floor(total / BLOCKS[v]) - n;
  const parts = [];
  for (let b = 0, k = 0; b < BLOCKS[v]; b++) {
    const d = data.slice(k, k += len + (b >= short ? 1 : 0)), rem = Array(n).fill(0);
    for (const x of d) { const f = x ^ rem.shift(); rem.push(0); gen.forEach((g, i) => { rem[i] ^= gf(g, f); }); }
    parts.push([d, rem]);
  }
  const stream = [];
  for (const [which, most] of [[0, len + 1], [1, n]])
    for (let i = 0; i < most; i++) for (const p of parts) if (i < p[which].length) stream.push(p[which][i]);
  // fixed patterns
  const size = v * 4 + 17, m = Array.from({ length: size }, () => Array(size).fill(false)), fixed = m.map((r) => [...r]);
  const put = (x, y, dark) => { if (x >= 0 && y >= 0 && x < size && y < size) { m[y][x] = !!dark; fixed[y][x] = true; } };
  for (let i = 0; i < size; i++) { put(6, i, i % 2 === 0); put(i, 6, i % 2 === 0); }
  for (const [cx, cy] of [[3, 3], [size - 4, 3], [3, size - 4]])
    for (let y = -4; y <= 4; y++) for (let x = -4; x <= 4; x++) { const r = Math.max(Math.abs(x), Math.abs(y)); put(cx + x, cy + y, r !== 2 && r !== 4); }
  const spots = v === 1 ? [] : v < 7 ? [6, size - 7] : [6, 2 * v + 8, size - 7];
  for (const cx of spots) for (const cy of spots) {
    if (cx === 6 && cy === 6 || cx === 6 && cy === size - 7 || cx === size - 7 && cy === 6) continue;
    for (let y = -2; y <= 2; y++) for (let x = -2; x <= 2; x++) put(cx + x, cy + y, Math.max(Math.abs(x), Math.abs(y)) !== 1);
  }
  const format = (mask) => { // level M is 00
    let rem = mask;
    for (let i = 0; i < 10; i++) rem = rem << 1 ^ (rem >> 9) * 0x537;
    const bits = (mask << 10 | rem) ^ 0x5412, bit = (i) => bits >> i & 1;
    for (let i = 0; i < 6; i++) put(8, i, bit(i));
    put(8, 7, bit(6)); put(8, 8, bit(7)); put(7, 8, bit(8));
    for (let i = 9; i < 15; i++) put(14 - i, 8, bit(i));
    for (let i = 0; i < 8; i++) put(size - 1 - i, 8, bit(i));
    for (let i = 8; i < 15; i++) put(8, size - 15 + i, bit(i));
    put(8, size - 8, true);
  };
  format(0);
  if (v > 6) {
    let rem = v;
    for (let i = 0; i < 12; i++) rem = rem << 1 ^ (rem >> 11) * 0x1f25;
    for (let i = 0; i < 18; i++) {
      const a = size - 11 + i % 3, b = Math.floor(i / 3), bit = (v << 12 | rem) >> i & 1;
      put(a, b, bit); put(b, a, bit);
    }
  }
  // data, in columns of two from the right, up and down
  let i = 0;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right = 5;
    for (let k = 0; k < size; k++) for (const x of [right, right - 1]) {
      const y = (right + 1 & 2) === 0 ? size - 1 - k : k;
      if (!fixed[y][x] && i < stream.length * 8) { m[y][x] = !!(stream[i >> 3] >> 7 - (i & 7) & 1); i++; }
    }
  }
  const MASKS = [(x, y) => (x + y) % 2, (x, y) => y % 2, (x) => x % 3, (x, y) => (x + y) % 3, (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2,
    (x, y) => x * y % 2 + x * y % 3, (x, y) => (x * y % 2 + x * y % 3) % 2, (x, y) => ((x + y) % 2 + x * y % 3) % 2];
  const flip = (f) => { for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (!fixed[y][x] && f(x, y) === 0) m[y][x] = !m[y][x]; };
  const cost = () => { // long runs, solid blocks and imbalance are what trips readers
    let sum = 0, dark = 0;
    for (let y = 0; y < size; y++) for (const at of [(k) => m[y][k], (k) => m[k][y]])
      for (let k = 1, r = 1; k <= size; k++) if (k < size && at(k) === at(k - 1)) r++; else { if (r > 4) sum += r - 2; r = 1; }
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      dark += m[y][x];
      if (x && y && m[y][x] === m[y - 1][x] && m[y][x] === m[y][x - 1] && m[y][x] === m[y - 1][x - 1]) sum += 3;
    }
    return sum + Math.floor(Math.abs(dark / size / size - 0.5) * 20) * 10;
  };
  let best = 0, least = Infinity;
  MASKS.forEach((f, k) => { flip(f); format(k); const c = cost(); if (c < least) { least = c; best = k; } flip(f); });
  flip(MASKS[best]);
  format(best);
  return m;
}

function qr(words) {
  const m = qrMatrix(words), svg = document.createElementNS(NS, "svg"), path = document.createElementNS(NS, "path");
  svg.setAttribute("viewBox", `-4 -4 ${m.length + 8} ${m.length + 8}`); // four modules of quiet around it
  svg.setAttribute("class", "qr");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "QR code with the link");
  svg.setAttribute("shape-rendering", "crispEdges");
  path.setAttribute("d", m.flatMap((row, y) => row.map((on, x) => on ? `M${x} ${y}h1v1h-1z` : "")).join(""));
  svg.append(path);
  return svg;
}
