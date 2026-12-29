// Moving tables. Loaded only by somebody who turned them on: with the switch off this file is not asked for, and the drawing in fun.js is all there is.
// Everything stirs once with each deal, at the edge, and rests again where the still table has it.
import { C, L, O, P, at, corners, koi, lies, long, paw, pic, round, ufo } from "./fun.js";
import { restOf } from "./looks.js";

const slider = O(-1, 4, 20, 6, '#0b2438', 'opacity=".3"') + P('M-19-3Q-26-7-25-1zM-19 3Q-26 7-25 1z', '#f0a02c') + P('M-3-8Q-14-17-18-14Q-13-9-9-6zM-3 8Q-14 17-18 14Q-13 9-9 6z', '#141a24') + O(-2, 0, 19, 9, '#1d2430') + C(15, 0, 7.500, '#1d2430') + P('M20-2.500L27 0L20 2.500z', '#f0a02c') + C(17, -4, 1.700, '#fff') + C(17, 4, 1.700, '#fff');
const eyes = O(7, -10.500, 5.500, 3.400, '#ffd23f') + O(7, 10.500, 5.500, 3.400, '#ffd23f') + O(8, -10.500, 1.300, 3.200, '#111') + O(8, 10.500, 1.300, 3.200, '#111');
const css = (x, y, a) => `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) rotate(${a.toFixed(1)}deg)`;

/** Once round the table and back to where it lay. */
function lap(w, h, e) {
  const n = 72, frames = []; let last = null;
  for (let j = 0; j <= n; j++) { let [x, y, a] = round(w, h, e.i, e.from + j / n); if (last != null) while (a < last - 180) a += 360; last = a; frames.push({transform: css(x, y, a)}); }
  return {...e, frames, ms: long(w, h, e.i) / e.speed * 1000};
}
// what the tables have besides laps of what lies there: from things at rest to things that move
const MOVES = {
  pond: (w, h) => [lap(w, h, lies(w, h, 14, .5, pic(42, koi('#f2a33a') + O(-2, 0, 5, 3, '#1c2a2a')), 38, 62))],
  ice: (w, h) => [lap(w, h, lies(w, h, 14, .5, pic(28, slider), 38, 130))],
  dragon: (w, h, [head]) => [head, {...head, svg: pic(38, eyes), ms: 5200, frames: [0, 0, 1, 1, 0, 1, 1, 0, 0].map(opacity => ({opacity, transform: css(head.x, head.y, head.a)}))}],
  cats: (w, h) => { const [x, y, a] = round(w, h, 0, w < h ? .25 : .31), r = (a + 90) / 57.300; return [{svg: pic(30, at(0, -14, 1, paw('#f4efe6'))), size: 60 * corners(w, h).tl[2], under: true, ms: 6000, frames: [2, 2, 15, 11, 16, 11, 16, 2, 2].map(d => ({transform: css(x + Math.cos(r) * d, y + Math.sin(r) * d, a)}))}]; },
  crop: (w, h) => { const frames = []; for (let j = 0; j <= 48; j++) { const [x, y] = round(w, h, 15, .385 + (j < 25 ? j : 48 - j) / 24 * .23); frames.push({transform: css(x, y, j && j < 48 ? 8 * Math.sin(j) : 0)}); } return [{svg: pic(25, ufo), size: 40, ms: 11000, frames}]; },
};
/** Puts what lives on this table into the felt, in place of the still drawing of it. Returns how to stir it. */
export function lay(felt, id, w, h) {
  // under: it comes out from under the rail
  const layer = document.createElement('div'), all = [], still = restOf(w, h, id); layer.className = 'life'; layer.setAttribute('aria-hidden', 'true');
  for (const {svg, size, x, y, a, under, frames, ms} of MOVES[id]?.(w, h, still) || still.map(e => lap(w, h, e))) {
    const e = document.createElement('div'); e.innerHTML = svg; e.style.cssText = `width:${size}px;height:${size}px;margin:${-size / 2}px`; Object.assign(e.style, frames ? frames[0] : {transform: css(x, y, a)});
    (under ? felt.querySelector('.cloth') : layer).append(e); if (frames) all.push({e, frames, ms});
  }
  felt.querySelector('.cloth').after(layer);
  return () => { if (!document.hidden) for (const x of all) if (x.run?.playState != 'running') x.run = x.e.animate(x.frames, x.ms); };
}
