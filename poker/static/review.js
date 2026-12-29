// Hand history: records hands from the states this browser gets, replays them, and counts your numbers.
// Hands are kept in this browser only. Nothing here talks to the server.
import { back, byDice, countOf, paid, partsWon } from "./ending.js";
import { gameOf as factsOf, passWords, passesTo } from "./recipes.js";
import { GAMES, LIMITS, anonymize, cutOf, fromRecord, halves, inPlay, outline, parse, ringOf, steps, stringify } from "./handfile.js";
import { num, payLine, signed } from "./money.js";
import { KIND, ORDER, YOURS, count, measure, none, order, players, potSteps, press, pressSize, test, would } from "./review-filters.js";
import { FOUR, LINES, LINES4, equity, omahaValue, sideHand, strength, words as inWords } from "./review-worker.js";

const KEEP = 1000; // hands per table: a long evening. About 2,400 characters each
const ROOM = 2_500_000; // characters for all tables together, so other parts of the page can still save things
const PREFIX = "poker.review."; // then a hash of the table code, never the code itself
const OLD = "poker.hands."; // the first version put the code here
const PAGE = 25; // rows of the list built at a time

// ---- recording. A record is what handfile.js's fromRecord takes, plus done, sure, void and prev.

/** Stacks before the hand, worked out from any one state of it: the log always goes back to the first blind. */
function starts(hand) {
  const put = paid(hand.log), bets = paid(hand.log, false, !byDice(hand)), won = {};
  back(put, bets, sum(Object.values(put)) - hand.pot); // the part nobody matched is back as soon as the betting is over
  for (const w of hand.wins) won[w.seat] = (won[w.seat] || 0) + w.amount;
  return Object.fromEntries(hand.players.map((p) => [p.seat, p.stack + (put[p.seat] || 0) - (won[p.seat] || 0)]));
}

const names = (cards) => cards.map((c) => c.card || "??");
const hasDraw = (game) => { const g = factsOf(game); return Boolean(g && (g.draw || g.pass || g.discard || g.cut)); }; // or anything else that changes your cards or their order
const known = (cards) => cards.filter((c) => c !== "??").length;

/** Until Dec 28 2026 three of the games of SOHE with seven cards split them in another way, and a hand from then has no `v`. */
const SEVEN = ["sobacc", "sojack", "sodraw", "sodrawbacc"], older = (rec) => SEVEN.includes(rec.game) && !rec.v;
const ownKey = (game) => game.key.replace(/(_flip|_double)+$/, "");
/** One hand as it stands in one state. Hands from `state.history` have no log, so they give the result only. */
export function capture(hand, state, shown = {}, rabbit = null, pays = [], squid = null) {
  const rules = GAMES.get(hand.game), facts = factsOf(hand.game), me = hand.players.find((p) => p.person === state.you.id);
  const log = hand.log || [], start = log.length ? starts(hand) : {}, stakes = { ...state.table.stakes };
  let vague = false;
  // What others picked in an auction is not kept while the hand goes on: nobody shall look it up here once it is turned over.
  const secret = Boolean(hand.auction) && !hand.done, lots = !secret && hand.auction?.lots;
  if (hand.done && hand.kind !== "flip" && !hand.bomb && log.length && facts) {
    // New stakes apply the moment a hand ends, so read this hand's own from its blinds. One that put its player all in may be short.
    // For teams both partners post the same, one after the other, and the shorter one says how much.
    const size = facts.team ? 2 : 1, heads = hand.players.length === 2 * size, posted = log.filter((e) => e.type === "blind").filter((_, i) => i % size === 0);
    const [small, big] = facts.team && heads ? posted.reverse() : posted.sort((a, b) => (heads ? (b.seat === hand.button) - (a.seat === hand.button) : 0));
    const full = (e) => Math.min(start[e.seat], start[mateOf(hand.game, hand.players, hand.button, e.seat) ?? e.seat]) > e.amount;
    if (full(big)) {
      if (full(small) || big.amount !== stakes.big_blind) stakes.small_blind = small.amount;
      stakes.big_blind = big.amount;
    } else vague = !full(small) || small.amount !== stakes.small_blind;
  }
  // In a game with draws your cards change. Kept by how often you have drawn, for the server tells nobody what was thrown away.
  const held = [], full = facts?.cards || sum((rules?.streets || []).map((s) => s.deal.length));
  // Only from your own view: what everybody gets of a shown hand is sorted.
  // A card offered face up is not theirs before they take it.
  const offered = log.findLast((e) => (e.type === "draw_open" || e.type === "draw_keep") && e.seat === me?.seat)?.type === "draw_open";
  if (log.length && me && !offered && hasDraw(hand.game) && me.cards.every((c) => "visible" in c) && me.cards.length === full && known(names(me.cards)) === full) held[log.filter((e) => e.type === "draw" && e.seat === me.seat).length] = names(me.cards);
  return {
    id: hand.hand, at: state.now, game: hand.game, ...(SEVEN.includes(hand.game) ? { v: 2 } : {}), ...(facts?.own ? { name: hand.name.replace(/, double board$/, "") } : {}), ...(hand.kind ? { kind: hand.kind } : {}), ...(hand.bomb ? { bomb: hand.bomb } : {}), ...(hand.by_dice ? { by_dice: { kind: hand.by_dice.kind, thrown: hand.by_dice.thrown.map(({ seat, n }) => ({ seat, n })) } } : {}), ...(hand.double ? { double: true } : {}), ...(hand.places ? { places: hand.places } : {}), ...(hand.rake ? { rake: hand.rake } : {}), ...(state.table.cents ? { cents: true } : {}), held: Array.from(held, (x) => x || null), button: hand.button, stakes, sure: !hand.done, vague,
    me: me?.seat ?? null, ...(me?.passed ? { passed: me.passed.map((x) => ({ ...x })) } : {}), // only the server's word to you: what you passed and got
    players: hand.players.map((p) => ({
      seat: p.seat, name: p.name, start: start[p.seat] ?? null, end: hand.done ? p.stack : null,
      folded: p.folded, shown: p.shown, mucked: p.mucked, cards: secret && p !== me ? p.cards.map(() => "??") : names(p.cards),
    })),
    board: names(hand.board), boards: hand.boards?.map(names) || null, log: log.map((e) => ({ ...e })), wins: hand.wins.map((w) => ({ ...w })),
    extra: Object.fromEntries(Object.entries(shown).map(([seat, cards]) => [seat, names(cards)])),
    rabbit: rabbit ? names(rabbit.cards) : [], // cards that would have come: never part of the board
    pays, // of side games: not part of the hand, so not in its file
    ...(squid?.got ? { squid: squid.got } : {}), // somebody won one with this hand
    ...(hand.dice ? { dice: hand.dice.thrown.map((d) => d.n), rabbitDice: (rabbit?.dice || []).map((d) => d.n) } : {}), // Crayfish. The second ones were never thrown either
    ...(lots ? { lots: lots.map(({ cards, seat }) => ({ cards: names(cards), seat })) } : {}), // of an auction, with who took them
    done: hand.done, complete: hand.done && log.length > 0,
  };
}

/** Two views of the same hand. Neither may lose what the other knew: own cards vanish from the states soon after a hand. */
export function merge(a, b) {
  const longer = (x, y) => (y.length > x.length ? y : x), extra = { ...a.extra }, draws = hasDraw(a.game);
  const [old, late] = a.done !== b.done ? (b.done ? [a, b] : [b, a]) : b.log.length >= a.log.length ? [a, b] : [b, a], whole = (p) => p.cards.length > 0 && !p.cards.includes("??");
  /** Who knows more of a hand. Where cards are drawn, what was known earlier may be thrown away by now. */
  const cards = (p, q) => (whole(p) !== whole(q) ? (whole(p) ? p : q) : draws && (a.done !== b.done || a.log.length !== b.log.length) ? (late === b ? q : p) : known(q.cards) > known(p.cards) ? q : p).cards;
  const staked = (b.sure || b.log.length > 0) && !a.sure && (b.sure || !a.log.length) ? b : a; // stakes come from the blinds. A view without them has those of the table, which may be new ones already
  for (const s in b.extra) extra[s] = longer(extra[s] || [], b.extra[s]);
  return {
    ...a, at: Math.min(a.at, b.at), stakes: staked.stakes, vague: staked.vague, sure: a.sure || b.sure, ...(a.rake || b.rake ? { rake: a.rake || b.rake } : {}), ...(a.lots || b.lots ? { lots: a.lots || b.lots } : {}), ...(a.dice ? { dice: longer(a.dice, b.dice || []), rabbitDice: longer(a.rabbitDice || [], b.rabbitDice || []) } : {}), me: a.me ?? b.me,
    board: longer(a.board, b.board), boards: a.boards && b.boards ? a.boards.map((x, i) => longer(x, b.boards[i])) : a.boards || b.boards || null, log: longer(a.log, b.log), wins: longer(a.wins, b.wins), extra,
    held: Array.from({ length: Math.max(a.held?.length || 0, b.held?.length || 0) }, (_, i) => late.held?.[i] || old.held?.[i] || null), ...(a.passed || b.passed ? { passed: longer(a.passed || [], b.passed || []) } : {}), rabbit: longer(a.rabbit || [], b.rabbit || []), pays: longer(a.pays || [], b.pays || []), ...(a.squid || b.squid ? { squid: a.squid || b.squid } : {}),
    done: a.done || b.done, complete: a.complete || b.complete,
    players: a.players.map((p) => {
      const q = b.players.find((x) => x.seat === p.seat) || p;
      return { ...p, start: p.start ?? q.start, end: p.end ?? q.end, folded: p.folded || q.folded, shown: p.shown || q.shown,
        mucked: p.mucked || q.mucked, cards: cards(p, q) };
    }),
  };
}

/** The checked hand, or null when only its result is known. What does not add up is kept as incomplete, never as a full hand. */
export function compile(rec) {
  if (rec.void || older(rec) || rec.players.some((p) => p.start === null)) return null;
  const mine = seatOf(rec.players, rec.me), held = [...(rec.held || [])];
  if (held[0] && rec.log.some((e) => e.type === "split" && e.seat === rec.me)) {
    // Seen before the split they lie as they were dealt. What was picked is first from then on and never changes.
    const picked = mine.cards.slice(0, factsOf(rec.game)?.cut || 0);
    if (picked.every((c) => held[0].includes(c))) held[0] = [...picked, ...held[0].filter((c) => !picked.includes(c))];
  }
  const less = { ...rec, complete: false }, bare = { ...less, log: [] };
  // vague: only seen once it was over, and the blinds do not tell what the stakes were.
  for (const r of rec.vague && !rec.sure ? [bare] : rec.complete ? [rec, less, bare] : [less, bare]) {
    try {
      const hand = fromRecord({ ...r, players: r.players.map((p) => (p.seat === r.me && held.length ? { ...p, held } : p)) });
      // Won and lost, not stacks: in a flip only the chips that went in are part of the hand.
      if (hand.results.every((x, i) => { const p = seatOf(rec.players, x.seat); return x.stack - hand.seats[i].stack === p.end - p.start; })) return hand;
    } catch { /* not a sound hand: try with less of it */ }
  }
  return null;
}

// ---- what the list and the numbers need to know about a hand

const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const seatOf = (list, seat) => list.find((x) => x.seat === seat);
const payText = (p, v) => payLine(p, v.own && p.seat === v.f.me ? p.person : null, v.f.cents);
/** The partner across, in a game for teams. Otherwise null. */
const mateOf = (game, players, button, seat) => { if (seat === null || !factsOf(game)?.team) return null; const ring = ringOf([...players].sort((a, b) => a.seat - b.seat), button), at = ring.findIndex((p) => p.seat === seat); return at < 0 ? null : ring[(at + ring.length / 2) % ring.length].seat; };
const PLAYED = ["call", "bet", "raise", "complete"];

/** hand: a checked hand, or null to use what the record knows. brief: for the list and the numbers, without the states of a replay. */
export function facts(hand, rec, brief = false) {
  const { me } = hand || rec, cents = Boolean((hand || rec).cents), mate = mateOf(hand ? ownKey(hand.game) : rec.game, hand ? hand.seats : rec.players, (hand || rec).button, me);
  const about = (wins, stakes, rake = 0) => {
    const pot = sum(wins.map((w) => w.amount)) + rake;
    return { me, mate, wins, pot, rake, cents, showdown: wins.some((w) => w.hand), won: sum(wins.filter((w) => w.seat === me).map((w) => w.amount)),
      bb: stakes.big_blind || stakes.small_bet || 1 };
  };
  if (!hand) {
    const mine = seatOf(rec.players, me), f = about(rec.wins, rec.stakes, rec.rake), game = factsOf(rec.game);
    const played = Boolean(mine) && !mine.folded && (f.won > 0 || rec.board.length > 0), flip = rec.kind === "flip";
    return { ...f, game: rec.game, put: played, allIn: false, bomb: Boolean(rec.bomb), double: Boolean(rec.double), twice: Boolean(rec.boards && !rec.double), flip,
      playing: rec.players.filter((p) => p.seat !== me && !p.folded).map((p) => p.name), parts: game && !older(rec) && (game.split || ["high"]) || null, pots: null, players: rec.players, cards: mine?.cards || [], board: rec.board, boards: rec.boards || null, dice: rec.dice || [], net: null, folded: Boolean(mine?.folded), foldedOn: null,
      atShowdown: Boolean(mine) && f.showdown && !mine.folded, complete: false, done: rec.done, void: Boolean(rec.void),
      played, against: [] };
  }
  const states = brief ? outline(hand) : steps(hand), end = states.at(-1), gap = hand.actions.find((a) => a.type === "gap");
  const f = about(gap ? gap.wins : hand.actions.filter((a) => a.type === "win"), hand.stakes, gap ? gap.rake : hand.actions.find((a) => a.type === "rake")?.amount);
  const mine = me === null ? [] : states.filter((s) => s.seat === me), first = hand.game.streets[0].name, chosen = mine.filter((s) => PLAYED.includes(s.type));
  const folded = me !== null && end.folded.includes(me), foldedOn = states.find((s) => s.type === "fold" && (s.seat === me || mate !== null && s.seat === mate))?.street ?? null;
  const sawFlop = me !== null && foldedOn !== first && end.board.length >= 3, after = me === null ? null : seatOf(hand.results, me).stack;
  const flip = hand.game.forced === "blinds" && hand.stakes.ante > 0 && !hand.bomb, put = new Set(states.filter((s) => PLAYED.includes(s.type)).map((s) => s.seat)); // in a flip the ante is all there is
  return {
    ...f, game: ownKey(hand.game), put: flip && me !== null || put.has(me) || put.has(mate), allIn: !flip && states.some((s) => s.all_in), bomb: Boolean(hand.bomb), double: Boolean(hand.game.boards),
    twice: hand.actions.some((a) => a.type === "run_twice"), flip, playing: hand.seats.filter((x) => x.seat !== me && (put.has(x.seat) || put.has(mateOf(ownKey(hand.game), hand.seats, hand.button, x.seat)) || !end.folded.includes(x.seat))).map((x) => x.name),
    parts: halves(hand.game), pots: states.findLast((s) => s.type !== "win")?.pots || null, players: hand.seats, ...(brief ? {} : { states }), board: end.board, boards: end.boards || null, dice: end.dice || [], cards: me === null ? [] : end.cards[me].map((c) => c.card || "??"),
    net: after === null ? null : after - seatOf(hand.seats, me).stack, folded, foldedOn, atShowdown: me !== null && f.showdown && !folded,
    complete: hand.complete, done: f.wins.length > 0, void: false, sawFlop,
    quiet: Boolean(hand.bomb) || hand.game.forced === "blinds" && hand.stakes.ante > 0 || mate !== null && !mine.some((s) => s.street === first && [...PLAYED, "check", "fold"].includes(s.type)), // a bomb pot or a flip, or your partner decided: nothing for you to decide before the flop
    vpip: chosen.some((s) => s.street === first), pfr: chosen.some((s) => s.street === first && s.type !== "call"),
    played: chosen.length > 0 || mine.some((s) => s.type === "bid" && s.amount) || sawFlop && !(gap && folded),
    against: f.showdown ? hand.seats.map((s) => s.seat).filter((s) => s !== me && s !== mate && end.revealed.includes(s) && !end.folded.includes(s)
      && end.cards[s].length && end.cards[s].every((c) => c.card)) : [],
  };
}

/** all: facts of the hands of one table, oldest first. Shares are counted on hands seen from start to end. */
export function stats(all) {
  const mine = all.filter((f) => f.me !== null && !f.void), whole = mine.filter((f) => f.complete), flops = whole.filter((f) => f.sawFlop);
  const downs = flops.filter((f) => f.atShowdown), line = [0], often = (list, key) => [list.filter((f) => f[key]).length, list.length];
  for (const f of mine) if (f.net !== null) line.push(line.at(-1) + f.net);
  return { hands: mine.length, partial: mine.length - whole.length, noNet: mine.filter((f) => f.net === null).length,
    vpip: often(whole.filter((f) => !f.quiet), "vpip"), pfr: often(whole.filter((f) => !f.quiet), "pfr"), showdown: often(flops, "atShowdown"), won: often(downs, "won"),
    biggest: Math.max(0, ...mine.map((f) => f.won)), net: line.at(-1), line, cents: mine.some((f) => f.cents) }; // one table, so all of them or none
}

/** What a call costs and can win at a step where someone has to act. Chips of others beyond your stack are not yours to win. */
export function odds(s, team = 1) {
  if (!s.to_call) return null;
  if (team > 1) { // what your half of a call wins: the other team's chips are two partners' too
    const mine = s.put[s.to_act] + s.to_call, win = sum(Object.values(s.put).map((n) => Math.min(n, mine))) / team;
    return { call: s.to_call, win, need: s.to_call / (win + s.to_call) };
  }
  const bid = (seat) => (s.bids?.[seat] || 0) + (s.dead?.[seat] || 0); // everybody plays for all of the bids, and of what the dice said
  const mine = s.put[s.to_act] - bid(s.to_act) + s.to_call, win = sum(Object.entries(s.put).map(([seat, n]) => (Number(seat) === s.to_act ? n : Math.min(n - bid(seat), mine) + bid(seat))));
  return { call: s.to_call, win, need: s.to_call / (win + s.to_call) };
}

// ---- words

// Every amount is written as its own hand counts: `cents` is true where they are hundredths. A file can hold hands of both kinds.
const listed = (xs) => (xs.length < 3 ? xs.join(" and ") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`);
const lower = (t) => t[0].toLowerCase() + t.slice(1);
const cap = (t) => t[0].toUpperCase() + t.slice(1);
/** "Flush" -> "a flush", to follow "with". */
const made = (t) => (/^(Straight|Flush|Full house)/.test(t) ? `a ${lower(t)}` : lower(t));
const percent = (x) => (x > 0 && x < .01 ? "under 1%" : x < 1 && x > .99 ? "over 99%" : `${Math.round(100 * x)}%`);

const SQUARE = [0, 4, 1, 5, 8, 6, 2, 7, 3]; // Tic Tac Tomaha: which card, in dealing order, lies in each place, row by row
const SQUARE4 = FOUR.map((_, i) => FOUR.findIndex(([x, y]) => y * 4 + x === i)); // Tic Tac Tesseract
const isWide = (game) => game.hands[0].startsWith("line4"), isSquare = (game) => game.hands[0].startsWith("line");
const HALF = { high: "high", low: "low", omaha: "Omaha", draw: "draw", bacc: "baccarat", blackjack: "blackjack", holdem: "Hold'em", points: "points", few: "low" };
const PART = { high: " for high", low: " for low", omaha: " in Omaha", draw: " in the draw", bacc: " in baccarat", blackjack: " in blackjack", holdem: " in Hold'em", points: "", few: " for low" };
/** What a pot was won with. Baccarat and blackjack hands are numbers. */
const using = (w) => `${made(w.hand)}${PART[w.half] || ""}`;
/** How it ended, in one line. you: hand.me is the person reading. */
export function result(f, you = true) {
  if (f.void) return "Cancelled, bets returned";
  if (!f.done) return "The end was not seen";
  const best = f.wins[0]?.hand ? using(f.wins[0]) : "", seats = [...new Set(f.wins.map((w) => w.seat))];
  const who = listed(seats.map((s) => seatOf(f.players, s).name));
  if (you && f.me !== null) {
    const own = f.wins.filter((w) => w.seat === f.me), others = f.wins.filter((w) => w.seat !== f.me && w.seat !== f.mate);
    if (own.length) {
      const how = own[0].hand ? ` with ${using(own[0])}` : "";
      if (own.some((w) => others.some((o) => o.pot === w.pot && o.half === w.half && o.run === w.run))) return `Split${how}`;
      const halves = new Set(own.map((w) => w.half)).size, boards = new Set(own.map((w) => w.run)).size > 1;
      if (!others.length && (halves > 1 || boards)) return `Won ${halves > 2 ? `all ${["three", "four", "five"][halves - 3]} parts` : halves > 1 ? "both halves" : "both boards"}`;
      if (others.length && (halves > 1 || boards || own[0].half || own[0].run)) {
        const parts = f.wins.some((w) => w.half) ? f.parts : f.wins.some((w) => w.run) ? [1, 2] : null, n = parts && countOf(partsWon(f.wins, f.me, parts, f.pots));
        if (n) return `Won ${n} of ${parts.length}${own.length < 2 ? how : ""}`;
      }
      return others.length ? `Won part of it${how}` : how ? `Won${how}` : "Won, all others folded";
    }
    if (f.folded) return !f.foldedOn ? "Folded" : f.foldedOn === "preflop" ? "Folded before the flop" : `Folded on the ${f.foldedOn}`;
    return `${who} won${seats.length === 1 && best ? ` with ${best}` : ""}`;
  }
  return `${who} won ${num(f.pot - f.rake, f.cents)}${seats.length === 1 && best ? ` with ${best}` : ""}`;
}

const RUN = { 1: "first", 2: "second" };
/** Cards that would have come, for each board. */
const rabbitRows = ({ hand, rec, rabbit }) => (hand ? hand.game.boards : rec?.double) ? [rabbit.slice(0, rabbit.length / 2), rabbit.slice(rabbit.length / 2)] : [rabbit];
/** What happened in one step. who(seat) gives a name, or null for you. */
function sentence(s, hand, who, open = true) {
  const name = who(s.seat), team = Boolean(hand.game.team), say = (you, they, more = "") => `${name === null ? `You ${you}` : `${name} ${they}`}${more}${s.all_in ? ", all in" : ""}`;
  const a = hand.actions[s.n - 1], n = s.amount === null ? "" : ` ${num(s.amount, Boolean(hand.cents))}${team && !["rake", "win"].includes(s.type) ? " each" : ""}`; // what one of two partners says is for both
  switch (s.type) {
    case "fold": return say("fold", "folds");
    case "check": return say("check", "checks");
    case "call": return say("call", "calls", n);
    case "bet": return say("bet", "bets", n);
    case "raise": return say("raise", "raises", ` to${n}`);
    case "complete": return say("complete", "completes", ` to${n}`);
    case "straddle": return say("straddle", "straddles", n);
    case "ante": case "blind": case "bring_in": return say("post", "posts", n);
    case "draw": return a.cards.length ? say("draw", "draws", ` ${a.cards.length}${a.open ? ", face up" : ""}`) : say("stand pat", "stands pat");
    case "discard": return say("throw", "throws", a.cards[0] === "??" ? ` ${a.cards.length > 1 ? "two cards" : "a card"} away` : ` the ${a.cards.join(" and the ")} away`);
    case "split": {
      return a.cards[0] === "??" ? say("split", "splits", ` for Hold'em and Omaha`) : say("keep", "keeps", ` ${a.cards.join(" ")} for Hold'em`);
    }
    case "pass": { // `open`: with the cards, if they are known
      const to = who(passesTo(s.seat, hand.seats.map((p) => p.seat).filter((x) => !s.folded.includes(x)), hand.places));
      return say("pass", "passes", ` ${open && a.cards[0] !== "??" ? a.cards.join(" ") : a.cards.length} to ${to ?? "you"}`);
    }
    case "draw_keep": { // the card was dealt right before
      const card = hand.actions[s.n - 2].up[0];
      return a.keep ? say("keep", "keeps", ` the ${card}`) : say("refuse", "refuses", ` the ${card}`);
    }
    case "auction": return "Auction";
    case "bid": return s.amount ? say("bid", "bids", n) : say("bid", "bids", " nothing");
    case "take": return say("pick", "picks", ` ${a.cards.join(" ")}`);
    case "die": {
      const gone = (s.boards || [s.board]).map((b) => b[a.n - 1]), again = hand.actions.slice(0, s.n - 1).some((x) => x.type === "die" && x.n === a.n) || !gone[0];
      return `The die shows ${a.n}${a.n === 6 ? ": every card stays" : again ? " again: nothing changes" : `: ${gone.join(" and ")} ${gone.length > 1 ? "are" : "is"} out`}`;
    }
    case "reshuffle": return `The deck ran out: ${s.folded.length ? "cards that were folded or thrown away" : "discards"} are shuffled back in`;
    case "run_twice": return "The rest of the board comes twice";
    case "return": return `${num(s.amount, Boolean(hand.cents))}${team ? " each" : ""} not called, back to ${name ?? "you"}${team ? ` and ${who(mateOf(ownKey(hand.game), hand.seats, hand.button, s.seat)) ?? "you"}` : ""}`;
    case "show": return say("show", "shows");
    case "muck": return say("muck", "mucks");
    case "rake": return `Rake${n}`;
    case "win": return say("win", "wins", `${n}${a.hand ? ` with ${using(a)}` : ""}${a.run ? ` on the ${RUN[a.run]} board` : ""}`);
    default: return "";
  }
}

/** Said once, so that nobody looks for the missing part: a pot without a blackjack hand of 21 or less goes to the others. */
const bust = (f, { game: { hands } }) => {
  if (hands.includes("omaha_low8")) return f.showdown && !f.wins.some((w) => w.half === "low") ? ["No low, so the high hand takes both halves"] : [];
  const shown = f.wins.filter((w) => w.hand), jack = (w) => f.wins.some((x) => x.half === "blackjack" && x.pot === w.pot && x.run === w.run);
  if (!hands.includes("blackjack_left") && !hands.includes("blackjack_rest") || shown.every(jack)) return [];
  return [`${shown.some(jack) ? "Where all are" : "All are"} over 21, ${shown.some(jack) ? "" : "so "}the Omaha hand takes ${hands.length > 2 ? "that part too" : "both halves"}`];
};

/** Several pots won by one player with one hand read as one win. */
function gather(wins, hand) {
  const out = [], key = (s) => `${s.seat} ${hand.actions[s.n - 1].hand} ${hand.actions[s.n - 1].half} ${hand.actions[s.n - 1].run}`;
  for (const s of wins) {
    const same = out.find((x) => key(x) === key(s));
    if (same) same.amount += s.amount; else out.push({ ...s });
  }
  return out;
}

const titleOf = ({ game, stakes, bomb, by_dice, cents = false }) => `${game.name} ${stakes.big_blind ? `${num(stakes.small_blind, cents)}/${num(stakes.big_blind, cents)}` : num(stakes.small_bet, cents)}${by_dice ? `, dice bomb${by_dice.kind === "cards" ? ` ${num(bomb, cents)}` : ""}` : bomb ? `, bomb pot ${num(bomb, cents)}` : ""}`;

/** Plain text for a chat. The only cards in it are the exporter's own, shown cards and the board. */
export function asText(hand) {
  const f = facts(hand), who = (seat) => seatOf(hand.seats, seat)?.name ?? "";
  const lines = [titleOf(hand),
    hand.seats.map((s) => `${s.name} ${num(s.stack, f.cents)}${s.seat === hand.button ? " (button)" : ""}`).join(", ")];
  if (f.cards.length && known(f.cards) === f.cards.length) lines.push(`${who(f.me)} has ${f.cards.join(" ")}`);
  let title = "Blinds", row = [];
  const next = (t) => { if (row.length || !["Blinds", "Showdown", "Preflop"].includes(title)) lines.push(row.length ? `${title}: ${row.join(", ")}` : title); title = t; row = []; };
  for (const s of f.states) {
    const a = hand.actions[s.n - 1];
    if (s.type === "street") next(cap(s.street));
    else if (s.type === "auction") next(`Auction ${a.lots.map((x) => x.join("")).join(" ")}`);
    else if ([...PLAYED, "fold", "check"].includes(s.type) && f.states[s.n - 2].type === "take") { next(cap(s.street)); row.push(sentence(s, hand, who)); }
    else if (s.type === "board") title += `${a.run ? `, ${RUN[a.run]} board,` : ""} ${a.cards.join(" ")} (pot ${num(s.pot, f.cents)})`;
    else if (s.type === "show" || s.type === "muck") {
      if (title !== "Showdown" && title !== "Result") next("Showdown");
      row.push(s.type === "muck" ? sentence(s, hand, who) : `${who(s.seat)} shows ${a.cards.join(" ")}`);
    } else if (s.type === "gap") {
      next("Rest of the hand");
      row.push("betting not seen");
      if (s.board.length) row.push(...(s.boards || [s.board]).map((b, i) => `${s.boards ? `${RUN[i + 1]} ` : ""}board ${b.join(" ")}`));
      if (s.dice?.length) row.push(`dice ${s.dice.join(" ")}`);
      for (const seat of [f.me, ...f.against].filter((x) => x !== null && s.revealed.includes(x))) row.push(`${who(seat)} shows ${s.cards[seat].map((c) => c.card).join(" ")}`);
      next("Result");
      row.push(result(f, false), ...(f.rake ? [`rake ${num(f.rake, f.cents)}`] : []));
    } else if (s.type === "rake") continue; // with the wins
    else if (s.type === "win") {
      if (title === "Result") continue;
      next("Result");
      row.push(...gather(f.states.filter((x) => x.type === "win"), hand).map((x) => sentence(x, hand, who)), ...bust(f, hand), ...(f.rake ? [`rake ${num(f.rake, f.cents)}`] : []));
    } else if (s.type !== "deal") row.push(sentence(s, hand, who, false));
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
  const lead = states.findIndex((s) => !["ante", "blind", "straddle", "street", "deal"].includes(s.type)), out = [Math.max(0, lead - 1)];
  let drawing = false;
  for (let i = Math.max(lead, 1); i < states.length; i++) {
    const { type, to_act: act } = states[i], next = states[i + 1]?.type;
    if (type === "street" && act === null) continue;
    if (type === "deal" && act === null && (next === "deal" || !drawing)) continue;
    if (type === "bid" && next === "bid") continue; // all bids at once
    if (type === "street") drawing = false;
    if (["pass", "discard", "split"].includes(type) && next === type) continue; // everybody at the same time
    if (["draw", "draw_keep"].includes(type)) {
      drawing = true;
      if (next === "deal") continue; // told together with the new cards
    }
    if (["show", "muck"].includes(type) && ["show", "muck"].includes(next) || type === "rake" || type === "win" && ["win", "show"].includes(next)) continue; // cards shown by choice come with the result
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

/** How many hands of this table the list would show. It only reads. 0 when the browser keeps nothing, or does not let us look. */
export async function savedHands(code) {
  try {
    const storage = window.localStorage;
    await moveOld(storage);
    const store = new Store(storage);
    store.open(await tableId(code), false);
    return store.sorted().length;
  } catch { return 0; }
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

  /** Starts saving under this table's id, together with what came in before. tidy: old hands of other tables may go. Not when somebody only reads. */
  open(id, tidy = true) {
    const early = [...this.items.values()], cleared = this.skip;
    this.key = `${PREFIX}${id}.`;
    try {
      this.keys().filter((k) => k.startsWith(this.key)).forEach((k) => this.load(k, this.storage.getItem(k)));
      if (tidy) this.trim(ROOM);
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
      const { rec, hand, rabbit = [], rabbitDice, pays = [], squid } = JSON.parse(text), mine = this.items.get(id);
      if (hand ? !hand.actions || !hand.game : !rec.players || !rec.log) return; // whether the hand is sound is seen when it is read: 1,000 of them take a while
      if (hand) this.items.set(id, { id, hand, rabbit, ...(rabbitDice ? { rabbitDice } : {}), pays, ...(squid ? { squid } : {}) });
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
    this.write(this.key + item.id, JSON.stringify(item.hand ? { hand: item.hand, rabbit: item.rabbit, rabbitDice: item.rabbitDice, pays: item.pays, squid: item.squid } : { rec: item.rec }));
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
    try { // only this table is left: its oldest hands go from the browser. The open page still has them, and a browser that saves nothing loses none
      const mine = this.sorted().map((x) => this.key + x.id).filter((k) => k !== key && this.storage.getItem(k) !== null);
      for (const old of mine.slice(0, 50)) {
        this.storage.removeItem(old);
        try { this.storage.setItem(key, text); this.saving = true; return; } catch { /* one more */ }
      }
    } catch { /* blocked */ }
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
      const rec = capture(hand, state, hand.done ? state.shown : {}, hand.done ? state.rabbit : null, hand.done ? state.pays : [], hand.done ? state.squid : null);
      if (!hand.done) rec.prev = history.at(-1)?.hand ?? null;
      this.absorb(rec);
    }
    let before = null;
    history.forEach((h, i) => {
      const old = this.items.get(h.hand);
      // Hands that were missed go right after the one before them.
      if (!old?.hand) this.absorb({ ...capture(h, state, h.shown, h.rabbit, h.pays, h.squid), at: before === null ? state.now - history.length + i : before + 1 });
      const item = this.items.get(h.hand);
      if (item) before = (item.hand || item.rec).at;
    });
    for (const { id, rec } of [...this.items.values()]) {
      if (!rec || id === hand?.hand) continue;
      if (rec.done) {
        const sound = compile(rec);
        if (sound) this.put({ id, hand: sound, rabbit: rec.rabbit || [], ...(rec.rabbitDice?.length ? { rabbitDice: rec.rabbitDice } : {}), pays: rec.pays || [], ...(rec.squid ? { squid: rec.squid } : {}) });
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

  /** Without a state nobody says which hands the server still lists: at most the last ten, and one that went on without us. */
  clear(state) {
    this.skip = new Set(!state ? [...this.skip, ...this.sorted().slice(-11).map((x) => x.id)].slice(-30) : [...(state.history || []).map((h) => h.hand), ...(state.hand?.done ? [state.hand.hand] : [])]);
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

/** Board cards. Those that a die took out are dark. */
const boardRow = (cards, dice = [], cls = "") => el("span", `rv-cards ${cls}`, null, ...cards.map((c, i) => cardEl(c, dice.includes(i + 1) ? "gone" : "")));
/** What would have come: the cards for each board, then the dice of Crayfish. */
const cameRow = (v) => [...(v.rabbit.length ? rabbitRows(v).map((L) => cardRow(L)) : []), ...(v.rabbitDice.length ? [el("span", "", `${v.rabbitDice.length > 1 ? "Dice" : "A die:"} ${v.rabbitDice.join(" and ")}`)] : [])];

/** One chip as on the table. */
const chips = (n) => el("span", "rv-chips", null, ...(art ? [art.chip(n)] : []));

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

/** unit() is "chips" or "bb"; entries(ids) are the games as the menu has them, short(id) a game's name in a line. */
/** past: for who is not at the table any more, called when they close it. The hands are read from the browser, and no state comes. */
export function mountReview(root, { code, art: drawings, unit = () => "chips", entries = (ids) => ids.map((id) => ({ name: id, games: [id], sizes: [] })), short = (id) => id, past = null }) {
  art = drawings;
  let storage = null;
  try { storage = window.localStorage; } catch { /* blocked */ }
  const store = new Store(storage, () => shown() && drawAll());
  if (storage) (async () => { await moveOld(storage); store.open(await tableId(code), !past); warm(); })().catch(() => { store.saving = false; });
  const cache = new Map(), rows = new Map(), chances = new Map();
  let imported = [], tab = "hands", picked = null, at = 0, list = [], state = null, worker = null, wanted = null;

  // The page owns `root` and shows it by `hidden`; it covers the table but not the side panel.
  const box = el("div", "rv"), outer = el("div", "rv-outer", null, box), sheet = el("dialog", "rv-sheet");
  box.tabIndex = -1;
  const shown = () => !root.hidden, wide = () => outer.clientWidth >= 820, close = () => { if (sheet.open) sheet.close(); root.hidden = true; past?.(); };

  /** {id, hand, rec, f} for an item, worked out once per version of it. */
  function look(item) {
    const source = item.hand || item.rec, old = cache.get(item.id);
    if (old?.source === source) return old;
    const hand = item.hand || compile(item.rec), view = { id: item.id, at: source.at, source, hand, f: facts(hand, item.rec, true), rec: item.rec, own: !item.foreign, rabbit: item.rabbit || item.rec?.rabbit || [], rabbitDice: item.rabbitDice || item.rec?.rabbitDice || [], pays: item.pays || item.rec?.pays || [], squid: item.squid || item.rec?.squid };
    cache.set(item.id, view);
    return view;
  }
  /** All of them, newest first. One that is not sound, from an older version or changed by hand, is left out. */
  const views = (items) => items.flatMap((x) => { try { return [look(x)]; } catch { store.items.delete(x.id); return []; } });
  /** Reads the saved hands a few at a time while nobody waits for them, so that the list is there at once. */
  function warm() {
    const todo = store.sorted().filter((x) => !cache.has(x.id));
    (function some() {
      for (const until = performance.now() + 6; todo.length && performance.now() < until;) views([todo.pop()]);
      if (todo.length) setTimeout(some, 60);
    })();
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

  const sets = { hands: { on: none(), by: "new", open: false }, imported: { on: none(), by: "new", open: false } }; // on: the filters. by: the order
  const setting = () => sets[tab === "imported" ? "imported" : "hands"], handsOf = (n) => (n === 1 ? "1 hand" : `${num(n, false)} hands`);
  let all = [], m = measure([], "chips"), drawn = "", place = 0, built = PAGE;
  const ol = el("ol", "rv-rows"), foot = el("footer", "rv-foot"), importer = el("div", "rv-import"), empty = el("p", "rv-empty"), panel = el("div", "rv-filters");
  const toggle = button("btn small rv-toggle", "Filters", () => openFilters(!setting().open)), sorter = el("select"), bar = el("div", "rv-bar", null, toggle, sorter);
  const words = el("p"), wipeOn = button("btn small", "Clear", () => { change(none()); toggle.focus(); }), active = el("div", "rv-on", null, words, wipeOn);
  sorter.setAttribute("aria-label", "Order");
  sorter.append(...ORDER.map(([key, label]) => { const o = el("option", "", label); o.value = key; return o; }));
  sorter.addEventListener("change", () => { setting().by = sorter.value; fromTop(); drawAll(); });
  wipeOn.setAttribute("aria-label", "Clear filters");
  words.setAttribute("role", "status");
  ol.addEventListener("scroll", () => { if (built < list.length && ol.scrollTop + 2 * ol.clientHeight > ol.scrollHeight) { built += PAGE; drawRows(); } }, { passive: true });
  side.append(importer, bar, active, panel, empty, ol, foot);

  /** Another list: from its top, and on a wide screen its first hand is the one beside it. */
  function fromTop() {
    built = PAGE;
    place = ol.scrollTop = 0;
    if (wide()) picked = null;
  }
  function change(on) { setting().on = on; fromTop(); drawAll(); }
  function openFilters(open, focus = true) {
    if (open && !all.length) return;
    if (open && ol.offsetParent) place = ol.scrollTop;
    if (open && !wide()) box.dataset.view = "list";
    setting().open = open;
    drawAll();
    if (!open) ol.scrollTop = place;
    if (focus) toggle.focus();
  }

  /** An amount of a hand as this person wants to see amounts. */
  const amt = (v, n, say = num) => {
    if (unit() !== "bb") return say(n, v.f.cents);
    const tenths = Math.round(10 * n / v.f.bb);
    return `${say(tenths * 10, true).replace(/(\.\d)0$/, "$1")} BB`;
  };
  const gameOf = (v) => (GAMES.has(v.f.game) ? short(v.f.game) : v.hand?.game.name || v.f.game);
  /** In a line under the result: which game, how far it went, and what was special. */
  function about(v) {
    const { f } = v, own = v.own && f.me !== null;
    return [gameOf(v), ...(f.flip ? ["flip"] : [(own ? f.atShowdown : f.showdown) && "showdown", f.allIn && "all-in"]), f.bomb && "bomb pot", f.double && "double board", f.twice && "run twice",
      ...KIND.slice(-3).filter(([, , is]) => is(v)).map(([, label]) => lower(label)), !v.hand ? "result only" : !f.complete && "incomplete"].filter(Boolean).join(", ");
  }
  /** How it ended for you, and who won it. */
  function outcome(v) {
    const { f, own } = v, mine = own && f.me !== null;
    if (f.void || !f.done || mine && !f.folded) return result(f, own);
    const seats = [...new Set(f.wins.map((w) => w.seat))], who = seats.length > 2 ? `${seats.length} players` : listed(seats.map((s) => seatOf(f.players, s).name));
    return mine ? `${result(f)}, ${who} won` : `${who} won${seats.length === 1 && f.wins[0].hand ? ` with ${using(f.wins[0])}` : ""}`;
  }
  function row(v) {
    const { f } = v, b = button("rv-row", "", () => pick(v.id), "");
    b.removeAttribute("aria-label");
    const cards = f.cards.length ? cardRow(f.cards, f.folded ? "dim" : "") : el("span", "rv-none", v.own ? "Not dealt in" : "Cards not known");
    b.append(el("span", "rv-row-cards", null, cards, boardRow(f.board, f.dice, f.board.length > 5 ? "tight" : "")),
      el("span", `rv-net${v.own && f.net > 0 ? " up" : ""}`, v.own && f.net !== null ? amt(v, f.net, signed) : ""),
      el("span", "rv-how", outcome(v)), el("span", "rv-size", null, ...(f.pot ? [el("small", "", "Pot "), amt(v, f.pot)] : [])),
      el("span", "rv-about", about(v)), el("span", "rv-when", v.at && (v.hand || f.void) ? clock(v.at) : ""));
    return el("li", "", null, b);
  }

  /** The rows on the screen and the next ones: the rest is built when somebody gets there. */
  function drawRows() {
    const nodes = list.slice(0, built).map((v) => {
      let r = rows.get(v.id);
      if (r?.v !== v || r.unit !== m.unit) rows.set(v.id, r = { v, unit: m.unit, li: row(v) });
      const b = r.li.firstChild, now = v.id === picked;
      if (b.hasAttribute("aria-current") !== now) { if (now) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); }
      return r.li;
    });
    const had = ol.children.length;
    if (had <= nodes.length && nodes.every((n, i) => i >= had || ol.children[i] === n)) return ol.append(...nodes.slice(had));
    const top = ol.scrollTop;
    ol.replaceChildren(...nodes);
    ol.scrollTop = top;
  }
  /** The row of the hand that is open, built and in sight. */
  function reveal() {
    const i = list.findIndex((v) => v.id === picked);
    if (i < 0) return;
    if (i >= built) { built = i + PAGE; drawRows(); }
    rows.get(picked).li.scrollIntoView({ block: "nearest" });
  }

  function drawList() {
    const set = setting(), was = all;
    all = views(tab === "imported" ? imported : store.sorted()).reverse();
    m = measure(all, unit());
    const key = [tab, m.unit, set.by, set.open, set.on.pot, ...["part", "games", "who", "kind"].flatMap((k) => ["", ...set.on[k]])].join("\n");
    if (key !== drawn || all.length !== was.length || all.some((v, i) => v !== was[i])) {
      drawn = key;
      list = order(all.filter((v) => test(v, set.on, m)), set.by, m);
      const live = new Set([...store.items.keys(), ...imported.map((x) => x.id)]);
      for (const id of cache.keys()) if (!live.has(id)) { rows.delete(id); cache.delete(id); }
      if (set.open) drawFilters();
      drawOn();
    }
    if (!set.open) drawRows();
    side.dataset.filters = set.open ? "open" : "shut";
    importer.hidden = tab !== "imported" || set.open;
    bar.hidden = !all.length;
    empty.hidden = list.length > 0 || set.open;
    empty.textContent = all.length ? "No hand fits these filters." : tab === "imported" ? "Open a hand file from a friend, or one you saved before." : past ? "No hands of this table are kept here." : "Hands show up here when they end.";
    drawFoot(all.length);
  }

  const potName = (step) => {
    const inChips = num(Math.round(step * m.base * 100), true), inBig = `${num(step, false)} BB`;
    return m.unit === "bb" ? [inBig, m.same ? inChips : ""] : [inChips, m.same ? inBig : ""];
  };
  /** The games of these hands as the menu has them, with the kinds that came up. */
  function menu() {
    const played = new Map(all.map((v) => [v.f.game, v])), ids = [...new Set([...GAMES.keys(), ...played.keys()])].filter((id) => played.has(id));
    return entries(ids).map((e) => (GAMES.has(e.games[0]) ? e : { ...e, name: gameOf(played.get(e.games[0])) }));
  }
  /** What is on, in one line. */
  function drawOn() {
    const { on, open, by } = setting(), n = count(on), games = on.games.size ? menu().flatMap((e) => (e.games.every((id) => on.games.has(id)) ? [e.name] : e.games.filter((id) => on.games.has(id)).map((id) => short(id)))) : [];
    const say = [on.pot && `pot ${potName(on.pot)[0]} or more`, ...YOURS.filter(([k]) => on.part.has(k)).map(([, label]) => lower(label)), ...games, ...on.who, ...KIND.filter(([k]) => on.kind.has(k)).map(([, label]) => lower(label))].filter(Boolean).join(", ");
    active.hidden = !n || open;
    words.replaceChildren(...(n ? [el("b", "", `${num(list.length, false)} of ${num(all.length, false)}`), ` ${cap(say)}`] : []));
    words.title = n ? cap(say) : "";
    toggle.textContent = n ? `Filters: ${n}` : "Filters";
    toggle.setAttribute("aria-expanded", open);
    sorter.value = by;
  }

  const options = new Map(), sections = new Map(); // the same elements for as long as they are needed, so that a press is never lost to a new hand
  const keep = (node, kids) => { if (kids.length !== node.children.length || kids.some((k, i) => node.children[i] !== k)) node.replaceChildren(...kids); };
  function option(id, label, more, n, on, press) {
    let o = options.get(id);
    if (!o) options.set(id, o = button("rv-opt", "", () => o.press(), el("span", "", null, el("b"), el("small")), el("i")));
    o.removeAttribute("aria-label");
    o.press = press;
    const [name, extra] = o.firstChild.children;
    for (const [e, text] of [[name, label], [extra, more], [o.lastChild, num(n, false)]]) if (e.textContent !== text) e.textContent = text;
    o.setAttribute("aria-pressed", on);
    o.disabled = !n && !on;
    return o;
  }
  function drawFilters() {
    const { on } = setting(), any = none(), shown = [];
    const section = (key, title, kids, note = "") => {
      if (!kids.length) return;
      let s = sections.get(key);
      if (!s) sections.set(key, s = el("section", "", null, el("h3", "", null, title, el("small", "", note)), el("div")));
      s.setAttribute("aria-label", title);
      s.setAttribute("role", "group");
      keep(s.lastChild, kids);
      shown.push(s);
    };
    const pick = (group, key, label, more = "", next = press(on, group, key), pressed = group === "pot" ? on.pot === key : on[group].has(key)) =>
      option(`${group} ${key}`, label, more, would(all, on, m, group, key), pressed, () => change(next));
    section("pot", "Pot of at least", potSteps(all, m, on.pot).map((step) => pick("pot", step, ...potName(step))));
    if (tab === "hands") section("part", "You", YOURS.filter(([key]) => on.part.has(key) || would(all, any, m, "part", key)).map(([key, label]) => pick("part", key, label)));
    const games = menu();
    if (games.length > 1 || games[0]?.sizes.length) section("games", "Game", games.flatMap((e) => {
      const some = e.games.some((id) => on.games.has(id)), whole = e.games.every((id) => on.games.has(id));
      return [pick("games", e.games, e.name, "", press(on, "games", some && !whole ? e.games.filter((id) => on.games.has(id)) : e.games), some),
        ...(some ? e.sizes.map(([n, id]) => { const o = pick("games", [id], typeof n === "number" ? `${n} cards` : `With ${n}`, "", pressSize(on, e.games, id), on.games.has(id)); o.classList.add("sub"); return o; }) : [])];
    }));
    section("who", "Who played it", players(all).map((name) => pick("who", name, name)), "Put chips in, or stayed to the end");
    section("kind", "Kind of hand", KIND.filter(([key, , is]) => on.kind.has(key) || all.some(is)).map(([key, label]) => pick("kind", key, label)));
    keep(panel, shown);
  }

  function drawFoot(total) {
    const files = list.filter((v) => v.hand), left = list.length - files.length, own = tab === "hands", key = [tab, total, list.length, files.length, store.saving, setting().open, count(setting().on)].join();
    if (foot.dataset.key === key) return; // a question that stands here stays
    foot.dataset.key = key;
    if (setting().open) {
      const clear = button("btn small", "Clear filters", () => change(none()));
      clear.disabled = !count(setting().on);
      return foot.replaceChildren(button("btn small white rv-show", list.length ? `Show ${handsOf(list.length)}` : "No hand fits", () => openFilters(false)), clear);
    }
    const send = button("btn small", !files.length ? "Export" : `Export ${list.length === total && total > 1 ? "all " : ""}${handsOf(files.length)}`, () => openExport(files, left));
    send.disabled = !files.length;
    const wipe = button("btn small", own ? "Delete all" : "Remove all", () => {
      const yes = button("btn small red", `Delete ${handsOf(total)}`, () => {
        if (own) store.clear(state); else imported = [];
        picked = null;
        box.dataset.view = "list";
        drawAll();
        box.focus();
      });
      foot.replaceChildren(yes, button("btn small", "Keep", () => { delete foot.dataset.key; drawFoot(total); }));
      yes.focus();
    });
    wipe.disabled = !total;
    foot.replaceChildren(send, wipe, el("p", own && !store.saving ? "bad" : "", !own ? "Not saved. Gone when you close the page."
      : store.saving ? `Saved in this browser only. Last ${num(KEEP, false)} hands.` : "This browser is not saving hands. They are gone when you close the page."));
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
    report.replaceChildren(el("p", "", `${handsOf(fresh)} added${again ? `, ${again} already here` : ""}${errors.length ? `, ${errors.length} not read` : ""}.`),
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
    sheet.replaceChildren(el("h2", "", `Export ${handsOf(views.length)}`), cardsRow, peopleRow,
      ...(left ? [el("p", "note", `${left} known by result only ${left === 1 ? "is" : "are"} left out.`)] : []), save, copy);
    sheet.setAttribute("aria-label", "Export");
    sheet.showModal();
  }
  sheet.addEventListener("click", (e) => { if (e.target === sheet) sheet.close(); });

  // ---- one hand

  let view = null, seen = [], parts = null, spot = null, ups = null;

  function pick(id, focus = true) {
    if (box.dataset.view === "list") place = ol.scrollTop;
    if (setting().open && !wide()) openFilters(false, false);
    picked = id;
    at = 0;
    box.dataset.view = "detail";
    drawAll();
    if (focus && !wide()) parts?.next.focus();
  }

  /** Where in the list this hand is. The list goes on while it is open. */
  function drawPlace() {
    if (!spot) return;
    const i = list.indexOf(view), text = `${num(i + 1, false)} of ${num(list.length, false)}`;
    if (spot.textContent !== text) spot.textContent = text;
    ups.forEach((b, k) => { b.disabled = !list[i + (k ? 1 : -1)]; });
  }
  function step(d) {
    const to = list[list.findIndex((v) => v.id === picked) + d];
    if (!to) return;
    pick(to.id, false);
    reveal();
    if (!root.contains(document.activeElement)) (ups?.find((b) => !b.disabled) || box).focus(); // the button that was pressed is gone with the old hand
  }
  function back2list() {
    box.dataset.view = "list";
    ol.scrollTop = place;
    reveal();
    rows.get(picked)?.li.firstChild.focus({ preventScroll: true });
  }

  /** A hand this cannot draw still shows how it ended. */
  function drawDetail() {
    const v = list.find((x) => x.id === picked) || null;
    if (v === view && v) return drawPlace();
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
    parts = spot = ups = null;
    pane.replaceChildren();
    if (!v) { pane.append(el("p", "rv-empty", list.length ? "Pick a hand." : "")); return; }
    if (!same) at = 0;
    const back = button("rv-back", "All hands", back2list, icon("M15 5l-7 7 7 7"), el("span", "", "Back"));
    back.removeAttribute("aria-label");
    const hand = v.broken ? null : v.hand, f = hand ? facts(hand, v.rec) : v.f; // now with every state, to replay it
    spot = el("span", "rv-spot");
    ups = [button("icon", "Hand above in the list", () => step(-1), icon("M5 15l7-7 7 7")), button("icon", "Hand below in the list", () => step(1), icon("M5 9l7 7 7-7"))];
    pane.append(el("div", "rv-top", null, back, el("div", "rv-title", null, el("h2", "", hand ? titleOf(hand) : "Result only"),
      el("p", "rv-when", null, ...(v.at && (hand || v.f.void) ? [el("span", "rv-day", `${day(v.at)}, `), `${clock(v.at)}, `] : []), spot)), ...ups));
    drawPlace();
    if (!hand) {
      const lines = el("dl", "rv-facts");
      const line = (k, ...x) => lines.append(el("dt", "", k), el("dd", "", null, ...x));
      if (v.rec?.boards) v.rec.boards.forEach((b, i) => line(i ? "Second board" : "First board", boardRow(b, f.dice)));
      else if (f.board.length) line("Board", boardRow(f.board, f.dice));
      if (f.cards.length) line("You", cardRow(f.cards));
      for (const p of f.players) if (p.seat !== f.me && known(p.cards)) line(p.name, cardRow(p.cards));
      for (const L of cameRow(v)) line("Would have come", L);
      line("Result", result(f, v.own));
      for (const p of v.pays) line(p.kind === "see" ? "Cards shown" : "Side game", payText(p, v));
      if (f.wins.some((w) => w.half || w.run)) for (const w of f.wins) line(seatOf(f.players, w.seat).name,
        [num(w.amount, f.cents), w.half && (w.half === "points" && f.parts.includes("few") ? "High" : cap(HALF[w.half] || w.half)), w.hand, w.run && (w.run > 1 ? "second board" : "first board")].filter(Boolean).join(", "));
      if (f.wins.length) line("Pot", num(f.pot, f.cents));
      if (f.rake) line("Rake", num(f.rake, f.cents));
      pane.append(el("div", "rv-scroll", null, el("p", "note", f.void ? "The table stopped this hand and gave every bet back."
        : v.broken || v.rec?.log.length ? "This hand cannot be replayed step by step. This is how it ended." : "This browser was not connected during the hand, so only the end is known."), lines));
      return;
    }
    seen = stops(f.states);
    const go = (n) => () => show(n()), end = () => seen.length - 1;
    const street = (n) => seen.findIndex((i) => (hand.game.boards ? f.states[i].boards?.[1] || [] : f.states[i].board).length >= n);
    const draw = seen.findIndex((i) => f.states[i].street === "draw"), second = hand.game.boards ? -1 : seen.findIndex((i) => hand.actions[i].run === 2);
    const dice = hand.game.streets.some((s) => s.draw === "die"), thrown = (n) => seen.findIndex((i) => f.states[i].dice.length >= n);
    const table = el("div", "rv-table"), caption = el("p", "rv-say"), price = el("p", "rv-price");
    const rabbit = el("div", "rv-rabbit", null, el("span", "", "Would have come"), ...cameRow(v));
    const sides = el("p", "rv-price", v.pays.map((p) => payText(p, v)).join(". "));
    caption.setAttribute("aria-live", "polite");
    const jumps = [["Start", () => 0], ...(f.states.some((s) => s.type === "board" || s.type === "gap" && s.board.length)
      ? isSquare(hand.game) ? [["Corners", () => street(4)], ...(draw < 0 ? [] : [["Draw", () => draw]]), ...(isWide(hand.game) ? [["Sides", () => street(12)], ["Middle", () => street(16)]] : [["Edges", () => street(8)], ["Centre", () => street(9)]]), ...(second < 0 ? [] : [["2nd", () => second]])] : [["Flop", () => street(3)], ...(draw < 0 ? [] : [["Draw", () => draw]]), ["Turn", () => (dice ? thrown(1) : street(4))], ["River", () => (dice ? thrown(2) : street(5))], ...(second < 0 ? [] : [["2nd", () => second]])] : []), ["End", end]].map(([label, n]) => {
      const b = button("rv-jump", label, go(n));
      b.disabled = n() < 0;
      if (label === "2nd") b.setAttribute("aria-label", "Second board");
      return [b, n];
    });
    const prev = button("rv-step", "Back one step", go(() => at - 1), icon("M15 5l-7 7 7 7")), next = button("rv-step main", "Next step", go(() => at + 1), icon("M9 5l7 7-7 7"));
    const count = el("span", "rv-count");
    const review = el("table", "rv-review"), note = el("p", "note");
    const copy = button("btn small", "Copy hand as text", async () => said(copy, await toClipboard(asText(hand), box) ? "Copied" : "Copying is blocked"));
    const mine = f.cards.length && known(f.cards) === f.cards.length;
    pane.append(el("div", "rv-scroll", null, table, el("div", "rv-now", null, caption, price, rabbit, sides), review, note,
      el("div", "rv-share", null, copy, button("btn small", "Export", () => openExport([v])),
        el("p", "note", mine ? `The text includes ${v.own ? "your cards" : "the saved player's cards"}, ${f.cards.join(" ")}, and every card that was shown.` : "The text includes every card that was shown."))),
      el("div", "rv-controls", null, el("div", "rv-jumps", null, ...jumps.map(([b]) => b)), el("div", "rv-steps", null, prev, count, next)));
    parts = { f, table, rabbit, sides, caption, price, jumps, prev, next, count, review, note };
    drawReview();
    show(Math.min(at, seen.length - 1));
  }

  function show(n) {
    if (!parts || n < 0 || n >= seen.length) return;
    at = n;
    const { hand, own } = view, { f } = parts, i = seen[n], s = f.states[i], last = n === seen.length - 1;
    const who = (seat) => (own && seat === hand.me ? null : seatOf(hand.seats, seat)?.name ?? "");
    // Steps shown together are told together.
    const from = n ? seen[n - 1] + 1 : 0, group = f.states.slice(from, i + 1);
    const wins = group.filter((x) => x.type === "win");
    let text = [...gather(wins, hand), ...group.filter((x) => x.type !== "win")].map((x) => sentence(x, hand, who)).filter(Boolean).join(wins.length > 2 ? "\n" : ". ");
    if (last && wins.length) text = [text, ...bust(f, hand)].join(wins.length > 2 ? "\n" : ". ");
    if (s.type === "pass") { // all at once: who gave what to whom is news only where you know the cards
      const all = group.filter((x) => x.type === "pass");
      text = [passWords(hand.actions[i].cards.length, hand.places, hand.seats.length - s.folded.length), ...all.filter((x) => hand.actions[x.n - 1].cards[0] !== "??").map((x) => sentence(x, hand, who))].join(all.length > 2 ? "\n" : ". ");
    }
    if (s.type === "street") text = cap(s.street);
    if (s.type === "board") text = `${cap(s.street)} dealt${hand.actions[i].run ? `, ${RUN[hand.actions[i].run]} board` : ""}`;
    if (s.type === "gap") text = `The betting after this was not seen. ${result(f, own)}`;
    parts.caption.textContent = text;
    const next = hand.actions[i + 1]?.type, choice = { draw: "to draw", draw_keep: "to keep the open card or refuse it" }[next];
    const o = odds(s, hand.game.team), actor = s.to_act === null ? null : who(s.to_act);
    parts.price.textContent = s.to_act === null ? "" : ["pass", "discard", "split"].includes(next) ? "Everybody chooses at the same time" : choice ? `${actor === null ? "Your turn" : `${actor} is`} ${choice}` : actor === null
      ? o ? `${num(o.call, f.cents)} to call, to win ${num(o.win, f.cents)}. A call breaks even if you win ${percent(o.need)} of the time.` : "Your turn, nothing to call."
      : `${actor} to act${o ? `, ${num(o.call, f.cents)} to call` : ""}`;
    parts.count.textContent = `${n + 1} of ${seen.length}`;
    parts.prev.disabled = n === 0;
    parts.next.disabled = last;
    parts.jumps.forEach(([b, to], k) => b.setAttribute("aria-pressed", k === parts.jumps.findLastIndex(([, t]) => t() >= 0 && t() <= n) && (to() === n || k > 0 || n < Math.max(1, ...parts.jumps.slice(1).map(([, t]) => t())))));
    parts.rabbit.hidden = !last || !view.rabbit.length && !view.rabbitDice.length;
    parts.sides.hidden = !last || !view.pays.length;
    drawTable(s, last);
    const again = hand.actions.slice(0, i + 1).some((a) => a.run === 2);
    parts.review.querySelectorAll("tr[data-board]").forEach((tr) => tr.classList.toggle("now", tr.dataset.street === s.street && (hand.game.boards || Number(tr.dataset.run) === (again ? 2 : 1))));
  }

  function drawTable(s, last) {
    const { hand, own } = view, { f } = parts, base = hand.me ?? hand.seats[0].seat, size = Math.max(6, hand.seats.at(-1).seat + 1);
    // Six places on the felt. Files from bigger tables fold the extra seats into the free ones.
    const spots = hand.seats.length > 6 ? null : [...hand.seats].sort((a, b) => (a.seat - base + size) % size - (b.seat - base + size) % size);
    const place = (seat) => (size === 6 ? (seat - base + 6) % 6 : spots ? spots.findIndex((x) => x.seat === seat) : hand.seats.findIndex((x) => x.seat === seat));
    const rows = hand.game.streets.some((x) => x.board) ? s.boards || [s.board] : [];
    const square = isSquare(hand.game), places = isWide(hand.game) ? SQUARE4 : square ? SQUARE : [0, 1, 2, 3, 4], slot = (b) => places.map((i) => (b[i] ? cardEl(b[i], s.dice?.includes(i + 1) ? "gone" : "") : el("span", "rv-slot")));
    const board = el("div", `rv-board${square ? " square" : ""}${isWide(hand.game) ? " wide" : ""}${rows.length > 1 ? " two" : ""}`, null, ...(square ? rows.map((b) => el("div", "", null, ...slot(b))) : rows.flatMap(slot)));
    const auction = ["auction", "bid", "take"].includes(s.type); // then the open cards lie where the board comes
    if (auction) board.replaceChildren(...s.lots.filter((x) => x.seat === null).map((x) => cardRow(x.cards)));
    board.classList.toggle("lots", auction);
    const over = s.type === "win" || last && f.wins.length > 0;
    const pot = el("div", "rv-pot", null, ...(over ? [] : [el("small", "", "Pot"), ` ${num(s.pot, f.cents)}`]));
    const seats = hand.seats.map(({ seat, name }) => {
      const out = s.folded.includes(seat) || s.mucked.includes(seat), mine = seat === hand.me, won = over ? s.won[seat] : 0, start = seatOf(hand.seats, seat).stack, end = over ? seatOf(hand.results, seat).stack : null, net = end === null ? won : end - start;
      const cards = s.cards[seat].filter((c) => c.up || mine || !out).map((c) => (c.up || mine ? c.card || "??" : "??"));
      const plate = el("div", "rv-plate", null, el("span", "n", own && mine ? "You" : name), el("span", "st", num(s.stacks[seat], f.cents)));
      if (seat === hand.button) plate.append(el("span", "rv-dealer", "D"));
      const bet = net ? el("div", `rv-bet ${net > 0 ? "won" : "lost"}`, signed(net, f.cents)) : over ? null : auction && s.bids[seat] !== null ? el("div", "rv-bet", s.bids[seat] ? `Bid ${num(s.bids[seat], f.cents)}` : "No bid") : s.bets[seat] ? el("div", "rv-bet", null, chips(s.bets[seat]), el("span", "", num(s.bets[seat], f.cents)))
        : !over && s.street === "draw" && s.drew[seat].length ? el("div", "rv-bet", s.drew[seat][0] ? `Drew ${s.drew[seat][0]}` : "Stood pat") : null;
      return el("div", `rv-seat p${place(seat)}${mine ? " me" : ""}${out ? " out" : ""}${s.to_act === seat && !/ pass$/.test(s.street) ? " act" : ""}${won ? " win" : ""}`, null,
        cardRow(cards, `${cards.length > 2 ? "many " : ""}${cards.length > 4 ? (cards.length > 6 ? "more six seven " : cards.length > 5 ? "more six " : "more ") : ""}${cards.some((c) => c !== "??") ? "open" : ""}`), plate, ...(bet ? [bet] : []));
    });
    parts.table.classList.toggle("ring", hand.seats.length > 6);
    parts.table.classList.toggle("square", square);
    parts.table.replaceChildren(el("div", "rv-felt"), pot, board, ...seats);
  }

  /** Your hand by street, and what it was worth against the hands that were shown. */
  function drawReview() {
    const { hand, own, id } = view, { f } = parts, { hands, streets } = hand.game, [first, ...rest] = hands;
    parts.review.hidden = parts.note.hidden = true;
    if (!/^(high|omaha_(high|four|rest)|line4?_(high|rest))$/.test(first) || !streets.some((x) => x.board) || !f.cards.length || known(f.cards) < f.cards.length) return;
    if (f.folded && f.foldedOn === null) return; // folded while nobody was watching: which street is not known
    const parted = halves(hand.game), both = parted.includes("points") && parted.includes("few"), LABEL = { low: "Low", draw: "Five cards", bacc: "Baccarat", blackjack: "Blackjack", holdem: "Hold'em", points: "Points", few: "Low points" }, label = Object.fromEntries(rest.map((x, i) => [x, LABEL[parted[i + 1]]])), sides = rest.filter((x, i) => label[x] && !(both && parted[i + 1] === "few")), gap = f.states.at(-1).type === "gap";
    const cut = cutOf(hand.game), versus = first === "high" && !rest.length && f.against.length > 0, end = f.states.at(-1), rows = [];
    // In a game for teams it is your partner's too, if those were turned over: from your two alone nobody knows what you made together.
    const beside = f.mate === null ? [] : end.cards[f.mate].map((c) => c.card).filter(Boolean);
    // What you held on each street: in a game with a draw that is not the hand you ended with.
    for (const [run, board] of (f.boards || [f.board]).entries()) {
      let n = 0, dice = 0;
      for (const x of streets) {
        n += x.board;
        dice += x.draw === "die";
        const now = f.states.findLast((y) => y.street === x.name && y.type !== "gap" && y.type !== "win"), mine = now?.cards[f.me].map((c) => c.card) || [];
        if (n > board.length || !now && !gap) break;
        if (!run || board[n - 1] !== f.board[n - 1]) rows.push({ name: cap(x.name), run: run + 1, street: x.name, board: inPlay(board.slice(0, n), f.dice.slice(0, dice)), cards: [...(mine.length && !mine.includes(null) ? mine : f.cards), ...beside], split: (now || f.states.at(-1)).split.includes(f.me) });
        if (x.name === f.foldedOn) break;
      }
    }
    const head = el("tr", "", null, ...["", beside.length ? "Together" : own ? "Your hand" : "Hand", ...sides.map((x) => label[x]), ...(versus ? ["Chance"] : [])].map((t) => el("th", t === "Chance" ? "rv-chance" : "", t)));
    const got = chances.get(id) || [];
    parts.review.classList.toggle("parts", sides.length > 0);
    parts.review.replaceChildren(el("thead", "", null, head), el("tbody", "", null, ...rows.map((x, i) => {
      const cells = [el("th", "", x.run > 1 ? `${x.name} 2` : x.name), el("td", "", f.mate !== null && x.board.length > 2 ? inWords(omahaValue(x.cards, x.board)) : strength(x.split ? x.cards.slice(cut) : x.cards, x.board, isWide(hand.game) ? LINES4 : isSquare(hand.game) && LINES, Boolean(hand.by_dice) && hand.by_dice.kind !== "pay", factsOf(hand.game)?.discard > 0))];
      for (const side of sides) cells.push(el("td", "", cut && !x.split ? "" : sideHand(side, x.cards, x.board).replace(/ points?$/, ""))); // the column says points
      if (versus) cells.push(el("td", "rv-chance", got[i] ? percent(got[i].share) : "..."));
      const tr = el("tr", "", null, ...cells);
      tr.dataset.street = x.street;
      tr.dataset.run = x.run;
      return tr;
    })));
    parts.review.hidden = false;
    if (!versus) return;
    const others = f.players.filter((p) => f.against.includes(p.seat)).map((p) => p.name);
    parts.note.textContent = `Chance: ${own ? "your" : "the"} share of the pot against the cards ${listed(others)} showed, over every board that could still come. Hands nobody showed are not counted.`;
    parts.note.hidden = false;
    if (got.length < rows.length && wanted !== id) ask(id, [f.cards, ...f.against.map((s) => end.cards[s].map((c) => c.card))], rows.map((x) => x.board));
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
    const s = stats(views(store.sorted()).map((v) => v.f)), share = ([a, b]) => (b ? percent(a / b) : "None yet"), of = ([a, b]) => (b ? `${a} of ${b}` : "");
    const dl = el("dl", "rv-numbers");
    for (const [label, value, more, what] of [
      ["Hands", num(s.hands, false), "", "Hands you were dealt at this table."],
      ["VPIP", share(s.vpip), of(s.vpip), "You put chips in before the flop by choice. Blinds alone do not count."],
      ["PFR", share(s.pfr), of(s.pfr), "You raised before the flop."],
      ["Went to showdown", share(s.showdown), of(s.showdown), "You saw a flop and stayed until hands were shown."],
      ["Won at showdown", share(s.won), of(s.won), "You got there and won at least part of the pot."],
      ["Biggest pot won", num(s.biggest, s.cents), "", "The most you collected in one hand, your own chips included."],
    ]) dl.append(el("div", "", null, el("dt", "", label), el("dd", "", null, el("b", "", value), el("span", "", more)), el("dd", "what", what)));
    const net = el("div", "rv-chart", null, el("h2", "", null, "Net chips ", el("b", "", signed(s.net, s.cents))), el("p", "note", "Won and lost in hands. Chips you bought do not count."));
    if (s.line.length > 2) net.append(chart(s.line, s.cents));
    const notes = [];
    if (s.partial) notes.push(`${s.partial === 1 ? "1 hand was" : `${s.partial} hands were`} not seen from start to end and ${s.partial === 1 ? "is" : "are"} left out of the percentages.`);
    if (s.noNet) notes.push(`${s.noNet === 1 ? "1 of them has" : `${s.noNet} of them have`} no known result in chips, so net chips can be off by that much.`);
    numbers.replaceChildren(net, dl, ...notes.map((t) => el("p", "note", t)));
  }

  function chart(line, cents) {
    const W = 600, H = 150, low = Math.min(...line), high = Math.max(...line), y = (v) => 8 + (H - 16) * (high - v) / (high - low || 1), x = (i) => W * i / (line.length - 1);
    const mark = svg("line", { y1: 0, y2: H, class: "mark", visibility: "hidden", "vector-effect": "non-scaling-stroke" }), tip = el("p", "rv-tip", `Best ${signed(high, cents)}, worst ${signed(low, cents)}`);
    const pic = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img", "aria-label": `Net chips over ${line.length - 1} hands, now ${signed(line.at(-1), cents)}` },
      svg("line", { x1: 0, x2: W, y1: y(0), y2: y(0), class: "zero", "vector-effect": "non-scaling-stroke" }),
      svg("polyline", { points: line.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), "vector-effect": "non-scaling-stroke" }), mark);
    pic.addEventListener("pointermove", (e) => {
      const r = pic.getBoundingClientRect(), i = Math.max(0, Math.min(line.length - 1, Math.round((e.clientX - r.left) / r.width * (line.length - 1))));
      mark.setAttribute("x1", x(i));
      mark.setAttribute("x2", x(i));
      mark.setAttribute("visibility", "visible");
      tip.textContent = i ? `After hand ${i}: ${signed(line[i], cents)}` : "Start";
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
      if (wide() && list.length) { picked = list[0].id; at = 0; rows.get(picked)?.li.firstChild.setAttribute("aria-current", "true"); }
      else box.dataset.view = "list";
    }
    drawDetail();
  }

  /** The table under this must not act on a key meant for the page above it. The shell sees its own keys (H, L, T, Escape) first. */
  function onKey(e) {
    const t = e.target;
    if (!shown() || t.closest?.("dialog, textarea, select, input:not([type=checkbox])")) return;
    const here = t === document.body || root.contains(t);
    if (here || e.key.length === 1) e.stopImmediatePropagation();
    if (!here || e.ctrlKey || e.metaKey || e.altKey || tab === "stats") return;
    const act = { ArrowLeft: () => show(at - 1), ArrowRight: () => show(at + 1), Home: () => show(0), End: () => show(seen.length - 1),
      ArrowUp: () => step(-1), ArrowDown: () => step(1), f: () => openFilters(!setting().open), F: () => openFilters(!setting().open) }[e.key];
    if (setting().open && e.key.toLowerCase() !== "f") return;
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
    /** Escape: closes the filters. True when there was something to close. */
    back() { if (!setting().open || tab === "stats") return false; openFilters(false); return true; },
    /** handId: show this hand. Without it the list opens, on wide screens with the last hand beside it. */
    open(handId) {
      sets.hands.open = sets.imported.open = false;
      const asked = handId && views(store.sorted()).find((v) => v.id === handId);
      if (handId) tab = "hands";
      if (asked) { sets.hands.on = none(); picked = handId; at = 0; box.dataset.view = "detail"; }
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
