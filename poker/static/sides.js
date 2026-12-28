// What the page shows of the side games: stand-up, squid, the 7-2 bounty, the bounty card and the hot streak. Marks at the seats, the squid beside the pot, and who pays whom.
// table.js mounts it once and gives it its own hands: places, chips, motion. States come in through `state()`.
import {payLine} from './money.js';

const PER = 500; // for everybody who is paid for squids: PAY_SQUIDS in poker/table.py
const NEXT = 2600; // one payment after the other: PAY there
const BODY = 'M12 1C8.500 4.500 7 9.500 7 14.500v5.200a5 3.800 0 0 0 10 0v-5.200C17 9.500 15.500 4.500 12 1z', FINS = 'M9.500 3.800C6.200 5.600 3.900 8.400 3.200 11.800c2 .5 4-.1 5.300-1.500zM14.500 3.800c3.300 1.800 5.600 4.600 6.300 8-2 .5-4-.1-5.300-1.500z';
const ARMS = 'M8.200 21.500c0 3.200-.9 4.800-3.200 6M10.800 22.800c0 2.600-.3 4.300-1.300 6M13.200 22.800c0 2.600.3 4.300 1.300 6M15.800 21.500c0 3.200.9 4.800 3.200 6';
const SQUID = `<svg class="squid" viewBox="2 0 20 30" aria-hidden="true"><path d="${FINS}" opacity=".7"/><path d="${BODY}"/><path d="${ARMS}" fill="none" stroke="currentColor" stroke-width="1.900" stroke-linecap="round"/><g class="eyes"><circle cx="9.800" cy="19" r="1.250"/><circle cx="14.200" cy="19" r="1.250"/></g></svg>`;
const STANDS = '<svg viewBox="0 0 10 14" aria-hidden="true"><circle cx="5" cy="2.600" r="2.100"/><path d="M2.200 6h5.600v4H6.700v4H3.300v-4H2.200z"/></svg>';
const PILE = '<svg class="pile2" viewBox="0 0 14 12" aria-hidden="true"><rect y="8.500" width="14" height="3.200" rx="1.600" opacity=".6"/><rect x=".6" y="4.500" width="14" height="3.200" rx="1.600" opacity=".85"/><rect y=".5" width="14" height="3.200" rx="1.600"/></svg>';
const FRONT = ['bounty', 'card', 'streak']; // paid from the stack, not from what was set aside
const NAME = {squid: 'Squid', stand: 'Stand-up'};
const squids = n => n == 1 ? '1 squid' : n + ' squids';

export function mountSides({stage, seats: P, potEl, calm, fmt, put, mv, slide, mkChips, money, at, zoom, state, hand, rushing, say, more, note}) {
  const stakeEl = document.createElement('div'); stakeEl.className = 'stake at off'; stage.append(stakeEl);
  const moving = () => !calm && !document.hidden && !rushing();
  const plus = n => (n > 0 ? '+' : n < 0 ? '\u2212' : '') + fmt(Math.abs(n));

  /** What the mark at a seat says. x: {kind, won, aside, owe, last, lit} */
  function mark(p, x) {
    const run = p.run > 1 ? p.run : 0, key = (run ? run + ' ' : '') + (!x ? '' : [x.kind, x.won, x.aside, x.won ? '' : fmt(x.owe || 0), !!x.last, !!x.lit].join()); p.sd.x = x; if (p.sd.key === key) return; p.sd.key = key;
    write(p, x); if (!run) return;
    // Beside another mark there is less room for it.
    const e = document.createElement('span'); e.className = 'run'; e.textContent = p.sd.innerHTML ? `${run} wins` : `${run} in a row`; e.onpointerenter = () => { e.title = runs(); }; e.onclick = () => note(runs(), 3600); p.sd.append(e);
  }
  function write(p, x) {
    const none = !x || x.won && x.kind == 'stand'; p.sd.classList.toggle('last', !none && !!x.last); p.sd.classList.toggle('lit', !none && !!x.lit);
    if (none) { p.sd.innerHTML = p.sd.title = ''; return; }
    if (x.won) { p.sd.innerHTML = SQUID + x.won; p.sd.title = squids(x.won); return; }
    p.sd.innerHTML = (x.aside ? PILE : '') + (x.kind == 'stand' ? STANDS : '') + (x.owe ? '\u2212' + fmt(x.owe) : '');
    p.sd.title = `${x.kind == 'stand' ? 'Still standing' : 'No squid yet'}. Would pay ${fmt(x.owe || 0)} now${x.aside ? `, ${fmt(x.aside)} set aside` : ''}`;
  }
  /** How many hands somebody has won in a row, and what the next one pays. */
  const runs = () => { const S = state(), r = S.streak; return r ? `${r.person == S.you.id ? 'You' : S.people.find(x => x.id == r.person)?.name} won ${r.won} in a row. One more pays ${fmt(r.next)} from each` : ''; };
  const running = (S, p) => { const r = S.streak; return r && S.people.find(x => x.id == r.person)?.seat == p.seat ? r.won : 0; };
  function read(r, id) {
    const x = r.people.find(q => q.person == id); if (!x) return null;
    const owe = r.amount * r.people.reduce((n, q) => n + (q == x ? 0 : r.kind == 'squid' ? q.won : 1), 0);
    return {kind: r.kind, won: x.won, aside: x.aside, owe, last: !x.won && r.people.filter(q => !q.won).length == 2 && r.people.length > 2};
  }
  const over = () => !state().round && hand()?.done && state().pays?.findLast(x => !FRONT.includes(x.kind) && !x.left);
  function seat(p, who) {
    const S = state(); p.run = who ? running(S, p) : 0; if (!who) return mark(p);
    if (S.round) return mark(p, read(S.round, who.id));
    const end = over(), m = end && end.kind == 'squid' && end.moves.find(m => m.to == p.seat); // until the next hand: what was paid for
    mark(p, m ? {kind: 'squid', won: m.squids, lit: true} : null);
  }

  let gone = ''; // the hand whose squid has been given
  /** The squid the hand is for, left of the pot. It waits there until it is given, and a hand that gave none leaves it for the next. still: nothing is being played. */
  function stake(still) {
    const S = state(), h = hand(), r = S?.round, q = h?.done && S.squid; if (still && h?.done) gone = h.hand;
    const count = !h || h.kind == 'flip' ? 0 : !h.done ? r?.kind == 'squid' && r.stake : !q ? 0 : gone != h.hand ? q.stake : ['tie', 'outside'].includes(q.why) && r ? r.stake : 0;
    stakeEl.classList.toggle('off', !count); if (!count) return;
    const n = count > 1 ? count : ''; if (stakeEl.key !== n) { stakeEl.key = n; stakeEl.innerHTML = SQUID + n; stakeEl.title = `This hand is for ${squids(count)}`; }
    if (h.done && !still && stakeEl.at) return; // it waits where it lay
    const g = at(), w = stakeEl.offsetWidth; let [x, y] = potEl.at || [g.px, g.pot];
    if (!potEl.classList.contains('off') && potEl.textContent) {
      const d = document.createRange(); d.selectNodeContents(potEl); const a = d.getBoundingClientRect(), b = stage.getBoundingClientRect(), z = zoom();
      if (g.tight) y = (a.top - b.top) / z - 15; else { x = (a.left - b.left) / z - w / 2 - 9; y = ((a.top + a.bottom) / 2 - b.top) / z; }
    }
    put(stakeEl, x - w / 2, y);
  }
  let later = 0;
  /** The number of the pot runs up to its value, and gets wider. */
  function follow() { stake(); clearTimeout(later); later = setTimeout(() => stake(), 460); }

  const place = p => { const {offsetLeft: x, offsetTop: y, offsetWidth: w, offsetHeight: h} = p.sd, [sx, sy] = at().seats[p.i]; return p.sd.innerHTML ? [sx - p.el.offsetWidth / 2 + x + w / 2, sy - p.el.offsetHeight / 2 + y + h / 2] : [sx, sy + p.el.offsetHeight / 2]; };
  const pop = el => { if (moving()) el.animate([{scale: 1}, {scale: 1.25}, {scale: 1}], {duration: 320, easing: 'ease-out'}); };
  function free(p, n) { if (moving()) slide(mkChips(n, ...place(p)), ...at().seats[p.i], 480); p.stack += n; money(p); }

  /** Nobody won more than half of the main pot: what that means for the game, in a line below the result. */
  function undecided() {
    const S = state(), h = hand(), kind = h?.done && h.kind != 'flip' && S.round?.kind;
    return kind == 'squid' && S.squid?.why == 'tie' ? 'No majority, the squid stays' : kind == 'stand' && S.winner && S.winner.seat == null ? 'No majority, nobody sits down' : '';
  }
  /** After the hand has been shown: who got the squid or sat down, and their chips back. It takes no time from an ordinary hand. */
  function won(was, now) {
    const run = [() => { for (const p of P) { const n = running(now, p), more = n > 1 && n > p.run; p.run = n; mark(p, p.sd.x); if (more) pop(p.sd); } }];
    return now.streak || was.streak ? [run, ...given(was, now)] : given(was, now);
  }
  function given(was, now) {
    const r = was.round, q = now.squid; if (!r) return [];
    const payers = new Set((now.pays || []).map(x => x.person)), left = new Map((now.round?.people || []).map(x => [x.person, x.aside]));
    const back = r.people.filter(x => x.aside && !left.get(x.person) && !payers.has(x.person)).map(x => [now.people.find(w => w.id == x.person)?.seat, x.aside]).filter(([s]) => s != null);
    const p = q?.got ? P[q.seat] : null;
    if (!p && !back.length) return [[() => { gone = now.hand.hand; stake(); more(undecided()); }]];
    return [[() => {
      gone = now.hand.hand; if (!p) return stake();
      if (moving() && !stakeEl.classList.contains('off')) {
        const e = stakeEl.cloneNode(true); stage.append(e); put(e, ...stakeEl.at); const [x, y] = place(p);
        mv(e, x - stakeEl.offsetWidth / 2, y, {ms: 640, s: .7}).then(() => e.remove());
      }
      stakeEl.classList.add('off');
    }, p ? 440 : 0], [() => {
      if (now.round) for (const o of P) { const who = now.people.find(x => x.seat == o.seat); if (o != p) mark(o, who && read(now.round, who.id)); }
      for (const [s, n] of back) free(P[s], n);
      if (p) { mark(p, {kind: 'squid', won: q.held}); pop(p.sd); }
      if (!now.round) for (const x of now.pays || []) if (!x.left && !FRONT.includes(x.kind) && x.seat != null) mark(P[x.seat], {kind: x.kind, won: 0, aside: r.people.find(o => o.person == x.person)?.aside, owe: x.moves.reduce((n, m) => n + m.amount, 0), last: true});
      stake();
    }]];
  }

  /** What each seat won or lost by the payments so far. */
  const sums = L => { const m = new Map(); for (const x of L) for (const {from, to, amount} of x.moves) { if (from != null) m.set(from, (m.get(from) || 0) - amount); m.set(to, (m.get(to) || 0) + amount); } return m; };
  const sum = p => { const n = hand()?.done && sums(state().pays || []).get(p.seat); return n ? plus(n) : ''; };

  /** The payments, one after the other. done: those told before, whose sums stand at the seats already. */
  function pays(L, done = []) {
    const told = sums(done), Q = [];
    const show = s => { const p = P[s]; p.word = plus(told.get(s)); say(p); };
    const pay = (x, {from, to, amount}) => {
      if (!amount) return; const g = at(), b = P[to], a = from == null ? null : P[from];
      const start = !a ? [g.px, g.pot] : FRONT.includes(x.kind) ? g.seats[a.i] : place(a); // set aside, so it comes from there and not from the stack
      if (moving()) slide(mkChips(amount, ...start), ...g.seats[b.i], 560);
      b.stack += amount; money(b); told.set(to, (told.get(to) || 0) + amount); show(to);
      if (a) { told.set(from, (told.get(from) || 0) - amount); show(from); if (FRONT.includes(x.kind)) { a.stack = Math.max(0, a.stack - amount); money(a); } }
    };
    L.forEach((x, i) => {
      const end = i < L.length - 1 ? NEXT : 600, line = () => say(null, payLine(x, state().you.id));
      if (x.kind != 'squid' || x.left) return Q.push([() => { line(); x.moves.forEach(m => pay(x, m)); }, end]);
      Q.push([line, 200]);
      x.moves.forEach((m, k) => Q.push([() => { // their squids light up and are counted, and that is what they get
        const p = P[m.to], count = n => { mark(p, {kind: 'squid', won: n, lit: true}); };
        if (moving() && m.squids > 1) for (let n = 1; n <= m.squids; n++) setTimeout(() => { if (p.sd.classList.contains('lit') || n == 1) count(n); }, (n - 1) * Math.min(90, 360 / m.squids)); else count(m.squids);
        if (m.squids == 1) pop(p.sd); pay(x, m);
      }, k < x.moves.length - 1 ? PER : end]));
    });
    return Q;
  }

  /** Said once when a round starts, or cannot. */
  function news(was, now) {
    const r = now.round, s = now.short, name = NAME[now.table.side];
    if (!r) return s && !s.people.length && s.need != was.short?.need ? `No ${name.toLowerCase()} round: too few can cover it` : '';
    if (was.round || !r.people.some(x => x.aside)) return '';
    if (s?.people.includes(now.you.id)) return `You can't cover ${fmt(s.need)}: not in this ${name.toLowerCase()} round`;
    const out = (s?.people || []).map(id => now.people.find(x => x.id == id)?.name).filter(Boolean);
    return `${NAME[r.kind]}: ${fmt(r.people[0].aside)} set aside each` + (out.length == 1 ? `, without ${out[0]}` : out.length ? `, without ${out.length} players` : '');
  }
  return {seat, stake, follow, won, pays, sum, news, undecided, destroy: () => clearTimeout(later)};
}
