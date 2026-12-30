// What is new on the site, told once in each browser. Written by hand for every update, newest first, in the words one would use to a friend.
// An entry: {id, date, lines, host}: at most three short lines, and those only the host is told. tests/test_news.py holds the limits.
// A big one has `short`, the one line for a running game, and `parts` in place of lines: [heading, heading for the host or null, rows], a row [bold, rest, {rules, ask, on, off}].
// rules: games whose rules the bold words open. ask: what one press says in the chat. on(table): it is on already. off(table): not said here.
import { midway, wantsBet } from "./house.js";
import { showRules } from "./rules.js";
import { button, dialog, el, run } from "./panel.js";

const HOST = "host", PLAYERS = "players";
export const NEWS = [
  { id: "2026-12-29y", date: "December 29", lines: [
    "Craps as in Vegas: Come, Field, Hardways and All Small, Tall, All",
    "Every number says what it wins or loses you on the next roll",
    "All numbers, Same bets and full odds are one press each",
  ] },
  { id: "2026-12-29x", date: "December 29", lines: [
    "Dice bombs are pot limit now, also in Hold'em",
    "Turn off Every time I get the button and you are asked again",
  ] },
  { id: "2026-12-29w", date: "December 29", lines: [
    "Red or black: turn on Every hand and your colour stays in",
    "The table now sees each bet at once: who, which colour, how much",
    "Tap the empty board to take the other side",
  ] },
  { id: "2026-12-29v", date: "December 29", lines: [
    "A flip can be dealt on two boards, half the pot on each",
  ] },
  { id: "2026-12-29u", date: "December 29", lines: [
    "Hosts pick Hold'em, PLO or mixed, as a normal or a home game",
  ] },
  { id: "2026-12-29t", date: "December 29", lines: [
    "Open-face: the end is told row by row, until the points become chips",
  ] },
  { id: "2026-12-29s", date: "December 29", lines: [
    "New start page: one press for your seat, one to start like last time",
    "End or leave a table from the start page, also one that never started",
  ] },
  { id: "2026-12-29r", date: "December 29", lines: [
    "A limit you set for yourself no longer asks the host for anything",
    "With a seat you read the most each side game can cost you",
  ] },
  { id: "2026-12-29q", date: "December 29", lines: [
    "Omaha Hi-Lo: four cards, half the pot for the best low",
  ] },
  { id: "2026-12-29p", date: "December 29", lines: [
    "Open-face: tap a card then a box, or a box then a card",
    "In Fantasyland you see the other boards once yours is set",
    "Open-face: cards stay put at the end, Play again says what it plays",
  ] },
  { id: "2026-12-29o", date: "December 29", lines: [
    "When your turn comes, the menu you are in no longer moves",
  ], host: [
    "Tap a player, then Manage: Add gives exactly that many chips",
    "Time to act now stands under the blinds, before Advanced",
  ] },
  { id: "2026-12-29n", date: "December 29", lines: [
    "Stand-up: the biggest share of the main pot sits down, or all in a tie",
    "Stand-up and squid: a round is paid before a change or Off counts",
  ] },
  { id: "2026-12-29m", date: "December 29", lines: [
    "Your first hand of a game says in one line how it works",
    "Tic Tac: your best line is lit as soon as there is one",
  ] },
  { id: "2026-12-29l", date: "December 29", lines: [
    "Passed or thrown away the wrong card? Tap your cards to take it back",
    "Out of time while you pick a game? The one you pressed is dealt",
    "Flip again is there for all who were in it, up to 3 in a row",
  ] },
  { id: "2026-12-29k", date: "December 29", lines: [
    "Play with bots: pick how many, and poker or open-face",
  ] },
  { id: "2026-12-29j", date: "December 29", lines: [
    "Left the table? Your hands are still there: open the table's link",
  ] },
  { id: "2026-12-29i", date: "December 29", lines: [
    "Show a card during the hand: tap it, then Show it for free",
    "The whole table sees it at once, and you can't take it back",
    "Folded, or not your turn? Works too. So does naming a price",
  ], host: [
    "Pay to see cards is the switch for this too",
  ] },
  { id: "2026-12-29h", date: "December 29", lines: [
    "Fewer games to look through: what this table plays most is first",
    "The rest is under All games. A star keeps a game up front",
    "Hot streak: win no chips in a hand you are dealt, and it is over",
  ], host: [
    "All the games you have on are still on, and still drawn at random",
  ] },
  { id: "2026-12-29g", date: "December 29", lines: [
    "Sell a look: tap your card, name a price, all see it",
    "Red or black flop: tap the empty board and pick a colour",
    "Pick your next game, or mark your draw, ahead of time",
  ], host: [
    "Red or black is off: Settings, Host, Extras",
    "Pay to see cards also switches selling a look",
    "Deep stacks: raise the blinds with one press",
  ] },
  { id: "2026-12-29f", date: "December 29", short: "Team PLO, Big O and Irish, if the host has them on.", parts: [
    { title: "New games", rows: [
      ["Team PLO", "two against two, or three pairs, one of you decides", { rules: ["teamplo"] }],
      ["Big O", "five cards, and half the pot for the best low", { rules: ["bigo"] }],
      ["Irish", "four cards, and two of them go after the flop", { rules: ["irish"] }],
      ["Crapless craps", "beside the game, at the end of Games", { off: (t) => !t.craps }],
    ] },
    { title: "Making this better", rows: [
      ["The page counts", "what is pressed, never cards, words or amounts"],
      ["Rather not?", "Settings, You, Share how I use the page"],
    ] },
    { title: "New for hosts", for: HOST, rows: [
      ["The three games", "Settings, Host, Games tonight"],
      ["All games on before?", "Then these three are on already"],
      ["Craps", "off until you turn it on: Settings, Host, Craps"],
    ] },
  ] },
  { id: "2026-12-29d", date: "December 29", lines: [
    "Tap a seat, Challenge to open-face: a match in a tab of its own",
    "You two agree on what a point is worth, and on a stop loss",
    "On a new board, and without a poker game from the first page",
  ], host: [
    "Challenges can be switched off under Settings, Host, Open-face",
  ] },
  { id: "2026-12-29c", date: "December 29", lines: [
    "Baccarat: normal casino rules, 5% commission on Banker",
    "Passing games: see who passes to you, too",
    "Settle up: write down who already paid whom, any time",
  ], host: [
    "Let them flip: say yes to a flip without being in it",
    "A bank can take bigger bets in baccarat: Tie has its own max",
  ] },
  { id: "2026-12-29b", date: "December 29", lines: [
    "Open-face Chinese for 2 or 3 players, when you pick the game",
    "Fantasyland from queens up, and points go by the row",
  ], host: [
    "It is off at first: Settings, Host, Open-face Chinese",
    "What a point is worth and jokers are set there too",
  ] },
  { id: "2026-12-29", date: "December 29", short: "A line for a full table, and your seat back with one press.", parts: [
    { title: "", rows: [
      ["Table full?", "get in line, and you are asked when a seat opens"],
      ["Left tonight?", "take your seat again with one press, chips and all"],
      ["Pass 49", "who you pass to changes every hand", { rules: ["pass49"] }],
      ["Peeling", "the card stays in your hand until nearly all of it is open"],
      ["Good luck", "a new emote, for anybody who is all in"],
      ["Picked ahead?", "you can still change it just before the deal"],
      ["Blackjack and baccarat", "show their rules when you first play"],
    ] },
    { title: "New for hosts", for: HOST, rows: [
      ["Players", "move people in line up, or off the list"],
      ["Only watching?", "the table stays open all the same"],
    ] },
  ] },
  { id: "2026-12-28c", date: "December 28", short: "One more game, and the table says what you play for.", parts: [
    { title: "", rows: [
      ["Picking a game", "every game by name, and Build a game for your own mix"],
      ["Auction Drawmabacc", "bid for your fifth card", { rules: ["auctionbacc"] }],
      ["Baccarat", "the biggest bet on a side peels its cards", { off: (t) => !t.house }],
      ["The felt", "says what the pot is split into"],
      ["The original chips", "are back, and moving tables move once they are on"],
      ["Flips", "after one, players wait an orbit, the host does not"],
      ["Bigger than the pot?", "the first bet like that after pot limit asks"],
      ["Ledger", "a total, what is on the table, and watchers see it too"],
    ] },
    { title: "New for hosts", for: HOST, rows: [
      ["You stay the host", "also while you only watch, until you hand it on"],
      ["Any time you like", "to act and to pick: Settings, Host, Time to act"],
    ] },
  ] },
  { id: "2026-12-28b", date: "December 28", lines: [
    "Emotes and a profile picture, both under Chat",
    "All in? See your outs, and turn the river over yourself in big pots",
    "Heads up, tap a card of theirs and offer chips to see it",
  ], host: [
    "Simple, Home game or Everything: one press in Settings, Host",
    "Build your own game when you pick one, and dice bombs",
    "End the game when you are done, and everybody sees who pays whom",
  ] },
  { id: "2026-12-28", date: "December 28", short: "New games and more since last night.", parts: [
    { title: "New games", rows: [
      ["Auction Hold'em and Omaha", "bid for an open card", { rules: ["auction", "auctionplo"] }],
      ["Crayfish", "Omaha, but dice take board cards away", { rules: ["crayfish"] }],
      ["Omaha 49 Pass", "pass cards, then a three-way split", { rules: ["pass49"] }],
      ["Tic Tac Tesseract", "sixteen cards, any three in a line", { rules: ["tesseract"] }],
      ["SOHE Bacc, Jack, Draw", "split two and five", { rules: ["sobacc", "sojack", "sodraw", "sodrawbacc"] }],
      ["Blackjack, baccarat", "a bank waits 3 orbits", { rules: ["blackjack", "baccarat"], off: (t) => !t.house || t.house_wait !== 3 }],
      ["Two boards", "now in the Tic Tac games too", { rules: ["tictac", "tictacbacc"] }],
      ["A change of game", "is said large, and the i opens the rules"],
    ] },
    { title: "For you", rows: [
      ["Show a friend your cards", "tap a seat that folded", { off: (t) => !t.sweat }],
      ["Flip for a whole stack", "in any game: tap a seat"],
      ["Run it once or twice", "pick it once, in Settings", { off: (t) => t.run_twice === "off" }],
      ["Lost it all?", "Rebuy while the winner is still shown"],
      ["Leaving soon?", "Press Leave and say when"],
      ["Coming back later?", "You get the chips you left with"],
      ["Hand history", "filter for big pots or your hands"],
      ["Only watching", "press Leave, then stay and watch", { off: (t) => !t.watch }],
    ] },
    { title: "Ask the host for", for: PLAYERS, rows: [
      ["Bounty card", "win with it and everybody pays you", { ask: "Can we play with a bounty card?", on: (t) => t.bounty_card > 0 }],
      ["Hot streak", "win three in a row and get paid", { ask: "Can we play with hot streaks?", on: (t) => t.hot_streak > 0 }],
      ["Squid or stand-up", "win a hand, or pay at the end", { ask: "Can we play squid or stand-up?", on: (t) => t.side !== "off" }],
      ["Random games", "a surprise game each time", { ask: "Can we play random games?", on: (t) => t.choice === "random" }],
      ["Last round", "so everybody knows when it ends", { ask: "Can we play a last round?" }],
    ] },
    { title: "For your table", for: HOST, rows: [
      ["Credit line", "friends buy in again without asking you"],
      ["Bounty card", "extra chips for winning with one card"],
      ["Hot streak", "extra chips from the third win in a row"],
      ["Squid, stand-up", "win a hand, or pay at the end"],
      ["Random games", "for everybody, or only two-board bombs"],
      ["Bank again after", "3 orbits, or as you like", { off: (t) => !t.house }],
      ["Rake", "a percent of the pot, with a cap"],
      ["Last round", "a few more hands, then Settle up"],
    ], note: "All in Settings, Host." },
  ] },
];
const HOLD = "poker.news", KEEP = 6; // in this browser: the newest entry that was seen. How many entries the list shows
const newest = NEWS[0], asked = new Set();

/** null: nothing kept here yet. "~" is after every id: nothing is told where it could not be remembered, nor to a test that did not ask. */
function seen() {
  try { return localStorage.getItem(HOLD) ?? (navigator.webdriver ? "~" : null); } catch { return "~"; }
}
const remember = () => { try { localStorage.setItem(HOLD, newest.id); } catch { /* blocked */ } };

function partsOf(entry, host) {
  if (entry.parts) return entry.parts.filter((p) => !p.for || (p.for === HOST) === host);
  return [{ rows: entry.lines.map((x) => ["", x]) }, ...(host && entry.host?.length ? [{ title: "New for hosts", rows: entry.host.map((x) => ["", x]) }] : [])];
}

/** The list, from Settings or by itself. */
export function showNews(s, send) {
  const host = s.you.can.includes("settings"), t = s.table;
  const row = ([bold, rest, o = {}]) => {
    if (o.off?.(t)) return null;
    const name = !bold ? "" : o.rules ? el("button", { type: "button", class: "link", title: "Rules", onclick: () => showRules({ games: o.rules, open: o.rules[0] }) }, bold) : el("b", {}, bold);
    const ask = o.ask && !s.you.watching && (o.on?.(t) || asked.has(o.ask) ? el("small", {}, asked.has(o.ask) ? "Asked" : "On") : el("button", { type: "button", class: "btn small", "aria-label": `Ask for it in the chat: ${bold}`,
      onclick: async (e) => { const b = e.currentTarget; if (await run(send("chat", { text: o.ask }), b, "Asked in the chat.")) { asked.add(o.ask); b.textContent = "Asked"; b.disabled = true; } } }, "Ask"));
    return el("li", {}, el("span", {}, name, bold && (bold.endsWith("?") ? " " : ": "), rest), ask);
  };
  const all = NEWS.slice(0, KEEP).map((entry) => el("section", {}, NEWS.length > 1 && el("p", { class: "note" }, entry.date),
    partsOf(entry, host).map((p) => el("div", {}, p.title && el("h3", {}, p.title), el("ul", {}, p.rows.map(row).filter(Boolean)), p.note && el("p", { class: "note" }, p.note)))));
  const ok = el("button", { class: "btn white wide", autofocus: true }, "Got it");
  const d = dialog("What's new", el("div", { class: "all", tabindex: "0", role: "region", "aria-label": "What's new" }, all), el("form", { method: "dialog" }, ok));
  d.classList.add("news");
  d.querySelector(".all").scrollTop = 0;
  d.addEventListener("close", () => { if (!d.late) remember(); });
  return d;
}

/** Tells it by itself: the whole list while the table waits, else a line where the notices are, when you have nothing to decide. busy(): something else is open. */
export function mountNews(send, { busy, redraw }) {
  let list = null, line = 0, gone = false, timer = 0;
  if (seen() === null && !newest.parts) remember(); // never been here: nothing is new to them
  const fresh = () => !gone && (seen() ?? "") < newest.id;
  const done = () => { remember(); redraw(); };
  return {
    update(s) {
      if (list?.isConnected) { // your turn goes first. It is told again later
        if (s.legal || s.house?.legal || s.ofc?.mine?.now || wantsBet(s) || s.choosing?.yours) { list.late = true; for (const d of document.querySelectorAll("dialog.news, dialog:has(> .rules)")) d.close(); redraw(); }
      } else if (fresh() && !line && !s.table.practice && !midway(s) && s.table.status !== "playing" && !busy()) (list = showNews(s, send)).addEventListener("close", redraw);
    },
    /** For the notices: [key, words, actions] or null. */
    line(s) {
      if (!fresh() || list?.isConnected || s.table.practice || s.table.status !== "playing" || s.legal || s.hand && !s.hand.done && s.hand.players.some((p) => p.person === s.you.id && !p.folded) || s.choosing?.yours || wantsBet(s)) return null;
      if (!line) { line = Date.now(); if (!newest.parts) timer = setTimeout(() => { gone = true; done(); }, 15_000); } // a small one goes by itself
      return { key: "news", words: newest.parts ? newest.short : `New: ${newest.lines[0]}`, actions: [["Got it", done], ["What's new", () => { list = showNews(s, send); list.addEventListener("close", redraw); redraw(); }, "white"]] };
    },
    destroy: () => clearTimeout(timer),
  };
}
