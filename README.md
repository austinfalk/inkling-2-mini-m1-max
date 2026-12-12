# inkling-2-mini-m1-max

Inkling 2 Mini's recipe for a private, fast local LLM server on an M1 Max
with 64 GB.

## The server

One [mlx-serve](https://github.com/ddalcu/mlx-serve) process serves
Qwen's [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) and
Thinking Machines'
[Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini).
Each request's `model` field picks the model, and one model is resident at
a time. pi is the primary client. It reaches the server's OpenAI-compatible API
over Tailscale with an API key.

Three repos make the server:

| Repo | Role |
|---|---|
| [deep-mountain](https://github.com/austinfalk/deep-mountain) | The shared tooling: the recipe schema, the bench harness, the repo checks, and `serve/`, the machine setup |
| inkling-2-mini-m1-max, this repo | Inkling 2 Mini's recipe |
| [qwen4-35b-a3b-m1-max](https://github.com/austinfalk/qwen4-35b-a3b-m1-max) | Qwen4-35B-A3B's recipe |

Releases live in deep-mountain. A release names one tested combination of
the engine, both models' recipes and the launch, and only deep-mountain
holds all three, so since 2026-12-12 it is the only repo that releases.
This repo's releases ended at `r5`: the `r0`-`r5` git tags stay, and
[CHANGELOG.md](CHANGELOG.md) keeps their notes. A change here reaches
production as a commit deep-mountain's `recipes.json` pins
([releases live in deep-mountain](docs/improving.md#releases-live-in-deep-mountain)).

## The goal

The goal is the fastest setup that qualifies. A setup qualifies when it
meets all four bars:

| Bar | What it takes |
|---|---|
| Speed | Decode, prefill and follow-up turns, with speculative decoding, as close to the memory-bandwidth limit as measured |
| Accuracy | KLD, top-1 agreement and perplexity against the original weights, each within a measured numerics band |
| Gates | The full 262,144-token context, needles and vision pass. The bench has no vision gate yet |
| Stability | A soak under client-shaped load ends with no failed request, GPU fault or crash. The bench has no soak step yet |

Every decision rests on measurement. The rule is that each arm is judged
against noise measured on its own setup (its pack, build, launch and
environment) from 5 clean runs over 2 windows, never against another
setup's noise. The bench judges nothing on noise from fewer than 2 windows.

## The recipe

[`recipe.json`](recipe.json) pins each part, and
`python3 deep-mountain/scripts/check-recipe.py` checks it.

| Part | Now | Files |
|---|---|---|
| Engine | mlx-serve `main` at `b0e52437`, built from source. No tag names that commit | `recipe.json` `engine`, `scripts/pins.sh` |
| Patches | Five, applied in `recipe.json`'s order: [namp's](https://github.com/namp/mlx-serve-inkling2-m1) M1 and M2 patch carried onto that commit, this repo's speed patch, each model's own MLX command-buffer limits, the prefill-chunk ladder, and a hot-cache restore handed back when the prefill does not fit | `patches/` |
| Pack | The plain MLX pack converted from the release at `c9d02830`, with no uncensoring. The routed experts keep the release's NVFP4 and MXFP8 bytes, and the rest is 8-bit | `recipe.json` `weights`, `config/model-source.sha256`, `config/model-pack.sha256` |
| Drafter | Inco's [DFlash 2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2) at `4f9088ea` | `config/draft-source.sha256` |
| Launch | `--ctx-size 262144`, an 8-bit KV cache, an 8 GB prefix cache, 4,096-token prefill chunks, `--warmup-full`, three resident models, and raised MLX command-buffer limits, which the shared server applies to Inkling alone | `recipe.json` `launch` |
| Noise and evidence | No series in `bench/noise.json` holds this build and launch yet, so `compare` reads `NOISE OUT OF SERIES` for a control row on it. Its series hold earlier builds and launches, `ink8`'s the plain pack on r6. The speed rows for this engine are 281 and 282 in window r2i-s | `bench/noise.json`, `recipe.json` `evidence`, [`docs/findings.md`](docs/findings.md) |

One choice waits on a measured decision: whether the pack carries
Spellbreaker's uncensoring or stays plain 8-bit.

## Set up the Mac

The machine setup and the one mlx-serve service for both models are
deep-mountain's
[`serve/`](https://github.com/austinfalk/deep-mountain/blob/main/serve/README.md).
This repo makes Inkling's pack.

You need macOS 26.2 or later, [Homebrew](https://brew.sh), Xcode 26.2 or
later with its Metal toolchain, and a [Tailscale](https://tailscale.com)
account. To change a setting, copy `config.env.example` to `config.env`.
Run each step from the repo's top level. Each script checks its result and
is safe to run again.

1. Clone the repo with `git clone --recurse-submodules https://github.com/austinfalk/inkling-2-mini-m1-max.git`.
2. Prepare the tailnet, as step 1 of `serve/` says.
3. Install the software with `sh deep-mountain/serve/install.sh`. Before the
   Mac is on the tailnet it stops there.
4. Join the tailnet with `sudo sh deep-mountain/serve/tailscale.sh`.
5. Build mlx-serve with the recipe's patches with
   `sh deep-mountain/bench/build.sh`.
6. Fetch and check the release and the drafter, and convert the pack, with
   `sh scripts/1-install.sh`. Make Qwen4-35B-A3B's pack too, as
   [its repo](https://github.com/austinfalk/qwen4-35b-a3b-m1-max) says,
   because the server serves both.

   **On a machine that already serves, read this first.** The script is not
   read-only and it is not cheap. It downloads about 20 GB of the release
   whenever `~/.mlx-serve/sources/` does not already hold it checked, which a
   pin bump or a move of that folder is enough to cause. It then needs
   `~/.mlx-serve/builds/src` at `MLX_SERVE_COMMIT` for upstream's converter,
   and stops there if the tree is at another commit, *after* the download;
   `build.sh` does not move that tree once production's binary already
   reports the version its folder names, so "run `build.sh` first" does not
   always end the loop. Once the converter does run, the last step is
   `rm -rf` on the pack folder the server is serving, then a move of the new
   conversion into its place. Stop the server before you run it, and do not
   run it during a bench window.
7. Start the server with `sh deep-mountain/serve/install.sh` again. It
   writes the API key to `~/.config/llm-server/api-key`. Save the key in
   your password manager. To copy it over SSH instead, turn on Remote Login
   and add your client's public key to `~/.ssh/authorized_keys`, which step
   8 requires.
8. Harden the Mac with `sudo sh deep-mountain/serve/harden.sh`, after the
   steps in `serve/`'s
   [Harden](https://github.com/austinfalk/deep-mountain/blob/main/serve/README.md#harden)
   section.
9. Log in on the Mac, because the server runs in your login session. Then
   verify the server and the machine with
   `sudo sh deep-mountain/serve/verify.sh`.
10. Connect pi, as `serve/`'s
    [clients.md](https://github.com/austinfalk/deep-mountain/blob/main/serve/clients.md#3-pi)
    says.

## Change the recipe

A change runs as an arm on deep-mountain's
[bench](https://github.com/austinfalk/deep-mountain/blob/main/bench/README.md)
and lands only on a measured verdict.
[docs/improving.md](docs/improving.md) gives the loop. Run
`sh scripts/check.sh origin/main` before each commit.
