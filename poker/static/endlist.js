// The end of a table from the list on the start page, and closing one where nothing was played, from there and from the settings.
// What the button does is asked of the server when it is pressed: the list may have been open for an hour.
import { ask, askEnd, button, copy, el, toast, why } from "./panel.js";
import { ending, post } from "./net.js";
import { keep, offList, recall, shut } from "./mine.js";
import { countHands } from "./myhands.js";
import { num, setCents } from "./money.js";

const people = (n, one, many) => (n === 1 ? `1 other ${one}` : `${n} others ${many}`);

/** Close a table where nothing was played. others: who sits or watches there besides the host. asking: who wants in. close(): does it. */
export const askClose = (title, { others, asking }, close) => ask({
  title: `Close ${title}?`, ok: "Close the table", danger: true, onOk: close,
  body: `${[others && `${people(others, "is", "are")} there.`, asking && `${asking === 1 ? "1 person wants" : `${asking} people want`} to come in.`, "No hand was played, so there are no results. It is gone for everybody, for good."].filter(Boolean).join(" ")}`,
});
/** The same from inside the table. Then the start page, where it is not in the list any more. */
export const closeHere = (send, s) => askClose(s.table.title, { others: s.people.filter((p) => !p.left && p.id !== s.you.id).length + s.watchers.filter((w) => w.id !== s.you.id).length, asking: s.requests?.length || 0 }, async () => {
  await send("close").catch((e) => { if (e.message !== "closed") throw e; });
  shut(location.pathname.split("/")[2]);
  location.href = "/";
});

const LINE = "Your line in the ledger goes on if you come back in this browser.";
/** What the table's own question about leaving says. x: from the server, for this person alone. */
function leaving(x) {
  if (x.practice) return "The practice table closes.";
  if (!x.seat) return "You stop watching. To come back, the host has to let you in again.";
  if (x.last) return "You are the last one there: the table closes for good.";
  const match = x.match ? " Your open-face match ends for you. A hand that runs is set for you and counts." : "";
  if (x.stack === null) return `Your line in the ledger is kept.${match}`;
  if (x.live) return `You are in a ${x.live} that runs. If you come back, you come back with your chips.${match}`;
  return `${x.round ? `${num(x.round)} for the side game goes to the others${x.bankroll ? `, ${num(x.bankroll)} of it from your bankroll` : ""}. ` : ""}You leave with ${num(x.stack)} chips${x.stack ? ", and come back with them" : ""}.${match}`;
}

/** The button at the right edge of a row. t: {at: the code, title, hosting, off: what a row that is over says about its end}. changed(t, words): draw the list again; `words`: what this row says until the server has done it.
 *  units(): puts the unit of the form below back. */
export function endButton(t, changed, units) {
  const off = t.off !== undefined, word = off ? "" : !t.hosting ? "Leave" : t.felt?.begun === false ? "Close" : "End";
  return el("button", { type: "button", class: off ? "end gone" : "btn redtext end", "aria-label": off ? `Take ${t.title} off this list` : `${word} ${t.title}`, onclick: async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try { await (off ? askOff(t, changed) : askWhat(t, changed, units)); } catch (x) {
      if (x.message !== "not_found" && x.message !== "done") toast(why(x)); // closed, or over, since the list was drawn: then it shows that
      else changed(t);
    }
    btn.disabled = false;
  } }, word);
}

/** The table's own question, with the name of the table: here there are several. */
const named = (d, title) => { d.querySelector("h2").textContent = title; d.setAttribute("aria-label", title); };

async function askWhat(t, changed, units) {
  const x = await ending(t.at);
  const act = async (body) => {
    let now;
    try { now = await post(t.at, "end", body); } catch (e) {
      if (e.message === "not_found") now = { status: "closed" }; // a second press, or it closed meanwhile
      else if (e.message === "forbidden" || e.message === "invalid") throw Object.assign(new Error("say"), { say: "The table has changed meanwhile. Cancel, and press again." });
      else throw e;
    }
    if (now.status === "closed") shut(t.at);
    else if (body.do === "leave" && now.status !== "member") keep(t.at, { seated: false, ...(x.seat && { left: LINE }) });
    await changed(t, now.done || now.status === "closed" || now.status === "none" ? "" : body.do === "leave" ? "You leave when this hand is over." : "It ends when this hand is over.");
  };
  if (x.do === "close") return void askClose(t.title, x, () => act({ do: "close" }));
  if (x.do === "finish") return x.ending ? toast("It ends when this hand is over.") : void named(askEnd(() => act({ do: "finish" }), { hand: x.running && {} }), `End ${t.title}?`);
  setCents(x.cents);
  const body = leaving(x);
  units();
  const d = ask({
    title: `Leave ${t.title}?`, danger: true, ok: x.live ? `Leave after this ${x.live}` : "Leave", body, onOk: () => act({ do: "leave", after: !!x.live }),
    fields: x.live ? [button(x.live === "hand" ? "Leave now and fold" : "Leave now", async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      try { await act({ do: "leave" }); d.close(); } catch (err) { toast(err.say || why(err)); btn.disabled = false; }
    }, "link")] : [],
  });
}

/** Over or closed: it only goes off this list. Hands stay where they are, and the link is then the only way to them. */
async function askOff(t, changed) {
  const hands = await countHands(t.at), kept = [t.results && "the results", hands && hands.replace("Your", "your")].filter(Boolean).join(" and ");
  ask({
    title: `Take ${t.title} off this list?`, ok: "Take it off", onOk: () => { offList(t.at, t.off); return changed(t); },
    body: `Only this list in this browser changes. Nothing is deleted.${kept ? ` The table's link still opens ${kept}.` : ""}`,
    fields: kept ? [button("Copy the link", () => copy(`${location.origin}/t/${t.at}`, "Link copied."), "link")] : [],
  });
}
export const isOff = (at, when) => { const { off } = recall(at); return off === true || off !== undefined && off === when; };
