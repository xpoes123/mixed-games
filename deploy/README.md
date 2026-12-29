# Deploying the poker server

One uvicorn worker (`poker.service`, user `poker`) on 127.0.0.1:7800, behind Caddy at poker.djiang.xyz. On game night read
[GAMENIGHT.md](GAMENIGHT.md) instead. `SERVER` is the machine's address.

| On the server | |
|---|---|
| `/opt/mixed-games` | a git checkout, used to fetch releases. Its `deploy/poker.caddy` serves the prototype. Do not check out anything else there |
| `/opt/mixed-games/releases/release-...` | one folder per release, with its own Python packages, about 65 MB each. The newest 4 are kept |
| `/opt/mixed-games/current` | a link to the one that runs |
| `/var/lib/poker` | the databases and `backups`, only for the user `poker` |

## 1. Make a release (at home, on `main`, everything committed)
```
PLAYWRIGHT=/path/to/python-with-playwright tools/release.sh       # all tests, about four minutes, then a tag
git push origin main release-...                                  # the tag it printed
```

## 2. First install, and every update
```
ssh root@SERVER
cd /opt/mixed-games && git fetch --tags origin
git show origin/main:deploy/deploy.sh > /root/poker-deploy.sh      # the first time, and when the script itself changed
bash /root/poker-deploy.sh
```
It makes the user, folders and units if they are missing, builds the release beside the running one, backs up, starts the new version on
port 7801 with a copy of the data and lets bots play there, and only then switches. Then bots play three hands on the real one. If anything
fails before the switch nothing has changed; after it, the previous release is put back, and the backup too if the old version cannot read
the data any more. On a first install there is nothing to put back, so the service is stopped.

The first install does not change what the site shows. Tables and hands survive the switch, and browsers reconnect by themselves.
If `git fetch` asks for a login: `git remote set-url origin https://github.com/OWNER/mixed-games.git`, the repo is public.

## 3. Show it, or show the prototype again
```
bash /opt/mixed-games/current/deploy/site.sh live
bash /opt/mixed-games/current/deploy/site.sh prototype
```
It changes one import line in the Caddyfile, checks the result and reloads Caddy. The old Caddyfile stays as `Caddyfile.before-poker`.

## Go back to the previous release
```
bash /root/poker-deploy.sh back
```

## Backups
Nightly by `poker-backup.timer`, and before every deploy. The newest 14 of each kind are kept in `/var/lib/poker/backups`, readable only by
`poker` and root. SQLite's backup API makes them while people play. They never hold the cards of an unfinished hand (SPEC, privacy rule 11):
after a restore that hand is cancelled, its bets are back in the stacks, and the host presses Resume.
```
cd /opt/mixed-games/current
b() { setpriv --reuid=poker --regid=poker --init-groups .venv/bin/python tools/backup.py "$@"; }
b list                                        # also reads each one completely to check it
systemctl stop poker && b restore NAME && systemctl start poker
```
They are on the same disk as the originals. If the disk dies, tables and backups are gone.

## Health
`curl http://127.0.0.1:7800/healthz`, only from the machine itself: `ok` (the last write to disk worked), and counts of tables, running hands and
sockets. `skipped`: tables in the database this version could not read. `voided`: hands it had to cancel at the start.

systemd starts the server again when it dies, and kills it when it has not answered for 30 seconds.

## Logs
- `journalctl -u poker`: error types and line numbers only. systemd drops more than 200 lines a minute.
- Caddy writes no access log for this site. Without the `handle_errors` block in `poker-live.caddy` its error log would hold table codes; keep it.

## Rate limits need the real client address
poker.djiang.xyz must stay a DNS-only record. If it is ever proxied, see "Running it" in docs/API.md first.

## Told about new tables
`poker-new-tables.timer` runs `tools/new_tables.py` from the checkout in `/opt/mixed-games` every minute. It reads the game log and passes who opened
which table to `/usr/local/bin/sage-notify TITLE TEXT`. Once, after `git pull`:
`cp deploy/poker-new-tables.* /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now poker-new-tables.timer`.
Off: `systemctl disable --now poker-new-tables.timer`.
