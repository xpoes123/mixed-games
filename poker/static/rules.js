// The rules of every game, in the words of the table. Each game the table can deal needs an entry: tests/test_rules.py.
import { num, rakeLine } from "./money.js";
import { dialog, el, gameName } from "./panel.js";
import { FIVES, SPLIT } from "./ending.js";

const HOLDEM = "Bet, three cards on the board, bet, a fourth, bet, a fifth, bet.";
const POT = "The most you can bet is the size of the pot.";
const TWO = "Your hand is exactly two of your own cards and three from the board.";
const FIVE = ["You get five cards.", HOLDEM, "Your best Omaha hand wins half the pot.", "It uses exactly two of your cards and three from the board."];
const DRAW = ["You get five cards.", "Bet, three cards on the board, bet.",
  "Then the draw, in turn from the left of the button: throw away as many as you like and get new ones.",
  "If you draw one card you may take it face up. Keep it, or turn it down for a last one face down.",
  "A fourth card on the board, bet, a fifth, bet."];
const REUSE = (n) => `With ${n} the deck can run out. Then what was folded and thrown away is shuffled back in. The table says so when it happens.`;
const BACC = ["Add up the three cards. Aces count 1, tens and pictures 0. Only the last digit counts: 7 + 8 + K is 15, so 5.", "9 is the best."];
const JACK = ["Add up the three cards. Aces count 1 or 11, pictures 10.", "21 is the best. Over 21 is bust.", "If everybody is bust, the best Omaha hand wins this part too."];

const AUCTION = (own) => [`You get ${own}.`, "Cards lie open in the middle, one more than there are players.", "Everybody bids in secret, at the same time, to pick first.", "All bids stay in the pot. You can bid nothing, or up to ten big blinds.",
  "The highest bid picks a card first, then the next. Equal bids are drawn by lot. The last one is out of the hand.", "All picks stay open for five seconds. Then they turn over: remember who has what."];

const STREETS = "Three cards on the board, bet, a fourth, bet, a fifth, bet.";

const RULES = {
  auction: [...AUCTION("one card"), HOLDEM, "Best five of your two cards and the board win.", "You can bet everything at any time. Who is all in with a bid still picks, and plays for all bids."],
  auctionplo: [...AUCTION("three cards"), HOLDEM, TWO, POT, "Who is all in with a bid still picks, and plays for all bids."],
  crayfish: ["You get four cards.", "Bet, all five cards on the board, bet, a die, bet, a second die, bet.", "Each die takes out the board card with its number, from the left. 6: none.",
    "A card that is out lies face down. The same number again takes nothing more, so three to five cards are left.", TWO, POT, "When everybody is all in, the hands open first and then the dice are thrown."],
  nlhe: ["You get two cards.", HOLDEM, "Best five of the seven cards win.", "You can bet everything at any time."],
  pineapple: ["You get three cards.", "Bet, three cards on the board, bet.", "After the flop bet you throw one card away, face down.", "A fourth card on the board, bet, a fifth, bet.",
    "Best five of your two cards and the board win.", "You can bet everything at any time."],
  plo: ["You get four cards.", HOLDEM, TWO, POT],
  plo5: ["Omaha with five cards.", HOLDEM, TWO, POT],
  plo6: ["Omaha with six cards.", HOLDEM, TWO, POT],
  sohe: ["You get six cards. Bet.", "After the first bet you split your cards: two for Hold'em, four for Omaha.", STREETS,
    "Half the pot goes to the best Hold'em hand: the best five of your two cards and the board.", "The other half goes to the best Omaha hand: exactly two of your four cards and three from the board.", POT],
  tictac: ["You get four cards. The board is a square of nine.", "Bet, the four corners, bet, the four edges, bet, the centre, bet.",
    TWO, "The three are one line: a row, a column or a diagonal.", POT],
  tesseract: ["You get four cards. The board is a square of sixteen, four by four.", "Bet, the four corners, bet, the eight cards along the sides, bet, the four in the middle, bet.",
    TWO, "The three lie side by side: across, down or diagonally.",
    "So every square of three by three on the board is a Tic Tac Tomaha board. Three of a row of four count, but not with a gap between them.", POT],
  drawmaha: [...DRAW, "Half the pot goes to the best Omaha hand.", "It is exactly two of your cards and three from the board.", "The other half goes to the best five cards in hand, without the board.", REUSE("5 players or more"), POT],
  drawmaha49: [...DRAW, "Half the pot goes to the best Omaha hand.", "It is exactly two of your cards and three from the board.", "The other half goes to the most points in hand.", "Add up your five cards, without the board.",
    "Aces count 1, two to ten their number, pictures 0. The most is 49: four tens and a nine.", REUSE("5 players or more"), POT],
  pass49: ["You get five cards. Bet.", "After the first bet you pass three cards to the left, face down.", "All pass at the same time, to the next player still in.", "Three cards on the board, bet, pass two. A fourth, bet, pass one. A fifth, bet.",
    "You choose before you see what you are given.", "Who is all in passes too.", "A third of the pot each: the best Omaha hand, the most points, the fewest.",
    "The Omaha hand is exactly two of your cards and three from the board.", "For the points add up your five cards, without the board.", "Aces count 1, two to ten their number, pictures 0. 49 is the most, 0 the fewest.", POT],
  omahabac: [...FIVE, "Your other three cards play baccarat for the other half.", ...BACC, POT],
  omahajack: [...FIVE, "Your other three cards play blackjack for the other half.", ...JACK, POT],
  drawmabacc: [...DRAW, "The pot is split in three.", "One part for the best Omaha hand: exactly two of your cards and three from the board.", "One part for the best five cards in hand, without the board.",
    "One part for baccarat, with the three cards your Omaha hand does not use.", ...BACC, REUSE("5 players or more"), POT],
  tictacbacc: ["You get five cards. The board is a square of nine.", "Bet, the four corners, bet.", ...DRAW.slice(2, 4), "The four edges, bet, the centre, bet.", "The pot is split in three.",
    "One part for the best Omaha hand: exactly two of your cards and the three of one line, a row, a column or a diagonal.", "One part for the best five cards in hand, without the board.",
    "One part for baccarat, with the three cards your Omaha hand does not use.", ...BACC, REUSE("5 players, or 4 and two boards,"), POT],
  drawmajack: [...DRAW, "The pot is split in three.", "One part for the best Omaha hand: exactly two of your cards and three from the board.", "One part for the best five cards in hand, without the board.",
    "One part for blackjack, with the three cards your Omaha hand does not use.", ...JACK, REUSE("5 players or more"), POT],
};
// SOHE with seven cards has the draw and the parts of the game that its five are a hand of.
const PARTS = {
  "draw": ["One part for the best five in hand, without the board and the two for Hold'em."],
  "bacc": ["One part for baccarat, with the three of the five that your Omaha hand does not use.", ...BACC],
  "blackjack": ["One part for blackjack, with the three of the five that your Omaha hand does not use.", ...JACK],
};
/** What is told of a game. */
function told(game) {
  const five = FIVES[game];
  if (!five) return RULES[game];
  const parts = SPLIT[five].slice(1), draws = parts.includes("draw");
  return ["You get seven cards. Bet.", "After the first bet you split your cards.", `Two are for Hold'em, five for ${gameName(five)}.`, `The pot is split in ${["three", "four"][parts.length - 1]} equal parts.`,
    ...(draws ? ["Three cards on the board, bet.", "Then the draw, in turn from the left of the button: throw away as many of your five as you like and get new ones. The two for Hold'em stay.", DRAW[3], DRAW[4]] : [STREETS]),
    "One part for the best Hold'em hand: the best five of your two cards and the board.", "One part for the best Omaha hand: exactly two of your five cards and three from the board.", ...parts.flatMap((p) => PARTS[p]),
    ...(draws ? [REUSE("4 players or more")] : []), POT];
}
/** The one or two lines that make a game different from what somebody knows, for the first time they are dealt it. Hold'em needs none. Short ones: on a small phone they stand beside a seat. */
const FIRST = { auction: [2, 3], auctionplo: [2, 3], crayfish: [2, 4], pineapple: [2, 4], plo: [2, 3], plo5: [2, 3], plo6: [2, 3], sohe: [1], ...Object.fromEntries(Object.keys(FIVES).map((game) => [game, [2, 3]])), tictac: [2, 3], tesseract: [2, 3], drawmaha: [5, 7], drawmaha49: [5, 7], pass49: [1, 6], omahabac: [2, 4], omahajack: [2, 4], drawmabacc: [5, 8], drawmajack: [5, 8], tictacbacc: [5, 8] };
export const firstLines = (game) => FIRST[game]?.map((i) => told(game)[i]);

const ENOUGH = "Nobody can win more than the bank has in front of it.";
/** What the button may deal instead, as the bank: house.js. */
const BANK = {
  "blackjack": ["The player with the button is the bank, for one round, and sets the max bet.", "Everybody else bets up to that within 20 seconds, or not. Bets are even amounts.", ENOUGH,
    "Get closer to 21 than the bank, without going over. Aces count 1 or 11, pictures 10.", "Double: twice the bet for one more card, on any first two cards.", "Split: two cards of the same worth become two hands, once. 21 after a split is no blackjack.",
    "The bank looks for a blackjack first. It stands on 17 and more, also with an ace as 11.", "Equal totals: the bet comes back. No insurance.",
    "Pays 1 to 1, and 3 to 2 for an ace and a ten on the first two cards.", "About even: with perfect play the bank keeps 0.06 % of your bet, playing by feel about 1 %."],
  "baccarat": ["The player with the button is the bank, for one round, and sets the max bet.", "Bet up to that, once, on the player's hand, the banker's hand or a tie. You play no cards yourself.", ENOUGH, "Aces count 1, tens and pictures 0. Only the last digit of the total counts. 9 is the best.",
    "Both hands get two cards. With 8 or 9 on either side, that is all.", "Otherwise the player draws a third card on 0 to 5, and the banker by the usual fixed rules.",
    "On a tie, bets on player and banker come back. But a tie at 0, 1 or 2 wins for the player: this makes up for the banker drawing last.",
    "Player and banker pay 1 to 1. A tie pays 9 to 1, or 11 to 1 when both sides have three cards.", "Even: no bet gains or loses more than 0.05 % on average."],
};
const BOMB = ["Everybody puts in the same amount. There are no blinds.", "Nobody bets before the first board cards. Then the hand goes on as usual."];

const DOUBLED = ["Two boards are dealt together, street by street.", "Each part of the pot that needs the board is halved: one half for the best hand with the first board, one for the second.",
  "What needs no board, like five cards in hand, is one part as always.", "In Tic Tac Tomaha and Tic Tac Drawmabacc two squares lie side by side. A line is always in one of them.", "It is never run twice. Tic Tac Tesseract, SOHE Drawmaha and SOHE Drawmabacc have no double board."];
const STRADDLE = ["The player left of the big blind may put in twice the big blind before the cards are dealt.", "They act last before the flop. The first raise is to at least twice the straddle.",
  "Say so ahead: Settings, Straddle when I can.", "Not with two players, and not in a bomb pot."];

const ROLL = ["On the river, if your call or fold would end the hand, you may let a number decide. Say how likely the call is and press Roll.",
  "While this is on, anybody facing that bet may open the hands of everybody still in. Nobody is asked first. Folded hands stay closed.", "First the hands open, then the number from 1 to 100 comes, for all to see."];

const SIDES = {
  "bounty": ["7-2 bounty", ["In hold'em, whoever wins a whole pot with a seven and a deuce gets this from everybody else who was dealt in.", "The two cards must be seen. If everybody folded, press Show cards before the next deal.", "Not in a flip."]],
  "bounty_card": ["Bounty card", ["One card is named before each hand. Win with it in your hand and everybody else dealt in pays you this. For half of the pot it is half, and so on.",
    "The card must be seen: if everybody folded, press Show before the next deal. Thrown away it does not count.", "It stays in the deck, so nobody may have it. You never pay more than you have in front of you. Not in flips or rounds with a bank."]],
  "hot_streak": ["Hot streak", ["Win three hands in a row and everybody else dealt in pays you this. The fourth pays twice as much, the fifth three times, and so on.",
    "Who gets more than half of the main pot wins the hand. If nobody does, your streak waits. If somebody else does, it is over.", "It is also over when you leave the table. You never pay more than you have in front of you. Flips and rounds with a bank do not count."]],
  "stand": ["Stand-up", ["Everybody dealt in starts standing. Win more than half of the main pot to sit down.", "All parts, boards and runs count together, side pots do not. With exactly half nobody sits down.", "The last one standing pays this to each other player. Then a new round starts.", "Before a round everybody's chips for losing it are set aside. You get them back when you sit down."]],
  "squid": ["Squid", ["Each hand has one squid. Win more than half of the main pot to get the squid.", "All parts, boards and runs count together, side pots do not. With exactly half the squid stays, and the next hand is for one more.", "The host sets how many one player can hold. After that they get no more.", "When only one player has no squid, they pay everybody this much for each squid. Then a new round starts.", "Before a round everybody's chips for losing it are set aside. You get them back with your first squid."]],
};
const RAKE = ["When a hand ends, this part of the pot goes to nobody at the table. It is taken before the pot is split, so all winners bear their share.", "The cap is for the whole hand, with all side pots, boards and runs. It is rounded down.",
  "No flop, no rake. A bet that nobody called is not counted.", "Not in a flip, and not from the side games or a round with a bank.", "The ledger has a line for it, so that all lines still add up to zero."];
const ROUND = ["Three players or more. Who comes later waits for the next round. Sitting out, you stay in it.", "Too few chips to set aside: you sit this round out.", "If you leave before you have won, what you set aside goes to the others.", "Flips do not count."];

/** All of `games` in one list, one of them open. */
export function showRules(games, open, bomb, straddle = false, table = {}) {
  const item = (title, lines, on) => el("details", { name: "rules", open: on }, el("summary", {}, title), el("ul", {}, lines.map((x) => el("li", {}, x))));
  const side = (id, n) => !!n && item(SIDES[id][0] + (n > 0 && n !== true ? `, ${num(n)}` : ""), [...SIDES[id][1], ...(id === "bounty" ? ["You never pay more than you have in front of you."] : ["stand", "squid"].includes(id) ? ROUND : [])], false);
  const lines = (g) => told(g) || BANK[g];
  const d = dialog("Rules", el("div", { class: "rules" }, [...games, ...(table.all ? ["blackjack", "baccarat"] : [])].filter(lines).map((g) => item(gameName(g), lines(g), g === open)), bomb && item("Bomb pot", BOMB, false), (table.double || table.all) && item("Double board", DOUBLED, false), straddle && item("Straddle", STRADDLE, false), (table.all || table.roll === "ask") && item("Roll for it", ROLL, false), (table.all || table.rake > 0) && item(`Rake${table.rake ? `, ${rakeLine(table)}` : ""}`, RAKE, false),
    side("bounty", table.bounty), side("bounty_card", table.bounty_card || table.all), side("hot_streak", table.hot_streak || table.all), side("stand", table.side === "stand" && table.side_amount || table.all), side("squid", table.side === "squid" && table.side_amount || table.all)));
  d.querySelector("[open]")?.scrollIntoView({ block: "nearest" });
}
