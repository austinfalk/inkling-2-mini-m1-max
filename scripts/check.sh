#!/bin/sh
# Run every check CI runs. Run it before each commit.
#
#     sh scripts/check.sh [BASE]
#
# With BASE (main for a branch), it also checks the branch's commit messages
# and the files it changes against BASE.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 1
rc=0
run() { "$@" || { printf 'FAIL: %s\n' "$*"; rc=1; }; }
# The scans read tracked files only, so an untracked new script passes here and fails in CI.
new=$(git ls-files --others --exclude-standard -- 'scripts/*.sh' 'scripts/*.py' 'bench/*.sh' 'bench/*.py' 'config/*.sh')
if [ -n "$new" ]; then
	printf 'FAIL: untracked, so not scanned: %s. git add them first.\n' "$(echo "$new" | tr '\n' ' ')"
	rc=1
fi
run shellcheck -x -s sh scripts/*.sh config/*.sh bench/*.sh
run python3 bench/test_bench.py
run python3 scripts/test_agent_guard.py
run sh scripts/check-patch.sh
run sh scripts/check-public.sh
run sh scripts/check-rules.sh "$@"
if [ $# -gt 0 ]; then
	git log --format=%B "$1"..HEAD | sh scripts/check-public.sh --stdin || { echo 'FAIL: commit messages'; rc=1; }
fi
exit $rc
