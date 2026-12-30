// The rules of every game, in the words of the table. Each game the table can deal needs an entry: tests/test_rules.py.
import { num, rakeLine } from "./money.js";
import { FACTS, PARTS as PART, STEPS, cardsOf, partName, runsShort, stepName } from "./games.js";
import { mountList } from "./menu.js";
import { LABEL, nameOf, potOf } from "./builder.js";
import { factsOf, recipeOf, sentenceOf } from "./mix.js";
import { button, dialog, el, gameName, shortName } from "./panel.js";
import { keyOf, splitOf } from "./recipes.js";
import { starButton } from "./likes.js";

const POT = "The most you can bet is the size of the pot.";
const PASSING = "Everybody passes the same number of seats over. It changes every hand.";
const DRAW = ["The draw goes in turn from the left of the button: throw away as many as you like and get new ones.",
  "If you draw one card you may take it face up. Keep it, or turn it down for a last one face down."];
const REUSE = (n) => `With ${n} the deck can run out. Then folded cards and discards are shuffled back in.`;
const HILO = ["High and low can use different cards of yours.", "Of two lows the highest card counts first: 7-5-4-3-2 beats 8-4-3-2-A.", "Straights and flushes do not hurt a low: 5-4-3-2-A is the best.", "If nobody has a low the best hand wins it all."];
const BUST = "If everybody is bust, the best Omaha hand wins this part too.";
const AUCTION = ["The cards to pick from lie open in the middle, one more than there are players.", "Everybody bids in secret, at the same time: nothing, or up to ten big blinds. All bids stay in the pot.",
  "The highest bid picks first, then the next. Equal bids are drawn by lot. The card left over is out of the hand.", "All picks stay open for five seconds. Then they turn over.", "Who is all in with a bid still picks, and plays for all bids."];

/** What the page does not say already: above it stand the sentence of the game, the order of the hand with its limit, and each part of the pot (games.js). */
const RULES = {
  auction: AUCTION,
  auctionplo: AUCTION,
  auctionbacc: [...AUCTION, ...DRAW, REUSE("5 players or more")],
  crayfish: ["Each die takes out the board card with its number, from the left. A 6 takes none.", "The same number again takes nothing more, so three to five cards are left. A card that is out lies face down.",
    "When everybody is all in, the hands open first and then the dice are thrown."],
  nlhe: [],
  pineapple: ["Everybody throws a card away at the same time, face down."],
  plo: [],
  plo5: [],
  plo6: [],
  irish: ["Everybody throws two cards away at the same time, face down."],
  plo8: HILO,
  bigo: HILO,
  teamplo: ["Four or six have to play. The player across from you is your partner.", "The team's hand is exactly two of its four cards and three from the board.", "You do not see your partner's cards before the showdown.",
    "One of you bets before the flop and on the turn, the other on flop and river.", "Both put in the same: a bet of 20 is 20 from each of you. A fold folds both.", "A team can bet twice what its shorter partner has. The rest of the other's chips is not in the hand.",
    "Each of you gets half of what the team wins. No chip is ever left over between partners.", "Both of a team post the blind. The team of the button acts last after the flop.", "If the one who decides leaves or runs out of time, the partner decides for the rest of the hand.",
    "No straddle, second board or flip. Side games wait for the next game."],
  sohe: ["Everybody splits at the same time."],
  tictac: [],
  tesseract: ["A line with a gap in it does not count."],
  drawmaha: [...DRAW, REUSE("5 players or more")],
  drawmaha49: [...DRAW, "49 is four tens and a nine.", REUSE("5 players or more")],
  pass49: ["You pass to one other player, face down, and choose before you see what you are given.", PASSING, "All pass at the same time, also who is all in. Who has folded is not counted."],
  omahabac: [],
  omahajack: [BUST],
  drawmabacc: [...DRAW, REUSE("5 players or more")],
  tictacbacc: [...DRAW, REUSE("5 players, or 4 and two boards,")],
  drawmajack: [...DRAW, BUST, REUSE("5 players or more")],
};
// SOHE with seven cards has the draw and the parts of the game that its five are a hand of.
/** Open-face Chinese: ofc.js. */
const OPEN = ["You build three rows: three cards in front, five in the middle, five in the back. Back must beat middle, middle must beat front, or your hand is fouled.",
  "First you set five cards. Then four times three: you set two and throw one away, face down. A card that is set stays.",
  "Each row you win brings a point from that player, and all three bring three more. A fouled hand loses all three, and its royalties.",
  "Royalties in front: sixes 1, sevens 2, up to aces 9. Three twos 10, up to three aces 22.", "Royalties in the middle: three of a kind 2, straight 4, flush 8, full house 12, four of a kind 20, straight flush 30, royal flush 50.",
  "Royalties in the back: straight 2, flush 4, full house 6, four of a kind 10, straight flush 15, royal flush 25.", "The difference in royalties is paid, whoever wins the rows.",
  "Fantasyland: with queens or better in front, without a foul, you get all your cards at once in your next open-face hand and set them hidden. 14 cards with queens, 15 with kings, 16 with aces, 17 with three of a kind.",
  "You stay there, with 14 cards, with three of a kind in front or four of a kind or better in the back.", "Jokers, if they are in: two. Each is the best card for its row without a foul, but none that the row has already. No five of a kind.",
  "Out of time: your cards are set for you, without a foul if there is a way.", "What your stack does not cover comes from your bankroll and counts as bought in. No rake, no side games."];
/** What the five cards of SOHE with seven are a hand of, when that is a game with a name. */
const fiveOf = (id) => { const r = recipeOf(id), five = r?.cards === "sohe5" && keyOf({ ...r, cards: "omaha5", parts: r.parts.filter((p) => p !== "holdem") }); return five && FACTS[five] ? five : null; };
/** The rest of the rules of a game with a name, below what the page says of it anyway. */
export function told(game) {
  if (RULES[game]) return RULES[game];
  if (game === "ofc") return OPEN;
  const five = FACTS[game] && fiveOf(game);
  if (!five) return null;
  const parts = splitOf(five).slice(1);
  return ["Everybody splits at the same time.", ...(parts.includes("draw") ? ["You draw to your five for Omaha. The two for Hold'em stay.", ...DRAW] : []), ...(parts.includes("blackjack") ? [BUST] : []), ...(parts.includes("draw") ? [REUSE("4 players or more")] : [])];
}
/** The one or two lines that make a game different from what somebody knows, for the first time they are dealt it. Hold'em needs none. Short ones: on a small phone they stand beside a seat. */
const TWO = "Your hand is exactly two of your own cards and three from the board.", BOARD2 = "Best five of your two cards and the board win.";
const BIDS = ["Cards lie open in the middle, one more than there are players.", "Everybody bids in secret, at the same time, to pick first."], HALVES = "Half the pot goes to the best Omaha hand.", THIRDS = "The pot is split in three.";
const LOWS = ["Half the pot goes to the best hand, half to the best low.", "A low is five different cards, none above an eight. Aces are low."];
const FIRST = { teamplo: ["The player across from you is your partner.", "One of you bets before the flop and on the turn, the other on flop and river."], plo8: LOWS, bigo: LOWS,
  irish: ["After the flop bet you throw two cards away, face down.", BOARD2], pineapple: ["After the flop bet you throw one card away, face down.", BOARD2], auction: BIDS, auctionplo: BIDS, auctionbacc: BIDS,
  crayfish: ["Each die takes out the board card with its number, from the left. 6: none.", TWO], plo: [TWO, POT], plo5: [TWO, POT], plo6: [TWO, POT], sohe: ["After the first bet you split: two cards for Hold'em, four for Omaha."],
  tictac: [TWO, "The three are one line: a row, a column or a diagonal."], tesseract: [TWO, "The three lie side by side: across, down or diagonally."],
  drawmaha: [HALVES, "The other half goes to the best five cards in hand, without the board."], drawmaha49: [HALVES, "The other half goes to the most points in hand."], pass49: ["After the first bet you pass three cards to one other player, face down.", "A third each: the best Omaha hand, the most points, the fewest."],
  omahabac: ["Your best Omaha hand wins half the pot.", "Your other three cards play baccarat for the other half."], omahajack: ["Your best Omaha hand wins half the pot.", "Your other three cards play blackjack for the other half."],
  drawmabacc: [THIRDS, "The three cards your Omaha hand does not use play baccarat."], drawmajack: [THIRDS, "The three cards your Omaha hand does not use play blackjack."], tictacbacc: [THIRDS, "The three cards your Omaha hand does not use play baccarat."] };
/** The same in a round with a bank: what surprises people. */
const SHORT = "Who loses more than their chips pays the rest from the bankroll.";
const BANK_FIRST = { blackjack: ["Blackjack pays 3 to 2. The bank stands on every 17.", SHORT], baccarat: ["Banker wins pay 95 for 100. A tie gives your bet back.", SHORT] };
export function firstLines(game) {
  if (game === "ofc") return null; // ofc.js says it below the cards
  if (BANK_FIRST[game]) return BANK_FIRST[game];
  const own = !FACTS[game] && recipeOf(game), five = !own && !FIRST[game] && fiveOf(game);
  if (five) return [`Two cards are for Hold'em, five for ${gameName(five)}.`, `The pot is split in ${["three", "four"][splitOf(five).length - 2]} equal parts.`];
  return own ? [sentenceOf(own).split(". ")[0].replace(/\.?$/, "."), potOf(own)] : FIRST[game];
}

const ENOUGH = "Every bet is paid in full. What a stack does not cover, the bank's too, comes from the bankroll and counts as bought in.";
/** What the button may deal instead, as the bank: house.js. */
const ASIDE = "Side bets, if the bank allows them: only with a bet, each up to a fifth of the max bet, paid at the end of the round. They are even: neither you nor the bank gains by them.";
const BANK = { // first what differs from a casino, or surprises, then how it is played
  "blackjack": ["Blackjack, an ace and a ten on the first two cards, pays 3 to 2. Other wins pay 1 to 1.", "The bank stands on every 17, also with an ace as 11. It looks for a blackjack first.", "Two packs, shuffled for every round.",
    "Double: twice the bet for one more card, on any first two cards, also after a split.", "Split: two cards of the same worth become two hands, once. Split aces are played on. 21 after a split is no blackjack.", "No insurance, no surrender. On equal totals the bet comes back.", ENOUGH,
    "The bank sets the max bet. Everybody else bets up to that within 20 seconds, or not, in even amounts.", "Get closer to 21 than the bank, without going over. Aces count 1 or 11, pictures 10.",
    "With perfect play the bank keeps 0.06 % of your bet, by feel about 1 %.", "Book makes the best move by these rules."],
  "baccarat": ["Player pays 1 to 1. Banker pays 95 for 100: the bank keeps 5 % of a win as commission.", "What Banker pays is rounded down to a whole chip or cent, but is at least 1. Bets of 20, 40, 60 and so on lose nothing.", "On a tie, bets on Player and Banker come back. A bet on the tie pays 8 to 1.", "One pack, shuffled for every round.", ENOUGH,
    "The bank sets the max bet. The tie can have a lower one.", "Bet up to that, once, on Player, Banker or a tie. You play no cards yourself.", "Aces count 1, tens and pictures 0. Only the last digit of the total counts. 9 is the best.",
    "Both hands get two cards. With 8 or 9 on either side, that is all.", "Otherwise the player draws a third card on 0 to 5, and the banker by the usual fixed rules.", "On average the bank keeps 1.0 % of a bet on Banker, 1.3 % on Player and 15.7 % on the tie."],
};
/** And with side bets on at this table. */
const SIDE_BETS = {
  "blackjack": [ASIDE, "Perfect Pairs: your first two cards have the same rank. Pays 12 to 1, and 24 to 1 for the same card twice.",
    "21+3: your first two cards and the bank's open one together. A flush pays 9 to 1, a straight 10, three of a kind 14 and a straight flush 19."],
  "baccarat": [ASIDE, "Player pair and Banker pair: the first two cards of that side have the same rank. Pays 16 to 1. A ten and a king are no pair."],
};
const BOMB = ["Everybody puts in the same amount. There are no blinds.", "Nobody bets before the first board cards."];

const ANY = ["Always Pot Limit Hold'em, whatever game was picked. The best five of all your cards and the board count.", "Nobody bets before the flop."];
const UNEVEN = ["Nobody has to match a bigger number. Who is still in plays for all of it.", "With too few chips for your number you put in what you have, and win no more than that from each."];
/** Bombs in which everybody's die says something: the setting bomb_dice. */
const DICED = {
  both: ["Everybody's die is thrown at once, before the deal.", "Your number is how many big blinds you put in, and how many cards you get.", ...UNEVEN, ...ANY],
  pay: ["Everybody's die is thrown at once, before the deal.", "Your number is how many big blinds you put in.", ...UNEVEN, "Always pot limit, also in a game without a limit.", BOMB[1]],
  cards: ["Everybody puts in the same amount. Then everybody's die is thrown at once.", "Your number is how many cards you get.", ...ANY],
};

const DOUBLED = ["Two boards are dealt together. Each part of the pot that needs the board is halved between them.",
  "What needs no board, like five cards in hand, is one part as always.", "In Tic Tac Tomaha and Tic Tac Drawmabacc two squares lie side by side. A line is always in one of them.", "It is never run twice. Tic Tac Tesseract, SOHE Drawmaha and SOHE Drawmabacc have no double board."];
const STRADDLE = ["The player left of the big blind may put in twice the big blind before the cards are dealt.", "They act last before the flop. The first raise is to at least twice the straddle.",
  "Turn it on ahead: Settings, You, Straddle when I can.", "Not with two players, and not in a bomb pot."];

const ROLL = ["On the river, if your call or fold would end the hand, you may let a number decide. Say how likely the call is and press Roll.",
  "This opens the hands of everybody still in, and nobody is asked first. Folded hands stay closed.", "Then the number, from 1 to 100, comes for all to see."];

const SIDES = {
  "bounty_card": ["Bounty card", ["One card is named before each hand. Win with it in your hand and everybody else dealt in pays you this. For half of the pot it is half, and so on.",
    "The card must be seen: if everybody folded, press Show before the next deal. Thrown away it does not count.", "It stays in the deck, so nobody may have it. What your stack does not cover comes from your bankroll. Not in flips or rounds with a bank."]],
  "hot_streak": ["Hot streak", ["Win three hands in a row and everybody else dealt in pays you this. The fourth pays twice as much, the fifth three times, and so on.",
    "Who gets more than half of the main pot wins the hand. If nobody does and you get a part of it, your streak waits. Get nothing, or see somebody else win the hand, and it is over.", "It is also over when you leave the table. What your stack does not cover comes from your bankroll. Flips and rounds with a bank do not count."]],
  "red_black": ["Red or black", ["Before the flop, tap the empty board (or press Shift R) and pick red or black. Once a hand, also when it is not your turn. With Every hand on, your colour goes in at each deal, in bomb pots too, until you turn it off the same way or the price changes.",
    "The colour of most of the flop's three cards wins: hearts and diamonds are red, spades and clubs black, also with four suit colours. Winners share what the others pay. Odd chips go one by one to the winners left of the button.", "Everybody sees your pick at once, and folding keeps it. With no flop, or nobody on the other side, nobody pays.",
    "Paid when the hand is over, never from the pot. What your stack does not cover comes from your bankroll, never past your limit.", "With two boards, or run twice, the first flop counts: the top one. Not once everybody is all in, not in the Tic Tac games, Crayfish or a flip, and in a bomb pot only if you choose cards before the flop."]],
  "stand": ["Stand-up", ["Everybody dealt in starts standing. Win the biggest share of the main pot to sit down.", "All parts, boards and runs count together, side pots do not. If some win as much, they all sit down, unless nobody would be left standing.", "The last one standing pays this to each other player. Then a new round starts.",]],
  "squid": ["Squid", ["Each hand has one squid. Win more than half of the main pot to get it. You can win many.", "All parts, boards and runs count together, side pots do not. With exactly half it stays, and the next hand is for one more.", "The host sets how many a round has, or it is two more than players.", "The round ends when all are gone, or when only one player has none. Everybody without one pays every other player this much for each of their squids. Then a new round starts.", "If everybody has one by then, nobody pays."]],
};
const RAKE = ["When a hand ends, this part of the pot goes to nobody at the table. It is taken before the pot is split.", "The cap is for the whole hand, with all side pots, boards and runs. It is rounded down.",
  "No flop, no rake. A bet that nobody called is not counted.", "Not in a flip, and not from the side games or a round with a bank.", "The ledger has a line for it."];
const ROUND = ["Three players or more. Who comes later waits for the next round. Sitting out, you stay in it.", "What your stack does not cover comes from your bankroll, also past your limit.", "If you leave before you have won, it costs you the most that anybody can lose in the round.", "Flips do not count."];

const suit = { s: "\u2660", h: "\u2665", d: "\u2666", c: "\u2663" };
const mini = (c, dim) => el("b", { class: `${c[1]}${dim ? " dim" : ""}` }, c[0] === "T" ? "10" : c[0], el("i", {}, suit[c[1]]));
const minis = (text, square = "") => el("div", { class: `mini ${square}` }, cardsOf(text).map((c) => mini(c)));

const ranOut = (id) => { const p = [2, 3, 4, 5, 6].find((p) => runsShort(id, p)); return p ? el("p", { class: "legend" }, REUSE(`${p} players or more`)) : ""; };

/** "4 cards, bet, flop, bet, turn, bet, river, bet. No limit." */
export const order = (g, limit) => {
  const all = g.steps.split(" ").flatMap((s) => [stepName(s, g), ...(STEPS[s][1] ? ["bet"] : [])]).map((x, i) => (i ? x[0].toLowerCase() + x.slice(1) : x)).join(", ");
  return `${all}. ${limit === "pot" ? POT : "No limit."}`;
};
/** The order of the hand, and one example for each part of the pot. */
function shown(id) {
  const g = FACTS[id];
  if (!g?.ex) return [];
  const { you, out, board, use } = g.ex, n = g.parts.length, hand = minis(you);
  if (out) hand.append(mini(out, true));
  return [el("p", { class: "order" }, order(g, recipeOf(id).limit)), el("h3", {}, "Example"), el("div", { class: "ex" }, el("div", {}, hand, "You"), g.ex.mate ? el("div", {}, minis(g.ex.mate), "Partner") : "", el("div", {}, minis(board, g.board), "Board")),
    ...use.map(([own, common, made], k) => el("div", { class: "part" }, el("p", {}, el("b", {}, n > 1 && el("i", {}, `1/${n}`), partName(id, k)), el("span", {}, made)), el("small", {}, PART[g.parts[k]][1]),
      el("div", { class: "use" }, minis(own), common && "+", common && minis(common))))];
}

/** A game that somebody put together: the same without example cards. */
function made(r) {
  const g = factsOf(r), n = r.parts.length;
  return [el("p", { class: "kin" }, sentenceOf(r)), el("p", { class: "order" }, order(g, r.limit)), ranOut(keyOf(r)), r.steps.includes("pass") && el("p", { class: "legend" }, PASSING),
    ...g.parts.map((k, i) => el("div", { class: "part" }, el("p", {}, el("b", {}, n > 1 && el("i", {}, `1/${n}`), LABEL[r.parts[i]])), el("small", {}, PART[k][1])))];
}

/** What showRules needs of a state: the games on the list and what else is on at this table. */
export const rulesOf = (s) => {
  const t = s.table, drawn = t.choice === "random";
  return { games: t.games, banks: [...(t.house ? Object.keys(BANK) : []), ...(t.ofc !== "off" || s.ofc ? ["ofc"] : [])], bomb: (drawn ? t.draw !== "game" : t.bomb > 0) || s.hand?.bomb, straddle: t.straddle, table: { ...t, bomb_dice: s.hand?.by_dice?.kind || t.bomb_dice, double: (drawn ? ["all", "double_bombs"].includes(t.draw) : t.double) || s.hand?.double } };
};

let shownRules = 0;
/** The rules of one game, and from there of the others. games, banks: what can be opened from it. table: what is on at the table, `all` for a table that is still to be made.
    left(): seconds, deal(id): from the question to the button, which goes on behind it. Without `open` it starts with the list. */
export function showRules({ open, games, banks = [], table = {}, bomb, straddle, left, deal, can = () => false }) {
  const one = `rules${++shownRules}`; // one open at a time, in this dialog: the last one may still be closing
  const item = (title, lines, on) => el("details", { name: one, open: on }, el("summary", {}, title), el("ul", {}, lines.map((x) => el("li", {}, x))));
  const side = (id, n) => !!n && item(SIDES[id][0] + (n > 0 && n !== true ? `, ${num(n)}` : ""), [...SIDES[id][1], ...(["stand", "squid"].includes(id) ? ROUND : [])], false);
  const agree = ["Each side game starts once everybody who plays has said yes to what it costs.", "To stop, press Not in under Games. It then stops for everybody after the round or the hand.", "Another amount or number asks everybody again."];
  const more = () => [bomb && item("Bomb pot", BOMB, false), bomb && (DICED[table.bomb_dice] || table.all) && item("Dice bomb", DICED[table.bomb_dice] || DICED.both, false), (table.double || table.all) && item("Double board", DOUBLED, false), straddle && item("Straddle", STRADDLE, false), (table.all || table.roll === "ask") && item("Roll for it", ROLL, false), (table.all || table.rake > 0) && item(`Rake${table.rake ? `, ${rakeLine(table)}` : ""}`, RAKE, false),
    side("bounty_card", table.bounty_card || table.all), side("hot_streak", table.hot_streak || table.all), side("red_black", table.red_black ? table.red_black_amount : table.all), side("stand", table.side === "stand" && table.side_amount || table.all), side("squid", table.side === "squid" && table.side_amount || table.all), (table.all || table.side !== "off" && table.side || table.bounty_card || table.hot_streak) && item("Being in", agree, false)].filter(Boolean);
  const box = el("div", { class: "rules" }), d = dialog("Rules", box), title = d.querySelector("h2"), head = el("div", { class: "ruled" }), lines = (id) => told(id) || BANK[id] && [...BANK[id], ...(table.side_bets || table.all ? SIDE_BETS[id] : [])];
  d.classList.add("page");
  title.replaceWith(head);
  head.append(title);
  const list = mountList({ pick: (id) => page(id) }), others = el("details", { name: one }, el("summary", {}, "Other games"), list.filter, list.node);
  let now = null;
  function page(id) {
    const own = id && !lines(id) && recipeOf(id);
    if (id && !lines(id) && !own) return page(null); // no game that can be explained here
    now = id;
    title.textContent = own ? nameOf(own) : id ? gameName(id) : "Rules";
    head.replaceChildren(title, id && !BANK[id] && id !== "ofc" ? starButton(id) : "");
    list.draw({ games, banks, on: id });
    others.open = !id || !deal && !!FACTS[id]?.ex; // two presses to any rule
    const text = id && !own && lines(id).length > 0 && item(FACTS[id]?.ex ? "More rules" : "All the rules", lines(id), !FACTS[id]?.ex);
    box.replaceChildren(...(own ? made(own) : id ? [el("p", { class: "kin" }, BANK[id] ? "One round against the bank: the player with the button." : FACTS[id].kin), ...shown(id), text || ""] : []), ...(games.length + banks.length > 1 || !id ? [others] : []), ...more());
    if (id && deal) go.hidden = !can(id);
    if (id) go.textContent = `Deal ${own ? nameOf(own) : shortName(id)}`;
    d.scrollTop = 0;
  }
  const go = button("", () => { d.close(); deal(now); }, "btn red");
  if (deal) {
    const back = button("Back", () => d.close()), tick = () => { if (!d.isConnected) return clearInterval(timer); const s = left(); back.textContent = s === null ? "Back" : `Back, ${s} s`; }, timer = setInterval(tick, 250);
    d.lastChild.replaceWith(el("div", { class: "foot" }, back, go));
    tick();
  } else d.lastChild.classList.add("foot");
  page(open);
  return d;
}
