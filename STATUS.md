# Status

## Now
- Real tables run at poker.djiang.xyz. 28 games, mixes people build themselves, and a bank (blackjack, baccarat, craps; craps only once the host turns it on). The rest is in docs/SPEC.md.
- Live since 29 Dec 08:25: Team PLO, Big O, Irish (all off in the usual list), craps, and a log of what people press (no cards, chat or amounts; `poker/uxlog.py`).
- Open-face is a side game: challenge somebody at the table, or play it alone from the start page. It has its own tab.
- Live since 29 Dec 10:25: speed fixes from the session of 28 Dec (picking a game, waits, one pause for all side payments), red or black, selling a look at a card (host setting "Pay to see cards").
- Live since 29 Dec 18:25: stand-up by share of the main pot, a second reminder of your turn, first-hand line, take back a pass or discard, flip again (3 in a row), play with 1 to 5 bots, your hands after leaving, show a card for free, shorter game list.
- Live since 29 Dec 23:11: Omaha Hi-Lo, open-face by tapping card and box, Manage and Add at a player's seat, your own limit asks nobody, dice bombs pot limit, "Every time I get the button" really turns off.
- In work, together in the next release (branch merge90, plus flip2 and crapspage): new start page, presets (Hold'em, PLO, Mixed; Normal or Home game), open-face scoring shown row by row, red or black told to the table and "Every hand", flips on two boards, craps by Las Vegas rules with a new page.
- Updates: `tools/release.sh`, push main and the tag, `deploy/deploy.sh` on the server (deploy/README.md). On a game night: deploy/GAMENIGHT.md.

## Next
1. Audit after the game of 29 Dec (David): play such an evening again, turn every switch off and see that it is off. Read the press log.
2. To decide (David): cut the usual list to the 14 games people picked; does a hot streak end when its holder wins nothing.
3. Before the repo goes private: a read-only deploy key on the server, checks moved off GitHub Actions.
4. Repeat the two cold tests of 29 Dec (host, player) after the settings work and compare the taps.
5. Real phones and real Safari: only the Firefox and WebKit engines were tested.
6. Tables for eight (branch `seats`).

## Parked
- Load figures for many tables; memory limits in poker.service are guesses.
- Backups are on the same disk as the data.
