// Outs: when the betting is over and every hand lies open, the cards that would help or hurt you if they came next.
// Worked out here, from the cards that lie open on the table and nothing else: never a state, never your own folded cards. What nobody can see counts as still in the deck.
import { player, threesOf } from "./chances.js";
import { LINES } from "./review-worker.js";

const RANKS = "23456789TJQKA", SUITS = "cdhs", DECK = [...Array(52).keys()];
const id = (c) => RANKS.indexOf(c[0]) * 4 + SUITS.indexOf(c[1]), code = (n) => RANKS[n >> 2] + SUITS[n & 3];
/** Is exactly one card due on this board? Only then can one card be an out: not before the flop, nor where four cards or more come at once. */
export const oneDue = (square, n) => (square === 4 ? false : square ? n === 8 : n === 3 || n === 4);
/** Parts that no board card can change: the five you hold, and what they add up to. */
const settled = (part) => ["draw", "points", "few"].includes(part);

/** Who gets how much of each part on a board: shares[part][hand]. A part nobody has a hand for goes to the first one. */
function sharesOf(players, parts, who, b, lines) {
  const threes = threesOf(b, lines), got = players.map((play) => { const out = parts.map(() => 0); play(b, out, threes); return out; });
  const of = (k) => { const top = Math.max(...who.map((i) => got[i][k])), win = top < 0 ? [] : who.filter((i) => got[i][k] === top); return players.map((_, i) => (win.includes(i) ? 1 / win.length : 0)); };
  const each = parts.map((_, k) => of(k));
  return each.map((x) => (x.some(Boolean) ? x : each[0]));
}
/** For one board: {now, next}, both as sharesOf; next is a Map from each card that nobody can see to the shares once it lies there.
 *  `parts`: as in wins[].half, null for a pot that is not split. `dead`: open cards that cannot come. `who`: the hands that can win the pot, all without it. */
export function nextCard(parts, hands, board, dead, square = 0, who = hands.map((_, i) => i)) {
  const games = parts || ["high"], lines = square ? LINES : null, start = board.map(id), seen = new Set([...hands.flat(), ...board, ...dead].map(id)), players = hands.map((h) => player(h, games, lines));
  const on = (b) => sharesOf(players, games, who, b, lines);
  return { now: on(start), next: new Map(DECK.filter((c) => !seen.has(c)).map((c) => [code(c), on([...start, c])])) };
}
/** With two cards to come: can hand `me` still get any of part `k`? Null once `wanted()` is false. */
export async function stillAlive(parts, hands, board, dead, k, me, wanted = () => true, who = hands.map((_, i) => i)) {
  const games = parts || ["high"], start = board.map(id), seen = new Set([...hands.flat(), ...board, ...dead].map(id)), deck = DECK.filter((c) => !seen.has(c)), players = hands.map((h) => player(h, games));
  let t = performance.now();
  for (let i = 0; i < deck.length; i++) for (let j = i + 1; j < deck.length; j++) {
    if (sharesOf(players, games, who, [...start, deck[i], deck[j]], null)[k][me]) return true;
    if (performance.now() - t > 5) { await new Promise((f) => setTimeout(f)); if (!wanted()) return null; t = performance.now(); } // never holds up a frame
  }
  return false;
}
/** What part `k` comes to for `me` (-1: somebody who is not in it). state: behind, ahead, tied or watching. win: my outs. split: those that share it, if it is not shared now.
 *  lose: Map from another hand to the cards that give it the part. */
export function sorted({ now, next }, k, me) {
  const was = now[k], mine = me < 0 ? null : was[me], state = mine == null ? "watching" : mine === 0 ? "behind" : mine === 1 ? "ahead" : "tied", win = [], split = [], lose = new Map();
  for (const [card, shares] of next) {
    const is = shares[k];
    if (me >= 0 && is[me] === 1) { if (mine < 1) win.push(card); continue; }
    if (me >= 0 && is[me] > 0) { if (state !== "tied") split.push(card); continue; }
    if (state === "behind") continue;
    is.forEach((x, i) => { if (x && (me >= 0 || !was[i])) lose.set(i, [...lose.get(i) || [], card]); });
  }
  return { state, win, split, lose };
}

const PART = { omaha: "Omaha", high: "High", low: "Low", holdem: "Hold'em", bacc: "Bacc", blackjack: "Blackjack", line: "Omaha" }, NAME = { c: "clubs", d: "diamonds", h: "hearts", s: "spades" };
const count = (n, word = "out") => `${n || "No"} ${word}${n === 1 ? "" : "s"}`;
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };

/** `k`: what table.js lends. cfg, setLook; name(seat): short; suit: paths by letter. */
export function mountOuts(k) {
  const root = el("div", "outs"), button = el("button", "", el("span", "", "Outs"), el("kbd", "", "O")), box = el("section", "list"), tabs = el("div", "tabs"), body = el("p", "cards"), shut = el("button", "shut", "×");
  button.type = shut.type = "button"; button.hidden = box.hidden = true; button.setAttribute("aria-expanded", "false"); shut.setAttribute("aria-label", "Close outs"); box.setAttribute("aria-label", "Outs");
  body.setAttribute("aria-live", "polite"); box.append(tabs, body, shut); root.append(button, box);
  let seen = null, key = "", views = [], at = 0, was = new Map(); // was: the board's run -> the cards that were on its lists

  /** Cards of one kind as white slips, high to low: one for each suit, and suits with the same ranks on one together. */
  function slips(cards) {
    const by = new Map(), same = new Map(); for (const c of [...cards].sort((a, b) => id(b) - id(a))) by.set(c[1], [...by.get(c[1]) || [], c[0] === "T" ? "10" : c[0]]);
    for (const s of "shdc") if (by.has(s)) same.set(by.get(s).join(" "), [...same.get(by.get(s).join(" ")) || [], s]);
    return [...same].map(([ranks, suits]) => {
      const e = el("span", "slip"), t = document.createElement("template"); t.innerHTML = suits.map((s) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${k.suit[s]}"/></svg>`).join("");
      [...t.content.children].forEach((x, i) => { x.style.color = `var(--${suits[i]})`; }); e.style.color = suits.length > 1 ? "#0d0e10" : `var(--${suits[0]})`;
      e.append(t.content, ...ranks.split(" ").map((r) => el("b", "", r))); e.setAttribute("role", "img"); e.setAttribute("aria-label", `${ranks} of ${suits.map((s) => NAME[s]).join(", ")}`); return e;
    });
  }
  const group = (words, cards) => el("span", "group", el("strong", "", words), ...slips(cards));
  /** What is said about one part on one board. */
  function groups(v) {
    const { state, win, split, lose } = v.got, L = [], turn = v.due > 1 ? " on the turn" : "", rivals = [...lose].map(([i, cards]) => [k.name(seen.seats[i]), cards]);
    if (state === "tied") L.push(el("strong", "", "Split now"));
    if (win.length || state === "behind" && !split.length) L.push(group(win.length ? count(win.length) + turn : v.alive === false ? "No outs" : v.due > 1 ? `No outs${turn}${v.alive ? ", needs both cards" : ""}` : "No outs", win));
    if (split.length) L.push(group(`${split.length} to split`, split));
    const all = rivals.length > 2 && [...new Set(rivals.flatMap((r) => r[1]))]; // three names with their cards do not fit on a phone, and what counts is whether the lead goes
    if (all) L.push(group(state === "watching" ? `${all.length} card${all.length === 1 ? " changes" : "s change"} the lead${turn}` : `${all.length} card${all.length === 1 ? " beats" : "s beat"} you${turn}`, all));
    else for (const [name, cards] of rivals) L.push(group(state === "ahead" && rivals.length < 2 ? `${name} has ${count(cards.length)}${turn}` : `${name}: ${count(cards.length)}`, cards));
    if (!rivals.length && !split.length && state !== "behind" && !win.length) L.push(el("strong", "", state === "tied" ? "No card changes it" : state === "ahead" ? v.due > 1 ? "Ahead: no card on the turn beats you" : "No card beats you" : `No outs${turn}`));
    return L;
  }
  const label = (v) => { const { state, win, split } = v.got, n = state === "behind" ? ` ${win.length || !split.length ? win.length : split.length + " split"}` : state === "ahead" ? " ahead" : state === "tied" ? " split" : ""; return v.name + n; };
  function draw() {
    const open = !!views.length && !!k.cfg.outs; button.hidden = !views.length || open; box.hidden = !open; root.classList.toggle("open", open); button.setAttribute("aria-expanded", String(open));
    if (!open) return;
    at = Math.min(at, views.length - 1); const v = views[at];
    tabs.replaceChildren(...views.length > 1 ? views.map((x, i) => { const b = el("button", "", label(x)); b.type = "button"; b.setAttribute("aria-pressed", String(i === at)); b.onclick = (e) => { e.stopPropagation(); at = i; draw(); }; return b; }) : []);
    tabs.hidden = views.length < 2;
    body.replaceChildren(...v.title ? [el("em", "", v.title)] : [], ...groups(v)); fit();
  }
  /** Always all of the cards: smaller rather than cut off. */
  function fit() { for (const size of ["", "small", "tiny"]) { box.dataset.size = size; if (tabs.offsetHeight + body.offsetHeight + 4 <= box.clientHeight && tabs.scrollWidth <= tabs.clientWidth + 1) return; } }
  new ResizeObserver(fit).observe(box);
  function toggle(on = !k.cfg.outs) { k.setLook("outs", on); draw(); if (root.contains(document.activeElement)) (on ? shut : button).focus({ preventScroll: true }); }
  button.onclick = () => toggle(true); shut.onclick = (e) => { e.stopPropagation(); toggle(false); };
  box.onclick = () => { if (views.length > 1) { at = (at + 1) % views.length; draw(); } }; // a big target on a phone: the next part

  /** `x`: {hand, parts, hands, seats, me, boards: [{run, cards, dead, name, title}], lying, square, pot: {who, name}}, all of it open. Null: nothing to say.
   *  boards: those a card is due on next. lying: [run, card] for every board card. Returns those that were outs before they came, to be marked. */
  function see(x) {
    const next = x && JSON.stringify(x); if (next === key) return [];
    const old = views, same = x && seen?.hand === x.hand; key = next || ""; seen = x; views = []; if (!x) { was = new Map(); if (old.length) draw(); return []; }
    if (!same) { at = 0; was = new Map(); }
    const hits = k.cfg.outs ? x.lying.filter(([run, c]) => (was.get(run) || was.get(0))?.has(c)) : [];
    was = new Map();
    for (const b of x.boards) {
      if (!oneDue(x.square, b.cards.length)) continue;
      const got = nextCard(x.parts, x.hands, b.cards, b.dead, x.square, x.pot.who), games = x.parts || ["high"], full = x.square ? 9 : 5;
      for (const [part, p] of games.entries()) if (!settled(p)) {
        const v = { got: sorted(got, part, x.me), due: full - b.cards.length, name: [b.name, games.length > 1 ? PART[p] : ""].filter(Boolean).join(" ") || "Pot", title: [x.pot.name, x.boards.length < 2 ? b.title : ""].filter(Boolean).join(", "), alive: null };
        views.push(v); const { state, win, split, lose } = v.got; was.set(b.run, new Set([...was.get(b.run) || [], ...win, ...(state === "behind" ? split : [...lose.values()].flat())]));
        if (v.due > 1 && v.got.state === "behind" && !v.got.win.length && !v.got.split.length) stillAlive(x.parts, x.hands, b.cards, b.dead, part, x.me, () => key === next, x.pot.who).then((yes) => { if (yes == null || key !== next) return; v.alive = yes; draw(); });
      }
    }
    draw(); return hits;
  }
  return { el: root, see, fit, toggle, on: () => views.length > 0, open: () => !box.hidden };
}
