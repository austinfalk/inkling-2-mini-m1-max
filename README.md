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
| Engine | mlx-serve `v26.12.2` at `c05df81c`, built from source | `recipe.json` `engine`, `scripts/pins.sh` |
| r6 patches | [namp's](https://github.com/namp/mlx-serve-inkling2-m1) M1 and M2 patch, carried onto 26.12.2, and this repo's speed patch on top | `patches/inkling2-m1.patch`, `patches/inkling2-m1-speed.patch` |
| Per-model buffer limits | Each model's own MLX command-buffer limits in one process. A candidate that `recipe.json` does not build yet | `patches/per-model-buffer-limits.patch` |
| Pack | The plain MLX pack converted from the release at `c9d02830`, with no uncensoring. The routed experts keep the release's NVFP4 and MXFP8 bytes, and the rest is 8-bit | `recipe.json` `weights`, `config/model-source.sha256`, `config/model-pack.sha256` |
| Drafter | Inco's [DFlash 2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2) at `4f9088ea` | `config/draft-source.sha256` |
| Launch | `--ctx-size 262144`, an 8-bit KV cache, a 16 GB prefix cache, 4,096-token prefill chunks, `--warmup-full`, and raised MLX command-buffer limits | `recipe.json` `launch` |
| Noise and evidence | The plain pack's noise is `ink8`'s series in `noise.json`: five runs over four windows, 2026-12-09 and 10. Series 0 and 1 hold r6's, measured on the uncensored pack. Its evidence is windows ink1, ink1b, ink2 and si-1, with the gates in ink2 | `bench/noise.json`, `recipe.json` `evidence`, [`docs/findings.md`](docs/findings.md) |

Two choices wait on a measured decision:

- Whether the pack carries Spellbreaker's uncensoring or stays plain 8-bit.
- How the shared server sets the MLX command-buffer limits that
  `recipe.json` raises for Inkling.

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
