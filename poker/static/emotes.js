// Emotes: fifteen moods of a poker chip, drawn here, that pop up at the seat of whoever sends one. This file is the drawings and how they move.
// The drawing at rest is already the pose at its best: that is what the choice shows, and all there is with reduced motion.
// data-m names a part. MOVES says how each part goes, in ms from the start; the whole thing is over after its TIME.
// Below them: the choice (makePicker) and what is seen at the seats (mountEmotes). The server says once who sent what; nothing keeps it.
import { cfg, onLook } from "./looks.js";
import { midway } from "./house.js";
import { el, run } from "./panel.js";
import { isHidden } from "./hide.js";
import { cools, left } from "./cool.js";
import { mood } from "./sound.js";
import { CLOVER, EMOTES, IDS, TIME, drawEmote, play } from "./moods.js";

/* ---------- the choice ---------- */
const KEPT = "poker.emotes", ROW = 7, LUCK = "luck", REST = IDS.filter((id) => id !== LUCK); // "Good luck" has a place of its own: the last, or the first while somebody is all in
let order = REST;
try { const was = JSON.parse(localStorage.getItem(KEPT)); if (Array.isArray(was)) order = [...new Set([...was.filter((id) => REST.includes(id)), ...REST])]; } catch { /* storage blocked: the order they come in */ }
/** The last used come first. One that is in the first row already stays where it is, so that fingers and digits find it again. */
function used(id) {
  if (id === LUCK || order.indexOf(id) < ROW) return;
  order = [id, ...order.filter((x) => x !== id)];
  try { localStorage.setItem(KEPT, JSON.stringify(order)); } catch { /* blocked */ }
}
/** Two rows of buttons. show(state, opened): only for who has a seat, at a table where the host has them on. first(): does "Good luck" stand first? Only asked when it opens, so that nothing moves under a finger. key(k): true if it was one of the digits. */
export function makePicker(send, done = () => {}, first = () => false) {
  const node = el("div", { class: "moods", role: "group", "aria-label": "Emotes" });
  let drawn = "", lucky = false;
  let asked = false; // one press at a time, or two quick ones would be two
  const pick = async (id) => {
    if (asked || left("emote")) return;
    asked = true;
    const sent = send("emote", { emote: id }).catch((e) => { if (e.message !== "slow_down") throw e; }); // the ring says it already
    if (await run(sent, null, null, { illegal: "Emotes are off at this table." })) { used(id); done(); }
    asked = false;
  };
  function draw() {
    const all = lucky ? [LUCK, ...order] : [...order, LUCK];
    if (drawn === String(all)) return;
    drawn = String(all);
    node.replaceChildren(...all.map((id, i) => {
      const b = el("button", { type: "button", "aria-label": EMOTES[id][0], title: EMOTES[id][0], onclick: () => pick(id) }, i < 10 && el("kbd", {}, String((i + 1) % 10)));
      b.insertAdjacentHTML("afterbegin", drawEmote(id));
      let stop = null;
      b.onpointerenter = (e) => { if (e.pointerType === "mouse" && !calm.matches) stop ||= play(b.firstChild, 50); };
      b.onpointerleave = () => { stop?.(); stop = null; };
      return b;
    }));
    cools("emote", node);
  }
  return {
    node,
    show(state, opened) { if (opened) lucky = first(); node.hidden = !state?.table.throws || !!state.you.watching; if (!node.hidden) draw(); },
    key(k) { const b = !node.hidden && /^\d$/.test(k) && node.children[(+k + 9) % 10]; if (b) b.click(); return !!b; },
  };
}

/* ---------- at the seats ---------- */
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const box = (e) => e.getBoundingClientRect(), over = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
// What has to be read or pressed. Closed cards are not in it: their backs say nothing.
const TAKEN = ".card.up, .card.mine, .stage>.at:not(.card,.seat,.msg,.chips,.off,.mark,.slot), .msg.on>span, .chips:not(.ghost)>*, .seat:not(.empty)>*:not(.ring,.spot), .bar, .pills, .choose, .made, .later>button";
const SMALL = 30; // less than this is no face any more

/** table: the element the table is in. busy(): the page still shows how a hand ends. */
export function mountEmotes(table, { busy }) {
  const stage = table.querySelector(".stage"), seats = [...table.querySelectorAll(".seat")];
  const layer = el("div", { class: "popped", "aria-live": "polite" }), low = el("div", { class: "popped low", "aria-hidden": "true" }), on = new Map(); // person -> what they show now, and "person>" -> the clover they sent
  stage.append(low, layer);
  let state = null, timer = 0;

  const taken = (plate) => [...table.querySelectorAll(TAKEN), ...document.querySelectorAll("#notices .notice > *")].filter((e) => e !== plate).map(box).filter((r) => r.width && r.height);
  const clear = (r, all) => { const m = (r.right - r.left) * .08, b = { left: r.left + m, right: r.right - m, top: r.top + m, bottom: r.bottom - m }; return !all.some((t) => over(b, t) > 1); };
  /** The best free place that touches the plate, as large as it goes: over closed cards rather than far off, and up rather than down, with its foot behind the plate. */
  function place(plate, want, more = []) {
    const p = box(plate), room = box(table), all = [...taken(plate), ...more], backs = [...table.querySelectorAll(".card:not(.up,.mine)")].map(box);
    const lo = Math.max(0, room.left), hi = Math.min(innerWidth, room.right), top = Math.max(0, room.top), foot = Math.min(innerHeight, room.bottom), mid = (p.left + p.right) / 2;
    for (const gap of [0, p.height * .7, p.height * 1.4]) for (let size = want; size >= SMALL; size *= .88) {
      let best = null;
      const sunk = size * .13, step = size / 6;
      for (let y = p.top - size + sunk - gap; y <= p.bottom + gap; y += step) for (let x = p.left - size - gap; x <= p.right + gap; x += step) {
        const l = Math.max(lo + 1, Math.min(hi - size - 1, x)), r = { left: l, right: l + size, top: y, bottom: y + size };
        if (y < top || r.bottom > foot || over(r, { ...p, top: p.top + sunk, bottom: p.bottom, left: p.left, right: p.right }) > 1) continue;
        const cost = Math.abs(l + size / 2 - mid) / p.width + Math.abs(y + size / 2 - (p.top - size * .4)) / p.height * .7 + backs.reduce((n, b) => n + over(r, b), 0) / size / size * .5;
        if ((!best || cost < best.cost) && clear(r, all)) best = { cost, left: l, top: y, size };
      }
      if (best) return best;
    }
    return null;
  }
  function put(s) {
    const at = place(s.plate, s.want, s.more), a = box(layer), k = a.width / parseFloat(getComputedStyle(layer).width);
    if (!at || !k) return false;
    s.size = at.size;
    Object.assign(s.node.style, { left: `${(at.left - a.left) / k}px`, top: `${(at.top - a.top) / k}px`, width: `${at.size / k}px`, height: `${at.size / k}px` });
    return true;
  }
  function end(id) { on.get(id)?.node.remove(); on.delete(id); if (!on.size) { clearInterval(timer); timer = 0; } }
  const drop = (id) => { end(id); end(`${id}>`); }; // with what they sent to somebody
  /** Something new lies where it is (a card, a bet): it moves aside, or goes. */
  function look() {
    for (const [id, s] of on) if (performance.now() > (s.from || 0) && (performance.now() > s.till || !s.plate.isConnected || !clear(box(s.node), taken(s.plate)) && !put(s))) end(id);
  }
  /** Good luck to somebody: a small clover drifts from the emote to their plate and stays beside it for a moment. Under everything on its way, and without a free place beside the plate it goes behind it. */
  function wish(from, to, chip) {
    const plate = seats[state.people.find((p) => p.id === to)?.seat]?.querySelector(".plate");
    if (!plate) return;
    const START = calm.matches ? 0 : 520, FLY = calm.matches ? 0 : 700, ALL = 2500, t = performance.now(), p = box(plate), a = box(chip), l = box(low), k = l.width / parseFloat(getComputedStyle(low).width);
    const s = { plate, want: Math.max(SMALL, p.height * .7), more: [...on.values()].map((x) => box(x.node)), from: t + START + FLY, till: t + ALL, node: el("div", { class: "mood wished" }) };
    s.node.innerHTML = `<svg viewBox="-22 -22 44 44" aria-hidden="true">${CLOVER}</svg>`;
    low.append(s.node);
    const free = put(s), size = free ? s.size : SMALL;
    if (!k) return s.node.remove();
    if (!free) { Object.assign(s.node.style, { left: `${((p.left + p.right - size) / 2 - l.left) / k}px`, top: `${((p.top + p.bottom - size) / 2 - l.top) / k}px`, width: `${size / k}px`, height: `${size / k}px` }); s.till = s.from; }
    on.set(`${from}>`, s);
    const r = box(s.node), dx = (a.left + a.width * .82 - r.left - size / 2) / k, dy = (a.top + a.height * .27 - r.top - size / 2) / k, at = (ms) => Math.min(1, ms / ALL);
    s.node.firstChild.animate(calm.matches ? [{ opacity: 0 }, { opacity: 1, offset: .08 }, { opacity: 1, offset: .9 }, { opacity: 0 }] : [
      { opacity: 0, transform: `translate(${dx}px,${dy}px) scale(.8)` }, { opacity: 0, transform: `translate(${dx}px,${dy}px) scale(.8)`, offset: at(START) }, { opacity: 1, transform: `translate(${dx * .9}px,${dy * .9}px) rotate(-30deg) scale(.9)`, offset: at(START + 120), easing: "ease-in-out" },
      { opacity: 1, transform: "rotate(8deg) scale(1.15)", offset: at(START + FLY), easing: "ease-in-out" }, { opacity: 1, transform: "rotate(-6deg)", offset: at(START + FLY + 260), easing: "ease-in-out" }, { opacity: 1, transform: "rotate(5deg)", offset: .92, easing: "ease-in" }, { opacity: 0, transform: "scale(.4)" }], { duration: ALL, fill: "both" });
  }
  function show({ from, emote, to }) {
    if (!cfg.talk || document.hidden || !Object.hasOwn(EMOTES, emote) || isHidden(from) || !state) return;
    const who = state.people.find((p) => p.id === from), plate = seats[who?.seat]?.querySelector(".plate");
    if (!plate) return;
    const other = emote === LUCK && to !== from && state.people.find((p) => p.id === to);
    drop(from);
    const [stay, begins] = TIME[emote], live = midway(state) || busy(), p = box(plate), inner = el("div");
    inner.innerHTML = drawEmote(emote);
    const s = { plate, want: p.height * (live ? 1.15 : 1.9), till: performance.now() + stay, node: el("div", { class: "mood" }, el("span", {}, `${who.name}: ${EMOTES[emote][0]}${other ? `, ${other.name}` : ""}`), inner) };
    layer.append(s.node);
    if (!put(s)) return s.node.remove();
    on.set(from, s);
    timer ||= setInterval(look, 100);
    if (other) wish(from, to, s.node);
    // one clock for both: a slow phone begins to move later than it was asked to
    const together = (a) => { if (cfg.moods) a.ready.then(() => { if (on.get(from) === s) mood(emote, (p.left + p.width / 2) / innerWidth, a.startTime + begins); }, () => {}); };
    if (calm.matches) return together(inner.animate([{ opacity: 0 }, { opacity: 1, offset: .08 }, { opacity: 1, offset: .92 }, { opacity: 0 }], { duration: stay, fill: "both" }));
    play(inner.firstChild);
    const r = box(s.node), x = Math.max(0, Math.min(100, (p.left + p.width / 2 - r.left) / r.width * 100)), y = Math.max(0, Math.min(100, (p.top + p.height / 2 - r.top) / r.height * 100));
    inner.style.transformOrigin = `${x}% ${y}%`; // out of the plate, and back into it
    together(inner.animate([{ scale: 0, easing: "cubic-bezier(.2,.8,.3,1)" }, { scale: 1.14, offset: 170 / stay, easing: "ease-in-out" }, { scale: 1, offset: 280 / stay }, { scale: 1, opacity: 1, offset: 1 - 170 / stay, easing: "ease-in" }, { scale: .3, opacity: 0 }], { duration: stay, fill: "both" }));
  }
  const quiet = onLook((k) => { if (k === "talk" && !cfg.talk) for (const id of [...on.keys()]) end(id); });
  return { show, update(next) { state = next; }, drop, destroy() { clearInterval(timer); quiet(); layer.remove(); low.remove(); } };
}
