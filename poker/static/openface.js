// The page of a match of open-face beside the poker game, or at a table that has nothing else: /t/CODE/openface. The rows are drawn by ofc.js, as at the table.
import { mountBeside, tableLink } from "./beside.js";
import { OVER, answer, askJoin, askMatch, askedWords, matchOf, matches, mayAsk, names, takeBack, termWords } from "./facedoor.js";
import { num, signed } from "./money.js";
import { mountOfc } from "./ofc.js";
import { ask, askEnd, button, copyLink, el, keyed, leavePractice, redrawSettle, run, showSettle, text } from "./panel.js";
import { showRules } from "./rules.js";
import { snd } from "./sound.js";

const code = location.pathname.split("/")[2], root = document.getElementById("openface");
const RULES = ["For two or three. What a point is worth and the stop loss are agreed on before, and do not change.",
  "The match is over for all when somebody is down by the stop loss or more.", OVER,
  "The stop loss and what you have won are set aside in your bankroll while you play. Your stack is not touched. The result is on your line in the ledger.",
  "Fantasyland is gone when the match is over or you leave it.", "If you leave after this hand, with two the match is over, with three the others play on.",
  "Out of time: your cards are set for you. After a whole hand of that you are out. If you leave in a hand, it is set for you and counts."];
const WHY = { stop: " reached the stop loss.", left: " left.", away: " did not answer.", done: "The game was ended.", off: "The host turned matches off.", closed: "The table is closed.", fault: "Something went wrong, the last hand does not count." }; // the first three after a name

let s = null, looking = "", past = "", offline = false; // looking: a match of others. past: one that is over and has been put away
const buzz = (p) => { if (navigator.vibrate && navigator.userActivation?.hasBeenActive) navigator.vibrate(p); };
const { body, send, clock } = mountBeside(root, { title: "Open-face", rules, onState, onOnline: (on) => { offline = !on; setTimeout(() => { document.getElementById("offline").hidden = !offline; }, on ? 0 : 1500); }, refused: "Open-face is for people at the table." });
const live = el("p", { class: "live", "aria-live": "polite" }), asks = el("div", { class: "calls" }), stops = el("p", { class: "stops" }), felt = el("div", { class: "ptable" }), foot = el("div", { class: "after" }), door = el("div", { class: "door" });
body.append(live, asks, el("div", { class: "play" }, stops, felt, foot), door);
const play = body.querySelector(".play"), back = root.querySelector("header a"), title = root.querySelector("header h1");
back.addEventListener("click", (e) => { if (s?.table.practice) { e.preventDefault(); leavePractice(send); } });
const ofc = mountOfc({ root: felt, now: clock.now, fmt: num, stands: signed, live: (t) => text(live, t), buzz, redraw: draw, idle: draw, outWords: "Leave after this hand", under: 44,
 
  send: (_, x) => send("openface_set", { match: shown().match, ...x }), sitOut: () => leave(shown()) });

const mine = (m) => [...m.people, ...m.joining].some((p) => p.person === s.you.id);
/** Your match, or the one you look at, or the last one of yours that is over. */
function shown() {
  const L = matches(s);
  return matchOf(s) || L.find((m) => m.match === looking) || L.findLast((m) => m.over && mine(m) && m.match !== past) || null;
}
const leave = (m) => run(send("openface_leave", { match: m.match, on: !m.people.find((p) => p.person === s.you.id)?.leaving }));

/** The match as ofc.js knows a hand at the table. What stands beside a name is where they stand in the match. */
function asTable(m) {
  const me = m.hand.players.find((p) => p.person === s.you.id), own = m.people.find((p) => p.person === s.you.id), net = (id) => m.people.find((p) => p.person === id)?.net ?? 0;
  return { people: m.hand.players.map((p) => s.people.find((x) => x.id === p.person) || { id: p.person, name: p.name, left: true }), timer: null,
    you: { id: s.you.id, seat: me?.seat ?? 0, sitting_out: !!own?.leaving, can: own && !m.over ? [own.leaving ? "sit_in" : "sit_out"] : [] },
    passing: { waiting: m.waiting.map((w) => ({ seat: m.hand.players.find((p) => p.person === w.person)?.seat, deadline: w.deadline, bank_deadline: w.deadline })) },
    ofc: { ...m.hand, players: m.hand.players.map((p) => ({ ...p, stack: net(p.person), ...(p.result && { result: { ...p.result, next: m.over ? 0 : p.result.next } }) })) } };
}

let first = true, myTurn = false;
function onState(state) {
  if (state.done?.over) return void location.replace(`/t/${code}`); // the results are there
  s = state;
  redrawSettle();
  if (s.table.practice) { back.href = "/"; text(back, "Leave"); back.setAttribute("aria-label", "Leave the bots"); }
  else if (s.table.only) root.classList.add("alone");
  const m = shown();
  if (m?.hand) { ofc.take(asTable(m), first); play.hidden = false; ofc.play(first, false); }
  first = false;
  const turn = !!s.you.openface?.turn;
  if (turn && !myTurn) snd.turn();
  myTurn = turn;
  if (turn && !back.classList.contains("turn")) document.title = "Your turn at open-face";
  draw();
}
document.addEventListener("visibilitychange", () => { if (document.hidden) ofc.finish(); });

function draw() {
  if (!s) return;
  const m = shown(), telling = m?.hand && ofc.busy(), board = !!m?.hand;
  if (!board && ofc.on()) ofc.take({ you: s.you, people: [], ofc: null });
  play.hidden = !board;
  drawAsks();
  if (board) {
    if (!telling) standing(m);
    after(m, telling);
  }
  text(title, board && m.over && !telling ? "Match over" : "Open-face");
  doors(board ? null : m);
}

/** The line above the table, always one: how far everybody is from the stop loss, and at the end why it is over and who won what. Only names give way when it gets long. */
let stood = "";
function standing(m) {
  const by = m.people.find((p) => p.person === m.over?.by), who = (p) => (p.person === s.you.id ? "you" : p.name), big = (w) => w[0].toUpperCase() + w.slice(1);
  const L = m.over ? [[by ? big(who(by)) : "", WHY[m.over.why]], ...m.people.map((p, i, all) => [big(who(p)), ` ${p.net ? signed(p.net) : "even"}${i < all.length - 1 ? "," : ""}`])]
    : [["", "Points to the stop loss:"], ...m.people.map((p, i, all) => [who(p), ` ${Math.max(0, m.stop + p.points)}${i < all.length - 1 ? "," : ""}`])];
  if (stood === (stood = JSON.stringify(L))) return;
  stops.classList.toggle("over", !!m.over);
  stops.classList.toggle("long", m.over?.why === "stop" && L.flat().join("").length > 58); // on a phone the amounts say who that was
  stops.replaceChildren(...L.flatMap(([name, more]) => [el("span", { class: /^you$/i.test(name) ? "all" : "" }, name && el("b", {}, name), more), " "]));
  if (m.over && !first) text(live, `Match over. ${stops.textContent}`);
}

let count = 0, footed = "";
/** After a hand: when the next one comes, or what one can do when the match is over. */
function after(m, telling) {
  clearTimeout(count);
  foot.hidden = m.running;
  foot.style.visibility = telling ? "hidden" : "";
  if (foot.hidden) return void (footed = "");
  const own = m.people.some((p) => p.person === s.you.id), o = s.you.openface, others = m.people.filter((p) => p.person !== s.you.id);
  const free = own && !!o?.open && !o.sent && !o.match, can = free && others.every((p) => { const x = s.people.find((y) => y.id === p.person); return !!x && mayAsk(s, x); });
  const shape = JSON.stringify([m.match, !!m.over, free, can]); // the buttons stay the same ones while the seconds run, or a press is lost
  if (shape !== footed) {
    footed = shape;
    const terms = { point: m.point, stop: m.stop, jokers: m.jokers }, ids = others.map((p) => p.person), off = (b) => { b.disabled = !can; return b; };
    const again = (e) => run(send("openface_ask", { to: ids, terms }), e.currentTarget, null, { own_limit: "That is past your limit. You can change it in the ledger.", illegal: "That is not possible now." });
    const now = `${num(m.point)} a point, ${m.jokers ? "two" : "no"} jokers`; // what Play again plays: whoever wants it otherwise sees that here, and Other terms begins with the same
    foot.replaceChildren(...(m.over ? [free && off(el("button", { type: "button", class: "btn white again", title: termWords(terms), onclick: again }, "Play again", el("small", {}, now))), free && off(button("Other terms", () => askMatch(send, s, others, terms))), button("Close", () => { past = m.match; looking = ""; draw(); })]
      : [el("p"), own && button("Leave the match", () => leave(m))]).filter(Boolean));
  }
  if (!m.over) {
    text(foot.firstChild, `Next hand in ${Math.max(0, Math.ceil(((m.next || 0) - clock.now()) / 1000))} s${m.joining.length ? `, with ${names(m.joining)}` : ""}`);
    count = setTimeout(draw, 500);
  }
}

/** Who asks something of you: to play, to join, or for a seat. */
function drawAsks() {
  const o = s.you.openface, L = [];
  for (const a of o?.asks || []) L.push({ id: a.ask, words: `${askedWords(a, s.you.id)}${a.match ? "" : ` ${OVER}`}`, no: (b) => answer(send, a, false, b), yes: (b) => answer(send, a, true, b), labels: ["No thanks", "Accept"] });
  const asker = s.you.move_request?.request;
  if (asker) L.push({ id: `move-${asker}`, words: "Is this you on a new device? Someone is taking over your seat.", no: (b) => run(send("move_answer", { request: asker, mine: false }), b), yes: (b) => run(send("move_answer", { request: asker, mine: true }), b), labels: ["No, stop it", "Yes, it is me"] });
  if (s.table.only && s.you.can.includes("approve")) for (const r of (s.requests || []).filter((x) => !x.replaces)) {
    const twin = s.people.find((p) => p.id === r.same_name_as); // the same name, so perhaps the same person with another device
    L.push({ id: r.id, words: `${r.name} wants ${r.watch ? "to watch" : "to come in"}.${twin ? ` ${twin.name} is here already.` : ""}${r.note ? ` "${r.note}"` : ""}`, labels: ["Decline", twin ? `It is ${twin.name}` : "Let in"],
      no: (b) => run(send("decline", { request: r.id }), b), yes: twin && !s.you.can.includes("kick") ? null : (b) => run(send("approve", { request: r.id, ...(twin && { replaces: twin.id }) }), b) });
  }
  if (o?.sent) L.push({ id: `sent-${o.sent.ask}`, words: o.sent.match ? "You asked to join. Both have to agree." : `Waiting for ${names(o.sent.to.filter((p) => !o.sent.yes.includes(p.person)))}: ${termWords(o.sent)}.`, no: (b) => takeBack(send, o.sent, b), labels: ["Take it back"] });
  keyed(asks, L, (x) => x.id, (x) => {
    const words = el("p"), node = el("section", {}, words, el("div", {}, button(x.labels[0], (e) => x.no(e.currentTarget)), x.yes && button(x.labels[1], (e) => x.yes(e.currentTarget), "btn white")));
    return { node, set: (y) => text(words, y.words) };
  });
}

let shape = "", picked = null;
/** Without a match: who could be asked, the matches of others, and at a table with nothing else the way in and out. */
function doors(joining) {
  const show = !shown()?.hand;
  door.hidden = !show;
  if (!show) return void (shape = "");
  const o = s.you.openface, only = s.table.only, host = s.table.host === s.you.id, here = s.people.filter((p) => mayAsk(s, p)), L = matches(s).filter((m) => !m.over && !mine(m)), can = (c) => s.you.can.includes(c);
  const next = JSON.stringify([joining?.match, o?.open, !!o?.sent, here.map((p) => [p.id, p.name]), L.map((m) => [m.match, m.people.length, m.joining.length]), host, s.people.length, only]);
  if (next === shape) return;
  shape = next;
  picked = new Set(picked && [...picked].some((id) => here.some((p) => p.id === id)) ? [...picked].filter((id) => here.some((p) => p.id === id)) : here.slice(0, 2).map((p) => p.id));
  const kids = [];
  if (joining) kids.push(el("p", {}, "You play from the next hand on."));
  else if (here.length && !o.sent) {
    const go = button("", () => { const who = here.filter((p) => picked.has(p.id)); only ? run(send("openface_ask", { to: who.map((p) => p.id), terms: only }), go) : askMatch(send, s, who); }, "btn white wide");
    const label = () => { const who = here.filter((p) => picked.has(p.id)); go.disabled = !who.length || who.length > 2; text(go, who.length > 2 ? "Two others at most" : who.length ? `Play with ${names(who)}` : "Pick who plays"); };
    if (here.length > 1) kids.push(el("div", { class: "who" }, here.map((p) => el("label", { class: "check" }, el("input", { type: "checkbox", checked: picked.has(p.id), onchange: (e) => { picked[e.target.checked ? "add" : "delete"](p.id); label(); } }), p.name))));
    label();
    kids.push(go);
    if (only) kids.push(el("p", { class: "note" }, `${termWords(only)}.`), button("Other terms", () => askMatch(send, s, here.filter((p) => picked.has(p.id)).slice(0, 2), only), "btn wide"));
  } else if (!o?.sent && !L.length && !s.you.watching) kids.push(el("p", {}, only ? "Nobody else is here yet." : "Nobody at the table can play now."));
  for (const m of L) kids.push(el("div", { class: "pair" }, button(`Watch ${names(m.people)}`, () => { looking = m.match; first = true; onState(s); }), o?.open && !o.sent && m.people.length + m.joining.length < 3 && button("Ask to join", (e) => askJoin(send, m, e.currentTarget))));
  if (s.table.practice) kids.push(button("Leave", () => leavePractice(send), "btn wide"));
  else if (only) {
    kids.push(host && button("Copy the link for your friends", () => copyLink(code), `btn wide${here.length ? "" : " white"}`), button("Results and who pays whom", () => showSettle(() => s, send), "btn wide"));
    if (can("finish")) kids.push(button("End the game", () => askEnd(send, s), "btn wide"));
    else if (can("leave")) kids.push(button("Leave", () => ask({ title: "Leave the table?", body: "Your line in the ledger is kept.", ok: "Leave", onOk: () => send("leave") }), "btn wide"));
  } else kids.push(tableLink("Back to the poker table"));
  door.replaceChildren(...kids.filter(Boolean));
}

function rules() {
  const d = showRules({ open: "ofc", games: [], banks: ["ofc"], table: s?.table || {} });
  d.querySelector(".rules")?.prepend(el("details", { open: true }, el("summary", {}, "The match"), el("ul", {}, RULES.map((x) => el("li", {}, x)))));
}
addEventListener("keydown", (e) => { if (!document.querySelector("dialog[open]") && !e.target.matches?.("input") && !e.ctrlKey && !e.metaKey && !e.altKey && ofc.on() && ofc.key(e)) e.preventDefault(); });
