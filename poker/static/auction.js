// The auction before the betting: the open cards in the middle, who bid what, and the picks that lie open for a moment and turn over.
// table.js keeps the plates, the buttons and the slider. `k` is what it lends, see where it mounts this.
import { snd } from "./sound.js";

const EARLY = 350; // a press this soon was meant for what was there before
const LAST = 500; // ms before the end of your time the lifted card is taken: enough for the way to the server
/** Is it before the betting still? */
export const auctioning = (h) => !!h?.auction && !h.done && h.auction.phase !== "over";
/** Does it wait for your bid? */
export const wantsBid = (s) => !!s.bid && s.bid.yours == null;

export function mountAuction(k) {
  let lots = new Map(), wish = null, since = 0, asked = 0; // lots: number -> its card element, for those that nobody has picked. wish: the one that is lifted, before your turn or on it
  const h = () => k.hand(), a = () => h()?.auction, count = () => (h()?.players.length || 1) + 1;
  const secs = () => Math.max(0, Math.ceil(((a().phase === "picks" ? k.state().timer?.deadline : a().deadline) - k.now()) / 1000));
  const yours = () => k.state().legal?.take, seated = () => h()?.players.some((p) => p.seat === k.state().you.seat && p.person === k.state().you.id);
  const nameOf = (seat) => h().players.find((p) => p.seat === seat)?.name || "";
  const picked = (seat) => !!a()?.lots?.some((x) => x.seat === seat);

  /** As big as fits between the seats, in one row or two. */
  function room() {
    const g = k.geo(), n = count(), gap = g.big ? 10 : 5, tag = h()?.bounty_card ? 16 : 0; // tag: the bounty card's, above the pot on a phone
    const top = g.big ? g.seats[3][1] + 112 : g.seats[2][1] + 33 + tag, bottom = g.big ? g.hero - g.hw * .7 - 40 : g.seats[1][1] - 67 + tag, W = g.big ? g.seats[5][0] - g.seats[1][0] - 150 : Math.min(g.w - 16, g.felt[2] + 26);
    let best = null;
    for (const rows of [1, 2]) {
      const cols = Math.ceil(n / rows), w = Math.min(g.big ? 78 : 54, (W - (cols - 1) * gap) / cols, (bottom - top - (rows - 1) * gap) / rows / 1.4);
      if (!best || w > best.w * 1.08) best = { rows, cols, w };
    }
    const { rows, cols, w } = best, high = rows * w * 1.4 + (rows - 1) * gap, y = (top + (tag && high <= bottom - tag - top ? bottom - tag : bottom)) / 2, half = (cols * w + (cols - 1) * gap) / 2;
    return { w, half, top: y - high / 2, bottom: y + high / 2, at(lot) {
      const row = Math.floor(lot / cols), here = row < rows - 1 ? cols : n - cols * (rows - 1);
      return [g.cx + (lot % cols - (here - 1) / 2) * (w + gap), y - high / 2 + w * .7 + row * (w * 1.4 + gap) - (wish === lot ? g.big ? 7 : 3 : 0), 0, 1];
    } };
  }
  function make(lot, card, r) {
    const e = k.mkCard(r.w, "lot"); k.face(e, card.card); e.style.zIndex = 12; e.onclick = () => press(lot);
    lots.set(lot, e);
    return e;
  }
  function gone(lot) { k.drop(lots.get(lot)); lots.delete(lot); }

  /** Everything to its place, as the state has it. */
  function draw() {
    const open = auctioning(h()) ? a().lots : null;
    for (const lot of [...lots.keys()]) if (!open?.[lot] || open[lot].seat != null) gone(lot);
    if (!open) return void (wish = null);
    const r = room();
    open.forEach((x, lot) => {
      if (x.seat != null) return;
      const e = lots.get(lot) || make(lot, x.cards[0], r);
      k.size(e, r.w); k.upNow(e); k.place(e, ...r.at(lot));
    });
    if (wish != null && !lots.has(wish)) wish = null;
    mark();
  }
  function mark() {
    const can = seated() && ["bids", "picks"].includes(a()?.phase) && !picked(k.state().you.seat);
    const waits = a()?.phase === "picks" && !yours() && !k.state().you.watching;
    for (const [lot, e] of lots) { e.classList.toggle("free", !!can); e.classList.toggle("now", !!yours()); e.classList.toggle("waits", waits && wish !== lot); e.classList.toggle("lifted", wish === lot); }
  }
  const settle = () => { const r = room(); for (const [lot, e] of lots) k.mv(e, ...r.at(lot), { ms: 200 }); };

  /** A press on an open card lifts it, and on your turn a second one takes it. Before your turn a second one puts it back. Only this page knows until it is sent. */
  function press(lot) {
    if (!lots.get(lot)?.classList.contains("free")) return;
    if (lifted() === lot && performance.now() - since > EARLY) return take(lot);
    wish = wish === lot ? null : lot;
    k.buzz(6);
    mark();
    settle();
    k.under();
    k.buttons();
  }
  /** The one the button names: on your turn, not yet taken. */
  const lifted = () => (yours() && !k.busy() && lots.has(wish) ? wish : null);
  function take(lot) { wish = null; k.buzz(12); k.take(lot); k.buttons(); }

  // ---------- what happened, one after another ----------

  /** The steps for one entry of the hand's log, in table.js's queue. */
  function steps(Q, e, p) {
    const now = a();
    if (e.type === "auction") {
      Q.push([() => { since = 0; }, 120]);
      (now.lots || []).forEach((x, lot) => Q.push([() => { if (lots.has(lot)) return; const r = room(), e = make(lot, x.cards[0], r); k.dealTo(e, r.at(lot)); setTimeout(() => k.turnUp(e), k.rushing() ? 0 : 170); if (!k.rushing()) snd.flip(); }, 90]));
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
        const lot = now.lots?.findIndex((x) => x.seat === e.seat) ?? -1, c = lots.get(lot);
        if (!c) return;
        lots.delete(lot);
        c.classList.remove("lot", "free", "now", "waits", "lifted"); c.onclick = null;
        k.give(p, c);
        if (!k.rushing()) snd.fold(k.pan(p), .6);
      }, 420]);
    } else if (e.type === "turned") {
      Q.push([() => {
        for (const c of lots.values()) k.away(c);
        lots.clear();
        k.turnOver();
        if (!k.rushing()) snd.flip();
      }, 600]);
    }
  }
  const words = (n) => (n ? `Bid ${k.fmt(n)}` : "No bid");

  return {
    steps, draw, press, room,
    lifted: () => (lifted() == null ? "" : lots.get(wish).code),
    take: () => { if (lifted() != null) take(wish); },
    /** Something of it is on the table. */
    on: () => auctioning(h()) || lots.size > 0,
    clear() { for (const lot of [...lots.keys()]) gone(lot); wish = null; },
    /** It is your turn to pick. What you noted goes out after a moment, as if you had just seen it. What you lift from now on, when your time is over. */
    turn() {
      since = performance.now();
      mark();
      const w = wish, t = k.state().turn_id, later = (f, ms) => setTimeout(() => { if (lifted() != null && k.state().turn_id === t) f(); }, ms);
      if (w != null) later(() => { if (wish === w) take(w); }, 250 + 450 * Math.random());
      if (k.state().timer) later(() => take(wish), Math.max(0, k.state().timer.deadline - k.now() - LAST));
    },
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
