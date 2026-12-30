# Hand files, versions 1 to 25

One JSON format for a finished hand of any of our games: written by the reviewer, read back by the reviewer, by `python -m poker.handfile`
or by anyone else. Shape: `docs/hand.schema.json`. Code: `poker/static/handfile.js` (browser) and `poker/handfile.py` (command line, full rules).
The server has no import or export endpoint and never sees these files.

**Why our own.** [PHH](https://phh.readthedocs.io) (PokerKit's format) covers all our games and has the best ideas: a flat ordered action list,
deals as actions, `??` for unknown cards, bets as "to" amounts. We took those. But it is TOML with actions as strings (`p2 cbr 60`) to be
parsed again, it knows games only by a code, and it has no posts, streets, uncalled bets or wins per pot, so a reader needs a poker
engine to show even the pot. [Open Hand History](https://hh-specs.handhistory.org) is JSON with clear actions and pots, but it has no discard,
bring-in or complete, its streets are hold'em streets, razz is missing, and a raise is counted in chips added while everything we have uses
street totals. Neither does the whole job. We export to PHH for other tools (`python -m poker.handfile phh FILE`).

## File
A file is one hand object, or a session: `{"v": 1, "hands": [HAND, ...]}`. Every hand carries `v`, so it stands alone.
**Version 2 adds running it twice and nothing else.** Writers use `2` only for a hand that was run twice (a session: if it holds one), and
`1` for all others, so files without it stay readable everywhere. Version 1 files are read as before; the new words are refused in them.
Every field below is required unless marked optional. **Unknown fields are refused.** Chips are whole numbers. Cards are `"Td"`; an unknown card is `"??"`.
**Version 3 adds what Drawmaha, Omahabac and Omahajack need**: the hand types `own_high`, `bacc_left`, `blackjack_left`, streets without betting (`bet` `none`), `draw_keep`, `open` in
`draw`, and four more names for `half`. Writers use `3` for every hand of such a game, run twice or not. All of version 2 is in it.
**Version 4 adds bomb pots**: one field, `bomb`. Writers use `4` for every bomb pot, whatever the game, unless it needs version 5. All of version 3 is in it.
**Version 5 adds games with three parts**, Drawmabacc and Drawmajack: `hands` may have three entries. Writers use `5` for every hand of such a game, bomb pot or not. All of version 4 is in it.
**Version 6 adds Tic Tac Tomaha**: the hand type `line_high`, and up to nine cards in the boards of a `gap`. Writers use `6` for every hand of such a game, bomb pot or not. All of version 5 is in it.
**Version 7 adds Crazy Pineapple**: `draw` may be `discard`, and the action `discard`. Writers use `7` for every hand of such a game but a flip. All of version 6 is in it.
**Version 8 adds cents**: one field, `"cents": true`. Every amount in such a file, whatever its field, is a whole number of hundredths: `1250` is 12.50. Writers use `8` for every hand of a table with cents, unless it needs a later version. Without the field amounts are chips, as in all older files. All of version 7 is in it.
**Version 9 adds straddles**: one action, `straddle`, right after the blinds: the player left of the big blind puts in twice as much. Writers use `9` for every hand with one, unless it needs a later version. All of version 8 is in it.
**Version 10 adds Simultaneous Omaha Hold'em**: `draw` may be `split`, the action `split`, the hand types `omaha_four` and `holdem_two`, and `half` may be `holdem`. After it, and in a flip from the deal, the first two cards of a player are those for Hold'em, and whoever shows all six shows those two first. All of version 9 is in it.
**Version 11 adds the double board**: `game` may have `boards`, always `2`. Every street with board cards then has two `board` actions, `run` 1 and `run` 2, and every win at a showdown has its `run`. If everybody else folds the one win has none. There is no `run_twice`. All of version 10 is in it.
**Version 12 adds Tic Tac Drawmabacc**: the hand type `line_bacc`, what the three cards are worth that the best `line_high` hand leaves over. (`bacc_left` counts any three board cards.) Writers use `12` for every hand of such a game. All of version 11 is in it.
**Version 13 adds Drawmaha 49**: the hand type `own_points`, what your own five cards add up to (ace 1, ten 10, pictures 0, most wins), and the `half` `points`. The `hand` of such a win is `"44 points"`, or `"1 point"`. Writers use `13` for every hand of such a game. All of version 12 is in it.
**Version 14 adds Tic Tac Tesseract**: the hand type `line4_high`, a street with up to 8 `board` cards instead of 5, and up to 16 in the `gap`. Writers use `14` for every hand of such a game. All of version 13 is in it.
**Version 15 is not used any more.** It had SOHE with seven cards in another way (three cards for baccarat or blackjack, or five without Omaha). A hand of `sobacc`, `sojack` or `sodraw` from before version 20 is
refused, and the message says why. A game's name may have 48 characters since then.

**Version 16 adds Omaha 49 Pass**: `draw` may be `pass1` to `pass6`, how many cards everybody passes to another player, and the action `pass`. Writers use `16` for every hand of such a game but a flip. All of version 13 is in it.

**Version 17 adds rake**: one action, `rake`, right before the first `win`, and `rake` in a `gap`: chips that nobody won. Writers use `17` for every hand from which some was taken. All of version 15 is in it. (16 is not used yet.)

**Version 18 adds auctions**: `game` may have `lots`, how many cards of the first `deal` are not dealt but picked, and there are three actions, `auction`, `bid` and `take`. Writers use `18` for every hand of such a game but a flip. All of version 17 is in it.
`lots` is `1` in our two games, so every lot is a list of one card. On Dec 28 2026 Auction Omaha was played with `lots` 3 for a few hours: one card dealt and three picked at once. Those files can still be read.

**Version 19 adds Crayfish**: `draw` may be `"die"`, on a street without cards and after five on the board, and there is the action `die`. A `gap` may have `dice`. Writers use `19` for every hand of such a game, a flip too. All of version 18 is in it.

**Version 20 adds SOHE with seven cards**: the hand types `omaha_rest`, `own_rest`, `bacc_rest` and `blackjack_rest`, which are `omaha_high`, `own_high`, `bacc_left` and `blackjack_left` with the last five cards, for the
two for `holdem_two` come first; and a pot of four parts, so up to four `hands`. A `split` names two cards as before, and after a draw the two are still first.

**Version 21 gives Omaha 49 Pass a third part**: the hand type `own_few`, the same sum as `own_points` but the fewest win, and the `half` `few`. The game `pass49` is now `omaha_high`, `own_points`, `own_few`. Writers use `21` for every hand of it, a flip too. All of version 18 is in it.
In a file of an older version `pass49` still has its first two parts only, and such a file stays readable: `tests/hands/pass49-three-passes.json`.

**Version 22 adds the games that people put together** (docs/MIX.md). The `key` may be that of a recipe, like `s5-9-draw-five-bacc`: up to 52 characters, and with a `-` in it only if it is one. The rules stand in the file as for any game and must be exactly those of the recipe, so a reader needs to know no
recipes to replay it. `name`, up to 140 characters, is what the table called it, or its parts in words. A pot of five parts, so up to five `hands`, and the hand types that were missing: `line_rest`, `line4_rest`, `holdem_two_line` and `holdem_two_line4` (exactly two of your own with a line of the square),
`line_blackjack`, `line4_bacc`, `line4_blackjack`, the four of those that end in `_rest`, `points_rest` and `few_rest`. `_rest` is always: with the cards that were not picked in the split. In an auction with a split, a draw or passing, a picked card that was open may be any of theirs once somebody throws away or picks `??`: `tests/hands/own-five-parts.json`.

**Version 23 adds dice bombs**: one field, `by_dice`, in a bomb pot in which everybody's die says how much they put in, how many cards they get, or both. Writers use `23` for every such hand. All of version 22 is in it.

**Version 24 adds `places`**: in a game with a pass, how many places over everybody's cards go. Writers use `24` for every hand in which that is not 1. All of version 23 is in it.

**Version 25 adds Irish**: with four cards in the first deal, a `discard` names two cards. After a discard two are always left. Writers use `25` for every hand of such a game but a flip.

**Version 25 also adds teams**: `game` may have `team`, always 2. Then 4 or 6 play, and partners sit across from each other: with the seats in order from the left of the button, the first plays with the one half the table further on.
Two partners play one hand, and **what one of them does, both do**: a `blind`, `call`, `bet`, `raise`, `return` or `fold` stands in the file once, for one of them, and a reader does the same for the other. So all amounts are what EACH of the two puts in, and the pot grows by twice that.
Deals, `show`, `muck` and `win` stand there for each of the two, with their own two cards and their own half of the chips. Partners show or muck together. Both have the same `stack` at the start, that of the shorter one: what the other has beyond it is not in the hand. A `rake` is even.
The hand of a team is the cards of both. Which partner decides is not a rule of the file: either of them may. Writers use `25` for every such hand. All of version 24 is in it.

| Field | |
|---|---|
| `v` | `1`, `2` if the hand was run twice, `3` for the games of version 3, `4` for a bomb pot, `5` for the games of version 5, `6` for those of version 6, `7` for those of version 7, `8` at a table with cents, `9` with a straddle, `10` for those of version 10, `11` for those of version 11, `12` for those of version 12, `13` for those of version 13, `14` for those of version 14, `15` for those of version 15, `16` for those of version 16, `17` for one with rake, `18` for one with an auction, `19` for one with dice, `20` for those of version 20, `21` for those of version 21, `22` for a game that somebody put together, `23` for a dice bomb. A hand has the highest version that any word in it needs |
| `bomb` | from version 4, only in a bomb pot: the ante in chips. Written after `stakes` |
| `by_dice` | from version 23, only with `bomb`: `{"kind": "both", "numbers": [6, 1, 3]}`, the dice in the order of `seats`. See A dice bomb. Written after `bomb` |
| `places` | from version 24, only in a game with a pass, 2 up to one less than the number of `seats`: where the cards go, see `pass`. Left out it is 1. Written after `by_dice` |
| `cents` | from version 8, `true` or left out: amounts are hundredths. Written before `button` |
| `id` | optional. Hand id, up to 40 of `A-Z a-z 0-9 _ -` |
| `at` | optional. When it was played, epoch ms |
| `game` | the rules, below |
| `stakes` | `ante`, `small_blind`, `big_blind`, `bring_in`, `small_bet`, `big_bet`. All six, `0` where the game does not use it |
| `button` | seat number |
| `me` | seat of the player who saved it, or `null` |
| `seats` | `[{"seat", "name", "stack"}]`, seat numbers 0 to 9 rising, `stack` before any post |
| `complete` | `false` when part of the hand was not seen; then the last action is `gap` |
| `actions` | everything that happened, in order |
| `results` | `[{"seat", "stack"}]`, same seats, same order: stacks after the hand. `null` only if not complete and not known |

Never in a file: salts, seals, deck positions, table codes, person ids. There is no field for them, and unknown fields are refused.

### `game`
```json
{"key": "stud8", "name": "Stud 8 or Better", "limit": "fixed", "cap": 4, "forced": "bring_in", "hands": ["high", "low8"],
 "opens": ["low_card", "high_hand"],
 "streets": [{"name": "3rd street", "deal": "ddu", "board": 0, "draw": false, "bet": "small"}]}
```
| Field | |
|---|---|
| `key` | `td27 lhe o8 razz stud stud8 nlhe pineapple plo plo5 plo6 sohe sobacc sojack sodraw sodrawbacc auction auctionplo auctionbacc crayfish tictac tesseract drawmaha drawmaha49 omahabac omahajack drawmabacc drawmajack tictacbacc teamplo plo8 bigo irish`, or a new one. For a key we know, all rules must be exactly ours (`auctionplo` may have `lots` 3, see version 18). A hand with two boards has its own, like `plo_double` |
| `limit`, `cap` | `no`, `pot` or `fixed`. `cap`: bets and raises per street in a fixed game, `null` for none |
| `forced` | `blinds` or `bring_in` (with antes) |
| `hands` | what wins: one entry, or two for a split pot, high first; from version 5 up to three, from version 20 up to four. `high`, `omaha_high` and `omaha_low8` (exactly two hole cards), `low8`, `low_a5`, `low27`, `badugi`. Version 3: `own_high` (your own five cards), `bacc_left` and `blackjack_left` (what the three cards are worth that the Omaha hand does not use) Version 6: `line_high`: exactly two hole cards and the three of one row, column or diagonal of a square board of nine Version 12: `line_bacc` (as `bacc_left`, after the best line) Version 13: `own_points` (the sum of your own five cards) Version 21: `own_few` (the sum of your own five cards, and the fewest win) Version 14: `line4_high`: exactly two hole cards and any three neighbours of a square board of sixteen, across, down or diagonally Version 20: `omaha_rest`, `own_rest`, `bacc_rest`, `blackjack_rest` (`omaha_high`, `own_high`, `bacc_left`, `blackjack_left` with the last five of seven cards; the first two are for `holdem_two`) |
| `opens` | who acts first on the first street, and on later ones: `position low_card high_card high_hand low_hand` |
| `streets` | `deal`: cards to each player, `d` down then `u` up. `board`: community cards. `draw`: players may discard first; version 7: `"discard"`, on a street without betting: everybody throws one card away (two of four from version 25) and gets none, written in the order of the seats; version 10: `"split"`, the same, but they say which two cards are for Hold'em; version 16: `"pass3"`, everybody passes three cards on; version 19: `"die"`, a die is thrown before the betting. `bet`: `small` or `big`. Version 3: `none`, on a street with only a draw: no betting, and each player is dealt the new cards before the next one draws |

## Actions
The names and amounts are those of `hand.log` in docs/API.md. **Added** = chips moved from the stack by this action. **Street total** = the
player's whole bet on this street after the action. New here compared with the log: `deal`, `board`, `return`, `gap`, cards in `draw` and `show`, details in `win`.

| `type` | Other fields | `amount` | When |
|---|---|---|---|
| `ante` | `seat amount` | added; not part of the street's bet | before the first street, short if the stack is |
| `blind` | `seat amount` | added; counts as the seat's bet on the first street | after the antes |
| `street` | `name` | | starts a street. Bets so far go into the pot |
| `deal` | `seat`, `down` and/or `up` (lists) | | one action per player, left of the button first; after a draw, in the order they drew |
| `board` | `cards`, `run` after `run_twice` | | the new community cards only |
| `run_twice` | | | version 2: after the last `show`, before the next street. The rest of the board is dealt twice |
| `bring_in` | `seat amount` | added | first action of a stud hand |
| `fold` `check` | `seat` | | |
| `call` | `seat amount` | added, capped at the stack, and at what all-in opponents can match | |
| `bet` | `seat amount` | street total | nobody has bet on this street |
| `raise` | `seat amount` | street total ("raise to") | |
| `complete` | `seat amount` | street total | raising the bring-in, or a short all-in, up to a full bet in a fixed game |
| `draw` | `seat cards` | | the cards thrown away, `[]` for stand pat. All players draw, then the new cards are dealt; in turn if the street's `bet` is `none`. Version 3: `"open": true` when the one new card is dealt `up`; `draw_keep` follows |
| `draw_keep` | `seat keep` | | version 3: `true` keeps the open card, it stays up. `false` throws it away, and one more is dealt `down` |
| `discard` | `seat cards` | | version 7: the one card thrown away for good; two of four from version 25 |
| `split` | `seat cards` | | version 10: the two cards for Hold'em; the others are for Omaha |
| `pass` | `seat cards` | | version 16: the cards for the player `(places - 1) mod (n - 1) + 1` places to the left, counted among the `n` still in, so for the next one without `places`. One for each player still in, from the left of the button, and only after the last one do all of them move. With `??` it is not known which cards went, so from there on nobody knows who has the giver's other cards either, until somebody shows or passes them by name |
| `auction` | `lots` (lists of cards) | | version 18: once, when everybody has the cards of their own. The open cards in the middle: a lot for each player and one more |
| `bid` | `seat amount` | added; in the main pot, never a bet to match. `0` for no bid | version 18: everybody once, the highest first |
| `take` | `seat cards` | | version 18: in the order of the bids, a whole lot. The table saw it, so it is never `"??"` |
| `die` | `n` | 1 to 6, no chips | version 19: right after its `street`. The board card at this place, from the left and from 1, is out of play, on both boards if there are two. A 6 takes none, nor does a number that came before |
| `reshuffle` | | | folded and discarded cards become the deck again. Written before the street's deals. So a card of a folded hand can be out a second time; no other card can |
| `return` | `seat amount` | chips going back to the stack | the uncalled part of a bet, as soon as the betting is over; of the ante of a bomb pot with an auction, right before `auction`. Always written, never a win |
| `show` | `seat cards` | | at showdown: all the player's cards. After the first `win`: cards shown by choice, folded hands too |
| `muck` | `seat` | | at showdown, without showing |
| `rake` | `amount` | chips taken | version 17: once, before the first `win`, at most a tenth of the pots. Each pot gives `rake * pot / all pots`, rounded down, and the biggest (the first of them) what is left over; only then are pots cut into boards, halves and winners |
| `win` | `pot half seat amount hand`, `run` after `run_twice` | chips received | one per pot and winner (and run). `pot` 0 is the main pot. `half`: `high`, `low`, or `null` when not split. Older files of high-low games also have `null` where one hand won a whole pot. Version 3: `omaha` with `draw`, `bacc` or `blackjack`, by the game's `hands` after the first. `hand`: name such as `"Two pair"`, `null` if nothing was shown |
| `gap` | `board hands wins`, `board2` if run twice, `rake` if known, `dice` in a game with dice: all numbers that were thrown | | last action of an incomplete hand: what is known of the rest. `hands`: `[{"seat", "cards", "folded", "shown"}]`; `wins` as above |

Rules that follow, checked by both readers:
- All cards due are dealt before anyone acts. A street, showdown or win needs the betting to be finished and the uncalled bet returned.
- A player who can only check, because nobody is left to bet against, takes no action.
- When everyone is all in, the hands are shown first and the remaining streets follow.
- After `run_twice` the remaining streets come twice: first all of run 1, then the same `street` names again for run 2. Each `board` and `win`
  then has `run`, `1` or `2`. Cards dealt before `run_twice` belong to both boards and are written once. All cards come from one deck, so no card is on both runs.
  Each pot is halved between the runs, an odd chip goes to run 1, and wins may not take more than the run's half.
- Every pot is paid out in full, less the rake, and the stacks end as `results` says. `stack at start - put + won = stack` holds after every action, and at the end all `put` are all `won` and the rake.
- A `down` card is `"??"` unless the owner of the file could see it. What others showed is in `show`, not in their `deal`: that is how a card
  only you saw is told from one the table saw. Up cards, board cards and shown cards are never `"??"`.

## JavaScript, `/static/handfile.js`
```js
fromRecord(record) -> hand                        // throws HandError
steps(hand) -> [state]                            // one per action; throws HandError
verify(hand) -> null | {message, action}          // same checks, no states
parse(text) -> {hands, errors: [{hand, action, message}]}   // never throws; good hands are kept
stringify(hand | [hand], {anonymous: false}) -> text        // throws HandError rather than write a broken file
anonymize(hand) -> hand
GAMES (Map key -> rules), VERSION, LIMITS
```
In messages, `action` and `hand` count from 1; `null` means it is not about one. `steps()[i]` belongs to `actions[i]`.

A state is the table **after** the action. Objects are keyed by seat number:
```js
{n, type, seat, amount, all_in,          // the action; n counts from 1; all_in: it took the player's last chip
 street, board: ["7c"], boards,          // boards: only when run twice, [run 1, run 2], shared cards in both. board is run 1
 pot,             // pot includes bets on this street, less what has been won and the rake
 pots: [{amount, seats}],                // collected main and side pots
 bets, stacks, put, won,                 // {seat: chips}. bets: this street. put: this hand, less returned
 dice: [3, 5],                          // only with dice: what has been thrown. board keeps the cards that are out
 lots: [{cards, seat}], bids,            // only with an auction: who took which, and {seat: chips or null}. put has the bids too
 cards: {seat: [{card: "Ah" | null, up}]},  // up: the whole table sees it. Kept after a fold
 drew: {seat: [3, 1]}, folded: [seat], mucked: [seat], revealed: [seat],   // revealed: showed at showdown
 to_act, to_call,                        // who decides next, and the chips to add (0: can check; null: a draw, or nobody)
 done}
```
`to_act` comes from the next action in the file, so it is `null` before a deal, a new street or a win.

### `fromRecord(record)`
```js
{id?, at?, game: "nlhe", stakes: table.stakes, button, me: seat | null,
 players: [{seat, name, stack_start, cards, held?, end?, folded?, shown?}],
 board, boards?, kind?, bomb?, by_dice?, places?, double?, log: hand.log, wins: hand.wins, rake?, shown: {seat: cards}?, complete: true}
```
- Cards may be strings or the server's card objects; only `card` is read, `{"down": true}` becomes `"??"`. `stack_start` is before the blinds
  (`start` works too). `shown` is `state.shown` (`extra` works too).
- `cards`: the most you saw of that hand, in the server's order. For stud keep the up cards of players who folded: the server stops sending them.
- `held`: draw games only, your own cards after each number of draws: `[[before any draw], [after draw 1], ...]`, `null` for what you did not see. Gaps are filled from the entries around them where that is certain;
  otherwise your cards before the last draw stay `"??"`.
- `boards`, `kind`, `bomb`, `by_dice`, `places`, `double` and `rake` as in `state.hand`: a hand run twice, a flip, a bomb pot.
- `return` is worked out here, since the log has none. `results` too, unless `complete` is `false`.
- `complete: false`: `log` may stop anywhere or be empty. `board`, `cards`, `wins` and each `end` then go into the `gap`. End stacks that do not add up are dropped.

### Sharing without giving anything away
`anonymous` takes out `id`, `at`, `me` and all names (they become Seat 1, Seat 2 in seat order), and turns every down card the table did not see into `"??"`,
discards too. A hand by itself holds only what `me` could see, so opponents' unshown cards are never there to begin with.

## Python, `poker/handfile.py`
```
python -m poker.handfile check FILE     every hand: ok, or the action number and the reason. Exit code 1 if any is broken
python -m poker.handfile phh FILE       the first hand as PHH
```
`compile_hand(obj) -> Compiled(hand, steps)`, `loads(text) -> (hands, errors)`, `dump_hand(engine_hand, seat=None, names=None, shown=None, anonymous=False, cents=False) -> obj`, `dumps(hand | hands)`, `to_phh(hand)`.
PHH amounts are those of the file, so hundredths for a hand with cents. PHH knows only our games without `pineapple`, `plo5`, `plo6`, `sohe`, `sobacc`, `sojack`, `sodraw`, `sodrawbacc`, `auction`, `auctionplo`, `auctionbacc`, `crayfish`, `tictac`, `tesseract`, `drawmaha`, `drawmaha49`, `omahabac`, `omahajack`, `drawmabacc`, `drawmajack`, `tictacbacc`, `teamplo`, `plo8`, `bigo` and `irish` and complete hands (none run twice or with two boards), gives all odd chips of a pot to one winner, and refuses a few limit hands with a raise after a short all-in.
The steps equal the JavaScript ones. On top it replays the hand through PokerKit and refuses what the shape and the chip counts cannot show: acting out of
turn, a raise that is too small or not allowed, wrong blinds, a check nobody could make, a loser winning, a wrong split.
It checks fixed-limit games with a cap of 4 only.

## Flips
**A flip** needs no new words: the version its game has, `stakes.ante` is the flip's amount, every `stack` in `seats` is that amount too, or less for who had less, and `results` are what is left of
it. The chips a player did not put in are not in the file. A flip has no draw,
so in a game with one it is a variant: key `drawmaha_flip`, the rules of `drawmaha` without the `draw` street. The same for `drawmaha49_flip`, `drawmabacc_flip`, `drawmajack_flip` and `tictacbacc_flip`. In `pineapple_flip` everybody gets two cards, in `sohe_flip` six, the first two for Hold'em, and in those of its sisters seven, the first ones as if picked.
On two boards the key ends in `_flip2` where it would end in `_flip`, and else in `_double` as in any hand: `drawmaha_flip2`, `plo_double`. The name ends in ", double board" and `boards` is 2.
**A roll** needs none either: the call or fold it picked is an ordinary one, and the hands it opened are shown cards.

**A bomb pot** has `"bomb": 50`. Then every seat posts an `ante` of that much, or its whole stack; there is no `blind`; and nobody acts on the first street, which is there
for the `deal`s. An ante nobody could match goes back with `return` before the second street. `stakes` keeps the table's blinds, because `big_blind` is still the smallest bet, and
its `ante` must be 0. Only in games with blinds and a board. It cannot be written as PHH.

**A dice bomb** has `by_dice` too, with one number from 1 to 6 for each seat. `kind`:
- `"pay"`: a seat's `ante` is its number times `bomb`. `"cards"`: everybody's `ante` is `bomb`, and a seat is dealt as many cards as its number. `"both"`: both.
- Unequal antes are nobody's bet: they lie in the main pot, nobody has to match them, and everybody still in plays for all of it. Only a seat with too few chips for its number wins from each other seat at most as
  much as it put in; the rest is a side pot. What only one player could win is not put in at all, so the `ante` of the biggest number can be less than its number says, and there is no `return` for it.
- With `"cards"` and `"both"` the game is No Limit Hold'em, on one board or two, and the best five of all a seat's cards and the board count.

**A straddle** is `{"type": "straddle", "seat": 4, "amount": 20}` after both blinds. Only the third seat from the button, only twice the big blind, with three players or more, in a game with
blinds and no fixed limit, never in a bomb pot. The first street then opens left of the straddle, a call costs its amount, and the smallest raise adds as much again. Later streets are as ever.

`fromRecord` takes `bomb` from `hand.bomb`, and `cents` from `state.table.cents`.

## Imported files are not trusted
At most 8 MB, 2,000 hands (a browser keeps 1,000 a table, of about 2,400 characters each), 500 actions a hand, 10 seats, 10^12 chips, 40 characters in a name. Names are plain text: no control characters, no
bidi overrides. Show them with `textContent`. Every object is rebuilt field by field, so `__proto__` is just an unknown field.

## Examples
Shortened: `game`, `stakes`, `seats` left out. Whole files are in `tests/hands/`.

**Hold'em** (`nlhe-side-pot.json`): a short all-in, a side pot, an uncalled bet.
```json
{"type":"blind","seat":1,"amount":5}, {"type":"blind","seat":2,"amount":10}, {"type":"street","name":"preflop"},
{"type":"deal","seat":1,"down":["As","Ah"]}, {"type":"deal","seat":2,"down":["??","??"]}, {"type":"deal","seat":3,"down":["??","??"]},
{"type":"raise","seat":3,"amount":40}, {"type":"raise","seat":1,"amount":300}, {"type":"call","seat":2,"amount":190}, {"type":"call","seat":3,"amount":110},
{"type":"return","seat":1,"amount":100}
```
Seat 2 had 200 and adds 190 to the blind. Seat 3 had 150 and adds 110 to 40. Seat 1 gets back the 100 nobody can match.
Then the shows, three streets with their boards, and one `win` per pot.

**PLO** (`plo-pot-raise.json`): the same, with four down cards. A pot raise under the gun at 5/10 is `{"type":"raise","seat":3,"amount":35}`: to 35, all of it added.

**Run twice** (`nlhe-run-twice.json`): all in on the flop, a main pot of 75 and a side pot of 70.
```json
{"type":"run_twice"}, {"type":"street","name":"turn"}, {"type":"board","run":1,"cards":["Jd"]}, {"type":"street","name":"river"}, {"type":"board","run":1,"cards":["8s"]},
{"type":"street","name":"turn"}, {"type":"board","run":2,"cards":["Qd"]}, {"type":"street","name":"river"}, {"type":"board","run":2,"cards":["2c"]},
{"type":"win","run":1,"pot":0,"half":null,"seat":1,"amount":38,"hand":"One pair"}, {"type":"win","run":2,"pot":0,"half":null,"seat":3,"amount":37,"hand":"Three of a kind"}
```

**Stud** (`stud-showdown.json`): ante 4, bring-in 5, bets 20 and 40.
```json
{"type":"ante","seat":0,"amount":4}, {"type":"ante","seat":1,"amount":4}, {"type":"street","name":"3rd street"},
{"type":"deal","seat":0,"down":["Ah","Kd"],"up":["2c"]}, {"type":"deal","seat":1,"down":["??","??"],"up":["Td"]},
{"type":"bring_in","seat":0,"amount":5}, {"type":"complete","seat":1,"amount":20}, {"type":"call","seat":0,"amount":15},
{"type":"street","name":"4th street"}, {"type":"deal","seat":0,"up":["Kh"]}, {"type":"deal","seat":1,"up":["7s"]}
```

**Triple draw** (`td27-three-draws.json`):
```json
{"type":"street","name":"first draw"}, {"type":"draw","seat":0,"cards":["Kd","Ks"]}, {"type":"draw","seat":1,"cards":["??"]},
{"type":"deal","seat":0,"down":["3c","4h"]}, {"type":"deal","seat":1,"down":["??"]}, {"type":"check","seat":0}
```

**Drawmaha** (`drawmaha-open-cards.json`): one open card kept, two cards face down.
```json
{"type":"street","name":"draw"}, {"type":"draw","seat":1,"cards":["??"],"open":true}, {"type":"deal","seat":1,"up":["Jd"]}, {"type":"draw_keep","seat":1,"keep":true},
{"type":"draw","seat":2,"cards":["??","??"]}, {"type":"deal","seat":2,"down":["??","??"]}
```

**Omahajack** (`omahajack-bust.json`): in the side pot everybody is bust, so it all goes to the Omaha hand.
```json
{"type":"win","pot":0,"half":"omaha","seat":1,"amount":30,"hand":"Two pair"}, {"type":"win","pot":0,"half":"blackjack","seat":1,"amount":30,"hand":"12"},
{"type":"win","pot":1,"half":"omaha","seat":2,"amount":60,"hand":"Two pair"}
```

**Drawmajack** (`drawmajack-bust.json`): 44 chips in thirds, two odd ones to `omaha` and `draw`. Both players are bust, so the last third goes to the Omaha hand.
```json
{"type":"win","pot":0,"half":"omaha","seat":1,"amount":29,"hand":"Two pair"}, {"type":"win","pot":0,"half":"draw","seat":2,"amount":15,"hand":"Three of a kind"}
```

**Tic Tac Tomaha** (`tictac-lines.json`): the nine board cards lie in a square, in the order they are dealt: corners top left, top right, bottom left, bottom right; edges top, left, right, bottom; centre.
```json
{"type":"street","name":"corners"}, {"type":"board","cards":["Ks","7d","7h","2c"]}, {"type":"street","name":"edges"}, {"type":"board","cards":["Kd","9s","3h","7c"]},
{"type":"street","name":"centre"}, {"type":"board","cards":["Jd"]}, {"type":"win","pot":0,"half":null,"seat":1,"amount":40,"hand":"Four of a kind"}
```

**Tic Tac Tesseract** (`tesseract-lines.json`): sixteen board cards, four by four, in the order they are dealt: corners top left, top right, bottom left, bottom right; then the eight on the sides, and then the four in the middle, both in reading order.
```json
{"type":"street","name":"corners"}, {"type":"board","cards":["Ks","7d","7h","2c"]}, {"type":"street","name":"sides"}, {"type":"board","cards":["Kd","9s","3h","7c","4c","Tc","5s","6h"]},
{"type":"street","name":"middle"}, {"type":"board","cards":["Jd","8d","Qh","Ac"]}, {"type":"win","pot":0,"half":null,"seat":1,"amount":40,"hand":"Four of a kind"}
```

**Auction** (`auction-all-in-bid.json`): one card each, then the lots, the bids and the picks. The second bid is all that player had, and plays for all the bids.
```json
{"type":"deal","seat":4,"down":["Qh"]}, {"type":"auction","lots":[["As"],["2h"],["Ah"],["2d"],["4c"]]}, {"type":"bid","seat":5,"amount":84}, {"type":"bid","seat":0,"amount":27},
{"type":"take","seat":5,"cards":["Ah"]}, {"type":"take","seat":0,"cards":["2h"]}
```

**Crayfish** (`crayfish-dice.json`): all five board cards at once, then a die before each of the last two betting rounds. The 4h and the 2h are out, so the flush is gone. `crayfish-double-gap` has two boards.
```json
{"type":"board","cards":["Qs","Th","2h","4h","Kc"]}, {"type":"street","name":"turn"}, {"type":"die","n":4}, {"type":"street","name":"river"}, {"type":"die","n":3}
```

**Tic Tac Drawmabacc** (`tictacbacc-square.json`): the draw between corners and edges, then a third each for the line, the five cards and what the line leaves.
```json
{"type":"street","name":"draw"}, {"type":"draw","seat":1,"cards":["??"]}, {"type":"win","pot":0,"half":"omaha","seat":1,"amount":10,"hand":"Four of a kind"},
{"type":"win","pot":0,"half":"draw","seat":2,"amount":10,"hand":"Three of a kind"}, {"type":"win","pot":0,"half":"bacc","seat":1,"amount":10,"hand":"9"}
```

**Drawmaha 49** (`drawmaha49-points.json`): after the draw half the pot goes to the most points in hand, here three tens, a nine and a five.
```json
{"type":"draw","seat":1,"cards":["??","??"]}, {"type":"show","seat":1,"cards":["Ts","Th","9c","Tc","5d"]},
{"type":"win","pot":0,"half":"omaha","seat":2,"amount":15,"hand":"Two pair"}, {"type":"win","pot":0,"half":"points","seat":1,"amount":15,"hand":"44 points"}
```

**Crazy Pineapple** (`pineapple-discard.json`): each throws one card away after the flop betting; yours is known.
```json
{"type":"street","name":"discard"}, {"type":"discard","seat":1,"cards":["7s"]}, {"type":"discard","seat":2,"cards":["??"]}, {"type":"street","name":"turn"}
```

**PLO, double board** (`plo-double-showdown.json`): each board gets its cards in turn, and is half the pot.
```json
{"type":"street","name":"turn"}, {"type":"board","run":1,"cards":["Jc"]}, {"type":"board","run":2,"cards":["Jd"]},
{"type":"win","run":1,"pot":0,"half":null,"seat":1,"amount":45,"hand":"Three of a kind"}, {"type":"win","run":2,"pot":0,"half":null,"seat":2,"amount":45,"hand":"Three of a kind"}
```

**Simultaneous Omaha Hold'em** (`sohe-split.json`): six cards, and before the flop everybody says which two are for Hold'em. Yours are known, those of the others only once they show.
```json
{"type":"split","seat":1,"cards":["Ah","Ad"]}, {"type":"split","seat":2,"cards":["??","??"]},
{"type":"win","pot":0,"half":"omaha","seat":1,"amount":45,"hand":"Flush"}, {"type":"win","pot":0,"half":"holdem","seat":2,"amount":45,"hand":"Three of a kind"}
```

**Omaha 49 Pass** (`pass49-three-parts.json`): three cards to the left before the flop, two before the turn, one before the river. You know what you gave and what you got.
```json
{"type":"street","name":"first pass"}, {"type":"pass","seat":1,"cards":["3d","9s","Tc"]}, {"type":"pass","seat":2,"cards":["??","??","??"]}, {"type":"pass","seat":3,"cards":["4h","6d","Kd"]},
{"type":"street","name":"flop"}
```
At the end a third each for the best Omaha hand, the most points and the fewest.
```json
{"type":"win","pot":0,"half":"omaha","seat":1,"amount":64,"hand":"Flush"}, {"type":"win","pot":0,"half":"points","seat":2,"amount":63,"hand":"32 points"}, {"type":"win","pot":0,"half":"few","seat":1,"amount":63,"hand":"4 points"}
```

**SOHE Omahabac** (`sobacc-split.json`): seven cards, two for Hold'em, and the other five are an Omahabac hand.
```json
{"type":"split","seat":1,"cards":["Kd","Qs"]}, {"type":"win","pot":0,"half":"omaha","seat":1,"amount":30,"hand":"Flush"},
{"type":"win","pot":0,"half":"holdem","seat":1,"amount":30,"hand":"High card"}, {"type":"win","pot":0,"half":"bacc","seat":1,"amount":30,"hand":"9"}
```

**SOHE Omahajack** (`sojack-bust.json`): what the best Omaha hand leaves is over 21, so that hand takes two parts of three.
```json
{"type":"win","pot":0,"half":"omaha","seat":1,"amount":40,"hand":"Flush"}, {"type":"win","pot":0,"half":"holdem","seat":1,"amount":20,"hand":"One pair"}
```

**SOHE Drawmabacc** (`sodrawbacc-four-parts.json`): the five are drawn to after the flop, and there are four parts.
```json
{"type":"split","seat":1,"cards":["Ah","Kh"]}, {"type":"draw","seat":1,"cards":["Qc","2s"]}, {"type":"deal","seat":1,"down":["7h","Ac"]},
{"type":"win","pot":0,"half":"draw","seat":1,"amount":15,"hand":"Four of a kind"}, {"type":"win","pot":0,"half":"bacc","seat":1,"amount":15,"hand":"5"}
```

**A dice bomb** (`dicebomb-both.json`): 6, 1 and 3 rolled at 5/10, so 60, 10 and 30 go in and six, one and three cards come out.
```json
"bomb":10, "by_dice":{"kind":"both","numbers":[6,1,3]}
{"type":"ante","seat":1,"amount":60}, {"type":"ante","seat":2,"amount":10}, {"type":"ante","seat":3,"amount":30}
```

## Adding a game or an action
Files already saved must keep loading, unchanged, for good.
- **A new game** that fits the words above (Big O, badugi, 2-7 single draw, no-limit stud) needs a new `key` and its rules. No new version: files carry
  their rules, so the current reader replays it at once. Add it to `GAMES` in both readers, with a fixture. Never change the rules of a key that is in use:
  a house variant is a new key (`plo5`, `lhe_cap5`).
- **A new word** (an action, field, hand type, opening rule: a kill pot) makes a new version, as running it twice made `2`, the split pot games `3`, bomb pots `4`, three parts `5`, the square of nine cards `6`, the discard `7`, cents `8`, straddles `9`, the split `10`, two boards all along `11`, passing `16`, dice bombs `23` and passing further than to the next player `24`. Old readers then refuse the file with a clear message
  instead of replaying it wrongly. New readers keep reading the older ones by filling in what they meant.
- An action's meaning, above all what `amount` means, never changes. If it has to, it gets a new name.
- Both readers, the schema, this page and one good and one broken fixture change in the same commit.
