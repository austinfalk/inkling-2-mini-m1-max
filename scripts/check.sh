#!/bin/sh
# Run every check CI runs on the tree and the commits. Run it before each commit.
# CI also scans the PR's title and body and requires its ## Tradeoffs section.
#
#     sh scripts/check.sh [BASE]
#
# deep-mountain's scripts/check.sh does the work: shellcheck, every tracked
# test_*.py, the public scan, the recipe check and this repo's own
# scripts/check-*.sh (check-patch.sh, check-rules.sh). With BASE (origin/main
# for a branch), it also checks the branch's commit messages and the files it
# changes against BASE.
cd "$(git rev-parse --show-toplevel)" || exit 1
[ -f deep-mountain/scripts/check.sh ] || {
	echo 'FAIL: deep-mountain/ is not checked out: run git submodule update --init'
	exit 1
}
exec sh deep-mountain/scripts/check.sh "$@"
