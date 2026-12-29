// The one place that says what a game looks like: its cards, what happens to them, the board, what the pot is split for, one sentence and a worked example.
// The tiles, the list of games and the page with the rules are all drawn from it. Names are in panel.js, families in families.js.
// A new game is one more entry in WORDS. tests/test_menu_facts.py compares it with poker/games.py and works out its example with poker/hands.py: without an entry it fails.
//
// WORDS: kin, the sentence, two lines on a phone at most, and ex. The rest comes from the recipe in recipes.js, for a game that somebody put together too:
// hand: the cards you hold in the end.  steps: the hand from left to right, see STEPS: `one` is what you get before an auction.  board: row, sq3 or sq4.  parts: what the pot is split for, see PARTS.
// act: what happens to your cards, see ACT.  goal: the number you aim for.  hollow: so many of the last cards play another part.  split: the cards before the gap are another hand.  lot: picked in an auction.
// ex: {you, board (a square in reading order), out: a card that was thrown away, use: for each part [your cards, cards of the board, what they make]}
import { MIX, cardsOf as handSize, mayReshuffle, recipeOf } from "./recipes.js";

export const TYPES = [["one", "One winner"], ["two", "Halves"], ["three", "Thirds and more"], ["stud", "Stud"], ["draw", "Draw"], ["bank", "Bank"], ["rows", "Three rows"]];
/** Where a game stands when one is picked: always in this order, whatever is on or played most, so that a finger finds it again. With a full list each kind fills whole rows of four. */
export const KINDS = [["one", "One pot"], ["split", "Split pot"], ["draw", "Draw"], ["board", "Board"], ["own", "Yours"], ["bank", "Bank"]];
export const kindOf = (f) => (["bank", "rows"].includes(f.type) ? "bank" : f.board !== "row" || f.act === "die" ? "board" : f.parts.length < 2 ? "one" : f.act === "draw" ? "draw" : "split");
export const STEPS = { cards: ["", 1], one: ["", 0], bid: ["Bid", 0], pick: ["Pick", 1], flop: ["Flop", 1], turn: ["Turn", 1], river: ["River", 1], corners: ["Four corners", 1], edges: ["Four edges", 1], centre: ["The centre", 1],
  corners4: ["Four corners", 1], sides4: ["The eight between them", 1], middle4: ["The middle four", 1], all: ["The whole board", 1], die1: ["A die", 1], die2: ["A second die", 1], away: ["Throw one away", 0], away2: ["Throw two away", 0], split: ["Split them", 0], draw: ["Draw", 0], pass3: ["Pass 3", 0], pass2: ["Pass 2", 0], pass1: ["Pass 1", 0] }; // 1: then a round of betting
const BACC = "Aces 1, tens and pictures 0, only the last digit counts. 9 is the best.", JACK = "Aces 1 or 11, pictures 10. 21 is the best, over 21 is bust.";
export const PARTS = { // name, how it is won, how many of your cards play it, are those drawn open
  holdem: ["Best hand", "The best five of your two cards and the board."],
  omaha: ["Best hand", "Exactly two of your cards and three from the board.", 2],
  line: ["Best hand", "Exactly two of your cards and the three of one line: a row, a column or a diagonal.", 2],
  line4: ["Best hand", "Exactly two of your cards and three side by side: across, down or diagonally.", 2],
  two: ["Hold'em", "The best five of your two Hold'em cards and the board.", 2],
  twoline: ["Hold'em", "Two cards of your own and three of the board in one line.", 2],
  four: ["Omaha", "Exactly two of your four Omaha cards and three from the board.", 4],
  omaha5: ["Omaha", "Exactly two of your five Omaha cards and three from the board.", 2],
  five: ["Your five", "Your five cards alone, without the board.", 5],
  points: ["Points", "Your cards added up, without the board. Aces 1, pictures 0.", 5],
  low: ["Low points", "Your cards added up, without the board. The fewest points win. Aces 1, pictures 0.", 5],
  eight: ["Low", "Five different cards, none above an eight: two of yours and three from the board. Aces are low.", 2],
  bacc: ["Baccarat", `The three of your five that your Omaha hand leaves. ${BACC}`, 3, 1],
  jack: ["Blackjack", `The three of your five that your Omaha hand leaves. ${JACK}`, 3, 1],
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
  teamplo: { kin: "You and the player across are a team. Two cards each make one Omaha hand.", ex: { you: "As 7d", mate: "Js 4h", board: BOARD, use: [FLUSH] } },
  plo8: { kin: "Omaha with four cards. The best hand and the best low each win half.", ex: { you: "As Js 7d 4h", board: BOARD, use: [FLUSH, ["As 4h", "8s 2d 3s", "8-4-3-2-A"]] } },
  bigo: { kin: "Omaha with five cards. The best hand and the best low each win half.", ex: { you: FIVE, board: BOARD, use: [FLUSH, ["As 4h", "8s 2d 3s", "8-4-3-2-A"]] } },
  irish: { kin: "Four cards. After the flop you throw two away and go on as in Hold'em.", ex: { you: "As Js", out: "7d 7c", board: BOARD, use: [FLUSH] } },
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
  pass49: { kin: "Omaha, most points, fewest points. You pass cards on: three, two, then one.", ex: { you: FIVE, board: BOARD, use: [FLUSH, SUM, SUM] } },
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
  const kind = { holdem: b.side ? "twoline" : c.cut ? "two" : "holdem", most: "points", fewest: "low", low: "eight", omaha: { 3: "line", 4: "line4" }[b.side] || { sohe4: "four", sohe5: "omaha5" }[r.cards] || "omaha" };
  return { hand: handSize(r), split: c.cut, hollow: part("bacc") || part("jack") ? 3 : undefined, lot: step("auction") ? 1 : undefined, act: step("draw") ? "draw" : step("pass") ? "pass" : b.dice ? "die" : c.discard ? "away" : undefined,
    goal: part("bacc") ? 9 : part("jack") ? 21 : part("most") ? 49 : undefined, board: b.side ? `sq${b.side}` : "row", parts: r.parts.map((p) => kind[p] || p),
    steps: [...(step("auction") ? ["one", "bid", "pick"] : ["cards"]), c.cut && "split", ...deals.flatMap((x, i) => [i === 1 && c.discard && (c.discard > 1 ? "away2" : "away"), i === 1 && step("draw") && "draw", step("pass") && `pass${3 - i}`, x])].filter(Boolean).join(" ") };
}
export const FACTS = {
  ...Object.fromEntries(Object.entries(WORDS).map(([id, words]) => [id, { ...factsOf(recipeOf(id)), ...words }])),
  blackjack: { hand: 2, goal: 21, type: "bank", kin: "One round. Everybody plays against you, and you set the max bet." },
  baccarat: { hand: 2, goal: 9, type: "bank", kin: "One round. Everybody bets on one of two hands against you, and you set the max bet." },
  ofc: { hand: 13, type: "rows", kin: "For 2 or 3 players. Set 13 cards in three rows, each against the same row of theirs." },
};
export const typeOf = (g) => g?.type || ["one", "two", "three"][Math.min(g?.parts?.length || 1, 3) - 1];
/** The name of a step in this game. */
export const stepName = (step, id) => { const g = FACTS[id] || id, n = step === "one" ? g.hand - g.lot : g.hand; return STEPS[step][0] || (n > 1 ? `${n} cards` : "One card"); };
/** Can the deck run out in the draw with so many players? Then the cards that are out come back in, see _next_card in poker/engine.py. */
export const runsShort = (id, players, double = false) => { const r = recipeOf(id); return !!r && mayReshuffle(r, players, double ? 2 : undefined); };
/** The name of a part of the pot: with others beside it, the best hand is the Omaha hand. */
export const partName = (id, k) => (FACTS[id].parts.includes("eight") && !k ? "High" : FACTS[id].parts.length > 1 && /^(omaha5?$|line)/.test(FACTS[id].parts[k]) ? "Omaha" : FACTS[id].parts[k] === "points" && FACTS[id].parts.includes("low") ? "High points" : PARTS[FACTS[id].parts[k]][0]);
export const cardsOf = (text) => (text ? text.split(" ") : []);
