// One person's emotes, throws and picture, hidden for me alone. Kept in this browser, by the id they have at the table; nobody is told.
const KEY = "poker.hidden", MOST = 60, heard = new Set();
let ids = [];
try { const kept = JSON.parse(localStorage.getItem(KEY)); if (Array.isArray(kept)) ids = kept.filter((id) => typeof id === "string"); } catch { /* storage blocked: until the page is closed */ }
export const isHidden = (id) => ids.includes(id);
export function hide(id, on) {
  ids = ids.filter((x) => x !== id);
  if (on) ids = [id, ...ids].slice(0, MOST);
  try { localStorage.setItem(KEY, JSON.stringify(ids)); } catch { /* blocked */ }
  for (const f of heard) f(id);
}
/** f(id) after every change. Returns how to stop listening. */
export const onHide = (f) => { heard.add(f); return () => heard.delete(f); };
