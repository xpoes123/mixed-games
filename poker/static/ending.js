// What a hand meant for each player, from what everybody can see: chips won or lost, and how many parts of the pot. Used at the table and in the hand history.

/** SOHE with seven cards: two for Hold'em, and the other five are a whole hand of this game, with its parts and its draw. As in poker/games.py. */
export const FIVES = { sobacc: "omahabac", sojack: "omahajack", sodraw: "drawmaha", sodrawbacc: "drawmabacc" };

/** The equal parts of a split pot, named as in wins[].half. */
export const SPLIT = {
  drawmaha: ["omaha", "draw"], drawmaha49: ["omaha", "points"], omahabac: ["omaha", "bacc"], omahajack: ["omaha", "blackjack"], drawmabacc: ["omaha", "draw", "bacc"], drawmajack: ["omaha", "draw", "blackjack"], 
  tictacbacc: ["omaha", "draw", "bacc"], sohe: ["omaha", "holdem"], pass49: ["omaha", "points", "few"],
};
for (const [game, five] of Object.entries(FIVES)) SPLIT[game] = SPLIT[five].toSpliced(1, 0, "holdem");

/** Chips each seat put in, uncalled chips included. `bids`: with what was paid in an auction, which nobody has to match. */
export function paid(log, bids = true) {
  const put = {}, bet = {};
  let streets = 0;
  for (const { type, seat, amount } of log) {
    if (type === "street" && streets++) for (const s in bet) bet[s] = 0;
    if (!amount || type === "win" || type === "bid" && !bids) continue;
    const add = ["bet", "raise", "complete"].includes(type) ? amount - (bet[seat] || 0) : amount;
    put[seat] = (put[seat] || 0) + add;
    if (type !== "ante" && type !== "bid") bet[seat] = (bet[seat] || 0) + add;
  }
  return put;
}

/** What the house takes from a pot: rounded down, `cap` the most for one hand (0: none). poker/engine.py does the same, and says so with hand.rake. */
export function rakeOf(total, percent, cap) {
  const n = Math.floor(total * Math.round(percent * 2) / 200);
  return cap ? Math.min(n, cap) : n;
}

/** What each pot gives of it: its share rounded down, and the rest from the biggest one. */
export function rakeShares(pots, rake) {
  if (!rake) return pots.map(() => 0);
  const sum = (xs) => xs.reduce((a, b) => a + b, 0), all = sum(pots), out = pots.map((x) => Number(BigInt(rake) * BigInt(x) / BigInt(all)));
  out[pots.indexOf(Math.max(...pots))] += rake - sum(out);
  return out;
}

/** Won minus put in, for every seat that put chips in. What nobody called was never lost. */
export function nets({ log, wins, rake = 0 }) {
  const put = paid(log), total = (o) => Object.values(o).reduce((a, b) => a + b, 0);
  const bets = paid(log, false), top = Object.keys(bets).reduce((a, b) => (bets[b] > bets[a] ? b : a), Object.keys(bets)[0]);
  if (top !== undefined) put[top] -= total(put) - rake - wins.reduce((n, w) => n + w.amount, 0);
  const net = Object.fromEntries(Object.entries(put).map(([seat, n]) => [seat, -n]));
  for (const w of wins) net[w.seat] = (net[w.seat] || 0) + w.amount;
  return net;
}

/** For each part of the pot how much of it `seat` won: 1 all, .5 half, 0 nothing. `parts`: names as in wins[].half, or 1 and 2 for two boards.
 *  Only the pots that the seat could win count, if `pots` (hand.pots) says which. `told(part, run)`: leaves out what has not been said yet. */
export function partsWon(wins, seat, parts, pots = null, told = () => true) {
  const runs = wins.some((w) => w.run) ? [1, 2] : [0], of = (pot) => wins.filter((w) => w.pot === pot), all = [...new Set(wins.map((w) => w.pot))];
  const mine = all.filter((pot) => !pots?.[pot] || pots[pot].seats.includes(seat)).map((pot) => [of(pot), of(pot).reduce((n, w) => n + w.amount, 0)]);
  return parts.map((part) => {
    const board = typeof part === "number";
    let got = 0, sum = 0;
    for (const run of board ? [part] : runs) {
      for (const [L, amount] of mine) {
        const here = L.filter((w) => (w.run || 0) === run);
        let won = here.filter((w) => board || !w.half || w.half === part);
        if (!won.length) won = here.filter((w) => w.half === parts[0]); // all bust: the first part takes it
        sum += amount;
        if (told(part, run) && won.some((w) => w.seat === seat)) got += amount / new Set(won.map((w) => w.seat)).size;
      }
    }
    return sum ? Math.round(got / sum * 1e6) / 1e6 : 0;
  });
}

/** "2", "1½": parts won, as text. Nothing when side pots or three equal hands make it a number nobody can read. */
export function countOf(won) {
  if (won.some((x) => x * 4 % 1)) return "";
  const n = won.reduce((a, b) => a + b, 0);
  return `${Math.floor(n) || ""}${["", "¼", "½", "¾"][n * 4 % 4]}` || "0";
}
