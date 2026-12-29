// The fifteen emotes: their drawings, their movements and their times. Nothing is imported here, so that whatever draws in this style can use it.
// How long each stays, and when its sound begins, in ms from when it comes up. The sounds were there first: MOVES keeps time with them, so that
// the loudest moment of a sound and the widest of its movement are one (tools/check_beats.py measures it), and both are over together.
export const TIME = {
  laugh: [1900, 100], cry: [1950, 80], tilt: [1650, 100], sweat: [1600, 700], think: [1600, 65], nh: [1450, 270], wow: [1300, 230], clown: [1650, 227],
  sleep: [1600, 90], rich: [1700, 102], bye: [1550, 700], beg: [1500, 250], sus: [1600, 262], cooler: [1600, 110], luck: [1600, 310],
};
const STEAM = [[286, 2, 466], [820, 1, 565]]; // the small puffs, and the big one when the whistle breaks out: each at its fullest after 35%

/* ---------- the chip ---------- */
export const INK = "#23262d";
export const line = (d, w = 4.500, color = INK) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const part = (m, inner, more = "") => `<g data-m="${m}" ${more}>${inner}</g>`;
/** Its edge stripes are what makes it a chip and not a face from a keyboard; every mood is a chip of another colour. */
export const chip = (rim, low, { spots = "#fff6e4", face = "#f8edd8", shade = "#e6d5b6" } = {}) => `<circle cx="50" cy="56" r="40" fill="${low}"/><circle cx="50" cy="52" r="40" fill="${rim}"/>`
  + `<circle cx="50" cy="52" r="35.500" fill="none" stroke="${spots}" stroke-width="9" stroke-dasharray="12 15.880" stroke-dashoffset="6"/><circle cx="50" cy="52" r="31.500" fill="${shade}"/><path d="M50 20.500A31.500 31.500 0 0 1 81.500 50C80 65 66 78 50 78S20 65 18.500 50A31.500 31.500 0 0 1 50 20.500z" fill="${face}"/>`;
/** An open eye: white, with the dark part moved by dx, dy. */
export const eye = (x, y, r, dx = 0, dy = 0, p = .55, m = "look") => `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff"/><circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#d9c7a5" stroke-width="1.200"/>` + part(m, `<circle cx="${x + dx}" cy="${y + dy}" r="${r * p}" fill="${INK}"/><circle cx="${x + dx - r * .2}" cy="${y + dy - r * .22}" r="${r * .17}" fill="#fff"/>`);
const DROP = "M0-8C5-1 6 2 6 5A6 6 0 0 1-6 5C-6 2-5-1 0-8z";
const drop = (x, y, k, m, i = 0, turn = 0) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${k})">${part(m, `<path d="${DROP}" fill="#58b4e6"/><path d="M-3 4a3 3 0 0 0 2 3" fill="none" stroke="#d6f0fd" stroke-width="1.800" stroke-linecap="round"/>`, `data-i="${i}"`)}</g>`;
/** A mitten, thumb up at the left. */
const MITT = `<path d="M-9 12C-13 6-13-2-9-7c3-4 14-5 18 0 4 6 3 14-1 19-4 3-13 3-17 0z" fill="#fff"/><path d="M8-8c5 6 4 15 0 20-4 3-13 3-17 0 9 1 17-3 17-20z" fill="#d5d8de"/><path d="M-8 1c-6 0-9-4-8-8 1-3 5-3 6-1 1 3 3 4 6 4z" fill="#fff"/>`;
const mitt = (x, y, turn = 0, k = 1, flip = 1) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${k * flip} ${k})">${MITT}</g>`;

const MOUTH = "#5a1822", TONGUE = "#e5626c";
const cloud = (x, y, k, m, i) => `<g transform="translate(${x} ${y}) scale(${k})">${part(m, `<path d="M-13 7a7 7 0 0 1 0-13 9 9 0 0 1 16-3 8 8 0 0 1 11 9 5 5 0 0 1-3 7z" fill="#eef1f5"/><path d="M-13 7a7 7 0 0 1-6-4c8 2 24 2 33-2a5 5 0 0 1-3 6z" fill="#c3c9d2"/>`, `data-i="${i}"`)}</g>`;
const bill = (x, y, turn, i) => `<g transform="translate(${x} ${y}) rotate(${turn})">${part("bill", `<rect x="-12" y="-7" width="24" height="14" rx="2" fill="#4da563"/><rect x="-9.500" y="-4.500" width="19" height="9" rx="1" fill="none" stroke="#d3efd6" stroke-width="1.300"/><circle r="3" fill="#d3efd6"/>`, `data-i="${i}"`)}</g>`;
const Z = (x, y, k, i) => `<g transform="translate(${x} ${y}) scale(${k})">${part("zed", line("M-5-6H5L-5 6H5", 3.600, "#cfe0ff"), `data-i="${i}"`)}</g>`;
const curl = (list) => list.map(([x, y, r, c]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`).join("");
const star = (x, y, r, color, m, i = 0) => part(m, `<path d="M${x} ${y - r}q${r * .18} ${r * .82} ${r} ${r}-${r * .82} ${r * .18}-${r} ${r}-${r * .18}-${r * .82}-${r}-${r} ${r * .82}-${r * .18} ${r}-${r}z" fill="${color}"/>`, `data-i="${i}"`);
/** Four leaves around 0 0, 40 wide, each a heart, with a lighter fold. */
export const CLOVER = [45, 135, 225, 315].map((a) => `<g transform="rotate(${a})"><path d="M0 1C-9-6-14-12-12-19c2-6 9-7 12-1 3-6 10-5 12 1 2 7-3 13-12 20z" fill="#3fa650"/><path d="M0 1C9-6 14-12 12-19c-1-3-3-5-5-5 2 8-1 16-7 25z" fill="#2c833c"/><path d="M0-4v-9" stroke="#8fdc98" stroke-width="2.500" stroke-linecap="round"/></g>`).join("");

/* ---------- the moods: id, what it is called, the drawing ---------- */
export const EMOTES = {
  laugh: ["Laughing", part("rock", chip("#e8b02c", "#a87410") + line("M27 46q7-9 14-1M59 45q7-8 14 1")
    + part("jaw", `<path d="M28 55q22 5 44 0 1 21-22 21T28 55z" fill="${MOUTH}"/><path d="M37 72q13-10 26 0-5 4-13 4t-13-4z" fill="${TONGUE}"/><path d="M29.500 56q20.500 4 41 0l-1.500 6q-19 3-38 0z" fill="#fff"/>`))
    + drop(16, 44, .95, "fly", 0, 40) + drop(84, 44, .95, "fly", 1, -40)],
  cry: ["Crying", part("puddle", `<ellipse cx="50" cy="93" rx="42" ry="6" fill="#58b4e6"/><path d="M20 92q12-3 24-2" fill="none" stroke="#d6f0fd" stroke-width="2" stroke-linecap="round"/>`)
    + part("sob", chip("#3f7fd0", "#235292") + line("M27 36q7-1 12-7M73 36q-7-1-12-7", 4) + line("M27 47q7 6 14 0M59 47q7 6 14 0")
    + part("wail", `<path d="M36 72q-1-14 14-14t14 14q-3 3-7-1t-7 0-7 0-7 1z" fill="${MOUTH}"/>`)
    + `<path d="M28 50h12c0 14 1 25-1 40H24c-1-14 4-26 4-40zM60 50h12c0 14 5 26 4 40H61c-2-15-1-26-1-40z" fill="#58b4e6"/>` + part("stream", line("M33 54v34M67 54v34", 3, "#d6f0fd")))],
  tilt: ["Tilted", cloud(10, 24, .9, "puffL", 0) + cloud(90, 16, .9, "puffR", 1) + cloud(16, 8, .6, "puffL", 1) + cloud(84, 38, .6, "puffR", 0)
    + `<g transform="rotate(-13 50 90)">${part("shake", chip("#8f1f1f", "#5a0f12", { face: "#f0705a", shade: "#cf4c3b", spots: "#ffd9b8" }) + line("M25 34l17 8M75 34l-17 8", 6.500) + `<circle cx="35" cy="47" r="5" fill="#fff"/><circle cx="65" cy="47" r="5" fill="#fff"/><circle cx="37" cy="47.500" r="2.500" fill="${INK}"/><circle cx="63" cy="47.500" r="2.500" fill="${INK}"/>`
    + part("teeth", `<path d="M31 60q19-6 38 0v11q-19 5-38 0z" fill="#fff" stroke="${INK}" stroke-width="3.500" stroke-linejoin="round"/><path d="M40.500 59v13M50 58v15M59.500 59v13M32 65.500q18-1 36 0" stroke="${INK}" stroke-width="2.200" fill="none"/>`) + part("vein", line("M62 27q4 1 3-4M72 30q-4-1-3-5M63 33q4-1 5 2", 2.600, "#a3161a")))}</g>`],
  sweat: ["Sweating", part("gulp", part("tremble", chip("#2f9c95", "#17645f", { face: "#eef3e6", shade: "#cfdcc6" }) + line("M25 33q6-6 13-5M75 33q-6-6-13-5", 4) + eye(35, 46, 9.500, -3, 0, .4, "dart") + eye(65, 46, 9.500, -3, 0, .4, "dart")
    + part("chatter", `<path d="M32 64q4-4 9 0t9 0 9 0 9 0v6q-4 4-9 0t-9 0-9 0-9 0z" fill="#fff" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>`)))
    + drop(22, 24, 1, "roll", 0) + drop(80, 34, 1.200, "roll", 1) + drop(62, 16, .8, "roll", 2)],
  think: ["Thinking", part("lean", chip("#7d57c2", "#4f3388") + part("brow", line("M57 28q8-6 16 0", 4.500)) + line("M27 36q8-2 14 1", 4.500) + eye(35, 46, 8.500, 3, -4) + eye(65, 45, 9.500, 3, -4) + line("M42 64q8-4 15 1", 4.500))
    + `<g transform="translate(37 82)">${part("stroke", `<path d="M-13 14C-17 8-16 0-10-3L12-9c5-1 7 5 2 7L6 1c4 8 0 15-6 16-5 1-10 0-13-3z" fill="#fff"/><path d="M6 1c4 8 0 15-6 16-5 1-10 0-13-3 10 2 17-2 17-12z" fill="#d5d8de"/>`)}</g>`
    + `<g fill="#e9ebee"><circle data-m="dot" data-i="0" cx="82" cy="21" r="3"/><circle data-m="dot" data-i="1" cx="88" cy="12" r="4"/><circle data-m="dot" data-i="2" cx="97" cy="2" r="5"/></g>`],
  nh: ["Nice hand", part("bow", chip("#2f8f57", "#175c35") + line("M27 47q7-8 14 0") + eye(65, 46, 8.500, -1, 1) + line("M33 60q17 15 34 0", 5) + `<circle cx="27" cy="58" r="4.500" fill="#f0a48c" opacity=".7"/><circle cx="73" cy="58" r="4.500" fill="#f0a48c" opacity=".7"/>`)
    + `<g transform="rotate(14 60 22)">${part("hat", `<path d="M33-10q17-5 34 0l-3 28H36z" fill="#30343d"/><path d="M58-12l9 2-3 28h-9z" fill="#1c1f25"/><path d="M35.500 10q14 4 29.500 0l-.8 8H36.300z" fill="#d8433b"/><ellipse cx="50" cy="19" rx="27" ry="5.500" fill="#30343d"/><path d="M23 19c0 3 12 5.500 27 5.500S77 22 77 19c-8 4-46 4-54 0z" fill="#1c1f25"/>${mitt(79, 17, -70, .85)}`)}</g>`],
  wow: ["Wow", part("jump", chip("#ea7a2c", "#a84a10") + part("pop", eye(33, 41, 13, 0, 0, .36) + eye(67, 41, 13, 0, 0, .36)) + line("M23 22q6-6 13-5M77 22q-6-6-13-5", 4)
    + part("drop", `<path d="M39 66a11 9 0 0 1 22 0v14a11 11 0 0 1-22 0z" fill="${MOUTH}"/><path d="M42 82a8 7 0 0 1 16 0 9 9 0 0 1-16 0z" fill="${TONGUE}"/>`))
    + part("burst", line("M8 18L1 11M92 18l7-7M4 40l-9-2M96 40l9-2", 4, "#ffd9a0"))],
  clown: ["Clown", part("wig", curl([[12, 40, 12, "#d6372f"], [9, 56, 10, "#d6372f"], [22, 25, 12, "#d6372f"], [88, 40, 12, "#d6372f"], [91, 56, 10, "#d6372f"], [78, 25, 12, "#d6372f"], [14, 37, 7, "#ef5b4d"], [86, 37, 7, "#ef5b4d"], [24, 22, 7, "#ef5b4d"], [76, 22, 7, "#ef5b4d"]]))
    + part("sway", chip("#3b82c9", "#1f4f86", { face: "#fffaf2", shade: "#e3dccd" }) + `<path d="M35 29l6 15H29zM65 29l6 15H59z" fill="#48a9d8"/><circle cx="35" cy="46" r="4.500" fill="${INK}"/><circle cx="65" cy="46" r="4.500" fill="${INK}"/>`
    + `<path d="M26 58q24 14 48 0-2 21-24 21T26 58z" fill="#d6372f"/><path d="M33 64q17 7 34 0-4 9-17 9t-17-9z" fill="#fff"/>` + `<g transform="translate(50 54)">${part("honk", `<circle r="9.500" fill="#d6372f"/><circle cx="-3" cy="-3.500" r="2.600" fill="#ffb3a8"/>`)}</g>`)
    + part("hatlet", `<path d="M50-8L62 17q-12 5-24 0z" fill="#f2c230"/><path d="M50-8L62 17q-4 2-8 2.300z" fill="#cf9a14"/><circle cx="50" cy="-8" r="5" fill="#fff"/>`)],
  sleep: ["Asleep", part("breathe", chip("#3d4c86", "#232d58", { spots: "#c9d4f5" }) + line("M27 48q7 5 14 0M59 48q7 5 14 0") + `<ellipse cx="45" cy="66" rx="5" ry="4.500" fill="${MOUTH}"/><path d="M14 33C18 14 34 5 52 8c18-2 36 10 40 30l3 12c-8-1-12-9-14-17-18-10-46-10-67 0z" fill="#6c86d9"/><path d="M52 8c18-2 36 10 40 30l3 12c-8-1-12-9-14-17-3-10-14-21-29-25z" fill="#4d63b3"/><path d="M12 35q36-19 71 0l-3 7q-32-17-65 0z" fill="#fff"/><circle cx="95" cy="53" r="7" fill="#fff"/>`
    + `<g transform="translate(54 58)">${part("bubble", `<circle cx="9" cy="9" r="11" fill="#bfe6f7" opacity=".85"/><path d="M3 5a7 7 0 0 1 5-4" fill="none" stroke="#fff" stroke-width="2.500" stroke-linecap="round"/>`)}</g>`)
    + Z(76, 14, .8, 0) + Z(88, 2, 1.100, 1)],
  rich: ["Money", bill(10, 20, -24, 0) + bill(91, 14, 28, 1) + bill(4, 66, 16, 2) + part("nod", chip("#33363d", "#17191d", { spots: "#e8b93c" }) + line("M35 62q17 13 33-3", 5) + part("shades", `<path d="M17 36h66l-2 5H19z" fill="${INK}"/><path d="M21 38h26q0 17-13 17T21 38zM53 38h26q0 17-13 17T53 38z" fill="${INK}"/><path d="M27 42l7 0-6 7zM59 42l7 0-6 7z" fill="#7f8a9c"/>`) + star(80, 34, 9, "#fff", "glint")) + bill(97, 62, -18, 3) + bill(50, 2, 8, 4)],
  bye: ["Bye", part("off", chip("#cf3f3a", "#8c2020") + line("M27 45q7-8 14 0M59 45q7-8 14 0") + `<path d="M34 57q16 5 32 0-1 14-16 14T34 57z" fill="${MOUTH}"/><path d="M41 69q9-7 18 0-4 2-9 2t-9-2z" fill="${TONGUE}"/>`)
    + `<g transform="translate(88 40)">${part("wave", `<g transform="translate(3 -14) rotate(12) scale(1.150)"><path d="M-9 12C-13 6-12 0-10-5l0-11c0-3 5-3 5 0l0-3c0-3 5-3 5 0l1 2c0-3 5-3 5 0l0 5c1-2 5-2 5 1 0 9 0 17-4 22-4 4-12 4-16 1z" fill="#fff"/><path d="M11-11c0 9 0 17-4 22-4 4-12 4-16 1 11 1 16-5 17-23z" fill="#d5d8de"/><path d="M-10 4c-6-1-9-6-8-9s5-3 6 0 2 4 5 4z" fill="#fff"/></g>`)}</g>`],
  beg: ["Please", part("plead", chip("#c4568c", "#833057") + line("M25 34q8-1 13-7M75 34q-8-1-13-7", 4) + `<circle cx="34" cy="47" r="11.500" fill="${INK}"/><circle cx="66" cy="47" r="11.500" fill="${INK}"/>` + part("shine", `<circle cx="30.500" cy="42.500" r="4.200" fill="#fff"/><circle cx="62.500" cy="42.500" r="4.200" fill="#fff"/><circle cx="38" cy="52" r="2.200" fill="#fff"/><circle cx="70" cy="52" r="2.200" fill="#fff"/>`) + line("M44 65q3-4 6 0t6 0", 3.600))
    + `<g transform="translate(50 84)">${part("pray", `<path d="M-1-15c-5 4-10 12-12 21-1 7 5 11 12 11z" fill="#fff"/><path d="M1-15c5 4 10 12 12 21 1 7-5 11-12 11z" fill="#dfe2e7"/><path d="M0-14v31" stroke="#a9aeb8" stroke-width="1.800"/>`)}</g>` + star(12, 20, 8, "#ffe08a", "wink2", 0) + star(90, 16, 6, "#ffe08a", "wink2", 1)],
  sus: ["Suspicious", part("peer", chip("#a86b35", "#6d4119") + line("M25 40l16 3", 5) + part("doubt", line("M56 27q8-6 17-2", 5)) + `<path d="M25 47h18a9 7 0 0 1-18 0z" fill="#fff"/>` + part("slide", `<circle cx="37" cy="49.500" r="3.600" fill="${INK}"/>`) + line("M25 46.500h18", 3.500) + line("M37 67q8-5 17-1", 4.500)
    ) + `<g transform="translate(66 47)">${part("glass", `<path d="M12 13l17 19" stroke="#6b4a2c" stroke-width="8" stroke-linecap="round"/><circle r="18" fill="#fff"/><circle r="18" fill="#cfeaf6" opacity=".55"/>${part("slide", `<circle cx="-3" cy="1" r="9" fill="${INK}"/><circle cx="-6" cy="-3" r="3" fill="#fff"/>`)}<path d="M-18-3Q0-13 18-3A18 18 0 0 0-18-3z" fill="#f8edd8"/><circle r="18" fill="none" stroke="#d9a63f" stroke-width="4.500"/>`)}</g>`],
  cooler: ["Cooler", part("frozen", chip("#4a8fb8", "#2b5d7c", { face: "#d9eef7", shade: "#b2d4e4" }) + line("M27 34q7-4 13-1M73 34q-7-4-13-1", 4) + eye(35, 47, 8.500, 0, 0, .35) + eye(65, 47, 8.500, 0, 0, .35) + part("chatter", `<rect x="34" y="62" width="32" height="10" rx="4" fill="#fff" stroke="${INK}" stroke-width="3"/><path d="M42 62v10M50 62v10M58 62v10" stroke="${INK}" stroke-width="2"/>`))
    + part("ice", `<path d="M8 12L20 1h72l5 9v76l-9 10H10l-7-8V22z" fill="#a9e2f8" opacity=".26"/><path d="M8 12L20 1h72l-8 11z" fill="#f2fcff" opacity=".85"/><path d="M84 12l8-11 5 9v76l-9 10z" fill="#5fb0d4" opacity=".55"/><path d="M8 12L20 1h72l5 9v76l-9 10H10l-7-8V22z" fill="none" stroke="#d9f5ff" stroke-width="2.500" stroke-linejoin="round"/><path d="M11 24v26M19 20v10M76 88h-9M60 88h-3" stroke="#fff" stroke-width="4.500" stroke-linecap="round"/>`)],
  luck: ["Good luck", part("hope", chip("#8ab52f", "#567516") + line("M26 47q8-9 15-1M57 48q7-8 14 1") + `<path d="M30 58q17 6 34 0-1 16-17 16T30 58z" fill="${MOUTH}"/><path d="M31.500 59q15.500 4.500 31 0l-1.500 5q-14 3-28 0z" fill="#fff"/>`) + star(8, 24, 9, "#ffe08a", "wink3", 0) + star(24, 4, 6, "#ffe08a", "wink3", 1)
    + `<g transform="translate(90 76)">${part("leaf", `<path d="M0-6C0-20-1-34-5-48" fill="none" stroke="#256b33" stroke-width="5" stroke-linecap="round"/><g transform="translate(-5 -53) rotate(-8) scale(.92)">${CLOVER}</g>${mitt(0, 0, 0, .9)}`)}</g>`],
};
export const IDS = Object.keys(EMOTES);
/** A bit wider than the chip, for what flies off it. */
export const drawEmote = (id) => `<svg viewBox="-8 -14 116 122" aria-hidden="true">${EMOTES[id][1]}</svg>`;

/* ---------- how the parts move ---------- */
const T = (...list) => ({ transform: list.join(" ") });
const swing = (a, b) => [T(a), T(b), T(a)];
// name of the part -> (its number) => [frames, ms, how often, delay, origin, easing]
const FOOT = "50px 92px", MID = "50px 52px";
const MOVES = {
  rock: () => [[T("rotate(-9deg) translate(0,0) scale(1.03,.96)"), T("rotate(-9deg) translate(0,-7px) scale(.98,1.03)"), T("rotate(0) translate(0,0) scale(1.03,.96)"), T("rotate(9deg) translate(0,-7px) scale(.98,1.03)"), T("rotate(9deg) translate(0,0) scale(1.03,.96)"), T("rotate(0) translate(0,-7px) scale(.98,1.03)"), T("rotate(-9deg) translate(0,0) scale(1.03,.96)")], 551, 3, 54, FOOT],
  jaw: () => [swing("scaleY(1)", "scaleY(.55)"), 184, 7, 146, "50px 56px"],
  fly: (i) => [[{ ...T("translate(0,0) scale(.3)"), opacity: 0 }, { opacity: 1, offset: .25 }, { ...T("translate(0,-20px) scale(1)"), opacity: 0 }], 551, 2, 54 + i * 184],
  sob: () => [[T("translate(0,0)"), T("translate(0,-4px) scale(.98,1.03)"), T("translate(0,0)"), T("translate(0,-4px) scale(.98,1.03)"), T("translate(0,1px) scale(1.03,.96)"), T("translate(0,0)")], 840, 2, 80, FOOT],
  wail: () => [[T("scale(.7)"), { ...T("scale(1.04,1.14)"), offset: .12 }, { ...T("scale(.96,1.06)"), offset: .6 }, T("scale(.7)")], 840, 2, 60, "50px 66px"],
  stream: () => [[{ ...T("translate(0,-10px)"), opacity: .2 }, { ...T("translate(0,0)"), opacity: 1, offset: .15 }, { ...T("translate(0,4px)"), opacity: 1, offset: .8 }, { ...T("translate(0,8px)"), opacity: .2 }], 840, 2, 60],
  puddle: () => [[T("scaleX(.1)"), T("scaleX(1)")], 1400, 1, 0, "50px 93px", "cubic-bezier(.2,.7,.4,1)"],
  shake: () => [[T("translate(-1.500px,0)"), T("translate(1.500px,-1px)"), T("translate(-1px,1px)"), T("translate(1.500px,0)"), T("translate(-1.500px,0)")], 150, 8, 0],
  puffL: (i) => [[{ ...T("translate(22px,12px) scale(.2)"), opacity: 0 }, { ...T("translate(6px,3px) scale(.9)"), opacity: 1, offset: .35 }, { ...T("translate(-9px,-12px) scale(1.250)"), opacity: 0 }], ...STEAM[i]],
  puffR: (i) => [[{ ...T("translate(-22px,14px) scale(.2)"), opacity: 0 }, { ...T("translate(-6px,3px) scale(.9)"), opacity: 1, offset: .35 }, { ...T("translate(9px,-12px) scale(1.250)"), opacity: 0 }], ...STEAM[i]],
  vein: () => [swing("scale(1)", "scale(1.350)"), 360, 2, 312, "67px 28px"],
  tremble: () => [[T("translate(-.8px,0)"), T("translate(.8px,0)"), T("translate(-.8px,0)")], 90, 14, 0],
  gulp: () => [[T("scale(1)"), { ...T("translate(0,-4px) scale(.96,1.05)"), offset: .2 }, { ...T("translate(0,3px) scale(1.080,.88)"), offset: .5 }, T("scale(1)")], 440, 1, 595, FOOT],
  dart: () => [[T("translate(0,0)"), { ...T("translate(0,0)"), offset: .38 }, { ...T("translate(6px,0)"), offset: .46 }, { ...T("translate(6px,0)"), offset: .9 }, T("translate(0,0)")], 1050, 1, 0],
  chatter: () => [swing("translate(0,0)", "translate(0,1.500px)"), 130, 9, 0],
  roll: (i) => [[{ ...T("translate(0,-5px) scale(.2)"), opacity: 0 }, { ...T("translate(0,0) scale(1)"), opacity: 1, offset: .3 }, { ...T("translate(0,4px) scale(1)"), opacity: 1, offset: .55 }, { ...T("translate(0,34px) scale(.9)"), opacity: 0 }], 900, 1, i * 160, "", "ease-in"],
  lean: () => [[T("rotate(0)"), T("rotate(4deg)"), T("rotate(4deg)"), T("rotate(-2deg)"), T("rotate(0)")], 1200, 1, 0, FOOT],
  brow: () => [[T("translate(0,3px)"), { ...T("translate(0,-4px)"), offset: .4 }, { ...T("translate(0,-4px)"), offset: .7 }, T("translate(0,3px)")], 900, 1, 70],
  doubt: () => [[T("translate(0,4px)"), { ...T("translate(0,4px)"), offset: .35 }, { ...T("translate(0,-6px) rotate(-5deg)"), offset: .6 }, { ...T("translate(0,-6px) rotate(-5deg)"), offset: .85 }, T("translate(0,0)")], 1210, 1, 0, "box"],
  stroke: () => [swing("translate(-3px,1px) rotate(-5deg)", "translate(6px,-1px) rotate(5deg)"), 450, 2, 70],
  dot: (i) => [[{ ...T("scale(0)"), opacity: 0 }, { ...T("scale(1.200)"), opacity: 1 }, { ...T("scale(1)"), opacity: 1 }], 240, 1, 230 + i * 230, "box"],
  bow: () => [[T("rotate(0)"), { ...T("rotate(0)"), offset: .2 }, { ...T("rotate(-9deg) translate(0,3px)"), offset: .38 }, { ...T("rotate(-9deg) translate(0,3px)"), offset: .62 }, T("rotate(0)")], 1000, 1, 0, FOOT],
  hat: () => [[T("translate(-7px,11px) rotate(-14deg)"), { ...T("translate(-7px,11px) rotate(-14deg)"), offset: .2 }, { ...T("translate(5px,-9px) rotate(13deg)"), offset: .36 }, { ...T("translate(5px,-7px) rotate(13deg)"), offset: .62 }, { ...T("translate(-7px,12px) rotate(-14deg)"), offset: .92 }, T("translate(-7px,11px) rotate(-14deg)")], 1000, 1, 0, MID],
  jump: () => [[T("scale(1.080,.88)"), T("translate(0,-9px) scale(.95,1.070)"), T("translate(0,0) scale(1.040,.95)"), T("scale(1)")], 460, 1, 180, FOOT, "ease-out"],
  pop: () => [[T("scale(.35)"), T("scale(1.250)"), T("scale(.95)"), T("scale(1.060)"), T("scale(1)")], 560, 1, 190, "50px 42px", "ease-out"],
  drop: () => [[T("scale(.6,.15)"), { ...T("scale(1.100,1.200)"), offset: .35 }, { ...T("scale(1,1.050)"), offset: .7 }, T("scale(1)")], 600, 1, 122, "50px 60px", "ease-out"],
  burst: () => [[{ ...T("scale(.6)"), opacity: 0 }, { ...T("scale(1)"), opacity: 1 }, { ...T("scale(1.120)"), opacity: 0 }], 620, 1, 22, MID],
  wig: () => [swing("rotate(-5deg) scale(1)", "rotate(5deg) scale(1.040)"), 700, 2, 60, FOOT],
  sway: () => [swing("rotate(-7deg)", "rotate(7deg)"), 700, 2, 0, FOOT],
  hatlet: () => [swing("rotate(-10deg)", "rotate(10deg)"), 700, 2, 90, FOOT],
  honk: () => [[T("scale(1)"), { ...T("scale(.66,.78)"), offset: .12 }, { ...T("scale(.7,.8)"), offset: .24 }, { ...T("scale(1.400,1.300)"), offset: .42 }, { ...T("scale(1)"), offset: .62 }, T("scale(1)")], 700, 2, 160, ""],
  breathe: () => [[T("scale(1) rotate(0)"), { ...T("scale(.98,1.060) rotate(-2deg)"), offset: .3 }, { ...T("scale(1.030,.95) rotate(4deg)"), offset: .75 }, T("scale(1) rotate(0)")], 1150, 1, 0, FOOT],
  bubble: () => [[T("scale(.25)"), { ...T("scale(1.250)"), offset: .32 }, { ...T("scale(1.050)"), offset: .42 }, { ...T("scale(.3)"), offset: .9 }, T("scale(1)")], 1050, 1, 0, ""],
  zed: (i) => [[{ ...T("translate(-10px,12px) scale(.3)"), opacity: 0 }, { ...T("translate(-2px,2px) scale(1)"), opacity: 1, offset: .4 }, { ...T("translate(5px,-9px) scale(1.150)"), opacity: 0 }], 900, 1, i * 300],
  nod: () => [swing("rotate(-4deg)", "rotate(4deg) translate(0,-2px)"), 500, 2, 120, FOOT],
  shades: () => [[T("translate(0,-46px) rotate(-10deg)"), T("translate(0,2px)"), T("translate(0,0)")], 420, 1, 250, MID, "ease-in"],
  glint: () => [[T("scale(0) rotate(0)"), T("scale(1.200) rotate(60deg)"), T("scale(0) rotate(110deg)")], 460, 1, 460, "box"],
  bill: (i) => [[{ ...T("translate(-5px,-34px) rotate(-30deg)"), opacity: 0 }, { ...T("translate(6px,-14px) rotate(26deg)"), opacity: 1 }, { ...T("translate(-6px,8px) rotate(-24deg)"), opacity: 1 }, { ...T("translate(4px,30px) rotate(20deg)"), opacity: 0 }], 660, 1, 420 + i * 30],
  off: () => [[T("rotate(-3deg)"), { ...T("rotate(3deg)"), offset: .13 }, { ...T("rotate(-3deg)"), offset: .26 }, { ...T("rotate(3deg)"), offset: .38 }, { ...T("translate(-7px,0) rotate(-22deg)"), opacity: 1, offset: .47 }, { ...T("translate(95px,0) rotate(300deg)"), opacity: 0 }], 1500, 1, 0, MID, "ease-in"],
  wave: () => [[T("rotate(-22deg)"), { ...T("rotate(20deg)"), offset: .13 }, { ...T("rotate(-22deg)"), offset: .26 }, { ...T("rotate(20deg)"), opacity: 1, offset: .4 }, { ...T("translate(16px,-4px) scale(.4)"), opacity: 0, offset: .52 }, { ...T("scale(.4)"), opacity: 0 }], 1500, 1, 0, "0px 8px"],
  plead: () => [swing("translate(0,0) scale(1)", "translate(0,3px) scale(1.030,.95)"), 495, 2, 41, FOOT],
  pray: () => [swing("translate(0,0)", "translate(0,-6px)"), 248, 4, 41],
  shine: () => [[T("translate(-.8px,0)"), T("translate(.8px,.6px)"), T("translate(-.8px,0)")], 240, 5, 0],
  wink2: (i) => [[T("scale(0)"), T("scale(1.100)"), T("scale(0)")], 640, 2, i * 200, "box"],
  peer: () => [[T("translate(0,0)"), { ...T("translate(2px,1px) scale(1.020)"), offset: .35 }, { ...T("translate(4px,1px) scale(1.060) rotate(3deg)"), offset: .6 }, { ...T("translate(4px,1px) scale(1.060) rotate(3deg)"), offset: .85 }, T("translate(0,0)")], 1210, 1, 0, FOOT],
  slide: () => [[T("translate(-3px,0)"), { ...T("translate(-3px,0)"), offset: .4 }, { ...T("translate(6px,0)"), offset: .58 }, { ...T("translate(6px,0)"), offset: .85 }, T("translate(-3px,0)")], 1210, 1, 0],
  glass: () => [[T("translate(20px,26px) scale(.8)"), { ...T("translate(0,0) scale(1)"), offset: .2 }, { ...T("translate(0,0) scale(1)"), offset: .35 }, { ...T("translate(-2px,-1px) scale(1.160)"), offset: .6 }, { ...T("translate(-2px,-1px) scale(1.160)"), offset: .85 }, T("translate(0,0) scale(1)")], 1210, 1, 0, "", "ease-out"],
  frozen: () => [[T("translate(-1px,0)"), T("translate(1px,0)"), T("translate(-1px,0)")], 80, 12, 0],
  ice: () => [[{ ...T("translate(0,-60px)"), opacity: 0 }, { ...T("translate(0,3px)"), opacity: 1 }, { ...T("translate(0,0)"), opacity: 1 }], 260, 1, 215, "", "ease-in"],
  hope: () => [[T("translate(0,0)"), { ...T("translate(0,3px) scale(1.030,.95)"), offset: .3 }, { ...T("translate(0,-5px) scale(.98,1.030)"), offset: .55 }, T("translate(0,0)")], 600, 1, 60, FOOT],
  leaf: () => [[T("translate(-14px,22px) scale(.3) rotate(-30deg)"), { ...T("scale(1.200) rotate(6deg)"), offset: .236 }, { ...T("scale(.98) rotate(-6deg)"), offset: .33 }, { ...T("scale(1.200) rotate(7deg)"), offset: .407 }, { ...T("scale(1) rotate(-7deg)"), offset: .56 }, { ...T("scale(1) rotate(6deg)"), offset: .74 }, T("scale(1) rotate(0)")], 1400, 1, 0, ""],
  wink3: (i) => [[T("scale(0)"), T("scale(1.150)"), T("scale(0)"), T("scale(.9)"), T("scale(0)")], 900, 1, 330 + i * 240, "box"],
  teeth: () => [swing("scaleX(1)", "scaleX(.93)"), 300, 4, 0, "50px 65px"],
};
/** Sets a drawing in motion, from drawEmote. Returns how to stop it: then it is at rest again. */
export function play(svg, times = 1) {
  const all = [];
  for (const e of svg.querySelectorAll("[data-m]")) {
    const make = MOVES[e.dataset.m];
    if (!make) continue;
    const [frames, ms, often, delay = 0, origin = "", easing = "ease-in-out"] = make(+e.dataset.i || 0);
    e.style.transformBox = origin === "box" ? "fill-box" : "view-box";
    e.style.transformOrigin = origin === "box" ? "center" : origin || "0 0";
    all.push(e.animate(frames.map((f) => ({ easing, ...f })), { duration: ms, iterations: often * times, delay, fill: "both" }));
  }
  return () => all.forEach((a) => a.cancel());
}
