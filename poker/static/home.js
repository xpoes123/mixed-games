// The start page: every game is a table. The one that is played, tonight's with the chip that starts it, and a line for each of the others.
import { askAlone } from "./facedoor.js";
import { endButton, isOff } from "./endlist.js";
import { limitsForm } from "./buyin.js";
import { forget, dropNew, keepNew, known, lastName, lastNew, recall, shut } from "./mine.js";
import { amount, hasCents, num, setCents, signed } from "./money.js";
import { countHands, openHands } from "./myhands.js";
import { createTable, status } from "./net.js";
import { dayOf, ownNet } from "./over.js";
import { MOST, NAME, blindsRow, dealersChoice, el, gamesForm, nameGames, shortName, text, toast, why } from "./panel.js";
import { presetPick } from "./presets.js";
import { askBots } from "./withbots.js";

const $ = (id) => document.getElementById(id);
const page = $("s-create"), form = $("create"), lay = $("lay"), f = form.elements;
const NIGHT = `${new Date().toLocaleDateString("en-US", { weekday: "long" })} night`, NIGHTLY = /^\w+day night$/;

// ---------- tonight's table: what Start begins, and the form with all of it ----------

let kept = lastNew(), ownStack = false; // ownStack: the buy-in was typed. Until then it is 100 big blinds
const games = gamesForm("new-", f.big), kinds = presetPick(games, () => preview()), limits = limitsForm(() => amount(f.big.value) || 0), blinds = blindsRow(f.small, f.big);
const other = el("button", { type: "button", onclick: () => { own(true); preview(); f.small.focus(); f.small.select(); } }, "Other");
const own = (on) => { $("own-blinds").hidden = !on; };
const AMOUNTS = ["side_amount", "ofc_point", "red_black_amount", "bounty_card", "hot_streak", "rake_cap"]; // of last time, and not in this form

/** A point in any amount makes it a table with cents, and so does one of last time. From here on this page reads and writes all of them so. */
function unit() {
  const on = !!kept?.cents || [ownStack ? f.stack.value : "", f.small.value, f.big.value, limits.inputs[0].value, limits.inputs[1].value, games.typed].some(hasCents);
  setCents(on);
  return on;
}
/** What is on the felt and in the form, after anything changed. */
function preview() {
  unit();
  limits.tidy();
  games.tidy();
  kinds.tidy();
  blinds.tidy();
  const usual = [...blinds.node.querySelectorAll("[aria-pressed]")].some((b) => b !== other && b.ariaPressed === "true"), start = num(100 * amount(f.big.value) || 0);
  if (!usual) own(true);
  other.ariaPressed = String(!$("own-blinds").hidden);
  if (!$("own-blinds").hidden) for (const b of blinds.node.querySelectorAll("[aria-pressed]")) if (b !== other) b.ariaPressed = "false";
  if (!ownStack && start !== "0") f.stack.value = start;
  const list = kinds.settings.games, what = kinds.called?.replace(/( games)?, home/, " home") || (dealersChoice(games) ? "Dealer's choice" : games.choice === "random" && list.length > 1 ? "Random games" : list.length === 1 ? shortName(list[0]) : `${list.length} games`);
  const title = f.title.value.trim() || "New table";
  text($("tonight").querySelector("h1"), title);
  $("tonight").classList.toggle("long", title.length > 16);
  text($("open"), `${what} ${f.small.value}/${f.big.value}`);
  $("open").setAttribute("aria-label", `${$("open").textContent}. Change the settings`);
  $("start").setAttribute("aria-label", `Start ${title}`);
}
/** What was kept does not work here: the usual ones after all. */
function again() {
  dropNew();
  kept = null;
  kinds.reset();
}
/** The settings of last time, or the usual ones. */
function fill() {
  if (kept) nameGames({ table: { names: kept.names } });
  try { if (kept) kinds.load({ ...kept, bomb: kept.bomb || 0 }); } catch { again(); } // a value from another version of this page
  const t = kept;
  f.name.value = lastName();
  f.title.value = t?.title && !NIGHTLY.test(t.title) ? t.title : NIGHT;
  if (!t) return;
  setCents(t.cents);
  [f.small.value, f.big.value] = [num(t.stakes.small_blind), num(t.stakes.big_blind)];
  limits.set({ buy_min: t.buy_min, buy_max: t.buy_max, match: t.match ?? true });
  if (t.stack && t.stack !== 100 * t.stakes.big_blind) { ownStack = true; f.stack.value = num(t.stack); }
}

/** What is sent, or the words for what is wrong with it. */
function collect() {
  const cents = unit(), stack = amount(f.stack.value), small = amount(f.small.value), big = amount(f.big.value), pin = f.pin.value;
  if (!(stack > 0 && stack <= MOST)) return `Type the buy-in, up to ${num(MOST)}.`;
  if (cents && Number.isNaN(small + big)) return "Type the blinds like 0.10 and 0.20.";
  if (big > MOST) return "That big blind is too big.";
  if (!(small > 0 && big >= small)) return "The small blind cannot be bigger than the big blind.";
  if (kinds.wrong) return kinds.wrong;
  if (limits.wrong) return limits.wrong;
  if (stack < limits.value.buy_min || limits.value.buy_max && stack > limits.value.buy_max) return "The buy-in is outside the limits you set.";
  const { title, stack: _, cents: was, ...rest } = kinds.settings, chance = games.choice === "random";
  if (cents && was === false) for (const k of AMOUNTS) if (rest[k]) rest[k] = Math.min(MOST, rest[k] * 100);
  return { roll: "off", ...rest, ...limits.value, ...(chance && { rotate_every: rest.choice === "random" && rest.rotate_every || 1, draw: games.draw, even: games.even }),
    title: f.title.value.trim(), name: f.name.value.trim(), stack, ...(pin && { pin }), stakes: { small_blind: small, big_blind: big }, ...(cents && { cents }) };
}
function open(wrong = "") {
  form.querySelector(".error").textContent = wrong;
  if (!lay.open) { lay.showModal(); lay.focus(); } // not its first field: on a phone the keys would cover the half of it
  lay.scrollTop = 0;
}
/** From the chip or from the form. What is wrong is said in the form, where it can be changed. */
async function start(btn) {
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    await kinds.ready;
    const body = collect();
    if (typeof body === "string") return open(body);
    const { code } = await createTable(body);
    keepNew(body, body.stack);
    kinds.remember();
    location.href = `/t/${code}`;
  } catch (e) {
    if (e.message !== "invalid") return lay.open ? void (form.querySelector(".error").textContent = why(e)) : toast(why(e));
    if (!kept) return open(NAME); // the rest was checked before it was sent
    again();
    preview();
    open("Something from last time does not work any more. Look at the settings and your name, and press Start.");
  } finally {
    btn.disabled = false;
  }
}

function mountNew() {
  $("create-kind").replaceWith(kinds.choices);
  $("create-blinds").replaceWith(blinds.node);
  $("create-more").replaceWith(el("div", { class: "kinds" }, kinds.lines, kinds.more));
  blinds.node.querySelector(".blinds").append(other);
  games.node.append(el("fieldset", { class: "limits" }, el("legend", {}, "Buy-in limits"), limits.nodes));
  blinds.node.addEventListener("click", (e) => { if (e.target !== other && e.target.closest("button")) { own(false); preview(); } });
  fill();
  $("start").append(chip("Start"));
  const who = $("tonight").elements.name;
  who.parentNode.hidden = !!f.name.value;
  page.classList.toggle("first", !f.name.value);
  who.oninput = () => { f.name.value = who.value; };
  f.name.addEventListener("input", () => { who.value = f.name.value; });
  if (!who.parentNode.hidden) who.required = true; else who.disabled = true;
  f.stack.addEventListener("input", () => { ownStack = true; });
  form.oninput = () => { form.querySelector(".error").textContent = ""; preview(); };
  form.onsubmit = (e) => { e.preventDefault(); start(form.querySelector(".btn.red")); };
  $("tonight").onsubmit = (e) => { e.preventDefault(); start($("start")); };
  $("open").onclick = () => open();
  $("tonight").onclick = (e) => { if (!e.target.closest("button, input")) open(); };
  $("lay-no").onclick = () => lay.close();
  $("bots").onclick = () => askBots(f.name.value.trim());
  $("ofc").onclick = () => { askAlone(createTable, f.name.value.trim()); document.querySelector("dialog[open]").addEventListener("close", preview, { once: true }); };
  preview();
}

const SVG = "http://www.w3.org/2000/svg", SPADE = "M12 2C9 7 3 10 3 15a4.6 4.6 0 0 0 8 3c0 2-1 3.4-2.4 4h6.8C14 21.4 13 20 13 18a4.6 4.6 0 0 0 8-3c0-5-6-8-9-13z";
/** The table's own chip (table.js, chipTop), with a word where the spade in the middle is. */
function chip(word) {
  const s = (tag, more, ...kids) => { const n = document.createElementNS(SVG, tag); for (const k in more) n.setAttribute(k, more[k]); n.append(...kids); return n; };
  const at = (q, a) => `${(50 * q * Math.sin(a * Math.PI / 180)).toFixed(2)} ${(-50 * q * Math.cos(a * Math.PI / 180)).toFixed(2)}`, disc = (r, fill, more) => s("circle", { r, fill, ...more }), turns = [0, 90, 180, 270];
  return s("svg", { viewBox: "-53 -51 106 108", "aria-hidden": "true" }, disc(50, "#0006", { cx: 1, cy: 6 }), disc(50, "#6f0d13", { cy: 3.5 }), disc(50, "#d8262c"),
    ...turns.map((q) => s("path", { d: `M${at(.6, q + 12)}L${at(1, q + 65)}A50 50 0 0 1 ${at(1, q + 94)}Q${at(.74, q + 78)} ${at(.6, q + 56)}Z`, fill: "#98131b" })), disc(34, "#98131b"), disc(31, "#17171a"),
    ...turns.map((q) => s("path", { d: SPADE, fill: "#fff", transform: `rotate(${q + 34}) translate(0 -42) scale(.6) translate(-12 -12)` })),
    s("text", { y: 6.4, "text-anchor": "middle", fill: "#fff", "font-size": 19.5, "font-weight": 700 }, word), disc(49.2, "none", { stroke: "#fff", "stroke-opacity": .16, "stroke-width": 1.5 }));
}

// ---------- the tables this browser knows ----------

/** The last table that is closed, for 30 days, if this browser still has hands of it. One line and no more: the older ones open from their links. */
async function lastClosed() {
  for (const at of known()) {
    const { shut: when, title } = recall(at);
    if (!when) continue;
    const words = Date.now() - when < 30 * 86_400_000 && await countHands(at);
    if (words && isOff(at, when)) return null; // and not the one before it in its place
    if (words) return { at, title, words, off: when };
    forget(at);
  }
  return null;
}

/** "PLO 5/10", in the table's own unit. */
function played({ game, called, blinds: [small, big], cents }) {
  if (called) nameGames({ table: { names: { [game]: called } } });
  return game === "openface" ? "Open-face" : `${{ dealer: "Dealer's choice", random: "Random games" }[game] || shortName(game)} ${num(small, cents)}/${num(big, cents)}`;
}
const there = (n) => (n ? `${n} ${n === 1 ? "person" : "people"} there` : "nobody there");
const today = (at) => new Date(at).toDateString() === new Date().toDateString();
const PLACES = [[], ["t3"], ["t2", "t4"], ["left", "t3", "right"], ["left", "t2", "t4", "right"], ["left", "t1", "t3", "t5", "right"], ["left", "t1", "t3", "t5", "right"]];

/** The table that is played, as a felt with everybody's name where they sit from here. */
function felt(t) {
  const { names } = t.felt, go = t.status === "member" ? "Back to your seat" : "Watch", what = played(t.felt), at = PLACES[Math.min(names.length, 6)];
  return [el("a", { href: `/t/${t.at}`, "aria-label": `${go}${t.status === "member" ? " at" : ""} ${t.title}. ${ending[t.at] || what}. ${names.length ? `With ${names.join(", ")}` : ""}` }, el("span", { class: "felt" }),
    el("span", { class: "in" }, el("b", { class: "t" }, t.title), el("span", { class: "s" }, ending[t.at] || what)),
    names.slice(0, at.length).map((n, i) => el("span", { class: `pl ${at[i]}` }, i === at.length - 1 && names.length > at.length ? `+${names.length - i}` : n)), el("span", { class: "pl me" }, go)), endButton(t, afterEnd, preview)];
}
/** One line for every other table. */
function line(t) {
  const x = t.felt, { done } = t;
  const words = t.words ? `Closed, ${t.words.replace("Your ", "")}` : done ? `Ended ${dayOf(done.at)}` : ending[t.at] || (!x.begun ? `Not started, ${there(x.here)}` : `${today(x.used) ? "" : `${dayOf(x.used)}, `}${there(x.here)}`.replace(/^./, (c) => c.toUpperCase()));
  const kids = [el("b", {}, t.title), el("small", {}, words)], net = done?.ledger && ownNet(done);
  return el("div", { class: "row" }, t.words ? el("button", { type: "button", class: "go", onclick: () => openHands(t.at, draw) }, kids) : el("a", { class: "go", href: `/t/${t.at}` }, kids),
    done?.ledger && el("span", { class: "net", "aria-label": `Your result: ${signed(net, !!done.cents)}` }, signed(net, !!done.cents)), endButton(t, afterEnd, preview));
}

const ending = {}; // table -> what it says while its last hand, or this person's, is still played
let look = 0, turn = 0;
/** The server is asked, so nothing old is offered. */
async function draw() {
  clearTimeout(look);
  const mine = ++turn;
  const rows = await Promise.all(known().filter((at) => !recall(at).shut).map(async (at) => {
    try { return { at, ...await status(at) }; } catch (e) { if (e.message === "not_found") shut(at); return {}; }
  }));
  const last = await lastClosed();
  if (mine !== turn) return; // asked again meanwhile
  const open = rows.filter((t) => t.felt).sort((a, b) => !!b.felt.here - !!a.felt.here || b.felt.begun - a.felt.begun || b.felt.used - a.felt.used);
  for (const at in ending) if (!open.some((t) => t.at === at)) delete ending[at];
  const run = open.find((t) => t.felt.here || t.felt.begun);
  $("run").replaceChildren(...(run ? felt(run) : []));
  $("run").hidden = !run;
  $("run").classList.toggle("long", run?.title.length > 18);
  page.classList.toggle("one", !run);
  $("mine").replaceChildren(...open.filter((t) => t !== run).map(line),
    ...rows.filter((t) => t.done && (t.done.ledger || t.hosting) && !isOff(t.at, t.done.at)).sort((a, b) => b.done.at - a.done.at).map((t) => line({ ...t, off: t.done.at, results: true })), ...(last ? [line(last)] : []));
  $("mine").hidden = !$("mine").children.length;
  if (open.some((t) => t.title === f.title.value) && f.title.value !== NIGHT && f.title.value === kept?.title) { f.title.value = NIGHT; preview(); } // two of the same name would be a riddle
  page.classList.remove("wait");
  if (Object.keys(ending).length) look = setTimeout(draw, 4000);
}
/** Something was ended, left or taken off. Whoever uses keys goes on at the one that is there now. */
async function afterEnd(t, words) {
  const all = () => [...page.querySelectorAll(".end")], at = all().findIndex((b) => b.getAttribute("aria-label").endsWith(t.title)), d = document.querySelector("dialog[open]");
  if (words) ending[t.at] = words; else delete ending[t.at];
  await draw();
  const next = () => (all().slice(0, at + 1).at(-1) || $("start")).focus({ preventScroll: true });
  d ? d.addEventListener("close", next, { once: true }) : next();
}

export function mountHome() {
  mountNew();
  page.classList.add("one");
  if (known().some((at) => !recall(at).shut)) { page.classList.add("wait"); setTimeout(() => page.classList.remove("wait"), 1500); } // or Start would move away under the finger
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !document.querySelector("dialog[open]")) draw(); });
  return draw();
}
