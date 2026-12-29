// The craps page of a table: /t/CODE/craps. The rules and the money are poker/craps.py. This page draws `state.craps`, and what `state.you.craps` says is possible.
import { mountDie } from "./die.js";
import { midway } from "./house.js";
import { calm } from "./looks.js";
import { amount, keys, num, setCents, signed } from "./money.js";
import { connect } from "./net.js";
import { button, dialog, el, run, text } from "./panel.js";
import { snd } from "./sound.js";
import { makeClock } from "./sync.js";
import { art } from "./table.js";

const NUMBERS = [2, 3, 4, 5, 6, 8, 9, 10, 11, 12];
const PLACE = { 2: "11 to 2", 3: "11 to 4", 4: "9 to 5", 5: "7 to 5", 6: "7 to 6", 8: "7 to 6", 9: "7 to 5", 10: "9 to 5", 11: "11 to 4", 12: "11 to 2" };
const ODDS = { 2: "6 to 1", 3: "3 to 1", 4: "2 to 1", 5: "3 to 2", 6: "6 to 5", 8: "6 to 5", 9: "3 to 2", 10: "2 to 1", 11: "3 to 1", 12: "6 to 1" };
const COST = [["Pass line", "1 to 1", "5.38"], ["Odds, behind it", "true odds", "nothing"], ["6 or 8", PLACE[6], "1.52"], ["5 or 9", PLACE[5], "4.00"], ["3 or 11", PLACE[3], "6.25"], ["4 or 10", PLACE[4], "6.67"], ["2 or 12", PLACE[2], "7.14"]];
const CHIPS = [1, 5, 25, 100, 500, 1000, 5000, 25000, 100000];
const WORDS = { craps_full: "The bank cannot cover more on that.", illegal: "That bet is not possible now.", not_your_turn: "Somebody else has the dice.", own_limit: "Your own limit does not allow more. You can change it under your name in the ledger." };

const code = location.pathname.split("/")[2], root = document.getElementById("craps"), clock = makeClock();
let s = null, shown = null, busy = 0, chip = null, off = false, want = {}, note = "", noted = 0, turn = false, mineBefore = false;

// ---------- what always stays ----------
const back = el("a", { href: `/t/${code}` }, "Poker table"), rules = el("button", { type: "button", class: "icon", "aria-label": "Rules", title: "Rules (W)", onclick: () => showRules() }, el("i", {}, "i"));
const body = el("div", { class: "body" });
root.append(el("header", {}, back, el("h1", {}, "Crapless craps"), el("div", {}, rules)), body);

function spot(kind, n) {
  const title = el("b", {}, n || (kind === "pass" ? "Pass line" : "Odds")), price = el("small"), has = el("span", { class: "has" }), node = el("button", { type: "button", class: "spot", onclick: () => tap(kind, n) }, title, price, has);
  return { node, kind, n, price, has };
}
const numbers = NUMBERS.map((n) => spot("place", n)), pass = spot("pass"), odds = spot("odds"), puck = el("span", { class: "puck" }, "Point");
const bank = el("p", { class: "bank" }), stage = el("div", { class: "stage ptable" }), said = el("p", { class: "said", "aria-live": "polite" }), help = el("p", { class: "help", role: "status" }), purse = el("p", { class: "purse" }), rail = el("div", { class: "rail", role: "group", "aria-label": "Chip to bet with" }), go = el("div", { class: "go" });
stage.append(said);
const board = el("div", { class: "cr" }, el("div", { class: "cloth" }, bank, stage, el("div", { class: "numbers" }, numbers.map((x) => x.node)), el("div", { class: "low" }, pass.node, odds.node)), help, el("div", { class: "chips" }, purse, rail), go);
const door = el("div", { class: "crdoor" });
const dice = mountDie({ stage, get calm() { return calm.matches; }, rushing: () => false, put: (e, x, y, r) => { e.style.transform = `translate(${x}px,${y}px) rotate(${r}deg)`; } });

// ---------- state ----------
const conn = connect(code, { clock, onState, onOnline: (on) => { off = !on; draw(); }, onClosed: (x) => closed(x) });
const send = (type, fields) => conn.send(type, fields);
const me = () => s.craps?.people.find((p) => p.person === s.you.id), isBank = () => s.craps?.bank === s.you.id;
const mine = (kind, n) => { const p = me(); return !p ? 0 : kind === "place" ? p.place.find((x) => x.number === n)?.amount || 0 : p[kind]; };

function onState(next) {
  setCents(next.table.cents);
  const before = s?.craps?.last?.roll, last = next.craps?.last, same = s?.craps?.game === next.craps?.game;
  s = next;
  if (!same) want = {};
  if (!same || last?.roll !== before) note = ""; // it was about another moment
  if (last && same && s.craps && last.roll !== before && !document.hidden && !calm.matches) { // the dice first, then what came of them
    want = {};
    clearTimeout(busy);
    throwDice(last.dice);
    text(said, "");
    busy = setTimeout(() => { busy = 0; shown = null; draw(); }, 950);
    if (isBank() || last.people.some((p) => p.person === s.you.id)) setTimeout(() => snd.knock(0.4, 0.8), 850);
  } else if (last && last.roll !== before) want = {};
  tellTurn();
  if (!busy) draw();
}

function throwDice([a, b]) {
  const w = stage.clientWidth, big = stage.clientHeight > 120, y = big ? 44 : 20, gap = big ? 38 : 25;
  dice.together(() => [[[w / 2 - gap, y], [w / 2 + w * 0.42, y - 12], a], [[w / 2 + gap, y], [w / 2 + w * 0.5, y + 14], b]])[0][0]();
}

/** The poker hand does not wait for who is here. */
function tellTurn() {
  const now = !!(s.legal || s.house?.legal || s.choosing?.yours);
  if (now && !turn) snd.turn?.();
  turn = now;
  back.classList.toggle("turn", now);
  text(back, now ? "Your turn" : "Poker table");
  back.setAttribute("aria-label", now ? "Your turn at the poker table. Go there" : "Back to the poker table");
  document.title = now ? "Your turn at poker" : "Crapless craps";
}

// ---------- bets ----------
const key = (kind, n) => (n ? `n${n}` : kind);
const top = (kind, n) => { const m = s.you.craps?.most; return !m ? null : kind === "place" ? m.place[n] : m[kind]; };
const say = (words) => { note = words; clearTimeout(noted); noted = setTimeout(() => { note = ""; draw(); }, 3500); draw(); };

function tap(kind, n) {
  const g = s.craps, k = key(kind, n);
  if (busy || !g || g.over || isBank() || s.you.watching) return;
  const has = want[k] ?? mine(kind, n), most = top(kind, n);
  if (kind === "odds" && !mine("pass")) return say(g.point ? "Odds go behind a pass line bet, which is made before there is a point." : "Odds are a second bet behind the pass line, once there is a point.");
  if (kind === "odds" && !g.point) return say("Odds are a second bet behind the pass line, once there is a point.");
  if (kind === "pass" && g.point) return say(has ? `This bet stays until ${g.point} or 7 comes.` : `The pass line opens again after the ${g.point} or a 7.`);
  if (chip === 0) { if (!has) return say("Nothing of yours lies there."); chip = null; return put(kind, n, k, 0); }
  const next = Math.min(has + chip, most ?? 0);
  if (next <= has) return say(has >= g.max_bet * (kind === "odds" ? 3 : 1) || kind === "odds" && has >= 3 * mine("pass") ? `${num(has)} is the most on this bet.` : s.you.limit ? "Your own limit or the bank does not allow more there." : WORDS.craps_full);
  put(kind, n, k, next);
}
async function put(kind, n, k, total) {
  want[k] = total;
  note = "";
  draw();
  await run(send("craps_bet", { game: s.craps.game, roll: s.craps.roll, bet: kind, ...(n ? { number: n } : {}), amount: total }), null, "", WORDS);
  if (want[k] === total) { delete want[k]; if (!busy) draw(); }
}
const roll = (e) => run(send("craps_roll", { game: s.craps.game, roll: s.craps.roll }), e?.currentTarget, "", WORDS);

// ---------- drawing ----------
function draw() {
  if (!s) return;
  const g = s.craps;
  if (!s.table.craps || !g || g.over) return drawDoor();
  if (board.parentNode !== body) { body.replaceChildren(board); shown = null; }
  const bankHere = isBank(), watching = !!s.you.watching, idle = bankHere || watching, last = g.last;
  text(bank, bankHere ? `You are the bank. Max bet ${num(g.max_bet)}. So far ${signed(g.fund - g.put)}` : `${g.bank_name} is the bank. Max bet ${num(g.max_bet)}`);
  if (last && shown !== last.roll) {
    if (!stage.querySelector(".die")) throwDice(last.dice);
    shown = last.roll;
    const n = last.dice[0] + last.dice[1], own = last.people.find((p) => p.person === s.you.id), net = bankHere ? last.bank : own?.net;
    const what = last.out ? "7: the line loses, and the numbers" : n === 7 ? "7: the pass line wins" : last.was === n ? `${n}: the point, the pass line wins` : last.was ? `${n}: the point is still ${last.was}` : `${n} is the point`;
    said.replaceChildren(what, ...(net ? [el("br"), el("small", {}, `You ${signed(net)}`)] : []), ...(last.back && own ? [el("br"), el("small", {}, "The bank is low: bets on numbers came back.")] : []));
  } else if (!last) { text(said, "The dice wait for a bet"); }
  for (const x of [...numbers, pass, odds]) {
    const k = key(x.kind, x.n), all = g.people.reduce((sum, p) => sum + (x.kind === "place" ? p.place.find((y) => y.number === x.n)?.amount || 0 : p[x.kind]), 0);
    const n = idle ? all : want[k] ?? mine(x.kind, x.n), open = !idle && (x.kind === "place" || (x.kind === "pass" ? !g.point : !!g.point && mine("pass") > 0));
    const price = x.kind === "place" ? PLACE[x.n] : x.kind === "pass" ? "1 to 1" : g.point ? ODDS[g.point] : "";
    if (x.price.textContent !== price) x.price.textContent = price;
    if (x.shown !== n) { x.shown = n; x.has.replaceChildren(...(n ? [art.chip(n), num(n)] : [])); }
    x.node.classList.toggle("on", !!n);
    x.node.classList.toggle("long", num(n).length > 5); // no room for a chip beside it
    x.node.setAttribute("aria-disabled", String(!open));
    x.node.classList.toggle("dim", !open && !idle && !n);
    x.node.setAttribute("aria-label", `${x.kind === "place" ? `Number ${x.n}` : x.kind === "pass" ? "Pass line" : "Odds"}${price ? `, pays ${price}` : ""}${n ? `, ${idle ? "bets of" : "you have"} ${num(n)}` : ""}${g.point === x.n && x.n ? ", the point" : ""}`);
  }
  const at = g.point && numbers.find((x) => x.n === g.point).node;
  if (at) { if (puck.parentNode !== at) at.append(puck); } else puck.remove();
  const bet = me(), dieMine = g.shooter === s.you.id;
  pass.node.classList.toggle("next", !idle && !g.point && !bet && !Object.keys(want).length);
  drawRail(g, idle);
  drawGo(g, dieMine);
  text(help, off ? "No connection. Your bets stay as they are." : note || helps(g, bet, idle, bankHere, dieMine));
}
function helps(g, bet, idle, bankHere, dieMine) {
  if (bankHere) return g.closing ? "Closes after the next 7 that loses the line." : g.people.length ? `${g.people.map((p) => `${p.name} ${num(p.pass + p.odds + p.place.reduce((n, x) => n + x.amount, 0))}`).join(", ")}` : "Nobody has bet yet.";
  if (idle) return "You are watching. Betting needs a seat at the poker table.";
  if (g.closing && !bet) return "The bank closes after the next 7 that loses the line.";
  if (!bet) return g.point ? "A chip goes where you tap. A number wins when it comes before a 7." : "A chip goes where you tap. Pass line: 7 wins, any other number becomes the point.";
  if (!g.point) return bet.pass ? ("Pass line: 7 wins, any other number becomes the point.") : "Your numbers win when they come. A 7 takes them.";
  if (bet.pass) return bet.odds ? `${g.point} before a 7 wins the line and the odds, a 7 first loses both.` : `${g.point} before a 7 wins the line. Odds: a second bet on the ${g.point}, pays ${ODDS[g.point]}.`;
  return "Your numbers win when they come. A 7 takes them.";
}
function drawRail(g, idle) {
  rail.parentNode.hidden = idle;
  if (idle) return;
  const { held, left } = s.you.craps;
  text(purse, `${left === null ? "" : `You have ${num(left)} left to bet, `}${left === null ? "In bets: " : ""}${num(held)}${left === null ? "" : " in bets"}`);
  const list = CHIPS.filter((n) => n <= g.max_bet).slice(num(g.max_bet).length > 5 ? -3 : -4), shape = list.join();
  if (chip === null || chip && !list.includes(chip)) chip = list.findLast((n) => n <= s.table.stakes.big_blind) || list[0];
  if (rail.shape !== shape) { rail.shape = shape; rail.replaceChildren(...list.map((n) => el("button", { type: "button", "data-n": n, "aria-label": `Bet with ${num(n)}`, onclick: () => { chip = n; draw(); } }, art.chip(n), num(n))), el("button", { type: "button", "data-n": 0, onclick: () => { chip = 0; draw(); if (me()) say("Tap a bet of yours to take it back."); } }, "Take back")); }
  for (const b of rail.children) b.setAttribute("aria-pressed", String(+b.dataset.n === chip));
}
let ticker = 0;
function drawGo(g, dieMine) {
  clearTimeout(ticker);
  const now = clock.now(), secs = g.deadline ? Math.max(0, Math.ceil((g.deadline - now) / 1000)) : 0, wait = g.from > now;
  const kind = isBank() ? `bank${g.closing}${g.people.length > 0}` : dieMine ? "roll" : "wait";
  if (go.kind !== kind + g.game) {
    go.kind = kind + g.game;
    const close = (at_once) => (e) => run(send("craps_close", { game: s.craps.game, at_once }), e.currentTarget, "", WORDS);
    go.replaceChildren(kind === "roll" ? button("", roll, "btn white wide") : kind === "wait" ? el("p") : el("div", { class: "bankside" }, g.people.length && !g.closing ? button("Close after a losing 7", close(false)) : "", button(g.people.length ? "Close now, bets go back" : "Close the craps table", close(true))));
  }
  const name = s.people.find((p) => p.id === g.shooter)?.name;
  if (kind === "roll") { const b = go.firstChild, was = b.disabled; text(b, wait ? "Roll" : `Roll, ${secs} s`); b.disabled = off || wait; if (!mineBefore) snd.knock(0.5, 0.6); if (was && !b.disabled && document.activeElement === document.body) b.focus({ preventScroll: true }); }
  if (kind === "wait") text(go.firstChild, g.shooter ? wait ? `${name || "Somebody"} has the dice` : `${name || "Somebody"} rolls within ${secs} s` : "");
  mineBefore = dieMine;
  if (g.deadline || wait) ticker = setTimeout(() => s.craps && !s.craps.over && !busy && draw(), 250);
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
  else if (!offer) parts.push(el("p", {}, "Nobody runs a craps table now. Being the bank takes more than your own limit leaves you."));
  else {
    size = offer.quick.includes(size) ? size : offer.usual;
    const lose = el("p", { class: "note" }), own = el("input", { type: "text", inputmode: keys(), autocomplete: "off", maxlength: 10, "aria-label": "Another max bet", placeholder: "Another amount" });
    const pick = (n) => { size = n; quick.forEach((b, i) => b.setAttribute("aria-pressed", String(offer.quick[i] === n && !own.value))); const ok = size > 0 && size <= offer.most; start.disabled = !ok;
      text(lose, ok ? `You put up ${num(size * offer.times)} of your bankroll. More than that you cannot lose.` : size > 0 ? `At most ${num(offer.most)}.` : "Type a number of chips."); };
    const quick = offer.quick.map((n) => button(num(n), () => { own.value = ""; pick(n); }));
    own.oninput = () => pick(own.value ? amount(own.value) : offer.usual);
    const start = button("Open as the bank", (e) => run(send("craps_open", { max_bet: size }), e.currentTarget, "", WORDS), "btn white wide");
    parts.push(el("div", {}, el("h2", {}, "Be the bank"), el("p", { class: "note" }, "The others bet against you, from their bankroll. The poker game goes on beside it, and no stack is touched.")),
      el("div", {}, el("h3", {}, "Max bet"), el("div", { class: "sizes" }, quick), own), lose, el("p", { class: "note" }, "On average the bank keeps 1.5 to 7 of every 100 bet, and nothing of the odds. One evening can go either way."), el("p", { class: "note" }, "You cannot leave open bets behind: close or leave in the middle of a round and they all go back, or let them play until a losing 7."), start);
    pick(size);
  }
  parts.push(el("a", { class: "btn wide link", href: `/t/${code}` }, "Back to the poker table"));
  door.replaceChildren(...parts);
}
function closed(x) {
  back.classList.remove("turn");
  door.shape = null;
  door.replaceChildren(el("p", {}, x.why === "tabs" ? "This table is open in too many windows. Close one and load this page again." : x.why === "gone" ? "This table is closed." : "Craps is for people at the table."), el("a", { class: "btn wide link", href: `/t/${code}` }, "Go to the table"));
  body.replaceChildren(door);
}

// ---------- the rules ----------
function showRules() {
  const li = (...L) => el("ul", { class: "crrules" }, L.map((x) => el("li", {}, x)));
  const d = dialog("Crapless craps", el("div", { class: "rules" },
    el("h3", {}, "A round"), li("The first roll is the come-out. A 7 wins the pass line at once. Any other number, also 2, 3, 11 and 12, becomes the point.", "Then the point wins the line, and a 7 loses it. The dice then go to the next player.", "There is no don’t pass, and there are no other bets."),
    el("h3", {}, "What each bet pays, and costs you on average"),
    el("table", { class: "crprices" }, el("tr", {}, el("th", {}, "Bet"), el("th", {}, "Pays"), el("th", {}, "Of 100 you lose")), COST.map((r) => el("tr", {}, r.map((x) => el("td", {}, x))))),
    li("These are the payouts of a casino. The longer you play, the surer you lose.", "Odds go behind a pass line bet once there is a point, up to 3 times that bet. They pay 6 to 1 on 2 and 12, 3 to 1 on 3 and 11, 2 to 1 on 4 and 10, 3 to 2 on 5 and 9, 6 to 5 on 6 and 8.",
      "A number wins each time it comes and stays up, until a 7 takes it. Numbers count on every roll, the come-out too.", `Wins are rounded down to ${s?.table.cents ? "a whole cent" : "a whole chip"}. The rest stays with the bank. On 6 and 8 that is nothing for bets of 6, 12 or 18.`),
    el("h3", {}, "Money"), li("Bets and wins go to and from your bankroll, never your stack. The ledger shows them as craps. What lies in bets counts toward your own limit.", "The bank puts up 50 times the max bet and cannot lose more. No bet is taken that this does not cover. If it runs low, bets on numbers go back.",
      "You can take back odds and numbers any time, a pass line bet only before there is a point."),
    el("h3", {}, "The dice"), li("The server draws them at the moment of the roll, when no bet can be changed any more.", "Whoever has the dice has 25 seconds. Then they roll by themselves, and the next player has them.", "Leave the table, and your pass line bet with a point plays on. All else comes back. Lose the connection, and all bets stay.", "The bank can close at any time: every open bet goes back."),
    matchMedia("(hover: hover)").matches ? el("p", { class: "note" }, "Keys: R rolls, W opens these rules.") : ""));
  d.scrollTop = 0; // the button at its end has the focus
}
addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]") || e.target.matches?.("input")) return;
  if (e.key === "w" || e.key === "W") showRules();
  if ((e.key === "r" || e.key === "R") && go.querySelector(".white:not(:disabled)")) roll();
});
addEventListener("resize", () => { if (s?.craps?.last && !busy) { dice.clear(); const w = stage.clientWidth; if (w) { shown = null; draw(); } } });
