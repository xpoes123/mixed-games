// Which screen to show, the socket, the top bar, the notices above the table, and the shell's keys.
import { connect, createTable, practice, post, status } from "./net.js";
import { mountChoose } from "./choose.js";
import { entries } from "./families.js";
import { cfg } from "./looks.js";
import { mountTalk } from "./talk.js";
import { mountThrows } from "./throw.js";
import { dealtIn, midway, wantsBet } from "./house.js";
import { showRules } from "./rules.js";
import { lastRound, lastWords, mountFirst, timeUp } from "./evening.js";
import { mountNews } from "./news.js";
import { amount, hasCents, num, setCents, signed } from "./money.js";
import { makeClock, makeSync } from "./sync.js";
import { snd } from "./sound.js";
import { forget, keep, lastName, recall, seatedAt } from "./mine.js";
import { askFlip, askBankroll, askGiveSeat, askLeave, askMove, askPick, askRebuy, bankrollAsk, canPick, comesDouble, copyLink, dealersChoice, dialog, el, gameName, gamesForm, blindsRow, hush, icon, mountPanel, MOST, NAME, openBankrolls, openRebuys, run, toast, undrawn,
  rebuyBelow, shortName, showSettle, leftToBuy, usualRebuy, usualStack, why } from "./panel.js";

const $ = (id) => document.getElementById(id);
const code = location.pathname.startsWith("/t/") ? location.pathname.slice(3) : null;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const broke = (where, e) => console.error(`${where} failed: ${e?.name}`); // never the message or the state: they can hold cards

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
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  hush();
  $("room").hidden = true;
  $("gate").hidden = false;
  $("offline").hidden = true;
  for (const id of ["create", "door", "ask", "pin", "say"]) $(`s-${id}`).hidden = id !== name;
  document.title = info.title || "Poker";
  $("door-title").textContent = info.title;
  $("door-host").textContent = `${info.host} is hosting.`;
  $("to-ask").lastChild.textContent = `${info.host} lets you in`;
  $("to-watch").lastChild.textContent = `No chips, no cards. ${info.host} lets you in`;
  $("to-watch").hidden = !info.watch;
  $("pin-note").textContent = `With it you are in at once. Without it ${info.host} is asked.`;
  $("no-pin").hidden = true;
  $("no-pin").textContent = `Ask ${info.host} instead`;
  if (code && ["ask", "pin"].includes(name)) $(name).elements.name.value ||= recall(code).name || lastName();
  if (name === "ask") sameStack();
  preview();
  const first = $(`s-${name}`).querySelector("input");
  if (first && matchMedia("(hover:hover)").matches) first.focus();
}

function tell(title, words, ...buttons) {
  const same = !$("s-say").hidden && !$("gate").hidden && $("say-title").textContent === title;
  $("say-title").textContent = title;
  $("say-text").textContent = words;
  $("say-do").replaceChildren(...buttons.map(([label, onclick], i) => el("button", { type: "button", class: i ? "btn wide" : "btn white wide", onclick }, label)));
  if (!same) { screen("say"); $("say-title").focus(); }
}
const NEW = ["New table", () => { location.href = "/"; }];
let toWatch = false; // what the form asks for: a seat, or only to watch
function askFor(watch = false) { toWatch = watch; screen("ask"); }
const ASK = ["Ask for a seat", () => refresh(true)]; // what they come back with may have changed since
const BACK = ["Get your seat back", () => screen("pin")];
const AGAIN = 5 * 60_000; // KICK_WAIT and DECLINE_WAIT in table.py

/** Said no, or removed. The button counts down if this page knows since when, and then asks the server whether it is time. */
function refused(title, words) {
  const until = recall(code).until || 0;
  tell(title, words, ["Ask again", async () => { btn.disabled = true; await refresh(true); btn.disabled = false; }], NEW);
  const btn = $("say-do").firstChild;
  const tick = () => {
    const s = Math.ceil((until - Date.now()) / 1000);
    btn.disabled = s > 0;
    btn.textContent = s > 0 ? `Ask again in ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "Ask again";
    if (s > 0) poll = setTimeout(tick, 1000);
  };
  tick();
}
/** What the host was asked. The same for every name: whether somebody here has it is not for this page to know. */
function waiting() {
  const { asked, name } = recall(code), { host } = info;
  const what = asked && name && { seat: `${name} wants a seat`, watch: `${name} wants to watch`, back: `${name} wants their seat back` }[asked];
  tell(`Asking ${host}`, `${what ? `${host} sees that ${what}.` : `${host} has to let you in.`} Keep this page open, it goes on by itself.${info.back && asked !== "watch" ? ` ${comesWith()}` : ""}${asked === "back" ? " If the old device is still on, it can say no for 30 seconds. You sit down between hands." : ""}`);
}

const comesWith = () => { setCents(info.back.cents); return info.back.stack ? `You come back with ${num(info.back.stack)}, what you left with.` : "You come back with what you have left when the hand ends."; };
/** Who left with chips is not asked how many they want. */
function sameStack() {
  const field = $("ask").elements.stack.closest(".field"), line = $("ask-back");
  field.hidden = !!info.back;
  line.hidden = !info.back;
  if (info.back) { $("ask").elements.stack.value = ""; line.textContent = comesWith(); }
}

/** Asks the server who we are here, and shows that. `again`: they pressed "Ask again". */
async function refresh(again) {
  clearTimeout(poll);
  let s;
  try {
    s = await status(code);
  } catch (e) {
    if (e.message === "not_found") forget(code);
    if (e.message === "not_found") return tell("This link does not work", "The table is closed or the link is not complete. Ask your friend to send it again.", NEW);
    if ($("gate").hidden || !$("s-say").hidden || !info.title) tell("No connection", "Trying again.");
    poll = setTimeout(refresh, 3000 + Math.random() * 1000);
    return;
  }
  info = s;
  if (s.status === "member" || s.status === "watching") return enter();
  const was = recall(code);
  if (s.status === "pending") {
    waiting();
    document.title = `Waiting: ${s.title}`;
    poll = setTimeout(refresh, 2000 + Math.random() * 1000);
  } else if (s.status === "declined") {
    if (was.asked) keep(code, { asked: null, until: Date.now() + AGAIN }); // just now
    refused("Not this time", again === true ? `It is too early, or ${s.host} does not want you to ask again.` : `${s.host} said no.`);
  } else if (again === true) askFor();
  else if (was.left) leftPage(was);
  else screen("door");
}

const leftPage = ({ left, name }) => tell(name ? `Welcome back, ${name}` : "Welcome back", info.back ? `${comesWith()} ${left}` : left, ASK, ...(info.watch ? [["Watch", () => askFor(true)]] : []), NEW);

function ended(why) {
  const { state, leaving } = room, watched = state?.you.watching, me = state?.people.find((p) => p.id === state.you.id);
  const row = state?.ledger?.find((r) => r.person === state.you.id);
  closeRoom();
  if (state?.table.practice && (leaving || why.why === "gone")) return leaving ? void (location.href = "/") : tell("The practice table is closed", "You left it a while ago, or opened another one.", NEW);
  if (why.title) info = why;
  if (why.why === "gone") forget(code);
  else if (why.why !== "tabs") keep(code, { seated: false });
  if (why.why === "tabs") return tell("Open in too many tabs", "This table is open in more than 4 tabs. This one was closed.", ["Use this tab", enter]);
  if (leaving && watched) return tell("You stopped watching", "To come back, ask the host again.", ASK, NEW);
  if (leaving) {
    const round = state && midway(state) && state.house?.players.find((p) => p.person === state.you.id && p.said !== null && p.bet);
    const mine = state?.hand && !state.hand.done && state.hand.players.find((p) => p.person === state.you.id);
    const left = mine ? me?.stack : row?.stack ?? me?.stack, net = row && left - row.bought_in; // chips bet in this hand are gone
    const words = !me ? "" : round ? "Your chips in this round still count. The ledger at the table shows your result when it ends." : mine?.all_in ? "You were all in. The ledger at the table shows your result when the hand ends."
      : `You left with ${num(left)} chips.${row ? ` Net ${signed(net)}.` : ""}${left > 0 ? " If you come back, you come back with them." : ""}`;
    if (why.why === "gone") return tell("You left the table", words, NEW);
    const line = row ? "Your line in the ledger is kept, and goes on if you come back in this browser." : "";
    keep(code, { left: line || "You left the table." });
    return tell("You left the table", `${words} ${line}`.trim(), ASK, NEW);
  }
  if (why.why === "gone") return tell("The table is closed", "Everyone has left, or nobody played for 2 days.", NEW);
  if (why.status === "declined") {
    keep(code, { until: Date.now() + AGAIN });
    return refused("You were removed", `${info.host} took you off the table.${row ? " Your line in the ledger is kept." : ""}`);
  }
  if (why.status === "pending") return refresh();
  if (watched) return tell("You are not watching any more", "The host let nobody watch any longer, or you went on in another browser.", ASK);
  tell("Signed out here", "Your seat is open on another device, or you left from another tab.", BACK, ASK);
}

// ---------- forms ----------

const SEATED = "This browser already has a seat here. One seat per browser.";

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
  const on = [f.stack, f.small, f.big, games.typed].some(hasCents);
  setCents(on);
  return on;
}
let ownStack = false; // the buy-in was typed. Until then it is 100 big blinds
$("create").elements.stack.addEventListener("input", () => { ownStack = true; });
$("create-games").replaceWith(games.node);
const usual = blindsRow($("create").elements.small, $("create").elements.big);
$("create-blinds").replaceWith(usual.node);
submit("create", async (f) => {
  const cents = typedCents(f), stack = amount(f.stack), small = amount(f.small), big = amount(f.big);
  if (!(stack > 0 && stack <= MOST)) return `Type the buy-in, up to ${num(MOST)}.`;
  if (cents && Number.isNaN(small + big)) return "Type the blinds like 0.10 and 0.20.";
  if (big > MOST) return "That big blind is too big.";
  if (!(small > 0 && big >= small)) return "The small blind cannot be bigger than the big blind.";
  if (games.wrong) return games.wrong;
  const made = await createTable({ title: f.title, name: f.name, stack, pin: f.pin, roll: "off", choice: games.choice, ...(games.choice === "random" && { rotate_every: 1, draw: games.draw }), bomb: games.bomb || 0, double: games.double, house: games.house, house_wait: games.wait, games: games.games,
    stakes: { small_blind: small, big_blind: big }, ...(cents && { cents }) });
  location.href = `/t/${made.code}`;
});
/** One tap, no form: a table of your own with bots. */
async function playBots() {
  const btn = $("bots"), error = $("bots-error");
  btn.disabled = true;
  error.textContent = "";
  try {
    location.href = `/t/${(await practice($("create").elements.name.value.trim())).code}`;
  } catch (e) {
    error.textContent = { invalid: NAME, busy: "All the practice tables are taken. Try again in a few minutes.", slow_down: "That was a lot of tables. Try again in a few minutes." }[e.message] || why(e);
    btn.disabled = false;
  }
}
$("bots").onclick = playBots;
addEventListener("pageshow", () => { $("bots").disabled = false; }); // back from the table
submit("ask", async (f) => {
  if (toWatch) { await post(code, "request", { name: f.name, watch: true, ...(f.note && { note: f.note }) }); return void await asked("watch", f.name); }
  // Nobody here is told whether the table has cents, so the amounts go as what they are and the server brings them into the table's unit.
  const cents = hasCents(f.stack) || hasCents(f.limit), stack = amount(f.stack, cents);
  if (f.stack && !(stack > 0 && stack <= MOST)) return "Type a number of chips, or leave it empty.";
  const limit = amount(f.limit, cents);
  if (f.limit && !(limit >= (stack || 1) && limit <= MOST)) return "Your limit counts the buy-in too, so it cannot be less than that.";
  await post(code, "request", { name: f.name, ...(f.stack && { stack }), ...(f.limit && { limit }), ...(cents && { cents }), ...(f.note && { note: f.note }), ...(f.pin && { pin: f.pin }) });
  await asked("seat", f.name);
});
const asked = (what, name) => { keep(code, { asked: what, name, until: 0 }); return refresh(); };
async function askBack(name) {
  if (name.toLowerCase() === info.host.toLowerCase()) return "The host's seat comes back only with the PIN, or from the old device. There is nobody else who could say yes.";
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

/** Tables where this browser has a seat, or watches: one press on the start page. The server is asked, so nothing old is offered. */
async function drawMine() {
  const rows = await Promise.all(seatedAt().map(async (at) => {
    try { return { at, ...await status(at) }; } catch (e) { if (e.message === "not_found") forget(at); return {}; }
  }));
  $("mine").replaceChildren(...rows.filter((t) => ["member", "watching"].includes(t.status)).map((t, i) =>
    el("button", { type: "button", class: i ? "door" : "door white", onclick: () => { location.href = `/t/${t.at}`; } },
      el("b", {}, `Back to ${t.title}`), el("small", {}, `${t.status === "member" ? "Your seat is kept" : "You are watching"}. ${t.host} is hosting.`))));
  $("mine").hidden = !$("mine").children.length;
}
for (const i of document.querySelectorAll("input[name=pin]")) i.addEventListener("input", () => { i.value = i.value.replace(/\D/g, ""); });

/** The felt beside the form shows the table as it is being typed. */
function preview() {
  const create = !$("s-create").hidden, form = create ? $("create") : !$("s-ask").hidden ? $("ask") : null;
  const f = form ? Object.fromEntries(new FormData(form)) : {}, stack = $("create").elements.stack;
  if (create) {
    typedCents(ownStack ? f : { ...f, stack: "" });
    const start = num(100 * amount(f.big) || 0);
    usual.tidy();
    if (!ownStack && start !== "0") f.stack = stack.value = start;
  } else setCents(info.back ? info.back.cents : hasCents(f.stack));
  const watch = toWatch;
  $("ask-title").textContent = watch ? "Watch" : "Take a seat";
  $("ask-host").textContent = `${info.title}. ${info.host} lets you in.`;
  for (const x of $("ask").querySelectorAll(".seats")) x.hidden = watch || !!info?.back && x.contains($("ask").elements.stack); // sameStack
  $("ask-back").hidden = watch || !info?.back;
  $("ask-go").textContent = watch ? "Ask to watch" : "Ask for a seat";
  games.tidy();
  const what = dealersChoice(games) ? "Dealer's choice" : games.choice === "random" && games.games.length > 1 ? "Random games" : games.games.length === 1 ? gameName(games.games[0]) : games.games.map(shortName).join(", ");
  $("print").firstChild.textContent = create ? f.title : info.title;
  $("print").lastChild.textContent = create ? `${what} ${f.small}/${f.big}` : "";
  $("plate").hidden = !form || watch;
  $("plate").firstChild.textContent = f.name || "You";
  $("plate").lastChild.textContent = f.stack && !Number.isNaN(amount(f.stack)) ? num(amount(f.stack)) : create ? "0" : info.back ? info.back.stack ? num(info.back.stack) : "" : "Usual buy-in";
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
  $("gate").hidden = true;
  $("room").hidden = false;
  document.title = info.title;
  keep(code, { seated: true, asked: null, left: null, until: 0 });
  const r = room = { state: null, leaving: false, parts: [], away: 0, later: 0, told: null, kept: [], first: mountFirst() };
  const send = (type, fields) => {
    if (type === "leave") r.leaving = true;
    if (type === "act" || type === "bid") r.first.done();
    return r.conn.send(type, fields).catch((e) => { if (e.message !== "closed") r.leaving = false; throw e; });
  };
  r.send = send;
  r.panel = mountPanel($("panel"), { send, code });
  if (innerWidth >= 1200 && localStorage.getItem("poker.panel") === "open") r.panel.open("players");
  const clock = makeClock();
  r.clock = clock;
  r.sync = makeSync({ send });
  r.table = r.sync.table = mount(table.mountTable, $("table"), { send: r.sync.send, now: clock.now, rules, idle: () => { r.sync.idle(); if (room === r && r.state) tellRest(); } }, "The table did not load. Reload the page.");
  r.choose = mountChoose(r.table, { send, now: clock.now, done: () => room === r && r.told && drawTop(r.told) });
  r.talk = mountTalk($("room"), $("table"), { send, now: clock.now, chat: () => r.panel.open("chat"), read: () => { r.panel.read(); dot("chat", r.panel.unread()); } });
  r.throws = mount((_, args) => mountThrows($("room"), $("table"), args), null, { send, busy: () => r.sync.behind(), react: () => r.talk.open(), flip: (id) => askFlip(send, () => r.state, id) });
  r.news = mountNews(send, { busy: () => document.querySelector("dialog[open]") || !$("review").hidden || innerWidth < 900 && r.panel.tab || document.activeElement?.matches("input, textarea"), redraw: () => room === r && r.told && drawNotices(r.told) });
  r.review = mount(review.mountReview, $("review"), { code, art: table.art, unit: () => cfg.unit, entries, short: shortName }, "Hand history is not available yet.");
  r.conn = connect(code, { hello: () => { r.small = small(); return [{ type: "screen", small: r.small }]; }, onState, onClosed: ended, onOnline, clock, onThrow: (m) => r.throws.show?.(m) });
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
  room.conn.close();
  room.sync.stop();
  for (const part of [room.talk, room.throws, room.choose, room.table, room.review, room.panel]) try { part.destroy(); } catch (e) { broke("close", e); }
  $("review").hidden = true;
  $("notices").replaceChildren();
  room = null;
}

function onOnline(on) {
  if (!room) return;
  clearTimeout(room.away);
  if (on) { $("offline").hidden = true; room.sync.back(); return; }
  room.sync.lost();
  room.away = setTimeout(() => { $("offline").hidden = false; }, 1500); // a blip is not worth a word
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) room?.sync.awake();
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
function onState(state) {
  // The server runs another version than this page. Load it, but not in the middle of a hand. The seat is in the cookie.
  release ??= state.release;
  if (state.release !== release && !midway(state)) return location.reload();
  state.sweats ??= []; // a server from before it could be done
  if (room.state?.you.watching && !state.you.watching) toast("You have a seat.");
  const mine = state.you.name || state.people.find((p) => p.id === state.you.id)?.name;
  if (mine && !room.state) keep(code, { name: mine });
  room.state = state;
  setCents(state.table.cents);
  for (const [name, part] of [["table", room.table], ["choose", room.choose], ["talk", room.talk], ["throw", room.throws]])
    try { if (part === room.table) room.sync.state(state); else part.update(state); } catch (e) { broke(name, e); }
  room.kept.push(state);
  hearAsks(state);
  if (state.you.runs === null && cfg.runs !== "ask" && !room.runs) { room.runs = true; room.send("runs", { always: cfg.runs }).catch(() => {}); } // new at this table: what was set at the last one
  tellRest();
  checkSeals(state);
}

/** Everything beside the table. It says how a hand ended when the table has: until then it gets the state without the end. */
function tellRest() {
  clearTimeout(room.later);
  const s = room.sync.told(), behind = room.sync.behind();
  if (s !== room.told || behind !== room.behind) {
    if (s !== room.told) try { room.panel.update(s); } catch (e) { broke("panel", e); }
    if (s !== room.told) lastRound(code, room.told, s, room.table.note || (() => {}), () => { room.panel.open("ledger"); if (!document.querySelector("dialog[open]")) showSettle(s); });
    room.told = s;
    room.behind = behind;
    if (s === room.state) record();
    drawTop(s);
    drawNotices(s);
  }
  room.news.update(s);
  if (behind) room.later = setTimeout(tellRest, 100);
}
/** The hand history wants every state, in order, so those with an end wait here. */
function record() {
  for (const state of room.kept.splice(0)) try { room.review.update(state); } catch (e) { broke("review", e); }
}

// ---------- top bar ----------

const NAV = [ // id, label, key, icon, action
  ["link", "Copy link", "I", "link", () => copyLink(code)],
  ["hands", "Hands", "H", "hands", () => toggleReview()],
  ["ledger", "Ledger", "L", "ledger", () => room.panel.toggle("ledger")],
  ["chat", "Chat", "T", "chat", () => talk()],
  ["players", "Players", "P", "people", () => room.panel.toggle("players")],
  ["settings", "Settings", "S", "settings", () => room.panel.toggle("settings")],
  ["keys", "Keys", "?", "keys", () => showKeys()],
  ["leave", "Leave", "\u21e7X", "close", () => askLeave(room.send, room.state)],
];
/** Phones get the small bar, so the table stays in sight. The word stands beside the button until it was used once. */
function talk() {
  $("nav-chat").classList.remove("new");
  try { localStorage.setItem("poker.talk", "used"); } catch { /* storage blocked: it stays */ }
  if (innerWidth < 900) room.talk.open(); else room.panel.toggle("chat");
}
for (const [id, label, key, pic, onclick] of NAV)
  $("top").querySelector("nav").append(el("button", { type: "button", id: `nav-${id}`, onclick, title: `${label} (${key})`, "aria-label": label },
    icon(pic), el("span", {}, label), el("i", { class: "dot", hidden: true })));
try { $("nav-chat").classList.toggle("new", !localStorage.getItem("poker.talk")); } catch { /* storage blocked */ }
const dot = (id, on) => { $(`nav-${id}`).lastChild.hidden = !on; };

const rules = () => { const s = room?.state; if (s) showRules([...s.table.games, ...(s.table.house ? ["blackjack", "baccarat"] : [])], (s.hand || s.house || s.table).game, (s.table.choice === "random" ? s.table.draw !== "game" : s.table.bomb > 0) || s.hand?.bomb, s.table.straddle, { ...s.table, double: (s.table.choice === "random" ? ["all", "double_bombs"].includes(s.table.draw) : s.table.double) || s.hand?.double }); };
$("game-i").onclick = (e) => { if (e.detail) $("game-i").blur(); rules(); }; // pressed, not by a key: no frame round it afterwards
$("game").onclick = () => { if (room?.state && canPick(room.state)) askPick(room.send, () => room.state); else rules(); };

function drawTop(s) {
  const [name, stakes, more] = $("game").children, t = s.table, drawing = room.choose.drawing(), chance = t.choice === "random" && t.games.length > 1;
  const id = drawing && s.hand && !s.hand.done || undrawn(t) && !s.hand && !s.house ? "random" : (s.hand || s.house || t).game; // the result on the table belongs to the hand before
  const say = (g, double = comesDouble(t, g)) => g === "drawmaha49" && innerWidth < 500 ? `Maha 49${double ? " ×2" : ""}` : innerWidth < 900 || canPick(s) || gameName(g, double).length > 20 ? shortName(g, double) : gameName(g, double); // notices stand right of it. On a phone the 49 would be cut off
  const flip = s.hand?.kind === "flip" && Math.max(...s.hand.log.map((e) => (e.type === "ante" ? e.amount : 0))); // who has fewer chips puts in less
  name.textContent = flip ? `Flip for ${num(flip)}` : say(id, s.hand ? s.hand.double : comesDouble(t, id));
  stakes.textContent = flip ? "" : `${num(t.stakes.small_blind)}/${num(t.stakes.big_blind)}`;
  const soon = !s.house && !drawing && t.game !== id, next = drawing ? id !== "random" && "random" : soon ? t.game : chance ? id !== "random" && "random" : t.choice === "off" && t.games.length > 1 && t.next_game !== t.game && t.next_game;
  more.textContent = next ? `${say(next)}${soon && t.drawn?.bomb ? ", bomb" : ""} ${!soon && t.hands_left > 1 ? `in ${t.hands_left} hands` : "next hand"}` : t.practice ? "Practice" : t.title;
  if (lastWords(s)) more.textContent = lastWords(s);
  $("game").classList.toggle("last", !!lastWords(s));
  const picks = canPick(s), mine = s.you.pick;
  if (picks && !next && !lastWords(s)) more.textContent = mine ? `${mine.always ? "Always" : "Next"}: ${shortName(mine.game, mine.double)}${mine.bomb ? ", bomb" : ""}` : "Pick your game";
  $("game").disabled = false;
  $("game").title = picks ? "Pick your game for when you get the button (N)" : "Rules (W)";
  $("nav-link").hidden = !!t.practice;
  $("nav-ledger").hidden = !!s.you.watching;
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
  dot("players", wants);
  dot("ledger", chips);
  dot("chat", room.panel.unread());
  document.title = (wants + chips ? `(${wants + chips}) ` : s.legal || s.house?.legal ? "Your turn: " : wantsBet(s) ? s.bid ? "Your bid: " : "Place your bet: " : s.choosing?.yours ? "Pick the game: " : "") + t.title;
}

$("panel").addEventListener("panel", () => {
  if (!room?.panel) return; // still being mounted
  const tab = room.panel.tab;
  if (innerWidth >= 1200) localStorage.setItem("poker.panel", tab ? "open" : "shut");
  for (const id of ["ledger", "chat", "players", "settings"]) $(`nav-${id}`).setAttribute("aria-expanded", tab === id);
  if (room.state) dot("chat", room.panel.unread());
});
$("shade").onclick = () => room?.panel.close();

function toggleReview(open = $("review").hidden) {
  $("review").hidden = !open;
  if (open && room.review.open) room.review.open();
}

// ---------- notices: they stand where nothing is played, and never move the table. Your own open rebuy is a line beside your seat (table.js) ----------

function noticesFor(s) {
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
  if (can("approve")) for (const r of s.requests || []) {
    if (r.replaces) continue;
    const line = !s.table.credit && r.limit > r.stack ? `, and asks for a credit line of ${num(r.limit)}` : "";
    const twin = s.people.find((p) => p.id === r.same_name_as), no = ["Decline", go("decline", { request: r.id }), "", "no"];
    const more = [r.note && `"${r.note}"`, r.back?.with ? "" : r.back ? `Was here before and left with ${num(r.back.stack)}.` : r.played_before && "Has played here before.",
      !r.back && r.near?.length && `Is it ${s.ledger.find((x) => x.person === r.near[0])?.name}, who left?`].filter(Boolean).join(" ");
    const approve = ["Approve", go("approve", { request: r.id }), "white", "yes"], who = r.watching ? `${r.name}, who is watching,` : r.name;
    if (r.watch && !twin) add(`r${r.id}`, `${r.name} wants to watch. ${more}`, no, approve);
    else if (r.refused) add(`r${r.id}`, `${r.name} asked for a seat already taken. ${twin?.name || "The player"} said it is not them.`, no, ["Look", () => room.panel.open("players"), "white"]);
    else if (r.wants_back && twin) add(`r${r.id}`, `${twin.name} wants their seat back, on another device.${can("kick") ? "" : ` Only ${host?.name} can give it.`}`, [`Not ${twin.name}`, no[1], "", "no"],
      can("kick") ? ["Give it back", () => askGiveSeat(send, r, twin), "white", "yes"] : ["Look", () => room.panel.open("players"), "white"]);
    else if (r.wants_back && !r.back?.with) add(`r${r.id}`, `${r.name} wants a seat back but has none. ${more}`, no, ["Look", () => room.panel.open("players"), "white"]);
    else if (twin) add(`r${r.id}`, `${r.name} wants to come in. ${twin.name} is already seated.`, no,
      can("kick") ? [`It is ${twin.name}`, () => askGiveSeat(send, r, twin), "white", "yes"] : ["Look", () => room.panel.open("players"), "white"]);
    else if (s.people.length > 5) add(`r${r.id}`, `${who} wants a seat. All 6 are taken.`, no);
    else add(`r${r.id}`, r.back?.with ? `${who} is back with ${r.back.waits ? "what they have left when the hand ends" : `${num(r.stack)}, what they left with`}${line}. ${more}` : `${who} wants a seat with ${num(r.stack)}${line}. ${more}`, no, approve);
  }
  for (const r of openRebuys(s))
    add(`b${r.person}`, `${r.name} asks for ${num(r.amount)} more chips${r.limit ? `, and a credit line of ${num(r.limit)}` : ""}.`, ["Decline", go("rebuy_answer", { person: r.person, ok: false }), "", "no"],
      ["Approve", go("rebuy_answer", { person: r.person, ok: true }), "white", "yes"]);

  for (const r of openBankrolls(s)) {
    const reply = (ok) => go("bankroll_answer", { person: r.person, ok, limit: r.limit });
    add(`t${r.person}`, bankrollAsk(r), ["Decline", reply(false), "", "no"], ["Approve", reply(true), "white", "yes"]);
  }

  const mine = (s.rebuys || []).find((r) => r.person === s.you.id);
  const inHand = dealtIn(s);
  if (me && !mine && !me.stack && !inHand && !rebuyBelow(s)) {
    const left = leftToBuy(s), amount = usualRebuy(s);
    if (left === 0) add("broke", `You are out of chips and at your own limit of ${num(s.you.limit)}.`, ["Change your limit", () => askBankroll(send, () => room.state)]);
    else if (can("rebuy")) add("broke", "You are out of chips.", ["Other amount", () => askRebuy(send, s)], [`Rebuy ${num(amount)}`, go("rebuy", { amount }), "white"]);
    else if (can("set_stack")) add("broke", "You are out of chips.", ["Set chips", () => room.panel.open("players"), "white"]);
    else add("broke", "You are out of chips. Ask the host for more.");
  }

  if (s.you.put_out && !inHand) add("out", `${s.you.put_out} sat you out.`); // "I'm back" is the big button below
  if (me?.away) add("away", inHand ? "You ran out of time. From the next hand you are away." : "You ran out of time, so you are away.");
  if (s.updating) add("update", midway(s) ? "Updating the site after this hand." : "Updating the site. The next hand comes in a moment.");
  const paused = () => (midway(s) || s.hand?.board.length || s.house) && add("paused", midway(s) ? "Pausing after this hand." : "The game is paused."); // else the felt says it
  if (s.you.watching) { if (s.table.status === "paused" && !s.last_round?.over) paused(); return out; } // the felt says what else the table waits for
  const now = room.clock.now();
  if (timeUp(s, now)) add("time", "It is time to leave, as you said.", ["Stay", go("leaving", { minutes: null })], ["Leave", () => askLeave(send, room.state), "white"]);
  clearTimeout(room.timeUp);
  if (me?.leaving > now) room.timeUp = setTimeout(() => room?.told && drawNotices(room.told), Math.min(me.leaving - now + 200, 2 ** 31 - 1));
  const ready = s.people.filter((p) => !p.left && !p.sitting_out && p.stack > 0).length, copy = !s.table.practice && ["Copy link", () => copyLink(code)];
  if (s.table.status === "waiting") {
    if (!can("settings")) { /* the felt says who we are waiting for */ }
    else if (ready < 2) out.length || add("alone", "Send friends the link. Starting needs 2 players.", ["Copy link", () => copyLink(code), "white"]);
    else add("start", `${ready} players are ready.`, copy, ["Start", go("start"), "white"]);
  } else if (s.last_round?.over && s.table.status === "paused") midway(s) || add("over", "The last round is over.", ["Settle up", () => showSettle(room.state)], can("start") && ["Play on", go("start")]);
  else if (s.table.status === "paused" && can("start")) add("paused", midway(s) ? "Pausing after this hand." : "The game is paused.", ["Resume", go("start"), "white"]);
  else if (s.table.status === "paused") paused();
  else if (s.table.status === "playing" && !s.table.practice && ready < 2 && !midway(s)) add("few", "Dealing needs 2 players with chips.", copy);
  const lines = room.first.get(s);
  if (lines) out.push({ key: "first", words: lines.join(" "), lines, actions: [], tap: () => { room.first.done(); drawNotices(room.told); } });
  return out;
}

function drawNotices(s) {
  const box = $("notices"), old = new Map([...box.children].map((n) => [n.id, n]));
  const news = room.news.line(s), list = [...noticesFor(s), ...(news ? [news] : [])];
  const nodes = list.map((n) => {
    const shape = JSON.stringify([n.words, n.actions.map((a) => a[0])]), id = `n-${n.key}`, was = old.get(id);
    if (was?.shape === shape) return was;
    const born = Date.now();
    const node = el("div", { class: "notice", id }, el("p", { title: n.words }, n.words), n.actions.length > 0 && el("div", {}, n.actions.map(([label, fn, cls = "", role]) =>
      // A second tap meant for the last notice must not land on the one that took its place.
      el("button", { type: "button", class: `btn ${cls}`, "data-role": role, onclick: (e) => { if (Date.now() - born > 400) fn(e); } }, label))));
    if (n.lines) { node.classList.add("first"); node.onclick = n.tap; node.firstChild.replaceWith(...n.lines.map((x) => el("p", {}, x))); }
    node.shape = shape;
    return node;
  });
  if (nodes.length !== box.children.length || nodes.some((n, i) => n !== box.children[i])) box.replaceChildren(...nodes);
  const more = list.slice(1).filter((n) => n.key !== "start" && n.key !== "first" && n.key !== "news").length; // people waiting, not our own Start button
  if (nodes[0]) nodes[0].dataset.more = more ? `${more} more` : "";
}

// ---------- the sealed deck: every card we can see is checked against the hash published before the deal ----------

const checked = new Map(); // hand, deck, position, card -> true or false
let checkedHand = "";
async function checkSeals(s) {
  const hand = s.hand || s.house && { ...s.house, seals: [s.house.seals], board: [...s.house.cards, ...Object.values(s.house.sides || {}).flat()], players: s.house.players.map((p) => ({ cards: p.hands.flatMap((x) => x.cards) })) };
  if (!hand?.seals?.length || !crypto.subtle) return;
  if (hand.hand !== checkedHand) { checked.clear(); checkedHand = hand.hand; }
  const cards = [...hand.board, ...hand.players.flatMap((p) => p.cards), ...Object.values(s.shown || {}).flat(), ...(s.rabbit?.cards || []), ...s.sweats.flatMap((x) => x.cards || []),
    ...[...(hand.dice?.thrown || []), ...(s.rabbit?.dice || [])].map((d) => ({ ...d, card: `d${d.n}`, deck: "die", seal: hand.dice.seals[d.i - 52] }))].filter((c) => c.card && c.salt); // Crayfish: sealed behind the 52 cards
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
  room.panel.setSeals(`${good} of ${keys.length} cards${hand.dice ? " and dice" : ""} you can see match the sealed deck.`);
  if (good < keys.length && !room.badSeal) { room.badSeal = true; drawNotices(room.told); }
}

// ---------- keys ----------

const KEYS = [
  ["Your action", [["F", "Fold"], ["C", "Check or call"], ["R", "Bet or raise, rabbit hunt after a hand"], ["Y", "Call any, before your turn"], ["1 to 5", "Bet sizes"], ["\u2190 \u2192", "Change the size"], ["Enter", "Type an exact size"], ["O", "Roll for it, on the last call"], ["1 2", "Answer when the table asks"], ["Swipe", "Flick your cards up to fold"], ["Tap", "Double-tap the felt to check"]]],
  ["Table", [["P", "Players"], ["L", "Ledger"], ["T", "Chat"], ["Q", "Emotes, then 1 to 8"], ["Shift T", "Throw something, then 1 to 8. \u2190 \u2192 change who"], ["Shift C", "Show your cards to somebody who folded, then Enter"], ["S", "Settings"], ["E", "Log"], ["V", "Appearance"], ["H", "Hand history"], ["I", "Copy the link"], ["W", "Rules of the games"], ["Esc", "Close"], ["?", "This list"]]],
  ["Dealer's choice", [["N", "Pick your game ahead of time"], ["1 to 9", "Pick the game"], ["R", "A random game"], ["← →", "Number of cards"], ["B", "Bomb or no bomb"], ["J K", "Be the bank: blackjack or baccarat"], ["Enter", "Deal"]]],
  ["You", [["Shift O", "Sit out, or back in"], ["Shift B", "Rebuy"], ["Shift F", "Start or propose a flip"], ["Shift M", "Move to another device"], ["Shift X", "Leave"]]],
  ["Hand history", [["\u2191 \u2193", "Hand above or below"], ["\u2190 \u2192", "Step by step"], ["F", "Filters"]]],
  ["Look and sound", [["M", "Sound on or off"], ["G B X", "Felt, card back, card style"], ["Shift G", "Felt colour"], ["D", "Two or four suit colours"], ["U", "Chips or big blinds"]]],
  ["Host", [["Shift A", "Approve the first request"], ["Shift D", "Decline it"], ["Shift S", "Start, pause or resume"]]],
];
function showKeys() {
  const d = dialog("Keys", el("div", { class: "keys" }, KEYS.map(([name, keys]) => el("section", {}, el("h3", {}, name),
    el("dl", {}, keys.flatMap(([k, words]) => [el("dt", {}, el("kbd", {}, k)), el("dd", {}, words)]))))));
  d.classList.add("broad");
}

const PLAIN = { p: () => room.panel.toggle("players"), l: () => room.state?.you.watching || room.panel.toggle("ledger"), t: () => room.panel.open("chat"), s: () => room.panel.toggle("settings"), q: () => room.talk.open(),
  e: () => room.panel.toggle("log"), v: () => room.panel.look(), h: () => toggleReview(), i: () => room.state?.table.practice || copyLink(code), n: () => $("game").click(), w: rules, "?": showKeys };
const press = (role) => $("notices").querySelector(`[data-role=${role}]`)?.click();
const can = (c) => room.state?.you.can.includes(c);
const SHIFT = {
  t: () => room.throws.open?.(), c: () => room.throws.offer?.(),
  a: () => press("yes"), d: () => press("no"),
  o: () => can("sit_out") && run(room.send(room.state.people.find((p) => p.id === room.state.you.id)?.sitting_out ? "sit_in" : "sit_out")),
  f: () => can("flip_start") && askFlip(room.send, () => room.state, room.throws.aimed?.()),
  b: () => can("rebuy") && askRebuy(room.send, room.state),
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
  if (!e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat && (e.key === "Escape" || !typing(e.target)) && (room.talk.key(e) || room.throws.key?.(e))) { e.preventDefault(); e.stopImmediatePropagation(); return; }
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
  tell("Taking your seat", "One moment.");
  for (let i = 0; ; i++) {
    try {
      await post(code, "move", { secret });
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
