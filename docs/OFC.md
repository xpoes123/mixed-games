# Open-face Chinese

Pineapple open-face Chinese for two or three, `poker/ofc.py`. Rules and sources first, then how it sits at our table.

## The hand
- Five cards, all set. Then four times three cards: two set, one thrown away face down. A set card stays. Front 3, middle 5, back 5.
- Back >= middle >= front, or the hand is fouled. A front has three ranks to compare, so AA9 in front is under AA952 in the middle and AAT is over it.
- 1-6 scoring: a point for each row won, a tied row for nobody, 3 more for all three. Each pair of players is scored by itself.
- A fouled hand loses all three rows (6) to each hand that is not, and its royalties. Two fouled hands: nothing between them.
- Royalties, of which each pair pays the difference, also when a row is lost:

| | front | middle | back |
|---|---|---|---|
| pair | 66 1, 77 2, ... QQ 7, KK 8, AA 9 | | |
| three of a kind | 222 10, 333 11, ... AAA 22 | 2 | |
| straight | | 4 | 2 |
| flush | | 8 | 4 |
| full house | | 12 | 6 |
| four of a kind | | 20 | 10 |
| straight flush | | 30 | 15 |
| royal flush | | 50 | 25 |

- Fantasyland, progressive: queens in front without a foul bring 14 cards in the next open-face hand, kings 15, aces 16, three of a kind 17. They come all at once, 13 are set, the rest is thrown away.
- Staying there: three of a kind in front, or four of a kind or better in the back. Always with 14 cards. A full house in the middle, which some let count, does not.
- Order: left of the button first, the button last. The cards of a round are dealt to all at its start, so that people can think while they wait, and are set in turn.

### Where rules differ, what we took
| | taken | others |
|---|---|---|
| who gets to Fantasyland, with how many cards | QQ+, 14 to 17 | always 14 ("regular") |
| cards for who stays | 14 | as many as before ("ultimate") |
| the button while somebody is in Fantasyland | moves on as in every game, as other games come between | stays |
| what was thrown away | never shown, also not after the hand | opened at the end by some apps |
| two jokers in a row that would make five of a kind | not possible | a hand above all others |

### Jokers
Off by default. Two of them, 54 cards. A joker is any card that is not in its own row already; it may be one that lies elsewhere. It counts as what makes the best valid hand: first no foul if there is
a way, then the best back, the best middle under it, the best front under that. As a joker counts in one row only, what is best for a row is never worse for another. No five of a kind. A hand with a joker ties the
same hand without one. Royalties and Fantasyland count. What each was is shown on the card at the end.

### Sources
- Rules and scoring: [Wikipedia](https://en.wikipedia.org/wiki/Open-face_Chinese_poker), [Pagat](https://pagat.com/partition/openface.html), [Board Game Arena](https://en.doc.boardgamearena.com/Gamehelpopenfacechinesepoker)
- Apps: [Phenom Poker](https://phenompoker.com/rules/ofc/) (progressive, ultimate and jokers), [OFC Edge](https://ofcedge.com/) (the same variants)
- Read in search results only, as the pages did not load: [TonyBet](https://tonybetpoker.com/rules/specific-game-rules/fantasyland) and [Khelo365](https://www.khelo365.com/poker-online/open-face-chinese/progressive-pineapple), both 14 cards for who stays

## At our table
- `ofc`: `off`, `on` (with dealer's choice whoever has the button may pick it, one hand each time) or `only` (every hand). It is on in the presets Home game and Everything, off in Simple. The host sets it with what a point is worth (`ofc_point`, 0 is half a big blind) and `ofc_jokers`.
  Whoever picks it may take another value, up to 5 big blinds or the usual value if that is more, and the jokers or not.
- Two or three players. With more its tile is dim where games are picked and says "2 or 3 players", as a bank that has to wait does. At an `only` table the poker games are dealt then, and the log says so once; the fourth player waits for the next hand. If too many are there by the time it
  is dealt, the log says so and a poker game comes. At a practice table one of the bots sits the hand out.
- Chips move once, at the end, by the sum of a player's points: `pay` in `poker/ofc.py`, the only place that knows about running out. Who loses more than their chips pays the rest from their bankroll, as after a round with a bank: it counts
  as bought in, and the log and the end say how much. Only what is beyond the limit somebody set for themselves is not paid: the winners share what there is by what they won, the odd chips to the first from the left of the button, and the rest is
  said as missing. So a missing amount shows that somebody has a limit and has reached it. No limit can be lowered during a hand one plays.
- Fantasyland belongs to the person, not to the seat or the game: it waits for their next hand of open-face, whatever is played before it, also over a restart, and stands at their seat. Leaving the table ends it.
- Time: as other games, with the time bank. In Fantasyland the cards are set hidden, whenever that player likes; only when the others are done does a clock run for it, 30 seconds longer than a turn.
- Out of time, or gone: the cards are set by the bots' rule (`poker/ofcplay.py`), which never fouls when there is still a way not to. The hand of somebody who has left is played to its end and counts.
- No rake, no side games, no hand files; `state.ofc_past` has the last 10 hands, to go through step by step on the page (Ledger).

### How it looks (static/ofc.js)
- One table, the felt and rail picked for poker. Everybody's rows lie on it as a pyramid, 3 over 5 over 5, yours large, with your hand on the table's edge below them. A table with corners that round has room for two others side by side on a phone, so there the oval is squarer.
- A card is set by a tap on it and one on a box, in either order: a picked card is lifted, a picked box has a white edge (always the next free one of its row). Nothing is picked by itself. A second tap lets go. A tap on a card set this round takes it back, but not in its first 0.9 seconds, when a second tap on the same row is meant. With all set and the one left over picked, a tap on a set card makes them change places.
- Set appears only when it can be pressed, where the hand was. The card left over says "Goes away".
- Nothing on the table changes its place or size from the first card of a hand to its end, also when the match is over: `layout()` keeps the room for the result, and for the buttons of a match (`under`), free from the start. Fantasyland has its sizes for the whole hand too.
- A tag lies in the gap below its row and never over a rank or a suit; 11 px at least on a phone, 13 on a large screen. Both are measured by the checks.
- The end is told in steps, `story()` in static/ofctell.js: a foul first, with the rows that broke the order; then front, middle and back, the hands beside each other, who won, and in gold the royalties; a scoop; Fantasyland; what the points are worth; the chips.
  Every tag says what a row brought against all the others together, so with three the numbers of a player still add up to their points. Only what happens takes time: about 4 s for a plain hand, 7 s at most, and `show_time` in `poker/ofc.py` counts the same. A tap or a key goes to the end.
- The table of points opens with a tap on the result, and from there the end can be shown again.

## Matches
The usual way to play open-face here. At the poker table itself (host setting `ofc`) it is off in a new table and in all three presets, and the host may switch it on.
Several hands in a row for two or three, beside the poker game and on a page of their own: `poker/openface.py`, host setting `openface` (on in Home game and Everything, off in Simple; a table from before has it where it had flips on).
- Who challenges says what a point is worth (at first half a big blind) and the stop loss in points (at first 100). Everybody sees both before the yes, and neither changes in the match. A challenge lapses after 2 minutes, as a no. After a no the same person cannot ask them again for 5 minutes, after taking it back for one. One open challenge per person.
- The match is over for all, also with three, after the hand in which somebody is down by the stop loss or more. That hand is paid in full: 95 down, loses 30, pays 125. The most one hand can cost is 103 points against one other player and 206 against two (three rows, all three of them, 22 + 50 + 25 royalties), and a point can only be worth so much that the stop loss and that hand stay below the most chips there can be.
- Money comes from the bankroll, never from the stack. The stop loss has to fit into the own limit and is held from the challenge or the yes on, together with what was won since: so it cannot also be a rebuy. What the last hand costs beyond it goes on the ledger line even past the limit; the page says so before the yes. A limit that is too small is told to that person alone: for the others it is a challenge without an answer.
- A third player asks to join, both players agree, and they play from the next hand on.
- The line above the table is how far everybody is from the stop loss, and at the end why the match is over and who won what. Play again says the point and whether there are jokers; Other terms opens with the same terms, to change them.
- The next hand comes by itself. "Leave after this hand" ends it for that person. Fantasyland stays in the match, between hands of it; who leaves while owed one loses it, and so does everybody when the match is over: no extra hand.
- The poker game and the match have their own clocks and do not wait for each other. 60 seconds to set cards, 30 more in Fantasyland, 10 for who let the clock do it the last time. Who sets nothing in a whole hand is out.
- Connection lost: the clock goes on, nothing else happens. Leaving the table, being removed or only watching from now on: the hand that runs is set by the bots' rule and is paid, then they are out.
- The host ends the game or switches matches off: a hand that runs is played to its end, else the match is over at once. The table is closed, or something goes wrong in a match: the hand that runs counts for nothing, earlier ones stay paid.
- Restart: everything goes on, with the same deck and at least the usual time after a restart. Rollback to a version without matches: they are forgotten, finished hands stay in the ledger, what was held is free. A table with nothing but matches is an ordinary one there, everybody with an empty stack.
- Everybody at the table may look on, and sees what a watcher of a hand of open-face sees. Bots play only at a practice table for open-face (Practice in docs/SPEC.md), from what their seat is sent.
- A table with nothing but matches is a table like any other: same link, approval by the host, cookies, ledger, 30 days of results. There is no limit but the stop loss unless somebody sets one.

## Privacy
- Who is setting cards in Fantasyland is sent no row of anybody else until they have set theirs, so waiting for the others tells them nothing.
- The cards somebody has to set, what they threw away, and all of Fantasyland until the end are in that person's state only, and never in an error or a log. When it is over, the first two are in nobody's.
- That somebody in Fantasyland has set their cards changes nothing for the others, so they are sent nothing. It shows only once the others are done, by who is waited for. The game log says that such a hand was dealt, not when it was set.
- The deck is sealed as in every game: `seals` before the first card, 52 or 54 of them, and the page checks every card it is shown. A thrown away card stays sealed.

## Checks
`tests/test_ofc.py` (rules, payments, table; `tests/ofc_simple.py` is a second scorer that tries every card for a joker), `tests/test_privacy_ofc.py`, `tools/check_ofc.py` (pictures, five sizes). For matches `tests/test_openface.py`, `tests/test_privacy_openface.py` and `tools/check_openface.py`, where `tale` goes through the end of a hand step by step.
