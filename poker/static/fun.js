// The fun looks: tables, rails, backs, chips and one badly drawn deck. All drawn here, by us.
// What has a face or moves stays at the edge and in the four corners between the seats, where no card, bet or word lies.
const f = n => +n.toFixed(1), dice = q => () => (q = q * 16807 % 2147483647) / 2147483647;
export const P = (d, c, a = '') => `<path d="${d}" fill="${c}" ${a}/>`, L = (d, c, t, a = '') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${t}" stroke-linecap="round" stroke-linejoin="round" ${a}/>`;
export const C = (x, y, r, c, a = '') => `<circle cx="${f(x)}" cy="${f(y)}" r="${f(r)}" fill="${c}" ${a}/>`, O = (x, y, rx, ry, c, a = '') => `<ellipse cx="${f(x)}" cy="${f(y)}" rx="${f(rx)}" ry="${f(ry)}" fill="${c}" ${a}/>`;
export const at = (x, y, z, g, turn = 0) => `<g transform="translate(${f(x)} ${f(y)})${turn ? ` rotate(${f(turn)})` : ''} scale(${+z.toFixed(3)})">${g}</g>`;
const ring = (w, h, i, c, t, a = '') => `<rect x="${f(i)}" y="${f(i)}" width="${f(w - 2 * i)}" height="${f(h - 2 * i)}" rx="${f(Math.min(w, h) / 2 - i)}" fill="none" stroke="${c}" stroke-width="${f(t)}" ${a}/>`;
const plain = (w, h, i, c, o = 1) => `<rect x="${f(i)}" y="${f(i)}" width="${f(w - 2 * i)}" height="${f(h - 2 * i)}" rx="${f(Math.min(w, h) / 2 - i)}" fill="${c}" fill-opacity="${o}"/>`;
let uid = 0;
const tile = (w, h, tw, th, g, o = 1) => { const k = 'fn' + (++uid); return `<defs><pattern id="${k}" width="${tw}" height="${th}" patternUnits="userSpaceOnUse" x="${f(w / 2)}" y="${f(h / 2)}">${g}</pattern></defs><rect width="${f(w)}" height="${f(h)}" fill="url(#${k})" opacity="${o}"/>`; };

/* ---------- places ---------- */
/** The free corners of a felt: [x, y, size], size being half of what fits. A phone has them between the plates, a wide table left and right of your cards. */
export const corners = (w, h, s) => {
  const [bx, by, b, tx, ty, t] = s ? [.2 * w, .76 * h, .17 * h, .2 * w, .24 * h, .15 * h] : w < h ? [.235 * w, h - .265 * w, .09 * w, .235 * w, .215 * w, .08 * w] : [.24 * w, .83 * h, .115 * h, .083 * w, .27 * h, .08 * h];
  return {bl: [bx, by, b / 24], br: [w - bx, by, b / 24], tl: [tx, ty, t / 24], tr: [w - tx, ty, t / 24]}; // every drawing for a corner is about 48 wide, with its middle at 0 0
};
/** A point on the oval i inside of the edge, k of the way round from the bottom middle, clockwise: [x, y, direction in degrees]. */
export function round(w, h, i, k) {
  const r = Math.min(w, h) / 2 - i, W = w - 2 * i - 2 * r, H = h - 2 * i - 2 * r, q = Math.PI * r / 2, all = 2 * W + 2 * H + 4 * q;
  let d = ((k % 1) + 1) % 1 * all; const x0 = i + r, x1 = w - i - r, y0 = i + r, y1 = h - i - r;
  const arc = (cx, cy, from) => { const a = from + d / r; return [cx + r * Math.cos(a), cy + r * Math.sin(a), a * 180 / Math.PI + 90]; }, R = Math.PI / 2;
  for (const [len, go] of [[W / 2, () => [w / 2 - d, h - i, 180]], [q, () => arc(x0, y1, R)], [H, () => [i, y1 - d, 270]], [q, () => arc(x0, y0, 2 * R)], [W, () => [x0 + d, i, 0]], [q, () => arc(x1, y0, 3 * R)], [H, () => [w - i, y0 + d, 90]], [q, () => arc(x1, y1, 0)], [W / 2 + 1, () => [x1 - d, h - i, 180]]]) { if (d <= len) return go(); d -= len; }
  return [w / 2, h - i, 180];
}
export const long = (w, h, i) => { const r = Math.min(w, h) / 2 - i; return 2 * (w + h - 4 * i - 4 * r) + 2 * Math.PI * r; };
/** Something that lies at the edge, i inside of it, k of the way round, back behind that. speed: it can go round (moves.js). svg looks to the right. */
export const lies = (w, h, i, k, svg, size, speed, back = 0) => { const from = k - back / long(w, h, i), [x, y, a] = round(w, h, i, from); return {svg, size, x, y, a, i, from, speed}; };
export const pic = (r, g, ry = r) => `<svg viewBox="${-r} ${-ry} ${2 * r} ${2 * ry}">${g}</svg>`;

/* ---------- a hand that cannot draw ---------- */
export const SUIT = {
  s: 'M12 1.500C10 6 2 9 2.500 15C3 20 9 20 11 17C11 20 9 21 7.500 23L17 22.300C14 21 13 19 13 17C16 21 22 18 21.500 14C20 9 14 7 12 1.500z',
  h: 'M12 22.500C7 17 1 13 1.500 7C3 1.500 10 2 12 7C13 1 21 0.500 22.500 6C23 12 16 17 12 22.500z',
  d: 'M13.500 .5L21.500 11L11 23.500L3 13z',
  c: 'M12 1.500C6 1 6 7 9 9C4 6.500 1 12 2.500 15.500C5 19 10 18 11 15C11 19 10 21 7.500 22.300L16.500 23C14 21 13 19 13 15C15 19 21 18 22 14C22 9 18 7.500 15 9C18 6 16.500 2 12 1.500z',
};
// ranks in 42 by 61, one line each
export const RANK = {
  A: 'M4 58L20 3L38 57M10 39L33 36', K: 'M7 3L9 58M37 4L10 34L38 58', Q: 'M22 4C4 4 2 22 4 36C6 56 30 60 36 42C41 22 36 4 22 4M23 41L41 60', J: 'M11 6L39 3M28 4C29 22 30 40 27 48C22 61 7 59 4 44',
  10: 'M2 13L9 4L10 58M31 5C18 6 17 26 18 38C19 57 38 62 41 38C43 20 41 4 31 5', 9: 'M35 18C32 3 8 2 6 18C5 35 31 35 35 17C36 32 33 46 26 59', 8: 'M21 29C4 24 6 4 21 3C38 3 37 23 21 29C2 35 1 57 20 58C41 58 40 35 21 29',
  7: 'M4 7L37 4C28 22 19 40 16 59M11 32L32 30', 6: 'M32 3C14 12 5 28 6 42C7 61 35 62 36 43C36 27 12 27 6 42', 5: 'M35 5L11 6L8 28C22 20 38 27 37 41C35 61 10 62 4 49', 4: 'M25 3L4 40L39 38M27 21L28 59',
  3: 'M6 10C14 -1 35 2 32 16C31 25 22 28 14 28C28 26 38 32 36 43C34 60 10 62 4 49', 2: 'M6 16C8 -1 35 0 34 17C33 30 14 44 4 57C15 53 28 56 39 57',
};
const LETTER = {t: 'M9 4L10 28M2 12L17 11', a: 'M16 14C4 10 1 28 9 29C15 29 16 20 16 13C16 20 16 26 19 29', b: 'M4 2L5 28C19 33 20 11 5 17', l: 'M6 2L7 29', e: 'M3 21L16 19C16 10 3 11 3 21C3 31 13 31 17 26', g: 'M16 14C4 9 0 27 9 27C15 27 17 20 16 14C18 28 17 40 5 36', c: 'M16 14C6 9 1 18 3 24C5 31 14 30 17 26', r: 'M4 13L5 29M5 19C8 13 13 12 16 14', d: 'M16 2L17 29M16 16C4 10 0 27 8 29C14 30 17 22 16 16', p: 'M4 13L5 38M5 16C19 8 20 29 5 28', o: 'M10 13C1 14 1 29 10 29C19 28 18 12 10 13', k: 'M4 2L5 29M16 13L5 21L17 29', h: 'M4 2L5 29M5 19C10 11 17 14 16 29', i: 'M8 14L9 29M8 6L8.300 6.500', s: 'M15 14C4 10 2 19 9 21C18 23 14 32 3 28', B: 'M4 3L5 29M4 4C17 0 18 14 5 15C21 13 21 31 5 29', A: 'M2 29L10 2L19 29M5 20L16 19', C: 'M18 7C8-2 1 10 2 18C3 32 15 32 19 24', K: 'M4 2L5 29M18 3L5 16L19 29', ' ': ''};
/** Written by hand, its middle at x y, z high. */
const write = (text, x, y, z, c, t, turn = 0) => at(x, y, z / 30, [...text].map((q, i) => LETTER[q] ? `<g transform="translate(${i * 21 - text.length * 10.5} ${-15 + (i * 7 % 5) - 2}) rotate(${(i * 5 % 7) - 3})">${L(LETTER[q], c, t * 30 / z)}</g>` : '').join(''), turn);

/* ---------- who lives here: about 48 wide, middle at 0 0 ---------- */
export const koi = c => P('M-6-7Q-2-20 9-17Q4-10 5-6zM-6 7Q-2 20 9 17Q4 10 5 6z', '#fff', 'opacity=".6"') + P('M27 0C18-11-4-11-22 0C-4 11 18 11 27 0z', '#fbf4e6') + P('M-20 0Q-31-11-40-9Q-35-2-36 3Q-37 9-31 11Q-28 4-20 0z', '#fff', 'opacity=".85"') + P('M22-5C15-10 9-9 6-5C9 0 16 1 20 5C25 3 26-1 22-5zM-1-8C-7-7-12-4-14-2C-10 4-3 5 2 3C4-2 3-6-1-8z', c) + C(20, -4.5, 1.3, '#16211f') + C(20, 4.500, 1.3, '#16211f');
const pad = (r, c) => C(3, 4, r, '#04262b', 'opacity=".4"') + P(`M0 0L${f(r * .96)} ${f(-r * .26)}A${r} ${r} 0 1 0 ${f(r * .96)} ${f(r * .26)}z`, c) + L(`M0 0L${f(-r * .8)} 0M0 0L${f(-r * .5)} ${f(-r * .65)}M0 0L${f(-r * .5)} ${f(r * .65)}M0 0L${f(r * .25)} ${f(-r * .8)}M0 0L${f(r * .25)} ${f(r * .8)}`, '#0c3b30', 1.2, 'stroke-opacity=".5"');
const lotus = [0, 60, 120, 180, 240, 300].map(a => `<path d="M0 0C-7-5-6-14 0-19C6-14 7-5 0 0z" fill="#f19ab8" stroke="#d76a92" stroke-width=".8" transform="rotate(${a})"/>`).join('') + [30, 90, 150, 210, 270, 330].map(a => `<path d="M0 0C-5-4-4-9 0-13C4-9 5-4 0 0z" fill="#fbd0de" transform="rotate(${a})"/>`).join('') + C(0, 0, 3.6, '#f4c64e');
const frog = O(-13, 9, 8, 5, '#4f9a3c') + O(13, 9, 8, 5, '#4f9a3c') + O(0, 4, 14, 11, '#6bbf4b') + O(0, 8, 9, 6.500, '#c6e59b') + O(0, -5, 13, 9, '#6bbf4b') + C(-8, -12, 5.5, '#6bbf4b') + C(8, -12, 5.5, '#6bbf4b') + C(-8, -12.5, 3.6, '#fff') + C(8, -12.5, 3.6, '#fff') + C(-7.200, -12, 1.900, '#111') + C(8.800, -12, 1.900, '#111') + L('M-8-3.500Q0 2 8-3.500', '#2c5e22', 1.6) + O(-7, 14, 4.500, 2.500, '#6bbf4b') + O(7, 14, 4.500, 2.500, '#6bbf4b');
const tree = (r, c) => C(r * .16, r * .22, r, '#000', 'opacity=".25"') + [0, 72, 144, 216, 288].map(a => C(r * .45 * Math.cos(a / 57.3), r * .45 * Math.sin(a / 57.3), r * .55, c)).join('') + C(-r * .2, -r * .25, r * .4, '#fff', 'opacity=".16"');
const house = (c, d) => `<rect x="-11" y="-7" width="24" height="17" fill="#000" opacity=".25"/><rect x="-13" y="-9" width="24" height="9" fill="${c}"/><rect x="-13" y="0" width="24" height="8" fill="${d}"/><rect x="4" y="-7" width="4" height="4" fill="#e9dfce"/>`;
const penguin = (scarf, look = 0) => O(0, 17, 11, 3, '#0b2438', 'opacity=".35"') + O(-5, 16, 4.500, 2.200, '#f0a02c') + O(5, 16, 4.500, 2.200, '#f0a02c') + P('M-11 2Q-17 8-14 13Q-10 11-9 5zM11 2Q17 8 14 13Q10 11 9 5z', '#1d2430') + P('M0-17C10-17 12-6 12 3C12 13 7 16 0 16S-12 13-12 3C-12-6-10-17 0-17z', '#1d2430') + O(0, 5, 8, 10, '#f6f8fa') + O(-3.500, -7, 4, 4.600, '#f6f8fa') + O(3.500, -7, 4, 4.600, '#f6f8fa') + C(-3 + look, -8, 1.500, '#111') + C(3 + look, -8, 1.500, '#111') + P(`M${-2.500 + look}-5.500H${2.500 + look}L${look}-2z`, '#f0a02c') + (scarf ? L('M-10-1Q0 4 10-1', scarf, 4) + L('M7 1L9 9', scarf, 4) : '');
const cow = O(1, 11, 17, 4, '#000', 'opacity=".25"') + L('M-9 5V12M-5 6V12M6 6V12M10 5V12', '#2a2320', 3) + L('M-14-3Q-19 0-17 7', '#f4efe6', 1.600) + `<rect x="-14" y="-7" width="28" height="14" rx="6" fill="#f4efe6"/>` + P('M-9-7Q-3-8-4-2Q-9 2-11-2zM3 7Q0 0 6-1Q11 1 9 7z', '#2a2320') + `<rect x="10" y="-13" width="12" height="11" rx="4.500" fill="#f4efe6"/>` + P('M10-12L6-14L10-9zM22-12L26-14L22-9z', '#2a2320') + O(16, -4.500, 5, 3, '#eeb0a8') + C(13.500, -9, 1.300, '#111') + C(18.500, -9, 1.300, '#111');
export const ufo = P('M-11-3C-11-17 11-17 11-3z', '#bfeaf2', 'opacity=".9"') + C(-1, -8, 4.200, '#7bd05b') + C(-2.800, -8.500, 1.300, '#111') + C(1.200, -8.500, 1.300, '#111') + O(0, 0, 24, 7.500, '#8d97a8') + O(0, -1.500, 24, 6, '#c3cbd8') + [-16, -8, 0, 8, 16].map((x, i) => C(x, .8 - Math.abs(x) * .06, 1.900, i % 2 ? '#ffd447' : '#ff5d6c')).join('');
const donutCat = (c, d) => O(2, 4, 23, 17, '#000', 'opacity=".25"') + O(0, 0, 23, 17, c) + L('M-16-6Q-12-3-13 2M-8-12Q-4-8-6-4M6-14Q8-9 5-6', d, 2.600) + L('M20 4Q14 17-4 14', d, 7) + L('M20 4Q14 17-4 14', c, 5.500) + O(-3, 5, 11, 9, c) + P('M-12-1L-12-9L-5-4zM6-1L7-9L0-4z', c) + P('M-10.500-3L-10.500-6.500L-7-4zM4.500-3L5-6.500L2-4z', '#f3a7a0') + L('M-9 4Q-7 6.500-5 4M-1 4Q1 6.500 3 4', '#2b1c14', 1.500) + P('M-4.200 7H-1.800L-3 8.600z', '#d96a6a') + L('M-13 7L-18 6M-13 9L-18 10M7 7L12 6M7 9L12 10', '#fff', .8, 'opacity=".7"');
const loafCat = (c, d) => O(0, 15, 21, 4, '#000', 'opacity=".25"') + P('M-20 14C-22 0-12-4 0-4S22 0 20 14Q0 18-20 14z', c) + L('M-12 0L-13 5M12 0L13 5M-7-1L-7 3M7-1L7 3', d, 2) + O(0, -5, 12.500, 10, c) + P('M-12-6L-12-19L-3-13zM12-6L12-19L3-13z', c) + P('M-10-10L-10-15L-6-12.500zM10-10L10-15L6-12.500z', '#f3a7a0') + O(-5, -6, 3.200, 3.400, '#f6e27a') + O(5, -6, 3.200, 3.400, '#f6e27a') + O(-5, -6, 1, 3, '#111') + O(5, -6, 1, 3, '#111') + P('M-1.500-2H1.500L0-.300z', '#e07a7a') + L('M0 0Q-2 2-4 1M0 0Q2 2 4 1', '#2b1c14', 1);
export const paw = (c) => P('M-7-30L-8 2C-10 12 10 12 8 2L7-30z', c) + O(0, 6, 9, 7, c) + L('M-3 8V12M3 8V12', '#0004', 1.500);
const yarn = C(2, 3, 14, '#000', 'opacity=".25"') + C(0, 0, 14, '#d8567a') + L('M-13-4Q0-12 12-7M-14 2Q0-6 14 0M-12 7Q0 0 13 6M-6 12Q-10 0-4-13M2 14Q-4 0 4-13', '#f0a0b6', 1.500);
const egg = O(1.500, 2.500, 21, 16, '#000', 'opacity=".3"') + O(0, 0, 21, 16, '#a8683a') + O(0, 0, 19.500, 14.500, '#fbf3e2') + C(1, 0, 9, '#f08a1d') + C(1, 0, 6.200, '#d9640f') + O(-2, -3, 2.500, 1.600, '#ffd28a');
const swirl = (r, c = '#ef5f86', a0 = 0) => { let d = ''; for (const o of [0, Math.PI]) for (let i = 0; i <= 26; i++) { const q = i / 26, a = a0 + o + q * 1.350 * Math.PI * 2; d += (i ? 'L' : 'M') + f(r * .72 * q * Math.cos(a)) + ' ' + f(r * .72 * q * Math.sin(a)); } return d; };
const scallop = (r, n = 12) => { let d = ''; for (let i = 0; i <= n; i++) { const a = i * 2 * Math.PI / n, b = (i - .5) * 2 * Math.PI / n; d += i ? `Q${f(r * 1.13 * Math.cos(b))} ${f(r * 1.13 * Math.sin(b))} ${f(r * .93 * Math.cos(a))} ${f(r * .93 * Math.sin(a))}` : `M${f(r * .93)} 0`; } return d + 'z'; };
const naruto = (r, c = '#ef5f86') => P(scallop(r), '#fdf6ef') + L(swirl(r), c, f(r * .17));
const melon = P('M-22-8A22 22 0 0 0 22-8z', '#2f7a3b') + P('M-19.500-8A19.500 19.500 0 0 0 19.500-8z', '#e8f3d0') + P('M-17.500-8A17.500 17.500 0 0 0 17.500-8z', '#ee4b55') + [[-9, -3], [0, -2], [9, -3], [-4.500, 3], [4.500, 3]].map(([x, y]) => O(x, y, 1.200, 2, '#2a1513')).join('');
const sandwich = P('M-20 9L0-15L20 9z', '#000', 'opacity=".25" transform="translate(2 3)"') + P('M-20 11L0-13L20 11z', '#c98a4b') + L('M-18 7Q-14 11-10 7T-2 7T6 7T14 7L18 7', '#7cc24f', 3.600) + L('M-16 4H16', '#e8584a', 2.600) + P('M-15 2L0-16L15 2z', '#f3d9a6') + L('M-15 2L0-16L15 2z', '#c98a4b', 2);
const berry = P('M0 14C-13 6-13-8-4-8Q0-9 4-8C13-8 13 6 0 14z', '#ea3f4d') + [[-5, -2], [1, -3], [6, 0], [-2, 3], [3, 5], [-1, 9]].map(([x, y]) => O(x, y, .900, 1.500, '#ffd98a')).join('') + P('M0-7L-8-10L-4-5zM0-7L8-10L4-5zM0-7L-3-14L3-14z', '#59a845');
const pie = C(1.500, 2.500, 19, '#000', 'opacity=".25"') + C(0, 0, 19, '#c9cdd3') + C(0, 0, 17, '#c98441') + C(0, 0, 13, '#a3243b') + L('M-12-5H12M-13 1H13M-11 7H11M-6-12V12M0-13V13M6-12V12', '#e0a35c', 2.600);
const ant = (load = '') => L('M-3-1L-6-6M0-1L0-7M3-1L6-6M-3 1L-6 6M0 1L0 7M3 1L6 6', '#1a0d0a', 1) + O(-6, 0, 4, 2.800, '#1a0d0a') + O(0, 0, 2.600, 2, '#1a0d0a') + C(5, 0, 2.600, '#1a0d0a') + L('M6-1L10-4M6 1L10 4', '#1a0d0a', .800) + load;
const coin = (x, y, r = 5) => O(x, y + 1.200, r, r * .62, '#8a5f12') + O(x, y, r, r * .62, '#f0c14a') + O(x, y, r * .62, r * .36, '#d49b27');
const hoard = q => { const R = dice(q); let g = O(0, 9, 25, 9, '#000', 'opacity=".3"') + P('M-24 10Q-14-4-2-9Q12-6 24 10Q0 18-24 10z', '#b98320'); const all = []; for (let i = 0; i < 26; i++) { const x = (R() - .5) * 44, top = -9 + Math.abs(x) * .75, y = top + R() * (13 - top); all.push([x, y]); } return g + all.sort((a, b) => a[1] - b[1]).map(([x, y]) => coin(x, y, 4.600)).join(''); };
const gem = (x, y, c, z = 1) => at(x, y, z, P('M-6-3L-3-7H3L6-3L0 6z', c) + P('M-6-3H6L3-7H-3z', '#fff', 'opacity=".35"'));
const crown = P('M-11 6L-13-8L-5-1L0-11L5-1L13-8L11 6z', '#f0c14a') + `<rect x="-11" y="4" width="22" height="4" fill="#c98f21"/>` + C(-13, -8, 1.800, '#e2465a') + C(0, -11, 1.800, '#4aa3e0') + C(13, -8, 1.800, '#e2465a');
const dragonHead = P('M-34-8C-22-9-16-13-6-15C6-17 14-10 24-8C33-7 35-3 35 0S33 7 24 8C14 10 6 17-6 15C-16 13-22 9-34 8z', '#2c7a5a') + P('M-6-13C-14-20-24-21-31-18C-24-15-18-11-14-8zM-6 13C-14 20-24 21-31 18C-24 15-18 11-14 8z', '#e9dcb4') + P('M4-9C12-9 20-5 30-5M4 9C12 9 20 5 30 5', 'none', 'stroke="#1b5840" stroke-width="1.500"') + [-26, -18, -10, -2].map(x => P(`M${x} -4L${x + 7} 0L${x} 4z`, '#f0a23c')).join('') + C(29, -3, 1.300, '#0f2e22') + C(29, 3, 1.300, '#0f2e22');
const lids = L('M2-10.500Q7-13.500 12-9.500M2 10.500Q7 13.500 12 9.500', '#0f2e22', 2);
const loco = `<rect x="-17" y="-7.500" width="34" height="15" rx="3" fill="#8e1c26"/><rect x="-6" y="-6" width="23" height="12" rx="6" fill="#d8323f"/><rect x="-18" y="-8.500" width="12" height="17" rx="1.500" fill="#23262c"/><rect x="-16.500" y="-7" width="9" height="14" rx="1" fill="#3a3f48"/>` + C(9, 0, 3.800, '#15171a') + C(9, 0, 2, '#555c68') + C(0, 0, 2.500, '#f0c14a') + `<rect x="16" y="-5" width="3" height="10" rx="1" fill="#f0c14a"/>`;
const wagon = (c, d, load) => `<rect x="-14" y="-7" width="28" height="14" rx="2" fill="${c}"/><rect x="-12" y="-5" width="24" height="10" rx="1" fill="${d}"/>` + load + L('M14 0H19', '#15171a', 2);
const real = {s: 'M12 2C9 7 3 10 3 15a4.600 4.600 0 0 0 8 3c0 2-1 3.400-2.400 4h6.800C14 21.400 13 20 13 18a4.600 4.600 0 0 0 8-3c0-5-6-8-9-13z', h: 'M12 21.500C5 16 2 12.500 2 8.500A5.300 5.300 0 0 1 12 6a5.300 5.300 0 0 1 10 2.500c0 4-3 7.500-10 13z', d: 'M12 1.500L20.500 12 12 22.500 3.500 12z', c: 'M12 2a4.700 4.700 0 0 0-4.100 7A4.700 4.700 0 1 0 11 16.600c-.1 2.400-.9 4.400-2.400 5.400h6.800c-1.500-1-2.300-3-2.400-5.400A4.700 4.700 0 1 0 16.100 9 4.700 4.700 0 0 0 12 2z'};
const mark = (k, x, y, z, c, a = '') => `<path d="${real[k]}" fill="${c}" ${a} transform="translate(${f(x)} ${f(y)}) scale(${f(z / 2.4) / 10}) translate(-12 -12)"/>`;

/* ---------- tables ---------- */
const line = (w, h, close) => Math.min(w, h) * (close ? .045 : .1); // close: words stand near the edge, beside a square of cards
export const CLOTHS = [
  {id: 'doodle', name: 'Masterpiece', own: ['#2f6a40', '#35764a', '#2c633c'], svg(w, h, s, close) {
    const q = corners(w, h, s), R = dice(9); let hatch = '';
    for (let x = -h; x < w; x += s ? 13 : 8) hatch += `M${f(x + R() * 5)} ${f(h + 4)}L${f(x + h * .8 + R() * 14)} ${f(-4)}`;
    const T = s ? 4 : 2.600, ink = '#101b14';
    const sun = C(0, 0, 13, '#ffd21f') + L('M0-17L1-25M13-12L19-19M17 1L26 0M12 13L18 20M-1 17L-2 25M-13 12L-20 17M-17-1L-25-3M-12-12L-17-20', '#ffd21f', 3) + L('M-5-3L-4.800-1M4-4L4.200-2M-6 4Q0 10 6 3', '#7a4b00', 2);
    const man = L('M0-7L1 9L-7 22M1 9L10 21M-13 3L0-1L14-9', '#fff', 2.600) + C(0, -14, 7.500, '#2c633c', 'stroke="#fff" stroke-width="2.600"') + L('M-3-15L-3-14M3-16L3-15M-3-11Q1-12 4-10', '#fff', 1.800) + L('M13-19L14-9L22-8', '#fff', 2.200);
    const dog = P('M-20-4L10-6L12-15L20-17L25-10L15-5L14 6L-19 7z', '#a5683a', `stroke="${ink}" stroke-width="2"`) + L('M-17 7L-18 17M-10 7L-10 16M-2 6L-2 17M4 6L5 18M11 6L12 16M-20-3L-27-12', ink, 2.400) + C(18, -12, 1.500, ink);
    return `<g opacity=".3">${L(hatch, '#8fd0a0', s ? 5 : 3)}</g>` + plain(w, h, line(w, h, close) * 1.1, '#2c633c', .78) + L(wobble(w, h, line(w, h, close), 17), '#f3f1e4', T, 'stroke-opacity=".6"')
      + at(...q.tl, sun) + at(...q.bl, man) + at(...q.br, dog) + (s ? '' : write('dog', q.br[0] + (w < h ? 4 : -34) * q.br[2], q.br[1] - (w < h ? 27 : 14) * q.br[2], 12 * q.br[2], '#fff', 1.500, -6)) + at(...q.tr, P('M-14-2L0-17L15-3z', '#d4483b', `stroke="${ink}" stroke-width="2"`) + P('M-11-2L12-3L11 16L-10 17z', '#f3e2b3', `stroke="${ink}" stroke-width="2"`) + P('M-3 17L-3 6L4 5L4 16z', '#7a4a2a') + L('M7-14L8-22Q14-26 10-31', '#ddd', 2));
  }},
  {id: 'box', name: 'Budget cuts', own: ['#6f4d30', '#775436', '#674529'], svg(w, h, s) {
    const q = corners(w, h, s), t = s ? 2.600 : 1.300, k = '#2d1c0f';
    const tape = (x, y, a, l, b) => `<g transform="translate(${f(x)} ${f(y)}) rotate(${a})"><path d="M${-l} ${-b}L${l} ${-b}l-2 ${b * .5}l2 ${b * .5}l-2 ${b * .5}l2 ${b * .5}L${-l} ${b}l2 ${-b * .5}l-2 ${-b * .5}l2 ${-b * .5}z" fill="#c9a873" fill-opacity=".55"/></g>`;
    const up = L('M-9 14V-8M-15-2L-9-10L-3-2M9 14V-8M3-2L9-10L15-2M-17 19H17', k, 3.400), glass = L('M-8-16H8L6-2Q0 6-6-2zM0 3V15M-7 16H7', k, 3) + L('M2-16L-1-9L3-6', k, 2);
    return tile(w, h, s ? 14 : 9, 10, `<path d="M0 0V10" stroke="#8d6642" stroke-opacity=".35" stroke-width="${s ? 3 : 1.600}"/>`) + L(`M${f(w * .5)} 0V${f(h)}`, k, t, 'stroke-opacity=".5" stroke-dasharray="7 5"') + plain(w, h, line(w, h) * 1.150, '#674529', .82)
      + tape(w * (w < h ? .5 : .5), h * .02, 0, s ? 46 : 60, s ? 12 : 10) + tape(w * .5, h * .985, 0, s ? 46 : 60, s ? 12 : 10)
      + `<g opacity=".8">${at(...q.bl, up) + at(...q.tr, glass)}</g>` + at(...q.br, `<circle r="17" fill="none" stroke="#3a1f0c" stroke-opacity=".6" stroke-width="3" stroke-dasharray="70 6 24 4"/><circle r="14.500" fill="none" stroke="#3a1f0c" stroke-opacity=".3" stroke-width="1.500"/>`) + write('table', q.tl[0] + 2, q.tl[1], (s ? 20 : 15) * (w < h || s ? 1 : 1.100), '#14100c', s ? 3.400 : 2.200, -14);
  }},
  {id: 'pond', name: 'Pond', own: ['#0d4a52', '#12565d', '#0d4a52'], svg(w, h, s) {
    const q = corners(w, h, s), rip = ([x, y, z]) => [16, 27, 39].map((r, i) => `<circle cx="${f(x)}" cy="${f(y)}" r="${f(r * z)}" fill="none" stroke="#c9f0ee" stroke-opacity="${f(.36 - i * .1)}" stroke-width="1.300"/>`).join(''), by = (k, i, z, g, a) => { const [x, y] = round(w, h, i, k); return at(x, y, z, g, a); }, u = q.bl[2] * (s ? .8 : 1);
    return by(.07, 2, u, pad(17, '#3b8c58'), 200) + by(.93, 0, u, pad(15, '#4a9a5f'), 80) + by(.3, 3, u, pad(13, '#2f8055'), 20) + by(.36, 0, u, pad(16, '#4a9a5f'), 110) + by(.71, 1, u, pad(17, '#3b8c58'), -40) + by(.63, 2, u, pad(11, '#2f8055'), 170)
      + rip(q.tr) + rip([q.bl[0], q.bl[1], q.bl[2]]) + at(...q.br, pad(22, '#2f8055') + at(-1, -3, .820, frog)) + at(...q.tl, pad(19, '#3b8c58') + at(2, 0, .850, lotus), -20) + at(q.tr[0], q.tr[1], q.tr[2] * .72, koi('#e8432f'), 205) + at(q.bl[0], q.bl[1], q.bl[2] * .8, koi('#f0622d'), -28);
  }, moves: true},
  {id: 'train', name: 'Toy train', own: ['#2d5a39', '#346642', '#2d5a39'], svg(w, h, s) {
    const q = corners(w, h, s), R = dice(31); let g = '';
    const N = s ? 12 : Math.round(long(w, h, 9) / 34); for (let i = 0; i < N; i++) { const [x, y] = round(w, h, (s ? 9 : 7) + R() * 9, (i + R() * .5) / N); g += at(x, y, 1, tree((s ? 8 : 4.500) + R() * 3.500, ['#3f8a4c', '#4f9d55', '#2f7443'][i % 3])); }
    const farm = P('M-24-14H24V16H-24z', '#c9a64a', 'opacity=".85"') + L('M-24-8H24M-24-2H24M-24 4H24M-24 10H24', '#9c7a2c', 1.600) + at(-10, 0, .9, house('#b8453a', '#94342b')) + at(16, -3, 1, tree(7, '#4f9d55'));
    const town = at(-11, -7, .85, house('#5b7fa8', '#456489')) + at(12, -3, .85, house('#b8453a', '#94342b')) + at(-6, 13, .8, house('#d09a3f', '#ad7d2d')) + at(14, 14, 1, tree(6, '#3f8a4c'));
    const lake = P('M-20-2C-20-14-4-14 2-11C12-15 22-8 20 2C19 13 4 12-3 10C-13 14-20 8-20-2z', '#4b9cc0') + L('M-9-3Q-6-6-3-3T3-3M2 4Q5 1 8 4', '#d6f0f8', 1.500);
    const herd = at(-8, -5, .55, cow) + at(9, 6, .55, cow) + at(-10, 11, 1, tree(5, '#3f8a4c'));
    return g + at(...q.bl, town) + at(...q.br, farm) + at(...q.tl, lake) + at(...q.tr, herd);
  }, moves: true, rest: (w, h) => [lies(w, h, -7.500, w < h ? .145 : .2, pic(20, loco), 31, 95), ...[['#e0a92c', '#8c6410', mark('s', 0, 0, 9, '#1c1405')], ['#3f7fc4', '#214c7e', mark('h', 0, 0, 9, '#ff6b74')], ['#58a55c', '#2f6a35', mark('d', 0, 0, 9, '#fff')]].map(([c, d, m], i) => lies(w, h, -7.500, w < h ? .145 : .2, pic(20, wagon(c, d, m)), 31, 95, 27.500 + i * 25.500))]},
  {id: 'dragon', name: 'Dragon', own: ['#2b2a30', '#33323a', '#2b2a30'], svg(w, h, s) {
    const q = corners(w, h, s), R = dice(5), u = s ? 44 : 34; let g = '';
    for (let y = 0, j = 0; y < h; y += u * .7, j++) { g += `M0 ${f(y)}H${f(w)}`; for (let x = (j % 2) * u * .5; x < w; x += u) g += `M${f(x + R() * 4)} ${f(y)}V${f(y + u * .7)}`; }
    return L(g, '#17161b', s ? 2.400 : 1.400) + plain(w, h, line(w, h) * 1.200, '#2b2a30', .65) + at(...q.bl, hoard(3) + at(3, -14, .85, crown, 14) + gem(-14, -2, '#e2465a')) + at(...q.tr, hoard(8) + gem(6, -8, '#4aa3e0', 1.200)) + at(...q.tl, hoard(12) + gem(-3, -9, '#55c07a', 1.200)) + at(q.br[0] - 6 * q.br[2], q.br[1] - 4 * q.br[2], q.br[2] * .8, hoard(15));
  }, moves: true, rest: (w, h) => [lies(w, h, -4, .9, pic(38, dragonHead + lids), 76 * Math.min(w < h ? 1.150 : 1.600, Math.min(w, h) / (w < h ? 290 : 200)))]},
  {id: 'ramen', name: 'Ramen', own: ['#5d2f14', '#6a3718', '#572b12'], svg(w, h, s) {
    const q = corners(w, h, s), R = dice(77); let g = '', n = '';
    for (let i = 0; i < (s ? 16 : 34); i++) { const [x, y] = round(w, h, 6 + R() * (s ? 24 : 26), R()); g += C(x, y, (s ? 3 : 2) + R() * (s ? 7 : 6), '#f0a040', 'fill-opacity=".16" stroke="#ffc873" stroke-opacity=".45" stroke-width=".9"'); }
    const noodles = z => { let d = ''; for (let i = 0; i < 6; i++) d += `M-32 ${i * 5 - 12}C-20 ${i * 5 - 24} -12 ${i * 5} 0 ${i * 5 - 12}S20 ${i * 5} 32 ${i * 5 - 14}`; return L(d, '#8a5a22', 4.600) + L(d, '#f2d28a', 3.200); };
    const onion = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#7cc24f" stroke-width="2.200"/><circle cx="${x}" cy="${y}" r="${f(r - 1.700)}" fill="none" stroke="#d4eeb0" stroke-width="1"/>`;
    const pork = O(1.500, 2.500, 19, 16, '#000', 'opacity=".3"') + O(0, 0, 19, 16, '#8a4a34') + O(0, 0, 16.500, 13.500, '#d99a80') + L('M-11 0C-10-9 8-10 10-1S-3 8-4 1', '#f6d9c8', 3);
    return g + at(...q.bl, at(4, 5, 1, noodles()) + at(-3, -5, .95, egg, -14)) + at(...q.br, `<rect x="-6" y="-24" width="25" height="30" rx="1" fill="#16301f" transform="rotate(12)"/><path d="M0-20V2M8-20V2M14-20V2" stroke="#2c4d35" stroke-width="1.200" transform="rotate(12)"/>` + at(-6, 7, 1, C(1, 2, 14, '#000', 'opacity=".3"') + naruto(14.500))) + at(...q.tl, pork) + at(...q.tr, naruto(12.500) + onion(-17, 7, 5) + onion(15, 11, 4.500) + onion(16, -12, 4)) ;
  }},
  {id: 'picnic', name: 'Picnic', own: ['#7a1f28', '#852530', '#711c25'], svg(w, h, s, close) {
    const q = corners(w, h, s), u = s ? 40 : 26;
    return tile(w, h, u, u, `<path d="M0 0H${u / 2}V${u}H0z" fill="#fff" fill-opacity=".14"/><path d="M0 0H${u}V${u / 2}H0z" fill="#fff" fill-opacity=".14"/>`) + plain(w, h, line(w, h, close), '#711c25', .72) + ring(w, h, line(w, h, close), '#f6e6d8', s ? 3 : 1.400, 'stroke-opacity=".7" stroke-dasharray="6 4"')
      + at(...q.bl, melon, -14) + at(...q.br, at(-8, 1, 1.050, berry, -18) + at(11, 4, .95, berry, 22)) + at(...q.tl, sandwich, -8) + at(...q.tr, pie);
  }, moves: true, rest: (w, h) => ['', C(0, 0, 0, '#000'), at(1, 0, 1, C(0, -1, 5.200, '#e9b765') + mark('s', 0, -1, 6, '#7a4a18')), '', at(1, 0, .42, berry, 90), ''].map((x, i) => lies(w, h, 10, .175, pic(13, ant(x)), 20, 48, i * 19))},
  {id: 'ice', name: 'Frozen lake', own: ['#245069', '#2b5b77', '#245069'], svg(w, h, s) {
    const q = corners(w, h, s), by = (k, i, z, g, a) => { const [x, y] = round(w, h, i, k); return at(x, y, z, g, a); };
    const crack = L('M0 0L8 6L7 13L16 18M8 6L17 4M7 13L1 18', '#e2f3fb', 1.200, 'opacity=".6"'), hole = O(0, 0, 13, 8, '#dff0f8') + O(0, 1, 10.500, 6, '#0a2334'), u = q.bl[2];
    const man = O(0, 19, 15, 4, '#0b2438', 'opacity=".35"') + C(0, 10, 11, '#f4f8fb') + C(0, -6, 8, '#f4f8fb') + L('M-10 6L-20-1M10 6L19-3', '#6b4a2e', 2) + C(-3, -8, 1.300, '#111') + C(3, -8, 1.300, '#111') + P('M0-6L9-4L0-3z', '#f08a1d') + P('M-10-12L10-12L12-9L-12-9z', '#2f9e55') + P('M-7-12Q0-19 7-12z', '#2f9e55') + C(0, 7, 1.200, '#111') + C(0, 12, 1.200, '#111');
    return by(.14, 3, u, crack, 200) + by(.62, 4, u, crack, 90) + by(.4, 5, u, crack, 0) + at(...q.bl, at(11, 11, 1, hole) + at(-8, -3, .95, penguin('#e2465a', 1)) + L('M2 2L14-9L14 10', '#6b4a2e', 1.400)) + at(...q.br, man) + at(...q.tr, at(-11, 2, .72, penguin('#ffd23f', 1)) + at(7, 0, .82, penguin('', -1)) + at(17, 9, .5, penguin('', -1))) + at(...q.tl, at(-6, 0, .82, penguin('#4aa3e0', 0)) + at(11, 6, .58, penguin('', -1)));
  }, moves: true},
  {id: 'cats', name: 'Cats', own: ['#4a3350', '#533a5a', '#47304d'], svg(w, h, s) {
    const q = corners(w, h, s), R = dice(12); let g = '';
    const print = O(0, 2, 4.200, 3.400, '#c9a4d0') + C(-4.500, -3, 1.700, '#c9a4d0') + C(-1.600, -5, 1.700, '#c9a4d0') + C(1.600, -5, 1.700, '#c9a4d0') + C(4.500, -3, 1.700, '#c9a4d0');
    const N = s ? 12 : Math.round(long(w, h, 14) / 26); for (let i = 0; i < N; i++) { const [x, y, a] = round(w, h, 12 + (i % 2) * (s ? 13 : 9), i / N); g += at(x, y, s ? 1.500 : .8, print, a + 90); }
    const [yx, yy] = q.tr, thread = L(`M${f(yx)} ${f(yy)}q${f(-20 * q.tr[2])} ${f(18 * q.tr[2])} ${f(-30 * q.tr[2])} ${f(4 * q.tr[2])}t${f(-9 * q.tr[2])} ${f(-16 * q.tr[2])}`, '#d8567a', s ? 3 : 1.700);
    return `<g opacity=".5">${g}</g>` + thread + at(...q.bl, donutCat('#e8924a', '#b8602a')) + at(...q.br, loafCat('#8b8f9c', '#5e6270')) + at(...q.tr, yarn);
  }, moves: true},
  {id: 'crop', name: 'Crop circles', own: ['#33441f', '#3b4e25', '#30401d'], svg(w, h, s) {
    const q = corners(w, h, s), u = s ? 12 : 8; let g = '';
    for (let i = 3; i < Math.min(w, h) / 2; i += u) g += ring(w, h, i, '#6c8236', s ? 3 : 1.700, 'stroke-opacity=".38" stroke-dasharray="9 2.500 14 3"');
    const made = (k, z) => C(0, 0, 22, '#c8bf62') + C(0, 0, 18.500, '#3b4a20') + C(0, 0, 16, '#c8bf62') + mark(k, 0, 0, 24, '#33441f') + [0, 90, 180, 270].map(a => `<g transform="rotate(${a + 45})">${C(0, -27, 2.800, '#c8bf62')}</g>`).join('');
    return g + plain(w, h, line(w, h) * 1.500, '#30401d', .7) + at(...q.tl, at(0, 0, .95, made('s'))) + at(...q.br, made('h')) + at(...q.tr, at(-9, -3, .7, cow) + at(10, 9, .62, cow)) + at(...q.bl, P('M-11-14L11-14L22 17Q0 23-22 17z', '#d9ff9a', 'opacity=".4"') + at(0, 3, .72, cow, -16) + at(0, -17, 1, ufo));
  }, moves: true},
];
/** The same oval, drawn by somebody on a bus. */
function wobble(w, h, i, q) { const R = dice(q), n = 46; let d = ''; for (let k = 0; k <= n + 2; k++) { const [x, y] = round(w, h, i + (R() - .5) * Math.min(w, h) * .022 + k * .06, k / n); d += (k ? 'L' : 'M') + f(x) + ' ' + f(y); } return d; }

/* ---------- rails. g(at, colour, width, more): a line round the table, at 0 (outside) to 1 (inside) of the rail ---------- */
export const RAILS = [
  {id: 'pen', name: 'Felt pen', c: '#8a5230', e: '#141414', draw: (g, T, W, H) => L(wobble(W, H, T * .2, 5), '#5b3218', T * .16) + L(wobble(W, H, T * .55, 11), '#b87443', T * .22) + L(wobble(W, H, T * .1, 23), '#101010', T * .16) + L(wobble(W, H, T * .95, 29), '#101010', T * .16)},
  {id: 'tape', name: 'Duct tape', c: '#8b9097', e: '#a9aeb5', draw: (g, T) => g(.5, '#9ba0a7', T * .5) + g(.5, '#565b62', T, `stroke-dasharray="${T * .1} ${T * 3.700}"`) + g(.3, '#c3c7cc', T * .06) + g(.72, '#6f747b', T * .06)},
  {id: 'bamboo', name: 'Bamboo', c: '#7f8f3c', e: '#b3c062', draw: (g, T) => g(.35, '#a5b558', T * .3) + g(.86, '#56642a', T * .28) + g(.5, '#3f4a1d', T, `stroke-dasharray="${T * .12} ${T * 2.500}"`) + g(.5, '#cbd584', T, `stroke-dasharray="${T * .08} ${T * 2.540}" stroke-dashoffset="${-T * .14}"`)},
  {id: 'track', name: 'Railway', c: '#5a534b', e: '#8d857a', draw: (g, T) => g(.5, '#7d5535', T * .78, `stroke-dasharray="${T * .2} ${T * .34}"`) + g(.27, '#c9ced6', T * .1) + g(.73, '#c9ced6', T * .1)},
  {id: 'scales', name: 'Scales', c: '#1f5f46', e: '#3b9a72', draw: (g, T) => { const o = (k, c, off) => g(k, c, T * .42, `stroke-linecap="round" stroke-dasharray="0 ${T * .4}" stroke-dashoffset="${T * off}"`); return o(.84, '#2f8461', 0) + o(.64, '#2a7857', .2) + o(.42, '#348f69', 0) + o(.2, '#2a7857', .2) + g(.06, '#f0a23c', T * .22, `stroke-dasharray="${T * .22} ${T * .58}"`); }},
  {id: 'bowl', name: 'Bowl', c: '#b3202b', e: '#e0525a', draw: (g, T) => g(.5, '#f7e9d2', T * .62, `stroke-dasharray="${T * .62} ${T * .4}"`) + g(.5, '#b3202b', T * .38, `stroke-dasharray="${T * .38} ${T * .64}" stroke-dashoffset="${-T * .12}"`) + g(.5, '#f7e9d2', T * .14, `stroke-dasharray="${T * .14} ${T * .88}" stroke-dashoffset="${-T * .24}"`) + g(.96, '#f7e9d2', T * .08)},
  {id: 'grass', name: 'Grass', c: '#33702f', e: '#4f9a45', draw: (g, T) => g(.3, '#4a9440', T * .5, `stroke-dasharray="1.300 3.100"`) + g(.7, '#285c26', T * .5, `stroke-dasharray="1.300 2.700"`) + g(.5, '#fff', T * .2, `stroke-linecap="round" stroke-dasharray="0 ${T * 3.100}"`) + g(.24, '#ffd23f', T * .17, `stroke-linecap="round" stroke-dasharray="0 ${T * 4.300}"`)},
  {id: 'snow', name: 'Snow', c: '#c4d3df', e: '#e6eef4', draw: (g, T) => g(.8, '#dfe9f1', T * .5, `stroke-linecap="round" stroke-dasharray="${T * .5} ${T * .74}"`) + g(.2, '#dfe9f1', T * .34, `stroke-linecap="round" stroke-dasharray="${T * .9} ${T * .7}"`) + g(.98, '#8fa9bc', T * .08)},
  {id: 'cushion', name: 'Cushion', c: '#b08457', e: '#d0a678', draw: (g, T) => g(.4, '#bf9365', T * .4) + g(.16, '#f3e3c8', T * .07, `stroke-dasharray="4 3"`) + g(.84, '#f3e3c8', T * .07, `stroke-dasharray="4 3"`)},
  {id: 'orbit', name: 'Orbit', c: '#3a4390', e: '#8792e6', draw: (g, T) => g(.45, '#4b56ad', T * .5) + g(.96, '#0a0e28', T * .1) + g(.45, '#f0c55c', T * .26, `stroke-linecap="round" stroke-dasharray="0 ${T * 3.400}"`) + g(.45, '#dfe4ff', T * .12, `stroke-linecap="round" stroke-dasharray="0 ${T * 3.400}" stroke-dashoffset="${T * 1.700}"`)},
  {id: 'neon', name: 'Neon', c: '#4a2f96', e: '#8f6bff', draw: (g, T) => g(.5, '#5c3db4', T * .5) + g(.17, '#ff4fa3', T * .13) + g(.83, '#33d6e0', T * .13) + g(.97, '#0d0920', T * .06)},
  {id: 'fence', name: 'Fence', c: '#6d4a2b', e: '#94683d', draw: (g, T) => g(.5, '#3a2614', T * .12) + g(.27, '#a5794c', T * .22) + g(.73, '#a5794c', T * .22) + g(.96, '#1c1209', T * .08) + g(.5, '#d0a268', T * .86, `stroke-dasharray="${T * .28} ${T * 1.500}"`)},
];

/* ---------- card backs: 100 by 140 ---------- */
const full = (bg, g, e = '#fff', o = .5) => { const k = 'fb' + (++uid); return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><clipPath id="${k}"><rect width="100" height="140" rx="8.500"/></clipPath><g clip-path="url(#${k})"><rect width="100" height="140" fill="${bg}"/>${g}</g><rect x=".700" y=".700" width="98.600" height="138.600" rx="7.800" fill="none" stroke="${e}" stroke-opacity="${o}" stroke-width="1.400"/></svg>`; };
const bordered = (bg, g) => { const k = 'fb' + (++uid); return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><rect width="100" height="140" rx="8.500" fill="#fff"/><clipPath id="${k}"><rect x="6" y="6" width="88" height="128" rx="3.500"/></clipPath><g clip-path="url(#${k})"><rect width="100" height="140" fill="${bg}"/>${g}</g></svg>`; };
const twice = g => g + `<g transform="rotate(180 50 70)">${g}</g>`; // the same when turned round
export const BACKS = [
  {id: 'scribble', name: 'Back', own: true, main: '#f6f1df', svg: (m, l, s) => full('#f6f1df', L(Array.from({length: 9}, (_, i) => `M-2 ${14 + i * 14}H102`).join(''), '#a9c6e0', 1) + twice(write('BACK', 50, 27, s ? 31 : 28, '#d3303a', s ? 6 : 4.200, -4) + L('M12 48C26 40 74 56 88 45', '#d3303a', s ? 4 : 2.600) + (s ? '' : L('M18 57L30 61L25 66M50 58C44 56 42 64 48 65C55 66 56 57 50 58', '#2b63b8', 2))), '#141414', .8)},
  {id: 'carton', name: 'Cardboard', own: true, main: '#b98a57', svg: (m, l, s) => full('#b98a57', L(Array.from({length: 13}, (_, i) => `M${4 + i * 8}-2V142`).join(''), '#a87a48', 1.600) + `<rect x="-2" y="60" width="104" height="20" fill="#dcc08e" opacity=".75"/>` + L('M-2 60H102M-2 80H102', '#c5a470', 1) + twice(write('card', 50, 26, s ? 31 : 28, '#17120d', s ? 6 : 4, 5)), '#5b3d1f', .8)},
  {id: 'koi', name: 'Koi', own: true, main: '#0f4d55', svg: (m, l, s) => bordered('#0f4d55', twice(`<circle cx="50" cy="70" r="52" fill="none" stroke="#c9f0ee" stroke-opacity=".28" stroke-width="1.500"/>` + at(16, 14, .8, pad(18, '#3b8c58'), 30) + at(88, 12, .7, pad(15, '#4a9a5f'), 120) + at(49, 38, s ? 1.200 : 1.120, koi('#ee5a2c'), 18)) + C(50, 70, 3, '#c9f0ee', 'opacity=".5"'))},
  {id: 'engine', name: 'Steam engine', own: true, main: '#1f4a35', svg: (m, l, s) => { const c = '#f3e3bd', r = '#c9303a'; return bordered('#1f4a35', twice(C(27, 15, 6, c) + C(38, 11, 4.500, c) + C(47, 13, 3.200, c) + `<rect x="62" y="22" width="22" height="26" rx="1.500" fill="${r}"/><rect x="66" y="27" width="13" height="10" fill="#1f4a35"/><rect x="59" y="18.500" width="28" height="5" rx="1.500" fill="${c}"/><rect x="24" y="30" width="40" height="18" rx="5" fill="${r}"/><path d="M26 30L24 20H36L34 30z" fill="${c}"/><rect x="45" y="25" width="8" height="6" rx="2" fill="${c}"/><path d="M14 52L24 43V52z" fill="${c}"/>` + [32, 50, 74].map((x, i) => C(x, 52, i > 1 ? 8 : 6.500, c) + C(x, 52, i > 1 ? 4.800 : 3.600, '#1f4a35')).join('') + `<path d="M4 62.500H96" stroke="${c}" stroke-width="2.600"/><path d="M8 66.500H96" stroke="${c}" stroke-width="3" stroke-dasharray="4 4.400"/>`)); }},
  {id: 'eye', name: 'Dragon eye', own: true, main: '#1f5f46', svg: (m, l, s) => { let g = ''; const u = s ? 18 : 14, half = []; for (let j = 0; j * u * .55 < 74; j++) for (let i = -1; i < 8; i++) half.push([i * u + (j % 2) * u / 2 + 2, j * u * .55 - 4, j + i]); const row = half.map(([x, y, n]) => `<path d="M${f(x - u / 2)} ${f(y)}A${u / 2} ${f(u * .62)} 0 0 0 ${f(x + u / 2)} ${f(y)}z" fill="${n % 3 ? '#2f8461' : '#3b9a72'}" stroke="#123c2c" stroke-width="${s ? 2 : 1.300}"/>`).reverse().join(''); const k = 'fb' + (++uid); g = `<clipPath id="${k}"><path d="M0 0H100V70H0z"/></clipPath>` + twice(`<g clip-path="url(#${k})">${row}</g>`); return bordered('#1f5f46', g + P('M6 70Q50 26 94 70Q50 114 6 70z', '#123c2c') + P('M13 70Q50 34 87 70Q50 106 13 70z', '#ffc62f') + C(50, 70, 17.500, '#f08a1d') + P('M50 50Q57 70 50 90Q43 70 50 50z', '#111')); }},
  {id: 'swirls', name: 'Fish cake', own: true, main: '#b3202b', svg: (m, l, s) => { let g = ''; const u = s ? 34 : 27; for (let j = -3; j <= 3; j++) for (let i = -2; i <= 2; i++) { const x = 50 + (i + (j & 1 ? .5 : 0)) * u, y = 70 + j * u * .82; if (x > -12 && x < 112) g += at(x, y, 1, naruto(u * .42)); } return bordered('#b3202b', g); }},
  {id: 'ants', name: 'Ants', own: true, main: '#c8323c', svg: (m, l, s) => { const u = s ? 22 : 14.667; return bordered('#c8323c', tile(100, 140, u, u, `<path d="M${-u / 4} 0H${u / 4}V${u}H${-u / 4}zM${u * .75} 0H${u * 1.250}V${u}H${u * .75}z" fill="#fff" fill-opacity=".42"/><path d="M0 ${-u / 4}H${u}V${u / 4}H0zM0 ${u * .75}H${u}V${u * 1.250}H0z" fill="#fff" fill-opacity=".42"/>`) + twice(at(47, 38, 3.100, ant()) + at(48, 21, 1.150, berry, 90))); }},
  {id: 'jumper', name: 'Jumper', own: true, main: '#a8232f', svg: (m, l, s) => {
    // knitted: every stitch a V. The rows below the middle are the rows above, turned round, stitches too
    const X = s ? 15 : 19, Y = s ? 21 : 27, u = 88 / X, v = 128 / Y, flake = ['...#...#...', '.#..#.#..#.', '..#..#..#..', '#..#.#.#..#', '.#..###..#.', '..#######..', '.#..###..#.', '#..#.#.#..#', '..#..#..#..', '.#..#.#..#.', '...#...#...'], on = (i, j) => { if (j > (Y - 1) / 2) [i, j] = [X - 1 - i, Y - 1 - j]; const mid = (X - 1) / 2; if (j == 0) return i % 2 == 0; if (j == 1) return 1; const y = j - (s ? 5 : 6), h = ['.##.##.', '#######', '#######', '.#####.', '..###..', '...#...']; const hx = i - mid + 3, hy = j - 3; if (h[hy]?.[hx] == '#') return 1; const k = Math.abs(i - mid); if (hy >= 0 && hy < 6 && k > 4) return (k + hy) % 4 == 0; const r = j - (s ? 9 : 10); return r == 0 ? 1 : r == 1 ? i % 2 == 0 : r > 1 && (Y - 1) / 2 - j < 1 && k % 3 == 0; };
    let a = '', b = ''; for (let j = 0; j < Y; j++) for (let i = 0; i < X; i++) { const x = 6 + i * u, y = 6 + j * v, w = j - (Y - 1) / 2, [p, q] = w > 0 ? [.8, .22] : [.2, .78], d = w ? `M${f(x + u * .16)} ${f(y + v * p)}L${f(x + u / 2)} ${f(y + v * q)}L${f(x + u * .84)} ${f(y + v * p)}` : `M${f(x + u * .16)} ${f(y + v * .5)}H${f(x + u * .84)}`; on(i, j) ? a += d : b += d; }
    return bordered('#8c1a25', L(b, '#b32a37', f(u * .36)) + L(a, '#fdf6ec', f(u * .4))); }},
  {id: 'abduct', name: 'Abduction', own: true, main: '#1b2142', svg: (m, l, s) => { const R = dice(4); let st = ''; for (let i = 0; i < (s ? 7 : 16); i++) st += C(R() * 100, R() * 68, s ? 1.600 : .6 + R() * .7, '#fff', 'opacity=".8"'); return bordered('#1b2142', twice(st + P('M38 26L62 26L74 67H26z', '#c9ff8a', 'opacity=".45"') + at(50, 51, s ? .95 : .85, cow, -14) + at(50, 25, s ? 1.500 : 1.400, ufo))); }},
];

/* ---------- chips. The value keeps its colour in all of them ---------- */
export const CHIPS = [['pen', 'Felt pen'], ['cake', 'Fish cake'], ['button', 'Button'], ['cap', 'Bottle cap']];
export function chipTop(k, R, rot, small, set) {
  const c = r => (R * r).toFixed(2), turn = g => `<g transform="rotate(${rot})">${g}</g>`;
  if (set == 'pen') { let d = ''; for (let i = 0; i <= 13; i++) { const a = i / 12 * 2 * Math.PI, r = R * (.9 + .07 * Math.sin(i * 2.300)); d += (i ? 'L' : 'M') + f(r * Math.cos(a)) + ' ' + f(r * Math.sin(a)); } return turn(P(d, k[1], `stroke="#fff" stroke-width="${c(small ? .16 : .1)}" stroke-linejoin="round"`)) + (small ? C(0, 0, R * .3, '#fff') : L(`M${c(-.3)} ${c(-.16)}V${c(-.02)}M${c(.26)} ${c(-.22)}V${c(-.06)}M${c(-.36)} ${c(.26)}Q${c(.05)} ${c(.52)} ${c(.38)} ${c(.2)}`, '#fff', c(.13))); }
  if (set == 'cake') return turn(P(scallop(R, 10), k[1]) + P(scallop(R * .74, 10), '#fdf6ef') + L(swirl(R * .82), k[1], c(small ? .2 : .13)));
  if (set == 'button') return `<circle r="${R}" fill="${k[1]}"/><circle r="${c(.72)}" fill="${k[2]}"/><circle r="${c(.66)}" fill="${k[1]}"/>` + turn([[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, y]) => C(x * R * .22, y * R * .22, R * (small ? .15 : .12), '#15161a')).join('') + L(`M${c(-.22)} ${c(-.22)}L${c(.22)} ${c(.22)}M${c(.22)} ${c(-.22)}L${c(-.22)} ${c(.22)}`, '#f6efe0', c(.1))) + `<circle r="${c(.96)}" fill="none" stroke="#fff" stroke-opacity=".3" stroke-width="${c(.07)}"/>`;
  let d = ''; for (let i = 0; i < 42; i++) { const a = i * Math.PI / 21, r = R * (i % 2 ? .87 : 1); d += (i ? 'L' : 'M') + f(r * Math.cos(a)) + ' ' + f(r * Math.sin(a)); } // cap
  return turn(P(d + 'z', '#c9ced6')) + `<circle r="${c(.8)}" fill="${k[1]}"/><path d="${SUIT.s}" fill="#fff" transform="scale(${(R * .042).toFixed(3)}) translate(-12 -12)"/>`;
}

/* ---------- the deck nobody asked for: 100 by 140, drawn with a felt pen in the colour of the suit ---------- */
const glyph = (r, x, y, z, c, t = 8.500) => at(x, y, z / 61, L(RANK[r], c, t)), pip = (s, x, y, z, c, turn = 0) => at(x, y, z / 24, `<g transform="translate(-12 -12)">${P(SUIT[s], c)}</g>`, turn);
const MOOD = { // on a big suit, 24 by 24
  s: 'M7 11L10 12.500M17 10.500L14 12.500M8.500 13.500V14M15.500 13.500V14M10 17Q12 15.500 14.500 17', h: 'M7.500 7.500V9M16 7V8.500M8 12.500Q12 17 16.500 12', d: 'M8.500 10.500L15.500 10M10 10.500V12.500M14.500 10.300V12.300M9.500 16L14.500 15.500', c: 'M10 5V6M14 4.800V5.800M6 12.500V13.500M8.500 12.500V13.500M15.500 12V13M18.500 12V13M10.500 8.300L13.500 8.200'};
const COURT = { // 50 wide, 86 high, from 0 0. c: the colour of the suit
  K: c => L('M25 52L24 74M24 74L14 86M24 74L35 86M25 58L8 66M25 58L44 52', c, 4) + L('M46 60L48 38L43 28M41 53L52 52', c, 3) + P('M7 32C5 16 42 13 43 31C45 48 38 55 25 55S8 48 7 32z', '#fff', `stroke="${c}" stroke-width="4"`) + P('M13 17L9 2L18 10L23-1L28 9L38 1L35 17z', '#ffd21f', `stroke="${c}" stroke-width="3" stroke-linejoin="round"`) + C(17, 29, 5, '#fff', `stroke="${c}" stroke-width="2.200"`) + C(33, 28, 3.200, '#fff', `stroke="${c}" stroke-width="2.200"`) + C(19, 30, 1.800, c) + C(32, 28, 1.500, c) + L('M10 41L15 38L19 42L24 38L29 42L34 38L40 41', c, 3.600) + L('M21 48L29 47', c, 2.600),
  Q: c => L('M25 56L12 86L40 85zM16 64L2 58M33 64L47 70', c, 4) + L('M8 22C-3 28 8 34 1 42S6 52 2 58M42 22C53 28 42 34 49 42S44 50 49 56', c, 4) + P('M8 34C7 18 42 17 42 34C43 48 36 56 25 56S9 48 8 34z', '#fff', `stroke="${c}" stroke-width="4"`) + P('M15 19L15 7L21 13L25 4L30 13L36 7L35 19z', '#ffd21f', `stroke="${c}" stroke-width="3" stroke-linejoin="round"`) + C(17, 33, 2.500, c) + C(33, 32, 2.500, c) + L('M13 29L9 25M16 27L14 22M20 28L21 24M30 27L29 23M34 27L36 22M37 29L41 25', c, 2.200) + P('M17 45Q21 40 25 43Q29 40 34 44Q26 53 17 45z', '#ff5d7a', `stroke="${c}" stroke-width="1.800"`),
  J: c => L('M24 54L25 73L15 86M25 73L36 85M25 60L9 52L5 40M25 61L42 66', c, 4) + L('M5 40L2 36M5 40L8 34', c, 3) + P('M12 30C11 16 38 15 39 29C41 46 35 54 25 54S13 46 12 30z', '#fff', `stroke="${c}" stroke-width="4"`) + P('M7 24C10 8 36 5 44 21Q26 16 7 24z', '#ffd21f', `stroke="${c}" stroke-width="3" stroke-linejoin="round"`) + L('M39 13C41 3 48 2 49-3', c, 3) + C(20, 31, 2.200, c) + C(31, 30, 2.200, c) + L('M16 25L22 27M34 24L29 26', c, 2.200) + P('M17 40L35 38Q34 49 25 49Q18 48 17 40z', c) + `<rect x="24" y="39" width="5" height="4.500" fill="#fff"/>`,
};
/** One card as svg inside. fanned: only the left half shows. */
export function scrawl(r, s, c, fanned) {
  const court = COURT[r], t = {s: -5, h: 6, d: -7, c: 5}[s], corner = glyph(r, 7, 9, 45, c, 8.800) + pip(s, 23, 73, 31, c, t);
  if (court) return corner + at(45, 45, 1, court(c));
  const who = (x, y, z) => L(`M${x - z * .2} ${y + z * .4}L${x - z * .26} ${y + z * .66}l${-z * .13} 1M${x + z * .16} ${y + z * .4}L${x + z * .2} ${y + z * .64}l${z * .14} 1`, c, 3.600) + L(`M${x - z * .42} ${y + z * .06}l${-z * .17} ${z * .2}M${x + z * .42} ${y}l${z * .15} ${-z * .22}`, c, 3.600) + at(x, y, z / 24, `<g transform="translate(-12 -12)">${P(SUIT[s], c)}${L(MOOD[s], '#fff', 1.700)}</g>`, t);
  return fanned ? corner + who(71, 100, 42) : glyph(r, 9, 10, 56, c, 8.600) + who(65, 98, 50);
}
scrawl.short = (r, s, c) => glyph(r, 9, 9, 52, c, 8.800) + at(66, 82, 46 / 24, `<g transform="translate(-12 -12)">${P(SUIT[s], c)}${L(MOOD[s], '#fff', 1.700)}</g>`, 5);
