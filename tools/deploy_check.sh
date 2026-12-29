#!/usr/bin/env bash
# Tries deploy/deploy.sh as it is, with releases that are broken on purpose, while bots play. About 4 minutes.
#
#   tools/deploy_check.sh
#
# Needs no root and touches nothing on this machine: it runs in a private view of the file system (unshare) where /opt, /var/lib and
# /etc/systemd/system are empty folders in memory. systemd itself is played by a small stand-in; the unit is not tested here.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
if [[ -z ${INSIDE:-} ]]; then
	[[ -z $(ss -Hltn 'sport = :7800 or sport = :7801') ]] || { echo "ports 7800 and 7801 must be free"; exit 1; }
	export INSIDE=1 BOTS_PYTHON=${PYTHON:-$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv/bin/python}
	exec unshare -Urmpf --mount-proc "$PWD/tools/deploy_check.sh"
fi
trap 'echo "NOT AS EXPECTED: line $LINENO"; cat /run/journal; cat /tmp/out 2>/dev/null; exit 1' ERR
ok() { echo "ok   $*"; }
health() { curl -fsS http://127.0.0.1:7800/healthz; }
get() { health | python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
fails() { if "$@" >/tmp/out 2>&1; then echo "should have failed: $*"; false; else tail -"${lines:-2}" /tmp/out | sed 's/^/       /'; fi; }
back() { for _ in $(seq 60); do health >/dev/null 2>&1 && return 0; sleep .5; done; false; }
backup() { runuser -u poker -- env -C /opt/mixed-games/current .venv/bin/python tools/backup.py "$@"; }

# --- the pretend server ---
src=$PWD
for d in /tmp /run /opt /var/lib /etc/systemd/system; do mount -t tmpfs tmpfs $d; done
grep -v '^poker:' /etc/passwd >/tmp/passwd; echo 'poker:x:0:0::/nonexistent:/usr/sbin/nologin' >>/tmp/passwd; mount --bind /tmp/passwd /etc/passwd
grep -v '^poker:' /etc/group >/tmp/group; echo 'poker:x:0:' >>/tmp/group; mount --bind /tmp/group /etc/group
mkdir /run/bin; export PATH=/run/bin:$PATH; touch /run/journal
ln -s "$(readlink -f "$BOTS_PYTHON")" /run/bin/python3
printf '#!/bin/bash\nshift 3; exec "$@"\n' >/run/bin/runuser
printf '#!/bin/bash\nshift 3; exec "$@"\n' >/run/bin/setpriv
printf '#!/bin/bash\ntail -20 /run/journal\n' >/run/bin/journalctl
cat >/run/bin/systemctl <<'SYSTEMCTL'
#!/bin/bash
# start, stop, restart, is-active, show MainPID for poker.service, read from the unit file. Restarts it when it dies.
unit=/etc/systemd/system/poker.service pid=/run/poker.pid
[[ " $* " == *poker.service* || " $* " == *" poker "* ]] || exit 0
stop() { touch /run/stopped; [[ -e $pid ]] && kill "$(<$pid)" 2>/dev/null; while [[ -e /run/supervised ]]; do sleep .05; done; true; }
start() {
	rm -f /run/stopped; touch /run/supervised
	(cd "$(sed -n 's/^WorkingDirectory=//p' $unit)" || exit
		while [[ ! -e /run/stopped ]]; do
			env $(sed -n 's/^Environment=//p' $unit) $(sed -n 's/^ExecStart=//p' $unit) & echo $! >$pid
			wait $!; rm -f $pid; [[ -e /run/stopped ]] || sleep 1
		done; rm -f /run/supervised) >>/run/journal 2>&1 </dev/null 9>&- &
}
case $1 in
	is-active) [[ -e $pid ]] ;;
	show) cat $pid 2>/dev/null || echo 0 ;;
	start) [[ -e /run/supervised ]] || start ;;
	stop | disable) stop ;;
	restart) stop; start ;;
esac
SYSTEMCTL
chmod +x /run/bin/*

# --- the pretend GitHub: two good releases, three broken in different ways, a good one ---
git config --global --add safe.directory '*' 2>/dev/null || true
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'
git clone -q "$src" /tmp/src
g() { git -C /tmp/src -c user.name=check -c user.email=check@example.invalid "$@"; }
release() { g add -A; g commit -q --allow-empty -m "$1"; g tag -a "release-$1" -m "Tests passed: pretend"; }
g checkout -q -B main
new=$(g rev-parse HEAD)
g rm -rq .; g checkout -q release-20261227-233621 -- .; release 1 # the last one that cannot hold its tables for an update
g rm -rq .; g checkout -q "$new" -- .; release 2
echo 'raise SystemExit("broken on purpose")' >>/tmp/src/poker/games.py; release 3
g checkout -q release-2 -- poker
sed -i 's/^    _config = Config.from_env()$/&\n    if _config.port == 7800:\n        raise SystemExit("broken on purpose, only when live")/' /tmp/src/poker/server.py; release 4
sed -i 's/^        raise SystemExit("broken on purpose, only when live")$/        import sqlite3; d = sqlite3.connect(_config.db); d.execute("UPDATE tables SET state=\x27{}\x27"); d.commit(); d.close()\n&/' /tmp/src/poker/server.py; release 5
g checkout -q release-2 -- poker; release 6
g tag release-7
git init -q --bare -b main /tmp/origin.git; g push -q /tmp/origin.git main --tags

# --- what is tried ---
git clone -q /tmp/origin.git /opt/mixed-games
cp /opt/mixed-games/deploy/deploy.sh /tmp/deploy.sh; deploy=/tmp/deploy.sh
fails $deploy release-7; ok "a tag not made by release.sh is refused"
$deploy release-1 | sed 's/^/       /'; ok "first release"
[[ $(curl -s -o /dev/null -w '%{http_code}' -H 'X-Forwarded-For: 203.0.113.9' http://127.0.0.1:7800/healthz) == 404 ]]; ok "healthz is hidden from the proxy"

table() { # one that plays through what follows. Its bots reconnect as browsers do, and it fails if an action is refused
	(cd /opt/mixed-games/current && exec .venv/bin/python -u tools/bots.py --create --quiet --url http://127.0.0.1:7800 --origin https://poker.djiang.xyz \
		-n 5 --pace .3 1.2 --timeouts 0) >/tmp/bots 2>&1 &
	bots=$!
	for _ in $(seq 60); do [[ $(get sockets) == 5 ]] && return; sleep .5; done; false
}
end_table() { kill -INT $bots; wait $bots; tail -1 /tmp/bots | sed 's/^/       /'; }
playing() { for _ in $(seq 20); do [[ $(get sockets) == 5 && $(get tables) == 1 && $(get skipped) == 0 ]] && return; sleep .5; done; health; false; }

table
fails $deploy release-2; playing; ok "a version that cannot pause between hands is not replaced while people are connected"
end_table; for _ in $(seq 20); do [[ $(get sockets) == 0 ]] && break; sleep .5; done
$deploy release-2 | tail -3 | sed 's/^/       /'; [[ $(get held) == 0 ]]; ok "but it is once they are gone"
table
WAIT=0 TRIES=1 fails $deploy release-6; playing; [[ $(get held) == 0 && $(readlink /opt/mixed-games/current) == *release-2 ]]; ok "a hand that takes too long: nothing changes"
$deploy release-6 | sed 's/^/       /'; playing; [[ $(get voided) == 0 && $(get held) == 0 ]]; ok "an update while people play"
$deploy back | tail -2 | sed 's/^/       /'; playing
boot=$(get boot); fails $deploy release-3; [[ $(get boot) == "$boot" ]]; ok "does not start: the running one was not touched"
fails $deploy release-4; playing; [[ $(get voided) == 0 && $(get held) == 0 && $(readlink /opt/mixed-games/current) == *release-2 ]]; ok "fails only once live: put back, the table plays on"
$deploy release-6 | tail -1 | sed 's/^/       /'; $deploy back | tail -1 | sed 's/^/       /'; playing
[[ $(get voided) == 0 && $(readlink /opt/mixed-games/current) == *release-2 ]]; ok "forward and back"
kill -9 "$(</run/poker.pid)"; sleep 1; back; playing; ok "kill -9"
backup make nightly | sed 's/^/       /'; ok "backup while people play"
fails backup restore "$(backup list | tail -1 | cut -d' ' -f1)"; ok "no restore while it runs"
end_table; ok "bots: nothing refused, no hand lost through all of it"

table
lines=3 fails $deploy release-5; playing; ok "ruined data: restored from the backup made before the deploy"
kill -INT $bots; wait $bots || true
backup list | sed 's/^/       /'
[[ $(stat -c %a /var/lib/poker /var/lib/poker/poker.db /var/lib/poker/backups | sort -u | tr '\n' ' ') == "600 700 " ]]; ok "only the owner can read the data"
[[ -z $(find /var/lib/poker -name 'trial*' -o -name '*.part') ]]; ok "nothing left behind"
[[ $(du -sm /opt/mixed-games/releases/release-2 | cut -f1) -lt 200 ]]; du -sm /opt/mixed-games/releases/release-2 | sed 's/^/       MB per release: /'
systemctl stop poker
