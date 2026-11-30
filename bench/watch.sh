#!/bin/sh
# Each pinned source's newest revision against its pin, then mlx-serve's
# commits since the pinned one that name a fix, Inkling, sampling, M1 or
# speculative decoding. It reads public APIs and changes nothing. Run it at
# the start of a session (docs/improving.md, "Checking the sources").
#
#   sh bench/watch.sh
#
# A line marked NEW is a candidate for the NEXT.md queue. Needs gh and curl.
set -u
R=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/pins.sh
. "$R/scripts/pins.sh"

# line NAME PINNED LATEST [NOTE]. Two commit hashes match on a common prefix.
line() {
	if [ -z "$3" ]; then
		state='??? '
	elif [ "$2" = "$3" ]; then
		state='    '
	else
		state='NEW '
		case $2$3 in
		*[!0-9a-f]*) ;;
		*) case $2 in "$3"*) state='    ' ;; esac; case $3 in "$2"*) state='    ' ;; esac ;;
		esac
	fi
	printf '%s%-34s pinned %-12.12s latest %-12.12s %s\n' "$state" "$1" "$2" "$3" "${4:-}"
}
hf() {  # REPO FIELD: the model's current sha, or a sibling file's LFS SHA-256
	curl -fsS -m 30 "https://huggingface.co/api/models/$1${3:-}" 2>/dev/null | python3 -c '
import json, sys
j = json.load(sys.stdin)
f = sys.argv[1]
if f == "sha":
    print(j["sha"], j.get("lastModified", ""))
else:
    print(next((e["lfs"]["oid"] for e in j if e.get("path") == f and e.get("lfs")), ""))
' "$2" 2>/dev/null
}

hf_line() {  # REPO PINNED-REVISION
	got=$(hf "$1" sha)
	line "$1" "$2" "${got%% *}" "${got#* }"
}
hf_line "$LLM_SOURCE_REPO" "$LLM_SOURCE_REVISION"
hf_line "$LLM_DRAFT_REPO" "$LLM_DRAFT_REVISION"
hf_line "$LLM_ADAPTER_REPO" "$LLM_ADAPTER_REVISION"
# A new AtomicChat revision counts only if the LoRA file itself changed.
lora=$(awk '!/^#/ {print $1; exit}' "$R/config/adapter-source.sha256")
line "  its LoRA file" "$lora" "$(hf "$LLM_ADAPTER_REPO" Inkling-2-Mini-Uncensored-LoRA.gguf /tree/main)"

tag=$(gh release list -R ddalcu/mlx-serve -L 1 --json tagName --jq '.[0].tagName' 2>/dev/null)
line "ddalcu/mlx-serve release" "$MLX_SERVE_TAG" "$tag"
namp=$(gh api repos/namp/mlx-serve-inkling2-m1/commits --jq '.[0] | "\(.sha) \(.commit.committer.date[:10])"' 2>/dev/null)
line "namp/mlx-serve-inkling2-m1" "$NAMP_PATCH_COMMIT" "${namp%% *}" "${namp#* }"
for r in paperniuk/splash incoai/splash; do
	got=$(gh release list -R "$r" -L 1 --json tagName,publishedAt --jq '.[0] | "\(.tagName) \(.publishedAt[:10])"' 2>/dev/null)
	printf '    %-34s latest %s (no pin: an engine to bench)\n' "$r" "${got:-none}"
done

echo
echo "mlx-serve main since ${MLX_SERVE_COMMIT%"${MLX_SERVE_COMMIT#????????}"}, commits that name fix, inkling, sampl, m1 or spec:"
gh api "repos/ddalcu/mlx-serve/compare/$MLX_SERVE_COMMIT...main" \
	--jq '"\(.ahead_by) commits ahead of the pin in all", (.commits[] | "\(.sha[:8]) \(.commit.committer.date[:10]) \(.commit.message | split("\n")[0])")' \
	| awk 'NR == 1 || tolower($0) ~ /fix|inkling|sampl|m1|spec/ { print "  " $0 }'
