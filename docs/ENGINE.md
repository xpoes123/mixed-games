# Engine: exact shapes

`from poker.games import GAMES, ORDER, Stakes` and `from poker.engine import Hand, IllegalAction`

- `ORDER` = `["td27", "lhe", "o8", "razz", "stud", "stud8", "nlhe", "pineapple", "plo", "plo5", "plo6", "teamplo", "plo8", "bigo", "irish", "sohe", "sobacc", "sojack", "sodraw", "sodrawbacc", "auction", "auctionplo", "auctionbacc", "crayfish", "tictac", "tesseract", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc", "pass49"]`. `GAMES[key]["name"]` is the display name.
- **What can be played is every recipe whose parts go together (docs/MIX.md): the games with a name, `READY`, and those that people put together, by their key, like `s5-9-draw-five`.** `games.game(key)` has the facts of any of them (seats, two boards, the draw ...);
  the sets `READY`, `SEATS`, `DOUBLE`, `ONCE`, `SPLITS` are the same facts for the named ones only, for tests and tools. Any other key raises `ValueError("game not ready")`. Everything below about limit, stud and draw games is the planned shape, coded but not tested.
- `Stakes(small_bet=20, ante=4, bring_in=5, small_blind=5, big_blind=10)`. Whole chips.
  Limit games bet `small_bet` early and twice that late; their blinds are `small_bet // 2` and `small_bet`.
  Stud games use `ante` and `bring_in`. NLHE and PLO use `small_blind` and `big_blind`.
  `Stakes(**dict)` and `dataclasses.asdict(stakes)` convert. Bad values raise `ValueError` with a fixed message.
- `Hand.new(...)` needs 2 to 6 distinct seats, every stack at least 1, button on one of the seats. Otherwise `ValueError`.
  `games.SEATS[key]` is how many players one deck serves with two whole boards, nothing burned: `(52 - 2 * BOARD[key]) // cards each`, so `nlhe` 21, `pineapple` 14, `plo` 10,
  `plo5`, `omahabac`, `omahajack` and `pass49` 8, `plo6` and `sohe` 7, `tictac` 8. `tesseract` 9, with one board: two of sixteen cards do not go into a deck with six players. `drawmaha`, `drawmaha49`, `drawmabacc`, `drawmajack` and `tictacbacc` 6, because discards have to come back. `sobacc` and `sojack` 6: 42 cards and two boards are the whole deck. `sodraw` 6: 42 and a flop leave 7 for the draw, then discards come back. More are refused too, whatever the table allows.
  **A new hand can already be `done`** (blinds or antes put everyone all in). Check `done` after `new`, not only after `act`.

## Rake
- `Hand.new(..., rake=(percent, cap))`, never in a flip: else `ValueError("bad rake")`. In the dump as `rake`, left out without one. `hand.raked` and `view()["rake"]` (only when done and above 0) say what was taken.
- `_State._begin_chips_pushing` is the one way to every payment, showdown or fold, and works it out there; `_State.pots` then gives PokerKit pots that are smaller by `rake_shares`. PokerKit's own `rake` is asked pot by pot, while betting goes on too,
  so it cannot hold one cap for the hand. `wins[]` are after rake, `view()["pot"]` is before it. `rake_of` and `rake_shares` exist a second time in static/ending.js.

## Two boards all along: `double`
- `Hand.new(..., double=True)`, for the games in `games.DOUBLE` (all but `tesseract`, whose board is too big for two, and `sodraw` and `sodrawbacc`, where two flops would leave the last to draw too few cards but their own discards) and never in a flip: else `ValueError("bad double")`. `view()["double"]` is true then, and missing in every other hand. In the dump as `double`; dumps without it load as false.
- PokerKit's `starting_board_count` is 2. Each street is dealt to the first board, then the second. `view()["boards"]` is always there, `wins[]` have `run` as after `run_twice`.
- `waiting` is never `"runs"`. Each half of a pot is split into its parts as in a hand run twice, so the five cards you hold count once for each half: one part in all.
- Enough cards: six players hold 30 and the flops take 6, so 16 are left for the draw, and then the discards of the others come back. A test has everybody throw all five away.
- `rest_of_board()` gives the rest of the first board, then of the second.

## Streets on which you pick: Crazy Pineapple, Simultaneous Omaha Hold'em, with six or seven cards
- A street whose `draw` is a word, `"discard"`, instead of true: no betting, nobody gets a card, everybody acts with `cards` = the positions picked, at the same time and in any order: `to_act` is None, `to_pass` has the seats still to choose,
  `turn` and `log` stay as they are until the last one has, `players[].ready` says who has. The same as for the passes of Omaha 49 Pass (`_choosing`, `_choose`). The log then has them in the order of the seats.
- `legal(seat)` then has a seventh key, `"pick": {"do": "discard", "count": 1}`; everything else is off. `Hand.usual_pick(seat)` is what to send for somebody who does not choose (`hands.usual`). SECRET.
- `log`: `{"type": "discard", "seat"}`, nothing more. The card leaves `held` and is in no view, its owner's included.
- `"split"` is the other one, with the cards for one of the two hands: in `sohe` two for Hold'em. They move to the front of `held`, and `players[].split` is true from then on. `_sorted` keeps the two parts apart, so an open hand
  shows the split; until then nobody else is told more than that it was done. The hands are `HoldemTwoHand` and `OmahaFourHand`, `half` is `"holdem"` and `"omaha"`.
- `games.SPLITS` = `{game: the hand type of the picked cards}`; its `cut` is how many are picked, and nothing else in the engine, the bots or the table knows the number. It is two in all of them.
- With seven cards the other five are a whole game: `sobacc` omahabac, `sojack` omahajack, `sodraw` drawmaha, `sodrawbacc` drawmabacc. The hand types are those without the first two cards (`hands._Rest`), with `HoldemTwoHand` in second
  place, and the streets of that game follow the split. All of it comes from the recipe.
- With a draw it comes after the flop's betting: `legal()["draw"]` is `{"max": 5, "open": True, "from": 2}`, and a position before `from` is `bad_cards`.
- `dump()["v"]` is 2 for these games. Until Dec 28 2026 three of them split 3 and 4 cards, or had no Omaha part: `Hand.load` refuses such a hand, and the server cancels it and gives all bets back.
- `games.may_reshuffle(game, players, more)` says whether the deck can run out. `static/families.js` has the same as numbers of players; a test compares them and plays every case.
- All-in hands are shown, and `ask_runs` asks, only after the last pick. `rest_of_board()` works, also before the pick: it uses no cards.

## Streets on which everybody passes cards: Omaha 49 Pass
- `games.PASSES` = `(3, 2, 1)`; the streets have the draw `"pass3"`, `"pass2"`, `"pass1"`, and `games.passing(draw)` is the number.
- Nobody is `to_act`. `hand.to_pass` has the seats that have not chosen, `legal(seat)` gives their `pick`, `act(seat, "pass", cards=[...])` is taken in any order. `turn` counts the choices only when all are in.
- `Hand.new` draws `places`; `view()["places"]` has it in a game with a pass, and `games.seats_over(places, players)` says how far that is among those still in.
- With the last one all cards move together to `next_to(seat)`. PokerKit has no such move: `_State.passed(hands)` sets the hole cards, after asserting that they are the same cards as before, and marks everybody as standing pat.
  `held` moves along, so seals and salts stay with their cards.
- `usual_pick(seat)` draws the cards by chance. `passed` keeps who gave what to whom, for `view(seat)` of those two only.

## Tic Tac Tomaha
- Nine board cards on the streets `corners`, `edges` and `centre`. `hands.LINES` has the eight lines of the square as places in dealing order; the page has the same list in `table.js` and
  `review-worker.js`. `hands.LineHand` is a PokerKit hand type like any other, so pots, showing, flips and rolls need nothing special.
- `games.ONCE`: the table does not ask to run these games twice, because a phone has no room for a second square. The engine could, if the deck holds a second board: otherwise `ask_runs` does nothing.

## Tic Tac Tesseract
- Sixteen board cards, four by four, on the streets `corners` (4), `sides` (8) and `middle` (4). `hands.FOUR` says in which column and row each card lies, in dealing order: the corners as above,
  then the sides and then the middle in reading order. `hands.LINES4` has the 24 lines: any three neighbours across, down or diagonally, never three with a gap. `hands.Line4Hand` is `LineHand` with these.
  The page has both lists in `review-worker.js`; a test compares them.
- No card is burned. Six players with four cards and the board take 40 cards, so the deck never runs out and a rabbit hunt always has all sixteen.

## Auction
- `games.AUCTIONS`: the games that have one, `games.MOST_BID`: big blinds. `hand.auction` is `None` in other games and in a flip. The street's cards are dealt as "dd" or "dddd" to PokerKit, but only once all have picked: until
  then `held` has all but one, and `auction["lots"]` the open cards.
- `hand.waiting`: `"bids"` = call `bid(seat, amount)` for each of `unsaid()` and then `close_bids()`; who has said nothing bids 0. `"look"` = everybody has picked, call `deal_next()` to turn them over. In between
  `to_act` is who picks and `legal()["take"]` the numbers of the open cards left: `act(seat, "take", cards=[number])`. `usual_lot()` is what the server takes when time is over.
- `turn` does not count a bid, or it would say more than that one came; closing the bids, each pick and the turning over count one each.
- Bids are taken from the stacks by `_State.take_bids` and counted in the main pot through PokerKit's effective antes, so nobody has to match them. The order of the picks is in the dump: equal bids are not drawn again at a load.
- `dump()` calls Auction Omaha `auctionplo_3`. A dump that says `auctionplo` is from a version in which three cards were picked: `load()` refuses it, and the table gives the chips back. That version refuses ours.
- Six players need 13 cards for Hold'em and 25 for Omaha before the board. The deck never runs out, also with two boards.

## Crayfish
- `games.DICE` = `{"crayfish": 2}`: how many dice a hand has. A street whose `draw` is `"die"` deals no card. For PokerKit it is a street with one unknown board card, so an all in stops before it as before a turn card;
  `_State.whole_board(run)` is without those, and `_State.get_board_cards(run)`, which every ranking uses, also without what the dice took out.
- The numbers are drawn by `_new_dice` with `secrets` before the deal and sealed like the cards, at 52 and 53 as `"d3"`. They are in `dump()["dice"]`: SECRET, like the decks. A view has those that were thrown.
- After a betting round the next die comes by itself. When nobody can bet any more, `hand.waiting` is `"throw"`: call `deal_next()` for each. That state says nothing about the number, and the time until the call is the same for all of them.
- With two boards one die counts for the same place on both. `games.ONCE`: never run twice, for the board is already there.
- `rest_of_dice()`: those that did not come, once the hand is done. SECRET, as `rest_of_board()`. In a flip both are thrown one by one as well.

## Teams of two: Team PLO
- `poker/teams.py: TeamHand` has the interface of `Hand` for the table and is made by `hand_class(game)`. Inside it (`one`) an ordinary hand of Omaha is played by two or three seats with four cards each, and the chips of one partner. `engine.py` knows nothing of teams.
- `teams_of(seats, button)` says who plays with whom and in which order. `partner(seat)`, `to_act` (who decides now), `stand_in(seat)` (that one is away: the partner decides from here on; `False` when both are).
- `view(seat)` doubles the pots, and gives each partner their own two cards by the order of the deal. What a richer partner cannot bet is in `aside` and in their `stack`.
- `log`: what the one who decides does, with their seat, followed by `{"type": "join", "seat", "amount"}` for the partner's chips after a call, bet or raise, `amount` being what they add; a fold is there for both. Antes, blinds, `show`, `muck` and `win` come for both.
- `dump()` is SECRET like that of a `Hand`, with the seats of people and the actions, also `"away"`. A version without teams refuses it, and the table gives all bets back.

## Run it twice
`Hand.new(..., ask_runs=True)` stops the hand when everybody is all in, two or more hands are live (and shown) and board cards are due.
- `hand.waiting`: `"runs"` = call `choose_runs(1)` or `choose_runs(2)`; `"deal"` = it runs twice, call `deal_next()` for each further street; else `None`.
  While waiting `to_act` is `None`, `done` is false and `legal()` is all off. Each call adds 1 to `turn` and is in the dump, so a load resumes at the same point.
- `choose_runs(1)` deals the rest at once, exactly as without the question. `choose_runs(2)` deals the first street of run 1. All of run 1 comes, then all of
  run 2, from the same deck in order: no reshuffle, no burn. PokerKit does the runouts; `_State.run_twice` starts them, because its own
  question is off in tournament mode, which we need so that everyone shows.
- `view()["boards"]`, only when run twice: two lists of CARDs, shared cards in both. `board` stays run 1. A card of run 2 is in no view before it is dealt.
- Each pot is halved, odd chip to run 1. Inside a run everything is as usual: high and low, ties, odd chips left of the button.
- `wins` then have `"run": 1 | 2`, also when one hand won both. `log` gets `run_twice`, `run` on each later `street`, and one `win` per run, pot, half and seat
  (`{"type", "run", "pot", "half", "seat", "amount"}`) instead of one per seat. `rest_of_board()` is `[]`.

## legal()
Always these six keys, and `pick` on a street on which you pick (above). For nobody to act, all are off (`false`/`null`).
```json
{"fold": true, "check": false, "call": 40,
 "raise": {"kind": "raise", "min": 80, "max": 80, "pot": null}, "draw": null, "draw_keep": false}
```
- `call`: chips to ADD now, already capped at the stack. `null` when there is nothing to call.
- `raise`: `null`, or `kind` = `bet`, `raise` or `complete`. **The action sent must equal `kind`.** `min`/`max` are totals for
  the street. `min == max` in limit or when only an all-in fits. `pot` is the pot-size total (NLHE and PLO), capped to `min..max`.
- `draw`: `{"max": 5, "open": true}` on a draw, and everything else is off. Stand pat is `draw` with `cards: []`. `open`: a single card may be taken face up.
- `draw_keep`: true when the player has been dealt an open card and must keep or refuse it. Everything else is off.
- `fold` is true on every betting turn, even when check is free, with one exception:
  **the stud/razz bring-in cannot fold or check.** It gets `fold: false, check: false, call: <bring-in>` and a `complete`.
  So the timeout rule is: `usual_pick()` if `pick`; draw `[]` if `draw`; keep if `draw_keep`; else check if `check`; else fold if `fold`; else call.
- A player who can only check because nobody is left to bet against is checked automatically, no turn is offered.
- Kick or leave: when their turn comes, fold if `fold`; on a draw the same as on timeout; on a bring-in send `call`.

## act(seat, action, amount=None, cards=None, flag=None)
`amount` only with bet/raise/complete (may be omitted when `min == max`). `flag` only with `draw` (true: deal the one new card open) and `draw_keep` (true: keep it). `cards` only with `draw`, `discard`, `split` and `pass`: distinct 0-based positions
in your own `cards` list. `IllegalAction.code` (also `str(e)`), checked in this order; nothing changes when raised:

| code | when |
|---|---|
| `hand_over` | the hand is done |
| `not_your_turn` | seat is not `to_act` |
| `unknown_action` | not one of the actions |
| `not_allowed` | real action, not legal now |
| `bad_amount` | missing, not an int, out of range, or sent with an action that takes none |
| `bad_cards` | missing, not a list of distinct valid positions, or sent with another action. Also a wrong `flag` |

## view(seat)
Safe to send to that seat as is. `None` gives the public view. Same keys for every viewer and every game.
```json
{"hand": "h1", "game": "stud", "name": "Seven Card Stud", "button": 3, "turn": 7, "to_act": 2, "done": false,
 "street": "4th street",
 "board": [CARD],
 "pot": 120, "pots": [{"amount": 80, "seats": [1, 2]}],
 "players": [{"seat": 1, "stack": 960, "bet": 20, "folded": false, "all_in": false,
              "shown": false, "mucked": false, "drew": [3, 1], "cards": [CARD]}],
 "wins": [],
 "seals": [["64 hex", "... 52 of them"]],
 "log": [{"type": "call", "seat": 2, "amount": 20}]}
```
- CARD you may see: `{"card": "Td", "deck": 0, "i": 17, "salt": "32 hex"}`. Your own cards also have `"visible"`: true if the
  others can see it now (up card, or shown). CARD you may not see: exactly `{"down": true}`.
- `players` is in dealing order: left of the button first. `cards` is `[]` for others' folded or mucked hands. You always keep
  your own, also after folding, until the hand object is dropped; that is where the server gets cards for a voluntary `show`.
  Sort shown cards before broadcasting: the order of your own hand tells which cards were drawn last.
- `pot` includes bets on the street; `pots` is the collected main and side pots. After the end `pots` is `[]` and `pot` is what was won.
- `drew`: cards replaced per draw so far, 0 for pat. Counts are all anyone else learns.
- `wins`: empty until done, then `{"pot": 0, "half": null, "seat": 1, "amount": 60, "hand": "Two pair"}` per pot and winner. `half` is `"high"`, `"low"` or `null` (not a split game, or one hand won it all). `hand` is `null`
  without showdown. An uncalled bet goes back to the stack and is not a win.
- `log` types: `ante blind bring_in fold check call bet raise complete` with `seat` and `amount` (`null` for fold and check);
  bet, raise and complete amounts are street totals, others are chips added. `draw` with `seat`, `count`; `street` with `name`;
  `reshuffle` with `deck` and `of`, what went back in, which everybody can count: `"discards"`, `"folded"` or `"both"`; `show` and `muck` with `seat`; `win` with `seat`, `amount`. Never a card, except the one in `draw_open`.

## Drawmaha, Drawmaha 49, Omahabac, Omahajack, Drawmabacc, Drawmajack
- PokerKit deals all the new cards of a draw at once, after everybody has discarded, and it always bets after a draw. So the draw of Drawmaha is a street of its own with bet
  `"none"`. `_State.quiet` holds such streets: they skip the betting, and there a player gets the new cards before the next one draws.
- An open card is not given to PokerKit until it is kept. `Hand.offer` has it; a refused one goes straight to the discards.
- New deck: everything that is not on the board or in a live hand, without the discards of this draw unless nothing else is left, and never a card to somebody who threw it
  away in this draw. With six players 19 cards are outside the hands and the flop, 18 with the four corners of `tictacbacc`, so there is always another one.
- `hands.py` has the hands of the other parts as PokerKit hand types: pots, side pots, runs and showing work as in any split game. A bust hand is no hand, as a missing low is in Omaha 8.
- A pot has as many equal parts as the game has `hands`, two or three. `_State._parts` corrects PokerKit in two things: odd chips go one each to the first parts, and a part
  nobody has a hand for goes to the first part whole. Players who win two parts in a row together share them as one.
- `games.CHANGED` has the number of its rules for a game whose rules have changed (`pass49`: 2, until then it had no part for the fewest points). `dump()` writes it as `v`, and `load()` refuses a hand with another
  one with `ValueError`: the server then cancels that hand and all bets go back.
- `wins[].half` is `"omaha"`, `"draw"`, `"bacc"`, `"blackjack"`, `"holdem"`, `"points"` or `"few"`, also when one hand won everything. `null` if all others folded.
- `log`: `draw` has `"open": true` for an open card, then `draw_open` with `seat` and `card` (a CARD, public) and `draw_keep` with `seat` and `keep`.

## rest_of_board()
Only when `done`, else `ValueError`. The board cards that would have come, in the order they would have been dealt (nothing is burned), as
CARDs. `[]` if the board is complete, the game has none, a draw was still to come, or the deck ran out. SECRET until a player asks for them; the server sends them only then.

## Seals
`seals[deck][i] = sha256(salt (16 raw bytes) + bytes([i]) + card (2 ASCII chars, "Td"))` in hex.
Cards are dealt from random positions, so `i` says nothing about when a card was dealt.
Usually one deck. If a draw runs out, a second list appears and **all 52 cards are resealed**, held ones too, with new salts and
positions, and every visible card then points to the newest deck. Otherwise the deck number of a shown card would reveal that it was drawn late.

`Hand.new(..., flip=100)`: everyone's ante is 100 and nobody has a decision. The hand is `done` when `new` returns, all cards shown. `stacks()` and `view()`
count the chips kept aside, `view()["kind"]` is `"flip"`. Who has less puts in all they have, with side pots. Two players must have the amount.
Streets with a draw are left out, so in the Drawmaha games the five cards dealt count. Crazy Pineapple deals two cards then (`games.flip_streets`), and in Simultaneous Omaha Hold'em the first two of the six are for Hold'em.

`Hand.new(..., bomb=50)`: everyone antes 50, or their whole stack. No blinds; the first street only deals, so the first decision is on the flop, left of the button. `stakes.big_blind`
is still the smallest bet. `view()["bomb"]` is the amount, `null` in every other hand. Not together with `flip`, and only in games with a board: `ValueError("bad bomb")`.

`Hand.new(..., bomb=10, by_dice="both")`: a dice bomb, pot limit even where the game has no limit. Everybody's die is drawn with `secrets` before the deal and sealed behind the game's own dice. `"pay"`: each antes their number times `bomb`; `"cards"`: each gets as many cards as their number;
`"both"`. The last two only in `nlhe`: `ValueError`. `view()["by_dice"]` has the kind, the seals and all dice from the start. PokerKit trims unequal antes to what others match and makes side pots of them, or with
`ante_trimming_status=False` puts all of them into one main pot, also for somebody all in with one chip. We use the second, take the parts that only one player could win out before (`paid`), and cut the pots ourselves for those who were short (`cut_pots`).

`Hand.new(..., straddle=True)`: the player left of the big blind also posts twice the big blind, logged as `straddle`, and acts last on the first street. The first raise is to twice the straddle or more; later streets
have the usual smallest bet. With 3 players or more, more chips than the straddle, blinds and no fixed limit, no `flip` or `bomb`: else `ValueError("bad straddle")`.

`hand.last_call`: true when the player to act faces a bet on the river and nobody acts after them, so a call or a fold ends the hand. Only then `open_hands()` turns
every hand still in face up for good: `view()` gives their cards to everyone, also if they then fold or muck. `opened_cards()` lists those the showdown did not show.

## dump() / load(d)
SECRET: holds every card. `{"v": 1, "id", "game", "seats": [[seat, stack]], "button", "stakes": {...},
"ask_runs": false, "flip": null, "bomb": null, "straddle": false, "decks": [{"cards": [52], "salts": [52 hex], "order": [52 ints]}], "actions": [[seat, action, amount, cards]]}`, with the `flag` as a fifth item if there was one.
A dice bomb also has `"by_dice": "both", "numbers": [{"n": 6, "salt": "…"}]`, and `_dicepot` behind its `game`, so that an older version refuses it. `actions` also holds `[null, "runs", 1 or 2, null]` , `[null, "deal", null, null]` and `[null, "open", null, null]`. Dumps without `ask_runs`, `flip`, `bomb` or `straddle` load as false and null.
`load` replays the actions, so a dump must not outlive a rules change: finish live hands before deploying one.
When `done`, store `view(None)` as history and delete the dump. `view(None)` holds no salt or card beyond what was shown.
Engine exceptions never carry cards. `RuntimeError("engine: ...")` means a bug: reload the hand from the last stored dump.
