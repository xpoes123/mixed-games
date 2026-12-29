// What this browser remembers of the tables it was at, so that the way back is one press. For each: the link's code, the person's own name, what they
// asked for last, and what they were told when they left. Never a PIN, and nothing about others. Who they are is in the cookie, which no script can read.
const KEY = "poker.tables", MOST = 12;

function all() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(list) ? list.filter((t) => typeof t?.code === "string") : [];
  } catch { return []; } // storage blocked: the page works, it only knows less
}
const save = (list) => { try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MOST))); } catch { /* blocked */ } };

/** {code, name, seated, asked, left, until}. seated: had a place here when it was last seen. asked: "seat", "back" or "watch". until: when they may ask again. */
export const recall = (code) => all().find((t) => t.code === code) || {};
export const keep = (code, what) => save([{ ...recall(code), code, ...what }, ...all().filter((t) => t.code !== code)]);
export const forget = (code) => save(all().filter((t) => t.code !== code));
/** Every table it knows, the last one first. */
export const known = () => all().map((t) => t.code);
/** What they called themselves last, for the next table. */
export const lastName = () => all().find((t) => t.name)?.name || "";
