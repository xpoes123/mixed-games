// What a hand meant for each player, from what everybody can see: chips won or lost, and how many parts of the pot. Used at the table and in the hand history.

/** Chips each seat put in, uncalled chips included. `bids`: with what was paid in an auction, which nobody has to match. `antes`: with those, which nobody has to match either in a dice bomb. */
export function paid(log, bids = true, antes = true) {
  const put = {}, bet = {};
  let streets = 0;
  for (const { type, seat, amount } of log) {
    if (type === "street" && streets++) for (const s in bet) bet[s] = 0;
    if (!amount || type === "win" || type === "bid" && !bids || type === "ante" && !antes) continue;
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

/** Do people put in chips by their dice in this hand? Then all of it lies in the main pot, however unequal. */
export const byDice = (h) => Boolean(h.by_dice) && h.by_dice.kind !== "cards";

/** Dice bomb: [[chips, seats]] with all antes in the first pot -> the same with a pot for each that somebody can win who had too few chips for their number. `dead`: {seat: ante}, `short`: those seats. `bids`: chips of an auction, also in the first.
 *  poker/engine.py does the same. */
export function byNumber(pots, dead, short, bids = 0) {
  if (!pots.length || !pots[0][1].some((s) => short.includes(s))) return pots;
  const [[total, who], ...others] = pots, antes = Object.values(dead), sum = (xs) => xs.reduce((a, b) => a + b, 0), out = [];
  let amount = total, under = 0, more = bids;
  for (const level of [...new Set(who.filter((s) => short.includes(s)).map((s) => dead[s]))].sort((a, b) => a - b)) {
    const part = more + sum(antes.map((x) => Math.min(x, level) - Math.min(x, under)));
    out.push([part, who.filter((s) => !short.includes(s) || dead[s] >= level)]);
    amount -= part; under = level; more = 0;
  }
  const full = who.filter((s) => !short.includes(s));
  if (amount && others.length && String(others[0][1]) === String(full)) others[0] = [others[0][0] + amount, full];
  else if (amount) out.push([amount, full]);
  return [...out, ...others];
}

/** Takes what nobody called off `put` again: it is of who bet the most. In a game for teams those are two, half of it from each. */
export function back(put, bets, n) {
  const most = Math.max(...Object.values(bets)), top = Object.keys(bets).filter((s) => bets[s] === most);
  for (const s of n ? top : []) put[s] = (put[s] || 0) - n / top.length;
}

/** Won minus put in, for every seat that put chips in. What nobody called was never lost. */
export function nets({ log, wins, rake = 0, by_dice = null }) {
  const put = paid(log), total = (o) => Object.values(o).reduce((a, b) => a + b, 0);
  const bets = paid(log, false, !byDice({ by_dice })), top = Object.keys(bets)[0];
  if (top !== undefined) back(put, bets, total(put) - rake - wins.reduce((n, w) => n + w.amount, 0));
  const net = Object.fromEntries(Object.entries(put).map(([seat, n]) => [seat, -n]));
  for (const w of wins) net[w.seat] = (net[w.seat] || 0) + w.amount;
  return net;
}

/** Dice bomb: what each puts in for their number, and who (as places in the list) has too few chips for it. What only one could win comes back before it is put in. The same as paid() in poker/engine.py. */
export function byStack(numbers, each, stacks) {
  const put = numbers.map((n, i) => Math.min(n * each, stacks[i])), short = put.map((_, i) => i).filter((i) => stacks[i] < numbers[i] * each);
  if (put.length - short.length < 2) {
    const top = put.map((_, i) => i).reduce((a, b) => { const x = +!short.includes(b) - +!short.includes(a) || put[b] - put[a]; return x > 0 ? b : a; });
    put[top] = Math.min(put[top], Math.max(...put.filter((_, i) => i !== top)));
  }
  return { put, short };
}

/** Who had too few chips for their number, by the antes of the log. */
export const tooFew = (h, dead) => h.by_dice.thrown.filter((d) => dead[d.seat] < d.n * h.bomb).map((d) => d.seat);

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
