# Deploying the poker server

One uvicorn worker (`poker.service`, user `poker`) on 127.0.0.1:7800, behind Caddy at poker.djiang.xyz.
Port 7795, the default in the code, is taken on the VPS by question-writer. The unit sets 7800, and `poker-live.caddy` matches it.

All commands run from the desktop. The repo is private and the VPS has no key for it, hence `ssh -A` (your agent must hold the GitHub key:
`ssh-add -l`).

## Before
`main` must contain the server, the finished client and this folder, and be pushed. Locally:
```
.venv/bin/pytest -q
PLAYWRIGHT_PYTHON tools/e2e.py
```

## Install (once)
```
ssh -A root@SERVER
cd /opt/mixed-games && git pull --ff-only
useradd --system --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin poker
python3 -m venv .venv
.venv/bin/pip install --no-cache-dir -c deploy/constraints.txt fastapi "uvicorn[standard]" pokerkit
install -m 644 deploy/poker.service /etc/systemd/system/poker.service
systemctl daemon-reload && systemctl enable --now poker
curl -si http://127.0.0.1:7800/ | head -3          # 200
```
Nothing public has changed yet. Now switch the site over:
```
cp -a /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-poker
sed -i 's#^import /opt/mixed-games/deploy/poker.caddy$#import /opt/mixed-games/deploy/poker-live.caddy#' /etc/caddy/Caddyfile
diff /etc/caddy/Caddyfile.before-poker /etc/caddy/Caddyfile     # exactly one line
caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
```
Check from the desktop:
```
curl -si https://poker.djiang.xyz/ | grep -iE '^HTTP|content-security'    # default-src 'self', from the server
.venv/bin/python tools/bots.py --create --url https://poker.djiang.xyz -n 2 --pace 1 2 --hands 3
```

## Update
```
ssh -A root@SERVER
cd /opt/mixed-games && git rev-parse HEAD && git pull --ff-only      # note the old commit
.venv/bin/pip install --no-cache-dir -c deploy/constraints.txt fastapi "uvicorn[standard]" pokerkit    # only if constraints changed
systemctl restart poker && sleep 2 && systemctl is-active poker && journalctl -u poker -n 20 --no-pager
```
- Tables and the live hand survive a restart. Players reconnect by themselves; Caddy holds page requests for up to 8 seconds.
- Static files are served from the checkout, so a `git pull` changes the page at once. Restart right after, so page and server match.
- If `deploy/poker.service` changed: `install` it again and `systemctl daemon-reload` before the restart.
- If `deploy/poker-live.caddy` changed: `caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy`.

## Roll back
To an earlier version:
```
cd /opt/mixed-games && git checkout <old commit> && systemctl restart poker       # later: git checkout main
```
A table the old version cannot read is skipped with a line in the log and stays in the database for the newer version.

To the bots-only prototype:
```
sed -i 's#deploy/poker-live.caddy$#deploy/poker.caddy#' /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy && systemctl disable --now poker
```

## Data and logs
- `/var/lib/poker/poker.db`, mode 0600 in a 0700 directory. Tables untouched for 48 hours are deleted by the server.
- **No backup, on purpose.** The file holds the live hand, and SPEC privacy rule 11 says decks and folded cards are erased when a hand
  ends. A copy would keep them. The nightly restic job copies /opt, /etc and /root, so the database must never move under /opt.
  The server also holds the file locked, so `sqlite3` cannot open it while the service runs.
- Swap and core dumps are off for the service for the same reason.
- `journalctl -u poker` holds only error types and line numbers. Caddy writes no access log for this site. Its error log would hold
  full paths, codes included, if `handle_errors` were removed from `poker-live.caddy`; keep that block.
- To wipe everything: `systemctl stop poker && rm /var/lib/poker/poker.db* && systemctl start poker`.

## Rate limits need the real client address
poker.djiang.xyz must stay a DNS-only record in Cloudflare (checked 2026-12-26: it resolves to the VPS itself). If it is ever proxied, see
"Running it" in docs/API.md first.
