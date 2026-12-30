# Client: who owns what, and how the parts meet

Goal: friends open a link at poker.djiang.xyz, ask for a seat, the host lets them in, and they play hold'em on the table from
`design/feel.html` with the real server. That file is the approved look, motion and sound. Port it, do not redesign it.
Plain ES modules in `poker/static/`, no build step, no libraries. Server CSP: no inline script or style, no `data:` URLs.
Names, titles, notes and chat are other people's text: `textContent` only.

| File | Holds |
|---|---|
| `index.html`, `app.js`, `net.js`, `app.css` | routing, socket, screens (create, ask for a seat, waiting, declined, take seat back, move link), top bar, side panel shell |
| `sync.js` | own actions drawn before the answer, bursts of states, the server's clock. No DOM: `node --test tests/sync.test.mjs` |
| `panel.js` | host tools, requests, people, chat, ledger, rebuys, settings (inside the panel) |
| `table.js`, `table.css`, `sound.js`, `clips.js`, `fonts/` | the table, action bar, pre-action buttons, hotkeys, sounds |
| `emotes.js`, `moods.js`, `cool.js`, `moodclips.js`, `picture.js`, `hide.js`, `emotes.css` | emotes with their sounds and the wait between two (also for throws), pictures of the players, and what one hides of somebody |
| `review.js`, `review.css` | hand history, step-by-step replay, session stats |
| `myhands.js` | the hand history for who is not at the table any more: the button on the pages before the table, and the page over them |
| `home.js`, `home.css` | the start page: the table that is played, tonight's with Start and its settings, a line for each other table. What Start begins is kept by `mine.js` (`keepNew`), never the PIN |
| `endlist.js` | ending, closing and leaving a table from the list on the start page, and closing one that never started |
| `review-filters.js` | the filters and the order of the hand history |
| `poker/*.py`, `docs/API.md` | server |
| `deploy/`, `tools/` | service, proxy, bots, end-to-end test |

Shared tokens (`:root` colours, Archivo font-face, buttons, dialog) live in `app.css`, copied from feel.html. Other CSS files only use them.

## Module interfaces
```js
// net.js
export function connect(code, {onState, onClosed, onOnline, clock}) // -> {send(type, fields) -> Promise<reply>, close()}; send rejects with Error(code)
// sync.js
export function makeClock() // -> {now(), atLeast(now), pong(t, now), rtt}; now() is the server's time and never runs back
export function makeSync({send}) // -> {table, state(state), send, idle(), lost(), back(), awake(), stop()}; stands between socket and table
// table.js
export function mountTable(root, {send, now, idle}) // -> {update(state, {fresh}), busy(), hurry(k), note(text), destroy()}; does its own diffing
// panel.js
export function mountPanel(root, {send, code}) // -> {update(state), open(tab), destroy()}
// review.js
export function mountReview(root, {code, art, unit, entries, short, past}) // -> {update(state), open(handId?), back(), destroy()}; back() closes the filters if they are open. past: for who has left, called on closing
```
`app.js` passes each state to all three. Hotkeys: the table owns F, C, R, Y, 1 to 5, arrows, Enter, M. The shell owns L (ledger), H (hand history),
T (chat), Escape. Nobody acts on keys while a text field has focus.

## Staying in step
- **Own actions.** `sync.send("act")` gives the table a guess: the newest state plus your action, your chips, no turn. The socket's next state with another
  turn replaces it. If its log holds the same action, nothing is seen; if not (time ran out, other screen, refused), the table is drawn as it is, with a note.
  Never guess more than that. `state.guess` is only ever seen by the table; panel, review and seals get real states.
- **Offline.** A press is kept and sent with its key when the connection is back, if `turn_id` is still the same. Otherwise it is dropped. Other
  commands wait 10 seconds. After a server restart only actions and harmless commands are repeated.
- **Bursts.** Events are played at least 120 ms apart, quicker when others wait. Nothing waits longer than a second, and more than 3 behind means straight to
  the newest state, drawn without replay. The same after 1.5 seconds offline and when a hidden tab comes back.
- **Alive.** Ping every 5 seconds; no answer in 1.5 to 3 seconds and the socket is replaced. `online` replaces it at once.

## New in the API (server agent adds these to docs/API.md)
- `state.ledger`: `[{"person", "name", "bought_in", "stack", "net", "left"}]`, everyone who ever sat, those who left included. `stack` is chips now,
  or what they left with. `net = stack - bought_in`. During a hand `stack` counts chips already bet, so the sum of `net` is always 0.
- `rebuy` `{"amount": 1000}`: a seated player asks for chips. `rebuy_cancel` takes it back. One open request each. The host's own is approved at once.
- `state.rebuys` (host and co-host see all, a player sees only their own): `[{"person", "name", "amount", "at", "approved"}]`.
- `rebuy_answer` (host, co-host) `{"person", "ok": true|false, "amount"?}`. Approved chips arrive between hands, never during one the player is in.
- `set_stack` by the host is written to the ledger as a change in `bought_in`.

## Hand review and privacy
The server keeps no private cards after a hand. The reviewer builds its history from the states this browser received (own cards included) and keeps it
in this browser only (localStorage, the last 1,000 hands of a table, a "Delete all" button). It never sends any of it anywhere.

`review-filters.js` has the filters and the order, without a page: what is pressed in one group widens it where only one can be true (won or lost, Hold'em or
Omaha), everything else narrows. The number beside a filter is how many hands the list would have with it. A step for the pot is in big blinds: shown in
big blinds it is measured in those of each hand, shown in chips it is one amount for all hands. Rows are built 25 at a time, and `facts(hand, rec, true)`
reads a hand without the states of a replay, for 1,000 of them have to be read before anything can be counted.
