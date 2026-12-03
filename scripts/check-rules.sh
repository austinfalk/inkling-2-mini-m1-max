#!/bin/sh
# Fail on a break of a repo rule that a pattern can catch.
#
#     sh scripts/check-rules.sh [BASE]
#
# In tracked shell scripts:
#   - an Authorization header reaches curl only through curl_hdr, on stdin,
#     so the key never shows on a command line
#   - no echo or printf prints the key
#   - under scripts/, only lib.sh calls `launchctl bootout` or `bootstrap`:
#     the others use start_job and stop_job, which wait for the job to go
# With BASE, the files changed since BASE:
#   - a change to the harness does not ride with a change to what it measures
#     (patches/, bench/configs/, the LaunchAgent template)
#
# POSIX sh, and it sources nothing, so it also runs on Linux.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 1

out=$(mktemp) || exit 1
trap 'rm -f "$out"' EXIT

fail() { printf 'FAIL %s\n' "$1" >>"$out"; }

git grep -n -I -e 'Authorization' -- '*.sh' | grep -v 'curl_hdr "Authorization' \
	| while IFS= read -r l; do fail "$l: send the header with curl_hdr"; done

# shellcheck disable=SC2016 # the pattern names shell variables, unexpanded
git grep -n -I -E -e '(echo|printf)[^|]*(\$KEY\b|\$\{KEY\}|\$\(key\)|\$\(head -1 "?\$KEY_FILE)' -- '*.sh' \
	| while IFS= read -r l; do fail "$l: prints the API key"; done

git grep -n -I -E -e 'launchctl +(bootout|bootstrap)' -- 'scripts/*.sh' ':!scripts/lib.sh' \
	| while IFS= read -r l; do fail "$l: use start_job or stop_job from lib.sh"; done

if [ $# -gt 0 ]; then
	changed=$(git diff --name-only "$1"...HEAD) || exit 1
	harness=$(printf '%s\n' "$changed" | grep -E '^bench/((bench|corpus|test_bench)\.py|(window|build)\.sh)$')
	measured=$(printf '%s\n' "$changed" | grep -E '^(patches/|bench/configs/|config/com\.llmserver\.mlx-serve\.plist$)')
	if [ -n "$harness" ] && [ -n "$measured" ]; then
		fail "the harness ($(echo "$harness" | tr '\n' ' ')) changes with what it measures ($(echo "$measured" | tr '\n' ' ')): open them as two PRs"
	fi
fi

if [ -s "$out" ]; then
	cat "$out"
	exit 1
fi
printf 'ok   rules: key handling, launchd helpers%s\n' "${1:+, harness PR scope}"
