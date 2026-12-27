// The JSON hand format, version 1: docs/HANDS.md. Same checks and same messages as poker/handfile.py.
// Imported text is untrusted: everything returned is rebuilt field by field, and unknown fields are refused.
export const VERSION = 1;
export const LIMITS = { bytes: 4194304, hands: 500, actions: 500, seats: 10, chips: 1000000000000, name: 40 };

const LIMIT_TYPES = ["no", "pot", "fixed"], FORCED = ["blinds", "bring_in"];
const HANDS = ["high", "omaha_high", "low8", "omaha_low8", "low_a5", "low27", "badugi"];
const OPENS = ["position", "low_card", "high_card", "high_hand", "low_hand"];
const STAKES = ["ante", "small_blind", "big_blind", "bring_in", "small_bet", "big_bet"];
const DECISIONS = ["fold", "check", "call", "bet", "raise", "complete", "bring_in", "draw"];
const FIELDS = {
  ante: ["seat", "amount"], blind: ["seat", "amount"], bring_in: ["seat", "amount"], street: ["name"],
  deal: ["seat", "down", "up"], board: ["cards"], fold: ["seat"], check: ["seat"], call: ["seat", "amount"],
  bet: ["seat", "amount"], raise: ["seat", "amount"], complete: ["seat", "amount"], draw: ["seat", "cards"],
  reshuffle: [], return: ["seat", "amount"], show: ["seat", "cards"], muck: ["seat"],
  win: ["pot", "half", "seat", "amount", "hand"], gap: ["board", "hands", "wins"],
};

const street = (name, deal, board, draw, bet) => ({ name, deal, board, draw, bet });
const flop = (hole) => [street("preflop", hole, 0, false, "small"), street("flop", "", 3, false, "small"),
  street("turn", "", 1, false, "big"), street("river", "", 1, false, "big")];
const stud = () => [street("3rd street", "ddu", 0, false, "small"), street("4th street", "u", 0, false, "small"),
  street("5th street", "u", 0, false, "big"), street("6th street", "u", 0, false, "big"), street("7th street", "d", 0, false, "big")];
const triple = () => [street("before the draw", "ddddd", 0, false, "small"), street("first draw", "", 0, true, "small"),
  street("second draw", "", 0, true, "big"), street("third draw", "", 0, true, "big")];
const rules = (key, name, limit, forced, hands, opens, streets) =>
  ({ key, name, limit, cap: limit === "fixed" ? 4 : null, forced, hands, opens, streets });
const POSITION = ["position", "position"];
// The games of poker/games.py. A file always carries its rules; for these keys they must be exactly these.
export const GAMES = new Map([
  rules("td27", "2-7 Triple Draw", "fixed", "blinds", ["low27"], POSITION, triple()),
  rules("lhe", "Limit Hold'em", "fixed", "blinds", ["high"], POSITION, flop("dd")),
  rules("o8", "Omaha 8 or Better", "fixed", "blinds", ["omaha_high", "omaha_low8"], POSITION, flop("dddd")),
  rules("razz", "Razz", "fixed", "bring_in", ["low_a5"], ["high_card", "low_hand"], stud()),
  rules("stud", "Seven Card Stud", "fixed", "bring_in", ["high"], ["low_card", "high_hand"], stud()),
  rules("stud8", "Stud 8 or Better", "fixed", "bring_in", ["high", "low8"], ["low_card", "high_hand"], stud()),
  rules("nlhe", "No Limit Hold'em", "no", "blinds", ["high"], POSITION, flop("dd")),
  rules("plo", "Pot Limit Omaha", "pot", "blinds", ["omaha_high"], POSITION, flop("dddd")),
  rules("plo5", "5-Card Pot Limit Omaha", "pot", "blinds", ["omaha_high"], POSITION, flop("ddddd")),
  rules("plo6", "6-Card Pot Limit Omaha", "pot", "blinds", ["omaha_high"], POSITION, flop("dddddd")),
].map((g) => [g.key, g]));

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

function readGame(o) {
  fields(o, "game", ["key", "name", "limit", "cap", "forced", "hands", "opens", "streets"]);
  const g = {
    key: matches(o.key, "game.key", /^[a-z0-9_]{1,20}$/, "must be 1 to 20 of a-z, 0-9 and _"),
    name: text(o.name, "game.name", LIMITS.name),
    limit: oneOf(o.limit, "game.limit", LIMIT_TYPES),
    cap: o.cap === null ? null : int(o.cap, "game.cap", 1, 100),
    forced: oneOf(o.forced, "game.forced", FORCED),
    hands: list(o.hands, "game.hands", 1, 2).map((h) => oneOf(h, "game.hands", HANDS)),
    opens: list(o.opens, "game.opens", 2, 2).map((h) => oneOf(h, "game.opens", OPENS)),
    streets: list(o.streets, "game.streets", 1, 10).map((s, i) => {
      const path = `game.streets[${i}]`;
      fields(s, path, ["name", "deal", "board", "draw", "bet"]);
      return {
        name: text(s.name, `${path}.name`, LIMITS.name),
        deal: matches(s.deal, `${path}.deal`, /^(?=.{0,7}$)d*u*$/, "must be up to 7 letters, d for down, then u for up"),
        board: int(s.board, `${path}.board`, 0, 5), draw: bool(s.draw, `${path}.draw`),
        bet: oneOf(s.bet, `${path}.bet`, ["small", "big"]),
      };
    }),
  };
  if (g.cap !== null && g.limit !== "fixed") fail("game.cap: only a fixed game has a cap");
  const known = GAMES.get(g.key);
  if (known && JSON.stringify(known) !== JSON.stringify(g)) fail(`game: these are not the rules of ${g.key}; a variant needs its own key`);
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

function readWin(o, path) {
  return {
    pot: int(o.pot, `${path}pot`, 0, 9), half: o.half === null ? null : oneOf(o.half, `${path}half`, ["high", "low"]),
    seat: int(o.seat, `${path}seat`, 0, 9), amount: int(o.amount, `${path}amount`, 1, LIMITS.chips),
    hand: o.hand === null ? null : text(o.hand, `${path}hand`, LIMITS.name),
  };
}

function readAction(o) {
  if (o === null || typeof o !== "object" || Array.isArray(o)) fail("must be an object");
  const type = Object.hasOwn(o, "type") ? o.type : undefined;
  if (typeof type !== "string" || !Object.hasOwn(FIELDS, type)) fail("unknown type");
  if (type === "deal") fields(o, type, ["type", "seat"], ["down", "up"]);
  else fields(o, type, ["type", ...FIELDS[type]]);
  if (type === "win") return { type, ...readWin(o, "") };
  if (type === "gap") {
    return {
      type, board: cards(o.board, "board", 0, 5, false),
      hands: list(o.hands, "hands", 0, LIMITS.seats).map((h) => {
        fields(h, "hands", ["seat", "cards", "folded", "shown"]);
        return { seat: int(h.seat, "seat", 0, 9), cards: cards(h.cards, "cards", 0, 7, true),
          folded: bool(h.folded, "folded"), shown: bool(h.shown, "shown") };
      }),
      wins: list(o.wins, "wins", 0, 40).map((w) => readWin(fields(w, "wins", FIELDS.win), "")),
    };
  }
  const a = { type };
  for (const k of FIELDS[type]) {
    if (k === "seat") a.seat = int(o.seat, "seat", 0, 9);
    else if (k === "amount") a.amount = int(o.amount, "amount", 1, LIMITS.chips);
    else if (k === "name") a.name = text(o.name, "name", LIMITS.name);
    else if (k === "cards") a.cards = cards(o.cards, "cards", type === "draw" ? 0 : 1, 7, type === "draw");
    else if (Object.hasOwn(o, k)) a[k] = cards(o[k], k, 1, 7, k === "down");
  }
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
  fields(o, "hand", ["v", "game", "stakes", "button", "me", "seats", "complete", "actions", "results"], ["id", "at"]);
  if (o.v !== VERSION) fail(`hand: version ${VERSION} is the only one this reads`);
  const h = { v: VERSION };
  if (Object.hasOwn(o, "id")) h.id = matches(o.id, "id", /^[A-Za-z0-9_-]{1,40}$/, "must be 1 to 40 letters, digits, - or _");
  if (Object.hasOwn(o, "at")) h.at = int(o.at, "at", 0, 8640000000000000);
  h.game = readGame(o.game);
  h.stakes = readStakes(o.stakes, h.game);
  h.button = int(o.button, "button", 0, 9);
  h.me = o.me === null ? null : int(o.me, "me", 0, 9);
  h.seats = list(o.seats, "seats", 2, LIMITS.seats).map((s, i) => {
    const path = `seats[${i}]`;
    fields(s, path, ["seat", "name", "stack"]);
    return { seat: int(s.seat, `${path}.seat`, 0, 9), name: text(s.name, `${path}.name`, LIMITS.name),
      stack: int(s.stack, `${path}.stack`, 1, LIMITS.chips) };
  });
  const seats = h.seats.map((s) => s.seat);
  if (seats.some((s, i) => i && s <= seats[i - 1])) fail("seats: must be in rising order, each seat once");
  if (!seats.includes(h.button)) fail("button: nobody is in that seat");
  if (h.me !== null && !seats.includes(h.me)) fail("me: nobody is in that seat");
  h.complete = bool(o.complete, "complete");
  h.actions = list(o.actions, "actions", 1, LIMITS.actions).map((a, i) => numbered(i, () => readAction(a)));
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
const map = (players, f) => Object.fromEntries(players.map((p) => [p.seat, f(p)]));

class Table {
  constructor(hand) {
    this.hand = hand;
    this.players = hand.seats.map(({ seat, stack }) =>
      ({ seat, stack, bet: 0, put: 0, won: 0, folded: false, mucked: false, shown: false, cards: [], drew: [] }));
    const right = this.players.filter((p) => p.seat <= hand.button);
    this.ring = [...this.players.filter((p) => p.seat > hand.button), ...right]; // left of the button first
    this.street = -1;
    this.board = [];
    this.out = new Set(); // known cards that are not in the deck
    this.toDraw = [];
    this.toDeal = []; // [seat, "ddu"]
    this.toBoard = 0;
    this.pots = null; // set by the first win
    this.showdown = false;
    this.closed = false; // an uncalled bet went back: no more betting on this street
    this.done = false;
  }

  get rules() { return this.hand.game.streets[this.street]; }
  get live() { return this.players.filter((p) => !p.folded && !p.mucked); }
  get last() { return this.street === this.hand.game.streets.length - 1; }

  player(seat) { return this.players.find((p) => p.seat === seat) || fail(`nobody is in seat ${seat}`); }

  /** The part of the biggest bet nobody matched. */
  excess() {
    const [top, second] = [...this.players].sort((a, b) => b.put - a.put);
    return top.put > second.put ? { seat: top.seat, amount: top.put - second.put } : null;
  }

  /** Main and side pots from what each player put in, folded money included. A mucked hand still separates pots but wins none. */
  layers(paid) {
    const pots = [], seats = this.players.filter((p) => !p.folded);
    let last = 0;
    for (const level of [...new Set(this.players.map(paid))].sort((a, b) => a - b)) {
      if (!level) continue;
      const amount = sum(this.players.map((p) => Math.min(paid(p), level) - Math.min(paid(p), last)));
      const able = seats.filter((p) => paid(p) >= level).map((p) => p.seat);
      const top = pots[pots.length - 1];
      last = level;
      if (top && (!able.length || String(able) === String(top.seats))) top.amount += amount;
      else pots.push({ amount, seats: able });
    }
    for (const pot of pots) pot.seats = pot.seats.filter((seat) => !this.player(seat).mucked);
    return pots;
  }

  /** Chips the player must add to call, as the engine counts it. */
  price(p) {
    const { forced } = this.hand.game, { big_blind, bring_in } = this.hand.stakes;
    const floor = this.street ? 0 : forced === "blinds" ? big_blind : bring_in; // a short blind still costs the others a full one
    const others = this.live.filter((q) => q !== p);
    const highest = Math.max(...this.players.map((q) => q.bet));
    const amount = Math.min(p.stack, Math.max(highest, floor) - p.bet);
    if (others.some((q) => q.stack)) return amount;
    return Math.min(amount, Math.max(0, Math.max(...others.map((q) => q.bet)) - p.bet));
  }

  pay(p, amount, blind = true) {
    if (amount > p.stack) fail(`seat ${p.seat} has only ${p.stack}`);
    p.stack -= amount;
    p.put += amount;
    if (blind) p.bet += amount;
  }

  take(card) {
    if (card === "??") return null;
    if (this.out.has(card)) fail(`${card} is already out`);
    this.out.add(card);
    return card;
  }

  dealt() {
    if (this.toDraw.length) fail(`seat ${this.toDraw[0]} must draw first`);
    if (this.toDeal.length) fail(`seat ${this.toDeal[0][0]} must be dealt cards first`);
    if (this.toBoard) fail("the board cards must be dealt first");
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
    if (live.length < 2) return;
    const level = [...this.players].sort((a, b) => b.put - a.put)[back ? 1 : 0].put;
    for (const p of live) if (p.stack && p.put < level) fail(`the betting is not over: seat ${p.seat} still has to act`);
  }

  /** Turn cards of this player face up, or name cards nobody knew. */
  reveal(p, shown) {
    const left = [...shown];
    for (const c of p.cards) {
      const i = c.card === null ? -1 : left.indexOf(c.card);
      if (i >= 0) {
        left.splice(i, 1);
        c.up = true;
      }
    }
    for (const card of left) {
      const slot = p.cards.find((c) => c.card === null) || fail(`seat ${p.seat} does not hold ${card}`);
      slot.card = this.take(card);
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
    this.pay(p, a.amount, blind);
  }

  on_street(a) {
    const next = this.hand.game.streets[this.street + 1] || fail("there are no more streets");
    if (this.pots) fail("the pot has been won");
    if (a.name !== next.name) fail(`the next street is ${next.name}`);
    if (this.street >= 0) this.settle();
    if (this.live.length < 2) fail("only one player is left");
    this.street++;
    this.closed = false;
    const seats = this.ring.filter((p) => !p.folded).map((p) => p.seat);
    this.toDeal = next.deal ? seats.map((s) => [s, next.deal]) : [];
    this.toDraw = next.draw ? seats : [];
    this.toBoard = next.board;
  }

  on_deal(a, p) {
    if (this.toDraw.length) fail(`seat ${this.toDraw[0]} must draw first`);
    if (!this.toDeal.length) fail("no cards are due");
    const [seat, due] = this.toDeal[0], { down = [], up = [] } = a;
    if (seat !== a.seat) fail(`seat ${seat} is dealt next`);
    if ("d".repeat(down.length) + "u".repeat(up.length) !== due) {
      fail(`seat ${seat} is due ${due.split("u")[0].length} down and ${due.split("d").pop().length} up`);
    }
    for (const c of down) p.cards.push({ card: this.take(c), up: false });
    for (const c of up) p.cards.push({ card: this.take(c), up: true });
    this.toDeal.shift();
  }

  on_board(a) {
    if (this.toDraw.length || this.toDeal.length) this.dealt();
    if (!this.toBoard || a.cards.length !== this.toBoard) fail(this.toBoard ? `${this.toBoard} board cards are due` : "no board cards are due");
    for (const c of a.cards) this.board.push(this.take(c));
    this.toBoard = 0;
  }

  on_reshuffle() {
    if (!this.toDeal.length && !this.toBoard) fail("nothing is being dealt");
    const held = this.live.flatMap((p) => p.cards.map((c) => c.card)).filter((c) => c !== null);
    this.out = new Set([...held, ...this.board]);
  }

  decide(a, p) {
    if (this.street < 0) fail("the first street has not started");
    if (this.pots || this.showdown || this.closed) fail("the betting is over");
    if (p.folded) fail(`seat ${p.seat} has folded`);
    if (a.type === "draw") {
      if (this.toDraw[0] !== p.seat) fail(this.toDraw.length ? `seat ${this.toDraw[0]} must draw first` : "there is no draw now");
      for (const card of a.cards) {
        const i = p.cards.findIndex((c) => c.card === (card === "??" ? null : card));
        if (i < 0) fail(card === "??" ? `seat ${p.seat} has no unknown card to discard` : `seat ${p.seat} does not hold ${card}`);
        p.cards.splice(i, 1);
      }
      p.drew.push(a.cards.length);
      if (a.cards.length) this.toDeal.push([p.seat, "d".repeat(a.cards.length)]);
      this.toDraw.shift();
      return;
    }
    this.dealt();
    if (this.live.length < 2) fail("only one player is left");
    if (!p.stack) fail(`seat ${p.seat} is all in`);
    const price = this.price(p), highest = Math.max(...this.players.map((q) => q.bet));
    if (a.type === "fold") p.folded = true;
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

  on_return(a, p) {
    if (this.street < 0 || this.pots) fail("there is no uncalled bet");
    this.dealt();
    this.finished();
    const back = this.excess() || fail("there is no uncalled bet");
    if (back.seat !== a.seat || back.amount !== a.amount) fail(`the uncalled bet is ${back.amount} from seat ${back.seat}`);
    p.stack += a.amount;
    p.put -= a.amount;
    p.bet = Math.max(0, p.bet - a.amount);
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
    this.reveal(p, a.cards);
    if (p.cards.some((c) => !c.up)) fail(`seat ${p.seat} must show all ${p.cards.length} cards`);
    p.shown = true;
  }

  on_muck(a, p) {
    this.face(p);
    if (this.live.length < 2) fail("the last hand cannot be mucked");
    p.mucked = true;
  }

  face(p) {
    if (this.pots) fail("the pot has been won");
    this.settle();
    if (p.folded || p.mucked) fail(`seat ${p.seat} is out of the hand`);
    if (p.shown) fail(`seat ${p.seat} has already shown`);
    if (this.live.length < 2 && !this.showdown) fail("only one player is left, there is no showdown");
    if (!this.last && this.live.filter((q) => q.stack).length > 1) fail("it is too early to show");
    this.showdown = true;
  }

  on_win(a, p) {
    if (!this.pots) {
      this.settle();
      if (this.live.length > 1 || this.showdown) {
        if (!this.last) fail("there are streets to come");
        const wait = this.live.find((q) => !q.shown);
        if (wait) fail(`seat ${wait.seat} must show or muck first`);
      }
      this.pots = this.layers((q) => q.put);
    }
    const pot = this.pots[a.pot] || fail(`there is no pot ${a.pot}`);
    if (!pot.seats.includes(a.seat)) fail(`seat ${a.seat} cannot win pot ${a.pot}`);
    if (a.amount > pot.amount) fail(`only ${pot.amount} is left in pot ${a.pot}`);
    if (a.half && this.hand.game.hands.length < 2) fail("this game has no high and low half");
    if (a.hand !== null && !p.shown) fail("only a shown hand has a name");
    pot.amount -= a.amount;
    p.stack += a.amount;
    p.won += a.amount;
  }

  on_gap(a) {
    if (this.hand.complete) fail("gap belongs in an incomplete hand only");
    if (String(a.board.slice(0, this.board.length)) !== String(this.board)) fail("the board does not continue the one before");
    this.board = [...a.board];
    for (const h of a.hands) {
      const p = this.player(h.seat);
      p.cards = h.cards.map((c) => ({ card: c === "??" ? null : c, up: h.shown && c !== "??" }));
      p.folded = h.folded;
      p.shown = h.shown;
    }
    const known = [...this.board, ...this.players.flatMap((p) => p.cards.map((c) => c.card))].filter((c) => c !== null);
    if (new Set(known).size !== known.length) fail("a card appears twice");
    for (const w of a.wins) this.player(w.seat).won += w.amount;
    for (const [i, r] of this.hand.results.entries()) {
      const p = this.players[i];
      p.bet = 0;
      if (r.stack === null) continue;
      p.stack = r.stack;
      p.put = Math.max(0, this.hand.seats[i].stack + p.won - r.stack);
    }
    this.pots = [];
    this.done = true;
  }

  /** After the last action. */
  finish() {
    const { complete, results, seats } = this.hand;
    if (!complete) {
      if (!this.done) fail("an incomplete hand must end with a gap");
      if (results.every((r) => r.stack !== null) && sum(results.map((r) => r.stack)) !== sum(seats.map((s) => s.stack))) {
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

  state(a, n, next) {
    const { players } = this;
    const actor = next && DECISIONS.includes(next.type) ? players.find((p) => p.seat === next.seat) : null;
    let call = null;
    if (actor && next.type === "bring_in") call = Math.min(actor.stack, this.hand.stakes.bring_in);
    else if (actor && next.type !== "draw") call = this.price(actor);
    const amount = a.amount ?? null, seat = a.seat ?? null;
    return {
      n, type: a.type, seat, amount, all_in: ["ante", "blind"].includes(a.type) || DECISIONS.includes(a.type)
        ? amount !== null && !this.player(seat).stack : false,
      street: this.street < 0 ? null : this.rules.name, board: [...this.board],
      pot: this.done ? 0 : sum(players.map((p) => p.put - p.won)),
      pots: this.pots ? this.pots.filter((p) => p.amount).map((p) => ({ amount: p.amount, seats: [...p.seats] }))
        : this.layers((p) => p.put - p.bet),
      bets: map(players, (p) => p.bet), stacks: map(players, (p) => p.stack), put: map(players, (p) => p.put),
      won: map(players, (p) => p.won), cards: map(players, (p) => p.cards.map((c) => ({ card: c.card, up: c.up }))),
      drew: map(players, (p) => [...p.drew]), folded: players.filter((p) => p.folded).map((p) => p.seat),
      mucked: players.filter((p) => p.mucked).map((p) => p.seat), revealed: players.filter((p) => p.shown).map((p) => p.seat),
      to_act: actor ? actor.seat : null, to_call: call, done: this.done,
    };
  }
}

function replay(hand) {
  const table = new Table(hand), states = [];
  for (const [i, a] of hand.actions.entries()) {
    numbered(i, () => table.apply(a));
    if (i === hand.actions.length - 1) {
      numbered(i, () => table.finish());
      table.done = true;
    }
    states.push(table.state(a, i + 1, hand.actions[i + 1]));
  }
  return states;
}

// ---- interface

/** One state per action. Throws HandError when the hand is broken. */
export const steps = (hand) => replay(read(hand));

/** null when the hand is sound, otherwise {message, action}. */
export function verify(hand) {
  try {
    steps(hand);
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
      if (data.v !== VERSION) fail(`file: version ${VERSION} is the only one this reads`);
      all = list(data.hands, "hands", 1, LIMITS.hands);
    }
  } catch (e) {
    return file(problem(e).message);
  }
  const hands = [], errors = [];
  for (const [i, o] of all.entries()) {
    try {
      const hand = read(o);
      replay(hand);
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
    if (a.type === "draw") return { ...a, cards: a.cards.map(() => "??") };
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
    replay(hand);
    return write(hand);
  };
  if (!Array.isArray(hands)) return `${clean(hands)}\n`;
  list(hands, "hands", 1, LIMITS.hands);
  return `{"v":${VERSION},"hands":[\n${hands.map(clean).join(",\n")}\n]}\n`;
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
  const game = GAMES.get(rec.game) || fail("game: unknown game");
  const complete = rec.complete !== false, me = rec.me ?? null;
  const people = [...rec.players].sort((a, b) => a.seat - b.seat);
  const hand = { v: VERSION };
  if (rec.id !== undefined && rec.id !== null) hand.id = rec.id;
  if (rec.at !== undefined && rec.at !== null) hand.at = rec.at;
  Object.assign(hand, {
    game, stakes: stakesFor(game, rec.stakes), button: rec.button, me,
    seats: people.map((p) => ({ seat: p.seat, name: p.name, stack: p.stack_start ?? p.start })), complete, actions: [],
    results: people.map((p) => ({ seat: p.seat, stack: 0 })),
  });
  const board = faces(rec.board), log = rec.log || [], draws = game.streets.some((s) => s.draw);
  const last = (seat) => {
    const p = people.find((q) => q.seat === seat) || fail(`nobody is in seat ${seat}`);
    return Array.isArray(p.held) && p.held.length ? faces(p.held[p.held.length - 1]) : faces(p.cards);
  };
  // Shape first, with a stand-in action, so that Table only ever sees clean values.
  read({ ...hand, complete: true, actions: [{ type: "reshuffle" }] });
  const table = new Table(hand);
  const add = (a) => numbered(hand.actions.length, () => {
    const action = readAction(a);
    table.apply(action);
    hand.actions.push(action);
  });
  const back = () => {
    const extra = table.street >= 0 && !table.pots && table.excess();
    if (extra) add({ type: "return", ...extra });
  };
  /** What this player held on a street of a draw game, if the record says so. */
  const held = (seat, i) => {
    const p = people.find((q) => q.seat === seat);
    return seat === me && Array.isArray(p.held) && p.held[i] ? faces(p.held[i]) : null;
  };
  const deal = () => {
    while (!table.toDraw.length && table.toDeal.length) {
      const [seat, due] = table.toDeal[0], from = table.player(seat).cards.length, a = { type: "deal", seat };
      let known = draws ? held(seat, table.street) : last(seat);
      if (known && draws && table.street) known = [...Array(from).fill("??"), ...known.slice(from)]; // new cards come last
      const got = [...due].map((kind, i) => (known && (kind === "u" || seat === me) ? known[from + i] ?? "??" : "??"));
      const down = got.filter((_, i) => due[i] === "d"), up = got.filter((_, i) => due[i] === "u");
      if (down.length) a.down = down;
      if (up.length) a.up = up;
      add(a);
    }
    if (table.toBoard && !table.toDraw.length && !table.toDeal.length) {
      const from = table.board.length;
      add({ type: "board", cards: board.slice(from, from + table.toBoard) });
    }
  };

  for (const e of log) {
    if (e.type === "win") continue; // the wins say more
    if (e.type === "street") {
      back();
      add({ type: "street", name: e.name });
      if (log[log.indexOf(e) + 1]?.type !== "reshuffle") deal();
    } else if (e.type === "draw") {
      const before = held(e.seat, table.street - 1), after = held(e.seat, table.street);
      const thrown = before && after ? before.filter((c) => c === "??" || !after.includes(c)) : [];
      add({ type: "draw", seat: e.seat, cards: thrown.length === e.count ? thrown : Array(e.count).fill("??") });
      if (log[log.indexOf(e) + 1]?.type !== "reshuffle") deal();
    } else if (e.type === "reshuffle") {
      add({ type: "reshuffle" });
      deal();
    } else if (e.type === "show") {
      back();
      add({ type: "show", seat: e.seat, cards: last(e.seat) });
    } else if (e.type === "muck") {
      back();
      add({ type: "muck", seat: e.seat });
    } else if (e.type === "fold" || e.type === "check") add({ type: e.type, seat: e.seat });
    else add({ type: e.type, seat: e.seat, amount: e.amount });
  }
  const wins = (rec.wins || []).map(({ pot, half, seat, amount, hand: name }) => ({ pot, half, seat, amount, hand: name }));
  const extra = Object.entries(rec.shown ?? rec.extra ?? {}).map(([seat, xs]) => [Number(seat), faces(xs).filter((c) => c !== "??")])
    .filter(([, xs]) => xs.length).sort((a, b) => a[0] - b[0]);

  if (complete) {
    back();
    for (const w of wins) add({ type: "win", ...w });
    for (const [seat, xs] of extra) {
      if (!xs.every((x) => table.player(seat).cards.some((c) => c.card === x && c.up))) add({ type: "show", seat, cards: xs });
    }
    hand.results = table.players.map((p) => ({ seat: p.seat, stack: p.stack }));
  } else {
    hand.results = people.map((p) => ({ seat: p.seat, stack: p.end ?? null }));
    const known = hand.results.every((r) => r.stack !== null);
    if (known && sum(hand.results.map((r) => r.stack)) !== sum(hand.seats.map((s) => s.stack))) {
      for (const r of hand.results) r.stack = null; // better unknown than wrong
    }
    const shown = new Map(extra);
    add({
      type: "gap", board: board.length > table.board.length ? board : table.board, wins,
      hands: people.map((p) => ({ seat: p.seat, cards: last(p.seat).length ? last(p.seat) : shown.get(p.seat) || [],
        folded: Boolean(p.folded), shown: Boolean(p.shown) || (!last(p.seat).length && shown.has(p.seat)) })),
    });
  }
  const clean = read(hand);
  replay(clean);
  return clean;
}
