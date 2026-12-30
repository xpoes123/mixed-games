// Every game is a recipe: cards, board, a draw, passing, an auction, a limit, and the parts its pot is split between. This file is the one place that says what there is
// and what goes together, for the page and for poker/recipes.py, which reads the block between the two marks as JSON. docs/MIX.md says why. A test asks both sides
// about every recipe, those that do not go too.
export const MIX = /* data */ {
  "cards": {
    "holdem": {"key": "h2", "count": 2, "name": "Hold'em", "limit": "no", "parts": ["holdem"]},
    "pineapple": {"key": "h3", "count": 3, "name": "Pineapple", "limit": "no", "parts": ["holdem"], "discard": 1},
    "irish": {"key": "h4", "count": 4, "name": "Irish", "limit": "pot", "parts": ["holdem"], "discard": 2},
    "omaha4": {"key": "o4", "count": 4, "name": "Omaha", "limit": "pot", "parts": ["omaha"]},
    "omaha5": {"key": "o5", "count": 5, "name": "5-card Omaha", "limit": "pot", "parts": ["omaha"]},
    "omaha6": {"key": "o6", "count": 6, "name": "6-card Omaha", "limit": "pot", "parts": ["omaha"]},
    "sohe4": {"key": "s4", "count": 6, "name": "SOHE", "limit": "pot", "parts": ["omaha", "holdem"], "cut": 2},
    "sohe5": {"key": "s5", "count": 7, "name": "7-card SOHE", "limit": "pot", "parts": ["omaha", "holdem"], "cut": 2}
  },
  "board": {
    "row": {"key": "", "name": "Normal", "deals": [3, 1, 1], "boards": 1, "double": true},
    "two": {"key": "2x", "name": "Two boards", "deals": [3, 1, 1], "boards": 2},
    "nine": {"key": "9", "name": "Square of nine", "deals": [4, 4, 1], "side": 3, "boards": 1, "double": true},
    "nines": {"key": "9x2", "name": "Two squares", "deals": [4, 4, 1], "side": 3, "boards": 2},
    "sixteen": {"key": "16", "name": "Square of sixteen", "deals": [4, 8, 4], "side": 4, "boards": 1},
    "dice": {"key": "dice", "name": "Dice", "deals": [5, 0, 0], "dice": 2, "boards": 1, "double": true}
  },
  "steps": {
    "draw": {"key": "draw", "name": "Draw"},
    "pass": {"key": "pass", "name": "Pass 3-2-1"},
    "auction": {"key": "bid", "name": "Auction"},
    "team": {"key": "team", "name": "Teams of two"}
  },
  "parts": {
    "omaha": {"key": "", "name": "Omaha", "half": "omaha"},
    "holdem": {"key": "", "name": "Hold'em", "half": "holdem"},
    "low": {"key": "low", "name": "Low, eight or better", "half": "low"},
    "five": {"key": "five", "name": "Five in hand", "half": "draw"},
    "bacc": {"key": "bacc", "name": "Baccarat", "half": "bacc"},
    "jack": {"key": "jack", "name": "Blackjack", "half": "blackjack"},
    "most": {"key": "most", "name": "Most points", "half": "points"},
    "fewest": {"key": "few", "name": "Fewest points", "half": "few"}
  },
  "limit": {"no": {"key": "nl", "name": "No limit"}, "pot": {"key": "pl", "name": "Pot limit"}},
  "most_parts": 5,
  "deck": 52,
  "seats": 6,
  "teams": [4, 6],
  "never": [
    {"if": {"parts": ["low"], "cards": ["holdem", "pineapple", "irish", "sohe4", "sohe5"]}, "why": "The low is made with two Omaha cards."},
    {"if": {"parts": ["low"], "and": ["draw", "pass", "auction", "team"]}, "why": "The low goes with plain Omaha only."},
    {"if": {"parts": ["low"], "board": ["nine", "nines", "sixteen", "dice"]}, "why": "The low needs a normal board."},
    {"if": {"parts": ["low"], "with": ["five", "bacc", "jack", "most", "fewest"]}, "why": "High and low are two halves, there is no third part."},
    {"if": {"cards": ["holdem", "pineapple", "irish"], "parts": ["five", "bacc", "jack", "most", "fewest"]}, "why": "Hold'em has too few cards for more parts."},
    {"if": {"cards": ["holdem", "pineapple", "irish"], "parts": ["omaha"]}, "why": "That part needs Omaha cards."},
    {"if": {"cards": ["omaha4", "omaha5", "omaha6"], "parts": ["holdem"]}, "why": "That part needs Hold'em or SOHE cards."},
    {"if": {"cards": ["omaha4", "sohe4"], "parts": ["five"]}, "why": "The best five in hand needs five cards for Omaha."},
    {"if": {"cards": ["omaha4", "sohe4"], "parts": ["bacc", "jack"]}, "why": "Omaha must leave three cards. Of four it leaves two."},
    {"if": {"cards": ["omaha6"], "parts": ["bacc", "jack"]}, "why": "Omaha must leave three cards. Of six it leaves four."},
    {"if": {"steps": ["draw"], "cards": ["pineapple", "irish"]}, "why": "You throw cards away at that point already."},
    {"if": {"steps": ["pass"], "cards": ["holdem", "pineapple", "irish", "omaha4"]}, "why": "Passing three cards needs at least five."},
    {"if": {"steps": ["pass"], "cards": ["sohe4", "sohe5"]}, "why": "In SOHE your cards have been split by then."},
    {"if": {"steps": ["draw"], "and": ["pass"]}, "why": "A draw or passing, not both: they come at the same point."},
    {"if": {"steps": ["team"], "cards": ["holdem", "pineapple", "irish", "omaha5", "omaha6", "sohe4", "sohe5"]}, "why": "A team has four cards, two each."},
    {"if": {"steps": ["team"], "and": ["draw", "pass", "auction"]}, "why": "A team only bets."},
    {"if": {"steps": ["team"], "board": ["two", "nine", "nines", "sixteen", "dice"]}, "why": "Teams play on one normal board."},
    {"if": {"steps": ["team"], "parts": ["most", "fewest"]}, "why": "A team plays for one hand."}
  ],
  "named": {
    "nlhe": "h2", "pineapple": "h3", "plo": "o4", "plo5": "o5", "plo6": "o6", "teamplo": "o4-team", "plo8": "o4-low", "bigo": "o5-low", "irish": "h4", "sohe": "s4",
    "sobacc": "s5-bacc", "sojack": "s5-jack", "sodraw": "s5-draw-five", "sodrawbacc": "s5-draw-five-bacc",
    "auction": "h2-bid", "auctionplo": "o4-bid", "auctionbacc": "o5-draw-bid-five-bacc", "crayfish": "o4-dice", "tictac": "o4-9", "tesseract": "o4-16",
    "drawmaha": "o5-draw-five", "drawmaha49": "o5-draw-most", "omahabac": "o5-bacc", "omahajack": "o5-jack",
    "drawmabacc": "o5-draw-five-bacc", "drawmajack": "o5-draw-five-jack", "tictacbacc": "o5-9-draw-five-bacc", "pass49": "o5-pass-most-few"
  },
  "names": {
    "nlhe": "No Limit Hold'em", "pineapple": "Crazy Pineapple", "plo": "Pot Limit Omaha", "plo5": "5-Card Pot Limit Omaha",
    "plo6": "6-Card Pot Limit Omaha", "teamplo": "Team Pot Limit Omaha", "plo8": "Omaha Hi-Lo", "bigo": "Big O", "irish": "Irish", "sohe": "Simultaneous Omaha Hold'em", "sobacc": "SOHE Omahabac", "sojack": "SOHE Omahajack",
    "sodraw": "SOHE Drawmaha", "sodrawbacc": "SOHE Drawmabacc", "auction": "Auction Hold'em", "auctionplo": "Auction Omaha", "auctionbacc": "Auction Drawmabacc",
    "crayfish": "Crayfish", "tictac": "Tic Tac Tomaha", "tesseract": "Tic Tac Tesseract", "drawmaha": "Drawmaha",
    "drawmaha49": "Drawmaha 49", "omahabac": "Omahabac", "omahajack": "Omahajack", "drawmabacc": "Drawmabacc",
    "drawmajack": "Drawmajack", "tictacbacc": "Tic Tac Drawmabacc", "pass49": "Omaha 49 Pass"
  },
  "was_own": {"o5-draw-bid-five-bacc": "auctionbacc", "o4-low": "plo8"}
} /* end */;

const { cards: CARDS, board: BOARDS, steps: STEPS, parts: PARTS, limit: LIMIT } = MIX, idOf = (table, key) => Object.keys(table).find((id) => key && table[id].key === key);

/** {cards, board, steps, parts, limit} with everything in its order, and without what is not known. What is left out is the usual: the parts of the cards are always in. */
export function recipe({ cards, board = "row", steps = [], parts = [], limit = CARDS[cards].limit }) {
  return { cards, board, steps: Object.keys(STEPS).filter((s) => steps.includes(s)), parts: Object.keys(PARTS).filter((p) => CARDS[cards].parts.includes(p) || parts.includes(p)), limit };
}
const mix = (r) => [CARDS[r.cards].key, BOARDS[r.board].key, ...r.steps.map((s) => STEPS[s].key), ...r.parts.map((p) => PARTS[p].key), r.limit === CARDS[r.cards].limit ? "" : LIMIT[r.limit].key].filter(Boolean).join("-");
const NAMED = new Map(Object.entries(MIX.named).map(([name, key]) => [key, name]));
/** Its one key: that of a game with a name if it is one, else its parts, like "o5-9-draw-five". */
export const keyOf = (r) => NAMED.get(mix(r)) || mix(r);
/** The name of today of a game that people put together before it had one: its old key is still in this browser's storage and in hand files. */
export const nowNamed = (key) => (Object.hasOwn(MIX.was_own, key) ? MIX.was_own[key] : key);
/** The recipe of a key, null if it is none or its parts do not go together. A named game's parts are not a key: there is one key for each recipe. */
export function recipeOf(key) {
  if (typeof key !== "string" || key.length > 40) return null;
  const named = Object.hasOwn(MIX.named, key), [first, ...rest] = (named ? MIX.named[key] : key).split("-"), cards = idOf(CARDS, first);
  if (!cards) return null;
  const all = (table) => rest.map((x) => idOf(table, x)).filter(Boolean), r = recipe({ cards, board: all(BOARDS)[0], steps: all(STEPS), parts: all(PARTS), limit: all(LIMIT)[0] });
  return keyOf(r) === key && !against(r) ? r : null;
}

/** Two partners hold the cards of one hand between them. */
export const isTeam = (r) => r.steps.includes("team");
export const cardsOf = (r) => Math.floor(CARDS[r.cards].count / (isTeam(r) ? 2 : 1));
/** Cards of one whole board. */
export const boardOf = (r) => BOARDS[r.board].deals.reduce((a, b) => a + b, 0);
/** How many players the deck is enough for, as in poker/recipes.py. `boards`: how many are dealt from the start, if it is not what the recipe says. */
export function seats(r, boards = BOARDS[r.board].boards) {
  if (isTeam(r)) return MIX.seats;
  const count = cardsOf(r), drawn = count - (CARDS[r.cards].cut || 0), left = MIX.deck - r.steps.includes("auction");
  const n = Math.floor((left - boards * boardOf(r)) / count);
  return r.steps.includes("draw") ? Math.min(n, Math.floor((left - boards * BOARDS[r.board].deals[0] - drawn) / count)) : n;
}
/** Can the deck run out with so many players, so that discards are shuffled back in? */
export const mayReshuffle = (r, players, boards = BOARDS[r.board].boards) => r.steps.includes("draw") && players * (2 * cardsOf(r) - (CARDS[r.cards].cut || 0)) + boards * boardOf(r) + r.steps.includes("auction") > MIX.deck;
/** Can it also be dealt with two boards, when somebody asks for that before the hand? */
export const doubles = (r) => !!BOARDS[r.board].double && !isTeam(r) && seats(r, 2) >= MIX.seats;
/** Why these parts do not go together, or not with so many players, in one short sentence. Null when they do. Without players: with any number. */
export function against(r, players = null) {
  const has = { cards: [r.cards], board: [r.board], steps: r.steps, and: r.steps, parts: r.parts, with: r.parts };
  const rule = MIX.never.find((x) => Object.entries(x.if).every(([k, any]) => any.some((y) => has[k].includes(y))));
  if (rule) return rule.why;
  if (r.parts.length > MIX.most_parts) return `At most ${MIX.most_parts} parts.`;
  if (isTeam(r) && players !== null && !MIX.teams.includes(players)) return "Teams of two: this needs 4 or 6 players.";
  return (players ?? 2) > seats(r) ? `One deck is enough for ${seats(r)} players.` : null;
}

const sum = (L) => L.reduce((a, b) => a + b, 0), facts = new Map();
/** The parts as in wins[].half. With a low the best Omaha hand is the high one. */
const halvesOf = (r) => r.parts.map((p) => (p === "omaha" && r.parts.includes("low") ? "high" : PARTS[p].half));
/** What the page needs to know of a game, by its key: that of a game with a name, of any recipe, or one in a hand file, with _flip, _flip2, _double or _pot behind it. Null for any other.
 *  split: the equal parts of the pot, as in wins[].half, null when there is one. cut: how many cards everybody picks for Hold'em. side: cards to a side of the square, 0 for a row. full: cards of a whole board. */
export function gameOf(key) {
  if (typeof key !== "string") return null;
  key = nowNamed(key.replace(/(_flip2?|_double|_pot)+$/, ""));
  if (!facts.has(key)) {
    const r = recipeOf(key), b = r && BOARDS[r.board], has = (x) => r.steps.includes(x);
    if (facts.size > 500) facts.clear();
    facts.set(key, r && Object.freeze({ key, recipe: r, own: !Object.hasOwn(MIX.names, key), split: r.parts.length > 1 ? halvesOf(r) : null, omaha: r.parts.includes("omaha"),
      cards: cardsOf(r), cut: CARDS[r.cards].cut || 0, side: b.side || 0, full: sum(b.deals), two: b.boards === 2, double: doubles(r), dice: b.dice || 0,
      draw: has("draw"), pass: has("pass"), auction: has("auction"), team: has("team"), discard: CARDS[r.cards].discard || 0 }));
  }
  return facts.get(key);
}
/** Is a game fair in a flip, where nobody decides anything? As Game.flips in poker/games.py: else a flip without a game of its own is PLO. */
export const flippable = (key) => { const g = gameOf(key); return !!g && !(g.team || g.cut || g.auction || g.draw || g.pass); };
/** How far to the left everybody's cards go with `players` still in, in a hand dealt to pass them `places` seats over: the same as seats_over in poker/games.py. */
export const seatsOver = (places = 1, players = 2) => (places - 1) % (players - 1) + 1;
/** Who gets the cards of `seat`. seats: those still in, in rising order. */
export const passesTo = (seat, seats, places) => seats[(seats.indexOf(seat) + seatsOver(places, seats.length)) % seats.length];
/** Whose cards `seat` gets: the same the other way round. */
export const passesFrom = (seat, seats, places) => seats.find((s) => passesTo(s, seats, places) === seat);
const FAR = ["", "", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
/** What everybody does with n cards, in a sentence. */
export const passWords = (n, places, players) => { const far = seatsOver(places, players); return `Everybody passes ${n === 1 ? "a card" : `${n} cards`} ${far === 1 ? "to the next player" : `${FAR[far]} seats over`}`; };
/** The equal parts of a split pot, named as in wins[].half. Null in a game without. */
export const splitOf = (key) => gameOf(key)?.split || null;

const STREETS = { 0: ["flop", "turn", "river"], 3: ["corners", "edges", "centre"], 4: ["corners", "sides", "middle"] }, PASSES = ["first pass", "second pass", "third pass"];
/** The rules as a hand file has them (docs/HANDS.md), the same as poker/recipes.py makes: hands, streets, and `lots` and `boards` when there are any. */
export function rulesOf(r) {
  const { side = 0, deals, boards } = BOARDS[r.board], count = cardsOf(r), { cut } = CARDS[r.cards], line = { 0: "", 3: "line", 4: "line4" }[side], rest = cut ? "_rest" : "";
  const left = (what) => (line ? `${line}_${what}${rest}` : what + (rest || "_left"));
  const hand = { omaha: line ? line + (rest || "_high") : r.cards === "sohe4" ? "omaha_four" : `omaha${rest || "_high"}`, holdem: cut ? `holdem_two${line && `_${line}`}` : line ? `${line}_high` : "high", five: `own${rest || "_high"}`,
    bacc: left("bacc"), jack: left("blackjack"), low: "omaha_low8", most: cut ? "points_rest" : "own_points", fewest: cut ? "few_rest" : "own_few" };
  const quiet = (name, draw) => ({ name, deal: "", board: 0, draw, bet: "none" }), streets = [{ name: "preflop", deal: "d".repeat(count), board: 0, draw: false, bet: "small" }, ...(cut ? [quiet("split", "split")] : [])];
  deals.forEach((n, i) => {
    if (i === 1 && CARDS[r.cards].discard) streets.push(quiet("discard", "discard"));
    if (i === 1 && r.steps.includes("draw")) streets.push(quiet("draw", true));
    if (r.steps.includes("pass")) streets.push(quiet(PASSES[i], `pass${3 - i}`));
    streets.push({ name: STREETS[side][i], deal: "", board: n, draw: n ? false : "die", bet: i ? "big" : "small" });
  });
  return { limit: r.limit, hands: r.parts.map((p) => hand[p]), streets, ...(r.steps.includes("auction") ? { lots: 1 } : {}), ...(boards > 1 ? { boards } : {}), ...(isTeam(r) ? { team: 2 } : {}) };
}
/** What a recipe is called that nobody has given a name. */
export function titleOf(r) {
  const c = CARDS[r.cards], more = [...(r.board === "row" ? [] : [BOARDS[r.board].name]), ...r.steps.map((s) => STEPS[s].name), ...r.parts.filter((p) => !c.parts.includes(p)).map((p) => PARTS[p].name), ...(r.limit === c.limit ? [] : [LIMIT[r.limit].name])];
  return [c.name, ...more.map((x) => x[0].toLowerCase() + x.slice(1))].join(", ");
}
