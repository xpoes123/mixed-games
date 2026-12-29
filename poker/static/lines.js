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

/** What a preset (GET /api/presets) turns at a table with the settings `t`: the keys to send. Nothing: it is that already. Where the host chose more than on and off, an amount say, only on and off count. */
export function turns({ presets, off }, id, t) {
  const alike = (k, a, b) => (k === "games" ? same([...a].sort(), [...b].sort()) : same(a, b) || k in off && a !== off[k] && b !== off[k]);
  return Object.fromEntries(Object.entries(presets[id].settings).filter(([k, v]) => !alike(k, t[k], v)));
}
/** The preset a table has, or undefined: put together by the host. By what is on, not by the list of games: that has a line of its own, so any list goes with any preset. */
export const presetOf = (data, t) => Object.keys(data.presets).find((id) => Object.keys(turns(data, id, t)).every((k) => k === "games"));
