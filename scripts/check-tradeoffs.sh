#!/bin/sh
# Fails unless the PR body on stdin has a "## Tradeoffs" section with text in
# it ("None" counts); HTML comments, such as the template's, do not. Also fails
# when an item of "## Verification" opens with "Pending" and Tradeoffs does not
# repeat its text after the label, so what is still unmeasured shows where the
# change's cost is read.
#
#     printf '%s\n' "$PR_BODY" | sh scripts/check-tradeoffs.sh
awk '
function squash(s) { gsub(/[[:space:]]+/, " ", s); sub(/^ /, "", s); sub(/ $/, "", s); return s }
function close_item() { if (item != "") pending[++np] = squash(item); item = "" }
{ sub(/\r$/, "") }
/^## / { close_item(); t = 0; v = 0 }
/^## Tradeoffs([[:space:]:]|$)/ { t = 1; found = 1; sub(/^## Tradeoffs[[:space:]:]*/, ""); if ($0 ~ /[^[:space:]]/) text = 1; trade = trade " " $0; next }
/^## Verification([[:space:]:]|$)/ { v = 1; next }
v {
	if ($0 ~ /^[[:space:]]*[-*+][[:space:]]/ || $0 ~ /^[[:space:]]*$/) close_item()
	line = $0
	if (sub(/^[[:space:]]*[-*+][[:space:]]+(\*\*)?[Pp]ending([[:space:]]*\*\*)?[[:space:]]*:?([[:space:]]*\*\*)?/, "", line)) item = " " line
	else if (item != "") item = item " " line
}
t {
	line = $0
	if (c) { if (i = index(line, "-->")) { line = substr(line, i + 3); c = 0 } else next }
	while (i = index(line, "<!--")) {
		rest = substr(line, i + 4)
		if (j = index(rest, "-->")) line = substr(line, 1, i - 1) substr(rest, j + 3)
		else { line = substr(line, 1, i - 1); c = 1 }
	}
	if (line ~ /[^[:space:]]/) text = 1
	trade = trade " " line
}
END {
	close_item()
	if (!found) { print "FAIL: the PR body has no \"## Tradeoffs\" section"; exit 1 }
	if (!text) { print "FAIL: the \"## Tradeoffs\" section is empty; write what the change costs, or \"None\""; exit 1 }
	trade = squash(trade)
	for (k = 1; k <= np; k++)
		if (pending[k] != "" && !index(trade, pending[k])) {
			print "FAIL: \"## Tradeoffs\" does not repeat this pending verification item: " pending[k]
			bad = 1
		}
	if (bad) exit 1
	print "ok   the PR body states its tradeoffs" (np ? ", pending items included" : "")
}'
