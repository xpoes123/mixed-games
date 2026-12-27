// Hand history: records hands from the states this browser gets, replays them, and counts your numbers.
// Hands are kept in this browser only. Nothing here talks to the server.
import { LIMITS, anonymize, fromRecord, parse, steps, stringify } from "./handfile.js";
import { equity, strength } from "./review-worker.js";

const KEEP = 200; // hands per table
const ROOM = 2_500_000; // characters for all tables together, so other parts of the page can still save things
const PREFIX = "poker.review."; // then a hash of the table code, never the code itself
const OLD = "poker.hands."; // the first version put the code here
const BIG = 20; // big blinds

// ---- recording. A record is what handfile.js's fromRecord takes, plus done, sure, void and prev.

/** Chips each seat put in, uncalled chips included. */
function paid(log) {
  const put = {}, bet = {};
  let streets = 0;
  for (const { type, seat, amount } of log) {
    if (type === "street" && streets++) for (const s in bet) bet[s] = 0;
    if (!amount || type === "win") continue;
    const add = ["bet", "raise", "complete"].includes(type) ? amount - (bet[seat] || 0) : amount;
    put[seat] = (put[seat] || 0) + add;
    if (type !== "ante") bet[seat] = (bet[seat] || 0) + add;
  }
  return put;
}

/** Stacks before the hand, worked out from any one state of it: the log always goes back to the first blind. */
function starts(hand) {
  const put = paid(hand.log), won = {};
  if (hand.done) {
    const [top, second] = hand.players.map((p) => p.seat).sort((a, b) => (put[b] || 0) - (put[a] || 0));
    put[top] = put[second] || 0; // the part nobody matched went back
    for (const w of hand.wins) won[w.seat] = (won[w.seat] || 0) + w.amount;
  }
  return Object.fromEntries(hand.players.map((p) => [p.seat, p.stack + (put[p.seat] || 0) - (won[p.seat] || 0)]));
}

const names = (cards) => cards.map((c) => c.card || "??");
const known = (cards) => cards.filter((c) => c !== "??").length;

/** One hand as it stands in one state. Hands from `state.history` have no log, so they give the result only. */
export function capture(hand, state, shown = {}, rabbit = null) {
  const log = hand.log || [], start = log.length ? starts(hand) : {}, stakes = { ...state.table.stakes };
  let vague = false;
  if (hand.done && hand.kind !== "flip" && log.length && ["nlhe", "plo", "plo5", "plo6"].includes(hand.game)) {
    // New stakes apply the moment a hand ends, so read this hand's own from its blinds. One that put its player all in may be short.
    const [small, big] = log.filter((e) => e.type === "blind").sort((a, b) => (hand.players.length === 2 ? (b.seat === hand.button) - (a.seat === hand.button) : 0));
    const full = (e) => start[e.seat] > e.amount;
    if (full(big)) {
      if (full(small) || big.amount !== stakes.big_blind) stakes.small_blind = small.amount;
      stakes.big_blind = big.amount;
    } else vague = !full(small) || small.amount !== stakes.small_blind;
  }
  return {
    id: hand.hand, at: state.now, game: hand.game, button: hand.button, stakes, sure: !hand.done, vague,
    me: hand.players.find((p) => p.person === state.you.id)?.seat ?? null,
    players: hand.players.map((p) => ({
      seat: p.seat, name: p.name, start: start[p.seat] ?? null, end: hand.done ? p.stack : null,
      folded: p.folded, shown: p.shown, mucked: p.mucked, cards: names(p.cards),
    })),
    board: names(hand.board), boards: hand.boards?.map(names) || null, log: log.map((e) => ({ ...e })), wins: hand.wins.map((w) => ({ ...w })),
    extra: Object.fromEntries(Object.entries(shown).map(([seat, cards]) => [seat, names(cards)])),
    rabbit: rabbit ? names(rabbit.cards) : [], // cards that would have come: never part of the board
    done: hand.done, complete: hand.done && log.length > 0,
  };
}

/** Two views of the same hand. Neither may lose what the other knew: own cards vanish from the states soon after a hand. */
export function merge(a, b) {
  const longer = (x, y) => (y.length > x.length ? y : x), extra = { ...a.extra };
  for (const s in b.extra) extra[s] = longer(extra[s] || [], b.extra[s]);
  return {
    ...a, at: Math.min(a.at, b.at), stakes: a.sure || !b.sure ? a.stakes : b.stakes, sure: a.sure || b.sure, me: a.me ?? b.me,
    board: longer(a.board, b.board), boards: a.boards && b.boards ? a.boards.map((x, i) => longer(x, b.boards[i])) : a.boards || b.boards || null, log: longer(a.log, b.log), wins: longer(a.wins, b.wins), extra, rabbit: longer(a.rabbit || [], b.rabbit || []),
    done: a.done || b.done, complete: a.complete || b.complete,
    players: a.players.map((p) => {
      const q = b.players.find((x) => x.seat === p.seat) || p;
      return { ...p, start: p.start ?? q.start, end: p.end ?? q.end, folded: p.folded || q.folded, shown: p.shown || q.shown,
        mucked: p.mucked || q.mucked, cards: known(q.cards) > known(p.cards) ? q.cards : p.cards };
    }),
  };
}

/** The checked hand, or null when only its result is known. What does not add up is kept as incomplete, never as a full hand. */
export function compile(rec) {
  if (rec.void || rec.players.some((p) => p.start === null)) return null;
  const less = { ...rec, complete: false }, bare = { ...less, log: [] };
  // vague: only seen once it was over, and the blinds do not tell what the stakes were.
  for (const r of rec.vague && !rec.sure ? [bare] : rec.complete ? [rec, less, bare] : [less, bare]) {
    try {
      const hand = fromRecord(r);
      if (hand.results.every((x) => x.stack === rec.players.find((p) => p.seat === x.seat).end)) return hand;
    } catch { /* not a sound hand: try with less of it */ }
  }
  return null;
}

// ---- what the list and the numbers need to know about a hand

const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const seatOf = (list, seat) => list.find((x) => x.seat === seat);
const PLAYED = ["call", "bet", "raise", "complete"];

/** hand: a checked hand, or null to use what the record knows. */
export function facts(hand, rec) {
  const { me } = hand || rec;
  const about = (wins, stakes) => {
    const pot = sum(wins.map((w) => w.amount));
    return { me, wins, pot, showdown: wins.some((w) => w.hand), won: sum(wins.filter((w) => w.seat === me).map((w) => w.amount)),
      big: pot >= BIG * (stakes.big_blind || stakes.small_bet) };
  };
  if (!hand) {
    const mine = seatOf(rec.players, me), f = about(rec.wins, rec.stakes);
    return { ...f, players: rec.players, cards: mine?.cards || [], board: rec.board, net: null, folded: Boolean(mine?.folded), foldedOn: null,
      atShowdown: Boolean(mine) && f.showdown && !mine.folded, complete: false, done: rec.done, void: Boolean(rec.void),
      played: Boolean(mine) && !mine.folded && (f.won > 0 || rec.board.length > 0), against: [] };
  }
  const states = steps(hand), end = states.at(-1), gap = hand.actions.find((a) => a.type === "gap");
  const f = about(gap ? gap.wins : hand.actions.filter((a) => a.type === "win"), hand.stakes);
  const mine = me === null ? [] : states.filter((s) => s.seat === me), first = hand.game.streets[0].name, chosen = mine.filter((s) => PLAYED.includes(s.type));
  const folded = me !== null && end.folded.includes(me), foldedOn = mine.find((s) => s.type === "fold")?.street ?? null;
  const sawFlop = me !== null && foldedOn !== first && end.board.length >= 3, after = me === null ? null : seatOf(hand.results, me).stack;
  return {
    ...f, players: hand.seats, states, board: end.board, cards: me === null ? [] : end.cards[me].map((c) => c.card || "??"),
    net: after === null ? null : after - seatOf(hand.seats, me).stack, folded, foldedOn, atShowdown: me !== null && f.showdown && !folded,
    complete: hand.complete, done: f.wins.length > 0, void: false, sawFlop,
    vpip: chosen.some((s) => s.street === first), pfr: chosen.some((s) => s.street === first && s.type !== "call"),
    played: chosen.length > 0 || sawFlop && !(gap && folded),
    against: f.showdown ? hand.seats.map((s) => s.seat).filter((s) => s !== me && end.revealed.includes(s) && !end.folded.includes(s)
      && end.cards[s].length && end.cards[s].every((c) => c.card)) : [],
  };
}

/** all: facts of the hands of one table, oldest first. Shares are counted on hands seen from start to end. */
export function stats(all) {
  const mine = all.filter((f) => f.me !== null && !f.void), whole = mine.filter((f) => f.complete), flops = whole.filter((f) => f.sawFlop);
  const downs = flops.filter((f) => f.atShowdown), line = [0], count = (list, key) => [list.filter((f) => f[key]).length, list.length];
  for (const f of mine) if (f.net !== null) line.push(line.at(-1) + f.net);
  return { hands: mine.length, partial: mine.length - whole.length, noNet: mine.filter((f) => f.net === null).length,
    vpip: count(whole, "vpip"), pfr: count(whole, "pfr"), showdown: count(flops, "atShowdown"), won: count(downs, "won"),
    biggest: Math.max(0, ...mine.map((f) => f.won)), net: line.at(-1), line };
}

/** What a call costs and can win at a step where someone has to act. Chips of others beyond your stack are not yours to win. */
export function odds(s) {
  if (!s.to_call) return null;
  const mine = s.put[s.to_act] + s.to_call, win = sum(Object.entries(s.put).map(([seat, n]) => (Number(seat) === s.to_act ? n : Math.min(n, mine))));
  return { call: s.to_call, win, need: s.to_call / (win + s.to_call) };
}

// ---- words

const num = (n) => n.toLocaleString("en-US");
const signed = (n) => (n > 0 ? `+${num(n)}` : n < 0 ? `\u2212${num(-n)}` : "0");
const listed = (xs) => (xs.length < 3 ? xs.join(" and ") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`);
const lower = (t) => t[0].toLowerCase() + t.slice(1);
const cap = (t) => t[0].toUpperCase() + t.slice(1);
/** "Flush" -> "a flush", to follow "with". */
const made = (t) => (/^(Straight|Flush|Full house)/.test(t) ? `a ${lower(t)}` : lower(t));
const percent = (x) => (x > 0 && x < .01 ? "under 1%" : x < 1 && x > .99 ? "over 99%" : `${Math.round(100 * x)}%`);

const HALF = { high: "high", low: "low", omaha: "Omaha", draw: "draw", bacc: "baccarat", blackjack: "blackjack" };
/** What a pot was won with. Baccarat and blackjack hands are numbers. */
const using = (w) => (/^\d+$/.test(w.hand) ? `${w.hand} in ${HALF[w.half] || "the side hand"}` : made(w.hand));

/** How it ended, in one line. you: hand.me is the person reading. */
export function result(f, you = true) {
  if (f.void) return "Cancelled, bets returned";
  if (!f.done) return "The end was not seen";
  const best = f.wins[0]?.hand ? using(f.wins[0]) : "", seats = [...new Set(f.wins.map((w) => w.seat))];
  const who = listed(seats.map((s) => seatOf(f.players, s).name));
  if (you && f.me !== null) {
    const own = f.wins.filter((w) => w.seat === f.me), others = f.wins.filter((w) => w.seat !== f.me);
    if (own.length) {
      const how = own[0].hand ? ` with ${using(own[0])}` : "";
      if (own.some((w) => others.some((o) => o.pot === w.pot && o.half === w.half && o.run === w.run))) return `Split${how}`;
      return others.length ? `Won part of it${how}` : how ? `Won${how}` : "Won, all others folded";
    }
    if (f.folded) return !f.foldedOn ? "Folded" : f.foldedOn === "preflop" ? "Folded before the flop" : `Folded on the ${f.foldedOn}`;
    return `${who} won${seats.length === 1 && best ? ` with ${best}` : ""}`;
  }
  return `${who} won ${num(f.pot)}${seats.length === 1 && best ? ` with ${best}` : ""}`;
}

/** What happened in one step. who(seat) gives a name, or null for you. */
function sentence(s, hand, who) {
  const name = who(s.seat), say = (you, they, more = "") => `${name === null ? `You ${you}` : `${name} ${they}`}${more}${s.all_in ? ", all in" : ""}`;
  const a = hand.actions[s.n - 1], n = s.amount === null ? "" : ` ${num(s.amount)}`;
  switch (s.type) {
    case "fold": return say("fold", "folds");
    case "check": return say("check", "checks");
    case "call": return say("call", "calls", n);
    case "bet": return say("bet", "bets", n);
    case "raise": return say("raise", "raises", ` to${n}`);
    case "complete": return say("complete", "completes", ` to${n}`);
    case "ante": case "blind": case "bring_in": return say("post", "posts", n);
    case "draw": return a.cards.length ? say("draw", "draws", ` ${a.cards.length}`) : say("stand pat", "stands pat");
    case "return": return `${num(s.amount)} not called, back to ${name ?? "you"}`;
    case "show": return say("show", "shows");
    case "muck": return say("muck", "mucks");
    case "win": return say("win", "wins", `${n}${a.hand ? ` with ${made(a.hand)}` : ""}`);
    default: return "";
  }
}

/** Several pots won by one player with one hand read as one win. */
function gather(wins, hand) {
  const out = [], key = (s) => `${s.seat} ${hand.actions[s.n - 1].hand} ${hand.actions[s.n - 1].half}`;
  for (const s of wins) {
    const same = out.find((x) => key(x) === key(s));
    if (same) same.amount += s.amount; else out.push({ ...s });
  }
  return out;
}

/** Plain text for a chat. The only cards in it are the exporter's own, shown cards and the board. */
export function asText(hand) {
  const f = facts(hand), who = (seat) => seatOf(hand.seats, seat)?.name ?? "", { small_blind: sb, big_blind: bb, small_bet: bet } = hand.stakes;
  const lines = [`${hand.game.name} ${bb ? `${sb}/${bb}` : bet}`,
    hand.seats.map((s) => `${s.name} ${num(s.stack)}${s.seat === hand.button ? " (button)" : ""}`).join(", ")];
  if (f.cards.length && known(f.cards) === f.cards.length) lines.push(`${who(f.me)} has ${f.cards.join(" ")}`);
  let title = "Blinds", row = [];
  const next = (t) => { if (row.length || !["Blinds", "Showdown", "Preflop"].includes(title)) lines.push(row.length ? `${title}: ${row.join(", ")}` : title); title = t; row = []; };
  for (const s of f.states) {
    const a = hand.actions[s.n - 1];
    if (s.type === "street") next(cap(s.street));
    else if (s.type === "board") title += ` ${a.cards.join(" ")} (pot ${num(s.pot)})`;
    else if (s.type === "show" || s.type === "muck") {
      if (title !== "Showdown" && title !== "Result") next("Showdown");
      row.push(s.type === "muck" ? sentence(s, hand, who) : `${who(s.seat)} shows ${a.cards.join(" ")}`);
    } else if (s.type === "gap") {
      next("Rest of the hand");
      row.push("betting not seen");
      if (s.board.length) row.push(`board ${s.board.join(" ")}`);
      for (const seat of [f.me, ...f.against].filter((x) => x !== null && s.revealed.includes(x))) row.push(`${who(seat)} shows ${s.cards[seat].map((c) => c.card).join(" ")}`);
      next("Result");
      row.push(result(f, false));
    } else if (s.type === "win") {
      if (title === "Result") continue;
      next("Result");
      row.push(...gather(f.states.filter((x) => x.type === "win"), hand).map((x) => sentence(x, hand, who)));
    } else if (s.type !== "deal") row.push(sentence(s, hand, who));
  }
  next("");
  return lines.join("\n");
}

/** For a file. Cards: leave out own cards nobody saw. Names: Seat 1 and so on. */
export function forFile(hand, { hideCards, hideNames }) {
  const bare = anonymize(hand), out = { ...hand };
  if (hideCards) Object.assign(out, { actions: bare.actions, me: null });
  if (hideNames) { out.seats = bare.seats; delete out.id; delete out.at; }
  return out;
}

/** Which steps of a hand to stop on: every decision and every visible change, with the blinds and the deal as one. */
export function stops(states) {
  const lead = states.findIndex((s) => !["ante", "blind", "street", "deal"].includes(s.type)), out = [Math.max(0, lead - 1)];
  for (let i = Math.max(lead, 1); i < states.length; i++) {
    const { type } = states[i], next = states[i + 1]?.type;
    if (["street", "deal", "reshuffle"].includes(type)) continue;
    if (["show", "muck"].includes(type) && ["show", "muck"].includes(next) || type === "win" && ["win", "show"].includes(next)) continue; // cards shown by choice come with the result
    out.push(i);
  }
  return out;
}

// ---- storage: one entry per hand, so two tabs never overwrite each other's hands

/** The name a table's hands are kept under. The code opens the table, so it must not lie around in storage. */
export async function tableId(code) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
  return [...new Uint8Array(hash)].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Hands from the first version, of every table: moved under the hash, and the keys with the code in them deleted. */
export async function moveOld(storage) {
  const keys = Array.from({ length: storage.length }, (_, i) => storage.key(i)).filter((k) => k?.startsWith(OLD));
  for (const key of keys) {
    const [code, id] = key.slice(OLD.length).split("."), to = id && `${PREFIX}${await tableId(code)}.${id}`, text = storage.getItem(key);
    storage.removeItem(key);
    try { if (to && text !== null && storage.getItem(to) === null) storage.setItem(to, text); } catch { /* full: the code going away matters more */ }
  }
}

/** Items are {id, rec} while a hand can still change and {id, hand, rabbit} once it is over. Holds hands in memory until open(). */
export class Store {
  constructor(storage, onchange = () => {}) {
    this.key = null;
    this.storage = storage;
    this.onchange = onchange;
    this.items = new Map();
    this.skip = new Set(); // cleared hands the server still lists
    this.saving = Boolean(storage);
    this.live = null;
  }

  /** Starts saving under this table's id, together with what came in before. */
  open(id) {
    const early = [...this.items.values()], cleared = this.skip;
    this.key = `${PREFIX}${id}.`;
    try {
      this.keys().filter((k) => k.startsWith(this.key)).forEach((k) => this.load(k, this.storage.getItem(k)));
      this.trim(ROOM);
    } catch { this.saving = false; }
    if (cleared.size) this.write(`${this.key}skip`, JSON.stringify([...this.skip = new Set([...this.skip, ...cleared])]));
    for (const item of early) if (!this.skip.has(item.id)) this.put(this.items.get(item.id)?.hand ? this.items.get(item.id) : item);
    this.onchange();
  }

  keys() { return Array.from({ length: this.storage.length }, (_, i) => this.storage.key(i)).filter((k) => k?.startsWith(PREFIX)); }

  load(key, text) {
    const id = key.slice(this.key.length);
    if (id === "skip") { this.skip = new Set(JSON.parse(text || "[]")); return; }
    if (text === null) { this.items.delete(id); return; }
    try {
      const { rec, hand, rabbit = [] } = JSON.parse(text), mine = this.items.get(id);
      if (hand) facts(hand); // throws when it is not a sound hand
      else if (!rec.players || !rec.log) return;
      if (hand) this.items.set(id, { id, hand, rabbit });
      else if (!mine?.hand) this.items.set(id, { id, rec: mine ? merge(mine.rec, rec) : rec });
    } catch { /* not ours, or from an older version */ }
  }

  /** Another tab changed something. */
  heard(e) {
    if (e.key === null) this.items.clear();
    else if (this.key && e.key.startsWith(this.key)) this.load(e.key, e.newValue);
    else return;
    this.onchange();
  }

  put(item) {
    this.items.set(item.id, item);
    this.write(this.key + item.id, JSON.stringify(item.hand ? { hand: item.hand, rabbit: item.rabbit } : { rec: item.rec }));
  }

  write(key, text) {
    if (!this.storage || !this.key) return;
    for (const room of [null, ROOM / 2, ROOM / 8]) {
      try {
        if (room) this.trim(room);
        this.storage.setItem(key, text);
        this.saving = true;
        return;
      } catch { /* full: make room and try again */ }
    }
    this.saving = false;
  }

  forget(id) {
    this.items.delete(id);
    try { if (this.key) this.storage.removeItem(this.key + id); } catch { /* blocked */ }
  }

  /** Drops the oldest hands of other tables until everything fits. */
  trim(room) {
    const all = this.keys().map((k) => [k, this.storage.getItem(k) || ""]);
    let size = sum(all.map(([k, v]) => k.length + v.length));
    if (size <= room) return;
    const when = (v) => { try { const { rec, hand } = JSON.parse(v); return (rec || hand).at; } catch { return 0; } };
    for (const [k, v] of all.filter(([x]) => !x.startsWith(this.key)).sort((a, b) => when(a[1]) - when(b[1]))) {
      if (size <= room) return;
      this.storage.removeItem(k);
      size -= k.length + v.length;
    }
  }

  absorb(rec) {
    const old = this.items.get(rec.id);
    if (old?.hand || this.skip.has(rec.id)) return;
    const next = old ? merge(old.rec, rec) : rec;
    if (!old || JSON.stringify(next) !== JSON.stringify(old.rec)) this.put({ id: rec.id, rec: next });
  }

  /** Every state of the table comes through here, in order, possibly with gaps. */
  take(state) {
    const { hand, history } = state;
    this.live = hand && !hand.done ? hand.hand : null;
    if (hand) {
      const rec = capture(hand, state, hand.done ? state.shown : {}, hand.done ? state.rabbit : null);
      if (!hand.done) rec.prev = history.at(-1)?.hand ?? null;
      this.absorb(rec);
    }
    let before = null;
    history.forEach((h, i) => {
      const old = this.items.get(h.hand);
      // Hands that were missed go right after the one before them.
      if (!old?.hand) this.absorb({ ...capture(h, state, h.shown, h.rabbit), at: before === null ? state.now - history.length + i : before + 1 });
      const item = this.items.get(h.hand);
      if (item) before = (item.hand || item.rec).at;
    });
    for (const { id, rec } of [...this.items.values()]) {
      if (!rec || id === hand?.hand) continue;
      if (rec.done) {
        const sound = compile(rec);
        if (sound) this.put({ id, hand: sound, rabbit: rec.rabbit || [] });
      } else if (!rec.void && rec.prev !== undefined && !history.some((h) => h.hand === id)
        && (rec.prev === null ? history.length < 10 : history.some((h) => h.hand === rec.prev))) {
        this.put({ id, rec: { ...rec, void: true } }); // the hand before it is listed and it is not: it was cancelled
      }
    }
    const extra = this.sorted().slice(0, -KEEP);
    extra.forEach((x) => this.forget(x.id));
  }

  /** Oldest first, without the hand being played. */
  sorted() {
    const at = (x) => (x.hand || x.rec).at;
    return [...this.items.values()].filter((x) => x.id !== this.live).sort((a, b) => at(a) - at(b));
  }

  clear(state) {
    this.skip = new Set([...(state?.history || []).map((h) => h.hand), ...(state?.hand?.done ? [state.hand.hand] : [])]);
    this.write(`${this.key}skip`, JSON.stringify([...this.skip]));
    this.sorted().forEach((x) => this.forget(x.id));
  }
}

// ---- the page

function el(tag, cls = "", text = null, ...kids) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== null) e.textContent = text;
  if (tag === "button") e.type = "button";
  e.append(...kids);
  return e;
}
function svg(tag, attrs, ...kids) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  e.append(...kids);
  return e;
}
const icon = (d) => svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true", class: "rv-icon" }, svg("path", { d }));
function button(cls, label, onclick, ...kids) {
  const b = el("button", cls, kids.length ? null : label, ...kids);
  if (kids.length) b.setAttribute("aria-label", label);
  b.addEventListener("click", onclick);
  return b;
}

const SUIT = {
  s: "M12 2C9 7 3 10 3 15a4.6 4.6 0 0 0 8 3c0 2-1 3.400-2.400 4h6.800C14 21.400 13 20 13 18a4.600 4.600 0 0 0 8-3c0-5-6-8-9-13z",
  h: "M12 21.500C5 16 2 12.500 2 8.500A5.300 5.300 0 0 1 12 6a5.300 5.300 0 0 1 10 2.500c0 4-3 7.500-10 13z",
  d: "M12 1.500L20.500 12 12 22.500 3.500 12z",
  c: "M12 2a4.700 4.700 0 0 0-4.100 7A4.700 4.700 0 1 0 11 16.600c-.1 2.400-.9 4.400-2.400 5.400h6.800c-1.500-1-2.300-3-2.400-5.400A4.700 4.700 0 1 0 16.100 9 4.700 4.700 0 0 0 12 2z",
};
const SUIT_NAME = { s: "spades", h: "hearts", d: "diamonds", c: "clubs" };
let art = null; // the table's own drawings: back() and chip(n) give new elements
/** card: "Ah", or "??" for a back. */
function cardEl(card, cls = "") {
  if (card === "??") {
    const back = el("span", `rv-card back ${cls}`);
    if (art) back.append(art.back());
    back.setAttribute("role", "img");
    back.setAttribute("aria-label", "Face down");
    return back;
  }
  const rank = card[0] === "T" ? "10" : card[0], e = el("span", `rv-card ${card[1]} ${cls}`, null, el("b", "", rank), svg("svg", { viewBox: "0 0 24 24" }, svg("path", { d: SUIT[card[1]] })));
  e.setAttribute("role", "img");
  e.setAttribute("aria-label", `${rank} of ${SUIT_NAME[card[1]]}`);
  return e;
}
const cardRow = (cards, cls = "") => el("span", `rv-cards ${cls}`, null, ...cards.map((c) => cardEl(c)));

/** One chip as on the table. */
const chips = (n) => el("span", "rv-chips", null, ...(art ? [art.chip(n)] : []));

const FILTERS = [
  ["played", "Played", "You put chips in by choice, or saw a flop", (f) => f.played],
  ["won", "Won", "You won chips, split pots included", (f) => f.won > 0],
  ["showdown", "Showdown", "At least two players got to the end", (f) => f.showdown],
  ["big", "Big pots", `${BIG} big blinds or more`, (f) => f.big],
];
const clock = (at) => new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const day = (at) => new Date(at).toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });

async function toClipboard(text, near) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = el("textarea"); // no clipboard access: the old way, inside the dialog because the rest of the page is inert
    box.value = text;
    near.append(box);
    box.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { /* not allowed either */ }
    box.remove();
    return ok;
  }
}

export function mountReview(root, { code, art: drawings }) {
  art = drawings;
  let storage = null;
  try { storage = window.localStorage; } catch { /* blocked */ }
  const store = new Store(storage, () => shown() && drawAll());
  if (storage) (async () => { await moveOld(storage); store.open(await tableId(code)); })().catch(() => { store.saving = false; });
  const on = new Set(), cache = new Map(), rows = new Map(), chances = new Map();
  let imported = [], tab = "hands", picked = null, at = 0, list = [], state = null, worker = null, drawn = "", wanted = null;

  // The page owns `root` and shows it by `hidden`; it covers the table but not the side panel.
  const box = el("div", "rv"), outer = el("div", "rv-outer", null, box), sheet = el("dialog", "rv-sheet");
  box.tabIndex = -1;
  const shown = () => !root.hidden, wide = () => outer.clientWidth >= 820, close = () => { if (sheet.open) sheet.close(); root.hidden = true; };

  /** {id, hand, rec, f} for an item, worked out once per version of it. */
  function look(item) {
    const source = item.hand || item.rec, old = cache.get(item.id);
    if (old?.source === source) return old;
    const hand = item.hand || compile(item.rec), view = { id: item.id, at: source.at, source, hand, f: facts(hand, item.rec), rec: item.rec, own: !item.foreign, rabbit: item.rabbit || item.rec?.rabbit || [] };
    cache.set(item.id, view);
    return view;
  }

  // ---- top

  const tabs = el("div", "rv-tabs"), turn = button("btn small red", "Your turn", close);
  tabs.setAttribute("role", "tablist");
  turn.hidden = true;
  const tabButtons = [["hands", "Hands"], ["stats", "Stats"], ["imported", "Imported"]].map(([key, label]) => {
    const b = button("", label, () => { tab = key; picked = null; box.dataset.view = "list"; drawAll(); });
    b.dataset.tab = key;
    b.setAttribute("role", "tab");
    tabs.append(b);
    return b;
  });
  const head = el("header", "rv-head", null, tabs, turn, button("icon", "Close", close, icon("M6 6l12 12M18 6L6 18")));
  const side = el("section", "rv-list"), pane = el("section", "rv-detail"), numbers = el("section", "rv-stats");
  box.append(head, side, pane, numbers);
  root.append(outer, sheet);

  // ---- list

  const filters = el("div", "rv-filters"), ol = el("ol", "rv-rows"), foot = el("footer", "rv-foot"), importer = el("div", "rv-import"), empty = el("p", "rv-empty");
  for (const [key, label, title] of FILTERS) {
    const b = button("rv-pill", label, () => { if (!on.delete(key)) on.add(key); b.setAttribute("aria-pressed", on.has(key)); drawAll(); });
    b.title = title;
    b.setAttribute("aria-pressed", "false");
    filters.append(b);
  }
  side.append(filters, importer, empty, ol, foot);

  function row(v) {
    const { f } = v, b = button("rv-row", "", () => pick(v.id), "");
    b.removeAttribute("aria-label");
    const cards = f.cards.length ? cardRow(f.cards, f.folded ? "dim" : "") : el("span", "rv-none", v.own ? "Not dealt in" : "Cards not known");
    b.append(el("span", "rv-row-cards", null, cards, cardRow(f.board)),
      el("span", `rv-net${v.own && f.net > 0 ? " up" : ""}`, v.own && f.net !== null ? signed(f.net) : ""),
      el("span", "rv-how", result(f, v.own)), el("span", "rv-when", !v.hand ? "Result only" : f.complete ? (v.at ? clock(v.at) : "") : "Incomplete"));
    return el("li", "", null, b);
  }

  function drawList() {
    const items = tab === "imported" ? imported : store.sorted().reverse(), all = items.map(look);
    list = tab === "imported" ? all : all.filter((v) => FILTERS.every(([key, , , test]) => !on.has(key) || test(v.f)));
    const live = new Set(items.map((x) => x.id));
    for (const id of rows.keys()) if (!live.has(id)) { rows.delete(id); cache.delete(id); }
    const nodes = list.map((v) => {
      let r = rows.get(v.id);
      if (r?.source !== v.source) rows.set(v.id, r = { source: v.source, li: row(v) });
      if (v.id === picked) r.li.firstChild.setAttribute("aria-current", "true"); else r.li.firstChild.removeAttribute("aria-current");
      return r.li;
    });
    const key = nodes.length && list.map((v) => v.id).join();
    if (key !== drawn || nodes.some((n, i) => ol.children[i] !== n)) ol.replaceChildren(...nodes);
    drawn = key;
    filters.hidden = tab !== "hands";
    importer.hidden = tab !== "imported";
    empty.hidden = list.length > 0;
    empty.textContent = tab === "imported" ? "Open a hand file from a friend, or one you saved before." : all.length ? "No hand fits these filters." : "Hands show up here when they end.";
    drawFoot(all.length);
  }

  function drawFoot(total) {
    const files = list.filter((v) => v.hand), left = list.length - files.length, own = tab === "hands";
    const send = button("btn small", !files.length ? "Export" : `Export ${files.length === 1 ? "1 hand" : `${files.length} hands`}`, () => openExport(files, left));
    send.disabled = !files.length;
    const wipe = button("btn small", own ? "Clear" : "Remove all", () => {
      const yes = button("btn small red", `Delete ${total === 1 ? "1 hand" : `${total} hands`}`, () => {
        if (own) store.clear(state); else imported = [];
        picked = null;
        box.dataset.view = "list";
        drawAll();
        box.focus();
      });
      foot.replaceChildren(yes, button("btn small", "Keep", () => drawFoot(total)));
      yes.focus();
    });
    wipe.disabled = !total;
    foot.replaceChildren(send, wipe, el("p", "", !own ? "Not saved. Gone when you close the page."
      : store.saving ? `Saved in this browser only. Last ${KEEP} hands.` : "This browser is not saving hands. They are gone when you close the page."));
  }

  // ---- import and export

  const file = el("input"), paste = el("textarea"), report = el("div", "rv-report");
  file.type = "file";
  file.accept = ".json,application/json,text/plain";
  file.hidden = true;
  paste.rows = 3;
  paste.placeholder = "Or paste a hand here";
  paste.setAttribute("aria-label", "Paste a hand");
  paste.spellcheck = false;
  report.setAttribute("role", "status");
  function add(text) {
    const { hands, errors } = parse(text), have = new Set(imported.map((x) => x.text));
    let fresh = 0;
    for (const hand of hands) {
      const same = JSON.stringify(hand);
      if (have.has(same)) continue;
      have.add(same);
      imported.push({ id: `import-${crypto.getRandomValues(new Uint32Array(2)).join("-")}`, hand, text: same, foreign: true });
      fresh++;
    }
    const again = hands.length - fresh;
    report.replaceChildren(el("p", "", `${fresh === 1 ? "1 hand" : `${fresh} hands`} added${again ? `, ${again} already here` : ""}${errors.length ? `, ${errors.length} not read` : ""}.`),
      ...errors.slice(0, 5).map((e) => el("p", "bad", `${e.hand ? `Hand ${e.hand}: ` : ""}${e.action ? `action ${e.action}, ` : ""}${e.message}`)));
    if (hands.length) paste.value = "";
    drawAll();
  }
  file.addEventListener("change", async () => {
    const f = file.files[0];
    file.value = "";
    if (!f) return;
    if (f.size > LIMITS.bytes) return report.replaceChildren(el("p", "bad", `This file is over ${LIMITS.bytes / 1048576} MB.`));
    try { add(await f.text()); } catch { report.replaceChildren(el("p", "bad", "This file could not be read.")); }
  });
  importer.append(el("div", "rv-line", null, button("btn small", "Open a file", () => file.click()), button("btn small", "Add pasted text", () => paste.value.trim() ? add(paste.value) : paste.focus())), file, paste, report);

  const said = (b, text) => { const old = b.textContent; b.textContent = text; setTimeout(() => { b.textContent = old; }, 1600); };
  function openExport(views, left = 0) {
    const check = (label, checked) => {
      const input = el("input");
      input.type = "checkbox";
      input.checked = checked;
      return [input, el("label", "check", null, input, el("span", "", label))];
    };
    const [cards, cardsRow] = check("Leave out my cards that nobody saw", true), [people, peopleRow] = check("Replace names with Seat 1, Seat 2", false);
    const text = () => {
      const hands = views.map((v) => forFile(v.hand, { hideCards: cards.checked, hideNames: people.checked }));
      return stringify(hands.length === 1 ? hands[0] : hands);
    };
    const save = button("btn white wide", "Save file", () => {
      const a = el("a"), url = URL.createObjectURL(new Blob([text()], { type: "application/json" }));
      a.href = url;
      a.download = `poker-${views.length === 1 ? "hand" : "hands"}-${new Date().toLocaleDateString("sv")}.json`;
      sheet.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      sheet.close();
    });
    const copy = button("btn wide", "Copy", async () => said(copy, await toClipboard(text(), sheet) ? "Copied" : "Copying is blocked"));
    sheet.replaceChildren(el("h2", "", `Export ${views.length === 1 ? "1 hand" : `${views.length} hands`}`), cardsRow, peopleRow,
      ...(left ? [el("p", "note", `${left} known by result only ${left === 1 ? "is" : "are"} left out.`)] : []), save, copy);
    sheet.setAttribute("aria-label", "Export");
    sheet.showModal();
  }
  sheet.addEventListener("click", (e) => { if (e.target === sheet) sheet.close(); });

  // ---- one hand

  let view = null, seen = [], parts = null;

  function pick(id, focus = true) {
    picked = id;
    at = 0;
    box.dataset.view = "detail";
    drawAll();
    if (focus && !wide()) parts?.next.focus();
  }

  /** A hand this cannot draw still shows how it ended. */
  function drawDetail() {
    const v = list.find((x) => x.id === picked) || null;
    if (v === view && v) return;
    try { fill(v); } catch (e) {
      if (!v || v.broken) throw e;
      v.broken = true;
      view = null;
      fill(v);
    }
  }
  function fill(v) {
    const same = view && v && view.id === v.id;
    view = v;
    parts = null;
    pane.replaceChildren();
    if (!v) { pane.append(el("p", "rv-empty", list.length ? "Pick a hand." : "")); return; }
    if (!same) at = 0;
    const back = button("rv-back", "All hands", () => { box.dataset.view = "list"; rows.get(picked)?.li.firstChild.focus(); }, icon("M15 5l-7 7 7 7"), el("span", "", "Back"));
    back.removeAttribute("aria-label");
    const { f } = v, hand = v.broken ? null : v.hand, top = el("div", "rv-top", null, back,
      el("h2", "", hand ? `${hand.game.name} ${hand.stakes.big_blind ? `${hand.stakes.small_blind}/${hand.stakes.big_blind}` : hand.stakes.small_bet}` : "Result only"),
      el("span", "rv-when", null, ...(v.at && (hand || v.f.void) ? [el("span", "rv-day", `${day(v.at)}, `), clock(v.at)] : [])));
    pane.append(top);
    if (!hand) {
      const lines = el("dl", "rv-facts");
      const line = (k, ...x) => lines.append(el("dt", "", k), el("dd", "", null, ...x));
      if (v.rec?.boards) v.rec.boards.forEach((b, i) => line(i ? "Second board" : "First board", cardRow(b)));
      else if (f.board.length) line("Board", cardRow(f.board));
      if (f.cards.length) line("You", cardRow(f.cards));
      for (const p of f.players) if (p.seat !== f.me && known(p.cards)) line(p.name, cardRow(p.cards));
      if (v.rabbit.length) line("Would have come", cardRow(v.rabbit));
      line("Result", result(f, v.own));
      if (f.wins.some((w) => w.half || w.run)) for (const w of f.wins) line(seatOf(f.players, w.seat).name,
        [num(w.amount), w.half && `${cap(HALF[w.half] || w.half)} half`, w.hand, w.run && (w.run > 1 ? "second board" : "first board")].filter(Boolean).join(", "));
      if (f.wins.length) line("Pot", num(f.pot));
      pane.append(el("div", "rv-scroll", null, el("p", "note", f.void ? "The table stopped this hand and gave every bet back."
        : v.broken || v.rec?.log.length ? "This hand cannot be replayed step by step. This is how it ended." : "This browser was not connected during the hand, so only the end is known."), lines));
      return;
    }
    seen = stops(f.states);
    const go = (n) => () => show(n()), end = () => seen.length - 1;
    const street = (n) => seen.findIndex((i) => f.states[i].board.length >= n);
    const table = el("div", "rv-table"), caption = el("p", "rv-say"), price = el("p", "rv-price");
    const rabbit = el("div", "rv-rabbit", null, el("span", "", "Would have come"), cardRow(v.rabbit));
    caption.setAttribute("aria-live", "polite");
    const jumps = [["Start", () => 0], ...(f.states.some((s) => s.type === "board" || s.type === "gap" && s.board.length)
      ? [["Flop", () => street(3)], ["Turn", () => street(4)], ["River", () => street(5)]] : []), ["End", end]].map(([label, n]) => {
      const b = button("rv-jump", label, go(n));
      b.disabled = n() < 0;
      return [b, n];
    });
    const prev = button("rv-step", "Back one step", go(() => at - 1), icon("M15 5l-7 7 7 7")), next = button("rv-step main", "Next step", go(() => at + 1), icon("M9 5l7 7-7 7"));
    const count = el("span", "rv-count");
    const review = el("table", "rv-review"), note = el("p", "note");
    const copy = button("btn small", "Copy hand as text", async () => said(copy, await toClipboard(asText(hand), box) ? "Copied" : "Copying is blocked"));
    const mine = f.cards.length && known(f.cards) === f.cards.length;
    pane.append(el("div", "rv-scroll", null, table, el("div", "rv-now", null, caption, price, rabbit), review, note,
      el("div", "rv-share", null, copy, button("btn small", "Export", () => openExport([v])),
        el("p", "note", mine ? `The text includes ${v.own ? "your cards" : "the saved player's cards"}, ${f.cards.join(" ")}, and every card that was shown.` : "The text includes every card that was shown."))),
      el("div", "rv-controls", null, el("div", "rv-jumps", null, ...jumps.map(([b]) => b)), el("div", "rv-steps", null, prev, count, next)));
    parts = { table, rabbit, caption, price, jumps, prev, next, count, review, note };
    drawReview();
    show(Math.min(at, seen.length - 1));
  }

  function show(n) {
    if (!parts || n < 0 || n >= seen.length) return;
    at = n;
    const { hand, f, own } = view, i = seen[n], s = f.states[i], last = n === seen.length - 1;
    const who = (seat) => (own && seat === hand.me ? null : seatOf(hand.seats, seat)?.name ?? "");
    // Steps shown together are told together.
    const from = n ? seen[n - 1] + 1 : 0, group = f.states.slice(from, i + 1);
    const wins = group.filter((x) => x.type === "win");
    let text = [...gather(wins, hand), ...group.filter((x) => x.type !== "win")].map((x) => sentence(x, hand, who)).filter(Boolean).join(". ");
    if (s.type === "board") text = `${cap(s.street)} dealt`;
    if (s.type === "gap") text = `The betting after this was not seen. ${result(f, own)}`;
    parts.caption.textContent = text;
    const o = odds(s), actor = s.to_act === null ? null : who(s.to_act);
    parts.price.textContent = s.to_act === null ? "" : actor === null
      ? o ? `${num(o.call)} to call, to win ${num(o.win)}. A call breaks even if you win ${percent(o.need)} of the time.` : "Your turn, nothing to call."
      : `${actor} to act${o ? `, ${num(o.call)} to call` : ""}`;
    parts.count.textContent = `${n + 1} of ${seen.length}`;
    parts.prev.disabled = n === 0;
    parts.next.disabled = last;
    parts.jumps.forEach(([b, to], k) => b.setAttribute("aria-pressed", k === parts.jumps.findLastIndex(([, t]) => t() >= 0 && t() <= n) && (to() === n || k > 0 || n < Math.max(1, ...parts.jumps.slice(1).map(([, t]) => t())))));
    parts.rabbit.hidden = !last || !view.rabbit.length;
    drawTable(s, last);
    parts.review.querySelectorAll("tr[data-board]").forEach((tr) => tr.classList.toggle("now", Number(tr.dataset.board) === s.board.length));
  }

  function drawTable(s, last) {
    const { hand, f, own } = view, base = hand.me ?? hand.seats[0].seat, size = Math.max(6, hand.seats.at(-1).seat + 1);
    // Six places on the felt. Files from bigger tables fold the extra seats into the free ones.
    const spots = hand.seats.length > 6 ? null : [...hand.seats].sort((a, b) => (a.seat - base + size) % size - (b.seat - base + size) % size);
    const place = (seat) => (size === 6 ? (seat - base + 6) % 6 : spots ? spots.findIndex((x) => x.seat === seat) : hand.seats.findIndex((x) => x.seat === seat));
    const board = el("div", "rv-board", null, ...Array.from({ length: hand.game.streets.some((x) => x.board) ? 5 : 0 }, (_, i) => (s.board[i] ? cardEl(s.board[i]) : el("span", "rv-slot"))));
    const over = s.type === "win" || last && f.wins.length > 0;
    const pot = el("div", "rv-pot", null, ...(over ? [] : [el("small", "", "Pot"), ` ${num(s.pot)}`]));
    const seats = hand.seats.map(({ seat, name }) => {
      const out = s.folded.includes(seat) || s.mucked.includes(seat), mine = seat === hand.me, won = over ? s.won[seat] : 0;
      const cards = s.cards[seat].filter((c) => c.up || mine || !out).map((c) => (c.up || mine ? c.card || "??" : "??"));
      const plate = el("div", "rv-plate", null, el("span", "n", own && mine ? "You" : name), el("span", "st", num(s.stacks[seat])));
      if (seat === hand.button) plate.append(el("span", "rv-dealer", "D"));
      const bet = won ? el("div", "rv-bet won", `+${num(won)}`) : s.bets[seat] ? el("div", "rv-bet", null, chips(s.bets[seat]), el("span", "", num(s.bets[seat]))) : null;
      return el("div", `rv-seat p${place(seat)}${mine ? " me" : ""}${out ? " out" : ""}${s.to_act === seat ? " act" : ""}${won ? " win" : ""}`, null,
        cardRow(cards, `${cards.length > 2 ? "many " : ""}${cards.some((c) => c !== "??") ? "open" : ""}`), plate, ...(bet ? [bet] : []));
    });
    parts.table.classList.toggle("ring", hand.seats.length > 6);
    parts.table.replaceChildren(el("div", "rv-felt"), pot, board, ...seats);
  }

  /** Your hand by street, and what it was worth against the hands that were shown. */
  function drawReview() {
    const { hand, f, own, id } = view, { key } = hand.game;
    parts.review.hidden = parts.note.hidden = true;
    if (!["nlhe", "lhe", "plo", "plo5", "plo6"].includes(key) || !f.cards.length || known(f.cards) < f.cards.length) return;
    const lastBoard = f.foldedOn === null ? f.board.length : f.states.findLast((s) => s.type === "fold" && s.seat === f.me).board.length;
    if (f.folded && f.foldedOn === null) return; // folded while nobody was watching: which street is not known
    const boards = [0, 3, 4, 5].filter((n) => n <= lastBoard), versus = !key.startsWith("plo") && f.against.length > 0, end = f.states.at(-1);
    const head = el("tr", "", null, ...["", own ? "Your hand" : "Hand", ...(versus ? ["Chance"] : [])].map((t) => el("th", "", t)));
    const got = chances.get(id) || [];
    parts.review.replaceChildren(el("thead", "", null, head), el("tbody", "", null, ...boards.map((n, i) => {
      const cells = [el("th", "", ["Preflop", "Flop", "Turn", "River"][i]), el("td", "", strength(key, f.cards, f.board.slice(0, n)))];
      if (versus) cells.push(el("td", "rv-chance", got[i] ? percent(got[i].share) : "..."));
      const tr = el("tr", "", null, ...cells);
      tr.dataset.board = n;
      return tr;
    })));
    parts.review.hidden = false;
    if (!versus) return;
    const others = f.players.filter((p) => f.against.includes(p.seat)).map((p) => p.name);
    parts.note.textContent = `Chance: ${own ? "your" : "the"} share of the pot against the cards ${listed(others)} showed, over every board that could still come. Hands nobody showed are not counted.`;
    parts.note.hidden = false;
    if (got.length < boards.length && wanted !== id) ask(id, [f.cards, ...f.against.map((s) => end.cards[s].map((c) => c.card))], boards.map((n) => f.board.slice(0, n)));
  }

  function answer({ key, i, win, tie, share }) {
    const got = chances.get(key) || [];
    got[i] = { win, tie, share };
    chances.set(key, got);
    if (wanted === key) wanted = null;
    if (view?.id === key && parts?.review.rows[i + 1]) parts.review.rows[i + 1].cells[2].textContent = percent(share);
  }
  function ask(key, hands, boards) {
    wanted = key;
    const here = () => { // no worker: the same count in short slices
      let i = 0, run = equity(hands, boards[0]);
      const slice = () => {
        for (const until = performance.now() + 8; performance.now() < until;) {
          const { done, value } = run.next();
          if (!done) continue;
          answer({ key, i, ...value });
          if (++i === boards.length) return;
          run = equity(hands, boards[i]);
        }
        setTimeout(slice);
      };
      slice();
    };
    if (worker === false) return here();
    try {
      worker ??= new Worker(new URL("./review-worker.js", import.meta.url), { type: "module" });
      worker.onmessage = (e) => answer(e.data);
      worker.onerror = () => { worker = false; here(); };
      worker.postMessage({ key, hands, boards });
    } catch { worker = false; here(); }
  }

  // ---- numbers

  function drawStats() {
    const s = stats(store.sorted().map((x) => look(x).f)), share = ([a, b]) => (b ? percent(a / b) : "None yet"), of = ([a, b]) => (b ? `${a} of ${b}` : "");
    const dl = el("dl", "rv-numbers");
    for (const [label, value, more, what] of [
      ["Hands", num(s.hands), "", "Hands you were dealt at this table."],
      ["VPIP", share(s.vpip), of(s.vpip), "You put chips in before the flop by choice. Blinds alone do not count."],
      ["PFR", share(s.pfr), of(s.pfr), "You raised before the flop."],
      ["Went to showdown", share(s.showdown), of(s.showdown), "You saw a flop and stayed until hands were shown."],
      ["Won at showdown", share(s.won), of(s.won), "You got there and won at least part of the pot."],
      ["Biggest pot won", num(s.biggest), "", "The most you collected in one hand, your own chips included."],
    ]) dl.append(el("div", "", null, el("dt", "", label), el("dd", "", null, el("b", "", value), el("span", "", more)), el("dd", "what", what)));
    const net = el("div", "rv-chart", null, el("h2", "", null, "Net chips ", el("b", "", signed(s.net))), el("p", "note", "Won and lost in hands. Chips you bought do not count."));
    if (s.line.length > 2) net.append(chart(s.line));
    const notes = [];
    if (s.partial) notes.push(`${s.partial === 1 ? "1 hand was" : `${s.partial} hands were`} not seen from start to end and ${s.partial === 1 ? "is" : "are"} left out of the percentages.`);
    if (s.noNet) notes.push(`${s.noNet === 1 ? "1 of them has" : `${s.noNet} of them have`} no known result in chips, so net chips can be off by that much.`);
    numbers.replaceChildren(net, dl, ...notes.map((t) => el("p", "note", t)));
  }

  function chart(line) {
    const W = 600, H = 150, low = Math.min(...line), high = Math.max(...line), y = (v) => 8 + (H - 16) * (high - v) / (high - low || 1), x = (i) => W * i / (line.length - 1);
    const mark = svg("line", { y1: 0, y2: H, class: "mark", visibility: "hidden", "vector-effect": "non-scaling-stroke" }), tip = el("p", "rv-tip", `Best ${signed(high)}, worst ${signed(low)}`);
    const pic = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img", "aria-label": `Net chips over ${line.length - 1} hands, now ${signed(line.at(-1))}` },
      svg("line", { x1: 0, x2: W, y1: y(0), y2: y(0), class: "zero", "vector-effect": "non-scaling-stroke" }),
      svg("polyline", { points: line.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), "vector-effect": "non-scaling-stroke" }), mark);
    pic.addEventListener("pointermove", (e) => {
      const r = pic.getBoundingClientRect(), i = Math.max(0, Math.min(line.length - 1, Math.round((e.clientX - r.left) / r.width * (line.length - 1))));
      mark.setAttribute("x1", x(i));
      mark.setAttribute("x2", x(i));
      mark.setAttribute("visibility", "visible");
      tip.textContent = i ? `After hand ${i}: ${signed(line[i])}` : "Start";
    });
    return el("div", "", null, pic, tip);
  }

  // ---- all of it

  function drawAll() {
    box.dataset.tab = tab;
    tabButtons.forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === tab));
    if (tab === "stats") return drawStats();
    drawList();
    if (!list.some((v) => v.id === picked)) {
      picked = null;
      if (wide() && list.length) { picked = list[0].id; at = 0; rows.get(picked).li.firstChild.setAttribute("aria-current", "true"); }
      else box.dataset.view = "list";
    }
    drawDetail();
  }

  /** The table under this must not act on a key meant for the page above it. The shell sees its own keys (H, L, T, Escape) first. */
  function onKey(e) {
    const t = e.target;
    if (!shown() || t.closest?.("dialog, textarea, input:not([type=checkbox])")) return;
    const here = t === document.body || root.contains(t);
    if (here || e.key.length === 1) e.stopImmediatePropagation();
    if (!here || e.ctrlKey || e.metaKey || e.altKey || tab === "stats") return;
    const move = (d) => {
      const i = list.findIndex((v) => v.id === picked) + d;
      if (!list[i]) return;
      pick(list[i].id, false);
      rows.get(list[i].id).li.scrollIntoView({ block: "nearest" });
    };
    const act = { ArrowLeft: () => show(at - 1), ArrowRight: () => show(at + 1), Home: () => show(0), End: () => show(seen.length - 1),
      ArrowUp: () => move(-1), ArrowDown: () => move(1) }[e.key];
    if (!act) return;
    e.preventDefault();
    act();
  }
  const heard = (e) => { if (e.storageArea === storage && e.key !== undefined) store.heard(e); };
  addEventListener("keydown", onKey, true);
  addEventListener("storage", heard);

  return {
    update(next) {
      state = next;
      try { store.take(next); } catch { console.error("hand history: this state was not recorded"); }
      turn.hidden = !next.legal;
      if (shown()) drawAll();
    },
    /** handId: show this hand. Without it the list opens, on wide screens with the last hand beside it. */
    open(handId) {
      if (handId) { tab = "hands"; on.clear(); filters.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false")); }
      if (handId && store.sorted().some((x) => x.id === handId)) { picked = handId; at = 0; box.dataset.view = "detail"; }
      else { picked = null; box.dataset.view = "list"; }
      view = null;
      root.hidden = false;
      drawAll();
      box.focus();
    },
    destroy() {
      removeEventListener("keydown", onKey, true);
      removeEventListener("storage", heard);
      if (worker) worker.terminate();
      outer.remove();
      sheet.remove();
    },
  };
}
