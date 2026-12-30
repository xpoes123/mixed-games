// The side panel: people and host tools, ledger and rebuys, chat, log. Its settings are in settings.js, its games in gamestab.js.
// Also the small pieces the shell shares: el, toast, dialogs, wording. Other people's text only ever goes in as text nodes.

import { askAdd, mayAdd } from "./buyin.js";
import { pack } from "./prefs.js";
import { REUSED, entries, pressed, ready, remember, runsOut } from "./families.js";
import { wanted } from "./gameslist.js";
import { menuOf } from "./menu.js";
import { askFor, blocked, mayBuild, mountBuilder } from "./builder.js";
import { keyOf, ownOf, recipeOf } from "./mix.js";
import { flippable, gameOf, titleOf } from "./recipes.js";
import { TYPES } from "./games.js";
import { amount, keys, line, num, setCents, signed, whole, SIDE, sideLine, sideWords, ledgerSum } from "./money.js";
import { dealtIn, midway, wantsBet } from "./house.js";
import { rulesOf, showRules } from "./rules.js";
import { laterRow } from "./evening.js";
import { gamesTab } from "./gamestab.js";
import { row as lineRow, settingsView } from "./settings.js";
import { isEmote } from "./talk.js";
import { makePicker } from "./emotes.js";
import { hide, isHidden } from "./hide.js";
import { showDeal } from "./ofc.js";
import { askPicture, pic, picOf, setPic } from "./picture.js";
import { asked } from "./ux.js";

export { num };
const clock = (at) => new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const GAMES = { nlhe: "No Limit Hold'em", pineapple: "Crazy Pineapple", plo: "Pot Limit Omaha", plo5: "5-Card Pot Limit Omaha", plo6: "6-Card Pot Limit Omaha", sohe: "Simultaneous Omaha Hold'em",
  sobacc: "SOHE Omahabac", sojack: "SOHE Omahajack", sodraw: "SOHE Drawmaha", sodrawbacc: "SOHE Drawmabacc", tictac: "Tic Tac Tomaha", tesseract: "Tic Tac Tesseract", auction: "Auction Hold'em", auctionplo: "Auction Omaha", auctionbacc: "Auction Drawmabacc", crayfish: "Crayfish",
  drawmaha: "Drawmaha", drawmaha49: "Drawmaha 49", omahabac: "Omahabac", omahajack: "Omahajack", drawmabacc: "Drawmabacc", drawmajack: "Drawmajack", tictacbacc: "Tic Tac Drawmabacc", pass49: "Omaha 49 Pass", teamplo: "Team Pot Limit Omaha", plo8: "Omaha Hi-Lo", bigo: "Big O", irish: "Irish" };
const NOT_YET = []; // games the table cannot play yet
const SHORT = { nlhe: "Hold'em", pineapple: "Crazy Pineapple", plo: "PLO", plo5: "PLO5", plo6: "PLO6", sohe: "SOHE", tictac: "Tic Tac", tesseract: "Tesseract", auction: "Auction", auctionplo: "Auction PLO", auctionbacc: "Auction Bacc", tictacbacc: "Tic Tac Draw Bacc", pass49: "Pass 49", teamplo: "Team PLO", plo8: "Omaha Hi-Lo", bigo: "Big O", irish: "Irish", blackjack: "Blackjack", baccarat: "Baccarat", ofc: "Open-face", random: "Random" };
export const RANDOM = "random"; // in place of a game: drawn just before the deal
export const twice = (id) => !!gameOf(id)?.double; // can be dealt with two boards when somebody asks for it: recipes.js
const listed = (L) => L.join(" or ");
export const canDouble = (id, games) => twice(id) || id === RANDOM && games.some(twice);
/** Small on a phone: two boards, sixteen cards, or nine with five of your own. Pictures at 360 by 560 decided. */
export const crowded = (id, double) => { const g = gameOf(id); return !!double || !!g && (g.two || g.side === 4 || g.side === 3 && g.cards > 4); };
/** What to say at those while somebody plays on a phone, else nothing. The host learns how many, whoever else picks the game only that. */
export const onPhones = (s) => s.phones ? (s.phones.length ? `Small on ${s.phones.length} phone${s.phones.length > 1 ? "s" : ""}` : "") : s.choosing?.small ? "Small on phones" : "";
export const shortName = (id, double) => (SHORT[id] || gameName(id)) + (double && !gameOf(id)?.two ? " ×2" : "");
/** On the button of a game, where two lines fit: the name as it is said at the table, also where it is shorter elsewhere. */
export const spokenName = (id) => (id === "bigo" ? "Big O Hi-Lo" : ["tictac", "tictacbacc", "pass49", "auction", "auctionbacc"].includes(id) ? gameName(id) : shortName(id));
const NAMES = {}; // what people call the games they put together, at this table
/** From every state: the names on the table's list, and for the host of what is starred. */
export const nameGames = (s) => Object.assign(NAMES, s.likes?.names, s.table.names);
export const calledHere = (id) => NAMES[id];
export const gameName = (id, double) => (GAMES[id] || SHORT[id] || NAMES[id] || (recipeOf(id) ? titleOf(recipeOf(id)) : id)) + (double && !gameOf(id)?.two ? ", double board" : "");
export const dealersChoice = (t) => t.choice === "hand" || t.choice === "orbit"; // else nobody picks: "off" is in order, "random" by chance
/** Random games, and the next one is not drawn yet. */
export const undrawn = (t) => t.choice === "random" && t.games.length > 1 && !t.hands_left;
/** Where nobody picks, the host's setting is for every hand of the games that can. */
export const comesDouble = (t, id) => t.choice === "random" ? id === t.game && !!t.drawn?.double : !!t.double && !dealersChoice(t) && twice(id);
export const chipsSay = () => (keys() === "decimal" ? `Type an amount like 20 or 0.50, up to ${num(MOST)}.` : "Type a number up to 10,000,000.");
export const CHIPS = { type: "text", get inputmode() { return keys(); }, autocomplete: "off", maxlength: 10, required: true }; // copied for each field, so each gets the keys of its table
export const PIN = { type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 6, pattern: "[0-9]{6}", title: "6 digits" };

export const WHY = {
  no_double: "None of these games can have two boards.",
  cents_late: "This table has played with whole chips. For cents, open a new table.",
  offline: "No connection. Try again in a moment.", server: "That did not work. Nothing was changed.",
  invalid: "That was not accepted. Check what you typed.", forbidden: "Only the host can do that.",
  flip_open: "A flip is already on.", flip_too_big: "A flip needs 2 connected players with chips, and one with that many.", no_flip: "The flip is already over.",
  flip_short: "You have no chips for a flip.", flip_wait: "After a flip, also a failed one, the table first plays an orbit. The host can start one any time.", flip_nobody: "They have no chips now, or are not connected.",
  below_bought_in: "You have already bought in more than that.", own_limit: "That is past your limit. You can change it in the ledger.",
  limit_in_play: "You are playing for more than that now. Lower it afterwards.", side_stale: "The host has changed the side game. Look again.",
  craps_open: "There is a craps table already.", craps_full: "The bank cannot cover more on that.",
  comes_back: "They come back with what they left with. Let them buy in new first.",
  rebuy_waits: "The chips you asked for would go past that. Take that back first.", no_request: "That request is gone.", no_person: "They are no longer at the table.",
  no_line: "That line cannot be changed right now. If their hand is still running, wait for its end.",
  wrong_pin: "That is not the PIN you have now. After 5 wrong tries it is locked for an hour, or until the host unlocks it.",
  pin_locked: "Too many wrong tries. The PIN is locked for an hour, or until the host unlocks it.",
  payments_changed: "The payments have just changed. Look again.", payments_full: "That is as many payments as fit here. Take one back first.",
  own_choice: "They sat out themselves. Only they can come back.",
  name_taken: "Someone at the table already has that name.", seat_taken: "That seat is taken.",
  table_full: "All 6 seats are taken.", line_full: "10 people are waiting already.", no_wait: "Not on the wait list any more.", seat_gone: "That seat is not kept any more.", watch_full: "10 people are watching already.", need_players: "Starting needs 2 players with chips.",
  slow_down: "Too many tries. Wait a few seconds.", too_soon: "One offer every 20 seconds.", cards_move: "Not while cards are being passed, split or bid for.", unknown_type: "This table cannot do that yet.",
  done: "The game is over.", closed: "This table is not taking requests right now.", declined: "The host said no. You cannot ask again yet.",
  buy_full: "Your stack is as large as it may be bought here.", buy_range: "That is outside your own limits for this table.", no_match: "Nobody has more than you now.",
  rebuy_open: "You already asked. Wait for the host.", no_rebuy: "That was already answered or taken back.",
  face_busy: "You have an open-face match or a challenge already.", face_taken: "They are in an open-face match already.", face_wait: "They said no a moment ago. Ask again later.",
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
export const text = (node, s) => { if (node.textContent !== s) node.textContent = s; };
export const button = (label, onclick, cls = "btn") => el("button", { type: "button", class: cls, onclick }, label);
export const field = (label, input, hint) => el("label", { class: "field" }, el("span", {}, label), input, hint && el("small", {}, hint));

/** A native menu for a number or null, from [value, label] pairs. A value that is not on it gets a line of its own, so saving never changes it. */
export function menu(options, other) {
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
export function keyed(root, items, key, make) {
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
export function toast(message, ms = 4000) {
  const box = document.getElementById("toast");
  box.textContent = message;
  // A modal dialog is in the top layer, so the message has to be there too.
  if (box.showPopover) { if (box.matches(":popover-open")) box.hidePopover(); box.showPopover(); }
  box.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hush, ms);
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
  asked(d);
  return d;
}

/** A question with optional fields {name: input}. onOk(values) may reject with an API code: the dialog stays and says why. */
export function ask({ title, body, fields = [], ok, danger, onOk, no }) {
  const error = el("p", { class: "error", role: "alert" });
  const yes = el("button", { class: danger ? "btn red" : "btn white" }, ok);
  const form = el("form", {}, body && el("p", {}, body), ...fields, error,
    el("div", { class: "pair" }, no ? button(no[0], async (e) => { if (await run(no[1](), e.currentTarget)) d.close(); }) : button("Cancel", () => d.close()), yes));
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
const BESIDE = { openface: "open-face" }; // where the name of the game is not the word for it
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
const offersFlips = (s) => s.you.can.includes("flip_ok"); // host and co-host. Anybody else's flip is a proposal, for the majority to decide
const myFlip = (s) => offersFlips(s) || s.flip_by?.person === s.you.id; // may this person call off the one that is on

/** The most a flip can be for: somebody here must have it. Who has less is in for all they have. */
function flipMost(s) {
  const has = (p) => s.ledger.find((r) => r.person === p.id)?.stack ?? p.stack; // with the chips bet in this hand
  const here = s.people.filter((p) => p.connected && !p.left).map(has).filter((n) => n > 0);
  return here.length > 1 && (offersFlips(s) || has(myself(s)) > 0) ? Math.max(...here) : 0;
}

/** The last flip of this table, to have it once more: its amount, its game and its boards, from the last ten hands. For the host and co-host, and right after it for who was in it. Null when that is not possible now. */
export function lastFlip(s) {
  if (!offersFlips(s)) return !s.flip_by && s.you.can.includes("flip_start") && s.you.flip_again?.amount <= flipMost(s) ? s.you.flip_again : null;
  const h = s.history.findLast((x) => x.kind === "flip"), sum = h?.each;
  return sum && !s.flip_by && s.you.can.includes("flip_start") && (s.table.games.includes(h.game) || h.game === flipGame(s)) && sum <= flipMost(s) ? { amount: sum, game: s.table.games.includes(h.game) ? h.game : null, ...(h.double && { double: true }) } : null;
}
export const flipAgain = (send, last) => send("flip_start", last);
/** May this person let the proposal that is on go on without a majority. */
const mayApprove = (s) => !!s.flip_by?.vote && !s.flip_by.ok && s.you.can.includes("flip_ok");

/** Whose whole stack a flip can be for, you first. Who is all in may still win: it is what they have after the hand that counts. */
export function flipStacks(s) {
  const playing = midway(s) ? (s.hand || s.house || s.ofc).players.filter((p) => !p.folded).map((p) => p.person) : [];
  return s.people.filter((p) => p.connected && !p.left && (p.stack > 0 || playing.includes(p.id))).sort((a, b) => (a.seat - (myself(s)?.seat ?? 0) + 6) % 6 - (b.seat - (myself(s)?.seat ?? 0) + 6) % 6);
}

/** What a flip is dealt in without a choice, as _flip_game in poker/table.py: the game of the hand before, or the one chosen since, and PLO in place of one that is not fair without decisions. */
export function flipGame(s) {
  const now = playedLast(s);
  return flippable(now) ? now : "plo";
}
/** The game that is named with a flip: the one somebody picked, or PLO that stands in for another. Null when it is simply the game of the hand before. */
export const flipNamed = (s) => s.flip_by?.game || (s.flip && s.flip.game !== playedLast(s) ? s.flip.game : null);
function playedLast(s) {
  const last = s.hand && !s.hand.done ? s.hand : s.history.findLast((h) => h.kind !== "flip");
  return s.table.choice === "off" && last && s.table.games.includes(last.game) ? last.game : s.table.game;
}

/** The games of the table to pick one from, in place of the rest of the dialog `d` while it is open. A button beside the title says which one is on. */
function flipGames(d, now, moved, doubled) {
  const form = d.querySelector("form");
  const list = mountBuilder({ pick: (o, r, how) => pick(o.game, how) }), random = button("Random", () => pick(RANDOM, "whole"));
  random.title = "Any game that is on tonight, drawn when the flip is dealt";
  const take = button("Take this game", () => show(false), "btn white wide");
  const view = el("div", { class: "games", hidden: true }, random, list.node, list.told, take);
  let picked = null; // until then it is what comes without a choice
  const on = () => picked || flipGame(now());
  const name = el("b"), open = el("button", { type: "button", class: "game", "aria-expanded": "false", onclick: () => show(view.hidden) }, name);
  /** A game is taken at once, another size of it when they are done. */
  function pick(id, how) {
    picked = id;
    how ? show(false) : draw();
  }
  function draw() {
    list.draw({ flat: true, games: now().table.games, usual: now().menu?.usual, on: on(), players: ready(now()) });
    random.setAttribute("aria-pressed", String(on() === RANDOM));
    tell();
  }
  function tell() { text(name, shortName(on(), doubled())); open.setAttribute("aria-label", `Game: ${gameName(on(), doubled())}. Change`); }
  function show(yes) {
    view.hidden = !yes;
    form.hidden = yes;
    open.setAttribute("aria-expanded", String(yes));
    draw();
    yes ? list.node.querySelector("[aria-pressed=true]")?.focus() : moved();
  }
  d.querySelector("h2").after(open);
  d.append(view);
  tell();
  return { on, get game() { return now().table.games.includes(on()) || picked ? on() : null; }, tell }; // null: PLO where it is not on tonight
}

let putAway = () => {}; // the panel, where it covers the table: set by mountPanel
const flipIn = (s) => `Flip in ${s.you.flip_wait} hand${s.you.flip_wait > 1 ? "s" : ""}`; // never for the host and co-host
const FLIP = "poker.flip"; // in this browser: {pick: 0 to 2 or "own", own: an amount, cents: the same at a table with cents}
/** One of three amounts or your own: the last one of the host and co-host is chosen, so that Enter is enough, and the smallest for who proposes one. Or somebody's whole stack, which is never chosen
    from before. `of`: whose stack is chosen already. Above it all the last flip, once more. */
export function askFlip(send, now, of) {
  const s = now(), offer = offersFlips(s), unit = s.table.cents ? "cents" : "own";
  if (s.flip || s.flip_next) {
    if (!myFlip(s)) return toast(WHY.flip_open);
    if (mayApprove(s)) {
      const off = button("Call it off", async () => { if (await run(send("flip_cancel"), off)) d.close(); }, "btn wide redtext");
      const d = ask({ title: "Approve this flip?", ok: "Approve", fields: [off], body: "Then two who say yes are enough. Nobody is in without their own yes, you neither.", onOk: () => send("flip_ok") });
      return d;
    }
    return ask({ title: "Call off the flip?", ok: "Call it off", danger: true, onOk: () => send("flip_cancel") });
  }
  /** The panel goes, so that the table is in sight, and it is said what comes now. The question itself says the rest when nothing is running. */
  const said = (what, two) => { const later = midway(now()); return () => { putAway(); if (later || !offer) toast(`Flip for ${what}${offer ? "" : " proposed"}${two ? ", double board" : ""}.${later ? ` Asked after this ${now().hand ? "hand" : "round"}.` : ""}`); }; };
  if (s.you.flip_wait) return toast(`${flipIn(s)}. ${WHY.flip_wait}`);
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
  const wholes = el("div", { class: "stacks", role: "radiogroup", "aria-label": "Or a whole stack" }, el("p", {}, "Or a whole stack"), stacks.map((x) => x.node));
  // Off each time: only "Flip again" repeats it. On the line above the stacks, so that the dialog is no bigger for it.
  const two = el("input", { type: "checkbox", class: "switch", onchange: tidy }), boards = el("label", { class: "boards", title: "Two boards, half the pot on each" }, "Double board", two);
  const may = () => canDouble(games ? games.on() : flipGame(now()), now().table.games), doubled = () => two.checked && may(); // not up to the host's switch for hands: who is in it has said yes to it
  const body = el("span");
  let games = null;
  function tidy() {
    boards.hidden = !may();
    games?.tell();
    const wins = doubled() ? "each board wins half" : "best hand wins";
    const x = stacks.find((y) => y.r.checked), then = midway(now()) ? `after this ${now().hand ? "hand" : "round"}` : "";
    ownField.hidden = !radios[3].checked;
    text(body, x ? `Everyone in puts in what ${x.mine ? "you have" : `${x.name} has`}${then && ` ${then}`}, or all they have. No betting, ${wins}.${offer ? "" : ` More than half must say yes, or the host${then && ". You are asked too"}.`}`
      : `${doubled() ? "All put" : "Everyone puts"} in this, or all they have. No betting, ${wins}.${offer ? then && ` It is asked ${then}.` : ` You are in. ${then ? `A${then.slice(1)} more` : "More"} than half must agree, or the host.`}`);
  }
  const other = (typed) => { radios[3].checked = true; tidy(); if (typed) own.value = typed; own.focus(); if (!typed) own.select(); };
  // A tap opens the phone's keys at once; the arrow keys only move the choice. A digit is the start of an amount.
  row.lastChild.onclick = (e) => { if (e.target !== radios[3]) { e.preventDefault(); other(); } };
  row.onkeydown = wholes.onkeydown = (e) => { if (/^[\d.]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); other(e.key); } };
  const fits = sizes.findLastIndex((n) => n <= most), pick = !offer ? 0 : last.pick === "own" ? 3 : [0, 1, 2].includes(last.pick) ? last.pick : 1;
  const start = of ? stacks.find((x) => x.id === of).r : pick === 3 || fits < 0 ? radios[3] : radios[Math.min(pick, fits)];
  start.checked = true;
  tidy();
  const before = !of && lastFlip(s), again = before && button(["Flip again: ", el("b", {}, `${s.table.games.length > 1 ? `${shortName(before.game || flipGame(s), before.double)}, ` : before.double ? "double board, " : ""}${num(before.amount)}`)], async () => { const tell = said(num(before.amount), before.double); if (await run(flipAgain(send, before), again)) { d.close(); tell(); } }, "btn wide again");
  const d = ask({
    title: offer ? "Start a flip" : "Propose a flip", ok: offer ? "Start" : "Propose", fields: [again, row, ownField, el("div", { class: "wholes" }, wholes, boards)].filter(Boolean), body,
    onOk: async () => {
      const x = stacks.find((y) => y.r.checked), both = doubled(), game = { ...(games && { game: games.game }), ...(both && { double: true }) };
      if (x) { const tell = said(x.mine ? "your stack" : `${x.name}'s stack`, both); await send("flip_start", { of: x.id, amount: Math.max(1, x.has), ...game }); return tell(); } // what they have now, as shown. The server keeps who
      const i = radios.findIndex((r) => r.checked), chips = i === 3 ? amount(own.value) : sizes[i], top = flipMost(now());
      if (!(chips > 0)) throw say(chipsSay());
      if (chips > top) throw say(`At most ${num(top)} now. Nobody has more.`);
      const tell = said(num(chips), both);
      await send("flip_start", { amount: chips, ...game });
      tell();
      try { localStorage.setItem(FLIP, JSON.stringify({ ...last, pick: i === 3 ? "own" : i, ...(i === 3 && { [unit]: chips }) })); } catch { /* storage blocked */ }
    },
  });
  d.classList.add("flip");
  games = s.table.games.length > 1 ? flipGames(d, now, () => (tidy(), radios.find((r) => r.checked) || stacks.find((x) => x.r.checked)?.r)?.focus(), doubled) : null;
  const fresh = setInterval(() => (d.isConnected && now() ? (stacks.forEach((x) => x.set()), tidy()) : clearInterval(fresh)), 500);
  start.focus();
}
export const usualStack = (s) => (s.table.stakes.big_blind || 10) * 100;
/** What else a request for chips says: whom it matches, that the host's own limits would not let it through, and a credit line. */
export const rebuyMore = (s, r) => [r.match && `to match ${s.people.find((p) => p.id === r.match)?.name}`, r.outside && beyond(r.outside, s.table), r.limit && `and a credit line of ${num(r.limit)}`].filter(Boolean).map((x) => `, ${x}`).join("");
export const beyond = (side, t) => (side === "above" ? `more than the most here, ${num(t.buy_max)}` : `less than the least here, ${num(t.buy_min)}`);
/** Rebuys this person may answer. A co-host may not approve their own, and the host's own needs no answer. */
export const openRebuys = (s) => s.you.can.includes("rebuy_answer") ? (s.rebuys || []).filter((r) => !r.approved && r.person !== s.you.id) : [];

export const boughtIn = (s) => s.ledger?.find((r) => r.person === s.you.id)?.bought_in ?? 0;
/** Chips you may still buy before your own limit, or null if you set none. */
export const held = (s) => s.you.held || 0; // bound in games beside this one
export const leftToBuy = (s) => s.you.limit ? Math.max(0, s.you.limit - boughtIn(s) - held(s)) : null;
/** Chips the host lets you buy without asking: the credit line, or what was agreed for you alone. Never past your own limit. */
export const free = (s) => Math.max(0, Math.min(s.you.credit ? s.you.credit - boughtIn(s) - held(s) : 0, leftToBuy(s) ?? Infinity));

/** Has just lost everything while the next hand waits, while the game for it is chosen, or when too few are left to deal one. */
export const justBroke = (s) => s.you.can.includes("rebuy") && !!(s.rebuy_wait?.people.includes(s.you.id)
  || (s.choosing || !s.next_hand_at) && !midway(s) && !myself(s)?.stack && !s.you.sitting_out && (s.hand || s.house || s.ofc)?.players.some((p) => p.person === s.you.id));
/** Then the choice is in the row of buttons below the table (table.js), and no notice says it too (app.js). Not once they have asked, or have nothing left to buy. */
export const rebuyBelow = (s) => justBroke(s) && !(s.rebuys || []).some((r) => r.person === s.you.id) && leftToBuy(s) !== 0;

/** Who wants to buy up to some amount without asking, and this person may answer. Not a co-host's own. */
export const openBankrolls = (s) => s.you.can.includes("bankroll_answer") ? (s.bankrolls || []).filter((r) => r.person !== s.you.id) : [];
export const bankrollAsk = (r) => `${r.name} asks for a credit line of ${num(r.limit)}.`;

const hostName = (s) => [...s.people, ...s.watchers].find((p) => p.id === s.table.host)?.name || "the host";
/** Beside the field of your own limit, a question of its own and off until pressed: may you rebuy up to it without asking each time? `from`: only above this is there something to ask. */
export function askToo(host, input, { on = false, from = 0 } = {}) {
  const box = el("input", { type: "checkbox", checked: on }), words = el("span"), node = el("label", { class: "check asktoo" }, box, words);
  const tidy = () => { box.disabled = !(amount(input.value) > from); node.classList.toggle("off", box.disabled); };
  input.addEventListener("input", tidy);
  const self = { node, tidy, get on() { return box.checked && !box.disabled; }, host(name) { text(words, `Ask ${name} to let me rebuy up to this without asking`); } };
  self.host(host);
  tidy();
  return self;
}
const LIMIT = "The most chips you bring in all. Only a side game you say yes to can go past it.";
/** "Your limit: 2,000, 500 left", as it is said wherever a player reads it. */
export const limitWords = (s) => `Your limit: ${s.you.limit ? `${num(s.you.limit)}, ${num(leftToBuy(s))} left` : "none"}`;

/** Your own limit, changed without buying. `then`: what comes after it is closed. */
export function askBankroll(send, now, then) {
  const s = now(), had = boughtIn(s), may = s.you.credit || 0, host = hostName(s), top = el("input", { ...CHIPS, required: false, placeholder: "No limit", value: s.you.limit ? num(s.you.limit) : "" });
  const too = !s.table.credit && s.table.host !== s.you.id && !s.table.practice && askToo(host, top, { on: (s.bankrolls || []).some((r) => r.person === s.you.id), from: may });
  const d = ask({
    title: "Your limit", ok: "Save", fields: [field("Chips", top, "Empty: no limit."), too && too.node, may > 0 && el("p", { class: "note" }, `Up to ${num(may)} you rebuy without asking.`)].filter(Boolean),
    body: `The most chips you bring in all, ${num(had)} so far. Only a side game you say yes to can go past it.`,
    onOk: async () => {
      const typed = top.value.trim(), limit = typed ? amount(typed) : null;
      if (typed && !(limit > 0 && limit <= MOST)) throw say(chipsSay());
      if (typed && limit < had && limit !== s.you.limit) throw say(`You have already bought in ${num(had)}.`);
      const asks = !!limit && too && too.on;
      await send("bankroll", { limit, ...(asks && { ask: true }) });
      toast(limit ? `Saved. You can't bring in more than ${num(limit)}.${asks ? ` ${host} is asked about rebuys.` : ""}` : "Saved. You have no limit.");
    },
  });
  if (then) d.addEventListener("close", then);
}

/** Away from a practice table, which closes with it, to the start page. */
export const leavePractice = (send) => send("leave").catch(() => {}).finally(() => { location.href = "/"; });

/** Dealer's choice, ahead of time: every press counts at once, so there is nothing to save. */
export function askPick(send, now) {
  const small = el("p", { class: "note", role: "status" }); // only the host knows of phones here
  const row = el("div", { class: "doit" }), extra = el("div", { class: "doit" }), what = el("div", { class: "gm-what" }), t = now().table;
  const always = el("input", { type: "checkbox", onchange: () => set(always.checked ? { always: true } : null)() /* off is "ask me": the game must not come once more */ }), every = el("label", { class: "check" }, always, "Every time I get the button");
  let pick = now().you.pick;
  const set = (change) => async (e) => {
    const next = change && { game: t.games[0], bomb: false, double: false, always: false, ...pick, ...(soon && put), ...change };
    clearTimeout(soon); soon = 0;
    if (!change || change.game) mix = null;
    if (next) next.double &&= next.game === RANDOM ? canDouble(RANDOM, t.games) : !!gameOf(next.game)?.double;
    if (await run(send("pick_game", next || {}), e?.currentTarget)) { pick = next; remember(change?.game); }
    if (!soon) draw(); // else more was pressed since
  };
  let mix = null, put = null, soon = 0; // mix: a game put together here that is not dealt at this table now. Several presses make a game, so it is sent when they stop
  const build = mayBuild(now()), here = () => ({ ...now().table, build });
  const list = mountBuilder({ pick: (o, r) => { o = { ...o, name: r && !t.games.includes(o.game) ? ownOf(r)?.name : undefined }; mix = r && blocked(r, here()) ? r : null; if (mix) { clearTimeout(soon); soon = 0; draw(); } else { put = o; clearTimeout(soon); soon = setTimeout(set(put), 300); draw(); } }, changed: () => draw(), ask: askFor(send, now) });
  const choice = (label, on, change, title) => el("button", { type: "button", "aria-pressed": String(on), onclick: set(change), title }, label);
  function draw() {
    const words = onPhones(now());
    row.replaceChildren(choice("Ask me", !pick, null), ...(t.games.length > 1 ? [choice("Random", pick?.game === RANDOM, { game: RANDOM }, "Any game that is on tonight, drawn just before the deal")] : []));
    list.draw({ games: t.games, usual: now().menu?.usual, on: mix ? keyOf(mix) : soon ? put.game : pick?.game, two: !mix && !!(soon ? put : pick)?.double, build, players: ready(now()), option: t.double, twice: t.run_twice !== "off" });
    list.told.hidden = !pick && !mix && !soon;
    what.replaceChildren(...(mix ? [el("p", { class: "why" }, `${blocked(mix, here())}. ${pick ? `Your next game is still ${shortName(pick.game, pick.double)}.` : "You are asked when you get the button."}`)] : pick?.bomb && t.bomb_dice !== "off" ? [el("p", {}, bombSays(t, pick.bomb))] : []));
    const boards = t.double && pick && (pick.game === RANDOM || !list.making);
    extra.hidden = !t.bomb && !boards;
    extra.replaceChildren(...(t.bomb ? [Object.assign(choice(bombName(pick?.bomb, Math.max(1, Math.round(t.bomb * t.stakes.big_blind))), !!pick?.bomb, { bomb: nextBomb(t, pick?.bomb) }, bombSays(t, pick?.bomb)), { disabled: !pick })] : []),
      ...(boards ? [Object.assign(choice("Double board", !!pick?.double, { double: !pick?.double }), { disabled: pick.game === RANDOM ? !canDouble(RANDOM, t.games) : !gameOf(pick.game)?.double })] : []));
    small.textContent = pick && crowded(pick.game, pick.double) ? words : "";
    small.hidden = !words;
    always.checked = !!pick?.always;
    always.disabled = !pick;
    every.classList.toggle("off", !pick);
  }
  draw();
  const d = dialog("Your next game", el("div", { class: "ahead" }, el("p", {}, "Nobody sees it before you get the button."), row, list.node, list.told, what, extra, small, every,
    button("Rules", () => showRules({ open: !pick || pick.game === RANDOM ? t.game : pick.game, ...rulesOf(now()) }), "btn wide"),
    toBlinds && now().you.can.includes("settings") && button("Change blinds", () => { d.close(); toBlinds(); }, "link"))); // beside the title, and last for the keys
  d.classList.add("menu");
  addEventListener("stars", draw);
  d.addEventListener("close", () => { removeEventListener("stars", draw); if (soon) set(put)(); });
}
export const canPick = (s) => !(s.table.ofc === "only" && s.ofc) && dealersChoice(s.table) && s.you.can.includes("pick_game") && !s.choosing?.yours && (s.table.games.length > 1 || mayBuild(s) || s.table.bomb > 0 || s.table.double && s.table.games.some(twice));

/** The side games one is in with a seat: a line each, with what it costs. */
export const sideRows = (list, c) => el("div", { class: "sidelines" }, list.map((x) => sideLine(x, c)).map((x) => el("details", {}, el("summary", {}, el("span", {}, x.name), el("span", { class: "num" }, x.cost), el("i", { class: "chev" })), el("p", {}, x.words))));

/** Who had a seat tonight and got up by themselves: nobody is asked. */
export function takeSeat(send, now) {
  const { back } = now().you, told = now().sides?.asked || [], go = () => send("take_seat", told.length ? { sides: told.map((x) => x.terms) } : {});
  if (!told.length) return run(go());
  const full = now().full;
  ask({ title: full ? "Join the wait list" : "Take your seat again", ok: full ? "Join" : "Sit down", body: `${full ? "You are asked when a seat is free. " : ""}${back?.stack ? `You come back with ${num(back.stack)}. ` : ""}With a seat you are in:`, fields: [sideRows(told)], onOk: go });
}

export const nth = (n) => n + (["", "st", "nd", "rd"][n] || "th"); // up to 10 wait
/** Pressed on "2nd in line". */
export function askLine(send, wait) {
  const d = ask({ title: `${nth(wait.place)} in line`, ok: "Get off the list", no: ["Stay in line", async () => true], body: "When a seat is free you have 45 seconds to sit down.", onOk: () => send("wait", { do: "off" }) });
  d.id = "in-line"; // app.js closes it when a seat is there
  d.querySelector(".pair .btn").focus();
}
/** From the page of somebody who watches: the normal request, for the host to say yes to. */
export function askSeat(send, now) {
  const s = now(), { back } = s.you, stack = el("input", { ...CHIPS, required: false, placeholder: "Table's usual buy-in" }), limit = el("input", { ...CHIPS, required: false, placeholder: "No limit set" }), note = el("input", { type: "text", maxlength: 140, autocomplete: "off" });
  const told = s.sides?.asked || [], hosts = s.table.host === s.you.id, too = !hosts && !s.table.credit && askToo(hostName(s), limit);
  ask({
    title: s.full ? "Join the wait list" : hosts ? "Take a seat" : "Ask for a seat", ok: s.full ? "Join" : hosts ? "Sit down" : "Ask", body: (s.full ? `No seat is free. ${hosts ? "You" : "Once the host says yes, you"} are asked when one is.` : hosts ? "" : "The host has to say yes.")
      + (!back ? "" : back.stack ? ` You come back with ${num(back.stack)}.` : " You come back with what is left when the hand ends.") + (told.length ? ` With a seat you are in: ${told.map((x) => sideWords(x)).join(" ")}` : ""),
    fields: [!back && field("Buy-in", stack), field("Your limit", limit, LIMIT), too && too.node, !hosts && field("Note to the host", note)].filter(Boolean),
    onOk: async () => {
      const chips = amount(stack.value), most = amount(limit.value);
      if (stack.value.trim() && !(chips > 0 && chips <= MOST) || limit.value.trim() && !(most > 0 && most <= MOST)) throw say(chipsSay());
      if (limit.value.trim() && most < (chips || 1)) throw say("Your limit cannot be less than the buy-in.");
      await send("ask_seat", { ...(told.length && { sides: told.map((x) => x.terms) }), ...(stack.value.trim() && { stack: chips }), ...(limit.value.trim() && { limit: most, ...(too && too.on && { ask: true }) }), ...(note.value.trim() && { note: note.value.trim() }) });
    },
  });
}
export const canWatch = (s) => s.table.watch && s.you.can.includes("watch") && (s.table.host === s.you.id || s.watchers.some((w) => w.id === s.table.host && w.connected) || s.people.filter((p) => !p.left).length > 1);

let gotUp = -Infinity;
/** This page has just begun to watch: what was on goes, and a second press that was meant for it does nothing. */
export function nowWatching() {
  gotUp = performance.now();
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
}
const STILL = (s) => `You stay the host: come back in this browser${s.you.has_pin ? " or with your name and PIN" : ""}. Until then others can only let people in.`;

export function askLeave(send, state) {
  const hosts = state.table.host === state.you.id, quit = (fields) => send("leave", fields).catch((e) => { if (e.message !== "closed") throw e; });
  if (state.you.watching) {
    if (performance.now() - gotUp < 1500) return;
    const d = ask({ title: hosts ? "Leave the table?" : "Stop watching?", ok: hosts ? "Leave" : "Stop watching", body: hosts && !state.people.some((p) => !p.left) ? "Nobody has a seat: the table closes for good." : hosts ? STILL(state) : "To come back, the host has to let you in again.", onOk: () => quit() });
    d.querySelector(".pair .btn").focus(); // Cancel: Enter is easily pressed once too often
    return;
  }
  if (state.table.practice) return leavePractice(send); // nothing to lose there
  const me = myself(state), kept = state.watchers.some((w) => w.id === state.table.host && w.connected), alone = !kept && state.people.filter((p) => !p.left).length < 2; // while the host watches the table stays
  const live = dealtIn(state), hand = state.hand || state.ofc ? "hand" : "round";
  const place = state.round?.people.find((x) => x.person === me.id), aside = place?.aside;
  // Before a win the whole cost of the round is paid: see _leave_round in poker/table.py.
  const owed = place && !place.won && !live ? Math.max(0, (state.round.need || 0) - aside) : 0, debt = Math.max(0, owed - me.stack), game = state.round?.kind === "stand" ? "stand-up" : "squid";
  const d = ask({
    title: "Leave the table?", ok: live ? `Leave after this ${hand}` : "Leave", danger: true, fields: [!alone && laterRow(send, state, Date.now() + skew, () => d.close()), canWatch(state) && button("Leave the seat and watch", async (e) => { if (await run(send("watch", { after: live }), e.currentTarget)) d.close(); }, "btn wide"),
      live && button(state.hand ? "Leave now and fold" : state.ofc ? "Leave now, your cards are set for you" : "Leave now", async (e) => { if (await run(quit(), e.currentTarget)) d.close(); }, "link")].filter(Boolean),
    body: alone ? "You are the last one here: the table closes for good."
      : live ? `You finish this ${hand} first. If you come back, you come back with your chips. ${hosts ? STILL(state) : ""}`.trim()
      : `${aside + owed ? `${num(aside + owed)} for the ${game} round goes to the others${debt ? `, ${num(debt)} of it from your bankroll` : ""}. ` : ""}You leave with ${num(me.stack - owed + debt)} chips${me.stack > owed ? ", and come back with them" : ""}.${hosts ? ` ${STILL(state)}` : ""}`,
    onOk: () => quit({ after: live }),
  });
}

/** The way back from a lost phone. Who has a PIN types it first: the server wants it. */
export function askPin(send, state) {
  const has = state.you.has_pin, old = el("input", { ...PIN, required: true }), next = el("input", { ...PIN, required: true });
  for (const i of [old, next]) i.addEventListener("input", () => { i.value = i.value.replace(/\D/g, ""); });
  ask({
    title: has ? "Change your PIN" : "Set a PIN", ok: "Save", fields: [has && field("The PIN you have now", old), field(has ? "New PIN" : "6-digit PIN", next)].filter(Boolean),
    body: "Your name and this PIN get your seat back on another device.",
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
    body: `${r.name} left with ${num(r.stack)}, bought in ${num(r.bought_in)}. Both lines become one. No chips move, and you can undo it.`,
    onOk: () => send("merge", { line: r.person, into: pick.value }),
  });
}
/** Somebody who left with chips comes back with those. The host may let them buy in like somebody new, and take that back. */
const askAnew = (send, back, r) => back.free ? run(send("buy_in", { line: r.person, free: false })) : ask({
  title: `Let ${r.name} buy in new?`, ok: "Let them", onOk: () => send("buy_in", { line: r.person, free: true }),
  body: `${r.name} left with ${num(back.stack)} and would come back with exactly that. This lets them ask for any amount. The ledger keeps their result.`,
});
/** The host ends the evening, or takes that back. */
export const askEnd = (send, s) => ask({
  title: "End the game?", ok: "End the game", onOk: () => send("finish", { on: true }),
  body: `${midway(s) ? "This hand is played first. " : ""}Then there are no more hands, seats or chips. The link shows the results and who pays whom for 30 days. You can open the game again.`,
});
/** What the line of x says once r is in it. At the table their chips stay what they have in front of them. */
const afterwards = (r, x) => `bought in ${num(x.bought_in + r.bought_in - (x.left ? 0 : r.stack))}, ${x.left ? `left with ${num(x.stack + r.stack)}` : `now ${num(x.stack)}`}, net ${signed(x.net + r.stack - r.bought_in)}`;
const askApart = (send, s, m) => {
  const into = s.ledger.find((x) => x.person === m.into), net = m.stack - m.bought_in;
  ask({
    title: `Take ${m.name} apart again?`, ok: "Take apart", onOk: () => send("unmerge", { line: m.line }),
    body: `${m.name} gets a separate line again: bought in ${num(m.bought_in)}, left with ${num(m.stack)}, net ${signed(net)}. ${into.name} then has net ${signed(into.net - net)}. No chips move.`,
  });
};

/** Who pays whom, so that everybody ends at 0: [{from, to, amount}]. Never more payments than people less one. Somebody who left and came back counts once.
 *  The rake gets its part like a player, and is never taken for one of that name.
 *  Equal amounts first, then the largest with the largest. ponytail: not always the fewest possible, that takes trying every group.
 *  `payments`: made already. One comes off its own line, so that the others stay as people were told; one that has no line there, or is larger, makes them all anew. */
export function settle(ledger, payments = []) {
  const net = new Map(), key = (r) => (r.person === "rake" ? 0 : r.name), of = new Map(ledger.map((r) => [r.person, key(r)]));
  for (const r of ledger) net.set(key(r), (net.get(key(r)) || 0) + r.net);
  const made = payments.map((p) => ({ from: of.get(p.payer), to: of.get(p.to), amount: p.amount })).filter((p) => p.from !== p.to);
  const plan = () => {
    const side = (sign) => [...net].filter(([, n]) => n * sign > 0).map(([name, n]) => ({ name: name || "the rake", n: n * sign })), owe = side(-1), get = side(1), out = [];
    const most = (list) => list.reduce((a, b) => (b.n > a.n ? b : a));
    const pay = (a, b) => { const amount = Math.min(a.n, b.n); out.push({ from: a.name, to: b.name, amount }); a.n -= amount; b.n -= amount; };
    for (const a of owe) { const b = get.find((x) => x.n === a.n); if (b) pay(a, b); }
    for (;;) {
      const a = owe.filter((x) => x.n), b = get.filter((x) => x.n);
      if (!a.length || !b.length) return out;
      pay(most(a), most(b));
    }
  };
  const lines = plan();
  if (made.every((p) => { const x = lines.find((l) => l.from === (p.from || "the rake") && l.to === (p.to || "the rake")); return x && (x.amount -= p.amount) >= 0; })) return lines.filter((x) => x.amount);
  for (const p of made) { net.set(p.from, net.get(p.from) + p.amount); net.set(p.to, net.get(p.to) - p.amount); }
  return plan();
}
const settleText = (s) => [...settle(s.ledger, s.payments).map((p) => `${p.from} pays ${p.to} ${num(p.amount)}`), ...(s.payments || []).map((p) => `${lineName(s.ledger, p.payer)} paid ${lineName(s.ledger, p.to)} ${num(p.amount)}`)];
const lineName = (ledger, id) => (id === "rake" ? "the rake" : ledger.find((r) => r.person === id)?.name);
/** Those who can pay or be paid: [id, name], each name once, as in settle(). Who sits here comes first in the ledger. */
const lineIds = (ledger) => [...new Map(ledger.map((r) => [lineName(ledger, r.person), r.person]).reverse())].map(([name, id]) => [id, name]).reverse();
const mayNote = (s, a, b) => [a, b, s.table.host, s.table.cohost].includes(s.you.id);
const noted = (s, payer, to) => s.payments.filter((p) => p.payer === payer && p.to === to).length;

/** What is still owed and what was paid. A tick writes that payment down, and taking it away takes it back.
 *  now(), send: only there for somebody who may write some down. */
export function settleList({ ledger, payments = [], now, send }) {
  const ids = new Map(lineIds(ledger).map(([id, name]) => [name, id]));
  const row = (payer, to, amount, x) => {
    const names = [payer, to].map((id) => el("b", {}, lineName(ledger, id))), may = send && mayNote(now(), payer, to);
    const box = may && el("input", { type: "checkbox", checked: !!x, onchange: async () => {
      box.disabled = true;
      if (await run(x ? send("unpaid", { payment: x.id }) : send("paid", { payer, to, amount, seen: noted(now(), payer, to) }))) return; // the next state draws it anew
      box.checked = !!x;
      box.disabled = false;
    } });
    return el("li", { class: x ? "paid" : null }, el("span", {}, names[0], x ? " paid " : " pays ", names[1], x?.by && el("small", {}, `Written down by ${x.by}`)), el("b", {}, num(amount)),
      may ? el("label", { class: "check" }, box, "Paid") : x && el("small", {}, "Paid"));
  };
  const due = settle(ledger, payments).map((p) => row(ids.get(p.from), ids.get(p.to), p.amount)), done = payments.map((x) => row(x.payer, x.to, x.amount, x));
  return [!due.length && el("p", {}, "Nobody owes anything."), due.length + done.length > 0 && el("ul", { class: "settle ticks" }, due, done),
    send && ids.size > 1 && button("Add a payment", () => askPaid(now, send), "link")].filter(Boolean);
}
/** Any amount between any two. Who is neither host nor co-host is one of them. */
function askPaid(now, send) {
  const s = now(), me = s.you.id, all = mayNote(s), list = lineIds(s.ledger), mine = settle(s.ledger, s.payments).map((p) => [p.from, p.to].map((name) => list.find(([, x]) => x === name)[0]));
  const pick = () => el("select", {}, list.map(([id, name]) => el("option", { value: id }, name))), who = pick(), to = pick(), sum = el("input", { ...CHIPS });
  [who.value, to.value] = mine.find((p) => p.includes(me)) || all && mine[0] || [me, list.find(([id]) => id !== me)[0]];
  if (who.value === "") who.value = list.find(([id]) => id !== to.value)[0]; // a host who only watches has no line
  const other = (changed, rest) => () => {
    if (!all && changed.value !== me) rest.value = me;
    else if (changed.value === rest.value) rest.value = list.find(([id]) => id !== changed.value)[0];
  };
  who.onchange = other(who, to);
  to.onchange = other(to, who);
  let seen = s;
  ask({
    title: "Add a payment", ok: "Add", fields: [el("div", { class: "whom" }, field("Who paid", who), field("To", to)), field("Amount", sum)],
    onOk: () => {
      const n = amount(sum.value), was = noted(seen, who.value, to.value);
      if (!(n > 0 && n <= MOST)) throw say(chipsSay());
      seen = now(); // told once that something changed, they decide
      return send("paid", { payer: who.value, to: to.value, amount: n, seen: was });
    },
  });
}
let drawSettle = null; // while it is open
let toBlinds = null; // the host's way there, from the name of the game on the table
export const redrawSettle = () => drawSettle?.(); // for a page without the panel
export function showSettle(now, send) {
  let shape;
  const body = el("div", { class: "settling" }), d = dialog("Settle up", body);
  const draw = drawSettle = () => {
    const s = now(), next = JSON.stringify([s.ledger, s.payments, s.table.host, s.table.cohost, midway(s)]);
    if (next === shape) return;
    shape = next;
    body.replaceChildren(...[...settleList({ ...s, ...(s.you.can.includes("paid") && !s.table.practice ? { now, send } : {}) }),
      s.ledger.some((r) => r.person === "rake") && el("p", { class: "note" }, "Agree on who keeps the rake."),
      midway(s) && el("p", { class: "note" }, "The hand being played is not in it yet."),
      settleText(s).length > 0 && button("Copy", () => copy(settleText(now()).join("\n"), "Payments copied."), "btn wide")].filter(Boolean));
  };
  draw();
  d.addEventListener("close", () => { if (drawSettle === draw) drawSettle = null; });
}

export const byNet = (ledger) => [...ledger].sort((a, b) => (a.person === "rake") - (b.person === "rake") || b.net - a.net || a.name.localeCompare(b.name));
export const ledgerText = (s, at = Date.now()) => [`${s.table.title}, ${new Date(at).toLocaleDateString([], { day: "numeric", month: "short" })}`,
  ...byNet(s.ledger)
    .map((r) => r.person === "rake" ? `Rake: ${num(r.stack)}` : `${r.name}: ${signed(r.net)}${s.ledger.some((x) => x.stack) ? ` (in ${num(r.bought_in)}, ${r.left ? "left with" : "now"} ${num(r.stack)})` : ""}`), `On the table: ${num(ledgerSum(s.ledger).table)}`, ...settleText(s)].join("\n");

// ---------- the panel ----------

// id, name, key, is it a tab. The others say their name in place of the tabs: they are opened from the bar at the top, or from the foot of another one.
// On a wide screen the words at the top are the tabs, so there the panel says only its name.
const VIEWS = [["players", "Players", "P", true], ["ledger", "Ledger", "L", true], ["games", "Games", "A", true], ["settings", "Settings", "S", true], ["chat", "Chat", "T"], ["log", "Table log", "E"]];
const TABS = VIEWS.filter(([, , , tab]) => tab);

export function mountPanel(root, { send, code, keys }) {
  let state, tab = "players", seenChat = null, seenWishes = 0, shut = true, seals = "";
  const now = () => state;
  const views = {
    players: playersView(send, code, now, () => open("log")), ledger: ledgerView(send, now, () => open("log")), games: gamesTab(send, now, (what) => { const at = views.games.node.scrollTop; open("settings"); views.settings.visit(what, () => { open("games"); views.games.node.scrollTop = at; }); }),
    settings: settingsView(send, now, (id, list) => { open(id); if (list) views.games.list(); }, keys), chat: chatView(send), log: logView(),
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
  toBlinds = () => { open("settings"); views.settings.open("blinds"); };
  const back = button("Your turn. Back to the table", () => close(), "btn white turn"); // beside the panel, where a press closes it anyway: it comes in the middle of whatever is done here, so nothing may move
  const grip = el("div", { class: "grip" }), name = el("h2");
  const up = button("Back", () => open("ledger"), "goback"); // from the log
  const shutter = button("", () => close(), "icon");
  shutter.setAttribute("aria-label", "Close panel");
  shutter.append(icon("close"));
  root.replaceChildren(grip, el("div", { class: "tabrow" }, up, name, bar, shutter), back,
    ...VIEWS.map(([id]) => Object.assign(views[id].node, { id: `view-${id}` })));
  for (const [id, label] of VIEWS) {
    views[id].node.setAttribute("role", tabs[id] ? "tabpanel" : "region");
    views[id].node.setAttribute("aria-label", label);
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
    root.classList.toggle("named", !tabs[tab]);
    root.inert = shut;
    text(name, VIEWS.find(([id]) => id === tab)[1]);
    up.hidden = tab !== "log";
    for (const [id] of VIEWS) {
      views[id].node.hidden = id !== tab;
      if (!tabs[id]) continue;
      tabs[id].setAttribute("aria-selected", id === tab);
      tabs[id].tabIndex = id === tab ? 0 : -1;
    }
    draw();
    root.dispatchEvent(new Event("panel"));
  }
  function draw() {
    if (!state) return;
    const last = state.chat.at(-1)?.at || 0;
    if (seenChat === null || !shut && tab === "chat") seenChat = last;
    const wishes = state.you.can.includes("docket") ? wanted(state) : 0; // the host is told once, by the dot
    if (wishes < seenWishes || !shut && tab === "games") seenWishes = wishes;
    const dot = {
      games: wishes > seenWishes,
      players: (state.requests || []).length > 0, ledger: openRebuys(state).length + openBankrolls(state).length > 0 };
    for (const [id] of TABS) tabs[id].lastChild.hidden = !dot[id];
    back.hidden = !state.legal && !state.choosing?.yours && !state.house?.legal && !state.ofc?.mine?.now && !wantsBet(state);
    if (!shut) views[tab].update(state, seals);
  }
  const unread = () => state ? state.chat.filter((c) => c.at > (seenChat ?? 0) && c.person !== state.you.id && !isEmote(c.text)).length : 0;

  function open(id) {
    if (id && views[id]) tab = id;
    if (shut || id === "settings") views.settings.fresh();
    shut = false;
    show();
    if (id === "chat") views.chat.focus();
  }
  function close() {
    if (root.contains(document.activeElement)) document.activeElement.blur();
    shut = true;
    show();
  }
  putAway = () => { if (innerWidth < 900 && !shut) close(); };
  show();
  return {
    /** The settings at how the table looks, or away again. */
    look() {
      if (!shut && tab === "settings" && views.settings.at === "look") return close();
      open("settings");
      views.settings.open("look");
    },
    update(next) { state = next; setCents(next.table.cents); skew = next.now - Date.now(); draw(); drawSettle?.(); },
    settle: () => showSettle(now, send),
    /** The host's tools for one person. */
    manage(id, key) { open("players"); views.players.unfold(id, key); },
    open, close, unread,
    /** The last lines were read elsewhere. */
    read() { seenChat = state?.chat.at(-1)?.at || seenChat; draw(); },
    toggle(id) { if (!shut && tab === id) close(); else open(id); },
    get tab() { return shut ? null : tab; },
    setSeals(line) { seals = line; if (tab === "log") draw(); },
    destroy() { toBlinds = null; views.settings.destroy(); root.replaceChildren(); root.classList.remove("open"); shut = true; },
  };
}

// ---------- players ----------

/** What everybody needs now and then, on top of the players and always in the same place. */
function quickRow(send, code, now) {
  const link = button("Copy link", () => copyLink(code)), flip = button("Flip", () => askFlip(send, now)), leave = button("Leave", () => askLeave(send, now()), "btn redtext");
  const sit = button("", (e) => run(send(myself(now()).sitting_out ? "sit_in" : "sit_out"), e.currentTarget));
  return { node: el("div", { class: "quickrow" }, link, flip, sit, leave), update(s) {
    const can = (c) => s.you.can.includes(c), out = myself(s)?.sitting_out;
    link.hidden = !!s.table.practice;
    flip.hidden = !can("flip_start");
    flip.disabled = !!(s.flip || s.flip_next) && !mayApprove(s) && !myFlip(s);
    const waits = !!s.you.flip_wait && !s.flip_by; // still there to be tapped: then it says why
    text(flip, waits ? flipIn(s) : "Flip"); flip.classList.toggle("waits", waits);
    flip.title = waits || s.flip || s.flip_next ? "" : offersFlips(s) ? "Start a flip" : "Propose a flip";
    sit.hidden = !can("sit_out");
    text(sit, out ? "I'm back" : "Sit out");
    sit.title = out ? "" : "Sit out next hand";
    leave.title = s.you.watching ? "Stop watching" : "Leave table";
  } };
}

/** Is somebody in the hand or round that runs? Their chips change when it is over. */
const playing = (s, id) => midway(s) && (s.hand || s.house || s.ofc).players.some((p) => p.person === id);
/** What the host gave somebody and is not there yet. */
const chipsNext = (x) => x && `${[x.set !== null && num(x.set), x.add > 0 && `+${num(x.add)}`].filter(Boolean).join(" ")} next hand`;

function playersView(send, code, now, log) {
  const waiting = el("div", { class: "rows" }), people = el("div", { class: "rows" });
  const head = el("h3", {}, "Asking for a seat"), count = el("h3");
  const quick = quickRow(send, code, now), friends = button("New table with friends", () => leavePractice(send), "btn wide");
  const note = el("p", { class: "note" }, "Nobody sits down until the host approves.");
  const eyes = el("h3"), watchers = el("div", { class: "rows" });
  const lineHead = el("h3"), inRow = el("div", { class: "rows" });
  const node = el("div", {}, quick.node, head, waiting, count, people, lineHead, inRow, eyes, watchers, note, friends);

  function request(first) {
    const name = el("b"), about = el("p", { class: "note" }), info = el("p", { class: "note" });
    const chips = el("input", { ...CHIPS, value: num(first.stack || 0) }), seat = el("select"), top = el("input", { ...CHIPS, required: false, placeholder: now().table.credit ? num(now().table.credit) : "None", value: first.limit && first.ask && !now().table.credit ? num(first.limit) : "" }), offered = top.value;
    const seatField = field("Seat", seat), before = el("p", { class: "note result" }), same = el("select", { onchange: () => sums() }), sameField = field("Ledger", same);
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
    const no = button("", (e) => run(send("decline", { request: r.id, ...(r.twice && { same: true }) }), e.currentTarget));
    const give = button("", () => askGiveSeat(send, r, now().people.find((p) => p.id === r.same_name_as)), "btn wide");
    const form = el("div", {}, el("div", { class: "two" }, field("Chips", chips), field("Credit line", top)), sameField, before, seatField);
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
      text(before, !old ? "" : r.back?.waits ? "Their last hand still runs. They come back with what is left."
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
        text(about, [r.watch ? "Wants to watch." : r.wants_back ? "Wants their seat back." : r.watching && "Is watching.", r.outside && `Asks for ${beyond(r.outside, s.table)}.`, r.note && `"${r.note}"`, r.played_before && !r.back && "Has played at this table before.", askedAgo(r.at, Date.now() + skew)].filter(Boolean).join(" "));
        about.hidden = !about.textContent;
        const host = s.you.can.includes("kick");
        text(info, r.replaces ? "Seat handed over. It moves after the hand, unless the old device says no."
          : r.refused ? `${twin ? twin.name : "The player"} said no from the current device.`
          : twin ? `${twin.name} is already seated. This may be ${twin.name} on a new device${host ? "." : ". Only the host can hand the seat over."}` : "");
        info.hidden = !info.textContent;
        give.hidden = !twin || !host || !!r.replaces || r.watch;
        if (twin) text(give, `Give ${twin.name}'s seat back`);
        renameField.hidden = !twin || !!r.replaces;
        yes.hidden = !!r.replaces;
        seatField.hidden = s.full;
        text(no, r.twice ? "Same person" : "Decline");
        text(yes, s.full && !r.watch ? "Put in line" : "Approve");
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

  /** Adding is what is wanted most, so it comes first. A total is for putting something right. */
  function askChips(p) {
    const waits = now().chips_next?.find((x) => x.person === p.id), you = p.id === now().you.id, who = you ? "You" : p.name;
    const kinds = [["add", "Add"], ["set", "Set to"]].map(([value, label]) => [el("input", { type: "radio", name: "chips-how", value, checked: value === "add", onchange: () => { input.value = num(add() ? usualStack(now()) : p.stack); d.querySelector(".pair .white").textContent = add() ? "Add" : "Set"; input.select(); } }), label]), add = () => kinds[0][0].checked;
    const input = el("input", { ...CHIPS, value: num(usualStack(now())), "aria-label": "Chips" });
    const undo = waits && el("p", { class: "note" }, `${chipsNext(waits)}. `, button("Take it back", async (e) => { if (await run(send("add_stack", { person: p.id, amount: null }), e.currentTarget)) d.close(); }, "link"));
    const d = ask({ title: you ? "Your chips" : `${p.name}'s chips`, ok: "Add", fields: [el("div", { class: "seg", role: "group", "aria-label": "Add or set" }, kinds.map(([r, label]) => el("label", {}, r, el("span", {}, label)))), input, undo].filter(Boolean),
      onOk: async () => {
        const n = amount(input.value), more = add();
        if (!(n >= (more ? 1 : 0) && n <= MOST)) throw say(chipsSay());
        const later = playing(now(), p.id), had = now().people.find((x) => x.id === p.id)?.stack ?? 0;
        try { await send(more ? "add_stack" : "set_stack", { person: p.id, ...(more ? { amount: n } : { stack: n }) }); } catch (e) { throw e.message === "own_limit" && !you ? say(`That is past the limit ${p.name} set. Only they can change it.`) : e; }
        toast(more && later ? `${who} ${you ? "get" : "gets"} ${num(n)} after this hand.` : `${who} ${you ? "have" : "has"} ${num(more ? had + n : n)} ${later ? "after this hand" : "now"}.`);
      } });
    input.focus(); input.select(); // not the first of the two choices
  }
  const rows = new Map();

  function person(first) {
    let p = first;
    const name = el("b"), tags = el("small"), stack = el("span", { class: "num" });
    const act = (label, fn, cls = "btn") => button(label, fn, cls);
    const cohost = act("", (e) => run(send("cohost", { person: now().table.cohost === p.id ? null : p.id }), e.currentTarget));
    const unlock = act("Unlock PIN", (e) => run(send("unlock_pin", { person: p.id }), e.currentTarget, "PIN unlocked."));
    const sit = act("", (e) => run(send(p.sitting_out ? "put_in" : "put_out", { person: p.id }), e.currentTarget));
    const tools = el("div", { class: "tools", hidden: true }, sit,
      act("Chips", () => askChips(p)),
      act("Credit line", () => {
        const s = now(), had = s.credits?.find((x) => x.person === p.id)?.limit, input = el("input", { ...CHIPS, required: false, placeholder: s.table.credit ? num(s.table.credit) : "None", value: had ? num(had) : "" });
        ask({ title: `Credit line for ${p.name}`, ok: "Save", fields: [field("Chips", input, s.table.credit ? `Empty: ${num(s.table.credit)}, like everybody.` : "Empty: you are asked every time.")],
          body: `Up to this many chips in all, ${p.name} buys in again without asking you. So far: ${num(s.ledger.find((r) => r.person === p.id)?.bought_in ?? 0)}.`,
          onOk: async () => {
            const typed = input.value.trim(), limit = typed ? amount(typed) : null;
            if (typed && !(limit > 0 && limit <= MOST)) throw say(chipsSay());
            await send("credit", { person: p.id, limit });
          } });
      }),
      cohost,
      act("Make host", () => ask({ title: `Make ${p.name} the host?`, ok: "Make host",
        body: `You ${now().you.watching ? "" : "stay in your seat and "}lose the host tools.`, onOk: () => send("transfer", { person: p.id }) })),
      unlock,
      act("Remove", () => ask({ title: `Remove ${p.name}?`, ok: "Remove", danger: true,
        body: "They lose the seat. They can ask again after 5 minutes.", onOk: () => send("kick", { person: p.id }) }), "btn redtext"));
    const phone = el("span", { class: "phone", role: "img", "aria-label": "On a phone", title: "On a phone" }, icon("phone"));
    const fold = (shut) => { tools.hidden = shut; more.setAttribute("aria-expanded", !shut); }, more = button("", () => fold(!tools.hidden), "icon small unfold");
    more.setAttribute("aria-expanded", "false");
    const face = pic(null), noPic = act("Remove picture", (e) => run(send("unpicture", { person: p.id }), e.currentTarget));
    tools.append(noPic);
    const eyeBtn = el("button", { type: "button", class: "mutes", onclick: () => { const on = !isHidden(p.id); hide(p.id, on); paint(); setPic(face, picOf(p)); toast(on ? `${p.name}'s emotes, throws and picture are hidden for you.` : `${p.name}'s emotes, throws and picture are back.`); } });
    const paint = () => { const on = isHidden(p.id); text(eyeBtn, on ? "Show emotes" : "Hide emotes"); eyeBtn.setAttribute("aria-pressed", String(on)); eyeBtn.title = `${on ? "Show" : "Hide"} emotes, throws and picture`; eyeBtn.setAttribute("aria-label", `Hide ${p.name}'s emotes, throws and picture`); };
    // The whole line opens it. The arrow is the button for keys and screen readers.
    const top = el("div", { class: "line", onclick: (e) => { if (!more.hidden && !e.target.closest("button")) more.click(); } }, face, el("div", { class: "who" }, name, phone, tags), stack, eyeBtn, more);
    const row = {
      node: el("div", { class: "person" }, top, tools),
      unfold(key) { if (more.hidden) return; fold(false); row.node.scrollIntoView({ block: "nearest" }); if (key) more.focus({ preventScroll: true }); },
      set(next) {
        p = next;
        const s = now(), self = p.id === s.you.id, locked = (s.pin_locked || []).includes(p.id);
        text(name, p.name);
        text(tags, [self && "You", p.bot && "Bot", p.id === s.table.host && "Host", p.id === s.table.cohost && "Co-host", p.left && "Left",
          !p.left && !p.connected && "Offline", p.away ? "Away" : p.sitting_out && "Sitting out", locked && "PIN locked", chipsNext(s.chips_next?.find((x) => x.person === p.id))].filter(Boolean).join(", "));
        phone.hidden = !s.phones?.includes(p.id);
        setPic(face, picOf(p));
        eyeBtn.hidden = self || p.left || !s.table.throws; paint();
        text(stack, num(p.stack));
        const all = s.you.can.includes("set_stack"), can = (all || s.you.can.includes("put_out") && !self) && !p.left && !s.table.practice; // a stand-in can only sit people out
        more.hidden = !can; top.classList.toggle("unfolds", can);
        more.setAttribute("aria-label", `Manage ${p.name}`);
        if (!can) fold(true);
        [...tools.children].forEach((b, i) => { b.hidden = i > 1 && self || i > 0 && !all || i === 0 && self; }); // Chips are also for yourself
        unlock.hidden = !locked;
        noPic.hidden = !all || self || !p.picture;
        text(sit, p.sitting_out ? "Deal in" : "Sit out next hand");
        text(cohost, p.id === s.table.cohost ? "Remove co-host" : "Make co-host");
      },
    };
    rows.set(p.id, row);
    return row;
  }
  function watcher(first) {
    let w = first;
    const name = el("b"), tags = el("small"), out = button("Remove", () => ask({ title: `Remove ${w.name}?`, ok: "Remove", danger: true,
      body: "They can ask again after 5 minutes.", onOk: () => send("kick", { person: w.id }) }), "btn small");
    out.setAttribute("aria-label", `Remove ${w.name}`);
    const lead = button("Make host", () => ask({ title: `Make ${w.name} the host?`, ok: "Make host",
      body: `They get the host's tools and still see no cards. You ${now().you.watching ? "" : "stay in your seat and "}lose the tools.`, onOk: () => send("transfer", { person: w.id }) }), "btn small");
    lead.setAttribute("aria-label", `Make ${w.name} the host`);
    return { node: el("div", { class: "person" }, el("div", { class: "line" }, el("div", { class: "who" }, name, tags), lead, out)), set(next) {
      w = next;
      const s = now();
      text(name, w.name);
      text(tags, [w.id === s.you.id && "You", w.id === s.table.host && "Host", !w.connected && "Offline"].filter(Boolean).join(", "));
      out.hidden = !s.you.can.includes("kick") || w.id === s.table.host;
      lead.hidden = !s.you.can.includes("transfer") || w.id === s.table.host;
    } };
  }
  /** Somebody on the wait list. */
  function inLine(first) {
    let x = first;
    const name = el("b"), tags = el("small"), up = button("To the front", (e) => run(send("wait_first", { request: x.id }), e.currentTarget), "btn small");
    const out = button("Remove", () => ask({ title: `Take ${x.name} off the wait list?`, ok: "Remove", danger: true, body: "They can ask again after 5 minutes.", onOk: () => send("wait_off", { request: x.id }) }), "btn small");
    return { node: el("div", { class: "person" }, el("div", { class: "line" }, el("div", { class: "who" }, name, tags), up, out)), set(next) {
      x = next;
      const s = now(), at = s.waitlist.indexOf(x), tools = s.you.can.includes("wait_first");
      text(name, `${at + 1}. ${x.name}`);
      text(tags, [s.you.wait?.place === at + 1 && "You", x.asked && "Being asked now"].filter(Boolean).join(", "));
      up.hidden = !tools || !at;
      out.hidden = !tools;
      up.setAttribute("aria-label", `Move ${x.name} to the front of the wait list`);
      out.setAttribute("aria-label", `Take ${x.name} off the wait list`);
    } };
  }
  return {
    node,
    /** The tools of one person, open and in sight. */
    unfold(id, key) { rows.get(id)?.unfold(key); },
    update(s) {
      text(lineHead, `Waiting: ${s.waitlist.length}`);
      lineHead.hidden = !s.waitlist.length;
      keyed(inRow, s.waitlist, (x) => x.id, inLine);
      text(eyes, `${s.watchers.length} watching`);
      eyes.hidden = !s.watchers.length;
      keyed(watchers, s.watchers, (w) => w.id, watcher);
      const requests = s.requests || [];
      head.hidden = !requests.length;
      text(head, requests.some((r) => r.watch) ? "Asking to come in" : "Asking for a seat");
      keyed(waiting, requests, (r) => r.id, request);
      text(count, s.table.practice ? "Players" : `${s.people.length} of 6 seats taken`);
      note.hidden = !!s.table.practice;
      quick.update(s);
      friends.hidden = !s.table.practice;
      keyed(people, s.people, (p) => p.id, person);
    },
  };
}
export const copyLink = (code) => copy(`${location.origin}/t/${code}`, "Link copied. Send it to your friends.");

// ---------- ledger ----------

function ledgerView(send, now, log) {
  let lines = null, dealt = null;
  const debt = (x) => (x.bankroll ? ` (${num(x.bankroll)} from the bankroll)` : "");
  const asks = el("div", { class: "rows" }), tops = el("div", { class: "rows" }), body = el("tbody"), none = el("p", { class: "note" }, "No ledger yet."), onTable = el("small", { class: "ontable" }), sums = [el("td"), el("td"), el("td")];
  const table = el("table", {}, el("thead", {}, el("tr", {}, ["Name", "Bought in", "Now", "Net"].map((h) => el("th", { scope: "col" }, h)))), body,
    el("tfoot", {}, el("tr", {}, el("th", { scope: "row" }, "Total", onTable), ...sums)));
  const rebuy = button("Add chips", () => askAdd(send, now), "btn white");
  const share = button("Copy", () => copy(ledgerText(now()), "Ledger copied."));
  const even = button("Settle up", () => showSettle(now, send), "btn wide");
  const rounds = el("div"), past = el("section", { class: "rounds" }, el("h3", {}, "Rounds with a bank"), rounds);
  const deals = el("div"), faces = el("section", { class: "rounds" }, el("h3", {}, "Open-face hands"), deals);
  const node = el("div", {}, asks, tops, table, none, el("div", { class: "pair" }, share, rebuy), even, past, faces,
    el("p", { class: "note" }, "Play chips. Net is chips now minus chips bought, after each hand."), lineRow("Table log", log).node);
  // Under your own line, and only you see it: the most you will bring in all, and what you need not ask for.
  const mineRow = () => {
    const words = el("span");
    return { node: el("tr", { class: "mine" }, el("td", { colspan: 4 }, el("div", {}, words, el("button", { type: "button", class: "link", "aria-label": "Change your limit", onclick: () => askBankroll(send, now) }, "Change")))),
      set: ({ says, more }) => text(words, `${says}${more ? `. ${num(more)} without asking` : ""}`) };
  };
  const row = (first) => {
    if (first.mine) return mineRow();
    let r;
    const cells = [el("th", { scope: "row" }), el("td"), el("td"), el("td")], name = el("span"), joined = el("div"), beside = el("div", { class: "note", title: "Won or lost beside the table. Part of Bought in." }), side = el("small", { class: "bk", title: "Paid for side games and rounds with a bank. Part of Bought in." });
    const same = button("Same person as…", () => askSame(send, now(), r), "sub"), anew = button("", () => askAnew(send, now().comes_back.find((x) => x.line === r.person), r), "sub");
    cells[0].append(name, joined);
    return { node: el("tr", {}, cells), set(next) {
      r = next;
      const s = now(), rake = r.person === "rake"; // nobody's: no plus, and no colour
      (rake ? ["Rake", "", "", num(r.net)] : [r.mine ? `${r.name} (you)` : r.left ? `${r.name} (left)` : r.name, num(r.bought_in), num(r.stack), signed(r.net)]).forEach((v, i) => text(i ? cells[i] : name, v));
      if (r.side) { text(side, `${num(r.side)} from bankroll`); joined.before(side); } else side.remove();
      if (r.beside) { text(beside, Object.entries(r.beside).map(([x, n]) => `${signed(n)} at ${BESIDE[x] || x}`).join(", ")); joined.before(beside); } else beside.remove();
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
      faces.hidden = !s.ofc_past?.length;
      if (s.ofc_past !== dealt) deals.replaceChildren(...[...dealt = s.ofc_past || []].reverse().map((r) => el("button", { type: "button", onclick: () => showDeal(r, s.you.id) }, el("b", {}, `${clock(r.at)}, point ${num(r.point)}`),
        el("span", {}, r.players.map((p) => `${p.name}\u00a0${signed(p.result.net) || "0"}${debt(p.result)}`).join(", ")))));
      keyed(asks, s.rebuys || [], (r) => r.person, () => rebuyRow(send, now));
      keyed(tops, s.bankrolls || [], (r) => r.person, () => bankrollRow(send, now));
      const has = Array.isArray(s.ledger);
      table.hidden = share.hidden = even.hidden = !has;
      if (s.you.watching && s.table.host !== s.you.id && !s.payments?.length) even.hidden = true; // only to look at
      none.hidden = has;
      const all = ledgerSum(s.ledger || []);
      text(onTable, `${num(all.table)} on the table`);
      [num(all.bought), num(all.stack), signed(all.net)].forEach((v, i) => text(sums[i], v));
      const own = s.you.can.includes("bankroll");
      keyed(body, byNet(s.ledger || []).flatMap((r) => own && r.person === s.you.id ? [r, { mine: true, person: "mine", says: limitWords(s), more: free(s) }] : [r]), (r) => r.person, row);
      past.hidden = !s.house_past?.length;
      if (s.house_past !== lines) rounds.replaceChildren(...[...lines = s.house_past || []].reverse().map((r) => el("p", {}, el("b", {}, `${gameName(r.game)}, ${clock(r.at)}`),
        el("span", {}, [`${r.bank} (bank)\u00a0${signed(r.won)}${debt(r)}`, ...r.players.filter((p) => p.bet).map((p) => `${p.name}\u00a0${signed(p.net)}${p.side ? ` (side\u00a0bets\u00a0${signed(p.side)})` : ""}${debt(p)}`)].join(", ")))));
      rebuy.hidden = !mayAdd(s) || (s.rebuys || []).some((r) => r.person === s.you.id);
    },
  };
}

/** One rebuy: approve or decline for the host, take it back for the one who asked. */
function rebuyRow(send, now) {
  let r;
  const said = el("p"), chips = el("input", { ...CHIPS, "aria-label": "Chips" });
  const yes = button("Approve", (e) => {
    const n = amount(chips.value);
    if (!(n > 0 && n <= MOST)) return toast(chipsSay());
    run(send("rebuy_answer", { person: r.person, ok: true, amount: n }), e.currentTarget, "", { forbidden: "A co-host can give what was asked for, or less.", own_limit: `That is past the limit ${r.name} set. Only they can change it.` });
  }, "btn white");
  const no = button("Decline", (e) => run(send("rebuy_answer", { person: r.person, ok: false }), e.currentTarget));
  const undo = button("Take it back", (e) => run(send("rebuy_cancel"), e.currentTarget), "btn wide");
  const pair = el("div", { class: "trio" }, chips, no, yes);
  return {
    node: el("div", { class: "card" }, said, pair, undo),
    set(next) {
      if (!r || r.amount !== next.amount) chips.value = num(next.amount);
      r = next;
      const s = now(), mine = r.person === s.you.id;
      text(said, r.approved ? `${mine ? "You get" : `${r.name} gets`} ${num(r.amount)} when the hand ends.` : `${mine ? "You asked" : `${r.name} asks`} for ${num(r.amount)}${rebuyMore(s, r)}.`);
      pair.hidden = !openRebuys(s).includes(r);
      undo.hidden = !mine;
    },
  };
}

/** Somebody wants to buy up to some amount without asking: yes or no for the host, take it back for the one who asked. */
function bankrollRow(send, now) {
  let r;
  const said = el("p"), reply = (ok) => (e) => run(send("bankroll_answer", { person: r.person, ok, limit: r.limit }), e.currentTarget);
  const pair = el("div", { class: "pair" }, button("Decline", reply(false)), button("Approve", reply(true), "btn white"));
  const undo = button("Take it back", (e) => run(send("bankroll", { limit: now().you.limit }), e.currentTarget), "btn wide");
  return {
    node: el("div", { class: "card" }, said, pair, undo),
    set(next) {
      r = next;
      const mine = r.person === now().you.id;
      text(said, mine ? `You asked ${hostName(now())} to let you rebuy without asking, up to ${num(r.limit)} in all.` : `${bankrollAsk(r)} Up to that in all they buy in again without asking.`);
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
  const moods = makePicker(send);
  let last = "";
  return {
    node: el("div", { class: "chatview" }, empty, lines, moods.node, form),
    focus: () => { if (matchMedia("(hover:hover)").matches) input.focus(); },
    update(s) {
      moods.show(s);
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

const BOMBS = {
  pay: "Everybody's die says how many big blinds they put in. Betting starts on the flop.",
  cards: "Dice bomb: Hold'em, the dice give the cards. Everybody puts in the same.",
  both: "Dice bomb: Hold'em, the dice give the cards, and how many big blinds you put in.",
};
/** How long ago somebody asked, once that is longer than one waits for an answer. */
export const askedAgo = (at, now) => { const m = Math.floor((now - at) / 60_000); return m < 2 ? "" : `Asked ${m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`} ago. `; };
/** The button for a bomb: no bomb, a bomb pot, and where the host has them on offer a dice bomb (bomb_dice in poker/table.py), one after the other. kind: false, true or "dice". each: chips. */
export const nextBomb = (t, kind) => (!kind ? true : kind !== "dice" && t.bomb_dice !== "off" && "dice");
export const bombName = (kind, each) => (kind === "dice" ? "Dice bomb" : `Bomb ${num(each)}`);
/** What it deals, for the line beside the button. Nothing without a bomb, or where there is one kind and the title says it. */
export const bombSays = (t, kind) => (kind === "dice" ? BOMBS[t.bomb_dice] : `Everybody puts this in, and betting starts on the flop.${kind && t.bomb_dice !== "off" ? " Press again for a dice bomb." : ""}`);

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
  const even = el("input", { type: "checkbox" }), evenField = el("label", { class: "check" }, even, "All games equally often");
  const drawn = (...kinds) => how === RANDOM && kinds.includes(draws.value);
  const legend = el("legend", {}, "Games"), note = el("small"), reused = el("small", { role: "status" });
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
  houseField.replaceChildren(house, "The button may be the bank for blackjack or baccarat, and sets the max bet");
  const chip = (input, label, title) => el("label", { title }, input, el("span", {}, label));
  // One box for a family of games, and one for each game in it.
  const whichOf = (e) => (e.what === "Cards" ? `Cards in ${e.name}` : `${e.name} ${e.what.toLowerCase()}`);
  const more = [], all = menuOf(boxes.map(([id]) => id)), tiles = {}, tile = (input, e) => el("label", { title: e.title, class: "tile" }, input, el("span", {}, el("b", {}, e.name))), boxOf = (id) => boxes.find(([x]) => x === id)[1];
  for (const e of all) {
    if (!e.sizes.length) { tiles[e.key] = tile(boxOf(e.games[0]), e); continue; }
    let was = []; // so that a second press brings back the same numbers
    const own = e.games.map(boxOf), any = el("input", { type: "checkbox", oninput: () => {
      if (any.checked) for (const b of was.length ? was : [boxOf(pressed(e))]) b.checked = true;
      else { was = own.filter((b) => b.checked); for (const b of own) b.checked = false; }
    } });
    const row = el("div", { class: "picks sizes", role: "group", "aria-label": whichOf(e) }, el("small", {}, whichOf(e)), e.sizes.map(([n, id]) => chip(boxOf(id), String(n), gameName(id))));
    tiles[e.key] = tile(any, e);
    more.push({ row, tidy() { any.checked = own.some((b) => b.checked); row.hidden = !any.checked; } });
  }
  const picks = el("div", { class: "gm-list picks" }, TYPES.map(([id, label]) => [id, label, all.filter((e) => e.type === id)]).filter(([,, L]) => L.length).map(([id, label, L]) => el("div", { class: "kind", role: "group", "aria-label": label }, el("h4", {}, label), el("div", { class: "tiles" }, L.map((e) => tiles[e.key])))));
  const turnsRow = el("div", { class: "seg", role: "group", "aria-label": "How often the button picks" }, turns.map((r, i) => chip(r, TURNS[i][1])));
  const form = {
    node: el("div", { class: "games" },
      el("fieldset", {}, legend, picks, more.map((m) => m.row), reused,
        button("Rules", () => showRules({ games: boxes.map(([id]) => id), banks: ["blackjack", "baccarat", "ofc"], bomb: true, straddle: true, table: { all: true } }), "link")),
      el("fieldset", {}, el("legend", {}, "Next game"), el("div", { class: "seg how" }, hows.map((r, i) => chip(r, HOW[i][1]))), turnsRow, drawField, evenField, note), bombField, doubleField, houseField),
    ready: 0, // how many would be dealt in now, from there too
    get games() { return boxes.filter(([, box]) => box.checked).map(([id]) => id); },
    set games(ids) { for (const [id, box] of boxes) box.checked = ids.includes(id); },
    get choice() { return on(hows) === "dealer" ? on(turns) : on(hows); },
    get house() { return dealersChoice(form) && house.checked; },
    get draw() { return draws.value; },
    get even() { return even.checked; },
    get bomb() { return drawn("game") ? wasBomb : bomb.value === "own" ? amount(own.value) / blind() : +bomb.value; },
    get double() { return twoBoards.checked && (how === RANDOM || !doubleField.hidden); },
    /** The size typed here, if it is. */
    get typed() { return bomb.value === "own" && !bombField.hidden ? own.value : ""; },
    set(games, choice, size = 0, double = false, bank = false, draw = "game", alike = false) {
      even.checked = alike;
      draws.value = draw;
      wasBomb = size;
      house.checked = bank;
      own.inputMode = keys();
      sizes();
      bomb.value = [0, 5, 10, 20].includes(size) ? String(size) : "own";
      if (bomb.value === "own") own.value = num(Math.round(size * blind()));
      twoBoards.checked = double;
      form.games = games;
      how = dealersChoice({ choice }) ? "dealer" : choice;
      delete kept.true;
      delete kept.false;
      for (const r of hows) r.checked = r.value === how;
      for (const r of turns) r.checked = r.value === (how === "dealer" ? choice : "hand");
      form.tidy();
    },
    /** Only double board bombs, and no game for them: said at once where that is set, and again on saving. */
    get boardless() { return drawn("double_bombs") && !form.games.some(twice) ? "None of these games can have two boards." : ""; },
    /** What is wrong with it, or nothing. */
    get wrong() { return !form.games.length ? "Pick at least one game." : form.boardless ? form.boardless : !bombField.hidden && !(form.bomb >= 0 && form.bomb <= 200 && (bomb.value !== "own" || amount(own.value))) ? `Type how many chips a bomb pot costs each, up to ${num(200 * blind())}.`
      : dealersChoice(form) && form.games.length < 2 && !form.bomb && !form.double && !form.house ? "Dealer's choice needs 2 games, bomb pots, double boards or a bank." : ""; },
    tidy() {
      const { choice } = form, dealer = dealersChoice(form), hands = whole(every?.value ?? "1");
      for (const m of more) m.tidy();
      text(legend, dealer ? "Games to pick from" : "Games");
      turnsRow.hidden = !dealer;
      text(note, form.boardless || { off: "", random: `A random game ${hands > 1 ? `every ${hands} hands` : "every hand"}, never the same twice in a row.${even.checked ? "" : " Those you play most come most."}${{
        game: "", all: " About 1 in 5 is a bomb pot, 1 in 4 has two boards.", bombs: " Always a bomb pot.", double_bombs: " Always a bomb pot with two boards, so only games that can have two." }[draws.value]}`, hand: "", orbit: "The button picks a game. It stays until the button has gone once around." }[choice]);
      note.hidden = !note.textContent;
      drawField.hidden = evenField.hidden = how !== RANDOM;
      bombField.hidden = choice === "off" || drawn("game");
      if (how === RANDOM && !bombField.hidden && bomb.value === "0") bomb.value = "5";
      houseField.hidden = !dealer;
      text(bombField.lastChild, `${dealer ? "The button may ask for one. " : ""}Everybody puts this in, and betting starts on the flop.`);
      const can = form.games.filter(twice).length;
      doubleField.hidden = !can || how === RANDOM;
      boardsText.data = dealer ? "Allow a double board: two boards, half the pot on each" : `Double board: two boards, half the pot on each${can < form.games.length ? `. Not in ${listed(form.games.filter((g) => !twice(g)).map((g) => shortName(g)))}` : ""}`;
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


/** The question before a side game starts, with all it can cost: a notice has no room for that. */
export function askSide(send, now, terms) {
  const s = now(), x = s.sides.asked.find((g) => g.terms === terms), mine = s.you.sides.find((g) => g.terms === terms), reply = (ok) => send("side_answer", { terms, ok });
  if (x && mine) ask({ title: `${SIDE[x.game]}: are you in?`, body: sideText(s, x, mine) + (x.later ? " It starts after this round, once everybody is in." : s.sides.on.includes(x.game) ? " You get cards again once you have said." : " It starts once everybody is in."), ok: "In", onOk: () => reply(true), no: ["Not in", () => reply(false)] });
}
const sideText = (s, x, mine) => sideWords(x, { players: s.people.filter((p) => !p.left && !p.sitting_out && p.stack).length, over: mine.over, limit: s.you.limit }).slice(SIDE[x.game].length + 2).replace(/^./, (c) => c.toUpperCase());

/** In a side game or not. It can be changed here at any time, and counts from the next round. `open`: the host's way to its setting. */
export function sideRow(send, now, terms, open) {
  const about = el("small"), radios = [[true, "In"], [false, "Not in"]].map(([ok, label]) => [el("input", { type: "radio", name: `side-${terms}`, onchange: async () => { await run(send("side_answer", { terms, ok })); set(now().you.sides.find((x) => x.terms === terms) || {}); } }), ok, label]);
  const name = document.createTextNode(""), seg = el("div", { class: "seg", role: "group" }, radios.map(([r, , label]) => el("label", {}, r, el("span", {}, label)))), set = (mine) => {
    const s = now(), x = s.sides.asked.find((g) => g.terms === terms); if (!x) return;
    for (const [r, ok] of radios) r.checked = mine.answer === ok;
    const on = s.sides.on.includes(x.game) && !x.later, round = ["squid", "stand"].includes(x.game);
    name.data = SIDE[x.game]; seg.setAttribute("aria-label", SIDE[x.game]);
    text(about, `${sideText(s, x, mine)} ${
      x.later ? "It starts after this round, once everybody is in." : !on ? "It starts once everybody is in." : mine.answer === false ? `It stops for everybody after this ${round ? "round" : "hand"}.` : ""}`.trim());
  };
  return { node: el("div", { class: "extra" }, open ? el("button", { type: "button", class: "set go about", onclick: open }, el("b", {}, name, about)) : el("div", { class: "set about" }, el("b", {}, name, about)), seg), set };
}

/** A one-time link and its QR code. The secret lives in this closure and the picture, nowhere else. */
export async function askMove(send, now) {
  const reply = await run(send("move", { prefs: pack() }));
  if (!reply) return;
  const url = `${location.origin}${location.pathname}#move=${reply.secret}`;
  const left = el("p", { class: "note" }), link = button("Copy link", () => copy(url, "Link copied. Open it on the other device."), "btn white wide");
  const again = button("Make a new one", () => { d.close(); askMove(send, now); }, "btn white wide");
  const code = qr(url);
  const d = dialog("Move to another device", el("p", {}, `Scan this with the other device, or open the link there. This device is signed out.`),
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
    node: el("div", {}, list, el("h3", {}, "Deck check"), seals,
      el("p", { class: "note" }, "This proves that the deck was not changed after the deal. It does not prove that the server did not look.")),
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
  menu: "M4 6h16M4 12h16M4 18h16",
  phone: "M9 2h6a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3V5a3 3 0 0 1 3-3zM11 18h2",
  person: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-5 3.500-7 8-7s8 2 8 7",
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
