# Front-end checklist

Run `~/code/games/games/venv/bin/python tools/check_ui.py` after every change to how the table looks or responds. It takes about a minute and must end with 0 problems.
Give it `https://poker.djiang.xyz/` after a deploy. When David finds something it missed, add a check for it first, then fix it.

## The script checks
**Layout**, at 12 window sizes: five phones (with the browser's bars taken off), a phone on its side, tablet, laptop, MacBook, 1080p, a tall window, 1440p.
Each with blinds, usual bets, huge bets at every seat and a showdown, the dealer button at every seat, amounts in chips and in big blinds.
- Nothing overlaps: plates, cards, board, chips, amounts, pot, hand name, dealer button, title, icons.
- Nothing runs off the screen or under the buttons.
- The table looks like a table: its shape stays in range and it does not touch the sides.
- Touch targets are big enough, no text is cut off, the font loaded, nothing scrolls sideways.

**Play**, on a phone, a laptop and a 1080p screen, with a real pointer and keys:
- The slider and the cards follow the finger. The raise button shows the slider's amount. On phones Raise opens the sizes and Back closes them.
- Flicking folds. Folded cards stay in place, face up and faded, and do not react to the mouse.
- One press goes all in. Rabbit hunt shows the next cards of the deck. No cards are left over in the next hand.
- Settings and the keys list fit the window. No errors in the console.

## Then look at the pictures
The script saves them. It cannot judge taste, so open at least: phone my turn, phone sizing, phone huge bets, laptop my turn, desktop, and whatever changed.
- Is there anything that could be taken away?
- Do chips, cards, plates and buttons look like one set?
- Is it clear at a glance whose turn it is, what it costs and what is in the pot?

## Not covered
Safari, Firefox, a real phone, sound (listen to it), and how motion feels.
- Bets going into the pot and out to the winner carry no numbers, move together and fade before they cover any text. Totals never count backwards.
- Run `tools/check_plo6.py` too: six-card Omaha rules, pot limit and whole hands. The layout checks cover both games.
- Run `tools/check_twice.py`: real all-ins, run once and twice.
- Run `tools/check_picks.py`: your own limit and the credit line in the ledger, the number of cards where a game is picked, and a random game (`--only chance`: look at the frames `runs-*` too).
- Run `tools/check_extras.py`: roll for it, dealer's choice, flips, sitting out.
- `check_table.py --only ends`: the end of a hand, part by part: nothing lies over the cards in the middle or their words, won and lost as the stacks say, marks as the server split the pot, and the same end for a page that went away halfway.
- `check_table.py --only boards`: every game with two boards, big bets of all seats round two boards, and the result of each board.
- `check_table.py --only picks`: throwing a card away in Crazy Pineapple and splitting in SOHE and its sisters, by tap and key, before and on your turn, and when the clock does it.
- `check_table.py --only passes`: Omaha 49 Pass: choosing by tap and key, marked ahead, after a reload, by the clock; the cards on their way, and your hand in order at every moment. Look at `*-on-the-way.png`.
- Run `tools/check_drawmaha.py` and `tools/check_sidegames.py`: the split pot games, with every payout worked out a second time in Python.
- Run `tools/check_clock.py`: seconds to act, the time bank, how it refills, and the settings sections.
- Run `tools/check_table.py --only throws`: tapping seats, what flies and lands, and that it covers nothing while a hand runs.
- Run `tools/check_flipstack.py`: a flip for somebody's stack, from the dialog and from a seat, in a game that was picked, its question, side pots, and why there is none.
- Run `tools/check_watch.py`: the page of somebody who watches, at five sizes: every phase of poker and of a round, nobody called "You", no buttons for players.
- `tools/check_table.py --only sweats`: showing your cards to somebody who has folded: where the cards lie with bets out, and the button and question. `tools/check_sweat.py`: the same with three pages on a real server.
- Run `tools/check_rake.py`: the form, the end of a hand, the ledger, Settle up, the rules and the hand read again, with rake.
- Run `tools/check_auction.py`: bids, picks, the five seconds and the cards turned over, at five sizes, and that no face of a card that was turned over is left in the page. Look at the pictures.
- `check_table.py --only dice`: Crayfish all in: the chances before each die against the engine, what is out, a 6 and the same number twice. Look at the pictures: which cards are out must be plain at 360 wide, also with two boards.
- Run `tools/check_zoom.py`: a phone can never get stuck zoomed in.
- Run `tools/check_settings.py`: how the next game is picked (in order, random, dealer's choice) in the settings, on the page for a new table, random games at the table, and what the host, a co-host and a player find in the settings, and the marks for people on phones.
- Run `tools/check_people.py`: sitting somebody out, one ledger line for one person, what the host sees of somebody who comes back.
- Keep the full output of a check, not only its last line: a problem that shows up once is lost otherwise.
- Before a release that changes the table: `tools/check_engines.py firefox` and `webkit`, and look at the pictures.
- `check_table.py --only notices`: with a seat request and your own rebuy open, no word of either lies on a seat, card, bet, pot, button or the top bar, at every size, with open draw cards at the top seats and at the showdown.
- `check_table.py --only bounties`: the bounty card beside the game's name on every size and shape of board, the mark on your own card, the streak at the seats, and both payments.
- `check_table.py --only sides`: the side games. A hand in which nobody won more than half of the main pot says so in a quiet line below the result, on no card, plate or mark; "scoops" stands only where one player won every pot, part and board.
- Run `tools/check_history.py`: the hand history after 1,000 hands, at five sizes and on a processor four times slower: every number beside a filter worked out a second time, filters together,
- After every merge: `tools/check_together.py` (rake, side games, bounties and bombs all on; a flip for a stack; coming back with a credit line) and `tools/check_history.py --all-on`. A new thing a table can have on goes into both.
  the order, back to the same place, all hands into a file and in again.
- Run `tools/check_evening.py`: the first lines of every game's rules lie on nothing and go with a tap or an action; leaving in half an hour, the mark at the seats and the question when it is over; the last round to Settle up; a pause as a guest sees it.
- Something new that people will notice: an entry at the top of `poker/static/news.js`, then `tools/check_news.py`: the list fits, Got it is in reach, one's own turn goes first, and it is told once.
- Run `tools/check_back.py`: every way back to a seat on a real server, at five sizes: tab closed, new device with and without a PIN, a name nobody has, a no from the old device, left, removed, and a PIN set from the seat.
