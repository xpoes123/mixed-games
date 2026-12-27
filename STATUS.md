# Status

## Now
- Real tables run at poker.djiang.xyz: nine games, dealer's choice, bomb pots, flips, run it twice, ledger, rebuys, time bank, felts and card backs.
- Updates: `tools/release.sh` on main, push main and the tag, `deploy/deploy.sh` on the server (deploy/README.md). On a game night: deploy/GAMENIGHT.md.
- `design/feel.html` is the prototype. New ideas may start there, but nobody plays on it.

## Next
1. Try `deploy.sh back` on the server once, then invite friends.
2. Play on real phones, Safari and Firefox: nothing has been tested there.
3. Bad connections (branch `netlab`): the newest state at once after a frozen line, sound that comes back after a failed load. Needs a run on a quiet machine.
4. Roll for it on the real table (the server has it, the page does not).
5. Win chances for the split games.
6. The Players and Ledger panels show who lost before the table has told it.

## Parked
- Load figures for many tables; memory limits in poker.service are guesses.
- Backups are on the same disk as the data.
