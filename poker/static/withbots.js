// "Play with bots" on the first page: how many, and poker or open-face. A second press starts what this browser played last.
import { practice } from "./net.js";
import { NAME, ask, el, why } from "./panel.js";

const KEY = "poker.bots", MOST = { poker: 5, openface: 2 };
const REFUSED = { busy: "All the practice tables are taken. Try again in a few minutes.", slow_down: "That was a lot of tables. Try again in a few minutes." };

/** {game, poker: how many bots, openface: how many}. Whatever is kept there, it is one that the server takes. */
function last() {
  let kept = null;
  try { kept = JSON.parse(localStorage.getItem(KEY)); } catch { /* storage blocked */ }
  const many = (game, usual) => (Number.isInteger(kept?.[game]) && kept[game] >= 1 && kept[game] <= MOST[game] ? kept[game] : usual);
  return { game: kept?.game === "openface" ? "openface" : "poker", poker: many("poker", 3), openface: many("openface", 1) };
}

export function askBots(name) {
  const now = last();
  const row = (label, group, options, pick) => {
    const all = options.map(([value, words]) => { const r = el("input", { type: "radio", name: group, value: String(value), onchange: () => { pick(value); show(); } }); return [r, value, el("label", {}, r, el("span", {}, words))]; });
    return { all, node: el("fieldset", {}, el("legend", {}, label), el("div", { class: "seg botpick" }, all.map((x) => x[2]))) };
  };
  const games = row("Game", "bots-game", [["poker", "Poker"], ["openface", "Open-face"]], (v) => { now.game = v; });
  const bots = row("Bots", "bots-many", [1, 2, 3, 4, 5].map((n) => [n, n]), (n) => { now[now.game] = n; });
  function show() {
    for (const [r, v] of games.all) r.checked = v === now.game;
    for (const [r, n, label] of bots.all) { r.checked = n === now[now.game]; label.hidden = n > MOST[now.game]; }
  }
  show();
  const d = ask({ title: "Play with bots", ok: "Play", fields: [games.node, bots.node], onOk: async () => {
    const { game } = now;
    let code;
    try { ({ code } = await practice({ ...(name && { name }), game, bots: now[game] })); }
    catch (e) { throw Object.assign(new Error("say"), { say: e.message === "invalid" ? NAME : REFUSED[e.message] || why(e) }); }
    try { localStorage.setItem(KEY, JSON.stringify(now)); } catch { /* storage blocked */ }
    location.href = `/t/${code}${game === "openface" ? "/openface" : ""}`;
  } });
  d.querySelector("input:checked").focus();
}
