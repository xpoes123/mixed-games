// A hand of open-face Chinese: everybody's rows, your cards to set, and the end, in place of the oval that table.js draws.
// table.js keeps the clock's sounds and what is asked after a hand. `k` is what it lends, see the end of mountTable. openface.js lends the same for a match beside the game,
// and `stands` and `outWords`: how to write what is beside a name, and what the button on your own rows is called. `under`: how high the buttons are that lie at the lower edge after a hand.
import { button, dialog, el } from "./panel.js";
import { cfg, clothOf, onLook, railOf, stillOf } from "./looks.js";
import { ROOM, best, chain, isJoker, royalty, word } from "./ofcscore.js";
import { num, signed } from "./money.js";
import { art, face } from "./table.js";
import { snd } from "./sound.js";

// Seconds before what follows, at the end of a hand. show_time in poker/ofc.py adds up the same ones, so change both.
const PACE = { hidden: .9, open: .3, row: 1.1, sum: .9, chips: .8 };
const ROWS = ["Front", "Middle", "Back"], CELLS = "23456789TJQKA";
const EARLY = 350; // a press this soon was meant for what was there before
const TWICE = 900; // a card set this shortly ago is not taken back by a tap: the next card was meant for the same row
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

/** One player: the plate with name and chips, its edge running out with the time as at poker, and the rows. */
function board(large) {
  const name = el("b"), chips = el("span"), dealer = el("i", { title: "The button, sets last" }, "D"), tag = el("em"), time = el("u");
  const rows = ROWS.map((title, row) => {
    const slots = Array.from({ length: ROOM[row] }, () => el("div", { class: "slot3" })), label = el("p");
    return { slots, label, el: el("div", { class: "row3", "data-row": row, "aria-label": title }, ...slots, label) };
  });
  const veil = el("div", { class: "veil", hidden: true }), plate = el("header", {}, time, el("div", {}, name, chips), dealer, tag);
  return { el: el("section", { "data-seat": "", class: `board3${large ? " mine3" : ""}` }, plate, el("div", { class: "rows3" }, ...rows.map((r) => r.el), veil)), plate, name, chips, dealer, tag, time, rows, veil };
}
/** The table somebody picked for poker, w by h with a rail of T round it and corners of `bend`. The drawings know only an oval, so their round edges are set to it. */
function drawFelt(node, w, h, T, bend) {
  const half = Math.min(w, h) / 2, at = (svg, by = 0) => svg.replace(/rx="([\d.]+)"/g, (all, x) => (+x > half * .5 ? `rx="${Math.max(3, +x - half - by + bend + by).toFixed(1)}"` : all)), o = clothOf(w, h);
  node.style.cssText += `width:${w}px;height:${h}px;border-radius:${bend}px;--rail:${T}px`;
  node.innerHTML = `<div class="cloth3${o.own ? " own" : ""}">${at(o.svg)}</div><div class="rail3">${at(railOf(w, h, cfg.rail, T))}</div><div class="rest3">${stillOf(w, h, cfg.cloth, T)}</div>`;
}

export function mountOfc(k) {
  const root = el("section", { class: "ofc", "aria-label": "Open-face Chinese", hidden: true }), felt = el("div", { class: "felt3", "aria-hidden": "true" }), others = el("div", { class: "others3" }), own = board(true);
  const line = el("p", { class: "say3", role: "status" }), hand = el("div", { class: "hand3" }), sums = el("button", { type: "button", class: "sums3", hidden: true, onclick: () => summary() });
  const set = button("Set", () => send(), "btn white set3"), suits = button("By suit", () => { suited = !suited; render(); }, "suits3");
  const out = el("button", { type: "button", class: "out3", onclick: () => k.sitOut() }, el("i"), k.outWords || "Sit out next hand");
  const foot = el("div", { class: "foot3" }, out, line, suits);
  root.append(felt, others, own.el, hand, set, sums, foot);
  k.root.append(root);
  let h = null, S = null, key = "", news = false, told = true, queue = [], timer = 0, ticker = 0, asked = "", since = 0;
  let seen = { open: true, rows: 3, sum: true }; // how much of the end is shown
  let mark = "", put = [], order = [], sel = null, spot = null, picked = 0, sent = "", suited = false; // your cards: which row each is in, in what order they were put there, the one you picked, or the row you picked, and when
  let set_ = new Map(), words = "", wordsTill = 0, boards = new Map(), cards = new Map(), full = new Map(), drag = null;

  const mine = () => h?.mine, main = () => h.players.find((p) => p.seat === S.you.seat && p.person === S.you.id) || h.players[0], isMe = (p) => p.seat === S.you.seat && p.person === S.you.id;
  const nameOf = (seat) => { const p = h.players.find((x) => x.seat === seat); return isMe(p) ? "You" : p.name; };
  const need = () => (!mine().round ? 13 : mine().round === 1 ? 5 : 2), many = () => put.filter((r) => r !== null).length;
  const room3 = (row) => main().rows[row].length + put.filter((r) => r === row).length < ROOM[row];
  /** First the card and then the box, or first the box and then the card. Nothing is picked by itself, and a second tap lets go again. */
  function pick(n, row) {
    if ((n !== null ? sel === n : spot === row) && performance.now() - picked < TWICE / 3) return; // one press too many
    picked = performance.now();
    [sel, spot] = n !== null ? [sel === n ? null : n, null] : [null, spot === row ? null : row];
    render();
  }
  const free = () => !!mine()?.cards.length && sent !== mark && h.phase === "play";
  /** Your rows without what you are setting now, and with it. */
  const kept = () => main().rows.map(codes), with_ = () => kept().map((r, i) => [...r, ...order.filter((n) => put[n] === i).map((n) => mine().cards[n].card)]);

  // ---------- setting cards ----------

  function move(n, row) {
    sel = spot = null;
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
    set_.set(n, performance.now());
    order = [...order.filter((x) => x !== n), n];
    if (many() > need()) { const x = order[0]; put[x] = null; order = order.slice(1); } // the first one comes back
    k.buzz(6);
    render();
  }
  function tap(n) {
    if (spot !== null && put[n] !== spot) return move(n, spot);
    if (put[n] === null) return pick(n);
    const row = put[n];
    if (performance.now() - (set_.get(n) || 0) < TWICE) { if (sel !== null) move(sel, row); return; }
    const x = sel; // the one left over, lifted before: they change places
    move(n, null);
    if (x !== null && many() === need() - 1) return move(x, row);
    sel = n;
    render();
  }
  const back = () => { const n = order.at(-1); if (n === undefined) return; put[n] = null; order.pop(); sel = spot = null; render(); };
  const ready = () => free() && mine().now && many() === need();
  async function send() {
    if (!ready() || performance.now() - since < EARLY) return;
    const was = mark, at = (row) => order.filter((n) => put[n] === row);
    sent = mark;
    if (!hinted) { hinted = true; try { localStorage.setItem("poker.ofc", "1"); } catch { /* storage blocked */ } }
    sel = spot = null;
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
    const at = under(e.clientX, e.clientY), row = at === "tray" ? null : at, card = e.target.closest(".card"), n = free() && card?.n !== undefined && (put[card.n] === null ? row === null : put[card.n] === row) ? card.n : null; // else a card is flying over the place that was meant
    drag = { id: e.pointerId, n, card, x: e.clientX, y: e.clientY, on: false, row, mark };
    if (n !== null) try { root.setPointerCapture(e.pointerId); } catch { /* it is gone already */ }
  });
  const scale = () => root.getBoundingClientRect().width / root.offsetWidth || 1;
  /** The row under this point, "tray", or null. */
  function under(x, y) {
    const inside = (r, m) => x > r.left - m && x < r.right + m && y > r.top - m && y < r.bottom + m;
    const row = own.rows.findIndex((r) => inside(r.el.getBoundingClientRect(), 4));
    return row >= 0 ? row : inside(hand.getBoundingClientRect(), 20) ? "tray" : null;
  }
  const aim = (row) => own.rows.forEach((r, i) => r.el.classList.toggle("aim", i === row));
  root.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id || drag.n === null) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.on && Math.hypot(dx, dy) < 8) return;
    if (!drag.on) {
      const a = drag.card.getBoundingClientRect(); // it may still be on its way: it goes on from where it is seen
      drag.card.getAnimations({ subtree: true }).forEach((x) => x.cancel());
      drag.card.classList.remove("picked");
      const b = drag.card.getBoundingClientRect();
      drag.x -= a.left - b.left; drag.y -= a.top - b.top;
      drag.on = true; sel = drag.n; spot = null; root.querySelectorAll(".picked").forEach((c) => c.classList.remove("picked")); drag.card.classList.add("held"); root.classList.add("lifted3"); }
    drag.card.style.transform = `translate(${(e.clientX - drag.x) / scale()}px, ${(e.clientY - drag.y) / scale()}px) scale(1.05)`;
    aim(under(e.clientX, e.clientY));
  });
  function letGo(e, off) {
    if (!drag || e.pointerId !== drag.id) return;
    const { n, on, row } = drag;
    drag = null;
    aim(null);
    if (off || !free()) { if (on) render(); return; }
    if (on) {
      const to = under(e.clientX, e.clientY);
      return to === null || to === "tray" ? move(n, to === null ? put[n] : null) : move(n, to);
    }
    if (n !== null) return tap(n);
    if (row === null) return;
    if (sel !== null) move(sel, row);
    else if (room3(row) && ![...set_].some(([x, at]) => put[x] === row && performance.now() - at < TWICE / 3)) pick(null, row); // not the second half of a double tap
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
    if (drag?.on && drag.mark === mark && free()) return; // a card hangs on the finger: what the others did is drawn when it is let go
    if (!free()) sel = spot = null;
    const before = still || calm.matches || document.hidden ? null : rects(), had = new Set([...cards].filter(([, c]) => c.isConnected).map(([i]) => i));
    const over = h.phase === "done", first = main(), used = new Set();
    root.classList.toggle("over3", over);
    root.classList.toggle("watch3", !h.players.some(isMe));
    root.classList.toggle("lifted3", free() && sel !== null);
    const wrong = free() && many() ? fouls(with_()) : [], blind = !over && !!mine()?.rows && mine().now, early = !over && (mine()?.round ?? h.log.at(-1)?.round ?? 1) <= 1;
    for (const p of h.players) {
      const b = p === first ? own : boards.get(p.seat), hid = blind && !isMe(p) || p.fantasy && !p.rows.some((r) => r.length) || over && p.fantasy && !seen.open && !isMe(p);
      const last = !over && h.log.findLast((e) => e.seat === p.seat), fresh = new Set(last && last.round === lately(p) ? last.rows.flat() : []);
      p.rows.forEach((faces, row) => {
        const mineNow = p === first && free() ? order.filter((n) => put[n] === row) : [], laid = mine()?.rows && isMe(p) ? mine().rows[row] : hid ? [] : faces;
        const list = [...laid.map((f) => [f]), ...mineNow.map((n) => [mine().cards[n], n])];
        b.rows[row].slots.forEach((slot, i) => {
          const [f, n] = list[i] || [];
          slot.classList.toggle("here3", p === first && spot === row && i === list.length);
          if (!f) return lay(slot, null);
          const c = cardOf(f);
          used.add(f.i);
          c.n = n;
          c.classList.toggle("short", p !== first);
          c.classList.toggle("move", n !== undefined);
          c.classList.remove("picked", "fan");
          face(c, f.card);
          c.fresh = p !== first && fresh.has(f.i);
          lay(slot, c);
        });
        const r = over && p.result.rows[row], shown = r && seen.rows > 2 - row, won = shown ? rowPoints(h, p.seat, row) : 0;
        if (r) { let j = 0; faces.forEach((f) => { if (isJoker(f.card)) { const s = shown && !p.result.foul ? r.stands[j++] : ""; const c = cards.get(f.i); if (c) { c.dataset.stands = s ? inWords(s) : ""; } } }); }
        const { el: line3, label: note } = b.rows[row];
        line3.classList.toggle("lit", won > 0 && (seen.sum || seen.rows === 3 - row));
        line3.classList.toggle("lost", won < 0);
        line3.classList.toggle("wrong", p === first && wrong.includes(row) || !!shown && p.result.foul);
        line3.classList.toggle("open", list.length < ROOM[row]);
        line3.dataset.name = p === first && !list.length && !over && isMe(p) && early ? ROWS[row] : "";
        label(note, p, row, shown);
      });
      b.veil.hidden = !hid || isMe(p) && !over;
      b.el.classList.toggle("hid", !b.veil.hidden);
      if (hid) b.veil.textContent = p.fantasy ? `${p.fantasy} cards, hidden until the end` : "Hidden until you set yours";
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
        if (Math.hypot(dx, dy) > 2) c.animate([{ transform: `translate(${dx}px, ${dy}px) scale(${a.width / b.width})`, transformOrigin: "0 0", zIndex: 5 }, { transform: "none", transformOrigin: "0 0", zIndex: 5 }], { duration: 300, easing: "cubic-bezier(.2,.9,.25,1)" });
      } else {
        if (c.fresh) c.querySelector(".f").animate([{ boxShadow: "0 0 0 2px #fff, 0 0 18px 6px #ffe9a8" }, { boxShadow: "0 0 0 1px #fff8, 0 0 14px 4px #ffe9a899", offset: .5 }, { boxShadow: "0 0 0 .5px #0006, 0 2px 6px #0006" }], { duration: 1900, easing: "ease-out" });
        c.animate([{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" }], { duration: 260, delay: 45 * n++, fill: "backwards", easing: "cubic-bezier(.2,.9,.25,1)" });
      }
    }
  }
  /** The rows that no card can save any more. */
  function fouls(rows) {
    if (chain(rows)) return [];
    const two = [[1, 2], [0, 1]].find((L) => !chain(rows.map((r, i) => (L.includes(i) ? r : []))));
    return two || [0, 1, 2];
  }
  /** The tag at the end of a row, once it means something: what it is and its royalties, and at the end the points it brought. */
  function label(node, p, row, shown) {
    const large = p === main(), bits = [];
    let n = 0;
    if (h.phase === "done") {
      if (shown) {
        n = rowPoints(h, p.seat, row);
        if (large && !p.result.foul) bits.push(el("span", {}, p.result.rows[row].name));
        if (n) bits.push(el("b", {}, plus(n)));
      }
    } else if (large && isMe(p)) {
      const all = mine()?.rows?.some((r) => r.length) ? mine().rows.map(codes) : with_();
      if (all[row].length === ROOM[row]) {
        const c = chain(all), v = c ? c[row] : best(all[row]), more = c ? royalty(row, v) : 0;
        bits.push(el("span", {}, word(v)));
        if (more) bits.push(el("b", {}, `+${more}`));
      }
    }
    node.className = n > 0 ? "up3" : n < 0 ? "down3" : "";
    node.replaceChildren(...bits);
  }
  const land = (p) => h.phase === "done" && seen.sum && p.result.next;
  function head(b, p) {
    b.el.dataset.seat = p.seat;
    const over = h.phase === "done", who = S.people.find((x) => x.id === p.person), net = over && told ? p.result.net : 0;
    b.name.textContent = isMe(p) ? "You" : p.name;
    b.chips.textContent = over && told ? (net ? signed(net) : "Even") : (k.stands || k.fmt)(over ? p.stack - p.result.net - p.result.bankroll : p.stack);
    b.dealer.hidden = h.button !== p.seat;
    b.tag.textContent = over ? (land(p) ? "Fantasyland" : p.result.foul && seen.rows ? "Fouled" : "") : p.fantasy ? "Fantasyland" : who && (who.left ? "Left" : !who.connected || who.away ? "Away" : "");
    b.el.classList.toggle("acts", !over && (h.to_act === p.seat || !!S.passing?.waiting.some((x) => x.seat === p.seat)));
    b.el.classList.toggle("won", net > 0);
    b.el.classList.toggle("down", net < 0);
  }
  function trayCards(used) {
    fan = mine()?.cards.length > 5;
    const L = free() ? sorted().filter((n) => put[n] === null) : [], rest = free() && many() === need(), dead = !free() && h.phase === "play" && !mine()?.cards.length ? mine()?.dead || [] : [];
    const put_ = (f, n) => { const c = cardOf(f); used.add(f.i); c.n = n; c.fresh = false; c.classList.remove("short"); c.classList.toggle("fan", fan); c.classList.toggle("move", n !== undefined); c.classList.toggle("picked", n !== undefined && n === sel); face(c, f.card); return el("div", { class: "slot3" }, c); };
    const slots = L.length ? L.map((n) => put_(mine().cards[n], n)) : dead.map((f) => put_(f));
    hand.classList.toggle("rest", rest && !!L.length);
    hand.classList.toggle("was", !!dead.length);
    const half = fan && !rest ? Math.ceil(slots.length / 2) : slots.length;
    hand.replaceChildren(...[slots.slice(0, half), slots.slice(half)].filter((x) => x.length).map((x) => el("div", {}, ...x)));
    hand.querySelectorAll(":scope > div").forEach((x) => [...x.children].forEach((e, i, all) => { e.style.setProperty("--k", fan ? 0 : (i - (all.length - 1) / 2).toFixed(1)); }));
    hand.hidden = h.phase === "done" || !slots.length;
  }
  let hinted = false; // the first cards somebody ever sets: how it goes
  try { hinted = !!localStorage.getItem("poker.ofc"); } catch { /* storage blocked */ }
  let fan = false; // Fantasyland: many cards to set, one over the other
  function bottom() {
    const m = mine(), over = h.phase === "done", open = free(), all = open && with_(), foul = open && many() && !chain(all), lost = open && !chain(kept()), full3 = open && many() === need(), left = open ? m.cards.length - need() : 0;
    suits.hidden = !(open && !m.round && !full3);
    suits.textContent = suited ? "By rank" : "By suit";
    set.hidden = !ready();
    root.classList.toggle("set", !set.hidden);
    const turn = h.to_act !== null && nameOf(h.to_act);
    set.replaceChildren(foul && !lost ? "Set it as a foul" : "Set", el("kbd", {}, "\u21b5"));
    const wait = (S.passing?.waiting || []).map((x) => nameOf(x.seat)), talks = performance.now() < wordsTill;
    let t;
    if (talks) t = words;
    else if (over) t = "";
    else if (foul && !lost) t = "A foul: back must beat middle, middle front";
    else if (full3 && left) t = m.now ? "" : `${turn} sets`;
    else if (lost) t = "Fouled. Set the rest";
    else if (open && !hinted && m.round < 2) t = many() || !m.now && m.round ? "Back must beat middle, middle front" : "Tap a card, then a box";
    else if (open && !m.now) t = `${turn} sets. Place yours ahead`;
    else if (open) t = full3 ? "" : !m.round ? `Set 13 of ${m.cards.length}` : m.round === 1 ? "Set all five" : "Set two, one goes away";
    else t = turn ? (turn === "You" ? "" : `${turn} sets`) : wait.length ? `Waiting for ${wait.join(" and ")}` : "";
    line.textContent = t;
    line.classList.toggle("bad", !talks && !!foul && !lost);
    line.classList.toggle("hint", !talks && open && !hinted && m.round < 2);
    out.hidden = !(h.players.some(isMe) && h.phase === "play" && S.you.can.includes(S.you.sitting_out ? "sit_in" : "sit_out"));
    out.setAttribute("aria-pressed", String(!!S.you.sitting_out));
    sums.hidden = !over || !seen.sum;
    if (over && seen.sum) sums.replaceChildren(el("b", { class: outcome().length > 36 ? "long" : "" }, outcome()), el("span", {}, extras(), el("i", {}, "Points")));
  }
  /** Scoops and royalties, said once. */
  function extras() {
    const me = h.players.find(isMe), L = me ? against(h, me.seat) : [], sum = (what) => L.reduce((n, x) => n + x[what], 0);
    return [["Scoop", sum("scoop")], ["Royalties", sum("royalties")]].filter(([, n]) => n).map(([t, n]) => `${t} ${plus(n)}`).join(", ");
  }
  const cell = (n) => el("td", { class: n > 0 ? "up3" : n < 0 ? "down3" : "" }, n ? plus(n) : "0");
  /** How the points came together: against each of the others, or for who watches what each player has. */
  function summary() {
    const me = h.players.find(isMe), table = el("table");
    if (me) table.append(el("tr", {}, el("th"), ...["Rows", "Scoop", "Royalties", "Points"].map((x) => el("th", {}, x))), ...against(h, me.seat).map((x) => el("tr", {}, el("th", {}, nameOf(x.seat)), cell(x.rows), cell(x.scoop), cell(x.royalties), cell(x.points))));
    else table.append(el("tr", {}, el("th"), el("th", {}, "Points"), el("th", {}, "Chips")), ...h.players.map((p) => el("tr", {}, el("th", {}, p.name), cell(p.result.points), el("td", {}, signed(p.result.net) || "0"))));
    dialog("Points", el("p", {}, `A point is worth ${num(h.point)}.`), table).classList.add("points3");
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

  let drawn = "";
  const box = (e, x, y, w) => { e.style.left = `${x.toFixed(1)}px`; e.style.top = `${y.toFixed(1)}px`; if (w) e.style.width = `${w.toFixed(1)}px`; };
  /** The same from the first card of a hand to its end: the room for the result is kept free from the start, so that no card moves when it comes. */
  function layout() {
    if (!h || root.hidden) return;
    const W = root.clientWidth, H = root.clientHeight, wide = W > H * 1.15, n = h.players.length - 1, big = W >= 900 || W >= 700 && H >= 700, count = h.players.find(isMe)?.fantasy || 0, land = count > 5;
    const T = big ? 15 : 7, foot3 = big ? 34 : 26, gap = big ? 5 : 3, rowGap = wide && !big ? 8 : 9, plate = big ? 50 : wide ? 40 : 42, sgap = big ? 4 : n > 1 && !wide ? 2 : 3, srow = big ? 10 : 8, air = big ? 34 : H < 540 ? 14 : 26;
    const handGap = (x) => 12 + x * .36; // a lifted card stays a quarter of a card away from your rows
    const tagOver = big ? 16 : 11, sumsH = big ? 56 : 44, tight = wide && !big, under = k.under ? k.under + (tight ? 2 : 6) : 0, need = under ? tagOver + sumsH + T + (tight ? 2 : 6) + under - foot3 : 0; // below your rows: the last tag, the result, the rail, and what the page has there
    const tw = Math.min(W - 2 * T - (big ? 24 : 4), wide ? 1500 : 900), side = 4 + T + (wide ? big ? 26 : 5 : big ? 24 : 10); // side: from the edge of the stage to the first card
    const cards3 = land ? Math.ceil(count / 2) : 5, beside = big ? 64 : 34, alone = wide && n === 1, // alone: one other, and the two of you in the middle of the table
      broad = (w) => Math.min(alone ? 5 * w + 4 * gap + 2 * beside - 12 : wide ? W * .56 : W - 12, 760);
    const handOf = (w) => { if (!land) return { fw: w, fh: w * 1.4 }; const fw = Math.min(w * .96, broad(w) / (1 + (cards3 - 1) * .66)); return { fw, fh: fw * 1.4 * 1.56 }; };
    const stepOf = (fw, x) => Math.min(fw * .86, (broad(x) - fw) / (cards3 - 1)), handWide = (fw, x) => (land ? fw + (cards3 - 1) * stepOf(fw, x) : 0);
    const below = (w) => Math.max(handGap(w) + handOf(w).fh, need), own3 = (w) => 3 * w * 1.4 + 2 * rowGap + below(w); // your rows and your hand
    const small = (w) => 3 * w * 1.15 + 2 * srow + plate + 6;
    let sw = 0, w;
    const fit = (room, most) => { let x = most; while (x > 20 && own3(x) > room) x -= .5; return x; };
    if (wide) {
      w = fit(H - side - foot3 + (big ? 6 : 2), Math.min((W - 24) / 5 - gap, 150));
      const each = (tw - 5 * w - 4 * gap) / 2 - (big ? 60 : 24);
      sw = Math.min(w * (big ? .72 : .8), each / 5 - sgap, (H - 2 * side - foot3 - plate) / 3 / 1.15 - srow);
      if (sw < w * .55) { // narrow: a little less for you, so that theirs can be read
        w = Math.min(w, (tw - (big ? 120 : 48) - 4 * gap - 10 * sgap) / (5 + 10 * .55));
        sw = Math.min(w * .6, ((tw - 5 * w - 4 * gap) / 2 - (big ? 60 : 24)) / 5 - sgap);
      }
    } else {
      const most = ((tw - (big ? 40 : 14) - (n - 1) * (big ? 24 : 10)) / n + sgap) / 5 - sgap, room = H - side - foot3 - air;
      sw = Math.min(most, big ? 60 : 34);
      w = fit(room - small(sw), Math.min((tw - 14 + gap) / 5 - gap, 128));
      while (sw > 25 && w < sw * 1.35) { sw -= .5; w = fit(room - small(sw), Math.min((tw - 14 + gap) / 5 - gap, 128)); }
      while (sw < Math.min(most, w * .72) && own3(w) + small(sw + .5) < room) sw += .5; // what is left makes theirs larger
    }
    if (alone) sw = Math.min(w * (big ? .72 : .8), (tw - 5 * w - 4 * gap - beside - (big ? 90 : 30)) / 5 - sgap, (H - 2 * side - foot3 - plate) / 3 / 1.15 - srow);
    const { fw, fh } = handOf(w), ow = 5 * w + 4 * gap, oh = 3 * w * 1.4 + 2 * rowGap, top = 4 + T;
    let bw = 5 * sw + 4 * sgap, bh = small(sw);
    const handY = H - foot3 - fh, spare = Math.max(0, H - foot3 - below(w) - oh - side - (wide ? 0 : bh + air)), oy = H - foot3 - below(w) - oh - (wide ? spare / 2 : spare * .4), fy = Math.max(top, wide ? Math.min(top + spare / 2, oy - side) : top);
    const free = oy + oh + tagOver, end = Math.min(Math.max(handY + fh * (land ? .5 : .45), free + sumsH + T + (tight ? 0 : 4)), H - 2 - under), fh3 = end - fy, sumsY = free + Math.max(0, (end - T - free - sumsH) / 2); // both lines of the result lie on the cloth
    const fx = (W - tw) / 2, cx = alone ? (W + bw + beside) / 2 : W / 2, bend = wide ? Math.min(tw, fh3) / 2 : Math.min(tw / 2, big ? 110 : 62);
    const cut = () => bend - Math.sqrt(Math.max(0, bend ** 2 - (bh / 2) ** 2)); // what the round end of the table takes from a row at the edge
    if (wide && !alone) while (sw > 22 && bw + cut() + (big ? 60 : 24) > (tw - ow) / 2) { sw -= .5; bw = 5 * sw + 4 * sgap; bh = small(sw); }
    const off = Math.max(cut() + 4, (cut() + (tw - ow) / 2 - bw) / 2);
    for (const [name, x] of Object.entries({ sw, ow: w, fw, step: stepOf(fw, w), gap, rowgap: rowGap, sgap, srow, ph: plate })) root.style.setProperty(`--${name}`, `${Math.floor(x * 10) / 10}px`);
    root.classList.toggle("wide3", wide);
    root.classList.toggle("big3", big);
    const looks = [cfg.cloth, cfg.felt, cfg.rail, tw, fh3, T, bend].join();
    if (looks !== drawn) { drawn = looks; drawFelt(felt, tw, fh3, T, bend); }
    box(felt, fx, fy);
    box(own.el, cx - ow / 2, oy, ow);
    root.style.setProperty("--cx", `${cx.toFixed(1)}px`);
    const ring = [...others.children], between = n > 1 && !wide ? (tw - 2 * bw) / 3 : 0;
    const ty = Math.min(fy + (fh3 - bh) / 2 - (big ? 10 : tight ? 6 : 0), land ? handY - 18 - bh : H); // theirs, on a wide screen: clear of the many cards of Fantasyland
    ring.forEach((e, i) => (alone ? box(e, cx - ow / 2 - beside - bw, ty, bw) : wide ? box(e, i ? W - fx - off - bw : fx + off, ty, bw) : box(e, n > 1 ? fx + between + i * (bw + between) : (W - bw) / 2, side + spare * .3, bw)));
    const pw = big ? 104 : wide ? 84 : Math.min(92, w + gap - 6 + (W - ow) / 2 - fx - 4);
    own.plate.hidden = !!k.stands && h.phase === "done" && wide && !big; // a phone on its side has no room for it above the buttons then, and the result says the same
    if (wide) box(own.plate, -Math.max(0, handWide(fw, w) - ow) / 2 - pw - (big ? 22 : 12), fy + fh3 - oy - plate / 2 + (tight ? 8 : 0), pw); // on the rail, at the left of your hand
    else box(own.plate, w + gap - 6 - pw, (w * 1.4 - plate) / 2, pw);
    box(hand, cx - W / 2, handY, W);
    hand.style.height = `${fh.toFixed(1)}px`;
    const mid = handY + fh / 2;
    box(set, cx - (big ? 120 : 92), mid - 26);
    const sw3 = big ? 460 : wide ? Math.max(ow, k.stands ? 234 : Math.min(ow + 20, 208)) : W - 16;
    box(sums, cx - sw3 / 2, sumsY, sw3);
    k.root.style.setProperty("--pillx", `${wide && !big ? cx - ow / 2 : Math.max(6, cx - 230)}px`); // where Sit out and the like stand after a hand
    k.root.style.setProperty("--pillw", `${Math.min(wide && !big ? W - cx + ow / 2 - 6 : W - 12, 460)}px`);
  }

  // ---------- time ----------

  function clocks() {
    if (!h || root.hidden) return;
    const now = k.now(), run = h.phase === "play" ? [...(S.timer ? [S.timer] : []), ...(S.passing?.waiting || [])] : [];
    for (const p of h.players) {
      const b = p === main() ? own : boards.get(p.seat), t = run.find((x) => x.seat === p.seat && x.deadline);
      if (!t) { b.time.style.setProperty("--t", 1); b.time.className = ""; continue; }
      const id = `${h.hand}/${t.deadline}`, bank = now >= t.deadline && t.bank_deadline > t.deadline, end = bank ? t.bank_deadline : t.deadline, left = Math.max(0, end - now);
      if (full.get(p.seat)?.id !== id) full.set(p.seat, { id, ms: Math.max(1, t.deadline - now) });
      b.time.style.setProperty("--t", Math.min(1, left / (bank ? t.bank_deadline - t.deadline : full.get(p.seat).ms)).toFixed(3));
      b.time.className = left < 5000 ? "late" : bank ? "bank" : "";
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
    return [[(fast) => { if (hidden && !fast) snd.flip(); seen.open = true; render(fast); }, hidden ? PACE.hidden : PACE.open], ...ROWS.toReversed().map((name, i) => [(fast) => { seen.rows = i + 1; render(fast); if (!fast) k.live(`${name}: ${h.players.map((p) => `${nameOf(p.seat)} ${rowPoints(h, p.seat, 2 - i)}`).join(", ")}`); }, PACE.row]),
      [(fast) => { seen.sum = true; render(fast); }, PACE.sum], [settle, PACE.chips]];
  }
  function settle(fast) {
    if (told) return;
    told = true;
    if (!fast) {
      const to = h.players.filter((p) => p.result.net > 0), from = h.players.filter((p) => p.result.net < 0), at = (p) => (p === main() ? own : boards.get(p.seat)).plate.getBoundingClientRect(), base = root.getBoundingClientRect(), z = scale();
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

  const KEYS = { 1: 0, 2: 1, 3: 2, f: 0, m: 1, b: 2 };
  function onKey(e) {
    if (!h || root.hidden || h.phase !== "play" || !mine()?.cards.length) return false;
    const c = e.key.toLowerCase();
    if (c === "enter") { if (e.target !== document.body && !root.contains(e.target)) return false; send(); return true; }
    if (!free()) return c in KEYS;
    if (c in KEYS) { if (sel !== null) { const n = sel; move(n, KEYS[c]); set_.delete(n); } else if (room3(KEYS[c])) pick(null, KEYS[c]); return true; }
    if (c === "backspace") { back(); return true; }
    if (c === "arrowleft" || c === "arrowright") {
      const list = sorted().filter((n) => put[n] === null), i = list.indexOf(sel);
      if (list.length) [sel, spot] = [list[(i + (c === "arrowright" ? 1 : i < 0 ? 0 : -1) + list.length) % list.length], null];
      render();
      return true;
    }
    return false;
  }
  const unlook = onLook(layout);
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
      if (id !== mark) { mark = id; put = (m?.cards || []).map(() => null); order = []; set_ = new Map(); sel = spot = null; sent = ""; }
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
    destroy() { unlook(); watch.disconnect(); clear(); root.remove(); },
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
      b.chips.textContent = end ? signed(p.result.net) || "Even" : "";
      b.tag.textContent = end && p.result.foul ? "Fouled" : p.fantasy ? "Fantasyland" : "";
      b.el.classList.toggle("won", end && p.result.net > 0);
      b.el.classList.toggle("down", end && p.result.net < 0);
      b.rows.forEach((r, row) => {
        const L = steps.flatMap((s) => s.rows[row].map((code) => [code, s === last && !end]));
        let j = 0;
        r.slots.forEach((slot, i) => { if (!L[i]) return slot.replaceChildren(); const c = makeCard(L[i][0]); c.classList.add("short"); c.classList.toggle("new", L[i][1]); if (end && !p.result.foul && isJoker(L[i][0])) c.dataset.stands = inWords(p.result.rows[row].stands[j++]); slot.replaceChildren(c); });
        const n = rowPoints(past, p.seat, row);
        r.label.className = !end || !n ? "" : n > 0 ? "up3" : "down3";
        r.label.replaceChildren(...(end && n ? [el("b", {}, plus(n))] : []));
        r.el.classList.toggle("lost", end && n < 0);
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
