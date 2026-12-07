#!/bin/sh
# The lines of a PR body a merge decision rests on, word for word: its
# "## Tradeoffs" section, then every line anywhere in the body that says
# "pending", "inferred", "not measured", "floor" or "provisional" as a word, in
# any case. Read it before deciding; it adds nothing of its own.
#
#     sh scripts/decision-card.sh PR     # a PR number or URL, read with gh
#     sh scripts/decision-card.sh -      # a body on stdin
set -eu
[ $# -eq 1 ] || { echo "usage: sh scripts/decision-card.sh PR|-" >&2; exit 2; }
if [ "$1" = - ]; then
	body=$(cat)
else
	body=$(gh pr view "$1" --json body -q .body)
fi
printf '%s\n' "$body" | awk '
{ sub(/\r$/, "") }
/^## / { t = ($0 ~ /^## Tradeoffs([[:space:]:]|$)/) }
t { print; shown = 1 }
END { if (!shown) print "(no \"## Tradeoffs\" section)" }'
echo
echo "## Caveats"
printf '%s\n' "$body" | tr -d '\r' | grep -i -w -E 'pending|inferred|not measured|floor|provisional' || echo "(none)"
