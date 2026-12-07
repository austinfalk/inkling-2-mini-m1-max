#!/bin/sh
# Once, in each checkout that holds results of its own: move bench/out to the
# one results folder (python3 bench/bench.py where) and leave a link to it in
# its place, so every bench/out/... path still reads the same files.
#
#   sh bench/migrate-out.sh
#
# It refuses while a window or another GPU job holds the lock (a window
# writes to bench/out), and when the results folder already holds files:
# then merge by hand. Run again, it changes nothing.
set -eu
cd "$(dirname "$0")"
[ "$(basename "$(pwd)")" = bench ] && [ -f bench.py ] || { echo "not in bench/: $(pwd)"; exit 1; }
out=$(BENCH_OUT=${BENCH_OUT:-} python3 bench.py where)
[ ! -L "$out" ] || { echo "$out is itself a link: point BENCH_OUT at the folder it names"; exit 1; }
if [ -L out ]; then
	[ -d "$out" ] || { echo "bench/out is a link, but $out does not exist"; exit 1; }
	[ "$(cd out && pwd -P)" = "$(cd "$out" && pwd -P)" ] || { echo "bench/out links elsewhere than $out"; exit 1; }
	echo "already migrated: bench/out -> $out"
	exit 0
fi
[ -d out ] || { mkdir -p "$out"; ln -s "$out" out; echo "linked bench/out -> $out"; exit 0; }
if [ -e "$HOME/.mlx-serve/window.lock" ]; then
	echo "a window or GPU job holds $HOME/.mlx-serve/window.lock: migrate once it ends"
	exit 1
fi
if [ -n "$(ls -A "$out" 2>/dev/null)" ]; then
	echo "$out already holds files: merge bench/out into it by hand, then rm -r bench/out and run this again"
	exit 1
fi
rmdir "$out" 2>/dev/null || true
mkdir -p "$(dirname "$out")"
mv out "$out"
ln -s "$out" out
echo "moved bench/out to $out and linked it back"
