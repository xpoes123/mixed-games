# Status

## Now
- Real tables run at poker.djiang.xyz: nine games, dealer's choice, bomb pots, flips, run it twice, roll for it, win chances, ledger, rebuys, time bank, felts and card backs.
- Play with bots from the start page: one person, three bots, nothing kept.
- Updates: `tools/release.sh` on main, push main and the tag, `deploy/deploy.sh` on the server (deploy/README.md). On a game night: deploy/GAMENIGHT.md.
- `design/feel.html` is the prototype. New ideas may start there, but nobody plays on it.

## Next
1. Play on real phones, Safari and Firefox: nothing has been tested there.
2. Split showdowns wait 1 to 2.6 s longer than others, because each line is read out. Shorten table.js and `_show_time` together if that feels slow.
3. A walkthrough with pictures for the blog post on the share page.

## Parked
- Load figures for many tables; memory limits in poker.service are guesses.
- Backups are on the same disk as the data.
