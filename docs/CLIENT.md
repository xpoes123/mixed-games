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
| `review.js`, `review.css` | hand history, step-by-step replay, session stats |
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
export function mountReview(root, {code}) // -> {update(state), open(handId?), destroy()}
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
in this browser only (IndexedDB or localStorage, last 200 hands per table, a "Clear" button). It never sends any of it anywhere.
