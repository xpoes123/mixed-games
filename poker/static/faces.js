// Card faces. draw("Ah", "4") returns an <svg> that fills the face of a card (5:7). All artwork here is our own.
// Text takes the page font. Colours are fixed per deck, so redraw a card when the deck setting changes.
import { scrawl } from './fun.js';
const NS = 'http://www.w3.org/2000/svg';
const COLOURS = {
  2: { s: '#0d0e10', h: '#d3141f', d: '#d3141f', c: '#0d0e10' },
  4: { s: '#0d0e10', h: '#d3141f', d: '#0f55c8', c: '#0a7a34' },
};
const SUITS = { // 24 x 24, centred on 12,12
  s: 'M12 2C9 7 3 10 3 15a4.6 4.6 0 0 0 8 3c0 2-1 3.4-2.4 4h6.8C14 21.4 13 20 13 18a4.6 4.6 0 0 0 8-3c0-5-6-8-9-13z',
  h: 'M12 21.5C5 16 2 12.5 2 8.5A5.3 5.3 0 0 1 12 6a5.3 5.3 0 0 1 10 2.5c0 4-3 7.5-10 13z',
  d: 'M12 1.5L20.5 12 12 22.5 3.5 12z',
  c: 'M12 2a4.7 4.7 0 0 0-4.1 7A4.7 4.7 0 1 0 11 16.6c-.1 2.4-.9 4.4-2.4 5.4h6.8c-1.5-1-2.3-3-2.4-5.4A4.7 4.7 0 1 0 16.1 9 4.7 4.7 0 0 0 12 2z',
};
const CAP = 0.7; // height of Overpass's capitals and figures, in em

function el(name, attrs, ...kids) {
  const e = document.createElementNS(NS, name);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  e.append(...kids);
  return e;
}
const pip = (suit, x, y, size, fill) => el('path', {
  d: SUITS[suit], fill, transform: `translate(${x} ${y}) scale(${size / 24}) translate(-12 -12)`,
});
// top is the top of the figure, not of its line box
function rank(text, x, top, size, fill, { anchor = 'start', weight = 700, stretch = 72 } = {}) {
  const ten = text === '10';
  const t = el('text', { x, y: top + size * CAP, fill, 'font-size': size, 'text-anchor': anchor }, text);
  Object.assign(t.style, {
    fontFamily: 'inherit', fontWeight: weight, fontStretch: (ten ? 62 : stretch) + '%',
    letterSpacing: ten ? '-.05em' : '0', fontVariantNumeric: 'lining-nums proportional-nums',
  });
  return t;
}
const turned = (...kids) => el('g', { transform: 'rotate(180 50 70)' }, ...kids);

// On the square of sixteen cards are cut short (100:115): only rank and suit, in every design.
const cut = (r, s, c) => [rank(r, 8, 11, 66, c), pip(s, 68, 84, 44, c)];
function face(paint) {
  return (card, deck, fanned) => {
    const r = card[0] === 'T' ? '10' : card[0], s = card[1], colour = COLOURS[deck][s];
    const short = fanned === 'short', svg = el('svg', { viewBox: short ? '0 0 100 115' : '0 0 100 140', width: '100%', height: '100%', 'aria-hidden': 'true' });
    svg.style.inset = '0';
    svg.append(...(short ? (paint.short || cut)(r, s, colour) : paint(r, s, colour, fanned)));
    return svg;
  };
}

// in a fan only the left half shows, so rank and suit share the corner
const corner = (r, s, c) => [rank(r, r === '10' ? 6 : 9, 10, 54, c), pip(s, 24, 68, 28, c)];
const modern = (r, s, c, fanned) => fanned ? [...corner(r, s, c), pip(s, 70, 108, 44, c)] : [rank(r, 8, 13, 66, c), pip(s, 67, 106, 50, c)];

const solid = (r, s, c, fanned) => [
  el('rect', { x: 0, y: 0, width: 100, height: 140, fill: '#fff' }),
  el('rect', { x: 3.5, y: 3.5, width: 93, height: 133, rx: 5.5, fill: c }),
  ...(fanned ? corner(r, s, '#fff') : [rank(r, 11, 14, 66, '#fff')]), pip(s, 66, 105, 46, '#fff'),
];

solid.short = (r, s, c) => [el('rect', { x: 0, y: 0, width: 100, height: 115, fill: '#fff' }), el('rect', { x: 3.5, y: 3.5, width: 93, height: 108, rx: 5.5, fill: c }), ...cut(r, s, '#fff')];

const big = (r, s, c, fanned) => fanned ? corner(r, s, c) : [
  rank(r, r === '10' ? 48 : 50, 13, 98, c, { anchor: 'middle', stretch: 84 }), pip(s, 50, 112, 36, c),
];

// as large as the card allows, for a phone at arm's length
const large = (r, s, c, fanned) => fanned ? [rank(r, r === '10' ? 4 : 7, 9, 64, c, { weight: 750 }), pip(s, 26, 76, 36, c)] : [rank(r, r === '10' ? 5 : 8, 10, 86, c, { weight: 750, stretch: 78 }), pip(s, 66, 104, 60, c)];

function jumbo(r, s, c) {
  const index = () => [rank(r, r === '10' ? 5 : 8, 9, 44, c), pip(s, 18, 53, 18, c)];
  return [...index(), pip(s, 50, 70, 46, c), turned(...index())];
}

function double(r, s, c, fanned) {
  if (fanned) return [...corner(r, s, c), pip(s, 70, 108, 44, c)];
  const half = () => [rank(r, r === '10' ? 6 : 8, 12, 64, c, { weight: 750 }), pip(s, 76, 34, 33, c)];
  return [...half(), el('path', { d: 'M8 70H92', stroke: c, 'stroke-width': 1.5 }), turned(...half())];
}

/* Classic: true pip layouts. Columns at 36, 50, 64; rows measured from the top. */
const L = 37, M = 50, N = 63;
const four = [[L, 27], [N, 27], [L, 113], [N, 113]];
const eight = [...four, [L, 55.7], [N, 55.7], [L, 84.3], [N, 84.3]];
const LAYOUT = {
  2: [[M, 27], [M, 113]],
  3: [[M, 27], [M, 70], [M, 113]],
  4: four,
  5: [...four, [M, 70]],
  6: [...four, [L, 70], [N, 70]],
  7: [...four, [L, 70], [N, 70], [M, 48.5]],
  8: [...four, [L, 70], [N, 70], [M, 48.5], [M, 91.5]],
  9: [...eight, [M, 70]],
  10: [...eight, [M, 41.3], [M, 98.7]],
};
// Half a court figure, head to waist, in flat shapes with a white line between them. The other half is the same thing turned round.
const shape = (d, fill) => el('path', { d, fill, stroke: '#fff', 'stroke-width': 1.4, 'stroke-linejoin': 'round' });
const COURT = {
  K: (c, t) => [
    shape('M41 31H59V44Q59 58 50 61Q41 58 41 44z', c), // hair and beard
    shape('M44.5 31H55.5V45Q50 42.5 44.5 45z', t),
    shape('M39.5 32L37 19L44.5 24.5L50 16.5L55.5 24.5L63 19L60.5 32z', c),
  ],
  Q: (c, t) => [
    shape('M50 23Q61 23 61.5 36Q62 48 66 56H34Q38 48 38.5 36Q39 23 50 23z', c), // long hair
    shape('M44 34Q50 32.5 56 34V41Q55.5 49.5 50 51.5Q44.5 49.5 44 41z', t),
    shape('M41 27.5L42 19.5L46.5 22.5L50 17L53.5 22.5L58 19.5L59 27.5Q50 24 41 27.5z', c),
  ],
  J: (c, t) => [
    el('path', { d: 'M46 47H54V58L50 62.5L46 58z', fill: t }),
    shape('M40 32H60V47Q56 50 50 50Q44 50 40 47z', c), // bobbed hair
    shape('M44 33H56V42Q55.5 51 50 53Q44.5 51 44 42z', t),
    shape('M56 27Q58 17.5 69 17Q69 27 59 31z', t), // feather
    shape('M37.5 34Q37 23 48 22.5Q60 22 62.5 34Q50 30.5 37.5 34z', c),
  ],
};
const TINT = { '#0d0e10': '#d9dbdf', '#d3141f': '#f7d3d5', '#0f55c8': '#cfddf5', '#0a7a34': '#cfe6d7' };
function classic(r, s, c) {
  const index = () => [rank(r, r === '10' ? 4 : 5, 8, r === '10' ? 31 : 34, c), pip(s, 13.5, 43.5, 15, c)];
  const all = [...index(), turned(...index())];
  if (r === 'A') return [...all, pip(s, 50, 70, 50, c)];
  if (LAYOUT[r]) return [...all, ...LAYOUT[r].map(([x, y]) => {
    const p = pip(s, x, y, 17, c);
    if (y > 70) p.setAttribute('transform', `rotate(180 ${x} ${y}) ` + p.getAttribute('transform'));
    return p;
  })];
  const t = TINT[c];
  const half = () => [
    shape('M27 70V65Q29 56.5 43 54.5L50 63L57 54.5Q71 56.5 73 65V70z', c),
    ...COURT[r](c, t),
  ];
  return [...all, ...half(), turned(...half()),
    el('path', { d: 'M27 70H73', stroke: '#fff', 'stroke-width': 1.6 }),
    el('rect', { x: 27, y: 14, width: 46, height: 112, rx: 2, fill: 'none', stroke: c, 'stroke-width': 1.2 })];
}

// Drawn with a felt pen by somebody who cannot draw: strings, in fun.js.
const raw = (svg) => { const g = el('g', {}); g.innerHTML = svg; return [g]; };
const bad = (r, s, c, fanned) => raw(scrawl(r, s, c, fanned));
bad.short = (r, s, c) => raw(scrawl.short(r, s, c));

export const FACES = [
  { id: 'modern', name: 'Modern', draw: face(modern) },
  { id: 'large', name: 'Large', draw: face(large) },
  { id: 'jumbo', name: 'Casino', draw: face(jumbo) },
  { id: 'classic', name: 'Classic', draw: face(classic) },
  { id: 'big', name: 'Big rank', draw: face(big) },
  { id: 'solid', name: 'Solid', draw: face(solid) },
  { id: 'double', name: 'Double', draw: face(double) },
  { id: 'scrawl', name: 'Felt pen', draw: face(bad) },
];
