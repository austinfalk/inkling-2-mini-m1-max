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
# With BASE, the harness PR scope: a branch that moves the deep-mountain
# pointer, the harness, changes nothing the harness measures, so a new number
# after the move has one cause. Against the merge base with BASE, it measures:
#   - patches/, bench/configs/ and the LaunchAgent template
#   - recipe.json's engine, weights and launch, compared as values
#   - the settings file that recipe.json's bench.settings names, less the pins
#     and paths (bin, pack, src, reference, python, watch): those follow a pin
#     bump, whose own measured files show the change
#   - the noise file that bench.noise names, less commits appended to a
#     series' key.harness, which admit the new harness's rows to that noise
# The pointer is the gitlink, read with rev-parse, since git diff obeys
# submodule.*.ignore and diff.ignoreSubmodules. A BASE with no pointer is the
# PR that adds it, which the rule leaves alone.
#
# POSIX sh, and it sources nothing, so it also runs on Linux. The scope rule
# reads the JSON with python3, and fails when python3 does.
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

# measured_json BASE: a line for each JSON part of the scope rule that differs
# between BASE and HEAD.
measured_json() {
	python3 - "$1" <<'EOF'
import json, subprocess, sys

REVS = (sys.argv[1], "HEAD")
PINS = ("bin", "pack", "src", "reference", "python", "watch")


def git(*args):
    return subprocess.run(["git", *args], stdout=subprocess.PIPE, text=True, check=True).stdout


def show(rev, path):
    """The JSON file at rev:path, or None when rev has none."""
    entry = git("ls-tree", rev, "--", path).split() if path else []
    return json.loads(git("cat-file", "blob", entry[2])) if entry else None


def canon(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def named(key):
    """The file recipe.json's bench.KEY names: its name, and its JSON at BASE and at HEAD."""
    names = [((r or {}).get("bench") or {}).get(key) for r in recipes]
    return names[1] or names[0], [show(rev, n) for rev, n in zip(REVS, names)]


recipes = [show(rev, "recipe.json") for rev in REVS]
if len({canon([(r or {}).get(k) for k in ("engine", "weights", "launch")]) for r in recipes}) > 1:
    print("recipe.json's engine, weights or launch")
name, settings = named("settings")
if len({canon({k: v for k, v in (s or {}).items() if k not in PINS}) for s in settings}) > 1:
    print(f"{name} beyond its pins and paths")
name, (was, now) = named("noise")
for old, new in zip((was or {}).get("series", []), (now or {}).get("series", [])):
    h0, h1 = old["key"].get("harness"), new["key"].get("harness")
    if isinstance(h0, list) and isinstance(h1, list) and h1[:len(h0)] == h0:
        new["key"]["harness"] = h0
if canon(was) != canon(now):
    print(f"{name} beyond commits appended to a series' key.harness")
EOF
}

if [ $# -gt 0 ]; then
	if ! git rev-parse -q --verify "$1^{commit}" >/dev/null; then
		fail "BASE $1 is not a commit"
	elif ! base=$(git merge-base "$1" HEAD); then
		fail "BASE $1 and HEAD have no merge base"
	elif was=$(git rev-parse -q --verify "$base:deep-mountain") &&
		[ "$was" != "$(git rev-parse -q --verify HEAD:deep-mountain)" ]; then
		paths=$(git diff-tree -r --name-only "$base" HEAD -- patches bench/configs config/com.llmserver.mlx-serve.plist) ||
			fail "git diff-tree could not list the files changed since $base"
		json=$(measured_json "$base") ||
			fail "python3 exited $? comparing recipe.json, its settings and its noise with BASE: the scope rule needs it"
		measured=$(printf '%s\n%s\n' "$paths" "$json" | awk 'NF { printf "%s%s", s, $0; s = ", " }')
		[ -z "$measured" ] ||
			fail "the deep-mountain pointer moves with what it measures ($measured): open them as two PRs"
	fi
fi

if [ -s "$out" ]; then
	cat "$out"
	exit 1
fi
printf 'ok   rules: key handling, launchd helpers, GPU lock%s\n' "${1:+, harness PR scope}"
