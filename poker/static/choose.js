// Dealer's choice: whoever gets the button picks the mode, and bomb or no bomb when the host allows it. The others read who is choosing, then what it became.
import { RANDOM, bombName, bombSays, button, canDouble as doubles, crowded, el, gameName, nextBomb, onPhones, run, shortName } from "./panel.js";
import { entries, pressed, ready, remember } from "./families.js";
import { askFor, blocked, mayBuild, mountBuilder } from "./builder.js";
import { keyOf, ownOf, recipeOf } from "./mix.js";
import { gameOf } from "./recipes.js";
import { amount, keys, line as written, num } from "./money.js";
import { rulesOf, showRules } from "./rules.js";
import { snd } from "./sound.js";

const READ = 2500; // the result of the hand before stays readable this long. READ in poker/table.py
const SIDES = "poker.sidebets"; // may the others make side bets when you are the bank: as you said the last time
const HURRY = 12; // seconds left: ask anyway
const CHOSE = / chose | did not choose, so |^Random game: /;
const DRAWN = /^(.* chose a r|R)andom game: /; // with random games for everybody no name comes with it
/** What was drawn, short enough for two lines on a phone: under them are your own cards. The log has the full name. */
const short = (text, games) => {
  const [name, ...more] = text.replace(DRAWN, "").split(", "), id = games.find((g) => gameName(g) === name), as = id && name.length > 20 ? shortName(id) : name;
  return more.length ? [as, more.includes("double board") && "two boards", more.includes("bomb pot") && "bomb", more.includes("dice bomb") && "dice bomb"].filter(Boolean).join(", ") : `Random game: ${as}`;
};
/** "Leo chose Tic Tac Bacc ×2": with the names on the felt, so that it stays above your own cards on a phone. */
const brief = (text, games) => {
  const m = text.match(/^(.*? chose )(.*?)(, double board)?(, bomb pot)?$/), id = m && games.find((g) => gameName(g) === m[2]);
  return id ? `${m[1]}${shortName(id, !!m[3])}${m[4] || ""}` : text;
};
const REEL = [50, 55, 60, 70, 80, 95, 115, 140, 165]; // a random game: how long each name stands before the one that was drawn. All of it fits in DRAW of poker/table.py
/** "+0.1 to 0.9", or "0" when it is nothing, or a gain or a loss by where the bets are. show: a number as text. */
const range = (a, b, show) => { const [x, y] = [a, b].map(show); return a < 0 || +y === 0 ? "0" : +x === 0 ? `0 to +${y}` : x === y ? `+${x}` : `+${x} to ${y}`; };
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** now(): the server's time. done(): a random game is there to read. table: {choose, highlight, note, busy}, see the end of table.js. */
export function mountChoose(table, { send, now, done = () => {} }) {
  const root = el("section", { class: "question", "aria-label": "Pick the game", hidden: true });
  table.choose?.append(root);
  let state = null, asked = 0, free = 0, ticker = 0, game = "", bomb = false, double = false, most = 0, said = null, second = 0, lit = 0, reel = 0, told = "", telling = 0, atOnce = false; // atOnce: they pressed Change on their pick ahead, so the menu opens at once
  const canDouble = () => state.choosing.double && (game === RANDOM ? doubles(game, state.choosing.games) : !!gameOf(game)?.double);
  const left = el("span", { class: "left" }), every = el("input", { type: "checkbox" }), sides = el("input", { type: "checkbox", onchange: () => { try { localStorage.setItem(SIDES, sides.checked ? "on" : "off"); } catch { /* storage blocked */ } draw(false); } }); // from now on without asking; the game's name at the top changes it
  const bombs = el("div", { class: "bombs", role: "group", "aria-label": "Bomb pot and boards" }), what = el("div", { class: "gm-what" });
  // Or be the bank for a round, see house.js. Then `game` is one of those, and `most` the max bet for each player.
  const caps = el("div", { class: "caps", role: "group", "aria-label": "Max bet for each player" });
  const other = el("input", { type: "text", autocomplete: "off", maxlength: 10, placeholder: "Other", "aria-label": "Another max bet", oninput: () => { most = amount(other.value) || 0; draw(false); } });
  const house = () => state?.choosing?.house, bank = () => !!house()?.games.includes(game) && !house().wait, fit = () => (game === "blackjack" ? most - most % 2 : most); // half of a blackjack bet must be payable
  const high = () => (sides.checked ? house().sides : house().most)[game];
  const atSide = (max) => (sides.checked ? Math.max(1, Math.floor(max / 5)) * house().side_worst[game] : 0); // the most to lose by side bets
  /** The most on a tie, as tie_top in poker/house.py: the max bet, or when your limit is too low for that 1, 2 or 5 and noughts. */
  const tieMax = (max) => {
    const h = house(), n = h.share === null ? max : Math.floor((h.share * h.others - atSide(max)) / h.tie_worst), ten = 10 ** (String(n).length - 1);
    return n >= max ? max : n < 1 ? 0 : ten * [5, 2, 1].find((d) => d * ten <= n);
  };
  const ev = el("small", { class: "ev", role: "status", title: "On average, if all bet the max" }); // what being the bank is worth on average: no gift
  const worst = el("small", { class: "worst", role: "status" }); // only for who is to be the bank
  const cost = el("div", { class: "cost" }, worst, ev); // beside the button that takes the bank
  // Or one hand of open-face, see ofc.js: `game` is "ofc" then, and what a point is worth and the jokers are picked with it.
  const open3 = () => state?.choosing?.ofc, face = () => game === "ofc" && !!open3()?.fits, points = el("div", { class: "caps", role: "group", "aria-label": "What a point is worth" });
  let point = 0, jokers = false;
  const deal = button("Deal", () => (clearTimeout(telling), face()) ? run(send("ofc_open", { point, jokers }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That cannot be dealt now. Pick another point value.", too_many_players: "Open-face is for 2 or 3 players." }) : remember(game) || bank() ? run(send("house_open", { game, max_bet: fit(), sides: sides.checked }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That cannot be dealt now. Pick another max bet or game.", bank_wait: "You were the bank a short while ago. Pick another game." }) : run(send("choose_game", { ...chosen(), ...(every.checked && { always: true }) }), deal, "", { forbidden: "Somebody else is choosing now.", illegal: "That mode cannot be dealt now. Pick another." }), "btn deal");
  const title = el("span", {}, "Pick the game"), note = el("small", { role: "status" }); // on a phone it stands in the place of the title, so nothing moves
  const list = mountBuilder({ pick: (o) => { double = o.double; pick(o.game); }, numbered: true, changed: () => draw(), ask: askFor(send, () => state) });
  let page = null; // the rules, open over the question
  const rules = button("Rules", () => { page = showRules({ open: game === RANDOM ? state.table.game : list.recipe ? keyOf(list.recipe) : game, ...rulesOf(state), games: state.choosing.games, banks: [...(house()?.games || []), ...(open3() ? ["ofc"] : [])], left: () => secsOf(state.choosing),
    deal: (id) => { if (id !== game) { double = false; pick(id); } deal.click(); }, can: (id) => state.choosing?.yours && !house()?.games.includes(id) && (id !== "ofc" || open3()?.fits) && (!recipeOf(id) || !blocked(recipeOf(id), here())) }); }, "link");
  root.append(el("p", {}, el("b", {}, el("i", {}, "Your button. "), title), note, el("label", { class: "check", title: "Deal this whenever you get the button. The game's name at the top changes it." }, every, "Every time"), rules, left),
    list.node, el("div", { class: "gm-side" }, list.told, what, el("div", { class: "doit" }, bombs, cost, deal)));

  const allow = el("label", { class: "check", title: "Small bets at the side of theirs: a pair, 21+3" }, sides, "Side bets");
  /** A bank: side bets as the last time and at first none, as they make its worst case much worse. Not when your own limit would not allow this max bet then. */
  const pick = (id) => {
    game = id;
    if (bank()) {
      let said = "";
      try { said = localStorage.getItem(SIDES); } catch { /* storage blocked */ }
      sides.checked = said === "on" && fit() <= (house().sides?.[id] || 0);
    }
    draw();
  };
  /** What stands in the corner of a bank's tile: how long somebody who just was the bank waits, or what it wins on average. */
  const corner = (h) => Object.fromEntries(h.games.map((id) => [id, h.wait ? { text: `in ${h.wait} orbit${h.wait > 1 ? "s" : ""}`, title: "You were the bank a short while ago. An orbit is once around the table.", off: true }
    : h.edge ? { text: `EV ${range(...h.edge[id], (n) => n.toFixed(1)).replace(" to ", "\u2013")}%`, title: `EV: what the bank wins on average, of all bets${id === "baccarat" ? " on Player and Banker. Of bets on the tie more" : ""}` } : null]));
  const chosen = () => ({ game, ...(bomb && { bomb }), ...(double && canDouble() && { double }), ...called(game) });
  const called = (id) => { const own = !state.choosing.games.includes(id) && recipeOf(id) && ownOf(recipeOf(id)); return own && { name: own.name }; };
  const here = () => ({ ...state.choosing, build: mayBuild(state) });
  const flip = (label, key, on, press) => el("button", { type: "button", "aria-pressed": String(on), onclick: press }, label, el("kbd", {}, key));
  function draw(fresh = true) {
    const c = state.choosing, h = house(), o = open3(), own = bank() || face(), small = onPhones(state);
    const two = double && canDouble(), chance = game === RANDOM, build = mayBuild(state), boards = c.double && (chance || !list.making && !own); // with the builder two boards are one of its toggles
    list.draw({ games: c.games, usual: state.menu?.usual, banks: [...(h?.games || []), ...(o ? ["ofc"] : [])], corner: { ...(h && corner(h)), ...(o && !o.fits && { ofc: { text: "2 or 3 players", title: "Open-face is for 2 or 3 players", off: true } }) }, random: c.games.length > 1, says: bomb && !own && state.table.bomb_dice !== "off" ? bombSays(state.table, bomb) : "", on: game, two, build, players: ready(state), option: c.double, twice: state.table.run_twice !== "off" });
    list.node.classList.toggle("chance", chance);
    every.parentNode.classList.toggle("off", own);
    every.disabled = own;
    allow.hidden = !bank() || !h.sides?.[game]; // none where the bank could not stand behind them
    if (allow.hidden) sides.checked = false;
    bombs.hidden = !c.bomb && !boards;
    bombs.classList.toggle("none", own);
    bombs.replaceChildren(...(c.bomb ? [Object.assign(flip(bombName(bomb, c.bomb), "B", !!bomb, () => { bomb = nextBomb(state.table, bomb); draw(); }), { title: bombSays(state.table, bomb) })] : []),
      ...(boards ? [Object.assign(flip("Double board", "D", two, () => { double = !double; draw(); }), { disabled: !canDouble(), title: `Two boards, half the pot on each${small && ". Small on phones"}`, className: small ? "small" : "" })] : []));
    note.textContent = !own && crowded(game, two) ? small : "";
    note.hidden = !note.textContent;
    title.textContent = list.making ? "Build a game" : "Pick the game";
    list.told.hidden = bank() && !list.making; // the max bet stands in its place
    cost.hidden = !bank();
    if (!own) what.replaceChildren();
    else if (face()) {
      points.replaceChildren(el("span", {}, "A point"), ...o.quick.map((n) => el("button", { type: "button", "aria-pressed": String(n === point), onclick: () => { point = n; draw(); } }, num(n))), flip("Jokers", "X", jokers, () => { jokers = !jokers; draw(); }));
      what.replaceChildren(points);
    }
    else if (fresh) {
      other.inputMode = keys();
      caps.replaceChildren(el("span", {}, "Max bet"), ...h.quick.map((n) => el("button", { type: "button", "aria-pressed": String(n === most), onclick: () => { most = n; other.value = ""; draw(); } }, num(n))), other);
      caps.append(allow);
      what.replaceChildren(caps);
    } else for (const b of caps.querySelectorAll("button")) b.setAttribute("aria-pressed", "false");
    const max = fit(), top = bank() && high();
    ev.hidden = !bank() || !h.edge || !(max >= h.min && max <= top);
    if (!ev.hidden) ev.textContent = `EV about ${range(...h.edge[game], (n) => num(Math.round(n * max * h.others / 100)))} of ${num(max * h.others)}`;
    const stop = own || chance ? "" : list.recipe ? blocked(list.recipe, here(), ready(state)) : "";
    deal.disabled = face() ? false : own ? !(max >= h.min && max <= top) : !!stop;
    const tie = bank() && !deal.disabled && game === "baccarat" ? tieMax(max) : max;
    const lose = bank() && !deal.disabled ? Math.max(max * h.worst[game], game === "baccarat" ? tie * h.tie_worst : 0) + atSide(max) : 0, more = Math.max(0, lose - (state.people.find((p) => p.id === state.you.id)?.stack || 0));
    worst.hidden = !lose;
    worst.replaceChildren(`At worst you lose ${num(lose)}${more ? ", " : "."}`, more ? el("i", { class: "bk" }, `${num(more)} from your bankroll`) : "");
    const last = state.hand?.done && state.hand.kind !== "flip" && state.hand; // it starts with the game that was just played
    deal.replaceChildren(!bank() ? (stop || (!own && !bomb && last && last.game === game && !!last.double === two ? "Same again" : "Deal")) : max > top ? state.you.limit ? `Your limit allows up to ${num(top)}` : `Up to ${num(top)}` : max < h.min ? `At least ${num(h.min)}` : `Be the bank, max bet ${num(max)}${tie < max ? `, ${tie ? `tie ${num(tie)}` : "no tie"}` : ""}`, el("kbd", {}, "\u21b5"));
    tell();
  }
  /** What is pressed is dealt when the time runs out, so the server has to know it. It tells nobody. Not a bank or open-face: those never open without your word. */
  function tell() {
    const it = bank() || face() || deal.disabled ? {} : chosen(), as = JSON.stringify(it);
    if (as === told) return;
    told = as;
    clearTimeout(telling);
    if (!root.hidden) telling = setTimeout(() => { if (state.choosing?.yours) send("press_game", it).catch(() => {}); }, 300); // the arrow keys run through many, and the server takes five messages a second
  }
  const secsOf = (c) => (c?.deadline ? Math.max(0, Math.ceil((c.deadline - now()) / 1000)) : null); // null: no limit
  const which = (c) => `${c.seat} ${c.deadline}`; // tells one question from the next
  function tick() {
    const c = state.choosing, t = performance.now(), secs = secsOf(c), beat = secs ?? Math.floor(t / 1000);
    if (table.busy?.()) free = t + READ;
    if (!(c.yours && atOnce) && t < free && (secs === null || secs > HURRY)) return;
    left.textContent = secs ?? "";
    if (lit !== which(c)) { lit = which(c); table.highlight?.(c.seat, c.deadline); }
    if (c.yours && root.hidden) { list.reset(); draw(); root.hidden = false; if (atOnce || c.pressed) told = "", tell(); snd.turn(); }
    if (!c.yours && beat !== second) table.note?.(`${state.people.find((p) => p.seat === c.seat)?.name || "The button"} is choosing the game${secs === null ? "" : `. ${secs}`}`, 1400);
    second = beat;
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
  /** Of a family the one this person dealt last, whoever dealt another one since. */
  const mine = (id) => { const e = entries(state.choosing.games).find((x) => x.games.includes(id)); return e ? pressed(e) : id; };
  const line = (s) => s?.log.findLast((l) => CHOSE.test(l.text));

  return {
    update(next) {
      const was = state, c = next.choosing, old = line(was), news = line(next);
      state = next;
      if (was && news && (news.at !== old?.at || news.text !== old?.text)) {
        const drawn = DRAWN.test(news.text), again = !drawn && was.hand && !was.hand.double && news.text.endsWith(` ${gameName(was.hand.game)}`), // the one that was just played: nothing to tell
          runs = drawn && next.table.games.length > 1 && !calm.matches && !document.hidden && now() - news.at < 3000;
        said = again ? null : { text: drawn ? short(news.text, next.table.games) : brief(written(news), next.table.games), till: performance.now() + (runs ? 3400 : 2600), drawn };
        stop();
        if (runs && said) spin(next.table.games, said.text);
      }
      veil();
      // Dealing clears the felt, so what was chosen is written again after it.
      if (said && !reel && !next.house && !next.ofc && performance.now() < said.till && (was.choosing || said.drawn || was.hand?.hand !== next.hand?.hand)) table.note?.(said.text, said.till - performance.now());
      if (said && next.house && !was?.house) { said = null; table.note?.("", 0); } // the round has its own words there
      if (!c) {
        if (asked) table.highlight?.();
        clearInterval(ticker);
        ticker = asked = lit = 0;
        root.hidden = true;
        page?.close(); // somebody or the clock has chosen
        page = null;
        return;
      }
      if (which(c) !== asked) { asked = which(c); root.hidden = true; game = mine(next.table.game); bomb = double = every.checked = false;
        const ahead = c.yours && was?.you.pick_next && was.you.pick, p = ahead || c.pressed; // or what was pressed before this page was loaded
        atOnce = !!ahead;
        if (p) { if (c.games.includes(p.game) || p.game === RANDOM) game = p.game; bomb = p.bomb; double = p.double; every.checked = !!p.always; } // it starts from what they had
        most = c.house?.usual || 0; other.value = ""; point = c.ofc?.point || 0; jokers = !!c.ofc?.jokers; }
      if (root.hidden && !c.games.includes(game) && game !== RANDOM && !bank() && !face()) game = mine(c.games[0]);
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
      if (k === "enter" && e.target.dataset?.t !== "all" && (e.target === document.body || root.contains(e.target))) deal.click();
      else if (!c.house?.wait && c.house?.games["jk".indexOf(k)]) pick(c.house.games["jk".indexOf(k)]);
      else if (k === "o" && c.ofc) { if (c.ofc.fits) pick("ofc"); }
      else if (k === "x" && face()) { jokers = !jokers; draw(); }
      else if (k === "r" && c.games.length > 1) pick(RANDOM);
      else if (k === "b" && c.bomb && !bank() && !face()) { bomb = nextBomb(state.table, bomb); draw(); }
      else if (k === "d" && !bank() && !face()) { if (game !== RANDOM && mayBuild(state)) list.toggle("two", "two"); else if (canDouble()) { double = !double; draw(); } }
      else return list.key(k) || (k === "arrowright" || k === "arrowleft") && list.step(k === "arrowright" ? 1 : -1);
      return true;
    },
    drawing: () => !!reel,
    destroy() { stop(); clearInterval(ticker); clearTimeout(telling); root.remove(); },
  };
}
