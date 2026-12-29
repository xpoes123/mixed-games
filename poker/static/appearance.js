// The page Appearance: Classic or Fun, the whole sets of it, then one part of the table at a time. Everything here is kept in this browser; nothing is sent.
import { CHOICES, FACES, FUN, ORIGINAL, PARTS, SETS, backOf, calm, canMove, cfg, clothOf, isFun, isSet, onLook, railOf, setLook, setLooks, stillOf, surprise, swatch } from "./looks.js";
import { KS, chipTop } from "./table.js";

const GROUPS = {
  Table: [["cloth", "Felt"], ["felt", "Felt colour"], ["rail", "Rail"], ["room", "Room"]],
  Cards: [["pat", "Card back"], ["back", "Back colour"], ["face", "Cards"], ["deck", "Suit colours"]],
  "Chips and seats": [["chips", "Chips"], ["plate", "Name plates"]],
};
const chip = (set, value, r = 20) => `<svg viewBox="${-r} ${-r} ${2 * r} ${2 * r}">${chipTop(KS.find((k) => k[0] === value), r, 12, false, set)}</svg>`;

/** A small table in a look, as a drawing: rail, cloth, a card, a chip. */
function tiny(box, look) {
  const o = clothOf(300, 176, look.cloth, true, look.felt);
  box.innerHTML = `<span class="tfelt">${o.svg}</span><span class="trail">${railOf(300, 176, look.rail, 24)}</span><span class="trail">${stillOf(300, 176, look.cloth, 24)}</span><span class="tback">${backOf(look.pat, true, look.back)}</span><span class="tback second">${backOf(look.pat, true, look.back)}</span><span class="tchip">${chip(look.chips, 5, 9)}</span>`;
  box.firstChild.style.background = o.felt;
}

/** el: the maker of elements in panel.js. Returns {node, paint}: paint() draws what is shown, call it when the page opens. */
export function appearance(el) {
  const press = (props, ...kids) => el("button", { type: "button", ...props }, ...kids);
  // tables that can move carry this mark, and so does the switch
  const mark = () => el("i", { class: "moves", role: "img", "aria-label": "can move" });
  const sets = SETS.map((s) => press({ onclick: () => change(s.look) }, el("span", { class: "tiny" }), el("span", {}, s.name), canMove(s.look.cloth) && mark()));
  let was = null, fun = null; // fun: which family is open. At first the one your table is of
  const families = ["Classic", "Fun"].map((name, i) => press({ onclick: () => { fun = !!i; paint(); } }, name));
  const change = (look) => { const before = setLooks(look); if (PARTS.some((k) => before[k] !== cfg[k])) was = before; paint(); };
  const undo = press({ class: "btn", onclick: () => { const back = was; was = null; setLooks(back); paint(); } }, "Undo");
  const any = press({ class: "btn", onclick: () => change(surprise(fun)) }, "Surprise me");

  const moves = el("input", { type: "checkbox", onchange: () => setLook("moving", moves.checked) }), said = el("small", {});
  const motion = el("label", { class: "check motion" }, moves, el("span", {}, "Moving tables ", mark(), said));

  const rows = {}, boxes = {}, home = {}; // home: one press back to the original of a part, whatever table you are at
  for (const [name, parts] of Object.entries(GROUPS)) {
    boxes[name] = el("div", { class: "lookgroup", role: "group", "aria-label": name });
    for (const [k, label] of parts) { rows[k] = el("div"); home[k] = press({ class: "link", "aria-label": `${label}: back to the original`, onclick: () => setLook(k, ORIGINAL[k]) }, "Back to original"); boxes[name].append(el("fieldset", { class: `pick ${k}` }, el("legend", {}, label, home[k]), rows[k])); }
  }
  let group = "Table";
  const heads = Object.keys(GROUPS).map((name) => press({ onclick: () => { group = name; paint(); } }, name));

  function draw(k) {
    const row = rows[k], words = k === "deck";
    row.parentNode.hidden = !CHOICES[k].length;
    const list = CHOICES[k].filter(([v]) => (v !== "orig" || swatch(k, v)) && (!FUN[k] || k === "chips" || isFun(k, v) === fun || v === ORIGINAL[k] || v === cfg[k])); // no Original for a design without colours of its own. The first design and the one you have are in both families, chips always all
    const chosen = list.some(([v]) => v === cfg[k]) ? cfg[k] : list[0]?.[0];
    home[k].hidden = cfg[k] === ORIGINAL[k];
    if (row.children.length !== list.length || [...row.children].some((b, i) => b.value !== list[i][0]))
      row.replaceChildren(...list.map(([v, name]) => press({ value: v, onclick: () => setLook(k, v), ...(!words && { title: name, "aria-label": name }) }, words && name)));
    for (const b of row.children) {
      b.setAttribute("aria-pressed", String(b.value === chosen));
      if (["felt", "back", "room", "plate"].includes(k)) b.style.background = swatch(k, b.value);
      if (k === "pat") b.innerHTML = backOf(b.value);
      if (k === "face") b.replaceChildren(FACES.find((f) => f.id === b.value).draw("Kh", cfg.deck));
      if (k === "cloth") { const o = clothOf(314, 200, b.value, true); b.innerHTML = o.svg; b.style.background = o.felt; if (canMove(b.value)) b.append(mark()); }
      if (k === "rail") b.innerHTML = railOf(72, 34, b.value, 13);
      if (k === "chips") b.innerHTML = chip(b.value, 5) + chip(b.value, 100) + (b.value === ORIGINAL.chips ? "<small>Original</small>" : "");
    }
  }
  function paint() {
    fun ??= isFun("cloth", cfg.cloth);
    families.forEach((b, i) => b.setAttribute("aria-pressed", String(!!i === fun)));
    SETS.forEach((s, i) => { if ((sets[i].hidden = !!s.fun !== fun)) return; sets[i].setAttribute("aria-pressed", String(isSet(s))); if (!sets[i].firstChild.firstChild) tiny(sets[i].firstChild, s.look); });
    moves.checked = cfg.moving === true;
    said.replaceChildren(...(calm.matches ? ["Nothing moves here: this device is set to reduce motion."]
      : !cfg.moving ? ["Best on a fast computer. Turn it off if the game feels slow. Only for this device."]
      : canMove(cfg.cloth) ? ["On. This table moves now, and with every deal."]
      : ["On, but this table stands still. Pick one with ", mark(), fun ? "." : " under Fun."]));
    undo.hidden = !was;
    heads.forEach((h) => h.setAttribute("aria-pressed", String(h.textContent === group)));
    for (const name in boxes) boxes[name].hidden = name !== group;
    for (const [k] of GROUPS[group]) draw(k);
  }
  const node = el("div", { class: "looks" }, el("div", { class: "lookheads family", role: "group", "aria-label": "Family" }, families), motion, el("div", { class: "sets", role: "group", "aria-label": "Sets" }, sets), el("div", { class: "pair" }, any, undo), el("div", { class: "lookheads" }, heads), Object.values(boxes));
  onLook(() => { if (node.checkVisibility()) paint(); });
  return { node, paint };
}
