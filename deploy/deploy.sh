#!/usr/bin/env bash
# Puts a release on this server, or puts the last one back. Run as root on the server.
#
#   deploy/deploy.sh                 the newest release
#   deploy/deploy.sh release-...     that one, older ones too
#   deploy/deploy.sh back            the one that ran before this one
#
# Also does the very first install: the user, the folders, the units. It never touches Caddy or the checkout in /opt/mixed-games,
# so whatever the site shows now stays until deploy/site.sh switches it.
#
# A release is a tag that tools/release.sh makes after all tests passed. Each gets a folder of its own under
# /opt/mixed-games/releases, with its own Python packages; `current` points at the one that runs. Until everything about the
# new one has been tried on a copy of the data, the running server is not touched. If anything fails after that, the old one is back.
set -euo pipefail

BASE=/opt/mixed-games
DATA=/var/lib/poker
PORT=7800
TRY_PORT=7801
ORIGIN=https://poker.djiang.xyz
KEEP=4
HOLD=$DATA/hold
WAIT=${WAIT:-200} # seconds a running hand may take. Less than HOLD_SECONDS in poker/server.py: after that the tables go on by themselves
TRIES=${TRIES:-3} # so many times, with a minute and a half of play in between, before the update gives up
UNITS="poker.service poker-backup.service poker-backup.timer"

say() { echo "$(date +%H:%M:%S) $*"; }
die() { say "FAILED: $*"; trap - EXIT; exit 1; }
# setpriv and env replace themselves with the command, so a signal to it reaches Python
AS="setpriv --reuid=poker --regid=poker --init-groups env"
health() { curl -fsS --max-time 3 "http://127.0.0.1:$1/healthz" 2>/dev/null; }
field() { python3 -c 'import json, sys; print(json.load(sys.stdin).get(sys.argv[1], 0))' "$1"; }

wait_healthy() { # port, seconds
	for _ in $(seq $(($2 * 5))); do
		health "$1" >/dev/null && return 0
		sleep .2
	done
	return 1
}

play() { # folder, port, origin: bots play a short game against that server
	local out=/run/poker-deploy-play
	if ! $AS -C "$1" timeout 90 .venv/bin/python tools/bots.py --create --quiet --url "http://127.0.0.1:$2" --origin "$3" \
		-n 3 --fast --timeouts 0 --hands 3 >$out 2>&1; then
		sed 's/^/    /' $out
		return 1
	fi
	say "  bots: $(tail -1 $out)"
}

activate() { # folder: make it the one that runs. Every step is chained, because `set -e` is off where this is called
	local u
	for u in $UNITS; do install -m 644 "$1/deploy/$u" "/etc/systemd/system/$u" || return 1; done
	systemctl daemon-reload &&
		ln -sfn "$1" "$BASE/current.new" && mv -T "$BASE/current.new" "$BASE/current" &&
		systemctl enable -q poker.service poker-backup.timer &&
		systemctl start poker-backup.timer &&
		systemctl restart poker.service
}

backup() { # kind
	$AS -C "$NEW" .venv/bin/python tools/backup.py --db $DATA/poker.db make "$1" | awk '{print $1}'
}

# Tables finish the hand that runs, and wait. The server ends that by itself some minutes after the file was made (HOLD_SECONDS).
# A version from before it knew this would die of the signal, so ask first.
tell_hold() {
	local pid
	health $PORT | grep -q '"held"' || return 0
	pid=$(systemctl show -p MainPID --value poker)
	((pid > 0)) && kill -USR2 "$pid"
}
release_tables() { rm -f "$HOLD" && tell_hold || true; }
hold_tables() {
	local now
	if ! health $PORT | grep -q '"held"'; then
		now=$(health $PORT | field sockets || echo 0)
		# PAUSED=1: whoever hosts has paused the game, and everybody loads the page again afterwards
		((now == 0)) || [[ -n ${PAUSED:-} && $(health $PORT | field hands) == 0 ]] ||
			{ say "$now people are connected, and the running version cannot pause between hands"; return 2; }
		install -m 600 -o poker -g poker /dev/null "$HOLD" # the new version finds it when it starts
		return 0
	fi
	say "waiting for the hands that run"
	install -m 600 -o poker -g poker /dev/null "$HOLD"
	tell_hold
	sleep 1
	for _ in $(seq $((WAIT * 2))); do
		now=$(health $PORT) && (($(field busy <<<"$now") == 0)) && { touch "$HOLD"; return 0; }
		sleep .5
	done
	say "a hand is still running after $WAIT seconds"
	return 1
}

skipped() { health "$1" | field skipped; }

go_live() {
	local now
	activate "$NEW" && wait_healthy $PORT 30 && now=$(health $PORT) || return 1
	say "live: $now"
	(($(field skipped <<<"$now") <= SKIPPED && $(field voided <<<"$now") == 0)) || { say "it could not read a table or a hand"; return 1; }
	play "$NEW" $PORT $ORIGIN
}

put_back() {
	say "FAILED after the switch. Putting back what ran before"
	journalctl -u poker -n 15 --no-pager -o cat | sed 's/^/    /' || true
	if [[ -z $OLD ]]; then
		systemctl disable -q --now poker.service poker-backup.timer || true
		rm -f "$BASE/current"
		rm -f "$HOLD"
		die "there was nothing before this, so the server is stopped"
	fi
	activate "$OLD" || true
	if ! wait_healthy $PORT 30 || (($(skipped $PORT) > SKIPPED)); then
		say "The old version cannot read the data any more. Restoring $BACKUP"
		systemctl stop poker
		$AS -C "$NEW" .venv/bin/python tools/backup.py --db $DATA/poker.db --pid 0 restore "$BACKUP"
		systemctl start poker
		wait_healthy $PORT 30 || die "THE SERVER IS DOWN. See deploy/GAMENIGHT.md"
	fi
	release_tables
	die "$TAG is not live. $(basename "$OLD") is running again"
}

((EUID == 0)) || die "run as root"
trap 'say "FAILED before the switch. Nothing that runs was changed"' EXIT
exec 9>/run/poker-deploy.lock
flock -n 9 || die "another deploy is running"
OLD=$(readlink "$BASE/current" 2>/dev/null || true)
[[ -d $OLD ]] || OLD=
for dir in "$BASE" "$(dirname $DATA)"; do
	(($(df --output=avail -m "$dir" | tail -1) > 700)) || die "less than 700 MB free on the disk of $dir"
done

# --- which release ---
if [[ ${1:-} == back ]]; then
	TAG=$(cat "$BASE/previous" 2>/dev/null) && [[ -d $BASE/releases/$TAG ]] || die "no earlier release here"
else
	git -C "$BASE" fetch -q --tags origin
	TAG=${1:-$(git -C "$BASE" tag -l 'release-*' | sort | tail -1)}
	[[ $TAG == release-* ]] || die "no release tag. Make one with tools/release.sh and push it"
	[[ $(git -C "$BASE" tag -l --format='%(contents:subject)' "$TAG") == "Tests passed"* ]] || die "$TAG was not made by tools/release.sh"
	git -C "$BASE" merge-base --is-ancestor "$TAG^{commit}" origin/main || die "$TAG is not part of main"
fi
NEW=$BASE/releases/$TAG
[[ $OLD != "$NEW" ]] || { say "$TAG is already running"; exit 0; }
say "$TAG ($(git -C "$BASE" rev-parse --short "$TAG^{commit}")), now running: $(basename "${OLD:-nothing}")"

# --- build it beside the running one ---
getent passwd poker >/dev/null || useradd --system --user-group --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin poker
install -d -m 700 -o poker -g poker "$DATA"
if [[ ! -d $NEW ]]; then
	part=$BASE/releases/.building
	rm -rf "${part:?}"
	install -d -m 755 "$BASE/releases" "$part"
	git -C "$BASE" archive "$TAG" | tar -x -C "$part"
	chmod -R u=rwX,go=rX "$part"
	(umask 022 && python3 -m venv "$part/.venv" &&
		"$part/.venv/bin/pip" install -q --no-cache-dir --disable-pip-version-check --only-binary=:all: --no-deps -r "$part/deploy/constraints.txt" &&
		"$part/.venv/bin/python" -m pip check >/dev/null && "$part/.venv/bin/python" -m compileall -q "$part/poker" "$part/tools")
	mv "$part" "$NEW"
fi
say "built"

# --- back up, and try the new one on the copy ---
BACKUP='' SKIPPED=0
if systemctl is-active -q poker; then SKIPPED=$(skipped $PORT 2>/dev/null) || SKIPPED=0; fi
if [[ -f $DATA/poker.db ]]; then BACKUP=$(backup deploy); say "backup $BACKUP"; fi
[[ -z $(ss -Hltn "sport = :$TRY_PORT") ]] || die "port $TRY_PORT is in use"
trial=$(mktemp -d "$DATA/trial.XXXX")
chown poker: "$trial"
if [[ -n $BACKUP ]]; then install -m 600 -o poker -g poker "$DATA/backups/$BACKUP/"*.db "$trial/"; fi
$AS -C "$NEW" POKER_DB="$trial/poker.db" POKER_PORT=$TRY_PORT POKER_ORIGIN=http://127.0.0.1:$TRY_PORT POKER_INSECURE_COOKIES=1 \
	.venv/bin/python -m poker.server >"$trial/log" 2>&1 &
trial_pid=$!
why=''
if ! wait_healthy $TRY_PORT 20; then
	why="the new version does not start"
	tail -15 "$trial/log"
elif (($(skipped $TRY_PORT) > SKIPPED)); then why="the new version cannot read a table in the database"
elif ! play "$NEW" $TRY_PORT http://127.0.0.1:$TRY_PORT; then why="the trial game failed"; fi
kill $trial_pid 2>/dev/null || true
wait $trial_pid 2>/dev/null || true
rm -rf "${trial:?}"
[[ -z $why ]] || die "$why. Nothing that runs was changed"
say "trial passed"

# --- switch ---
if systemctl is-active -q poker; then
	trap 'release_tables; say "FAILED before the switch. Nothing that runs was changed"' EXIT
	for try in $(seq "$TRIES"); do
		code=0
		hold_tables || code=$?
		((code)) || break
		release_tables
		((code == 1 && try < TRIES)) || die "play goes on with the old version. Try again later"
		say "play goes on. Next try in 90 seconds"
		sleep 90
	done
	BACKUP=$(backup deploy) # nobody plays now, so going back to this loses nothing
fi
paused=$SECONDS
trap - EXIT
if ! go_live; then put_back; fi
release_tables
say "tables waited $((SECONDS - paused)) seconds for the switch"
if [[ -n $OLD ]]; then basename "$OLD" >"$BASE/previous"; fi

ls -1dt "$BASE"/releases/release-* | tail -n +$((KEEP + 1)) | while read -r old; do
	[[ $old == "$NEW" || $old == "$OLD" ]] || rm -rf "${old:?}"
done
if [[ -n $OLD ]] && ! cmp -s "$OLD/deploy/poker-live.caddy" "$NEW/deploy/poker-live.caddy"; then
	say "The Caddy file changed: caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy"
fi
say "DONE: $TAG is live"
