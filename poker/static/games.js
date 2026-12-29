// The one place that says what a game looks like: its cards, what happens to them, the board, what the pot is split for, one sentence and a worked example.
// The tiles, the strip under them, the list of games and the page with the rules are all drawn from it. Names are in panel.js, families in families.js.
// A new game is one more entry in WORDS. tests/test_menu_facts.py compares it with poker/games.py and works out its example with poker/hands.py: without an entry it fails.
//
// WORDS: kin, the sentence, two lines on a phone at most, and ex. The rest comes from the recipe in recipes.js, for a game that somebody put together too:
// hand: the cards you hold in the end.  steps: the hand from left to right, see STEPS: `one` is what you get before an auction.  board: row, sq3 or sq4.  parts: what the pot is split for, see PARTS.
// act: what happens to your cards, see ACT.  goal: the number you aim for.  hollow: so many of the last cards play another part.  split: the cards before the gap are another hand.  lot: picked in an auction.
// ex: {you, board (a square in reading order), out: a card that was thrown away, use: for each part [your cards, cards of the board, what they make]}
import { MIX, mayReshuffle, recipeOf } from "./recipes.js";

export const TYPES = [["one", "One winner"], ["two", "Halves"], ["three", "Thirds and more"], ["stud", "Stud"], ["draw", "Draw"], ["bank", "Bank"]];
/** Where a game stands when one is picked: always in this order, whatever is on or played most, so that a finger finds it again. With a full list each kind fills whole rows of four. */
export const KINDS = [["one", "One pot"], ["split", "Split pot"], ["draw", "Draw"], ["board", "Board"], ["own", "Yours"], ["bank", "Bank"]];
export const kindOf = (f) => (f.type === "bank" ? "bank" : f.board !== "row" || f.act === "die" ? "board" : f.parts.length < 2 ? "one" : f.act === "draw" ? "draw" : "split");
export const STEPS = { cards: ["", 1], one: ["", 0], bid: ["Bid", 0], pick: ["Pick", 1], flop: ["Flop", 1], turn: ["Turn", 1], river: ["River", 1], corners: ["Corners", 1], edges: ["Edges", 1], centre: ["Centre", 1],
  corners4: ["Corners", 1], sides4: ["Sides", 1], middle4: ["Middle", 1], all: ["Board", 1], die1: ["A die", 1], die2: ["Again", 1], away: ["One away", 0], split: ["Split", 0], draw: ["Draw", 0], pass3: ["Pass 3", 0], pass2: ["Pass 2", 0], pass1: ["Pass 1", 0] }; // 1: then a round of betting
const BACC = "Aces 1, tens and pictures 0, and only the last digit counts. 9 is the best.", JACK = "Aces 1 or 11, pictures 10. 21 is the best, over 21 is bust.";
export const PARTS = { // name, how it is won, how many of your cards play it, are those drawn open
  holdem: ["Best hand", "The best five of your two cards and the board."],
  omaha: ["Best hand", "Exactly two of your cards and three from the board.", 2],
  line: ["Best hand", "Exactly two of your cards and the three of one line: a row, a column or a diagonal.", 2],
  line4: ["Best hand", "Exactly two of your cards and three side by side: across, down or diagonally.", 2],
  two: ["Hold'em", "The best five of the two cards you picked for it and the board.", 2],
  twoline: ["Hold'em", "Two cards of your own and three of the board in one line.", 2],
  four: ["Omaha", "Exactly two of your four cards for Omaha and three from the board.", 4],
  omaha5: ["Omaha", "Exactly two of your five cards for Omaha and three from the board.", 2],
  five: ["Your five", "Your five cards alone, without the board.", 5],
  points: ["Points", "Your cards added up, without the board. Aces 1, pictures 0.", 5],
  low: ["Low points", "Your cards added up, without the board. The fewest points win this part. Aces 1, pictures 0.", 5],
  bacc: ["Baccarat", `The three your Omaha hand leaves. ${BACC}`, 3, 1],
  jack: ["Blackjack", `The three your Omaha hand leaves. ${JACK}`, 3, 1],
  bacc3: ["Baccarat", `The three cards you picked for it. ${BACC}`, 3],
  jack3: ["Blackjack", `The three cards you picked for it. ${JACK}`, 3],
};

const BOARD = "Ks 8s 2d 9h 3s", SQUARE = "Ks Th 9h 6d 8s Qc 4d 5c 2s", FIVE = "As Js 7d 7c 4h"; // As Js make a flush with them, and what is left is 7 7 4
const FLUSH = ["As Js", "Ks 8s 3s", "Flush"], LINE = ["As Js", "Ks 8s 2s", "Flush"], PAIR = [FIVE, "", "Pair of sevens"], NINES = ["9d 9c", "9h Ks 8s", "Three nines"];
const SUM = [FIVE, "", "1 + 0 + 7 + 7 + 4 = 19"], EIGHT = ["7d 7c 4h", "", "7 + 7 + 4 = 18, so 8"], EIGHTEEN = ["7d 7c 4h", "", "7 + 7 + 4 = 18"];
const SEVEN = `9d 9c ${FIVE}`; // Hold'em with the nines, and the five from above
const WORDS = {
  nlhe: { kin: "Two cards of your own. The best five of the seven win.", ex: { you: "As Js", board: BOARD, use: [FLUSH] } },
  pineapple: { kin: "Hold'em with three cards. After the flop you throw one away.", ex: { you: "As Js", out: "7d", board: BOARD, use: [FLUSH] } },
  plo: { kin: "Four cards. You must use two of them, and three from the board.", ex: { you: "As Js 7d 4h", board: BOARD, use: [FLUSH] } },
  plo5: { kin: "Five cards. You must use two of them, and three from the board.", ex: { you: FIVE, board: BOARD, use: [FLUSH] } },
  plo6: { kin: "Six cards. You must use two of them, and three from the board.", ex: { you: `${FIVE} Qh`, board: BOARD, use: [FLUSH] } },
  auction: { kin: "Hold'em, but you get one card and bid for the pick of the others.", ex: { you: "As Js", board: BOARD, use: [FLUSH] } },
  auctionplo: { kin: "Omaha, but you get three cards and bid for the pick of the fourth.", ex: { you: "As Js 7d 4h", board: BOARD, use: [FLUSH] } },
  auctionbacc: { kin: "Drawmabacc, but you get four cards and bid for the pick of the fifth.", ex: { you: FIVE, board: BOARD, use: [FLUSH, PAIR, EIGHT] } },
  crayfish: { kin: "Omaha with the whole board at once. Two dice can each take a card out of it.", ex: { you: "As Js 7d 4h", board: BOARD, use: [FLUSH] } },
  tictac: { kin: "Omaha on a square. Two of yours, and three in one line.", ex: { you: "As Js 7d 4h", board: SQUARE, use: [LINE] } },
  tesseract: { kin: "Tic Tac on a bigger square. Any three next to each other in a line.",
    ex: { you: "As Js 7d 4h", board: "Qc Ks Th 6c 5h 9c 8s 2h 3d Jh 6d 2s Tc 5c Kh 9d", use: [LINE] } },
  sohe: { kin: "Six cards. Before the flop you split them: two play Hold'em, four play Omaha.", ex: { you: "As Js 9d 9c 7d 4h", board: BOARD, use: [NINES, FLUSH] } },
  sobacc: { kin: "Seven cards: two play Hold'em, five play Omahabac. Three parts of the pot.", ex: { you: SEVEN, board: BOARD, use: [FLUSH, NINES, EIGHT] } },
  sojack: { kin: "Seven cards: two play Hold'em, five play Omahajack. Three parts of the pot.", ex: { you: SEVEN, board: BOARD, use: [FLUSH, NINES, EIGHTEEN] } },
  sodraw: { kin: "Seven cards: two play Hold'em, five play Drawmaha. Three parts of the pot.", ex: { you: SEVEN, board: BOARD, use: [FLUSH, NINES, PAIR] } },
  sodrawbacc: { kin: "Seven cards: two play Hold'em, five play Drawmabacc. Four parts of the pot.", ex: { you: SEVEN, board: BOARD, use: [FLUSH, NINES, PAIR, EIGHT] } },
  drawmaha: { kin: "Omaha with five cards and a draw. The five you hold are worth half.", ex: { you: FIVE, board: BOARD, use: [FLUSH, PAIR] } },
  drawmaha49: { kin: "Drawmaha, but your five cards play for points. 49 is the most.", ex: { you: FIVE, board: BOARD, use: [FLUSH, SUM] } },
  pass49: { kin: "Omaha, most points, fewest points. You pass cards to the left: three, two, then one.", ex: { you: FIVE, board: BOARD, use: [FLUSH, SUM, SUM] } },
  omahabac: { kin: "Omaha with five cards. The three your Omaha hand leaves play baccarat.", ex: { you: FIVE, board: BOARD, use: [FLUSH, EIGHT] } },
  omahajack: { kin: "Omaha with five cards. The three your Omaha hand leaves play blackjack.", ex: { you: FIVE, board: BOARD, use: [FLUSH, EIGHTEEN] } },
  drawmabacc: { kin: "Drawmaha. The three cards your Omaha hand leaves play baccarat.", ex: { you: FIVE, board: BOARD, use: [FLUSH, PAIR, EIGHT] } },
  drawmajack: { kin: "Drawmaha. The three cards your Omaha hand leaves play blackjack.", ex: { you: FIVE, board: BOARD, use: [FLUSH, PAIR, EIGHTEEN] } },
  tictacbacc: { kin: "Drawmabacc on a square. The draw comes after the corners.", ex: { you: FIVE, board: SQUARE, use: [LINE, PAIR, EIGHT] } },
};
const STREETS = { 3: ["corners", "edges", "centre"], 4: ["corners4", "sides4", "middle4"] };
/** The facts of any recipe: the hand, what happens to it and when, the board and the parts of the pot. */
export function factsOf(r) {
  const c = MIX.cards[r.cards], b = MIX.board[r.board], step = (x) => r.steps.includes(x), part = (x) => r.parts.includes(x), deals = b.dice ? ["all", "die1", "die2"] : STREETS[b.side] || ["flop", "turn", "river"];
  const kind = { holdem: b.side ? "twoline" : c.cut ? "two" : "holdem", most: "points", fewest: "low", omaha: { 3: "line", 4: "line4" }[b.side] || { sohe4: "four", sohe5: "omaha5" }[r.cards] || "omaha" };
  return { hand: c.count, split: c.cut, hollow: part("bacc") || part("jack") ? 3 : undefined, lot: step("auction") ? 1 : undefined, act: step("draw") ? "draw" : step("pass") ? "pass" : b.dice ? "die" : r.cards === "pineapple" ? "away" : undefined,
    goal: part("bacc") ? 9 : part("jack") ? 21 : part("most") ? 49 : undefined, board: b.side ? `sq${b.side}` : "row", parts: r.parts.map((p) => kind[p] || p),
    steps: [...(step("auction") ? ["one", "bid", "pick"] : ["cards"]), c.cut && "split", ...deals.flatMap((x, i) => [i === 1 && r.cards === "pineapple" && "away", i === 1 && step("draw") && "draw", step("pass") && `pass${3 - i}`, x])].filter(Boolean).join(" ") };
}
export const FACTS = {
  ...Object.fromEntries(Object.entries(WORDS).map(([id, words]) => [id, { ...factsOf(recipeOf(id)), ...words }])),
  blackjack: { hand: 2, goal: 21, type: "bank", kin: "One round. Everybody plays against you, and you set the max bet." },
  baccarat: { hand: 2, goal: 9, type: "bank", kin: "One round. Everybody bets on one of two hands against you, and you set the max bet." },
};
export const typeOf = (g) => g?.type || ["one", "two", "three"][Math.min(g?.parts?.length || 1, 3) - 1];
/** The name of a step in this game. */
export const stepName = (step, id) => { const g = FACTS[id] || id, n = step === "one" ? g.hand - g.lot : g.hand; return STEPS[step][0] || (n > 1 ? `${n} cards` : "One card"); };
/** Can the deck run out in the draw with so many players? Then the cards that are out come back in, see _next_card in poker/engine.py. */
export const runsShort = (id, players, double = false) => { const r = recipeOf(id); return !!r && mayReshuffle(r, players, double ? 2 : undefined); };
/** The name of a part of the pot: with others beside it, the best hand is the Omaha hand. */
export const partName = (id, k) => (FACTS[id].parts.length > 1 && /^(omaha5?$|line)/.test(FACTS[id].parts[k]) ? "Omaha" : FACTS[id].parts[k] === "points" && FACTS[id].parts.includes("low") ? "High points" : PARTS[FACTS[id].parts[k]][0]);
export const cardsOf = (text) => (text ? text.split(" ") : []);

// ---------- pictures: SVG as text, in the colour of the words around them. Nothing in them comes from outside this file ----------

const svg = (w, h, body, cls = "") => `<svg class="gp ${cls}" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${body}</svg>`;
const solid = (x, y, w, h) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="1.6" fill="currentColor"/>`;
const open = (x, y, w, h, dash) => `<rect x="${x + .75}" y="${y + .75}" width="${w - 1.5}" height="${h - 1.5}" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.5"${dash ? ' stroke-dasharray="2 1.8"' : ""}/>`;
const pale = (s, by = .34) => `<g opacity="${by}">${s}</g>`;
const line = (d, w = 1.5) => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
/** What can happen to your cards, 14 by 14. "away" has none: the card itself is dashed. */
const ACT = {
  draw: line("M2 5.200h8.500M8 2.500l2.700 2.700L8 7.900M12 9.800H3.500M6 7.100L3.300 9.800 6 12.500"),
  die: '<rect x="1.750" y="1.750" width="10.500" height="10.500" rx="2" fill="none" stroke="currentColor" stroke-width="1.500"/><path d="M4.500 4.500h.01M7 7h.01M9.500 9.500h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  pass: line("M12 7H2.500M6 3.300L2.300 7 6 10.700", 1.7),
  bid: '<circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="7" cy="7" r="1.700" fill="currentColor"/>', // a chip
};
const at = (x, y, s) => `<g transform="translate(${x} ${y})">${s}</g>`;
/** The board as a square of n by n. shade(row, column): how strong, 1 is full. */
const square = (n, u, x = 0, y = 0, shade = () => 1) => Array.from({ length: n * n }, (_, i) => [i / n | 0, i % n]).map(([r, c]) => `<rect x="${x + c * (u + 1.5)}" y="${y + r * (u + 1.5)}" width="${u}" height="${u}" rx="1" fill="currentColor" opacity="${shade(r, c)}"/>`).join("");

/** Your cards in a game and what happens to them. id: or facts, for a game that somebody made (factsOf in mix.js). more: so many cards on top, in a family where you can have more. h: the height of a card. `only`: no board and no goal, for the strip, which has them beside it. */
export function handPic(id, more = 0, h = 13, only = false) {
  const g = FACTS[id] || id, w = Math.round(h * .62 * 2) / 2, gap = h > 16 ? 2.5 : 1.5, wide = h > 16 ? 6 : 3, sq = !only && /^sq/.test(g.board || "");
  let x = 0, s = "";
  if (sq) { const n = +g.board[2]; s = square(n, (h - (n - 1) * 1.5) / n); x = h + 6; }
  for (let i = 0; i < g.hand; i++) {
    if (g.lot && i === g.hand - g.lot) { s += at(x + 1, h / 2 - 7, ACT.bid); x += 18; } else if (g.split === i || g.hollow && i === g.hand - g.hollow) x += wide;
    s += g.act === "away" && i > 1 ? open(x, 0, w, h, true) : g.hollow && i >= g.hand - g.hollow ? open(x, 0, w, h) : solid(x, 0, w, h);
    x += w + gap;
  }
  for (let i = 0; i < more; i++, x += w + gap) s += pale(solid(x, 0, w, h));
  if (ACT[g.act]) { s += at(x + 2, h / 2 - 7, ACT[g.act]); x += 17; }
  if (!only && g.goal && !(sq && g.act)) { s += `<text x="${x + 2}" y="${h / 2 + 4.2}" font-size="12" font-weight="700" fill="currentColor">${g.goal}</text>`; x += 3 + String(g.goal).length * 7.2; }
  return svg(Math.ceil(x), h, s);
}
/** The whole board, h high. A row has its gaps after the flop and the turn. */
export function boardPic(id, h = 20) {
  const b = FACTS[id].board, w = Math.round(h * .62 * 2) / 2;
  if (!b) return "";
  if (b !== "row") { const n = +b[2], u = (h + 14 - (n - 1) * 1.5) / n; return svg(h + 14, h + 14, square(n, u)); }
  return svg(Math.ceil(5 * (w + 2.5) + 3.5), h, Array.from({ length: 5 }, (_, i) => solid(i * (w + 2.5) + (i > 2 ? 3 : 0) + (i > 3 ? 3 : 0), 0, w, h)).join(""));
}
/** How many of your cards a part of the pot is played with. */
export function partPic(kind, cards = 5) {
  const [,, usual, hollow] = PARTS[kind], n = ["points", "low"].includes(kind) ? cards : usual;
  return n ? svg(n * 7.5 - 1.5, 10, Array.from({ length: n }, (_, i) => (hollow ? open : solid)(i * 7.5, 0, 6, 10)).join("")) : "";
}
/** A step of the hand, 46 by 32. */
export function stepPic(step, id) {
  const W = 46, H = 32, g = FACTS[id] || id;
  const row = (n, w, h, put = solid) => Array.from({ length: n }, (_, i) => put((W - n * (w + 1.5) + 1.5) / 2 + i * (w + 1.5), (H - h) / 2, w, h)).join("");
  const five = (from, to) => Array.from({ length: 5 }, (_, i) => pale(solid(1 + i * 9, 10, 7.5, 12), i < from ? .5 : i < to ? 1 : .16)).join("");
  const sq = (n, now, before) => { const u = n === 3 ? 9 : 6.6, o = n * u + (n - 1) * 1.5; return square(n, u, (W - o) / 2, (H - o) / 2, (r, c) => (now(r, c) ? 1 : before(r, c) ? .5 : .16)); };
  const corner = (n) => (r, c) => r % (n - 1) === 0 && c % (n - 1) === 0, inner = (n) => (r, c) => r % (n - 1) !== 0 && c % (n - 1) !== 0, rim = (n) => (r, c) => !corner(n)(r, c) && !inner(n)(r, c), none = () => false;
  const big = (s) => `<g transform="translate(${W / 2 - 14} ${H / 2 - 14}) scale(2)">${s}</g>`;
  const n = g.hand, w = n > 6 ? 5 : n > 4 ? 6.5 : 9;
  return svg(W, H, {
    cards: () => row(n, w, n > 4 ? 11 : 14), one: () => row(n - g.lot, 9, 14), bid: () => big(ACT.bid), pick: () => row(g.lot, 9, 14),
    flop: () => five(0, 3), all: () => five(0, 5), die: () => big(ACT.die), turn: () => five(3, 4), river: () => five(4, 5),
    corners: () => sq(3, corner(3), none), edges: () => sq(3, rim(3), corner(3)), centre: () => sq(3, inner(3), () => true),
    corners4: () => sq(4, corner(4), none), sides4: () => sq(4, rim(4), corner(4)), middle4: () => sq(4, inner(4), () => true),
    draw: () => big(ACT.draw), pass: () => big(ACT.pass),
    away: () => solid(7, 9, 8, 13) + solid(17, 9, 8, 13) + pale(open(30, 13, 8, 13, true), .6),
    split: () => { const k = g.split, w = 4.5, all = n * 6 + 5; return Array.from({ length: n }, (_, i) => solid((W - all) / 2 + i * 6 + (i >= k ? 6 : 0), 10, w, 11)).join("") + `<path d="M${(W - all) / 2 + k * 6 + 2} 7v17" stroke="currentColor" stroke-width="1.500" stroke-dasharray="2 2"/>`; },
  }[step.replace(/^(pass|die)\d/, "$1")](), "step");
}
