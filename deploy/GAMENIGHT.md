# Game night

Log in: `ssh root@SERVER`. Nothing here loses chips except where it says so.

**Before people come**
```
curl -s http://127.0.0.1:7800/healthz        # "ok": true
df -h /var/lib                               # at least 1 GB free
```
Then open https://poker.djiang.xyz, make a table, send the link. You approve everybody who asks.

**Watch**
```
watch -n 5 curl -s http://127.0.0.1:7800/healthz      # tables, hands, sockets
journalctl -u poker -f                                # silence is good
```

**Restart** (3 seconds; hands go on, browsers come back alone)
```
systemctl restart poker
```

**Something is broken since the last deploy**
```
bash /root/poker-deploy.sh back
```

**Take the tables off the site** (games stop, nothing is deleted)
```
bash /opt/mixed-games/current/deploy/site.sh prototype
```

## Somebody is stuck
| What they see | Do |
|---|---|
| "Reconnecting" | Reload the page. The seat is kept, the clock runs on, and they are sitting out at worst |
| The page looks wrong, or buttons do nothing | Reload. If it is everybody: `systemctl restart poker` |
| Signed out, or a new phone | "I was already playing", name and PIN. Without a PIN: ask for a seat with the same name, and the host gives them theirs |
| "That did not match" five times | The PIN is locked for an hour. Host: Players, Manage, Unlock PIN |
| "Too many tries" | Wait a minute. People in one home share some limits |
| "Sitting out" | They ran out of time once. "Deal me in" |
| No new hand comes | Paused, or fewer than two players with chips. Host: Resume, or approve the rebuy |
| The host is gone | After 5 minutes the longest-seated player can pause and resume. The host comes back with name and PIN |
| Somebody came back on another device and has two lines | Host: Ledger, "Same person as" under the old line. It can be undone |
| Somebody is away and holds up the game | Host: Players, Manage, Sit out next hand. They come back with their own button |
| Wrong number of chips | Host: Players, Manage, Set chips. It is written to the ledger |

## The server
| `healthz` | Do |
|---|---|
| no answer | `systemctl status poker`, `journalctl -u poker -n 50`. It restarts by itself; if it keeps failing, go back a release |
| `"ok": false` | The disk is probably full: `df -h`. Nobody can act until there is room, nobody is folded, and play goes on by itself then |
| `"skipped"` above 0 | A table could not be read. Go back a release: its data is still there |

**Last resort, loses everything since the backup:** restore one, see "Backups" in [README.md](README.md).
