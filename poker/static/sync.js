// Keeps the table in step with the server: the server's clock, your own action drawn before the answer comes, and states that arrive in bursts.
// No DOM and no socket in here, so tests/sync.test.mjs can run it in node.

/**
 * The server's time, measured. Of the recent pings the one with the shortest round trip is believed, as in NTP.
 * It never runs backwards: when it was ahead it stands still for a moment instead.
 */
export function makeClock(local = () => performance.now()) {
  let pings = [], low = -Infinity, offset = null, last = -Infinity;
  const best = () => { offset = Math.max(low, pings.length ? pings.reduce((a, b) => (b.rtt < a.rtt ? b : a)).off : low); };
  return {
    /** A state left the server at `now`, so it is at least that late there. */
    atLeast(now) {
      const off = now - local();
      if (off <= low) return;
      low = off;
      best();
    },
    /** t: our clock when the ping left. now: the server's when it answered. */
    pong(t, now) {
      const rtt = local() - t, off = now - t - rtt / 2;
      // Both cannot be right: this device slept, or a clock was set. Believe the new one.
      if (pings.some((p) => Math.abs(p.off - off) > (p.rtt + rtt) / 2 + 20)) { pings = []; low = -Infinity; }
      pings = [...pings.slice(-11), { rtt, off }];
      best();
    },
    now() {
      const t = local() + (offset ?? 0);
      return last = t < last - 3000 ? t : Math.max(last, t); // that far off was not a wobble but a wrong clock
    },
    get rtt() { return pings.length ? Math.min(...pings.map((p) => p.rtt)) : null; },
  };
}

/**
 * What the table looks like once this action has counted, as far as you may know it: your own chips, and that your turn is over.
 * Not who is next, nor whether the street or the hand ends. Null for actions that are not worth a guess.
 */
export function guess(state, { action, amount }) {
  const h = state.hand, me = h?.players.find((p) => p.seat === state.you.seat);
  if (!me || !state.legal) return null;
  const entry = { type: action, seat: me.seat, amount: null }; // as the server writes it
  let add = 0;
  if (action === "call") entry.amount = add = state.legal.call || 0;
  else if (["bet", "raise", "complete"].includes(action)) { entry.amount = amount; add = amount - me.bet; }
  else if (action !== "fold" && action !== "check") return null;
  const mine = { ...me, bet: me.bet + add, stack: me.stack - add, all_in: me.all_in || (add > 0 && add === me.stack), folded: action === "fold" };
  // Teams: the partner does the same, with as many chips.
  const ally = h.players.find((p) => p.seat === me.partner), short = Math.min(me.stack, ally?.stack ?? me.stack), own = [me, ally].filter(Boolean);
  if (ally) mine.all_in = me.all_in || (add > 0 && add === short);
  const theirs = ally && { ...ally, bet: ally.bet + add, stack: ally.stack - add, all_in: mine.all_in, folded: mine.folded };
  const more = !ally || action === "check" ? [] : [action === "fold" ? { ...entry, seat: ally.seat } : { type: "join", seat: ally.seat, amount: add }];
  const { legal, ...rest } = state;
  return { ...rest, guess: true, turn_id: null, timer: null,
    people: state.people.map((p) => (p.id === state.you.id ? { ...p, stack: mine.stack } : ally && p.id === ally.person ? { ...p, stack: theirs.stack } : p)),
    hand: { ...h, turn: h.turn + 1, to_act: null, pot: h.pot + own.length * add, players: h.players.map((p) => (p === me ? mine : p === ally ? theirs : p)), log: [...h.log, entry, ...more] } };
}

/** What the table has to tell first: the end of a hand, or a roll that lets it go on. */
const news = (h) => (h?.done || h?.phase === "done" ? `${h.hand} done` : h?.roll ? `${h.hand} roll` : null);
const last = (a) => a[a.length - 1];
/** Did something happen at the table between these two that is played out, not just drawn? */
const moved = (a, b) => a.hand?.hand !== b.hand?.hand || !!b.hand && (a.hand.log.length !== b.hand.log.length || a.hand.done !== b.hand.done)
  || a.house?.hand !== b.house?.hand || a.house?.turn !== b.house?.turn || a.house?.phase !== b.house?.phase
  || a.ofc?.hand !== b.ofc?.hand || a.ofc?.turn !== b.ofc?.turn;

/**
 * A state for everything beside the table while the table still tells how `hand` ended: as if its last bet had just been made,
 * or before it when a roll decides on that bet.
 * before: the state before the end came. What has nothing to do with the end (chat, who is here, your turn) is new.
 */
export function untold(state, before, hand) {
  const pot = new Map(hand.players.map((p) => [p.person, p.stack])), was = (list, key, id) => list.find((x) => x[key] === id);
  for (const w of hand.wins) { const p = was(hand.players, "seat", w.seat); pot.set(p.person, pot.get(p.person) - w.amount); }
  // A bet nobody called is back in its stack already, which is not told either.
  if (before.hand?.hand === hand.hand) for (const p of before.people) if (pot.has(p.id)) pot.set(p.id, hand.roll ? p.stack : Math.min(p.stack, pot.get(p.id)));
  return { ...state, choosing: null, next_hand_at: null, rebuy_wait: null, shown: {}, rabbit: null, see: null,
    table: { ...state.table, status: state.table.status === "waiting" ? before.table.status : state.table.status }, // it waits because somebody is broke
    hand: { ...hand, done: false, wins: [], rake: 0, to_act: null },
    people: state.people.map((p) => (pot.has(p.id) ? { ...p, stack: pot.get(p.id), sitting_out: p.stack ? p.sitting_out : !!was(before.people, "id", p.id)?.sitting_out } : p)),
    ledger: state.ledger?.filter((r) => r.person !== "rake" || was(before.ledger || [], "person", "rake")).map((r) => { const old = (r.person === "rake" || pot.has(r.person) || state.pays?.length) && was(before.ledger || [], "person", r.person); return old ? { ...r, bought_in: old.bought_in, stack: old.stack, net: old.net, side: old.side } : r; }),
    rebuys: (state.rebuys || []).filter((r) => r.person === state.you.id || was(before.rebuys || [], "person", r.person)), // asking for chips tells who lost
    bankrolls: (state.bankrolls || []).filter((r) => r.person === state.you.id || was(before.bankrolls || [], "person", r.person)),
    log: state.log.filter((l) => l.at <= before.now),
    history: state.history.filter((h) => was(before.history, "hand", h.hand)) };
}

/** The same for the end of a round with a bank or a hand of open-face: stacks, ledger and lines from before it. */
function untoldRound(state, before, round) {
  const was = (list, id) => (before[list] || []).find((x) => (x.id ?? x.person) === id), back = (x) => ({ stack: x.stack, ...("net" in x && { bought_in: x.bought_in, net: x.net, side: x.side }) });
  const dealt = (id) => round.players.some((p) => p.person === id);
  return { ...state, choosing: null, next_hand_at: null, rebuy_wait: null,
    table: { ...state.table, status: state.table.status === "waiting" ? before.table.status : state.table.status },
    ...(round.game === "ofc" ? { ofc: { ...round, phase: "play" }, ofc_past: before.ofc_past, fantasyland: before.fantasyland } : { house: { ...round, phase: "play", won: null } }),
    people: state.people.map((p) => { const old = dealt(p.id) && was("people", p.id); return old ? { ...p, ...back(old), sitting_out: p.stack ? p.sitting_out : old.sitting_out } : p; }),
    ledger: state.ledger?.map((r) => { const old = dealt(r.person) && was("ledger", r.person); return old ? { ...r, ...back(old) } : r; }),
    rebuys: (state.rebuys || []).filter((r) => r.person === state.you.id || was("rebuys", r.person)),
    bankrolls: (state.bankrolls || []).filter((r) => r.person === state.you.id || was("bankrolls", r.person)),
    log: state.log.filter((l) => l.at <= before.now), house_past: before.house_past };
}

const BEAT = 120; // at least this between two events, so a burst is a quick run of events and not one noise
const READ = 4000; // no state waits longer than this for a change of game to be read, whatever the table says
const PATIENCE = 1000; // no state waits longer than this for the ones before it
const FAR = 3; // more events than this behind: go straight to the present
const GAP = 1500; // away longer than this: the present, without playing what was missed
const LONGEST = 60_000; // no end takes longer to tell. If the table is stuck, the numbers are right all the same
const DRIFT = .001; // how far two clocks may part, per second

/**
 * Sits between the socket and the table. `table` is set once the table exists: {update(state, {fresh}), busy(), hurry(k), note(text), holds()}.
 * send(type, fields): the socket's own. hidden(): is the tab in the background.
 */
export function makeSync({ send, hidden = () => document.hidden, local = () => performance.now() }) {
  let truth = null, shown = null, mine = null; // the newest state, what the table was last given, the action drawn ahead of the server
  let line = [], timer = 0, beat = -Infinity, lostAt = null, calmTill = -Infinity;
  let ending = null, told = null; // the end that is being told {before, hand, at, of, view}, and the last one told
  let heard = -Infinity, quickest = -Infinity; // when the last state came, and the highest (their clock - ours) of late: that one was hardly delayed

  /** How long this state was under way, more than the quickest. A line that froze delivers everything late and at once. */
  function delay({ now = local() }) {
    const t = local(), off = now - t;
    quickest = Math.max(off, quickest - (t - heard) * DRIFT);
    heard = t;
    return quickest - off;
  }
  function show(state, fresh = false) {
    if (shown && moved(shown, state)) beat = local();
    shown = state;
    self.table.update(state, { fresh });
  }
  function jump(state) {
    clearTimeout(timer);
    line = [];
    show(state, true);
  }
  function pump() {
    clearTimeout(timer);
    while (line.length) {
      if (line.length > FAR || (hidden() && line.length > 1)) return jump(last(line).state);
      const { state, at } = line[0], now = local();
      if (shown && moved(shown, state) && !hidden()) {
        const hold = Math.min(self.table.holds?.() || 0, READ - (now - at)); // a change of game is read first
        if (hold > 0) { timer = setTimeout(pump, hold + 10); return; }
        if (now - at >= PATIENCE) { if (line.length > 1) return jump(last(line).state); }
        else {
          const wait = self.table.busy?.() ? PATIENCE - (now - at) : beat + BEAT - now;
          if (wait > 0) { timer = setTimeout(pump, wait); return; }
        }
      }
      line.shift();
      show(state);
    }
  }
  function putBack(words) {
    mine = null;
    jump(truth);
    if (words) self.table.note?.(words);
  }

  function take(state) {
    truth = state;
    const late = delay(state);
    if (late > PATIENCE) calmTill = local() + 50;
    if (mine && state.hand?.hand === mine.hand && state.hand.turn === mine.turn) { // something else changed; it is still our turn over there
      const g = guess(state, mine.msg);
      return g ? show(g) : putBack();
    }
    if (mine) {
      const { hand, n, entry } = mine, real = state.hand?.hand === hand ? state.hand.log[n] : null;
      if (real && ["type", "seat", "amount"].some((k) => real[k] !== entry[k]))
        return putBack("Your turn was over"); // the clock, or your other screen
      mine = null;
    }
    if (local() < calmTill) return jump(state);
    const tail = last(line);
    if (tail && !moved(tail.state, state)) tail.state = state;
    else {
      line.push({ state, at: local() - late }); // its patience runs since it was sent
      // The hold after your own all in is drawn from a guess: let it finish. Otherwise a queue means hurry.
      if (shown && moved(shown, state) && !(shown.guess && line.length === 1)) self.table.hurry?.(line.length > 1 ? .4 : .5);
    }
    pump();
  }

  const self = {
    table: null,
    /** Every new state, in order. */
    state(state) {
      const before = truth, hand = state.hand || state.house || state.ofc;
      take(state);
      if (ending) { // the end came while the roll was told
        if (hand?.hand === ending.hand.hand && news(hand) !== news(ending.hand)) Object.assign(ending, { hand, at: local(), of: null });
      } else if (news(hand) && news(hand) !== told) {
        if (before && self.behind()) ending = { before, hand, at: local() };
        else told = news(hand);
      }
    },
    /** The newest state, for everything beside the table: without the end of a hand that the table has not told yet. The same object until something changes. */
    told() {
      if (ending && (!self.behind() || local() - ending.at > LONGEST)) { told = news(ending.hand); ending = null; }
      if (!ending) return truth;
      if (ending.of !== truth) Object.assign(ending, { of: truth, view: (ending.hand.phase ? untoldRound : untold)(truth, ending.before, ending.hand) });
      return ending.view;
    },
    /** The table has played out what it had. */
    idle: () => pump(),
    /** The newest state is not on the table yet, or not told to its end. */
    behind: () => line.length > 0 || !!self.table.busy?.(),
    /** Noticed only now, but nothing has come since the last state. */
    lost() { lostAt ??= heard; },
    /** Connected again; the newest state follows at once, if there is a newer one. */
    back() { if (lostAt !== null && local() - lostAt > GAP) calmTill = local() + 50; lostAt = null; },
    /** The tab is in front again. What was held back while it slept is not news. */
    awake() { calmTill = local() + 700; if (line.length) jump(last(line).state); },
    send(type, fields) {
      if (type !== "act") return send(type, fields);
      // The buttons belong to the state on screen. A newer one may be waiting in line, or this action was already pressed.
      if (!shown || shown.guess || shown.hand?.hand !== truth.hand?.hand || shown.hand?.turn !== truth.hand?.turn) return Promise.reject(new Error("stale"));
      const h = truth.hand, turn_id = truth.turn_id, drawn = guess(truth, fields);
      const me = mine = drawn && { hand: h.hand, turn: h.turn, n: h.log.length, entry: last(drawn.hand.log), msg: fields };
      if (drawn) show(drawn);
      return send(type, { ...fields, turn_id }).catch((e) => {
        if (me && mine === me && e.message !== "closed") putBack(e.message === "stale" ? "Your turn was over" : "");
        throw e;
      });
    },
    stop() { clearTimeout(timer); line = []; mine = null; },
  };
  return self;
}
