# API

What the browser sends and gets. Card, legal and hand shapes come from docs/ENGINE.md; everything needed for a UI is repeated here.
Games open now: `nlhe` No Limit Hold'em, `pineapple` Crazy Pineapple, `plo` Pot Limit Omaha, `plo5` 5-Card Pot Limit Omaha, `plo6` 6-Card Pot Limit Omaha (exactly two from
the hand and three from the board, as in `plo`), `sohe` Simultaneous Omaha Hold'em and with seven cards `sobacc` SOHE Omahabac, `sojack` SOHE Omahajack, `sodraw` SOHE Drawmaha and `sodrawbacc` SOHE Drawmabacc, `auction` Auction Hold'em, `auctionplo` Auction Omaha, `auctionbacc` Auction Drawmabacc, `crayfish` Crayfish, `tictac` Tic Tac Tomaha, `tesseract` Tic Tac Tesseract, `plo8` Omaha Hi-Lo and `bigo` Big O, and six split pot games with five cards each: `drawmaha` Drawmaha, `drawmaha49` Drawmaha 49, `omahabac` Omahabac,
`omahajack` Omahajack, `drawmabacc` Drawmabacc, `drawmajack` Drawmajack, and `tictacbacc` Tic Tac Drawmabacc, the same with a square. And `pass49` Omaha 49 Pass, with five cards that go round.
The API does not change when the others arrive; `complete` is already in it.

**Crazy Pineapple.** Three cards each, no limit. The streets are `"preflop"`, `"flop"`, `"discard"`, `"turn"`, `"river"`; there is no betting on `"discard"`, see `act`. **Irish** goes the same way with four cards each and pot limit, and two go.

**Tic Tac Tomaha.** Four cards each, pot limit, nine board cards that lie in a square. The streets are `"preflop"`, `"corners"` (4 board cards), `"edges"` (4) and `"centre"` (1), with a
betting round after each. `hand.board` is in dealing order: top left, top right, bottom left, bottom right; top, left, right, bottom; centre. A hand is exactly two of the player's cards and the
three of one row, column or diagonal, so there is none before the edges are out. It is never run twice: `run_twice` is not asked.

**Tic Tac Tesseract.** The same with sixteen board cards, four by four. The streets are `"preflop"`, `"corners"` (4 board cards), `"sides"` (8) and `"middle"` (4), with a betting round after each.
`hand.board` is in dealing order: top left, top right, bottom left, bottom right; then the eight on the sides in reading order; then the four in the middle, also in reading order. A hand is exactly two of the player's cards and any
three neighbours in a row, a column or a diagonal: 24 lines. It is never run twice.

**Split pot games.** Every pot is split in equal parts: one for the best Omaha hand, the others as below. Odd chips go one each to the first parts. `hand.wins[].half` says
which part, whether there are two or three: `"omaha"`, `"draw"`, `"bacc"`, `"blackjack"`, `"holdem"`, `"points"`, `"few"`, in this order. One player can win several, and then has a win for each. Run twice, each
run splits its half of the pot like this.
- `drawmaha`: `omaha` and `draw`, the best ordinary poker hand made of your own five cards. After the flop betting there is one draw, see `act`.
- `drawmaha49`: played like `drawmaha`, but `omaha` and `points`: your own five cards added up, ace 1, two to ten their number, pictures 0, and the most wins. `hand.wins[].hand` is `"34 points"`.
- `pass49`: `omaha`, `points` as in `drawmaha49`, and `few`: the same sum, and the fewest win. `hand` is the sum for both. Nobody can win both unless everybody left has the same. No draw. The streets are `"preflop"`, `"first pass"`, `"flop"`, `"second pass"`, `"turn"`, `"third pass"`, `"river"`; on a pass there is no betting, see `act`.
- `omahabac`, `omahajack`: `omaha` and `bacc` or `blackjack`, the three cards that your best Omaha hand on that board does not use. Cards speak: if several pairs make that Omaha
  hand, the one that leaves the best three cards counts. `hand.wins[].hand` is its value as text, `"9"`. Baccarat: ten and faces 0, ace 1, last digit of the sum, 9 is
  best. Blackjack: ace 11 or 1, faces 10, highest up to 21 wins, over is bust. If all who can win a pot are bust, its Omaha winner gets that part too, in the
  same win as `"omaha"`, and there is no `"blackjack"` win.
  The values are not in the state. Work them out for cards that are open, and for your own.
- `tictacbacc`: the board of `tictac` and the parts of `drawmabacc`, `omaha`, `draw` and `bacc`. The streets are `"preflop"`, `"corners"`, `"draw"`, `"edges"`, `"centre"`. The `omaha` hand is two cards
  and one line, and `bacc` the three cards it leaves. Never run twice.
- `drawmabacc`, `drawmajack`: played like `drawmaha`, but in three parts: `omaha`, `draw` and `bacc` or `blackjack`, all with the five cards held after the draw.

## Basics
- JSON both ways, one message or body at most 4096 bytes. **Unknown fields are refused**, and types are strict: `"40"` is not `40`.
- Every state-changing request must carry `Origin: https://poker.djiang.xyz`. Browsers do this for you.
- Identity is a cookie the page cannot read (`__Host-id`, HttpOnly). It is set by the first create, request, `pin` or `move` that
  succeeds. There is nothing to store or send yourself.
- Errors are `{"error": "<code>"}`. Codes are fixed and listed below. No other detail is ever given.
- Times are epoch milliseconds by the server's clock. Each state has `now`; draw timers from `deadline - now`, not from the local clock.
- Chips are whole numbers. Seats are 0 to 5. Names, titles, notes and chat are other people's text: always `textContent`, never HTML.

## Which screen to show
`GET /api/t/{code}` answers `{"status", "title", "host", "watch"}` and nothing more, but `sides` at a table with side games, unless declined: `{"cents": false, "games": [<as in state.sides.asked>]}`. Show it to whoever asks for a seat, and send the `terms` of each as `sides` with the request: with the seat they are in. Without it they are asked at the table, and get no cards before. `host` is the host's display name. `watch`: people may watch at this table, so offer it. One exception: the browser of somebody who left with chips also gets `back`: `{"stack", "cents"}`, what
they will sit down with (`cents`: counted in hundredths), or `stack` `null` while the hand they left in still runs. Then do not ask them for a buy-in.
When the game is over there is `done` too: `{"at"}`, for a browser that had a seat also `ledger`, `payments`, `cents` and `you` (the `person` of its own lines), and for everybody who was here `next`, the code of the table that came after, if there is one.
The host's own browser gets `"hosting": true`. Nobody else has that field.
Whoever is `member` or `watching` at a table that is not over also gets `felt`, for the start page:
`{"names": ["Leo", "Priya"], "here": 1, "begun": true, "game": "plo", "blinds": [5, 10], "cents": false, "used": 1767000000000}`. `names`: the others at the table, clockwise from their own seat. `here`: how many others are connected.
`begun`: something was played. `game`: that of the hand that runs or comes next, or `dealer`, `random` or `openface` (nothing but a match). `called`: what this table calls it, for a game put together here. `used`: when somebody last did something there, only in the answer to this `GET`. No chips, no cards.

| status | meaning | show |
|---|---|---|
| `none` | never asked, left, or signed out by a takeover | "Take a seat", "I already have a seat", and "Watch" if `watch` |
| `pending` | waiting for the host | waiting screen; ask again every 2 to 3 seconds |
| `declined` | declined or kicked; may ask again after 5 minutes, from the second no on after 30 (then it reads `none`). `refused`: `{"why": "removed" or "declined", "left": 250}`, seconds until then, only to that browser | says which, and counts down |
| `member` | seated | open the WebSocket |
| `watching` | let in to watch, see Watching | open the WebSocket |
| HTTP 404 | no such table | "This link does not work" |

A pending person has no WebSocket, so polling is the only way to hear of the decision.
With a yes at a full table they are on the wait list. If they may watch, the answer is `watching` from then on. If not, it stays `pending` and has `wait`: `{"place": 2, "left": null}`. `left`: a seat is kept for them, for so many more milliseconds.
They answer with `POST /api/t/{code}/wait` `{"do": "sit"}`, `"pass"` or, at any time, `"off"`; the answer is as above, and `seat_gone` or `no_wait` when it is too late.

## HTTP

### `POST /api/tables`
```json
{"title": "Friday", "name": "Maya", "stack": 1000, "pin": "135790", "games": ["nlhe", "plo"], "rotate_every": 6, "run_twice": "ask", "roll": "ask", "peel": "big", "choice": "off",
 "act_seconds": 30, "pick_seconds": 30, "bank_seconds": 60, "bank_hands": 20, "bomb": 0, "bomb_dice": "off", "double": false, "straddle": false, "bounty_card": 0, "hot_streak": 0, "red_black": false, "red_black_amount": 0, "side": "off", "side_amount": 0, "squids": 0, "rake": 0, "rake_cap": 0,
 "stakes": {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10}}
```
-> `{"code": "Zk3v9QeXw0aB_c1D"}` and the cookie. The caller is host, in seat 0. Then go to `/t/{code}`.
- title 1 to 40 characters, name 1 to 20, stack 1 to 10,000,000, pin exactly 6 digits, optional.
- A name uses letters of one script (Latin, Greek, Cyrillic, Hebrew, Arabic, Devanagari, Thai, Korean, or Chinese and Japanese), plus
  0 to 9, common punctuation, accents and emoji. Mixed scripts, invisible and rare look-alike letters give `invalid`. Same in `request` and `approve`.
- `games`: at least one, no repeats: keys of games with a name, or of games that somebody put together (docs/MIX.md), at most 40 of those. `names`, optional: what such games are called at this table, `{key: text}`, 1 to 24 characters each. `rotate_every`: hands per game, 1 to 100, default 6.
- `act_seconds`: time for a decision, 5 to 600, or `null` for no limit. Default 30.
- `pick_seconds`: time to pick the game with dealer's choice, also to say the max bet as the bank, 10 to 300, or `null` for no limit. Default 30. Changed while somebody is picking without a limit, it counts for them too, from then on. A time that already runs stays.
- `bank_seconds`: the most a time bank holds, 0 (none) to 600. Default 60. `bank_hands`: hands that fill an empty one, 2 to 200. Default 20.
- `stakes`: any key left out takes the value above. NLHE and PLO use only the two blinds. `small_blind` may not exceed `big_blind`.
  `small_bet` at least 2 and above `bring_in`, even if unused.
- `cents`: `true` makes a table with cents. Then every amount of that table, sent or received, now and later, is a whole number of
  hundredths: 0.10/0.20 is `10` and `20`, and the most is 100,000.00. `state.table.cents` is then `true`, else absent. `settings` with `cents: true` and `stakes` turns it on until the first hand is dealt (`cents_late` after that): the amounts in that message are hundredths already, whoever has the usual stack gets 100 of the new big blinds, all others keep their worth. Nothing turns it off.
  Only the page makes text of amounts and amounts of text (`static/money.js`).

### `GET /api/presets`
-> `{"games": {"holdem": "Hold'em", "plo": "PLO", "mixed": "Mixed games"}, "tables": {"normal": "Normal", "home": "Home game"}, "presets": {"holdem_normal": {"games": "holdem", "table": "normal", "settings": {"games": ["nlhe"], "choice": "off", "bomb": 0, "flips": false}}, "holdem_home": {}, "plo_normal": {}, "plo_home": {}, "mixed_normal": {}, "mixed_home": {}}, "off": {"choice": "off", "bomb": 0}}`.
The same for everybody, from `poker/presets.py`: one preset for each of `games` with each of `tables`. `settings` is in the words of the command `settings` and of `POST /api/tables`. A table has a preset when its settings are those (`kindOf` in `static/lines.js`; of `games` only whether it is Hold'em, PLO or anything else); of the keys in `off` only on or off counts, `off` is what off means there.
Nothing about presets is stored or sent at a table: the host's page sends what a preset changes with `settings`.

### `POST /api/practice`
`{"name": "Maya", "game": "poker", "bots": 3}` -> `{"code": "..."}` and the cookie, as for a new table. All three may be left out: then "Guest", `poker`, and 3 bots. `bots` is 1 to 5, with `game` `openface` 1 or 2 (1 when left out); anything else is `invalid`.
The caller is host in seat 0, without a PIN, with bots that run in the
server. It starts when the caller first connects, however long that takes: the first state has `choosing.yours`, with `pick_seconds` from then. All games, dealer's choice every hand, bomb pots of 5 big blinds, 5/10, 1,000 chips each, run twice and rolls on.
- With `openface` it is a table with `table.only` (`{"point": 1, "stop": 100, "jokers": false}`), nobody has chips there, and its page is `/t/{code}/openface`. The first state has a match that runs. Bots answer `openface_ask` with yes, whatever the terms, set their cards, and never leave. A match is over (`left`, `away`) as soon as the person is out of it, also with two bots.
- `state.table.practice` is `true`, and `people[].bot` is `true` for the bots. Both fields are absent at other tables and for people.
- Nobody else gets in: `request` always answers `closed`, also after `lock` with `false`. So offer no link. `transfer` and `cohost` to a bot give `invalid`. All else works as at any table;
  a kicked bot does not come back.
- Bots choose games and bombs, draw, answer run twice and flips, sometimes roll, and rebuy 100 big blinds by themselves. They take 0.8 to 3 seconds, up to 6 for a
  big call, and a third of that once the person has folded or is not in the hand.
- A browser has one practice table: a new one closes the old one (its sockets get 4001). When the person has been away for 60 seconds the hand is played out and no more are dealt; it goes on
  by itself when they are back (`table.status` is `paused` until then). After 30 minutes away it is gone. It survives a restart.
- Errors: `invalid`, `slow_down`, and `busy` when bots are playing at 12 tables already.

### `POST /api/t/{code}/picture`, `GET /api/t/{code}/picture/{id}`
Your own photo: the body is the file, a square JPEG of 64 to 128 pixels, 12 KB at most, and the answer `{"picture": "3yK_POMnKxsI6Vdmj9J8Sw"}`. With `?again=1`, sent by a page that finds its photo gone after a restart, it is `illegal` if you have
a picture or the host took it away. Errors: `invalid` (not such a file), `too_big`, `illegal` (`table.throws` is off), `slow_down`, and `not_found` for everybody without a seat. `GET` gives the photo to who sits or watches at this table, else `not_found`.

### `POST /api/t/{code}/request`
`{"name": "Leo", "stack": 1000, "note": "Sam's brother", "pin": "246802"}` -> `{"status": "pending", "title": "Friday", "host": "Maya"}`
- `stack` is optional: left out, it is the table's starting stack, which is what the creator sat down with. The answer does not say how
  much that is; the page may only say "the usual stack". The host sees the number and can change it.
- `cents`: `true` when `stack` and `limit` are hundredths. The server brings them into the table's unit; the answer never tells which that is.
- `limit` and `ask` are optional: their own limit, and with `"ask": true` also the question whether they may buy up to it without asking, see `rebuy`.
- `note` (up to 140) and `pin` are optional. Without a PIN, a lost cookie can only be fixed by the host.
- `{"name": "Ines", "watch": true}` asks to watch, not to play. `note` may be there, the rest is not used. `closed` also when the host lets nobody watch.
- `{"name": "Maya", "back": true}`: they have a seat already, but neither the old device nor a PIN. The host is asked to give it back. The answer is `pending` like for any request, also when nobody has that name. Not together with `watch`.
- Asking twice is harmless; the first request stands.
- A name already in use is **not** reported here, because that would tell a stranger who is playing. The host sorts it out.
- Errors: `closed` (table locked, or 10 requests already waiting), `declined`, `already_member`.

### `POST /api/t/{code}/again`
`{}` -> `{"code": "..."}`: a new table with the title, stakes, games and all settings of one whose game is over (`finish`), and the host's name and PIN. Only for its host, else `forbidden`. Everybody else asks for a seat there as always.
A second press answers with the same table, as long as it is there. The code is made from that of the old table and a seed that is stored, never stored itself: so `state.done.next` only says that there is one, and `GET /api/t/{code}` gives it.

### `GET /api/t/{code}/end`, `POST /api/t/{code}/end`
The end of a table without opening it, for the list on the start page. Both only for the cookie of somebody who sits or watches there; anybody else gets `not_found`, as for a table that does not exist. Nobody comes online by it.
`GET` says what it would mean for the caller now. Host, nothing played yet: `{"do": "close", "others": 1, "asking": 0}` (who sits or watches there besides them, who wants in). Host, later: `{"do": "finish", "running": true, "ending": false}` (a hand runs; it was ended already and that hand is the last).
Anybody else, and at a practice table: `{"do": "leave", "seat": true, "practice": false}`, with a seat also `live` (`"hand"`, `"round"` or `false`: what they are in), `last` (the table closes when they go), `cents`, `match` (they are in an open-face match), `stack` (what they leave with; `null` at a table with nothing but matches), `round` (what goes to a side game's others) and `bankroll` (how much of that is not from the stack).
`POST` `{"do": "finish"}`, `"close"` or `"leave"`, with `"after": true` once the hand is over: the commands of that name, with their rules and errors. The answer is that of `GET /api/t/{code}`, or `{"status": "closed"}` when the table is gone. Pressed twice: `finish` answers the same, the others `not_found`. `done` when the game is over.

### Taking a seat back
The person keeps seat, chips, cards and role. The old device is signed out at once and the table log says "Maya moved to a new device".

1. **From the old device.** Send `{"id": 9, "type": "move"}` on its socket, with `prefs` (optional, a text of up to 3000 characters) for how the page is set up: the server never reads it, keeps it in memory until the move or for two minutes, and gives it to the new device once, as `prefs` in the answer to the `POST` below. The reply holds a one-time secret:
   `{"re": 9, "ok": true, "secret": "LEqYfYF_1uWX...", "expires_at": 1798334351271}`. Show a QR code and link to
   `https://poker.djiang.xyz/t/{code}#move={secret}`. It must stay in the **fragment**. Asking again cancels the earlier secret.
   The new device reads it, clears it from the address bar with `history.replaceState`, then sends
   `POST /api/t/{code}/move` `{"secret": "LEqYfYF_1uWX..."}` -> `{"status": "member", ...}`. Valid 2 minutes, once.
2. **Name and PIN.** `POST /api/t/{code}/pin` `{"name": "Maya", "pin": "135790"}` -> `{"status": "member", ...}`.
   Every failure is 404 `not_found`: wrong name, wrong PIN, no PIN, locked, no such table. Say "That did not match. After 5 wrong
   tries a PIN is locked for an hour, or until the host unlocks it." Allow about a tenth of a second or more.
3. **Host approval.** `request` with `back` and the same name (a normal request with that name works too). The host sees `wants_back` and `same_name_as` and approves with `replaces`.
   See `approve` and `move_answer`.

Routes 1 and 2 work in the middle of a hand. On a browser that already has a seat at this table both give `already_member`.

### Pages
`GET /`, `GET /t/{code}` (the same page for every code, real or not), `GET /t/{code}/openface` and `GET /t/{code}/craps` (likewise, see Open-face matches and Craps), `/static/*`.
CSP is `default-src 'self'`: no inline script or style, no `style="..."` attributes in HTML, no outside fonts or images, no `data:`
images. Setting `element.style.x` from a script is allowed.

## WebSocket `/api/t/{code}/ws`
Only for `member`; anyone else gets the same 404 as for a table that does not exist. Up to 4 tabs per person, all kept in step.

Send `{"id": <number or string up to 40>, "type": "...", ...}`. Get `{"re": <id>, "ok": true}` or `{"re": <id>, "error": "<code>"}`.
A message that could not be read at all gets `"re": null`.

**Order.** The state a command caused is sent **before** its reply, on the socket that sent the command. A reply with `ok` carries
`version`: your state with that version, or any later one, contains the effect. So keep a guess on screen until the reply, then
draw the newest state you have. Errors carry no `version`; the state that explains a `stale` is already there or on its way.

**Safe resend: `key`.** Any command may carry `"key"`: a random string of 8 to 40 characters, new for every press. For two minutes the
server remembers the answers to your last 64 keys and repeats the answer (with the new `id` in `re`) instead of doing the command again.
- After a reconnect, send every unanswered command again with its old `key`. It works from another tab of the same browser too.
- `slow_down` and `server` are not remembered, because nothing was done: the same key may be tried again after a moment.
- Keys do not survive a server restart. Compare `state.boot` with the one from when the command was sent. If it changed, send only `act` again
  (its `turn_id` makes that safe) and drop the rest; the new state shows whether they arrived.
- After about 110 seconds without an answer give a command up instead of sending it again (`act` is always safe): the server may have
  forgotten its key and would do it twice.
- A command the server has read is carried out even if the socket dies right after.
- `leave` has no reply. Sent twice, the second finds the socket closed with 4001.

**Ping.** Send `{"type": "ping", "t": <number>}`, without `id` or `key`. Get `{"type": "pong", "t": <same>, "now": <server ms>}`. It waits for nothing
else, changes nothing, is not counted as a message, and does not count as being connected. Per person 40, then 5 a second; above that
pings are dropped without an answer. If several wait on a slow line, only the newest is answered.
Clock offset: `now + roundtrip / 2 - <your clock at arrival>`, from the ping with the shortest round trip.

**Screen.** Send `{"type": "screen", "small": true}`, without `id` or `key`, first thing on every connection, and again when it has changed for 2 seconds: is this a phone, by the short side of the page (under 500)? Yes or no and nothing else;
any other shape is `invalid`. No answer comes. A connection that says nothing is no phone, and a person's newest connection counts. It is forgotten with the connection: not stored, not in the table log or the game log. Said too often it is told with the next state.

**Usage.** `{"type": "ux", "events": [[kind, what, how, n], ...]}`, without `id` or `key`, up to 80 events: see docs/SPEC.md, Usage log. No answer ever comes, whatever is in it. Per person 6, then 1 every 5 seconds.

| Close code | Meaning | Do |
|---|---|---|
| 4001 | signed out: you left, were kicked, moved device, or the table closed | `GET /api/t/{code}` and show that screen |
| 4002 | too many tabs, this one was the oldest | say so, do not reconnect by itself |
| 1008, 1009, 1003 | flooding, message too big, not text | a bug in the page |
| 1012 | planned server restart | reconnect after 0.3 to 1.5 seconds, random, without a warning. The table and the hand go on |
| 1013 | your side reads too slowly and too many answers are waiting | reconnect and send unanswered commands again |
| other | network, or the server died | reconnect at once, then after 1 to 2 seconds with some randomness. `GET` status if the socket is refused |

### Playing
**`act`** `{"id": 1, "key": "q8Zr1yB0uXw3", "type": "act", "turn_id": "8066b58c309b3501:4", "action": "fold"}`: `turn_id` must be copied from the
state the button was drawn from. It is a new string for every decision, so an old or repeated press can never act on a later turn: it gets `stale`.
`hand` and `turn` from `state.hand` say the same and are what older pages send. Send either `turn_id` or both of them; everything sent must
match. The table below uses the long form.

An action counts if the server read it before `timer.bank_deadline`, even if it was busy at that moment and got to it later.

| Button | Message | Drawn when |
|---|---|---|
| Fold | `{"id": 1, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "fold"}` | `legal.fold` |
| Check | `{"id": 2, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "check"}` | `legal.check` |
| Call | `{"id": 3, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "call"}` | `legal.call` is a number |
| Bet | `{"id": 4, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "bet", "amount": 60}` | `legal.raise.kind` is `bet` |
| Raise | `{"id": 5, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "raise", "amount": 120}` | `legal.raise.kind` is `raise` |
| Complete (stud, later) | `{"id": 6, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "complete", "amount": 20}` | `legal.raise.kind` is `complete` |
| Draw | `{"id": 7, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "draw", "cards": [0, 3]}` | `legal.draw`; `cards: []` stands pat |
| Draw one, open | `{"id": 7, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "draw", "cards": [3], "open": true}` | `legal.draw.open` and exactly one card is chosen |
| Keep the open card, or not | `{"id": 7, "type": "act", "hand": "8066b58c309b3501", "turn": 5, "action": "draw_keep", "keep": true}` | `legal.draw_keep` |
| Throw a card away | `{"id": 7, "type": "act", "hand": "8066b58c309b3501", "turn": 6, "action": "discard", "cards": [2]}` | `legal.pick` |
| Split your cards | `{"id": 8, "type": "act", "hand": "8066b58c309b3501", "turn": 3, "action": "split", "cards": [0, 4]}` | `legal.pick` |
| Pass cards on | `{"id": 9, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "pass", "cards": [0, 2, 3]}` | `legal.pick` |

`amount` is the **total** bet for the street, not the chips added. "Raise to 120" sends 120. It is left out of all others. Errors: `stale` (the turn has moved on: ignore it, a new state is there or on its way), `not_your_turn`, `illegal`.

**The draw in Drawmaha, Drawmaha 49, Drawmabacc, Drawmajack and Tic Tac Drawmabacc.** `hand.street` is `"draw"`, there is no betting on it, and `hand.to_act` says whose draw it is. Everybody still in draws once, from the left of
the button, also who is all in; the new cards come before the next player decides. `cards` are positions in your own `cards`; new cards are at the end.
- One card may be taken open (`open: true`). Then it is dealt face up, last in that player's `cards` for everybody, and the same player is to act again with
  `legal.draw_keep`. Keep: it stays in the hand, and open until the hand is over or folded. Refuse: another one comes face down and is final. Two or more cards always come face down.
- Everybody sees `drew` (`[2]`, `[0]` for pat, `[]` not yet) and these `hand.log` entries: `{"type": "draw", "seat": 1, "count": 1, "open": true}` (`open` only when true),
  `{"type": "draw_open", "seat": 1, "card": {"card": "Jd", "deck": 0, "i": 17, "salt": "..."}}`, `{"type": "draw_keep", "seat": 1, "keep": false}`. That is the only place where a refused
  card can still be read. All other discards are sent to nobody, their owner included: remember them in the page if you want to show them.
- Time over: stand pat, or keep the open card. Each of the two decisions has its own time.
- Players who are all in before the draw show their hands only after the last draw. "Run it twice?" comes after that, so the runs differ from the turn on.
- When the deck runs out, folded hands and other players' discards are shuffled into a new one: `{"type": "reshuffle", "deck": 1, "of": "discards"}` in the log, with `of` `"folded"` or `"both"` if folded hands went back in; the table's log has a line as well. All open cards then have a new `deck`, `i` and `salt`.
- No rabbit hunt if the hand ended before the draw, or if too few cards are left in the deck (many draws and two boards): `too_late`.

**Double board.** With the host setting `double`, every hand of a game that can (all but `tesseract`, `sodraw` and `sodrawbacc`) has two boards, or with dealer's choice when the chooser says so: that hand, or with `"orbit"` every hand until the next choice. `hand.double` is `true` then, and missing otherwise; `hand.name` ends in ", double board". A flip has them when it was started with `"double": true`, whatever the host setting. `hand.boards` is there from the deal, both boards, and grows by a street on each at once; `hand.board` is the first of them. The streets in the log have no `run`, but the wins do,
1 or 2, as when a hand is run twice: each board is half of every pot, the odd chip on the first, and in split games each half has its parts. If everybody else folds there is one win without `run`. It is never run twice. `rabbit.cards` has first what the
first board lacks, then as many for the second.

**The split in Simultaneous Omaha Hold'em** works like the discard below, on the street `"split"` before the flop: `legal.pick` is `{"do": "split", "count": 2}`, and
`{"action": "split", "cards": [0, 4]}` names the two for Hold'em; the other four are for Omaha. When all have chosen, everybody has `"split": true`, and wherever six cards are sent the first two are
the ones for Hold'em. Everybody sees `{"type": "split", "seat": 1}` in the log and nothing about how. In a flip nobody splits: the first two cards dealt are for Hold'em.
**With seven cards**, in `sobacc`, `sojack`, `sodraw` and `sodrawbacc`, it is the same: two for Hold'em, and the other five are a hand of `omahabac`, `omahajack`, `drawmaha` or `drawmabacc`. The parts are
`omaha`, `holdem` and then the other ones of that game, in this order. After the flop betting of `sodraw` and `sodrawbacc` there is a draw as in `drawmaha`, but `legal.draw` has `"from": 2`: the positions
in `cards` start there, and an earlier one is `bad_cards`. The two always come first. No double board in these two.

**The auction** in `auction`, `auctionplo` and `auctionbacc` comes on the street `"preflop"`, before the betting. `hand.auction` is there for the whole hand and missing in other games and in a flip:
`{"phase": "bids", "most": 200, "said": [1], "bids": null, "tied": false, "lots": [{"cards": [...], "seat": null}, ...], "deadline": 1798334260595}`.
- `phase`: `null` while cards are dealt, `"bids"`, `"picks"`, `"look"` (all picks lie open), `"over"`. `most`: the highest bid. `said`: who has bid. `lots`: the open cards, players + 1 of them, each in a list `cards` of its own; `seat`: who took it.
  `lots` is `null` from `"over"` until `hand.done`: the picks are nobody's to know. `deadline` counts for `"bids"` and `"look"`; a pick has `timer`.
- In `"bids"` `hand.to_act`, `turn_id` and `timer` are `null`. Whoever is in the hand has `state.bid`: `{"most": 200, "yours": null}`, `most` never over the stack, `yours` the bid once it is in. Nobody else has it.
  `{"id": 9, "type": "bid", "hand": "8066b58c309b3501", "amount": 40}` bids, once; 0 is no bid. Errors: `stale` (no bids are open), `forbidden` (not in the hand), `illegal` (has bid already, or too much).
- When all who are here have bid, or at the deadline, `bids` is `[{"seat": 1, "amount": 40}, ...]` in the order in which they pick, `tied` says whether some were equal and drawn, and `pot` has them all.
- To pick: `legal.take` is the list of the numbers in `lots` that are left, and missing on every other turn; all else is off. `{"type": "act", "action": "take", "cards": [2], ...}` takes number 2. Players may choose before their turn, but only the page knows. On their turn the page lifts the card at the first press and takes it at the second, or half a second before the time is over.
- `hand.log` has `{"type": "auction"}`, a `bid` with `seat` and `amount` for everybody at once, `{"type": "take", "seat": 1}` without the card, and `{"type": "turned"}` when the picks are turned over.

**Teams** in `teamplo`. Every entry of `hand.players` has `partner` (a seat) and `decides` (`true` for the one of the two who bets in this betting round; `false` for all once the hand is done). Both fields are missing in other games. Your partner's cards are `{"down": true}` like anybody's until they are shown.
- `hand.to_act` is always one who decides, and only they have `state.legal`. Its amounts are what **each** of the two puts in, as are `bet`, `call` and `raise` everywhere; `pot` and `pots` have the chips of both.
- `hand.log`: after a `call`, `bet` or `raise` comes `{"type": "join", "seat": 4, "amount": 40}`, what the partner adds. A `fold` comes twice, once for each. `wins` has a line for each partner, half of the team's chips.
- When the one who decides is out of time or gone, `decides` goes to the partner for the rest of the hand, and `turn` goes up by one. With four or six players in the hand only; else another game is dealt.

**The dice in Crayfish.** The streets are `"preflop"`, `"flop"` (all five board cards), `"turn"` and `"river"`, with a betting round after each. The last two deal no card: a die is thrown for each. Only in `crayfish`, `hand` has
`"dice": {"seals": ["…", "…"], "thrown": [{"n": 3, "i": 52, "salt": "…"}], "out": [2]}`, also in `history`, there without `seals`.
- `seals`: of both dice, from the start of the hand. `thrown`: those that lie on the table; `sha256(salt + byte i + "d3")` is `seals[i - 52]`. Of one that has not been thrown there is only its seal.
- `out`: which places of `hand.board` are out of play, from 0. The cards stay in `board` with everything a CARD has. With two boards the same places are out on both.
- `hand.log` has `{"type": "die", "n": 3}` right after its `street`. A 6 takes no card, and a number that came before takes none either.
- With everybody all in the hands open, `to_act` is `null`, and the server throws each die when its time has come. `run_twice` is not asked.
- `rabbit` has `dice` too, those that would have come, as in `thrown`. It is left out when there are none. `cards` may be empty: the board was there, but not both dice.

**Dice bombs.** With the host setting `bomb_dice` other than `"off"` they are on offer beside the bomb pots: `choose_game` and `pick_game` ask for one with `"bomb": "dice"` (`illegal` while they are off), and where chance draws bombs every other one is. Then everybody's die is thrown at once, before the deal. `"pay"`: your number is how many big blinds you put in, in the game that was picked.
`"cards"`: everybody puts in `bomb`, and your number is how many cards you get. `"both"`: one die for both. The last two are always dealt as No Limit Hold'em (`hand.game` is `"nlhe"`), whatever was picked, and the best five of all your cards and the board count.
- `hand.by_dice`, only in such a hand, is `{"kind": "both", "limit": "pot", "seals": ["…"], "thrown": [{"seat": 0, "n": 6, "i": 52, "salt": "…"}, …]}`, one entry for each player in the order of play from the first state on; also in `history`. `sha256(salt + byte i + "d6")` is the seal at the same place of `seals`. In Crayfish they begin at 54.
- `hand.bomb` is one point of the die in chips with `"pay"` and `"both"` (a big blind), the ante with `"cards"`. The `ante`s of the log say what each put in.
- Unequal antes lie in the main pot and nobody has to match them. Who had too few chips for their number wins from each at most what they put in. What only one player could win is not taken from them.
- How many cards somebody has is public, `players[].cards` has one entry for each; which ones they are is not.
- The log says ", dice bomb" where it says ", bomb pot" of the others.

**The discard in Crazy Pineapple.** `hand.street` is `"discard"`; everybody still in, also all in, throws one card away, at the same time: `legal.pick` is `{"do": "discard", "count": 1}`, and all else is off. In Irish `count` is 2 and `cards` names both.
It goes exactly as the passes below, with `state.passing`, `ready` and your own `passing`. When the last one has chosen, `hand.log` gets `{"type": "discard", "seat": 1}` for everybody at once, in the order of the seats,
and all have one card fewer in `cards`. The card itself is sent to nobody, ever, its owner included. Time over: the server picks (docs/SPEC.md).

**`take_back`** `{"id": 12, "type": "take_back", "hand": "<hand.hand>", "turn": 4}`: what you chose at the same time as the others (discard, split or pass) as if you had not, while `you.take_back` is there. You have `legal.pick` again, with the
same `turn`, in what is left of the same time and time bank. For the others you are waited for again, and nothing says that you had chosen something else. If your time runs out, your first choice counts. `stale`: too late.

**The passes in Omaha 49 Pass.** On `"first pass"`, `"second pass"` and `"third pass"` everybody still in, also all in, has `legal.pick` `{"do": "pass", "count": 3}` (then 2, then 1) at the same time.
`hand.to_act` and `timer` are `null`; `state.passing` says who is waited for and until when. `hand.turn` and `turn_id` stay the same until the last one has chosen, so a choice is never `stale` because somebody else was
quicker. A choice can be taken back until the last one has chosen, with `take_back`. Then all cards move at once, and `hand.log` gets one `{"type": "pass", "seat": 1, "to": 2, "count": 3}` for each, in seat order whoever was first.
- `players[].ready` is there only while everybody chooses, and only for who is still in: whether they have chosen. That is all others learn before the cards move, and the counts all they learn after.
- In your own entry only: `passing`, the codes you have chosen while the others still think, and `passed`, one entry for each pass so far: `{"to": 2, "gave": ["As", "7d", "2c"], "from": 0, "got": ["Kh", "Kd", "3s"]}`.
- `hand.places`, in a game with a pass from the deal on: drawn by chance for each hand, from 1 to one less than were dealt in, the same for everybody. With `n` still in, everybody's cards go `(places - 1) mod (n - 1) + 1` seats clockwise, counted among those `n`. Missing in hands from before: 1.
- Time over, or not there: the server passes cards by chance. A flip has no passes.

**`run_twice`** `{"id": 19, "type": "run_twice", "turn_id": "8066b58c309b3501:4", "yes": true}`: answers `state.run_twice`, "Run it twice?".
- Asked when the betting is over because players are all in, two or more hands are live and board cards are still to come. Everyone still in the hand is
  asked, also someone with chips left. Their hands are shown first. Only if the host setting `run_twice` is `ask`.
- It runs twice only if **all** say yes. The first no ends it at once; no answer within 10 seconds, from when the page has shown the last bet and the hands, counts as no. Somebody who left the
  table cannot say yes, so then it runs once without waiting. A yes is open to the table at once: `run_twice.twice` has the seats that said it.
- Who has said `runs` ahead is not asked: "once" decides it at once, "twice" is their yes. If all say twice nobody is asked, and the first card waits until the page has shown the hands.
- `turn_id` is optional but makes a resend safe, as in `act`. Errors: `stale` (nothing is asked now, or `turn_id` is old), `forbidden` (you are not asked).
- The table log says "Maya wants it once: the rest of the board is dealt once", without the name if time ran out or somebody left, or that it is dealt twice.
- Once: the rest of the board and the result come in one state, as always. Twice: `hand.boards` appears, and one street comes every 1.5 seconds, first all
  of run 1, then all of run 2. Meanwhile `hand.to_act`, `turn_id` and `timer` are `null` and `hand.done` is false.

**The river peel.** All in, all hands open, one river to come: a player in the hand may bend it up for everybody. `state.peel` says when.
**`peel`** `{"id": 35, "type": "peel", "hand": "8066b58c309b3501"}`: takes it, while `state.peel.by` is `null`. The first one has it, for 8 seconds; the others get `stale`. Who is not in the hand any more gets `forbidden`.
**`peel_turn`** `{"id": 36, "type": "peel_turn", "hand": "8066b58c309b3501"}`: turns the card over, from who has it. The next state has the river and the result. It also turns when the time is up, or when they leave or lose their connection.
  Baccarat, see `state.house`: with `"turn": house.turn` too, so that a late press does not turn the next card (`stale`). There is no `peel` there: the server says whose card it is.
**`peel_at`** `{"type": "peel_at", "hand": "8066b58c309b3501", "at": [500, 1000, 520, 640]}`, without `id` or `key`: where the card is held, from who has it. A point on the edge of the card as it lies on its side, then where that point is now, in
thousandths of its width and height: the first two from 0 to 1000 with one of them 0 or 1000, the others from -300 to 1300. 12 a second, more are dropped. Nothing comes back. The others at the table get the same message, once; it is stored nowhere.

**The roll.** On the river, facing a bet, when a call or a fold ends the hand, the player may let the table watch chance decide. All hands still in are opened first.
**`roll_offer`** `{"id": 33, "type": "roll_offer", "hand": "8066b58c309b3501", "turn_id": "8066b58c309b3501:9", "call": 40}`: 40% call, 60% fold. `call` is a whole
number from 5 to 95. Draw the button when `legal.roll` is true. `hand` is optional. In spite of its name nobody is asked: the host's setting `roll` is the consent of the table.
- It does it all in one step: all hands still in are opened, 1 to 100 is rolled, `1` to `call` calls and anything above folds, and the hand is over. Everyone gets
  **one** state with `hand.roll`, all those cards, `done: true` and the result. The animation is up to the page. The next hand waits until that has been shown (see `next_hand_at`).
- Nobody can back out after that, and there is never a second roll: sent again it gets the same reply (`key`) or `stale`, also after a restart.
- Errors: as `act`. `illegal` also when somebody still acts after you, there is no bet, or the host turned rolls off.
- **`roll_answer`** `{"id": 34, "type": "roll_answer", "yes": true}` is from before, when the others were asked. It always gets `stale`.

**Random games.** With the host setting `choice` `"random"` nobody chooses: `state.choosing` stays `null`, and `choose_game` gets `stale`, `pick_game` `illegal`. The server draws one of `games` for every `rotate_every` hands, 1.2 seconds before
`next_hand_at` or with the deal, never the same twice in a row while there is another. Then the log says "Random game: Drawmaha 49" (with ", double board" and ", bomb pot" where it has them) and `table.game` is that game. The host's `draw` says what chance decides:
`"game"` the game alone (one board, no bombs, whatever `bomb` and `double` say), `"all"` also a bomb pot (1 in 5) and two boards (1 in 4, in games that can have them), `"bombs"` the game of what is always a bomb pot, `"double_bombs"` the same with two boards always, only from games
that can have them. A bomb is as big as `bomb` says, so all but `"game"` need one (else `invalid`), and `"double_bombs"` needs one of `games` that can have two boards (else `no_double`). What was drawn stays for the `rotate_every` hands and is in `table.drawn`: `{"bomb": true, "double": false}`, `null` while the draw is still to come and without random games.

**`choose_game`** `{"id": 38, "type": "choose_game", "game": "nlhe", "bomb": false}`: dealer's choice, when `state.choosing.yours` is true. `game` is one of `choosing.games`, or for who may build (`table.build`) any mix without a name of its own (docs/MIX.md): it is on tonight's list from that deal on, called `name` if that comes with it.
- Only with the host setting `choice` `"hand"` or `"orbit"`: `"hand"` asks before every hand, `"orbit"` before the first one and then each time the button has gone once around. The player who gets
  the button chooses; the game stays until the next choice. With a single game in `games` nobody is asked, unless bomb pots are on.
- The host decides what can be chosen: the table's `games`. A game without enough cards for those who would be dealt in is not in `choosing.games`.
- `bomb` (optional, default false): with the host setting `bomb` above 0, `choosing.bomb` is the ante in chips and the chooser may ask for a bomb pot. It is for this one
  hand, or with `"orbit"` for every hand until the next choice. No choice in time, or away: no bomb.
- `double` (optional, default false): two boards, when `choosing.double` is true and the game can. For as long as `bomb`: this one hand, or with `"orbit"` every hand until the next choice. Goes together with `bomb`.
- `"bomb": "dice"` is a dice bomb, see there. `choosing.bomb` is the ante of an ordinary one.
- A bomb pot: everyone dealt in antes that much, or all they have. No blinds and no betting before the flop; then as always, from the left of the button. `hand.bomb` is the
  ante. The log has the `ante`s, then the streets `preflop` (only the deal) and `flop`. Hands can be all in, or run twice, from the antes on.
- `state.choosing` appears as soon as the hand before is over, but `table.pick_seconds` begin when the page has shown the end of it, and 2.5 seconds later: that is when the question comes. `deadline` is `null` without a limit. The hand is
  dealt when the choice is made and `next_hand_at` would have come. No choice in time, or the player is away (`connected` false): what they had pressed is dealt, see `mark_game`, else the last game goes on.
- It holds up nothing but the deal. Who leaves, sits out or goes broke while choosing passes it on to the next player, with new time. Who is choosing keeps it, and gets the
  button, even if somebody sits down before them. While the table is paused or a flip is offered `choosing` is `null`; afterwards it is asked anew, unless it was already made.
- The choice is final. The table log says "Maya chose Pot Limit Omaha", or "Maya did not choose, so Pot Limit Omaha goes on". `table.game` is the chosen game at once.
- `"game": "random"` (not in `choosing.games`; also in `pick_game`): the server draws one of them. From then on it is a pick ahead: `choosing` is `null`, `you.pick` has `"game": "random"` for its owner only, and it can be changed
  until it is drawn, 1.2 seconds before `next_hand_at` or with the deal. Then the log says "Maya chose a random game: Drawmaha 49" and `table.game` is that game. `double` is fine if any game of the table can; if the one drawn cannot, it has one board.
**`mark_game`** `{"id": 38, "type": "mark_game", "game": "nlhe", "bomb": false, "double": false}`: while you choose, what is pressed in your menu now, with `name` as in `choose_game`. It is what is dealt if your time runs out. Without `game`: nothing.
Nobody else is told: they see no change, and it is in no log. You alone have it back in `choosing.pressed` (`null` at first), for a page that reloads. Errors as for `choose_game`. A bank or open-face can't be pressed: they are never dealt without your word.

**`pick_game`** `{"id": 39, "type": "pick_game", "game": "plo", "bomb": false, "double": false, "always": false}`: the same ahead of time, by anybody, whenever they like. Without `game` it is taken back. Whoever gets the button with a pick is not asked: it is used at the deal, and until then it can change. Only its owner sees it, as `you.pick`, and `you.pick_next` is `true` for them between two hands when it is the next to be dealt. `you.pick_soon` is `true` during a hand for whoever is asked for the next game after it, as far as the seats say it by then. `pick_game` without `game` then asks them as if they had no pick; the deal waits for nothing else. It counts once, or with `always` every time. `choose_game` takes `always` too and then leaves such a pick; without it, an old pick is gone. A pick that cannot be dealt now is skipped and the question comes. Error `illegal`.

### Being the bank
With the host setting `house` (default `false`), whoever chooses the game may be the bank for one round of blackjack or baccarat in its place. With `side_bets` too (default `false`) they may allow side bets. The rules are in docs/SPEC.md, Play rules.

**`house_open`** `{"id": 41, "type": "house_open", "game": "blackjack", "max_bet": 50, "sides": true}`: in place of `choose_game`, by the same person at the same time. `game` is one of `choosing.house.games`,
`max_bet` what each player may bet at most, from `choosing.house.min` to `.most[game]`, an even amount in blackjack. `most` is 10,000,000, or less if your own limit does not reach further. `max` is the least of them, `usual` a sensible start, `quick` some to tap, `worst` by game how many times the max bet you lose at the very worst, `tie_worst` in baccarat how many times the most on a tie, if that is more. `share`: what you can lose to each player, `null` without a limit; the most on a tie follows from it (`house.tie_max`). `games` lacks one your limit is too low for, and `house` is `null` without any, and for everybody but who chooses: it would tell their limit. The max bet can be less when the cards come, if more people play or chips are gone by then. Errors as for `choose_game`; `illegal` also for another max bet. `bank_wait`: they were the bank and `choosing.house.wait` more orbits must go by, 0 when none. An orbit is one time that the button came to them, and the setting `house_wait` (0, 2, 3 or 5, default 3) how many it takes. `edge` by game: from and to how many percent of all bets the bank gains on average, in baccarat on Banker and on Player; `others`: how many may bet. Before December 28 this was `cap`, now `invalid`.

`sides` (default `false`): may the others make side bets, only where the table has `side_bets`: without it `choosing.house.sides` is empty. Then the most for `max_bet` is `choosing.house.sides[game]`, which lacks a game your own limit is too low for; `side_worst` by game times the most for one side bet is what they add to the most you can lose. At the deal
the max bet may get smaller for it, or there are none after all: `house.side_max` says so.

**`house_bet`** `{"id": 42, "type": "house_bet", "hand": "8066b58c309b3501", "amount": 20, "spot": "player", "sides": {"player_pair": 4}}`: while `house.phase` is `bets`, by anybody dealt in but the bank. 0 is "not this time".
Can be changed until the cards come: when everybody who is connected has said, or at `house.deadline`, 20 seconds. `spot` in baccarat only: `player`, `banker` or `tie`. `house.most` is the most you can bet
on each spot: the max bet, on a tie `house.tie_max`, or less by your own limit. It may be more than your stack: what you lose beyond that comes from your bankroll. `tie_max`, for everybody and `null` in blackjack, is the max bet, or less if the bank's limit does not reach for 8 times that to everybody; 0: no bets on a tie this time. `fee`: the commission on a win on `banker` in percent, 5, rounded for the bank to a whole chip or cent, but the win is at least 1. 0 in blackjack, and in a baccarat round from before December 29, which is paid by the rules of then. In blackjack only even amounts, as a blackjack pays half as much again. Errors: `no_room` (over the limit, which may have moved), `illegal`, `forbidden`, `stale`.

`sides`, only when `house.side_max` is there, and with an amount: `pairs` and `three` (Perfect Pairs, 21+3) in blackjack, `player_pair` and `banker_pair` in baccarat, each up to `house.side_max`. Together with `amount` not over `house.funds`, else `no_room`. Every `house_bet` replaces the one before, side bets too.

**`house_act`** `{"id": 43, "type": "house_act", "turn_id": "8066b58c309b3501:1", "action": "hit"}`: blackjack, when `house.legal` is there. `action`: `hit`, `stand`, `double` or `split`. Errors as `act`.

`state.house`: the round, also after its end until something else begins, else `null`. While it is there `hand` is `null`. Everybody gets the same but `most`, `legal`, `funds` and `own`, your chips without what is bet: more than that comes from the bankroll.
- `phase` `bets`, `play` or `done`. `bank` is a seat, `max_bet` the most each player may bet, `cap` and `room` are `null`, but in a round begun before December 28: there `cap` is the most the bank can lose. `cards` are the bank's in blackjack, the second one `{"down": true}` until the players are done. `sides` `{"player": [], "banker": []}`, `won` a spot: baccarat. Baccarat that is peeled is in `play` while `state.peel` is there: cards nobody has turned are `{"down": true}`, third cards are only in it once it is their turn, `won` and every `net` are `null`, those of side bets until the four first cards are open; `turn` goes up by one with each card, and the `log` has a `turn` with its `spot`. `to_act`, `legal` and `turn_id` stay `null`.
- `players`, from the left of the bank, the bank last: `bet` in all, `spot`, `said` (they have bet or passed), `hands` `[{"cards", "bet", "end": null | "stand" | "bust" | "blackjack", "doubled", "net"}]`. `net` once it is over. `bankroll`: only there if they lost more than their stack, how much of it came from their bankroll; `stack` is 0 then.
- `side_max`: the most for one side bet, `null` without them. `players[].side`: `[{"bet": "pairs", "amount": 4, "made": null, "net": null}]`. `made` is what it won with (`pair`, `twin`: the same card twice, `flush`, `straight`, `trips`, `straight_flush`) and `net` what it won or lost, from the cards that decide it on; lost: `made` stays `null`
  and `net` is below 0. `bet` and `hands[].net` are without side bets, `players[].net` and the stacks with them. `funds`, only for yourself and while bets are open: what your bets may come to in all, `null` without a limit.
- `to_act` a seat, `at` which of its hands. `legal`: `double` and `split` are what they cost or `null`; `book` is the best of the four, for a button; `full`: only in an old round, not possible because the bank could not pay it.
- `people[].stack` is without what is on the table, for the bank all it has (without the cap when `max_bet` is `null`). `timer` works as in a hand.
- `seals`: one list. A card's `i` is its place in it (0 to 103 in blackjack, two packs) and the check is the same.
- The `log` has `bet` (with `sides` as they were sent, if any), `skip`, `deal`, `hit`, `stand`, `double`, `split` and `bank`: from there on the bank played. All its cards come in one state; the page takes its time.

`state.house_past`: the last 20 rounds, a line each: `{"hand", "game", "at", "max_bet", "bank": name, "won": the bank's, "after": the poker hand before it, "players": [{"person", "name", "bet", "net"}]}`, `bet` and `net` in all, `side` for who had side bets: what those won or lost, and `bankroll` for the bank or a player who paid that much of it from their bankroll. They are not in `history`.

### Open-face Chinese
Settings `ofc` (`"off"`, `"on"`, `"only"`), `ofc_point` (chips for a point, 0 for half a big blind) and `ofc_jokers`, also for a new table. Rules, and what happens with more than three players: docs/OFC.md.

**`ofc_open`** `{"id": 44, "type": "ofc_open", "point": 10, "jokers": false}`: in place of `choose_game`, by the same person at the same time, when `choosing.ofc` is there: `{"point": the usual, "quick": [values to offer], "max", "jokers", "fits"}`.
`fits` is false with more than three players. Errors: `stale`, `forbidden`, `illegal`, `too_many_players`.

**`ofc_set`** `{"id": 45, "type": "ofc_set", "hand": "8066b58c309b3501", "round": 1, "front": [0], "middle": [1, 4], "back": [2, 3]}`: places in your own `ofc.mine.cards`. Those not named are thrown away. `round`: 1 to 5, or 0 in Fantasyland.
All five in round 1, two of three later, 13 in Fantasyland. Errors: `stale`, `forbidden`, `not_your_turn`, `illegal`.

`state.ofc`: the hand, also after its end until something else begins, else `null`. While it is there `hand` is `null`. Everybody gets the same but `mine`.
`{"hand", "game": "ofc", "name", "phase": "play" or "done", "round", "turn", "to_act": seat or null, "button", "point", "jokers", "players", "pairs", "mine", "log", "seals"}`
- `players`, from the left of the button: `{"seat", "person", "name", "stack", "fantasy": cards or 0, "waits": cards still to set (not told of Fantasyland), "rows": [front, middle, back]}` with cards as in `hand`; the two jokers are `"X1"` and `"X2"`.
  At the end also `"result": {"foul", "next": Fantasyland cards for the next hand or 0, "rows": [{"name", "royalty", "stands": [the card each joker is]}], "points", "net": chips, "bankroll": of it from the bankroll, "missing": not paid, beyond the own limit}`.
- `pairs`, at the end: `{"a", "b", "rows": [1, 0 or -1 for a], "scoop", "royalties", "points"}`.
- `mine`, only yours and only until the end: `{"round", "now": may you set, "cards", "dead": thrown away, "rows": in Fantasyland what you set, else null}`.
- `log`: `{"seat", "round", "rows": places in the deck}`. Fantasyland comes in it at the end. Until you have set your own cards in Fantasyland, `rows` of all others are empty, here and in `players`. `passing.waiting` says who is waited for when only Fantasyland is left.

`state.fantasyland`: `[{"person", "cards"}]`, who has it in their next hand of open-face. `state.ofc_past`: the last 10 hands, `{"hand", "at", "point", "jokers", "button", "pairs", "players": [{"seat", "person", "name", "fantasy", "result"}], "steps": [{"seat", "round", "rows": [cards]}]}`.


### Games beside the table
Each has a page of its own, `/t/{code}/{name}`, the same for every code, on the same socket and state. `you.held` is what you have bound in all of them, for you alone: it counts as bought in for `you.limit` and `you.credit`, and is free again or on your ledger line when the game says so. For the server see `poker/beside.py`.

### Open-face matches
On `/t/{code}/openface`, two or three people, several hands. Rules and money: Matches in docs/OFC.md. Settings `openface` (`true` or `false`), also for a new table. Nothing here waits for a hand at the table.
- **`openface_ask`** `{"id": 60, "type": "openface_ask", "to": ["c96fe4c7b93eb33c"], "terms": {"point": 5, "stop": 100, "jokers": false}}`: challenge one or two people. `stop`: the stop loss in points, 10 to 1000. To join a match that runs, `match` in place of both: `{"id": 61, "type": "openface_ask", "match": "5b0c9f7e21d4a836"}`; both players have to agree.
  Errors: `face_busy` (you play or have asked already), `face_taken` (one of them plays), `face_wait` (one of them said no), `own_limit`, `invalid`, `stale`, `illegal` (switched off, full, or a point worth too much).
- **`openface_answer`** `{"id": 62, "type": "openface_answer", "ask": "8a0c9f7e21d4a836", "ok": true}`: the match begins, or they join from the next hand, with the last yes. One no ends it. Errors: `stale`, `face_busy`, `own_limit`, `illegal`.
- **`openface_cancel`** `{"id": 63, "type": "openface_cancel", "ask": "8a0c9f7e21d4a836"}`: take your own back. Errors: `stale`.
- **`openface_set`** `{"id": 64, "type": "openface_set", "match": "5b0c9f7e21d4a836", "hand": "8066b58c309b3501", "round": 1, "front": [0], "middle": [1, 4], "back": [2, 3]}`: as `ofc_set`, in your match. Errors: `stale`, `not_your_turn`, `illegal`.
- **`openface_leave`** `{"id": 65, "type": "openface_leave", "match": "5b0c9f7e21d4a836", "on": true}`: leave after this hand, between two hands at once. `false` takes it back. Errors: `stale`.

`state.openface`: `null` or `{"matches": [...]}`, the same for everybody at the table and who watches it, but `hand.mine`. One that is over stays for half an hour, or until its players begin another. Each:
`{"match", "point", "stop", "jokers", "number": hands so far, "hand", "running": is it being played, "people", "joining": [{"person", "name"}], "waiting": [{"person", "deadline"}], "next": when the next hand is dealt or null, "over": {"why", "by": person or null} or null}`
- `hand` is as `state.ofc`, without `stack`. `people`: `[{"person", "name", "points", "net": chips, "fantasy": cards in their next hand or 0, "leaving"}]`, `points` and `net` for the match so far.
- `why`: `stop`, `left`, `away` (did not set a card in a whole hand), `done` (the game was ended), `off` (switched off), `closed`, `fault`.

`you.openface`, for you alone, `null` when it is switched off: `{"open": can a match begin, "match": the one you play in or join, "turn", "asks": what you are asked, "sent": what you asked or null, "wait": [{"person", "until"}] whom you may not ask yet, "left": what your own limit leaves or null, "usual": {"point", "stop", "jokers"}, "worst": the most points a hand can cost against one and against two}`.
An ask: `{"ask", "by": {"person", "name"}, "to": [the same], "yes": [person], "point", "stop", "jokers", "match": to join, or null, "until"}`. That somebody's limit was too small is told to them alone.

**A table with nothing but matches.** `POST /api/tables` with `"only": {"point": 5, "stop": 100, "jokers": false}`, the usual terms there. `state.table.only` and the `only` of `GET /api/t/{code}` have them, else they are not there. Nobody has a stack, no hand is dealt, and commands for the poker game are `illegal`. The host may `finish` though it never started.

**`runs`** `{"id": 43, "type": "runs", "always": "once"}`: your answer to "Run it twice?" from now on: `ask`, `once` or `twice`. At any time; while it is asked, it answers too. The table keeps it, so it counts while you are disconnected. `illegal` when the host has `run_twice` off and nothing is being asked.
`you.runs` is your own, `null` if you never said it at this table; nobody else is told before it is used.

**`straddle`** `{"id": 40, "type": "straddle", "on": true}`: straddle whenever I can, until taken back. By anybody at any time, so the deal never waits for it; it counts from the next deal. `illegal` while the host
has `straddle` off (taking it back always works). `you.straddle` is your own answer; nobody else is told before the deal. At the deal it is used if three or more are dealt in, the hand is no bomb pot or
flip, and the player left of the big blind (with three: the button) has said so, is connected and has more than twice the big blind. The log then has `{"type": "straddle", "seat": 4, "amount": 20}` after the blinds.

- Errors of `choose_game`: `stale` (nobody is choosing now), `forbidden` (somebody else is), `illegal` (not in `choosing.games`, a bomb while `choosing.bomb` is `null`, or `double` while `choosing.double` is false or for a game that cannot).

**`flip_join`** `{"id": 35, "type": "flip_join", "yes": true}`: your answer while `state.flip` is there. It can be changed until the flip closes. Errors: `no_flip`,
`forbidden` (you are not in `flip.eligible`), `table_full` (the deck has no cards for one more in this game; not possible with six seats).

**`show`** `{"id": 10, "type": "show", "cards": [0, 1]}`: positions in your own `cards`, shown to everyone. Only after a hand ends and
before the next is dealt (see `next_hand_at`). Error `too_late`. The first time each player does it, the next deal waits until 3 seconds after it at least.
**`rabbit`** `{"id": 18, "type": "rabbit", "hand": "8066b58c309b3501"}`: after a hand that ended before the board was complete, shows the
**whole table** the board cards that would have come. Until the next deal, from anyone who was dealt into that hand, folded or not. The
cards arrive as `state.rabbit`, and the table log says who asked. A second ask is `ok` and changes nothing. Nobody's hole cards are shown.
- Errors: `illegal` (the hand is still running, the board was complete, or the game has no board), `too_late` (the next hand is dealt, or
  the server restarted before anyone asked), `forbidden` (you were not dealt in).
- Offer it when `hand.done`, `rabbit` is `null`, `hand.board` has fewer than 5 cards (or `hand.dice.thrown` fewer than 2) and you are in `hand.players`.

**`sit_out`** `{"id": 11, "type": "sit_out"}`, **`sit_in`** `{"id": 15, "type": "sit_in"}`: from the next hand. The hand you are in goes on as
usual, `you.sitting_out` is already `true`, and you still have to act: say "from the next hand" while you are in `hand.players` and have not folded. Running out of time also sits you out, and `people[].away` says so.
Who ran out of time has only 5 seconds for each later turn in that hand. Acting (also offering or answering a roll, or run it twice) or `sit_in` brings them back: dealt in again, and normal time, at once if it is their turn.
If they or the host said that they sit out, acting gives them normal time and nothing else. With dealer's choice, letting the time to choose run out twice with nothing sent in between puts them away too: they are dealt that hand, and playing it brings them back.
Without a time limit neither happens to somebody who is there.
A lost connection does not stop or stretch the clock: the same time and time bank run. But if the time ran out while you were
disconnected, coming back sits you in again by itself.
**`leave`** `{"id": 12, "type": "leave", "after": true}`: in the middle of a hand or round the seat is given up when it is over and its end has been seen; until then `you.going` is `"leave"`, and `leaving` with `null` takes it back. Without `after`, or not in a hand (also after a fold), at once: folds when your turn comes and gives up the seat; your chips leave play and stay in
the ledger as what you left with. Ask before sending. There is no
reply: the socket closes with 4001. The last person to leave closes the table for good.
**`watch`** `{"id": 44, "type": "watch", "after": true}` (`after` as with `leave`, `you.going` is then `"watch"`): gives up the seat like `leave`, but goes on watching, see Watching. Errors `closed` (the host lets nobody watch), `watch_full`.
**`rebuy`** `{"id": 16, "type": "rebuy", "amount": 1000}`: asks for chips, 1 to 10,000,000. Works with chips left too (a top-up), and
before the first hand. One open request each. The host's own is approved at once.
- Approved chips land between hands: at once if no hand is running, else when it ends, even for someone not in it. A restart does not lose them.
- If the stack has grown meanwhile, the rebuy is cut to fit under 10,000,000 when it lands, or dropped if nothing fits. The log and the
  ledger show what really landed.
- Broke players are then dealt in on the next hand by themselves, unless they sent `sit_out`.
- Nobody but you, the host and the co-host learns of a request. When chips land the table log says "Leo rebought 1000".
- Errors: `rebuy_open` (you have one open, or approved and waiting), `too_many_chips` (stack and amount together above 10,000,000).

- Without asking it is approved up to `you.credit` in all, else it waits for host or co-host. Past `you.limit` it is refused with `own_limit`, whatever the host allows. See Ledger in SPEC.md for every combination.
- `match: true` (optional): up to the largest stack of the others. `amount` is what the page said that takes; the table works it out again now and when the chips come, and buys the smaller of the two. Errors: `illegal` (`table.match` is off), `no_match` (nobody has more).
- The host's limits, `table.buy_min` and `buy_max`: `buy_full` when the stack is as large as may be bought. An amount outside them is never approved by itself, whatever the credit: the host is asked, and `outside` in `rebuys` says which. What the host approves lands as approved. Their own is refused with `buy_range`; they have `set_stack`.
  Chips bought without asking that would go past the most when they land are cut to fit. If somebody went broke meanwhile and it is less than the least, it becomes a request.
- `limit` (optional): sets `you.limit` at once, together with the chips. It asks the host for nothing. Only with `"ask": true` beside it, and at a table without a credit line (`table.credit` 0), the host's yes to the chips also lets them buy up to it without asking.
  A seat request and `ask_seat` take `limit` and `ask` too: `approve` then gives that line, or with its own `limit` says up to where they need not ask, also to somebody who did not ask. Only the person, the host and the co-host see it, in `you`, `requests` and `rebuys`.

**`rebuy_cancel`** `{"id": 17, "type": "rebuy_cancel"}`: takes it back, also after approval as long as the chips have not landed. Error `no_rebuy`.
**`bankroll`** `{"id": 41, "type": "bankroll", "limit": 5000}`: your own limit, the most chips you will bring in all. At any time, also during a hand; it never changes chips. `limit` must be there, `null` takes it away.
- It counts at once, and the host is asked for nothing. `"ask": true` (optional) also asks them whether you may buy up to it without asking, if `table.credit` is 0 and it is more than `you.credit`: that waits in `state.bankrolls`. A new one replaces the one that waits, and any without `ask`, like `you.limit` once more, takes the question back.
  What the host has granted already stays. Until December 29 every limit asked.
- Errors: `below_bought_in`, `rebuy_waits` (chips you asked for would go past it), `limit_in_play` (a bet, the bank or a side game round that runs counts on more than that).

**`chat`** `{"id": 13, "type": "chat", "text": "nice hand"}`: 1 to 200 characters.
**`throw`** `{"id": 14, "type": "throw", "person": "c96fe4c7b93eb33c", "item": "tomato"}`: at somebody else who has a seat, at any time. `item` is `tomato`, `egg`, `pie`, `fish`, `beer`, `rose`, `clover` or
`heart`. Everybody connected at that moment gets `{"type": "throw", "from": "9c40d0b4f9c16bb9", "to": "c96fe4c7b93eb33c", "item": "tomato"}`, a message of its own beside `state`: once, without a version, stored nowhere
and never sent to who comes later. Errors: `illegal` (at yourself, or `table.throws` is off), `no_person`, `slow_down`.
**`emote`** `{"id": 14, "type": "emote", "emote": "laugh"}`: a mood of your own, at your own seat, at any time. `emote` is `laugh`, `cry`, `tilt`, `sweat`, `think`, `nh`, `wow`, `clown`, `sleep`, `rich`, `bye`, `beg`, `sus`, `cooler` or `luck`. `luck` may have a `person`, somebody else who has a seat: `{"id": 14, "type": "emote", "emote": "luck", "person": "c96fe4c7b93eb33c"}`; with any other that is `invalid`.
Everybody connected at that moment gets `{"type": "emote", "from": "9c40d0b4f9c16bb9", "emote": "laugh"}`, in the same way as a throw, with `"to"` as well if there was a `person`. Errors: `illegal` (`table.throws` is off, or it is to yourself), `no_person`, `slow_down`. Who watches gets them and sends none.
After each `emote` and `throw`, and on a new connection while there is a wait, all pages of that person (nobody else's) get `{"type": "wait", "what": "emote", "ms": 5000, "of": 5000, "hand": null}`: so long until the next one of that kind.
`hand` is the finished hand they have reacted to already; while another finished hand lies there (`hand.done`) there is no wait. Too early: `slow_down`.
**`picture`** `{"id": 14, "type": "picture", "face": "fox"}`: one of the drawn faces beside your name, or `null` for no picture. `face` is `fox`, `frog`, `owl`, `cat`, `bear`, `donkey`, `fish`, `shark`, `whale`, `penguin`, `robot` or `ghost`. Errors: `illegal`
(`table.throws` is off; `null` always works), `slow_down`. A photo goes by HTTP, see there.

**`sweat`** `{"id": 15, "type": "sweat", "person": "c96fe4c7b93eb33c", "hand": "<hand.hand>"}`: show your own cards to one person who has folded in this hand, while you are still in. It lasts until the hand
ends and cannot be taken back; the same again is `ok` and changes nothing. Then everybody's state has `{"from": you, "to": them}` in `sweats`, and theirs alone has `cards` in it. Errors: `stale` (no hand, or another
one), `no_person`, `illegal` (they are still in or were not dealt in, you have folded, everybody sees your cards already, or `table.sweat` is off), `slow_down`.
**`top_up`** `{"id": 46, "type": "top_up", "to": 1000}` or `{"match": true}`, or neither for off: before each hand back to that stack, or to the largest one, if yours is smaller. All of it or nothing, only what you may buy without asking, never while you sit out, are away or have a request open. Nobody is asked and nobody else learns that it is on; the log says "Leo topped up 400". `you.top_up`: `null` or `{"to", "match"}`. Errors: `invalid` (both), `illegal` (matching is off).
**`see_ask`** `{"id": 16, "type": "see_ask", "turn_id": "<turn_id>", "card": 1, "amount": 40}`: when two are left, whoever has the turn offers the other `amount` for showing one card, by its place: the index in their `cards` as you get them, of one that is `down`. Without `card`, or `null`: all of them.
Only while `legal.see` is there. Errors: `stale`, `not_your_turn`, `illegal` (not now, or no card lies face down at that place), `own_limit` (more than `legal.see.most`).
**`see_answer`** `{"id": 17, "type": "see_answer", "turn_id": "<turn_id>", "ok": true}`: which card is meant is in `see.yours`. Nobody else is told of a no. Errors: `stale` (over, or answered), `forbidden` (not asked).
**`sell`** `{"id": 18, "type": "sell", "hand": "<hand.hand>", "card": 1, "amount": 5}`: offer to show the whole table a card of your own. `card`: its index in your own `cards`, one of `you.sell.cards`. Without it, or `null`: a random one, drawn when somebody pays. Errors: `stale` (another hand, or somebody offers you money for your cards), `illegal` (not now, everybody sees that card, or a game for teams), `cards_move` (a pass, a split, a discard or an auction is on), `too_soon` (before `you.sell.at`).
**`sell_off`** `{"id": 19, "type": "sell_off"}`: takes it back.
**`sell_pay`** `{"id": 20, "type": "sell_pay", "hand": "<hand.hand>", "person": "<id>", "n": 1}`: pay for an offer in `sells`, by its number. Errors: `stale` (gone, or somebody was first), `forbidden` (your own, or you were not dealt in), `own_limit`.
**`show_now`** `{"id": 21, "type": "show_now", "hand": "<hand.hand>", "card": 1, "changes": 2}`: show the whole table a card of your own, for nothing, at once and for good. `card` as in `sell`; without it, or `null`, a random one. `changes`: `you.sell.changes` as you read it. It comes in `shown`. Nothing of the hand, the turn or the clock changes, and there is no wait; an open offer of yours for that card ends. Errors: `stale` (another hand, your cards have changed since, or somebody offers you money for them), `illegal` and `cards_move` as in `sell`.
**`red_black_keep`** `{"id": 19, "type": "red_black_keep", "colour": "red"}`, `"black"`, or `null` to stop: your pick in every hand you are dealt into from the next one on, at the deal. A changed price stops it. Nobody else is told. Errors: `illegal` (red or black is off).

**`red_black`** `{"id": 18, "type": "red_black", "hand": "<hand.hand>", "colour": "red"}`, or `"black"`: only while `you.red_black.pick` is there and `null`, once a hand. Everybody is told at once, see `red_black_picks`. Errors: `stale` (another hand), `illegal` (the flop lies, folded, picked already, everybody all in, past your own limit, off, or not in this game).
**`move`**: see Taking a seat back.
**`move_answer`** `{"id": 14, "type": "move_answer", "request": "a1b2c3d4e5f60718", "mine": false}`: answers `you.move_request`,
"Is this you on a new device?". `false` cancels the host's approval. `true`, or no answer by `until`, lets it stand.

### Games beside the table
Each has a page of its own, `/t/{code}/{name}`, the same for every code, on the same socket and state. `you.held` is what you have bound in all of them, for you alone: it counts as bought in for `you.limit` and `you.credit`, and is free again or on your ledger line when the game says so. For the server see `poker/beside.py`.

### Craps
Beside the poker game, on a page of its own (`/t/{code}/craps`, the same socket and state). Rules and money: Craps in SPEC.md. Nothing here waits for a hand.
- **`craps_open`** `{"id": 60, "type": "craps_open", "max_bet": 20}`: be the bank. `you.craps.offer` says what is possible: `{"most", "quick": [10, 20], "usual": 20, "times": 120}`, or `null`. `times` times the max bet is put up. Errors: `craps_open` (there is a bank), `own_limit`, `illegal` (switched off).
- **`craps_bets`** `{"id": 61, "type": "craps_bets", "game": "5b0c9f7e21d4a836", "roll": 3, "bets": [{"bet": "place", "number": 6, "amount": 12}, {"bet": "pass", "amount": 0}]}`: several bets at once, all of them or none. `amount` is all of that bet from now on, 0 takes it down. A bet that is not named stays as it is. No bet twice in one message, at most 40.
  `game` and `roll` from `state.craps`: what comes after the dice is `stale`.

  | `bet` | `number` | when | at most | when it wins | pays |
  |---|---|---|---|---|---|
  | `pass` | | on the come-out; then it stays until it is decided | max bet | comes back | 1 to 1 |
  | `odds` | none: behind the pass line | with a line bet and a point | 3 times the line bet | comes back | 2, 12: 6 to 1. 3, 11: 3 to 1. 4, 10: 2 to 1. 5, 9: 3 to 2. 6, 8: 6 to 5 |
  | `odds` | 2 to 12: behind your come bet on that number | any time | 3 times that come bet | comes back | the same |
  | `come` | | only with a point. The next roll decides it (7 wins) or moves it to its number, where it stays until decided | max bet | comes back | 1 to 1 |
  | `place` | 2 to 12 | any time | max bet | stays up | 2, 12: 11 to 2. 3, 11: 11 to 4. 4, 10: 9 to 5. 5, 9: 7 to 5. 6, 8: 7 to 6 |
  | `field` | | any time, for one roll | max bet | comes back | 3, 4, 9, 10, 11: 1 to 1. 2, 12: 2 to 1 |
  | `hard` | 4, 6, 8, 10 | any time | max bet | stays up | 4, 10: 7 to 1. 6, 8: 9 to 1 |
  | `seven` | | any time, for one roll | max bet | comes back | 4 to 1 |
  | `small`, `tall`, `all` | | only while `made` is empty; then it stays until it is decided | `max_bonus` | comes back | 34 to 1, 34 to 1, 175 to 1 |

  Errors: `illegal` (too much, or not possible now), `invalid` (a number is missing or too many, or a bet twice), `own_limit`, `craps_full` (the bank cannot cover all of it), `forbidden` (you are the bank).
- **`craps_bet`** `{"id": 61, "type": "craps_bet", "game": "5b0c9f7e21d4a836", "roll": 3, "bet": "place", "number": 6, "amount": 12}`: one bet, for pages from before `craps_bets`.
- **`craps_on`** `{"id": 64, "type": "craps_on", "on": true}`: on a come-out roll `place` and `hard` bets and the odds behind come bets are off: they neither win nor lose (odds whose come bet is decided then come back). This switches yours on. It stays so at this craps table until changed; off at first, also without a bet. Every other bet always counts. Errors: `stale` (no craps table), `forbidden` (the bank).
- **`craps_roll`** `{"id": 62, "type": "craps_roll", "game": "5b0c9f7e21d4a836", "roll": 3}`: only `craps.shooter`, not before `craps.from`. Errors: `stale`, `not_your_turn`, `illegal` (too early).
- **`craps_close`** `{"id": 63, "type": "craps_close", "game": "5b0c9f7e21d4a836", "at_once": false}`: only the bank. After the next seven-out, or at once with every open bet given back. Without bets always at once.

`state.craps`, the same for everybody, `null` when there was none or it is switched off: `{"game", "bank": person, "bank_name", "max_bet", "max_bonus", "fund": what the bank has left of "put", "put", "point": null or a number, "made": [4, 6], "roll": which roll comes next, "shooter": person or null, "from", "deadline", "closing", "last", "rolls", "over", "people"}`.
- **Bets** have one shape everywhere, with only what is there: `{"pass": 10, "odds": 30, "come": 10, "comes": {"6": {"bet": 10, "odds": 30}}, "place": {"6": 12}, "field": 5, "hard": {"4": 5}, "seven": 5, "small": 1, "tall": 1, "all": 1}`.
- `people`, who has a bet: `[{"person", "name", "bets": the bets, and in them "on": true or false}]`. `pass`, `odds` and `place` (a list) stand beside `bets` for pages from before; do not use them.
- `made`: the numbers rolled since the last 7, for `small` (2 to 6), `tall` (8 to 12) and `all`. Empty again when no bet is left.
- `shooter` keeps the dice until a seven-out, also without a bet for a moment, unless they go or let the clock roll. `deadline`: then the dice roll by themselves, never within 5 s after anybody changed a bet. Both are `null` while nothing lies there that the next roll could decide: no bets, or on a come-out only bets that are off. Then nobody can roll.
- `last`, the last roll, or `null`: `{"roll", "dice": [3, 4], "was": the point before, "point": and after, "out": a seven-out, "shooter": name, "bank": net, "back": the bank ran low and place and hard bets went back, "people": [{"person", "name", "net", "won", "lost", "back"}]}`. `won`, `lost` and `back` have the shape of the bets: `won` is what the bank paid, without the bet itself; `lost` what it took; `back` odds that were off and came back.
- `rolls`: the last 12 rolls, oldest first, the last one too: `[{"roll", "dice", "was", "point", "out"}]`.
- `over`, once it is closed: `{"why": "bank", "left", "off", "done", "closed", "broke" or "fault", "net": the bank's, "back": how much was open}`.

`you.craps`: `{"left": how much more your own limit lets you bet, `null` without one, "most", "offer", "on": your switch}`, for you alone, as it goes by your own limit. `most` has the highest each bet may be now if the others stay as they are, `null` where there can be none or it can no longer be changed:
`{"pass", "odds", "come", "comes": {"6": the most odds behind it}, "place": {"6": 20}, "field", "hard": {"4": 20}, "seven", "small", "tall", "all"}`; `most` is `null` for the bank and without a craps table.

### Time
- The bank starts only when `act_seconds` are over, by itself, and only the seconds really used come off. A bank never grows above `bank_seconds`.
- Every hand dealt to a player adds `bank_seconds / bank_hands` when it is over, unless they are disconnected or sitting out then. Flips and cancelled hands add nothing.
- New settings count from the next hand. A lower `bank_seconds` cuts what is above it, a higher one fills nothing at once.
- A new player starts full. Whoever comes back to their ledger line (same browser) has what they left with. A pause between hands and a restart change no bank.
- Run it twice, the roll, flips and dealer's choice have times of their own.

### Host
Draw host controls from `you.can`, which lists the types this person may send right now. The server checks again.

**`approve`** (host, co-host) `{"id": 20, "type": "approve", "request": "a1b2c3d4e5f60718", "stack": 800, "seat": 3}`
- `stack` and `seat` are optional: the stack they asked for, the lowest free seat. `name` may be given to rename them.
- `line` (host only): the `person` of a ledger line that left. They sit down, then that line is joined with theirs, as `merge` does. Errors `forbidden`, `no_line`.
- Someone approved during a hand is dealt in on the next one.
- To give a seat back: `{"id": 21, "type": "approve", "request": "a1b2c3d4e5f60718", "replaces": "c96fe4c7b93eb33c"}`. The seat, stack and
  name stay as they were, so those fields are ignored. It happens between hands. If the old device is connected it has 30 seconds to
  object; until all that is over the request stays in the list with `replaces` set. If the owner objects, `refused` becomes true.
- Errors: `no_request`, `name_taken` (same as, or looks like, a seated name), `seat_taken`, `table_full`, `no_person`, and
  `forbidden` when a co-host uses `replaces`: only the host can hand over a seat.

- A request with `"watch": true` is for watching: `stack`, `seat` and `limit` are ignored, `replaces` is `invalid`. Errors `name_taken`, `watch_full`, `closed`.

**`decline`** (host, co-host) `{"id": 22, "type": "decline", "request": "a1b2c3d4e5f60718"}`. The browser may ask again after 5 minutes, from the second no on after 30. With `"same": true` the request goes and nobody is shut out: for one person who asks from two devices. Only while another open request has the same name (`twice`), else `illegal`.
**`wait_first`** (host, co-host) `{"id": 58, "type": "wait_first", "request": "a1b2c3d4e5f60718"}`: to the front of the wait list. `request` is the `id` of one of `waitlist`.
**`wait_off`** (host, co-host) `{"id": 59, "type": "wait_off", "request": "a1b2c3d4e5f60718"}`: off the list. They may ask again after 5 minutes. While no seat is free for somebody new, `approve` puts them on that list instead of answering `table_full`; `line_full` when 10 are on it.

**`rebuy_answer`** (host, co-host) `{"id": 32, "type": "rebuy_answer", "person": "c96fe4c7b93eb33c", "ok": true, "amount": 500}`
- `amount` is optional: what they asked for. The host may give more or less, a co-host the same or less. It is ignored with `"ok": false`, which drops the request without a word to the table.
- An approval is final for host and co-host; only the player can still cancel it. To correct one, use `set_stack` afterwards.
- Errors: `no_rebuy` (nothing open: cancelled, or already answered, so a double click pays once), `no_person`, `too_many_chips`, `own_limit` (more than they let themselves), and
  `forbidden` when a co-host gives more than was asked, or answers their own: only the host can. `you.can` cannot show that, so hide the buttons on their own request.

**`bankroll_answer`** (host, co-host) `{"id": 42, "type": "bankroll_answer", "person": "c96fe4c7b93eb33c", "ok": true, "limit": 5000}`: `limit` is the number that was asked for. If it has changed since, or is
gone, the answer is `no_request`. `forbidden` for one's own. A yes is a credit line for that person, a no leaves their limit as it is.
**`credit`** (host) `{"id": 45, "type": "credit", "person": "c96fe4c7b93eb33c", "limit": 5000}`: up to this in all that person buys without asking, `null` for only what `table.credit` gives. The higher of the two counts.
What they asked for and what fits now is approved. Error `invalid` for the host themselves, who asks nobody.

**`side_answer`** (anybody seated) `{"id": 46, "type": "side_answer", "terms": "squid:50:8", "ok": true}`: in a side game or not, by the `terms` that the page showed. At any time, also to take an earlier answer back: a no to a game that is played ends it after the round, or after the hand.
Error `side_stale`: the host has changed it since.

**`side_ask`** (host) `{"id": 47, "type": "side_ask", "terms": "squid:50:8"}`: asks those again who are not in.

**`flip_start`** (anybody) `{"id": 36, "type": "flip_start", "amount": 100}`: a hand in which all who say yes put in `amount`, or all they have if that is less, and there is no
betting. Any time, also while paused or before the first hand. From the host or co-host it is an offer, and two who say yes are enough. From anybody else it is a proposal:
- More than half of `flip.eligible` must say yes (`flip.needs`), or there is none. Sending it is the proposer's own yes, so they are in `flip.in` from the start. The same `flip_join` answers both.
- It closes at once when no majority is possible any more, or when the proposer leaves the table. Otherwise like the host's. The log says "No flip: 2 of 5 said yes, 3 needed".
- The host or co-host can let it go on without the majority: with their own yes, or with **`flip_ok`** (host, co-host) `{"id": 38, "type": "flip_ok"}`, also while it still waits for the hand to end. `flip.needs` is `null` from then on and `flip_by.ok` is `true`; two who say yes are enough, and nobody is in it without their own yes. With `"out": true` it is their own no as well, in one step, so they are at no moment counted as in; that no also counts when somebody else has just approved it. `no_flip` when there is no proposal to approve.
- After any flip that was dealt, and after a proposal that came to nothing (also one taken back), nobody but the host and co-host can propose one until the table has played an orbit: as many hands as people were dealt in, at least 3. A round with a bank counts, a flip does not. It holds for the whole table: `you.flip_wait`. But who was in the flip that was just played may ask for the same once more: `you.flip_again`.

**For somebody's whole stack**: `{"type": "flip_start", "of": "c96fe4c7b93eb33c", "amount": 1240}`. The server keeps who, not the number: `amount` is only what the page showed for them.
- The amount is what they have when `state.flip` appears, so after the hand or round that is running, with rebuys. From then on it is fixed. The log says "The flip for Leo's stack is for 1310 each".
- The proposer's own yes counts at once only if no hand is running and `amount` is what that person has. Otherwise they are asked like everybody else.
- That person is asked too, and need not be in it: on a no, or when they sit out, leave or lose the connection once the amount is out, it goes on among the others. If they have left or have no chips before that, there is none: "No flip: Leo has no chips".
- Errors besides those below: `flip_nobody` (they have no chips, are not connected or not there).

**In a game of your choice**: `"game"` in `flip_start`, one of `table.games` or `"random"`, else `illegal`. Without it: see `state.flip.game` below.
- `flip_by.game` has it while the flip waits or is open, `flip.game` in the question. `"random"` is drawn by the server when the flip is dealt, from the table's games with cards for everybody in it. The log says which.
- If the host takes the game off the list before that, there is none: "No flip: Drawmaha is no longer on the list".
- **On two boards**: `"double": true` in `flip_start`, for a game that can have them, or `"random"` when one of `table.games` can: it is then drawn from those. Else `illegal`. The host setting `double` does not matter. Without `game` it is PLO in place of a game that cannot. `flip_by.double` is `true` while it waits or is open and missing otherwise, then `hand.double` as in any hand with two boards. The log says ", double board".
  If none of the games on the list can have two boards any more there is none: "No flip: no game on the list can have two boards".
- It is for this flip only. The next hand, the choice, and the game of the next flip are as if it had not been.

For all of them:
- `eligible` is everybody connected who has chips. Who has less than the amount is in for all they have, with side pots, and what nobody can match stays with its owner. `flip.share` is the most it takes from you: no more than you have, nor than one other person can match.
- A yes is to the `share` of that moment. If it is more now, because chips came in, `yours` is `null` again and you are not in `in`.
- During a hand it waits: `state.flip_next` has the amount, and `state.flip` appears when the hand is over.
- `state.flip` stays up to 15 seconds from when the page has shown the end of the hand, or until everyone in `eligible` has answered, but at least until the time to look at the last hand is over. Nobody is
  in without their own yes. Whoever leaves, loses the connection for 5 seconds or the chips before it closes is out.
- With 2 or more in, the flip is dealt: `state.hand` with `"kind": "flip"`, one `ante` each in the log, of `amount` or all they have, everybody's cards shown before the
  flop, all five board cards, `done` at once. Best hand wins, ties and split pots as always. With fewer the table log says "The flip is off" and play goes on.
- The button, the blinds and the count of hands per game do not move. `hand.button` may name another seat for a flip, if the button's player is not in it.
- `state.flip.game`, later `hand.game`: the game that was picked, else that of the hand before, not counting flips; with dealer's choice the last one chosen; before the first hand the table's game. `"plo"` in place of a game with a split, an auction, a draw, a pass or teams, also when PLO is not in `table.games`. Rotation and choice go
  on as if there had been no flip. A flip has no draw: in the Drawmaha games the five cards dealt count for every part. In Crazy Pineapple everybody gets two cards, in Simultaneous Omaha Hold'em the first two of six are for Hold'em.
- `flip_join` may carry `"amount"`, what the page said it takes. A yes to less than it takes by now is `stale`.
- Errors: `flip_open` (one is waiting or open), `flip_too_big` (fewer than two connected players have chips, or none of them has that many), and for a proposal `flip_short` (you have no chips) and `flip_wait`.

**`flip_cancel`** (whoever started it, host, co-host) `{"id": 37, "type": "flip_cancel"}`: until it is dealt. Errors `no_flip`, `forbidden` (somebody else's: `you.can` cannot show that, compare `flip_by.person`). The
proposer's own `flip_join` with `"yes": false` does the same.
**`start`** `{"id": 23, "type": "start"}`: deals the first hand, or resumes. Later hands follow by themselves. Error `need_players`.
**`pause`** `{"id": 24, "type": "pause"}`: the current hand is played out, then no new one is dealt.
**`put_out`** `{"id": 40, "type": "put_out", "person": "c96fe4c7b93eb33c"}`, **`put_in`** `{"id": 41, "type": "put_in", "person": "c96fe4c7b93eb33c"}` (host, or the
stand-in while the host is away): the same as that person's own `sit_out` and `sit_in`. The running hand goes on and they still act in it, also when it is their turn. The table log says who did it, and so does
their `you.put_out`. They come back with `sit_in`; a lost connection that returns does not do it. `put_in` also works for somebody who ran out of time. Errors: `invalid` (yourself, a bot),
`own_choice` (they sat out themselves, so only they can come back).
**`buy_in`** (host) `{"id": 46, "type": "buy_in", "line": "8316f8df63c0b658", "free": true}`: who left with chips, or was removed, comes back with exactly those. `true` lets them buy in like somebody new, for once; `false` takes that
back. Either `line`, from `state.comes_back`, or `request`, of somebody who asks right now. The ledger line goes on in any case. Errors: `no_line`, `no_request`.
**`merge`** `{"id": 42, "type": "merge", "line": "8316f8df63c0b658", "into": "c96fe4c7b93eb33c"}`: the host says that `line`, of somebody who left, is the same person as `into`, who is seated or left too. See Ledger.
**`unmerge`** `{"id": 43, "type": "unmerge", "line": "8316f8df63c0b658"}`: takes a line from `state.merged` out again. The table log tells of both. Errors: `no_line` (no such line, "Earlier players", or
their hand is still running), `invalid` (a line with itself).
**`unpicture`** `{"id": 25, "type": "unpicture", "person": "c96fe4c7b93eb33c"}`: takes somebody's picture away. They can choose another.
**`kick`** `{"id": 25, "type": "kick", "person": "c96fe4c7b93eb33c"}`: signed out at once, folded when their turn comes. Also for somebody in `watchers`.
**`set_stack`** `{"id": 26, "type": "set_stack", "person": "c96fe4c7b93eb33c", "stack": 1500}`: 0 allowed. Waits for the hand to end if they are in it.
In the ledger it changes `bought_in`, not `net`. If a rebuy is waiting too, the stack is set first and the rebuy added. It takes the place of what `add_stack` still has waiting.
**`add_stack`** (host) `{"id": 47, "type": "add_stack", "person": "c96fe4c7b93eb33c", "amount": 1000}`: so many chips more. In a hand they come when it is over, on top of whatever the stack is then, so `bought_in` grows by exactly `amount`; a second one adds to
the first, and `state.chips_next` has the sum. `"amount": null` takes back what waits, a `set_stack` too. It is a buy-in that the host makes for them: `own_limit` when it goes past the player's own limit (not even the host may), `too_many_chips` as for a rebuy. A debt or a win in that hand
that leaves less room before one of the two counts first, and only the rest is added. Like a rebuy, nobody else is told before it is there. Order when a hand is over: `set_stack`, `add_stack`, rebuy.
**`like`** `{"id": 61, "type": "like", "games": ["plo", "tictac"], "names": {}}`: all the games this player has starred, 60 at most, in place of what was said before. By any player at any time; the page sends what its browser keeps when
it comes to a table, and after every change. A game of a family counts as its first (`plo5` as `plo`). A mix goes by its key (docs/MIX.md), with a name of at most 24 characters in `names`; the first name stays, and the host reads it. Nobody learns who likes what:
the host gets numbers in `state.likes`, and nothing is written to a log.

**`docket`** (host) `{"id": 62, "type": "docket", "games": ["sohe", "sobacc"], "on": true}`: puts these on tonight's list, or takes them off, on top of what already waits for the next hand (`state.docket`). A mix takes `names` with it, `{key: name}`; without, the name it was starred by. Otherwise as `settings` with `games`. `last_game` when none would be left.

**`settings`** `{"id": 27, "type": "settings", "stakes": {"small_blind": 10, "big_blind": 20}}`: any of `title`, `stakes`, `games`,
`rotate_every`, `run_twice` and `roll` (both `"ask"` or `"off"`; for `roll` `"ask"` means on, see The roll), `peel` (`"big"`, `"any"` or `"off"`, see The river peel), `choice` (`"off"`, `"random"`, `"hand"` or `"orbit"`), `draw` (`"game"`, `"all"`, `"bombs"` or `"double_bombs"`; used with `choice` `"random"`, see Random games), `even` (`true`: random games come all equally often, `false`: mostly what the table likes; also `table.even`), `act_seconds`, `pick_seconds`, `bank_seconds`,
`bank_hands`, `bomb` (0 for none, or up to 200 big blinds, also a fraction: 7.5 at 5/10 is 75 chips; not used with `choice` `"off"`; with `"random"` `draw` says when), `double` (`true` or `false`), `bomb_dice` (`"off"`, `"pay"`, `"cards"` or `"both"`, see Dice bombs; counts only while `bomb` is not 0), `straddle`, `house` and `side_bets` (`true` or `false`), `house_wait` (0, 2, 3 or 5), `bounty_card`, `hot_streak`, `red_black`, `red_black_amount`, `side`, `side_amount` and `squids` (see Side games), `rake` and `rake_cap` (see Rake), `throws` (`true` or `false`: may people send emotes, have pictures and throw things), `build` (`"off"`, `"host"` or `"all"`: who may put a game together where they pick theirs), `flips` (`true` or `false`: may there be flips; when off, nobody has a `flip_` command in `you.can`, `flip_start` answers `illegal`, and one that waits is called off), `craps` (`true` or `false`: may a player open a craps table; when off, nobody has a `craps_` command and an open one ends, all bets back), `buy_min` and `buy_max` (0 for none: the least to sit down with or have after buying when broke, the most a stack may be bought up to; `invalid` when the least is above the most), `match` (`true` or `false`: may anybody buy up to the largest stack, also past `buy_max`), `pay_to_see` (`true` or `false`: may one of the last two offer the other money to show cards), `credit` (0, or up to how much in all anybody may buy in again without asking), `sweat` (`true` or `false`: may players show their cards to somebody who has folded), `watch` (`true` or `false`: may people watch; `false` sends away who does). Here `"act_seconds": null` means no limit; to leave it as it is, do not send it.
Error `no_double`: see Random games. Error `too_many_players`: more people are seated than one of the `games` has cards for (`plo5` 8, `plo6` 7), so it cannot happen with six seats. Applied when the hand ends. `stakes` is replaced whole; keys left out go back to the defaults.
**`transfer`** `{"id": 28, "type": "transfer", "person": "c96fe4c7b93eb33c"}`: they become host at once. Also for the `id` of one of `watchers`. Only `take_host` changes it besides: see The host without a seat.
**`cohost`** `{"id": 29, "type": "cohost", "person": "c96fe4c7b93eb33c"}`, or `null` for nobody. A co-host may `approve`, `decline` and `rebuy_answer` only.
**`lock`** `{"id": 30, "type": "lock", "locked": true}`: no new requests. Those already waiting stay. Taking a seat back by
link or PIN still works.
**`last_round`** (host) `{"id": 60, "type": "last_round", "on": true}`: the button comes to everybody who plays once more, then the table pauses, see `state.last_round`. The hand that runs does not count. `false` takes it back. `start` after it
is over goes on as usual. Error `invalid` before the first hand and at a practice table.
**`leaving`** `{"id": 61, "type": "leaving", "minutes": 30}`: 15, 30 or 60 from now, or `"hands"`, 1 to 99, in place of it; exactly one of the two. The later one holds. `null` in either takes it back. Only a mark for the others, see `people[].leaving` and `people[].leaving_hands`. The server does nothing when it is over; the person's own page asks them.
**`set_pin`** `{"id": 47, "type": "set_pin", "pin": "864209", "old": "135790"}`: sets or changes your own PIN. `old` is needed when `you.has_pin`, else `invalid`. A wrong one is `wrong_pin` and counts as one of the 5 tries; `pin_locked` once they
are used up, also with the right one. `forbidden` at a practice table. 5, then 1 every 30 seconds. It takes a tenth of a second or more. The table is not told.
**`unlock_pin`** `{"id": 31, "type": "unlock_pin", "person": "c96fe4c7b93eb33c"}`: clears a locked PIN, see `pin_locked`.

**`finish`** (host) `{"id": 61, "type": "finish", "on": true}`: ends the game, after the hand that runs and once its end has been seen. Open requests, rebuys and a waiting flip are dropped, chips set aside for a side game go back. Then every other command gives `done`, but `paid`, `unpaid`, `chat`, `move`, `move_answer`, `set_pin` and `unlock_pin`.
`false` takes it back, also when it is over: the table is then paused. Payments stay. `invalid` at practice tables, and as long as `close` is possible.

**`close`** (host) `{"id": 63, "type": "close"}`: a table where nothing was played, no hand and no open-face match, is gone at once and for everybody. No reply: every socket closes with 4001, and `GET /api/t/{code}` is 404. In `you.can` only while it is possible, `forbidden` from the first hand on.

**`paid`** `{"id": 62, "type": "paid", "payer": "c96fe4c7b93eb33c", "to": "9c40d0b4f9c16bb9", "amount": 120, "seen": 0}`: writes down a payment that was made. `payer` and `to` are the `person` of two ledger lines (`"rake"` is one, once there is some). At any time, also when the game is over. Only the payer, the receiver, the host or the co-host (`forbidden`).
`amount` up to 1,000,000,000. `seen`: how many payments from this payer to this receiver the page shows; if there are others by now, `payments_changed`, so that two people do not write down the same one. `payments_full`: there are 60. `invalid` at a practice table.
**`unpaid`** `{"id": 63, "type": "unpaid", "payment": "5b0c..."}`: takes one back, by the same people. `payments_changed`: it is gone already.
No line of the ledger changes. Who still pays whom is worked out by the page (`settle` in static/panel.js).

If the host has been away 5 minutes and there is no co-host, the longest-seated connected player finds `start` and `pause` in
`you.can`. They can pause and resume, not start a table that never started.

### A seat again
`POST /api/t/{code}/seat` `{"sides": ["squid:20:0"]}` (`sides` optional, as with `request`), while `GET /api/t/{code}` has `seat`: who got up by themselves within 12 hours, in the same browser. `"free"`: they have the seat at once; the answer is that of `GET`, now `member`. `"line"`: no seat is free, or only one that is kept for somebody; the same call puts them on the wait list, and the answer is `watching`, or `pending` with `wait` if they cannot watch.
Who watches sends **`take_seat`** `{"id": 46, "type": "take_seat", "sides": []}` while it is in `you.can`. Errors `forbidden` (it is not so, or not any more: ask with `request`), `name_taken` (somebody has their name), `line_full`.

### The host without a seat
After `watch` or `leave` the host is still the host, with a new id in `table.host` that is one of `watchers`, not of `people`. Their state is that of somebody who watches, with the host's commands in `you.can` besides, and with `ledger`, `rebuys`, `bankrolls`,
`requests`, `phones`, `next_settings` and the other keys for the host; no `legal`, no `bid`, no cards of their own. The table stays while they watch, also when nobody has a seat. Their `ask_seat` seats them at once. After `leave` the socket stays open, so close it: by the server's word they are gone, `status` for that
browser is `watching`, and connecting again brings them back. Name and PIN work too (`/pin`). While they are gone, the co-host or the longest-seated connected player finds `approve`, `decline`, `rebuy_answer` and `bankroll_answer` in `you.can` and is sent
`requests` and the open `rebuys` and `bankrolls`; nothing else of the host's but `start` while the game is `paused` and the host has not called the last round. A host who watches may `set_pin`, and has `you.has_pin`. `host` in the answer to a stranger is then their name.

**`take_host`** `{"id": 48, "type": "take_host"}`: only in `you.can` of one person, once the host has not been here for 24 hours in a row: the co-host if they are connected, else the longest-seated connected player. They are host at once. The table log and the game log tell it.

### Watching
Who watches uses the same socket and gets the same `state`, with `you` = `{"id", "name", "watching": true, "can": ["chat", "ask_seat", "move", "leave", "wait"], "asked": false, "wait": null, "back": null}` (`back` as in the answer to a stranger: what they left their seat with and will sit down with) with `ledger` (without `side`; `"mine": true` on a line of their own from before, which is the only place where that key stands) and `payments`, and without what is for players: no `rebuys`, `bankrolls`, `requests`,
`pin_locked` or `legal`, and no `yours` anywhere. All cards that are not open to the whole table are `{"down": true}`. They may send only what `can` lists: `chat`, `move` and `leave` as above, and
**`wait`** `{"id": 57, "type": "wait", "do": "sit"}`, `"pass"` or `"off"`: on the wait list, see `you.wait`. `sit` and `pass` only while a seat is kept for them, else `seat_gone`.
**`ask_seat`** `{"id": 45, "type": "ask_seat", "stack": 1000, "limit": 5000, "note": "one more hour"}`: the usual request for a seat, in the table's own unit, all three optional, `ask` as with `bankroll`, and `sides`, the terms of `state.sides.asked` that the page has told them of. `you.asked` is `true` until it is answered. After a yes the next `state` on the
same socket has `you.seat`. After a no they go on watching.
In the same way a player who sent `watch` gets the next `state` as a watcher, with a new `you.id`. So compare `you.id` with the last state and draw everything new when it changes.

## `state`
The only thing the server pushes, apart from `throw`, `emote` and `wait` (see there). Always complete, never a delta: draw everything from the newest one. `version` always rises; drop
any state whose version is not above the last, unless `boot` changed: then take it whatever its version. You get one on connecting, and then only when something **you** can see changed or another of your tabs connected.
If your connection is slow, states in between are skipped. For animation and sound compare `hand.log` with the previous one.

```json
{"type": "state", "version": 1798334230595, "now": 1798334230595, "boot": "5f0c2a9be1d47730", "release": "91c4e07ab2d5", "updating": false, "turn_id": "8066b58c309b3501:0",
 "table": {"title": "Friday", "status": "playing", "locked": false, "host": "9c40d0b4f9c16bb9", "cohost": null,
           "stakes": {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10},
           "games": ["nlhe"], "rotate_every": 6, "run_twice": "ask", "roll": "ask", "peel": "big", "choice": "off", "draw": "game", "even": false, "drawn": null,
           "act_seconds": 30, "pick_seconds": 30, "bank_seconds": 60, "bank_hands": 20, "bomb": 0, "bomb_dice": "off", "double": false, "straddle": false,
           "house": false, "ofc": "off", "ofc_point": 5, "ofc_jokers": false, "openface": true, "craps": false, "house_wait": 3, "side_bets": false, "bounty_card": 0, "hot_streak": 0, "red_black": false, "red_black_amount": 10, "side": "off", "side_amount": 0, "squids": 0, "rake": 0, "rake_cap": 0, "throws": true, "sweat": true, "build": "host", "pay_to_see": true, "watch": true, "flips": true, "credit": 0, "names": {}, "buy_min": 0, "buy_max": 0, "match": true, "game": "nlhe", "next_game": "nlhe", "hands_left": 6},
 "you": {"id": "9c40d0b4f9c16bb9", "seat": 0, "sitting_out": false, "has_pin": true, "limit": null, "credit": null, "pick": null, "pick_next": false, "pick_soon": false, "straddle": false, "runs": null, "going": null, "likes": null, "bounty_card": null, "red_black": null, "red_black_every": null, "sell": null, "top_up": null, "bought": null, "flip_wait": null, "take_back": null, "flip_again": null, "put_out": null, "no_chips": null, "held": 0, "craps": {"left": null, "most": null, "offer": {"most": 83333, "quick": [10, 20, 50, 100], "usual": 20, "times": 120}}, "openface": {"open": true, "match": null, "turn": false, "asks": [], "sent": null, "wait": [], "left": null, "usual": {"point": 5, "stop": 100, "jokers": false}, "worst": [103, 206]},
         "can": ["act", "roll_offer", "roll_answer", "run_twice", "peel", "peel_turn", "runs", "choose_game", "house_open", "house_bet", "house_act", "ofc_open", "ofc_set", "craps_open", "craps_bet", "craps_bets", "craps_on", "craps_roll", "craps_close", "openface_ask", "openface_answer", "openface_cancel", "openface_set", "openface_leave", "like", "flip_join", "flip_start", "flip_cancel", "sit_out", "sit_in", "leave", "watch", "show", "rabbit", "chat", "throw", "emote", "picture", "sweat", "move", "move_answer", "set_pin", "rebuy", "rebuy_cancel", "side_answer", "bankroll", "approve", "decline",
                 "rebuy_answer", "bankroll_answer", "start", "pause", "put_out", "put_in", "kick", "set_stack", "add_stack", "merge", "unmerge", "settings", "docket", "side_ask", "transfer", "cohost", "lock", "unlock_pin"],
         "sides": [], "move_request": null},
 "people": [{"id": "9c40d0b4f9c16bb9", "name": "Maya", "seat": 0, "stack": 1000, "picture": null, "sitting_out": false, "away": false, "connected": true, "left": false, "bank": 60},
            {"id": "c96fe4c7b93eb33c", "name": "Leo", "seat": 1, "stack": 995, "picture": null, "sitting_out": false, "away": false, "connected": true, "left": false, "bank": 60},
            {"id": "8316f8df63c0b658", "name": "Priya", "seat": 2, "stack": 990, "picture": null, "sitting_out": false, "away": false, "connected": true, "left": false, "bank": 60}],
 "watchers": [{"id": "5d1f7be0a92c4e36", "name": "Ines", "connected": true}], "waitlist": [], "full": false,
 "ledger": [{"person": "9c40d0b4f9c16bb9", "name": "Maya", "bought_in": 1000, "stack": 1000, "net": 0, "left": false},
            {"person": "c96fe4c7b93eb33c", "name": "Leo", "bought_in": 1000, "stack": 1000, "net": 0, "left": false},
            {"person": "8316f8df63c0b658", "name": "Priya", "bought_in": 1000, "stack": 1000, "net": 0, "left": false}],
 "rebuys": [], "bankrolls": [], "news": null, "rebuy_wait": null, "payments": [], "pays": [], "round": null, "streak": null, "squid": null, "winner": null, "last_round": null, "done": null, "sides": {"asked": [], "on": [], "wait": []}, "sides_said": [],
 "house": null, "house_past": [], "ofc": null, "ofc_past": [], "fantasyland": [], "openface": null, "craps": null,
 "hand": {"hand": "8066b58c309b3501", "game": "nlhe", "name": "No Limit Hold'em", "bomb": null, "button": 0, "turn": 0, "to_act": 0,
          "done": false, "street": "preflop", "pot": 15, "board": [], "pots": [], "wins": [],
          "players": [
            {"seat": 1, "person": "c96fe4c7b93eb33c", "name": "Leo", "stack": 995, "bet": 5, "folded": false, "all_in": false,
             "shown": false, "mucked": false, "drew": [], "cards": [{"down": true}, {"down": true}]},
            {"seat": 2, "person": "8316f8df63c0b658", "name": "Priya", "stack": 990, "bet": 10, "folded": false, "all_in": false,
             "shown": false, "mucked": false, "drew": [], "cards": [{"down": true}, {"down": true}]},
            {"seat": 0, "person": "9c40d0b4f9c16bb9", "name": "Maya", "stack": 1000, "bet": 0, "folded": false, "all_in": false,
             "shown": false, "mucked": false, "drew": [], "cards": [
               {"card": "2h", "deck": 0, "i": 0, "salt": "60211c9f357721aff6b881fb80ad2b49", "visible": false},
               {"card": "9c", "deck": 0, "i": 43, "salt": "531ceac142c508d01f0c87a96ab6190d", "visible": false}]}],
          "seals": [["a1d82a10...", "52 of them, 64 hex characters each"]],
          "log": [{"type": "blind", "seat": 1, "amount": 5}, {"type": "blind", "seat": 2, "amount": 10},
                  {"type": "street", "name": "preflop"}]},
 "legal": {"fold": true, "check": false, "call": 10, "raise": {"kind": "raise", "min": 20, "max": 1000, "pot": 35}, "draw": null, "draw_keep": false, "roll": false},
 "flip": null, "flip_next": null, "flip_by": null, "run_twice": null, "peel": null, "passing": null, "choosing": null,
 "timer": {"seat": 0, "deadline": 1798334260595, "bank_deadline": 1798334320595},
 "sweats": [], "see": null, "sells": [], "red_black": null, "red_black_picks": [], "shown": {}, "rabbit": null, "next_hand_at": null, "chat": [], "history": [],
 "log": [{"at": 1798334230576, "text": "Leo joined with 1000"}],
 "menu": {"counts": {"nlhe": 21, "plo5": 9}, "usual": ["nlhe", "plo"]},
 "requests": [], "pin_locked": [], "merged": [], "phones": [], "credits": [], "comes_back": [], "docket": ["nlhe"], "likes": {"games": {"tictac": 2}, "names": {}}, "next_settings": {}, "chips_next": []}
```

| Field | Notes |
|---|---|
| `turn_id` | names the decision that is open now ("run it twice?" is one too), `null` when there is none. Everyone sees the same one. Compare it, do not take it apart |
| `boot` | random, new each time the server starts |
| `release` | which page the server gives out. If it is not the one your page came with, load the page again once no hand runs |
| `updating` | `true`: the server is about to be updated. The hand that runs is finished, and the next one waits until the update is over |
| `table.status` | `waiting` (never started), `playing`, `paused`. A hand can still be finishing while `paused` |
| `table.game`, `hands_left`, `next_game` | the current game, hands left in it counting this one, and what follows. With dealer's choice `hands_left` and `next_game` are `null` and `rotate_every` is not used. With random games `next_game` is `null`, and `hands_left` is 0 while the game of the next hand is still to be drawn |
| `you.can` | types you may send at all. `act` is always there; whether it is your turn is `legal` |
| `news` | `null`, or what the host changed last of what is on, `{"number", "person", "name", "was", "will", "next"}`: `was` and `will` have only the settings that differ, of `side`, `side_amount`, `squids`, `bounty_card`, `hot_streak`, `red_black`, `red_black_amount`, `rake`, `rake_cap`, `bomb`, `double`, `house`, `straddle`, `flips` and `stakes`. `next`: it starts with the next hand. `round`: `side`, `side_amount` and `squids` start when the round that runs has been paid. `number` grows with each; several changes for the same hand, or within 20 seconds, are one. In memory only |
| `red_black` | `null`, or from the flop to the end of the hand who wins at red or black: `{"colour": "red", "wins": [{"person": <id>, "name": "Leo", "amount": 10}]}`. `null` too when nobody has to pay. After the hand it is in `pays` |
| `red_black_picks` | until the flop who has which colour, in the order they picked, `[{"person": <id>, "name": "Leo", "colour": "red", "amount": 10}]`, folded or not; else `[]`. Who watches gets it too. One made at the deal by `red_black_keep` is there like any other |
| `you.red_black` | `null`, or your own pick: `{"amount": 10, "pick": null, "flop": null}`. `pick`: `null` while you may still pick, else `"red"` or `"black"`. `flop`: the colour, once it lies |
| `you.red_black_every` | `null`, or the colour you have in every hand, `"red"` or `"black"`. `null` again once a pick costs something else |
| `you.bought` | `null`, or how your last chips came: `{"number", "why", "asked", "amount"}`, `why` `"rebuy"`, `"match"` or `"top_up"`. `amount` may be less than `asked`, also 0. In memory only |
| `last_round` | `null`, or `{"at", "hands", "over"}`: called at `at`, so many hands after the one that runs. `over`: it has been played, and `table.status` is `"paused"`; the page opens the ledger once. For everybody, also who watches |
| `done` | `null`, or `{"at", "over", "next"}`: the host has ended the game (`finish`). `over` `false`: the last hand is still played, or its end shown. `true`: since `at` nothing moves any more, `table.status` is `"paused"`, and `you.can` lists what is left. `next`: there is a table after it. |
| `you.no_chips` | `null`, or for a minute after the host or co-host said no to chips you asked for `{"amount": 2000, "by": null}`: the amount, and the name of the co-host, `null` for the host. Nobody else is told. Asking again clears it |
| `you.put_out` | `null`, or the name of the host who sat you out. `null` again when you are back in or say `sit_out` yourself |
| `you.move_request` | `null` or `{"request": "...", "until": 1798334260595}`: ask "Is this you on a new device?" |
| `people` | in seat order. `picture`: null, the name of a drawn face, or the id of a photo to get by HTTP; an id never changes what it shows. `connected` turns false only after 5 seconds without any socket, so a phone that changes network does not flicker. `away`: `sitting_out`, and only because their time ran out. `left`: gone, seat held until the hand ends. `leaving`: only there if they said when they must go, in ms; it stays when that time is over. `leaving_hands`: the same in hands, those after the one that runs. 0: this is the last, -1: they have been played. Never both. `stack`: chips behind, bets already taken off. 0 means broke or all in: offer `rebuy` when no hand is running or they are not in it |
| `watchers` | who is watching, in the order they came. Everybody sees it |
| `waitlist` | who waits for a seat, in their order: `[{"id", "name", "asked"}]`. `asked`: a seat is kept for them right now. Everybody sees it |
| `full` | no seat is free for somebody new: whoever the host lets in now goes on that list |
| `you.wait` | only for who watches: `null`, or `{"place": 2, "until": null}`, their own place on it. `until`: a seat is kept for them until then, and they answer with `wait` |
| `ledger` | everyone who ever sat, see below. The sum of `net` is always 0. `side`, only when there is some: the part of `bought_in` that paid for side games and rounds with a bank. `beside`, only when there is some: `{"openface": -20}`, what of `net` came from which game beside the table; it is in `bought_in`, as chips taken away (won) or brought (lost), and not sent to who watches |
| `payments` | who already paid whom, oldest first: `[{"id", "payer", "to", "amount", "by"}]`. `payer` and `to`: `person` of a ledger line as they are now. `by`: the name of who wrote it down, `null` for ticks of older versions. For everybody who is sent `ledger` |
| `rebuys` | open and approved-but-waiting requests, oldest first: `{"person", "name", "amount", "at", "approved", "limit", "match", "outside"}`. `match`: `null`, or the person they want to match. `outside`: `null`, `"below"` or `"above"` the host's limits (in `requests` too). Host and co-host see all, a player only their own, so for them it is `[]` or one entry |
| `menu` | `counts`: hands of each game that are over, flips not counted, rounds with a bank counted. `usual`: the entries of the menu, most played first, from 20 hands on; the order changes once per orbit at most. For everybody, also who watches |
| `docket` | **host only**: `table.games` as it is from the next hand on |
| `likes` | **host only**: `games`: how many starred each entry of the menu, who left included. `names`: what the starred mixes are called. Your own stars: `you.likes`, `null` when you never sent any |
| `comes_back` | **host only**: `[{"line", "stack", "free"}]`, everybody who left with chips: what they come back with, or `free`: they may buy in like somebody new. See `buy_in` |
| `credits` | **host only**: `[{"person", "limit"}]`, who has a credit line of their own. `you.credit` is what counts for you, the higher of that and `table.credit`; `null` without one, and for the host |
| `bankrolls` | who wants to buy up to `limit` in all without asking, and waits for an answer, oldest first: `{"person", "name", "limit", "at"}`. Host and co-host see all, a player only their own |
| `hand` | `null` before the first hand. After a hand it stays, `done: true`, until the next deal |
| `hand.players` | in dealing order, left of the button first, so match by `seat`. Empty `cards` = folded or mucked. Someone who joined during the hand is in `people` but not here |
| `hand.cards[]` | `{"down": true}`, or a card with its seal. Only your own carry `visible`: true when the others can see it |
| `hand.pot` | includes bets on this street. `pots` lists the main and side pots collected so far. After the end, `pots` is `[]` and `pot` is what was won, and the rake |
| `sweats` | who shows their cards to somebody who has folded, in the hand that runs: `[{"from": <id>, "to": <id>}]`. An entry whose `to` is you also has `cards`: what `from` holds now, open, sorted. They are only here, never in `hand` or `history`, and gone when the hand is over |
| `flip` | `null`, or while people may answer `{"amount": 100, "game": "nlhe", "deadline": 1798334245595, "in": ["9c40d0b4f9c16bb9"], "needs": null, "yours": null, "eligible": ["9c40d0b4f9c16bb9", "c96fe4c7b93eb33c"]}`. Everybody sees who is in. `needs`: how many must say yes to a proposal, it changes when people come or go; `null` for the host's. `yours`: your own answer, `null`, `true` or `false`. For somebody's stack also `share`: the most it takes from you, `null` if you are not in `eligible` |
| `flip_next` | the amount of a flip that waits for this hand to end, or `null`. For somebody's stack what they had when it was started: show their stack of now |
| `flip_by` | `null`, or whose flip is waiting or open: `{"person": <id>, "vote": true}`. `vote`: it is a proposal and needs a majority. `of`: whose whole stack it is for, missing for a plain amount. `game`: the game that was picked, or `"random"`, missing if none was. `double`: `true` if it is on two boards, else missing. `ok`: `true` when the host or co-host has approved a proposal, else missing |
| `you.flip_wait` | hands the table still has to play before you may propose a flip, or `null`. The same for everybody, always `null` for the host and co-host |
| `you.take_back` | `null`, or `{"until": 1798334320595}` (`null` in it: no limit): you have chosen while somebody else still has to, and may take it back until then |
| `you.flip_again` | `null`, or `{"amount": 49, "game": "plo"}`: you were in the flip that was just played and may propose exactly this one now, whatever `flip_wait` says. `game` `null`: send it without a game. `"double": true` with it if that was on two boards, else missing. Until the next hand, at most 3 flips in a row, and not once one was asked for in vain. Always `null` for the host and co-host, who can start any flip |
| `hand.double` | `true` in a hand with two boards all along, else missing |
| `hand.rake` | only in a hand that is over and from which some was taken, also in `history`: chips that nobody won. `hand.pot` is `wins` and `rake` together; `pots` are as before it was taken |
| `hand.bomb` | the ante of a bomb pot, or `null`. In `history` too, but missing in hands from before there were any |
| `hand.by_dice` | only in a dice bomb, also in `history`: see Dice bombs |
| `pays` | side game payments since the last hand ended, `[]` during a hand: `[{"kind": "card", "seat": 2, "person": <id>, "name": "Priya", "each": 50, "missing": 0, "left": false, "moves": [{"from": 0, "to": 2, "amount": 50, "squids": null}]}]`. `person` collects a `card` (the bounty card) and a `streak` (with `won`, how many in a row), and pays for `stand`, `squid` and `see` (money for cards that were shown, with `to`, `to_name` and `cards`: `"one"` or `"all"`). `colour` is red or black: with `colour` and `wins` as in `red_black`, `person` the first of the winners, `each` what a pick cost, and moves from several to several. `squids`: how many the payment is for. `left`: this person left the table before winning; then `seat` and `from` are `null` if somebody else may sit there. A round of squid can have several who pay, each with an entry; they pay at the same time. Everything else in the list is paid at once too, so the page needs two moments at most, and the next deal waits for no more. `missing`: 0, but in rounds of older versions what the payer's own limit did not let them pay. `bankroll`, only when there is one: who paid how much in all and how much of it from their bankroll, `[{"seat", "person", "name", "paid", "amount"}]`. `people[].stack` already has them, `hand.players[].stack` has not |
| `round` | the stand-up or squid round being played, or `null`: `{"kind": "squid", "amount": 10, "total": 9, "remain": 7, "cap": null, "stake": 1, "need": 90, "people": [{"person": <id>, "won": 0, "aside": 0}], "left": [{"person": <id>, "name": "Sam", "aside": 90}]}`. `won`: squids, or hands won in stand-up. `need`: the most it can cost one player. `total` and `remain`: squids in the round, and those nobody has yet, `null` in stand-up. `stake`: squids the next hand is for. `left`: who left before winning, and what they pay at the end. `aside`: 0, but for who came back after that, and in rounds of older versions, which have a `cap` and no `total`: chips in neither `people[].stack` nor `hand`, but in `ledger[].stack` |
| `squid` | what became of the last hand's squid, `null` during a hand or without one: `{"seat": 2, "person": <id>, "stake": 1, "got": 1, "held": 2, "why": null}`. `why`: `tie` (nobody won more than half of the main pot, it stays, one more next time; `seat` and `person` are `null`), `cap` (only in rounds of older versions: they hold the most, it is gone), `outside` (they are not in the round, it stays) |
| `winner` | who won the last hand: more than half of the main pot, over all parts, boards and runs. `{"seat": 2, "most": [2]}`, `seat` is `null` if nobody did. `most`: the seats with the biggest share of the main pot, more than one in a tie, missing in hands from older versions. `null` during a hand, after a flip or a round with a bank, and in hands from older versions. Squid goes by `seat`, stand-up by `most` |
| `sides` | the side games the host has turned on. `asked`: `[{"terms": "squid:50:8", "game": "squid", "amount": 50, "squids": 8, "most": 400}]`, `game` also `stand`, `card` or `streak`, `squids` `null` for Auto and for the others, `most` the most one can lose in a round (with every seat taken if it depends on that) or in a hand with the card, `null` for a streak. `later`: `true` when the round of another stand-up or squid is played to its end first, else missing. `on`: those that are played, `["squid"]`. `wait`: who gets no cards before they have answered |
| `you.sides` | your answers: `[{"terms", "answer": true, false or null, "ask": true, "over": 150}]`. `ask`: show the question. `over`: how far it can take you past your own limit, which nobody else is told |
| `sides_said` | only for the host: `[{"terms", "no": [<id>], "open": [<id>]}]`, who of those who play is not in and who has not answered |
| `you.bounty_card` | `null`, or chips from each player, already your part of the amount: you won with the bounty card and nobody saw it. Show that card before the next deal to get them. Nobody else is told |
| `hand.bounty_card` | the card named for this hand, `"Qs"`: only its code, for it is not dealt and has no seal. Missing when there is none. In `history` too. Whether you hold it is for the page to see in your own cards; nothing in the state says who has it |
| `streak` | `null`, or who has won hands in a row, and how many (`hot_streak` below says when it ends): `{"person": <id>, "won": 2, "next": 50}`. `next`: what each other player pays if they win the next one too, 0 while that is not the third. Only while `hot_streak` is on |
| `hand.kind` | `"flip"` for a flip, missing for every other hand. In `history` too |
| `hand.roll` | only in a hand that ended with a roll, also in `history`: `{"seat": 0, "call": 40, "roll": 71, "picked": "fold"}`. Then `cards` of everybody who was still in are open, also of who folded by the roll or is `mucked`; `folded`, `shown` and `mucked` say what the hand itself did. Hands the showdown did not show are in `shown` too |
| `run_twice` | `null`, or while it is asked `{"seats": [0, 2], "deadline": 1798334240595, "twice": [2], "yours": null}`: the seats asked, when no answer becomes no, the seats that said twice so far, and your own answer, `null`, `true` or `false`. `yours` is there only if you are asked. After a restart the deadline moves, at least 10 seconds from then |
| `hand.auction` | only in `auction`, `auctionplo` and `auctionbacc`, also in `history`: see The auction |
| `hand.dice` | only in `crayfish`, also in `history`: see The dice in Crayfish |
| `bid` | only for who is in the hand, while bids are open: see The auction |
| `hand.boards` | only in a hand run twice, also in `history`: `[run 1, run 2]`, two lists of cards. Shared cards are in both; run 2 starts to grow when run 1 is complete. `hand.board` is run 1 |
| `hand.wins[].run`, `hand.log[].run` | only in a hand run twice: `1` or `2`. Wins come per run, pot, half and winner; each pot is split in half, an odd chip to run 1. All wins come at the end |
| `hand.wins` | `half`: `null`, or the half that was won in a split pot game. `[{"pot": 0, "half": null, "seat": 0, "amount": 30, "hand": "One pair"}]`. `hand` is `null` without a showdown. An uncalled bet comes back without a win |
| `peel` | `null`, or while the river waits for a peel `{"by": null, "deadline": 1798334240595}`: anybody still in may send `peel` until then. Taken: `by` is their id, and `card` is the river, `{"card", "deck", "i", "salt"}` as on the board. It is not in `hand.board` yet, `hand.done` is false and there are no `wins`: show no result before the state in which it is. In a baccarat round that is peeled: `{"by", "deadline", "from", "side": "player" or "banker", "card"}`, from the start with `by` and `card`; `from`: when the page has dealt it |
| `hand.log` | types `ante blind bring_in fold check call bet raise complete street draw draw_open draw_keep reshuffle discard split pass show muck win run_twice auction bid take turned die`. `run_twice` comes before the first street of run 1; the `street`s after it have `run`, and there is one `win` per entry of `hand.wins`, `{"type", "run", "pot", "half", "seat", "amount"}`, instead of one per seat. `bet`, `raise`, `complete` amounts are street totals; others are chips added |
| `legal` | **only present on your turn.** `call`: chips to add, already capped at your stack, `null` if there is nothing to call. `roll`: `roll_offer` is possible. `see`, only if `see_ask` is: `{"person": <id>, "most": null}`, `most`: the largest amount, `null` without a limit of your own. `raise`: `min` and `max` are street totals, `pot` a pot-size total for a preset or `null` |
| `timer` | `null` when nobody is to act. `deadline` ends the `table.act_seconds`, then the time bank runs by itself until `bank_deadline`. Both are the same without a bank. Without a time limit both are `null`, unless the player is disconnected or sitting out: then both are 30 seconds after that began, and `null` again when they are back |
| `passing` | `null`, or while everybody chooses at the same time (a pass of Omaha 49 Pass, the discard, the split) `{"waiting": [{"seat": 0, "deadline": 1798334260595, "bank_deadline": 1798334320595}]}`: who has still to choose, each with their own time, as in `timer` |
| `people[].bank` | whole seconds in the time bank, rounded down. For the player to act it is what they had when the turn began; take off what the timer has used. It changes when they have acted |
| `see` | `null`, or the offer of money for showing cards that is open: `{"by": <id>, "to": <id>, "amount": 40, "card": 1, "until": ms}`. `card`: the place of the card that is meant, `null` for all. The server lays them there by chance, so a place says nothing. For `to` alone also `yours`, the index of it in their own `cards` or `null`, and `no`: they said no. For everybody else it stays as it is until `until`. Meanwhile `timer` is that of `to`, and the clock of `by` stands still |
| `sells` | cards that players offer to show for money: `[{"person": <id>, "n": 1, "amount": 5, "card": 1}]`. `card`: its place, `null` for a random one. In your own offer also `yours`, its index in your own `cards` or `null`; in those of others, if you were dealt in, `pay`: may you, by your limit |
| `you.sell` | only during a hand with `table.pay_to_see`: `null`, or `{"no": null, "at": ms, "cards": [0, 1], "changes": 2}`: whether you may offer or show one (`no` says why not now, as an error), no offer before `at` (`null`: at once), which of your `cards` are left, and what `show_now` must name: another number once your cards have changed |
| `shown` | cards shown by choice after the hand: `{"0": [{"card", "deck", "i", "salt"}]}`, keyed by seat as a string, sorted, not in hand order. While a hand runs: those shown for money or with `show_now`, each `{"card", "place"}`, and the rest once the hand is over |
| `rabbit` | `null`, or `{"by": <person id>, "cards": [{"card", "deck", "i", "salt"}]}`: the missing board cards in the order they would have come, each with its seal to check against `hand.seals`. Never part of `hand.board` or the result, so draw them apart. `null` again once the next hand is dealt |
| `rebuy_wait` | `null`, or `{"people": [ids], "from": ms}`: these lost everything in the last hand, so the next one waits up to 10 seconds from `from` for them to ask for chips, and up to 15 more for the answer. It goes on as soon as all of them have chips or sit out. `next_hand_at` is when it starts at the latest. Those who sit out, are away or were broke before do not hold it up |
| `choosing` | `null`, or while the table waits for a choice `{"seat": 0, "deadline": 1798334250595, "games": ["nlhe", "plo"], "bomb": 50, "double": false, "house": null, "ofc": null, "yours": true}`: who gets the button and picks the game. `bomb`: chips each for a bomb pot, `null` when the host has them off. `double`: may the chooser ask for two boards. `house`: see Being the bank, `null` for everybody else. Everybody gets the same but `yours` and `house` |
| `next_hand_at` | when the next hand is dealt, or `null`, also while somebody is choosing the game. As long as the page needs to show the end, worked out from the public view of the hand, and a rest that goes by the pot: 1.6 seconds for a small one, 2.1 from 15 big blinds, 4.5 from 60 big blinds, or from 20 if it took half of somebody's stack. That is about 3 seconds for a small pot that nobody wanted, 9 for a small showdown, 12 for a big one, 9 to 17 for an all in, 13 to 18 for a flip, 17 to 22 for a roll. Cards shown and a rabbit hunt are seen for 3 seconds at least, and with a bounty card every fold leaves about 5. After a pause, or when a second player sits down, it is 6 seconds |
| `history` | the last 10 hands: `hand` as the public saw it, plus `shown`, `rabbit`, `pays`, `squid` and `winner` (all as above), without `seals` and `log`. A flip has `each`: the most that somebody put in. Oldest first |
| `chat` | last 50: `{"at", "person", "name", "text"}`, and `"watching": true` for a line of somebody who watched |
| `log` | last 60 table events, ready to show: `{"at", "text"}`. At a table with cents a line that names amounts has a `¤` for each, and `amounts`, the numbers to put there in order |
| `merged` | **host only**: ledger lines joined with `merge`, see Ledger |
| `requests` | **host and co-host only**: `{"id", "name", "note", "stack", "limit", "ask", "at", "played_before", "same_name_as", "twice", "wants_back", "back", "near", "replaces", "refused", "watch", "watching"}`. `ask`: they also ask to buy up to `limit` without asking. `watch`: wants to watch, not to play. `watching`: is watching now and wants a seat. `back`: `{"bought_in", "stack", "with", "waits"}` this browser left with, or `null`; the line goes on when they are approved. `with`: the stack they will sit down with, `null` if it can be chosen; `approve` with another `stack` is `comes_back`. `waits`: the hand they left in still runs, and they get what is left after it. `near` (host only, else `[]`): `person` of lines that left under a name like this one, only as a question to the host. `played_before`: this browser was seated here once. `same_name_as`: the seated person whose name this is or looks like. `twice`: another open request has the same name |
| `phones` | **host and co-host only**: ids of who is here on a phone, in seat order, see Screen. Always `[]` at a practice table. `choosing.small` is `true` for whoever picks the game while this list is not empty, and missing otherwise and for everybody else |
| `next_settings` | **host only**: what was set with `settings` during this hand and starts with the next one, with the keys of that command. `side`, `side_amount` and `squids` stay here, also between hands, until the round in `state.round` has been paid; setting them back takes them away. `{}` when nothing waits. So every page of the host's shows it, and can set one thing without sending the others |
| `chips_next` | **host only**: `[{"person", "add", "set"}]`, the chips that `set_stack` (`set`, else `null`) and `add_stack` (`add`, else 0) bring when the hand is over |
| `pin_locked` | **host only**: ids of people whose PIN is locked after 5 wrong tries |

Your own cards stay in `hand` until the next deal after a hand, while you may show them. Then your own mucked or folded cards are erased
and you see the public view, like everyone else (so without `visible`). After a server restart in that time they are gone too.

### Side games
Host settings, also in `POST /api/tables`. Amounts are whole numbers like all others, up to 10,000,000.
- `bounty` was a 7-2 bounty until December 28. It is still taken in `settings` and `POST /api/tables`, from old pages, and ignored. Hands from then may have `pays` of `kind` `"bounty"`.
- `bounty_card`: 0 is off. Before each hand but flips the server names a card, `hand.bounty_card`. Who holds it at the end gets amount x (what they won of all pots) / (all pots), rounded down, from everybody else dealt in.
  Open at the end it pays at once; otherwise `show` with that card does it.
- `hot_streak`: 0 is off. The third hand in a row won by the same player pays them the amount from everybody else dealt in, the fourth twice that, the n-th n - 2 times. A hand is won with more than half of the main pot;
  one that nobody won changes nothing for a holder who got a part of a pot, and ends the streak of one who was dealt in and got nothing. Somebody else's win, leaving, or the host turning it off ends it too.
- `red_black`: `true` or `false`. `red_black_amount`: chips for a pick, 0 for one big blind; `table` has what it is now. Nobody has to say yes to it: a pick is one.
- `side`: `"off"`, `"stand"` or `"squid"`, with `side_amount` above 0, else `invalid`. `squids`: how many a squid round has, 1 to 24, or 0 for two more than players at its start. `side_amount` x the squids, or x 8 if that is more, is at most 10,000,000. `side_cap` of older pages is accepted and ignored.
  A round starts at a deal with three players or more. A change of any of the three ends a round between hands: nobody pays.
- Each game that is on is played once everybody who plays has said yes: `state.sides`, `side_answer`. Whoever sends the `settings` has.
- Payments move chips between players when a hand is over, so `net` changes. What a payer lacks is bought in for them at once: `bought_in` grows by that much and they are at 0. It goes past their own limit if it must: they said yes to that. Nothing is owed later.

### Rake
Host settings, also in `POST /api/tables`. Play chips that nobody at the table gets.
- `rake`: percent of the pot, 0 (off) to 10 in steps of a half. `rake_cap`: the most for one hand, a whole number like all amounts, 0 for no cap. Other values: `invalid`. At a table with bots `rake` is `illegal`.
- It starts with the next hand and is said in `log`. The hand that runs keeps what it was dealt with.
- What the hand took is `hand.rake`. The sum of all hands is a ledger line, see below.

### Ledger
`[{"person", "name", "bought_in", "stack", "net", "left"}]`: people at the table in seat order, then those who left, oldest first, and last, once some was taken, the rake: `{"person": "rake", "name": "Rake", "bought_in": 0, "stack": 36, "net": 36, "left": true}`. Nobody can be joined with it.
- `net = stack - bought_in`: what they have won or lost by playing. It adds up to 0 over the ledger in every state, mid-hand too.
- `stack`: chips now, or what they left with. **During a hand it is what they started the hand with**, because chips bet still count as
  theirs until the hand is over. So it differs from `people[].stack`, which has the bets taken off.
- `bought_in`: chips brought (first stack, rebuys, `add_stack`, `set_stack` upwards) minus chips taken away (`set_stack` downwards). It can be negative.
- Leaving, being kicked: `left` turns true at once. Someone with chips in the pot keeps the pre-hand `stack` until the hand ends, then
  what they really left with: bets lost, or won if they were all in. A `set_stack`, `add_stack` or rebuy still waiting is dropped.
- Coming back in the same browser continues the line, under whatever name they use now: what they took away last time comes off `bought_in`. Bought 1000,
  left with 400, back with 1000: `bought_in` 1600, `stack` 1000, `net` -600. `person` is new. They may come back with fewer chips than they left with, if the host approves it. Nobody but the host and
  co-host is told that it is the same browser. A browser the seat was moved away from (link, PIN) counts as theirs too.
- Another browser gets a new line; names prove nothing. The host can `merge` it. Into a seated person: as above, `bought_in` goes up by what the old line bought in less what it left with, `stack` stays what is in front of them.
  Two lines that both left: `bought_in` and `stack` are added. `net` is the sum either way. `merged` (**host only**) lists what can be undone: `{"line", "name", "bought_in", "stack", "into"}`.
- `beside`, only when there is any: `{"craps": -20}`, what of `net` came from which game beside the table. It is in `bought_in`, as chips taken away (won) or brought (lost). Not sent to who watches.
- After 100 people have left, the oldest are added together as `person: "earlier"`, "Earlier players".
- Tables from before the ledger start with `bought_in` equal to the stack at that moment.

### Seals
`hand.seals[deck][i]` is SHA-256 of salt (16 raw bytes), then `i` as one byte, then the card as two ASCII letters. Check any card you can see
with `crypto.subtle`; `poker/static/app.js` does. Tell players: this proves the deck was not changed after the deal, not that the
server did not look.

### Queued actions ("check or fold")
There is no message for these, on purpose. Keep the choice in the page, and when `legal` appears wait a random 0.8 to 3 seconds before sending
`act`, or everyone can tell it was decided in advance. Drop the choice if the price changed. Do not offer "call any".

## Error codes
| Code | HTTP | When |
|---|---|---|
| `invalid` | 400 | not JSON, unknown field, wrong type or out of range |
| `origin` | 403 | request from another site |
| `declined` | 403 | declined or kicked lately |
| `closed` | 403 | table takes no requests now |
| `not_found` | 404 | unknown table, malformed code, not permitted, failed takeover |
| `method` | 405 | wrong HTTP method |
| `already_member` | 409 | this browser has a seat here |
| `too_big` | 413 | body over 4096 bytes |
| `slow_down` | 429 or socket | too many tries; wait a few seconds |
| `server` | 500 or socket | our bug; nothing was changed |
| `busy` | 503 | too many tables, or practice tables |
| `unknown_type` `forbidden` | socket | no such message; not allowed for you |
| `stale` `not_your_turn` `illegal` `too_late` | socket | see `act`, `run_twice`, `roll_offer`, `choose_game`, `show` and `rabbit` |
| `last_game` | socket | see `docket` |
| `craps_open` `craps_full` | socket | see Craps: somebody is the bank already; the bank cannot cover that |
| `side_stale` | socket | see `side_answer` |
| `rebuy_open` `no_rebuy` `too_many_chips` `below_bought_in` `own_limit` `limit_in_play` `buy_full` `buy_range` `no_match` `rebuy_waits` `comes_back` | socket | see `rebuy`, `rebuy_answer` and `bankroll` |
| `payments_changed` `payments_full` | socket | see `paid` |
| `own_choice` `no_line` | socket | see `put_in`, `merge` |
| `face_busy` `face_taken` `face_wait` | socket | see Open-face matches |
| `no_flip` `flip_nobody` `flip_open` `flip_too_big` `flip_short` `flip_wait` | socket | see the flip messages |
| `watch_full` | socket | 10 people are watching, all of them connected |
| `no_wait` `seat_gone` | socket, 409 | not on the wait list any more; no seat is kept for you right now |
| `line_full` | socket | 10 people are on the wait list |
| `no_request` `no_person` `name_taken` `seat_taken` `table_full` `need_players` `too_many_players` `no_double` | socket | see Host |
| `wrong_pin` `pin_locked` | socket | `set_pin`: `old` is not your PIN; 5 wrong tries, wait an hour or ask the host to unlock it |

## Limits
Per IP: create 10, then 10 an hour. Practice 6, then 1 a minute. Request 10, then 2 a minute. `wait` 10, then 20 a minute. `pin` and `move` together 10, then 1 a minute. Status 60, then 5 a
second. New sockets 30, then 1 a second, 30 open. Per person: 20 messages, then 5 a second; chat 5, then 1 every 2 seconds; pictures 5, then 2 a minute (getting photos: 90, then 3 a second, per IP); pings 40, then 5 a second, `screen` 6, then 1 every 5 seconds, and `peel_at` 6, then 12 a second, each counted apart.
Emotes: 5 seconds between two, and 20 after three within 30 seconds; the first one after a hand never waits. Throws the same, counted apart from emotes.
A table nobody has touched for 48 hours is deleted. One whose game is over stays for 30 days after its end, at most 100 of those (the oldest goes first).

## Running it
`python -m poker.server` listens on 127.0.0.1. Settings are environment variables: `POKER_DB` (`data/poker.db`), `POKER_PORT` (7795),
`POKER_ORIGIN` (`https://poker.djiang.xyz`), `POKER_INSECURE_COOKIES`.

Local development over plain http, and only with a localhost origin:
`POKER_INSECURE_COOKIES=1 POKER_ORIGIN=http://127.0.0.1:7795 POKER_DB=/tmp/poker.db python -m poker.server`

Behind a proxy on the same machine the client address is the **last** entry of `X-Forwarded-For`. Caddy sets that by itself. If Cloudflare
proxies the site, that entry is Cloudflare's address and limits would be shared by strangers: use a DNS-only record, or
set Caddy's `trusted_proxies` and `header_up X-Forwarded-For {client_ip}`.
