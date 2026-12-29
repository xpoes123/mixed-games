// Open-face matches beside the game (poker/openface.py): the challenge, its answer, and the ways to the match. For the poker table, the first page and the match's own page, openface.js.
import { amount, hasCents, num, setCents } from "./money.js";
import { CHIPS, PIN, ask, el, run } from "./panel.js";

const code = () => location.pathname.split("/")[2];
export const pageOf = () => `/t/${code()}/openface`;
const HERE = () => location.pathname.endsWith("/openface");
/** In a tab of its own, and always the same one. Only from a press, or the browser stops it. */
export const openMatch = () => window.open(pageOf(), `openface-${code()}`);

const own = (s) => s.you.openface;
export const matches = (s) => s.openface?.matches || [];
/** The match somebody plays in, or is about to join. */
export const matchOf = (s, id = s.you.id) => matches(s).find((m) => !m.over && [...m.people, ...m.joining].some((p) => p.person === id));
/** May I challenge this person now? */
export const mayAsk = (s, p) => !!own(s)?.open && !own(s).sent && !own(s).match && p.id !== s.you.id && !p.left && (!p.bot || !!s.table.only) && p.connected && !matchOf(s, p.id) && !own(s).wait.some((x) => x.person === p.id);

const and = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} and ${l.at(-1)}` : l[0] || "");
export const names = (list) => and(list.map((p) => p.name));
/** "5 a point, stop loss 100 points (500)": the same words wherever terms are read. */
export const termWords = (t) => `${num(t.point)} a point, stop loss ${t.stop} points${t.point === 1 ? "" : ` (${num(t.stop * t.point)})`}${t.jokers ? ", two jokers" : ""}`;
export const OVER = "The last hand is paid in full, so it can cost more than the stop loss, also past your own limit.";
const REFUSED = { own_limit: "Your bankroll does not reach that far. Change your limit under your name in the ledger, or agree on less.", illegal: "That is not possible now.", stale: "That challenge is over." };

const WORST = 206; // as in poker/openface.py: the most points one hand can cost
/** Fields for what a point is worth and the rest. value() gives null when something is wrong. */
export function termsForm(t) {
  const point = el("input", { ...CHIPS, value: num(t.point) }), stop = el("input", { type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 4, required: true, value: String(t.stop) }), jokers = el("input", { type: "checkbox", checked: t.jokers }), says = el("p", { class: "note" });
  const value = () => {
    const n = amount(point.value), s = /^\d+$/.test(stop.value.trim()) ? +stop.value : 0;
    return n > 0 && s >= 10 && s <= 1000 && (s + WORST) * n <= 1e7 ? { point: n, stop: s, jokers: jokers.checked } : null;
  };
  const tell = () => { const v = value(); says.textContent = v ? `Whoever is ${num(v.stop * v.point)} down ends the match. ${OVER}` : amount(point.value) * 216 > 1e7 ? "That is too much for a point." : "The stop loss is 10 to 1,000 points."; };
  for (const i of [point, stop]) i.addEventListener("input", tell);
  tell();
  return { point, tell, value, nodes: [
    el("div", { class: "pair" }, el("label", { class: "field" }, el("span", {}, "A point is worth"), point), el("label", { class: "field" }, el("span", {}, "Stop loss in points"), stop)),
    el("label", { class: "check" }, jokers, "Two jokers"), says] };
}
const wrong = (say) => Object.assign(new Error("say"), { say });

/** The challenge to one or two people. terms: what is offered at first. */
export function askMatch(send, s, people, terms = own(s).usual) {
  const form = termsForm(terms), max = own(s).left;
  ask({ title: `Play open-face with ${names(people)}?`, ok: "Challenge", fields: [...form.nodes, max !== null && el("p", { class: "note" }, `Your limit leaves ${num(max)}. The stop loss is set aside from it.`)], onOk: async () => {
    const value = form.value();
    if (!value) throw wrong("Check the two numbers.");
    try { await send("openface_ask", { to: people.map((p) => p.id ?? p.person), terms: value }); }
    catch (e) { throw REFUSED[e.message] ? wrong(REFUSED[e.message]) : e; }
  } });
}
/** What somebody is asked, in words. */
export const askedWords = (a, you) => {
  const more = a.to.filter((p) => p.person !== you);
  return a.match ? `${a.by.name} wants to join your open-face match.` : `${a.by.name} challenges you${more.length ? ` and ${names(more)}` : ""} to open-face: ${termWords(a)}.`;
};
/** Yes or no. The tab is opened by this press, before the answer is there, and closed if it was refused. */
export function answer(send, a, ok, btn) {
  const tab = ok && !a.match && !HERE() ? openMatch() : null;
  return run(send("openface_answer", { ask: a.ask, ok }).catch((e) => { tab?.close(); throw e; }), btn, null, REFUSED);
}
/** The terms in full, and Accept. Closed without an answer, the notice still waits. */
const askYes = (send, s, a) => ask({ title: `Open-face with ${a.by.name}?`, body: askedWords(a, s.you.id), fields: [el("p", { class: "note" }, `${OVER} It opens in a tab of its own, and the poker game goes on.`)], ok: "Accept", no: ["No thanks", () => send("openface_answer", { ask: a.ask, ok: false })],
  onOk: async () => {
    const tab = openMatch();
    try { await send("openface_answer", { ask: a.ask, ok: true }); }
    catch (e) { tab?.close(); throw REFUSED[e.message] ? wrong(REFUSED[e.message]) : e; }
  } });
export const takeBack = (send, a, btn) => run(send("openface_cancel", { ask: a.ask }), btn, null, REFUSED);
export const askJoin = (send, m, btn) => run(send("openface_ask", { match: m.match }), btn, null, REFUSED);

/** What the notices above the poker table say. add(key, words, ...actions) as in app.js. */
export function matchNotices(send, s, add) {
  const o = own(s);
  if (!o) return;
  const m = matchOf(s);
  if (o.turn) add("face", "Your turn at open-face.", ["Go there", () => openMatch(), "white"]);
  else if (m && opened !== m.match) add("face", "Your open-face match is on.", ["Open it", () => { opened = m.match; openMatch(); }, "white"]);
  for (const a of o.asks) {
    if (a.match) add(`face-${a.ask}`, askedWords(a, s.you.id), ["No thanks", (e) => answer(send, a, false, e.currentTarget), "", "no"], ["Accept", (e) => answer(send, a, true, e.currentTarget), "white", "yes"]);
    else add(`face-${a.ask}`, `${a.by.name} challenges you to open-face.`, ["No thanks", (e) => answer(send, a, false, e.currentTarget), "", "no"], ["Look", () => askYes(send, s, a), "white"]); // the terms do not fit into a notice on a phone
  }
  if (o.sent) add("face-sent", o.sent.match ? "You asked to join the open-face match." : `You challenged ${names(o.sent.to)} to open-face.`, ["Take it back", (e) => takeBack(send, o.sent, e.currentTarget)]);
}
let opened = ""; // the match whose page was opened from here

/** Said once: what came of a challenge. Never why not, for that may be a limit. */
export function matchNews(was, s) {
  const o = own(s), before = was && own(was)?.sent;
  if (!o || !before || o.sent) return "";
  const m = matchOf(s);
  return m ? (before.match ? "You are in from the next hand." : `${names(before.to)} accepted.`) : o.wait.some((x) => before.to.some((p) => p.person === x.person) && x.until - s.now > 61_000) ? before.to.length > 1 ? "Not everybody wants to play open-face now." : `${names(before.to)} does not want to play open-face now.` : "";
}

/** The lines in the Games tab: a match of one's own, those of others, and the way to a new one. */
export function matchDoor() {
  const list = el("div", { class: "block" }), node = el("div", {}, el("h3", {}, "Open-face beside the game"), list);
  let shape = "";
  return { node, update(s) {
    const L = matches(s).filter((m) => !m.over), own_ = own(s), rows = L.map((m) => [m.match === own_?.match ? "Your match" : names(m.people), `${m.match === own_?.match ? `${names(m.people)}, ` : ""}${num(m.point)} a point`]);
    if (own_?.open && !own_.match) rows.push(["Challenge somebody", "In a tab of its own. The poker game goes on"]);
    node.hidden = !rows.length;
    const next = JSON.stringify(rows);
    if (next === shape) return;
    shape = next;
    list.replaceChildren(...rows.map(([title, more]) => el("button", { type: "button", class: "set go", onclick: () => openMatch() }, el("b", {}, title, el("small", {}, more)))));
  } };
}

/** On the first page: a table with nothing but such a match. create(body) opens it and gives {code}. */
export function askAlone(create, name) {
  setCents(false);
  const who = el("input", { name: "name", required: true, maxlength: 20, autocomplete: "nickname", value: name }), pin = el("input", { ...PIN, required: true }), form = termsForm({ point: 1, stop: 100, jokers: false });
  form.point.addEventListener("input", () => { setCents(hasCents(form.point.value)); form.tell(); });
  ask({ title: "Play open-face", body: "For 2 or 3, without a poker game. You get a link for your friends and let them in.", ok: "Open the table", onOk: async () => {
    const only = form.value(), cents = hasCents(form.point.value);
    if (!only) throw wrong("Check the two numbers.");
    const big = Math.max(2, 2 * only.point);
    location.href = `/t/${(await create({ title: "Open-face", name: who.value.trim(), pin: pin.value, stack: 100 * big, stakes: { small_blind: big / 2, big_blind: big }, games: ["nlhe"], only, ...(cents && { cents }) })).code}`;
  }, fields: [el("label", { class: "field" }, el("span", {}, "Your name"), who), ...form.nodes, el("label", { class: "field" }, el("span", {}, "6-digit PIN"), pin, el("small", {}, "Pick any 6 digits. With your name, they get your seat back on another device."))] });
}
