// Plain test page: proves the API works. The real UI replaces it.
"use strict";
const $ = (id) => document.getElementById(id);
const code = location.pathname.startsWith("/t/") ? location.pathname.slice(3) : null;
const api = "/api/t/" + code;
let ws, state, nextId = 1, version = 0, poll, queued;

const say = (text) => { $("message").textContent = text; };

async function post(path, body) {
  const r = await fetch(path, { method: "POST", body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) say("Refused: " + data.error);
  return r.ok ? data : null;
}

function fields(form) {
  const out = Object.fromEntries([...new FormData(form)].filter(([, v]) => v !== ""));
  if (out.stack) out.stack = Number(out.stack);
  return out;
}

function send(type, extra = {}) {
  ws.send(JSON.stringify({ id: nextId++, type, ...extra }));
}

function button(parent, text, onclick) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  b.onclick = onclick;
  parent.append(b);
}

function item(parent, text) {
  const li = document.createElement("li");
  li.textContent = text;
  parent.append(li);
  return li;
}

async function checkSeals(hand) {
  const cards = [...hand.board, ...hand.players.flatMap((p) => p.cards)].filter((c) => c.card);
  const good = await Promise.all(cards.map(async (c) => {
    const salt = c.salt.match(/../g).map((h) => parseInt(h, 16));
    const bytes = new Uint8Array([...salt, c.i, ...new TextEncoder().encode(c.card)]);
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    return [...hash].map((b) => b.toString(16).padStart(2, "0")).join("") === hand.seals[c.deck][c.i];
  }));
  $("seals").textContent = `${good.filter(Boolean).length} of ${good.length} visible cards match their seals`;
}

function act(action, amount) {
  send("act", { hand: state.hand.hand, turn: state.hand.turn, action, ...(amount === undefined ? {} : { amount }) });
}

function draw() {
  const { table, you, hand, legal } = state;
  const names = Object.fromEntries(state.people.map((p) => [p.id, p]));
  $("summary").textContent = `${table.title}: ${hand ? hand.name : table.game}, ${table.status}. ` +
    (hand ? `Pot ${hand.pot}. Board ${hand.board.map((c) => c.card).join(" ") || "none"}. ${hand.done ? "Hand over." : ""}` : "");
  $("players").replaceChildren();
  for (const p of state.people) {
    const h = hand && hand.players.find((x) => x.person === p.id);
    const cards = h ? h.cards.map((c) => c.card || "??").join(" ") : "";
    const li = item($("players"), `Seat ${p.seat} ${p.name}${p.id === you.id ? " (you)" : ""} ${p.stack}` +
      `${h ? ` bet ${h.bet}${h.folded ? " folded" : ""} [${cards}]` : ""}${p.connected ? "" : " offline"}` +
      `${p.sitting_out ? " sitting out" : ""}${hand && !hand.done && hand.to_act === p.seat ? " <- to act" : ""} `);
    if (you.can.includes("kick") && p.id !== you.id) button(li, "Kick", () => send("kick", { person: p.id }));
  }
  $("buttons").replaceChildren();
  if (legal) {
    if (legal.fold) button($("buttons"), "Fold", () => act("fold"));
    if (legal.check) button($("buttons"), "Check", () => act("check"));
    if (legal.call !== null) button($("buttons"), `Call ${legal.call}`, () => act("call"));
    if (legal.raise) {
      const input = document.createElement("input");
      Object.assign(input, { type: "number", min: legal.raise.min, max: legal.raise.max, value: legal.raise.min });
      input.setAttribute("aria-label", "Total bet");
      $("buttons").append(input);
      button($("buttons"), legal.raise.kind, () => act(legal.raise.kind, Number(input.value)));
    }
  }
  const turn = hand && `${hand.hand}/${hand.turn}`;
  if (legal && $("prefold").checked && queued !== turn) {
    queued = turn;
    // A queued action must look like a thought about one, so it waits a random moment.
    setTimeout(() => { if (state.hand && `${state.hand.hand}/${state.hand.turn}` === turn && state.legal) act(state.legal.check ? "check" : "fold"); },
      800 + Math.random() * 2200);
  }
  $("commands").replaceChildren();
  for (const c of ["start", "pause", "sit_out", "sit_in", "leave", "move"])
    if (you.can.includes(c)) button($("commands"), c, () => send(c));
  if (hand && hand.done) button($("commands"), "Show my cards", () =>
    send("show", { cards: hand.players.find((p) => p.person === you.id).cards.map((_, i) => i) }));
  if (you.move_request) {
    button($("commands"), "New device is me", () => send("move_answer", { request: you.move_request.request, mine: true }));
    button($("commands"), "Not me", () => send("move_answer", { request: you.move_request.request, mine: false }));
  }
  $("requests").replaceChildren();
  for (const r of state.requests || []) {
    const li = item($("requests"), `${r.name} wants ${r.stack}. ${r.note || ""} ${r.played_before ? "Played here before." : ""}`);
    button(li, "Approve", () => send("approve", { request: r.id }));
    if (r.same_name_as) button(li, `Give ${names[r.same_name_as].name}'s seat back`, () => send("approve", { request: r.id, replaces: r.same_name_as }));
    button(li, "Decline", () => send("decline", { request: r.id }));
  }
  $("log").textContent = [...state.log.map((l) => l.text), ...state.chat.map((c) => `${c.name}: ${c.text}`)].join("\n");
  $("raw").textContent = JSON.stringify(state, null, 1);
  if (hand) checkSeals(hand);
}

function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${api}/ws`);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.type === "state") {
      if (m.version <= version) return;
      version = m.version;
      state = m;
      $("table").hidden = false;
      draw();
    } else if (m.error) say("Refused: " + m.error);
    else if (m.secret) say(`Open this on the other device within 2 minutes: ${location.origin}${location.pathname}#move=${m.secret}`);
  };
  ws.onclose = (e) => {
    $("table").hidden = true;
    if (e.code === 4002) say("Open in too many tabs");
    else setTimeout(refresh, 1000 + Math.random() * 1000);
  };
}

async function refresh() {
  clearTimeout(poll);
  const r = await fetch(api);
  if (!r.ok) return say(r.status === 404 ? "No such table" : "Try again soon");
  const s = await r.json();
  $("ask").hidden = $("pin").hidden = s.status !== "none";
  say(`${s.title}, hosted by ${s.host}: ${s.status}`);
  if (s.status === "member") connect();
  else if (s.status !== "none") poll = setTimeout(refresh, 2500);
}

$("create").onsubmit = async (e) => {
  e.preventDefault();
  const made = await post("/api/tables", {
    ...fields(e.target), games: ["nlhe", "plo"],
    stakes: { small_bet: 20, ante: 4, bring_in: 5, small_blind: 5, big_blind: 10 },
  });
  if (made) location.href = "/t/" + made.code;
};
$("ask").onsubmit = async (e) => { e.preventDefault(); if (await post(api + "/request", fields(e.target))) refresh(); };
$("pin").onsubmit = async (e) => { e.preventDefault(); if (await post(api + "/pin", fields(e.target))) refresh(); };
$("chat").onsubmit = (e) => { e.preventDefault(); send("chat", fields(e.target)); e.target.reset(); };

(async () => {
  if (!code) { $("create").hidden = false; return; }
  const move = new URLSearchParams(location.hash.slice(1)).get("move");
  if (move) {
    history.replaceState(null, "", location.pathname); // the secret leaves the address bar before it is used
    await post(api + "/move", { secret: move });
  }
  refresh();
})();
