#!/usr/bin/env bash
# Tests exactly what is committed, then tags it as a release that deploy/deploy.sh accepts. Pushes nothing.
#
#   tools/release.sh            PLAYWRIGHT=<python with playwright> to choose it; without one the browser tests are not run, and it stops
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
# One after the other: the browser tests time out when the machine is busy with the unit tests. All of them run, to see every failure at once.
bad=0
nice "$python" -m pytest -q -n "${TEST_WORKERS:-4}" || bad=1
"$PLAYWRIGHT" tools/e2e.py || bad=1  # not nice: next to other work on the machine the pages would starve
nice "$python" tools/survive.py restart --rounds 4 || bad=1
((bad == 0)) || { echo "Tests failed. No release."; exit 1; }
[[ -z $(git status --porcelain) && $(git rev-parse HEAD) == "$commit" ]] || { echo "The files changed during the tests."; exit 1; }
tag=release-$(date -u +%Y%m%d-%H%M%S)
git tag -a "$tag" -m "Tests passed: pytest, end to end in browsers, restarts in the middle of hands"
echo "$tag. Next: git push origin main $tag"
