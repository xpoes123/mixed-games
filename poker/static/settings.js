// The settings: "You", for everybody, and "Host", for the host and co-host. Each line says what it is set to. A switch counts at once, any other line opens its page,
// and a page sends only what was changed on it.
import { askPicture, pic, picOf, setPic } from "./picture.js";
import { appearance } from "./appearance.js";
import { cfg, onLook, setLook } from "./looks.js";
import { limitsForm, topUpPage } from "./buyin.js";
import { AUTO, amount, hasCents, num, setCents, SIDE, whole } from "./money.js";
import { midway } from "./house.js";
import { showNews } from "./news.js";
import { onePick } from "./extras.js";
import { changed, coming, halfBlind, LINES, MENUS, relevant, says, SIDE_KEYS, SWITCHES, waits, waitsRound } from "./lines.js";
import { allowNotify, BETS, canNotify, goodBets, USUAL } from "./prefs.js";
import { kindRows } from "./presets.js";
import { snd } from "./sound.js";
import { closeHere } from "./endlist.js";
import { isOver } from "./over.js";
import { seen } from "./ux.js";
import { ask, askEnd, askFlip, askLeave, askMove, askPick, askPin, blindsRow, button, canPick, CHIPS, chipsSay, dealersChoice, el, field, GAMES, gamesForm, menu, myself, openBankrolls, openRebuys, run, shortName, text, toast, twice as doubles, why, WHY } from "./panel.js";

/** Your answer to "Run it twice?" ahead of time. The table keeps it, so it holds while this page is closed; the browser keeps it for the next table (app.js). */
const RUNS = [["ask", "Ask me"], ["once", "Always once"], ["twice", "Always twice"]];
function runsRow(send, now) {
  const radios = RUNS.map(([v, label]) => [el("input", { type: "radio", name: "runs", value: v, onchange: async () => {
    if (await run(send("runs", { always: v }))) setLook("runs", v);
    row.update(now());
  } }), label]);
  const row = {
    node: el("div", {}, el("div", { class: "seg", role: "group", "aria-label": "Run it twice" }, radios.map(([r, label]) => el("label", {}, r, el("span", {}, label)))),
      el("p", { class: "note" }, "When players are all in. Twice needs everybody.")),
    update(s) { for (const [r] of radios) r.checked = r.value === (s.you.runs || "ask"); },
  };
  return row;
}

/** Which sizes stand above the bet bar. It counts at once and only here. */
function betsPage() {
  const now = () => (goodBets(cfg.bets) ? cfg.bets : USUAL), change = (k, i, v) => setLook("bets", { ...now(), [k]: now()[k].map((x, j) => (j === i ? v : x)) });
  const menus = Object.keys(BETS).map((k) => [k, [0, 1, 2, 3].map((i) => { const m = menu(BETS[k]); m.node.setAttribute("aria-label", `Button ${i + 1}`); m.node.onchange = () => change(k, i, m.value); return m; })]);
  const names = { pre: "First raise", post: "After that" }, back = button("Usual sizes", () => setLook("bets", null), "btn wide");
  return {
    node: el("div", {}, menus.map(([k, four]) => el("fieldset", { class: "bets" }, el("legend", {}, names[k]), el("div", { class: "two" }, four.map((m) => m.node)))), el("p", { class: "note" }, "All in, or Pot in pot limit, always stands last."), back),
    says: () => (goodBets(cfg.bets) ? "Your own" : "Usual"),
    paint() { for (const [k, four] of menus) four.forEach((m, i) => { m.value = now()[k][i]; }); back.hidden = !cfg.bets; },
  };
}

/** A line that opens something. `set(value, small)` says what it is set to. */
export function row(label, onclick, cls = "") {
  const small = el("small"), value = el("span"), node = el("button", { type: "button", class: `set go ${cls}`, onclick }, el("b", {}, label, small), value);
  return { node, set(v = "", more = "") { text(value, v); text(small, more); } };
}
/** A line that is on or off, and counts at once. */
function flick(label, change) {
  const small = el("small"), input = el("input", { type: "checkbox", role: "switch", class: "switch", onchange: () => change(input.checked, input) });
  return { node: el("label", { class: "set" }, el("b", {}, label, small), input), input, set(on, more = "") { input.checked = on; text(small, more); } };
}
const block = (...rows) => el("div", { class: "block" }, rows.map((r) => r.node || r));

/** `go(tab, list)`: another tab of the panel, `list`: at its list of games. `keysOpen`: the list of keys. */
export function settingsView(send, now, go, keysOpen) {
  const cmd = (type, fields) => (e) => run(send(type, typeof fields === "function" ? fields() : fields), e.currentTarget);
  /** Of what was sent: the games that cost chips outside the pot, on new terms. They wait for everybody's yes, whoever sets them is in. */
  const asks = (s, f) => {
    const t = { ...coming(s), ...f }, others = s.people.some((p) => !p.left && p.id !== s.you.id && !p.sitting_out && p.stack);
    return !others ? [] : [t.side !== "off" && SIDE_KEYS.some((k) => k in f) && SIDE[t.side], f.bounty_card && SIDE.card, f.hot_streak && SIDE.streak].filter(Boolean);
  };
  /** f: what was sent. A change of stand-up or squid alone waits for the end of its round. */
  const said = (f = {}) => { const s = now(), ask = asks(s, f), round = SIDE_KEYS.some((k) => k in f) && waitsRound({ ...s, next_settings: { ...s.next_settings, ...f } }), all = Object.keys(f).every((k) => [...SIDE_KEYS, "bounty_card", "hot_streak"].includes(k));
    if (ask.length) return toast(`Saved. ${all ? "Starts" : `${ask.join(" and ")} start${ask.length > 1 ? "" : "s"}`} ${round ? "after this round, " : ""}when everybody says yes.`);
    toast(Object.keys(f).length && Object.keys(f).every((k) => SIDE_KEYS.includes(k)) && waitsRound({ ...s, next_settings: { ...s.next_settings, ...f } }) ? "Saved. It starts after this round." : midway(s) ? "Saved. It starts with the next hand." : "Saved."); };

  // ----- the host's pages: one form, of which each page shows a part -----
  const title = el("input", { type: "text", maxlength: 40, required: true, autocomplete: "off" });
  const small = el("input", CHIPS), big = el("input", CHIPS), every = el("input", { ...CHIPS, inputmode: "numeric", maxlength: 3 });
  const games = gamesForm("set-", big, every), [, whoPicks, bombField] = games.node.children;
  const [named, streak, colour] = [1, 2, 3].map(() => el("input", { ...CHIPS, required: false })), cost = el("input", { ...CHIPS, required: false });
  const rake = menu(Array.from({ length: 21 }, (_, i) => [i / 2, i ? `${i / 2}%` : "Off"]), (n) => `${n}%`), rakeMost = el("input", { ...CHIPS, required: false, placeholder: "No cap" }), rakeField = field("Most for one hand", rakeMost);
  const buys = limitsForm(() => amount(big.value) || 0);
  // The page Extras: a switch for each, and its amount only while it is on. It starts with what suits the blinds, so that a press and Save are enough.
  const extra = (label, about, input, each = "From each player") => {
    const on = el("input", { type: "checkbox", role: "switch", class: "switch" }), inner = input && field(each, input);
    on.onchange = () => { if (on.checked && input && !input.value && !input.placeholder) input.value = num(usualCost()); };
    return { on, tidy() { if (inner) inner.hidden = !on.checked; }, node: el("div", { class: "extra" }, el("label", { class: "set" }, el("b", {}, label, el("small", {}, about)), on), inner || "") };
  };
  const usualCost = () => (amount(big.value) || 10) * 2;
  const cardRow = extra("Bounty card", "Win with the card named before the hand: each player pays you.", named), streakRow = extra("Hot streak", "Each player pays for the third win in a row, twice as much for the fourth, and so on.", streak);
  const colourRow = extra("Red or black", "Before the flop, players may bet on the colour of most of it.", colour, "For a pick");
  const flipRow = extra("Flips", "All in without looking. A player's flip needs a majority, and an orbit since the last.");
  const sides = [["off", "Off"], ["stand", "Stand-up"], ["squid", "Squid"]].map(([id, label]) => [el("input", { type: "radio", name: "set-side", value: id }), label]);
  const side = () => sides.find(([r]) => r.checked)?.[0].value || "off", costField = field("", cost);
  for (const [r] of sides) r.onchange = () => { if (side() !== "off" && !cost.value) { cost.value = num(usualCost()); still(); } };
  const here = () => Math.max(3, now().people.filter((p) => !p.left).length), totals = [], total = menu(totals, String);
  const totalField = field("Squids in a round", total.node), top = el("p", { class: "note" });
  const everyField = field("Hands before the game changes", every);
  const secs = (n) => n >= 60 && n % 60 === 0 ? `${n / 60} min` : `${n} seconds`;
  /** The usual times, and "Other" with a field beside it for any number of seconds. value: NaN when it is not one from `least` to `most`. */
  const timeMenu = (usual, least, most, name) => {
    const all = [...usual, ["other", "Other\u2026"]], pick = menu(all), own = el("input", { type: "text", inputmode: "numeric", autocomplete: "off", maxlength: 3, placeholder: "Seconds", "aria-label": name, hidden: true }), unit = el("i", { hidden: true }, "s");
    const tidy = () => { own.hidden = unit.hidden = pick.value !== "other"; };
    pick.node.onchange = () => { tidy(); if (!own.hidden) own.focus(); };
    return { node: el("div", { class: "secs" }, pick.node, own, unit),
      get value() { if (pick.value !== "other") return pick.value; const n = whole(own.value); return n >= least && n <= most ? n : NaN; },
      set value(v) { const known = usual.some(([n]) => n === v); pick.value = known ? v : "other"; own.value = known ? "" : v; tidy(); },
      get wrong() { return Number.isNaN(this.value) ? `${name}: ${least} to ${most}.` : ""; } };
  };
  const act = timeMenu([[15, "15 seconds"], [30, "30 seconds"], [60, "1 min"], [null, "No limit"]], 5, 600, "Seconds to act");
  const picking = timeMenu([[15, "15 seconds"], [30, "30 seconds"], [60, "1 min"], [120, "2 min"], [null, "No limit"]], 10, 300, "Seconds to pick the game");
  const bank = timeMenu([[0, "None"], [30, "30 seconds"], [60, "1 min"], [120, "2 min"]], 0, 600, "Seconds in the bank");
  const refill = menu([[10, "10 hands"], [20, "20 hands"], [50, "50 hands"]], (n) => `${n} hands`);
  const pickField = field("Time to pick the game", picking.node, "With dealer\u2019s choice."), bankField = field("Time bank", bank.node), refillField = field("Full again after", refill.node);
  const credit = el("input", { ...CHIPS, required: false, placeholder: "Off" }), point = el("input", { ...CHIPS, required: false });
  const usual = blindsRow(small, big), tight = () => !now().table.cents && !!(now().hand || now().house || now().history.length || now().house_past?.length); // a hand was played with whole chips
  const noCents = el("p", { class: "note" }, "This table has played with whole chips. For cents, ", el("a", { href: "/" }, "open a new table"), "."), newCents = el("p", { class: "note" }, "This gives the table cents, for good. The usual buy-in becomes 100 big blinds.");
  const toCents = () => !now().table.cents && [small.value, big.value, games.typed, named.value, streak.value, colour.value, cost.value, credit.value, rakeMost.value, point.value, ...buys.inputs.map((x) => x.value)].some(hasCents);

  // Where somebody may look first for what has its place elsewhere. Gone while something here waits to be saved.
  const links = [], link = (label, onclick) => { const node = el("p", { class: "links" }, button(label, onclick, "link")); links.push(node); return node; };

  /** id: [title, the keys of `settings` it may send, what it shows, whether the number to type is the first thing there] */
  const PAGES = {
    who: ["Next game", ["choice", "draw", "even", "rotate_every", "bomb", "house"], [el("div", { class: "games" }, whoPicks), everyField]],
    bomb: ["Bomb pots", ["bomb"], []],
    blinds: ["Blinds", ["stakes"], [usual.node, noCents, el("div", { class: "two" }, field("Small blind", small), field("Big blind", big)), newCents]],
    time: ["Time to act", ["act_seconds", "pick_seconds", "bank_seconds", "bank_hands"], [field("Time to act", act.node), pickField, el("div", { class: "two" }, bankField, refillField)]],
    credit: ["Credit line", ["credit"], [field("Credit line", credit, "Up to this many chips in all, players buy in again without asking you. Their own limit comes first."), link("Only for one player: under Players", () => go("players"))], true],
    rake: ["Rake", ["rake", "rake_cap"], [el("div", { class: "two" }, field("Rake", rake.node), rakeField), el("p", { class: "note" }, "A part of each pot that nobody at the table gets. No flop, no rake.")]],
    extras: ["Extras", ["side", "side_amount", "squids", "bounty_card", "hot_streak", "red_black", "red_black_amount", "flips"], [el("p", { class: "note" }, "A game that costs everybody chips starts only when all have said yes. They are asked when you save."), el("div", { class: "extra" }, el("div", { class: "set" }, el("b", {}, "Squid or stand-up", el("small", {}, "Everybody has to win a pot, or pay."))),
      el("div", { class: "seg", role: "group", "aria-label": "Squid or stand-up" }, sides.map(([r, label]) => el("label", {}, r, el("span", {}, label)))), costField, totalField, top), cardRow.node, streakRow.node, colourRow.node, flipRow.node, link("Bomb pots, double boards and the bank", () => { home(); openAdvanced(); deal.scrollIntoView({ block: "center" }); line.bomb.node.focus({ preventScroll: true }); })]],
    buyin: ["Buy-in", ["buy_min", "buy_max", "match"], buys.nodes],
    ofc: ["What a point is worth", ["ofc_point"], [field("A point is worth", point, "Empty: it goes with the stakes. The button may take another value for its hand.")], true],
    name: ["Table name", ["title"], [field("Table name", title)], true],
  };
  const parts = Object.fromEntries(Object.entries(PAGES).map(([id, [, , nodes]]) => [id, el("div", { hidden: true }, nodes)]));
  const error = el("p", { class: "error", role: "alert" }), save = el("button", { class: "btn white wide", disabled: true }, "Save");
  let dirty = false, shown = "", before = {}, page = null, saving = false;
  const form = el("form", { id: "set-form", novalidate: true, oninput: () => { dirty = true; error.textContent = ""; still(); } }, Object.values(parts), error, el("p", { class: "note" }, "Changes start with the next hand."), el("div", { class: "saves" }, save));

  /** Everything on the form, in the unit it asks for. */
  function fields() {
    const t = coming(now()), chosen = games.games;
    const [card, row3, each, line, rakeCap] = [named, streak, cost, credit, rakeMost].map((x) => (x.value.trim() ? amount(x.value) : 0)), limits = buys.value;
    return { title: title.value.trim(), games: [...t.games.filter((g) => chosen.includes(g)), ...chosen.filter((g) => !t.games.includes(g))], rotate_every: whole(every.value), choice: games.choice, draw: games.draw, even: games.even,
      bomb: games.choice === "off" ? games.bomb || 0 : games.bomb, house: games.house, ofc_point: point.value.trim() ? amount(point.value) : 0, credit: line, ...limits, bounty_card: cardRow.on.checked ? card : 0, hot_streak: streakRow.on.checked ? row3 : 0, red_black: colourRow.on.checked, red_black_amount: colour.value.trim() ? amount(colour.value) : 0, flips: flipRow.on.checked, side: side(), side_amount: each, squids: side() === "stand" ? 0 : total.value, rake: rake.value, rake_cap: rakeCap,
      act_seconds: act.value, pick_seconds: picking.value, bank_seconds: bank.value, bank_hands: refill.value, stakes: { ...t.stakes, small_blind: amount(small.value), big_blind: amount(big.value) } };
  }
  function wrong(id, f) {
    const { small_blind: sb, big_blind: bb } = f.stakes;
    const slow = id === "time" && (act.wrong || !pickField.hidden && picking.wrong || (act.value === null ? "" : bank.wrong)); // the bank has no field without a limit
    if (slow) return slow;
    if (id === "blinds" && Number.isNaN(sb + bb) || PAGES[id][1].some((k) => Number.isNaN(f[k]) && !["rotate_every", "bomb"].includes(k))) return chipsSay();
    if (id === "blinds" && (!(sb > 0) || !(bb >= sb))) return "The small blind cannot be bigger than the big blind.";
    if (id === "extras" && (f.side !== "off" && !f.side_amount || cardRow.on.checked && !f.bounty_card || streakRow.on.checked && !f.hot_streak)) return "Type how many chips it costs, or turn it off.";
    if (id === "buyin" && buys.wrong) return buys.wrong;
    if (["who", "bomb"].includes(id) && games.wrong) return games.wrong;
    if (id === "who" && !(f.rotate_every >= 1 && f.rotate_every <= 100)) return "The game can change every 1 to 100 hands.";
    if (id === "name" && !f.title) return "Type a name for the table.";
    return "";
  }
  /** What to send, or what is wrong as text. */
  function read(id) {
    const table = now().table.cents, more = toCents();
    if (more && tight()) return WHY.cents_late;
    setCents(more || table);
    try {
      const f = fields(), bad = wrong(id, f), keys = PAGES[id][1];
      if (bad) return bad;
      // A table that gets cents now: what this page shows is in hundredths, and the blinds must come with it.
      return more ? { ...Object.fromEntries(keys.map((k) => [k, f[k]])), stakes: f.stakes, cents: true } : changed(before, f, keys);
    } finally { setCents(table); }
  }
  function fill() {
    const t = coming(now());
    title.value = t.title;
    for (const x of [small, big, named, streak, colour, cost, credit, rakeMost, point, ...buys.inputs]) x.inputMode = "decimal";
    small.value = num(t.stakes.small_blind); big.value = num(t.stakes.big_blind);
    every.value = t.rotate_every;
    for (const [x, n] of [[credit, t.credit], [named, t.bounty_card], [streak, t.hot_streak], [colour, t.red_black_amount === onePick(t) ? 0 : t.red_black_amount], [cost, t.side_amount], [rakeMost, t.rake_cap], [point, t.ofc_point === halfBlind(t) ? 0 : t.ofc_point]]) x.value = n ? num(n) : "";
    point.placeholder = num(halfBlind(t)); colour.placeholder = num(onePick(t));
    cardRow.on.checked = !!t.bounty_card; streakRow.on.checked = !!t.hot_streak; colourRow.on.checked = !!t.red_black; flipRow.on.checked = t.flips;
    buys.set(t);
    rake.value = t.rake || 0;
    for (const [r] of sides) r.checked = r.value === t.side;
    totals.splice(0, Infinity, [0, "Auto: two more than players"], ...Array.from({ length: 2 * here() + 2 }, (_, i) => [here() - 1 + i, String(here() - 1 + i)]));
    total.value = t.squids || 0;
    act.value = t.act_seconds; picking.value = t.pick_seconds; bank.value = t.bank_seconds; refill.value = t.bank_hands;
    games.set(t.games, t.choice, t.bomb, t.double, t.house, t.draw, t.even);
    dirty = false;
    error.textContent = "";
    still();
    before = fields();
  }
  function still() {
    const table = now().table.cents, more = toCents();
    usual.tidy(tight()); noCents.hidden = !tight(); newCents.hidden = tight() || !more;
    bankField.hidden = act.value === null; pickField.hidden = !dealersChoice(coming(now())); refillField.hidden = act.value === null || !bank.value;
    rakeField.hidden = !rake.value;
    for (const x of [cardRow, streakRow, flipRow]) x.tidy();
    buys.tidy();
    costField.hidden = side() === "off"; totalField.hidden = side() !== "squid";
    setCents(more || table);
    const each = amount(cost.value), n = here(), auto = side() !== "squid" || !total.value, most = each * (!auto ? total.value : side() === "squid" ? n + AUTO : n - 1), me = now().you, over = me.limit ? (now().ledger.find((x) => x.person === me.id)?.bought_in || 0) + most - me.limit : 0;
    const playing = now().round, kept = !playing ? "" : waitsRound(now()) ? `This is for after the round. Until then it is ${playing.kind === "squid" ? "Squid" : "Stand-up"}, ${num(playing.amount)}.` : "A change here waits until this round is paid.";
    text(top, [side() === "off" ? "" : `${side() === "squid" ? "Win more than half of the main pot to get the squid" : "Win the biggest share of the main pot to sit down"}.` + (!(each > 0) ? "" : ` At most ${num(most)} each${auto ? ` with ${n} players` : ""}, from the stack first, then the bankroll.${over > 0 ? ` For you that can be ${num(over)} over your own limit.` : ""}`), kept].filter(Boolean).join(" ")); top.hidden = !top.textContent;
    setCents(table);
    text(costField.firstChild, side() === "squid" ? "Per squid, from everybody without one" : "To each player, from the last one standing");
    games.tidy(); everyField.hidden = games.games.length < 2 || dealersChoice(games);
    save.disabled = !dirty || saving;
    for (const x of links) x.hidden = dirty;
    back.lastChild.data = dirty ? "Cancel" : "Back";
  }
  form.onsubmit = async (e) => {
    e?.preventDefault();
    if (saving || !dirty) return;
    const f = read(page);
    if (typeof f === "string") return void (error.textContent = f);
    if (!Object.keys(f).length) return home(); // typed and put back
    saving = save.disabled = true;
    try {
      await send("settings", f);
      saving = dirty = false;
      said(f);
      home();
    } catch (err) {
      saving = false;
      if (err.message !== "closed" && err.message !== "stale") error.textContent = why(err);
      still();
    }
  };
  // The usual blinds need no Save. Those that would give the table cents do: that cannot be taken back.
  usual.node.addEventListener("click", (e) => { if (e.target.closest("button") && !toCents()) form.onsubmit(); });

  // ----- the lines of the host -----
  const play = button("", (e) => cmd(now().table.status === "playing" ? "pause" : "start")(e), "btn wide");
  const lastOn = (s) => !!s.last_round && !s.last_round.over;
  const round = button("", (e) => cmd("last_round", { on: !lastOn(now()) })(e), "btn wide"), end = button("", (e) => (now().done ? cmd("finish", { on: false })(e) : now().you.can.includes("close") ? closeHere(send, now()) : askEnd(send, now())), "btn wide"), ends = el("div", { class: "pair" }, round, end), controls = el("div", {}, play, ends);
  const line = Object.fromEntries(Object.entries(PAGES).map(([id, [label]]) => [id, row(label, () => open(id))]));
  line.games = row("Games tonight", () => go("games", true));
  /** One key of the settings as a switch. `sure`: a question first, before it goes off. */
  const flip = (key, sure) => {
    const [label, on, off] = SWITCHES[key], f = flick(label, async (yes, input) => {
      if (!yes && sure?.()) { input.checked = true; return; }
      if (await run(send("settings", { [key]: yes ? on : off }), input)) said();
      update(now());
    });
    return { ...f, on, label };
  };
  const switches = Object.fromEntries(Object.keys(SWITCHES).map((key) => [key, flip(key, key === "watch" ? () => now().watchers.length > 0 && ask({ title: "Send away who is watching?", ok: "Send away", danger: true,
    body: `${now().watchers.map((w) => w.name).join(", ")} would have to go.`, onOk: async () => { await send("settings", { watch: false }); said(); } }) : undefined)]));
  const lock = flick("Lock the table", async (on, input) => { await run(send("lock", { locked: on }), input); update(now()); });
  // Settings with a few words to choose from, from any version of the server that has them: {key: [label, [value, word]...]}
  const modes = Object.fromEntries(Object.entries(MENUS).map(([key, [label, ...values]]) => {
    const small = el("small"), pick = menu(values, (n) => `After ${n} orbits`);
    pick.node.onchange = async () => { if (await run(send("settings", { [key]: pick.value }), pick.node)) said(); update(now()); };
    return [key, { label, pick: pick.node, node: el("label", { class: "set" }, el("b", {}, label, small), pick.node), values, set(v, more) { pick.value = v; text(small, more); } }];
  }));
  modes.bomb_dice.node.title = "Bomb pots where everybody's die says how many big blinds they put in, how many cards they get, or both.";
  modes.peel.node.title = "When all are in, a player bends the last card up slowly, if it can still win somebody everything. Big pots: 60 big blinds or more. In baccarat the biggest bet on a side turns its cards.";
  switches.pay_to_see.node.title = "When two are left, one can offer chips to see a card. The other may say no.";
  /** What every setting that a preset can change is called, and what it is set to. */
  const titles = (t) => {
    const w = says(t, Object.keys(GAMES).length, shortName), one = (id) => [PAGES[id][0], w[id]];
    return { games: ["Games tonight", w.games], choice: one("who"), bomb: one("bomb"), side: ["Squid or stand-up", w.side], bounty_card: ["Bounty card", w.card], hot_streak: ["Hot streak", w.streak], red_black: ["Red or black", w.colours], flips: ["Flips", t.flips ? "On" : "Off"], match: ["Match the stack", t.match ? "On" : "Off"],
      ...Object.fromEntries(Object.entries(switches).map(([k, x]) => [k, [x.label, t[k] === x.on ? "On" : "Off"]])),
      ...Object.fromEntries(Object.entries(modes).map(([k, m]) => [k, [m.label, m.values.find(([v]) => v === t[k])?.[1]]])) };
  };
  let lines;
  const kinds = kindRows(titles, async (change) => { await send("settings", change); kept.clear(); said(); }, () => { openAdvanced(); advanced.scrollIntoView({ block: "start" }); });
  // Blinds, Buy-in and Time to act are always there. Under them stands what counts at this table; with "Advanced" open that is in its place in the whole list, so that nothing is there twice.
  const first = block(line.blinds, line.buyin, line.time), deal = el("h3", {}, "The deal"), advanced = el("details", { class: "advanced", ontoggle: () => arrange() }, el("summary", { onclick: (e) => { const top = e.currentTarget; arrange(!advanced.open); requestAnimationFrame(() => { if (advanced.open) top.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }); } }, "Advanced"), // what it opens is below the fold
    block(line.games, line.extras),
    el("h3", {}, "Chips"), block(line.credit, line.rake),
    deal, block(modes.build, line.who, line.bomb, modes.bomb_dice, switches.double, switches.straddle),
    el("h3", {}, "The bank"), block(switches.house, modes.house_wait, switches.side_bets),
    el("h3", {}, "Open-face"), block(modes.ofc, line.ofc, switches.ofc_jokers, switches.openface),
    el("h3", {}, "Craps"), block(switches.craps),
    el("h3", {}, "All in and showdown"), block(switches.run_twice, modes.peel, switches.roll, switches.sweat, switches.pay_to_see),
    el("h3", {}, "Table and people"), block(line.name, lock, switches.watch, switches.throws));
  const hostLines = el("div", {}, controls, lines = el("div", {}, kinds.node, first, advanced));
  const ROW = Object.fromEntries(LINES.map((k) => [k, (k === "lock" ? lock : modes[k] || switches[k] || line[k]).node])), PLACE = Object.fromEntries(LINES.map((k) => { const at = document.createComment(""); ROW[k].before(at); return [k, at]; }));
  let lent = []; // the lines that are away from the list during a visit, see visit()
  const kept = new Set(); // what was there since the settings were opened stays until they are closed: a switch does not go away under the finger
  function arrange(open = advanced.open) {
    if (lent.length || !now()) return;
    const t = coming(now());
    if (open) kept.clear();
    for (const k of relevant(t, kinds.differs(t))) kept.add(k);
    const want = open ? [] : LINES.filter((k) => kept.has(k)), there = [...first.children].slice(3);
    if (want.length === there.length && want.every((k, i) => ROW[k] === there[i])) return;
    for (const k of LINES) if (!want.includes(k) && ROW[k].parentNode === first) PLACE[k].after(ROW[k]);
    first.append(...want.map((k) => ROW[k]));
  }
  const openAdvanced = () => { arrange(true); advanced.open = true; };
  // A co-host lets people in and answers for chips; the flips are theirs too. Nothing else is shown to them.
  const flipOn = button("Start a flip", () => askFlip(send, now), "btn wide"), seats = row("Asking for a seat", () => go("players")), chips = row("Asking for chips", () => go("ledger"));
  const helper = el("div", {}, flipOn, block(seats, chips), el("p", { class: "note" }, "")), helps = helper.lastChild;

  // ----- your own lines -----
  const stand = button("", (e) => cmd(now().table.status === "playing" ? "pause" : "start")(e), "btn wide"); // who may pause while the host is away
  const heir = button("Take over as host", () => ask({ title: "Take over as host?", ok: "Take over", body: `${[...now().people, ...now().watchers].find((p) => p.id === now().table.host)?.name || "The host"} has not been here for a day. You get the host's tools, and only you can give them back.`, onOk: () => send("take_host") }), "btn wide");
  const ahead = row("Your next game", () => askPick(send, now)), runsLine = row("Run it twice", () => open("runs")), runs = runsRow(send, now);
  const topUp = topUpPage(send, now, () => home()), topLine = row("Top up by itself", () => open("topup"));
  const under = flick("Straddle when I can", async (on, input) => { await run(send("straddle", { on }), input); update(now()); });
  under.node.title = "Twice the big blind when you are left of it, and you act last before the flop.";
  const bends = flick("Always peel the river", (on) => setLook("peel", on ? "always" : "ask"));
  bends.node.title = "When all are in, you bend the last card up slowly for the table.";
  const sit = flick("Sit out from the next hand", async (on, input) => { await run(send(on ? "sit_out" : "sit_in"), input); update(now()); });
  const look = row("Appearance", () => open("look")), unit = flick("Amounts in big blinds", (on) => setLook("unit", on ? "bb" : "chips"));
  const talk = flick("Messages and emotes at the seats", (on) => setLook("talk", on)), things = flick("Things people throw", (on) => setLook("throws", on)), sound = flick("Sound", (on) => setLook("mute", !on)), moods = flick("Emote sounds", (on) => setLook("moods", on));
  const mine = pic(null), myPic = el("button", { type: "button", class: "set go", onclick: () => askPicture(send, now) }, el("b", {}, "Your picture"), mine);
  const vol = el("input", { type: "range", class: "vol", min: 0, max: 1, step: .05, "aria-label": "Volume", oninput: (e) => setLook("vol", +e.target.value), onchange: () => snd.call() }), volume = el("div", { class: "set" }, el("b", {}, "Volume"), vol);
  const bets = betsPage(), betsLine = row("Bet buttons", () => open("bets")), oddsPick = menu([["ev", "Chips (EV)"], ["pct", "Percent"], ["off", "Nothing"]]), odds = el("label", { class: "set" }, el("b", {}, "When all in, show"), oddsPick.node);
  oddsPick.node.onchange = () => setLook("odds", oddsPick.value);
  const left = flick("Buttons for the left hand", (on) => setLook("left", on)), tells = flick("Notice when it is your turn", async (on) => { setLook("notify", on && await allowNotify()); if (on && !cfg.notify) toast("The browser does not allow it. You can change that in its settings for this page."); });
  const usage = flick("Share how I use the page", (on) => setLook("usage", on));
  const keysRow = row("Keys", () => keysOpen(), "keysrow"), move = row("Move to another device", () => askMove(send, now)), pin = row("", () => askPin(send, now())), whatsNew = row("What\u2019s new", () => showNews(now(), send)), leave = row("", () => askLeave(send, now()), "red");
  const playing = [el("h3", {}, "Playing"), block(ahead, runsLine, bends, under, topLine, sit)];
  const yours = el("div", {}, stand, heir, playing, el("h3", {}, "What you see and hear"), block(look, unit, betsLine, odds, left, talk, things, keysRow), el("h3", {}, "Sound and notices"), block(sound, volume, moods, tells), el("h3", {}, "Your seat"), block(myPic, move, pin, whatsNew, leave), el("h3", {}, "Privacy"), block(usage));
  const looks = appearance(el);
  // From the Games tab: one setting of the list by itself, or its page, and Back leads there again.
  const alone = el("div", { class: "block" }), ALONE = { bomb_dice: ["Dice bombs", modes.bomb_dice], double: ["Double board", switches.double], house: ["The bank", switches.house, modes.house_wait, switches.side_bets], straddle: ["Straddles", switches.straddle] };
  const PAGE_OF = { bomb: "bomb", rake: "rake", ofc: "ofc" }, IN_EXTRAS = { squid: "side", stand: "side", card: cardRow, streak: streakRow, red_black: colourRow, flips: flipRow };
  let visitor = null; // where a visit goes back to
  const giveBack = () => { for (const [n, place] of lent) place.replaceWith(n); lent = []; };
  function visit(what, leave) {
    if (parts[page] && dirty) return; // something typed there waits to be saved
    if (page) home();
    if (ALONE[what]) {
      const [name, ...rows] = ALONE[what];
      open("one");
      text(pageTitle, name);
      lent = rows.map(({ node: n }) => { const place = document.createComment(""); n.replaceWith(place); return [n, place]; });
      alone.replaceChildren(...lent.map(([n]) => n));
    } else {
      open(PAGE_OF[what] || "extras");
      const at = IN_EXTRAS[what] && (IN_EXTRAS[what].node || parts.extras.querySelector(".extra"));
      if (at) { at.scrollIntoView({ block: "nearest" }); }
    }
    visitor = leave;
  }
  const lookNode = el("div", { id: "set-look" }, looks.node), OWN = { look: ["Appearance", lookNode], runs: ["Run it twice", runs.node], topup: ["Top up by itself", topUp.node], bets: ["Bet buttons", bets.node], one: ["", alone] };

  // ----- which of it is there -----
  const sections = { you: el("section", { id: "set-you" }, yours), host: el("section", { id: "set-host" }, hostLines, helper) };
  let part = "you", role = null; // role: "host", "cohost" or "" for everybody else
  const heads = Object.entries({ you: "You", host: "Host" }).map(([id, label]) => {
    sections[id].setAttribute("role", "tabpanel");
    return el("button", { type: "button", role: "tab", "aria-controls": `set-${id}`, onclick: () => { part = id; show(); (node.closest(".view") || node).scrollTop = 0; } }, label);
  });
  const bar = el("div", { class: "sections", role: "tablist", "aria-label": "Settings" }, heads);
  const back = button("", () => home(), "goback"), pageTitle = el("h2", { tabindex: -1 }), pageHead = el("div", { class: "pagehead" }, back, pageTitle);
  back.append(document.createTextNode("Back"));
  const pageNode = el("div", { class: "page" }, pageHead, ...Object.values(OWN).map(([, n]) => n), form), node = el("div", {}, bar, ...Object.values(sections), pageNode);

  function show() {
    if (part === "host" && !role) part = "you";
    bar.hidden = !role || !!page;
    pageNode.hidden = !page;
    seen("page", page);
    [["you", heads[0]], ["host", heads[1]]].forEach(([id, h]) => { h.setAttribute("aria-selected", String(id === part)); sections[id].hidden = !!page || id !== part; });
    form.hidden = !parts[page];
    for (const id in parts) parts[id].hidden = id !== page;
    for (const [id, [, n]] of Object.entries(OWN)) n.hidden = id !== page;
    paint();
  }
  let from = null, depth = 0; // the line that opened the page, and how far down the list was
  function open(id) {
    const view = node.closest(".view") || node;
    if (!page) { from = document.activeElement; depth = view.scrollTop; }
    page = id;
    if (OWN[id] && id !== "one") part = "you";
    text(pageTitle, (PAGES[id] || OWN[id])[0]);
    if (PAGES[id]) {
      if (id === "who" || id === "bomb") (id === "who" ? parts.who.firstChild : parts.bomb).append(bombField); // random games and dealer's choice are set together with their bombs
      fill();
    } else { if (id === "topup") topUp.set(now()); dirty = false; back.lastChild.data = "Back"; }
    show();
    view.scrollTop = 0;
    const first = PAGES[id]?.[3] && matchMedia("(hover:hover)").matches && parts[id].querySelector("input");
    (first || pageTitle).focus({ preventScroll: true });
    if (first) first.select();
  }
  function home() {
    if (!page) return;
    page = null;
    dirty = false;
    giveBack();
    const leave = visitor;
    visitor = null;
    show();
    if (now()) update(now());
    (node.closest(".view") || node).scrollTop = depth;
    if (leave) return leave();
    if (node.closest(".view") && !node.closest("[hidden]")) from?.focus?.({ preventScroll: true });
  }
  function paint() {
    unit.set(cfg.unit === "bb"); talk.set(cfg.talk); things.set(cfg.throws); sound.set(!cfg.mute); bends.set(cfg.peel === "always");
    vol.value = cfg.vol; volume.hidden = cfg.mute; moods.set(cfg.moods); moods.node.hidden = cfg.mute || !cfg.talk;
    betsLine.set(bets.says()); bets.paint(); oddsPick.value = cfg.odds; left.set(cfg.left); left.node.hidden = innerWidth >= 900;
    tells.set(cfg.notify, "Only when this page is not in sight."); tells.node.hidden = !canNotify();
    usage.set(cfg.usage, "Presses, times, errors and kind of screen, for 60 days. Never cards, chat, names or amounts.");
    if (page === "look") looks.paint();
  }
  const grey = (x, off, why, value) => { x.node.classList.toggle("barred", off); (x.input || x.pick || x.node).disabled = off; if (off) x.set(value, why); };
  function update(s) {
    const can = (c) => s.you.can.includes(c), t = coming(s), practice = !!s.table.practice, was = role;
    role = s.table.host === s.you.id ? "host" : s.table.cohost === s.you.id ? "cohost" : "";
    if (role !== was) {
      if (was === null && role === "host") part = "host"; // what a host opens this for
      if ((parts[page] || page === "one") && role !== "host") { visitor = null; home(); }
      show();
    }
    // Yours
    stand.hidden = !!role || !can("start") || s.table.status === "waiting";
    heir.hidden = !can("take_host");
    text(stand, s.table.status === "paused" ? "Resume" : "Pause after this hand");
    const next = s.you.pick;
    ahead.node.hidden = !canPick(s);
    ahead.set(next ? `${next.always ? "Always " : ""}${shortName(next.game, next.double)}${next.bomb === "dice" ? ", dice bomb" : next.bomb ? ", bomb" : ""}` : "Ask me");
    runsLine.node.hidden = s.table.run_twice === "off" || !can("runs");
    runsLine.set(RUNS.find(([v]) => v === (s.you.runs || "ask"))[1]);
    runs.update(s);
    topLine.node.hidden = !can("top_up");
    topLine.set(topUp.says(s));
    under.node.hidden = !s.table.straddle || !can("straddle");
    under.set(!!s.you.straddle);
    bends.node.hidden = s.table.peel === "off" || !!s.you.watching;
    sit.node.hidden = !can("sit_out");
    sit.set(!!myself(s)?.sitting_out);
    playing[0].hidden = playing[1].hidden = [...playing[1].children].every((x) => x.hidden);
    things.node.hidden = !s.table.throws;
    myPic.hidden = !s.table.throws || !can("picture");
    if (myself(s)) setPic(mine, picOf(myself(s))); // who only watches has no place among the people
    leave.node.hidden = !can("leave");
    move.node.hidden = !can("move");
    pin.node.hidden = !can("set_pin") || practice;
    text(pin.node.firstChild.firstChild, s.you.has_pin ? "Change your PIN" : "Set a PIN");
    text(leave.node.firstChild.firstChild, s.you.watching && !role ? "Stop watching" : "Leave table");
    if (!role) return;
    // The host's
    hostLines.hidden = role !== "host";
    helper.hidden = role !== "cohost";
    if (role === "cohost") {
      const asks = (s.requests || []).filter((r) => !r.replaces).length, wants = openRebuys(s).length + openBankrolls(s).length;
      text(helps, `You can let people in${can("flip_start") ? ", give them chips they ask for, and start flips" : " and give them chips they ask for"}.`);
      flipOn.hidden = !can("flip_start") || !!s.flip || !!s.flip_next;
      seats.set(asks ? String(asks) : "Nobody");
      chips.set(wants ? String(wants) : "Nobody");
      return;
    }
    text(play, { waiting: "Start the game", playing: "Pause after this hand", paused: "Resume" }[s.table.status]);
    round.hidden = practice || s.table.status === "waiting" || !!s.last_round?.over || !!s.done;
    end.hidden = !can("finish") || practice;
    ends.hidden = round.hidden && end.hidden;
    text(end, isOver(s) ? "Open the game again" : s.done ? "Let the game go on" : can("close") ? "Close the table" : "End the game");
    play.hidden = lines.hidden = isOver(s); // nothing of it counts any more
    text(round, lastOn(s) ? "Take it back" : "Last round");
    round.setAttribute("aria-label", lastOn(s) ? "Take the last round back" : "Last round");
    const words = says(t, Object.keys(GAMES).length, shortName), LATER = "Starts with the next hand";
    for (const [id, [, keys]] of Object.entries(PAGES)) line[id].set(words[id], waits(s, id === "who" ? keys.filter((k) => !line[k] && !switches[k]) : keys) ? keys.includes("side") && waitsRound(s) ? "Starts after this round" : LATER : id === "credit" ? "Rebuys without asking you" : "");
    const two = t.games.filter(doubles), one = t.games.filter((g) => !doubles(g)).map((g) => shortName(g)), dealer = dealersChoice(t);
    const about = { double: dealer ? "The button may ask for it. Half the pot on each" : `Half the pot on each${one.length ? `. Not in ${one.join(" or ")}` : ""}`, house: "The button may be the bank and sets the max bet", ofc_jokers: "Each is the best card for its row", openface: "From the bankroll, in a tab of its own", side_bets: "On pairs and the like", run_twice: "Asks when players are all in",
      roll: "Who faces a bet on the river may open everybody's hand and let a number decide. Nobody is asked.", watch: "You approve each of them. They see only open cards." };
    for (const [k, x] of Object.entries(switches)) x.set(t[k] === x.on, waits(s, [k]) ? LATER : about[k]);
    for (const [k, m] of Object.entries(modes)) { if (!(m.node.hidden = !(k in t))) m.set(t[k], waits(s, [k]) ? LATER : k === "ofc" ? t.ofc === "on" && !dealer ? "Only with dealer\u2019s choice" : "For 2 or 3 players" : ""); }
    kinds.update(t, !!s.round, () => arrange());
    // What the way of picking the next game leaves no room for stays where it was, grey, and says what it needs.
    const bombs = dealer || t.choice === "random" && t.draw !== "game", BOMB = "Only with dealer\u2019s choice or random bombs";
    grey(line.bomb, !bombs, BOMB);
    modes.bomb_dice.node.hidden ||= bombs && !t.bomb;
    grey(modes.bomb_dice, !bombs, BOMB, "off");
    switches.double.node.hidden = !two.length;
    grey(switches.double, t.choice === "random", "Only with dealer\u2019s choice or in order", false);
    grey(switches.house, !dealer, "Only with dealer\u2019s choice", false);
    modes.house_wait.node.hidden ||= switches.side_bets.node.hidden = !dealer || !t.house;
    line.ofc.node.hidden = switches.ofc_jokers.node.hidden = t.ofc === "off";
    line.games.set(words.games, waits(s, ["games"]) ? LATER : "");
    line.name.node.hidden = switches.watch.node.hidden = line.rake.node.hidden = lock.node.hidden = practice;
    lock.set(s.table.locked, s.table.locked ? "Nobody new can ask for a seat" : "Anyone with the link can ask for a seat");
    arrange();
    const key = JSON.stringify(t);
    if (key !== shown && parts[page] && !dirty && !saving) fill(); // changed on another page meanwhile
    shown = key;
  }
  show();
  return {
    node, update,
    /** The page that is open, or the part. */
    get at() { return page || part; },
    open,
    /** The panel is opened anew: from the top, unless something typed there waits to be saved. */
    fresh() { if (page && !dirty) { visitor = null; home(); } kept.clear(); if (role === "host") arrange(); },
    /** From another tab: to the setting of something that is on, by its key in extras.js. `leave()`: back there. */
    visit,
    destroy: onLook(paint),
  };
}
