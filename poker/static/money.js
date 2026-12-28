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
export const SEVEN_DEUCE = "7\u2060-\u20602"; // never broken at the end of a line

/** One payment of a side game, in a line. `you`: whose words they are. */
export function payLine(p, you, c = cents) {
  if (p.left) return `${p.name} left without a win: ${num(p.moves.reduce((n, m) => n + m.amount, 0), c)} set aside goes to the others`;
  const me = p.person === you, s = me ? "" : "s", who = me ? "You" : p.name;
  return { bounty: `${who} win${s} with ${SEVEN_DEUCE}: ${num(p.each, c)} from each`,
    card: `${who} win${s} with the bounty card: ${num(p.each, c)} from each`, streak: `${who} win${s} ${p.won} in a row: ${num(p.each, c)} from each`, stand: `${who} ${me ? "are" : "is"} the last one standing: pay${s} ${num(p.each, c)} each`,
    squid: `${who} ${me ? "have" : "has"} no squid: pay${s} ${num(p.each, c)} for each squid` }[p.kind] + (p.missing ? `, ${num(p.missing, c)} missing` : "");
}

/** "5%, up to 3": what goes from each pot to nobody at the table. */
export const rakeLine = (t) => `${t.rake}%${t.rake_cap ? `, up to ${num(t.rake_cap)}` : ""}`;

/** What else is played for at a table, and the rake, in a line, or nothing. `narrow`: a phone has no room for more than one of them with its price, so only the names, below each other. */
export const sidesLine = (t, narrow = false) => {
  const L = [t.rake && ["Rake", rakeLine(t)], t.bounty && [`${SEVEN_DEUCE} bounty`, t.bounty], t.bounty_card && ["Bounty card", t.bounty_card], t.hot_streak && ["Hot streak", t.hot_streak],
    t.side === "stand" && ["Stand-up", t.side_amount], t.side === "squid" && ["Squid", `${num(t.side_amount)}, up to ${t.side_cap || 3} each`]].filter(Boolean);
  if (narrow && L.length > 1) return L.length > 3 ? `${L.length - !!t.rake} side games${t.rake ? " and rake" : ""}` : L.map(([name]) => name).join("\n");
  return L.map(([name, n]) => `${name} ${typeof n === "number" ? num(n) : n}`).join(", ");
};
