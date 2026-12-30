// The table: draws the newest state, and plays what changed since the one before it.
// Everything on screen is set to its final place at once; motion is laid on top. Steps that must follow each other
// (sweep, flop, show, win) sit in a queue, and a newer state runs whatever is left of it before drawing itself.
import {snd} from './sound.js';
import {mountRemind} from './remind.js';
import {FACES, backOf, cfg, clothOf, isFun, moving, nextLook, onLook, railOf, setLook, stillOf} from './looks.js';
import {amount, cardText, colourLine, fromBankroll, keys, num, payWords} from './money.js';
import {ownBets} from './prefs.js';
import {askAdd, mayAdd, usualRebuy} from './buyin.js';
import {askLeave, askLine, askSeat, canWatch, comesDouble, flipAgain, flipNamed, gameName, justBroke, lastFlip, nth, rebuyBelow, run as doing, shortName, takeSeat, undrawn} from './panel.js';
import {chipTop as funTop} from './fun.js';
import {midway, mountRound} from './house.js';
import {mountOfc} from './ofc.js';
import {auctioning, mountAuction, wantsBid} from './auction.js';
import {huntable, left, mountDie, setOut, toThrow} from './die.js';
import {mountSides} from './sides.js';
import {mountSee, mountSell, seeWords} from './paysee.js';
import {drawPicks, mountColours, pickLine} from './redblack.js';
import {goes} from './evening.js';
import {mountCall} from './call.js';
import {chances, refused} from './chances.js';
import {mountOver, overText, switched} from './limits.js';
import {mountOuts} from './outs.js';
import {mountPeel, RATIO} from './peel.js';
import {byDice, byNumber as cutPots, countOf, nets, paid, partsWon, rakeOf, rakeShares, tooFew} from './ending.js';
import {gameOf, keyOf as gameKey, passesFrom, passesTo, passWords, recipe, splitOf} from './recipes.js';
import {FIVE, partsHtml, partsOf, partsText} from './parts.js';
import {FOUR, LINES, LINES4, lowOf, lowWords} from './review-worker.js';

const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
const PACE = 1.4 ** .6, TURN = 30e3, EARLY = 350;
const rnd = (a, b) => a + (b - a) * Math.random() ** 1.7; // mostly quick, sometimes slow, like people
// The shell enlarges the page on big screens. Pointer and getBoundingClientRect values are in enlarged pixels, all places here are not.
const buzz = p => { if (navigator.vibrate && navigator.userActivation?.hasBeenActive) navigator.vibrate(p); };

/* ---------- amounts, in chips or in big blinds ---------- */
let bigBlind = 1;
const fmt = n => cfg.unit == 'bb' ? (Math.round(n / bigBlind * 10) / 10).toLocaleString('en-US') + ' BB' : num(n);

/* ---------- motion: springs as linear() easings, always starting from what is on screen ---------- */
function spring(z) {
  const w = z >= 1 ? 9 : 6.4 / z, wd = w * Math.sqrt(Math.max(1e-6, 1 - z * z)), p = [];
  for (let i = 0; i <= 40; i++) {
    const t = i / 40;
    p.push((z >= 1 ? 1 - Math.exp(-w * t) * (1 + w * t) : 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + z * w / wd * Math.sin(wd * t))).toFixed(4));
  }
  p[40] = 1;
  return globalThis.CSS?.supports('transition-timing-function', 'linear(0,1)') ? `linear(${p})` : 'cubic-bezier(.2,.8,.3,1)';
}
const EASE = spring(1), SNAP = spring(.72);
const xf = (x, y, r, s) => `translate(${x}px,${y}px) rotate(${r}deg) scale(${s})`;
function put(el, x, y, r = 0, s = 1) {
  el.getAnimations().forEach(a => a.cancel());
  el.style.transform = xf(x, y, r, s); el.at = [x, y, r, s];
}
// Leaves a running animation alone when it is already on its way to the right place.
function place(el, x, y, r = 0, s = 1) { const a = [x, y, r, s]; if (!el.at || a.some((v, i) => Math.abs(v - el.at[i]) > .01)) put(el, x, y, r, s); }
function mv(el, x, y, {r = 0, s = 1, ms = 460, delay = 0, ease = EASE} = {}) {
  const from = getComputedStyle(el).transform;
  el.getAnimations().forEach(a => { if (!(a instanceof CSSTransition)) a.cancel(); });
  el.style.transform = xf(x, y, r, s); el.at = [x, y, r, s];
  if (calm || document.hidden || from == 'none') return Promise.resolve();
  return el.animate([{transform: from}, {transform: xf(x, y, r, s)}], {duration: ms / PACE, delay: delay / PACE, easing: ease, fill: 'backwards'}).finished.catch(() => {});
}
function roll(el, to, still, ms = 420) {
  const from = el.v ?? to, t0 = performance.now(), id = el.rid = (el.rid || 0) + 1;
  el.v = to;
  if (from == to || still || calm || document.hidden) { el.textContent = fmt(to); return; }
  (function f(t) {
    if (el.rid != id) return;
    const k = Math.max(0, Math.min(1, (t - t0) / ms)), e = 1 - (1 - k) ** 3;
    el.textContent = fmt(from + (to - from) * e);
    if (k < 1) requestAnimationFrame(f);
  })(t0);
}

/* ---------- cards ---------- */
const SHORT = 1.15; // how high a card on the square of sixteen is for its width: .short in table.css, and faces.js
const RANKS = '23456789TJQKA', SUITS = 'shdc', SUIT = {
  s: 'M12 2C9 7 3 10 3 15a4.6 4.6 0 0 0 8 3c0 2-1 3.4-2.4 4h6.800C14 21.400 13 20 13 18a4.600 4.600 0 0 0 8-3c0-5-6-8-9-13z',
  h: 'M12 21.500C5 16 2 12.500 2 8.500A5.300 5.300 0 0 1 12 6a5.300 5.300 0 0 1 10 2.500c0 4-3 7.500-10 13z',
  d: 'M12 1.500L20.500 12 12 22.500 3.500 12z',
  c: 'M12 2a4.700 4.700 0 0 0-4.100 7A4.700 4.700 0 1 0 11 16.600c-.1 2.400-.9 4.400-2.400 5.400h6.800c-1.500-1-2.300-3-2.400-5.400A4.700 4.700 0 1 0 16.100 9 4.700 4.700 0 0 0 12 2z'};
const id = code => RANKS.indexOf(code[0]) * 4 + SUITS.indexOf(code[1]);
/* The two jokers of open-face: a star, one red and one black, the same in every style of cards. No other game has them. */
const STAR = 'M50 0L61.8 33.8 97.6 34.500 69 56.200 79.400 90.500 50 70 20.600 90.500 31 56.200 2.400 34.500 38.200 33.800z';
const joker = (code, short) => `<svg viewBox="0 0 100 ${short ? 115 : 140}" width="100%" height="100%"><path d="${STAR}" fill="var(--${code == 'X1' ? 'h' : 's'})" transform="translate(${short ? '15 24) scale(.7)' : '14 42) scale(.72)'}"/>${short ? '' : '<text x="50" y="25" text-anchor="middle" font-size="19" font-weight="750" letter-spacing="1.500" fill="currentColor">JOKER</text>'}</svg>`;
export function face(el, code) {
  const fan = el.classList.contains('fan'), style = FACES.find(x => x.id == cfg.face), key = [code, style?.id, cfg.deck, fan, el.classList.contains('short')].join();
  el.code = code; if (el.drawn == key) return;
  el.drawn = key;
  const f = el.querySelector('.f'), s = SUIT[code[1]] ? code[1] : 's', r = RANKS.includes(code[0]) ? code[0] : '';
  const own = style && r;
  if (code[0] == 'X') { f.style.color = code == 'X1' ? 'var(--h)' : 'var(--s)'; f.classList.remove('solid'); f.innerHTML = joker(code, el.classList.contains('short')); return; }
  f.style.color = `var(--${s})`; f.classList.toggle('solid', style?.id == 'solid' && !own);
  if (own) f.replaceChildren(style.draw(code, cfg.deck, el.classList.contains('short') ? 'short' : fan));
  else f.innerHTML = `<span class="r${r == 'T' ? ' ten' : ''}">${r == 'T' ? '10' : r}</span><svg class="s1" viewBox="0 0 24 24"><path d="${SUIT[s]}"/></svg>`;
}

/* ---------- hand names, for the hint and for lighting up the winning five ---------- */
function v5(a) {
  const r = a.map(c => c >> 2).sort((x, y) => y - x), n = {};
  r.forEach(x => n[x] = (n[x] || 0) + 1);
  const g = Object.entries(n).map(([k, v]) => [v, +k]).sort((x, y) => y[0] - x[0] || y[1] - x[1]), fl = a.length == 5 && a.every(c => c % 4 == a[0] % 4);
  const st = g.length == 5 && r[0] - r[4] == 4 ? r[0] : g.length == 5 && r[0] == 12 && r[1] == 3 ? 3 : -1;
  const cat = st >= 0 && fl ? 8 : g[0][0] == 4 ? 7 : g[0][0] == 3 && g[1]?.[0] == 2 ? 6 : fl ? 5 : st >= 0 ? 4 : g[0][0] == 3 ? 3 : g[0][0] == 2 && g[1][0] == 2 ? 2 : g[0][0] == 2 ? 1 : 0;
  let k = cat; const t = st >= 0 ? [st] : g.map(x => x[1]);
  for (let i = 0; i < 5; i++) k = k * 13 + (t[i] || 0);
  return {k, cat, t, use: a};
}
function pick(a, n) { return n == 0 ? [[]] : a.length < n ? [] : [...pick(a.slice(1), n - 1).map(p => [a[0], ...p]), ...pick(a.slice(1), n)]; }
const G = game => gameOf(game) || {}; // what the parts of a game say: recipes.js
/* Streets on which everybody picks from their own cards, at the same time. ask: what the line says. mark: said once, for you can pick while the betting runs. all: what it says to who has no part in it. did: told when the last one has. */
const PICK = {discard: {n: 1, go: 'Throw it away', ask: 'Throw one card away', mark: 'the card to throw away', all: 'Everybody throws a card away', did: 'Everybody has thrown a card away'}, split: {all: 'Everybody splits their cards', did: 'Everybody has split their cards'}};
const TWO = {n: 2, go: 'Throw them away', ask: 'Throw two cards away', mark: 'two cards to throw away', all: 'Everybody throws two cards away', did: 'Everybody has thrown two cards away'}, picksOf = (street, game) => street == 'discard' && G(game).discard > 1 ? TWO : PICK[street];
const cutOf = game => G(game).cut || 0, TELL = {2: 'two', 3: 'three', 4: 'four', 5: 'five'};
/** A game in which you split your cards in two hands: how many you pick, for what, what the others are for, and how many you hold. The picked ones come first in the hand. */
function apart(game) {
  const {cut, cards, recipe: r} = G(game); if (!cut) return null;
  const rest = gameKey(recipe({cards: `omaha${cards - cut}`, board: r.board, steps: r.steps.filter(x => x == 'draw'), parts: r.parts.filter(x => x != 'holdem')}));
  return [cut, 'Hold\'em', r.parts.length > 2 && !G(rest).own ? gameName(rest) : 'Omaha', cards];
}
/** What everybody has to pick once in this game, other than for a draw or a pass. soon: before the flop already. */
function taskOf(game) {
  const L = apart(game); if (!L) return G(game).discard ? picksOf('discard', game) : null;
  const [n, what] = L; return {n, go: 'Split them', ask: `Pick ${TELL[n]} for ${what}`, mark: `${TELL[n]} cards for ${what}`, soon: true};
}
/* Passing: how many cards everybody passes on which street. To whom: passesTo in recipes.js. There everybody chooses at the same time, so it is nobody's turn. */
const PASS = {'first pass': 3, 'second pass': 2, 'third pass': 1}, AHEAD = {preflop: 'first pass', flop: 'second pass', corners: 'second pass', turn: 'third pass', edges: 'third pass', sides: 'third pass'};
const noCards = street => street == 'draw' || street in PICK || street in PASS, choosing = h => !!h && (noCards(h.street) || auctioning(h));
/* Split pots, in two to five equal parts, named as in wins[].half. draw: the best five you hold. points: what those add up to, and few: the fewest win. bacc and blackjack: what the three cards are worth that
   the best Omaha hand leaves over. Cards speak: if several pairs make that Omaha hand, the best of these counts. value: below 0 is bust. splitOf in recipes.js says which game has which. */
const PART = {omaha: 'Omaha', draw: 'Draw', bacc: 'Bacc', blackjack: 'Blackjack', holdem: 'Hold\'em', points: 'Points', few: 'Low', high: 'High', low: 'Low'}; // FIVE (parts.js): parts for the five you hold, whatever the board. Every game with one has a draw or passes. On two boards they are told once
/** What a game is made of, for call.js: the difference to the one before is found in this. */
const factsOf = h => { const x = G(h.game); return {cards: h.players[0]?.cards.length || 0, board: squared(h.game), parts: x.split || [x.omaha ? 'omaha' : 'holdem'],
  acts: [x.cut && 'split', x.discard && 'discard', x.pass && 'pass', x.team && 'team', x.draw && 'draw', h.auction && 'bid', h.dice && 'dice'].filter(Boolean)}; };
const named = (part, game) => part == 'points' && splitOf(game).includes('few') ? 'High' : part == 'draw' && !G(game).draw ? 'Five' : PART[part]; // with both the most and the fewest; and the five you hold where nobody draws
const face10 = c => (c >> 2) == 12 ? 11 : Math.min(10, (c >> 2) + 2);
const VALUE = {
  points: L => L.reduce((n, c) => n + ((c >> 2) < 9 ? face10(c) : +((c >> 2) == 12)), 0),
  few: L => 99 - VALUE.points(L), // the fewest is the highest
  bacc: L => L.reduce((n, c) => n + face10(c) % 10, 0) % 10,
  blackjack(L) { let n = L.reduce((n, c) => n + face10(c), 0), a = L.filter(c => face10(c) == 11).length; while (n > 21 && a--) n -= 10; return n > 21 ? -1 : n; },
};
/** A player's hand for one part of the pot: {k, use}, a bigger k wins. Null while there is none. */
function partHand(part, game, hole, board, whole = true) {
  const value = VALUE[part], cut = whole && cutOf(game);
  if (cut) return part == 'holdem' ? best(game, hole.slice(0, cut), board, true) : partHand(part, game, hole.slice(cut), board, false); // the rest are a whole hand of their own
  const h = hole.map(id); if (FIVE.includes(part)) return h.length < (value ? 4 : 5) ? null : value ? {k: value(h), use: h} : pick(h, 5).map(v5).reduce((m, v) => !m || v.k > m.k ? v : m, null);
  if (part == 'low') return lowest(h, board.map(id));
  const o = best(game, hole, board); if (!value || !o) return o;
  let d = null;
  for (const pair of pick(h, 2)) {
    const cs = pair.map(i => hole[h.indexOf(i)]); if (best(game, cs, board).k != o.k) continue;
    const use = h.filter(c => !pair.includes(c)), k = value(use); if (!d || k > d.k) d = {k, use};
  }
  return d;
}
/** The best low of eight or better, with exactly two of the hand and three of the board: more is better, as for all parts. Null: there is none. */
function lowest(h, b) {
  const n = lowOf(h.map(c => c >> 2), b.map(c => c >> 2)); if (!n) return null;
  const has = c => n >> ((c >> 2) + 1) % 13 & 1, own = L => [...new Map(L.filter(c => (c >> 2 == 12 || c >> 2 < 7) && has(c)).map(c => [c >> 2, c])).values()];
  const two = pick(own(h), 2).find(x => pick(own(b), 3).some(y => new Set([...x, ...y].map(c => c >> 2)).size == 5)), three = pick(own(b), 3).find(y => new Set([...two, ...y].map(c => c >> 2)).size == 5);
  return {k: 256 - n, use: [...two, ...three], low: n};
}
const KINDS = ['high card', 'pair', 'two pair', 'three of a kind', 'straight', 'flush', 'full house', 'four of a kind', 'straight flush'];
const partWord = (part, v) => part == 'low' ? lowWords(v.low) : part == 'few' ? partWord('points', {k: 99 - v.k}) : VALUE[part] ? part == 'points' ? v.k + (v.k == 1 ? ' point' : ' points') : v.k < 0 ? 'bust' : String(v.k) : say(v).toLowerCase();
/* Tic Tac Tomaha: the board is a square of three by three, and a hand is two of your own and the three of one line. SQUARE: column and row of each
   card in dealing order (corners, edges, centre). LINES: rows, columns and diagonals, as places in that order. Tic Tac Tesseract has sixteen, four by four,
   and a line is any three neighbours: FOUR and LINES4. squared: how many cards to a side, 0 for a board in a row. */
const SQUARE = [[0, 0], [2, 0], [0, 2], [2, 2], [1, 0], [0, 1], [2, 1], [1, 2], [1, 1]];
const squared = game => G(game).side || 0, linesOf = game => squared(game) == 4 ? LINES4 : LINES, double = h => !!h?.double, SIDES = h => squared(h.game) ? ['left', 'right'] : ['top', 'bottom'], full = game => squared(game) ** 2 || 5; // full: cards of a whole board. double: two boards from the start
/** Hold'em with one card or more than two: a dice bomb. The best five of all your cards and the board count then. */
const byNumber = (game, n) => n > 0 && n != 2 && !!gameOf(game) && G(game).cards == 2 && !G(game).team;
/** Best hand from codes. Omaha plays exactly two of your own, and so does every hand on a square. two: the cards are the two for Hold'em, in a game that has Omaha as well. Null when there is nothing to name yet. */
function best(game, hole, board, two = false) {
  const h = hole.map(id), b = board.map(id), any = byNumber(game, h.length);
  if (b.length < 3 || h.length < 2 && !any) return null;
  const lines = linesOf(game).filter(L => L.every(i => i < b.length)); if (squared(game) && !lines.length) return null;
  const all = any ? pick([...h, ...b], Math.min(5, h.length + b.length)) /* one card on the flop makes four */ : squared(game) ? pick(h, 2).flatMap(x => lines.map(L => [...x, ...L.map(i => b[i])])) : !gameOf(game) ? [] : G(game).omaha && !two ? pick(h, 2).flatMap(x => pick(b, 3).map(y => [...x, ...y])) : pick(h, 2).flatMap(x => pick([...x, ...b], 5));
  return all.map(v5).reduce((m, v) => !m || v.k > m.k ? v : m, null);
}
/** On the square, what a hand is worth whatever still comes. With only the centre missing: the worst that any of `rest`, the cards nobody has seen, can leave of it.
 *  Before that: what the open cards of one line already make with two of your own. null: nothing yet. */
function sure(part, game, hole, board, rest) {
  if (FIVE.includes(part) || board.length == full(game)) return partHand(part, game, hole, board);
  if (board.length == full(game) - 1) return rest.map(c => partHand(part, game, hole, [...board, c])).reduce((m, v) => !v || m && m.k <= v.k ? m : v, null);
  if (part != 'omaha') return null;
  const b = board.map(id), known = linesOf(game).map(L => L.filter(i => i < b.length)).filter(L => L.length > (squared(game) == 4 ? 0 : 1)); // on sixteen no line has two corners
  return pick(hole.map(id), 2).flatMap(x => known.map(L => v5([...x, ...L.map(i => b[i])]))).reduce((m, v) => !m || v.k > m.k ? v : m, null);
}
/** The line of the square that a hand uses, as places. A card that is not out yet does not count. */
function lineOf(use, board, lines = LINES) {
  const b = board.map(id), n = b.filter(c => use.includes(c)).length;
  return lines.find(L => { const out = L.filter(i => i < b.length); return n > 1 && out.length == n && out.every(i => use.includes(b[i])); });
}
/** The order in which a made hand is read: what counts most first. */
function inOrder(use) {
  const n = c => use.filter(x => x >> 2 == c >> 2).length, low = use.length == 5 && v5(use).cat % 4 == 0 && v5(use).t[0] == 3 && v5(use).cat, rank = c => low && c >> 2 == 12 ? -1 : c >> 2; // an ace below a two
  return [...use].sort((a, b) => n(b) - n(a) || rank(b) - rank(a) || a % 4 - b % 4);
}
const W = ['Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Jack', 'Queen', 'King', 'Ace'];
const pl = i => W[i] == 'Six' ? 'Sixes' : W[i] + 's';
function say(v) {
  const t = v.t;
  return [W[t[0]] + ' high', 'Pair of ' + pl(t[0]).toLowerCase(), pl(t[0]) + ' and ' + pl(t[1]).toLowerCase(), 'Three ' + pl(t[0]).toLowerCase(),
    W[t[0]] + ' high straight', W[t[0]] + ' high flush', pl(t[0]) + ' full of ' + pl(t[1]).toLowerCase(), 'Four ' + pl(t[0]).toLowerCase(),
    t[0] == 12 ? 'Royal flush' : 'Straight flush'][v.cat];
}

/* ---------- chips: after the tournament chips at the Lodge ---------- */
// One colour in two tones, four blades sweeping round a black centre, white spades. No figures: the amount beside them says it. Value, light, dark.
export const KS = [[5000, '#2f9e55', '#1d7038'], [1000, '#232326', '#77747a'], [500, '#7b35a0', '#4f1c73'], [100, '#e07a22', '#b4540f'], [25, '#e9b22c', '#c98a12'], [5, '#d8262c', '#98131b'], [1, '#2391d6', '#1857a6']];
export function chipTop(k, R, rot, small, set = cfg.chips) {
  if (isFun('chips', set)) return funTop(k, R, rot, small, set);
  if (set != 'lodge') return plainTop(k, R, rot, small, set);
  const at = (q, a) => `${(R * q * Math.sin(a * Math.PI / 180)).toFixed(2)} ${(-R * q * Math.cos(a * Math.PI / 180)).toFixed(2)}`;
  const spade = (t, z) => `<path d="${SUIT.s}" fill="#fff" transform="${t} scale(${(R * z).toFixed(3)}) translate(-12 -12)"/>`;
  let o = `<circle r="${R}" fill="${k[1]}"/>`;
  for (let a = rot; a < rot + 360; a += 90) o += `<path d="M${at(.6, a)}L${at(1, a + 53)}A${R} ${R} 0 0 1 ${at(1, a + 82)}Q${at(.74, a + 66)} ${at(.6, a + 44)}Z" fill="${k[2]}"/>`;
  o += `<circle r="${R * .62}" fill="${k[2]}"/><circle r="${R * (small ? .5 : .46)}" fill="#17171a"/>` + spade('', small ? .034 : .026);
  if (!small) for (let a = rot + 22; a < rot + 360; a += 90) o += spade(`rotate(${a}) translate(0 ${(-R * .815).toFixed(2)})`, .013);
  return o + `<circle r="${R * .985}" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="${R * .03}"/>`;
}
// The other sets: pressed clay with spots on its edge, wide blocks, and one plain colour. The value has the same colour in all of them; only the spots are another.
const SPOT = {5000: '#f3d65a', 1000: '#e9e3d2', 500: '#f0a63c', 100: '#f7efdc', 25: '#1d6b48', 5: '#f2e6c8', 1: '#f2e6c8'};
function plainTop(k, R, rot, small, set) {
  const c = r => (R * r).toFixed(2), cut = (n, wide, from, col) => `<circle r="${c((1 + from) / 2)}" fill="none" stroke="${col}" stroke-width="${c(1 - from)}" stroke-dasharray="${(Math.PI * R * (1 + from) * wide / n).toFixed(3)} ${(Math.PI * R * (1 + from) * (1 - wide) / n).toFixed(3)}" transform="rotate(${rot})"/>`;
  let o = `<circle r="${R}" fill="${k[1]}"/>`;
  if (set == 'clay') o += cut(small ? 6 : 8, .36, .68, SPOT[k[0]]) + `<circle r="${c(.6)}" fill="#f1ead9"/><circle r="${c(small ? .36 : .5)}" fill="${small ? k[1] : 'none'}" stroke="${k[1]}" stroke-width="${small ? 0 : c(.05)}"/>` + (small ? '' : `<path d="${SUIT.s}" fill="${k[1]}" transform="scale(${(R * .024).toFixed(3)}) translate(-12 -12)"/>`);
  if (set == 'block') o += cut(3, .42, .56, SPOT[k[0]]) + `<circle r="${c(.56)}" fill="${k[2]}"/><circle r="${c(small ? .4 : .46)}" fill="${k[1]}"/>`;
  if (set == 'plain') o += `<circle r="${c(.66)}" fill="none" stroke="#fff" stroke-opacity=".85" stroke-width="${c(small ? .13 : .07)}"/>`;
  return o + `<circle r="${c(.985)}" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="${c(.03)}"/>`;
}
/** The chips that make n, biggest first, at most max. tall: at least so many, with the last ones changed into smaller. */
function chipsFor(n, max, tall = 1) {
  const L = []; let r = n;
  for (const k of KS) while (r >= k[0] && L.length < max) { L.push(k); r -= k[0]; }
  while (L.length && L.length < tall && L.at(-1) != KS.at(-1)) { const [v] = L.at(-1), k = KS[KS.indexOf(L.pop()) + 1]; for (let r = v; r >= k[0] && L.length < tall; r -= k[0]) L.push(k); }
  return L.length ? L : [KS.at(-1)];
}
/** How high a pile is: one chip for a big blind, 5 for 15 of them, 7 for 90. */
const height = (n, big) => Math.max(1, Math.min(big ? 10 : 8, 1 + Math.round(.9 * Math.log2(Math.max(1, n / (bigBlind || 1))))));
// A bet is one neat pile, biggest at the bottom, seen from just off straight above.
function chipSvg(L, big) {
  const r = big ? 17 : 9, t = big ? 3.4 : 2, up = (L.length - 1) * t, w = 2 * r + 6, h = 2 * r + up + 8;
  return [`<svg viewBox="${-w / 2} ${-r - up - 3} ${w} ${h}" width="${w}" height="${h}"><circle r="${r + 1}" cx="1" cy="3.2" fill-opacity=".3"/>`
    + L.map((k, i) => `<g transform="translate(${[0, .7, -.5, .4, -.3][i % 5]} ${-i * t})"><circle r="${r}" cy="${t * .7}" fill="${k[2]}"/><circle r="${r}" cy="${t * .7}" fill-opacity=".45"/>${chipTop(k, r, 12 + (i * 52 + k[0]) % 90, !big)}</g>`).join('') + '</svg>', 2 * r];
}

/** For the hand history: the back picked in the settings, and one chip. */
const node = svg => { const e = document.createElement('template'); e.innerHTML = svg; return e.content.firstChild; };
export const art = {back: () => node(backOf(cfg.pat, true)), chip: n => node(chipSvg(chipsFor(n, 1), false)[0])};

const HTML = `
<div class="stage"><div class="felt"><div class="rail"></div><div class="cloth"></div></div><div class="mark at" aria-hidden="true"><span></span></div><div class="mark at" aria-hidden="true"><span></span></div>
  <div class="pot at"></div><div class="betson at" aria-hidden="true" hidden></div><div class="msg at"><span></span></div><div class="dealer at">D</div><div class="strike at"><i></i></div><div class="strike at over"><i></i></div>
  <div class="dice at" aria-hidden="true"><div></div><div></div><i></i></div></div>
<div class="later"><button type="button" aria-pressed="false" hidden><i></i><span>Sit out next hand</span><kbd>⇧O</kbd></button><button type="button" class="mine" hidden><span aria-live="polite"></span><u>Undo</u></button><button type="button" class="owed" hidden><span aria-live="polite"></span><u>OK</u></button><button type="button" class="add" hidden>Add chips<kbd>⇧B</kbd></button></div>
<div class="made"></div>
<div class="pills"><button class="join" hidden><span></span><kbd>1</kbd></button><button class="pass" hidden>Not this one<kbd>2</kbd></button><button class="unflip" hidden><span></span><kbd>2</kbd></button><button class="letflip" title="They may flip without a majority, and you are not in it" hidden>Let them flip<kbd>3</kbd></button><button class="dr" hidden><span></span><kbd>C</kbd></button><button class="dn" hidden>Face down<kbd>D</kbd></button><button class="keep" hidden>Keep it<kbd>1</kbd></button><button class="swap" hidden>Swap, face down<kbd>2</kbd></button><button class="once" hidden>Run it once<kbd>1</kbd></button><button class="twice" hidden>Run it twice<kbd>2</kbd></button><button class="peelit" hidden>Peel the river<kbd>Z</kbd></button><span class="bends" hidden></span><button class="sell" hidden><span></span><kbd>C</kbd></button><button class="nosell" hidden>No<kbd>F</kbd></button><button class="buy" hidden><span></span><kbd>1</kbd></button><button class="much" hidden>Other amount<kbd>2</kbd></button><button class="show" hidden><span>Show cards</span><kbd>\u21e7C</kbd></button><button class="rabbit" hidden>Rabbit hunt<kbd>R</kbd></button><button class="again" hidden><span></span></button><button class="sit" hidden><span></span><kbd>⇧O</kbd></button><button class="only" hidden>Leave the seat and watch</button><button class="seatme" hidden><small></small><span></span><kbd>1</kbd></button><button class="unwatch" hidden><span></span><kbd>2</kbd></button></div>
<div class="choose"></div>
<section class="bar wait" aria-label="Your action">
  <button class="rollit" hidden>Roll for it<kbd>O</kbd></button>
  <div class="mix"><button class="a back">Back</button><div class="odds" role="slider" tabindex="0" aria-label="Chance to call" aria-valuemin="5" aria-valuemax="95"><div>Call<b></b></div><div>Fold<b></b></div><u></u></div><button class="a throw">Roll</button></div>
  <div class="size"><div class="pre"></div><div class="slide"><div class="track" role="slider" tabindex="0" aria-label="Bet size"><i></i><u></u><div class="knob"></div></div><button class="amount" aria-label="Type an exact amount"></button></div></div>
  <div class="adv" role="group" aria-label="Decide in advance"><button data-a="fold"><i></i><span></span><kbd>F</kbd></button><button data-a="call"><i></i><span></span><kbd>C</kbd></button><button data-a="any"><i></i><span>Call any</span><kbd>Y</kbd></button></div>
  <div class="go"><button class="a shut">Back</button><button class="a fold"><span>Fold</span><kbd>F</kbd></button><button class="a call"><span>Check</span><kbd>C</kbd></button><button class="a raise"><span>Raise</span><kbd>R</kbd></button></div>
</section>
<dialog class="type"><form method="dialog"><h2>Exact amount</h2><input class="exact" inputmode="decimal" autocomplete="off" aria-label="Total bet"><button class="big">Set</button></form></dialog>
<button class="tosee" hidden>Pay to see a card</button><button class="tosee flop" hidden>Red or black flop</button><div class="live" aria-live="polite"></div>`;

/**
 * send(type, fields). bend(hand, at): how you hold the river. now(): the server's time. idle(): called when everything there was to play has been played.
 * update(state, {fresh}): every state in order. fresh: drawn at once, without replay. busy(), hurry(k), note(text): for sync.js.
 * mute(): for the shell's own button.
 */
export function mountTable(root, {send, bend = () => {}, now: serverNow, idle = () => {}, rules = () => {}}) {
  const bye = new AbortController(), on = (el, type, f, o = {}) => el.addEventListener(type, f, {signal: bye.signal, ...o});
  root.classList.add('ptable'); root.innerHTML = HTML;
  // A page zoomed by accident is hard to use here. Once it is zoomed anyway (app.js puts the class on), two fingers must bring it back.
  on(root, 'gesturestart', e => { if (!document.documentElement.classList.contains('zoomed')) e.preventDefault(); }, {passive: false});
  const $ = q => root.querySelector(q), stage = $('.stage'), bar = $('.bar'), btn = $('.dealer'), potEl = $('.pot'), msg = $('.msg'), track = $('.track');
  const B = {fold: $('.a.fold'), call: $('.a.call'), raise: $('.a.raise')};
  let S = null, H = null, house = null, ofc = null, auction = null; // ofc: a hand of open-face, see ofc.js. house: a round with a player as the bank, see house.js
  let shrink = 1;
  /* Who has which colour stands small where the flop will lie, until it does. A pick made just now is said once. */
  const picks = () => S?.hand && !S.hand.done && !auctioning(S.hand) && S.red_black_picks || [], picksEl = $('.betson');
  let picksDrawn = '', betsTold = []; // betsTold: those in the words that stand there now
  const picksAt = () => { picksEl.style.width = 5 * g.bw + 4 * (g.big ? 9 : 5) + 'px'; put(picksEl, g.cx, g.board); picksDrawn = ''; showPicks(); };
  function showPicks() {
    const L = picks(), key = JSON.stringify(L);
    if (!L.length && msg.t && msg.hint == 'picks') baseNote(); // the flop comes
    if (key == picksDrawn || L.length && queue && picksEl.hidden) return; // a new hand: once the cards are dealt
    picksDrawn = key; picksEl.hidden = !L.length; if (L.length) drawPicks(picksEl, L, S.you.id);
  }
  const zoom = () => (+getComputedStyle(document.documentElement).getPropertyValue('--zoom') || 1) * shrink; // from the stage's own units to the screen's

  /* ---------- how it looks. The controls are in the panel's settings ---------- */
  const stopLooking = onLook(k => {
    if (k == 'face' || k == 'deck') root.querySelectorAll('.card').forEach(c => c.code && face(c, c.code));
    if (k == 'pat' || k == 'back') rebacks();
    if (k == 'cloth' || k == 'felt' || k == 'rail' || k == 'moving') { if (k == 'moving' || k == 'cloth') wake = true; recloth(); wake &&= moving(); }
    if (k == 'chips') { knob(); root.querySelectorAll('.chips').forEach(e => e.a && fill(e, e.n)); }
    if (k == 'unit') units();
    if (k == 'bets' && turn && L().raise && !bidding()) { sizing(); setVal(val); }
    if (k == 'odds') { noOdds(); odds(); }
    lefty(); if (k == 'left' && g && btnSeat != null) put(btn, ...buttonAt(P[btnSeat].i));
  });
  const lefty = () => root.classList.toggle('lefty', cfg.left && innerWidth < 900); // only where thumbs press
  const knob = () => { $('.knob').innerHTML = `<svg viewBox="-18 -18 36 36">${chipTop(KS[5], 18, 12)}</svg>`; };
  let clothKey = '', wake = false, shown = null; // wake: somebody has just chosen a table that moves, or turned moving on: it shows so at once
  function recloth() {
    const f = $('.felt'), c = $('.cloth'), w = f.offsetWidth, h = f.offsetHeight, close = !!square && !g.big, key = [cfg.cloth, cfg.felt, cfg.rail, w, h, close, moving()].join();
    if (!w || key == clothKey) return; clothKey = key;
    if (moving() && [...f.querySelectorAll('.life>div,.cloth>div')].some(e => e.getAnimations().length)) wake = true; // another size: it goes on moving
    const o = clothOf(w, h, cfg.cloth, false, cfg.felt, close); c.classList.toggle('own', o.own); c.innerHTML = o.svg; $('.rail').innerHTML = railOf(w, h);
    const clear = () => root.querySelectorAll('.life,.rest').forEach(e => e.remove());
    stir = null; clear(); const e = document.createElement('div'); e.className = 'rest'; if (e.innerHTML = stillOf(w, h)) c.after(e);
    if (moving()) import('./moves.js').then(m => { if (clothKey == key) { clear(); stir = m.lay(f, cfg.cloth, w, h); if (wake) { wake = false; stir(); again(); } } }, () => { /* without the file it stays still */ });
  }
  /** On a phone the settings cover most of the table: it stirs once more when they close. */
  function again() {
    const panel = document.querySelector('#panel.open'); shown?.disconnect(); if (!panel) return;
    shown = new MutationObserver(() => { if (!panel.classList.contains('open')) { shown.disconnect(); stir?.(); } }); shown.observe(panel, {attributeFilter: ['class']});
  }
  let stir = null; // moves what lives at the edge, once with every deal. Only with Moving tables on
  root.querySelectorAll('dialog').forEach(d => d.onclick = e => { if (e.target == d) d.close(); });
  function mute() { setLook('mute', !cfg.mute); note(cfg.mute ? 'Sound off' : 'Sound on'); return cfg.mute; }
  function toggle(q) { const d = $(q), o = d.open; root.querySelectorAll('dialog[open]').forEach(x => x.close()); if (!o) d.showModal(); }

  /* ---------- places. Slot 0 is always the viewer, at the bottom. For somebody who watches it is empty: there the first seat has slot 6, the same place for
     somebody else, with small cards like all the others ---------- */
  const P = Array.from({length: 6}, (_, seat) => {
    const e = document.createElement('div'); e.className = 'seat at empty';
    e.innerHTML = '<div class="ring"></div><div class="plate"><div class="n"></div><div class="st"></div></div><div class="pips" aria-hidden="true"></div><div class="tag"></div><div class="under"><div class="drew"></div><div class="net"></div></div><div class="side"></div><div class="debt bk"></div>';
    stage.append(e); e.querySelector('.plate').onclick = () => { if (e.classList.contains('adds')) askAdd(send, () => S); };
    return {seat, i: seat, el: e, st: e.querySelector('.st'), nm: e.querySelector('.n'), ring: e.querySelector('.ring'), tag: e.querySelector('.tag'), dw: e.querySelector('.drew'), net: e.querySelector('.net'), pt: e.querySelector('.pips'), sd: e.querySelector('.side'), dt: e.querySelector('.debt'), cut: 0, name: '', stack: 0, bet: 0, ce: [], chips: null};
  });
  const slots = [...FOUR, 0, 0].map(() => { const e = document.createElement('div'); e.className = 'slot at'; stage.append(e); return e; }); // where the square's cards will lie
  let square = 0, duo = false, wide = 0, tells = 0 /* lines on a phone that say what the pot is split into */, bEl = [], rEl = [], pot = 0, // wide: how many of your cards there are beyond five, beside a square. square: the board is one, of so many cards to a side. duo: two squares of nine side by side. rEl: the board cards of a rabbit hunt, after the real ones
     g = geo();
  const nobody = {seat: null, i: 0, ce: [], chips: null};
  const me = () => P[S.you.seat] || nobody; // nobody: you watch
  /* The name of the game is printed on the cloth, where no card, bet or word ever lies: above the pot on a phone, on both sides of the board on a big screen.
     Another game than the one before stands out for its first hand, see call.js. */
  const marks = [...root.querySelectorAll('.mark')];
  /* The bounty card stands with the name: a word and a card smaller than any that is dealt. */
  const wanted = document.createElement('button'); wanted.type = 'button'; wanted.className = 'wanted at off'; wanted.tabIndex = -1; stage.append(wanted);
  const wantedWords = () => `Win with ${cardText(H.bounty_card)} in your hand: ${fmt(S.table.bounty_card)} from each, or your part of it`;
  wanted.onclick = () => note(wantedWords(), 3600);
  function want() {
    const code = H?.bounty_card || '', only = !!square && !g.big; wanted.classList.toggle('off', !code);
    marks[0].classList.toggle('away', only && !!code && !marks[0].classList.contains('made-of')); wanted.classList.toggle('alone', only); // beside a square on a phone there is room for one of the two, and the name is at the top of the page too
    if (!code) return;
    if (wanted.code != code || wanted.hand != H.hand) {
      const fresh = wanted.hand && wanted.hand != H.hand && !document.hidden; wanted.code = code; wanted.hand = H.hand;
      wanted.innerHTML = `<i>Bounty</i> <b>${code[0] == 'T' ? '10' : code[0]}<svg viewBox="0 0 24 24"><path d="${SUIT[code[1]]}"/></svg></b>`; wanted.lastChild.style.color = `var(--${code[1]})`;
      if (fresh) wanted.animate([{opacity: 0}, {opacity: 1}], {duration: calm ? 0 : 500});
    }
    wanted.title = wantedWords(); wanted.setAttribute('aria-label', wanted.title);
    layParts(); const by = square && g.big ? marks[1] : marks[0], [x, y] = by == marks[1] ? by.at : g.marks[0] /* the squid lies between the left name and the pot there */; put(wanted, x, only || !g.big && marks[0].classList.contains('made-of') && !rows2() ? y : y + by.firstChild.offsetHeight / 2 + (g.big ? 17 : 13));
  }
  function print() {
    printName(); want(); cover();
  }
  /** Two rows of cards on a phone: below them is your own bet, so the words stand where the name does in other games. */
  const rows2 = () => !g?.big && !!H && double(H) && !squared(H.game);
  const oneLine = p => rows2() || !g?.big && !squared(H.game) && p.pot.join(' + ').length > 30 && p.pot.join(' + ').length < 41; // a second line would lie under your bet
  const madeOf = () => {
    const p = !H || S.house || H.by_dice || !g?.big && squared(H.game) && double(H) /* the cards come before the words, and the name is at the top of the page */ ? null : partsOf(H.game, {double: double(H), dice: !!H.dice});
    if (p && (squared(H.game) || !g?.big && double(H))) p.acts = p.acts.filter(x => !/boards?$/.test(x)); // the cards and the bets need that line, and two boards are plain to see
    if (p && rows2()) { p.acts = []; p.pot = p.pot.map(x => x.replace(' points', '')); } // one line. The rules say the rest
    if (p && oneLine(p)) { p.acts = []; p.pot = p.pot.map(x => x.replace(' hand', '')); if (rows2() && p.pot.join(' + ').length > 38) return null; } // then only the name, which fits
    return p;
  };
  let printed = '';
  function printName() {
    const h = H || S.house || S.ofc, t = h?.by_dice && h.by_dice.kind != 'pay' ? 'Dice bomb' + (h.double ? ' ×2' : '') : h ? shortName(h.game, h.double) : undrawn(S.table) ? shortName('random') : shortName(S.table.game, comesDouble(S.table, S.table.game)); const say = madeOf(), key = [t, !!g?.big, say && partsText(say)].join('|'); if (key == printed) return; printed = key;
    for (const m of marks) {
      // The page has the name at the top, and a wide table on the left: where it would stand once more, the felt says what the pot is split into.
      const parts = say && (!g?.big || m == marks[1]); m.classList.toggle('made-of', !!parts); m.classList.toggle('above', !!parts && oneLine(say)); if (parts) { m.firstChild.outerHTML = partsHtml(say); m.classList.remove('lines', 'long', 'vast', 'word'); m.style.setProperty('--fit', 1); continue; } if (m.firstChild.firstElementChild) m.firstChild.replaceChildren();
      m.firstChild.textContent = g?.big || /^SOHE \w{8}/.test(t) ? t.replace(' ×', '\u00a0×') : t /* the sign stays with the last word */; m.classList.toggle('lines', /^SOHE \w{8}/.test(t) || !squared((h || S.table).game) && t.length > 14 && t.includes(' ')); m.classList.toggle('long', t.length > 11); m.classList.toggle('vast', t.length > 16); m.classList.toggle('word', t.split(' ').some(x => x.length > 9)); m.style.setProperty('--fit', Math.min(1, 16 / t.length)) /* 24 letters at most: what people call their own games */; }
    layParts(); info.setAttribute('aria-label', 'Rules of this game' + (say ? '. ' + partsText(say) : ''));
  }
  /* The rules, one press away: a small i right of the first name, where that leaves room. Else the page has it beside the name at the top. */
  const info = document.createElement('button'); info.type = 'button'; info.className = 'info at'; info.tabIndex = -1; info.title = 'Rules (W)'; info.setAttribute('aria-label', 'Rules of this game'); info.append(document.createElement('i')); info.firstChild.textContent = 'i'; info.onclick = e => { if (e.detail) info.blur(); rules(); }; /* pressed, not by a key: no frame round it afterwards */ stage.append(info);
  marks.forEach(m => { m.onclick = e => { if (e.target.closest('.made-of b')) rules(); }; }); // what it says is explained there
  function inform() {
    const m = marks[0], half = m.firstChild.offsetWidth / 2, [x, y] = m.at || [0, 0], edge = !g.big ? square ? 0 : g.cx + g.felt[2] / 2 - 58 : square ? g.cx - g.half - 6 : g.cx - g.bw * 2.5 - 24; // a phone: the cards and bets of the seat on the right. Else the board
    const fits = !(m.classList.contains('made-of') && !g.big) /* a press on the parts does it */ && zoom() > .8 /* else it is too small to press */ && !m.hidden && half && m.style.visibility != 'hidden' && !m.classList.contains('covered') && !root.classList.contains('auction') && x + half + 24 <= edge; info.hidden = !fits; root.classList.toggle('noinfo', !fits); if (fits) put(info, x + half + 15, y);
  }
  function geo() {
    // Too low for what lies on it, as in a low window: the table gets smaller as a whole, so nothing runs into anything else.
    const big = root.clientWidth >= 900; root.classList.toggle('large', big); lefty();
    stage.style.zoom = shrink = 1; shrink = Math.min(1, (stage.clientHeight || 500) / (big ? 500 : 460)); stage.style.zoom = shrink; stage.style.setProperty('--small', Math.max(.6, Math.min(1, zoom())));
    const box = stage.getBoundingClientRect(), w = box.width / zoom(), full = box.height / zoom(), cx = w / 2;
    let o;
    if (!big) { // a phone: an upright oval with little on it. Rows are set from the top, and spare height is shared out between them
      const tw = Math.min(w - 84, full * .6), h = Math.min(full, tw * 2 + 20), y0 = (full - h) / 2, e = h - 532, L = cx - tw / 2, R = cx + tw / 2;
      const up = y0 + 150 + .2 * e, low = y0 + 348 + (e < 0 ? .42 : .68) * e, hero = y0 + h - 26, board = y0 + 250 + .42 * e, hw = Math.min(74, 66 + e * (e < 0 ? .5 : .1)), bw = Math.min(50, (tw - 60) / 5);
      o = {h: full, hw, bw, sw: 26, seats: [[cx, hero], [L, low], [L, up], [cx, y0 + 44], [R, up], [R, low]], board, pot: board - bw * .7 - 17, msg: board + bw * .7 + 18, marks: [[cx, y0 + 130 + (e < 0 ? .16 : .2) * e]], hero: hero - 14 - hw * .7, felt: [L, y0 + 24, tw, h - 56]};
    } else { // beside the open panel the table may use more of the width, and gets rounder rather than too low for what is on it
      const tw = Math.min(Math.max(w * .7, Math.min(w - 150, 860)), 1000, full * 2.1), h = Math.min(full * .96, Math.max(tw * .6, 530)), oy = (full - h) / 2, hw = Math.min(88, h * .148), bw = Math.min(74, h * .124), board = oy + h * .42;
      const seats = [[.5, .94], [.05, .62], [.2, .13], [.5, .08], [.8, .13], [.95, .62]].map(([a, b]) => [cx + (a - .5) * tw * 1.02, oy + b * h]);
      const out = (bw * 2.5 + 22 + tw * .43) / 2;
      o = {h, hw, bw, sw: 38, marks: [[cx - out, oy + h * .39], [cx + out, oy + h * .39]], seats, board, pot: board - bw * .7 - 25, msg: board + bw * .7 + 26, hero: oy + h * .94 - 19 - hw * .7, felt: [cx - tw / 2, oy + h * .055, tw, h * .86]};
    }
    Object.assign(o, {w, big, cx, top: box.top / zoom()});
    // Bets sit just in front of each plate, on its open side.
    o.bets = o.seats.map(([x, y], i) => {
      const d = Math.sign(cx - x);
      if (!big) return i == 0 ? [x - 17, Math.min(o.hero - o.hw * .7 - 22, o.seats[1][1] - 22)] : i == 3 ? [x - 17, y + 42] : [x + d * 52, y];
      return i == 0 ? [x, o.hero - o.hw * .7 - 39] : i == 3 ? [x, y + 56] : i == 1 || i == 5 ? [x + d * 92, y + 2] : [x + d * 26, y + 56];
    });
    o.seats.push(o.seats[0]); o.bets.push([big ? cx : cx - 17, o.seats[0][1] - (big ? 118 : tells ? 80 : 86)]);
    o.px = o.mx = o.hx = cx; // hx: the middle of your own cards
    if (square) {
      // The square takes the middle, as big as fits: bets make way for it, the pot stands on its left, the name on its right. On a big screen the result has the right side.
      if (big) o.bets[0] = [cx - o.hw * 1.35 - 114 - wide * 6, o.hero]; else for (const i of [2, 4]) o.bets[i][1] -= 25;
      const fan = wide * 13, four = square == 4 || duo, gap = o.gap = big ? four ? 5 : 7 : four ? 3 : 4, up = duo && big ? Math.max(o.bets[3][1] + 24, o.bets[2][1] + 14) : o.bets[big ? 3 : 2][1] + (big ? 24 : 13), low = big ? o.hero - o.hw * .7 - 16 : o.bets[0][1] - 13 - (tells && tells * 15 + 6);
      // Four in a column are cards cut short, and on a phone the hands that open at the sides need their room.
      const mid = duo ? big ? 26 : o.felt[2] > 450 ? 24 : 10 : 0; // mid: between two squares. On a phone those lie between the hands that open at the sides above and below them
      const fits = duo ? to => big ? Math.min(66, (to - up - 2 * gap - 8) / 3 / SHORT, ((o.felt[2] > o.felt[3] ? 2 * (o.seats[5][0] - cx) - 418 : o.felt[2] - 146) - mid - 4 * gap) / 6) : Math.min((cx - o.seats[1][0] - 41 - fan / 4 - 2 * gap - mid / 2) / 3, (to - up - 2 * gap - 24) / 3 / SHORT) : to => Math.min(66, (to - up - 3 * gap - (big ? 8 : 0)) / 4 / SHORT, big ? 99 : (w / 2 - 98) / 2 - gap, big ? 99 : (o.felt[2] - 146 - fan / 2 - 3 * gap) / 4);
      const aside = four && big && fits(low) * zoom() < 30, foot = aside ? o.seats[0][1] - 32 : low; // a phone on its side: the square gets the whole height, and your cards lie on its left
      o.bw = four ? Math.min(fits(foot), aside && duo ? (cx - o.seats[1][0] - 86 - fan - 2.68 * o.hw - mid / 2 - 2 * gap) / 3 : 99) : Math.min(big ? 66 : 46, (low - up - 2 * gap) / 4.2); o.board = (up + foot) / 2 - (duo && !big ? 12 : 0); o.mid = mid; o.bh = o.bw * (four ? SHORT : 1.4);
      const half = o.half = duo ? o.bw * 3 + gap * 2 + mid / 2 : (o.bw * square + gap * (square - 1)) / 2, out = big ? o.seats[5][0] - cx - 78 : o.felt[2] / 2, side = (half + out) / 2;
      if (aside) { o.hx = cx - half - o.hw * 1.34 - fan * 1.5 - (duo ? 28 : 20 + wide * 4) /* with two squares there may be five of them */; o.bets[0] = o.bets[6] = [cx + half + 60, o.hero + 10]; o.aside = true; }
      o.px = cx - side; o.side = out - half - 14;
      if (big) { const y = Math.max(aside ? 0 : o.board - 72, o.bets[2][1] + 42); o.marks = [[cx - side, y], [cx + side, y]]; o.pot = o.msg = y + 72; o.mx = cx + side; }
      else { o.pot = (o.seats[2][1] + o.seats[1][1] - 20) / 2; o.marks = [[cx + side, o.pot]]; }
      if (duo && !big) { o.px = cx; o.pot = o.board + (o.bh * 3 + gap * 2) / 2 + 15; }
    }
    return o;
  }
  const bx = i => g.cx + (i - 2) * (g.bw + (g.big ? 9 : 5));
  // The board runs twice: the shared cards in the middle, the first run above them and the second below, all a little smaller. c.k: place in its row, c.run: 0 shared, 1 or 2.
  let two = false, btnSeat = null; // btnSeat: where the dealer button is. A flip leaves it alone
  function bpos(c) {
    if (square) { const [x, y] = (square == 4 ? FOUR : SQUARE)[c.k], m = (square - 1) / 2, at = duo ? (c.run == 2 ? 1 : -1) * (g.bw * 1.5 + g.gap + g.mid / 2) : 0; return [g.cx + at + (x - m) * (g.bw + g.gap), g.board + (y - m) * (g.bh + g.gap), 0, 1]; }
    if (!two) return [bx(c.k), g.board - (c.high ? 9 : 0), 0, 1];
    const all = g.big && double(H), z = all ? .7 : g.big ? .8 : .74, y = g.board - (all ? g.bw * .19 : g.big ? 0 : g.bw * .37); // all: with bets round them, so words, bets and the roll need their places below
    return [g.cx + (c.k - 2) * (g.bw * z + 5), y + [0, -1, 1][c.run] * (g.bw * .7 * z + 2), 0, z];
  }
  const holding = () => Math.max(2, ...(H?.players || []).map(p => p.cards.length));
  /** Room for the line that says what you hold. */
  const reading = h => { root.classList.toggle('split', !!splitOf(h?.game) || double(h)); root.classList.toggle('lots', splitOf(h?.game)?.length > 3 && !!h.boards); root.classList.toggle('four', splitOf(h?.game)?.length > 3); };
  /** On a phone what the pot is split into stands under the board, or under the pot when that is there: the one place that no bet takes. */
  function layParts() {
    if (!g) return;
    if (g.big) { // between the board and the cards of the seat on the right, below what the seat above it bets or was shown, and clear of the pots
      const m = marks[1]; if (!g.marks[1] || !m.classList.contains('made-of')) return;
      const half = m.firstChild.offsetWidth / 2, high = m.firstChild.offsetHeight / 2, y = Math.max(g.marks[1][1], g.bets[4][1] + 26 + high, G(H?.game).draw ? Math.min(g.bets[4][1] + g.bw * .65 + 5 + high, g.bets[5][1] - 30 - high) : 0), [px, py] = potEl.at || [0, 0];
      const pots = !potEl.classList.contains('off') && Math.abs(py - y) < high + potEl.offsetHeight / 2 ? px - potEl.offsetWidth / 2 + Math.max(...[...potEl.children].map(e => e.offsetLeft + e.offsetWidth)) + 6 : 0, from = Math.max(pots < g.marks[1][0] ? pots : 0, duo ? g.cx + g.mid / 2 + g.bw * 3 + g.gap * 2 : g.cx + g.bw * 2);
      return put(m, Math.max(from + 8 + half, Math.min(g.marks[1][0], g.seats[5][0] - 46 - half)), y);
    }
    if (!marks[0].classList.contains('made-of')) return;
    if (rows2()) return put(marks[0], g.cx, g.marks[0][1] - (two ? 3 : 0));
    const beneath = duo || two ? (potEl.at?.[1] ?? g.pot) + 11 : square ? g.board + (g.bh * square + g.gap * (square - 1)) / 2 + (square == 4 && potEl.classList.contains('many') ? 11 : 5) /* the last pot stands beside the last row */ : g.board + g.bw * .7 + 6;
    put(marks[0], g.cx, beneath + (marks[0].firstChild.offsetHeight || 15) / 2);
  }
  // Where the pot and the result are written. With fans or two boards on a phone the result goes low, between the plates.
  function words() {
    const lots = auction?.on() && auction.room(); root.classList.toggle('auction', !!lots); // the open cards have the middle: the pot above them, the words below
    const front = g.front ||= g.bets[0], bet = lots ? g.big ? [g.cx - g.hw * 1.35 - 100, g.hero] : [g.cx - Math.max(100, Math.min(P.find(p => p.i == 0)?.ce.length > 3 ? 168 : 130, g.felt[2] / 2 - 40)) /* on a tablet four of your own reach further */, g.hero - g.hw * .7 - 14] : front; // your own bet makes way for the words
    if (String(bet) != String(g.bets[0])) { g.bets[0] = bet; const c = P.find(p => p.i == 0)?.chips; if (c) lots ? put(c, ...bet) : mv(c, ...bet, {ms: 260}); }
    if (lots) { msg.classList.remove('low', 'wide', 'news'); potEl.classList.remove('beside'); msg.style.width = msg.style.marginLeft = ''; msgRoom(); put(potEl, g.cx, lots.top - (g.big ? 24 : 15)); put(msg, g.cx, lots.bottom + (g.big ? 24 : 17)); if (g.big) marks.forEach((m, i) => { const half = m.firstChild.offsetWidth / 2, x = Math.max(Math.abs(g.marks[i][0] - g.cx), lots.half + half + 24); m.style.visibility = x + half > g.seats[5][0] - g.cx + 12 ? 'hidden' : ''; put(m, g.cx + (i ? 1 : -1) * x, g.marks[i][1]); }); return; }
    if (g.big && !square) marks.forEach((m, i) => { m.style.visibility = ''; place(m, ...g.marks[i]); });
    if (!g.big && !square) place(marks[0], g.marks[0][0], g.marks[0][1] - (two && marks[0].classList.contains('lines') ? 7 : 0)); // two lines, clear of the pot over two runs
    const low = !g.big && !inMiddle() && (two || square || holding() > 2 || house?.crowded()), top = !two || square ? g.pot : double(H) && !g.big ? bpos({k: 2, run: 2})[1] + g.bw * .5 + (potParts == 'parts' ? 24 : 17) : bpos({k: 2, run: 1})[1] - g.bw * .5 - (g.big ? 26 : 17); // beside big bets there is no room above two boards
    msg.classList.toggle('low', low); msg.classList.toggle('mid', inMiddle()); msg.classList.toggle('news', msg.hint == 'news'); msg.classList.toggle('wide', g.big && two);
    // On a big screen five or six open cards of the top seat may lie below its plate, where the pot is. Then the pot stands under the name on the right, and so it does with two boards all along: a bet of the top seat lies above them.
    const top3 = P.find(p => p.i == 3), side = g.big && !square && (double(H) || top3?.ce.length > 4 && top3.ce[0].open && spot(top3, 0, top3.ce.length, true)[1] > g.seats[3][1] + 30);
    potEl.classList.toggle('beside', !!side);
    const none = square && potParts == 'text'; stage.classList.toggle('bare', none); // nobody plays: the words stand where the square was
    // Beside a square on a big screen, too, the pot stands under the name. Each of the two may have more than one line.
    const kids = [...potEl.children], tall = kids.length && Math.max(...kids.map(e => e.offsetTop + e.offsetHeight)) - Math.min(...kids.map(e => e.offsetTop)), beneath = square && g.big ? g.marks[0][1] + (marks[0].firstChild.offsetHeight + tall) / 2 + 12 : 0;
    const left = side && marks[1].classList.contains('made-of'), extra = left && !wanted.classList.contains('off'); // under the name: on the right the words reach down to a bet
    put(potEl, none ? g.cx : left ? g.marks[0][0] + (extra ? 20 : 0) : side ? g.marks[1][0] : g.px, none ? g.board : left ? g.marks[0][1] + marks[0].firstChild.offsetHeight / 2 + (extra ? 52 : 30) : side ? (marks[1].at?.[1] ?? g.marks[1][1]) + marks[1].firstChild.offsetHeight / 2 + 30 : Math.max(top, beneath));
    layParts(); cover();
    msg.classList.toggle('near', !g.big && !!H?.done && square == 4); // then it may be three lines, in the place of the parts
    // Two runs need a long line, but with the panel open the plates beside it are close. Before the words are measured.
    if (g.big) { const w = square ? g.side : two ? Math.min(640, g.seats[5][0] - g.seats[1][0] - 160) : 0; msg.style.width = w ? w + 'px' : ''; msg.style.marginLeft = w ? -w / 2 + 'px' : ''; }
    const under = (e, y) => y + e.offsetHeight / 2 + 14 /* the words hang from 12 above their point */, parts = square && g.big && marks[1].classList.contains('made-of') ? under(marks[1].firstChild, marks[1].at[1]) : 0, crowd = duo && !!parts && Math.max(g.msg, parts) + msg.offsetHeight - 12 > g.bets[5][1] - 11 && !!H && !H.done;
    stage.classList.toggle('crowd', crowd); // no room between them and a bet: what the pot is split into goes while something is said
    if (inMiddle() && !(square && g.big)) put(msg, g.cx, g.board); // no board yet, and bets all round it
    else put(msg, g.mx - (duo && g.big && !g.aside ? 10 : 0) - (square && g.big && P.some(p => p.i == 5 && p.bet) ? Math.max(0, Math.min(8, g.mx - msg.offsetWidth / 2 - g.cx - (duo ? g.mid / 2 + g.bw * 3 + g.gap * 2 : g.bw * square / 2 + g.gap) - 4)) : 0) /* the amount lies there */, square && g.big ? crowd ? marks[1].at[1] - msg.offsetHeight / 2 + 12 : Math.max(g.msg, parts, wanted.classList.contains('off') ? 0 : under(wanted, wanted.at[1])) : mixing() || msg.hint == 'news' || msg.hint && !choosing(H) /* no bets while everybody picks, but cards held up */ ? g.big ? g.msg - 5 : g.seats[1][1] + 26 /* clear of the bets, which still count */ : low ? H?.done && (square == 4 || duo) && !stage.classList.contains('hush') ? below() : g.seats[1][1] + (P.some(p => p.bet) && !stage.classList.contains('hush') /* a roll: the bar lies right below, and no bets show */ ? selling() ? 15 : 22 : 10) : two && !double(H) ? g.board + g.bw * 1.2 + 24 : g.msg - (S?.see || S?.shown[S.you?.seat]?.some(Boolean) || P.some(p => !p.i && p.ce.some(c => c.pub)) ? g.big ? 6 : 5 : 0) /* your bet is right below, and the card may be up */);
    if (mid) return tellThere();
    if (square == 4 || duo) msgRoom();
  }
  // More than two cards are held as a fan, every corner showing. x, y: the middle of the fan.
  function fan(i, n, x, y, step, deg) { const a = (i - (n - 1) / 2) * deg * Math.PI / 180, R = step / (deg * Math.PI / 180); return [x + R * Math.sin(a), y + R * (1 - Math.cos(a)), a * 180 / Math.PI]; }
  const spread = n => n > 6 ? .48 : .56; // seven are no wider than six
  function spot(p, i, n, open) {
    if (p.cut) n = Math.max(n, p.cut && G(H?.game).cards || 0); // while some are drawn the others stay where they are
    const cut = p.cut && n > p.cut ? open ? .35 : .45 : 0; i += i < p.cut ? -cut : cut; // the picked ones, a gap, the others
    const k = i - (n - 1) / 2, [x, y] = g.seats[p.i];
    // Two faded cards must not overlap, or they show through each other. A fan is darkened instead, so it need not move.
    if (p.i == 0 && bidding() && !g.big && n < 2) return [g.hx, g.hero - 34, 0, 1]; // clear of the sizes, which lie over the foot of the table
    if (p.i == 0) return n < 3 ? [g.hx + k * (faded ? 1.1 : .94) * g.hw, g.hero, k * 8, 1] : [...fan(i, n, g.hx, g.hero - (bidding() && !g.big ? 34 : g.big ? n > 5 ? g.aside ? 3 : 8 : n > 4 ? square ? 4 : 6 : 2 : 5), g.hw * spread(n), n > 6 ? 2.8 : 4.5), 1];
    if (p.i == 6 && g.aside) return [...fan(i, n, x + (open ? 193 : 142), y - (open ? 14 : 5), open ? 27 : 10, 4), open ? 1.27 : 1]; // you watch, and the square reaches down to that plate: on its right, past the dealer button
    if (open) { // kept on the screen
      let z = g.big ? 1.27 : n < 3 ? 1.25 : 1.35, gap = n < 3 ? g.big ? 57 : 35 : g.big ? 27 : n < 5 ? 19 : p.i == 3 ? 14 : 16; const tight = n > 1 ? (n - 1) / (n - 1 + 2 * cut) : 1 /* one card alone */; if (n > 6) gap *= p.i == 3 && !g.big ? .77 : 5 / 6; gap *= tight; // neither the gap nor a seventh card makes the fan wider
      const half = () => ((n - 1 + 2 * cut) * gap + g.sw * z) / 2 + 8;
      let c = Math.max(half(), Math.min(g.w - half(), x)), at = y - (g.big ? 60 : n < 3 ? 39 : 40);
      // The seats along the top have the title or a notice above them. Without room there, the cards go below the plate, or beside it in the middle, where the pot is.
      if (!g.big && p.i == 3) at = y + 38;
      else if (g.big && p.i == 3 && at - g.sw * z * .7 < 6 - g.top) {
        if (n > 4) { z = 1.05; gap = (n > 6 ? 18 : 22) * tight; at = y + 58; } // too many for beside
        else { gap = Math.min(gap, (x - g.seats[2][0] - 142 - g.sw * z) / (n - 1)); c = x + (btnSeat != null && P[btnSeat].i == 2 ? 1 : -1) * (60 + half()); at = y; } // on the side without the dealer button
      } else if (g.big && (p.i == 2 || p.i == 4)) { const top = -17; if (at - g.sw * z * .7 < top - 5) { at = y + 68; c += p.i == 2 ? -24 : 24; } else at = Math.max(at, g.sw * z * .7 + top); }
      return n < 3 ? [c + k * gap, at, k * (g.big ? 8 : 6), z] : [...fan(i, n, c, at, gap, n > 6 ? 3.3 : 4), z];
    }
    return n < 3 ? [x + k * (g.big ? 22.8 : 16), y - (g.big ? 33 : 19), k * (g.big ? 14 : 12), 1] : [...fan(i, n, x, y - (g.big ? 33 : 19), (g.big ? 10 : 6.5) * (n > 6 ? 5 / 6 : 1), n > 6 ? 4.2 : 5), 1];
  }
  /* Cards that one player shows you alone while the hand goes on (state.sweats). They lie as at a showdown, but the bets are still out, so the seats along the top need other
     places: on a phone the middle one has them on its left; on a big screen, without room above, they go beside the plate, on the outside. */
  const shownMe = seat => { const who = H && !H.done && H.players.find(x => x.seat == seat)?.person; return who && (S.sweats.find(x => x.cards && x.from == who)?.cards || bought(seat)); };
  /** The hand of somebody who shows cards to all for money while it goes on: each open at its place, and a back for the rest. */
  const bought = seat => { const p = S.shown[seat] && H.players.find(x => x.seat == seat); return p?.folded /* nothing else is left of it */ ? S.shown[seat] : p && p.cards.map((c, i) => S.shown[seat].find(x => x.place === i) || c); };
  function beside(p) {
    if (!g.big) return p.i == 3;
    return p.i > 1 && p.i < 5 && g.seats[p.i][1] - 60 - g.sw * 1.27 * .7 < (p.i == 3 ? 6 - g.top : -22);
  }
  function peekSpot(p, i, n) {
    if (!beside(p) && !(square && !g.big && p.i % 2 == 0)) {
      const at = spot(p, i, n, true); if (g.big && n > 4 && p.i % 4 == 1) at[1] -= 9; else if (!g.big && n > 5) { at[1] -= .5; at[3] *= .89; } return at; // clear of a bet beside the plate
    }
    const cut = p.cut && n > p.cut ? .35 : 0, tight = n < 2 ? 1 : (n - 1) / (n - 1 + 2 * cut), [x, y] = g.seats[p.i]; i += i < p.cut ? -cut : cut;
    let z = g.big ? 1.2 : 1.25, gap = (g.big ? n < 3 ? 52 : 26 : n < 3 ? 34 : 15) * tight, c, at = y;
    const wide = () => (n - 1 + 2 * cut) * gap + g.sw * z;
    if (!beside(p)) { z = 1; gap *= .8; c = Math.max(wide() / 2 + 7, Math.min(g.w - wide() / 2 - 7, x)); at = y - 35; } // beside the square: small, clear of the bet
    else {
      const d = g.big && (p.i == 4 || p.i == 3 && btnSeat != null && (btnSeat - S.you.seat + 6) % 6 == 2) ? 1 : -1, edge = g.big ? 74 : 45;
      const room = !g.big ? 200 : p.i == 3 ? Math.abs(x - g.seats[d < 0 ? 2 : 4][0]) - edge - 74 : (d < 0 ? x : g.w - x) - edge - 6;
      if (wide() > room) { z = 1; gap = Math.max(6, Math.min(gap, (room - g.sw) / (n - 1 + 2 * cut))); }
      c = x + d * (edge + wide() / 2);
    }
    return n < 3 ? [c + (i - (n - 1) / 2) * gap, at, (i - (n - 1) / 2) * 6, z] : [...fan(i, n, c, at, gap, 4), z];
  }
  /* Drawmaha. offered: the seat with an open card it has yet to keep or swap. That card lies apart; one that was kept stands a little higher
     in its owner's fan, for everybody to see. Your own picked cards stand up. */
  const offered = h => h && !h.done && h.log.findLast(e => e.type == 'draw_open' || e.type == 'draw_keep')?.type == 'draw_open' ? h.to_act : null;
  const gave = p => auctioning(H) && p.ce.some(c => c.code); // one card from the middle lies open with those of their own
  function spotOf(p, i) {
    const c = p.ce[i], n = p.ce.length;
    if (c.offer && p.i) { const [x, y] = g.bets[p.i], d = Math.sign(g.cx - x); return [g.big ? p.i == 3 ? g.cx - 118 : x : x + d * 3, g.big && p.i == 3 ? g.seats[3][1] : g.big ? y : y - 8, 0, g.bw / g.sw * (g.big ? .92 : .79)]; }
    if (c.offer) return [g.cx + g.hw * 1.5 + (g.big ? 22 : 12), g.hero - (g.big ? 20 : 12), 8, 1];
    if (p.peek && !c.open || p.i && p.i < 6 && gave(p)) return peekSpot(p, i, n); // what was just picked lies open there, beside the blinds
    const at = [...spot(p, i, n, c.open || p.i == 6 && gave(p))]; if (c.sel) at[1] -= choosing(H) ? g.big ? square ? 13 : 30 : task() ? 16 /* what is asked stands right above */ : 24 : g.big ? 8 : 11; /* before the draw your bet may lie right above */ else if (c.pub && p.i && !c.open && !auctioning(H)) at[1] -= g.big ? 15 : n > 6 ? 15 : 11; return at;
  }
  const refan = p => p.ce.forEach((c, i) => { const [x, y, r, s] = spotOf(p, i); if (!c.at || [x, y, r, s].some((v, k) => Math.abs(v - c.at[k]) > .01)) mv(c, x, y, {r, s, ms: 260}); });
  // The buttons for the left hand change sides, and so does the dealer's by your own seat: the longer words are on the right then.
  const buttonAt = i => { const [x, y] = besides(i); return !i && root.classList.contains('lefty') ? [2 * g.seats[0][0] - x, y] : [x, y]; };
  const besides = i => {
    if (H?.done && square && g.big && i == 5) return [g.seats[5][0] - 62, g.seats[5][1] + 47]; // the words about who won what come close to that plate
    if (H?.done && i % 3 && (!g.big || i % 4 == 1)) { const [x, y] = g.seats[i], over = duo && !g.big && (i == 2 || i == 4); return [x + Math.sign(g.cx - x) * (g.big ? 84 : over ? 64 : 46), over ? y - 26 : y]; } // what is written under the plate needs the room
    const n = holding(); if (!i && !g.big && !$('.later .mine').hidden) return [g.cx + 53, g.seats[0][1] + (n > 2 ? 9 : 0)]; // the words about your chips are there
    if (!i && n > 2) return [Math.min(g.big ? Infinity : 2 * g.cx - 16, (g.hx < g.cx ? g.cx + 12 : g.cx) + g.hw * (spread(n) / 2 * (n - (me()?.cut ? .1 : 1)) + .5) + 24), g.seats[0][1]];
    const [x, y] = g.seats[i], d = Math.sign(g.cx - x), low = i == 1 || i == 5;
    if (auction?.on() && !g.big && i % 3 && !low) return [x + d * 50, y - 21]; // the open cards lie below these two
    return i % 3 == 0 ? [x + (g.big ? i ? 88 : 94 : 52), y + (g.big && i ? 18 : 0)] : !g.big ? [x + d * (low || g.h > 520 ? 27 : 24), y + (P[i].dw.offsetWidth > 57 ? 41 : 33)] /* below a long word at the foot of the plate */ : low ? [x + d * 28, y + 47] : [x + d * 88, y + 18];
  };
  // The square needs other places than a row of five.
  function shape() { const s = squared(H?.game), d = !!s && double(H), more = s ? Math.max(0, G(H.game).cards - 5) : 0, say = H && madeOf(), told = say && !rows2() ? Math.ceil([...say.pot, ...say.acts].join(' + ').length / 28) : 0; if (s == square && d == duo && more == wide && told == tells) return; tells = told; square = s; duo = d; wide = more; root.classList.toggle('square', !!s); root.classList.toggle('cut', s == 4 || d); root.classList.toggle('duo', d); layout(); }
  const pan = p => g.seats[p.i][0] / g.w;
  function layout() {
    g = geo(); document.documentElement.style.setProperty('--low', innerHeight - stage.getBoundingClientRect().bottom + 'px'); // where a notice ends (app.css)
    root.style.setProperty('--col', square && !g.big && !duo ? g.cx - g.half - g.px - 49 + 'px' : 0); // from the middle of the space beside a square to its edge
    Object.assign($('.felt').style, {left: g.felt[0] + 'px', top: g.felt[1] + 'px', width: g.felt[2] + 'px', height: g.felt[3] + 'px'});
    recloth(); marks.forEach((m, i) => { m.hidden = !g.marks[i]; if (g.marks[i]) put(m, ...g.marks[i]); }); if (S) { printName(); want(); }
    msgRoom();
    words();
    if (square) slots.forEach((e, k) => { e.hidden = k >= square * square * (duo ? 2 : 1); if (e.hidden) return; size(e, g.bw); put(e, ...bpos(duo ? {k: k % 9, run: k < 9 ? 1 : 2} : {k})); });
    for (const p of P) {
      put(p.el, ...g.seats[p.i]);
      if (p.chips) { lean(p.chips, p.i); put(p.chips, ...g.bets[p.i]); }
      p.ce.forEach((c, i) => { if (mid?.els.includes(c)) return; size(c, p.i ? g.sw : g.hw); put(c, ...spotOf(p, i)); });
    }
    if (msg.querySelector('small')) lift(); inform(); put(call.box, g.cx, g.board); picksAt();
    [...bEl, ...rEl].forEach(c => { if (mid?.els.includes(c)) return; size(c, g.bw); put(c, ...bpos(c)); });
    auction?.draw(); mid && gather(mid.r, true); if (H && !H.done) hint(); else if (struck) strike(struck);
    side?.stake(); if ((H || S?.house) && btnSeat != null) put(btn, ...buttonAt(P[btnSeat].i)); if (dice.classList.contains('on')) putDice();
    if (canRaise()) { sizing(); setVal(val); if (ghost) put(ghost, ...g.bets[0]); }
    house?.layout();
  }

  /* ---------- pieces ---------- */
  const leaving = new Set(); // on their way out, no longer part of the table
  const drop = el => { if (el) { leaving.delete(el); el.remove(); } };
  const retire = (el, done) => { leaving.add(el); done.then(() => drop(el)); };
  const size = (c, w) => c.style.setProperty('--w', w + 'px');
  function rebacks() { root.querySelectorAll('.card .b').forEach(b => { b.innerHTML = backOf(cfg.pat, b.getBoundingClientRect().width < 50); }); }
  function mkCard(w, cls = '') {
    const e = document.createElement('div'); e.className = 'card at ' + cls; size(e, w);
    e.innerHTML = '<div class="in"><div class="b">' + backOf(cfg.pat, w * zoom() < 50) + '</div><div class="f"></div></div>'; stage.append(e); return e;
  }
  // Once face up a card is a plain picture: no 3D layer left to tear.
  function upNow(c) { c.classList.add('up', 'flat'); }
  function turnUp(c, ms = 340) {
    if (c.classList.contains('up')) return;
    c.firstChild.style.transitionDuration = ms > 340 && !calm ? ms + 'ms' : '';
    c.classList.add('up'); setTimeout(() => { c.firstChild.style.transitionDuration = ''; c.classList.contains('up') && c.classList.add('flat'); }, ms + 40);
    if (!calm && !document.hidden) c.firstChild.animate([{scale: 1}, {scale: ms > 340 ? 1.16 : 1.09, offset: .4}, {scale: 1}], {duration: ms, easing: 'ease-out'});
  }
  /** Turns it face down, and its face is no longer in the page either. */
  function blank(c) { c.code = c.drawn = null; c.classList.remove('up', 'flat'); setTimeout(() => { if (!c.code) c.querySelector('.f').replaceChildren(); }, calm ? 0 : 230); }
  // Cards come in from a short way off, over the table, and stop where they belong.
  function slideIn(c, x, y, r, dx, dy, spin = 0, s = 1) {
    put(c, x + dx, y + dy, r + spin, s); if (calm || document.hidden) return put(c, x, y, r, s);
    c.firstChild.animate([{opacity: 0}, {opacity: 1}], {duration: 90 / PACE}); mv(c, x, y, {r, s, ms: 360, ease: 'cubic-bezier(.15,.8,.25,1)'});
  }
  function dealTo(c, [x, y, r, s]) { const a = g.cx - x, b = g.board - y, d = Math.hypot(a, b) || 1, far = g.big ? 96 : 64; slideIn(c, x, y, r, a / d * far, b / d * far, a < 0 ? -34 : 34, s); }
  function fade(c, ms) { return calm || document.hidden ? Promise.resolve() : c.animate([{opacity: 1}, {opacity: 0}], {duration: ms, fill: 'forwards'}).finished.catch(() => {}); }
  // No two folds alike: where they go, how hard, how much they spin, and whether the cards stay together or split.
  function mucked(p) {
    if (!p.i) unfold();
    const R = (a, b) => a + (b - a) * Math.random(), hard = R(0, 1), far = R(.62, 1.02), [px, py] = g.seats[p.i], x = px + (g.cx - px) * far + R(-46, 46), y = py + (g.pot + 10 - py) * far + R(-22, 22),
      split = Math.random() < .35 ? R(26, 58) : R(3, 15), side = R(0, 2 * Math.PI), spin = R(50, 250) * (Math.random() < .5 ? -1 : 1), ms = 560 - hard * 220, lead = Math.random() < .5 ? 0 : 1;
    p.ce.forEach((c, i) => {
      const q = i - (p.ce.length - 1) / 2, d = i == lead ? 0 : R(15, 75);
      c.classList.remove('up', 'flat', 'mine', 'laid');
      mv(c, x + Math.cos(side) * split * q, y + Math.sin(side) * split * q * .6, {r: spin + R(-40, 40) * (1 + split / 40), s: R(.5, .6), ms, delay: d, ease: 'cubic-bezier(.16,.78,.3,1)'});
      retire(c, calm || document.hidden ? Promise.resolve() : c.animate([{opacity: 1}, {opacity: 1, offset: .45}, {opacity: 0}], {duration: (ms + 90) / PACE, delay: d / PACE, fill: 'forwards'}).finished.catch(() => {}));
    });
    p.ce = [];
  }
  // Your own folded cards fly away like all others, and come back faded, for you alone to see.
  let faded = false;
  function fold(still) {
    faded = true; const p = me();
    p.ce.forEach((c, i) => { c.held = c.sel = false; c.classList.remove('dim'); c.classList.add('laid'); const at = spot(p, i, p.ce.length), from = getComputedStyle(c).transform, [x, y, r, s] = at, q = i - (p.ce.length - 1) / 2; put(c, ...at); if (still || calm || document.hidden) return;
      c.animate([{transform: from, opacity: 1, easing: 'cubic-bezier(.3,.6,.4,1)'}, {transform: xf(x + (g.cx - x) * .7 + q * 14, y + (g.pot - y) * .55, r + q * 30 + 70, s * .55), opacity: 0, offset: .45}, {transform: xf(x, y + 14, r, s), opacity: 0, offset: .55, easing: 'ease-out'}, {transform: xf(...at)}], {duration: 950 / PACE});
    });
    hint();
  }
  function unfold() { if (faded) me().ce.forEach(c => c.classList.remove('laid')); faded = false; }
  function mkChips(n, x, y, ghost) { const e = document.createElement('div'); e.className = 'chips at' + (ghost ? ' ghost' : ''); stage.append(e); fill(e, n); put(e, x, y); return e; }
  function fill(e, n) {
    const h = height(n, g.big), L = chipsFor(n, h, h), sig = L.map(k => k[0]).join() + g.big + cfg.chips;
    if (e.sig != sig) { e.sig = sig; const [svg, w] = chipSvg(L, g.big); e.pile?.remove(); e.pile = document.createElement('div'); e.pile.className = 'pile'; e.pile.innerHTML = svg; e.prepend(e.pile); e.style.setProperty('--half', w / 2 + 'px'); }
    if (!e.a) { e.a = document.createElement('div'); e.a.className = 'amt'; e.append(e.a); }
    e.n = n; e.a.textContent = fmt(n);
  }
  // The amount stays on the open side.
  function lean(c, i) {
    fill(c, c.n); c.classList.toggle('left', i > 3);
  }
  const money = (p, still) => {
    p.el.classList.toggle('rich', (p.eq || fmt(p.stack)).length > 8);
    if (!p.eq) return roll(p.st, p.stack, still);
    p.st.rid = (p.st.rid || 0) + 1; p.st.v = p.stack; p.st.textContent = p.eq;
  };
  /** What has just come from their bankroll, at their seat until the next hand. */
  const debt = (p, n) => { p.debt = n; const t = n ? `Bankroll \u2212${fmt(n)}` : ''; if (p.dt.textContent != t) p.dt.textContent = t; };
  /** Where their bankroll is: beyond the edge of the table, behind their seat. */
  const outside = p => { const [x, y] = g.seats[p.i], d = Math.sign(x - g.cx) * (Math.abs(x - g.cx) > 20); return d ? [d < 0 ? -30 : g.w + 30, y] : [x + 60, y < g.h / 2 ? -30 : g.h + 30]; };
  let potParts = '';
  // One number, or the main pot and each side pot once somebody is all in for less.
  function setPot(list, still) {
    let parts = list.filter(Boolean); pot = parts.reduce((a, b) => a + b, 0);
    if (!g.big && P.some(p => p.bet)) parts = [pot]; // no room for more on a phone while bets are out
    else if (!g.big && parts.length > 2) parts = [parts[0], pot - parts[0]]; // nor for every side pot
    const shape = String(parts.length > 1 && parts.length), fresh = shape != potParts || !potEl.firstChild;
    if (fresh) {
      potParts = shape; potEl.replaceChildren(); potEl.classList.toggle('many', parts.length > 1); potEl.classList.remove('parts');
      (parts.length > 1 ? parts : [0]).forEach((_, i) => {
        const l = document.createElement('small'), v = document.createElement('span');
        l.textContent = parts.length > 1 ? i ? 'Side' : 'Main' : 'Pot'; potEl.append(l, v);
      });
      still = true;
    }
    potEl.querySelectorAll('span').forEach((v, i) => roll(v, parts[i] || 0, still));
    potEl.classList.toggle('off', !pot); if (fresh) square && g.big ? words() : (layParts(), cover()); side.follow();
  }
  /** What was taken from the pot, quiet beside it. alone: the pot is paid, and this stands in its place until the next deal. */
  function rakeTag(h, alone) {
    if (!h?.done || !h.rake) return; if (alone) { potParts = 'rake'; pot = 0; potEl.replaceChildren(); potEl.classList.remove('off', 'many', 'parts'); }
    const e = potEl.querySelector('i') || potEl.appendChild(document.createElement('i')); e.textContent = 'Rake ' + fmt(h.rake); side.follow();
  }
  /** What will go from each of these pots. From the settings, so it is a guess for the one hand after which they change. */
  const less = (h, pots) => rakeShares(pots, h.done ? h.rake || 0 : h.kind == 'flip' || S.table.practice ? 0 : rakeOf(pots.reduce((a, b) => a + b, 0), S.table.rake || 0, S.table.rake_cap));
  function idleText(t) { potParts = 'text'; pot = 0; const l = document.createElement('small'); l.textContent = t; potEl.replaceChildren(l); potEl.classList.remove('off', 'many', 'parts'); }
  // How many cards they drew, until the hand ends. Not while the open card still waits for an answer.
  /** The label of the top seat on a phone stands right of its plate, and past the dealer button if that is there. */
  const aside = (p, on) => { on &&= !g.big && p.i == 3; p.el.classList.toggle('beside', on); p.el.classList.toggle('far', on && btnSeat == p.seat); };
  const drew = (p, L, t) => { p.dw.classList.remove('best', 'own'); p.dw.textContent = t ? t : !L?.length ? '' : L.some(Boolean) ? 'Drew ' + L.join(', ') : 'Stood pat'; if (!p.peek) aside(p, !!L?.length); /* below this plate are its cards */ };
  /** What somebody bid, at the foot of the plate: the name stays, for this is a game of who has what. */
  const bidTag = (p, t) => { p.dw.classList.remove('best', 'own'); p.dw.textContent = t || ''; aside(p, true); };
  function rest(p) { clearTimeout(p.tm); p.tm = 0; const t = p.word || p.name; p.nm.textContent = t; p.nm.classList.toggle('say', !!p.word); }
  function speak(p, t, stay) { rest(p); if (!g.big && t.length > 11) t = t.split(' ')[0]; /* a small plate; the chips say how much */ if (stay) p.word = t; p.nm.textContent = t; p.nm.classList.add('say'); if (!stay) p.tm = setTimeout(() => rest(p), 1700); }
  const inMiddle = () => msg.hint == 'dice' || msg.hint == 'picks'; // words where the board will lie
  let msgBase = '', outcomeText = '', toldFlip = null; // the flip whose winner has been said
  function note(t, ms = 1300) { if (ofc?.on()) ofc.say(t, ms); msg.hint = false; msg.pass = ''; msg.firstChild.textContent = t; msg.classList.add('on'); clearTimeout(msg.t); msg.t = setTimeout(baseNote, ms); }
  function baseNote() { clearTimeout(msg.t); msg.t = 0; msg.classList.remove('tight'); if (inMiddle()) { msg.hint = false; if (!msgBase) return msg.classList.remove('on'); words(); } if (msgBase) { const [t, more] = msgBase.split('\n'); msg.firstChild.textContent = t; if (more) { const e = document.createElement('small'); e.textContent = more; msg.firstChild.append(' ', e); lift(); } } msg.classList.toggle('on', !!msgBase); }
  /** With the quiet line there may be three: they go up on a phone as far as they lie on your cards. */
  function lift() { msg.style.setProperty('--lift', 0); msg.style.setProperty('--lift', deep()); }
  /** How far the words lie on your own cards. */
  function deep() {
    const p = me(), low = (msg.getBoundingClientRect().bottom - stage.getBoundingClientRect().top) / zoom();
    const top = Math.min(...p.ce.map((c, i) => { const [, y, , z = 1] = spotOf(p, i); return y - g.hw * z * .7 - 3; })); // where they will lie: some may still be in the middle, for the hand that won
    return Number.isFinite(top) ? Math.max(0, low + 3 - top) : 0;
  }
  // What the line under the board says when nothing else is up: a question, else who won.
  const under = () => question() || outcomeText;
  const live = t => { $('.live').textContent = t; };

  /* ---------- the queue ---------- */
  let queue = null, timer = 0, rush = false, pace = 1, due = 0;
  const last = () => [() => { queue = null; draw(); queueMicrotask(idle); }];
  function run(steps, k = 1) { queue = steps; pace = k; next(); }
  function next() {
    while (queue?.length) { const [f, gap = 0] = queue.shift(); f(); if (gap) { due = performance.now() + gap * pace; timer = setTimeout(next, gap * pace); return; } }
    queue = null;
  }
  // Newer states are waiting: play the rest quicker.
  function hurry(k) { if (!queue) return; pace *= k; clearTimeout(timer); timer = setTimeout(next, Math.max(0, due - performance.now()) * k); }
  function flush() { clearTimeout(timer); if (!queue) return; home(true); rush = true; const q = queue; queue = null; q.forEach(([f]) => f()); rush = false; }
  const sound = f => { if (!rush) f(); };

  function thud() { if (!calm && !document.hidden) stage.animate([0, 5, -3, 2, -1, 0].map(y => ({transform: `translateY(${y}px)`})), {duration: 300, easing: 'ease-out'}); buzz([40, 30, 20]); }
  function wager(p, to, how) { // how: undefined for blinds, 'call', 'bet', 'raise'
    const d = Math.min(to - p.bet, p.stack); p.stack -= d; p.bet += d; money(p);
    if (d <= 0) return 0;
    const c = mkChips(p.bet, ...g.seats[p.i]), old = p.chips, all = !p.stack;
    p.chips = c; lean(c, p.i);
    if (all) {
      sound(() => snd.allin(pan(p)));
      if (!rush) setTimeout(thud, 480);
    }
    mv(c, ...g.bets[p.i], {ms: all ? 1370 * PACE : 420, ease: SNAP});
    // One number at a time: chips travel without theirs, and it replaces the old one as they land.
    const landed = rush ? Promise.resolve() : new Promise(ok => setTimeout(ok, all ? 470 : 120));
    c.a.style.visibility = 'hidden'; landed.then(() => { if (p.chips == c) c.a.style.visibility = ''; });
    if (old) retire(old, landed);
    if (how == 'join') { if (all) speak(p, 'All in', true); } else if (how) speak(p, all ? 'All in' : how == 'call' ? 'Call' : (how == 'bet' ? 'Bet ' : how == 'complete' ? 'Complete ' : 'Raise ') + fmt(to), all);
    else if (all) speak(p, 'All in', true);
    if (how && how != 'join' && !all) sound(() => how == 'call' ? snd.call(pan(p), p.i ? .6 : 1) : snd.bet(pan(p), to >= bigBlind * 12));
    if (how && !p.i) buzz(18);
    return all && how ? 900 : 0;
  }
  // A pile sliding into the pot or out to a winner: no number on it, and it is gone just before it would cover what it lands on.
  function slide(c, x, y, ms) {
    c.a.remove(); const done = mv(c, x, y, {ms, ease: 'cubic-bezier(.45,.05,.4,1)'});
    if (!calm && !document.hidden) c.animate([{opacity: 1}, {opacity: 1, offset: .5}, {opacity: 0, offset: .85}, {opacity: 0}], {duration: ms / PACE, fill: 'forwards'});
    retire(c, done);
  }
  /** It never was in the pot, so it goes straight back to the seat, before the others go in. */
  function uncalled(n) {
    const L = P.filter(p => p.bet).sort((x, y) => y.bet - x.bet), top = G(H?.game).team ? L.slice(0, 2) : L.slice(0, 1), [a] = top, b = L[top.length]; n = Math.min(n / (top.length || 1), a ? a.bet - (b?.bet || 0) : 0); if (n <= 0) return;
    for (const p of top) {
      p.bet -= n; p.stack += n; money(p); if (!rush) slide(mkChips(n, ...g.bets[p.i]), ...g.seats[p.i], 420);
      if (p.bet) fill(p.chips, p.bet); else { drop(p.chips); p.chips = null; }
    }
  }
  function sweep() {
    P.filter(p => p.bet).forEach(p => { if (p.chips) slide(p.chips, g.px, g.pot, 420); p.chips = null; pot += p.bet; p.bet = 0; });
  }
  const codes = L => L.map(c => c.card ?? null);
  const STREET = {flop: 3, turn: 1, river: 1, corners: 4, edges: 4, centre: 1, sides: 8, middle: 4};

  /** Who did not want it twice, if that is news: the table's log has said so since the state before. */
  function onceBy() { const l = S.log.at(-1)?.text.match(/^(.+) wants it once: /); return l && S.log.at(-1).at >= S.now - 1000 && l[1] != S.people.find(x => x.id == S.you.id)?.name ? `${l[1]} said once` : ''; }
  /** What happened, as steps. The last one draws the state itself, so the end is right whatever came before. */
  function steps(h, log, fresh) {
    const Q = [], who = s => P[s], bets = new Map(P.map(p => [p.seat, fresh ? 0 : p.bet]));
    const mate = e => h.players.find(p => p.seat == e.seat)?.partner; // teams: both put in the same, so their chips go together
    let runout = false; // several streets with nobody left to act: slow the last cards down
    const flip = h.kind == 'flip';
    if (flip || S.peel) runout = true; else if (h.done) { const last = log.findLastIndex(e => ['call', 'check', 'fold', 'bet', 'raise'].includes(e.type)); runout = log.slice(last + 1).some(e => e.type == 'street') && h.log.slice(h.log.findLastIndex(e => ['call', 'check', 'fold', 'bet', 'raise'].includes(e.type))).some(e => e.type == 'show'); }
    const extra = Object.values(paid(h.log)).reduce((a, b) => a + b, 0) - h.pot; // what nobody called: hand.pot is without it as soon as the betting is over
    const collect = () => {
      if (![...bets.values()].some(Boolean)) return; bets.forEach((_, k) => bets.set(k, 0));
      Q.push([() => uncalled(extra), 260], [sweep, 290], [() => setPot(!h.done && h.pots.length > 1 ? h.pots.map(x => x.amount) : [pot]), 200]);
    };
    let shows = 0, seen = 0, once = runout && !flip && onceBy();
    const blinds = [], antes = [], decided = h.roll && h.log.findLast(e => e.seat == h.roll.seat && ['call', 'fold'].includes(e.type));
    for (const e of log) {
      if (e == decided) rolled(Q, h);
      if (fresh && (e.type == 'auction' || e.type == 'street' && e.name in STREET)) Q.push(readCall); // the call stands where these cards go
      if (['auction', 'bid', 'take', 'turned'].includes(e.type)) { auction.steps(Q, e, who(e.seat)); continue; }
      const p = who(e.seat), add = () => bets.set(e.seat, (bets.get(e.seat) || 0) + e.amount);
      if (e.type == 'street' && noCards(e.name)) collect();
      else if (e.type == 'pass') { const at = log.indexOf(e); if (log[at - 1]?.type != 'pass') { const n = log.slice(at).findIndex(x => x.type != 'pass'); passed(Q, h, log.slice(at, n < 0 ? undefined : at + n)); } }
      else if (e.type in PICK) { const at = log.indexOf(e); if (log[at - 1]?.type != e.type) { const n = log.slice(at).findIndex(x => x.type != e.type); picked(Q, log.slice(at, n < 0 ? undefined : at + n), h); } }
      else if (e.type.startsWith('draw')) drawn(Q, h, p, e, putBack(log, e));
      else if (e.type == 'reshuffle' && !lastDraw(log, e)) backIn(Q, [e]);
      else if (['blind', 'straddle', 'ante', 'bring_in'].includes(e.type)) { add(); const to = bets.get(e.seat); if (h.by_dice) antes.push([p, to]); else if (flip || h.bomb) Q.push([() => { wager(p, to); sound(() => snd.call(pan(p), .6)); }, 140]); else blinds.push(() => { wager(p, to); if (e.type == 'straddle') speak(p, 'Straddle'); }); }
      else if (e.type == 'street' && !(e.name in STREET)) {
        if (!fresh) { collect(); continue; }
        if (h.bomb) { // everybody's chips land in the middle as one pile, before the cards
          bets.clear(); if (h.by_dice) rolls(Q, h, antes);
          Q.push([() => {}, 340], [() => { sweep(); sound(() => snd.bet(0, true)); }, 340], [() => {
            setPot(!h.done && h.pots.length > 1 ? h.pots.map(x => x.amount) : [pot]); if (rush) return;
            thud(); if (!calm && !document.hidden) potEl.querySelectorAll('span').forEach(v => v.animate([{scale: 1}, {scale: 1.3, offset: .3}, {scale: 1}], {duration: 420, easing: 'ease-out'})); // the number, not potEl: its place on the table would grow too
          }, 420]);
        } else Q.push([() => blinds.forEach(f => f()), 260]);
        deal(Q, h);
      } else if (e.type == 'run_twice') {
        collect(); Q.push([() => { two = true; cover(); note('Running it twice', 1500); live('Running it twice'); const at = potEl.at && xf(...potEl.at); words(); if (at && !rush && !calm && !document.hidden) potEl.animate([{transform: at}, {transform: xf(...potEl.at)}], {duration: 460 / PACE, easing: EASE}); /* up, together with the board */ bEl.forEach(c => { const [x, y, , s] = bpos(c); mv(c, x, y, {s}); }); }, 700]);
      } else if (e.type == 'street' && e.run) {
        let L = []; const n = STREET[e.name]; // straight to its place in its own row
        Q.push([() => {
          const base = bEl.filter(c => !c.run).length, at = base + bEl.filter(c => c.run == e.run).length;
          L = h.boards[e.run - 1].slice(at, at + n).map((cd, j) => { const c = boardCard(cd.card, at + j, e.run), [x, y, , s] = bpos(c); face(c, cd.card); slideIn(c, x, y, 0, 30, 0, 0, s); return c; });
        }, 220], [() => { L.forEach(c => turnUp(c)); sound(() => snd.flip()); hint(); odds(); }, 400]);
      } else if (e.type == 'die') { const at = h.log.slice(0, h.log.indexOf(e)).filter(x => x.type == 'die'); Q.push([() => {}, 0], ...throwDie(e.n, at.some(x => x.n == e.n), at.length + 1));
      } else if (e.type == 'street') {
        collect(); if (h.dice && e.name != 'flop') continue; // a die, the next line of the log
        const n = h.dice ? 5 : STREET[e.name]; if (once) { const t = once; once = ''; Q.push([() => { note(t, 2000); live(t); }]); }
        if (shows) Q.push([() => odds(), 500]), shows = 0;
        if (peeled && e.name == 'river') { // the pause was made while it was on offer. If somebody has peeled it, it turns over where it lies, large, and goes to its place
          if (peel.on()) { landing(Q, h); continue; }
        } else Q.push([() => {}, runout ? {river: 2200, centre: 1700, middle: 1700, turn: 1500, edges: 1500, sides: 1500}[e.name] || 500 : 500]);
        // The flop is laid down as one stack, turned over, then spread; turn and river just slide in and turn over.
        let at, L = [];
        if (squared(h.game) && double(h)) { // by the hand, as the table may still show the one before: a flip after two squares has one. Each to its own place, then both squares turn over at once, clockwise
          for (let j = 0; j < 2 * n; j++) Q.push([() => { const run = 1 + (j >= n), k = bEl.filter(c => c.run == run).length, c = boardCard(h.boards[run - 1][k].card, k, run); L.push(c); dealTo(c, bpos(c)); }, j < 2 * n - 1 ? 60 : 260]);
          for (const j of {corners: [0, 1, 3, 2], edges: [0, 2, 3, 1]}[e.name] || [0]) Q.push([() => { for (const c of [L[j], L[n + j]]) turnUp(c, n > 1 ? 340 : 760); sound(() => snd.flip()); }, n > 1 ? 220 : 800]);
          Q.push([() => { hint(); odds(); }, n > 1 ? 180 : 100]); continue;
        }
        if (double(h)) { // one row after the other, then all turn over
          for (const run of [1, 2]) Q.push([() => { at = bEl.filter(c => c.run == run).length; h.boards[run - 1].slice(at, at + n).forEach((cd, j) => { const c = boardCard(cd.card, at + j, run), [x, y, , s] = bpos(c); L.push(c); slideIn(c, x, y, 0, 30, 0, 0, s); }); }, run == 1 ? 120 : 240]);
          Q.push([() => { L.forEach(c => turnUp(c)); sound(() => snd.flip()); hint(); odds(); }, 400]); continue;
        }
        if (squared(h.game)) { // each to its own place, then they turn over one by one, clockwise. The centre lies there for a moment and turns slowly
          for (let j = 0; j < n; j++) Q.push([() => { const cd = h.board[bEl.length], c = boardCard(cd.card, bEl.length, 0); L.push(c); dealTo(c, bpos(c)); }, j < n - 1 ? n > 4 ? 45 : 80 : n > 1 ? 240 : 600]);
          for (const j of {corners: [0, 1, 3, 2], edges: [0, 2, 3, 1], sides: [0, 1, 3, 5, 7, 6, 4, 2], middle: [0, 1, 3, 2]}[e.name] || [0]) Q.push([() => { turnUp(L[j], e.name == 'middle' ? 460 : n > 1 ? 340 : 760); sound(() => snd.flip()); }, e.name == 'middle' ? 420 : n > 4 ? 150 : n > 1 ? 220 : 800]);
          Q.push([() => { hint(); odds(); }, n > 1 ? 180 : 100]); continue;
        }
        Q.push([() => { at = bEl.length; L = h.board.slice(at, at + n).map((cd, j) => { const c = boardCard(cd.card, at + j, 0); slideIn(c, bx(at), g.board, 0, g.bw * .7, 0); return c; }); }, 200]);
        Q.push([() => { L.forEach(c => turnUp(c)); sound(() => snd.flip()); }, n > 1 ? 190 : 0]);
        if (n > 1) Q.push([() => L.forEach((c, k) => k && mv(c, bx(at + k), g.board, {ms: 460})), 200]);
        Q.push([() => { hint(); odds(); }, 300]);
      } else if (e.type == 'fold') { Q.push([() => { speak(p, 'Fold', true); p.el.classList.add('out'); sound(() => snd.fold(pan(p), p.i ? .5 : 1)); if (e == decided) return; if (p.peek) past(p); else if (p.i) mucked(p); else if (p.ce.length) fold(rush); }]); }
      else if (e.type == 'check') { Q.push([() => { speak(p, 'Check'); sound(() => snd.knock(pan(p), p.i ? .5 : 1)); if (!p.i) buzz([14, 70, 14]); }]); }
      else if (e.type == 'join') continue;
      else if (['call', 'bet', 'raise', 'complete'].includes(e.type)) {
        e.type == 'call' ? add() : bets.set(e.seat, e.amount); const to = bets.get(e.seat), q = mate(e) != null && who(mate(e)); if (q) bets.set(q.seat, to);
        push(() => Math.max(wager(p, to, e.type), q ? wager(q, to, 'join') : 0));
      }
      else if (e.type == 'show') {
        collect(); const L = codes(h.players.find(x => x.seat == e.seat)?.cards || []);
        if (p.i && !h.roll) { const first = !shows++; Q.push([() => { reveal(p, L); if (first || !flip) sound(() => snd.flip(pan(p))); }, flip ? 60 : 420]); }
      } else if (e.type == 'muck') { collect(); if (p.i && !h.roll) Q.push([() => { mucked(p); if (p.peek) { unpeek(p); drew(p); } }, 200]); }
      else if (e.type == 'win' && !seen++) { collect(); finish(Q, h); }
    }
    return Q;
    // An all in holds the table for a moment, but only when it turns out to be one.
    function push(f) { Q.push([() => { const wait = f(); if (wait && queue && !rush) queue.unshift([() => {}, wait]); }]); }
  }
  /* ---------- Crayfish: a die takes a card of the board out ---------- */
  let thrown = 0; // how many of the dice this page has shown
  const die = mountDie({stage, calm, geo: () => g, rushing: () => rush, put, mv, note: (t, ms) => note(t, ms), live: t => live(t), after() { hint(); odds(); },
    // Below the board, where on a big screen the words are; with two boards on a phone the pot is there, so below that.
    spot: () => { const y = two ? bpos({k: 2, run: 2})[1] + g.bw * .55 : g.board + g.bw * .7; return g.big ? [g.cx, y + 30] : two ? [g.cx, potEl.at[1] + 28] : [g.cx, y + 24]; }});
  const throwDie = (n, again, count) => { const L = die.steps(n, () => [...bEl, ...rEl].filter(c => c.k == n - 1 && !(c.out && c.out != n)), again), f = L.at(-1)[0]; L.at(-1)[0] = () => { thrown = count; f(); }; return L; };
  /** Dice bomb: everybody's die falls at once where their chips go next. Then the chips of all, and the cards by number. */
  function rolls(Q, h, antes) {
    const {kind, thrown} = h.by_dice, mine = thrown.find(d => d.seat == S.you.seat), cards = n => n + (n > 1 ? ' cards' : ' card'), of = n => [kind != 'cards' && `${n} BB`, kind != 'pay' && cards(n)].filter(Boolean).join(', ');
    const L = die.together(() => thrown.map(({seat, n}) => { const {i} = P[seat], [x, y] = g.bets[i]; return [[x + 7 * Math.sign(Math.round((g.cx - x) / 40)), y] /* clear of the plates */, g.seats[i], n]; })), knock = L[1][0];
    L[1][0] = () => { knock(); if (rush) return; const t = mine ? `You rolled ${mine.n}: ${of(mine.n)}` : 'Dice bomb'; note(t, 1500); msg.hint = 'dice'; words(); live(t); }; Q.push(...L); // not before they lie still
    Q.push([() => { die.clear(); for (const [p, to] of antes) { wager(p, to); const {n} = thrown.find(d => d.seat == p.seat); if (p.stack) speak(p, kind == 'cards' ? cards(n) : `${n} BB`); } sound(() => snd.call(.5, .8)); }, 420]);
  }
  /* ---------- roll for it: the last decision left to chance, for the whole table to watch ---------- */
  const dice = $('.dice');
  function putDice() {
    const low = msg.classList.contains('low'), side = square && g.big, w = side ? Math.min(360, g.side) : g.big ? 360 : Math.min(208, g.felt[2] - 78);
    dice.style.width = w + 'px'; dice.style.marginLeft = -w / 2 + 'px'; put(dice, side ? g.mx : g.cx, side ? Math.max(g.msg, msg.at?.[1] || 0) + 50 : low ? g.seats[1][1] + 32 : (two && !double(H) ? g.board + g.bw * 1.2 + 24 : g.msg) + (g.big ? 34 : 46));
  }
  function hush(on) { stage.classList.toggle('hush', on); stage.classList.toggle('narrow', on && !g.big && g.w < 375 && holding() > 5); if (!on) dice.classList.remove('on'); }
  /** What calling wins or loses, from the open hands. The sums are the log's, so side pots count. */
  function worth(h) {
    const {seat} = h.roll, paid = new Map(h.players.map(p => [p.seat, 0])), bets = new Map(), dead = {}, apart = byDice(h), out = new Set(), add = (s, n) => { paid.set(s, (paid.get(s) || 0) + n); bets.set(s, (bets.get(s) || 0) + n); };
    const end = h.log.findLastIndex(e => e.seat == seat && ['call', 'fold'].includes(e.type)), pick = h.log[end];
    for (const e of h.log.slice(0, end)) {
      if (e.type == 'street') { if (e.name in STREET || noCards(e.name)) bets.clear(); }
      else if (e.type == 'ante' && apart) dead[e.seat] = e.amount; // nobody has to match it
      else if (['blind', 'straddle', 'ante', 'bring_in', 'call'].includes(e.type)) add(e.seat, e.amount);
      else if (['bet', 'raise', 'complete'].includes(e.type)) add(e.seat, e.amount - (bets.get(e.seat) || 0));
      else if (e.type == 'fold') out.add(e.seat);
    }
    const cost = pick.type == 'call' ? pick.amount : Math.min(Math.max(...bets.values()) - (bets.get(seat) || 0), h.players.find(p => p.seat == seat).stack); add(seat, cost);
    const split = splitOf(h.game), boards = (double(h) ? h.boards : [h.board]).map(b => codes(left(h, b))), each = part => boards.map((board, on) => ({part, board, on, of: boards.length})); // of two boards each decides half of a part, unless it needs none
    const parts = split ? split.flatMap(x => FIVE.includes(x) ? [{part: x, board: boards[0], on: 0, of: 1}] : each(x)) : each(), whole = split?.length || 1;
    const In = h.players.filter(p => !out.has(p.seat)).map(p => ({seat: p.seat, v: parts.map(({part, board}) => (part ? partHand(part, h.game, openOf(h, p.seat), board) : best(h.game, openOf(h, p.seat), board))?.k ?? -1)}));
    let from = 0; const bid = h.log.reduce((n, e) => n + (e.type == 'bid' ? e.amount : 0), 0), pots = [], raw = []; let bids = Object.values(dead).reduce((a, b) => a + b, bid); // bids and dice lie in the first pot
    for (const to of [...new Set(In.map(p => paid.get(p.seat)))].sort((a, b) => a - b)) {
      const pot = [...paid.values()].reduce((n, x) => n + Math.min(x, to) - Math.min(x, from), bids), L = In.filter(p => paid.get(p.seat) >= to); from = to; bids = 0;
      if (to && [...paid.values()].filter(x => x >= to).length < 2) continue; // nobody called that
      raw.push([pot, L.map(p => p.seat)]);
    }
    for (const [pot, who] of apart ? cutPots(raw, dead, tooFew(h, dead), bid) : raw) {
      const L = In.filter(p => who.includes(p.seat)), me = L.find(p => p.seat == seat);
      const share = i => { const top = Math.max(...L.map(p => p.v[i])); return top < 0 && i != parts[i].on ? share(parts[i].on) : me.v[i] == top ? 1 / L.filter(p => p.v[i] == top).length : 0; }; // all bust: the Omaha hand takes that part too
      pots.push([pot, me ? parts.reduce((n, {of}, i) => n + share(i) / of, 0) / whole : 0]);
    }
    const off = less({kind: h.kind}, pots.map(([n]) => n)); // what a call would have paid, also when it was a fold
    return {back: Math.round(pots.reduce((n, [pot, part], i) => n + (pot - off[i]) * part, 0)), cost};
  }
  // Whoever was still in lies open, also a hand that the roll folded.
  const openOf = (h, seat) => { const a = codes(S.shown[seat] || []), b = codes(h.players.find(p => p.seat == seat).cards); return a.length == b.length && !a.includes(null) ? a : b; };
  const rollWord = r => `${r.roll}: ${nameOf(r.seat)} ${r.picked}${r.seat == S.you.seat ? '' : 's'}`;
  /** The hands turn over, the bar shows the good side, and a marker goes back and forth, slower and slower, until it stops on the roll. */
  function rolled(Q, h) {
    const r = h.roll, who = P[r.seat], say1 = t => { msgBase = t; baseNote(); live(t); }, [call, fold] = dice.children, mark = dice.lastChild; let anim = null;
    const In = h.players.filter(p => !openOf(h, p.seat).includes(null) ).sort((a, b) => (a.seat == r.seat) - (b.seat == r.seat));
    Q.push([() => { hush(true); words(); speak(who, 'Roll', true); say1(`${nameOf(r.seat)} roll${r.seat == S.you.seat ? '' : 's'} for it`); }, 450]);
    for (const p of In) Q.push([() => { if (p.seat != S.you.seat) /* yours lies open already, but every page keeps the same time */ reveal(P[p.seat], openOf(h, p.seat)); sound(() => snd.flip(pan(P[p.seat]))); }, 420]);
    Q.push([() => {}, 250], [() => {
      const {back, cost} = worth(h), net = back - cost, wide = g.big ? square ? Math.min(360, g.side) : 360 : 200; dice.dataset.good = net > 0 ? 'call' : net < 0 ? 'fold' : '';
      [[call, 'Call', r.call], [fold, 'Fold', 100 - r.call]].forEach(([e, t, n]) => { e.style.width = n + '%'; e.className = ''; e.textContent = wide * n / 100 < 62 ? '' : `${t} ${n}%`; });
      mark.style.translate = '-9%'; putDice(); dice.classList.add('on'); /* a third of a big pot can be more than the call costs */ say1(back ? `Calling costs ${fmt(cost)} and gets ${fmt(back)} back` : `Calling loses ${fmt(cost)}`);
    }, 1200]);
    const at = r.roll - .5;
    if (calm) Q.push([() => { mark.style.translate = at + '%'; }, 900]);
    else {
      const from = Math.random() < .5 ? 0 : 100, stops = [from, 100 - from, from, 100 - from, from, 100 - from, at], ms = [190, 220, 270, 350, 480, 2500], all = ms.reduce((a, b) => a + b); // from either side, so nobody can tell early
      ms.forEach((t, i) => Q.push([() => {
        if (!i) { mark.style.translate = at + '%'; let t = 0; if (!rush && !document.hidden) anim = mark.animate(stops.map((x, n) => { const k = {translate: x + '%', offset: t / all, easing: n == 5 ? 'cubic-bezier(.16,.6,.3,1)' : n ? 'linear' : 'ease-in'}; t += ms[n] || 0; return k; }), {duration: all * pace}); }
        else sound(() => { snd.tick(0); buzz(6); });
      }, t]));
      Q.push([() => anim?.finish(), 300]);
    }
    Q.push([() => { (r.picked == 'call' ? fold : call).className = 'lost'; say1(rollWord(r)); if (!rush) buzz([20, 60, 30]); }, 1500], [() => { hush(false); who.word = ''; rest(who); }, 200]);
  }
  /** Everybody has thrown one or two cards away, or split their cards. Yours are the cards that are gone from the newest state. `L`: the entries, one for each player still in. */
  function picked(Q, L, h) {
    Q.push([() => { live(picksOf(L[0].type, h.game).did); sound(() => L[0].type == 'split' ? snd.tick(0) : snd.fold(0, 1)); L.forEach(e => pickedBy(P[e.seat], e, h)); }, 450]);
  }
  function pickedBy(p, e, h) {
    const have = codes(p.peek && shownMe(p.seat) || h.players.find(x => x.seat == p.seat)?.cards || []);
    if (e.type == 'split') { const L = p.i && !p.peek || have.includes(null) ? [] : order(have); p.cut = cutOf(h.game); p.ce.sort((a, b) => L.indexOf(a.code) - L.indexOf(b.code)).forEach((c, i) => { c.sel = false; if (!p.i) c.style.zIndex = 30 + i; }); refan(p); if (!p.i) { hint(); hinted = false; /* a draw may come */ } return; }
    const out = p.i && !p.peek ? p.ce.slice(-G(h.game).discard) : p.ce.filter(c => have.length ? !have.includes(c.code) : c.sel), rest = p.ce.filter(c => !out.includes(c)); if (!out.length) return;
    p.ce = out; mucked(p); p.ce = rest; rest.forEach(c => { c.sel = false; c.classList.toggle('fan', rest.length > 2); }); refan(p); if (!p.i) hint();
  }
  /** What you hold after each pass and what you know of it, worked back from the newest state: [{hand, gave, to}]. */
  const passes = h => { let hand = codes(h.players.find(p => p.seat == S.you.seat && p.person == S.you.id)?.cards || []); return (h.players.find(p => p.seat == S.you.seat)?.passed || []).toReversed().map(x => { const now = {...x, hand}; hand = [...hand.filter(c => !x.got.includes(c)), ...x.gave]; return now; }).reverse(); };
  const suited = L => [...L].sort(high).map(c => (c[0] == 'T' ? '10' : c[0]) + {s: '\u2660', h: '\u2665', d: '\u2666', c: '\u2663'}[c[1]]).join(' ');
  /** Everybody's cards go to whom they are for at the same time, as backs. `L`: the entries of one pass, one for each player still in. */
  function passed(Q, h, L) {
    const round = h.log.slice(0, h.log.indexOf(L[0])).filter(e => e.type == 'street' && e.name in PASS).length - 1, mine = L.some(e => e.seat == S.you.seat) ? passes(h)[round] : null;
    const leaving = p => { // the cards that go: yours are known, so are those of somebody who shows you theirs
      const n = L[0].count, have = p.i ? p.peek ? codes(shownMe(p.seat) || []) : [] : mine?.hand || [], out = have.length && !have.includes(null) ? p.ce.filter(c => c.code && !have.includes(c.code)) : [];
      return out.length == n ? out : p.ce.slice(-n);
    };
    Q.push([() => { gets(); for (const e of L) if (!P[e.seat].i) leaving(P[e.seat]).forEach(c => c.classList.remove('up', 'flat')); }, mine ? 170 : 0], [() => {
      const go = new Map(L.map(e => [e.to, {from: P[e.seat], cards: leaving(P[e.seat])}])), all = [...go.values()].flatMap(x => x.cards);
      for (const [seat, {from, cards}] of go) {
        const p = P[seat], w = p.i ? g.sw : g.hw, own = !p.i && mine, codesNew = own ? [...mine.got] : p.peek ? codes(shownMe(p.seat) || []).filter(x => x && !p.ce.some(c => c.code == x)) : [];
        const news = cards.map((c, i) => { const [x, y, r, s] = c.at, n = mkCard(w, (p.i ? '' : 'mine ') + 'fan'); put(n, x, y, r, s * (from.i ? g.sw : g.hw) / w); if (codesNew[i]) face(n, codesNew[i]); n.news = true; return n; });
        p.next = [...p.ce.filter(c => !all.includes(c)), ...news]; if (own) p.next.sort((a, b) => high(a.code, b.code));
      }
      all.forEach(drop);
      for (const seat of go.keys()) {
        const p = P[seat]; p.ce = p.next; p.next = null;
        p.ce.forEach((c, i) => { c.sel = false; c.style.zIndex = p.i ? c.news ? 26 : '' : 30 + i; });
        p.ce.forEach((c, i) => { const [x, y, r, s] = spotOf(p, i); mv(c, x, y, {r, s, ms: 520, ease: 'cubic-bezier(.4,.05,.3,1)'}); });
      }
      sound(() => snd.fold(0, .8));
    }, 540], [() => {
      for (const e of L) if (P[e.seat].word == 'Ready') { P[e.seat].word = ''; rest(P[e.seat]); }
      for (const e of L) for (const c of P[e.seat].ce) {
        if (!c.news) continue; c.news = false; if (P[e.seat].i) c.style.zIndex = P[e.seat].peek ? 25 : '';
        if (c.code) { turnUp(c); if (!rush && !P[e.seat].i) { c.classList.add('fresh'); setTimeout(() => c.classList.remove('fresh'), 2400); } }
      }
      if (!mine) return; if (!rush) sound(() => snd.flip()); hint(); grab(me());
      const t = `You passed ${suited(mine.gave)} to ${nameOf(mine.to)}`, from = L.find(e => e.to == S.you.seat), got = `${from.count} from ${nameOf(from.seat)}`; if (rush) return;
      const both = `${got}, ${suited(mine.gave)} to ${nameOf(mine.to)}`;
      note(got, 1800); msg.pass = both; live(`${got}. ${t}`); setTimeout(() => { if (!bye.signal.aborted && msg.firstChild.textContent == got) { note(t, 3000); msg.pass = both; } }, 1700);
    }, 320]);
  }
  /** One entry of Drawmaha's draw: cards go, new ones come, or one card face up that is kept or swapped. */
  /* The deck ran out: what goes back in is said before the next card comes, and it stays long enough to be read. After a draw that is before its new cards.
     SHUFFLE in poker/table.py has the time. */
  const BACK = {discards: 'Discards shuffled back in', folded: 'Folded cards shuffled back in', both: 'Folded cards and discards shuffled back in'};
  const putBack = (log, e) => { const L = log.slice(log.indexOf(e) + 1), n = L.findIndex(x => x.type != 'reshuffle'); return n < 0 ? L : L.slice(0, n); };
  const lastDraw = (log, e) => ['draw', 'draw_keep'].includes(log.slice(0, log.indexOf(e)).findLast(x => x.type != 'reshuffle')?.type);
  function backIn(Q, L) { if (!L.length) return; const t = BACK[L.every(e => e.of == L[0].of) ? L[0].of : 'both']; Q.push([() => { note(t, 2600); live(t); }, 1500]); }
  function drawn(Q, h, p, e, back) {
    const have = codes(p.peek && shownMe(p.seat) || h.players.find(x => x.seat == p.seat)?.cards || []), hid = p.i && have.includes(null);
    const toss = L => { const rest = p.ce.filter(c => !L.includes(c)); p.ce = L; mucked(p); p.ce = rest; refan(p); };
    const get = code => { const c = mkCard(p.i ? g.sw : g.hw, (p.i ? '' : 'mine') + ' fan'); p.ce.push(c); if (code) face(c, code); return c; };
    // Your fan stays in order while the new cards come in: each goes straight to its own place. The open one lies apart, last.
    const tidy = () => { if (!p.i && p.ce.every(c => c.code)) [...p.ce.slice(0, p.cut), ...p.ce.slice(p.cut).sort((a, b) => !!a.offer - !!b.offer || high(a.code, b.code))].forEach((c, i) => { p.ce[i] = c; c.style.zIndex = c.offer ? 40 : 30 + i; }); };
    const deal = n => { for (let k = 0; k < n; k++) Q.push([() => {
      const c = get(hid ? null : have.find(x => !p.ce.some(y => y.code == x))); tidy(); refan(p); dealTo(c, spotOf(p, p.ce.indexOf(c)));
      if (c.code) setTimeout(() => { turnUp(c); if (!rush) snd.flip(); }, rush ? 0 : 150);
    }, 110]); };
    if (e.type == 'draw') {
      Q.push([() => {
        speak(p, e.count ? 'Draws ' + e.count : 'Stands pat'); if (!e.open && !p.peek) drew(p, [e.count]); if (!e.count) return sound(() => snd.knock(pan(p), p.i ? .5 : 1));
        let L = hid ? p.ce.slice(p.cut, p.cut + e.count) : p.ce.filter(c => have.length ? !have.includes(c.code) : c.sel); if (L.length != e.count) L = p.ce.slice(p.cut, p.cut + e.count);
        toss(L); sound(() => snd.fold(pan(p), .5));
      }, e.count ? 420 : 500]);
      backIn(Q, back); if (!e.open) deal(e.count);
    } else if (e.type == 'draw_open') {
      Q.push([() => { const c = get(e.card.card); c.offer = c.pub = true; c.style.zIndex = 40; const [x, y, r, s] = spotOf(p, p.ce.length - 1); slideIn(c, x, y, r, 60, 0, 0, s); }, 320],
        [() => { p.ce.forEach(c => { if (c.offer) turnUp(c); }); sound(() => snd.flip(pan(p))); }, 350]);
    } else {
      Q.push([() => {
        const c = p.ce.find(c => c.offer); speak(p, e.keep ? 'Keeps it' : 'Swaps it'); if (!p.peek) drew(p, [1]); if (!c) return;
        c.offer = false; if (p.i) c.style.zIndex = ''; if (e.keep) { tidy(); refan(p); } else toss([c]);
      }, 350]);
      backIn(Q, back); if (!e.keep) deal(1);
    }
    Q.push([() => { if (!p.i) hint(); }, 250]);
  }
  function boardCard(code, k, run, cls) { const c = mkCard(g.bw, cls); c.classList.toggle('short', square == 4 || duo); c.k = k; c.run = run; face(c, code); (cls ? rEl : bEl).push(c); return c; }
  // Your own fan is held in order, high to low.
  const high = (a, b) => RANKS.indexOf(b[0]) - RANKS.indexOf(a[0]) || (a[1] < b[1] ? -1 : 1);
  const order = L => { const cut = mine()?.split ? cutOf(H.game) : 0; return L.length < 3 && !taskOf(H?.game) || L.includes(null) ? L : [...L.slice(0, cut).sort(high), ...L.slice(cut).sort(high)]; };
  function deal(Q, h) {
    stir?.();
    const n = Math.max(...h.players.map(p => p.cards.length));
    for (let k = 0; k < n; k++) for (const hp of h.players) if (k < hp.cards.length) Q.push([() => {
      const p = P[hp.seat], n = hp.cards.length; p.cut = hp.split && h.kind == 'flip' ? cutOf(h.game) : 0; const c = mkCard(p.i ? g.sw : g.hw, (p.i ? '' : 'mine') + (n > 2 ? ' fan' : '')); p.ce.push(c);
      if (!p.i) { face(c, order(codes(hp.cards))[k]); c.style.zIndex = 30 + k; }
      dealTo(c, spot(p, k, n));
    }, n > 2 ? 40 : 75]);
    if (!h.players.some(p => p.seat == S.you.seat)) return;
    Q.push([() => {}, 230], [() => sound(() => snd.flip())]);
    for (let k = 0; k < h.players.find(p => p.seat == S.you.seat).cards.length; k++) Q.push([() => { const c = me().ce[k]; if (c) turnUp(c); }, n > 2 ? 50 : 70]);
    Q.push([() => { grab(me()); hint(); }]);
  }
  function clearHand(still) {
    auction.clear(); hush(false); home(true); strike(); marked([]); netted(); pips();
    for (const p of P) { still ? p.ce.forEach(drop) : mucked(p); p.ce = []; p.cut = 0; unpeek(p); drop(p.chips); p.chips = null; p.bet = 0; p.word = ''; rest(p); debt(p, 0); drew(p); p.el.classList.remove('win', 'out'); }
    noOdds(); faded = two = false; words(); [...bEl, ...rEl].forEach(c => still ? drop(c) : retire(c, fade(c, 220))); bEl = []; rEl = []; thrown = 0; die.clear();
    msgBase = outcomeText = ''; baseNote(); $('.made').textContent = ''; setPot([], true);
  }
  const call = mountCall(root, stage, {live: t => live(t), sound: () => snd.game(), over: () => baseNote()}), callOf = h => ({hand: h.hand, game: h.game, double: !!h.double, bomb: !!h.bomb, dice: !!h.by_dice, limit: switched(S, h), facts: factsOf(h)});
  const readCall = [() => { const ms = rush || H?.kind == 'flip' ? 0 : call.left(); if (ms) queue.unshift([() => {}, Math.max(20, ms)], readCall); }];
  function newHand(h, log) {
    call.next({...callOf(h), parts: !g.big && squared(h.game) && double(h) ? partsOf(h.game, {double: true})?.pot.map(x => x.replace(/ 1\/\d$/, '')).join(' + ') : ''}, S, shortName(h.game, h.double));
    const paid = new Map(); log.forEach(e => { if (['blind', 'straddle', 'ante', 'bring_in'].includes(e.type)) paid.set(e.seat, (paid.get(e.seat) || 0) + e.amount); });
    const won = h.done ? result(h)?.won : null; // a flip arrives finished
    return [[() => clearHand(), 250],
      [() => { seats(false); h.players.forEach(hp => { const p = P[hp.seat]; p.stack = hp.stack + (paid.get(hp.seat) || 0) - (won?.get(hp.seat) || 0); money(p); }); H = h; two = double(h); shape(); words(); print(); reading(h); if (h.kind == 'flip') return P.forEach(p => { if (p.name && !h.players.some(x => x.seat == p.seat)) { p.word = 'Not in'; rest(p); p.el.classList.add('out'); } }); btnSeat = h.button; btn.hidden = false; const at = buttonAt(P[h.button].i); btn.at ? mv(btn, ...at, {ms: 600}) : put(btn, ...at); }, 400], [() => call.show(rush)],
      ...steps(h, log, true), readCall];
  }
  function reveal(p, L) {
    if (p.peek) { unpeek(p); drew(p); } fit(p, L); if (G(H.game).team) p.tag.textContent = ''; // the open cards lie on it
    p.ce.forEach((c, i) => {
      if (!L[i]) return;
      face(c, L[i]); const at = spot(p, i, L.length, true);
      if (c.open) return place(c, ...at);
      c.open = true; c.style.zIndex = 25; turnUp(c); mv(c, at[0], at[1], {r: at[2], s: at[3], ms: 380, ease: SNAP});
    });
    if (p.i == 3) words();
    cover();
  }
  // Somebody shows you their cards, and nobody else. No EV is worked out from them, and they turn face down again when the hand ends, unless they are shown.
  function peek(p, L, still, folded) {
    p.peek = true; fit(p, L); p.el.classList.toggle('beside', beside(p)); p.el.classList.toggle('far', btnSeat == p.seat);
    p.ce.forEach((c, i) => {
      c.open = c.sel = c.pub = false; c.offer = offered(H) == p.seat && i == L.length - 1; c.style.zIndex = c.offer ? 40 : 25;
      if (!L[i]) { if (c.code) blank(c); return; }
      if (c.code != L[i]) { const up = c.classList.contains('up'); face(c, L[i]); if (up) return; }
      still ? upNow(c) : turnUp(c);
    });
    p.ce.forEach((c, i) => still && place(c, ...spotOf(p, i))); refan(p);
    folded && !S.shown[p.seat] /* paid for, so it is to be read */ ? past(p) : p.ce.forEach(c => c.classList.remove('past')); cover();
  }
  /** Open cards beside the board may reach over the words on the felt: half a word says less than none. */
  function covers(m) {
    if (!m.at || m.hidden) return false; const [x, y] = m.at, w = m.firstChild.offsetWidth / 2, h = m.firstChild.offsetHeight / 2;
    return P.some(p => p.i && p.ce.some((c, i) => { if (!p.peek && !c.open && !c.offer) return false; const [cx, cy, , z = 1] = spotOf(p, i); return Math.abs(cx - x) < w + g.sw * z / 2 + 3 && Math.abs(cy - y) < h + g.sw * z * .7 + 2; }));
  }
  const cover = () => { marks.forEach(m => m.classList.toggle('covered', covers(m) || !g.big && two && !double(H) && m.classList.contains('made-of') /* the second row lies there */)); inform(); };
  function unpeek(p) { if (!p.peek) return; p.peek = false; p.ce.forEach(c => c.classList.remove('past')); p.el.classList.remove('beside', 'far'); cover(); }
  const past = p => p.ce.forEach(c => c.classList.add('past')); // folded, but still for you to see
  function peekWord(p, L) {
    const all = !!S.shown[p.seat], v = !L.includes(null) && !(all && inHand(p).folded) /* some of a hand that is gone */ && held({cards: L.map(card => ({card})), folded: false}, {}), only = document.createElement('small');
    only.textContent = all ? 'Shown' : 'Only you'; only.title = all ? 'Everybody sees this' : 'Only you see these cards'; p.dw.classList.add('own');
    p.dw.replaceChildren(v?.word ? v.word[0].toUpperCase() + v.word.slice(1) : '', only);
  }
  // As many card elements as there are cards.
  function fit(p, L) {
    if (p.ce.length != L.length) { p.ce.forEach(drop); p.ce = L.map((_, i) => { const c = mkCard(p.i ? g.sw : g.hw, p.i ? '' : 'mine'); if (!p.i) c.style.zIndex = 30 + i; put(c, ...spot(p, i, L.length, false)); return c; }); }
    p.ce.forEach(c => c.classList.toggle('fan', L.length > 2));
  }

  /* ---------- EV: all in with every hand face up, what each player gets back on average stands where the stack was ---------- */
  // From the open cards and the pots only, never from the server. Every possible ending from the flop on, before it a large sample.
  let oddsKey = '';
  const outs = mountOuts({cfg, setLook, suit: SUIT, name: seat => { const at = s => calls(S, S.people.find(x => x.seat == s) || {name: nameOf(s)}), q = mateOf(H, seat); return q == null ? at(seat) : `${at(seat)} and ${at(q)}`; }}); $('.made').before(outs.el);
  function noOdds() { oddsKey = ''; outs.see(null); for (const p of P) if (p.eq) { p.eq = null; money(p, true); } }
  /** The outs, from the same open cards, in the biggest pot that is still played for: of those you are in, if you are in one. Run twice, for the board that is being dealt. */
  function helpful(In, hands, runs, boards, dead) {
    if (bEl.some(c => !c.classList.contains('up'))) return; // still face down on the table
    const live = H.pots.map((x, i) => ({n: x.amount, i, who: In.flatMap((p, j) => x.seats.includes(p.seat) ? [j] : [])})).filter(x => x.who.length > 1), mine = In.findIndex(p => p.seat == S.you.seat && !S.you.watching);
    const pot = [...live].sort((a, b) => b.who.includes(mine) - a.who.includes(mine) || b.n - a.n)[0]; if (!pot) return outs.see(null);
    const parts = square ? ['line', ...(splitOf(H.game) || []).slice(1)] : H.by_dice && H.by_dice.kind != 'pay' ? ['any'] : splitOf(H.game), side = i => { const t = SIDES(H)[i]; return t[0].toUpperCase() + t.slice(1); };
    const due = runs.map((run, i) => ({run, cards: boards[i], dead: dead(run), name: double(H) ? side(i) : '', title: two && !double(H) ? ['First', 'Second'][i] + ' board' : ''})).filter(b => b.cards.length < full(H.game));
    const hits = outs.see({hand: H.hand, parts, hands, seats: In.map(p => p.seat), me: pot.who.includes(mine) ? mine : -1, boards: double(H) ? due : due.slice(0, 1), lying: bEl.map(c => [c.run || 0, c.code]), square, pot: {who: pot.who, name: live.length < 2 ? '' : pot.i ? 'Side pot' : 'Main pot'}});
    if (outs.open()) { lookedAt = H.hand; root.classList.add('over'); }
    for (const [run, code] of hits) { const c = bEl.find(c => (c.run || 0) == run && c.code == code); if (!c.marked) { c.marked = true; c.classList.add('came'); setTimeout(() => c.classList.remove('came'), 1900); } }
  }
  async function odds() {
    if (!H || cfg.odds == 'off' || P.some(p => p.peek) || !gameOf(H.game)) return noOdds(); // no number rather than a wrong one
    const In = H.players.filter(hp => !hp.folded).map(hp => P[hp.seat]), of = run => bEl.filter(c => !c.run || c.run == run).map(c => c.code);
    if (In.length < 2 || !H.done && H.to_act != null || In.some(p => !p.ce.length || p.ce.some(c => !c.code || !c.classList.contains('up')))) return noOdds();
    // Run twice, each board plays for half of every pot, and the cards of one cannot come on the other.
    const teams = !!G(H.game).team, all = In.slice(); if (teams) In.splice(0, In.length, ...In.filter(p => leads(H, p.seat))); // a team is one hand
    const gone = refused(H.log), hands = In.map(p => [p, ...teams ? [P[mateOf(H, p.seat)]] : []].flatMap(p => p.ce.map(c => c.code))), runs = two ? [1, 2] : [0], boards = runs.map(of), own = run => bEl.filter(c => c.run == run).map(c => c.code);
    helpful(In, hands, runs, boards, run => [...run ? own(3 - run) : [], ...gone]);
    const coming = toThrow(H, thrown); if (!coming && boards.every(b => b.length == full(H.game)) && !all.some(p => p.eq)) return; // an ordinary showdown: nothing left to wait for
    const key = JSON.stringify([H.hand, boards, gone, hands, thrown]); if (key == oddsKey) return; oddsKey = key;
    const off = less(H, H.pots.map(x => x.amount)), pots = H.pots.map((x, i) => ({amount: (x.amount - off[i]) / runs.length, who: In.flatMap((p, i) => x.seats.includes(p.seat) ? [i] : [])})), sum = In.map(() => 0);
    for (const [k, run] of runs.entries()) {
      const w = await chances(square ? [square == 4 ? 'line4' : 'line', ...(splitOf(H.game) || []).slice(1)] : H.by_dice && H.by_dice.kind != 'pay' ? ['any'] : splitOf(H.game), hands, boards[k], [...run ? own(3 - run) : [], ...gone], () => oddsKey == key, pots, H.dice ? {left: coming, out: bEl.filter(c => c.out).map(c => c.k)} : null); if (!w || oddsKey != key) return;
      w.forEach((x, i) => { sum[i] += x; });
    }
    const total = pots.reduce((n, x) => n + x.amount, 0) * runs.length;
    In.forEach((lead, i) => { for (const p of teams ? [lead, P[mateOf(H, lead.seat)]] : [lead]) { p.eq = cfg.odds == 'pct' ? Math.round(100 * sum[i] / total) + '%' : 'EV ' + fmt(sum[i] / (teams ? 2 : 1)); if (p.word == 'All in') p.word = ''; rest(p); money(p); } });
  }

  /* ---------- the river peel: see peel.js ---------- */
  let peeled = null, tookPeel = '', lookedAt = ''; // peeled: what the state before said of it, while its river is being dealt. tookPeel: the hand in which this page has asked for it
  const peel = mountPeel({calm, suit: SUIT, zoom, back: () => backOf(cfg.pat), bend: at => { const id = (S?.hand || S?.house)?.hand; if (id) bend(id, at); }, turn: () => { buzz(12); tell('peel_turn', S.hand ? {hand: S.hand.hand} : {hand: S.house.hand, turn: S.house.turn}); },
    room() { if (S?.house) return house.room(RATIO); // on a phone between the board and your cards, on a wide table where the river goes, on a phone on its side beside the table
      const top = g.board + g.bw * .72 + 8, end = g.hero - g.hw * .78 - 8, from = bx(3) + g.bw / 2 + 16, edge = g.felt[0] + g.felt[2] + 50, at = (x, y, h) => ({x, y, h, w: h * RATIO});
      if (g.big) { const w = Math.min(270, g.seats[5][0] - 90 - from); return at(from + w / 2, g.board, w / RATIO); }
      return end - top < 80 && g.w - edge > 160 ? at((edge + g.w) / 2, g.board, Math.min(170, (g.w - edge - 24) / RATIO)) : at(g.cx, (top + end) / 2, Math.min(150, end - top));
    }});
  stage.append(peel.el); $('.peelit').onclick = () => takePeel();
  const mayPeel = () => !!S?.peel && !S.peel.by && !queue && !!H?.players.some(x => x.person == S.you.id && !x.folded);
  function takePeel() { if (!mayPeel() || tookPeel == H.hand) return; tookPeel = H.hand; $('.peelit').hidden = true; tell('peel', {hand: H.hand}); }
  function peelIt() {
    const p = S?.peel, side = p?.side && {player: 'Player', banker: 'Banker'}[p.side], mine = p?.by == S?.you.id, who = p?.by && calls(S, S.people.find(x => x.id == p.by) || {name: 'Somebody'}), offer = mayPeel() && tookPeel != H.hand, was = peel.on();
    if (offer && cfg.peel == 'always' && !document.hidden) takePeel(); else { if (offer && $('.peelit').hidden) buzz(12); $('.peelit').hidden = !offer; }
    if (p?.by || outs.open()) lookedAt = H?.hand; root.classList.toggle('over', !!H && lookedAt == H.hand); root.classList.toggle('peels', !!side);
    if (queue || house.busy()) return; // still being played, what came before
    peel.see(p?.by ? {hand: side ? S.house.hand + S.house.turn : H.hand, card: p.card.card, mine, who, what: side ? `A card for ${side}` : 'The river'} : null); if (side) house.lift();
    const b = $('.bends'); b.hidden = !p?.by; if (p?.by) { const t = mine ? calm ? 'Tap the card to turn it' : 'Drag an edge. Tap to turn' : `${who} peels ${side || 'the river'}`; b.textContent = `${t}. ${secs(p.deadline)}`; if (!was) live(t); }
  }
  /** It turns over where it lies, for everybody to read, then takes its place in the row. TURNED in poker/table.py knows how long. */
  function landing(Q, h) {
    let c; const [x, y, w] = peel.at(), k = bEl.length;
    Q.push([() => { $('.bends').hidden = true; peel.see(null); c = boardCard(h.board[k].card, k, 0); c.style.zIndex = 37; put(c, x, y, -90, w / g.bw); turnUp(c); mv(c, x, y, {s: w * .8 / g.bw, ms: 340}); sound(() => { snd.flip(); buzz(20); }); }, 760]);
    Q.push([() => { mv(c, bx(k), g.board, {ms: 420}); }, 320], [() => { c.style.zIndex = ''; hint(); odds(); }, 140]);
  }

  /* ---------- the end of a hand ---------- */
  const flipped = () => S.hand?.kind == 'flip';
  const nameOf = seat => seat == S.you.seat ? 'You' : S.people.find(x => x.seat == seat)?.name || H?.players.find(x => x.seat == seat)?.name || '';
  /* Teams: partners have one hand and win the same. The table shows each their own, the words are about both. */
  const mateOf = (h, seat) => h?.players.find(p => p.seat == seat)?.partner ?? null;
  /** Is this the one of the two that is named first? You are, or else the one in the lower seat. */
  const leads = (h, seat) => { const q = mateOf(h, seat); return q == null || seat == S.you.seat || q != S.you.seat && seat < q; };
  /** The cards of a hand, which are those of both partners. */
  const handOf = (h, seat) => [seat, mateOf(h, seat)].flatMap(s => codes(h.players.find(p => p.seat == s)?.cards || []));
  const pairOf = (h, seat) => { const at = s => s == S.you.seat ? 'You' : calls(S, S.people.find(x => x.seat == s) || {name: nameOf(s)}); return `${at(seat)} and ${at(mateOf(h, seat))}`; };
  const merged = (h, wins) => !G(h.game).team ? wins : wins.filter(w => leads(h, w.seat)).map(w => ({...w, amount: 2 * w.amount}));
  function result(h) {
    const won = new Map(); h.wins.forEach(w => won.set(w.seat, (won.get(w.seat) || 0) + w.amount));
    if (!won.size) return null;
    const runs = splitOf(h.game) && h.wins.some(w => w.half && w.hand) ? splits(h) : h.boards && h.wins[0].run ? [1, 2].map(n => ({...outcome(h, h.wins.filter(w => w.run == n), h.boards[n - 1], n), run: n})) : byPot(h);
    return {won, runs, text: runs.length < 2 ? runs[0].text : partNames(h) ? summary(h, won) : outcome(h, h.wins, h.board).text, lit: runs.length > 1 ? {takes: won, all: true} : runs[0]}; // lit: once several parts have been told, no one of them stays lit
  }
  // A split pot, part by part, on each board. The five you hold do not use the board, so they are said once.
  function splits(h) {
    const names = splitOf(h.game), many = !!h.boards, out = [], live = h.players.filter(p => p.cards.length && !p.cards.some(c => !c.card));
    const of = (part, p, n) => partHand(part, h.game, codes(p.cards), codes(left(h, many ? h.boards[n - 1] : h.board))), who = s => s == S.you.seat ? 'You win ' : (!g.big && double(h) ? nameOf(s).split(' ')[0] : nameOf(s)) + ' wins ';
    const say1 = (part, n) => {
      const wins = h.wins.filter(w => w.half == part && (!n || !many || w.run == n)), run = many && n || 0, title = named(part, h.game), at = `${title}${run ? (double(h) ? SIDES(h).map(x => ', ' + x) : [', first', ', second'])[run - 1] : ''}: `;
      if (!wins.length && FIVE.includes(part)) return; // a pot of two chips has nothing for a third part
      if (!wins.length) return out.push({text: at + (part == 'low' ? 'nobody has one' : 'all bust'), use: null, run, split: true, part});
      const won = new Map(); wins.forEach(w => won.set(w.seat, (won.get(w.seat) || 0) + w.amount));
      const L = [...won].sort((a, b) => (b[0] == S.you.seat) - (a[0] == S.you.seat) || b[1] - a[1]), hands = new Map(live.map(p => [p.seat, of(part, p, n || 1)]));
      const same = new Set(L.map(([s]) => hands.get(s)?.k)).size == 1, word = s => { const v = hands.get(s); return !v ? '' : title == 'Points' ? ' with ' + v.k : (VALUE[part] ? ' with ' : ', ') + partWord(part, v); }, takes = ([s, a]) => who(s) + fmt(a);
      out.push({text: at + (L.length == 1 ? takes(L[0]) + word(L[0][0]) : same ? 'split pot' + word(L[0][0]) : L.map(takes).join(', ')),
        top: `${title}${run ? (double(h) ? SIDES(h).map(x => ', ' + x) : [', first', ', second'])[run - 1] : ''}` + (same && hands.get(L[0][0]) ? ': ' + (title == 'Points' ? hands.get(L[0][0]).k : partWord(part, hands.get(L[0][0]))) : ''), below: L.length > 1 && same ? 'Split pot' : L.length > 1 && L.map(takes).join(', ').length > (g.big ? 62 : 30) ? takes(L[0]) + others(L.length - 1) : L.map(takes).join(', '),
        use: new Set(L.flatMap(([s]) => hands.get(s)?.use || [])), from: L[0][0], five: hands.get(L[0][0])?.use, run, split: true, part, won, takes: won});
    };
    const own = names.filter(x => FIVE.includes(x));
    for (const n of many ? [1, 2] : [1]) for (const part of names) if (!own.includes(part)) say1(part, n); else if (!many) say1(part, 0);
    if (many) own.forEach(x => say1(x, 0));
    return out;
  }
  // Side pots that somebody else won are told one after the other.
  function byPot(h) {
    const seats = pot => h.wins.filter(w => w.pot == pot).map(w => w.seat).sort().join(), by = new Map(); for (const w of h.wins) by.set(seats(w.pot), [...by.get(seats(w.pot)) || [], w]);
    const L = [...by.values()]; return !h.wins[0].hand || L.length < 2 ? [outcome(h, h.wins, h.board)] : L.map((wins, i) => ({...outcome(h, wins, h.board, 0, i ? 'Side pot: ' : 'Main pot: '), pots: wins.map(w => w.pot)}));
  }
  /* What it came to, once every part has been told. partNames: what a pot of this hand is cut into, or null. */
  const partNames = h => !h.wins.some(w => w.hand) ? null : splitOf(h.game) && h.wins.some(w => w.half) ? splitOf(h.game) : h.wins.some(w => w.run) ? [1, 2] : null;
  // Scooped: the whole hand, side pots too. Stand-up and squid ask for less: hand_winner in poker/table.py. Who won all they could, but not all there was, just wins.
  function summary(h, won) {
    if (G(h.game).team) { const m = new Map(); for (const w of merged(h, h.wins)) m.set(w.seat, (m.get(w.seat) || 0) + w.amount); const [seat, n] = [...m].sort((a, b) => (b[0] == S.you.seat) - (a[0] == S.you.seat) || b[1] - a[1])[0]; return `${pairOf(h, seat)} ${m.size == 1 ? 'scoop' : 'win'}: ${fmt(n)}`; }
    const [seat, n] = [...won].sort((a, b) => (b[0] == S.you.seat) - (a[0] == S.you.seat) || b[1] - a[1])[0], you = seat == S.you.seat, L = partsWon(h.wins, seat, partNames(h), h.pots), count = countOf(L);
    return `${you ? 'You' : nameOf(seat)} ${won.size == 1 ? you ? 'scoop' : 'scoops' : (you ? 'win' : 'wins') + (count && !L.every(x => x == 1) ? ` ${count} of ${L.length}` : '')}: ${fmt(n)}`;
  }
  const others = n => n == 1 ? ', 1 other too' : `, ${n} others too`;
  // Who won what on one board. n: which of the two runs.
  function outcome(h, wins, board, n, pot = '') {
    const team = G(h.game).team, each = wins; wins = merged(h, wins);
    const won = new Map(); wins.forEach(w => won.set(w.seat, (won.get(w.seat) || 0) + w.amount));
    const L = [...won].sort((a, b) => b[1] - a[1] || (b[0] == S.you.seat) - (a[0] == S.you.seat)); if (!L.length) return {text: '', use: null};
    const [main] = L[0], w = wins.find(x => x.seat == main), hole = handOf(h, main);
    const v = w.hand && !hole.includes(null) ? best(h.game, hole, codes(left(h, board))) : null, name = v ? say(v) : w.hand;
    const takes = s => (team ? pairOf(h, s) + ' win ' : s == S.you.seat ? 'You win ' : nameOf(s) + ' wins ') + fmt(won.get(s)), tail = name ? ', ' + name.toLowerCase() : '';
    const pots = s => wins.filter(x => x.seat == s).map(x => x.pot).join(), shared = new Set(wins.map(x => x.pot)).size == 1 || L.every(([s]) => pots(s) == pots(main));
    let text = L.length == 1 ? takes(main) + tail : shared ? (n ? 'split pot' : 'Split pot') + tail : L.map(([s]) => takes(s)).join(', ');
    // No room for every side pot on a phone: yours or the biggest, and the others show on their plates.
    if (!g.big && L.length > 1 && !shared && text.length > 40) { const s = won.has(S.you.seat) ? S.you.seat : main; text = takes(s).replace(nameOf(s), nameOf(s).split(' ')[0]) + others(L.length - 1); }
    const at = n ? (double(h) ? SIDES(h).map(x => x[0].toUpperCase() + x.slice(1) + ': ') : ['First: ', 'Second: '])[n - 1] : pot, same = L.length > 1 && shared ? L.map(([s]) => best(h.game, handOf(h, s), codes(left(h, board)))) : [v]; // equal hands are all lit
    return {text: at + text, top: at + (at && name ? name.toLowerCase() : name || ''), below: L.length > 1 && shared ? 'Split pot' : L.length == 1 ? !g.big && double(h) ? takes(main).replace(nameOf(main), nameOf(main).split(' ')[0]) : takes(main) : text, takes: team ? new Map(each.map(w => [w.seat, each.reduce((n, x) => n + (x.seat == w.seat && x.amount), 0)])) : won, use: v ? new Set(same.flatMap(x => x?.use || [])) : null, from: main, five: v?.use};
  }
  function finish(Q, h) {
    const r = result(h); if (!r) return;
    Q.push([() => { // an uncalled bet goes home first
      for (const hp of h.players) { const p = P[hp.seat]; p.stack = hp.stack - (r.won.get(hp.seat) || 0); money(p); }
      setPot([h.pot - (h.rake || 0)]); rakeTag(h);
    }, 260]);
    const L = r.runs, pots = h.pots;
    if (!h.wins.some(w => w.hand)) { // everybody else folded
      Q.push([() => { msgBase = r.text; baseNote(); live(r.text); }], [() => {
        noOdds(); potEl.classList.add('off'); if (r.won.has(S.you.seat)) sound(() => buzz([20, 50, 20, 50, 40]));
        if (!rush) for (const [seat, a] of r.won) slide(mkChips(a, g.px, g.pot), ...g.seats[P[seat].i], 560);
      }, 330], [() => over(h, r)]);
      return;
    }
    // Every part is seen on its own: its cards come to the middle, it is said, its chips go out, the cards go back. _show_time in poker/table.py has the same times.
    const said = new Set(), each = [0, 2300, 2100, 1600][L.length] || 1100, land = 560; // a pot won whole: its chips go 1.7 s after the cards lie, and then it all stays
    if (splitOf(h.game) && L[0].part) Q.push([() => { parted(splitOf(h.game).map(part => [part, h.wins.reduce((n, w) => n + (w.half == part && w.amount), 0)]).filter(([, n]) => n)); pips(h, () => false); }, 420]);
    let first = h.kind == 'flip';
    // Whoever has no chips left knows it with the last part they had chips in: a side pot of the others does not count, a second board does.
    const own = h.players.find(p => p.seat == S.you.seat && p.person == S.you.id), into = new Set(h.pots.flatMap((x, i) => x.seats.includes(S.you.seat) ? [i] : []));
    const lost = own && !own.folded && !own.stack && L.findLast(x => x.pots ? x.pots.some(i => into.has(i)) : true);
    for (const x of L) {
      Q.push([() => { if (first) { first = false; toldFlip = h.hand; controls(true); } noOdds(); clearTimeout(msg.t); msg.t = 0; msg.classList.remove('on'); light(x); gather(x); msgBase = x.text; live(x.text); if (!mid) announce(x); }, land], [() => { announce(x); if (x == lost) { toldLost = h.hand; controls(true); } }, each - land]); // the words once the cards lie, or they would fly over them. Rebuy comes with them, not before
      Q.push([() => {
        said.add(x.part && !FIVE.includes(x.part) ? x.part + x.run : x.part || x.run); if (partNames(h)) pips(h, (part, run) => said.has(part) || said.has(part + (L.some(y => y.run) ? run : 0)));
        if (!rush && x.takes?.has(S.you.seat)) buzz([20, 50, 20]);
        pay(x); if (L.length == 1) netted(h);
      }, L.length > 1 ? 500 : 2900]);
      Q.push([() => home(), 400]);
    }
    Q.push([() => { if (L.length > 1) { light(r.lit); msgBase = r.text; baseNote(); live(r.text); } over(h, r); }]);
  }
  function over(h, r) {
    potEl.classList.add('off'); rakeTag(h, true); netted(h);
    for (const [seat] of r.won) { const p = P[seat]; p.stack = h.players.find(x => x.seat == seat).stack; money(p); p.word = ''; rest(p); p.el.classList.add('win'); if (!rush && !calm && !document.hidden) p.el.querySelector('.plate').animate([{scale: 1}, {scale: 1.1}, {scale: 1}], {duration: 380, easing: EASE}); }
  }
  // The hand first, who takes it below.
  function announce(x) {
    clearTimeout(msg.t); msg.t = 0; if (!x.top) return baseNote();
    const b = document.createElement('b'); b.textContent = x.top[0].toUpperCase() + x.top.slice(1); msg.firstChild.replaceChildren(b, ' ', x.below); msg.classList.add('on'); msg.classList.remove('tight'); msg.classList.toggle('tight', !g.big && deep() > 3);
  }
  // Won minus put in, at every seat that put chips in, until the next deal.
  function netted(h) {
    const net = h ? nets(h) : {};
    for (const p of P) { const n = net[p.seat]; p.net.textContent = n == null ? '' : (n > 0 ? '+' : n < 0 ? '\u2212' : '') + fmt(Math.abs(n)); p.net.classList.toggle('up', n > 0); p.net.classList.toggle('down', n < 0); }
  }
  // In a pot of several parts: a mark for each at the seats that can win them, full, or as much of it as they get.
  function pips(h, told) {
    const names = h && partNames(h);
    for (const p of P) {
      const hp = names && h.players.find(x => x.seat == p.seat), L = hp && !hp.folded && !hp.mucked ? partsWon(h.wins, p.seat, names, h.pots, told) : [];
      p.pt.replaceChildren(...L.map((v, i) => { const e = document.createElement('i'), was = p.pt.children[i]?.v ?? v; e.v = v; e.style.setProperty('--v', v * 100 + '%'); if (v > was && !rush && !calm && !document.hidden) e.animate([{scale: 1}, {scale: 2, offset: .4}, {scale: 1}], {duration: 420, easing: 'ease-out'}); return e; }));
    }
  }

  /* ---------- the winning cards come to the middle. Without motion, and after the hand, they are only lit where they are ---------- */
  let mid = null, struck = null; // mid: {r, els}, the cards that are away from their places. struck: the line through the square
  const lined = r => square && r.five && (!r.part || r.part == 'omaha' || r.part == 'holdem'); // both with a line of it
  const rowZ = r => double(H) && !square ? bpos({k: 0, run: r.run})[3] /* no bigger, or it lies on the other row */ : square ? 1.12 : g.big ? 1.12 : 1;
  const rowX = r => g.cx + (g.aside ? Math.max(0, r.five.length * (g.bw * rowZ(r) + 8) / 2 - 76) : 0); // the amounts of the pot stand on the left there
  const rowY = r => double(H) && !square ? bpos({k: 0, run: r.run})[1] : g.board;
  const below = () => g.board + (square * (g.bh + g.gap) - g.gap) / 2 + 16 + (mid && duo && lined(mid.r) ? g.bw * 1.4 + 4 : 0); // the square, on a phone
  /** Where the words go: right under the row, and how high the row is. */
  const pairZ = () => Math.min(1, (g.side - 10) / 2 / g.bw); // two squares on a big screen: the two own cards lie next to each other on the right, and the words under them
  const tellAt = () => lined(mid.r) ? g.big ? duo ? [g.mx, g.board + g.bw * .4 + 12] : [g.cx + (g.seats[5][0] - g.cx - 78 + g.half + g.bw * 1.2 + 24) / 2, g.board - 10] : [g.cx, duo ? Math.max(below(), g.seats[1][1] + (holding() > 5 ? 3 : -1)) : below()] // under two squares also below the open hands at the sides, where there is room for long lines
    : [rowX(mid.r), double(H) && !square ? bpos({k: 0, run: 2})[1] + g.bw * .6 + (g.big ? 24 : 14) : rowY(mid.r) + g.bw * .7 * rowZ(mid.r) + (g.big ? 24 : 17)];
  const msgRoom = () => { msg.style.maxWidth = g.big ? '' : (mid || (square == 4 || duo) && H?.done ? between() : Math.min(200, g.felt[2] - (square ? 124 : 110))) + 'px'; };
  /** On a phone: the width that the cards at the sides leave for the words. */
  function between() {
    const y = (mid ? tellAt()[1] : below()) - 14; let half = Math.min(115, g.cx - g.seats[1][0] - 38); // the plates, and the cards from where they will lie: they may still be on their way
    if (!mid || !duo) for (const p of P) if (p.i % 3) p.ce.forEach((c, i) => { if (mid?.els.includes(c)) return; const [x, cy, , z = 1] = spotOf(p, i), w = g.sw * z / 2 + 3, h = g.sw * z * .7 + 3; if (cy + h > y && cy - h < y + 90) half = Math.min(half, Math.abs(g.cx - x) - w); });
    if (H?.done && btnSeat != null && P[btnSeat].i % 3) { const [x, cy] = buttonAt(P[btnSeat].i); if (cy + 11 > y && cy - 11 < y + 52) half = Math.min(half, Math.abs(g.cx - x) - 7); }
    return Math.max(90, 2 * half - 12);
  }
  function tellThere() {
    const beside = g.aside && me()?.ce.length ? 2 * (tellAt()[0] - Math.max(...me().ce.map((c, i) => spotOf(me(), i)[0])) - g.hw * .62 - 8) : 0; // your cards lie left of the square
    const w = lined(mid.r) ? duo ? g.side : g.seats[5][0] - g.cx - 78 - g.half - g.bw * 1.2 - 30 : g.big && holding() > 4 ? Math.min(600, g.seats[5][0] - g.seats[1][0] - 220, beside || 600) : beside; /* five cards of yours and more leave room for two lines, and those beside the square for short ones */ msgRoom(); put(msg, ...tellAt());
    if (g.big) { msg.style.width = w ? w + 'px' : ''; msg.style.marginLeft = w ? -w / 2 + 'px' : ''; }
  }
  // Another width, the same picture: so that a small card is sharp once it is big.
  function widen(c, w) {
    const was = parseFloat(c.style.getPropertyValue('--w')); if (was == w) return; const m = new DOMMatrix(getComputedStyle(c).transform).scale(was / w);
    c.getAnimations().forEach(a => a.cancel()); size(c, w); c.style.transform = m.toString(); c.at = null;
  }
  const move = (c, still, [x, y, r = 0, s = 1], ms) => still ? put(c, x, y, r, s) : mv(c, x, y, {r, s, ms});
  function gather(r, still) {
    if (!still) home(); if (rush || calm || document.hidden || !r.five || r.from == null) return;
    const p = P[r.from], here = [...p.ce, ...bEl.filter(c => !c.run || !r.run || c.run == r.run)], els = inOrder(r.five).map(n => here.find(c => c.code && id(c.code) == n)); if (els.includes(undefined)) return;
    const line = lined(r); mid ??= {r, els, z: new Map(els.map(c => [c, [c.style.zIndex, c.classList.contains('fan')]]))};
    stage.classList.add('telling'); stage.classList.toggle('lined', !!line); stage.classList.toggle('doubled', double(H)); p.el.classList.add('tells');
    const at = new Map();
    if (line) { // the three stay in the square, and the two of the winner come to its right, where only the name of the game is
      const own = els.filter(c => p.ce.includes(c)), z = g.big ? 1.12 : 1, h = g.bw * 1.4 * z, step = g.big ? h + 8 : Math.min(h + 4, 62);
      const x = g.cx + g.half + (g.big ? 24 : 9) + g.bw * z / 2, y = g.board - (g.big ? 0 : 14); own.forEach((c, i) => at.set(c, duo && g.big ? [g.mx + (i - .5) * (g.bw * pairZ() + 8), g.board - g.bw * .3, 0, pairZ()] : duo ? [bpos({k: 8, run: r.run})[0] + (i - .5) * (g.bw + 6), g.board + (3 * g.bh + 2 * g.gap) / 2 + 8 + g.bw * .7, 0, 1] : [x, y + (i - .5) * step, 0, z])); // under two squares on a phone
    } else { const z = rowZ(r), step = g.bw * z + (g.big ? 8 : 4); els.forEach((c, i) => at.set(c, [rowX(r) + (i - (els.length - 1) / 2) * step, rowY(r), 0, z])); }
    for (const [c, to] of at) { c.classList.remove('fan'); face(c, c.code); c.style.zIndex = 28; still ? size(c, g.bw) : widen(c, g.bw); move(c, still, to, 620); }
    for (const c of bEl) if (!at.has(c)) c.classList.toggle('away', !line && (square || !double(H) || c.run == r.run)); // under the row, or beside it
    tellThere();
  }
  /** Everything back to its place. */
  function home(still) {
    if (!mid) return; const {els, z} = mid; mid = null; stage.classList.remove('telling'); P.forEach(p => p.el.classList.remove('tells')); bEl.forEach(c => c.classList.remove('away'));
    for (const c of els) {
      const [index, fan] = z.get(c), p = P.find(p => p.ce.includes(c)); if (!p && !bEl.includes(c)) continue;
      c.style.zIndex = index; if (fan) { c.classList.add('fan'); face(c, c.code); }
      const w = p ? p.i ? g.sw : g.hw : g.bw; still ? size(c, w) : widen(c, w); move(c, still, p ? spotOf(p, p.ce.indexOf(c)) : bpos(c), 420);
    }
    msgRoom(); words(); if (!still) msg.classList.remove('on');
  }
  /** The line through three cards of the square, as in tic tac toe. grow: it is drawn. Nothing: no line. */
  function strike(L, grow) {
    struck = L || null; for (const e of root.querySelectorAll('.strike')) { // one under the cards, and one over them that leaves what is printed readable
    const i = e.firstChild; e.classList.toggle('on', !!L); if (!L) { i.getAnimations().forEach(a => a.cancel()); continue; }
    const [a, b] = [bpos({k: L[0], run: L.run}), bpos({k: L[2], run: L.run})], dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy), more = g.bw * .62;
    put(e, a[0] - dx / d * more, a[1] - dy / d * more, Math.atan2(dy, dx) * 180 / Math.PI); i.style.width = d + 2 * more + 'px';
    if (grow && !rush && !calm && !document.hidden) i.animate([{scale: '0 1'}, {scale: '1 1'}], {duration: 520, delay: 180, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'backwards'}); }
  }
  /** On the square: which cards the line under the table speaks of. */
  function marked(use, line = []) {
    const L = new Set(use); for (const c of [...bEl, ...(S && me()?.ce || [])]) c.classList.toggle('sure', !!c.code && L.has(id(c.code)));
    slots.forEach((e, i) => e.classList.toggle('sure', line.includes(i)));
  }
  function parted(L) {
    potParts = 'parts'; potEl.classList.remove('off'); potEl.classList.add('many', 'parts');
    potEl.replaceChildren(...L.flatMap(([part, n]) => { const l = document.createElement('small'), v = document.createElement('span'); l.textContent = named(part, H.game); v.textContent = fmt(n); v.left = n; v.part = part; return [l, v]; }));
    if (double(H) || square) words();
  }
  function pay({part, takes}) {
    for (const [seat, a] of takes || []) { const p = P[seat]; p.stack += a; money(p); if (!rush) slide(mkChips(a, g.px, g.pot), ...g.seats[p.i], 560); }
    const v = part && [...potEl.querySelectorAll('span')].find(v => v.part == part), l = v?.previousSibling; if (!takes) return;
    const paid = [...takes.values()].reduce((a, b) => a + b, 0); if (!v) { const left = pot - paid; if (left > 0) return setPot([left]); potEl.classList.add('off'); return rakeTag(S.hand, true); }
    v.left -= paid; if (v.left > 0) v.textContent = fmt(v.left); else v.style.opacity = l.style.opacity = .3;
  }
  const BRIEF = KINDS.map(k => ({'three of a kind': 'trips', 'four of a kind': 'quads'})[k] || k); // beside a plate there is little room
  // What a shown hand is worth, for the part or the board that is being told. A pot won whole has every part.
  function held(p, r) {
    const hole = p.partner == null ? codes(p.cards) : handOf(H, p.seat); if (p.folded || !hole.length || hole.includes(null) || p.partner != null && hole.length < 4 /* both threw theirs away: yours alone are not the hand of the two */) return null;
    const board = codes(left(H, H.boards ? H.boards[(r.run || 1) - 1] : H.board)), names = r.part ? [r.part] : splitOf(H.game);
    if (!names) { const v = best(H.game, hole, board); return v && {use: v.use, word: BRIEF[v.cat]}; }
    const L = names.filter(x => x != 'few' || r.part || !names.includes('points')).map(part => [part, partHand(part, H.game, hole, board)]).filter(([, v]) => v);
    return L.length ? {use: L.flatMap(([, v]) => v.use), word: double(H) && !r.part ? '' /* four hands or more */ : L.map(([part, v]) => VALUE[part] ? !g.big && L.length > 1 && part == 'points' ? v.k : partWord(part, v) : v.low ? partWord(part, v) : BRIEF[v.cat]).join(', ')} : null;
  }
  // The winning cards get a light edge, and on a single board they also rise a little. Whoever else shows keeps the cards of their own hand clear, with its name at the plate.
  function light(r) {
    const line = r?.five && lined(r) && lineOf(r.five, codes(r.run && H.boards ? H.boards[r.run - 1] : H.board), linesOf(H.game)); marked([]); if (line && duo) line.run = r.run; if (!line || String(line) + line.run != String(struck) + struck?.run) strike(line, true);
    for (const p of P) {
      const hp = (r?.use || r?.part) && H.players.find(x => x.seat == p.seat), v = hp && held(hp, r), mine = new Set(v?.use), won = r?.takes?.has(p.seat);
      if (r?.all) drew(p, H.players.find(x => x.seat == p.seat)?.drew); // no room for the hands of all parts
      else if (v?.word && p.i) { p.dw.textContent = v.word[0].toUpperCase() + v.word.slice(1); p.dw.classList.toggle('best', !!won); if (btnSeat != null && P[btnSeat] == p) put(btn, ...buttonAt(p.i)); } else p.dw.classList.remove('best');
      p.ce.forEach(c => {
        const u = !!c.code && !!r?.use && r.use.has(id(c.code)); c.classList.toggle('lit', u);
        c.classList.toggle('dim', !(faded && !p.i) && !!r?.use && !!c.code && !u && !mine.has(id(c.code)));
      });
    }
    for (const c of bEl) {
      const u = !!r?.use && r.use.has(id(c.code)) && !(c.run && r.run && c.run != r.run), up = u && !two && !square && !r.part;
      c.classList.toggle('dim', !!r?.use && !u); c.classList.toggle('lit', u); if (up && !c.high) mv(c, bx(c.k), g.board - 9, {ms: 380, ease: SNAP}); c.high = up;
    }
  }
  // The square while cards are still to come: only what is certain counts.
  const unsure = () => square && H && !H.done && !rEl.length && bEl.length / (duo ? 2 : 1) > 3 && bEl.length < square * square * (duo ? 2 : 1); let sureKey = '', sureOf = {};
  function surely(part, run = 0) {
    const hole = me().ce.map(c => c.code).filter(Boolean), board = bEl.filter(c => c.run == run).map(c => c.code), seen = new Set([...hole, ...bEl.map(c => c.code), ...refused(H.log), ...P.flatMap(p => p.ce.map(c => c.code))]), key = [H.game, ...hole, '', ...seen].join();
    if (key != sureKey) { sureKey = key; sureOf = {}; }
    return sureOf[part + run] ??= sure(part, H.game, hole, board, [...RANKS].flatMap(r => [...SUITS].map(x => r + x)).filter(c => !seen.has(c)));
  }
  let intro = ''; // what this game is, in somebody's first hand of it: there until the flop or their first action (evening.js), in the place of the name of their hand
  /** Where your best line lies, until the hand is over: on two squares one in each, from the first line that is complete. Your own two cards with it, on two squares only when both take the same. */
  function ownLines(hole) {
    if (!square || !H || H.done || rEl.length) return;
    const all = linesOf(H.game), found = (duo ? [1, 2] : [0]).map(run => {
      const b = bEl.filter(c => c.run == run).map(c => c.code), whole = b.length == square * square, v = whole ? best(H.game, hole, b) : b.length > 3 && (!duo || all.some(L => L.every(i => i < b.length))) ? surely('omaha', run) : null;
      return v && {own: v.use.filter(x => hole.some(c => id(c) == x)), board: v.use.filter(x => b.some(c => id(c) == x)), line: lineOf(v.use, b, all)};
    }).filter(Boolean);
    const same = found.every(x => String([...x.own].sort()) == String([...found[0].own].sort()));
    marked(found.flatMap(x => [...x.board, ...same ? x.own : []]), found.flatMap((x, n) => (x.line || []).map(i => i + 9 * n)));
  }
  // What you hold; after a fold, dimmed, what you would have by now.
  function hint() {
    const first = intro && H && !H.done && !faded; $('.made').classList.toggle('past', faded); $('.made').classList.toggle('first', !!first); marked([]);
    if (first) return void ($('.made').textContent = intro);
    if (S.you.watching) return void ($('.made').textContent = 'You are watching');
    const m = me(), q = P[mateOf(H, S.you.seat)], known = q?.ce.length && q.ce.every(c => c.code && c.classList.contains('up')); // your own cards, and your partner's once they lie open
    const hole = [...m.ce, ...known ? q.ce : []].map(c => c.code).filter(Boolean), codesOf = L => L.filter(c => !c.out).map(c => c.code), all = [...bEl, ...rEl];
    const open = all.every(c => c.out || c.classList.contains('up')), hunted = H?.dice ? H.done && !!S.rabbit && !toThrow(H, thrown) : !!rEl.length, after = hunted && all.length == full(H.game) && open, v = !H || !hole.length || after && q && !known ? null : unsure() ? surely('omaha', +duo) : best(H.game, hole, codesOf(after ? all : bEl));
    const past = double(H) && hunted && all.length == 2 * full(H.game) && open, mineOn = n => (past ? all : bEl).filter(c => !c.run || c.run == n);
    if (hole.length && !faded) ownLines(hole);
    if (splitOf(H?.game)) {
      const boards = !hole.length || cutOf(H.game) && !m.cut ? [] : after ? [all] : two ? [1, 2].map(mineOn) : [bEl], brief = two && (!g.big || splitOf(H.game)?.length > 3);
      const said = splitOf(H.game).filter((x, _, L) => x != 'few' || !L.includes('points')).flatMap(part => { // on a phone two boards leave room for the kind of hand only
        const each = boards.map((b, i) => unsure() ? surely(part, duo ? i + 1 : 0) : partHand(part, H.game, hole, codesOf(b))).filter(Boolean).map(v => brief && !VALUE[part] && !v.low ? KINDS[v.cat] : partWord(part, v)), w = [...new Set(each)];
        if (each.length > 1 && VALUE[part] && !FIVE.includes(part)) return [`${PART[part]}: ${each.join(', ')}`]; // numbers: that of each board or run, the first first
        if (each.length > 1 && w.length < 2 && !FIVE.includes(part)) w[0] += ', both';
        return w.length ? [(part == 'points' ? '' : named(part, H.game) + ': ') + w.join(double(H) ? `, ${SIDES(H)[1]} ` : ', then ')] : []; // points say what they are
      });
      if (m.cut && !said.length && !faded) { const [n, one, other, all] = apart(H.game); said.push(`${TELL[n][0].toUpperCase() + TELL[n].slice(1)} for ${one}, ${TELL[all - n]} for ${other}`); }
      const made = $('.made'); made.classList.remove('dense');
      made.replaceChildren(...said.flatMap((t, i) => { const e = document.createElement('span'); e.textContent = t + (i < said.length - 1 ? '.' : ''); return i ? [' ', e] : [e]; }));
      made.classList.toggle('dense', !g.big && made.scrollHeight > made.clientHeight + 1); return; // more than two lines: three small ones
    }
    if (two) {
      const t = [1, 2].map(n => duo && unsure() ? surely('omaha', n) : best(H.game, hole, codesOf(mineOn(n)))).filter(Boolean).map(say);
      if (double(H) && t[0] != t[1]) { $('.made').replaceChildren(...(t[1] ? t : []).flatMap((x, i) => { const e = document.createElement('span'); e.textContent = SIDES(H)[i][0].toUpperCase() + SIDES(H)[i].slice(1) + ': ' + x.toLowerCase() + (i ? '' : '.'); return i ? [' ', e] : [e]; })); return; }
      $('.made').textContent = t[1] && t[1] != t[0] ? t[0] + ', then ' + t[1].toLowerCase() : t[1] ? t[0] + ', both' : t[0] || ''; return;
    }
    $('.made').textContent = after ? v ? 'You would have had: ' + say(v).toLowerCase() : '' : v ? say(v) : hole.length == 2 && hole[0][0] == hole[1][0] ? 'Pair of ' + pl(RANKS.indexOf(hole[0][0])).toLowerCase() : '';
  }
  // Rabbit hunt: the board cards that would have come, for the whole table. Darker than the real ones.
  function hunt() {
    const L = codes(S.rabbit.cards), by = S.people.find(x => x.id == S.rabbit.by)?.name || 'Someone', said = S.rabbit.by == S.you.id ? 'Would have come' : by + ' asked what would have come';
    const each = L.length / 2, at = code => double(H) ? [L.indexOf(code) % each + full(H.game) - each, L.indexOf(code) < each ? 1 : 2] : [bEl.length + L.indexOf(code), 0];
    const more = (S.rabbit.dice || []).flatMap(({n}, i, D) => throwDie(n, [...H.dice.thrown, ...D.slice(0, i)].some(x => x.n == n), H.dice.thrown.length + i + 1));
    let cs; // all at once: it has to fit in the normal pause between hands
    return [[() => { note(said, 2600); live(said); cs = L.map(code => { const c = boardCard(code, ...at(code), 'rab'), [x, y, , s] = bpos(c); slideIn(c, x, y, 0, g.bw * .7, 0, 0, s); return c; }); }, 220],
      [() => { cs.forEach(c => turnUp(c)); if (L.length) sound(() => snd.flip()); hint(); const t = $('.made').textContent; if (t && L.length) live(t); }, L.length ? 400 : 100], ...more];
  }

  /* ---------- drawing the state as it is ---------- */
  const inHand = p => { const who = S.people.find(x => x.seat == p.seat), hp = H?.players.find(x => x.seat == p.seat); return hp && who && who.id == hp.person ? hp : null; };
  function seats(stacks) {
    for (const p of P) {
      p.i = S.you.watching ? p.seat || 6 : (p.seat - S.you.seat + 6) % 6; place(p.el, ...g.seats[p.i]); p.el.dataset.slot = p.i % 6;
      const who = S.people.find(x => x.seat == p.seat);
      p.el.classList.toggle('empty', !who);
      if (!who) { p.name = p.word = p.tag.textContent = p.nm.textContent = p.st.textContent = ''; side.seat(p); p.st.v = null; p.stack = 0; p.el.classList.remove('out'); p.nm.classList.remove('say'); continue; }
      side.seat(p, S.house || S.ofc ? null : who); // a round with a bank is no part of a side game, and needs the room
      const name = p.i ? who.name : 'You'; if (name != p.name) { p.name = name; if (!p.tm) rest(p); }
      if (stacks) p.stack = who.stack;
      const hp = S.hand && S.hand.players.some(x => x.seat == p.seat && x.person == who.id), playing = hp && !S.hand.done || inRound(S, who.id);
      const showing = S.hand?.done && S.hand.players.some(x => x.seat == p.seat && x.person == who.id && !x.folded) || S.house?.players.some(x => x.person == who.id && x.hands.length); // their cards are there
      p.tag.classList.toggle('late', !who.connected); // someone just let in needs a moment to connect
      const at = playing && S.hand?.players.find(x => x.seat == p.seat), pairs = at && at.partner != null && p.i && !at.folded && !at.cards.some(c => c.card) /* open cards lie on it */, ally = pairs && at.partner === S.you.seat; // whom you play with, and in every pair who decides on this street
      const pair = S.hand && hp && mateOf(S.hand, p.seat); pair == null || pair === false ? delete p.el.dataset.team : p.el.dataset.team = [...new Set(S.hand.players.map(x => Math.min(x.seat, x.partner)))].sort((a, b) => a - b).indexOf(Math.min(p.seat, pair));
      p.tag.textContent = showing ? '' : who.left ? 'Left' : !who.stack && !playing ? 'No chips' : who.sitting_out && !who.away && !playing ? 'Sitting out' : who.away && (p.i || !playing) || !who.connected && p.i ? 'Away' : S.hand && !S.hand.done && !hp ? 'Next hand' : S.sides?.wait.includes(who.id) ? 'Is asked' : sees(who.id) || (ally ? at.decides ? g.big ? 'Partner decides' : 'Decides' : 'Partner' : pairs && at.decides ? 'Decides' : '') || p.i && goes(who, serverNow()) || landed(S, who.id);
    }
    root.classList.toggle('siding', !S.house && !S.ofc && (S.table.side != 'off' || !!S.round || !!S.table.hot_streak)); side.stake();
  }
  // Whose cards somebody who has folded can see. What you see yourself is marked where it lies.
  function sees(id) {
    const L = S.hand && !S.hand.done && id != S.you.id ? S.sweats.filter(x => x.to == id) : []; if (!L.length) return '';
    return L.some(x => x.from == S.you.id) ? 'Sees yours' : 'Sees ' + (L.length > 1 ? L.length + ' hands' : S.people.find(x => x.id == L[0].from)?.name || 'a hand');
  }
  // Stand-up, squid, the bounty card: sides.js. `at`: where things are now. tight: no room beside the pot.
  const side = mountSides({stage, seats: P, potEl, calm, fmt, put, mv, slide, mkChips, money, debt, outside, zoom, at: () => ({...g, tight: square}), state: () => S, hand: () => H, rushing: () => rush, note: (t, ms) => note(t, ms),
    more: t => { if (t && msgBase && !msgBase.includes('\n')) { msgBase += '\n' + t; if (!msg.t) baseNote(); live(msgBase.replace('\n', '. ')); } },
    speak: (p, t) => speak(p, t), say: (p, t) => { if (p) return rest(p); msgBase = t; baseNote(); live(t); }});
  function draw(still) {
    H = S.hand; if (H && !queue) call.skip(callOf(H), S); still ||= document.hidden; home(true); shape(); print(); hush(false); if (msg.hint == 1 && !markable()) { msg.hint = false; baseNote(); }
    if (still) { [...leaving].forEach(drop); stage.getAnimations({subtree: true}).forEach(a => { if (!a.effect?.target?.closest('.ring,.tag,.mark')) a.cancel(); }); }
    seats(true); if (H && !flipped()) btnSeat = H.button; // before the cards: open ones keep clear of it
    const r = H?.done ? result(H) : null;
    for (const p of P) {
      const hp = inHand(p), who = S.people.find(x => x.seat == p.seat); if (who) money(p, still);
      // What is written on the plate until something else happens.
      const plate = S.house && who && !(S.flip && !house.busy()) ? house.plate(p.seat) : null; // the question of a flip comes after the round
      const word = plate ? plate.word : side.sum(p) || (auctioning(H) && hp && !p.i ? auction.plate(p.seat) : S.flip ? S.flip.in.includes(who?.id) ? 'In' : !p.i && S.flip.yours === false ? 'Not in' : '' : flipped() && !hp ? 'Not in' : hp?.folded && !r?.won.has(p.seat) ? 'Fold' : hp?.ready ? 'Ready' : S.run_twice?.twice?.includes(p.seat) ? 'Twice' : hp?.all_in && !p.eq ? 'All in' : '');
      if (who && (word != p.word || still)) { p.word = word; if (!p.tm || word || still) rest(p); }
      p.el.classList.toggle('out', !!who && (plate ? plate.out : S.flip || word == 'Not in' ? word == 'Not in' : (hp ? hp.folded : !!H && !H.done || who.sitting_out || !who.stack)));
      p.el.classList.toggle('win', !!(who && (plate?.win || hp && r?.won.has(p.seat))));
      debt(p, who && (!S.house || house.told()) && !ofc.busy() ? fromBankroll(S, who.id) : 0);
      const bet = hp && !H.done ? hp.bet : 0;
      if (p.bet != bet || !!p.chips != !!bet) { drop(p.chips); p.chips = bet ? mkChips(bet, ...g.bets[p.i]) : null; p.bet = bet; }
      if (p.chips) { if (still) p.chips.a.style.visibility = ''; lean(p.chips, p.i); place(p.chips, ...g.bets[p.i]); }
      drew(p, offered(H) == p.seat ? [] : hp?.drew); if (p.i && auctioning(H) && hp) bidTag(p, auction.plate(p.seat)); cards(p, hp, still);
    }
    two = !!H?.boards; auction.draw(); cover(); words(); reading(H);
    const base = two && !double(H) ? H.log.filter(e => e.type == 'street' && !e.run).reduce((n, e) => n + (STREET[e.name] || 0), 0) : 0;
    const dice = [...(H?.dice?.thrown || []), ...(H?.done && S.rabbit?.dice || [])], fallen = new Set(dice.map(d => d.n)); thrown = dice.length; die.clear(); // Crayfish
    const row = (L, run, from = 0) => codes(L).slice(from).map((code, i) => ({code, k: from + i, run}));
    const lay = (els, want, cls) => {
      while (els.length > want.length) drop(els.pop());
      want.forEach(({code, k, run}, i) => { const c = els[i] || boardCard(code, k, run, cls); c.k = k; c.run = run; c.classList.toggle('short', square == 4 || duo); if (c.code != code || !c.out && !c.classList.contains('up')) { face(c, code); upNow(c); } setOut(c, fallen.has(k + 1) ? k + 1 : 0); if (!c.out) upNow(c); });
    };
    lay(bEl, two ? [...row(H.boards[0].slice(0, base), 0), ...row(H.boards[0], 1, base), ...row(H.boards[1], 2, base)] : row(H?.board || [], 0));
    lay(rEl, H?.done && S.rabbit ? codes(S.rabbit.cards).map((code, i, L) => double(H) ? {code, k: i % (L.length / 2) + full(H.game) - L.length / 2, run: i < L.length / 2 ? 1 : 2} : {code, k: bEl.length + i, run: 0}) : [], 'rab');
    bEl.forEach(c => { c.high = !two && !square && !!r?.lit.use?.has(id(c.code)); }); light(r?.lit); netted(H?.done ? H : null); pips(H?.done ? H : null); [...bEl, ...rEl].forEach(c => place(c, ...bpos(c)));
    H && !H.done ? odds() : noOdds();
    outcomeText = S.pays?.length ? payWords(S.pays, S.you.id) : r?.text || ''; if (S.you.bounty_card) outcomeText += `. Show ${cardText(H.bounty_card)} to get ${fmt(S.you.bounty_card)} from each`; if (!S.pays?.length && side.undecided()) outcomeText += '\n' + side.undecided(); msgBase = under(); if (!msg.t) baseNote();
    const ready = S.people.filter(x => x.stack && !x.sitting_out).length, over = !H || H.done;
    const idle = !over || (S.house || S.ofc) && (S.house || S.ofc).phase != 'done' ? '' : S.table.status == 'paused' ? 'Paused' : S.table.status == 'waiting' ? ready < 2 ? 'Waiting for players' : S.you.can.includes('start') ? 'Start when everyone is here' : 'Waiting for the host to start' : ready - (S.sides?.wait.length || 0) < 2 && !S.next_hand_at ? S.sides?.wait.length ? S.sides.wait.includes(S.you.id) ? 'Are you in?' : `Waiting for ${S.people.find(x => x.id == S.sides.wait[0])?.name}` : 'Waiting for players' : '';
    if (idle && !H?.board.length) idleText(idle); else setPot(over ? [] : H.pots.length ? H.pots.map(x => x.amount) : [], still);
    if (over && (!idle || H?.board.length)) rakeTag(H, true);
    if (square) words(); side.stake(!queue);
    if (S.house) btnSeat = S.house.bank; else if (H && !flipped()) btnSeat = H.button; btn.hidden = !H && !S.house || btnSeat == null; if (!btn.hidden) { const at = buttonAt(P[btnSeat].i); still || !btn.at ? place(btn, ...at) : btn.at.some((v, i) => i < 2 && Math.abs(v - at[i]) > .5) && mv(btn, ...at); }
    hint(); if (!rush) { ring(); controls(); hintMark(); }
  }
  function cards(p, hp, still) {
    const mine = !p.i, shown = H?.done && S.shown[p.seat];
    const cut = hp?.split ? cutOf(H.game) : 0; if (mine && cut && !p.cut) p.ce.forEach(c => { c.sel = false; }); p.cut = cut; // split while this page was not looking: the marks were for that
    const off = hp && offered(H) == p.seat, own = L => off ? [...order(L.slice(0, -1)), L.at(-1)] : order(L);
    let L = !hp ? [] : shown && !mine ? codes(shown) : mine ? own(codes(hp.cards)) : codes(hp.cards);
    if (mine && L.includes(null)) L = []; // the server no longer sends them
    const seen = !mine && hp && shownMe(p.seat);
    if (seen && (!L.length || L.includes(null))) { peek(p, codes(seen), still, hp.folded); return peekWord(p, codes(seen)); }
    unpeek(p);
    if (mine && hp?.folded && !shown && L.length) {
      if (!faded || still || p.ce.length != L.length) { fit(p, L); fold(true); }
      return p.ce.forEach((c, i) => { face(c, L[i]); if (!c.classList.contains('up')) upNow(c); });
    }
    if (mine) unfold();
    if (p.ce[0]?.held && p.ce.length == L.length) return; // in your fingers right now
    const news = !still && p.ce.length != L.length;
    if (mine && p.ce.length == L.length && p.ce.every(c => L.includes(c.code))) { p.ce.sort((a, b) => L.indexOf(a.code) - L.indexOf(b.code)); p.ce.forEach((c, i) => c.style.zIndex = 30 + i); } // new cards take their place in the fan
    fit(p, L); p.ce.forEach((c, i) => { c.classList.toggle('sought', mine && !!L[i] && L[i] == H.bounty_card); /* only on your own page */ c.classList.toggle('told', mine && !!L[i] && !H?.done && !!S.shown[p.seat]?.some(x => x.card == L[i])); /* which of yours everybody sees */ });
    const all = L.every(Boolean);
    p.ce.forEach((c, i) => {
      const open = !mine && all; c.offer = off && i == L.length - 1; c.pub = !mine && !all && !!L[i] || c.offer; if (mine && hp.passing) c.sel = hp.passing.includes(L[i]); else if (!mine || !markable() && !offering()) c.sel = false; // on their way out, until everybody is ready
      if (open && !c.open && !still && !news) return;
      if (L[i]) { if (c.code != L[i] || !c.classList.contains('up')) { face(c, L[i]); upNow(c); } }
      else if (c.code) blank(c);
      c.open = open; if (c.offer) c.style.zIndex = 40; else if (!mine) c.style.zIndex = open ? 25 : '';
    });
    still ? p.ce.forEach((c, i) => place(c, ...spotOf(p, i))) : refan(p); // all faces first: where the backs lie goes by the open one
    if (!mine && L.length && all) reveal(p, L);
    if (mine && L.length) grab(p);
  }

  /* ---------- run it twice? Everybody all in must say yes before the time is up, and the first no is the answer ---------- */
  let asked = 0; // the deadline we have already made a sound for
  const answering = () => !!S?.run_twice && S.run_twice.yours == null && S.run_twice.seats.includes(S.you.seat);
  const invited = () => !!S?.flip && S.flip.yours == null && S.flip.eligible.includes(S.you.id);
  // Somebody other than the host proposed it: a majority must want it. Yes and in are one answer.
  const proposed = () => !!S?.flip && !!S.flip_by?.vote, mineToTake = () => proposed() && S.flip_by.person == S.you.id;
  /** The host and co-host can let somebody's proposal go on without a majority, and stay out of it. Until they have answered. Who has no chips or only watches is not asked, and can also call it off. */
  const letting = () => proposed() && !S.flip_by.ok && !mineToTake() && S.you.can.includes('flip_ok') && (invited() || !S.flip.eligible.includes(S.you.id)) && !S.you.wait?.until;
  const calls = (s, x) => { const [first] = x.name.split(' '); return x.name.length > 12 && first.length > 2 && !s.people.some(y => y != x && y.name.startsWith(first)) ? first : x.name; }; // two long names are too much for the middle of a phone
  /** Whose stack it is for, or null when it is for a plain amount. */
  const stackOf = s => { const {of, person, vote} = s.flip_by || {}, who = of && s.people.find(x => x.id == of); return !of ? null : of == s.you.id ? 'your\u00a0stack' : vote && of == person ? 'their\u00a0stack' : who ? `${calls(s, who)}'s\u00a0stack` : 'a\u00a0stack'; };
  const byWhom = (s, or) => { const x = s.people.find(x => x.id == s.flip_by.person); return !x ? or : s.flip_by.of ? calls(s, x) : x.name; };
  /** The game somebody picked for it, and that it is on two boards: then the game is always named. At a table with one game, or from an older page, there is none. */
  const flipOf = s => { const two = s.flip_by?.double, g = flipNamed(s) || two && s.flip?.game; return !g ? two ? 'double\u00a0board' : '' : (g == 'random' ? 'a\u00a0random\u00a0game' : shortName(g).replaceAll(' ', '\u00a0')) + (two ? ', double\u00a0board' : ''); };
  const flipWords = () => { const f = S.flip, game = flipOf(S) && flipOf(S) + ' ', whose = stackOf(S), amount = whose ? `for ${whose}, ${fmt(f.amount)}\u00a0each` : `for\u00a0${fmt(f.amount)}`; if (S.flip_by?.double) return `${mineToTake() ? 'Your\u00a0flip' : proposed() ? `${byWhom(S, 'Someone')}: flip` : 'Flip'} ${amount}, ${flipOf(S)}${mineToTake() && !invited() ? ':' : '?'}`; return mineToTake() ? `Your\u00a0flip${game && ','} ${game}${amount}${invited() ? '?' : ':'}` : proposed() ? `${byWhom(S, 'Someone')}: flip\u00a0${game}${amount}?` : `Flip ${game}${whose ? amount : 'for ' + fmt(f.amount)}?`; };
  // Under a tall board on a phone there is no room for the count when the question is long. Who is in shows at the seats.
  const flipCount = () => { const f = S.flip, n = f.in.length; return proposed() && !(msg.classList.contains('low') && !g.big && (stackOf(S) || flipOf(S))) ? `${n}\u00a0of\u00a0${f.eligible.length},\u00a0${n < f.needs ? `needs\u00a0${f.needs}${S.you.can.includes('flip_ok') ? g.big ? '\u00a0or\u00a0you\u00a0let\u00a0them' : '\u00a0or\u00a0you' : ''}` : n < 2 ? 'one\u00a0more' : 'enough'}.\u00a0` : ''; };
  const secs = t => Math.max(0, Math.ceil((t - serverNow()) / 1e3));
  function question() {
    // A round with a bank has its own words, also for its end. Then what the table asks, as after a hand.
    const later = S.house && !house.busy() && S.house.phase == 'done' && (S.flip || S.rebuy_wait && serverNow() >= S.rebuy_wait.from);
    if (S.house && !later) return house.question();
    if (S.passing && H && !H.done) { // everybody at once
      const L = H.players.filter(p => p.ready === false); if (markable()) return task().ask;
      if (L.length == 1 && L[0].seat != S.you.seat && H.players.some(p => p.ready)) return `Waiting for ${nameOf(L[0].seat)}`; // also for who has folded or watches
      return L.length && L.length < 3 && mine()?.ready ? `Waiting for ${L.map(p => nameOf(p.seat)).join(' and ')}` : mine()?.ready ? `Waiting for ${L.length} players` : picksOf(H.street, H.game)?.all || passWords(PASS[H.street], H.places, H.players.filter(p => !p.folded).length);
    }
    if (auctioning(H)) return auction.question();
    if (turn?.legal.draw) return 'Pick cards to replace';
    if (turn?.legal.draw_keep) return 'Everybody saw it. Keep it?';
    if (mixing()) return 'All hands open first';
    if (S.see) { return seeWords(S, sold(), fmt, x => calls(S, x)); /* the bar on their plate counts */ }
    if (S.flip) { return `${flipWords()} ${flipCount()}${secs(S.flip.deadline)}`; } // at once, together with the buttons. Who won before it is seen at the seats
    if (S.rebuy_wait && serverNow() >= S.rebuy_wait.from) return `${S.rebuy_wait.people.includes(S.you.id) ? 'You are' : S.rebuy_wait.people.length > 1 ? 'Some players are' : nameOf(S.people.find(x => x.id == S.rebuy_wait.people[0]).seat) + ' is'} out of chips${secs(S.next_hand_at) ? '. ' + secs(S.next_hand_at) : ''}`; // no number without a countdown
    return S.run_twice ? (answering() ? saidTwice() + 'Run it twice? ' : 'Waiting: run it twice? ') + secs(S.run_twice.deadline) + (msg.under ? '\n' + msg.under : '') : '';
  }
  // What the others want so far. Nobody said once, or it would not be asked any more.
  function saidTwice() { const L = (S.run_twice.twice || []).filter(s => s != S.you.seat); return L.length ? `${L.length > 1 ? L.length : nameOf(L[0])} said twice. ` : ''; }
  // You lost everything, and the page has said so: the choice comes while the winner is still being shown. Not while a payment to you is to come.
  let toldLost = null; // the hand of which the last part with chips of yours in it has been told
  const lostAll = () => S.house ? house.told() : S.ofc ? S.ofc.phase == 'done' && !ofc.busy() : queue && toldLost == S.hand?.hand && !S.pays?.some(x => x.moves.some(m => m.to == S.you.seat));
  function asking() {
    msg.classList.toggle('up', !!S?.flip);
    const busy = queue || house.busy() || ofc.busy(), flip = !busy && invited(); $('.join').hidden = $('.pass').hidden = !flip;
    if (flip) $('.join span').textContent = `Flip for ${fmt(S.flip.share ?? S.flip.amount)}${S.flip.share < S.flip.amount && S.flip.share == S.people.find(x => x.id == S.you.id).stack ? ', all I have' : ''}`;
    const lets = !busy && letting(); $('.letflip').hidden = !lets;
    if ((flip || lets) && asked != S.flip.deadline) { asked = S.flip.deadline; clearTimeout(msg.t); msg.t = 0; /* no hint over the question */ live(flipWords()); if (!quiet) { snd.turn(); buzz([12, 60, 12]); } }
    $('.unflip span').textContent = mineToTake() ? 'Take it back' : 'Call it off';
    $('.unflip').hidden = !!busy || !(mineToTake() || lets) || flip; // to a stack that has changed since, whoever proposed it has not said yes yet
    const buys = (!busy || lostAll()) && rebuyBelow(S) && !lets, broke = !busy && justBroke(S) && !S.rebuys?.some(r => r.person == S.you.id) && (S.hand || S.house || S.ofc)?.hand; if (buys && $('.buy').hidden) buysAt = performance.now();
    $('.buy').hidden = $('.much').hidden = !buys; if (buys) $('.buy span').textContent = `Rebuy ${fmt(usualRebuy(S))}`;
    if (broke && asked != broke) { asked = broke; live('You are out of chips'); if (!quiet) snd.turn(); }
    peelIt(); const sells = !queue && selling(); if (sells && $('.sell').hidden) { sellsAt = performance.now(); live(under()); if (!quiet) { snd.turn(); buzz([12, 60, 12]); } }
    $('.sell').hidden = $('.nosell').hidden = !sells; if (sells) $('.sell span').textContent = `Show, +${fmt(S.see.amount)}`;
    seeBox.update(); sellBox.update(); seeMarks();
    colourMarks();
    newTaker();
    if (mayBackUp() && !msg.t) try { if (!localStorage.getItem('poker-back')) { localStorage.setItem('poker-back', 1); note('Tap your cards to choose again', 3000); } } catch { /* then without */ }
    if (S.you.sell && !S.you.sell.no && (faded || !turn && !markable() /* there a tap marks */) && !queue && nothingAsked()) try { if (!localStorage.getItem('poker-show')) { localStorage.setItem('poker-show', 1); note('Tap your card to show it to everybody', 4500); } } catch { /* then without */ }
    const open = !queue && answering(); $('.once').hidden = $('.twice').hidden = !open;
    if (open && asked != S.run_twice.deadline) { asked = S.run_twice.deadline; live('Run it twice?'); if (!quiet) { snd.turn(); buzz([12, 60, 12]); } }
  }
  const askT = setInterval(() => {
    if (!S || queue) return; if (S.peel) peelIt();
    msg.classList.toggle('see', !!S.see); const cut = S.run_twice && msg.t && msg.pass; msg.under = S.run_twice ? cut || msg.under : ''; // the question comes at once, and who passed what stands small below it
    if (S.see || S.run_twice || S.flip || S.rebuy_wait || auctioning(H)) { msgBase = under(); if (!msg.t || S.see || cut) baseNote(); }
  }, 200);
  /* Drawmaha's draw: tap the cards that go, then draw. One card may come face up: everybody sees it, and you keep it or swap it for one face down */
  const picking = () => !!(turn?.legal.draw || turn?.legal.pick), deciding = () => !!turn?.legal.draw_keep;
  // From the flop on the cards can be marked before it is your turn to draw. Only this page knows: nothing is sent until you press Draw.
  const task = () => G(H?.game).pass ? passTask() : cutOf(H?.game) && G(H.game).draw && mine()?.split ? null : taskOf(H?.game); // what this game has you pick, other than a draw. After the split of one with a draw, the draw is next
  /** The pass that is on, or the next one: the cards can be marked while the betting runs. After the last one there is nothing to pick. */
  function passTask() {
    const n = PASS[H.street] ? S.passing && PASS[H.street] /* over: only "run it twice?" is left on this street */ : PASS[AHEAD[H.street]], L = H.players.filter(p => !p.folded).map(p => p.seat).sort((a, b) => a - b), to = passesTo(S.you.seat, L, H.places), cards = n == 1 ? 'a card' : n + ' cards';
    return {n: n || 0, to, go: `Pass ${n} to ${nameOf(to)}`, ask: `Pick ${cards} for ${nameOf(to)}`, mark: `${cards} to pass`, soon: !!n};
  }
  const markable = () => { const m = H && !H.done && (task() ? H.kind != 'flip' : G(H.game).draw) && (H.board.length > 2 || task()?.soon) && H.players.find(x => x.seat == S.you.seat && x.person == S.you.id); return !!m && !m.folded && !faded && (task() ? m.cards.length > 2 && !m.split && !m.ready && task().n > 0 : !m.drew.length); };
  /** Until everybody has chosen what to pass, who gets yours and whose you get are marked. Only from the number of places and who is in: never whether anybody has chosen. */
  function gets() {
    if (!G(H?.game).pass) return; const n = S.passing && !queue && H.kind != 'flip' && PASS[H.street], L = H.players.filter(p => !p.folded).map(p => p.seat).sort((a, b) => a - b), me = S.you.seat;
    const on = n && L.length > 1 && H.players.some(p => p.seat == me && p.person == S.you.id && !p.folded), to = on && passesTo(me, L, H.places), from = on && passesFrom(me, L, H.places);
    for (const p of P) { const t = !on ? '' : p.seat == to ? `${to == from ? 'Swap' : 'Gets'} ${n}` : p.seat == from ? `Passes you ${n}` : ''; if (t) drew(p, [n], t); else if (/^(Gets|Swap|Passes you) /.test(p.dw.textContent)) drew(p); }
  }
  /** With this pass your cards go to somebody else than with the one before, because somebody has folded: said once, when it begins, and only here. */
  let taker = '';
  function newTaker() {
    if (queue || !S.passing || !PASS[H?.street] || !markable() || taker == H.hand + H.street) return; taker = H.hand + H.street;
    const was = H.log.findLast(e => e.type == 'pass' && e.seat == S.you.seat)?.to, to = passTask().to, gone = H.players.find(p => p.seat == was)?.folded ? was : H.log.findLast(e => e.type == 'fold')?.seat;
    if (was == null || was == to || gone == null) return; const t = `${nameOf(gone)} folded, you pass to ${nameOf(to)}`; note(t, 3500); live(t);
  }
  let hinted = false;
  /** Marked before your turn to draw: said now, it goes by itself when it is your turn. "up" or "down": how one card is dealt. Only this page knows, and other marks take it back. */
  let ahead = null; const drawSoon = () => !turn && !queue && H?.street == 'draw' && !task() && markable() && !(S.legal && sent == keyOf(S)) && me().ce.some(c => c.sel);
  function hintMark() { if (hinted || queue || picking() || msg.t || !markable()) return; hinted = true; note(task() ? `Pick ${task().mark}` : g.big ? 'Click a card to mark it for the draw' : 'Tap cards to draw', 2600); msg.hint = true; words(); }
  function drawBtns() {
    gets(); const lot = auction?.lifted();
    if (lot) { $('.dr').hidden = $('.dr').disabled = false; $('.dr span').textContent = `Take ${cardText(lot)}`; return; }
    if (task()) {
      const on = markable() && choosing(H) && (picking() || !ready && !(S.legal && sent == keyOf(S))), full = me().ce.filter(c => c.sel).length == task().n; $('.dr').hidden = !on; $('.dr').disabled = !full; $('.dr span').textContent = task().go; $('.dn').hidden = $('.keep').hidden = $('.swap').hidden = true; if (!queue) { msgBase = under(); if (!msg.t) baseNote(); } /* while steps run, theirs are the words */ return;
    }
    $('.dr').disabled = false;
    const soon = drawSoon(), n = picking() || soon ? me().ce.filter(c => c.sel).length : 0, open = n == 1 && (soon || turn?.legal.draw?.open);
    $('.dr').hidden = !picking() && !soon || soon && ahead == 'down'; $('.dn').hidden = !open || soon && ahead == 'up'; for (const [b, how] of [['.dr', 'up'], ['.dn', 'down']]) if (soon) $(b).setAttribute('aria-pressed', String(ahead == how)); else $(b).removeAttribute('aria-pressed');
    $('.dn').firstChild.data = soon && ahead == 'down' ? 'Drawing 1 face down on your turn' : 'Face down'; $('.keep').hidden = $('.swap').hidden = !deciding();
    $('.dr span').textContent = n ? (soon && ahead ? 'Drawing ' : 'Draw ') + n + (open ? ' face up' : '') + (soon ? ahead ? ' on your turn' : ' on my turn' : '') : 'Stand pat';
  }
  // After a hand: mark what everybody may see, then the button says how much that is. Without a mark it is all of them. What is owed a bounty is chosen already.
  const offering = () => !$('.show').hidden && !S.you.bounty_card;
  const chosen = () => { const have = codes(S.hand.players.find(x => x.seat == S.you.seat).cards), L = offering() ? me().ce.filter(c => c.sel).map(c => have.indexOf(c.code)).filter(i => i >= 0) : []; return L.length < have.length ? L : []; };
  function showWords() {
    const n = $('.show').hidden || S.you.bounty_card ? 0 : chosen().length, t = S.you.bounty_card ? `Show ${cardText(H.bounty_card)}` : n == 1 ? 'Show this card' : n ? `Show ${n} cards` : 'Show cards';
    if ($('.show span').textContent != t) { $('.show span').textContent = t; showsAt = performance.now(); } // so that a second tap on the way to something else shows nothing
  }
  /* Money for showing cards (paysee.js): you tap a card of the other to ask for it, and the owner says Show or No. */
  const selling = () => !!S?.see && S.see.to == S.you.id && !S.see.no, sold = () => S.see.yours == null ? null : mine()?.cards[S.see.yours]?.card;
  let sellsAt = 0; // a press meant for what was there before must not show cards
  function sell(ok) {
    if (!selling() || ok && performance.now() - sellsAt < 400) return;
    S.see.no = true; draw();
    Promise.resolve(send('see_answer', {turn_id: S.turn_id, ok})).catch(e => { if (e.message == 'stale' || bye.signal.aborted || !S.see) return; S.see.no = false; draw(); note('That did not go through. Try again', 2200); });
  }
  $('.sell').onclick = () => sell(true); $('.nosell').onclick = () => sell(false);
  const maySee = () => turn && !queue && S.legal?.see, theirs = id => P[H.players.find(x => x.person == id)?.seat];
  const backs = () => { const p = maySee() && theirs(S.legal.see.person); return p ? p.ce.map((e, place) => ({e, place})).filter(c => !c.e.code) : []; };
  let lifted = []; // by the box, before anything is sent
  let tapClosed = false; addEventListener('pointerdown', () => { tapClosed = !!document.querySelector('.paying'); }, {capture: true, signal: bye.signal}); // before the boxes hear of it: a tap beside one only closes it, and is no tap on the board
  const seeBox = mountSee(root.parentNode /* the table itself is zoomed */, {send, now: () => S, cards: backs, mark: L => { lifted = L; seeMarks(); }}); bye.signal.addEventListener('abort', seeBox.off);
  function seeMarks() {
    const can = backs().map(c => c.e), x = S?.see, p = x && H && theirs(x.to), up = !p ? [] : !p.i ? x.no ? [] : p.ce.filter(c => x.yours == null || c.code == sold()) : S.sweats.some(w => w.cards && w.from == x.to) ? [] /* they lie in another order there */ : p.ce.filter((c, i) => x.card == null ? !c.code : i == x.card);
    for (const q of P) q.ce.forEach((c, i) => { const on = can.includes(c); c.classList.toggle('askable', on); c.classList.toggle('asked', up.includes(c) || on && lifted.includes(i) || !q.i && !!c.code && c.code == forSale() || q.i && !c.code && S?.sells?.some(x => x.card === i && P[H?.players.find(y => y.person == x.person)?.seat] == q)); });
    $('.tosee').hidden = !can.length;
    if (can.length && matchMedia('(hover: none)').matches) try { if (!localStorage.getItem('poker-see')) { localStorage.setItem('poker-see', 1); note(`Tap a card of ${theirs(S.legal.see.person).name} to pay to see it`, 4500); } } catch { /* then without */ }
  }
  /* The card nearest to the tap, by the part of it that shows: the next one lies on it, and on a phone the plate hides most of it. So there is some room above, and a little of the plate. */
  on(root, 'click', e => {
    const L = backs(); if (!L.length || e.target.closest('.aim')) return;
    const x = e.clientX, y = e.clientY, all = L.map(c => c.e.getBoundingClientRect()), el = theirs(S.legal.see.person).el, plate = el.querySelector('.plate').getBoundingClientRect(), other = e.target.closest('button,a,input,.card');
    if (other && !other.matches('.askable') && !el.contains(other)) return;
    const top = Math.min(...all.map(r => r.top)), low = Math.max(...all.map(r => r.bottom)), foot = plate.top > top && plate.top < low && all[0].left < plate.right && all.at(-1).right > plate.left ? plate.top + 8 : low + 12;
    if (y < top - 24 || y > foot || x < all[0].left - 12 || x > all.at(-1).right + 12) return;
    const far = all.map((r, i) => { const n = all[i + 1]; return Math.max(0, r.left - x, x - (n && n.left > r.left ? Math.min(r.right, n.left) : r.right)); });
    e.stopPropagation(); seeBox.open(L[far.indexOf(Math.min(...far))].place);
  }, {capture: true});
  const toSee = () => { const [c] = backs(); if (c) seeBox.open(c.place); }; $('.tosee').onclick = toSee;
  /* Your own card is tapped where a tap marks nothing: show it to the table, for money or for nothing. On the table stands nothing for it. */
  let onSale = null; // by the box, before anything is sent
  const ownCards = () => { const have = S?.you.sell && !queue ? codes(mine()?.cards || []) : []; return me()?.ce.map(e => ({e, index: have.indexOf(e.code)})).filter(c => S?.you.sell?.cards.includes(c.index)) || []; };
  const forSale = () => { const x = S?.sells?.find(x => x.person == S.you.id), i = onSale ?? x?.yours; return i == null ? null : codes(mine()?.cards || [])[i]; };
  const sellBox = mountSell(root.parentNode, {send, now: () => S, cards: ownCards, mark: i => { onSale = i; seeMarks(); }, shown: () => { note('Everybody sees it now', 2200); live('Everybody sees it now'); }}); bye.signal.addEventListener('abort', sellBox.off);
  const sellCard = c => { if (S?.you.sell) sellBox.open(ownCards().find(x => x.e == c)?.index); };
  const tapped = c => offering() || markable() || mayBackUp() ? pick(c) : sellCard(c);
  /* What you chose while others still choose comes back with a tap on your cards: they are marked as they were, and the button is there again. */
  const mayBackUp = () => { const b = S?.you.take_back; return !!b && !queue && H == S.hand && !(b.until && serverNow() >= b.until); };
  let backingUp = 0;
  function backUp() {
    if (performance.now() - backingUp < 1500 || performance.now() - playedAt < 400 /* the second half of a double tap */) return; backingUp = performance.now(); sent = ''; buzz(8);
    Promise.resolve(send('take_back', {hand: S.hand.hand, turn: S.hand.turn})).then(() => live('Taken back. Choose again'), () => {}).finally(() => { backingUp = 0; }); // too late: then the cards are on their way, and that is to be seen
  }
  /* Red or black (redblack.js): the empty board is the way in. */
  const colours = () => H && !H.done && !auctioning(H) && !mixing() ? S.you.red_black : null, mayColour = () => !queue && !!colours() && !colours().pick, has = x => `You have ${x.pick == 'red' ? 'Red' : 'Black'} for ${fmt(x.amount)}`;
  const boardAt = () => { const r = stage.getBoundingClientRect(), z = zoom(); return [r.left + g.cx * z, r.top + g.board * z, z]; };
  const colourBox = mountColours(root.parentNode, {send, now: () => S, may: mayColour, has: () => colours()?.pick && !colours().flop ? has(colours()) : '', picks, spot: () => { const [x, y, z] = boardAt(); return [x, y, y + (g.hero - g.hw * .7 - g.board) * z]; }, said: (c, n, always) => { const t = `${c == 'red' ? 'Red' : 'Black'} for ${n}${always ? ', every hand' : ''}`; betsTold = []; note(t, 2600); msg.hint = 'picks'; words(); live(t); }}); bye.signal.addEventListener('abort', colourBox.off);
  function tellPicks(L) {
    betsTold = msg.t && msg.hint == 'picks' ? [...betsTold, ...L] : L; const t = pickLine(betsTold); live(t);
    if (!msgBase) { note(t, 2600); msg.hint = 'picks'; words(); } // a question stays, and the line in the middle says it too
  }
  let opens = 0, everyCost = 0 /* what they said yes to for every hand */, flopTold; // the hand whose flop has been told
  const toColour = () => { const x = colours(); if (!x?.flop && !mixing() && (!queue || x?.pick)) colourBox.open(); }; $('.flop').onclick = toColour;
  on(root, 'pointerdown', () => clearTimeout(opens), {capture: true});
  on(root, 'click', e => {
    const x = colours(); if (!x && !S?.you.red_black_every && !picks().length || !H || H.done || queue || x?.flop || H.board?.length || H.boards?.[0]?.length || tapClosed || e.target.closest('button,a,input,.card,.plate')) return;
    const [cx, cy, z] = boardAt(); if (Math.abs(e.clientX - cx) > 2.5 * (bx(1) - bx(0)) * z || Math.abs(e.clientY - cy) > (g.bw * .7 + 6) * z) return;
    clearTimeout(opens); opens = setTimeout(toColour, free() ? 360 : 0); // two taps are a check
  });
  /** One thing at a time: a hint waits until nothing else asks or tells you something. */
  const nothingAsked = () => !intro && !msg.t && !msgBase && !P.some(p => !p.i && p.bet) /* your own chips lie where the words go: another hand will do */ && !document.querySelector('#notices .notice');
  function colourMarks() {
    const every = S.you.red_black_every, cost = S.table.red_black_amount;
    if (everyCost && !every && S.table.red_black && cost != everyCost) { const t = `Red or black is ${fmt(cost)} now. Your pick for every hand is off`; note(t, 4000); live(t); }
    everyCost = every ? cost : 0;
    colourBox.update(); const can = mayColour(); showPicks(); $('.flop').hidden = !can && !picks().length; $('.flop').textContent = `Red or black flop${picks().length ? `. ${pickLine(picks())}` : ''}`;
    if (!can && msg.t && msg.firstChild.textContent.endsWith('red or black flop')) { clearTimeout(msg.t); baseNote(); } // too late for it
    if (can && nothingAsked()) try { if (!localStorage.getItem('poker-colours')) { localStorage.setItem('poker-colours', 1); note(matchMedia('(hover: none)').matches ? 'Tap the empty board to bet on a red or black flop' : 'Click the empty board, or Shift\u00a0R, to bet on a red or black flop', 5000); } } catch { /* then without */ }
    flopTold ??= H?.board?.length || H?.boards?.[0]?.length ? H.hand : ''; // the page was loaded with the flop on the table: it has been told before
    const x = colours(); if (queue || flopTold == H?.hand || !S.red_black && !x?.flop || H?.done) return;
    flopTold = H.hand; if (!S.red_black && S.you.red_black_every) return; // every hand: not every time that nobody was against it
    const t = S.red_black ? colourLine(S.red_black, S.you.id) : `${x.flop == 'red' ? 'Red' : 'Black'}. Nobody took the other side: your ${fmt(x.amount)} stays`; note(t, 3600); live(t);
  }
  function pick(c) {
    if (c && !offering() && mayBackUp()) return backUp();
    if (c && offering()) { c.sel = !c.sel; buzz(6); refan(me()); showWords(); return live($('.show span').textContent); }
    if (!c || !markable()) return; if (!task() && me().ce.indexOf(c) < me().cut) return note(`Your two for ${apart(H.game)[1]} stay`, 1600); ready = false; ahead = null; c.sel = !c.sel; const L = me().ce.filter(x => x.sel && x != c); if (task() && c.sel && L.length >= task().n) L[0].sel = false; buzz(6); refan(me()); if (task()) hinted = true; if (picking() || task()) return drawBtns(); drawBtns();
    const n = me().ce.filter(c => c.sel).length, t = n ? `Marked ${n} for the draw` : 'No cards marked'; hinted = true; note(t); live(t);
  }
  let ready = false; // pressed while the page still showed what came before
  function drawIt(open) {
    if (auction.lifted()) return auction.take();
    if (task()) {
      const have = codes(mine().cards), cards = me().ce.filter(c => c.sel).map(c => have.indexOf(c.code)); if (!markable() || !choosing(H) || cards.length != task().n || cards.includes(-1)) return;
      if (picking()) return played({action: turn.legal.pick.do, cards}); ready = true; buzz(8); return drawBtns();
    }
    if (drawSoon()) { ahead = ahead ? null : open === false ? 'down' : 'up'; buzz(8); drawBtns(); return live(ahead ? 'It goes by itself on your turn' : 'Taken back'); }
    if (!picking() || !open && $('.dn').hidden) return;
    const have = codes(mine().cards), cards = me().ce.filter(c => c.sel).map(c => have.indexOf(c.code)), up = !!open && cards.length == 1 && L().draw.open;
    if (cards.includes(-1)) return;
    played({action: 'draw', cards, ...(up && {open: true})});
  }
  function keepIt(keep) { if (deciding()) played({action: 'draw_keep', keep}); }
  let playedAt = 0;
  function played(f) { ready = false; ahead = null; playedAt = performance.now(); const d = turn; endTurn(); mode('wait'); deliver(d.key, 'act', {hand: d.hand, turn: d.turn, ...f}); }
  $('.dr').onclick = () => drawIt(true); $('.dn').onclick = () => drawIt(false); $('.keep').onclick = () => keepIt(true); $('.swap').onclick = () => keepIt(false);
  let saidAt = 0; $('.pills').addEventListener('click', e => { if (performance.now() - saidAt < 400) e.stopPropagation(); }, true); // the second half of a double tap must not sit you out: other buttons take their place
  function join(yes) { if ($('.join').hidden) return; saidAt = performance.now(); const amount = S.flip.share ?? S.flip.amount; S.flip.yours = yes; if (yes) S.flip.in.push(S.you.id); draw(); tell('flip_join', yes ? {yes, amount} : {yes}); }
  $('.join').onclick = () => join(true); $('.pass').onclick = () => join(false);
  function letFlip() { if ($('.letflip').hidden) return; saidAt = performance.now(); if (invited()) S.flip.yours = false; S.flip_by.ok = true; S.flip.needs = null; draw(); tell('flip_ok', {out: true}); } $('.letflip').onclick = letFlip;
  const unflip = () => { $('.unflip').hidden = true; tell('flip_cancel'); }; $('.unflip').onclick = unflip;
  function answer(yes) { if ($('.twice').hidden) return; $('.once').hidden = $('.twice').hidden = true; S.run_twice.yours = yes; if (yes && S.run_twice.twice) S.run_twice.twice.push(S.you.seat); draw(); msgBase = under(); baseNote(); tell('run_twice', S.turn_id ? {yes, turn_id: S.turn_id} : {yes}); }
  let buysAt = 0; // a press meant for what was there before must not buy chips
  function buy(usual) { if ($('.buy').hidden || performance.now() - buysAt < 400) return; usual ? doing(send('rebuy', {amount: usualRebuy(S)}), $('.buy')) : askAdd(send, () => S); }
  $('.buy').onclick = () => buy(true); $('.much').onclick = () => buy(false);
  $('.once').onclick = () => answer(false); $('.twice').onclick = () => answer(true);

  /* ---------- the clock, by the server's time ---------- */
  let clock = null, tickT = 0;
  const timerKey = t => [t.seat, t.deadline, t.bank_deadline].join();
  // While everybody chooses, the clock is yours until you have, and all who are waited for are lit.
  const passClock = () => S.passing?.waiting.find(x => x.seat == S.you.seat && x.deadline), timed = () => S.timer || passClock();
  let waits = [];
  function lights() {
    waits.forEach(w => { w.anim?.cancel(); if (clock?.p != w.p) w.p.el.classList.remove('act'); });
    waits = (S.passing?.waiting || []).filter(t => t.seat != S.you.seat || !t.deadline).map(t => {
      const p = P[t.seat], end = Math.max(t.deadline || 0, serverNow() < t.deadline ? 0 : t.bank_deadline || 0), left = Math.max(0, end - serverNow()); p.el.classList.add('act');
      return {p, anim: end ? p.ring.animate([{'--t': Math.min(1, left / TURN)}, {'--t': 0}], {duration: Math.max(1, left), fill: 'forwards'}) : null};
    });
  }
  function ring() {
    const t = timed(), key = t ? timerKey(t) : '', same = clock?.key == key;
    if (!same) stopClock(); // before the others light up: whose turn it was may be one of them
    if (S.passing || waits.length) lights();
    if (same || !t) return;
    clock = {key, t, p: P[t.seat], bank: false, said: false, alerted: t.deadline - serverNow() < 8e3, ticked: auctioning(S.hand) ? 2 : 5};
    clock.p.el.classList.add('act'); sweepRing(t.deadline, auctioning(S.hand) ? 5e3 : TURN); tickT = setInterval(tick, 200); tick();
  }
  function sweepRing(end, full) {
    const at = serverNow(), left = Math.max(0, end - at); clock.anim?.cancel(); clock.off = at - performance.now(); clock.sweep = [end, full];
    clock.anim = clock.p.ring.animate([{'--t': Math.min(1, left / full)}, {'--t': 0}], {duration: Math.max(1, left), fill: 'forwards'});
  }
  function tick() {
    const {t, p} = clock, now = serverNow(), bank = t.bank_deadline - t.deadline, yours = (turn || S.house?.legal || S.ofc?.mine?.now) && p.seat == S.you.seat;
    if (Math.abs(now - performance.now() - clock.off) > 40) sweepRing(...clock.sweep); // the server's time is known better now
    if (now >= t.deadline && bank > 500) {
      if (!clock.bank) { clock.bank = true; p.el.classList.add('bank'); sweepRing(t.bank_deadline, bank); if (bank > 12e3) clock.alerted = false; }
      clock.said = true; clearTimeout(p.tm); p.tm = 0; p.nm.textContent = (g.big ? 'Time bank ' : S.house ? 'Time ' : 'Bank ') + Math.max(0, Math.ceil((t.bank_deadline - now) / 1e3)); p.nm.classList.add('say');
    }
    const left = (clock.bank ? t.bank_deadline : t.deadline) - now, last = clock.bank || bank <= 500;
    p.el.classList.toggle('late', left <= Math.min(8e3, clock.sweep[1] / 3));
    if (!yours) return;
    // Eight seconds before the time runs out, and again before the time bank does. The ticking is for the real end only.
    if (left <= 8e3 && left > 0 && !clock.alerted) {
      clock.alerted = true; snd.late(); buzz([60, 70, 60, 70, 120]);
      const w = last ? '8 seconds left' : '8 seconds left, then your time bank'; note(g.w < 340 ? '8 seconds' : w, 2200); live(w); // there the bets of five figures come close
    }
    const s = Math.ceil(left / 1e3);
    if (last && s > 0 && s <= 5 && s <= clock.ticked) { clock.ticked = s - 1; snd.tick(5 - s); buzz(10 + (5 - s) * 6); }
  }

  /* ---------- your turn ---------- */
  let turn = null, val = 0, ghost = null, t0 = 0, sent = '', auto = null, legalAt = null, wasTitle = '';
  let pre = null, seen = null, pressed = 0, told = '';
  const keyOf = s => s.legal && s.hand ? s.turn_id : '';
  const L = () => turn.legal, purse = (h, m) => m?.partner == null /* who watches or was not dealt in has none */ ? m : {...m, stack: Math.min(m.stack, h.players.find(x => x.seat == m.partner).stack)}, mine = () => purse(H, H.players.find(x => x.seat == S.you.seat)); // a team can bet twice what its shorter partner has
  const each = () => G(S.hand?.game).team ? '\u00a0each' : '';
  const lim = () => L().raise, whole = () => { const m = mine(); return m.bet + m.stack; };
  const cur = h => Math.max(0, ...h.players.map(p => p.bet));
  /** Chips to call right now, whether or not it is your turn. */
  function price(s) { const h = s.hand, m = purse(h, h.players.find(x => x.seat == s.you.seat)); return s.legal ? s.legal.call || 0 : Math.min(Math.max(0, cur(h) - m.bet), m.stack); }
  /* A bid is made with the slider for a raise. It is nobody's turn, so it has a turn of its own: from 0 up, and the middle button is for no bid. */
  const bidding = () => !!turn?.bid, bidTurn = s => ({bid: true, hand: s.hand.hand, key: 'bid ' + s.hand.hand, legal: {raise: {kind: 'bid', min: 0, max: s.bid.most, pot: null}, call: null, check: false, fold: false}});
  const canRaise = () => !!(turn && L().raise);
  const beyond = mountOver(); // from pot limit to no limit
  const unit = () => { const bb = bigBlind; return [5000, 1000, 500, 100, 25, 5].find(u => u <= bb / 2) || 1; };
  function presets() {
    if (bidding()) { const {max} = lim(), all = max >= mine().stack; return [...[1, 2, 4].map(n => [n + 'x', n * bigBlind]).filter(([, v]) => v < max), [all ? 'All in' : 'Max', max]]; }
    const {min, max, pot: full} = lim(), bb = H.log.find(e => e.type == 'straddle')?.amount || bigBlind, u = unit(), c = cur(H), all = max >= whole();
    const round = v => Math.round(v / u) * u, pt = f => round(c + f * (H.pot / (each() ? 2 : 1) + (L().call || 0))), top = all ? ['All in', max] : ['Pot', max];
    const first = H.street == 'preflop' && c <= bb, own = ownBets(first, {min, max, of: pt, blinds: n => round(n * bb)});
    if (own) return [...own, top];
    const list = min == max ? [top] : H.street == 'preflop' && c <= bb ? [['Min', min], ['2.5x', round(2.5 * bb)], ['3x', 3 * bb], ...(all ? [['4x', 4 * bb]] : []), top]
      : [['Min', min], ['Half', pt(.5)], ['3/4', pt(.75)], ...(all ? [['Pot', full ?? pt(1)]] : []), top];
    return list.map(([a, v]) => [a, Math.max(min, Math.min(max, v))]);
  }
  const v2f = v => { const {min, max} = lim(); return max <= min ? 1 : Math.pow((v - min) / (max - min), 1 / 3); };
  const f2v = f => { const {min, max} = lim(), u = unit(); return f >= 1 ? max : Math.max(min, Math.min(max, Math.round((min + (max - min) * Math.pow(f, 3)) / u) * u)); };
  // On a phone the sizes stay hidden until Raise is pressed, unless there is only one size.
  const closed = () => !g.big && !bidding() && !bar.classList.contains('sizing') && lim().min < lim().max;
  function sizes(open) { bar.classList.toggle('sizing', open); if (!open) unghost(); setVal(val, open && 'set'); }
  function unghost() { drop(ghost); ghost = null; if (S && me().chips) me().chips.style.opacity = ''; }
  const along = f => `calc(14px + ${f} * (100% - 28px))`;
  function setVal(v, why) {
    const {min, max, kind} = lim(); v = Math.max(min, Math.min(max, v)); if (v != val || closed()) beyond.reset(); val = v;
    if (why && !g.big) bar.classList.add('sizing');
    const f = v2f(v); $('.knob').style.left = along(f); $('.track u').style.width = `calc(${f} * (100% - 28px))`;
    const verb = {bet: 'Bet', complete: 'Complete'}[kind] || 'Raise', t = closed() ? verb : kind == 'bid' ? v ? (v >= mine().stack ? 'All in ' : 'Bid ') + fmt(v) : 'Bid' : v >= whole() ? 'All in ' + fmt(v) : verb + (kind == 'bet' ? ' ' : ' to ') + fmt(v) + each();
    label(B.raise, B.raise.children[0], t, 12); B.raise.classList.toggle('sure', beyond.asking());
    if (beyond.asking()) { const b = document.createElement('b'), s = B.raise.children[0]; b.textContent = 'Press again'; s.textContent = overText(v >= whole() ? 'All in for ' + fmt(v) : t, v, lim().pot, cur(H)); s.append('\n', b); }
    $('.amount').textContent = fmt(v);
    root.querySelectorAll('.p').forEach(b => b.classList.toggle('on', +b.dataset.v == v));
    track.setAttribute('aria-valuemin', min); track.setAttribute('aria-valuemax', max); track.setAttribute('aria-valuenow', v); track.setAttribute('aria-valuetext', fmt(v));
    if (why && !bidding()) { if (!ghost) { ghost = mkChips(v, ...g.bets[0], true); ghost.a.onclick = exact; } fill(ghost, v); if (me().chips) me().chips.style.opacity = 0; }
  }
  function sizing() {
    const list = presets();
    $('.pre').style.gridTemplateColumns = `repeat(${list.length},1fr)`;
    $('.pre').replaceChildren(...list.map(([a, v], i) => { const b = document.createElement('button'), k = document.createElement('kbd'); b.className = 'p'; b.dataset.v = v; k.textContent = i + 1; b.append(a, k); b.onclick = () => { if (turn) { setVal(v, 'set'); buzz(8); } }; return b; }));
    root.querySelectorAll('.track s').forEach(s => s.remove());
    list.slice(1, -1).forEach(([, v]) => { const s = document.createElement('s'); s.style.left = along(v2f(v)); track.insertBefore(s, $('.knob')); });
  }
  function ask(silent) {
    if (wantsBid(S)) {
      turn = bidTurn(S); mode('act'); bar.classList.add('bidding', 'sizing'); label(B.call, B.call.children[0], 'No bid', 10); B.raise.classList.remove('none'); $('.size').classList.remove('none'); $('.size').inert = false;
      sizing(); setVal(presets()[Math.min(1, presets().length - 1)][1], 'set'); t0 = performance.now(); refan(me()); msgBase = under(); baseNote();
      if (auction.asks() && !silent) { snd.turn(); buzz([12, 60, 12]); } return live(msgBase);
    }
    turn = {hand: H.hand, turn: H.turn, key: keyOf(S), legal: S.legal};
    if (L().take) { mode('wait'); auction.turn(); msgBase = under(); baseNote(); if (!silent && told != keyOf(S)) { snd.turn(); buzz([12, 60, 12]); } told = keyOf(S); if (document.title != 'Your turn') wasTitle = document.title; document.title = 'Your turn'; return live(msgBase); }
    const draws = picking() || deciding(); mode(draws ? 'wait' : 'act');
    if (draws) { msgBase = under(); baseNote(); drawBtns(); refan(me()); if (ready && turn.legal.pick) return drawIt(); if (ahead && turn.legal.draw && me().ce.some(c => c.sel)) return drawIt(ahead == 'up' || !turn.legal.draw.open); ahead = null; }
    callText(); const can = !!L().raise; B.raise.classList.toggle('none', !can); $('.size').classList.toggle('none', !can); ($('.size').inert = !can);
    beyond.reset(); if (can) { sizing(); setVal(presets()[0][1]); }
    $('.rollit').hidden = !L().roll;
    t0 = performance.now(); if (!silent && told != keyOf(S)) { snd.turn(); buzz([12, 60, 12]); } told = keyOf(S); // once for each turn
    if (document.title != 'Your turn') wasTitle = document.title;
    document.title = 'Your turn'; live(draws ? msgBase : 'Your turn. ' + B.call.children[0].textContent);
  }
  function endTurn() {
    if (!turn) return; beyond.reset(); B.raise.classList.remove('sure'); const draws = picking() || deciding(), bid = bidding(); mix(false); turn = null; bar.classList.remove('bidding'); if (bid) refan(me()); $('.rollit').hidden = true; unghost(); if (draws) { drawBtns(); msgBase = under(); if (!msg.t) baseNote(); } if ($('.type').open) $('.type').close();
    if (document.title == 'Your turn') document.title = wasTitle; if (root.contains(document.activeElement)) document.activeElement.blur();
  }
  function commit(d, a, amount) {
    const l = d.legal, key = d.key; endTurn(); mode('wait');
    if (d.bid) { // as if it had arrived: only this page is told how much, by the server too
      const n = a == 'raise' ? amount : 0; S.bid.yours = n; S.hand.auction.said.push(S.you.seat); draw();
      return Promise.resolve(send('bid', {hand: d.hand, amount: n})).catch(e => { if (e.message == 'stale' || bye.signal.aborted || S.hand?.hand != d.hand || !S.bid) return; S.bid.yours = null; draw(); note('That did not go through. Try again', 2200); });
    }
    const msg = {hand: d.hand, turn: d.turn, action: a == 'fold' ? 'fold' : a == 'raise' ? l.raise.kind : l.check ? 'check' : 'call'};
    if (a == 'raise') msg.amount = amount;
    deliver(key, 'act', msg);
  }
  function deliver(key, type, msg) {
    sent = key;
    Promise.resolve(send(type, msg)).catch(e => {
      if (e.message == 'stale' || e.message == 'not_your_turn' || bye.signal.aborted || sent != key || keyOf(S) != key) return; // the table has moved on by itself
      sent = ''; controls(true); note('That did not go through. Try again', 2200);
    });
  }
  // Long amounts get smaller type before they would touch the edge of the button.
  function label(b, span, t, room) { span.textContent = t; b.classList.toggle('long', t.length > room); b.classList.toggle('longer', t.length > room + 3); }
  const callText = () => { const c = L().call; label(B.call, B.call.children[0], c ? (c >= mine().stack ? 'All in ' : 'Call ') + fmt(c) + each() : 'Check', 10); };
  function units() {
    if (!S) return;
    P.forEach(p => p.name && money(p, true)); root.querySelectorAll('.chips').forEach(e => { if (e.a && e.n != null) e.a.textContent = fmt(e.n); });
    if (!queue) draw(true); if (turn) { callText(); if (canRaise()) setVal(val); }
  }
  const free = () => turn && L().check;
  /* The buttons change under your finger when your turn comes. A press in that moment means what the old button said: Check/fold, Check or Call N, Call any. */
  for (const n of ['pointerdown', 'keydown']) on(window, n, () => pressed = performance.now(), {capture: true});
  const early = () => turn && pressed - t0 < EARLY;
  function aimed(a) {
    if (seen == null || bidding()) return;
    pre = {a, c: seen, st: S.hand?.street}; const same = a != 'call' || seen == (L().call || 0), r = planned(turn.legal);
    if (r) commit(turn, r); else if (!same) note('The bet changed. Choose again', 1800);
  }
  function act(a) {
    if (!turn || bidding() && a == 'fold') return; if (picking() || L().take) return a == 'call' && drawIt(true); if (deciding()) return; if (early() && a != 'raise') return bidding() || aimed(a);
    if (a == 'fold' && free()) { B.fold.classList.remove('shake'); void B.fold.offsetWidth; B.fold.classList.add('shake'); note('Checking is free'); return; }
    if (a == 'raise' && canRaise() && !bidding()) { const was = beyond.asking(), held = beyond.holds(S, val, lim().pot); if (held && was) return; if (held) { setVal(val, 'set'); return live(B.raise.children[0].textContent.replace('\n', '. ')); } }
    if (a != 'raise' || canRaise()) commit(turn, a, val);
  }
  /* press feedback on touch-down, commit on release, drag off to cancel */
  for (const n of ['fold', 'call', 'raise']) {
    const b = B[n], off = () => b.classList.remove('dn');
    on(b, 'pointerdown', () => { b.classList.add('dn'); buzz(6); });
    for (const e of ['pointerup', 'pointerleave', 'pointercancel']) on(b, e, off);
    on(b, 'click', e => n != 'raise' || !turn || bidding() ? act(n) : e.detail && early() ? aimed('any') : closed() ? sizes(true) : act(n));
  }
  on(B.raise, 'keydown', e => { if (e.repeat) e.preventDefault(); }); // a key held down is one press
  $('.a.shut').onclick = () => { if (canRaise()) sizes(false); };
  /* bet track: follows the finger, clicks into presets */
  {
    let last = null;
    const go = e => {
      const r = track.getBoundingClientRect(), z = r.width / track.offsetWidth, f = Math.max(0, Math.min(1, (e.clientX - r.left - 14 * z) / (r.width - 28 * z))); let v = f2v(f), hit = null;
      for (const [, pv] of presets()) if (Math.abs(v2f(pv) - f) < .022) { v = pv; hit = pv; }
      if (hit != null && hit != last) buzz(10); last = hit; setVal(v, 'drag');
    };
    on(track, 'pointerdown', e => { if (!canRaise()) return; track.setPointerCapture(e.pointerId); track.classList.add('drag'); go(e); });
    on(track, 'pointermove', e => { if (canRaise() && track.hasPointerCapture(e.pointerId)) go(e); });
    for (const n of ['pointerup', 'pointercancel']) on(track, n, () => { track.classList.remove('drag'); last = null; });
  }
  /* Roll for it: one bar cut into call and fold, so it always adds up. The server opens the hands and rolls at once. */
  const odds2 = $('.odds'), mixing = () => bar.classList.contains('mixing'); let cut = 50;
  function mix(on) {
    if (on == mixing() || on && $('.rollit').hidden) return;
    if (on && bar.classList.contains('sizing')) { bar.classList.remove('sizing'); unghost(); if (canRaise()) setVal(val); }
    bar.classList.toggle('mixing', on); if (on) { cutTo(50); if (root.contains(document.activeElement)) odds2.focus({preventScroll: true}); }
    words(); msgBase = under(); baseNote();
  }
  function cutTo(v) {
    v = Math.max(5, Math.min(95, v)); if (v != cut) buzz(6); cut = v; const [c, f, u] = odds2.children;
    [[c, v], [f, 100 - v]].forEach(([e, n]) => { e.style.width = n + '%'; e.classList.toggle('slim', n < 25); e.lastChild.textContent = n + '%'; }); u.style.left = v + '%';
    odds2.setAttribute('aria-valuenow', v); odds2.setAttribute('aria-valuetext', `${v}% call, ${100 - v}% fold`);
  }
  const cutAt = e => { const r = odds2.getBoundingClientRect(); cutTo(Math.round((e.clientX - r.left) / r.width * 20) * 5); };
  on(odds2, 'pointerdown', e => { odds2.setPointerCapture(e.pointerId); cutAt(e); });
  on(odds2, 'pointermove', e => { if (odds2.hasPointerCapture(e.pointerId)) cutAt(e); });
  function throwIt() { if (!turn || !mixing()) return; const {key, hand} = turn, call = cut; endTurn(); mode('wait'); deliver(key, 'roll_offer', {hand, turn_id: key, call}); }
  $('.rollit').onclick = () => mix(true); $('.back').onclick = () => mix(false); $('.throw').onclick = throwIt;
  const MIX = {enter: throwIt, escape: () => mix(false), o: () => mix(false), arrowright: e => cutTo(cut + (e.shiftKey ? 1 : 5)), arrowleft: e => cutTo(cut - (e.shiftKey ? 1 : 5))}; MIX.arrowup = MIX.arrowright; MIX.arrowdown = MIX.arrowleft;
  function exact() { if (!canRaise()) return; toggle('.type'); const i = $('.exact'); i.inputMode = cfg.unit == 'bb' ? 'decimal' : keys(); i.value = cfg.unit == 'bb' ? val / bigBlind : num(val); i.focus(); i.select(); }
  $('.amount').onclick = exact;
  on($('.type form'), 'submit', e => { e.preventDefault(); $('.type').close(); $('.exact').blur(); const t = $('.exact').value, v = cfg.unit == 'bb' ? Math.round(parseFloat(t.replace(',', '.')) * bigBlind) : amount(t); if (canRaise() && v) setVal(v, 'set'); else if (t && !v) note('That is not an amount', 1800); });

  /* every action has a key */
  const cycle = (k, what) => note(`${what}: ${nextLook(k)}`);
  /** Pressed by accident it changes every number on the table: the first time it says the way back. */
  function bigUnit() {
    const name = nextLook('unit'); let told = true;
    if (cfg.unit == 'bb') try { told = localStorage.getItem('poker.unit'); localStorage.setItem('poker.unit', '1'); } catch { told = false; }
    told ? note(`Amounts: ${name}`) : note('Amounts in big blinds. U changes back.', 4000);
  }
  const step = n => canRaise() && setVal(val + n * bigBlind, 'drag'), up = e => step(e.shiftKey ? 5 : 1), down = e => step(e.shiftKey ? -5 : -1);
  const KEYS = {f: () => selling() ? sell(false) : turn ? act('fold') : plan('fold'), c: () => selling() ? sell(true) : turn ? act('call') : $('.dr').hidden ? plan('call') : drawIt(), y: () => turn ? early() && aimed('any') : plan('any'), r: () => $('.rabbit').hidden ? canRaise() && B.raise.click() : $('.rabbit').click(),
    o: () => outs.on() ? outs.toggle() : mix(true), z: () => peel.mine() ? peel.press(true) : takePeel(), enter: exact, m: mute, g: e => cycle(...e.shiftKey ? ['felt', 'Felt colour'] : ['cloth', 'Felt']), b: () => cycle('pat', 'Card back'), d: () => picking() || drawSoon() && !$('.dn').hidden ? drawIt(false) : cycle('deck', 'Suit colours'), u: bigUnit, x: () => FACES.length && cycle('face', 'Cards'), arrowup: up, arrowright: up, arrowdown: down, arrowleft: down};
  for (const i of [1, 2, 3, 4, 5, 6, 7]) KEYS[i] = () => i == 3 && !$('.letflip').hidden ? letFlip() : S?.you.watching && $('.letflip').hidden ? kept() && i < 3 && sitDown(i == 1 ? 'sit' : 'pass') : auctioning(H) && !bidding() ? auction.press(i - 1) : !$('.join').hidden ? i < 3 && join(i == 1) : !$('.unflip').hidden ? i == 2 && unflip() : !$('.buy').hidden ? i < 3 && buy(i == 1) : picking() ? pick(me().ce[i - 1]) : deciding() ? i < 3 && keepIt(i == 1) : !$('.twice').hidden ? i < 3 && answer(i == 2) : turn ? canRaise() && root.querySelectorAll('.p')[i - 1]?.click() : pick(me().ce[i - 1]);
  on(window, 'keyup', e => { if (e.key.toLowerCase() == 'z') peel.press(false); });
  on(window, 'keydown', e => {
    if (!S || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input,textarea,select,[contenteditable]')) return;
    const k = e.key.toLowerCase(), f = mixing() ? MIX[k] || (/^[r\d]$/.test(k) ? null : KEYS[k]) : KEYS[k]; if (!f || (e.repeat || e.shiftKey && k != 'g') && !k.startsWith('arrow')) return;
    if (document.querySelector('dialog[open]')) return;
    if ((k == 'enter' || k.startsWith('arrow')) && e.target != document.body && !root.contains(e.target) || k == 'enter' && e.target.closest?.('button,a')) return;
    e.preventDefault(); f(e);
  });

  /* knock twice on the felt to check */
  { let n = 0; on($('.felt'), 'pointerdown', () => { const t = performance.now(); if (t - n < 350 && free() && !early()) { n = 0; act('call'); } else n = t; }); }
  /* your cards are physical: drag them any time, flick them up to fold */
  function grab(p) {
    p.ce.forEach(el => {
      if (el.grab) return; el.grab = true; let live = false; el.addEventListener('click', () => { if (faded && !live && p.ce.includes(el)) tapped(el); }); // folded cards are not to be dragged, but still to be shown
      let held = null, hist = [];
      const off = () => p.ce != held.els || faded; // the cards have changed since
      el.addEventListener('pointerdown', e => {
        live = !faded; // the flick that folds them ends in a click too, which is no tap on a folded card
        if (!p.ce.includes(el) || faded) return; el.setPointerCapture(e.pointerId);
        const at = p.ce.map(c => { const m = new DOMMatrix(getComputedStyle(c).transform); return [m.e, m.f]; });
        held = {t: e.timeStamp, x: e.clientX, y: e.clientY, at, els: p.ce}; hist = [[e.timeStamp, e.clientX, e.clientY]]; p.ce.forEach((c, i) => { const s = spotOf(p, i); c.held = true; put(c, ...at[i], s[2], s[3] * 1.04); });
      });
      el.addEventListener('pointermove', e => {
        if (!held || off()) return; const z = zoom(), dx = (e.clientX - held.x) / z, dy = (e.clientY - held.y) / z; hist.push([e.timeStamp, e.clientX, e.clientY]); if (hist.length > 6) hist.shift();
        p.ce.forEach((c, i) => { const s = spotOf(p, i); put(c, held.at[i][0] + dx, held.at[i][1] + dy, s[2] + dx * .05, s[3] * 1.04); });
      });
      const up = e => {
        if (!held) return; const a = hist[0], b = hist[hist.length - 1], z = zoom(), vy = (b[2] - a[2]) / z / Math.max(8, b[0] - a[0]) * 1000, end = (b[2] - held.y) / z + vy * .18, moved = Math.hypot(b[1] - held.x, b[2] - held.y), gone = off(), quick = e.timeStamp - held.t < 500;
        held.els.forEach(c => c.held = false); held = null; if (gone) return;
        if (moved < 10 && e.type == 'pointerup' && (picking() || quick)) tapped(el); // a long hold is a look, not a mark
        else if (moved < 10 && e.type == 'pointerup' && markable()) sellCard(el); // but where a tap marks, it sells
        else if (!picking() && end < -g.h * .24 && turn && !deciding()) { if (!free()) return act('fold'); note('Checking is free'); }
        p.ce.forEach((c, i) => { const s = spotOf(p, i); mv(c, s[0], s[1], {r: s[2], s: s[3], ms: picking() ? 260 : 560, ease: SNAP}); });
      };
      el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    });
  }

  /* ---------- decide before your turn ---------- */
  const A = a => $(`.adv [data-a=${a}]`);
  function mode(m) { bar.classList.remove('sizing', 'mixing'); bar.classList.toggle('before', m == 'adv'); bar.classList.toggle('wait', m != 'act'); $('.go').inert = m != 'act'; if (m != 'act') $('.size').inert = true; }
  function adv() {
    const c = seen = price(S); mode('adv'); if (stale()) pre = null;
    if (pre?.a == 'call' && pre.c != c) { pre = null; if (c) note('The bet changed, so your choice was cleared', 1800); }
    A('fold').children[1].textContent = c ? 'Fold' : 'Check / fold'; A('call').children[1].textContent = c ? 'Call ' + fmt(c) + each() : 'Check';
    for (const a of ['fold', 'call', 'any']) A(a).setAttribute('aria-pressed', pre?.a == a);
  }
  const stale = () => pre?.a == 'any' && pre.st != S.hand?.street; // meant for the bets of that street, not to check on the next
  function plan(a) { if (!bar.classList.contains('before')) return; pre = pre?.a == a ? null : {a, c: seen, st: S.hand.street, t: performance.now()}; buzz(8); adv(); }
  root.querySelectorAll('.adv button').forEach(b => { b.onpointerdown = e => e.button || plan(b.dataset.a); b.onclick = e => e.detail || plan(b.dataset.a); }); // on touch-down, so a press that straddles the switch still counts
  // What the plan means now that it is your turn; null = ask as usual.
  function planned(l) {
    const q = stale() ? null : pre, c = l.call || 0; pre = null; if (!q) return null;
    if (q.a == 'fold') return l.check ? 'call' : 'fold';
    if (q.a == 'call' && q.c != c) { if (q.t) note('The bet changed, so your choice was cleared', 1800); return null; }
    return 'call';
  }
  /** Everybody chooses at once and only you have not: the sound of your turn once more, but not right after the first. */
  let lastT = 0, lastFor = null;
  function lastOne(silent) {
    const only = () => { const h = S?.hand, L = S?.passing && h && !h.done ? h.players.filter(p => 'ready' in p) : [], open = L.filter(p => !p.ready); return L.length > 1 && open.length == 1 && open[0].person == S.you.id && picking() ? `${h.hand} ${h.street}` : null; }, now = only();
    if (!now || now == lastFor) return;
    lastFor = now; clearTimeout(lastT); if (!silent) lastT = setTimeout(() => { if (!bye.signal.aborted && only() == now) { remind.said(); snd.turn(); buzz([12, 60, 12]); live('Everybody waits for you'); } }, Math.max(0, 3000 - (performance.now() - t0)));
  }
  /** What waits for you: your turn in any form, also a pass, a draw or a pick, a hand against the bank, and the choice of the next game. */
  const waiting = () => turn ? turn.key : queue || $('.choose').querySelector(':scope > :not([hidden])') == null ? '' : S?.choosing?.yours ? 'game ' + S.choosing.deadline : S?.house?.legal ? 'bank ' + S.house.hand : '';
  const remind = mountRemind({root, key: waiting, signal: bye.signal, late: () => !!clock && clock.p.seat == S.you.seat && (clock.alerted || clock.t.deadline - serverNow() < 11e3), again() {
    snd.turn(); if (!cfg.mute) buzz([12, 60, 12]); if (calm) return;
    const L = turn && !bar.classList.contains('wait') ? [$('.go')] : root.querySelectorAll('.pills button:not([hidden]), .choose .act21:not([hidden]) .a:enabled, .choose .question:not([hidden]) .doit > button');
    for (const e of L) e.animate([{scale: 1}, {scale: 1.035}, {scale: 1}], {duration: 420, iterations: 2, easing: 'ease-in-out'});
  }});
  /** Puts the right buttons on screen for the newest state. Only one set exists at a time. */
  function controls(silent = quiet) {
    const h = S.hand, m = h && !h.done && h.players.find(x => x.seat == S.you.seat && x.person == S.you.id), key = keyOf(S);
    if (turn && (turn.bid ? !wantsBid(S) || turn.hand != h?.hand : key != turn.key)) endTurn();
    const away = S.you.sitting_out, live = m && !m.folded;
    bar.classList.toggle('none', S.you.watching || !!S.house || !!S.ofc || !h && S.table.status == 'waiting' || !!S.flip || flipped() || away && !live || m && choosing(h) && !wantsBid(S));
    if (auto && auto.key != key) { clearTimeout(auto.t); auto = null; }
    if (!key) legalAt = null; else if (legalAt?.key != key) legalAt = {key, t: performance.now()};
    if (key != sent) sent = key ? '' : sent;
    if (wantsBid(S)) { if (!queue && !turn) ask(silent); else if (!turn) mode('wait'); }
    else if (key && key == sent || auto || S.guess) mode('wait');
    else if (key && !queue) {
      if (!turn) {
        if (!bar.classList.contains('before')) seen = null;
        if (S.legal.draw || S.legal.draw_keep || S.legal.pick || S.legal.take) pre = null;
        const now = pre?.t && performance.now() - pre.t < 700, a = planned(S.legal);
        if (a) {
          const d = {hand: h.hand, turn: h.turn, key, legal: S.legal}, wait = now ? 0 : Math.max(0, rnd(800, 3000) - (performance.now() - legalAt.t));
          mode('wait'); auto = {key, t: setTimeout(() => { auto = null; if (keyOf(S) == key) commit(d, a); }, wait)};
        } else ask(silent);
      }
    } else if (m && !m.folded && m.stack && !choosing(h) && h.to_act != null && P[m.seat].ce.length && H == h && m.decides !== false) adv();
    else {
      if (!key) { pre = null; label(B.call, B.call.children[0], 'Check', 10); label(B.raise, B.raise.children[0], 'Raise', 12); B.raise.classList.remove('none'); }
      mode('wait');
    }
    asking(); drawBtns(); lastOne(silent);
    const own = h?.done && !invited() && !letting() && h.players.find(x => x.seat == S.you.seat && x.person == S.you.id);
    // After a fold there is little to tell and little time, so these two do not wait for it.
    const buys = !$('.buy').hidden, free = !queue || buys /* what stands beside Rebuy comes with it, or it would move under a finger */ || own && !h.wins.some(w => w.hand), hid = $('.show').hidden;
    $('.show').hidden = !(own && free && !own.shown && !(!S.you.bounty_card /* that is still to be shown, whatever they showed during the hand */ && S.shown[S.you.seat]?.length >= own.cards.length) && own.cards.length && own.cards.every(c => 'visible' in c) && S.you.can.includes('show'));
    if (hid && !$('.show').hidden) showsAt = performance.now(); if (!$('.show').hidden) showWords();
    $('.rabbit').hidden = !(own && free && !S.rabbit && huntable(h, full(h.game)) && S.you.can.includes('rabbit'));
    // Out of the hand, or away: one button to go, one to come back.
    const past = buys || h || S.house?.phase == 'done' && !house.busy() || S.ofc?.phase == 'done' && !ofc.busy();
    // After a flip, from when it is said who won it until the next hand: the same once more. Both buttons come together, so none moves under a finger.
    const again = h?.kind == 'flip' && h.done && (toldFlip == h.hand || !queue) && !S.house && !S.ofc && $('.buy').hidden && S.people.find(x => x.id == S.you.id)?.stack && lastFlip(S);
    $('.again').hidden = !again; if (again) $('.again span').textContent = `Flip ${fmt(again.amount)} again`;
    $('.sit').hidden = live || inRound(S) || invited() || letting() || mineToTake() || !S.you.can.includes(away ? 'sit_in' : 'sit_out') || !away && (!past || !(m || !queue || buys || again || own?.folded /* it stays there while the end is told */) || !S.people.find(x => x.id == S.you.id)?.stack && $('.buy').hidden);
    const seat = S.people.find(x => x.id == S.you.id), out = !!S.you.watching && !letting(); // chips gone and nothing on the way: one press to give up the seat and stay
    $('.only').hidden = !(seat && !seat.stack && !live && !inRound(S) && !queue && !house.busy() && !ofc.busy() && !invited() && !letting() && $('.buy').hidden && !S.rebuys?.some(r => r.person == S.you.id) && canWatch(S));
    $('.seatme').hidden = $('.unwatch').hidden = !out; if (out) seatWords();
    $('.sit span').textContent = away ? "I'm back" : 'Sit out';
    // While you play a hand: only the next one is meant, so it stays within reach and can be taken back.
    const next = $('.later button'); next.hidden = !(live || inRound(S)) || flipped() || !S.you.can.includes(away ? 'sit_in' : 'sit_out'); next.setAttribute('aria-pressed', String(!!away));
    // Chips you asked for: a quiet line beside your seat, for as long as they are on their way.
    const due = S.rebuys?.find(r => r.person == S.you.id), line = $('.later .mine'), words = due ? due.approved ? `+${fmt(due.amount)} next` : `Asked ${fmt(due.amount).length > 7 ? '' : 'for '}${fmt(due.amount)}` : '';
    if (line.hidden == !!due) { line.hidden = !due; if (g && btnSeat != null) put(btn, ...buttonAt(P[btnSeat].i)); } if (due && line.firstChild.textContent != words) { line.firstChild.textContent = words; } if (!due) line.firstChild.textContent = '';
    // What came from your bankroll in the hand or round that just ended: there until you press it or the next one begins.
    const no = S.you.no_chips, sum = queue || house.busy() || ofc.busy() ? 0 : fromBankroll(S, S.you.id), id = sum ? `${(S.house || S.ofc || S.hand)?.hand} ${sum}` : 'no ' + JSON.stringify(no), bill = $('.later .owed'), told = id == owedSeen ? '' : no && !sum ? `${no.by || 'The host'} said no to ${fmt(no.amount)} more.` : sum ? `${fmt(sum)} came from your bankroll. Bought in: ${fmt(S.ledger?.find(r => r.person == S.you.id)?.bought_in ?? 0)}.` : '';
    bill.classList.toggle('no', !sum); bill.hidden = !told; bill.key = id; if (bill.firstChild.textContent != told) bill.firstChild.textContent = told;
    // Without any on the way, the button for them is in the same place. Not while Rebuy is there, below or in a notice.
    $('.later .add').hidden = !!due || !$('.buy').hidden || !mayAdd(S) || !(live || inRound(S) || seat?.stack);
    for (const p of P) p.el.classList.toggle('adds', p == me() && !$('.later .add').hidden); // a press on your own chips does it too
    line.disabled = !S.you.can.includes('rebuy_cancel'); line.lastChild.hidden = line.disabled;
  }
  const tell = (type, fields) => Promise.resolve(send(type, fields)).then(() => true).catch(e => { if (!['too_late', 'stale', 'no_flip'].includes(e.message) && !bye.signal.aborted) note('That did not go through. Try again', 2200); });
  let showsAt = 0; // a press meant for what was there before must not show cards
  $('.show').onclick = () => {
    if (performance.now() - showsAt < 400) return; const L = codes(S.hand.players.find(x => x.seat == S.you.seat).cards), some = chosen(), owed = S.you.bounty_card;
    $('.show').hidden = true; me().ce.forEach(c => c.sel = false); refan(me());
    tell('show', {cards: S.you.bounty_card ? [L.indexOf(S.hand.bounty_card)] : some.length ? some : [...L.keys()]}).then(ok => { if (!ok || owed) return; const t = `Everybody sees ${some.length == 1 ? 'that card' : some.length ? `those ${some.length} cards` : 'your cards'}`; note(t, 2000); live(t); });
  };
  $('.rabbit').onclick = () => { $('.rabbit').hidden = true; tell('rabbit', {hand: S.hand.hand}); };
  let owedSeen = ''; $('.later .owed').onclick = () => { owedSeen = $('.later .owed').key; $('.later .owed').hidden = true; };
  $('.later .mine').onclick = () => doing(send('rebuy_cancel'), $('.later .mine'));
  $('.later .add').onclick = () => askAdd(send, () => S);
  $('.again').onclick = () => { const l = lastFlip(S); $('.again').hidden = true; if (l) flipAgain(tell, l); };
  $('.only').onclick = () => doing(send('watch'), $('.only')); $('.seatme').onclick = () => kept() ? sitDown('sit') : S.you.wait ? askLine(send, S.you.wait) : (mayBack() ? takeSeat : askSeat)(send, () => S); $('.unwatch').onclick = () => kept() ? sitDown('pass') : askLeave(send, S);
  /* the wait list: a seat is kept for you, and the two buttons of who watches are the answer */
  const mayBack = () => S.you.can.includes('take_seat'), kept = () => S?.you.wait?.until; let keptAt = 0, keptT = 0;
  function sitDown(what) { if (performance.now() - keptAt < 400) return; /* a press meant for what was there before */ doing(send('wait', {do: what}).then(() => what == 'pass' && note('You keep your place in line', 2200)), $(what == 'sit' ? '.seatme' : '.unwatch')); }
  function seatWords() {
    const a = $('.seatme'), b = $('.unwatch'), until = kept(), hosts = S.table.host == S.you.id, ready = a.classList.contains('ready');
    const say = (el, t) => { if (el.textContent != t) el.textContent = t; };
    if (!!until != ready) { a.classList.toggle('ready', !!until); keptAt = performance.now(); clearInterval(keptT); if (until) { live('Your seat is ready'); keptT = setInterval(() => { if (bye.signal.aborted || !kept()) return clearInterval(keptT); seatWords(); }, 250); } }
    a.disabled = !!S.you.asked && !until && !mayBack();
    say(a.children[0], until ? `Your seat is ready, ${Math.max(0, Math.ceil((until - serverNow()) / 1000))} s` : '');
    say(a.children[1], until ? 'Sit down' : S.you.wait ? `${nth(S.you.wait.place)} in line` : S.full && (mayBack() || !S.you.asked) ? 'Join the wait list' : mayBack() ? 'Take your seat again' : S.you.asked ? 'Asked for a seat' : hosts ? 'Take a seat' : 'Ask for a seat');
    say(b.children[0], until ? 'Pass' : hosts ? 'Leave' : 'Stop watching'); a.children[2].hidden = b.children[1].hidden = !until;
    if (until) a.setAttribute('aria-label', 'Your seat is ready. Sit down'); else a.removeAttribute('aria-label');
  }
  $('.sit').onclick = $('.later button').onclick = () => tell(S.you.sitting_out ? 'sit_in' : 'sit_out', {});

  /* ---------- states ---------- */
  const inRound = s => { const h = s.house || s.ofc; return !!h && h.phase != 'done' && h.players.some(x => x.person == s.you.id); };
  const landed = (s, id) => { const x = s.fantasyland?.find(x => x.person == id); return x ? `Fantasyland ${x.cards}` : ''; }; // in their next hand of open-face, whatever is played before it
  const outWords = s => s.people.find(x => x.id == s.you.id)?.away ? 'You ran out of time' : s.you.put_out ? `${s.you.put_out} sat you out from the next hand` : 'You sit out from the next hand';
  let quiet = false; // drawing the very first state: no turn note for it
  const proposer = s => !s.flip_by?.vote ? 'F' : s.flip_by.person == s.you.id ? 'You propose a f' : `${byWhom(s)} proposes a f`;
  /** A flip for a stack or in a game that was picked, started in a hand: who, then the game, whose stack and what they have now. One after the other, as there is no room for both over the bets. */
  function later(s, hand) {
    const first = `${proposer(s)}lip after this ${hand ? 'hand' : 'round'}`, own = s.flip_by.person == s.you.id; if (!own) note(first, 2000); // who starts it has just read that: askFlip
    setTimeout(() => { if (bye.signal.aborted || !S?.flip_next || !own && msg.firstChild.textContent != first) return; const has = S.people.find(x => x.id == S.flip_by.of)?.stack; const whose = stackOf(S), game = flipOf(S), t = `${whose ? 'For' : 'Flip for'}\u00a0${whose ? whose + (game ? '' : `, ${has ? 'now\u00a0' + fmt(has) : 'all\u00a0in'}`) : fmt(S.flip_next)}${game && `, ${game}`}`; /* two lines at most, or it lies on the bets: with a game the number is left to the seat */ note(t, 2600); }, own ? 0 : 1900);
  }
  const flipOff = s => { const why = s.log.findLast(l => /^No flip: |^The flip is off$| took the flip back$/.test(l.text))?.text || 'The flip is off'; return [why, why.length > 20 ? 3200 : 2000]; }; // in the words of the log
  function update(state, {fresh = false} = {}) {
    const was = S, a = was?.hand, b = state.hand, same = a && b && a.hand == b.hand;
    fresh ||= !was || was.you.seat != state.you.seat;
    if (!fresh) {
      const me = b && !b.done && b.players.find(x => x.person == state.you.id && !x.folded), away = state.you.sitting_out;
      if (inRound(state) && away != was.you.sitting_out) note(away ? outWords(state) : 'You stay in', 2000);
      else if (state.flip_next && state.flip_next != was.flip_next && midway(state)) state.flip_by?.person == state.you.id && !flipOf(state) ? 0 : stackOf(state) || flipOf(state) ? later(state, b) : note(`${proposer(state)}lip for ${fmt(state.flip_next)} after this ${b ? 'hand' : 'round'}`, state.flip_by?.vote ? 3000 : 2200);
      else if ((was.flip || was.flip_next) && !state.flip && !state.flip_next && (!b || same)) note(...flipOff(state));
      else if (away != was.you.sitting_out && (me || !away)) note(me ? away ? outWords(state) : 'You stay in' : 'You are in from the next hand', 2000);
    }
    const told = x => same && was.sweats.some(y => y.from == x.from && y.to == x.to), news = fresh || document.hidden ? null : state.sweats.findLast(x => !told(x)), name = id => state.people.find(x => x.id == id)?.name;
    if (news) {
      const mine = news.to == state.you.id, t = mine ? `Only you see ${name(news.from)}'s cards` : `${name(news.to)} can see ${news.from == state.you.id ? 'your' : name(news.from) + '\'s'} cards`;
      note(t, mine ? 3200 : 2200); msg.hint = 'news'; words(); live(t); if (mine) snd.flip(pan(P[state.people.find(x => x.id == news.from).seat]));
    }
    const bets = same && !fresh && !document.hidden && !auctioning(b) ? (state.red_black_picks || []).filter(x => x.person != state.you.id && !was.red_black_picks?.some(y => y.person == x.person)) : [];
    if (bets.length) tellPicks(bets);
    if (was?.see && !state.see && same && b.turn == a.turn && !fresh) {
      const {by, to} = was.see, L = (state.shown[state.people.find(x => x.id == to)?.seat] || []), n = L.length - (was.shown[state.people.find(x => x.id == to)?.seat]?.length || 0);
      if (n > 0) note(to == state.you.id ? 'Everybody sees it now' : `${name(to)} shows ${was.see.card != null ? 'a card' : 'all cards'}`, 2200); else if (by == state.you.id) note(`${name(to)} shows nothing`, 2200);
      words(); // the card is up, your bet right below
    }
    if (was?.run_twice && !state.run_twice) for (const p of P) if (p.word == 'Twice') { p.word = ''; rest(p); } // decided
    for (const x of state.people) if (x.connected && !x.away && P[x.seat].tag.textContent == 'Away') P[x.seat].tag.textContent = ''; // at once, not after what is being played
    if (!same) pre = null, ready = false, ahead = null; bigBlind = state.table.stakes.big_blind || 2 * state.table.stakes.small_bet;
    state = ofc.take(house.take(state, fresh || document.hidden), fresh || document.hidden);
    if (state.house) { // no hand, so nothing of this file's own to play
      const still = fresh || document.hidden; flush(); if (a || fresh) clearHand(still); quiet = !was; S = state; H = null;
      draw(still); house.play(still); if (!house.busy()) S.flip ? draw(still) : controls(); // what is asked after it
      quiet = false; return;
    }
    if (state.ofc) { // its own page over this one, which is still there for the clock and for what is asked after it
      const still = fresh || document.hidden; flush(); if (a || was?.house || fresh) clearHand(still); quiet = !was; S = state; H = null;
      draw(still); ofc.play(still, state.ofc.phase == 'done' && !!state.flip && !ofc.busy()); if (!ofc.busy()) controls();
      quiet = false; return;
    }
    if (!fresh && !document.hidden) {
      if (same && b.log.length == a.log.length && b.turn == a.turn && b.done == a.done) { // chat, people, a shown hand
        S = state; if (queue) return controls();
        if (state.rabbit && !was.rabbit && b?.done) { run([...hunt(), last()]); return controls(); }
        if (state.pays?.length > (was.pays?.length || 0)) { run([...side.won(was, state), ...side.pays(state.pays.slice(was.pays?.length || 0), was.pays), last()]); return controls(); }
        for (const s in state.shown) if (+s != state.you.seat && was.shown[s]?.length != state.shown[s].length) { snd.flip(pan(P[s])); const x = !b.done && state.shown[s].find(x => !was.shown[s]?.some(y => y.place == x.place)); if (x) live(`${nameOf(+s)} shows ${cardText(x.card)}`); }
        return draw();
      }
      const acts = same && b.log.length > a.log.length && b.turn - a.turn - b.log.slice(a.log.length).filter(e => e.type == 'pass').length < 3; // more than that was missed, not seen
      const deals = !same && b && (b.kind == 'flip' || !b.done && b.turn < 2 && b.log.filter(e => e.type == 'street').length == (b.bomb && !b.auction ? 2 : 1)); // a bomb pot starts with the flop out
      if (acts || deals) {
        flush(); S = state; H = b; peeled = acts && was.peel; if (!S.run_twice) { msgBase = ''; if (!msg.t) baseNote(); }
        const t = timed(); if (clock && clock.key != (t && timerKey(t))) stopClock(); if (waits.length && !S.passing) lights();
        const todo = acts ? steps(b, b.log.slice(a.log.length)) : newHand(b, b.log);
        if (b.done && (b.kind != 'flip' || state.pays?.length)) todo.push(...side.won(was, state));
        if (b.done && state.pays?.length) todo.push([() => {}, state.squid?.got ? 600 : ['bounty', 'card', 'streak', 'colour'].includes(state.pays[0].kind) ? 300 : 1500], ...side.pays(state.pays)); // side.won takes 1.3 s with a squid. Who paid for a round needs a moment, the others follow the pot at once
        // The result must be readable before the next deal: REST in poker/table.py leaves this much and a little more.
        const need = todo.reduce((sum, [, gap = 0]) => sum + gap, 0), k = b.done && S.next_hand_at ? Math.max(.15, Math.min(1, (S.next_hand_at - serverNow() - 1200) / need)) : 1;
        run([...todo, last()], k); const news = side.news(was, state); if (news) note(news, 3600);
        if (queue) controls();
        return;
      }
    }
    clearTimeout(timer); queue = null; S = state; H = b;
    if (!same || was?.you.seat != state.you.seat) clearHand(true);
    quiet = !was; draw(true); quiet = false;
    if (b?.done && b.roll && S.next_hand_at) note(rollWord(b.roll), 2600); // the page came back during or after the roll
  }
  function stopClock() { if (!clock) return; clearInterval(tickT); clock.p.el.classList.remove('act', 'bank', 'late'); clock.anim?.cancel(); if (clock.said) rest(clock.p); clock = null; }

  let lit = null;
  function highlight(seat = null, deadline = 0) {
    const key = seat + ' ' + deadline; if (lit?.key == key) return;
    if (lit) { lit.p.el.classList.remove('act'); lit.anim.cancel(); lit = null; }
    if (seat == null) return;
    const p = P[seat]; p.el.classList.add('act');
    lit = {key, p, anim: p.ring.animate([{'--t': 1}, {'--t': 0}], {duration: Math.max(1, deadline - serverNow()), fill: 'forwards'})};
  }

  const ro = new ResizeObserver(() => layout());
  on(document, 'visibilitychange', () => { if (document.hidden && queue) { flush(); draw(true); } if (document.hidden) { house.finish(); ofc.finish(); } });
  knob();
  layout(); ro.observe(stage); btn.hidden = true;
  auction = mountAuction({geo: () => g, state: () => S, hand: () => H, now: serverNow, busy: () => !!queue, rushing: () => rush, fmt, live, buzz, mkCard, face, turnUp, upNow, size, place, mv, dealTo, drop, pan,
    under() { msgBase = under(); if (!msg.t) baseNote(); },
    buttons: () => drawBtns(),
    take(lot) { if (turn?.legal.take) played({action: 'take', cards: [lot]}); },
    away: c => retire(c, fade(c, 260)),
    bid(seat, n, word) { const p = P[seat]; p.stack -= n; money(p); p.i ? bidTag(p, word) : speak(p, word, true); if (n && !rush) slide(mkChips(n, ...g.seats[p.i]), g.px, potEl.at[1], 520); setPot([pot + n]); },
    give(p, card) { p.ce.push(card); const n = p.ce.length; p.ce.forEach((c, i) => { c.classList.toggle('fan', n > 2); c.classList.toggle('mine', !p.i); if (c.code) face(c, c.code); c.style.zIndex = p.i ? 25 : 30 + i; const w = p.i ? g.sw : g.hw; rush ? size(c, w) : widen(c, w); mv(c, ...spotOf(p, i).slice(0, 2), {r: spotOf(p, i)[2], s: spotOf(p, i)[3], ms: 460}); }); },
    turnOver() { words() /* a flop may follow at once */; for (const p of P) if (!p.i) { p.word = ''; rest(p); } else { drew(p); p.el.classList.remove('beside', 'far'); p.ce.forEach(c => { if (c.code) blank(c); c.style.zIndex = ''; c.open = c.pub = false; }); if (p.ce.length) p.ce.forEach((c, i) => { const [x, y, r, s] = spot(p, i, p.ce.length); mv(c, x, y, {r, s, ms: 420}); }); } }});
  house = mountRound({root, stage, P, geo: () => g, choose: $('.choose'), send, now: serverNow, idle() { draw(); idle(); }, fmt, live, buzz, note, mkCard, face, turnUp, upNow, put, mv, dealTo, mkChips, lean, slide, outside, pan, peel: {...peel, see: p => { $('.bends').hidden = true; peel.see(p); }},
    under() { msgBase = under(); if (!msg.t) baseNote(); }, redraw(s) { S = s; draw(); }});
  ofc = mountOfc({root, send, under: 48, now: serverNow, fmt, live, buzz, redraw(s) { S = s; draw(); }, idle() { draw(); if (S.flip) ofc.play(false, true); idle(); }, sitOut: () => $('.sit').onclick()});
  return {
    // For choose.js: a place over the action buttons, which are away while anything is in it, and the seat that decides with its time running.
    choose: $('.choose'), highlight,
    /** Who is all in, as this page shows it now, while a card is still to come. Not in a flip: there everybody is. */
    allIn() {
      if (!H || H.kind == 'flip' || S.house) return [];
      const open = i => bEl.filter(c => (!c.run || c.run == i + 1) && c.classList.contains('up')).length; // after a fold nothing more is due
      return (H.boards || [H.board]).some((b, i) => open(i) < (H.done ? b.length : full(H.game))) || toThrow(H, thrown) ? H.players.filter(p => !p.folded && !P[p.seat].stack).map(p => p.person) : [];
    },
    bent: m => { if ((S?.hand || S?.house)?.hand == m.hand) peel.bent(m.at); }, update, mute, intro: t => { if (t == intro) return; intro = t; if (S && g) hint(); }, holds: call.holds, see: toSee, sell: () => sellCard(), colours: toColour, unsee: () => seeBox.close() || sellBox.close() || colourBox.close(), busy: () => !!queue || house.busy() || ofc.busy(), key: e => ofc.key(e) || house.key(e), hurry, note,
    destroy() { bye.abort(); shown?.disconnect(); call.end(); house.destroy(); ofc.destroy(); side.destroy(); stopLooking(); ro.disconnect(); clearTimeout(timer); clearInterval(tickT); clearInterval(askT); clearTimeout(auto?.t); clearTimeout(msg.t); P.forEach(p => clearTimeout(p.tm)); queue = null; endTurn(); root.replaceChildren(); root.classList.remove('ptable'); },
  };
}
