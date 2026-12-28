// The end of an evening, and the first hand of a game that is new to somebody: small things that are said once.
import { midway } from "./house.js";
import { keep, recall } from "./mine.js";
import { firstLines } from "./rules.js";
import { button, el, myself, run } from "./panel.js";

const HOLD = "poker.played"; // in this browser: the games somebody was dealt here before

const handsOf = (s) => `${s.last_round.hands} more ${s.last_round.hands > 1 ? "hands" : "hand"}`;
/** Beside the name of the game while the last round runs. Nothing else has to say it again. */
export const lastWords = (s) => {
  const r = s.last_round;
  return !r || r.over && !midway(s) ? "" : r.hands ? handsOf(s) : "Last hand"; // over, and the page still shows its last hand
};

/** What this state brings that the one before had not. `was` is null on arrival. note(words, ms) writes on the felt, settle() opens the ledger. */
export function lastRound(code, was, s, note, settle) {
  const r = s.last_round;
  if (r && !r.over && was && (!was.last_round || was.last_round.over)) note(`Last round\n${handsOf(s)}`, 4500);
  if (was?.last_round && !was.last_round.over && !r && s.table.status === "playing") note("No last round,\nthe game goes on", 3000);
  if (!r?.over || midway(s) || s.you.watching || recall(code).settled === r.at) return;
  keep(code, { settled: r.at }); // once in each browser, also for a phone that was away just then
  settle();
}

/** Whole minutes until then, as the seat shows them too. */
export const minutes = (at, now) => Math.max(0, Math.ceil((at - now) / 60_000));
/** Your own time is over: asked, and nothing happens by itself. */
export const timeUp = (s, now) => { const at = myself(s)?.leaving; return at && now >= at; };
/** For the dialog that asks whether you want to leave: later, and the friends see it. */
export function laterRow(send, s, now, close) {
  const at = myself(s)?.leaving, say = (n, done) => async (e) => { if (await run(send("leaving", { minutes: n }), e.currentTarget, done)) close(); };
  if (at && now < at) return el("div", { class: "laterrow" }, el("p", {}, `Your friends see that you leave in ${minutes(at, now)} min.`), button("Take it back", say(null)));
  return el("div", { class: "laterrow" }, el("p", {}, "Or say when, so your friends know"), el("div", {}, [15, 30, 60].map((n) => button(`In ${n} min`, say(n, `Your friends see it. You are asked in ${n} minutes.`)))));
}

/** The rules in one or two lines, the first time this browser is dealt a game. get(s) gives the lines while they are to be seen; done() when there was a tap or an action. */
export function mountFirst() {
  let hand = "", game = "";
  const played = () => { try { return JSON.parse(localStorage.getItem(HOLD)) || []; } catch { return null; } }; // storage blocked: it could not be remembered, so it is not said
  function done() {
    if (game) try { localStorage.setItem(HOLD, JSON.stringify([...new Set([...played() || [], game])])); } catch { /* blocked */ }
    hand = game = "";
  }
  return {
    done,
    get(s) {
      const h = s.hand;
      if (game && (h?.hand !== hand || h.done || h.auction && h.auction.phase !== "bids")) done(); // they have seen it played, or the bids that the lines are about
      if (!game && h && !h.done && (!h.auction || h.auction.phase === "bids") && h.kind !== "flip" && !s.you.watching && h.players.some((p) => p.person === s.you.id && !p.folded) && firstLines(h.game) && played() && !played().includes(h.game) && !h.log.some((e) => e.seat === s.you.seat && ["check", "call", "bet", "raise", "fold"].includes(e.type)))
        [hand, game] = [h.hand, h.game];
      return game ? firstLines(game) : null;
    },
  };
}
