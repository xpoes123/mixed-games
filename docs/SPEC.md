# Mixed games poker: v1 spec

Private tables for friends at poker.djiang.xyz. Play chips, no accounts, 2 to 6 seats, 8-game mix.
The link only lets someone ask for a seat. The host approves every new person. UX reference: PokerNow, minus the clutter.
Out of scope for v1: game builder, spectators, real money, public lobby, bots.

## Lessons applied from the Dec 26 card-room review
| Found there | Here |
|---|---|
| Unaccepted visitor saw only title, host name, request status | Same, enforced by test |
| Identity token in localStorage, shared by all games | HttpOnly cookie, never readable by script, never in a payload |
| No CSP, HSTS, nosniff, frame protection | All set, tested on every route |
| 6 character game codes | 96-bit random codes, rate limited |
| Games lost on restart | Every action stored before broadcast; live hand replays |
| Host-only actions unverified | Role checked in one place, tested for every host command |
| Instant pre-actions reveal a decision was already made | Pre-actions fire after a random, human-looking delay |
| Possible wrong payout when 2-7 checks through | Payout tests per game, including checked-through pots |

## Architecture
One Python 3.12+ process, one uvicorn worker, FastAPI + WebSocket, SQLite, vanilla JS. PokerKit supplies the poker rules.

| File | Job | Knows about |
|---|---|---|
| `poker/games.py` | the 8 game definitions as data | PokerKit |
| `poker/engine.py` | `Hand`: deck, seals, legal actions, apply, per-viewer view | games.py |
| `poker/table.py` | people, join requests, seats, stacks, rotation, timers, `view_for(person)`. No I/O | engine.py |
| `poker/store.py` | SQLite | nothing |
| `poker/server.py` | HTTP, WebSocket, cookies, headers, rate limits | table.py, store.py |

### `Hand` interface (fixed; the server is built against this)
```python
Hand.new(hand_id: str, game: str, seats: list[tuple[int, int]], button: int, stakes: Stakes) -> Hand
hand.to_act -> int | None                      # seat number
hand.turn -> int                               # +1 on every accepted action
hand.legal() -> dict                           # for to_act only, shape below
hand.act(seat: int, action: str, amount: int | None = None, cards: list[int] | None = None) -> None  # raises IllegalAction
hand.view(seat: int | None) -> dict            # everything this seat may see; None = public only
hand.done -> bool
hand.stacks() -> dict[int, int]
hand.dump() -> dict ; Hand.load(d) -> Hand     # JSON-safe, SECRET, resumes exactly mid-hand
```

## API: the same for all 8 games
HTTP
- `POST /api/tables` `{title, name, stack, stakes, games, rotate_every}` creates a table, caller is host, returns `{code}`
- `GET /api/t/{code}` returns `{status: "none"|"pending"|"declined"|"member", title, host}` and nothing else
- `POST /api/t/{code}/request` `{name, stack}` asks for a seat
- `GET /`, `GET /t/{code}`, `/static/*`. The table page is identical whether or not the code exists.

WebSocket `/api/t/{code}/ws`. Client sends `{id, type, ...}`, gets `{re: id, ok}` or `{re: id, error: "<code>"}`.
- Player: `act {hand, turn, action, amount?, cards?}`, `sit_out`, `sit_in`, `leave`, `show {cards}`, `chat {text}`
- Host: `approve {request, stack, seat, replaces?}`, `decline {request}`, `kick`, `set_stack`, `start`, `pause`, `settings`, `transfer`
- `action` is one of `fold check call bet raise discard complete`. `amount` is the TOTAL bet for the street, integer chips.
- Server pushes one message type, `state`: a complete snapshot for that person with a rising `version`. No deltas.
  One projection function means one place a card could leak, and one place to test.

`state.legal`, present only for the person to act; the buttons are drawn from it:
```json
{"fold": true, "check": false, "call": 40,
 "raise": {"kind": "raise", "min": 80, "max": 80, "pot": null}, "discard": null}
```
Fixed limit has min == max. Draw rounds send `"discard": {"max": 5}`; `cards` are positions in your own hand.

## Privacy rules (each has a test)
1. A client never receives a card it may not see, nor anything derived from one: no hand strength, no hash input, no odd timing or size.
   Down cards are `{"down": true}`. Opponents' discards are a count.
2. At showdown only hands the rules require to be shown are sent. Mucked and folded hands stay private, in history too.
3. Pending, declined and unknown visitors get the four fields above. No players, stacks, chat, game or seat count.
4. Unknown table, malformed code and not permitted all give the same 404.
5. Identity is a 256-bit random `__Host-` cookie: HttpOnly, Secure, SameSite=Lax. Only its SHA-256 is stored. People are
   referred to by a per-table random id that grants nothing.
6. WebSocket checks Origin and cookie. State-changing HTTP checks Origin too. Removed people are disconnected at once.
7. Every message is validated with unknown fields rejected, size capped, rate limited per person and per IP.
8. Errors are fixed codes. No stack traces, no /docs, /redoc or /openapi.json.
9. Cards, decks, salts, cookies and table codes never reach logs. Access log is off.
10. Headers everywhere: CSP `default-src 'self'` with no inline script, HSTS, nosniff, frame-ancestors 'none',
    Referrer-Policy no-referrer, Cache-Control no-store on API, X-Robots-Tag noindex.
11. The database is mode 0600. When a hand ends, the deck, salts and never-shown cards are erased.

## Shuffle and seals
- Shuffle with `secrets.SystemRandom`. Never `random`, never a stored or time seed.
- Before dealing, publish `seals[i] = SHA256(salt_i || i || card_i)` for all 52, each salt 16 random bytes.
- A visible card carries `{card, i, salt}` so the browser can check it. Unseen cards carry neither.
- Draw games can run out: reshuffle the discards into a new sealed deck and say so in the log. Never reuse a salt.
- This proves the deck was not changed after the deal. It does not prove the server did not peek. Say so in the UI.

## Joining
none -> pending -> member, or declined. Host sees name and requested stack, may edit the stack, then approves.
- Same cookie reconnects straight to its seat. Otherwise see Taking your seat back.
- One pending request per cookie, capped per table. Declined people wait before asking again.
- Someone approved mid-hand is dealt in on the next hand. Host leaving passes host to the longest-seated player.
- A request may carry a short note, and the host sees whether that cookie has played here before, so they know who is asking.
- Names are unique per table, with lookalike letters treated as equal, so nobody can pose as someone already seated.
- Declined twice blocks that cookie at that table. The host can lock the table to new requests.
- The host may name a co-host, who can approve and decline new people and nothing else. Only the host can hand an existing seat to a new device. Nobody is ever approved automatically.
- Host away 5 minutes with no co-host: play continues, the longest-seated player may pause and resume, requests wait.

### Taking your seat back
Must take seconds. All three routes keep seat, chips, cards and host role, and sign out the old device.
1. **Still have the old device:** "Move to another device" shows a QR code and link. 256-bit secret in the URL fragment (never
   sent in a request line), stored hashed, works once, for 2 minutes. No approval; works mid-hand.
2. **Lost cookies or phone:** "I was already playing", then your name and your PIN. Each player sets a 6 digit PIN when
   asking for a seat (required for the host, optional for others). No approval; works mid-hand.
   PIN is stored with scrypt and a per-person salt. 5 wrong tries lock that PIN for an hour or until the host clears it; also limited per IP.
   Wrong name, wrong PIN, no PIN and locked all give the same answer in the same time.
3. **No PIN:** the request goes to the host as "Maya wants their seat back", one tap to approve (`approve` with `replaces`).
   If the old device is connected it is asked "Is this you?" and can refuse; no answer in 30s lets the host's approval stand.
   Takes effect between hands, so a wrong approval never exposes live cards.
The table sees "Maya moved to a new device" in the log, so a takeover is never silent. Never list player names to someone
who is not a member.

## Play rules
- 8-game order: 2-7 Triple Draw, Limit Hold'em, Omaha 8, Razz, Stud, Stud 8, No Limit Hold'em, PLO. Host may choose a subset.
- Turn timer 30s plus a time bank. On expiry: check if free, else fold; stand pat on a draw. Disconnected plays the same timer.
- Everyone sees whose turn it is, never whether they have queued an action.
- Before your turn: Check / fold, Check, Call any. Once someone bets they read Fold, Call 40, Call any. Call 40 clears if the
  price changes. None of them ever puts a whole stack in without asking. Held in the browser and sent only when the turn
  comes, after a random delay of about 1 to 3 seconds, so others cannot tell.
- Every action has a key. Sounds are layered from studio recordings (design/sounds/mix.py), never synthesized. A sound means "look here": your turn, time running low, bets, new board cards. Other players' folds, checks and calls are quiet. No sounds for dealing, collecting the pot or interface taps.
- Kick or leave mid-hand folds first. Stack changes wait for the hand to end.
