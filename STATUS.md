# STATUS

## Now
- poker.djiang.xyz serves the bots-only prototype (design/feel.html). Real tables are NOT deployed; all server work is on local branches, unpushed.
- The prototype plays Hold'em, PLO6, Drawmaha, Omahabac and Omahajack, with dealer's choice, run it twice, flips, sit out, and "Roll for it" (river, all hands open, then the roll).
- House rules assumed for Omahabac/jack: cards speak, the three cards your Omaha hand leaves over make the second hand, everybody bust means the Omaha hand takes all.
- `live`: table, host screens, ledger, hand reviewer. Browser sync is done on `syncclient`, being merged into it.
- In progress: public roll and dealer's choice (`flips`), the three new games (`drawmaha`), health/backups/deploy script (`prod`), bad-network lab (`netlab`).
- The repo is public: no hosts, tokens or personal details in commits.

## Next
1. Merge the branches into `live`, run every test, security test, deploy with systemd and Caddy.
2. Walk the host flow with bots asking for seats, phone and desktop, and show David.
3. Dealer's choice game night with friends.
4. Try Safari, Firefox and real phones: nothing has been tested there.

## Parked
- Stud and limit games, the custom game builder, spectators.

## Deploy
`cd /opt/mixed-games && git pull` on the VPS. The VPS remote uses SSH without a key of its own: pull with a forwarded ssh-agent (`ssh -A`). Caddy imports deploy/poker.caddy, so reload Caddy when that file changes.
