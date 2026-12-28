// Dealer's choice: whoever gets the button picks the mode, and bomb or no bomb when the host allows it. The others read who is choosing, then what it became.
import { RANDOM, button, canDouble as doubles, crowded, el, gameName, icon, onPhones, run, shortName } from "./panel.js";
import { REUSED, entries, pressed, ready, remember, runsOut } from "./families.js";
import { amount, keys, line as written, num } from "./money.js";
import { showRules } from "./rules.js";
import { snd } from "./sound.js";

const READ = 2500; // the result of the hand before stays readable this long
const HURRY = 12; // seconds left: ask anyway
const CHOSE = / chose | did not choose, so |^Random game: /;
const DRAWN = /^(.* chose a r|R)andom game: /; // with random games for everybody no name comes with it
/** What was drawn, short enough for two lines on a phone: under them are your own cards. The log has the full name. */
const short = (text, games) => {
  const [name, ...more] = text.replace(DRAWN, "").split(", "), id = games.find((g) => gameName(g) === name), as = id && name.length > 20 ? shortName(id) : name;
  return more.length ? [as, more.includes("double board") && "two boards", more.includes("bomb pot") && "bomb"].filter(Boolean).join(", ") : `Random game: ${as}`;
};
const REEL = [50, 55, 60, 70, 80, 95, 115, 140, 165]; // a random game: how long each name stands before the one that was drawn. All of it fits in DRAW of poker/table.py
/** "+0.1 to 0.9", or "0" when it is nothing, or a gain or a loss by where the bets are. show: a number as text. */
const range = (a, b, show) => { const [x, y] = [a, b].map(show); return a < 0 || +y === 0 ? "0" : +x === 0 ? `0 to +${y}` : x === y ? `+${x}` : `+${x} to ${y}`; };
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** now(): the server's time. done(): a random game is there to read. table: {choose, highlight, note, busy}, see the end of table.js. */
export function mountChoose(table, { send, now, done = () => {} }) {
  const root = el("section", { class: "question", "aria-label": "Pick the game", hidden: true });
  table.choose?.append(root);
  let state = null, asked = 0, free = 0, ticker = 0, game = "", bomb = false, double = false, most = 0, said = null, second = 0, lit = 0, reel = 0;
  const canDouble = () => state.choosing.double && doubles(game, state.choosing.games);
  const left = el("span", { class: "left" }), every = el("input", { type: "checkbox" }); // from now on without asking; the game's name at the top changes it
  const modes = el("div", { role: "group", "aria-label": "Mode" }), cards = el("div", { class: "cards", role: "group", "aria-label": "Which kind" }), bombs = el("div", { class: "bombs", role: "group", "aria-label": "Bomb pot and boards" });
  // Or be the bank for a round, see house.js. Then `game` is one of those, and `most` the max bet for each player.
  const banks = el("div", { class: "banks", role: "group", "aria-label": "Be the bank" }), caps = el("div", { class: "caps", role: "group", "aria-label": "Max bet for each player" });
  const other = el("input", { type: "text", autocomplete: "off", maxlength: 10, placeholder: "Other", "aria-label": "Another max bet", oninput: () => { most = amount(other.value) || 0; draw(false); } });
  const house = () => state?.choosing?.house, bank = () => !!house()?.games.includes(game) && !house().wait, fit = () => (game === "blackjack" ? most - most % 2 : most); // half of a blackjack bet must be payable
  const ev = el("small", { class: "ev", role: "status" }); // what being the bank is worth on average: no gift
  const deal = button("Deal", () => bank() ? run(send("house_open", { game, max_bet: fit() }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That cannot be dealt now. Pick another max bet or game.", bank_wait: "You were the bank a short while ago. Pick another game." }) : run(send("choose_game", { game, ...(bomb && { bomb }), ...(double && canDouble() && { double }), ...(every.checked && { always: true }) }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That mode cannot be dealt now. Pick another." }), "btn deal");
  const random = el("button", { type: "button", class: "random", title: "Any of these games, drawn just before the deal", onclick: () => pick(RANDOM) }, "Random", el("kbd", {}, "R")); // up here: one more in the grid is one more row on a phone
  const note = el("small", { role: "status" }); // on a phone it stands in the place of the title, so nothing moves
  root.replaceChildren(el("p", {}, el("b", {}, el("i", {}, "Your button. "), "Pick the game"), note, random, button("Rules", () => showRules([...state.choosing.games, ...(house()?.games || [])], game === RANDOM ? state.table.game : game, !!state.choosing.bomb, state.table.straddle, state.table), "link"), el("label", { class: "check", title: "Deal this whenever you get the button. The game's name at the top changes it." }, every, "Every time"), left), modes, cards, banks, caps, ev, bombs, deal);

  const mark = (b, on) => { if (on && onPhones(state)) { b.classList.add("small"); b.append(icon("phone")); b.title = `${b.title ? `${b.title}. ` : ""}Small on phones`; } return b; };
  const choice = (label, key, on, pick) => el("button", { type: "button", "aria-pressed": String(on), onclick: pick }, label, key && el("kbd", {}, key));
  const pick = (id) => { game = id; remember(id); draw(); };
  const open = () => entries(state.choosing.games).find((e) => e.games.includes(game)) || { games: [], sizes: [], what: "" }; // the entry of the game that is on, if it is one
  function draw(fresh = true) {
    const c = state.choosing, h = house(), own = bank(), all = entries(c.games), { sizes, what } = own ? { sizes: [] } : open();
    root.classList.toggle("many", all.length > 4);
    root.classList.toggle("both", Boolean(c.bomb && c.double));
    root.classList.toggle("house", !!h);
    root.classList.toggle("bank", own);
    // On a phone all rows are full ones where the number allows it.
    const even = (...by) => by.find((n) => all.length % n === 0) || 0, narrow = even(4, 3), wide = even(6, 4, 5);
    modes.className = [narrow && "narrow", wide && "wide"].filter(Boolean).join(" ");
    modes.style.setProperty("--narrow", narrow);
    modes.style.setProperty("--wide", wide);
    modes.hidden = c.games.length < 2 && !h;
    random.hidden = c.games.length < 2;
    random.setAttribute("aria-pressed", String(game === RANDOM));
    modes.replaceChildren(el("span", {}, "Mode"), ...all.map((e, i) => mark(Object.assign(choice(e.name, i < 9 && String(i + 1), e.games.includes(game), () => pick(pressed(e, game))), { title: e.title }), e.games.some((g) => crowded(g)))));
    cards.hidden = !sizes.length;
    cards.replaceChildren(el("span", {}, what || ""), ...sizes.map(([n, id]) => Object.assign(choice(String(n), "", id === game, () => pick(id)), { title: gameName(id) })), el("kbd", {}, "\u2190 \u2192"));
    every.parentNode.hidden = own;
    bombs.hidden = own || !c.bomb && !c.double;
    bombs.replaceChildren(el("span", {}, c.bomb ? "Bomb" : "Board"), ...(c.bomb ? [choice("No bomb", "", !bomb, () => { bomb = false; draw(); }), choice(`Bomb ${num(c.bomb)}`, "B", bomb, () => { bomb = !bomb; draw(); })] : []),
      ...(c.double ? [mark(Object.assign(choice("Double board", "D", double && canDouble(), () => { double = !double; draw(); }), { disabled: !canDouble(), title: "Two boards, half the pot on each" }), true)] : []));
    const two = double && canDouble();
    note.textContent = own ? "" : runsOut(game, ready(state), two || state.table.run_twice !== "off") ? REUSED : crowded(game, two) ? onPhones(state) : ""; // one of them: the small sign says the other
    note.hidden = !note.textContent;
    banks.hidden = !h;
    caps.hidden = !own;
    if (h) banks.replaceChildren(el("span", {}, "Bank"), ...h.games.map((id, i) => {
      const b = Object.assign(choice(shortName(id), !h.wait && "JK"[i], own && id === game, () => { game = id; draw(); }), { disabled: !!h.wait });
      if (h.wait) b.title = `You were the bank a short while ago. An orbit is once around the table.`;
      else if (h.edge) b.title = "EV: what the bank wins on average, of all bets";
      if (h.wait || h.edge) b.append(el("small", {}, h.wait ? `in ${h.wait} orbit${h.wait > 1 ? "s" : ""}` : `EV ${range(...h.edge[id], (n) => n.toFixed(1))}%`));
      return b;
    }));
    if (own && fresh) {
      other.inputMode = keys();
      caps.replaceChildren(el("span", {}, "Max bet"), ...h.quick.map((n) => choice(num(n), "", n === most, () => { most = n; other.value = ""; draw(); })), other);
    } else if (own) for (const b of caps.querySelectorAll("button")) b.setAttribute("aria-pressed", "false");
    const max = fit(), high = own && h.most[game];
    ev.hidden = !own || !h.edge || !(max >= h.min && max <= high);
    if (!ev.hidden) ev.textContent = `EV about ${range(...h.edge[game], (n) => num(Math.round(n * max * h.others / 100)))} of ${num(max * h.others)}, if all bet the max`;
    deal.disabled = own && !(max >= h.min && max <= high);
    deal.replaceChildren(!own ? "Deal" : max > high ? `Your chips cover up to ${num(high)} each` : max < h.min ? `At least ${num(h.min)}` : `Be the bank, max bet ${num(max)}`, el("kbd", {}, "\u21b5"));
  }
  function tick() {
    const c = state.choosing, t = performance.now(), secs = Math.max(0, Math.ceil((c.deadline - now()) / 1000));
    if (table.busy?.()) free = t + READ;
    if (t < free && secs > HURRY) return;
    left.textContent = secs;
    if (lit !== c.deadline) { lit = c.deadline; table.highlight?.(c.seat, c.deadline); }
    if (c.yours && root.hidden) { draw(); root.hidden = false; snd.turn(); }
    if (!c.yours && secs !== second) table.note?.(`${state.people.find((p) => p.seat === c.seat)?.name || "The button"} is choosing the game. ${secs}`, 1400);
    second = secs;
  }
  /** The names run by and stop at the game that was drawn. */
  function spin(games, text) {
    const all = entries(games), names = all.length > 1 ? all.map((e) => e.name) : games.map((g) => shortName(g));
    let i = 0, name = "";
    const step = () => {
      if (i === REEL.length || document.hidden) return stop(true);
      const others = names.filter((n) => n !== name && (i < REEL.length - 1 || !text.includes(n)));
      table.note?.(name = others[Math.floor(Math.random() * others.length)] || name, 1400); // only the name: one line on every screen
      reel = setTimeout(step, REEL[i++]);
    };
    step();
  }
  /** When it is drawn with the deal, the felt does not name the game before the names have stopped. */
  const veil = () => root.closest(".ptable")?.classList.toggle("drawing", !!reel && !!state?.hand && !state.hand.done);
  function stop(tell) {
    if (!reel) return;
    clearTimeout(reel);
    reel = 0;
    veil();
    if (!tell) return;
    if (said) table.note?.(said.text, said.till - performance.now());
    done();
  }
  const line = (s) => s?.log.findLast((l) => CHOSE.test(l.text));

  return {
    update(next) {
      const was = state, c = next.choosing, old = line(was), news = line(next);
      state = next;
      if (was && news && (news.at !== old?.at || news.text !== old?.text)) {
        const drawn = DRAWN.test(news.text), again = !drawn && was.hand && !was.hand.double && news.text.endsWith(` ${gameName(was.hand.game)}`), // the one that was just played: nothing to tell
          runs = drawn && next.table.games.length > 1 && !calm.matches && !document.hidden && now() - news.at < 3000;
        said = again ? null : { text: drawn ? short(news.text, next.table.games) : written(news), till: performance.now() + (runs ? 3400 : 2600), drawn };
        stop();
        if (runs && said) spin(next.table.games, said.text);
      }
      veil();
      // Dealing clears the felt, so what was chosen is written again after it.
      if (said && !reel && !next.house && performance.now() < said.till && (was.choosing || said.drawn || was.hand?.hand !== next.hand?.hand)) table.note?.(said.text, said.till - performance.now());
      if (said && next.house && !was?.house) { said = null; table.note?.("", 0); } // the round has its own words there
      if (!c) {
        if (asked) table.highlight?.();
        clearInterval(ticker);
        ticker = asked = lit = 0;
        root.hidden = true;
        return;
      }
      if (c.deadline !== asked) { asked = c.deadline; root.hidden = true; game = next.table.game; bomb = double = every.checked = false; most = c.house?.usual || 0; other.value = ""; }
      if (!c.games.includes(game) && game !== RANDOM && !bank()) game = c.games[0];
      if (!c.yours) root.hidden = true;
      if (!root.hidden) draw(document.activeElement !== other);
      ticker ||= setInterval(tick, 200);
      tick();
    },
    /** True when the key belonged to the question. */
    key(e) {
      if (root.hidden) return false;
      const c = state.choosing, k = e.key.toLowerCase();
      if (e.target === other && k !== "enter") return false;
      if (k === "enter" && (e.target === document.body || root.contains(e.target))) deal.click();
      else if (!c.house?.wait && c.house?.games["jk".indexOf(k)]) { game = c.house.games["jk".indexOf(k)]; draw(); }
      else if (k === "r" && !random.hidden) pick(RANDOM);
      else if (k === "b" && c.bomb && !bank()) { bomb = !bomb; draw(); }
      else if (k === "d" && canDouble() && !bank()) { double = !double; draw(); }
      else {
        const e2 = c.games.length > 1 && entries(c.games)[k - 1], e1 = open(), at = e1.games.indexOf(game), n = e1.games.length;
        const step = k === "arrowright" ? 1 : k === "arrowleft" ? -1 : 0;
        if (e2) pick(e2.games.includes(game) ? e2.games[(at + 1) % n] : pressed(e2)); // the same key again: the next number
        else if (step && n > 1) pick(e1.games[(at + step + n) % n]);
        else return false;
      }
      return true;
    },
    drawing: () => !!reel,
    destroy() { stop(); clearInterval(ticker); root.remove(); },
  };
}
