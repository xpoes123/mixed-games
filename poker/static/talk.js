// What people say, at their seats: a line of chat for a few seconds, one emoji large for two. And the small bar for emotes (emotes.js) or a line, without the panel.
// It lies over the sender's own plate, and grows downwards only where the felt is empty. It reads the table's places and changes nothing there.
import { cfg, onLook } from "./looks.js";
import { makePicker } from "./emotes.js";
import { button, el, icon, run } from "./panel.js";
import { pic, setPic } from "./picture.js";

const ONE = /^(?:\p{RI}\p{RI}|\p{Extended_Pictographic}(?:\uFE0F|\p{EMod}|\u200D\p{Extended_Pictographic})*)$/u;
export const isEmote = (words) => ONE.test(words);
const OLD = 6000; // older than this when it arrives (a reload, a lost connection): the chat has it
// Everything on the table that must stay readable.
const TAKEN = ".stage>.at:not(.seat,.msg,.chips,.off), .msg.on>span, .chips>*, .seat:not(.empty)>*:not(.ring), .bar, .pills, .choose, .made";

/** table: the element the table is in. now(): the server's time. chat(): opens the whole chat. read(): what was said has been seen. picture(): asks for your own picture. allIn(): who is all in while cards are to come. */
export function mountTalk(root, table, { send, now, chat, read, picture, allIn }) {
  const said = new Map(); // person -> {node, plate, till}
  let state = null, seen = null, timer = 0;

  /* ---------- the bar: the emotes, one line to write, and the way to the whole chat ---------- */
  const input = el("input", { type: "text", maxlength: 200, autocomplete: "off", "aria-label": "Message", placeholder: "Message", enterkeyhint: "send" });
  const lines = el("div", { class: "last" });
  const say = async (words, from) => { if (await run(send("chat", { text: words }), from)) { input.value = ""; open(false); } };
  const moods = makePicker(send, () => open(false), () => allIn().length > 0);
  const go = el("button", { class: "btn white" }, "Send");
  const mine = pic(null), face = el("button", { type: "button", class: "mypic", "aria-label": "Your picture", title: "Your picture", onclick: () => { open(false); picture(); } }, mine, icon("person"));
  const bar = el("section", { class: "talkbar", "aria-label": "Chat and emotes", hidden: true }, moods.node, lines,
    el("form", { onsubmit: (e) => { e.preventDefault(); const words = input.value.trim(); if (words && !go.disabled) say(words, go); } }, face, input, go, button("All", () => { open(false); chat(); })));
  const layer = el("div", { class: "talk", "aria-live": "polite" });
  root.append(layer, bar);
  const away = (e) => { if (!bar.hidden && !bar.contains(e.target) && !e.target.closest?.("#nav-chat")) open(false); };
  addEventListener("pointerdown", away, true);
  function open(on = bar.hidden) {
    if (on && bar.hidden) moods.show(state, true); // before it is seen: its order stands while it is open
    bar.hidden = !on;
    if (on) { self(); recent(); }
    else if (bar.contains(document.activeElement)) document.activeElement.blur();
  }
  function self() { face.hidden = !state.table.throws || !!state.you.watching; setPic(mine, state.people.find((p) => p.id === state.you.id)?.picture); }
  function recent() {
    lines.replaceChildren(...state.chat.slice(-2).map((c) => el("p", {}, el("b", {}, c.watching ? `${c.name} (watching)` : c.name), ` ${c.text}`)));
    read();
  }

  /* ---------- at the seats ---------- */
  function show(c) {
    const at = state.people.find((p) => p.id === c.person)?.seat, plate = table.querySelector(`.ofc:not([hidden]) [data-seat="${at}"] header`) || table.querySelectorAll(".seat")[at]?.querySelector(".plate");
    if (!plate) return;
    said.get(c.person)?.node.remove();
    const big = isEmote(c.text), node = el("button", { type: "button", class: big ? "emote" : "", tabindex: "-1", onclick: () => open(true) }, el("span", {}, c.text));
    layer.append(node);
    said.set(c.person, { node, plate, big, till: performance.now() + (big ? 2000 : Math.min(8000, 4000 + c.text.length * 40)) });
    timer ||= setInterval(place, 100);
    place();
  }
  /** The part of a plate that no card lies on: your own cards reach over yours. */
  function clear(plate) {
    const { left, right, width, top, bottom } = plate.getBoundingClientRect(), r = { left, right, width, top, bottom }, z = +getComputedStyle(plate.parentNode).zIndex;
    for (const c of table.querySelectorAll(".card")) {
      const t = c.getBoundingClientRect();
      if (t.left >= right || t.right <= left || t.top >= bottom || t.bottom <= top || +getComputedStyle(c).zIndex <= z) continue;
      if (t.top < top) r.top = Math.max(r.top, t.bottom); else r.bottom = Math.min(r.bottom, t.top);
    }
    r.height = Math.max(12, r.bottom - r.top);
    return r;
  }
  function place() {
    for (const [who, s] of said) if (performance.now() > s.till || !s.plate.isConnected) { s.node.remove(); said.delete(who); }
    if (!said.size) { clearInterval(timer); timer = 0; return; }
    const taken = [...table.querySelectorAll(TAKEN)].map((e) => [e, e.getBoundingClientRect()]).filter(([, r]) => r.width && r.height), floor = table.getBoundingClientRect().bottom;
    for (const { node, plate, big } of said.values()) {
      const r = clear(plate), span = node.firstChild, font = big ? r.height * .8 : Math.max(12, r.height * .24), line = font * 1.15, pad = 3;
      const free = (h) => r.top + h <= floor && !taken.some(([e, t]) => e !== plate && t.left < r.right && t.right > r.left && t.top < r.top + h && t.bottom > r.bottom);
      Object.assign(node.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, fontSize: `${font}px` });
      if (big) { node.style.height = `${r.height}px`; continue; }
      let n = Math.max(1, Math.floor((r.height - 2 * pad) / line)), h = r.height;
      span.style.webkitLineClamp = n;
      while (n < 6 && span.scrollHeight > span.clientHeight + 1 && free((n + 1) * line + 2 * pad)) { h = Math.max(r.height, ++n * line + 2 * pad); span.style.webkitLineClamp = n; }
      node.style.height = `${h}px`;
    }
  }
  const quiet = onLook((k) => { if (k !== "talk" || cfg.talk) return; for (const s of said.values()) s.till = 0; place(); });

  return {
    open,
    get shown() { return !bar.hidden; },
    update(next) {
      const from = seen ?? now() - OLD;
      state = next;
      seen = Math.max(from, next.chat.at(-1)?.at || 0);
      if (cfg.talk) for (const c of next.chat) if (c.at > from && c.at > now() - OLD) show(c);
      if (!bar.hidden) { moods.show(next); self(); recent(); }
    },
    /** True when the key belonged to the bar. */
    key(e) {
      if (bar.hidden) return false;
      if (e.key === "Escape") open(false);
      else return moods.key(e.key);
      return true;
    },
    destroy() { clearInterval(timer); quiet(); removeEventListener("pointerdown", away, true); layer.remove(); bar.remove(); },
  };
}
