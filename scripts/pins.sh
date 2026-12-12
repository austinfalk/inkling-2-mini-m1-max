# shellcheck shell=sh disable=SC2034
#
# Everything this setup downloads, pinned. lib.sh sources this file after it
# sets LLM_HOME. To move a pin, change it here and run scripts/1-install.sh,
# which rebuilds or reconverts only what the change touches.

# --- mlx-serve ----------------------------------------------------------------
# Built from upstream's source at this commit, the way upstream's release
# workflow builds it (.github/workflows/release.yml), with the recipe's five
# patches applied to src/ in recipe.json's order. MLX_SERVE_TAG is the branch
# the commit is on, not a tag: no tag names this commit, and the build folder
# must start with it (deep-mountain/bench/build.sh). MLX_SERVE_COMMIT is what
# is built: a branch pin is fetched by its commit, so the branch moving under
# it builds nothing else. Building this pin needs the deep-mountain change that
# fetches a commit no tag names; build.sh at the recorded pointer checks out
# refs/tags/$MLX_SERVE_TAG.
MLX_SERVE_GIT=https://github.com/ddalcu/mlx-serve.git
MLX_SERVE_TAG=main
MLX_SERVE_COMMIT=b0e52437536096902a49df6864194af9d32dd31f
# patches/inkling2-m1.patch is part of namp/mlx-serve-inkling2-m1's change
# to src/ at NAMP_PATCH_COMMIT below, his rebase onto 26.11.4, which this repo
# carried onto this commit (docs/findings.md, "namp's patch").
# patches/inkling2-m1-speed.patch is this repo's change on top of it
# (docs/findings.md, "This repo's patch"). Then
# patches/per-model-buffer-limits.patch, each model's own MLX command-buffer
# limits from ~/.mlx-serve/model-settings.json;
# patches/prefill-chunk-ceiling.patch, the prefill-chunk ladder; and
# patches/restore-lien.patch, which hands a shared hot-cache restore back when
# the prefill does not fit, so the entry its prefix pinned can be evicted.
# scripts/check-patch.sh applies all five to the pinned commit in order.
# The first 8 hex of the SHA-256 of the five patch files joined in that order,
# which is the joint hash a decision card records. The build folder's name no
# longer carries it, because build.sh compiles that name in as the binary's
# version, so it lives here: add, remove, reorder or edit a patch and
# bench/test_recipe.py fails until this line is changed, which is the moment to
# decide whether the engine must be built again. It does not force the build:
# build.sh records no joint hash in a build folder, so its "already built" path
# cannot see one change.
MLX_SERVE_PATCHSET=98b110a9
# deep-mountain/bench/watch.sh compares namp's newest commit with
# NAMP_PATCH_COMMIT, which bench/settings.json's watch.commits repeats
# (bench/test_recipe.py).
NAMP_PATCH_COMMIT=de6fddb2671458a8818fb4ae3b4862e08b4ad9d0

# Zig, which upstream's scripts/fetch-zig.sh downloads without a checksum.
# 1-install.sh downloads and checks it first, so fetch-zig.sh finds it staged.
ZIG_VERSION=0.17.1
ZIG_SHA256=75f1bc7a1e9852f17ec9a0c1895f767c4ec56d46bc8a834920eece1d0359dd8d
# llama.cpp's prebuilt libllama, which upstream's scripts/fetch-llama.sh
# downloads (tag b12774) and thins without a checksum. This is the SHA-256 of
# the library it stages, checked after it runs.
LLAMA_DYLIB_SHA256=d9b1148e6b3bd1443353ed735110fca1eb66e0b0bbbabb9fac679f47a7cd24cf

# --- the model ----------------------------------------------------------------
# Thinking Machines' Inkling 2 Mini, the release itself (NVFP4 and MXFP8
# experts, the rest BF16). config/model-source.sha256 lists the files
# 1-install.sh downloads at this revision, with their sizes and checksums.
LLM_SOURCE_REPO=thinkingmachines/Inkling-2-Mini
LLM_SOURCE_REVISION=c9d028302cd0f035fdf8e7e91f089a4ce94d2195

# Inco's DFlash 2 draft model for Inkling 2 Mini, which namp's patch drafts with
# on M1 and M2. config/draft-source.sha256 lists its files with their checksums.
LLM_DRAFT_REPO=incoai/Inkling-2-Mini-DFlash2
LLM_DRAFT_REVISION=4f9088ea66c21f2b99ed657d1941c306b03e84d2
