// Red or black: tap the empty board before the flop and say which colour most of it will have. The small box for it; what came of it is a line of money.js.
import { el, num, toast, why } from "./panel.js";

const COLOURS = [["red", "Red", "\u2665\ufe0e\u2666\ufe0e"], ["black", "Black", "\u2660\ufe0e\u2663\ufe0e"]];
const and = (names) => (names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0]);
/** Of each colour, red first: [key, name, suits, who has it, "You" in front]. Picks: state.red_black_picks. */
const sides = (picks, you) => COLOURS.map(([key, name, suits]) => [key, name, suits, picks.filter((x) => x.colour === key).map((x) => (x.person === you ? "You" : x.name)).sort((a, b) => (b === "You") - (a === "You"))]);

/** What others have just picked, in one line: "Maya bets Red, 2". */
export function pickLine(picks) {
  const by = sides(picks).filter((x) => x[3].length), each = `${num(picks[0].amount)}${picks.length > 1 ? " each" : ""}`;
  if (picks.length > 3) return `${picks.length} bets on the flop: ${by.map(([, name, , who]) => `${who.length}\u00a0${name}`).join(", ")}, ${each}`;
  return `${by.map(([, name, , who]) => `${and(who)} ${who.length > 1 ? "bet" : "bets"} ${name}`).join(", ")}, ${each}`;
}

/** The quiet line where the flop will lie: names, or how many when those do not fit. */
export function drawPicks(root, picks, you) {
  const fill = (few) => root.replaceChildren(...sides(picks, you).filter((x) => x[3].length).map(([key, name, , who]) => el("div", {}, el("i", { class: key }), el("b", {}, name), el("span", {}, few ? who.join(", ") : who.length))));
  fill(true);
  if ([...root.querySelectorAll("span")].some((x) => x.scrollWidth > x.clientWidth)) fill(false);
}

const EARLY = 400; // a second tap on the felt is a check, and must not land on a colour

/** now(): the newest state. may(): can you still pick. has(): your pick for this hand in words, or "". picks(): who has which colour, for everybody to see. spot(): the middle of the board on the screen, and where your own cards begin, [x, y, foot]. */
export function mountColours(root, { send, now, may, has, picks, spot, said }) {
  let box = null, hand = null, shown = false, names = []; // shown: it only says what is picked
  function close() {
    if (!box) return false;
    const b = box; box = null;
    if (b.contains(document.activeElement)) document.activeElement.blur();
    b.remove();
    return true;
  }
  function open() {
    close();
    const s = now(), mine = !may() && (has() || s?.you.red_black_every && s.hand && "Not in this hand" || picks().length && `Red or black flop, for ${num(picks()[0].amount)}`); // a colour for every hand can be stopped from any hand
    if (!may() && !mine) return;
    const cost = num(s.table.red_black_amount), since = performance.now(); hand = s.hand.hand; shown = !!mine;
    const keep = async (colour) => {
      every.disabled = true;
      try { await send("red_black_keep", { colour }); }
      catch (err) { every.checked = !every.checked; if (err.message !== "closed") toast(why(err)); }
      every.disabled = false;
    };
    const every = el("input", { type: "checkbox", role: "switch", class: "switch", checked: !!s.you.red_black_every, onchange: () => mine && keep(every.checked ? s.you.red_black?.pick || s.you.red_black_every : null) });
    const take = async (colour) => {
      if (!box || performance.now() - since < EARLY) return;
      const always = every.checked, was = !!s.you.red_black_every;
      close();
      try { await send("red_black", { hand, colour }); if (always || was) await send("red_black_keep", { colour: always ? colour : null }); said(colour, cost, always); }
      catch (err) { if (err.message !== "closed") toast(["stale", "illegal"].includes(err.message) ? "Too late for this flop." : why(err)); }
    };
    const pick = ([colour, label, suits]) => { const what = [el("i", { "aria-hidden": "true" }, suits), label]; return el("div", {}, mine ? el("b", {}, ...what) : el("button", { type: "button", class: `btn ${colour}`, onclick: () => take(colour) }, ...what), names[names.push(el("small", {})) - 1]); };
    names = [];
    box = el("section", { class: "aim colours", role: "dialog", tabindex: "-1", "aria-label": `Red or black flop, for ${cost}` },
      el("div", {}, el("p", {}, ...(mine ? [mine] : [s.hand.boards ? "Red or black, top flop, for " : "Red or black flop, for ", el("b", {}, cost)])), (!mine || picks().length > 0) && el("div", { class: mine ? "two who" : "two" }, ...COLOURS.map(pick)),
        (!mine || s.you.red_black || s.you.red_black_every) && el("label", { class: "every" }, mine && s.you.red_black_every ? `${s.you.red_black_every === "red" ? "Red" : "Black"} every hand` : "Every hand", every), !mine && el("small", { class: "all" }, "Most of 3 cards. Everybody sees it.")));
    box.addEventListener("keydown", (e) => {
      const colour = !mine && { r: "red", b: "black" }[e.key.toLowerCase()];
      if (colour && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); take(colour); }
      if (e.key !== "Escape") e.stopPropagation(); // the keys of the table are not meant
    });
    root.append(box); fill(); put(); box.focus({ preventScroll: true }); // on neither colour, or it looks chosen
  }
  const fill = () => sides(picks(), now().you.id).forEach(([, , , who], i) => { if (names[i]) names[i].textContent = who.join(", "); });
  function put() {
    if (!box) return;
    const [x, y, foot] = spot(), w = box.offsetWidth, h = box.offsetHeight;
    box.style.left = `${Math.max(8, Math.min(innerWidth - 8 - w, x - w / 2))}px`; box.style.top = `${Math.max(8, Math.min(foot - 4 - h, y - h / 2))}px`;
  }
  const away = (e) => { if (box && !box.contains(e.target)) close(); };
  addEventListener("pointerdown", away, true); addEventListener("resize", put);
  return { open, close, update: () => { if (box && (now()?.hand?.hand !== hand || (shown ? now().hand.board?.length || now().hand.boards?.[0]?.length : !may()))) close(); if (box) fill(); /* below the colours, which stay under the finger */ }, off: () => { close(); removeEventListener("pointerdown", away, true); removeEventListener("resize", put); } };
}
