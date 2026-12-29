// Crayfish: the die that takes a card of the board out. table.js says when it is thrown and moves the cards. `k` is what it lends, see where it mounts this.
import { snd } from "./sound.js";

const PIPS = { 1: [[12, 12]], 2: [[7, 7], [17, 17]], 3: [[7, 7], [12, 12], [17, 17]], 4: [[7, 7], [17, 7], [7, 17], [17, 17]], 5: [[7, 7], [17, 7], [12, 12], [7, 17], [17, 17]], 6: [[7, 6], [7, 12], [7, 18], [17, 6], [17, 12], [17, 18]] };
/** One side of a die, flat. */
export const pips = (n) => `<svg class="pips6" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="4.5"/>${PIPS[n].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.4"/>`).join("")}</svg>`;
// How far the cube turns to show each side. Opposite sides add up to seven.
const TURN = { 1: [0, 0], 2: [0, -90], 3: [-90, 0], 4: [90, 0], 5: [0, 90], 6: [0, 180] };

/** The cards of a board that count in this hand. */
export const left = (h, board) => (h?.dice ? board.filter((_, i) => !h.dice.out.includes(i)) : board);
/** Are there dice that this page has not shown? `seen`: how many it has. */
export const toThrow = (h, seen) => (h?.dice ? h.dice.seals.length - seen : 0);
/** Is there anything left that a rabbit hunt could show? `all`: how many cards the whole board has. On Crayfish's river only dice are. */
export const huntable = (h, all) => h.board.length < all || toThrow(h, h.dice?.thrown.length) > 0;

/** Turns a card of the board face down, or back up when `n` is 0. It keeps the number of the die that did it. */
export function setOut(c, n) {
  if ((c.out || 0) === n) return;
  c.out = n;
  c.classList.toggle("out", !!n);
  c.querySelector(".pips6")?.remove();
  if (!n) return;
  c.classList.remove("up", "flat");
  c.insertAdjacentHTML("beforeend", pips(n));
}

export function mountDie(k) {
  let el = null, all = [];
  const clear = () => { el?.remove(); el = null; all.forEach((e) => e.remove()); all = []; };
  /** A die that comes from `dx`, `dy` away and stops at x, y with n on top. */
  function toss(x, y, n, dx, dy, hop) {
    const [rx, ry] = TURN[n], el = document.createElement("div");
    el.className = "die at";
    el.setAttribute("aria-hidden", "true");
    el.innerHTML = `<div>${[1, 2, 3, 4, 5, 6].map(pips).join("")}</div>`;
    k.stage.append(el);
    k.put(el, x, y, 7);
    const cube = el.firstChild, end = `rotateX(${rx}deg) rotateY(${ry}deg)`;
    cube.style.transform = end;
    if (k.calm || document.hidden) return el;
    // In two short hops, slower and slower.
    const at = (q, up) => `translate(${x + dx * q}px,${y + dy * q - up}px)`;
    el.animate([{ transform: `${at(1, hop)} rotate(150deg)`, opacity: 0, easing: "ease-in" }, { opacity: 1, offset: 0.08 }, { transform: `${at(0.6, 0)} rotate(80deg)`, offset: 0.3, easing: "ease-out" },
      { transform: `${at(0.36, hop / 3)} rotate(48deg)`, offset: 0.46, easing: "ease-in" }, { transform: `${at(0.17, 0)} rotate(26deg)`, offset: 0.62, easing: "ease-out" }, { transform: `${at(0, 0)} rotate(7deg)` }], { duration: THROW });
    cube.animate([{ transform: `rotateX(${rx + 540}deg) rotateY(${ry - 720}deg)` }, { transform: end }], { duration: THROW, easing: "cubic-bezier(.25,.5,.35,1)" });
    return el;
  }
  function roll(n) {
    clear();
    if (!k.rushing()) el = toss(...k.spot(), n, k.geo().big ? 190 : 120, 0, 46);
  }
  const THROW = 850;
  /** Dice bomb: everybody's die at once, each from the seat of its owner to the place of their bet. `L`: [[x, y], [x, y] of the seat, n]. */
  const together = (L) => [
    [() => { clear(); if (!k.rushing()) all = L().map(([[x, y], [sx, sy], n]) => toss(x, y, n, sx - x, sy - y, 24)); }, THROW],
    [() => { if (!k.rushing()) snd.knock(0.5, 0.8); }, 650],
  ];
  /** The steps of one throw. `cards()`: those it takes out, none if there is nothing to take. DIE in poker/table.py has the same time. */
  const steps = (n, cards, again) => [
    [() => roll(n), THROW],
    [() => { if (!k.rushing()) snd.knock(0.5, 0.6); }, 400],
    [() => {
      const L = cards();
      k.live(L.length ? `Die: ${n}. Card ${n} is out` : `Die: ${n}. ${again ? `Card ${n} is out already` : "No card is out"}`);
      if (!L.length && !k.rushing()) k.note(again ? `${n} again: nothing changes` : "6: every card stays", 1900);
      if (!L.length && k.geo().big) clear(); // the words stand there
      if (el && L.length) { const [x, y, , s = 1] = L[0].at; k.mv(el, x, y, { s: 0.8 * s, ms: 330 }); }
    }, 200],
    [() => { const L = cards(); L.forEach((c) => setOut(c, n)); if (L.length && !k.rushing()) snd.flip(0.5); if (L.length) clear(); }, 350],
    [() => { clear(); k.after(); }, 200],
  ];
  return { steps, together, clear };
}
