// Dealer's choice: whoever gets the button picks the mode, and bomb or no bomb when the host allows it. The others read who is choosing, then what it became.
import { button, el, gameName, run } from "./panel.js";
import { entries, pressed, remember } from "./families.js";
import { num } from "./money.js";
import { showRules } from "./rules.js";
import { snd } from "./sound.js";

const READ = 2500; // the result of the hand before stays readable this long
const HURRY = 12; // seconds left: ask anyway
const CHOSE = / chose | did not choose, so /;

/** now(): the server's time. table: {choose, highlight, note, busy}, see the end of table.js. */
export function mountChoose(table, { send, now }) {
  const root = el("section", { class: "question", "aria-label": "Pick the game", hidden: true });
  table.choose?.append(root);
  let state = null, asked = 0, free = 0, ticker = 0, game = "", bomb = false, said = null, second = 0, lit = 0;
  const left = el("span", { class: "left" }), every = el("input", { type: "checkbox" }); // from now on without asking; the game's name at the top changes it
  const modes = el("div", { role: "group", "aria-label": "Mode" }), cards = el("div", { class: "cards", role: "group", "aria-label": "Number of cards" }), bombs = el("div", { role: "group", "aria-label": "Bomb pot" });
  const deal = button("Deal", () => run(send("choose_game", { game, ...(bomb && { bomb }), ...(every.checked && { always: true }) }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That mode cannot be dealt now. Pick another." }), "btn deal");
  deal.append(el("kbd", {}, "\u21b5"));
  root.replaceChildren(el("p", {}, el("b", {}, el("i", {}, "Your button. "), "Pick the game"), button("Rules", () => showRules(state.choosing.games, game, !!state.choosing.bomb, state.table.straddle, state.table), "link"), el("label", { class: "check", title: "Deal this whenever you get the button. The game's name at the top changes it." }, every, "Every time"), left), modes, cards, bombs, deal);

  const choice = (label, key, on, pick) => el("button", { type: "button", "aria-pressed": String(on), onclick: pick }, label, key && el("kbd", {}, key));
  const pick = (id) => { game = id; remember(id); draw(); };
  const open = () => entries(state.choosing.games).find((e) => e.games.includes(game)); // the entry of the game that is on
  function draw() {
    const c = state.choosing, all = entries(c.games), { sizes } = open();
    root.classList.toggle("many", all.length > 4);
    modes.hidden = c.games.length < 2;
    modes.replaceChildren(el("span", {}, "Mode"), ...all.map((e, i) => Object.assign(choice(e.name, i < 9 && String(i + 1), e.games.includes(game), () => pick(pressed(e, game))), { title: e.title })));
    cards.hidden = !sizes.length;
    cards.replaceChildren(el("span", {}, "Cards"), ...sizes.map(([n, id]) => Object.assign(choice(String(n), "", id === game, () => pick(id)), { title: gameName(id) })), el("kbd", {}, "\u2190 \u2192"));
    bombs.hidden = !c.bomb;
    if (c.bomb) bombs.replaceChildren(el("span", {}, "Bomb"), choice("No bomb", "", !bomb, () => { bomb = false; draw(); }), choice(`Bomb ${num(c.bomb)}`, "B", bomb, () => { bomb = true; draw(); }));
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
  const line = (s) => s?.log.findLast((l) => CHOSE.test(l.text));

  return {
    update(next) {
      const was = state, c = next.choosing, old = line(was), news = line(next);
      state = next;
      if (was && news && (news.at !== old?.at || news.text !== old?.text)) said = { text: news.text, till: performance.now() + 2600 };
      // Dealing clears the felt, so what was chosen is written again after it.
      if (said && performance.now() < said.till && (was.choosing || was.hand?.hand !== next.hand?.hand)) table.note?.(said.text, said.till - performance.now());
      if (!c) {
        if (asked) table.highlight?.();
        clearInterval(ticker);
        ticker = asked = lit = 0;
        root.hidden = true;
        return;
      }
      if (c.deadline !== asked) { asked = c.deadline; root.hidden = true; game = next.table.game; bomb = every.checked = false; }
      if (!c.games.includes(game)) game = c.games[0];
      if (!c.yours) root.hidden = true;
      if (!root.hidden) draw();
      ticker ||= setInterval(tick, 200);
      tick();
    },
    /** True when the key belonged to the question. */
    key(e) {
      if (root.hidden) return false;
      const c = state.choosing, k = e.key.toLowerCase();
      if (k === "enter" && (e.target === document.body || root.contains(e.target))) deal.click();
      else if (k === "b" && c.bomb) { bomb = !bomb; draw(); }
      else {
        const e2 = c.games.length > 1 && entries(c.games)[k - 1], e1 = open(), at = e1.games.indexOf(game), n = e1.games.length;
        const step = k === "arrowright" ? 1 : k === "arrowleft" ? -1 : 0;
        if (e2) pick(e2.games.includes(game) ? e2.games[(at + 1) % n] : pressed(e2)); // the same key again: the next number
        else if (step && n > 1) pick(e1.games[(at + step + n) % n]);
        else return false;
      }
      return true;
    },
    destroy() { clearInterval(ticker); root.remove(); },
  };
}
