#!/bin/sh
# Build a candidate mlx-serve beside the live one: the pinned tag, this
# repo's two patches, then each DIFF given, in order.
#
#   sh bench/build.sh NAME [DIFF...]     # -> ~/.mlx-serve/builds/dev-NAME/mlx-serve
#   sh bench/build.sh --mlx NAME DIFF... # a DIFF changes MLX (lib/mlx-src): rebuild MLX too
#   sh bench/build.sh --tag TAG COMMIT NAME [DIFF...]  # another upstream tag, checked to be COMMIT
#   sh bench/build.sh --stock NAME [DIFF...]  # neither patch: upstream as released
#
# Point a config's "bin" at the result. A DIFF is a git diff against the
# patched tree, or the stock one with --stock (paths a/src/...). The build
# runs in its own source tree, ~/.mlx-serve/dev-src, a copy-on-write clone of
# 1-install.sh's tree, so it leaves the live build and its source alone;
# another tag gets a tree of its own, dev-src-TAG, with that tag's
# submodules, MLX and libllama, built as upstream's release workflow builds
# them (with the pinned tag's Zig, unchecked). It loads every core, so it
# holds the GPU lock and refuses while a window or another build runs.
# 1-install.sh must have built the live setup first.
set -eu
LLM_REPO=$(cd "$(dirname "$0")/.." && pwd)
. "$LLM_REPO/scripts/lib.sh"
need_user

mlx=no
stock=no
tag=$MLX_SERVE_TAG
commit=$MLX_SERVE_COMMIT
usage="usage: sh bench/build.sh [--mlx] [--stock] [--tag TAG COMMIT] NAME [DIFF...]"
while :; do
	case ${1:-} in
		--mlx) mlx=yes; shift ;;
		--stock) stock=yes; shift ;;
		--tag) [ $# -ge 3 ] || die "$usage"; tag=$2 commit=$3; shift 3 ;;
		-*) die "$usage" ;;
		*) break ;;
	esac
done
[ $# -ge 1 ] || die "$usage"
case $commit in
*[!0123456789abcdef]*) die "COMMIT is a full lowercase 40-digit SHA, not $commit" ;;
esac
[ ${#commit} -eq 40 ] || die "COMMIT is a full lowercase 40-digit SHA, not $commit"
name=$1
shift
for d in "$@"; do [ -f "$d" ] || die "no such diff: $d"; done
D=$LLM_HOME/.mlx-serve/dev-src
[ "$tag" = "$MLX_SERVE_TAG" ] || D=$D-$tag
out=$MLX_SERVE_HOME/dev-$name
log=$MLX_SERVE_HOME/dev-$name.log
version=${tag#v}-dev-$name
[ -x "$MLX_SERVE_BIN" ] || die "build the live setup first: sh scripts/1-install.sh"
gpu_lock

if [ ! -d "$D/.git" ]; then
	info "cloning $MLX_SERVE_SRC to $D (copy-on-write: only its build outputs take space, about 5 GB)"
	cp -Rc "$MLX_SERVE_SRC" "$D" || die "could not clone $MLX_SERVE_SRC"
	rm -rf "$D/lib/.mlx-build"  # CMake's build folders name their own path: a copy cannot build MLX
fi
# COMMIT must be the tag's: another would build other source under the tag's version.
git -C "$D" rev-parse -q --verify "refs/tags/$tag" >/dev/null || git -C "$D" fetch -q --force --depth 1 origin tag "$tag" || die "could not fetch $tag"
at=$(git -C "$D" rev-parse "refs/tags/$tag^{commit}") || die "no tag $tag in $D"
[ "$at" = "$commit" ] || die "$tag is commit $at in $D, not $commit. If upstream moved it: git -C $D tag -d $tag, and run again"
{ git -C "$D" checkout -q -f "$commit" && git -C "$D" clean -q -f -d; } || die "could not reset $D to $tag ($commit)"
git -C "$D" submodule foreach -q 'git checkout -q -f . && git clean -q -f -d' || die "could not reset the submodules in $D"
git -C "$D" submodule update -q --init --depth 1 --jobs 8 || die "could not fetch $tag's submodules"
if [ $stock = no ]; then
	git -C "$D" apply "$PATCH" || die "patches/inkling2-m1.patch does not apply"
	git -C "$D" apply "$SPEED_PATCH" || die "patches/inkling2-m1-speed.patch does not apply"
fi
for d in "$@"; do
	git -C "$D" apply "$(cd "$(dirname "$d")" && pwd)/$(basename "$d")" || die "$d does not apply to $D"
done

: >"$log"
info "building $version: a few minutes, more with --mlx or a new tag (log: $log)"
[ $mlx = no ] || rm -f "$D/lib/mlx/.version"
# Each script does nothing when what it staged matches the tree's pins.
(cd "$D" && bash scripts/build-mlx.sh && bash scripts/fetch-llama.sh) >>"$log" 2>&1 || die "building MLX or fetching libllama failed: see $log"
(cd "$D" && PATH="$D/.zig-toolchain:$PATH" zig build -Doptimize=ReleaseFast -Dstrip \
	-Dversion="$version" -Dgit-sha="$commit") >>"$log" 2>&1 || die "building mlx-serve failed: see $log"
rm -rf "$out"
lay_out_build "$D" "$out" "$version" "$log"
ok "built $out/mlx-serve"
echo "In a config: \"bin\": \"~/.mlx-serve/builds/dev-$name/mlx-serve\""
