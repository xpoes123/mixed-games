# Felts

What real tables use, and what we took from it. December 2026.

- Plain broadcloth is the classic; "suited speed cloth" (small tone on tone suits) is what suppliers call their most popular home game cloth ([Sawyer Twain](https://www.sawyertwain.com/blog/why-your-poker-table-needs-a-custom-felt-layout/), [Casino Supply](https://casinosupply.com/blogs/news/why-your-poker-table-needs-a-custom-felt-layout)). Those are our Classic and Suited.
- Printed graphics must never hide the chips. So every pattern is quiet, and the busy ones fade out in the middle where the cards, the pot and messages are.
- Home game people order themes, such as 1950s atomic and synthwave ([Poker Chip Forum](https://www.pokerchipforum.com/threads/made-to-order-custom-table-toppers.96993/)). So the rest of the set is one table for each taste, not eight shades of one: Walnut (no cloth at all), Deco, Rug, Pond, Night sky, Arcade.
- Colours: the chosen colour becomes the main colour of the drawing, all others keep their distance to it (`dye()` in design/feel.html). Card backs use the same.

## Second round, December 28
- Printed cloths of home tables and card rooms have two zones: a pattern (small suits, a net) where the players sit, a plain field in the middle, and one or two lines between them ([Poker Chip Forum, custom felts](https://www.pokerchipforum.com/goto/post?id=2282119), [colours of one supplier](https://customtablefelt.com/?p=4217)). That is Card room, Two tone and Club. It also keeps every pattern off the pot, the board and the bets. Rug, Pond, Night sky, Arcade and Deco did not, and are gone.
- Rails: black or brown padded leather, sometimes a thin coloured ring where the cloth meets the rail (Studio), sometimes wood between them (Racetrack) ([Straight Poker Supplies](https://www.straightpokersupplies.com/blog/custom-dye-sublimated-games-table-cloth)). Final tables: [2010](https://commons.wikimedia.org/wiki/File:2010_Main_Event_Ten-Handed_Final_Table.jpg), [2025](https://commons.wikimedia.org/wiki/File:2025_WSOP_Final_Table.jpg).
- The line lies outside of the bets, and closer to the rail where words stand beside a square of cards on a phone.
- Chips: pressed clay has 3 to 8 spots of another colour on its edge and a light middle ([Paulson, review](https://homepokertourney.org/reviews/poker-chip-review-paulson.htm)). The value keeps one colour in all of our sets.

## The fun ones, December 28
- What people like in other games: chess boards with a mood ([chess.com's own list](https://www.chess.com/article/view/what-your-chess-board-theme-says-about-you): Bubblegum, Lolz, Icy Sea), card backs with a small story or a joke, a season, a calm motion ([Hearthstone, ten favourites](https://outof.games/news/1963-the-10-best-card-backs-available-in-hearthstone-that-you-definitely-cant-disagree-with/)), and small things to find in the corners of a board ([Hearthstone's boards](https://outof.games/hearthstone/1158-our-favourite-hearthstone-easter-eggs-over-the-years)). Lichess has a chess set drawn badly on purpose; ours is the same kind of joke with nothing taken from it.
- So each fun table is one place with somebody in it. Everything is in `poker/static/fun.js`.
- Free of cards, bets and words are the four corners between the seats, a strip along the edge, and the rail (`corners`, `round`). The first Pond had a fish under a bet.
- What moves does so only for somebody who turned on Moving tables: once with every deal, at the edge, as one transform of a small element, and then it rests. That code is in `moves.js` and is not loaded otherwise. The still table is a finished drawing. The wish of the system for less motion goes before the switch.

## Rails, December 28 at night
- A dark rail on a dark cloth, in a dark room, looked like a shadow. So leather and wood are padded now: lighter along the middle, in the rail's own light colour, with a dark seam at the cloth.
- During a roll the cloth gets a dark cover and the rail loses a third of its light. Before, the whole table was at 42 %, and the room shone through it.
- Shapes the size of letters (Arcade, Night sky) keep to the edge: `hollow` in `poker/static/looks.js`.
- Every part has one press back to the original, in both families.
