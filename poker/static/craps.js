// The craps page of a table: /t/CODE/craps. The rules and the money are poker/craps.py. This page draws `state.craps`, and what `state.you.craps` says is possible.
// Every total from 2 to 12 has its place and says what it does to you on the next roll. A tap puts the chosen amount there, the next tap takes it down.
import { mountBeside, tableLink } from "./beside.js";
import { EDGE, HARD, NUMBERS, SETS, add, call, flat, flatMost, nameOf, net, pays, price, sleeps, sum, tells, wire } from "./crapsbets.js";
import { mountDice, THROW } from "./crapsdice.js";
import { pips } from "./die.js";
import { calm } from "./looks.js";
import { amount, keys, num, signed } from "./money.js";
import { button, dialog, el, run, text, why } from "./panel.js";
import { snd } from "./sound.js";
import { art } from "./table.js";

const WORDS = { craps_full: "The bank cannot cover all of that.", illegal: "That bet is not possible now.", not_your_turn: "Somebody else has the dice.", own_limit: "That is past your own limit. You can change it in the ledger.", stale: "Too late, the dice were thrown. Nothing changed." };
const roomy = matchMedia("(min-width: 1100px) and (min-height: 600px), (min-width: 700px) and (min-height: 900px)"); // the rare bets have a place of their own there, see craps.css

let s = null, busy = 0, stake = 0, off = false, want = {}, note = "", noted = 0, mineBefore = false, undo = [], said = null, over = null, told = 0;
const keep = { get(k) { try { return localStorage[k]; } catch { return null; } }, set(k, v) { try { localStorage[k] = v; } catch { /* no storage */ } } };

// ---------- what always stays ----------
const { body, send, clock } = mountBeside(document.getElementById("craps"), { title: "Crapless craps", rules: showRules, onState, onOnline: (on) => { off = !on; if (!busy) draw(); }, refused: "Craps is for people at the table." });

const spots = {}, svg = (html) => { const e = document.createElement("template"); e.innerHTML = html; return e.content.firstChild; };
/** One place to bet. `keys`: the bets that lie there, the first is what a tap makes. */
function spot(keys, cls, ...inside) {
  const x = { key: keys[0], keys, has: el("span", { class: "has" }), tells: el("small"), who: el("span", { class: "who" }) };
  x.node = el("button", { type: "button", class: `spot ${cls}` }, inside, x.has, x.tells, x.who);
  hold(x);
  spots[x.key] = x;
  return x;
}
const numbers = NUMBERS.map((n) => {
  const x = spot([`n${n}`, `c${n}`, `o${n}`], "num", el("b", {}, n));
  x.n = n;
  x.node.classList.toggle("tens", n > 9);
  return x;
});
const pass = spot(["pass"], "area pass", el("b", {}, "PASS LINE")), odds = spot(["odds"], "area odds", el("b", {}, "ODDS"));
const come = spot(["come"], "rare", el("b", {}, "COME")), field = spot(["field"], "rare", el("b", {}, "FIELD")), seven = spot(["seven"], "rare", el("b", {}, "ANY SEVEN"));
const hard = HARD.map((n) => spot([`h${n}`], "rare", el("span", { class: "pair2" }, svg(pips(n / 2)), svg(pips(n / 2)))));
const bonus = Object.keys(SETS).map((k) => spot([k], "rare", el("b", {}, nameOf(k)), el("span", { class: "made" }, k === "all" ? el("i") : SETS[k].map((n) => el("i", { "data-n": n }, n)))));

const band = el("div", { class: "band" }, el("b", {}, "7"), el("span"));
const stage = el("div", { class: "stage ptable" }), words = el("p", { class: "said", role: "status" }), puck = el("span", { class: "puck" }), rolls = el("p", { class: "rolls" });
const goal = el("p", { class: "goal" }), onoff = el("button", { type: "button", class: "onoff", role: "switch", "aria-label": "Your numbers count on the first roll of a round", onclick: () => command("craps_on", { on: !s.you.craps.on }, true) }, el("span"), el("i"));
const more = el("button", { type: "button", class: "spot area more", onclick: () => { keep.set("crapsMore", isOpen() ? "" : 1); arrange(); draw(); } }, el("span"), el("span", { class: "has" }));
stage.append(el("i", { class: "size" }), words, rolls, puck);
const nums = el("div", { class: "nums" }, numbers.slice(0, 5).map((x) => x.node), band, numbers.slice(5).map((x) => x.node));
const rare = el("div", { class: "rares" }, el("div", {}, come.node, field.node, seven.node), el("div", {}, hard.map((x) => x.node)), el("div", {}, bonus.map((x) => x.node)));
const cloth = el("div", { class: "cloth" }, stage, el("div", { class: "say" }, goal, onoff), el("div", { class: "pan" }, nums, rare), el("div", { class: "low" }, pass.node, odds.node, more));

const purse = el("p", { class: "purse" }), go = el("div", { class: "go" }), bankside = el("div", { class: "bankside" }), crowd = el("div", { class: "crowd" }), air = el("div", { class: "air", "aria-hidden": "true" });
const own = el("input", { type: "text", autocomplete: "off", maxlength: 10, "aria-label": "How much to bet", onfocus: () => own.select(), oninput: () => { const n = amount(own.value); if (n >= 1) { stake = Math.min(n, s.craps.max_bet); drawBets(); } }, onblur: () => setStake(stake), onkeydown: (e) => { if (e.key === "Enter") own.blur(); } });
const chip = el("span", { class: "chip" }), back = button("Undo", undoLast, "back"), part = (words, name, f) => el("button", { type: "button", "aria-label": name, onclick: () => setStake(f()) }, words);
const stakes = el("div", { class: "stakes" }, el("label", {}, el("span", {}, "Bet"), chip, own), back, part("½", "Half", () => Math.floor(stake / 2)), part("2×", "Double", () => stake * 2), part("Max", "The most on a bet", () => s.craps.max_bet));
const quick = { same: button("Same bets", sameBets), all: button("All numbers", allNumbers), down: button("Take all down", takeDown, "quiet") }, quicks = el("div", { class: "quick" }, Object.values(quick));
const board = el("div", { class: "cr" }, cloth, el("div", { class: "desk" }, purse, crowd, stakes, quicks, bankside, go));
const door = el("div", { class: "door" }), dice = mountDice(stage);

const isOpen = () => !!keep.get("crapsMore");
/** The rare bets: under the others where there is room, else in place of the numbers. */
function arrange() {
  const on = isOpen();
  board.classList.toggle("open", on);
  nums.inert = on && !roomy.matches;
  rare.inert = !on;
  text(more.firstChild, on ? (roomy.matches ? "Fewer bets" : "Numbers") : "More bets");
  more.setAttribute("aria-expanded", String(on));
  closeTune();
  over = null; // what is gone from under the mouse does not say so itself
  if (dice.lie && !busy) dice.clear(); // the stage may be of another size now
}

// ---------- state ----------
const isBank = () => s.craps?.bank === s.you.id, idle = () => isBank() || !!s.you.watching;
const served = (x = s) => flat(x.craps?.people.find((p) => p.person === x.you.id)?.bets), mine = () => { const f = { ...served(), ...want }; for (const k in f) if (!f[k]) delete f[k]; return f; };
const everybody = (x = s) => x.craps.people.reduce((f, p) => add(f, flat(p.bets)), {}), most = () => flatMost(s.you.craps?.most);

function onState(next) {
  const old = s, g = next.craps, last = g?.last, same = old?.craps?.game === g?.game, rolled = same && last && last.roll !== old.craps.last?.roll;
  s = next;
  if (!same) { want = {}; undo = []; note = ""; said = null; clearTimeout(told); clearTimeout(busy); busy = 0; board.classList.remove("flying"); air.replaceChildren(); dice.clear(); recall(); }
  if (rolled) {
    remember(old, last);
    want = {}; undo = []; note = "";
    closeTune();
    clearTimeout(busy); busy = 0;
    air.replaceChildren();
    said = outcome(last);
    clearTimeout(told);
    told = setTimeout(() => { said = null; draw(); }, 3600); // then the next roll is what counts
    if (document.hidden || calm.matches || body.firstChild !== board) dice.clear();
    else {
      dice.lay(last.dice, `${g.game} ${last.roll}`, true);
      text(words, "");
      lit();
      stage.classList.remove("ready");
      board.classList.add("flying");
      busy = setTimeout(() => { busy = 0; landed(old); }, THROW);
    }
  }
  if (!busy) draw();
}

// What I had in the last round, for "Same bets": all that lay there at a throw, since the line was last decided.
let round = {}, before = {};
const store = () => `craps ${s.craps?.game}`;
function recall() { round = {}; before = {}; try { ({ round = {}, before = {} } = JSON.parse(sessionStorage.getItem(store())) || {}); } catch { /* none */ } }
function remember(old, last) {
  for (const [k, n] of Object.entries(served(old))) if (!/^[co]\d/.test(k)) round[k] = Math.max(n, round[k] || 0);
  if (!last.point && sum(round)) { before = round; round = {}; }
  try { sessionStorage.setItem(store(), JSON.stringify({ round, before })); } catch { /* full */ }
}

// ---------- bets ----------
const say = (x) => { note = x; clearTimeout(noted); noted = setTimeout(() => { note = ""; if (!busy) draw(); }, 3500); if (busy) text(words, x); else draw(); };
async function command(type, more, bare) {
  try { await send(type, bare ? more : { game: s.craps.game, ...more }); return true; } catch (e) { if (e.message !== "closed") say(WORDS[e.message] || why(e)); return false; }
}
/** Nothing can be bet while the dice are in the air. It says so, and nothing is lost. */
function shut() {
  const g = s.craps;
  if (!g || g.over) return true;
  if (busy) { say("The dice are in the air."); return true; }
  if (idle()) { if (!isBank()) say("To bet, take a seat at the poker table."); return true; }
  return false;
}
/** `L`: {key: all of that bet from now on}. Together or not at all. */
async function put(L, undoing = false) {
  const have = mine(), entries = Object.entries(L).filter(([k, n]) => n !== (have[k] || 0));
  if (!entries.length) return;
  const was = Object.fromEntries(entries.map(([k]) => [k, have[k] || 0]));
  if (!undoing) undo.push(was);
  for (const [k, n] of entries) want[k] = n;
  note = "";
  draw();
  const at = s.craps.roll, ok = await command("craps_bets", { roll: at, bets: entries.map(([k, n]) => wire(k, n)) });
  if (!ok && !undoing && s.craps?.roll === at) undo = undo.filter((x) => x !== was);
  for (const [k, n] of entries) if (want[k] === n) delete want[k];
  if (!busy) draw();
}
function tap(x) {
  if (shut()) return;
  const g = s.craps, k = x.key, have = mine(), top = most()[k], has = have[k] || 0;
  if (k === "odds") return fullOdds(have);
  if (k === "pass" && g.point) return say(has ? `This bet stays until ${g.point} or 7.` : `Opens again after ${g.point} or 7.`);
  if (k === "come" && !g.point) return say("Come opens once there is a point.");
  if (SETS[k] && g.made.length) return say(has ? "This bet stays until it is won or a 7 comes." : "Opens again after the next 7.");
  const next = Math.min(stake, top ?? 0);
  if (!next && !has) return say(s.you.craps.left === 0 ? WORDS.own_limit : "The bank cannot cover more there.");
  put({ [k]: next === has ? 0 : next || 0 });
}
/** Full odds behind the line and every come bet, in one press. The next press takes them down. */
function fullOdds(have) {
  const m = most(), at = Object.keys(m).filter((k) => /^o/.test(k) && m[k] !== null), short = at.filter((k) => m[k] > (have[k] || 0));
  if (!at.length) return say(s.craps.point ? "Odds go behind a Pass Line bet, made before the point." : "Odds open once there is a point.");
  put(Object.fromEntries((short.length ? short : at).map((k) => [k, short.length ? m[k] : 0])));
}
function allNumbers() {
  if (shut()) return;
  const have = mine(), m = most();
  put(Object.fromEntries(NUMBERS.map((n) => `n${n}`).map((k) => [k, Math.max(have[k] || 0, Math.min(stake, m[k] || 0))])));
}
/** What is missing now of the bets of my last round, as far as it can be bet at this moment. */
function missing() {
  const have = mine(), m = most(), L = {};
  for (const [k, n] of Object.entries(before)) { const to = Math.min(n, m[k] ?? 0); if (to > (have[k] || 0)) L[k] = to; }
  return L;
}
function sameBets() { if (!shut()) put(missing()); }
function undoLast() { if (!shut() && undo.length) put(undo.pop(), true); }
const loose = () => { const m = most(); return Object.keys(mine()).filter((k) => (m[k] ?? null) !== null); };
function takeDown() { if (!shut()) put(Object.fromEntries(loose().map((k) => [k, 0]))); }
const roll = () => command("craps_roll", { roll: s.craps.roll });
function setStake(n) {
  stake = Math.max(1, Math.min(n || 1, s.craps?.max_bet || 1));
  keep.set("crapsStake", stake);
  own.value = num(stake);
  drawBets();
}

// ---------- a bet held down: what it is, and any other amount ----------
let box = null;
function hold(x) {
  let timer = 0, held = false;
  const stop = () => clearTimeout(timer), open = () => { held = true; tune(x); };
  x.node.onpointerdown = (e) => { held = false; stop(); if (!e.button) timer = setTimeout(() => { timer = setTimeout(open, 30); }, 450); /* twice, so that a slow page hears a finger that is up already first */ };
  x.node.onpointerup = x.node.onpointercancel = stop;
  x.node.onpointerenter = (e) => { if (e.pointerType === "mouse") { over = x; drawGoal(); } };
  x.node.onpointerleave = () => { stop(); if (over === x) { over = null; drawGoal(); } };
  x.node.oncontextmenu = (e) => { e.preventDefault(); stop(); if (!held) open(); };
  x.node.onclick = () => { if (held) held = false; else tap(x); };
  x.node.onkeydown = (e) => { if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); const L = x.keys.filter((k) => loose().includes(k)); if (L.length && !shut()) put(Object.fromEntries(L.map((k) => [k, 0]))); } };
}
function closeTune() { if (!box) return; const x = box.of, inside = box.contains(document.activeElement); box.remove(); box = null; if (inside) x.node.focus({ preventScroll: true }); }
function tune(x) {
  if (!s.craps || busy) return;
  closeTune();
  box = el("div", { class: "tune", role: "dialog", "aria-label": nameOf(x.key, s.craps.point) });
  box.of = x;
  body.append(box);
  drawTune();
  const r = x.node.getBoundingClientRect(), b = box.getBoundingClientRect(), up = r.top - b.height - 8;
  box.style.left = `${Math.max(8, Math.min(innerWidth - b.width - 8, r.left + r.width / 2 - b.width / 2))}px`;
  box.style.top = `${up > 48 ? up : Math.max(48, Math.min(innerHeight - b.height - 8, r.bottom + 8))}px`;
  (box.querySelector("button:not(:disabled)") || box).focus({ preventScroll: true });
}
function drawTune() {
  const x = box.of, have = mine(), m = most(), g = s.craps, at = document.activeElement?.dataset?.do, k0 = x.key;
  const rows = idle() ? [] : x.keys.filter((k, i) => (i ? have[k] || k[0] === "o" && have[`c${k.slice(1)}`] : have[k] || m[k]));
  const has = have[k0] || (k0 === "odds" ? m.odds : Math.min(stake, SETS[k0] ? g.max_bonus : stake)) || stake;
  box.replaceChildren(el("h2", {}, nameOf(k0, g.point)), el("p", {}, tells(k0, has, g.point, num)), alsoOn(x).length ? el("p", {}, `Bets here: ${alsoOn(x).map(([name, n]) => `${name} ${num(n)}`).join(", ")}.`) : "", ...rows.map((k) => {
    const n = have[k] || 0, top = m[k], name = nameOf(k, g.point), by = k[0] === "o" ? Math.max(1, Math.round((top || 1) / 3)) : stake;
    const change = (to, sign, dead) => el("button", { type: "button", class: "btn", "data-do": k + sign, "aria-label": `${sign === "+" ? "More" : "Less"} on ${name}`, disabled: dead, onclick: () => { if (!shut()) put({ [k]: to }); } }, sign === "+" ? "+" : "\u2212");
    return el("div", { class: "one" }, el("span", {}, k === k0 && k[0] === "n" ? "Bet" : name), (top ?? null) === null ? [el("b", {}, num(n)), el("small", {}, "stays")] : [change(Math.max(0, n - by), "-", !n), el("b", {}, num(n)), change(Math.min(top, n + by), "+", !(top > n))]);
  }));
  box.tabIndex = -1;
  if (at) (box.querySelector(`[data-do="${at}"]:not(:disabled)`) || box).focus({ preventScroll: true });
}
addEventListener("pointerdown", (e) => { if (box && !box.contains(e.target)) closeTune(); }, true);

// ---------- the roll: the dice, then what they did, one thing after another ----------
const near = (k) => { const m = /^[co](\d+)$/.exec(k); return m ? spots[`n${m[1]}`] : spots[k]; };
const mid = (node) => { const r = node.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
/** Where chips of this bet lie. What is out of sight is behind "More bets". */
function lies(k) {
  const x = near(k), e = x.has;
  return mid(x.node.closest("[inert]") ? more : e.firstElementChild || x.node);
}
const spotAt = ([x, y]) => `translate(${x}px,${y}px) translate(-50%,-50%)`, SLIDE = "cubic-bezier(.3,.1,.2,1)";
function fly(n, from, to, at, ms, words) {
  const e = el("span", { class: "ghost" }, art.chip(n), words && el("b", {}, words));
  air.append(e);
  e.animate([{ transform: spotAt(from) }, { transform: spotAt(to) }], { delay: at, duration: ms, easing: SLIDE, fill: "both" });
  return e;
}
const gone = (e, at) => e.animate([{ opacity: 1 }, { opacity: 0 }], { delay: at, duration: 120, fill: "forwards" }).finished.then(() => e.remove(), () => {});

function landed(old) {
  board.classList.remove("flying");
  const last = s.craps?.last;
  if (!last || s.craps.over || !s.table.craps) return draw();
  const all = idle(), was = all ? everybody(old) : served(old), who = last.people.filter((p) => all || p.person === s.you.id), total = last.dice[0] + last.dice[1];
  const [won, lost, home] = ["won", "lost", "back"].map((k) => who.reduce((f, p) => add(f, flat(p[k])), {})), now = all ? everybody() : served();
  const places = Object.fromEntries(Object.keys({ ...was, ...won }).map((k) => [k, lies(k)]));
  const up = cloth.getBoundingClientRect(), far = [up.left + up.width / 2, up.top], near1 = mid(purse), theirs = isBank() ? near1 : far, ours = isBank() ? far : near1; // the bank stands across the table
  draw();
  lit(won, total);
  let i = 0;
  for (const [k, n] of Object.entries(lost)) { const at = 150 + 30 * i++; gone(fly(n, places[k], theirs, at, 380), at + 330); }
  const paid = i ? 620 : 200;
  if (was.come && !lost.come && !won.come) { // it goes to its number
    const x = spots[`n${total}`];
    gone(fly(was.come, places.come, mid(x.node.closest("[inert]") ? more : x.has), 150, 420), 560);
    if (!was[`n${total}`]) x.has.animate([{ opacity: 0 }, { opacity: 0 }], { duration: 560 });
  }
  i = 0;
  for (const [k, n] of Object.entries(won)) {
    const to = [places[k][0], places[k][1] - 6], at = paid + 40 * i++, e = fly(n, theirs, to, at, 360, signed(isBank() ? -n : n));
    e.animate([{ opacity: 0 }, { opacity: 0 }], { duration: at });
    e.animate([{ transform: spotAt(to) }, { transform: spotAt(ours) }], { delay: paid + 900, duration: 380, easing: "cubic-bezier(.4,0,.6,1)", fill: "forwards" });
    gone(e, paid + 1180);
  }
  for (const [k, n] of Object.entries(was)) if (!lost[k] && !now[k] && (won[k] || home[k])) gone(fly(n, places[k], ours, paid + 900, 380), paid + 1180); // the bet itself comes back
  if (i && !all) setTimeout(() => snd.call(0.5, 0.9), paid + 60);
  setTimeout(() => { if (s.craps?.last?.roll === last.roll) lit(); }, paid + 1300);
}
/** Lights what won, and the number that came. */
function lit(won = {}, n = 0) {
  const win = new Set(Object.keys(won).map(near));
  for (const x of Object.values(spots)) { x.node.classList.toggle("won", win.has(x)); x.node.classList.toggle("hit", x.n === n && n > 0); }
  band.classList.toggle("hit", n === 7);
  more.classList.toggle("won", rare.inert && [...win].some((x) => rare.contains(x.node)));
}

// ---------- drawing ----------
const nameOfPerson = (id) => s.people.find((p) => p.id === id)?.name || "Somebody";
/** An amount for a small place: 100,000 is 100k. The full one is in the name of the spot. */
function short(n) {
  const t = num(n);
  if (t.length <= 5) return t;
  const v = Number(t.replace(/,/g, "")), k = (by, z) => `${Math.floor(v / by * 10) / 10}${z}`;
  return Math.abs(v) >= 1e6 ? k(1e6, "M") : Math.abs(v) >= 1000 ? k(1000, "k").replace(/^(\d\d+)\.\d/, "$1") : String(Math.floor(v));
}
function drawHas(e, n, asleep) {
  const shape = `${n} ${!!asleep}`;
  if (e.shape === shape) return;
  e.shape = shape;
  e.replaceChildren(...(n ? [asleep ? el("em", {}, "OFF") : art.chip(n), el("span", {}, short(n))] : []));
}
function draw() {
  if (!s) return;
  const g = s.craps;
  if (!s.table.craps || !g || g.over) return drawDoor();
  if (board.parentNode !== body) { body.replaceChildren(board, air); arrange(); lit(); }
  if (!stake || stake > g.max_bet) { const kept = +keep.get("crapsStake"); stake = Math.min(kept >= 1 ? kept : s.table.stakes.big_blind, g.max_bet); own.value = num(stake); own.inputMode = keys(); }
  const last = g.last;
  board.classList.toggle("rest", idle());
  if (!dice.lie) dice.lay(last ? last.dice : [5, 3], `${g.game} ${last?.roll}`, false);
  stage.classList.toggle("ready", !last); // nobody has thrown them yet
  drawPuck(g);
  const L = (g.rolls || []).map((r) => r.dice[0] + r.dice[1]).reverse();
  if (rolls.shape !== `${L}`) { rolls.shape = `${L}`; rolls.replaceChildren(...L.map((n) => el("i", { class: n === 7 ? "seven" : "" }, n))); rolls.setAttribute("aria-label", `Last rolls, newest first: ${L.join(", ")}`); }
  drawBets();
  drawGo(g);
}
/** The others with a bet on this place, and how much. */
const alsoOn = (x) => s.craps.people.filter((p) => p.person !== s.you.id).map((p) => { const f = flat(p.bets); return [p.name, x.keys.reduce((a, q) => a + (f[q] || 0), 0)]; }).filter((p) => p[1]);
/** Everything that depends on what lies on the table and on the chosen amount. */
function drawBets() {
  const g = s?.craps;
  if (!g || g.over || busy || board.parentNode !== body) return;
  const rest = idle(), bank = isBank(), have = rest ? everybody() : mine(), m = most(), on = !!s.you.craps?.on, total = sum(have);
  const nets = {};
  // A number says what the bets on it bring, and the point what the line brings with its odds. The 7 is about everything.
  const about = (f, n) => (n === 7 ? f : Object.fromEntries(Object.entries(f).filter(([k]) => /^[nco]\d/.test(k) ? +k.slice(1) === n : g.point === n && (k === "pass" || k === "odds"))));
  for (let n = 2; n <= 12; n++) nets[n] = bank ? -g.people.reduce((x, p) => x + net(about(flat(p.bets), n), g.point, p.bets.on, n, g.made), 0) || 0 : rest ? 0 : net(about(have, n), g.point, on, n, g.made);
  text(words, off ? "No connection. Your bets stay." : note || said || (g.point ? `The point is ${g.point}` : !g.shooter ? "New round" : g.shooter === s.you.id ? "Your roll" : `${nameOfPerson(g.shooter)} rolls`));
  for (const x of Object.values(spots)) drawSpot(x, g, have, m, rest, on, nets);
  drawBand(g, nets[7], total, rest, have, on);
  const away = [come, field, seven, ...hard, ...bonus].reduce((n, x) => n + (have[x.key] || 0), 0);
  drawHas(more.lastChild, rare.inert ? away : 0);
  const sleepy = !rest && !g.point && Object.keys(have).some(sleeps);
  onoff.hidden = !sleepy;
  puck.classList.toggle("gone", sleepy); // two things that say OFF are one too many
  text(onoff.firstChild, on ? "Numbers are on: a 7 takes them" : "Numbers are off: no win, no loss");
  onoff.setAttribute("aria-checked", String(on));
  drawGoal(g, have, nets, total, rest, bank, on);
  drawPurse(g, total, bank, rest);
  drawCrowd(g);
  stakes.hidden = quicks.hidden = rest;
  bankside.hidden = !bank;
  if (bank) drawBank(g, g.last);
  else if (!rest) {
    if (chip.shape !== stake) { chip.shape = stake; chip.replaceChildren(art.chip(stake)); }
    back.classList.toggle("none", !undo.length);
    back.disabled = off || !undo.length;
    quick.same.disabled = off || !Object.keys(missing()).length;
    quick.all.disabled = off || !NUMBERS.some((n) => Math.min(stake, m[`n${n}`] || 0) > (have[`n${n}`] || 0));
    quick.down.disabled = off || !loose().length;
  }
  if (box) drawTune();
}
function outcome(last) {
  if (!last) return "";
  const own = last.people.find((p) => p.person === s.you.id), n = isBank() ? last.bank : own?.net || 0;
  const all = (k) => (isBank() ? last.people : own ? [own] : []).reduce((a, p) => a + sum(flat(p[k])), 0), [won, lost] = isBank() ? [all("lost"), all("won")] : [all("won"), all("lost")];
  return call(last) + (won && lost ? `. Won ${num(won)}, lost ${num(lost)}` : n ? `. You ${n > 0 ? "win" : "lose"} ${num(Math.abs(n))}` : "");
}
const setTells = (x, words, cls) => { text(x.tells, words); if (x.tells.className !== cls) x.tells.className = cls; };
function drawSpot(x, g, have, m, rest, on, nets) {
  const k = x.key, n = have[k] || 0, line = x.n ? have[x.keys[1]] || 0 : 0, behind = x.n ? have[x.keys[2]] || 0 : 0, asleep = !rest && !g.point && !on && sleeps(k);
  const open = !rest && (m[k] ?? null) !== null || !rest && k === "odds" && Object.keys(m).some((q) => /^o\d/.test(q));
  drawHas(x.has, n + line + behind, asleep && !line); // a come bet and its odds count into its number, holding it lists them
  if (x.n) {
    const w = nets[x.n], point = g.point === x.n;
    x.node.classList.toggle("point", point);
    setTells(x, w ? signed(w).length > 6 ? (w > 0 ? "+" : "\u2212") + short(Math.abs(w)) : signed(w) : rest || n + line ? "" : `bet ${short(stake)}\nwin ${short(pays(k, stake))}`, w > 0 ? "up" : w < 0 ? "down" : "");
  } else {
    const a = k === "odds" ? m.odds || 0 : SETS[k] ? Math.min(stake, g.max_bonus) : stake;
    setTells(x, n || rest || !open || !a ? "" : k === "pass" || k === "odds" ? `bet ${short(a)}, win ${short(pays(k === "odds" ? `o${g.point}` : k, a))}` : `wins ${short(pays(k, a))}`, "");
  }
  if (SETS[k]) for (const i of x.node.querySelectorAll(".made i")) if (i.dataset.n) i.classList.toggle("yes", g.made.includes(+i.dataset.n)); else text(i, `${g.made.length} of 10`);
  x.node.classList.toggle("on", n + line > 0);
  x.node.classList.toggle("dim", !open && !n && !rest);
  x.node.classList.toggle("next", k === "pass" && !rest && !g.point && !have.pass);
  x.node.setAttribute("aria-disabled", String(!open));
  const others = rest ? [] : alsoOn(x);
  const shape = others.join("|") + roomy.matches + innerWidth;
  if (x.whose !== shape) { x.whose = shape; x.who.replaceChildren(...(others.length ? [el("i", {}, art.chip(others.reduce((a, o) => a + o[1], 0)), [...others[0][0]].slice(0, k === "pass" && x.node.clientWidth > 250 ? 8 : !roomy.matches ? 2 : innerWidth < 1300 ? 3 : 6).join("") + (others.length > 1 ? "+" : ""))] : [])); }
  const label = `${nameOf(k, g.point)}${k === "odds" ? (g.point ? `, pays ${price(`o${g.point}`)}` : "") : `, pays ${price(k)}`}${n ? `, ${rest ? "bets of" : "you have"} ${num(n)}` : ""}${n && asleep ? ", off this roll" : ""}${line ? `, come bet ${num(line)}${behind ? ` with odds ${num(behind)}` : ""}` : ""}${x.n && g.point === x.n ? ", the point" : ""}${others.map(([p, a]) => `, ${p} ${num(a)}`).join("")}`;
  if (x.label !== label) { x.label = label; x.node.setAttribute("aria-label", label); }
}
function drawBand(g, w, total, rest, have) {
  const e = band.lastChild, all = w < 0 && -w === total;
  e.className = w > 0 ? "up" : w < 0 ? "down" : "";
  const parts = w ? [w > 0 ? "wins " : all ? "loses all " : "loses ", band.clientWidth < 80 ? short(Math.abs(w)) : num(Math.abs(w))] : g.point ? ["ends the round", ""] : [band.clientWidth < 80 ? "wins the line" : "wins the Pass Line", ""];
  if (e.shape !== `${parts}`) { e.shape = `${parts}`; e.replaceChildren(el("span", {}, parts[0]), el("b", {}, parts[1])); }
}
/** One line for what to hope for now. *8* is gold, !7! is red. Under a mouse it tells about the bet it is on. */
let hope = "";
function drawGoal(g, have, nets, total, rest, bank, on) {
  if (g) {
    const sleepy = !onoff.hidden, w7 = nets[7], seven = w7 < 0 ? ` !7! loses ${-w7 === total ? "all " : ""}${num(-w7)}.` : w7 > 0 ? ` *7* wins ${num(w7)}.` : "", awake = Object.keys(have).some((k) => /^[nco]\d/.test(k)) && (g.point || on);
    hope = g.last?.back && !rest && g.last.people.some((p) => p.person === s.you.id) ? "The bank is low on chips: some of your bets came back." : bank ? (total ? (w7 > 0 ? `*7* brings you ${num(w7)}.` : w7 < 0 ? `!7! costs you ${num(-w7)}.` : "Their numbers are off this roll.") : "Nobody has bet yet.")
      : rest ? (g.point ? `${g.point} wins the Pass Line, 7 loses it.` : "7 wins the Pass Line, any other number becomes the point.")
      : !g.point ? (have.pass ? `*7* wins ${num(nets[7] > 0 ? nets[7] : have.pass)}. Any other number ${sleepy ? "sets the" : "becomes your"} point.` : sleepy ? "Bet the Pass Line to roll." : "Bet the Pass Line. *7* wins at once, any other number must come again before a 7.")
      : have.pass ? `*${g.point}* wins ${num(nets[g.point])}${awake ? ", gold numbers win too" : ""}.${seven}`
      : total ? `Gold numbers win.${seven}` : "Bet a number: it wins each time it comes, until a 7.";
  }
  if (!s?.craps || s.craps.over) return;
  goal.classList.toggle("later", !!said && /\d$/.test(said) && !over && !busy);
  const x = over, a = x && (mine()[x.key] || (x.key === "odds" ? most().odds : SETS[x.key] ? Math.min(stake, s.craps.max_bonus) : stake) || stake), words = x && !busy ? tells(x.key, a, s.craps.point, num) : hope;
  if (goal.shape === words) return;
  goal.shape = words;
  goal.replaceChildren(...words.split(/([*!]\d+[*!])/).map((t) => (/^[*!]\d/.test(t) ? el("b", { class: t[0] === "*" ? "up" : "down" }, t.slice(1, -1)) : t)));
}
function drawPuck(g) {
  const to = g.point ? spots[`n${g.point}`].node : stage;
  text(puck, g.point ? "ON" : "OFF");
  puck.classList.toggle("up", !!g.point);
  if (puck.parentNode === to) return;
  const from = puck.isConnected && puck.getBoundingClientRect();
  to.append(puck);
  if (!from?.width || calm.matches || nums.inert) return;
  const r = puck.getBoundingClientRect(), dx = from.left + from.width / 2 - r.left - r.width / 2, dy = from.top + from.height / 2 - r.top - r.height / 2;
  puck.animate([{ translate: `${dx}px ${dy}px` }, { translate: "0 0" }], { duration: 420, easing: SLIDE });
}
function drawPurse(g, total, bank, rest) {
  const n = bank ? g.fund - g.put : s.ledger?.find((r) => r.person === s.you.id)?.beside?.craps || 0, left = s.you.craps?.left;
  const stand = n ? [`You are ${n > 0 ? "up" : "down"}`, num(Math.abs(n))] : ["You are", "even"];
  const L = bank ? [stand, ["You can still pay", num(g.fund)]] : [["In bets", num(total)], ...(s.you.watching ? [] : [stand]), (left ?? null) === null || rest ? ["Bank", g.bank_name] : ["Left to bet", num(left)]];
  if (purse.shape !== `${L}`) { purse.shape = `${L}`; purse.replaceChildren(...L.map(([a, b]) => el("span", {}, `${a} `, el("b", {}, b)))); }
}

/** On a wide window: who else plays, and how much lies there for them. */
function drawCrowd(g) {
  const L = g.people.filter((p) => p.person !== s.you.id).map((p) => [p.name, sum(flat(p.bets))]).filter((p) => p[1]).sort((a, b) => b[1] - a[1]).slice(0, 6), shape = L.join("|");
  if (crowd.shape === shape) return;
  crowd.shape = shape;
  crowd.replaceChildren(...L.map(([a, n]) => el("span", {}, `${a} `, el("span", { class: "has" }, art.chip(n), num(n)))));
}

// What the bank sees in place of the amount: who has how much, and what the last rolls brought.
const brought = new Map(); // by throw: the bank's net, as far as this page has seen it
function drawBank(g, last) {
  if (last) brought.set(`${g.game} ${last.roll}`, last.bank);
  const L = g.people.map((p) => [p.name, num(sum(flat(p.bets)))]), R = (g.rolls || []).map((r) => [r.dice[0] + r.dice[1], brought.get(`${g.game} ${r.roll}`)]).filter((r) => r[1] !== undefined).slice(-5).reverse();
  const shape = JSON.stringify([L, R, g.closing, g.game]);
  if (bankside.shape === shape) return;
  bankside.shape = shape;
  const close = (at_once) => (e) => run(send("craps_close", { game: s.craps.game, at_once }), e.currentTarget, "", WORDS), list = (name, L, none) => el("p", {}, el("span", {}, name), L.length ? L.map(([a, b]) => el("span", {}, `${a} `, el("b", {}, b))) : el("span", {}, none));
  bankside.replaceChildren(list("Bets", L, "none yet"), list("Last rolls", R.map(([n, x]) => [`${n}:`, signed(x) || "0"]), "none yet"),
    el("div", { class: "close" }, L.length && !g.closing ? button("Close after a seven out", close(false)) : "", button(L.length ? "Close now, bets go back" : "Close the craps table", close(true))));
}
let ticker = 0;
function drawGo(g) {
  clearTimeout(ticker);
  const now = clock.now(), secs = g.deadline ? Math.max(0, Math.ceil((g.deadline - now) / 1000)) : 0, wait = g.from > now, me = g.shooter === s.you.id && !idle();
  // Nobody has the dice yet: the button is there already, for who would get them with a bet.
  const kind = me || !g.shooter && !idle() ? "roll" : "wait";
  if (go.kind !== kind) { go.kind = kind; go.replaceChildren(kind === "roll" ? el("button", { type: "button", class: "btn white wide", onclick: roll }, el("span"), el("small")) : el("p")); }
  if (kind === "roll") {
    const b = go.firstChild, can = !off && !wait && me && !!g.deadline;
    text(b.firstChild, g.deadline ? "Roll" : g.point ? "Bet to roll" : "Bet the Pass Line to roll");
    text(b.lastChild, can ? `${secs} s` : me && wait ? `in ${Math.ceil((g.from - now) / 1000)} s` : "");
    b.disabled = !can;
    if (can && !mineBefore) snd.knock(0.5, 0.6);
    if (can || !me) mineBefore = can;
  } else {
    mineBefore = false;
    const name = nameOfPerson(g.shooter);
    text(go.firstChild, !g.shooter ? "The dice wait for a bet" : g.deadline && !wait ? `${name} rolls, ${secs} s` : `${name} has the dice`);
  }
  if (g.closing) go.firstChild.title = "The bank closes after the next seven out";
  if (g.deadline || wait) ticker = setTimeout(() => s.craps && !s.craps.over && !busy && board.isConnected && drawGo(s.craps), 250);
}

// ---------- nobody is the bank ----------
let size = null;
function drawDoor() {
  const g = s.craps, offer = s.you.craps?.offer, on = s.table.craps, mayOpen = on && s.you.can.includes("craps_open");
  const shape = JSON.stringify([on, mayOpen, offer, g?.over && g.game, g?.over, s.you.id]);
  if (body.firstChild === door && door.shape === shape) return;
  door.shape = shape;
  dice.clear();
  body.replaceChildren(door);
  const parts = [];
  if (g?.over) {
    const n = g.over.net, you = s.you.id === g.bank, who = you ? "You were" : `${g.bank_name} was`;
    parts.push(el("div", {}, el("h2", {}, "The craps table is closed"), el("p", { class: "note" }, `${who} the bank and ${n > 0 ? `won ${num(n)}` : n ? `lost ${num(-n)}` : "came out even"}.${g.over.back ? " All open bets went back." : ""}${g.over.why === "broke" ? " What was put up did not cover one more bet." : ""}`)));
  }
  if (!on) parts.push(el("p", {}, "The host has switched craps off."));
  else if (!mayOpen) parts.push(el("p", {}, "Nobody runs a craps table now."));
  else if (!offer) parts.push(el("p", {}, "Nobody runs a craps table now. Being the bank takes more than your limit leaves you."));
  else {
    size = offer.quick.includes(size) ? size : offer.usual;
    const lose = el("p", { class: "note" }), own = el("input", { type: "text", inputmode: keys(), autocomplete: "off", maxlength: 10, "aria-label": "Another max bet", placeholder: "Another amount" });
    const pick = (n) => { size = n; quick.forEach((b, i) => b.setAttribute("aria-pressed", String(offer.quick[i] === n && !own.value))); const ok = size > 0 && size <= offer.most; start.disabled = !ok;
      text(lose, ok ? `You put up ${num(size * offer.times)} of your bankroll. You cannot lose more.` : size > 0 ? `At most ${num(offer.most)}.` : "Type a number of chips."); };
    const quick = offer.quick.map((n) => button(num(n), () => { own.value = ""; pick(n); }));
    own.oninput = () => pick(own.value ? amount(own.value) : offer.usual);
    const start = button("Open as the bank", (e) => run(send("craps_open", { max_bet: size }), e.currentTarget, "", WORDS), "btn white wide");
    parts.push(el("div", {}, el("h2", {}, "Be the bank"), el("p", { class: "note" }, "The others bet against you, from their bankroll.")),
      el("div", {}, el("h3", {}, "Max bet"), el("div", { class: "sizes" }, quick), own), lose, el("p", { class: "note" }, "Every bet but the odds has an edge for you: on average you keep 1.5 to 16.7 of every 100 bet."), el("p", { class: "note" }, "If you close or leave in the middle of a round, all open bets go back. Or let them play until a seven out."), start);
    pick(size);
  }
  parts.push(tableLink("Back to the poker table"));
  door.replaceChildren(...parts);
}

// ---------- the rules ----------
function showRules() {
  const li = (...L) => el("ul", { class: "crrules" }, L.map((x) => el("li", {}, x))), pc = (k) => (EDGE[k] ? EDGE[k].toFixed(2) : "0");
  const rows = [["Pass Line, Come", price("pass"), "pass"], ["Odds", "true odds", "odds"], ["6, 8", price("n6"), "n6"], ["5, 9", price("n5"), "n5"], ["4, 10", price("n4"), "n4"], ["3, 11", price("n3"), "n3"], ["2, 12", price("n2"), "n2"],
    ["Field", `${price("field")}, 2 and 12 ${price("field2")}`, "field"], ["Hard 6, 8", price("h6"), "h6"], ["Hard 4, 10", price("h4"), "h4"], ["Any Seven", price("seven"), "seven"], ["All Small, All Tall", price("small"), "small"], ["Make ’Em All", price("all"), "all"]];
  const d = dialog("Crapless craps", el("div", { class: "rules" },
    el("h3", {}, "A round"), li("The first roll is the come-out: 7 wins the Pass Line, any other number becomes the point.", "Then the point wins the line, and a 7 loses it: seven out. The dice go to the next player."),
    el("h3", {}, "The bets"), li("Pass Line: made before the first roll. It stays until it is decided.", "Odds: up to 3 times your Pass Line bet, once there is a point. One press puts all of them, behind Come bets too.",
      "Numbers: they win each time they come and stay there. A 7 takes them. On the first roll of a round they are off and neither win nor lose, unless you switch yours on. So are the Hardways and the Odds behind Come bets.",
      "Come: a Pass Line bet for the middle of a round. It moves to the number that comes next.", "Field and Any Seven: for one roll.", "Hardways: a pair, before a 7 or the same number any other way.", "All Small, All Tall, Make ’Em All: every one of the numbers before a 7. They open after a 7."),
    el("h3", {}, "What they pay, and the edge of the bank"),
    el("table", { class: "crprices" }, el("tr", {}, el("th", {}, "Bet"), el("th", {}, "Pays"), el("th", {}, "Edge")), rows.map(([a, b, k]) => el("tr", {}, el("td", {}, a), el("td", {}, b), el("td", {}, `${pc(k)}%`)))),
    el("p", { class: "note" }, `Odds pay 6 to 1 on 2 and 12, 3 to 1 on 3 and 11, 2 to 1 on 4 and 10, 3 to 2 on 5 and 9, 6 to 5 on 6 and 8. Wins are rounded down to ${s?.table.cents ? "a whole cent" : "a whole chip"}.`),
    el("h3", {}, "On this page"), li("Tap a place to bet the amount below. Tap it again to take the bet down. Hold it for what it does and for any other amount.", "Same bets puts what you had in your last round.", "Bets and wins go to and from your bankroll, never your stack.",
      "Whoever does not roll in time passes the dice on.", "If you leave the table, bets that cannot be taken down play on. All others come back."),
    matchMedia("(hover: hover)").matches ? el("p", { class: "note" }, "Keys: R roll, P Pass Line, O odds, A all numbers, S same bets, U undo, D take all down, X numbers on or off, B more bets, left and right for half and double, M max, Delete on a bet, W these rules.") : ""));
  d.scrollTop = 0; // the button at its end has the focus
}
addEventListener("keydown", (e) => {
  if (e.key === "Escape" && box) return closeTune();
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]") || e.target.matches?.("input") || board.parentNode !== body) return;
  const k = e.key.toLowerCase();
  if (k === "r") return go.querySelector(".white:not(:disabled)")?.click();
  if (k === "b") return more.click();
  if (idle()) return;
  if (k === "x") return onoff.hidden ? undefined : onoff.click();
  const amounts = { arrowleft: Math.floor(stake / 2), arrowright: stake * 2, m: s.craps.max_bet }[k];
  if (amounts !== undefined) return setStake(amounts);
  ({ s: quick.same, a: quick.all, d: quick.down, u: back, p: pass.node, o: odds.node })[k]?.click();
});
let still = 0;
const fit = () => { closeTune(); clearTimeout(still); still = setTimeout(() => { if (!busy && board.parentNode === body) { arrange(); dice.clear(); draw(); } }, 80); };
roomy.addEventListener("change", fit);
addEventListener("resize", fit);
