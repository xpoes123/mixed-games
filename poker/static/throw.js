// Things people throw at each other: tap somebody's seat, pick one of eight. The drawings are our own.
// The server says once who threw what at whom, and it is shown once. The same choice, well apart from the things, has a flip for that person's stack: it only opens the dialog. While a hand runs everything passes under the cards, the chips and the plates,
// and what lands shows faintly behind the name and the chips on the plate, so nothing that somebody needs is ever covered.
// The same choice, on the seat of somebody who has folded, is where you show them your cards (sweat, docs/API.md): a button of its own above
// the things, well apart from them, and then a question. What was shown cannot be taken back.
import { cfg, onLook } from "./looks.js";
import { cools, left } from "./cool.js";
import { CLOVER } from "./moods.js";
import { mayAsk } from "./facedoor.js";
import { el, flipStacks, run } from "./panel.js";
import { midway, wantsBet } from "./house.js";

/* ---------- drawings ---------- */
const n1 = (v) => +v.toFixed(1);
/** A splash: a closed line around an oval, out and in again, never the same twice around but always the same drawing. */
function blob(x, y, rx, ry, spikes, seed, deep = .6) {
  let q = seed;
  const dice = () => (q = q * 16807 % 2147483647) / 2147483647, L = [];
  for (let i = 0; i < spikes * 2; i++) {
    const a = (i + (dice() - .5) * .5) / spikes * Math.PI, r = i % 2 ? deep + dice() * .12 : .8 + dice() * .3;
    L.push([x + Math.cos(a) * rx * r, y + Math.sin(a) * ry * r]);
  }
  const mid = (a, b) => `${n1((a[0] + b[0]) / 2)} ${n1((a[1] + b[1]) / 2)}`;
  return `M${mid(L.at(-1), L[0])}${L.map((p, i) => `Q${n1(p[0])} ${n1(p[1])} ${mid(p, L[(i + 1) % L.length])}`).join("")}z`;
}
const dots = (color, list) => list.map(([x, y, r]) => `<circle data-m="out" cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`).join("");
const HEART = "M24 42C10 32 4 25 4 17a10.500 10.500 0 0 1 20-4.500A10.500 10.500 0 0 1 44 17c0 8-6 15-20 25z";
const at = (x, y, k, inner, move, more = "") => `<g transform="translate(${x} ${y}) scale(${k}) translate(-24 -24)"><g data-m="${move}" ${more}>${inner}</g></g>`;

const DRAWN = {
  tomato: `<path d="M24 12C34 7 45 14 45 26S36 45 24 45 3 38 3 26 14 7 24 12z" fill="#d9382c"/><path d="M41 15c6 12 0 26-17 26-8 0-14-3-18-8 3 7 10 12 18 12 12 0 21-7 21-19 0-4-1-8-4-11z" fill="#b22a22"/><path d="M10 20c1-3 3-5 6-5" fill="none" stroke="#f58d7d" stroke-width="3" stroke-linecap="round"/><path d="M24 14c-4 4-8 4-11 2 3-1 5-3 7-4-2-1-4-1-5-3 3-1 6 0 8 2l0-7 3 0 0 7c2-2 5-3 8-2-1 2-3 2-5 3 2 1 4 3 7 4-4 2-8 2-12-2z" fill="#3f8f45"/>`,
  egg: `<path d="M24 3C33 3 41 17 41 28S34 45 24 45 7 39 7 28 15 3 24 3z" fill="#f5ecdc"/><path d="M36 14c4 12 1 26-13 26-6 0-11-2-14-6 3 7 8 11 15 11 10 0 17-6 17-17 0-5-2-10-5-14z" fill="#dccbb0"/><path d="M15 19c1-4 3-7 5-9" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>`,
  pie: `<path d="M3 31h42l-6 9a4 4 0 0 1-3 2H12a4 4 0 0 1-3-2z" fill="#aeb4bd"/><path d="M6 35.500h36" stroke="#888f99" stroke-width="2"/><path d="M1 30q2-5 6-2 3-5 7 0 3-5 7 0 3-5 6 0 3-5 7 0 3-5 7 0 4-3 6 2 0 4-4 4H5q-4 0-4-4z" fill="#c78a45"/><path d="M5 27c0-5 5-8 9-6 1-6 7-9 11-6 5-3 10 0 10 5 5-1 8 3 8 7-12 3-26 3-38 0z" fill="#fff7e8"/><path d="M13 25c7 2 15 2 22 0M18 18c4 2 8 2 11 0" fill="none" stroke="#e6d6b8" stroke-width="2" stroke-linecap="round"/><circle cx="24" cy="10.500" r="4.500" fill="#cf2f3a"/>`,
  fish: `<path d="M34 24l12-11c1 7 1 15 0 22z" fill="#4c7d9c"/><path d="M18 13c4-6 11-7 15-5-1 4-3 7-6 8zM20 35c3 4 7 5 11 4 0-3-2-6-4-7z" fill="#4c7d9c"/><path d="M2 25C8 14 26 9 38 24 26 39 8 36 2 25z" fill="#6fa3c2"/><path d="M2 25c8 5 24 7 36-1C26 39 8 36 2 25z" fill="#d6e6ee"/><path d="M15 17c3 5 3 10 0 15M22 19q3 3 0 6M28 20q3 3 0 5" fill="none" stroke="#4c7d9c" stroke-width="2" stroke-linecap="round"/><circle cx="9.500" cy="22" r="2.600" fill="#fff"/><circle cx="9.500" cy="22" r="1.400" fill="#15181c"/>`,
  beer: `<path d="M34 19h5a6 6 0 0 1 6 6v7a6 6 0 0 1-6 6h-5" fill="none" stroke="#d6dde3" stroke-width="4"/><path d="M8 13h27v29a3 3 0 0 1-3 3H11a3 3 0 0 1-3-3z" fill="#eaa827"/><path d="M27 13h8v29a3 3 0 0 1-3 3h-5z" fill="#c98818"/><path d="M14 23v15M21 23v15" stroke="#f8d06a" stroke-width="3" stroke-linecap="round"/><path d="M6 15a5 5 0 0 1 4-8c1-4 7-5 10-3 4-3 9-1 10 2 5-1 8 3 7 7-1 3-4 4-6 3-1 2-4 2-5 0-2 0-2 6-5 6s-2-6-4-6c-3 2-8 2-11-1z" fill="#fff8e9"/>`,
  rose: `<path d="M25 24c1 8 0 15-3 23" fill="none" stroke="#3f8f45" stroke-width="3" stroke-linecap="round"/><path d="M24 36c3-6 8-8 14-7-2 6-7 9-14 7zM23 41c-4-5-8-6-13-4 3 5 7 7 13 4z" fill="#4fa055"/><path d="M12 9c3-1 5 0 7 1 1-4 4-7 7-8 2 2 4 4 5 7 2-1 5-1 7 0 1 9-3 18-13 18S11 18 12 9z" fill="#c9293a"/><path d="M19 10c-1 5 1 9 6 11 5-2 7-6 6-12-2 4-4 6-7 7-2-1-4-3-5-6z" fill="#e4505e"/><path d="M12 9c1 8 5 13 13 18 8-5 12-10 13-18 1 9-3 18-13 18S11 18 12 9z" fill="#a01d2d"/>`,
  clover: `<path d="M25 24c0 9 3 16 9 21" fill="none" stroke="#2e7a3b" stroke-width="3" stroke-linecap="round"/>${[45, 135, 225, 315].map((a) => `<g transform="rotate(${a} 24 22)"><path d="M24 22C15 15 13 11 14 6c1-4 7-5 10-1 3-4 9-3 10 1 1 5-1 9-10 16z" fill="#3f9b4d"/><path d="M24 20V11" stroke="#7cc886" stroke-width="2" stroke-linecap="round"/></g>`).join("")}`,
  heart: `<path d="${HEART}" fill="#e2475b"/><path d="M42 11c3 8-3 17-18 27C16 33 9 27 6 22c3 7 9 13 18 20 14-10 20-17 20-25 0-2-1-4-2-6z" fill="#bd3146"/><path d="M11 17c0-3 2-5 5-5" fill="none" stroke="#f7a3ae" stroke-width="3.500" stroke-linecap="round"/>`,
};
const draw = (item) => `<svg viewBox="0 0 48 48" aria-hidden="true">${DRAWN[item]}</svg>`;

// What is left on the plate. 120 by 80; the plate is the middle, about 100 by 52. data-m: how a part moves, see MOVES.
const LANDED = {
  tomato: `<g data-m="splat"><path d="${blob(60, 41, 52, 29, 11, 7)}" fill="#b22a22"/><path d="${blob(58, 39, 43, 24, 10, 21, .7)}" fill="#d9382c"/><g fill="#f6c667"><ellipse cx="42" cy="32" rx="3" ry="2"/><ellipse cx="55" cy="45" rx="3" ry="2"/><ellipse cx="72" cy="30" rx="3" ry="2"/><ellipse cx="80" cy="44" rx="3" ry="2"/><ellipse cx="60" cy="26" rx="3" ry="2"/></g></g><path data-m="drip" d="M40 58h9v11a4.500 4.500 0 0 1-9 0zM74 60h7v7a3.500 3.500 0 0 1-7 0z" fill="#b22a22"/>${dots("#d9382c", [[8, 18, 4], [112, 22, 3.5], [103, 68, 4], [18, 66, 3], [62, 4, 3]])}`,
  egg: `<g data-m="splat"><path d="${blob(60, 42, 50, 30, 8, 5, .74)}" fill="#e3ddcf"/><path d="${blob(59, 40, 46, 27, 8, 5, .74)}" fill="#fffaf0"/></g><g data-m="splat"><circle cx="62" cy="40" r="14" fill="#eda31f"/><circle cx="61" cy="39" r="13" fill="#fbbe3a"/><path d="M53 37c1-3 3-5 6-5" fill="none" stroke="#fff3cf" stroke-width="3" stroke-linecap="round"/></g><path data-m="drip" d="M80 62h8v9a4 4 0 0 1-8 0z" fill="#fffaf0"/><path data-m="left" d="M20 20C20 8 34 2 44 8l-4 7 1 7-7-1-4 7-5-5z" fill="#f5ecdc"/><path data-m="right" d="M100 20C100 8 86 2 76 8l4 7-1 7 7-1 4 7 5-5z" fill="#e8dac2"/>`,
  pie: `<g data-m="splat"><path d="${blob(60, 42, 53, 29, 9, 33, .72)}" fill="#e6d6b8"/><path d="${blob(59, 40, 48, 26, 9, 33, .74)}" fill="#fff7e8"/><path d="M40 34q8-10 20-6t20 2M44 50q12 6 30-1" fill="none" stroke="#e6d6b8" stroke-width="3" stroke-linecap="round"/></g>${at(60, 40, .85, `<ellipse cx="24" cy="24" rx="27" ry="24" fill="#aeb4bd"/><ellipse cx="24" cy="24" rx="20" ry="17.500" fill="#c3c8cf"/><ellipse cx="24" cy="24" rx="20" ry="17.500" fill="none" stroke="#888f99" stroke-width="1.500"/>`, "slide")}${dots("#c78a45", [[9, 24, 3.5], [111, 28, 4], [98, 70, 3], [24, 69, 3.5]])}<circle data-m="out" cx="72" cy="5" r="5" fill="#cf2f3a"/>`,
  fish: `${at(60, 40, 1.2, DRAWN.fish, "flop")}<g fill="none" stroke="#bfe0f0" stroke-width="3" stroke-linecap="round" data-m="flash"><path d="M14 22L4 14M106 22l10-8M12 58L3 65M108 58l9 7"/></g>${dots("#9fcbe2", [[26, 10, 3], [94, 10, 3.5], [60, 74, 3]])}`,
  beer: `${at(39, 42, 1.12, `<g transform="matrix(-1 0 0 1 48 0)">${DRAWN.beer}</g>`, "clinkL")}${at(81, 42, 1.12, DRAWN.beer, "clinkR")}<g fill="none" stroke="#fff3cf" stroke-width="3" stroke-linecap="round" data-m="flash"><path d="M60 9V1M50 11l-5-7M70 11l5-7"/></g>${dots("#fff8e9", [[44, 5, 3], [76, 6, 3.5], [60, 2, 2.5]])}`,
  rose: `${at(60, 41, 1.08, DRAWN.rose, "stand")}<g fill="#d63a4a">${[[22, 24], [98, 20], [30, 56], [90, 54], [104, 40]].map(([x, y], i) => `<path data-m="fall" data-i="${i}" d="M${x} ${y}q8-6 11 2-3 8-11 5-3-3 0-7z"/>`).join("")}</g>`,
  clover: `${at(60, 41, 1.08, DRAWN.clover, "stand")}${[[18, 26], [102, 24], [24, 60], [98, 60]].map(([x, y], i) => `<path data-m="wink" data-i="${i}" d="M${x} ${y - 8}q1.500 6.500 8 8-6.500 1.500-8 8-1.500-6.500-8-8 6.500-1.500 8-8z" fill="#f3d36b"/>`).join("")}`,
  heart: `${at(60, 41, 1.1, DRAWN.heart, "beat")}${[[18, 50, .32], [102, 46, .36], [30, 24, .24], [92, 20, .24]].map(([x, y, k], i) => at(x, y, k, `<path d="${HEART}" fill="#f0788a"/>`, "rise", `data-i="${i}"`)).join("")}`,
};
const NAMES = { tomato: "Tomato", egg: "Egg", pie: "Pie", fish: "Fish", beer: "Beer", rose: "Rose", clover: "Clover", heart: "Heart" };
const SPIN = { tomato: 400, egg: 540, pie: -14, fish: 640, beer: 20, rose: 360, clover: 360, heart: 12 }; // degrees on the way

/* ---------- how the parts move. The times are ms after landing ---------- */
const STAY = 1300, OUT = "cubic-bezier(.2,.8,.3,1)";
const t = (...list) => ({ transform: list.join(" ") });
const MOVES = {
  splat: () => [[{ ...t("scale(.25)"), opacity: .5 }, { ...t("scale(1.1)"), opacity: 1, offset: .55 }, t("scale(1)")], 240],
  out: (e, dx, dy) => [[{ ...t(`translate(${-dx}px,${-dy}px) scale(.4)`) }, t("translate(0,0) scale(1)")], 300],
  drip: () => [[t("scaleY(.1)"), t("scaleY(1)")], 900, 180, "0 0"],
  left: () => [[t("translate(26px,14px)"), t("rotate(-24deg)"), { ...t("translate(-12px,48px) rotate(-90deg)"), opacity: 0 }], 800],
  right: () => [[t("translate(-26px,14px)"), t("rotate(24deg)"), { ...t("translate(12px,48px) rotate(90deg)"), opacity: 0 }], 800],
  slide: () => [[t("scale(1.05)"), { ...t("scale(1)"), offset: .3 }, { ...t("translate(0,14px) rotate(8deg)"), opacity: 1, offset: .7 }, { ...t("translate(4px,44px) rotate(24deg)"), opacity: 0 }], 900],
  flop: () => [[t("rotate(-8deg) scale(1.15,.8)"), t("rotate(16deg)"), t("translate(0,-7px) rotate(-18deg)"), t("rotate(12deg)"), t("translate(0,-4px) rotate(-10deg)"), t("rotate(4deg)")], 900],
  flash: () => [[{ opacity: 1, ...t("scale(.9)") }, { opacity: 0, ...t("scale(1.12)") }], 420],
  clinkL: () => [[t("translate(-16px,2px) rotate(-14deg)"), t("translate(4px,0) rotate(9deg)"), t("translate(-2px,0) rotate(-3deg)"), t("rotate(0)")], 460],
  clinkR: () => [[t("translate(8px,-4px) rotate(10deg)"), t("translate(-4px,0) rotate(-9deg)"), t("translate(2px,0) rotate(3deg)"), t("rotate(0)")], 460],
  stand: () => [[t("scale(.7) rotate(-14deg)"), t("scale(1.12) rotate(5deg)"), t("scale(1)")], 380],
  fall: (e, dx, dy, i) => [[{ ...t(`translate(${-dx * .8}px,${-dy * .8}px) scale(.3)`), opacity: 0 }, { ...t("rotate(20deg)"), opacity: 1, offset: .35 }, { ...t(`translate(${i % 2 ? 6 : -6}px,16px) rotate(${i % 2 ? 90 : -70}deg)`), opacity: .9 }], 1150, i * 40],
  wink: (e, dx, dy, i) => [[t("scale(0)"), t("scale(1.15)"), t("scale(0)"), t("scale(.9)"), t("scale(0)")], 1100, i * 90],
  beat: () => [[t("scale(.7)"), t("scale(1.18)"), t("scale(.96)"), t("scale(1.14)"), t("scale(1)")], 760],
  rise: (e, dx, dy, i) => [[{ ...t("translate(0,30px) scale(.2)"), opacity: 0 }, { ...t("translate(0,0) scale(1)"), opacity: 1, offset: .4 }, { ...t("translate(0,-34px) scale(.9)"), opacity: 0 }], 1050, i * 80],
};

/** table: the element the table is in. busy(): the page still shows how a hand ends. react(): your own seat was tapped. flip(id): ask about a flip for their stack. manage(id): the host's tools for them. allIn(): who is all in while cards are to come. */
export function mountThrows(root, table, { send, busy, react, flip, match, manage, allIn = () => [] }) {
  const stage = table.querySelector(".stage"), seats = [...table.querySelectorAll(".seat")];
  let state = null, aim = null, flying = 0, asking = 0; // asking: since when the question is up, 0 when it is not
  const layer = el("div", { class: "throws", "aria-hidden": "true" }), there = el("div", { class: "throws there", "aria-hidden": "true" }); // what flies, and what has landed: over the plates, under open cards
  stage.append(there, layer);
  const low = (on) => { for (const x of [layer, there]) x.classList.toggle("low", on); return on; };
  const live = () => !!state && midway(state) || busy();
  const throwing = () => !!state?.table.throws && cfg.throws && !state.you.watching;
  const flippable = (p) => !!state && !!flip && !state.flip_by && !state.you.flip_wait && state.you.can.includes("flip_start") && flipStacks(state).some((x) => x.id === p.id);
  const askable = (p) => !!state && !!match && mayAsk(state, p);
  const lucky = (p) => !!state?.table.throws && !state.you.watching && allIn().includes(p.id);
  const managed = () => !!state && !!manage && !state.table.practice && ["set_stack", "put_out"].some((c) => state.you.can.includes(c)); // what there is to do under Players
  /** May I show this person my cards: I am still in, nobody sees them yet, and they have folded. The server checks it all again. */
  function showable(p) {
    const h = state?.hand, of = (id) => h.players.find((x) => x.person === id);
    if (!h || h.done || h.roll || !state.table.sweat || !state.you.can.includes("sweat")) return false;
    const me = of(state.you.id), they = of(p.id);
    return !!me && !me.folded && !me.shown && !!they?.folded && !state.sweats.some((x) => x.from === state.you.id && x.to === p.id);
  }
  const others = () => state && !state.ofc /* there the plates are away */ ? state.people.filter((p) => !p.left && p.id !== state.you.id && (throwing() || showable(p) || flippable(p) || askable(p) || lucky(p) || managed())).sort((a, b) => (a.seat - (state.you.seat ?? 0) + 6) % 6 - (b.seat - (state.you.seat ?? 0) + 6) % 6) : [];

  /* ---------- a seat to tap, and the choice ---------- */
  const still = (e) => e.preventDefault(); // no focus: the keys stay with the table
  const spots = seats.map((seat, i) => {
    const b = el("button", { type: "button", class: "spot", tabindex: "-1", hidden: true, onmousedown: still, onclick: () => {
      const who = state.people.find((p) => p.seat === i);
      if (who?.id === state.you.id) { open(null); react(); } else if (who && lucky(who) && !throwing() && !flippable(who) && !askable(who) && !managed()) wish(who.id); else if (who && managed() && !lucky(who) && !throwing() && !showable(who) && !flippable(who) && !askable(who)) manage(who.id); else if (who) open(aim === who.id ? null : who.id);
    } });
    seat.append(b);
    return b;
  });
  const title = el("b"), pick = Object.keys(NAMES).map((item, i) => {
    const b = el("button", { type: "button", "aria-label": NAMES[item], title: NAMES[item], onmousedown: still, onclick: () => { if (left("throw")) return; const person = aim; open(null); run(send("throw", { person, item }).catch((e) => { if (e.message !== "slow_down") throw e; }), null, null, { illegal: "Throwing is off at this table." }); } }, el("kbd", {}, String(i + 1)));
    b.insertAdjacentHTML("afterbegin", draw(item));
    return b;
  });
  const btn = (cls, onclick, ...kids) => el("button", { type: "button", class: cls, onmousedown: still, onclick }, ...kids);
  const showTo = el("span"), offer = btn("offer upper", () => question(true), showTo, el("kbd", {}, "\u21e7C"));
  const wish = (person) => { open(null); if (!left("emote")) run(send("emote", { emote: "luck", person }).catch((e) => { if (e.message !== "slow_down") throw e; }), null, null, { illegal: "Emotes are off at this table." }); };
  const luckTo = el("span"), luck = btn("", () => { if (!left("emote")) wish(aim); }, luckTo, el("kbd", {}, "\u21b5")), luckBox = el("div", { class: "wish upper", hidden: true }, luck);
  luck.insertAdjacentHTML("afterbegin", `<svg viewBox="-22 -22 44 44" aria-hidden="true">${CLOVER}</svg>`); cools("emote", luckBox);
  const at = el("p", {}, "Throw at ", title), things = el("div", { class: "things" }, pick);
  cools("throw", things);
  const asked = el("b"), yes = btn("btn white", () => reveal(), "Show cards", el("kbd", {}, "\u21b5")), ask = el("div", { class: "asks" }, el("p", {}, asked, el("small", {}, "Only they see them, until this hand is over. You can't take it back.")), el("div", {}, btn("btn", () => question(false), "Back"), yes));
  const stack = el("button", { type: "button", class: "stack", onmousedown: still, onclick: () => { const id = aim; open(null); flip(id); } }, "Flip for this stack", el("kbd", {}, "\u21e7F"));
  const face = btn("stack face", () => { const id = aim; open(null); match(id); }, "Challenge to open-face");
  const tools = btn("manage", (e) => { const id = aim; open(null); manage(id, !e.detail); }, el("span"), el("kbd", {}, "M"));
  const box = el("section", { class: "aim", hidden: true }, el("div", {}, offer, luckBox, at, things, ask, stack, face, tools));
  root.append(box);
  const away = (e) => { if (aim && !box.contains(e.target) && !e.target.closest?.(".spot")) open(null); };
  const moved = () => open(null);
  addEventListener("pointerdown", away, true);
  addEventListener("resize", moved);
  /** The question takes the place of everything else, in the same corner, with words where the first button was: a double tap shows nothing. */
  function question(on) {
    const who = on && state.people.find((p) => p.id === aim);
    if (on && !(who && showable(who))) return;
    const whom = state.people.find((p) => p.id === aim);
    if (!on && asking && !throwing() && !flippable(whom) && !askable(whom) && !managed()) return open(null);
    asking = on ? performance.now() : 0;
    asked.textContent = on ? `Show ${who.name} your cards?` : "";
    ask.hidden = !on; luckBox.hidden = on || !lucky(whom); offer.hidden = on || !showable(whom); stack.hidden = on || !flippable(whom); face.hidden = on || !askable(whom); at.hidden = things.hidden = on || !throwing(); tools.hidden = on || !managed();
  }
  function reveal() {
    if (!asking || performance.now() - asking < 400) return;
    const person = aim, hand = state.hand.hand; open(null);
    run(send("sweat", { person, hand }), null, null, { illegal: "That is not possible any more." });
  }
  function open(id) {
    const who = others().find((p) => p.id === id);
    aim = who ? id : null; asking = 0; offer.disabled = false;
    box.hidden = !who;
    seats.forEach((s, i) => s.classList.toggle("aimed", who?.seat === i));
    if (!who) { if (box.contains(document.activeElement)) document.activeElement.blur(); return; }
    title.textContent = who.name;
    showTo.textContent = `Show ${who.name} my cards`; luckTo.textContent = `Good luck, ${who.name}`; tools.firstChild.textContent = `Manage ${who.name}`;
    box.setAttribute("aria-label", words(who));
    stack.disabled = face.disabled = false; question(!throwing() && !flippable(who) && !askable(who) && !lucky(who) && !managed()); put(); // when there is nothing else here the tap can only have meant this
  }
  const words = (who) => { const all = [lucky(who) && `Wish ${who.name} good luck`, showable(who) && `Show ${who.name} your cards`, throwing() && `Throw something at ${who.name}`, flippable(who) && `Flip for ${who.name}'s stack`, askable(who) && `Challenge ${who.name} to open-face`, managed() && `Manage ${who.name}`].filter(Boolean).join(", or "); return all.replace(/, or (.)/g, (_, c) => `, or ${c.toLowerCase()}`); };
  /** Beside the seat, where it lies on the least that has to be read, and never on the buttons. */
  function put() {
    const p = seats[state.people.find((x) => x.id === aim).seat].querySelector(".plate").getBoundingClientRect(), b = box.getBoundingClientRect(), gap = 10;
    const floor = table.querySelector(".made").getBoundingClientRect().top - 4, fit = (v, lo, hi) => Math.max(lo, Math.min(hi, v)), mid = p.left + p.width / 2 - b.width / 2, side = p.top + p.height / 2 - b.height / 2;
    const flat = innerHeight <= 430, taken = [...stage.querySelectorAll(".card,.chips svg,.amt,.plate,.pot:not(.off),.total span,.cap b"), ...(flat ? document.querySelectorAll("#top button") : [])].map((e) => [e.getBoundingClientRect(), e.closest("#top") ? 20 : e.matches(".mine") ? 6 : e.matches(".plate,.amt") ? 3 : 1]); // a phone on its side needs the height: there the box may stand between the buttons at the top
    const mine = [...stage.querySelectorAll(".card.mine")].map((e) => e.getBoundingClientRect()), own = Math.min(...mine.map((r) => r.top), floor) - 4 - b.height; // beside the seat, but above your cards
    const past = mine.length ? [[Math.max(...mine.map((r) => r.right)) + 8, side], [Math.min(...mine.map((r) => r.left)) - 8 - b.width, side]] : []; // or beside your cards, where a phone on its side has no room above them
    const ways = [[mid, p.bottom + gap], [mid, p.top - gap - b.height], [p.right + gap, side], [p.left - gap - b.width, side], [p.right + gap, own], [p.left - gap - b.width, own]];
    const rate = ([x, y]) => {
      const l = fit(x, 8, innerWidth - 8 - b.width), o = fit(y, flat ? 8 : 52, floor - b.height), over = (r) => Math.max(0, Math.min(r.right, l + b.width) - Math.max(r.left, l)) * Math.max(0, Math.min(r.bottom, o + b.height) - Math.max(r.top, o));
      return [taken.reduce((n, [r, k]) => n + over(r) * k, over(p) * 20), l, o, Math.max(0, ...mine.map((r) => (over(r) ? o + b.height - r.top : 0)))];
    }, best = (list) => list.map(rate).sort((x, y) => x[3] - y[3] || x[0] - y[0])[0] /* as little as can be on your cards */, near = best(ways), [, left, top] = near[3] ? best([...ways, ...past]) : near;
    box.style.left = `${left}px`; box.style.top = `${top}px`;
  }

  /* ---------- on the way, and there ---------- */
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  function place(id) {
    const at = state?.people.find((p) => p.id === id)?.seat, plate = seats[at]?.querySelector(".plate"), r = plate?.getBoundingClientRect(), a = layer.getBoundingClientRect(), k = a.width / parseFloat(getComputedStyle(layer).width);
    return r?.width && k ? { plate, x: (r.left + r.width / 2 - a.left) / k, y: (r.top + r.height / 2 - a.top) / k, w: r.width / k, h: r.height / k, top: -a.top / k } : null; // in the stage's own units
  }
  function show({ from, to, item }) {
    if (!cfg.throws || document.hidden || !Object.hasOwn(DRAWN, item) || flying > 7) return;
    const a = place(from), b = place(to);
    if (!b) return;
    flying++;
    low(live());
    if (calm.matches || !a) return land(to, item);
    const far = Math.hypot(b.x - a.x, b.y - a.y), size = b.h * .95, high = Math.min(40 + far * .2, Math.max(16, Math.min(a.y, b.y) - b.top - size)), ms = Math.max(440, Math.min(760, 380 + far * .55));
    const node = el("div", { class: "thing" });
    node.innerHTML = draw(item);
    node.style.width = node.style.height = `${size}px`;
    layer.append(node);
    const turn = SPIN[item] * (b.x < a.x ? -1 : 1), N = 16;
    node.animate(Array.from({ length: N + 1 }, (_, i) => {
      const s = i / N, up = 4 * s * (1 - s);
      return { opacity: 1, transform: `translate(${n1(a.x + (b.x - a.x) * s - size / 2)}px,${n1(a.y + (b.y - a.y) * s - high * up - size / 2)}px) rotate(${n1(turn * s)}deg) scale(${(.6 + .4 * s + .3 * up).toFixed(2)})` };
    }), { duration: ms });
    setTimeout(() => { node.remove(); land(to, item); }, ms);
  }
  function land(to, item) {
    const b = place(to);
    if (!b || document.hidden) return void flying--;
    const under = low(live()), w = b.w * 1.2, nodes = [el("div", { class: "landed" })];
    Object.assign(nodes[0].style, { width: `${w}px`, height: `${w * 2 / 3}px`, left: `${b.x - w / 2}px`, top: `${b.y - w / 3}px` });
    there.append(nodes[0]);
    if (under) { nodes.push(el("div", { class: "mess" }, el("div", { class: "landed" }))); b.plate.append(nodes[1]); }
    for (const node of nodes) {
      const home = node.matches(".mess") ? node.firstChild : node;
      home.innerHTML = `<svg viewBox="0 0 120 80" aria-hidden="true">${LANDED[item]}</svg>`;
      if (calm.matches) { home.animate([{ opacity: 0 }, { opacity: 1, offset: .1 }, { opacity: 1, offset: .85 }, { opacity: 0 }], { duration: STAY }); continue; }
      for (const e of home.querySelectorAll("[data-m]")) {
        const c = e.getBBox(), [frames, duration, delay = 0, origin = ""] = MOVES[e.dataset.m](e, c.x + c.width / 2 - 60, c.y + c.height / 2 - 40, +e.dataset.i || 0);
        e.style.transformOrigin = origin;
        e.animate(frames, { duration, delay, easing: OUT, fill: "both" });
      }
      node.animate([{ opacity: 0 }], { duration: 260, delay: STAY - 260, fill: "forwards", easing: "ease-in" });
    }
    if (!calm.matches && !under) b.plate.animate([{ translate: "0 0" }, { translate: "0 3px" }, { translate: "0 0" }], { duration: 220 });
    setTimeout(() => { nodes.forEach((n) => n.remove()); flying--; }, STAY);
  }

  function spotsNow() {
    const can = new Set(others().map((p) => p.seat));
    spots.forEach((b, i) => {
      const mine = i === state?.you.seat, who = state?.people.find((p) => p.seat === i);
      b.hidden = !mine && !can.has(i);
      b.setAttribute("aria-label", mine ? "Chat and emotes" : who ? words(who) : "");
    });
    // An open choice never changes its shape under a finger: the button for the cards does not come or go, it only stops working.
    const who = aim && others().find((p) => p.id === aim);
    if (aim && (!who || asking && !showable(who))) open(null);
    else if (aim && !offer.hidden) offer.disabled = !showable(who);
    if (aim && !stack.hidden) stack.disabled = !flippable(who);
    if (aim && !face.hidden) face.disabled = !askable(who);
    if (aim && !tools.hidden) tools.disabled = !managed();
  }
  const quiet = onLook((k) => { if (k !== "throws") return; if (!cfg.throws) { layer.replaceChildren(); there.replaceChildren(); table.querySelectorAll(".mess").forEach((e) => e.remove()); } spotsNow(); });

  return {
    show,
    update(next) {
      const turn = !!(next.legal || next.house?.legal || next.ofc?.mine?.now) && next.turn_id !== state?.turn_id || wantsBet(next) && !(state && wantsBet(state));
      state = next;
      if (live()) low(true);
      if (turn) open(null); // your turn: the whole table is needed
      spotsNow();
    },
    /** From the keyboard: at whoever won, or the next player. */
    open() {
      const L = others(), won = L.find((p) => seats[p.seat].classList.contains("win"));
      open(aim ? null : (won || L[0])?.id);
    },
    /** Whose choice is open, and it closes. */
    aimed() { const id = aim; open(null); return id; },
    /** From the keyboard: show your cards to who has folded. Straight to the question. */
    offer() {
      const L = others().filter(showable), id = L.some((p) => p.id === aim) ? aim : L[0]?.id;
      if (id) { open(id); question(true); put(); }
    },
    /** True when the key belonged to the choice. */
    key(e) {
      if (!aim) return false;
      const L = asking ? others().filter(showable) : others(), i = L.findIndex((p) => p.id === aim), step = { ArrowLeft: 1, ArrowRight: -1 }[e.key];
      if (e.key === "Escape") open(null);
      else if (step) { const on = asking; open(L.at((i + step + L.length) % L.length).id); if (on) { question(true); put(); } }
      else if (asking) { if (e.key === "Enter") reveal(); else if (!pick[e.key - 1]) return false; }
      else if (e.key === "Enter" && !luckBox.hidden) luck.click();
      else if (e.key.toLowerCase() === "m" && !tools.hidden) tools.click();
      else if (pick[e.key - 1] && throwing()) pick[e.key - 1].click();
      else return false;
      return true;
    },
    destroy() { quiet(); removeEventListener("pointerdown", away, true); removeEventListener("resize", moved); box.remove(); layer.remove(); there.remove(); },
  };
}
