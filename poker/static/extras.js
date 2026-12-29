// What else is on at a table: its names and what it costs, for the line under the game's name, for "On tonight", and for the notice when the host changes something.
// No page here, so tests can ask it.
import { AUTO, num, rakeLine } from "./money.js";

const pot = (t) => num(Math.round(t.bomb * t.stakes.big_blind));
/** What a pick of red or black costs unless the host says so, as _red_black_worth in poker/redblack.py. */
export const onePick = (t) => t.stakes.big_blind || 2 * t.stakes.small_bet;
const dealer = (t) => t.choice === "hand" || t.choice === "orbit";

const DICE = { pay: "Everybody's die says how many big blinds they put in.", cards: "Everybody's die says how many cards they get.", both: "Everybody's die says how many big blinds they put in and how many cards they get." };
/** Everything that is on: [{key, name, price, says}]. `paid`: it costs chips outside the pot, `game`: which side game it is, as the server calls it. `n`: how many play, for the most one can lose. */
export function extras(t, n = 6) {
  const all = Math.max(3, n), most = (x) => ` Most you can lose: ${num(x)} a round.`;
  return [
    t.side === "squid" && { key: "side", game: "squid", paid: true, name: "Squid", price: `${num(t.side_amount)} each`, says: `Win a pot to get a squid. Who has none at the end pays for each.${most(t.side_amount * (t.squids || all + AUTO))}` },
    t.side === "stand" && { key: "side", game: "stand", paid: true, name: "Stand-up", price: `${num(t.side_amount)} each`, says: `Win the most chips in a hand to sit down. The last one standing pays everybody.${most(t.side_amount * (all - 1))}` },
    t.bounty_card && { key: "bounty_card", game: "card", paid: true, name: "Bounty card", price: `${num(t.bounty_card)} each`, says: `Win with the card named before the hand, and each player pays you. Most you can lose: ${num(t.bounty_card)} a hand.` },
    t.hot_streak && { key: "hot_streak", game: "streak", paid: true, name: "Hot streak", price: `${num(t.hot_streak)} each`, says: "From each player for the third win in a row. The fourth costs twice as much, and so on, so there is no most." },
    t.red_black && { key: "red_black", name: "Red or black", price: `${num(t.red_black_amount || onePick(t))} a pick`, says: "Only if you like: tap the empty board before the flop and pick the colour most of it will have." },
    t.rake && { key: "rake", paid: true, name: "Rake", price: rakeLine(t), says: "A part of each pot that nobody at the table gets." },
    t.bomb && t.choice !== "off" && !(t.choice === "random" && t.draw === "game") && { key: "bomb", name: "Bomb pots", price: `${pot(t)} each`, says: `${dealer(t) ? "The button may ask for one. " : ""}Everybody puts this in, and betting starts on the flop.` },
    t.bomb && t.bomb_dice !== "off" && t.choice !== "off" && !(t.choice === "random" && t.draw === "game") && { key: "bomb_dice", name: "Dice bombs", price: "", says: DICE[t.bomb_dice] },
    t.double && t.choice !== "random" && { key: "double", name: "Double board", price: "", says: `${dealer(t) ? "The button may ask for it. " : ""}Half the pot on each board.` },
    t.house && dealer(t) && { key: "house", name: "Blackjack and baccarat", price: "", says: "The button may be the bank. Nobody has to play." },
    (t.ofc === "only" || t.ofc === "on" && dealer(t)) && { key: "ofc", name: "Open-face Chinese", price: `${num(t.ofc_point || Math.max(1, Math.floor(t.stakes.big_blind / 2)))} a point`, says: `${t.ofc === "only" ? "Every hand, with 2 or 3 players." : "The button may pick it, with 2 or 3 players."}${t.ofc_jokers ? " With two jokers." : ""}` },
    t.straddle && { key: "straddle", name: "Straddles", price: `${num(t.stakes.big_blind * 2)}`, says: "Only if you like: twice the big blind left of it, and you act last before the flop." },
    t.flips && { key: "flips", name: "Flips", price: "", says: "Everybody who is in puts in the same, and the cards decide. Nobody has to." },
  ].filter(Boolean);
}
/** "Squid, bounty card", and with more than two "Squid, bounty card +2". */
export const short = (list) => list.slice(0, 2).map((x, i) => (i ? x.name.replace(/^[A-Z]/, (c) => c.toLowerCase()) : x.name)).join(", ") + (list.length > 2 ? ` +${list.length - 2}` : "");
/** The line under the name of the game: only what costs chips outside the pot, so most tables have none. `on`: the side games that are played, as state.sides says. The others still wait for a yes. */
export const paidLine = (t, on) => short(extras(t).filter((x) => x.paid && !(x.game && on && !on.includes(x.game))));

const NAMES = { side: { squid: "squid", stand: "stand-up" }, bounty_card: "bounty card", hot_streak: "hot streak", red_black: "red or black", rake: "rake", bomb: "bomb pots", bomb_dice: "dice bombs", double: "double board", house: "blackjack and baccarat", ofc: "open-face", straddle: "straddles", flips: "flips" };
/** What the host changed, in a sentence, or nothing. `news` as the server sends it, `t` the table. */
export function newsWords(news, t) {
  const { was, will } = news, now = { ...t, ...will }, on = [], off = [];
  let side = 0, game = ""; // how many of them are about stand-up and squid
  const cost = (k) => (k === "rake" ? rakeLine(now) : k === "bomb" ? `${pot(now)} each` : typeof now[k] === "number" ? `${num(now[k])} each` : "");
  const add = (name, more, before, after) => (after ? on.push([name, more, before]) : before && off.push(name));
  if (["side", "side_amount", "squids"].some((k) => k in will)) {
    const before = "side" in was ? was.side : now.side;
    if (before !== "off" && now.side !== before) off.push(NAMES.side[before]);
    if (now.side !== "off") on.push([NAMES.side[now.side], `${num(now.side_amount)} each`, before === now.side]);
    side = on.length + off.length; game = NAMES.side[now.side] || NAMES.side[before];
  }
  for (const k of ["bounty_card", "hot_streak", "double", "house", "straddle", "flips", "bomb"]) if (k in will) add(NAMES[k], cost(k), was[k], will[k]);
  if ("red_black" in will || "red_black_amount" in will && now.red_black) add(NAMES.red_black, `${num(now.red_black_amount || onePick(now))} a pick`, "red_black" in was ? was.red_black : now.red_black, now.red_black);
  if ("bomb_dice" in will && now.bomb) add(NAMES.bomb_dice, "", was.bomb_dice !== "off", will.bomb_dice !== "off");
  if ("ofc" in will) add(NAMES.ofc, now.ofc === "only" ? "every hand" : "", was.ofc !== "off", will.ofc !== "off");
  if ("rake" in will || "rake_cap" in will && now.rake) add("rake", cost("rake"), "rake" in was ? was.rake : now.rake, now.rake);
  const blinds = "stakes" in will && `${num(now.stakes.small_blind)}/${num(now.stakes.big_blind)}`, count = on.length + off.length + !!blinds;
  if (!count) return "";
  // A round of stand-up or squid is played to its end first, everything else waits only for the end of the hand.
  const waits = news.round && side, tail = waits && count > side ? `${game} after this round.` : "";
  const when = tail ? (news.next ? ` From the next hand, ${tail}` : ` ${tail[0].toUpperCase()}${tail.slice(1)}`) : waits ? " After this round." : news.next ? " From the next hand." : "", item = ([name, more]) => `${name}${more ? ` ${more}` : ""}`;
  if (count === 1) return `${news.name} ${blinds ? `changed the blinds to ${blinds}` : off.length ? `turned off ${off[0]}` : on[0][2] ? `changed ${on[0][0]} to ${on[0][1]}` : `turned on ${on[0][0]}${on[0][1] ? `, ${on[0][1]}` : ""}`}.${when}`;
  const list = (xs) => xs.slice(0, 3).join(", ") + (xs.length > 3 ? ` and ${xs.length - 3} more` : "");
  return [`${news.name} changed the table.`, blinds && `Blinds ${blinds}.`, on.length && `On: ${list(on.map(item))}.`, off.length && `Off: ${list(off)}.`].filter(Boolean).join(" ") + when;
}
