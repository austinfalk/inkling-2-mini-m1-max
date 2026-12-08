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
#   - a script that starts or restarts mlx-serve takes gpu_lock first, so it
#     cannot boot production under a bench window
# In the index: no tracked symlink
# With BASE, the files changed since BASE:
#   - a move of the deep-mountain pointer, the harness, does not ride with a
#     change to what it measures (patches/, bench/configs/, the LaunchAgent
#     template, recipe.json's engine, weights and launch)
#
# POSIX sh, and it sources nothing, so it also runs on Linux. It reads
# recipe.json with python3.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 1

out=$(mktemp) || exit 1
trap 'rm -f "$out"' EXIT

fail() { printf 'FAIL %s\n' "$1" >>"$out"; }

# code FLAGS... -e PATTERN -- PATHS: `file:line:text` matches outside comment
# lines and outside this file, whose comments and patterns name what it bans.
code() { git grep -n -I "$@" ':!scripts/check-rules.sh' | grep -v -E '^[^:]+:[0-9]+:[[:space:]]*#'; }

code -e 'Authorization' -- '*.sh' | grep -v 'curl_hdr "Authorization' \
	| while IFS= read -r l; do fail "$l: send the header with curl_hdr"; done

# shellcheck disable=SC2016 # the pattern names shell variables, unexpanded
code -E -e '(^|[^A-Za-z0-9_])(echo|printf)[^|]*(\$KEY([^A-Za-z0-9_]|$)|\$\{KEY\}|\$\(key\)|\$\(head -1 "?\$\{?KEY_FILE)' -- '*.sh' \
	| while IFS= read -r l; do fail "$l: prints the API key"; done
# Only lib.sh's key() reads the key file; a redirect into it writes, not reads.
code -E -e '(^|[^A-Za-z0-9_])(cat|head|tail|less|more)[[:space:]]([^|>]*[[:space:]])?"?\$\{?KEY_FILE' -- '*.sh' ':!scripts/lib.sh' \
	| while IFS= read -r l; do fail "$l: reads the API key: use key() or curl_hdr from lib.sh"; done

code -E -e '(^|[;&|({!]|\$\(|(then|do|else|if|until|while)[[:space:]])[[:space:]]*(/bin/)?launchctl[[:space:]]+(bootout|bootstrap)' -- 'scripts/*.sh' ':!scripts/lib.sh' \
	| while IFS= read -r l; do fail "$l: use start_job or stop_job from lib.sh"; done

for f in $(code -l -e 'MLX_SERVE_LABEL' -- 'scripts/*.sh' ':!scripts/lib.sh'); do
	code -E -e 'start_job|launchctl +(kickstart|bootstrap)' -- "$f" | grep -q . || continue
	code -E -e 'gpu_lock|mkdir[^#]*(window\.lock|LOCK)' -- "$f" | grep -q . || fail "$f: starts mlx-serve without gpu_lock"
done

# A link records a path on one machine (bench/out links to the results folder
# once migrated): never track one.
git ls-files -s | awk '$1 == "120000" { sub(/^[^\t]*\t/, ""); print }' \
	| while IFS= read -r l; do fail "$l: a tracked symlink: untrack it"; done

if [ $# -gt 0 ]; then
	base=$(git merge-base "$1" HEAD) || exit 1
	changed=$(git diff --name-only "$base" HEAD) || exit 1
	harness=$(printf '%s\n' "$changed" | grep -x 'deep-mountain')
	measured=$(printf '%s\n' "$changed" | grep -E '^(patches/|bench/configs/|config/com\.llmserver\.mlx-serve\.plist$)')
	# launch_sha256 hashes the recipe's engine, weights and launch, and
	# check-recipe.py holds it to them. A recipe new since BASE changes nothing.
	launch() { git show "$1:recipe.json" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin)["launch_sha256"])' 2>/dev/null; }
	was=$(launch "$base")
	[ -z "$was" ] || [ "$was" = "$(launch HEAD)" ] || measured=$(printf '%s\n%s' "$measured" "recipe.json (engine, weights or launch)")
	if [ -n "$harness" ] && [ -n "$measured" ]; then
		fail "the deep-mountain pointer moves with what it measures ($(echo "$measured" | grep . | tr '\n' ' ')): open them as two PRs"
	fi
fi

if [ -s "$out" ]; then
	cat "$out"
	exit 1
fi
printf 'ok   rules: key handling, launchd helpers, GPU lock%s\n' "${1:+, harness PR scope}"
