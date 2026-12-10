#!/bin/sh
# Remove what 3-services.sh installed, then what deep-mountain/serve/harden.sh
# installed, with deep-mountain/serve/uninstall.sh.
#
#     sudo sh scripts/uninstall.sh
#
# Deliberately leaves the model files, the API key file, the logs, the Homebrew
# packages, the tailnet membership and the power settings. The lists are
# printed at the end.
set -u
LLM_REPO=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/lib.sh
. "$LLM_REPO/scripts/lib.sh"
need_root
check_user

step "Model server"
for url in $(serve_urls_to "http://127.0.0.1:$LLM_PORT"); do
	if tailscale serve --https="$(url_port "$url")" off >/dev/null 2>&1; then
		ok "tailscale serve off for $url"
	else
		warn "could not stop tailscale serve: run 'tailscale serve --https=$(url_port "$url") off'"
	fi
done
stop_job "gui/$LLM_UID/$MLX_SERVE_LABEL"
rm -f "$MLX_SERVE_PLIST"
ok "mlx-serve server $MLX_SERVE_LABEL removed"

sh "$SERVE/uninstall.sh"

cat <<LEFT

== Left in place by this repo, on purpose
  models           $LLM_HOME/.mlx-serve/models   (the release and the converted pack)
  mlx-serve        $MLX_SERVE_HOME   (builds, source, the converter's Python)
  API key          $KEY_FILE
  logs             $MLX_SERVE_LOG
  packages         brew uninstall cmake webp python@3.12
LEFT
