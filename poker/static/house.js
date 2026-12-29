// A round of blackjack or baccarat with a player as the bank: its cards, bets, results and buttons, on the table that table.js draws.
// table.js keeps the plates, the clock and the button. `k` is what it lends, see the end of mountTable.
import { button, el, run } from "./panel.js";
import { amount, keys, num } from "./money.js";
import { snd } from "./sound.js";

// Seconds before what follows. show_time in poker/house.py adds up the same ones, so change both.
// shut to lands: baccarat with the cards peeled. A card dealt face down, one opened by the dealer, a peeled one turned over large, and on its way back to its place.
const PACE = { deal: .11, dealt: .6, hole: .7, draw: .7, side: .5, sides: .4, third: 1.1, result: 1, shut: .25, open: .6, over: .8, lands: .5 };
const SPOTS = { player: ["Player", "1 to 1", "P"], banker: ["Banker", "0.95 to 1", "B"], tie: ["Tie", "8 to 1", "T"] };
const OLD_PAYS = { player: "1 to 1", banker: "1 to 1", tie: "9 to 1" }; // a round without h.fee, from before the commission
/** Side bets, poker/sidebets.py: the name, what it pays, and what it wins with in words. */
const EXTRAS = { pairs: ["Perfect Pairs", "12 or 24 to 1"], three: ["21+3", "9, 10, 14 or 19 to 1"], player_pair: ["Player pair", "16 to 1"], banker_pair: ["Banker pair", "16 to 1"] };
const MADE = { pair: "Pair", twin: "Perfect pair", flush: "Flush", straight: "Straight", trips: "Three of a kind", straight_flush: "Straight flush" };
const aside = (p) => p.side.reduce((n, x) => n + x.amount, 0);
const LOW_TIE = 2; // without h.fee: up to here a tie wins for the player's side
/** Is a hand being played, or a round with a bank? Are you in it? Does it wait for your bet, or your bid in an auction? For everything beside the table. */
export const midway = (s) => (s.hand ? !s.hand.done : !!(s.house || s.ofc) && (s.house || s.ofc).phase !== "done"); // s.ofc: a hand of open-face
export const dealtIn = (s) => midway(s) && (s.hand || s.house || s.ofc).players.some((p) => p.person === s.you.id && !p.folded);
export const wantsBet = (s) => !!s.bid && s.bid.yours == null || s.house?.phase === "bets" && !!s.house.most && !s.house.players.find((p) => p.seat === s.you.seat)?.said;
const BOOKED = "poker.booked"; // how many rounds of blackjack this browser has played, up to three
const EARLY = 350; // a press this soon was meant for what was there before

/** Blackjack: [best total, does an ace count 11]. */
function worth(codes) {
  const total = codes.reduce((n, c) => n + (c[0] === "A" ? 1 : "TJQK".includes(c[0]) ? 10 : +c[0]), 0), soft = total <= 11 && codes.some((c) => c[0] === "A");
  return [total + 10 * soft, soft];
}
const points = (codes) => codes.reduce((n, c) => n + (c[0] === "A" ? 1 : "TJQK".includes(c[0]) ? 0 : +c[0]), 0) % 10;

export function mountRound(k) {
  let h = null, S = null, key = "", told = true, news = false, queue = [], timer = 0, rush = false; // told: its end is on the table
  let open = false, asked = "", since = 0, sent = "", changing = false, bet = 0, ticker = 0;
  let peeling = ""; // the card that lies out large, by its key
  let decided = false, extra = {}, more = false, line = 0; // are the cards out that decide the side bets? Yours, by their ids, and whether you are at them
  const cards = new Map(), tags = new Map(), bets = new Map(); // by the card's place in the deck ("hole": the bank's second), by hand, by seat
  const cap = el("div", { class: "cap at" });
  k.stage.append(cap);
  const secs = () => Math.max(0, Math.ceil((h.deadline - k.now()) / 1000));
  const nameOf = (seat) => (seat === S.you.seat ? "You" : h.players.find((p) => p.seat === seat)?.name || "");
  const mine = () => h?.players.find((p) => p.seat === S.you.seat && p.person === S.you.id);
  const spotName = (s) => SPOTS[s]?.[0] || "";

  // ---------- what lies where ----------

  /** Every hand on the table: {id, seat, n: which of its hands, of: how many, cards: [[key, card]]}. */
  function hands() {
    if (!h) return [];
    const list = h.players.flatMap((p) => p.hands.map((x, n) => ({ id: `${p.seat}/${n}`, seat: p.seat, n, of: p.hands.length, hand: x, cards: x.cards.map((c) => [c.i, c]) })));
    if (h.cards.length) list.push({ id: "bank", of: 1, n: 0, cards: h.cards.map((c, i) => [i === 1 ? "hole" : c.i, c]) });
    if (h.sides) for (const [n, id] of ["player", "banker"].entries()) if (h.sides[id].length) list.push({ id, n, of: 2, cards: h.sides[id].map((c, i) => [id + i, c]) });
    return list;
  }
  /** Middle of a hand, width of its cards, and from card to card. `at`: how many cards it has now. */
  function box(x, at) {
    const g = k.geo();
    const fit = (w, most, step) => Math.min(w * step, at > 1 ? (most - w) / (at - 1) : w);
    if (x.id === "bank") { const w = g.bw, step = fit(w, g.big ? 330 : 128, at > 2 ? .6 : 1.06); return { x: g.cx, y: g.board - (g.big ? 0 : 6), w, step }; }
    if (x.seat === undefined) { const w = g.big ? g.bw * .95 : g.bw * .84; return { x: g.cx + (x.n ? 1 : -1) * (g.big ? 112 : 56), y: g.board + (g.big ? 6 : 0), w, step: fit(w, g.big ? 190 : 100, .62) }; }
    const p = k.P[x.seat], [px, py] = g.seats[p.i], two = x.of > 1;
    if (!p.i) {
      const w = two ? Math.min(g.hw * .82, 56) : g.hw * .82, most = two ? Math.min(180, g.w / 2 - 18) : 230, step = fit(w, most, .5);
      return { x: g.cx + (two ? (x.n ? 1 : -1) * (most / 2 + 5) : 0), y: py - (g.big ? 32 : 23) - w * .7, w, step };
    }
    const w = g.big ? 46 : 32, all = g.big ? 158 : 146, most = two ? (all - 8) / 2 : all, step = fit(w, most, .55), own = w + step * (at - 1);
    const top = Math.abs(px - g.cx) < 20, half = g.big ? 66 : 38;
    if (top && !g.big) { const from = px + half + 9, most = Math.min(69, (g.w - 6 - from - 8) / 2), s = two ? fit(w, most, .55) : step; return { x: from + (two && x.n ? most + 8 : 0) + (w + s * (at - 1)) / 2, y: py, w, step: s }; } // beside the plate. The dealer button is never there: the bank has no cards of its own
    const y = g.big && py < g.h * .4 ? py + 29 + 7 + w * .7 : py - (g.big ? 29 : 20) - 5 - w * .7;
    if (g.big) { const c = Math.max(all / 2 + 6, Math.min(g.w - all / 2 - 6, px)); return { x: c + (two ? (x.n ? 1 : -1) * (most / 2 + 4) : 0), y, w, step }; }
    const start = two && x.n ? most + 8 : 0; // from the edge of the screen inwards
    return px < g.cx ? { x: Math.max(6, px - half) + start + own / 2, y, w, step } : { x: Math.min(g.w - 6, px + half) - (two && !x.n ? most + 8 : 0) - own / 2, y, w, step };
  }
  function betAt(seat) {
    const g = k.geo(), i = k.P[seat].i, [x, y] = g.seats[i], d = Math.sign(g.cx - x), top = Math.abs(x - g.cx) < 20;
    if (i % 6 === 0) return [g.bets[i][0], g.bets[i][1] - (i && g.big ? 24 : 0)];
    if (!g.big) return top ? [x - 17, y + 34] : [x + d * 52, y];
    if (py(y, g)) { const p = h.players.find((q) => q.seat === seat), two = p?.hands.length > 1, n = Math.max(2, p?.hands[0]?.cards.length || 0); return [x + (d || 1) * (h.sides ? 26 : (two ? 79 : Math.min(79, 23 + 12.7 * (n - 1))) + 22), y + 68]; }
    return [x + (d || 1) * 92, y];
  }
  const py = (y, g) => y < g.h * .4;

  /** Everything to its place. Cards that are not out yet stay away. */
  function paint(still) {
    const live = new Set(), g = k.geo();
    for (const x of hands()) {
      const out = x.cards.filter(([c]) => cards.has(c)), b = box(x, out.length);
      out.forEach(([c, card], i) => {
        const e = cards.get(c), at = [b.x + (i - (out.length - 1) / 2) * b.step, b.y];
        e.style.setProperty("--w", `${b.w}px`);
        if (e.away) return; // being turned over, large
        e.style.zIndex = 12 + i;
        const over = h.at !== null && h.to_act === x.seat && x.of > 1 && h.at !== x.n;
        e.classList.toggle("dim", x.hand?.end === "bust" || over);
        if (!e.at || still) k.put(e, ...at); else if (Math.hypot(e.at[0] - at[0], e.at[1] - at[1]) > .5) k.mv(e, ...at, { ms: 300 });
      });
      const words = out.length ? say(x, out.filter(([c]) => cards.get(c).classList.contains("up")).map(([, card]) => card.card)) : "";
      if (!words) continue;
      live.add(x.id);
      let t = tags.get(x.id);
      if (!t) { t = el("div", { class: "total at" }, el("span")); k.stage.append(t); tags.set(x.id, t); }
      t.firstChild.textContent = words;
      t.classList.toggle("now", h.phase === "play" && h.to_act === x.seat && h.at === x.n);
      t.classList.toggle("best", told && h.phase === "done" && (x.hand ? x.hand.net > 0 : h.won === x.id || x.id === "player" && !!low()));
      t.classList.toggle("lost", told && h.phase === "done" && !!x.hand && x.hand.net < 0);
      const own = x.seat !== undefined && !k.P[x.seat].i, half = t.firstChild.offsetWidth / 2 + 4;
      k.put(t, Math.max(half, Math.min(g.w - half, b.x)), x.seat === undefined && x.id !== "bank" ? b.y - b.w * .7 - (g.big ? 17 : 13) : b.y + b.w * .7 - (own ? g.big ? 9 : 8 : 4));
    }
    for (const [id, t] of tags) if (!live.has(id)) { t.remove(); tags.delete(id); }
    k.root.classList.toggle("topped", h.players.some((p) => k.P[p.seat].i === 3 && p.hands.length > 0)); // cards beside the top seat, where notices stand on a phone: house.css
    chips(still);
    caption();
  }
  function say(x, codes) {
    if (!codes.length) return "";
    if (x.id === "player" || x.id === "banker") return `${spotName(x.id)} ${points(codes)}`;
    const [n, soft] = worth(codes), end = x.hand?.end;
    if (x.hand && codes.length === x.cards.length) { if (end === "blackjack") return "Blackjack"; if (end === "bust") return `Bust ${n}`; }
    if (x.id === "bank" && n === 21 && codes.length === 2) return "Blackjack";
    return soft && n < 21 && !end && x.hand ? `${n - 10} or ${n}` : String(n);
  }
  function chips(still) {
    for (const p of h.players) {
      const n = told && h.phase === "done" || p.seat === h.bank ? 0 : p.bet, old = bets.get(p.seat);
      if (!n) { if (old) { old.remove(); bets.delete(p.seat); } continue; }
      let c = old;
      if (!c) {
        c = k.mkChips(n, ...k.geo().seats[k.P[p.seat].i]);
        bets.set(p.seat, c);
        if (still) k.put(c, ...betAt(p.seat)); else { k.mv(c, ...betAt(p.seat), { ms: 420 }); if (!rush) snd.bet(k.pan(k.P[p.seat]), false); }
      } else if (c.n !== n && !still && !rush) snd.bet(k.pan(k.P[p.seat]), false);
      c.n = n;
      k.lean(c, k.P[p.seat].i);
      const at = betAt(p.seat);
      if (still || !c.at || Math.hypot(c.at[0] - at[0], c.at[1] - at[1]) > .5) still ? k.put(c, ...at) : k.mv(c, ...at, { ms: 300 });
      const on = c.querySelector(".on") || c.appendChild(el("small", { class: "on" }));
      const spot = h.sides ? [spotName(p.spot)] : [], rest = extras(p); // in baccarat there is room for one line once the cards are out, and what you won is said in the middle, where nothing is said while a card is being peeled
      on.replaceChildren(...(!decided || !h.sides ? [...spot, ...rest] : p === mine() && !S.peel || !rest.length ? spot : rest).map((words) => el("span", { class: /\+/.test(words) && decided ? "won" : "" }, words)));
    }
  }
  /** By the bet: what lies at the side, and once it is decided what it has won. Your own is said in whole words too: decide. */
  function extras(p) {
    if (!p.side.length) return [];
    if (!decided) return [`+${k.fmt(aside(p))} side`];
    const won = p.side.filter((x) => x.net > 0);
    return won.length ? [`${won.length > 1 ? "Side" : h.sides || won[0].bet === "pairs" ? "Pair" : MADE[won[0].made]} +${k.fmt(won.reduce((n, x) => n + x.net, 0))}`] : [];
  }
  /** The cards that decide the side bets are out. */
  function decide() {
    if (decided) return;
    decided = true;
    chips(rush);
    const won = (mine()?.side || []).filter((x) => x.net > 0), name = (x) => MADE[x.made];
    if (!won.length || rush) return;
    const words = won.length > 1 ? `Both side bets win: +${k.fmt(won.reduce((n, x) => n + x.net, 0))}` : `${name(won[0])}, pays ${won[0].net / won[0].amount} to 1: +${k.fmt(won[0].net)}`;
    k.root.classList.add("sidewon"); // on one line: house.css
    clearTimeout(line);
    line = setTimeout(() => k.root.classList.remove("sidewon"), 2600);
    k.note(words, 2600);
    k.live(words);
  }
  /** Who is the bank and the max bet, in the middle until its cards lie there. Then its name, where no cards of the top seat are: its plate says it too. */
  function caption() {
    const g = k.geo(), betting = h.phase === "bets";
    cap.classList.toggle("bets", betting);
    cap.hidden = !betting && (!!h.sides || g.big && k.root.classList.contains("topped") || h.phase === "done" && (S.table.status !== "playing" || !S.next_hand_at && !S.choosing)); // the table says there what it waits for
    cap.replaceChildren(el("b", {}, h.bank === S.you.seat ? "You are the bank" : `${nameOf(h.bank)} is the bank`), !betting ? "" : el("span", {}, h.max_bet ? `Max bet ${k.fmt(h.max_bet)}${h.tie_max < h.max_bet && h.sides ? `, ${h.tie_max ? `Tie ${k.fmt(h.tie_max)}` : "no Tie"}` : ""}` : `Pays up to ${k.fmt(h.cap)}`)); // no max bet: a round from before there was one
    k.put(cap, g.cx, betting ? g.board : g.pot);
  }

  // ---------- what happened, one after another ----------

  const wait = (s) => [() => {}, s];
  function next() {
    while (queue.length) { const [f, gap = 0] = queue.shift(); f(); if (gap) { timer = setTimeout(next, gap * 1000); return; } }
    timer = 0;
    ask();
    k.idle();
  }
  function flush() { clearTimeout(timer); timer = 0; rush = true; const q = queue; queue = []; q.forEach(([f]) => f()); rush = false; }
  function deal(x, c, card, up = true) {
    if (cards.has(c)) return;
    const e = k.mkCard(32, "fan");
    cards.set(c, e);
    if (card.card) k.face(e, card.card);
    paint();
    const at = [...e.at];
    k.dealTo(e, at);
    if (up) { if (rush) k.upNow(e); else setTimeout(() => { k.turnUp(e); if (h) paint(); }, 130); }
    if (!rush) snd.fold(0, .25);
  }
  const onOffer = () => S.peel.side + (h.sides[S.peel.side].length - 1); // the last one there of its side
  /** Baccarat: a card that lay face down. If it was being peeled it turns over where it lies, large, for everybody to read, and then takes its place. */
  function turn(c, card) {
    const e = cards.get(c), big = k.peel.on() && k.peel.at();
    k.peel.see(null); peeling = ""; e.style.visibility = "";
    k.face(e, card.card);
    if (rush) return void (e.away = false, k.upNow(e), paint());
    if (big) { const [x, y, w] = big, s = w / parseFloat(e.style.getPropertyValue("--w")); e.away = true; e.style.zIndex = 37; k.put(e, x, y, -90, s); k.turnUp(e); k.mv(e, x, y, { s: s * .8, ms: 340 }); } else k.turnUp(e);
    snd.flip(); if (big) k.buzz(20);
    if (!big) setTimeout(() => { if (h) paint(); }, 130);
  }
  function land(c) { const e = cards.get(c); if (!e?.away) return; e.away = false; paint(); e.style.zIndex = 37; } // over the chips on its way: the next paint puts it down
  function openHole() {
    const e = cards.get("hole"), c = h.cards[1];
    if (!e || !c?.card || e.classList.contains("up")) return;
    k.face(e, c.card);
    rush ? k.upNow(e) : k.turnUp(e);
    if (!rush) snd.flip();
    paint();
  }
  function steps() {
    const Q = [], all = hands(), bank = all.find((x) => x.id === "bank"), rest = all.filter((x) => x.seat !== undefined), first = !cards.size;
    if (h.sides) {
      const [a, b] = ["player", "banker"].map((id) => all.find((x) => x.id === id));
      const peeled = S.peel || h.log.some((e) => e.type === "turn");
      if (a && peeled && !(first && h.phase === "done")) {
        const shut = (c) => !cards.get(c)?.classList.contains("up"), pairs = [a, b].flatMap((x) => x.cards.slice(0, 2).map((c) => [x, ...c]));
        if (first) for (const i of [0, 1]) for (const x of [a, b]) Q.push([() => deal(x, x.cards[i][0], {}, false), PACE.shut]);
        const open = (c, card) => { const big = k.peel.on() && peeling === c; Q.push([() => turn(c, card), big ? PACE.over : PACE.open]); if (big) Q.push([() => land(c), PACE.lands]); };
        for (const [, c, card] of pairs) if (card.card && shut(c)) open(c, card);
        if (!decided && pairs.every(([,, card]) => card.card)) Q.push([decide, PACE.sides]);
        for (const x of [a, b]) if (x.cards[2]) { const [c, card] = x.cards[2]; if (cards.has(c)) { if (card.card && shut(c)) open(c, card); } else Q.push([() => deal(x, c, card, !!card.card), card.card ? PACE.third : PACE.shut]); }
      } else if (a && first) {
        for (const i of [0, 1]) for (const x of [a, b]) Q.push([() => { deal(x, ...x.cards[i]); }, PACE.side]);
        Q.push([decide, PACE.sides]);
        for (const x of [a, b]) if (x.cards[2]) Q.push([() => { deal(x, ...x.cards[2]); }, PACE.third]);
      }
    } else if (bank) {
      const fresh = rest.flatMap((x) => x.cards.filter(([c]) => !cards.has(c)).map(([c, card]) => [x, c, card]));
      if (first) {
        for (const i of [0, 1]) { for (const x of rest) if (x.cards[i]) Q.push([() => deal(x, ...x.cards[i]), PACE.deal]); Q.push([() => deal(bank, bank.cards[i][0], i ? {} : bank.cards[0][1], !i), PACE.deal]); }
        Q.push(wait(PACE.dealt), [decide]);
        for (const x of rest) for (const [c, card] of x.cards.slice(2)) Q.push([() => deal(x, c, card), .2]); // the page came in the middle of the round
      } else for (const [x, c, card] of fresh) Q.push([() => deal(x, c, card), .2]);
      if (fresh.length && !first) Q.push(wait(.25));
      if (h.phase === "done") {
        Q.push([openHole, PACE.hole]);
        for (const [c, card] of bank.cards.slice(2)) Q.push([() => deal(bank, c, card), PACE.draw]);
      }
    }
    if (h.phase === "done") Q.push([settle, PACE.result]);
    return Q;
  }
  /** Who won: chips go between the bank and the others, and each plate says how much. */
  function settle() {
    if (told) return;
    const g = k.geo(), at = (seat) => g.seats[k.P[seat].i];
    if (!rush) for (const p of h.players) {
      if (p.bankroll) k.slide(k.mkChips(p.bankroll, ...k.outside(k.P[p.seat])), ...at(p.seat), 560);
      if (p.seat === h.bank || !p.bet) continue;
      const c = bets.get(p.seat);
      bets.delete(p.seat);
      if (c) { c.querySelector(".on")?.remove(); k.slide(c, ...at(p.net < 0 ? h.bank : p.seat), 560); }
      if (p.net > 0) k.slide(k.mkChips(p.net, ...at(h.bank)), ...at(p.seat), 560);
    }
    told = true;
    k.live(outcome());
    if (!rush && mine()?.net > 0) k.buzz([20, 50, 20]);
    paint(rush);
    k.redraw(S);
  }
  /** Baccarat before the commission: [total] of a tie that wins for the player's side, else null. */
  const low = () => { const n = h.won === "tie" && !h.fee ? points(h.sides.player.map((c) => c.card)) : 9; return n <= LOW_TIE ? [n] : null; };
  function outcome() {
    if (h.phase !== "done") return "";
    const me = mine(), bank = h.players.find((p) => p.seat === h.bank), won = h.won && (h.won === "tie" ? low() ? `Tie at ${low()[0]}: Player wins. ` : "Tie. " : `${spotName(h.won)} wins. `) || "";
    if (h.players.every((p) => !p.bet)) return "Nobody bet";
    if (me && me !== bank && me.bet) return won + (me.side.some((x) => x.net > 0) ? `${me.net > 0 ? `You win ${k.fmt(me.net)}` : me.net < 0 ? `You lose ${k.fmt(-me.net)}` : "You are even"} with the side bets` : me.net > 0 ? `You win ${k.fmt(me.net)}${h.fee && me.spot === "banker" && h.won === "banker" ? ` (${h.fee}% commission)` : ""}` : me.net < 0 ? `You lose ${k.fmt(-me.net)}` : "Your bet comes back");
    return `${won}${me === bank ? "You" : "The bank"} ${bank.net > 0 ? `win${me === bank ? "" : "s"} ${k.fmt(bank.net)}` : bank.net < 0 ? `lose${me === bank ? "" : "s"} ${k.fmt(-bank.net)}` : `break${me === bank ? "" : "s"} even`}`;
  }

  // ---------- your bet, and your buttons ----------

  const form = el("section", { class: "wager", "aria-label": "Your bet", hidden: true }), play = el("section", { class: "act21", "aria-label": "Your action", hidden: true });
  k.choose.append(form, play);
  const said = el("b"), sizes = el("div", { role: "group", "aria-label": "How much" }), spots = el("div", { role: "group", "aria-label": "Bet" });
  const own = el("input", { type: "text", autocomplete: "off", maxlength: 10, "aria-label": "Another amount", placeholder: "Other" });
  const change = button("Change", () => { changing = true; ask(); }), done = el("p", {}, said, change);
  // Side bets: a small button beside your plate, and in place of the rows for the bet one row for each of them.
  const rows = el("div", { class: "asides", role: "group", "aria-label": "Side bets", hidden: true }), door = el("button", { type: "button", class: "sidedoor", onclick: () => { more = !more; fill(); } });
  form.append(done, sizes, spots, rows, door);
  const total = () => Object.values(extra).reduce((n, x) => n + x, 0);
  const sideSizes = () => { const m = h.side_max; return [...new Set([Math.floor(m / 5), Math.floor(m / 2), m])].filter(Boolean); };
  function side(id, n) { if (extra[id] === n) delete extra[id]; else extra[id] = n; fill(); }
  function fillSide(rebuild) {
    door.hidden = !h.side_max || !done.hidden;
    if (door.hidden) more = false;
    rows.hidden = !more;
    form.classList.toggle("more", more);
    if (more) sizes.hidden = spots.hidden = true;
    if (!rebuild) return;
    door.replaceChildren(more ? "Done" : total() ? `Side bets ${num(total())}` : "Side bets", el("kbd", {}, "S"));
    door.setAttribute("aria-expanded", String(more));
    const list = more ? sideSizes() : [];
    rows.replaceChildren(...(more ? Object.keys(EXTRAS).filter((id) => /_pair$/.test(id) === !!h.sides) : []).map((id, r) => el("div", { role: "group", "aria-label": EXTRAS[id][0] }, el("p", {}, el("b", {}, EXTRAS[id][0]), el("small", {}, EXTRAS[id][1])),
      ...list.map((n, i) => el("button", { type: "button", "aria-pressed": String(extra[id] === n), onclick: () => side(id, n) }, num(n), el("kbd", {}, String(r * list.length + i + 1)))))));
  }
  const big = () => S.table.stakes.big_blind;
  const even = (n) => (h.sides ? n : n - n % 2); // half of a blackjack bet must be payable
  const top = () => Math.max(...Object.values(h.most)); // the most on any spot
  const quick = () => { const m = top(), list = (k.geo().big ? [1, 2, 5, 10] : [1, 2, 5]).map((n) => even(n * big())).filter((n) => n < m); return [...list, m].filter(Boolean); };
  own.oninput = () => { const n = amount(own.value); bet = n > 0 ? even(n) : 0; fill(false); };
  function set(n) { bet = Math.min(top(), Math.max(even(big()) || 2, even(n))); own.value = ""; fill(); }
  /** How much of `n` more chips on the table would come from your bankroll. */
  const beyond = (n, out = 0) => (h.own === null || h.own === undefined ? 0 : Math.min(n, Math.max(0, out + n - h.own)));
  const blue = (words) => { const e = el("i", { class: "bk" }, words); e.style.setProperty("--n", words.length); return e; }; // --n: how small it must be to fit
  /** One row for how much, one to place it. In baccarat what you press is what you bet on. */
  function fill(rebuild = true) {
    const m = top(), me = mine(), list = quick(), out = !!me.said && !changing;
    done.hidden = !out;
    sizes.hidden = spots.hidden = out;
    const debts = beyond(me.bet + aside(me));
    said.replaceChildren(me.bet ? `Your bet: ${num(me.bet)}${h.sides ? ` on ${spotName(me.spot).toLowerCase()}` : ""}` : "No bet this time", me.side.length ? `, ${num(aside(me))} at the side` : "", debts ? " " : "", debts ? blue(`${num(debts)} from your bankroll`) : "");
    fillSide(rebuild);
    if (out) return;
    if (rebuild) {
      sizes.replaceChildren(...list.map((n, i) => el("button", { type: "button", "aria-pressed": String(n === bet), onclick: () => set(n) }, n === m ? `Max ${num(n)}` : num(n), el("kbd", {}, String(i + 1)))), own);
      own.inputMode = keys();
    } else for (const b of sizes.querySelectorAll("button")) b.setAttribute("aria-pressed", "false");
    const b = (label, small, key, n, spot) => el("button", { type: "button", class: `a ${n === 0 ? "no" : spot || "hand"}`, disabled: n !== 0 && !good(spot), onclick: () => place(n, spot) }, el("span", {}, label), small && el("small", {}, small), el("kbd", {}, key));
    const bets = m && bet <= m ? `Bet ${num(bet)}` : m === h.max_bet ? `Max bet ${num(m)}` : h.own != null ? `Your limit allows ${num(m)}` : h.max_bet ? `You have ${num(me.stack + me.bet)}` : `The most is ${num(m)}`, debt = bet > 0 && bet <= m && beyond(bet + total()), over = bet > 0 && bet <= m && !good("player") && `max ${num(h.funds)} in all`; // over: only the side bets are too much
    spots.replaceChildren(b("No bet", "", "N", 0), ...(h.sides ? Object.entries(SPOTS).map(([id, [name, pays, key]]) => b(name, over || (bet > h.most[id] ? h.most[id] || !m ? `max ${num(h.most[id])}` : "not this time" : debt ? blue(`${num(debt)} bankroll`) : !h.fee ? OLD_PAYS[id] : id === "banker" && bet % 20 ? `wins ${num(Math.floor(bet * (100 - h.fee) / 100) || 1)}` : pays), key, null, id)) : [b(bets, over || (debt ? blue(`${num(debt)} from your bankroll`) : total() && bet <= m ? `and ${num(total())} at the side` : ""), "\u21b5", null)]));
  }
  /** Can what is chosen be bet, with the side bets? */
  const good = (spot) => bet > 0 && bet <= (h.most[spot || "hand"] ?? top()) && !(h.funds != null && total() && bet + total() > h.funds);
  /** n: 0 for no bet, else what is chosen. */
  async function place(n, spot) {
    if (form.hidden || !done.hidden || performance.now() - since < EARLY || n !== 0 && !good(spot)) return;
    const reply = await run(k.send("house_bet", { hand: h.hand, amount: n ?? bet, ...(spot && { spot }), ...(n !== 0 && total() && { sides: extra }) }), null, "", { no_room: "That is more than you can bet. Pick a smaller bet.", stale: "The cards are out already.", illegal: "That bet cannot be placed." });
    if (reply) { changing = false; own.value = ""; own.blur(); if (h) ask(); }
  }
  const moves = [["stand", "Stand", "S"], ["hit", "Hit", "H"], ["double", "Double", "D"], ["split", "Split", "P"], ["book", "Book", "B"]].map(([id, name, kbd]) => {
    const b = el("button", { type: "button", class: `a ${id}`, onclick: () => move(id) }, el("span", {}, name), el("small"), el("kbd", {}, kbd));
    play.append(b);
    return [id, b];
  });
  function move(id) {
    const turn = S?.turn_id;
    if (play.hidden || sent === turn || performance.now() - since < EARLY || !h.legal?.[id]) return;
    if (id === "book") id = h.legal.book; // the server says which one it is
    sent = turn;
    play.classList.add("wait");
    Promise.resolve(k.send("house_act", { turn_id: turn, action: id })).catch((e) => {
      if (sent === turn) sent = "";
      if (!["stale", "not_your_turn"].includes(e.message)) k.note("That did not go through. Try again", 2200);
      ask();
    });
  }
  /** Would this be a split, if the bank could pay it? */
  const pair = () => { const L = mine().hands; return L.length === 1 && worth([L[0].cards[0].card])[0] === worth([L[0].cards[1].card])[0]; };
  /** Somebody's first rounds of blackjack in this browser: there Book is the white button. */
  let counted = "", learning = false;
  function learns() {
    if (counted === h.hand) return learning;
    counted = h.hand;
    try { const n = +localStorage.getItem(BOOKED) || 0; learning = n < 3; if (learning) localStorage.setItem(BOOKED, n + 1); } catch { learning = false; }
    return learning;
  }
  /** Shows what you can do now, once everything has been dealt. */
  function ask() {
    const busy = !!timer, me = mine(), betting = !busy && h?.phase === "bets" && !!h.most && !!me, act = !busy && !!h?.legal && sent !== S.turn_id;
    if (betting && form.hidden) since = performance.now();
    if (act && play.hidden) since = performance.now();
    form.hidden = !betting;
    play.hidden = !act;
    play.classList.remove("wait");
    if (betting) {
      if (asked !== h.hand) { asked = h.hand; changing = more = false; extra = {}; own.value = ""; bet = Math.min(even(bet) || even(2 * big()), top(), Math.max(even(h.own ?? Infinity), even(big()) || 2)); /* beyond your chips only when you say so */ snd.turn(); k.buzz([12, 60, 12]); k.live("Place your bet"); }
      else if (bet > top() && !own.value) bet = top();
      if (document.activeElement !== own) fill(); else fill(false);
    }
    if (act) {
      const l = h.legal;
      play.classList.toggle("learns", learns());
      for (const [id, b] of moves) {
        const does = id === "book" ? l.book : id, cost = does === "double" || does === "split" ? l[does] : 0;
        b.disabled = !l[id];
        if (id === "book") b.firstChild.textContent = `Book: ${does[0].toUpperCase()}${does.slice(1)}`; // always in the same place, so one can just go on pressing it
        const more = cost && beyond(cost, me.bet + aside(me));
        if (more) b.children[1].replaceChildren(cost > more ? `+${k.fmt(cost - more)}` : "", blue(`+${k.fmt(more)} bankroll`));
        else b.children[1].textContent = cost ? `+${k.fmt(cost)}` : l.full && (id === "double" || id === "split" && pair()) ? "Bank is short" : "";
      }
      if (asked !== S.turn_id) { const same = asked.startsWith?.(h.hand + ":"); asked = S.turn_id; if (!same) { snd.turn(); k.buzz([12, 60, 12]); } k.live("Your turn"); }
    }
    clock();
  }
  function clock() {
    clearInterval(ticker);
    ticker = 0;
    if (h?.phase !== "bets") return;
    const f = () => { k.under(); };
    f();
    ticker = setInterval(f, 250);
  }
  const KEYS = { n: () => place(0), enter: () => (more ? door.click() : h.sides || place(null)), c: () => change.click(), arrowup: () => set(bet + big()), arrowright: () => set(bet + big()), arrowdown: () => set(bet - big()), arrowleft: () => set(bet - big()) };
  for (const [id, [,, c]] of Object.entries(SPOTS)) KEYS[c.toLowerCase()] = () => h.sides && place(null, id);
  for (const i of [1, 2, 3, 4, 5]) KEYS[i] = () => { if (more) return rows.querySelectorAll("button")[i - 1]?.click(); const n = quick()[i - 1]; if (n) set(n); };
  KEYS[6] = () => more && rows.querySelectorAll("button")[5]?.click();
  KEYS.s = () => door.hidden || door.click();
  const MOVES = Object.fromEntries(moves.map(([id, b]) => [b.lastChild.textContent.toLowerCase(), () => move(id)]));
  /** True when the key belonged to the round. app.js asks, before its own keys: S, H and P mean something else there. */
  function onKey(e) {
    const c = e.key.toLowerCase(), waits = form.hidden && play.hidden, soon = waits && h?.phase === "play" && mine()?.bet > 0 && MOVES[c]; // pressed too early: not the settings either
    if (soon) return true;
    if (waits || (c === "enter" || c.startsWith("arrow")) && (e.target !== document.body && !form.contains(e.target) || c === "enter" && e.target.closest?.("button"))) return false;
    const f = !play.hidden ? MOVES[c] : (c === "c") !== done.hidden ? KEYS[c] : null;
    if (!f) return false;
    f();
    return true;
  }
  own.onkeydown = (e) => { if (e.key === "Enter" && !h.sides) { e.preventDefault(); place(null); } };

  function clear() {
    clearTimeout(timer);
    clearInterval(ticker);
    timer = ticker = 0;
    queue = [];
    for (const e of [...cards.values(), ...tags.values(), ...bets.values()]) e.remove();
    cards.clear(); tags.clear(); bets.clear();
    clearTimeout(line);
    k.root.classList.remove("topped", "sidewon");
    if (peeling) k.peel.see(null);
    peeling = "";
    h = null;
    key = "";
    told = true;
    decided = false;
    form.hidden = play.hidden = cap.hidden = true;
  }
  clear();
  function tell(state) {
    if (told || !h || h.phase !== "done") return state;
    const before = new Map(h.players.map((p) => [p.person, Math.max(0, p.stack - (p.bankroll || 0) - p.net - (p.seat !== h.bank ? p.bet + aside(p) : h.max_bet ? 0 : h.cap))]));
    return { ...state, people: state.people.map((p) => (before.has(p.id) ? { ...p, stack: before.get(p.id) } : p)) };
  }

  return {
    /** The newest state. Gives it back as the table should draw it: with the stacks from before the end while that is still to be told. Then play(). */
    take(state, still) {
      const v = state.house, now = v ? [v.hand, v.turn, v.phase].join() : "";
      news = !!v && now !== key;
      if (news || !v) flush();
      if (h && h.hand !== v?.hand) clear();
      S = state;
      if (!v) return state;
      h = v;
      for (const p of v.players) p.side ||= []; // the last round of the version before has none
      key = now;
      if (news) told = still || v.phase !== "done" || v.players.every((p) => !p.bet);
      return tell(state);
    },
    /** What the state brought, on the table that has just been drawn. */
    play(still) {
      if (!news) { paint(); if (!timer) ask(); return; }
      news = false;
      const over = told && h.phase === "done";
      queue = over && !still ? [] : steps();
      if (still) { rush = true; const q = queue; queue = []; q.forEach(([f]) => f()); rush = false; }
      paint(still);
      if (queue.length) { form.hidden = play.hidden = true; timer = setTimeout(next, 0); } else ask();
    },
    /** Nobody looks: everything to its end. */
    finish() { if (timer) { flush(); paint(true); ask(); } },
    /** What the plate of this seat says instead of the name, and how it looks. */
    plate(seat) {
      const p = h?.players.find((x) => x.seat === seat), over = h?.phase === "done" && told;
      if (!p) return { out: true, word: "" };
      const word = over ? p.bet || seat === h.bank && h.players.some((q) => q.bet) ? p.net ? (p.net > 0 ? "+" : "\u2212") + k.fmt(Math.abs(p.net)) : "Even" : "" : seat === h.bank ? "Bank" : p.said && !p.bet ? "No bet" : "";
      return { word, win: over && p.net > 0, out: seat !== h.bank && !p.bet && (p.said || h.phase !== "bets") };
    },
    /** The line under the board. */
    question() {
      if (!h) return "";
      if (h.phase === "done") return told ? outcome() : "";
      if (h.phase === "bets") { const n = h.players.filter((p) => p.seat !== h.bank && !p.said).length; return mine()?.said || h.bank === S.you.seat ? `Waiting for ${n}. ${secs()}` : `Place your bets against ${nameOf(h.bank)}. ${secs()}`; }
      return timer || h.sides ? "" : h.legal ? h.players.find((p) => p.seat === S.you.seat).hands.length > 1 ? `Your ${h.at ? "second" : "first"} hand` : "Your turn" : k.geo().big ? `${nameOf(h.to_act)} is playing` : "";
    },
    /** Baccarat: where the card lies large that is being peeled. Below everybody's chips: on a wide table on its own side of your plate, on a phone above it. */
    room(ratio) {
      const g = k.geo(), low = g.bets[0][1] + (g.big ? 44 : 60), end = g.seats[0][1] + (g.big ? 12 : -25), tall = end - low;
      if (!g.big) return { x: g.cx, y: low + tall / 2, w: tall * ratio, h: tall };
      const h = Math.min(160, tall), w = h * ratio;
      return { x: g.cx + ((peeling || onOffer()).startsWith("banker") ? 1 : -1) * (84 + w / 2), y: low + h / 2, w, h };
    },
    /** It has been taken up: its place in the row is empty. */
    lift() {
      peeling = onOffer();
      const e = cards.get(peeling);
      if (e) e.style.visibility = "hidden";
    },
    layout() { if (h) paint(true); },
    key: onKey,
    /** Split or long hands beside the words under the bank's cards, on a phone. */
    crowded: () => !!h?.players.some((p) => k.P[p.seat].i % 4 === 1 && (p.hands.length > 1 || p.hands[0]?.cards.length > 3)),
    /** The end has been said, though it is still being shown. */
    told: () => told && h?.phase === "done",
    busy: () => !!timer || news, // news: about to be told
    destroy() { clear(); form.remove(); play.remove(); cap.remove(); },
  };
}
