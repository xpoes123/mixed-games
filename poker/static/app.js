// Which screen to show, the socket, the top bar, the notices above the table, and the shell's keys.
import { crapsNews } from "./crapsdoor.js";
import { connect, createTable, post, status } from "./net.js";
import { mountChoose } from "./choose.js";
import { tellStars } from "./likes.js";
import { entries } from "./families.js";
import { cfg } from "./looks.js";
import { mountTalk } from "./talk.js";
import { mountThrows } from "./throw.js";
import { mountEmotes } from "./emotes.js";
import * as cool from "./cool.js";
import { isHidden } from "./hide.js";
import { askPicture, mountPictures } from "./picture.js";
import { dealtIn, midway, wantsBet } from "./house.js";
import { rulesOf, showRules } from "./rules.js";
import { inShort, lastRound, lastWords, mountFirst, timeUp } from "./evening.js";
import { dayOf, isOver, overPage, ownNet } from "./over.js";
import { mountNews } from "./news.js";
import { askAlone, askMatch, matchNews, matchNotices, pageOf, termWords } from "./facedoor.js";
import { AUTO, amount, hasCents, num, setCents, signed, SIDE } from "./money.js";
import { makeClock, makeSync } from "./sync.js";
import { snd } from "./sound.js";
import { presetPick } from "./presets.js";
import { forget, keep, known, lastName, recall, shut } from "./mine.js";
import { countHands, hideHands, offerHands, openHands } from "./myhands.js";
import { endButton, isOff } from "./endlist.js";
import { askBots } from "./withbots.js";
import { askAdd, boughtWords, limitsForm, mayAdd, usualRebuy } from "./buyin.js";
import { notifyTurn, turnSeen, unpack } from "./prefs.js";
import { newsWords, paidLine } from "./extras.js";
import * as ux from "./ux.js";
import { askedAgo, askEnd, askFlip, sideRows, askBankroll, askToo, askGiveSeat, askLeave, nowWatching, askMove, askPick, bankrollAsk, canPick, comesDouble, copyLink, nth, dealersChoice, dialog, el, gameName, gamesForm, blindsRow, hush, icon, mountPanel, MOST, NAME, openBankrolls, openRebuys, run, toast, undrawn,
  askSide, beyond, rebuyBelow, nameGames, rebuyMore, shortName, leftToBuy, why } from "./panel.js";

const $ = (id) => document.getElementById(id);
const code = location.pathname.startsWith("/t/") ? location.pathname.slice(3) : null;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const broke = (where, e) => { console.error(`${where} failed: ${e?.name}`); ux.bad(e); }; // never the message or the state: they can hold cards

let info = { title: "", host: "" }; // what a person without a seat may know
let room = null, poll = 0;

// Everything grows or shrinks together. The table was drawn for 1280 by 760, and for phones 650 high. A phone on its side gets the wide table, smaller.
function fit() {
  const zoomed = (visualViewport?.scale || 1) > 1.02;
  document.documentElement.classList.toggle("zoomed", zoomed);
  if (zoomed) return; // some phones report a smaller window then, so keep the sizes
  const w = innerWidth, h = innerHeight;
  const z = w >= 900 && h >= 600 ? Math.max(Math.min(1, h / 720), Math.min(2.6, w / 1280, h / 760)) : Math.min(1, h / (w > h * 1.2 ? 720 : 650));
  document.documentElement.classList.toggle("wide", w / z >= 900);
  document.documentElement.style.setProperty("--zoom", z);
}
fit();
addEventListener("resize", fit);
visualViewport?.addEventListener("resize", fit); // a pinch

// ---------- screens before and after the table ----------

function screen(name) {
  clearTimeout(poll);
  hideHands();
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  hush();
  $("room").hidden = true;
  $("gate").hidden = false;
  $("offline").hidden = true;
  for (const id of ["create", "door", "ask", "pin", "over", "say"]) $(`s-${id}`).hidden = id !== name;
  document.title = info.title || "Poker";
  $("door-title").textContent = info.title;
  $("door-host").textContent = `${info.host} is hosting and lets you in.`;
  $("to-watch").hidden = !info.watch;
  $("pin-note").textContent = `Without it ${info.host} is asked.`;
  $("no-pin").hidden = true;
  $("no-pin").textContent = `Ask ${info.host} instead`;
  if (code && ["ask", "pin"].includes(name)) $(name).elements.name.value ||= recall(code).name || lastName();
  if (name === "ask") sameStack();
  if (code && ["door", "say", "over"].includes(name)) offerHands($(`s-${name}`), code);
  preview();
  const first = $(`s-${name}`).querySelector("input");
  if (first && matchMedia("(hover:hover)").matches) first.focus();
}

function tell(title, words, ...buttons) {
  const same = !$("s-say").hidden && !$("gate").hidden && $("say-title").textContent === title;
  $("say-title").textContent = title;
  $("say-text").textContent = words;
  $("say-more").replaceChildren();
  $("say-do").replaceChildren(...buttons.map(([label, onclick, cls], i) => el("button", { type: "button", class: cls || (i ? "btn wide" : "btn white wide"), onclick }, label)));
  if (!same) { screen("say"); $("say-title").focus(); }
}
/** A page that goes on by itself or is gone in a moment: nobody is offered something to read there. */
const passing = (...page) => { tell(...page); hideHands(); };
const NEW = ["New table", () => { location.href = "/"; }];
let toWatch = false; // what the form asks for: a seat, or only to watch
function askFor(watch = false) { toWatch = watch; screen("ask"); }
const againSeat = () => [info.seat === "line" ? "Join the wait list" : "Take your seat again", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try { await post(code, "seat", info.sides ? { sides: info.sides.games.map((x) => x.terms) } : {}); } catch (x) { toast(why(x)); }
  btn.disabled = false;
  refresh();
}];
const ASK = ["Ask for a seat", () => refresh(true)]; // what they come back with may have changed since
const BACK = ["Get your seat back", () => screen("pin")];

/** Said no, or removed, and how long until they may ask again. Then the button asks the server whether it is time. */
function refused({ refused: { why, left } = {} }, more = "") {
  const until = Date.now() + (left || 0) * 1000;
  tell(why === "removed" ? "You were removed" : "The host said no", more, ["Ask again", async () => { btn.disabled = true; await refresh(true); btn.disabled = false; }], NEW);
  const btn = $("say-do").firstChild;
  const tick = () => {
    const s = Math.ceil((until - Date.now()) / 1000);
    btn.disabled = s > 0;
    $("say-text").textContent = `You can ask again ${s > 0 ? `in ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "now"}.${more}`;
    if (s > 0) poll = setTimeout(tick, 1000);
  };
  tick();
}
/** What the host was asked. The same for every name: whether somebody here has it is not for this page to know. */
function waiting() {
  const { asked, name } = recall(code), { host } = info;
  const what = asked && name && { seat: `${name} wants a seat`, watch: `${name} wants to watch`, back: `${name} wants their seat back` }[asked];
  const more = [info.back && asked !== "watch" && comesWith(), asked === "back" && "The old device can say no for 30 seconds. You sit down between hands."].filter(Boolean).join(" ");
  passing(`Asking ${host}`, `${what ? `${host} sees that ${what}.` : `${host} has been told.`} Keep this page open.`);
  $("say-more").replaceChildren(...[more && el("p", {}, more), ...(["watch", "back"].includes(asked) ? [] : seatSides())].filter(Boolean));
}

let wasInLine = false, keptFor = 0; // on the wait list without watching. keptFor: milliseconds left at the last look
function inLine({ place, left }) {
  const title = left ? "Your seat is ready" : `${nth(place)} in line`;
  const words = left ? `It is kept for ${Math.ceil(left / 1000)} more seconds.` : `You are asked when a seat is free. Keep this page open.`;
  const say = (what) => async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    if (what === "off") wasInLine = false; // they know
    try { await post(code, "wait", { do: what }); } catch (x) { toast(why(x)); }
    btn.disabled = false;
    if (what === "pass") toast("You keep your place in line.");
    refresh();
  };
  if ($("say-title").textContent === title && !$("s-say").hidden) $("say-text").textContent = words; // the buttons stay under the finger
  else passing(title, words, ...(left ? [["Sit down", say("sit")], ["Pass", say("pass")]] : [["Get off the list", say("off"), "btn wide"]]));
  if (left > keptFor) { snd.turn(); notifyTurn("Your seat is ready"); } // asked just now, or once more
  keptFor = left || 0;
}

const comesWith = () => { setCents(info.back.cents); return info.back.stack ? `You come back with ${num(info.back.stack)}.` : "You come back with what is left when the hand ends."; };
/** The side games that somebody is in with a seat. */
const and = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} and ${l.at(-1)}` : l[0] || "");
const seatSides = () => (info.sides ? [el("p", { class: "note" }, "With a seat you are in:"), sideRows(info.sides.games, info.sides.cents)] : []);
/** Who left with chips is not asked how many they want. */
function sameStack() {
  const field = $("ask").elements.stack.closest(".field"), line = $("ask-back");
  field.hidden = !!info.back || !!info.only;
  line.hidden = !info.back;
  if (info.back) { $("ask").elements.stack.value = ""; line.textContent = comesWith(); }
  $("ask-sides").replaceChildren(...(info.only ? [`Open-face, ${termWords(info.only)}. You see the terms again before you play.`] : seatSides()));
  $("ask-sides").hidden = toWatch || !info.sides && !info.only;
}

/** Asks the server who we are here, and shows that. `again`: they pressed "Ask again". */
async function refresh(again) {
  clearTimeout(poll);
  let s;
  try {
    s = await status(code);
  } catch (e) {
    if (e.message === "not_found") shut(code);
    if (e.message === "not_found" && recall(code).shut) info = { ...info, title: recall(code).title };
    if (e.message === "not_found" && recall(code).shut) return tell("The table is closed", "This link does not open it any more.", NEW);
    if (e.message === "not_found") return tell("This link does not work", "The table is closed or the link is not complete.", NEW);
    if ($("gate").hidden || !$("s-say").hidden || !info.title) passing("No connection", "Trying again.");
    poll = setTimeout(refresh, 3000 + Math.random() * 1000);
    return;
  }
  info = s;
  if (s.only && !s.done && ["member", "watching"].includes(s.status)) return void location.replace(pageOf()); // a table with nothing but a match of open-face
  if (s.status === "member" || s.status === "watching" && !s.done?.ledger) return enter();
  if (s.done?.ledger) return results();
  if (s.done) return tell("The game is over", `${s.host} ended it. Only those who played can see the results.`, ...(s.done.next ? [NEXT] : []), NEW);
  const was = recall(code);
  const left = wasInLine && !s.wait && s.status === "none";
  wasInLine = !!s.wait;
  if (left) return tell("You are off the wait list", "You did not answer when a seat was free, or you were taken off in another tab.", ["Ask again", () => askFor()], NEW);
  if (s.status === "pending") {
    s.wait ? inLine(s.wait) : waiting();
    document.title = `${s.wait?.left ? "Your seat" : "Waiting"}: ${s.title}`;
    poll = setTimeout(refresh, 2000 + Math.random() * 1000);
  } else if (s.status === "declined") {
    if (was.asked) keep(code, { asked: null });
    refused(s);
  } else if (again === true) askFor();
  else if (was.left || s.seat) leftPage(was);
  else screen("door");
}

/** For somebody who left before the end. */
function results() {
  const { done } = info;
  setCents(done.cents);
  screen("over");
  $("s-over").replaceChildren(...overPage({ ...done, title: info.title, actions: [...(done.next ? [[...NEXT, "white"]] : []), NEW] }));
}
/** The way to the table that came after comes from the server, and only to who was here. */
async function toNext() {
  let next;
  try { next = (await status(code)).done?.next; } catch (e) { return void toast(why(e)); }
  if (next) location.href = `/t/${next}`; else toast("That table is closed.");
}
const NEXT = ["Go to the new table", toNext];

const leftPage = ({ left, name }) => { tell(name ? `Welcome back, ${name}` : "Welcome back", [info.back && comesWith(), !info.seat && left, info.seat === "line" && "No seat is free. On the list you are asked when one is."].filter(Boolean).join(" "), info.seat ? againSeat() : ASK, ...(info.watch ? [["Watch", () => askFor(true)]] : []), NEW);
  if (info.seat && info.sides) $("say-more").replaceChildren(...seatSides());
};

const HOSTS = ["Go back", () => refresh()]; // no asking: the server knows this browser
function ended(why) {
  const { state } = room, leaving = room.leaving || state?.you.going === "leave", hosts = state?.table.host === state?.you.id, watched = state?.you.watching, me = state?.people.find((p) => p.id === state.you.id);
  const row = state?.ledger?.find((r) => r.person === state.you.id);
  closeRoom();
  if (state?.table.practice && (leaving || why.why === "gone")) return leaving ? void (location.href = "/") : tell("The practice table is closed", "You left it a while ago, or opened another one.", NEW);
  if (why.title) info = why;
  if (why.why === "gone") shut(code);
  else if (why.why !== "tabs") keep(code, { seated: false });
  if (why.why === "tabs") return passing("Open in too many tabs", "More than 4 were open, so this one was closed.", ["Use this tab", enter]);
  if (leaving && hosts && watched) return tell("You left the table", "You are still the host.", HOSTS, NEW);
  if (leaving && watched) return tell("You stopped watching", "To come back, ask the host again.", ASK, NEW);
  if (leaving) {
    const round = state && midway(state) && state.house?.players.find((p) => p.person === state.you.id && p.said !== null && p.bet);
    const mine = state?.hand && !state.hand.done && state.hand.players.find((p) => p.person === state.you.id);
    const left = mine ? me?.stack : row?.stack ?? me?.stack, net = row && left - row.bought_in; // chips bet in this hand are gone
    const words = !me ? "" : round ? "Your chips in this round still count. The ledger shows your result when it ends." : mine?.all_in ? "You were all in. The ledger shows your result when the hand ends."
      : `You left with ${num(left)} chips${left > 0 && why.why !== "gone" ? ", and come back with them" : ""}.${row ? ` Net ${signed(net)}.` : ""}`;
    if (why.why === "gone") return tell("You left the table", words, NEW);
    const line = row ? "Your line in the ledger goes on if you come back in this browser." : "";
    keep(code, { left: line || "You left the table." });
    const asked = state?.sides?.asked || []; // the server says no if it cannot be, and then the first page asks
    if (me) info = { ...info, seat: state.waitlist?.length ? "line" : "free", sides: asked.length ? { cents: state.table.cents, games: asked } : undefined };
    return tell("You left the table", `${words} ${line}${hosts && why.why === "left" ? " You are still the host." : ""}`.trim(), hosts && why.why === "left" ? HOSTS : me ? againSeat() : ASK, NEW);
  }
  if (why.why === "gone") return tell("The table is closed", "The host closed it, everyone has left, or nobody played for 2 days.", NEW);
  if (why.status === "declined") return refused(why, row ? " Your line in the ledger is kept." : "");
  if (why.status === "pending") return refresh();
  if (watched) return tell("You are not watching any more", "The host ended watching, or you went on in another browser.", ASK);
  tell("Signed out here", "Your seat is open on another device, or you left from another tab.", BACK, ASK);
}

// ---------- forms ----------

const SEATED = "This browser already has a seat here.";

function submit(id, work) {
  const form = $(id), error = form.querySelector(".error"), btn = form.querySelector(".btn.white");
  form.oninput = () => { error.textContent = ""; preview(); };
  form.onsubmit = async (e) => {
    e.preventDefault();
    btn.disabled = true;
    error.textContent = "";
    const f = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, v.trim()]));
    try {
      const wrong = await work(f);
      if (wrong) error.textContent = wrong;
    } catch (err) {
      if (err.message === "already_member") { await refresh(); toast(SEATED); }
      else if (err.message === "invalid") error.textContent = NAME; // the rest was checked before it was sent
      else error.textContent = why(err);
    } finally {
      btn.disabled = false;
    }
  };
}

const games = gamesForm("new-", $("create").elements.big);
/** A point in any amount makes it a table with cents. From here on this page reads and writes all of them so. */
function typedCents(f) {
  const on = [f.stack, f.small, f.big, f.low, f.high, games.typed].some(hasCents);
  setCents(on);
  return on;
}
let ownStack = false; // the buy-in was typed. Until then it is 100 big blinds
$("create").elements.stack.addEventListener("input", () => { ownStack = true; });
const kinds = presetPick(games, () => preview());
$("create-games").replaceWith(kinds.node);
const limits = limitsForm(() => amount($("create").elements.big.value) || 0);
games.node.append(el("fieldset", { class: "limits" }, el("legend", {}, "Buy-in limits"), limits.nodes));
const typed = (f) => ({ ...f, low: limits.inputs[0].value, high: limits.inputs[1].value });
const usual = blindsRow($("create").elements.small, $("create").elements.big);
$("create-blinds").replaceWith(usual.node);
submit("create", async (f) => {
  const cents = typedCents(typed(f)), stack = amount(f.stack), small = amount(f.small), big = amount(f.big);
  if (!(stack > 0 && stack <= MOST)) return `Type the buy-in, up to ${num(MOST)}.`;
  if (cents && Number.isNaN(small + big)) return "Type the blinds like 0.10 and 0.20.";
  if (big > MOST) return "That big blind is too big.";
  if (!(small > 0 && big >= small)) return "The small blind cannot be bigger than the big blind.";
  if (kinds.wrong) return kinds.wrong;
  if (limits.wrong) return limits.wrong;
  if (stack < limits.value.buy_min || limits.value.buy_max && stack > limits.value.buy_max) return "The buy-in is outside the limits you set.";
  const made = await createTable({ title: f.title, name: f.name, stack, pin: f.pin, roll: "off", ...kinds.settings, ...limits.value, ...(games.choice === "random" && { rotate_every: 1, draw: games.draw, even: games.even }),
    stakes: { small_blind: small, big_blind: big }, ...(cents && { cents }) });
  kinds.remember();
  location.href = `/t/${made.code}`;
});
$("bots").onclick = () => askBots($("create").elements.name.value.trim());
$("ofc").onclick = () => askAlone(createTable, $("create").elements.name.value.trim() || lastName());
const limitToo = askToo("the host", $("ask").elements.limit); // off: a limit is for yourself
$("ask-limit").after(limitToo.node);
submit("ask", async (f) => {
  if (toWatch) { await post(code, "request", { name: f.name, watch: true, ...(f.note && { note: f.note }) }); return void await asked("watch", f.name); }
  // Nobody here is told whether the table has cents, so the amounts go as what they are and the server brings them into the table's unit.
  const cents = hasCents(f.stack) || hasCents(f.limit), stack = amount(f.stack, cents);
  if (f.stack && !(stack > 0 && stack <= MOST)) return "Type a number of chips, or leave it empty.";
  const limit = amount(f.limit, cents);
  if (f.limit && !(limit >= (stack || 1) && limit <= MOST)) return "Your limit cannot be less than the buy-in.";
  await post(code, "request", { name: f.name, ...(f.stack && { stack }), ...(f.limit && { limit, ...(limitToo.on && { ask: true }) }), ...(cents && { cents }), ...(f.note && { note: f.note }), ...(f.pin && { pin: f.pin }), ...(info.sides && { sides: info.sides.games.map((x) => x.terms) }) });
  await asked("seat", f.name);
});
const asked = (what, name) => { keep(code, { asked: what, name }); return refresh(); };
async function askBack(name) {
  if (name.toLowerCase() === info.host.toLowerCase()) return "The host's seat comes back only with the PIN, or from the old device.";
  try {
    await post(code, "request", { name, back: true });
  } catch (e) {
    if (e.message !== "closed") throw e;
    return `The table takes no requests right now. A PIN still works. Without one, tell ${info.host}.`;
  }
  await asked("back", name);
}
submit("pin", async (f) => {
  $("no-pin").hidden = true;
  if (!f.pin) return askBack(f.name);
  try {
    await post(code, "pin", { name: f.name, pin: f.pin });
  } catch (e) {
    if (e.message !== "not_found") throw e;
    $("no-pin").hidden = false;
    return "That did not match. After 5 wrong tries a PIN is locked for an hour, or until the host unlocks it.";
  }
  await refresh();
});
$("ask").addEventListener("invalid", () => { $("ask-more").open = true; }, true); // or the browser cannot show which field it means
$("no-pin").onclick = () => { $("pin").elements.pin.value = ""; $("pin").requestSubmit(); };
$("to-ask").onclick = () => askFor();
$("to-pin").onclick = () => screen("pin");
$("to-watch").onclick = () => askFor(true);
for (const b of document.querySelectorAll("#gate .back")) b.onclick = () => screen("door");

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

const ending = {}; // table -> what its row says while its last hand, or this person's, is still played
let look = 0;
/** Tables where this browser has a seat, or watches: one press on the start page. The server is asked, so nothing old is offered. */
async function drawMine() {
  clearTimeout(look);
  const rows = await Promise.all(known().filter((at) => !recall(at).shut).map(async (at) => {
    try { return { at, ...await status(at) }; } catch (e) { if (e.message === "not_found") shut(at); return {}; }
  }));
  const last = await lastClosed();
  const row = (t, title, words, cls = "", go = () => { location.href = `/t/${t.at}`; }) => el("div", { class: `entry ${cls}` },
    el("button", { type: "button", class: "door", onclick: go }, el("b", {}, title), el("small", {}, words)), endButton(t, afterEnd, preview));
  const own = (d) => { setCents(d.cents); const net = signed(ownNet(d)); preview(); return net; }; // the form below has its own unit
  const open = rows.filter((t) => ["member", "watching"].includes(t.status) && !t.done);
  for (const at in ending) if (!open.some((t) => t.at === at)) delete ending[at];
  $("mine").replaceChildren(...open.map((t, i) =>
    row(t, `Back to ${t.title}`, ending[t.at] || `${t.status === "member" ? "Your seat is kept" : "You are watching"}. ${t.hosting ? "You are" : `${t.host} is`} hosting.`, i ? "" : "white")),
    ...rows.filter((t) => t.done && (t.done.ledger || t.hosting) && !isOff(t.at, t.done.at)).sort((a, b) => b.done.at - a.done.at)
      .map((t) => row({ ...t, off: t.done.at, results: true }, t.title, `Done, ${dayOf(t.done.at)}.${t.done.ledger ? ` You: ${own(t.done)}` : ""}`, "done")),
    ...(last ? [row(last, last.title, `Closed. ${last.words}`, "done", () => openHands(last.at, drawMine))] : []));
  $("mine").hidden = !$("mine").children.length;
  if (Object.keys(ending).length) look = setTimeout(drawMine, 4000);
}
/** Something was ended, left or taken off. Whoever uses keys goes on at the row that is there now. */
async function afterEnd(t, words) {
  const at = [...document.querySelectorAll("#mine .end")].findIndex((b) => b.getAttribute("aria-label").endsWith(t.title)), d = document.querySelector("dialog[open]");
  if (words) ending[t.at] = words; else delete ending[t.at];
  await drawMine();
  const next = () => ([...document.querySelectorAll("#mine .end")].slice(0, at + 1).at(-1) || $("bots")).focus({ preventScroll: true });
  d ? d.addEventListener("close", next, { once: true }) : next();
}
for (const i of document.querySelectorAll("input[name=pin]")) i.addEventListener("input", () => { i.value = i.value.replace(/\D/g, ""); });

/** The felt beside the form shows the table as it is being typed. */
function preview() {
  const create = !$("s-create").hidden, form = create ? $("create") : !$("s-ask").hidden ? $("ask") : null;
  const f = form ? Object.fromEntries(new FormData(form)) : {}, stack = $("create").elements.stack;
  if (create) {
    typedCents(typed(ownStack ? f : { ...f, stack: "" }));
    limits.tidy();
    const start = num(100 * amount(f.big) || 0);
    usual.tidy();
    if (!ownStack && start !== "0") f.stack = stack.value = start;
  } else setCents(info.back ? info.back.cents : hasCents(f.stack));
  const watch = toWatch;
  $("ask-title").textContent = watch ? "Watch" : "Take a seat";
  $("ask-host").textContent = `${info.title}. ${info.host} lets you in.`;
  for (const x of $("ask").querySelectorAll(".seats")) x.hidden = watch || !!info?.only && !x.querySelector("[name=pin]") || !!info?.back && x.contains($("ask").elements.stack); // sameStack
  $("ask-back").hidden = watch || !info?.back;
  limitToo.node.hidden = $("ask-limit").hidden;
  if (info) limitToo.host(info.host);
  $("ask-go").textContent = watch ? "Ask to watch" : "Ask for a seat";
  games.tidy();
  if (create) kinds.tidy();
  const what = dealersChoice(games) ? "Dealer's choice" : games.choice === "random" && games.games.length > 1 ? "Random games" : games.games.length === 1 ? gameName(games.games[0]) : games.games.map(shortName).join(", ");
  $("print").firstChild.textContent = create ? f.title : info.title;
  $("print").lastChild.textContent = create ? `${what} ${f.small}/${f.big}` : "";
  $("plate").hidden = !form || watch;
  $("plate").firstChild.textContent = f.name || "You";
  $("plate").lastChild.textContent = f.stack && !Number.isNaN(amount(f.stack)) ? num(amount(f.stack)) : create ? "0" : info.only ? "" : info.back ? info.back.stack ? num(info.back.stack) : "" : "Usual buy-in";
}

// ---------- the table ----------

const load = async (file) => { try { return await import(file); } catch (e) { broke(file, e); return {}; } };
let modules;
const loadAll = () => modules ||= Promise.all([load("./table.js"), load("./review.js")]);

function placeholder(root, words) {
  root.replaceChildren(el("p", { class: "missing" }, words));
  return { update() {}, destroy() { root.replaceChildren(); } };
}
function mount(fn, root, args, words) {
  try { if (fn) return fn(root, args); } catch (e) { broke("mount", e); }
  return placeholder(root, words);
}

async function enter() {
  clearTimeout(poll);
  const [table, review] = await loadAll();
  if (room) return;
  hideHands();
  $("gate").hidden = true;
  $("room").hidden = false;
  document.title = info.title;
  const came = recall(code).asked === "seat";
  keep(code, { seated: true, asked: null, left: null, shut: null });
  const r = room = { came, state: null, leaving: false, parts: [], away: 0, later: 0, told: null, kept: [], first: mountFirst() };
  const send = (type, fields) => {
    if (type === "leave" && !fields?.after) r.leaving = true;
    const gone = r.leaving && type === "leave" && r.state?.you.watching && r.state.table.host === r.state.you.id; // the table keeps them as a watcher who is not there
    if (type === "act" || type === "bid" || type === "ofc_set") { r.first.done(); r.table.intro(""); }
    const answer = r.conn.send(type, fields);
    ux.sent(type, fields, answer);
    return answer.then((x) => { if (gone && room === r) ended({ why: "left" }); return x; }).catch((e) => { if (e.message !== "closed") r.leaving = false; throw e; });
  };
  r.send = send;
  r.panel = mountPanel($("panel"), { send, code, keys: showKeys });
  if (innerWidth >= 1200 && localStorage.getItem("poker.panel") === "open") r.panel.open("players");
  const clock = makeClock();
  r.clock = clock;
  r.sync = makeSync({ send });
  r.table = r.sync.table = mount(table.mountTable, $("table"), { send: r.sync.send, bend: (hand, at) => r.conn.tell({ type: "peel_at", hand, at }), now: clock.now, rules, idle: () => { r.sync.idle(); if (room === r && r.state) tellRest(); } }, "The table did not load. Reload the page.");
  r.choose = mountChoose(r.table, { send, now: clock.now, done: () => room === r && r.told && drawTop(r.told) });
  const allIn = () => r.table.allIn?.() || [];
  r.talk = mountTalk($("room"), $("table"), { send, now: clock.now, chat: () => r.panel.open("chat"), read: () => { r.panel.read(); dot("chat", r.panel.unread()); }, picture: () => askPicture(send, () => r.state), allIn });
  r.pictures = mount((_, args) => mountPictures($("table"), args), null, code);
  r.throws = mount((_, args) => mountThrows($("room"), $("table"), args), null, { send, busy: () => r.sync.behind(), react: () => r.talk.open(), flip: (id) => askFlip(send, () => r.state, id), match: (id) => askMatch(send, r.state, r.state.people.filter((p) => p.id === id)), manage: (id, key) => r.panel.manage(id, key), allIn });
  r.news = mountNews(send, { busy: () => document.querySelector("dialog[open]") || !$("review").hidden || innerWidth < 900 && r.panel.tab || document.activeElement?.matches("input, textarea"), redraw: () => room === r && r.told && drawNotices(r.told) });
  r.emotes = mount((_, args) => mountEmotes($("table"), args), null, { busy: () => r.sync.behind() });
  r.review = mount(review.mountReview, $("review"), { code, art: table.art, unit: () => cfg.unit, entries, short: shortName }, "Hand history is not available yet.");
  r.conn = connect(code, { hello: () => { r.small = small(); return [{ type: "screen", small: r.small }]; }, onState, onClosed: ended, onOnline, clock, onThrow: (m) => isHidden(m.from) || r.throws.show?.(m), onBend: (m) => r.table.bent?.(m), onEmote: (m) => r.emotes.show?.(m), onWait: cool.wait });
  r.ux = ux.start({ tell: r.conn.tell, state: () => r.state, rtt: () => clock.rtt });
}

/** Is this a phone, by the room there is: the short side, so that turning it changes nothing. Tablets and windows on a desktop have more. The host is told yes or no (docs/API.md). */
const small = () => Math.min(document.documentElement.clientWidth, document.documentElement.clientHeight) < 500;
let settled = 0;
addEventListener("resize", () => {
  clearTimeout(settled);
  settled = setTimeout(() => { if (room?.conn && small() !== room.small) room.conn.tell({ type: "screen", small: room.small = small() }); }, 2000); // when it stays so
});

function closeRoom() {
  if (!room) return;
  clearTimeout(room.away);
  clearTimeout(room.later);
  clearTimeout(room.timeUp);
  room.news.destroy();
  record();
  room.ux();
  room.conn.close();
  room.sync.stop();
  cool.forget();
  for (const part of [room.talk, room.throws, room.emotes, room.pictures, room.choose, room.table, room.review, room.panel]) try { part.destroy(); } catch (e) { broke("close", e); }
  $("review").hidden = true;
  $("notices").replaceChildren();
  room = null;
}

function onOnline(on) {
  if (!room) return;
  ux.online(on);
  clearTimeout(room.away);
  if (on) { $("offline").hidden = true; room.sync.back(); return; }
  room.sync.lost();
  room.away = setTimeout(() => { $("offline").hidden = false; }, 1500); // a blip is not worth a word
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) { room?.sync.awake(); turnSeen(); }
  setTimeout(() => { if (room?.state) tellRest(); }); // after the table, which stops telling when it is hidden
});
addEventListener("pagehide", () => { if (room) record(); });

let release; // the server's version when this page came
/** Somebody asks for a seat or for chips: heard once, by those who can say yes. Not for what was there when the page came. */
function hearAsks(state) {
  const asks = new Set([...(state.requests || []).map((r) => r.id), ...openRebuys(state).map((r) => `${r.person} ${r.amount} ${r.limit}`), ...openBankrolls(state).map((r) => `${r.person} up to ${r.limit}`)]);
  if (room.asks && [...asks].some((a) => !room.asks.has(a))) snd.asks();
  room.asks = asks;
}
// A star was pressed: the server is told, and every menu marks it.
addEventListener("stars", () => {
  if (!room?.state) return;
  tellStars(room.send, room.state);
  room.choose.update(room.state);
  if (room.told) room.panel.update(room.told);
});

/** From the wait list: a seat is kept for them. It is said at once, whatever the table still shows. */
function hearSeat(state) {
  const { wait, watching } = state.you, was = room.state?.you.wait;
  if (was && !wait && watching) toast("You are off the wait list.");
  if (!wait?.until || wait.until === was?.until) return;
  document.getElementById("in-line")?.close();
  snd.turn();
  notifyTurn("Your seat is ready");
  if (!$("review").hidden || room.panel.tab) toast("Your seat is ready.");
}

function onState(state) {
  // The server runs another version than this page. Load it, but not in the middle of a hand. The seat is in the cookie.
  release ??= state.release;
  if (state.release !== release && !midway(state)) return location.reload();
  if (state.table.only && !isOver(state)) return void location.replace(pageOf()); // the ended game was opened again
  state.sweats ??= []; // a server from before it could be done
  const up = room.state && state.you.watching && !room.state.you.watching;
  if (up && (room.leaving || room.state.you.going === "leave")) return ended({ why: "left" }); // the host: kept as somebody who watches and is not there
  if (up) nowWatching();
  if (room.state?.you.watching && !state.you.watching) toast("You have a seat.");
  const mine = state.you.name || state.people.find((p) => p.id === state.you.id)?.name;
  if (mine && !room.state) keep(code, { name: mine, title: state.table.practice ? null : state.table.title });
  if (state.you.wait && !room.state && room.came) toast("No seat is free yet. You are in line, and can watch.");
  hearSeat(state);
  const match = matchNews(room.state, state);
  if (match) toast(match);
  if (state.you.openface?.turn && room.state && !room.state.you.openface?.turn && !document.hidden) snd.turn(); // the page of the match says so itself when it is in front
  room.state = state;
  setCents(state.table.cents);
  nameGames(state);
  tellStars(room.send, state);
  cool.handOver(room.state);
  for (const [name, part] of [["table", room.table], ["choose", room.choose], ["talk", room.talk], ["throw", room.throws], ["emotes", room.emotes], ["pictures", room.pictures]])
    try { if (part === room.table) room.sync.state(state); else part.update(state); } catch (e) { broke(name, e); }
  room.kept.push(state);
  hearAsks(state);
  const turn = state.legal ? `${state.hand?.hand} ${state.hand?.turn}` : state.house?.legal ? `${state.house.hand} ${state.house.turn}` : state.ofc?.mine?.now ? `ofc ${state.ofc.hand} ${state.ofc.mine.round}` : wantsBet(state) ? `bet ${(state.house || state.hand)?.hand}` : state.choosing?.yours ? "game" : "";
  if (turn !== room.turn) { room.turn = turn; ux.turn(turn); turn ? notifyTurn() : turnSeen(); }
  if (state.table.run_twice !== "off" && state.you.runs === null && cfg.runs !== "ask" && !room.runs) { room.runs = true; room.send("runs", { always: cfg.runs }).catch(() => {}); } // new at this table: what was set at the last one
  tellRest();
  checkSeals(state);
}

/** What the host changed, once for each who did not do it, a moment after the last of several presses. And what came of your own chips. Not for what was there when the page came. */
function tellNews(s) {
  const n = s.news?.number ?? 0, b = s.you.bought?.number ?? 0, was = room.toldChange;
  room.toldChange = [n, b];
  if (!was) return;
  if (b > was[1]) { const words = boughtWords(s.you.bought); if (words) toast(words); }
  if (n === was[0]) return;
  clearTimeout(room.newsLater);
  room.newsLater = setTimeout(() => {
    const { news, table, you } = room?.state || {}, words = news && news.person !== you.id && newsWords(news, table);
    if (words) toast(words);
  }, 1500);
}
/** Everything beside the table. It says how a hand ended when the table has: until then it gets the state without the end. */
function tellRest() {
  clearTimeout(room.later);
  const s = room.sync.told(), behind = room.sync.behind();
  if (s !== room.told || behind !== room.behind) {
    if (s !== room.told) try { room.panel.update(s); } catch (e) { broke("panel", e); }
    const craps = crapsNews(room.told, s);
    if (craps) toast(craps);
    if (s !== room.told) { const here = room; lastRound(code, room.told, s, room.table.note || (() => {}), () => { if (room !== here) return; room.panel.open("ledger"); if (!document.querySelector("dialog[open]")) room.panel.settle(); }); }
    room.told = s;
    room.behind = behind;
    if (s === room.state) record();
    drawTop(s);
    drawOver(s);
    drawNotices(s);
    tellNews(s);
  }
  room.news.update(s);
  if (behind) room.later = setTimeout(tellRest, 100);
}
/** In place of the table, when the last hand has been shown. */
function drawOver(s) {
  const box = $("over"), on = isOver(s) && !midway(s), { send } = room, host = s.table.host === s.you.id;
  if (on && box.hidden) {
    document.querySelectorAll("dialog[open]").forEach((d) => d.close());
    room.panel.close();
    box.scrollTop = 0;
  }
  box.hidden = !on;
  $("table").inert = on;
  if (!on) return void (box.shape = null);
  if (s.you.watching && !host && !room.asked) { // who left the seat to watch has a line in the ledger too, which only the first page knows
    room.asked = true;
    status(code).then((x) => { info = x; if (room) { box.shape = null; drawOver(room.told); } }).catch(() => {});
  }
  const mine = s.you.watching && !host ? info.done?.ledger && { ...info.done, payments: s.payments } : { ledger: s.ledger, payments: s.payments, you: [s.you.id, ...s.ledger.filter((r) => r.mine).map((r) => r.person)] };
  const shape = JSON.stringify([s.table.title, s.done, mine, host]);
  if (box.shape === shape) return;
  box.shape = shape;
  const again = async (e) => { const btn = e.currentTarget; btn.disabled = true; try { location.href = `/t/${(await post(code, "again", {})).code}`; } catch (x) { toast(why(x)); btn.disabled = false; } };
  box.replaceChildren(...overPage({
    title: s.table.title, at: s.done.at, ...mine, ...(s.you.can.includes("paid") ? { now: () => room.state, send } : {}),
    actions: [s.done.next ? [...NEXT, "white"] : host && ["Play again at a new table", again, "white"], host && ["Open this game again", (e) => run(send("finish", { on: false }), e.currentTarget)]].filter(Boolean),
  }));
}
/** The hand history wants every state, in order, so those with an end wait here. */
function record() {
  for (const state of room.kept.splice(0)) try { room.review.update(state); } catch (e) { broke("review", e); }
}

// ---------- top bar ----------

const NAV = [ // id, label, key, icon, action
  ["link", "Copy link", "I", "link", () => copyLink(code)],
  ["hands", "Hands", "H", "hands", () => toggleReview()],
  ["chat", "Chat", "T", "chat", () => talk()],
  ["table", "Table", "P", "menu", () => room.panel.toggle("players")], // on phones, for the four after it
  ["players", "Players", "P", "", () => room.panel.toggle("players")],
  ["ledger", "Ledger", "L", "", () => room.panel.toggle("ledger")],
  ["games", "Games", "A", "", () => room.panel.toggle("games")],
  ["settings", "Settings", "S", "", () => room.panel.toggle("settings")],
  ["leave", "Leave", "\u21e7X", "", () => askLeave(room.send, room.state)],
];
/** Phones get the small bar, so the table stays in sight. */
function talk() {
  if (innerWidth < 900) room.talk.open(); else room.panel.toggle("chat");
}
for (const [id, label, key, pic, onclick] of NAV)
  $("top").querySelector("nav").append(el("button", { type: "button", id: `nav-${id}`, onclick, title: `${label} (${key})`, "aria-label": label },
    pic && icon(pic), el("span", {}, label), el("i", { class: "dot", hidden: true })));
const dot = (id, on) => { $(`nav-${id}`).lastChild.hidden = !on; };

const rules = () => { const s = room?.state; if (s) showRules({ open: (s.hand || s.house || s.ofc || s.table).game, ...rulesOf(s) }); };
$("game-i").onclick = (e) => { if (e.detail) $("game-i").blur(); rules(); }; // pressed, not by a key: no frame round it afterwards
/** With something on besides the pots, the name of the game opens the list of it: the games, the rules and your pick are there too. */
$("game").onclick = () => { if (room?.state && paidLine(room.state.table, room.state.sides?.on)) room.panel.open("games"); else if (room?.state && canPick(room.state)) askPick(room.send, () => room.state); else rules(); };

function drawTop(s) {
  const [name, stakes, more] = $("game").children, t = s.table, drawing = room.choose.drawing(), chance = t.choice === "random" && t.games.length > 1;
  const id = drawing && s.hand && !s.hand.done || undrawn(t) && !s.hand && !s.house && !s.ofc ? "random" : (s.hand || s.house || s.ofc || t).game; // the result on the table belongs to the hand before
  const say = (g, double = comesDouble(t, g)) => g === "drawmaha49" && innerWidth < 500 ? `Maha 49${double ? " ×2" : ""}` : g === "tictacbacc" && double && innerWidth < 380 ? "Tic Draw Bacc ×2" : innerWidth < 900 || canPick(s) || gameName(g, double).length > 20 ? shortName(g, double) : gameName(g, double); // notices stand right of it. On a phone the 49 would be cut off, or the ×2
  const flip = s.hand?.kind === "flip" && Math.max(...s.hand.log.map((e) => (e.type === "ante" ? e.amount : 0))); // who has fewer chips puts in less
  name.textContent = flip ? `Flip for ${num(flip)}` : say(id, s.hand ? s.hand.double : comesDouble(t, id));
  stakes.textContent = flip ? "" : `${num(t.stakes.small_blind)}/${num(t.stakes.big_blind)}`;
  const any = s.hand?.by_dice && s.hand.by_dice.kind !== "pay"; // a dice bomb with cards by number is hold'em, whatever was picked
  const soon = !s.house && !s.ofc && !drawing && t.game !== id && !(any && (!s.hand.done || t.choice === "orbit")), next = t.ofc === "only" && s.ofc ? "" : drawing ? id !== "random" && "random" : soon ? t.game : chance ? id !== "random" && "random" : t.choice === "off" && t.games.length > 1 && t.next_game !== t.game && t.next_game;
  more.textContent = next ? `${soon && t.drawn?.bomb === "dice" && t.bomb_dice !== "pay" ? "Dice bomb" : `${say(next)}${soon && t.drawn?.bomb ? t.drawn.bomb === "dice" ? ", dice bomb" : ", bomb" : ""}`} ${!soon && t.hands_left > 1 ? `in ${t.hands_left} hands` : "next hand"}` : t.practice ? "Practice" : t.title;
  const also = paidLine(t, s.sides?.on), hides = also && !(next && (soon || t.hands_left <= 1)); // what is played for besides goes before a game that is still some hands away
  if (hides) more.textContent = also;
  if (lastWords(s)) more.textContent = lastWords(s);
  if (isOver(s) && !midway(s)) [name.textContent, stakes.textContent, more.textContent] = ["Game over", "", t.title];
  $("nav-leave").hidden = !s.you.can.includes("leave");
  $("game").classList.toggle("last", !!lastWords(s));
  const picks = canPick(s), mine = s.you.pick;
  if (picks && !next && !hides && !lastWords(s)) more.textContent = mine ? `${mine.always ? "Always" : "Next"}: ${pickName(s)}` : "Pick your game";
  $("game").disabled = false;
  $("game").title = also ? "On tonight (A)" : picks ? "Pick your game for when you get the button (N)" : "Rules (W)";
  $("nav-link").hidden = !!t.practice;
  const n = s.watchers.length, words = n ? `Players, ${n} watching` : "Players";
  if (n) more.textContent += `, ${n} watching`;
  // On a phone the blinds go to the second line when they do not fit beside the name of the game, so the table's name is what is cut.
  $("game").classList.toggle("long", name.textContent.length > 12); // SOHE Drawmaha and SOHE Drawmabacc must not both end as "SOHE Drawma..."
  $("game").classList.toggle("low", Boolean(t.cents));
  if (stakes.textContent && innerWidth < 900 && stakes.getBoundingClientRect().right > $("game").getBoundingClientRect().right - parseFloat(getComputedStyle($("game")).paddingRight) + 1) $("game").classList.add("low");
  $("nav-players").title = `${words} (P)`;
  $("nav-players").setAttribute("aria-label", words);
  const wants = (s.requests || []).filter((r) => !r.replaces).length;
  const chips = openRebuys(s).length + openBankrolls(s).length;
  dot("table", wants + chips);
  dot("players", wants);
  dot("ledger", chips);
  dot("chat", room.panel.unread());
  document.title = (wants + chips ? `(${wants + chips}) ` : s.legal || s.house?.legal || s.ofc?.mine?.now ? "Your turn: " : wantsBet(s) ? s.bid ? "Your bid: " : "Place your bet: " : s.choosing?.yours ? "Pick the game: " : s.you.wait?.until ? "Your seat: " : "") + t.title;
  const due = s.legal || s.house?.legal || s.ofc?.mine?.now || wantsBet(s) || s.choosing?.yours || s.you.wait?.until, tab = document.querySelector("link[rel=icon]"), face = `/static/icon${due ? "-turn" : ""}.svg`;
  if (tab.getAttribute("href") !== face) tab.href = face;
}

$("panel").addEventListener("panel", () => {
  if (!room?.panel) return; // still being mounted
  const tab = room.panel.tab;
  ux.seen("panel", tab);
  if (innerWidth >= 1200) localStorage.setItem("poker.panel", tab ? "open" : "shut");
  for (const id of ["chat", "players", "ledger", "games", "settings"]) $(`nav-${id}`).setAttribute("aria-expanded", tab === id || id === "ledger" && tab === "log");
  $("nav-table").setAttribute("aria-expanded", !!tab && tab !== "chat");
  if (room.state) dot("chat", room.panel.unread());
});
$("shade").onclick = () => room?.panel.close();

function toggleReview(open = $("review").hidden) {
  $("review").hidden = !open;
  ux.seen("review", open && "hands");
  if (open && room.review.open) room.review.open();
}

// ---------- notices: they stand where nothing is played, and never move the table. Your own open rebuy is a line beside your seat (table.js) ----------

/** What your pick ahead deals. With cards by number that is Hold'em, whatever was picked. */
/** You get the button next and have folded, or are all in: pick while you wait. Nothing else is asked of you now, or it would be in the way. */
const picksSoon = (s) => s.you.pick_soon && !s.you.pick && canPick(s) && midway(s) && !s.you.going && !s.legal && !s.run_twice && !s.see && !s.flip && !s.peel
  && (!dealtIn(s) || s.hand?.players.some((p) => p.person === s.you.id && !p.stack) || s.house?.phase === "play" && s.house.game === "baccarat");
const DEEP = 500, HOUR = 3600e3; // big blinds; how long nothing more is said about it
/** The blinds a deep table could go up to: 1, 2, 5 and so on, at most four times what they are, with 200 big blinds or more left in the middle stack. Null: not deep. */
function higher(s) {
  const bb = s.table.stakes.big_blind, unit = s.table.cents ? 100 : 1, L = s.people.filter((p) => !p.left && p.stack).map((p) => p.stack).sort((a, b) => a - b), mid = (L[(L.length - 1) >> 1] + L[L.length >> 1]) / 2;
  if (L.length < 2 || mid <= DEEP * bb) return null;
  const steps = Array.from({ length: 30 }, (_, i) => [1, 2, 5][i % 3] * 10 ** Math.floor(i / 3)).filter((n) => n > bb), big = steps.filter((n) => n <= 4 * bb && n * 200 <= mid).at(-1) || steps[0];
  return { small_blind: big === 5 * unit ? 2 * unit : big >> 1, big_blind: big };
}
const deepKey = () => `poker.deep:${code}`, deepSaid = () => { try { return Date.now() - (localStorage.getItem(deepKey()) || 0) < HOUR; } catch { return true; } }, sayDeep = () => { try { localStorage.setItem(deepKey(), Date.now()); } catch { /* storage blocked */ } };
const pickName = ({ you: { pick: p }, table: t }) => (p.bomb === "dice" && t.bomb_dice !== "pay" ? "Dice bomb" : `${shortName(p.game, p.double)}${p.bomb === "dice" ? ", dice bomb" : p.bomb ? ", bomb" : ""}`);
function noticesFor(s, lines) {
  const can = (c) => s.you.can.includes(c), out = [], { send } = room;
  const me = s.people.find((p) => p.id === s.you.id), host = s.people.find((p) => p.id === s.table.host);
  const add = (key, words, ...actions) => out.push({ key, words, actions: actions.filter(Boolean) });
  const go = (type, fields) => (e) => run(send(type, fields), e.currentTarget);

  if (room.badSeal) add("seal", "A card does not match the sealed deck. Stop playing and tell the host.", ["Details", () => room.panel.open("log")]);
  if (s.you.move_request) {
    const request = s.you.move_request.request;
    add(`move${request}`, "Is this you on a new device? Someone is taking over your seat.",
      ["No, stop it", go("move_answer", { request, mine: false }), "red"], ["Yes, it is me", go("move_answer", { request, mine: true })]);
  }
  if (isOver(s)) return out;
  matchNotices(send, s, add);
  if (s.you.pick_next && s.you.pick && !midway(s)) add("pick", `${pickName(s).replace(/^Random/, "A random game")} is next, your pick.`, ["Change", go("pick_game", {})]); // only they are told. It holds up nothing: without a press it is dealt
  const playing = s.people.filter((p) => !p.left && !p.sitting_out && p.stack).length, side = (terms) => s.sides.asked.find((x) => x.terms === terms), names = (ids) => and(ids.map((id) => s.people.find((p) => p.id === id)?.name));
  for (const { terms, ask } of s.you.sides || []) {
    const x = side(terms), up = x.most && Math.min(x.most, x.squids || x.game === "card" ? x.most : x.amount * (Math.max(3, playing) + (x.game === "squid" ? AUTO : -1)));
    if (ask) add(`side-${terms}`, `${SIDE[x.game]}: ${x.game === "streak" ? "no limit to what you can lose" : `you can lose ${num(up)}`}. Are you in?`, ["Look", () => askSide(send, () => room.state, terms), "white"]);
  }
  if (can("approve")) for (const r of s.requests || []) {
    if (r.replaces) continue;
    const old = askedAgo(r.at, room.clock.now()), add = (key, words, ...actions) => out.push({ key, words: old + words, actions });
    const line = !s.table.credit && r.ask && r.limit > r.stack ? `, and asks for a credit line of ${num(r.limit)}` : "";
    const twin = s.people.find((p) => p.id === r.same_name_as), no = r.twice ? ["Same person", go("decline", { request: r.id, same: true }), "", "no"] : ["Decline", go("decline", { request: r.id }), "", "no"]; // the first of two requests under one name: the later one stays
    const more = [r.outside && `That is ${beyond(r.outside, s.table)}.`, r.note && `"${r.note}"`, r.back?.with ? "" : r.back ? `Was here before and left with ${num(r.back.stack)}.` : r.played_before && "Has played here before.",
      !r.back && r.near?.length && `Is it ${s.ledger.find((x) => x.person === r.near[0])?.name}, who left?`].filter(Boolean).join(" ");
    const approve = ["Approve", go("approve", { request: r.id }), "white", "yes"], who = r.watching ? `${r.name}, who is watching,` : r.name;
    if (r.watch && !twin) add(`r${r.id}`, `${r.name} wants to watch. ${more}`, no, approve);
    else if (r.refused) add(`r${r.id}`, `${r.name} asked for a seat already taken. ${twin?.name || "The player"} said it is not them.`, no, ["Look", () => room.panel.open("players"), "white"]);
    else if (r.wants_back && twin) add(`r${r.id}`, `${twin.name} wants their seat back, on another device.${can("kick") ? "" : ` Only ${host?.name} can give it.`}`, [`Not ${twin.name}`, go("decline", { request: r.id }), "", "no"],
      can("kick") ? ["Give it back", () => askGiveSeat(send, r, twin), "white", "yes"] : ["Look", () => room.panel.open("players"), "white"]);
    else if (r.wants_back && !r.back?.with) add(`r${r.id}`, `${r.name} wants a seat back but has none. ${more}`, no, ["Look", () => room.panel.open("players"), "white"]);
    else if (twin) add(`r${r.id}`, `${r.name} wants to come in. ${twin.name} is already seated.`, no,
      can("kick") ? [`It is ${twin.name}`, () => askGiveSeat(send, r, twin), "white", "yes"] : ["Look", () => room.panel.open("players"), "white"]);
    else if (s.full) add(`r${r.id}`, `${who} wants to wait in line, with ${num(r.stack)}${line}. ${more}`, no, approve);
    else add(`r${r.id}`, r.back?.with ? `${who} is back with ${r.back.waits ? "what they have left when the hand ends" : `${num(r.stack)}, what they left with`}${line}. ${more}` : `${who} wants a seat with ${num(r.stack)}${line}. ${more}`, no, approve);
  }
  for (const r of openRebuys(s))
    add(`b${r.person}`, `${r.name} asks for ${num(r.amount)}${rebuyMore(s, r)}.`, ["Decline", go("rebuy_answer", { person: r.person, ok: false }), "", "no"],
      ["Approve", go("rebuy_answer", { person: r.person, ok: true }), "white", "yes"]);

  for (const r of openBankrolls(s)) {
    const reply = (ok) => go("bankroll_answer", { person: r.person, ok, limit: r.limit });
    add(`t${r.person}`, bankrollAsk(r), ["Decline", reply(false), "", "no"], ["Approve", reply(true), "white", "yes"]);
  }

  // Money first, what can wait (the blinds) after it. But whoever picks the next game does that first: all wait for them, and an offer may stand all hand.
  const sells = (now) => { for (const x of s.sells || []) {
    if (now !== (x.pay || x.person === s.you.id)) continue;
    const id = `sell${x.person}${x.n}`, { name = "" } = s.people.find((p) => p.id === x.person) || {}, [first] = name.split(" "), who = s.people.filter((p) => p.name.split(" ")[0] === first).length > 1 ? name : first;
    if (x.person === s.you.id) add(id, "You sell a look", ["Take it back", go("sell_off", {})]);
    else add(id, `${who} sells a look`, x.pay && [`Pay ${num(x.amount)}`, (e) => run(send("sell_pay", { hand: s.hand.hand, person: x.person, n: x.n }), e.currentTarget), "white", "pay"]);
    out.at(-1).name = x.person === s.you.id ? "You" : who; out.at(-1).under = `${x.card === null ? "A random" : "One"} card, ${x.person === s.you.id ? `for ${num(x.amount)}` : "shown to all"}`;
  } };
  const soon = picksSoon(s);
  if (!soon) sells(true);

  const mine = (s.rebuys || []).find((r) => r.person === s.you.id);
  const inHand = dealtIn(s);
  if (me && !mine && !me.stack && !inHand && !rebuyBelow(s)) {
    const left = leftToBuy(s), amount = usualRebuy(s);
    if (left === 0) add("broke", `You are out of chips and at your limit of ${num(s.you.limit)}.`, ["Change your limit", () => askBankroll(send, () => room.state)]);
    else if (can("rebuy")) add("broke", "You are out of chips.", ["Other amount", () => askAdd(send, () => room.state)], [`Rebuy ${num(amount)}`, go("rebuy", { amount }), "white"]);
    else if (can("set_stack")) add("broke", "You are out of chips.", ["Add chips", () => room.panel.manage(s.you.id), "white"]);
    else add("broke", "You are out of chips. Ask the host for more.");
  }

  if (s.you.put_out && !inHand) add("out", `${s.you.put_out} sat you out.`); // "I'm back" is the big button below
  if (me?.away) add("away", inHand ? "You ran out of time. From the next hand you are away." : "You ran out of time, so you are away.");
  if (s.updating) add("update", midway(s) ? "Updating the site after this hand." : "Updating the site.");
  const paused = () => (midway(s) || s.hand?.board.length || s.house || s.ofc) && add("paused", midway(s) ? "Pausing after this hand." : "The game is paused."); // else the felt says it
  if (s.you.watching && s.table.host !== s.you.id) { if (s.table.status === "paused" && !s.last_round?.over) paused(); return out; } // the felt says what else the table waits for
  const now = room.clock.now();
  if (s.you.going) add("going", `After this ${s.house ? "round" : "hand"} you ${s.you.going === "watch" ? "give up the seat and watch" : "leave the table"}.`, ["Stay", go("leaving", { minutes: null })]);
  else if (timeUp(s, now)) add("time", "It is time to leave, as you said.", ["Stay", go("leaving", { minutes: null })], ["Leave", () => askLeave(send, room.state), "white"]);
  clearTimeout(room.timeUp);
  if (me?.leaving > now) room.timeUp = setTimeout(() => room?.told && drawNotices(room.told), Math.min(me.leaving - now + 200, 2 ** 31 - 1));
  const ready = s.people.filter((p) => !p.left && !p.sitting_out && p.stack > 0).length, copy = !s.table.practice && ["Copy link", () => copyLink(code)];
  if (s.table.status === "waiting") {
    if (!can("settings")) { /* the felt says who we are waiting for */ }
    else if (ready < 2) out.length || add("alone", "Starting needs 2 players.", ["Copy link", () => copyLink(code), "white"]);
    else add("start", `${ready} players are ready.`, copy, ["Start", go("start"), "white"]);
  } else if (s.last_round?.over && s.table.status === "paused") midway(s) || add("over", "The last round is over.", !can("finish") && ["Settle up", () => room.panel.settle()], can("start") && ["Play on", go("start")], can("finish") && ["End the game", () => askEnd(send, room.state), "white"]);
  else if (s.table.status === "paused" && can("start")) add("paused", midway(s) ? "Pausing after this hand." : "The game is paused.", ["Resume", go("start"), "white"]);
  else if (s.table.status === "paused") paused();
  else if (s.table.status === "playing" && !s.table.practice && ready < 2 && !midway(s)) add("few", "Dealing needs 2 players with chips.", copy);
  for (const { terms, no, open } of s.sides_said || []) { // for the host: why a game they turned on is not played. How many, and a tap says who: all the names have no room on a phone
    const count = (ids) => (ids.length === 1 && names(ids).length <= 12 ? names(ids) : String(ids.length)), who = (ids, words) => () => dialog(SIDE[game], el("p", {}, `${words}: ${names(ids)}.`));
    const { game, later } = side(terms), on = s.sides.on.includes(game) && !later, off = go("settings", game === "card" ? { bounty_card: 0 } : game === "streak" ? { hot_streak: 0 } : { side: "off" });
    if (no.length) add(`said-${terms}`, `${SIDE[game]} ${on ? "stops" : "does not start"}: ${count(no)} not in`, ["Turn it off", off], ["Ask again", go("side_ask", { terms }), "white"]), out.at(-1).tap = who(no, "Not in");
    else if (open.length && !on) add(`said-${terms}`, `${SIDE[game]} waits for ${count(open)}`), out.at(-1).tap = who(open, "Still to say yes");
  }
  sells(false); // not for them to pay: whatever asks something of them goes first
  if (soon) {
    const { game, games, double } = s.table, same = s.hand && games.includes(game) && { game, double: !!(double && s.hand.double) };
    add("soon", "You pick next", same && ["Same again", go("pick_game", same)], games.length > 1 && ["Random", go("pick_game", { game: "random" })]);
    out.at(-1).tap = () => askPick(send, () => room.state);
    sells(true);
  }
  const up = s.table.host === s.you.id && can("settings") && s.table.status === "playing" && !midway(s) && !s.flip && !s.choosing?.yours && !deepSaid() && higher(s);
  if (up) add("deep", `Stacks are deep. Raise the blinds to ${num(up.small_blind)}/${num(up.big_blind)}?`, ["Not now", () => { sayDeep(); drawNotices(room.told); }],
    ["Raise blinds", async (e) => { if (await run(send("settings", { stakes: { ...s.table.stakes, ...up } }), e.currentTarget)) { sayDeep(); drawNotices(room.told); } }, "white"]);
  if (lines) out.push({ key: "first", words: lines.join(" "), lines, actions: [], tap: () => { room.first.done(); drawNotices(room.told); } });
  return out;
}

setInterval(() => { if (room?.told?.requests?.length) { drawNotices(room.told); room.panel.update({ ...room.told, now: room.clock.now() }); } }, 30_000); // how long ago they asked
function drawNotices(s) {
  const box = $("notices"), old = new Map([...box.children].map((n) => [n.id, n]));
  const news = room.news.line(s), first = s.ofc ? null : room.first.get(s), beside = s.hand && !s.hand.auction, list = [...noticesFor(s, !beside && first), ...(news ? [news] : [])]; // the rows of open-face say it themselves
  room.table.intro(first && beside ? inShort(s.hand.game) : ""); // beside your cards, whatever else is said up here. On a phone the bids of an auction lie there
  const nodes = list.map((n) => {
    const shape = JSON.stringify([n.words, n.under, n.actions.map((a) => a[0])]), id = `n-${n.key}`, was = old.get(id);
    if (was?.shape === shape) return was;
    const born = Date.now();
    const node = el("div", { class: "notice", id }, el("p", { title: n.words }, ...(n.under ? [el("span", {}, el("b", {}, n.name), n.words.slice(n.name.length)), el("small", {}, n.under)] : [n.words])), n.actions.length > 0 && el("div", {}, n.actions.map(([label, fn, cls = "", role]) =>
      // A second tap meant for the last notice must not land on the one that took its place.
      el("button", { type: "button", class: `btn ${cls}`, "data-role": role, onclick: (e) => { if (Date.now() - born > 400) fn(e); } }, label))));
    if (n.lines) { node.classList.add("first"); node.onclick = n.tap; node.firstChild.replaceWith(...n.lines.map((x) => el("p", {}, x))); }
    else if (n.tap) node.firstChild.replaceWith(el("button", { type: "button", class: "picknext", onclick: n.tap }, n.words));
    node.shape = shape;
    return node;
  });
  if (nodes.length !== box.children.length || nodes.some((n, i) => n !== box.children[i])) box.replaceChildren(...nodes);
  const more = list.slice(1).filter((n) => n.key !== "start" && !["first", "news", "soon", "deep"].includes(n.key)).length; // people waiting, not our own Start button
  if (nodes[0]) nodes[0].dataset.more = more ? `${more} more` : "";
}

// ---------- the sealed deck: every card we can see is checked against the hash published before the deal ----------

const checked = new Map(); // hand, deck, position, card -> true or false
let checkedHand = "";
async function checkSeals(s) {
  const hand = s.hand || s.house && { ...s.house, seals: [s.house.seals], board: [...s.house.cards, ...Object.values(s.house.sides || {}).flat()], players: s.house.players.map((p) => ({ cards: p.hands.flatMap((x) => x.cards) })) }
    || s.ofc && { ...s.ofc, seals: [s.ofc.seals], board: [...(s.ofc.mine?.cards || []), ...(s.ofc.mine?.dead || []), ...(s.ofc.mine?.rows || []).flat()], players: s.ofc.players.map((p) => ({ cards: p.rows.flat() })) };
  if (!hand?.seals?.length || !crypto.subtle) return;
  if (hand.hand !== checkedHand) { checked.clear(); checkedHand = hand.hand; }
  const cards = [...hand.board, ...hand.players.flatMap((p) => p.cards), ...Object.values(s.shown || {}).flat(), ...(s.rabbit?.cards || []), ...s.sweats.flatMap((x) => x.cards || []),
    ...[...(hand.dice?.thrown || []), ...(s.rabbit?.dice || [])].map((d) => ({ ...d, card: `d${d.n}`, deck: "die", seal: hand.dice.seals[d.i - 52] })), // Crayfish: sealed behind the 52 cards
    ...(hand.by_dice?.thrown || []).map((d, k) => ({ ...d, card: `d${d.n}`, deck: "die", seal: hand.by_dice.seals[k] }))].filter((c) => c.card && c.salt);
  const keys = await Promise.all(cards.map(async (c) => {
    const key = `${c.deck}/${c.i}/${c.card}`;
    if (!checked.has(key)) {
      const salt = c.salt.match(/../g).map((h) => parseInt(h, 16));
      const hash = await crypto.subtle.digest("SHA-256", new Uint8Array([...salt, c.i, ...new TextEncoder().encode(c.card)]));
      const good = [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("") === (c.seal || hand.seals[c.deck]?.[c.i]);
      if (hand.hand === checkedHand) checked.set(key, good);
      return good;
    }
    return checked.get(key);
  }));
  if (!room || room.state !== s) return;
  const good = keys.filter(Boolean).length;
  room.panel.setSeals(`${good} of ${keys.length} cards${hand.dice || hand.by_dice ? " and dice" : ""} you can see match the sealed deck.`);
  if (good < keys.length && !room.badSeal) { room.badSeal = true; drawNotices(room.told); }
}

// ---------- keys ----------

const KEYS = [
  ["Your action", [["F", "Fold"], ["C", "Check or call"], ["R", "Bet or raise, rabbit hunt after a hand"], ["Y", "Call any, before your turn"], ["Shift P", "Pay the other to see a card, when two are left"], ["Shift R", "Red or black flop, then R or B"], ["Shift K", "Show the table a card of yours, for money or free"], ["Shift Y", "Pay for a card on offer"], ["1 to 5", "Bet sizes"], ["\u2190 \u2192", "Change the size"], ["Enter", "Type an exact size"], ["O", "Outs, when everybody is all in"], ["O ", "Roll for it, on the last call"], ["Z", "Peel the river. Hold it down to bend the card"], ["1 2", "Answer when the table asks"], ["1 to 7", "Pick your cards to pass, split or throw away. Once more takes it back, while others still choose"], ["Swipe", "Flick your cards up to fold"], ["Tap", "Double-tap the felt to check"], ["Tap ", "Your own card, to show it to the table, for money or free. Hold it down where a tap marks it"]]],
  ["Table", [["P", "Players"], ["L", "Ledger"], ["T", "Chat"], ["Q", "Emotes, then a digit"], ["Shift T", "Throw something, then 1 to 8, or Enter for good luck. \u2190 \u2192 change who"], ["Shift C", "Show your cards to somebody who folded, then Enter. After a hand: to everybody, or only those picked with 1 to 7"], ["A", "Games"], ["S", "Settings"], ["E", "Table log"], ["V", "Appearance"], ["H", "Hand history"], ["I", "Copy the link"], ["W", "Rules of the games"], ["Esc", "Close"], ["?", "This list"]]],
  ["Dealer's choice", [["N", "Pick your game ahead of time"], ["1 to 5", "Pick the game, again for more cards"], ["0", "All games"], ["R", "A random game"], ["← →", "Number of cards"], ["B", "Bomb or no bomb"], ["D", "Two boards"], ["J K", "Be the bank: blackjack or baccarat"], ["O", "Open-face, X for jokers"], ["Enter", "Deal"]]],
  ["Open-face", [["1 2 3", "Into the front, middle or back"], ["\u2190 \u2192", "Pick a card"], ["\u232b", "Take the last one back"], ["Enter", "Set them"]]],
  ["You", [["1 2", "Sit down or pass, when you waited and a seat is free"], ["Shift O", "Sit out, or back in"], ["Shift B", "Add chips"], ["Shift F", "Start or propose a flip"], ["Shift M", "Move to another device"], ["Shift X", "Leave"]]],
  ["Hand history", [["\u2191 \u2193", "Hand above or below"], ["\u2190 \u2192", "Step by step"], ["F", "Filters"]]],
  ["Look and sound", [["M", "Sound on or off"], ["G B X", "Felt, card back, card style"], ["Shift G", "Felt colour"], ["D", "Two or four suit colours"], ["U", "Chips or big blinds"]]],
  ["Host", [["Shift A", "Approve the first request"], ["Shift D", "Decline it"], ["Shift S", "Start, pause or resume"], ["M", "Manage a player: Shift T, then M"]]],
];
/** Keys of what the host has switched off are not in the list. */
const KEY_OFF = { "Shift F": () => !can("flip_start"), "Shift T": (t) => t.throws === false, "O ": (t) => t.roll === "off", Z: (t) => t.peel === "off", "Shift P": (t) => !t.pay_to_see, "Shift R": (t) => !t.red_black, "Shift K": (t) => !t.pay_to_see, "Shift Y": (t) => !t.pay_to_see, "Tap ": (t) => !t.pay_to_see, "J K": (t) => !t.house, B: (t) => !t.bomb };
function showKeys() {
  const t = room?.state?.table;
  const d = dialog("Keys", el("div", { class: "keys" }, KEYS.filter(([name]) => name !== "Dealer's choice" || !t || dealersChoice(t)).map(([name, keys]) => [name, keys.filter(([k]) => !t || !KEY_OFF[k]?.(t))]).map(([name, keys]) => el("section", {}, el("h3", {}, name),
    el("dl", {}, keys.flatMap(([k, words]) => [el("dt", {}, el("kbd", {}, k)), el("dd", {}, words)]))))));
  d.classList.add("broad");
}

const PLAIN = { p: () => room.panel.toggle("players"), l: () => room.panel.toggle("ledger"), t: () => room.panel.open("chat"), s: () => room.panel.toggle("settings"), q: () => room.talk.open(),
  e: () => room.panel.toggle("log"), a: () => room.panel.toggle("games"), v: () => room.panel.look(), h: () => toggleReview(), i: () => room.state?.table.practice || copyLink(code), n: () => $("game").click(), w: rules, "?": showKeys };
const press = (role) => $("notices").querySelector(`[data-role=${role}]`)?.click();
const can = (c) => room.state?.you.can.includes(c);
const SHIFT = {
  t: () => room.throws.open?.(), c: () => { const b = document.querySelector(".pills .show:not([hidden])"); if (b) b.click(); else room.throws.offer?.(); },
  p: () => room.table.see?.(), k: () => room.table.sell?.(), r: () => room.table.colours?.(), y: () => $("notices").querySelector(".notice:first-child [data-role=pay]")?.click(), // only the one that is on the screen
 
  a: () => press("yes"), d: () => press("no"),
  o: () => can("sit_out") && run(room.send(room.state.people.find((p) => p.id === room.state.you.id)?.sitting_out ? "sit_in" : "sit_out")),
  f: () => can("flip_start") && askFlip(room.send, () => room.state, room.throws.aimed?.()),
  b: () => mayAdd(room.state) && askAdd(room.send, () => room.state),
  m: () => can("move") && askMove(room.send, () => room.state),
  x: () => can("leave") && askLeave(room.send, room.state),
  s: () => { const on = room.state?.table.status === "playing"; if (can("start")) run(room.send(on ? "pause" : "start")); },
};
const typing = (t) => t.isContentEditable || t.matches?.("textarea, select, input:not([type=checkbox],[type=radio],[type=range],[type=button])");

// On the way down, so a key the shell takes never reaches the table as well.
addEventListener("keydown", (e) => {
  if (!room) return;
  if (document.querySelector("dialog[open]")) { // the dialog has the keyboard; the table must not act behind it
    if (!e.target.closest?.("dialog")) e.stopPropagation();
    return;
  }
  if (!e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat && (e.key === "Escape" || !typing(e.target)) && (room.talk.key(e) || room.throws.key?.(e) || e.key === "Escape" && room.table.unsee?.())) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  if (e.key === "Escape" && !e.defaultPrevented) {
    if (typing(e.target) && $("panel").contains(e.target)) { e.target.blur(); return; }
    if (!$("review").hidden) { if (!room.review.back?.()) toggleReview(false); }
    else if (room.panel.tab) room.panel.close();
    return;
  }
  if (typing(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
  if (!e.shiftKey && !e.repeat && $("review").hidden && (room.choose.key(e) || room.table.key?.(e))) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  const key = e.key.toLowerCase(), fn = key === "?" ? showKeys : e.shiftKey ? SHIFT[key] : PLAIN[key];
  if (!fn || !room.state) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  if (!e.repeat) fn();
}, true);
// Enter, space and arrows belong to the button that has focus, not to the table's hotkeys.
const own = (e) => { if (["Enter", " ", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key) || typing(e.target)) e.stopPropagation(); };
for (const id of ["top", "notices", "panel", "review"]) $(id).addEventListener("keydown", own);
document.addEventListener("keydown", (e) => { if (e.target.closest?.("dialog")) e.stopPropagation(); });

// ---------- start ----------

let seated = false; // a move link was opened in a browser that has a seat of its own
async function takeMove() {
  const secret = new URLSearchParams(location.hash.slice(1)).get("move");
  if (location.hash) history.replaceState(null, "", location.pathname); // out of the address bar before it is used
  if (!secret || !code) return;
  passing("Taking your seat", "One moment.");
  for (let i = 0; ; i++) {
    try {
      if (unpack((await post(code, "move", { secret })).prefs)) { location.reload(); await new Promise(() => {}); } // what is set there is read when a page starts
      return;
    } catch (e) {
      if (e.message === "offline" && i < 5) { await wait(1500); continue; }
      if (e.message === "already_member") return void (seated = true);
      const words = e.message === "not_found" ? "A move link works once, for 2 minutes. Make a new one on the device you are playing on." : why(e);
      return new Promise((go) => tell("This move link did not work", words, ["Continue", go]));
    }
  }
}
addEventListener("hashchange", async () => {
  if (!location.hash.startsWith("#move=")) return;
  if (room) {
    history.replaceState(null, "", location.pathname);
    return toast(SEATED);
  }
  await takeMove();
  refresh();
});

(async () => {
  if (!code) {
    $("create").elements.name.value = lastName();
    $("create").elements.title.value = `${new Date().toLocaleDateString("en-US", { weekday: "long" })} night`;
    screen("create");
    return drawMine();
  }
  loadAll();
  await takeMove();
  await refresh();
  if (seated) toast(SEATED);
})();
