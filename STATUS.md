# STATUS

## Now
- poker.djiang.xyz serves the bots-only prototype (design/feel.html), straight from /opt/mixed-games on the VPS. The server is not deployed.
- Branch `live` (worktree ~/code/worktrees/mixed-games-live): real tables. Table UI, join and host screens, ledger and rebuys, hand reviewer, JSON hand files, deploy files. Contract: docs/CLIENT.md there.

- On `live` and done: server with ledger, rebuys, rabbit hunt and the four security fixes; hand reviewer; hand files. Still going: table port, shell follow-ups, deploy files and end-to-end test.
- Prototype look: Overpass, flat chips in the suit colours, flat plates, one shape at every screen size.
- The repo is public. Keep hosts, tokens and personal details out of commits. The finished server is still only on `live`, unpushed.
- Being built in their own worktrees: sync (server, browser, bad-network lab; plan in ~/data/mixed-games/sync/PLAN.md), a permanent game log without cards.
- The prototype also plays 6-card Pot Limit Omaha (?game=plo6 or key O) and runs all-ins twice. Run it twice is being built for the server (branch `runtwice`); 6-card Omaha is not started there.

## Next
1. Put the parts of `live` together, test end to end, security test, deploy.
2. Walk the real flow with bots asking for seats (create, approve, play, all of it on a phone too) and show David.
3. Friends playtest.
4. Adjust any sound David dislikes (design/sounds/mix.py; sources in ~/data/mixed-games/lossless/src).

## Parked
- Stud, draw and limit games, the rotation, the custom game builder, spectators.

## Deploy
`cd /opt/mixed-games && git pull` on the VPS. The VPS remote uses SSH without a key of its own: pull with a forwarded ssh-agent (`ssh -A`). Caddy imports deploy/poker.caddy, so reload Caddy when that file changes.
