#!/usr/bin/env bash
# Tests exactly what is committed, then tags it as a release that deploy/deploy.sh accepts. Pushes nothing.
#
#   tools/release.sh            about four minutes. PLAYWRIGHT=<python with playwright> to choose it; without one the browser tests are not run, and it stops
#
# Then: git push origin main <the tag it prints>
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -z $(git status --porcelain) ]] || { echo "There are changes that are not committed."; exit 1; }
[[ $(git branch --show-current) == main ]] || { echo "Releases are made on main."; exit 1; }
commit=$(git rev-parse HEAD)
root=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
python=$([[ -x .venv/bin/python ]] && echo "$PWD/.venv/bin/python" || echo "$root/.venv/bin/python")
"${PLAYWRIGHT:?set PLAYWRIGHT to a Python that has playwright}" -c 'import playwright'
last=$(git describe --tags --match 'release-*' --abbrev=0 2>/dev/null || true)
if [[ -n $last ]] && ! git diff --quiet "$last" -- poker/static && git diff --quiet "$last" -- poker/static/news.js; then
  echo "Reminder: the page has changed since $last, but poker/static/news.js has nothing new. Not needed if nobody would notice."
fi
out=${SUITE_OUT:-$HOME/data/mixed-games/suite}
"$python" tools/suite.py --workers "${TEST_WORKERS:-8}" --out "$out" || { echo "Tests failed. No release."; exit 1; }
[[ -z $(git status --porcelain) && $(git rev-parse HEAD) == "$commit" ]] || { echo "The files changed during the tests."; exit 1; }
flaky=$("$python" -c 'import json, sys; [print(f"Flaky, passed when tried again: {k}: {v}") for k, v in json.load(open(sys.argv[1]))["flaky"].items()]' "$out/result.json")
where=$("$python" -c 'import json, sys; t = json.load(open(sys.argv[1]))["tests"]; print(f"{t[\"all\"]} tests in pytest: {t[\"here\"]} here, {t[\"second machine\"]} on the second machine. All of them, not a part")' "$out/result.json")
tag=release-$(date -u +%Y%m%d-%H%M%S)
git tag -a "$tag" -m "Tests passed: pytest, end to end in browsers, restarts in the middle of hands" -m "$where" ${flaky:+-m "$flaky"}
[[ -z $flaky ]] || echo "$flaky"
echo "$tag. Next: git push origin main $tag"
