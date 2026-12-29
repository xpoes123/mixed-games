// The end of an evening, and the first hand of a game that is new to somebody: small things that are said once.
import { midway } from "./house.js";
import { FACTS } from "./games.js";
import { keep, recall } from "./mine.js";
import { firstLines } from "./rules.js";
import { button, el, myself, run } from "./panel.js";

const HOLD = "poker.played"; // in this browser: the games somebody was dealt here before

const handsOf = (s) => `${s.last_round.hands} more ${s.last_round.hands > 1 ? "hands" : "hand"}`;
/** Beside the name of the game while the last round runs. Nothing else has to say it again. */
export const lastWords = (s) => {
  if (s.done) return "Last hand";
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
  if (was) setTimeout(settle, 2000); else settle(); // first the last pot is seen where it went
}

const minutes = (at, now) => Math.max(0, Math.ceil((at - now) / 60_000));
const hands = (n) => `${n} ${n > 1 ? "hands" : "hand"}`;
/** At the seat of who has said when they go. "" for everybody else. */
export const goes = (who, now) => {
  const n = who.leaving_hands ?? (who.leaving ? minutes(who.leaving, now) || -1 : null);
  return n === null ? "" : n < 0 ? "Leaving" : who.leaving ? `${n} min left` : n ? `${hands(n)} left` : "Last hand";
};
/** Your own time is over, or your hands are played: asked, and nothing happens by itself. Not after the last round, when all are asked to settle up. */
export const timeUp = (s, now) => { const me = myself(s); return me && !s.last_round?.over && goes(me, now) === "Leaving"; };
/** For the dialog that asks whether you want to leave: later, and the friends see it. */
export function laterRow(send, s, now, close) {
  const me = myself(s), said = goes(me, now), say = (what, done) => async (e) => { e.preventDefault(); if (await run(send("leaving", what), e.currentTarget, done)) close(); };
  if (said && said !== "Leaving") return el("div", { class: "laterrow" }, el("p", {}, me.leaving_hands === 0 ? "Your friends see that this is your last hand." : `Your friends see that you leave in ${me.leaving ? `${minutes(me.leaving, now)} min` : hands(me.leaving_hands)}.`), button("Take it back", say({ minutes: null })));
  const inHands = (n) => say({ hands: n }, `Your friends see it. You are asked after ${hands(n)}.`), row = el("div", { class: "four" });
  // Only now, or the dialog opens with the keyboard. In the form of the dialog this is the first button that submits, so Enter presses it and never Leave.
  const other = () => {
    const n = el("input", { inputmode: "numeric", maxlength: 2, autocomplete: "off", "aria-label": "How many hands, 1 to 99", placeholder: "1\u201399" }), go = button("Say it", (e) => inHands(+n.value)(e));
    go.type = "submit"; go.disabled = true;
    n.oninput = () => { n.value = n.value.replace(/\D|^0+/g, ""); go.disabled = !n.value; go.textContent = n.value ? `In ${hands(+n.value)}` : "Say it"; };
    row.className = "own";
    row.replaceChildren(n, go);
    n.focus();
  };
  row.append(...[5, 10, 20].map((n) => button(hands(n), inHands(n))), button("Other", other));
  return el("div", { class: "laterrow" }, el("p", {}, "Or say when, so your friends know"), el("div", {}, [15, 30, 60].map((n) => button(`${n} min`, say({ minutes: n }, `Your friends see it. You are asked in ${n} minutes.`)))), row);
}

/** What a game is, in one sentence for somebody who has never seen it: beside their cards in their first hand of it. Where the menu explains it by another game, it is said here without. */
const TWO = "You must use two of your cards, and three from the board.";
const SAYS = {
  plo: TWO, plo5: TWO, plo6: TWO,
  tesseract: "Two of yours, and three side by side in one line.", tictacbacc: "Three parts: Omaha with a line of the square, your five cards after a draw, and baccarat.",
  drawmaha: "Half for Omaha, half for the best five in your hand. You can swap cards once.", drawmaha49: "Half for Omaha, half for the most points in your hand. You can swap cards once.",
  drawmabacc: "Three parts: Omaha, your five cards after a draw, and baccarat.", drawmajack: "Three parts: Omaha, your five cards after a draw, and blackjack.",
  auctionbacc: "Bid for a fifth card. Three parts: Omaha, your five cards after a draw, and baccarat.",
  sobacc: "You split your cards: two play Hold'em, five play Omaha and baccarat.", sojack: "You split your cards: two play Hold'em, five play Omaha and blackjack.",
  sodraw: "You split your cards: two play Hold'em, five play Omaha and a draw.", sodrawbacc: "You split your cards: two play Hold'em, five play Omaha, a draw and baccarat.",
};
export const inShort = (game) => SAYS[game] || FACTS[game]?.kin || firstLines(game).join(" ");

/** The rules in one or two lines, the first time this browser is dealt a game, or is in a round with a bank: there while bets are made, until your own. get(s) gives the lines while they are to be seen; done() when there was a tap or an action. */
export function mountFirst() {
  let hand = "", game = "", street = "";
  const played = () => { try { return JSON.parse(localStorage.getItem(HOLD)) || []; } catch { return null; } }; // storage blocked: it could not be remembered, so it is not said
  function done() {
    if (game) try { localStorage.setItem(HOLD, JSON.stringify([...new Set([...played() || [], game])])); } catch { /* blocked */ }
    hand = game = "";
  }
  return {
    done,
    get(s) {
      const b = s.house, me = b?.players.find((p) => p.person === s.you.id);
      if (b && (!game || hand === b.hand)) { // the bank bets nothing, so to them it stands until the cards come
        const open = b.phase === "bets" && me && !me.said && !s.you.watching;
        if (game && !open) done();
        else if (!game && open && played() && !played().includes(b.game)) [hand, game] = [b.hand, b.game];
        return game ? firstLines(game) : null;
      }
      const h = s.hand || s.ofc && { ...s.ofc, done: s.ofc.phase === "done" };
      if (game && (h?.hand !== hand || h.done || h.street !== street || h.auction && h.auction.phase !== "bids")) done(); // they have seen it played, or the bids that the lines are about
      if (!game && h && !h.done && (!h.auction || h.auction.phase === "bids") && h.kind !== "flip" && !s.you.watching && h.players.some((p) => p.person === s.you.id && !p.folded) && firstLines(h.game) && played() && !played().includes(h.game) && !h.log.some((e) => e.seat === s.you.seat && (s.ofc || ["check", "call", "bet", "raise", "fold"].includes(e.type))))
        [hand, game, street] = [h.hand, h.game, h.street]; // a bomb pot begins with the flop
      return game ? firstLines(game) : null;
    },
  };
}
