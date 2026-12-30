// What this browser remembers of the tables it was at, so that the way back is one press. For each: the link's code, the person's own name, what they
// asked for last, what they were told when they left, and the table's title, for when it is closed. Never a PIN, and nothing about others. Who they are is in the cookie, which no script can read.
const KEY = "poker.tables", MOST = 12;

function all() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(list) ? list.filter((t) => typeof t?.code === "string") : [];
  } catch { return []; } // storage blocked: the page works, it only knows less
}
const save = (list) => { try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MOST))); } catch { /* blocked */ } };

/** {code, name, title, seated, asked, left, shut}. shut: when it was found closed. seated: had a place here when it was last seen. asked: "seat", "back" or "watch". */
export const recall = (code) => all().find((t) => t.code === code) || {};
export const keep = (code, what) => save([{ ...recall(code), code, ...what }, ...all().filter((t) => t.code !== code)]);
export const forget = (code) => save(all().filter((t) => t.code !== code));
/** The table is closed for good. Its title stays, so that the start page can offer the hands this browser kept of it. */
export const shut = (code) => { const { title, name, shut, off } = recall(code); if (title) save(all().map((t) => (t.code === code ? { code, title, name, shut: shut || Date.now(), ...(off && { off: true }) } : t))); else forget(code); };
/** Not in the list on the start page any more, in its place among the others. `when`: which end of the table was taken off, for it can be opened and ended again. */
export const offList = (code, when) => save(all().map((t) => (t.code === code ? { ...t, off: when } : t)));
/** Every table it knows, the last one first. */
export const known = () => all().map((t) => t.code);
/** What they called themselves last, for the next table. */
export const lastName = () => all().find((t) => t.name)?.name || "";
