# Mixed games poker: v1 spec

Private tables for friends at poker.djiang.xyz. Play chips, no accounts, 2 to 6 seats, 8-game mix.
The link only lets someone ask for a seat. The host approves every new person, also who only wants to watch. UX reference: PokerNow, minus the clutter.
Out of scope for v1: game builder, real money, public lobby, bots at real tables.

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
| `poker/games.py` | the game definitions as data | PokerKit |
| `poker/hands.py` | the hands for the other parts of the split pot games | PokerKit |
| `poker/engine.py` | `Hand`: deck, seals, legal actions, apply, per-viewer view | games.py |
| `poker/beside.py` | what games beside the table share: money held from the bankroll, clock, page, ledger note | |
| `poker/openface.py` | open-face matches beside the game, and tables with nothing else (docs/OFC.md) | ofc.py, beside.py |
| `poker/ofc.py`, `poker/ofcplay.py` | open-face Chinese for two or three, and how bots set the cards (docs/OFC.md) | engine.py |
| `poker/house.py` | a round of blackjack or baccarat with the button as the bank, and the table's side of it | engine.py, sidebets.py |
| `poker/sidebets.py` | the side bets of those rounds: what wins, what it pays. Pure | nothing |
| `poker/table.py` | people, join requests, seats, stacks, rotation, timers, `view_for(person)`. No I/O | engine.py |
| `poker/evening.py` | the end of an evening, the table's side of it: the last round, and who must go when | table.py |
| `poker/static/limits.js` | from pot limit to no limit: the first bet of more than the pot is asked about on its own button, and the call says "No limit" or "Pot limit". The line is `legal.raise.pot`, the engine's most in pot limit | table.js, recipes.js |
| `poker/static/call.js` | another game than the hand before: who picked what, and how it differs, large before the first decision | table.js, rules.js |
| `poker/payments.py` | who already paid whom | table.py |
| `poker/redblack.py` | red or black: a pick on the colour of the flop | table.py |
| `poker/done.py` | the game is over for good: what still works then, the results, the table after | table.py |
| `poker/photo.py` | takes a small JPEG apart and puts only the picture together again | nothing |
| `poker/watch.py` | people who watch, the table's side of it: a list of their own, and what they are sent and may send | table.py |
| `poker/bots.py` | what a bot does with the state its seat is sent, and its character. Also used by `tools/bots.py` and `tools/action.py` | odds.py, recipes.py |
| `poker/odds.py` | what cards are worth, by dealing the rest many times, for every recipe | hands.py, recipes.py |
| `poker/store.py` | SQLite: the tables, and the game log | nothing |
| `poker/server.py` | HTTP, WebSocket, cookies, headers, rate limits | table.py, store.py, bots.py |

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
- `POST /api/practice` `{name?, game?, bots?}` makes a table with one to five bots, see Practice, returns `{code}`
- `GET /api/t/{code}` returns `{status: "none"|"pending"|"declined"|"member"|"watching", title, host, watch}`, `sides` at a table with side games (privacy rule 3), and nothing else. `watch`: may people watch here
- `POST /api/t/{code}/request` `{name, stack?}` asks for a seat, `{name, watch: true}` to watch, `{name, back: true}` for the seat they already have
- `GET /`, `GET /t/{code}`, `/static/*`. The table page is identical whether or not the code exists.

WebSocket `/api/t/{code}/ws`. Client sends `{id, type, ...}`, gets `{re: id, ok}` or `{re: id, error: "<code>"}`.
- Any command may carry `key`, so that sending it again after a lost connection does not do it twice. `ping` measures the connection. Details in docs/API.md.
- Player: `act {turn_id, action, amount?, cards?}`, `sit_out`, `sit_in`, `leave`, `show {cards}`, `rabbit {hand}`, `chat {text}`, `throw {person, item}`, `emote {emote}`, `picture {face}`, `sweat {person, hand}`, `see_ask {turn_id, card?, amount}`, `see_answer {turn_id, ok}`, `red_black {hand, colour}`
- Player: `run_twice {turn_id, yes}` and `flip_join {yes}`, only while it is asked. `flip_start {amount, of?, game?, double?}`: from the host or co-host an offer, from anybody else a proposal that needs a majority. `flip_cancel`: whoever started it, the host or co-host. `roll_offer {turn_id, call}` in place of `act`: it rolls at once. `choose_game {game, bomb?, double?}` when it is your choice
- Player: `set_pin {pin, old?}`. `watch`, to give up the seat and go on watching. Who watches: `chat {text}`, `ask_seat {stack?, limit?, note?}`, `move`, `leave`, and nothing else
- Player: `rebuy {amount}`, `rebuy_cancel`, `bankroll {limit}`. Host: `credit {person, limit}`. Host and co-host: `rebuy_answer {person, ok, amount?}`, `bankroll_answer {person, ok, limit}`
- Host: `approve {request, stack, seat, replaces?}`, `decline {request}`, `kick`, `set_stack`, `add_stack {person, amount}`, `start`, `pause`, `settings`, `transfer`
- A table with cents: the host types blinds, chips or a bomb size with a point, like 0.10. The host can also switch in the settings until the first hand. From then on it keeps whole numbers of hundredths, for good. Nothing uses
  floats for money. Whole amounts show no decimals, all others two: 20, 0.20, 1,234.75. Somebody asking for a seat is not told which kind it is: a
  request says in which unit it is meant, and the server brings it into the table's, rounding down where there are no cents.
- `action` is one of `fold check call bet raise complete draw draw_keep discard split pass`. `amount` is the TOTAL bet for the street, integer chips.
- Server pushes one message type, `state`: a complete snapshot for that person with a rising `version`. No deltas. The exceptions are `wait` (how long until your own next one) and `throw` and `emote`, known words that
  say nothing about the hand.
  One projection function means one place a card could leak, and one place to test.

`state.legal`, present only for the person to act; the buttons are drawn from it:
```json
{"fold": true, "check": false, "call": 40,
 "raise": {"kind": "raise", "min": 80, "max": 80, "pot": null}, "draw": null, "draw_keep": false}
```
Fixed limit has min == max. Draw rounds send `"draw": {"max": 5, "open": true}`; `cards` are positions in your own hand.
A street on which you only pick from your own cards adds a key, only then: `"pick": {"do": "discard", "count": 1}`, `"split"` and 2, or `"pass"` and 3. Everybody still in has it at the same time.

## Privacy rules (each has a test)
1. A client never receives a card it may not see, nor anything derived from one: no hand strength, no hash input, no odd timing or size.
   Down cards are `{"down": true}`. In a game for teams your partner is like anybody else there: their cards come at the showdown, not before. Opponents' discards are a count, and no order or place of a card tells more. The one exception is a card drawn open: everybody saw it.
2. At showdown only hands the rules require to be shown are sent. Mucked and folded hands stay private, in history too.
3. Pending, declined and unknown visitors get the four fields above, a declined one also why and for how long. No players, stacks, chat, game or seat count, nor whether anybody watches. Two exceptions: a browser whose person left with chips is told that one number, its own; and at a table with side games everybody is told which, their amounts and the most they cost, and whether it has cents, because taking a seat is the yes to them. Not whether they are played now. A third: who is on the wait list and does not watch is told their own place and when they are asked, nothing about the others. Nobody is told that a table is full before the host has let them in.
   Whether the caller hosts is told to the host's own browser alone (`hosting`). What the end of a table would mean, and the end itself (`/end`), only to who sits or watches there: the same 404 for all others.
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
12. The one exception to 1 and 11 is rabbit hunting: when a hand ends before the board is complete, the missing board cards (at most 5, in Tic Tac Tomaha 9, in Tic Tac Tesseract 16, on two boards twice as many, in Crayfish also the dice, no
    others) stay in memory, never on disk, until the next deal. If someone who was dealt in asks, everyone sees them, marked apart from the
    board. Nobody asks: nobody ever gets them. Never while the hand is running, and never a folded or mucked card.
13. Run it twice: answers are open. Who said twice is seen at once, and the log names who wanted it once. What somebody always answers is theirs alone until it is used. A card of either run is sent when its street is dealt, never before.
14. The game log (below) never holds a card, a hand's name (only that a bounty was paid, which says the bounty card was shown, never which card that was), a seal, a salt, chat, a note, a cookie, a PIN or a table code. Every field in it is
    named where it is recorded; nothing is copied from a view or a dump.
15. Remembered answers belong to the cookie that asked. Nobody else gets them by repeating the key, not even the seat's new device.
16. The roll: hands are opened only while the host's setting `roll` is on, and only by the roll of the player who has the last decision. That setting is the consent: nobody is asked. All hands
    still in open in the same stored step as the roll and its result, never earlier, and never a folded hand. The setting says so in plain words where the host turns it on, and in the rules.
17. A bot decides, and takes its time, only from the state its own seat would be sent, never from the hand. Neither `poker/bots.py` nor `poker/odds.py` imports the table or the engine.
18. A throw is who, at whom and one of eight items, checked against fixed lists, limited per person. It is sent once to who is connected, changes no state and no version, and is not stored, logged or replayed.
19. A round with a bank: nobody, the bank included, is sent the bank's second card before the last player is done, or anything from it but what the rules say aloud: that it is no blackjack. The seals are there before the first bet.
20. A player who is still in (all in counts) may show their own cards to one named person who was dealt into this hand and has folded. Only their own command does it, one person at a time: nobody can ask for it through
    the page, and no host, setting or other player can start it. A bot does it only with its own cards, at a practice table. It is checked at the command and again for every view. That one person is sent the cards as they
    are at that moment, new ones after a draw too, sorted, with the number and salt any visible card has, in `sweats` and nowhere else: no early choice, mark for the draw or time bank. Everybody else is told
    who shows whom, never a card: not in state, log, history, game log, export or error. It ends with the hand and is in no history: what the other one's page keeps and exports holds these cards only if
    the whole table saw them. If the owner folds or leaves, it stays until the hand ends. A device move or a restart keeps it; somebody else in that seat gets nothing.
21. The host who watches is sent this and what the tools need: `ledger`, `rebuys`, `bankrolls`, `requests` and the other keys of the host, never `legal`, `bid` or a card that is not open to all. Anybody else who watches is sent `public_view`, the rows of the ledger (name, bought in, chips, net; not what came from a bankroll), the payments and six things about themselves: their id and name, what they may send, whether they have asked for a seat, their place on the wait list, and the chips they left their own seat with. `public_view` is built without a person: no
    code in it knows who will read it, and `view_for` adds to it what a player may see besides. So a watcher gets no closed card in any game or phase, also not when a player shows theirs to somebody who folded: only who shows whom, as everybody is told. They get no legal actions, nobody's private state, no rebuys or
    requests, and no message at all when something changes that only others see. This holds from the moment a player gets up to watch, also for the hand they were just in: their own cards are gone from their page like everybody's.
22. Whether somebody plays on a phone (yes or no, said by their page from its size, never the device) is known to the host and co-host only, in `phones`. Whoever picks the game is told that somebody does, not who or how many. Nobody else's state holds a
    word of it, or changes because of it. It lives as long as the connection: not stored, and in no log but the usage log (32), which does not know whose it is.
23. The bounty card is a card's name said to everybody, and tells nobody anything about the deck. The server draws it from all 52 with `secrets`, by itself, before the hand's deck exists, and the shuffle does not look at it: whatever
    card is named, every order of the deck stays as likely as before, so it is in a hand, on the board or nowhere as often as any other card. It goes out as a bare name, without number or salt, which only dealt cards have.
    Nothing in anybody's state, in the log, in the times or in the game log depends on who holds it, until it lies open at the end. If it does not, only the winner is told that showing it pays. The mark on your own card is made by your own page.
24. Auction. A bid is sent to nobody but its owner until all bids are in; the others see that somebody has bid, not how much. When the picks are turned over they are in nothing the server sends, to anybody, until the
    hand is over: not in state, log, chat line, error or the state after a reconnect, and not for a watcher or somebody who was away while they lay open. The card nobody took goes with them. The player's own cards are
    sent to that player as in every game. The history in the browser keeps no pick of anybody else while the hand goes on, and the file of an unfinished hand has none. After the hand the picks, the bids and the last open card
    may be read in the history and are in hand files: the whole table saw them. The cards that were dealt face down stay as private as any (rule 1). The server's game log has the amounts of the bids and no card. Stored tables hold bids and
    picks like decks: secret, and a restart goes on in the middle of the auction. Tests: `tests/test_privacy_auction.py`, the referee in `tests/test_privacy_hands.py`, `test_picks_of_an_auction_are_not_kept_during_the_hand`.
25. Dice. What a die will show is in nothing the server sends, to anybody, before it is thrown: only its seal is, from the start of the hand. Waiting for a throw looks the same and takes the same time whatever comes, and with everybody all in
    nobody can hasten or hold it. The number and the salt go out together with the throw, one die at a time. Dice that were not thrown are erased with the deck, unless a rabbit hunt asks for them (rule 12). Stored tables hold them like decks: secret.
    Tests: `tests/test_crayfish.py`, the referee in `tests/test_privacy_hands.py`.
26. A star on a game is a number, and only for the host. Who likes what is told to nobody but the person, is in no log and no game log, and the number stays when somebody leaves, because one that went down with them would say that it was theirs. (A number that goes up when somebody sits down, or with two players, says who; that cannot be helped.) A mix that is starred shows the name it was given, and not by whom. How often a game was played counts hands that are over, and the menus take nothing from a hand that runs. A mix that is picked ahead comes on the list with its deal, not before.
27. The outs beside an all-in are counted in the browser, from cards that are open to the whole table: the hands still in, the board, and cards drawn face up. A folded or thrown-away card is on the list like any other closed one, on every page,
    also on that of who folded it. The server sends nothing for them and nothing about them (`tests/test_outs.py`).
28. The river peel is offered, or not, from the public view of the hand, never from the coming card or a folded one, and for the same time whatever comes. The card is sent, to everybody at once, only when somebody has taken the peel; by then all
    are all in and nothing is left to decide or to bet on. Until it has turned the hand is not over: no result, no chips, no history, for nobody. Where the card is held is four checked numbers, from who peels it only, at most 12 a second, passed
    on to the same table, and not stored (`tests/test_peel.py`).
29. Pay to see. No card of a running hand is sent for money before its owner's own yes, and then exactly what was asked for: the card at one place, or all. Those are for the whole table, who watches too, by name and place: the number would
    tell whether a card was dealt or drawn, so it comes with the salt when the hand is over. Who asks picks a place, not a card. The server lays the hidden cards on their places by chance when they are first asked about in a hand, and keeps that
    over a restart, so a place says nothing of rank, suit, the order in which the owner holds them, or what was drawn. Only the two parts of a split hand stay apart, which everybody sees. Which card is meant is told to its owner alone. A no is
    told to nobody but its owner: no message, no log line, no other time, and the offer runs to its end as without an answer. No refusal says anything about cards. A yes counts only for the turn the offer was made in: not after the turn, for
    another hand, or once somebody left. A new device gets exactly what was open before. The game log has who, how much and "one" or "all", never which card or place. The most somebody can offer tells their limit, so it is theirs alone. Bots
    ask and answer by chance, without looking at what they hold. Tests: `tests/test_pay_to_see.py`, the referee in `tests/test_privacy_hands.py`.
    The owner may also offer it themselves. Their offer says a place at most, never rank or suit, and a random card is drawn when somebody pays, so nobody knows it before, not the owner either. Once they have drawn, split, passed or thrown away, the offer
    and what was shown are both gone, whether that card is still there or not: the difference would tell what they kept. It works from what everybody saw them do, not from the cards. Tests: `tests/test_sell_card.py`.
    And they may show one for nothing (`show_now`), by the same rules: exactly that card, at a place laid by chance, to everybody at once; a random one is drawn by the server at that moment. That it was random is told, as with an offer. The press names how often their cards have changed (`changes`, from what
    everybody saw), so one that arrives after a draw or a pass shows nothing instead of another card. Refused while money is offered for their cards, also after their no: to end that offer would tell of the no. The game log has who and "one" or "random". Tests: `tests/test_show_now.py`, the referee in `tests/test_privacy_hands.py`.
30. An emote is who and one of fifteen words, with "Good luck" also to whom, and in everything else like a throw (18). How long somebody must wait for the next one is told to their own pages alone, and is only in memory. Who watches gets them and sends none.
31. A photo of a player is seen by who sits or watches at that table, and by nobody else: not on the way in, in no hand file, log, game log or export. The browser cuts it to a small square and writes it anew; the server believes nothing of that:
    only a JPEG by its bytes, a square of 64 to 128 pixels, 12 KB at most, and it keeps only the segments a picture needs, so place, camera, comments and whatever is behind the end are gone (`poker/photo.py`). State names it by a random 128-bit id;
    the bytes come once, by HTTP, with the cookie of somebody at the table, and any other request gets the 404 of a table that does not exist. Photos are only in the server's memory: never on disk, so in no backup. After a restart the
    pages of those who are there send theirs again. A photo goes with the seat, the table, a new picture, the owner's word or the host's; what the host took away does not come back by itself. Tests: `tests/test_picture.py`.
32. Red or black. A pick is told to the whole table at once, also to who watches: who, which colour and for how much (`red_black_picks`, a line in the table log, an event in the game log). So the page says before a pick that everybody sees it.
    Nothing else is told: not that a pick is one for every hand (it is there from the deal on and has no line in the table log, which shows when it was made, but no field says it, and who switches it on or off is told to nobody), not that somebody
    may not pick, for that tells their limit, and no card. A pick changes no clock and nobody's turn, and a player the clock put away does not come back by it. It closes as soon as everybody is all in, for then cards lie open. With the flop
    everybody learns the colour and who wins how much; who pays is named when they pay, after the hand. Is nobody on the other side, only those who picked are told that theirs goes back, each for themselves.
    The usage log still has nothing of either command (33). Tests: `tests/test_redblack.py`, the referee in `tests/test_privacy_hands.py`.
33. The usage log (below) holds names from a fixed list and numbers cut down to fixed steps, and has no place for anything else: no card, no word on a hand, name, chat, typed text, amount, table code, link, cookie or id of a person or
    table. The server checks it, whatever a page sends. What two answers to one question are is not told apart (fold or raise is `act`), and what is in no log by rules 26, 29 and 32 is not in this one. Nothing of it is ever sent to any page: no answer, no
    other time, and no route reads it. Who switches it off sends nothing. Tests: `tests/test_uxlog.py`.
34. Craps. The dice of a roll do not exist before it: they are drawn from the system's randomness in the step that settles the bets, and stored and sent only with the result. What a bank or a bet may be goes by the sum the bank put up, which everybody sees; how far somebody's own limit goes is only in `you.craps` of that person, and no refusal reaches anybody else.
    That somebody opened with a low max bet, or bets little, says no more than it does at blackjack. Tests: `tests/test_craps.py`, the referee in `tests/test_privacy_hands.py`.

## Shuffle and seals
- Shuffle with `secrets.SystemRandom`. Never `random`, never a stored or time seed.
- Before dealing, publish `seals[i] = SHA256(salt_i || i || card_i)` for all 52, each salt 16 random bytes.
- A visible card carries `{card, i, salt}` so the browser can check it. Unseen cards carry neither.
- Draw games can run out: reshuffle the discards into a new sealed deck and say so in the log. Never reuse a salt. Be explicit about it: the rules of a game say it, the place where the game is picked says
  "Discards may be shuffled back in" when it can happen with the number of players there are, and the felt says "Discards shuffled back in" (or "Folded cards ...") for a good second before the next card.
- The dice of Crayfish are drawn with `secrets.randbelow` before the deal and sealed with the deck, at 52 and 53 as `d1` to `d6`, each with its own salt. The browser checks them like cards.
- The dice of a dice bomb are drawn and sealed the same way, behind those, before anybody decides anything. They are opened in the same moment as the deal, so here the seals only show that they have not been changed since. The numbers are public and so is how many cards each has; the cards are as secret as ever.
    Tests: `tests/test_dicebomb.py`, the referee in `tests/test_privacy_hands.py`.
- This proves the deck was not changed after the deal. It does not prove the server did not peek. Say so in the UI.

## Joining
none -> pending -> member, or declined. Host sees name and requested stack, may edit the stack, then approves.
- Same cookie reconnects straight to its seat. Otherwise see Taking your seat back.
- One pending request per cookie, capped per table. Declined people wait before asking again.
- Someone approved mid-hand is dealt in on the next hand. The host role never moves by itself: see The host without a seat.
- A request may carry a short note, and the host sees whether that cookie has played here before, so they know who is asking.
- Names are unique per table, with lookalike letters treated as equal, so nobody can pose as someone already seated.
  A name uses one script, and no invisible or rare look-alike letters.
- After a no that cookie waits 5 minutes, after the second and any later one 30, and nobody is shut out for good; being let in clears it. The page says whether they were declined or removed and when they can ask again, also after a reload. Only that browser is told.
- Two open requests under the same name: at each the host has "Same person" in place of "Decline" (`decline` with `same`). It takes that request away without a wait; the other stays. Before, the no to somebody's second device shut them out.
- A request that is older than 2 minutes shows its age to the host. The host can lock the table to new requests.
- The host may name a co-host, who can approve and decline new people, answer other players' rebuys (never their own, never more than was asked), and nothing else. Only the host can hand an existing seat to a new device. Nobody new is ever approved automatically; for who had a seat tonight see A seat again.
- What is new is told once in each browser, from `static/news.js`, which is written by hand for every update. While the table waits the list comes by itself, in a running game a line at the notices when you
  have nothing to decide. Your turn closes the list, and it is told again later. A small update tells one line that goes by itself after 15 seconds, and nobody who is here for the first time; a big one tells everybody.
  Only the host reads what only the host can set; the others can ask for it with one press, which writes a line in the chat. It stays in the settings as "What's new". The server knows nothing of it.
- The bar at the top: on a phone Hands, Chat and Table, each a picture with its word; on a wide screen the words Copy link, Hands, Chat, Players, Ledger, Games, Settings and, with room for it, Leave. There they are the tabs of the panel, which has
  no second row of them. "Table" opens the panel at Players and has a mark for open requests, as the tabs do. On top of Players, always in the same place: Copy link, Flip, Sit out, Leave. The table log is a line at the foot of the ledger.
- The settings have two parts, "You" and "Host". Only the host and co-host have the second, each with what they may do: a co-host finds requests and flips there, nothing of the host's. For the host the settings open at Host. Everybody else has only their
  own; the server refuses the rest whatever the page shows. Who may pause while the host is away finds that on top of "You".
- Only the host switches things on and off for the table, and the server refuses everybody else, the co-host too. What is off is nowhere on the page, and a message sent by hand is refused. The host's part starts with two short choices, the games
  (Hold'em, PLO, Mixed games) and the table (Normal, Home game): six kinds, `poker/presets.py`. One sheet says what a press would change, then it is done. Normal is just poker, mixed games go round in order (Hold'em, Crazy Pineapple, PLO, Omaha Hi-Lo). A home game has flips, red or black, open-face beside
  the game, peeling, the roll and paying to see, and with mixed games dealer's choice, bombs, double boards and the bank too: with one game there is nothing to pick. A kind sets what is on and a first list of games, never blinds, amounts, credit or time, and it may end what costs money in every hand (stand-up, squid, bounty card, hot streak) but never starts it.
- Which kind a table is goes by what is on and is never stored. Only Hold'em or only PLO is that; any other list is Mixed games, and stays when the host goes from Normal to Home game. Anything put together by hand reads "Custom" beside the two, and one press on either goes back. Another choice of games keeps what was set by hand, but for what needs more than one game.
  A new table starts as this browser made the last one, the first as mixed games at a home game; tables from before keep what they have. "All games" is the first of the lists in Games tonight, and a word in Advanced where a table is made.
- Only the lines that count at this table are there: always Blinds, Buy-in and Time to act, then the games if there is something to choose, then what is on, or what makes it Custom (`relevant` in `static/lines.js`). Nothing that is on is hidden, but for what every table has unless the host says no: run it twice, showing cards to who folded, emotes, watching.
  A line stays until the settings are closed, so a switch does not go away under the finger. "Advanced" has everything at every kind; while it is open the lines are in their places there.
- Each line says what it is set to. A switch and the usual blinds count at once, any other line opens a page with its own Save. A page sends only what was changed on it, so two pages of the host's never undo each other. What starts with the next hand
  is shown already, and marked, from `next_settings`, which only the host is sent.
- What costs chips outside the pot has one page, Extras. "Advanced" starts with Games tonight and Extras, and then has groups: Chips, The deal, The bank, Open-face, Craps, All in and showdown, Table and people. A new setting goes into one of them, at most seven to a group.
- A line that the way of picking the next game leaves no room for (bomb pots, dice bombs, double board, the bank) stays in its place under Advanced, grey, and says what it needs. The name of the game leads the host to the blinds, a line under Extras in Games to its own setting, and Back leads to where one was.
- The host's box at a seat ends in "Manage" and the name: Players, with that person's line open. There "Chips" adds (first) or sets the stack (second), and the line shows what waits for the end of the hand.
- What is on is said to everybody: under the game's name when it costs chips outside the pot, and in full under Games, with what each costs and the most one can lose. When the host changes any of it, or the blinds, everybody else gets one notice (`news`), which also says that it starts with the next hand.
- **The host without a seat.** Whoever is host stays host until they press "Make host" for somebody else, a player or somebody who watches: not by leaving the seat, closing the page, running out of time or chips, or a restart. Who gives up the seat to watch keeps
  all the host's tools, and sees what a watcher sees plus what the tools need (requests, rebuys, the ledger, next settings); never a card. Who leaves the table altogether is kept as a watcher who is not there, does not count against the 10 and keeps their name.
  They are host again at once in the same browser, or by name and PIN, which they can set while watching too. While such a host is gone (at once after "Leave", after 5 minutes without a connection) the co-host, or else whoever has sat here longest and is connected, may answer who asks for a seat or
  chips and let a game go on that was stopped, and nothing more: no settings, no pause, no last round taken back, no chips or removing, and they are not shown as host. It ends when the host is back. While the host watches the table stays, also when nobody has a seat; when they leave too it closes.
- **A day without the host.** Without that browser and a PIN a host can never come back. When they have not been here for 24 hours in a row, a restart not counting, the co-host, or else whoever has sat here longest and is connected, finds "Take over as host" in the settings and is
  asked once more. It never happens by itself, nor sooner, nor while the host was here since; the log tells it. The old host keeps their seat or their place as a watcher, and gets the role back only from the new one. Not at practice tables.
- "Leave" and "Leave the seat and watch" in the middle of a hand count when it is over: they play it, everybody sees how it ended, then the seat opens up. Until then it says "Last hand" at the seat, and "Stay" takes it back. "Leave now and fold" is there for who must go.
- **A seat again without asking.** Who had a seat, got up by themselves (to leave or to watch) and comes back in the same browser within 12 hours has the seat with one press, if one is free: their old one, or the first. The host let them in once, so this is no new yes: they come
  with exactly the chips they left with, or with none if they left with none, on the same line of the ledger, and with the credit line the host had given them. It works at a locked table too. Asked as always: another browser (also after a move by link), other chips,
  who was removed, declined or told by the host to buy in new, and after the 12 hours. The door says it only to that browser (`seat`).
  With no seat free, or only one that is kept for somebody in line, the same press puts them on the wait list, behind who stands there: the seat they gave up is open to all. The host without a seat goes the same way, but may put themselves in front.
- Host away 5 minutes with no co-host: play continues, the longest-seated player may pause and resume, requests wait. This is for a host who has a seat.

### Watching
- Who opens the link picks Play or Watch. To watch takes a name and the host's yes, by the same request, limits and refusals as a seat. It works at a full table too. At most 10 watch;
  when it is full, who has been offline longest makes room.
- They see the table as from outside: board, bets, stacks, names, hands that are open to all, chat and the table log. They have the ledger to look at: name, bought in, chips and net of each line, as the players see it, without what came from a bankroll; a line of their own from before says "(you)". Who waits at the door, was refused or is a stranger gets none of it. They have no seat, chips or clock, nobody waits for them, and nothing asks for their attention.
- They may chat (marked as watching), stop watching, move to another device by link, and ask for a seat, which the host approves as always. Until then they go on watching, and a no leaves them watching.
  No throws: these fly from seat to seat. No PIN: who lost the cookie asks again.
- A player may give up the seat and watch, with one press and no new yes, for the host has let them in once. The seat opens up as if they had left, in the middle of a hand when that is over, and their ledger line stays. With a seat again they go on
  with the same line.
- Everybody sees how many watch, and who, under Players. The table log says who comes and goes. The host may remove one: they are out at once, and may ask again after 5 minutes.
- Host setting `watch`, on for every table, also for those from before there was one. Off: nobody can ask to, and who is watching is sent away, between hands like every setting.
- A locked table takes no new requests to watch either: a lock means nobody new. Who is inside already may still change between seat and watching, with the host's yes for a seat.
- A name is taken for as long as its watcher is connected; nobody can pose as one of them.
- Reload, a restart and an update keep them watching. Only the host keeps a table alive by watching: else it closes when the last player leaves, and an idle one expires as if they were not there. No watching at practice tables.
- Playing in one browser and watching in another, or a watcher telling a player things, gives nothing: all a watcher is sent is on every player's page at the same moment. That is why the host need not worry whom they let watch, and why rule 21
  must never get an exception. The host who watches is none: they get what the tools need, not a card. Whatever is ever shown to some players only does not go into `public_view`.

### The wait list
- The table is full, and the host says yes to somebody: they stand in line, and watch meanwhile. For who watches the button says "Join the wait list". Who only has the link is not told that the table is full, and asks as always. If nobody may watch, or 10 do already, they wait on the page they asked from.
- A seat opens: whoever is first hears the turn sound and is asked, "Sit down" or "Pass", for 45 seconds. The seat is kept for them. Yes: they sit there from the next hand with the chips and credit line that the host agreed to, and nobody is asked again. With two free seats two are asked.
- "Pass" keeps the place: they are asked again when another seat opens. No answer: one place back, and the second time off the list. When everybody has passed, the seat is for whoever comes.
- Nobody new overtakes: a free seat is for the line first, also when the host approves somebody. Who left and comes back stands in line like others, without asking again if they need nobody's yes, and comes back with their chips. Who is only away, offline or on another device has their seat, and the line has no claim on it.
- Everybody sees the line under Players. Host and co-host can move somebody to the front or take them off, which is a no like any other: they may ask again after 5 minutes. They see names, not what was asked for.
- Who waits can get off the list at any time. Leaving, or being removed, does it too; losing the connection or the place among those who watch does not. At most 10 stand in line, and a name in it is taken.
- Nobody is asked once the last round is over or the game is being ended. The list ends with the game.
- A restart keeps the line, and who was being asked is asked anew for 45 seconds. An older version of the server does not know the line: it loads the table, and who waited asks again.

### Taking your seat back
Must take seconds. All three routes keep seat, chips, cards and host role, and sign out the old device.
1. **Still have the old device:** "Move to another device" shows a QR code and link. 256-bit secret in the URL fragment (never
   sent in a request line), stored hashed, works once, for 2 minutes. No approval; works mid-hand.
   How the page is set up goes along (static/prefs.js names every key; seats at other tables never). The server holds it in memory for the move, unread, and never stores or logs it. The new page takes only keys and values it knows.
2. **Lost cookies or phone:** "I already have a seat", then your name and your PIN. Each player sets a 6 digit PIN when
   asking for a seat or where a table is made, or later from their seat, under Settings. Nobody has to, the host neither: Start on the start page asks for nothing. No approval; works mid-hand.
   Changing a PIN takes the old one, or an unlocked phone lying about would be enough to take a seat for good. A wrong old PIN counts against the same 5 tries as one from outside.
   PIN is stored with scrypt and a per-person salt. 5 wrong tries lock that PIN for an hour or until the host clears it; also limited per IP.
   Wrong name, wrong PIN, no PIN and locked all give the same answer in the same time.
3. **No PIN:** the same form with the PIN left empty (`request` with `back`). The request goes to the host as "Maya wants their seat back", one tap to approve (`approve` with `replaces`).
   If the old device is connected it is asked "Is this you?" and can refuse; no answer in 30s lets the host's approval stand.
   Takes effect between hands, so a wrong approval never exposes live cards.
   Who asks gets the same answer whether anybody here has that name or not, and the page says so little too: it tells what was asked, not what the host sees. Only host and co-host read that nobody here has that name.
   A locked table takes no such request either; a PIN and a move link still work there.
The page keeps in the browser's own storage, for the last 12 tables: the link's code, the table's title, the person's own name, what they asked for, and what they were told when they left. Never a PIN, a cookie or anything of others.
It also keeps the settings and the buy-in of the last table it made or hosted, so that Start begins the next one with them in one press. Never the PIN: a table made that way has a host without one.
Their seat comes back in the same browser or with "Move to another device". Without both, somebody at the table takes over after 24 hours (see "A day without the host"). They can set a PIN in the settings at any time.
With it the start page asks the server about those tables and offers "Back to your seat" where this cookie still has it. Only a browser with a place at a table is told more than any link tells: the names there, the game and the blinds, which it would see from its seat, never chips or cards.
When a table is closed only its code (which opens nothing any more), its title and the own name are left, and since when.
- **Your hands after leaving** (`static/myhands.js`). The hand history is kept in the browser and nowhere else; the server has the last 10 hands of a table and no more. So who left, was removed, signed out by another device, or comes back to the link when the table is
  closed finds "Your 212 hands" below the buttons of that page: the same history, with filters, replay, export and Delete all. It needs no PIN, no seat and no connection, and the server is neither asked nor told. It is there only in the browser they played in, only if it still has hands of that table,
  and not on pages that go on by themselves (waiting for the host, in line). A practice table counts too. On the start page one line stands for the last table that closed, for 30 days, never for a practice table; a game that was ended is there anyway, and its page has the button.
  - It holds what was on their page and nothing newer: a hand that went on without them ends where they left, "The end was not seen". Whoever uses that browser later can read it, as before from the seat; Delete all removes it, and deleted hands do not come back from the server's list when they sit down again.
  - Room: 1,000 hands for each table and 2.5 million characters for all. An evening of 280 hands with five and six cards takes about 0.68 million, so more than three fit. Beyond that the oldest hands of other tables go, when a table is opened to play, never by reading.
  - Tests: `tests/test_myhands.py`, `tools/check_myhands.py`.
The table sees "Maya moved to a new device" in the log, so a takeover is never silent. Never list player names to someone
who is not a member.

## Play rules
- After a hand the table waits as long as the page needs to show the end, and then a rest that goes by the pot, never by what only the winner knows. No setting:
  | The pot | the rest |
  |---|---|
  | under 15 big blinds | 1.6 seconds, so a pot nobody wanted is over after about 3 |
  | from 15 | 2.1 |
  | from 60, or from 20 if it took half of somebody's stack | 4.5, but it never stretches the whole wait past 14 |

  Cards somebody shows then, and a rabbit hunt, are seen for 3 seconds at least. With a bounty card every fold leaves 5 seconds to show. Who is broke has 10 seconds on top to ask for chips, the host 15 for the answer.
- Time to act: host setting `act_seconds`, 5 to 600, default 30, or no limit. Then a time bank runs: `bank_seconds`, 0 to 600, default 60. Only seconds used come off; an
  empty one is full again after `bank_hands` hands dealt to the player, 2 to 200, default 20, in equal steps. Not while sitting out or away. Everyone sees every bank.
  Without a limit nobody who is there is folded by time; who is disconnected or sitting out has 30 seconds.
- On expiry: check if free, else fold; stand pat on a draw. Disconnected plays the same timer, no longer
  and no shorter. Who runs out of time while disconnected is sat out, and sits in again by coming back.
  Who runs out of time is away from the next hand, and has 5 seconds for each later turn in this one, until they act or say they are back. Two dealer's choices missed
  in a row, with nothing done in between, put them away as well, after the hand they are dealt.
- 8-game order: 2-7 Triple Draw, Limit Hold'em, Omaha 8, Razz, Stud, Stud 8, No Limit Hold'em, PLO. Host may choose a subset, Crazy Pineapple, PLO with 5 or 6 cards, Simultaneous Omaha Hold'em, SOHE Omahabac, SOHE Omahajack, SOHE Drawmaha, SOHE Drawmabacc, Auction, Crayfish, Tic Tac Tomaha, Tic Tac Tesseract, Drawmaha, Drawmaha 49, Omahabac, Omahajack, Drawmabacc, Drawmajack, Tic Tac Drawmabacc and Omaha 49 Pass.
- Crazy Pineapple: three cards, no limit, betting before and on the flop as in Hold'em. Then everybody still in, also all in, throws one card away face down and gets none back; then turn, river
  and showdown with the two cards left. Everybody does it at the same time, each on their own clock, as in Omaha 49 Pass: nobody learns anything from the order, so nobody waits for a turn. The hand goes on
  as soon as the last one has chosen. Until then the others see only who is ready, and even your own card stays where it is; what is done can be taken back as long as somebody else still has to choose, with a tap on your cards (see Omaha 49 Pass). The card is as private as a folded hand. All-in hands
  open after the last discard. Out of time or gone: the card goes without which the other two make the best hand with the flop, of equal ones the lowest.
- Double board, host setting `double`, off or on: every game but Tic Tac Tesseract. Two squares of nine lie side by side, on a phone too, and are called left and right. With dealer's choice whoever picks the game switches it on, also ahead of time, for as long as a bomb: that hand, or once around with the game; with a fixed rotation it is on in
  every hand of the games that can. Two boards lie one above the other from the flop on, dealt together street by street. Every part of a pot that needs the board is halved between them, the odd chip to the top one;
  the five cards you hold in the Drawmaha games stay one part. Never run twice on top of that, whatever the host's setting. Goes with a bomb pot, and with a flip when whoever starts it says so. Rabbit hunting shows the rest of both.
- Simultaneous Omaha Hold'em, short SOHE: six cards, pot limit. After the first betting round, before the flop, everybody still in, also all in, splits them face down: two for Hold'em, four for Omaha.
  It goes like the discard above, at the same time. Then flop, turn, river, one board. Half the pot for the best Hold'em hand, the best five of the two cards and the board; half for the
  best Omaha hand, exactly two of the four. The odd chip goes to the Omaha half. Others see that somebody has split, never how, until those cards are shown: then the two for Hold'em lie first, a little
  apart. All-in hands open after the last split. Out of time or gone: the highest pair is for Hold'em, or else the two highest cards. Seven players at most.
- SOHE with seven cards: pot limit, split at the same moment and as secretly, always two for Hold'em and five that are a whole hand of another game, with its parts and its draw. SOHE Omahabac, SOHE Omahajack
  and SOHE Drawmaha have three equal parts, SOHE Drawmabacc four: Hold'em, and then what the five would play for in their own game, by its rules (who is bust, nobody has a hand). The odd chips go to
  Omaha, then Hold'em, then the others. The draw of the last two comes after the flop betting, as in Drawmaha, to the five only: the two for Hold'em stay. Out of time: the split as in SOHE, in the draw
  nothing is thrown away. In the menu all five are one entry, SOHE, and then with what; a random game draws the entry first. Six players at most.
- Cards in these: seven each and five on the board leave 10 with six players, so without a draw the deck is never short: SOHE Omahabac and SOHE Omahajack may have a double board and may be run twice. With the draw it
  can run out from four players on, if they throw away nearly everything (in Drawmaha from five): 21 cards are left after the flop with four players, 14 with five, 7 with six. Then folded cards and
  the discards of the others are shuffled back in, and nobody can get back what they threw away: with six players there are always seven cards that are neither held nor one's own discards, and nobody
  needs more than five. They may be run twice. No double board: a second flop would leave only four such cards.
- Auction, with Hold'em (no limit) or Omaha (pot limit): everybody is dealt all cards but one, so one in Hold'em and three in Omaha. In the middle lie open cards, one for each player and one more.
  After the blinds and before the first bet everybody bids once, at the same time and in secret, from nothing to ten big blinds, never more than the stack. A bid cannot be changed. When all have bid,
  or after 15 seconds, all bids are shown and all of them go into the pot, also those of the players who lost. The highest bid picks a card first, then the next: one each. Equal bids are drawn by lot by the server, and
  the table is told so. 5 seconds for a pick: the first tap lifts a card and names it on the button, the second one, or the button, takes it, and another card can be lifted until then. A card lifted before your turn is taken when it comes. Out of time, the lifted one is taken; with none lifted, or gone, the server takes the card that goes best with the player's own. When all have picked, the picks stay open for 5 seconds. Then they are
  turned over, and who has what is only in people's heads until the hand is over. The card nobody took is out of the hand.
- After that it is a hand like any other. A bid is no bet: nobody has to match it, it never comes back, and it lies in the main pot, for which everybody plays who is still in, also somebody whose bid was
  all they had. Being all in is no reason not to pick. The time bank does not run in the auction and nobody is sat out for missing it. Bomb pot, double board, straddle and running it twice go with
  it; a flip has no auction, the cards are just dealt. In the menu it is one entry, Auction, and then with what.
- Crayfish: Omaha, four cards, pot limit, exactly two of your own. Bet, all five board cards at once, bet, a die, bet, a second die, bet. A die takes out the board card with its number, counted from the left; a 6 takes none, and neither does a
  number that came before. So three to five cards are left, and the hand is made with three of those. A card that is out stays where it lies, dimmed and with its die on it. With everybody all in the hands open and the server throws one die after the
  other, 1.8 seconds apart from when the page is done with what came before; the page shows everybody's chances before each, over all 36 throws. Never run twice: the board is there already, and one die for everybody is the moment. Double board: one die takes the same place on both.
  Bomb pot, straddle and flip go with it, in a flip both dice are thrown as in an all in. A rabbit hunt shows the dice that did not come, too.
- Irish (`irish`): four cards, pot limit. Bet, flop, bet, then everybody throws two cards away, face down and at the same time, and it goes on as Hold'em: turn, bet, river, bet, best five of the two cards and the board. All that is said of Crazy Pineapple's discard holds for both cards: nobody sees them, not even their owner, once they are gone; who runs out of time or has left keeps the two that make the best hand with the flop. A flip is two cards.
- Omaha Hi-Lo (`plo8`): Big O with four cards. All that is said of Big O holds for it. Until Dec 29 2026 it was one of the games that people put together, `o4-low`: tables, stars, lists, picks, running hands and hand files with that key go on as this game.
- Big O (`bigo`): Pot Limit Omaha with five cards, high and low. Half of every pot is for the best Omaha hand, half for the best low: five different cards, none above an eight, aces low, straights and flushes do not count. Each is exactly two of your own cards and three from the board, not always the same ones.
  If nobody has a low, the best hand takes both halves. An odd chip goes to the high half. No low can be there before the third low card on the board, and the page says nothing of one until then. Run twice, bomb pots, straddle, double board and flips go with it as with PLO5.
- Team PLO (`teamplo`, poker/teams.py): Pot Limit Omaha for teams of two. Partners sit across from each other and get two cards each. Together they are one Omaha hand: exactly two of the four and three from the board, so both from one partner or one from each.
  - Four players (two teams) or six (three). With another number it cannot be picked, and the menu says "4 or 6 players". If somebody sits down or leaves so that it cannot be dealt when it is due, the next game of the list that can be is dealt, or PLO, and the table's log says so.
  - Nobody is sent a card of their partner before the showdown, nor anything made from one: "you have" goes by your own two cards until the others lie open. Partners who chat about their cards cannot be stopped; the rules say that one does not.
  - Who decides: one partner before the flop and on the turn, the other on the flop and the river. What they do counts for both: a fold folds both, a bet of 40 is 40 from each. The buttons say "each". While your partner decides their seat says so, and you have no buttons; on your own streets it says "Partner". In every other pair the one who decides on this street has the mark "Decides".
  - Order: take the players from the left of the button. The first half of them are the ones who decide first, each for the team with whoever sits across. So the team left of the button is first and the button's team is last, on every street. Three teams: small blind, big blind, button.
    Two teams: as heads up, the button's team has the small blind and is first before the flop, last after it. Each partner posts the whole blind. The button moves one seat a hand, so in an orbit everybody has every place, and the first and the second decision, equally often.
  - Money: each has their own stack, puts in half of every bet and gets half of what the team wins. A team can bet up to twice the shorter partner's stack; what the other one has beyond that stays out of the hand. All chips are counted for one partner and stand for two, so there is never an odd chip between partners.
    Two teams with equal hands share for each partner; an odd chip there goes to both partners of the first team left of the button, as in PLO. The rake is taken for one partner and doubled, so it is even and never above the percentage or the cap.
  - Showdown: both hands of a team open together or not at all. Side pots are between teams. With everybody all in, a seat shows the chance or the EV of its team, the EV for each partner's half.
  - Somebody is away, out of time or leaves in their turn: from there on the partner decides for the rest of the hand, with a clock of their own. When both are gone it is a check, or a fold. Who ran out of time sits out from the next hand, who left gets what is left of their half when it ends.
  - As in PLO: run it twice (both partners are asked, like everybody who is all in), bomb pots, the rabbit hunt, showing your own cards after the hand, the rake.
  - Off in this game: a second board, straddles, roll for it, the slow river, pay to see, showing your cards to somebody who folded. A dice bomb in which the die says how much is a plain bomb pot. It cannot be a flip.
    A hand of it does not count for the bounty card, the hot streak, stand-up and squid: they stand still and go on with the next hand of another game. In dealer's choice "random" draws it only with four or six players.
  - The bots play it. They know no more of their partner's cards than of anybody's.
- Tic Tac Tomaha: four cards, pot limit, nine board cards in a square: bet, four corners, bet, four edges, bet, the centre, bet. A hand is exactly two of your own and the three of one row, column
  or diagonal. Best high hand wins. Never run twice.
- Tic Tac Tesseract, short Tesseract: the same with sixteen board cards, four by four, so that every square of three by three in it is a Tic Tac Tomaha board. Bet, four corners, bet, the eight along the sides,
  bet, the four in the middle, bet. A hand is exactly two of your own and any three neighbours across, down or diagonally: 24 lines, none with a gap. Never run twice, no double board. No card is burned.
- A table that has every game of the version that saved it gets the games of a newer version once, when that starts. What the host takes off after that stays off.
- Split pot games: half to the best Omaha hand, half to the second hand, odd chips to the first parts, side pots layer by layer. Drawmaha (Sviten Special): your own five
  cards after one draw. Omahabac and Omahajack: the three cards your best Omaha hand leaves, as baccarat or blackjack; cards speak, equal values split, and if all are bust the
  Omaha hand takes that part too. Drawmabacc and Drawmajack: Drawmaha in three equal parts, Omaha, the five cards, and the three cards left over.
- Drawmaha 49 (also spelled Dramaha 49): Drawmaha, but the second half goes to the highest total of your own five cards after the draw: ace 1, two to ten their number, pictures 0. Four tens and a nine
  are the most, 49. No qualifier: 0 points is a hand too, and equal totals split. The draw is that of our Drawmaha, not the three cards at most of some rule books.
- Omaha 49 Pass, short Pass 49: five cards, pot limit, the pot in three equal parts: the best Omaha hand, the most points in your own five and the fewest, counted as in Drawmaha 49, so 0 is the best low. The table calls them Omaha, High and Low. No draw: after the betting before the flop
  everybody still in passes three cards, after the flop's betting two, after the turn's one, and before the river's betting none. The numbers are in one place, `PASSES` in poker/games.py; the page has them as `PASS` in table.js.
  - Equal totals share a part. One player can win Omaha and one of the others, which is more than half of the pot; High and Low together only if everybody left has the same total. The points need no board: they count once
    when it is run twice or has two boards, and only the Omaha part is halved. Odd chips go to the first parts.
  - Until version 21 of the hand files there were two parts, Omaha and the most points. Such hands stay in the history as they were; one that was being played at the update is cancelled and all bets go back.
  - To whom: so that nobody always passes to the same neighbour, chance draws a number of places for each hand, from 1 to one less than were dealt in (`secrets`, like the deck), the same for all passes of the hand and for everybody. It counts clockwise among those still in.
    When somebody has folded the same number goes on among those left, round and round without the giver: with `n` left it is `(places - 1) mod (n - 1) + 1`, `seats_over` in poker/games.py. That is never 0, so no card comes straight back, and everybody gets as many as they give. Two players swap.
    Everybody sees the number from the deal on. The button says "Pass 3 to Sam", and until everybody has chosen, "Gets 3" stands at Sam's seat and "Passes you 3" at the seat whose cards come to you; if that is the same seat, "Swap 3". When they arrive the words on the table are "3 from Priya", then what you passed to whom. All of it follows from the number and from who is still in; who watches or has folded sees none of it. It is stored with the hand; a hand without it has 1. A version from before it cancels a hand in which cards went further, and gives the bets back.
  - Exactly that many. Nobody can pass on what they are just being given. Who is all in passes too. If only one is left nothing is passed.
  - The pass comes first, then the next board card. So it is in Anaconda, where cards are passed as soon as the betting is over and everybody bets on what they got, and in the passing games with shared cards.
  - Everybody chooses at the same time, each with their own time and time bank, and the cards go together when the last one has chosen. Until then the others see that you are ready, and no more. No message, counter or order says which cards.
  - When a fold since the last pass changes who gets your cards, you are told once, when the next pass begins: "Leo folded, you pass to Priya".
  - Taking it back (the passes, the discards of Pineapple and Irish, the split in SOHE): a tap on your own cards, while somebody else still has to choose and only in the time you had anyway. The cards are marked as they were and the
    button is there again. The others see that you are still choosing, as before you had, and nothing else; the game log has that it happened, not the cards. Your clock goes on as if you had not chosen, the time bank too. Nobody chosen for by the
    clock can take that back, nor the last one to choose. If your time then runs out, what you had chosen first counts.
  - Out of time, away or gone: the server passes cards drawn by chance. Any rule for choosing them would tell the neighbour something about the hand.
  - You know what you passed and what you were given, and to and from whom; it is in your own hand history. Nobody else is told, also not who watches, who was shown somebody's cards or the logs. At the showdown only the final hands open.
  - All-in hands stay closed until the last pass, and running it twice is asked after it. In a flip nothing is passed. Eight players at most.
- The short name of Tic Tac Drawmabacc is Tic Tac Draw Bacc: without the draw in it nobody expected one. On a phone two squares leave no room for the parts, so the call at the deal says them: "Omaha + Draw + Bacc".
- Tic Tac Drawmabacc: Drawmabacc on the square. Five cards, pot limit: bet, four corners, bet, the draw, four edges, bet, the centre, bet. A third each for the best two cards with one line, the five cards
  held, and baccarat with the three cards that line hand leaves. Nobody can be bust. Never run twice, six players at most.
- Draw in these five games: once, after the betting on the flop or the corners, in turn from the left of the button, also all in. A single card may be taken open: keep it, or refuse it for a final one
  face down. All-in hands stay closed until the last draw, and running it twice is asked after it. Out of time: stand pat, keep the open card. Six players at most.
- An action the server read before the deadline counts, even if the table was busy and got to it later.
- Others see someone as away after 5 seconds without a connection.
- Run it twice: when players are all in with board cards to come, everyone still in the hand is asked, 10 seconds from when the hands lie open. All must say twice, and the first "once" ends the question. Each player can say ahead
  "Always once" or "Always twice"; the table keeps that and uses it also while their page is closed, and with twice from everybody nobody is asked. The rest of the board
  is dealt twice from the same deck in order: all of run 1, then all of run 2, no reshuffle. Each pot is halved, odd chip to run 1. Host setting `run_twice`: `ask` or `off`.
- Settle up: the ledger, sorted by net, says who pays whom so that everybody ends at 0, up to the last hand played. The page works it out from the ledger and the payments below.
- Payments: who already paid whom, any amount, at any time from the first seat on, also after the end, and between any two lines of the ledger, "the rake" too. A tick at a line of Settle up is a payment of that amount; "Add a payment" is for any other.
  - They change nothing in the ledger: what somebody won or lost stands. Only Settle up counts them. A payment comes off its own line and the others stay as they were told; one that fits no line, or is larger, makes the lines anew. Who paid too much gets it back.
  - The payer, the receiver, the host and the co-host may write one down and take it back, each also what another wrote. It counts at once. Nobody has to confirm, but everybody who sees the ledger sees it in Settle up with who wrote it down, and the table log tells both, writing and taking back. Who only watches, or has left, reads them and asks one of those four.
  - If both write down the same one at the same moment, the second is told to look again. At most 60. Not at practice tables.
  - They belong to ledger lines, not names: joined with "Same person as…" they go along (what one then paid oneself counts for nothing), and come back when the lines are taken apart. Kept over a restart, a new end and opening again; in the copied ledger and results. A table that goes back to an older version keeps them only as ticks of a game that is over.
- The end of a hand: the winner's best five come to the middle with the name of the hand and go back, one part, board or side pot after the other; then everybody who put chips in sees won minus put in
  until the next deal (an uncalled bet is neither). Small marks at the plate say which parts you got. On the square a line goes through the winning three. Without motion the cards are only lit.
- The line under your cards in the Tic Tac games says what you are sure of: with one card to come the worst that can still happen, after the corners what any two cards of a line already make.
- Your own best line on the square is lit, quietly, from the first line that is complete until the hand is over; on two squares one in each. Your own two cards too, on two squares only when both take the same. Not after a fold.
- EV: when every hand still in lies open and board cards are to come, each player's plate shows the chips they get back on average, over all parts of a split pot, each side pot they are in, and both boards.
  The browser works it out (`static/chances.js`) from the open cards alone: every board from the flop on, 20,000 sampled ones before it. Cards refused in an open draw are out of the deck.
  Never from the server or the deck. In the draw games nothing is shown before the last draw: the hands are still closed, and what somebody would throw away is their own decision.
- Flip: anybody names an amount, any that one connected player has, 15 seconds to say yes, from when the end of the hand has been shown and the buttons are there. Nobody is in without their own yes; sitting out does not matter. Everyone in puts
  in that much, or all they have if it is less (side pots; what nobody can match stays with its owner), the game of the hand before (or the last one chosen; PLO in place of a game in which people split, bid, draw or pass, for a flip would leave that to chance, and of a game for teams), hands face up, no betting and no draw (Crazy Pineapple: two cards each; Simultaneous Omaha Hold'em: the first two of six are for Hold'em), one board or two, ties split. A real hand: sealed deck, ledger, history, game log. In a
  hand file it is a hand whose ante is everyone's whole stack. The button, blinds and rotation do not move. Works while paused.
  - The host's or co-host's needs two who say yes. Anybody else's is a proposal: more than half of those who are asked (connected, with the chips) must say yes, else there is none. One question, one tap: yes means "do it" and "I'm in".
    The host's or co-host's yes is enough in place of the majority, and they can approve it without being in it. Then two who say yes are enough.
    Proposing is the proposer's own yes, so they need chips. Who said no, or nothing, is not in it even if the majority wins.
  - Everybody sees who proposes it, the amount, who is in and how many are needed, never who said no while it is open. It ends early once all have answered or no majority is left. Who goes away is not counted; if the proposer leaves the table it is off.
  - Or for somebody's whole stack, picked in the same dialog or at their seat. The server keeps who. The number is what they have when everybody is asked, after the hand that runs; it is in the question, and only a yes to it counts, also from who proposed it.
    If it would take more from somebody than when they said yes, they are asked again. That holds for a plain amount too, after a rebuy. In the dialog your own stack is chosen first when you propose.
    That person is asked like the others. Without them it goes on for the same amount. If they have left or have no chips when it is time to ask, there is no flip and a line says why.
  - Who starts it may pick the game: any on the table's list, never a bank game, or Random, which the server draws when it is dealt. What comes without a choice is first and preselected. It is in the question and the log.
    Nothing after it changes: not the next game, the choice, once around or the button. At most as many can be in as the game has cards for, who says yes first is in; with six seats that is everybody in every game. Draws, splits and discards stay as above: a game with those is only flipped when somebody picked it, or a random one.
  - On two boards, if who starts it presses "Double board" in the dialog. Off each time, and there only when the game can (not Tic Tac Tesseract, SOHE Drawmaha and SOHE Drawmabacc, and no game with two boards of its own: that is flipped on one). Half of every pot, side pots too, on each board, as in any hand with two.
    It does not ask for the host's setting `double`, which is about the hands that everybody is dealt: in a flip is only who said yes, and the question names the game and "double board". So do the log, the hand and its file. Random is then drawn from the games that can. If the host has taken all of those off the list, there is no flip and a line says why.
  - Flip again: the same amount in the same game, on as many boards, one press. The first line of the dialog, and a button from when it is said who won the flip until the next hand. For the host and co-host, and without waiting for an orbit for everybody who was in it (`you.flip_again`): it is a proposal like any other, so more than half, or the host, must say yes, and nobody is in without a new yes.
    At most 3 flips in a row, the host's counted too (`FLIPS`): enough to get even or not, and never as many as the hands of an orbit. Asked again in vain, or with the next hand, it is over and the orbit below holds. Only while the host has flips on.
  - The host and co-host can let somebody's proposal go on without its majority: "Let them flip" (3), beside the two answers, is their own no as well. Who of them has no chips or only watches has it beside "Call it off" (2). Not once it is approved, or for their own.
  - One at a time. The proposer can take it back, the host and co-host can call it off. After any flip, and after a proposal that came to nothing or was taken back, nobody else can propose one until the table has played an orbit: as many hands as people were dealt in, at least 3.
    It is one count for the table, so people can't take turns. Rounds with a bank count, flips don't, and a hand that runs when a proposal is taken back does. The host and co-host never wait. The Flip button says it, "Flip in 4 hands", and why when it is tapped.
- Outs: with every hand still in open and one card due next, a button "Outs" (O) lists the cards that win, split or lose each part of the pot if they come next, for you or for whoever could pass you; with three others or more, all the cards that
  beat you as one list. It counts the next card only: on the flop "on the turn", and "needs both cards" where only two in a row help. In the biggest pot you are in. Run twice: for the board being dealt. Shut at first, then as this browser left it.
  On the squares of Tic Tac only for the centre, as before it several cards come at once; not in Tic Tac Tesseract, nor for a part that no board card changes.
- River peel: everybody all in, one board dealt once, the last card due, and that card can still change who gets what and give one hand the whole of the biggest pot. Then anybody in the hand may take the card (button, Z, or always, in Settings)
  and bend it up from any edge, while the table looks on. Let go and it sinks back; past two thirds, with a tap, or after 8 seconds it turns over. The button stands in the pause that is there before every such river, so nobody waits when nobody
  wants it. Host setting `peel`: `big` (from 60 big blinds in the pot, the start), `any` or `off`. In games with one river on a board of five; not in SOHE, on squares, two boards, run twice, or in flips. A river that is peeled has no roll: a roll needs a bet on the river.
- The roll: on the river, facing a bet, when a call or a fold ends the hand, that player may roll for it: 5 to 95 percent call, the rest fold. Nobody is asked: the host setting `roll` allows it for the
  whole table. All hands still in are opened for everybody, the server rolls 1 to 100 with `secrets` and plays the result, in one stored step: no backing out, no second roll, no raises. The page shows the
  hands first and the number after them. The next deal waits until the page has shown it (`next_hand_at` in API.md). Host setting `roll`: `ask`, which means on, or `off`.
- Bomb pots, host setting `bomb`: 0, or 1 to 50 big blinds. With dealer's choice the chooser also says bomb or no bomb, for that one hand; with random games the host says when, see there. Everyone dealt in antes that much, or all
  they have with side pots as usual; no blinds, no betting before the flop, then normal betting from the left of the button. The Drawmaha games draw and running it twice as always.
- Dice bombs, host setting `bomb_dice`, off by default: on offer then beside the ordinary bomb pots, wherever a bomb can be picked, and half of those that chance draws. Everybody's die is thrown at once. `both`: so many big blinds you put in, so many cards you get. `pay`: only the chips, in the
  game that was picked. `cards`: only the cards, and everybody puts in the size of the bomb. With cards by number it is always No Limit Hold'em, one board or two, best five of all your cards and the board. Nobody has to match
  a bigger number, and all who are in play for everything. Too few chips for your number: you win from each at most what you put in, or one chip would play for six big blinds of everybody. Goes with running it twice and the roll; no straddle, no flip.
- Straddle, host setting `straddle`, off or on. The player left of the big blind puts in twice as much before the cards and acts last before the flop. Said ahead with one switch, "Straddle when I can", so it never holds
  up the deal, and seen by nobody else until then. Not with two players, in a bomb pot or a flip, while disconnected, or without chips left after it. The first raise is to at least twice the straddle.
- Side games, host settings, each off or an amount. Seated people see those that are played on arrival, when they change and in the rules. Who asks for a seat is told their cost (privacy rule 3). Flips never count.
  - Bounty card, `bounty_card`: before each hand one card is named (privacy rule 23). It stays in the deck. Who has it among their cards at the end gets, from everybody else dealt in, the part of the amount that they won of all pots together,
    rounded down: a third of the pot, a third of the amount; both boards, runs and side pots count. Thrown away in a draw or a discard it is gone. It must be seen: after a fold only the winner is told, and has until the next deal to show it. By simulation the holder wins something 4 times
    in 100 hands in Hold'em, 8 in Omaha and Tic Tac, 12 to 16 in the Drawmaha games, with 3 to 5 players. For whole pots only it would be 2 to 3 on two boards of Hold'em and 4 to 7 in the split games.
  - Hot streak, `hot_streak`: the third hand in a row won by one player pays them the amount from everybody else dealt in, the fourth twice, the fifth three times, without end. A hand is won with more than half of the main pot, over all its
    parts, boards and runs. It is about hands in a row: the first hand its holder is dealt in and gets nothing of ends it, whoever won, also when others share the pot and nobody wins the hand. So does somebody else who wins the hand, with a new streak of their own.
    With a part of a pot in a hand nobody won (a chop, a third, a side pot) it neither grows nor ends. By simulation, with everybody in to the end, it pays 4 times in 100 hands of Hold'em with five players, 5 with four and 10 with three; on two boards and in Drawmaha, where nobody wins most hands, 0.1, 0.3 and 2.
    A hand in which everybody folds counts: most streaks have at most one of those. A hand its holder is not dealt in ends it only if somebody wins it. Flips and rounds with a bank do not count. Leaving ends it; a restart does not.
    From two wins on the seat has a flame with the number, what the next win costs whoever looks ("3rd costs you 50"), in the same quiet box as the marks of squid: with an edge of its own people took it for a turn. Below the result it is said once that a streak has begun, who ended one, or that it is over:
    a page that comes later in that hand still says that it has begun, but not who ended one. `tools/check_streak.py` checks it. A tap on the flame says how a hand is won and when the streak ends.
  - These two are paid from the stack at once, first the card, then the streak; what somebody has not in front of them comes from their bankroll (see Debts).
  - Stand-up, `side` `stand`: everybody in the round starts standing, who wins the biggest share of the main pot sits down (see below), the last one standing pays each other player in the round. The question before it starts begins with "Win the biggest share of the main pot to sit down."
  - Squid, `side` `squid`: one squid a hand, in every game, for who wins it (see below). Nobody did: it stays, and the next hand is for one more, as far as there are any. A round has `squids` of them, one player can win many, and the table shows how many are left.
    0 is Auto: two more than players when the round starts, and it stays that number. By the hands of bots that is about 5 hands with four players, 8 with six and 10 with eight, and 1.2, 2 and 2.4 pay. A hand won by somebody outside the round leaves the squid where it is. The round ends when all are gone, or when one player alone has none. Everybody without one pays each other player the amount for each of their squids, so the most to lose is number x amount. If everybody has one nobody pays.
  - Stand-up asks who won the biggest share of the main pot, over all its parts, boards and runs together. Side pots do not count, so who is all in for less can sit down too. If some won as much, all of them sit down, unless nobody would be left standing: then nobody does ("A tie, nobody sits down" below the result),
    and if the winner sits already or is not in the round, nobody new does. It is counted in shares, so an odd chip decides nothing. When everybody else folds the last one has the pot. `most_of_main` in poker/table.py, `state.winner.most`.
    By the hands of bots over a mix of split games a round is then about 3.4 hands with four players and 6.3 with six (it was 7 and 17 when it took more than half of the main pot, and would be 6 and 13 if nobody sat down in a tie). In three of ten of those hands two won exactly as much, as half of the pot is on each board or part.
  - For squid and the hot streak a hand is won by who gets more than half of the main pot, over all its parts, boards and runs together. Exactly half is nobody's. Side pots do not count, an uncalled bet goes back and is no pot, and when everybody else
    folds the last one wins. It is counted in shares, not in chips: an odd chip never decides. `hand_winner` in poker/table.py is the one place for this; `state.winner.seat` tells the page. After a hand nobody won the page adds
    "No majority, the squid stays" below the result. "Scoops" in the result means more: every pot, part, board and run. Hands for teams, flips and rounds with a bank count for neither.
  - Everybody says yes first. A side game the host turns on is a question to everybody who sits and plays: what it costs, the most they can lose, "from your stack first, then your bankroll", and how far that can go past their own limit,
    which only they read. In or Not in. It starts with the next deal after all have said yes. No answer is no yes, runs out never, and holds up nothing: the hands go on without the game. The host sees who is not in and who has not said, and can ask those again;
    the others see only that it is not played yet. Who sets it is in, and bots always are. Another kind, amount or number of squids asks everybody anew; nothing else does, so nobody is asked for each round. The bounty card says what one hand can cost at most, the hot streak says that it has no most.
  - Asked is who plays: not who is away, sits out or has no chips. Somebody who comes back or comes new to a game that runs, and has not said, gets no cards until they have. Who asks for a seat is told what is played before and while they wait, and the seat is their yes to exactly that.
  - Not in any more, under Settings, at any time: the round is played to its end and paid, then the game stops for all; the bounty card and the streak stop after the hand. The table hears that not everybody is in, not who.
  - Nobody pays for a side game who has not said yes to exactly its terms (`Table._asks`), and who has pays in full, whatever their own limit is. `tests/test_side_yes.py` works it out from the game log.
  - Nothing is set aside from anybody who stays: stacks are whole and all of them can be bet. A round starts at a deal with three or more; all who are dealt in are in it. Its end is paid from the stack, the rest from the bankroll.
  - Who joins later waits for the next round. Sitting out, away or broke, you keep your place, and pay if you end without a win.
  - Who leaves or is kicked before winning pays the most that anybody could lose in the round, from stack and bankroll, so that leaving is never cheaper than losing. It is kept until the end and then goes to the others, by their squids, or in equal parts in stand-up. If their leaving ends the round nobody else pays. Back in the same seat's name
    and browser before that, they are in the round again. Who has won before leaving neither pays nor gets anything.
  - When the host turns the game off or changes it, its amount or number of squids in the middle of a round, that waits until the round is paid, and starts then: otherwise a host about to lose could get out of it. So does a preset. Everybody is told "After this round", the host sees
    in the settings what waits and what is played until then, and can set it back, also between hands. The question about a new amount comes at once, and a no to it leaves the round alone. A restart changes nothing of this. A round begun before it goes on the same way.
  - A round ends with nobody paying only when it cannot go on: one player is left in it, or the host ends the game for good. What was kept of those who left goes back to them then. A cancelled hand changes nothing. Pausing, sitting people out or only playing games that do not count
    stops no round: it waits, and goes on with the next hand that counts. When the host removes somebody, that is leaving, and paid like it.
  - Chips move only between hands. A round begun by the version that set everybody's top loss aside ends by its own rules: a most of squids for each player, and paid from what was set aside. Its `side_cap` becomes a number of squids with the same most to lose, cap x (players - 1), at most 24. What a stored table was playing goes on without a question.
  - Debts. What somebody owes in a side game, or loses to a bank or as the bank, is always paid in full: from their chips, and the rest from their bankroll, as a buy-in of exactly that much. Nobody is asked, as it is a debt and no
    rebuy, and the credit line does not matter. They are then at 0, broke as after a lost hand. Against a bank their own limit stops it before: a bet, a double or a max bet only goes as far as stack and limit reach, so what was accepted is paid, and a limit cannot be lowered below what a running bet or bank counts on (`limit_in_play`). In a side game
    their yes was to all of it, so it is paid past the limit too. A rebuy that waits comes after the debt.
    `Table._can_pay` says how much somebody can lose, `Table._from_bankroll` takes it.
  - It is told whenever it happens, always in the same blue: before, on the bet or button with the amount; then at the seat, "Bankroll −30", for everybody and until the next hand, with chips that come from outside the table; for
    themselves a line beside their seat that stays until they press it; and in the log, the history and the ledger, where "30 from bankroll" is the part of "Bought in" that came this way. Not shown at the table all the time.
- Rake, host setting `rake`, off by default: a percent of the pot, steps of a half up to 10, and `rake_cap`, the most for one hand (0: no cap). Play chips that leave the game, to nobody.
  - Taken once, when the hand is paid and before anything is split: the percent of all pots together, rounded down to the smallest unit of the table, never over the cap. Each pot gives its share rounded down, the biggest (the first of
    them) the rest. Then boards, runs, halves and winners are cut from what is left, with odd chips as always. So every winner bears a share, and the same hand always gives the same.
  - No flop, no rake: not if the hand ends before the first card of the board. An uncalled bet is no pot, so it is not raked. If all others fold after the flop the pot is raked.
  - Bomb pots are raked like any hand. Never raked: flips, the bounty card, the hot streak, stand-up and squid money, rounds with a bank, tables with bots.
  - Everybody sees it: a line on arrival, the rules, the log when it changes, "Rake" where the pot was after each hand. The results at the seats and the EV of an all-in are after rake.
  - In the ledger it is a line of its own, so the nets sum to 0. Settle up treats it as one more who gets chips, "the rake"; the table agrees on who keeps it.
- The next game, host setting `choice`: `off` (the games in their order, `rotate_every` hands each), `random`, or dealer's choice, `hand` or `orbit`.
- Random games, `choice` `random`: nobody picks and nobody is asked. The server draws a game for the table every `rotate_every` hands; the page starts that at 1, a new game for every hand. The draw is the one below, against the game of
  the last hand in place of what one person had last. Only games of the table's list that those dealt in have cards for: if the one drawn does not fit any more when the cards come, another is drawn. It is told as a random game somebody picked is, 1.2 seconds
  before the deal or with it, without a name; with only one game to draw from nothing is said. No rounds with a bank. A change counts from the next hand,
  which has a new game. Picks people made ahead are kept, used only if dealer's choice comes back, and only their owner ever sees them. A flip draws nothing. A restart after the draw keeps the game.
- What is drawn, host setting `draw`, one list of four: only the game (the default: one board, no bombs), full random (also a bomb 1 time in 5 and two boards 1 time in 4 where the game can), only bombs, only double board bombs. The page says the chances. Bombs have the
  size of `bomb`. If no game of the list can have two boards, or no size is set, the server refuses the setting and the page says why at the list: nothing else is dealt in its place. What was drawn stays as long as its game, and is told with it: "Random game: Drawmabacc, double board, bomb pot".
- Dealer's choice: before every hand, or once per round of the button, the player who gets the button picks one of the
  table's games. Host setting `pick_seconds`, 10 to 300, default 30, or no limit, counted from 2.5 seconds after the end of the hand before has been shown, when the question comes; no choice, or away: what they had pressed in the menu is dealt, and with nothing pressed the last game goes on. What is pressed only the server knows until the deal; a bank or open-face is never opened by the clock. Without a limit too who is away or disconnected holds up nothing: it goes on at once. The game stays until the next choice. It holds up only
  the deal. Who leaves or sits out while choosing passes it on. A flip neither uses up a choice nor moves the button. Everybody sees who is choosing and what came of it.
- A random game can be picked wherever a game is, also every time. The server draws it with `secrets`: first an entry of the menu, see the next point, then the number of cards if it has several. Only from games on the
  table's list that those dealt in have cards for, never a round with a bank, and never what the same person had last, by choice or by chance, while there is something else (Omaha counts as one, whatever the number).
  Bomb and double board are the person's own choice; a game that cannot have two boards is dealt with one. Nobody knows the game before it is drawn, 1.2 seconds before the deal (`DRAW`), or with the deal if the end of the hand
  before still needs that time or the choice came late. The page lets the names run by for about a second. Nothing waits for it. Until then only the person knows that it will be a random one, and can change it. With once around it is drawn once.
- What comes at random (`draw_game`, `poker/taste.py`), the same for the whole table, one person's random pick and a random flip: about 4 in 5 what this table likes, 1 in 5 one of the other games that are on, all of those alike.
  With only a few others they share less, so that none of them comes more often than what people like, and more with only one game that people like. So a game nobody picks still comes as long as it is on.
  What a table likes is what people chose: with dealer's choice, for a flip, and what the host puts on the list (several at once share one choice). Never what was drawn, what went on because nobody chose, or what a bot chose, or the first games
  would win for ever. A choice counts half after 30 hands of dealer's choice; while chance picks for everybody nobody chooses, and nothing fades. Hold'em, Omaha and Drawmaha start with one choice, Pineapple, SOHE and Tic Tac with half of one. A game with four times the weight comes twice as often.
  The host's switch `even`, "All games equally often" (off), makes every entry as likely as any other. The weights are stored with the table and are never sent to anybody. The draw knows no cards.
- Small on phones: the square with the draw (`tictacbacc`) and every double board are crowded on a phone (`CROWDED` in static/panel.js, decided from pictures at 360x560). While somebody plays on one, the host's list of games and the question to the
  button mark them, with a short line once one is chosen: "Small on 2 phones" for the host and co-host, "Small on phones" for anybody else. Nothing is held back, and the person on the phone is told nothing.
- Rounds with a bank cannot be picked ahead. Where the table has them (`house`), the dialog for picking ahead says so in one line, and pressing it goes back to "Ask me".
- Where a game is picked (the question, picking ahead, the host's list) games that differ only in the number of cards are one entry, "Omaha", and then 4, 5 or 6, those this table has. The page remembers the
  last number, so one press is enough. Its key again, or the arrows, take the next number. `static/families.js` lists the families; everywhere else each game has its own name.
- Throwing things: tap somebody's seat and pick one of eight. It flies there and leaves a mark on their plate for about a second. After a hand and during one, because friends react to a bet as well as to a result, and it
  holds up nothing: while a hand runs it passes under cards, chips and plates, and the name and chips on a plate that is hit stay readable. No sound. Each person can switch it off, the host for the table (`throws`).
- Open-face Chinese, host setting `ofc`: rules, decisions and privacy in docs/OFC.md.
- Open-face matches beside the game, host setting `openface`: tap a seat, or "Play open-face" on the first page for a table with nothing else. They stand nowhere on the felt. Decisions on money, leaving, closing, restart and rollback: Matches in docs/OFC.md.
- Emotes: a poker chip in fifteen moods, drawn here. Tap your own seat or Chat, then one: two presses; on a keyboard Q and a digit. It pops up from behind the sender's plate for one and a half to two seconds, larger once the hand is over. It looks for a free place at the
  plate: over the backs of closed cards if need be, never over an open card, a bet, a name or a button, and it is painted under those as well. The last used come first; one that is in the first row stays where it is. Not in the chat.
- "Good luck" is the emote for an all-in. While somebody is all in and a card is still to come it stands first in the choice (Q, then 1); otherwise it is the last, and the others keep their places. The order never changes while the choice is open. A tap on the seat of somebody who is all in has "Good luck, Sam" on top of what a tap opens there (Enter), or sends it at once where a tap opens nothing else. Sent to somebody, a small clover drifts from the emote to that player's plate, under every card, bet and number, and stays beside it for a second if there is a free place. The same waits, switches and hiding as for every emote. Not in flips and games with a bank: there it is only the last in the choice.
- Each emote has one short sound, quieter than "your turn". The sound sets the pace: the loudest moment of it and the widest of the movement are within 40 ms (`tools/check_beats.py`), both run on one clock, and a start that comes late skips into the sound. One at a time; several within 20 seconds get quieter; none within 0.7 s after "your turn", which also cuts off one that sounds. It follows Sound, Volume, "Messages and emotes at the seats" and its own "Emote sounds"; somebody hidden makes none.
- Emotes and throws have a wait, per person, each of the two counted by itself (`COOL` in `poker/server.py`): 5 seconds between two; after three within 30 seconds, 20. The first one after a hand never waits. The choice shows it: pale, with a ring that fills up; a press meanwhile does nothing.
- Pictures: a photo or one of twelve drawn faces, by choice. Beside the plate on its outer side, a little behind it, as large as there is room for; while a card or a word needs the place it is not there. Also in the list of players.
- One host switch, `throws`, is for emotes, pictures and throwing. Each person can switch off messages and emotes, and things thrown, for themselves, and hide one person's emotes, throws and picture (the eye under Players). That is kept in the browser and told to nobody.
- The bank, host setting `house`, off or on, only with dealer's choice. In place of a poker game the player with the button may be the bank for one round of blackjack or baccarat (`poker/house.py`), and sets the max bet
  for each player: at least a big blind, at most what they like: what they lose beyond their stack comes from their bankroll (see Debts). Only their own limit keeps it down: then to what they could pay if everybody bet the max and won the most there is, 4 times the bet in blackjack (split, both doubled) and once in baccarat. A tie pays 8 times, so it has a max of its own (`tie_top`): the max bet, or if such a bank could not pay that to everybody at once, the highest of 1, 2, 5, 10, 20, 50 and so on that it can. Everybody sees it beside the max bet when it is lower, and never the exact amount, which would tell the limit. The one who chooses sees it on the button before pressing. This is checked again at the deal; if it is too much by then, the next usual size below is taken, or poker is dealt. Whoever is to be the bank reads, before pressing, the very worst that can cost and how much of it would come from their bankroll. The page offers three even sizes; the one chosen to start with is small enough that the stack alone pays in every case. Then the button moves on, and with once around the next player is asked.
  - Who was the bank can be it again only after some orbits: host setting `house_wait`, 2, 3 or 5, or 0 for at once, default 3, in tables from before too. An orbit is one time that the button comes to them, in any game and mode; flips and hands without the button do not count,
    nor do turns missed by sitting out. With 3 the third button after the round may be the bank again. One count for both games. A round without a bet or one called off is not counted. It is kept by person (`hosted`) and goes with their ledger line, so leaving, another seat, another device and a restart
    change nothing; and a button that comes back after less than half the table had it does not count. There is no choice of 1, as the button never comes back sooner. The tiles are greyed out with "in 2 orbits" then, and the server refuses it (`bank_wait`).
  - Each tile says in its corner what the bank gains on average, in percent of the bets (`EDGE` in poker/house.py: in blackjack from the best play to a sensible friend's, in baccarat on Banker and on Player), and a line under the max bet the same in chips, if everybody bets the max.
  - Bets: 20 seconds, or until everybody connected has bet or passed. They are open and can be changed until then. One bet each, up to the max bet, or on a tie up to its own. A bet up to it is always taken and always paid in full, on every spot, whatever the others do. Who has too few chips, or none, bets, doubles and splits all the same: what they lose beyond their stack comes from their bankroll. Only their own
    limit stops them, and only they see that. A round begun under the older rule, where the bank stood behind the bets with its stack alone, is played to its end under that rule.
  - Blackjack: two packs, shuffled for each round. Players' cards lie open, the bank's second one not. The bank looks for a blackjack at once, and stands on every 17. A blackjack pays 3 to 2, and bets are even amounts so that nothing is rounded. Double on any first two cards,
    also after a split; split once, any two cards of the same worth, split aces are played on, and 21 after a split is no blackjack. The bank can always pay a double or split. No insurance, no surrender, no part doubles.
    One after another from the left of the button with the usual clock; out of time or gone: stand, and as in a hand they sit out. The bank decides nothing.
    In somebody's first three rounds in a browser Book is the white button. The line that asks for bets names the bank.
    The button Book makes the best move by these very rules, whatever may be done, and says which. It goes by nothing but the player's own cards and the bank's open one: `book` in poker/house.py looks it up in `poker/book21.txt`, which
    `tools/bank_odds.py --book` works out ahead for every hand. Playing only by it is the best play below, and the bots do.
  - Baccarat: punto banco with one pack and the usual third cards. One bet each, paid as in a casino. Player pays 1 to 1. Banker pays the same less 5 % commission (`FEE`), which stays with the bank. A tie
    gives both back, and a bet on it pays 8 to 1. A win on Banker is rounded down to a whole chip, or cent at a table with cents, but is at least 1, so that a bet of 1 can win something. A button for a bet that this touches says what it wins.
    A round keeps the rules it was dealt by: `fee` in its dump and view. One without it is from before the commission, when a tie at 0, 1 or 2 won for Player and a tie paid 9 to 1, or 11 to 1 with six cards; it is played, paid and told by that.
    After a rollback an older version cannot load a round with a fee, as its dump has no `game`: the server calls it off and all bets are back, instead of paying it by the old rules.
  - Peeling in baccarat, with the host setting `peel`, `big` and `any` alike: whoever bet the most on Player turns the second card of the player's side, whoever bet the most on Banker that of the banker's; of equal bets the one that was
    there first, as it stands at the end. Nobody bet on a side: the bank. The first card of each side just opens. Then one third card is peeled, the player's if there is one, else the banker's; a banker's third card after a player's just opens. Everybody sees it bend, as with the river.
    5 seconds a card (`Clock.squeeze`) after the page has shown it, a tap turns it at once, and it turns by itself when the time is up or when they are away, left or lose their connection. At the very worst a round gets 18 seconds longer (three cards, nobody taps), with a tap within two seconds each about 8.
    Until a card has turned nobody is sent it, but for the one being peeled, as with the river; nor that a banker's third card will come, what a side bet has won before its four cards lie open, or a result. Money moves at the end only. In the middle of it a round is kept as it was
    before the cards, with the number of those turned (`Round.dump`): the same cards are dealt again, also by a version from before there was peeling.
  - Blackjack is as even as standard rules in whole chips allow, baccarat is not meant to be. The player's edge, by `tools/bank_odds.py`: blackjack -0.06 % with the best play; baccarat, exact for one pack, Player -1.29 %, Banker -1.01 %, tie -15.75 %
    (with the eight packs of a casino -1.24, -1.06 and -14.36). Rounding makes Banker worse for small bets that are not a multiple of 20: -3.3 % for 10, -2.4 % for 25, -1.5 % for 50, and +1.3 % for a bet of 1.
    `tests/test_house_odds.py` fails when a rule moves this.
  - Side bets (`poker/sidebets.py`), host setting `side_bets`, off at first and only with `house`: without it nothing on the page or in the rules speaks of them. With it, who opens the bank switches them on or off for the round; the page remembers it in the browser, at first off, as they make the worst that can happen to the bank much worse. Only with a bet, two in each game, each from 1 to a fifth of the max bet. Decided by the first
    cards, which lie open at once, and shown then; paid with the rest when the round is over, so one that has won cannot be bet again. Blackjack: Perfect Pairs, your first two cards of the same rank, 12 to 1, the same card twice 24 to 1; 21+3, your
    first two and the bank's open one, flush 9 to 1, straight 10, three of a kind 14, straight flush 19. Baccarat: Player pair and Banker pair, the first two cards of that side of the same rank, 16 to 1. The player's edge over
    all deals: 0 for the three pairs, +0.009 % for 21+3, at every size of bet; `tests/test_sidebets.py` fails when a payout moves. The bank's worst case, and so the max bet of a bank with a limit, has them in it: 38 and 32 times the most
    for one side bet, for each player. If the bank cannot stand behind them at the deal any more, the max bet gets smaller first, and without a usual size left there are no side bets that time.
  - Side games, rotation and hand files know nothing of a round. Ledger, game log, seals, restart and holding for an update are as for a hand; `state.house_past` has a line for each. Who leaves before the cards takes the bet back. If the bank
    leaves, is removed or loses the connection, the round goes on, their chips are in it and their bankroll pays the rest. Chips given or taken by the host wait for the end of the round.
  - Red or black, `red_black` and `red_black_amount` (0: one big blind; on in every home game, off at a normal table and at tables from before): before the flop, who is in the hand may pick the colour that most of its three cards will
    have, once, also out of turn. It asks for no yes beforehand and has no round. The winners share what the losers put in; what does not divide goes one each to the first of them from the left of the button. Nobody on the other side, no flop, or
    a cancelled hand: nobody pays. Folding or leaving keeps a pick. Paid when the hand is over, from the stack and then the bankroll, but never past one's own limit: who could not pay cannot pick. The amount cannot change within a hand.
    Only where the first of the board is one flop of three cards: not in the Tic Tac games, Crayfish, flips, open-face or with a bank. With two boards, or run twice, the first (upper) one counts. In a bomb pot only where there is something to
    choose before the flop (Pass 49, SOHE, auctions). Bots do not pick. The empty board is the way in, and Shift R, with one hint in each browser. A new pick is said once in the middle, several at once as one; until the flop a small line there has who picked what (how many of each when the names do not fit, then the box has them). Two taps on the felt still check.
- Showing your cards to somebody who has folded: tap their seat. "Show Leo my cards" stands above the things to throw, apart from them, and asks once more in another place, because it cannot be taken back.
  Shift C goes straight to the question. They see the cards at your seat with what they make and "Only you"; the others see a short note and "Sees Maya" at the seat. Win chances are not worked out from these cards.
  When the hand ends they turn face down again, unless they are shown to all. On by default; the host can switch it off for the table (`sweat`).
- Pay to see (`pay_to_see`, the host's switch "Pay to see cards"; on for new tables, off for tables from before): when exactly two are left, whoever has the turn in a round of betting may tap a card of
  the other and offer money to see it, or all of them. In any street, but only once the hands cannot change any more: after the last draw, discard, split and pass. Not in a flip, not against a bank.
  - The owner sees which card is meant and says "Show" or "No". On a yes it turns over at its place for everybody.
  - The owner has 10 seconds; no answer is a no. The clock of who asked stands still, and they have 5 seconds at least when it goes on; acting takes the offer back. One offer a turn, two a hand for both together.
  - The money is no part of the pot and changes no bet or stack of the hand. It is owed from the yes on and paid when the hand is over, also a cancelled one: before the side games, from the stack, the rest from the bankroll.
  - Nobody can offer more than what their own limit leaves above what they have brought in, less what they owe for cards already: that much they can pay even after losing every chip in this hand. Without a limit there is no most. While it is owed the limit cannot go below it.
- Sell a look (the same switch): anybody dealt in, also out of turn and after folding, offers to show a card of theirs for a price: one they pick, or a random one. Tap your own card, or Shift K. Where a tap marks it for a draw or a pass, hold it down for half a second; on your turn to draw or pass every press marks.
  - The others get a notice with "Pay 5" (Shift Y). The first who pays gets it, and the whole table sees the card, who watches too: never the buyer alone, or two friends could share cards in secret. Both sides are told so before.
  - Paid like the above: owed at once, moved when the hand is over, and never more than what the buyer's limit surely leaves, so no stack, bet, pot, clock or turn changes. Only who was dealt in can pay: anybody else could leave first.
  - One offer a player, 20 seconds from one to the next, and it can be taken back. It ends with the hand, and once their cards change. In a game for teams nothing is sold: a partner's card comes at the showdown.
  - Not while cards are passed, split, thrown away or bid for, not in a flip, not with a bank, not in open-face, and not while somebody offers this player money for the same cards.
  - It is no winning: it does not count for the bounty card, streaks, stand-up, squid or the rake.
- Show a card for nothing while the hand is on (the same switch, the same box, the same limits as selling): the card you tapped, or a random one, at once and for the whole table, who watches too. One card for each time; all of them one after the other. "Show it for free" asks once more, "You can't take it back", and
  where the first press was then lies No; the second counts only after half a second, and with keys the focus is on No. A flick that folds opens nothing.
  - No stack, bet, pot, clock or turn changes, and it does not bring back who was put away or give them time. No wait, unlike between two offers: each card can be shown once, so there is an end to it. The log says "Leo shows everybody a card", or "a random card".
  - Your own offer of that same card ends, and with the last closed card any offer. An offer of another card, or of a random one of the rest, stands. While somebody offers you money for your cards you cannot, for the 10 seconds at most that this lasts.
  - What was shown lies open until your cards change (a draw, a pass, a split, a throw), then it is down again, as with a card that was sold. Otherwise it is in the history and the hand file once the hand is over, as after a sale. The bounty card still has to be shown after the hand to be paid.
- Last round: the host says it, everybody sees it once on the felt and then how many hands are left beside the name of the game. The hand that runs does not count. After it the button goes to or past everybody who could be dealt in when it was
- A change of game: when the hand is another game than the one before, or becomes a bomb pot or two boards, the middle of the felt says for 1.9 s who picked what, and under it the one thing that differs ("Now blackjack, not baccarat", worked out from cards, board, parts and what one does), else a line of its rules. It stands while the cards are dealt. The first board card and the first decision wait for it, and the server gives that decision 2 s more (`Clock.call`). A game this person has seen called three times this evening: 1.2 s, without its rules. The same game again: nothing. The name on the felt is white for that hand. One low, soft note, not for who picked it.
- What the pot is split into: the felt says it in words during every hand, "Omaha + Draw + Bacc", "Omaha only", and smaller what else is special: two boards, passing, an auction, dice. On two boards a part that needs no board (draw, points) is paid once and the others on each board, so there it says what they are worth: "Draw 1/3", "Others each 1/6 a board" (`static/parts.js`, from the recipe, so home-made games say it too). On a wide table it stands on the right, where the name was a second time; on a phone under the board, and the name is at the top of the page. One hand on one row of five (Hold'em, PLO) keeps its name. On a phone it waits while a message has its place. A press on it opens the rules. `tools/check_parts.py` looks at it with all bets out, in every kind of game.
- The rules of the game that is played: an i right of its (left) name on the felt. Where that has no room, beside the name at the top; on a narrow phone it takes the place of Copy link there, which is in Players too.
- End the game: only the host, in Settings beside Last round and in the notice when the last round is over, with one question. A hand that runs is played, and its end can be seen (somebody may still show what pays a bounty). Then nothing moves: no hands, seats, chips or settings, whatever is sent.
  In place of the table everybody has "Game over": the result of each person, who pays whom, Copy. Payments are ticked off and added there too, see Payments. The hand history shows what it showed before, the server's last 10 hands after a reload.
  Who had a seat and left before the end finds the same page behind the link, to read only. Who watched, and strangers, are told only that it is over. The host can open the game again as long as the table exists; the payments stay.
  "Play again at a new table" makes one with the same title, games and settings and only the host in it. Those who were here find the way to it on the old page, and ask for a seat as always.
  A table where nothing was played (no hand, no open-face match, no craps) has no results: in the same place it says "Close the table", and after the question, which names who is there or wants in, it is gone for everybody.
  Each row of the home page's list has the same at its right edge: "End" for the host, which closes a table that never started, "Leave" for anybody else, each with its question. What it means is asked of the server at the press.
  A row that is over has an x: it goes off this browser's list and nothing else changes, so results and saved hands stay behind the link, and the question says so.
  The results stay 30 days, 100 tables at most. Such tables do not count as open: not for the limit, in `healthz` (`done`), or in the message about new tables. The home page lists them below the open ones with the date and one's own result.
  said; who sits down later is not counted, who leaves or sits out is not waited for. Then the table pauses, and each page opens the ledger with Settle up, once in a browser. A flip that was asked for is played first. The host can take it back, or play on after it.
- Leaving in 15, 30 or 60 minutes, from the dialog of Leave: the others see the minutes at the seat, then "Leaving". When the time is over only that person is asked, Leave or Stay. Nobody is ever sat out or removed by it.
  Or in 1 to 99 hands: those they are dealt into, from the next one on. A round with a bank counts as one, a flip does not, as in the last round; sitting out does not count down. The seat says "8 hands left", in the last one "Last hand", then "Leaving". Minutes or hands, the later one holds.
  When the last round is over first, or with the same hand, all are asked to settle up and nobody a second question.
- The first time a browser is dealt a game, one or two lines of its rules (`FIRST` in static/rules.js) stand where the notices stand, until a tap, their first action or the end of the hand; in an auction until all bids are in. Not for Hold'em, in a flip or while watching.
  In a round with a bank it is what surprises people (`BANK_FIRST`: 95 for 100 on Banker, a tie gives the bet back, 3 to 2, every 17, the rest from the bankroll), from the start of betting until a tap, their own bet or no bet, or the cards; to the bank too, until the cards. The i opens that game's rules, first what differs from a casino.
- Sitting out starts with the next hand and never folds the one you are in. It holds up no deal.
- Everyone sees whose turn it is, never whether they have queued an action.
  The plate is clearly lighter than the others (the winner's is white) and never dimmed, and a white edge inside it runs out with the time. It is red in the last 8 seconds (or the last third of a shorter time) and gold in the time bank. No glow, no pulsing. Nothing else at a seat is louder.
- Before your turn: Check / fold, Check, Call any. Once someone bets they read Fold, Call 40, Call any. Call 40 clears if the
  price changes. None of them ever puts a whole stack in without asking. Held in the browser and sent only when the turn
  comes, after a random delay of about 1 to 3 seconds, so others cannot tell.
- Every action has a key. Sounds are layered from studio recordings (design/sounds/mix.py), never synthesized. A sound means "look here": your turn, time running low, bets, new board cards. Other players' folds, checks and calls are quiet. No sounds for dealing, collecting the pot or interface taps.
- A turn that nobody seems to notice is said once more (`static/remind.js`): after 10 seconds without a press the same sound, and the buttons pulse twice (not with reduced motion). It goes for a turn, a pass or throwing cards away, a draw, bids, a hand against
  the bank and picking the game; not for an auction pick, which has 5 seconds. Moving the mouse, scrolling or typing in the chat puts it off, a press at the table ends it. Not twice, not after "Everybody waits for you", not when the warning of the last 8 seconds is about to come, and silent with the sound off.
- The first hand of a game in this browser says what it is, in one line of plain words where the name of your hand stands, until the flop or your first action (`inShort` in static/evening.js). Never again after that. Rounds with a bank and auctions have two lines above the table: there the amounts of a bid lie over the place on a phone.
- Who asked for chips and got a no reads it beside their seat for a minute, or until they tap it: "The host said no to 2,000 more" (`you.no_chips`). Nobody else is told, there is no sound, and it is not saved.
- U turns amounts into big blinds. The first time in a browser it says the way back.
- The host, or the stand-in, may sit somebody out from the next hand and deal them in again. They see who did it and can come back by themselves.
- Kick or leave mid-hand folds first. Stack changes wait for the hand to end.

### The menus of games
- `static/games.js` holds what a game looks like (cards, steps, board, parts of the pot, a sentence, an example) and draws the pictures in the rules. `tests/test_menu_facts.py` compares it with `poker/games.py` and `poker/hands.py`; a game without an entry fails.
- Wherever a game is picked (the question to the button, your next game, a flip) it is the same picker, `static/builder.js`. The games of tonight are in sight at once, four in a row, kind by kind:
  one pot, split pot, draw, board, your own, the bank, then Random. Only words, no pictures: those are in the rules. The order is fixed, and nothing moves while it is open. With more than fit it scrolls down, never sideways.
- With more than 14 entries on (a family is one) the picker shows 14 first (`static/shortlist.js`): games you saved, those you starred, then what this table has played most, and until it has played 20 hands a list to start with. The game that is chosen already is always there too.
  The others come in place of one line under them, "All games", which names them, so a new game is found there before anybody has played it. They come behind those that stand there, which stay. It is shut again the next time. Key 0. With 14 or fewer there is no such line.
  It is settled when the picker opens, from what the page knows anyway: your stars stay yours. Nothing is switched off, and what comes at random is drawn from all games as before.
  A family is one button that opens on the one you dealt last from it; which one, and what will be dealt, stands in the line under the games, which keeps its height. Deal, Bomb and Double board never move.
  "Build a game", the last button, puts what the chosen game is made of in place of the games: cards, pot, board, extras; "All games" goes back. Every press makes another game. On a phone these are four tabs that say what is chosen, with room four rows.
- What goes together is asked of `static/recipes.js`, never decided in the picker. A toggle that does not go with the rest is dim, and says why when it is pressed. Other cards take along what goes with them.
- A game with a name shows its name. One without can be saved with a name of up to 24 characters: in this browser, by its key alone. What is read back is checked, and names are only ever shown as text.
- The host says who may put games together (`build`): nobody, the host (usual), or everybody at the table. Who may not has no toggles, only the games of tonight and the sizes of a family. A mix is dealt at once and is on the list from then on; a game with a name that is off is the host's to put on.
- A star says "I like it": those games are marked in your own menus, here and at the next table (they are kept in the browser), and the host sees at each game how many like it.
- The host has lists above the switches: a whole night's games with one press, ready ones, what more than one person starred, and up to ten of their own, kept in their browser. A list changes the games and nothing else; Undo brings back what was on.
- The list of whole games by the number of parts of the pot is in Games, on the page for a new table and under the rules.
- "Games" shows everybody what is on tonight and how often it was played. What is off is behind one line at the end for players; the host has the switches there and sees what is liked.

### Craps beside the game
Crapless craps on a page of its own, for the people at the table. It is off at every table, in every preset and at tables from before, until the host switches it on. At the table it is one line under Games and one notice when somebody opens it: nothing asks anybody to play. `poker/craps.py`, `poker/static/craps.js`; what any game beside the table needs is in `poker/beside.py` and `poker/static/beside.js`.
- Any player opens it as the bank and says the max bet. On the come-out 7 wins the pass line, every other number becomes the point, 2, 3, 11 and 12 too. There is no don't pass.
- It plays and pays as American tables do (Maryland's "Crapless Craps Standard Rules" 1.1; where it leaves a choice, what is most common), and the bank has an edge on every bet but the odds, which are even everywhere.

  | bet | pays | the bank keeps |
  |---|---|---|
  | pass line, come | 1 to 1 | 5.38 % |
  | odds behind either, up to 3 times the bet | 2, 12: 6 to 1. 3, 11: 3 to 1. 4, 10: 2 to 1. 5, 9: 3 to 2. 6, 8: 6 to 5 | 0 |
  | numbers (place bets) | 6, 8: 7 to 6 | 1.52 % |
  | | 5, 9: 7 to 5 | 4.00 % |
  | | 3, 11: 11 to 4 | 6.25 % |
  | | 4, 10: 9 to 5 | 6.67 % |
  | | 2, 12: 11 to 2 | 7.14 % |
  | field | 1 to 1, 2 and 12: 2 to 1 | 5.56 % |
  | hardways | 6, 8: 9 to 1 | 9.09 % |
  | | 4, 10: 7 to 1 | 11.11 % |
  | any seven | 4 to 1 | 16.67 % |
  | All Small, All Tall | 34 to 1 | 7.76 % |
  | Make 'Em All | 175 to 1 | 7.46 % |

  A win is rounded down to a whole chip (or hundredth), the rest stays with the bank.
- On a come-out the numbers, the hardways and the odds behind come bets are off: they neither win nor lose. Each player can switch theirs on; it stays so until changed.
- Numbers and hardways stay up when they win, every other bet comes back with its win. A come bet moves to the number that comes. The line can be bet only on the come-out, a come bet only with a point; neither can be taken back once it has its number. All Small, All Tall and Make 'Em All can be bet only right after a 7 (or before the first roll),
  up to a tenth of the max bet, and stay until they are decided. All else can be taken down any time.
- Several bets can go in one message, all of them or none.
- **Money** comes from the bankroll, never from a stack. A result changes `bought_in`, on the same ledger line, which also says how much of it is craps. What lies in bets is held: it counts as brought in for the player's own limit and the credit line, so it cannot also be a rebuy, and a rebuy that waits cannot also be bet.
- **The bank** puts up 120 times the max bet, held in the same way, and can lose no more. A bet is taken only if that covers the worst next roll and after it every bet that has to stay. That is enough for two players with everything at its highest, a point of 2 or 12 with full odds, and a few come bets that have moved. When it runs low the numbers and hardways go back to their owners. With less than one max bet and nothing open the table closes.
- **The dice** stay with the shooter until a seven-out, then they go round to the left to who has a bet. Who has them has 25 seconds, then they roll by themselves and the next one has them; 8 seconds if nobody is there, and never within 5 seconds after somebody changed a bet. Without bets, or on a come-out with nothing but bets that are off, nothing runs and nobody can roll. After a roll there are 3 seconds to see it, 7 if several play.
- Who loses the connection keeps all bets. Who leaves, is removed or gets up to watch: a line bet with a point, come bets that have moved and bonus bets that have begun play on, on their line in the ledger; the rest goes back, the odds too.
- The bank can stop after the next seven-out or at once. It also ends when the bank leaves, the host switches it off, the game is over or the table closes. Whenever it ends, every open bet goes back whole.
- A restart keeps every bet, the point and the dice, with a little more time to roll. A version of the server from before gives open bets back, and what was won and lost stays.
- A fault in here closes the craps table and gives the bets back. It never touches a poker hand.
- **The page** shows every total from 2 to 12 with what it does to you on the next roll: what it wins, and under the 7 what it loses. One line says what to hope for now. A tap on a place bets the chosen amount there, the next tap takes it down, holding it says what it needs and pays and offers any other amount. Come, field, hardways, any seven and the bonus bets are behind "More bets", which stays as each person left it. All numbers, Same bets and full odds are one press each, and Undo takes back the last one. What cannot be changed says why, and a press while the dice are in the air says so. Nothing moves between the states of a round. The bank sees the same amounts with its own sign, who has how much, and what each roll brought. Prices, edges and what a total does are worked out in `poker/static/crapsbets.js`, and `tests/test_craps_page.py` holds them to `poker/craps.py`.
- Tests: `tests/test_craps.py`, `tests/test_craps_page.py`, the page: `tools/check_craps.py`.

## Practice
One person against bots, to try the table. Everything works as at a real table, and the bots run inside the server.
- "Play with bots" asks for poker or open-face, and how many: 1 to 5 at poker, 3 at first, 1 or 2 at open-face, 1 at first. The browser remembers what was played last, so a second press starts it. The server checks the number; a page from before, which sends only a name, gets three bots at poker.
- Open-face is a table with nothing but matches (docs/OFC.md), the same page as with friends: 1 a point, stop loss 100 points, no jokers. The first match begins when the person connects. Bots take every challenge, with any terms, so "Other terms" after a match tries jokers or another stop loss.
  When the person leaves the match or does not answer, it is over: bots do not play on by themselves.
- Nobody else gets in, and no bot can be host or co-host. All games, dealer's choice every hand, bomb pots of 5 big blinds, 5/10, 1,000 chips; the person may change it all.
- Poker starts when the person first connects, and they choose the first game. Games that need more or fewer players are not offered, as everywhere. In open-face at the poker table the bots beyond two sit the hand out.
- Bots play like friends at a home game, each with a character that goes with the name: one who calls to see it, a solid one, one who splashes, one who rarely raises and then has it, one who knows split pots and plays to scoop.
  After a big loss some play looser for a few hands. Their numbers were set beside those of the people on the site (docs/BOTS.md), so they are loose: most see the flop.
  They judge every game, new recipes too, by dealing the rest of it to themselves, about 5 ms a decision and at most a fixed number of tries, so they never hold up the server.
  They answer as people do, half of the time in 2 seconds, never under 0.8, longer when cards are chosen, new cards have come or a call is big, never twice the same, and three times faster once the person is out of the hand. They rebuy by themselves.
- A bot that fails checks, or folds if it must. The server's log gets the kind of error, no more.
- The person is away for 60 seconds: the hand is played out and the bots stop. They go on when the person is back. After 30 minutes away the table is dropped.
- Limits: per address 6, then 1 a minute. One per browser, a new one closes the old. Bots at 12 tables at most, and up to 12 more tables that wait for their person, the longest away dropped first.
  These do not count as real tables, and `/healthz` counts them apart. Practice is in no game log and no backup, but a restart keeps it.

## Ledger and rebuys
- Chips enter or leave only by joining, an approved rebuy, `add_stack` or `set_stack`. The nets in the ledger sum to 0 in every state.
  A table stored on Dec 28 2026 may break that: one line counted twice. At the start the server puts it right from the game log, and says so in the table's log.
- People who leave, are kicked or are away stay in the ledger. Same browser: same line, whatever the name. Otherwise a new one, which
  the host can join with the old one, and take apart again. The server never decides that by a name, and the table is never told that two names share a browser.
- Seated people see the whole ledger, and who watches the same rows without the part from a bankroll. A rebuy request is seen only by the player, the host and the co-host until its chips land.
- A player asks, the host or co-host answers, chips land between hands. The host's own needs no answer.
- Who leaves with chips, or is removed, comes back with exactly those: not fewer, and no new buy-in on top. Their page says so in place of asking for a buy-in, and the host sees it at the request. More chips after that are an ordinary
  rebuy. Left with nothing: an ordinary buy-in.
  - The host may let one person buy in new instead, for once: at the request, or at their line in the ledger. The ledger line goes on in both cases.
  - It goes by the browser they left with, or by the line the host picks at the request ("Same person as"). When the host joins the lines only after they sat down, no chips move.
  - Of several old lines the one left last counts. A table that went to cents since: the stack was changed with it. Chips set aside in a side game's round come back into the round, not into the stack.
  - Back before the hand they left in is over: they sit down with what is left after it.
  - Sitting out, being put away or losing the connection is not leaving.
- How far somebody may buy in again. Two numbers, both count all the chips somebody has brought in, the first buy-in included:
  - **Your limit** is the player's own word, for themselves. It counts at once, up and down, but not below what they have bought in or have asked for. Nobody gets past it with a rebuy, not even with the host's yes,
    and the host has to keep to their own as well. They change it on their own line of the ledger. "Add" under Players is a buy-in too, made by the host, and stops there. (`set_stack` and "same person" are corrections of the book, not rebuys: they may go past it.)
  - **The credit line** is the host's: up to it nobody has to ask. One number for the table in the settings (0: off), and one for a person under Players, Manage. Of the two the higher one counts.

  | The rebuy brings them to | what happens |
  |---|---|
  | more than their own limit | refused, whatever the host allows. They can change their limit |
  | their limit or less, and the credit line or less | the chips come without asking |
  | their limit or less (or they set none), but more than the credit line | the host or co-host is asked |
  | their limit or less (or they set none), and there is no credit line | the host or co-host is asked, every time |
  | the host's own rebuy, up to their own limit | the chips come without asking |

  - Setting a limit asks the host for nothing: it is there to protect whoever sets it. Beside it, off to start, is a choice of its own: "Ask Nora to let me rebuy up to this without asking" (`ask`: with the seat, a rebuy or by itself, at a table without a credit line).
    A yes is a credit line for that person, a no leaves their limit. A line that was granted stays when only the limit changes. The page says "Your limit" everywhere a player reads of it.
    Older tables: open questions wait on, a seat request from before asks for no line, and who is on the wait list has the host's yes to it already. At a table with one the host has said it already, and nobody is asked.
  - A line that is raised lets through what was waiting and now fits.
  - Debts from side games and the bank do not ask for the credit line and those of side games go past the player's own limit, those with a bank never come to it. See Debts under Side games.
- **The host's limits**, in the settings under Buy-in, off to start: the least to sit down with or have after buying when broke, and the most a stack may be bought up to. They limit what is bought and never what is won: who has more cannot add, and loses nothing.
  - They count for every way in: a seat, buying, matching, topping up, and what the credit line lets through. Outside them the host is asked, credit or not, and the sheet says so before it is sent. The host may still give any amount by hand.
  - Coming back with the chips one left with is always fine. Nobody can use it to change a stack, and somebody short who leaves and comes back is as short as before.
  - Somebody who asks for a seat is not told the limits; the host sees at the request that it is outside.
- **Match the stack** (on to start, the host may turn it off): anybody may buy up to the largest stack of the others, also past the most. It is worked out by the server when the chips come, and is never more than the page said. Matching needs the same yes as any other chips.
- **Topping up by itself** is each player's own: before a hand back to a stack, or to the largest. All or nothing, only what needs no yes. It never asks the host, and they are told each time.
- "Add chips" stands by one's own seat whenever chips may be bought, and a press on one's own stack does the same. When the chips are gone, Rebuy takes its place.
  - None of it moves chips. The table's credit line is seen by all, like the other settings. What was agreed for one person, and their limit, only they and the host see (the co-host sees a request).
    So nobody else is told how high a max bet the one who chooses may set, or why somebody is not in a round or could not pay all. That a limit is there can be guessed once it stops something; a limit that stops nothing changes nothing that others are sent.

## Game log
So that chips can always be accounted for, whatever happens to a table. `gamelog.db`, next to the main database, mode 0600.
- Kept, with server times: table settings and every change to them, requests for a seat or to watch, joining, who watched from when to when and why it ended, leaving, kicks, who sat whom out, lines joined and taken apart, moving to another device (only that
  it happened, and how), roles, buy-ins, rebuys, `set_stack`, `add_stack`, limits, credit lines and the answers to them, all with who did it. Flips, whether they needed a majority, and who said yes or no. Rolls: who rolled,
  the percent, the number and what was played. Dealer's choices: who, which game, bomb or not,
  and whether they, the clock, chance or their being away decided. Per hand: number, game, blinds, button, seats, names,
  starting stacks, every action with its amount and whether the player, the clock, a roll or their leaving did it, whose partner took over in a game for teams, pots, refunds, whether it ran twice, who won how
  much (per run and pot), the rake, ending stacks, cancelled hands. Server starts.
- Rounds with a bank: who, which game, the max bet, side bets by name and amount (never whether or with what they won), what the bank could lose (`cap`, empty without a limit), every bet, hit, stand, double and split with its amount, and the stacks after. No totals of hands.
- Side games: who said yes or no to which terms, when a game or a round starts and stops, who got the squid, what somebody who left has to pay, who paid whom. What came from a bankroll is a change of chips with the reason `side`. Kind `card` tells that the bounty card was shown, not which it is; that is the only word about cards in it. Kind `see`: money for cards that were shown.
- Never kept: see privacy rule 14. So, unlike the main database with its live decks, this file may be backed up.
- Tables have a random id in it that has nothing to do with the table code. Names are in it.
- Kept after the table closes, until the owner of the server deletes the file. Nothing deletes it by itself.
- Append-only. An event is stored with the table in the same write as the change, then copied to the log, then forgotten by the table. A crash
  loses and doubles nothing. If the log cannot be written the game goes on, the server's log says so without contents, and the events
  wait with the table, the newest 2000 of them.
- No endpoint reads it. On the server: `python tools/gamelog.py gamelog.db [table] [--ledger]`, which also checks that every chip adds up.

## Usage log
So that the page can be made better from what people really do. `ux.db`, next to the main database, mode 0600, and not in the backups. The page collects in `static/ux.js` and sends a batch every 10 seconds and when it is hidden, over its socket;
`poker/uxlog.py` checks it and writes once a minute, in a thread of its own. Nothing waits for it. What cannot be sent or written is dropped.
- A row: `evening` (the date it began on, no time of day), `who` (a random number for one browser at one table on one evening, only in memory whose it is), `kind`, `what`, `how`, `n`. Times are in ms, cut down to a step.
- `page` size and touch or mouse. `press` and `dead` (a switched off button, or a thing that is no button) by name, and how often. `open`, `shut` and `left` (closed with nothing done): tabs, pages of the settings, the hand history, dialogs; how: the button that
  opened it, or a key; n: how long. `turn`: from the question to the answer, `ahead` if it was decided before, `late` if it ended without them. `pick`: a game, by the menu, the builder, at random or ahead of time. `did` and `no`: commands, and refusals with their code.
  `set`: which own setting was changed, not to what. `error`: file, line, and of the message only words that browsers use. `gone`: how long without a connection. `speed`: round trip, longest frame of the minute. `slow`: frames over 50 ms in that minute.
  `release`: which page it was.
- Names of buttons are in `CONTROLS` of `static/ux.js`: an id or a class and what it is called. A new button without a line there counts as `other`.
- 60 days, and never more than 50 MB: the oldest go first. Not from practice tables. A file that is broken or locked costs only the log; the server's log says so once.
- A player's own switch: "Share how I use the page", under You. On at first. It counts at once and in this browser; a no goes along to another device.
- `python tools/ux_report.py ux.db [--html page.html]` on the server: counts of an evening against the one before. Fewer than 3 people is marked.
