# Status

## Now
- **Finished for now (David, 30 Dec): nothing more is being built.** The site keeps running by itself.
- Real tables run at poker.djiang.xyz: 28 games, mixes people build themselves, open-face as a side game, and a bank (blackjack, baccarat, craps once the host turns it on). The rest is in docs/SPEC.md.
- Last release, 30 Dec: new start page, presets (Hold'em, PLO, Mixed; Normal or Home game), open-face scoring row by row, red or black told to the table and "Every hand", flips on two boards, craps by Las Vegas rules with a new page, the 7 repairs of the audit.
- 31 Dec release: About page at /about (clips of the table, cheating, who made it), American spelling in the text people see.
- Updates: `tools/release.sh`, push main and the tag, `deploy/deploy.sh` on the server (deploy/README.md). On a game night: deploy/GAMENIGHT.md. The big screen check: push a commit to the branch `screens`.
- The site copies its data every day on the server (`poker-backup.timer`); the desktop's `vps-archive` timer takes a copy to the home server.

## Next, if it goes on
1. Mark your own cards before your turn: 940 such taps did nothing on 29 Dec. The branch `premark` only has a countdown on the Sell button, not reviewed.
2. Craps switched off by the host gives open line bets back too: a way out of a losing bet.
3. "Every time" is lost when that game cannot be dealt and another is picked once. Auto rebuy without a credit line does nothing and does not say so.
4. To decide (David): the usual list of 14 games; does a hot streak end when its holder wins nothing; no limit for who gets two cards in a dice bomb; a new design for players.
5. Before the repo goes private: a read-only deploy key on the server, checks moved off GitHub Actions.

## Parked
- Tables for eight (branch `seats`). Real phones and real Safari: only the Firefox and WebKit engines were tested.
- Load figures for many tables; memory limits in poker.service are guesses.
