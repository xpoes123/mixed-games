#!/usr/bin/env bash
# What poker.djiang.xyz shows. Run as root on the server.
#
#   deploy/site.sh live          the real tables (poker.service must be healthy)
#   deploy/site.sh prototype     the page with bots, as before
#
# Changes one line of the Caddyfile, and only if Caddy accepts the result. No other site is interrupted.
set -euo pipefail
file=${CADDYFILE:-/etc/caddy/Caddyfile}
prototype=/opt/mixed-games/deploy/poker.caddy
live=/opt/mixed-games/current/deploy/poker-live.caddy
case ${1:-} in
	live) to=$live; curl -fsS --max-time 3 http://127.0.0.1:7800/healthz || exit 1; echo ;;
	prototype) to=$prototype ;;
	*) sed -n '2,8p' "$0"; exit 1 ;;
esac
new=$file.poker-new
sed -E "s#^import ($prototype|$live|/opt/mixed-games/deploy/poker-live.caddy)\$#import $to#" "$file" >"$new"
[[ $(grep -cx "import $to" "$new") == 1 ]] || { echo "The import line for poker is not in $file. Nothing was changed"; rm "$new"; exit 1; }
caddy validate --adapter caddyfile --config "$new" 2>&1 | tail -1 || { echo "Caddy refuses it. Nothing was changed"; rm "$new"; exit 1; }
cp -a "$file" "$file.before-poker"
cat "$new" >"$file" # keeps owner and mode
rm "$new"
systemctl reload caddy
echo "poker.djiang.xyz now shows: $1"
