// The two dice of the craps page. They are thrown from the shooter's edge, hit the far wall and lie where they stop. This file does not know what they decide.
import { pips } from "./die.js";

const TURN = { 1: [0, 0], 2: [0, -90], 3: [-90, 0], 4: [90, 0], 5: [0, 90], 6: [0, 180] }; // the same as in die.js
export const THROW = 900; // from the hand to the last movement

/** A number from 0 to 1 that is the same on every page: `key` is the throw, so all see the dice lie the same way. */
function chance(key, i) {
  let h = 2166136261 ^ i;
  for (const c of key) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  h = Math.imul(h ^ (h >>> 15), 2246822519);
  return ((h ^ (h >>> 13)) >>> 0) / 4294967296;
}

export function mountDice(stage) {
  let all = [];
  const clear = () => { all.forEach((e) => e.remove()); all = []; };
  /** Puts them down. With `move` they are thrown first. `.size` in craps.css is as wide as a die and has the height they lie at as its top. */
  function lay(dice, key, move) {
    clear();
    const w = stage.clientWidth, h = stage.clientHeight, look = getComputedStyle(stage.querySelector(".size")), d = parseFloat(look.width), mid = parseFloat(look.top);
    all = dice.map((n, i) => {
      const side = i ? 1 : -1, r = (k) => chance(key, i * 7 + k), [rx, ry] = TURN[n], box = document.createElement("div");
      const x = w / 2 + side * d * (0.72 + 0.2 * r(1)), y = mid + d * 0.08 * (r(2) - 0.5), turn = Math.round((r(3) - 0.5) * 40);
      box.className = "die at";
      box.setAttribute("aria-hidden", "true");
      box.innerHTML = `<div>${[1, 2, 3, 4, 5, 6].map(pips).join("")}</div>`;
      box.style.transform = `translate(${x}px,${y}px) rotate(${turn}deg)`;
      stage.append(box);
      const cube = box.firstChild, end = `rotateX(${rx}deg) rotateY(${ry}deg)`;
      cube.style.transform = end;
      if (move) {
        const at = (px, py, a, s) => `translate(${px}px,${py}px) rotate(${a}deg) scale(${s})`, sx = w / 2 + side * d * 0.5 + w * 0.16, wall = d * 0.4;
        const hx = x + (sx - x) * 0.3 + side * d * (0.3 + r(4) * 0.5), late = i * 0.03;
        box.animate([
          { transform: at(sx, h + d * 4.2, turn + side * 260, 1.35), opacity: 0 },
          { opacity: 1, offset: 0.06 },
          { transform: at(hx, wall, turn + side * 110, 1.12), offset: 0.4 + late, easing: "cubic-bezier(.2,.6,.45,1)" }, // the wall
          { transform: at((hx + x) / 2, y - d * 0.05, turn + side * 40, 1.1), offset: 0.62 + late, easing: "ease-in-out" },
          { transform: at(x + (x - hx) * 0.1, y + d * 0.09, turn - side * 5, 1), offset: 0.85, easing: "ease-out" },
          { transform: at(x, y, turn, 1) }], { duration: THROW });
        cube.animate([{ transform: `rotateX(${rx + 720}deg) rotateY(${ry - 540 * side}deg)` }, { transform: `rotateX(${rx + 300}deg) rotateY(${ry - 200 * side}deg)`, offset: 0.42, easing: "cubic-bezier(.25,.55,.35,1)" }, { transform: end, offset: 0.88 }, { transform: end }], { duration: THROW });
      }
      return box;
    });
  }
  return { lay, clear, get lie() { return all.length > 0; } };
}
