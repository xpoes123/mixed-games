// A hand of open-face Chinese: everybody's rows, your cards to set, and the end, in place of the oval that table.js draws.
// table.js keeps the clock's sounds and what is asked after a hand. `k` is what it lends, see the end of mountTable. openface.js lends the same for a match beside the game,
// and `stands` and `outWords`: how to write what is beside a name, and what the button on your own rows is called.
import { button, dialog, el } from "./panel.js";
import { ROOM, best, chain, isJoker, royalty, word } from "./ofcscore.js";
import { num, signed } from "./money.js";
import { art, face } from "./table.js";
import { snd } from "./sound.js";

// Seconds before what follows, at the end of a hand. show_time in poker/ofc.py adds up the same ones, so change both.
const PACE = { hidden: .9, open: .3, row: 1.1, sum: .9, chips: .8 };
const ROWS = ["Front", "Middle", "Back"], CELLS = "23456789TJQKA";
const EARLY = 350; // a press this soon was meant for what was there before
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const plus = (n) => (n > 0 ? "+" : n < 0 ? "\u2212" : "") + Math.abs(n);
const codes = (faces) => faces.map((c) => c.card);

/** What this seat got for each row, against everybody: the row itself and the royalties in it, less theirs. All seats together get nothing. */
function rowPoints(h, seat, row) {
  const extra = (s) => h.players.find((p) => p.seat === s).result.rows[row].royalty;
  return h.pairs.reduce((n, x) => (x.a === seat ? n + x.rows[row] + extra(x.a) - extra(x.b) : x.b === seat ? n - x.rows[row] + extra(x.b) - extra(x.a) : n), 0);
}
/** The pairs this seat is in, as it sees them. */
const against = (h, seat) => h.pairs.filter((x) => x.a === seat || x.b === seat).map((x) => {
  const k = x.a === seat ? 1 : -1;
  return { seat: k > 0 ? x.b : x.a, rows: k * x.rows.reduce((a, b) => a + b), scoop: k * x.scoop, royalties: k * x.royalties, points: k * x.points };
});

function makeCard(code, place) {
  const e = el("div", { class: "card up flat", role: "img" });
  e.innerHTML = '<div class="in"><div class="f"></div></div>';
  e.place = place;
  paintCard(e, code);
  return e;
}
/** `stands`: what a joker was, when the hand is over. */
function paintCard(e, code, stands = "") {
  face(e, code);
  e.setAttribute("aria-label", isJoker(code) ? `Joker${stands ? `, ${stands}` : ""}` : code);
}
/** What a joker is, written on it. */
const inWords = (code) => code.replace("T", "10").replace(/[shdc]$/, (x) => ({ s: "\u2660", h: "\u2665", d: "\u2666", c: "\u2663" })[x] + "\ufe0e");

/** One player's rows, with a line above them: name, chips and time. */
function board(large) {
  const name = el("b"), chips = el("span"), dealer = el("i", { title: "The button, sets last" }, "D"), tag = el("em"), secs = el("small"), time = el("u", {}, el("s")), more = el("div", { class: "more" });
  const rows = ROWS.map((title, row) => {
    const slots = Array.from({ length: ROOM[row] }, () => el("div", { class: "slot3" })), label = el("p");
    return { slots, label, el: el("div", { class: "row3", "data-row": row, "aria-label": title }, ...slots, label) };
  });
  const veil = el("div", { class: "veil", hidden: true }), body = el("div", { class: "rows3" }, ...rows.map((r) => r.el), veil);
  return { el: el("section", { "data-seat": "", class: `board3${large ? " mine3" : ""}` }, el("header", {}, dealer, name, chips, tag, secs, more, time), body), name, chips, dealer, tag, secs, time: time.firstChild, line: time, more, rows, veil, body };
}

export function mountOfc(k) {
  const root = el("section", { class: "ofc", "aria-label": "Open-face Chinese", hidden: true }), others = el("div", { class: "others3" }), own = board(true);
  const line = el("p", { class: "say3", role: "status" }), hand = el("div", { class: "hand3" }), sums = el("div", { class: "sums3", hidden: true });
  const set = button("Set", () => send(), "btn white set3"), suits = button("By suit", () => { suited = !suited; render(); }, "btn suits3");
  const out = el("button", { type: "button", class: "out3", onclick: () => k.sitOut() }, el("i"), k.outWords || "Sit out next hand");
  const tray = el("div", { class: "tray3" }, line, hand, sums, el("div", { class: "acts3" }, suits, set));
  root.append(others, own.el, tray);
  own.more.append(out);
  k.root.append(root);
  let h = null, S = null, key = "", news = false, told = true, queue = [], timer = 0, ticker = 0, asked = "", since = 0;
  let seen = { open: true, rows: 3, sum: true }; // how much of the end is shown
  let mark = "", put = [], order = [], sel = null, sent = "", suited = false; // your cards: which row each is in, in what order they were put there, and the one you hold
  let cols = 5, words = "", wordsTill = 0, boards = new Map(), cards = new Map(), full = new Map(), drag = null;

  const mine = () => h?.mine, main = () => h.players.find((p) => p.seat === S.you.seat && p.person === S.you.id) || h.players[0], isMe = (p) => p.seat === S.you.seat && p.person === S.you.id;
  const nameOf = (seat) => { const p = h.players.find((x) => x.seat === seat); return isMe(p) ? "You" : p.name; };
  const need = () => (!mine().round ? 13 : mine().round === 1 ? 5 : 2), many = () => put.filter((r) => r !== null).length;
  const free = () => !!mine()?.cards.length && sent !== mark && h.phase === "play";
  /** Your rows without what you are setting now, and with it. */
  const kept = () => main().rows.map(codes), with_ = () => kept().map((r, i) => [...r, ...order.filter((n) => put[n] === i).map((n) => mine().cards[n].card)]);

  // ---------- setting cards ----------

  function move(n, row) {
    sel = null;
    if (row === null) { put[n] = null; order = order.filter((x) => x !== n); return render(); }
    if (put[n] === row) return render();
    const there = order.filter((x) => put[x] === row), from = put[n];
    if (main().rows[row].length + there.length >= ROOM[row]) {
      if (!there.length) { say("That row is full"); return render(); }
      const x = there.at(-1); // changes places with the last one
      put[x] = from;
      if (from === null) order = order.filter((y) => y !== x);
    }
    put[n] = row;
    order = [...order.filter((x) => x !== n), n];
    if (many() > need()) { const x = order[0]; put[x] = null; order = order.slice(1); } // the first one comes back
    k.buzz(6);
    render();
  }
  function tap(n) {
    if (sel !== null && sel !== n && put[n] !== null) {
      const a = sel, row = put[n];
      if (put[a] !== row && main().rows[row].length + order.filter((x) => put[x] === row).length < ROOM[row]) return move(a, row); // the row was meant
      // else they change places
      sel = null;
      [put[a], put[n]] = [put[n], put[a]];
      order = order.map((x) => (x === n ? a : x === a ? n : x));
      return render();
    }
    sel = sel === n ? null : n;
    render();
  }
  const back = () => { const n = sel !== null && put[sel] !== null ? sel : order.at(-1); if (n !== undefined) move(n, null); };
  const ready = () => free() && mine().now && many() === need();
  async function send() {
    if (!ready() || performance.now() - since < EARLY) return;
    const was = mark, at = (row) => order.filter((n) => put[n] === row);
    sent = mark;
    sel = null;
    render();
    try { await k.send("ofc_set", { hand: h.hand, round: mine().round, front: at(0), middle: at(1), back: at(2) }); }
    catch (e) {
      if (sent === was) sent = "";
      if (h) { say(e.message === "stale" || e.message === "not_your_turn" ? "Your turn was over" : "That did not go through. Try again", 2400); render(); }
    }
  }
  /** Which cards lie in the tray, in the order you see them. */
  function sorted() {
    const L = mine().cards.map((_, n) => n), rank = (n) => (isJoker(mine().cards[n].card) ? 99 : CELLS.indexOf(mine().cards[n].card[0])), suit = (n) => (isJoker(mine().cards[n].card) ? -1 : "shdc".indexOf(mine().cards[n].card[1]));
    return L.sort((a, b) => (suited && !mine().round && suit(a) - suit(b)) || rank(b) - rank(a) || suit(a) - suit(b));
  }

  root.addEventListener("pointerdown", (e) => {
    if (drag || e.button || e.target.closest("button") || !h) return;
    const card = e.target.closest(".card"), n = free() && card?.n !== undefined ? card.n : null;
    drag = { id: e.pointerId, n, card, x: e.clientX, y: e.clientY, on: false, row: e.target.closest(".mine3 .row3")?.dataset.row, tray: !!e.target.closest(".tray3") };
    if (n !== null) try { root.setPointerCapture(e.pointerId); } catch { /* it is gone already */ }
  });
  const scale = () => root.getBoundingClientRect().width / root.offsetWidth || 1;
  /** The row under this point, "tray", or null. */
  function under(x, y) {
    const inside = (r, m) => x > r.left - m && x < r.right + m && y > r.top - m && y < r.bottom + m;
    const row = own.rows.findIndex((r) => inside(r.el.getBoundingClientRect(), 2));
    return row >= 0 ? row : inside(tray.getBoundingClientRect(), 0) ? "tray" : null;
  }
  const aim = (row) => own.rows.forEach((r, i) => r.el.classList.toggle("aim", i === row));
  root.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id || drag.n === null) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.on && Math.hypot(dx, dy) < 8) return;
    if (!drag.on) { drag.on = true; sel = null; root.querySelectorAll(".picked").forEach((c) => c.classList.remove("picked")); drag.card.classList.add("held"); }
    drag.card.style.transform = `translate(${dx / scale()}px, ${dy / scale()}px) scale(1.06)`;
    aim(under(e.clientX, e.clientY));
  });
  function letGo(e, off) {
    if (!drag || e.pointerId !== drag.id) return;
    const { n, on, row, tray: inTray } = drag;
    drag = null;
    aim(null);
    if (off || !free()) { if (on) render(); return; }
    if (on) {
      const to = under(e.clientX, e.clientY);
      return to === null || to === "tray" ? move(n, to === null ? put[n] : null) : move(n, to);
    }
    if (n !== null) return tap(n);
    if (sel === null) return;
    if (row !== undefined) move(sel, +row);
    else if (inTray && put[sel] !== null) move(sel, null);
  }
  root.addEventListener("pointerup", (e) => letGo(e));
  root.addEventListener("pointercancel", (e) => letGo(e, true));

  // ---------- drawing ----------

  function rects() { const m = new Map(); for (const [i, c] of cards) if (c.isConnected) m.set(i, c.getBoundingClientRect()); return m; }
  function cardOf(f) {
    let c = cards.get(f.i);
    if (!c) cards.set(f.i, c = makeCard(f.card, f.i));
    return c;
  }
  const lay = (slot, c) => { if (!c) { if (slot.firstChild) slot.replaceChildren(); } else if (slot.firstChild !== c || slot.childNodes.length > 1) slot.replaceChildren(c); };
  function render(still = false) {
    if (!h || root.hidden) return;
    const before = still || calm.matches || document.hidden ? null : rects(), had = new Set([...cards].filter(([, c]) => c.isConnected).map(([i]) => i));
    const over = h.phase === "done", first = main(), used = new Set();
    root.classList.toggle("over3", over);
    for (const p of h.players) {
      const b = p === first ? own : boards.get(p.seat), hid = p.fantasy && !p.rows.some((r) => r.length) || over && p.fantasy && !seen.open && !isMe(p);
      const last = !over && h.log.findLast((e) => e.seat === p.seat), fresh = new Set(last && last.round === lately(p) ? last.rows.flat() : []);
      p.rows.forEach((faces, row) => {
        const mineNow = p === first && free() ? order.filter((n) => put[n] === row) : [], laid = mine()?.rows && isMe(p) ? mine().rows[row] : hid ? [] : faces;
        const list = [...laid.map((f) => [f]), ...mineNow.map((n) => [mine().cards[n], n])];
        b.rows[row].slots.forEach((slot, i) => {
          const [f, n] = list[i] || [];
          if (!f) return lay(slot, null);
          const c = cardOf(f);
          used.add(f.i);
          c.n = n;
          c.classList.toggle("short", p !== first);
          c.classList.toggle("move", n !== undefined);
          c.classList.toggle("picked", n !== undefined && n === sel);
          c.classList.toggle("new", p !== first && fresh.has(f.i));
          lay(slot, c);
        });
        const r = over && p.result.rows[row], shown = r && seen.rows > row;
        if (r) { let j = 0; faces.forEach((f) => { if (isJoker(f.card)) { const s = shown && !p.result.foul ? r.stands[j++] : ""; const c = cards.get(f.i); if (c) { c.dataset.stands = s ? inWords(s) : ""; } } }); }
        b.rows[row].el.classList.toggle("lit", over && !told && seen.rows === row + 1 && !seen.sum);
        label(b.rows[row].label, p, row, shown);
      });
      b.veil.hidden = !hid || isMe(p) && !over;
      if (hid) b.veil.textContent = `${p.fantasy} cards, hidden until the end`;
      head(b, p);
    }
    trayCards(used);
    for (const [i, c] of cards) if (!used.has(i)) { c.remove(); cards.delete(i); }
    bottom();
    if (before) glide(before, had);
  }
  /** The last round that this player has set cards in, while it is still news: until they set the next ones. */
  const lately = (p) => h.log.findLast((e) => e.seat === p.seat)?.round;
  function glide(before, had) {
    const z = scale();
    let n = 0;
    for (const [i, c] of cards) {
      if (c.classList.contains("held")) { c.classList.remove("held"); c.style.transform = ""; }
      const a = before.get(i), b = c.getBoundingClientRect();
      if (a && had.has(i)) {
        const dx = (a.left - b.left) / z, dy = (a.top - b.top) / z;
        if (Math.hypot(dx, dy) > 2) c.animate([{ transform: `translate(${dx}px, ${dy}px) scale(${a.width / b.width})`, transformOrigin: "0 0", zIndex: 5 }, { transform: "none", transformOrigin: "0 0", zIndex: 5 }], { duration: 190, easing: "cubic-bezier(.2,.8,.3,1)" });
      } else c.animate([{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" }], { duration: 200, delay: 35 * n++, fill: "backwards", easing: "ease-out" });
    }
  }
  /** Beside each row: what it is and its royalties, and at the end the points it brought. */
  function label(node, p, row, shown) {
    const large = p === main(), bits = [];
    if (h.phase === "done") {
      const r = p.result.rows[row];
      if (shown) {
        if (large) bits.push(el("span", {}, p.result.foul ? (row ? "" : "Fouled") : r.name), !!r.royalty && el("small", {}, `royalty ${r.royalty}`));
        const n = rowPoints(h, p.seat, row);
        bits.push(el("b", { class: n > 0 ? "up3" : n < 0 ? "down3" : "" }, n ? plus(n) : "0"));
      }
    } else if (large && isMe(p)) {
      const all = mine()?.rows?.some((r) => r.length) ? mine().rows.map(codes) : with_();
      if (all[row].length === ROOM[row]) { const c = chain(all), v = c ? c[row] : best(all[row]), n = c ? royalty(row, v) : 0; bits.push(el("span", {}, word(v)), !!n && el("small", {}, `royalty ${n}`)); }
      else bits.push(el("i", {}, ROWS[row]));
    }
    node.replaceChildren(...bits.filter(Boolean));
  }
  const land = (p) => h.phase === "done" && seen.sum && p.result.next;
  function head(b, p) {
    b.el.dataset.seat = p.seat;
    const over = h.phase === "done", who = S.people.find((x) => x.id === p.person);
    b.name.textContent = isMe(p) ? "You" : p.name;
    b.chips.hidden = !!(land(p) && b !== own); // no room for both on a phone
    b.chips.textContent = (k.stands || k.fmt)(over && !told ? p.stack - p.result.net - p.result.bankroll : p.stack);
    b.dealer.hidden = h.button !== p.seat;
    const net = over && told ? p.result.net : 0;
    b.tag.textContent = over ? (net ? signed(net) : told ? "Even" : p.result.foul && seen.rows ? "Fouled" : "") : p.fantasy ? "Fantasyland" : who && (who.left ? "Left" : !who.connected || who.away ? "Away" : "");
    b.tag.className = net > 0 ? "up3" : net < 0 ? "down3" : "";
    b.el.classList.toggle("acts", !over && (h.to_act === p.seat || !!S.passing?.waiting.some((x) => x.seat === p.seat)));
    b.el.classList.toggle("fouled", over && p.result.foul && seen.rows > 0);
    if (land(p)) b.tag.textContent += `${b.tag.textContent ? ", " : ""}Fantasyland${b === own ? " next" : ""}`;
  }
  function trayCards(used) {
    const L = free() ? sorted() : [], left = free() && many() === need(), dead = !free() && h.phase === "play" ? mine()?.dead || [] : [];
    const slots = L.map((n) => {
      const s = el("div", { class: "slot3" });
      if (put[n] !== null) return s;
      const c = cardOf(mine().cards[n]);
      used.add(mine().cards[n].i);
      c.n = n;
      c.classList.remove("short", "new");
      c.classList.add("move");
      c.classList.toggle("picked", n === sel);
      s.classList.toggle("gone", left);
      s.append(c);
      return s;
    });
    if (dead.length && !mine().cards.length) slots.push(...dead.map((f) => { const c = cardOf(f); used.add(f.i); c.n = undefined; c.classList.remove("move", "picked", "short", "new"); return el("div", { class: "slot3 gone was" }, c); }));
    hand.classList.toggle("was", !L.length);
    hand.style.setProperty("--cols", Math.max(1, Math.min(cols, slots.length)));
    hand.replaceChildren(...slots);
    hand.hidden = h.phase === "done";
  }
  function bottom() {
    const m = mine(), over = h.phase === "done", open = free(), all = open && with_(), foul = open && many() && !chain(all), lost = open && !chain(kept());
    suits.hidden = !(open && !m.round);
    suits.textContent = suited ? "By rank" : "By suit";
    set.hidden = !m || over;
    set.disabled = !ready();
    set.classList.toggle("bad", !!foul && !lost);
    const turn = h.to_act !== null && nameOf(h.to_act);
    set.replaceChildren(sent === mark && m?.cards.length ? "Setting" : !m?.cards.length ? "Set" : foul && !lost ? "Set it as a foul" : "Set", el("kbd", {}, "\u21b5"));
    const wait = (S.passing?.waiting || []).map((x) => nameOf(x.seat));
    let t;
    if (performance.now() < wordsTill) t = words;
    else if (over) t = told ? outcome() : "";
    else if (lost) t = "Your hand is fouled. Set the rest all the same";
    else if (foul) t = "A foul: back must beat middle, middle front";
    else if (open && !m.now) t = `${turn} sets. Place yours ahead`;
    else if (open) t = many() === need() ? (m.round === 1 ? "" : `${m.cards.length - need() > 1 ? `${m.cards.length - need()} cards go` : "One card goes"} away face down`) : !m.round ? `Fantasyland: set 13 of ${m.cards.length}` : m.round === 1 ? "Set all five" : "Set two, one goes away";
    else t = turn ? (turn === "You" ? "" : `${turn} sets`) : wait.length ? `Waiting for ${wait.join(" and ")}` : "";
    line.textContent = t;
    line.classList.toggle("bad", !!(foul && !lost) && performance.now() >= wordsTill);
    out.hidden = !(h.players.some(isMe) && h.phase === "play" && S.you.can.includes(S.you.sitting_out ? "sit_in" : "sit_out"));
    out.setAttribute("aria-pressed", String(!!S.you.sitting_out));
    sums.hidden = !over;
    if (over) summary();
  }
  const cell = (n) => el("td", { class: n > 0 ? "up3" : n < 0 ? "down3" : "" }, n ? plus(n) : "0");
  /** How the points came together: against each of the others, or for who watches what each player has. */
  function summary() {
    const me = h.players.find(isMe), table = el("table");
    if (seen.sum && me) {
      const list = against(h, me.seat);
      const heads = ["Rows", "Scoop", "Royalties", "Points"];
      if (root.classList.contains("wide3")) table.append(el("tr", {}, el("th", {}, h.point === 1 ? "" : `Point ${num(h.point)}`), ...list.map((x) => el("th", {}, nameOf(x.seat)))), ...["rows", "scoop", "royalties", "points"].map((what, i) => el("tr", {}, el("th", {}, heads[i]), ...list.map((x) => cell(x[what])))));
      else table.append(el("tr", {}, el("th", {}, `${h.point === 1 ? "" : `Point ${num(h.point)}`}`), ...heads.map((x) => el("th", {}, x))),
        ...list.map((x) => el("tr", {}, el("th", {}, nameOf(x.seat)), cell(x.rows), cell(x.scoop), cell(x.royalties), cell(x.points))));
    } else if (seen.sum) table.append(el("tr", {}, el("th", {}, `Point ${num(h.point)}`), el("th", {}, "Points"), el("th", {}, "Chips")), ...h.players.map((p) => el("tr", {}, el("th", {}, p.name), cell(p.result.points), el("td", {}, signed(p.result.net) || "0"))));
    sums.replaceChildren(table);
  }
  function outcome() {
    const me = h.players.find(isMe);
    if (!me) { const p = h.players.reduce((a, b) => (b.result.net > a.result.net ? b : a)); return p.result.net > 0 ? `${p.name} wins ${k.fmt(p.result.net)}` : "Nobody wins"; }
    const { net, next, missing, bankroll, points } = me.result, short = h.players.reduce((n, p) => n + p.result.missing, 0);
    const t = net > 0 ? `You win ${k.fmt(net)}` : net < 0 ? `You lose ${k.fmt(-net)}` : "You break even";
    return t + (bankroll ? `, ${k.fmt(bankroll)} of it from your bankroll` : "") + (missing ? `, ${k.fmt(missing)} more is beyond your limit` : points > 0 && short ? `, ${k.fmt(short)} was missing` : "") + (next ? `. Fantasyland next: ${next} cards` : "");
  }
  function say(t, ms = 1600) { words = t; wordsTill = performance.now() + ms; if (h && !root.hidden) bottom(); }

  // ---------- how big everything is ----------

  function layout() {
    if (!h || root.hidden) return;
    const W = root.clientWidth, H = root.clientHeight, wide = W > H * 1.2, n = h.players.length - 1, big = W >= 900 || W >= 700 && H >= 700, m = mine(), count = m && !m.round && m.cards.length ? m.cards.length : 5;
    const lab = wide ? (big ? 130 : 68) : W > 600 ? 130 : 82, gut = big || W > 600 ? 38 : 27, foot = !tray.lastChild.offsetHeight ? 0 : big ? 60 : 54, /* the page of a match takes the buttons away at the end */ top = big ? 30 : 22, talk = big ? 26 : 20, gap = big ? 6 : 3, v = {};
    if (wide) {
      const sh = (H - 12 - (n - 1) * 8) / n - top - 4;
      v.tray = Math.max(big ? 290 : count > 5 ? 200 : 172, Math.min(W * .2, 400));
      const room = Math.min(W, 1500) - 12 - v.tray - (big ? 60 : 24); // for their rows and yours: a card of yours is half as wide again
      v.sw = Math.min((sh / 3 - gap) / 1.15, Math.max(25, (room - gut - lab - 10 * gap) / 12.5), 70);
      const cols = count > 5 ? 5 : 3, lines = Math.ceil(count / cols);
      v.tw = Math.min(v.tray / cols - 4, ((H - 16 - talk - foot) / lines - 4) / 1.4, 96);
      v.cols = cols;
      const left = room - (5 * (v.sw + gap) + gut);
      v.ow = Math.min((left - lab) / 5 - gap, ((H - 12 - top) / 3 - gap - 3) / 1.4, 122);
    } else {
      v.sw = Math.min(((W - 12 - (n - 1) * 10) / n - gut) / 5 - gap, (Math.max(H * (n === 1 ? .22 : .3), 125) - top) / 3 / 1.15 - gap, 60);
      const cols = count > 5 ? Math.ceil(count / 2) : 5, lines = count > 5 ? 2 : 1;
      v.tw = Math.min((W - 12) / cols - 4, count > 5 ? H * .09 : H * .105, 92);
      v.cols = cols;
      const low = lines * (v.tw * 1.4 + 4) + talk + foot + 14, up = top + 3 * (v.sw * 1.15 + gap) + 10;
      v.ow = Math.min((W - 12 - lab) / 5 - gap, ((H - low - up - top - 14) / 3 - gap) / 1.4, 122);
      v.trayH = lines * (v.tw * 1.4 + 4);
    }
    const turned = wide !== root.classList.contains("wide3");
    root.classList.toggle("wide3", wide);
    if (turned && h.phase === "done") summary(); // the phone was turned: the points stand the other way round
    root.classList.toggle("big3", big);
    root.classList.toggle("one3", n === 1);
    for (const [name, x] of Object.entries({ sw: v.sw, ow: v.ow, tw: v.tw, gap, gut, lab, foot, tray: v.tray || 0, trayh: v.trayH || 0 })) root.style.setProperty(`--${name}`, `${Math.floor(x * 10) / 10}px`);
    cols = v.cols;
    hand.style.setProperty("--cols", Math.max(1, Math.min(cols, hand.children.length)));
    k.root.style.setProperty("--pillx", `${wide ? tray.offsetLeft : 6}px`); // where Sit out and the like stand after a hand
    k.root.style.setProperty("--pillw", `${wide ? tray.offsetWidth : W - 12}px`);
  }

  // ---------- time ----------

  function clocks() {
    if (!h || root.hidden) return;
    const now = k.now(), run = h.phase === "play" ? [...(S.timer ? [S.timer] : []), ...(S.passing?.waiting || [])] : [];
    for (const p of h.players) {
      const b = p === main() ? own : boards.get(p.seat), t = run.find((x) => x.seat === p.seat && x.deadline);
      b.line.hidden = !t;
      if (!t) { b.secs.textContent = ""; continue; }
      const id = `${h.hand}/${t.deadline}`, bank = now >= t.deadline && t.bank_deadline > t.deadline, end = bank ? t.bank_deadline : t.deadline, left = Math.max(0, end - now);
      if (full.get(p.seat)?.id !== id) full.set(p.seat, { id, ms: Math.max(1, t.deadline - now) });
      const all = bank ? t.bank_deadline - t.deadline : full.get(p.seat).ms;
      b.time.style.transform = `scaleX(${Math.min(1, left / all)})`;
      b.line.classList.toggle("bank", bank);
      b.secs.textContent = bank ? `Bank ${Math.ceil(left / 1000)}` : left < 10_000 ? String(Math.ceil(left / 1000)) : "";
    }
    if (words && performance.now() >= wordsTill) { words = ""; bottom(); }
  }

  // ---------- the end, one thing after another ----------

  function next() {
    while (queue.length) { const [f, gap = 0] = queue.shift(); f(); if (gap) { timer = setTimeout(next, gap * 1000); return; } }
    timer = 0;
    k.idle();
  }
  function flush() { clearTimeout(timer); timer = 0; const q = queue; queue = []; q.forEach(([f]) => f(true)); }
  function steps() {
    const hidden = h.players.some((p) => p.fantasy);
    return [[(fast) => { if (hidden && !fast) snd.flip(); seen.open = true; render(fast); }, hidden ? PACE.hidden : PACE.open], ...ROWS.map((name, i) => [(fast) => { seen.rows = i + 1; render(fast); if (!fast) k.live(`${name}: ${h.players.map((p) => `${nameOf(p.seat)} ${rowPoints(h, p.seat, i)}`).join(", ")}`); }, PACE.row]),
      [(fast) => { seen.sum = true; render(fast); }, PACE.sum], [settle, PACE.chips]];
  }
  function settle(fast) {
    if (told) return;
    told = true;
    if (!fast) {
      const to = h.players.filter((p) => p.result.net > 0), from = h.players.filter((p) => p.result.net < 0), at = (p) => (p === main() ? own : boards.get(p.seat)).chips.getBoundingClientRect(), base = root.getBoundingClientRect(), z = scale();
      for (const a of from) for (const b of to) {
        const c = el("div", { class: "chip3" }, art.chip(Math.min(-a.result.net, b.result.net))), [p, q] = [at(a), at(b)].map((r) => [(r.left - base.left) / z, (r.top - base.top) / z]);
        root.append(c);
        c.animate([{ transform: `translate(${p[0]}px, ${p[1]}px)` }, { transform: `translate(${q[0]}px, ${q[1]}px)` }], { duration: calm.matches ? 1 : 520, easing: "cubic-bezier(.3,.7,.3,1)", fill: "forwards" }).finished.finally(() => c.remove());
      }
      if (from.length) snd.bet(.5, false);
      if (h.players.find(isMe)?.result.net > 0) k.buzz([20, 50, 20]);
      k.live(outcome());
    }
    render(fast);
    k.redraw(S);
  }

  function clear() {
    clearTimeout(timer);
    clearInterval(ticker);
    timer = ticker = 0;
    queue = [];
    h = null;
    key = mark = "";
    told = true;
    drag = null;
    cards.clear(); boards.clear(); full.clear();
    others.replaceChildren();
    own.rows.forEach((r) => r.slots.forEach((s) => s.replaceChildren()));
    hand.replaceChildren();
    show(false);
  }
  function show(on) { root.hidden = !on; k.root.classList.toggle("open3", on); document.getElementById("room")?.classList.toggle("open3", on); }
  clear();

  const KEYS = { f: 0, m: 1, b: 2 };
  function onKey(e) {
    if (!h || root.hidden || h.phase !== "play" || !mine()?.cards.length) return false;
    const c = e.key.toLowerCase(), list = sorted(), i = list.indexOf(sel);
    if (c === "enter") { if (e.target !== document.body && !root.contains(e.target)) return false; send(); return true; }
    if (!free()) return c in KEYS;
    if (c in KEYS) { if (sel !== null) move(sel, KEYS[c]); return true; }
    if (c === "backspace") { back(); return true; }
    if (c === "arrowleft" || c === "arrowright") { sel = list[(i + (c === "arrowright" ? 1 : i < 0 ? 0 : -1) + list.length) % list.length]; render(); return true; }
    if (c >= "1" && c <= "9" && list[c - 1] !== undefined) { sel = sel === list[c - 1] ? null : list[c - 1]; render(); return true; }
    return false;
  }
  const watch = new ResizeObserver(layout);
  watch.observe(root);

  return {
    /** The newest state. Gives it back as the table should draw it: with the stacks from before the end while that is still to be told. Then play(). */
    take(state, still) {
      const v = state.ofc, now = v ? [v.hand, v.turn, v.phase].join() : "";
      news = !!v && now !== key;
      if (news || !v) flush();
      if (h && h.hand !== v?.hand) clear();
      S = state;
      if (!v) return state;
      if (!h) for (const p of v.players) if (p !== (v.players.find(isMe) || v.players[0])) { const b = board(false); boards.set(p.seat, b); }
      if (!h) {
        const at = v.players.findIndex(isMe), ring = [...v.players.slice(at + 1), ...v.players.slice(0, Math.max(0, at))].sort((a, b) => (a.seat - state.you.seat + 6) % 6 - (b.seat - state.you.seat + 6) % 6); // from your left on
        others.replaceChildren(...ring.filter((p) => boards.has(p.seat)).map((p) => boards.get(p.seat).el));
      }
      h = v;
      key = now;
      if (news && v.phase === "done") wordsTill = 0;
      if (news) { told = still || v.phase !== "done"; seen = v.phase === "done" && !told ? { open: false, rows: 0, sum: false } : { open: true, rows: 3, sum: true }; }
      const m = v.mine, id = m ? `${v.hand}/${m.round}/${m.cards.length}` : "";
      if (id !== mark) { mark = id; put = (m?.cards || []).map(() => null); order = []; sel = null; sent = ""; }
      if (told || v.phase !== "done") return state;
      const net = new Map(v.players.map((p) => [p.person, p.result.net]));
      return { ...state, people: state.people.map((p) => (net.has(p.id) ? { ...p, stack: Math.max(0, p.stack - net.get(p.id)) } : p)) };
    },
    /** What the state brought. `away`: something else is asked now, which needs the table. */
    play(still, away) {
      show(!away);
      layout();
      const fresh = news;
      news = false;
      if (fresh && h.phase === "done" && !told) { queue = steps(); if (still) flush(); else { render(); timer = setTimeout(next, 0); } }
      else render(still);
      if (fresh && !still && h.phase === "play" && h.log.length && h.log.at(-1).seat !== S.you.seat) snd.fold(.5, .3);
      const m = mine(), q = m?.now ? `${h.hand}/${m.round}` : "";
      if (q && q !== asked) { asked = q; since = performance.now(); snd.turn(); k.buzz([12, 60, 12]); k.live("Your turn"); }
      ticker ||= setInterval(clocks, 200);
      clocks();
    },
    finish() { if (timer) { flush(); k.idle(); } },
    on: () => !root.hidden,
    say,
    layout() { layout(); render(true); },
    key: onKey,
    busy: () => !!timer || news,
    destroy() { watch.disconnect(); clear(); root.remove(); },
  };
}

// ---------- a hand from before, step by step ----------

/** One of state.ofc_past. */
export function showDeal(past, you) {
  const boards = new Map(past.players.map((p) => [p.seat, board(false)])), words = el("p", { class: "say3", role: "status" }), list = past.steps.map((s) => ({ ...s }));
  let at = list.length + 1; // the last step is the result
  const stage = el("div", { class: "ptable" }, el("div", { class: "ofc deal3" }, ...past.players.map((p) => boards.get(p.seat).el)));
  const go = (n) => { at = Math.max(1, Math.min(list.length + 1, n)); draw(); };
  const prev = button("Back", () => go(at - 1)), next = button("Next", () => go(at + 1));
  function draw() {
    const end = at > list.length, done = list.slice(0, at), last = done.at(-1);
    for (const p of past.players) {
      const b = boards.get(p.seat), steps = done.filter((s) => s.seat === p.seat);
      b.name.textContent = p.person === you ? "You" : p.name;
      b.dealer.hidden = past.button !== p.seat;
      b.line.hidden = true;
      b.tag.textContent = end ? `${plus(p.result.points) || "0"}${p.result.foul ? ", fouled" : ""}` : p.fantasy ? "Fantasyland" : "";
      b.rows.forEach((r, row) => {
        const L = steps.flatMap((s) => s.rows[row].map((code) => [code, s === last && !end]));
        let j = 0;
        r.slots.forEach((slot, i) => { if (!L[i]) return slot.replaceChildren(); const c = makeCard(L[i][0]); c.classList.add("short"); c.classList.toggle("new", L[i][1]); if (end && !p.result.foul && isJoker(L[i][0])) c.dataset.stands = inWords(p.result.rows[row].stands[j++]); slot.replaceChildren(c); });
        const n = rowPoints(past, p.seat, row);
        r.label.replaceChildren(...(end ? [el("b", { class: n > 0 ? "up3" : n < 0 ? "down3" : "" }, n ? plus(n) : "0")] : []));
        r.el.title = end ? p.result.rows[row].name : "";
      });
    }
    const who = !end && past.players.find((p) => p.seat === last.seat);
    words.textContent = end ? past.players.map((p) => `${p.person === you ? "You" : p.name} ${signed(p.result.net) || "0"}`).join(", ") : `${last.round ? `Round ${last.round}` : "Fantasyland"}: ${who.person === you ? "you" : who.name}`;
    prev.disabled = at === 1;
    next.disabled = end;
  }
  draw();
  const d = dialog(`Open-face, point ${num(past.point)}`, stage, words, el("div", { class: "pair" }, prev, next));
  d.classList.add("broad", "dealbox");
  d.addEventListener("keydown", (e) => { if (e.key === "ArrowLeft") go(at - 1); else if (e.key === "ArrowRight") go(at + 1); });
}
