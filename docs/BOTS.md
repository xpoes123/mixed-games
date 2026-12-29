# How the bots play, and how they are held against people

`poker/bots.py` gets what its seat is sent and nothing else. `poker/odds.py` deals the rest of the hand 40 to 400 times (a fixed amount of work, so about 5 ms a decision on a desktop, 10 to 15 ms with
draws and six players; choosing what to throw away takes the longest, up to 75 ms) and says what share of the pot the cards get on average and how often all of it, over all parts, boards, dice, draws and passes. The others are dealt any cards,
or the best of a few hands if they bet, raised or drew few cards. The rest is character:

| Name | Character | |
|---|---|---|
| Ada | the solid one | plays fewer hands, calls when the price is right, bets good hands |
| Bruno | the splasher | raises most hands first, bluffs, looser after a big loss |
| Cleo | the caller | in nearly every hand, seldom raises, wants to see it |
| Dmitri | the quiet one | hardly ever raises, and then has it |
| Esme | the regular | knows split pots: likes a hand that can win every part, gives up one that can only win one |
| Felix | the other splasher | as Bruno, a little calmer |

What a new game needs: nothing, if it is a recipe. A new part of the pot is asked of its hand type in hands.py, which is slow; write it into odds.py too (`_OWN` or `_LEFT`) and `tests/test_odds.py` compares the two.

## Beside people
`tools/playstats.py` counts totals from the game log on the server, opened read only, without names, ids or tables; `tools/action.py` counts the bots with the same functions.
One real evening is nearly all there is: 235 hands with bets on Dec 28 2026 (and 12 the day before), ten people, six of whom played most of them, stacks around 500 big blinds, with a squid or stand-up side game most of the time, which makes
everybody looser. So this is how these friends play, not how people play. In percent, the people with the range the true number is in 19 times of 20; bots at four seats and 400 big blinds, average of nine games:

| | People | Bots |
|---|---|---|
| come in before the flop | 92 ± 2 | 86 |
| raise first | 73 ± 6 | 38 |
| face a raise before the flop: fold / call / raise | 7 / 74 / 20 (± 3) | 18 / 69 / 13 |
| bet when nobody has | 31 ± 2 | 33 |
| face a bet later: fold / call / raise | 30 / 59 / 11 (± 3) | 32 / 60 / 8 |
| hands shown down | 74 ± 6 | 79 |
| hands with somebody all in and called | 40 ± 6 | 18 |
| size of a bet, average, in pots | 0.8 | 0.8 |
| average pot in Drawmabacc, big blinds | 347 | 447 |

What differs: the people raise first twice as often and get all in twice as often. Left so on purpose, since a side game and one evening should not set it; `open` in `CHARACTERS` is the number to turn.
From elsewhere: the average player of a live 1/2 game in Las Vegas comes in with 37 % of hands, online 22 % ([PokerNews](https://www.pokernews.com/strategy/donkey-poker-do-you-play-too-many-hands-27182.htm), one author's count), so in Hold'em alone
the bots throw away more than in the other games. The most common mistake in split games is to overplay a hand that can only win half ([Card Player](https://cardplayer.com/cardplayer-poker-magazines/66429-the-venetian-resort-las-vegas-33-4/articles/23913-split-pot-games-the-basic-principles)): all but the regular do.

## How much action a game makes
`tools/action.py [games] --deals 60 --stack 100 --json out.json`: one line per game with 3 and with 6 players. `SCORE` in it says what the score is made of. Compare games with their ±, and only at the same number of players.
