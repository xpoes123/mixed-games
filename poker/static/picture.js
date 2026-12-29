// Pictures of the players: a photo, or one of twelve drawn faces. A photo is cut to a small square here, in this browser, and written anew as a JPEG,
// so nothing else of the file ever leaves it; the server takes it apart once more (photo.py). State only names a picture. A photo is fetched once, by its
// random id, and drawn on a canvas: no address of it is in the page. This browser keeps your own for the next table.
import { button, dialog, el, run, toast } from "./panel.js";
import { INK, eye, line } from "./moods.js";
import { isHidden, onHide } from "./hide.js";
import { base } from "./net.js";

/* ---------- the drawn ones, 100 by 100, cut round ---------- */
const bg = (c) => `<path d="M0 0h100v100H0z" fill="${c}"/>`;
const E2 = (x1, x2, y, r = 7, p = .62) => eye(x1, y, r, 0, 0, p) + eye(x2, y, r, 0, 0, p);
export const FACES = {
  fox: ["Fox", bg("#2d6a6a") + `<path d="M14 12l26 20H60L86 12c3 16 2 30-2 40L50 92 16 52c-4-10-5-24-2-40z" fill="#e8772e"/><path d="M20 22l13 12-14 10zM80 22L67 34l14 10z" fill="${INK}"/><path d="M16 52c12-4 26 0 34 14 8-14 22-18 34-14L50 92z" fill="#fff4e2"/>${E2(34, 66, 48, 6, .7)}<path d="M43 80h14l-7 9z" fill="${INK}"/>`],
  frog: ["Frog", bg("#d9a441") + `<circle cx="28" cy="31" r="17" fill="#4f9d4a"/><circle cx="72" cy="31" r="17" fill="#4f9d4a"/><path d="M50 28c28 0 42 14 42 34S74 96 50 96 8 82 8 62s14-34 42-34z" fill="#4f9d4a"/><path d="M12 68c10 12 66 12 76 0-2 18-18 28-38 28S14 86 12 68z" fill="#cfe6a4"/>${E2(28, 72, 30, 11, .55)}${line("M18 62q32 18 64 0", 5)}<circle cx="44" cy="52" r="2" fill="${INK}"/><circle cx="56" cy="52" r="2" fill="${INK}"/>`],
  owl: ["Owl", bg("#33406f") + `<path d="M16 14q16 8 34 8t34-8c4 20 6 34 2 50-4 20-20 32-36 32S18 84 14 64c-4-16-2-30 2-50z" fill="#8c6239"/><path d="M30 78q20 12 40 0-6 18-20 18T30 78z" fill="#d9b98a"/><circle cx="33" cy="46" r="18" fill="#f3e2c2"/><circle cx="67" cy="46" r="18" fill="#f3e2c2"/>${E2(33, 67, 46, 12, .6)}<path d="M43 58h14l-7 14z" fill="#f0a52c"/>`],
  cat: ["Cat", bg("#b7505a") + `<path d="M14 10l24 16h24L86 10c4 18 6 34 4 48C87 82 70 94 50 94S13 82 10 58c-2-14 0-30 4-48z" fill="#3b3f49"/><path d="M20 21l12 9-13 11zM80 21l-12 9 13 11z" fill="#e79aa0"/><ellipse cx="33" cy="52" rx="10" ry="9" fill="#d8e45a"/><ellipse cx="67" cy="52" rx="10" ry="9" fill="#d8e45a"/><ellipse cx="33" cy="52" rx="3" ry="8" fill="${INK}"/><ellipse cx="67" cy="52" rx="3" ry="8" fill="${INK}"/><path d="M45 66h10l-5 6z" fill="#e79aa0"/>${line("M50 72q-3 8-11 5M50 72q3 8 11 5", 3, "#d5d8de")}${line("M8 62l16 4M8 74l16-2M92 62l-16 4M92 74l-16-2", 2, "#d5d8de")}`],
  bear: ["Bear", bg("#5d8a5a") + `<circle cx="20" cy="24" r="14" fill="#7a4b2a"/><circle cx="80" cy="24" r="14" fill="#7a4b2a"/><circle cx="20" cy="24" r="7" fill="#c08a5c"/><circle cx="80" cy="24" r="7" fill="#c08a5c"/><circle cx="50" cy="56" r="40" fill="#7a4b2a"/><ellipse cx="50" cy="72" rx="21" ry="17" fill="#d9ae80"/><ellipse cx="50" cy="63" rx="9" ry="6.500" fill="${INK}"/>${line("M50 69v6M42 79q8 6 16 0", 3.500)}${E2(33, 67, 47, 6, .75)}`],
  donkey: ["Donkey", bg("#caa24a") + `<path d="M30 40C14 30 8 14 14 0c12 4 22 18 26 34zM70 40c16-10 22-26 16-40-12 4-22 18-26 34z" fill="#7d838f"/><path d="M29 32C20 25 16 14 17 7c7 4 13 13 17 23zM71 32c9-7 13-18 12-25-7 4-13 13-17 23z" fill="#e6b7ae"/><path d="M50 20c18 0 26 12 26 28 0 12-4 20-6 30H30c-2-10-6-18-6-30 0-16 8-28 26-28z" fill="#8f95a1"/><path d="M42 12q8-8 16 0l-3 18q-5 4-10 0z" fill="${INK}"/><rect x="24" y="62" width="52" height="36" rx="18" fill="#eceef1"/><ellipse cx="40" cy="74" rx="3.500" ry="4.500" fill="${INK}"/><ellipse cx="60" cy="74" rx="3.500" ry="4.500" fill="${INK}"/>${line("M38 87q12 7 24 0", 3.500)}${E2(36, 64, 46, 7, .6)}`],
  fish: ["Fish", bg("#2f6f9f") + `<path d="M70 50L96 28c-3 16-3 30 0 46z" fill="#e9852d"/><path d="M34 26q14-18 32-12-2 12-10 18zM38 78q8 14 24 12-2-12-10-16z" fill="#e9852d"/><path d="M4 52C14 26 56 16 78 50 58 86 14 80 4 52z" fill="#f5a83c"/><path d="M48 28q12 22 0 48l-9 2q12-26 0-52z" fill="#fff3df"/>${eye(25, 45, 9, 0, 0, .6)}${line("M8 60q8 4 13-1", 3.500)}<circle cx="12" cy="20" r="4" fill="#a9d8f0"/><circle cx="22" cy="10" r="3" fill="#a9d8f0"/>`],
  shark: ["Shark", bg("#1f4f63") + `<path d="M50 2c6 8 9 14 10 22 20 5 30 20 30 40 0 22-18 34-40 34S10 86 10 64c0-20 10-35 30-40 1-8 4-14 10-22z" fill="#7f97a8"/><path d="M14 74c8-12 20-16 36-16s28 4 36 16c-4 16-18 24-36 24S18 90 14 74z" fill="#eef3f6"/><path d="M24 70q26-12 52 0-6 18-26 18T24 70z" fill="#5a1822"/><path d="M25 69l6 9 5-12 6 10 5-12h6l5 12 6-10 5 12 6-9q-25-11-50 0z" fill="#fff"/>${line("M24 40l14 6M76 40l-14 6", 5)}<circle cx="33" cy="50" r="4.500" fill="${INK}"/><circle cx="67" cy="50" r="4.500" fill="${INK}"/>`],
  whale: ["Whale", bg("#e08e79") + `<path d="M8 58c0-22 18-32 38-32 24 0 38 14 40 34 6-2 10-8 10-16 8 14 2 30-12 34-6 12-20 18-38 18C22 96 8 80 8 58z" fill="#3c6fb0"/><path d="M9 64c16 8 44 8 60 24-6 5-14 8-23 8C24 96 10 82 9 64z" fill="#e6eef6"/>${line("M20 74q10 3 18 8M16 82q8 2 14 7", 2.500, "#a9bccf")}${eye(30, 54, 6.500, 0, 0, .7)}<path d="M44 22c0-8-6-12-12-11 2-7 12-8 15 0 3-8 13-7 15 0-6-1-12 3-12 11z" fill="#d9f1fb"/>`],
  penguin: ["Penguin", bg("#7fb4d6") + `<path d="M50 6c26 0 38 20 38 48v46H12V54C12 26 24 6 50 6z" fill="#272c37"/><path d="M50 40c6-12 30-10 30 12 0 14-6 20-6 48H26c0-28-6-34-6-48 0-22 24-24 30-12z" fill="#fff"/>${E2(36, 64, 50, 6, .8)}<path d="M38 60q12-7 24 0-4 13-12 13T38 60z" fill="#f0a52c"/>${line("M40 62q10 4 20 0", 2.500, "#b87310")}`],
  robot: ["Robot", bg("#6c4aa0") + `<path d="M50 6v16" stroke="#c6ccd6" stroke-width="5"/><circle cx="50" cy="8" r="6" fill="#f0584a"/><rect x="4" y="44" width="12" height="24" rx="4" fill="#8b93a1"/><rect x="84" y="44" width="12" height="24" rx="4" fill="#8b93a1"/><rect x="13" y="20" width="74" height="70" rx="14" fill="#c6ccd6"/><path d="M13 70h74v6a14 14 0 0 1-14 14H27a14 14 0 0 1-14-14z" fill="#a3abb9"/><rect x="22" y="32" width="56" height="26" rx="10" fill="${INK}"/><circle cx="37" cy="45" r="7" fill="#5fe0c8"/><circle cx="63" cy="45" r="7" fill="#5fe0c8"/><rect x="32" y="67" width="36" height="12" rx="3" fill="${INK}"/><path d="M41 67v12M50 67v12M59 67v12" stroke="#c6ccd6" stroke-width="2.500"/>`],
  ghost: ["Ghost", bg("#3a3f55") + `<path d="M50 8c24 0 36 18 36 42v48l-12-9-12 9-12-9-12 9-12-9-12 9V50C14 26 26 8 50 8z" fill="#f3f4f8"/><path d="M50 8c24 0 36 18 36 42v48l-12-9c4-30 6-66-24-81z" fill="#d5d8e4"/><ellipse cx="37" cy="44" rx="6.500" ry="9" fill="${INK}"/><ellipse cx="63" cy="44" rx="6.500" ry="9" fill="${INK}"/><ellipse cx="50" cy="65" rx="7" ry="9" fill="${INK}"/><circle cx="27" cy="57" r="5" fill="#f2a5b0" opacity=".8"/><circle cx="73" cy="57" r="5" fill="#f2a5b0" opacity=".8"/>`],
};

/* ---------- drawing one: a face by its name, a photo by its id ---------- */
const SIDE = 128, MOST = 12 * 1024; // what the server takes, photo.py
const photos = new Map(); // id -> ImageBitmap, or the promise of one
let table = ""; // the link's code: photos belong to the table you are at
async function load(id) {
  const r = await fetch(`${base(table)}/picture/${encodeURIComponent(id)}`, { cache: "no-store", signal: AbortSignal.timeout(10_000) });
  if (!r.ok) throw new Error("photo");
  return createImageBitmap(await r.blob());
}
function photo(id) {
  if (!photos.has(id)) photos.set(id, load(id).then((b) => { photos.set(id, b); return b; }, () => { setTimeout(() => photos.delete(id), 3000); return null; })); // asked again later, with a new state
  return photos.get(id);
}
function paint(canvas, bitmap) { canvas.width = canvas.height = SIDE; if (bitmap) canvas.getContext("2d").drawImage(bitmap, 0, 0, SIDE, SIDE); canvas.hidden = !bitmap; }
/** Changes what a .pic shows, only if it is something else. ref: a face, an id, or null for nothing. */
export function setPic(node, ref) {
  ref ||= "";
  if (node.dataset.ref === ref && !(ref && node.firstChild?.hidden && !photos.has(ref))) return;
  node.dataset.ref = ref;
  node.hidden = !ref;
  if (!ref) return node.replaceChildren();
  if (Object.hasOwn(FACES, ref)) { node.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true">${FACES[ref][1]}</svg>`; return; }
  const canvas = el("canvas", { "aria-hidden": "true" }), got = photo(ref);
  canvas.hidden = true;
  node.replaceChildren(canvas);
  if (got instanceof Promise) got.then((b) => paint(canvas, b)); else paint(canvas, got);
}
export const pic = (ref) => { const node = el("span", { class: "pic" }); setPic(node, ref); return node; };
/** What I see of somebody: not what I have hidden. */
export const picOf = (p) => isHidden(p.id) ? null : p.picture;

/* ---------- your own, kept in this browser ---------- */
const KEPT = "poker.picture", AT = "poker.picture.at";
const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const write = (key, v) => { try { if (v) localStorage.setItem(key, JSON.stringify(v)); else localStorage.removeItem(key); } catch { /* storage blocked: only for this table */ } };
const bytesOf = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const kept = () => { const text = read(KEPT); return typeof text === "string" && text.length < 2 * MOST ? text : null; };
async function sendPhoto(bytes, again) {
  const r = await fetch(`${base(table)}/picture${again ? "?again=1" : ""}`, { method: "POST", body: bytes, headers: { "Content-Type": "image/jpeg" }, cache: "no-store", signal: AbortSignal.timeout(10_000) }).catch(() => { throw new Error("offline"); });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "server");
  return true;
}
let sending = false;
/** Photos are only in the server's memory. When it has started anew, the page of whoever had one there sends it again. */
function keepUp(state) {
  const mine = state.people.find((p) => p.id === state.you.id)?.picture, at = read(AT) || {};
  if (mine && !Object.hasOwn(FACES, mine)) { if (at.code !== table || at.boot !== state.boot) write(AT, { code: table, boot: state.boot }); return; }
  if (at.code !== table || sending) return;
  const own = !mine && state.table.throws && at.boot !== state.boot && kept();
  if (!own) { if (mine || at.boot === state.boot) write(AT, null); return; }
  sending = true;
  sendPhoto(bytesOf(own), true).catch((e) => { if (e.message !== "offline") write(AT, null); }).finally(() => { sending = false; });
}

/* ---------- at the seats: beside the plate, on its outer side, a little behind it ---------- */
/** table: the element the table is in. A picture never moves: while a card or a word needs its place it is not there. */
export function mountPictures(root, code) {
  table = code;
  const stage = root.querySelector(".stage"), seats = [...root.querySelectorAll(".seat")], layer = el("div", { class: "pics", "aria-hidden": "true" });
  const nodes = seats.map(() => pic(null));
  layer.append(...nodes); stage.append(layer);
  let state = null, later = 0;
  const box = (e) => e.getBoundingClientRect();
  function place() {
    const a = box(layer), k = a.width / parseFloat(getComputedStyle(layer).width);
    if (!k) return;
    const room = box(root), taken = nodes.some((n) => !n.hidden) ? [...root.querySelectorAll(".card, .chips:not(.ghost)>*, .dealer:not(.off), .under>*, .side, .later>button, .made, .bar, .pills, .choose, .pot:not(.off), .msg.on>span, .stake:not(.off)"), ...document.querySelectorAll("#notices .notice > *")].map(box).filter((r) => r.width && r.height) : [];
    nodes.forEach((n, i) => {
      if (n.hidden) return;
      const p = box(seats[i].querySelector(".plate")), left = (p.left + p.right) / 2 <= (room.left + room.right) / 2 + 2, tuck = p.height * .1;
      const beside = Math.min(p.height * .86, (left ? p.left - Math.max(0, room.left) : Math.min(innerWidth, room.right) - p.right) + tuck - 2);
      const below = beside < 18; let size, x, y, free; // a phone's seats reach its edge: then it hangs under the plate
      for (size of below ? [p.height * .86, p.height * .62] : [beside]) { // smaller, where a bet or a card is close
        x = below ? (p.left + p.right - size) / 2 : left ? p.left + tuck - size : p.right - tuck; y = below ? p.bottom - tuck : p.top + (p.height - size) / 2; const m = size * .1;
        free = size >= 18 && !taken.some((t) => t.left < x + size - m && t.right > x + m && t.top < y + size - m && t.bottom > y + m);
        if (free) break;
      }
      n.classList.toggle("off", !free);
      if (size > 0) Object.assign(n.style, { left: `${(x - a.left) / k}px`, top: `${(y - a.top) / k}px`, width: `${size / k}px`, height: `${size / k}px` });
    });
  }
  const soon = () => { clearTimeout(later); place(); later = setTimeout(place, 450); }; // and when what is moving now has come to rest
  const watch = new ResizeObserver(soon);
  watch.observe(stage);
  const draw = () => { seats.forEach((_, i) => { const p = state.people.find((x) => x.seat === i); setPic(nodes[i], p && picOf(p)); }); soon(); };
  const quiet = onHide(() => state && draw());
  const ticking = setInterval(() => { if (!document.hidden && nodes.some((n) => !n.hidden)) place(); }, 500); // cards are dealt and shown between two states too
  return {
    update(next) {
      state = next;
      const used = new Set(next.people.map((p) => p.picture));
      for (const id of photos.keys()) if (!used.has(id)) { photos.get(id).close?.(); photos.delete(id); }
      keepUp(next);
      draw();
    },
    destroy() { clearTimeout(later); clearInterval(ticking); watch.disconnect(); quiet(); layer.remove(); photos.clear(); },
  };
}

/* ---------- choosing ---------- */
const touch = matchMedia("(pointer: coarse)");
const REFUSED = { slow_down: "Wait half a minute before the next change.", illegal: "Pictures are off at this table.", too_big: "That picture is too large.", invalid: "That is not a picture this table takes." };
/** Your picture: a photo, a face, or none. Shown to the whole table. */
export function askPicture(send, now) {
  const mine = () => now().people.find((p) => p.id === now().you.id)?.picture || null, had = mine(), own = kept();
  let d;
  const face = async (id, from) => { if (await run(send("picture", { face: id }), from, null, REFUSED)) d.close(); };
  const put = async (bytes, from) => { if (await run(sendPhoto(bytes), from, null, REFUSED)) { d.close(); return true; } };
  const files = (more) => { const input = el("input", { type: "file", accept: "image/*", hidden: true, ...more }); input.onchange = () => { const f = input.files[0]; input.value = ""; if (f) cut(f); }; return input; };
  const album = files({}), camera = files({ capture: "user" });
  const grid = el("div", { class: "twelve", role: "group", "aria-label": "Drawn pictures" }, Object.keys(FACES).map((id) => {
    const b = el("button", { type: "button", "aria-label": FACES[id][0], title: FACES[id][0], "aria-pressed": String(had === id), onclick: () => face(id, b) }, pic(id));
    return b;
  }));
  const last = el("canvas", { "aria-hidden": "true" }), again = own && !(had && !Object.hasOwn(FACES, had)) && el("button", { type: "button", class: "btn wide lastone", onclick: () => put(bytesOf(own), again) }, el("span", { class: "pic" }, last), "Use your last photo");
  if (again) createImageBitmap(new Blob([bytesOf(own)], { type: "image/jpeg" })).then((b) => paint(last, b), () => { again.hidden = true; });
  const none = had && button("No picture", () => face(null, none), "btn wide");
  const first = el("div", { class: "picking" }, again, el("div", { class: touch.matches ? "pair" : "" }, button("Choose a photo", () => album.click(), touch.matches ? "btn white" : "btn white wide"), touch.matches && button("Take one", () => camera.click())), album, camera, grid, none,
    el("p", { class: "note" }, "Everybody at this table sees it. It is deleted when you leave."));
  const second = el("div", { class: "picking", hidden: true });
  d = dialog("Your picture", first, second);
  d.classList.add("picture");

  async function cut(file) {
    let img;
    try { img = await createImageBitmap(file, { imageOrientation: "from-image" }); } catch { return toast("This browser cannot read that file as a picture."); }
    const small = Math.min(img.width, img.height), view = el("canvas", { width: 528, height: 528, tabindex: "0", role: "img", "aria-label": "Your photo. Drag it, or use the arrow keys" });
    if (small < 32) return toast("That picture is too small.");
    let zoom = 1, x = img.width / 2, y = img.height / 2; // the middle of the cut, in the photo's own pixels
    const span = () => small / zoom, fit = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
    const slide = el("input", { type: "range", class: "vol", min: 1, max: 5, step: .02, value: 1, "aria-label": "Zoom", oninput: () => { zoom = +slide.value; draw(); } });
    const onto = (canvas, side) => { const g = canvas.getContext("2d"), s = span(); g.imageSmoothingQuality = "high"; g.fillStyle = "#fff"; g.fillRect(0, 0, side, side); g.drawImage(img, x - s / 2, y - s / 2, s, s, 0, 0, side, side); return g; };
    function draw() {
      const h = span() / 2;
      x = fit(x, h, img.width - h); y = fit(y, h, img.height - h);
      const g = onto(view, view.width), r = view.width / 2;
      g.fillStyle = "#0b0c0eb8"; g.beginPath(); g.rect(0, 0, 2 * r, 2 * r); g.arc(r, r, r - 4, 0, 7, true); g.fill("evenodd");
    }
    const to = (z) => { zoom = fit(z, 1, 5); slide.value = zoom; draw(); };
    const fingers = new Map(), per = () => span() / view.getBoundingClientRect().width;
    view.onpointerdown = (e) => { view.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); };
    view.onpointermove = (e) => {
      const was = fingers.get(e.pointerId);
      if (!was) return;
      const other = [...fingers].find(([id]) => id !== e.pointerId)?.[1], far = (p) => Math.hypot(p[0] - other[0], p[1] - other[1]), k = per() / fingers.size;
      x -= (e.clientX - was[0]) * k; y -= (e.clientY - was[1]) * k;
      fingers.set(e.pointerId, [e.clientX, e.clientY]);
      to(other ? zoom * far([e.clientX, e.clientY]) / Math.max(1, far(was)) : zoom);
    };
    view.onpointerup = view.onpointercancel = (e) => fingers.delete(e.pointerId);
    view.onwheel = (e) => { e.preventDefault(); to(zoom * Math.exp(-e.deltaY / 600)); };
    view.onkeydown = (e) => { const step = span() / 20, go = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key]; if (go) { e.preventDefault(); x += go[0]; y += go[1]; draw(); } };
    const use = button("Use it", async () => {
      const bytes = await shrink(onto);
      if (bytes && await put(bytes, use)) write(KEPT, btoa(String.fromCharCode(...bytes)));
    }, "btn white");
    second.replaceChildren(view, slide, el("div", { class: "pair" }, button("Back", () => { second.hidden = true; first.hidden = false; }), use));
    first.hidden = true; second.hidden = false;
    draw(); view.focus({ preventScroll: true });
  }
}
/** The cut as a JPEG that the server takes: first less quality, then fewer pixels. */
async function shrink(onto) {
  for (const side of [SIDE, 96]) for (let q = .86; q > .3; q -= .12) {
    const c = el("canvas", { width: side, height: side });
    onto(c, side);
    const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", q));
    if (blob && blob.type === "image/jpeg" && blob.size <= MOST) return new Uint8Array(await blob.arrayBuffer());
  }
  toast("That picture could not be made small enough.");
}
