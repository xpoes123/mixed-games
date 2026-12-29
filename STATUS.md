# Status

## Now
- Real tables run at poker.djiang.xyz: twenty-two games (SOHE with seven cards is the newest: two for Hold'em, and five that are a hand of Omahabac, Omahajack, Drawmaha or Drawmabacc), a double board as an option for every game but Tic Tac Tesseract, SOHE Drawmaha and SOHE Drawmabacc, dealer's choice, bomb pots, flips anybody can propose, also for somebody's whole stack and in a game of their choice, run it twice, roll for it, throws, showing your cards to somebody who has folded, win chances, ledger, rebuys, cents, straddles, stand-up, squid, rake, time bank, felts and card backs.
- Team PLO (branch `teamplo`, not released): two partners share an Omaha hand and decide in turn, off in the default list. Hand files are version 25 for it.
- Big O (same branch): five cards, high and eight-or-better low, off in the default list. `low` is a new part for mixes too.
- Irish (same branch): four cards, two go after the flop, then Hold'em. Pot limit, off in the default list.
- Side games start when everybody who plays has said yes to what they cost, and nothing is set aside any more; squid has a number of squids for the round. Debts from them and from the bank come from the bankroll once the chips are gone (docs/SPEC.md, Side games). Blackjack has a Book button.
- Branch `ofc`: open-face Chinese (Pineapple) for two or three, with progressive Fantasyland and jokers as a switch (docs/OFC.md). Up to date with main; ships after the next update.
- Play with bots from the start page: one person, three bots, nothing kept.
- Updates: `tools/release.sh` on main, push main and the tag, `deploy/deploy.sh` on the server (deploy/README.md). On a game night: deploy/GAMENIGHT.md.
- `design/feel.html` is the prototype. New ideas may start there, but nobody plays on it.

## Next
1. Tables for up to eight, with games shown or greyed out by the number of people (branch `seats`).
2. Real phones and real Safari: only the Firefox and WebKit engines were tested.
3. To decide: a file anybody can download with every card of the night, opened after the game (docs/SPEC.md says folded cards stay private).
4. The end of a hand: the winning five in the middle for 4 s, 3 s for each of two parts, 2.5 s of three. If that feels slow or quick, change `finish` in table.js and `_show_time` in table.py together.

## Parked
- Load figures for many tables; memory limits in poker.service are guesses.
- Backups are on the same disk as the data.
