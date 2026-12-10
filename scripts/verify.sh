#!/bin/sh
# Check the whole setup: the server here, then the machine with
# deep-mountain/serve/verify.sh. Changes nothing. Exit status is the number of
# failures.
#
#     sudo sh scripts/verify.sh
#
# Root, for the FileVault, firewall and sshd checks. The model server runs in your login
# session, so log in on the Mac first (over Screen Sharing after a restart).
set -u
LLM_REPO=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/lib.sh
. "$LLM_REPO/scripts/lib.sh"
need_root
check_user

FAILS=0
pass() { ok "$*"; }
fail() { bad "$*"; FAILS=$((FAILS + 1)); }
expect() {  # description actual wanted
	if [ "$2" = "$3" ]; then pass "$1: $2"; else fail "$1: $2 (want $3)"; fi
}

EP=$(endpoint_url) || EP=
KEY=$(key)

step "Tailnet"
if [ -n "$EP" ]; then pass "$EP"; else fail "Tailscale is not up"; fi
serve=$(serve_block "$EP")
if printf '%s\n' "$serve" | grep -q " proxy http://127.0.0.1:$LLM_PORT\$"; then
	pass "tailscale serve -> 127.0.0.1:$LLM_PORT"
else
	fail "tailscale serve is not forwarding $EP to 127.0.0.1:$LLM_PORT (re-run scripts/3-services.sh)"
fi
for url in $(serve_urls_to "http://127.0.0.1:$LLM_PORT"); do
	[ "$url" = "$EP" ] || fail "tailscale serve also forwards $url to the server (re-run scripts/3-services.sh)"
done
# Funnel would publish the endpoint to the whole internet.
if printf '%s\n' "$serve" | grep -qi 'funnel on' || ! printf '%s\n' "$serve" | grep -q '(tailnet only)'; then
	fail "tailscale serve is not tailnet-only: Funnel may be on. Turn it off, then re-run scripts/3-services.sh"
else
	pass "tailnet only (no Funnel)"
fi

step "mlx-serve"
if job_loaded "gui/$LLM_UID/$MLX_SERVE_LABEL"; then
	pass "server $MLX_SERVE_LABEL loaded in $LLM_USER's login session"
elif [ "$(stat -f %Su /dev/console)" != "$LLM_USER" ]; then
	fail "server $MLX_SERVE_LABEL is not running: $LLM_USER is not logged in. Log in (over Screen Sharing), then re-run"
else
	fail "server $MLX_SERVE_LABEL is not loaded (re-run scripts/3-services.sh)"
fi
expect "mlx-serve build" "$(mlx_serve_version)" "$MLX_SERVE_BUILD"
# The LaunchAgent's shell execs mlx-serve, so launchd's pid is the server's.
pid=$(launchctl print "gui/$LLM_UID/$MLX_SERVE_LABEL" 2>/dev/null | awk '$1 == "pid" {print $3; exit}')
if [ -z "$pid" ]; then
	fail "no mlx-serve process"
else
	expect "mlx-serve runs as" "$(ps -o user= -p "$pid")" "$LLM_USER"
fi
expect "key file permissions" "$(stat -f %Sp:%Su "$KEY_FILE" 2>/dev/null)" "-rw-------:$LLM_USER"

step "Nothing listens beyond loopback"
# Every socket mlx-serve listens on, since by default it listens on every
# interface.
addrs=$([ -z "$pid" ] || lsof -nP -a -p "$pid" -iTCP -sTCP:LISTEN 2>/dev/null | awk 'NR > 1 {print $9}' | sort -u)
shown=$(printf '%s' "$addrs" | tr '\n' ' ')
if [ -z "$addrs" ]; then
	fail "mlx-serve is not listening"
elif printf '%s\n' "$addrs" | grep -qvE '^(127\.0\.0\.1|\[::1\]):'; then
	fail "mlx-serve listens beyond loopback: $shown"
elif ! printf '%s\n' "$addrs" | grep -qx "127.0.0.1:$LLM_PORT"; then
	fail "mlx-serve does not listen on 127.0.0.1:$LLM_PORT, where tailscale serve sends requests: $shown"
else
	pass "mlx-serve listens on $shown"
fi

step "Endpoint"
code_hdr() { curl_hdr "$1" -s -o /dev/null -m 20 -w '%{http_code}' "$2"; }
expect "with the key" "$(http_code "$EP/v1/models" "$KEY")" 200
# tailscale serve connects from loopback, which mlx-serve lets in without the
# key unless --api-key-strict is on.
expect "without a key" "$(http_code "$EP/v1/models")" 401
expect "with a wrong key" "$(http_code "$EP/v1/models" wrong-key)" 401
expect "with the key as X-Api-Key" "$(code_hdr "X-Api-Key: $KEY" "$EP/v1/models")" 200
expect "with a wrong X-Api-Key" "$(code_hdr "X-Api-Key: wrong-key" "$EP/v1/models")" 401
# "Name;" is curl for an empty header; "Name:" would not send it at all.
expect "with an empty X-Api-Key" "$(code_hdr "X-Api-Key;" "$EP/v1/models")" 401
expect "metrics without a key" "$(http_code "$EP/metrics")" 401
# /health stays open without the key, and says nothing else.
expect "health without a key" "$(curl -s -m 10 "$EP/health")" '{"status":"ok"}'
expect "model ID clients see" \
	"$(curl_hdr "Authorization: Bearer $KEY" -s -m 20 "$EP/v1/models" | plutil -extract data.0.id raw -o - - 2>/dev/null)" "$LLM_MODEL_ID"
# A build can answer 200 and still write nonsense, so ask a follow-up whose
# answer is known.
answer=$(curl_hdr "Authorization: Bearer $KEY" -s -m 120 -H 'Content-Type: application/json' \
	-d "{\"model\":\"$LLM_MODEL_ID\",\"max_tokens\":2048,\"messages\":[{\"role\":\"user\",\"content\":\"What is 2+2?\"},{\"role\":\"assistant\",\"content\":\"4\"},{\"role\":\"user\",\"content\":\"And 3+3? Digits only.\"}]}" \
	"$EP/v1/chat/completions" | plutil -extract choices.0.message.content raw -o - - 2>/dev/null)
expect "a follow-up's answer" "$(printf '%s' "$answer" | tr -d '[:space:].')" 6
# A request that names no effort must get the template's default, high: the
# effort is rendered into the prompt, so the two prompts are the same length
# only if the server filled in high. mlx-serve 26.11.4 renders 0 instead.
prompt_tokens() {
	curl_hdr "Authorization: Bearer $KEY" -s -m 60 -H 'Content-Type: application/json' \
		-d "{\"model\":\"$LLM_MODEL_ID\",\"max_tokens\":1,\"messages\":[{\"role\":\"user\",\"content\":\"Hi.\"}]$1}" \
		"$EP/v1/chat/completions" | plutil -extract usage.prompt_tokens raw -o - - 2>/dev/null
}
n_default=$(prompt_tokens '')
n_high=$(prompt_tokens ',"reasoning_effort":"high"')
case "$n_default:$n_high" in
:* | *: | *[!0-9:]*) fail "no prompt token count: no effort '$n_default', high '$n_high'" ;;
*) expect "prompt tokens with no effort, as with high" "$n_default" "$n_high" ;;
esac

sh "$SERVE/verify.sh"
FAILS=$((FAILS + $?))
printf '\n%d failure(s) in all\n' "$FAILS"
exit "$FAILS"
