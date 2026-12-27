#!/usr/bin/env bash
# Puts a release on this server, or puts the last one back. Run as root on the server.
#
#   deploy/deploy.sh                 the newest release
#   deploy/deploy.sh release-...     that one, older ones too
#   deploy/deploy.sh back            the one that ran before this one
#
# A release is a tag that tools/release.sh makes after all tests passed. Each gets a folder of its own under
# /opt/mixed-games/releases, with its own Python packages; `current` points at the one that runs. Until everything about the
# new one has been tried on a copy of the data, the running server is not touched. If anything fails after that, the old one is back.
set -Eeuo pipefail

BASE=/opt/mixed-games
DATA=/var/lib/poker
PORT=7800
TRY_PORT=7801
ORIGIN=https://poker.djiang.xyz
KEEP=4
UNITS="poker.service poker-backup.service poker-backup.timer"

say() { echo "$(date +%H:%M:%S) $*"; }
die() { say "FAILED: $*"; exit 1; }
as_poker() { runuser -u poker -- env -C "$1" PYTHONDONTWRITEBYTECODE=1 "${@:2}"; }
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
	as_poker "$1" timeout 90 "$1/.venv/bin/python" tools/bots.py --create --quiet --url "http://127.0.0.1:$2" --origin "$3" \
		-n 3 --fast --timeouts 0 --hands 3 >/tmp/poker-deploy-play 2>&1 || { sed 's/^/    /' /tmp/poker-deploy-play; return 1; }
	say "  bots: $(tail -1 /tmp/poker-deploy-play)"
}

activate() { # folder: make it the one that runs
	for u in $UNITS; do install -m 644 "$1/deploy/$u" "/etc/systemd/system/$u"; done
	systemctl daemon-reload
	ln -sfn "$1" "$BASE/current.new" && mv -T "$BASE/current.new" "$BASE/current"
	systemctl enable -q poker.service poker-backup.timer
	systemctl start poker-backup.timer
	systemctl restart poker.service
}

backup() { # kind
	as_poker "$NEW" "$NEW/.venv/bin/python" tools/backup.py --db "$DATA/poker.db" make "$1" | awk '{print $1}'
}

put_back() {
	trap - ERR
	say "FAILED after the switch. Putting back what ran before"
	journalctl -u poker -n 15 --no-pager -o cat | sed 's/^/    /' || true
	if [[ -z $OLD ]]; then
		systemctl disable -q --now poker.service
		die "there was nothing before this, so the server is stopped"
	fi
	activate "$OLD" || true
	if ! wait_healthy $PORT 30 || (($(health $PORT | field skipped) > SKIPPED)); then
		say "The old version cannot read the data any more. Restoring $BACKUP"
		systemctl stop poker
		as_poker "$NEW" "$NEW/.venv/bin/python" tools/backup.py --db "$DATA/poker.db" --pid 0 restore "$BACKUP"
		systemctl start poker
		wait_healthy $PORT 30 || die "THE SERVER IS DOWN. See deploy/GAMENIGHT.md"
	fi
	die "$TAG is not live. $(basename "$OLD") is running again"
}

((EUID == 0)) || die "run as root"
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
	mkdir -p "$part"
	git -C "$BASE" archive "$TAG" | tar -x -C "$part"
	chmod -R u=rwX,go=rX "$part"
	(umask 022 && python3 -m venv "$part/.venv" &&
		"$part/.venv/bin/pip" install -q --no-cache-dir --disable-pip-version-check --only-binary=:all: --no-deps -r "$part/deploy/constraints.txt" &&
		"$part/.venv/bin/python" -m pip check -q && "$part/.venv/bin/python" -m compileall -q "$part/poker" "$part/tools")
	mv "$part" "$NEW"
fi
say "built"

# --- back up, and try the new one on the copy ---
BACKUP= SKIPPED=0
if systemctl is-active -q poker; then SKIPPED=$(health $PORT | field skipped || echo 0); fi
if [[ -f $DATA/poker.db ]]; then BACKUP=$(backup deploy); say "backup $BACKUP"; fi
[[ -z $(ss -Hltn "sport = :$TRY_PORT") ]] || die "port $TRY_PORT is in use"
trial=$(mktemp -d "$DATA/trial.XXXX")
chown poker: "$trial"
if [[ -n $BACKUP ]]; then install -m 600 -o poker -g poker "$DATA/backups/$BACKUP/"*.db "$trial/"; fi
as_poker "$NEW" POKER_DB="$trial/poker.db" POKER_PORT=$TRY_PORT POKER_ORIGIN=http://127.0.0.1:$TRY_PORT POKER_INSECURE_COOKIES=1 \
	"$NEW/.venv/bin/python" -m poker.server >"$trial/log" 2>&1 &
trial_pid=$!
end_trial() { kill $trial_pid 2>/dev/null || true; wait $trial_pid 2>/dev/null || true; rm -rf "${trial:?}"; }
trap end_trial EXIT
wait_healthy $TRY_PORT 20 || { tail -15 "$trial/log"; die "the new version does not start. Nothing was changed"; }
(($(health $TRY_PORT | field skipped) <= SKIPPED)) || die "the new version cannot read a table in the database. Nothing was changed"
play "$NEW" $TRY_PORT http://127.0.0.1:$TRY_PORT || die "the trial game failed. Nothing was changed"
end_trial
trap - EXIT
say "trial passed"

# --- switch ---
before=$(health $PORT || echo '{}')
trap put_back ERR
activate "$NEW"
wait_healthy $PORT 30
now=$(health $PORT)
say "live: $now"
(($(field skipped <<<"$now") <= SKIPPED && $(field voided <<<"$now") == 0 && $(field tables <<<"$now") >= $(field tables <<<"$before")))
play "$NEW" $PORT $ORIGIN
trap - ERR
if [[ -n $OLD ]]; then basename "$OLD" >"$BASE/previous"; fi

ls -1dt "$BASE"/releases/release-* | tail -n +$((KEEP + 1)) | while read -r old; do
	[[ $old == "$NEW" || $old == "$OLD" ]] || rm -rf "${old:?}"
done
if [[ -n $OLD ]] && ! cmp -s "$OLD/deploy/poker-live.caddy" "$NEW/deploy/poker-live.caddy"; then
	say "The Caddy file changed: caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy"
fi
say "DONE: $TAG is live"
