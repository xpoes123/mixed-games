// The list of all games, for everybody: what is on tonight, how often each was played, its rules, and a star for the ones you like. The host has switches in the same list, sees how many like a game, and has whole lists on top.
import { FACTS, TYPES } from "./games.js";
import { headOf, pressed, remember } from "./families.js";
import { menuOf } from "./menu.js";
import { askName, potOf } from "./builder.js";
import { keyOf, ownGames, recipeOf, sentenceOf } from "./mix.js";
import { GAMES, crowded, dealersChoice, el, gameName, onPhones, run } from "./panel.js";
import { rulesOf, showRules } from "./rules.js";
import { starButton, stars } from "./likes.js";
import { mountLists } from "./lists.js";

const BANKS = ["blackjack", "baccarat"];
const hands = (n) => (n ? `${n.toLocaleString("en-US")} hand${n > 1 ? "s" : ""}` : "");
const people = (n) => `${n} like${n > 1 ? "" : "s"} this`;
/** For the host: how many stars there are on games that are off. */
export const wanted = (s) => { const on = (s.docket || s.table.games).map(headOf); return Object.entries(s.likes?.games || {}).reduce((a, [g, n]) => a + (on.includes(g) ? 0 : n), 0); };

export function gamesView(send, now) {
  const list = el("div", { class: "gl" }), was = {}; // family -> what was on in it, so that a second press brings back the same
  let by = "type", drawn = "";
  const others = el("div"), fold = el("details", {}, el("summary", {}, "Not on tonight"), el("p", { class: "note" }, "Star one you like. The host sees how many do, never who."), others); // for players: what the host has not on is only here
  const sorts = [["type", "By type"], ["count", "Most played"]].map(([id, label]) => el("button", { type: "button", onclick: () => { by = id; update(now()); } }, label));
  const nights = mountLists(send, now, () => { drawn = ""; update(now()); });
  const node = el("div", {}, nights.node, el("div", { class: "sections", role: "group", "aria-label": "Order" }, sorts), list);
  const named = (games) => { const L = ownGames().map((x) => [keyOf(x.recipe), x.name]).filter(([id]) => games.includes(id)); return L.length ? { names: Object.fromEntries(L) } : {}; };
  const put = (games, on) => (e) => run(send("docket", { games, on, ...(on && named(games)) }), e.currentTarget, "", { last_game: "One game has to stay on." }).then(() => { drawn = ""; update(now()); }); // a switch that was refused goes back

  function update(s) {
    if (!s) return;
    const t = s.table, m = s.menu || { counts: {} }, likes = s.likes?.games || {}, host = s.you.can.includes("docket"), asks = s.you.can.includes("like");
    const on = host && s.docket || t.games, bank = dealersChoice(t) && t.house;
    const sign = JSON.stringify([ownGames(), stars(), by, on, t.games, m, s.likes, host, asks, bank, t.ofc, s.people.length, s.phones?.length]);
    if (sign === drawn) return;
    drawn = sign;
    nights.node.hidden = !host;
    if (host) nights.draw();
    sorts.forEach((b, i) => b.setAttribute("aria-pressed", String((i ? "count" : "type") === by)));
    const focus = node.contains(document.activeElement) && document.activeElement.dataset.k;
    const own = ownGames(), called = (id) => own.find((x) => keyOf(x.recipe) === id)?.name; // of games that people put together: yours, those on the list, and those asked for
    const all = menuOf([...new Set([...Object.keys(GAMES), ...own.map((x) => keyOf(x.recipe)), ...on, ...Object.keys(likes)])]).map((e) => ({ ...e, on: e.games.filter((g) => on.includes(g)) }));
    const played = (e) => e.games.reduce((n, g) => n + (m.counts[g] || 0), 0), liked = (e) => likes[e.key] || 0, friends = (e) => liked(e) - (stars()?.includes(e.key) ? 1 : 0); // without the host's own

    const flick = (label, k, yes, onclick, disabled) => el("button", { type: "button", role: "switch", class: "sw", "aria-checked": String(yes), "aria-label": label, "data-k": k, onclick, disabled });
    function row(e, bankRow) {
      const here = bankRow || e.on.length > 0, n = liked(e), first = here && !bankRow ? e.on[0] : e.games[0], soon = !bankRow && e.on.join() !== e.games.filter((g) => t.games.includes(g)).join();
      const some = here && e.sizes.length && !host ? e.sizes.filter(([, g]) => e.on.includes(g)).map(([label]) => label) : [];
      const info = el("button", { type: "button", class: "info", title: `Rules of ${gameName(first)}`, "data-k": `i-${e.key}`, onclick: () => showRules({ open: first, ...rulesOf(now()) }) },
        el("span", {}, el("b", {}, called(e.key) || e.name, " ", el("i", {}, hands(played(e)))), el("small", {}, FACTS[e.games[0]]?.kin || `${sentenceOf(recipeOf(e.games[0]))} ${potOf(recipeOf(e.games[0]))}`),
          some.length ? el("small", { class: "now" }, `${e.what === "Cards" ? "Cards" : "With"}: ${some.join(", ")}`) : "", n ? el("small", { class: "now" }, people(n)) : "", soon ? el("small", { class: "now" }, "From the next hand") : "", host && !bankRow && e.on.some((g) => crowded(g)) && onPhones(s) ? el("small", { class: "now" }, onPhones(s)) : ""));
      const back = () => was[e.key]?.length ? was[e.key] : [pressed(e)];
      const act = bankRow ? el("i", { class: "chev" }) : host ? flick(e.title, `s-${e.key}`, here, (x) => { if (here) was[e.key] = e.on; put(here ? e.on : back(), !here)(x); })
        : "";
      const kinds = host && here && e.sizes.length ? el("div", { class: "gm-sizes", role: "group", "aria-label": e.what === "Cards" ? `Cards in ${e.name}` : `${e.name} with` },
        e.sizes.map(([label, g]) => el("button", { type: "button", "aria-pressed": String(e.on.includes(g)), title: gameName(g), "data-k": `k-${g}`, onclick: (x) => { if (!e.on.includes(g)) remember(g); put([g], !e.on.includes(g))(x); } }, String(label)))) : !bankRow && called(e.key) ? el("div", { class: "gm-sizes" }, el("button", { type: "button", "data-k": `e-${e.key}`, onclick: () => askName(recipeOf(e.key), () => update(now())) }, "Edit")) : "";
      return el("div", { class: `gl-row${here ? "" : " rest"}` }, info, bankRow || !asks ? "" : starButton(e.key), act, kinds);
    }
    const group = (head, rows) => (rows.length ? [el("section", {}, head, rows)] : []), title = (words) => el("h4", {}, words);
    const asked = host ? all.filter((e) => !e.on.length && friends(e) > 0).sort((a, b) => liked(b) - liked(a)) : [], yours = all.filter((e) => called(e.key) && !asked.includes(e)), rest = all.filter((e) => !asked.includes(e) && !yours.includes(e)), here = rest.filter((e) => e.on.length), off = rest.filter((e) => !e.on.length);
    const banks = menuOf([...(bank ? BANKS : []), ...(t.ofc === "only" || t.ofc === "on" && dealersChoice(t) ? ["ofc"] : [])]), more = (a, b) => played(b) - played(a);
    const types = (L) => TYPES.filter(([id]) => id !== "bank").flatMap(([id, label]) => group(title(label), L.filter((e) => e.type === id).map((e) => row(e))));
    const mineOn = yours.filter((e) => host || e.on.length);
    others.replaceChildren(...group(title("Yours"), yours.filter((e) => !e.on.length).map((e) => row(e))), ...types(off));
    list.replaceChildren(...(host ? group(title("Your friends like"), asked.map((e) => row(e))) : []), ...group(title("Yours"), mineOn.map((e) => row(e))),
      ...(by === "type" ? [...types(host ? rest : here), ...TYPES.flatMap(([id, label]) => group(title(label), banks.filter((e) => e.type === id).map((e) => row(e, true))))]
        : group(title("On tonight"), [...here.map((e) => [e, false]), ...banks.map((e) => [e, true])].sort(([a], [b]) => more(a, b)).map(([e, b]) => row(e, b)))),
      ...(!host ? (asks && off.length ? [fold] : []) : by === "type" ? [] : group(title("Not on tonight"), [...off].sort(more).map((e) => row(e)))));
    if (focus) node.querySelector(`[data-k="${focus}"]`)?.focus();
  }
  return { node, update };
}
