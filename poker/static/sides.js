// What the page shows of the side games: stand-up, squid, the bounty card, the hot streak and red or black. Marks at the seats, the squid beside the pot, and who pays whom.
// table.js mounts it once and gives it its own hands: places, chips, motion. States come in through `state()`.
import {toast} from './panel.js';
import {payWords} from './money.js';

const PER = 500; // for everybody who is paid for squids: PAY_SQUIDS in poker/table.py
const NEXT = 2600; // one payment after the other: PAY there
const BODY = 'M12 1C8.500 4.500 7 9.500 7 14.500v5.200a5 3.800 0 0 0 10 0v-5.200C17 9.500 15.500 4.500 12 1z', FINS = 'M9.500 3.800C6.200 5.600 3.900 8.400 3.200 11.800c2 .5 4-.1 5.300-1.500zM14.500 3.800c3.300 1.800 5.600 4.600 6.300 8-2 .5-4-.1-5.300-1.500z';
const ARMS = 'M8.200 21.500c0 3.200-.9 4.800-3.200 6M10.800 22.800c0 2.600-.3 4.300-1.300 6M13.200 22.800c0 2.600.3 4.300 1.300 6M15.800 21.500c0 3.200.9 4.800 3.200 6';
const SQUID = `<svg class="squid" viewBox="2 0 20 30" aria-hidden="true"><path d="${FINS}" opacity=".7"/><path d="${BODY}"/><path d="${ARMS}" fill="none" stroke="currentColor" stroke-width="1.900" stroke-linecap="round"/><g class="eyes"><circle cx="9.800" cy="19" r="1.250"/><circle cx="14.200" cy="19" r="1.250"/></g></svg>`;
const STANDS = '<svg viewBox="0 0 10 14" aria-hidden="true"><circle cx="5" cy="2.600" r="2.100"/><path d="M2.200 6h5.600v4H6.700v4H3.300v-4H2.200z"/></svg>';
const PILE = '<svg class="pile2" viewBox="0 0 14 12" aria-hidden="true"><rect y="8.500" width="14" height="3.200" rx="1.600" opacity=".6"/><rect x=".6" y="4.500" width="14" height="3.200" rx="1.600" opacity=".85"/><rect y=".5" width="14" height="3.200" rx="1.600"/></svg>';
const FLAME = '<svg class="flame" viewBox="0 0 16 20" aria-hidden="true"><path d="M8.600.6c.5 3.200-1.300 4.700-2.900 6.500C5.100 6.300 4.900 5.400 5 4.300 2.700 6.300 1 9.200 1 12.400 1 16.600 4.100 19.400 8 19.400s7-2.800 7-7C15 7.500 11.900 3.800 8.600.6z"/><path class="core" d="M8.300 9.300c.2 1.900-2.900 3.100-2.900 5.900 0 1.700 1.100 2.900 2.600 2.900s2.700-1.200 2.700-2.900c0-2.500-1.600-4-2.400-5.900z"/></svg>';
const FRONT = ['bounty', 'card', 'streak', 'see', 'colour']; // everybody pays one, and it ends no round. 'bounty' is the 7-2 of older versions, here and in payLine
const NAME = {squid: 'Squid', stand: 'Stand-up'};
const squids = n => n == 1 ? '1 squid' : n + ' squids';

export function mountSides({stage, seats: P, potEl, calm, fmt, put, mv, slide, mkChips, money, debt, outside, at, zoom, state, hand, rushing, say, speak, more, note}) {
  const stakeEl = document.createElement('div'); stakeEl.className = 'stake at off'; stage.append(stakeEl);
  const moving = () => !calm && !document.hidden && !rushing();
  const plus = n => (n > 0 ? '+' : n < 0 ? '\u2212' : '') + fmt(Math.abs(n));

  /** What the mark at a seat says. x: {kind, won, aside, owe, last, lit}. A streak of two and more has its flame, the number, and what one more costs whoever looks. */
  function mark(p, x) {
    const run = p.run > 1 ? p.run : 0, price = run ? next(p) : '', key = (run ? run + ' ' + price + ' ' : '') + (!x ? '' : [x.kind, x.won, x.aside, x.won ? '' : fmt(x.owe || 0), !!x.last, !!x.lit].join()); p.sd.x = x;
    p.el.classList.toggle('hot', !!run); if (p.sd.key === key) return; p.sd.key = key;
    write(p, x); if (!run) return;
    const e = document.createElement('span'); e.className = 'run'; e.innerHTML = FLAME; const n = document.createElement('b'), t = document.createElement('small'); const w = document.createElement('i'); w.textContent = ' in a row'; n.append(run + ' wins', w); /* not beside another mark: no room */ const [cost, of] = price.split(' you '), you = document.createElement('em'); you.textContent = ' you'; t.append(cost, ...of ? [you, ' ' + of] : []); e.append(n, t);
    e.setAttribute('role', 'img'); e.setAttribute('aria-label', runs()); e.onpointerenter = () => { e.title = runs(); }; e.onclick = () => toast(`${runs()}. To win is to get more than half of the main pot. It ends when somebody else does, or with no part of a pot.`, 7000); p.sd.append(e);
  }
  const nth = n => n + (n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');
  /** What the next win costs you, or brings you. */
  const next = p => { const S = state(), r = S.streak, n = fmt(r?.next || 0), me = S.people.find(x => x.id == S.you.id), one = nth(p.run + 1); return p.seat === me?.seat ? `${one}: +${n} each` : me && !S.you.sitting_out ? `${one} costs you ${n}` : `${one} costs ${n} each`; };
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
    p.el.classList.toggle('slim', p.run > 1 && !at().big && p.i % 2 == 0 && p.i > 0 && !!hand()?.boards); // two boards reach up to there
    if (p.run > 1) { const a = p.el.getBoundingClientRect(), room = (p.i < 3 ? a.left : document.documentElement.clientWidth - a.right) / zoom() - 5; p.el.style.setProperty('--out', Math.max(0, Math.min(p.i % 3 == 1 ? 14 : 22, room)) + 'px'); }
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
    const n = count > 1 ? count : '', left = (h?.done && !still ? stakeEl.left : r?.remain) || 0, key = n + ' ' + left; stakeEl.left = left;
    if (stakeEl.key !== key) { stakeEl.key = key; stakeEl.innerHTML = SQUID + n + (left ? `<small>${left} left</small>` : ''); stakeEl.title = `This hand is for ${squids(count)}` + (left ? `, ${left} of ${r?.total ?? left} left in the round` : ''); }
    if (h.done && !still && stakeEl.at) return; // it waits where it lay
    const g = at(), w = stakeEl.offsetWidth; let [x, y] = potEl.at || [g.px, g.pot];
    if (!potEl.classList.contains('off') && potEl.textContent) {
      const d = document.createRange(); d.selectNodeContents(potEl); const a = d.getBoundingClientRect(), b = stage.getBoundingClientRect(), z = zoom();
      if (g.tight) y = P.some(p => p.i == 2 && p.run > 1) ? (a.bottom - b.top) / z + 16 /* a streak at that seat has the place above */ : (a.top - b.top) / z - 15; else { x = (a.left - b.left) / z - w / 2 - 9; y = ((a.top + a.bottom) / 2 - b.top) / z; }
    }
    put(stakeEl, x - w / 2, y);
  }
  let later = 0;
  /** The number of the pot runs up to its value, and gets wider. */
  function follow() { stake(); clearTimeout(later); later = setTimeout(() => stake(), 460); }

  const place = p => { const {offsetLeft: x, offsetTop: y, offsetWidth: w, offsetHeight: h} = p.sd, [sx, sy] = at().seats[p.i]; return p.sd.innerHTML ? [sx - p.el.offsetWidth / 2 + x + w / 2, sy - p.el.offsetHeight / 2 + y + h / 2] : [sx, sy + p.el.offsetHeight / 2]; };
  const pop = el => { if (moving()) el.animate([{scale: 1}, {scale: 1.25}, {scale: 1}], {duration: 320, easing: 'ease-out'}); };
  function free(p, n) { if (moving()) slide(mkChips(n, ...place(p)), ...at().seats[p.i], 480); p.stack += n; money(p); }

  /** Nobody won more than half of the main pot, or everybody still standing won the same: what that means for the game, in a line below the result. */
  function undecided() {
    const S = state(), h = hand(), kind = h?.done && h.kind != 'flip' && S.round?.kind;
    return kind == 'squid' && S.squid?.why == 'tie' ? 'No majority, the squid stays' : kind == 'stand' && S.winner?.most?.length > 1 && S.winner.most.some(seat => S.round.people.some(x => !x.won && x.person == S.people.find(p => p.seat == seat)?.id)) ? 'A tie, nobody sits down' : '';
  }
  /** After the hand has been shown: who got the squid or sat down, and their chips back. It takes no time from an ordinary hand. */
  function won(was, now) {
    const run = [() => {
      for (const p of P) {
        const n = running(now, p), had = p.run > 1, more = n > 1 && n > p.run; if (had && n < 2) putOut(p);
        p.run = n; mark(p, p.sd.x); if (more) pop(p.sd);
      }
      const t = streakLine(was, now); if (t) { heard = {hand: now.hand?.hand, text: t}; more(t); }
    }];
    return now.streak || was.streak ? [run, ...given(was, now)] : given(was, now);
  }
  const nameIn = (S, id) => id == S.you.id ? 'You' : S.people.find(x => x.id == id)?.name;
  /** Said once: that a streak has begun, who ended one, or that it ended with a pot others shared. */
  function streakLine(was, now) {
    const a = was.streak, b = now.streak, same = a && b && a.person == b.person, who = b && nameIn(now, b.person), me = who == 'You';
    if (a?.won > 1 && b && !same) { const of = a.person == now.you.id ? 'your' : (nameIn(now, a.person) || nameIn(was, a.person)) + '\'s'; return `${who} end${me ? '' : 's'} ${of} streak`; }
    if (a?.won > 1 && !b) return a.person == now.you.id ? 'Your streak is over' : `${nameIn(now, a.person) || nameIn(was, a.person)}'s streak is over`;
    return b?.won == 2 && !(same && a.won > 1) ? begun(now) : '';
  }
  const begun = S => { const who = nameIn(S, S.streak.person); return `${who} ${who == 'You' ? 'have' : 'has'} won 2 in a row. A third win takes ${fmt(S.streak.next)} from everybody`; };
  let heard = null; // what was said about the streak in the hand that is still on the table
  const spoken = () => heard && heard.hand == hand()?.hand ? heard.text
    : hand()?.done && hand().kind != 'flip' && state().streak?.won == 2 && P[state().winner?.seat]?.run == 2 ? begun(state()) : ''; // also on a page that comes later
  /** The flame goes out where it stood. */
  function putOut(p) {
    const f = p.sd.querySelector('.flame'); if (!f || !moving()) return;
    const a = f.getBoundingClientRect(), b = p.el.getBoundingClientRect(), z = zoom(), e = f.cloneNode(true); e.classList.add('ash'); e.style.left = (a.left - b.left) / z + 'px'; e.style.top = (a.top - b.top) / z + 'px'; p.el.append(e);
    const done = () => e.remove(); e.animate([{scale: 1, opacity: 1}, {scale: '1.3 1.5', opacity: 1, offset: .25}, {scale: '.5 .1', opacity: 0}], {duration: 500, easing: 'ease-out'}).finished.then(done, done);
  }
  /** It flares up once when it pays. */
  function flare(p) { const f = p.sd.querySelector('.flame'); if (f && moving()) f.animate([{scale: 1}, {scale: '1.9 2.3', offset: .35}, {scale: 1}], {duration: 500, easing: 'ease-out'}); }
  function given(was, now) {
    const r = was.round, q = now.squid; if (!r) return [];
    const payers = new Set((now.pays || []).map(x => x.person)), left = new Map((now.round?.people || []).map(x => [x.person, x.aside]));
    const back = r.people.filter(x => x.aside && !left.get(x.person) && !payers.has(x.person)).map(x => [now.people.find(w => w.id == x.person)?.seat, x.aside]).filter(([s]) => s != null);
    const p = q?.got ? P[q.seat] : null;
    if (!p && !back.length) return [[() => { gone = now.hand.hand; stake(); more(undecided()); }]];
    return [[() => {
      gone = now.hand.hand; if (!p) return stake();
      if (moving() && !stakeEl.classList.contains('off')) {
        const e = stakeEl.cloneNode(true); e.querySelector('small')?.remove(); stage.append(e); put(e, ...stakeEl.at); const [x, y] = place(p);
        const from = [...stakeEl.at, 0, 1]; // it grows where it lay, once the chips are away, and then goes to its winner
        mv(e, from[0], from[1] - 8, {ms: 260, s: 2}).then(() => mv(e, x - stakeEl.offsetWidth / 2, y, {ms: 620, s: .8})).then(() => e.remove());
      }
      stakeEl.classList.add('off');
    }, p ? 640 : 0], [() => {
      if (now.round) for (const o of P) { const who = now.people.find(x => x.seat == o.seat); if (o != p) mark(o, who && read(now.round, who.id)); }
      if (p) { mark(p, {kind: 'squid', won: q.held}); pop(p.sd); }
    }, p && (back.length || now.pays?.length) ? 700 : 0], [() => { // what was set aside comes back on its own, or the pot looks bigger than it was
      for (const [s, n] of back) { free(P[s], n); speak(P[s], `+${fmt(n)} back`); }
      if (!now.round) for (const x of now.pays || []) if (!x.left && !FRONT.includes(x.kind) && x.seat != null) mark(P[x.seat], {kind: x.kind, won: 0, aside: r.people.find(o => o.person == x.person)?.aside, owe: x.moves.reduce((n, m) => n + m.amount, 0), last: true});
      stake();
    }]];
  }

  /** What each seat won or lost by the payments so far. */
  const sums = L => { const m = new Map(); for (const x of L) for (const {from, to, amount} of x.moves) { if (from != null) m.set(from, (m.get(from) || 0) - amount); m.set(to, (m.get(to) || 0) + amount); } return m; };
  const sum = p => { const n = hand()?.done && sums(state().pays || []).get(p.seat); return n ? plus(n) : ''; };

  /** The payments: who lost a round pays with all others who did, and everything else is paid at once too. So there are two steps at most. done: those told before, whose sums stand at the seats already. */
  function pays(L, done = []) {
    const told = sums(done), Q = [];
    const show = s => { const p = P[s]; p.word = plus(told.get(s)); say(p); };
    // What comes from a bankroll slides in from outside the table, and the seat says it until the next hand.
    const owe = x => { for (const {seat, amount} of x.bankroll || []) if (seat != null) { debt(P[seat], (P[seat].debt || 0) + amount); if (moving()) slide(mkChips(amount, ...outside(P[seat])), ...at().seats[P[seat].i], 560); } };
    const pay = (x, {from, to, amount}) => {
      if (!amount) return; const g = at(), b = P[to], a = from == null ? null : P[from];
      if (moving()) slide(mkChips(amount, ...(a ? g.seats[a.i] : [g.px, g.pot])), ...g.seats[b.i], 560);
      b.stack += amount; money(b); told.set(to, (told.get(to) || 0) + amount); show(to);
      if (a) { told.set(from, (told.get(from) || 0) - amount); show(from); a.stack = Math.max(0, a.stack - amount); money(a); }
    };
    const ends = x => !FRONT.includes(x.kind) && !x.left, groups = L.filter((x, i) => L.findIndex(y => ends(y) == ends(x)) == i).map(x => L.filter(y => ends(y) == ends(x)));
    const between = all => { const m = new Map(); for (const x of all) for (const v of x.moves) { const k = v.from + ' ' + v.to; m.set(k, {...v, amount: v.amount + (m.get(k)?.amount || 0)}); } return [...m.values()]; }; // one move of chips from each to each
    groups.forEach((all, i) => {
      const x = all[0], end = i < groups.length - 1 ? NEXT : 600, line = () => { say(null, payWords(all, state().you.id)); all.forEach(owe); };
      if (x.kind != 'squid' || x.left) return Q.push([() => { line(); for (const y of all) if (y.kind == 'streak') flare(P[y.seat]); between(all).forEach(m => pay(x, m)); }, end]);
      Q.push([line, 200]);
      x.moves.forEach((m, k) => Q.push([() => { // their squids light up and are counted, and that is what they get
        const p = P[m.to], count = n => { mark(p, {kind: 'squid', won: n, lit: true}); };
        if (moving() && m.squids > 1) for (let n = 1; n <= m.squids; n++) setTimeout(() => { if (p.sd.classList.contains('lit') || n == 1) count(n); }, (n - 1) * Math.min(90, 360 / m.squids)); else count(m.squids);
        if (m.squids == 1) pop(p.sd); for (const y of all) pay(y, y.moves[k]);
      }, k < x.moves.length - 1 ? PER : end]));
    });
    return Q;
  }

  /** Said once when a round starts. */
  function news(was, now) {
    const r = now.round; if (!r || was.round || !r.people.some(x => x.person == now.you.id)) return '';
    return `${NAME[r.kind]}: ${r.total ? squids(r.total) + ', at' : 'at'} most ${fmt(r.need)} to lose`;
  }
  return {seat, stake, follow, won, pays, sum, news, undecided: () => undecided() || spoken(), destroy: () => clearTimeout(later)};
}
