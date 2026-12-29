/* The river peel: everybody is all in, and one player bends the last card up slowly while the whole table looks on.
   The card lies on its side, as in baccarat: the long edge comes first and shows nothing, two, three or four pips, or the frame of a court card. Its number is never on it:
   that is seen once it has turned over, on the card as everybody has chosen it. The server sends the card only when somebody peels it, and nothing about who wins. */

export const RATIO = 1.42, SINK = .45, TURNS = .88, FAR = .85, EVERY = 90; // sinks back to this much when let go; turns over once this much of it lies open; how far past the card's edges a finger still pulls (1: folded right over); ms between two positions sent
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/** Where the pips are on an upright card, in hundredths of its width and height. [] for court cards. */
export function pips(rank) {
  const n = rank === "A" ? 1 : rank === "T" ? 10 : +rank || 0, L = 29, M = 50, R = 71, both = (...ys) => ys.flatMap((y) => [[L, y], [R, y]]);
  return n < 1 ? [] : n < 4 ? [[M, 50], ...n > 1 ? [[M, 16], [M, 84]] : []].slice(n === 2 ? 1 : 0) : [
    ...n < 6 ? both(16, 84) : n < 9 ? both(16, 50, 84) : both(16, 38.7, 61.3, 84),
    ...{ 5: [[M, 50]], 7: [[M, 33]], 8: [[M, 33], [M, 67]], 9: [[M, 50]], 10: [[M, 27.3], [M, 72.7]] }[n] || []];
}
/** The fold when the point `a` of the edge of a card of w by h is held at `x`. rest: what still lies, flap: what is bent over, both as corners on the card. m: where the flap goes. */
export function fold(w, h, a, x) {
  const box = [[0, 0], [w, 0], [w, h], [0, h]], dx = x[0] - a[0], dy = x[1] - a[1], d = Math.hypot(dx, dy);
  if (d < .5) return { rest: box, flap: [], m: null, open: 0 };
  const n = [dx / d, dy / d], c = n[0] * (a[0] + x[0]) / 2 + n[1] * (a[1] + x[1]) / 2, side = (p) => p[0] * n[0] + p[1] * n[1] - c;
  const cut = (keep) => box.flatMap((p, i) => { const q = box[(i + 1) % 4], s = side(p) * keep, t = side(q) * keep, k = s / (s - t); return [...s >= 0 ? [p] : [], ...s * t < 0 ? [[p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]] : []]; });
  const area = (L) => Math.abs(L.reduce((sum, p, i) => { const q = L[(i + 1) % L.length]; return sum + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2, rest = cut(1), flap = cut(-1);
  // Mirrored in the fold: p - 2 side(p) n. As a matrix(a, b, c, d, e, f).
  return { rest, flap, m: [1 - 2 * n[0] * n[0], -2 * n[0] * n[1], -2 * n[0] * n[1], 1 - 2 * n[1] * n[1], 2 * c * n[0], 2 * c * n[1]], n, c, open: area(flap) / (w * h) };
}

/** `k`: what table.js lends. calm; suit: paths by letter; back(small): the inside of a card back; zoom(); room(): {x, y, h, w} for the card; bend(at): to the others; turn(): it turns over; say(words). */
export function mountPeel(k) {
  const root = document.createElement("div"); root.className = "peel at"; root.hidden = true; root.setAttribute("role", "button");
  root.innerHTML = '<div class="lies"></div><div class="over"><div class="flap"><div class="inside"></div><i></i></div></div>';
  const [lies, { firstChild: flap }] = root.children, [side, light] = flap.children;
  let on = null, w = 0, h = 0, a = null, x = null, to = null, raf = 0, held = null, sent = 0, last = "", key = 0;

  /** The face without its number, lying on its side: its left edge is the lower long edge. */
  function draw([rank, suit]) {
    const W = h, H = w, u = W / 100, pip = (px, py, size, turn = py > 50) => `<path d="${k.suit[suit]}" transform="translate(${px * u} ${py / 100 * H}) ${turn ? "rotate(180) " : ""}scale(${size * u / 24}) translate(-12 -12)"/>`;
    const L = pips(rank), body = L.length ? L.map(([px, py]) => pip(px, py, rank === "A" ? 44 : 23)).join("") : `<rect x="${13 * u}" y="${9 * u}" width="${74 * u}" height="${H - 18 * u}" rx="${2 * u}" fill="none" stroke="currentColor" stroke-width="${1.6 * u}"/>${pip(28, 17, 20)}${pip(72, 83, 20)}${pip(50, 50, 40, false)}`;
    side.style.color = `var(--${suit})`; side.innerHTML = `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true"><g fill="currentColor" transform="translate(0 ${h}) rotate(-90)">${body}</g></svg>`;
  }
  const poly = (L) => L.length ? `polygon(${L.map((p) => p.map((v) => v.toFixed(2) + "px").join(" ")).join(",")})` : "polygon(0 0,0 0,0 0)";
  function paint() {
    const f = a ? fold(w, h, a, x) : fold(w, h, [0, 0], [0, 0]);
    lies.style.clipPath = f.m ? poly(f.rest) : ""; flap.style.visibility = f.m ? "visible" : "hidden"; if (!f.m) return 0;
    const far = Math.max(1, ...f.flap.map((p) => f.c - p[0] * f.n[0] - p[1] * f.n[1])), at = (d) => `${((d - from) / long * 100).toFixed(1)}%`;
    flap.style.transform = `matrix(${f.m.join()})`; flap.style.clipPath = poly(f.flap);
    // Where it bends it is round: dark in the fold, then light. The lines run along the fold.
    const deg = Math.atan2(f.n[0], -f.n[1]) * 180 / Math.PI, long = Math.abs(w * f.n[0]) + Math.abs(h * f.n[1]), from = f.n[0] * w / 2 + f.n[1] * h / 2 - long / 2, r = Math.min(far, h * .22);
    light.style.background = `linear-gradient(${deg}deg,transparent ${at(f.c - far)},rgba(0,0,0,.05) ${at(f.c - r)},rgba(255,255,255,.5) ${at(f.c - r * .55)},rgba(0,0,0,.28) ${at(f.c)})`;
    return f.open;
  }
  /** Follows the hand, or the numbers that come in, a little behind: a few positions a second look like one movement. */
  function step() {
    raf = 0; if (!on || !a) return;
    const quick = held && !held.key ? .55 : .2, d = [to[0] - x[0], to[1] - x[1]];
    x = Math.hypot(...d) < .3 ? [...to] : [x[0] + d[0] * quick, x[1] + d[1] * quick];
    const open = paint();
    if (on.mine) { tellAll(); if (open >= TURNS) return over(); }
    if (x[0] !== to[0] || x[1] !== to[1]) go();
  }
  const go = () => { if (!raf) raf = requestAnimationFrame(step); };
  function tellAll(now = false) {
    if (!a || !on?.mine) return;
    const t = performance.now(), at = [a[0] / w, a[1] / h, to[0] / w, to[1] / h].map((v, i) => clamp(Math.round(v * 1000), i < 2 ? 0 : -1000 * FAR, i < 2 ? 1000 : 1000 + 1000 * FAR)), key = at.join();
    if (key === last || !now && t - sent < EVERY) return; sent = t; last = key; k.bend(at);
  }
  function over() { if (!on?.mine || on.done) return; on.done = true; held = null; k.turn(); }
  const at = (e) => { const r = root.getBoundingClientRect(), z = k.zoom(); return [(e.clientX - r.left) / z, (e.clientY - r.top) / z]; };
  const limit = (p) => [clamp(p[0], -FAR * w, (1 + FAR) * w), clamp(p[1], -FAR * h, (1 + FAR) * h)];
  function sink() { if (a) { to = [a[0] + (to[0] - a[0]) * SINK, a[1] + (to[1] - a[1]) * SINK]; go(); setTimeout(() => tellAll(true), EVERY); } }

  root.addEventListener("pointerdown", (e) => {
    if (!on?.mine || on.done || e.button) return; e.preventDefault(); root.setPointerCapture(e.pointerId);
    const p = at(e), edge = [[p[0], [clamp(p[0], 0, w), h]], [0, [clamp(p[0], 0, w), 0]], [0, [0, clamp(p[1], 0, h)]], [0, [w, clamp(p[1], 0, h)]]].map(([, q]) => q).sort((q, r) => Math.hypot(p[0] - q[0], p[1] - q[1]) - Math.hypot(p[0] - r[0], p[1] - r[1]))[0];
    for (const i of [0, 1]) { const size = i ? h : w; if (edge[i] < size * .12) edge[i] = 0; else if (edge[i] > size * .88) edge[i] = size; } // near a corner: the corner
    const bent = a && Math.hypot(to[0] - a[0], to[1] - a[1]) > 4 && Math.hypot(p[0] - to[0], p[1] - to[1]) <= Math.hypot(p[0] - edge[0], p[1] - edge[1]) + h * .2; // where it is bent already: go on with that
    if (!bent) { a = edge; x = [...a]; to = [...a]; }
    held = { p, to: [...to], t: e.timeStamp, far: 0 };
  });
  root.addEventListener("pointermove", (e) => { if (!held || held.key || !on) return; const p = at(e), d = [p[0] - held.p[0], p[1] - held.p[1]]; held.far = Math.max(held.far, Math.hypot(...d)); to = limit([held.to[0] + d[0], held.to[1] + d[1]]); go(); });
  const up = (e) => { if (!held || held.key) return; const tap = e.type === "pointerup" && held.far < 6 && e.timeStamp - held.t < 400; held = null; tap ? over() : sink(); };
  root.addEventListener("pointerup", up); root.addEventListener("pointercancel", up);
  /** A key held down bends the long edge up slowly. Let go and it sinks back. */
  function press(down) {
    if (!on?.mine || on.done) return; clearInterval(key);
    if (!down) { if (held?.key) { held = null; sink(); } return; }
    if (k.calm) return over(); // no movement: it just turns
    if (!a || a[1] !== h) { a = [w * .5, h]; x = [...a]; to = [...a]; }
    held = { key: true }; key = setInterval(() => { to = limit([to[0], to[1] - h * .015]); go(); }, 30);
  }
  function close() { clearInterval(key); cancelAnimationFrame(raf); raf = 0; on = held = a = x = to = null; last = ""; root.hidden = true; side.replaceChildren(); }
  /** `p`: {hand, card, mine, who}, or null. */
  function see(p) {
    if (!p) return on && close();
    const room = k.room(), was = on?.hand === p.hand; root.style.translate = `${room.x - room.w / 2}px ${room.y - room.h / 2}px`;
    if (was && w === room.w) return;
    const had = a && [a[0] / w, a[1] / h, to[0] / w, to[1] / h]; w = room.w; h = room.h; on = was ? on : { ...p }; for (const [size, v] of [["width", w], ["height", h], ["--long", w], ["--short", h]]) root.style.setProperty(size, v + "px"); lies.innerHTML = k.back(); draw(p.card);
    if (had) { a = [had[0] * w, had[1] * h]; to = [had[2] * w, had[3] * h]; x = [...to]; } paint(); root.hidden = false; root.classList.toggle("mine", p.mine);
    root.tabIndex = p.mine ? 0 : -1; root.setAttribute("aria-label", `${p.what}, face down. ${p.mine ? "Press to turn it over" : `${p.who} peels it`}`);
    if (!was && !k.calm && !document.hidden) root.animate([{ opacity: 0, scale: .5 }, { opacity: 1, scale: 1 }], { duration: 320, easing: "cubic-bezier(.2,.9,.3,1)" });
  }
  root.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && on?.mine) { e.preventDefault(); e.stopPropagation(); over(); } });
  /** From somebody else's hand. */
  function bent(at) { if (!on || on.mine || k.calm) return; const from = [at[0] * w / 1000, at[1] * h / 1000]; if (!a || a[0] !== from[0] || a[1] !== from[1]) { a = from; x = [...a]; } to = [at[2] * w / 1000, at[3] * h / 1000]; go(); }
  return { el: root, see, bent, press, on: () => !!on, mine: () => !!on?.mine && !on.done, card: () => on?.card, at: () => { const r = k.room(); return [r.x, r.y, r.h]; } };
}
