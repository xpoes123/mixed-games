// HTTP and the table socket. Knows nothing about screens.
const TRY = 10_000; // a reply that takes longer than this is not coming

export const base = (code) => `/api/t/${encodeURIComponent(code)}`;

async function http(path, options) {
  let r, data;
  try {
    r = await fetch(path, { cache: "no-store", signal: AbortSignal.timeout(TRY), ...options });
    data = await r.json();
  } catch {
    throw new Error("offline");
  }
  if (!r.ok) throw new Error(data.error || "server");
  return data;
}

/** {status, title, host}. Rejects with Error(code); code "offline" when nothing answered. */
export const status = (code) => http(base(code));
/** What `end` would mean for us now: docs/API.md */
export const ending = (code) => http(`${base(code)}/end`);
/** {presets: {id: {name, says, settings}}, off}: poker/presets.py */
export const presets = () => http("/api/presets");
export const createTable = (body) => http("/api/tables", { method: "POST", body: JSON.stringify(body) });
/** what: request, pin or move */
/** A table of your own with bots: {code}. body: {name, game, bots} */
export const practice = (body) => http("/api/practice", { method: "POST", body: JSON.stringify(body) });
export const post = (code, what, body) => http(`${base(code)}/${what}`, { method: "POST", body: JSON.stringify(body) });

const QUIET = 5; // seconds between pings once the first quick ones are done
const AGAIN = new Set(["sit_out", "sit_in", "show", "rabbit"]); // harmless to repeat, even for a server that restarted and forgot
const ofTurn = (p) => !!p.fields.turn_id; // an action, or an answer to "run it twice?": good for that turn only
const makeKey = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");

/**
 * onState(state): every new state, in order. onOnline(bool): the connection went or came back.
 * onClosed({why, ...status}): it will not reconnect. why is "tabs", "gone" (no such table any more) or "out" (no seat and not watching any more).
 * onThrow({from, to, item}): somebody threw something, now. Said once and never again. onBend({hand, at}): how the river is held by whoever peels it.
 * onEmote({from, emote}): the same for an emote.
 * onWait({what, ms, of, hand}): how long until your own next emote or throw, see cool.js.
 * hello: messages without an answer that every new connection begins with, as a function that returns them. tell(message) sends one more.
 * clock: gets the server's time from pings and states, see sync.js.
 *
 * A command without an answer is sent again after a reconnect. Its key makes the server do it only once. What belongs to a turn
 * waits for the connection as long as it is the same turn; anything else is given up after 10 seconds.
 */
export function connect(code, { onState, onClosed, onThrow = () => {}, onBend = () => {}, onEmote = () => {}, onWait = () => {}, onOnline = () => {}, hello = () => [], clock }) {
  let ws = null, ready = false, opened = 0, heard = 0; // ready: this socket has given us its first state
  let version = 0, boot = null, nextId = 1, tries = 0, over = false, asking = false;
  let retry = 0, pinger = 0, checker = 0, pings = 0;
  const pending = new Map(), now = () => performance.now();

  const settle = (id, error, answer) => {
    const p = pending.get(id);
    if (!p) return;
    pending.delete(id);
    clearTimeout(p.timer);
    if (error) p.reject(new Error(error)); else p.resolve(answer);
  };
  const failAll = (why) => { for (const id of [...pending.keys()]) settle(id, why); };

  // ---------- the socket ----------

  function open() {
    drop();
    if (over) return;
    const mine = ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${base(code)}/ws`);
    opened = 0;
    retry = setTimeout(open, 5000); // a connection attempt that hangs
    mine.onopen = () => { opened = now(); for (const m of hello()) mine.send(JSON.stringify(m)); };
    mine.onmessage = (e) => {
      heard = now();
      const m = JSON.parse(e.data);
      if (m.type === "pong") clock.pong(m.t, m.now);
      else if (m.type === "state") arrived(m);
      else if (m.type === "throw") onThrow(m);
      else if (m.type === "peel_at") onBend(m);
      else if (m.type === "emote") onEmote(m);
      else if (m.type === "wait") onWait(m);
      else if (m.re !== undefined) settle(m.re, m.error, m);
    };
    mine.onclose = (e) => lost(e.code);
  }
  function drop() {
    for (const t of [retry, pinger, checker]) clearTimeout(t);
    if (ws) { ws.onopen = ws.onmessage = ws.onclose = null; ws.close(); }
    ws = null;
    ready = false;
    for (const p of pending.values()) if (ofTurn(p)) clearTimeout(p.timer); // it waits for the connection
  }
  function arrived(m) {
    clock.atLeast(m.now);
    const first = !ready, news = m.version > version || m.boot !== boot;
    ready = true;
    if (first) { clearTimeout(retry); onOnline(true); }
    version = m.version;
    boot = m.boot;
    if (news) onState(m);
    if (!first || over) return;
    pings = 0;
    ping();
    for (const p of [...pending.values()]) {
      if (ofTurn(p) && p.fields.turn_id !== m.turn_id) settle(p.id, "stale");
      else if (p.boot && p.boot !== boot && !ofTurn(p) && !AGAIN.has(p.type)) settle(p.id, "offline"); // it may have counted before the restart
      else transmit(p);
    }
  }
  function lost(closeCode) {
    const lasted = opened && now() - opened;
    drop();
    if (closeCode === 4001) failAll("closed");
    if (over) return;
    if (closeCode === 4002) return finish({ why: "tabs" });
    if (closeCode === 4001 || !lasted) who(); // a person without a seat is refused before the socket opens
    if (closeCode !== 4001) onOnline(false);
    if (lasted > 5000) tries = 0;
    // A planned restart takes a second. Our own fault (1003, 1008, 1009): go slowly, or the page would hammer the server.
    // 4001: the seat is gone, or moved to another device. who() finds out which before we try again.
    const wait = [1003, 1008, 1009].includes(closeCode) ? 8000 : closeCode === 4001 ? 2000 : closeCode === 1012 && !tries ? 300 + Math.random() * 700
      : tries ? Math.min(8000, 300 * 1.8 ** tries) * (.5 + Math.random() / 2) : Math.random() * 200;
    tries++;
    retry = setTimeout(open, wait);
  }
  /** This socket is no use any more, or probably not: a new one is quicker than finding out. */
  function replace() {
    if (over) return;
    if (ready) onOnline(false);
    open();
  }
  async function who() {
    if (asking) return;
    asking = true;
    try {
      const s = await status(code);
      if (!over && !ready && s.status !== "member" && s.status !== "watching") finish({ why: "out", ...s });
    } catch (e) {
      if (!over && !ready && e.message === "not_found") finish({ why: "gone" });
    } finally {
      asking = false;
    }
  }

  // ---------- is it alive, and what time is it there ----------

  function ping(patience = Math.max(1500, Math.min(3000, 4 * (clock.rtt ?? 500)))) {
    clearTimeout(pinger);
    if (!ready) return;
    if (ws.readyState === 1) ws.send(JSON.stringify({ type: "ping", t: Math.round(now()) })); // else it is closing: nothing is heard, and `listen` opens another
    listen(patience);
    // Behind other windows only now and then: enough to notice that "your turn" could not get through.
    pinger = setTimeout(ping, document.hidden ? 30_000 : ++pings < QUIET ? 1000 : QUIET * 1000);
  }
  function listen(patience) {
    const from = now();
    clearTimeout(checker);
    checker = setTimeout(() => {
      if (heard >= from) return;
      if (now() - from > patience + 1000) return ping(); // the page was asleep, not the server
      replace();
    }, patience);
  }
  const shown = (e) => { if (e.persisted) awake(); };
  const network = () => replace(); // back online: the old connection belongs to a network that is gone
  function awake() {
    if (over || document.hidden) return;
    if (!ready) return open();
    pings = Math.min(pings, QUIET - 2);
    ping(Math.max(700, 3 * (clock.rtt ?? 250)));
  }

  // ---------- commands ----------

  function transmit(p) {
    p.boot = boot;
    ws.send(JSON.stringify({ id: p.id, type: p.type, key: p.key, ...p.fields }));
    if (ofTurn(p)) { clearTimeout(p.timer); p.timer = setTimeout(() => settle(p.id, "offline"), TRY); }
    ping();
  }

  function finish(info) {
    if (over) return;
    stop();
    onClosed(info);
  }
  function stop() {
    over = true;
    removeEventListener("online", network);
    removeEventListener("pageshow", shown);
    document.removeEventListener("visibilitychange", awake);
    drop();
    failAll("closed");
  }
  addEventListener("online", network);
  addEventListener("pageshow", shown);
  document.addEventListener("visibilitychange", awake);
  open();

  return {
    send(type, fields = {}) {
      return new Promise((resolve, reject) => {
        if (over) return reject(new Error("closed"));
        const id = nextId++, p = { id, type, fields, key: makeKey(), resolve, reject };
        if (!ofTurn(p)) p.timer = setTimeout(() => settle(id, "offline"), TRY);
        pending.set(id, p);
        if (ready) transmit(p);
      });
    },
    /** Nothing comes back, and nothing is sent again: `hello` says it to the next connection. */
    tell(message) { if (ws?.readyState === 1) ws.send(JSON.stringify(message)); },
    close: stop,
  };
}
