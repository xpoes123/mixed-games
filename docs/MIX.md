# Games as recipes

A game is a recipe: cards, board, steps, parts of the pot, limit. The games with a name are recipes too. What there is and what does not go together is data in one place,
`poker/static/recipes.js`, read by the page and by `poker/recipes.py`. `tests/test_recipes.py` asks both about every set of toggles.

    from poker.recipes import recipe, of, key_of, rules, against, fits, seats, doubles, every
    r = recipe("omaha5", steps=["draw"], parts=["five", "bacc"])   # the part of the cards, omaha, is always in
    key_of(r) == "drawmabacc";  of("o5-9-draw-five") is a recipe;  of("nonsense") is None
    rules(r)            what an entry of games.GAMES holds
    against(r, 6)       None, or why not, in one short sentence;  fits(r, 6) is True or False

On the page the same: `recipe({cards, board, steps, parts, limit})`, `keyOf`, `recipeOf`, `against(r, players)`, `seats`, `doubles`, and `MIX` with names for the toggles.

## The toggles
| | |
|---|---|
| `cards`, one | `holdem` 2, `pineapple` 3 and one goes, `irish` 4 and two go, `omaha4` `omaha5` `omaha6`, `sohe4` 2 + 4, `sohe5` 2 + 5 |
| `board`, one | `row`, `two` rows, square of `nine`, two of them (`nines`), square of `sixteen`, `dice` (Crayfish) |
| `steps`, any | `draw`, `pass`, `auction`, `team` (two partners share the cards, see SPEC, Team PLO) |
| `parts`, any | `omaha` and `holdem` (always there with their cards, never with others), `five`, `bacc`, `jack`, `most`, `fewest`, `low`. Equal parts, five at most |
| `limit`, one | `no` or `pot`; usual: no limit with the cards of Hold'em, else pot limit |

## The key
Cards, board, steps, parts, limit, in this order, with `-` between: `o5-9-draw-five-bacc`. What is usual is left out. Letters, digits and `-`, at most 40. There is one key for one recipe: other orders are refused,
and a recipe that is a game with a name has only that name (`drawmabacc`, never `o5-draw-five-bacc`). A key is all that is needed to deal the game; the name somebody gave it goes beside it.

## How the parts go together
**Cards.** In SOHE two cards are for Hold'em. Everybody says which after the first betting. *The others are a whole Omaha hand:* everything that says "your cards" below means these four or five.

**What a part is for**
- `omaha`: the best hand of exactly two of your cards and three of the board. `holdem`: the best five of your two cards and the board.
- `five`: the best five of your cards, without the board. Needs five; of six the best five count.
- `low`: the best low of eight or better, exactly two of your cards and three of the board. Only next to `omaha` with four, five or six cards on rows, without another part or step: a third half would make the pot too small to read, and a low on a square is a game nobody knows. The first half is called `high` then.
- `bacc`, `jack`: the three cards that your best Omaha hand on that board does not use. Needs five cards. Four leave two and six leave four, and "the best three of the four" or "all four" would each be another game with
  the same name, so they are not offered.
- `most`, `fewest`: all your cards added up, four, five or six of them: ace 1, two to ten their number, pictures 0.
- Hold'em cards alone play for the whole pot. Two cards are too few for any other part.
- If nobody has a hand for a part (all bust), the first part, Omaha, takes it. Odd chips go to the first parts.

**Board**
- On a square every hand that uses the board is two of your cards and the three of one line, the Hold'em cards too. On nine a line goes from edge to edge, on sixteen it is any three neighbours.
- Two boards: everything that uses the board is decided on each, for half of its part. `five`, `most` and `fewest` need no board and count once.
- Two squares of sixteen would need 32 cards. Dice with two boards is only the option Double board: the die takes the same place on both.
- *Double board* is also an option for a game with one board, chosen before a hand. That is the same as the recipe with two, when the deck is enough for six (`doubles`).
- Run it twice: only a single row.

**Steps, in this order**
1. The deal. With an `auction` all cards but one, then everybody bids to pick the last one from open cards. This also with 6 and 7 cards.
2. Betting. In SOHE everybody then splits.
3. With `pass`: three cards to the player who is that hand's number of places over. The first board cards. Betting.
4. In Pineapple one card is thrown away. With `draw`: everybody in turn throws away any of their cards and gets new ones, in SOHE never the two for Hold'em.
5. With `pass`: two cards. The next board cards, or the first die. Betting.
6. With `pass`: one card. The last board cards, or the second die. Betting.

**What does not go**
- `draw` with `pass`: both would come after the first board cards, and nobody could say in a sentence who holds what.
- `draw` with Pineapple or Irish: cards are thrown away at that point already.
- `pass` with four cards or fewer: passing three would be passing the hand. `pass` in SOHE: the hands are split before it, so whose two cards would go?
- `auction` goes with all but `team`.
- `team` needs four cards, two each, one normal board and no other step or part than betting and Omaha (with `five`, `bacc` and the like "the cards" would lie in two hands). Four or six players.

**The deck.** No card is burned. There must be enough for all hands, all boards and the card that nobody picks in an auction. When a draw empties the deck, folded cards and discards are shuffled back in, but nobody gets
back what they threw away in that draw; so after the first board cards at least as many cards as one player can throw away must lie outside the hands. All recipes go with four players, most with six; `seats` says how many.
4,550 recipes go together, 2,275 if the limit is not counted.

## Where it is used
- `games.game(key)` gives the facts of a game, from the recipe: cards, board, parts, seats, whether it can be doubled or run twice, passes, bids, moves. The engine, the bots, the chances, the table, the hand files and the page
  ask those and never a name. The lists of names that are left in `games.py` are for tests and tools. On the page `gameOf(key)` says the same; `tests/test_recipes.py` compares them for every recipe.
- What somebody typed as the name of a game is kept at the table (`own_names`, and `wish_names` for what is asked for), and with each hand that is over. Without one a game is called by its parts (`title`).
- A version from before there were own games loads what this one stores: it finds the list without them (Hold'em if nothing is left), gives back the bets of a hand of one of them, and shows old hands by their key.
- `python tools/check_recipes.py --workers 4` plays every recipe with two and with the most players; the tests take a sample that changes with the seed. `python tools/check_table.py --own` takes the pictures of ten of them.
