// Amounts. Everywhere else they are whole numbers: chips, or hundredths of a chip at a table with cents. Only here do they become text, or text an amount.

let cents = false; // the table on this page has cents
export const setCents = (on) => { cents = Boolean(on); };

/** 1234 is "1,234", with cents "12.34". A whole amount has no decimals, any other always two. */
export function num(n, c = cents) {
  const all = Math.round(Math.abs(n)), sign = n < 0 && all ? "-" : "";
  return sign + (c ? Math.floor(all / 100).toLocaleString("en-US") + (all % 100 ? `.${String(all % 100).padStart(2, "0")}` : "") : all.toLocaleString("en-US"));
}
export const signed = (n, c = cents) => (n > 0 ? "+" : n < 0 ? "\u2212" : "") + num(Math.abs(n), c);

/** Whole number from what somebody typed: "1,500" is 1500. NaN when it is not one. */
export const whole = (s) => { const t = String(s).replace(/[,\s]/g, ""); return /^\d+$/.test(t) ? Number(t) : NaN; };

/** Does what was typed have cents in it? "0.10", ".5", and "0,10" from a keyboard with a comma. */
export const hasCents = (s) => /^\d[\d,]*\.\d|^\.\d|^0?,\d{1,2}$/.test(String(s ?? "").replace(/\s/g, ""));

/** An amount from what somebody typed: "12.5" is 1250 with cents. NaN when it is not one, also "1,50", which could be 150 as well as 1.50. */
export function amount(s, c = cents) {
  if (!c) return whole(s);
  const m = /^(\d*|\d{1,3}(?:,\d{3})+)(?:\.(\d{0,2}))?$/.exec(String(s).replace(/\s/g, "").replace(/^0?,(\d{1,2})$/, "0.$1"));
  return m && /\d/.test(m[0]) ? Number(m[1].replace(/,/g, "") || 0) * 100 + Number((m[2] || "").padEnd(2, "0")) : NaN;
}

/** For a field, so that a phone has the point on its keys. */
export const keys = () => (cents ? "decimal" : "numeric");
/** A line of the table log: ¤ stands for the next of its amounts. */
export const line = (l) => (l.amounts || []).reduce((t, n) => t.replace("\u00a4", () => num(n)), l.text);

/** "Qs" is Q♠, as text and not as a little picture. */
export const cardText = (code) => code.replace("T", "10").replace(/[shdc]$/, (s) => ({ s: "\u2660", h: "\u2665", d: "\u2666", c: "\u2663" })[s] + "\ufe0e");
const SEVEN_DEUCE = "7\u2060-\u20602"; // never broken at the end of a line. The 7-2 bounty is gone, but hands from before are still read

/** What came of red or black: "Red. Leo and Sam win 10 each". x: {colour, wins: [{person, name, amount}]}. */
export function colourLine({ colour, wins }, you, c = cents) {
  const names = wins.map((x) => (x.person === you ? "You" : x.name)).sort((a, b) => (b === "You") - (a === "You")), sums = [...new Set(wins.map((x) => x.amount))].sort((a, b) => a - b).map((n) => num(n, c));
  const who = names.length > 3 ? `${names[0]} and ${names.length - 1} others` : names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];
  return `${colour === "red" ? "Red" : "Black"}. ${who} ${names.length > 1 || names[0] === "You" ? "win" : "wins"} ${sums.join(" or ")}${names.length > 1 ? " each" : ""}`;
}

/** One payment of a side game, in a line. `you`: whose words they are. */
export function payLine(p, you, c = cents) {
  if (p.left) return `${p.name} left without a win: ${num(p.moves.reduce((n, m) => n + m.amount, 0), c)} goes to the others`;
  const me = p.person === you, sum0 = (p.bankroll || [])[0]?.amount;
  if (p.kind === "see") return `${me ? "You pay" : `${p.name} pays`} ${p.to === you ? "you" : p.to_name} ${num(p.each, c)} for ${p.cards === "one" ? "a card" : "all cards"}${sum0 ? `, ${num(sum0, c)} from ${me ? "your" : "their"} bankroll` : ""}`;
  const s = me ? "" : "s", who = me ? "You" : p.name, debts = p.bankroll || [], sum = debts.reduce((n, x) => n + x.amount, 0);
  return { bounty: `${who} win${s} with ${SEVEN_DEUCE}: ${num(p.each, c)} from each`,
    colour: p.kind === "colour" && colourLine(p, you, c),
    card: `${who} win${s} with the bounty card: ${num(p.each, c)} from each`, streak: `${who} win${s} ${p.won} in a row: ${num(p.each, c)} from each`, stand: `${who} ${me ? "are" : "is"} the last one standing: pay${s} ${num(p.each, c)} each`,
    squid: `${who} ${me ? "have" : "has"} no squid: pay${s} ${num(p.each, c)} for each squid` }[p.kind] + (sum ? `, ${num(sum, c)} from ${["stand", "squid"].includes(p.kind) ? "the bankroll" : debts.length > 1 ? "bankrolls" : debts[0].person === you ? "your bankroll" : `the bankroll of ${debts[0].name}`}` : "") + (p.missing ? `, ${num(p.missing, c)} missing` : "");
}

const PAID = { bounty: SEVEN_DEUCE, card: "the bounty card", streak: "the hot streak" };
/** Several payments that end no round come at once: what they are for. The sums stand at the seats, and the log has each of them. */
function together(all, c) {
  const looks = all.filter((p) => p.kind === "see" && !p.left), n = looks.length, sum = looks.reduce((k, p) => k + p.each, 0);
  if (n === all.length) return `${n} looks paid, ${num(sum, c)} in all`;
  const rest = all.filter((p) => !looks.includes(p)).map((p) => (p.left ? `what ${p.name} left` : p.kind === "colour" ? `the ${p.colour} flop` : PAID[p.kind]));
  const what = [...rest, ...(n ? [n > 1 ? `${n} looks` : "a look"] : [])];
  return `Paid: ${what.slice(0, -1).join(", ")} and ${what.at(-1)}`;
}

/** The last thing the side games of a hand paid. All who lost a round of squid pay at once, so they are one line, and so is everything else. */
export function payWords(pays, you, c = cents) {
  const last = pays.at(-1), all = ["stand", "squid"].includes(last.kind) && !last.left ? pays.filter((p) => p.kind === last.kind && !p.left) : [];
  if (!all.length) { const rest = pays.filter((p) => !["stand", "squid"].includes(p.kind) || p.left); return rest.length < 2 ? payLine(last, you, c) : together(rest, c); }
  if (all.length < 2) return payLine(last, you, c);
  const names = all.map((p) => (p.person === you ? "You" : p.name)).sort((a, b) => (b === "You") - (a === "You")), debts = all.flatMap((p) => p.bankroll || []);
  return `${names.length > 3 ? `${names[0]} and ${names.length - 1} others` : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`} have no squid: pay ${num(last.each, c)} for each squid`
    + (debts.length ? `, ${num(debts.reduce((n, x) => n + x.amount, 0), c)} from ${debts.length > 1 ? "bankrolls" : debts[0].person === you ? "your bankroll" : `the bankroll of ${debts[0].name}`}` : "");
}

export const SIDE = { squid: "Squid", stand: "Stand-up", card: "Bounty card", streak: "Hot streak" };
/** Without a number a round has so many squids more than players: AUTO_SQUIDS in poker/table.py. */
export const AUTO = 2;
/** What somebody says yes to, with all it can cost. x: of state.sides.asked. `players`: how many play now, where that is known. `you`: {over, limit} of state.you. */
export function sideWords(x, { players = 0, over = 0, limit = null, c = cents } = {}) {
  const n = (v) => num(v, c), now = x.amount * (players + (x.game === "squid" ? AUTO : -1)), most = x.squids || players < 3 || now >= x.most ? n(x.most || 0) : `${n(now)} with ${players} players, ${n(x.most)} at a full table`;
  const what = { squid: `${x.squids || "two squids more than players"}${x.squids ? ` squid${x.squids > 1 ? "s" : ""}` : ""}, ${n(x.amount)} each`, stand: `win the biggest share of the main pot to sit down. The last one standing pays ${n(x.amount)} to each other player`,
    card: `who wins with the card gets ${n(x.amount)} from each player`, streak: `three wins in a row get ${n(x.amount)} from each player, and every win after that ${n(x.amount)} more` }[x.game];
  const lose = x.game === "streak" ? "There is no limit to what you can lose. You pay" : x.game === "card" ? `A hand can cost you up to ${most},` : `You can lose up to ${most} in a round,`;
  return `${SIDE[x.game]}: ${what}. ${lose} from your stack first, then your bankroll${over ? `. That can be ${n(over)} over your limit` : x.game === "streak" && limit ? ", also past your limit" : ""}.`;
}

/** The same in a row: its name, the price with the most it can cost, and all of it when it is opened. The bounty card costs its price once a hand, so that is the most. */
export const sideLine = (x, c) => { const n = num(x.amount, c), most = num(x.most || 0, c); return { name: SIDE[x.game], cost: { squid: `${n} a squid, up to ${most} a round`, stand: `${n} to each, up to ${most} a round`, card: `Up to ${most} a hand`, streak: `${n} from each, no limit` }[x.game], words: sideWords(x, { c }) }; };

/** What came from the bankroll of `person` in the hand or round that has just ended: for side games, or lost to or as a bank beyond their stack. */
export const fromBankroll = (s, person) => (s.house ? s.house.phase === "done" ? [s.house.players.find((p) => p.person === person)?.bankroll || 0] : []
  : s.ofc ? s.ofc.phase === "done" ? [s.ofc.players.find((p) => p.person === person)?.result.bankroll || 0] : []
  : s.hand?.done ? (s.pays || []).flatMap((p) => (p.bankroll || []).filter((x) => x.person === person).map((x) => x.amount)) : []).reduce((a, b) => a + b, 0);

/** "5%, up to 3": what goes from each pot to nobody at the table. */
export const rakeLine = (t) => `${t.rake}%${t.rake_cap ? `, up to ${num(t.rake_cap)}` : ""}`;

/** All lines together. table: what lies in front of those who are here, the others took theirs with them. */
export const ledgerSum = (ledger) => { const sum = (k, L = ledger) => L.reduce((n, r) => n + r[k], 0); return { bought: sum("bought_in"), stack: sum("stack"), net: sum("net"), table: sum("stack", ledger.filter((r) => !r.left)) }; };
