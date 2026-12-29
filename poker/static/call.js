// Another game than the hand before: who picked it and what it is, large in the middle while the cards are dealt, before anybody may act.
// Nothing here knows the games: table.js gives the facts, rules.js the line for a game that is not close to the last one.
import { firstLines } from "./rules.js";

const LONG = 1900, SHORT = 1200, KNOWN = 3; // ms, and after so many calls of a game this evening the short one, without its rule
const N = ["no", "one", "two", "three", "four", "five", "six", "seven"];
const PARTS = { omaha: "Omaha", high: "the high hand", low: "a low of eight or better", holdem: "Hold'em", draw: "the best five in hand", points: "the most points", few: "the fewest points", bacc: "baccarat", blackjack: "blackjack" };
const BOARDS = { 0: "a row of five", 3: "a square of nine", 4: "a square of sixteen" };

/** What is new, when the two differ in one thing only: {cards, board, parts: [...], acts: "..."}. "" when they are not that close. */
export function difference(a, b) {
  const off = ["cards", "board", "parts", "acts"].filter((k) => String(a[k]) !== String(b[k]));
  if (off.length !== 1) return "";
  if (off[0] === "cards") return `Now ${N[b.cards]} cards, not ${N[a.cards]}`;
  if (off[0] === "board") return `Now ${BOARDS[b.board]}, not ${BOARDS[a.board]}`;
  if (off[0] === "acts") return "";
  const more = b.parts.filter((x) => !a.parts.includes(x)), less = a.parts.filter((x) => !b.parts.includes(x));
  return more.length > 1 || less.length > 1 ? "" : !less.length ? `Now also ${PARTS[more[0]]}` : !more.length ? `Now without ${PARTS[less[0]]}` : `Now ${PARTS[more[0]]}, not ${PARTS[less[0]]}`;
}

/** The two or three pieces of the call, or null when it is the same again. was, is: {game, double, bomb, limit, facts}. limit: said when it is another than in the hand before, unless the name says it. parts: what the pot is split into, where the felt has no room for it: always said. line: the last choice in the table's log. */
export function wordsOf(was, is, line, me, known, name = "") {
  if (!is.limit && (was ? was.game === is.game && was.double === is.double && (!is.bomb || was.bomb) && (!is.dice || was.dice) : !line)) return null;
  const [, who, chance] = line?.match(/^(.+) chose (a random game: )?/) || [], split = is.facts.parts.length > 1;
  const over = who ? `${who === me ? "You" : who} picked${chance ? " random" : ""}` : line?.startsWith("Random game: ") ? "Random game" : "Now";
  const news = !was || was.game === is.game ? "" : difference(was.facts, is.facts), rule = known || was?.game === is.game ? "" : firstLines(is.game)?.at(split || is.facts.board ? -1 : 0) || "";
  const about = is.parts || news || rule.replace(/\.$/, "");
  return { over, extra: [!name.toLowerCase().includes(is.limit?.toLowerCase()) && is.limit, is.double ? "Two boards" : was?.double && was.game === is.game && "One board", is.bomb && (is.dice ? "dice bomb" : "bomb pot")].filter(Boolean).join(", ").toLowerCase().replace(/^./, (x) => x.toUpperCase()), about };
}

/** root: .ptable. live(text): for screen readers. sound(): once for each call. over(): it has been read. */
export function mountCall(root, stage, { live, sound, over }) {
  const box = document.createElement("div"), times = new Map();
  box.className = "gamecall at";
  box.hidden = true;
  box.setAttribute("aria-hidden", "true"); // it is read out by live
  box.append(...["small", "b", "i", "span"].map((t) => document.createElement(t)));
  stage.append(box);
  let was = null, heard = null, plan = null, until = 0, timer = 0;
  const end = () => { clearTimeout(timer); plan = null; until = 0; box.hidden = true; root.classList.remove("calling"); };
  const last = (s) => s.log.findLast((l) => / chose |^Random game: /.test(l.text));
  return {
    box, end,
    /** A hand that was there when the page came, or that was missed: remembered, not told. */
    skip(is, s) { if (was?.hand === is.hand) { if (!until) end(); return; } end(); /* drawn as it is before the call began: it never will */ root.classList.remove("newgame"); was = is; heard = last(s)?.at; },
    /** A new hand. From here on `left` holds the first decision back. */
    next(is, s, name) {
      const l = last(s), fresh = l && l.at !== heard ? l.text : "", n = times.get(is.game) || 0;
      const words = wordsOf(was, is, fresh, s.people.find((p) => p.id === s.you.id)?.name, n >= KNOWN, name);
      end();
      was = is;
      heard = l?.at;
      if (!words) return;
      times.set(is.game, n + 1);
      plan = { ...words, name, ms: n >= KNOWN ? SHORT : LONG };
    },
    /** missed: the page is behind and catches up, so only the name on the felt says it. */
    show(missed) {
      if (until) return;
      root.classList.toggle("newgame", !!plan);
      if (!plan || missed) return void (plan = null);
      if (root.classList.contains("drawing")) return void (timer = setTimeout(() => this.show(), 40)); // the names of a random game still run by
      [plan.over, plan.name, plan.extra, plan.about].forEach((t, i) => { box.children[i].textContent = t; box.children[i].hidden = !t; });
      box.children[1].classList.toggle("long", plan.name.length > 16);
      box.hidden = false;
      root.classList.add("calling");
      until = performance.now() + plan.ms;
      timer = setTimeout(() => { end(); over(); }, plan.ms); // the small line that said it before the deal is not needed again
      live([`${plan.over} ${plan.name}`, plan.extra, plan.about].filter(Boolean).join(". "));
      if (!plan.over.startsWith("You ")) sound();
    },
    /** How long the next card of the board, or the first decision, still has to wait. */
    /** How long the page needs for all of it: so long the next states wait, see sync.js. */
    holds: () => (!plan ? 0 : until ? Math.max(0, until - performance.now()) : plan.ms + 700),
    left: () => (!plan ? 0 : until ? Math.max(0, until - performance.now()) : 40),
  };
}
