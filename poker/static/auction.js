// The auction before the betting: the open cards in the middle, who bid what, and the picks that lie open for a moment and turn over.
// table.js keeps the plates, the buttons and the slider. `k` is what it lends, see where it mounts this.
import { snd } from "./sound.js";

const EARLY = 350; // a press this soon was meant for what was there before
/** Is it before the betting still? */
export const auctioning = (h) => !!h?.auction && !h.done && h.auction.phase !== "over";
/** Does it wait for your bid? */
export const wantsBid = (s) => !!s.bid && s.bid.yours == null;

export function mountAuction(k) {
  let lots = new Map(), wish = null, since = 0, asked = 0; // lots: number -> its card elements, for those that nobody has picked. wish: picked before your turn
  const h = () => k.hand(), a = () => h()?.auction, count = () => (h()?.players.length || 1) + 1, each = () => a()?.lots?.[0]?.cards.length || lots.values().next().value?.length || 1;
  const secs = () => Math.max(0, Math.ceil(((a().phase === "picks" ? k.state().timer?.deadline : a().deadline) - k.now()) / 1000));
  const yours = () => k.state().legal?.take, seated = () => h()?.players.some((p) => p.seat === k.state().you.seat && p.person === k.state().you.id);
  const nameOf = (seat) => h().players.find((p) => p.seat === seat)?.name || "";

  /** As big as fits between the seats, in one row or two. A lot of three lies as a fan, every corner showing. */
  function room() {
    const g = k.geo(), n = count(), m = each(), wide = m > 1 ? 1 + .56 * (m - 1) : 1, gap = g.big ? m > 1 ? 16 : 10 : m > 1 ? 9 : 5, tag = h()?.bounty_card ? 16 : 0; // tag: the bounty card's, above the pot on a phone
    const top = g.big ? g.seats[3][1] + 112 : g.seats[2][1] + 33 + tag, bottom = g.big ? g.hero - g.hw * .7 - 40 : g.seats[1][1] - 67 + tag, W = g.big ? g.seats[5][0] - g.seats[1][0] - 150 : m > 1 ? Math.min(g.w - 16, g.felt[2] + 60) : Math.min(g.w - 16, g.felt[2] + 26);
    let best = null;
    for (const rows of [1, 2]) {
      const cols = Math.ceil(n / rows), w = Math.min(g.big ? 78 : 54, (W - (cols - 1) * gap) / cols / wide, (bottom - top - (rows - 1) * gap) / rows / 1.4);
      if (!best || w > best.w * 1.08) best = { rows, cols, w };
    }
    const { rows, cols, w } = best, high = rows * w * 1.4 + (rows - 1) * gap, y = (top + bottom) / 2, half = (cols * w * wide + (cols - 1) * gap) / 2;
    return { w, half, top: y - high / 2, bottom: y + high / 2, at(lot, i) {
      const row = Math.floor(lot / cols), here = row < rows - 1 ? cols : n - cols * (rows - 1), x = g.cx + (lot % cols - (here - 1) / 2) * (w * wide + gap);
      return [x + (i - (m - 1) / 2) * w * .56, y - high / 2 + w * .7 + row * (w * 1.4 + gap), 0, 1];
    } };
  }
  const nudge = (at, lot) => (wish === lot ? [at[0], at[1] - 7, 0, 1] : at);
  function make(lot, cards, r) {
    const els = cards.map((c, i) => { const e = k.mkCard(r.w, "lot" + (cards.length > 1 ? " fan" : "")); k.face(e, c.card); e.style.zIndex = 12 + i; e.onclick = () => press(lot); return e; });
    lots.set(lot, els);
    return els;
  }
  function gone(lot) { lots.get(lot)?.forEach(k.drop); lots.delete(lot); }

  /** Everything to its place, as the state has it. */
  function draw() {
    const open = auctioning(h()) ? a().lots : null;
    for (const lot of [...lots.keys()]) if (!open?.[lot] || open[lot].seat != null) gone(lot);
    if (!open) return void (wish = null);
    const r = room();
    open.forEach((x, lot) => {
      if (x.seat != null) return;
      const els = lots.get(lot) || make(lot, x.cards, r);
      els.forEach((e, i) => { k.size(e, r.w); k.upNow(e); k.place(e, ...nudge(r.at(lot, i), lot)); });
    });
    if (wish != null && !lots.has(wish)) wish = null;
    mark();
  }
  function mark() {
    const can = seated() && a() && ["bids", "picks"].includes(a().phase) && !h().players.some((p) => p.seat === k.state().you.seat && p.cards.length > 1);
    const waits = a()?.phase === "picks" && !yours() && !k.state().you.watching;
    for (const [lot, els] of lots) els.forEach((e) => { e.classList.toggle("free", !!can); e.classList.toggle("now", !!yours()); e.classList.toggle("waits", waits && wish !== lot); e.classList.toggle("wish", wish === lot); });
  }
  const settle = () => { const r = room(); for (const [lot, els] of lots) els.forEach((e, i) => k.mv(e, ...nudge(r.at(lot, i), lot), { ms: 200 })); };

  /** A press on a lot: yours if it is your turn, else noted for then. Only this page knows until it is sent. */
  function press(lot) {
    if (!lots.has(lot) || !lots.get(lot)[0].classList.contains("free")) return;
    if (yours() && !k.busy()) return performance.now() - since < EARLY && wish !== lot ? undefined : take(lot);
    wish = wish === lot ? null : lot;
    k.buzz(6);
    mark();
    settle();
    k.under();
  }
  function take(lot) { wish = null; k.buzz(12); k.take(lot); }

  // ---------- what happened, one after another ----------

  /** The steps for one entry of the hand's log, in table.js's queue. */
  function steps(Q, e, p) {
    const now = a();
    if (e.type === "auction") {
      Q.push([() => { since = 0; }, 120]);
      (now.lots || []).forEach((x, lot) => Q.push([() => { if (lots.has(lot)) return; const r = room(), els = make(lot, x.cards, r); els.forEach((c, i) => k.dealTo(c, r.at(lot, i))); setTimeout(() => els.forEach((c) => k.turnUp(c)), k.rushing() ? 0 : 170); if (!k.rushing()) snd.flip(); }, 90]));
      Q.push([() => {}, 260]);
    } else if (e.type === "bid") {
      if (e.seat !== now.bids?.[0].seat) return; // all at once, with the first
      Q.push([() => {
        for (const b of now.bids) k.bid(b.seat, b.amount, words(b.amount));
        if (!k.rushing() && now.bids.some((b) => b.amount)) snd.bet(0, false);
        k.live(now.bids.map((b) => `${b.seat === k.state().you.seat ? "You" : nameOf(b.seat)}: ${words(b.amount)}`).join(". "));
      }, 700]);
    } else if (e.type === "take") {
      Q.push([() => {
        const lot = now.lots?.findIndex((x) => x.seat === e.seat) ?? -1, els = lots.get(lot);
        if (!els) return;
        lots.delete(lot);
        els.forEach((c) => { c.classList.remove("lot", "free", "now", "waits", "wish"); c.onclick = null; });
        k.give(p, els);
        if (!k.rushing()) snd.fold(k.pan(p), .6);
      }, 420]);
    } else if (e.type === "turned") {
      Q.push([() => {
        for (const [lot, els] of [...lots]) { els.forEach((c) => k.away(c)); lots.delete(lot); }
        k.turnOver();
        if (!k.rushing()) snd.flip();
      }, 600]);
    }
  }
  const words = (n) => (n ? `Bid ${k.fmt(n)}` : "No bid");

  return {
    steps, draw, press, room,
    /** Something of it is on the table. */
    on: () => auctioning(h()) || lots.size > 0,
    clear() { for (const lot of [...lots.keys()]) gone(lot); wish = null; },
    /** It is your turn to pick. What you noted goes out after a moment, as if you had just seen it. */
    turn() { since = performance.now(); mark(); if (wish != null) { const w = wish, t = k.state().turn_id; setTimeout(() => { if (wish === w && lots.has(w) && yours() && k.state().turn_id === t) take(w); }, 250 + 450 * Math.random()); } },
    /** What the plate of this seat says instead of the name. */
    plate(seat) {
      if (!auctioning(h())) return "";
      const b = a().bids?.find((x) => x.seat === seat), own = seat === k.state().you.seat && k.state().bid?.yours;
      return b ? words(b.amount) : typeof own === "number" ? words(own) : a().said.includes(seat) ? "Has bid" : "";
    },
    /** The line under the cards. */
    question() {
      const s = k.state(), { phase, tied, said } = a();
      if (phase === "bids") return wantsBid(s) ? `Bid to pick first. ${secs()}` : said.length < h().players.length ? `Waiting for ${h().players.length - said.length}. ${secs()}` : "All have bid";
      if (phase === "look") return `Remember who has what. ${secs()}`;
      const free = a().lots.filter((x) => x.seat == null).length, first = tied && free === count() ? "Equal bids, drawn by lot. " : "";
      return first + (yours() ? `You pick now. ${secs()}` : wish != null ? "Yours if it is still there" : `${nameOf(h().to_act)} picks`);
    },
    /** Once for each auction: is this the first time it asks you? */
    asks() { const id = h().hand, first = asked !== id; asked = id; return first; },
  };
}
