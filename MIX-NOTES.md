# Notes for the merge of `mix`

## What has passed, and on which commit
**The whole suite passed on 5367622 in one run on the home server: 2,861 passed, 0 failed.** By file:
always_random 30, auction 21, away 14, bomb 46, bounties 33, broke 6, cents 20, chances 54, choice 27, crayfish 29, double 59, ending 44, engine 95, engine_playouts 23, evening 47, families 2, flip_game 35, flip_games 31, flip_roll 75, flip_stack 59, flip_vote 62, gamelog 21, handfile 246, host_settings 4, house 78, house_odds 7, ledger 50, limit 54, menu 25, menu_facts 162, menu_mix 5, new_tables 3, ops 5, own_games 1, own_table 32, pass49 32, pause 67, people 63, phones 13, pineapple 23, practice 15, privacy_auction 11, privacy_draws 10, privacy_hands 32, privacy_house 3, privacy_people 34, privacy_traces 4, rabbit 67, rake 42, random 20, recipes 28, review 49, roll_net 32, rules 4, run_twice 23, run_twice_table 24, seed 1, server 30, settle 3, sides 104, simul 46, sohe 14, split_games 81, straddle 44, sweat 62, sync 28, table 156, tesseract 63, throw 19, tictac 13, timing 19, update 5, watch 50, way_back 22.

After it, page only: 53f9026 (seven lines of layout in `table.js`) 1926b59 (one line in `review.css`) and the commit of this note (one line in `table.css`, and `tools/check_table.py`). Since 1926b59 only rules, menu_facts and review ran again: 215 passed.

What had failed on c2e199a:
- run_twice and bounties patched or faked something that has moved (`engine.READY`, a hand without `rules`).
- pause: three kinds of SOHE have three or four parts since sohe5 and tell them one after the other. The limit now grows by two seconds for each part beyond what it was written for; all other games keep theirs.
- sweat, `never_leak[sojack-7]`: asked to show a hand, the server said `stale` where the test wanted `illegal`. While the board may be run twice, one player who wants it once ends the hand at once, inside that same command. The test went on with what a page had been told before, and on a slow machine that is a hand which is over.
  Shown with a held clock in `test_a_refusal_is_the_same_for_everybody`; the race itself over sockets did not come again in the two runs that were finished. The test now takes `stale` only if the hand really is over.
  The order of the checks tells nobody anything: `stale` hangs on the number of the hand alone, the rest on settings and on who is in, has folded or lies open. All of that is in what every page is sent, and the answer is the same whoever asks about whomever.

- chances, `side_pots_in_chips[omahajack]` came and went on a busy machine: only the sampling. After a flop 561 boards can come and the page counts them all, unless it has worked for 900 ms (`TIME` in `static/chances.js`, there for slow phones). On a machine where it waits for its turn that time runs out early.
  Counted exactly for four deals, three ways: the engine, the page without the clock, and a scorer that uses nothing of ours. All 561 boards, the same chips to a hundredth, with pots in which all are bust, with ties, with a side pot of two. The same deals cut short after 40 boards were off by 500 to 2,600 of 100,000.
  For twelve deals the worst by boards counted: 300, 2.8 % of all pots; 150, 4.8 %; 40, 8.7 %. The test now stops the clock as its neighbours do, and keeps its bound of 3 chips. All 561 took 17 to 194 ms on this full machine, so somebody would need a very slow phone to see a sample.
- sweat: the whole file, 62, passed on 50fad56.

Other checks:
| Check | Commit | Result |
|---|---|---|
| `tools/check_recipes.py`: all 4,512 recipes with two and with the most players | 13366b0. In `poker/*.py` since: only `names` in every settings event of the log | 9,024 tables to the end, 0 problems |
| `tools/check_pace.py`: `h2-9`, `s5-draw-bid-five-bacc-jack`, `o6-9x2-most-few` | 4447a15 | ok, the last without its squid round, which that check could not play with five seats |
| `tools/check_table.py --own`, ends and live at 360x560: `s5-16`, `o6-9x2`, `o5-2x`, `o5-dice`, `s5-9x2`, `o6-16`; `h2-2x` ends only | 04e23b2, before sohe5 | ok |
| `check_table --own --only ends`, `s5-16` and SOHE Drawmabacc, five sizes | 5367622 | ok |
| `tools/check_hands.py`: `s5-draw-bid-five-bacc-jack`, `o6-9x2-most-few`, `o5-dice-pass-few`, `h2-2x` | 53f9026, the first again on 1926b59 | ok |
| `check_table --own`, everything: ends at five sizes and live at two for ten own games, plo, SOHE Drawmabacc, Tic Tac Bacc; run it twice; two boards | 1926b59 | 87 of 97 ok. The ten others: one real fault, the note of a first hand over the start of the hand line of five parts on two boards at 1366x768, repaired in the next commit. Six were the check, which did not know the parts, the streets or the split of own games: repaired, and all six pass; the EVs of five parts, run twice, agree with a full count. One (SOHE Drawmabacc at 1366x768) was measured while cards still flew and passed when run again. Two are left (SOHE Drawmabacc and Tic Tac Bacc live at 360x560): while a note stands on the table, "Drew 3" lies 7 px over the backs of the top seat's cards. That is a rule of `table.css` from before |
| `tools/check_pace.py`: `s5-2x-five-bacc-jack`, `o5-dice-pass-few` | 1926b59 | ok |

**Not run:** `check_history` with own games; `check_ui`, `check_together`, `e2e`, as BRIEF.md asks.

## Merges
In `mix`: auction3, pass3, crayfish, sohe5 to 613eeac, and main ec41f29. Main was merged through batch5, whose tree is the same: main alone has no common history since 6310fe5 and gives 54 conflicts. `worth()` in `static/table.js` is the side of `mix`, with fcfd31d in it.

## For `atonce`: a split at the same time, and recipes
How a street is played is not a part of the recipe. So: no new step, no toggle, no new key. All 4,512 keys and their rules stay as they are, and every SOHE game, also those that people make, gets it at once.
- Leave the street in `recipes.streets()` (and `rulesOf` in `static/recipes.js`) as it is: `("split", "", 0, "split", "none")`. These rules stand in every hand file, and a reader checks that they are exactly those of the key. Change the word and all files with a split become unreadable or need a second set of rules.
- Say it in one place in `games.py`, beside `passing()`: which entries for the draw everybody answers at the same time (`"split"` and `"pass3"` ...). Let `Hand.to_pass`, `Hand._passing`, the waiting in the table (`self.passing`) and the page ask that, not a name of a game. What differs between the two is the end: a pass moves cards to the next player, a split only turns the own ones round.
- Ask `kind.cut` for how many cards, never a list of games: own games like `s5-2x-draw-five-jack` split as well. `tests/test_recipes.py` and `tools/check_recipes.py` find a place that was forgotten: run `check_recipes.py --every 25` at least.
- In the hand file the splits may then come in any order of seats. Loosen only that check, in both readers, and say it in docs/HANDS.md as a new version, for an old reader refuses such a file.
- A hand stored in the middle of a split: its choices are replayed in the order in which they came, so an old one, in turn, still loads if any order is allowed. No new number in `CHANGED`. The version before cannot load one that is out of turn, and gives the bets back, which is what we want.
- Privacy: until all have chosen, others may see who has chosen at most, as with passes. `players[].split` is that already. `tests/test_privacy_hands.py` takes `to_act` null for "everybody is all in, hands may be open" in several places and knows the passes as an exception (`passing`). A split at the same time must be one too, and hands of players who are all in must stay closed until the last has split.
