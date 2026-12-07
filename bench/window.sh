#!/bin/sh
# A measuring window: stop the production server, run each step in turn on
# :8001, then start production again. A step that fails stops the window,
# and production comes back either way, unless --keep-down.
#
#   sh bench/window.sh NAME STEP...            in this shell
#   sh bench/window.sh --detach NAME STEP...   as a launchd job, so it
#                                              survives the terminal closing
#   sh bench/window.sh --keep-down NAME STEP... and leave production stopped
#                                              at the end, for a study that
#                                              needs its memory
#
# A STEP is a config (a speed run), CMD:CONFIG with CMD one of warm, gates,
# longgates, odd, refuse, seedcheck, kld or instrument, grow:CONFIG:TARGET[:restart], or kldref
# alone. Each config is checked (it exists, its keys are known) before
# production stops. A path resolves against the folder you call from, then
# bench/. Example, a warm-up and a candidate between controls:
#
#   sh bench/window.sh --detach kv4 warm:configs/control.json \
#       configs/control.json configs/kv4.json configs/control.json configs/kv4.json
#
# It runs only from a checkout outside /tmp, at a commit on origin/main, so
# every row's harness is one anyone can check out again; results go to the
# one results folder (python3 bench/bench.py where).
#
# The log is logs/window-NAME.log in the results folder. If the window dies with the
# server stopped, start it again with: sh scripts/3-services.sh. A window
# killed hard skips its restore: its step server keeps running and the lock
# stays. Run python3 bench/bench.py stop in its checkout, check no window
# runs, rm -r ~/.mlx-serve/window.lock, then sh scripts/3-services.sh.
caller=$(pwd)
cd "$(dirname "$0")" || exit 1
H=$(pwd)
case $(pwd -P)/ in
	/tmp/* | /private/tmp/*)
		echo "window not started: $H is under /tmp, which macOS clears. Run it from a lasting checkout."
		exit 1
		;;
esac
if ! git merge-base --is-ancestor HEAD origin/main 2>/dev/null; then
	echo "window not started: the harness commit $(git rev-parse --short HEAD) is not on origin/main. Merge it first, or git fetch if it is."
	exit 1
fi
out=$(python3 bench.py where) || exit 1

detach=no
keep_down=no
while :; do
	case ${1:-} in
		--detach) detach=yes; shift ;;
		--keep-down) keep_down=yes; shift ;;
		*) break ;;
	esac
done
if [ $# -lt 2 ]; then
	echo "usage: sh bench/window.sh [--detach] [--keep-down] NAME STEP..."
	exit 2
fi
name=$1
shift
steps=$(python3 bench.py check --from "$caller" "$@") || {
	echo "window $name not started: production still runs"
	exit 1
}
mkdir -p "$out/logs"  # after check, which refuses a checkout whose own bench/out is not yet migrated
nl='
'
set -f
IFS=$nl
# shellcheck disable=SC2086 # one resolved step a line
set -- $steps
unset IFS
set +f

if [ $detach = yes ]; then
	L=com.llmserver.bench-window
	P=$out/logs/$L.plist
	launchctl bootout "gui/$(id -u)/$L" 2>/dev/null
	sleep 1
	{
		printf '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
		printf '<plist version="1.0"><dict><key>Label</key><string>%s</string><key>ProgramArguments</key><array>' "$L"
		printf '<string>/bin/sh</string><string>%s/window.sh</string>' "$H"
		[ $keep_down = no ] || printf '<string>--keep-down</string>'
		printf '<string>%s</string>' "$name"
		for a in "$@"; do printf '<string>%s</string>' "$a"; done
		# Interactive, like production's LaunchAgent: launchd throttles other jobs.
		printf '</array><key>WorkingDirectory</key><string>%s</string><key>RunAtLoad</key><true/><key>ProcessType</key><string>Interactive</string>' "$H"
		printf '<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>'
		[ -z "${BENCH_OUT:-}" ] || printf '<key>BENCH_OUT</key><string>%s</string>' "$BENCH_OUT"
		printf '</dict>'
		printf '<key>StandardOutPath</key><string>%s/logs/window-%s.log</string><key>StandardErrorPath</key><string>%s/logs/window-%s.log</string>' "$out" "$name" "$out" "$name"
		printf '</dict></plist>\n'
	} >"$P"
	launchctl bootstrap "gui/$(id -u)" "$P" && echo "started $name; log $out/logs/window-$name.log"
	exit
fi

D=gui/$(id -u)
L=com.llmserver.mlx-serve
P=$HOME/Library/LaunchAgents/$L.plist
# One lock for the machine, not the checkout: a window run from a worktree must block one run from main.
LOCK=$HOME/.mlx-serve/window.lock
mkdir -p "$HOME/.mlx-serve"
mkdir "$LOCK" 2>/dev/null || {
	if [ -f "$LOCK/refusal-judge.py" ]; then
		echo "another GPU job holds $LOCK: scripts/refusal-judge.py pid $(sed -n 1p "$LOCK/refusal-judge.py") in $(sed -n 2p "$LOCK/refusal-judge.py"). Wait for it to end; if that pid no longer runs, rm -r $LOCK"
	elif [ -f "$LOCK/bench.py" ]; then
		echo "another GPU job holds $LOCK: bench.py in the checkout with $(head -1 "$LOCK/bench.py"). Wait for it, or run python3 bench/bench.py stop there"
	else
		echo "another GPU job holds $LOCK: another window, or a script that took the lock. If none runs, rm -r $LOCK"
	fi
	exit 1
}
export BENCH_WINDOW="$name"  # each row records the window it ran in, so noise can count its windows
export BENCH_LOCK_HELD=1  # bench.py's servers run under this window's lock
restore() {
	trap '' INT TERM HUP  # finish: an interrupted restore would leave production down and the lock held
	python3 bench.py stop
	if [ $keep_down = yes ]; then
		echo "$(date +%T) production left down (--keep-down)"
	else
		launchctl bootstrap "$D" "$P" 2>/dev/null || {
			sleep 3
			launchctl bootstrap "$D" "$P"
		}
		n=0
		until curl -fsS -o /dev/null http://127.0.0.1:8000/health || [ $n -gt 120 ]; do
			sleep 1
			n=$((n + 1))
		done
		echo "$(date +%T) production restored, health after ${n}s"
	fi
	rmdir "$LOCK"  # last, so no queued job starts beside this window's server or production's load
}
trap restore EXIT
trap 'exit 1' INT TERM HUP

echo "$(date +%T) window $name: stopping production"
launchctl bootout "$D/$L" 2>/dev/null
n=0
while launchctl print "$D/$L" >/dev/null 2>&1 && [ $n -lt 60 ]; do
	sleep 0.5
	n=$((n + 1))
done
while pgrep -x mlx-serve >/dev/null; do sleep 1; done
sleep 5
while [ $# -gt 0 ]; do
	s=$1
	shift
	echo "$(date +%T) step $s"
	if ! python3 bench.py step "$s"; then
		echo "$(date +%T) FAIL $s"
		[ $# -eq 0 ] || echo "$(date +%T) window $name stopped; not run: $*"
		exit 1
	fi
	sleep 10
done
echo "$(date +%T) WINDOW_DONE $name"
