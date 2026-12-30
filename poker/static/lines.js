// What the lines of the host's settings say, and which of them a page changed. No page here, so tests can ask it.
import { extras, onePick, short } from "./extras.js";
import { num, rakeLine } from "./money.js";

/** The settings as they will be with the next hand: those of now, and over them what already waits. Only the host is told what waits. */
export const coming = (s) => ({ ...s.table, ...s.next_settings });
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
/** Does one of these still wait for the next hand? */
export const waits = (s, keys) => keys.some((k) => k in (s.next_settings || {}) && !same(s.next_settings[k], s.table[k]));
/** And only for the end of the round of stand-up or squid that runs, which is paid out first. */
export const SIDE_KEYS = ["side", "side_amount", "squids"];
export const waitsRound = (s) => !!s.round && waits(s, SIDE_KEYS);
/** Of `keys` those that are no longer as the page showed them first. Nothing else is sent, so two pages never undo each other. */
export const changed = (before, after, keys) => Object.fromEntries(keys.filter((k) => !same(before[k], after[k])).map((k) => [k, after[k]]));

const secs = (n) => (n >= 60 && n % 60 === 0 ? `${n / 60} min` : `${n} s`);
const chips = (n) => (n ? num(n) : "Off");
const EXTRA = ["side", "bounty_card", "hot_streak", "red_black", "flips"]; // what has its place on the page Extras
/** What a point of open-face is worth unless the host says so, as _ofc_worth in poker/ofc.py. */
export const halfBlind = (t) => Math.max(1, Math.floor(t.stakes.big_blind / 2));
const HANDS = (n) => (n > 1 ? `${n} hands` : "hand");

/** t: coming(state). all: how many games there are. name: the short name of a game. */
export function says(t, all, name) {
  const many = t.games.length > 1;
  return {
    games: many ? `${t.games.length} of ${all}` : name(t.games[0]),
    who: { off: many ? `In order, every ${HANDS(t.rotate_every)}` : "In order", random: many ? `Random, every ${HANDS(t.rotate_every)}` : "Random", hand: "The button, every hand", orbit: "The button, once around" }[t.choice],
    bomb: t.bomb ? `${num(Math.round(t.bomb * t.stakes.big_blind))} each` : "Off",
    blinds: `${num(t.stakes.small_blind)}/${num(t.stakes.big_blind)}`,
    time: (t.act_seconds === null ? "No limit" : `${secs(t.act_seconds)}, ${t.bank_seconds ? `bank ${secs(t.bank_seconds)}` : "no bank"}`) + (["hand", "orbit"].includes(t.choice) ? `, pick ${t.pick_seconds === null ? "no limit" : secs(t.pick_seconds)}` : ""),
    credit: chips(t.credit),
    rake: t.rake ? rakeLine(t) : "Off",
    extras: short(extras(t).filter((x) => EXTRA.includes(x.key))) || "None",
    buyin: t.buy_min && t.buy_max ? `${num(t.buy_min)} to ${num(t.buy_max)}` : t.buy_min ? `${num(t.buy_min)} or more` : t.buy_max ? `Up to ${num(t.buy_max)}` : "Any amount",
    ofc: num(t.ofc_point || halfBlind(t)),
    card: chips(t.bounty_card), streak: chips(t.hot_streak), colours: t.red_black ? num(t.red_black_amount || onePick(t)) : "Off",
    side: { off: "Off", stand: `Stand-up, ${num(t.side_amount)}`, squid: `Squid, ${num(t.side_amount)}` }[t.side],
    name: t.title,
  };
}

// ----- kinds of table (GET /api/presets): one choice of games and one of the table, "holdem_normal", "mixed_home" and so on -----
const ONE = { nlhe: "holdem", plo: "plo" }, PAIR = (games, table) => `${games}_${table}`;
const alike = (off, k, a, b) => (k === "games" ? same([...a].sort(), [...b].sort()) : same(a, b) || k in off && a !== off[k] && b !== off[k]);
/** The choice of games that a list is. Any list that is not only Hold'em or only PLO is mixed games: which ones has a line of its own. */
export const gamesOf = (t) => (t.games.length === 1 && ONE[t.games[0]]) || "mixed";
/** What the kind `id` turns at a table with the settings `t`: the keys to send. Nothing: it is that already. Where the host chose more than on and off, an amount say, only on and off count. */
export function turns({ presets, off }, id, t) {
  return Object.fromEntries(Object.entries(presets[id].settings).filter(([k, v]) => !alike(off, k, t[k], v)));
}
const other = (data, id, t) => Object.keys(turns(data, id, t)).filter((k) => k !== "games"); // the list of games never makes a table Custom
/** Which kind a table is: {games, table, off}. `table` is missing when the host put it together ("Custom"), `near` is the one it is closest to, and `off` what differs from that. */
export function kindOf(data, t) {
  const games = gamesOf(t), [near, differs] = Object.keys(data.tables).map((x) => [x, other(data, PAIR(games, x), t)]).reduce((a, b) => (b[1].length < a[1].length ? b : a));
  return { games, near, differs, table: differs.length ? undefined : near };
}
/** What pressing one of the choices changes: {games: id} or {table: id}. The other choice stays, and so does what the host set by hand, unless it is what the press is about. */
export function pressed(data, t, to) {
  const now = kindOf(data, t), set = (id) => data.presets[id].settings;
  if (to.table) { // everything as it is there. A list of games of the host's own stays
    const all = turns(data, PAIR(now.games, to.table), t);
    if (Object.keys(data.tables).every((x) => !alike(data.off, "games", set(PAIR(now.games, x)).games, t.games))) delete all.games;
    return all;
  }
  const from = set(PAIR(now.games, now.near)), will = set(PAIR(to.games, now.near)), mixed = set(PAIR("mixed", "home")), single = set(PAIR(to.games, "home"));
  // To one game: nothing that only makes sense with more of them stays on. To another choice: what the two differ in.
  const about = Object.keys(will).filter((k) => k === "games" || !alike(data.off, k, from[k], will[k]) || to.games !== "mixed" && now.games === "mixed" && !alike(data.off, k, mixed[k], single[k]));
  return Object.fromEntries(about.filter((k) => !alike(data.off, k, t[k], will[k])).map((k) => [k, will[k]]));
}

// ----- the switches and menus: what they are called and what they can be, for the settings and for the page of a new table -----
/** key: [name, on, off] */
export const SWITCHES = {
  double: ["Double board", true, false], house: ["Blackjack and baccarat", true, false], openface: ["Challenges to open-face beside the game", true, false], craps: ["Craps beside the game", true, false], side_bets: ["The bank may allow side bets", true, false],
  run_twice: ["Run it twice", "ask", "off"], straddle: ["Straddles", true, false], roll: ["Roll for the last call", "ask", "off"], throws: ["Emotes, pictures, throwing things", true, false], sweat: ["Show cards to who has folded", true, false],
  pay_to_see: ["Pay to see cards", true, false], ofc_jokers: ["Two jokers in open-face", true, false], watch: ["Let people watch", true, false],
};
/** key: [name, [value, word]...] */
export const MENUS = {
  bomb_dice: ["Dice bombs", ["off", "Off"], ["both", "Chips and cards"], ["pay", "Chips"], ["cards", "Cards"]], peel: ["Peel cards", ["off", "Off"], ["big", "Big pots"], ["any", "Any pot"]], build: ["Build a game", ["off", "Off"], ["host", "Host only"], ["all", "Players can build too"]],
  house_wait: ["Bank again for the same player", [0, "Any time"], [2, "After 2 orbits"], [3, "After 3 orbits"], [5, "After 5 orbits"]], ofc: ["Open-face Chinese", ["off", "Off"], ["on", "May be picked"], ["only", "Every hand"]],
};

// ----- which lines are there without "Advanced" -----
/** The lines that come and go, in their order: what is on, or counts because of the games. Blinds, Buy-in and Time to act are always there. */
const CAN = { // key: does it do anything now?
  games: (t) => gamesOf(t) === "mixed", who: (t) => t.games.length > 1 || t.choice !== "off",
  extras: (t) => EXTRA.some((k) => t[k] && t[k] !== "off"),
  bomb: (t) => !!t.bomb && bombs(t), bomb_dice: (t) => !!t.bomb && bombs(t) && t.bomb_dice !== "off", double: (t) => t.double && t.choice !== "random",
  house: (t) => t.house && picks(t), side_bets: (t) => t.side_bets && t.house && picks(t), ofc: (t) => t.ofc !== "off", ofc_jokers: (t) => t.ofc_jokers && t.ofc !== "off", straddle: (t) => t.straddle,
  openface: (t) => t.openface, craps: (t) => t.craps, build: (t) => t.build !== "off", peel: (t) => t.peel !== "off", roll: (t) => t.roll !== "off", pay_to_see: (t) => t.pay_to_see,
  credit: (t) => !!t.credit, rake: (t) => !!t.rake, lock: (t) => !!t.locked,
};
/** At every table unless the host says no, so they have a line only then. */
const USUAL = ["run_twice", "sweat", "throws"];
const picks = (t) => t.choice === "hand" || t.choice === "orbit", bombs = (t) => picks(t) || t.choice === "random" && t.draw !== "game";
export const LINES = [...Object.keys(CAN), ...USUAL];
/** Those to show at a table with the settings `t`. `differs`: see kindOf; what makes a table Custom shows too, also when it is off. */
export function relevant(t, differs = []) {
  const line = (k) => (EXTRA.includes(k) ? "extras" : k === "choice" ? "who" : k), more = differs.map(line);
  return LINES.filter((k) => CAN[k]?.(t) || more.includes(k));
}
