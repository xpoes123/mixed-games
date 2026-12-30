// The JSON hand format, versions 1 to 25: docs/HANDS.md. Same checks and same messages as poker/handfile.py.
// Imported text is untrusted: everything returned is rebuilt field by field, and unknown fields are refused.
import { byNumber, byStack, rakeShares } from "./ending.js";
import { MIX, nowNamed, recipeOf, rulesOf, seatsOver, titleOf } from "./recipes.js";

export const VERSION = 1; // what is written, unless the hand needs a newer word. 2: a board run twice. 3: draws in turn, open cards, HANDS_3. 4: bomb pots. 5: three parts. 6: HANDS_6. 7: discard. 8: cents. 9: straddles. 10: split. 11: two boards all along. 12: HANDS_12. 13: HANDS_13. 14: HANDS_14. 15: not used any more. 16: pass. 17: rake. 18: an auction. 19: a die. 20: HANDS_20, four parts. 21: HANDS_21. 23: dice bombs. 24: places. 25: teams
const VERSIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25];
export const LIMITS = { bytes: 8388608, hands: 2000, actions: 500, seats: 10, chips: 1000000000000, name: 40 };

const NUMBERS = ["pay", "cards", "both"]; // what the dice of a dice bomb say
const LIMIT_TYPES = ["no", "pot", "fixed"], FORCED = ["blinds", "bring_in"];
const HANDS = ["high", "omaha_high", "low8", "omaha_low8", "low_a5", "low27", "badugi"];
const HANDS_3 = ["own_high", "bacc_left", "blackjack_left"]; // new in version 3
const HANDS_6 = ["line_high"]; // new in version 6
const HANDS_10 = ["omaha_four", "holdem_two"]; // new in version 10
const HANDS_12 = ["line_bacc"]; // new in version 12: bacc_left takes any three of the board
const HANDS_13 = ["own_points"]; // new in version 13
const HANDS_14 = ["line4_high"]; // new in version 14
const HANDS_20 = ["omaha_rest", "own_rest", "bacc_rest", "blackjack_rest"]; // new in version 20
const HANDS_21 = ["own_few"]; // new in version 21
const HANDS_22 = ["line_rest", "line4_rest", "holdem_two_line", "holdem_two_line4", "line_blackjack", "line4_bacc", "line4_blackjack", "line_bacc_rest", "line_blackjack_rest", "line4_bacc_rest", "line4_blackjack_rest",
  "points_rest", "few_rest"]; // new in version 22: the other ways to put the same parts together
const ALL = [[2, HANDS], [3, HANDS_3], [6, HANDS_6], [10, HANDS_10], [12, HANDS_12], [13, HANDS_13], [14, HANDS_14], [20, HANDS_20], [21, HANDS_21], [22, HANDS_22]];
/** How many cards a split picks, by the hand type they are for. They are the first of the hand from then on. 0 in a game without. */
export const cutOf = (g) => (g.hands.some((h) => h.startsWith("holdem_two")) ? 2 : 0);
// `draw` of a street on which nobody gets new cards, the action it asks for: how many cards that names, and since which version. A split names cutOf(game).
const PICKS = { discard: [0, 7], split: [2, 10], pass: [0, 16] }; // for a pass the street says it: "pass3". After a discard two cards are left: thrownOf
/** How many cards everybody throws away for good: one, or two of four from version 25. */
const thrownOf = (g) => (g.streets[0].deal.length === 4 ? 2 : 1);
const isPick = (x) => typeof x === "string" && Object.hasOwn(PICKS, x);
/** The action that a street without new cards asks for, null on any other street. */
const pickOf = (draw) => (typeof draw !== "string" ? null : /^pass[1-6]$/.test(draw) ? "pass" : isPick(draw) && draw !== "pass" ? draw : null);
const HALVES = ["high", "low", "omaha", "draw", "bacc", "blackjack", "holdem", "points", "few"]; // the first two are all that versions 1 and 2 know
const OPENS = ["position", "low_card", "high_card", "high_hand", "low_hand"];
const STAKES = ["ante", "small_blind", "big_blind", "bring_in", "small_bet", "big_bet"];
const DECISIONS = ["fold", "check", "call", "bet", "raise", "complete", "bring_in", "draw", "draw_keep", ...Object.keys(PICKS)];
const FIELDS = {
  ante: ["seat", "amount"], blind: ["seat", "amount"], straddle: ["seat", "amount"], bring_in: ["seat", "amount"], street: ["name"],
  deal: ["seat", "down", "up"], board: ["cards"], fold: ["seat"], check: ["seat"], call: ["seat", "amount"],
  bet: ["seat", "amount"], raise: ["seat", "amount"], complete: ["seat", "amount"], draw: ["seat", "cards"],
  draw_keep: ["seat", "keep"], discard: ["seat", "cards"], split: ["seat", "cards"], pass: ["seat", "cards"], reshuffle: [], run_twice: [], return: ["seat", "amount"], show: ["seat", "cards"], muck: ["seat"],
  win: ["pot", "half", "seat", "amount", "hand"], rake: ["amount"], gap: ["board", "hands", "wins"],
  auction: ["lots"], bid: ["seat", "amount"], take: ["seat", "cards"], // from version 18
  die: ["n"], // from version 19
};

const street = (name, deal, board, draw, bet) => ({ name, deal, board, draw, bet });
const flop = (hole) => [street("preflop", hole, 0, false, "small"), street("flop", "", 3, false, "small"),
  street("turn", "", 1, false, "big"), street("river", "", 1, false, "big")];
const stud = () => [street("3rd street", "ddu", 0, false, "small"), street("4th street", "u", 0, false, "small"),
  street("5th street", "u", 0, false, "big"), street("6th street", "u", 0, false, "big"), street("7th street", "d", 0, false, "big")];
const triple = () => [street("before the draw", "ddddd", 0, false, "small"), street("first draw", "", 0, true, "small"),
  street("second draw", "", 0, true, "big"), street("third draw", "", 0, true, "big")];
const rules = (key, name, limit, forced, hands, opens, streets, more = {}) =>
  ({ key, name, limit, cap: limit === "fixed" ? 4 : null, forced, hands, opens, streets, ...more });
const POSITION = ["position", "position"];
// The games with a name, as in poker/games.py. A file always carries its rules; for these keys, and for one made of parts like "o5-9-draw-five", they must be exactly these.
export const GAMES = new Map([
  rules("td27", "2-7 Triple Draw", "fixed", "blinds", ["low27"], POSITION, triple()),
  rules("lhe", "Limit Hold'em", "fixed", "blinds", ["high"], POSITION, flop("dd")),
  rules("o8", "Omaha 8 or Better", "fixed", "blinds", ["omaha_high", "omaha_low8"], POSITION, flop("dddd")),
  rules("razz", "Razz", "fixed", "bring_in", ["low_a5"], ["high_card", "low_hand"], stud()),
  rules("stud", "Seven Card Stud", "fixed", "bring_in", ["high"], ["low_card", "high_hand"], stud()),
  rules("stud8", "Stud 8 or Better", "fixed", "bring_in", ["high", "low8"], ["low_card", "high_hand"], stud()),
].map((g) => [g.key, g]));
/** The rules of a game that is a recipe, as a file has them. */
function made(key, name) {
  const { limit, hands, streets, ...more } = rulesOf(recipeOf(key));
  return rules(key, name, limit, "blinds", hands, POSITION, streets, more);
}
for (const [key, name] of Object.entries(MIX.names)) GAMES.set(key, made(key, name));
const SEVEN = ["sobacc", "sojack", "sodraw", "sodrawbacc"]; // SOHE with seven cards
/** Before version 21: half for Omaha, half for the most points. */
const OLD = new Map([["pass49", { ...GAMES.get("pass49"), hands: ["omaha_high", "own_points"] }]]);

/** message: what is wrong. action: 1 for the first action, null when it is not about one. */
export class HandError extends Error {
  constructor(message, action = null) {
    super(message);
    this.name = "HandError";
    this.action = action;
  }
}
const fail = (message) => { throw new HandError(message); };

// ---- shape

function fields(o, path, required, optional = []) {
  if (o === null || typeof o !== "object" || Array.isArray(o)) fail(`${path}: must be an object`);
  for (const k of Object.keys(o)) if (!required.includes(k) && !optional.includes(k)) fail(`${path}: unknown field`);
  for (const k of required) if (!Object.hasOwn(o, k)) fail(`${path}: ${k} is missing`);
  return o;
}
function int(x, path, low, high) {
  if (!Number.isSafeInteger(x) || x < low || x > high) fail(`${path}: must be a whole number from ${low} to ${high}`);
  return x + 0;
}
function list(x, path, low, high) {
  if (!Array.isArray(x) || x.length < low || x.length > high) fail(`${path}: must be a list of ${low} to ${high}`);
  return x;
}
function oneOf(x, path, options) {
  if (typeof x !== "string" || !options.includes(x)) fail(`${path}: must be one of ${options.join(", ")}`);
  return x;
}
function bool(x, path) {
  if (typeof x !== "boolean") fail(`${path}: must be true or false`);
  return x;
}
// Control characters, line separators, bidi overrides, byte order mark and lone surrogates.
const BAD_TEXT = /[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f\ufeff\ud800-\udfff]/u;
function text(x, path, max) {
  if (typeof x !== "string" || !x || x.length > 2 * max || [...x].length > max || BAD_TEXT.test(x)) {
    fail(`${path}: must be plain text of 1 to ${max} characters`);
  }
  return x;
}
const CARD = /^[2-9TJQKA][cdhs]$/;
function cards(x, path, low, high, unknown) {
  return list(x, path, low, high).map((c) => {
    if (typeof c !== "string" || !(CARD.test(c) || (unknown && c === "??"))) {
      fail(`${path}: ${unknown ? 'a card is like "Td", or "??" when unknown' : 'a card is like "Td"'}`);
    }
    return c;
  });
}
const matches = (x, path, pattern, what) => (typeof x === "string" && pattern.test(x) ? x : fail(`${path}: ${what}`));

const PART = [[/^holdem_two/, "holdem"], [/^own_(high|rest)$/, "draw"], [/bacc/, "bacc"], [/blackjack/, "blackjack"], [/points/, "points"], [/few/, "few"]], partOf = (h) => PART.find(([is]) => is.test(h))?.[1];
/** What the parts of a split pot are called, in the order of the game's hands: `half` in a win. */
export const halves = ({ hands }) => (hands.length > 1 && hands.slice(1).every(partOf) ? ["omaha", ...hands.slice(1).map(partOf)] : ["high", "low"].slice(0, hands.length));
/** Does this game need version 3? */
const newWords = (g) => g.hands.some((h) => HANDS_3.includes(h)) || g.streets.some((s) => s.bet === "none");

/** Has it a street on which players throw a card away for good, split their cards or pass some on? */
const picks = (g) => g.streets.some((s) => pickOf(s.draw));
/** Has it a street on which a die is thrown for the board? */
const hasDice = (g) => g.streets.some((s) => s.draw === "die");
/** The cards of a board that count: a die takes one away for good, but for a 6. */
export const inPlay = (board, dice = []) => board.filter((_, i) => !dice.includes(i + 1));
/** The streets of a flip, in which nobody decides anything, so everyone gets only what they would keep. */
const flipStreets = (g) => g.streets.filter((s) => !s.draw || s.draw === "die").map((s) => (s.deal && g.streets.some((x) => x.draw === "discard") ? { ...s, deal: s.deal.slice(thrownOf(g)) } : s));

function readGame(o, v) {
  fields(o, "game", ["key", "name", "limit", "cap", "forced", "hands", "opens", "streets"], [...(v > 10 ? ["boards"] : []), ...(v > 17 ? ["lots"] : []), ...(v > 24 ? ["team"] : [])]);
  if (v < 20 && typeof o.key === "string" && SEVEN.includes(o.key.split("_")[0])) fail("game: SOHE had other rules with seven cards before version 20, and hands of those are not read any more");
  const g = {
    key: v > 21 ? matches(o.key, "game.key", /^[a-z0-9_-]{1,52}$/, "must be 1 to 52 of a-z, 0-9, _ and -") : matches(o.key, "game.key", /^[a-z0-9_]{1,20}$/, "must be 1 to 20 of a-z, 0-9 and _"),
    name: text(o.name, "game.name", v > 21 ? 140 : v > 14 ? 48 : LIMITS.name),
    limit: oneOf(o.limit, "game.limit", LIMIT_TYPES),
    cap: o.cap === null ? null : int(o.cap, "game.cap", 1, 100),
    forced: oneOf(o.forced, "game.forced", FORCED),
    hands: list(o.hands, "game.hands", 1, v > 21 ? 5 : v > 19 ? 4 : v > 4 ? 3 : 2).map((h) => oneOf(h, "game.hands", ALL.flatMap(([since, kinds]) => (since <= Math.max(v, 2) ? kinds : [])))),
    opens: list(o.opens, "game.opens", 2, 2).map((h) => oneOf(h, "game.opens", OPENS)),
    streets: list(o.streets, "game.streets", 1, 10).map((s, i) => {
      const path = `game.streets[${i}]`;
      fields(s, path, ["name", "deal", "board", "draw", "bet"]);
      const out = {
        name: text(s.name, `${path}.name`, LIMITS.name),
        deal: matches(s.deal, `${path}.deal`, /^(?=.{0,7}$)d*u*$/, "must be up to 7 letters, d for down, then u for up"),
        board: int(s.board, `${path}.board`, 0, v > 13 ? 8 : 5), draw: pickOf(s.draw) && v >= PICKS[pickOf(s.draw)][1] || s.draw === "die" && v > 18 ? s.draw : bool(s.draw, `${path}.draw`),
        bet: oneOf(s.bet, `${path}.bet`, v > 2 ? ["small", "big", "none"] : ["small", "big"]),
      };
      if (pickOf(s.draw) && s.bet !== "none") fail(`${path}.bet: there is no betting on a street with a ${pickOf(s.draw)}`);
      if (s.bet === "none" && (!s.draw || s.deal || s.board)) fail(`${path}.bet: only a street with nothing but a draw can go without betting`);
      if (s.draw === "die" && (s.deal || s.board || s.bet === "none" || o.streets.slice(0, i).reduce((n, x) => n + x.board, 0) !== 5)) fail(`${path}.draw: a die is thrown for five board cards, and before a round of betting`);
      return out;
    }),
  };
  if (Object.hasOwn(o, "lots")) {
    g.lots = int(o.lots, "game.lots", 1, 6);
    const [first] = g.streets;
    if (g.forced !== "blinds" || first.draw || first.deal.includes("u") || first.deal.length <= g.lots) fail("game.lots: only for blinds, and a first deal of more cards than that, all down");
  }
  if (Object.hasOwn(o, "boards")) {
    g.boards = int(o.boards, "game.boards", 2, 2);
    if (!g.streets.some((s) => s.board)) fail("game.boards: this game has no board");
  }
  if (Object.hasOwn(o, "team")) { // partners sit across from each other and play one hand. What one of them does, both do; only cards and wins are said for each
    g.team = int(o.team, "game.team", 2, 2);
    if (g.forced !== "blinds" || g.lots || g.boards || g.streets.some((s) => s.draw || s.deal.includes("u"))) fail("game.team: only for blinds, one board and cards dealt down, without draws");
  }
  if (g.cap !== null && g.limit !== "fixed") fail("game.cap: only a fixed game has a cap");
  const base = g.key.split("_")[0];
  if (base.includes("-") && !recipeOf(nowNamed(base))) fail("game.key: no game is made of these parts");
  const now = nowNamed(g.key), known = GAMES.get(g.key) || v > 21 && recipeOf(now) && { ...made(now, g.name), key: g.key };
  const same = (rules) => JSON.stringify(rules) === JSON.stringify(g);
  if (known && !same(known) && !(g.key === "auctionplo" && same({ ...known, lots: 3 })) /* so it was for a few hours: three cards were picked at once */ && !(v < 21 && same(OLD.get(g.key)))) fail(`game: these are not the rules of ${g.key}; a variant needs its own key`);
  return g;
}

function readStakes(o, g) {
  fields(o, "stakes", STAKES);
  const s = {};
  for (const k of STAKES) s[k] = int(o[k], `stakes.${k}`, 0, LIMITS.chips);
  const blinds = g.forced === "blinds";
  if (blinds ? !s.small_blind || s.small_blind > s.big_blind || s.bring_in : s.small_blind || s.big_blind || !s.bring_in) {
    fail("stakes: the blinds or the bring-in do not fit the game");
  }
  if (g.limit === "fixed" || !blinds ? !s.small_bet || s.small_bet > s.big_bet || s.bring_in >= s.small_bet : s.small_bet || s.big_bet) {
    fail("stakes: small_bet and big_bet do not fit the game");
  }
  return s;
}

/** `run` is 1 or 2, on boards and wins after run_twice, and in a game with two boards. */
const readRun = (o) => (Object.hasOwn(o, "run") ? { run: int(o.run, "run", 1, 2) } : {});

function readWin(o, v) {
  return {
    ...readRun(o), pot: int(o.pot, "pot", 0, 9), half: o.half === null ? null : oneOf(o.half, "half", HALVES.slice(0, v > 20 ? 9 : v > 12 ? 8 : v > 9 ? 7 : v > 2 ? 6 : 2)),
    seat: int(o.seat, "seat", 0, 9), amount: int(o.amount, "amount", 1, LIMITS.chips),
    hand: o.hand === null ? null : text(o.hand, "hand", LIMITS.name),
  };
}

function readAction(o, v) {
  if (o === null || typeof o !== "object" || Array.isArray(o)) fail("must be an object");
  const type = Object.hasOwn(o, "type") ? o.type : undefined;
  if (typeof type !== "string" || !Object.hasOwn(FIELDS, type) || type === "run_twice" && v < 2 || type === "draw_keep" && v < 3 || type === "straddle" && v < 9 || type === "rake" && v < 17 || ["auction", "bid", "take"].includes(type) && v < 18 || type === "die" && v < 19 || isPick(type) && v < PICKS[type][1]) fail("unknown type");
  const run = v > 1 ? ["run"] : [], more = { board: run, win: run, gap: [...(v > 1 ? ["board2"] : []), ...(v > 16 ? ["rake"] : []), ...(v > 18 ? ["dice"] : [])], draw: v > 2 ? ["open"] : [] };
  if (type === "deal") fields(o, type, ["type", "seat"], ["down", "up"]);
  else fields(o, type, ["type", ...FIELDS[type]], more[type]);
  if (type === "win") return { type, ...readWin(o, v) };
  if (type === "gap") {
    return {
      type, board: cards(o.board, "board", 0, v > 13 ? 16 : v > 5 ? 9 : 5, false), ...(Object.hasOwn(o, "board2") ? { board2: cards(o.board2, "board2", 0, v > 13 ? 16 : v > 5 ? 9 : 5, false) } : {}),
      hands: list(o.hands, "hands", 0, LIMITS.seats).map((h) => {
        fields(h, "hands", ["seat", "cards", "folded", "shown"]);
        return { seat: int(h.seat, "seat", 0, 9), cards: cards(h.cards, "cards", 0, 7, true),
          folded: bool(h.folded, "folded"), shown: bool(h.shown, "shown") };
      }),
      wins: list(o.wins, "wins", 0, 100).map((w) => readWin(fields(w, "wins", FIELDS.win, run), v)), ...(Object.hasOwn(o, "rake") ? { rake: int(o.rake, "rake", 1, LIMITS.chips) } : {}),
      ...(Object.hasOwn(o, "dice") ? { dice: list(o.dice, "dice", 1, 10).map((n) => int(n, "dice", 1, 6)) } : {}),
    };
  }
  const a = { type, ...readRun(o) };
  for (const k of FIELDS[type]) {
    if (k === "seat") a.seat = int(o.seat, "seat", 0, 9);
    else if (k === "amount") a.amount = int(o.amount, "amount", type === "bid" ? 0 : 1, LIMITS.chips);
    else if (k === "n") a.n = int(o.n, "n", 1, 6);
    else if (k === "lots") a.lots = list(o.lots, "lots", 3, LIMITS.seats + 1).map((lot) => cards(lot, "lots", 1, 6, false));
    else if (k === "name") a.name = text(o.name, "name", LIMITS.name);
    else if (k === "keep") a.keep = bool(o.keep, "keep");
    else if (k === "cards") a.cards = cards(o.cards, "cards", type === "discard" && v < 25 ? 1 : PICKS[type]?.[0] || (type === "draw" ? 0 : 1), type === "take" ? 6 : type === "discard" ? (v < 25 ? 1 : 2) : PICKS[type]?.[0] || (type === "board" && v > 13 ? 8 : 7), type === "draw" || isPick(type));
    else if (Object.hasOwn(o, k)) a[k] = cards(o[k], k, 1, 7, k === "down");
  }
  if (Object.hasOwn(o, "open")) a.open = bool(o.open, "open") || fail("open: must be true or left out"); // only written when it is
  if (type === "deal" && !a.down && !a.up) fail("deal: down or up is missing");
  return a;
}

function numbered(i, run) {
  try {
    return run();
  } catch (e) {
    if (e instanceof HandError && e.action === null) e.action = i + 1;
    throw e;
  }
}

/** Shape only. Gives a clean copy with the fields in the documented order. */
function read(o) {
  fields(o, "hand", ["v", "game", "stakes", "button", "me", "seats", "complete", "actions", "results"], ["id", "at", "bomb", "by_dice", "places", "cents"]);
  if (!VERSIONS.includes(o.v)) fail("hand: only versions 1 to 25 can be read");
  if (Object.hasOwn(o, "bomb") && o.v < 4 || Object.hasOwn(o, "cents") && o.v < 8 || Object.hasOwn(o, "by_dice") && o.v < 23 || Object.hasOwn(o, "places") && o.v < 24) fail("hand: unknown field");
  const h = { v: o.v };
  if (Object.hasOwn(o, "id")) h.id = matches(o.id, "id", /^[A-Za-z0-9_-]{1,40}$/, "must be 1 to 40 letters, digits, - or _");
  if (Object.hasOwn(o, "at")) h.at = int(o.at, "at", 0, 8640000000000000);
  h.game = readGame(o.game, h.v);
  h.stakes = readStakes(o.stakes, h.game);
  if (Object.hasOwn(o, "bomb")) { // only written when it is one
    h.bomb = int(o.bomb, "bomb", 1, LIMITS.chips);
    if (h.game.forced !== "blinds" || h.stakes.ante || !h.game.streets.slice(1).some((s) => s.board)) {
      fail("bomb: only in a game with blinds and a board, and without another ante");
    }
  }
  if (Object.hasOwn(o, "by_dice")) { // only written when it is one
    const d = o.by_dice, g = h.game;
    fields(d, "by_dice", ["kind", "numbers"]);
    if (!NUMBERS.includes(d.kind)) fail(`by_dice.kind: must be one of ${NUMBERS.join(", ")}`);
    if (!h.bomb) fail("by_dice: only in a bomb pot");
    if (d.kind !== "pay" && (String(g.hands) !== "high" || g.streets.some((s, i) => s.deal !== (i ? "" : "dd") || s.draw) || g.lots)) fail("by_dice: only Hold'em has cards by number");
    h.by_dice = { kind: d.kind, numbers: list(d.numbers, "by_dice.numbers", 2, LIMITS.seats).map((n) => int(n, "by_dice.numbers", 1, 6)) };
  }
  if (Object.hasOwn(o, "places")) { // only written when the cards do not go to the next player on the left
    h.places = int(o.places, "places", 2, 9);
    if (!h.game.streets.some((s) => pickOf(s.draw) === "pass")) fail("places: nothing is passed in this game");
  }
  if (Object.hasOwn(o, "cents")) h.cents = bool(o.cents, "cents") || fail("cents: must be true or left out"); // only written when it is so
  if (h.game.team && h.by_dice) fail("by_dice: not in a game for teams");
  h.button = int(o.button, "button", 0, 9);
  h.me = o.me === null ? null : int(o.me, "me", 0, 9);
  h.seats = list(o.seats, "seats", 2, LIMITS.seats).map((s, i) => {
    const path = `seats[${i}]`;
    fields(s, path, ["seat", "name", "stack"]);
    return { seat: int(s.seat, `${path}.seat`, 0, 9), name: text(s.name, `${path}.name`, LIMITS.name),
      stack: int(s.stack, `${path}.stack`, 1, LIMITS.chips) };
  });
  if (h.places >= h.seats.length) fail("places: must be less than the number of seats");
  if (h.by_dice) {
    const { kind, numbers } = h.by_dice;
    if (numbers.length !== h.seats.length) fail("by_dice.numbers: must have one for each seat");
    if (kind !== "pay" && sum(numbers) + sum(h.game.streets.map((s) => s.board)) * (h.game.boards || 1) > 52) fail("by_dice.numbers: more cards than a deck has");
  }
  const seats = h.seats.map((s) => s.seat);
  if (seats.some((s, i) => i && s <= seats[i - 1])) fail("seats: must be in rising order, each seat once");
  if (!seats.includes(h.button)) fail("button: nobody is in that seat");
  if (h.me !== null && !seats.includes(h.me)) fail("me: nobody is in that seat");
  if (h.game.team) {
    if (seats.length !== 4 && seats.length !== 6) fail("seats: teams of two need 4 or 6 players");
    const ring = ringOf(h.seats, h.button), half = ring.length / 2;
    if (ring.some((s, i) => i < half && s.stack !== ring[i + half].stack)) fail("seats: partners must have the same stack, that of the shorter one");
  }
  h.complete = bool(o.complete, "complete");
  h.actions = list(o.actions, "actions", 1, LIMITS.actions).map((a, i) => numbered(i, () => readAction(a, h.v)));
  h.results = list(o.results, "results", seats.length, seats.length).map((r, i) => {
    const path = `results[${i}]`;
    fields(r, path, ["seat", "stack"]);
    if (r.seat !== seats[i]) fail(`${path}.seat: must list the same seats as seats, in the same order`);
    return { seat: seats[i], stack: r.stack === null && !h.complete ? null : int(r.stack, `${path}.stack`, 0, LIMITS.chips * LIMITS.seats) };
  });
  return h;
}

// ---- chips and cards, action by action

const sum = (xs) => xs.reduce((a, b) => a + b, 0);
/** Left of the button first. Of a team one is in the first half and the other as far on in the second. */
export const ringOf = (players, button) => [...players.filter((p) => p.seat > button), ...players.filter((p) => p.seat <= button)];
const map = (players, f) => Object.fromEntries(players.map((p) => [p.seat, f(p)]));

class Table {
  constructor(hand) {
    this.hand = hand;
    this.players = hand.seats.map(({ seat, stack }) =>
      ({ seat, stack, bet: 0, put: 0, bid: null, dead: 0, won: 0, folded: false, mucked: false, shown: false, cards: [], drew: [], split: false }));
    const { by_dice: d } = hand;
    this.bySeat = d && Object.fromEntries(hand.seats.map((s, i) => [s.seat, d.numbers[i]])); // everybody's die
    this.owed = null; // what each has to put in for their number: p.dead then, in the main pot like a bid
    this.short = []; // who has too few chips for it
    if (d && d.kind !== "cards") {
      const { put, short } = byStack(d.numbers, hand.bomb, hand.seats.map((s) => s.stack));
      this.owed = Object.fromEntries(hand.seats.map((s, i) => [s.seat, put[i]]));
      this.short = short.map((i) => hand.seats[i].seat);
    }
    this.cut = cutOf(hand.game); // then p.split: the first `cut` cards are those that were picked, the others for the other hand
    if (this.cut && hand.game.streets.every((s) => s.draw !== "split")) for (const p of this.players) p.split = true; // in a flip nobody splits: the cards come like that
    this.ring = ringOf(this.players, hand.button);
    this.size = hand.game.team || 1; // how many play one hand
    this.mates = this.size > 1 && new Map(this.ring.map((p, i) => [p, this.ring[(i + this.ring.length / 2) % this.ring.length]]));
    this.street = -1;
    this.straddle = 0; // what was put in
    this.board = [];
    this.both = Boolean(hand.game.boards); // two boards from the start, dealt one after the other on each street
    this.board2 = this.both ? [] : null; // or the second board once it runs twice
    this.run = this.both ? 1 : null; // 1 or 2, the board being dealt
    this.first = 0; // the first street of each run
    this.out = new Set(); // known cards that are not in the deck
    this.loose = new Set(); // those of them that were passed on, or perhaps not, by somebody whose choice is not known: anybody may hold them
    this.passing = []; // [player, the cards they pass, null for an unknown one] until the last one has said
    this.reshuffled = false; // then a card of a folded hand may be out a second time
    this.toDraw = [];
    this.inTurn = false; // each player gets the new cards before the next one draws
    this.opening = false; // the card being dealt is one the player may refuse
    this.offered = null; // the player who has to say so
    this.toDeal = []; // [seat, "ddu"]
    this.toBoard = 0;
    this.toThrow = false; // a die is due
    this.dice = []; // what was thrown: 1 to 5 took that card of the board out
    this.order = []; // who bid, the first to pick first. A bid is in the main pot whatever the others put in, and never matched: not part of p.put
    this.lots = null; // in an auction: { cards, seat }
    this.pots = null; // set by the rake, or the first win
    this.raked = 0;
    this.showdown = false;
    this.closed = false; // an uncalled bet went back: no more betting on this street
    this.done = false;
  }

  get rules() { return this.hand.game.streets[this.street]; }
  get live() { return this.players.filter((p) => !p.folded && !p.mucked); }
  /** Whoever does the same as this player, themselves first. */
  team(p) { return this.mates ? [p, this.mates.get(p)] : [p]; }
  /** How many hands are left, which in teams is half as many as players. */
  get left() { return new Set(this.live.map((p) => Math.min(...this.team(p).map((q) => q.seat)))).size; }
  get last() { return this.street === this.hand.game.streets.length - 1; }

  player(seat) { return this.players.find((p) => p.seat === seat) || fail(`nobody is in seat ${seat}`); }

  /** The part of the biggest bet nobody matched. */
  excess() {
    const [top, ...others] = [...this.players].sort((a, b) => b.put - a.put), second = others.find((p) => !this.team(top).includes(p));
    return top.put > second.put ? { seat: top.seat, amount: top.put - second.put } : null;
  }

  /** Main and side pots from what each player put in, folded money included. A mucked hand still separates pots but wins none. */
  layers(paid) {
    let pots = [];
    const seats = this.players.filter((p) => !p.folded);
    let last = 0;
    const bids = sum(this.players.map((p) => p.bid || 0)), apart = bids + sum(this.players.map((p) => p.dead));
    if (apart) pots.push({ amount: apart, seats: seats.map((p) => p.seat) });
    for (const level of [...new Set(this.players.map(paid))].sort((a, b) => a - b)) {
      if (!level) continue;
      const amount = sum(this.players.map((p) => Math.min(paid(p), level) - Math.min(paid(p), last)));
      const able = seats.filter((p) => paid(p) >= level).map((p) => p.seat);
      const top = pots[pots.length - 1];
      last = level;
      if (top && (!able.length || String(able) === String(top.seats))) top.amount += amount;
      else pots.push({ amount, seats: able });
    }
    if (this.short.length) pots = byNumber(pots.map((p) => [p.amount, p.seats]), map(this.players, (p) => p.dead), this.short, bids).map(([amount, who]) => ({ amount, seats: [...who] }));
    for (const pot of pots) pot.seats = pot.seats.filter((seat) => !this.player(seat).mucked);
    return pots;
  }

  /** Chips the player must add to call, as the engine counts it. */
  price(p) {
    const { forced } = this.hand.game, { big_blind, bring_in } = this.hand.stakes;
    const floor = this.street ? 0 : forced === "blinds" ? this.straddle || big_blind : bring_in; // a short blind still costs the others a full one
    const others = this.live.filter((q) => !this.team(p).includes(q));
    const highest = Math.max(...this.players.map((q) => q.bet));
    const amount = Math.min(p.stack, Math.max(highest, floor) - p.bet);
    if (others.some((q) => q.stack)) return amount;
    return Math.min(amount, Math.max(0, Math.max(...others.map((q) => q.bet)) - p.bet));
  }

  pay(p, amount, blind = true) {
    if (amount > p.stack) fail(`seat ${p.seat} has only ${p.stack}`);
    for (const q of this.team(p)) {
      q.stack -= amount;
      q.put += amount;
      if (blind) q.bet += amount;
    }
  }

  /** `held`: it does not come from the deck, somebody has it. */
  take(card, held = false) {
    if (card === "??") return null;
    if (held && this.loose.delete(card)) return card;
    if (this.out.has(card)) fail(`${card} is already out`);
    this.out.add(card);
    return card;
  }

  /** What somebody picked in an auction was open. Once they split or throw away cards nobody knows, it may be any of theirs, or gone. */
  forget(p, cards, first = 0) {
    if (!this.hand.game.lots || !cards.includes("??")) return;
    for (const c of p.cards.slice(first)) {
      if (c.card !== null) this.loose.add(c.card);
      Object.assign(c, { card: null, up: false });
    }
  }

  dealt() {
    this.decided();
    if (this.inTurn && this.toDeal.length) fail(`seat ${this.toDeal[0][0]} must be dealt cards first`);
    if (this.toDraw.length) fail(`seat ${this.toDraw[0]} must ${pickOf(this.rules.draw) || "draw"} first`);
    if (this.toDeal.length) fail(`seat ${this.toDeal[0][0]} must be dealt cards first`);
    if (this.toBoard) fail("the board cards must be dealt first");
    if (this.toThrow) fail("the die must be thrown first");
    if (this.auction) fail("the auction is not over");
  }

  /** Is it still to come, or going on? */
  get auction() { return Boolean(this.hand.game.lots) && this.street === 0 && (this.lots || []).filter((x) => x.seat !== null).length < this.players.length; }

  on_auction(a) {
    const size = this.hand.game.lots, due = this.players.length + 1;
    if (!size || this.street !== 0 || this.lots) fail("there is no auction now");
    if (this.toDeal.length) fail(`seat ${this.toDeal[0][0]} must be dealt cards first`);
    if (a.lots.length !== due || a.lots.some((lot) => lot.length !== size)) fail(`${due} lots of ${size} are due`);
    this.lots = a.lots.map((lot) => ({ cards: lot.map((c) => this.take(c)), seat: null }));
  }

  on_bid(a, p) {
    if (!this.lots || p.bid !== null) fail(`seat ${p.seat} cannot bid now`);
    if (this.order.some((q) => q.bid < a.amount)) fail("the highest bid comes first");
    if (a.amount > p.stack) fail(`seat ${p.seat} has only ${p.stack}`);
    p.stack -= a.amount;
    p.bid = a.amount;
    this.order.push(p);
  }

  on_take(a, p) {
    if (!this.auction || this.order.length < this.players.length) fail("nobody can take cards now");
    const first = this.order[this.lots.filter((x) => x.seat !== null).length];
    if (p !== first) fail(`seat ${first.seat} takes cards first`);
    const lot = this.lots.find((x) => x.seat === null && String(x.cards) === String(a.cards)) || fail("those cards are not one of the lots that are left");
    lot.seat = p.seat;
    p.cards.push(...lot.cards.map((card) => ({ card, up: false })));
  }

  decided() {
    if (this.offered) fail(`seat ${this.offered.seat} must keep or refuse the open card first`);
  }

  /** The betting on this street is over and every matched chip is in the pot. */
  settle() {
    if (this.street < 0) fail("the first street has not started");
    this.dealt();
    this.finished();
    const back = this.excess();
    if (back) fail(`seat ${back.seat} must get ${back.amount} back first (return)`);
    for (const p of this.players) p.bet = 0;
  }

  finished() {
    const { live } = this, back = this.excess();
    if (this.left < 2) return;
    const level = [...this.players].sort((a, b) => b.put - a.put)[back ? this.size : 0].put;
    for (const p of live) if (p.stack && p.put < level) fail(`the betting is not over: seat ${p.seat} still has to act`);
  }

  /** Turn cards of this player face up, or name cards nobody knew. */
  /** A whole hand that was split comes with the picked cards first. */
  reveal(p, shown) {
    if (!p.split || shown.length !== p.cards.length) return this.turnUp(p, shown, p.cards);
    this.turnUp(p, shown.slice(0, this.cut), p.cards.slice(0, this.cut));
    this.turnUp(p, shown.slice(this.cut), p.cards.slice(this.cut));
  }

  turnUp(p, shown, cards) {
    const left = [...shown];
    for (const c of cards) {
      const i = c.card === null ? -1 : left.indexOf(c.card);
      if (i >= 0) {
        left.splice(i, 1);
        c.up = true;
      }
    }
    for (const card of left) {
      const slot = cards.find((c) => c.card === null) || fail(`seat ${p.seat} does not hold ${card}`);
      const again = this.reshuffled && p.folded && !p.cards.some((c) => c.card === card);
      slot.card = again ? card : this.take(card, true);
      slot.up = true;
    }
  }

  apply(a) {
    if (this.done) fail("the hand is already over");
    const p = a.seat === undefined ? null : this.player(a.seat);
    if (DECISIONS.includes(a.type)) this.decide(a, p);
    else this[`on_${a.type}`](a, p);
  }

  on_ante(a, p) { this.post(a, p, false); }
  on_blind(a, p) { this.post(a, p, true); }
  post(a, p, blind) {
    if (this.street >= 0) fail(`${a.type} must come before the first street`);
    if (blind && this.hand.bomb) fail("a bomb pot has no blinds");
    if (this.owed) {
      if (p.dead || a.amount !== this.owed[p.seat]) fail(p.dead ? `seat ${p.seat} has put in the ante already` : `the ante of seat ${p.seat} is ${this.owed[p.seat]} by the die`);
      p.stack -= a.amount;
      p.dead = a.amount;
      return;
    }
    this.pay(p, a.amount, blind);
  }

  on_straddle(a, p) {
    const { forced, limit } = this.hand.game, big = this.hand.stakes.big_blind, [, , left] = this.ring;
    if (this.street >= 0) fail("straddle must come before the first street");
    if (this.hand.bomb || forced !== "blinds" || limit === "fixed" || !left || this.straddle || this.mates) fail("there can be no straddle here");
    if (p !== left) fail(`only seat ${left.seat}, left of the big blind, can straddle`);
    if (a.amount !== 2 * big) fail(`a straddle is twice the big blind, ${2 * big}`);
    this.pay(p, a.amount);
    this.straddle = a.amount;
  }

  on_street(a) {
    const again = this.run === 1 && this.last && !this.both;
    if (this.last && !again) fail("there are no more streets");
    const index = again ? this.first : this.street + 1, next = this.hand.game.streets[index];
    if (this.pots) fail("the pot has been won");
    if (a.name !== next.name) fail(`the next street is ${next.name}`);
    if (this.street >= 0) this.settle();
    if (this.left < 2) fail("only one player is left");
    const late = !index && this.owed && this.ring.find((p) => !p.dead);
    if (late) fail(`seat ${late.seat} must put in the ante first`);
    this.street = index;
    if (again) this.run = 2;
    this.closed = false;
    const seats = this.ring.filter((p) => !p.folded).map((p) => p.seat);
    const due = next.deal.slice(index ? 0 : this.hand.game.lots || 0); // the others come from the auction
    this.toDeal = due ? seats.map((s) => [s, due]) : [];
    if (!index && this.bySeat && this.hand.by_dice.kind !== "pay") this.toDeal = seats.map((s) => [s, "d".repeat(this.bySeat[s])]);
    this.toThrow = next.draw === "die";
    this.toDraw = next.draw && !this.toThrow ? seats : [];
    this.toBoard = next.board;
    this.inTurn = next.bet === "none";
  }

  on_deal(a, p) {
    this.decided();
    if (this.toDraw.length && !(this.inTurn && this.toDeal.length)) fail(`seat ${this.toDraw[0]} must draw first`);
    if (!this.toDeal.length) fail("no cards are due");
    const [seat, due] = this.toDeal[0], { down = [], up = [] } = a;
    if (seat !== a.seat) fail(`seat ${seat} is dealt next`);
    if ("d".repeat(down.length) + "u".repeat(up.length) !== due) {
      fail(`seat ${seat} is due ${due.split("u")[0].length} down and ${due.split("d").pop().length} up`);
    }
    for (const c of down) p.cards.push({ card: this.take(c), up: false });
    for (const c of up) p.cards.push({ card: this.take(c), up: true });
    this.toDeal.shift();
    if (this.opening) {
      this.opening = false;
      this.offered = p;
    }
  }

  on_board(a) {
    if (this.toDraw.length || this.toDeal.length) this.dealt();
    if (!this.toBoard || a.cards.length !== this.toBoard) fail(this.toBoard ? `${this.toBoard} board cards are due` : "no board cards are due");
    this.checkRun(a);
    for (const c of a.cards) (this.run === 2 ? this.board2 : this.board).push(this.take(c));
    if (this.both) this.run = 3 - this.run;
    if (!this.both || this.run === 1) this.toBoard = 0;
  }

  on_die(a) {
    if (!this.toThrow) fail("no die is due");
    this.toThrow = false;
    this.dice.push(a.n);
  }

  checkRun(a) {
    if (this.both && this.pots && this.pots[0].runs.length === 1) {
      if (a.run) fail("everybody else folded, so the pot is not split by boards");
      return;
    }
    if (!this.run && a.run) fail("the board has not been run twice");
    if (this.run && !a.run) fail("run is missing");
    if (this.run && a.type === "board" && a.run !== this.run) fail(`these cards belong to run ${this.run}`);
  }

  on_run_twice() {
    if (this.both) fail("a game with two boards is not run twice");
    if (this.run) fail("it is run twice already");
    if (hasDice(this.hand.game)) fail("a game with dice is not run twice");
    if (this.pots || !this.showdown || this.last) fail("only an all-in with board cards to come can be run twice");
    this.dealt();
    const wait = this.live.find((q) => !q.shown);
    if (wait) fail(`seat ${wait.seat} must show first`);
    if (!this.hand.game.streets.slice(this.street + 1).some((s) => s.board)) fail("this game has no board to run twice");
    this.run = 1;
    this.first = this.street + 1;
    this.board2 = [...this.board];
  }

  on_reshuffle() {
    if (!this.toDeal.length && !this.toBoard) fail("nothing is being dealt");
    this.reshuffled = true;
    const held = this.live.flatMap((p) => p.cards.map((c) => c.card)).filter((c) => c !== null);
    this.out = new Set([...held, ...this.board, ...(this.board2 || [])]);
  }

  decide(a, p) {
    if (this.street < 0) fail("the first street has not started");
    if (this.pots || this.showdown || this.closed) fail("the betting is over");
    if (p.folded) fail(`seat ${p.seat} has folded`);
    if (a.type === "draw_keep") {
      if (this.offered !== p) fail(`seat ${p.seat} has no open card to keep or refuse`);
      this.offered = null;
      if (!a.keep) {
        p.cards.pop();
        this.toDeal.push([p.seat, "d"]);
      }
      return;
    }
    const { draw } = this.hand.game.streets[this.street], pick = pickOf(draw);
    if (isPick(a.type)) {
      if (pick !== a.type || this.toDraw[0] !== p.seat) fail(isPick(pick) && this.toDraw.length ? `seat ${this.toDraw[0]} must ${pick} first` : `there is no ${a.type} now`);
      if (a.type === "pass") return this.passOn(p, a.cards, Number(draw[4]));
      if (a.type === "split" && a.cards.length !== this.cut) fail(this.cut ? `a split names ${this.cut} cards in this game` : "nothing in this game says what a split is for");
      if (a.type === "discard" && a.cards.length !== thrownOf(this.hand.game)) fail(`a discard names ${thrownOf(this.hand.game)} cards in this game`);
      this.forget(p, a.cards);
      const picked = [];
      for (const card of a.cards) {
        const i = p.cards.findIndex((c) => c.card === (card === "??" ? null : card));
        if (i < 0) fail(card === "??" ? `seat ${p.seat} has no unknown card to ${a.type}` : `seat ${p.seat} does not hold ${card}`);
        picked.push(...p.cards.splice(i, 1));
      }
      if (a.type === "split") {
        p.cards = [...picked, ...p.cards];
        p.split = true;
      }
      this.toDraw.shift();
      return;
    }
    if (a.type === "draw") {
      if (pick) fail("there is no draw now");
      if (this.inTurn) {
        this.decided();
        if (this.toDeal.length) fail(`seat ${this.toDeal[0][0]} must be dealt cards first`);
      }
      if (this.toDraw[0] !== p.seat) fail(this.toDraw.length ? `seat ${this.toDraw[0]} must draw first` : "there is no draw now");
      if (a.open && (!this.inTurn || a.cards.length !== 1)) fail("only a single card can be drawn open, and only when players draw in turn");
      const first = p.split ? this.cut : 0; // what was picked in a split stays
      this.forget(p, a.cards, first);
      for (const card of a.cards) {
        const i = p.cards.findIndex((c, k) => k >= first && c.card === (card === "??" ? null : card));
        if (i < 0) fail(card === "??" ? `seat ${p.seat} has no unknown card to discard` : `seat ${p.seat} does not hold ${card}${first ? " among the cards that can be drawn to" : ""}`);
        p.cards.splice(i, 1);
      }
      p.drew.push(a.cards.length);
      if (a.cards.length) {
        this.toDeal.push([p.seat, a.open ? "u" : "d".repeat(a.cards.length)]);
        this.opening = Boolean(a.open);
      }
      this.toDraw.shift();
      return;
    }
    this.dealt();
    if (this.left < 2) fail("only one player is left");
    if (!this.street && this.hand.bomb) fail("a bomb pot has no betting on the first street");
    if (!p.stack) fail(`seat ${p.seat} is all in`);
    const price = this.price(p), highest = Math.max(...this.players.map((q) => q.bet));
    if (a.type === "fold") for (const q of this.team(p)) q.folded = true;
    else if (a.type === "check") {
      if (price) fail(`seat ${p.seat} cannot check, it is ${price} to call`);
    } else if (a.type === "call") {
      if (!price) fail("there is nothing to call");
      if (a.amount !== price) fail(`a call adds ${price}, not ${a.amount}`);
      this.pay(p, price);
    } else if (a.type === "bring_in") {
      if (this.hand.game.forced !== "bring_in" || this.street || highest) fail("there is no bring-in now");
      if (a.amount !== Math.min(p.stack, this.hand.stakes.bring_in)) fail(`the bring-in is ${Math.min(p.stack, this.hand.stakes.bring_in)}`);
      this.pay(p, a.amount);
    } else {
      if (a.type === "bet" && highest) fail("there is a bet already, this is a raise");
      if (a.type === "raise" && !highest) fail("there is no bet to raise");
      if (a.amount <= highest) fail(`${a.type} to ${a.amount} is not above the bet of ${highest}`);
      this.pay(p, a.amount - p.bet);
    }
  }

  /** Everybody chooses before any card moves; in a file they say so from the left of the button. Then all of them go so many places to the left as seatsOver() says. */
  passOn(p, cards, count) {
    if (cards.length !== count) fail(`${count} card${count > 1 ? "s" : ""} must be passed here`);
    const chosen = [];
    for (const card of cards) {
      if (card === "??") {
        chosen.push(null);
        continue;
      }
      const free = p.cards.filter((c) => !chosen.includes(c));
      const slot = free.find((c) => c.card === card) || free.find((c) => c.card === null) || fail(`seat ${p.seat} does not hold ${card}`);
      if (slot.card === null) slot.card = this.take(card, true);
      chosen.push(slot);
    }
    this.passing.push([p, chosen]);
    this.toDraw.shift();
    if (this.toDraw.length) return;
    for (const [q, gone] of this.passing) {
      q.cards = q.cards.filter((c) => !gone.includes(c));
      if (!gone.includes(null)) continue;
      for (const c of q.cards) if (c.card !== null) this.loose.add(c.card); // any of the others may have gone
      q.cards = q.cards.slice(gone.filter((c) => c === null).length).map(() => ({ card: null, up: false }));
    }
    const far = seatsOver(this.hand.places, this.passing.length);
    this.passing.forEach(([, gone], k) => this.passing[(k + far) % this.passing.length][0].cards.push(...gone.map((c) => c || { card: null, up: false })));
    this.passing = [];
  }

  on_return(a, p) {
    if (this.street < 0 || this.pots) fail("there is no uncalled bet");
    if (!(this.hand.bomb && this.auction && !this.lots && !this.toDeal.length)) this.dealt(); // an ante that is too big for the others goes back before the bids
    this.finished();
    const back = this.excess() || fail("there is no uncalled bet");
    if (back.seat !== a.seat || back.amount !== a.amount) fail(`the uncalled bet is ${back.amount} from seat ${back.seat}`);
    for (const q of this.team(p)) {
      q.stack += a.amount;
      q.put -= a.amount;
      q.bet = Math.max(0, q.bet - a.amount);
    }
    this.closed = true;
  }

  on_show(a, p) {
    if (this.pots) { // by choice, after the hand
      if (a.cards.every((card) => p.cards.some((c) => c.card === card && c.up))) fail("those cards are already shown");
      this.reveal(p, a.cards);
      return;
    }
    this.face(p);
    if (a.cards.length !== p.cards.length) fail(`seat ${p.seat} must show all ${p.cards.length} cards`);
    if (this.team(p).some((q) => q.mucked)) fail("partners show or muck together");
    this.reveal(p, a.cards);
    if (p.cards.some((c) => !c.up)) fail(`seat ${p.seat} must show all ${p.cards.length} cards`);
    p.shown = true;
  }

  on_muck(a, p) {
    this.face(p);
    if (this.left < 2) fail("the last hand cannot be mucked");
    if (this.team(p).some((q) => q.shown)) fail("partners show or muck together");
    p.mucked = true;
  }

  face(p) {
    if (this.pots) fail("the pot has been won");
    this.settle();
    if (p.folded || p.mucked) fail(`seat ${p.seat} is out of the hand`);
    if (p.shown) fail(`seat ${p.seat} has already shown`);
    if (this.left < 2 && !this.showdown) fail("only one player is left, there is no showdown");
    if (!this.last && this.live.filter((q) => q.stack).length > this.size) fail("it is too early to show");
    this.showdown = true;
  }

  open(rake = 0) {
    this.settle();
    if (this.left > 1 || this.showdown) {
      if (!this.last || this.run === 1 && !this.both) fail("there are streets to come");
      const wait = this.live.find((q) => !q.shown);
      if (wait) fail(`seat ${wait.seat} must show or muck first`);
    }
    const pots = this.layers((q) => q.put), amounts = pots.map((pot) => pot.amount);
    if (rake * 10 > sum(amounts)) fail("the rake is over a tenth of the pot");
    if (rake % this.size) fail("partners pay the same rake");
    for (const [i, less] of rakeShares(amounts.map((x) => x / this.size), rake / this.size).entries()) { // all shares are of the chips of one partner
      const pot = pots[i];
      pot.amount -= less * this.size;
      const half = Math.floor(pot.amount / this.size / 2) * this.size; // an odd chip goes to run 1
      pot.runs = this.run && (this.left > 1 || this.showdown) ? [0, pot.amount - half, half] : [pot.amount];
    }
    this.pots = pots;
    this.raked = rake;
  }

  on_rake(a) {
    if (this.pots) fail("the rake is taken once, before the first win");
    this.open(a.amount);
  }

  on_win(a, p) {
    if (!this.pots) this.open();
    this.checkRun(a);
    const pot = this.pots[a.pot] || fail(`there is no pot ${a.pot}`);
    if (!pot.seats.includes(a.seat)) fail(`seat ${a.seat} cannot win pot ${a.pot}`);
    const run = a.run ?? 0;
    if (a.amount > pot.runs[run]) fail(`only ${pot.runs[run]} is left in pot ${a.pot}${run ? ` of run ${run}` : ""}`);
    if (a.half && this.hand.game.hands.length < 2) fail("this game has no high and low half");
    if (a.half && !halves(this.hand.game).includes(a.half)) fail(`the halves of this game are ${halves(this.hand.game).slice(0, -1).join(", ")} and ${halves(this.hand.game).at(-1)}`);
    if (a.hand !== null && !p.shown) fail("only a shown hand has a name");
    pot.amount -= a.amount;
    pot.runs[run] -= a.amount;
    p.stack += a.amount;
    p.won += a.amount;
  }

  on_gap(a) {
    if (this.hand.complete) fail("gap belongs in an incomplete hand only");
    if (String(a.board.slice(0, this.board.length)) !== String(this.board)) fail("the board does not continue the one before");
    this.board = [...a.board];
    if (this.run && !a.board2) fail("board2 is missing");
    if (this.board2 && String(a.board2.slice(0, this.board2.length)) !== String(this.board2)) fail("board2 does not continue the one before");
    this.board2 = a.board2 ? [...a.board2] : null;
    if (a.dice || this.dice.length) {
      const dice = a.dice || [];
      if (String(dice.slice(0, this.dice.length)) !== String(this.dice) || dice.length > this.hand.game.streets.filter((s) => s.draw === "die").length) fail("the dice do not continue those before");
      this.dice = [...dice];
    }
    for (const h of a.hands) {
      const p = this.player(h.seat);
      p.cards = h.cards.map((c) => ({ card: c === "??" ? null : c, up: h.shown && c !== "??" }));
      p.folded = h.folded;
      p.shown = h.shown;
      p.split ||= this.cut > 0 && h.shown;
    }
    const second = a.board2 || [], apart = second.findIndex((c, i) => i < this.board.length && c !== this.board[i]);
    const shared = apart < 0 ? second.length : apart;
    const known = [...this.board, ...second.slice(shared)], twice = (xs) => new Set(xs).size !== xs.length;
    // In a game with draws the deck may run out: then folded cards are dealt again, to others or to the board.
    const again = this.hand.game.streets.some((s) => s.draw && s.draw !== "die");
    for (const p of this.players) {
      const own = p.cards.map((c) => c.card).filter((c) => c !== null);
      if (again && p.folded) { if (twice(own)) fail("a card appears twice"); } else known.push(...own);
    }
    if (twice(known)) fail("a card appears twice");
    for (const w of a.wins) this.player(w.seat).won += w.amount;
    this.raked = a.rake || 0;
    for (const [i, r] of this.hand.results.entries()) {
      const p = this.players[i];
      p.bet = 0;
      if (r.stack === null) continue;
      p.stack = r.stack;
      p.put = Math.max(0, this.hand.seats[i].stack + p.won - r.stack - (p.bid || 0) - p.dead);
    }
    this.pots = [];
    this.done = true;
  }

  /** After the last action. */
  finish() {
    const { complete, results, seats } = this.hand;
    if (!complete) {
      if (!this.done) fail("an incomplete hand must end with a gap");
      if (results.every((r) => r.stack !== null) && sum(results.map((r) => r.stack)) + this.raked !== sum(seats.map((s) => s.stack))) {
        fail("results: the stacks do not add up to the chips at the start");
      }
      return;
    }
    if (!this.pots) fail("the hand stops before the pot is won");
    const left = this.pots.findIndex((p) => p.amount);
    if (left >= 0) fail(`${this.pots[left].amount} of pot ${left} is not won by anyone`);
    for (const [i, r] of results.entries()) {
      if (r.stack !== this.players[i].stack) fail(`results: seat ${r.seat} ends with ${this.players[i].stack}, not ${r.stack}`);
    }
  }

  /** light: only what the step itself was, for reading many hands. */
  state(a, n, next, light = false) {
    const { players } = this, amount = a.amount ?? null, seat = a.seat ?? null;
    const step = { n, type: a.type, seat, amount, all_in: ["ante", "blind", "straddle", "bid"].includes(a.type) || DECISIONS.includes(a.type)
      ? Boolean(amount) && !this.player(seat).stack : false, street: this.street < 0 ? null : this.rules.name };
    if (light) return step;
    const actor = next && DECISIONS.includes(next.type) ? players.find((p) => p.seat === next.seat) : null;
    let call = null;
    if (actor && next.type === "bring_in") call = Math.min(actor.stack, this.hand.stakes.bring_in);
    else if (actor && !["draw", "draw_keep"].includes(next.type) && !isPick(next.type)) call = this.price(actor);
    return {
      ...step, board: [...this.board], ...(this.board2 ? { boards: [[...this.board], [...this.board2]] } : {}),
      ...(this.hand.game.lots ? { lots: (this.lots || []).map((x) => ({ cards: [...x.cards], seat: x.seat })), bids: map(players, (p) => p.bid) } : {}),
      ...(hasDice(this.hand.game) ? { dice: [...this.dice] } : {}),
      pot: this.done ? 0 : sum(players.map((p) => p.put + (p.bid || 0) + p.dead - p.won)) - this.raked,
      pots: this.pots ? this.pots.filter((p) => p.amount).map((p) => ({ amount: p.amount, seats: [...p.seats] }))
        : this.layers((p) => p.put - p.bet),
      bets: map(players, (p) => p.bet), stacks: map(players, (p) => p.stack), put: map(players, (p) => p.put + (p.bid || 0) + p.dead), ...(this.owed ? { dead: map(players, (p) => p.dead) } : {}),
      won: map(players, (p) => p.won), cards: map(players, (p) => p.cards.map((c) => ({ card: c.card, up: c.up }))),
      drew: map(players, (p) => [...p.drew]), folded: players.filter((p) => p.folded).map((p) => p.seat),
      mucked: players.filter((p) => p.mucked).map((p) => p.seat), revealed: players.filter((p) => p.shown).map((p) => p.seat), split: players.filter((p) => p.split).map((p) => p.seat),
      to_act: actor ? actor.seat : null, to_call: call, done: this.done,
    };
  }
}

function replay(hand, light = false) {
  const table = new Table(hand), states = [], full = light ? [hand.actions.length - 1, hand.actions.findLastIndex((a) => a.type !== "win")] : null;
  for (const [i, a] of hand.actions.entries()) {
    numbered(i, () => table.apply(a));
    if (i === hand.actions.length - 1) {
      numbered(i, () => table.finish());
      table.done = true;
    }
    states.push(table.state(a, i + 1, hand.actions[i + 1], light && !full.includes(i)));
  }
  return states;
}

// ---- interface

/** One state per action. Throws HandError when the hand is broken. */
export const steps = (hand) => replay(read(hand));
/** The same in a fraction of the time: only the last state and the last before the pot is won are whole, of the others you get n, type, seat, amount, all_in and street. */
export const outline = (hand) => replay(read(hand), true);

/** null when the hand is sound, otherwise {message, action}. */
export function verify(hand) {
  try {
    outline(hand);
    return null;
  } catch (e) {
    return problem(e);
  }
}
const problem = (e) => {
  if (!(e instanceof HandError)) throw e;
  return { message: e.message, action: e.action };
};

/** text of a file -> {hands, errors: [{hand, action, message}]}. hand: 1 for the first, null when it is the file. Good hands are kept. */
export function parse(source) {
  const file = (message) => ({ hands: [], errors: [{ hand: null, action: null, message }] });
  if (typeof source !== "string") return file("this is not text");
  if (source.length > LIMITS.bytes || new TextEncoder().encode(source).length > LIMITS.bytes) {
    return file(`the file is over ${LIMITS.bytes / 1048576} MB`);
  }
  let data, all;
  try {
    data = JSON.parse(source);
  } catch {
    return file("the file is not JSON");
  }
  try {
    all = [data];
    if (data !== null && typeof data === "object" && !Array.isArray(data) && Object.hasOwn(data, "hands")) {
      fields(data, "file", ["v", "hands"]);
      if (!VERSIONS.includes(data.v)) fail("file: only versions 1 to 25 can be read");
      all = list(data.hands, "hands", 1, LIMITS.hands);
    }
  } catch (e) {
    return file(problem(e).message);
  }
  const hands = [], errors = [];
  for (const [i, o] of all.entries()) {
    try {
      const hand = read(o);
      replay(hand, true);
      hands.push(hand);
    } catch (e) {
      errors.push({ hand: i + 1, ...problem(e) });
    }
  }
  return { hands, errors };
}

/** Without id, time, names, `me` and every down card that was not shown to the table. */
export function anonymize(hand) {
  const h = read(hand);
  delete h.id;
  delete h.at;
  h.me = null;
  h.seats = h.seats.map((s, i) => ({ ...s, name: `Seat ${i + 1}` }));
  h.actions = h.actions.map((a) => {
    if (a.type === "deal" && a.down) return { ...a, down: a.down.map(() => "??") };
    if (a.type === "draw" || isPick(a.type)) return { ...a, cards: a.cards.map(() => "??") };
    if (a.type === "gap") return { ...a, hands: a.hands.map((g) => (g.shown ? g : { ...g, cards: g.cards.map(() => "??") })) };
    return a;
  });
  return h;
}

function write(h) {
  const parts = Object.entries(h).map(([k, v]) => (k === "actions"
    ? `"actions":[\n${v.map((a) => JSON.stringify(a)).join(",\n")}\n]` : `${JSON.stringify(k)}:${JSON.stringify(v)}`));
  return `{${parts.join(",\n")}}`;
}

/** File text of one hand or a list of hands. Throws HandError rather than write a broken file. */
export function stringify(hands, { anonymous = false } = {}) {
  const clean = (h) => {
    const hand = anonymous ? anonymize(h) : read(h);
    replay(hand, true);
    return write(hand);
  };
  if (!Array.isArray(hands)) return `${clean(hands)}\n`;
  list(hands, "hands", 1, LIMITS.hands);
  return `{"v":${Math.max(...hands.map((h) => h.v))},"hands":[\n${hands.map(clean).join(",\n")}\n]}\n`;
}

// ---- from what the server sent

const face = (c) => {
  const card = typeof c === "string" ? c : c && typeof c === "object" ? c.card : null;
  return typeof card === "string" && CARD.test(card) ? card : "??";
};
const faces = (xs) => (Array.isArray(xs) ? xs.map(face) : []);

function stakesFor(game, s) {
  const blinds = game.forced === "blinds", fixed = game.limit === "fixed";
  return {
    ante: blinds ? 0 : s.ante, small_blind: !blinds ? 0 : fixed ? Math.floor(s.small_bet / 2) : s.small_blind,
    big_blind: !blinds ? 0 : fixed ? s.small_bet : s.big_blind, bring_in: blinds ? 0 : s.bring_in,
    small_bet: fixed ? s.small_bet : 0, big_bet: fixed ? 2 * s.small_bet : 0,
  };
}

/** The record of docs/HANDS.md -> a checked hand. Throws HandError when the record does not make a sound hand. */
export function fromRecord(rec) {
  rec = { ...rec, game: nowNamed(rec.game) };
  let game = GAMES.get(rec.game) || recipeOf(rec.game) && made(rec.game, rec.name || titleOf(recipeOf(rec.game))) || fail("game: unknown game");
  if (game.lots && rec.lots) game = { ...game, lots: rec.lots[0].cards.length }; // three in the first Auction Omaha hands
  // Played by the rules before: nothing for the fewest points, though some pot had a chip for each of three parts.
  const all = rec.wins || [], pots = {};
  for (const w of all) pots[`${w.pot} ${w.run}`] = (pots[`${w.pot} ${w.run}`] || 0) + w.amount;
  if (OLD.has(rec.game) && all.some((w) => w.half === "points") && !all.some((w) => w.half === "few") && Math.max(...Object.values(pots)) > 2) game = OLD.get(rec.game);
  // Nobody draws in a flip: other rules than the game's own, so another key.
  if (rec.kind === "flip" && (game.lots || game.boards || game.streets.some((s) => s.draw && s.draw !== "die"))) {
    const { lots, boards: two, ...rest } = game;
    game = { ...rest, key: `${game.key}_flip`, streets: flipStreets(game) };
  }
  if (rec.double && !game.boards) game = { ...game, key: game.key + (game.key.endsWith("_flip") ? "2" : "_double"), name: `${game.name}, double board`, boards: 2 };
  // Dice bombs from before had no limit where the game has none, and do not say so.
  if (rec.by_dice?.limit === "pot" && game.limit === "no") game = { ...game, key: `${game.key}_pot`, name: game.name.replace("No Limit", "Pot Limit").replace("no limit", "pot limit"), limit: "pot" };
  const complete = rec.complete !== false, me = rec.me ?? null;
  const people = [...rec.players].sort((a, b) => a.seat - b.seat);
  // In a flip the ante is all that a player has in it. Somebody with fewer chips than the others has put in less.
  const antes = new Map(rec.kind === "flip" ? (rec.log || []).filter((e) => e.type === "ante").map((e) => [e.seat, e.amount]) : []), flip = Math.max(0, ...antes.values());
  // Of two partners the richer one plays with what the other has: the rest is not in the hand.
  const from = (p) => p.stack_start ?? p.start, ring = ringOf(people, rec.button), beside = new Map(game.team ? ring.map((p, i) => [p.seat, from(p) - Math.min(from(p), from(ring[(i + ring.length / 2) % ring.length]))]) : []);
  const boards = rec.boards ? rec.boards.map(faces) : [faces(rec.board)];
  const hand = { v: Math.max(rec.cents ? 8 : 0, rec.log?.some((e) => e.type === "straddle") ? 9 : 0, rec.rake ? 17 : 0, game.lots ? 18 : 0, GAMES.has(rec.game) ? 0 : 22, ...game.streets.map((s) => (s.draw === "die" ? 19 : s.draw === "discard" && thrownOf(game) > 1 ? 25 : pickOf(s.draw) ? PICKS[pickOf(s.draw)][1] : 0)),
    ...ALL.slice(1).map(([since, kinds]) => (game.hands.some((h) => kinds.includes(h)) ? since : 0)), game.boards ? 11 : 0, game.hands.length > 2 ? 5 : 0, rec.bomb ? 4 : 0, rec.by_dice ? 23 : 0, rec.places > 1 ? 24 : 0, game.team ? 25 : 0, newWords(game) ? 3 : 0, boards.length) };
  if (rec.id !== undefined && rec.id !== null) hand.id = rec.id;
  if (rec.at !== undefined && rec.at !== null) hand.at = rec.at;
  Object.assign(hand, {
    game, stakes: { ...stakesFor(game, rec.stakes), ...(flip ? { ante: flip } : {}) }, ...(rec.bomb ? { bomb: rec.bomb } : {}), ...(rec.by_dice ? { by_dice: { kind: rec.by_dice.kind, numbers: people.map((p) => rec.by_dice.thrown.find((d) => d.seat === p.seat).n) } } : {}), ...(rec.places > 1 ? { places: rec.places } : {}), ...(rec.cents ? { cents: true } : {}), button: rec.button, me,
    seats: people.map((p) => ({ seat: p.seat, name: p.name, stack: antes.get(p.seat) || from(p) - (beside.get(p.seat) || 0) })), complete, actions: [],
    results: people.map((p) => ({ seat: p.seat, stack: 0 })),
  });
  const log = rec.log || [], draws = game.streets.some((s) => s.draw === true), splits = game.streets.some((s) => s.draw === "split"), picked = (seat) => log.some((e) => isPick(e.type) && e.seat === seat);
  // Passing: your own passes tell what you were dealt, if you saw every one of them.
  const passing = game.streets.some((s) => pickOf(s.draw) === "pass"), mine = log.filter((e) => e.type === "pass" && e.seat === me).length;
  const given = passing && rec.passed?.length === mine ? rec.passed.map((x) => ({ gave: faces(x.gave), got: faces(x.got) })) : [];
  const dealtFirst = (p) => (given.length === mine ? given.reduceRight((all, x) => [...all.filter((c) => !x.got.includes(c)), ...x.gave], faces(p.cards)) : []);
  const drawn = (seat) => log.filter((e) => e.type === "draw" && e.seat === seat).length;
  /** Your own cards after each draw. What was not seen follows from what was: kept cards stay in front, new ones come behind them. */
  const own = (p) => {
    if (passing) return [dealtFirst(p)];
    if (picks(game) && !draws) { // three or four cards before, two after
      const end = faces(p.cards);
      if (splits) return [end, end];
      return picked(p.seat) ? [p.held?.[0] || [...end, ...Array(thrownOf(game)).fill("??")], end] : [end];
    }
    const counts = log.filter((e) => e.type === "draw" && e.seat === p.seat).map((e) => e.count);
    const all = Array.from({ length: counts.length + 1 }, (_, i) => p.held?.[i] || null);
    counts.forEach((n, i) => { if (!n) all[i + 1] ??= all[i]; });
    for (let i = counts.length; i--;) if (all[i + 1]) all[i] ??= [...all[i + 1].slice(0, all[i + 1].length - counts[i]), ...Array(counts[i]).fill("??")];
    const n = counts.length, end = faces(p.cards);
    if (n && all[n - 1] && end.length === all[n - 1].length && !end.includes("??")) all[n] ??= end; // the last draw was not seen, but where it led to
    return all.includes(null) ? null : all;
  };
  const last = (seat) => {
    const p = people.find((q) => q.seat === seat) || fail(`nobody is in seat ${seat}`), kept = draws ? own(p) : !picks(game) && Array.isArray(p.held) && p.held;
    return kept && kept.length ? faces(kept[draws ? drawn(seat) : kept.length - 1]) : faces(p.cards);
  };
  // Shape first, with a stand-in action, so that Table only ever sees clean values.
  read({ ...hand, complete: true, actions: [{ type: "reshuffle" }] });
  const table = new Table(hand);
  const add = (a) => numbered(hand.actions.length, () => {
    const action = readAction(a, hand.v);
    table.apply(action);
    hand.actions.push(action);
  });
  const back = () => {
    const extra = table.street >= 0 && !table.pots && table.excess();
    if (extra) add({ type: "return", ...extra });
  };
  /** What this player held after n draws, if the record says so. */
  const held = (seat, n) => {
    const kept = seat === me && own(people.find((q) => q.seat === seat));
    return kept && kept[n] ? faces(kept[n]) : null;
  };
  const passed = () => !draws ? 0 : game.streets.slice(0, table.street + 1).filter((s) => s.draw === true).length;
  const deal = () => {
    while (table.toDeal.length && (table.inTurn || !table.toDraw.length)) {
      if (table.opening) return; // the log ends before the open card
      const [seat, due] = table.toDeal[0], from = table.player(seat).cards.length, a = { type: "deal", seat };
      let known = draws || picks(game) ? held(seat, passed()) : last(seat);
      if (known && draws && passed()) { // what is not in the hand already is new
        const now = table.player(seat).cards.map((c) => c.card), fresh = now.includes(null) ? known.slice(from) : known.filter((c) => !now.includes(c));
        known = [...Array(from).fill("??"), ...(fresh.length === due.length ? fresh : [])];
      }
      if (known && !from && seat === me && rec.lots) known = known.filter((c) => !rec.lots.some((x) => x.seat === me && faces(x.cards).includes(c))); // what you picked in an auction was not dealt to you
      const got = [...due].map((kind, i) => (known && (kind === "u" || seat === me) ? known[from + i] ?? "??" : "??"));
      const down = got.filter((_, i) => due[i] === "d"), up = got.filter((_, i) => due[i] === "u");
      if (down.length) a.down = down;
      if (up.length) a.up = up;
      add(a);
    }
    while (table.toBoard && !table.toDraw.length && !table.toDeal.length) {
      const from = (table.run === 2 ? table.board2 : table.board).length, cards = (boards[(table.run || 1) - 1] || []).slice(from, from + table.toBoard);
      add({ type: "board", ...(table.run ? { run: table.run } : {}), cards });
    }
  };

  for (const [i, e] of log.entries()) {
    if (e.type === "win" || e.type === "turned") continue; // the wins say more
    if (e.type === "auction" && !rec.lots) break; // seen by nobody any more: what follows cannot be told without it
    const { type, seat } = e;
    if (type === "join" || table.mates && (["ante", "blind"].includes(type) && table.ring.indexOf(table.player(seat)) >= table.ring.length / 2 || type === "fold" && table.player(seat).folded)) continue; // the partner does the same, which a file does not say
    if (["street", "show", "muck"].includes(type) || type === "auction" && rec.bomb) back();
    if (type === "street") add({ type, name: e.name });
    else if (type === "draw") {
      const before = held(seat, passed() - 1), after = held(seat, passed());
      const thrown = before && after ? before.filter((c) => c === "??" || !after.includes(c)) : [];
      add({ type, seat, cards: thrown.length === e.count ? thrown : Array(e.count).fill("??"), ...(e.open ? { open: true } : {}) });
    } else if (type === "pass") {
      const own = seat === me ? given[0]?.gave : e.to === me ? given[0]?.got : null;
      add({ type, seat, cards: own || Array(e.count).fill("??") });
      if (log[i + 1]?.type !== "pass") given.shift(); // the last one of this pass
    } else if (isPick(type)) {
      const before = held(seat, 0) || [], after = held(seat, draws ? 0 : 1) || [], thrown = before.filter((c) => !after.includes(c));
      add({ type, seat, cards: type === "split" ? after.length ? after.slice(0, cutOf(game)) : Array(cutOf(game)).fill("??") : thrown.length === thrownOf(game) ? thrown : Array(thrownOf(game)).fill("??") });
    } else if (type === "draw_open") add({ type: "deal", seat, up: [face(e.card)] });
    else if (type === "draw_keep") add({ type, seat, keep: e.keep });
    else if (type === "die") add({ type, n: e.n });
    else if (type === "auction") add({ type, lots: rec.lots.map((lot) => faces(lot.cards)) });
    else if (type === "take") add({ type, seat, cards: faces(rec.lots.find((lot) => lot.seat === seat)?.cards) });
    else if (type === "reshuffle" || type === "run_twice") add({ type });
    else if (type === "show") add({ type, seat, cards: last(seat) });
    else if (type === "fold" || type === "check" || type === "muck") add({ type, seat });
    else add({ type, seat, amount: e.amount });
    if (["street", "draw", "draw_keep", "reshuffle"].includes(type) && !["reshuffle", "draw_open"].includes(log[i + 1]?.type)) deal();
  }
  const wins = (rec.wins || []).map(({ run, pot, half, seat, amount, hand: name }) => ({ ...(run ? { run } : {}), pot, half, seat, amount, hand: name }));
  const extra = Object.entries(rec.shown ?? rec.extra ?? {}).map(([seat, xs]) => [Number(seat), faces(xs).filter((c) => c !== "??")])
    .filter(([, xs]) => xs.length).sort((a, b) => a[0] - b[0]);

  if (complete) {
    back();
    if (rec.rake) add({ type: "rake", amount: rec.rake });
    for (const w of wins) add({ type: "win", ...w });
    for (const [seat, xs] of extra) {
      if (!xs.every((x) => table.player(seat).cards.some((c) => c.card === x && c.up))) add({ type: "show", seat, cards: xs });
    }
    hand.results = table.players.map((p) => ({ seat: p.seat, stack: p.stack }));
  } else {
    hand.results = people.map((p) => ({ seat: p.seat, stack: p.end === undefined || p.end === null ? null : p.end - (beside.get(p.seat) || 0) - (flip ? (p.stack_start ?? p.start) - antes.get(p.seat) : 0) }));
    const known = hand.results.every((r) => r.stack !== null);
    if (known && sum(hand.results.map((r) => r.stack)) + (rec.rake || 0) !== sum(hand.seats.map((s) => s.stack))) {
      for (const r of hand.results) r.stack = null; // better unknown than wrong
    }
    const shown = new Map(extra), longer = (x, y) => (x.length > y.length ? x : y);
    add({
      type: "gap", board: longer(boards[0], table.board), ...(boards[1] || table.board2 ? { board2: longer(boards[1] || [], table.board2 || []) } : {}), wins, ...(rec.rake ? { rake: rec.rake } : {}), ...(hasDice(game) && (rec.dice?.length || table.dice.length) ? { dice: rec.dice?.length > table.dice.length ? [...rec.dice] : [...table.dice] } : {}),
      hands: people.map((p) => {
        // What was held before a draw may be thrown away by now, so it counts only when the end is not known.
        const end = faces(p.cards), cards = end.length && !end.includes("??") ? end : last(p.seat);
        return { seat: p.seat, cards: cards.length ? cards : shown.get(p.seat) || [], folded: Boolean(p.folded),
          shown: Boolean(p.shown) || (!cards.length && shown.has(p.seat)) };
      }),
    });
  }
  const clean = read(hand);
  replay(clean, true);
  return clean;
}
