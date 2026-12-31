# Front-end checklist

Run `~/code/games/games/venv/bin/python tools/check_table.py` after every change to how the table looks or responds. It is the real page with a real table behind it, and must end with 0 problems.
All of it takes long: while working, `--only layout`, `play`, `draw`, ... and `--size iphone`. Most features have a check of their own beside it (`tools/check_*.py`), and `tools/check_together.py` has everything on at once.
`tools/check_ui.py` is quick, but it opens only the prototype in `design/`: 0 problems there say nothing about the table. When David finds something it missed, add a check for it first, then fix it.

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
- Run `tools/check_wait.py`: the wait list, for who waits (with watching on and off), the host, and the seat that is ready.
- Run `tools/check_plo6.py` too: six-card Omaha rules, pot limit and whole hands. The layout checks cover both games.
- Run `tools/check_twice.py`: real all-ins, run once and twice.
- Run `tools/check_menus.py`: every menu of games with 3, 8, 17 and all of them, for the host, a player and a watcher, at five sizes, and the rules of every game. The question must not move when another game or any toggle is pressed, and every toggle leads to a game or says why not.
- Run `tools/check_sides.py`: who is in a side game, the question, the host's view of who is missing, joining, and a round of squid with two who pay.
- Run `tools/check_picks.py`: your own limit and the credit line in the ledger, the number of cards where a game is picked, and a random game (`--only chance`: look at the frames `runs-*` too).
- Run `tools/check_extras.py`: roll for it, dealer's choice, flips, sitting out.
- `check_table.py --only ends`: the end of a hand, part by part: nothing lies over the cards in the middle or their words, won and lost as the stacks say, marks as the server split the pot, and the same end for a page that went away halfway.
- `check_table.py --only boards`: every game with two boards, big bets of all seats round two boards, and the result of each board.
- `check_table.py --only picks`: throwing a card away in Crazy Pineapple and splitting in SOHE and its sisters, by tap and key, before and on your turn, and when the clock does it.
- `check_table.py --only passes`: Omaha 49 Pass: choosing by tap and key, marked ahead, after a reload, by the clock; the button and the mark at the seat say whom, the cards on their way there, also for who watches, and your hand in order at every moment. Look at `*-on-the-way.png`.
- Run `tools/check_drawmaha.py` and `tools/check_sidegames.py`: the split pot games, with every payout worked out a second time in Python.
- Run `tools/check_openface.py`: `rows` measures a match of open-face from the first card to the end at five sizes (no card moves, no tag over a rank or suit, how large tags are), `rows:foul` one kind of it; `table`, `three` and `alone` play it on a real server.
- `tools/check_craps.py`: the craps page, a bank, two players and somebody who watches, at six sizes: every bet made, won, lost and taken back, and nothing moves between the states of a round. Run it after any change to it.
- `tools/check_house.py --only side`: side bets at five sizes, and `--only live` plays them.
- Run `tools/check_clock.py`: seconds to act, the time bank, how it refills, and the settings sections.
- Run `tools/check_table.py --only throws`: tapping seats, what flies and lands, and that it covers nothing while a hand runs.
- Run `tools/check_flipstack.py`: a flip for somebody's stack, from the dialog and from a seat, in a game that was picked, its question, side pots, and why there is none. And flips on two boards (`tools/check_flipdouble.py` alone): the switch, what the question says, both boards, who won which, the same again.
- Run `tools/check_watch.py`: the page of somebody who watches, at five sizes: every phase of poker and of a round, nobody called "You", no buttons for players.
- `tools/check_table.py --only sweats`: showing your cards to somebody who has folded: where the cards lie with bets out, and the button and question. `tools/check_sweat.py`: the same with three pages on a real server.
- `tools/check_table.py --only sees`: money to see a card: a tap on each card of the other, the box beside them, the question to the owner, the card for everybody, and the payment after the hand. Then selling a look: a tap on each of your cards, the box, and the card of every seat, in the hand and folded. Look at the pictures. `tools/check_sell.py`: the same with five pages on a real server: the notice, who pays, and holding a card down. `--only free`: showing one for nothing during the hand, its two presses, and that a double tap or a flick shows nothing.
- Run `tools/check_redblack.py`: red or black, from the hint to the payment, by tap and by key, what others see of a pick, one to nine of them, at seven sizes.
- Run `tools/check_payments.py`: who already paid whom, in Settle up and when the game is over, for the host, a player and who watches.
- Run `tools/check_rake.py`: the form, the end of a hand, the ledger, Settle up, the rules and the hand read again, with rake.
- Run `tools/check_auction.py`: bids, picks, the five seconds and the cards turned over, at five sizes, and that no face of a card that was turned over is left in the page. Look at the pictures.
- `check_table.py --only dice`: Crayfish all in: the chances before each die against the engine, what is out, a 6 and the same number twice. Look at the pictures: which cards are out must be plain at 360 wide, also with two boards.
- Run `tools/check_looks.py`: every card back turned round (but those with a picture), words on every cloth and plate, whole sets with Undo, nothing moves or is loaded for it with Moving tables off, what moves with it on, every choice in Appearance at five sizes, and what an older version saved. Then look at the pictures.
- Run `tools/check_zoom.py`: a phone can never get stuck zoomed in.
- Run `tools/check_prefs.py`: Add chips at the table and its sheet, the host's first page, Extras and Buy-in, what players see of what is on, bet buttons, topping up, the left hand, and what goes along with a move.
- Run `tools/check_settings.py`: the six kinds of table (what a press says it changes, sends, which lines are there, when it reads "Custom", and that every setting can be reached at each), how the next game is picked (in order, random, dealer's choice) in the settings, on the page for a new table, random games at the table, and what the host, a co-host and a player find in the settings, that a page there sends only what was changed on it (and what waits for the next hand is marked), and the marks for people on phones.
- Run `tools/check_faster.py`: "You pick next" during the hand, a draw said ahead (nothing is sent before your turn), the last one to pass, and the host's line about deep stacks, at five sizes.
- Run `tools/check_host_taps.py`: the host's usual tasks by finger from the table (add chips, time to act, blinds, games tonight, stand-up on and off), with the number of taps; what is grey; and that nothing moves when your turn comes.
- Run `tools/check_player.py`: what a player meets first: chips on their way in one line beside the longest game line, what a side game can cost, a limit that asks for nothing, a flip in two taps, and that every heading a page sends you to is there.
- Run `tools/check_people.py`: sitting somebody out, one ledger line for one person, what the host sees of somebody who comes back.
- Keep the full output of a check, not only its last line: a problem that shows up once is lost otherwise.
- Before a release that changes the table: `tools/check_engines.py firefox` and `webkit`, and look at the pictures.
- `check_table.py --only notices`: with a seat request and your own rebuy open, no word of either lies on a seat, card, bet, pot, button or the top bar, at every size, with open draw cards at the top seats and at the showdown.
- `check_table.py --only bounties`: the bounty card beside the game's name on every size and shape of board, the mark on your own card, the streak at the seats, and both payments.
- Run `tools/check_overbet.py`: from pot limit to no limit: exactly the pot, one chip more, all in, a double-click, keys, another amount, the clock, and the call, at five sizes.
- `check_turn.py`: whose turn it is, at every seat, in the last seconds, in the time bank, away, on three tables, when several are waited for, and played at the speed of bots.
- `check_menus.py --only short`: the games that stand first and "All games", in the question, your next game and a flip, by hand and with keys.
- Run `tools/check_hints.py`: what people tripped over: a turn said once more, the first hand of a game, the lit line on the square, a no to chips, the same person twice, who the bank is, Book in the first rounds, the flame, stand-up, and U.
- `check_streak.py`: the flame of a hot streak at every seat, alone and beside squid or stand-up, what is said when it begins, pays and ends, also with a pot others share, and without motion.
- `check_table.py --only sides`: the side games. A hand in which nobody won more than half of the main pot says so in a quiet line below the result, on no card, plate or mark; "scoops" stands only where one player won every pot, part and board.
- Run `tools/check_history.py`: the hand history after 1,000 hands, at five sizes and on a processor four times slower: every number beside a filter worked out a second time, filters together,
- After every merge: `tools/check_together.py` (rake, side games, bounties and bombs all on; a flip for a stack; coming back with a credit line) and `tools/check_history.py --all-on`. A new thing a table can have on goes into both.
  the order, back to the same place, all hands into a file and in again.
- Run `tools/check_evening.py`: the line that says what a game is, in somebody's first hand of it, lies on nothing and goes at the flop or with an action; leaving in half an hour, the mark at the seats and the question when it is over; the last round to Settle up; a pause as a guest sees it.
- Something new that people will notice: an entry at the top of `poker/static/news.js`, then `tools/check_news.py`: the list fits, Got it is in reach, one's own turn goes first, and it is told once.
- Run `tools/check_back.py`: every way back to a seat on a real server, at five sizes: tab closed, new device with and without a PIN, a name nobody has, a no from the old device, left, removed, and a PIN set from the seat.
- Run `tools/check_outs.py`: the outs at five sizes, every list worked out a second time, on no card, plate, pot or button. Look at the pictures.
- Run `tools/check_peel.py`: the river peel on two pages at once, who peels and who looks on, at five sizes, with the key, and without movement. Look at the strips. `tools/check_squeeze.py`: the same for baccarat, one page for each side (`--how drag,key,calm,wait`).
- Run `tools/check_ofc.py`: open-face Chinese at five sizes and 4k with two and three players: setting cards by tap, by dragging and by key, three cards with two taps and Set, Fantasyland with 17 cards, jokers, a foul, the end and its time. Look at the pictures.
- Run `tools/check_myhands.py`: the hands of who left, was signed out or removed, and of a closed table, read without a connection at four sizes, the file, and that no saved hand has a card the page was not sent.
- Run `tools/check_home.py`: the start page on every size, without a server, and the About page (`/about`, static/about.html) behind its link.
- Run `tools/check_done.py`: the end of a game for everybody. `--only list`: End, Leave and x in the list on the start page, and closing a table that never started.
