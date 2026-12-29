// The page of a game beside the poker table, /t/CODE/name: the way back, the title, the i, and the table's own socket. It knows none of the games. Its look is beside.css.
import { setCents } from "./money.js";
import { connect } from "./net.js";
import { button, el, text } from "./panel.js";
import { snd } from "./sound.js";
import { makeClock } from "./sync.js";

export const tableLink = (words) => el("a", { class: "btn wide link", href: `/t/${location.pathname.split("/")[2]}` }, words);

/** rules(): opens them. onState(state): every new one. onOnline(bool). refused: what to say to who has no seat and does not watch.
 *  Gives {body: where the game draws, send, clock}. The poker game waits for nobody: a turn there is said here, with a sound, at the way back. */
export function mountBeside(root, { title, rules, onState, onOnline, refused }) {
  const code = location.pathname.split("/")[2], clock = makeClock(), body = el("div", { class: "body" });
  const back = el("a", { href: `/t/${code}` }, "Poker table"), i = el("button", { type: "button", class: "icon", "aria-label": "Rules", title: "Rules (W)", onclick: () => rules() }, el("i", {}, "i"));
  root.classList.add("beside");
  root.append(el("header", {}, back, el("h1", {}, title), el("div", {}, i)), body);
  let turn = false;
  function tellTurn(s) {
    const now = !!(s.legal || s.house?.legal || s.choosing?.yours);
    if (now && !turn) snd.turn();
    turn = now;
    back.classList.toggle("turn", now);
    text(back, now ? "Your turn" : "Poker table");
    back.setAttribute("aria-label", now ? "Your turn at the poker table. Go there" : "Back to the poker table");
    document.title = now ? "Your turn at poker" : title;
  }
  const conn = connect(code, { clock, onOnline,
    onState(s) { setCents(s.table.cents); tellTurn(s); onState(s); },
    onClosed(x) {
      back.classList.remove("turn");
      body.replaceChildren(el("div", { class: "door" }, el("p", {}, x.why === "tabs" ? "This table is open in too many windows. Close one and load this page again." : x.why === "gone" ? "This table is closed." : refused), x.why === "gone" ? el("a", { class: "btn wide link", href: "/" }, "New table") : tableLink("Go to the table")));
    } });
  addEventListener("keydown", (e) => {
    if (e.key.toLowerCase() === "w" && !(e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]") || e.target.matches?.("input"))) rules();
  });
  return { body, send: conn.send, clock };
}
