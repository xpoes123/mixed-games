# API

What the browser sends and gets. Card, legal and hand shapes come from docs/ENGINE.md; everything needed for a UI is repeated here.
Games open now: `nlhe`, `plo`. The API does not change when the others arrive; `discard` and `complete` are already in it.

## Basics
- JSON both ways, one message or body at most 4096 bytes. **Unknown fields are refused**, and types are strict: `"40"` is not `40`.
- Every state-changing request must carry `Origin: https://poker.djiang.xyz`. Browsers do this for you.
- Identity is a cookie the page cannot read (`__Host-id`, HttpOnly). It is set by the first create, request, `pin` or `move` that
  succeeds. There is nothing to store or send yourself.
- Errors are `{"error": "<code>"}`. Codes are fixed and listed below. No other detail is ever given.
- Times are epoch milliseconds by the server's clock. Each state has `now`; draw timers from `deadline - now`, not from the local clock.
- Chips are whole numbers. Seats are 0 to 5. Names, titles, notes and chat are other people's text: always `textContent`, never HTML.

## Which screen to show
`GET /api/t/{code}` answers `{"status", "title", "host"}` and nothing more. `host` is the host's display name.

| status | meaning | show |
|---|---|---|
| `none` | never asked, left, or signed out by a takeover | ask for a seat, and "I was already playing" |
| `pending` | waiting for the host | waiting screen; ask again every 2 to 3 seconds |
| `declined` | declined or kicked; may ask again after 5 minutes (then it reads `none`). Declined twice is final | polite refusal |
| `member` | seated | open the WebSocket |
| HTTP 404 | no such table | "This link does not work" |

A pending person has no WebSocket, so polling is the only way to hear of the decision.

## HTTP

### `POST /api/tables`
```json
{"title": "Friday", "name": "Maya", "stack": 1000, "pin": "135790", "games": ["nlhe", "plo"], "rotate_every": 6,
 "stakes": {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10}}
```
-> `{"code": "Zk3v9QeXw0aB_c1D"}` and the cookie. The caller is host, in seat 0. Then go to `/t/{code}`.
- title 1 to 40 characters, name 1 to 20, stack 1 to 10,000,000, pin exactly 6 digits (required for the host).
- `games`: at least one, no repeats. `rotate_every`: hands per game, 1 to 100, default 6.
- `stakes`: any key left out takes the value above. NLHE and PLO use only the two blinds. `small_blind` may not exceed `big_blind`.
  `small_bet` at least 2 and above `bring_in`, even if unused.

### `POST /api/t/{code}/request`
`{"name": "Leo", "stack": 1000, "note": "Sam's brother", "pin": "246802"}` -> `{"status": "pending", "title": "Friday", "host": "Maya"}`
- `note` (up to 140) and `pin` are optional. Without a PIN, a lost cookie can only be fixed by the host.
- Asking twice is harmless; the first request stands.
- A name already in use is **not** reported here, because that would tell a stranger who is playing. The host sorts it out.
- Errors: `closed` (table locked, or 10 requests already waiting), `declined`, `already_member`.

### Taking a seat back
The person keeps seat, chips, cards and role. The old device is signed out at once and the table log says "Maya moved to a new device".

1. **From the old device.** Send `{"id": 9, "type": "move"}` on its socket. The reply holds a one-time secret:
   `{"re": 9, "ok": true, "secret": "LEqYfYF_1uWX...", "expires_at": 1798334351271}`. Show a QR code and link to
   `https://poker.djiang.xyz/t/{code}#move={secret}`. It must stay in the **fragment**. Asking again cancels the earlier secret.
   The new device reads it, clears it from the address bar with `history.replaceState`, then sends
   `POST /api/t/{code}/move` `{"secret": "LEqYfYF_1uWX..."}` -> `{"status": "member", ...}`. Valid 2 minutes, once.
2. **Name and PIN.** `POST /api/t/{code}/pin` `{"name": "Maya", "pin": "135790"}` -> `{"status": "member", ...}`.
   Every failure is 404 `not_found`: wrong name, wrong PIN, no PIN, locked, no such table. Say "That did not match. After 5 wrong
   tries a PIN is locked for an hour, or until the host unlocks it." Allow about a tenth of a second or more.
3. **Host approval.** Make a normal request with the same name. The host sees `same_name_as` and approves with `replaces`.
   See `approve` and `move_answer`.

Routes 1 and 2 work in the middle of a hand. On a browser that already has a seat at this table both give `already_member`.

### Pages
`GET /`, `GET /t/{code}` (the same page for every code, real or not), `/static/*`.
CSP is `default-src 'self'`: no inline script or style, no `style="..."` attributes in HTML, no outside fonts or images, no `data:`
images. Setting `element.style.x` from a script is allowed.

## WebSocket `/api/t/{code}/ws`
Only for `member`; anyone else gets the same 404 as for a table that does not exist. Up to 4 tabs per person, all kept in step.

Send `{"id": <number or string up to 40>, "type": "...", ...}`. Get `{"re": <id>, "ok": true}` or `{"re": <id>, "error": "<code>"}`.
A message that could not be read at all gets `"re": null`. The reply comes before the state it caused.

| Close code | Meaning | Do |
|---|---|---|
| 4001 | signed out: you left, were kicked, moved device, or the table closed | `GET /api/t/{code}` and show that screen |
| 4002 | too many tabs, this one was the oldest | say so, do not reconnect by itself |
| 1008, 1009, 1003 | flooding, message too big, not text | a bug in the page |
| other | network or server restart | `GET` status, then reconnect after 1 to 2 seconds, with some randomness |

### Playing
**`act`**: `hand` and `turn` must be copied from the state the button was drawn from. That is what makes double clicks safe.

| Button | Message | Drawn when |
|---|---|---|
| Fold | `{"id": 1, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "fold"}` | `legal.fold` |
| Check | `{"id": 2, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "check"}` | `legal.check` |
| Call | `{"id": 3, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "call"}` | `legal.call` is a number |
| Bet | `{"id": 4, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "bet", "amount": 60}` | `legal.raise.kind` is `bet` |
| Raise | `{"id": 5, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "raise", "amount": 120}` | `legal.raise.kind` is `raise` |
| Complete (stud, later) | `{"id": 6, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "complete", "amount": 20}` | `legal.raise.kind` is `complete` |
| Discard (draw, later) | `{"id": 7, "type": "act", "hand": "8066b58c309b3501", "turn": 4, "action": "discard", "cards": [0, 3]}` | `legal.discard`; `cards: []` stands pat |

`amount` is the **total** bet for the street, not the chips added. "Raise to 120" sends 120. It is left out of fold, check, call and
discard. Errors: `stale` (the turn has moved on: ignore it, a new state is there or on its way), `not_your_turn`, `illegal`.

**`show`** `{"id": 10, "type": "show", "cards": [0, 1]}`: positions in your own `cards`, shown to everyone. Only after a hand ends and
before the next is dealt (6 seconds). Error `too_late`.
**`sit_out`** `{"id": 11, "type": "sit_out"}`, **`sit_in`** `{"id": 15, "type": "sit_in"}`: from the next hand. Running out of time also sits you out.
**`leave`** `{"id": 12, "type": "leave"}`: folds when your turn comes and gives up the seat and chips. Ask before sending. There is no
reply: the socket closes with 4001. The last person to leave closes the table for good.
**`chat`** `{"id": 13, "type": "chat", "text": "nice hand"}`: 1 to 200 characters.
**`move`**: see Taking a seat back.
**`move_answer`** `{"id": 14, "type": "move_answer", "request": "a1b2c3d4e5f60718", "mine": false}`: answers `you.move_request`,
"Is this you on a new device?". `false` cancels the host's approval. `true`, or no answer by `until`, lets it stand.

### Host
Draw host controls from `you.can`, which lists the types this person may send right now. The server checks again.

**`approve`** (host, co-host) `{"id": 20, "type": "approve", "request": "a1b2c3d4e5f60718", "stack": 800, "seat": 3}`
- `stack` and `seat` are optional: the stack they asked for, the lowest free seat. `name` may be given to rename them.
- Someone approved during a hand is dealt in on the next one.
- To give a seat back: `{"id": 21, "type": "approve", "request": "a1b2c3d4e5f60718", "replaces": "c96fe4c7b93eb33c"}`. The seat, stack and
  name stay as they were, so those fields are ignored. It happens between hands. If the old device is connected it has 30 seconds to
  object; until all that is over the request stays in the list with `replaces` set. If the owner objects, `refused` becomes true.
- Errors: `no_request`, `name_taken` (same as, or looks like, a seated name), `seat_taken`, `table_full`, `no_person`, and
  `forbidden` when a co-host uses `replaces`: only the host can hand over a seat.

**`decline`** (host, co-host) `{"id": 22, "type": "decline", "request": "a1b2c3d4e5f60718"}`. Twice blocks that browser at this table.
**`start`** `{"id": 23, "type": "start"}`: deals the first hand, or resumes. Later hands follow by themselves. Error `need_players`.
**`pause`** `{"id": 24, "type": "pause"}`: the current hand is played out, then no new one is dealt.
**`kick`** `{"id": 25, "type": "kick", "person": "c96fe4c7b93eb33c"}`: signed out at once, folded when their turn comes.
**`set_stack`** `{"id": 26, "type": "set_stack", "person": "c96fe4c7b93eb33c", "stack": 1500}`: 0 allowed. Waits for the hand to end if they are in it.
**`settings`** `{"id": 27, "type": "settings", "stakes": {"small_blind": 10, "big_blind": 20}}`: any of `title`, `stakes`, `games`,
`rotate_every`. Applied when the hand ends. `stakes` is replaced whole; keys left out go back to the defaults.
**`transfer`** `{"id": 28, "type": "transfer", "person": "c96fe4c7b93eb33c"}`: they become host at once.
**`cohost`** `{"id": 29, "type": "cohost", "person": "c96fe4c7b93eb33c"}`, or `null` for nobody. A co-host may approve and decline only.
**`lock`** `{"id": 30, "type": "lock", "locked": true}`: no new requests. Those already waiting stay. Taking a seat back by
link or PIN still works.
**`unlock_pin`** `{"id": 31, "type": "unlock_pin", "person": "c96fe4c7b93eb33c"}`: clears a locked PIN, see `pin_locked`.

If the host has been away 5 minutes and there is no co-host, the longest-seated connected player finds `start` and `pause` in
`you.can`. They can pause and resume, not start a table that never started.

## `state`
The only thing the server pushes. Always complete, never a delta: draw everything from the newest one. `version` always rises; drop
any state whose version is not above the last. You get one on connecting and then only when something **you** can see changed.
If your connection is slow, states in between are skipped. For animation and sound compare `hand.log` with the previous one.

```json
{"type": "state", "version": 1798334230595, "now": 1798334230595,
 "table": {"title": "Friday", "status": "playing", "locked": false, "host": "9c40d0b4f9c16bb9", "cohost": null,
           "stakes": {"small_bet": 20, "ante": 4, "bring_in": 5, "small_blind": 5, "big_blind": 10},
           "games": ["nlhe"], "rotate_every": 6, "game": "nlhe", "next_game": "nlhe", "hands_left": 6},
 "you": {"id": "9c40d0b4f9c16bb9", "seat": 0, "sitting_out": false, "has_pin": true,
         "can": ["act", "sit_out", "sit_in", "leave", "show", "chat", "move", "move_answer", "approve", "decline", "start", "pause",
                 "kick", "set_stack", "settings", "transfer", "cohost", "lock", "unlock_pin"],
         "move_request": null},
 "people": [{"id": "9c40d0b4f9c16bb9", "name": "Maya", "seat": 0, "stack": 1000, "sitting_out": false, "connected": true, "left": false},
            {"id": "c96fe4c7b93eb33c", "name": "Leo", "seat": 1, "stack": 995, "sitting_out": false, "connected": true, "left": false},
            {"id": "8316f8df63c0b658", "name": "Priya", "seat": 2, "stack": 990, "sitting_out": false, "connected": true, "left": false}],
 "hand": {"hand": "8066b58c309b3501", "game": "nlhe", "name": "No Limit Hold'em", "button": 0, "turn": 0, "to_act": 0,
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
 "legal": {"fold": true, "check": false, "call": 10, "raise": {"kind": "raise", "min": 20, "max": 1000, "pot": 35}, "discard": null},
 "timer": {"seat": 0, "deadline": 1798334260595, "bank_deadline": 1798334320595},
 "shown": {}, "next_hand_at": null, "chat": [], "history": [],
 "log": [{"at": 1798334230576, "text": "Leo joined with 1000"}],
 "requests": [], "pin_locked": []}
```

| Field | Notes |
|---|---|
| `table.status` | `waiting` (never started), `playing`, `paused`. A hand can still be finishing while `paused` |
| `table.game`, `hands_left`, `next_game` | the current game, hands left in it counting this one, and what follows |
| `you.can` | types you may send at all. `act` is always there; whether it is your turn is `legal` |
| `you.move_request` | `null` or `{"request": "...", "until": 1798334260595}`: ask "Is this you on a new device?" |
| `people` | in seat order. `left`: gone, seat held until the hand ends. `stack`: chips behind, bets already taken off. 0 means broke: the host can `set_stack` |
| `hand` | `null` before the first hand. After a hand it stays, `done: true`, until the next deal |
| `hand.players` | in dealing order, left of the button first, so match by `seat`. Empty `cards` = folded or mucked. Someone who joined during the hand is in `people` but not here |
| `hand.cards[]` | `{"down": true}`, or a card with its seal. Only your own carry `visible`: true when the others can see it |
| `hand.pot` | includes bets on this street. `pots` lists the main and side pots collected so far. After the end, `pots` is `[]` and `pot` is what was won |
| `hand.wins` | `[{"pot": 0, "half": null, "seat": 0, "amount": 30, "hand": "One pair"}]`. `hand` is `null` without a showdown. An uncalled bet comes back without a win |
| `hand.log` | types `ante blind bring_in fold check call bet raise complete street draw reshuffle show muck win`. `bet`, `raise`, `complete` amounts are street totals; others are chips added |
| `legal` | **only present on your turn.** `call`: chips to add, already capped at your stack, `null` if there is nothing to call. `raise`: `min` and `max` are street totals, `pot` a pot-size total for a preset or `null` |
| `timer` | `null` when nobody is to act. `deadline` ends the normal 30 seconds, then the time bank runs until `bank_deadline` |
| `shown` | cards shown by choice after the hand: `{"0": [{"card", "deck", "i", "salt"}]}`, keyed by seat as a string, sorted, not in hand order |
| `next_hand_at` | when the next hand is dealt, or `null` |
| `history` | the last 10 hands: `hand` as the public saw it, plus `shown`, without `seals` and `log`. Oldest first |
| `chat` | last 50: `{"at", "person", "name", "text"}` |
| `log` | last 60 table events, ready to show: `{"at", "text"}` |
| `requests` | **host and co-host only**: `{"id", "name", "note", "stack", "at", "played_before", "same_name_as", "replaces", "refused"}`. `played_before`: this browser was seated here once. `same_name_as`: the seated person whose name this is or looks like |
| `pin_locked` | **host only**: ids of people whose PIN is locked after 5 wrong tries |

Your own cards stay in `hand` for the 6 seconds after a hand, while you may show them. Then your own mucked or folded cards are erased
and you see the public view, like everyone else (so without `visible`). After a server restart in those 6 seconds they are gone too.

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
| `declined` | 403 | declined or kicked lately, or declined twice |
| `closed` | 403 | table takes no requests now |
| `not_found` | 404 | unknown table, malformed code, not permitted, failed takeover |
| `method` | 405 | wrong HTTP method |
| `already_member` | 409 | this browser has a seat here |
| `too_big` | 413 | body over 4096 bytes |
| `slow_down` | 429 or socket | too many tries; wait a few seconds |
| `server` | 500 or socket | our bug; nothing was changed |
| `busy` | 503 | too many tables |
| `unknown_type` `forbidden` | socket | no such message; not allowed for you |
| `stale` `not_your_turn` `illegal` `too_late` | socket | see `act` and `show` |
| `no_request` `no_person` `name_taken` `seat_taken` `table_full` `need_players` | socket | see Host |

## Limits
Per IP: create 10, then 10 an hour. Request 10, then 2 a minute. `pin` and `move` together 10, then 1 a minute. Status 60, then 5 a
second. New sockets 30, then 1 a second, 30 open. Per person: 20 messages, then 5 a second; chat 5, then 1 every 2 seconds.
A table nobody has touched for 48 hours is deleted.

## Running it
`python -m poker.server` listens on 127.0.0.1. Settings are environment variables: `POKER_DB` (`data/poker.db`), `POKER_PORT` (7795),
`POKER_ORIGIN` (`https://poker.djiang.xyz`), `POKER_INSECURE_COOKIES`.

Local development over plain http, and only with a localhost origin:
`POKER_INSECURE_COOKIES=1 POKER_ORIGIN=http://127.0.0.1:7795 POKER_DB=/tmp/poker.db python -m poker.server`

Behind a proxy on the same machine the client address is the **last** entry of `X-Forwarded-For`. Caddy sets that by itself. If Cloudflare
proxies the site, that entry is Cloudflare's address and limits would be shared by strangers: use a DNS-only record, or
set Caddy's `trusted_proxies` and `header_up X-Forwarded-For {client_ip}`.
