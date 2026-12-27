# STATUS

## Now
- poker.djiang.xyz serves the bots-only prototype (design/feel.html), straight from /opt/mixed-games on the VPS. The server is not deployed.
- Table server and API are done and tested, hold'em and PLO (docs/API.md). Independent security test under way.
- New studio-based sounds are live (MOONSHOT.md); waiting on David's ears.

## Next
1. Adjust any sound David dislikes (design/sounds/mix.py; sources in ~/data/mixed-games/lossless/src).
2. Fix what the security test finds.
3. Connect the prototype's table to the server: ask for a seat, host approval, seat takeover, exact bet amount on phones.
4. Deploy the server with systemd, then a friends playtest.

## Parked
- Stud, draw and limit games, the rotation, the custom game builder, spectators.

## Deploy
`cd /opt/mixed-games && git pull` on the VPS. Repo is private and the VPS has no key for it: pull with a forwarded ssh-agent (`ssh -A`). Caddy imports deploy/poker.caddy, so reload Caddy when that file changes.
